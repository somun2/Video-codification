"""Build a small AVI video in memory, without FFmpeg.

The api container has no FFmpeg, and videos must not be committed, so the
tests write the file format by hand: raw BGR frames and 16-bit PCM audio.
Format: https://learn.microsoft.com/en-us/windows/win32/directshow/avi-riff-file-reference
"""

import struct

import numpy as np

WIDTH, HEIGHT, FPS, RATE = 160, 144, 25, 8000


def _chunk(name: bytes, data: bytes) -> bytes:
    """A RIFF chunk: name, size, data and padding to an even size."""
    return name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)


def _list(name: bytes, data: bytes) -> bytes:
    return _chunk(b"LIST", name + data)


def _stream_header(kind: bytes, scale: int, rate: int, length: int,
                   sample_size: int) -> bytes:
    return _chunk(b"strh", struct.pack(
        "<4s4sIHHIIIIIIII4H", kind, b"\0" * 4, 0, 0, 0, 0,
        scale, rate, 0, length, 0, 0xFFFFFFFF, sample_size,
        0, 0, WIDTH, HEIGHT,
    ))


def make_avi(seconds: int = 1, audio: bool = True) -> bytes:
    """Return a video of a white square that moves over a color gradient."""
    count = seconds * FPS
    frame_size = WIDTH * HEIGHT * 3
    background = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    background[..., 0] = np.linspace(0, 255, WIDTH, dtype=np.uint8)
    background[..., 2] = np.linspace(0, 255, HEIGHT, dtype=np.uint8)[:, None]

    samples = RATE // FPS
    time = np.arange(count * samples) / RATE
    tone = (8000 * np.sin(2 * np.pi * 440 * time)).astype("<i2")

    movie = b""
    for index in range(count):
        frame = background.copy()
        left = (index * 4) % (WIDTH - 32)
        frame[56:88, left:left + 32] = 255
        movie += _chunk(b"00db", frame[::-1].tobytes())  # AVI is bottom-up
        if audio:
            part = tone[index * samples:(index + 1) * samples]
            movie += _chunk(b"01wb", part.tobytes())

    main_header = _chunk(b"avih", struct.pack(
        "<14I", 1_000_000 // FPS, frame_size * FPS, 0, 0, count, 0,
        1 + audio, frame_size, WIDTH, HEIGHT, 0, 0, 0, 0,
    ))
    headers = main_header + _list(
        b"strl",
        _stream_header(b"vids", 1, FPS, count, 0)
        + _chunk(b"strf", struct.pack(
            "<IiiHHIIiiII", 40, WIDTH, HEIGHT, 1, 24, 0, frame_size, 0, 0, 0, 0
        )),
    )
    if audio:
        headers += _list(
            b"strl",
            _stream_header(b"auds", 1, RATE, len(tone), 2)
            + _chunk(b"strf", struct.pack(
                "<HHIIHH", 1, 1, RATE, RATE * 2, 2, 16
            )),
        )
    return _chunk(b"RIFF", b"AVI " + _list(b"hdrl", headers)
                  + _list(b"movi", movie))
