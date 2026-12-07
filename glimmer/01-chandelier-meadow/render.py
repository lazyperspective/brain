"""Render drawings of 01-chandelier-meadow.

usage: python render.py still <t> <out.png> [ss]
       python render.py anim <worker> <nworkers> <framedir> [ss]
"""
import math
import os
import sys
import time
import numpy as np
from PIL import Image
from scipy import ndimage

from raster import raster, splat_sparkles, splat_bokeh, NP, S_TINT, S_BOIL
from scene import (W, H, TAU, PL, Chandelier, Spike, Umbel, Grass, glass_leaf, chain, bezier, wave,
                   breeze, smoothstep, hue_rot, sway_poly, T_DROP, T_GLOW, CLEAR, WARMCLEAR, AMETHYST,
                   SAPPHIRE, RUBY, ROSE, CITRINE, EMERALD, AQUA, LEAFG)

NFRAMES = 60
PLANE_BLUR = [1.3, 0.6, 0.0, 7.0]
PLANE_BRIGHT = [0.72, 0.9, 1.0, 0.9]
PLANE_GLOSS = [0.7, 0.9, 1.0, 0.12]

PALETTE = np.array([
    (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), (1.0, 0.95, 0.9),
    (1.0, 0.78, 0.35),   # gold
    (0.45, 0.95, 1.0),   # cyan
    (1.0, 0.5, 0.72),    # rose
    (0.72, 0.5, 1.0),    # violet
])
PAL_P = np.array([0.24, 0.16, 0.12, 0.16, 0.12, 0.1, 0.1])


def ground_y(d):
    return 770.0 + 650.0 * d ** 1.5


def scale_d(d):
    return 0.22 + 1.0 * d ** 1.3


def crook(base, pivot, archh, n=40):
    bx, by = base
    px, py = pivot
    c1 = (bx * 0.85 + px * 0.15, py - archh * 1.35)
    c2 = (px, py - archh * 1.35)
    return bezier([base, c1, c2, pivot], n)


class World:
    def __init__(self):
        rng = np.random.default_rng(20261207)
        self.items = []  # (plane, depth, kind, obj, extra)
        # ---- the focal chandelier -------------------------------------------
        g = Chandelier('grand', (612, 226), 262, WARMCLEAR, 1.3, ampl=0.04, pivot_amp=9.0, ph=0.0,
                       spin_amp=0.1, tilt=0.24)
        g.stem = crook((205, 1460), (612, 226), 170, 70)
        g.stem_link = 15.0
        g.leaves = [(0.05, -0.75, 250, 48, -0.15, LEAFG[0]), (0.09, 0.85, 220, 42, 0.2, LEAFG[1]),
                    (0.13, -0.95, 190, 36, -0.2, LEAFG[2]), (0.17, 0.7, 160, 30, 0.15, LEAFG[3]),
                    (0.21, -0.6, 120, 24, -0.1, LEAFG[0])]
        self.giant = g
        self.items.append((2, 0.86, 'nod', g, None))
        # ---- named medium chandeliers -----------------------------------------
        named = [((955, 600), 92, AMETHYST, 0.8, (1050, 1470), 120),
                 ((128, 676), 80, SAPPHIRE, 0.76, (40, 1460), 100),
                 ((812, 842), 52, ROSE, 0.6, (760, 1300), 70),
                 ((322, 866), 46, CITRINE, 0.56, (380, 1240), 60),
                 ((1010, 905), 40, AQUA, 0.5, (1060, 1200), 55),
                 ((515, 905), 34, RUBY, 0.46, (470, 1150), 45),
                 ((70, 930), 32, AMETHYST, 0.42, (30, 1120), 45),
                 ((705, 925), 27, CLEAR, 0.36, (730, 1080), 38),
                 ((445, 945), 22, SAPPHIRE, 0.3, (420, 1060), 30),
                 ((905, 955), 21, ROSE, 0.28, (930, 1050), 30)]
        self.mediums = []
        for i, (piv, size, tint, d, base, ah) in enumerate(named):
            c = Chandelier('nod', piv, size, tint, 2.1 + i * 0.77, ampl=0.07, pivot_amp=4 + size * 0.06,
                           ph=rng.uniform(0, TAU), spin_amp=0.25, tilt=0.34)
            c.stem = crook(base, piv, ah, 40)
            c.stem_link = max(3.0, size * 0.12)
            nl = int(rng.integers(2, 4))
            c.leaves = [(rng.uniform(0.05, 0.3), rng.choice([-1, 1]) * rng.uniform(0.5, 1.0),
                         size * rng.uniform(1.4, 2.4), size * rng.uniform(0.22, 0.34), rng.uniform(-0.25, 0.25),
                         LEAFG[rng.integers(4)]) for _ in range(nl)]
            self.items.append((self.plane_of(d), d, 'nod', c, None))
            self.mediums.append(c)
        # ---- an out-of-focus chandelier right in front of the lens ---------------
        nc = Chandelier('nod', (990, 1075), 125, ROSE, 9.9, ampl=0.05, pivot_amp=10, ph=1.0, spin_amp=0.2, tilt=0.3)
        nc.stem = crook((1120, 1560), (990, 1075), 150, 40)
        nc.stem_link = 14.0
        nc.leaves = []
        self.items.append((3, 0.985, 'nod', nc, None))
        # ---- two tall foreground lupines --------------------------------------
        self.items.append((2, 0.9, 'spike', Spike((885, 1440), 560, 70, SAPPHIRE, 3.3, lean=-0.06), None))
        self.items.append((2, 0.88, 'spike', Spike((86, 1440), 470, 62, ROSE, 4.4, lean=0.08), None))
        self.items.append((2, 0.7, 'umbel', Umbel((680, 1300), 330, 120, AMETHYST, 5.1, lean=0.05), None))
        self.items.append((2, 0.66, 'umbel', Umbel((200, 1250), 300, 96, AQUA, 5.7, lean=-0.05), None))
        # ---- random meadow population -----------------------------------------
        tints = [CLEAR, CLEAR, AMETHYST, SAPPHIRE, RUBY, ROSE, CITRINE, AQUA, EMERALD]
        tp = np.array([0.2, 0.1, 0.13, 0.15, 0.08, 0.1, 0.08, 0.1, 0.06])
        for i in range(185):
            d = rng.uniform(0.03, 0.78) ** 1.1
            x = rng.uniform(-30, W + 30)
            gy = ground_y(d) + rng.normal(0, 6)
            sc = scale_d(d)
            tint = tints[rng.choice(len(tints), p=tp / tp.sum())]
            u = rng.random()
            sd = 10 + i * 1.37
            if u < 0.3:
                hgt = 260 * sc * rng.uniform(0.6, 1.3)
                obj = Spike((x, gy), hgt, 64 * sc, tint, sd, lean=rng.normal(0, 0.08))
                kind = 'spike'
            elif u < 0.48:
                hgt = 200 * sc * rng.uniform(0.6, 1.3)
                obj = Umbel((x, gy), hgt, 90 * sc, tint, sd, lean=rng.normal(0, 0.08))
                kind = 'umbel'
            else:
                hgt = 230 * sc * rng.uniform(0.6, 1.25)
                side = rng.choice([-1, 1])
                size = (34 if u < 0.7 else 60) * sc * rng.uniform(0.8, 1.2)
                piv = (x + side * size * 0.9, gy - hgt)
                obj = Chandelier('nod' if u < 0.7 else 'bud', piv, size, tint, sd, ampl=0.09,
                                 pivot_amp=2 + size * 0.1, ph=rng.uniform(0, TAU), spin_amp=0.3, tilt=0.36)
                obj.stem = crook((x, gy), piv, size * 1.2, 24)
                obj.stem_link = max(2.0, size * 0.12)
                obj.leaves = [(rng.uniform(0.05, 0.3), rng.choice([-1, 1]) * rng.uniform(0.5, 1.0),
                               hgt * rng.uniform(0.25, 0.4), hgt * rng.uniform(0.04, 0.06),
                               rng.uniform(-0.25, 0.25), LEAFG[rng.integers(4)]) for _ in range(2)]
                kind = 'nod'
            self.items.append((self.plane_of(d), d, kind, obj, None))
        # ---- grass ------------------------------------------------------------
        for i in range(150):
            d = rng.uniform(0.0, 1.0) ** 0.9
            x = rng.uniform(-40, W + 40)
            gy = ground_y(d) + rng.normal(0, 4) + 6
            sc = scale_d(d)
            self.items.append((self.plane_of(d), d - 0.001, 'grass', Grass(x, gy, 150 * sc, 300 + i * 0.71), None))
        # foreground out-of-focus leaves (near plane)
        fl = [(60, 1360, -0.5, 420, 70, 0.2), (1010, 1380, 0.55, 380, 64, -0.25), (330, 1390, 0.15, 260, 50, -0.1),
              (760, 1400, -0.25, 300, 54, 0.15), (520, 1420, 0.05, 200, 46, 0.1)]
        for j, (x, y, a, L, Wd, bd) in enumerate(fl):
            self.items.append((3, 0.97 + j * 0.001, 'bigleaf', (x, y, a, L, Wd, bd, LEAFG[j % 4], 900 + j), None))
        self.items.sort(key=lambda it: (it[0], it[1]))

        # ---- rising drops: tracks ---------------------------------------------
        self.tracks = []
        gs = g.m['strands']
        cand = [i for i, s in enumerate(gs) if s['hoop'] in (0, 1) and abs(math.cos(s['phi'])) > 0.45]
        rng.shuffle(cand)
        for i in cand[:26]:
            s = gs[i]
            ax = g.pivot0[0] + g.size * s['r'] * math.cos(s['phi'])
            side = 1 if ax > g.pivot0[0] else -1
            sx = float(np.clip(ax + side * rng.uniform(40, 330), 30, W - 30))
            sy = float(rng.uniform(25, 330))
            self.tracks.append(dict(ch=g, s=s, K=3, ph=rng.random(), star=(sx, sy), tum=rng.uniform(-2, 2),
                                    wph=rng.uniform(0, TAU), wamp=rng.uniform(6, 22),
                                    gc=tuple(PALETTE[2 + rng.integers(5)])))
        for c in self.mediums[:4]:
            ss = c.m['strands']
            for i in rng.choice(len(ss), 3, replace=False):
                s = ss[i]
                sx = float(np.clip(c.pivot0[0] + rng.normal(0, 140), 30, W - 30))
                sy = float(rng.uniform(25, min(c.pivot0[1] - 200, 480)))
                self.tracks.append(dict(ch=c, s=s, K=3, ph=rng.random(), star=(sx, sy), tum=rng.uniform(-2, 2),
                                        wph=rng.uniform(0, TAU), wamp=rng.uniform(5, 15), gc=tuple(c.tint)))
        # ---- sky stars ----------------------------------------------------------
        n = 1700
        sy = rng.uniform(0, 900, 4 * n)
        sx = rng.uniform(0, W, 4 * n)
        # quieter upper-left corner: a rest area of near-black sky
        keep = rng.random(4 * n) < 0.25 + 0.75 * np.clip(np.hypot(sx / 520.0, sy / 420.0) - 0.35, 0, 1)
        sx, sy = sx[keep][:n], sy[keep][:n]
        n = len(sx)
        sb = (rng.pareto(2.6, n) + 1) * 0.05
        sc_ = PALETTE[rng.choice(len(PALETTE), n, p=PAL_P)]
        self.stars = np.column_stack([sx, sy, sb, sc_])
        self.star_tw = rng.uniform(0, TAU, n)
        # far horizon glints (distant chandeliers)
        nh = 2600
        hx = rng.uniform(0, W, nh)
        hy = 775 + np.abs(rng.normal(0, 38, nh)) * rng.choice([-0.35, 1.0], nh, p=[0.3, 0.7])
        hbb = (rng.pareto(2.5, nh) + 1) * 0.09
        jewel = np.array([CLEAR, AMETHYST, SAPPHIRE, RUBY, ROSE, CITRINE, AQUA, (1, 0.8, 0.4)])
        hc = jewel[rng.integers(0, len(jewel), nh)]
        self.horizon = np.column_stack([hx, hy, hbb, hc])
        # near-plane bokeh discs
        nb = 24
        bx = np.concatenate([rng.uniform(-40, W + 40, 14), rng.uniform(-40, W + 40, 10)])
        by = np.concatenate([rng.uniform(1080, H + 60, 14), rng.uniform(-40, 600, 10)])
        br = np.concatenate([rng.uniform(22, 70, 14), rng.uniform(12, 34, 10)])
        bc = PALETTE[3 + rng.choice(4, nb)]
        self.bokeh = np.column_stack([bx, by, br, bc, rng.uniform(0, TAU, nb)])

    @staticmethod
    def plane_of(d):
        if d < 0.26:
            return 0
        if d < 0.58:
            return 1
        if d < 0.93:
            return 2
        return 3


# ----------------------------------------------------------------------------

def draw_nod(pl, c, t, brng, bright):
    """stem + leaves + chandelier for a nodding chandelier-flower."""
    pose = c.pose(t)
    piv = pose[0]
    off = piv - c.pivot0
    stem = c.stem.copy()
    n = len(stem)
    w = np.linspace(0, 1, n) ** 2
    stem[:, 0] += off[0] * w
    stem[:, 1] += off[1] * w
    lit = (0.3 + 0.7 * wave(stem[0, 0], t))
    local = PL()
    chain(local, stem, c.stem_link, lit, key=-5, bright=bright * (1.0 if c.kind == 'grand' or c.size > 70 else 0.6))
    bz = pose[3]
    for (hf, side, L, Wd, bd, lc) in c.leaves:
        i = int(hf * (n - 1))
        x, y = stem[i]
        glass_leaf(local, x, y, side + 0.04 * bz, L, Wd, bd + 0.05 * bz, lc, lit, c.seed + hf * 7, -4,
                   bright=bright, nf=6)
    pl.extend_sorted(local)
    c.bright = bright
    c.draw(pl, t, wave, brng)


def build_planes(world, t, brng):
    pls = [PL(), PL(), PL(), PL()]
    for (plane, d, kind, obj, _) in world.items:
        bright = PLANE_BRIGHT[plane] * (0.75 + 0.25 * min(1, d / 0.6))
        pl = pls[plane]
        if kind == 'nod':
            draw_nod(pl, obj, t, brng, bright)
        elif kind in ('spike', 'umbel'):
            obj.draw(pl, t, wave, brng, bright=bright)
        elif kind == 'grass':
            obj.draw(pl, t, wave, brng, bright=0.38 * bright)
        elif kind == 'bigleaf':
            x, y, a, L, Wd, bd, lc, sd = obj
            b = breeze(x, t, sd)
            lit = 0.25 + 0.75 * wave(x, t)
            pl.add(10 - 3, [x, y, a + 0.05 * b, L, Wd, bd, 7], lc, lit=lit, seed=sd, gloss=0.9, bright=0.9,
                   opa=0.9)
    # rising drops (in front of the subject plane)
    risers = []
    for tr in world.tracks:
        K = tr['K']
        for j in range(K):
            f = ((t + j) / K + tr['ph']) % 1.0
            td = (t - f * K) % 1.0
            a0, _ = tr['ch'].strand_anchor(td, tr['s'])
            sx, sy = tr['star']
            e = f ** 1.35
            x = a0[0] + (sx - a0[0]) * smoothstep(0, 1, f ** 0.9) + tr['wamp'] * math.sin(TAU * f * 2 + tr['wph']) * 4 * f * (1 - f)
            y = a0[1] + (sy - a0[1]) * e
            risers.append((x, y, f, tr))
    for (x, y, f, tr) in risers:
        ch = tr['ch']
        s0 = 0.028 * tr['s']['sz'] * ch.size * (1.6 if ch.kind != 'grand' else 1.0)
        R = s0 * (1 - 0.55 * f ** 1.3)
        opa = smoothstep(0.0, 0.04, f) * (1 - smoothstep(0.78, 0.95, f))
        if opa <= 0.01 or R < 0.6:
            continue
        ang = tr['tum'] * f * 3 + 0.3 * math.sin(TAU * f * 3 + tr['wph'])
        em = 0.15 + 0.9 * f ** 1.5
        pls[2].add(T_DROP, [x, y, ang, R, R * 1.55, R * 0.12, 10], ch.tint, lit=0.7, seed=tr['wph'] * 10,
                   spin=TAU * f * 2, tilt=ang + TAU * f, opa=opa, emit=em * 0.18, gloss=1.0)
        pls[2].add(T_GLOW, [x, y, R * 3.2, 0.16 * opa * (0.3 + f)], tr['gc'])
    return pls, risers


def raster_plane(pl, ss, frame_seed, brng):
    arr = pl.array()
    if len(arr):
        # boil: per-primitive small hue drift + facet flicker seed
        ang = brng.normal(0, 0.05, len(arr))
        t3 = arr[:, S_TINT:S_TINT + 3].copy()
        k = 0.57735
        dot = t3.sum(1) * k
        cx = np.stack([k * (t3[:, 2] - t3[:, 1]), k * (t3[:, 0] - t3[:, 2]), k * (t3[:, 1] - t3[:, 0])], 1)
        ca, sa = np.cos(ang)[:, None], np.sin(ang)[:, None]
        rot = t3 * ca + cx * sa + (k * dot)[:, None] * (1 - ca)
        arr[:, S_TINT:S_TINT + 3] = np.clip(rot, 0, None)
        arr[:, S_BOIL] = frame_seed
    buf = np.zeros((H * ss, W * ss, 8), np.float32)
    raster(buf, arr, float(ss), frame_seed)
    if ss > 1:
        buf = buf.reshape(H, ss, W, ss, 8).mean(axis=(1, 3))
    return buf


def blur(img, s):
    if s <= 0:
        return img
    out = np.empty_like(img)
    for c in range(img.shape[2]):
        out[..., c] = ndimage.gaussian_filter(img[..., c], s, mode='constant')
    return out


def warp_field(rng, amp):
    gh, gw = H // 30 + 2, W // 30 + 2
    dx = ndimage.zoom(rng.normal(0, 1, (gh, gw)), 30, order=3)[:H, :W] * amp
    dy = ndimage.zoom(rng.normal(0, 1, (gh, gw)), 30, order=3)[:H, :W] * amp
    return dx, dy


def apply_warp(img, dx, dy):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    coords = [yy + dy, xx + dx]
    out = np.empty_like(img)
    for c in range(img.shape[2]):
        out[..., c] = ndimage.map_coordinates(img[..., c], coords, order=1, mode='constant')
    return out


def render(t, frame_idx, ss=2, world=None, debug=False):
    t0 = time.time()
    if world is None:
        world = World()
    brng = np.random.default_rng(1000 + frame_idx * 7919)
    frame_seed = float(brng.uniform(0, 1000))
    pls, risers = build_planes(world, t, brng)
    nprims = sum(len(p.rows) for p in pls)
    # raster planes and composite back to front
    comp = np.zeros((H, W, 8), np.float32)
    near_bokeh = []
    for i, pl in enumerate(pls):
        buf = raster_plane(pl, ss, frame_seed + i, brng)
        if i == 3:
            # out-of-focus bright points of the near plane become lens bokeh discs
            l3 = (buf[..., 0:3] + buf[..., 5:8]).sum(2) / 3
            ys_, xs_ = np.nonzero(l3 > 0.22)
            if len(ys_):
                wts = l3[ys_, xs_] ** 2
                k = brng.choice(len(ys_), min(60, len(ys_)), p=wts / wts.sum(), replace=False)
                for j in k:
                    y_, x_ = ys_[j], xs_[j]
                    c_ = buf[y_, x_, 0:3] + buf[y_, x_, 5:8]
                    c_ = c_ / (c_.max() + 1e-4)
                    near_bokeh.append([x_, y_, brng.uniform(10, 26), c_[0], c_[1], c_[2],
                                       0.05 * min(2.5, l3[y_, x_]) * brng.uniform(0.6, 1.2), 0.8, 1.2])
        buf = blur(buf, PLANE_BLUR[i])
        buf[..., 4] *= PLANE_GLOSS[i]
        a = buf[..., 3:4]
        comp[..., 0:3] = comp[..., 0:3] * (1 - a) + buf[..., 0:3]
        comp[..., 4:5] = comp[..., 4:5] * (1 - a) + buf[..., 4:5]
        comp[..., 5:8] = comp[..., 5:8] * (1 - 0.55 * a) + buf[..., 5:8]
        comp[..., 3:4] = comp[..., 3:4] * (1 - a) + a
        del buf
    t1 = time.time()
    # stop-motion boil: tiny edge jitter
    dx, dy = warp_field(brng, 0.75)
    comp = apply_warp(comp, dx, dy)
    col = comp[..., 0:3]
    alpha = comp[..., 3]
    gloss = comp[..., 4]
    emit = comp[..., 5:8]
    img = col + emit
    # ---------------- glitter on surfaces ---------------------------------------
    lum = (0.3 * col[..., 0] + 0.55 * col[..., 1] + 0.15 * col[..., 2])
    # light wave for the glitter: a diagonal, softened front (no vertical stripe)
    xs = np.arange(-600, W + 1)
    wv1 = np.array([wave(x, t) for x in xs], np.float32)
    wv1 = ndimage.gaussian_filter1d(wv1, 18, mode='wrap')
    yy, xx = np.mgrid[0:H, 0:W]
    wx = np.clip(xx + 0.42 * (yy - 760), -600, W).astype(int) + 600
    wv2 = wv1[wx]
    D = gloss * np.clip(lum, 0, 0.5) ** 0.7 * (0.35 + 1.0 * np.minimum(wv2, 0.85))
    # focal emphasis
    gx, gy = world.giant.pivot0[0], world.giant.pivot0[1] + 260
    D *= 0.7 + 0.5 * np.exp(-(((xx - gx) / 380.0) ** 2 + ((yy - gy) / 420.0) ** 2))
    D = D.ravel().astype(np.float64)
    D /= D.sum()
    NG = 12500
    idx = brng.choice(D.size, NG, p=D)
    py, px = np.divmod(idx, W)
    px = px + brng.random(NG)
    py = py + brng.random(NG)
    lc = col[py.astype(int), px.astype(int)]
    ll = lum[py.astype(int), px.astype(int)]
    wl = wv2[py.astype(int), px.astype(int)]
    pr = np.clip(brng.pareto(2.0, NG) + 1, 1, 14)
    b = (0.15 + 0.6 * np.clip(ll, 0, 0.8)) * pr * (0.45 + 0.9 * np.clip(wl, 0, 1)) * 0.55
    pc = PALETTE[brng.choice(len(PALETTE), NG, p=PAL_P)]
    lcn = lc / (lc.max(1, keepdims=True) + 1e-4)
    cc = 0.5 * pc + 0.5 * lcn
    S = build_sparkles(px, py, b, cc, brng)
    # ---------------- sky stars + rising drop stars -----------------------------
    st = world.stars
    tw = 0.55 + 0.9 * brng.random(len(st))
    occl = 1 - alpha[np.clip(st[:, 1].astype(int), 0, H - 1), np.clip(st[:, 0].astype(int), 0, W - 1)]
    sb = st[:, 2] * tw * occl
    S2 = build_sparkles(st[:, 0], st[:, 1], sb, st[:, 3:6], brng, star=True)
    # risen stars: brighten when their drop arrives
    rs = []
    for tr in world.tracks:
        sx, sy = tr['star']
        arr = 0.0
        for j in range(tr['K']):
            f = ((t + j) / tr['K'] + tr['ph']) % 1.0
            arr = max(arr, smoothstep(0.7, 0.97, f) * (1 - smoothstep(0.97, 1.0, f)) + 0.0)
        rs.append((sx, sy, 0.45 + 1.6 * arr + 0.25 * brng.random()))
    for (x, y, f, tr) in risers:
        if f > 0.03:
            k = smoothstep(0.3, 0.92, f)
            rs.append((x, y, (0.2 + 1.5 * k) * (0.7 + 0.3 * brng.random())))
    rs = np.array(rs)
    rc = PALETTE[brng.choice(len(PALETTE), len(rs), p=PAL_P)]
    S3 = build_sparkles(rs[:, 0], rs[:, 1], rs[:, 2], rc, brng, force_flare=True)
    # ---------------- micro dust ---------------------------------------------------
    ND = 3200
    dxs = brng.uniform(0, W, ND)
    dys = brng.uniform(0, H, ND) ** 1.0
    dbs = (brng.pareto(3.0, ND) + 1) * 0.07
    dcs = PALETTE[brng.choice(len(PALETTE), ND, p=PAL_P)]
    S4 = np.zeros((ND, 12))
    S4[:, 0], S4[:, 1], S4[:, 2] = dxs, dys, dbs
    S4[:, 3:6] = dcs
    S4[:, 6] = brng.uniform(0.45, 0.7, ND)
    # ---------------- far plane: distant meadow glints along the horizon --------
    hz = world.horizon
    hb = hz[:, 2] * (0.25 + 1.3 * np.array([wave(x, t) for x in hz[:, 0]])) * (0.5 + brng.random(len(hz)))
    hocc = 1 - 0.85 * alpha[np.clip(hz[:, 1].astype(int), 0, H - 1), np.clip(hz[:, 0].astype(int), 0, W - 1)]
    S5 = np.zeros((len(hz), 12))
    S5[:, 0], S5[:, 1], S5[:, 2] = hz[:, 0], hz[:, 1], hb * hocc
    S5[:, 3:6] = hz[:, 3:6]
    S5[:, 6] = 0.55
    S5[:, 7] = 1.6
    S5[:, 11] = 0.08
    spark = np.zeros((H, W, 3), np.float32)
    splat_sparkles(spark, S5, 0.0)
    splat_sparkles(spark, S, 0.0)
    splat_sparkles(spark, S2, 0.0)
    splat_sparkles(spark, S3, 0.0)
    splat_sparkles(spark, S4, 0.0)
    # ---------------- bokeh (near plane) -------------------------------------------
    bk = world.bokeh
    B = np.zeros((len(bk), 9))
    for i, (x, y, r, cr, cg, cbb, ph) in enumerate(bk):
        bz = breeze(x, t, ph)
        lw = wave(x, t)
        B[i] = [x + 10 * bz, y + 3 * math.sin(TAU * t + ph), r, cr, cg, cbb,
                (0.05 + 0.12 * lw) * (0.85 + 0.3 * brng.random()), 0.7, 1.5 + r * 0.04]
    if near_bokeh:
        B = np.concatenate([B, np.array(near_bokeh)], 0)
    bok = np.zeros((H, W, 3), np.float32)
    splat_bokeh(bok, B)
    img = img + spark + bok
    # ---------------- bloom + tone --------------------------------------------------
    hi = np.clip(img - 0.8, 0, None)
    bloom = blur(hi, 2.5) * 0.35 + blur(hi, 9) * 0.25 + blur(hi, 28) * 0.2
    img = img + bloom
    # warm atmospheric glow following the light wave, very faint, low in frame
    out = tonemap(img)
    t2 = time.time()
    if debug:
        print(f'prims {nprims}  raster {t1 - t0:.1f}s  post {t2 - t1:.1f}s', flush=True)
    return out


def build_sparkles(px, py, b, cc, rng, star=False, force_flare=False):
    n = len(px)
    S = np.zeros((n, 12))
    S[:, 0], S[:, 1], S[:, 2] = px, py, b
    S[:, 3:6] = cc
    S[:, 6] = rng.uniform(0.5, 0.85, n)
    S[:, 7] = np.where(b > 0.25, rng.uniform(1.8, 4.0, n) * np.sqrt(np.clip(b, 0, 4)), 0)
    S[:, 11] = rng.uniform(0.07, 0.14, n)
    thr = 0.55 if not star else 0.6
    if force_flare:
        thr = 0.15
    fl = np.where(b > thr, (6 + 26 * (b - thr) ** 0.85) * rng.uniform(0.5, 1.5, n), 0)
    S[:, 8] = np.clip(fl, 0, 130)
    u = rng.random(n)
    npts = np.where(u < 0.72, 4, np.where(u < 0.86, 6, 8))
    S[:, 9] = npts
    S[:, 10] = np.where(npts == 6, math.pi / 2, 0.0) + rng.normal(0, 0.05, n)
    return S


def tonemap(img):
    x = np.clip(img, 0, None)
    m = x.mean(2, keepdims=True)
    x = np.clip(m + (x - m) * 1.18, 0, None)
    # bleed overexposed energy into the other channels (white-hot cores)
    ex = np.clip(x - 1.0, 0, None).sum(2, keepdims=True)
    x = x + ex * 0.22
    knee = 0.75
    y = np.where(x < knee, x, knee + (1 - knee) * (1 - np.exp(-(x - knee) / (1 - knee))))
    # crush the black floor so the background is true black
    y = np.clip((y - 0.006) / 0.994, 0, 1)
    return (y * 255 + 0.5).astype(np.uint8)


def main():
    mode = sys.argv[1]
    if mode == 'still':
        t = float(sys.argv[2])
        outp = sys.argv[3]
        ss = int(sys.argv[4]) if len(sys.argv) > 4 else 2
        fi = int(round(t * NFRAMES)) % NFRAMES
        t0 = time.time()
        img = render(t, fi, ss, debug=True)
        Image.fromarray(img).save(outp)
        print(f'total {time.time() - t0:.1f}s')
    elif mode == 'anim':
        wk, nw, d = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        ss = int(sys.argv[5]) if len(sys.argv) > 5 else 2
        os.makedirs(d, exist_ok=True)
        world = World()
        for fi in range(wk, NFRAMES, nw):
            p = os.path.join(d, f'd{fi:03d}.png')
            if os.path.exists(p):
                continue
            t0 = time.time()
            img = render(fi / NFRAMES, fi, ss, world=world)
            Image.fromarray(img).save(p)
            print(f'drawing {fi} {time.time() - t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
