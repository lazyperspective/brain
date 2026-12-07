#!/bin/bash
# Render the 60 frames with two niced single-threaded workers, then encode.
cd "$(dirname "$0")"
export NUMBA_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
start=$(date +%s)
nice -n 10 python3 render.py frames 0 30 > work/log_a.txt 2>&1 &
nice -n 10 python3 render.py frames 30 60 > work/log_b.txt 2>&1 &
wait
end=$(date +%s)
echo "render seconds: $((end-start))" | tee work/render_time.txt
ffmpeg -y -loglevel error -framerate 30 -i work/f_%03d.png -frames:v 60 -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart -an out/clip.mp4
echo encoded
