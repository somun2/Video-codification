import numpy as np

from services.dct import DCT
from services.encoding import inverse_rle, inverse_zigzag, rle, zigzag


def encode_decode_mini_jpeg(img: np.ndarray, quality: int = 50) -> dict:
    """Run the 8x8 DCT + quantization + zigzag + RLE mini-JPEG pipeline."""
    img = np.asarray(img, dtype=float)
    orig_h, orig_w = img.shape

    # Pad to a multiple of 8 so any uploaded image dimensions work
    pad_h = (8 - orig_h % 8) % 8
    pad_w = (8 - orig_w % 8) % 8
    padded = np.pad(img, ((0, pad_h), (0, pad_w)), mode="edge")

    dct = DCT(quality)
    blocks = []
    for r in range(0, padded.shape[0], 8):
        for c in range(0, padded.shape[1], 8):
            q = dct.encode(padded[r:r + 8, c:c + 8])
            blocks.append(rle(zigzag(q)))

    decoded = np.zeros(padded.shape)
    i = 0
    for r in range(0, padded.shape[0], 8):
        for c in range(0, padded.shape[1], 8):
            values = inverse_rle(blocks[i])
            q = inverse_zigzag(values)
            decoded[r:r + 8, c:c + 8] = dct.decode(q)
            i += 1

    decoded = np.clip(np.round(decoded[:orig_h, :orig_w]), 0, 255)
    n_pairs = sum(len(b) for b in blocks)
    mse = float(np.mean((img - decoded) ** 2))
    psnr = float("inf") if mse == 0 else float(10 * np.log10(255 ** 2 / mse))

    return {
        "decoded": decoded.astype(np.uint8),
        "rle_pairs": n_pairs,
        "estimated_bytes": n_pairs * 2,
        "psnr": round(psnr, 2) if np.isfinite(psnr) else psnr,
    }