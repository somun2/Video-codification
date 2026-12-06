import numpy as np


    
class DCT:
    """2D 8x8 Discrete Cosine Transform with standard JPEG luminance quantization."""

    Q50 = np.array([
        [16, 11, 10, 16, 24, 40, 51, 61],
        [12, 12, 14, 19, 26, 58, 60, 55],
        [14, 13, 16, 24, 40, 57, 69, 56],
        [14, 17, 22, 29, 51, 87, 80, 62],
        [18, 22, 37, 56, 68, 109, 103, 77],
        [24, 35, 55, 64, 81, 104, 113, 92],
        [49, 64, 78, 87, 103, 121, 120, 101],
        [72, 92, 95, 98, 112, 100, 103, 99],
    ])

    def __init__(self, quality: int = 50) -> None:
        # DCT-II matrix: dct(X) = C @ X @ C^T
        # Source: https://en.wikipedia.org/wiki/Discrete_cosine_transform
        if not (1 <= quality <= 100):
            raise ValueError("quality must be between 1 and 100")
        self.C = np.zeros((8, 8))
        for k in range(8):
            for x in range(8):
                alpha = np.sqrt(1 / 8) if k == 0 else np.sqrt(2 / 8)
                self.C[k, x] = alpha * np.cos((2 * x + 1) * k * np.pi / 16)

        # Scale Q50 using the libjpeg quality formula
        if quality < 50:
            scale = 5000 / quality
        else:
            scale = 200 - 2 * quality
        self.Q = np.clip(np.floor((self.Q50 * scale + 50) / 100), 1, 255)

    def dct(self, block: np.ndarray) -> np.ndarray:
        return self.C @ block @ self.C.T

    def idct(self, coefs: np.ndarray) -> np.ndarray:
        return self.C.T @ coefs @ self.C

    def encode(self, block: np.ndarray) -> np.ndarray:
        return np.round(self.dct(block - 128) / self.Q).astype(int)

    def decode(self, quantized: np.ndarray) -> np.ndarray:
        return self.idct(quantized * self.Q) + 128