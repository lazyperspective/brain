#!/usr/bin/env python3
"""spikes.py -- frame-to-frame difference of a film against its local median: where the picture pops.

  python tools/spikes.py out/atlas_film.mp4 [--top 15]
Each frame is decoded at quarter size; d(k) is the mean absolute difference between frames k-1 and k, and the ratio is
d(k) over the median of d in the surrounding second.  A smooth film stays under ~1.6 except at deliberate flashes.
"""
import sys, subprocess, argparse
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument("film"); ap.add_argument("--top", type=int, default=15)
a = ap.parse_args()
w, h = 270, 480
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.film, "-vf", "scale=%d:%d" % (w, h), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                     capture_output=True, check=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
d = np.r_[np.nan, np.abs(np.diff(f, axis=0)).mean((1, 2))]
ratio = np.full(len(d), np.nan)
for k in range(1, len(d)):
    win = d[max(1, k - 15):k + 16]
    ratio[k] = d[k] / max(np.nanmedian(win), 1e-6)
order = np.argsort(-np.nan_to_num(ratio))[:a.top]
print("frames %d   max ratio %.2f   frames over 1.6: %d" % (len(f), np.nanmax(ratio), int(np.nansum(ratio > 1.6))))
for k in sorted(order):
    print("  t=%6.2f  frame %4d  diff %6.2f  ratio %.2f" % (k / 30, k, d[k], ratio[k]))
np.save(a.film + ".spikes.npy", np.stack([d, ratio]))
