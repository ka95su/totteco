import json
import logging
import re
from urllib.parse import parse_qs, urlparse
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.services.cookies_service import cookies_status
from app.services.title_utils import is_bad_title, resolve_title, sanitize_thumbnail
from app.db.models import Download, DownloadStatus, Setting

logger = logging.getLogger(__name__)


DEFAULT_SETTINGS: dict[str, str] = {}


def init_settings(db: Session) -> None:
    allowed = settings.allowed_paths_list
    default_path = settings.default_output_path
    if default_path not in allowed and allowed:
        default_path = allowed[0]

    defaults = {
        "max_concurrent_jobs": str(settings.max_concurrent_jobs),
        "fragment_concurrency": str(settings.fragment_concurrency),
        "auto_retry_enabled": "true",
        "auto_retry_max": "5",
        "default_output_path": default_path,
        "allowed_output_paths": json.dumps(allowed),
    }
    for key, value in defaults.items():
        if db.get(Setting, key) is None:
            db.add(Setting(key=key, value=value))
    db.commit()


def get_setting(db: Session, key: str, default: str) -> str:
    row = db.get(Setting, key)
    return row.value if row else default


def get_settings_dict(db: Session) -> dict:
    init_settings(db)
    allowed_raw = get_setting(db, "allowed_output_paths", json.dumps(settings.allowed_paths_list))
    return {
        "max_concurrent_jobs": int(get_setting(db, "max_concurrent_jobs", str(settings.max_concurrent_jobs))),
        "fragment_concurrency": int(get_setting(db, "fragment_concurrency", str(settings.fragment_concurrency))),
        "auto_retry_enabled": get_setting(db, "auto_retry_enabled", "true").lower() in ("true", "1", "yes"),
        "auto_retry_max": max(0, min(20, int(get_setting(db, "auto_retry_max", "5")))),
        "default_output_path": get_setting(db, "default_output_path", settings.default_output_path),
        "allowed_output_paths": json.loads(allowed_raw),
        **cookies_status(),
    }


def update_settings(db: Session, updates: dict) -> dict:
    init_settings(db)
    current = get_settings_dict(db)

    if updates.get("max_concurrent_jobs") is not None:
        db.merge(Setting(key="max_concurrent_jobs", value=str(updates["max_concurrent_jobs"])))
        current["max_concurrent_jobs"] = updates["max_concurrent_jobs"]

    if updates.get("fragment_concurrency") is not None:
        db.merge(Setting(key="fragment_concurrency", value=str(updates["fragment_concurrency"])))
        current["fragment_concurrency"] = updates["fragment_concurrency"]

    if updates.get("auto_retry_enabled") is not None:
        db.merge(Setting(key="auto_retry_enabled", value="true" if updates["auto_retry_enabled"] else "false"))
        current["auto_retry_enabled"] = bool(updates["auto_retry_enabled"])

    if updates.get("auto_retry_max") is not None:
        value = max(0, min(20, int(updates["auto_retry_max"])))
        db.merge(Setting(key="auto_retry_max", value=str(value)))
        current["auto_retry_max"] = value

    if updates.get("default_output_path") is not None:
        path = updates["default_output_path"]
        if path not in current["allowed_output_paths"]:
            raise ValueError(f"Output path not allowed: {path}")
        db.merge(Setting(key="default_output_path", value=path))
        current["default_output_path"] = path

    db.commit()
    return current


def validate_output_path(path: str, db: Session) -> str:
    allowed = get_settings_dict(db)["allowed_output_paths"]
    if path not in allowed:
        raise ValueError(f"Output path not allowed: {path}")
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


_VIDEO_ID_PATTERNS = [
    re.compile(r"(?:youtube\.com/(?:watch\?[^#]*v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{6,})"),
    re.compile(r"bilibili\.com/video/(BV[\w]+|av\d+)"),
    re.compile(r"(?:twitter\.com|x\.com)/[^/]+/status/(\d+)"),
]


def video_key(url: str) -> str:
    """Stable key for duplicate detection across URL spellings."""
    u = (url or "").strip()
    for pat in _VIDEO_ID_PATTERNS:
        m = pat.search(u)
        if m:
            return m.group(1)
    parsed = urlparse(u)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    qs = parse_qs(parsed.query)
    keep = {k: v for k, v in qs.items() if k in ("v", "p", "id")}
    query = "&".join(f"{k}={v[0]}" for k, v in sorted(keep.items()))
    return f"{host}{parsed.path.rstrip('/')}" + (f"?{query}" if query else "")


def find_duplicates(db: Session, url: str) -> list[Download]:
    key = video_key(url)
    rows = (
        db.query(Download)
        .filter(Download.status != DownloadStatus.CANCELLED.value)
        .order_by(Download.created_at.desc())
        .all()
    )
    return [r for r in rows if video_key(r.url) == key]


def sanitize_stem(name: str) -> str:
    stem = (name or "").strip()
    if not stem:
        raise ValueError("ファイル名を入力してください")
    if "/" in stem or "\\" in stem or stem in (".", ".."):
        raise ValueError("ファイル名に / や \\ は使えません")
    if "\x00" in stem:
        raise ValueError("不正なファイル名です")
    return stem


def rename_download_file(db: Session, download: Download, new_stem: str) -> Download:
    if download.status in (
        DownloadStatus.DOWNLOADING.value,
        DownloadStatus.MERGING.value,
        DownloadStatus.QUEUED.value,
        DownloadStatus.WAITING.value,
        DownloadStatus.RETRYING.value,
        DownloadStatus.RETRY_WAIT.value,
    ):
        raise ValueError("ダウンロード中・待機中は名前を変更できません")
    stem = sanitize_stem(new_stem)
    candidates: list[Path] = []
    if download.filepath:
        candidates.append(Path(download.filepath))
    if download.filename:
        candidates.append(Path(download.output_path) / download.filename)
    src = next((c for c in candidates if c.is_file()), None)
    if src is None:
        raise ValueError("ファイルが見つかりません（移動済みの可能性があります）")
    dst = src.with_name(stem + src.suffix)
    if dst != src and dst.exists():
        raise ValueError(f"同名のファイルが既にあります: {dst.name}")
    if dst != src:
        src.rename(dst)
    download.filepath = str(dst)
    download.filename = dst.name
    download.custom_filename = stem
    db.commit()
    db.refresh(download)
    return download


def create_download(
    db: Session,
    url: str,
    fmt: str,
    output_path: str | None,
    format_label: str | None = None,
    live_from_start: bool = False,
    wait_for_live: bool = False,
    title: str | None = None,
    thumbnail: str | None = None,
    release_timestamp: int | None = None,
    custom_filename: str | None = None,
) -> Download:
    cfg = get_settings_dict(db)
    resolved_path = output_path or cfg["default_output_path"]
    validate_output_path(resolved_path, db)

    resolved_title = resolve_title(title, url=url)
    resolved_thumbnail = sanitize_thumbnail(thumbnail)
    initial_status = (
        DownloadStatus.WAITING.value if wait_for_live else DownloadStatus.QUEUED.value
    )

    download = Download(
        url=url,
        format=fmt,
        format_label=format_label,
        live_from_start=live_from_start,
        wait_for_live=wait_for_live,
        release_timestamp=release_timestamp,
        custom_filename=sanitize_stem(custom_filename) if custom_filename and custom_filename.strip() else None,
        output_path=resolved_path,
        status=initial_status,
        title=resolved_title,
        thumbnail=resolved_thumbnail,
    )
    db.add(download)
    db.commit()
    db.refresh(download)
    return download


def list_downloads(db: Session, status: str | None = None) -> list[Download]:
    q = db.query(Download).order_by(Download.created_at.desc())
    if status:
        q = q.filter(Download.status == status)
    return q.all()


def get_download(db: Session, download_id: int) -> Download | None:
    return db.get(Download, download_id)


def request_cancel(db: Session, download: Download) -> Download:
    if download.status in (
        DownloadStatus.QUEUED.value,
        DownloadStatus.WAITING.value,
        DownloadStatus.DOWNLOADING.value,
        DownloadStatus.MERGING.value,
        DownloadStatus.RETRYING.value,
        DownloadStatus.RETRY_WAIT.value,
    ):
        download.status = DownloadStatus.CANCEL_REQUESTED.value
        download.next_retry_at = None
        db.commit()
        db.refresh(download)
    return download


def retry_download(db: Session, download: Download) -> Download:
    if download.status not in (
        DownloadStatus.FAILED.value,
        DownloadStatus.CANCELLED.value,
        DownloadStatus.RETRY_WAIT.value,
    ):
        raise ValueError("Only failed, cancelled or retry-waiting downloads can be retried")
    download.status = (
        DownloadStatus.WAITING.value
        if download.wait_for_live
        else DownloadStatus.RETRYING.value
    )
    download.progress = 0.0
    download.downloaded_bytes = 0
    download.total_bytes = None
    download.speed = 0.0
    download.eta = None
    download.error_message = None
    download.started_at = None
    download.completed_at = None
    download.retry_count += 1
    # Manual retry starts a fresh auto-retry budget.
    download.auto_retry_count = 0
    download.next_retry_at = None
    db.commit()
    db.refresh(download)
    return download


def _safe_unlink(path: Path) -> None:
    try:
        if path.exists() and path.is_file():
            path.unlink()
            logger.info("Deleted file: %s", path)
    except OSError as e:
        logger.warning("Failed to delete file %s: %s", path, e)


def _cleanup_related_files(path: Path) -> None:
    if not path.parent.exists():
        return
    stem = path.stem
    for related in path.parent.iterdir():
        if related == path:
            continue
        name = related.name
        if name.startswith(stem) and related.suffix in (".part", ".ytdl", ".temp", ".frag"):
            _safe_unlink(related)
        elif name.startswith(f"{stem}.") and name.endswith((".part", ".ytdl", ".temp")):
            _safe_unlink(related)


def delete_download_file(db: Session, download: Download) -> None:
    if download.status in (
        DownloadStatus.DOWNLOADING.value,
        DownloadStatus.MERGING.value,
        DownloadStatus.RETRY_WAIT.value,
        DownloadStatus.RETRYING.value,
        DownloadStatus.QUEUED.value,
    ):
        raise ValueError("Cannot delete file while downloading or waiting to retry")

    candidates: list[Path] = []
    if download.filepath:
        candidates.append(Path(download.filepath))
    if download.filename:
        candidates.append(Path(download.output_path) / download.filename)

    seen: set[Path] = set()
    for path in candidates:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        _safe_unlink(path)
        _cleanup_related_files(path)

    db.delete(download)
    db.commit()


def reset_interrupted_downloads(db: Session) -> None:
    interrupted = (
        db.query(Download)
        .filter(
            Download.status.in_(
                [
                    DownloadStatus.DOWNLOADING.value,
                    DownloadStatus.MERGING.value,
                    DownloadStatus.CANCEL_REQUESTED.value,
                ]
            )
        )
        .all()
    )
    for d in interrupted:
        d.status = DownloadStatus.QUEUED.value
        d.progress = 0.0
        d.downloaded_bytes = 0
        d.total_bytes = None
        d.speed = 0.0
        d.eta = None
        d.started_at = None
    db.commit()
