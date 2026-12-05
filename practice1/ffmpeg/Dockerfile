FROM alpine:3.20

RUN apk add --no-cache ffmpeg python3

WORKDIR /data
COPY worker.py /worker.py

EXPOSE 8001

ENTRYPOINT ["ffmpeg"]
CMD ["-version"]