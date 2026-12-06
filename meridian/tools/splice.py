#!/usr/bin/env python3
"""splice.py -- replace ranges of frames in the film with re-rendered segments, frame-exactly.

  python tools/splice.py BASE.mp4 OUT.mp4 SCORE.wav START:SEG.mp4 [START:SEG.mp4 ...]
Every source is decoded and the frames are chosen by index (no keyframe or timestamp guessing), then the whole film is
encoded once more with the delivery settings (H.264 CRF 18, slow, yuv420p, bt709) and the score is muxed.
"""
import sys, subprocess
import numpy as np

W, H = 1080, 1920
base, out, wav = sys.argv[1:4]
segs = []
for a in sys.argv[4:]:
    s, f = a.split(":", 1); segs.append((int(s), f))


def reader(f):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3: return
        yield b


n = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets",
                        "-of", "csv=p=0", base], capture_output=True, text=True).stdout.strip())
lens = {f: int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets",
                               "-of", "csv=p=0", f], capture_output=True, text=True).stdout.strip()) for _, f in segs}
enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", "30", "-i", "-",
                        "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p",
                        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "320k",
                        "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
B = reader(base); S = {f: reader(f) for _, f in segs}
used = {"base": 0, **{f: 0 for _, f in segs}}
for k in range(n):
    fb = next(B)
    src = next(((s, f) for s, f in segs if s <= k < s + lens[f]), None)
    if src is None: enc.stdin.write(fb); used["base"] += 1
    else: enc.stdin.write(next(S[src[1]])); used[src[1]] += 1
enc.stdin.close(); enc.wait()
print("wrote", out, n, "frames;", used)
