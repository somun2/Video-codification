"""HTTP server of the ffmpeg container. It only runs named operations.

POST /<kind>/<operation> with {"input_path", "output_path", "params"}.
"""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ffmpeg.operations import run_operation

DATA_DIR = Path("/data").resolve()
VIDEOS_DIR = Path("/videos").resolve()  # Read-only folder with Big Buck Bunny


def safe_path(raw_path: str, *folders: Path) -> Path:
    """Return the real path if it is inside one of the folders."""
    resolved = Path(raw_path).resolve()
    if not any(folder in resolved.parents for folder in folders):
        raise ValueError("path is outside the allowed folders")
    return resolved


def run_request(name: str, data: dict) -> dict:
    """Check the paths of a request and run its operation."""
    source = safe_path(data["input_path"], DATA_DIR, VIDEOS_DIR)
    raw_output = data.get("output_path")
    output = safe_path(raw_output, DATA_DIR) if raw_output else None
    params = {
        key: str(safe_path(value, DATA_DIR)) if key.endswith("_path") else value
        for key, value in data["params"].items()
    }
    return run_operation(name, source, output, params)


class FFmpegHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length))
            self._send_json(200, run_request(self.path.strip("/"), data))
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            self._send_json(400, {"error": str(exc)})
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg processing timed out"})
        except subprocess.CalledProcessError as exc:
            self._send_json(500, {"error": exc.stderr})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8001), FFmpegHandler)
    print("FFmpeg worker listening on port 8001", flush=True)
    server.serve_forever()
