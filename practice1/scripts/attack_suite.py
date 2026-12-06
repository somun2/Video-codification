import concurrent.futures
import io
import time

import httpx
import numpy as np
from PIL import Image

BASE_URL = "http://localhost:8000"


def make_png(w: int = 64, h: int = 64) -> bytes:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def run_attacks() -> None:
    print("=== 1. Oversized upload (25 MB) to /image/resize ===")
    big_payload = b"\x00" * (25 * 1024 * 1024)
    r = httpx.post(
        f"{BASE_URL}/image/resize?factor=2&algorithm=bicubic",
        files={"file": ("huge.png", big_payload, "image/png")},
        timeout=30.0,
    )
    print(f"Status: {r.status_code} | Body: {r.text[:150]}")

    print("\n=== 2. Corrupt/fake bytes renamed .png to /image/resize & /image/chroma ===")
    fake_bytes = b"not a real png file just plain text"
    for ep in ["/image/resize?factor=2", "/image/chroma?subsampling=4:2:0", "/jpeg/encode?quality=50"]:
        r = httpx.post(
            f"{BASE_URL}{ep}",
            files={"file": ("fake.png", fake_bytes, "image/png")},
            timeout=15.0,
        )
        print(f"{ep} -> Status: {r.status_code} | Body: {r.text[:150]}")

    print("\n=== 3. Path traversal filename (../../etc/passwd) ===")
    png = make_png()
    r = httpx.post(
        f"{BASE_URL}/image/resize?factor=2",
        files={"file": ("../../etc/passwd", png, "image/png")},
        timeout=15.0,
    )
    print(f"Status: {r.status_code} | Content-Type: {r.headers.get('content-type')}")

    print("\n=== 4. Command injection in query parameters ===")
    for ep in [
        '/image/resize?factor=2&algorithm=bicubic;rm -rf /',
        '/image/chroma?subsampling=4:2:0;id',
    ]:
        r = httpx.post(
            f"{BASE_URL}{ep}",
            files={"file": ("test.png", png, "image/png")},
            timeout=15.0,
        )
        print(f"{ep} -> Status: {r.status_code}")

    print("\n=== 5. Invalid quality=0 & extreme resize factor=100000 ===")
    r_q0 = httpx.post(
        f"{BASE_URL}/jpeg/encode?quality=0",
        files={"file": ("test.png", png, "image/png")},
        timeout=15.0,
    )
    print(f"/jpeg/encode?quality=0 -> Status: {r_q0.status_code} | Body: {r_q0.text[:120]}")

    r_fac = httpx.post(
        f"{BASE_URL}/image/resize?factor=100000&algorithm=bicubic",
        files={"file": ("test.png", png, "image/png")},
        timeout=15.0,
    )
    print(f"/image/resize?factor=100000 -> Status: {r_fac.status_code} | Body: {r_fac.text[:150]}")

    print("\n=== 6. Decompression bomb (huge pixel dimensions in tiny PNG) ===")
    # 10000x10000 solid PNG compresses to ~100 KB but expands to ~300 MB in RAM
    bomb = make_png(10000, 10000)
    print(f"Compressed bomb size: {len(bomb) / 1024:.1f} KB")
    try:
        r_bomb = httpx.post(
            f"{BASE_URL}/jpeg/encode?quality=50",
            files={"file": ("bomb.png", bomb, "image/png")},
            timeout=15.0,
        )
        print(f"/jpeg/encode bomb -> Status: {r_bomb.status_code} | Body: {r_bomb.text[:150]}")
    except Exception as exc:
        print(f"/jpeg/encode bomb -> Exception/Timeout: {exc}")

    print("\n=== 7. Concurrency flood (100 simultaneous requests to /image/resize) ===")
    t0 = time.perf_counter()

    def send_one(_: int) -> int | str:
        try:
            resp = httpx.post(
                f"{BASE_URL}/image/resize?factor=2&algorithm=bicubic",
                files={"file": ("flood.png", png, "image/png")},
                timeout=15.0,
            )
            return resp.status_code
        except Exception as exc:
            return type(exc).__name__

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(send_one, range(100)))

    counts: dict[str, int] = {}
    for res in results:
        key = str(res)
        counts[key] = counts.get(key, 0) + 1
    print(f"Elapsed: {time.perf_counter() - t0:.2f}s | Status breakdown: {counts}")


if __name__ == "__main__":
    run_attacks()