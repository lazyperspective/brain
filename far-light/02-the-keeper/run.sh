#!/bin/bash
# renders 60 frames with 2 niced workers, encodes, cleans up
set -e
cd "$(dirname "$0")"
rm -rf work/frames; mkdir -p work/frames out
start=$(date +%s)
nice -n 10 python3 render.py frames 0 30 > work/log0.txt 2>&1 &
nice -n 10 python3 render.py frames 30 60 > work/log1.txt 2>&1 &
wait
mid=$(date +%s)
ffmpeg -y -loglevel error -framerate 30 -i work/frames/f%03d.png -frames:v 60 -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart -an out/clip.mp4
end=$(date +%s)
echo "render $((mid-start))s, encode $((end-mid))s"
