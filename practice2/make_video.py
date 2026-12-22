"""Build a first cut of the 3-minute video (exercise 10).

Run collect_results.py and record_demo.py first, then:
    python practice2/make_video.py

Every number on the screen comes from results/. The result is
practice2/outputs/monster_api.mp4, which git ignores. Needs Pillow and ffmpeg.
"""

import json
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
RESULTS, OUTPUTS = HERE / "results", HERE / "outputs"
PARTS = OUTPUTS / "parts"
SEMINAR2 = HERE.parent / "seminar2"
BUNNY = SEMINAR2 / "sourcemovie" / "bbb_sunflower_2160p_60fps_normal.mp4"
WIDTH, HEIGHT, BAR = 1280, 720, 80
INK, PAPER, GREEN = "#e8ede8", "#141714", "#7fd49a"
NAMES = {"vp8": "VP8", "vp9": "VP9", "h265": "H.265", "av1": "AV1"}

parts: list[Path] = []


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)],
                   check=True)


def probe_seconds(path: Path) -> float:
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], check=True, capture_output=True, text=True,
    ).stdout)


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size)


def add_part(seconds: float, inputs: list, graph: str) -> None:
    """Encode one part. All have the same format, so they can be joined."""
    target = PARTS / f"{len(parts):02}.mp4"
    ffmpeg(*inputs, "-filter_complex",
           f"{graph},fps=30,format=yuv420p,setsar=1[v]", "-map", "[v]",
           "-t", seconds, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           target)
    parts.append(target)


def add_card(seconds: float, title: str, lines: list[str]) -> None:
    """A page of text."""
    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    draw.text((90, 110), title, fill=GREEN, font=font(58))
    for index, line in enumerate(lines):
        draw.text((90, 250 + index * 72), line, fill=INK, font=font(34))
    path = PARTS / f"card_{len(parts)}.png"
    image.save(path)
    add_part(seconds, ["-loop", 1, "-i", path],
             f"[0:v]fade=in:d=0.4,fade=out:st={seconds - 0.4}:d=0.4")


def caption(text: str) -> Path:
    """The bar with text at the bottom of the videos."""
    image = Image.new("RGB", (WIDTH, BAR), PAPER)
    ImageDraw.Draw(image).text((WIDTH // 2, BAR // 2), text, fill=INK,
                               font=font(30), anchor="mm")
    path = PARTS / f"caption_{len(parts)}.png"
    image.save(path)
    return path


def add_clip(seconds: float, inputs: list, text: str, graph: str = "[0:v]null",
             bar_input: int = 1) -> None:
    """A video or picture with a caption below it."""
    space = f"{WIDTH}:{HEIGHT - BAR}"
    add_part(seconds, [*inputs, "-loop", 1, "-i", caption(text)], (
        f"{graph},scale={space}:force_original_aspect_ratio=decrease,"
        f"pad={space}:-1:-1:color={PAPER.replace('#', '0x')},setsar=1[top];"
        f"[{bar_input}:v]setsar=1[bar];[top][bar]vstack"
    ))


def load(name: str) -> dict:
    return json.loads((RESULTS / name).read_text())


def title_part() -> None:
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 110))
    draw = ImageDraw.Draw(overlay)
    draw.text((WIDTH // 2, 320), "Monster API", fill="white", font=font(110),
              anchor="mm")
    draw.text((WIDTH // 2, 430), "Video Codification, Practice 2", fill="white",
              font=font(36), anchor="mm")
    path = PARTS / "title.png"
    overlay.save(path)
    add_part(8, ["-ss", 420, "-t", 8, "-i", BUNNY, "-i", path],
             f"[0:v]scale={WIDTH}:{HEIGHT}[a];[a][1:v]overlay,fade=in:d=1")


def codec_part(war: dict) -> None:
    """The same moment of the four files, side by side."""
    inputs, graph = [], ""
    for index, result in enumerate(war["results"]):
        label = Image.new("RGB", (120, 40), PAPER)
        ImageDraw.Draw(label).text((60, 20), NAMES[result["codec"]], fill=INK,
                                   font=font(26), anchor="mm")
        path = PARTS / f"label_{index}.png"
        label.save(path)
        inputs += ["-i", OUTPUTS / result["file"], "-i", path]
        graph += (f"[{2 * index}:v]setpts=N/60/TB,crop=640:320[c{index}];"
                  f"[c{index}][{2 * index + 1}:v]overlay=10:10[p{index}];")
    graph += ("[p0][p1]hstack[r0];[p2][p3]hstack[r1];[r0][r1]vstack")
    add_clip(12, inputs, f"Same clip, same target: {war['bitrate_kbps']} kb/s",
             graph, bar_input=len(inputs) // 2)


def main() -> None:
    PARTS.mkdir(parents=True, exist_ok=True)
    war, ladder = load("ex3_codec_wars.json"), load("ex4_ladder.json")
    radon = (RESULTS / "ex8_radon.txt").read_text()
    before, after = re.findall(r"app services ffmpeg:.*SLOC: (\d+)", radon)

    title_part()
    add_card(9, "One API, four chapters", [
        "S1: build a JPEG by hand",
        "P1: put it behind an API, in Docker",
        "S2: take an MP4 apart",
        "P2: codecs, streaming and a web page",
    ])
    add_clip(12, ["-i", OUTPUTS / "demo_convert.webm"],
             "Choose a video and a codec, follow the progress, play it (2x speed)",
             "[0:v]setpts=PTS/2")
    add_card(12, "Codec Wars", [
        f"{war['duration']} seconds of Big Buck Bunny at {war['height']}p60",
        f"VP8, VP9, H.265 and AV1 at {war['bitrate_kbps']} kb/s",
        "We measure time, size and quality (VMAF)",
    ])
    codec_part(war)
    add_clip(9, ["-loop", 1, "-i", RESULTS / "ex3_codec_wars.png"],
             "Which one is worth it? It depends on who pays: CPU or network")
    add_card(12, "The encoding ladder", [
        f"{rung['height']}p     {rung['target_kbps']} kb/s     VMAF {rung['vmaf']:.0f}"
        for rung in ladder["rungs"]
    ])
    add_clip(70, ["-sseof", -71, "-i", OUTPUTS / "demo_stream.webm"],
             "Fast network, then 1.2 Mb/s, then fast again: the player adapts")
    slow = "[0:v]setpts=4*PTS"
    add_clip(8, ["-i", SEMINAR2 / "outputs" / "ex7_motion_vectors.mp4"],
             "Also inside: macroblocks and motion vectors", slow)
    add_clip(8, ["-i", SEMINAR2 / "outputs" / "ex8_histogram.mp4"],
             "And the YUV histogram", slow)
    add_card(12, "Built with an AI agent", [
        "The agent writes. We decide, verify and evaluate",
        f"Refactor: {before} lines of code became {after}",
        "Best catch: VMAF was comparing the wrong frames",
    ])
    add_card(8, "Thanks", [
        "Big Buck Bunny and its music:",
        "(c) Blender Foundation, CC BY 3.0",
        "peach.blender.org",
    ])

    length = sum(probe_seconds(part) for part in parts)
    playlist = PARTS / "list.txt"
    playlist.write_text("".join(f"file '{part.name}'\n" for part in parts))
    ffmpeg("-f", "concat", "-i", playlist, "-ss", 20, "-i", BUNNY,
           "-map", "0:v", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
           "-af", f"volume=0.7,afade=in:d=2,afade=out:st={length - 4}:d=4",
           "-t", length,
           "-movflags", "+faststart", OUTPUTS / "monster_api.mp4")


if __name__ == "__main__":
    main()
