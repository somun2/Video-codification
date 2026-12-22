---
description: Add a video feature to the API, following the two-container design
argument-hint: <what the feature does>
---
Add this video feature: $ARGUMENTS

1. Try the FFmpeg command by hand inside the `ffmpeg` container on a short clip. Look at the result, not only at the exit code.
2. Write the operation in `practice1/ffmpeg/video_commands.py` and add it to `READERS` or `WRITERS`. Check every parameter there.
3. If it needs more than a minute, add a workflow in `services/transcoding.py` and an endpoint in `app/transcoding.py`. If not, add an endpoint in `app/video.py`.
4. Add one test that checks the content of the result, one with a wrong parameter and one with a file that is not a video.
5. Follow `/verify`.
6. Add the prompt, what went wrong and how it was verified to `PROMPTS.md`.
