"""Cobalt brush painting on a pigment-density canvas D (0 = bare glaze, 1 = full cobalt).

Pigment layers combine as D = 1 - (1-D)(1-d), so the order of strokes does not matter.
"""
import numpy as np
from numba import njit
from scipy import ndimage
from PIL import Image, ImageDraw

W, H = 1080, 1920


def rng(seed):
    return np.random.default_rng(seed)


def value_noise(shape, cell, seed, order=3):
    h, w = shape
    gh, gw = int(np.ceil(h / cell)) + 4, int(np.ceil(w / cell)) + 4
    g = rng(seed).standard_normal((gh, gw)).astype(np.float32)
    z = ndimage.zoom(g, cell, order=order, mode='wrap')
    oy = int(cell)
    return z[oy:oy + h, oy:oy + w] * 0.9


def fbm(shape, cell, seed, octaves=4, gain=0.5):
    out = np.zeros(shape, np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        c = max(cell / (2 ** o), 1.5)
        out += amp * value_noise(shape, c, seed + 17 * o)
        tot += amp
        amp *= gain
    return out / tot


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


@njit(cache=True, fastmath=True)
def _hash(i, seed):
    x = np.sin(i * 12.9898 + seed * 78.233) * 43758.5453
    return x - np.floor(x)


@njit(cache=True, fastmath=True)
def stroke_kernel(D, pts, wid, den, seed, dry, bristles, step):
    """Stamp a round brush along the polyline pts (n,2) with per-point width & density."""
    h, w = D.shape
    n = pts.shape[0]
    if n < 2:
        return
    x0 = 1e9; y0 = 1e9; x1 = -1e9; y1 = -1e9
    wm = 0.0
    for i in range(n):
        x0 = min(x0, pts[i, 0]); x1 = max(x1, pts[i, 0])
        y0 = min(y0, pts[i, 1]); y1 = max(y1, pts[i, 1])
        wm = max(wm, wid[i])
    bx0 = max(0, int(x0 - wm - 3)); bx1 = min(w - 1, int(x1 + wm + 3))
    by0 = max(0, int(y0 - wm - 3)); by1 = min(h - 1, int(y1 + wm + 3))
    if bx1 < bx0 or by1 < by0:
        return
    L = np.zeros((by1 - by0 + 1, bx1 - bx0 + 1), np.float32)
    # total length for the dryness ramp
    tot = 0.0
    for i in range(n - 1):
        tot += np.hypot(pts[i + 1, 0] - pts[i, 0], pts[i + 1, 1] - pts[i, 1])
    if tot <= 0:
        return
    acc = 0.0
    for i in range(n - 1):
        ax = pts[i, 0]; ay = pts[i, 1]
        bx = pts[i + 1, 0]; by = pts[i + 1, 1]
        sl = np.hypot(bx - ax, by - ay)
        if sl < 1e-6:
            continue
        tx = (bx - ax) / sl; ty = (by - ay) / sl
        nx = -ty; ny = tx
        ns = int(sl / step) + 1
        for k in range(ns):
            f = k / ns
            px = ax + (bx - ax) * f
            py = ay + (by - ay) * f
            ww = wid[i] + (wid[i + 1] - wid[i]) * f
            dd = den[i] + (den[i + 1] - den[i]) * f
            s = (acc + sl * f) / tot
            r = ww * 0.5
            if r < 0.3:
                continue
            ix0 = max(bx0, int(px - r - 1.5)); ix1 = min(bx1, int(px + r + 1.5))
            iy0 = max(by0, int(py - r - 1.5)); iy1 = min(by1, int(py + r + 1.5))
            for yy in range(iy0, iy1 + 1):
                for xx in range(ix0, ix1 + 1):
                    ox = xx - px; oy = yy - py
                    dist = np.sqrt(ox * ox + oy * oy)
                    cov = r - dist + 0.6
                    if cov <= 0:
                        continue
                    if cov > 1:
                        cov = 1.0
                    across = (ox * nx + oy * ny) / (r + 1e-3)  # -1..1
                    # bristle tracks: fixed across the stroke
                    bi = int((across + 1.0) * 0.5 * bristles)
                    bv = _hash(bi, seed)
                    bri = 0.78 + 0.22 * bv
                    # dry brush toward the end: tracks run out of pigment
                    thr = dry * s * s
                    if bv < thr:
                        bri *= 0.25
                    # pigment pools a little at the edges of a loaded stroke
                    edge = 1.0 + 0.18 * abs(across) ** 3
                    v = dd * cov * bri * edge
                    if v > L[yy - by0, xx - bx0]:
                        L[yy - by0, xx - bx0] = v
        acc += sl
    for yy in range(by0, by1 + 1):
        for xx in range(bx0, bx1 + 1):
            v = L[yy - by0, xx - bx0]
            if v > 0:
                if v > 1:
                    v = 1.0
                D[yy, xx] = 1.0 - (1.0 - D[yy, xx]) * (1.0 - v)


class Canvas:
    def __init__(self, shape=(H, W)):
        self.D = np.zeros(shape, np.float32)

    def stroke(self, pts, width, dens, seed=0, dry=0.6, bristles=7, taper=(0.25, 0.15), wobble=0.0, step=0.6, press=0.28):
        """pts: (n,2). width/dens scalars or arrays. taper: fraction of length for thin start/end."""
        pts = np.asarray(pts, np.float64)
        n = len(pts)
        if n < 2:
            return
        seg = np.hypot(*np.diff(pts, axis=0).T)
        s = np.concatenate([[0], np.cumsum(seg)])
        s = s / max(s[-1], 1e-6)
        w = np.broadcast_to(np.asarray(width, np.float64), (n,)).copy()
        d = np.broadcast_to(np.asarray(dens, np.float64), (n,)).copy()
        t0, t1 = taper
        if t0 > 0:
            w *= 0.35 + 0.65 * smoothstep(0, t0, s)
        if t1 > 0:
            w *= 0.25 + 0.75 * smoothstep(1, 1 - t1, s)
        # hand pressure: the line swells and thins along its length
        if press > 0:
            r0 = rng(seed + 7177)
            ph = r0.uniform(0, 6.3, 3)
            Ls = np.hypot(*np.diff(pts, axis=0).T).sum()
            k = Ls / 60.0 + 0.5
            w *= 1 + press * (0.6 * np.sin(s * k * 2.1 + ph[0]) + 0.4 * np.sin(s * k * 4.7 + ph[1]))
        # a confident stroke: slightly heavier pigment where the brush first lands
        d *= 1.0 + 0.15 * np.exp(-s / 0.08)
        if wobble > 0:
            r = rng(seed + 991)
            nrm = np.stack([-np.gradient(pts[:, 1]), np.gradient(pts[:, 0])], -1)
            nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
            k = np.cumsum(r.normal(0, 1, n))
            k = ndimage.gaussian_filter1d(k - np.linspace(k[0], k[-1], n), max(n / 8, 1))
            pts = pts + nrm * (k * wobble)[:, None]
        stroke_kernel(self.D, pts.astype(np.float64), w.astype(np.float64), d.astype(np.float64),
                      float(seed % 9973) * 0.731 + 0.1, float(dry), int(bristles), float(step))

    def wash(self, poly_or_mask, dens, seed=0, angle=0.0, pool=0.55, streak=0.35, edge_soft=1.0, bbox=None):
        """A diluted flat wash with pigment pooling at the edges and brush streaks inside."""
        if isinstance(poly_or_mask, np.ndarray) and poly_or_mask.shape == self.D.shape:
            M = poly_or_mask.astype(np.float32)
        else:
            M = poly_mask(poly_or_mask)
        ys, xs = np.nonzero(M > 0.02)
        if len(xs) == 0:
            return
        y0, y1 = max(ys.min() - 6, 0), min(ys.max() + 7, self.D.shape[0])
        x0, x1 = max(xs.min() - 6, 0), min(xs.max() + 7, self.D.shape[1])
        m = M[y0:y1, x0:x1]
        inside = ndimage.distance_transform_edt(m > 0.5)
        pl = np.exp(-inside / 3.0)
        hh, ww = m.shape
        yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
        ca, sa = np.cos(angle), np.sin(angle)
        u = (xx * ca + yy * sa)
        v = (-xx * sa + yy * ca)
        r = rng(seed)
        # streaky noise: long along the brush direction, short across
        g = r.standard_normal((int(hh / 3) + 8, int(ww / 3) + 8)).astype(np.float32)
        g = ndimage.gaussian_filter(g, (0.7, 0.7))
        st = ndimage.map_coordinates(g, [(v / 3.0 + 4) % (g.shape[0] - 1), (u / 40.0 + 4) % (g.shape[1] - 1)],
                                     order=1, mode='wrap')
        st = st / (np.abs(st).max() + 1e-6)
        lo = ndimage.gaussian_filter(r.standard_normal((hh, ww)).astype(np.float32), 18)
        lo = lo / (np.abs(lo).max() + 1e-6)
        val = dens * (0.85 + streak * st + 0.2 * lo + pool * pl)
        if edge_soft > 0:
            m = ndimage.gaussian_filter(m, edge_soft)
        val = np.clip(val, 0, 1) * m
        Dsub = self.D[y0:y1, x0:x1]
        self.D[y0:y1, x0:x1] = 1 - (1 - Dsub) * (1 - val)

    def erase(self, mask, amount=1.0):
        self.D *= (1 - amount * mask)


def poly_mask(polys, shape=(H, W), ss=2):
    """Anti-aliased mask of one polygon (list of (x,y)) or a list of polygons."""
    if len(polys) and np.ndim(polys[0]) == 1:
        polys = [polys]
    img = Image.new('L', (shape[1] * ss, shape[0] * ss), 0)
    dr = ImageDraw.Draw(img)
    for p in polys:
        p = np.asarray(p, np.float64) * ss
        if len(p) >= 3:
            dr.polygon([tuple(q) for q in p], fill=255)
    m = np.asarray(img, np.float32) / 255.0
    if ss > 1:
        m = m.reshape(shape[0], ss, shape[1], ss).mean(axis=(1, 3))
    return m


def catmull(points, n=80):
    """Catmull-Rom spline through points -> (n,2)."""
    P = np.asarray(points, np.float64)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    segs = len(P) - 3
    for i in range(segs):
        p0, p1, p2, p3 = P[i], P[i + 1], P[i + 2], P[i + 3]
        m = max(int(n / segs), 2)
        for t in np.linspace(0, 1, m, endpoint=(i == segs - 1)):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return np.array(out)


def offset_curve(c, d):
    """offset polyline c by distance d (array or scalar) along its left normal."""
    t = np.gradient(c, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    nrm = np.stack([-t[:, 1], t[:, 0]], -1)
    return c + nrm * np.asarray(d)[..., None] if np.ndim(d) else c + nrm * d
