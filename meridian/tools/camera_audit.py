#!/usr/bin/env python3
"""camera_audit.py -- the one camera, plotted: orientation, turn rate, and every world's speed, acceleration and jerk.

  python tools/camera_audit.py     -> work/camera_audit.png and a summary of the peaks
"""
import os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from src import journey as J, film

t = np.arange(0, 60.0, 1 / 240.0)
ori = {k: J.ORIENT[k](t) for k in ("yaw", "pitch", "roll", "focal")}
dt = t[1] - t[0]
rate = {k: np.gradient(v, dt) for k, v in ori.items()}
turn = np.sqrt(rate["yaw"] ** 2 + rate["pitch"] ** 2 + rate["roll"] ** 2)
acc_turn = np.gradient(turn, dt)
# per-world flight: the active scene's path, speed normalised by the world's scale (km for space)
def own_speed(name, mod, ti):
    """the speed of a world's own flight, in its own units (metres; kilometres at the edge of space)"""
    if name in ("glacier", "return", "volcano"):
        from src.world import glacier as G
        tl = G.local(ti) if name != "volcano" else ti; f = G.PATH
    else:
        tl = ti; f = mod.PATH
    return np.linalg.norm((f(tl + 1e-3) - f(tl - 1e-3)) / 2e-3)


lsp = np.zeros_like(t)
for i, ti in enumerate(t):
    lsp[i] = sum(w * np.log10(max(own_speed(n, m, ti), 0.1)) for n, m, w in film.active(ti))
sp = 10 ** lsp
acc = np.gradient(lsp, dt); jerk = np.gradient(acc, dt)
fig, ax = plt.subplots(6, 1, figsize=(16, 15), sharex=True)
for k in ("yaw", "pitch", "roll"): ax[0].plot(t, ori[k], label=k)
ax[0].legend(); ax[0].set_ylabel("deg")
ax[1].plot(t, ori["focal"]); ax[1].set_ylabel("focal px")
ax[2].plot(t, turn, label="turn rate"); ax[2].plot(t, rate["focal"] / 10, label="zoom rate / 10"); ax[2].legend(); ax[2].set_ylabel("deg/s")
ax[3].plot(t, sp); ax[3].set_yscale("log"); ax[3].set_ylabel("speed, own units/s (log, mixed by weight)")
ax[4].plot(t, acc); ax[4].set_ylabel("d log10 v / dt")
ax[5].plot(t, jerk); ax[5].set_ylabel("d2 log10 v / dt2")
for a in ax:
    for b in film.BRIDGES: a.axvspan(b[0], b[1], color="0.9")
ax[5].set_xlabel("film time (s)")
fig.tight_layout(); fig.savefig(os.path.join(HERE, "work", "camera_audit.png"), dpi=70)
print("peak turn rate %.1f deg/s at %.2f s; peak |d log v| %.2f /s at %.2f s; peak |jerk| %.1f at %.2f s"
      % (turn.max(), t[turn.argmax()], np.abs(acc).max(), t[np.abs(acc).argmax()], np.abs(jerk).max(), t[np.abs(jerk).argmax()]))
for k in ("yaw", "pitch", "roll", "focal"):
    print("  %s: start %.3f end %.3f" % (k, ori[k][0], J.ORIENT[k](J.LAST)))
