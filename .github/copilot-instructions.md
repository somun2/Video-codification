Read `AI_CONTEXT.md` in the root of the repo first.

When you review a pull request, check these things:

- FFmpeg is only called through `practice1/ffmpeg/video_commands.py`, so the feature works in Docker too. The `api` container has no FFmpeg.
- The worker checks every parameter and path again.
- Quality metrics number the frames (`setpts=N/25/TB`) in both inputs.
- Tests check the content of the result (codec, size, duration), not only the status code.
- No video files and no numbers without a command that produced them.
