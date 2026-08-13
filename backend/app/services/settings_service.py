import json
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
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
        "default_output_path": get_setting(db, "default_output_path", settings.default_output_path),
        "allowed_output_paths": json.loads(allowed_raw),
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
    ):
        download.status = DownloadStatus.CANCEL_REQUESTED.value
        db.commit()
        db.refresh(download)
    return download


def retry_download(db: Session, download: Download) -> Download:
    if download.status not in (DownloadStatus.FAILED.value, DownloadStatus.CANCELLED.value):
        raise ValueError("Only failed or cancelled downloads can be retried")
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
    ):
        raise ValueError("Cannot delete file while downloading")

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
