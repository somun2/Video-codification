# Seminar 2 — MPEG-4 Lab

New video endpoints for the [Practice 1 API](../practice1/README.md). The code is in `practice1/`, this folder has the report and the evidence.

| Exercise | Endpoint or file |
| --- | --- |
| 1. AI context | [`AI_CONTEXT.md`](../AI_CONTEXT.md) |
| 2. Resolution | `POST /video/resize` |
| 3. Chroma subsampling | `POST /video/chroma`, `POST /video/chroma/compare` |
| 4. Video info | `POST /video/info` |
| 5. BBB container | `POST /video/container` |
| 6. Track counter | `POST /video/tracks` |
| 7. Macroblocks and motion vectors | `POST /video/motion-vectors` |
| 8. YUV histogram | `POST /video/histogram` |
| 9. GOP explorer | `POST /video/gop` |
| 10. Prompt battle | [`prompt_battle/`](./prompt_battle/README.md) |

Prompts and agent log: [`PROMPTS.md`](../PROMPTS.md#seminar-2--ai-agent-log).

## How to run it

1. Download Big Buck Bunny from <https://peach.blender.org/download/> (we use the 4K, 60 fps version) and save it as `seminar2/sourcemovie/bbb_sunflower_2160p_60fps_normal.mp4`. Git ignores this folder.
2. Start the containers:

```bash
cd practice1
docker compose up -d --build
```

3. Open <http://localhost:8000/docs>, or use `curl` as below.

All endpoints work in the same way:

- Send a video in the field `file` (maximum 100 MB). Without a file, they use Big Buck Bunny.
- `start` and `duration` (seconds, maximum 60) choose the part to process. 4K is slow to decode, so the default is 5 seconds (20 for the container).

Tests:

```bash
docker compose run --rm api pytest
```

72 passed, 1 skipped, 91% coverage.

To create all the results of this page again (about 2 minutes on 2 CPU cores): `python seminar2/collect_results.py`. They use 2 seconds of the film, from 7:00.

## 1) Give the AI some context

We gave the same task (a histogram endpoint) to two new agents, on two copies of the P1 code. Only one had `AI_CONTEXT.md`. The prompt is in [`PROMPTS.md`](../PROMPTS.md#exercise-1--ai-context).

| | Without context | With context |
| --- | --- | --- |
| Works (7 common checks) | 7 of 7 | 7 of 7 |
| Its own tests in Docker | 40 passed, 14 skipped | 34 passed, 9 skipped |
| Supports worker and local FFmpeg | yes | yes |
| Where the code is | added to `services/media.py` | new module `services/video.py` |
| Test video | **added an `.mp4` to the repo** (18 KB) | generated in the test |
| Upload limit | the 10 MB of images | 100 MB for video |
| Lines added (without tests) | 202 | 194 |
| Time | 121 s | 137 s |

What changes: not the result, because the agent without context found the worker by reading the code. The difference is in the rules that the code does not show. Without the file, the agent added a video to the repo and kept a 10 MB limit, which is small for video. This is only one run of each, so the times and line counts prove nothing.

## 2) Resolution

```bash
curl -X POST "http://localhost:8000/video/resize?height=360&start=420" -o resized.mp4
```

Without `width`, the aspect ratio stays the same. Result: 3840x2160 → 640x360 ([data](./results/ex2_resized_info.json)).

## 3) Chroma subsampling

```bash
curl -X POST "http://localhost:8000/video/chroma?subsampling=4:2:2" -o chroma.mp4
curl -X POST "http://localhost:8000/video/chroma/compare?start=420&duration=2"
```

Same clip at 720p, H.264, CRF 23 ([data](./results/ex3_chroma_sizes.json)):

| Subsampling | File size | Compared with 4:4:4 | Without compression |
| --- | --- | --- | --- |
| 4:4:4 | 500,703 bytes | 100% | 100% |
| 4:2:2 | 481,732 bytes | 96.2% | 66.7% |
| 4:2:0 | 440,617 bytes | 88.0% | 50% |

Without compression 4:2:0 is half the size, but in H.264 it only saves 12%. Chroma is smooth, so the codec already compresses it very well.

With the default settings of x264, 4:4:4 was the smallest file, because x264 compresses the color of 4:4:4 more. The endpoint turns this off (`psy=0`) to make the comparison fair.

## 4) Video info

```bash
curl -X POST http://localhost:8000/video/info
```

```json
{
  "container": "mov,mp4,m4a,3gp,3g2,mj2",
  "duration_seconds": 634.567,
  "size_bytes": 673223862,
  "bitrate_bps": 8487352,
  "video_codec": "h264",
  "profile": "High",
  "level": "5.1",
  "width": 3840,
  "height": 2160,
  "fps": 60.0,
  "pix_fmt": "yuv420p",
  "video_bitrate_bps": 8002648,
  "frame_count": 38072
}
```

## 5) The BBB container

```bash
curl -X POST "http://localhost:8000/video/container?start=420" -o bbb_20s.mp4
```

It cuts 20 seconds, exports the three audios and packages everything without encoding again (`-c copy`). From [`ffprobe`](./results/ex5_ffprobe.txt):

```text
Duration: 00:00:20.02
Stream #0:0: Video: h264 (High), yuv420p, 640x360, 60 fps
Stream #0:1: Audio: aac (LC), 48000 Hz, mono, 127 kb/s
Stream #0:2: Audio: mp3, 48000 Hz, stereo, 96 kb/s
Stream #0:3: Audio: ac3, 48000 Hz, stereo, 192 kb/s
```

The MP3 of the original has 160 kb/s, so 96 kb/s is the lower bitrate.

## 6) Track counter

```bash
curl -X POST http://localhost:8000/video/tracks -F "file=@bbb_20s.mp4"
```

With the MP4 of exercise 5 it returns `"track_count": 4`: h264, aac, mp3 and ac3 ([full response](./results/ex6_tracks.json)).

## 7) Macroblocks and motion vectors

```bash
curl -X POST "http://localhost:8000/video/motion-vectors?start=420" -o vectors.mp4
```

![Macroblock grid and motion vectors](./results/ex7_motion_vectors.jpg)

The squares are the 16x16 macroblocks and the arrows are the motion vectors. The head of the squirrel moves, so it has long arrows. The background is still and only has dots.

**The first command of the AI was wrong:**

```bash
ffmpeg -flags2 +export_mvs -export_side_data +venc_params -ss 60 -t 3 -i bbb.mp4 \
  -vf "codecview=mv=pf+bf+bb:block=1,scale=1280:-2" -an first.mp4
```

1. FFmpeg 6.1.1 crashed (`double free or corruption`). `codecview=block=1` writes outside the picture. We add a border before it and cut it off after.
2. It drew on the 4K video and then made it smaller, so the arrows were too small to see. Now we first encode at the final size and then draw.

The final video is made by the endpoint. It is not in the repo, because videos must not be uploaded to GitHub.

## 8) YUV histogram

```bash
curl -X POST "http://localhost:8000/video/histogram?start=420" -o histogram.mp4
```

![Video with its Y, U and V histograms](./results/ex8_histogram.jpg)

Right side, top to bottom: Y, U and V.

## 9) GOP explorer

```bash
curl -X POST "http://localhost:8000/video/gop?start=420&duration=2&g=12&bf=2"
```

It returns the sequence (`IBBPBBPBBPBPIBBP...`) and the size of each frame. Without `g` and `bf` it analyzes the video as it is.

The same clip (2 s, 120 frames, 720p, CRF 23) with different values ([data](./results/ex9_gop.json)):

| `-g` | `-bf` | Total bytes | I: count, average | P: count, average | B: count, average |
| --- | --- | --- | --- | --- | --- |
| 1 | 0 | 2,768,541 | 120, 23,071 | 0 | 0 |
| 12 | 0 | 891,414 | 10, 53,990 | 110, 3,196 | 0 |
| 12 | 2 | 848,363 | 10, 54,531 | 40, 5,938 | 70, 936 |
| 60 | 2 | 438,165 | 2, 46,303 | 40, 6,741 | 78, 973 |
| 120 | 0 | 416,324 | 1, 24,304 | 119, 3,294 | 0 |
| 120 | 2 | 373,398 | 1, 24,694 | 40, 6,804 | 79, 969 |
| 120 | 5 | 394,512 | 1, 24,732 | 20, 12,718 | 99, 1,166 |

![Type and size of every frame](./results/gop_chart.png)

**Our explanation (written without AI):**

Increasing the Group of Pictures -g reduces how often i frames are inserted meanwhile increasing maximum consecutive b frames -bf replaces larger p frames with predicted b frames that reference both past and future frames.
Together higher -g and -bf values dramatically reduce overall bitrate and file size at the same visual quality
The tradeoff is that longer groups of pictures make searching slower and reduce error resilience, while more b frames increase encoding/decoding time and memory because frames must be decoded out of display order.

## 10) Prompt battle

See [`prompt_battle/README.md`](./prompt_battle/README.md).
