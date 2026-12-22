"""Record the web page in a real browser (exercises 5 and 6).

    pip install playwright && playwright install chromium
    python practice2/record_demo.py

The stack must be running. The browser limits its own connection in three
phases (fast, slow, fast), as the "Network" tab of the developer tools does.
The player decides alone when to change the quality.
Results: a GIF and a log in results/ and the videos in outputs/.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).parent
RESULTS, OUTPUTS = HERE / "results", HERE / "outputs"
SIZE = {"width": 1280, "height": 860}
FAST, SLOW = 30, 1.2  # Mb/s. The rungs go from 0.6 to 5 Mb/s
# A segment started on the fast network still arrives at 1080p, slowly, and
# hls.js goes up again one rung at a time, so each phase needs time.
PHASES = [(FAST, 10), (SLOW, 30), (FAST, 30)]


def set_network(page: Page, megabits: float) -> None:
    """Limit the connection, with one DevTools session for the whole page.

    With a new session per phase the first limit stayed: the video played
    on at 1080p with 1.2 Mb/s, which is impossible.
    """
    if not hasattr(page, "devtools"):
        page.devtools = page.context.new_cdp_session(page)
        page.devtools.send("Network.enable")
    page.devtools.send("Network.emulateNetworkConditions", {
        "offline": False, "latency": 20,
        "downloadThroughput": megabits * 1e6 / 8,
        "uploadThroughput": megabits * 1e6 / 8,
    })


def start_job(page: Page, mode: str, **fields) -> None:
    """Fill in the form as a person does, and wait for the result."""
    page.get_by_text(mode, exact=True).click()
    for name, value in fields.items():
        control = page.locator(f"#{name}")
        if control.evaluate("e => e.tagName") == "SELECT":
            control.select_option(value)
        else:
            control.fill(value)
    page.locator("#submit").click()
    page.locator("#result, #error").locator("visible=true").wait_for(timeout=600_000)
    if page.locator("#error").is_visible():
        sys.exit(page.locator("#error").inner_text())


def watch(page: Page, log: list, megabits: float, seconds: float) -> None:
    """Set the speed and note the quality on the screen twice per second."""
    set_network(page, megabits)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        log.append({
            "second": round(len(log) * 0.5, 1),
            "network_mbps": megabits,
            "playing_height": page.evaluate("player.videoHeight"),
            # If this stops growing, the video is waiting for data
            "video_time": page.evaluate("Math.round(player.currentTime * 10) / 10"),
            "estimate_mbps": page.evaluate("Math.round(hls.bandwidthEstimate / 1e5) / 10"),
        })
        page.wait_for_timeout(500)


def record(playwright, name: str, action) -> tuple[Path, float]:
    """Record one browser session. action returns when the good part starts."""
    browser = playwright.chromium.launch(
        args=["--autoplay-policy=no-user-gesture-required"]
    )
    context = browser.new_context(
        viewport=SIZE, record_video_dir=OUTPUTS, record_video_size=SIZE
    )
    opened = time.monotonic()
    page = context.new_page()
    page.on("pageerror", lambda error: print("page error:", error))
    page.goto("http://localhost:8000")
    started = action(page) - opened
    context.close()
    target = OUTPUTS / f"{name}.webm"
    Path(page.video.path()).replace(target)
    browser.close()
    return target, started


def stream_demo(page: Page) -> float:
    start_job(page, "Stream", duration="20")
    page.wait_for_function("player.videoHeight > 0")
    started = time.monotonic()
    log = []
    for megabits, seconds in PHASES:
        watch(page, log, megabits, seconds)
    (RESULTS / "ex5_switches.json").write_text(json.dumps(log, indent=1) + "\n")
    print(json.dumps([
        now for before, now in zip(log, log[1:])
        if (now["playing_height"], now["network_mbps"])
        != (before["playing_height"], before["network_mbps"])
    ]))
    page.screenshot(path=RESULTS / "ex6_stream.png")
    return started


def convert_demo(page: Page) -> float:
    page.wait_for_timeout(1000)
    started = time.monotonic()
    start_job(page, "Convert", codec="av1", duration="3")
    page.wait_for_timeout(3500)
    page.screenshot(path=RESULTS / "ex6_convert.png")
    return started


def make_gif(video: Path, start: float, seconds: float) -> None:
    """5 frames per second and 640 pixels keep the GIF small for GitHub."""
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", str(seconds),
        "-i", video, "-vf",
        "setpts=PTS/2,fps=4,scale=560:-1:flags=lanczos,split[a][b];"
        "[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
        RESULTS / "ex5_switching.gif",
    ], check=True)


def main() -> None:
    OUTPUTS.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        _, start = record(playwright, "demo_convert", convert_demo)
        print(f"convert starts at {start:.1f} s")
        video, start = record(playwright, "demo_stream", stream_demo)
        print(f"stream starts at {start:.1f} s")
    make_gif(video, start, sum(seconds for _, seconds in PHASES))


if __name__ == "__main__":
    main()
