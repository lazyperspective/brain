"""lens.py -- the one camera of SOURCE II: ORIGIN.  Forty seconds, no cuts.

The move is a chain of key poses, each written in the frame it is looking at (G, S or P, see cosmos.py), joined by
Catmull-Rom curves.  Between frames the camera dives: the distance to what it is diving toward shrinks geometrically,
so a fall from the scale of a galaxy to the scale of a star takes three seconds and feels like one confident push.
Focus and aperture are keyed with the pose; the scene may pull focus on top (the readable lines).
"""
import numpy as np
from .engine import fields as F
from .engine.state import Camera
from . import cosmos as CO

FOCAL = 1500.0

# (t, frame, position, target, roll, focus distance, aperture)
KEYS = [
    (0.00, "G", (0, 0, -1600), (0, 0, 0), 0.00, 1600, 2.5),
    (0.60, "G", (0, 0, -1450), (0, 0, 0), 0.00, 1450, 2.5),
    (1.40, "G", (-1700, 100, -5300), (0, 950, 0), -0.02, 4500, 2.0),
    (2.70, "G", (500, -250, -3700), (100, 950, 0), -0.10, 3300, 2.0),
    (3.90, "G", (2000, -650, -3300), (150, 850, 0), -0.14, 3200, 2.0),
    (5.30, "G", (650, -3500, -7200), (-100, 0, -600), -0.24, 5800, 2.4),
    (6.40, "G", (540, -3330, -5900), (-180, 0, -800), -0.29, 5600, 2.4),
    (7.80, "G", (420, -2950, -5000), (-200, 0, -800), -0.33, 5000, 2.4),
    # ---- the dive (7.8 -> 11.0) is computed, not keyed
    (11.0, "S", (-900, -1250, -3900), (0, 0, 0), -0.30, 4200, 1.8),
    (12.6, "S", (-380, -760, -2150), (0, 30, 0), -0.18, 2300, 1.8),
    (13.6, "S", (-250, -600, -1800), (0, 0, 0), -0.12, 1900, 1.8),
    (14.4, "S", (-200, -500, -1150), (0, 0, 0), -0.08, 1270, 2.0),
    (15.1, "S", (85, -350, -435), (260, -110, -300), 0.02, 200, 2.4),
    (15.9, "S", (330, -520, -1150), (0, -120, 0), 0.04, 1200, 2.0),
    (16.5, "S", (760, -260, -1000), (170, -220, 0), 0.04, 700, 2.2),
    # ---- out along the solar wind to the planet (16.5 -> 19.4) is computed
    (19.4, "P", (-800, -450, -2200), (0, 0, 0), -0.06, 2350, 1.8),
    (21.0, "P", (-1250, -250, -1900), (0, 0, 0), -0.10, 2250, 1.8),
    (22.6, "P", (-1700, -700, -2300), (100, 0, 0), -0.12, 2900, 1.8),
    (24.0, "P", (-1300, -1100, -1700), (0, -200, 0), -0.10, 2000, 2.0),
    (25.5, "P", (-500, -1050, -1050), (0, -350, 0), -0.04, 1100, 2.0),
    (27.2, "P", (-1500, -700, -1700), (0, 0, 0), 0.02, 2300, 2.0),
    (28.3, "P", (-300, -1750, -1100), (0, -100, 0), 0.06, 2000, 2.0),
    (29.4, "P", (1375, -422, 458), (0, -80, 0), 0.0, 1450, 2.0),
    (30.6, "P", (1375, -662, 458), (0, -80, 0), 0.0, 1450, 2.0),
    (31.6, "P", (1050, -480, 1500), (60, -60, 90), 0.02, 1750, 2.0),
    (32.8, "P", (870, -400, 1260), (140, -90, 200), 0.03, 1450, 2.0),
    (34.0, "P", (800, -520, 1180), (250, -150, 350), 0.02, 1350, 2.2),
    (35.2, "P", (760, -560, 1120), (330, -250, 480), -0.02, 1250, 2.2),
    (36.0, "P", (900, -700, 1300), (0, 0, 0), -0.04, 1700, 2.0),
    # ---- the return (36 -> 40) is computed
]
DIVE = (7.8, 11.0)
WIND = (16.5, 19.4)
RETURN = (36.0, 40.0)


def to_G(frame, p):
    p = np.asarray(p, float)
    return p if frame == "G" else CO.S2G(p) if frame == "S" else CO.P2G(p)


def scale_of(frame):
    return 1.0 if frame == "G" else CO.SIG_S if frame == "S" else CO.SIG_S * CO.SIG_P


def _keys(frame):
    return [k for k in KEYS if k[1] == frame]


def _cr(t, ks, j):
    """Catmull-Rom through key values ks[*][j]"""
    ts = np.array([k[0] for k in ks]); vs = np.array([np.atleast_1d(np.asarray(k[j], float)) for k in ks])
    if len(ks) == 1: return vs[0]
    i = int(np.clip(np.searchsorted(ts, t, side="right") - 1, 0, len(ts) - 2))
    t0, t1 = ts[i], ts[i + 1]; u = np.clip((t - t0) / (t1 - t0), 0, 1)
    sl = lambda k: np.zeros_like(vs[0]) if k in (0, len(ts) - 1) else (vs[k + 1] - vs[k - 1]) / (ts[k + 1] - ts[k - 1])
    m0, m1 = sl(i) * (t1 - t0), sl(i + 1) * (t1 - t0)
    h = (2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2)
    return h[0] * vs[i] + h[1] * m0 + h[2] * vs[i + 1] + h[3] * m1


def keyed(t, frame):
    """(pos, target, roll, focus, aperture, scale) in G, from the keys of one frame"""
    ks = _keys(frame); s = scale_of(frame)
    pos, tgt = to_G(frame, _cr(t, ks, 2)), to_G(frame, _cr(t, ks, 3))
    roll, foc, ap = (float(_cr(t, ks, j)[0]) for j in (4, 5, 6))
    return pos, tgt, roll, foc * s, ap, s


def _dive(t, a, b, fa, fb, centre):
    """a geometric fall from the last pose of frame fa to the first pose of frame fb, toward `centre` (G)"""
    P0, T0, r0, f0, ap0, s0 = keyed(a, fa); P1, T1, r1, f1, ap1, s1 = keyed(b, fb)
    u = float(F.sss((t - a) / (b - a)))
    d0, d1 = np.linalg.norm(P0 - centre), np.linalg.norm(P1 - centre)
    lam = d0 * (d1 / d0) ** u
    v0, v1 = (P0 - centre) / d0, (P1 - centre) / d1
    v = v0 * (1 - u) + v1 * u; v /= np.linalg.norm(v)
    pos = centre + v * lam
    o0, o1 = (T0 - centre) / d0, (T1 - centre) / d1                      # the aim, as a fraction of the distance
    tgt = centre + (o0 * (1 - u) + o1 * u) * lam
    sc = s0 * (s1 / s0) ** u
    return pos, tgt, r0 * (1 - u) + r1 * u, lam * ((f0 / d0) * (1 - u) + (f1 / d1) * u), ap0 * (1 - u) + ap1 * u, sc


def path(t):
    """(pos, target, roll, focus, aperture, scale) of the camera at film time t, all in G"""
    if t <= DIVE[0]: return keyed(t, "G")
    if t < DIVE[1]: return _dive(t, *DIVE, "G", "S", CO.K())
    if t <= WIND[0]: return keyed(t, "S")
    if t < WIND[1]: return _dive(t, *WIND, "S", "P", CO.P2G(np.zeros(3)))
    if t <= RETURN[0]: return keyed(t, "P")
    return ret(t)


def ret(t):
    """the return: pulled back faster and faster, planet, sun, galaxy, a point of light; then the frame-0 pose"""
    P0, T0, r0, f0, ap0, s0 = keyed(RETURN[0], "P")
    far = np.array([0.0, -16000.0, -19000.0])                              # the whole galaxy, a long way off, from above
    u = float(F.ss(t, 36.0, 38.7) ** 1.6)
    d0 = np.linalg.norm(P0 - CO.K()); d1 = np.linalg.norm(far)
    lam = d0 * (d1 / d0) ** u
    v0 = (P0 - CO.K()) / d0; v1 = far / d1
    cen = CO.K() * (1 - F.ss(u, 0.25, 0.9))                               # the centre of attention drifts home
    v = v0 * (1 - u) + v1 * u; v /= np.linalg.norm(v)
    pos = cen + v * lam; tgt = cen + (T0 - P0) / np.linalg.norm(T0 - P0) * 1e-3 * lam * (1 - u)
    roll = r0 * (1 - u); sc = s0 ** (1 - u)
    w = float(F.sss((t - 38.7) / 1.0))                                    # ... and the frame-0 pose
    pos = pos * (1 - w) + np.array([0.0, 0.0, -1600.0]) * w; tgt = tgt * (1 - w)
    foc = np.linalg.norm(pos - tgt) * (1 - w) + 1600 * w
    return pos, tgt, roll * (1 - w), foc, 2.5, sc * (1 - w) + w


def camera(t):
    pos, tgt, roll, foc, ap, sc = path(t)
    tau = t - 0.6
    if 0 < tau < 1.5:                                                     # the blast reaches the lens: a shudder
        k = np.exp(-tau / 0.18) * 14.0
        pos = pos + k * np.array([np.sin(91 * tau), np.sin(73 * tau + 1.0), 0.3 * np.sin(57 * tau)])
    for t0, amp, fr in ((13.55, 2.2, "S"), (22.35, 40.0, "P")):            # ignition and the giant impact
        tau = t - t0
        if 0 < tau < 1.2:
            k = np.exp(-tau / 0.2) * amp * scale_of(fr) / CO.SIG_S
            pos = pos + k * CO.SIG_S * np.array([np.sin(83 * tau), np.sin(67 * tau + 2.0), 0.0])
    if np.linalg.norm(tgt - pos) < 1e-12: tgt = pos + np.array([0, 0, 1e-3 * sc])
    return Camera(pos=pos, target=tgt, roll=roll, focal=FOCAL, focus=foc, aperture=ap, near=25.0 * sc)
