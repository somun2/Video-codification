# Alpine builds FFmpeg without libvmaf. This image has the same FFmpeg version
# with it; we only take the program, to measure quality (Practice 2).
FROM mwader/static-ffmpeg:6.1.1 AS vmaf

FROM alpine:3.20

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apk add --no-cache ffmpeg python3 \
    && addgroup -g 10001 -S appgroup \
    && adduser -u 10001 -S -G appgroup appuser \
    && mkdir -p /data \
    && chown -R appuser:appgroup /data

COPY --from=vmaf /ffmpeg /usr/local/bin/ffmpeg-vmaf

WORKDIR /data
COPY --chown=appuser:appgroup worker.py /
# The same package name as in the api container, so the imports are the same
COPY --chown=appuser:appgroup common.py operations.py image_commands.py video_commands.py /ffmpeg/

USER appuser

EXPOSE 8001

ENTRYPOINT ["ffmpeg"]
CMD ["-version"]