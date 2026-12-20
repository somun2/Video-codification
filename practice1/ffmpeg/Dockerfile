FROM alpine:3.20

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apk add --no-cache ffmpeg python3 \
    && addgroup -g 10001 -S appgroup \
    && adduser -u 10001 -S -G appgroup appuser \
    && mkdir -p /data \
    && chown -R appuser:appgroup /data

WORKDIR /data
COPY --chown=appuser:appgroup worker.py video_commands.py /

USER appuser

EXPOSE 8001

ENTRYPOINT ["ffmpeg"]
CMD ["-version"]