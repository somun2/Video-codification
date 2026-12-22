"""Run an FFmpeg operation by its name, for example "image/resize"."""

import os
import time
from pathlib import Path

from ffmpeg import image_commands, video_commands

MODULES = {"image": image_commands, "video": video_commands}


def run_operation(name: str, source: Path, output: Path | None,
                  params: dict) -> dict:
    """Run one operation. Raise ValueError if the request is wrong."""
    kind, _, operation = name.partition("/")
    module = MODULES.get(kind)
    try:
        if module and operation in module.READERS:
            return module.READERS[operation](source, **params)
        if module and operation in module.WRITERS and output is not None:
            started = time.monotonic()
            module.WRITERS[operation](source, output, **params)
            return {
                "size_bytes": os.path.getsize(output),
                "seconds": round(time.monotonic() - started, 2),
            }
    except TypeError as exc:
        raise ValueError("wrong parameters") from exc
    raise ValueError("unknown operation")
