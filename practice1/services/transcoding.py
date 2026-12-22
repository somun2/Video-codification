"""The three workflows of Practice 2: convert, Codec Wars and HLS ladder.

They only combine the operations of ffmpeg/video_commands.py. Each function
runs inside a job and returns the result of the job.
"""

from dataclasses import dataclass
from pathlib import Path

from ffmpeg.video_commands import CODECS, REFERENCE_NAME, RUNG_NAME
from services.jobs import Job
from services.video import summarize_info

WAR_CODECS = ("vp8", "vp9", "h265", "av1")
MAX_TRIES = 3     # Encodes per codec to reach the bitrate
TOLERANCE = 0.03  # 3% of difference is accepted

# Height and average bitrate in kb/s. The reasons are in practice2/README.md.
LADDER = {1080: 5000, 720: 2800, 480: 1200, 360: 600}


@dataclass
class ClipRequest:
    """What part of which video a job uses."""

    source: Path
    start: float
    duration: float
    source_height: int


def _cut(job: Job, clip: ClipRequest, height: int) -> Path:
    """Make the lossless reference that the other steps start from."""
    target = job.folder / REFERENCE_NAME
    job.run("Preparing the clip", "reference", clip.source, target,
            start=clip.start, duration=clip.duration, height=height)
    return target


def _encode(job: Job, source: Path, target: Path, label: str,
            **params) -> dict:
    """Encode one file and describe it."""
    encoded = job.run(label, "convert", source, target, **params)
    info = summarize_info(job.probe(target))
    seconds = info["duration_seconds"]
    return {
        "file": target.name,
        "width": info["width"],
        "height": info["height"],
        "target_kbps": params["bitrate_kbps"],
        "actual_kbps": round(encoded["size_bytes"] * 8 / 1000 / seconds),
        "size_bytes": encoded["size_bytes"],
        "encode_seconds": encoded["seconds"],
    }


def _score(job: Job, encoded: dict, label: str) -> dict:
    """Add the VMAF of an encoded file to its description."""
    scores = job.run(label, "vmaf", job.folder / encoded["file"])
    return {**encoded, "vmaf": scores["mean"], "vmaf_min": scores["min"]}


def _encode_at_bitrate(job: Job, source: Path, codec: str, wanted: int,
                       **clip) -> dict:
    """Encode until the real bitrate is the wanted one.

    The encoders miss the bitrate by up to 30% on a short clip, each one by a
    different amount, and the one that spends more bits would win. So the next
    try asks for less (or more). The time is the time of the last encode.
    """
    asked = wanted
    for number in range(1, MAX_TRIES + 1):
        encoded = _encode(
            job, source, job.folder / f"{codec}{CODECS[codec][2]}",
            f"Encoding {codec.upper()}, try {number}", codec=codec,
            bitrate_kbps=asked, audio=False, **clip,
        )
        ratio = encoded["actual_kbps"] / wanted
        if abs(ratio - 1) <= TOLERANCE:
            break
        # The limits are the ones of the API. A very simple video never
        # reaches the bitrate, whatever we ask for.
        asked = round(min(max(asked / max(ratio, 0.1), 50), 50000))
    return {**encoded, "asked_kbps": encoded["target_kbps"],
            "target_kbps": wanted, "tries": number}


def convert_video(job: Job, clip: ClipRequest, codec: str, height: int,
                  bitrate_kbps: int) -> dict:
    """Exercise 2: convert to one codec."""
    target = job.folder / f"{codec}{CODECS[codec][2]}"
    return {"codec": codec, **_encode(
        job, clip.source, target, f"Encoding {codec.upper()}",
        start=clip.start, duration=clip.duration, height=height, codec=codec,
        bitrate_kbps=bitrate_kbps,
    )}


def codec_wars(job: Job, clip: ClipRequest, height: int,
               bitrate_kbps: int) -> dict:
    """Exercise 3: same clip and same bitrate with the four codecs."""
    steps = MAX_TRIES + 1
    job.step_count = 1 + steps * len(WAR_CODECS)
    source = _cut(job, clip, height)
    results = []
    for index, codec in enumerate(WAR_CODECS, start=1):
        encoded = _encode_at_bitrate(
            job, source, codec, bitrate_kbps,
            start=0, duration=clip.duration, height=height,
        )
        job.skip_to_step(steps * index)
        scored = _score(job, encoded, f"Measuring {codec.upper()} with VMAF")
        results.append({"codec": codec, **scored})
    return {"target_kbps": bitrate_kbps, "results": results}


def hls_ladder(job: Job, clip: ClipRequest, measure: bool) -> dict:
    """Exercises 4 and 5: encode every rung and package them as HLS."""
    # Never scale up: it costs bits and adds no detail. A source smaller than
    # the lowest rung still gets that rung, at its own size.
    heights = [h for h in LADDER if h <= clip.source_height] or [min(LADDER)]
    job.step_count = 2 + len(heights) * (2 if measure else 1)
    source = _cut(job, clip, max(heights))
    rungs = []
    for height in heights:
        rung = _encode(
            job, source, job.folder / RUNG_NAME.format(height=height),
            f"Encoding {height}p", start=0, duration=clip.duration, height=height,
            codec="h264", bitrate_kbps=LADDER[height], audio=False,
            for_streaming=True,
        )
        if measure:
            rung = _score(job, rung, f"Measuring {height}p with VMAF")
        rungs.append(rung)
    playlist = job.folder / "master.m3u8"
    job.run("Packaging HLS", "package_hls", source, playlist, heights=heights)
    return {"playlist": playlist.name, "rungs": rungs}
