import shutil
from pathlib import Path

from services.media import compute_quality_metrics, encode_with_codec


def _find_best_quality(
    input_path: Path,
    work_dir: Path,
    codec: str,
    ext: str,
    min_q: int,
    max_q: int,
    target_size_bytes: int,
) -> dict:
    """Binary search FFmpeg -q:v to get as close as possible to target_size_bytes."""
    trial_path = work_dir / f"trial_{codec}.{ext}"
    best_path = work_dir / f"best_{codec}.{ext}"

    low, high = min_q, max_q
    best_q = low
    best_size = 0
    best_diff = float("inf")

    while low <= high:
        mid = (low + high) // 2
        encode_with_codec(str(input_path), str(trial_path), codec=codec, quality=mid)
        size = trial_path.stat().st_size
        diff = abs(size - target_size_bytes)

        if diff < best_diff:
            best_diff = diff
            best_q = mid
            best_size = size
            shutil.copyfile(trial_path, best_path)

        # Higher -q:v => smaller file size
        if size > target_size_bytes:
            low = mid + 1
        elif size < target_size_bytes:
            high = mid - 1
        else:
            break

    psnr_db, ssim = compute_quality_metrics(str(input_path), str(best_path))
    return {
        "codec": codec,
        "quality_param": best_q,
        "size_bytes": best_size,
        "psnr_db": psnr_db,
        "ssim": ssim,
    }


def run_codec_battle(
    input_path: Path,
    work_dir: Path,
    target_size_bytes: int,
) -> dict:
    """Compare JPEG vs JPEG2000 at a target file size and return metrics."""
    jpeg_res = _find_best_quality(
        input_path=input_path,
        work_dir=work_dir,
        codec="jpeg",
        ext="jpg",
        min_q=2,
        max_q=255,
        target_size_bytes=target_size_bytes,
    )
    jp2_res = _find_best_quality(
        input_path=input_path,
        work_dir=work_dir,
        codec="jpeg2000",
        ext="jp2",
        min_q=1,
        max_q=200,
        target_size_bytes=target_size_bytes,
    )

    jpeg_psnr = float("inf") if jpeg_res["psnr_db"] is None else jpeg_res["psnr_db"]
    jp2_psnr = float("inf") if jp2_res["psnr_db"] is None else jp2_res["psnr_db"]

    if jp2_psnr > jpeg_psnr:
        winner = "jpeg2000"
    elif jpeg_psnr > jp2_psnr:
        winner = "jpeg"
    else:
        winner = "tie"

    return {
        "target_size_bytes": target_size_bytes,
        "jpeg": jpeg_res,
        "jpeg2000": jp2_res,
        "winner": winner,
    }