from pathlib import Path


def is_bad_title(value: str | None) -> bool:
    if not value or not value.strip():
        return True
    stripped = value.strip()
    if stripped.startswith(("http://", "https://")):
        return True
    return False


def _stem_from_path(filepath: str | None, filename: str | None) -> str | None:
    if filepath:
        stem = Path(filepath).stem
        if stem:
            return stem
    if filename:
        stem = Path(filename).stem
        if stem:
            return stem
    return None


def resolve_title(
    title: str | None,
    filepath: str | None = None,
    filename: str | None = None,
    url: str | None = None,
) -> str | None:
    if not is_bad_title(title):
        return title.strip() if title else None

    stem = _stem_from_path(filepath, filename)
    if stem:
        return stem

    if url and not is_bad_title(url):
        return url

    return None


def sanitize_thumbnail(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    stripped = value.strip()
    if not stripped.startswith(("http://", "https://")):
        return None
    return stripped
