# Practice 2 — Codec Wars & the Monster API

The last chapter of the same API. The code is in [`practice1/`](../practice1/README.md), this folder has the report and the evidence.

| Exercise | Endpoint or file |
| --- | --- |
| 1. Level up the agent | [`AI_CONTEXT.md`](../AI_CONTEXT.md), [`.claude/commands/`](../.claude/commands), [log](../PROMPTS.md#exercise-1--level-up-the-agent) |
| 2. Codec converter | `POST /video/convert`, `POST /jobs/convert` |
| 3. Codec Wars | `POST /jobs/codec-wars` |
| 4. Encoding ladder | `POST /jobs/ladder` |
| 5. Stream it | the same job, played by the web page |
| 6. GUI | <http://localhost:8000> |
| 7. AI pipeline | [below](#7-ai-pipeline) |
| 8. Refactor | [below](#8-refactor-with-ai) |
| 9. Evaluate the agent | [`AI_EVALUATION.md`](../AI_EVALUATION.md) |
| 10. Final video | [below](#10-the-final-video) |

## How to run it

1. Save Big Buck Bunny as explained in [Seminar 2](../seminar2/README.md#how-to-run-it).
2. Start the containers and open <http://localhost:8000>:

```bash
cd practice1
docker compose up -d --build
```

Tests: `docker compose run --rm api pytest`. 116 passed, 1 skipped, 95% coverage. The skipped test reads pixels and needs FFmpeg, which the `api` container does not have.

To create the results of this page again:

```bash
python practice2/collect_results.py   # Codec Wars and ladder, about 20 minutes on 2 cores
python practice2/record_demo.py       # the GIF and the screenshots (needs playwright)
python practice2/make_video.py        # first cut of the final video
```

### Jobs

A transcode can take minutes, so the `POST` only starts a job and gives its `id`:

```bash
curl -X POST "http://localhost:8000/jobs/convert?codec=av1&start=420&duration=5"
curl http://localhost:8000/jobs/<id>                      # status, progress, result
curl -O http://localhost:8000/jobs/<id>/files/av1.mp4     # the file
```

Jobs run one by one, because FFmpeg already uses all the cores. FFmpeg writes its progress to a file in the shared volume, and the API reads it.

## 2) Codec converter

```bash
curl -X POST "http://localhost:8000/video/convert?codec=vp9&bitrate_kbps=2000&start=420" -o bunny.webm
```

| Codec | Encoder | File |
| --- | --- | --- |
| VP8 | `libvpx` | WebM with Opus |
| VP9 | `libvpx-vp9` | WebM with Opus |
| H.265 | `libx265` | MP4 with AAC |
| AV1 | `libsvtav1` | MP4 with AAC |

`/video/info` recognizes the four files ([data](./results/ex2_converted_info.json)). What the agent did and what was wrong: [`PROMPTS.md`](../PROMPTS.md#exercise-2--codec-converter).

## 3) Codec Wars

```bash
curl -X POST "http://localhost:8000/jobs/codec-wars?start=420&duration=20&height=720&bitrate_kbps=1500"
```

20 seconds of Big Buck Bunny (from 7:00), 720p, 60 fps, without sound, on 2 CPU cores ([data](./results/ex3_codec_wars.json)):

| Codec | Encoding time | File size | Real bitrate | VMAF | Worst frame |
| --- | --- | --- | --- | --- | --- |
| VP8 | 31 s | 3.94 MB | 1575 kb/s | 70.8 | 46.7 |
| VP9 | 115 s | 3.73 MB | 1490 kb/s | 80.6 | 38.6 |
| H.265 | 74 s | 3.73 MB | 1492 kb/s | 79.3 | 49.0 |
| AV1 | 102 s | 3.77 MB | 1508 kb/s | 86.5 | 47.0 |

![Time, size and quality of the four codecs](./results/ex3_codec_wars.png)

**Is it a fair fight?**

- **Same bitrate.** The encoders do not respect the bitrate of a short clip: the first time we asked for 1500 kb/s and VP8 used 2050 ([data](./results/ex3_first_try.json)). Now the job encodes again with a corrected target, three times at most. VP9, H.265 and AV1 are within 1% of 1500 kb/s, and VP8 is 5% above.
- **Same original.** The 4K film is cut and scaled once, without loss. The four encodes start from this file and VMAF compares with it. The time does not include the cut.
- **Not the same effort.** Every encoder has its own presets, and there is no exact match between them. We use middle ones: `-cpu-used 4` for VP8 and VP9, `fast` for H.265 and `8` for AV1. Other presets give other times.
- The VMAF model is made for 1080p on a TV. Here everything is 720p, so use the numbers to compare the codecs, not as an absolute quality.

**Our analysis (written without AI): when is AV1 worth it?**

Against H.265, AV1 is woth it because it is royalty free and it avoids complex patent pools, as for VP8 and VP9, it achieves higher visual quality at comparatively same or lower sizes.

## 4) Encoding ladder

```bash
curl -X POST "http://localhost:8000/jobs/ladder?start=420&duration=20&measure=true"
```

Four rungs in H.264, with the same 20 seconds as Codec Wars. The sound (AAC, 128 kb/s) is one separate track for all of them ([data](./results/ex4_ladder.json)):

| Rung | Size | Target (kb/s) | Real (kb/s) | VMAF | Worst frame |
| --- | --- | --- | --- | --- | --- |
| 1080p | 1920x1080 | 5000 | 5039 | 80.9 | 42.4 |
| 720p | 1280x720 | 2800 | 2791 | 72.9 | 34.4 |
| 480p | 854x480 | 1200 | 1188 | 54.8 | 14.7 |
| 360p | 640x360 | 600 | 595 | 37.0 | 0.0 |

VMAF compares every rung, scaled up to 1080p as a player does in full screen, with the 1080p original.

**Why these rungs?**

- **Resolutions:** the usual 16:9 steps. Each one has about half the pixels of the one above, so the next rung is always a real step down. There is no rung above the source: scaling up costs bits and adds no detail.
- **Bitrates:** between 2.4 and 3 bits per pixel and per second in every rung (5000 kb/s for 2.07 million pixels, 600 kb/s for 0.23 million). Each step needs roughly half the bitrate of the one above, so a connection that drops by half still finds a rung.
- **H.264:** every browser plays it. Codec Wars shows that AV1 needs fewer bits, but not every device decodes it.
- **2-second segments with a keyframe at the start of each one:** the player can only change quality on a keyframe, so all the rungs need them at the same moments. A short segment reacts quickly, a long one compresses better.
- **Peak bitrate limited to 1.25 times the target:** the player needs to know the real peak (the `BANDWIDTH` of the [playlist](./results/ex5_master.m3u8)) to choose a rung its connection can hold.

**What the measurement says:** this scene (fast motion at 60 fps) is hard, and the bottom of the ladder is weak. 1080p and 720p are 8 points apart, but 480p and 360p fall 18 points each, and the worst frame of 360p is 0. With this content we would give 480p more bits (about 1600 kb/s) or add a 540p rung. For calmer videos the same ladder is enough.

## 5) Stream it

The job packages the rungs as HLS, with fMP4 segments of 2 seconds. The video is not encoded again. The sound is one separate track, so a change of quality does not touch it. This is the [master playlist](./results/ex5_master.m3u8).

![The player changes the quality](./results/ex5_switching.gif)

The GIF is twice as fast as real time. The browser limits its own connection, as the *Network* tab of the developer tools does: 10 s at 30 Mb/s, then 30 s at 1.2 Mb/s, then 30 s at 30 Mb/s. The player chooses the rung alone (*Auto*). What it played, every half second ([data](./results/ex5_switches.json)):

| Network | What the player did |
| --- | --- |
| 30 Mb/s | Starts at 720p, goes to 1080p after 3 s |
| 1.2 Mb/s | Keeps 1080p for 10 s more, with the segments it already has. Then 360p. The video never stops |
| 30 Mb/s again | Stays at 360p for 24 s, then 480p. Its estimate of the connection only grows from 1 to 3.8 Mb/s in that time |

Going down is fast and going up is slow. We do not know if the slow return comes from hls.js (it averages the speed of the last segments, and a 360p segment is small) or from the network limit of the browser. In a shorter test it went back from 360p to 1080p in 15 s.

You can try it yourself: choose *Stream* on the page, then a slow network in the developer tools, or the buttons below the video to fix one rung.

## 6) GUI

![The web page with the stream](./results/ex6_stream.png)

Choose a video (or use Big Buck Bunny), choose what to do, see the progress and play the result. It is HTML, CSS and JavaScript without a framework, served by the API. The only library is [hls.js](https://github.com/video-dev/hls.js) (Apache-2.0).

Not every browser plays H.265. Then the page says it and offers the download.

## 7) AI pipeline

The pipeline: we write the issue, Claude Code implements it and opens the pull request, an AI reviews it, the [tests in Docker](../.github/workflows/tests.yml) run on GitHub, and we decide.

**What happened:**

1. A ruleset on `main` (*Settings → Rules → Rulesets*) asks Copilot to review every pull request.
2. We wrote issue #1: a `POST /video/thumbnail` endpoint that returns one frame of a video as a JPEG.
3. Claude Code implemented it on a branch, tested it in Docker and with a real call, and opened pull request #2 (commit `a0e94c2`).
4. Copilot was requested automatically, but refused for lack of quota. CodeRabbit (free for public repositories) reviewed the pull request instead.
5. We tested each comment of CodeRabbit in the FFmpeg container, answered it, and Claude Code pushed the accepted fixes (commit `ab15099`). The tests passed again, and we merged.

Link to the issue:  
https://github.com/somun2/Video-codification/issues/1  
  
Pull request link:  
https://github.com/somun2/Video-codification/pull/2  
  
Copilot could not review the pull request due to it not being included in the student's plan quota so I switched to CodeRabbit.  
  
CodeRabbit posted 4 comments, 2 were fixed, the cover art and the old output file, 1 was rejected, after testing the odd width image, and taken back by CodeRabbit, and 1 confirmed but was a separate issue.  
  
CodeRabbit's autofix failed, so we gave its fix prompt to Claude Code, which made the two fixes (commit ab15099) and added a test.  
  
I decided to merge since the fixes were pretty minor, it didn't seem to break the code, since the docker tests passed on the pull request and on main after the merge (127 passed), and addressed some small bugs so I did not see any reason why I should not merge.  
  
## 8) Refactor with AI

P1 had every image command twice, in `services/media.py` and in `ffmpeg/worker.py`. One copy could change and the other not. Now there is one copy, used by both containers, and one HTTP client for images and videos.

| `app/`, `services/`, `ffmpeg/` | Before | After |
| --- | --- | --- |
| Lines of code (`radon raw`, SLOC) | 1692 | 1482 (-12%) |
| Average complexity (`radon cc`) | 2.51 | 2.25 |
| Most complex function | `do_POST`, 17 (C) | `_read_and_validate_image`, 10 (B) |
| Maintainability of `worker.py` (`radon mi`) | 34.5 | 65.5 |
| Maintainability of `media.py` | 46.8 | 100 |
| Coverage in Docker | 93% | 95% |

`git diff --stat`: 18 files changed, 343 insertions, 516 deletions ([full output](./results/ex8_diff_stat.txt), [radon output](./results/ex8_radon.txt)). We count lines with `radon` because it was already installed; `cloc` would count the same kind of lines.

One S1 test had to change, because it replaced a function that moved to another file. It checks the same command as before. The fixes that came after the refactor (same bitrate, deleting files) are not in these numbers.

## 9) Evaluate your agent

See [`AI_EVALUATION.md`](../AI_EVALUATION.md).

## 10) The final video

`make_video.py` builds a first cut of 3 minutes from the real recordings and results. Videos do not go to GitHub.
  
https://drive.google.com/file/d/1l6i0wjfKho-ZjSFvO5m9nC3wYx3EfApF/view?usp=sharing  
  
**Our reflection (written without AI):** across the 4 practices, what would we use AI for in a real job, and what not?
  
Repetitive API and infrastructure was the first area where AI saved time. Setting up FastAPI routes, maintaining both Dockerfiles, and writing test clients involves a lot of repetitive structure. Writing this skeleton by hand is slow without teaching much. Letting AI draft it let me spend that time reviewing the API instead.  
  
AI also helped with scripts like the playwright browser recording, make_video.py, and collect_results.py that were usedl for recording evidence and demos, things I probably would have done manually.  
  
In my experience, at least with non premium models, while they are great for making the general structure, they often make small errors that are often very easy debug and quick to fix by hand, meamwhile fixing these errors with the same model, often makes the code more and more complicated when it does not need to be. With the paid claude subscription it was able to catch all errors, debug, and fix everything on its own, meanwhile copilot's student tear ChatGPT 6 Luna model made errors on the first iteration that required a second prompt to fix.  
  
In a real job, their approved models may not be as powerful as the premuim claude code models, so the debugging stage is where real coding knowledge and experiences comes in, and is also the part i would not use AI for. On the other hand, I cannot always trust the AI's interpretation of results, especially when these come in the format of an image like a graphic, so I would also much prefer to analyze and interpret results manually, to make sure that the code is being developed properly.  
  
Security matters just as much. In a job I would never paste source code, credentials, internal architecture details, or customer data into a public AI tool. Using AI in a professional environment requires using  approved tools and respecting data policies.  
  
To be honest about learning, it is easy to learn less when AI writes the code. Where the real learning usually happens is in debugging the failures, althouh the premimum models can now do so on their own.  
  
Across these four practices, AI proved genuinely valuable for accelerating, and building supporting scripts. Generally going forward i would use AI is an accelerator for writing code and gathering data and test in the real deployment environment, and verify every number by myself.  
