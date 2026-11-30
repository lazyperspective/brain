#!/usr/bin/env python3
"""FLATLAND -- a sphere visits a 2D world.

Pure numpy ray-caster.  The Flatland sheet is an infinite translucent plane whose
contents (beings, pentagonal houses, graph-paper grid) are evaluated analytically
as signed-distance shapes per pixel, so they stay crisp at every distance.  The
opening 'line view' is a true 1D render: rays cast inside the plane from a
Flatlander's eye, first hit wins, brightness falls off with fog -- exactly how
Abbott's Flatlanders see.

usage:  render.py still <frame> out.png      |   render.py video out.mp4
"""
import math
import subprocess
import sys

import numpy as np
from scipy import ndimage

W, H = 1080, 1350
FPS = 30
NF = 90
VFOV = math.radians(46.0)
TV = math.tan(VFOV / 2)
TH = TV * W / H


def hexlin(h):
    h = h.lstrip('#')
    c = np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


# ---------------------------------------------------------------- palette
SKY_TOP = hexlin('#070b1f')
SKY_MID = hexlin('#1d1d46')
SKY_LOW = hexlin('#6b4a78')
HORIZ = hexlin('#ffb38a')
SUNGLOW = hexlin('#ffcf9e')
SHEET = hexlin('#1b2d6e')
GRID = hexlin('#5a6fb5')
VOID = hexlin('#03040c')
RING = hexlin('#fff0c8')
RINGW = hexlin('#ffb066')
PEARL = hexlin('#efe9f2')
IVORY = hexlin('#f4e7d2')
BEING_COLS = [hexlin(c) for c in ('#ff8a78', '#ffd27a', '#7fe6c8', '#7cc6ff', '#c7a8ff', '#ff9fc8')]
PUPIL = hexlin('#120f24')

KEY = np.array([-0.42, 0.50, -0.76], np.float32)
KEY /= np.linalg.norm(KEY)
KEYCOL = hexlin('#ffd9b0') * 1.15
FILL = np.array([0.55, 0.45, 0.70], np.float32)
FILL /= np.linalg.norm(FILL)
FILLCOL = hexlin('#9fb4ff') * 0.55

R_SPH = 8.0
SPH_XZ = np.array([0.6, -31.0], np.float32)
FOG_L = 150.0


def sphere_y(t):
    # touches the plane at t=0.12, sinks steadily
    return R_SPH - 0.365 * R_SPH * (t - 0.12)


def ring_r(t):
    y = sphere_y(t)
    return math.sqrt(max(0.0, R_SPH * R_SPH - y * y))


# ---------------------------------------------------------------- world
def gen_world(seed=11):
    rng = np.random.default_rng(seed)
    sx, sz = SPH_XZ
    houses = []
    for gx in range(-18, 19):
        for gz in range(-18, 6):
            cx = gx * 7.5 + rng.uniform(-2.2, 2.2)
            cz = gz * 7.5 + rng.uniform(-2.2, 2.2) - 2
            if math.hypot(cx - sx, cz - sz) < R_SPH + 4.5:
                continue
            if abs(cx) < 2.6 and -34 < cz < 3:
                continue
            if math.hypot(cx, cz) < 6:
                continue
            if rng.random() < 0.62:
                houses.append((cx, cz, rng.uniform(2.0, 2.9), rng.uniform(0, 2 * math.pi)))
    houses = np.array(houses, np.float32)

    beings = []  # cx, cz, kind, size, heading, col, vx, vz, look(0 heading / 1 sphere)

    def free(cx, cz, rad):
        if len(houses):
            d = np.hypot(houses[:, 0] - cx, houses[:, 1] - cz) - houses[:, 2] - rad
            if d.min() < 0.5:
                return False
        for b in beings[-400:]:
            if math.hypot(b[0] - cx, b[1] - cz) < b[3] * 0.6 + rad + 0.6:
                return False
        return True

    # the crowd gathered around the visitor
    tries = 0
    while tries < 4000 and sum(1 for b in beings if b[8] == 1) < 46:
        tries += 1
        a = rng.uniform(0, 2 * math.pi)
        rr = R_SPH + rng.uniform(1.2, 7.5)
        cx, cz = sx + rr * math.cos(a), sz + rr * math.sin(a)
        if abs(cx) < 1.6 and cz > sz:
            continue
        size = rng.uniform(0.95, 1.4)
        if not free(cx, cz, size * 0.6):
            continue
        hd = math.atan2(sz - cz, sx - cx) + rng.normal(0, 0.15)
        beings.append([cx, cz, int(rng.integers(0, 5)), size, hd, int(rng.integers(0, 6)), 0.0, 0.0, 1])
    # townsfolk
    tries = 0
    while tries < 30000 and len(beings) < 1100:
        tries += 1
        rr = 120 * rng.random() ** 1.6
        a = rng.uniform(0, 2 * math.pi)
        cx, cz = rr * math.cos(a), rr * math.sin(a) - 25
        if cz > 14:
            continue
        if math.hypot(cx - sx, cz - sz) < R_SPH + 1.0:
            continue
        if abs(cx) < 1.4 and -34 < cz < 2:
            continue
        if math.hypot(cx, cz) < 2.2:
            continue
        size = rng.uniform(0.85, 1.35)
        if not free(cx, cz, size * 0.6):
            continue
        hd = rng.uniform(0, 2 * math.pi)
        sp = rng.uniform(0.0, 0.55)
        beings.append([cx, cz, int(rng.integers(0, 5)), size, hd, int(rng.integers(0, 6)),
                       sp * math.cos(hd), sp * math.sin(hd), 0])
    # the observer whose eye we start in: a hexagon looking -z
    beings.append([0.0, 0.52, 3, 1.0, -math.pi / 2, 3, 0.0, 0.0, 2])
    return houses, beings


def being_poly(b, t):
    cx, cz, kind, s, hd = b[0] + b[6] * t, b[1] + b[7] * t, b[2], b[3], b[4]
    if kind == 0:  # isosceles triangle (soldier)
        loc = np.array([[0.62, 0.0], [-0.42, 0.30], [-0.42, -0.30]]) * s
    elif kind == 4:  # 'priest' -- many-sided
        n = 10
        a = np.arange(n) * 2 * np.pi / n
        loc = np.stack([np.cos(a), np.sin(a)], 1) * 0.5 * s
    else:
        n = {1: 4, 2: 5, 3: 6}[kind]
        a = np.arange(n) * 2 * np.pi / n
        loc = np.stack([np.cos(a), np.sin(a)], 1) * 0.5 * s
    c, sn = math.cos(hd), math.sin(hd)
    rot = np.array([[c, -sn], [sn, c]])
    v = loc @ rot.T
    v[:, 0] += cx
    v[:, 1] += cz
    eye = np.array([cx, cz]) + np.array([c, sn]) * (0.30 * s if kind == 0 else 0.26 * s)
    return v, eye


def house_poly(h):
    cx, cz, s, rot = h
    a = rot + np.arange(5) * 2 * np.pi / 5
    return np.stack([cx + s * np.cos(a), cz + s * np.sin(a)], 1)


# ---------------------------------------------------------------- helpers
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def sky(d):
    """d: (...,3) unit directions -> linear radiance."""
    e = d[..., 1:2]
    hz = d[..., [0, 2]]
    kh = KEY[[0, 2]] / np.linalg.norm(KEY[[0, 2]])
    sunw = np.clip((hz * kh).sum(-1, keepdims=True) / np.maximum(np.linalg.norm(hz, axis=-1, keepdims=True), 1e-4), 0, 1)
    c = HORIZ * 0.9
    c = c + (SKY_LOW - c) * smoothstep(0.0, 0.07, e)
    c = c + (SKY_MID - c) * smoothstep(0.05, 0.28, e)
    c = c + (SKY_TOP - c) * smoothstep(0.25, 0.85, e)
    glow = sunw ** 4 * np.exp(-np.maximum(e, 0) / 0.07) * 0.55 + sunw ** 24 * np.exp(-np.maximum(e, 0) / 0.025) * 0.9
    c = c + SUNGLOW * glow
    below = e < 0
    k = smoothstep(0.0, 0.25, -e)
    bc = c * (1 - k) + (SHEET * 0.7 + RINGW * 0.05) * k
    return np.where(below, bc, c).astype(np.float32)


def fog_color(d):
    dd = d.copy()
    dd[..., 1] = 0.012
    g = sky(dd)
    return (SKY_LOW * 0.30 + SHEET * 0.25 + g * 0.18).astype(np.float32)


def tonemap(x):
    x = np.maximum(x, 0)
    y = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
    y = np.clip(y, 0, 1)
    return np.where(y <= 0.0031308, 12.92 * y, 1.055 * y ** (1 / 2.4) - 0.055)


def bloom(img, strength=0.5):
    lum = img.mean(-1, keepdims=True)
    br = img * np.clip((lum - 0.9) / 1.5, 0, 1)
    out = np.zeros_like(img)
    small = br
    acc = []
    for i, s in enumerate((2, 5, 12, 30)):
        f = 2 ** min(i, 2)
        sm = br[::f, ::f]
        bl = ndimage.gaussian_filter(sm, (s / f, s / f, 0))
        if f > 1:
            bl = ndimage.zoom(bl, (img.shape[0] / bl.shape[0], img.shape[1] / bl.shape[1], 1), order=1)
        acc.append(bl)
    out = 0.35 * acc[0] + 0.3 * acc[1] + 0.25 * acc[2] + 0.2 * acc[3]
    return img + out * strength


# ---------------------------------------------------------------- 1D Flatlander view
def line_view(t, world, n=2160):
    houses, beings = world
    xs = ((np.arange(n) + 0.5) / n * 2 - 1) * TH
    dirs = np.stack([xs, -np.ones(n)], 1)
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    A, B, col, emi = [], [], [], []
    for b in beings:
        if b[8] == 2:
            continue
        v, _ = being_poly(b, t)
        if v[:, 1].min() > 1 or abs(v[:, 0].mean()) > 70 or v[:, 1].mean() < -90:
            continue
        A.append(v)
        B.append(np.roll(v, -1, 0))
        k = len(v)
        col += [BEING_COLS[b[5]]] * k
        emi += [0.5] * k
    for h in houses:
        v = house_poly(h)
        if v[:, 1].min() > 1 or abs(v[:, 0].mean()) > 70 or v[:, 1].mean() < -90:
            continue
        A.append(v[:4])
        B.append(v[1:5])  # last edge open: the door
        col += [IVORY * 0.8] * 4
        emi += [0.25] * 4
    A = np.concatenate(A)
    B = np.concatenate(B)
    col = np.array(col, np.float32)
    E = B - A
    # ray o=0: s*d = A + u*E  -> solve
    dx, dz = dirs[:, 0:1], dirs[:, 1:2]
    den = dx * E[None, :, 1] - dz * E[None, :, 0]
    den = np.where(np.abs(den) < 1e-9, 1e-9, den)
    s = (A[None, :, 0] * E[None, :, 1] - A[None, :, 1] * E[None, :, 0]) / den
    u = (A[None, :, 0] * dz - A[None, :, 1] * dx) / den
    ok = (s > 0.05) & (u >= 0) & (u <= 1)
    s = np.where(ok, s, np.inf)
    idx = np.argmin(s, 1)
    sh = s[np.arange(n), idx]
    nrm = np.stack([E[:, 1], -E[:, 0]], 1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    face = np.abs((nrm[idx] * dirs).sum(1))
    kh = KEY[[0, 2]] / np.linalg.norm(KEY[[0, 2]])
    lam = np.abs((nrm[idx] * kh).sum(1))
    shade = 0.25 + 0.55 * face + 0.35 * lam
    c = col[idx] * shade[:, None] * 1.1
    # the visitor: a circle in the plane
    r = ring_r(t)
    hitc = np.full(n, np.inf)
    cshade = np.zeros(n)
    if r > 1e-4:
        cc = SPH_XZ.astype(np.float64)
        bq = (dirs * cc).sum(1)
        disc = bq * bq - (cc @ cc - r * r)
        okc = disc > 0
        sc = bq - np.sqrt(np.maximum(disc, 0))
        hitc = np.where(okc & (sc > 0), sc, np.inf)
        p = dirs * sc[:, None]
        nn = (p - cc) / r
        cshade = np.clip(-(nn * dirs).sum(1), 0, 1)
    usec = hitc < sh
    dist = np.where(usec, hitc, sh)
    vis = RING[None, :] * (1.2 + 3.2 * cshade[:, None] ** 1.5) + RINGW[None, :] * 0.8
    c = np.where(usec[:, None], vis, c)
    c = np.where(np.isfinite(dist)[:, None], c, 0)
    fogf = np.exp(-np.where(np.isfinite(dist), dist, 1e9) / 26.0)[:, None]
    fc = (HORIZ * 0.10 + SKY_LOW * 0.18)[None, :]
    out = c * fogf + fc * (1 - fogf)
    # visitor glow should not be fogged as strongly: it is light
    out = np.where(usec[:, None], c * (0.55 + 0.45 * fogf) + fc * (1 - fogf) * 0.3, out)
    out = out.reshape(n // 2, 2, 3).mean(1)
    return out.astype(np.float32)


def compose_line(L, row, alpha):
    img = np.zeros((H, W, 3), np.float32)
    dy = np.arange(H, dtype=np.float32) - row
    core = np.exp(-(dy / 1.35) ** 2)
    g1 = np.exp(-np.abs(dy) / 5.0) * 0.30
    g2 = np.exp(-np.abs(dy) / 26.0) * 0.10
    g3 = np.exp(-np.abs(dy) / 120.0) * 0.035
    Lb = ndimage.gaussian_filter1d(L, 12, axis=0)
    Lbb = ndimage.gaussian_filter1d(L, 80, axis=0)
    img += core[:, None, None] * L[None] * 2.2
    img += g1[:, None, None] * Lb[None] * 1.5
    img += g2[:, None, None] * Lb[None]
    img += g3[:, None, None] * Lbb[None] * 1.5
    return img * alpha


# ---------------------------------------------------------------- 3D render
def camera(t):
    x = np.clip((t - 0.98) / 1.95, 0, 1)
    s = 1 - (1 - x ** 1.55) ** 3.2
    drift = max(0.0, t - 0.98) * 0.18
    C = np.array([0.0 + 3.0 * s + drift * 1.2, 0.0 + 9.2 * s + drift * 0.3, 0.0 + 3.0 * s + drift * 0.6], np.float32)
    pitch = math.radians(-16.5 * s)
    yaw = math.radians(-6.0 * s - drift * 1.5)
    fwd = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)], np.float32)
    right = np.array([math.cos(yaw), 0, math.sin(yaw)], np.float32)
    up = np.cross(right, fwd)
    return C, fwd, right, up, s


def project(P, C, fwd, right, up):
    v = P - C
    zc = v @ fwd
    sx = (v @ right) / (zc * TH)
    sy = (v @ up) / (zc * TV)
    return (sx + 1) / 2 * W, (1 - sy) / 2 * H, zc


def sdf_poly(qx, qz, V):
    """approx signed distance to convex polygon V (CCW or CW)."""
    n = len(V)
    cen = V.mean(0)
    d = np.full(qx.shape, -1e9, np.float32)
    for i in range(n):
        a, b = V[i], V[(i + 1) % n]
        e = b - a
        nn = np.array([e[1], -e[0]])
        nn /= np.linalg.norm(nn)
        if (cen - a) @ nn > 0:
            nn = -nn
        d = np.maximum(d, (qx - a[0]) * nn[0] + (qz - a[1]) * nn[1])
    return d


def seg_dist(qx, qz, a, b):
    e = b - a
    tt = np.clip(((qx - a[0]) * e[0] + (qz - a[1]) * e[1]) / (e @ e), 0, 1)
    return np.hypot(qx - a[0] - tt * e[0], qz - a[1] - tt * e[1])


def cov(sd, fp):
    return np.clip(0.5 - sd / fp, 0, 1)


def render3d(t, world):
    houses, beings = world
    C, fwd, right, up, s = camera(t)
    xs = ((np.arange(W, dtype=np.float32) + 0.5) / W * 2 - 1) * TH
    ys = (1 - (np.arange(H, dtype=np.float32) + 0.5) / H * 2) * TV
    D = fwd[None, None] + xs[None, :, None] * right[None, None] + ys[:, None, None] * up[None, None]
    D /= np.linalg.norm(D, axis=-1, keepdims=True)
    pa = 2 * TV / H
    Sy = sphere_y(t)
    S = np.array([SPH_XZ[0], Sy, SPH_XZ[1]], np.float32)
    r = ring_r(t)

    img = sky(D)
    dy = D[..., 1]
    hitp = dy < -1e-5
    tp = np.where(hitp, -C[1] / np.where(hitp, dy, -1), 1e6).astype(np.float32)
    Qx = C[0] + tp * D[..., 0]
    Qz = C[2] + tp * D[..., 2]
    fp = np.where(hitp, tp * pa / np.maximum(np.abs(dy), 1e-3) ** 0.6, 1e9).astype(np.float32)
    fp = np.maximum(fp, 1e-4)

    # ---- sheet albedo / emission / alpha
    alb = np.broadcast_to(SHEET, (H, W, 3)).copy()
    emi = np.zeros((H, W, 3), np.float32)
    alpha = np.full((H, W), 0.62, np.float32)

    # graph-paper grid
    sp = 2.0
    gw = 0.035
    for Q in (Qx, Qz):
        dl = np.abs((Q / sp + 0.5) % 1.0 - 0.5) * sp
        wd = np.maximum(gw, fp)
        a = (gw / wd) * np.clip((wd / 2 + fp / 2 - dl) / fp, 0, 1)
        fade = np.clip(1.4 - fp / (sp * 0.35), 0, 1)
        a = a * fade + (gw / sp) * (1 - fade)
        emi += (GRID * 0.22)[None, None] * a[..., None]

    # shapes (screen-bbox regions)
    def region(cx, cz, rad):
        pts = np.array([[cx - rad, 0, cz - rad], [cx + rad, 0, cz - rad], [cx - rad, 0, cz + rad], [cx + rad, 0, cz + rad]], np.float32)
        px, py, zc = project(pts, C, fwd, right, up)
        if (zc < 0.05).any():
            if (zc < 0.05).all():
                return None
            return (0, H, 0, W)
        x0, x1 = int(max(0, px.min() - 2)), int(min(W, px.max() + 3))
        y0, y1 = int(max(0, py.min() - 2)), int(min(H, py.max() + 3))
        if x0 >= x1 or y0 >= y1:
            return None
        return (y0, y1, x0, x1)

    def paint(reg, a, col_alb, col_emi, al=0.97):
        y0, y1, x0, x1 = reg
        sl = (slice(y0, y1), slice(x0, x1))
        a3 = a[..., None]
        alb[sl] = alb[sl] * (1 - a3) + col_alb * a3
        emi[sl] = emi[sl] * (1 - a3) + col_emi * a3
        alpha[sl] = alpha[sl] * (1 - a) + al * a

    for h in houses:
        if math.hypot(h[0] - C[0], h[1] - C[2]) > 140:
            continue
        reg = region(h[0], h[1], h[2] + 0.3)
        if reg is None:
            continue
        y0, y1, x0, x1 = reg
        qx, qz, f = Qx[y0:y1, x0:x1], Qz[y0:y1, x0:x1], fp[y0:y1, x0:x1]
        V = house_poly(h)
        sd = sdf_poly(qx, qz, V)
        fill = cov(sd, f)
        if fill.max() <= 0:
            continue
        paint(reg, fill * 0.55, IVORY * 0.10, IVORY * 0.025, 0.8)
        # walls with a door gap on the last edge
        wd = np.full(qx.shape, 1e9, np.float32)
        for i in range(5):
            a_, b_ = V[i], V[(i + 1) % 5]
            if i == 4:
                m = (a_ + b_) / 2
                e = (b_ - a_) * 0.22
                wd = np.minimum(wd, seg_dist(qx, qz, a_, m - e))
                wd = np.minimum(wd, seg_dist(qx, qz, m + e, b_))
            else:
                wd = np.minimum(wd, seg_dist(qx, qz, a_, b_))
        wa = cov(wd - 0.07, f)
        paint(reg, wa, IVORY * 0.75, IVORY * 0.28, 0.98)

    sxz = SPH_XZ
    for b in beings:
        bx, bz = b[0] + b[6] * t, b[1] + b[7] * t
        if math.hypot(bx - C[0], bz - C[2]) > 120:
            continue
        reg = region(bx, bz, b[3] * 0.75)
        if reg is None:
            continue
        y0, y1, x0, x1 = reg
        qx, qz, f = Qx[y0:y1, x0:x1], Qz[y0:y1, x0:x1], fp[y0:y1, x0:x1]
        V, eye = being_poly(b, t)
        sd = sdf_poly(qx, qz, V)
        a = cov(sd, f)
        if a.max() <= 0:
            continue
        colr = BEING_COLS[b[5]]
        inner = np.clip(-sd / 0.18, 0, 1)[..., None]
        ca = colr * (1.05 - 0.45 * inner)
        paint(reg, a, ca, colr * (0.55 - 0.3 * inner), 0.98)
        # eye
        es = b[3] * 0.13
        ed = np.hypot(qx - eye[0], qz - eye[1]) - es
        ea = cov(ed, f)
        if ea.max() > 0:
            paint(reg, ea, IVORY * 0.9, IVORY * 0.55, 0.99)
            if b[8] == 1:
                lv = np.array([sxz[0] - eye[0], sxz[1] - eye[1]])
            else:
                lv = np.array([math.cos(b[4]), math.sin(b[4])])
            lv = lv / (np.linalg.norm(lv) + 1e-6) * es * 0.45
            pd = np.hypot(qx - eye[0] - lv[0], qz - eye[1] - lv[1]) - es * 0.5
            paint(reg, cov(pd, f), PUPIL, PUPIL * 0.0, 0.99)

    # ---- lighting on the sheet
    wx, wy, wz = S[0] - Qx, S[1], S[2] - Qz
    sstar = wx * KEY[0] + wy * KEY[1] + wz * KEY[2]
    px_ = wx - sstar * KEY[0]
    py_ = wy - sstar * KEY[1]
    pz_ = wz - sstar * KEY[2]
    dist = np.sqrt(px_ ** 2 + py_ ** 2 + pz_ ** 2)
    pen = 0.25 + 0.05 * np.maximum(sstar, 0)
    shadow = 1 - smoothstep(-pen, pen, R_SPH - dist) * (sstar > 0)
    dring = np.hypot(Qx - S[0], Qz - S[2])
    dr = np.abs(dring - r)
    ringlight = np.exp(-dr / 5.0) * 1.5 + np.exp(-dr / 1.2) * 1.6 + np.exp(-dr / 0.4) * 1.0
    ringlight *= min(1.0, r / 1.5)
    light = (np.array([0.12, 0.14, 0.22], np.float32) + KEYCOL * (0.32 * KEY[1]) * shadow[..., None]
             + (RINGW * 0.8 + RING * 0.2) * ringlight[..., None])
    sheet = alb * light + emi
    # ring itself: a luminous seam
    core_w = 0.10
    wdth = np.maximum(core_w, fp)
    ca = (core_w / wdth) * np.clip((wdth / 2 + fp / 2 - dr) / fp, 0, 1)
    halo = np.exp(-dr / 0.35) * 0.9
    sheet = sheet + RING * (ca * 9.0)[..., None] * min(1.0, r / 0.5) + RINGW * (halo * min(1.0, r / 1.0))[..., None]

    # glossy reflection of sky (and of the sphere) in the sheet
    F0 = 0.03
    F = F0 + (1 - F0) * (1 - np.abs(dy)) ** 5
    Rd = D.copy()
    Rd[..., 1] = -Rd[..., 1]
    refl = sky(Rd)

    # ---- sphere
    def sphere_hit(O, Dd):
        oc = O - S
        b_ = (oc * Dd).sum(-1)
        c_ = (oc * oc).sum(-1) - R_SPH * R_SPH
        disc = b_ * b_ - c_
        t0 = -b_ - np.sqrt(np.maximum(disc, 0))
        dmin = np.sqrt(np.maximum((oc * oc).sum(-1) - b_ * b_, 0))
        return t0, disc, dmin, b_

    def shade_sphere(P, N, V_, under=False):
        ndl = (N * KEY).sum(-1, keepdims=True)
        wrap = np.clip((ndl + 0.25) / 1.25, 0, 1)
        ndv = np.clip((N * V_).sum(-1, keepdims=True), 0, 1)
        Fs = 0.05 + 0.95 * (1 - ndv) ** 4
        Rr = 2 * (N * V_).sum(-1, keepdims=True) * N - V_
        env = sky(Rr / np.linalg.norm(Rr, axis=-1, keepdims=True))
        hemi = SKY_MID * 0.9 * (0.5 + 0.5 * N[..., 1:2]) + SHEET * 0.6 * (0.5 - 0.5 * N[..., 1:2])
        irid = 0.5 + 0.5 * np.cos(9.0 * (1 - ndv) + np.array([0.0, 2.1, 4.2], np.float32))
        fill = np.clip((N * FILL).sum(-1, keepdims=True), 0, 1)
        base = PEARL * (KEYCOL * wrap * 1.15 + hemi * 1.05 + FILLCOL * fill ** 1.8 * 0.9 + 0.04)
        hv = KEY[None, None] + V_
        hv /= np.linalg.norm(hv, axis=-1, keepdims=True)
        spec = np.clip((N * hv).sum(-1, keepdims=True), 0, 1) ** 90 * 6.0
        col = base * (1 - Fs) + env * Fs * 1.3 + irid * Fs * 0.35 + KEYCOL * spec
        yy = np.abs(P[..., 1:2])
        col = col + (RINGW * 1.6 + RING * 0.8) * np.exp(-yy / 0.9) * min(1.0, r / 1.5)
        if under:
            col = col * np.array([0.35, 0.42, 0.65], np.float32) * np.exp(-yy / 9.0)
        return col

    O = np.broadcast_to(C, D.shape)
    t0, disc, dmin, bq = sphere_hit(O, D)
    tdist = np.maximum(-bq, 1e-3)
    scov = np.clip((R_SPH - dmin) / (tdist * pa) + 0.5, 0, 1)
    scov = np.where(bq < 0, scov, 0)
    th = np.where(disc > 0, t0, -bq)
    Ps = C + th[..., None] * D
    Ns = (Ps - S) / np.linalg.norm(Ps - S, axis=-1, keepdims=True)
    above = (Ps[..., 1] >= 0) & (scov > 0)
    below = (Ps[..., 1] < 0) & (scov > 0)

    # reflected sphere in the sheet (upper part only)
    Qp = np.stack([Qx, np.zeros_like(Qx), Qz], -1)
    Qp = np.where(hitp[..., None], Qp, 0)
    rt0, rdisc, rdmin, rbq = sphere_hit(Qp, Rd)
    rhit = hitp & (rdisc > 0) & (rt0 > 0)
    if rhit.any():
        Pr = Qp + rt0[..., None] * Rd
        Nr = (Pr - S) / R_SPH
        rc = shade_sphere(Pr, Nr, -Rd)
        refl = np.where((rhit & (Pr[..., 1] > 0))[..., None], rc, refl)

    sheet = sheet * (1 - F[..., None]) + refl * F[..., None] * 0.9

    behind = np.broadcast_to(VOID, (H, W, 3)).copy()
    if below.any():
        sc_ = shade_sphere(Ps, Ns, -D, under=True)
        behind = np.where(below[..., None], behind * (1 - scov[..., None]) + sc_ * scov[..., None], behind)
    plane_col = sheet * alpha[..., None] + behind * (1 - alpha[..., None]) * np.array([0.55, 0.65, 1.0], np.float32)
    fogf = np.exp(-tp / FOG_L)[..., None]
    fcol = fog_color(D)
    plane_col = plane_col * fogf + fcol * (1 - fogf)
    img = np.where(hitp[..., None], plane_col, img)
    # horizon blend for anti-aliasing
    if above.any():
        sc = shade_sphere(Ps, Ns, -D)
        a = (scov * above)[..., None]
        img = img * (1 - a) + sc * a

    depth = np.where(above, th, np.where(hitp, tp, 1e4)).astype(np.float32)
    return img.astype(np.float32), depth, C, s


def dof(img, depth, focus, k):
    coc = k * np.abs(1 - focus / np.maximum(depth, 1e-3))
    coc = np.clip(coc, 0, 14)
    levels = [0, 1.5, 3, 6, 10, 14]
    blurs = [img] + [ndimage.gaussian_filter(img, (l / 2, l / 2, 0)) for l in levels[1:]]
    out = np.zeros_like(img)
    for i in range(len(levels) - 1):
        l0, l1 = levels[i], levels[i + 1]
        w = np.clip((coc - l0) / (l1 - l0), 0, 1)
        m = (coc >= l0) & (coc < l1)
        if i == len(levels) - 2:
            m = coc >= l0
        out = np.where(m[..., None], blurs[i] * (1 - w[..., None]) + blurs[i + 1] * w[..., None], out)
    return out


WORLD = None


def frame(f):
    global WORLD
    if WORLD is None:
        WORLD = gen_world()
    t = f / FPS
    C, fwd, right, up, s = camera(t)
    la = 1 - smoothstep(0.0, 0.22, s)
    pitch = math.asin(float(fwd[1]))
    row = (1 - math.tan(-pitch) / TV) / 2 * H
    out = np.zeros((H, W, 3), np.float32)
    if s > 1e-4:
        img, depth, C, s = render3d(t, WORLD)
        focus = float(np.linalg.norm(np.array([SPH_XZ[0], 0, SPH_XZ[1] + R_SPH * 0.6]) - C))
        img = dof(img, depth, focus, 7.0 * min(1, s * 2))
        a3 = smoothstep(0.0, 0.25, s)
        out += img * a3
    if la > 0:
        L = line_view(t, WORLD)
        out = out * (1 - la) + compose_line(L, row, 1.0) * la
    out = bloom(out, 0.55)
    # vignette + grain
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = 1 - 0.32 * (((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2) * 2.2
    out *= v[..., None]
    o = tonemap(out)
    rng = np.random.default_rng(f)
    o = o + rng.normal(0, 0.008, o.shape).astype(np.float32)
    return (np.clip(o, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == '__main__':
    from PIL import Image
    if sys.argv[1] == 'still':
        f = int(sys.argv[2])
        Image.fromarray(frame(f)).save(sys.argv[3])
    elif sys.argv[1] == 'video':
        out = sys.argv[2]
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                              '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '16',
                              '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out],
                             stdin=subprocess.PIPE)
        import multiprocessing as mp
        nw = int(sys.argv[3]) if len(sys.argv) > 3 else 2
        with mp.Pool(nw) as pool:
            for f, fr in enumerate(pool.imap(frame, range(NF))):
                p.stdin.write(fr.tobytes())
                print('frame', f, flush=True)
        p.stdin.close()
        p.wait()
