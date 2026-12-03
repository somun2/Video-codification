# Minimal Linux base image (~8 MB)
FROM alpine:3.20

# Install FFmpeg without keeping the package cache
RUN apk add --no-cache ffmpeg

# Working directory where shared media files will live later (Ex 5)
WORKDIR /data

# Turn the container itself into the ffmpeg CLI executable
ENTRYPOINT ["ffmpeg"]

# Default argument if the user runs the container without passing flags
CMD ["-version"]