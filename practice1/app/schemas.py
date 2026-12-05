from pydantic import BaseModel, Field


class RGBInput(BaseModel):
    r: float = Field(..., ge=0, le=255, description="Red channel (0-255)")
    g: float = Field(..., ge=0, le=255, description="Green channel (0-255)")
    b: float = Field(..., ge=0, le=255, description="Blue channel (0-255)")


class YUVOutput(BaseModel):
    y: float
    cb: float
    cr: float


class JPEGEncodeResponse(BaseModel):
    width: int
    height: int
    quality: int
    raw_bytes: int
    rle_pairs: int
    estimated_bytes: int
    psnr_db: float | None

class CodecResult(BaseModel):
    codec: str
    quality_param: int
    size_bytes: int
    psnr_db: float | None
    ssim: float


class BattleResponse(BaseModel):
    target_size_bytes: int
    jpeg: CodecResult
    jpeg2000: CodecResult
    winner: str
    