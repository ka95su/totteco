import asyncio
import logging
import subprocess
import threading

from app.config import settings

logger = logging.getLogger(__name__)


def _get_ytdlp_version() -> str:
    try:
        result = subprocess.run(
            ["yt-dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _pip_upgrade_ytdlp() -> None:
    before = _get_ytdlp_version()
    logger.info("yt-dlp version before update: %s", before)
    result = subprocess.run(
        ["pip", "install", "-U", "yt-dlp[default]"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    after = _get_ytdlp_version()
    if result.returncode == 0:
        logger.info("yt-dlp updated: %s -> %s", before, after)
    else:
        logger.warning(
            "yt-dlp update failed (continuing with %s): %s",
            before,
            result.stderr.strip() or result.stdout.strip(),
        )


async def update_ytdlp_on_startup() -> None:
    if not settings.ytdlp_update_on_start:
        logger.info("yt-dlp startup update disabled")
        return
    try:
        await asyncio.to_thread(_pip_upgrade_ytdlp)
    except Exception as e:
        logger.warning("yt-dlp startup update error (continuing): %s", e)


_update_lock = threading.Lock()


def get_ytdlp_version() -> str:
    return _get_ytdlp_version()


def update_ytdlp() -> dict:
    """Run pip upgrade; returns before/after versions. Raises RuntimeError on failure."""
    if not _update_lock.acquire(blocking=False):
        raise RuntimeError("yt-dlp update already in progress")
    try:
        before = _get_ytdlp_version()
        result = subprocess.run(
            ["pip", "install", "-U", "yt-dlp[default]"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        after = _get_ytdlp_version()
        if result.returncode != 0:
            raise RuntimeError(
                (result.stderr.strip() or result.stdout.strip() or "pip install failed")[-500:]
            )
        logger.info("yt-dlp updated via UI: %s -> %s", before, after)
        return {"before": before, "after": after, "updated": before != after}
    finally:
        _update_lock.release()
