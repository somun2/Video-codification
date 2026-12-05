import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA_DIR = Path("/data").resolve()

CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}

ALLOWED_ALGORITHMS = {"bicubic", "neighbor", "bilinear", "lanczos"}


def _safe_data_path(raw_path: str) -> Path:
    """Ensure the path stays strictly inside /data."""
    resolved = Path(raw_path).resolve()
    if DATA_DIR not in resolved.parents:
        raise ValueError("Path must be inside /data")
    return resolved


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
            in_path = _safe_data_path(data["input_path"])
            out_path = _safe_data_path(data["output_path"])
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid request: {exc}"})
            return

        if self.path == "/resize":
            factor = int(data.get("factor", 2))
            algorithm = data.get("algorithm", "bicubic")
            if algorithm not in ALLOWED_ALGORITHMS or factor < 1:
                self._send_json(400, {"error": "Invalid resize parameters"})
                return
            cmd = [
                "ffmpeg", "-y", "-i", str(in_path),
                "-vf", f"scale=iw/{factor}:ih/{factor}",
                "-sws_flags", algorithm,
                str(out_path),
            ]
        elif self.path == "/chroma":
            subsampling = data.get("subsampling", "4:2:0")
            if subsampling not in CHROMA_FORMATS:
                self._send_json(400, {"error": "Invalid chroma subsampling"})
                return
            pix_fmt = CHROMA_FORMATS[subsampling]
            vf = f"scale=trunc(iw/2)*2:trunc(ih/2)*2,format={pix_fmt},format=rgb24"
            cmd = ["ffmpeg", "-y", "-i", str(in_path), "-vf", vf, str(out_path)]
        else:
            self._send_json(404, {"error": "Unknown endpoint"})
            return

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            self._send_json(500, {"error": result.stderr})
            return

        self._send_json(200, {"status": "ok", "stderr": result.stderr})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8001), FFmpegHandler)
    print("FFmpeg worker listening on port 8001", flush=True)
    server.serve_forever()