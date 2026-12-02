"""scenes/deep.py -- 2.5 to 10.5 s, THE DEEP.

The weightless lines of code rain down onto the page they came from, and the page becomes the sea.  Every third line
lands and stays: those are the surface, a sheet of rippling code we sink beneath and then see from below, its caustics
heavier, warmer glyphs.  Every other line falls straight through it and goes on sinking, still a line, and the rain
gathers itself into the life of the deep:

  2.5   B1: the lines begin to rain; the camera follows them down and through the surface
  3.5   the swell forms overhead; shafts of sunlight are slanting columns of code sinking through the water
  4.5   whale call: the humpback has condensed out of the falling code and glides in from the blue
  5.5   a manta banks through the foreground (a short call at 5.7: the whale sculls its long white fins)
  6.5   whale call: it lunges through the bait ball, a school of single-glyph fish that parts around it and closes
  7.5   the camera pushes into the whale's eye until the iris is ring after ring of legible code
  8.5   whale call: pull out; the whale lifts its head to the light and drives for the surface
  10.0  the breach: it bursts through the sheet of code, and everything in the sea comes up with it as spray;
        B2 (10.5) is that moment in the air, published as final_form(t) and continued by the menagerie

World: the page is the sea's surface (z = 0); +z is depth.  Underwater the camera looks along -y with +z down.
"""
import functools
import numpy as np
from .. import boundaries as B
from ..engine import style as S, fields as F, shapes
from ..engine.state import Camera, Look
from . import deep_whale as WH

T0, T1 = 2.5, 10.5
CALLS = (4.5, 5.7, 6.5, 8.5)                      # the four whale calls in the score
SUN = np.array([0.30, 0.20, 1.0]) / np.linalg.norm([0.30, 0.20, 1.0])   # the direction sunlight travels (down)
TO_SUN = -SUN
G = 2600.0                                        # the rain falls with this gravity, px/s^2


def k_(n):
    """this scene's random streams (agent A uses 1000 and up)"""
    return 1000 + n


# ================================================================================================================
# the cast: who becomes what.  Computed once; nothing here depends on t.
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def cast():
    m = B.mat(); n = m.n
    a = B.B1(T0)
    surf = (m.row % 3 == 0)                                        # every third line of the page is the surface
    used = surf.copy()
    start = 0.62                                                   # the whale's own code is the whale, when it is
    for i, f in enumerate(m.files):                                # in the material
        if f.endswith("deep_whale.py") and (m.file == i).any():
            start = float(np.nonzero(m.file == i)[0][0]) / n
    sk = WH.skin(start, used.tobytes()); WH.set_skin(sk)
    used[sk.ids] = True
    al = shapes.Allocator(m, (start + 0.5) % 1.0); al.used = used.copy()
    bait = al.take(al.peek()[:3200])
    msl = manta_fill(al.peek()); manta = al.take(msl.ids)
    rays = al.take(al.peek()[:RAY_N])
    rest = al.rest()
    role = np.zeros(n, np.int8)                                    # 0 plankton, 1 surface, 2 whale, 3 bait, 4 manta, 5 rays
    role[surf] = 1; role[sk.ids] = 2; role[bait] = 3; role[manta] = 4; role[rays] = 5
    # the rain: each line falls at its own moment and stays a line
    key = m.file.astype(np.int64) * 100000 + m.line
    _, line_id = np.unique(key, return_inverse=True)
    rl = np.random.default_rng(1001).random(line_id.max() + 1)[line_id]
    z0 = -a.pos[:, 2].astype(np.float64)                          # height above the page at B1
    tau = T0 + 0.03 + 0.40 * rl + 0.025 * F.rand(m, k_(1))
    fall = np.sqrt(2 * np.maximum(z0, 20) / G)                    # time to reach the page from rest
    return dict(role=role, skin=sk, bait=bait, manta=manta, msl=msl, rays=rays, rest=rest, surf=np.nonzero(surf)[0],
                tau=tau, fall=fall, z0=z0, line_rand=rl)


# ================================================================================================================
# the sea's surface: the page itself, every third line, rolling
# ================================================================================================================
SWELL = [(1 / 520.0, 0.30, 1.0, 1.10, 34.0), (1 / 330.0, -0.55, 0.85, 1.55, 18.0), (1 / 190.0, 1.2, 0.5, 2.2, 9.0),
         (1 / 105.0, 2.4, -0.3, 3.1, 4.0)]


def swell_amp(t):
    return 0.15 + 0.85 * float(F.sss((t - 3.0) / 0.8))           # the swell forms on the beat at 3.5


def surface_height(x, y, t):
    """height of the sea surface above z = 0 (px, positive up)"""
    h = np.zeros(np.shape(x))
    for kk, ax, ay, om, A in SWELL:
        d = np.array([ax, ay]); d = d / np.linalg.norm(d)
        h += A * np.sin(kk * (d[0] * x + d[1] * y) - om * t)
    return h * swell_amp(t)


def caustic(x, y, t):
    """the caustic network: thin bright ridges of slowly moving noise, sunlight focused by the swell"""
    p = np.stack([x, y, np.zeros_like(x)], -1)
    n1 = F.noise(p, t, scale=230.0, speed=0.5, seed=1011); n2 = F.noise(p * 1.9, t, scale=230.0, speed=0.75, seed=1012)
    r = np.maximum(1 - np.abs(n1) * 2.4, 0) ** 3 + 0.6 * np.maximum(1 - np.abs(n2) * 2.8, 0) ** 3
    return np.clip(r, 0, 1.4)


# ================================================================================================================
# god rays: slanting columns of light, made visible by fragments of code sinking through them
# ================================================================================================================
RAYS = np.array([[-3300, -1500, 120], [-2700, -500, 150], [-2300, -1900, 100], [-1700, -900, 170], [-1200, 100, 110],
                 [-700, -1300, 160], [-200, -400, 120], [300, -1000, 140], [800, 0, 100], [-1000, -2300, 190],
                 [1300, -500, 120], [-2900, 400, 90]], float)
RAY_N, RAY_LEN, STREAK = 4800, 2600.0, 9


@functools.lru_cache(maxsize=1)
def _ray_consts():
    c = cast(); ids = c["rays"]; n = len(ids)
    j = np.arange(n); g = j // STREAK; pos_in = j % STREAK            # glyphs travel in short streaks of code
    ng = g.max() + 1; rng = np.random.default_rng(1020)
    ray = rng.integers(0, len(RAYS), ng)[g]
    lat = rng.normal(size=ng)[g] * 0.5; dep = rng.normal(size=ng)[g] * 0.5
    l0 = rng.random(ng)[g] * RAY_LEN; speed = (110 + 90 * rng.random(ng))[g]
    return ray, lat, dep, l0, speed, pos_in


def ray_field(P, t):
    """how strongly each point is lit by the shafts (0..~1.5): Gaussian columns along SUN, fading with depth"""
    out = np.zeros(len(P))
    for k, (x, y, w) in enumerate(RAYS):
        o = np.array([x + 60 * np.sin(0.35 * t + k * 1.7), y, 0.0])
        d = P - o; along = d @ SUN; perp = np.linalg.norm(d - along[:, None] * SUN[None], axis=1)
        shim = 0.6 + 0.4 * np.sin(1.1 * t + k * 2.1) * np.sin(0.63 * t + k)
        out += np.exp(-(perp / w) ** 2) * np.exp(-np.maximum(along, 0) / 2200.0) * (along > -50) * shim
    return out


def rays_state(t):
    ray, lat, dep, l0, speed, pos_in = _ray_consts()
    R = RAYS[ray]; w = R[:, 2]
    o = np.stack([R[:, 0] + 60 * np.sin(0.35 * t + ray * 1.7), R[:, 1], np.zeros(len(ray))], -1)
    side = np.cross(SUN, [0.0, 1.0, 0.0]); side /= np.linalg.norm(side); fwd = np.cross(side, SUN)
    l = (l0 + speed * (t - T0) + pos_in * S.CW * 1.6) % RAY_LEN
    P = o + l[:, None] * SUN + (lat * w)[:, None] * side + (dep * w)[:, None] * fwd
    shim = 0.6 + 0.4 * np.sin(1.1 * t + ray * 2.1) * np.sin(0.63 * t + ray)
    fade = F.ss(l, 0, 200) * np.exp(-l / 2200.0) * (1 - F.ss(l, RAY_LEN * 0.8, RAY_LEN))
    core = np.exp(-(lat ** 2 + dep ** 2))
    return P, fade * shim * (0.35 + 0.65 * core)


# ================================================================================================================
# the manta: a typeset outline, flapping and banking
# ================================================================================================================
MANTA_SPAN = 900.0


def manta_sdf(x, y):
    """top view: x lateral, y toward the head; in px"""
    h = MANTA_SPAN / 2; u = np.abs(x) / h; v = y / h
    le = 0.40 - 0.45 * u ** 1.25
    te = -0.33 + 0.27 * u ** 2.0
    wing = np.maximum(np.maximum(v - le, te - v), u - 1.0) * h
    body = F.sd_ellipse(x, y, 0, -0.04 * h, 0.17 * h, 0.44 * h)
    d = np.minimum(wing, body)
    for sg in (-1, 1):                                                   # cephalic lobes, the "horns"
        d = np.minimum(d, F.sd_segment(x, y, sg * 0.12 * h, 0.36 * h, sg * 0.10 * h, 0.58 * h, 0.035 * h, 0.022 * h))
    d = np.minimum(d, F.sd_segment(x, y, 0, -0.45 * h, 0, -1.05 * h, 0.022 * h, 0.010 * h))   # the whip of a tail
    return d


def manta_fill(ids):
    h = MANTA_SPAN / 2
    return shapes.fill(B.mat(), ids, lambda x, y: manta_sdf(x, -y), (-h, -0.62 * h, h, 1.08 * h), scale=1.1, gap=0.3)


@functools.lru_cache(maxsize=1)
def manta_keys():
    """the manta crosses the foreground right to left, between the camera and the whale, below the line of sight"""
    rows = []
    for t, side, fwd, drop in ((3.6, 5200, 1700, 650), (4.6, 2700, 1500, 560), (5.5, 100, 1350, 500), (6.3, -1700, 1350, 520),
                               (7.6, -4600, 1500, 650)):
        c = rig_camera(t); R = c.basis()
        rows.append([t, *(np.asarray(c.pos) + R[0] * side + R[2] * fwd + np.array([0, 0, drop]))])
    return np.array(rows)


def manta_state(t, cam):
    c = cast(); msl = c["msl"]; x, y = msl.x, -msl.y; sdv = manta_sdf(x, y); h = MANTA_SPAN / 2
    u = np.abs(x) / h
    flap = 0.40 * np.sin(2 * np.pi * 0.8 * t - 1.6 * u) * u ** 1.6 * h
    p0 = _catmull(manta_keys(), t)[0]; p1 = _catmull(manta_keys(), t + 0.05)[0]
    fwd = (p1 - p0); fwd /= max(np.linalg.norm(fwd), 1e-6)
    up = np.array([0.0, 0.0, -1.0]); right = np.cross(fwd, up); right /= np.linalg.norm(right); up = np.cross(right, fwd)
    bank = -(0.25 + 0.75 * np.sin(np.pi * F.clamp01((t - 4.5) / 2.0)))          # rolls its belly toward us
    cb, sb = np.cos(bank), np.sin(bank); right, up = right * cb + up * sb, up * cb - right * sb
    P = p0[None] + x[:, None] * right[None] + y[:, None] * fwd[None] + flap[:, None] * up[None]
    V = np.asarray(cam.pos, float)[None] - P
    below = F.ss(-(V * up[None]).sum(1), -30, 30)                            # 1 when we see its belly
    spots = F.ss(F.noise(np.stack([x, y, 0 * x], -1), 0, scale=12.0, seed=k_(20)), 0.75, 0.82) * (np.abs(y) < 0.3 * h)
    margin = F.ss(sdv, -38, -6) * F.ss(u, 0.35, 0.6)                          # dark trailing margins of the wings
    gills = (np.abs(x) > 0.07 * h) & (np.abs(x) < 0.16 * h) & (np.abs(np.sin((y - 0.05 * h) / (0.035 * h) * np.pi)) > 0.85) \
        & (y > -0.05 * h) & (y < 0.18 * h)
    belly = np.array([0.90, 0.94, 0.99]) * ((1 - 0.7 * margin) * (1 - 0.55 * spots) * (1 - 0.6 * gills))[:, None]
    shoulder = np.exp(-((u - 0.33) / 0.14) ** 2 - ((y / h - 0.12) / 0.12) ** 2)
    back = S.DEEP["manta"] * 1.6 + np.array([0.75, 0.8, 0.85]) * (0.6 * shoulder)[:, None]
    col = belly * below[:, None] + back * (1 - below[:, None])
    col = col + np.array([0.45, 0.8, 0.9]) * (0.45 * F.ss(sdv, -16, -3))[:, None]
    ud = right if (cam.basis()[0] @ right) >= 0 else -right
    return P, np.broadcast_to(ud, P.shape), col


# ================================================================================================================
# the whale's swim: the snout's track through the water
# ================================================================================================================
def _rise_keys():
    """the run to the surface, integrated: the heading pitches up through a wide arc (a whale cannot fold its head
    up) to 64 degrees, while the speed builds to the breach; returns snout keys from 7.9 on, the breach time and place"""
    ts = np.arange(7.9, 12.0001, 0.01)
    th = np.radians(64.0) * F.ss((ts - 7.75) / 1.9)
    v = np.interp(ts, [7.9, 8.5, 9.2, 9.95, 10.5, 11.2, 12.0], [320, 380, 560, 1250, 1350, 700, 300])
    x = -800 + np.r_[0, np.cumsum((v * np.cos(th))[:-1] * 0.01)]
    z = 740 - np.r_[0, np.cumsum((v * np.sin(th))[:-1] * 0.01)]
    y = 0 + 220 * F.sss((ts - 7.9) / 2.2)
    keys = np.stack([ts, x, y, z], -1)[::10]
    tb = float(np.interp(0.0, -z, ts))
    return keys, tb, np.array([np.interp(tb, ts, x), np.interp(tb, ts, y), 0.0])


RISE, T_BREACH, BREACH = _rise_keys()
WK = np.vstack([np.array([  # t, x, y, z of the snout: in from the blue, through the bait ball, down to the eye
    [-1.0, -5600, -2800, 1300], [2.5, -4300, -2050, 1000], [4.0, -3000, -1250, 680], [4.5, -2600, -1000, 600],
    [5.5, -1900, -560, 500], [6.5, -1300, -250, 560], [7.0, -1150, -150, 640], [7.5, -960, -70, 700]], float), RISE])


def _catmull(ks, t):
    """uniform Catmull-Rom through keyframes ks (rows: time, values...) at times t; linear before the first key"""
    t = np.atleast_1d(np.asarray(t, float)); T = ks[:, 0]
    i = np.clip(np.searchsorted(T, t) - 1, 0, len(T) - 2)
    p0 = ks[np.maximum(i - 1, 0), 1:]; p1 = ks[i, 1:]; p2 = ks[i + 1, 1:]; p3 = ks[np.minimum(i + 2, len(T) - 1), 1:]
    t0 = T[np.maximum(i - 1, 0)]; t1 = T[i]; t2 = T[i + 1]; t3 = T[np.minimum(i + 2, len(T) - 1)]
    u = np.clip((t - t1) / (t2 - t1), 0, 1)[:, None]
    m1 = (p2 - p0) / np.maximum(t2 - t0, 1e-6)[:, None] * (t2 - t1)[:, None]
    m2 = (p3 - p1) / np.maximum(t3 - t1, 1e-6)[:, None] * (t2 - t1)[:, None]
    u2, u3 = u * u, u * u * u
    out = (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * m2
    before = t < T[0]
    if before.any(): out[before] = ks[0, 1:] + (t[before] - T[0])[:, None] * (ks[1, 1:] - ks[0, 1:]) / (T[1] - T[0])
    after = t > T[-1]
    if after.any(): out[after] = ks[-1, 1:] + (t[after] - T[-1])[:, None] * (ks[-1, 1:] - ks[-2, 1:]) / (T[-1] - T[-2])
    return out


def snout(t):
    return _catmull(WK, t)


@functools.lru_cache(maxsize=64)
def whale_pose(t):
    v = np.linalg.norm(snout(t + 0.05) - snout(t - 0.05), axis=-1)[0] / 0.1
    drive = float(F.ss(t, 8.45, 9.1))                                       # the run to the surface
    phase = 2 * np.pi * (0.40 * t + 0.75 * max(t - 8.6, 0) * drive)
    amp = WH.L * (0.026 + 0.026 * drive) * (1 + 0.45 * float(F.pulse(t, 4.5, 0.15, 0.9)))
    roll = 0.08 * np.sin(0.6 * t) - 0.22 * float(F.ss(t, 4.8, 5.8) * (1 - F.ss(t, 6.6, 7.4)))
    P, Fw, D, R = WH.spine_from_path(snout, t, max(v, 200), amp, phase, roll=roll, right_hint=(0.15, 1.0, 0.0))
    # pectorals: a slow scull, a big sweep on the short call at 5.7 and as it turns up at 8.5
    sw = (0.28 * np.sin(2 * np.pi * 0.33 * t) + 0.55 * float(F.pulse(t, 5.72, 0.22, 0.55))
          + 0.5 * float(F.pulse(t, 8.55, 0.25, 0.7)) - 0.35 * float(F.ss(t, 9.3, 9.8)))
    glide = float(F.ss(t, 6.9, 7.4) * (1 - F.ss(t, 8.5, 8.9)))               # held back along the body for the eye
    fwd = 0.22 * np.sin(2 * np.pi * 0.33 * t + 1.1) - 0.5 * float(F.ss(t, 9.2, 9.9)) - 0.75 * glide
    sw = sw * (1 - glide) - 0.25 * glide
    gape = float(F.ss(t, 6.1, 6.45) * (1 - F.ss(t, 6.75, 7.5)))
    fl = 0.50 * np.cos(phase - 5.2 * WH.S_END) * (0.7 + 0.5 * drive)
    iris = 0.35 * float(F.sss((t - 7.4) / 1.4)) + 0.12 * (t - 7.0)
    return WH.Pose(P, Fw, D, R, ((sw, fwd), (sw * 0.9, fwd)), fl, gape, t, iris)


# ================================================================================================================
# camera and light
# ================================================================================================================
CK = np.array([  # t, camera position xyz, target xyz: the dive, in world coordinates
    [2.50, 17, 1931, -1704, 228, 255, -96],
    [3.00, 150, 1760, -880, 300, 100, 250],
    [3.35, 250, 1600, -40, 150, -500, 500],
    [3.85, 100, 1450, 700, -500, -1500, 600],
    [4.40, -300, 1300, 850, -1200, -1500, 700],
    ], float)
# then a rig that rides with the whale: azimuth from its right flank toward its head, elevation below it, distance,
# the point along its body the camera looks at, and the focal length.  The rig takes over from the dive by 4.3.
RIG = np.array([  # t, az (deg), el (deg), dist, aim (x L), focal
    [3.80, 40, 14, 3300, 0.30, 1150], [4.50, 36, 18, 2400, 0.30, 1150], [5.50, 26, 24, 2000, 0.30, 1150],
    [6.20, 16, 20, 2100, 0.22, 1200], [6.55, 6, 14, 2000, 0.20, 1250], [7.00, 0, 6, 1500, 0.24, 1250],
    [8.60, -8, 10, 1300, 0.28, 1250], [9.10, -12, 20, 1700, 0.32, 1200], [9.60, -10, 20, 1900, 0.36, 1150],
    [10.50, -10, 20, 1900, 0.36, 1150]], float)
EYE_IN, EYE_OUT = 7.0, 8.5


def _eye_camera(t, pose):
    """alongside the head, square to the flank, pushing in until the iris fills the frame"""
    E, R, Fw, D = WH.eye_world(pose)
    d = float(np.interp(t, [7.0, 7.5, 7.95, 8.42, 8.75, 9.1], [1500, 850, 118, 96, 650, 1300]))
    if 7.5 <= t < 7.95:
        ease = float(F.sss((t - 7.5) / 0.45)); d = 850 * (1 - ease) + 118 * ease
    focal = float(np.interp(t, [7.4, 7.95, 8.45, 8.85], [1250, 3100, 3200, 1250]))
    off = R * d + D * (-0.12 * d) + Fw * (0.10 * d)
    return Camera(E + off, E, D, focal=focal, focus=float(np.linalg.norm(off)), aperture=3.5, near=12.0)


def rig_camera(t, pose=None):
    """the camera riding with the whale"""
    pose = pose or whale_pose(round(t, 5))
    k = _catmull(RIG, t)[0]
    az, el, dist, aim, focal = np.radians(k[0]), np.radians(k[1]), k[2], k[3], k[4]
    P, Fw, D, R = WH._interp_frames(pose, np.array([aim]))
    P, Fw, D, R = P[0], Fw[0], D[0], R[0]
    wb_ = float(0.32 * F.ss(t, 4.4, 5.0) * (1 - F.ss(t, 6.2, 6.6)))      # frame the school it is heading for
    P = P * (1 - wb_) + bait_center() * wb_
    up = np.array([0.0, 0.0, -1.0])                                    # keep the horizon level: use world vertical
    Fh = Fw - up * (Fw @ up); Fh /= max(np.linalg.norm(Fh), 1e-6); Rh = np.cross(up, Fh) * -1
    if Rh @ R < 0: Rh = -Rh
    off = dist * (np.cos(el) * (np.cos(az) * Rh + np.sin(az) * Fh) - np.sin(el) * up)
    return Camera(P + off, P, np.array([0.0, 0.0, 1.0]), focal=focal, focus=float(dist), aperture=3.0, near=30.0)


BK = np.array([  # t, camera xyz, target xyz: the rise and the breach, in world coordinates
    [8.90, -1863, 1500, 1500, -1413, 0, 1250],
    [9.30, -1363, 1650, 1350, -1013, 60, 1150],
    [9.60, -913, 1750, 750, -563, 150, 850],
    [9.85, -533, 1780, 40, -233, 200, 330],
    [10.15, -383, 1760, -250, -113, 210, -100],
    [10.50, -313, 1750, -330, 47, 215, -380],
    [11.50, -333, 1780, -420, 147, 220, -560]], float)


BAIM = np.array([[8.9, 0.40], [9.5, 0.28], [9.85, 0.12], [10.2, 0.22], [10.5, 0.30], [11.5, 0.34]])


def breach_camera(t, pose=None):
    pose = pose or whale_pose(round(t, 5))
    k = _catmull(BK, t)[0]
    P = WH._interp_frames(pose, np.array([float(np.interp(t, BAIM[:, 0], BAIM[:, 1]))]))[0][0]
    tgt = k[3:] * 0.35 + P * 0.65
    return Camera(k[:3], tgt, np.array([0.0, 0.0, 1.0]), focal=float(np.interp(t, [9.0, 10.0], [1150, 950])),
                  focus=float(np.linalg.norm(tgt - k[:3])), aperture=2.5, near=30.0)


def camera(t):
    pose = whale_pose(round(t, 5))
    k = _catmull(CK, min(t, 4.4))[0]
    cam = Camera(k[:3], k[3:], np.array([0.0, 0.0, 1.0]), focal=1250.0, focus=float(np.linalg.norm(k[3:] - k[:3])),
                 aperture=3.0, near=30.0)
    wr = float(F.sss((t - 3.7) / 0.8))
    if wr > 0: cam = cam.lerp(rig_camera(t, pose), wr)
    we = float(F.sss((t - EYE_IN) / 0.5) * (1 - F.sss((t - EYE_OUT) / 0.6)))
    if we > 0: cam = cam.lerp(_eye_camera(t, pose), we)
    wb = float(F.sss((t - 8.85) / 0.55))
    if wb > 0: cam = cam.lerp(breach_camera(t), wb)
    cam.aperture = cam.aperture * (1 - float(np.exp(-((t - 3.4) / 0.4) ** 2)))    # crisp as we break through the text
    if t < 3.4:
        w = float(F.sss((t - T0) / 0.9)); lc = B.lift_camera(t)
        cam = lc.lerp(cam, w); cam.down = lc.down * (1 - w) + np.array([0, 0, 1.0]) * w
        cam.aperture = cam.aperture * (1 - 0.7 * float(F.sss((t - T0) / 0.5)))       # the rain in sharp focus
    return cam


DUSK_TOP, DUSK_BOT = np.array([0.002, 0.004, 0.014]), np.array([0.008, 0.014, 0.040])   # night: the menagerie's sky too
DUSK_HORIZON = np.array([0.10, 0.11, 0.16])                       # a low moon's glow on the horizon


def look(t, cam):
    under = float(F.ss(cam.pos[2], -60, 60))                       # 1 when the camera is below the surface
    lk = Look(bg_top=np.array([0.045, 0.165, 0.215]), bg_bottom=np.array([0.004, 0.016, 0.030]),
              fog=np.array([0.025, 0.085, 0.115]), fog_density=1 / 2300.0, fog_start=600.0,
              bloom=0.65, bloom_threshold=0.48, bloom_radius=1.3, additive=0.2, occlusion=3.0, vignette=0.4)
    zen = np.asarray(cam.pos, float) - np.array([0, 0, max(cam.pos[2], 1) + 300.0])   # the surface's light overhead
    x, y, z, _ = cam.project(zen[None])
    glow = np.array([0.05, 0.16, 0.18])
    if z[0] > 0: lk.bg_glow = (float(np.clip(x[0], -300, 1380)), float(np.clip(y[0], -500, 1350)), 560.0, glow)
    else: lk.bg_glow = (540.0, -560.0, 560.0, glow * 0.6)
    if t < 4.0 and under < 1:                                      # still above, in the lead's light, but the water
        a = B.lift_look(t); a.bg_glow = (540.0, -560.0, 560.0, np.array([0.0, 0.0, 0.0]))   # glows up as the rain lands
        lk = a.lerp(lk, max(under, 0.75 * float(F.sss((t - T0) / 0.8))))
        lk.bloom = max(lk.bloom, 0.85 * float(F.sss((t - T0) / 0.5)) + lk.bloom * (1 - float(F.sss((t - T0) / 0.5))))
    elif under < 1:                                                # surfaced with the whale: night over the sea
        bx, by, bz, _ = cam.project((BREACH + np.array([0.0, -250.0, -650.0]))[None])   # the moon behind the breach
        a = Look(bg_top=DUSK_TOP, bg_bottom=DUSK_BOT, bg_glow=(float(np.clip(bx[0], 0, 1080)), float(np.clip(by[0], 0, 1350)), 520.0,
                                                           np.array([0.13, 0.16, 0.28])),
                 fog=np.array([0.012, 0.018, 0.045]), fog_density=1 / 3400.0, fog_start=1400.0, bloom=0.95, bloom_threshold=0.42,
                 bloom_radius=1.35, additive=0.25, occlusion=3.0, vignette=0.38)
        lk = a.lerp(lk, under)
    return lk, under


# ================================================================================================================
# the state
# ================================================================================================================
def state(t):
    m = B.mat(); c = cast(); n = m.n
    if t <= T0 + 1e-9: return B.B1(t)
    a = B.B1(t)
    cam = camera(t); lk, under = look(t, cam)
    st = a.copy(); st.camera = cam; st.look = lk; st.extra = None; st.rects = None
    role, tau, fall = c["role"], c["tau"], c["fall"]
    h = m.home.astype(np.float64)
    # ---- the rain: from the floating ribbons down onto the page, accelerating, each line as a line
    e = F.clamp01((t - tau) / fall) ** 2
    sh = surface_height(h[:, 0], h[:, 1], t)
    ze = F.sss(e)[:, None]
    pos = np.concatenate([a.pos[:, :2] * (1 - ze) + h[:, :2] * ze, (a.pos[:, 2] * (1 - e) - sh * e)[:, None]], 1)
    hit = tau + fall; landed = t >= hit
    surf = role == 1
    dl = np.maximum(t - (tau + fall), 0)                                  # a landed line shivers like water
    jig = 26 * np.exp(-dl / 0.22) * np.sin(2 * np.pi * dl / 0.30) * (1 + 0.5 * np.sin(h[:, 0] / 60.0))
    pos[surf & landed, 2] = (-sh - jig)[surf & landed]
    sink = ~surf & landed                                          # the rest fall through and sink, slowing
    vh = 2 * np.maximum(c["z0"], 20) / fall; ds = np.maximum(t - hit, 0)
    pos[sink, 2] = (-sh + vh * 0.3 * (1 - np.exp(-ds / 0.3)) + 90 * ds)[sink]
    splash = np.exp(-np.maximum(t - hit, 0) / 0.18) * landed
    col = a.color.astype(np.float64); br = a.bright.astype(np.float64); wt = a.weight.astype(np.float64)
    sc = a.scale.astype(np.float64); alpha = np.ones(n)
    # the rain pours: falling ribbons brighten and go luminous as they gather speed, and flash where they pierce the water
    pour = e * (1 - landed)
    col = col * (1 - 0.55 * pour[:, None]) + np.array([0.72, 0.95, 1.0]) * (0.55 * pour)[:, None]
    br = br + 1.3 * pour + 2.2 * splash
    wt = wt + 0.45 * pour + 0.4 * splash
    sc = sc * (1 + 0.25 * pour)
    # ---- the surface, from below: cyan lines, caustic ridges heavier and warmer, brightest overhead
    s_ = np.nonzero(surf)[0]
    cau = caustic(h[s_, 0], h[s_, 1], t)
    sw = F.ss(t - hit[s_], 0.0, 0.45)
    dz = max(cam.pos[2], 250.0)
    snell = np.exp(-(((h[s_, 0] - cam.pos[0]) ** 2 + (h[s_, 1] - cam.pos[1]) ** 2) / (2 * (dz * 1.3) ** 2)))
    far = np.clip(np.hypot(h[s_, 0] - cam.pos[0], h[s_, 1] - cam.pos[1]) / 3000.0, 0, 1)
    cc = np.clip(cau, 0, 1)[:, None]
    sc_col = ((S.DEEP["swell"] * 0.55 + S.DEEP["foam"] * 0.15 + m.syntax[s_] * 0.3) * (1 - cc)
              + (S.DEEP["sun"] * 0.8 + m.syntax[s_] * 0.2) * cc)
    edge = F.ss(h[s_, 1], -960, -700) * F.ss(-h[s_, 0], -2980, -2650) * F.ss(h[s_, 0], -2050, -1750)
    u_ = under
    s_br = (0.95 + 1.5 * cau * (0.5 + snell) + 1.1 * snell + 0.5 * far) * u_ + (1 - u_) * (1.15 + 1.4 * cau)   # glowing from above too
    s_wt = 0.30 + 0.65 * np.clip(cau, 0, 1) * (0.5 + 0.5 * snell) + 0.2 * snell
    col[s_] = col[s_] * (1 - sw[:, None]) + sc_col * sw[:, None]
    br[s_] = br[s_] * (1 - sw) + s_br * sw
    wt[s_] = wt[s_] * (1 - sw) + s_wt * sw
    sc[s_] = sc[s_] * (1 - sw) + (1.3 + 0.35 * u_) * sw
    alpha[s_] = 1 - sw * (1 - edge)
    # ---- the deep's inhabitants take over from the rain
    roll = np.zeros(n)
    inhabit(t, c, cam, pos, col, br, wt, sc, roll, alpha, hit)
    breach(t, c, cam, pos, col, br, wt, sc, alpha)
    # ---- water: whatever is on the far side of the surface from the camera fades; the sea is not glass
    zs = -surface_height(pos[:, 0], pos[:, 1], t)
    beyond = (zs - pos[:, 2]) if under > 0.5 else (pos[:, 2] - zs)
    alpha = alpha * np.exp(-np.maximum(beyond, 0) / (260.0 if under > 0.5 else 380.0))
    dcam = np.linalg.norm(pos - np.asarray(cam.pos)[None], axis=1)
    near = float(np.exp(-((t - 3.45) / 0.5) ** 2)) * (t < 4.5)            # only while we pass through the rain
    alpha = alpha * (1 - near * (1 - F.ss(dcam, 280.0, 1100.0)))          # nothing smears across the lens
    st.pos = pos.astype(np.float32); st.color = np.clip(col, 0, 2).astype(np.float32)
    st.bright = br.astype(np.float32); st.weight = np.clip(wt, 0, 1).astype(np.float32); st.scale = sc.astype(np.float32)
    st.alpha = np.clip(alpha, 0, 1).astype(np.float32)
    # orientation: the rain keeps its ribbons' attitude and lies down flat on the water; the surface turns over as the
    # camera passes through it edge-on; creatures face the camera, their text turned along their bodies (roll)
    flip = under
    th = np.pi * flip
    u = np.zeros((n, 3)); u[:, 0] = 1; v = np.zeros((n, 3)); v[:, 1] = np.cos(th); v[:, 2] = np.sin(th)
    wu = F.sss(F.clamp01((t - tau) / (fall + 0.2)))[:, None]
    uu = a.u * (1 - wu) + u * wu; vv = a.v * (1 - wu) + v * wu
    nb = ~surf
    bb = float(F.ss(t, T0 + 0.2, T0 + 1.3)); R_ = cam.basis()
    uu[nb] = uu[nb] * (1 - bb) + R_[0] * bb; vv[nb] = vv[nb] * (1 - bb) + R_[1] * bb
    st.u = (uu / np.linalg.norm(uu, axis=1, keepdims=True)).astype(np.float32)
    st.v = (vv / np.linalg.norm(vv, axis=1, keepdims=True)).astype(np.float32)
    st.roll = (roll * bb).astype(np.float32)
    return st


def _screen_roll(cam, P, dirv):
    x, y, z, _ = cam.project(P); x2, y2, _, _ = cam.project(P + np.broadcast_to(dirv, np.shape(P)) * 4.0)
    return np.arctan2(y2 - y, x2 - x)


def _take(sel, w, pos, col, br, wt, sc, P, C, Bv, Wv, Sv):
    """blend the glyphs `sel` from the rain toward their role by per-glyph weight w"""
    w2 = w[:, None]
    pos[sel] = pos[sel] * (1 - w2) + P * w2; col[sel] = col[sel] * (1 - w2) + C * w2
    br[sel] = br[sel] * (1 - w) + Bv * w; wt[sel] = wt[sel] * (1 - w) + Wv * w; sc[sel] = sc[sel] * (1 - w) + Sv * w


def inhabit(t, c, cam, pos, col, br, wt, sc, roll, alpha, hit):
    m = B.mat()
    # ---- the whale condenses out of the sinking lines, head first, by the first call
    sk = c["skin"]; wid = sk.ids
    pose = whale_pose(round(t, 5))
    P, nrm, udir = WH.place(pose)
    wc, wb, ww = WH.shade(pose, P, nrm, cam.pos, TO_SUN)
    sil = float(F.ss(t, 9.75, 10.15))                                     # out of the water: backlit by the moon
    if sil > 0:
        Vc = np.asarray(cam.pos)[None] - P; Vc /= np.linalg.norm(Vc, axis=1, keepdims=True)
        rimw = (1 - np.abs((nrm * Vc).sum(1))) ** 2
        wc = wc * (1 - 0.65 * sil) + np.array([0.80, 0.88, 1.0]) * (rimw * sil * 0.9)[:, None]
        wb = wb * (1 - 0.35 * sil) + 1.4 * rimw * sil
        ww = ww * (1 - 0.3 * sil) + 0.4 * rimw * sil
    lr = c["line_rand"][wid]
    order = np.clip(sk.s / WH.S_END, 0, 1) * 0.65 + 0.35 * lr
    order = np.where(sk.part >= 2, 0.45 + 0.4 * lr, order)
    tw = F.sss(F.clamp01((t - (3.55 + 0.45 * order)) / 0.5))
    src = pos[wid].copy()
    env = np.sin(np.pi * tw)[:, None]
    Pm = src * (1 - tw[:, None]) + P * tw[:, None] + env * 70 * F.curl(src * 0.5 + P * 0.5, t, scale=700, speed=0.4, seed=k_(4))
    _take(wid, tw, pos, col, br, wt, sc, P, wc, wb + 0.5 * env[:, 0], ww, sk.scale)
    pos[wid] = Pm
    roll[wid] = _screen_roll(cam, P, udir) * tw
    # ---- light shafts: fragments of code sinking through the sunlight
    rid = c["rays"]
    RP, lum = rays_state(t)
    tr = F.sss(F.clamp01((t - 3.45 - 0.5 * c["line_rand"][rid]) / 0.6))
    rc = S.DEEP["sun"] * 0.5 + S.DEEP["foam"] * 0.3 + m.syntax[rid] * 0.2
    Bv = 0.45 + 1.9 * lum; Wv = 0.15 + 0.8 * np.clip(lum, 0, 1); Av = np.clip(0.1 + 1.2 * lum, 0, 1)
    fs, FP, fglint = far_school(t)                                       # a third of them: a far school in the deep
    RP[fs] = FP; Bv[fs] = 1.05 + 1.6 * fglint; Wv[fs] = 0.45; Av[fs] = 0.95
    rc[fs] = np.array([0.70, 0.86, 0.95]) * 0.85 + m.syntax[rid[fs]] * 0.15
    rdir = np.broadcast_to(SUN, RP.shape).copy(); rdir[fs] = np.array([1.0, 0.0, 0.0])
    _take(rid, tr, pos, col, br, wt, sc, RP, rc, Bv, Wv, 1.45)
    alpha[rid] = alpha[rid] * (1 - tr) + Av * tr
    roll[rid] = _screen_roll(cam, RP, rdir) * tr
    # ---- the bait ball
    bid = c["bait"]
    BP, bvel, glint = bait_state(t, pose)
    tb = F.sss(F.clamp01((t - 3.6 - 0.5 * c["line_rand"][bid]) / 0.6))
    silver = np.array([0.78, 0.90, 0.97]) * 0.82 + m.syntax[bid] * 0.18
    lit = 0.65 + 0.5 * np.clip(ray_field(BP, t), 0, 1)
    _take(bid, tb, pos, col, br, wt, sc, BP, silver * lit[:, None], 0.85 + 1.5 * glint, 0.45 + 0.5 * glint, 0.95)
    roll[bid] = _screen_roll(cam, BP, bvel) * tb
    # ---- the manta
    mid_ = c["manta"]
    MP, mu, mcol = manta_state(t, cam)
    tm = np.full(len(mid_), float(F.sss((t - 3.4) / 0.9)))
    _take(mid_, tm, pos, col, br, wt, sc, MP, mcol, 0.85 + 0.6 * mcol.max(1), 0.3 + 0.65 * mcol.max(1), 1.1)
    roll[mid_] = _screen_roll(cam, MP, mu) * tm
    # ---- the rest: plankton and drifting motes, dark in the water and lit inside the shafts; some of it a far school
    rest = c["rest"]
    PP = plankton(t)
    tp = F.sss(F.clamp01((t - 3.5 - 0.6 * c["line_rand"][rest]) / 0.7))
    lum = np.clip(ray_field(PP, t), 0, 1.3)
    pc = S.DEEP["plankton"] * 0.5 + S.DEEP["sun"] * 0.3 + m.syntax[rest] * 0.2
    Bv = 0.45 + 1.6 * lum; Wv = 0.12 + 0.6 * lum; Av = np.clip(0.30 + 1.0 * lum, 0, 1)
    _take(rest, tp, pos, col, br, wt, sc, PP, pc, Bv, Wv, 0.9)
    alpha[rest] = alpha[rest] * (1 - tp) + Av * tp
    roll[rest] = _screen_roll(cam, PP, SUN) * tp


@functools.lru_cache(maxsize=1)
def _far_school_consts():
    """a second school, far off and deep below the whale's glide, so the dark lower water has life in it"""
    c = cast(); m = B.mat(); r = c["rays"]
    sel = np.nonzero(F.rand(m, k_(50))[r] < 0.34)[0]
    cam = rig_camera(5.2); R = cam.basis()
    centre = np.asarray(cam.pos) + R[2] * 2500 + R[1] * 950 + R[0] * 150
    rr = F.rand(m, k_(51))[r[sel]] ** 0.5; ph = F.TAU * F.rand(m, k_(52))[r[sel]]; hh = 2 * F.rand(m, k_(53))[r[sel]] - 1
    return sel, centre, rr, ph, hh


def far_school(t):
    sel, c, rr, ph, hh = _far_school_consts()
    th = ph + 0.9 * t
    rad = 520 * rr * (1 + 0.25 * np.sin(2 * th + t))
    P = c + np.stack([rad * np.cos(th) * 1.4, rad * np.sin(th), 260 * hh * (1 - 0.5 * rr)], -1)
    P = P + 60 * F.curl(P, t, scale=400, speed=0.4, seed=k_(54))
    return sel, P, np.clip(np.sin(th * 2 + 1.3 * t), 0, 1) ** 10


@functools.lru_cache(maxsize=1)
def _plankton_consts():
    c = cast(); m = B.mat(); r = c["rest"]
    u = np.stack([F.rand(m, k_(30))[r], F.rand(m, k_(31))[r], F.rand(m, k_(32))[r]], -1)
    lo, hi = np.array([-4200.0, -2600.0, 150.0]), np.array([1800.0, 1500.0, 2200.0])
    return lo + u * (hi - lo)


def plankton(t):
    P0 = _plankton_consts()
    return P0 + np.array([0, 0, 35.0]) * (t - T0) + 70 * F.curl(P0, t, scale=600, speed=0.25, seed=k_(33))


# ================================================================================================================
# the bait ball
# ================================================================================================================
BAIT_R = 230.0


def bait_center():
    """the school waits just ahead of where the whale's mouth will be on the second call"""
    return snout(6.42)[0] + np.array([0.0, 40.0, 30.0])


@functools.lru_cache(maxsize=1)
def _bait_consts():
    c = cast(); m = B.mat(); bid = c["bait"]
    r = F.rand(m, k_(10))[bid] ** (1 / 3); h = (2 * F.rand(m, k_(11))[bid] - 1)
    ph = F.TAU * F.rand(m, k_(12))[bid]
    om = (1.5 + 0.5 * F.rand(m, k_(13))[bid])
    tilt = 0.25 * F.rand_normal(m, k_(15))[bid]
    return r, h, ph, om, tilt


def bait_state(t, pose):
    """a school spinning about a vertical axis: every fish on its own orbit, shells sliding past each other.
    The whale's body pushes the fish aside, so the ball parts around it as it lunges through and closes behind."""
    r, h, ph, om, tilt = _bait_consts()
    c = bait_center() + np.array([50 * np.sin(0.5 * t), 30 * np.sin(0.7 * t), 35 * np.sin(0.4 * t)])
    th = ph + om * t * (1 + 0.6 * float(F.pulse(t, 6.4, 0.3, 0.8)))
    rad = BAIT_R * r * np.sqrt(np.clip(1 - h * h, 0.02, 1)) * (1 + 0.07 * np.sin(3 * th + 2 * t))
    P = np.stack([rad * np.cos(th), rad * np.sin(th), 0.8 * BAIT_R * h * r ** 0.3 + rad * tilt * np.sin(th)], -1)
    V = np.stack([-np.sin(th), np.cos(th), np.zeros_like(th)], -1)
    P = P + 18 * F.curl(P, t, scale=150, speed=0.6, seed=k_(16)) + c
    sp = pose.P[::5]
    d = np.linalg.norm(P[:, None, :] - sp[None], axis=2); j = np.argmin(d, axis=1); dm = d[np.arange(len(P)), j]
    away = P - sp[j]; away /= np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-6)
    clear = 0.125 * WH.L                                                   # the whale's girth plus a margin
    push = clear * np.log1p(np.exp((clear - dm) / clear * 4)) / 4 * 1.25    # soft: fish slide just clear of the body
    P = P + away * push[:, None]
    V = V + away * (push / 60.0)[:, None]
    glint = np.clip(np.sin(th * 2 + 1.7 * t), 0, 1) ** 12
    return P, V, glint


# ================================================================================================================
# the breach: the whale bursts out, and everything else in the sea comes up after it as spray
# ================================================================================================================
GRAV = 3000.0                                     # stylised: the splash falls back within a second


@functools.lru_cache(maxsize=1)
def _spray_consts():
    """the breach's water, as smooth fields rather than dice, so it moves in sheets and streams:
    the crown is the torn surface around the hole, thrown up in fingers that vary smoothly round the ring;
    the deep's glyphs (bait ball, manta) come up as jets, each jet a run of code in reading order"""
    m = B.mat(); c = cast(); role = c["role"]
    h = m.home.astype(np.float64)
    dsurf = np.hypot(h[:, 0] - BREACH[0], h[:, 1] - BREACH[1])
    crown = (role == 1) & (dsurf < 560)                                # the sheet around the breach is torn up
    deep = (role == 3) | (role == 4)                                   # the bait ball and the manta come up with it
    spray = crown | deep
    a_c = np.arctan2(h[:, 1] - BREACH[1], h[:, 0] - BREACH[0])
    finger = 0.5 + 0.5 * np.sin(7 * a_c + 1.5 * np.sin(3 * a_c))      # seven fingers of the crown
    q = dsurf / 560
    # jets: rank the deep glyphs in reading order; JETS runs of code, each launched over time like water from a hose
    JETS = 26
    rank = np.zeros(m.n); dd = np.nonzero(deep)[0]; rank[dd] = np.arange(len(dd)) / max(len(dd), 1)
    k = np.floor(rank * JETS); v = rank * JETS - k
    a_j = F.TAU * k / JETS + 0.25 * np.sin(k * 2.3)
    ang = np.where(crown, a_c, a_j)
    t_launch = np.where(crown, T_BREACH + 0.02 + 0.14 * q, T_BREACH + 0.04 + 0.05 * (k % 4) + 0.38 * v)
    rad = np.where(crown, dsurf, 70 + 70 * (k % 3))
    vup = np.where(crown, (850 + 900 * finger) * (1.25 - 0.6 * q), 1650 + 450 * np.sin(k * 1.7) - 300 * v)
    vout = np.where(crown, 260 + 420 * finger + 200 * q, 220 + 160 * np.cos(k * 2.9))
    return spray, crown, ang, t_launch, rad, vup, vout


def spray_jets():
    """for each deep spray glyph: (jet angle, position along its jet 0..1), for whoever continues the spray"""
    spray, crown, ang, tl, rad, vup, vout = _spray_consts()
    return ang, np.clip((tl - T_BREACH - 0.04) / 0.53, 0, 1)


def spray_positions(t):
    """the ballistic arc of every spray glyph (valid after its launch), and the time since launch"""
    spray, crown, ang, tl, rad, vup, vout = _spray_consts()
    dt = t - tl
    dirx, diry = np.cos(ang), np.sin(ang)
    base = BREACH + np.stack([rad * dirx, rad * diry, np.zeros_like(rad)], -1)
    P = base + np.stack([vout * dirx * dt, vout * diry * dt, -vup * dt + 0.5 * GRAV * dt * dt], -1)
    # sheets of water tear into ragged fingers and droplets: smooth turbulence that grows with time in the air
    grow = np.clip(dt, 0, None)[:, None] ** 1.3 * 380.0
    key = np.stack([np.cos(ang) * 400 + rad, np.sin(ang) * 400, vup * 0.3], -1)   # smooth over the sheet: it tears, not scatters
    return P + grow * F.curl(key, 0.0, scale=420.0, speed=0.0, seed=k_(47)), dt


def breach(t, c, cam, pos, col, br, wt, sc, alpha):
    if t < 9.2: return
    m = B.mat()
    spray, crown, ang, tl, rad, vup, vout = _spray_consts()
    flight, dt = spray_positions(t)
    # before launch the deep's glyphs are drawn in under the breach, following the whale up
    pre = np.nonzero(spray & ~crown)[0]
    under_pt = BREACH + np.stack([rad * np.cos(ang), rad * np.sin(ang), 180 + 250 * F.rand(m, k_(43))], -1)
    w_in = F.sss(F.clamp01((t - (tl - 0.6)) / 0.6))[pre][:, None]
    tgt = np.where((dt[pre] < 0)[:, None], under_pt[pre] + np.array([0, 0, -1.0]) * (300 * F.clamp01(1 + dt[pre] / 0.3))[:, None],
                   flight[pre])
    pos[pre] = pos[pre] * (1 - w_in) + tgt * w_in
    # the crown of the sheet tears upward where the whale comes through
    cr = np.nonzero(crown & (dt >= 0))[0]
    if len(cr):
        k = F.sss(F.clamp01(dt[cr] / 0.12))[:, None]
        pos[cr] = pos[cr] * (1 - k) + flight[cr] * k
    # spray looks: white water, bright and thin
    wl = F.ss(dt, -0.05, 0.12) * spray
    foam = S.DEEP["foam"] * 0.75 + m.syntax * 0.25
    col[:] = col * (1 - wl[:, None]) + foam * wl[:, None]
    br[:] = br * (1 - wl) + (0.85 + 0.45 * np.exp(-np.maximum(dt, 0) / 0.25)) * wl
    wt[:] = wt * (1 - wl) + 0.35 * wl
    sc[:] = sc * (1 - wl) + 1.15 * wl
    alpha[:] = np.maximum(alpha, wl)


def final_form(t):
    """B2: the deep continued past 10.5 -- the whale in the air and the spray of the breach, valid to about 11.5"""
    return state(t)
