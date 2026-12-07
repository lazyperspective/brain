"""Render drawings of 05-firework-bouquet.

usage: python render.py still IDX [out.png]
       python render.py frames A B outdir      (drawings A..B-1)
"""
import math
import sys
import time
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import kernels as K
import scene as S
from scene import W, H, T, TAU, PAL, C, smoothstep

_CACHE = {}


def static():
    if 'st' in _CACHE:
        return _CACHE['st']
    st = {}
    st['blooms'] = S.make_blooms()
    st['hand'] = S.build_hand()
    rng = np.random.default_rng(21)
    hd = st['hand']
    x0, y0, x1, y1 = hd['box']
    # ---- sequins on the sleeve + cuff
    part = hd['part']; alpha = hd['alpha']
    ys, xs = np.nonzero(((part == 3) | (part == 2)) & (alpha > 0.99))
    sel = rng.random(len(xs)) < 1.0 / 45.0
    xs, ys = xs[sel], ys[sel]
    nrm = hd['n'][ys, xs].copy()
    nrm[:, :2] += rng.normal(0, 0.45, (len(xs), 2))
    nrm[:, 2] = np.abs(nrm[:, 2]) + 0.2
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    st['seq'] = dict(x=(xs + x0 + rng.uniform(-0.5, 0.5, len(xs))).astype(np.float32),
                     y=(ys + y0 + rng.uniform(-0.5, 0.5, len(xs))).astype(np.float32),
                     z=hd['H'][ys, xs], n=nrm, film=rng.uniform(0, 1, len(xs)),
                     cuff=(part[ys, xs] == 2))
    # ---- landing events: sparks fall from blooms onto the sleeve and become tiny flowers
    n = hd['n']
    cand = (alpha > 0.99) & ((part == 3) | (part == 2) | (part == 1)) & (n[..., 1] < -0.18)
    cy, cx = np.nonzero(cand)
    # prefer sleeve/cuff, the upper ridge of the arm
    wgt = np.where(part[cy, cx] == 1, 0.25, 1.0) * (-n[cy, cx, 1])
    wgt /= wgt.sum()
    NEV = 78
    idx = rng.choice(len(cx), NEV, replace=False, p=wgt)
    ev = []
    srcs = {b.name: b for b in st['blooms']}
    for k in range(NEV):
        tx = cx[idx[k]] + x0; ty = cy[idx[k]] + y0
        r = rng.random()
        b = srcs['willow'] if r < 0.6 else (srcs['peony'] if r < 0.8 else srcs['bud2'])
        sx = b.c0[0] + rng.normal(0, 0.45) * b.R
        sx = 0.6 * sx + 0.4 * tx + rng.normal(0, 30)
        sy = b.c0[1] + rng.uniform(0.1, 0.7) * b.R
        fall = rng.uniform(1.1, 1.8)
        life = rng.uniform(1.6, T - fall - 0.15)
        ev.append(dict(t0=rng.uniform(0, T), sx=sx, sy=sy, tx=tx, ty=ty, fall=fall, life=life,
                       size=rng.uniform(8.0, 14.0), npet=int(rng.choice([5, 5, 5, 6, 4])),
                       rot=rng.uniform(0, TAU),
                       col=rng.choice(['rose', 'cyan', 'amethyst', 'gold', 'ice', 'magenta', 'pale']),
                       wob=rng.uniform(0, TAU)))
    st['events'] = ev
    # ---- near-plane bokeh discs (out of focus, in front)
    bk = []
    for k in range(15):
        side = rng.random()
        if side < 0.35:
            x, y = rng.uniform(-40, 320), rng.uniform(-40, 420)
        elif side < 0.6:
            x, y = rng.uniform(-40, 300), rng.uniform(850, 1390)
        elif side < 0.85:
            x, y = rng.uniform(800, 1120), rng.uniform(-40, 330)
        else:
            x, y = rng.uniform(300, 800), rng.uniform(-40, 120)
        bk.append(dict(x=x, y=y, r=rng.uniform(18, 62), col=C(rng.choice(['gold', 'rose', 'cyan', 'violet', 'ruby',
                                                                            'magenta', 'sapph', 'amber'])),
                       i=rng.uniform(0.018, 0.055), ph=rng.uniform(0, TAU), amp=rng.uniform(6, 20)))
    st['bokeh'] = bk
    # ---- far plane: tiny distant fireworks
    far = []
    spots = [(70, 120), (420, 70), (1000, 150), (60, 960), (230, 1240), (980, 760), (700, 60), (140, 820),
             (1020, 1000), (350, 1060)]
    for (x, y) in spots:
        d = S.fib_sphere(26, rng)
        far.append(dict(x=x + rng.normal(0, 20), y=y + rng.normal(0, 20), R=rng.uniform(7, 16), d=d,
                        col=C(rng.choice(['gold', 'rose', 'cyan', 'violet', 'emerald', 'pale'])),
                        ph=rng.uniform(0, 1), i=rng.uniform(0.12, 0.3)))
    st['far'] = far
    # ---- gypsophila sprays: tiny bursts on branching hair-thin stems
    gy = []
    for (ax, ay, ex, ey, n_) in [(500, 830, 330, 560, 16), (540, 820, 660, 520, 14), (600, 840, 700, 640, 9),
                                 (480, 860, 300, 760, 9)]:
        for k in range(n_):
            tx = ex + rng.normal(0, 55); ty = ey + rng.normal(0, 45)
            mx = (ax + tx) / 2 + rng.normal(0, 25); my = (ay + ty) / 2 + rng.normal(0, 20)
            gy.append(dict(a=np.array([ax, ay], float), m=np.array([mx, my]), e=np.array([tx, ty]),
                           R=rng.uniform(7, 14), d=S.fib_sphere(10, rng),
                           col=C(rng.choice(['white', 'pale', 'ice', 'rose', 'white'])),
                           trig=(np.hypot(tx - S.FIST[0], ty - S.FIST[1]) / S.WAVE_SPEED) % 1.0,
                           ph=rng.uniform(0, TAU)))
    st['gyps'] = gy
    # ---- leaves along stems (made of sparks)
    st['leaves'] = []
    lv_rng = np.random.default_rng(3)
    for b, s_at, side in [('peony', 0.55, -1), ('chrys', 0.45, 1), ('kamuro', 0.5, -1), ('willow', 0.6, 1),
                          ('dahlia', 0.62, 1), ('palm', 0.7, -1), ('bud1', 0.5, 1)]:
        st['leaves'].append(dict(b=b, s=s_at, side=side, L=lv_rng.uniform(55, 85), ang=lv_rng.uniform(0.5, 0.9)))
    # ---- smoke noise fields (quarter resolution)
    sw, sh = W // 4, H // 4
    fields = []
    for oc, sc in enumerate([48, 24, 12, 6]):
        g = np.random.default_rng(100 + oc).random((sh // sc * 2 + 6, sw // sc * 2 + 6))
        f = ndi.zoom(g, sc / 2, order=3)
        fields.append(f.astype(np.float32))
    st['noise'] = fields
    _CACHE['st'] = st
    return st


# ------------------------------------------------------------------ helpers
class Strokes:
    def __init__(self):
        self.x, self.y, self.w, self.c, self.offs = [], [], [], [], [0]

    def add(self, xs, ys, ws, cols):
        """xs: (n, m) batch of n polylines with m points each."""
        n, m = xs.shape
        self.x.append(xs.ravel()); self.y.append(ys.ravel()); self.w.append(ws.ravel())
        self.c.append(cols.reshape(-1, 3))
        last = self.offs[-1]
        self.offs.extend(list(last + m * (np.arange(n) + 1)))

    def draw(self, buf):
        if not self.x:
            return
        K.strokes(buf, np.concatenate(self.x).astype(np.float32), np.concatenate(self.y).astype(np.float32),
                  np.concatenate(self.w).astype(np.float32), np.concatenate(self.c).astype(np.float32),
                  np.array(self.offs, np.int64))


class Splats:
    def __init__(self):
        self.x, self.y, self.s, self.c = [], [], [], []

    def add(self, x, y, s, c):
        self.x.append(np.atleast_1d(x).astype(np.float32)); self.y.append(np.atleast_1d(y).astype(np.float32))
        s = np.broadcast_to(np.asarray(s, np.float32), np.atleast_1d(x).shape)
        self.s.append(s.astype(np.float32)); self.c.append(np.asarray(c, np.float32).reshape(-1, 3))

    def draw(self, buf):
        if not self.x:
            return
        K.splats(buf, np.concatenate(self.x), np.concatenate(self.y), np.concatenate(self.s),
                 np.concatenate(self.c).astype(np.float32))


class Flares:
    def __init__(self):
        self.x, self.y, self.i, self.L, self.n, self.a, self.c, self.f = ([] for _ in range(8))

    def add(self, x, y, i, L, n, a, c, f):
        self.x.append(np.atleast_1d(x)); self.y.append(np.atleast_1d(y)); self.i.append(np.atleast_1d(i))
        self.L.append(np.atleast_1d(L)); self.n.append(np.atleast_1d(n)); self.a.append(np.atleast_1d(a))
        self.c.append(np.asarray(c).reshape(-1, 3)); self.f.append(np.atleast_1d(f))

    def draw(self, buf):
        if not self.x:
            return
        cat = lambda v, t: np.concatenate(v).astype(t)
        K.flares(buf, cat(self.x, np.float32), cat(self.y, np.float32), cat(self.i, np.float32),
                 cat(self.L, np.float32), cat(self.n, np.int64), cat(self.a, np.float32),
                 cat(self.c, np.float32), cat(self.f, np.float32))


def wave_field(t, X, Y):
    u = (t / T) % 1.0
    rw = u * S.WAVE_SPEED
    d = np.hypot(X - S.FIST[0], Y - S.FIST[1])
    env = math.sin(math.pi * u) ** 0.5
    return env * np.exp(-((d - rw) / 85.0) ** 2), rw, env


def stem_curve(b, t, n=40):
    c = b.center(t)
    p0 = S.FIST + np.array([(c[0] - S.FIST[0]) * 0.06, 25.0])
    mid = 0.5 * (p0 + c) + np.array([b.stem_bend, 0.0])
    return S.bezier(p0, mid, c, n)


# ------------------------------------------------------------------ the drawing
def render(idx, boil_seed=None, stats=False):
    st = static()
    t = (idx % S.NDRAW) / S.NDRAW * T
    rng = np.random.default_rng(1000 + idx if boil_seed is None else boil_seed)
    buf = np.zeros((H, W, 3), np.float32)
    u = t / T
    _, rw, wenv = wave_field(t, np.zeros(1), np.zeros(1))

    # ============ far plane: smoke, distant bursts, micro dust ============
    blooms = st['blooms']
    lights = []
    for b in blooms:
        o, ub = b.openness(t)
        fl = b.flash(t)
        c = b.center(t)
        lights.append((c, b.light_col * b.light_int * (0.35 + 0.65 * o) * (1 + 1.2 * fl), b.R * (0.5 + 0.5 * o)))

    # smoke at quarter resolution: ridged, domain-warped noise rising slowly.
    # Two copies offset by one loop of rise are cross-faded so the drift is seamless.
    sw, sh = W // 4, H // 4
    Yq, Xq = np.mgrid[0:sh, 0:sw].astype(np.float32)
    nf = st['noise']
    ph = TAU * u
    rise = 22.0                          # quarter-res px per loop
    wx = (nf[1][:sh, :sw] - 0.5) * 50
    wy = (nf[2][:sh, :sw] - 0.5) * 50

    def smoke_layer(yoff):
        sx = Xq + 30 + wx * (0.8 + 0.2 * math.cos(ph)) + 6 * math.sin(ph)
        sy = Yq + 30 + yoff + wy * (0.8 + 0.2 * math.sin(ph))
        n = np.zeros((sh, sw), np.float32)
        for k, f in enumerate(nf[:3]):
            a = 0.55 ** k
            sc = 0.30 * (1 + 0.7 * k)
            n += a * ndi.map_coordinates(f, [(sy * sc) % (f.shape[0] - 2), (sx * sc) % (f.shape[1] - 2)],
                                         order=1, mode='wrap')
        n /= 1.85
        r = 1 - np.abs(2 * n - 1)            # ridges -> filaments
        return np.clip((r - 0.72) / 0.28, 0, 1) ** 2.0
    dens = (1 - u) * smoke_layer(rise * u) + u * smoke_layer(rise * (u - 1))
    light_q = np.zeros((sh, sw, 3), np.float32)
    for (c, col, R) in lights:
        d2 = ((Xq * 4 - c[0]) ** 2 + ((Yq * 4 - c[1]) * 0.8) ** 2) / (R * 1.25) ** 2
        light_q += col[None, None, :] / (1 + d2 * 1.5)[..., None] ** 1.8
    smoke = ndi.gaussian_filter(dens, 1.0)[..., None] * light_q * 0.06
    smoke = ndi.zoom(smoke, (4, 4, 1), order=1)[:H, :W]
    buf[:smoke.shape[0], :smoke.shape[1]] += smoke
    smoke_out = smoke

    sp = Splats(); stk = Strokes()
    # micro dust (re-seeded every drawing)
    nd = 1700
    dx = rng.uniform(0, W, nd); dy = rng.uniform(0, H, nd)
    di = np.minimum(0.06 / rng.random(nd) ** 0.45, 0.9) * 0.55
    dc = S.GLITTER[rng.integers(0, len(S.GLITTER), nd)] * di[:, None]
    sp.add(dx, dy, rng.uniform(0.45, 0.7, nd), dc)
    # distant tiny bursts
    for f in st['far']:
        uu = (u + f['ph']) % 1.0
        o = math.sin(math.pi * uu) ** 0.7
        R = f['R'] * (0.3 + 0.7 * o)
        d = f['d']
        m = 6
        tau = np.linspace(0.45, 1.0, m)
        xs = f['x'] + R * d[:, 0:1] * tau[None, :]
        ys = f['y'] + R * d[:, 1:2] * tau[None, :] + 4 * o * tau[None, :] ** 2
        inten = f['i'] * o * (tau[None, :] ** 2)
        cols = f['col'][None, None, :] * inten[..., None] * rng.uniform(0.6, 1.3, (len(d), 1, 1))
        stk.add(xs, ys, np.full(xs.shape, 0.55), cols)
    stk.draw(buf); sp.draw(buf)

    # ============ subject: stems, leaves, blooms ============
    stk = Strokes(); sp = Splats(); fl = Flares()
    heads_x, heads_y, heads_i, heads_c = [], [], [], []
    stem_g = np.array(PAL['emerald']) * 0.55 + np.array(PAL['gold']) * 0.45
    for b in blooms:
        P = stem_curve(b, t)
        n = len(P)
        dist = np.hypot(P[:, 0] - S.FIST[0], P[:, 1] - S.FIST[1])
        pulse = wenv * np.exp(-((dist - rw) / 28.0) ** 2)
        base = (0.16 + 0.10 * (np.arange(n) / n)) * (1 - 0.85 * smoothstep(0.75, 1.0, np.arange(n) / (n - 1)))
        cols = stem_g[None, :] * base[:, None] + np.array(PAL['pale'])[None, :] * (1.6 * pulse)[:, None]
        stk.add(P[None, :, 0] + rng.normal(0, 0.25, (1, n)), P[None, :, 1], np.full((1, n), 0.75), cols[None])
        # glints along the stem
        k = 10
        tt = rng.uniform(0.05, 0.95, k)
        gi = (np.interp(tt, np.linspace(0, 1, n), pulse) * 2.0 + 0.25) * rng.uniform(0.2, 1.0, k)
        sp.add(np.interp(tt, np.linspace(0, 1, n), P[:, 0]), np.interp(tt, np.linspace(0, 1, n), P[:, 1]), 0.7,
               stem_g[None, :] * gi[:, None] + 0.3 * gi[:, None])
        heads_x.append(np.interp(tt, np.linspace(0, 1, n), P[:, 0])); heads_y.append(
            np.interp(tt, np.linspace(0, 1, n), P[:, 1]))
        heads_i.append(gi * 0.6); heads_c.append(np.tile(stem_g, (k, 1)))
    # cut stem ends below the fist
    for k in range(7):
        x0 = S.FIST[0] - 30 + k * 9
        x1 = x0 - 40 + k * 7
        P = S.bezier(np.array([x0, 1000.0]), np.array([x0 - 5, 1080.0]), np.array([x1, 1165 + 12 * math.sin(k * 2.1)]), 20)
        cols = stem_g[None, :] * np.linspace(0.18, 0.12, 20)[:, None]
        stk.add(P[None, :, 0], P[None, :, 1], np.full((1, 20), 0.8), cols[None])
        sp.add(P[-1, 0], P[-1, 1], 1.0, stem_g * 0.6)
    # leaves of sparks
    bmap = {b.name: b for b in blooms}
    for lf in st['leaves']:
        b = bmap[lf['b']]
        P = stem_curve(b, t)
        i0 = int(lf['s'] * (len(P) - 1))
        base = P[i0]
        tang = P[min(i0 + 1, len(P) - 1)] - P[i0]; tang /= np.linalg.norm(tang)
        nrm = np.array([-tang[1], tang[0]]) * lf['side']
        dirv = math.cos(lf['ang']) * tang + math.sin(lf['ang']) * nrm
        perp = np.array([-dirv[1], dirv[0]])
        sw_ = 1 + 0.04 * math.sin(TAU * u + lf['s'] * 9)
        Lf = lf['L'] * sw_
        s_ = np.linspace(0, 1, 18)
        width = Lf * 0.22 * np.sin(np.pi * s_) ** 0.8
        droop = (s_ ** 2)[:, None] * np.array([0, Lf * 0.15])
        mid = base[None, :] + s_[:, None] * Lf * dirv[None, :] + droop
        # leaf made of many short spark veins sweeping from the midrib to the edge
        stk.add(mid[None, :, 0], mid[None, :, 1], np.full((1, 18), 0.55),
                (np.array(PAL['lime'])[None, :] * (0.10 + 0.12 * s_)[:, None] * 0.8)[None])
        nv = 22
        vs = np.linspace(0.06, 0.92, nv)
        m = 7
        q = np.linspace(0, 1, m)
        VX = np.zeros((2 * nv, m)); VY = np.zeros((2 * nv, m)); VC = np.zeros((2 * nv, m, 3))
        for k, vv in enumerate(vs):
            j = vv * 17
            for si, sgn in enumerate((-1, 1)):
                wdt = Lf * 0.22 * math.sin(math.pi * min(vv + 0.12, 1.0)) ** 0.8
                p0 = base + vv * Lf * dirv + np.array([0, vv ** 2 * Lf * 0.15])
                # vein curves forward toward the tip
                pts = p0[None, :] + q[:, None] * (sgn * wdt * perp)[None, :] + (q ** 1.6)[:, None] * (0.22 * Lf * dirv)[None, :]
                VX[2 * k + si] = pts[:, 0]; VY[2 * k + si] = pts[:, 1]
                hue = np.array(PAL['emerald']) * (1 - q[:, None]) + np.array(PAL['cyan'])[None, :] * q[:, None] * 0.6 \
                    + np.array(PAL['gold'])[None, :] * q[:, None] * 0.4
                VC[2 * k + si] = hue * ((0.05 + 0.10 * q) * (0.6 + 0.6 * vv) * rng.uniform(0.6, 1.3))[:, None]
        stk.add(VX, VY, np.full(VX.shape, 0.55), VC)
        k = 10
        jj = rng.integers(0, 2 * nv, k); qq = rng.integers(2, m, k)
        sp.add(VX[jj, qq] + rng.normal(0, 0.6, k), VY[jj, qq] + rng.normal(0, 0.6, k), 0.65,
               np.array(PAL['lime'])[None] * rng.uniform(0.2, 1.0, (k, 1)) ** 2 * 1.4)

    # gypsophila
    for g in st['gyps']:
        e = g['e'] + 2.5 * np.array([math.sin(TAU * u + g['ph']), math.cos(TAU * u + g['ph'])])
        P = S.bezier(g['a'], g['m'], e, 14)
        stk.add(P[None, :, 0], P[None, :, 1], np.full((1, 14), 0.5),
                (stem_g[None, :] * np.linspace(0.03, 0.12, 14)[:, None])[None])
        ug = (u - g['trig']) % 1.0
        o = 0.35 + 0.65 * (1 - ug) ** 2 if ug > 0.02 else 0.35 + 0.65 * ug / 0.02
        pop = math.exp(-ug / 0.06)
        R = g['R'] * o
        m = 4
        tau = np.linspace(0.4, 1.0, m)
        xs = e[0] + R * g['d'][:, 0:1] * tau[None, :]
        ys = e[1] + R * g['d'][:, 1:2] * tau[None, :]
        I = (0.7 + 1.6 * pop) * rng.uniform(0.6, 1.3, (len(g['d']), 1))
        stk.add(xs, ys, np.full(xs.shape, 0.5), g['col'][None, None, :] * (I * tau[None, :] ** 2 * 0.4)[..., None])
        sp.add(xs[:, -1], ys[:, -1], 0.7, g['col'][None, :] * I * 0.9)
        heads_x.append(xs[:, -1]); heads_y.append(ys[:, -1]); heads_i.append(I[:, 0] * 0.7)
        heads_c.append(np.tile(g['col'], (len(g['d']), 1)))

    # blooms: back row into a separate buffer, defocused a touch
    stk.draw(buf); sp.draw(buf)
    stk = Strokes(); sp = Splats()
    stkb = Strokes(); spb = Splats()
    for b in blooms:
        stk_, sp_ = (stkb, spb) if b.back else (stk, sp)
        o, ub = b.openness(t)
        flash = b.flash(t)
        c = b.center(t)
        a = b.amin + (1 - b.amin) * o
        gain = (0.62 + 0.38 * o) * (1 + 1.4 * flash)
        for sh_ in b.shells:
            n = len(sh_.sp)
            d3 = sh_.d @ b.M.T
            m = 16
            trl = np.minimum(sh_.trail, a)
            tau = (a - trl[:, None] * (1 - np.linspace(0, 1, m)[None, :]))
            tau = np.maximum(tau, 0)
            f = (1 - np.exp(-sh_.drag * tau)) / sh_.drag
            f1 = (1 - math.exp(-sh_.drag)) / sh_.drag
            r = sh_.sp[:, None] * f / f1
            X3 = d3[:, 0:1] * r
            Y3 = d3[:, 1:2] * r + sh_.grav[:, None] * tau ** 2
            Z3 = d3[:, 2:3] * r
            xs = c[0] + b.R * X3 + rng.normal(0, 0.35, (n, 1))
            ys = c[1] + b.R * Y3 + rng.normal(0, 0.35, (n, 1))
            depth = np.clip(1 + 0.35 * Z3 / max(a, 0.2), 0.45, 1.5)
            hc = sh_.hcol
            if sh_.hcol2 is not None:
                mix = smoothstep(0.45, 0.95, o)
                hc = hc * (1 - mix) + sh_.hcol2 * mix
            s_ = np.linspace(0, 1, m)[None, :]
            tw = s_ ** 1.6
            col = (sh_.tcol[:, None, :] * (1 - s_[..., None] ** 4) + hc[:, None, :] * s_[..., None] ** 4)
            # trail crackle boil: per-drawing flicker along the trail
            flick = 1 + sh_.crackle * rng.uniform(-0.6, 0.6, (n, m))
            inten = sh_.tint * tw * gain * depth * flick
            if sh_.discrete > 0:
                inten *= (1 - 0.55 * sh_.discrete)
            ws = sh_.twidth * (0.75 + 0.45 * s_) * np.ones((n, 1))
            stk_.add(xs, ys, ws, col * inten[..., None])
            # heads
            hi = sh_.hint * gain * depth[:, -1] * rng.uniform(0.65, 1.35, n)
            sp_.add(xs[:, -1], ys[:, -1], sh_.hsize, hc * hi[:, None])
            sp_.add(xs[:, -1], ys[:, -1], sh_.hsize * 2.6, hc * (hi * 0.04)[:, None])
            heads_x.append(xs[:, -1]); heads_y.append(ys[:, -1]); heads_i.append(hi); heads_c.append(hc)
            # discrete sparks scattered along trails (falling-gold / willow glitter)
            if sh_.discrete > 0:
                ns = int(n * m * 0.5 * sh_.discrete)
                ii = rng.integers(0, n, ns); jj = rng.uniform(0, m - 1, ns)
                j0 = jj.astype(int); fr = jj - j0
                px = xs[ii, j0] * (1 - fr) + xs[ii, np.minimum(j0 + 1, m - 1)] * fr
                py = ys[ii, j0] * (1 - fr) + ys[ii, np.minimum(j0 + 1, m - 1)] * fr
                si = gain * rng.uniform(0.1, 1.0, ns) ** 2 * 1.6 * (0.3 + jj / m)
                sp_.add(px + rng.normal(0, 1.0, ns), py + rng.normal(0, 1.0, ns), rng.uniform(0.5, 0.9, ns),
                       sh_.tcol[ii] * si[:, None] + 0.25 * si[:, None])
            if sh_.crackle > 0:
                ns = int(n * 0.8 * sh_.crackle)
                ii = rng.integers(0, n, ns)
                ang = rng.uniform(0, TAU, ns); rr = rng.uniform(1, 7, ns)
                si = gain * rng.uniform(0.2, 1.0, ns) * 1.2
                sp_.add(xs[ii, -1] + rr * np.cos(ang), ys[ii, -1] + rr * np.sin(ang), 0.55,
                       np.array(PAL['white'])[None] * si[:, None])
        # core glow
        sp_.add(c[0], c[1], 6 + 10 * (1 - o), (b.light_col * 0.15 + 0.15) * gain * (0.6 + 1.2 * (1 - o)))
        sp_.add(c[0], c[1], b.R * 0.35 * (0.4 + 0.6 * o), b.light_col * 0.025 * gain)
    back = np.zeros_like(buf)
    stkb.draw(back); spb.draw(back)
    buf += ndi.gaussian_filter(back, (1.3, 1.3, 0)) * 0.85
    stk.draw(buf); sp.draw(buf)

    # ============ hand and sleeve ============
    shade_hand(buf, st, t, lights, rng)

    # ============ sequins, falling sparks, flowers on the sleeve ============
    sp = Splats(); stk = Strokes(); fl = Flares()
    seq_glitter(sp, fl, st, lights, rng, t)
    falling_and_flowers(sp, stk, fl, st, t, rng)
    stk.draw(buf); sp.draw(buf)

    # ============ glitter layer (re-seeded every drawing) ============
    glitter(buf, fl, sp, rng, t, np.concatenate(heads_x), np.concatenate(heads_y), np.concatenate(heads_i),
            np.concatenate(heads_c))
    fl.draw(buf)

    # ============ near plane: bokeh ============
    for bk in st['bokeh']:
        x = bk['x'] + bk['amp'] * math.cos(TAU * u + bk['ph'])
        y = bk['y'] + bk['amp'] * 0.6 * math.sin(TAU * u + bk['ph'])
        I = bk['i'] * rng.uniform(0.85, 1.15)
        col = bk['col'] * I
        K.bokeh(buf, x, y, bk['r'], col[0], col[1], col[2], 11, 0.3)

    return post(buf, rng)


def shade_hand(buf, st, t, lights, rng):
    hd = st['hand']
    x0, y0, x1, y1 = hd['box']
    X, Y, n, Hs = hd['X'], hd['Y'], hd['n'], hd['H']
    alpha = hd['alpha']; part = hd['part']; ao = hd['ao']
    # boil: one-pixel jitter of the hand edge
    jx, jy = rng.uniform(-0.7, 0.7, 2)
    acc_d = np.zeros(X.shape + (3,), np.float32)
    acc_s = np.zeros(X.shape + (3,), np.float32)
    acc_r = np.zeros(X.shape + (3,), np.float32)
    nz = n[..., 2]
    for (c, col, R) in lights:
        lx, ly, lz = c[0] - X, c[1] - Y, 10.0 - Hs
        dist = np.sqrt(lx * lx + ly * ly + lz * lz)
        lx /= dist; ly /= dist; lz /= dist
        ndl = n[..., 0] * lx + n[..., 1] * ly + n[..., 2] * lz
        att = 1.0 / (1.0 + (dist / 520.0) ** 2)
        wrap = np.clip((ndl + 0.08) / 1.08, 0, 1) ** 1.3
        acc_d += (wrap * att)[..., None] * col
        hz = lz + 1.0
        hn = np.sqrt(lx * lx + ly * ly + hz * hz)
        ndh = np.clip((n[..., 0] * lx + n[..., 1] * ly + n[..., 2] * hz) / hn, 0, 1)
        acc_s += ((ndh ** 60) * att)[..., None] * col
        # rim: light grazing from behind/above
        rim = np.clip(ndl, 0, 1) * (1 - nz) ** 2
        acc_r += (rim * att)[..., None] * col
    skin = np.array([0.70, 0.42, 0.30], np.float32)
    out = np.zeros(X.shape + (3,), np.float32)
    m1 = (part == 1)[..., None]
    # skin: diffuse + subsurface warmth near terminator + spec + rim
    sss = np.array([0.5, 0.12, 0.08], np.float32)
    acc_d2 = acc_d * np.clip(acc_d.sum(-1, keepdims=True) / 2.0, 0, 1)   # contrast: weak light falls off
    skin_c = acc_d2 * skin * 0.30 + acc_d * sss * 0.05 + acc_s * 0.30 + acc_r * 1.1
    # faint cool key from the upper left front so the form still reads
    kl = np.array([-0.45, -0.55, 0.7]); kl /= np.linalg.norm(kl)
    key = np.clip((n * kl).sum(-1), 0, 1) ** 1.5
    skin_c = skin_c + hd['nail'][..., None] * (acc_s * 0.8 + acc_r * 0.6)   # glossy nail
    lum = skin_c.sum(-1, keepdims=True)
    skin_c = skin_c * np.clip(lum / 0.45, 0, 1) ** 0.85      # chiaroscuro: mids fall into shadow
    skin_c += key[..., None] * np.array([0.010, 0.011, 0.024]) + np.array([0.002, 0.0015, 0.003])
    # velvet sleeve: dark, sheen at grazing angles with thin-film iridescence
    film_ph = (1 - nz) * 3.0 + hd['s_along'] * 0.004
    film = 0.5 + 0.5 * np.cos(TAU * (film_ph[..., None] + np.array([0.0, 0.33, 0.67])))
    sheen = (1 - nz) ** 1.6
    vel = acc_d * 0.008 + (acc_d * sheen[..., None]) * (0.06 + 0.14 * film) + acc_s * 0.02
    vel += np.array([0.002, 0.0015, 0.006]) + key[..., None] * np.array([0.004, 0.004, 0.012])
    # cuff: black satin with stronger spec
    cuff = acc_d * 0.03 + acc_s * 0.35 * (0.6 + 0.4 * film) + acc_r * 0.3
    out = np.where(m1, skin_c, np.where((part == 2)[..., None], cuff, vel))
    out *= ao[..., None]
    a = alpha
    if abs(jx) + abs(jy) > 0:
        a = ndi.shift(alpha, (jy, jx), order=1)
        out = ndi.shift(out, (jy, jx, 0), order=1)
    region = buf[y0:y1, x0:x1]
    region *= (1 - a[..., None])
    region += out * a[..., None]


def seq_glitter(sp, fl, st, lights, rng, t):
    s = st['seq']
    n = s['n'].copy()
    n[:, :2] += rng.normal(0, 0.06, (len(n), 2))   # boil: sequins shiver
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    I = np.zeros((len(n), 3), np.float32)
    for (c, col, R) in lights:
        L = np.stack([c[0] - s['x'], c[1] - s['y'], 140.0 - s['z']], 1)
        dist = np.linalg.norm(L, axis=1, keepdims=True)
        L /= dist
        Hh = L + np.array([0, 0, 1.0]); Hh /= np.linalg.norm(Hh, axis=1, keepdims=True)
        spec = np.clip((n * Hh).sum(1), 0, 1) ** 120
        att = 1 / (1 + (dist[:, 0] / 520) ** 2)
        I += (spec * att)[:, None] * col[None, :]
    film = 0.5 + 0.5 * np.cos(TAU * (s['film'][:, None] + n[:, 2:3] * 2 + np.array([0, 0.33, 0.67])))
    I = I * (0.5 + 0.9 * film) * 1.6 * rng.uniform(0.3, 1.2, (len(I), 1))
    I += 0.006 * film * rng.random((len(I), 1))
    lum = I.sum(1)
    sp.add(s['x'], s['y'], 0.75, I)
    big = lum > 1.8
    if big.any():
        k = big.sum()
        fl.add(s['x'][big], s['y'][big], lum[big] * 0.35, np.minimum(8 + 10 * lum[big] ** 0.7, 55),
               np.full(k, 4), np.full(k, 0.12), I[big] / lum[big, None] * 1.5 + 0.3, np.full(k, 0.12))


def falling_and_flowers(sp, stk, fl, st, t, rng):
    for e in st['events']:
        s = (t - e['t0']) % T
        if s < e['fall']:
            u = s / e['fall']
            # trail of a few past positions
            us = np.clip(u - np.linspace(0.09, 0, 6), 0, 1)
            x = e['sx'] + (e['tx'] - e['sx']) * us + 7 * np.sin(us * 5 + e['wob'])
            y = e['sy'] + (e['ty'] - e['sy']) * us ** 1.7
            fade = min(1.0, u / 0.1)
            cols = np.array(PAL['gold'])[None, :] * (np.linspace(0, 1, 6) ** 2 * 0.9 * fade)[:, None]
            stk.add(x[None], y[None], np.full((1, 6), 0.6), cols[None])
            hi = fade * rng.uniform(0.7, 1.4)
            sp.add(x[-1], y[-1], 0.9, np.array(PAL['pale']) * hi)
            if rng.random() < 0.25:
                fl.add(x[-1], y[-1], hi * 1.2, 14, 4, 0.12, np.array(PAL['pale']), 0.12)
        elif s < e['fall'] + e['life']:
            age = s - e['fall']
            grow = smoothstep(0, 0.45, age)
            fade = 1 - smoothstep(e['life'] - 0.6, e['life'], age)
            land_flash = math.exp(-age / 0.12)
            r = e['size'] * (0.25 + 0.75 * grow)
            col = np.array(PAL[e['col']])
            npet = e['npet']
            rot = e['rot'] + 0.25 * grow
            xs, ys, ws, cs = [], [], [], []
            for p in range(npet):
                th = rot + TAU * p / npet
                dx, dy = math.cos(th), math.sin(th) * 0.8   # slight foreshortening: lies on the sleeve
                pts = np.array([0.15, 0.55, 0.9, 1.0])
                xs.append(e['tx'] + dx * r * pts); ys.append(e['ty'] + dy * r * pts)
                ws.append(np.array([0.45, r * 0.17, r * 0.13, 0.45]) + 0.15)
                # iridescent: each petal hue slides a little
                pc = col * (0.75 + 0.25 * math.cos(th * 2 + t)) + 0.08 * np.array(
                    [math.cos(th), math.cos(th + 2.1), math.cos(th + 4.2)])
                cs.append(np.clip(pc, 0, None)[None, :] * np.array([0.14, 0.46, 0.40, 0.14])[:, None])
            g = fade * (0.9 + 0.5 * grow) * rng.uniform(0.85, 1.15)
            stk.add(np.array(xs), np.array(ys), np.array(ws), np.array(cs) * g)
            sp.add(e['tx'], e['ty'], 0.9 + 0.5 * grow, (np.array(PAL['pale']) * 0.6 + 0.2) * g * 1.4)
            if land_flash > 0.05:
                sp.add(e['tx'], e['ty'], 2.5, np.array(PAL['gold']) * land_flash * 2)
            if rng.random() < 0.12 * fade + land_flash:
                fl.add(e['tx'], e['ty'], (0.8 + 2.0 * land_flash) * fade, 10 + 16 * land_flash, 4, 0.12,
                       col * 0.5 + 0.5, 0.12)


def glitter(buf, fl, sp, rng, t, hx, hy, hi, hc):
    """Sparkle points sampled from the subject's light, modulated by the travelling wave."""
    q = 4
    small = buf[: H // q * q, : W // q * q].reshape(H // q, q, W // q, q, 3).mean((1, 3))
    lum = small.sum(-1)
    Yq, Xq = np.mgrid[0:H // q, 0:W // q].astype(np.float32) * q + q / 2
    wave, rw, env = wave_field(t, Xq, Yq)
    w = np.clip(lum, 0, 3) ** 0.8 * (0.3 + 3.0 * wave * np.clip(lum * 6, 0, 1))
    w = w.ravel(); w /= w.sum()
    N = 4600
    ii = rng.choice(len(w), N, p=w)
    yy = (ii // (W // q)) * q + rng.uniform(0, q, N)
    xx = (ii % (W // q)) * q + rng.uniform(0, q, N)
    local = small.reshape(-1, 3)[ii]
    local = local / (local.max(1, keepdims=True) + 1e-6)
    pal = S.GLITTER[rng.integers(0, len(S.GLITTER), N)]
    mixk = rng.uniform(0.5, 0.95, (N, 1))
    col = pal * mixk + local * (1 - mixk)
    wv = wave.ravel()[ii]
    I = np.minimum(0.16 / rng.random(N) ** 0.6, 9.0) * (0.55 + 1.8 * wv)
    small_ = I < 2.0
    sp.add(xx[small_], yy[small_], rng.uniform(0.5, 0.85, small_.sum()), col[small_] * I[small_, None] * 0.9)
    big = ~small_
    k = big.sum()
    narms = rng.choice([4, 4, 4, 4, 4, 6, 8], k)
    ang = np.where(narms == 4, 0.10 + rng.normal(0, 0.05, k), 0.35 + rng.normal(0, 0.05, k))
    L = np.minimum(7 + 9 * I[big] ** 0.85, 95) * rng.uniform(0.7, 1.3, k)
    fl.add(xx[big], yy[big], I[big] * 0.55, L, narms, ang, col[big] * 0.7 + 0.3, rng.uniform(0.06, 0.16, k))
    # star heads that catch the filter
    sel = rng.random(len(hx)) < 0.025 * np.clip(hi, 0, 3)
    k = sel.sum()
    if k:
        fl.add(hx[sel], hy[sel], hi[sel] * 0.5, np.minimum(10 + 12 * hi[sel], 80) * rng.uniform(0.7, 1.2, k),
               rng.choice([4, 4, 4, 6], k), np.full(k, 0.10) + rng.normal(0, 0.04, k), hc[sel] * 0.6 + 0.4,
               np.full(k, 0.12))


def post(buf, rng):
    q = 4
    small = buf[: H // q * q, : W // q * q].reshape(H // q, q, W // q, q, 3).mean((1, 3))
    g1 = ndi.gaussian_filter(small, (2.0, 2.0, 0))
    g2 = ndi.gaussian_filter(small, (9.0, 9.0, 0))
    glow = ndi.zoom(0.30 * g1 + 0.16 * g2, (q, q, 1), order=1)
    img = buf.copy()
    img[:glow.shape[0], :glow.shape[1]] += glow
    # filmic: per-channel exposure curve -> saturated cores go white
    img = 1 - np.exp(-img * 1.25)
    lum = img.mean(-1, keepdims=True)
    img = np.clip(lum + (img - lum) * 1.12, 0, 1)
    img = np.clip(img - 0.004, 0, 1) / 0.996
    img = img ** (1 / 1.7)
    img += rng.normal(0, 0.004, img.shape).astype(np.float32) * (img > 0.02)
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        i = int(sys.argv[2])
        out = sys.argv[3] if len(sys.argv) > 3 else f'work/still_{i:02d}.png'
        t0 = time.time()
        img = render(i)
        Image.fromarray(img).save(out)
        print('rendered', i, 'in %.1fs' % (time.time() - t0))
    elif mode == 'frames':
        a, b, od = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        for i in range(a, b):
            t0 = time.time()
            Image.fromarray(render(i)).save(f'{od}/d_{i:03d}.png')
            print('drawing', i, '%.1fs' % (time.time() - t0), flush=True)
