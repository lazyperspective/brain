"""city.py -- THE CITY (28 to 35 s): a megacity at blue hour, turning to night, and writing itself.

We come out of the wave into rain and neon at street level, and rise between the towers into the clouds.  Every
storey of every tower is a line of this file: its windows are the line's characters, and they light up one after
another, left to right, floor after floor, like code being typed, until the whole city is written and the blue of
the evening has gone out of the sky.

  the towers    boxes of typeset glass, a storey per line of code; unlit windows hold the evening sky, lit ones
                burn amber, white, now and then cyan or magenta; the newest letter of every line is the caret
  the street    wet asphalt mirroring everything (the water mirror, glossy and broken by rain), lit by sodium
                lamps and the neon
  the traffic   cars as pairs of lights streaming both ways, each drawn through a long open shutter: light trails
  the neon      signs of readable code in magenta and cyan, lighting the street, the rain and the glass around them
  the clouds    a deck of soft code over the city, lit from below by it; we rise into it at the end
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, noise as N, compose as C, forms as Fm
from ..engine.camera import Camera
from . import water, rain

MAGENTA, CYAN, AMBER = S.lin("#ff2bd6"), S.lin("#18e8ff"), S.lin("#ffb347")
WARM, COOL = S.lin("#ffc27a"), S.lin("#dfeaff")
SODIUM = S.lin("#ff9d3c")
LOOK = dict(exposure=1.9, halation=0.12, streaks=0.08)
DENS = (0.006, 25.0, 0.0006, 300.0)
FLOOR, EM = 3.9, 1.25
SIGNS = ["while city.awake(): write(light)", "if night: glow()", "for window in tower: type(window)", "rain = code.fall()"]


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def camera(u):
    """low between the towers, weaving close to their faces, then the climb to the cloud deck"""
    rise = N.sss(u, 3.6, 7.6)
    z = 6.0 + 30.0 * u + 25.0 * rise
    y = 3.0 + 9.0 * N.sss(u, 0.4, 3.0) + 212.0 * rise ** 1.3
    weave = N.sss(u, 0.2, 1.8) * (1 - 0.7 * rise)
    x = 4.6 * np.sin(u * 0.85 + 0.3) * weave
    pitch = 2.0 + 6.0 * N.sss(u, 0.5, 3.0) + 32.0 * N.sss(u, 5.4, 7.6)
    yaw = -9.0 * np.cos(u * 0.85 + 0.3) * weave
    roll = -4.0 * np.sin(u * 0.85 + 0.3) * weave
    return Camera(np.array([float(x), float(y), float(z)]), float(yaw), float(pitch), float(roll), 720.0)


def cams(u):
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera(u), camera(u - dt), camera(u + dt)


def sky(u):
    """blue hour going out: the evening's blue drains from the sky over the shot"""
    k = N.sss(u, 0.0, 7.0)
    top = S.lin("#0d2459") * (1 - k) + S.lin("#030617") * k
    bot = S.lin("#2c4f9a") * (1 - k) + S.lin("#120c2a") * k
    return top, bot


@functools.lru_cache(maxsize=1)
def towers():
    """the towers along both sides of the avenue, and a skyline beyond: (x0, x1, z0, z1, height)"""
    T = []
    rnd = lambda k: N.rand(200, 1701 + k)
    z = -10.0
    for i in range(22):
        w = 22 + 16 * rnd(0)[i]
        for side in (-1, 1):
            h = 45 + 190 * rnd(1 + side)[i] ** 1.4
            x_in = 9.5 + 2 * rnd(3)[i]
            x0, x1 = (x_in, x_in + 26) if side > 0 else (-x_in - 26, -x_in)
            T.append((x0, x1, z, z + w * (0.8 + 0.2 * rnd(4 + side)[i]), h))
        z += w + 7.0
    for i in range(36):
        side = -1 if i % 2 else 1
        x0 = side * (55 + 140 * rnd(6)[i]); z0 = 60 + 520 * rnd(7)[i]
        T.append((min(x0, x0 + side * 30), max(x0, x0 + side * 30), z0, z0 + 30, 80 + 200 * rnd(8)[i]))
    far = N.rand(400, 1704)
    for i in range(140):                                                # the skyline to the horizon
        x0 = (far[i] - 0.5) * 1800; z0 = 600 + 2000 * N.rand(400, 1705)[i] ** 0.8
        w = 30 + 40 * N.rand(400, 1706)[i]
        T.append((x0, x0 + w, z0, z0 + w, 60 + 260 * N.rand(400, 1707)[i] ** 1.5))
    return T


def tower_em(ti):
    """letters on the near towers are 1.25 m; the skyline beyond is written larger (it is seen from far away)"""
    return EM if ti < 80 else 3.4


@functools.lru_cache(maxsize=1)
def facades():
    """glyph slots of every face the camera can see: the street faces and the faces toward the camera"""
    P, U, V, Nn, tower, floor, col, kind = [], [], [], [], [], [], [], []
    for ti, (x0, x1, z0, z1, h) in enumerate(towers()):
        faces = []
        if x0 > 0: faces.append(((x0, h, z1), (0, 0, -1), z1 - z0))          # street face on the right, reads from the street
        if x1 < 0: faces.append(((x1, h, z0), (0, 0, 1), z1 - z0))
        faces.append(((x0, h, z0), (1, 0, 0), x1 - x0))                       # the face toward the camera (-z)
        em = tower_em(ti); fl = FLOOR * em / EM
        if ti >= 80: faces = faces[-1:]
        for o, u_, width in faces:
            u_ = np.array(u_, float)
            ncol = int(width / (0.6 * em)); nrow = int(h / (fl / 2))
            i, j = np.meshgrid(np.arange(ncol), np.arange(nrow))
            i, j = i.ravel(), j.ravel()
            p = np.asarray(o, float)[None] + ((i + 0.5) * 0.6 * em)[:, None] * u_[None] + np.array([0, -1.0, 0])[None] * ((j + 0.5) * fl / 2)[:, None]
            n = np.cross(u_, [0, -1.0, 0])
            P.append(p); U.append(np.broadcast_to(u_, p.shape)); V.append(np.broadcast_to([0, -1.0, 0], p.shape))
            Nn.append(np.broadcast_to(n, p.shape)); tower.append(np.full(len(p), ti))
            floor.append(j // 2 + 1000 * len(faces)); col.append(i); kind.append((j % 2 == 0).astype(int))
    out = [np.concatenate(a) for a in (P, U, V, Nn, tower, floor, col, kind)]
    return tuple(out) + (np.array([tower_em(t) for t in range(len(towers()))])[out[4]],)


def street_lights():
    zs = np.arange(-10, 520, 28.0)
    P = np.concatenate([np.stack([np.full(len(zs), s * 7.8), np.full(len(zs), 7.0), zs + (s > 0) * 14], -1) for s in (-1, 1)])
    return P, np.broadcast_to(SODIUM * 60.0, P.shape).copy()


def neon_slots(A):
    """the signs: lines of code in neon on the lower floors of the near towers"""
    P, Uv, Vv, cid, colr, sign, pos = [], [], [], [], [], [], []
    T = towers()
    for k in range(34):
        x0, x1, z0, z1, h = T[k + 2]
        text = SIGNS[k % len(SIGNS)]
        right = x0 > 0
        vertical = k % 2 == 0
        em = 2.0 if vertical else 1.5
        base_z = z0 + 3.0 if right else z0 + 3.0
        xs = (x0 - 0.3) if right else (x1 + 0.3)
        y0 = 6.0 + 16 * N.rand(40, 1711)[k]
        for i, ch in enumerate(text):
            if vertical: p = (xs, y0 + 18 - i * em * 1.1, base_z + 2); u_, v_ = ((0, 0, -1.0) if right else (0, 0, 1.0)), (0, -1.0, 0)
            else: p = (xs, y0, base_z + (i * 0.6 * em if not right else (len(text) - i) * 0.6 * em)); u_ = (0, 0, -1.0) if right else (0, 0, 1.0); v_ = (0, -1.0, 0)
            if ch == " ": continue
            P.append(p); Uv.append(u_); Vv.append(v_); cid.append(ch); colr.append(MAGENTA if k % 2 == 0 else CYAN)
            sign.append(k); pos.append(i / max(len(text) - 1, 1))
    P = np.array(P, float)
    return P, np.array(Uv, float), np.array(Vv, float), A.ids(cid), np.array(colr), np.array(sign), np.array(pos)


def neon_glyphs(u, A):
    """the signs live: some type themselves out letter by letter and start again, some scroll a bar of light along
    their text, some buzz and stutter as a failing tube does"""
    P, U, V, cid, col, sign, pos = neon_slots(A)
    mode = sign % 3
    typing = N.ss(np.mod(u * 0.45 + N.rand(40, 1712)[sign], 1.0) * 1.25 - pos, 0.0, 0.02)
    scroll = 0.55 + 0.9 * np.exp(-((np.mod(pos - u * 0.6 - N.rand(40, 1713)[sign], 1.0) - 0.5) / 0.08) ** 2)
    buzz = np.where(N.vnoise2(sign * 7.3, np.full(len(sign), u * 14.0), 1714) > 0.45, 0.15, 1.0)
    b = np.where(mode == 0, typing, np.where(mode == 1, scroll, buzz))
    b = b * (0.9 + 0.1 * np.sin(u * 2 * np.pi * 50.0 / 7.0 + sign))     # the mains hum, aliased into a shimmer
    return R.Glyphs(P, np.full(len(P), 1.3), (col * (7.0 * b)[:, None]).astype(np.float32), np.ones(len(P), np.float32),
                    np.full(len(P), 0.85), cid, mode=2, u=U, v=V)


def window_light(u, tower, floor, col, kind):
    """the typing: each storey writes itself character by character; returns brightness and the caret"""
    near = (tower < 44)
    start = np.where(near, -1.5 + 3.0 * N.rand(len(towers()), 1721)[tower], 0.3 + 5.0 * N.rand(len(towers()), 1721)[tower])
    order = (floor % 1000).astype(float) * 1.0
    t_line = start + order * 0.045                      # floors written one after another
    t_char = t_line + col * 0.012
    on = N.ss(u - t_char, 0.0, 0.03)
    caret = np.exp(-np.maximum(u - t_char, 0) / 0.08) * (u > t_char)
    sparse = N.rand(len(tower), 1722) < 0.82              # not every window is lit
    return on * sparse * kind, caret * kind


def building_glyphs(u, cam, A, lights):
    P, U, V, Nn, tower, floor, col, kind, em = facades()
    c = np.asarray(cam.pos)
    vis = (P[:, 2] > c[2] - 30)
    P, U, V, Nn, tower, floor, col, kind, em = P[vis], U[vis], V[vis], Nn[vis], tower[vis], floor[vis], col[vis], kind[vis], em[vis]
    on, caret = window_light(u, tower, floor, col, kind)
    pick = N.rand(len(towers()) * 10, 1723)[(tower * 10 + floor % 7)]
    hue = np.where(pick[:, None] < 0.55, WARM[None], np.where(pick[:, None] < 0.9, COOL[None], np.where(pick[:, None] < 0.95, CYAN[None], MAGENTA[None])))
    top, bot = sky(u)
    glass = (0.35 * top + 0.65 * bot)[None] * 0.8
    E = Fm.irradiance(P, Nn, *lights)
    rad = glass + 0.12 * E / np.pi
    rad = rad * (1 - on[:, None]) + hue * (3.2 * on + 6.0 * caret)[:, None]
    ch, _ = material.stream("world/city.py", A)
    cid = ch[((floor % 1000) * 131 + tower * 977 + col) % len(ch)]
    alpha = Fm.facing(P, Nn, cam)
    wgt = np.where(on > 0.5, 0.75, 0.3)
    return R.Glyphs(P, em, rad.astype(np.float32), alpha, wgt, cid, mode=2, u=U, v=V)


def traffic(u, A):
    """cars both ways: headlights coming, tail lights going, streaked through a long shutter"""
    n = 120; k = np.arange(n)
    going = k % 2 == 0
    lane = np.where(going, 1.7 + 2.0 * ((k // 2) % 3), -1.7 - 2.0 * ((k // 2) % 3))
    v = np.where(going, 15.0, -15.0) * (0.85 + 0.3 * N.rand(n, 1731))
    z = np.mod(600 * N.rand(n, 1732) + v * u, 600.0) - 20
    P, col, vel = [], [], []
    for dx in (-0.75, 0.75):
        P.append(np.stack([lane + dx, np.full(n, 0.7), z], -1))
        col.append(np.where(going[:, None], S.lin("#ff2020")[None] * 9, S.lin("#fff6e0")[None] * 16))
        vel.append(np.stack([0 * v, 0 * v, v * 7.0], -1))                      # seven shutters long: light trails
    P = np.concatenate(P); col = np.concatenate(col); vel = np.concatenate(vel)
    ch, _ = material.stream("world/city.py", A)
    return R.Glyphs(P, np.full(len(P), 0.35), col.astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 1.0),
                    ch[np.arange(len(P)) % len(ch)], vel=vel)


@functools.lru_cache(maxsize=1)
def street_slots():
    P, U, V, Nn = Fm.plane((-12.0, 0.0, -20.0), (1, 0, 0), (0, 0, 1), 24.0, 560.0, 0.35)
    return P, U, -V


def street_glyphs(u, cam, A, lights):
    P, U, V = street_slots()
    c = np.asarray(cam.pos)
    vis = (P[:, 2] > c[2] - 5) & (P[:, 2] < c[2] + 300)
    P, U, V = P[vis], U[vis], V[vis]
    E = Fm.irradiance(P, np.broadcast_to([0, 1.0, 0], P.shape), *lights)
    rad = S.lin("#3a3a40")[None] * 0.25 * (E + 0.02) / np.pi
    lane = (np.abs(np.abs(P[:, 0]) - 3.7) < 0.15) & (np.mod(P[:, 2], 9.0) < 4.5)
    rad = np.where(lane[:, None], rad * 6.0, rad)
    ch, _ = material.stream("world/city.py", A)
    return R.Glyphs(P, np.full(len(P), 0.35), (rad * 3).astype(np.float32), np.full(len(P), 0.7, np.float32), np.full(len(P), 0.35),
                    ch[np.nonzero(vis)[0] % len(ch)], mode=2, u=U, v=V)


def wet_street(x, z):
    curb = (1 - N.ss(np.abs(x), 11.0, 13.0)) * (1 - N.ss(z, 520.0, 560.0))
    return 0.8 * curb, 0.18 + 0.2 * (1 - curb), 1.0


@functools.lru_cache(maxsize=1)
def cloud_slots():
    em = 2.4; P = []
    for j in range(10):
        y = 212.0 + j * 3.2
        xs = np.arange(-160, 160, 0.6 * em); zs = np.arange(120, 640, S.LINE * em)
        X, Z = np.meshgrid(xs, zs)
        P.append(np.stack([X.ravel(), np.full(X.size, y), Z.ravel()], -1))
    return np.concatenate(P)


def cloud_glyphs(u, A):
    P = cloud_slots()
    d = N.vnoise3(P[:, 0] / 70.0 + u * 0.05, P[:, 2] / 70.0, P[:, 1] / 9.0, 1741)
    dens = N.ss(d + 0.25 * N.vnoise2(P[:, 0] / 15.0, P[:, 2] / 15.0, 1742), -0.35, 0.25)
    dens *= N.ss(P[:, 1], 211, 216) * (1 - N.ss(P[:, 1], 236, 243))
    keep = dens > 0.03
    P, dens = P[keep], dens[keep]
    # billows: the deck's underside bulges down in rounded lobes, and their edges catch the city's light
    lobe = N.vnoise3(P[:, 0] / 35.0, P[:, 2] / 35.0, np.full(len(P), u * 0.12), 1744)
    P = P.copy(); P[:, 1] -= 9.0 * np.clip(lobe, 0, None) * (1 - N.ss(P[:, 1], 212, 230))
    under = 1 - N.ss(P[:, 1], 200, 240)                               # lit from below by the city
    rim = N.ss(dens, 0.03, 0.15) * (1 - N.ss(dens, 0.2, 0.6))         # thin edges glow: backlit
    mix = 0.5 + 0.5 * N.vnoise2(P[:, 0] / 60.0, P[:, 2] / 60.0, 1743)
    col = (MAGENTA * 0.35 + AMBER * 0.65)[None] * (1 - mix[:, None]) * 0.25 + (COOL * 0.15)[None] * mix[:, None]
    col = col * (0.4 + 1.6 * under[:, None] + 1.5 * rim[:, None]) * dens[:, None] * N.ss(u, 3.8, 5.0)
    # lightning inside the deck: a few flashes far off, lighting a pocket of cloud from within
    for t0, cx, cz in LIGHTNING:
        f = float(np.exp(-max(u - t0, 0) / 0.07) * (u > t0) * (1 + 0.8 * (abs(u - t0 - 0.12) < 0.04)))
        if f > 0.01:
            col = col + (S.lin("#cfd8ff") * 7.0 * f)[None] * (np.exp(-(((P[:, 0] - cx) / 140.0) ** 2 + ((P[:, 2] - cz) / 140.0) ** 2)) * dens)[:, None]
    ch, _ = material.stream("world/city.py", A)
    return R.Glyphs(P, np.full(len(P), 2.4), col.astype(np.float32), dens.astype(np.float32), np.full(len(P), 0.3),
                    ch[np.nonzero(keep)[0] % len(ch)])


def lights_all(A):
    LP, LPhi = street_lights()
    nP, nU, nV, ncid, ncol, _, _ = neon_slots(A)
    return (np.concatenate([LP, nP[::3]]), np.concatenate([LPhi, ncol[::3] * 14.0]))


LIGHTNING = ((5.3, -40.0, 330.0), (6.45, 50.0, 380.0))   # flashes in the cloud deck: 32.9 s and 34.05 s in the film
TRAIN = 2.3                                          # the train crosses at 29.9 s in the film


def train_glyphs(u, A):
    """an elevated train crossing the avenue on its viaduct: a lit ribbon of windows, sparks at the pantograph"""
    z0, y0 = 120.0, 24.0
    P, col = [], []
    # the viaduct: a dark beam across the avenue
    xs = np.arange(-60.0, 60.0, 0.5)
    for dy in np.arange(-1.6, 0.0, 0.4):
        P.append(np.stack([xs, np.full(len(xs), y0 + dy), np.full(len(xs), z0)], -1)); col.append(np.full((len(xs), 3), 0.002))
    head = -140.0 + 70.0 * (u - TRAIN + 1.2)                           # running at 70 m/s across
    k = np.arange(0, 80.0, 0.45)
    x = head - k
    on = (x > -60) & (x < 60)
    for dy, c, gain in ((0.9, WARM, 4.0), (1.6, COOL, 1.2), (0.3, COOL * 0.2, 0.3)):
        win = np.where(np.mod(k, 2.2) < 1.6, 1.0, 0.15) if dy == 0.9 else np.ones(len(k))
        P.append(np.stack([x[on], np.full(on.sum(), y0 + dy), np.full(on.sum(), z0 - 0.2)], -1))
        col.append(c[None] * (gain * win[on])[:, None])
    P = np.concatenate(P); col = np.concatenate(col)
    ch, _ = material.stream("world/city.py", A)
    vel = np.zeros_like(P); vel[-int(on.sum()) * 3:, 0] = 70.0
    return R.Glyphs(P, np.full(len(P), 0.55), col.astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 0.8),
                    ch[np.arange(len(P)) % len(ch)], vel=vel)


def steam_glyphs(u, cam, A, lights):
    """steam rising from manhole vents in the avenue, lit by whatever light is nearest"""
    vents = np.array([[x, 0.0, z] for z in np.arange(10.0, 420.0, 37.0) for x in (-2.5 if int(z) % 2 else 3.0,)])
    n = 160; k = np.arange(n)
    P = []
    for v in vents:
        age = np.mod(u * 0.5 + k / n, 1.0)
        P.append(v[None] + np.stack([0.8 * age * N.vnoise2(k * 0.3, np.full(n, u * 0.5 + v[2]), 1751) + 0.6 * age,
                                     4.5 * age, 0.6 * age * N.vnoise2(k * 0.37, np.full(n, u * 0.5 + v[2]), 1752)], -1))
    P = np.concatenate(P); age = np.tile(np.mod(u * 0.5 + k / n, 1.0), len(vents))
    d = np.sin(np.pi * age) * 0.8
    LP, LPhi = lights
    E = np.zeros((len(P), 3)) + 0.02
    for q in range(0, len(LP), 2): E += LPhi[q][None] / (((P - LP[q][None]) ** 2).sum(1) + 4.0)[:, None]
    ch, _ = material.stream("engine/light.py", A)
    return R.Glyphs(P, np.full(len(P), 0.35), (E * 0.05 * d[:, None]).astype(np.float32), d.astype(np.float32), np.full(len(P), 0.2),
                    ch[np.arange(len(P)) % len(ch)], vel=np.broadcast_to([0.3, 2.2, 0.0], P.shape))


def walkers(u, A):
    """people on the sidewalks under umbrellas: black silhouettes, walking both ways"""
    P = []
    em = 0.07
    X, Y = np.meshgrid(np.arange(-0.6, 0.6, 0.45 * em), np.arange(0.0, 2.1, 0.8 * em)); X, Y = X.ravel(), Y.ravel()
    for k in range(40):
        side = -1 if k % 2 else 1
        x0 = side * (8.0 + 0.8 * N.rand(40, 1761)[k]); dirn = 1 if N.rand(40, 1762)[k] < 0.5 else -1
        z0 = 5.0 + 300.0 * N.rand(40, 1763)[k] + dirn * 1.3 * u
        step = 0.05 * np.sin(2 * np.pi * 1.8 * u + k)
        body = (np.abs(X) < 0.18) & (Y < 1.45) | (np.hypot(X, (Y - 1.55) / 1.1) < 0.12)
        legs = (np.abs(X - step) < 0.06) & (Y < 0.8) | (np.abs(X + step) < 0.06) & (Y < 0.8)
        umb = (Y > 1.75) & (Y < 2.05 - 0.5 * X ** 2) & (np.abs(X) < 0.55)
        m = body | legs | umb
        P.append(np.stack([np.full(m.sum(), x0), Y[m], z0 + X[m]], -1))
    P = np.concatenate(P)
    ch, _ = material.stream("world/city.py", A)
    return R.Glyphs(P, np.full(len(P), em), np.broadcast_to(np.array([0.003, 0.003, 0.005], np.float32), P.shape),
                    np.ones(len(P), np.float32), np.full(len(P), 0.9), ch[np.arange(len(P)) % len(ch)])


def aircraft(u, A):
    """drones and a far airliner: navigation lights blinking across the sky"""
    P, col = [], []
    for k in range(6):
        p0 = np.array([-120 + 60 * k, 150 + 40 * N.rand(10, 1771)[k], 250 + 180 * N.rand(10, 1772)[k]])
        p = p0 + np.array([6.0, 0.3, -2.0]) * u * (1 + k % 3)
        blink = float(np.mod(u * 1.2 + k * 0.37, 1.0) < 0.12)
        P += [p, p + [2.0, 0, 0], p + [-2.0, 0, 0]]
        col += [S.lin("#ffffff") * 30 * blink, S.lin("#ff2020") * 6, S.lin("#20ff60") * 6]
    P = np.array(P); col = np.array(col)
    ch, _ = material.stream("world/city.py", A)
    return R.Glyphs(P, np.full(len(P), 0.8), col.astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 1.0),
                    ch[np.arange(len(P)) % len(ch)], vel=np.broadcast_to([6.0, 0.3, -2.0], P.shape))


def depth_fn(o, D):
    return C.plane_depth(0.0, 900.0)(o, D)


def hdr(u):
    A = atl()
    cam, cam0, cam1 = cams(u)
    lights = lights_all(A)
    top, bot = sky(u)
    neon = neon_glyphs(u, A)
    bld = building_glyphs(u, cam, A, lights)
    cars = traffic(u, A)
    lamps = R.Glyphs(lights[0][:len(street_lights()[0])], np.full(len(street_lights()[0]), 0.6),
                     (SODIUM * 14.0)[None].repeat(len(street_lights()[0]), 0).astype(np.float32),
                     np.ones(len(street_lights()[0]), np.float32), np.full(len(street_lights()[0]), 1.0),
                     A.ids("o" * len(street_lights()[0])))
    T_air, L_air = C.air(cam, depth_fn, (np.zeros((0, 3)), np.zeros((0, 3))), lights[0], lights[1] * 0.10, DENS, 1.0, 0.0)
    # the mirror: the city upside down in the wet avenue
    ref = C.background(bot, top)[::2, ::2]
    buf = R.new_buffer(0.5)
    R.draw(buf, Fm.nearest_wins(R.project(bld.mirrored(), cam, cam0, cam1, A, 0.5)), A)
    ref = C.solid(ref, buf, 0.8, 4.0)
    buf[:] = 0
    for g in (neon, cars, lamps):
        R.draw(buf, R.project(g.mirrored(), cam, cam0, cam1, A, 0.5), A, max_sub=32)
    ref = ref + buf[..., :3] + C.glow(buf[..., :3], 0.5, 0.05)
    ref = C.mirror_air(ref, cam, T_air, L_air)
    img = C.background(top, bot)
    img = water.reflect(img, ref, u + 5.0, cam, amp=0.18, body=S.lin("#08070c"), surface=wet_street)
    buf = R.new_buffer(); R.draw(buf, R.project(street_glyphs(u, cam, A, lights), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.8, 1.5)
    buf = R.new_buffer(); R.draw(buf, Fm.nearest_wins(R.project(bld, cam, cam0, cam1, A)), A)
    img = C.solid(img, buf, 0.9, 4.0)
    lit = buf[..., :3] / np.maximum(buf[..., 3:4], 1e-8) * np.minimum(buf[..., 4:5], 1.0)
    img = img + 0.35 * C.glow(np.maximum(lit - 0.5, 0), 1.0, 0.05)
    buf = R.new_buffer()
    R.draw(buf, R.project(walkers(u, A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.8, 6.0)
    buf = R.new_buffer()
    for g in (neon, cars, lamps, train_glyphs(u, A), aircraft(u, A)):
        R.draw(buf, R.project(g, cam, cam0, cam1, A), A, max_sub=40)
    img = img + buf[..., :3] + C.glow(buf[..., :3], 1.0, 0.10)
    buf = R.new_buffer()
    for g in (steam_glyphs(u, cam, A, lights), rain.splashes(u, cam, A, lights, n=600, box=(10.0, 30.0), ring=0.3,
                                                              region=lambda x, z: wet_street(x, z)[0])):
        R.draw(buf, R.project(g, cam, cam0, cam1, A, near=0.3), A)
    img = img + 0.4 * buf[..., :3] + 0.7 * cv2.GaussianBlur(buf[..., :3], (0, 0), 3.0)
    img = img * T_air + L_air
    rg = rain.glyphs(u + 90.0, cam, A, (lights[0], lights[1] * 2.0), n=6000, ambient=0.002 * COOL)
    buf = R.new_buffer()
    s = R.project(rg, cam, cam0, cam1, A, near=0.12)
    s.soft = (1.0 + np.clip(1.4 / np.maximum(s.z, 0.1) - 0.4, 0, 6)).astype(np.float32)
    R.draw(buf, s, A, max_sub=24)
    img = img + buf[..., :3] + 0.4 * cv2.GaussianBlur(buf[..., :3], (0, 0), 2.5)
    if u > 3.8:                                                     # the cloud deck we rise into: soft, lit from below
        cg = cloud_glyphs(u, A)
        cg.alpha = cg.alpha * N.ss(np.linalg.norm(cg.pos - np.asarray(cam.pos)[None], axis=1), 25.0, 70.0).astype(np.float32)
        buf = R.new_buffer(0.5)
        R.draw(buf, R.project(cg, cam, cam0, cam1, A, 0.5, near=1.0), A)
        cl = cv2.resize(buf[..., :3], (S.W, S.H), interpolation=cv2.INTER_LINEAR)
        veil = cv2.resize(cv2.GaussianBlur(buf[..., 4], (0, 0), 6.0), (S.W, S.H))[..., None]
        img = img * (1 - np.clip(veil * 0.5, 0, 0.8)) + 0.9 * cv2.GaussianBlur(cl, (0, 0), 5.0) + 1.2 * C.glow(cl, 1.0, 0.35)
    return img
