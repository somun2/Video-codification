import os
import subprocess
import re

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

def encode_with_codec(
    input_path: str,
    output_path: str,
    codec: str,
    quality: int,
) -> None:
    """Encode an image as JPEG or JPEG2000 at a given FFmpeg -q:v value."""
    service_url = _ffmpeg_service_url()
    if service_url:
        resp = httpx.post(
            f"{service_url}/encode",
            json={
                "input_path": str(input_path),
                "output_path": str(output_path),
                "codec": codec,
                "quality": quality,
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        return

    if codec == "jpeg":
        cmd = [
            "ffmpeg", "-y", "-i", str(input_path),
            "-pix_fmt", "yuvj420p",
            "-qmax", "255", "-q:v", str(quality),
            str(output_path),
        ]
    elif codec == "jpeg2000":
        cmd = [
            "ffmpeg", "-y", "-i", str(input_path),
            "-c:v", "jpeg2000", "-pix_fmt", "yuv420p",
            "-q:v", str(quality),
            str(output_path),
        ]
    else:
        raise ValueError(f"Unsupported codec: {codec}")

    subprocess.run(cmd, check=True, capture_output=True, text=True)


def parse_psnr_ssim(psnr_stderr: str, ssim_stderr: str) -> tuple[float | None, float]:
    """Extract average PSNR (dB) and All SSIM from FFmpeg filter stderr logs."""
    psnr_match = re.search(r"average:(\d+(?:\.\d+)?|inf)", psnr_stderr)
    ssim_match = re.search(r"All:(\d+(?:\.\d+)?)", ssim_stderr)

    if not psnr_match or not ssim_match:
        raise ValueError("Could not parse PSNR/SSIM from FFmpeg output")

    raw_psnr = psnr_match.group(1)
    psnr_val = None if raw_psnr == "inf" else round(float(raw_psnr), 2)
    ssim_val = round(float(ssim_match.group(1)), 4)
    return psnr_val, ssim_val


def compute_quality_metrics(
    reference_path: str,
    distorted_path: str,
) -> tuple[float | None, float]:
    """Compute PSNR and SSIM between a reference and compressed image."""
    service_url = _ffmpeg_service_url()
    if service_url:
        resp = httpx.post(
            f"{service_url}/metrics",
            json={
                "reference_path": str(reference_path),
                "distorted_path": str(distorted_path),
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        return parse_psnr_ssim(payload["psnr_stderr"], payload["ssim_stderr"])

    psnr_res = subprocess.run(
        ["ffmpeg", "-i", str(distorted_path), "-i", str(reference_path), "-lavfi", "psnr", "-f", "null", "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    ssim_res = subprocess.run(
        ["ffmpeg", "-i", str(distorted_path), "-i", str(reference_path), "-lavfi", "ssim", "-f", "null", "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    return parse_psnr_ssim(psnr_res.stderr, ssim_res.stderr)