"""Tests for the Seminar 2 video endpoints.

They use the local FFmpeg, or the worker container when FFMPEG_SERVICE_URL is
set. The results are checked with our own /video/info and /video/tracks.
"""

import io
import os
import shutil
import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.video
from app.main import app as api
from ffmpeg import video_commands
from ffmpeg.operations import run_operation
from services.ffmpeg_client import FFmpegFailed, FFmpegTimeout
from services.video import summarize_gop, video_stream
from tests.video_samples import make_avi

client = TestClient(api)
VIDEO = make_avi()
VIDEO_ENDPOINTS = ["resize", "chroma", "container", "motion-vectors", "histogram"]
ALL_ENDPOINTS = [
    *VIDEO_ENDPOINTS, "chroma/compare", "info", "tracks", "gop", "thumbnail",
]


def post(endpoint: str, content: bytes = VIDEO, **params):
    return client.post(
        f"/video/{endpoint}", params=params,
        files={"file": ("video.avi", content, "video/x-msvideo")},
    )


def info_of(response) -> dict:
    """Check that the response is an MP4 and return its data."""
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "video/mp4"
    result = post("info", response.content)
    assert result.status_code == 200, result.text
    return result.json()


def test_resize_keeps_aspect_ratio():
    info = info_of(post("resize", height=288))
    assert (info["width"], info["height"]) == (320, 288)
    assert info["duration_seconds"] == pytest.approx(1, abs=0.1)


def test_resize_with_width():
    info = info_of(post("resize", height=200, width=301))
    assert (info["width"], info["height"]) == (300, 200)


@pytest.mark.parametrize("subsampling, pix_fmt", [
    ("4:4:4", "yuv444p"), ("4:2:2", "yuv422p"), ("4:2:0", "yuv420p"),
])
def test_chroma(subsampling, pix_fmt):
    assert info_of(post("chroma", subsampling=subsampling))["pix_fmt"] == pix_fmt


def test_chroma_compare():
    data = post("chroma/compare").json()
    assert [r["subsampling"] for r in data["results"]] == ["4:4:4", "4:2:2", "4:2:0"]
    sizes = [r["size_bytes"] for r in data["results"]]
    assert sizes == sorted(sizes, reverse=True)  # 4:4:4 is the biggest
    assert data["results"][0]["percent_of_444"] == 100


def test_info():
    data = post("info").json()
    assert (data["width"], data["height"], data["fps"]) == (160, 144, 25)
    assert data["video_codec"] == "rawvideo"
    assert data["size_bytes"] == len(VIDEO)
    assert data["level"] is None


def test_info_h264_level():
    info = info_of(post("resize", height=144))
    assert info["video_codec"] == "h264"
    assert info["profile"] == "High"
    assert float(info["level"]) < 6.3


def test_container_has_four_tracks():
    response = post("container", duration=1)
    assert info_of(response)["duration_seconds"] == pytest.approx(1, abs=0.15)
    data = post("tracks", response.content).json()
    assert data["track_count"] == 4
    tracks = [(t["type"], t["codec"], t["channels"]) for t in data["tracks"]]
    assert tracks[:3] == [
        ("video", "h264", None), ("audio", "aac", 1), ("audio", "mp3", 2),
    ]
    assert tracks[3][:2] == ("audio", "ac3")


def test_container_without_audio():
    response = post("container", make_avi(audio=False))
    assert response.status_code == 400
    assert "no audio" in response.json()["detail"]


def test_motion_vectors_keeps_size():
    info = info_of(post("motion-vectors"))
    assert (info["width"], info["height"]) == (160, 144)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs local FFmpeg")
def test_motion_vectors_are_drawn(tmp_path):
    """There are visible lines on the borders of the 16x16 macroblocks.

    codecview adds a fixed number to the pixels, so a line is darker or
    lighter than the picture. Only the difference matters.
    """
    target = tmp_path / "vectors.mp4"
    target.write_bytes(post("motion-vectors").content)
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", target, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        check=True, capture_output=True,
    ).stdout
    columns = np.frombuffer(raw, np.uint8).reshape(144, 160).mean(axis=0)
    assert abs(columns[32:144:16].mean() - columns[40:152:16].mean()) > 20


def test_histogram_size():
    info = info_of(post("histogram"))
    # 160x144 scaled to a height of 636, plus the 256 columns of the histogram
    assert info["height"] == 636
    assert info["width"] == pytest.approx(706 + 256, abs=2)


def test_gop_of_the_original():
    data = post("gop").json()
    assert data["sequence"] == "I" * 25  # Raw video has only I-frames
    assert data["g"] is None


def test_gop_encoded():
    data = post("gop", g=12, bf=2).json()
    assert data["frame_count"] == 25
    assert [i for i, t in enumerate(data["sequence"]) if t == "I"] == [0, 12, 24]
    assert data["sequence"].startswith("IBBPBBP")
    assert data["total_bytes"] == sum(f["size_bytes"] for f in data["frames"])
    assert sum(t["count"] for t in data["by_type"].values()) == 25


def test_gop_without_b_frames():
    assert "B" not in post("gop", g=25, bf=0).json()["sequence"]


def test_gop_needs_both_values():
    assert post("gop", g=12).status_code == 400


def test_cover_art_is_not_a_video():
    cover = {"codec_type": "video", "disposition": {"attached_pic": 1}}
    assert video_stream({"streams": [cover]}) is None


def test_gop_summary_of_nothing():
    assert summarize_gop({})["sequence"] == ""


@pytest.mark.parametrize("endpoint", ALL_ENDPOINTS)
def test_not_a_video(endpoint):
    response = post(endpoint, b"this is not a video")
    assert response.status_code == 400
    assert response.json()["detail"] == "Uploaded file is not a valid video."


@pytest.mark.parametrize("playlist", [
    b"#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:///etc/passwd\n",
    b"ffconcat version 1.0\nfile /etc/passwd\n",
])
def test_playlists_are_rejected(playlist):
    assert post("info", playlist).status_code == 400


def test_empty_upload():
    assert post("info", b"").status_code == 400


def test_upload_too_big(monkeypatch):
    monkeypatch.setattr(app.video, "MAX_VIDEO_BYTES", 1000)
    assert post("info").status_code == 413


def test_resolution_too_big(monkeypatch):
    monkeypatch.setattr(app.video, "MAX_VIDEO_PIXELS", 1000)
    assert post("info").status_code == 400


def jpeg_of(response) -> Image.Image:
    """Check that the response is a JPEG and return it decoded."""
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/jpeg"
    image = Image.open(io.BytesIO(response.content))
    assert image.format == "JPEG"
    return image.convert("RGB")


def test_thumbnail_is_the_frame():
    """The sample is 160x144: a bigger height must not scale it up."""
    first = jpeg_of(post("thumbnail", at=0, height=1080))
    later = jpeg_of(post("thumbnail", at=0.5, height=1080))
    assert first.size == later.size == (160, 144)
    # The white square moves, so two times give two different pictures.
    difference = np.abs(np.asarray(first, int) - np.asarray(later, int))
    assert difference.mean() > 1


@pytest.mark.parametrize("at", [1, 5, 0.99])
def test_thumbnail_after_the_end(at):
    """1 and 5 are after the end; 0.99 is after the last frame (0.96)."""
    response = post("thumbnail", at=at)
    assert response.status_code == 400
    assert "after" in response.json()["detail"]


def test_thumbnail_command(monkeypatch, tmp_path):
    """Review of PR #2: skip cover art, and never accept an old JPEG."""
    commands = []
    monkeypatch.setattr(video_commands, "_ffmpeg", lambda *a: commands.append(a))
    output = tmp_path / "thumbnail.jpg"
    output.write_bytes(b"old jpeg")
    with pytest.raises(ValueError):
        video_commands.thumbnail(tmp_path / "in", output, at=1, height=360)
    assert not output.exists()
    assert "0:V:0" in commands[0]


def test_start_after_the_end():
    assert post("resize", start=50).status_code == 400


@pytest.mark.parametrize("endpoint, params", [
    ("resize", {"height": 100000}),
    ("resize", {"duration": 600}),
    ("chroma", {"subsampling": "4:2:0;id"}),
    ("gop", {"g": 0, "bf": 0}),
    ("thumbnail", {"height": 100}),
    ("thumbnail", {"height": 2160}),
    ("thumbnail", {"at": -1}),
])
def test_invalid_parameters(endpoint, params):
    assert post(endpoint, **params).status_code == 422


def test_sample_video(monkeypatch, tmp_path):
    """Without an upload, the API uses the sample video."""
    folder = os.getenv("SHARED_DATA_DIR") or tmp_path
    sample = os.path.join(folder, "test_sample.avi")
    with open(sample, "wb") as out:
        out.write(VIDEO)
    try:
        monkeypatch.setenv("SAMPLE_VIDEO", sample)
        assert client.post("/video/info").json()["width"] == 160
    finally:
        os.remove(sample)


def test_docs_show_a_file_button():
    """Swagger UI needs a plain binary field, not a list of types."""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    field = schemas["Body_info_video_info_post"]["properties"]["file"]
    assert field["type"] == "string"
    assert "file" not in schemas["Body_info_video_info_post"].get("required", [])


def test_sample_video_missing(monkeypatch):
    monkeypatch.delenv("SAMPLE_VIDEO", raising=False)
    assert client.post("/video/info").status_code == 400


@pytest.mark.parametrize("error, status", [
    (FFmpegTimeout("x"), 504), (FFmpegFailed("secret path"), 500),
])
def test_errors_are_generic(monkeypatch, error, status):
    real = app.video.run_video_operation

    def fail(name, *args, **kwargs):
        if name == "probe":
            return real(name, *args, **kwargs)
        raise error

    monkeypatch.setattr(app.video, "run_video_operation", fail)
    response = post("histogram")
    assert response.status_code == status
    assert "secret" not in response.text


@pytest.mark.parametrize("name, params", [
    ("rm", {}),
    ("resize", {"start": 0, "duration": 1, "height": 9999}),
    ("resize", {"start": 0, "duration": "1;id", "height": 360}),
    ("resize", {"unknown": 1}),
    ("chroma", {"start": 0, "duration": 1, "height": 360, "subsampling": "x"}),
    ("thumbnail", {"at": 0, "height": 9999}),
    ("thumbnail", {"at": "1;id", "height": 360}),
])
def test_operations_check_their_parameters(tmp_path, name, params):
    """The worker calls this function with data that it does not trust."""
    with pytest.raises(ValueError):
        run_operation(f"video/{name}", tmp_path / "in", tmp_path / "out.mp4", params)
