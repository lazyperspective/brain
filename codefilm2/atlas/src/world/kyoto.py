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
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, noise as N, compose as C, forms as Fm
from ..engine.camera import Camera
from . import water, rain, sky

NGATES = 31
GZ0, GDZ = 1.0, 1.15                               # first gate, spacing (m)
HALF = 1.30                                        # pillar centres at x = +-HALF
BIG = np.array([0.0, 1.75, 36.35])                 # the great lantern at the top of the path
VERMILION = S.lin("#e63a16")
GOLD = S.lin("#ffc760")
AMBER = S.lin("#ffa040")
PETAL = S.lin("#ffb7d0")
SKY_TOP, SKY_BOT = S.lin("#05061a"), S.lin("#0b0a1c")
FILL = S.lin("#7d8cff") / S.lin("#7d8cff").mean()
LOOK = dict(exposure=1.9, halation=0.16)
DENS = (0.035, 4.0, 0.010, 60.0)


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def camera(u):
    """glide up the path; at the start we are still looking up into the rain, at the end into the great lantern"""
    k = N.sss(u, 0.0, 1.9)
    z = -1.2 + 4.75 * u + 1.25 * N.sss(u, 6.5, 7.7)
    y = 1.55 + 0.20 * N.sss(u, 6.0, 7.6)
    x = 0.10 * np.sin(u * 0.8) * (1 - N.sss(u, 6.0, 7.4))
    pitch = 68.0 * (1 - k) + 1.5 * k
    yaw = 3.0 * np.sin(u * 0.55) * (1 - N.sss(u, 6.0, 7.4))
    return Camera(np.array([x, float(y), z]), float(yaw), float(pitch), 0.0, 950.0)


def cams(u):
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera(u), camera(u - dt), camera(u + dt)


def inscriptions():
    lines = material.corpus().lines[material.corpus().index_of("world/kyoto.py")]
    return [l.strip()[2:].strip() for l in lines if l.strip().startswith("#:")]


@functools.lru_cache(maxsize=1)
def build():
    """every glyph slot of the gates, the lanterns and the forest, and what kind of thing each is"""
    parts, kinds = [], []
    def add(form, kind): parts.append(form); kinds.append(np.full(len(form[0]), kind))
    em = 0.055
    lanterns = []
    for g in range(NGATES):
        z = GZ0 + g * GDZ
        for sx in (-1, 1):
            add(Fm.cylinder((sx * HALF, 0.0, z), 0.15, 3.25, em), 0)
        # kasagi (top beam, ends lifting) and nuki (tie beam): front, back and underside
        for y0, y1, w, d in ((3.22, 3.62, 1.95, 0.17), (2.74, 2.92, 1.62, 0.08)):
            for zf, u_ in ((z - d, (1, 0, 0)), (z + d, (-1, 0, 0))):
                P, U, V, N_ = Fm.plane((-w if u_[0] > 0 else w, y1, zf), u_, (0, -1, 0), 2 * w, y1 - y0, em)
                P[:, 1] += 0.14 * (np.abs(P[:, 0]) / w) ** 3 * (y0 > 3)
                add((P, U, V, N_), 1 if y0 > 3 else 0)
            add(Fm.plane((-w, y0, z - d), (1, 0, 0), (0, 0, 1), 2 * w, 2 * d, em), 0)
        if g % 2 == 1 and g < NGATES - 1:
            side = 0.82 if (g // 2) % 2 == 0 else -0.82
            c = np.array([side, 2.30, z]); lanterns.append(c)
            add(Fm.ellipsoid(c, 0.17, 0.25, 0.026, cap=0.08), 2)
    lanterns.append(BIG)
    add(Fm.ellipsoid(BIG, 0.46, 0.56, 0.030, cap=0.06), 3)
    # the gilded inscription: a column of upright letters down the front of every left pillar, a few gates apart
    words = inscriptions(); ins_P, ins_k = [], []
    for g in range(0, NGATES - 1, 2):
        z = GZ0 + g * GDZ - 0.155; text = words[(g // 2) % len(words)]
        for i, ch in enumerate(text):
            ins_P.append((-HALF + 0.005, 2.85 - i * 0.075, z)); ins_k.append(ch)
    # the forest beyond: tall dark cedars on both sides
    for k in range(70):
        sx = -1 if k % 2 else 1
        x = sx * (2.6 + 9 * N.rand(70, 1401)[k]); z = -3 + 45 * N.rand(70, 1402)[k]
        add(Fm.cylinder((x, 0.0, z), 0.35 + 0.2 * N.rand(70, 1403)[k], 16.0, 0.09), 4)
    P, U, V, N_ = Fm.join(*parts); kind = np.concatenate(kinds)
    return P, U, V, N_, kind, np.array(lanterns), np.array(ins_P), ins_k


def lights():
    """the lanterns: positions and radiant power (the great one burns brightest)"""
    *_, L, _, _ = build()
    phi = np.broadcast_to(AMBER * 4.5, (len(L), 3)).copy(); phi[-1] *= 4.0
    return L, phi


def gate_glyphs(u, cam, A):
    P, U, V, N_, kind, L, insP, insk = build()
    LP, LPhi = lights()
    flick = 1 + 0.06 * N.vnoise2(np.arange(len(LP)) * 3.1, np.full(len(LP), u * 7.0), 1411)
    LPhi = LPhi * flick[:, None]
    E = Fm.irradiance(P, N_, LP, LPhi)
    amb = 0.010 * FILL[None] * (0.5 + 0.5 * np.clip(N_[:, 1:2], 0, 1))           # the night sky, cool and faint
    amb = amb + 0.035 * AMBER[None]                                               # and lantern light bounced off everything
    alb = np.where(kind[:, None] == 4, S.lin("#3a3f3a")[None] * 0.5, VERMILION[None] * 0.85)
    # black bases on the pillars, black tops on the kasagi, as on a real torii
    dark = (kind == 0) & (P[:, 1] < 0.42)
    alb = np.where(dark[:, None], np.array([0.03, 0.03, 0.035])[None], alb)
    rad = alb * (E + amb) / np.pi
    ch, cl = material.stream("world/kyoto.py", A)
    # the lanterns burn: paper glowing amber, with darker ribs every few rows and black caps
    lan = (kind == 2) | (kind == 3)
    rib = 0.75 + 0.25 * np.clip(np.sin(P[:, 1] * 60.0) * 3, 0, 1)
    shiver = 1 + 0.06 * N.vnoise2(P[:, 2] * 0.9, np.full(len(P), u * 7.0), 1411)
    glow = AMBER[None] * (np.where(kind == 3, 9.0, 5.0) * rib * shiver)[:, None]
    rad = np.where(lan[:, None], glow, rad)
    alpha = Fm.facing(P, N_, cam)
    wgt = np.where(lan, 0.6, 0.25 + 0.6 * N.ss(rad.mean(1), 0.005, 0.15))
    g = R.Glyphs(P, np.where(kind == 3, 0.030, np.where(kind == 2, 0.026, np.where(kind == 4, 0.09, 0.055))),
                 (rad * 3.0).astype(np.float32), alpha, wgt, ch[np.arange(len(P)) % len(ch)], mode=2, u=U, v=V)
    # the inscriptions: gold leaf, lit by the lanterns and catching a little of their glow
    ids = A.ids(insk)
    Ei = Fm.irradiance(insP, np.broadcast_to([0, 0, -1.0], insP.shape), LP, LPhi)
    gi = R.Glyphs(insP, np.full(len(insP), 0.062), (GOLD[None] * (Ei / np.pi * 2.2 + 0.05) * 3.0).astype(np.float32),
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
    LP, LPhi = lights()
    up = np.broadcast_to([0.0, 1.0, 0.0], P.shape)
    E = Fm.irradiance(P, up, LP, LPhi)
    kF, kr, kb = puddles(P[:, 0], P[:, 2])
    rad = S.lin("#6d6a66")[None] * 0.5 * (E + 0.01 * FILL) / np.pi
    alpha = (1 - 0.85 * (kF - 0.3) / 0.7).clip(0.08, 1)                          # puddles are clear: they show the mirror
    ch, _ = material.stream("world/kyoto.py", A)
    near = np.abs(P[:, 2] - cam.pos[2] - 6) < 26
    return R.Glyphs(P[near], np.full(near.sum(), 0.05), (rad[near] * 3.0).astype(np.float32), alpha[near].astype(np.float32),
                    np.full(near.sum(), 0.35), ch[(np.nonzero(near)[0] * 7) % len(ch)], mode=2, u=U[near], v=V[near])


@functools.lru_cache(maxsize=1)
def petal_lattice(n=900):
    return np.stack([N.rand(n, 1431), N.rand(n, 1432), N.rand(n, 1433)], -1)


def petal_glyphs(u, cam, A):
    n = 900; Q = petal_lattice(n)
    box = np.array([5.0, 3.0, 9.0])
    base = Q * 2 * box + np.array([0.35, -0.55, 0.15]) * u
    sway = np.stack([N.vnoise2(np.arange(n) * 0.3, np.full(n, u * 0.7), 1434), 0.4 * N.vnoise2(np.arange(n) * 0.2, np.full(n, u * 0.6), 1435),
                     N.vnoise2(np.arange(n) * 0.25, np.full(n, u * 0.7), 1436)], -1) * 0.6
    c = np.asarray(cam.pos)
    rel = np.mod(base + sway - c + box, 2 * box) - box
    P = c + rel
    P[:, 1] = np.clip(P[:, 1], 0.05, None)
    LP, LPhi = lights()
    E = np.zeros((n, 3))
    for k in range(len(LP)): E += LPhi[k] / (((P - LP[k]) ** 2).sum(1) + 0.2)[:, None]
    edge = np.prod(1 - N.ss(np.abs(rel) / box, 0.7, 1.0), axis=1)
    col = PETAL[None] * (E / np.pi * 0.9 + 0.004) * edge[:, None] * 2.5
    ch, _ = material.stream("world/kyoto.py", A)
    roll = 2 * np.pi * N.rand(n, 1437) + u * (1 + 2 * N.rand(n, 1438))
    return R.Glyphs(P, np.full(n, 0.028), col.astype(np.float32), np.ones(n, np.float32), np.full(n, 0.7), ch[(np.arange(n) * 13) % len(ch)],
                    roll=roll, vel=np.broadcast_to([0.35, -0.55, 0.15], (n, 3)))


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
    LP, LPhi = lights()
    g, gi, lan = gate_glyphs(u, cam, A)
    lamp_glyphs = g.take(lan)
    T_air, L_air = C.air(cam, depth_fn, (np.zeros((0, 3)), np.zeros((0, 3))), LP, LPhi * 0.9, DENS, 1.0, 0.0)
    # the mirror: the whole tunnel, upside down in the wet stone
    ref = C.background(SKY_BOT, SKY_TOP)[::2, ::2] * 0.5
    ref = draw_gates(ref, cam, cam0, cam1, A, g, gi, 0.5, mirror=True)
    buf = R.new_buffer(0.5); R.draw(buf, R.project(lamp_glyphs.mirrored(), cam, cam0, cam1, A, 0.5), A)
    ref = ref + C.glow(buf[..., :3], 0.5, 0.0) * 0.8
    ref = C.mirror_air(ref, cam, T_air, L_air)
    img = C.background(SKY_TOP, SKY_BOT)
    img = water.reflect(img, ref, u, cam, amp=0.12, body=S.lin("#0b0a0c"), surface=puddles)
    buf = R.new_buffer(); R.draw(buf, R.project(ground_glyphs(u, cam, A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.7, 2.5)
    img = draw_gates(img, cam, cam0, cam1, A, g, gi)
    buf = R.new_buffer(); R.draw(buf, R.project(lamp_glyphs, cam, cam0, cam1, A), A)
    img = img + C.glow(buf[..., :3], 1.0, 0.10) * 0.7
    img = img * T_air + L_air
    # the rain, lit only where a lantern reaches it, and the petals
    for gl, soft in ((rain.glyphs(u + 50.0, cam, A, (LP, LPhi * 1.4), ambient=0.0015 * FILL), 1.4),
                     (petal_glyphs(u, cam, A), 1.0)):
        buf = R.new_buffer()
        s = R.project(gl, cam, cam0, cam1, A, near=0.12)
        s.soft = (1.0 + np.clip(soft / np.maximum(s.z, 0.1) - 0.4, 0, 6)).astype(np.float32)
        R.draw(buf, s, A, max_sub=24)
        img = img + buf[..., :3] + 0.4 * cv2.GaussianBlur(buf[..., :3], (0, 0), 2.5)
    return img
