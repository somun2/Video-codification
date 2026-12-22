"""Background jobs with progress (Practice 2).

A transcode can take minutes, too long for one HTTP request. A job runs in a
thread, keeps its files in its own folder and can be asked for its progress.
Jobs live in memory: they are lost when the API restarts.
"""

import logging
import os
import re
import shutil
import tempfile
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ffmpeg.video_commands import REFERENCE_NAME, progress_path
from services.ffmpeg_client import FFmpegFailed, FFmpegTimeout
from services.video import run_video_operation

logger = logging.getLogger(__name__)

MAX_WAITING = 5   # New jobs are refused when this many are not finished
MAX_FINISHED = 5  # The files of older jobs are deleted
FOLDER_PREFIX = "job_"
UPLOAD_NAME = "upload"


class TooManyJobs(Exception):
    """The queue is full."""


def read_progress(path: Path, seconds: float) -> float:
    """Read how much of a clip FFmpeg has done, from 0 to 1."""
    try:
        times = re.findall(r"^out_time_us=(\d+)$", path.read_text(), re.M)
    except OSError:  # FFmpeg has not started yet
        return 0.0
    return min(int(times[-1]) / 1e6 / seconds, 1.0) if times else 0.0


class Job:
    """One background task made of several FFmpeg operations."""

    def __init__(self, kind: str) -> None:
        self.id = uuid.uuid4().hex
        self.kind = kind
        self.status = "queued"
        self.step = "Waiting"
        self.error: str | None = None
        self.result: dict | None = None
        # Python deletes this folder when the API stops
        self._folder = tempfile.TemporaryDirectory(
            prefix=FOLDER_PREFIX, dir=os.getenv("SHARED_DATA_DIR")
        )
        self.folder = Path(self._folder.name)
        self.step_count = 1
        self._steps_started = 0
        self._current: tuple[Path, float] | None = None

    @property
    def finished(self) -> bool:
        return self.status in ("done", "failed")

    @property
    def progress(self) -> float:
        """Percent done. Every step counts the same, whatever it needs."""
        if self.status == "done":
            return 100.0
        if not self._steps_started:
            return 0.0
        part = read_progress(*self._current) if self._current else 0.0
        done = (self._steps_started - 1 + part) / self.step_count
        return round(100 * min(done, 1), 1)

    def run(self, label: str, name: str, source: Path,
            output: Path | None = None, **params) -> dict:
        """Run one video operation as the next step of this job."""
        self._current = (
            (progress_path(output), params["duration"])
            if output and "duration" in params else None
        )
        self._steps_started += 1
        self.step = label
        return run_video_operation(name, source, output, **params)

    def skip_to_step(self, number: int) -> None:
        """Count steps as done when they were not necessary."""
        self._steps_started = max(self._steps_started, number)
        self._current = None

    @staticmethod
    def probe(path: Path) -> dict:
        """Describe a file of the job. Too fast to count as a step."""
        return run_video_operation("probe", path)

    def delete_inputs(self) -> None:
        """Free the space of the files that only the encodes needed.

        The lossless reference of 20 s at 1080p is almost 1 GB.
        """
        for name in (UPLOAD_NAME, REFERENCE_NAME):
            (self.folder / name).unlink(missing_ok=True)

    def delete_files(self) -> None:
        self._folder.cleanup()


class JobManager:
    """Run jobs one by one: FFmpeg already uses every CPU core.

    It also makes the encoding times of Codec Wars comparable.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def create(self, kind: str) -> Job:
        """Register a job. Raise TooManyJobs if the queue is full."""
        with self._lock:
            finished = [job for job in self._jobs.values() if job.finished]
            if len(self._jobs) - len(finished) >= MAX_WAITING:
                raise TooManyJobs
            for old in finished[:max(0, len(finished) - MAX_FINISHED + 1)]:
                del self._jobs[old.id]
                old.delete_files()
            job = Job(kind)
            self._jobs[job.id] = job
            return job

    def start(self, job: Job, work: Callable[..., dict], *args) -> None:
        """Queue work(job, *args). Its return value is the result."""
        self._pool.submit(self._execute, job, work, args)

    @staticmethod
    def _execute(job: Job, work: Callable[..., dict], args: tuple) -> None:
        job.status = "running"
        try:
            job.result = work(job, *args)
            job.delete_inputs()
            job.status, job.step = "done", "Finished"
            return
        except ValueError as exc:  # Our own messages, safe to show
            job.error = f"Invalid request: {exc}."
        except FFmpegTimeout:
            job.error = "Processing took too long. Try a shorter duration."
        except FFmpegFailed:
            job.error = "Video processing failed."
        except Exception:
            logger.exception("Job %s failed", job.id)
            job.error = "Unexpected error."
        job.delete_inputs()
        job.status = "failed"


def delete_leftovers() -> None:
    """Delete the jobs of a server that was stopped in the middle of one.

    Only for the start of the server, and only in our own shared folder.
    """
    if shared := os.getenv("SHARED_DATA_DIR"):
        for folder in Path(shared).glob(f"{FOLDER_PREFIX}*"):
            shutil.rmtree(folder, ignore_errors=True)


manager = JobManager()
