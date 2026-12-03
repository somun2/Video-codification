from unittest.mock import patch

import numpy as np

from services.color import ColorTranslator
from services.dct import DCT
from services.dwt import DWT
from services.encoding import inverse_rle, inverse_zigzag, rle, zigzag
from services.jpeg import encode_decode_mini_jpeg
from services.media import resize_image


def test_rgb_to_yuv_known_value():
    translator = ColorTranslator()
    yuv = translator.rgb_to_yuv([245, 100, 50])
    assert np.allclose(yuv, [134.265, 84.59, 195.205], atol=1e-3)


def test_rgb_yuv_round_trip():
    translator = ColorTranslator()
    rgb = [245, 100, 50]
    yuv = translator.rgb_to_yuv(rgb)
    reconstructed = translator.yuv_to_rgb(yuv)
    # 3-decimal matrix coefficients introduce slight rounding error
    assert np.allclose(reconstructed, rgb, atol=0.5)


def test_zigzag_order_and_inverse():
    matrix = np.arange(64).reshape(8, 8)
    scanned = zigzag(matrix)
    assert len(scanned) == 64
    assert scanned[:10] == [0, 1, 8, 16, 9, 2, 3, 10, 17, 24]
    assert scanned[-1] == 63
    assert np.array_equal(inverse_zigzag(scanned), matrix)


def test_rle_and_inverse_rle_with_trailing_zeros():
    values = [5, 0, 0, 3, 0, -2] + [0] * 58
    pairs = rle(values)
    assert pairs == [(0, 5), (2, 3), (1, -2), (0, 0)]
    assert inverse_rle(pairs) == values


def test_rle_all_zeros_block():
    zeros = [0] * 64
    pairs = rle(zeros)
    assert pairs == [(0, 0)]
    assert inverse_rle(pairs) == zeros


def test_dct_idct_round_trip():
    dct = DCT(quality=50)
    block = np.arange(64, dtype=float).reshape(8, 8) * 3.0
    coefs = dct.dct(block)
    reconstructed = dct.idct(coefs)
    assert np.allclose(reconstructed, block, atol=1e-9)


def test_dct_quality_controls_sparsity():
    rng = np.random.default_rng(42)
    block = rng.integers(0, 256, size=(8, 8)).astype(float)

    q90 = DCT(90).encode(block)
    q50 = DCT(50).encode(block)
    q10 = DCT(10).encode(block)

    assert q50.shape == (8, 8)
    assert np.count_nonzero(q90) > np.count_nonzero(q50) > np.count_nonzero(q10)


def test_dwt_round_trip():
    dwt = DWT()
    img = (np.arange(64 * 64, dtype=float).reshape(64, 64)) % 256
    ll, lh, hl, hh = dwt.encode(img)

    assert ll.shape == lh.shape == hl.shape == hh.shape
    reconstructed = dwt.decode(ll, lh, hl, hh)
    assert np.allclose(reconstructed, img, atol=1e-6)


def test_resize_image_builds_expected_ffmpeg_command():
    # Mock subprocess.run so the unit test works even without ffmpeg installed locally
    with patch("services.media.subprocess.run") as mock_run:
        resize_image("input.png", "output.png", factor=4, algorithm="lanczos")
        mock_run.assert_called_once_with(
            [
                "ffmpeg",
                "-y",
                "-i",
                "input.png",
                "-vf",
                "scale=iw/4:ih/4",
                "-sws_flags",
                "lanczos",
                "output.png",
            ],
            check=True,
        )


def test_mini_jpeg_pipeline_handles_arbitrary_dimensions():
    rng = np.random.default_rng(7)
    # Non-multiple-of-8 dimensions verify edge padding and cropping
    img = rng.integers(0, 256, size=(30, 45), dtype=np.uint8)

    res_low = encode_decode_mini_jpeg(img, quality=10)
    res_high = encode_decode_mini_jpeg(img, quality=90)

    assert res_low["decoded"].shape == (30, 45)
    assert res_high["decoded"].shape == (30, 45)
    assert res_high["psnr"] > res_low["psnr"]
    assert res_high["rle_pairs"] > res_low["rle_pairs"]