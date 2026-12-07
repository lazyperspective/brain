"""canyon.py -- SLOT CANYON AT NOON (28 to 35 s): a crack in red rock, beams of sun, sand pouring through them.

The salt flat's sunset deepens into the red of this rock.  We slip into a slot a body's width across, its walls
carved into flowing curves and laid down in strata, one line of this file per stratum.  The noon sun reaches the
floor only where the slot runs straight up: shafts of gold full of floating dust, and threads of sand pouring from
the rim through them.  We read a line written on a wall where a beam strikes it, then rush along the curves and up
through the opening into the blinding sky -- which becomes the surface of the sea seen from below (kelp.py).

  the slot      an SDF carved round the flight: a crack whose centre sways with height (so the light is cut into
                beams), widening toward the rim, a sand floor; the plateau above.  Typeset with the sun's shadow.
  the light     the sun's beams (stored shadow), the walls' glow of light bounced down from the rim, deep red below
  the air       dust motes that blaze where a beam crosses them, threads of sand falling through the beams
  the sky       a blinding slit
"""
import functools, math
import numpy as np
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, dome, particles, material
from ..engine.raster import Glyphs
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/canyon.py"
Y0 = 40.0
T_MACRO = 30.5
ROCK = S.lin("#d8643a"); ROCK_DEEP = S.lin("#6a1c16"); ROCK_GLOW = S.lin("#ff9a4a"); SHADE = S.lin("#3a1626")
SUNC = S.lin("#fff0d4"); SKYC = S.lin("#7fb8ff"); SAND = S.lin("#f0b070")
SUN_DIR = np.array([0.03, 1.0, 0.05]); SUN_DIR /= np.linalg.norm(SUN_DIR)

SPEED = J.Track(5.0, [(28.8, 29.9, -3.0), (30.7, 31.7, 5.0), (31.8, 33.2, 6.0), (33.4, 34.6, 2.0)])
GLANCE = [(29.3, 30.3, 22.0), (30.7, 31.6, -22.0)]          # the look at the wall turns the eye, not the flight
HYAW = J.Track(J.ORIENT["yaw"](27.0) - Y0, [s for s in J.ORIENT["yaw"].steps if 26.0 <= s[0] and s[1] <= 36.0 and s not in GLANCE])
HPITCH = J.Track(0.0, [(32.9, 34.7, 84.0)])
PATH = J.Path(26.8, 36.0, T_MACRO, (0.0, 2.0, 0.0), SPEED, HYAW, HPITCH)
_ts = np.linspace(26.8, 36.0, 600)
_pp = PATH(_ts)
_lev = _ts < 33.2
PZ = np.ascontiguousarray(_pp[_lev, 2]); PX = np.ascontiguousarray(_pp[_lev, 0])
TOP = float(PATH(34.95)[1] - 7.0)                   # the rim: we are clear of it as the lens looks straight up
BEAMS = np.array([PATH(t)[2] for t in (28.9, 31.4, 32.3, 32.9)] + [2.2])     # where the slot runs straight up
_c = J.camera(PATH, T_MACRO, T_MACRO, yaw_offset=-Y0); _d = _c.basis()[2]
FIN = _c.pos + _d * 2.45                            # a fin of rock leaning into the slot: the wall we read


def camera(t):
    near = math.exp(-((t - T_MACRO) / 0.7) ** 2)
    return J.camera(PATH, t, t, focus=3.0 * (1 - near) + 1.4 * near, aperture=0.6 + 2.4 * near, yaw_offset=-Y0)


@njit(fastmath=True)
def centre(y, z):
    still = 0.0
    for b in BEAMS:
        still += math.exp(-((z - b) / 1.6) ** 2)
    amp = 1.0 - min(still, 1.0)
    return np.interp(z, PZ, PX) + amp * (0.55 * math.sin(y * 0.22 + z * 0.07) + 0.4 * N.noise2(y * 0.12, z * 0.05, 3101))


@njit(fastmath=True)
def width(y, z):
    rim = max(y - (TOP - 5.0), 0.0)
    return 1.25 + 0.025 * y + 0.3 * N.noise2(z * 0.08, y * 0.1, 3102) + 0.12 * rim * rim


@njit(fastmath=True)
def floor_y(x, z):
    return -0.1 + 0.25 * N.noise2(x * 0.3, z * 0.1, 3103) + 0.03 * math.sin(z * 4.0 + x * 1.5)


@njit(fastmath=True)
def sdf(x, y, z):
    swirl = 0.06 * N.noise2(y * 1.1, z * 0.6, 3104)                 # the flutes of the walls
    slot = width(y, z) - abs(x - centre(y, z)) + swirl
    fx = (x - FIN[0]) / 0.75; fy = (y - FIN[1]) / 2.6; fz = (z - FIN[2]) / 0.75
    fin = (math.sqrt(fx * fx + fy * fy + fz * fz) - 1.0) * 0.75
    air = max(min(slot, fin), y - TOP)
    return min(air, y - floor_y(x, z)) * 0.55


def references():
    return [camera(t) for t in np.arange(27.4, 35.81, 0.25)]


BANDS = [(0.0, 2.5, 13.0), (2.5, 8.0, 9.5), (8.0, 30.0, 7.0), (30.0, 150.0, 5.5), (150.0, 3000.0, 4.2)]


@functools.lru_cache(maxsize=1)
def slot():
    T = typeset.typeset("canyon", sdf, references(), BANDS, typeset.source_key(sdf, width, centre, floor_y, references,
                        BANDS, TOP, BEAMS, FIN), tmax=3000.0, step=0.35, ao_scale=0.6, suns=(SUN_DIR,), shadow_max=80.0)
    P = T["P"]
    strata = P[:, 1] + 0.9 * np.sin(P[:, 2] * 0.045) + 0.5 * np.sin(P[:, 2] * 0.13 + 1.0)
    T["strata"] = strata.astype(np.float32)
    T["row"] = np.floor(strata / 0.11).astype(np.int32)
    T["col"] = np.floor((P[:, 2] + P[:, 0] * 0.3) / 0.066).astype(np.int32)
    return T


def warm():
    slot(); hero_glyphs()


def wall_glyphs(t, cam):
    T = slot(); idx = kit.select(T, cam)
    P = T["P"][idx]; Nn = T["N"][idx]; ao = T["ao"][idx]; sunk = T["sun0"][idx]; st = T["strata"][idx]
    y = P[:, 1]
    up = np.clip((y - 0) / max(TOP, 1.0), 0, 1)
    band = 0.75 + 0.25 * np.sin(st * 3.1) + 0.12 * np.sin(st * 11.0)              # the layers of the sandstone
    alb = (ROCK[None] * up[:, None] + ROCK_DEEP[None] * (1 - up[:, None])) * band[:, None]
    bounce = ROCK_GLOW[None] * (0.35 + 1.6 * np.exp(-(TOP - y) / 7.0))[:, None] * (0.4 + 0.6 * ao[:, None])
    beam = SUNC[None] * 9.0 * np.clip(Nn @ SUN_DIR, 0.1, 1)[:, None]
    light = bounce + beam * sunk[:, None]
    rad = alb * light + SHADE[None] * 0.015 * (1 - up[:, None])
    return kit.surface(T, idx, rad, "canyon", FILE, wlo=-2.6, whi=0.6, tint=0.12)


def _march(o, d, s=0.05):
    while sdf(*(o + d * s)) > 0.001 and s < 30: s += max(sdf(*(o + d * s)) * 0.8, 0.001)
    return s


def _normal(p, e=0.01):
    n = np.array([sdf(p[0] + e, p[1], p[2]) - sdf(p[0] - e, p[1], p[2]), sdf(p[0], p[1] + e, p[2]) - sdf(p[0], p[1] - e, p[2]),
                  sdf(p[0], p[1], p[2] + e) - sdf(p[0], p[1], p[2] - e)])
    return n / np.linalg.norm(n)


@functools.lru_cache(maxsize=1)
def hero_glyphs():
    """the line in the beam, on the fin of rock the macro camera looks at, every letter laid onto the stone"""
    c = camera(T_MACRO); B = c.basis(); o = np.asarray(c.pos, float)
    p = o + B[2] * _march(o, B[2]); n = _normal(p)
    u = np.cross([0, 1.0, 0], n); u /= np.linalg.norm(u)
    if u @ B[0] < 0: u = -u
    v = np.cross(n, u)
    if v[1] > 0: v = -v
    g = kit.hero(FILE, "light = bounce + beam * sunk[:, None]", p, u, v, 0.07, S.lin("#ffd08a") * 2.2)
    for i in range(g.n):
        d = g.pos[i] - o; d /= np.linalg.norm(d)
        q = o + d * _march(o, d); m = _normal(q)
        g.pos[i] = q + m * 0.01; g.nrm[i] = m
        g.u[i] = np.cross(v, m) / np.linalg.norm(np.cross(v, m)) * np.sign(np.cross(v, m) @ u)
        g.v[i] = np.cross(m, g.u[i])
        if g.v[i] @ v < 0: g.v[i] = -g.v[i]
    g.anchor, g.normal = p, n
    return g


def hero_now(t):
    g = hero_glyphs()
    k = 0.25 + 0.75 * N.ss(t, T_MACRO - 1.2, T_MACRO - 0.5)
    return Glyphs(g.pos, g.em, g.color * k, g.alpha, g.weight, g.cid, mode=2, u=g.u, v=g.v, nrm=g.nrm)


def hero_beam(t, cam, A):
    """the shaft that writes the line: dust in a column from the rim down onto the wall"""
    g = hero_glyphs(); p = g.anchor
    n = 5000
    r = N.rand(n, 3201); r2 = N.rand(n, 3202); r3 = N.rand(n, 3203)
    L = r * (TOP - p[1] + 4) / SUN_DIR[1]
    ang = r2 * 2 * np.pi; rad = 0.45 * np.sqrt(r3)
    a = np.cross(SUN_DIR, [1.0, 0, 0]); a /= np.linalg.norm(a); b = np.cross(SUN_DIR, a)
    P = p[None] + SUN_DIR[None] * L[:, None] + (np.cos(ang) * rad)[:, None] * a[None] + (np.sin(ang) * rad)[:, None] * b[None]
    P += 0.15 * np.stack([np.sin(t * 0.7 + r * 50), np.sin(t * 0.5 + r2 * 40), np.cos(t * 0.6 + r3 * 30)], -1)
    tw = 0.5 + 0.5 * np.sin(t * (1 + 2 * r3) + r * 60)
    col = SUNC[None] * (0.4 + 1.4 * tw[:, None] ** 3) * 0.6
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.012, col.astype(np.float32), 1.0, 0.5, ch[np.arange(n) % len(ch)],
                  vel=np.zeros((n, 3)))


def lit_by_sun(P):
    k = typeset.kernels(sdf)[3]
    L = np.broadcast_to(SUN_DIR, P.shape).copy()
    return k(np.ascontiguousarray(P, np.float64), L, SUN_DIR, 60.0, 14.0, 0.05)


def motes(t, cam, A):
    """dust in the air of the slot: invisible in the shade, blazing in the beams"""
    P, Vv, edge, r = particles.field(t, cam, 16000, (2.6, 6.0, 9.0), vel=(0.05, -0.06, 0.12), seed=3301, ahead=0.5,
                                     turb=0.25, turb_speed=0.3)
    lit = lit_by_sun(P)
    col = (SUNC[None] * 1.8 * lit[:, None] + ROCK_GLOW[None] * 0.02) * edge[:, None] * (0.3 + r)[:, None]
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.006 + 0.006 * r, col.astype(np.float32), 1.0, 0.5, ch[np.arange(len(P)) % len(ch)], vel=Vv)


# threads of sand pouring from the rim: (film time the camera passes, offset across the slot)
FALLS = [(29.4, -0.45), (30.9, 0.5), (31.9, -0.3), (32.6, 0.35), (33.1, -0.4)]


def sand(t, cam, A):
    out = []
    ch, _ = material.stream(FILE, A)
    for k, (tp, off) in enumerate(FALLS):
        pz = PATH(tp)[2] + 3.0
        n = 2400
        r = N.rand(n, 3400 + k); r2 = N.rand(n, 3420 + k); r3 = N.rand(n, 3440 + k)
        fall = np.mod(t * 0.55 + r, 1.0)                              # each grain's place in its fall (top .. floor)
        y = TOP - fall ** 2 * (TOP + 0.3)
        spread = 0.04 + 0.25 * fall
        x0 = np.array([centre(TOP - 1.0, pz) + off * width(TOP - 1, pz) * 0.5])[0]
        P = np.stack([x0 + (r2 - 0.5) * spread + 0.05 * np.sin(y * 0.4 + k), y, pz + (r3 - 0.5) * spread], -1)
        Vv = np.stack([np.zeros(n), -2 * fall * (TOP + 0.3) * 0.55, np.zeros(n)], -1)
        out.append((P, Vv))
    P = np.concatenate([o[0] for o in out]); Vv = np.concatenate([o[1] for o in out])
    lit = lit_by_sun(P)
    col = SAND[None] * (0.05 + 2.4 * lit[:, None]) * 0.5
    return Glyphs(P, 0.012, col.astype(np.float32), 0.9, 0.55, ch[np.arange(len(P)) % len(ch)], vel=Vv)


@functools.lru_cache(maxsize=1)
def _columns():
    out = []
    for k, b in enumerate(BEAMS):
        n = 9000
        r = N.rand(n, 3600 + k); r2 = N.rand(n, 3620 + k); r3 = N.rand(n, 3640 + k)
        y = r * TOP; z = b + (r2 - 0.5) * 3.6
        x = np.array([centre(yy, zz) for yy, zz in zip(y, z)]) + (r3 - 0.5) * 2.0 * np.array([width(yy, zz) for yy, zz in zip(y, z)])
        out.append(np.stack([x, y, z], -1))
    return np.concatenate(out)


def beams(t, cam, A):
    """the shafts: air full of dust wherever the sun reaches through the slot"""
    P0 = _columns(); n = len(P0); r = N.rand(n, 3660)
    P = P0 + 0.25 * np.stack([np.sin(t * 0.21 + r * 40), np.sin(t * 0.17 + r * 31) * 0.4, np.cos(t * 0.19 + r * 23)], -1)
    lit = lit_by_sun(P) * N.ss(np.linalg.norm(P - cam.pos[None], axis=1), 0.8, 2.5)
    col = SUNC[None] * (0.6 * lit)[:, None]
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.03, col.astype(np.float32), lit, 0.4, ch[np.arange(n) % len(ch)], vel=np.zeros((n, 3)))


def sky_shade(D, t):
    """noon: deep blue overhead, white round the sun, blinding as we rise into it"""
    y = np.clip(D[:, 1], -0.2, 1); c = D @ SUN_DIR
    up = float(N.sss(t, 32.8, 35.4))
    col = SKYC[None] * (0.12 + 0.2 * (1 - y))[:, None] * (1.0 + 3.5 * up)
    col += SUNC[None] * (np.exp((c - 1) * 30) * 8 + np.exp((c - 1) * 4) * 0.4)[:, None] * (1 + 3 * up)
    col += SUNC[None] * 1.2 * up
    return col


def fog(t):
    return V.Fog(a=0.0, y0=0.0, Hs=10.0, b=0.012, amb=tuple((ROCK_GLOW * 0.05).tolist()), sun=tuple(SUN_DIR),
                 sun_col=tuple((SUNC * 0.0).tolist()), g=0.7, far=3000.0)


def look(t):
    up = float(N.sss(t, 33.0, 35.6))
    return dict(exposure=3.0 + 0.1 * up, bloom=0.08 + 0.08 * up, halation=0.10, streaks=0.05, sat=1.12, contrast=1.08,
                tint=(1.04, 0.99, 0.96), shadows=(1.0, 0.92, 1.04), highlights=(1.02, 1.0, 0.96), vignette=0.34,
                hal_threshold=1.0)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fg = fog(t)
    fr = Frame(cam, cam0, cam1, A, fog=fg)
    wg = wall_glyphs(t, cam)
    gone = float(N.sss(t, 33.0, 34.6))                 # the rim dissolves into the light as we rise out of the slot:
    if gone > 0:                                       # glyph by glyph (a faded solid would still black out the sky)
        P = wg.pos
        hsh = np.mod(np.sin(P[:, 0] * 12.9898 + P[:, 1] * 78.233 + P[:, 2] * 37.719) * 43758.5453, 1.0)
        keep = hsh > gone
        edge = np.clip((hsh - gone) / 0.08, 0, 1).astype(np.float32)    # the last glyphs to go flare as they go
        wg.color = wg.color * (1 + 2.0 * (1 - edge) * gone)[:, None].astype(np.float32)
        wg = wg.take(np.nonzero(keep)[0])
    fr.add(wg, solid=True, max_sub=12)
    if abs(t - T_MACRO) < 2.5:
        fr.add(kit.fade(hero_now(t), t, T_MACRO, 2.5), solid=True, max_sub=16)
        fr.add(kit.fade(hero_beam(t, cam, A), t, T_MACRO, 2.5), solid=False, max_sub=8)
    fr.add(motes(t, cam, A), solid=False, max_sub=12)
    fr.add(beams(t, cam, A), solid=False, max_sub=6, gas=10.0)
    fr.add(sand(t, cam, A), solid=False, max_sub=24)
    fr.add(dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.0, el_min=0.2), solid=False, fogged=False, max_sub=6)
    img, zb = fr.render(body=0.3)
    img = img + V.air(zb, cam, fg)
    open_ = ~np.isfinite(zb)
    import cv2
    src = np.where(cv2.resize(open_.astype(np.float32), (img.shape[1], img.shape[0]))[..., None] > 0.5, np.minimum(img, 40.0), 0)
    img = img + V.shafts(src, cam, light_dir=SUN_DIR, steps=48, decay=0.97, reach=0.9, strength=0.5) * ROCK_GLOW[None, None] / ROCK_GLOW.max()
    return img
