#!/usr/bin/env python3
"""camera_audit.py -- every camera move of the film, measured: speed, acceleration and jerk, and the angular rates.

  python tools/camera_audit.py            -> work/camera_audit.png, and a list of suspicious moments
Each place's camera is sampled at 240 Hz over its time on screen (bridges included).  Position speed is in m/s on a
log scale (the film's speeds run from walking pace to orbital falls); angles in degrees per second.  A good move is
one smooth hump: no reversals, no wobbles, no spikes in jerk.
"""
import os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from src import film


def sample(mod, off, a, b, hz=240):
    t = np.arange(a, b, 1 / hz)
    cams = [mod.camera(x - off) if mod is not film.fjord else mod.path.camera(x - off) for x in t]
    P = np.array([c.pos for c in cams]); A = np.array([[c.yaw, c.pitch, c.roll, c.focal] for c in cams])
    dt = 1 / hz
    v = np.gradient(P, dt, axis=0); acc = np.gradient(v, dt, axis=0); jerk = np.gradient(acc, dt, axis=0)
    w = np.gradient(A[:, :3], dt, axis=0); wa = np.gradient(w, dt, axis=0)
    return t, np.linalg.norm(v, axis=1), np.linalg.norm(acc, axis=1), np.linalg.norm(jerk, axis=1), w, wa, A[:, 3]


def main():
    fig, ax = plt.subplots(5, 1, figsize=(16, 15), sharex=True)
    notes = []
    for name, mod, off, (a, b) in film.SCENES:
        t, sp, ac, jk, w, wa, f = sample(mod, off, a, b)
        ax[0].semilogy(t, np.maximum(sp, 1e-3), label=name); ax[1].semilogy(t, np.maximum(ac, 1e-3))
        ax[2].semilogy(t, np.maximum(jk, 1e-3))
        for k, lab in enumerate(("yaw", "pitch", "roll")):
            ax[3].plot(t, w[:, k], label="%s %s" % (name, lab) if name == "fjord" else None)
        ax[4].semilogy(t, f)
        # suspicious: reversals of angular velocity (wobble), and jerk spikes against its local median
        for k, lab in enumerate(("yaw", "pitch", "roll")):
            big = np.abs(w[:, k]) > 2.0
            flips = np.nonzero(big[1:] & big[:-1] & (np.sign(w[1:, k]) != np.sign(w[:-1, k])))[0]
            for i in flips: notes.append("%5.2f s  %s  %s rate reverses" % (t[i], name, lab))
        # a break in acceleration (not C2) shows as a jerk spike far above the jerk around it (+-0.25 s), above a floor
        # that scales with the move's own speed
        floor = 0.5 + 0.05 * np.percentile(sp, 90)
        for i in range(60, len(jk) - 60, 6):
            loc = np.median(np.r_[jk[i - 60:i - 3], jk[i + 4:i + 60]])
            if jk[i] > floor * 10 and jk[i] > 25 * (loc + floor):
                notes.append("%5.2f s  %s  acceleration break (jerk %.3g vs %.3g around it)" % (t[i], name, jk[i], loc))
    for x in film.BRIDGES:
        for a_ in ax: a_.axvspan(x[0], x[1], color="0.85", zorder=0)
    ax[0].set_ylabel("speed m/s"); ax[1].set_ylabel("accel m/s2"); ax[2].set_ylabel("jerk m/s3")
    ax[3].set_ylabel("deg/s"); ax[4].set_ylabel("focal px"); ax[4].set_xlabel("film time (s); grey = bridges")
    ax[0].legend(loc="upper right", ncol=7); ax[3].legend(loc="upper right", ncol=3)
    ax[0].set_title("SOURCE II: ATLAS -- camera audit")
    out = os.path.join(HERE, "work", "camera_audit.png"); fig.tight_layout(); fig.savefig(out, dpi=70)
    print(out); print("\n".join(notes) if notes else "no reversals or jerk spikes found")


if __name__ == "__main__":
    main()
