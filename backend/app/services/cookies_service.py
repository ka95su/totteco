import http.cookiejar
import json
import logging
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

# service name -> (cookie file path, domain that must appear in the file)
COOKIE_SERVICES: dict[str, tuple[Path, str]] = {
    "youtube": (Path("/data/youtube.cookies.txt"), "youtube.com"),
    "bilibili": (Path("/data/bilibili.cookies.txt"), "bilibili.com"),
}
MERGED_COOKIES_PATH = Path("/data/cookies.merged.txt")
MAX_COOKIES_BYTES = 1 * 1024 * 1024

# Kept for backward compatibility with older imports.
YOUTUBE_COOKIES_PATH = COOKIE_SERVICES["youtube"][0]


def _service_path(service: str) -> Path:
    return COOKIE_SERVICES[service][0]


def cookies_file_path() -> Path:
    return YOUTUBE_COOKIES_PATH


def _status_for(service: str) -> dict:
    path = _service_path(service)
    if not path.is_file() or path.stat().st_size == 0:
        return {
            f"{service}_cookies_uploaded": False,
            f"{service}_cookies_updated_at": None,
        }
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return {
        f"{service}_cookies_uploaded": True,
        f"{service}_cookies_updated_at": mtime.isoformat(),
    }


def cookies_status() -> dict:
    status: dict = {}
    for service in COOKIE_SERVICES:
        status.update(_status_for(service))
    return status


def _cookie_lines(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#") and not stripped.startswith("#HttpOnly_"):
            continue
        if "\t" in stripped:
            lines.append(line)
    return lines


def _merged_cookies_path(exclude: set[str] | None = None) -> Path | None:
    """Return a cookies file combining every registered service file.

    yt-dlp selects cookies by domain, so one merged file serves all sites.
    Services named in `exclude` are left out (e.g. an expired bilibili
    session, which caps quality below the anonymous try_look path).
    """
    exclude = exclude or set()
    sources = [
        path
        for service, (path, _domain) in COOKIE_SERVICES.items()
        if service not in exclude and path.is_file() and path.stat().st_size > 0
    ]
    if not sources:
        return None
    if len(sources) == 1 and not exclude:
        return sources[0]

    # A service file can contain stray cookies for another domain, so when
    # excluding, also drop lines belonging to the excluded domains.
    excluded_domains = [
        COOKIE_SERVICES[service][1] for service in exclude if service in COOKIE_SERVICES
    ]

    def _excluded(line: str) -> bool:
        domain = line.lstrip("#HttpOnly_").split("\t", 1)[0].strip().lstrip(".").lower()
        return any(
            domain == d or domain.endswith("." + d) for d in excluded_domains
        )

    lines: list[str] = []
    for path in sources:
        try:
            lines.extend(
                line
                for line in _cookie_lines(path.read_text(encoding="utf-8"))
                if not _excluded(line)
            )
        except OSError as e:
            logger.warning("Failed to read cookies file %s: %s", path, e)
    if not lines:
        return None if exclude else sources[0]

    merged = (
        MERGED_COOKIES_PATH
        if not exclude
        else MERGED_COOKIES_PATH.with_name(
            "cookies.no-" + "-".join(sorted(exclude)) + ".txt"
        )
    )
    merged.parent.mkdir(parents=True, exist_ok=True)
    tmp = merged.with_suffix(".txt.tmp")
    tmp.write_text(
        "# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n", encoding="utf-8"
    )
    os.chmod(tmp, 0o600)
    tmp.replace(merged)
    os.chmod(merged, 0o600)
    return merged


def ytdlp_cookie_args(exclude: set[str] | None = None) -> list[str]:
    path = _merged_cookies_path(exclude=exclude)
    if path is not None:
        return ["--cookies", str(path)]
    return []


_BILIBILI_SESSION_CACHE: dict = {"checked_at": 0.0, "valid": True}
_BILIBILI_SESSION_TTL = 600  # seconds


def bilibili_session_valid() -> bool:
    """Check whether the stored bilibili cookies still log in.

    An expired session is worse than none: yt-dlp treats the request as
    logged in (no try_look) while bilibili serves only <=480p. Callers
    exclude bilibili cookies when this returns False so yt-dlp falls
    back to the anonymous try_look path (720p/1080p).
    Returns True when no bilibili cookies are stored or the check itself
    fails, preserving the previous behaviour.
    """
    path = _service_path("bilibili")
    if not path.is_file() or path.stat().st_size == 0:
        return True
    now = time.time()
    if now - _BILIBILI_SESSION_CACHE["checked_at"] < _BILIBILI_SESSION_TTL:
        return _BILIBILI_SESSION_CACHE["valid"]
    valid = True
    try:
        jar = http.cookiejar.MozillaCookieJar(str(path))
        jar.load(ignore_discard=True, ignore_expires=True)
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )
        req = urllib.request.Request(
            "https://api.bilibili.com/x/web-interface/nav",
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Referer": "https://www.bilibili.com/",
            },
        )
        with opener.open(req, timeout=10) as resp:
            data = json.load(resp)
        valid = bool((data.get("data") or {}).get("isLogin"))
        if not valid:
            logger.warning(
                "bilibili session expired; excluding bilibili cookies "
                "so yt-dlp uses try_look"
            )
    except Exception as e:
        logger.warning("bilibili session check failed: %s", e)
        valid = True
    _BILIBILI_SESSION_CACHE.update(checked_at=now, valid=valid)
    return valid


def _looks_like_netscape(text: str) -> bool:
    if "# netscape" in text[:4096].lower():
        return True
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "\t" in stripped and len(stripped.split("\t")) >= 6:
            return True
    return False


def _has_domain_cookie(text: str, domain: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if domain in stripped.lower():
            return True
    return False


def validate_cookies_bytes(raw: bytes, service: str = "youtube") -> str:
    domain = COOKIE_SERVICES[service][1]
    if len(raw) > MAX_COOKIES_BYTES:
        raise ValueError("Cookies file is too large (max 1MB)")
    if not raw.strip():
        raise ValueError("Cookies file is empty")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError("Cookies file must be UTF-8 text") from e
    if not _looks_like_netscape(text):
        raise ValueError("Not a Netscape cookies.txt file")
    if not _has_domain_cookie(text, domain):
        raise ValueError(f"File does not contain {domain} cookies")
    return text


def save_cookies(service: str, raw: bytes) -> dict:
    text = validate_cookies_bytes(raw, service)
    path = _service_path(service)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".txt.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    os.chmod(path, 0o600)
    _BILIBILI_SESSION_CACHE["checked_at"] = 0.0
    logger.info("%s cookies file updated (%d bytes)", service, path.stat().st_size)
    return cookies_status()


def delete_cookies(service: str) -> dict:
    path = _service_path(service)
    if path.is_file():
        path.unlink()
        _BILIBILI_SESSION_CACHE["checked_at"] = 0.0
        logger.info("%s cookies file deleted", service)
    return cookies_status()


def save_youtube_cookies(raw: bytes) -> dict:
    return save_cookies("youtube", raw)


def delete_youtube_cookies() -> dict:
    return delete_cookies("youtube")
