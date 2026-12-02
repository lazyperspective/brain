"""shot.py -- the five seconds: one continuous move on a motion-control rig, the way a watch commercial is filmed.

The rig is spherical: a target point, the camera's azimuth and elevation around it, and its distance (interpolated in
log space, so a pull-back from 6 mm to 60 mm feels like one steady breath rather than a lurch).  Every channel is a
monotone cubic (PCHIP) through the keys, so the camera never overshoots a key and never stops between them.

  0.0 - 2.0   extreme macro: gliding over the balance's rim and its breathing hairspring toward the ruby
  2.0 - 3.5   a focus pull: the balance falls into the foreground and melts into bokeh, the going train
              (escape wheel, lever, fourth and third wheels) comes up sharp behind it
  3.5 - 5.0   the pull-back to the whole movement; on the last tick (4.5 s) a strip light sweeps the studio and a
              hot flare runs across every polished edge; the hero frame holds
"""
import math, functools
import numpy as np
from scipy.interpolate import PchipInterpolator
from .camera import Camera
from . import studio

TICKS = [k * 0.25 for k in range(20)]
FINAL_TICK = 4.5
SWEEP = (4.5, 4.95)

#        t     target x, y, z          az    el    dist   fov   aperture
KEYS = [(0.00, (8.30, 0.30, 3.50), 102.0, 23.0, 5.2, 28.0, 0.16),
        (1.00, (9.20, -1.10, 3.75), 94.0, 26.0, 5.5, 28.0, 0.16),
        (2.00, (9.10, -2.80, 4.15), 86.0, 30.0, 6.3, 28.0, 0.18),
        (2.70, (6.70, -4.60, 2.80), 78.0, 27.0, 9.0, 29.0, 0.24),
        (3.40, (4.60, -6.50, 2.00), 70.0, 26.0, 12.0, 30.0, 0.30),
        (4.30, (2.00, -2.60, 1.00), 45.0, 40.0, 45.0, 30.0, 0.45),
        (5.00, (0.80, -0.40, 0.40), 22.0, 50.0, 82.0, 30.0, 0.55)]
# where the lens is focused: on the rig's target, except during the pull from the ruby to the going train
FOCUS_NEAR, FOCUS_FAR = (9.0, -3.3, 4.6), (4.6, -6.6, 2.0)
PULL = (2.35, 3.05)


@functools.lru_cache(maxsize=1)
def _curves():
    k = np.array([[t, *tg, az, el, math.log(d), fov, ap] for t, tg, az, el, d, fov, ap in KEYS])
    return [PchipInterpolator(k[:, 0], k[:, j]) for j in range(1, k.shape[1])]


def rig(t):
    t = min(max(t, 0.0), 5.0)
    v = [float(c(t)) for c in _curves()]
    return dict(target=v[0:3], az=v[3], el=v[4], dist=math.exp(v[5]), fov=v[6], aperture=v[7])


def focus_point(t, target):
    """the focus puller's hand: on the target, then (2.0 - 3.4 s) parked on the ruby and racked to the going train"""
    if t < 1.9 or t > 3.6: return np.asarray(target)
    w_in = min(max((t - 1.9) / 0.35, 0), 1); w_in = w_in * w_in * (3 - 2 * w_in)
    x = min(max((t - PULL[0]) / (PULL[1] - PULL[0]), 0), 1); x = x * x * x * (x * (6 * x - 15) + 10)
    pt = (1 - x) * np.asarray(FOCUS_NEAR) + x * np.asarray(FOCUS_FAR)
    w_out = min(max((t - 3.2) / 0.4, 0), 1); w_out = w_out * w_out * (3 - 2 * w_out)
    pt = (1 - w_in) * np.asarray(target) + w_in * pt
    return (1 - w_out) * pt + w_out * np.asarray(target)


def camera(t, scale=1.0):
    r = rig(t)
    a, e = math.radians(r["az"]), math.radians(r["el"])
    tg = np.array(r["target"])
    pos = tg + r["dist"] * np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
    f = (tg - pos) / np.linalg.norm(tg - pos)
    focus = float(np.dot(focus_point(t, tg) - pos, f))
    return Camera(tuple(pos), tuple(tg), vfov=r["fov"], focus=focus, aperture=r["aperture"], scale=scale)


def studio_turn(t):
    """the gaffer keeps the key light behind the subject, but lets it lag the camera so highlights travel"""
    az = rig(t)["az"]
    return 90.0 + az - 0.35 * (az - KEYS[-1][2])


def flare(t):
    return studio.sweep_pos(t, *SWEEP)


def exposure(t):
    """a touch brighter in the macro (small, dark parts), settling for the hero; a lift on the final flare"""
    e = 0.82 + 0.06 * math.exp(-((t - 4.62) / 0.18) ** 2)
    return e
