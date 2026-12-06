# Seminar 1 AI review

I used Claude for this.

## Prompts

1. "Do a code review of first_seminar.py. Tell me bugs and things that could be improved."
2. "Write unit tests with pytest for each class and method in first_seminar.py"

## Suggestions

| Suggestion | Accepted / rejected | Why |
|---|---|---|
| The ffmpeg calls in `resize()` don't check if ffmpeg failed | Rejected | If it fails I see the error in the console, it's enough for this |
| The mini-JPEG in task 8 only works if the image size is a multiple of 8, add padding | Rejected | I cropped the image to 896x896 before, so it's not needed |
| The rle() method should split runs of more than 15 zeros with (15, 0) like real JPEG | Rejected | JPEG does it because it stores the run in 4 bits, we don't code to bits so any run is fine |
| Use scipy's dct instead of writing it | Rejected | Writing it ourselves gives extra points |
| Code the DC as a difference with the previous block like JPEG | Rejected | Not asked, but I mention it in the README as one reason why ffmpeg is smaller |
| Add docstrings and type hints | Rejected | It's a short script, the comments are enough |
| Use a fixed path instead of repeating the image path | Rejected | I prefer seeing the path where it's used |

## Tests

9 tests in `tests/test_first_seminar.py`, all pass.

Whose fault is it if a test fails? None failed, but the round trip test needs a tolerance (`atol=0.5`) because rgb->yuv->rgb doesn't give exactly the same values (task 2). If the test expected the exact values it would fail, and it would be the test's fault, not the code's.

## Practice 1 — Exercise 9: Docker & Compose Infrastructure Review

### Image Sizes (Before vs. After)

| Image | Before (`518b33e`) | After (`latest`) | Notes |
| --- | --- | --- | --- |
| `practice1-api` | `407 MB` | `412 MB` | Multi-stage `/opt/venv` + non-root `appuser` (`UID 10001`) + tightened `.dockerignore`. Size increased by ~5 MB because the baseline already used `python:3.12-slim` with prebuilt wheels (`--no-cache-dir`) and no compiler toolchain to strip, while `/opt/venv` duplicates `pip` inside the venv; the main gains are non-root isolation, cache hygiene, and healthcheck-gated startup. |
| `practice1-ffmpeg` | `244 MB` | `244 MB` | `alpine:3.20` + non-root `appuser` (`UID 10001`) + `.dockerignore` with zero size overhead. |

### Review Decisions

| Suggestion | Accepted / Rejected | Why |
| --- | --- | --- |
| Run `api` and `ffmpeg` as non-root user (`UID 10001`) | Accepted | Prevents root-level container breakout while matching UID/GID across both containers so `/data` temporary directories remain readable/writable across services. |
| Add `healthcheck`s and `depends_on: condition: service_healthy` | Accepted | Guarantees `ffmpeg` HTTP worker is actually listening on port `8001` before `api` starts handling requests. |
| Use Python `urllib.request` for healthchecks instead of installing `curl` | Accepted (and rejected adding `curl`) | Python 3 is already present in both containers; avoids installing extra OS packages and enlarging the attack surface. |
| Multi-stage build for `api` + `PYTHONDONTWRITEBYTECODE=1` / `PYTHONUNBUFFERED=1` | Accepted | Isolates pip install into a builder `/opt/venv`, prevents `.pyc` clutter, and ensures unbuffered container logs. |
| Tighten `.dockerignore` and add `ffmpeg/.dockerignore` | Accepted | Keeps docs, Compose files, and caches out of the build context for faster rebuilds and cleaner cache hits. |
| Add `init: true` and `restart: unless-stopped` in `docker-compose.yml` | Accepted | Ensures FFmpeg child processes are properly reaped and services recover automatically on unexpected crashes. |
| Switch `api` base image to `python:3.12-alpine` | Rejected | Scientific Python packages (`numpy`, `Pillow`, `PyWavelets`) rely on `glibc` wheels; Alpine's `musl` forces compiling C extensions from source, hurting build reliability and speed. |
| Switch `api` to a distroless image | Rejected | Exercise 7 requires running `docker compose run --rm api pytest` inside the container, which distroless breaks. |
| Add Gunicorn + Nginx + Redis task queue | Rejected | Unnecessary operational complexity for a two-container academic lab service on a single host. |