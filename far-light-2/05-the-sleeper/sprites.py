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
    tufts = []
    # foreground crest and the foreground dune
    for i in range(16):
        x = r.uniform(-40, 1120)
        y = scene.foreground_crest(x) + r.uniform(-6, 60)
        tufts.append((x, y))
    for i in range(14):
        x = r.uniform(-40, 1120)
        y = r.uniform(1700, 1960)
        tufts.append((x, y))
    # on the mound over the crown and along the head's sand line
    for i in range(9):
        x = r.uniform(900, 1100)
        y = scene.sand_line(x) + r.uniform(2, 40)
        tufts.append((x, y))
    for i in range(6):
        x = r.uniform(560, 900)
        y = scene.sand_line(x) + r.uniform(30, 120)
        tufts.append((x, y))
    out = []
    for (x, y) in tufts:
        sc = np.clip((y - 900) / 900.0, 0.12, 1.15) ** 1.15  # perspective scale
        nb = int(r.integers(7, 16))
        blades = []
        lean = r.normal(0.15, 0.2)
        for j in range(nb):
            blades.append(dict(bx=x + r.normal(0, 9 * sc), by=y + r.normal(0, 2 * sc),
                               L=r.uniform(90, 240) * sc, ang=lean + r.normal(0, 0.38),
                               curv=r.normal(0.0, 0.9) + 0.4 * np.sign(lean + 1e-3),
                               w=r.uniform(4.0, 6.5) * max(sc, 0.35), ph=r.random(),
                               tone=r.random()))
        out.append(dict(x=x, y=y, sc=sc, blades=blades, ph=r.random()))
    return out


TUFTS = _tufts()


def grass(t):
    xs, ys, ang, a, b, T = [], [], [], [], [], []
    lit = srgb8((206, 196, 112))
    shade = srgb8((120, 140, 128))
    straw = srgb8((236, 214, 150))
    for tf in TUFTS:
        for bl in tf['blades']:
            n = max(4, int(bl['L'] / (bl['w'] * 0.75)))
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
            ang.append(-th + np.pi / 2)
            a.append(width * 1.0); b.append(width * 0.45)
            T.append(col)
    return _pack(np.concatenate(xs), np.concatenate(ys), np.concatenate(ang), np.concatenate(a),
                 np.concatenate(b), np.concatenate(T), 4401, thick=1.0, mixT=0.25)


# ---------------------------------------------------------------- kite
KITE0 = np.array([300.0, 330.0])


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
GULLS = [(800.0, 470.0, 1.15, 0.0), (930.0, 735.0, 0.8, 0.37), (640.0, 790.0, 0.62, 0.71)]


def gulls(t):
    xs, ys, angs, As, Bs, Ts = [], [], [], [], [], []
    for gx, gy, sc, ph in GULLS:
        cy = gy + 3.5 * sc * np.sin(TAU * (t + ph))
        cx = gx + 2.0 * sc * np.sin(TAU * (t + ph) + 1.3)
        flex = 0.22 * np.sin(TAU * (2 * t + ph))
        span = 22 * sc
        for side in (-1, 1):
            u = np.linspace(0, 1, 12)
            # gull wing: rises from body then bends down at the wrist
            wx = cx + side * span * u
            arc = -np.sin(np.minimum(u / 0.45, 1) * np.pi / 2) * (0.30 + flex) * span * 0.55
            droop = np.where(u > 0.45, (u - 0.45) * (0.45 - flex * 0.5) * span, 0)
            wy = cy + arc + droop
            th = np.full(12, 0.0)
            xs.append(wx); ys.append(wy); angs.append(th)
            As.append(np.full(12, 1.9 * sc + 0.6)); Bs.append(np.full(12, 1.1 * sc + 0.4))
            col = mix(srgb8((255, 252, 246)), srgb8((70, 70, 110)), ((u > 0.82) * 0.9)[:, None])
            Ts.append(col)
            # shaded underside
            xs.append(wx); ys.append(wy + 1.6 * sc); angs.append(th)
            As.append(np.full(12, 1.6 * sc + 0.5)); Bs.append(np.full(12, 0.8 * sc + 0.3))
            Ts.append(np.tile(srgb8((140, 146, 200)), (12, 1)))
        xs.append([cx]); ys.append([cy + 1]); angs.append([0.0]); As.append([3.2 * sc]); Bs.append([1.8 * sc])
        Ts.append([srgb8((246, 244, 240))])
    return _pack(np.concatenate(xs), np.concatenate(ys), np.concatenate(angs), np.concatenate(As),
                 np.concatenate(Bs), np.concatenate(Ts), 4404, thick=0.6, mixT=0.45)


def _child_dabs():
    cx, cy = scene.CHILD
    r = rng(55)
    sp = 1.5
    ys, xs = np.mgrid[cy - 62:cy + 2:sp, cx - 22:cx + 22:sp].astype(np.float32)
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
