#!/usr/bin/env python3
"""spikes.py -- frame-difference spikes against the local median.

  python tools/spikes.py work/preview.mp4 [--name it0]      decode (135x240 grey), list spikes, plot -> work/spikes_<name>.png

A spike is a frame whose mean absolute difference from the previous frame is more than 1.6x the median of the 31
frames round it.  The loop seam (frame 1799 -> frame 0) is included.  Deliberate flashes are listed in FLASHES.
"""
import os, sys, subprocess, json
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLASHES = [(354, 372)]                             # (frame0, frame1) of deliberate flashes: the wave striking the lava (11.8-12.4 s)


def decode(path, w=135, h=240):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", "scale=%d:%d" % (w, h), "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def spikes(fr, thresh=1.6, win=15):
    n = len(fr)
    d = np.array([np.abs(fr[i] - fr[i - 1]).mean() for i in range(n)])          # i=0: the seam 1799 -> 0
    med = np.array([np.median(np.take(d, range(i - win, i + win + 1), mode="wrap")) for i in range(n)])
    ratio = d / np.maximum(med, 0.05)
    out = [(i, float(d[i]), float(med[i]), float(ratio[i])) for i in range(n) if ratio[i] > thresh and d[i] > 0.4
           and not any(a <= i <= b for a, b in FLASHES)]
    return d, med, ratio, out


def main():
    path = sys.argv[1]; name = sys.argv[sys.argv.index("--name") + 1] if "--name" in sys.argv else "x"
    fr = decode(path)
    d, med, ratio, out = spikes(fr)
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(16, 6), sharex=True)
    t = np.arange(len(d)) / 30.0
    ax[0].plot(t, d, lw=0.6, label="mean |diff|"); ax[0].plot(t, med, lw=0.6, label="local median"); ax[0].legend()
    ax[1].plot(t, ratio, lw=0.6); ax[1].axhline(1.6, color="r", lw=0.5); ax[1].set_ylim(0, 4)
    for b in (7.6, 14, 21, 28, 35, 43, 51, 57.4): ax[1].axvline(b, color="k", lw=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(HERE, "work", "spikes_%s.png" % name), dpi=80)
    with open(os.path.join(HERE, "work", "spikes_%s.json" % name), "w") as f:
        json.dump(dict(frames=len(fr), spikes=out, seam=float(ratio[0])), f, indent=0)
    print("%d frames; %d spikes > 1.6x local median; seam ratio %.2f" % (len(fr), len(out), ratio[0]))
    for i, a, m, r in out: print("  frame %4d (%.2f s)  diff %.2f  median %.2f  ratio %.2f" % (i, i / 30, a, m, r))


if __name__ == "__main__":
    main()
