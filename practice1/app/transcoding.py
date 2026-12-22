"""Endpoints of Practice 2: jobs for converting, Codec Wars and streaming.

A POST starts a job and answers at once with its id. GET /jobs/{id} gives the
progress and, at the end, the names of the files that can be downloaded.
"""

import shutil
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.schemas import JobStatus
from app.video import (
    Bitrate,
    Clip,
    Codec,
    Height,
    LongClip,
    ShortClip,
    Video,
    VideoInput,
)
from services.jobs import UPLOAD_NAME, Job, TooManyJobs, manager
from services.transcoding import (
    ClipRequest,
    codec_wars,
    convert_video,
    hls_ladder,
)
from services.video import video_stream

# Only results can be downloaded, not the upload or the internal files.
MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".m4s": "video/iso.segment",
    ".m3u8": "application/vnd.apple.mpegurl",
}

router = APIRouter(prefix="/jobs", tags=["jobs (Practice 2)"])


def _describe(job: Job) -> dict:
    return {
        "id": job.id,
        "kind": job.kind,
        "status": job.status,
        "step": job.step,
        "progress": job.progress,
        "error": job.error,
        "result": job.result,
    }


def _start(kind: str, work: Callable[..., dict], video: VideoInput,
           clip: Clip, *args) -> dict:
    """Create a job that owns its copy of the upload, and queue it."""
    try:
        job = manager.create(kind)
    except TooManyJobs:
        raise HTTPException(
            status_code=429, detail="Too many jobs are waiting. Retry later."
        )
    source = video.path
    if source.is_relative_to(video.work_dir):
        # The request folder is deleted after the response; the job needs it.
        source = shutil.move(source, job.folder / UPLOAD_NAME)
    length = float(video.probe["format"].get("duration", 0))
    duration = min(clip.duration, length - clip.start) if length else clip.duration
    request = ClipRequest(
        source, clip.start, duration, video_stream(video.probe)["height"]
    )
    manager.start(job, work, request, *args)
    return _describe(job)


def _find(job_id: str) -> Job:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown or expired job.")
    return job


FoundJob = Annotated[Job, Depends(_find)]


@router.post("/convert", status_code=202, response_model=JobStatus)
def start_convert(video: Video, clip: ShortClip, codec: Codec,
                  height: Height = 720, bitrate_kbps: Bitrate = 2000):
    """Exercise 2, with progress: convert to VP8, VP9, H.265 or AV1."""
    return _start("convert", convert_video, video, clip, codec, height,
                  bitrate_kbps)


@router.post("/codec-wars", status_code=202, response_model=JobStatus)
def start_codec_wars(video: Video, clip: LongClip, height: Height = 720,
                     bitrate_kbps: Bitrate = 1500):
    """Exercise 3: the four codecs at one bitrate: time, size and VMAF."""
    return _start("codec-wars", codec_wars, video, clip, height, bitrate_kbps)


@router.post("/ladder", status_code=202, response_model=JobStatus)
def start_ladder(
    video: Video,
    clip: LongClip,
    measure: Annotated[
        bool, Query(description="Also measure the VMAF of every rung (slow)")
    ] = False,
):
    """Exercises 4 and 5: encoding ladder, packaged as HLS.

    Play the playlist of the result with the web page of this API.
    """
    return _start("ladder", hls_ladder, video, clip, measure)


@router.get("/{job_id}", response_model=JobStatus)
def job_status(job: FoundJob):
    """Return the progress of a job and its result."""
    return _describe(job)


@router.get("/{job_id}/files/{name}", response_class=FileResponse)
def job_file(job: FoundJob, name: str):
    """Download a result, or stream it: playlists and segments are here."""
    # Compare with the real list of files, so name can never be a path.
    files = {path.name: path for path in job.folder.iterdir()}
    path = files.get(name)
    if path is None or path.suffix not in MEDIA_TYPES or not job.finished:
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(path, media_type=MEDIA_TYPES[path.suffix])
