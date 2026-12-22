"""Run the Practice 2 experiments with Big Buck Bunny and save the results.

Start the stack first (cd practice1 && docker compose up -d --build), then:
    python practice2/collect_results.py            # everything
    python practice2/collect_results.py ladder     # or: codec-wars

Close other programs: Codec Wars measures time. Tables and charts go to
practice2/results/ (committed), videos to practice2/outputs/ (ignored by git).
Needs httpx and Pillow.
"""

import json
import sys
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
RESULTS = HERE / "results"
OUTPUTS = HERE / "outputs"
CLIP = {"start": 420, "duration": 20}  # The same scene as in Seminar 2
WAR = {"height": 720, "bitrate_kbps": 1500}
NAMES = {"vp8": "VP8", "vp9": "VP9", "h265": "H.265", "av1": "AV1"}

client = httpx.Client(base_url="http://localhost:8000", timeout=300)


def run_job(kind: str, **params) -> dict:
    """Start a job, print its steps and return it when it is done."""
    job = client.post(f"/jobs/{kind}", params=params).raise_for_status().json()
    step = ""
    while job["status"] not in ("done", "failed"):
        if job["step"] != step:
            step = job["step"]
            print(f"{job['progress']:5.1f}%  {step}", flush=True)
        time.sleep(1)
        job = client.get(f"/jobs/{job['id']}").raise_for_status().json()
    if job["status"] == "failed":
        raise SystemExit(job["error"])
    return job


def save_json(name: str, data: dict | list) -> None:
    (RESULTS / name).write_text(json.dumps(data, indent=2) + "\n")


def download(job: dict, name: str) -> Path:
    path = OUTPUTS / name
    response = client.get(f"/jobs/{job['id']}/files/{name}").raise_for_status()
    path.write_bytes(response.content)
    return path


def draw_war_chart(results: list[dict]) -> None:
    """Three groups of bars with one row per codec; every scale starts at 0."""
    panels = [
        ("Encoding time (s), less is better", "encode_seconds", "{:.0f}"),
        ("File size (MB)", "size_bytes", "{:.2f}"),
        ("Quality (VMAF, 0 to 100), more is better", "vmaf", "{:.1f}"),
    ]
    title, text = ImageFont.load_default(17), ImageFont.load_default(16)
    panel_width, row = 400, 46
    image = Image.new("RGB", (panel_width * 3 + 90, 70 + row * 4), "white")
    draw = ImageDraw.Draw(image)
    for line, result in enumerate(results):
        draw.text((20, 58 + line * row), NAMES[result["codec"]],
                  fill="black", font=title)
    for index, (label, key, style) in enumerate(panels):
        left = 90 + index * panel_width
        draw.text((left, 16), label, fill="black", font=title)
        divisor = 1e6 if key == "size_bytes" else 1
        values = [result[key] / divisor for result in results]
        top = 100 if key == "vmaf" else max(values)
        for line, value in enumerate(values):
            y = 54 + line * row
            width = (panel_width - 100) * value / top
            draw.rectangle((left, y, left + width, y + 28), fill="#2f6db5")
            draw.text((left + width + 8, y + 4), style.format(value),
                      fill="black", font=text)
    image.save(RESULTS / "ex3_codec_wars.png")


def codec_wars() -> None:
    """Exercise 3. The four files also show that exercise 2 works."""
    job = run_job("codec-wars", **CLIP, **WAR)
    results = job["result"]["results"]
    save_json("ex3_codec_wars.json", {**CLIP, **WAR, "results": results})
    draw_war_chart(results)
    infos = []
    for result in results:
        with download(job, result["file"]).open("rb") as file:
            infos.append(client.post("/video/info", files={"file": file}).json())
    save_json("ex2_converted_info.json", infos)


def ladder() -> None:
    """Exercises 4 and 5."""
    job = run_job("ladder", **CLIP, measure=True)
    save_json("ex4_ladder.json", {**CLIP, **job["result"]})
    playlist = download(job, job["result"]["playlist"])
    (RESULTS / "ex5_master.m3u8").write_text(playlist.read_text())


if __name__ == "__main__":
    RESULTS.mkdir(exist_ok=True)
    OUTPUTS.mkdir(exist_ok=True)
    work = {"ladder": ladder, "codec-wars": codec_wars}
    for name in sys.argv[1:] or work:
        work[name]()
