# AI context: Video-codification

Read this before changing code. It holds what you cannot guess from a single file.

## What this repo is

University lab (UPF, Video Codification), built in chapters on the same code:

| Chapter | Where | What |
| --- | --- | --- |
| S1 | `first_seminar.py` | JPEG building blocks. Finished, do not edit. |
| P1 | `practice1/` | The S1 code as a FastAPI service, in Docker. |
| S2 | `practice1/` (code), `seminar2/` (report, evidence) | MPEG-4 features, added as new endpoints of the P1 API. |

## Architecture: two containers

```
client --HTTP:8000--> api container --HTTP:8001--> ffmpeg container
                          |                             |
                          +------ volume /data ---------+
```

- `api`: FastAPI. **It has no FFmpeg installed.**
- `ffmpeg`: Alpine + FFmpeg 6.1.1 + `ffmpeg/worker.py`, a stdlib-only HTTP server. Not published to the host.
- Files travel through the shared volume `/data`. The HTTP body only carries paths and parameters.
- Both containers run as UID 10001, so each can read the temp folders of the other.

## How FFmpeg is called (the rule that is easiest to break)

Never call `subprocess` from `app/`. Every FFmpeg feature needs both routes:

1. `FFMPEG_SERVICE_URL` is set (Docker): `services/` sends an HTTP POST to the worker.
2. It is not set (local development, plain `pytest`): `services/` runs FFmpeg locally.

If you skip the worker, local tests pass and Docker fails.

For **video** both routes use the same file, `ffmpeg/video_commands.py` (stdlib only, copied
into both images). To add a video feature:

1. Write the operation in `ffmpeg/video_commands.py` and add it to `WRITERS` or `READERS`.
   The worker then serves it as `POST /video/<name>`; `worker.py` does not change.
2. Add the endpoint in `app/video.py`. It calls the operation with `_run` or `_video_response`.
3. Add tests in `tests/test_video.py`.

The P1 **image** commands are older and written twice: `services/media.py` and `ffmpeg/worker.py`.
Change both.

- Commands are argument lists, never `shell=True`, always with a timeout.
- The worker receives named operations with parameters, never a raw FFmpeg command.
- The worker checks parameters again and only touches files inside its allowed folders.

## API conventions

- Fixed choices use `Literal[...]`, numbers use `Query(..., ge=, le=)`. FastAPI then answers 422.
- JSON responses have a Pydantic model in `app/schemas.py`.
- Uploads are read in chunks with a size limit: 413 too big, 400 empty or not valid media.
- Temp files: `tempfile` folder with `dir=SHARED_DATA_DIR`, random names. Never use the client's filename.
- Heavy work goes through the job limiter (`run_limited` in `app/jobs.py`): it runs in a thread
  and answers 429 when busy. Images allow 8 jobs, videos 2.
- Video endpoints use Big Buck Bunny (mounted read-only at `/videos`) when there is no upload.
  It is 4K at 60 fps: always cut it with `start` and `duration`.
- Put `except HTTPException: raise` before `except Exception`, or a 429 becomes a 500.
- Error messages for the client are generic: no FFmpeg log, paths or internal URLs.

## Tests

```bash
cd practice1
python -m pytest                          # local, needs ffmpeg installed
docker compose build && docker compose run --rm api pytest   # the one that counts
```

- `TestClient` tests, one success and one failure case per endpoint at least. Coverage must stay >= 70%.
- Generate the test media. The api container has no FFmpeg, so `tests/video_samples.py` builds
  an AVI in plain Python. Never depend on Big Buck Bunny.
- Check the content of the result (size, codec, duration), not only `status_code == 200`.
- Tests must pass both with and without `FFMPEG_SERVICE_URL`.

## Style

Python only, PEP 8, type hints, a short docstring per function. Comments explain why, in simple English.

## Never

- Commit a video. `.gitignore` covers the usual extensions.
- Write the paragraphs the course wants without AI (P1 exercise 5, S2 exercise 9). Leave a TODO for the students.
- Invent results. Numbers in the reports come from a command that was really run.
