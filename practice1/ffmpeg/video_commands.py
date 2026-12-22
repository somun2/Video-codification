"""FFmpeg operations for video (Seminar 2 and Practice 2).

This file is the only place with video FFmpeg commands. It runs in two places:
in the ffmpeg container (called by worker.py) and, without Docker, inside the
API process (called by services/ffmpeg_client.py). It only uses the standard library
because the ffmpeg container has no other Python packages.
"""

import json
import shutil
from pathlib import Path

from ffmpeg.common import CHROMA_FORMATS, check_number, run

TIMEOUT_SECONDS = 300

# Only real video containers. Without this list, an uploaded text file with a
# playlist inside (HLS, concat) could make FFmpeg open other files or URLs.
INPUT_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,flv,ogg"
SAFE_INPUT = ["-format_whitelist", INPUT_FORMATS, "-protocol_whitelist", "file"]

H264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
FOR_WEB = ["-movflags", "+faststart"]

# Video arguments, audio encoder and file type of each codec (Practice 2).
# The presets are in the middle: the "best" ones need minutes per second of
# video on a laptop. libvpx is very slow without -cpu-used, and VP9 uses one
# core without -row-mt. Apple players only open H.265 with the hvc1 tag.
CODECS = {
    "h264": (["libx264", "-preset", "veryfast"], "aac", ".mp4"),
    "vp8": (["libvpx", "-deadline", "good", "-cpu-used", "4"], "libopus", ".webm"),
    "vp9": (["libvpx-vp9", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1"],
            "libopus", ".webm"),
    "h265": (["libx265", "-preset", "fast", "-x265-params", "log-level=error",
              "-tag:v", "hvc1"], "aac", ".mp4"),
    "av1": (["libsvtav1", "-preset", "8"], "aac", ".mp4"),
}

# Names that the Practice 2 operations share inside one job folder. With fixed
# names the worker does not have to accept (and check) more paths.
REFERENCE_NAME = "reference.mkv"
RUNG_NAME = "rung_{height}.mp4"
SEGMENT_SECONDS = 2


def _run(cmd: list[str]) -> str:
    return run(cmd, TIMEOUT_SECONDS).stdout


def _ffmpeg(*args: str) -> None:
    _run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args])


def _clip(source: Path, start: float, duration: float) -> list[str]:
    """Input arguments that read only a part of the source.

    -ss and -t go before -i, so FFmpeg jumps to the position instead of
    decoding everything before it.
    """
    check_number(start, 0, 86400, "start")
    check_number(duration, 0.1, 60, "duration")
    return [*SAFE_INPUT, "-ss", str(start), "-t", str(duration), "-i", str(source)]


def _fit_height(height: int) -> str:
    """Scale filter: at most this height, never bigger than the source.

    The sizes are rounded to even numbers because 4:2:0 needs them.
    """
    height = int(check_number(height, 144, 2160, "height"))
    return f"scale=-2:trunc(min(ih\\,{height})/2)*2"


def progress_path(output: Path) -> Path:
    """Where FFmpeg writes its progress. The API reads it from /data."""
    return output.with_name(output.name + ".progress")


def _report_progress(output: Path) -> list[str]:
    return ["-stats_period", "0.5", "-progress", str(progress_path(output))]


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
    height = int(check_number(height, 144, 2160, "height")) // 2 * 2
    if width is not None:
        width = int(check_number(width, 144, 4096, "width")) // 2 * 2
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
    g = int(check_number(g, 1, 300, "g"))
    bf = int(check_number(bf, 0, 16, "bf"))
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
    check_number(start, 0, 86400, "start")
    check_number(duration, 0.1, 60, "duration")
    output = _run([
        "ffprobe", "-v", "error", *SAFE_INPUT,
        "-select_streams", "v:0",
        "-read_intervals", f"{start}%+{duration}",
        "-show_entries", "frame=pict_type,pkt_size,key_frame",
        "-of", "json", str(source),
    ])
    return json.loads(output)


def reference(source: Path, output: Path, start: float, duration: float,
              height: int) -> None:
    """Cut and scale the source once, without loss (Practice 2).

    Decoding 4K is slow, so all the encodes of a job start from this file. It
    is also the original that VMAF compares with.
    """
    _ffmpeg(
        *_report_progress(output), *_clip(source, start, duration),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", f"{_fit_height(height)},setsar=1",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "0",
        "-pix_fmt", "yuv420p", "-c:a", "flac", "-ac", "2", str(output),
    )


def convert(source: Path, output: Path, start: float, duration: float,
            height: int, codec: str, bitrate_kbps: int,
            audio: bool = True, for_streaming: bool = False) -> None:
    """Encode with one of CODECS at an average video bitrate.

    for_streaming prepares one H.264 rung of a ladder: a limited peak bitrate
    and a keyframe at the start of every segment.
    """
    if codec not in CODECS:
        raise ValueError("unknown codec")
    kbps = int(check_number(bitrate_kbps, 50, 50000, "bitrate_kbps"))
    video, audio_encoder, _ = CODECS[codec]
    extra = []
    if for_streaming:
        if codec != "h264":
            raise ValueError("the ladder only uses h264")
        # The player can only change quality on a keyframe, so all the rungs
        # need them at the same moments.
        extra += [
            "-maxrate", f"{kbps * 5 // 4}k", "-bufsize", f"{kbps * 2}k",
            "-sc_threshold", "0",
            "-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})",
        ]
    if audio:
        extra += ["-map", "0:a:0?", "-c:a", audio_encoder, "-ac", "2",
                  "-b:a", "128k"]
    _ffmpeg(
        *_report_progress(output), *_clip(source, start, duration),
        "-map", "0:v:0", "-vf", f"{_fit_height(height)},setsar=1",
        "-c:v", *video, "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p", *extra,
        *(FOR_WEB if output.suffix == ".mp4" else []), str(output),
    )


def package_hls(source: Path, output: Path, heights: list[int]) -> None:
    """Package the rungs next to source as HLS; output is the master playlist.

    The video is copied. The audio of source is encoded once and shared, so
    changing the quality does not touch the sound.
    """
    if not isinstance(heights, list) or not 1 <= len(heights) <= 8:
        raise ValueError("heights must be a list")
    heights = [int(check_number(h, 144, 2160, "height")) for h in heights]
    folder = output.parent
    inputs, maps, streams = [], [], []
    has_audio = any(s["codec_type"] == "audio" for s in probe(source)["streams"])
    for index, height in enumerate(heights):
        inputs += ["-i", str(folder / RUNG_NAME.format(height=height))]
        maps += ["-map", f"{index}:v:0"]
        group = ",agroup:sound" if has_audio else ""
        streams.append(f"v:{index}{group},name:{height}p")
    if has_audio:
        inputs += [*SAFE_INPUT, "-i", str(source)]
        maps += ["-map", f"{len(heights)}:a:0", "-c:a", "aac", "-b:a", "128k"]
        streams.insert(0, "a:0,agroup:sound,default:yes,name:audio")
    _ffmpeg(
        *inputs, *maps, "-c:v", "copy", "-f", "hls",
        "-hls_time", str(SEGMENT_SECONDS), "-hls_playlist_type", "vod",
        "-hls_flags", "independent_segments", "-hls_segment_type", "fmp4",
        "-hls_fmp4_init_filename", "init_%v.mp4",
        "-hls_segment_filename", str(folder / "%v_%03d.m4s"),
        "-master_pl_name", output.name,
        "-var_stream_map", " ".join(streams), str(folder / "%v.m3u8"),
    )


def vmaf(source: Path) -> dict:
    """Compare source with the reference file of its folder (0 to 100)."""
    # The FFmpeg of Alpine has no libvmaf. The ffmpeg container has a second
    # build with it, used only here.
    binary = shutil.which("ffmpeg-vmaf") or "ffmpeg"
    if " libvmaf " not in _run([binary, "-v", "error", "-filters"]):
        raise ValueError("this FFmpeg was built without libvmaf")
    # setpts numbers the frames, so frame N is compared with frame N. Matroska
    # rounds the times of the reference to milliseconds and MP4 does not: with
    # the original times, MP4 files are compared with the wrong frame and lose
    # 8 or 9 points, while WebM files (also rounded) lose nothing.
    # A smaller video is scaled up, as a player does in full screen.
    log = source.with_name(source.name + ".vmaf.json")
    graph = (
        "[0:v]setpts=N/25/TB[a];[1:v]setpts=N/25/TB[b];"
        "[a][b]scale2ref=flags=bicubic[distorted][original];"
        "[distorted][original]libvmaf=n_threads=4:n_subsample=5:"
        f"log_fmt=json:log_path={log}"
    )
    _run([
        binary, "-nostdin", "-v", "error",
        *SAFE_INPUT, "-i", str(source),
        *SAFE_INPUT, "-i", str(source.with_name(REFERENCE_NAME)),
        "-filter_complex", graph, "-f", "null", "-",
    ])
    scores = json.loads(log.read_text())["pooled_metrics"]["vmaf"]
    return {"mean": round(scores["mean"], 2), "min": round(scores["min"], 2)}


def thumbnail(source: Path, output: Path, at: float, height: int) -> None:
    """Save the frame at second `at` as a JPEG of at most this height."""
    at = check_number(at, 0, 86400, "at")
    height = int(check_number(height, 144, 1080, "height"))
    # A file left by an earlier run would pass the check below.
    output.unlink(missing_ok=True)
    # 0:V (capital) skips cover art, like the upload check of the API does.
    _ffmpeg(
        *SAFE_INPUT, "-ss", str(at), "-i", str(source),
        "-map", "0:V:0", "-frames:v", "1",
        "-vf", f"{_fit_height(height)},setsar=1", "-q:v", "3", str(output),
    )
    # After the last frame FFmpeg ends without an error and writes nothing.
    if not output.is_file():
        raise ValueError("at is after the last frame of the video")


# Operations that return data, and operations that write a file.
READERS = {"probe": probe, "frames": frames, "vmaf": vmaf}
WRITERS = {
    "resize": resize,
    "chroma": chroma,
    "container": container,
    "motion_vectors": motion_vectors,
    "histogram": histogram,
    "encode_gop": encode_gop,
    "reference": reference,
    "convert": convert,
    "package_hls": package_hls,
    "thumbnail": thumbnail,
}
