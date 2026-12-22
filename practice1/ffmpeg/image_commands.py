"""FFmpeg operations for images (Practice 1).

Like video_commands.py, this file runs in both containers, so every command is
written once.
"""

import re
import subprocess
from pathlib import Path

from ffmpeg.common import CHROMA_FORMATS, check_number, run

TIMEOUT_SECONDS = 30
ALGORITHMS = ("bicubic", "neighbor", "bilinear", "lanczos")
ENCODERS = {
    # Both 4:2:0: with 4:4:4 the JPEG would need twice the bytes
    "jpeg": ["-pix_fmt", "yuvj420p", "-qmax", "255"],
    "jpeg2000": ["-c:v", "jpeg2000", "-pix_fmt", "yuv420p"],
}


def _ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return run(["ffmpeg", "-nostdin", "-y", *args], TIMEOUT_SECONDS)


def resize(source: Path, output: Path, factor: int, algorithm: str) -> None:
    """Make an image smaller by a whole factor."""
    factor = int(check_number(factor, 1, 16, "factor"))
    if algorithm not in ALGORITHMS:
        raise ValueError("unknown scaling algorithm")
    _ffmpeg("-i", str(source), "-vf", f"scale=iw/{factor}:ih/{factor}",
            "-sws_flags", algorithm, str(output))


def chroma(source: Path, output: Path, subsampling: str) -> None:
    """Apply a chroma subsampling and go back to RGB."""
    if subsampling not in CHROMA_FORMATS:
        raise ValueError("unknown chroma subsampling")
    _ffmpeg("-i", str(source), "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2,"
            f"format={CHROMA_FORMATS[subsampling]},format=rgb24", str(output))


def encode(source: Path, output: Path, codec: str, quality: int) -> None:
    """Encode as JPEG or JPEG2000. A higher quality number is a smaller file."""
    if codec not in ENCODERS:
        raise ValueError("unknown codec")
    quality = int(check_number(quality, 1, 255, "quality"))
    _ffmpeg("-i", str(source), *ENCODERS[codec], "-q:v", str(quality), str(output))


def parse_metric(pattern: str, log: str) -> float:
    """Find a result in the log of a quality filter ("inf" is possible)."""
    match = re.search(pattern + r"(inf|\d+(?:\.\d+)?)", log)
    if not match:
        raise ValueError("could not read the quality metrics")
    return float(match.group(1))


def metrics(source: Path, reference_path: str) -> dict:
    """PSNR (null if both images are identical) and SSIM."""
    def compare(name: str) -> str:
        return _ffmpeg("-i", str(source), "-i", str(reference_path),
                       "-lavfi", name, "-f", "null", "-").stderr

    psnr = parse_metric("average:", compare("psnr"))
    ssim = parse_metric("All:", compare("ssim"))
    return {
        "psnr_db": None if psnr == float("inf") else round(psnr, 2),
        "ssim": round(ssim, 4),
    }


READERS = {"metrics": metrics}
WRITERS = {"resize": resize, "chroma": chroma, "encode": encode}
