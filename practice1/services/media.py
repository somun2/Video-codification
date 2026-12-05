import os
import subprocess

import httpx

CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}


def _ffmpeg_service_url() -> str | None:
    return os.getenv("FFMPEG_SERVICE_URL")


def resize_image(
    input_path: str,
    output_path: str,
    factor: int,
    algorithm: str = "bicubic",
) -> None:
    """Downscale an image using the FFmpeg container (or local FFmpeg if unset)."""
    service_url = _ffmpeg_service_url()
    if service_url:
        resp = httpx.post(
            f"{service_url}/resize",
            json={
                "input_path": str(input_path),
                "output_path": str(output_path),
                "factor": factor,
                "algorithm": algorithm,
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        return

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-vf",
            f"scale=iw/{factor}:ih/{factor}",
            "-sws_flags",
            algorithm,
            str(output_path),
        ],
        check=True,
    )


def chroma_subsample_image(
    input_path: str,
    output_path: str,
    subsampling: str = "4:2:0",
) -> None:
    """Apply YUV chroma subsampling using the FFmpeg container (or local FFmpeg)."""
    service_url = _ffmpeg_service_url()
    if service_url:
        resp = httpx.post(
            f"{service_url}/chroma",
            json={
                "input_path": str(input_path),
                "output_path": str(output_path),
                "subsampling": subsampling,
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        return

    pix_fmt = CHROMA_FORMATS[subsampling]
    vf = f"scale=trunc(iw/2)*2:trunc(ih/2)*2,format={pix_fmt},format=rgb24"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-vf",
            vf,
            str(output_path),
        ],
        check=True,
    )