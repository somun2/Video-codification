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


class VideoInfo(BaseModel):
    container: str
    duration_seconds: float
    size_bytes: int
    bitrate_bps: int | None
    video_codec: str
    profile: str | None
    level: str | None
    width: int
    height: int
    fps: float | None
    pix_fmt: str | None
    video_bitrate_bps: int | None
    frame_count: int | None


class Track(BaseModel):
    index: int
    type: str
    codec: str
    channels: int | None
    bitrate_bps: int | None


class TrackList(BaseModel):
    track_count: int
    tracks: list[Track]


class ChromaSize(BaseModel):
    subsampling: str
    size_bytes: int
    percent_of_444: float
    raw_percent_of_444: float = Field(description="The same without compression")


class ChromaComparison(BaseModel):
    height: int
    duration_seconds: float
    results: list[ChromaSize]


class FrameTypeTotal(BaseModel):
    count: int
    total_bytes: int
    average_bytes: int


class Frame(BaseModel):
    type: str
    size_bytes: int


class GopResponse(BaseModel):
    g: int | None = Field(description="GOP size used, null if not re-encoded")
    bf: int | None = Field(description="B-frames used, null if not re-encoded")
    frame_count: int
    total_bytes: int
    sequence: str = Field(description="Frame types in display order")
    by_type: dict[str, FrameTypeTotal]
    frames: list[Frame]


class JobStatus(BaseModel):
    id: str
    kind: str
    status: str = Field(description="queued, running, done or failed")
    step: str
    progress: float = Field(description="Percent")
    error: str | None
    result: dict | None = Field(description="Depends on the kind of job")
