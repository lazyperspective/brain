"""kyoto.py -- KYOTO IN THE RAIN (7 to 14 s): a night path through a tunnel of vermilion gates.

The fjord's rain is still falling when we look down: we are on a stone path climbing through a thousand gates, as on
the mountain of Inari, and the camera glides through them.  Everything here is this file:

  the gates     two pillars and two beams each, typeset in vermilion code; the pillars carry a gilded inscription
                written top to bottom, as on a real torii: the lines of this file that begin with '#:'
  the lanterns  paper lanterns hanging from every third gate, glyph shells burning amber; they are the only lights,
                and light.irradiance carries their light onto the gates, the stones, the rain and the petals
  the path      wet stone, rows of code, and puddles that mirror the whole tunnel (the water mirror, gently shivering)
  the rain      lit only where a lantern reaches it
  the petals    cherry blossom drifting through the light
  the air       lantern light in the wet air: a halo round every lamp (closed-form airlight, light.inscatter)
At the top of the path the last gate holds a great lantern; we glide into its paper until its light fills the frame,
and that light becomes the moon over the desert.

#: for gate in path: walk_through(gate)
#: light = sum(lantern.glow for lantern in gates)
#: while it_rains(): reflect(world)
#: petals = [code for code in blossom]
#: every gate is a line of this file
#: return home

The film's own motion here: lantern flames flicker and the gates breathe with them; the lanterns sway on their cords,
and at 9.75 s a gust swings them hard and throws a burst of petals through the tunnel; rain falls in two layers and
every drop that hits a puddle throws a crown and a ring of light; petals spin in the camera's wake; steam rolls low
along the stones; out on the terrace the eaves of the pagoda are hung with lanterns and the temple bell is struck.
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, noise as N, compose as C, forms as Fm
from ..engine.camera import Camera
from . import water, rain, sky

NGATES = 11
GZ0, GDZ = 1.0, 2.1                                # first gate, spacing (m); then the path opens onto a terrace
LAST_GATE = 35.75                                  # one more gate at the top, holding the great lantern
PAGODA = np.array([-14.0, 0.0, 62.0])              # revealed across the terrace, black against the sky
HALF = 1.30                                        # pillar centres at x = +-HALF
BIG_Z = 36.35                                      # the great lantern at the top of the path (x set by the path)
HEADING = np.tan(np.radians(20.0))                 # after the terrace the path bears left, toward the pagoda
VERMILION = S.lin("#e63a16")
GOLD = S.lin("#ffc760")
AMBER = S.lin("#ffa040")
PETAL = S.lin("#ffb7d0")
SKY_TOP, SKY_BOT = S.lin("#05061a"), S.lin("#0b0a1c")
FILL = S.lin("#7d8cff") / S.lin("#7d8cff").mean()
LOOK = dict(exposure=1.9, halation=0.16)
DENS = (0.012, 4.0, 0.003, 60.0)


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


@functools.lru_cache(maxsize=1)
def _walk():
    """distance walked: speed eases from 1.5 to 4.9 m/s over the first 1.8 s (smootherstep), integrated"""
    us = np.linspace(-1.0, 9.0, 10001)
    v = 1.5 + 3.4 * N.sss(us, 0.0, 1.8)
    return us, np.concatenate([[0.0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(us))]) - np.interp(0.0, us, np.concatenate([[0.0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(us))]))


def camera(u):
    """glide up the path; at the start we are still looking up into the rain; out of the tunnel the path bears left
    toward the pagoda, and the walk ends at rest before the great lantern"""
    k = N.sss(u, 0.0, 3.0)
    us, d = _walk()
    z = -1.2 + float(np.interp(u, us, d)) + 3.5 * N.sss(u, 6.4, 7.6)
    z = BIG_Z - 1.3 - 0.9 * np.log1p(np.exp(-(z - (BIG_Z - 1.3)) / 0.9))             # come to rest before the paper
    r = N.sss(u, 4.2, 5.6)                                                            # the turn, once, toward the pagoda
    x = float(path_x(z))                                                              # centred between the pillars
    out = N.sss(u, 6.3, 7.5)
    y = 1.30 + 0.45 * out
    pitch = 68.0 * (1 - k) + 2.0 * k + 4.0 * r * (1 - out)
    yaw = -4.0 * (1 - r) - 20.0 * r
    f = 760.0 * np.exp(np.log(1500.0 / 760.0) * N.sss(u, 6.4, 7.8))                   # the lens closes in on the lantern
    return Camera(np.array([float(x), float(y), float(z)]), float(yaw), float(pitch), 0.0, float(f))


BELL = np.array([-10.5, 3.55, 27.0])               # the belfry stands on the terrace, left of the path


TUNNEL_END = 23.6                                 # just past the last gate of the tunnel


def path_x(z):
    """where the path runs at distance z: straight up the middle of the tunnel, then (only once clear of the last
    gate) bearing smoothly left across the terrace, toward the pagoda"""
    q = (np.asarray(z, float) - TUNNEL_END) / 1.5
    return -HEADING * 1.5 * np.log1p(np.exp(np.minimum(q, 40.0))) - HEADING * np.maximum(q - 40.0, 0) * 1.5


BIG = np.array([float(path_x(BIG_Z)), 1.75, BIG_Z])
BELL_STRIKE = 4.55                                 # struck at 10.85 s in the film


def cams(u):
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera(u), camera(u - dt), camera(u + dt)


def inscriptions():
    lines = material.corpus().lines[material.corpus().index_of("world/kyoto.py")]
    return [l.strip()[2:].strip() for l in lines if l.strip().startswith("#:")]


@functools.lru_cache(maxsize=1)
def build():
    """every glyph slot of the gates, the lanterns and the forest, and what kind of thing each is"""
    parts, kinds, lids = [], [], []
    def add(form, kind, lid=-1): parts.append(form); kinds.append(np.full(len(form[0]), kind)); lids.append(np.full(len(form[0]), lid))
    em = 0.055
    lanterns = []
    for g in range(NGATES + 1):
        z = GZ0 + g * GDZ if g < NGATES else LAST_GATE
        gx = 0.0 if g < NGATES else BIG[0]
        for sx in (-1, 1):
            add(Fm.cylinder((gx + sx * HALF, 0.0, z), 0.15, 3.25, em), 0)
        # kasagi (top beam, ends lifting) and nuki (tie beam): front, back and underside
        for y0, y1, w, d in ((3.22, 3.62, 1.95, 0.17), (2.74, 2.92, 1.62, 0.08)):
            for zf, u_ in ((z - d, (1, 0, 0)), (z + d, (-1, 0, 0))):
                P, U, V, N_ = Fm.plane((gx + (-w if u_[0] > 0 else w), y1, zf), u_, (0, -1, 0), 2 * w, y1 - y0, em)
                P[:, 1] += 0.14 * (np.abs(P[:, 0] - gx) / w) ** 3 * (y0 > 3)
                add((P, U, V, N_), 1 if y0 > 3 else 0)
            add(Fm.plane((gx - w, y0, z - d), (1, 0, 0), (0, 0, 1), 2 * w, 2 * d, em), 0)
        if g < NGATES:
            side = 0.82 if g % 2 == 0 else -0.82
            c = np.array([side, 2.30, z]); lanterns.append(c)
            add(Fm.ellipsoid(c, 0.17, 0.25, 0.026, cap=0.08), 2, len(lanterns) - 1)
    posts = [(float(path_x(z)) + sx, z) for z in (24.0, 27.0, 30.0, 33.0) for sx in (-1.9, 1.9)]
    posts += [(BELL[0] + 1.3, BELL[2] - 1.3), (BELL[0] - 1.3, BELL[2] - 1.3)]       # and at the belfry
    for x, z in posts:                                             # lanterns on posts along the terrace
        c = np.array([x, 1.35, z]); lanterns.append(c)
        add(Fm.ellipsoid(c, 0.14, 0.2, 0.024, cap=0.08), 2, len(lanterns) - 1)
        add(Fm.cylinder((x, 0.0, z), 0.05, 1.12, 0.03), 4)
    lanterns.append(BIG)
    add(Fm.ellipsoid(BIG, 0.46, 0.56, 0.030, cap=0.06), 3, len(lanterns) - 1)
    # the belfry on the terrace: four posts, a roof, and its bronze bell (kind 5), which swings
    for dx in (-0.9, 0.9):
        for dz in (-0.9, 0.9):
            add(Fm.cylinder((BELL[0] + dx, 0.0, BELL[2] + dz), 0.09, 3.6, 0.045), 0)
    for zf, u_ in ((BELL[2] - 1.15, (1, 0, 0)), (BELL[2] + 1.15, (-1, 0, 0))):
        add(Fm.plane((BELL[0] + (-1.6 if u_[0] > 0 else 1.6), 4.25, zf), u_, (0, -1, 0), 3.2, 0.7, 0.05), 1)
    add(Fm.ellipsoid(BELL + np.array([0.0, -0.55, 0.0]), 0.42, 0.62, 0.032, cap=0.0), 5)
    # the gilded inscription: a column of upright letters down the front of every left pillar, a few gates apart
    words = inscriptions(); ins_P, ins_k = [], []
    for g in range(NGATES):
        for side in (-1, 1):
            z = GZ0 + g * GDZ - 0.156; text = words[(2 * g + (side > 0)) % len(words)]
            for i, ch in enumerate(text[:34]):
                if ch != " ": ins_P.append((side * HALF, 2.80 - i * 0.078, z)); ins_k.append(ch)
    # the forest beyond: tall dark cedars on both sides
    for k in range(70):
        sx = -1 if k % 2 else 1
        x = sx * (2.6 + 9 * N.rand(70, 1401)[k]); z = -3 + 45 * N.rand(70, 1402)[k]
        if sx < 0 and z > 19.0: continue                           # the trees part on the left: the view opens
        add(Fm.cylinder((x, 0.0, z), 0.35 + 0.2 * N.rand(70, 1403)[k], 16.0, 0.09), 4)
    P, U, V, N_ = Fm.join(*parts); kind = np.concatenate(kinds); lid = np.concatenate(lids)
    return P, U, V, N_, kind, np.array(lanterns), np.array(ins_P), ins_k, lid


GUST = 3.45                                         # the gust, at 9.75 s in the film


def gust(u):
    return float(N.ss(u, GUST - 0.15, GUST + 0.15) * (1 - N.ss(u, GUST + 0.6, GUST + 1.9)))


def swing(u):
    """each lantern's swing angle (radians): a breath of wind always, and the gust"""
    *_, L, _, _, _ = build()
    n = len(L); i = np.arange(n)
    amp = (0.05 + 0.32 * gust(u)) * np.where(L[:, 1] < 2.0, 0.25, 1.0)          # lanterns on posts barely move
    amp[-1] *= 0.15                                                              # the great one is heavy
    th = amp * np.sin(2 * np.pi * (0.55 + 0.1 * N.rand(n, 1451)) * u + 6.28 * N.rand(n, 1452)) + 0.12 * gust(u) * (amp > 0.02)
    return th


def pivots():
    *_, L, _, _, _ = build()
    return L + np.where(L[:, 1:2] < 2.0, np.array([0.0, -1.35, 0.0]), np.array([0.0, 0.5, 0.0]))


def rotate_about(P, pivot, th):
    """swing points about their pivot, in the plane across the path (the wind blows across it)"""
    d = P - pivot; c, s_ = np.cos(th), np.sin(th)
    return pivot + np.stack([d[:, 0] * c - d[:, 1] * s_, d[:, 0] * s_ + d[:, 1] * c, d[:, 2]], -1)


def lights(u=0.0):
    """the lanterns: positions (swinging) and radiant power, each flame flickering (the great one burns brightest)"""
    *_, L, _, _, _ = build()
    th = swing(u); pv = pivots()
    Lp = rotate_about(L, pv, th)
    flick = 1 + 0.16 * N.vnoise2(np.arange(len(L)) * 3.1, np.full(len(L), u * 9.0), 1411) + 0.06 * N.vnoise2(np.arange(len(L)) * 1.7, np.full(len(L), u * 23.0), 1412)
    phi = np.broadcast_to(AMBER * 4.5, (len(L), 3)).copy(); phi[-1] *= 4.0
    return Lp, phi * flick[:, None]


def bell_angle(u):
    """the temple bell, struck as we come out onto the terrace, swinging and settling"""
    x = u - BELL_STRIKE
    return float(0.0 if x < 0 else 0.28 * np.exp(-x / 1.6) * np.sin(2 * np.pi * 0.75 * x) * N.ss(x, 0.0, 0.08))


def gate_glyphs(u, cam, A):
    P, U, V, N_, kind, L, insP, insk, lid = build()
    LP, LPhi = lights(u)
    # the lanterns swing on their cords, and the bell in its belfry
    sw = lid >= 0
    if sw.any():
        th = swing(u)[lid[sw]]; pv = pivots()[lid[sw]]
        P = P.copy(); U = U.copy(); V = V.copy(); N_ = N_.copy()
        P[sw] = rotate_about(P[sw], pv, th)
        for arr in (U, V, N_): arr[sw] = rotate_about(arr[sw], np.zeros_like(pv), th)
    bl = kind == 5
    if bl.any():
        ang = bell_angle(u); piv = BELL + np.array([0.0, 0.0, 0.0])
        d = P[bl] - piv; c_, s_ = np.cos(ang), np.sin(ang)
        P[bl] = piv + np.stack([d[:, 0], d[:, 1] * c_ - d[:, 2] * s_, d[:, 1] * s_ + d[:, 2] * c_], -1)
    E = Fm.irradiance(P, N_, LP, LPhi)
    amb = 0.010 * FILL[None] * (0.5 + 0.5 * np.clip(N_[:, 1:2], 0, 1))           # the night sky, cool and faint
    amb = amb + 0.035 * AMBER[None]                                               # and lantern light bounced off everything
    alb = np.where(kind[:, None] == 4, S.lin("#3a3f3a")[None] * 0.5, VERMILION[None] * 0.85)
    alb = np.where(kind[:, None] == 5, S.lin("#b07a3a")[None] * 0.9, alb)                  # bronze
    # black bases on the pillars, black tops on the kasagi, as on a real torii
    dark = ((kind == 0) & (P[:, 1] < 0.42)) | ((kind == 1) & (P[:, 1] > 3.40 + 0.14 * (np.abs(P[:, 0]) / 1.95) ** 3))
    alb = np.where(dark[:, None], np.array([0.035, 0.035, 0.04])[None], alb)          # black lacquer: bases and tops
    rad = alb * (E + amb) / np.pi
    ch, cl = material.stream("world/kyoto.py", A)
    # the lanterns burn: paper glowing amber, with darker ribs every few rows and black caps
    lan = (kind == 2) | (kind == 3)
    rib = 0.75 + 0.25 * np.clip(np.sin(P[:, 1] * 60.0) * 3, 0, 1)
    fl = 1 + 0.16 * N.vnoise2(np.arange(len(L)) * 3.1, np.full(len(L), u * 9.0), 1411) + 0.06 * N.vnoise2(np.arange(len(L)) * 1.7, np.full(len(L), u * 23.0), 1412)
    shiver = np.where(lid >= 0, fl[np.maximum(lid, 0)], 1.0)                                # each flame flickers
    glow = AMBER[None] * (np.where(kind == 3, 9.0, 5.0) * rib * shiver)[:, None]
    rad = np.where(lan[:, None], glow, rad)
    alpha = Fm.facing(P, N_, cam)
    wgt = np.where(lan, 0.6, 0.25 + 0.6 * N.ss(rad.mean(1), 0.005, 0.15))
    g = R.Glyphs(P, np.where(kind == 3, 0.030, np.where(kind == 2, 0.026, np.where(kind == 4, 0.09, 0.055))),
                 (rad * 3.0).astype(np.float32), alpha, wgt, ch[np.arange(len(P)) % len(ch)], mode=2, u=U, v=V)
    # the inscriptions: gold leaf, lit by the lanterns and catching a little of their glow
    ids = A.ids(insk)
    Ei = Fm.irradiance(insP, np.broadcast_to([0, 0, -1.0], insP.shape), LP, LPhi)
    gi = R.Glyphs(insP, np.full(len(insP), 0.070), (GOLD[None] * (Ei / np.pi * 2.6 + 0.12) * 3.0).astype(np.float32),
                  np.ones(len(insP), np.float32), np.full(len(insP), 0.9), ids, mode=2,
                  u=np.broadcast_to([1.0, 0, 0], insP.shape), v=np.broadcast_to([0, -1.0, 0], insP.shape))
    return g, gi, lan


@functools.lru_cache(maxsize=1)
def path_slots():
    """the stone path: rows of code lying on the ground"""
    P, U, V, N_ = Fm.plane((-1.75, 0.0, -3.0), (1, 0, 0), (0, 0, 1), 3.5, 42.0, 0.05)
    V = -V                                                                       # read from the camera's side
    return P, U, V


def puddles(x, z):
    """where the path holds water: (reflectance, roughness, body) per point"""
    p = N.ss(N.vfbm2(x.ravel() / 0.9, z.ravel() / 0.9, 3, 1421).reshape(x.shape), 0.02, 0.22)
    on = 1 - N.ss(np.abs(x), 1.55, 1.9)
    return (0.30 + 0.70 * p) * (0.35 + 0.65 * on), 0.55 * (1 - p), 1.0 - 0.5 * p


def ground_glyphs(u, cam, A):
    P, U, V = path_slots()
    LP, LPhi = lights(u)
    up = np.broadcast_to([0.0, 1.0, 0.0], P.shape)
    E = Fm.irradiance(P, up, LP, LPhi)
    kF, kr, kb = puddles(P[:, 0], P[:, 2])
    # worn stone slabs with dark joints, and moss in the joints and along the edges
    sx, sz = np.mod(P[:, 0] + 1.75, 0.58), np.mod(P[:, 2] + 0.37 * np.floor((P[:, 0] + 1.75) / 0.58), 0.41)
    joint = 1 - N.ss(np.minimum(np.minimum(sx, 0.58 - sx), np.minimum(sz, 0.41 - sz)), 0.0, 0.035)
    slab = 0.75 + 0.5 * N.rand(len(P), 1461) * 0 + 0.35 * N.vnoise2(np.floor((P[:, 0] + 1.75) / 0.58) * 3.1, np.floor(P[:, 2] / 0.41) * 1.7, 1462)
    moss = np.clip(N.ss(N.vfbm2(P[:, 0] / 0.7, P[:, 2] / 0.7, 3, 1463) + 0.5 * joint + 0.6 * N.ss(np.abs(P[:, 0]), 1.2, 1.7), 0.35, 0.8), 0, 1)
    alb = (S.lin("#7a7670")[None] * slab[:, None] * (1 - 0.7 * joint[:, None])) * (1 - moss[:, None]) + S.lin("#3f5a2a")[None] * moss[:, None]
    rad = alb * 0.5 * (E + 0.01 * FILL) / np.pi
    alpha = (1 - 0.85 * (kF - 0.3) / 0.7).clip(0.08, 1)                          # puddles are clear: they show the mirror
    ch, _ = material.stream("world/kyoto.py", A)
    near = np.abs(P[:, 2] - cam.pos[2] - 6) < 26
    return R.Glyphs(P[near], np.full(near.sum(), 0.05), (rad[near] * 3.0).astype(np.float32), alpha[near].astype(np.float32),
                    np.full(near.sum(), 0.35), ch[(np.nonzero(near)[0] * 7) % len(ch)], mode=2, u=U[near], v=V[near])


@functools.lru_cache(maxsize=1)
def petal_lattice(n=380):
    return np.stack([N.rand(n, 1431), N.rand(n, 1432), N.rand(n, 1433)], -1)


def petal_glyphs(u, cam, A):
    """petals tumbling near the lens, spun round in the wake of the moving camera; the gust brings a burst"""
    n = 380 + 520; Q = petal_lattice(n)
    burst = np.arange(n) >= 380
    box = np.array([2.4, 1.6, 4.5])
    g = gust(u); gi = float(N.ss(u, GUST - 0.2, GUST + 1.4))                   # the burst is blown in by the gust
    drift = np.array([0.35, -0.55, 0.15]) * u + np.array([2.6, 0.5, 0.0]) * (gi * 1.4)
    base = Q * 2 * box + drift
    sway = np.stack([N.vnoise2(np.arange(n) * 0.3, np.full(n, u * 0.7), 1434), 0.4 * N.vnoise2(np.arange(n) * 0.2, np.full(n, u * 0.6), 1435),
                     N.vnoise2(np.arange(n) * 0.25, np.full(n, u * 0.7), 1436)], -1) * 0.6
    c = np.asarray(cam.pos)
    rel = np.mod(base + sway - c + box, 2 * box) - box
    # the wake: petals near the lens axis are spun round it, more the closer they are
    B = cam.basis(); a_, b_ = rel @ B[0], rel @ B[1]; c_ = rel @ B[2]
    rho = np.hypot(a_, b_); phi = 1.6 * u * np.exp(-rho / 0.9) * N.ss(c_, -1.0, 0.5)
    a2, b2 = a_ * np.cos(phi) - b_ * np.sin(phi), a_ * np.sin(phi) + b_ * np.cos(phi)
    rel = a2[:, None] * B[0][None] + b2[:, None] * B[1][None] + c_[:, None] * B[2][None]
    P = c + rel
    P[:, 1] = np.clip(P[:, 1], 0.05, None)
    LP, LPhi = lights(u)
    E = np.zeros((n, 3))
    for k in range(len(LP)): E += LPhi[k] / (((P - LP[k]) ** 2).sum(1) + 0.2)[:, None]
    edge = np.prod(1 - N.ss(np.abs(rel) / box, 0.7, 1.0), axis=1)
    col = PETAL[None] * (0.35 * E.mean(1, keepdims=True) / np.pi + 0.010) * edge[:, None] * 2.5   # pink, lit
    col = col * np.where(burst, N.ss(u, GUST - 0.1, GUST + 0.4) * (1 - N.ss(u, GUST + 1.5, GUST + 2.6)), 1.0)[:, None]
    ch, _ = material.stream("world/kyoto.py", A)
    roll = 2 * np.pi * N.rand(n, 1437) + u * (1 + 2 * N.rand(n, 1438))
    return R.Glyphs(P, np.full(n, 0.024), col.astype(np.float32), np.ones(n, np.float32), np.full(n, 0.7), ch[(np.arange(n) * 13) % len(ch)],
                    roll=roll, vel=np.broadcast_to(np.array([0.35, -0.55, 0.15]) + np.array([2.6, 0.5, 0.0]) * g, (n, 3)))


@functools.lru_cache(maxsize=1)
def mist_slots():
    em = 0.11; P = []
    for j, y in enumerate((0.08, 0.22, 0.40)):
        X, Z = np.meshgrid(np.arange(-4.5, 4.5, 0.6 * em * 1.4), np.arange(-2.0, 40.0, S.LINE * em * 1.4))
        P.append(np.stack([X.ravel(), np.full(X.size, y), Z.ravel()], -1))
    return np.concatenate(P), em


def mist_glyphs(u, cam, A, LP, LPhi):
    """steam rolling low along the wet stone, lit by the lanterns"""
    P, em = mist_slots()
    c = np.asarray(cam.pos)
    near = (P[:, 2] > c[2] - 2) & (P[:, 2] < c[2] + 18)
    P = P[near]
    X = P[:, 0] + 0.5 * u + 1.2 * gust(u) * u * 0.3
    d = N.ss(N.vnoise3(X / 1.6, P[:, 2] / 1.6, P[:, 1] * 3 + u * 0.25, 1471) + 0.3 * N.vnoise2(X / 0.5, P[:, 2] / 0.5, 1472), 0.05, 0.45)
    d *= 1 - P[:, 1] / 0.55
    k = d > 0.03
    P, d = np.stack([X, P[:, 1], P[:, 2]], -1)[k], d[k]
    E = np.zeros((len(P), 3)) + 0.01
    for q in range(len(LP)): E += LPhi[q][None] / (((P - LP[q][None]) ** 2).sum(1) + 0.4)[:, None]
    col = (E * 0.05 * (0.6 + 0.4 * FILL[None] / FILL.max())) * d[:, None]
    ch, _ = material.stream("engine/light.py", A)
    return R.Glyphs(P, np.full(len(P), em), col.astype(np.float32), d.astype(np.float32), np.full(len(P), 0.2),
                    ch[np.nonzero(k)[0] % len(ch)], vel=np.broadcast_to([0.5, 0, 0], P.shape))


def _pagoda(px, py):
    """a five-storey pagoda in elevation (metres, y up, centred on x = 0): storeys, upturned eaves, the spire"""
    inside = np.zeros(px.shape, bool); y = 1.2
    inside |= (np.abs(px) < 7.5) & (py < 1.2)                                       # the plinth
    for k in range(5):
        w = 4.6 - 0.55 * k
        inside |= (np.abs(px) < w) & (py >= y) & (py < y + 3.0)                   # the storey
        ry = y + 3.0; rw = w + 2.6 - 0.2 * k
        lift = 0.55 * (np.abs(px) / rw) ** 4
        inside |= (np.abs(px) < rw) & (py >= ry - 0.1 + lift - 0.25) & (py < ry + 0.75 + lift - 0.35 * np.abs(px) / rw)
        y = ry + 0.7
    inside |= (np.abs(px) < 0.22) & (py >= y) & (py < y + 7.5)                      # the spire and its rings
    inside |= (np.abs(px) < 0.6) & (py >= y) & (py < y + 7.0) & (np.mod(py - y, 1.0) < 0.25)
    return inside


@functools.lru_cache(maxsize=1)
def pagoda_slots():
    em = 0.34
    X, Y = np.meshgrid(np.arange(-8.0, 8.0, 0.5 * em), np.arange(0.0, 36.0, 0.9 * em)); X, Y = X.ravel(), Y.ravel()
    k = _pagoda(X, Y)
    return np.stack([PAGODA[0] + X[k], Y[k], np.full(k.sum(), PAGODA[2])], -1), em


def pagoda_glyphs(A):
    P, em = pagoda_slots()
    n = len(P)
    lit = (N.rand(n, 1441) < 0.035) & (np.mod(P[:, 1] - 1.2, 3.7) < 2.4)            # a few windows burning
    # lanterns hung along the eaves of every tier: the lowest edge of each roof burns warm
    below = P[:, 1] - 0.25
    xs = np.round((P[:, 0] - PAGODA[0]) / 0.17) * 0.17
    eave = _pagoda(xs, P[:, 1]) & ~_pagoda(xs, below) & (P[:, 1] > 3.5) & (np.abs(P[:, 0] - PAGODA[0]) > 2.0)
    col = np.where(lit[:, None], AMBER[None] * 2.5, np.array([0.0012, 0.0010, 0.0022])[None])
    col = np.where(eave[:, None], AMBER[None] * 1.6 * (0.8 + 0.4 * N.rand(n, 1442))[:, None], col)
    ch, _ = material.stream("world/kyoto.py", A)
    return R.Glyphs(P, np.full(n, em), col.astype(np.float32), np.ones(n, np.float32), np.full(n, 0.85), ch[np.arange(n) % len(ch)])


def depth_fn(o, D):
    return C.plane_depth(0.0, 60.0)(o, D)


def draw_gates(img, cam, cam0, cam1, A, g, gi, scale=1.0, mirror=False):
    f = (lambda x: x.mirrored()) if mirror else (lambda x: x)
    buf = R.new_buffer(scale)
    s = Fm.nearest_wins(R.project(f(g), cam, cam0, cam1, A, scale))
    R.draw(buf, s, A)
    img = C.solid(img, buf, 0.9 * scale, 5.0)
    if not mirror:
        buf[:] = 0
        R.draw(buf, R.project(gi, cam, cam0, cam1, A, scale), A)
        img = img + buf[..., :3]
    return img


def hdr(u):
    A = atl()
    cam, cam0, cam1 = cams(u)
    LP, LPhi = lights(u)
    g, gi, lan = gate_glyphs(u, cam, A)
    lamp_glyphs = g.take(lan)
    T_air, L_air = C.air(cam, depth_fn, (np.zeros((0, 3)), np.zeros((0, 3))), LP, LPhi * 0.9, DENS, 1.0, 0.0)
    # the mirror: the whole tunnel, upside down in the wet stone
    ref = C.background(SKY_BOT, SKY_TOP)[::2, ::2] * 0.5
    ref = draw_gates(ref, cam, cam0, cam1, A, g, gi, 0.5, mirror=True)
    buf = R.new_buffer(0.5); R.draw(buf, R.project(lamp_glyphs.mirrored(), cam, cam0, cam1, A, 0.5), A)
    ref = ref + C.glow(buf[..., :3], 0.5, 0.0) * 0.8
    ref = C.mirror_air(ref, cam, T_air, L_air)
    img = C.background(SKY_TOP, SKY_BOT, glow=(0.50, 0.18, S.lin("#4a2c66") * 1.3))     # the city's glow under the cloud
    buf = R.new_buffer(); R.draw(buf, R.project(pagoda_glyphs(A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 1.0, 8.0)
    img = water.reflect(img, ref, u, cam, amp=0.12, body=S.lin("#0b0a0c"), surface=puddles)
    buf = R.new_buffer(); R.draw(buf, R.project(ground_glyphs(u, cam, A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.7, 2.5)
    img = draw_gates(img, cam, cam0, cam1, A, g, gi)
    buf = R.new_buffer(); R.draw(buf, R.project(lamp_glyphs, cam, cam0, cam1, A), A)
    img = img + C.glow(buf[..., :3], 1.0, 0.10) * 0.7
    img = img * T_air + L_air
    # the rain, lit only where a lantern reaches it, and the petals
    wind = (0.8 + 3.5 * gust(u), 0.0, 0.0)
    for gl, soft in ((rain.glyphs(u + 50.0, cam, A, (LP, LPhi * 3.0), ambient=0.002 * FILL, wind=wind), 1.4),
                     (rain.glyphs(u + 70.0, cam, A, (LP, LPhi * 3.0), n=2200, box=(3.0, 2.5, 4.0), wind=wind, ambient=0.002 * FILL, seed=1361), 2.0),
                     (rain.splashes(u, cam, A, (LP, LPhi), n=700, box=(1.8, 8.0), region=lambda x, z: puddles(x, z)[0]), 1.0),
                     (mist_glyphs(u, cam, A, LP, LPhi), 1.0),
                     (petal_glyphs(u, cam, A), 1.0)):
        buf = R.new_buffer()
        s = R.project(gl, cam, cam0, cam1, A, near=0.12)
        s.soft = (1.0 + np.clip(soft / np.maximum(s.z, 0.1) - 0.4, 0, 6)).astype(np.float32)
        R.draw(buf, s, A, max_sub=24)
        img = img + buf[..., :3] + 0.4 * cv2.GaussianBlur(buf[..., :3], (0, 0), 2.5)
    return img
