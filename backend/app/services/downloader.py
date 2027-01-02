import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.db.models import Download
from app.db.session import SessionLocal
from app.services.cookies_service import bilibili_session_valid, ytdlp_cookie_args

DENO_BIN_CANDIDATES = (
    Path("/usr/local/bin/deno"),
    Path("/usr/bin/deno"),
)

UPCOMING_ERROR_RE = re.compile(
    r"premieres in|this live event will begin|live event will begin",
    re.IGNORECASE,
)


def resolve_deno_path() -> str | None:
    for candidate in DENO_BIN_CANDIDATES:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    which = shutil.which("deno")
    return which


def ytdlp_js_runtime_args() -> list[str]:
    """Pass explicit Deno path when available so yt-dlp finds the JS runtime."""
    deno = resolve_deno_path()
    if not deno:
        return []
    return ["--js-runtimes", f"deno:{deno}"]


def is_upcoming_availability_error(text: str | None) -> bool:
    if not text:
        return False
    return bool(UPCOMING_ERROR_RE.search(text))


# Errors that will not fix themselves by waiting: never auto-retry these,
# even if the output also mentions a connection problem somewhere.
PERMANENT_ERROR_RE = re.compile(
    r"video unavailable|this video is unavailable|video has been removed|"
    r"this video is private|private video|members[- ]only|"
    r"not available in your country|not made this video available in your country|"
    r"geo[- ]?restrict|region[- ]?restrict|requested format is not available|"
    r"no video formats found|unsupported url|sign in to confirm your age|"
    r"age[- ]restricted|login required|please log in|copyright|"
    r"account associated with this video has been terminated|"
    r"this live stream recording is not available|"
    r"http error 40[0134]\b|http error 410\b",
    re.IGNORECASE,
)

# Transient network / CDN failures worth retrying after a backoff.
RETRYABLE_ERROR_RE = re.compile(
    r"broken ?pipe|connection (?:broken|reset|aborted|refused|closed)|"
    r"remote end closed|eof occurred|incomplete ?read|chunked encoding|"
    r"timed? ?out|timeout|temporary failure|name or service not known|"
    r"network is unreachable|no route to host|ssl.*(?:eof|timeout)|"
    r"read operation timed out|giving up after \d+ retries|"
    r"http error (?:408|429|5\d\d|567)\b|"
    r"unable to download (?:video data|webpage).*?(?:timed|connection|eof)|"
    r"the read operation timed out|connection to .* timed out",
    re.IGNORECASE | re.DOTALL,
)

# Backoff before auto-retry #1, #2, ... (minutes). Capped at the last value.
AUTO_RETRY_BACKOFF_MINUTES = (5, 15, 30, 60)


def is_retryable_network_error(text: str | None) -> bool:
    if not text:
        return False
    if PERMANENT_ERROR_RE.search(text):
        return False
    return bool(RETRYABLE_ERROR_RE.search(text))


def auto_retry_delay_minutes(auto_retry_count: int) -> int:
    """Delay before the next auto-retry; auto_retry_count is retries already scheduled."""
    idx = min(max(auto_retry_count, 0), len(AUTO_RETRY_BACKOFF_MINUTES) - 1)
    return AUTO_RETRY_BACKOFF_MINUTES[idx]

PRESETS = [
    {
        "format_id": "preset_1080",
        "label": "1080p以下 最高画質（推奨）",
        "ytdlp_format": "bv*[height<=1080]+ba/b",
        "category": "preset",
    },
    {
        "format_id": "preset_720",
        "label": "720p以下 最高画質",
        "ytdlp_format": "bv*[height<=720]+ba/b",
        "category": "preset",
    },
    {
        "format_id": "preset_best",
        "label": "最高画質（制限なし）",
        "ytdlp_format": "bv*+ba/b",
        "category": "preset",
    },
    {
        "format_id": "preset_combined",
        "label": "一体型ベスト",
        "ytdlp_format": "b",
        "category": "preset",
    },
    {
        "format_id": "preset_audio_mp3",
        "label": "音声のみ MP3",
        "ytdlp_format": "audio_mp3",
        "category": "preset",
    },
]

LEGACY_FORMAT_MAP = {
    "best": "bv*[height<=1080]+ba/b",
    "mp4": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
    "mp3": "audio_mp3",
}


@dataclass
class ProgressUpdate:
    progress: float
    downloaded_bytes: int
    total_bytes: int | None
    speed: float
    eta: int | None
    filename: str | None = None


def normalize_format(fmt: str) -> str:
    return LEGACY_FORMAT_MAP.get(fmt, fmt)


def _format_bytes(size: int | float | None) -> str:
    if not size:
        return ""
    size = int(size)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f}{unit}" if unit != "B" else f"{size}B"
        size /= 1024
    return f"{size:.1f}TB"


def _resolution_label(fmt: dict) -> str:
    height = fmt.get("height")
    width = fmt.get("width")
    if height:
        return f"{height}p"
    if width:
        return f"{width}w"
    resolution = fmt.get("resolution")
    if resolution and resolution != "audio only":
        return str(resolution)
    return "audio"


_VIDEO_CODEC_SHORT = {
    "avc1": "H.264",
    "avc": "H.264",
    "h264": "H.264",
    "hev1": "H.265",
    "hvc1": "H.265",
    "hevc": "H.265",
    "h265": "H.265",
    "av01": "AV1",
    "av1": "AV1",
    "vp9": "VP9",
    "vp09": "VP9",
    "vp8": "VP8",
}

_AUDIO_CODEC_SHORT = {
    "mp4a": "AAC",
    "aac": "AAC",
    "opus": "Opus",
    "mp3": "MP3",
    "vorbis": "Vorbis",
}


def _short_codec(name: str | None, table: dict[str, str]) -> str | None:
    if not name or name == "none":
        return None
    base = name.split(".")[0].split(",")[0].lower()
    if base in table:
        return table[base]
    for key, label in table.items():
        if base.startswith(key):
            return label
    return base.upper()


def _codec_label(fmt: dict) -> str:
    v = _short_codec(fmt.get("vcodec"), _VIDEO_CODEC_SHORT)
    a = _short_codec(fmt.get("acodec"), _AUDIO_CODEC_SHORT)
    if v and a:
        return f"{v}/{a}"
    if v:
        return v
    if a:
        return a
    ext = fmt.get("ext")
    return str(ext) if ext else ""


def _format_kind(fmt: dict) -> str:
    vcodec = fmt.get("vcodec") or "none"
    acodec = fmt.get("acodec") or "none"
    has_video = vcodec != "none"
    has_audio = acodec != "none"
    if has_video and has_audio:
        return "combined"
    if has_video:
        return "video"
    if has_audio:
        return "audio"
    return "other"


def build_format_options(formats: list[dict]) -> tuple[list[dict], list[dict]]:
    presets = list(PRESETS)
    detailed: list[dict] = []
    seen: set[str] = set()

    for fmt in formats:
        format_id = str(fmt.get("format_id", ""))
        if not format_id or format_id in seen:
            continue
        kind = _format_kind(fmt)
        if kind == "other":
            continue

        seen.add(format_id)
        res = _resolution_label(fmt)
        codec = _codec_label(fmt)
        size = _format_bytes(fmt.get("filesize") or fmt.get("filesize_approx"))

        if kind == "combined":
            note = "映像+音声"
        elif kind == "video":
            note = "映像のみ"
        else:
            note = "音声のみ"

        # Keep labels short for <select>: no format_id prefix.
        label_parts = [res, codec, note]
        if size:
            label_parts.append(size)
        label = " · ".join(p for p in label_parts if p)

        detailed.append(
            {
                "format_id": format_id,
                "label": label,
                "ytdlp_format": format_id,
                "category": kind,
            }
        )

    return presets, detailed


MEDIA_PRINT_FIELDS = (
    "width",
    "height",
    "vcodec",
    "acodec",
    "fps",
    "vbr",
    "abr",
    "tbr",
)

_NA_VALUES = {"", "NA", "N/A", "NONE", "NULL", "UNKNOWN", "NAN"}


def _print_args(when: str, fields: tuple[str, ...]) -> list[str]:
    args: list[str] = []
    for field in fields:
        args.extend(["--print", f"{when}:YTDL_PRINT:{field}:%({field})s"])
    return args


def parse_print_value(raw: str) -> str | None:
    val = raw.strip()
    if val.upper() in _NA_VALUES:
        return None
    return val


def coerce_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    try:
        return int(float(raw))
    except ValueError:
        return None


def coerce_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if value != value:  # NaN
        return None
    return value


_BILIBILI_SHORT_HOSTS = {"b23.tv", "bili2233.cn"}
_BILIBILI_LOCALE_VIDEO_RE = re.compile(
    r"^/[a-z]{2}(?:-[a-z]+)?(/video/(?:BV[0-9A-Za-z]+|av\d+).*)$", re.IGNORECASE
)


def _is_bilibili_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return (
        host == "bilibili.com"
        or host.endswith(".bilibili.com")
        or host in _BILIBILI_SHORT_HOSTS
    )


def _normalize_bilibili_url(url: str) -> str:
    """Strip locale prefix (/ja/video/...) and tracking params from bilibili URLs.

    yt-dlp's bilibili extractor does not match locale-prefixed paths and
    falls back to the generic extractor, which fails on the HTML page.
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not (host == "bilibili.com" or host.endswith(".bilibili.com")):
        return url
    path = parsed.path
    m = _BILIBILI_LOCALE_VIDEO_RE.match(path)
    if m:
        path = m.group(1)
    if "/video/" in path:
        page = parse_qs(parsed.query).get("p", [None])[0]
        query = f"?p={page}" if page and page != "1" else ""
        return f"https://www.bilibili.com{path.rstrip('/')}{query}"
    return url


def resolve_bilibili_url(url: str) -> str:
    """Expand bilibili short URLs (b23.tv / bili2233.cn) and normalize.

    Short URLs also miss yt-dlp's bilibili extractor, so expand the
    redirect first. On any network error, return the URL unchanged.
    """
    host = (urlparse(url).hostname or "").lower()
    if host in _BILIBILI_SHORT_HOSTS:
        try:
            import urllib.request

            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                url = resp.geturl()
        except Exception:
            return url
    return _normalize_bilibili_url(url)


def _cookie_args_for(url: str) -> list[str]:
    """Cookie args for a URL, dropping an expired bilibili session.

    With dead bilibili cookies yt-dlp skips try_look and bilibili caps
    quality at 480p; without them try_look yields 720p/1080p.
    """
    if _is_bilibili_url(url) and not bilibili_session_valid():
        return ytdlp_cookie_args(exclude={"bilibili"})
    return ytdlp_cookie_args()


def build_ytdlp_command(
    url: str,
    output_path: str,
    fmt: str,
    fragment_concurrency: int,
    live_from_start: bool = False,
    wait_for_live: bool = False,
    custom_filename: str | None = None,
) -> list[str]:
    url = resolve_bilibili_url(url)
    fmt = normalize_format(fmt)
    stem = (custom_filename or "").strip()
    # yt-dlp template: escape % so a literal name cannot inject fields
    name_template = stem.replace("%", "%%") + ".%(ext)s" if stem else "%(title)s.%(ext)s"
    output_template = str(Path(output_path) / name_template)
    cmd = [
        "yt-dlp",
        *ytdlp_js_runtime_args(),
        *_cookie_args_for(url),
        # bilibili's CDN rejects requests without a Range header (HTTP 567)
        # for some videos; chunked downloads always send Range.
        *(["--http-chunk-size", "10M"] if _is_bilibili_url(url) else []),
        url,
        "-o",
        output_template,
        "--newline",
        "--no-colors",
        "--progress",
        "--progress-template",
        "download:download:%(progress._percent_str)s|%(progress._downloaded_bytes_str)s|%(progress._total_bytes_str)s|%(progress._speed_str)s|%(progress._eta_str)s|%(filename)s",
        *_print_args("before_dl", MEDIA_PRINT_FIELDS),
        "--print",
        "after_move:YTDL_PRINT:filepath:%(filepath)s",
        "--print",
        "after_move:YTDL_PRINT:title:%(title)s",
        "--print",
        "after_move:YTDL_PRINT:thumbnail:%(thumbnail)s",
        *_print_args("after_move", MEDIA_PRINT_FIELDS),
        "--print",
        "after_move:YTDL_PRINT:filesize:%(filesize,filesize_approx)s",
        "-N",
        str(fragment_concurrency),
        "--no-keep-fragments",
        "--abort-on-error",
        # Resume partial (.part) files on retry instead of starting over.
        "--continue",
        # Finite but stronger in-process retries for flaky CDNs; the job-level
        # auto-retry with backoff handles longer outages.
        "--retries",
        "20",
        "--fragment-retries",
        "20",
        "--retry-sleep",
        "http:exp=1:30",
        "--retry-sleep",
        "fragment:exp=1:30",
        "--retry-sleep",
        "extractor:exp=1:30",
    ]

    if fmt == "audio_mp3":
        cmd.extend(["-x", "--audio-format", "mp3"])
    elif fmt == "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best":
        cmd.extend(
            [
                "-f",
                fmt,
                "--merge-output-format",
                "mp4",
            ]
        )
    else:
        cmd.extend(["-f", fmt, "--merge-output-format", "mp4"])

    if live_from_start:
        cmd.append("--live-from-start")

    if wait_for_live:
        # Polling interval (seconds), not max wait — race safety after WAITING→QUEUED.
        cmd.extend(["--wait-for-video", "15"])

    return cmd


def parse_size(s: str) -> int | None:
    s = s.strip()
    if not s or s.lower() in ("na", "n/a", "unknown"):
        return None
    match = re.match(r"([\d.]+)\s*([KMGTP]?i?B)", s, re.I)
    if not match:
        return None
    num = float(match.group(1))
    unit = match.group(2).upper()
    multipliers = {
        "B": 1,
        "KB": 1000,
        "KIB": 1024,
        "MB": 1000**2,
        "MIB": 1024**2,
        "GB": 1000**3,
        "GIB": 1024**3,
    }
    return int(num * multipliers.get(unit, 1))


def parse_speed(s: str) -> float:
    val = parse_size(s.replace("/s", "").replace("/S", ""))
    return float(val or 0)


def parse_eta(s: str) -> int | None:
    s = s.strip()
    if not s or s.lower() in ("na", "n/a", "unknown"):
        return None
    parts = s.split(":")
    try:
        if len(parts) == 3:
            h, m, sec = map(int, parts)
            return h * 3600 + m * 60 + sec
        if len(parts) == 2:
            m, sec = map(int, parts)
            return m * 60 + sec
        return int(parts[0])
    except ValueError:
        return None


def _parse_progress_filename(raw: str | None) -> str | None:
    if not raw or raw.strip().upper() in ("NA", "N/A", "UNKNOWN"):
        return None
    return Path(raw.strip()).name


def parse_progress_line(line: str) -> ProgressUpdate | None:
    if line.startswith("download:"):
        parts = line[len("download:") :].split("|")
        if len(parts) < 5:
            return None
        percent_str = parts[0].strip().replace("%", "")
        try:
            progress = float(percent_str)
        except ValueError:
            progress = 0.0
        downloaded = parse_size(parts[1]) or 0
        total = parse_size(parts[2])
        speed = parse_speed(parts[3])
        eta = parse_eta(parts[4])
        filename = _parse_progress_filename(parts[5] if len(parts) > 5 else None)
        return ProgressUpdate(
            progress=progress,
            downloaded_bytes=downloaded,
            total_bytes=total,
            speed=speed,
            eta=eta,
            filename=filename,
        )

    match = re.match(
        r"\[download\]\s+([\d.]+)%\s+of\s+(\S+)\s+at\s+(\S+)\s+ETA\s+(\S+)",
        line,
    )
    if match:
        try:
            progress = float(match.group(1))
        except ValueError:
            progress = 0.0
        total = parse_size(match.group(2))
        speed = parse_speed(match.group(3))
        eta = parse_eta(match.group(4))
        return ProgressUpdate(
            progress=progress,
            downloaded_bytes=0,
            total_bytes=total,
            speed=speed,
            eta=eta,
            filename=None,
        )

    return None


async def _run_ytdlp_json(url: str) -> dict:
    url = await asyncio.to_thread(resolve_bilibili_url, url)
    cookie_args = await asyncio.to_thread(_cookie_args_for, url)
    proc = await asyncio.create_subprocess_exec(
        "yt-dlp",
        *ytdlp_js_runtime_args(),
        *cookie_args,
        "-J",
        "--no-download",
        "--no-playlist",
        url,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode() or "Failed to fetch video info")
    return json.loads(stdout.decode())


async def fetch_preview(url: str) -> dict:
    data = await _run_ytdlp_json(url)
    formats_raw = data.get("formats") or []
    presets, detailed = build_format_options(formats_raw)

    is_live = bool(data.get("is_live"))
    live_status = data.get("live_status")
    release_timestamp = data.get("release_timestamp")
    if release_timestamp is not None:
        try:
            release_timestamp = int(release_timestamp)
        except (TypeError, ValueError):
            release_timestamp = None

    return {
        "title": data.get("title"),
        "thumbnail": data.get("thumbnail"),
        "duration": data.get("duration"),
        "is_live": is_live,
        "live_status": live_status,
        "release_timestamp": release_timestamp,
        "presets": presets,
        "formats": detailed,
    }


async def fetch_metadata(url: str) -> dict:
    preview = await fetch_preview(url)
    return {
        "title": preview["title"],
        "thumbnail": preview["thumbnail"],
        "duration": preview["duration"],
    }


class YtdlpRunner:
    def __init__(
        self,
        on_progress: Callable[[ProgressUpdate], None] | None = None,
        on_log_line: Callable[[str], None] | None = None,
        on_media_meta: Callable[[dict], None] | None = None,
        job_id: int | None = None,
    ):
        self.process: subprocess.Popen[str] | None = None
        self.on_progress = on_progress
        self.on_log_line = on_log_line
        self.on_media_meta = on_media_meta
        self.job_id = job_id
        self.title: str | None = None
        self.thumbnail: str | None = None
        self.filepath: str | None = None
        self.filesize: int | None = None
        self.width: int | None = None
        self.height: int | None = None
        self.vcodec: str | None = None
        self.acodec: str | None = None
        self.fps: float | None = None
        self.vbr: float | None = None
        self.abr: float | None = None
        self.tbr: float | None = None
        self._cancelled = False

    def media_fields(self) -> dict:
        fields: dict = {}
        if self.width is not None:
            fields["width"] = self.width
        if self.height is not None:
            fields["height"] = self.height
        if self.vcodec is not None:
            fields["vcodec"] = self.vcodec
        if self.acodec is not None:
            fields["acodec"] = self.acodec
        if self.fps is not None:
            fields["fps"] = self.fps
        if self.vbr is not None:
            fields["vbr"] = self.vbr
        if self.abr is not None:
            fields["abr"] = self.abr
        if self.tbr is not None:
            fields["tbr"] = self.tbr
        if self.filesize is not None:
            fields["filesize"] = self.filesize
        return fields

    def start(self, cmd: list[str]) -> None:
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        self.process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
            preexec_fn=os.setsid if hasattr(os, "setsid") else None,
        )

    def terminate(self) -> None:
        self._cancelled = True
        if self.process and self.process.poll() is None:
            if hasattr(os, "killpg") and self.process.pid:
                try:
                    os.killpg(os.getpgid(self.process.pid), signal.SIGTERM)
                except ProcessLookupError:
                    self.process.terminate()
            else:
                self.process.terminate()

    def _apply_print_line(self, line: str) -> bool:
        if not line.startswith("YTDL_PRINT:"):
            return False
        rest = line[len("YTDL_PRINT:") :]
        key, sep, raw = rest.partition(":")
        if not sep:
            return False
        value = parse_print_value(raw)

        changed = False
        if key == "filepath" and value:
            self.filepath = value
            return False
        if key == "title" and value:
            self.title = value
            return False
        if key == "thumbnail" and value:
            self.thumbnail = value
            return False
        if key == "filesize" and value is not None:
            size = coerce_int(value)
            if size is not None and size > 0:
                self.filesize = size
                changed = True
        elif key == "width":
            width = coerce_int(value)
            if width is not None and width > 0:
                self.width = width
                changed = True
        elif key == "height":
            height = coerce_int(value)
            if height is not None and height > 0:
                self.height = height
                changed = True
        elif key == "vcodec" and value and value.lower() != "none":
            self.vcodec = value
            changed = True
        elif key == "acodec" and value and value.lower() != "none":
            self.acodec = value
            changed = True
        elif key == "fps":
            fps = coerce_float(value)
            if fps is not None and fps > 0:
                self.fps = fps
                changed = True
        elif key == "vbr":
            vbr = coerce_float(value)
            if vbr is not None and vbr > 0:
                self.vbr = vbr
                changed = True
        elif key == "abr":
            abr = coerce_float(value)
            if abr is not None and abr > 0:
                self.abr = abr
                changed = True
        elif key == "tbr":
            tbr = coerce_float(value)
            if tbr is not None and tbr > 0:
                self.tbr = tbr
                changed = True
        return changed

    def wait_and_collect(self) -> tuple[int, str]:
        assert self.process is not None
        output_lines: list[str] = []

        if self.process.stdout:
            for line in self.process.stdout:
                line = line.rstrip("\n")
                output_lines.append(line)
                if self.on_log_line:
                    self.on_log_line(line)
                if self.on_progress:
                    update = parse_progress_line(line)
                    if update:
                        self.on_progress(update)
                if self._apply_print_line(line) and self.on_media_meta:
                    fields = {
                        k: v
                        for k, v in self.media_fields().items()
                        if k != "filesize"
                    }
                    if fields:
                        self.on_media_meta(fields)

        code = self.process.wait()
        return code, "\n".join(output_lines)


def update_download_in_db(download_id: int, **fields) -> Download | None:
    db = SessionLocal()
    try:
        download = db.get(Download, download_id)
        if not download:
            return None
        for key, value in fields.items():
            setattr(download, key, value)
        db.commit()
        db.refresh(download)
        return download
    finally:
        db.close()
