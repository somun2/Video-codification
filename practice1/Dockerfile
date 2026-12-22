# --- Stage 1: Build virtual environment ---
FROM python:3.12-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Stage 2: Minimal non-root runtime ---
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --no-create-home appuser \
    && mkdir -p /code /data \
    && chown -R appuser:appgroup /code /data

WORKDIR /code

COPY --from=builder --chown=appuser:appgroup /opt/venv /opt/venv
COPY --chown=appuser:appgroup pyproject.toml .
COPY --chown=appuser:appgroup app/ ./app/
COPY --chown=appuser:appgroup services/ ./services/
# Shared with the ffmpeg container, see the top of the files
COPY --chown=appuser:appgroup ffmpeg/common.py ffmpeg/operations.py ffmpeg/image_commands.py ffmpeg/video_commands.py ./ffmpeg/
COPY --chown=appuser:appgroup tests/ ./tests/

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]