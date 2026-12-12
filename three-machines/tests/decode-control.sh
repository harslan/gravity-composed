#!/bin/sh
# A playback control only. Never a delivery encoder. Keep every timestamp.
set -eu
cd "$(dirname "$0")/.."
mkdir -p work
out=work/simple-decode.mp4
ffmpeg -v error -y -i media/Three-Machines-One-Song-wide.mp4 \
  -map 0:v:0 -map 0:a:0 -c:v libx264 -tune fastdecode -preset veryfast -threads 4 \
  -profile:v baseline -level:v 4.2 -g 60 -bf 0 -refs 1 -crf 12 -pix_fmt yuv420p \
  -fps_mode passthrough -c:a copy -movflags +faststart -metadata title="Decoder control" "$out"
ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames,profile,duration,has_b_frames,avg_frame_rate "$out"
echo "Check with node check-ui.mjs review playback webkit wide sound $out"
