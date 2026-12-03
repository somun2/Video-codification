import numpy as np
import pywt


class DWT:
    """2D Discrete Wavelet Transform using the JPEG2000 bior4.4 (9/7) wavelet."""

    def encode(self, img: np.ndarray):
        ll, (lh, hl, hh) = pywt.dwt2(img, "bior4.4")
        return ll, lh, hl, hh

    def decode(self, ll, lh, hl, hh) -> np.ndarray:
        return pywt.idwt2((ll, (lh, hl, hh)), "bior4.4")