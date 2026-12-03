from fastapi import FastAPI

app = FastAPI(
    title="JPEG as a Service",
    description="Video Codification P1 - Image processing and JPEG compression API",
    version="0.1.0",
)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}