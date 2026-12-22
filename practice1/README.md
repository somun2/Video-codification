# Practice 1 — Ship it! JPEG as a Service

Containerized two-service **FastAPI + FFmpeg** web API built on top of Seminar 1's image compression pipeline. It exposes RGB-to-YUV color conversion, FFmpeg image resizing and chroma subsampling, a custom 8×8 DCT mini-JPEG encoder, and a JPEG vs. JPEG2000 rate-distortion battle.

> Looking for Seminar 1? See the [main repository README](../README.md).  
> Practice 1 companion reports: [AI Prompt Log (`PROMPTS.md`)](../PROMPTS.md) · [Infrastructure Review (`AI_REVIEW.md`)](../AI_REVIEW.md) · [Security Hardening (`AI_ATTACKS.md`)](../AI_ATTACKS.md)

> Seminar 2 adds video endpoints to this same API: see the [Seminar 2 report](../seminar2/README.md). Practice 2 adds codecs, streaming, background jobs and a web page: see the [Practice 2 report](../practice2/README.md).

## Architecture

```mermaid
flowchart LR
    Client["Client / Swagger UI<br/>(curl or Browser /docs)"]

    subgraph DockerHost["Docker Compose (network: jpeg_net)"]
        direction LR

        subgraph APIContainer["api container (python:3.12-slim, UID 10001)"]
            FastAPI["FastAPI + Uvicorn<br/>0.0.0.0:8000"]
            VideoServices["Video Service (Seminar 2)<br/>video.py"]
            PureServices["Pure-Python Services<br/>color.py | jpeg.py | dct.py | dwt.py | encoding.py"]
            MediaServices["Media & Battle Services<br/>media.py | battle.py"]
            FastAPI --> PureServices
            FastAPI --> MediaServices
            FastAPI --> VideoServices
        end

        subgraph FFmpegContainer["ffmpeg container (alpine:3.20, UID 10001)"]
            Worker["Threaded HTTP Worker (worker.py)<br/>internal port 8001"]
            VideoCommands["video_commands.py (Seminar 2)"]
            FFmpegBin["FFmpeg CLI 6.1.1<br/>scale, chroma, jpeg/jp2, psnr/ssim"]
            Worker --> FFmpegBin
            Worker --> VideoCommands --> FFmpegBin
        end

        Videos[("seminar2/sourcemovie<br/>mounted at /videos, read-only")]
        SharedVol[("Docker Volume: shared_data<br/>mounted at /data")]
    end

    Client -- "HTTP :8000<br/>/health, /color/*, /image/*, /jpeg/*, /battle, /video/*, /jobs/*, web page" --> FastAPI
    MediaServices -- "Internal HTTP<br/>http://ffmpeg:8001<br/>/image/*, /video/*" --> Worker
    VideoServices -- "Internal HTTP<br/>/video/(operation)" --> Worker
    VideoServices -- "Upload & result" --> SharedVol
    Videos -- "Big Buck Bunny" --> FFmpegBin
    MediaServices -- "Write input & read output<br/>/data/tmp*" --> SharedVol
    FFmpegBin -- "Read input & write output<br/>/data/tmp*" --> SharedVol
```

### Container Communication Design (Exercise 5)

> Both shared volume and internal HTTP worker were implemented, a shared volume only shares files and does not tell ffmpeg what command to use, this is solved with worker.py.

## Repository Structure (Exercise 3)

```text
practice1/
├── app/
│   ├── __init__.py
│   ├── main.py                # FastAPI image routes, upload validation
│   ├── jobs.py                # Concurrency limiter, shared by image and video routes
│   ├── video.py               # Seminar 2 video routes, and /video/convert (P2)
│   ├── transcoding.py         # Practice 2 job routes
│   ├── static/                # Practice 2 web page (hls.js: Apache-2.0)
│   └── schemas.py             # Pydantic request & response models
├── services/
│   ├── __init__.py
│   ├── battle.py              # JPEG vs. JPEG2000 binary search (PSNR & SSIM)
│   ├── color.py               # RGB <-> YUV conversion (from Seminar 1)
│   ├── dct.py                 # 8x8 DCT + quantization (from Seminar 1)
│   ├── dwt.py                 # bior4.4 discrete wavelet transform (from Seminar 1)
│   ├── encoding.py            # Zigzag scan & run-length encoding (from Seminar 1)
│   ├── jpeg.py                # Mini-JPEG encode/decode pipeline (from Seminar 1)
│   ├── ffmpeg_client.py       # Calls the FFmpeg worker (with local fallback)
│   ├── jobs.py                # Practice 2: job queue with progress
│   ├── media.py               # Image operations
│   ├── transcoding.py         # Practice 2: convert, Codec Wars and HLS ladder
│   └── video.py               # Seminar 2: ffprobe summaries
├── ffmpeg/
│   ├── .dockerignore
│   ├── Dockerfile             # Alpine 3.20 + FFmpeg 6.1.1 + Python worker (UID 10001)
│   ├── common.py              # Shared by the image and video commands
│   ├── image_commands.py      # All image FFmpeg commands
│   ├── video_commands.py      # All video FFmpeg commands
│   ├── operations.py          # Runs a command by its name
│   └── worker.py              # Internal ThreadingHTTPServer listening on port 8001
├── tests/
│   ├── __init__.py
│   ├── test_api.py            # FastAPI TestClient endpoint & security regression tests
│   ├── test_first_seminar.py  # Migrated Seminar 1 unit tests
│   ├── test_transcoding.py    # Practice 2 tests
│   ├── test_video.py          # Seminar 2 endpoint tests
│   └── video_samples.py       # Builds the test video without FFmpeg
├── scripts/
│   └── attack_suite.py        # Exercise 10 live security test suite
├── screenshots/               # Verification screenshots for Exercises 1–10
├── .dockerignore
├── Dockerfile                 # Multi-stage Python 3.12-slim API image (UID 10001)
├── docker-compose.yml         # Orchestrates api, ffmpeg, jpeg_net, and shared_data
├── pyproject.toml             # pytest and pytest-cov configuration
├── requirements.txt           # Python dependencies
└── README.md
```

## Quick Start

### Prerequisites

* Docker and Docker Compose (`docker compose version`)

### Run from Scratch

```bash
git clone [https://github.com/somun2/Video-codification.git](https://github.com/somun2/Video-codification.git)
cd Video-codification/practice1
docker compose up --build
```

The `api` container waits until `ffmpeg` passes its healthcheck (`service_healthy`). Once running:

* **API Base URL:** `http://localhost:8000`
* **Swagger UI (`/docs`):** `http://localhost:8000/docs`

To stop and clean up containers:

```bash
docker compose down
```

### Standalone FFmpeg Container (Exercise 2)

`ffmpeg/Dockerfile` keeps `ENTRYPOINT ["ffmpeg"]` intact so the image can also be invoked directly as a CLI container:

```bash
docker build -t p1-ffmpeg ./ffmpeg
docker run --rm p1-ffmpeg -version | head -n 3
```

![Standalone FFmpeg container build and version output](./screenshots/ex2_ffmpeg_version.png)

## API Endpoints & `curl` Examples

All commands below assume the stack is running on `http://localhost:8000` and are executed from inside `practice1/` using the sample image at `../source_img/Telipogon_peruvianus.png`.

### 1. Health Check — `GET /health`

```bash
curl -s http://localhost:8000/health
```

```json
{"status":"ok"}
```

![Swagger UI /docs served from container](./screenshots/ex1_docs.png)

### 2. RGB to YUV Conversion — `POST /color/rgb-to-yuv`

```bash
curl -s -X POST http://localhost:8000/color/rgb-to-yuv \
  -H "Content-Type: application/json" \
  -d '{"r": 245, "g": 100, "b": 50}'
```

```json
{"y":134.26500000000001,"cb":84.59,"cr":195.205}
```

![POST /color/rgb-to-yuv in Swagger UI](./screenshots/ex4_rgb_to_yuv.png)

### 3. Downscale Image — `POST /image/resize`

Query parameters: `factor` (`1`–`16`), `algorithm` (`bicubic` | `neighbor` | `bilinear` | `lanczos`). Returns the resized PNG image.

```bash
curl -s -X POST "http://localhost:8000/image/resize?factor=2&algorithm=lanczos" \
  -F "file=@../source_img/Telipogon_peruvianus.png" \
  --output /tmp/resized.png
```

![POST /image/resize in Swagger UI](./screenshots/ex4_resize.png)

### 4. Chroma Subsampling — `POST /image/chroma`

Query parameter: `subsampling` (`4:4:4` | `4:2:2` | `4:2:0`). Returns the processed PNG image.

```bash
curl -s -X POST "http://localhost:8000/image/chroma?subsampling=4:2:0" \
  -F "file=@../source_img/Telipogon_peruvianus.png" \
  --output /tmp/chroma_420.png
```

![POST /image/chroma in Swagger UI](./screenshots/ex4_chroma.png)

### 5. Mini-JPEG Compression — `POST /jpeg/encode`

Query parameter: `quality` (`1`–`100`). Runs the custom Seminar 1 8×8 DCT + quantization + zigzag + RLE pipeline and returns size metrics and PSNR (dB).

```bash
curl -s -X POST "http://localhost:8000/jpeg/encode?quality=50" \
  -F "file=@../source_img/Telipogon_peruvianus.png"
```

```json
{"width":1080,"height":1080,"quality":50,"raw_bytes":1166400,"rle_pairs":109164,"estimated_bytes":218328,"psnr_db":43.05}
```

![POST /jpeg/encode in Swagger UI](./screenshots/ex4_jpeg_encode.png)

### 6. Codec Battle (JPEG vs. JPEG2000) — `POST /battle`

Query parameter: `target_size_bytes` (`>= 1024`). Binary-searches FFmpeg `-q:v` for both JPEG and JPEG2000 at 4:2:0 chroma subsampling and returns achieved size, quality parameter, PSNR, SSIM, and the winner.

```bash
curl -s -X POST "http://localhost:8000/battle?target_size_bytes=46000" \
  -F "file=@../source_img/Cattleya_Tosapol_Spot_x_Aclandiae.png"
```

```json
{"target_size_bytes":46000,"jpeg":{"codec":"jpeg","quality_param":20,"size_bytes":45135,"psnr_db":36.25,"ssim":0.9423},"jpeg2000":{"codec":"jpeg2000","quality_param":13,"size_bytes":46412,"psnr_db":39.3,"ssim":0.9685},"winner":"jpeg2000"}
```

![End-to-end curl verification of all 6 endpoints including /battle](./screenshots/ex6_ex8_curl_all.jpg)

## Tests & Coverage (Exercises 3 & 7)

### Migrated Seminar 1 Tests (Exercise 3)

All 10 original Seminar 1 unit tests pass after refactoring into `services/`:

![Seminar 1 unit tests passing](./screenshots/ex3_s1_tests.png)

### Running the Full Suite in Docker (Exercise 7)

```bash
cd practice1
docker compose build
docker compose run --rm api pytest
docker compose down
```

* **Exercise 7 milestone:** `21 passed`, **92% total coverage** (exceeding the `>= 70%` requirement).
* **Final hardened suite (post-Exercise 10):** `25 passed`, **89% total coverage** (includes 4 added security regression tests).

![Pytest coverage report inside Docker](./screenshots/ex7_coverage.png)

### Failing Test Caught & Fixed (Exercise 7)

When first running `docker compose run --rm api pytest`, `tests/test_first_seminar.py::test_resize_image_builds_expected_ffmpeg_command` failed inside Docker even though it passed locally:

![Failing test inside Docker before fix](./screenshots/ex7_test_failure.png)

* **Why it failed:** The test mocked `services.media.subprocess.run` to verify the local FFmpeg CLI command arguments. Inside Docker Compose, `FFMPEG_WORKER_URL=http://ffmpeg:8001` is set in the container environment, so `resize_image()` dispatched an HTTP call to the `ffmpeg` worker instead of invoking `subprocess.run`.
* **How we fixed it:** Updated the test to accept pytest's `monkeypatch` fixture and call `monkeypatch.delenv("FFMPEG_WORKER_URL", raising=False)` so the unit test isolates and verifies the local CLI fallback deterministically regardless of container environment variables.

## Infrastructure Review & Security Hardening (Exercises 9 & 10)

### Docker Optimization & Container Health (Exercises 5 & 9)

Both containers run as non-root `appuser` (`uid=10001`, `gid=10001`), expose healthchecks, and communicate over an internal Compose network (`jpeg_net`) plus shared volume (`shared_data`). Full accepted/rejected review decisions are documented in [`AI_REVIEW.md`](../AI_REVIEW.md).

| Image | Before (`518b33e`) | After (`latest`) |
| --- | --- | --- |
| `practice1-api` | `401 MB` | `407 MB` |
| `practice1-ffmpeg` | `190 MB` | `244 MB` |

![Docker image sizes before Exercise 9](./screenshots/ex9_before_sizes.jpg)

![Docker Compose healthy services, non-root UID 10001, and post-Ex 9 sizes](./screenshots/ex9_after_health_id.png)

### Security Attack Testing & Fixes (Exercise 10)

All attacks from `scripts/attack_suite.py` (25 MB oversized upload, corrupt PNG bytes, `../../etc/passwd` path traversal, query command injection, out-of-range parameters, decompression bomb, and 100-request concurrency flood) were tested live against the running stack and patched. See [`AI_ATTACKS.md`](../AI_ATTACKS.md) for every attack outcome and fix commit link.

```bash
docker compose up -d --build
python3 scripts/attack_suite.py
docker compose down
```

![Initial attack suite execution prior to hardening](./screenshots/ex10_attacks_before.png)