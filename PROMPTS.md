# Practice 1 — AI Prompt Log & Verification (`PROMPTS.md`)

This document records the AI prompts used across Exercises 1–10 of Practice 1 (*JPEG as a Service*), the manual fixes and debugging adjustments made along the way, and how each deliverable was verified.

> **Note on the Exercise 5 No-AI Rule:** The one-paragraph inter-container communication justification in `README.md` was written completely manually without AI assistance.

---

## Exercise 1 — FastAPI + Docker

### Prompt
> Explain step by step how to set up Exercise 1 inside my existing `Video-codification` repository: create a minimal FastAPI app (`practice1/app/main.py`) exposing `GET /health` returning `{"status": "ok"}`, add `requirements.txt`, `.dockerignore`, and a `python:3.12-slim` `Dockerfile` running Uvicorn on port 8000.

### Manual Adjustments & Verification
- Built and ran the container in GitHub Codespaces (`docker build -t jpeg-api .` and `docker run -p 8000:8000 jpeg-api`).
- Verified `GET /health` returned HTTP `200` (`{"status": "ok"}`) and captured the Swagger UI screenshot at `http://localhost:8000/docs`.

---

## Exercise 2 — Standalone FFmpeg Container

### Prompt
> Create a separate lightweight `practice1/ffmpeg/Dockerfile` based on `alpine:3.20` whose sole purpose is running FFmpeg via `ENTRYPOINT ["ffmpeg"]` and `CMD ["-version"]`.

### Manual Adjustments & Verification
- Built the standalone image (`docker build -t p1-ffmpeg ./ffmpeg`) and saved the output of `docker run --rm p1-ffmpeg -version`.
- Verified required codecs and filters (`mjpeg`, `jpeg2000`, `psnr`, `ssim`) were present using `-encoders` and `-filters`.

---

## Exercise 3 — Migrate and Refactor Seminar 1

### Prompt
> Refactor my Seminar 1 `first_seminar.py` (already updated for Codespaces Linux paths) into clean Python packages under `practice1/services/` (`color.py`, `dct.py`, `dwt.py`, `encoding.py`, `jpeg.py`, `media.py`) without top-level execution code, and migrate `tests/test_first_seminar.py` with `pyproject.toml`.

### Manual Adjustments & Verification
- Stripped the bottom ~65 lines of top-level demo script code so importing `services/` inside Docker never touches hardcoded paths.
- Extracted the Seminar 1 Task 8 mini-JPEG pipeline into `services/jpeg.py` so it could be reused directly by Exercise 4.
- Configured `practice1/pyproject.toml` (`pythonpath = ["."]`, `testpaths = ["tests"]`) so `pytest` resolves `services` and `app` cleanly.
- Verified with `pytest -v` (**10 passed**) and rebuilt `jpeg-api` to confirm the updated `Dockerfile` copies `services/`.

---

## Exercise 4 — Build the Four Core Endpoints

### Prompt
> Implement `POST /color/rgb-to-yuv`, `POST /image/resize`, `POST /image/chroma`, and `POST /jpeg/encode` in `practice1/app/main.py` using Pydantic schemas in `app/schemas.py`, `Literal` query validation, and edge padding to multiples of 8 in `services/jpeg.py` for arbitrary upload dimensions.

### Manual Adjustments & Verification
- Added `python-multipart` to `requirements.txt` for `UploadFile` handling.
- Added edge padding/cropping in `services/jpeg.py` (fixing the S1 limitation where only multiples of 8 like `896x896` worked) and a `math.isfinite()` check so flat images with infinite PSNR serialize cleanly as `null` in JSON.
- Used `format={pix_fmt},format=rgb24` in `chroma_subsample_image()` so FFmpeg genuinely applies `yuv444p`/`yuv422p`/`yuv420p` before converting back to viewable RGB PNG.
- Tested all 4 endpoints live in `/docs` and saved screenshots of each returning HTTP `200`.

---

## Exercise 5 — Connect Containers with Docker Compose

### Prompt
> Connect the `api` and `ffmpeg` containers in `practice1/docker-compose.yml` over a private network (`jpeg_net`) with a shared volume (`shared_data:/data`). Add a lightweight Python HTTP worker (`practice1/ffmpeg/worker.py`) on internal port `8001` while keeping `ENTRYPOINT ["ffmpeg"]` intact for standalone CLI usage, and update `services/media.py` to delegate to `FFMPEG_SERVICE_URL` with a local `subprocess.run` fallback.

### Manual Adjustments & Verification
- Verified both containers booted together via `docker compose up --build` and served `/image/resize` and `/image/chroma` through `ffmpeg-1`.
- Confirmed `api` does not have FFmpeg installed locally (`docker compose exec api which ffmpeg` returns non-zero), proving all FFmpeg execution happens in the `ffmpeg` container.
- Wrote the Exercise 5 architecture justification paragraph in `README.md` manually without AI.

---

## Exercise 6 — `POST /battle` (JPEG vs. JPEG2000)

### Prompt
> Implement `POST /battle` comparing JPEG vs. JPEG2000 at a user-specified `target_size_bytes`: add `/encode` and `/metrics` (`-lavfi psnr`, `-lavfi ssim`) routes to `ffmpeg/worker.py`, binary search over FFmpeg `-q:v` in `services/battle.py`, and return achieved sizes, quality parameters, PSNR, SSIM, and the winner.

### Manual Adjustments & Bug Fixes
- **Caught unfair 4:4:4 vs. 4:2:0 encoding mismatch:** When testing `/battle` with a higher-resolution image at `target_size_bytes=50000`, JPEG got stuck at `quality_param=128` with `size_bytes=108411` while JPEG2000 hit `49993` bytes. Investigation showed JPEG2000 used `-pix_fmt yuv420p`, whereas JPEG omitted `-pix_fmt` and defaulted to `yuvj444p` (4:4:4), roughly doubling its minimum file size. Fixed by adding `-pix_fmt yuvj420p` to the JPEG command in both `ffmpeg/worker.py` and `services/media.py`.
- Added RGB conversion and even-dimension cropping (`w - (w % 2)`, `h - (h % 2)`) before running the battle so `yuv420p` outputs always match the reference resolution during PSNR/SSIM evaluation.
- Verified `/battle` in `/docs` and confirmed JPEG2000 outperformed JPEG at matched 4:2:0 bitrates consistent with Seminar 1 Task 9.

---

## Exercise 7 — Automated Tests & Coverage Inside Docker

### Prompt
> Add `pytest-cov` and generate FastAPI `TestClient` tests in `practice1/tests/test_api.py` covering `/health`, `/color/rgb-to-yuv`, `/image/resize`, `/image/chroma`, `/jpeg/encode`, and `/battle` using synthetic in-memory PNG images. Configure `pyproject.toml` so `docker compose run --rm api pytest` prints coverage with missing lines.

### Broken AI Test Caught & Fixed
- **What failed:** Inside Docker, `test_resize_image_builds_expected_ffmpeg_command` in `tests/test_first_seminar.py` failed. The AI-generated unit test mocked `services.media.subprocess.run` assuming local execution, but `docker-compose.yml` sets `FFMPEG_SERVICE_URL=http://ffmpeg:8001`, causing `resize_image()` to bypass `subprocess.run` and call `httpx.post` against the live `ffmpeg` container with a nonexistent `"input.png"` path.
- **How it was fixed:** Injected `monkeypatch` and called `monkeypatch.delenv("FFMPEG_SERVICE_URL", raising=False)` inside the test so it deterministically tests the local fallback branch.

### Verification
- Ran `docker compose build && docker compose run --rm api pytest` inside Docker: all tests passed with total coverage well above the **70%** requirement (reaching **91%** after Exercise 10 tests). Saved the coverage screenshot.

---

## Exercise 8 — README & Architecture Diagram

### Prompt
> Generate a Mermaid architecture diagram directly from `practice1/docker-compose.yml`, `app/main.py`, `services/`, and `ffmpeg/worker.py`, plus a complete `README.md` with setup instructions, test commands, and copy-pasteable `curl` examples for every endpoint.

### Manual Audit & Verification
- Audited every node, arrow, port, network, and volume in the Mermaid diagram against the actual code: verified `api` (port `8000:8000`), `ffmpeg` (internal port `8001` only, unpublished), `jpeg_net`, `shared_data` mounted at `/data`, and the internal `/resize`, `/chroma`, `/encode`, `/metrics` routes.
- Ran all 6 `curl` commands against the live `docker compose up -d --build` stack (writing test outputs to `/tmp/` to avoid committing binary artifacts) and verified every command returned HTTP `200`.
- Verified the Mermaid diagram rendered cleanly on GitHub.

---

## Exercise 9 — AI Infrastructure Review

### Prompt
> Perform a production/DevOps review of `practice1/Dockerfile`, `practice1/ffmpeg/Dockerfile`, `.dockerignore`, and `practice1/docker-compose.yml` covering image size, non-root users, layer caching, healthchecks, and over-engineering trade-offs, and document accepted vs. rejected items in `AI_REVIEW.md`.

### Key Decisions
- **Accepted:** Non-root `appuser` with matching `UID/GID 10001:10001` across both containers (essential so `0700` temp folders in `/data` remain readable by `ffmpeg`), multi-stage `/opt/venv` build for `api`, `PYTHONDONTWRITEBYTECODE=1` / `PYTHONUNBUFFERED=1`, tightened `.dockerignore` + `ffmpeg/.dockerignore`, Python `urllib.request` healthchecks + `depends_on: condition: service_healthy`, `init: true`, and `restart: unless-stopped`.
- **Rejected:** Switching `api` to `python:3.12-alpine` (`musl` breaks prebuilt scientific Python wheels), switching `api` to distroless (breaks `docker compose run --rm api pytest`), installing `curl` for healthchecks (unnecessary CVE surface when Python 3 is installed), and adding Gunicorn + Nginx + Redis (over-engineered for a single-host lab stack).

### Verification
- Recorded `docker images` before vs. after sizes in `AI_REVIEW.md` (`practice1-api`: `407 MB` -> `412 MB`, `practice1-ffmpeg`: `244 MB` -> `244 MB`).
- Rebuilt with `docker compose down -v && docker compose build --no-cache` so `/data` initialized with `10001:10001` ownership.
- Verified `docker compose ps` showed `(healthy)` for both containers, `docker compose exec api id` and `docker compose exec ffmpeg id` both returned `uid=10001(appuser) gid=10001(appgroup)`, standalone `docker run --rm p1-ffmpeg -version` still worked, and `docker compose run --rm api pytest`: **25 passed** (89% total coverage).

---

## Exercise 10 — AI as Attacker (Security Hardening)

### Prompt
> Act as a security attacker against my running Docker Compose API (`http://localhost:8000`). Write `practice1/scripts/attack_suite.py` to test oversized uploads (25 MB), corrupt files renamed `.png`, path traversal filenames (`../../etc/passwd`), command injection in query parameters, invalid bounds (`quality=0`, `factor=100000`), a `10000x10000` PNG decompression bomb, and a 100-request concurrency flood. Then propose clean hardening patches for every attack that succeeds.

### Before vs. After Attack Results
- **Before patching (`df9bb45`):**
  - 25 MB upload -> HTTP `500` (buffered entire payload and leaked internal URL `http://ffmpeg:8001/resize`).
  - Corrupt `.png` bytes -> HTTP `500` on `/image/resize` and `/image/chroma` (leaked internal URLs); `/jpeg/encode` returned `400`.
  - `10000x10000` decompression bomb (`284.4 KB` compressed) -> Critical DoS (timed out and stalled Uvicorn's event loop).
  - 100 concurrent requests -> `100/100 ReadTimeout` over `32.93s`.
  - Path traversal (`200`), command injection (`422`), and `quality=0`/`factor=100000` (`422`) were already blocked.
- **Patches committed:**
  - `f37cd5d` — Chunked upload streaming with 10 MB cap (`413`), `PIL.Image.verify()` validation (`400`), and `MAX_IMAGE_PIXELS` (16 MP) / `MAX_IMAGE_DIM` (4096) anti-decompression-bomb limits (`400`).
  - `b779706` — Strict parameter/output-dimension bounds, random `uuid.uuid4().hex` temp filenames, `1 <= quality <= 100` guard in `DCT.__init__`, and sanitized generic `500` error messages.
  - `869c147` — `asyncio.Semaphore(8)` concurrency limiter + `asyncio.to_thread` offload (`_run_limited`), 30s `subprocess.run` timeouts in `worker.py`, and 4 security regression tests in `tests/test_api.py`.
  - `4626d9b` — Finalized endpoint validation wiring, `HTTPException` propagation, and `worker.py` metric timeouts.

### Manual Bugs Caught & Fixed During Patching
1. **`services/dct.py` `NameError`:** The `if not (1 <= quality <= 100):` guard was initially pasted at module top level instead of indented inside `DCT.__init__`, breaking pytest collection (`0 items / 2 errors`). Moved it inside `__init__`.
2. **Unwired validation & duplicate route in `app/main.py`:** `test_oversized_upload_rejected` and `test_corrupt_image_rejected_on_resize_and_chroma` failed with `PIL.UnidentifiedImageError` (and coverage showed lines `49–81` uncovered) because `_read_and_validate_image()` wasn't wired into all four upload endpoints and `/image/resize` had a duplicate `@app.post` decorator. Cleaned up the decorator and routed all four endpoints through `_read_and_validate_image()`.
3. **`except Exception:` swallowing HTTP `429` into `500`:** Re-running the 100-request concurrency flood returned `{'200': 93, '500': 7}` because `except Exception:` caught `HTTPException(429)` raised by `_run_limited()`. Added `except HTTPException: raise` before `except Exception:` in `/image/resize`, `/image/chroma`, and `/battle`.
4. **`worker.py` `_handle_metrics` bug caught by `test_battle_jpeg_vs_jpeg2000`:** Adding `timeout=30` to `_handle_metrics` broke `/metrics` (confirmed via coverage stopping at `compute_quality_metrics`). Fixed `_handle_metrics` and rebuilt both `api` and `ffmpeg`.

### Final Verification
- `docker compose run --rm api pytest`: **25 passed** (91% total coverage).
- `python3 scripts/attack_suite.py`: **0 HTTP `500` errors**, **0 timeouts** — 25 MB upload -> `413`, corrupt bytes -> `400`, decompression bomb -> `400`, 100 concurrent requests -> `{'200': 87, '429': 13}` in `6.31s`.
- Full attack table with commit links documented in `AI_ATTACKS.md`.

---

# Seminar 2 — AI Agent Log

**Agent:** Claude Code (model Claude Opus 5.5) in VS Code, on this repo. One prompt started all the work. The assignment PDFs of S1, P1 and S2 were attached.

> this is my github repo containing seminar 1 and practice 1, you can read the readme of both to know what they are about as well as the documents i attached. Seminar 2 is to be completed with an ai agent, understand the context of this project, what has been done and what has not, and complete the seminar 2 accordingly

Each exercise below says what the agent did, what went wrong and how it was verified. The results are in [`seminar2/README.md`](./seminar2/README.md).

## Before starting

- Read the READMEs, the P1 code and the PDFs, and ran the P1 tests first: 25 passed.
- Added `.gitignore`, because the 673 MB source video was about to be picked up by `git add`.
- Decided to extend the P1 API (`practice1/`) and to keep the report and the evidence in `seminar2/`.
- Put all video commands in one file, `ffmpeg/video_commands.py`, used by the worker and by the local fallback. In P1 each command is written twice.

## Exercise 1 — AI context

- Wrote `AI_CONTEXT.md`, then started two new agents on two separate copies of the P1 code. Both got this prompt. The only difference: one copy had `AI_CONTEXT.md` and its prompt also said "Read AI_CONTEXT.md first."

> Task: add an endpoint `POST /video/histogram` to the API in practice1/. It receives a video upload (multipart field `file`) and returns an MP4 video that shows the YUV histogram of the input, using FFmpeg. A file that is not a video must give HTTP 400. Add tests.
>
> Environment: ffmpeg and python (with all dependencies) are installed locally. Docker cannot be used for this task, do not call it. Do not commit. Run the tests before finishing. Reply with a short list of files changed and the test result.

- **Verified:** read both diffs, ran both test suites locally and in Docker, and ran the same checker on both APIs. Neither version was merged.

## Exercises 2, 4 and 6 — Resolution, info, tracks

- `/video/resize`, `/video/info` and `/video/tracks`. Worked at the first try.
- Taken from the agents of exercise 1: the cover picture of a song does not count as a video.
- **Verified:** `/video/info` on the resized file gives 640x360. `/video/tracks` on the MP4 of exercise 5 gives 4.

## Exercise 3 — Chroma subsampling

- **Wrong at first:** 4:4:4 was the *smallest* file (252,688 bytes, against 283,302 for 4:2:2 and 259,215 for 4:2:0).
- **Cause:** x264 wrote `chroma_qp_offset=6` in the 4:4:4 file and `0` in the others, so it compressed the color of 4:4:4 more.
- **Fix:** `-x264-params psy=0`, which gives the three formats the same quantization. A test now checks the order of the sizes.

## Exercise 5 — BBB container

- **Wrong at first:** a test with 8 kHz audio failed with `muxing mp3 at 8000hz is not standard`. The MP3 took the sample rate of the source.
- **Fix:** `-ar 48000` for the three audio tracks.
- **Verified:** `ffprobe` shows 4 tracks and a duration of 20.02 s.

## Exercise 7 — Macroblocks and motion vectors

- **First command:**

```bash
ffmpeg -flags2 +export_mvs -export_side_data +venc_params -ss 60 -t 3 -i bbb.mp4 \
  -vf "codecview=mv=pf+bf+bb:block=1,scale=1280:-2" -an first.mp4
```

- **What was wrong:**
  1. FFmpeg crashed: `double free or corruption (!prev)`. Tests with each option alone showed that `block=1` is the cause: it crashed at all five sizes tried, and the vectors alone worked. Adding a border with `pad` before `codecview` and removing it with `crop` stops the crash, so the filter writes outside the picture.
  2. It drew on the 4K video and scaled afterwards, so blocks and arrows became too small to see. Now the clip is first encoded at the final size and then drawn.
- **Also checked:** with `-flags2 +export_mvs` after `-i`, FFmpeg gives no error but draws nothing. The frames are identical to the original (compared with `framemd5`).
- **Wrong AI test:** the first test expected dark grid lines. It failed because `codecview` adds a fixed number to the pixels, so lines can also be lighter. The test now checks the difference.

## Exercise 8 — YUV histogram

- The video is converted to YUV before the filter. With an RGB input, `histogram` would draw R, G and B.
- **Verified:** looked at a frame of the result.

## Exercise 9 — GOP explorer

- `/video/gop` returns the sequence and the sizes. Scene-cut detection and adaptive B-frames of x264 are off, so only `-g` and `-bf` change.
- **Verified:** a test checks that `g=12, bf=2` starts with `IBBPBBP` and has I-frames at 0, 12 and 24.
- The paragraph is not written by the agent.

## Exercise 10 — Prompt battle

- The agent wrote a neutral checker (`seminar2/prompt_battle/check_histogram.py`) and filled in the Claude column. The verdict is for the students.
- **Second AI:** GitHub Copilot CLI with Copilot Fusion (Standard), which selected GPT-6 Luna. It got the same prompt as in exercise 1, without `AI_CONTEXT.md`, on a clean copy of the P1 code.
- **Verified:** Claude Code measured the result. Locally: 27 tests passed and 7 of 7 common checks. In Docker: 2 of 27 tests failed and only 1 of 7 checks passed, with `FileNotFoundError: 'ffmpeg'`, because the code never calls the worker.
- **Fix prompt for the second AI:**

> The endpoint returns HTTP 500 in Docker, because the api container has no FFmpeg. Make it use the ffmpeg worker when FFMPEG_SERVICE_URL is set, like the other endpoints, and keep the local fallback. The tests must pass in both cases.

- **Verified after the fix:** 7 of 7 checks locally and in Docker. 30 tests passed locally. In Docker 29 passed and 1 failed, because that test creates its sample video with FFmpeg.
- **Docker problem, not caused by the AI:** the first build failed with `parent snapshot does not exist` (damaged build cache). A separate `docker buildx` builder solved it.

## Final verification

- `docker compose run --rm api pytest`: **72 passed, 1 skipped**, 91% coverage. The skipped test reads pixels and needs FFmpeg, which the api container does not have.
- Local `python -m pytest`: **73 passed**, 89% coverage.
- `python seminar2/collect_results.py` calls every endpoint on the running containers with Big Buck Bunny and writes `seminar2/results/`.

---

# Practice 2 — AI Agent Log

**Agent:** Claude Code (Claude Opus 5.5) in VS Code, in the same session as the end of Seminar 2. The four assignment PDFs were attached. The prompt:

> Having done all this lets move on to P2, complete the lab 2

The results are in [`practice2/README.md`](./practice2/README.md), and the mistakes of the agent in [`AI_EVALUATION.md`](./AI_EVALUATION.md).

## Exercise 1 — Level up the agent

- **Added:** a section "Video traps" and "Work rules" in `AI_CONTEXT.md`, three commands in `.claude/commands/` (`/new-video-feature`, `/verify`, `/review-changes`), `AGENTS.md` and `.github/copilot-instructions.md` so other AIs read the same rules, and a workflow that runs the tests in Docker on every pull request.
- The rules come from real errors of S2 and P2, not from general advice.
- **Order:** the agent wrote the converter and the jobs first, and this setup after. So the first task with the new setup is the refactor of exercise 8.
- **Log of the first task:**
  1. Measured the code before: 1692 source lines, worst function `do_POST` with complexity 17.
  2. Found the cause: `services/media.py` and `ffmpeg/worker.py` had the same image commands.
  3. Moved the commands to `ffmpeg/image_commands.py`, and both HTTP clients to `services/ffmpeg_client.py`.
  4. Changed one S1 test, because it replaced a function that is now in another file. It still checks the same FFmpeg command.
  5. Followed `/verify`: 106 passed and 2 skipped locally, 111 passed and 1 skipped in Docker (4 tests about the worker were added in between).

## Exercise 2 — Codec converter

- `POST /video/convert` answers with the video. `POST /jobs/convert` does the same with progress, for the web page.
- Before choosing the presets, the agent measured 5 seconds at 1080p on 2 cores: VP8 24 s, VP9 58 s, H.265 31 s.
- **Verified:** tests check codec, container, pixel format, duration and number of tracks of the four codecs.

## Exercise 3 — Codec Wars

- **Problem 1:** neither our FFmpeg nor the one of Alpine has `libvmaf`. The container now copies a second FFmpeg of the same version (6.1.1) that has it, only to measure.
- **Problem 2:** VMAF compared the wrong frames. Details in [`AI_EVALUATION.md`](./AI_EVALUATION.md#where-it-shined).
- **Problem 3, wrong at first:** the first run was not a fair fight. We asked for 1500 kb/s and got 2050 (VP8), 1937 (VP9), 1860 (H.265) and 1643 (AV1), with the sound included ([data](./practice2/results/ex3_first_try.json)).
- **Fix:** no sound, and up to three encodes per codec until the real bitrate is less than 3% away. VP8 stopped at 5% after three. Without its extra bits, the VMAF of VP8 went from 77.8 to 70.8. A test checks the correction.
- The analysis is not written by the agent.

## Exercises 4 and 5 — Ladder and streaming

- The ladder reuses `convert`. A new operation packages the result as HLS without encoding the video again.
- **Wrong AI test:** it expected a bigger bitrate in every bigger rung, which is false for a very simple video.
- **Verified:** a test downloads every playlist and segment, and checks that all the rungs have the same segment durations.
- **The recording of the switching (`practice2/record_demo.py`) was wrong twice:**
  1. The player stayed at 1080p on a "1.2 Mb/s" network for 28 s, without stopping. The agent guessed it was the browser cache. A test showed that no segment came from the cache.
  2. The real cause: the script opened a new DevTools session for every network phase, and the new limit was not applied. With one session the player falls to 360p.
  3. Then it went down but not up again in 15 s. Logging the estimate of the player showed it climbs one rung at a time on purpose, so the last phase is now 30 s.

## Exercise 6 — GUI

- One page without a framework, in `practice1/app/static/`. The only library is `hls.js`.
- **Found while testing with the real video:** every job kept a lossless copy of hundreds of MB, and a restart left the folder of the running job. Both are deleted now, with tests.

## Exercise 7 — AI pipeline: issue #1, thumbnail

- **Issue:** #1 *Thumbnails*, written by us. **Prompt:** `i created the tumbnail issue what do we do now`. The agent read the issue with `gh issue view 1` and followed `/new-video-feature` on the branch `feature/thumbnail-issue-1`.
- **Tried by hand first** in the ffmpeg container: a 640x360 clip at height 240 gave a 426x240 JPEG of 12,320 bytes.
- **Trap found by hand:** with `-ss` after the end, FFmpeg exits with 0 and writes no file. The operation now checks that the JPEG exists, or the error would be a 500 instead of a 400. A time between the last frame and the end (0.99 s in a 1 s video at 25 fps) reaches this check, and a test covers it.
- **Added:** `thumbnail` in `ffmpeg/video_commands.py` (`WRITERS`), `POST /video/thumbnail` in `app/video.py`, 10 tests in `tests/test_video.py`. The tests open the JPEG with Pillow, check its size (never bigger than the source) and that two times give two different pictures.
- **Verified:** local 125 passed and 2 skipped (no `libvmaf`), Docker 126 passed and 1 skipped (no local FFmpeg), 95% coverage. Real call on Big Buck Bunny, `at=300&height=720`: 200, `image/jpeg`, 1280x720, 102,605 bytes, 0.77 s. `at=1000`: 400. A text file: 400. `height=100`: 422.
- **AI review (CodeRabbit, 4 minor comments).** Copilot could not review (quota of the Student plan). Each comment was tested in the FFmpeg 6.1.1 container before acting:
  - *Odd width 161 → 162:* false, the JPEG is 160x144. The reviewer had not run it. Rejected.
  - *Non-square pixels:* true (720x576 with SAR 16:15 stays 720x576), but all the older endpoints do the same. Left for a separate issue.
  - *Cover art (`0:v:0`):* not reproduced, because FFmpeg's own muxers do not put a cover first. Fixed anyway with `0:V:0`, so the operation picks the same stream as the upload check.
  - *Old output file:* true for direct worker calls. Fixed: the JPEG is deleted before FFmpeg runs.
  - A new test checks both fixes without FFmpeg. It fails on the old code. Local 126 passed and 2 skipped, Docker 127 passed and 1 skipped, 95% coverage. Big Buck Bunny `at=300`: the same 102,605-byte JPEG as before.

## Exercise 8 — Refactor

- See the log of the first task in exercise 1. `cloc` was not installed, so the lines were counted with `radon raw`.

## Final verification

- `docker compose run --rm api pytest`: **116 passed, 1 skipped**, 95% coverage. Skipped: the pixel test, because the api container has no FFmpeg.
- Local `python -m pytest`: **115 passed, 2 skipped**, 92% coverage. Skipped: the two VMAF tests, because the local FFmpeg has no `libvmaf`.
- `python practice2/collect_results.py` ran Codec Wars and the ladder on the real film. `record_demo.py` recorded the page in Chromium, and `make_video.py` built a video of exactly 3:00.
- **Docker problem, not caused by the AI:** the image store was damaged again after the Codespace restarted (`content digest ... not found`). A temporary `docker buildx` builder built the images, as in Seminar 2.
