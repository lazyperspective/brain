"""01 - Pixel impressionism: the floating tree.

Everything is drawn at the pixel-grid resolution (216x384, each pixel 5x5 on
screen). The scene is built from z-buffered spheres and capsules (cloud puffs,
leaf clumps, roots), shaded with a low sunset light, then quantized to a fixed
hand-picked palette.  Dither only appears in narrow bands between two palette
colours; inside foliage the dither unit is a small "dab" cluster rather than a
single pixel, and per-dab colour jitter gives broken colour.
"""
import sys, time, math, subprocess, os
import numpy as np
from numba import njit
from PIL import Image

GW, GH, PX = 216, 384, 5
NF = 150
HERE = os.path.dirname(os.path.abspath(__file__))

# ----------------------------------------------------------------- palette --
PAL_HEX = [
    # sky teals
    "10283f", "173a52", "1f4f66", "29687c", "3a8392", "5aa2a4", "8cc3b6",
    # horizon glow
    "f3dfb0", "ffd391", "fbb07a", "fff4d6",
    # clouds
    "f6e6c0", "f7c6a0", "efa0a0", "cf7f9c", "a387c0", "7672ad", "514f8c", "35346a",
    # crown
    "2a1c4e", "43296e", "62399a", "8650b4", "b3487a", "e1704d", "ff9b54", "ffc86a",
    # greens
    "1f4a4c", "2f6e5c", "4f9a6c",
    # bark
    "1c1530", "3a2442", "5e3a52", "8c5a5e", "c27c66",
    # accents
    "d8382f", "fff0a0",
]
PAL = np.array([[int(h[i:i + 2], 16) for i in (0, 2, 4)] for h in PAL_HEX], np.float32) / 255.0


def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def oklab(rgb):
    l = srgb_to_lin(np.clip(rgb, 0, 1))
    M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                   [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]], np.float32)
    M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                   [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]], np.float32)
    lms = np.cbrt(l @ M1.T)
    return (lms @ M2.T).astype(np.float32)


PAL_LAB = oklab(PAL)


def hexc(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255.0


# ------------------------------------------------------------- z-buffer ----
@njit(cache=True)
def splat_sphere(zb, nb, mb, ob, cx, cy, cz, r, mat, oid, ymax):
    H, W = zb.shape
    y0 = max(0, int(cy - r - 1)); y1 = min(H, int(cy + r + 2))
    x0 = max(0, int(cx - r - 1)); x1 = min(W, int(cx + r + 2))
    r2 = r * r
    for y in range(y0, y1):
        if y + 0.5 > ymax:
            continue
        dy = y + 0.5 - cy
        for x in range(x0, x1):
            dx = x + 0.5 - cx
            d2 = dx * dx + dy * dy
            if d2 < r2:
                dz = math.sqrt(r2 - d2)
                z = cz + dz
                if z > zb[y, x]:
                    zb[y, x] = z
                    nb[y, x, 0] = dx / r
                    nb[y, x, 1] = dy / r
                    nb[y, x, 2] = dz / r
                    mb[y, x] = mat
                    ob[y, x] = oid


@njit(cache=True)
def splat_spheres(zb, nb, mb, ob, S, ymax):
    # S rows: x y z r mat oid
    for i in range(S.shape[0]):
        if S[i, 3] > 0.25:
            splat_sphere(zb, nb, mb, ob, S[i, 0], S[i, 1], S[i, 2], S[i, 3],
                         int(S[i, 4]), int(S[i, 5]), ymax[i])


@njit(cache=True)
def splat_tube(zb, nb, mb, ob, P, R, mat, oid):
    """Polyline P (n,3) with radii R (n): swept spheres, cylinder normals."""
    H, W = zb.shape
    for i in range(P.shape[0] - 1):
        ax, ay, az = P[i, 0], P[i, 1], P[i, 2]
        bx, by, bz = P[i + 1, 0], P[i + 1, 1], P[i + 1, 2]
        ra, rb = R[i], R[i + 1]
        rm = max(ra, rb)
        x0 = max(0, int(min(ax, bx) - rm - 1)); x1 = min(W, int(max(ax, bx) + rm + 2))
        y0 = max(0, int(min(ay, by) - rm - 1)); y1 = min(H, int(max(ay, by) + rm + 2))
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy + 1e-9
        for y in range(y0, y1):
            for x in range(x0, x1):
                px = x + 0.5 - ax; py = y + 0.5 - ay
                t = (px * vx + py * vy) / L2
                if t < 0.0:
                    t = 0.0
                elif t > 1.0:
                    t = 1.0
                qx = px - t * vx; qy = py - t * vy
                r = ra + (rb - ra) * t
                d2 = qx * qx + qy * qy
                if d2 < r * r:
                    dz = math.sqrt(r * r - d2)
                    z = az + (bz - az) * t + dz
                    if z > zb[y, x]:
                        zb[y, x] = z
                        nb[y, x, 0] = qx / r
                        nb[y, x, 1] = qy / r
                        nb[y, x, 2] = dz / r
                        mb[y, x] = mat
                        ob[y, x] = oid


# ------------------------------------------------------------- helpers -----
def rng(seed):
    return np.random.default_rng(seed)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fft_noise(h, w, beta, seed):
    r = rng(seed)
    wn = r.normal(size=(h, w))
    F = np.fft.fft2(wn)
    ky = np.fft.fftfreq(h)[:, None]; kx = np.fft.fftfreq(w)[None, :]
    k = np.sqrt(kx * kx + ky * ky); k[0, 0] = 1
    F *= k ** (-beta / 2); F[0, 0] = 0
    n = np.real(np.fft.ifft2(F))
    return ((n - n.mean()) / n.std()).astype(np.float32)


BAYER4 = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16.0

@njit(cache=True)
def splat_ellipsoid(zb, nb, mb, ob, cx, cy, cz, rx, ry, rz, mat, oid):
    H, W = zb.shape
    y0 = max(0, int(cy - ry - 1)); y1 = min(H, int(cy + ry + 2))
    x0 = max(0, int(cx - rx - 1)); x1 = min(W, int(cx + rx + 2))
    for y in range(y0, y1):
        v = (y + 0.5 - cy) / ry
        for x in range(x0, x1):
            u = (x + 0.5 - cx) / rx
            q = 1.0 - u * u - v * v
            if q > 0:
                w = math.sqrt(q)
                z = cz + w * rz
                if z > zb[y, x]:
                    zb[y, x] = z
                    gx = u / rx; gy = v / ry; gz = w / rz
                    ln = math.sqrt(gx * gx + gy * gy + gz * gz)
                    nb[y, x, 0] = gx / ln; nb[y, x, 1] = gy / ln; nb[y, x, 2] = gz / ln
                    mb[y, x] = mat
                    ob[y, x] = oid


# ------------------------------------------------------------- layout ------
SUN = np.array([42.0, 254.0])        # sun position (grid px)
SUN_R = 15.0
HORIZON = 262.0
Lv = np.array([-0.80, 0.10, 0.45]); Lv /= np.linalg.norm(Lv)   # toward sun (x right, y down, z viewer)
TREE_X = 112.0
TAU = 2 * math.pi

C = {k: hexc(k) for k in PAL_HEX}
CLOUD_RAMP = [C["35346a"], C["514f8c"], C["7672ad"], C["a387c0"], C["cf7f9c"], C["efa0a0"], C["f7c6a0"], C["f6e6c0"], C["fff4d6"]]
VIOLET_RAMP = [C["1c1530"], C["2a1c4e"], C["43296e"], C["62399a"], C["8650b4"], C["b3487a"], C["e1704d"], C["ff9b54"], C["ffc86a"]]
MAGENTA_RAMP = [C["1c1530"], C["2a1c4e"], C["43296e"], C["62399a"], C["b3487a"], C["b3487a"], C["e1704d"], C["ff9b54"], C["ffc86a"]]
GREEN_RAMP = [C["10283f"], C["1f4a4c"], C["2f6e5c"], C["2f6e5c"], C["4f9a6c"], C["8cc3b6"], C["ffc86a"]]
BARK_RAMP = [C["1c1530"], C["2a1c4e"], C["3a2442"], C["5e3a52"], C["8c5a5e"], C["c27c66"], C["ff9b54"]]
ROOT_RAMP = [C["1c1530"], C["2a1c4e"], C["43296e"], C["5e3a52"], C["8c5a5e"], C["e1704d"], C["ff9b54"]]
WATER_RAMP = [C["29687c"], C["3a8392"], C["5aa2a4"], C["8cc3b6"], C["f6e6c0"], C["fff4d6"]]


class Scene:
    def __init__(self):
        R = rng(7)
        yy, xx = np.mgrid[0:GH, 0:GW].astype(np.float32)
        self.yy, self.xx = yy, xx
        self.n_lo = fft_noise(GH, GW, 3.2, 11)
        self.n_mid = fft_noise(GH, GW, 2.2, 13)
        self.n_hi = fft_noise(GH, GW, 1.2, 12)
        self.bayer = np.tile(BAYER4, (GH // 4, GW // 4))
        self.build_dabs(R)
        self.build_crown(R)
        self.build_roots(R)
        self.build_clouds(R)
        self.build_birds(R)
        self.build_sky()

    def build_dabs(self, R):
        did = -np.ones((GH, GW), np.int32)
        n = 0
        order = R.permutation(GH * GW)
        shapes = [[(0, 0), (1, 0)], [(0, 0), (0, 1)], [(0, 0), (1, 0), (0, 1)],
                  [(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 0), (2, 0)], [(0, 0), (1, 1)],
                  [(0, 0), (1, 0), (0, 1), (1, 1)], [(0, 0)]]
        for idx in order:
            y, x = divmod(int(idx), GW)
            if did[y, x] >= 0:
                continue
            sh = shapes[R.integers(len(shapes))]
            for (dx, dy) in sh:
                X, Y = x + dx, y + dy
                if X < GW and Y < GH and did[Y, X] < 0:
                    did[Y, X] = n
            n += 1
        self.dab = did
        self.dab_rand = R.random(n).astype(np.float32)[did]
        self.dab_rand2 = R.random(n).astype(np.float32)[did]

    # ---------------------------------------------------------------- crown
    def build_crown(self, R):
        cx = TREE_X
        # pads: x y z rx ry kind   (kind 0 violet, 1 magenta/orange, 2 green)
        pads = [
            (cx + 2, 56, -20, 34, 15, 0),
            (cx - 30, 66, -5, 36, 16, 1), (cx + 34, 64, -10, 38, 16, 0),
            (cx - 54, 86, 5, 30, 14, 0), (cx + 58, 84, 0, 32, 14, 1), (cx + 2, 80, 25, 44, 17, 1),
            (cx - 24, 100, 30, 36, 12, 0), (cx + 28, 102, 22, 38, 12, 0),
            (cx + 72, 108, 10, 18, 8, 0),
            (cx - 66, 128, 12, 22, 9, 1), (cx + 66, 132, 12, 19, 8, 0), (cx - 20, 152, 26, 11, 6, 1),
        ]
        self.pads = np.array(pads, np.float32)
        subs = []
        for pi, (x, y, z, rx, ry, kind) in enumerate(pads):
            ns = int(rx * ry / 40) + 3
            for k in range(ns):
                ang = R.uniform(0, TAU)
                d = R.uniform(0.0, 0.72) ** 0.7
                sx = x + math.cos(ang) * d * rx * 0.95
                sy = y + math.sin(ang) * d * ry * 0.55 - R.uniform(0, ry * 0.25)
                sz = z + R.uniform(-0.5, 0.6) * rx * 0.5
                sr = ry * R.uniform(0.65, 1.0) * (1 - 0.35 * d)
                subs.append((sx, sy, sz, sr, pi))
        self.subs = np.array(subs, np.float32)
        clumps = []
        for si, (x, y, z, sr, pi) in enumerate(subs):
            m = int(sr * sr * 0.42) + 4
            v = R.normal(size=(m, 3)); v /= np.linalg.norm(v, axis=1, keepdims=True)
            v[:, 2] = np.abs(v[:, 2])
            v = v[v[:, 1] < 0.6]
            m = len(v)
            rad = R.uniform(2.6, 4.2, m) * (0.85 + 0.15 * sr / 14)
            pos = np.stack([x + v[:, 0] * sr * 0.92, y + v[:, 1] * sr * 0.88, z + v[:, 2] * sr * 0.92], 1)
            for k in range(m):
                clumps.append((pos[k, 0], pos[k, 1], pos[k, 2], rad[k], pi, R.random(), si))
        self.clumps = np.array(clumps, np.float32)
        self.clump_jit = R.normal(size=len(clumps)).astype(np.float32)
        # limbs leave the trunk at different heights, go outward, then up into the pads
        self.branches = []
        for pi, (x, y, z, rx, ry, kind) in enumerate(pads):
            for k in range(2 if rx > 25 else 1):
                end = np.array([x + R.uniform(-0.3, 0.3) * rx, y + ry * 0.1, z * 0.5])
                sgn = 1 if x >= cx else -1
                if y > 115:
                    st = np.array([cx + sgn * 3, y + 20 + R.uniform(0, 8), 0.0]); r0 = 2.8
                else:
                    st = np.array([cx + sgn * 2, R.uniform(100, 122), 0.0]); r0 = 3.4
                c1 = np.array([st[0] + (end[0] - st[0]) * 0.5, st[1] + 1, st[2]])
                c2 = np.array([end[0] - (end[0] - st[0]) * 0.15, end[1] + 10, end[2]])
                ts = np.linspace(0, 1, 20)[:, None]
                P = (1 - ts) ** 3 * st + 3 * (1 - ts) ** 2 * ts * c1 + 3 * (1 - ts) * ts ** 2 * c2 + ts ** 3 * end
                self.branches.append((P.astype(np.float32), (r0 * (1 - 0.7 * np.linspace(0, 1, 20) ** 0.8)).astype(np.float32)))

    def build_roots(self, R):
        self.roots = []
        base = np.array([TREE_X, 180.0, 0.0])
        n = 22
        for i in range(n):
            ang = R.uniform(0, TAU)
            spread = R.uniform(0.2, 1.0)
            rim = 15.0 if spread > 0.45 else 8.0
            start = base + np.array([math.cos(ang) * rim, R.uniform(3, 7), math.sin(ang) * rim * 0.9])
            out = np.array([math.cos(ang), 0, math.sin(ang)]) * R.uniform(4, 18) * spread
            length = R.uniform(55, 135) * (0.6 + 0.4 * R.random())
            r0 = (R.uniform(2.6, 4.2) if i % 4 == 0 else R.uniform(1.0, 2.4)) * (1.2 - 0.4 * spread)
            self.roots.append(dict(start=start, out=out, L=length, r0=r0, ph=R.random(),
                                   amp=R.uniform(4.0, 9.0), wl=R.uniform(0.5, 0.9), curl=R.uniform(-1, 1), seed=i))

    # --------------------------------------------------------------- clouds
    def build_clouds(self, R):
        puffs = []   # x y z r kind phase ymax group gx gy gr
        def heap(x, y, zz, rr, group, ymax, detail):
            bi = len(puffs)
            puffs.append([x, y, zz, rr, 0, R.random(), ymax, group, x, y, rr])
            k = int(3 + detail * rr / 4) if rr > 8 else 3
            for j in range(k):
                a = R.uniform(-math.pi * 0.95, -math.pi * 0.05)
                d = R.uniform(0.55, 0.95)
                px = x + math.cos(a) * rr * d
                py = y + math.sin(a) * rr * d * 0.8
                pr = rr * R.uniform(0.28, 0.5)
                puffs.append([px, py, zz + R.uniform(0, rr * 0.6), pr, 1, R.random(), ymax, group, x, y, rr])
                if detail > 1 and pr > 5:
                    for q in range(int(pr / 3.5)):
                        a2 = R.uniform(-math.pi, 0)
                        puffs.append([px + math.cos(a2) * pr * 0.85, py + math.sin(a2) * pr * 0.8,
                                      zz + rr * 0.3 + R.uniform(0, pr), pr * R.uniform(0.25, 0.42), 1, R.random(), ymax, group, x, y, rr])
        # cloud sea rows receding to the horizon
        y = HORIZON + 2
        while y < GH + 40:
            depth = (y - HORIZON)
            scale = 1.8 + depth * 0.125
            x = -R.uniform(0, 20)
            while x < GW + 20:
                rr = scale * R.uniform(1.8, 2.9)
                zz = -600 + depth * 4.0
                heap(x, y, zz, rr, 0, y + rr * 0.1, 2 if rr > 12 else 1)
                x += rr * R.uniform(1.5, 2.3)
            y += scale * R.uniform(1.9, 2.6)
        # towering cumulus behind the tree, right of centre
        r = rng(3)
        base = 262
        h = base
        while h > 150:
            f = (h - 150) / (base - 150)
            wid = 46 * (0.38 + 0.62 * f ** 0.7)
            for k in range(2):
                x = 196 + r.uniform(-wid, wid) * 0.55 - (1 - f) * 8
                heap(x, h, -900 + r.uniform(0, 30), r.uniform(0.5, 0.7) * wid, 1, base + 4, 2)
            h -= r.uniform(9, 14)
        # small distant tower far left behind the sun (low)
        for k in range(4):
            heap(-4 + k * 9 + r.uniform(-3, 3), 258 - k * 3, -950, r.uniform(9, 13), 1, 264, 1)
        # mist plume where the waterfall lands
        for k in range(30):
            a = R.uniform(-math.pi, 0)
            rr = R.uniform(5, 12)
            puffs.append([TREE_X + 3 + R.normal() * 15, 312 + math.sin(a) * R.uniform(0, 12), 120 + R.uniform(0, 20),
                          rr, 2, R.random(), 334, 2, TREE_X + 3, 316, 28])
        self.puffs = np.array(puffs, np.float32)

    def build_birds(self, R):
        self.birds = []
        for i in range(13):
            self.birds.append(dict(off=R.normal() * 0.09, rad=R.uniform(0.9, 1.1), dy=R.normal() * 6,
                                   fl=R.random()))

    def build_sky(self):
        yy, xx = self.yy, self.xx
        v = yy / GH
        cols = [C["10283f"], C["173a52"], C["1f4f66"], C["29687c"], C["3a8392"], C["5aa2a4"], C["8cc3b6"]]
        stops = np.array([0.0, 0.12, 0.25, 0.38, 0.50, 0.60, 0.69])
        sky = np.zeros((GH, GW, 3), np.float32)
        vv = np.clip(v, 0, 0.6899)
        for i in range(len(stops) - 1):
            m = (vv >= stops[i]) & (vv < stops[i + 1])
            f = ((vv - stops[i]) / (stops[i + 1] - stops[i]))[..., None]
            sky = np.where(m[..., None], cols[i] * (1 - f) + cols[i + 1] * f, sky)
        dx = (xx - SUN[0]); dy = (yy - SUN[1]) * 2.0
        d = np.sqrt(dx * dx + dy * dy)
        glow = np.exp(-d / 85.0)
        glow2 = np.exp(-d / 34.0)
        sky = sky * (1 - 0.9 * glow[..., None]) + C["fbb07a"] * 0.9 * glow[..., None]
        sky = sky * (1 - glow2[..., None]) + C["ffd391"] * glow2[..., None]
        hz = smoothstep(170, 262, yy) * np.exp(-np.abs(xx - SUN[0]) / 200)
        sky = sky * (1 - 0.5 * hz[..., None]) + C["f3dfb0"] * 0.5 * hz[..., None]
        under = smoothstep(HORIZON - 4, HORIZON + 6, yy)[..., None]
        sp = np.exp(-np.abs(xx - SUN[0]) / 80)[..., None]
        farc = C["a387c0"] * (1 - sp) + C["f7c6a0"] * sp
        sky = sky * (1 - under) + farc * under
        self.sky_base = sky
        # sculpted thin strata: solid shapes, lit along the lower edge
        n = self.n_lo
        def stratum(yc, thick, xs, x0, x1, seed_shift, jag):
            nn = np.roll(self.n_mid, seed_shift, 1)
            yc2 = yc + 5 * np.roll(n, seed_shift, 1) + (xx - x0) * xs
            env = smoothstep(x0, x0 + 30, xx) * (1 - smoothstep(x1 - 40, x1, xx))
            core = 1 - np.abs(yy - yc2) / thick
            dd = (core + jag * nn * (core > -1.5)) * env
            return dd
        S = [stratum(150, 3.0, -0.06, 120, 260, 0, 0.35), stratum(166, 2.2, -0.04, -20, 70, 70, 0.3),
             stratum(36, 4.0, 0.05, -40, 120, 140, 0.4), stratum(212, 2.0, 0.0, 60, 200, 30, 0.3)]
        self.strata = S

    # ---------------------------------------------------------------- frame
    def render(self, t):
        zb = np.full((GH, GW), -1e9, np.float32)
        nb = np.zeros((GH, GW, 3), np.float32)
        mb = np.zeros((GH, GW), np.int32)
        ob = np.zeros((GH, GW), np.int32)

        # ---- clouds
        P = self.puffs
        ph = P[:, 5]
        life = (t + ph) % 1.0
        kind = P[:, 4]
        S = np.zeros((len(P), 6), np.float32)
        isb = kind == 0; isp = kind == 1; ism = kind == 2
        S[:, 0] = P[:, 0] + isp * (life - 0.5) * (1.0 + 0.12 * P[:, 3]) + isb * 0.5 * np.sin(TAU * (t + ph))
        S[:, 1] = P[:, 1] - ism * life * 14
        S[:, 2] = P[:, 2]
        env = np.where(isb, 1.0 + 0.03 * np.sin(TAU * (t + ph)),
                       np.where(isp, 0.55 + 0.45 * np.sin(math.pi * life), np.sin(math.pi * life) ** 0.6 * (0.8 + 0.6 * life)))
        S[:, 3] = P[:, 3] * env
        S[:, 4] = np.where(ism, 8, 1)
        S[:, 5] = np.arange(len(P))
        splat_spheres(zb, nb, mb, ob, S, P[:, 6].copy())

        # ---- crown
        Cl = self.clumps
        cx, cy = Cl[:, 0], Cl[:, 1]
        wave = np.sin(TAU * (2 * t) - 0.06 * cx + 0.025 * cy + 0.8 * Cl[:, 5])
        gust = 0.5 + 0.5 * np.sin(TAU * t - 0.03 * cx)
        edge = np.clip(np.abs(cx - TREE_X) / 70.0 + 0.3, 0, 1.4)
        S = np.zeros((len(Cl), 6), np.float32)
        S[:, 0] = cx + 0.8 * wave * edge * (0.5 + gust)
        S[:, 1] = cy + 0.4 * np.sin(TAU * (2 * t) - 0.06 * cx + 1.3 + Cl[:, 5] * 2)
        S[:, 2] = Cl[:, 2]
        S[:, 3] = Cl[:, 3]
        S[:, 4] = 2
        S[:, 5] = np.arange(len(Cl))
        Sb = np.zeros((len(self.subs), 6), np.float32)
        Sb[:, :3] = self.subs[:, :3]; Sb[:, 3] = self.subs[:, 3] * 0.9; Sb[:, 4] = 3; Sb[:, 5] = np.arange(len(self.subs))
        splat_spheres(zb, nb, mb, ob, Sb, 1e9 * np.ones(len(self.subs), np.float32))
        splat_spheres(zb, nb, mb, ob, S, 1e9 * np.ones(len(Cl), np.float32))
        self.clump_wave = (wave * (0.5 + gust)).astype(np.float32)

        # ---- branches, trunk
        sway = 0.6 * math.sin(TAU * t)
        for (Pb, Rb) in self.branches:
            splat_tube(zb, nb, mb, ob, Pb, Rb, 4, 0)
        ts = np.linspace(0, 1, 30)
        tx = TREE_X + 2.5 * np.sin(ts * 3.4 + 0.5)
        ty = 92 + ts * 90
        trad = 7.2 + 5.0 * ts ** 4 + 4.0 * (1 - ts) ** 8
        Pt = np.stack([tx, ty, np.zeros_like(ts)], 1).astype(np.float32)
        splat_tube(zb, nb, mb, ob, Pt, trad.astype(np.float32), 4, 1)

        # ---- waterfall ribbon (z ~ 0, roots weave in front and behind)
        self.draw_waterfall(zb, nb, mb, ob, t)

        # ---- roots: jellyfish tentacles
        for rt in self.roots:
            n = 30
            s = np.linspace(0, 1, n)
            st, out = rt['start'], rt['out']
            pos = st[None, :] + out[None, :] * np.sin(np.minimum(s * 2.2, 1) * math.pi * 0.5)[:, None]
            pos[:, 1] += rt['L'] * s ** 1.1
            pos[:, 0] -= out[0] * 0.5 * s ** 2
            pos[:, 2] -= out[2] * 0.5 * s ** 2
            pos[:, 0] += rt['curl'] * 8 * s ** 3
            sw = rt['amp'] * s ** 1.5 * np.sin(TAU * (t - s * rt['wl'] + rt['ph']))
            pos[:, 0] += sw
            pos[:, 2] += sw * 0.6
            rad = rt['r0'] * (1 - s) ** 1.3 + 0.42
            splat_tube(zb, nb, mb, ob, pos.astype(np.float32), rad.astype(np.float32), 5, rt['seed'])
            rt['tip'] = pos[-1]
        # root knot
        splat_ellipsoid(zb, nb, mb, ob, TREE_X + 1, 181, 0, 17, 9, 15, 4, 1)

        self.draw_swing(zb, nb, mb, ob, t)
        img = self.shade(zb, nb, mb, ob, t)
        return img, zb, mb

    def draw_waterfall(self, zb, nb, mb, ob, t):
        y0, y1 = 184, 312
        nh = self.n_hi
        for y in range(y0, min(GH, y1)):
            f = (y - y0) / (y1 - y0)
            w = 3.5 + 20 * f ** 1.4
            cxw = TREE_X + 3 + 2.5 * math.sin(f * 2.5)
            for x in range(int(cxw - w - 4), int(cxw + w + 5)):
                if x < 0 or x >= GW:
                    continue
                u = (x + 0.5 - cxw) / w
                rag = 0.18 * nh[(y * 3 - int(t * 600)) % GH, x] * (0.3 + f)
                if abs(u) > 1 + rag:
                    continue
                z = 2.0 + 6 * math.sqrt(max(0.0, 1 - min(1.0, u * u)))
                if z > zb[y, x]:
                    zb[y, x] = z
                    uu = max(-1.0, min(1.0, u))
                    nb[y, x, 0] = uu * 0.8; nb[y, x, 1] = 0.0; nb[y, x, 2] = math.sqrt(1 - 0.64 * uu * uu)
                    mb[y, x] = 6
                    ob[y, x] = int(f * 1000)

    def draw_swing(self, zb, nb, mb, ob, t):
        pivot = np.array([52.0, 135.0])
        L = 24.0
        th = 0.45 * math.sin(TAU * t + 0.4)
        seat = pivot + L * np.array([math.sin(th), math.cos(th)])
        self.swing = (pivot, seat, th)
        for dx in (-2.5, 2.5):
            P = np.array([[pivot[0] + dx, pivot[1], 40], [seat[0] + dx, seat[1], 40]], np.float32)
            splat_tube(zb, nb, mb, ob, P, np.array([0.5, 0.5], np.float32), 7, 0)
        lp = np.array([36.0, 134.0]); ll = 7
        lth = 0.18 * math.sin(TAU * t + 1.6)
        lpos = lp + ll * np.array([math.sin(lth), math.cos(lth)])
        P = np.array([[lp[0], lp[1], 40], [lpos[0], lpos[1], 40]], np.float32)
        splat_tube(zb, nb, mb, ob, P, np.array([0.5, 0.5], np.float32), 7, 0)
        self.lantern = lpos

    # -------------------------------------------------------------- shading
    def sky(self, t):
        sky = self.sky_base.copy()
        xx, yy = self.xx, self.yy
        lit = np.exp(-np.abs(xx - SUN[0]) / 150)[..., None]
        for k, dd in enumerate(self.strata):
            dd = np.roll(dd, int(round(3 * math.sin(TAU * t + k))), 1) if False else dd
            m = dd > 0.45
            below = np.roll(dd, -2, 0) > 0.45
            edge = m & ~below
            body = np.where(lit > 0.5, C["f7c6a0"], C["cf7f9c"]) if False else (C["cf7f9c"] * (1 - lit) + C["efa0a0"] * lit)
            bright = C["efa0a0"] * (1 - lit) + C["ffd391"] * lit
            top = C["a387c0"] * (1 - lit) + C["cf7f9c"] * lit
            above = np.roll(dd, 2, 0) > 0.45
            col = np.where(edge[..., None], bright, np.where((m & ~above)[..., None], top, body))
            sky = np.where(m[..., None], col, sky)
        ds = np.sqrt((xx + 0.5 - SUN[0]) ** 2 + (yy + 0.5 - SUN[1]) ** 2)
        disc = ds < SUN_R
        sky = np.where(disc[..., None], C["fff4d6"], sky)
        return sky

    def shade(self, zb, nb, mb, ob, t):
        from scipy.ndimage import gaussian_filter
        sky = self.sky(t)
        img = sky.copy()
        xx, yy = self.xx, self.yy
        nx, ny, nz = nb[..., 0], nb[..., 1], nb[..., 2]
        ndl = nx * Lv[0] + ny * Lv[1] + nz * Lv[2]
        jit = (self.dab_rand - 0.5)
        zfill = np.where(mb > 0, zb, -2000)
        zblur = gaussian_filter(zfill, 2.0)
        ao = np.clip(1 - np.maximum(zblur - zfill, 0) / 12.0, 0, 1)
        self.ao = ao

        # ---- clouds & mist
        P = self.puffs
        mc = (mb == 1) | (mb == 8)
        pid = np.clip(ob, 0, len(P) - 1)
        gx = (xx - P[pid, 8]) / P[pid, 10]
        gy = (yy - P[pid, 9]) / P[pid, 10]
        gz = np.sqrt(np.clip(1 - gx * gx - gy * gy, 0, 1))
        gn = np.sqrt(gx * gx + gy * gy + gz * gz) + 1e-6
        gdl = (gx * Lv[0] + gy * Lv[1] + gz * Lv[2]) / gn
        group = P[pid, 7]
        top = -ny
        l = 0.16 * ndl + 0.55 * gdl + 0.16 * top + 0.36
        l = l * (0.72 + 0.28 * ao)
        sunprox = np.exp(-np.abs(xx - SUN[0]) / 80)
        l = l + 0.12 * sunprox * (group == 0)
        l = np.where(group == 2, 0.55 + 0.45 * l, l)
        cc = ramp_lookup(CLOUD_RAMP, np.clip(l + 0.05 * jit, 0, 1))
        depth = np.clip((yy - HORIZON) / 120, 0, 1)
        haze = np.where(group == 0, (1 - depth) ** 1.5 * 0.78, np.where(group == 1, 0.12, 0))
        hc = C["a387c0"] * (1 - sunprox[..., None]) + C["f7c6a0"] * sunprox[..., None]
        hc = hc * (1 - 0.4 * (group == 1)[..., None]) + sky * 0.4 * (group == 1)[..., None]
        cc = cc * (1 - haze[..., None]) + hc * haze[..., None]
        img = np.where(mc[..., None], cc, img)

        # ---- leaves (2 = clump, 3 = pad core)
        ml = (mb == 2) | (mb == 3)
        Cl = self.clumps
        cid = np.clip(ob, 0, len(Cl) - 1)
        sub_id = np.where(mb == 2, Cl[cid, 6].astype(int), np.clip(ob, 0, len(self.subs) - 1))
        sb = self.subs[sub_id]
        pad_id = sb[..., 4].astype(int)
        pd = self.pads[pad_id]
        gx = (xx - pd[..., 0]) / pd[..., 3]
        gy = (yy - pd[..., 1]) / pd[..., 4]
        gz = np.sqrt(np.clip(1 - gx * gx - gy * gy, 0, 1))
        gn = np.sqrt(gx * gx + gy * gy + gz * gz) + 1e-6
        gdl = (gx * Lv[0] + gy * Lv[1] + gz * Lv[2]) / gn
        sx_ = (xx - sb[..., 0]) / sb[..., 3]; sy_ = (yy - sb[..., 1]) / sb[..., 3]
        sz_ = np.sqrt(np.clip(1 - sx_ * sx_ - sy_ * sy_, 0, 1))
        sn = np.sqrt(sx_ * sx_ + sy_ * sy_ + sz_ * sz_) + 1e-6
        sdl = (sx_ * Lv[0] + sy_ * Lv[1] + sz_ * Lv[2]) / sn
        side = np.clip((TREE_X - xx) / 120, -0.5, 0.5)
        wob = np.where(mb == 2, 0.16 * self.clump_wave[cid], 0)
        cj = np.where(mb == 2, self.clump_jit[cid], 0)
        l = 0.32 * ndl + 0.24 * sdl + 0.26 * gdl + 0.08 * side + 0.25 + wob + 0.04 * cj
        l = np.where(mb == 3, l * 0.45, l)
        l = l * (0.5 + 0.5 * ao)
        kind = self.pads[pad_id, 5].astype(int)
        lj = np.clip(l + 0.03 * jit, 0, 1)
        cv = ramp_lookup(VIOLET_RAMP, lj)
        co = ramp_lookup(MAGENTA_RAMP, lj)
        cg = ramp_lookup(GREEN_RAMP, lj)
        cl = np.where((kind == 1)[..., None], co, np.where((kind == 2)[..., None], cg, cv))
        # distance haze: tint toward the sky a little so the giant reads far away
        cl = cl * 0.9 + sky * 0.1
        img = np.where(ml[..., None], cl, img)

        # ---- bark
        mbk = mb == 4
        groove = 0.07 * np.sign(np.sin(xx * 1.3 + 0.8 * self.n_lo + yy * 0.05))
        l = 0.62 * ndl + 0.30 + groove
        l = l * (0.55 + 0.45 * ao)
        img = np.where(mbk[..., None], ramp_lookup(BARK_RAMP, np.clip(l, 0, 1)), img)
        # ---- roots
        mr = mb == 5
        l = 0.62 * ndl + 0.36 - 0.18 * smoothstep(190, 300, yy)
        rc = ramp_lookup(ROOT_RAMP, np.clip(l, 0, 1))
        hz = smoothstep(195, 300, yy)[..., None] * 0.45
        rc = rc * (1 - hz) + sky * hz
        img = np.where(mr[..., None], rc, img)
        # ---- water
        mw = mb == 6
        colph = (self.n_hi[0, :][None, :] * 3.0 + xx * 0.0)
        dash = np.sin(0.22 * yy - TAU * 12 * t + 5 * np.roll(self.n_hi, 7, 0)[0, :][None, :] + xx * 1.3)
        streak = np.clip(dash, 0, 1) * (0.5 + 0.5 * np.sin(xx * 2.1 + 2 * self.n_mid[0, :][None, :]))
        f = ob / 1000.0
        l = 0.42 + 0.40 * ndl + 0.30 * streak - 0.25 * (1 - nz) + 0.15 * f
        wc = ramp_lookup(WATER_RAMP, np.clip(l + 0.05 * jit, 0, 1))
        img = np.where(mw[..., None], wc, img)
        # ---- ropes
        img = np.where((mb == 7)[..., None], C["3a2442"], img)
        return img


def ramp_lookup(ramp, l):
    ramp = np.array(ramp, np.float32)
    n = len(ramp)
    p = np.clip(l, 0, 1) * (n - 1)
    i = np.clip(np.floor(p).astype(int), 0, n - 2)
    f = (p - i)[..., None]
    return ramp[i] * (1 - f) + ramp[i + 1] * f


# ---------------------------------------------------------- quantize -------
def quantize(img, scene, t, steep=3.0, mats=None):
    """Nearest-two palette dither with a steep transfer: mostly flat colour,
    narrow ordered-dither bands. Threshold = bayer in sky, dab cluster in
    matter. Threshold breathes slowly in the sun glow (heat shimmer)."""
    lab = oklab(img.reshape(-1, 3))
    d = ((lab[:, None, :] - PAL_LAB[None, :, :]) ** 2).sum(-1)
    i1 = np.argmin(d, 1)
    p1 = PAL_LAB[i1]
    # second colour: minimise distance to segment p1-pk
    v = PAL_LAB[None, :, :] - p1[:, None, :]
    w = lab[:, None, :] - p1[:, None, :]
    vv = (v * v).sum(-1) + 1e-9
    a = np.clip((v * w).sum(-1) / vv, 0, 1)
    seg = ((w - a[..., None] * v) ** 2).sum(-1)
    seg[np.arange(len(i1)), i1] = 1e9
    i2 = np.argmin(seg, 1)
    al = a[np.arange(len(i1)), i2]
    al = np.clip((al - 0.5) * steep + 0.5, 0, 1).reshape(GH, GW)
    i1 = i1.reshape(GH, GW); i2 = i2.reshape(GH, GW)
    thr = np.where(mats > 0, scene.dab_rand, scene.bayer)
    # heat-haze shimmer: threshold breathes in waves rising from the glow
    yy, xx = scene.yy, scene.xx
    dsun = np.sqrt((xx - SUN[0]) ** 2 + ((yy - SUN[1]) * 1.8) ** 2)
    sh = np.exp(-dsun / 60.0) * 0.5 + 0.12
    phase = 2 * math.pi * (3 * t) + yy * 0.45 + 2.5 * scene.n_lo + 1.5 * scene.n_hi
    thr = np.mod(thr + sh * 0.5 * np.sin(phase), 1.0)
    pick = np.where(al > thr, i2, i1)
    return pick


def compose(scene, t):
    img, zb, mb = scene.render(t)
    from scipy.ndimage import gaussian_filter
    pick = quantize(img, scene, t, mats=mb)
    out = PAL[pick].copy()
    draw_sprites(out, scene, t, zb, mb)
    return out


def put(out, x, y, c):
    if 0 <= x < GW and 0 <= y < GH:
        out[y, x] = c


def draw_sprites(out, scene, t, zb, mb):
    TAU = 2 * math.pi
    dark = hexc("1c1530"); gold = hexc("ffc86a"); cream = hexc("fff4d6"); red = hexc("d8382f")
    # lantern: hand-placed pixel halo rings that breathe
    lx, ly = scene.lantern
    breath = 0.5 + 0.5 * math.sin(TAU * 2 * t)
    lxi, lyi = int(round(lx)), int(round(ly))
    for dy in range(-8, 9):
        for dx in range(-8, 9):
            d = math.hypot(dx, dy)
            X, Y = lxi + dx, lyi + dy
            if not (0 <= X < GW and 0 <= Y < GH) or mb[Y, X] not in (0, 7):
                continue
            b4 = BAYER4[Y % 4, X % 4]
            r1 = 3.2 + 0.8 * breath
            if d < r1 and b4 < 0.5:
                out[Y, X] = out[Y, X] * 0.0 + hexc("ff9b54")
            elif d < r1 + 2.5 and b4 < 0.22:
                out[Y, X] = hexc("e1704d")
    for (dx, dy, c) in [(0, 0, "fff4d6"), (0, 1, "ffc86a"), (-1, 0, "ffc86a"), (1, 0, "ffc86a"), (0, -1, "1c1530"),
                        (-1, -1, "1c1530"), (1, -1, "1c1530"), (-1, 1, "3a2442"), (1, 1, "3a2442"), (0, 2, "3a2442")]:
        put(out, lxi + dx, lyi + dy, hexc(c))
    # swing seat + small figure in red
    pivot, seat, th = scene.swing
    sx, sy = int(round(seat[0])), int(round(seat[1]))
    for dx in range(-3, 4):
        put(out, sx + dx, sy, hexc("5e3a52"))
    lean = -1 if th > 0.2 else (1 if th < -0.2 else 0)
    fig = [(-1, -1, "d8382f"), (0, -1, "d8382f"), (1, -1, "b3487a"),
           (-1, -2, "d8382f"), (0, -2, "d8382f"), (1, -2, "b3487a"),
           (-1, -3, "d8382f"), (0, -3, "d8382f"), (1, -3, "b3487a"),
           (0, -4, "f7c6a0"), (-1, -4, "f7c6a0"), (1, -4, "3a2442"),
           (0, -5, "3a2442"), (-1, -5, "3a2442"), (1, -5, "3a2442"),
           (-1, 1, "2a1c4e"), (0, 1, "2a1c4e"), (-1, 2, "2a1c4e"), (0, 2, "2a1c4e"), (-1, 3, "1c1530"), (0, 3, "1c1530")]
    for (dx, dy, c) in fig:
        sh = lean if dy <= -2 else (-lean if dy > 0 else 0)
        put(out, sx + dx + sh, sy + dy, hexc(c))
    # glowing tentacle tips (cool light against the warm sunset)
    for i, rt in enumerate(scene.roots):
        tx, ty = int(round(rt['tip'][0])), int(round(rt['tip'][1]))
        pulse = 0.5 + 0.5 * math.sin(TAU * (t * 2 + rt['ph']))
        if ty < GH and zb[min(ty, GH - 1), min(max(tx, 0), GW - 1)] < rt['tip'][2] + 3:
            put(out, tx, ty, hexc("fff4d6") if pulse > 0.5 else hexc("8cc3b6"))
            if pulse > 0.75:
                put(out, tx, ty + 1, hexc("8cc3b6"))
        # a droplet falling from the tip, looping
        dph = (t * 2 + rt['ph'] * 3.7) % 1.0
        if rt['seed'] % 3 == 0:
            put(out, tx, ty + 2 + int(dph * dph * 40), hexc("8cc3b6"))
    # birds circling the crown (3D ring)
    SPR = {
        0: [(-2, -1), (-1, 0), (0, 0), (1, 0), (2, -1)],
        1: [(-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0)],
        2: [(-2, 1), (-1, 0), (0, 0), (1, 0), (2, 1)],
    }
    SPR_BIG = {
        0: [(-3, -2), (-2, -1), (-1, 0), (0, 0), (1, 0), (2, -1), (3, -2), (0, 1)],
        1: [(-3, 0), (-2, -1), (-1, 0), (0, 0), (1, 0), (2, -1), (3, 0), (0, 1)],
        2: [(-3, 1), (-2, 1), (-1, 0), (0, 0), (1, 0), (2, 1), (3, 1), (0, 1)],
    }
    for i, b in enumerate(scene.birds):
        ang = TAU * t + b['off'] * 6 + 0.5
        X = TREE_X + 86 * b['rad'] * math.cos(ang)
        Z = 70 * b['rad'] * math.sin(ang)
        Y = 28 + b['dy'] + 20 * math.sin(ang) - 4 * math.cos(2 * ang + b['fl'] * 6)
        x, y = int(round(X)), int(round(Y))
        if 0 <= x < GW and 0 <= y < GH and Z < zb[y, x] and mb[y, x] in (2, 3, 4):
            continue
        fr = int(t * NF / 3 + b['fl'] * 8) % 4
        fr = [0, 1, 2, 1][fr]
        spr = SPR_BIG[fr] if Z > 10 else SPR[fr]
        on_crown = 0 <= y < GH and 0 <= x < GW and mb[y, x] in (2, 3)
        c = hexc("ffc86a") if on_crown else dark
        for (dx, dy) in spr:
            put(out, x + dx, y + dy, c)


def upscale(out):
    a = (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)
    return np.repeat(np.repeat(a, PX, 0), PX, 1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "still"
    sc = Scene()
    if mode == "still":
        fr = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        name = sys.argv[3] if len(sys.argv) > 3 else "still"
        t0 = time.time()
        out = compose(sc, fr / NF)
        Image.fromarray(upscale(out)).save(os.path.join(HERE, "work", f"{name}.png"))
        print("frame", fr, "%.2fs" % (time.time() - t0))
    elif mode == "video":
        t0 = time.time()
        os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{GW * PX}x{GH * PX}", "-r", "30", "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-threads", "1",
               "-movflags", "+faststart", os.path.join(HERE, "out", "clip.mp4")]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(NF):
            out = compose(sc, f / NF)
            p.stdin.write(upscale(out).tobytes())
            if f % 25 == 0:
                print("frame", f, "%.1fs" % (time.time() - t0), flush=True)
        p.stdin.close(); p.wait()
        print("done %.1fs" % (time.time() - t0))
