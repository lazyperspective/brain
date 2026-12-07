"""city.py -- NEON MEGACITY IN RAIN (43 to 51 s): towers of lit windows, every floor a line of code.

The kelp forest's bubbles become the windows of towers seen from the street, looking up into the rain.  We tilt
down to an avenue of wet asphalt that mirrors everything, fly between the towers under hanging neon signs (one of
them, which we pass close enough to read, is a line of this file), dive into the gap where an elevated train
crosses, then climb up the face of a tower and through the clouds into the dark above them (space.py).

  the towers    an SDF city on a grid, carved round the flight (the avenue we fly is the gap the towers leave);
                typeset, every glyph a window or the frame between windows: rows of lit code, some dark
  the street    a wet mirror (mirror.py) with puddles, streams of headlights and tail-lights
  the neon      strands of glyphs up the corners of the towers, and the hanging signs
  the weather   rain falling in streaks, lit by the neon; the cloud deck above the towers
  the train     an elevated line crossing the avenue, a train of lit windows
"""
import functools, math
import numpy as np
import cv2
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, mirror, dome, particles, material
from ..engine.raster import Glyphs
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/city.py"
Y0 = 62.0
T_MACRO = 45.5
CELL = 34.0
CLOUD = 170.0
NEON = np.array([S.lin("#ff2bd6"), S.lin("#22e8ff"), S.lin("#ffb02b"), S.lin("#7a5cff")])
WARM = S.lin("#ffc27a"); COOL = S.lin("#9ad8ff"); ASPHALT = S.lin("#0a0c12"); CONCRETE = S.lin("#20242e")

SPEED = J.Track(9.0, [(43.6, 45.0, -6.0), (45.8, 47.0, 12.0), (47.6, 49.6, 50.0), (49.6, 51.6, 30.0)])
HYAW = J.Track(J.ORIENT["yaw"](42.0) - Y0, [s for s in J.ORIENT["yaw"].steps if 41.0 <= s[0] and s[1] <= 52.0])
HPITCH = J.Track(0.0, [(46.6, 47.6, -18.0), (47.6, 48.6, 18.0), (48.4, 50.0, 62.0)])
PATH = J.Path(41.8, 52.4, T_MACRO, (0.0, 7.0, 0.0), SPEED, HYAW, HPITCH)
_ts = np.linspace(41.8, 52.4, 800); _pp = PATH(_ts)
_k = np.concatenate([[True], np.diff(_pp[:, 2]) > 1e-4])
PZ = np.ascontiguousarray(_pp[_k, 2]); PX = np.ascontiguousarray(_pp[_k, 0])


def camera(t):
    near = math.exp(-((t - T_MACRO) / 0.7) ** 2)
    return J.camera(PATH, t, t, focus=30.0 * (1 - near) + 3.6 * near, aperture=1.0 + 4.0 * near, yaw_offset=-Y0)


@njit(fastmath=True)
def _h(i, j, s):
    return ((i * 73856093) ^ (j * 19349663) ^ (s * 83492791)) % 10007 / 10007.0


@njit(fastmath=True)
def tower(x, y, z):
    i = math.floor(x / CELL); j = math.floor(z / CELL)
    lx = x - (i + 0.5) * CELL; lz = z - (j + 0.5) * CELL
    hx = 8.0 + 6.0 * _h(i, j, 1); hz = 8.0 + 6.0 * _h(i, j, 2)
    H = 40.0 + 230.0 * _h(i, j, 3) ** 2.2
    qx = abs(lx) - hx; qz = abs(lz) - hz; qy = y - H
    box = max(qx, max(qz, qy))
    # a setback: the upper floors narrower
    H2 = H + 20.0 + 60.0 * _h(i, j, 4)
    top = max(abs(lx) - hx * 0.62, max(abs(lz) - hz * 0.62, y - H2))
    d = min(box, top)
    edge = min(CELL * 0.5 - abs(lx), CELL * 0.5 - abs(lz))
    return min(d, edge + 0.5)


@njit(fastmath=True)
def sdf(x, y, z):
    gap = 7.5 - abs(x - np.interp(z, PZ, PX))                     # the avenue the flight leaves open
    return min(max(tower(x, y, z), gap), y) * 0.8


def references():
    return [camera(t) for t in np.arange(42.4, 51.61, 0.3)]


BANDS = [(0.0, 6.0, 12.0), (6.0, 25.0, 8.5), (25.0, 90.0, 6.5), (90.0, 400.0, 5.0), (400.0, 6000.0, 4.0)]


@functools.lru_cache(maxsize=1)
def city():
    T = typeset.typeset("city", sdf, references(), BANDS, typeset.source_key(sdf, tower, _h, references, BANDS, CELL),
                        tmax=6000.0, step=0.8, ao_scale=2.0,
                        keep=lambda P, N_: P[:, 1] > 0.05)
    P = T["P"]
    T["row"] = np.floor(P[:, 1] / 3.6).astype(np.int32)            # every floor a line
    T["col"] = np.floor((P[:, 0] + P[:, 2]) / 0.9).astype(np.int32)
    return T


def warm():
    city()


def tower_glyphs(t, cam):
    T = city(); idx = kit.select(T, cam)
    P = T["P"][idx].astype(np.float64); Nn = T["N"][idx]; ao = T["ao"][idx]
    street = P[:, 1] < 0.05
    fl = np.floor(P[:, 1] / 3.6); fy = P[:, 1] / 3.6 - fl
    a = np.where(np.abs(Nn[:, 0]) > 0.5, P[:, 2], P[:, 0]); wc = np.floor(a / 1.9); wx = a / 1.9 - wc
    win = (fy > 0.22) & (fy < 0.82) & (wx > 0.12) & (wx < 0.88)
    hsh = np.mod(np.sin(fl * 12.9898 + wc * 78.233 + np.floor(P[:, 0] / CELL) * 3.1) * 43758.5453, 1.0)
    on = hsh > 0.38
    tone = np.where((hsh * 7 % 1)[:, None] > 0.55, COOL[None], WARM[None])
    blink = 1.0 - 0.8 * (np.mod(hsh * 13 + np.floor(t * 0.4 + hsh * 9) * 0.37, 1.0) < 0.02)
    lit = (win & on)[:, None] * tone * (0.5 + 1.6 * hsh[:, None] ** 2) * blink[:, None]
    neon = NEON[0][None] * 0.03 * np.clip(1 - P[:, 1] / 60.0, 0, 1)[:, None]
    rad = lit + CONCRETE[None] * 0.02 * ao[:, None] + neon
    rad = np.where(street[:, None], ASPHALT[None] * 0.04, rad)
    return kit.surface(T, idx, rad, "city", FILE, alpha=np.where(street, 0.4, 1.0), wlo=-2.2, whi=0.4, tint=0.15)


@functools.lru_cache(maxsize=1)
def strips():
    """neon strands up the corners of the towers near the avenue"""
    pts, cols = [], []
    for zc in np.arange(-60, 900, CELL):
        for side in (-1, 1):
            x = np.interp(zc, PZ, PX) + side * 20.0
            i = math.floor(x / CELL); j = math.floor(zc / CELL)
            lx = (i + 0.5) * CELL; lz = (j + 0.5) * CELL
            hx = 8.0 + 6.0 * _h(i, j, 1); hz = 8.0 + 6.0 * _h(i, j, 2); H = 40.0 + 230.0 * _h(i, j, 3) ** 2.2
            for cx in (-hx, hx):
                p0 = np.array([lx + cx * 1.01, 0.0, lz - hz * 1.01])
                if abs(p0[0] - np.interp(p0[2], PZ, PX)) < 7.6: continue
                pts.append((p0, H)); cols.append(int(_h(i, j, 7) * 4) % 4)
    return pts, cols


def neon_glyphs(t, cam, A):
    pts, cols = strips()
    o = np.asarray(cam.pos); ch, _ = material.stream(FILE, A)
    Ps, Cs, Es = [], [], []
    for (p0, H), c in zip(pts, cols):
        d = max(np.linalg.norm(p0 + np.array([0, H * 0.3, 0]) - o) - 10, 2.0)
        em = max(d * 7.0 / cam.focal, 0.05)
        n = int(min(H * 0.6 / (em * 0.62), 3000))
        y = np.linspace(0, H * 0.6, n)
        P = np.tile(p0, (n, 1)); P[:, 1] = y
        hum = 0.85 + 0.15 * math.sin(t * 9 + c)
        Ps.append(P); Cs.append(np.tile(NEON[c] * 3.0 * hum, (n, 1))); Es.append(np.full(n, em))
    P = np.concatenate(Ps); n = len(P)
    return Glyphs(P, np.concatenate(Es), np.concatenate(Cs).astype(np.float32), 1.0, 0.8, ch[np.arange(n) % len(ch)], mode=1,
                  u=np.tile([0, 1.0, 0], (n, 1)))


@functools.lru_cache(maxsize=1)
def sign_frame():
    c = camera(T_MACRO); B = c.basis()
    f = B[2] * np.array([1, 0, 1.0]); f /= np.linalg.norm(f)
    return c.pos + f * 4.4 + np.array([0, 1.3, 0]), f


def sign(t):
    """the hanging sign over the avenue: a line of this file in neon, humming"""
    p, f = sign_frame()
    across = np.array([f[2], 0, -f[0]])
    flicker = 0.85 + 0.15 * math.sin(t * 31) * math.sin(t * 7.3)
    glow = NEON[0] * 2.4 * flicker
    g = kit.hero(FILE, "glow = NEON[0] * 2.4 * flicker", p, across, np.array([0, -1.0, 0]) * 0.97 + f * 0.24, 0.15, glow)
    g.nrm = -np.tile(f, (g.n, 1))
    return g


def train(t, cam, A):
    """an elevated line across the avenue; a train of lit windows"""
    zc = PATH(47.6)[2] + 26.0
    xs = -300.0 + 70.0 * (t - 44.0)
    k = np.arange(8 * 120); car, i = k // 120, k % 120
    x = xs + car * 21.0 + (i % 40) * 0.5
    y = 22.0 + (i // 40) * 1.0
    P = np.stack([x, y, np.full(len(x), zc)], -1)
    win = (i // 40 == 1) & (i % 4 != 0)
    col = np.where(win[:, None], COOL[None] * 3.0, NEON[1][None] * 0.15)
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.7, col.astype(np.float32), 1.0, 0.7, ch[k % len(ch)], vel=np.tile([70.0, 0, 0], (len(P), 1)),
                  nrm=np.tile([0, 0, -1.0], (len(P), 1)))


def traffic(t, cam, A):
    """head- and tail-lights streaming along the avenue below"""
    n = 1200
    r1, r2, r3 = (N.rand(n, 5100 + k) for k in range(3))
    lane = np.where(r1 < 0.5, -1.0, 1.0)
    sp = 14.0 + 6 * r2
    z = np.mod(r3 * 1200 + lane * sp * t, 1200) - 100
    x = np.interp(z, PZ, PX) + lane * (2.0 + 1.5 * (r2 > 0.5))
    P = np.stack([x, np.full(n, 0.6), z], -1)
    head = lane > 0
    col = np.where(head[:, None], WARM[None] * 4.0, S.lin("#ff2020")[None] * 2.5)
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.25, col.astype(np.float32), 1.0, 0.8, ch[np.arange(n) % len(ch)],
                  vel=np.stack([np.zeros(n), np.zeros(n), lane * sp], -1))


def rain(t, cam, A):
    P, Vv, edge, r = particles.field(t, cam, 14000, (8.0, 10.0, 16.0), vel=(0.6, -12.0, 0.3), seed=5201, ahead=0.5)
    ch, _ = material.stream(FILE, A)
    tint = NEON[(np.arange(len(P)) % 4)] * 0.15 + S.lin("#cfe0ff")[None] * 0.12
    col = tint * 2.5 * (edge * (0.4 + r))[:, None]
    return Glyphs(P, 0.014 + 0.01 * r, col.astype(np.float32), 1.0, 0.55, ch[np.arange(len(P)) % len(ch)], vel=Vv)


def clouds(t, cam, A):
    """the cloud deck over the towers: soft code lit from below by the city"""
    n = 26000
    r1, r2, r3 = (N.rand(n, 5300 + k) for k in range(3))
    c = PATH(50.0)
    P = np.stack([c[0] + (r1 - 0.5) * 900, CLOUD + 30 * (r3 - 0.5) + 12 * np.sin(r1 * 40), c[2] + (r2 - 0.5) * 900], -1)
    dens = N.ss(N.vnoise3(P[:, 0] * 0.006 + t * 0.02, P[:, 2] * 0.006, P[:, 1] * 0.02, 5310), -0.15, 0.35)
    keep = dens > 0.02
    P, dens = P[keep], dens[keep]
    under = np.clip((CLOUD + 15 - P[:, 1]) / 30, 0, 1)
    col = (NEON[0] * 0.10 * under[:, None] + WARM[None] * 0.12 * under[:, None] + S.lin("#5a6a90")[None] * 0.05) * dens[:, None]
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 4.0 + 3.0 * dens, col.astype(np.float32), dens, 0.25, ch[np.arange(len(P)) % len(ch)],
                  vel=np.tile([3.0, 0, 0], (len(P), 1)))


def sky_shade(D, t):
    """below the deck: the cloud glowing with the city's light; above it: the deep blue-black of the stratosphere"""
    y = np.clip(D[:, 1], -0.2, 1)
    above = float(N.ss(PATH(t)[1], CLOUD - 10, CLOUD + 40))
    low = S.lin("#3a2a50")[None] * (0.6 + 0.6 * (1 - y))[:, None] * 0.25
    high = S.lin("#0a1030")[None] * (0.3 + 0.8 * (1 - y) ** 3)[:, None] * 0.3
    stars = (np.mod(np.sin(D[:, 0] * 912.9 + D[:, 2] * 381.7) * 43758.5, 1.0) > 0.996)[:, None] * 0.8
    # above the deck the aurora of space.py is already waiting overhead (the hand-off)
    aur = S.lin("#3aff9a")[None] * (0.05 * N.ss(y, 0.35, 0.95) * (0.7 + 0.3 * np.sin(D[:, 0] * 9.0 + t * 0.8)))[:, None]
    return low * (1 - above) + (high + stars * N.ss(y, 0.1, 0.4)[:, None] + aur) * above


def fog(t):
    return V.Fog(a=0.006, y0=0.0, Hs=60.0, b=0.0025, amb=tuple((S.lin("#4a3a6a") * 0.18).tolist()),
                 sun=(0.0, 1.0, 0.0), sun_col=(0.0, 0.0, 0.0), g=0.5, far=6000.0)


def look(t):
    return dict(exposure=2.8, bloom=0.10, halation=0.12, streaks=0.12, sat=1.18, contrast=1.08, tint=(1.0, 0.97, 1.04),
                shadows=(0.94, 0.96, 1.1), highlights=(1.05, 1.0, 1.0), vignette=0.34)


def puddles(x, z):
    m = N.ss(N.vnoise2(x.ravel() * 0.15, z.ravel() * 0.15, 5401), -0.1, 0.25).reshape(x.shape)
    return 0.4 + 0.6 * m, 0.25 * (1 - m), np.ones_like(m)


def draw(fr, t, cam, A, mirrored=False):
    f = (lambda g: g.mirrored()) if mirrored else (lambda g: g)
    fr.add(f(tower_glyphs(t, cam)), solid=True, max_sub=10)
    fr.add(f(neon_glyphs(t, cam, A)), solid=False, max_sub=10)
    fr.add(f(train(t, cam, A)), solid=True, max_sub=24)
    fr.add(f(traffic(t, cam, A)), solid=False, max_sub=16)
    if abs(t - T_MACRO) < 1.0: fr.add(f(kit.fade(sign(t), t, T_MACRO, 0.95, 0.55)), solid=False, max_sub=16)   # gone before it leaves the frame
    sky = dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.0, el_min=-0.05)
    if sky is not None: fr.add(f(sky), solid=False, fogged=False, max_sub=6)


WET = mirror.waves(12, 0.05, 1.0, 0.004, 90.0, 60.0, 5501)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fg = fog(t)
    low = cam.pos[1] < 60
    fr = Frame(cam, cam0, cam1, A, fog=fg)
    draw(fr, t, cam, A)
    fr.add(rain(t, cam, A), solid=False, max_sub=24)
    fr.add(clouds(t, cam, A), solid=False, max_sub=6, gas=24.0)
    img, zb = fr.render(body=0.35)
    if low:
        mf = Frame(cam, cam0, cam1, A, scale=0.5, fog=fg)
        draw(mf, t, cam, A, mirrored=True)
        ref, _ = mf.render()
        img, wet = mirror.reflect(img, ref, t, cam, zb, WET, 0.0, 0.06, (0.004, 0.004, 0.006), surf=puddles, smear=9.0)
        img = img + V.air(mirror.plane_depth(cam, zb, 0.0), cam, fg)
    else:
        img = img + V.air(zb, cam, fg)
    return img
