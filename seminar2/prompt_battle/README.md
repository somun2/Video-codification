# Exercise 10 — Prompt battle

Endpoint: `POST /video/histogram`. Both AIs start from the P1 code, without `AI_CONTEXT.md`, and get the same prompt:

> Task: add an endpoint `POST /video/histogram` to the API in practice1/. It receives a video upload (multipart field `file`) and returns an MP4 video that shows the YUV histogram of the input, using FFmpeg. A file that is not a video must give HTTP 400. Add tests.
>
> Environment: ffmpeg and python (with all dependencies) are installed locally. Docker cannot be used for this task, do not call it. Do not commit. Run the tests before finishing. Reply with a short list of files changed and the test result.

## How to run the second AI

```bash
mkdir ../battle && git archive c87b805 | tar -x -C ../battle   # the repo at the end of P1
(cd ../battle && git init -q && git add -A && git commit -qm "P1 start")   # no history: our solution is not visible
# open ../battle in the other AI and give it the prompt, then:
cd ../battle/practice1
python -m pytest                        # its own tests
python -m uvicorn app.main:app --port 8011 &
python ../../Video-codification/seminar2/prompt_battle/check_histogram.py http://localhost:8011
git add -N . && git diff --stat         # lines of code
```

`check_histogram.py` does the same 7 checks for every AI, because each AI only writes tests that its own code passes.

## Comparison

| | Claude Opus 5.5 (Claude Code) | GPT-6 Luna (Copilot Fusion, Standard) |
| --- | --- | --- |
| Does it work locally? (7 common checks) | 7 of 7 | 7 of 7 |
| Does it work in Docker? (7 common checks) | not recorded separately | **1 of 7**: a valid video gives HTTP 500 |
| Lines added (without tests) | 202 | 91 of Python, plus 11 in the README |
| Lines of tests | 158 | 40 |
| Its own tests, local | 29 new, all pass | 2 new, all pass (27 with P1) |
| Its own tests, Docker | 40 passed, 14 skipped (P1 tests included) | 25 passed, **2 failed** (both of its new tests) |
| Time to generate | 121 s | 429 s |
| Time spent fixing it | 0: passed all checks without changes | 1 extra prompt, less than 7 minutes (19:18 to 19:25). See below |
| Problems found in review | Added an `.mp4` to the repo. Same code in `media.py` and `worker.py`. 10 MB limit for videos | Only calls FFmpeg locally: no route in `worker.py`, and the `api` container has no FFmpeg. Its test also needs a local FFmpeg. 10 MB limit for videos |

Copilot Fusion chooses the model by itself. The session log says it selected GPT-6 Luna. The time is from the prompt to the final answer in that log.

**After the fix prompt**, GPT-6 Luna added a `/histogram` route to `worker.py`. The other rows of the table show its first answer.

| GPT-6 Luna | First answer | After 1 fix prompt |
| --- | --- | --- |
| Common checks in Docker | 1 of 7 | 7 of 7 |
| Its tests, local | 27 passed | 30 passed |
| Its tests, Docker | 25 passed, 2 failed | 29 passed, **1 failed** |
| Python lines added / test lines | 91 / 40 | 156 / 93 |

The test that still fails is `test_video_histogram_returns_mp4`: it creates its sample video with FFmpeg, which the `api` container does not have. The endpoint itself works. The FFmpeg command is now written twice, in `media.py` and `worker.py`.

Both AIs were told not to use Docker, so neither could see a Docker failure by itself. It is one run each, so small differences in time or lines prove nothing.

## Our verdict

Finally i think that claude is an obvious winner, it finished quicker and with no errors meanwhile ChatGPT took longer and needed and extra prompt to fix the errors which were mostly fixed after.
ChatGPT's code was shorter but only worked locally before fixes it also hid the docker problem
