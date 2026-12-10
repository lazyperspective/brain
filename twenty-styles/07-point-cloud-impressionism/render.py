#!/usr/bin/env python3
"""07 point-cloud impressionism: a colossal waterfall at dusk, drawn as millions of points.

usage:
  python render.py still <t> <out.png> [scale]
  python render.py video
"""
import os, sys, math, time, subprocess
os.environ.setdefault('NUMBA_NUM_THREADS', '1')
import numpy as np
import numba as nb
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom

HERE = os.path.dirname(os.path.abspath(__file__))
W0, H0 = 1080, 1920
T = 5.0
NF = 150
FPS = 30
FOV = 52.0

ZF = 420.0      # head wall / fall plane
HL = 260.0      # lip height
FALL_X0, FALL_X1 = -38.0, 16.0      # falling part of the curtain
RISE_X0, RISE_X1 = 21.0, 33.0       # the part that falls upward

# ----------------------------------------------------------------------------- noise
@nb.njit(cache=True, inline='always')
def _hash(ix, iy, iz, seed):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF) / 16777215.0


@nb.njit(cache=True)
def vnoise(x, y, z, seed):
    fx0 = math.floor(x); fy0 = math.floor(y); fz0 = math.floor(z)
    ix = int(fx0); iy = int(fy0); iz = int(fz0)
    fx = x - fx0; fy = y - fy0; fz = z - fz0
    ux = fx * fx * (3 - 2 * fx); uy = fy * fy * (3 - 2 * fy); uz = fz * fz * (3 - 2 * fz)
    c000 = _hash(ix, iy, iz, seed); c100 = _hash(ix + 1, iy, iz, seed)
    c010 = _hash(ix, iy + 1, iz, seed); c110 = _hash(ix + 1, iy + 1, iz, seed)
    c001 = _hash(ix, iy, iz + 1, seed); c101 = _hash(ix + 1, iy, iz + 1, seed)
    c011 = _hash(ix, iy + 1, iz + 1, seed); c111 = _hash(ix + 1, iy + 1, iz + 1, seed)
    a = c000 + (c100 - c000) * ux; b = c010 + (c110 - c010) * ux
    c = c001 + (c101 - c001) * ux; d = c011 + (c111 - c011) * ux
    e = a + (b - a) * uy; f = c + (d - c) * uy
    return 2.0 * (e + (f - e) * uz) - 1.0


@nb.njit(cache=True)
def fbm_v(X, Y, Z, octaves, seed):
    n = X.shape[0]
    out = np.empty(n, np.float64)
    for i in range(n):
        x = X[i]; y = Y[i]; z = Z[i]
        a = 0.5; s = 0.0; nm = 0.0
        for o in range(octaves):
            s += a * vnoise(x, y, z, seed + o * 31)
            nm += a
            x = x * 2.03 + 1.7; y = y * 2.03 - 0.3; z = z * 2.03 + 0.9
            a *= 0.5
        out[i] = s / nm
    return out


def fbm(x, y, z, octaves=4, seed=0):
    x = np.ascontiguousarray(np.broadcast_to(x, np.broadcast(x, y, z).shape).ravel(), dtype=np.float64)
    y = np.ascontiguousarray(np.broadcast_to(y, x.shape).ravel(), dtype=np.float64)
    z = np.ascontiguousarray(np.broadcast_to(z, x.shape).ravel(), dtype=np.float64)
    return fbm_v(x, y, z, octaves, seed)


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def nrm(v):
    return v / np.linalg.norm(v)

# ----------------------------------------------------------------------------- camera
def camera(t, scale=1.0):
    u = min(max(t / T, 0.0), 1.0)
    e = 1.0 - (1.0 - u) ** 2.2          # slow orbit that eases into a calm hold
    az = math.radians(-3.0 + 6.0 * e)
    R = 90.0
    piv = np.array([-6.0, 0.0, 22.0])
    pos = np.array([piv[0] + R * math.sin(az), 111.0 + 4.0 * e, piv[2] - R * math.cos(az)])
    tgt = np.array([-2.0, 182.0, ZF])
    fwd = nrm(tgt - pos)
    right = nrm(np.cross(np.array([0.0, 1.0, 0.0]), fwd))
    up = np.cross(fwd, right)
    Rm = np.stack([right, up, fwd])
    h = H0 * scale
    f = (h / 2) / math.tan(math.radians(FOV / 2))
    return pos, Rm, f


def proj_np(P, cam, w, h):
    pos, Rm, f = cam
    d = (P - pos) @ Rm.T
    z = d[:, 2]
    zz = np.maximum(z, 1e-3)
    sx = w / 2 + f * d[:, 0] / zz
    sy = h / 2 - f * d[:, 1] / zz
    return sx, sy, z


def visible_any(P, cams, margin=0.12):
    keep = np.zeros(len(P), bool)
    for c in cams:
        sx, sy, z = proj_np(P, c, W0, H0)
        keep |= (z > 1) & (sx > -margin * W0) & (sx < (1 + margin) * W0) & (sy > -margin * H0) & (sy < (1 + margin) * H0)
    return keep


def thin_prob(P, area_per, cam, A_target):
    pos, Rm, f = cam
    z = (P - pos) @ Rm[2]
    z = np.maximum(z, 1.0)
    return np.clip(area_per * (f / z) ** 2 / A_target, 0, 1)


def dot_radius(P, area_per, p, cam, k=0.34, lo=0.72, hi=2.0):
    pos, Rm, f = cam
    z = np.maximum((P - pos) @ Rm[2], 1.0)
    sp = np.sqrt(area_per / np.maximum(p, 1e-6)) * f / z
    return np.clip(k * sp, lo, hi)

# ----------------------------------------------------------------------------- render kernels
@nb.njit(cache=True)
def project(P, cp, R, f, w, h, sx, sy, sz):
    for i in range(P.shape[0]):
        dx = P[i, 0] - cp[0]; dy = P[i, 1] - cp[1]; dz = P[i, 2] - cp[2]
        zc = dx * R[2, 0] + dy * R[2, 1] + dz * R[2, 2]
        sz[i] = zc
        if zc > 0.5:
            xc = dx * R[0, 0] + dy * R[0, 1] + dz * R[0, 2]
            yc = dx * R[1, 0] + dy * R[1, 1] + dz * R[1, 2]
            sx[i] = w * 0.5 + f * xc / zc
            sy[i] = h * 0.5 - f * yc / zc
        else:
            sx[i] = -1e9; sy[i] = -1e9


@nb.njit(cache=True)
def splat_depth(sx, sy, sz, rad, zbuf):
    h, w = zbuf.shape
    for i in range(sx.shape[0]):
        z = sz[i]
        if z <= 0.5:
            continue
        x = sx[i]; y = sy[i]; r = rad[i]
        if x < -r - 2 or y < -r - 2 or x > w + r + 1 or y > h + r + 1:
            continue
        x0 = max(int(x - r - 0.5), 0); x1 = min(int(x + r + 0.5), w - 1)
        y0 = max(int(y - r - 0.5), 0); y1 = min(int(y + r + 0.5), h - 1)
        for py in range(y0, y1 + 1):
            for px in range(x0, x1 + 1):
                dx = px + 0.5 - x; dy = py + 0.5 - y
                cov = r + 0.5 - math.sqrt(dx * dx + dy * dy)
                if cov > 0.3 and z < zbuf[py, px]:
                    zbuf[py, px] = z


@nb.njit(cache=True)
def splat_color(sx, sy, sz, rad, col, zbuf, acc, wsum):
    h, w = zbuf.shape
    for i in range(sx.shape[0]):
        z = sz[i]
        if z <= 0.5:
            continue
        x = sx[i]; y = sy[i]; r = rad[i]
        if x < -r - 2 or y < -r - 2 or x > w + r + 1 or y > h + r + 1:
            continue
        x0 = max(int(x - r - 0.5), 0); x1 = min(int(x + r + 0.5), w - 1)
        y0 = max(int(y - r - 0.5), 0); y1 = min(int(y + r + 0.5), h - 1)
        for py in range(y0, y1 + 1):
            for px in range(x0, x1 + 1):
                dx = px + 0.5 - x; dy = py + 0.5 - y
                cov = r + 0.5 - math.sqrt(dx * dx + dy * dy)
                if cov <= 0.0:
                    continue
                if cov > 1.0:
                    cov = 1.0
                if z <= zbuf[py, px] * 1.006 + 0.1:
                    acc[py, px, 0] += cov * col[i, 0]
                    acc[py, px, 1] += cov * col[i, 1]
                    acc[py, px, 2] += cov * col[i, 2]
                    wsum[py, px] += cov


@nb.njit(cache=True)
def splat_add(sx, sy, sz, rad, col, opa, zbuf, add, op):
    h, w = zbuf.shape
    for i in range(sx.shape[0]):
        z = sz[i]
        if z <= 0.5:
            continue
        x = sx[i]; y = sy[i]; r = rad[i]
        if x < -r - 2 or y < -r - 2 or x > w + r + 1 or y > h + r + 1:
            continue
        cx = int(x); cy = int(y)
        if cx >= 0 and cy >= 0 and cx < w and cy < h:
            if z > zbuf[cy, cx] * 1.003 + 0.2:
                continue
        x0 = max(int(x - r - 0.5), 0); x1 = min(int(x + r + 0.5), w - 1)
        y0 = max(int(y - r - 0.5), 0); y1 = min(int(y + r + 0.5), h - 1)
        for py in range(y0, y1 + 1):
            for px in range(x0, x1 + 1):
                dx = px + 0.5 - x; dy = py + 0.5 - y
                cov = r + 0.5 - math.sqrt(dx * dx + dy * dy)
                if cov <= 0.0:
                    continue
                if cov > 1.0:
                    cov = 1.0
                add[py, px, 0] += cov * col[i, 0]
                add[py, px, 1] += cov * col[i, 1]
                add[py, px, 2] += cov * col[i, 2]
                op[py, px] += cov * opa[i]


@nb.njit(cache=True)
def splat_streak(ax, ay, bx, by, sz, col, opa, zbuf, add, op):
    """segment from (bx,by) tail to (ax,ay) head, energy col, head brighter, bilinear deposit."""
    h, w = zbuf.shape
    for i in range(ax.shape[0]):
        z = sz[i]
        if z <= 0.5:
            continue
        x1 = ax[i]; y1 = ay[i]; x0 = bx[i]; y0 = by[i]
        if (x1 < -40 and x0 < -40) or (y1 < -40 and y0 < -40) or (x1 > w + 40 and x0 > w + 40) or (y1 > h + 40 and y0 > h + 40):
            continue
        L = math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2)
        if L > 80:
            continue
        n = int(L) + 1
        norm = 0.0
        for k in range(n):
            norm += (k + 1.0)
        for k in range(n):
            s = (k + 0.5) / n
            x = x0 + (x1 - x0) * s - 0.5; y = y0 + (y1 - y0) * s - 0.5
            ix = int(math.floor(x)); iy = int(math.floor(y))
            if ix < 0 or iy < 0 or ix >= w - 1 or iy >= h - 1:
                continue
            if z > zbuf[iy, ix] * 1.003 + 0.2:
                continue
            wk = (k + 1.0) / norm
            fx = x - ix; fy = y - iy
            for oy in range(2):
                for ox in range(2):
                    ww = wk * (fx if ox else 1 - fx) * (fy if oy else 1 - fy)
                    add[iy + oy, ix + ox, 0] += ww * col[i, 0]
                    add[iy + oy, ix + ox, 1] += ww * col[i, 1]
                    add[iy + oy, ix + ox, 2] += ww * col[i, 2]
                    op[iy + oy, ix + ox] += ww * opa[i]

# ----------------------------------------------------------------------------- palette / light
SKY_AMB = np.array([0.050, 0.075, 0.175])
FALL_LIGHT = np.array([0.55, 0.70, 1.00])
DUSK = np.array([1.00, 0.48, 0.20])
LANTERN = np.array([1.00, 0.52, 0.18])
TINTS = np.array([[1.30, 0.92, 0.62],   # warm fleck
                  [0.72, 0.95, 1.35],   # ultramarine fleck
                  [1.15, 0.78, 1.20],   # violet/rose
                  [0.78, 1.15, 1.05],   # teal
                  [1.00, 1.00, 1.00]])
TINT_P = np.array([0.14, 0.30, 0.16, 0.16, 0.24])


def broken(rng, n, strength=1.0):
    k = rng.choice(len(TINTS), size=n, p=TINT_P)
    t = TINTS[k] ** strength
    t /= (t @ np.array([0.3, 0.55, 0.15]))[:, None]
    return t


def sky_color(d):
    """d: (N,3) unit directions -> linear radiance. Dusk glow sits low behind the fall."""
    el = np.degrees(np.arcsin(np.clip(d[:, 1], -1, 1)))
    az = np.degrees(np.arctan2(d[:, 0], d[:, 2]))
    top = np.array([0.006, 0.010, 0.045])
    mid = np.array([0.020, 0.045, 0.130])
    a = sstep(42, 22, el)[:, None]
    c = top * (1 - a) + mid * a
    g = np.exp(-((el - 21.0) / 7.0) ** 2) * np.exp(-(az / 26.0) ** 2)
    rose = np.array([0.26, 0.09, 0.10])
    amber = np.array([1.0, 0.42, 0.12])
    g2 = np.exp(-((el - 18.5) / 4.0) ** 2) * np.exp(-(az / 20.0) ** 2)
    c = c + rose * g[:, None] * 0.30 + amber * g2[:, None] * 0.75
    return c


def haze(P, col, cam, dist=1100.0, amount=1.0):
    pos = cam[0]
    v = P - pos
    d = np.linalg.norm(v, axis=1)
    dirs = v / d[:, None]
    hz = np.array([0.020, 0.036, 0.095]) + np.array([0.05, 0.03, 0.04]) * sstep(10, 22, np.degrees(np.arcsin(dirs[:, 1])))[:, None] * 0
    f = (1 - np.exp(-d / dist))[:, None] * amount
    return col * (1 - f) + hz * f

# ----------------------------------------------------------------------------- geometry
def wbase(z):
    return 30.0 + 22.0 * sstep(150, 420, z)


def rim_h(z, side):
    return 300.0 + 55.0 * (1 - np.clip((z - 60) / 360, 0, 1)) + 22 * fbm(z * 0.012, side * 7.0, 3.3, 4, 11)


def wall_w(y, z, side):
    s = 13 if side > 0 else 29
    base = wbase(z) + 0.14 * y
    n1 = 9.0 * fbm(y * 0.012, z * 0.010, side * 3.1, 5, s)
    band = np.mod(y / (17.0 + 6 * fbm(z * 0.004, 0.0, side, 2, s + 7)) + 1.2 * fbm(z * 0.006, y * 0.004, side, 3, s + 5), 1.0)
    strata = 1.4 * (0.5 + 0.5 * np.sin(2 * np.pi * band)) ** 3 * (0.5 + 0.5 * fbm(z * 0.02, y * 0.01, side, 2, s + 3))
    cracks = 1.2 * fbm(z * 0.05, y * 0.004, side * 5.0, 3, s + 9)
    return base + n1 + strata - cracks


def gen_walls(rng, cams, A_target=3.6):
    Ps, Ns, As, Rr = [], [], [], []
    for side in (-1, 1):
        for chunk in range(10):
            n = 900_000
            z = rng.uniform(-40, ZF + 15, n)
            y = rng.uniform(-5, 380, n)
            rh = rim_h(z, side)
            m = y < rh
            z = z[m]; y = y[m]; rh = rh[m]
            w = wall_w(y, z, side)
            P = np.stack([side * w, y, z], 1)
            area = (ZF + 55) * 385 / (n * 10)
            p = thin_prob(P, area, cams[1], A_target)
            vis = visible_any(P, cams)
            k = vis & (rng.random(len(P)) < p)
            P = P[k]; y = y[k]; z = z[k]; rh = rh[k]
            Rr.append(dot_radius(P, area, p[k], cams[1]))
            e = 0.6
            wy = (wall_w(y + e, z, side) - wall_w(y - e, z, side)) / (2 * e)
            wz = (wall_w(y, z + e, side) - wall_w(y, z - e, side)) / (2 * e)
            N = np.stack([-side * np.ones_like(y), wy, wz], 1)
            N /= np.linalg.norm(N, axis=1)[:, None]
            Ps.append(P); Ns.append(N); As.append(np.stack([y, rh], 1))
    return np.concatenate(Ps), np.concatenate(Ns), np.concatenate(Rr)


def head_h(x, y):
    n = 9.0 * fbm(x * 0.013, y * 0.011, 4.4, 5, 41)
    band = np.mod(y / 19.0 + 1.3 * fbm(x * 0.008, y * 0.004, 2.0, 3, 43), 1.0)
    notch = 14.0 * sstep(FALL_X1 + RISE_X1 - FALL_X0, 0, np.abs(x - 0.5 * (FALL_X0 + RISE_X1)) * 2) * sstep(HL + 5, HL - 25, y)
    return n - 1.2 * (0.5 + 0.5 * np.sin(2 * np.pi * band)) ** 3 + notch


def head_rim(x):
    ax = np.abs(x - 0.5 * (FALL_X0 + RISE_X1))
    lip = HL + 1.5 * fbm(x * 0.2, 0.0, 0.0, 2, 51)
    return lip + 58 * sstep(40, 85, ax) + 14 * fbm(x * 0.02, 3.0, 1.0, 3, 53) * sstep(38, 60, ax)


def gen_head(rng, cams, A_target=3.6):
    Ps, Ns, Rr = [], [], []
    for chunk in range(4):
        n = 800_000
        x = rng.uniform(-130, 130, n)
        y = rng.uniform(-5, 380, n)
        m = y < head_rim(x)
        x = x[m]; y = y[m]
        hw = wbase(ZF) + 0.14 * y + 8
        m = np.abs(x) < hw
        x = x[m]; y = y[m]
        z = ZF + head_h(x, y)
        P = np.stack([x, y, z], 1)
        area = 260 * 385 / (n * 4)
        p = thin_prob(P, area, cams[1], A_target)
        k = rng.random(len(P)) < p
        P = P[k]; x = x[k]; y = y[k]
        Rr.append(dot_radius(P, area, p[k], cams[1]))
        e = 0.6
        hx = (head_h(x + e, y) - head_h(x - e, y)) / (2 * e)
        hy = (head_h(x, y + e) - head_h(x, y - e)) / (2 * e)
        N = np.stack([hx, hy, -np.ones_like(x)], 1)
        N /= np.linalg.norm(N, axis=1)[:, None]
        Ps.append(P); Ns.append(N)
    return np.concatenate(Ps), np.concatenate(Ns), np.concatenate(Rr)


def light_rock(rng, P, N, cam, warm_lo=170, warm_hi=330):
    n = len(P)
    nz = fbm(P[:, 0] * 0.05, P[:, 1] * 0.05, P[:, 2] * 0.05, 3, 61)
    alb = np.array([0.15, 0.15, 0.19])[None, :] * (0.75 + 0.5 * nz[:, None] + 0.25 * rng.random((n, 1)))
    ledge = sstep(0.35, 0.7, N[:, 1])[:, None]
    alb = alb * (1 - ledge) + np.array([0.06, 0.15, 0.13])[None, :] * ledge
    # sky ambient
    amb = SKY_AMB[None, :] * (0.55 + 0.45 * N[:, 1:2])
    # light thrown by the white water of the fall
    q = np.stack([np.clip(P[:, 0], FALL_X0, RISE_X1), np.clip(P[:, 1], 0, HL), np.full(n, ZF - 14)], 1)
    l = q - P
    d = np.linalg.norm(l, axis=1) + 1e-3
    fl = np.clip((N * l).sum(1) / d, 0, 1) * 1.0 / (1 + (d / 40.0) ** 2)
    fall = FALL_LIGHT[None, :] * (fl * 0.8)[:, None]
    # last dusk light grazing the upper gorge from behind the fall
    Ld = nrm(np.array([0.0, 0.55, 1.0]))
    kd = np.clip(N @ Ld, 0, 1) ** 2 * sstep(warm_lo + 40, warm_hi, P[:, 1])
    dusk = DUSK[None, :] * (kd * 0.5)[:, None]
    col = alb * (amb * 0.35 + fall + dusk) * 0.6
    col *= broken(rng, n, 1.0)
    return haze(P, col, cam, dist=1400, amount=0.55)


def gen_mountains(rng, cams):
    Ps, Cs = [], []
    for zl, base, amp, colb, nseed in ((1400, 520, 170, np.array([0.10, 0.07, 0.17]), 71),
                                       (2600, 900, 380, np.array([0.17, 0.10, 0.20]), 73)):
        n = 600_000
        x = rng.uniform(-1600, 1600, n)
        ridge = base + amp * (0.5 + 0.5 * fbm(x * 0.0018, zl * 0.01, 0.0, 5, nseed)) + 0.35 * amp * np.abs(fbm(x * 0.006, 1.0, zl * 0.01, 3, nseed + 1))
        y = rng.uniform(0, 1, n) * ridge
        z = zl + 30 * rng.standard_normal(n)
        P = np.stack([x, y, z], 1)
        pos = cams[1][0]
        el = np.degrees(np.arctan2(P[:, 1] - pos[1], P[:, 2] - pos[2]))
        k = (el > 15.5) & visible_any(P, cams)
        P = P[k]; ridge = ridge[k]; y = y[k]
        p = thin_prob(P, 3200 * 1400 / n * 0.4, cams[1], 3.0)
        k = rng.random(len(P)) < p
        P = P[k]; top = (ridge[k] - y[k])
        rimc = np.exp(-top / 25.0)[:, None]
        c = colb[None, :] * (0.7 + 0.6 * rng.random((len(P), 1))) + DUSK[None, :] * 0.45 * rimc
        c *= broken(rng, len(P), 1.0)
        c = haze(P, c, cams[1], dist=3500, amount=0.65)
        Ps.append(P); Cs.append(c)
    return np.concatenate(Ps), np.concatenate(Cs)


def gen_sky(rng, cams, n=650_000):
    pos, Rm, f = cams[1]
    gs = 2.05
    gx, gy = np.meshgrid(np.arange(-0.15 * W0, 1.15 * W0, gs), np.arange(-0.12 * H0, 0.75 * H0, gs))
    sx = gx.ravel() + rng.uniform(-0.45, 0.45, gx.size) * gs
    sy = gy.ravel() + rng.uniform(-0.45, 0.45, gx.size) * gs
    n = len(sx)
    xc = (sx - W0 / 2) / f; yc = -(sy - H0 / 2) / f
    d = xc[:, None] * Rm[0] + yc[:, None] * Rm[1] + Rm[2]
    d /= np.linalg.norm(d, axis=1)[:, None]
    P = pos + d * 9000.0
    c = sky_color(d)
    c *= (0.88 + 0.24 * rng.random((n, 1)))
    c *= broken(rng, n, 0.4)
    return P, c


def gen_trees(rng, cams):
    Ps = []
    # along both rims and the head-wall shoulders
    for side in (-1, 1):
        zs = rng.uniform(40, ZF + 10, 520)
        for z0 in zs:
            rh = float(rim_h(np.array([z0]), side)[0])
            w = float(wall_w(np.array([rh]), np.array([z0]), side)[0])
            x0 = side * (w + rng.uniform(-1, 30))
            Ps.append(tree_pts(rng, np.array([x0, rh - 2, z0]), rng.uniform(5, 15) * (1 + (rng.random() < 0.1))))
    xs = np.concatenate([rng.uniform(-150, -45, 160), rng.uniform(52, 150, 160)])
    for x0 in xs:
        rh = float(head_rim(np.array([x0]))[0])
        Ps.append(tree_pts(rng, np.array([x0, rh - 2, ZF + rng.uniform(-5, 60)]), rng.uniform(5, 14)))
    P = np.concatenate(Ps)
    P = P[visible_any(P, cams)]
    return P


def tree_pts(rng, base, h, n=None):
    if n is None:
        n = int(60 * h)
    v = rng.random(n) ** 0.8
    tier = 0.6 + 0.4 * np.mod(v * rng.uniform(5, 9) + rng.random(), 1.0) ** 0.5
    rag = 0.7 + 0.6 * rng.random(n) ** 2
    r = 0.24 * h * (1 - v) * tier * rag * np.sqrt(rng.random(n))
    a = rng.uniform(0, 2 * np.pi, n)
    lean = rng.normal(0, 0.03)
    P = np.stack([base[0] + r * np.cos(a) + lean * v * h, base[1] + v * h, base[2] + r * np.sin(a)], 1)
    return P


def gen_static(rng, cams):
    t0 = time.time()
    Pw, Nw, Rw = gen_walls(rng, cams)
    Cw = light_rock(rng, Pw, Nw, cams[1])
    Ph, Nh, Rh = gen_head(rng, cams)
    Ch = light_rock(rng, Ph, Nh, cams[1])
    Pm, Cm = gen_mountains(rng, cams)
    Ps, Cs = gen_sky(rng, cams)
    Pt = gen_trees(rng, cams)
    Ct = np.array([0.010, 0.014, 0.030])[None, :] * (0.6 + 0.8 * rng.random((len(Pt), 1)))
    Ct = haze(Pt, Ct, cams[1], dist=2600, amount=0.35)
    P = np.concatenate([Pw, Ph, Pm, Ps, Pt]).astype(np.float64)
    C = np.concatenate([Cw, Ch, Cm, Cs, Ct]).astype(np.float64)
    R = np.concatenate([Rw, Rh, np.full(len(Pm), 0.75),
                        np.full(len(Ps), 0.72), np.full(len(Pt), 0.9)])
    print(f'static: walls {len(Pw)} head {len(Ph)} mtn {len(Pm)} sky {len(Ps)} trees {len(Pt)}  ({time.time()-t0:.1f}s)', flush=True)
    return P, C, R

# ----------------------------------------------------------------------------- water
FALL_G = 9.8
FALL_TMAX = math.sqrt(2 * HL / FALL_G)
FALL_RATE = 1.35  # time compression


def gen_fall(rng, n=760_000):
    # stranded lip distribution
    x = rng.uniform(FALL_X0, FALL_X1, n * 3)
    strand = 0.25 + 0.75 * sstep(-0.25, 0.45, fbm(x * 0.16, 0.5, 0.5, 3, 81))
    edge = sstep(FALL_X0 - 0.5, FALL_X0 + 5, x) * sstep(FALL_X1 + 0.5, FALL_X1 - 4, x)
    k = rng.random(len(x)) < strand * (0.15 + 0.85 * edge)
    x = x[k][:n]
    n = len(x)
    F = dict(x0=x, s0=rng.random(n), v0=rng.uniform(3.5, 7.0, n), dz=rng.uniform(0, 2.5, n),
             bx=rng.standard_normal(n) * (1 + 2.5 * (rng.random(n) < 0.08)),
             bz=rng.standard_normal(n) * (1 + 2.5 * (rng.random(n) < 0.08)),
             b=0.35 + 0.65 * rng.random(n) ** 1.5,
             strand=strand[k][:n] if False else (0.4 + 0.6 * sstep(-0.25, 0.45, fbm(x * 0.16, 0.5, 0.5, 3, 81))),
             tint=broken(rng, n, 0.55))
    xc = (F['x0'] - 0.5 * (FALL_X0 + RISE_X1)) / (0.5 * (RISE_X1 - FALL_X0))
    F['zl'] = ZF - 9 + 9.0 * (1 - xc ** 2)
    F['lip'] = HL + 2.0 * fbm(F['x0'] * 0.25, 0.0, 1.0, 2, 83)
    F['clump'] = 0.35 + 0.65 * sstep(-0.2, 0.4, fbm(F['x0'] * 0.09, F['s0'] * 9.0, 0.0, 3, 85))
    F['sway'] = 1.5 * fbm(F['x0'] * 0.05, 4.0, 0.0, 2, 87)
    F['swp'] = rng.uniform(0, 0.4, n) + F['x0'] * 0.05
    return F


def fall_pos(F, t):
    tau = np.mod(F['s0'] + t * FALL_RATE / FALL_TMAX, 1.0) * FALL_TMAX
    x = F['x0'] + F['bx'] * 0.045 * tau ** 2 + (F['x0'] - (FALL_X0 + FALL_X1) / 2) * 0.006 * tau ** 2
    x = x + F['sway'] * np.sin(0.035 * (HL - 0.5 * FALL_G * tau ** 2) + F['swp'])
    y = F['lip'] - 0.5 * FALL_G * tau ** 2
    z = F['zl'] - F['v0'] * tau - F['dz'] + F['bz'] * 0.05 * tau ** 2 - 0.10 * tau ** 2
    return np.stack([x, y, z], 1), tau


def fall_color(F, P, tau):
    y = P[:, 1]
    top = sstep(HL - 50, HL - 2, y)[:, None]
    low = sstep(120, 10, y)[:, None]
    c = np.array([0.62, 0.78, 1.0]) * (1 - top) + np.array([1.0, 0.74, 0.48]) * top
    c = c * (1 - 0.35 * low) + np.array([0.40, 0.55, 0.95]) * 0.35 * low
    v = np.sqrt(F['v0'] ** 2 + (FALL_G * tau) ** 2)
    b = F['b'] * F['strand'] * F['clump'] * sstep(-8, 40, y) * (0.42 + 0.58 * sstep(40, 210, y)) * sstep(0, 0.12, tau) * np.clip((v / 30.0) ** 0.85, 0.16, 1.5)
    return c * (b * 0.42)[:, None] * F['tint']


RISE_T = 13.0
RISE_S1 = 0.40


def gen_rise(rng, cams, n=420_000):
    x = rng.uniform(RISE_X0, RISE_X1, n * 3)
    strand = 0.25 + 0.75 * sstep(-0.2, 0.5, fbm(x * 0.2, 2.5, 0.5, 3, 91))
    edge = sstep(RISE_X0 - 0.5, RISE_X0 + 4, x) * sstep(RISE_X1 + 0.5, RISE_X1 - 4, x)
    k = rng.random(len(x)) < strand * (0.15 + 0.85 * edge)
    x = x[k][:n]; n = len(x)
    # star targets: a fan above the plume, in screen space of the middle camera, pushed back in depth
    pos, Rm, f = cams[1]
    top = np.array([0.5 * (RISE_X0 + RISE_X1) + 6, HL + 120, ZF - 30])
    d = (top - pos) @ Rm.T
    tsx = W0 / 2 + f * d[0] / d[2]; tsy = H0 / 2 - f * d[1] / d[2]
    A = np.array([tsx, tsy]); B = np.array([-80.0, 40.0])
    sb = rng.random(n) ** 0.9
    ax = B - A; L = np.linalg.norm(ax); ax /= L; pr = np.array([-ax[1], ax[0]])
    wid = 30 + 190 * sb
    off = rng.standard_normal(n) * wid * (1 + 0.6 * (rng.random(n) < 0.15))
    bend = 140 * np.sin(np.pi * sb)          # the band bows gently
    sx = A[0] + ax[0] * L * sb + pr[0] * (off + bend)
    sy = A[1] + ax[1] * L * sb + pr[1] * (off + bend)
    far = rng.random(n) < 0.08
    sx[far] = rng.uniform(0, W0, far.sum()); sy[far] = rng.uniform(-0.05 * H0, 0.35 * H0, far.sum())
    dist = rng.uniform(500, 1500, n) * (1 + 0.6 * rng.random(n))
    xc = (sx - W0 / 2) / f; yc = -(sy - H0 / 2) / f
    dirs = xc[:, None] * Rm[0] + yc[:, None] * Rm[1] + Rm[2]
    dirs /= np.linalg.norm(dirs, axis=1)[:, None]
    S = pos + dirs * dist[:, None]
    R = dict(x0=x, s0=rng.random(n), dz=rng.uniform(0, 3.0, n), bx=rng.standard_normal(n), bz=rng.standard_normal(n),
             S=S, b=0.35 + 0.65 * rng.random(n) ** 1.5,
             star=np.clip(rng.lognormal(-1.7, 0.95, n), 0.02, 5.0), ph=rng.uniform(0, 2 * np.pi, n),
             tw=rng.uniform(4, 11, n),
             strand=0.4 + 0.6 * sstep(-0.2, 0.5, fbm(x * 0.2, 2.5, 0.5, 3, 91)),
             tint=broken(rng, n, 0.6),
             stint=np.array([[1.0, 0.95, 0.85], [0.75, 0.88, 1.0], [1.0, 0.75, 0.5], [0.9, 0.9, 1.0]])[rng.choice(4, n, p=[0.45, 0.3, 0.1, 0.15])])
    lane = sstep(-0.15, 0.3, fbm(sb * 5.0, off / wid * 1.2, 0.5, 3, 95))
    keep = rng.random(n) < (0.10 + 0.22 * lane)     # most droplets evaporate; a few become stars
    R['star'] = np.where(keep, R['star'] * 2.2 + 0.25, 0.0) * (0.3 + 0.7 * lane)
    R['clump'] = 0.3 + 0.7 * sstep(-0.2, 0.4, fbm(x * 0.09, R['s0'] * 14.0, 3.0, 3, 97))
    return R


def rise_pos(R, t):
    u = np.mod(R['s0'] + t / RISE_T, 1.0)
    n = len(u)
    P = np.empty((n, 3))
    s1 = u < RISE_S1
    # stage 1: water falling upward, accelerating, hugging the curtain
    v = u[s1] / RISE_S1
    tau = v * FALL_TMAX
    y = 0.5 * FALL_G * tau ** 2
    tr = FALL_TMAX - tau      # reversed-fall distance from lip, mirrors the falling side
    P[s1, 0] = R['x0'][s1] + R['bx'][s1] * 0.03 * tr ** 2
    P[s1, 1] = y
    P[s1, 2] = ZF - 9 - 5.0 * tr * 0.6 - R['dz'][s1] + R['bz'][s1] * 0.04 * tr ** 2 - 0.08 * tr ** 2
    # stage 2: above the lip it keeps rising, then fans out and slows into stars
    s2 = ~s1
    w = (u[s2] - RISE_S1) / (1 - RISE_S1)
    s = 1 - (1 - w) ** 3
    P1 = np.stack([R['x0'][s2], np.full(s2.sum(), HL), ZF - 9 - R['dz'][s2]], 1)
    K = P1 + np.array([-12.0, 80.0, -10.0]) + np.stack([R['bx'][s2] * 14, R['bz'][s2] * 18, R['bz'][s2] * 10], 1)
    S = R['S'][s2]
    ss = s[:, None]
    P[s2] = (1 - ss) ** 2 * P1 + 2 * (1 - ss) * ss * K + ss ** 2 * S
    return P, u


def rise_color(R, P, u, t):
    n = len(u)
    s1 = u < RISE_S1
    c = np.empty((n, 3))
    y = P[:, 1]
    # stage 1: water, cool at the bottom, catching the dusk near the lip
    top = sstep(HL - 70, HL + 20, y)[:, None]
    cw = np.array([0.62, 0.80, 1.0]) * (1 - top) + np.array([1.0, 0.82, 0.58]) * top
    bw = R['b'] * R['strand'] * R['clump'] * sstep(10, 60, y)
    w = np.clip((u - RISE_S1) / (1 - RISE_S1), 0, 1)
    tw = 0.65 + 0.35 * np.sin(R['ph'] + t * R['tw'])
    star_b = R['star'] ** 1.25 * tw * 1.3
    mix = sstep(0.0, 0.30, w)
    vap = sstep(0.75, 0.0, w) * 0.35          # vapour trail of the droplets that do not become stars
    b = bw * (1 - mix) + (star_b * 0.9 + R['b'] * vap) * mix
    b *= sstep(1.0, 0.9, u)
    col = cw * (1 - mix[:, None]) * R['tint'] + R['stint'] * mix[:, None]
    return col * (b * 0.55)[:, None]


def gen_mist(rng, n=1_100_000):
    # plunge cloud
    c = np.array([5.0, 30.0, ZF - 45])
    m = n * 4
    p = rng.standard_normal((m, 3)) * np.array([95.0, 80.0, 80.0]) + c
    p[:, 1] = np.abs(p[:, 1] - c[1]) * 1.9 + 0.0
    dens = fbm(p[:, 0] * 0.010, p[:, 1] * 0.013, p[:, 2] * 0.010, 5, 101)
    k = rng.random(m) < sstep(-0.05, 0.30, dens) * np.exp(-p[:, 1] / 150)
    P1 = p[k][: int(n * 0.72)]
    # valley fog drifting toward us
    m2 = int(n * 0.28) * 3
    q = np.stack([rng.uniform(-90, 90, m2), np.abs(rng.normal(0, 28, m2)), rng.uniform(80, ZF - 60, m2)], 1)
    q[:, 0] = np.clip(q[:, 0], -(wbase(q[:, 2]) + 0.14 * q[:, 1]), wbase(q[:, 2]) + 0.14 * q[:, 1])
    d2 = fbm(q[:, 0] * 0.015, q[:, 1] * 0.03, q[:, 2] * 0.01, 4, 111)
    k2 = rng.random(m2) < sstep(-0.2, 0.3, d2)
    P2 = q[k2][: int(n * 0.28)]
    # billows: puffs clustered at the plunge, rising and spreading
    npuff = 2600
    pc = np.stack([rng.normal(-6, 38, npuff), np.abs(rng.normal(0, 70, npuff)), ZF - 25 - np.abs(rng.normal(0, 45, npuff))], 1)
    pr = 7 + 22 * rng.random(npuff) * (1 + pc[:, 1] / 120)
    per = rng.integers(0, npuff, int(n * 0.55))
    off = rng.standard_normal((len(per), 3)); off /= np.linalg.norm(off, axis=1)[:, None]
    off *= (rng.random(len(per)) ** 0.33)[:, None]
    P3 = pc[per] + off * pr[per][:, None]
    top3 = 0.2 + 0.8 * np.clip(off[:, 1] * 0.5 + 0.5, 0, 1) ** 2
    P1 = P1[: int(n * 0.30)]; P2 = P2[: int(n * 0.15)]
    P = np.concatenate([P1, P2, P3])
    nn = len(P)
    shade = np.concatenate([np.full(len(P1), 0.55), np.full(len(P2), 0.5), top3])
    M = dict(P=P, ph=rng.uniform(0, 2 * np.pi, nn), sp=rng.uniform(0.5, 1.5, nn),
             b=rng.random(nn) ** 2 * shade + 0.25 * shade, tint=broken(rng, nn, 0.8))
    # brightness from the fall's light
    d = np.abs(P[:, 2] - (ZF - 15)) + 0.4 * np.maximum(np.abs(P[:, 0] - 0) - 35, 0)
    M['lit'] = 0.25 + 1.3 * np.exp(-d / 70.0) * sstep(260, 0, P[:, 1])
    return M


def mist_pos(M, t):
    P = M['P']
    out = P.copy()
    out[:, 1] += (3.0 + 0.02 * P[:, 1]) * t * M['sp']
    out[:, 0] += 2.0 * np.sin(M['ph'] + 0.03 * P[:, 1] + 0.6 * t) + 1.2 * t * np.sign(P[:, 0])
    out[:, 2] -= 2.2 * t * M['sp']
    return out


def mist_color(M, P):
    y = P[:, 1]
    hi = sstep(60, 220, y)[:, None]
    c = np.array([0.50, 0.64, 0.95]) * (1 - hi) + np.array([0.62, 0.62, 0.92]) * hi
    b = M['b'] * M['lit'] * 0.10
    return c * b[:, None] * M['tint']

def gen_floor(rng, cams, A_target=3.0):
    n = 3_000_000
    z = rng.uniform(-40, ZF - 10, n)
    x = rng.uniform(-1, 1, n) * (wbase(z) - 1)
    P = np.stack([x, 0.4 * rng.standard_normal(n), z], 1)
    area = (ZF + 30) * 2 * 40 / n
    p = thin_prob(P, area, cams[1], A_target)
    k = visible_any(P, cams) & (rng.random(n) < p)
    P = P[k]
    return dict(P=P, r=dot_radius(P, area, p[k], cams[1]), g=rng.random(len(P)), tint=broken(rng, len(P), 0.8))


def floor_color(Fl, t):
    P = Fl['P']
    foam = fbm(P[:, 0] * 0.07, (P[:, 2] + 11.0 * t) * 0.03, 0.3 * t, 4, 121)
    near = sstep(150, ZF - 30, P[:, 2])
    fo = sstep(0.05 - 0.25 * near, 0.45, foam) * (0.25 + 0.75 * near)
    d = np.hypot(P[:, 0] * 0.6, ZF - P[:, 2])
    sheen = np.exp(-d / 160.0) * (Fl['g'] > 0.6)
    c = np.array([0.004, 0.008, 0.022]) + np.array([0.45, 0.60, 1.0]) * (0.07 * fo + 0.10 * sheen * Fl['g'])[:, None]
    return c * Fl['tint']


# ----------------------------------------------------------------------------- bridge + keeper
BR_A = np.array([-50.0, 119.0, 6.0])
BR_B = np.array([50.0, 119.0, 40.0])
BR_SAG = 6.5


def bridge_frame(u):
    u = np.asarray(u, float)
    D = BR_A + (BR_B - BR_A) * u[..., None]
    D = D - np.array([0, 1.0, 0]) * (BR_SAG * 4 * u * (1 - u))[..., None]
    along = nrm(BR_B - BR_A)
    lat = nrm(np.array([-along[2], 0.0, along[0]]))
    return D, along, lat


def gen_bridge(rng):
    L = np.linalg.norm(BR_B - BR_A)
    Ps, Ks = [], []
    n = int(L / 0.05)
    u = np.linspace(0, 1, n)
    D, along, lat = bridge_frame(u)
    for off, hgt, sag in ((-0.75, 0.0, 0), (0.75, 0.0, 0), (-0.85, 1.15, 0.6), (0.85, 1.15, 0.6)):
        Pk = D + lat * off + np.array([0, hgt, 0]) + np.array([0, 1, 0]) * (sag * 4 * u * (1 - u))[:, None] * 0.3
        Pk = Pk + rng.normal(0, 0.012, Pk.shape)
        Ps.append(Pk); Ks.append(np.zeros(len(Pk)))
    # planks
    up = np.linspace(0.01, 0.99, int(L / 0.42))
    for uu in up:
        if rng.random() < 0.08:
            continue
        Dk, _, _ = bridge_frame(np.array([uu]))
        m = 70
        a = rng.uniform(-0.8, 0.8, m); b = rng.uniform(-0.11, 0.11, m)
        tilt = rng.normal(0, 0.04)
        Pk = Dk[0] + lat * a[:, None] + along * (b + tilt * a)[:, None] + np.array([0, 0.02, 0]) * rng.random((m, 1))
        Ps.append(Pk); Ks.append(np.ones(m))
    # suspenders
    for uu in np.linspace(0.02, 0.98, int(L / 2.6)):
        for sgn in (-1, 1):
            Dk, _, _ = bridge_frame(np.array([uu]))
            hh = np.linspace(0, 1.15 + 0.6 * 4 * uu * (1 - uu) * 0.3, 22)
            Pk = Dk[0] + lat * sgn * (0.75 + 0.1 * hh / 1.15)[:, None] + np.array([0, 1.0, 0]) * hh[:, None]
            Ps.append(Pk); Ks.append(np.zeros(len(Pk)))
    # anchor posts
    for E in (BR_A, BR_B):
        for sgn in (-1, 1):
            hh = np.linspace(-1.0, 2.0, 60)
            Pk = E + lat * sgn * 0.85 + np.array([0, 1, 0]) * hh[:, None] + rng.normal(0, 0.05, (60, 3))
            Ps.append(Pk); Ks.append(np.ones(60))
    P = np.concatenate(Ps)
    return dict(P=P, kind=np.concatenate(Ks), tint=broken(rng, len(P), 0.7))


KEEP_U0, KEEP_U1 = 0.395, 0.445


def keeper(t, rng_seed=5):
    """tiny cloaked figure walking right along the bridge with a lantern, easing to a stop."""
    rng = np.random.default_rng(rng_seed)
    u_t = min(max(t / T, 0), 1)
    e = 1 - (1 - u_t) ** 2.0
    uu = KEEP_U0 + (KEEP_U1 - KEEP_U0) * e
    D, along, lat = bridge_frame(np.array([uu]))
    base = D[0] + np.array([0, 0.05, 0]) - lat * 0.05
    speed = 1 - u_t  # walking slows to standing
    phase = 2 * np.pi * 0.95 * t * (0.6 + 0.4 * speed)
    swing = 0.38 * math.sin(phase) * speed
    bob = 0.03 * abs(math.cos(phase)) * speed
    up = np.array([0, 1.0, 0])
    pts = []
    # legs
    for sgn in (-1, 1):
        a = sgn * swing
        legdir = up * math.cos(a) + along * math.sin(a)
        s = rng.random(120)
        pts.append(base + lat * sgn * 0.09 + legdir * (s * 0.82)[:, None] + rng.normal(0, 0.035, (120, 3)))
    hip = base + up * (0.82 + bob)
    # cloak (cone flaring down), slight forward lean
    m = 700
    v = rng.random(m)
    r = 0.13 + 0.17 * (1 - v)
    a = rng.uniform(0, 2 * np.pi, m)
    lean = along * 0.08
    cloak = hip - up * 0.25 + up * (v * 0.85)[:, None] + lean * v[:, None] + (lat * np.cos(a)[:, None] + along * np.sin(a)[:, None]) * r[:, None]
    cloak += along[None, :] * (-0.06 * (1 - v) * math.sin(phase * 0.5))[:, None]
    pts.append(cloak)
    # hooded head
    m = 260
    dvec = rng.standard_normal((m, 3)); dvec /= np.linalg.norm(dvec, axis=1)[:, None]
    head = hip + up * 0.78 + lean + along * 0.03 + dvec * 0.12
    pts.append(head)
    # arm reaching forward with the lantern
    sh = hip + up * 0.55 + lean + lat * (-0.16)
    lamp_sw = 0.18 * math.sin(phase + 0.6) * speed + 0.04 * math.sin(2 * np.pi * t * 0.7)
    hand = sh + along * 0.32 + up * (-0.28) + lat * (-0.12)
    s = rng.random(90)
    pts.append(sh + (hand - sh) * s[:, None] + rng.normal(0, 0.03, (90, 3)))
    lamp = hand + up * (-0.22) + along * (0.22 * lamp_sw)
    # lantern cage
    m = 80
    dvec = rng.standard_normal((m, 3)); dvec /= np.linalg.norm(dvec, axis=1)[:, None]
    pts.append(lamp + dvec * np.array([0.07, 0.10, 0.07]))
    P = np.concatenate(pts)
    return P, lamp


def gen_spray_near(rng, n=90_000):
    # drifting fine spray around the bridge; it lights up near the lantern
    D, along, lat = bridge_frame(rng.random(n))
    P = D + np.stack([rng.normal(0, 14, n), rng.normal(4, 12, n), rng.normal(0, 18, n)], 1)
    return dict(P=P, ph=rng.uniform(0, 2 * np.pi, n), b=rng.random(n) ** 3, tint=broken(rng, n, 0.6))

# ----------------------------------------------------------------------------- frame
class Scene:
    pass


def build(seed=7):
    rng = np.random.default_rng(seed)
    cams = [camera(t) for t in (0.0, 2.5, 5.0)]
    S = Scene()
    S.P, S.C, S.R = gen_static(rng, cams)
    S.fall = gen_fall(rng)
    S.rise = gen_rise(rng, cams)
    S.mist = gen_mist(rng)
    S.bridge = gen_bridge(rng)
    S.floor = gen_floor(rng, cams)
    S.spray = gen_spray_near(rng)
    # fixed background stars in the upper sky
    pos, Rm, f = cams[1]
    ns = 2600
    sx = rng.uniform(-0.1 * W0, 1.1 * W0, ns); sy = rng.uniform(-0.1 * H0, 0.42 * H0, ns)
    d = ((sx - W0 / 2) / f)[:, None] * Rm[0] + (-(sy - H0 / 2) / f)[:, None] * Rm[1] + Rm[2]
    d /= np.linalg.norm(d, axis=1)[:, None]
    S.stars = pos + d * 8500
    S.star_b = np.clip(rng.lognormal(-1.6, 0.8, ns), 0.02, 2.0)
    S.star_ph = rng.uniform(0, 2 * np.pi, ns)
    print(f'fall {len(S.fall["x0"])} rise {len(S.rise["x0"])} mist {len(S.mist["P"])} bridge {len(S.bridge["P"])}', flush=True)
    return S


def lantern_light(P, lamp, N=None):
    d = np.linalg.norm(P - lamp, axis=1)
    return 1.0 / (1.0 + (d / 2.2) ** 2) + 0.15 / (1 + (d / 12.0) ** 2)


def aces(x):
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0, 1)


def render(S, t, scale=1.0):
    w, h = int(W0 * scale), int(H0 * scale)
    cam = camera(t, scale)
    cp, Rm, f = cam
    zbuf = np.full((h, w), 1e9)
    acc = np.zeros((h, w, 3)); wsum = np.zeros((h, w))
    add = np.zeros((h, w, 3)); op = np.zeros((h, w))

    def prj(P):
        P = np.ascontiguousarray(P, dtype=np.float64)
        sx = np.empty(len(P)); sy = np.empty(len(P)); sz = np.empty(len(P))
        project(P, cp, Rm, f, w, h, sx, sy, sz)
        return sx, sy, sz

    rs = max(scale, 0.6)
    # --- solids: static + bridge + keeper
    KP, lamp = keeper(t)
    BP = S.bridge['P']
    sol_extra_P = np.concatenate([BP, KP])
    Lb = lantern_light(sol_extra_P, lamp)
    kb = np.concatenate([S.bridge['kind'], np.full(len(KP), 2.0)])
    alb = np.where((kb == 1)[:, None], np.array([0.20, 0.12, 0.08]), np.array([0.12, 0.09, 0.07]))
    alb = np.where((kb == 2)[:, None], np.array([0.035, 0.022, 0.02]), alb)
    # back light from the fall silhouettes the bridge; lantern warms it
    ce = alb * (SKY_AMB * 0.8 + LANTERN * 3.2 * Lb[:, None])
    ce *= np.concatenate([S.bridge['tint'], np.ones((len(KP), 3))])
    ce = haze(sol_extra_P, ce, cam, dist=1100)
    cfl = haze(S.floor['P'], floor_color(S.floor, t), cam, dist=1400, amount=0.3)
    sol_extra_P = np.concatenate([sol_extra_P, S.floor['P']])
    ce = np.concatenate([ce, cfl])

    sx, sy, sz = prj(S.P)
    rad = S.R * rs
    ex, ey, ez = prj(sol_extra_P)
    erad = np.concatenate([np.full(len(BP) + len(KP), 0.75), S.floor['r']]) * rs
    splat_depth(sx, sy, sz, rad, zbuf)
    splat_depth(ex, ey, ez, erad, zbuf)
    splat_color(sx, sy, sz, rad, S.C, zbuf, acc, wsum)
    splat_color(ex, ey, ez, erad, ce, zbuf, acc, wsum)

    # --- fall (streaks)
    dt = 0.9 / FPS
    Pf, tau = fall_pos(S.fall, t)
    Pf0, tau0 = fall_pos(S.fall, t - dt)
    cf = fall_color(S.fall, Pf, tau)
    wrap = tau < tau0
    Pf0[wrap] = Pf[wrap]
    ax, ay, az_ = prj(Pf); bx, by, _ = prj(Pf0)
    opa = np.full(len(Pf), 0.10)
    splat_streak(ax, ay, bx, by, az_, cf, opa, zbuf, add, op)

    # --- the upward fall and its stars
    Pr, u = rise_pos(S.rise, t)
    Pr0, u0 = rise_pos(S.rise, t - dt)
    wrap = u < u0
    Pr0[wrap] = Pr[wrap]
    cr = rise_color(S.rise, Pr, u, t)
    ax, ay, az_ = prj(Pr); bx, by, _ = prj(Pr0)
    splat_streak(ax, ay, bx, by, az_, cr, np.full(len(Pr), 0.06), zbuf, add, op)

    # --- mist
    Pm = mist_pos(S.mist, t)
    cm = mist_color(S.mist, Pm)
    Lm = lantern_light(Pm, lamp)
    cm += LANTERN[None, :] * (Lm * 0.5)[:, None] * (0.2 + S.mist['b'])[:, None]
    mx, my, mz = prj(Pm)
    splat_add(mx, my, mz, np.full(len(Pm), 0.85 * rs), cm, np.full(len(Pm), 0.05), zbuf, add, op)

    # --- near spray, lit by lantern
    sp = S.spray
    Psp = sp['P'] + np.stack([4.0 * t + 1.5 * np.sin(sp['ph'] + t), 0.8 * np.sin(sp['ph'] * 2 + 0.7 * t), -1.0 * t * np.ones(len(sp['P']))], 1)
    Ls = lantern_light(Psp, lamp)
    csp = (np.array([0.35, 0.45, 0.75]) * 0.035 + LANTERN * 2.4 * Ls[:, None]) * (0.2 + sp['b'])[:, None] * sp['tint']
    qx, qy, qz = prj(Psp)
    splat_add(qx, qy, qz, np.full(len(Psp), 0.7 * rs), csp, np.full(len(Psp), 0.0), zbuf, add, op)

    # --- stars
    tw = S.star_b * (0.7 + 0.3 * np.sin(S.star_ph + 6 * t))
    cs = np.array([0.85, 0.9, 1.0])[None, :] * tw[:, None]
    stx, sty, stz = prj(S.stars)
    splat_add(stx, sty, stz, np.full(len(cs), 0.7 * rs), cs, np.zeros(len(cs)), zbuf, add, op)

    # --- lantern core
    lx, ly, lz = prj(lamp[None, :])
    core = np.array([[9.0, 5.0, 2.0]])
    splat_add(lx, ly, lz, np.array([1.7 * rs]), core, np.zeros(1), zbuf, add, op)

    # --- composite
    base = np.array([0.004, 0.006, 0.018])
    alpha = np.clip(wsum, 0, 1)[..., None]
    solid = acc / np.maximum(wsum, 1e-6)[..., None]
    img = base * (1 - alpha) + solid * alpha
    img = img * np.exp(-op * 1.0)[..., None] + add

    # lantern halo (screen space), only if not hidden
    cx, cy = lx[0], ly[0]
    if 0 <= cx < w and 0 <= cy < h and lz[0] <= zbuf[int(cy), int(cx)] * 1.01 + 1:
        yy, xx = np.mgrid[0:h, 0:w]
        r2 = ((xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2) / (scale ** 2)
        halo = 0.45 / (1 + r2 / 14.0) + 0.10 / (1 + r2 / 600.0) + 0.025 / (1 + r2 / 12000.0)
        img += LANTERN[None, None, :] * halo[..., None]

    # bloom
    k = 4
    hh, ww = h // k * k, w // k * k
    small = img[:hh, :ww].reshape(hh // k, k, ww // k, k, 3).mean((1, 3))
    bl = np.zeros_like(small)
    for sig, wgt in ((1.5, 0.10), (5.0, 0.08), (16.0, 0.07)):
        bl += wgt * gaussian_filter(small, (sig * scale, sig * scale, 0))
    blf = zoom(bl, (h / bl.shape[0], w / bl.shape[1], 1), order=1)
    img = img + blf[:h, :w]

    img = aces(img * 2.2)
    # gentle vignette
    yy = np.linspace(-1, 1, h)[:, None]; xx = np.linspace(-1, 1, w)[None, :]
    vig = 1 - 0.22 * (xx ** 2 * 0.6 + yy ** 2 * 0.5)
    img = img * vig[..., None]
    img = np.clip(img, 0, 1) ** (1 / 2.2)
    return (img * 255 + 0.5).astype(np.uint8)


def main():
    mode = sys.argv[1]
    t0 = time.time()
    S = build()
    print(f'build {time.time()-t0:.1f}s', flush=True)
    if mode == 'still':
        t = float(sys.argv[2]); out = sys.argv[3]
        scale = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
        t1 = time.time()
        im = render(S, t, scale)
        print(f'frame {time.time()-t1:.1f}s', flush=True)
        Image.fromarray(im).save(out)
    elif mode == 'video':
        out = os.path.join(HERE, 'out', 'clip.mp4')
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W0}x{H0}', '-r', str(FPS),
               '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-threads', '1',
               '-movflags', '+faststart', '-an', out]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(NF):
            t1 = time.time()
            im = render(S, i / FPS, 1.0)
            ff.stdin.write(im.tobytes())
            if i in (0, 45, 90, 149):
                Image.fromarray(im).save(os.path.join(HERE, 'work', f'frame_{i:03d}.png'))
            print(f'frame {i} {time.time()-t1:.1f}s', flush=True)
        ff.stdin.close(); ff.wait()
        print(f'total {time.time()-t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
