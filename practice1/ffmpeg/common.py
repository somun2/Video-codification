"""What the image and the video commands share. Standard library only."""

import subprocess

CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}


def run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Run a command without a shell. Raise an error if it fails."""
    return subprocess.run(
        cmd, check=True, capture_output=True, text=True, timeout=timeout
    )


def check_number(value, low: float, high: float, name: str) -> float:
    """Check a number again here: the worker does not trust its caller."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value
