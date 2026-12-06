"""kelp.py -- KELP FOREST (35 to 43 s): cathedral light through a forest of swaying code, and a whale shark.

The canyon's blinding sky is the sea's surface seen from below: a disc of light (Snell's window) wobbling with the
swell, everything outside it the dark green of the deep.  We tip down into a forest of kelp, each stalk a column of
this file rising twenty metres from the rocks, blades streaming in the surge; we read a line written down a blade's
midrib, then drift on as a shoal of fish parts round us and a whale shark glides past, its spots glowing code.
Plankton flare blue where anything moves through them.  Streams of bubbles rise from the rocks; we follow them up
toward the light -- and the bubbles become the lights of a city (city.py).

  the floor     a typeset height field: sand ripples and boulders
  the kelp      stalks (strands of glyphs, each a run of this file) and blades (little surfaces of glyphs), all
                swaying with the surge: a slow wave travelling up every stalk
  the life      a shoal of fish that splits round the lens, the whale shark (a body of surface glyphs, its spots
                glowing), plankton that glow when stirred, bubbles
  the light     Snell's window and its caustics in the dome, shafts from it, a green-blue haze that eats the distance
"""
import functools, math
import numpy as np
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, dome, particles, material
from ..engine.raster import Glyphs, concat
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/kelp.py"
Y0 = 50.0
T_MACRO = 37.0
T_SHARK = 39.8                                     # the whale shark crosses in front of us
FLOOR = -24.0
KELP = S.lin("#8a7a2a"); KELP_LIT = S.lin("#d8c24a"); SEA = S.lin("#0b5c66"); DEEP = S.lin("#02161c")
SUNW = S.lin("#c8fff4"); BIO = S.lin("#38b8ff"); SAND = S.lin("#7a8a7a"); SHARK = S.lin("#3a5868")
SUN_DIR = np.array([0.15, 1.0, 0.25]); SUN_DIR /= np.linalg.norm(SUN_DIR)

SPEED = J.Track(2.6, [(38.2, 39.6, 1.0), (40.6, 42.6, 3.5)])
HYAW = J.Track(J.ORIENT["yaw"](34.0) - Y0, [s for s in J.ORIENT["yaw"].steps if 33.0 <= s[0] and s[1] <= 44.0])
HPITCH = J.Track(-14.0, [(36.0, 38.0, 12.0), (40.6, 43.0, 50.0)])
PATH = J.Path(33.8, 44.2, T_MACRO, (0.0, -12.0, 0.0), SPEED, HYAW, HPITCH)
_ts = np.linspace(33.8, 44.2, 300); _pp = PATH(_ts)


def camera(t):
    near = math.exp(-((t - T_MACRO) / 0.8) ** 2)
    shark = math.exp(-((t - T_SHARK) / 1.2) ** 2)
    focus = 9.0 * (1 - near) * (1 - shark) + 1.5 * near + 7.0 * shark
    return J.camera(PATH, t, t, focus=focus, aperture=1.2 + 5.0 * near + 1.5 * shark, yaw_offset=-Y0)


# ---- the floor -----------------------------------------------------------------------------------------------------
@njit(fastmath=True)
def height(x, z):
    f1, f2 = N.worley2d(x / 4.0, z / 4.0, 4101)
    boulder = max(0.0, 1.0 - f1 * 1.6) ** 0.7 * 2.6
    return FLOOR + 1.5 * N.noise2(x * 0.03, z * 0.03, 4102) + boulder + 0.06 * math.sin(x * 2.2 + z * 0.8)


@njit(fastmath=True)
def sdf(x, y, z):
    return (y - height(x, z)) * 0.5


def references():
    return [camera(t) for t in np.arange(34.4, 44.01, 0.4)]


BANDS = [(0.0, 4.0, 11.0), (4.0, 12.0, 8.0), (12.0, 40.0, 6.0), (40.0, 300.0, 4.6)]


@functools.lru_cache(maxsize=1)
def floor():
    T = typeset.typeset("kelp", sdf, references(), BANDS, typeset.source_key(sdf, height, references, BANDS),
                        tmax=300.0, step=0.4, ao_scale=0.8)
    return T


def warm():
    floor(); stalks()


def caustic(x, z, t):
    a = N.vnoise3(x * 0.35 + t * 0.3, z * 0.35, np.full(len(x), t * 0.4), 4110)
    b = N.vnoise3(x * 0.8 - t * 0.2, z * 0.8 + 3.0, np.full(len(x), t * 0.5), 4111)
    return np.clip(1 - np.abs(a + 0.6 * b) * 3.0, 0, 1) ** 3


def floor_glyphs(t, cam):
    T = floor(); idx = kit.select(T, cam)
    P = T["P"][idx]; Nn = T["N"][idx]; ao = T["ao"][idx]
    light = SUNW[None] * (0.03 + 0.25 * caustic(P[:, 0].astype(np.float64), P[:, 2].astype(np.float64), t))[:, None]
    rad = SAND[None] * (light * np.clip(Nn[:, 1:2], 0, 1) + SEA[None] * 0.02) * ao[:, None]
    return kit.surface(T, idx, rad, "kelp", FILE, wlo=-3.0, whi=-0.6, tint=0.1)


# ---- the kelp ------------------------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def stalks():
    """roots of the forest: scattered round the flight but never across it"""
    r = np.random.default_rng(41)
    pts = []
    while len(pts) < 260:
        j = r.integers(len(_pp)); x, z = _pp[j, 0] + r.normal(0, 9.0), _pp[j, 2] + r.normal(0, 9.0)
        d = np.hypot(_pp[:, 0] - x, _pp[:, 2] - z).min()
        if d < 1.8: continue
        pts.append((x, z))
    R = np.array(pts)
    return np.stack([R[:, 0], np.array([height(x, z) for x, z in R]), R[:, 1]], -1), r.uniform(0, 1, len(R)), r.uniform(0.75, 1.0, len(R))


def sway(u, t, ph, L):
    """the surge: a slow wave travelling up the stalk, growing toward the free top"""
    a = (u ** 1.5) * L * 0.12
    dx = a * np.sin(0.9 * t - 2.2 * u + ph * 6.28)
    dz = a * 0.6 * np.sin(0.7 * t - 1.8 * u + ph * 4.1 + 1.0)
    return dx, dz


def kelp_glyphs(t, cam, A):
    R, ph, top = stalks()
    o = np.asarray(cam.pos)
    ch, _ = material.stream(FILE, A)
    Ps, Us, Cs, Es = [], [], [], []
    Bs = []
    f = cam.focal
    for i in range(len(R)):
        root = R[i]; L = (0 - 1.0 - root[1]) * top[i]
        d = max(np.linalg.norm(root + np.array([0, L * 0.5, 0]) - o) - L * 0.5, 0.6)
        if d > 60: continue
        em = max(d * 7.5 / f, 0.012)
        n = int(min(L / (em * 0.62), 2500))
        u = np.linspace(0, 1, n)
        dx, dz = sway(u, t, ph[i], L)
        P = root[None] + np.stack([dx, u * L, dz], -1)
        tang = np.gradient(P, axis=0); tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
        Ps.append(P); Us.append(tang); Es.append(np.full(n, em))
        light = 0.5 + 3.0 * np.exp((P[:, 1] - 0) / 8.0)
        Cs.append(KELP[None] * light[:, None] * (0.8 + 0.4 * ph[i]))
        # blades every 0.7 m, streaming with the surge
        nb = int(L / 0.7)
        if d < 35:
            ub = (np.arange(nb) + 0.5) / nb
            bdx, bdz = sway(ub, t, ph[i], L)
            Bs.append((root[None] + np.stack([bdx, ub * L, bdz], -1), ub, i, d))
    g = Glyphs(np.concatenate(Ps), np.concatenate(Es), np.concatenate(Cs).astype(np.float32), 1.0, 0.6,
               ch[(np.arange(sum(len(p) for p in Ps)) * 3) % len(ch)], mode=1, u=np.concatenate(Us))
    # blades: a little surface of glyphs each, lying in the current
    bp, bu, bv, bc, be = [], [], [], [], []
    rows, cols = 3, 12
    jj, kk = np.meshgrid(np.arange(cols), np.arange(rows))
    jj = jj.ravel(); kk = kk.ravel()
    for P, ub, i, d in Bs:
        m = len(P)
        side = np.where(np.arange(m) % 2 == 0, 1.0, -1.0)
        ang = ph[i] * 6.28 + np.arange(m) * 2.4
        out = np.stack([np.cos(ang), np.zeros(m), np.sin(ang)], -1)
        stream = np.array([0.5 * math.sin(0.9 * t + ph[i] * 6.28), -0.15, 0.3])
        bl = 0.75
        U = out * 0.85 + stream[None] * 0.5 + np.array([0, 0.25, 0])[None]
        U /= np.linalg.norm(U, axis=1, keepdims=True)
        Vb = np.cross(U, np.array([0, 1.0, 0])); Vb /= np.maximum(np.linalg.norm(Vb, axis=1, keepdims=True), 1e-9)
        em = max(d * 7.0 / f, 0.012)
        sx = (jj + 0.5) / cols * bl; sy = (kk - 1) * 0.04
        flutter = 0.06 * np.sin(sx[None] * 6 - 1.5 * t + ph[i] * 9)
        Q = P[:, None] + sx[None, :, None] * U[:, None] + sy[None, :, None] * Vb[:, None] + (flutter[..., None] * Vb[:, None])
        bp.append(Q.reshape(-1, 3)); bu.append(np.repeat(U, rows * cols, 0)); bv.append(np.repeat(Vb, rows * cols, 0))
        light = 0.5 + 3.5 * np.exp(P[:, 1] / 8.0)
        bc.append(np.repeat(KELP_LIT[None] * light[:, None] * 0.6, rows * cols, 0)); be.append(np.full(m * rows * cols, min(em, 0.035)))
    if bp:
        bp = np.concatenate(bp); n = len(bp)
        nrm = np.cross(np.concatenate(bu), np.concatenate(bv))
        b = Glyphs(bp, np.concatenate(be), np.concatenate(bc).astype(np.float32), 0.9, 0.55, ch[(np.arange(n) * 5) % len(ch)],
                   mode=2, u=np.concatenate(bu), v=np.concatenate(bv), nrm=nrm)
    else:
        b = None
    return g, b


@functools.lru_cache(maxsize=1)
def hero_frame():
    c = camera(T_MACRO); B = c.basis()
    return c.pos + B[2] * 1.6, B


def hero_glyphs(t):
    """a blade near the lens, the line written down its midrib, turning slowly in the surge"""
    p, B = hero_frame()
    a = 0.12 * math.sin(0.9 * (t - T_MACRO))
    u = B[0] * math.cos(a) + B[1] * math.sin(a) * 0.3 + B[2] * 0.15
    v = -B[1] * math.cos(0.15) + B[2] * 0.25
    g = kit.hero(FILE, "a = (u ** 1.5) * L * 0.12", p + np.array([0.04, 0.03, 0]) * math.sin(0.7 * t), u, v, 0.055,
                 KELP_LIT * 1.8)
    # the blade itself: a leaf of fainter glyphs round the line
    n = 600
    r = N.rand(n, 4201); r2 = N.rand(n, 4202)
    w = 0.03 * 60 * 0.62 * 0.5
    s = (r - 0.5) * 2.2 * w; q = (r2 - 0.5) * 0.16 * (1 - (2 * s / (2.2 * w)) ** 2)
    uu = u / np.linalg.norm(u); vv = v / np.linalg.norm(v)
    P = g.pos.mean(0)[None] + s[:, None] * uu[None] + q[:, None] * vv[None]
    ch, _ = material.stream(FILE, kit.atl())
    leaf = Glyphs(P, 0.022, np.tile(KELP * 0.25, (n, 1)).astype(np.float32), 0.8, 0.4, ch[np.arange(n) % len(ch)], mode=2,
                  u=np.tile(uu, (n, 1)), v=np.tile(vv, (n, 1)), nrm=np.tile(np.cross(uu, vv), (n, 1)))
    return g, leaf


# ---- the life ------------------------------------------------------------------------------------------------------
def fish(t, cam, A):
    """a shoal of silver code streaming across, splitting round the lens"""
    n = 5000
    r1, r2, r3, r4 = (N.rand(n, 4300 + k) for k in range(4))
    c0 = PATH(37.6) + np.array([-14.0, 0.5, 6.0])
    vel = np.array([3.2, 0.0, 0.4])
    centre = c0 + vel * (t - 36.0)
    off = np.stack([(r1 - 0.5) * 9.0, (r2 - 0.5) * 4.0, (r3 - 0.5) * 7.0], -1)
    k = np.arange(n) * 0.137
    off[:, 0] += 0.6 * N.vnoise2(k, np.full(n, t * 0.6), 4310)
    off[:, 1] += 0.4 * N.vnoise2(k + 7, np.full(n, t * 0.6), 4311)
    P = centre[None] + off
    o = np.asarray(cam.pos)
    d = P - o; dist = np.linalg.norm(d, axis=1)
    push = 2.2 / (1 + (dist / 1.6) ** 2)                       # they part round us
    P = P + d / np.maximum(dist, 1e-3)[:, None] * push[:, None]
    tail = np.sin(t * 14 + r4 * 40) * 0.12
    U = np.tile(vel / np.linalg.norm(vel), (n, 1)) + np.stack([np.zeros(n), np.zeros(n), tail], -1)
    flash = np.clip(np.sin(t * 1.3 + r1 * 30 + P[:, 0] * 0.3), 0, 1) ** 8
    col = (SUNW * 0.08)[None] * (0.5 + r2)[:, None] + SUNW[None] * 0.6 * flash[:, None]
    col *= np.exp(P[:, 1] / 10.0)[:, None] * 1.5
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.05, col.astype(np.float32), 1.0, 0.6, ch[(np.arange(n) * 11) % len(ch)], mode=1, u=U,
                  vel=np.tile(vel, (n, 1)))


def shark_pose(t):
    """head position and heading of the whale shark: it glides across our path, left to right, and on"""
    c = PATH(T_SHARK)
    yaw = math.radians(J.ORIENT["yaw"](T_SHARK) - Y0)
    fwd = np.array([math.sin(yaw), 0, math.cos(yaw)]); side = np.array([fwd[2], 0, -fwd[0]])
    hd = side * 0.94 + fwd * 0.34; hd /= np.linalg.norm(hd)
    return c + fwd * 7.5 + side * 2.0 + np.array([0, -0.8, 0]) + hd * 2.4 * (t - T_SHARK), hd


@functools.lru_cache(maxsize=1)
def shark_template():
    ns, nt = 160, 64
    s, th = np.meshgrid(np.linspace(0, 1, ns), np.linspace(0, 2 * np.pi, nt, endpoint=False), indexing="ij")
    s = s.ravel(); th = th.ravel()
    prof = 0.85 * np.sqrt(np.clip(s * 6, 0, 1)) * (1 - s) ** 0.9 + 0.05
    h = np.cos(th) * prof * 0.75; w = np.sin(th) * prof * 1.15
    spots = (np.sin(s * 70) * np.sin(th * 9 + s * 3) > 0.75) & (np.cos(th) > -0.2)
    belly = np.cos(th) < -0.3
    return s, th, h, w, spots, belly


def shark(t, cam, A):
    head, hd = shark_pose(t)
    s, th, h, w, spots, belly = shark_template()
    L = 9.0
    side = np.cross([0, 1.0, 0], hd); side /= np.linalg.norm(side)
    wag = 0.6 * np.sin(2.2 * t - s * 5.0) * s ** 2
    P = head[None] - hd[None] * (s * L)[:, None] + side[None] * (w + wag)[:, None] + np.array([0, 1.0, 0])[None] * h[:, None]
    nrm = side[None] * np.sin(th)[:, None] + np.array([0, 1.0, 0])[None] * np.cos(th)[:, None]
    U = np.tile(-hd, (len(P), 1)); Vv = np.cross(nrm, U)
    light = 0.15 + 1.2 * np.clip(nrm[:, 1], 0, 1)
    col = SHARK[None] * light[:, None] * np.where(belly, 2.0, 1.0)[:, None]
    col = np.where(spots[:, None], (S.lin("#d8fff8") * 0.9 + BIO * 0.6)[None] * (0.6 + 0.4 * np.sin(t * 2 + s * 20))[:, None], col)
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.055, col.astype(np.float32), 1.0, np.where(spots, 0.8, 0.4), ch[(np.arange(len(P)) * 13) % len(ch)],
                  mode=2, u=U, v=Vv, nrm=nrm, vel=np.tile(hd * 2.4, (len(P), 1)))


def plankton(t, cam, A):
    """flecks that flare blue where something moves through them: the lens, the shark"""
    P, Vv, edge, r = particles.field(t, cam, 14000, (4.0, 4.0, 7.0), vel=(0.1, 0.05, 0.05), seed=4401, ahead=0.5,
                                     turb=0.3, turb_speed=0.3)
    o = np.asarray(cam.pos)
    stir = np.exp(-np.linalg.norm(P - o, axis=1) / 1.4)
    head, hd = shark_pose(t)
    for k in range(4):
        q = head - hd * (k * 2.5)
        stir += 1.5 * np.exp(-np.linalg.norm(P - q, axis=1) / 2.0)
    col = (BIO[None] * (0.04 + 1.2 * stir[:, None] ** 2) + SUNW[None] * 0.01) * edge[:, None] * r[:, None]
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.008 + 0.006 * r, col.astype(np.float32), 1.0, 0.5, ch[np.arange(len(P)) % len(ch)], vel=Vv)


def bubbles(t, cam, A):
    """streams of bubbles from the rocks, and the great column we follow up"""
    ch, _ = material.stream(FILE, A)
    n = 6000
    r1, r2, r3 = (N.rand(n, 4500 + k) for k in range(3))
    vents = np.array([PATH(41.2) + np.array([1.2, 0, 3.5]), PATH(40.2) + np.array([-3.0, 0, 6.0]),
                      PATH(38.0) + np.array([4.0, 0, 4.0])])
    vi = (r1 * 3).astype(int)
    base = vents[vi].copy(); base[:, 1] = FLOOR + 1.0
    rise = 1.2 + 0.8 * r3
    y = base[:, 1] + np.mod(t * rise + r2 * 30.0, 30.0)
    wob = 0.08 + 0.02 * (y - FLOOR)
    P = np.stack([base[:, 0] + wob * np.sin(t * 4 + r2 * 50), y, base[:, 2] + wob * np.cos(t * 3.4 + r3 * 50)], -1)
    keep = P[:, 1] < -0.4
    big = N.ss(t, 40.4, 42.6)
    col = (SUNW * 2.0 + BIO * 0.6)[None] * (0.4 + 1.5 * np.exp(P[:, 1] / 6.0))[:, None] * (0.6 + 0.8 * big)
    return Glyphs(P[keep], (0.04 + 0.05 * r3)[keep], col[keep].astype(np.float32), 1.0, 0.7, ch[np.nonzero(keep)[0] % len(ch)],
                  vel=np.stack([np.zeros(n), rise, np.zeros(n)], -1)[keep])


def sky_shade(D, t):
    """the surface from below: Snell's window, a wobbling disc of sky; outside it the reflection of the deep"""
    y = D[:, 1]
    win = N.ss(y, 0.62, 0.70)
    rip = N.vnoise3(D[:, 0] / np.maximum(y, 0.05) * 3 + t * 0.4, D[:, 2] / np.maximum(y, 0.05) * 3, np.full(len(y), t * 0.6), 4601)
    caust = np.clip(1 - np.abs(rip) * 4, 0, 1) ** 2
    sun = np.exp((D @ SUN_DIR - 1) * 25.0)
    col = SUNW[None] * (win * (0.3 + 0.6 * caust + 6.0 * sun))[:, None] + SEA[None] * (0.04 * (1 - win) * N.ss(y, 0.0, 0.6))[:, None]
    return col


def fog(t):
    return V.Fog(a=0.0, y0=0.0, Hs=10.0, b=0.055, amb=tuple((SEA * 0.08).tolist()), sun=tuple(SUN_DIR),
                 sun_col=tuple((SUNW * 0.02).tolist()), g=0.8, far=400.0)


def look(t):
    return dict(exposure=3.2, bloom=0.10, halation=0.06, streaks=0.03, sat=1.15, contrast=1.05, tint=(0.94, 1.02, 1.04),
                shadows=(0.9, 1.02, 1.08), highlights=(1.0, 1.03, 1.0), vignette=0.36)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fg = fog(t)
    fr = Frame(cam, cam0, cam1, A, fog=fg)
    fr.add(floor_glyphs(t, cam), solid=True, max_sub=8)
    g, b = kelp_glyphs(t, cam, A)
    fr.add(g, solid=False, max_sub=12)
    if b is not None: fr.add(b, solid=True, max_sub=12)
    if abs(t - T_MACRO) < 2.4:
        h, leaf = hero_glyphs(t)
        fr.add(h, solid=True, max_sub=16); fr.add(leaf, solid=True, max_sub=8)
    fr.add(fish(t, cam, A), solid=False, max_sub=16)
    if 36.5 < t < 43.5: fr.add(shark(t, cam, A), solid=True, max_sub=12)
    fr.add(plankton(t, cam, A), solid=False, max_sub=12)
    fr.add(bubbles(t, cam, A), solid=False, max_sub=16)
    fr.add(dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.0, el_min=0.3), solid=False, fogged=False, max_sub=6)
    img, zb = fr.render(body=0.3)
    img = img + V.air(zb, cam, fg)
    import cv2
    open_ = cv2.resize((~np.isfinite(zb)).astype(np.float32), (img.shape[1], img.shape[0]))[..., None]
    src = np.minimum(img, 20.0) * open_ * (cam.basis()[2][1] > -0.5)
    img = img + V.shafts(src, cam, light_dir=SUN_DIR, steps=48, decay=0.975, reach=1.0, strength=0.6) * SUNW[None, None]
    return img
