"""Image features of Practice 1: small names for the FFmpeg operations."""

from services.ffmpeg_client import run_ffmpeg


def resize_image(input_path: str, output_path: str, factor: int,
                 algorithm: str = "bicubic") -> None:
    """Downscale an image by a whole factor."""
    run_ffmpeg("image/resize", input_path, output_path,
               factor=factor, algorithm=algorithm)


def chroma_subsample_image(input_path: str, output_path: str,
                           subsampling: str = "4:2:0") -> None:
    """Apply YUV chroma subsampling."""
    run_ffmpeg("image/chroma", input_path, output_path, subsampling=subsampling)


def encode_with_codec(input_path: str, output_path: str, codec: str,
                      quality: int) -> None:
    """Encode an image as JPEG or JPEG2000 at a given FFmpeg -q:v value."""
    run_ffmpeg("image/encode", input_path, output_path,
               codec=codec, quality=quality)


def compute_quality_metrics(
    reference_path: str, distorted_path: str
) -> tuple[float | None, float]:
    """Return the PSNR and SSIM between a reference and a compressed image."""
    result = run_ffmpeg("image/metrics", distorted_path,
                        reference_path=str(reference_path))
    return result["psnr_db"], result["ssim"]
