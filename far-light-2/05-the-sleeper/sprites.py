"""Moving things, each painted with its own dabs that travel with it:
dune grass, the kite and its string, gulls."""
import numpy as np
from common import *
import scene

TAU = 2 * np.pi


def _pack(xs, ys, ang, a, b, T, seed, thick=0.9, alpha=1.0, mixT=None):
    n = len(xs)
    r = rng(seed)
    d = dict(x=np.asarray(xs, np.float32), y=np.asarray(ys, np.float32), ang=np.asarray(ang, np.float32),
             a=np.asarray(a, np.float32), b=np.asarray(b, np.float32), T=np.asarray(T, np.float32),
             r1=r.random(n).astype(np.float32), r2=r.random(n).astype(np.float32),
             r3=r.random(n).astype(np.float32), jl=r.normal(0, 1, n).clip(-2, 2).astype(np.float32),
             seed=r.random(n).astype(np.float32), alpha=np.full(n, alpha, np.float32),
             thick=np.full(n, thick, np.float32))
    if mixT is not None:
        d['mixT'] = np.full(n, mixT, np.float32)
    return d


# ---------------------------------------------------------------- grass
def _tufts():
    r = rng(901)
    spots = [(40, 1945, 1.25, 30), (150, 1915, 0.95, 18), (990, 1950, 1.3, 30), (860, 1925, 0.85, 16),
             (1070, 1880, 1.0, 14), (440, 1840, 0.7, 14)]
    for x in (230, 520, 760, 930, 1060):
        y = float(scene.foreground_crest(x)) + 8
        spots.append((x, y, 0.55 + 0.2 * r.random(), 12))
    for x in (985, 1030, 1075, 900):
        y = float(scene.sand_line(x)) + 12
        spots.append((x, y, 0.42, 10))
    for x in (470, 720):
        y = float(scene.sand_line(x)) + 30
        spots.append((x, y, 0.35, 8))
    out = []
    for (x, y, sc, nb) in spots:
        blades = []
        lean = r.normal(0.12, 0.15)
        for j in range(nb):
            blades.append(dict(bx=x + r.normal(0, 14 * sc), by=y + r.normal(0, 3 * sc),
                               L=r.uniform(150, 330) * sc, ang=lean + r.normal(0, 0.42),
                               curv=r.normal(0.0, 0.7) + 0.5 * np.sign(lean + 1e-3),
                               w=r.uniform(7.0, 10.0) * max(sc, 0.4), ph=r.random(),
                               tone=r.random()))
        out.append(dict(x=x, y=y, sc=sc, blades=blades, ph=r.random()))
    return out


TUFTS = _tufts()


def grass(t):
    xs, ys, ang, a, b, T = [], [], [], [], [], []
    lit = srgb8((196, 196, 96))
    shade = srgb8((84, 116, 112))
    straw = srgb8((236, 210, 140))
    for tf in TUFTS:
        for bl in tf['blades']:
            n = max(4, int(bl['L'] / (bl['w'] * 0.8)))
            s = np.linspace(0, 1, n)
            sway = 0.10 * np.sin(TAU * (t + tf['ph'] + 0.08 * bl['ph'])) + 0.04 * np.sin(TAU * (2 * t + bl['ph']))
            th = bl['ang'] + (bl['curv'] * s + sway * 1.6) * s
            # integrate the blade: angle measured from vertical, positive leans right
            ds = bl['L'] / (n - 1)
            px = bl['bx'] + np.concatenate([[0], np.cumsum(np.sin(th[:-1]) * ds)])
            py = bl['by'] - np.concatenate([[0], np.cumsum(np.cos(th[:-1]) * ds)])
            width = bl['w'] * (1 - 0.7 * s)
            side = 0.5 + 0.5 * np.sin(th * 2 + bl['tone'] * 6)
            col = mix(shade, lit, side[:, None] * (0.3 + 0.7 * bl['tone']))
            col = mix(col, straw, (s ** 2 * 0.7)[:, None])
            xs.append(px); ys.append(py)
            ang.append(th - np.pi / 2)
            a.append(width * 0.85 + 1.0); b.append(width * 0.55)
            T.append(col)
    return _pack(np.concatenate(xs), np.concatenate(ys), np.concatenate(ang), np.concatenate(a),
                 np.concatenate(b), np.concatenate(T), 4401, thick=1.0, mixT=0.3)


# ---------------------------------------------------------------- kite
KITE0 = np.array([290.0, 370.0])


def kite_pose(t):
    dx = 7 * np.sin(TAU * t) + 3 * np.sin(TAU * 2 * t + 1.1)
    dy = 9 * np.sin(TAU * t + 0.9) + 4 * np.sin(TAU * 3 * t + 0.4)
    rot = 0.16 * np.sin(TAU * t + 0.4) + 0.06 * np.sin(TAU * 2 * t + 2.0)
    return KITE0 + np.array([dx, dy]), rot


def _kite_local():
    r = rng(77)
    pts = []
    sp = 2.3
    for yy in np.arange(-20, 32, sp):
        for xx in np.arange(-16, 17, sp):
            x = xx + r.uniform(-0.6, 0.6)
            y = yy + r.uniform(-0.6, 0.6)
            hw = 16 * (1 - (-y) / 20) if y < 0 else 16 * (1 - y / 32)
            if abs(x) <= hw:
                pts.append((x, y))
    return np.array(pts, np.float32)


KITE_PTS = _kite_local()


def kite(t):
    (kx, ky), rot = kite_pose(t)
    c, s = np.cos(rot), np.sin(rot)
    lx, ly = KITE_PTS[:, 0], KITE_PTS[:, 1]
    x = kx + lx * c - ly * s
    y = ky + lx * s + ly * c
    red_l = srgb8((240, 76, 44))
    red_d = srgb8((176, 30, 48))
    col = np.where((lx < 0)[:, None], red_l, red_d)
    spar = (np.abs(lx) < 1.3) | (np.abs(ly) < 1.3)
    col = np.where(spar[:, None], srgb8((120, 40, 60)), col)
    n = len(x)
    xs, ys, angs, As, Bs, Ts = [x], [y], [np.full(n, rot)], [np.full(n, 1.8)], [np.full(n, 1.4)], [col]
    # tail of little bows, swinging
    tail_n = 14
    j = np.arange(tail_n)
    sway = np.sin(TAU * (t * 2 - j * 0.09)) * (2 + j * 1.6)
    tx0 = kx - 32 * s
    ty0 = ky + 32 * c
    tx = tx0 + sway * 0.9 + j * 1.5
    ty = ty0 + j * 7.5
    xs.append(tx); ys.append(ty); angs.append(np.full(tail_n, 1.5)); As.append(np.full(tail_n, 1.2))
    Bs.append(np.full(tail_n, 0.8)); Ts.append(np.tile(srgb8((110, 70, 90)), (tail_n, 1)))
    bows = j[2::3]
    for side in (-1, 1):
        xs.append(tx[bows] + side * 2.6); ys.append(ty[bows]); angs.append(np.full(len(bows), 0.0))
        As.append(np.full(len(bows), 2.2)); Bs.append(np.full(len(bows), 1.4))
        Ts.append(np.where((bows % 2 == 0)[:, None], srgb8((240, 210, 60)), srgb8((50, 90, 200))))
    return _pack(np.concatenate(xs), np.concatenate(ys), np.concatenate(angs), np.concatenate(As),
                 np.concatenate(Bs), np.concatenate(Ts), 4402, thick=0.8, mixT=0.35)


def string(t):
    (kx, ky), rot = kite_pose(t)
    hx, hy = scene.HAND
    bx, by = kx + 6 * np.sin(rot), ky + 6 * np.cos(rot)
    n = 300
    s = np.linspace(0, 1, n)
    L = np.hypot(bx - hx, by - hy)
    sag = 0.035 * L * (1 + 0.25 * np.sin(TAU * t + 0.4))
    dx, dy = (bx - hx) / L, (by - hy) / L
    nx, ny = -dy, dx
    if ny < 0:
        nx, ny = -nx, -ny
    x = hx + (bx - hx) * s + nx * sag * 4 * s * (1 - s)
    y = hy + (by - hy) * s + ny * sag * 4 * s * (1 - s)
    ang = np.full(n, np.arctan2(dy, dx))
    T = np.tile(srgb8((96, 84, 110)), (n, 1))
    return _pack(x, y, ang, np.full(n, 1.5), np.full(n, 0.55), T, 4403, thick=0.4, alpha=0.8, mixT=0.6)


# ---------------------------------------------------------------- gulls
GULLS = [(790.0, 520.0, 1.7, 0.0), (945.0, 800.0, 1.15, 0.37), (610.0, 845.0, 0.9, 0.71)]


def gulls(t):
    xs, ys, angs, As, Bs, Ts = [], [], [], [], [], []
    for gx, gy, sc, ph in GULLS:
        cy = gy + 3.5 * sc * np.sin(TAU * (t + ph))
        cx = gx + 2.0 * sc * np.sin(TAU * (t + ph) + 1.3)
        flex = 0.20 * np.sin(TAU * (2 * t + ph))
        span = 21 * sc
        nn = 16
        for side in (-1, 1):
            u = np.linspace(0.05, 1, nn)
            wx = cx + side * span * u
            arc = -np.sin(np.minimum(u / 0.42, 1) * np.pi / 2) * (0.30 + flex) * span * 0.55
            droop = np.where(u > 0.42, (u - 0.42) * (0.5 - flex * 0.6) * span, 0)
            wy = cy + arc + droop
            thick = 3.8 * sc * (1 - 0.7 * u) + 0.8
            ang = np.arctan2(np.gradient(wy), np.gradient(wx))
            rows = (((-0.45, (255, 253, 248)), (0.0, (236, 238, 248)), (0.5, (150, 156, 205)))
                    if gy > 700 else ((-0.45, (236, 238, 250)), (0.0, (176, 180, 222)), (0.5, (140, 142, 200))))
            for row, (off, colr) in enumerate(rows):
                xs.append(wx); ys.append(wy + off * thick)
                angs.append(ang); As.append(np.full(nn, 1.5 * sc + 0.5)); Bs.append(np.full(nn, 1.0 * sc + 0.3))
                c = np.tile(srgb8(colr), (nn, 1))
                c = np.where((u > 0.84)[:, None], srgb8((60, 60, 96)), c)
                Ts.append(c)
        bx = cx + np.linspace(-4, 5, 5) * sc
        xs.append(bx); ys.append(np.full(5, cy + 1.0 * sc)); angs.append(np.zeros(5))
        As.append(np.full(5, 2.4 * sc)); Bs.append(np.full(5, 1.7 * sc))
        Ts.append(np.tile(srgb8((250, 248, 244)), (5, 1)))
    return _pack(np.concatenate(xs), np.concatenate(ys), np.concatenate(angs), np.concatenate(As),
                 np.concatenate(Bs), np.concatenate(Ts), 4404, thick=0.6, mixT=0.55)


def _child_dabs():
    cx, cy = scene.CHILD
    r = rng(55)
    sp = 1.5
    ys, xs = np.mgrid[cy - 75:cy + 2:sp, cx - 26:cx + 26:sp].astype(np.float32)
    xs = (xs + r.uniform(-0.4, 0.4, xs.shape)).ravel()
    ys = (ys + r.uniform(-0.4, 0.4, ys.shape)).ravel()
    col, al = scene.child_layer(xs, ys)
    k = al > 0.45
    n = int(k.sum())
    return _pack(xs[k], ys[k], r.uniform(1.2, 1.9, n), np.full(n, 1.25), np.full(n, 0.95),
                 col[k], 4405, thick=0.6, mixT=0.55)


CHILD_DABS = _child_dabs()


def all_sprites(t, ref):
    return [CHILD_DABS, string(t), kite(t), gulls(t), grass(t)]
