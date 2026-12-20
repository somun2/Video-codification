import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from video_commands import run_operation

DATA_DIR = Path("/data").resolve()
VIDEOS_DIR = Path("/videos").resolve()  # Read-only folder with Big Buck Bunny

CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}

ALLOWED_ALGORITHMS = {"bicubic", "neighbor", "bilinear", "lanczos"}
ALLOWED_CODECS = {"jpeg", "jpeg2000"}


def _safe_data_path(raw_path: str) -> Path:
    """Ensure the path stays strictly inside /data."""
    resolved = Path(raw_path).resolve()
    if DATA_DIR not in resolved.parents:
        raise ValueError("Path must be inside /data")
    return resolved


def _safe_source_path(raw_path: str) -> Path:
    """Videos can be read from /data or from /videos."""
    resolved = Path(raw_path).resolve()
    if VIDEOS_DIR in resolved.parents:
        return resolved
    return _safe_data_path(raw_path)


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
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return

        if self.path.startswith("/video/"):
            self._handle_video(self.path.removeprefix("/video/"), data)
            return

        if self.path == "/metrics":
            self._handle_metrics(data)
            return

        try:
            in_path = _safe_data_path(data["input_path"])
            out_path = _safe_data_path(data["output_path"])
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid path: {exc}"})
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
        elif self.path == "/encode":
            codec = data.get("codec")
            quality = int(data.get("quality", 10))
            if codec not in ALLOWED_CODECS or quality < 1 or quality > 255:
                self._send_json(400, {"error": "Invalid encode parameters"})
                return
            if codec == "jpeg":
                cmd = [
                    "ffmpeg", "-y", "-i", str(in_path),
                    "-pix_fmt", "yuvj420p",
                    "-qmax", "255", "-q:v", str(quality),
                    str(out_path),
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-i", str(in_path),
                    "-c:v", "jpeg2000", "-pix_fmt", "yuv420p",
                    "-q:v", str(quality),
                    str(out_path),
                ]
        else:
            self._send_json(404, {"error": "Unknown endpoint"})
            return

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg processing timed out"})
            return
        if result.returncode != 0:
            self._send_json(500, {"error": result.stderr})
            return

        self._send_json(200, {"status": "ok", "stderr": result.stderr})

    def _handle_video(self, operation: str, data: dict) -> None:
        """Run one of the named operations of video_commands.py."""
        try:
            source = _safe_source_path(data["input_path"])
            raw_output = data.get("output_path")
            output = _safe_data_path(raw_output) if raw_output else None
            result = run_operation(operation, source, output, data["params"])
        except (KeyError, TypeError, ValueError) as exc:
            self._send_json(400, {"error": str(exc)})
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg processing timed out"})
        except subprocess.CalledProcessError as exc:
            self._send_json(500, {"error": exc.stderr})
        else:
            self._send_json(200, result)

    def _handle_metrics(self, data: dict) -> None:
        try:
            ref_path = _safe_data_path(data["reference_path"])
            dist_path = _safe_data_path(data["distorted_path"])
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid path: {exc}"})
            return

        try:
            psnr_res = subprocess.run(
                ["ffmpeg", "-i", str(dist_path), "-i", str(ref_path), "-lavfi", "psnr", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg PSNR timed out"})
            return

        if psnr_res.returncode != 0:
            self._send_json(500, {"error": psnr_res.stderr})
            return

        try:
            ssim_res = subprocess.run(
                ["ffmpeg", "-i", str(dist_path), "-i", str(ref_path), "-lavfi", "ssim", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "FFmpeg SSIM timed out"})
            return

        if ssim_res.returncode != 0:
            self._send_json(500, {"error": ssim_res.stderr})
            return

        self._send_json(
            200,
            {
                "status": "ok",
                "psnr_stderr": psnr_res.stderr,
                "ssim_stderr": ssim_res.stderr,
            },
        )


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", 8001), FFmpegHandler)
    print("FFmpeg worker listening on port 8001", flush=True)
    server.serve_forever()