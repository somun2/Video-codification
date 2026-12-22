"""Video endpoints of Seminar 2, and the converter of Practice 2."""

import asyncio
import os
import tempfile
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.jobs import run_limited
from app.schemas import ChromaComparison, GopResponse, TrackList, VideoInfo
from ffmpeg.video_commands import CODECS
from services.ffmpeg_client import FFmpegFailed, FFmpegTimeout
from services.video import (
    run_video_operation,
    summarize_gop,
    summarize_info,
    summarize_tracks,
    video_stream,
)

MAX_VIDEO_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_VIDEO_PIXELS = 4096 * 2304       # A bit more than 4K
CHUNK_SIZE = 1024 * 1024

# FFmpeg uses all the CPU cores for one video, so more jobs only slow it down.
_video_semaphore = asyncio.Semaphore(2)

# Samples per pixel (Y + U + V) compared with 4:4:4, which has 3
RAW_PERCENT = {"4:4:4": 100.0, "4:2:2": 66.7, "4:2:0": 50.0}

router = APIRouter(prefix="/video", tags=["video (Seminar 2)"])


async def _run(name: str, source: Path, output: Path | None = None, **params):
    """Run a video operation and turn its errors into HTTP errors."""
    try:
        return await run_limited(
            _video_semaphore, run_video_operation, name, source, output, **params
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid request: {exc}.")
    except FFmpegTimeout:
        raise HTTPException(
            status_code=504,
            detail="Processing took too long. Try a shorter duration.",
        )
    except FFmpegFailed:
        raise HTTPException(status_code=500, detail="Video processing failed.")


@dataclass
class VideoInput:
    """The video of a request and the temporary folder for its results."""

    path: Path
    probe: dict
    work_dir: Path


async def _save_upload(file: UploadFile, target: Path) -> None:
    """Write the upload to disk in chunks, with a size limit."""
    total = 0
    with target.open("wb") as out:
        while chunk := await file.read(CHUNK_SIZE):
            total += len(chunk)
            if total > MAX_VIDEO_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="File exceeds maximum allowed size of "
                           f"{MAX_VIDEO_BYTES // (1024 * 1024)} MB.",
                )
            out.write(chunk)
    if total == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")


async def _video_input(
    # Not "UploadFile | None": /docs would not show a button to choose a file.
    file: Annotated[
        UploadFile,
        File(description="A video. Leave it empty to use Big Buck Bunny."),
    ] = None,
) -> AsyncIterator[VideoInput]:
    """Prepare the uploaded video, or Big Buck Bunny if there is no upload.

    The code after yield runs when the response is already sent, so the
    temporary folder still exists while the result is downloaded.
    """
    with tempfile.TemporaryDirectory(dir=os.getenv("SHARED_DATA_DIR")) as tmp:
        work_dir = Path(tmp)
        if file is not None:
            path = work_dir / "upload"
            await _save_upload(file, path)
        else:
            path = Path(os.getenv("SAMPLE_VIDEO", ""))
            if not path.is_file():
                raise HTTPException(
                    status_code=400,
                    detail="Upload a video: Big Buck Bunny is not installed.",
                )

        try:
            probe = await run_limited(
                _video_semaphore, run_video_operation, "probe", path
            )
        except FFmpegFailed:
            probe = {}
        except FFmpegTimeout:
            raise HTTPException(status_code=504, detail="Reading took too long.")
        stream = video_stream(probe)
        if stream is None:
            raise HTTPException(
                status_code=400, detail="Uploaded file is not a valid video."
            )
        if stream["width"] * stream["height"] > MAX_VIDEO_PIXELS:
            raise HTTPException(
                status_code=400, detail="Video resolution exceeds safety limits."
            )
        yield VideoInput(path=path, probe=probe, work_dir=work_dir)


@dataclass
class Clip:
    """The part of the video to process."""

    start: float
    duration: float


def _clip_of(default_duration: float):
    """Create the start and duration parameters of an endpoint."""

    def dependency(
        video: Annotated[VideoInput, Depends(_video_input)],
        start: Annotated[
            float, Query(ge=0, le=86400, description="First second to use")
        ] = 0,
        duration: Annotated[
            float, Query(ge=0.5, le=60, description="Seconds to process")
        ] = default_duration,
    ) -> Clip:
        length = float(video.probe["format"].get("duration", 0))
        if length and start >= length:
            raise HTTPException(
                status_code=400, detail="start is after the end of the video."
            )
        return Clip(start, duration)

    return dependency


Video = Annotated[VideoInput, Depends(_video_input)]
ShortClip = Annotated[Clip, Depends(_clip_of(5))]
LongClip = Annotated[Clip, Depends(_clip_of(20))]
Height = Annotated[
    int, Query(ge=144, le=2160, description="Maximum output height")
]
Codec = Literal["vp8", "vp9", "h265", "av1"]
Bitrate = Annotated[
    int, Query(ge=50, le=50000, description="Average video bitrate in kb/s")
]
MP4 = {200: {"content": {"video/mp4": {}}}}
MP4_OR_WEBM = {200: {"content": {"video/mp4": {}, "video/webm": {}}}}


async def _video_response(
    name: str, video: VideoInput, clip: Clip, suffix: str = ".mp4", **params
) -> FileResponse:
    """Run an operation that writes a video, and return that video."""
    output = video.work_dir / f"{name}{suffix}"
    await _run(
        name, video.path, output,
        start=clip.start, duration=clip.duration, **params,
    )
    return FileResponse(
        output, media_type=f"video/{suffix[1:]}", filename=output.name
    )


@router.post("/resize", response_class=FileResponse, responses=MP4)
async def resize(
    video: Video,
    clip: ShortClip,
    height: Annotated[int, Query(ge=144, le=2160)] = 360,
    width: Annotated[
        int | None,
        Query(ge=144, le=4096, description="Empty: keep the aspect ratio"),
    ] = None,
):
    """Exercise 2: change the resolution. Odd sizes are rounded down."""
    return await _video_response(
        "resize", video, clip, height=height, width=width
    )


@router.post("/chroma", response_class=FileResponse, responses=MP4)
async def chroma(
    video: Video,
    clip: ShortClip,
    subsampling: Literal["4:4:4", "4:2:2", "4:2:0"] = "4:2:0",
    height: Height = 720,
):
    """Exercise 3: change the chroma subsampling.

    Many players and browsers only support 4:2:0. Use VLC for the others.
    """
    return await _video_response(
        "chroma", video, clip, subsampling=subsampling, height=height
    )


@router.post("/chroma/compare", response_model=ChromaComparison)
async def compare_chroma(video: Video, clip: ShortClip, height: Height = 720):
    """Exercise 3: encode the same clip three times and compare the sizes."""
    sizes = {}
    for index, subsampling in enumerate(RAW_PERCENT):
        result = await _run(
            "chroma", video.path, video.work_dir / f"chroma_{index}.mp4",
            start=clip.start, duration=clip.duration,
            height=height, subsampling=subsampling,
        )
        sizes[subsampling] = result["size_bytes"]
    return {
        "height": min(height, video_stream(video.probe)["height"]),
        "duration_seconds": clip.duration,
        "results": [
            {
                "subsampling": subsampling,
                "size_bytes": size,
                "percent_of_444": round(100 * size / sizes["4:4:4"], 1),
                "raw_percent_of_444": RAW_PERCENT[subsampling],
            }
            for subsampling, size in sizes.items()
        ],
    }


@router.post("/info", response_model=VideoInfo)
async def info(video: Video):
    """Exercise 4: return the relevant data of a video."""
    return summarize_info(video.probe)


@router.post("/container", response_class=FileResponse, responses=MP4)
async def container(video: Video, clip: LongClip, height: Height = 720):
    """Exercise 5: cut the video (20 s by default) and package four tracks.

    The tracks are H.264 video, AAC mono, MP3 stereo and AC3.
    """
    return await _video_response("container", video, clip, height=height)


@router.post("/tracks", response_model=TrackList)
async def tracks(video: Video):
    """Exercise 6: count the tracks and give the type and codec of each."""
    return summarize_tracks(video.probe)


@router.post("/motion-vectors", response_class=FileResponse, responses=MP4)
async def motion_vectors(video: Video, clip: ShortClip, height: Height = 720):
    """Exercise 7: draw the macroblocks (grid) and motion vectors (arrows)."""
    return await _video_response("motion_vectors", video, clip, height=height)


@router.post("/histogram", response_class=FileResponse, responses=MP4)
async def histogram(video: Video, clip: ShortClip):
    """Exercise 8: show the video next to its Y, U and V histograms."""
    return await _video_response("histogram", video, clip)


@router.post("/gop", response_model=GopResponse)
async def gop(
    video: Video,
    clip: ShortClip,
    g: Annotated[
        int | None, Query(ge=1, le=300, description="GOP size (-g)")
    ] = None,
    bf: Annotated[
        int | None, Query(ge=0, le=16, description="B-frames in a row (-bf)")
    ] = None,
    height: Height = 720,
):
    """Exercise 9: return the type (I, P, B) and the size of every frame.

    Without g and bf the video is analyzed as it is. With both, the clip is
    encoded with these values first.
    """
    if (g is None) != (bf is None):
        raise HTTPException(status_code=400, detail="Use g and bf together.")
    path, start = video.path, clip.start
    if g is not None:
        path, start = video.work_dir / "gop.mp4", 0
        await _run(
            "encode_gop", video.path, path, start=clip.start,
            duration=clip.duration, height=height, g=g, bf=bf,
        )
    data = await _run("frames", path, start=start, duration=clip.duration)
    return {"g": g, "bf": bf, **summarize_gop(data)}


@router.post("/convert", response_class=FileResponse, responses=MP4_OR_WEBM)
async def convert(video: Video, clip: ShortClip, codec: Codec,
                  height: Height = 720, bitrate_kbps: Bitrate = 2000):
    """Practice 2, exercise 2: convert to VP8, VP9 (WebM), H.265 or AV1 (MP4).

    It answers when the video is ready. For long clips use POST /jobs/convert.
    """
    return await _video_response(
        "convert", video, clip, suffix=CODECS[codec][2], codec=codec,
        height=height, bitrate_kbps=bitrate_kbps,
    )


@router.post(
    "/thumbnail", response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def thumbnail(
    video: Video,
    at: Annotated[
        float, Query(ge=0, le=86400, description="Second of the frame")
    ] = 0,
    height: Annotated[
        int, Query(ge=144, le=1080, description="Maximum JPEG height")
    ] = 360,
):
    """Issue #1: return the frame at second `at` as a JPEG."""
    length = float(video.probe["format"].get("duration", 0))
    if length and at >= length:
        raise HTTPException(
            status_code=400, detail="at is after the end of the video."
        )
    output = video.work_dir / "thumbnail.jpg"
    await _run("thumbnail", video.path, output, at=at, height=height)
    return FileResponse(output, media_type="image/jpeg", filename=output.name)
