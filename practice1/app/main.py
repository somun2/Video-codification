import io
import os
import math
import tempfile
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError

from app.schemas import JPEGEncodeResponse, RGBInput, YUVOutput, BattleResponse
from services.color import ColorTranslator
from services.jpeg import encode_decode_mini_jpeg
from services.media import chroma_subsample_image, resize_image
from services.battle import run_codec_battle

app = FastAPI(
    title="JPEG as a Service",
    description="Video Codification P1 - Image processing and JPEG compression API",
    version="0.2.0",
)

translator = ColorTranslator()

SHARED_DATA_DIR = os.getenv("SHARED_DATA_DIR")


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


@app.post("/color/rgb-to-yuv", response_model=YUVOutput)
def rgb_to_yuv(color: RGBInput) -> YUVOutput:
    """Convert an RGB triplet to YUV (YCbCr)."""
    y, cb, cr = translator.rgb_to_yuv([color.r, color.g, color.b])
    return YUVOutput(y=y, cb=cb, cr=cr)


@app.post(
    "/image/resize",
    responses={200: {"content": {"image/png": {}}}},
)
async def image_resize(
    file: UploadFile = File(...),
    factor: int = Query(2, ge=1, le=16, description="Downscale factor"),
    algorithm: Literal["bicubic", "neighbor", "bilinear", "lanczos"] = Query(
        "bicubic",
        description="FFmpeg scaling algorithm",
    ),
) -> Response:
    """Resize an uploaded image using FFmpeg and return the PNG result."""
    contents = await file.read()
    with tempfile.TemporaryDirectory(dir=SHARED_DATA_DIR) as tmpdir:
        in_path = Path(tmpdir) / "input.png"
        out_path = Path(tmpdir) / "output.png"
        in_path.write_bytes(contents)

        try:
            resize_image(str(in_path), str(out_path), factor, algorithm)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"FFmpeg resize failed: {exc}")

        return Response(content=out_path.read_bytes(), media_type="image/png")


@app.post(
    "/image/chroma",
    responses={200: {"content": {"image/png": {}}}},
)
async def image_chroma(
    file: UploadFile = File(...),
    subsampling: Literal["4:4:4", "4:2:2", "4:2:0"] = Query(
        "4:2:0",
        description="Chroma subsampling mode",
    ),
) -> Response:
    """Apply chroma subsampling to an uploaded image and return the PNG result."""
    contents = await file.read()
    with tempfile.TemporaryDirectory(dir=SHARED_DATA_DIR) as tmpdir:
        in_path = Path(tmpdir) / "input.png"
        out_path = Path(tmpdir) / "output.png"
        in_path.write_bytes(contents)

        try:
            chroma_subsample_image(str(in_path), str(out_path), subsampling)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"FFmpeg chroma failed: {exc}")

        return Response(content=out_path.read_bytes(), media_type="image/png")


@app.post("/jpeg/encode", response_model=JPEGEncodeResponse)
async def jpeg_encode(
    file: UploadFile = File(...),
    quality: int = Query(50, ge=1, le=100, description="Mini-JPEG quality (1-100)"),
) -> JPEGEncodeResponse:
    """Encode and decode an uploaded image with mini-JPEG and return size and PSNR."""
    contents = await file.read()
    try:
        img = Image.open(io.BytesIO(contents)).convert("L")
    except UnidentifiedImageError:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    img_array = np.array(img, dtype=float)
    result = encode_decode_mini_jpeg(img_array, quality=quality)

    psnr = result["psnr"] if math.isfinite(result["psnr"]) else None
    height, width = img_array.shape

    return JPEGEncodeResponse(
        width=width,
        height=height,
        quality=quality,
        raw_bytes=width * height,
        rle_pairs=result["rle_pairs"],
        estimated_bytes=result["estimated_bytes"],
        psnr_db=psnr,
    )

@app.post("/battle", response_model=BattleResponse)
async def codec_battle(
    file: UploadFile = File(...),
    target_size_bytes: int = Query(
        50000,
        ge=1024,
        description="Target compressed file size in bytes (e.g., 46000 for ~46 KB)",
    ),
) -> BattleResponse:
    """Compare JPEG vs JPEG2000 at a target file size using PSNR and SSIM."""
    contents = await file.read()
    try:
        img = Image.open(io.BytesIO(contents)).convert("RGB")
    except UnidentifiedImageError:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    # Ensure even width/height so yuv420p JPEG2000 matches the reference dimensions
    w, h = img.size
    even_w, even_h = w - (w % 2), h - (h % 2)
    if even_w < 2 or even_h < 2:
        raise HTTPException(status_code=400, detail="Image is too small (minimum 2x2).")
    if (even_w, even_h) != (w, h):
        img = img.crop((0, 0, even_w, even_h))

    with tempfile.TemporaryDirectory(dir=SHARED_DATA_DIR) as tmpdir:
        work_dir = Path(tmpdir)
        ref_path = work_dir / "reference.png"
        img.save(ref_path, format="PNG")

        try:
            result = run_codec_battle(ref_path, work_dir, target_size_bytes)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Codec battle failed: {exc}")

        return BattleResponse(**result)

