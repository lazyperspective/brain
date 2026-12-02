"""lens.py -- the one camera of SOURCE II: ORIGIN.  Forty seconds, no cuts, one C2-continuous trajectory.

Every key is written in the frame it looks at (G the galaxy, S the star system, P the planet; see cosmos.py), in that
frame's own numbers.  The path is built in three layers, each smooth to the second derivative:

  level(t)   how deep we are: 0 in the galaxy, log 150 at the star, log 1800 at the planet.  It changes only during
             the dives, by smootherstep, so the scale of the world never jumps.
  centre(t)  the centre of attention, a smooth function of the level alone: the galaxy's centre, then the knot, then
             the planet.  It moves early in each dive (by the time we are 40% of the way down in scale, it has arrived),
             so the camera always falls toward what it is diving into.
  offset(t), aim(t)   the camera's position and its target relative to that centre, in units of the current scale:
             clamped cubic splines through all the keys of the film at once, so velocity and acceleration are
             continuous across every hand-off, and the film starts and ends at rest on the caret.

camera = centre + offset * scale;  target = centre + aim * scale.  Focus is keyed in local units the same way.
The shudders of the bang, the ignition and the impact are added on top.
"""
import functools
import numpy as np
from scipy.interpolate import CubicSpline
from .engine import fields as F
from .engine.state import Camera
from . import cosmos as CO

FOCAL = 1500.0
LEVEL = {"G": 0.0, "S": np.log(150.0), "P": np.log(150.0 * 12.0)}

# (t, frame, position, target, roll, focus distance, aperture) -- positions, targets and focus in the frame's units
KEYS = [
    (0.00, "G", (0, 0, -1600), (0, 0, 0), 0.00, 1600, 2.5),
    (0.60, "G", (0, 0, -1450), (0, 0, 0), 0.00, 1450, 2.5),
    (1.40, "G", (-1700, 100, -5300), (0, 950, 0), -0.02, 4500, 2.0),
    (2.70, "G", (500, -250, -3700), (100, 950, 0), -0.10, 3300, 2.0),
    (3.90, "G", (2000, -650, -3300), (150, 850, 0), -0.14, 3200, 2.0),
    (5.30, "G", (650, -3500, -7200), (-100, 0, -600), -0.24, 5800, 2.4),
    (6.40, "G", (540, -3330, -5900), (-180, 0, -800), -0.29, 5600, 2.4),
    (7.80, "G", (420, -2950, -5000), (-200, 0, -800), -0.33, 5000, 2.4),
    # ---- the dive: the level falls from the galaxy to the star system (7.8 -> 11.0)
    (11.0, "S", (-900, -1250, -3900), (0, 0, 0), -0.30, 4200, 1.8),
    (12.6, "S", (-380, -760, -2150), (0, 30, 0), -0.18, 2300, 1.8),
    (13.6, "S", (-250, -600, -1800), (0, 0, 0), -0.12, 1900, 1.8),
    (14.4, "S", (-200, -500, -1150), (0, 0, 0), -0.08, 1270, 2.0),
    (15.1, "S", (85, -350, -435), (190, -90, -120), 0.02, 260, 2.4),
    (15.9, "S", (330, -520, -1150), (0, -120, 0), 0.04, 1200, 2.0),
    (16.5, "S", (760, -260, -1000), (170, -220, 0), 0.04, 700, 2.2),
    # ---- out along the solar wind: the level falls from the star system to the planet (16.5 -> 19.4)
    (19.4, "P", (-800, -450, -2200), (0, 0, 0), -0.06, 2350, 1.8),
    (21.0, "P", (-1250, -250, -1900), (0, 0, 0), -0.10, 2250, 1.8),
    (22.6, "P", (-1700, -700, -2300), (100, 0, 0), -0.12, 2900, 1.8),
    (24.0, "P", (-1300, -1100, -1700), (0, -200, 0), -0.10, 2000, 2.0),
    (25.5, "P", (-500, -1050, -1050), (0, -350, 0), -0.04, 1100, 2.0),
    (27.2, "P", (-1500, -700, -1700), (0, 0, 0), 0.02, 2300, 2.0),
    (28.4, "P", (800, -300, -900), (0, -100, 0), 0.04, 1900, 2.0),       # round the limb, the sun kept behind it
    (29.6, "P", (1375, -380, 458), (0, -80, 0), 0.0, 1450, 2.0),
    (30.8, "P", (1375, -662, 458), (0, -80, 0), 0.0, 1450, 2.0),
    (31.6, "P", (1050, -480, 1500), (60, -60, 90), 0.02, 1750, 2.0),
    (32.8, "P", (870, -400, 1260), (140, -90, 200), 0.03, 1450, 2.0),
    (34.0, "P", (800, -520, 1180), (250, -150, 350), 0.02, 1350, 2.2),
    (35.2, "P", (760, -560, 1120), (330, -250, 480), -0.02, 1250, 2.2),
    (36.0, "P", (900, -700, 1300), (150, -150, 300), -0.03, 1600, 2.0),
    # ---- the return: back up through the levels (36.0 -> 38.4) and home to the caret's pose
    (37.3, "S", (5700, -4400, 8250), (0, 0, 0), -0.02, 11000, 2.0),      # straight back the way it is looking
    (38.9, "G", (-3500, -17000, -12500), (0, 0, 0), 0.0, 22000, 2.0),   # swinging over the galaxy as we leave it     # the whole galaxy, from above
    (39.4, "G", (-500, -2800, -3600), (0, 0, 0), 0.0, 4600, 2.5),          # in to the point of light ...
    (39.75, "G", (0, 0, -1600), (0, 0, 0), 0.0, 1600, 2.5),
    (40.0, "G", (0, 0, -1600), (0, 0, 0), 0.0, 1600, 2.5),
]
DIVE, WIND, RETURN = (7.8, 11.0), (16.5, 19.4), (36.0, 38.9)


def level(t):
    """how deep the camera is, as a smootherstep between the levels: never a jump in scale"""
    LS, LP = LEVEL["S"], LEVEL["P"]
    return (LS * F.sss((t - DIVE[0]) / (DIVE[1] - DIVE[0])) + (LP - LS) * F.sss((t - WIND[0]) / (WIND[1] - WIND[0]))
            - LP * F.sss((t - RETURN[0]) / (RETURN[1] - RETURN[0])))


def centre(t):
    """the centre of attention: galaxy centre -> knot -> planet on the way down, and back on the way up.  It moves on
    its own smootherstep clock, early in each dive while the camera is still far from it, so the fall always aims at
    what it is falling into.  (The view direction depends only on aim - offset, so moving the centre never turns it.)"""
    w1 = F.sss((t - 7.8) / 2.0) * (1 - F.sss((t - 37.2) / 1.8))         # (each shift spread over its whole flight,
    w2 = F.sss((t - 16.5) / 2.6) * (1 - F.sss((t - 36.2) / 1.4))         # so the camera never slides sideways fast)
    return CO.K() * w1 * (1 - w2) + CO.P2G(np.zeros(3)) * w2


@functools.lru_cache(maxsize=None)
def splines():
    ts = np.array([k[0] for k in KEYS])
    col = lambda j: np.array([np.atleast_1d(np.asarray(k[j], float)) for k in KEYS])
    cs = lambda y: CubicSpline(ts, y, bc_type="clamped", axis=0)
    off = col(2); dist = np.linalg.norm(off, axis=1)
    # the offset is splined as a log-distance and a direction: a pull-back by a factor of ten is then as smooth as a
    # drift, and the spline cannot dip toward the subject before it (no overshoot, no reversal)
    return dict(logd=cs(np.log(dist)), dir=cs(off / dist[:, None]), aim=cs(col(3)), roll=cs(col(4)[:, 0]),
                focus=cs(np.log(col(5)[:, 0])), ap=cs(col(6)[:, 0]))


def offset(t):
    sp = splines(); d = sp["dir"](t); d = d / np.linalg.norm(d)
    return d * np.exp(sp["logd"](t))


def path(t):
    """(pos, target, roll, focus, aperture, scale) of the camera at film time t, all in G"""
    sp = splines(); lv = float(level(t)); sc = np.exp(-lv); c = centre(t)
    return (c + offset(t) * sc, c + sp["aim"](t) * sc, float(sp["roll"](t)), float(np.exp(sp["focus"](t))) * sc,
            float(sp["ap"](t)), sc)


def scale_of(frame):
    return float(np.exp(-LEVEL[frame]))


def camera(t):
    pos, tgt, roll, foc, ap, sc = path(t)
    tau = t - 0.6
    if 0 < tau < 1.5:                                                     # the blast reaches the lens: a shudder
        k = np.exp(-tau / 0.18) * 14.0 * F.ss(tau, 0, 0.03)
        pos = pos + k * np.array([np.sin(91 * tau), np.sin(73 * tau + 1.0), 0.3 * np.sin(57 * tau)])
    for t0, amp, fr in ((13.55, 2.2, "S"), (22.35, 14.0, "P")):            # ignition and the giant impact
        tau = t - t0
        if 0 < tau < 1.2:
            k = np.exp(-tau / 0.25) * amp * scale_of(fr) / CO.SIG_S * F.ss(tau, 0, 0.15)
            pos = pos + k * CO.SIG_S * np.array([np.sin(83 * tau), np.sin(67 * tau + 2.0), 0.0])
    return Camera(pos=pos, target=tgt, roll=roll, focal=FOCAL, focus=foc, aperture=ap, near=25.0 * sc)
