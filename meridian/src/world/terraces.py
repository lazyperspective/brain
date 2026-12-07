"""terraces.py -- TEA TERRACES IN MONSOON (14 to 21 s): emerald lines of code curving down a mountain in the rain.

The volcano's steam becomes this valley's mist.  We come down through it onto a spur of tea terraces and skim a
hedge so close that its top reads as a line of this file; then the hill falls away beneath us and we are flying
over the valley in the rain, mist pouring along it, a small train crossing a stone viaduct.  The sun breaks through
and lights the terraces one by one, top to bottom, like lines of code being highlighted.  Then we tip down over the
lowest terraces, which flatten into a mirror (saltflat.py).

  the hill      a height field: a spur whose contours are quantised into treads and risers, a rounded hedge of tea
                on every tread (each terrace is a numbered row: `row`), a valley floor of flooded paddies, the far
                slope; and a viaduct of stone arches across the valley.  Typeset (typeset.py).
  the light     monsoon overcast from above (ambient occlusion), then the sun through a gap in the clouds, which
                reaches each row in turn
  the weather   rain in sheets (streaked drops near, curtains far), mist in the valley drifting, cloud overhead
  the train     carriages of lit windows crossing the viaduct
"""
import functools, math
import numpy as np
import cv2
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, mirror, dome, particles, material
from ..engine.raster import Glyphs, concat
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/terraces.py"
Y0 = 43.8                                          # the camera's yaw at the macro: this world's +z
T_MACRO = 16.2
T_SUN = 17.1                                       # the sun breaks through
STEP = 1.6                                         # height of one terrace (m)
TEA = S.lin("#1fa85a"); TEA_DARK = S.lin("#0b4a2c"); TEA_LIT = S.lin("#a8ff6a")
EARTH = S.lin("#4a3424"); STONE = S.lin("#8a8a84"); SKY = S.lin("#9fb6b0")
SUNC = S.lin("#ffd890"); WINDOW = S.lin("#ffb35a")

SPEED = J.Track(13.0, [(13.4, 16.0, -9.0), (16.4, 18.4, 10.0), (18.6, 21.0, 4.0)])
HYAW = J.Track(J.ORIENT["yaw"](13.0) - Y0, [s for s in J.ORIENT["yaw"].steps if s[0] >= 13.0 and s[1] <= 22.0])
HPITCH = J.Track(-24.0, [(14.4, 16.0, 24.0), (16.6, 18.2, 3.0), (19.0, 21.4, -12.0)])
PATH = J.Path(12.8, 22.4, T_MACRO, (0.0, 2.4, 0.0), SPEED, HYAW, HPITCH)


def camera(t):
    near = math.exp(-((t - T_MACRO) / 0.8) ** 2)
    hold = math.exp(-((t - T_MACRO) / 1.3) ** 2)                 # focus racks out slowly, following the hedge away
    tight = math.exp(-((t - T_MACRO) / 0.45) ** 2)               # the shallow focus lets go quickly on the pull-back
    return J.camera(PATH, t, t, focus=40.0 * (1 - hold) + 3.3 * hold, aperture=0.8 + 7.2 * tight, yaw_offset=-Y0)


# the hill is shaped round the flight: under the camera's path the hedges pass just below the lens at the macro
_ts = np.linspace(12.8, 22.4, 400)
_pp = PATH(_ts)
PZ = np.ascontiguousarray(_pp[:, 2]); PY = np.ascontiguousarray(_pp[:, 1]); PX = np.ascontiguousarray(_pp[:, 0])
# the hero hedge: a knoll of tea rising into the middle of the frame at the macro, 3.2 m ahead of the lens
_c = camera(T_MACRO); _f = _c.basis()[2]
HX, HY, HZ = (_c.pos + _f * 3.2).tolist()


@njit(fastmath=True)
def base(x, z):
    """the smooth hill before it is cut into terraces"""
    yc = np.interp(z, PZ, PY); xc = np.interp(z, PZ, PX)
    clear = 2.2 + 0.32 * max(-z, 0.0)
    h = yc - clear - 0.6
    if z > 2.0:
        h -= 0.62 * (z - 2.0) + 0.0016 * (z - 2.0) ** 2           # the hill falls away into the valley
    a = x - xc
    h += -0.0022 * a * a + 6.0 * N.noise2(x * 0.012, z * 0.012, 71) + 2.0 * N.noise2(x * 0.04, z * 0.04, 72)
    d2 = (x - HX) ** 2 + (z - HZ) ** 2
    h = max(h, HY - 0.95 - 0.006 * d2)
    h = max(h, -70.0 + 0.0042 * a * a + 10.0 * N.noise2(x * 0.01, z * 0.01, 76))   # the valley's terraced walls
    h = max(h, -70.0 + 1.0 * N.noise2(x * 0.02, z * 0.02, 73))    # the valley floor: flooded paddies
    far = z - 135.0
    if far > 0.0:                                                 # the far slope, terraced too
        h = max(h, -70.0 + 0.8 * far + 0.0011 * far * far + 14.0 * N.noise2(x * 0.008, z * 0.008, 74))   # closing in a peak
    return h


@njit(fastmath=True)
def height(x, z):
    h0 = base(x, z)
    if h0 < -69.0:
        return h0
    k = math.floor(h0 / STEP); f = h0 / STEP - k
    riser = min(max((f - 0.78) / 0.22, 0.0), 1.0)
    riser = riser * riser * (3 - 2 * riser)
    tread = STEP * (k + riser)
    hedge = 0.85 * math.exp(-((f - 0.42) / 0.16) ** 2) * (0.85 + 0.3 * N.noise2(x * 1.7, z * 1.7, 75))
    return tread + hedge


@njit(fastmath=True)
def viaduct(x, y, z):
    """stone arches across the valley"""
    zc = 118.0 + 0.08 * x
    dz = abs(z - zc) - 3.0
    deck = max(dz, max(abs(y + 40.0) - 1.6, abs(x) - 300.0))
    ay = y + 40.0 + 14.0
    arch = math.sqrt(((x + 1000.0) % 22.0 - 11.0) ** 2 + (max(ay, 0.0)) ** 2) - 8.6
    body = max(max(dz + 0.4, max(y + 38.6, -(y + 72.0))), -arch)
    return min(deck, max(body, abs(x) - 300.0))


@njit(fastmath=True)
def sdf(x, y, z):
    return min((y - height(x, z)) * 0.42, viaduct(x, y, z))


def references():
    return [camera(t) for t in np.arange(13.0, 22.21, 0.3)]


BANDS = [(0.0, 4.0, 12.0), (4.0, 16.0, 8.5), (16.0, 70.0, 6.5), (70.0, 350.0, 5.0), (350.0, 9000.0, 3.8)]


@functools.lru_cache(maxsize=1)
def hill():
    T = typeset.typeset("terraces", sdf, references(), BANDS,
                        typeset.source_key(sdf, height, base, viaduct, references, BANDS, STEP, HX), tmax=9000.0, step=0.6,
                        ao_scale=1.2)
    P = T["P"].astype(np.float64)
    h0 = np.array([base(x, z) for x, z in zip(P[:, 0], P[:, 2])])
    T["row"] = np.floor(h0 / STEP).astype(np.int32)                 # each terrace is a row (of code)
    T["frac"] = (h0 / STEP - np.floor(h0 / STEP)).astype(np.float32)
    T["stone"] = np.array([viaduct(x, y, z) < 0.3 for x, y, z in P], np.float32)
    T["paddy"] = (h0 < -69.0).astype(np.float32)
    T["col"] = np.round(np.arctan2(P[:, 0], 40.0 + np.maximum(P[:, 2], 0)) * 800).astype(np.int32)
    # the rows' text runs along the contours
    g = np.stack([np.array([base(x + 0.5, z) - base(x - 0.5, z) for x, z in zip(P[::1, 0], P[::1, 2])]),
                  np.array([base(x, z + 0.5) - base(x, z - 0.5) for x, z in zip(P[::1, 0], P[::1, 2])])], -1)
    tang = np.stack([-g[:, 1], np.zeros(len(P)), g[:, 0]], -1)
    tang *= np.sign(tang[:, 0:1] + 1e-9)
    tn = np.linalg.norm(tang, axis=1, keepdims=True)
    Nn = T["N"].astype(np.float64)
    U = np.where(tn > 1e-3, tang / np.maximum(tn, 1e-9), T["U"])
    U = U - (U * Nn).sum(1, keepdims=True) * Nn; U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9)
    flat = (T["stone"] > 0)[:, None]
    T["U"] = np.where(flat, T["U"], U).astype(np.float32)
    V_ = np.cross(Nn, T["U"]); V_ *= np.sign((V_ * T["V"]).sum(1, keepdims=True) + 1e-9)
    T["V"] = V_.astype(np.float32)
    return T


def warm():
    hill()


def sunlight(row, t, P):
    """the sun reaches the terraces one row at a time, from the top of the hill down, then everything"""
    order = np.clip((-P[:, 1]) / STEP, 0, 200)
    return N.ss(t - T_SUN - order * 0.022, 0.0, 0.35)


SUN_DIR = np.array([0.45, 0.62, 0.64]); SUN_DIR /= np.linalg.norm(SUN_DIR)


def hill_glyphs(t, cam):
    T = hill(); idx = kit.select(T, cam)
    P = T["P"][idx].astype(np.float64); Nn = T["N"][idx]; ao = T["ao"][idx]; f = T["frac"][idx]
    stone = T["stone"][idx]; paddy = T["paddy"][idx]
    hedge = np.exp(-((f - 0.42) / 0.2) ** 2) * (1 - stone) * (1 - paddy)
    alb = (TEA[None] * hedge[:, None] * 1.3 + EARTH[None] * (1 - hedge)[:, None] * 0.45)   # bright rows, dark risers: lines of text * (1 - stone)[:, None] + STONE[None] * 0.5 * stone[:, None]
    sky = (0.55 + 0.45 * Nn[:, 1:2]) * ao[:, None] * SKY[None] * 1.9
    lit = sunlight(T["row"][idx], t, P)[:, None]
    sun = kit.lit(Nn, SUN_DIR)[:, None] * SUNC[None] * 3.2 * lit
    rad = alb * (sky + sun)
    rad += hedge[:, None] * TEA_LIT[None] * 0.5 * lit * np.clip(Nn[:, 1:2], 0, 1)        # wet leaves catch the sun
    # the row the sun has just reached is highlighted, like a selected line of code
    edge = np.exp(-((t - T_SUN - np.clip(-P[:, 1] / STEP, 0, 200) * 0.022 - 0.2) / 0.18) ** 2)
    rad += hedge[:, None] * edge[:, None] * S.lin("#e8ffb0")[None] * 0.9
    # the flooded paddies are mirrors of the sky, rows of code between their dikes
    mir = SKY[None] * 0.22 * (1 + 2.5 * lit) + SUNC[None] * 0.6 * lit * np.clip(1 + Nn[:, 0:1], 0, 1)
    rad = rad * (1 - paddy[:, None]) + paddy[:, None] * mir
    alpha = np.where(paddy > 0, 0.8, 1.0)
    return kit.surface(T, idx, rad, "terraces", FILE, alpha=alpha, wlo=-2.6, whi=0.2)


@functools.lru_cache(maxsize=1)
def hero_glyphs():
    """the hedge we skim: its top is a line of this file, set along the contour"""
    c = camera(T_MACRO); B = c.basis()
    f = B[2] * np.array([1, 0, 1.0]); f /= np.linalg.norm(f)
    p = np.array([HX, HY, HZ])
    h = height(p[0], p[2])
    across = np.array([f[2], 0.0, -f[0]])
    g = kit.hero(FILE, "lit = sunlight(T[\"row\"][idx], t, P)", np.array([p[0], h + 0.15, p[2]]), across,
                 -f * 0.6 + np.array([0, -1.0, 0]), 0.085, TEA_LIT * 1.4)
    g.pos[:, 1] = np.array([height(x, z) for x, z in zip(g.pos[:, 0], g.pos[:, 2])]) + 0.12
    return g


def train(t, cam, A):
    """carriages of lit windows crossing the viaduct, right to left"""
    x0 = 260.0 - 24.0 * (t - 16.0)
    ch, _ = material.stream(FILE, A)
    k = np.arange(6 * 60)
    car, i = k // 60, k % 60
    x = x0 + car * 17.0 + (i % 30) * 0.5
    y = -37.0 + (i // 30) * 0.9
    z = 118.0 + 0.08 * x - 1.6
    P = np.stack([x, y, z], -1)
    win = (i // 30 == 0) & (i % 5 != 0)
    col = np.where(win[:, None], WINDOW[None] * 3.0, S.lin("#2a1a12")[None] * 0.3)
    return Glyphs(P, 0.55, col.astype(np.float32), 1.0, np.where(win, 0.8, 0.3), ch[k % len(ch)],
                  vel=np.tile([-24.0, 0, 0], (len(P), 1)))


def rain(t, cam, A):
    P, Vv, edge, r = particles.field(t, cam, 9000, (14.0, 10.0, 22.0), vel=(1.5, -9.0, 0.5), seed=7401, ahead=0.55)
    ch, _ = material.stream(FILE, A)
    lit = float(N.ss(t, T_SUN, T_SUN + 1.0))
    col = (S.lin("#cfe6ff")[None] * 0.30 + SUNC[None] * 0.5 * lit) * (edge * (0.4 + r))[:, None]
    return Glyphs(P, 0.012 + 0.01 * r, col.astype(np.float32), 1.0, 0.55, ch[np.arange(len(P)) % len(ch)], vel=Vv)


def mist(t, cam, A):
    """banks of mist pouring down the valley, and wisps over the terraces: soft code"""
    n = 22000
    r = N.rand(n, 7501); r2 = N.rand(n, 7502); r3 = N.rand(n, 7503)
    X = (r - 0.5) * 700.0 + 14.0 * t
    Z = 30.0 + 260.0 * r2
    Y = np.array([base(x, z) for x, z in zip(X[::1], Z[::1])]) + 1.0 + 14.0 * r3 ** 2
    dens = N.ss(N.vnoise3(X * 0.012 - t * 0.05, Z * 0.012, np.full(n, t * 0.15) + r3, 7504), -0.05, 0.3)
    dens *= np.exp(-r3 * 1.5)
    lit = float(N.ss(t, T_SUN, T_SUN + 1.5))
    col = (S.lin("#c8d6d2")[None] * 0.25 + SUNC[None] * 0.35 * lit) * dens[:, None]
    ch, _ = material.stream(FILE, A)
    keep = dens > 0.02
    P = np.stack([X, Y, Z], -1)[keep]
    return Glyphs(P, 1.4 + 1.5 * r3[keep], col[keep].astype(np.float32), dens[keep], 0.2, ch[np.nonzero(keep)[0] % len(ch)],
                  vel=np.tile([14.0, 0, 0], (keep.sum(), 1)))


def sky_shade(D, t):
    """monsoon cloud: grey-green, heavy, torn open where the sun comes through"""
    y = D[:, 1]
    el = np.clip(y, -0.3, 1)
    u = D[:, 0] / np.maximum(y + 0.1, 0.04); w = D[:, 2] / np.maximum(y + 0.1, 0.04)
    cl = N.vfbm2(u * 0.5 - t * 0.04, w * 0.5, 5, 7601)
    base = S.lin("#7d908c") * 1.0
    c = D @ SUN_DIR
    gap = float(N.ss(t, T_SUN - 0.6, T_SUN + 1.2))
    hole = N.ss(c, 0.80 - 0.15 * gap, 0.98) * gap
    col = base[None] * (0.8 + 0.3 * N.ss(cl, -0.3, 0.4))[:, None] * (0.5 + 0.5 * N.ss(el, -0.05, 0.5))[:, None]
    col += hole[:, None] * (SUNC[None] * 2.0 * N.ss(cl, -0.1, 0.3)[:, None] + S.lin("#bfe0ff")[None] * 0.6)
    col += np.exp((c - 1) * 60.0)[:, None] * SUNC[None] * 12.0 * gap
    return col


def fog(t):
    lit = float(N.ss(t, T_SUN, T_SUN + 1.5))
    return V.Fog(a=0.0055, y0=-70.0, Hs=22.0, b=0.0008, amb=tuple((S.lin("#9fb3ae") * (0.26 + 0.12 * lit)).tolist()),
                 sun=tuple(SUN_DIR), sun_col=tuple((SUNC * 0.035 * lit).tolist()), g=0.6, far=3000.0)


def look(t):
    lit = float(N.ss(t, T_SUN, T_SUN + 1.0))
    return dict(exposure=3.5 - 1.3 * lit, bloom=0.07, halation=0.08, streaks=0.04, sat=1.15, contrast=1.06,
                tint=(0.97, 1.02, 0.98), shadows=(0.92, 1.04, 1.02), highlights=(1.05, 1.02, 0.92), vignette=0.32)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fg = fog(t)
    fr = Frame(cam, cam0, cam1, A, fog=fg)
    fr.add(hill_glyphs(t, cam), solid=True, max_sub=12)
    if abs(t - T_MACRO) < 2.5: fr.add(kit.fade(hero_glyphs(), t, T_MACRO, 2.5), solid=True, max_sub=12)
    fr.add(train(t, cam, A), solid=True, max_sub=24)
    fr.add(mist(t, cam, A), solid=False, gas=18.0, max_sub=6)
    fr.add(rain(t, cam, A), solid=False, max_sub=24)
    fr.add(dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.5, el_min=-0.1), solid=False, fogged=False, max_sub=6)
    img, zb = fr.render(body=0.3)
    img = img + V.air(zb, cam, fg)
    lit = float(N.ss(t, T_SUN - 0.3, T_SUN + 1.0))
    if lit > 0:
        bright = np.maximum(img - 1.0, 0)
        img = img + V.shafts(bright, cam, light_dir=SUN_DIR, steps=48, decay=0.97, reach=1.0, strength=0.8 * lit)
    return img
