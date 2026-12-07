"""06-the-carter: a naive gouache landscape painted dab by dab.

Hills are painted back to front as separate RGBA layers. Each hill carries rows
of columnar, rounded trees built from many small opaque dabs over thin pale
trunks. Mist bands live between the layers so they can drift per frame.
Petals, birds and the carter are painted per frame with the same dab brush.

usage:  python3 render.py still [scale] [t]
        python3 render.py frames <start> <stop> [step]
"""
import os, sys, math, time
import numpy as np
from scipy import ndimage
from PIL import Image
from numba import njit

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
NF = 60


# ------------------------------------------------------------------ utils
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise_tex(shape, sigma, seed):
    rng = np.random.default_rng(seed)
    a = rng.standard_normal(shape).astype(np.float32)
    a = ndimage.gaussian_filter(a, sigma, mode='wrap')
    return a / (a.std() + 1e-9)


def hexc(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


@njit(cache=True, inline='always')
def hsh(i, j, s):
    h = (i * 374761393 + j * 668265263 + s * 1440662683) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    h = h ^ (h >> 16)
    return (h & 0xffffff) * (1.0 / 16777215.0)


@njit(cache=True)
def vn1(x, s):
    i = math.floor(x); f = x - i; i = int(i)
    a = hsh(i, 0, s); b = hsh(i + 1, 0, s)
    u = f * f * (3 - 2 * f)
    return a + (b - a) * u


# ------------------------------------------------------------------ the brush
@njit(cache=True)
def dab(img, alpha, cx, cy, rx, ry, ang, r, g, b, opa, seed, bristle):
    """One opaque gouache dab: an ellipse with a slightly irregular edge and
    faint bristle streaks along its long axis. Paints into premultiplied RGBA."""
    H, W = alpha.shape
    R = max(rx, ry) * 1.25 + 1.5
    x0 = max(int(cx - R), 0); x1 = min(int(cx + R) + 1, W)
    y0 = max(int(cy - R), 0); y1 = min(int(cy + R) + 1, H)
    if x0 >= x1 or y0 >= y1:
        return
    ca = math.cos(ang); sa = math.sin(ang)
    edge = 0.9 / max(min(rx, ry), 0.6)
    for j in range(y0, y1):
        for i in range(x0, x1):
            dx = i + 0.5 - cx; dy = j + 0.5 - cy
            u = (dx * ca + dy * sa) / rx
            v = (-dx * sa + dy * ca) / ry
            d = math.sqrt(u * u + v * v)
            if d > 1.3:
                continue
            th = math.atan2(v, u)
            # lobed, hand-made edge
            wob = 1.0 + 0.07 * math.sin(3.0 * th + seed * 5.1) + 0.05 * math.sin(5.0 * th + seed * 2.3)
            a = (wob - d) / edge
            if a <= 0:
                continue
            if a > 1:
                a = 1.0
            # bristle streaks running along the dab
            st = vn1(v * ry * 1.3 + seed * 17.0, int(seed * 1000) & 0xffff)
            k = 1.0 + bristle * (st - 0.5)
            # dry-brush: thin paint at the trailing end lets the under layer through
            a *= opa * (1.0 - 0.25 * bristle * max(u, 0.0) * (1.0 - st))
            rr = min(r * k, 1.0); gg = min(g * k, 1.0); bb = min(b * k, 1.0)
            img[j, i, 0] = img[j, i, 0] * (1 - a) + rr * a
            img[j, i, 1] = img[j, i, 1] * (1 - a) + gg * a
            img[j, i, 2] = img[j, i, 2] * (1 - a) + bb * a
            alpha[j, i] = alpha[j, i] * (1 - a) + a


@njit(cache=True)
def dabs(img, alpha, D, bristle):
    for n in range(D.shape[0]):
        dab(img, alpha, D[n, 0], D[n, 1], D[n, 2], D[n, 3], D[n, 4], D[n, 5], D[n, 6], D[n, 7], D[n, 8], D[n, 9], bristle)


@njit(cache=True)
def line(img, alpha, x0, y0, x1, y1, w0, w1, r, g, b, opa):
    H, W = alpha.shape
    xa = int(min(x0, x1) - max(w0, w1) - 2); xb = int(max(x0, x1) + max(w0, w1) + 2)
    ya = int(min(y0, y1) - max(w0, w1) - 2); yb = int(max(y0, y1) + max(w0, w1) + 2)
    dx = x1 - x0; dy = y1 - y0; dd = dx * dx + dy * dy + 1e-9
    for j in range(max(ya, 0), min(yb, H)):
        for i in range(max(xa, 0), min(xb, W)):
            px = i + 0.5 - x0; py = j + 0.5 - y0
            t = (px * dx + py * dy) / dd
            if t < 0: t = 0.0
            elif t > 1: t = 1.0
            ex = px - t * dx; ey = py - t * dy
            d = math.sqrt(ex * ex + ey * ey)
            hw = 0.5 * (w0 + (w1 - w0) * t)
            a = hw - d + 0.5
            if a <= 0:
                continue
            if a > 1: a = 1.0
            a *= opa
            img[j, i, 0] = img[j, i, 0] * (1 - a) + r * a
            img[j, i, 1] = img[j, i, 1] * (1 - a) + g * a
            img[j, i, 2] = img[j, i, 2] * (1 - a) + b * a
            alpha[j, i] = alpha[j, i] * (1 - a) + a


@njit(cache=True)
def lines(img, alpha, Lz):
    for n in range(Lz.shape[0]):
        line(img, alpha, Lz[n, 0], Lz[n, 1], Lz[n, 2], Lz[n, 3], Lz[n, 4], Lz[n, 5], Lz[n, 6], Lz[n, 7], Lz[n, 8], Lz[n, 9])


@njit(cache=True)
def crown_shape(img, alpha, cx, cy, w, h, C, expo, seed, lx, ly):
    """Smooth dome-topped columnar crown, shaded by a 4-stop colour ramp C (4x3)."""
    H, W = alpha.shape
    rx = w * 0.5; ry = h * 0.5
    x0 = max(int(cx - rx - 2), 0); x1 = min(int(cx + rx + 3), W)
    y0 = max(int(cy - ry - 2), 0); y1 = min(int(cy + ry + 3), H)
    for j in range(y0, y1):
        for i in range(x0, x1):
            u = (i + 0.5 - cx) / rx
            v = (j + 0.5 - cy) / ry
            # flatter sides, rounded top: superellipse with a softer top
            e = expo if v > 0 else 2.0 + (expo - 2.0) * 0.4
            th = math.atan2(v, u)
            d = (abs(u) ** e + abs(v) ** e) ** (1.0 / e)
            wob = 1.0 + 0.025 * math.sin(7.0 * th + seed * 6.0) + 0.02 * math.sin(11.0 * th + seed * 3.0)
            a = (wob - d) * min(rx, ry) / 0.9
            if a <= 0:
                continue
            if a > 1: a = 1.0
            # pseudo-normal shading
            nz = math.sqrt(max(1.0 - min(d, 1.0) ** 2, 0.0))
            lam = (u * lx + v * ly) * 0.75 + nz * 0.45
            val = 0.30 + 0.55 * lam
            # bottom of the crown sinks into shadow
            if v > 0.35:
                val -= 0.35 * (v - 0.35) / 0.65
            if val < 0: val = 0.0
            if val > 1: val = 1.0
            f = val * 3.0
            k = int(f)
            if k > 2: k = 2
            fr = f - k
            r = C[k, 0] * (1 - fr) + C[k + 1, 0] * fr
            g = C[k, 1] * (1 - fr) + C[k + 1, 1] * fr
            b = C[k, 2] * (1 - fr) + C[k + 1, 2] * fr
            img[j, i, 0] = img[j, i, 0] * (1 - a) + r * a
            img[j, i, 1] = img[j, i, 1] * (1 - a) + g * a
            img[j, i, 2] = img[j, i, 2] * (1 - a) + b * a
            alpha[j, i] = alpha[j, i] * (1 - a) + a


class Layer:
    def __init__(self, W, H):
        self.rgb = np.zeros((H, W, 3), np.float32)
        self.a = np.zeros((H, W), np.float32)

    def fill(self, mask, col, tex=None):
        m = mask.astype(np.float32)
        c = np.broadcast_to(col, self.rgb.shape) if np.ndim(col) == 1 else col
        if tex is not None:
            c = c * tex[..., None]
        self.rgb = self.rgb * (1 - m[..., None]) + c * m[..., None]
        self.a = self.a * (1 - m) + m

    def dabs(self, D, bristle=0.12):
        if len(D):
            dabs(self.rgb, self.a, np.ascontiguousarray(np.array(D, np.float64)), bristle)

    def crown(self, cx, cy, w, h, C, expo, seed, lx=-0.62, ly=-0.78):
        crown_shape(self.rgb, self.a, cx, cy, w, h, np.ascontiguousarray(C, np.float64), expo, seed, lx, ly)

    def lines(self, L):
        if len(L):
            lines(self.rgb, self.a, np.ascontiguousarray(np.array(L, np.float64)))


def over(dst, rgb, a):
    """rgb is premultiplied"""
    return dst * (1 - a[..., None]) + rgb


# ------------------------------------------------------------------ scene design
PAL = {  # per hill layer: dark, mid, light, highlight, trunk
    1: ['#a9bcca', '#b2c3cf', '#bccbd5', '#c5d2da', '#d8e0e2'],
    2: ['#7c96ac', '#88a2b6', '#97afc0', '#a6bccb', '#cbd6da'],
    3: ['#2f5f78', '#43778c', '#5f93a0', '#86b0b4', '#bfd0cc'],
    4: ['#143f4a', '#1f5f5f', '#3a7f70', '#68a383', '#c9d6c6'],
    5: ['#0c3a2a', '#195b38', '#2f7d45', '#5fa055', '#d6dccb'],
    6: ['#082d1f', '#134e2c', '#23703a', '#4f9a47', '#d9ddca'],
}
SKY_TOP = hexc('#a9c3c9'); SKY_LOW = hexc('#e7e6d8')
MIST = hexc('#e9eeec')
ROAD = hexc('#f1ecdf'); ROAD_SH = hexc('#c9cfc9')
MEADOW = [hexc('#245c33'), hexc('#3a7a3b'), hexc('#5a9444'), hexc('#86b05a')]
BLOSSOM = [hexc('#c9a9b4'), hexc('#e3cdd2'), hexc('#f4e6e7'), hexc('#fdf7f4')]
CART = hexc('#b8321f')


def contours(W, s):
    x = np.arange(W) / s
    tops = {}
    tops[1] = 372 + 22 * np.sin(x / 210 + 1.0) + 12 * np.sin(x / 83 + 2.0) + 6 * np.sin(x / 37)
    tops[2] = 452 + 34 * np.sin(x / 190 + 2.6) + 14 * np.sin(x / 71 + 1.0)
    tops[3] = 585 + 55 * np.sin(x / 175 + 0.2) + 18 * np.sin(x / 63 + 2.2)
    # mid hill: high on the right, dipping into a valley at centre-left
    tops[4] = 790 + 90 * np.cos((x - 180) / 210) * -1 + 20 * np.sin(x / 70 + 0.7)
    tops[4] = 780 - 110 * smoothstep(250, 1000, x) + 85 * np.exp(-((x - 420) / 170) ** 2) + 14 * np.sin(x / 61)
    # near hill: big rounded hill rising to the left
    tops[5] = 950 + 210 * smoothstep(80, 1000, x) - 30 * np.exp(-((x - 160) / 140) ** 2) + 12 * np.sin(x / 55 + 1)
    # foreground slope
    tops[6] = 1430 - 40 * np.exp(-((x - 200) / 260) ** 2) + 60 * smoothstep(700, 1080, x) - 10 * np.sin(x / 90) - 22 * np.exp(-((x - 540) / 95) ** 2)
    return {k: v * s for k, v in tops.items()}


# road per layer: list of (x, y, width) in canvas px at scale 1
ROADS = {
    6: [(700, 1990, 118), (660, 1880, 104), (590, 1770, 88), (520, 1660, 74), (490, 1560, 62), (520, 1480, 52), (590, 1420, 44)],
    5: [(700, 1300, 36), (650, 1250, 32), (575, 1205, 29), (500, 1160, 26), (430, 1110, 23), (370, 1060, 21), (330, 1010, 19), (305, 960, 17)],
    4: [(300, 960, 13), (345, 905, 12), (430, 860, 11), (520, 820, 10), (600, 790, 9), (650, 760, 8)],
    3: [(640, 760, 6), (680, 700, 5), (705, 650, 4.5), (720, 610, 4)],
}
def smooth_poly(P, n=8):
    P = np.array(P, float)
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-1])
    return [tuple(p) for p in out]


ROADS = {k: smooth_poly([(x, y, w * (0.42 if k == 6 else 0.6)) for (x, y, w) in v]) for k, v in ROADS.items()}
BLOSSOM_POS = (395, 1100)   # base of the blossom tree trunk (layer 5)
CART_POS = (515, 1167)      # where the walker stands on the layer-5 road


def poly_dist(px, py, P):
    """distance from points to polyline and interpolated half-width"""
    best = np.full(px.shape, 1e9); hw = np.zeros(px.shape)
    for (x0, y0, w0), (x1, y1, w1) in zip(P[:-1], P[1:]):
        dx = x1 - x0; dy = y1 - y0; dd = dx * dx + dy * dy
        t = np.clip(((px - x0) * dx + (py - y0) * dy) / dd, 0, 1)
        ex = px - (x0 + t * dx); ey = py - (y0 + t * dy)
        d = np.sqrt(ex * ex + ey * ey)
        sel = d < best
        best = np.where(sel, d, best); hw = np.where(sel, 0.5 * (w0 + t * (w1 - w0)), hw)
    return best, hw


def road_strokes(P, s, rng):
    """the road as overlapping cream dabs along the polyline"""
    D = []
    pts = []
    for (x0, y0, w0), (x1, y1, w1) in zip(P[:-1], P[1:]):
        n = int(math.hypot(x1 - x0, y1 - y0) / 2.0) + 1
        for i in range(n):
            t = i / n
            pts.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0), w0 + t * (w1 - w0), math.atan2(y1 - y0, x1 - x0)))
    for (x, y, w, a) in pts[::2]:
        c = ROAD * rng.uniform(0.97, 1.02)
        D.append([x * s - w * 0.04 * s, y * s - w * 0.02 * s, 2.4 * s, w * 0.40 * s, a, *c, 0.5, rng.uniform()])
    return D


def road_lines(P, s):
    L = []
    for (x0, y0, w0), (x1, y1, w1) in zip(P[:-1], P[1:]):
        L.append([(x0 + w0 * 0.10) * s, (y0 + w0 * 0.05) * s, (x1 + w1 * 0.10) * s, (y1 + w1 * 0.05) * s, w0 * 1.06 * s, w1 * 1.06 * s, *ROAD_SH, 1.0])
    for (x0, y0, w0), (x1, y1, w1) in zip(P[:-1], P[1:]):
        L.append([(x0 - w0 * 0.04) * s, (y0 - w0 * 0.02) * s, (x1 - w1 * 0.04) * s, (y1 - w1 * 0.02) * s, w0 * 0.92 * s, w1 * 0.92 * s, *ROAD, 1.0])
    return L


def ramp(cols, v):
    cols = [hexc(c) if isinstance(c, str) else c for c in cols]
    v = np.clip(v, 0, 1) * (len(cols) - 1)
    i = np.minimum(v.astype(int), len(cols) - 2)
    f = (v - i)[..., None]
    C = np.array(cols)
    return C[i] * (1 - f) + C[i + 1] * f


def crown_dabs(cx, cy, w, h, C, rng, detail, light=(-0.62, -0.78)):
    """Fine stipple of small dabs over a shaded crown, following its shading."""
    D = []
    n = int(6 + detail * w * w * 0.11)
    r = max(w * 0.043, 0.9)
    u = rng.uniform(-1, 1, n); v = rng.uniform(-1, 1, n)
    ok = u * u + v * v < 0.95
    u = u[ok]; v = v[ok]
    d = np.sqrt(u * u + v * v)
    nz = np.sqrt(np.clip(1 - d * d, 0, 1))
    lam = (u * light[0] + v * light[1]) * 0.75 + nz * 0.45
    val = 0.30 + 0.55 * lam - 0.35 * np.clip((v - 0.35) / 0.65, 0, 1) + rng.normal(0, 0.03 + 0.045 * detail, u.size)
    cols = ramp(list(C), np.clip(val, 0, 1))
    rr = r * rng.uniform(0.7, 1.3, u.size)
    for i in range(u.size):
        D.append([cx + u[i] * w * 0.47, cy + v[i] * h * 0.48, rr[i], rr[i] * rng.uniform(0.7, 1.0), rng.uniform(0, np.pi),
                  *cols[i], 1.0, rng.uniform()])
    # a few crisp highlight touches toward the light
    nh = int(detail * w * 0.25)
    for k in range(nh):
        a = rng.uniform(0, 2 * np.pi); rd = rng.uniform(0.1, 0.6)
        uu = -0.38 + rd * math.cos(a) * 0.6; vv = -0.5 + rd * math.sin(a) * 0.45
        c = C[3] * rng.uniform(0.95, 1.08)
        rr2 = r * rng.uniform(0.5, 0.8)
        D.append([cx + uu * w * 0.47, cy + vv * h * 0.48, rr2, rr2 * 0.8, rng.uniform(0, np.pi), *c, 0.9, rng.uniform()])
    return D


def trunk_line(x, ytop, ybot, w, pal, rng, s):
    tr = hexc(pal[4]); dk = hexc(pal[0])
    L = []
    # shadow side then pale bark
    L.append([x + w * 0.35, ytop, x + w * 0.35 + rng.normal(0, 0.3 * s), ybot, w * 0.9, w * 1.0, *(dk * 0.6 + tr * 0.4), 1.0])
    L.append([x, ytop, x + rng.normal(0, 0.3 * s), ybot, w * 0.75, w * 0.9, *(tr * rng.uniform(0.9, 1.02)), 1.0])
    return L


def paint_forest(layer, k, top, s, rng, crown_w, aspect, row_f, col_f, road=None, meadow=None, detail=1.0,
                 trunk_f=0.5, depth_dark=0.0):
    """rows of rounded trees on a hill whose crest is top(x)."""
    H, W = layer.a.shape
    pal = PAL[k]
    cw = crown_w * s; ch = cw * aspect
    row_sp = ch * row_f; col_sp = cw * col_f
    rows = int((H - top.min()) / row_sp) + 3
    items = []
    for r in range(rows):
        off = (r % 2) * 0.5 * col_sp + rng.uniform(0, col_sp * 0.3)
        xs = np.arange(-col_sp + off, W + col_sp, col_sp) + rng.normal(0, col_sp * 0.12, size=int((W + 2 * col_sp - off) / col_sp) + 1)[:len(np.arange(-col_sp + off, W + col_sp, col_sp))]
        for x in xs:
            xi = int(np.clip(x, 0, W - 1))
            yb = top[xi] + ch * 0.62 + r * row_sp + rng.normal(0, row_sp * 0.1)
            if yb - ch * 1.6 > H:
                continue
            if road is not None:
                hj0 = cw * aspect
                py_ = np.array([yb, yb - hj0 * trunk_f, yb - hj0 * trunk_f - hj0 * 0.5, yb - hj0 * (trunk_f + 0.9)]) / s
                d, hw = poly_dist(np.full(4, x / s), py_, road)
                if np.any(d < hw + cw / s * 0.42):
                    continue
            if meadow is not None and meadow(x / s, yb / s):
                continue
            wj = cw * rng.uniform(0.85, 1.15)
            hj = wj * aspect * rng.uniform(0.9, 1.12)
            tl = hj * trunk_f
            cy = yb - tl - hj * 0.5
            items.append((yb, x, cy, wj, hj, tl))
    items.sort(key=lambda t: t[0])
    bigN = noise_tex((H // 8 + 1, W // 8 + 1), 14 * s + 1, 900 + k)
    bigN = ndimage.zoom(bigN, 8, order=1)
    D = []; Lz = []
    for (yb, x, cy, wj, hj, tl) in items:
        # trunk: separately drawn first so the crown overlaps its top
        tw = max(wj * 0.07, 0.7 * s)
        Lz = trunk_line(x + rng.normal(0, wj * 0.03), cy + hj * 0.3, yb, tw, pal, rng, s)
        layer.lines(Lz)
        C = np.array([hexc(c) for c in pal[:4]])
        # hill-scale light: sunlit swathes and shaded hollows
        xi = int(np.clip(x, 0, W - 1)); yi = int(np.clip(cy, 0, H - 1))
        big = bigN[yi, xi]
        depth = np.clip((yb - top[xi]) / (260 * s), 0, 1)
        litf = 1.0 + 0.10 * big - 0.10 * depth
        hv = rng.normal(0, 0.6) + 1.2 * (litf - 1.0) / 0.1
        C = C * litf * (1 + 0.05 * hv * np.array([1.0, 0.35, -1.0]))
        C = np.clip(C * rng.uniform(0.95, 1.05), 0, 1)
        layer.crown(x, cy, wj, hj, C, 2.6, rng.uniform())
        D = crown_dabs(x, cy, wj, hj, C, rng, detail)
        layer.dabs(D, bristle=0.10)
    return items


def meadow_fn_factory(road, extra=None):
    def f(x, y):
        d, hw = poly_dist(np.array([x]), np.array([y]), road)
        m = d[0] < hw[0] + 46 + 0.06 * (y - 900)
        if extra is not None:
            m = m or extra(x, y)
        return m
    return f


def paint_base(layer, k, top, s, crown_w, aspect):
    H, W = layer.a.shape
    ch = crown_w * s * aspect
    yy = np.arange(H)[:, None]
    base_mask = yy > (top[None, :] + ch * 0.55)
    interior = hexc(PAL[k][0]) * 0.85
    tex = 1 + 0.06 * noise_tex((H, W), 3 * s + 0.5, 50 + k)
    layer.fill(base_mask, interior, tex)


def paint_meadow(layer, k, top, s, rng, road, width_px, extra=None):
    H, W = layer.a.shape
    yy, xx = np.mgrid[0:H, 0:W]
    d, hw = poly_dist(xx / s, yy / s, road)
    m = (d < hw + width_px) & (yy > top[None, :] + 2 * s)
    if extra is not None:
        m |= extra(xx / s, yy / s) & (yy > top[None, :] + 2 * s)
    # soft gradient across the meadow: brighter uphill, cooler in the dips
    v = 0.50 + 0.10 * np.sin(xx / (90 * s) + yy / (140 * s)) + 0.08 * noise_tex((H, W), 12 * s, 70 + k) - 0.25 * smoothstep(0, 60 * s, yy - top[None, :] - 0) * 0 
    edge = ndimage.distance_transform_edt(m) / s
    v = v - 0.22 * np.exp(-edge / (10.0 + 0.25 * width_px))
    col = ramp(MEADOW, np.clip(v, 0, 1))
    layer.fill(m, col.astype(np.float32), 1 + 0.03 * noise_tex((H, W), 0.8, 71 + k))
    # grass texture: tiny vertical dabs
    ys, xs = np.nonzero(m[::max(int(3 * s), 1), ::max(int(3 * s), 1)])
    st = max(int(3 * s), 1)
    D = []
    for y, x in zip(ys * st, xs * st):
        if rng.uniform() < 0.55:
            c = ramp(MEADOW, np.array(np.clip(v[y, x] + rng.normal(0, 0.12), 0, 1)))
            D.append([x + rng.uniform(0, st), y + rng.uniform(0, st), 0.9 * s, 2.4 * s, math.pi / 2 + rng.normal(0, 0.25), *c, 0.8, rng.uniform()])
    layer.dabs(D, bristle=0.0)
    return m


def paint_blossom(layer, s0, rng):
    bx, by = BLOSSOM_POS
    bx *= s0; by *= s0
    s = s0 * 1.45
    trunk = hexc('#3b3326'); bark = hexc('#6d6150')
    Lz = []
    # leaning, slightly twisted trunk and limbs
    pts = [(0, 0), (-4, -30), (3, -58), (12, -82)]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        Lz.append([bx + x0 * s, by + y0 * s, bx + x1 * s, by + y1 * s, 7 * s, 5.5 * s, *trunk, 1.0])
        Lz.append([bx + x0 * s - 1.2 * s, by + y0 * s, bx + x1 * s - 1.2 * s, by + y1 * s, 2.5 * s, 2.0 * s, *bark, 1.0])
    for (x0, y0, x1, y1, w) in [(3, -58, -30, -96, 3.5), (12, -82, 40, -112, 3.0), (3, -58, 28, -78, 2.5), (-4, -30, -24, -62, 2.6)]:
        Lz.append([bx + x0 * s, by + y0 * s, bx + x1 * s, by + y1 * s, w * s, w * 0.5 * s, *trunk, 1.0])
    layer.lines(Lz)
    # crown: several rounded lobes of pale pink-white dabs
    D = []
    lobes = [(-30, -112, 46, 40), (14, -128, 52, 44), (48, -108, 40, 36), (-8, -90, 50, 30), (-52, -86, 30, 26), (30, -84, 34, 26)]
    for (lx, ly, rw, rh) in lobes:
        cx = bx + lx * s; cy = by + ly * s
        for k in range(int(420 * rw / 50)):
            while True:
                u = rng.uniform(-1, 1); v = rng.uniform(-1, 1)
                if u * u + v * v < 1:
                    break
            val = 0.55 + 0.38 * (-(u * 0.62 + v * 0.78)) + rng.normal(0, 0.1)
            if v > 0.5:
                val -= 0.2
            c = ramp(BLOSSOM, np.array(val))
            rr = rng.uniform(1.4, 2.8) * s
            D.append([cx + u * rw * s, cy + v * rh * s, rr, rr * 0.8, rng.uniform(0, np.pi), *c, 1.0, rng.uniform()])
    # keep a few gaps where limbs show through, by drawing limbs again lightly on top
    layer.dabs(D, bristle=0.06)



def sky_layer(W, H, s):
    yy = np.arange(H)[:, None] / s
    v = smoothstep(40, 470, yy)
    rgb = SKY_TOP * (1 - v[..., None]) + SKY_LOW * v[..., None]
    rgb = np.broadcast_to(rgb, (H, W, 3)).copy()
    # broad, slightly uneven wash
    wash = noise_tex((H, W), 60 * s + 1, 5)
    rgb *= (1 + 0.012 * wash)[..., None]
    # soft brightening where the morning sun sits (upper left)
    xx = np.arange(W)[None, :] / s
    glow = np.exp(-(((xx - 150) / 420) ** 2 + ((yy - 300) / 260) ** 2))
    rgb = rgb + (glow * 0.05)[..., None] * np.array([1.0, 0.95, 0.8])
    # a few long, soft horizontal cloud strokes laid in with a dry brush
    L = Layer(W, H)
    rng = np.random.default_rng(31)
    D = []
    for (y0, x0, x1, th, al) in [(125, -50, 560, 16, 0.32), (200, 420, 1140, 14, 0.26), (275, -60, 700, 12, 0.22)]:
        n = int((x1 - x0) / 3)
        for i in range(n):
            x = x0 + (x1 - x0) * i / n
            tt = i / n
            env = math.sin(math.pi * tt) ** 0.7
            y = y0 + 4 * math.sin(tt * 5 + y0)
            c = np.array([0.95, 0.95, 0.92]) * rng.uniform(0.98, 1.01)
            D.append([x * s, y * s, 4 * s, th * env * s * rng.uniform(0.8, 1.1) + 0.5, 0.0, *c, al, rng.uniform()])
    L.dabs(D, bristle=0.35)
    L.rgb = ndimage.gaussian_filter(L.rgb, (3 * s, 5 * s, 0)); L.a = ndimage.gaussian_filter(L.a, (3 * s, 5 * s))
    rgb = rgb * (1 - L.a[..., None]) + L.rgb
    return rgb.astype(np.float32)


# ------------------------------------------------------------------ build the static painting
LAYER_SPEC = {  # k: crown width, aspect, row factor, col factor, detail, trunk factor
    1: (7, 1.15, 0.55, 0.62, 0.15, 0.35),
    2: (10, 1.2, 0.55, 0.62, 0.25, 0.4),
    3: (16, 1.25, 0.52, 0.62, 0.45, 0.45),
    4: (26, 1.3, 0.50, 0.64, 0.7, 0.5),
    5: (40, 1.45, 0.46, 0.66, 0.95, 0.5),
    6: (76, 1.48, 0.44, 0.68, 1.0, 0.5),
}


def blossom_meadow(x, y):
    bx, by = BLOSSOM_POS
    return ((x - bx + 5) / 105) ** 2 + ((y - by + 2) / 42) ** 2 < 1.0


def build_static(s):
    fn = os.path.join(WORK, f'static_{s:.3f}.npz')
    if os.path.exists(fn):
        z = np.load(fn)
        return z['sky'], [(z[f'rgb{k}'], z[f'a{k}']) for k in range(1, 7)]
    W = int(round(1080 * s)); H = int(round(1920 * s))
    tops = contours(W, s)
    sky = sky_layer(W, H, s)
    layers = []
    for k in range(1, 7):
        t0 = time.time()
        rng = np.random.default_rng(100 + k)
        L = Layer(W, H)
        cw, asp, rf, cf, det, tf = LAYER_SPEC[k]
        road = ROADS.get(k)
        mfn = None
        paint_base(L, k, tops[k], s, cw, asp)
        if road is not None:
            mw = cw * 0.56
            if k == 5:
                paint_meadow(L, k, tops[k], s, rng, road, mw, extra=blossom_meadow)
                mfn = blossom_meadow
            else:
                paint_meadow(L, k, tops[k], s, rng, road, mw)
        if road is not None:
            # road only on this hill's visible face
            Lr = Layer(W, H)
            Lr.lines(road_lines(road, s))
            Lr.dabs(road_strokes(road, s, rng), bristle=0.06)
            yy = np.arange(H)[:, None]
            vis = (yy > tops[k][None, :] + 2 * s).astype(np.float32)
            L.rgb = L.rgb * (1 - (Lr.a * vis)[..., None]) + Lr.rgb * vis[..., None]
            L.a = L.a * (1 - Lr.a * vis) + Lr.a * vis
        paint_forest(L, k, tops[k], s, rng, cw, asp, rf, cf, road=road, meadow=mfn, detail=det, trunk_f=tf)
        if k == 5:
            paint_blossom(L, s, rng)
        if k <= 2:
            # aerial softness for the farthest ranges
            sg = (0.9 if k == 1 else 0.6) * s
            L.rgb = ndimage.gaussian_filter(L.rgb, (sg, sg, 0)); L.a = ndimage.gaussian_filter(L.a, sg)
        layers.append((L.rgb, L.a))
        print('layer', k, time.time() - t0, flush=True)
    np.savez_compressed(fn, sky=sky, **{f'rgb{k}': layers[k - 1][0] for k in range(1, 7)},
                        **{f'a{k}': layers[k - 1][1] for k in range(1, 7)})
    return sky, layers


# ------------------------------------------------------------------ moving things
class Movers:
    def __init__(self, W, H, s):
        self.W, self.H, self.s = W, H, s
        self.tops = contours(W, s)
        # mist textures: long horizontal streaks
        self.mtex = []
        for k in range(6):
            sh = (H // 4, W // 2)
            a = np.zeros(sh, np.float32); amp = 1.0
            for o in range(4):
                a += amp * noise_tex(sh, (3.0 * s / 2 ** o + 0.4, 30.0 * s / 2 ** o + 0.8), 200 + 10 * k + o); amp *= 0.5
            a /= a.std()
            self.mtex.append(ndimage.zoom(a, (H / sh[0], 2 * W / sh[1]), order=1)[:H, :2 * W])
        rng = np.random.default_rng(7)
        n = 16
        self.pet = dict(sx=rng.uniform(-80, 80, n), sy=rng.uniform(-175, -120, n), dx=rng.uniform(50, 130, n),
                        dy=rng.uniform(130, 185, n), amp=rng.uniform(4, 10, n), nw=rng.integers(1, 3, n),
                        q=rng.uniform(0, 1, n), p=(np.arange(n) / n + rng.uniform(0, 0.05, n)) % 1.0,
                        c=rng.uniform(0, 1, n))
        nb = 7
        self.birds = dict(ox=rng.normal(0, 22, nb), oy=rng.normal(0, 10, nb), ph=rng.uniform(0, 1, nb),
                          sz=rng.uniform(0.85, 1.15, nb))

    def mist(self, k, t):
        """alpha of the valley mist that pools at the foot of hill k (above hill k+1's crest)"""
        H, W, s = self.H, self.W, self.s
        spec = {1: (18, 30, 0.85, 26), 2: (24, 40, 0.85, 30), 3: (36, 60, 0.9, 38), 4: (50, 80, 0.75, 44), 5: (40, 70, 0.55, 54)}
        if k not in spec:
            return None
        lift, th, stg, v = spec[k]
        tex = self.mtex[k]
        def samp(off):
            o = int(round(off * s)) % (2 * W)
            return np.roll(tex, o, axis=1)[:, :W]
        a = (1 - t) * samp(v * t) + t * samp(v * (t - 1))
        yy = np.arange(H)[:, None]
        base = self.tops[k + 1][None, :] if k + 1 in self.tops else np.full((1, W), H)
        cy = base - lift * s
        prof = np.exp(-np.maximum(cy - yy, 0) ** 2 / (th * s) ** 2) * (yy < base + 30 * s)
        al = np.clip(prof * (0.55 + 0.45 * smoothstep(-1.2, 1.2, a)) * stg, 0, 0.95)
        return al.astype(np.float32)

    def petals(self, L, t):
        s = self.s; P = self.pet
        bx, by = BLOSSOM_POS
        D = []
        for i in range(len(P['sx'])):
            u = (t + P['p'][i]) % 1.0
            x = bx + P['sx'][i] + u * P['dx'][i] + P['amp'][i] * math.sin(2 * math.pi * (u * P['nw'][i] + P['q'][i]))
            y = by + P['sy'][i] + u * P['dy'][i]
            al = float(smoothstep(0.0, 0.12, u) * smoothstep(1.0, 0.8, u))
            c = ramp(BLOSSOM[1:], np.array(0.4 + 0.6 * P['c'][i]))
            ang = 2 * math.pi * (u * 2 + P['q'][i])
            D.append([x * s, y * s, 1.9 * s, 1.1 * s, ang, *c, al, P['c'][i]])
        L.dabs(D, bristle=0.0)

    def birds_draw(self, L, t):
        s = self.s; B = self.birds
        # the flock enters at the upper left and recedes toward the far valley
        u = t
        ease = u
        x0, y0 = -80, 520; x1, y1 = 760, 655
        cx = x0 + (x1 - x0) * (1 - (1 - ease) ** 1.6)
        cy = y0 + (y1 - y0) * (1 - (1 - ease) ** 1.6) + 6 * math.sin(2 * math.pi * u)
        sc = 1.0 - 0.7 * (1 - (1 - ease) ** 1.6)
        fade = float(smoothstep(1.0, 0.72, u))
        col = hexc('#2b3a44')
        Lz = []
        for i in range(len(B['ox'])):
            bx = (cx + B['ox'][i] * sc) * s; by = (cy + B['oy'][i] * sc) * s
            f = math.sin(2 * math.pi * (5 * t + B['ph'][i]))
            span = 7.0 * sc * B['sz'][i] * s
            lift = f * 3.2 * sc * s
            w = max(1.3 * sc * s, 0.8)
            Lz.append([bx, by, bx - span, by - lift - 1.0 * sc * s, w, w * 0.5, *col, fade])
            Lz.append([bx, by, bx + span * 0.95, by - lift - 1.2 * sc * s, w, w * 0.5, *col, fade])
        L.lines(Lz)

    def carter(self, L, t):
        s0 = self.s; s = self.s * 1.3
        ph = 2 * math.pi * t
        dark = hexc('#22262e'); coat = hexc('#2f3b4a'); hat = hexc('#d9c9a3'); skin = hexc('#c99a7a')
        wood = hexc('#4a3426'); red = CART; redsh = CART * 0.62
        # walker stands on the road; the cart follows behind (down-right along the road)
        wx0, wy0 = CART_POS
        dx, dy = 0.857, 0.514
        tilt = -0.30  # cart body follows the road's climb a little
        ct, st_ = math.cos(tilt), math.sin(tilt)
        bob = 0.5 * abs(math.sin(ph * 2)) * s
        cx = (wx0 + dx * 29) * s0; cy = (wy0 + dy * 29) * s0
        def T(lx, ly):
            return cx + (lx * ct - ly * st_) * s, cy + (lx * st_ + ly * ct) * s
        D1 = []; D2 = []; D3 = []; Lz = []
        x, y = T(1, 1.2)
        D1.append([x, y, 15 * s, 2.6 * s, tilt, *(ROAD_SH * 0.85), 0.75, 0.3])
        x, y = T(0, -10.5); D2.append([x, y, 12 * s, 5.2 * s, tilt, *redsh, 1.0, 0.1])
        x, y = T(0, -12); D2.append([x, y, 11.5 * s, 4.0 * s, tilt, *red, 1.0, 0.2])
        x, y = T(-2, -14.8); D2.append([x, y, 7.5 * s, 1.9 * s, tilt, *(np.minimum(red * 1.2, 1)), 1.0, 0.25])
        x, y = T(1, -16.8); D2.append([x, y, 4.6 * s, 3.0 * s, tilt + 0.1, *hexc('#cdbb93'), 1.0, 0.4])
        x, y = T(5.5, -16.0); D2.append([x, y, 3.8 * s, 2.6 * s, tilt - 0.2, *hexc('#b9a47c'), 1.0, 0.5])
        wx, wy = T(-1, -5.5); wr = 5.4 * s
        D3.append([wx, wy, wr, wr, 0, *wood, 1.0, 0.6])
        D3.append([wx, wy, wr * 0.6, wr * 0.6, 0, *(red * 0.8), 1.0, 0.7])
        # walker
        fx = wx0 * s0; fy = wy0 * s0
        hx, hy = fx + 4.0 * s, fy - 13.5 * s - bob
        sx_, sy_ = T(-10, -9)
        Lz.append([sx_, sy_, hx, hy, 1.4 * s, 1.2 * s, *wood, 1.0])  # shaft
        for k in range(3):
            a = -ph + k * math.pi / 3
            Lz.append([wx - math.cos(a) * wr * 0.8, wy - math.sin(a) * wr * 0.8, wx + math.cos(a) * wr * 0.8,
                       wy + math.sin(a) * wr * 0.8, 0.9 * s, 0.9 * s, *wood, 1.0])
        step = math.sin(ph * 2)
        legs = []
        for sgn, colr in ((1, dark * 0.75), (-1, dark)):
            legs.append([fx, fy - 9 * s - bob, fx - sgn * step * 3.0 * s, fy - 0.4 * s, 2.0 * s, 1.7 * s, *colr, 1.0])
        body = [[fx, fy - 14 * s - bob, 3.5 * s, 6.4 * s, 0.05, *coat, 1.0, 0.8],
                [fx + 0.2 * s, fy - 22.2 * s - bob, 2.1 * s, 2.3 * s, 0, *skin, 1.0, 0.9],
                [fx + 0.2 * s, fy - 23.8 * s - bob, 4.5 * s, 1.25 * s, 0, *hat, 1.0, 0.95],
                [fx + 0.2 * s, fy - 25.1 * s - bob, 2.2 * s, 1.5 * s, 0, *(hat * 0.95), 1.0, 0.97]]
        arm = [[fx + 0.8 * s, fy - 16.5 * s - bob, hx, hy, 1.5 * s, 1.3 * s, *coat, 1.0]]
        L.dabs(D1, bristle=0.0)
        L.dabs(D2, bristle=0.05)
        L.dabs(D3, bristle=0.0)
        L.lines(Lz)
        L.lines(legs)
        L.dabs(body, bristle=0.0)
        L.lines(arm)


class Painting:
    def __init__(self, s=1.0):
        self.s = s
        self.W = int(round(1080 * s)); self.H = int(round(1920 * s))
        self.sky, self.layers = build_static(s)
        self.mov = Movers(self.W, self.H, s)
        H, W = self.H, self.W
        # paper / gouache surface: fine tooth, slight chalky unevenness (locked to the page)
        tooth = noise_tex((H, W), 0.7, 901) * 0.6 + noise_tex((H, W), 2.0 * s + 0.3, 902) * 0.4
        blot = noise_tex((H, W), 50 * s + 1, 903)
        self.paper = (1 + 0.010 * tooth + 0.008 * blot).astype(np.float32)

    def frame(self, t):
        img = self.sky.copy()
        for k in range(1, 7):
            rgb, a = self.layers[k - 1]
            img = over(img, rgb, a)
            if k == 2:
                L = Layer(self.W, self.H)
                self.mov.birds_draw(L, t)
                img = over(img, L.rgb, L.a)
            if k == 5:
                L = Layer(self.W, self.H)
                self.mov.carter(L, t)
                self.mov.petals(L, t)
                img = over(img, L.rgb, L.a)
            ma = self.mov.mist(k, t)
            if ma is not None:
                img = img * (1 - ma[..., None]) + MIST[None, None, :] * ma[..., None]
        img = img * self.paper[..., None]
        return np.clip(img, 0, 1)


def save(arr, fn):
    Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8)).save(fn)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        s = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
        t = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
        t0 = time.time()
        P = Painting(s)
        print('init', time.time() - t0, flush=True)
        t1 = time.time()
        img = P.frame(t)
        print('frame', time.time() - t1, flush=True)
        save(img, os.path.join(WORK, f'still_{s:.2f}.png'))
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        step = int(sys.argv[4]) if len(sys.argv) > 4 else 1
        P = Painting(1.0)
        os.makedirs(os.path.join(WORK, 'frames'), exist_ok=True)
        for i in range(a, b, step):
            t0 = time.time()
            save(P.frame(i / NF), os.path.join(WORK, 'frames', f'f{i:03d}.png'))
            print('frame', i, time.time() - t0, flush=True)
