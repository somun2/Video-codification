"""Video features of Seminar 2: run FFmpeg operations and read the results."""

import logging
import os
import subprocess
from fractions import Fraction
from pathlib import Path

import httpx

from ffmpeg.video_commands import TIMEOUT_SECONDS, run_operation

logger = logging.getLogger(__name__)


class VideoTimeout(Exception):
    """FFmpeg needed too much time."""


class VideoFailed(Exception):
    """FFmpeg could not process the video."""


def run_video_operation(
    name: str, source: Path, output: Path | None = None, **params
) -> dict:
    """Run a video operation in the FFmpeg container (or locally if unset).

    Raise ValueError when the request is wrong for this video.
    """
    service_url = os.getenv("FFMPEG_SERVICE_URL")
    if not service_url:
        try:
            return run_operation(name, source, output, params)
        except subprocess.TimeoutExpired as exc:
            raise VideoTimeout(name) from exc
        except subprocess.CalledProcessError as exc:
            logger.error("FFmpeg failed in %s: %s", name, exc.stderr)
            raise VideoFailed(name) from exc

    try:
        response = httpx.post(
            f"{service_url}/video/{name}",
            json={
                "input_path": str(source),
                "output_path": str(output) if output else None,
                "params": params,
            },
            # One operation can run two FFmpeg commands.
            timeout=2 * TIMEOUT_SECONDS + 10,
        )
    except httpx.TimeoutException as exc:
        raise VideoTimeout(name) from exc
    except httpx.HTTPError as exc:
        raise VideoFailed(name) from exc

    if response.status_code == 400:
        raise ValueError(response.json()["error"])
    if response.status_code == 504:
        raise VideoTimeout(name)
    if response.status_code != 200:
        logger.error("Worker failed in %s: %s", name, response.text)
        raise VideoFailed(name)
    return response.json()


def _int_or_none(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _fps(rate: str) -> float | None:
    """Turn the ffprobe fraction ("30000/1001") into a number."""
    try:
        return round(float(Fraction(rate)), 3)
    except (ValueError, ZeroDivisionError):
        return None


def video_stream(probe: dict) -> dict | None:
    """Return the first video stream. The cover of a song does not count."""
    for stream in probe.get("streams", []):
        is_cover = stream.get("disposition", {}).get("attached_pic")
        if stream.get("codec_type") == "video" and not is_cover:
            return stream
    return None


def summarize_info(probe: dict) -> dict:
    """Pick the relevant data of a video from the ffprobe output."""
    stream = video_stream(probe)
    container = probe["format"]
    level = stream.get("level", 0)
    return {
        "container": container["format_name"],
        "duration_seconds": round(float(container.get("duration", 0)), 3),
        "size_bytes": int(container["size"]),
        "bitrate_bps": _int_or_none(container.get("bit_rate")),
        "video_codec": stream["codec_name"],
        "profile": stream.get("profile"),
        # H.264 stores level 5.1 as 51. Other codecs use other scales.
        "level": (
            f"{level / 10:.1f}"
            if stream["codec_name"] == "h264" and level > 0
            else None
        ),
        "width": stream["width"],
        "height": stream["height"],
        "fps": _fps(stream.get("avg_frame_rate", "0/0")),
        "pix_fmt": stream.get("pix_fmt"),
        "video_bitrate_bps": _int_or_none(stream.get("bit_rate")),
        "frame_count": _int_or_none(stream.get("nb_frames")),
    }


def summarize_tracks(probe: dict) -> dict:
    """List the type and the codec of every track."""
    tracks = [
        {
            "index": stream["index"],
            "type": stream.get("codec_type", "unknown"),
            "codec": stream.get("codec_name", "unknown"),
            "channels": stream.get("channels"),
            "bitrate_bps": _int_or_none(stream.get("bit_rate")),
        }
        for stream in probe["streams"]
    ]
    return {"track_count": len(tracks), "tracks": tracks}


def summarize_gop(data: dict) -> dict:
    """Turn the ffprobe frame list into a sequence and totals per type."""
    frames = [
        {"type": frame["pict_type"], "size_bytes": int(frame["pkt_size"])}
        for frame in data.get("frames", [])
    ]
    by_type = {}
    for kind in "IPB":
        sizes = [f["size_bytes"] for f in frames if f["type"] == kind]
        by_type[kind] = {
            "count": len(sizes),
            "total_bytes": sum(sizes),
            "average_bytes": round(sum(sizes) / len(sizes)) if sizes else 0,
        }
    return {
        "frame_count": len(frames),
        "total_bytes": sum(f["size_bytes"] for f in frames),
        "sequence": "".join(f["type"] for f in frames),
        "by_type": by_type,
        "frames": frames,
    }
