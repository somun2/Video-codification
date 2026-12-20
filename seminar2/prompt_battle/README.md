# Exercise 10 — Prompt battle

Endpoint: `POST /video/histogram`. Both AIs start from the P1 code, without `AI_CONTEXT.md`, and get the same prompt:

> Task: add an endpoint `POST /video/histogram` to the API in practice1/. It receives a video upload (multipart field `file`) and returns an MP4 video that shows the YUV histogram of the input, using FFmpeg. A file that is not a video must give HTTP 400. Add tests.
>
> Environment: ffmpeg and python (with all dependencies) are installed locally. Docker cannot be used for this task, do not call it. Do not commit. Run the tests before finishing. Reply with a short list of files changed and the test result.

## How to run the second AI

```bash
git worktree add --detach ../battle c87b805   # the repo as it was at the end of P1
# open ../battle in the other AI and give it the prompt, then:
cd ../battle/practice1
python -m pytest                        # its own tests
python -m uvicorn app.main:app --port 8011 &
python ../../Video-codification/seminar2/prompt_battle/check_histogram.py http://localhost:8011
git add -N . && git diff --stat         # lines of code
```

`check_histogram.py` does the same 7 checks for every AI, because each AI only writes tests that its own code passes.

## Comparison

| | Claude Opus 5.5 (Claude Code) | TODO: second AI |
| --- | --- | --- |
| Does it work? (7 common checks) | 7 of 7 | TODO |
| Lines added (without tests) | 202 | TODO |
| Lines of tests | 158 | TODO |
| Its own tests, local | 29 new, all pass | TODO |
| Its own tests, Docker | 40 passed, 14 skipped (P1 tests included) | TODO |
| Time to generate | 121 s | TODO |
| Time spent fixing it | 0: passed all checks without changes | TODO |
| Problems found in review | Added an `.mp4` to the repo. Same code in `media.py` and `worker.py`. 10 MB limit for videos | TODO |

## Our verdict

> TODO: written by us, after running the second AI.
