"""FFmpeg operations for video (Seminar 2).

This file is the only place with video FFmpeg commands. It runs in two places:
in the ffmpeg container (called by worker.py) and, without Docker, inside the
API process (called by services/video.py). It only uses the standard library
because the ffmpeg container has no other Python packages.
"""

import json
import os
import subprocess
from pathlib import Path

TIMEOUT_SECONDS = 300

CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}

# Only real video containers. Without this list, an uploaded text file with a
# playlist inside (HLS, concat) could make FFmpeg open other files or URLs.
INPUT_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,flv,ogg"
SAFE_INPUT = ["-format_whitelist", INPUT_FORMATS, "-protocol_whitelist", "file"]

H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
FOR_WEB = ["-movflags", "+faststart"]


def _run(cmd: list[str]) -> str:
    """Run a command without a shell and return what it prints."""
    result = subprocess.run(
        cmd, check=True, capture_output=True, text=True, timeout=TIMEOUT_SECONDS
    )
    return result.stdout


def _ffmpeg(*args: str) -> None:
    _run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args])


def _number(value, low: float, high: float, name: str) -> float:
    """Check a number again here: the worker does not trust its caller."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def _clip(source: Path, start: float, duration: float) -> list[str]:
    """Input arguments that read only a part of the source.

    -ss and -t go before -i, so FFmpeg jumps to the position instead of
    decoding everything before it.
    """
    _number(start, 0, 86400, "start")
    _number(duration, 0.1, 60, "duration")
    return [*SAFE_INPUT, "-ss", str(start), "-t", str(duration), "-i", str(source)]


def _fit_height(height: int) -> str:
    """Scale filter: at most this height, never bigger than the source.

    The sizes are rounded to even numbers because 4:2:0 needs them.
    """
    height = int(_number(height, 144, 2160, "height"))
    return f"scale=-2:trunc(min(ih\\,{height})/2)*2"


def probe(source: Path) -> dict:
    """Return the ffprobe description of the container and its streams."""
    output = _run([
        "ffprobe", "-v", "error", *SAFE_INPUT,
        "-show_format", "-show_streams", "-of", "json", str(source),
    ])
    return json.loads(output)


def resize(source: Path, output: Path, start: float, duration: float,
           height: int, width: int | None = None) -> None:
    """Change the resolution. Without a width, keep the aspect ratio."""
    height = int(_number(height, 144, 2160, "height")) // 2 * 2
    if width is not None:
        width = int(_number(width, 144, 4096, "width")) // 2 * 2
    _ffmpeg(
        *_clip(source, start, duration),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", f"scale={width or -2}:{height},setsar=1",
        *H264, "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",
        *FOR_WEB, str(output),
    )


def chroma(source: Path, output: Path, start: float, duration: float,
           height: int, subsampling: str) -> None:
    """Encode with another chroma subsampling (video only)."""
    if subsampling not in CHROMA_FORMATS:
        raise ValueError("unknown chroma subsampling")
    # With its psychovisual mode on, x264 compresses the color of 4:4:4 more
    # (chroma_qp_offset=6) and 4:4:4 can become the smallest file. psy=0 gives
    # the three formats the same quantization, so the sizes can be compared.
    _ffmpeg(
        *_clip(source, start, duration), "-map", "0:v:0",
        "-vf", _fit_height(height),
        *H264, "-x264-params", "psy=0", "-pix_fmt", CHROMA_FORMATS[subsampling],
        *FOR_WEB, str(output),
    )


def container(source: Path, output: Path, start: float, duration: float,
              height: int) -> None:
    """Build an MP4 with one video track and three audio tracks."""
    streams = probe(source)["streams"]
    if not any(s["codec_type"] == "audio" for s in streams):
        raise ValueError("the video has no audio track")

    names = ("video.mp4", "mono.m4a", "stereo.mp3", "audio.ac3")
    video, aac, mp3, ac3 = (str(output.parent / name) for name in names)
    # 48 kHz: MP4 refuses MP3 at very low sample rates, whatever the source has.
    audio = ["-map", "0:a:0", "-ar", "48000"]
    # Step 1: cut and export. Four outputs in one command: one decode only.
    # The video is encoded again because a copy can only cut on keyframes.
    _ffmpeg(
        *_clip(source, start, duration),
        "-map", "0:v:0", "-vf", _fit_height(height),
        *H264, "-pix_fmt", "yuv420p", video,
        *audio, "-c:a", "aac", "-ac", "1", "-b:a", "128k", aac,
        *audio, "-c:a", "libmp3lame", "-ac", "2", "-b:a", "96k", mp3,
        *audio, "-c:a", "ac3", "-b:a", "192k", ac3,
    )
    # Step 2: package. "-c copy" because everything is already encoded.
    _ffmpeg(
        "-i", video, "-i", aac, "-i", mp3, "-i", ac3,
        "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:a",
        "-c", "copy", *FOR_WEB, str(output),
    )


def motion_vectors(source: Path, output: Path, start: float, duration: float,
                   height: int) -> None:
    """Draw the macroblocks and the motion vectors on the video."""
    # Step 1: encode at the final size. Blocks and vectors belong to one
    # exact encode, so scaling after drawing them makes them unreadable.
    encoded = output.parent / "encoded.mp4"
    _ffmpeg(
        *_clip(source, start, duration), "-map", "0:v:0",
        "-vf", _fit_height(height), *H264, "-pix_fmt", "yuv420p", str(encoded),
    )
    # Step 2: the two export options are for the decoder, so they go before -i.
    # codecview=block=1 (FFmpeg 6.1) writes outside the picture and crashes.
    # The extra border gives it room, and crop removes the border again.
    _ffmpeg(
        "-flags2", "+export_mvs", "-export_side_data", "+venc_params",
        "-i", str(encoded),
        "-vf", "pad=iw+32:ih+32,codecview=mv=pf+bf+bb:block=1,"
               "crop=iw-32:ih-32:0:0",
        *H264, "-pix_fmt", "yuv420p", *FOR_WEB, str(output),
    )


def histogram(source: Path, output: Path, start: float,
              duration: float) -> None:
    """Show the video next to its histogram (top to bottom: Y, U, V)."""
    # The histogram of three components is 636 pixels high: 3 * (200 + 12).
    graph = (
        "[0:v:0]format=yuv420p,split[a][b];"
        "[a]scale=-2:636,setsar=1,format=yuv444p[video];"
        "[b]histogram=display_mode=stack,setsar=1,format=yuv444p[hist];"
        "[video][hist]hstack[out]"
    )
    _ffmpeg(
        *_clip(source, start, duration),
        "-filter_complex", graph, "-map", "[out]",
        *H264, "-pix_fmt", "yuv420p", *FOR_WEB, str(output),
    )


def encode_gop(source: Path, output: Path, start: float, duration: float,
               height: int, g: int, bf: int) -> None:
    """Encode with a fixed GOP size (-g) and number of B-frames (-bf)."""
    g = int(_number(g, 1, 300, "g"))
    bf = int(_number(bf, 0, 16, "bf"))
    # x264 normally adds I-frames at scene cuts and chooses how many B-frames
    # to use. Both are off, so only -g and -bf change between two encodes.
    _ffmpeg(
        *_clip(source, start, duration), "-map", "0:v:0",
        "-vf", _fit_height(height), *H264, "-pix_fmt", "yuv420p",
        "-g", str(g), "-bf", str(bf),
        "-sc_threshold", "0", "-b_strategy", "0",
        *FOR_WEB, str(output),
    )


def frames(source: Path, start: float, duration: float) -> dict:
    """Return the type and the size of every frame, in display order."""
    _number(start, 0, 86400, "start")
    _number(duration, 0.1, 60, "duration")
    output = _run([
        "ffprobe", "-v", "error", *SAFE_INPUT,
        "-select_streams", "v:0",
        "-read_intervals", f"{start}%+{duration}",
        "-show_entries", "frame=pict_type,pkt_size,key_frame",
        "-of", "json", str(source),
    ])
    return json.loads(output)


# Operations that return data, and operations that write a video.
READERS = {"probe": probe, "frames": frames}
WRITERS = {
    "resize": resize,
    "chroma": chroma,
    "container": container,
    "motion_vectors": motion_vectors,
    "histogram": histogram,
    "encode_gop": encode_gop,
}


def run_operation(name: str, source: Path, output: Path | None,
                  params: dict) -> dict:
    """Run one operation by name. Raise ValueError if the request is wrong."""
    try:
        if name in READERS:
            return READERS[name](source, **params)
        if name in WRITERS and output is not None:
            WRITERS[name](source, output, **params)
            return {"size_bytes": os.path.getsize(output)}
    except TypeError as exc:
        raise ValueError("wrong parameters") from exc
    raise ValueError("unknown operation")
