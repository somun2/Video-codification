---
description: Review the uncommitted changes against the rules of the project
---
Read `git diff HEAD` and the new files. Look for, in this order:

1. FFmpeg called from `app/`, or a feature that only works locally.
2. Paths or parameters that the worker does not check.
3. Wrong results without an error (see "Video traps" in `AI_CONTEXT.md`).
4. Tests that only check the status code.
5. Code written twice.
6. Videos or other big files that git would add.

For each problem give the file, the line, how to make it fail, and a fix. If there are no problems, say so.
