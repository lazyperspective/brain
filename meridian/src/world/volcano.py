"""volcano.py -- VOLCANIC COAST (7 to 14 s): black sand, basalt columns, and a river of lava pouring into the sea.

The glacier's mouth opens onto this beach (glacier.py: one camera, one set of coordinates).  The sun has just
risen over the sea.  Basalt columns stand in a cliff along the left and as stacks out in the water; on the right a
river of lava runs down to a delta and pours into the surf in towering plumes of steam.  We hover over the
waterline while a wave rises in front of us, its lip written with a line of this file, backlit by the sunrise;
it breaks, we rise and turn toward the lava, and a wave hits the delta and explodes into steam lit gold from
inside.  We fly into the steam, which becomes the mist of the next world.

  the land      typeset from a height field: black sand, hexagonal columns (each column its own height), sea stacks,
                a lava field whose crust is cracked into cells that glow, the delta, a volcano on the horizon
  the lava      the river's glyphs are its own light, the text flowing downhill; it lights the steam and the cliffs
  the sea       a moving mirror with rows of code riding the swell, and the surf: crest sheets of glyphs that rise,
                pitch forward and collapse into foam and spray
  the steam     plumes of soft glyphs rising, lit orange from below by the lava and gold on top by the sun
"""
import functools, math
import numpy as np
import cv2
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, mirror, dome, particles, material
from ..engine.raster import Glyphs, concat
from ..engine.shot import Frame
from .. import journey as J
from . import glacier

FILE = "world/volcano.py"
LAVA = S.lin("#ff5a14"); LAVA_HOT = S.lin("#ffc05a"); LAVA_DEEP = S.lin("#c01c08")
SUN = S.lin("#ffb866"); SKY_FILL = S.lin("#7d8cff")
BASALT = S.lin("#3b3f4a"); SAND = S.lin("#2a2a30")
SEA = S.lin("#0d6f74"); SEA_DEEP = S.lin("#062a3a"); FOAM = S.lin("#f2f7ff")
STEAM = S.lin("#dfe3ea")
DELTA = np.array([31.0, 0.0, 96.0])               # where the lava meets the sea
T_STRIKE = 11.9                                   # a wave hits the lava (the hero moment)
T_MACRO = 8.9                                     # the wave we read
SUN_EL = 5.0


def sun_dir():
    return glacier.sun_dir(SUN_EL)


def camera(t):
    return glacier.camera(t)


# ---- the land ------------------------------------------------------------------------------------------------------
@njit(fastmath=True)
def hexcell(x, z, size):
    """centre of the hexagonal column containing (x, z) and the distance to its edge"""
    q = (0.57735 * x - 0.33333 * z) / size; r = 0.66667 * z / size
    cx = q; cz = r; cy = -q - r
    rx = round(cx); rz = round(cz); ry = round(cy)
    dx = abs(rx - cx); dz = abs(rz - cz); dy = abs(ry - cy)
    if dx > dy and dx > dz: rx = -ry - rz
    elif dy > dz: ry = -rx - rz
    else: rz = -rx - ry
    hx = size * 1.7320508 * (rx + rz / 2.0); hz = size * 1.5 * rz
    return hx, hz


@njit(fastmath=True)
def height(x, z):
    # the beach: from the glacier's foot down to the waterline, then the sea floor
    h = 1.1 - 0.17 * (z - glacier.MOUTH_Z) + 0.15 * N.noise2(x * 0.1, z * 0.1, 51)
    # the basalt cliff on the left: hexagonal columns, each its own height
    cliff = 26.0 * min(max((-x - 16.0 + 4.0 * N.noise2(z * 0.03, 1.0, 52)) / 10.0, 0.0), 1.0)
    if cliff > 0.0:
        hx, hz = hexcell(x, z, 1.5)
        cliff *= 0.95 + 0.05 * (N.noise2(hx * 1.7, hz * 1.7, 53) + 0.5) + 0.04 * N.noise2(hx * 0.2, hz * 0.2, 60)
        cliff += 3.0 * N.noise2(hx * 0.05, hz * 0.05, 54)
        h = max(h, cliff)
    # sea stacks: columns of basalt standing in the surf
    for k in range(3):
        sx = -21.0 - 6.0 * k; sz = 118.0 + 15.0 * k
        d = math.sqrt((x - sx) ** 2 + (z - sz) ** 2)
        if d < 7.0:
            hx, hz = hexcell(x, z, 1.1)
            s = (38.0 - 7.0 * k) * (0.94 + 0.06 * (N.noise2(hx * 2.1, hz * 2.1, 55) + 0.5)) * (1.0 - 0.25 * (d / 7.0) ** 2)
            h = max(h, s * min((7.0 - d) / 2.0, 1.0))
    # the lava field on the right, rising inland, with the delta pushed out into the sea
    lf = min(max((x - 18.0) / 14.0, 0.0), 1.0) * min(max((z - 50.0) / 10.0, 0.0), 1.0)
    if lf > 0.0:
        rough = 0.6 * N.fbm2(x * 0.15, z * 0.15, 3, 56)
        field = 2.0 + 0.04 * (x - 20.0) + 0.05 * max(z - 100.0, 0.0) + rough
        h = max(h, field * lf - 3.0 * (1.0 - lf))
    dd = math.sqrt((x - DELTA[0]) ** 2 / 1.6 + (z - DELTA[2] + 4.0) ** 2)
    if dd < 12.0:
        h = max(h, 2.6 * min((12.0 - dd) / 6.0, 1.0) + 0.4 * N.noise2(x * 0.3, z * 0.3, 57) - 0.6)
    # the volcano on the horizon
    vd = math.sqrt((x - 700.0) ** 2 + (z - 1400.0) ** 2)
    h = max(h, 420.0 * math.exp(-(vd / 520.0) ** 1.6) - 40.0 + 30.0 * N.fbm2(x * 0.004, z * 0.004, 3, 58))
    return h


@njit(fastmath=True)
def lava(x, z):
    """0..1: how much of the ground here is molten -- a river winding down to the delta, and glowing cracks"""
    # the river's centre line runs from inland (110, 140) to the delta
    t = min(max((x - DELTA[0]) / 80.0, 0.0), 1.0)
    cx = DELTA[0] + 80.0 * t; cz = DELTA[2] + 44.0 * t + 6.0 * math.sin(t * 7.0)
    d = math.sqrt((x - cx) ** 2 + (z - cz) ** 2)
    river = min(max((3.2 + 1.5 * t - d) / 1.5, 0.0), 1.0) * (1.0 if x > DELTA[0] - 6.0 else 0.0)
    f1, f2 = N.worley2d(x * 0.35, z * 0.35, 59)
    crack = min(max(1.0 - (f2 - f1) / 0.12, 0.0), 1.0) * min(max((x - 22.0) / 6.0, 0.0), 1.0) * min(max((z - 60.0) / 8.0, 0.0), 1.0)
    return max(river, 0.55 * crack * math.exp(-max(d - 4.0, 0.0) / 25.0))


@njit(fastmath=True)
def sdf(x, y, z):
    return (y - height(x, z)) * 0.45


@njit(fastmath=True)
def sea_sdf(x, y, z):
    return y


def references():
    ts = [4.0, 5.0, 6.0, 6.6, 7.0, 7.4, 7.8, 8.2, 8.6, 9.0, 9.4, 9.8, 10.2, 10.6, 11.0, 11.4, 11.8, 12.2, 12.6, 13.0,
          13.4, 13.8, 14.2, 14.6]
    return [camera(t) for t in ts]


BANDS = [(0.0, 5.0, 12.0), (5.0, 20.0, 8.5), (20.0, 90.0, 6.5), (90.0, 500.0, 5.0), (500.0, 9000.0, 3.8)]


@functools.lru_cache(maxsize=1)
def land():
    T = typeset.typeset("volcano", sdf, references(), BANDS, typeset.source_key(sdf, height, hexcell, references, BANDS, DELTA),
                        tmax=9000.0, step=0.6, ao_scale=2.0, suns=[sun_dir()], shadow_max=300.0,
                        keep=lambda P, Nn: P[:, 1] > 0.02)
    P = T["P"].astype(np.float64)
    T["lava"] = np.array([lava(x, z) for x, z in zip(P[:, 0], P[:, 2])], np.float32)
    T["flowpos"] = np.hypot(P[:, 0] - DELTA[0], P[:, 2] - DELTA[2]).astype(np.float32)
    return T


@functools.lru_cache(maxsize=1)
def sea():
    return typeset.typeset("volcano_sea", sea_sdf, references(), BANDS, typeset.source_key(sea_sdf, references, BANDS, height),
                           tmax=9000.0, step=1.0, ao_scale=0.5,
                           keep=lambda P, Nn: np.array([height(x, z) < -0.05 for x, z in zip(P[:, 0], P[:, 2])]))


def warm():
    land(); sea(); hero_text()


def lava_lights(t):
    """the lava as a handful of point lights (position, power) for the steam, the surf and the cliffs"""
    s = np.linspace(0, 1, 9)
    P = np.stack([DELTA[0] + 80 * s, 1.5 + 0 * s, DELTA[2] + 44 * s + 6 * np.sin(s * 7)], -1)
    flick = 1 + 0.15 * np.sin(t * 7.0 + s * 9)
    Phi = (LAVA[None] * 0.7 + LAVA_HOT[None] * 0.3) * (300.0 * (1.4 - s) * flick)[:, None]
    burst = strike(t)
    P = np.vstack([P, DELTA + np.array([0, 4.0, 2.0])])
    Phi = np.vstack([Phi, (LAVA_HOT * 4000.0 * burst)[None]])
    return P, Phi


def strike(t):
    """the wave meets the lava: a flash and a swelling, decaying glow"""
    x = t - T_STRIKE
    return float(np.where(x < 0, 0.0, (1 - np.exp(-x / 0.06)) * np.exp(-x / 0.9)))


def light_from(P, LP, LPhi, Nn=None):
    E = np.zeros((len(P), 3), np.float32)
    for k in range(len(LP)):
        d = LP[k][None] - P; r2 = (d ** 2).sum(1) + 4.0
        c = 1.0 if Nn is None else np.clip((d * Nn).sum(1) / np.sqrt(r2), 0, 1) * 0.8 + 0.2
        E += (LPhi[k][None] * (c / r2)[:, None]).astype(np.float32)
    return E


def land_glyphs(t, cam):
    T = land(); idx = kit.select(T, cam)
    P = T["P"][idx].astype(np.float64); Nn = T["N"][idx]; ao = T["ao"][idx]; lv = T["lava"][idx]
    sd = sun_dir()
    cs = np.clip(Nn @ sd, 0, 1) * T["sun0"][idx]
    sky = np.clip(0.5 + 0.5 * Nn[:, 1], 0, 1)
    wet = np.exp(-np.clip(P[:, 1], 0, 9) / 0.25)                   # the sand at the waterline is wet and shines
    alb = np.where(P[:, 1] > 6.0, 1.0, 0.0)[:, None] * BASALT[None] + np.where(P[:, 1] > 6.0, 0.0, 1.0)[:, None] * SAND[None]
    LP, LPhi = lava_lights(t)
    E = (SUN[None] * 2.6 * cs[:, None] + SKY_FILL[None] * 0.12 * sky[:, None] * ao[:, None]
         + light_from(P, LP, LPhi, Nn) * 0.05)
    rad = alb * E * (1 + 0.6 * wet)[:, None]
    # the lava: its own light, flowing -- the brightness travels downhill with the text
    flow = T["flowpos"][idx] + 2.2 * t
    pulse = 0.65 + 0.35 * N.vnoise2(flow * 0.25, P[:, 2] * 0.02, 61)
    heat = lv * pulse
    emit = (LAVA_DEEP[None] * 0.6 + LAVA[None] * 1.4 * heat[:, None] + LAVA_HOT[None] * 1.8 * heat[:, None] ** 3) * heat[:, None] * 3.0
    rad = rad * (1 - lv[:, None]) + emit
    ch, cl = kit.text(T, "volcano", FILE)
    rad = rad * kit.syntax_tint(cl[idx], 0.15)
    lum = rad.mean(1)
    return Glyphs(P, T["em"][idx], rad.astype(np.float32), 1.0, kit.weight(lum, -2.4, 0.4), ch[idx], mode=2,
                  u=T["U"][idx], v=T["V"][idx], nrm=Nn, target=T["target"][idx])


# ---- the sea -------------------------------------------------------------------------------------------------------
SWELL = mirror.waves(14, 0.25, 22.0, 0.010, 180.0, 35.0, 821)


def sea_glyphs(t, cam, ref):
    """rows of code riding the swell, each glyph showing what its own tilted face reflects"""
    T = sea(); idx = kit.select(T, cam)
    if len(idx) == 0: return None
    P = T["P"][idx].astype(np.float64)
    hs = mirror.heights(SWELL, P[:, 0], P[:, 2], t, T["em"][idx].astype(np.float64) * 1.5)
    P[:, 1] = hs[:, 0]
    nrm = np.stack([-hs[:, 1], np.ones(len(P)), -hs[:, 2]], -1); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    o = np.asarray(cam.pos); d = P - o; dist = np.linalg.norm(d, axis=1); d /= dist[:, None]
    dn = (d * nrm).sum(1); r = d - 2 * dn[:, None] * nrm
    r[:, 1] *= -1
    sx, sy, _ = cam.project(o + r * 1e6)
    sc = ref.shape[1] / S.W
    col = kit.sample(ref, sx * sc - 0.5, sy * sc - 0.5)
    F = 0.02 + 0.98 * (1 - np.clip(-dn, 0, 1)) ** 5
    glint = np.clip(r @ np.array([sun_dir()[0], -sun_dir()[1], sun_dir()[2]]), 0, 1) ** 400 * 40.0
    col = col * (F * 1.4)[:, None] + SEA[None] * 0.02 + SUN[None] * glint[:, None] * F[:, None]
    ch, cl = kit.text(T, "volcano_sea", FILE)
    lum = col.mean(1)
    return Glyphs(P, T["em"][idx], col.astype(np.float32), 0.85, kit.weight(lum, -2.4, 0.3), ch[idx], mode=2,
                  u=np.tile([1.0, 0, 0], (len(P), 1)), v=np.cross(nrm, [1.0, 0, 0]), target=T["target"][idx])


# the surf: (time the crest is at z_ref, z_ref, speed m/s toward the shore, height, phase)
WAVES = [(8.9, 42.6, 1.6, 1.55, 0.0), (5.6, 58.0, 3.2, 1.3, 1.3), (11.0, 60.0, 3.0, 1.4, 2.1), (13.6, 64.0, 3.2, 1.2, 0.7),
         (10.6, 76.0, 3.4, 1.0, 2.9)]
SHORE = 38.5                                      # where the waves break


@functools.lru_cache(maxsize=1)
def hero_text():
    A = kit.atl()
    ids, cl, body = material.line(FILE, "crest = swell * (1 + fold)", A)
    return ids, cl, body


def crest(t, j, cam, fine):
    """one wave's crest sheet: glyph rows along the crest line over a profile that rises, pitches and breaks"""
    t0, z0, c, A0, ph = WAVES[j]
    zc = z0 - c * (t - t0)
    if zc < SHORE - 6.0 or zc > 160.0: return None
    shoal = float(N.ss(-(zc - SHORE), -30.0, -2.0))                # it grows as it nears the bar
    brk = float(N.ss(-(zc - SHORE), -0.5, 3.0))                    # and breaks over it
    swell = A0 * (0.35 + 0.65 * shoal)
    fold = 0.9 * brk
    crest = swell * (1 + fold)
    if fine:
        x0 = cam.pos[0]; em = 0.11 if j == 0 else 0.05
        xs = x0 + np.arange(-110, 110) * 0.6 * em
        rows = np.linspace(-1.0, 1.0, 34)
    else:
        em = 0.32; xs = np.arange(-70.0, 90.0, 0.6 * em)
        rows = np.linspace(-1.0, 1.0, 12)
    X, R = np.meshgrid(xs, rows)
    X, R = X.ravel(), R.ravel()
    zl = zc + 1.2 * np.sin(X * 0.045 + ph) + 0.4 * np.sin(X * 0.13 + 2 * ph)
    # the profile: the back is long, the face steep; breaking throws the lip forward and down
    s = R * np.where(R < 0, 2.6, 1.1) * (1 + swell * 0.3)
    y = crest * np.exp(-(s / (1.1 + 0.6 * (R < 0))) ** 2)
    lip = np.clip(R * 3.0 + 0.3, 0, 1) * brk
    s = s - 1.4 * lip * crest * brk
    y = y - lip * crest * 1.1 * brk ** 2
    P = np.stack([X, np.maximum(y, 0.0) + 0.02, zl - s], -1)
    # keep the crest off the beach and out of the lava
    hz = np.array([height(px, pz) for px, pz in zip(P[::7, 0], P[::7, 2])])
    ok = np.repeat(hz < 0.3, 7)[:len(P)]
    if fine: ok &= np.abs(X - cam.pos[0]) < 60
    P = P[ok]; R_ = R[ok]; X_ = X[ok]; lip = lip[ok]; y = y[ok]
    if len(P) == 0: return None
    nrm = np.stack([np.zeros(len(P)), np.ones(len(P)), np.clip(R_ * 1.5, -1.5, 1.5)], -1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    sd = sun_dir()
    thin = np.exp(-((R_ - 0.05) / 0.25) ** 2)                      # the thin top of the crest: the sun shines through it
    back = np.exp(-((R_ - 0.2) / 0.45) ** 2)[:, None]             # light through the face, from the sun behind it
    col = (SEA[None] * (0.6 + 5.0 * thin[:, None] + 2.0 * back) * (SUN[None] * 1.6 + 0.3) + SEA_DEEP[None] * 0.4
           + SUN[None] * 0.8 * thin[:, None]) * (0.5 + 0.5 * shoal)
    foam = np.clip(lip * 1.4 + brk * np.exp(-((R_ - 0.1) / 0.3) ** 2), 0, 1)
    col = col * (1 - foam[:, None]) + FOAM[None] * 1.3 * foam[:, None]
    tp, _ = material.tape(FILE, kit.atl())
    ids, cl, body = hero_text()
    k = np.round((X_ - cam.pos[0] * 0) / (0.6 * em)).astype(np.int64)
    rr = np.round((R_ + 1) * 20).astype(np.int64)
    cid = tp[(rr * 7919 + k + j * 101) % len(tp)]
    if j == 0 and fine:                                            # the lip of the wave we read is the hero line
        top = np.abs(R_ - rows[np.argmin(np.abs(rows - 0.06))]) < 1e-6
        m = np.mod(k, len(ids) + 4)                                 # the line, repeated along the lip, four spaces apart
        cid = np.where(top, np.where(m < len(ids), ids[np.minimum(m, len(ids) - 1)], -1), cid)
        col[top] = col[top] * 0.4 + (S.lin("#eafffb") * 2.2 * (0.6 + 0.6 * float(np.exp(-((t - T_MACRO) / 0.7) ** 2))))[None]
    ok = cid >= 0
    u = np.tile([1.0, 0, 0], (ok.sum(), 1))
    hero = (top[ok] if (j == 0 and fine) else np.zeros(ok.sum(), bool))
    near = N.ss(np.linalg.norm(P[ok] - np.asarray(cam.pos)[None], axis=1), 1.2, 3.0).astype(np.float32)   # no wall of giant letters as a crest passes the lens
    g = Glyphs(P[ok], np.full(ok.sum(), em), (col[ok] * near[:, None]).astype(np.float32), near,
                  kit.weight(col[ok].mean(1), -2.2, 0.3), cid[ok], mode=2, u=u, v=np.cross(nrm[ok], u), nrm=nrm[ok],
                  vel=np.tile([0, 0, -c], (ok.sum(), 1)))
    g.hero = hero
    return g


def surf(t, cam):
    """the crests (solid), and the line on the lip we read, drawn as light over its own crest so it stays legible"""
    gs, heroes = [], []
    for j in range(len(WAVES)):
        g = crest(t, j, cam, fine=(j == 0 and abs(t - T_MACRO) < 2.2))
        if g is None: continue
        if g.hero.any():
            heroes.append(g.take(g.hero)); g = g.take(~g.hero)
        gs.append(g)
    main = concat(gs) if gs else None
    hero = heroes[0] if heroes else None
    if hero is not None:
        hero.pos = hero.pos + np.array([0, 0.03, -0.04])
    return main, hero


def spray(t, cam, A):
    """spray and foam thrown up where the waves break, and the burst when a wave hits the lava"""
    out = []
    ch, _ = material.stream(FILE, A)
    for j, (t0, z0, c, A0, ph) in enumerate(WAVES):
        tb = t0 + (z0 - SHORE - 0.5) / c                           # when this wave breaks
        age = t - tb
        if not (-0.2 < age < 2.5): continue
        n = 1800
        r = N.rand(n, 8100 + j); r2 = N.rand(n, 8200 + j); r3 = N.rand(n, 8300 + j)
        x = cam.pos[0] + (r - 0.5) * 50.0
        a = np.clip(age - r3 * 0.4, 0, None)
        v0 = 2.5 + 3.5 * r2
        P = np.stack([x + 0.3 * np.sin(r * 40), 0.8 + v0 * a - 4.9 * a * a, SHORE - 0.8 - c * a - 1.5 * r3], -1)
        live = (a > 0) & (P[:, 1] > 0) & (age - r3 * 0.4 > 0)
        V_ = np.stack([np.zeros(n), v0 - 9.8 * a, np.full(n, -c)], -1)
        col = FOAM[None] * (0.9 * np.exp(-a / 0.8))[:, None] + SUN[None] * 0.4
        g = Glyphs(P[live], np.full(live.sum(), 0.03), col[live].astype(np.float32), 1.0, 0.5,
                   ch[np.nonzero(live)[0] % len(ch)], vel=V_[live])
        out.append(g)
    b = t - T_STRIKE
    if -0.05 < b < 3.0:                                            # the strike: an eruption of spray and steam
        n = 5000
        r = N.rand(n, 8400); r2 = N.rand(n, 8401); r3 = N.rand(n, 8402)
        dirs = np.stack([np.cos(r * 6.283) * (0.3 + r2), 1.2 + r3 * 1.5, np.sin(r * 6.283) * (0.3 + r2)], -1)
        a = np.clip(b - r3 * 0.2, 0, None)
        sp = 14.0 * (0.4 + r2)
        drag = (1 - np.exp(-a * 1.6)) / 1.6
        P = DELTA[None] + np.array([0, 1.0, -3.0]) + dirs * (sp * drag)[:, None] + np.array([0, -1.5, 0]) * a[:, None] ** 2
        V_ = dirs * (sp * np.exp(-a * 1.6))[:, None]
        heat = np.exp(-a / 0.7)
        col = (STEAM[None] * (0.6 + 0.6 * r2[:, None]) * 0.8 + LAVA_HOT[None] * 4.0 * heat[:, None]) * np.exp(-a / 2.2)[:, None]
        live = a > 0
        out.append(Glyphs(P[live], (0.05 + 0.2 * a[live]), col[live].astype(np.float32), 1.0, 0.45,
                          ch[(np.nonzero(live)[0] * 7) % len(ch)], vel=V_[live]))
    return concat(out)


def steam(t, cam, A):
    """the plumes over the delta: soft glyphs rising and spreading, lit by the lava below and the sun above"""
    n = 16000
    r = N.rand(n, 8500); r2 = N.rand(n, 8501); r3 = N.rand(n, 8502)
    life = 9.0
    age = np.mod(t / life + r, 1.0) * life                          # each puff is born, rises and thins, forever
    src = DELTA[None] + np.stack([(r2 - 0.5) * 18.0, np.zeros(n), (r3 - 0.5) * 8.0 - 2.0], -1)
    rise = 3.0 + 2.5 * r3
    P = src + np.stack([1.2 * age, rise * age - 0.06 * age * age, 0.6 * age], -1)
    k = np.arange(n) * 0.11
    sw = 1.0 + 0.6 * age
    P[:, 0] += sw * 2.2 * N.vnoise2(k, np.full(n, t * 0.3) + r * 9, 8510)
    P[:, 2] += sw * 2.2 * N.vnoise2(k + 5, np.full(n, t * 0.3) + r * 9, 8511)
    P[:, 1] += sw * 1.2 * N.vnoise2(k + 9, np.full(n, t * 0.3) + r * 9, 8512)
    burst = strike(t)
    if t > T_STRIKE:
        b = t - T_STRIKE
        boost = 1 - np.exp(-b * 2.0)
        P = P + (P - DELTA[None]) * (0.35 * boost * np.exp(-age / 4.0))[:, None]
    dens = np.sin(np.pi * age / life) ** 0.7 * (0.5 + 0.5 * r2)
    LP, LPhi = lava_lights(t)
    E = light_from(P, LP, LPhi) * 0.08
    top = np.clip((P[:, 1] - 4.0) / 30.0, 0, 1)
    rim = np.clip(np.abs(r2 - 0.5) * 2.2, 0, 1) ** 2                 # the plume's edges catch the sun, its core is dark
    col = (STEAM[None] * (0.04 + 0.30 * top[:, None] + 0.5 * rim[:, None]) * SUN[None] * 1.3 + E * STEAM[None]) * dens[:, None]
    em = 0.45 + 0.25 * age
    vel = np.tile([1.2, 3.5, 0.6], (n, 1))
    ch, _ = material.stream(FILE, A)
    near = N.ss(np.linalg.norm(P - np.asarray(cam.pos)[None], axis=1), 3.0, 12.0)          # no puffs smeared over the lens
    return Glyphs(P, em, (col * near[:, None]).astype(np.float32), 0.8 * dens * near, 0.25, ch[(np.arange(n) * 3) % len(ch)], vel=vel)


def sky_shade(D, t):
    """sunrise over the sea: deep violet overhead, rose and gold at the horizon, the sun and its glow, clouds lit
    from below"""
    y = D[:, 1]; sd = sun_dir()
    c = np.clip(D @ sd, -1, 1)
    el = np.clip(y, -0.2, 1)
    zen = S.lin("#20265e"); mid = S.lin("#7a5a9e"); hor = S.lin("#ff9a6b")
    k = N.ss(el, 0.0, 0.45)[:, None]
    base = hor[None] * (1 - k) + (mid[None] * (1 - N.ss(el, 0.1, 0.8)[:, None]) + zen[None] * N.ss(el, 0.1, 0.8)[:, None]) * k
    glow = (np.exp((c - 1) * 40.0) * 3.0 + np.exp((c - 1) * 6.0) * 0.35)[:, None] * SUN[None]
    disc = (c > np.cos(np.radians(0.9))).astype(np.float64)[:, None] * S.lin("#fff1d0")[None] * 30.0
    u = D[:, 0] / np.maximum(y + 0.08, 0.03); w = D[:, 2] / np.maximum(y + 0.08, 0.03)
    cl = N.vfbm2(u * 0.6 + t * 0.03, w * 0.6, 5, 8601)
    cloud = N.ss(cl, -0.02, 0.28) * N.ss(el, 0.01, 0.1) * (1 - N.ss(el, 0.4, 0.9))
    lit = (SUN[None] * 1.6 * (0.3 + np.exp((c - 1) * 4.0)[:, None]) + S.lin("#ff6f91")[None] * 0.25)
    col = base * 0.32 * (1 - 0.6 * cloud[:, None]) + cloud[:, None] * lit * 0.5 + glow * 0.6 + disc
    below = (y < 0)[:, None]
    return np.where(below, SEA_DEEP[None] * 0.3, col)


def fog(t=0.0):
    """sea mist; on the way out we rise into the plume and it closes round us, grey-green, the terraces' monsoon"""
    w = float(N.sss(t, 13.1, 14.5))
    amb = S.lin("#8f7fb8") * 0.30 * (1 - w) + S.lin("#a3b5ad") * 0.34 * w
    return V.Fog(a=0.010, y0=0.0, Hs=10.0, b=0.0008 + 0.05 * w, amb=tuple(amb.tolist()), sun=tuple(sun_dir()),
                 sun_col=tuple((SUN * 0.10).tolist()), g=0.75, far=6000.0)


def look(t):
    b = strike(t)
    return dict(exposure=1.55 - 0.25 * b, bloom=0.08 + 0.06 * b, halation=0.12, streaks=0.10, sat=1.12, contrast=1.08,
                tint=(1.02, 0.99, 0.98), shadows=(0.90, 0.96, 1.12), highlights=(1.08, 1.0, 0.90), vignette=0.30)


def draw(fr, t, cam, A, ref=None, mirrored=False):
    """everything above the water, into the frame fr"""
    f = (lambda g: None if g is None else g.mirrored()) if mirrored else (lambda g: g)
    fr.add(f(land_glyphs(t, cam)), solid=True, max_sub=12)
    fr.add(f(steam(t, cam, A)), solid=False, max_sub=6, soft=1.6, gas=14.0)
    fr.add(f(dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.5, el_min=-0.05)), solid=False, fogged=False, max_sub=6)
    sp = spray(t, cam, A)
    if sp is not None: fr.add(f(sp), solid=False, max_sub=16)
    s, h = surf(t, cam)
    if s is not None and not mirrored: fr.add(s, solid=True, max_sub=12)
    if h is not None and not mirrored: fr.add(h, solid=False, max_sub=16)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fg = fog(t)
    mf = Frame(cam, cam0, cam1, A, scale=0.5, fog=fg)
    draw(mf, t, cam, A, mirrored=True)
    ref, _ = mf.render()
    fr = Frame(cam, cam0, cam1, A, fog=fg)
    draw(fr, t, cam, A)
    fr.add(sea_glyphs(t, cam, ref), solid=False, max_sub=8)
    img, zb = fr.render(body=0.25)
    img, wet = mirror.reflect(img, ref, t, cam, zb, SWELL, 0.0, 0.02, SEA_DEEP * 0.08, smear=10.0)
    img = img + V.air(mirror.plane_depth(cam, zb, 0.0), cam, fg)
    # the low sun through the sea mist and the steam
    bright = np.maximum(img - 2.0, 0)
    img = img + V.shafts(bright, cam, light_dir=sun_dir(), steps=40, decay=0.96, reach=0.8, strength=0.35)
    # the lava's own glow in the air
    return img
