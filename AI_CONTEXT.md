# AI context: Video-codification

Read this before changing code. It holds what you cannot guess from a single file.

## What this repo is

University lab (UPF, Video Codification), built in chapters on the same code:

| Chapter | Where | What |
| --- | --- | --- |
| S1 | `first_seminar.py` | JPEG building blocks. Finished, do not edit. |
| P1 | `practice1/` | The S1 code as a FastAPI service, in Docker. |
| S2 | `practice1/` (code), `seminar2/` (report, evidence) | MPEG-4 features, added as new endpoints of the P1 API. |
| P2 | `practice1/` (code), `practice2/` (report, evidence) | Codecs, HLS ladder, background jobs, web page. |

## Architecture: two containers

```
client --HTTP:8000--> api container --HTTP:8001--> ffmpeg container
                          |                             |
                          +------ volume /data ---------+
```

- `api`: FastAPI. **It has no FFmpeg installed.**
- `ffmpeg`: Alpine + FFmpeg 6.1.1 + `ffmpeg/worker.py`, a stdlib-only HTTP server. Not published to the host.
- The `ffmpeg` container has a second program, `ffmpeg-vmaf`: Alpine has no `libvmaf`. Use it only to
  measure. All encodes use the normal `ffmpeg`.
- The web page is `app/static/` (no framework, no build step), served by the API at `/`.
- Files travel through the shared volume `/data`. The HTTP body only carries paths and parameters.
- Both containers run as UID 10001, so each can read the temp folders of the other.

## How FFmpeg is called (the rule that is easiest to break)

Never call `subprocess` from `app/`. Every FFmpeg feature needs both routes:

1. `FFMPEG_SERVICE_URL` is set (Docker): `services/` sends an HTTP POST to the worker.
2. It is not set (local development, plain `pytest`): `services/` runs FFmpeg locally.

If you skip the worker, local tests pass and Docker fails.

`services/ffmpeg_client.py` chooses the route. Both use the same files, `ffmpeg/video_commands.py` and
`ffmpeg/image_commands.py` (stdlib only, copied into both images). To add a video feature:

1. Write the operation in `ffmpeg/video_commands.py` and add it to `WRITERS` or `READERS`.
   The worker then serves it as `POST /video/<name>`; `worker.py` does not change.
2. Add the endpoint in `app/video.py`. It calls the operation with `_run` or `_video_response`.
3. Add tests in `tests/test_video.py`.

### Long work: jobs (P2)

Anything longer than about a minute is a job, not a request. `services/jobs.py` has the queue (one
job at a time), `services/transcoding.py` the workflows, `app/transcoding.py` the endpoints.

- A workflow only combines operations with `job.run(label, name, source, output, ...)`. Set
  `job.step_count` first, or the progress is wrong.
- FFmpeg writes `<output>.progress` in `/data` and the API reads it. New encodes need
  `_report_progress(output)`.
- Files of a job have fixed names (`REFERENCE_NAME`, `RUNG_NAME`), so the worker never receives extra paths.
- Only the file types in `MEDIA_TYPES` can be downloaded.

Images work in the same way: `ffmpeg/image_commands.py` and `services/media.py`. A new file in `ffmpeg/`
must be added to both Dockerfiles and to `practice1/.dockerignore`.

- Commands are argument lists, never `shell=True`, always with a timeout.
- The worker receives named operations with parameters, never a raw FFmpeg command.
- The worker checks parameters again and only touches files inside its allowed folders. It treats every
  parameter whose name ends in `_path` as a path.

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

## Video traps (each one gave a wrong result here)

- **VMAF, PSNR, SSIM:** number the frames with `setpts=N/25/TB` in both inputs. With the original times,
  MP4 files are compared with the wrong frame and lose 8 or 9 points of VMAF. No error is shown.
- **4:4:4 against 4:2:0 in x264:** use `psy=0`, or 4:4:4 can be the smallest file.
- **`codecview=block=1`** crashes without a border (`pad`, then `crop`).
- **Bitrate:** simple test videos use much less than the target. Do not test for an exact bitrate.
- **HLS:** all the rungs need keyframes at the same times. The light build of hls.js has no separate audio.
- **Browser tests:** a player with a 30 s buffer downloads a short clip at once and never adapts.

## Work rules

- Before you say "done": tests in Docker, and one real call to what you changed. Report the numbers you saw.
- If a test fails, decide first if the code or the test is wrong, and say which one.
- Do not commit, push or open a PR unless the user asks.
- Reusable commands are in `.claude/commands/`: `/new-video-feature`, `/verify`, `/review-changes`.

## Style

Python only, PEP 8, type hints, a short docstring per function. Comments explain why, in simple English.

## Never

- Commit a video. `.gitignore` covers the usual extensions.
- Write the paragraphs the course wants without AI (P1 exercise 5, S2 exercise 9, P2 exercises 3 and 10). Leave a TODO for the students.
- Invent results. Numbers in the reports come from a command that was really run.
