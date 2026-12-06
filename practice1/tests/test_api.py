import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


def _make_test_png(width: int = 64, height: int = 64) -> bytes:
    """Create a small synthetic RGB gradient PNG in memory."""
    x = np.linspace(0, 255, width, dtype=np.uint8)
    y = np.linspace(0, 255, height, dtype=np.uint8)
    xv, yv = np.meshgrid(x, y)
    arr = np.stack([xv, yv, ((xv.astype(int) + yv.astype(int)) // 2).astype(np.uint8)], axis=-1)

    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_rgb_to_yuv_valid():
    resp = client.post("/color/rgb-to-yuv", json={"r": 245, "g": 100, "b": 50})
    assert resp.status_code == 200
    data = resp.json()
    assert abs(data["y"] - 134.265) < 1e-3
    assert abs(data["cb"] - 84.59) < 1e-3
    assert abs(data["cr"] - 195.205) < 1e-3


def test_rgb_to_yuv_out_of_range_rejected():
    resp = client.post("/color/rgb-to-yuv", json={"r": 300, "g": -5, "b": 50})
    assert resp.status_code == 422


def test_image_resize_returns_smaller_png():
    png_bytes = _make_test_png(64, 64)
    resp = client.post(
        "/image/resize",
        params={"factor": 2, "algorithm": "lanczos"},
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"

    out_img = Image.open(io.BytesIO(resp.content))
    assert out_img.size == (32, 32)


def test_image_resize_invalid_algorithm():
    png_bytes = _make_test_png(32, 32)
    resp = client.post(
        "/image/resize",
        params={"factor": 2, "algorithm": "magic"},
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 422


def test_image_chroma_420():
    png_bytes = _make_test_png(64, 64)
    resp = client.post(
        "/image/chroma",
        params={"subsampling": "4:2:0"},
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"

    out_img = Image.open(io.BytesIO(resp.content))
    assert out_img.size == (64, 64)


def test_image_chroma_invalid_mode():
    png_bytes = _make_test_png(32, 32)
    resp = client.post(
        "/image/chroma",
        params={"subsampling": "4:1:1"},
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 422


def test_jpeg_encode_valid():
    png_bytes = _make_test_png(64, 64)
    resp = client.post(
        "/jpeg/encode",
        params={"quality": 50},
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["width"] == 64
    assert data["height"] == 64
    assert data["quality"] == 50
    assert data["rle_pairs"] > 0
    assert data["estimated_bytes"] == data["rle_pairs"] * 2
    assert data["psnr_db"] is None or data["psnr_db"] > 0


def test_jpeg_encode_rejects_corrupt_file():
    resp = client.post(
        "/jpeg/encode",
        params={"quality": 50},
        files={"file": ("bad.png", b"not an image", "image/png")},
    )
    assert resp.status_code == 400


def test_battle_jpeg_vs_jpeg2000():
    # Use a slightly textured 128x128 image so both codecs have meaningful data
    rng = np.random.default_rng(123)
    arr = rng.integers(0, 256, size=(128, 128, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")

    resp = client.post(
        "/battle",
        params={"target_size_bytes": 4000},
        files={"file": ("noise.png", buf.getvalue(), "image/png")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["winner"] in {"jpeg", "jpeg2000", "tie"}
    assert data["jpeg"]["size_bytes"] > 0
    assert data["jpeg2000"]["size_bytes"] > 0
    assert 0.0 <= data["jpeg"]["ssim"] <= 1.0
    assert 0.0 <= data["jpeg2000"]["ssim"] <= 1.0


def test_battle_rejects_invalid_image():
    resp = client.post(
        "/battle",
        params={"target_size_bytes": 4000},
        files={"file": ("fake.png", b"corrupt bytes", "image/png")},
    )
    assert resp.status_code == 400

def test_oversized_upload_rejected():
    big = b"\x00" * (11 * 1024 * 1024)
    resp = client.post(
        "/image/resize",
        params={"factor": 2},
        files={"file": ("huge.png", big, "image/png")},
    )
    assert resp.status_code == 413


def test_corrupt_image_rejected_on_resize_and_chroma():
    for path in ["/image/resize?factor=2", "/image/chroma?subsampling=4:2:0"]:
        resp = client.post(
            path,
            files={"file": ("fake.png", b"not an image", "image/png")},
        )
        assert resp.status_code == 400


def test_resize_factor_too_large_rejected():
    png_bytes = _make_test_png(32, 32)
    resp = client.post(
        "/image/resize",
        params={"factor": 100},
        files={"file": ("test.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 422


def test_path_traversal_filename_ignored():
    png_bytes = _make_test_png(32, 32)
    resp = client.post(
        "/image/resize",
        params={"factor": 2},
        files={"file": ("../../etc/passwd", png_bytes, "image/png")},
    )
    assert resp.status_code == 200