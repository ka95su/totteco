from pathlib import Path

from app.config import settings
from app.db.models import Download, DownloadStatus

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".mkv", ".m4a", ".mp3", ".opus", ".aac", ".mov"}

MIME_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".mov": "video/quicktime",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".opus": "audio/opus",
    ".aac": "audio/aac",
}


class MediaNotFoundError(Exception):
    pass


class MediaForbiddenError(Exception):
    pass


def _is_under_allowed(path: Path) -> bool:
    resolved = path.resolve()
    for allowed in settings.allowed_paths_list:
        allowed_path = Path(allowed).resolve()
        try:
            resolved.relative_to(allowed_path)
            return True
        except ValueError:
            continue
    return False


def resolve_media_path(download: Download) -> Path:
    if download.status != DownloadStatus.COMPLETED.value:
        raise MediaForbiddenError("Media is only available for completed downloads")

    candidates: list[Path] = []
    if download.filepath:
        candidates.append(Path(download.filepath))
    if download.filename:
        candidates.append(Path(download.output_path) / download.filename)

    if not candidates:
        raise MediaNotFoundError("No file path recorded for this download")

    for candidate in candidates:
        if not candidate.exists() or not candidate.is_file():
            continue
        if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
        if not _is_under_allowed(candidate):
            raise MediaForbiddenError("File path is not allowed")
        return candidate.resolve()

    raise MediaNotFoundError("Media file not found on disk")


def guess_media_type(path: Path) -> str:
    return MIME_TYPES.get(path.suffix.lower(), "application/octet-stream")
