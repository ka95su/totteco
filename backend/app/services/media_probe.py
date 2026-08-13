import json
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def probe_media(filepath: str) -> dict:
    """Return width/height/vcodec/acodec/fps/vbr/abr/tbr/filesize from ffprobe, or {}."""
    path = Path(filepath)
    if not path.is_file():
        return {}

    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_streams",
                "-show_format",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.debug("ffprobe failed for %s: %s", filepath, exc)
        return {}

    if result.returncode != 0 or not result.stdout.strip():
        return {}

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {}

    video = next((s for s in data.get("streams") or [] if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams") or [] if s.get("codec_type") == "audio"), None)
    fmt = data.get("format") or {}

    out: dict = {}
    if video:
        if video.get("width"):
            out["width"] = int(video["width"])
        if video.get("height"):
            out["height"] = int(video["height"])
        if video.get("codec_name"):
            out["vcodec"] = str(video["codec_name"])
        fps = _parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        if fps is not None:
            out["fps"] = fps
        vbr = _bitrate_kbps(video.get("bit_rate"))
        if vbr is not None:
            out["vbr"] = vbr

    if audio:
        if audio.get("codec_name"):
            out["acodec"] = str(audio["codec_name"])
        abr = _bitrate_kbps(audio.get("bit_rate"))
        if abr is not None:
            out["abr"] = abr

    tbr = _bitrate_kbps(fmt.get("bit_rate"))
    if tbr is not None:
        out["tbr"] = tbr

    size = fmt.get("size")
    if size not in (None, "", "N/A"):
        try:
            out["filesize"] = int(size)
        except (TypeError, ValueError):
            pass

    return out


def _parse_fps(value: str | None) -> float | None:
    if not value or value in ("0/0", "N/A"):
        return None
    if "/" in value:
        num_s, den_s = value.split("/", 1)
        try:
            num, den = float(num_s), float(den_s)
        except ValueError:
            return None
        if den == 0:
            return None
        return num / den
    try:
        return float(value)
    except ValueError:
        return None


def _bitrate_kbps(value) -> float | None:
    if value in (None, "", "N/A"):
        return None
    try:
        bps = float(value)
    except (TypeError, ValueError):
        return None
    if bps <= 0:
        return None
    return bps / 1000.0
