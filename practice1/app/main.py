import asyncio
import io
import math
import os
import tempfile
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from app.jobs import run_limited
from app.schemas import BattleResponse, JPEGEncodeResponse, RGBInput, YUVOutput
from app.transcoding import router as jobs_router
from app.video import router as video_router
from services.battle import run_codec_battle
from services.color import ColorTranslator
from services.jobs import delete_leftovers
from services.jpeg import encode_decode_mini_jpeg
from services.media import chroma_subsample_image, resize_image

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_PIXELS = 16_000_000        # 16 MP (e.g., 4000x4000)
MAX_IMAGE_DIM = 4096                 # Max width or height
UPLOAD_CHUNK_SIZE = 1024 * 1024      # Read in 1 MB chunks
PNG = {200: {"content": {"image/png": {}}}}

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

MAX_CONCURRENT_JOBS = 8
_job_semaphore = asyncio.Semaphore(MAX_CONCURRENT_JOBS)


async def _run_limited(func, *args, **kwargs):
    """Run an image job with the image limit."""
    return await run_limited(_job_semaphore, func, *args, **kwargs)


async def _read_and_validate_image(file: UploadFile) -> tuple[bytes, Image.Image]:
    """Stream upload in chunks to enforce max size, then verify it is a safe image."""
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(UPLOAD_CHUNK_SIZE):
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        img = Image.open(io.BytesIO(data))
        if (
            img.width > MAX_IMAGE_DIM
            or img.height > MAX_IMAGE_DIM
            or (img.width * img.height) > MAX_IMAGE_PIXELS
        ):
            raise HTTPException(
                status_code=400,
                detail=f"Image dimensions ({img.width}x{img.height}) exceed safety limits.",
            )
        img = img.convert("RGB")
    except HTTPException:
        raise
    except Image.DecompressionBombError:
        raise HTTPException(status_code=400, detail="Image exceeds maximum allowed pixel count.")
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    return data, img


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Clean up before the server accepts requests."""
    delete_leftovers()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="JPEG as a Service",
    description="Video Codification P1 + S2 + P2 - Image and video processing API",
    version="0.4.0",
)
app.include_router(video_router)
app.include_router(jobs_router)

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


async def _transform_image(img: Image.Image, func, **params) -> Response:
    """Run an image operation on a temporary PNG and return the new PNG."""
    with tempfile.TemporaryDirectory(dir=SHARED_DATA_DIR) as tmp_dir:
        uid = uuid.uuid4().hex
        in_path = Path(tmp_dir) / f"{uid}_in.png"
        out_path = Path(tmp_dir) / f"{uid}_out.png"
        img.save(in_path, format="PNG")
        try:
            await _run_limited(func, str(in_path), str(out_path), **params)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=500, detail="Image processing failed.")
        return Response(content=out_path.read_bytes(), media_type="image/png")


@app.post("/image/resize", responses=PNG)
async def image_resize(
    file: UploadFile = File(...),
    factor: int = Query(2, ge=1, le=16),
    algorithm: Literal["bicubic", "bilinear", "lanczos", "neighbor"] = Query("bicubic"),
):
    """Make an image smaller by a whole factor."""
    _, img = await _read_and_validate_image(file)
    if img.width // factor < 1 or img.height // factor < 1:
        raise HTTPException(
            status_code=400,
            detail="Resize factor is too large for the uploaded image dimensions.",
        )
    return await _transform_image(
        img, resize_image, factor=factor, algorithm=algorithm
    )


@app.post("/image/chroma", responses=PNG)
async def image_chroma(
    file: UploadFile = File(...),
    subsampling: Literal["4:4:4", "4:2:2", "4:2:0"] = Query("4:2:0"),
):
    """Apply a chroma subsampling to an image."""
    _, img = await _read_and_validate_image(file)
    return await _transform_image(
        img, chroma_subsample_image, subsampling=subsampling
    )


@app.post("/jpeg/encode", response_model=JPEGEncodeResponse)
async def jpeg_encode(
    file: UploadFile = File(...),
    quality: int = Query(50, ge=1, le=100, description="Mini-JPEG quality (1-100)"),
) -> JPEGEncodeResponse:
    """Encode and decode an uploaded image with mini-JPEG and return size and PSNR."""
    _, img = await _read_and_validate_image(file)
    img_array = np.array(img.convert("L"), dtype=float)
    result = await _run_limited(encode_decode_mini_jpeg, img_array, quality)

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
        le=10_000_000,
        description="Target compressed file size in bytes (e.g., 46000 for ~46 KB)",
    ),
) -> BattleResponse:
    """Compare JPEG vs JPEG2000 at a target file size using PSNR and SSIM."""
    _, img = await _read_and_validate_image(file)

    # Ensure even width/height so yuv420p JPEG2000 matches the reference dimensions
    w, h = img.size
    even_w, even_h = w - (w % 2), h - (h % 2)
    if even_w < 2 or even_h < 2:
        raise HTTPException(status_code=400, detail="Image is too small (minimum 2x2).")
    if (even_w, even_h) != (w, h):
        img = img.crop((0, 0, even_w, even_h))

    with tempfile.TemporaryDirectory(dir=SHARED_DATA_DIR) as tmpdir:
        work_dir = Path(tmpdir)
        ref_path = work_dir / f"{uuid.uuid4().hex}_ref.png"
        img.save(ref_path, format="PNG")

        try:
            result = await _run_limited(run_codec_battle, ref_path, work_dir, target_size_bytes)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=500, detail="Codec battle failed.")

        return BattleResponse(**result)


# Last, because "/" matches every path that no endpoint above has.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
