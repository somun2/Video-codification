"""Same checks for every AI of the prompt battle (exercise 10).

Start the API that the AI wrote, then run:
    python seminar2/prompt_battle/check_histogram.py [http://localhost:8000]

Needs httpx and a local ffmpeg. The test video is generated here.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")


def send(content: bytes) -> httpx.Response:
    files = {"file": ("clip.mp4", content, "video/mp4")}
    return httpx.post(f"{URL}/video/histogram", files=files, timeout=120)


def check(name: str, passed: bool) -> bool:
    print(("PASS  " if passed else "FAIL  ") + name)
    return passed


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        clip, result = Path(tmp) / "clip.mp4", Path(tmp) / "result.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
             "testsrc2=size=320x240:rate=25:duration=2", "-pix_fmt", "yuv420p", clip],
            check=True,
        )
        response = send(clip.read_bytes())
        checks = [check("a video gives 200", response.status_code == 200)]
        result.write_bytes(response.content)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-count_frames", "-show_streams",
             "-of", "json", result],
            capture_output=True, text=True,
        )
        streams = json.loads(probe.stdout or "{}").get("streams", [{}])
        stream = streams[0] if streams else {}
        checks.append(check("the result is a video", stream.get("codec_type") == "video"))
        checks.append(check("one output frame per input frame (50)",
                            stream.get("nb_read_frames") == "50"))
        checks.append(check("plays in browsers (H.264, yuv420p)",
                            (stream.get("codec_name"), stream.get("pix_fmt"))
                            == ("h264", "yuv420p")))

    checks.append(check("text gives 400", send(b"not a video").status_code == 400))
    checks.append(check("an empty file gives 400", send(b"").status_code == 400))
    playlist = b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n"
    checks.append(check("a playlist gives 400", send(playlist).status_code == 400))
    print(f"{sum(checks)} of {len(checks)} checks passed")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
