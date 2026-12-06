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