"""Run FFmpeg operations in the ffmpeg container, or locally without Docker."""

import logging
import os
import subprocess
from pathlib import Path

import httpx

from ffmpeg.operations import run_operation
from ffmpeg.video_commands import TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


class FFmpegTimeout(Exception):
    """FFmpeg needed too much time."""


class FFmpegFailed(Exception):
    """FFmpeg could not process the file."""


def run_ffmpeg(name: str, source: Path | str, output: Path | str | None = None,
               **params) -> dict:
    """Run an operation such as "video/resize".

    Raise ValueError when the request is wrong for this file.
    """
    service_url = os.getenv("FFMPEG_SERVICE_URL")
    if service_url:
        return _run_in_worker(service_url, name, source, output, params)
    try:
        return run_operation(
            name, Path(source), Path(output) if output else None, params
        )
    except subprocess.TimeoutExpired as exc:
        raise FFmpegTimeout(name) from exc
    except subprocess.CalledProcessError as exc:
        logger.error("FFmpeg failed in %s: %s", name, exc.stderr)
        raise FFmpegFailed(name) from exc


def _run_in_worker(service_url: str, name: str, source, output,
                   params: dict) -> dict:
    try:
        response = httpx.post(
            f"{service_url}/{name}",
            json={
                "input_path": str(source),
                "output_path": str(output) if output else None,
                "params": params,
            },
            # One operation can run two FFmpeg commands.
            timeout=2 * TIMEOUT_SECONDS + 10,
        )
    except httpx.TimeoutException as exc:
        raise FFmpegTimeout(name) from exc
    except httpx.HTTPError as exc:
        raise FFmpegFailed(name) from exc

    if response.status_code == 400:
        raise ValueError(response.json()["error"])
    if response.status_code == 504:
        raise FFmpegTimeout(name)
    if response.status_code != 200:
        logger.error("Worker failed in %s: %s", name, response.text)
        raise FFmpegFailed(name)
    return response.json()
