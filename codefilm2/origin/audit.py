#!/usr/bin/env python3
"""audit.py -- measure the film for smoothness.

  python audit.py --camera                 # camera path speed / acceleration / jerk / target / focus / roll -> work/camera_audit.png
  python audit.py --spikes out/origin_film.mp4   # frame-to-frame difference vs its local median -> table of spikes

The camera lives at many scales (galaxy, star system, planet), so its motion is measured relative to its own scale:
speed in camera-scales per second (scale = 1 in the galaxy, 1/150 around the star, 1/1800 at the planet), and the
target's motion as an angle (how fast the view direction turns).  A smooth move has continuous speed and acceleration;
a jump in either is a jerk spike.
"""
import argparse, os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np


def camera_audit(path):
    from src import lens
    from src.engine import style as S
    dt = 1.0 / 120; ts = np.arange(0, S.DURATION, dt)
    P, T, roll, foc, sc = [], [], [], [], []
    for t in ts:
        c = lens.camera(t); p = lens.path(t)
        P.append(c.pos); T.append(c.target); roll.append(c.roll); foc.append(c.focus / p[5]); sc.append(p[5])
    P, T, roll, foc, sc = map(np.asarray, (P, T, roll, foc, sc))
    v = np.gradient(P, dt, axis=0) / sc[:, None]; speed = np.linalg.norm(v, axis=1)
    a = np.gradient(v, dt, axis=0); acc = np.linalg.norm(a, axis=1)
    j = np.linalg.norm(np.gradient(a, dt, axis=0), axis=1)
    f = T - P; f /= np.linalg.norm(f, axis=1, keepdims=True)
    turn = np.degrees(np.arccos(np.clip((f[1:] * f[:-1]).sum(1), -1, 1))) / dt; turn = np.r_[turn, turn[-1]]
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(6, 1, figsize=(14, 16), sharex=True)
    for k, (y, name, lg) in enumerate(((speed, "speed (camera scales / s)", True), (acc, "acceleration", True), (j, "jerk", True),
                                        (turn, "view turn rate (deg / s)", False), (np.degrees(roll), "roll (deg)", False),
                                        (foc, "focus distance (camera scales)", True))):
        ax[k].plot(ts, y, lw=0.8); ax[k].set_ylabel(name); ax[k].grid(alpha=0.3)
        if lg: ax[k].set_yscale("log")
        for b in (0.6, 7.8, 11.0, 13.55, 16.5, 19.4, 22.35, 36.0, 38.7):
            ax[k].axvline(b, color="r", alpha=0.25, lw=0.8)
    ax[-1].set_xlabel("film time (s); red lines: hand-offs and hits")
    fig.suptitle("SOURCE II: ORIGIN -- camera audit"); fig.tight_layout(); fig.savefig(path, dpi=90)
    # report: the worst jerk and turn spikes (relative to a local median), outside the intended shudders
    def spikes(y, name):
        med = np.array([np.median(y[max(0, i - 60):i + 60]) for i in range(len(y))])
        r = y / np.maximum(med, 1e-9); idx = np.argsort(-r)[:400]; out, seen = [], []
        for i in idx:
            if any(abs(ts[i] - s) < 0.3 for s in seen): continue
            seen.append(ts[i]); out.append((ts[i], r[i], y[i]))
            if len(out) >= 8: break
        print("%s spikes (t, ratio to local median, value):" % name)
        for t, rr, yy in sorted(out): print("   %6.2f  %6.1fx  %.3g" % (t, rr, yy))
    spikes(j, "jerk"); spikes(turn, "turn rate")
    print("max turn rate %.1f deg/s at %.2f s" % (turn.max(), ts[np.argmax(turn)]))
    print(path)


def frame_spikes(video, window=15, thresh=1.6):
    w, h = 270, 480
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", "scale=%d:%d" % (w, h), "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    d = np.abs(np.diff(fr, axis=0)).mean((1, 2))                     # d[i] = change from frame i to i+1
    med = np.array([np.median(d[max(0, i - window):i + window + 1]) for i in range(len(d))])
    r = d / np.maximum(med, 0.05)
    print("frames %d; spikes above %.1fx local median (t = time of the later frame):" % (len(fr), thresh))
    print("   t (s)   ratio   diff")
    for i in np.nonzero(r > thresh)[0]:
        print("  %6.3f  %5.2f  %6.2f" % ((i + 1) / 30, r[i], d[i]))
    return d, r


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--camera", action="store_true"); ap.add_argument("--spikes")
    a = ap.parse_args()
    if a.camera: camera_audit(os.path.join(HERE, "work", "camera_audit.png"))
    if a.spikes: frame_spikes(a.spikes)
