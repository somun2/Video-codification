"""Call every Seminar 2 endpoint with Big Buck Bunny and save the results.

Start the stack first (cd practice1 && docker compose up -d --build), then:
    python seminar2/collect_results.py

Text and pictures go to seminar2/results/ (committed), videos go to
seminar2/outputs/ (ignored by git). Needs httpx, Pillow and a local ffmpeg.
"""

import json
import subprocess
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
RESULTS = HERE / "results"
OUTPUTS = HERE / "outputs"
START = 420  # A scene with a lot of movement
SECONDS = 2  # The source is 4K at 60 fps: decoding it is slow
CLIP = {"start": START, "duration": SECONDS}
GOP_SETTINGS = [(1, 0), (12, 0), (12, 2), (60, 2), (120, 0), (120, 2), (120, 5)]
COLORS = {"I": "#c43d5c", "P": "#2f6db5", "B": "#8a8f98"}

client = httpx.Client(base_url="http://localhost:8000", timeout=300)


def call(endpoint: str, file: Path | None = None, **params) -> httpx.Response:
    """Call an endpoint. Without a file, the API uses Big Buck Bunny."""
    files = {"file": file.open("rb")} if file else None
    response = client.post(f"/video/{endpoint}", params=params, files=files)
    response.raise_for_status()
    print(f"{endpoint} {params}: {response.elapsed.total_seconds():.1f} s")
    return response


def save_json(name: str, data: dict | list) -> None:
    (RESULTS / name).write_text(json.dumps(data, indent=2) + "\n")


def save_video(name: str, endpoint: str, picture: bool = False, **params) -> Path:
    """Save the returned video and, if wanted, one of its frames."""
    path = OUTPUTS / f"{name}.mp4"
    path.write_bytes(call(endpoint, **params).content)
    if picture:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", path,
             "-frames:v", "1", "-q:v", "3", RESULTS / f"{name}.jpg"],
            check=True,
        )
    return path


def draw_gop_chart(runs: list[dict]) -> None:
    """Draw one row per encode: one bar per frame, its height is the size."""
    font, left, row = ImageFont.load_default(15), 190, 130
    frames = max(run["frame_count"] for run in runs)
    image = Image.new("RGB", (left + frames * 8 + 20, row * len(runs) + 40), "white")
    draw = ImageDraw.Draw(image)
    for index, (kind, color) in enumerate(COLORS.items()):
        x = left + index * 110
        draw.rectangle((x, 12, x + 14, 26), fill=color)
        draw.text((x + 20, 9), f"{kind}-frame", fill="black", font=font)
    draw.text((left + 350, 9), "Bar height: frame size, same scale in all rows",
              fill="black", font=font)
    biggest = max(f["size_bytes"] for run in runs for f in run["frames"])
    for index, run in enumerate(runs):
        bottom = 40 + (index + 1) * row - 12
        draw.text((12, bottom - 60), f"-g {run['g']}  -bf {run['bf']}",
                  fill="black", font=font)
        draw.text((12, bottom - 38), f"{run['total_bytes'] / 1000:.0f} kB",
                  fill="black", font=font)
        for position, frame in enumerate(run["frames"]):
            height = max(1, (row - 25) * frame["size_bytes"] / biggest)
            x = left + position * 8
            draw.rectangle((x, bottom - height, x + 5, bottom),
                           fill=COLORS[frame["type"]])
        draw.line((left, bottom + 1, left + frames * 8, bottom + 1), fill="#444444")
    image.save(RESULTS / "gop_chart.png")


def package_tracks() -> None:
    """Exercises 5 and 6: build the MP4 with four tracks and count them."""
    packed = save_video("bbb_20s", "container", start=START, height=360)
    probe = subprocess.run(
        ["ffprobe", "-hide_banner", packed], check=True, capture_output=True, text=True
    )
    text = probe.stderr.replace(str(packed), packed.name)
    (RESULTS / "ex5_ffprobe.txt").write_text(text)
    save_json("ex6_tracks.json", call("tracks", packed).json())


def small_exercises() -> None:
    """Exercises 2, 3, 4, 7 and 8."""
    small = save_video("resized_360p", "resize", height=360, **CLIP)
    save_json("ex2_resized_info.json", call("info", small).json())
    save_json("ex3_chroma_sizes.json", call("chroma/compare", **CLIP).json())
    save_json("ex4_info.json", call("info").json())
    save_video("ex7_motion_vectors", "motion-vectors", picture=True, **CLIP)
    save_video("ex8_histogram", "histogram", picture=True, **CLIP)


def explore_gop() -> None:
    """Exercise 9: encode the same clip with different -g and -bf values.

    The clip is cut to 720p once, so the 4K source is not decoded every time.
    """
    clip = save_video("gop_source_720p", "resize", height=720, **CLIP)
    runs = [
        call("gop", clip, g=g, bf=bf, duration=SECONDS).json()
        for g, bf in GOP_SETTINGS
    ]
    draw_gop_chart(runs)
    for run in runs:
        del run["frames"]  # The chart shows them; the summary is enough here
    save_json("ex9_gop.json", runs)


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    OUTPUTS.mkdir(exist_ok=True)
    # One request after another: FFmpeg already uses every CPU core.
    package_tracks()
    small_exercises()
    explore_gop()


if __name__ == "__main__":
    main()
