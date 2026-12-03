import subprocess


def resize_image(
    input_path: str,
    output_path: str,
    factor: int,
    algorithm: str = "bicubic",
) -> None:
    """Downscale an image by `factor` using FFmpeg."""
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