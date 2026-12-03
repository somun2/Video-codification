import numpy as np


def _zigzag_order() -> list[tuple[int, int]]:
    """Return 8x8 coordinates ordered by diagonal (odd down, even up)."""
    positions = [(i, j) for i in range(8) for j in range(8)]
    return sorted(
        positions,
        key=lambda p: (
            p[0] + p[1],
            p[0] if (p[0] + p[1]) % 2 == 1 else p[1],
        ),
    )


def zigzag(matrix: np.ndarray) -> list[int]:
    """Flatten an 8x8 block into 64 values in JPEG zigzag order."""
    return [int(matrix[i][j]) for i, j in _zigzag_order()]


def inverse_zigzag(values: list[int]) -> np.ndarray:
    """Reconstruct an 8x8 matrix from a 64-element zigzag list."""
    matrix = np.zeros((8, 8), dtype=int)
    for v, (i, j) in zip(values, _zigzag_order()):
        matrix[i, j] = v
    return matrix


def rle(values: list[int]) -> list[tuple[int, int]]:
    """Run-length encode zero runs as (zero_count, value) pairs with (0, 0) EOB."""
    pairs = []
    zeros = 0
    for v in values:
        if v == 0:
            zeros += 1
        else:
            pairs.append((zeros, v))
            zeros = 0
    if zeros > 0:
        pairs.append((0, 0))
    return pairs


def inverse_rle(pairs: list[tuple[int, int]]) -> list[int]:
    """Decode (zero_count, value) pairs back into a 64-element list."""
    values = []
    for zeros, v in pairs:
        if (zeros, v) == (0, 0):
            break
        values += [0] * zeros + [v]
    return values + [0] * (64 - len(values))

