"""Tests for Practice 2: converter, jobs, Codec Wars, ladder and web page."""

import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app as api
from ffmpeg.operations import run_operation
from services.jobs import (
    MAX_FINISHED,
    MAX_WAITING,
    JobManager,
    TooManyJobs,
    delete_leftovers,
    read_progress,
)
from services.transcoding import LADDER, _encode_at_bitrate
from services.ffmpeg_client import FFmpegFailed, FFmpegTimeout
from services.video import run_video_operation
from tests.video_samples import make_avi

client = TestClient(api)
VIDEO = make_avi()
CODEC_NAMES = {"vp8": "vp8", "vp9": "vp9", "h265": "hevc", "av1": "av1"}


def has_vmaf() -> bool:
    """The worker has libvmaf. A local FFmpeg may not have it."""
    if os.getenv("FFMPEG_SERVICE_URL") or shutil.which("ffmpeg-vmaf"):
        return True
    filters = subprocess.run(["ffmpeg", "-v", "error", "-filters"],
                             capture_output=True, text=True).stdout
    return " libvmaf " in filters


needs_vmaf = pytest.mark.skipif(not has_vmaf(), reason="needs libvmaf")


def post(url: str, content: bytes = VIDEO, **params):
    return client.post(url, params=params, files={"file": ("a.avi", content)})


def wait(job: dict) -> dict:
    """Follow a job to its end."""
    limit = time.monotonic() + 120
    while job["status"] not in ("done", "failed"):
        assert time.monotonic() < limit, "the job never ended"
        time.sleep(0.1)
        job = client.get(f"/jobs/{job['id']}").json()
    return job


def run_job(kind: str, content: bytes = VIDEO, **params) -> dict:
    response = post(f"/jobs/{kind}", content, **params)
    assert response.status_code == 202, response.text
    return wait(response.json())


def download(job: dict, name: str):
    return client.get(f"/jobs/{job['id']}/files/{name}")


@pytest.mark.parametrize("codec", CODEC_NAMES)
def test_convert(codec):
    response = post("/video/convert", codec=codec, bitrate_kbps=300)
    assert response.status_code == 200, response.text
    container = "webm" if codec.startswith("vp") else "mp4"
    assert response.headers["content-type"] == f"video/{container}"
    info = post("/video/info", response.content).json()
    assert info["video_codec"] == CODEC_NAMES[codec]
    assert info["pix_fmt"] == "yuv420p"
    assert info["duration_seconds"] == pytest.approx(1, abs=0.15)
    tracks = post("/video/tracks", response.content).json()
    assert tracks["track_count"] == 2


def test_convert_without_audio():
    response = post("/video/convert", make_avi(audio=False), codec="vp9")
    assert post("/video/tracks", response.content).json()["track_count"] == 1


@pytest.mark.parametrize("url", ["/video/convert", "/jobs/convert"])
@pytest.mark.parametrize("params", [
    {}, {"codec": "h266"}, {"codec": "av1", "bitrate_kbps": 0},
])
def test_convert_wrong_parameters(url, params):
    assert post(url, **params).status_code == 422


@pytest.mark.parametrize("kind", ["convert", "codec-wars", "ladder"])
def test_jobs_refuse_other_files(kind):
    assert post(f"/jobs/{kind}", b"not a video", codec="av1").status_code == 400


def test_convert_job():
    job = run_job("convert", codec="vp8", bitrate_kbps=300, duration=30)
    assert (job["status"], job["progress"]) == ("done", 100)
    result = job["result"]
    assert result["codec"] == "vp8"
    assert result["encode_seconds"] > 0
    response = download(job, result["file"])
    assert response.headers["content-type"] == "video/webm"
    assert len(response.content) == result["size_bytes"]


def test_job_files_are_protected():
    """Only results can be downloaded, never the upload or a path."""
    job = run_job("convert", codec="vp8")
    for name in ("upload", "vp8.webm.progress", "missing.mp4",
                 "..%2F..%2Fetc%2Fpasswd"):
        assert download(job, name).status_code == 404


def test_unknown_job():
    assert client.get("/jobs/nothing").status_code == 404


@needs_vmaf
def test_codec_wars():
    job = run_job("codec-wars", bitrate_kbps=300, height=144)
    assert job["status"] == "done", job["error"]
    results = job["result"]["results"]
    assert [r["codec"] for r in results] == list(CODEC_NAMES)
    for result in results:
        assert 50 < result["vmaf_min"] <= result["vmaf"] <= 100
        assert result["target_kbps"] == 300 and 1 <= result["tries"] <= 3
        assert download(job, result["file"]).status_code == 200


@needs_vmaf
def test_vmaf_of_the_same_video_is_the_maximum():
    clip = {"start": 0, "duration": 1, "height": 144}
    with tempfile.TemporaryDirectory(dir=os.getenv("SHARED_DATA_DIR")) as tmp:
        source, reference = Path(tmp) / "in.avi", Path(tmp) / "reference.mkv"
        source.write_bytes(VIDEO)
        run_video_operation("reference", source, reference, **clip)
        assert run_video_operation("vmaf", reference)["mean"] > 95


def test_ladder_of_a_small_video():
    """Never bigger than the source: 144 lines give one rung."""
    job = run_job("ladder")
    assert job["status"] == "done", job["error"]
    assert [r["height"] for r in job["result"]["rungs"]] == [144]


def test_ladder_is_playable_hls():
    big = post("/video/resize", make_avi(seconds=5), height=720).content
    job = run_job("ladder", big, duration=5)
    assert job["status"] == "done", job["error"]
    heights = [h for h in LADDER if h <= 720]
    assert [r["height"] for r in job["result"]["rungs"]] == heights

    master = download(job, job["result"]["playlist"])
    assert master.headers["content-type"] == "application/vnd.apple.mpegurl"
    assert 'TYPE=AUDIO' in master.text
    sizes = re.findall(r"RESOLUTION=\d+x(\d+)", master.text)
    assert [int(size) for size in sizes] == heights
    # Not sorted: this simple picture does not need the bitrate of each rung
    assert len(re.findall(r"[:,]BANDWIDTH=[1-9]\d+", master.text)) == len(heights)

    # All the rungs have segments with the same durations, and they exist
    durations = []
    for name in re.findall(r"^\w+\.m3u8$", master.text, re.M):
        playlist = download(job, name).text
        durations.append(re.findall(r"#EXTINF:([\d.]+)", playlist))
        for segment in re.findall(r"^\S+\.m4s$", playlist, re.M):
            assert download(job, segment).status_code == 200
    assert len(durations) == len(heights)
    assert all(d == durations[0] for d in durations)
    assert [round(float(d)) for d in durations[0]] == [2, 2, 1]


def test_ladder_without_audio():
    job = run_job("ladder", make_avi(audio=False))
    master = download(job, job["result"]["playlist"]).text
    assert "TYPE=AUDIO" not in master


def test_failed_job(monkeypatch):
    def fail(name, *args, **kwargs):
        raise FFmpegFailed("secret path")

    monkeypatch.setattr("services.jobs.run_video_operation", fail)
    job = run_job("convert", codec="vp8")
    assert (job["status"], job["error"]) == ("failed", "Video processing failed.")


@pytest.mark.parametrize("error, text", [
    (FFmpegTimeout("x"), "too long"),
    (ValueError("bad clip"), "bad clip"),
    (KeyError("secret"), "Unexpected"),
])
def test_job_errors(error, text):
    def work(job):
        raise error

    jobs = JobManager()
    job = jobs.create("test")
    jobs._execute(job, work, ())
    assert job.status == "failed"
    assert text in job.error and "secret" not in job.error


def test_queue_limit():
    jobs = JobManager()
    release = threading.Event()
    waiting = [jobs.create("test") for _ in range(MAX_WAITING)]
    for job in waiting:
        jobs.start(job, lambda job: {"done": release.wait(10)})
    with pytest.raises(TooManyJobs):
        jobs.create("test")
    release.set()
    jobs._pool.shutdown(wait=True)
    assert all(job.status == "done" for job in waiting)


@pytest.mark.parametrize("factor, tries", [(1.0, 1), (1.3, 2), (0.8, 2)])
def test_bitrate_is_corrected(monkeypatch, factor, tries):
    """An encoder that always misses by the same factor needs one more try."""
    asked = []

    def encode(job, source, target, label, **params):
        asked.append(params["bitrate_kbps"])
        return {"actual_kbps": round(asked[-1] * factor),
                "target_kbps": asked[-1]}

    monkeypatch.setattr("services.transcoding._encode", encode)
    job = JobManager().create("test")
    result = _encode_at_bitrate(job, job.folder, "av1", 1000)
    assert result["tries"] == len(asked) == tries
    assert result["actual_kbps"] == pytest.approx(1000, rel=0.03)
    assert result["target_kbps"] == 1000


def test_full_queue_gives_429(monkeypatch):
    def full(kind):
        raise TooManyJobs

    monkeypatch.setattr("app.transcoding.manager.create", full)
    assert post("/jobs/convert", codec="vp8").status_code == 429


def test_old_jobs_are_deleted():
    jobs = JobManager()
    created = []
    for _ in range(MAX_FINISHED + 1):
        job = jobs.create("test")
        job.status = "done"
        created.append(job)
    assert jobs.get(created[0].id) is None
    assert not created[0].folder.exists()
    assert created[-1].folder.exists()


def test_inputs_are_deleted_when_a_job_ends():
    def work(job):
        (job.folder / "reference.mkv").write_text("big")
        (job.folder / "result.mp4").write_text("small")
        return {}

    jobs = JobManager()
    job = jobs.create("test")
    jobs._execute(job, work, ())
    assert [path.name for path in job.folder.iterdir()] == ["result.mp4"]


def test_leftovers_of_another_server_are_deleted(monkeypatch, tmp_path):
    (tmp_path / "job_old").mkdir()
    (tmp_path / "other").mkdir()
    monkeypatch.setenv("SHARED_DATA_DIR", str(tmp_path))
    delete_leftovers()
    assert [path.name for path in tmp_path.iterdir()] == ["other"]


def test_read_progress(tmp_path):
    log = tmp_path / "x.progress"
    assert read_progress(log, 10) == 0  # FFmpeg has not started
    log.write_text("out_time_us=N/A\nout_time_us=1000000\nout_time_us=5000000\n")
    assert read_progress(log, 10) == 0.5
    assert read_progress(log, 2) == 1


@pytest.mark.parametrize("name, params", [
    ("convert", {"codec": "x;id", "bitrate_kbps": 100}),
    ("convert", {"codec": "vp8", "bitrate_kbps": "100k"}),
    ("convert", {"codec": "vp8", "bitrate_kbps": 100, "for_streaming": True}),
    ("package_hls", None),
])
def test_operations_check_their_parameters(tmp_path, name, params):
    clip = {"start": 0, "duration": 1, "height": 360}
    values = {"heights": "../x"} if params is None else {**clip, **params}
    with pytest.raises(ValueError):
        run_operation(f"video/{name}", tmp_path / "in", tmp_path / "out.mp4", values)


@pytest.mark.parametrize("name, source, output, params", [
    ("video/probe", "/etc/passwd", None, {}),
    ("video/probe", "/data/../etc/passwd", None, {}),
    ("image/resize", "/data/a.png", "/worker.py", {"factor": 2, "algorithm": "bicubic"}),
    ("image/metrics", "/data/a.png", None, {"reference_path": "/etc/passwd"}),
])
def test_worker_refuses_other_folders(name, source, output, params):
    data = {"input_path": source, "output_path": output, "params": params}
    message = "outside the allowed folders"
    if url := os.getenv("FFMPEG_SERVICE_URL"):
        response = httpx.post(f"{url}/{name}", json=data)
        assert response.status_code == 400
        assert message in response.json()["error"]
    else:
        from ffmpeg.worker import run_request  # Not in the api container
        with pytest.raises(ValueError, match=message):
            run_request(name, data)


def test_web_page():
    page = client.get("/")
    assert page.status_code == 200 and "Monster API" in page.text
    for file in re.findall(r'(?:src|href)="([\w.]+)"', page.text):
        assert client.get(f"/{file}").status_code == 200, file
    assert client.get("/health").json() == {"status": "ok"}
