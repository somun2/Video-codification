---
description: Run all the checks of this repo and report the real numbers
---
From `practice1/`:

1. `python -m pytest -q` (local FFmpeg).
2. `docker compose build && docker compose run --rm api pytest -q` (the one that counts).
3. `docker compose up -d --wait`, then call the changed endpoints with `curl` and check the result with `/video/info`.
4. If `app/static/` changed, open the page in a browser and look at it.

Report: passed, failed and skipped in both places, coverage, and what the real calls returned. For every skipped test, say why. Do not hide a failure.
