"""Shared numba helpers: gradient noise, stroke / polygon rasterisers."""
import numpy as np
from numba import njit, prange

_rng = np.random.RandomState(1234)
PERM = np.concatenate([_rng.permutation(256)] * 2).astype(np.int32)
GRAD3 = np.array([[1, 1, 0], [-1, 1, 0], [1, -1, 0], [-1, -1, 0],
                  [1, 0, 1], [-1, 0, 1], [1, 0, -1], [-1, 0, -1],
                  [0, 1, 1], [0, -1, 1], [0, 1, -1], [0, -1, -1],
                  [1, 1, 0], [0, -1, 1], [-1, 1, 0], [0, -1, -1]], dtype=np.float64)


@njit(cache=True, fastmath=True, inline='always')
def _fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


@njit(cache=True, fastmath=True)
def noise3(x, y, z):
    xi = int(np.floor(x)); yi = int(np.floor(y)); zi = int(np.floor(z))
    xf = x - xi; yf = y - yi; zf = z - zi
    xi &= 255; yi &= 255; zi &= 255
    u = _fade(xf); v = _fade(yf); w = _fade(zf)
    res = 0.0
    # trilinear blend of 8 corner gradients
    a0 = 0.0
    for c in range(8):
        dx = c & 1; dy = (c >> 1) & 1; dz = (c >> 2) & 1
        h = PERM[PERM[PERM[xi + dx] + yi + dy] + zi + dz] & 15
        g = GRAD3[h]
        d = g[0] * (xf - dx) + g[1] * (yf - dy) + g[2] * (zf - dz)
        wx = u if dx else 1.0 - u
        wy = v if dy else 1.0 - v
        wz = w if dz else 1.0 - w
        res += d * wx * wy * wz
    return res


@njit(cache=True, fastmath=True)
def noise2(x, y):
    return noise3(x, y, 0.5)


@njit(cache=True, fastmath=True)
def fbm3(x, y, z, octaves):
    s = 0.0; a = 0.5; f = 1.0
    for i in range(octaves):
        s += a * noise3(x * f, y * f, z * f)
        f *= 2.03; a *= 0.5
        x += 17.3; y -= 9.1
    return s


@njit(cache=True, fastmath=True)
def fbm2(x, y, octaves):
    return fbm3(x, y, 3.7, octaves)


@njit(cache=True, fastmath=True)
def hash1(i):
    i = (i ^ 61) ^ (i >> 16)
    i = (i + (i << 3)) & 0xFFFFFFFF
    i = i ^ (i >> 4)
    i = (i * 0x27d4eb2d) & 0xFFFFFFFF
    i = i ^ (i >> 15)
    return (i & 0xFFFFFF) / 16777216.0


@njit(cache=True, fastmath=True)
def hash2i(x, y, s):
    return hash1((x * 73856093) ^ (y * 19349663) ^ (s * 83492791))


@njit(cache=True, fastmath=True, parallel=True)
def fbm2_grid(h, w, sx, sy, ox, oy, octaves):
    out = np.empty((h, w), np.float32)
    for j in prange(h):
        for i in range(w):
            out[j, i] = fbm2(i * sx + ox, j * sy + oy, octaves)
    return out


# ---------------------------------------------------------------------------
# Stroke rasteriser. A stroke is a polyline with per-vertex half-widths.
# Writes into coverage `cov` (max) and a side coordinate `side` in [-1,1]
# (signed distance across the stroke / width) and `along` (arc length).
# ---------------------------------------------------------------------------
@njit(cache=True, fastmath=True)
def stroke(cov, side, along, xs, ys, ws, zbuf, z):
    H, W = cov.shape
    n = xs.shape[0]
    acc = 0.0
    for k in range(n - 1):
        x0 = xs[k]; y0 = ys[k]; x1 = xs[k + 1]; y1 = ys[k + 1]
        w0 = ws[k]; w1 = ws[k + 1]
        dx = x1 - x0; dy = y1 - y0
        L2 = dx * dx + dy * dy
        L = np.sqrt(L2) + 1e-9
        wm = max(w0, w1) + 1.5
        xa = int(max(0, np.floor(min(x0, x1) - wm)))
        xb = int(min(W - 1, np.ceil(max(x0, x1) + wm)))
        ya = int(max(0, np.floor(min(y0, y1) - wm)))
        yb = int(min(H - 1, np.ceil(max(y0, y1) + wm)))
        for py in range(ya, yb + 1):
            for px in range(xa, xb + 1):
                qx = px + 0.5 - x0; qy = py + 0.5 - y0
                t = (qx * dx + qy * dy) / (L2 + 1e-9)
                tc = min(1.0, max(0.0, t))
                ex = qx - dx * tc; ey = qy - dy * tc
                d = np.sqrt(ex * ex + ey * ey)
                wv = w0 + (w1 - w0) * tc
                c = wv - d + 0.5
                if c <= 0.0:
                    continue
                if c > 1.0:
                    c = 1.0
                if zbuf[py, px] < z:
                    continue
                if c > cov[py, px]:
                    cov[py, px] = c
                    s = (qx * dy - qy * dx) / L
                    side[py, px] = s / (wv + 1e-6)
                    along[py, px] = acc + tc * L
        acc += L


@njit(cache=True, fastmath=True)
def polygon_sd(px, py, vx, vy):
    n = vx.shape[0]
    d = (px - vx[0]) ** 2 + (py - vy[0]) ** 2
    s = 1.0
    j = n - 1
    for i in range(n):
        ex = vx[j] - vx[i]; ey = vy[j] - vy[i]
        wx = px - vx[i]; wy = py - vy[i]
        t = (wx * ex + wy * ey) / (ex * ex + ey * ey + 1e-12)
        t = min(1.0, max(0.0, t))
        bx = wx - ex * t; by = wy - ey * t
        dd = bx * bx + by * by
        if dd < d:
            d = dd
        c1 = py >= vy[i]; c2 = py < vy[j]; c3 = ex * wy > ey * wx
        if (c1 and c2 and c3) or ((not c1) and (not c2) and (not c3)):
            s = -s
        j = i
    return s * np.sqrt(d)


@njit(cache=True, fastmath=True)
def polygon(cov, vx, vy):
    """Rasterise polygon coverage (max) into cov with 1px AA."""
    H, W = cov.shape
    xa = int(max(0, np.floor(vx.min()) - 2)); xb = int(min(W - 1, np.ceil(vx.max()) + 2))
    ya = int(max(0, np.floor(vy.min()) - 2)); yb = int(min(H - 1, np.ceil(vy.max()) + 2))
    for py in range(ya, yb + 1):
        for px in range(xa, xb + 1):
            d = polygon_sd(px + 0.5, py + 0.5, vx, vy)
            c = 0.5 - d
            if c <= 0:
                continue
            if c > 1:
                c = 1.0
            if c > cov[py, px]:
                cov[py, px] = c


@njit(cache=True, fastmath=True)
def disc(cov, cx, cy, r, val):
    H, W = cov.shape
    xa = int(max(0, np.floor(cx - r - 2))); xb = int(min(W - 1, np.ceil(cx + r + 2)))
    ya = int(max(0, np.floor(cy - r - 2))); yb = int(min(H - 1, np.ceil(cy + r + 2)))
    for py in range(ya, yb + 1):
        for px in range(xa, xb + 1):
            d = np.sqrt((px + 0.5 - cx) ** 2 + (py + 0.5 - cy) ** 2)
            c = (r - d + 0.5) * val
            if c > val:
                c = val
            if c > cov[py, px]:
                cov[py, px] = c


def downsample(a, f=2):
    h, w = a.shape[0] // f, a.shape[1] // f
    return a[:h * f, :w * f].reshape(h, f, w, f, *a.shape[2:]).mean(axis=(1, 3))
