"""04 fractal impressionism: a poppy hill under a blooming fractal cumulus.

Usage:
  python3 scene.py still <t_seconds> <out.png>
  python3 scene.py anim  <out.mp4>
"""
import math
import sys
import time
import subprocess
import numpy as np
from scipy.ndimage import gaussian_filter, zoom
from PIL import Image, ImageDraw

from kernels import paint_strokes, zbuffer_spheres, density_map, shadow_march
from poppy import draw_poppy

W, H = 1080, 1920
T = 5.0
NF = 150
F32 = np.float32


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def smooth_noise(rng, scale, shape=(H, W)):
    h, w = shape[0] // scale + 3, shape[1] // scale + 3
    n = gaussian_filter(rng.standard_normal((h, w)), 1.0)
    n = zoom(n, scale, order=3)[: shape[0], : shape[1]]
    return (n / (n.std() + 1e-6)).astype(F32)


# ----------------------------------------------------------------------------
# painter
class Painter:
    def __init__(self, canvas, height):
        self.c = canvas
        self.h = height
        self.owner = np.full((H, W), -1, np.int32)
        self.under = np.zeros_like(canvas)
        self.underh = np.zeros((H, W), F32)
        self.cov = np.zeros((H, W), F32)
        self.sid = 0
        self.noclip = np.zeros((1, 1), np.int32)

    def strokes(self, pts, cols, wid, alpha, seed, hgt, clip_id=None, clip_buf=None):
        S, n, _ = pts.shape
        if S == 0:
            return
        starts = np.arange(0, S * n + 1, n).astype(np.int64)
        if clip_id is None:
            clip_id = np.full(S, -1, np.int32)
            clip_buf = self.noclip
        self.sid = paint_strokes(
            self.c, self.h, self.owner, self.under, self.underh, self.cov,
            np.ascontiguousarray(pts.reshape(-1, 2), F32),
            np.ascontiguousarray(np.clip(cols, 0, 1.2).reshape(-1, 3), F32),
            np.ascontiguousarray(wid.reshape(-1), F32), starts,
            np.asarray(alpha, F32), np.asarray(seed, F32), np.asarray(hgt, F32),
            np.asarray(clip_id, np.int32), clip_buf, self.sid)


def sample(img, pts):
    xi = np.clip(pts[..., 0].astype(np.int32), 0, W - 1)
    yi = np.clip(pts[..., 1].astype(np.int32), 0, H - 1)
    return img[yi, xi]


# ----------------------------------------------------------------------------
# geometry of the land
def crest(x):
    x = np.asarray(x, np.float64)
    left = 1188 + 0.00050 * (x - 235) ** 2
    right = 1188 + 0.00021 * (x - 235) ** 2
    y = np.where(x < 235, left, right)
    y += 4.0 * np.sin(x / 61.0) + 2.5 * np.sin(x / 23.0 + 1.0)
    return y


FIG_X = 236.0
FIG_Y = float(crest(FIG_X)) + 6.0


def far_ridge(x):
    x = np.asarray(x, np.float64)
    return 1262 - 18 * np.exp(-((x - 820) / 160) ** 2) + 5 * np.sin(x / 47.0) + 3 * np.sin(x / 13.0)


def valley_line(x):
    x = np.asarray(x, np.float64)
    return 1290 + 0.0 * x + 4 * np.sin(x / 90.0)


# ----------------------------------------------------------------------------
# sky
SKY_STOPS_Y = [0, 450, 900, 1180, 1300]
SKY_STOPS_C = [(0.09, 0.32, 0.39), (0.17, 0.45, 0.50), (0.33, 0.60, 0.62),
               (0.66, 0.78, 0.73), (0.80, 0.84, 0.74)]


def sky_reference(rng):
    y = np.arange(H) + 0.5
    col = np.stack([np.interp(y, SKY_STOPS_Y, [c[i] for c in SKY_STOPS_C]) for i in range(3)], -1)
    img = np.repeat(col[:, None, :], W, 1).astype(F32)
    yy, xx = np.mgrid[0:H, 0:W].astype(F32)
    d = np.sqrt((xx + 180) ** 2 + (yy + 260) ** 2)
    glow = np.exp(-d / 650.0)[..., None]
    img += glow * np.array([0.20, 0.13, 0.03], F32)
    n = smooth_noise(rng, 160)
    img += n[..., None] * np.array([0.018, 0.022, 0.020], F32)
    return np.clip(img, 0, 1)


def sky_flow(cloud_mask):
    """Angle field (quarter res) from a stream function: drift + calm eddies + cloud wrap."""
    s = 4
    h, w = H // s, W // s
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    X, Y = xx * s, yy * s
    U = 1.0
    psi = U * (Y + 0.10 * X)
    for (vx, vy, sg, g) in [(170, 330, 170, 1.7), (930, 170, 150, -1.5), (120, 860, 150, -1.4),
                            (1000, 760, 110, 1.3), (520, 120, 120, 1.2)]:
        psi += 0.45 * g * U * sg * np.exp(-((X - vx) ** 2 + (Y - vy) ** 2) / (2 * sg * sg))
    cm = gaussian_filter(cloud_mask[::s, ::s].astype(np.float64), 10)
    psi += 2.6 * U * 40 * cm
    gy, gx = np.gradient(psi, s)
    vx, vy = gy, -gx
    return np.arctan2(vy, vx).astype(F32)


def trace(seeds, ang, L, n, s=4, jitter=0.0, rng=None):
    pts = np.zeros((len(seeds), n, 2), F32)
    p = seeds.astype(F32).copy()
    step = (L / (n - 1))[:, None]
    hq, wq = ang.shape
    for i in range(n):
        pts[:, i] = p
        xi = np.clip((p[:, 0] / s).astype(np.int32), 0, wq - 1)
        yi = np.clip((p[:, 1] / s).astype(np.int32), 0, hq - 1)
        a = ang[yi, xi]
        if jitter:
            a = a + jitter
        p = p + step * np.stack([np.cos(a), np.sin(a)], -1)
    return pts


JIT_SKY = np.array([[0.06, 0.05, 0.02], [-0.04, -0.03, 0.02], [-0.02, 0.03, -0.01],
                    [0.04, 0.00, 0.05], [0.07, 0.07, 0.06]], F32)


def paint_sky(rng, cloud_mask_final):
    ref = sky_reference(rng)
    canvas = gaussian_filter(ref, (6, 6, 0)).astype(F32)
    height = np.zeros((H, W), F32)
    P = Painter(canvas, height)
    ang = sky_flow(cloud_mask_final)
    ymax = 1330
    for (count, L0, hw0, jit, al, hg) in [(1800, 160, 9.0, 0.5, 0.85, 0.8),
                                          (6000, 120, 4.2, 0.6, 0.8, 1.0),
                                          (3000, 80, 1.6, 0.8, 0.6, 1.1)]:
        seeds = np.stack([rng.uniform(-60, W + 20, count), rng.uniform(-20, ymax, count)], -1)
        L = L0 * rng.uniform(0.6, 1.4, count)
        pts = trace(seeds, ang, L, 7)
        k = rng.integers(0, len(JIT_SKY), count)
        jv = JIT_SKY[k] * (rng.uniform(0.2, 1.0, count) * jit)[:, None]
        cols = sample(ref, pts) + jv[:, None, :]
        # warm light catches the eddies' upper edges
        taper = np.array([0.55, 0.85, 1, 1, 1, 0.85, 0.5], F32)
        wid = (hw0 * rng.uniform(0.7, 1.3, count))[:, None] * taper[None]
        P.strokes(pts, cols, wid, np.full(count, al), rng.uniform(0, 100, count), np.full(count, hg))
    return canvas, height, ref


# ----------------------------------------------------------------------------
# the blooming fractal cumulus
LIGHT = np.array([-0.72, -0.50, 0.48])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
CLOUD_BASE = 1238.0


def rodrigues(k, ang):
    k = k / np.linalg.norm(k)
    Kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(ang) * Kx + (1 - np.cos(ang)) * Kx @ Kx


class Cloud:
    def __init__(self, seed=7):
        rng = np.random.default_rng(seed)
        self.rng = rng
        main = []  # dict(kind, pos, r, tb, dur, lobe, s)
        # body: a broad heap of big billows sitting on the flat base
        for i in range(24):
            x = rng.uniform(340, 935)
            hgt = 230 * math.exp(-((x - 680) / 250) ** 2)
            y = CLOUD_BASE - 70 - rng.uniform(0, 1) * hgt
            r = rng.uniform(100, 160) * (1 - 0.45 * min(1, abs(x - 680) / 320))
            main.append(dict(kind=0, pos=(x, y, rng.normal(0, 60)), r=r, tb=-4, dur=1, lobe=-1, s=0))
        # a lesser turret on the sunlit left
        for i in range(4):
            f = i / 3
            x = 450 + 25 * f
            y = 1080 - 260 * f
            r = 115 - 30 * f
            main.append(dict(kind=0, pos=(x, y, 40.0), r=r, tb=-4, dur=1, lobe=-1, s=0))
        # main tower rising, leaning with the wind
        for i in range(7):
            f = i / 6
            x = 630 + 70 * f + rng.normal(0, 12)
            y = 1010 - 390 * f
            r = 170 - 30 * f + rng.normal(0, 8)
            main.append(dict(kind=0, pos=(x, y, rng.normal(0, 30)), r=r, tb=-4 + 2.6 * f, dur=1.2, lobe=-1, s=0))
            for side in (-1, 1):
                main.append(dict(kind=0, pos=(x + side * r * rng.uniform(0.55, 0.75), y + rng.normal(0, 30),
                                              rng.normal(0, 50)),
                                 r=r * rng.uniform(0.6, 0.78), tb=-4 + 2.6 * f + 0.3, dur=1.2, lobe=-1, s=0))
        self.crown = np.array([715.0, 585.0, 0.0])
        main.append(dict(kind=0, pos=tuple(self.crown), r=145, tb=-1.6, dur=1.4, lobe=-1, s=0))
        # crown lobes: arms that unfurl outward like petals
        self.nlobe = 7
        self.lobe_az = np.array([0.2 + k * 2 * np.pi / self.nlobe + rng.normal(0, 0.12) for k in range(self.nlobe)])
        self.lobe_len = np.array([rng.uniform(200, 380) for _ in range(self.nlobe)])
        M = 7
        for L in range(self.nlobe):
            for j in range(M):
                s = (j + 1) / M
                r = 135 * (0.98 - 0.45 * s) * rng.uniform(0.85, 1.15)
                main.append(dict(kind=1, pos=(0, 0, 0), r=r, tb=-1.2 + 1.9 * s + rng.uniform(0, 0.25),
                                 dur=1.6, lobe=L, s=s))
        self.main = main
        nm = len(main)
        # fractal children
        parent = list(range(-1, -1 - nm, -1))  # placeholder
        P = [-1] * nm
        root = list(range(nm))
        depth = [0] * nm
        rfull = [m['r'] for m in main]
        tb = [m['tb'] for m in main]
        dur = [m['dur'] for m in main]
        dirs = [np.zeros(3)] * nm
        off = [0.0] * nm
        q = list(range(nm))
        while q:
            nq = []
            for i in q:
                r = rfull[i]
                if r < 17:
                    continue
                nc = 7 if r > 60 else (6 if r > 25 else 4)
                kind = main[root[i]]['kind']
                for c in range(nc):
                    for _ in range(20):
                        d = rng.normal(0, 1, 3)
                        d /= np.linalg.norm(d)
                        d[2] = abs(d[2]) * 0.9 + 0.1 if rng.random() < 0.75 else d[2]
                        d /= np.linalg.norm(d)
                        if d[1] > 0.05:
                            continue
                        litf = d[0] * LIGHT[0] + d[1] * LIGHT[1]
                        if litf < -0.2 and rng.random() < 0.6:
                            continue
                        break
                    rc = r * rng.uniform(0.30, 0.52)
                    P.append(i)
                    root.append(root[i])
                    depth.append(depth[i] + 1)
                    rfull.append(rc)
                    dirs.append(d)
                    off.append(rng.uniform(0.74, 0.93))
                    if tb[i] < -2:
                        tb.append(-4.0)
                    else:
                        tb.append(min(tb[i] + rng.uniform(0.25, 0.75), 3.3))
                    dur.append(rng.uniform(0.9, 1.3))
                    nq.append(len(P) - 1)
            q = nq
        self.N = len(P)
        self.parent = np.array(P)
        self.root = np.array(root)
        self.depth = np.array(depth)
        self.rfull = np.array(rfull)
        self.tb = np.array(tb)
        self.dur = np.array(dur)
        self.dirs = np.array(dirs)
        self.off = np.array(off)
        self.nm = nm
        self.levels = [np.where(self.depth == k)[0] for k in range(1, self.depth.max() + 1)]
        self.mkind = np.array([m['kind'] for m in main])
        self.mstatic = np.array([m['pos'] for m in main], np.float64)
        self.mlobe = np.array([m['lobe'] for m in main])
        self.ms = np.array([m['s'] for m in main])
        self.phase = rng.uniform(0, 2 * np.pi, self.N)
        # strokes per billow (fixed so marks grow with their billow)
        self._make_strokes()
        print(f"cloud: {self.N} billows, {len(self.st_b)} strokes", file=sys.stderr)

    def openness(self, t):
        u = np.clip((t + 0.7) / 5.0, 0, 1)
        e = u * u * (3 - 2 * u)
        return 0.10 + 0.90 * e

    def lobe_curve(self, L, t, svals):
        o = self.openness(t)
        a = np.array([np.cos(self.lobe_az[L]), 0.0, np.sin(self.lobe_az[L])])
        up = np.array([0.0, -1.0, 0.0])
        n = 64
        sg = np.linspace(0, 1, n)
        beta = o * (0.15 + 1.15 * sg)
        Lc = self.lobe_len[L] * (0.80 + 0.20 * o)
        tang = np.sin(beta)[:, None] * a[None] + np.cos(beta)[:, None] * up[None]
        pos = np.cumsum(tang, 0) * (Lc / n)
        pos = np.vstack([np.zeros(3), pos[:-1]]) + self.crown + up * 40
        bs = np.interp(svals, sg, beta)
        P = np.stack([np.interp(svals, sg, pos[:, k]) for k in range(3)], -1)
        axis = np.cross(up, a)
        return P, bs, axis

    def state(self, t):
        g = np.clip((t - self.tb) / self.dur, 0, 1)
        g = 1 - (1 - g) ** 3
        breathe = 1 + 0.012 * np.sin(2 * np.pi * t / T * 0.5 + self.phase)
        r = self.rfull * g * breathe
        pos = np.zeros((self.N, 3))
        rot = np.repeat(np.eye(3)[None], self.nm, 0)
        st = self.mkind == 0
        pos[: self.nm][st] = self.mstatic[st]
        for L in range(self.nlobe):
            idx = np.where(self.mlobe == L)[0]
            P, bs, axis = self.lobe_curve(L, t, self.ms[idx])
            pos[idx] = P
            for j, i in enumerate(idx):
                rot[i] = rodrigues(axis, bs[j])
        for lev in self.levels:
            p = self.parent[lev]
            R = rot[self.root[lev]]
            d = np.einsum('nij,nj->ni', R, self.dirs[lev])
            pos[lev] = pos[p] + d * (r[p] * self.off[lev])[:, None]
        # gentle rise of the whole tower as it blooms
        lift = 30 * (self.openness(t) - 0.1)
        pos[:, 1] -= lift * np.clip((CLOUD_BASE - pos[:, 1]) / 700, 0, 1)
        return pos, r

    def _make_strokes(self):
        rng = np.random.default_rng(99)
        rf = self.rfull
        L = np.clip(rf * 0.5, 5, 45)
        hw = np.clip(rf * 0.07, 1.1, 6.0)
        cnt = np.where(rf >= 3.0, np.clip(np.round(1.6 * np.pi * rf ** 2 / (L * 2 * hw)), 1, 500), 0).astype(int)
        b = np.repeat(np.arange(self.N), cnt)
        S = len(b)
        self.st_b = b
        self.st_rho = np.sqrt(rng.uniform(0.0, 1.0, S)) * 0.93 + 0.02
        self.st_phi = rng.uniform(0, 2 * np.pi, S)
        sgn = np.where(rng.random(self.N) < 0.5, -1.0, 1.0)
        self.st_sgn = sgn[b]
        self.st_L = L[b] * rng.uniform(0.6, 1.3, S)
        self.st_hw = hw[b] * rng.uniform(0.7, 1.3, S)
        self.st_jit = rng.normal(0, 1, (S, 3)).astype(F32)
        self.st_seed = rng.uniform(0, 100, S).astype(F32)

    # ---- rendering
    def render(self, t, canvas, height, P, sky_ref):
        pos, r = self.state(t)
        vis = r > 0.4
        zbuf = np.full((H, W), -1e9, F32)
        idb = np.full((H, W), -1, np.int32)
        alpha = np.zeros((H, W), F32)
        cx, cy, cz = (np.ascontiguousarray(pos[:, k]) for k in range(3))
        rr = np.where(vis, r, 0.0)
        zbuffer_spheres(cx, cy, cz, rr, CLOUD_BASE, zbuf, idb, alpha)
        # density + self shadow at 1/8
        sc = 8
        dens = np.zeros((H // sc, W // sc), np.float64)
        density_map(cx, cy, cz, rr, CLOUD_BASE, float(sc), dens)
        sh = np.zeros_like(dens)
        lx, ly = LIGHT[0], LIGHT[1]
        nl = math.hypot(lx, ly)
        shadow_march(dens, lx / nl, ly / nl, 1.5, 25, 0.00005, sh)
        sh = gaussian_filter(sh, 1.5)
        shf = zoom(sh, sc, order=1)[:H, :W]
        densf = zoom(gaussian_filter(dens, 1.0), sc, order=1)[:H, :W]
        # crevice AO from z relative to blurred z
        m = (idb >= 0)
        zq = np.where(m, zbuf, 0)[::4, ::4]
        mq = m[::4, ::4].astype(F32)
        zb = gaussian_filter(zq, 7) / (gaussian_filter(mq, 7) + 1e-4)
        zbl = zoom(zb, 4, order=1)[:H, :W]
        ii = np.where(m, idb, 0)
        nx = (np.arange(W)[None, :] + 0.5 - cx[ii]) / np.maximum(r[ii], 1e-3)
        ny = (np.arange(H)[:, None] + 0.5 - cy[ii]) / np.maximum(r[ii], 1e-3)
        nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
        # envelope normal of the whole mass (blob-normal from blurred coverage)
        aq = gaussian_filter(alpha[::4, ::4], 9)
        gyq, gxq = np.gradient(aq, 4)
        ex = zoom(-gxq, 4, order=1)[:H, :W] * 190
        ey = zoom(-gyq, 4, order=1)[:H, :W] * 190
        en = np.sqrt(ex * ex + ey * ey + 1)
        mx = 0.36 * nx + 0.64 * ex / en
        my = 0.36 * ny + 0.64 * ey / en
        mz = 0.36 * nz + 0.64 / en
        mn = np.sqrt(mx * mx + my * my + mz * mz) + 1e-6
        lam = (mx * LIGHT[0] + my * LIGHT[1] + mz * LIGHT[2]) / mn
        wrap = np.clip((lam + 0.15) / 1.15, 0, 1)
        crev = np.clip((zbl - zbuf) / 110.0, 0, 1)
        ao = 1 - 0.35 * crev ** 0.8
        lit = wrap * (0.45 + 0.55 * shf) * ao
        # translucent rim on thin edges
        thin = np.exp(-densf / 220.0)
        lit = np.clip(lit + 0.25 * thin * (1 - nz) ** 2, 0, 1.1)
        # base darkening
        basef = ss(CLOUD_BASE - 260, CLOUD_BASE, np.arange(H)[:, None] + 0.0)
        lit = lit * (1 - 0.35 * basef)
        stops = np.array([0.0, 0.15, 0.32, 0.50, 0.70, 0.95])
        cols = np.array([[0.27, 0.39, 0.50], [0.45, 0.53, 0.66], [0.68, 0.68, 0.78],
                         [0.93, 0.85, 0.82], [1.00, 0.94, 0.83], [1.00, 0.97, 0.89]])
        ref = np.stack([np.interp(lit, stops, cols[:, k]) for k in range(3)], -1).astype(F32)
        # sky bounce on up-facing shadow, meadow bounce on down-facing
        sh_amt = (1 - np.clip(lit, 0, 1))
        ref += (np.clip(-ny, 0, 1) * sh_amt)[..., None] * np.array([-0.04, 0.05, 0.05], F32)
        ref += (np.clip(ny, 0, 1) * sh_amt * basef)[..., None] * np.array([0.06, 0.05, -0.02], F32)
        # rose blush deep in the cupped crown
        cup = np.exp(-((np.arange(W)[None, :] - self.crown[0]) ** 2 + (np.arange(H)[:, None] - self.crown[1] + 60) ** 2) / (2 * 170 ** 2))
        ref += (cup * crev * self.openness(t))[..., None] * np.array([0.10, -0.03, 0.0], F32)
        # atmospheric haze toward the base
        haze = (0.35 * basef)[..., None]
        ref = ref * (1 - haze) + sky_ref * haze
        ref = np.clip(ref, 0, 1)
        a3 = alpha[..., None]
        under = canvas * (1 - a3) + gaussian_filter(ref, (1.2, 1.2, 0)) * a3
        canvas[:] = under
        height[:] = height * (1 - alpha) + alpha * 0.6
        # strokes
        b = self.st_b
        rb = r[b]
        ok = rb > 2.5
        b = b[ok]
        rb = rb[ok]
        rho = self.st_rho[ok]
        phi0 = self.st_phi[ok]
        Ls = np.minimum(self.st_L[ok], rb * 1.3)
        span = np.clip(Ls / (rho * rb + 1e-3), 0, 0.25 + 0.35 * rho) * self.st_sgn[ok]
        n = 6
        k = np.linspace(0, 1, n)[None]
        phi = phi0[:, None] + span[:, None] * k
        rk = (rho[:, None] * (1 - 0.18 * k)) * rb[:, None]
        pts = np.stack([cx[b][:, None] + rk * np.cos(phi), cy[b][:, None] + rk * np.sin(phi)], -1).astype(F32)
        colsS = sample(ref, pts)
        j = self.st_jit[ok]
        lum = colsS.mean(-1, keepdims=True)
        shd = np.clip(1.15 - lum, 0.1, 1.0)
        jit = (j[:, None, 0:1] * np.array([0.04, 0.01, -0.03], F32) * 0.6 +
               j[:, None, 1:2] * np.array([-0.04, 0.01, 0.05], F32) * shd +
               j[:, None, 2:3] * np.array([0.05, -0.02, 0.03], F32) * shd +
               j[:, None, 0:1] * 0.02)
        colsS = colsS + jit
        hwv = np.minimum(self.st_hw[ok], rb * 0.12 + 0.6)
        taper = np.array([0.5, 0.9, 1, 1, 0.85, 0.45], F32)
        wid = hwv[:, None] * taper[None]
        P.strokes(pts, colsS, wid, np.full(len(b), 0.92), self.st_seed[ok], np.full(len(b), 0.75),
                  clip_id=b.astype(np.int32), clip_buf=idb)
        return alpha, idb


# ----------------------------------------------------------------------------
# meadow
def depth_map():
    xs = np.arange(W) + 0.5
    c = crest(xs)
    y = np.arange(H)[:, None] + 0.5
    d = (y - c[None, :]) / (H - c[None, :])
    return d.astype(F32), c


def sigma_of(d):
    return 0.03 + 0.97 * np.clip(d, 0, 1)


def world_of(x, d):
    s = sigma_of(d)
    return (x - 540.0) / (100 * s), 2.2 / s


WAVE_K = 2 * np.pi / 9.0
WAVE_W = 2 * np.pi * 2 / T


def wind(x, d, t, nz=0.0):
    X, Z = world_of(x, d)
    ph = WAVE_K * (0.85 * X + 0.55 * Z) - WAVE_W * t + nz
    b = 0.5 + 0.5 * np.sin(ph)
    return b ** 2.5


class Meadow:
    def __init__(self, seed=3):
        rng = np.random.default_rng(seed)
        self.rng = rng
        self.d, self.c = depth_map()
        self.nz = smooth_noise(rng, 120) * 1.3
        self.swath = smooth_noise(rng, 200)
        self.swath2 = smooth_noise(rng, 60)
        self._gen_grass(rng)
        self._gen_poppies(rng)

    def _gen_grass(self, rng):
        xs, ds = [], []
        d = -0.006
        while d < 1.05:
            sg = 0.03 + 0.97 * max(d, 0)
            Ls = 4 + 150 * sg ** 1.15
            hw = 0.8 + 5.0 * sg
            dx = 1.9 * hw
            row = np.arange(-30, W + 30, dx) + rng.uniform(-0.5, 0.5, int(np.ceil((W + 60) / dx))) [: len(np.arange(-30, W + 30, dx))] * dx
            xs.append(row)
            ds.append(np.full(len(row), d) + rng.uniform(-0.5, 0.5, len(row)) * 0.2 * Ls / 650)
            d += 0.2 * Ls / 650
        self.gx = np.concatenate(xs).astype(F32)
        self.gd = np.concatenate(ds).astype(F32)
        n = len(self.gx)
        self.g_len = rng.uniform(0.6, 1.35, n).astype(F32)
        self.g_lean = rng.normal(0, 0.18, n).astype(F32)
        self.g_jk = rng.integers(0, 7, n)
        self.g_ja = rng.uniform(0.2, 1.0, n).astype(F32)
        self.g_seed = rng.uniform(0, 100, n).astype(F32)
        self.g_curl = rng.normal(0, 1, n).astype(F32)
        c = crest(self.gx)
        self.gy = (c + self.gd * (H - c)).astype(F32)
        print(f"grass strokes: {n}", file=sys.stderr)

    def _gen_poppies(self, rng):
        # Soneira-Peebles fractal clustering on the ground plane, seeded along drifts
        def to_screen(X, Z):
            s = 2.2 / Z
            x = 540 + X * 100 * s
            d = (s - 0.03) / 0.97
            c = crest(x)
            return x, c + d * (H - c), d
        drift_pts = np.array([[FIG_X, FIG_Y], [420, 1300], [700, 1450], [880, 1650], [980, 1920]])
        parents = []
        while len(parents) < 48:
            Z = 2.2 / rng.uniform(0.03, 1.0) if rng.random() < 0.5 else rng.uniform(2.2, 70)
            Xw = 540 / (100 * 2.2 / Z) * 1.1
            X = rng.uniform(-Xw, Xw)
            x, y, d = to_screen(X, Z)
            dd = np.min(np.hypot(*(drift_pts[:-1] - [x, y]).T))
            # distance to polyline (approx by samples)
            seg = np.linspace(0, 1, 40)
            poly = np.concatenate([drift_pts[i] + (drift_pts[i + 1] - drift_pts[i]) * seg[:, None] for i in range(len(drift_pts) - 1)])
            dd = np.min(np.hypot(poly[:, 0] - x, poly[:, 1] - y))
            wdt = 40 + 260 * max(d, 0)
            p = 0.10 + 0.65 * math.exp(-(dd / wdt) ** 2)
            if rng.random() < p:
                parents.append((X, Z))
        pts = np.array(parents)
        for (nchild, rad) in [(5, 5.0), (5, 1.6), (4, 0.5)]:
            new = []
            for (X, Z) in pts:
                for _ in range(nchild):
                    a = rng.uniform(0, 2 * np.pi)
                    rr = rad * math.sqrt(rng.uniform(0, 1))
                    new.append((X + rr * math.cos(a), Z + rr * math.sin(a) * 1.4))
            pts = np.array(new)
        X, Z = pts[:, 0], pts[:, 1]
        keep = (Z > 1.6) & (Z < 75)
        X, Z = X[keep], Z[keep]
        x, y, d = to_screen(X, Z)
        keep = (x > -60) & (x < W + 60) & (d > -0.01)
        self.px, self.py, self.pd = x[keep].astype(F32), y[keep].astype(F32), d[keep].astype(F32)
        n = len(self.px)
        self.p_size = rng.uniform(0.75, 1.2, n).astype(F32)
        self.p_squash = rng.uniform(0.5, 0.92, n).astype(F32)
        self.p_rot = rng.normal(0, 0.3, n).astype(F32)
        self.p_seed = rng.uniform(0, 10, n).astype(F32)
        self.p_bud = (rng.random(n) < 0.12)
        self.p_hstem = rng.uniform(0.6, 1.1, n).astype(F32)
        self.p_bright = rng.uniform(0.9, 1.12, n).astype(F32)
        # coarse density for the far red haze
        dens = np.zeros((H // 4, W // 4), F32)
        xi = np.clip((self.px / 4).astype(int), 0, W // 4 - 1)
        yi = np.clip(((self.py - 30 * sigma_of(self.pd)) / 4).astype(int), 0, H // 4 - 1)
        np.add.at(dens, (yi, xi), (sigma_of(self.pd) * 40) ** 2)
        dens = gaussian_filter(dens, 2.0)
        self.poppy_haze = np.clip(zoom(dens, 4, order=1)[:H, :W] / 90.0, 0, 1).astype(F32)
        print(f"poppies: {n}", file=sys.stderr)

    def reference(self, t):
        d = self.d
        dd = np.clip(d, 0, 1)
        far = np.array([0.70, 0.68, 0.40], F32)
        mid = np.array([0.46, 0.52, 0.22], F32)
        near = np.array([0.20, 0.32, 0.16], F32)
        a = ss(0.0, 0.35, dd)[..., None]
        bcol = far * (1 - a) + mid * a
        a2 = ss(0.3, 1.0, dd)[..., None]
        bcol = bcol * (1 - a2) + near * a2
        # sunlit / shadowed swaths following the slope
        sw = self.swath + 0.5 * self.swath2
        lit = ss(-0.6, 0.9, sw)[..., None]
        sun = np.array([0.80, 0.76, 0.36], F32)
        shade = np.array([0.15, 0.33, 0.31], F32)
        bcol = bcol * (0.42 + 0.58 * lit) + (sun * 0.32 * lit + shade * 0.62 * (1 - lit)) * (0.30 + 0.70 * a)
        # wind silver bands
        xs = np.arange(W)[None, :] + 0.5
        b = wind(xs, dd, t, self.nz)
        silver = np.array([0.86, 0.84, 0.58], F32)
        bb = (0.30 * b * (0.4 + 0.6 * ss(0.0, 0.5, dd)))[..., None]
        bcol = bcol * (1 - bb) + silver * bb
        # far poppy haze
        ph = (self.poppy_haze * (1 - 0.6 * ss(0.2, 0.6, dd)))[..., None]
        bcol = bcol * (1 - 0.7 * ph) + np.array([0.80, 0.22, 0.12], F32) * 0.7 * ph
        return np.clip(bcol, 0, 1).astype(F32), b

    def render(self, t, canvas, height, P, figure_fn):
        ref, band = self.reference(t)
        # underpainting below the crest (soft edge)
        cm = np.clip((np.arange(H)[:, None] + 0.5 - self.c[None, :]) / 1.5 + 0.5, 0, 1)[..., None]
        blur = gaussian_filter(ref, (3, 3, 0))
        canvas[:] = canvas * (1 - cm) + blur * cm
        height[:] = height * (1 - cm[..., 0]) + 0.5 * cm[..., 0]

        # grass strokes geometry
        gx, gy, gd = self.gx, self.gy, self.gd
        sg = sigma_of(gd)
        Ls = (4 + 150 * sg ** 1.15) * self.g_len
        hw = 0.8 + 5.0 * sg
        xi = np.clip(gx.astype(int), 0, W - 1)
        bw = wind(gx, np.clip(gd, 0, 1), t, self.nz[np.clip(gy.astype(int), 0, H - 1), xi])
        lean = 0.20 + 0.42 * bw + self.g_lean
        flat = (1 - ss(0.0, 0.32, gd)) * 0.95  # far strokes comb sideways
        n = 6
        k = np.linspace(0, 1, n)[None]
        ang0 = -np.pi / 2 + lean[:, None] * (0.35 + 0.65 * k) + flat[:, None] * (1.0 + 0.2 * self.g_curl[:, None]) + 0.12 * self.g_curl[:, None] * k
        step = (Ls / (n - 1))[:, None]
        dx = np.cos(ang0) * step
        dy = np.sin(ang0) * step
        px = gx[:, None] + np.concatenate([np.zeros((len(gx), 1)), np.cumsum(dx[:, :-1], 1)], 1)
        py = gy[:, None] + np.concatenate([np.zeros((len(gx), 1)), np.cumsum(dy[:, :-1], 1)], 1)
        pts = np.stack([px, py], -1).astype(F32)
        bc = ref[np.clip(gy.astype(int), 0, H - 1), xi]
        JIT = np.array([[0.06, 0.06, -0.02], [0.10, 0.07, -0.04], [-0.06, 0.0, 0.03],
                        [-0.03, 0.03, 0.05], [0.05, 0.08, 0.0], [0.03, -0.03, 0.05], [0.0, 0.0, 0.0]], F32)
        jv = JIT[self.g_jk] * self.g_ja[:, None]
        tipc = np.array([0.10, 0.09, 0.02], F32) * (0.5 + 0.8 * bw)[:, None]
        cols = (bc + jv)[:, None, :] * (0.80 + 0.22 * k)[..., None] + tipc[:, None, :] * k[..., None] ** 1.5
        taper = np.array([1.0, 1.0, 0.95, 0.8, 0.55, 0.3], F32)
        wid = hw[:, None] * taper[None]
        # poppies
        psg = sigma_of(self.pd)
        pr = 40 * psg * self.p_size
        pxs = np.clip(self.px.astype(int), 0, W - 1)
        pb = wind(self.px, np.clip(self.pd, 0, 1), t, self.nz[np.clip(self.py.astype(int), 0, H - 1), pxs])
        plean = 0.15 + 0.35 * pb + self.p_rot * 0.5
        stem = 95 * psg * self.p_hstem
        hx = self.px + np.sin(plean) * stem
        hy = self.py - np.cos(plean) * stem

        # banded back-to-front painting
        edges = np.concatenate([np.linspace(1150, 1400, 26), np.linspace(1410, 1990, 30)])
        gband = np.searchsorted(edges, gy)
        pband = np.searchsorted(edges, self.py)
        fig_band = np.searchsorted(edges, FIG_Y)
        al = np.full(len(gx), 0.9, F32)
        hg = np.full(len(gx), 1.3, F32)
        for bi in range(len(edges) + 1):
            sel = np.where(gband == bi)[0]
            if len(sel):
                P.strokes(pts[sel], cols[sel], wid[sel], al[sel], self.g_seed[sel], hg[sel])
            if bi == fig_band:
                figure_fn(canvas, height, P, t)
            sel = np.where(pband == bi)[0]
            if len(sel):
                self._poppies(sel, canvas, height, P, pr, hx, hy, plean, stem, t)

    def _poppies(self, sel, canvas, height, P, pr, hx, hy, plean, stem, t):
        # stems
        big = sel[pr[sel] >= 2.0]
        if len(big):
            n = 4
            k = np.linspace(0, 1, n)[None]
            bx = self.px[big][:, None]; by = self.py[big][:, None]
            tx = hx[big][:, None]; ty = hy[big][:, None]
            bend = (np.sin(plean[big]) * stem[big] * 0.25)[:, None]
            sx = bx + (tx - bx) * k - bend * k * (1 - k) * 0  # curved
            sy = by + (ty - by) * k
            sx = sx + bend * (k ** 2 - k) * -0.8
            pts = np.stack([sx, sy], -1).astype(F32)
            col = np.array([0.24, 0.36, 0.16], F32)
            cols = np.repeat(np.repeat(col[None, None], len(big), 0), n, 1) * (0.8 + 0.4 * k[..., None])
            wid = np.repeat(np.maximum(0.5, pr[big] * 0.07)[:, None], n, 1)
            P.strokes(pts, cols, wid, np.full(len(big), 0.9), self.p_seed[big] * 10, np.full(len(big), 1.0))
        # far poppies as single dabs
        small = sel[pr[sel] < 19.0]
        if len(small):
            # each poppy is two or three dabs: shadowed cup, lit vermilion top, a glint
            n = len(small)
            prs = pr[small]
            sd = self.p_seed[small]
            v = self.p_bright[small][:, None]
            ang = (sd * 7.0) % 0.6 - 0.3
            ca, sa = np.cos(ang), np.sin(ang)
            w = np.maximum(0.7, prs * 0.75)
            for (dy, sx, colv, wf, al) in [(0.15, 0.55, (0.78, 0.12, 0.08), 1.0, 0.95),
                                           (-0.15, 0.45, (0.97, 0.24, 0.10), 0.85, 0.95),
                                           (-0.35, 0.15, (1.0, 0.52, 0.26), 0.45, 0.9)]:
                if dy < -0.3:
                    keep = prs > 2.0
                else:
                    keep = np.ones(n, bool)
                cxs, cys = hx[small][keep], hy[small][keep] + dy * prs[keep]
                Lx = sx * prs[keep]
                pts = np.stack([np.stack([cxs - Lx * ca[keep], cys - Lx * sa[keep]], -1),
                                np.stack([cxs + Lx * ca[keep], cys + Lx * sa[keep]], -1)], 1).astype(F32)
                col = (np.array(colv, F32)[None] * v[keep] + ((sd[keep] % 1.0) - 0.5)[:, None] * np.array([0.06, 0.08, 0.02], F32))
                cols = np.repeat(col[:, None, :], 2, 1)
                wid = np.repeat((w[keep] * wf)[:, None], 2, 1).astype(F32)
                P.strokes(pts, cols, wid, np.full(len(cxs), al), sd[keep] * 3, np.full(len(cxs), 1.4))
        for i in sel[pr[sel] >= 19.0]:
            if self.p_bud[i]:
                # nodding hairy bud
                cx, cy = hx[i], hy[i] + pr[i] * 0.35
                n = 3
                pts = np.array([[[cx, cy - pr[i] * 0.3], [cx + pr[i] * 0.12, cy], [cx + pr[i] * 0.1, cy + pr[i] * 0.3]]], F32)
                cols = np.array([[[0.40, 0.50, 0.24], [0.30, 0.42, 0.20], [0.22, 0.34, 0.16]]], F32)
                wid = np.array([[0.25, 0.32, 0.18]], F32) * pr[i]
                P.strokes(pts, cols, wid, [0.95], [self.p_seed[i]], [1.5])
                continue
            draw_poppy(canvas, height, float(hx[i]), float(hy[i]), float(pr[i]), float(self.p_squash[i]),
                       float(self.p_rot[i] + plean[i] * 0.4), float(self.p_seed[i]), float(self.p_bright[i]), 1.0)


# ----------------------------------------------------------------------------
# distant hills
def paint_far(canvas, height, P, rng_seed=11):
    rng = np.random.default_rng(rng_seed)
    xs = np.arange(W) + 0.5
    fr = far_ridge(xs)
    yy = np.arange(H)[:, None] + 0.5
    m = np.clip((yy - fr[None, :]) + 0.5, 0, 1)
    tone = ss(0, 70, yy - fr[None, :])
    c0 = np.array([0.40, 0.56, 0.60], F32)
    c1 = np.array([0.50, 0.62, 0.48], F32)
    col = c0 * (1 - tone[..., None]) + c1 * tone[..., None]
    canvas[:] = canvas * (1 - m[..., None]) + col * m[..., None]
    # horizontal strokes for the far fields
    n = 1400
    sx = rng.uniform(380, W + 20, n)
    sy = far_ridge(sx) + rng.uniform(1, 110, n)
    L = rng.uniform(12, 40, n)
    k = np.linspace(0, 1, 4)[None]
    ang = rng.normal(0.0, 0.06, n)[:, None]
    pts = np.stack([sx[:, None] + L[:, None] * k * np.cos(ang), sy[:, None] + L[:, None] * k * np.sin(ang)], -1).astype(F32)
    tone = ss(0, 70, sy - far_ridge(sx))[:, None]
    base = c0 * (1 - tone) + c1 * tone
    jit = rng.normal(0, 1, (n, 3)) * 0.025 + np.array([0.0, 0.0, 0.0])
    cols = np.repeat((base + jit)[:, None, :], 4, 1).astype(F32)
    wid = np.repeat(rng.uniform(1.2, 2.6, n)[:, None], 4, 1).astype(F32)
    P.strokes(pts, cols, wid, np.full(n, 0.8), rng.uniform(0, 100, n), np.full(n, 0.8))
    # treeline: small fractal trees as clusters of round dabs
    pts, cols, wid = [], [], []
    for tx in np.arange(420, W, 9) + rng.uniform(-4, 4, len(np.arange(420, W, 9))):
        base_y = far_ridge(tx) + rng.uniform(16, 40)
        h = rng.uniform(10, 22)

        def br(x, y, ang, l, depth):
            ex, ey = x + l * math.cos(ang), y + l * math.sin(ang)
            if depth == 0:
                pts.append([[ex, ey]])
                cols.append([[0.20 + rng.uniform(-0.03, 0.05), 0.36 + rng.uniform(-0.03, 0.05), 0.36 + rng.uniform(-0.03, 0.04)]])
                wid.append([rng.uniform(1.6, 2.8)])
                return
            for da in (-0.5, 0.45):
                br(ex, ey, ang + da + rng.normal(0, 0.15), l * 0.68, depth - 1)
        br(tx, base_y, -np.pi / 2, h * 0.45, 3)
    pts = np.array(pts, F32); cols = np.array(cols, F32); wid = np.array(wid, F32)
    P.strokes(pts, cols, wid, np.full(len(pts), 0.9), rng.uniform(0, 100, len(pts)), np.full(len(pts), 1.0))


# ----------------------------------------------------------------------------
# the figure with a parasol
def figure_layer(t):
    S = 6
    w, h = 90, 140
    img = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    ox, oy = 35, 128  # feet in local coords

    def P(x, y):
        return ((ox + x) * S, (oy + y) * S)

    def C(c, a=255):
        return tuple(int(255 * min(1, max(0, v))) for v in c) + (a,)

    fl = math.sin(2 * np.pi * 2 * t / T)
    fl2 = math.sin(2 * np.pi * 2 * t / T + 1.1)
    # skirt (shadow body then lit left)
    skirt = [P(-5, -48), P(5, -48), P(14 + 2.0 * fl, -10), P(18 + 3 * fl, 0), P(6, 1.5), P(-4, 1), P(-14, 0), P(-10, -12)]
    dr.polygon(skirt, fill=C((0.62, 0.64, 0.82)))
    lit = [P(-5, -48), P(1, -48), P(2 + fl, -10), P(1 + fl, 1.2), P(-4, 1), P(-14, 0), P(-10, -12)]
    dr.polygon(lit, fill=C((0.99, 0.95, 0.86)))
    dr.polygon([P(-14, 0), P(-4, 1), P(6, 1.5), P(18 + 3 * fl, 0), P(17 + 3 * fl, -3), P(-13, -3)], fill=C((0.76, 0.74, 0.86)))
    # bodice
    dr.polygon([P(-5, -48), P(5, -48), P(4.5, -64), P(-4.5, -64)], fill=C((0.95, 0.92, 0.86)))
    dr.polygon([P(1, -48), P(5, -48), P(4.5, -64), P(1.5, -64)], fill=C((0.66, 0.68, 0.84)))
    # sash
    dr.polygon([P(-5.3, -49), P(5.3, -49), P(5.2, -52), P(-5.2, -52)], fill=C((0.85, 0.20, 0.13)))
    dr.line([P(5, -50), P(12 + 2 * fl2, -44), P(16 + 3 * fl2, -47)], fill=C((0.85, 0.20, 0.13)), width=int(1.6 * S))
    # arm raised to the parasol
    dr.line([P(3, -61), P(8, -56), P(10, -66)], fill=C((0.90, 0.86, 0.82)), width=int(2.3 * S))
    # head and straw hat
    dr.ellipse([P(-4.2, -74), P(4.2, -65)], fill=C((0.88, 0.70, 0.58)))
    dr.ellipse([P(-8, -74.5), P(8, -70.5)], fill=C((0.96, 0.88, 0.62)))
    dr.ellipse([P(-4, -78), P(4, -71)], fill=C((0.94, 0.85, 0.58)))
    dr.line([P(-4, -72.5), P(4, -72.5)], fill=C((0.85, 0.2, 0.13)), width=int(1.2 * S))
    # parasol
    tilt = -0.35 + 0.05 * fl2
    hx, hy = 10, -66
    cxp, cyp = hx + 30 * math.sin(-tilt) * -1 * 0.4 + 5, hy - 28
    pts_top, pts_bot = [], []
    for i in range(25):
        a = math.pi + math.pi * i / 24
        ex, ey = 27 * math.cos(a), 13 * math.sin(a)
        rx = ex * math.cos(tilt) - ey * math.sin(tilt)
        ry = ex * math.sin(tilt) + ey * math.cos(tilt)
        pts_top.append(P(cxp + rx, cyp + ry))
    for i in range(25):
        a = math.pi * i / 24
        ex = 27 * math.cos(a)
        ey = 3.5 * math.sin(a) + 1.2 * abs(math.sin(a * 8))
        rx = ex * math.cos(tilt) - ey * math.sin(tilt)
        ry = ex * math.sin(tilt) + ey * math.cos(tilt)
        pts_bot.append(P(cxp + rx, cyp + ry))
    dr.line([P(hx, hy), P(cxp - 4 * math.sin(tilt), cyp - 12)], fill=C((0.35, 0.22, 0.18)), width=int(1.0 * S))
    dr.polygon(pts_top + pts_bot[::-1][:0] + pts_bot, fill=C((0.62, 0.08, 0.10)))
    # lit half of canopy (sun upper-left)
    half = pts_top[:14] + [P(cxp - 2, cyp - 12)]
    dr.polygon(pts_top[:13] + [P(cxp + 1, cyp - 6), P(cxp - 4, cyp + 2)], fill=C((0.95, 0.30, 0.16)))
    dr.line(pts_top[2:10], fill=C((1.0, 0.62, 0.38)), width=int(1.5 * S))
    small = img.resize((w, h), Image.LANCZOS)
    a = np.asarray(small, F32) / 255.0
    return a[..., :3], a[..., 3], int(FIG_X - ox), int(FIG_Y - oy)


def paint_figure(canvas, height, P, t):
    # her cast shadow, thrown down-slope away from the sun
    pts = np.array([[[FIG_X - 2, FIG_Y + 1], [FIG_X + 14, FIG_Y + 4], [FIG_X + 30, FIG_Y + 7]]], F32)
    cols = np.array([[[0.22, 0.36, 0.30], [0.26, 0.40, 0.30], [0.32, 0.44, 0.30]]], F32)
    P.strokes(pts, cols, np.array([[3.2, 2.8, 1.6]], F32), [0.55], [3.0], [0.8])
    rgb, a, x0, y0 = figure_layer(t)
    h, w = a.shape
    sl = canvas[y0:y0 + h, x0:x0 + w]
    sl[:] = sl * (1 - a[..., None]) + rgb * a[..., None]
    height[y0:y0 + h, x0:x0 + w] = height[y0:y0 + h, x0:x0 + w] * (1 - a) + a * 1.4
    # sunlit grass tips in front of her feet are painted by later bands


# ----------------------------------------------------------------------------
# foreground: hero poppies and fractal leaves
def pinnate(x, y, ang, L, depth, out, rng, sway):
    """Recursive pinnate (fern-like) poppy leaf, collected as stroke segments."""
    n = 7
    pts = []
    for i in range(n):
        f = i / (n - 1)
        a = ang + sway * f * f + 0.25 * f
        pts.append((x + L * f * math.cos(a) * 1.0, y + L * f * math.sin(a)))
    out.append((pts, depth, L))
    if depth == 0:
        return
    for i in range(1, n - 1):
        f = i / (n - 1)
        bx, by = pts[i]
        for side in (-1, 1):
            a = ang + sway * f * f + side * (0.95 - 0.2 * f)
            pinnate(bx, by, a, L * 0.42 * (1 - 0.6 * f), depth - 1, out, rng, sway * 0.5)


class Foreground:
    def __init__(self):
        self.hero = [  # x, y(head), R, squash, rot, seed, base_x
            (138, 1706, 92, 0.70, -0.15, 1.3, 120),
            (960, 1612, 70, 0.62, 0.25, 4.7, 1010),
            (700, 1772, 58, 0.78, 0.10, 2.2, 690),
        ]
        rng = np.random.default_rng(21)
        self.leaves = [(40, 1990, -1.25, 230), (300, 1990, -1.75, 190), (860, 1990, -1.4, 210), (1060, 1990, -2.0, 240)]
        self.rng = rng

    def render(self, t, canvas, height, P, meadow):
        segs = []
        for (lx, ly, la, LL) in self.leaves:
            sw = 0.25 + 0.12 * math.sin(2 * np.pi * 2 * t / T - lx / 300)
            pinnate(lx, ly, la, LL, 2, segs, self.rng, sw)
        segs.sort(key=lambda s: -s[1])
        for (pts, depth, L) in segs:
            pts = np.array(pts, F32)[None]
            k = np.linspace(0, 1, pts.shape[1])
            base = np.array([[0.20, 0.34, 0.18], [0.30, 0.44, 0.22], [0.42, 0.55, 0.30]][2 - depth], F32)
            cols = (base[None, :] * (0.85 + 0.35 * k[:, None]))[None]
            wid = (np.maximum(0.7, L * 0.035) * (1 - 0.7 * k))[None].astype(F32)
            P.strokes(pts, cols, wid, [0.95], [L], [1.6])
        for (x, y, R, sq, rot, sd, bx) in self.hero:
            b = wind(np.array([x]), np.array([1.0]), t)[0]
            sway = 0.04 + 0.08 * b
            hx = x + sway * (H - y) * 0.5
            # stem
            k = np.linspace(0, 1, 6)
            sx = bx + (hx - bx) * k + 18 * np.sin(np.pi * k)
            sy = (H + 20) + (y + R * 0.2 - (H + 20)) * k
            pts = np.stack([sx, sy], -1)[None].astype(F32)
            cols = (np.array([0.22, 0.36, 0.17], F32)[None] * (0.8 + 0.4 * k[:, None]))[None]
            wid = np.full((1, 6), max(1.5, R * 0.06), F32)
            P.strokes(pts, cols, wid, [0.95], [sd], [1.6])
            draw_poppy(canvas, height, float(hx), float(y), float(R), sq, rot + sway, sd, 1.05, 1.0)
            # petal strokes on top: radial, following the cup
            rng = np.random.default_rng(int(sd * 100))
            n = int(R * 1.6)
            a = rng.uniform(0, 2 * np.pi, n)
            r0 = rng.uniform(0.32, 0.75, n) * R
            L = rng.uniform(0.18, 0.4, n) * R
            kk = np.linspace(0, 1, 4)[None]
            ca, sa = np.cos(a)[:, None], np.sin(a)[:, None]
            cr, sr = math.cos(rot + sway), math.sin(rot + sway)
            u = (r0[:, None] + L[:, None] * kk) * ca
            v = (r0[:, None] + L[:, None] * kk) * sa * sq
            px = hx + u * cr - v * sr
            py = y + u * sr + v * cr
            pp = np.stack([px, py], -1).astype(F32)
            colsS = sample(canvas, pp).copy()
            colsS += rng.normal(0, 1, (n, 1, 1)) * np.array([0.05, 0.03, 0.01], F32)
            colsS = np.clip(colsS * 1.03, 0, 1)
            wid = np.full((n, 4), max(1.0, R * 0.045), F32) * np.array([0.6, 1, 1, 0.6], F32)
            P.strokes(pp, colsS, wid, np.full(n, 0.6), rng.uniform(0, 100, n), np.full(n, 1.6))


# ----------------------------------------------------------------------------
# a few poppy petals torn loose, tumbling up the wind toward the cloud
PET = np.random.default_rng(31)
NPET = 16
PET_X0 = PET.uniform(310, 600, NPET)
PET_Y0 = PET.uniform(1180, 1330, NPET)
PET_PH = PET.uniform(-3.5, 1.0, NPET)
PET_V = PET.uniform(0.7, 1.3, NPET)
PET_SP = PET.uniform(5, 9, NPET)
PET_SZ = PET.uniform(5.0, 8.0, NPET)


def paint_petals(canvas, height, P, t):
    pts, cols, wid = [], [], []
    for i in range(NPET):
        u = t + PET_PH[i]
        if u < 0:
            continue
        x = PET_X0[i] + 95 * PET_V[i] * u + 18 * math.sin(1.3 * u + i)
        y = PET_Y0[i] - 70 * PET_V[i] * u - 22 * math.sin(0.9 * u + 2 * i) - 6 * u * u
        tum = math.cos(PET_SP[i] * u + i)
        a = 0.6 * math.sin(2.1 * u + i)
        L = PET_SZ[i] * (0.4 + 0.6 * abs(tum))
        fade = min(1.0, u / 0.4)
        lit = 0.75 + 0.3 * tum
        pts.append([[x - L * math.cos(a), y - L * math.sin(a)], [x + L * math.cos(a), y + L * math.sin(a)]])
        c = [min(1, 0.95 * lit), 0.25 * lit, 0.12 * lit]
        cols.append([c, c])
        wid.append([2.4 * fade, 2.8 * fade])
    if pts:
        P.strokes(np.array(pts, F32), np.array(cols, F32), np.array(wid, F32), np.full(len(pts), 0.95),
                  np.arange(len(pts), dtype=F32), np.full(len(pts), 1.2))


# ----------------------------------------------------------------------------
# post
def post(canvas, height, rng_grain):
    hgt = gaussian_filter(height, 0.8)
    gy, gx = np.gradient(hgt)
    lx, ly = -0.6, -0.8
    relief = np.clip(1 + 0.55 * (-(gx * lx + gy * ly)) * -1, 0.8, 1.2)
    img = canvas * relief[..., None]
    # glow from bright cloud tops
    lum = img.mean(-1)
    bright = np.clip(lum - 0.82, 0, 1)
    gl = gaussian_filter(bright, 22)
    img = img + gl[..., None] * np.array([0.55, 0.45, 0.30], F32)
    # canvas weave + grain
    yy, xx = np.mgrid[0:H, 0:W].astype(F32)
    weave = 0.012 * np.sin(xx * 1.7) * np.sin(yy * 1.7)
    img = img + weave[..., None] + rng_grain.normal(0, 0.008, (H, W, 1)).astype(F32)
    # vignette
    vx = (xx / W - 0.5) * 1.0
    vy = (yy / H - 0.45) * 1.0
    vig = 1 - 0.25 * np.clip(vx * vx * 2.2 + vy * vy * 1.6, 0, 1)
    img = img * vig[..., None]
    img = np.clip(img, 0, 1)
    return (img ** 0.98 * 255 + 0.5).astype(np.uint8)


# ----------------------------------------------------------------------------
class Scene:
    def __init__(self):
        t0 = time.time()
        self.cloud = Cloud()
        pos, r = self.cloud.state(T)
        a = np.zeros((H, W), F32)
        zb = np.full((H, W), -1e9, F32)
        ib = np.full((H, W), -1, np.int32)
        zbuffer_spheres(*(np.ascontiguousarray(pos[:, k]) for k in range(3)), r, CLOUD_BASE, zb, ib, a)
        self.sky, self.sky_h, self.sky_ref = paint_sky(np.random.default_rng(5), a)
        self.meadow = Meadow()
        self.fg = Foreground()
        print(f"setup {time.time() - t0:.1f}s", file=sys.stderr)

    def frame(self, t, grain_seed=0):
        canvas = self.sky.copy()
        height = self.sky_h.copy()
        P = Painter(canvas, height)
        self.cloud.render(t, canvas, height, P, self.sky_ref)
        paint_far(canvas, height, P)
        self.meadow.render(t, canvas, height, P, paint_figure)
        paint_petals(canvas, height, P, t)
        self.fg.render(t, canvas, height, P, self.meadow)
        return post(canvas, height, np.random.default_rng(grain_seed))


def main():
    mode = sys.argv[1]
    sc = Scene()
    if mode == 'still':
        t = float(sys.argv[2])
        t0 = time.time()
        img = sc.frame(t)
        print(f"frame {time.time() - t0:.1f}s", file=sys.stderr)
        Image.fromarray(img).save(sys.argv[3])
    elif mode == 'test':
        f0, f1 = int(sys.argv[2]), int(sys.argv[3])
        for f in range(f0, f1):
            Image.fromarray(sc.frame(f / 30.0, grain_seed=f)).save(f'work/test_{f:03d}.png')
    elif mode == 'anim':
        out = sys.argv[2]
        ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                               '-s', f'{W}x{H}', '-r', '30', '-i', '-', '-c:v', 'libx264', '-preset', 'slow',
                               '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-threads', '1', out],
                              stdin=subprocess.PIPE)
        t0 = time.time()
        for f in range(NF):
            img = sc.frame(f / 30.0, grain_seed=f)
            ff.stdin.write(img.tobytes())
            if f in (0, 45, 90, 149):
                Image.fromarray(img).save(f'work/anim_f{f:03d}.png')
            print(f"frame {f} {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
        ff.stdin.close()
        ff.wait()
        print(f"total {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == '__main__':
    main()
