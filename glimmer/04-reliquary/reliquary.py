"""04-reliquary: a cabinet of curiosities on black velvet, drawn entirely by code.

2D procedural painting in numpy: every specimen is a height field + material masks
evaluated on its own pixel grid, lit with a small studio environment (softbox key,
cool rim, top strip) and a thin-film iridescence palette.  A glitter layer is
sampled from the gloss/specular map and drawn with a bank of star-filter kernels.

Usage:  python reliquary.py still N out.png      (single drawing N of 60)
        python reliquary.py frames A B outdir    (drawings A..B-1)
"""
import math
import sys
import os
import time
import numpy as np
from scipy import ndimage
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree
from PIL import Image

f32 = np.float32
W, H = 1080, 1350
TAU = 2 * math.pi
NDRAW = 60
CX, CY = 540.0, 660.0           # centre of the reliquary (geode / hummingbird)


# ----------------------------------------------------------------------------- utils
def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def nrm3(x, y, z):
    l = math.sqrt(x * x + y * y + z * z)
    return (x / l, y / l, z / l)


def make_tex(n, beta, seed):
    rng = np.random.default_rng(seed)
    F = np.fft.fft2(rng.standard_normal((n, n)))
    fx = np.fft.fftfreq(n)[:, None]
    fy = np.fft.fftfreq(n)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    t = np.real(np.fft.ifft2(F * f ** (-beta)))
    t = (t - t.mean()) / t.std()
    return t.astype(f32)


TEX_S = make_tex(512, 1.6, 1)   # smooth
TEX_M = make_tex(512, 1.1, 2)   # medium
TEX_F = make_tex(512, 0.5, 3)   # fine (almost white)


def samp(tex, x, y):
    n = tex.shape[0]
    x0 = np.floor(x)
    y0 = np.floor(y)
    fx = (x - x0).astype(f32)
    fy = (y - y0).astype(f32)
    x0 = x0.astype(np.int64) % n
    y0 = y0.astype(np.int64) % n
    x1 = (x0 + 1) % n
    y1 = (y0 + 1) % n
    a = tex[y0, x0] * (1 - fx) + tex[y0, x1] * fx
    b = tex[y1, x0] * (1 - fx) + tex[y1, x1] * fx
    return a * (1 - fy) + b * fy


# thin-film interference palette (periodic in t)
FS = np.array([0.00, 0.12, 0.25, 0.37, 0.47, 0.57, 0.67, 0.78, 0.89, 1.00])
FC = np.array([
    (0.06, 0.20, 1.00),   # sapphire
    (0.00, 0.70, 1.00),   # cyan
    (0.02, 0.90, 0.38),   # emerald
    (0.60, 0.95, 0.08),   # lime gold
    (1.00, 0.70, 0.04),   # gold
    (1.00, 0.30, 0.04),   # copper
    (0.95, 0.03, 0.18),   # ruby
    (0.85, 0.04, 0.70),   # magenta
    (0.42, 0.08, 1.00),   # violet
    (0.06, 0.20, 1.00),
], dtype=f32)


def film(t):
    t = np.mod(t, 1.0)
    out = np.empty(np.shape(t) + (3,), f32)
    for c in range(3):
        out[..., c] = np.interp(t, FS, FC[:, c])
    return out


def lum(c):
    return 0.3 * c[..., 0] + 0.55 * c[..., 1] + 0.15 * c[..., 2]


LK = nrm3(-0.45, -0.62, 0.66)   # softbox key, upper left
LR = nrm3(0.78, 0.30, 0.55)     # cool rim, right
LT = nrm3(0.15, -0.88, 0.45)    # strip light, top
RIMC = np.array([0.55, 0.75, 1.0], f32)
TOPC = np.array([1.0, 0.9, 0.8], f32)


def normals(Hpx):
    gy, gx = np.gradient(Hpx.astype(f32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


def shade(nx, ny, nz, alb, gloss=1.0, rough=0.12, spec_tint=None, amb=0.05, diffk=1.0, metal=0.0):
    """Studio lighting.  Returns rgb, glitter weight."""
    d1 = np.clip(nx * LK[0] + ny * LK[1] + nz * LK[2], 0, 1)
    d2 = np.clip(nx * LR[0] + ny * LR[1] + nz * LR[2], 0, 1)
    diff = (amb + diffk * (0.85 * d1 ** 1.2 + 0.18 * d2)) * (1 - 0.55 * np.asarray(metal, f32))
    rx, ry, rz = 2 * nz * nx, 2 * nz * ny, 2 * nz * nz - 1
    k = rx * LK[0] + ry * LK[1] + rz * LK[2]
    r = rx * LR[0] + ry * LR[1] + rz * LR[2]
    tp = rx * LT[0] + ry * LT[1] + rz * LT[2]
    key = sstep(1 - 1.6 * rough, 1 - 0.25 * rough, k) * 0.9 + sstep(1 - 0.25 * rough, 1 - 0.03 * rough, k) * 1.6
    rim = sstep(1 - 1.4 * rough, 1 - 0.3 * rough, r)
    top = sstep(1 - 1.0 * rough, 1 - 0.2 * rough, tp)
    fres = 0.25 + 0.75 * (1 - nz) ** 3
    if spec_tint is None:
        spec_tint = np.ones(3, f32)
    metal = np.asarray(metal, f32)
    if metal.ndim:
        metal = metal[..., None]
    st = (0.45 + 0.55 * spec_tint) * (1 - metal) + metal * 1.35 * spec_tint
    diff = diff * 1.0
    rgb = alb * diff[..., None]
    rgb += (gloss * key)[..., None] * st
    rgb += (gloss * rim * fres * 0.7)[..., None] * RIMC * st
    rgb += (gloss * top * 0.45)[..., None] * TOPC * st
    glit = gloss * (key + 0.5 * rim * fres + 0.4 * top) + 0.25 * lum(alb) * diff
    return rgb, glit


def seg_d(px, py, ax, ay, bx, by):
    pax = px - ax
    pay = py - ay
    bax = bx - ax
    bay = by - ay
    h = np.clip((pax * bax + pay * bay) / (bax * bax + bay * bay + 1e-9), 0, 1)
    return np.hypot(pax - bax * h, pay - bay * h), h


def poly_d(px, py, pts, w0, w1):
    """tapered polyline: returns signed-ish distance (dist - width) and along param."""
    best = np.full(px.shape, 1e9, f32)
    n = len(pts) - 1
    for i in range(n):
        d, h = seg_d(px, py, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
        s = (i + h) / n
        dd = d - (w0 + (w1 - w0) * s)
        best = np.minimum(best, dd)
    return best


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


# ----------------------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, jx, jy):
        self.rgb = np.zeros((H, W, 3), f32)
        self.glit = np.zeros((H, W), f32)
        self.cov = np.zeros((H, W), f32)
        self.jx = jx
        self.jy = jy

    def grid(self, cx, cy, rx, ry=None, jitter=1.0):
        if ry is None:
            ry = rx
        x0 = max(int(cx - rx) - 1, 0)
        x1 = min(int(cx + rx) + 2, W)
        y0 = max(int(cy - ry) - 1, 0)
        y1 = min(int(cy + ry) + 2, H)
        if x1 <= x0 or y1 <= y0:
            return None
        X, Y = np.meshgrid(np.arange(x0, x1, dtype=f32), np.arange(y0, y1, dtype=f32))
        X = X + jitter * self.jx[y0:y1, x0:x1] - cx
        Y = Y + jitter * self.jy[y0:y1, x0:x1] - cy
        return x0, y0, X, Y

    def shadow(self, x0, y0, a, dx, dy, sg, st):
        h, w = a.shape
        pad = int(3 * sg) + 2
        A = np.zeros((h + 2 * pad, w + 2 * pad), f32)
        A[pad:pad + h, pad:pad + w] = a
        A = ndimage.gaussian_filter(A, sg)
        sx0 = x0 - pad + int(round(dx))
        sy0 = y0 - pad + int(round(dy))
        cx0, cy0 = max(sx0, 0), max(sy0, 0)
        cx1, cy1 = min(sx0 + A.shape[1], W), min(sy0 + A.shape[0], H)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        sub = A[cy0 - sy0:cy1 - sy0, cx0 - sx0:cx1 - sx0]
        self.rgb[cy0:cy1, cx0:cx1] *= (1 - st * np.clip(sub, 0, 1))[..., None]
        self.glit[cy0:cy1, cx0:cx1] *= (1 - st * np.clip(sub, 0, 1))

    def put(self, x0, y0, rgb, a, g, shadow=(6, 8, 4.0, 0.8)):
        h, w = a.shape
        a = np.clip(a, 0, 1).astype(f32)
        if shadow is not None:
            self.shadow(x0, y0, a, *shadow)
        r = self.rgb[y0:y0 + h, x0:x0 + w]
        r *= (1 - a)[..., None]
        r += rgb * a[..., None]
        gg = self.glit[y0:y0 + h, x0:x0 + w]
        gg *= (1 - a)
        gg += g * a
        c = self.cov[y0:y0 + h, x0:x0 + w]
        c += a * (1 - c)


# ----------------------------------------------------------------------------- beetle
def beetle(cv, cx, cy, ang, L, t0, kind=0, gait=0.0, twitch=0.0, lift=0.0, hue=0.0, seed=0):
    sc = L * (1 + 0.07 * lift)
    g = cv.grid(cx, cy, 0.8 * sc)
    if g is None:
        return None
    x0, y0, DX, DY = g
    ca, sa = math.cos(ang), math.sin(ang)
    v = -(DX * ca + DY * sa) / sc        # + toward tail
    u = (-DX * sa + DY * ca) / sc
    au = np.abs(u)
    wide = 0.205 if kind == 0 else 0.235
    s = (v + 0.1) / 0.6
    s_c = np.clip(s, 0, 1)
    we = wide * np.clip(1 - s_c ** 2.3, 0, 1) ** 0.55 * np.clip((s + 0.03) / 0.09, 0, 1) ** 0.4
    d_el = au - we
    d_el = np.maximum(d_el, np.maximum(-0.03 - s, (s - 1) * 0.6))
    vy = v + 0.2
    wp = (0.135 + 0.06 * np.clip((vy + 0.1) / 0.2, 0, 1)) * (wide / 0.205)
    q = (au / wp) ** 4 + (np.abs(vy) / 0.095) ** 4
    d_pr = (q ** 0.25 - 1) * 0.095
    hq = (u / 0.08) ** 2 + ((v + 0.35) / 0.065) ** 2
    d_hd = (np.sqrt(hq) - 1) * 0.065
    d_body = np.minimum(np.minimum(d_el, d_pr), d_hd)

    # legs (tripod gait) + antennae
    d_leg = np.full(u.shape, 1e9, f32)
    legspec = [(-0.17, 0.09, -35, -75, -100, 0.15, 0.17, 0.08),
               (0.00, 0.11, 15, 45, 65, 0.15, 0.17, 0.08),
               (0.12, 0.12, 42, 72, 88, 0.18, 0.22, 0.09)]
    for sg in (-1, 1):
        for li, (av, au0, a1, a2, a3, l1, l2, l3) in enumerate(legspec):
            ph = 0 if ((li % 2 == 0) == (sg > 0)) else math.pi
            sw = math.radians(13) * math.sin(TAU * gait + ph) if gait is not None else 0
            pts = [(sg * au0, av)]
            for aa, ll in ((a1, l1), (a2, l2), (a3, l3)):
                th = math.radians(aa) + sw
                px, py = pts[-1]
                pts.append((px + sg * ll * math.cos(th), py + ll * math.sin(th)))
            d_leg = np.minimum(d_leg, poly_d(u, v, pts, 0.026, 0.010))
        tw = math.radians(12) * twitch * sg
        pts = [(sg * 0.035, -0.40)]
        for aa, ll in ((-70, 0.08), (-55, 0.08), (-40, 0.07), (-30, 0.05)):
            th = math.radians(aa) + tw
            px, py = pts[-1]
            pts.append((px + sg * ll * math.cos(th), py + ll * math.sin(th)))
        d_leg = np.minimum(d_leg, poly_d(u, v, pts, 0.010, 0.007))

    # heights
    m = au / np.maximum(we, 1e-3)
    nse = samp(TEX_F, u * 180 + seed * 37, v * 180)
    Hel = 0.09 * np.sqrt(np.clip(1 - m * m, 0, 1)) * (1 - 0.3 * s_c) + 0.02
    Hel += 0.0035 * np.cos(TAU * 5 * m) * (m < 1)
    Hel -= 0.012 * np.exp(-(u / 0.012) ** 2)
    Hel += 0.0015 * nse
    Hpr = 0.07 * np.sqrt(np.clip(1 - q, 0, 1)) + 0.018 - 0.006 * np.exp(-(u / 0.015) ** 2) + 0.001 * nse
    Hhd = 0.05 * np.sqrt(np.clip(1 - hq, 0, 1)) + 0.012
    part = np.where(d_el <= np.minimum(d_pr, d_hd), 0, np.where(d_pr <= d_hd, 1, 2))
    Hb = np.where(part == 0, Hel, np.where(part == 1, Hpr, Hhd))
    on_body = d_body < d_leg + 0.004
    Hleg = np.sqrt(np.clip(0.0004 - np.minimum(d_leg + 0.02, 0.02) ** 2, 0, None)) * 1.2
    Ht = np.where(on_body, Hb, Hleg)
    nx, ny, nz = normals(Ht * sc)

    t = t0 + hue + 0.28 * (1 - nz) + 0.04 * samp(TEX_S, u * 6 + seed * 13, v * 6)
    if kind == 0:   # Chrysochroa: two longitudinal stripes + coloured pronotum
        t = t + 0.42 * sstep(0.38, 0.45, m) * (1 - sstep(0.60, 0.67, m)) * (part == 0)
        t = t + 0.40 * (part == 1) * sstep(0.5, 0.8, au / wp)
    else:           # spotted
        spots = sstep(0.9, 1.25, samp(TEX_M, u * 12 + seed * 7, v * 12))
        t = t + 0.40 * spots * (part == 0) + 0.10 * (part == 1)
    alb = film(t)
    edge_ao = 0.35 + 0.65 * sstep(0.0, 0.03, -d_body)
    alb *= (edge_ao * 0.85)[..., None]
    legc = film(t0 + 0.1 + 0.3 * (1 - nz)) * 0.07
    alb = np.where(on_body[..., None], alb, legc)
    # eyes
    eye = np.minimum(np.hypot(u - 0.07, v + 0.37), np.hypot(u + 0.07, v + 0.37)) < 0.028
    alb = np.where(eye[..., None], np.array([0.02, 0.02, 0.03], f32), alb)
    gl = np.where(on_body, 1.0, 0.6)
    rgb, glit = shade(nx, ny, nz, alb, gloss=gl, rough=0.10, spec_tint=film(t + 0.08), metal=0.75 * on_body, amb=0.12)
    d = np.minimum(d_body, d_leg)
    a = np.clip(0.5 - d * sc, 0, 1)
    cv.put(x0, y0, rgb, a, glit * 1.2, shadow=(5 + 9 * lift, 7 + 12 * lift, 3.0 + 4 * lift, 0.85 - 0.3 * lift))
    # pin anchor (right elytron, near shoulder)
    pu, pv = 0.075, 0.05
    return (cx + (-pv * ca - pu * sa) * sc, cy + (-pv * sa + pu * ca) * sc)


# ----------------------------------------------------------------------------- butterfly
def _spl(pts):
    a = np.array(pts, float)
    return CubicSpline(a[:, 0], a[:, 1]), a[0, 0], a[-1, 0]


WING = {
    'morpho': dict(
        fw=_spl([(-25, 0.04), (-14, 0.30), (0, 0.45), (14, 0.62), (27, 0.80), (37, 0.92), (45, 0.92),
                 (53, 0.80), (64, 0.55), (77, 0.32), (90, 0.17), (100, 0.06)]),
        hw=_spl([(-122, 0.04), (-112, 0.22), (-98, 0.45), (-82, 0.60), (-64, 0.68), (-46, 0.68),
                 (-30, 0.60), (-17, 0.46), (-7, 0.26), (-1, 0.06)]),
    ),
    'sunset': dict(
        fw=_spl([(-25, 0.04), (-14, 0.28), (0, 0.42), (14, 0.60), (27, 0.80), (36, 0.93), (43, 0.93),
                 (50, 0.78), (62, 0.52), (76, 0.30), (90, 0.16), (100, 0.06)]),
        hw=_spl([(-122, 0.04), (-112, 0.22), (-100, 0.45), (-88, 0.62), (-80, 0.86), (-75, 0.88),
                 (-70, 0.70), (-58, 0.70), (-50, 0.78), (-46, 0.79), (-40, 0.64), (-26, 0.56),
                 (-14, 0.44), (-6, 0.24), (-1, 0.06)]),
    ),
}


def _wingR(spl, phi):
    f, lo, hi = spl
    inside = (phi > lo) & (phi < hi)
    R = f(np.clip(phi, lo, hi)).astype(f32)
    return np.where(inside, np.maximum(R, 0), -1.0)


def butterfly(cv, cx, cy, ang, S, kind, fold, t0, lift=0.0, hue=0.0, seed=0):
    """fold: 1 = flat open, ->0 closed (cosine of wing elevation)."""
    S = S * (1 + 0.06 * lift)
    g = cv.grid(cx, cy, 1.05 * S)
    if g is None:
        return None
    x0, y0, DX, DY = g
    ca, sa = math.cos(ang), math.sin(ang)
    x = (DX * ca + DY * sa) / S
    y = (-DX * sa + DY * ca) / S
    c = max(fold, 0.08)
    elev = math.acos(min(1.0, c))
    xs = np.abs(x)
    side = np.sign(x)
    xu = xs / c
    wd = WING[kind]
    # forewing
    fx, fy = xu - 0.03, -(y + 0.10)
    rf = np.hypot(fx, fy)
    phf = np.degrees(np.arctan2(fy, fx))
    Rf = _wingR(wd['fw'], phf)
    Rf = Rf * (1 + 0.018 * np.cos(np.radians(phf) * 30))
    hx, hy = xu - 0.03, -(y + 0.02)
    rh = np.hypot(hx, hy)
    phh = np.degrees(np.arctan2(hy, hx))
    Rh = _wingR(wd['hw'], phh)
    Rh = Rh * (1 + 0.025 * np.abs(np.cos(np.radians(phh) * 14)))
    df = (rf - Rf) * S * c
    dh = (rh - Rh) * S * c
    onf = df < dh + 0.0  # forewing on top where both
    onf = onf | (df < 0)
    rho = np.where(onf, rf / np.maximum(Rf, 1e-3), rh / np.maximum(Rh, 1e-3))
    phi = np.where(onf, phf, phh)
    r = np.where(onf, rf, rh)
    # veins
    if True:
        lo, hi, nv = (-18, 92, 10)
        vphi = np.where(onf, (phf - lo) / ((hi - lo) / nv), (phh + 116) / (106 / 9))
        dv = np.abs(vphi - np.round(vphi)) * np.where(onf, (hi - lo) / nv, 106 / 9)
        dvp = np.radians(dv) * r * S * c
        vein = np.exp(-(dvp / 0.8) ** 2) * sstep(0.14, 0.3, rho)
        cellv = np.exp(-(((rho - 0.36) * np.where(onf, Rf, Rh) * S) / 0.9) ** 2) * (vphi > 2) * (vphi < 7)
        vein = np.maximum(vein, cellv * 0.8)
        midv = 0.5 + 0.5 * np.cos(TAU * vphi)        # 1 on veins, 0 between
    sn = samp(TEX_F, x * S * 0.9 + seed * 50, y * S * 0.9)       # scale texture
    sm = samp(TEX_S, x * 3 + seed * 9, y * 3)
    tilt = 1 - c
    wing_ny = -0.12 * (y + 0.05)
    nxw = -side * math.sin(elev) + 0.05 * sm
    nyw = wing_ny + 0.05 * samp(TEX_S, x * 3 + 40, y * 3)
    nzw = np.sqrt(np.clip(1 - nxw ** 2 - nyw ** 2, 0.05, 1))
    if kind == 'morpho':
        t = t0 + hue + 0.06 * rho + 0.10 * tilt + 0.04 * sm + 0.03 * (x * side)
        base = film(t)
        bright = 1.05 * (1 - sstep(0.78, 0.86, rho))
        bright = bright * (0.55 + 0.45 * sstep(0.05, 0.25, rho))
        costa = sstep(70, 88, phi) * onf * sstep(0.2, 0.4, rho)
        bright = bright * (1 - 0.85 * costa)
        spots = (np.exp(-((rho - 0.905) / 0.03) ** 2) * sstep(0.45, 0.9, 1 - midv)) * (rho < 1)
        spots += 0.6 * np.exp(-((rho - 0.70) / 0.035) ** 2) * sstep(0.6, 0.95, 1 - midv) * onf * sstep(20, 40, phi)
        alb = base * bright[..., None] + spots[..., None] * np.array([0.9, 0.95, 1.0], f32)
        alb += (1 - bright)[..., None] * np.array([0.02, 0.015, 0.03], f32)
        glossw = 0.55 * bright + 0.3 * spots
    else:  # sunset moth: black with iridescent bars, hindwing ruby/gold field, white fringe
        bb = r + 0.015 * np.sin(np.radians(phi) * 5)
        bars = sstep(0.35, 0.8, np.sin(TAU * (bb * 13.0))) * sstep(0.12, 0.2, r)
        t = t0 + hue + 0.06 * r + 0.10 * tilt + 0.04 * sm
        inner = np.where(onf, 1.0 - sstep(0.80, 0.86, rho), 1.0 - sstep(0.34, 0.40, r))
        green = film(t) * (bars * inner)[..., None]
        fieldm = (~onf) * sstep(0.34, 0.40, r) * (1 - sstep(0.84, 0.9, rho))
        stripes = 0.25 + 0.75 * sstep(-0.6, 0.2, np.sin(TAU * (r * 16 + 0.02 * np.sin(np.radians(phi) * 9))))
        field = film(t + 0.36 + 0.25 * (r - 0.4) + 0.1 * sm) * (fieldm * stripes)[..., None] * 1.1
        fringe = sstep(0.92, 0.97, rho) * sstep(0.25, 0.7, 1 - midv) * (rho < 1.02)
        alb = green * 0.7 + field * 0.85
        alb += fringe[..., None] * np.array([0.85, 0.85, 0.8], f32)
        alb += np.array([0.012, 0.01, 0.014], f32)
        glossw = 0.6 * (bars * inner + fieldm * stripes) + 0.4 * fringe
    alb *= (0.8 + 0.4 * np.clip(sn, -1, 1))[..., None] * 1.0
    alb *= (1 - 0.85 * vein)[..., None]
    # root hair
    alb *= (0.35 + 0.65 * sstep(0.04, 0.22, rho))[..., None]
    gl = glossw * (1 - vein)
    rgb, glit = shade(nxw, nyw, nzw, alb, gloss=0.0, diffk=1.1, amb=0.25)
    # structural sheen
    hx_, hy_, hz_ = nrm3(LK[0], LK[1], LK[2] + 1)
    sheen = np.clip(nxw * hx_ + nyw * hy_ + nzw * hz_, 0, 1) ** 12
    rgb += (gl * sheen * 1.4)[..., None] * film(t + 0.06)
    rgb += (gl * (0.15 + 0.25 * np.clip(sn, 0, 2)) * 0.25)[..., None] * film(t + 0.1)
    glit = gl * (0.25 + sheen * 1.5) * (0.6 + 0.6 * np.clip(sn, 0, 2))
    dwing = np.minimum(df, dh)
    aw = np.clip(0.5 - dwing, 0, 1)

    # body
    d_th = (np.hypot(x / 0.052, (y + 0.07) / 0.1) - 1) * 0.052
    d_ab = (np.hypot(x / 0.038, (y - 0.2) / 0.24) - 1) * 0.038
    d_hd = np.hypot(x, y + 0.19) - 0.045
    d_b = np.minimum(np.minimum(d_th, d_ab), d_hd)
    for sg in (-1, 1):
        pts = [(sg * 0.015, -0.22), (sg * 0.06, -0.38), (sg * 0.12, -0.52), (sg * 0.14, -0.56)]
        d_b = np.minimum(d_b, poly_d(x, y, pts, 0.007, 0.005))
        d_b = np.minimum(d_b, np.hypot(x - sg * 0.142, y + 0.565) - 0.014)
    Hb = np.sqrt(np.clip(-d_b, 0, None) * 0.08)
    Hb += 0.004 * np.cos(TAU * y * 40) * (d_ab < 0)
    bnx, bny, bnz = normals(Hb * S)
    balb = film(t0 + 0.35 + 0.5 * (1 - bnz) + 0.1 * sn) * 0.18 * (0.7 + 0.3 * sn)[..., None]
    brgb, bgl = shade(bnx, bny, bnz, balb, gloss=0.4, rough=0.25)
    ab = np.clip(0.5 - d_b * S, 0, 1)
    rgb = rgb * (1 - ab)[..., None] + brgb * ab[..., None]
    glit = glit * (1 - ab) + bgl * ab
    a = np.maximum(aw, ab)
    hgt = 0.3 + 0.7 * (1 - c)   # raised wings throw longer shadows
    cv.put(x0, y0, rgb, a, glit, shadow=(6 + 8 * hgt + 5 * lift, 8 + 10 * hgt + 6 * lift, 4 + 5 * hgt, 0.75 - 0.2 * hgt))
    pu, pv = 0.0, -0.07
    return (cx + (pu * ca - pv * sa) * S, cy + (pu * sa + pv * ca) * S)


# ----------------------------------------------------------------------------- geode
_GEO_CACHE = {}


def _geode_static(R, seed, ncry):
    key = (R, seed, ncry)
    if key in _GEO_CACHE:
        return _GEO_CACHE[key]
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, TAU, 8)
    am = rng.uniform(0.3, 1, 8)
    rin_frac = 0.60
    # crystal seeds in the cavity, rejection sample for spacing
    pts = []
    sizes = []
    tries = 0
    while len(pts) < ncry and tries < ncry * 60:
        tries += 1
        rr = R * rin_frac * math.sqrt(rng.uniform(0, 1.02))
        th = rng.uniform(0, TAU)
        p = (rr * math.cos(th), rr * math.sin(th))
        sz = R * (0.025 + 0.06 * (rr / (R * rin_frac)) ** 1.5) * rng.uniform(0.7, 1.25)
        ok = True
        for q, sq in zip(pts[-400:], sizes[-400:]):
            if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < (0.55 * (sz + sq)) ** 2:
                ok = False
                break
        if ok:
            pts.append(p)
            sizes.append(sz)
    pts = np.array(pts, f32)
    sizes = np.array(sizes, f32)
    rot = rng.uniform(0, math.pi / 3, len(pts)).astype(f32)
    tcol = rng.uniform(-0.06, 0.06, len(pts)).astype(f32)
    tree = cKDTree(pts)
    # height field of the druse (static): evaluate once on a local grid
    n = int(R * 1.1)
    X, Y = np.meshgrid(np.arange(-n, n + 1, dtype=f32), np.arange(-n, n + 1, dtype=f32))
    rr = np.hypot(X, Y)
    msk = rr < R * (rin_frac + 0.08)
    q = np.stack([X[msk], Y[msk]], 1)
    dist, idx = tree.query(q, k=6)
    best = np.full(len(q), -1e9, f32)
    bidx = np.zeros(len(q), np.int64)
    for j in range(6):
        i = idx[:, j]
        p = pts[i]
        dx = q[:, 0] - p[:, 0]
        dy = q[:, 1] - p[:, 1]
        # tilt apex toward the centre
        rad = np.hypot(p[:, 0], p[:, 1]) + 1e-3
        ox = -p[:, 0] / rad * 0.35 * sizes[i]
        oy = -p[:, 1] / rad * 0.35 * sizes[i]
        dx -= ox
        dy -= oy
        hx = np.zeros(len(q), f32)
        for k in range(3):
            a = rot[i] + k * math.pi / 3
            hx = np.maximum(hx, np.abs(dx * np.cos(a) + dy * np.sin(a)))
        depth = -0.55 * R * np.clip(1 - rad / (R * rin_frac), 0, 1) ** 1.2
        h = depth + sizes[i] * 1.5 - 1.5 * hx
        upd = h > best
        best = np.where(upd, h, best)
        bidx = np.where(upd, i, bidx)
    Hc = np.full(X.shape, -0.6 * R, f32)
    Hc[msk] = best
    ID = np.zeros(X.shape, np.int64)
    ID[msk] = bidx
    # band colour lookup for agate (index 0 = cavity side, 1 = rind side)
    nb = 1024
    rngb = np.random.default_rng(seed + 5)
    b = np.zeros(nb, f32)
    bcol = np.zeros((nb, 3), f32)
    pos = 0
    while pos < nb:
        x = pos / nb
        wdt = int(rngb.integers(5, 60) * (0.5 + x))
        pk = np.array([0.30 + 0.3 * x, 0.25, 0.15 * (1.3 - x), 0.18, 0.12 * (1.2 - x)])
        kind = rngb.choice(5, p=pk / pk.sum())
        base = [np.array([0.01, 0.02, 0.07]), film(0.02 + rngb.uniform(-0.03, 0.03)) * 0.55,
                np.array([0.55, 0.65, 0.85]) * 0.65, film(0.11 + rngb.uniform(-0.02, 0.02)) * 0.45,
                film(0.86 + rngb.uniform(-0.03, 0.03)) * 0.5][kind]
        ramp = np.linspace(rngb.uniform(0.3, 1.0), rngb.uniform(0.3, 1.0), max(wdt, 1))[:, None]
        e = min(pos + wdt, nb)
        bcol[pos:e] = (base * ramp)[:e - pos]
        b[pos:e] = ramp[:e - pos, 0]
        pos += wdt
    bcol = ndimage.gaussian_filter1d(bcol, 1.2, axis=0)
    lines = (rngb.uniform(0, 1, nb) < 0.018).astype(f32)
    lines = ndimage.gaussian_filter1d(lines, 0.7) * 2.2
    out = dict(ph=ph, am=am, rin=rin_frac, Hc=Hc, ID=ID, n=n, tcol=tcol, sizes=sizes, band=b, bcol=bcol, lines=lines)
    _GEO_CACHE[key] = out
    return out


def geode(cv, cx, cy, R, seed, pal, ncry, sweep_t=0.0, hue=0.0):
    st = _geode_static(R, seed, ncry)
    n = st['n']
    x0, y0 = int(cx) - n, int(cy) - n
    X, Y = np.meshgrid(np.arange(-n, n + 1, dtype=f32), np.arange(-n, n + 1, dtype=f32))
    # clip to canvas
    xa, ya = max(x0, 0), max(y0, 0)
    xb, yb = min(x0 + 2 * n + 1, W), min(y0 + 2 * n + 1, H)
    sl = (slice(ya - y0, yb - y0), slice(xa - x0, xb - x0))
    X = X[sl] + cv.jx[ya:yb, xa:xb] * 0.6
    Y = Y[sl] + cv.jy[ya:yb, xa:xb] * 0.6
    r = np.hypot(X, Y)
    phi = np.arctan2(Y, X)
    wob = sum(st['am'][k] * np.cos((k + 2) * phi + st['ph'][k]) for k in range(5)) * 0.012
    Rout = R * (1 + wob + 0.01 * samp(TEX_M, phi * 30, 7.0))
    Rin = R * st['rin'] * (1 + 1.6 * wob + 0.025 * samp(TEX_M, phi * 18, 70.0))
    rind = 0.075 * R
    d_out = r - Rout
    a = np.clip(0.5 - d_out, 0, 1)
    # agate band coordinate
    bc = (r - Rin) / np.maximum(Rout - rind - Rin, 1)
    bcw = bc + 0.07 * samp(TEX_S, X * 0.035 + seed, Y * 0.035) + 0.03 * np.abs(np.sin(phi * 7 + 2 * samp(TEX_S, X * 0.02, Y * 0.02))) + 0.01 * samp(TEX_M, X * 0.2, Y * 0.2)
    bi = np.clip(bcw, 0, 0.999) * (len(st['band']) - 1)
    bandv = st['band'][bi.astype(np.int64)]
    linev = st['lines'][bi.astype(np.int64)]
    # zones
    z_cry = r < Rin
    z_rind = r > Rout - rind
    # --- agate
    if pal == 'sapphire':
        ag = st['bcol'][bi.astype(np.int64)]
        ag = ag + np.array([0.6, 0.75, 1.0], f32) * (linev * 0.45 + 0.7 * sstep(0.07, 0.0, bc))[..., None]
    else:  # emerald / teal
        bcl = st['bcol'][bi.astype(np.int64)]
        ag = bcl[..., [0, 2, 1]] * np.array([0.6, 0.9, 1.0], f32)
        ag = ag + np.array([0.6, 1.0, 0.85], f32) * (linev * 0.4 + 0.6 * sstep(0.07, 0.0, bc))[..., None]
    ag = ag * (0.85 + 0.15 * samp(TEX_M, X * 0.3, Y * 0.3))[..., None]
    # polished surface: broad diagonal sheen + light sweep
    sheen = sstep(-0.2, 1.0, (-X * 0.6 - Y * 0.8) / R) * 0.25
    agrgb = ag * 0.9 + sheen[..., None] * np.array([0.6, 0.7, 0.9], f32) * 0.5
    ag_gl = 0.10 * lum(ag) + 0.12 * linev + 0.15 * sheen
    # --- rind
    rn = samp(TEX_F, X * 0.7 + seed * 3, Y * 0.7)
    Hr = (rn * 1.2 + 3 * samp(TEX_M, X * 0.15, Y * 0.15)) + 6 * sstep(Rout, Rout - rind, r)
    rnx, rny, rnz = normals(Hr)
    ralb = np.array([0.20, 0.16, 0.14], f32) * (0.6 + 0.3 * rn)[..., None] + film(0.6 + 0.2 * rn) * 0.04
    rrgb, rgl = shade(rnx, rny, rnz, ralb, gloss=0.35, rough=0.25)
    # --- crystals
    Hc = st['Hc'][sl]
    ID = st['ID'][sl]
    cnx, cny, cnz = normals(Hc)
    depth = np.clip(-Hc / (0.6 * R), 0, 1)
    tc = st['tcol'][ID]
    if pal == 'sapphire':
        t_c = 0.86 + tc + 0.18 * (1 - cnz) + hue
        rimness = sstep(0.55, 0.95, r / Rin)          # pale bases near the agate
        calb = film(t_c) * 0.7 * np.clip(1.0 - 1.15 * depth, 0.03, 1)[..., None] ** 2.2 * (1 - 0.45 * rimness)[..., None]
        calb = calb + (np.array([0.75, 0.7, 0.95], f32) * 0.5) * (rimness * (1 - depth))[..., None]
    else:
        t_c = 0.05 + tc * 3 + 0.6 * (1 - cnz) + hue
        calb = (film(t_c) * 0.25 + 0.45) * np.clip(1.0 - 1.1 * depth, 0.04, 1)[..., None] ** 1.6
    crgb, cgl = shade(cnx, cny, cnz, calb, gloss=1.2 * np.clip(1 - 1.1 * depth, 0.1, 1), rough=0.07, spec_tint=film(t_c + 0.08), amb=0.08, diffk=1.0)
    # inner chalcedony rim glow
    rim = np.exp(-((r - Rin) / (0.02 * R)) ** 2)
    rgb = np.where(z_cry[..., None], crgb, np.where(z_rind[..., None], rrgb, agrgb))
    rgb = rgb + rim[..., None] * np.array([0.5, 0.55, 0.7], f32) * 0.6
    gl = np.where(z_cry, cgl * 1.6, np.where(z_rind, rgl * 0.5, ag_gl))
    cv.put(xa, ya, rgb, a, gl, shadow=(7, 10, 6, 0.85))


# ----------------------------------------------------------------------------- nautilus
def nautilus(cv, cx, cy, Rmax, ang, tloop, hue=0.0):
    g = cv.grid(cx, cy, Rmax * 1.05)
    if g is None:
        return
    x0, y0, DX, DY = g
    ca, sa = math.cos(ang), math.sin(ang)
    X = DX * ca + DY * sa
    Y = -DX * sa + DY * ca
    b = math.log(3.0) / TAU
    turns = 3.2
    Tmax = turns * TAU
    a0 = Rmax / math.exp(b * Tmax)
    r = np.hypot(X, Y) + 1e-3
    phi = np.mod(np.arctan2(Y, X), TAU)
    u = np.log(r / a0) / b
    k = np.floor((u - phi) / TAU)
    th_in = phi + TAU * k        # inner wall angle of the whorl band
    th_out = th_in + TAU
    f = (u - th_in) / TAU        # 0 inner wall .. 1 outer wall
    inside = (th_out <= Tmax)
    # outer boundary: also the last whorl band truncated by aperture (straight-ish)
    d_edge = (np.log(r / (a0 * np.exp(b * Tmax))) / b - (phi - TAU * 0) )
    # alpha from radial distance to the outer spiral
    rout = a0 * np.exp(b * (phi + TAU * np.floor((Tmax - phi) / TAU)))
    a = np.clip(0.5 - (r - rout), 0, 1) * (r > 0.5)
    Teff = Tmax - 0.22 * np.sin(np.pi * np.clip(f, 0, 1)) ** 0.8
    ap = np.where(th_out > Tmax - TAU, np.clip(0.5 + (Teff - th_out) * r, 0, 1), 1.0)
    a = a * ap
    # septa (chamber walls), curved
    Theta = th_out
    living = Theta > Tmax - 0.42 * math.pi
    nsep = 15
    sp = (Theta + 0.55 * f ** 1.5) / (TAU / nsep)
    fs = sp - np.floor(sp)
    wall_px = np.minimum(fs, 1 - fs) * (TAU / nsep) * r
    sep = np.exp(-(wall_px / (1.2 + 0.01 * r)) ** 2) * (~living)
    # whorl walls
    band_px = (rout * 0 + 1)
    wthick = 0.05 + 0.03 * (f * 0 + 1)
    wall = sstep(0.07, 0.0, f) + sstep(0.95, 1.0, f)
    # chamber concavity shading
    Hn = -np.sin(np.pi * np.clip(f, 0, 1)) * (r * 0.05) * (1 - sep) + sep * 1.5 + wall * 1.5
    chamber_floor = np.sin(np.pi * fs) * (~living)
    Hn = Hn - chamber_floor * r * 0.03
    nx, ny, nz = normals(Hn)
    # nacre: thin film with travelling ripple
    rip = np.sin(r * 0.11 - TAU * tloop * 2 + 2.0 * samp(TEX_S, X * 0.03, Y * 0.03))
    rip2 = np.sin(r * 0.27 - TAU * tloop * 3 + 3.0 * samp(TEX_M, X * 0.02, Y * 0.02))
    tn = 0.05 * Theta + 1.1 * f + 0.10 * rip + 0.05 * rip2 + 0.25 * samp(TEX_S, X * 0.02 + 9, Y * 0.02) + hue
    pear = film(tn + 0.6 * (1 - nz))
    nac = pear * 0.55 + 0.42
    nac = nac * (0.55 + 0.3 * (0.5 + 0.5 * rip))[..., None]
    depthc = 0.55 + 0.45 * (1 - np.sin(np.pi * np.clip(f, 0, 1)) * (1 - sep) * 0.6)
    nac = nac * depthc[..., None]
    nac = nac * (1 - 0.5 * chamber_floor * (1 - sep))[..., None]
    # inner whorls darker (depth into the shell)
    nac = nac * (0.35 + 0.65 * np.clip(r / Rmax, 0, 1) ** 0.6)[..., None]
    wallc = np.array([0.95, 0.9, 0.85], f32) * 0.7 + 0.25 * film(tn + 0.3)
    alb = np.where((wall > 0.5)[..., None], wallc, nac)
    alb = alb + sep[..., None] * np.array([0.6, 0.6, 0.65], f32)
    # living chamber: deep dark with pearly lip
    alb = np.where(living[..., None], alb * (0.45 + 0.55 * sstep(0.6, 1.0, f))[..., None], alb)
    rgb, gl = shade(nx, ny, nz, alb, gloss=0.6, rough=0.18, spec_tint=film(tn + 0.15), amb=0.35, diffk=0.75)
    gl = gl + 0.35 * (0.5 + 0.5 * rip) * lum(pear) * (~living)
    cv.put(x0, y0, rgb, a, gl, shadow=(7, 10, 6, 0.85))


# ----------------------------------------------------------------------------- scallop
def scallop(cv, cx, cy, S, ang, t0, hue=0.0, seed=0):
    g = cv.grid(cx, cy, S * 1.1)
    if g is None:
        return
    x0, y0, DX, DY = g
    ca, sa = math.cos(ang), math.sin(ang)
    X = (DX * ca + DY * sa) / S
    Y = (-DX * sa + DY * ca) / S - 0.5   # hinge 0.5 S below centre
    yy = -Y   # up positive
    r = np.hypot(X, yy - 0.0) + 1e-6
    phi = np.degrees(np.arctan2(X, yy + 0.0))   # 0 = straight up
    span = 62.0
    nrib = 13
    rp = (phi + span) / (2 * span) * nrib
    rib = np.cos(np.pi * (rp - np.floor(rp) - 0.5)) ** 2
    Rr = 1.0 * (1 - 0.18 * (phi / span) ** 2) * (1 + 0.03 * rib)
    d_fan = np.maximum((r - Rr) * S, (np.abs(phi) - span) * np.radians(1) * r * S)
    # ears
    ear = np.maximum(np.maximum(np.abs(X) - 0.36, -yy - 0.02), yy - 0.16 - 0.15 * np.abs(X)) * S
    d = np.minimum(d_fan, ear)
    a = np.clip(0.5 - d, 0, 1)
    rr = np.clip(r / Rr, 0, 1)
    Hs = (0.18 * np.sin(np.pi * 0.5 * np.clip(rr * 1.6, 0, 1)) + 0.05 * rib * sstep(0.05, 0.3, rr) + 0.0015 * np.sin(r * 90)) * S
    Hs = np.where(d_fan < ear, Hs, 0.05 * S + 0.004 * S * np.sin(yy * 150))
    nx, ny, nz = normals(Hs)
    zz = np.sin(TAU * (rr * 4 + 0.12 * np.abs(np.sin(np.radians(phi) * nrib * 0.5))))
    t = t0 + hue + 0.12 * zz + 0.35 * (1 - nz) + 0.1 * rr
    alb = film(t) * (0.55 + 0.35 * sstep(-0.3, 0.6, zz))[..., None]
    alb = alb * 0.75 + 0.25 * np.array([1.0, 0.85, 0.8], f32) * rib[..., None]
    alb = alb * (0.5 + 0.5 * rib)[..., None]
    rgb, gl = shade(nx, ny, nz, alb, gloss=0.55, rough=0.15, spec_tint=film(t + 0.2))
    cv.put(x0, y0, rgb, a, gl, shadow=(6, 9, 5, 0.85))


# ----------------------------------------------------------------------------- flower
def flower(cv, cx, cy, S, ang, t0, npet, lift=0.0, hue=0.0, seed=0):
    S = S * (1 + 0.04 * lift)
    g = cv.grid(cx, cy, S * 1.05)
    if g is None:
        return None
    x0, y0, DX, DY = g
    ca, sa = math.cos(ang), math.sin(ang)
    X = (DX * ca + DY * sa) / S
    Y = (-DX * sa + DY * ca) / S
    r = np.hypot(X, Y) + 1e-6
    phi = np.arctan2(Y, X)
    best_d = np.full(r.shape, 1e9, f32)
    rgb = np.zeros(r.shape + (3,), f32)
    gl = np.zeros(r.shape, f32)
    a = np.zeros(r.shape, f32)
    for layer, (rot, scl, dt) in enumerate(((math.pi / npet, 0.92, 0.10), (0.0, 1.0, 0.0))):
        pp = (phi - rot) * npet / TAU
        k = np.round(pp)
        dp = (pp - k)                      # -0.5..0.5 across petal
        ph_w = np.cos(np.pi * dp)
        Rp = scl * (0.25 + 0.75 * np.clip(ph_w, 0, 1) ** 0.5) * (1 + 0.05 * np.cos(dp * TAU * 2.0))
        Rp = Rp * (1 + 0.06 * samp(TEX_S, k * 17.0 + layer * 5 + seed, 3.0))
        d = (r - Rp) * S
        al = np.clip(0.5 - d, 0, 1)
        rr = np.clip(r / Rp, 0, 1)
        Hp = (0.06 * np.sin(np.pi * rr) + 0.02 * (1 - dp ** 2 * 4) - 0.004 * np.exp(-(dp * r * S / 1.2) ** 2)
              + 0.003 * np.cos(dp * 30) * rr) * S
        nx, ny, nz = normals(Hp)
        vein = np.exp(-(dp * r * S / 0.8) ** 2) + 0.4 * np.exp(-((np.abs(dp) - 0.22) * r * S / 0.7) ** 2) * rr
        t = t0 + hue + dt * 0.5 + 0.10 * rr + 0.22 * (1 - nz) + 0.02 * k
        alb = film(t) * (0.35 + 0.65 * rr ** 0.7)[..., None] * (1 - 0.35 * vein)[..., None]
        alb = alb * (0.85 + 0.2 * samp(TEX_F, X * S, Y * S + layer * 99))[..., None]
        prgb, pgl = shade(nx, ny, nz, alb, gloss=0.55, rough=0.16, spec_tint=film(t + 0.15), amb=0.12)
        rgb = rgb * (1 - al)[..., None] + prgb * al[..., None]
        gl = gl * (1 - al) + pgl * al
        a = a + al * (1 - a)
    # centre: stamens
    dc = (r - 0.22) * S
    ac = np.clip(0.5 - dc, 0, 1)
    sn = samp(TEX_F, X * S * 1.6 + seed * 11, Y * S * 1.6)
    Hc = (np.sqrt(np.clip(1 - (r / 0.22) ** 2, 0, 1)) * 0.06 + 0.015 * sn) * S
    nx, ny, nz = normals(Hc)
    calb = film(0.47 + 0.15 * sn) * (0.6 + 0.4 * sstep(0.2, 1.2, sn))[..., None]
    crgb, cgl = shade(nx, ny, nz, calb, gloss=0.8, rough=0.2)
    rgb = rgb * (1 - ac)[..., None] + crgb * ac[..., None]
    gl = gl * (1 - ac) + cgl * 1.5 * ac
    a = np.maximum(a, ac)
    cv.put(x0, y0, rgb, a, gl, shadow=(5 + 4 * lift, 7 + 5 * lift, 3.5 + 2 * lift, 0.8))
    return (cx, cy)


# ----------------------------------------------------------------------------- hummingbird
def hummingbird(cv, cx, cy, S, rot, tloop, rng, hue=0.0):
    g = cv.grid(cx, cy, S * 0.9)
    if g is None:
        return
    x0, y0, DX, DY = g
    ca, sa = math.cos(rot), math.sin(rot)
    X = (DX * ca + DY * sa) / S
    Y = (-DX * sa + DY * ca) / S
    lo, hi = math.radians(-172), math.radians(-18)
    WL = 0.50

    def wprof(s):
        sc = np.clip(s, 0, 1)
        return 0.15 * np.clip(np.sin(np.pi * np.clip(sc ** 0.75, 0, 1)), 0, 1) ** 0.7 * (1 - 0.35 * sc)

    def smear(hx, hy, dark):
        px, py = X - hx, Y - hy
        rr = np.hypot(px, py) + 1e-4
        ph = np.arctan2(py, px)
        u = (ph - lo) / (hi - lo)
        s = rr / WL
        inside = (u > 0) & (u < 1)
        dwell = 1.0 / np.sqrt(np.clip(1 - (2 * np.clip(u, 0, 1) - 1) ** 2, 0.03, 1)) / 1.57
        cover = wprof(s) * WL / (rr * (hi - lo))
        al = np.clip(1.6 * cover * dwell, 0, 0.75) * inside * sstep(1.02, 0.9, s)
        al *= sstep(0.0, 0.03, u) * sstep(1.0, 0.97, u)
        sheen = np.clip(np.cos(ph + 2.3), 0, 1) ** 2
        t = 0.78 + hue + 0.3 * u + 0.15 * s
        col = (film(t) * (0.35 + 0.9 * sheen)[..., None] + 0.30) * dark
        streak = 0.5 + 0.5 * np.cos(TAU * (s * 7 + 0.3 * samp(TEX_S, ph * 40, s * 3)))
        al = al * (0.75 + 0.5 * streak)
        return col * (0.8 + 0.3 * streak)[..., None], np.clip(al, 0, 0.8), al * (0.2 + 1.2 * sheen) * dark

    def sharp(hx, hy, th, dark):
        wx, wy = math.cos(th), math.sin(th)
        px, py = X - hx, Y - hy
        s = (px * wx + py * wy) / WL
        q = (-px * wy + py * wx) / WL
        wb = wprof(s)
        sgn = 1.0 if th < -math.pi / 2 else -1.0       # trailing edge flips over the stroke
        qq = q * sgn
        d = np.maximum(np.maximum(qq - wb, -qq - 0.02), np.maximum(-s, s - 1)) * WL
        al = np.clip(0.5 - d * S, 0, 1) * 0.78
        prim = 0.5 + 0.5 * np.cos(TAU * (s * 8 + qq * 6))
        t = 0.80 + hue + 0.25 * s
        sheen = max(0.0, math.cos(th + 2.3)) ** 2
        col = (film(t) * (0.3 + 0.3 * prim + 0.8 * sheen)[..., None] + 0.22) * dark
        col = col * (0.7 + 0.3 * sstep(0.0, 0.12, wb - qq))[..., None]
        col = col + (np.exp(-((qq + 0.01) * S * WL / 1.2) ** 2) * (s > 0) * (s < 1) * 0.6)[..., None] * dark
        return col, al, al * (0.3 + 1.5 * sheen) * dark

    th_s = lo + (hi - lo) * (0.5 - 0.5 * math.cos(math.pi * rng.uniform(0, 1)))

    # ---- body sdf
    hb = (-0.165, -0.205)
    d_head = np.hypot(X - hb[0], Y - hb[1]) - 0.088
    ba = math.radians(50)
    bx, by = X - 0.0, Y + 0.01
    pa = bx * math.cos(ba) + by * math.sin(ba)
    pb = -bx * math.sin(ba) + by * math.cos(ba)
    taper = 1 - 0.25 * np.clip(pa / 0.2, 0, 1)
    d_bd = (np.hypot(pa / 0.2, pb / (0.105 * taper)) - 1) * 0.1
    d_b = smin(d_head, d_bd, 0.07)
    d_tail = np.full(X.shape, 1e9, f32)
    tb = (0.105, 0.135)
    fan = 1 + 0.25 * math.sin(TAU * tloop * 2)
    for da in (-14, -7, 0, 7, 14):
        th = math.radians(64 + da * fan)
        ln = 0.25 - 0.015 * abs(da) / 7
        pts = [tb, (tb[0] + ln * math.cos(th), tb[1] + ln * math.sin(th))]
        d_tail = np.minimum(d_tail, poly_d(X, Y, pts, 0.022, 0.018))
    beak = [(-0.235, -0.215), (-0.42, -0.218), (-0.60, -0.19)]
    d_bk = poly_d(X, Y, beak, 0.013, 0.0035)
    d_all = np.minimum(np.minimum(d_b, d_tail), d_bk)
    isb = d_b <= np.minimum(d_tail, d_bk)
    ist = (~isb) & (d_tail < d_bk)
    # feather texture: streaks along the body axis, scale pattern on the gorget
    along = (X * math.cos(ba) + Y * math.sin(ba)) * S
    acrs = (-X * math.sin(ba) + Y * math.cos(ba)) * S
    streak = samp(TEX_M, along * 0.12, acrs * 0.7)
    gor = np.exp(-((((X + 0.125) / 0.075) ** 2 + ((Y + 0.125) / 0.07) ** 2)) ** 2)
    crown = np.exp(-((((X - hb[0]) / 0.1) ** 2 + ((Y - hb[1] + 0.01) / 0.1) ** 2)) ** 3) * (d_head < 0.01)
    hot = np.clip(gor + crown, 0, 1)
    sz = 0.016
    j = np.floor(along / (sz * S))
    sbo = acrs / (sz * S) + 0.5 * np.mod(j, 2)
    fq = sbo - np.floor(sbo) - 0.5
    fs = along / (sz * S) - j
    scal = np.clip(1 - fs, 0, 1) * np.clip(1 - (2 * fq) ** 2, 0, 1) ** 0.5
    Hb = np.sqrt(np.clip(-d_b, 0, None) * 0.22) + 0.0012 * streak * (1 - hot) + 0.0025 * scal * hot
    Ht = np.sqrt(np.clip(-d_tail, 0, None) * 0.02) + 0.0008 * streak
    Hk = np.sqrt(np.clip(-d_bk, 0, None) * 0.02)
    Hall = np.where(isb, Hb, np.where(ist, Ht, Hk))
    nx, ny, nz = normals(Hall * S)
    belly = sstep(0.02, 0.07, pb / np.maximum(taper, 0.5)) * (d_b < 0) * sstep(-0.08, -0.0, pa)
    t_back = 0.235 + hue + 0.04 * streak + 0.16 * (1 - nz)
    t_gor = 0.67 + hue + 0.30 * (1 - nz) + 0.05 * scal
    t = t_back * (1 - hot) + t_gor * hot
    alb = film(t) * (0.55 + 0.25 * np.clip(streak, -1, 1) + 0.3 * scal * hot)[..., None]
    grey = np.array([0.42, 0.44, 0.40], f32) * (0.8 + 0.15 * streak)[..., None] + film(t_back) * 0.10
    bw = (belly * (1 - hot))[..., None]
    alb = alb * (1 - bw) + grey * bw
    rtail = np.hypot(X - tb[0], Y - tb[1]) / 0.25
    talb = film(0.82 + hue + 0.25 * (1 - nz)) * 0.28 * (1 - sstep(0.75, 0.92, rtail))[..., None] \
        + sstep(0.8, 0.95, rtail)[..., None] * np.array([0.7, 0.7, 0.68], f32)
    kalb = np.full(X.shape + (3,), 0.03, f32)
    alb = np.where(isb[..., None], alb, np.where(ist[..., None], talb, kalb))
    de = np.hypot(X + 0.19, Y + 0.217)
    alb = np.where((de < 0.019)[..., None], np.array([0.006, 0.006, 0.008], f32), alb)
    alb = np.where((np.hypot(X + 0.152, Y + 0.232) < 0.009)[..., None], np.array([0.85, 0.85, 0.85], f32), alb)
    metal = np.where(isb, 0.55 * (1 - bw[..., 0]) + 0.3 * hot, 0.3)
    alb = alb * (0.45 + 0.55 * sstep(0.0, 0.035, -d_all))[..., None]
    rgb, gl = shade(nx, ny, nz, alb, gloss=0.75 + 0.5 * hot, rough=0.16, spec_tint=film(t + 0.04), metal=metal, amb=0.14)
    cl = np.exp(-(((X + 0.195) * S) ** 2 + ((Y + 0.223) * S) ** 2) / 1.6)
    rgb += cl[..., None] * 2.5
    ab = np.clip(0.5 - d_all * S, 0, 1)
    # dark rim so the silhouette separates from the crystals
    rimd = np.clip(0.5 - (d_all * S - 3.0), 0, 1) * (1 - ab) * 0.85

    # ---- composite: far wing smear + sharp, rim, body, near smear + sharp
    out = np.zeros(X.shape + (3,), f32)
    A = np.zeros(X.shape, f32)
    G = np.zeros(X.shape, f32)

    def over(c, al, gg):
        nonlocal out, A, G
        out = out * (1 - al)[..., None] + c * al[..., None]
        G = G * (1 - al) + gg
        A = A + al * (1 - A)

    c, al, gg = smear(-0.0, -0.09, 0.55)
    over(c, al * 0.8, gg)
    c, al, gg = sharp(0.0, -0.09, th_s + 0.12, 0.5)
    over(c, al * 0.7, gg)
    over(np.zeros_like(out), rimd, np.zeros_like(G))
    over(rgb, ab, gl * ab)
    c, al, gg = smear(-0.03, -0.11, 1.0)
    over(c, al, gg)
    c, al, gg = sharp(-0.03, -0.11, th_s, 1.0)
    over(c, al, gg)
    straight = out / np.maximum(A, 1e-4)[..., None]
    cv.put(x0, y0, straight, A, 0.4 * G / np.maximum(A, 1e-4), shadow=(16, 24, 10, 0.6))


# ----------------------------------------------------------------------------- gems / pearls
def gem(cv, cx, cy, R, kind, hue=0.0):
    g = cv.grid(cx, cy, R + 2)
    if g is None:
        return
    x0, y0, X, Y = g
    r = np.hypot(X, Y)
    z = np.sqrt(np.clip(1 - (r / R) ** 2, 0, 1))
    if kind == 'pearl':
        nx, ny, nz = X / R, Y / R, np.maximum(z, 0.05)
        t = 0.1 + 0.9 * (1 - nz) + hue + 0.1 * samp(TEX_S, X * 0.2, Y * 0.2)
        alb = film(t) * 0.35 + 0.6
        rgb, gl = shade(nx, ny, nz, alb, gloss=0.9, rough=0.2, spec_tint=film(t + 0.2), amb=0.2, diffk=0.8)
    else:
        # faceted cabochon: quantise the normal into facets
        ang = np.arctan2(Y, X)
        fa = (np.floor(ang / (TAU / 8)) + 0.5) * (TAU / 8)
        ring = np.where(r < 0.45 * R, 0.0, np.where(r < 0.8 * R, 0.5, 0.85))
        nx = np.cos(fa) * ring
        ny = np.sin(fa) * ring
        nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0.05, 1))
        t = 0.68 + hue + 0.15 * (1 - nz)
        alb = film(t) * 0.8
        rgb, gl = shade(nx, ny, nz, alb, gloss=1.2, rough=0.06, spec_tint=film(t + 0.1), amb=0.25)
        rgb += film(t)[...] * (0.5 * sstep(R * 0.5, 0, r))[..., None]
    a = np.clip(0.5 - (r - R), 0, 1)
    cv.put(x0, y0, rgb, a, gl * 1.5, shadow=(3, 4, 2.0, 0.8))



# ----------------------------------------------------------------------------- bead strands
def bead_ring(cv, cx, cy, rx, ry, spacing, rad, t0, kind='gold', hue=0.0, shadow=True):
    g = cv.grid(cx, cy, rx + rad + 3, ry + rad + 3, jitter=0.4)
    if g is None:
        return
    x0, y0, X, Y = g
    e = np.hypot(X / rx, Y / ry)
    near = np.abs(e - 1) * min(rx, ry) < rad + 3
    if not near.any():
        return
    ys, xs = np.nonzero(near)
    px, py = X[near], Y[near]
    perim = math.pi * (3 * (rx + ry) - math.sqrt((3 * rx + ry) * (rx + 3 * ry)))
    n = int(perim / spacing)
    ph = np.arctan2(py / ry, px / rx)
    k = np.round(ph / TAU * n)
    a = k / n * TAU
    bx, by = rx * np.cos(a), ry * np.sin(a)
    dx, dy = px - bx, py - by
    r = np.hypot(dx, dy)
    z = np.sqrt(np.clip(1 - (r / rad) ** 2, 0.02, 1))
    nx, ny = dx / rad, dy / rad
    if kind == 'gold':
        alb = film(np.full(r.shape, 0.47 + hue) + 0.05 * np.sin(k * 1.7)) * 0.9
        rgb, gl = shade(nx, ny, z, alb, gloss=1.0, rough=0.15, spec_tint=film(np.full(r.shape, 0.47)), metal=0.8, amb=0.12)
    else:
        t = t0 + hue + 0.6 * (1 - z) + 0.07 * np.sin(k * 2.3)
        alb = film(t) * 0.3 + 0.55
        rgb, gl = shade(nx, ny, z, alb, gloss=0.9, rough=0.2, spec_tint=film(t + 0.2), amb=0.2, diffk=0.8)
    al = np.clip(0.5 - (r - rad), 0, 1)
    RGB = np.zeros(X.shape + (3,), f32)
    A = np.zeros(X.shape, f32)
    G = np.zeros(X.shape, f32)
    RGB[ys, xs] = rgb
    A[ys, xs] = al
    G[ys, xs] = gl * 1.3
    cv.put(x0, y0, RGB, A, G, shadow=(2, 3, 1.5, 0.8) if shadow else None)



# ----------------------------------------------------------------------------- pins
PIN_COLS = [np.array(c, f32) for c in ((0.95, 0.92, 0.88), (0.85, 0.05, 0.12), (0.03, 0.03, 0.04),
                                       (1.0, 0.72, 0.15), (0.1, 0.25, 0.9), (0.55, 0.15, 0.85))]


def pin(cv, ex, ey, col, ext=0.0, float_u=None, alpha=1.0, seed=0):
    """ext: 0 seated .. 1 fully drawn out.  float_u: None, or 0..1 phase of floating away."""
    dpx, dpy = 0.33, -0.94
    shaft_full = 66.0
    if float_u is None:
        hx = ex + dpx * (3 + shaft_full * ext)
        hy = ey + dpy * (3 + shaft_full * ext)
        bx, by = ex, ey
        hr = 7.8 * (1 + 0.3 * ext)
        height = 3 + shaft_full * ext
    else:
        rise = 240 * float_u ** 1.25
        sway = 22 * math.sin(float_u * 4 + seed)
        bx = ex + dpx * shaft_full * 0.9 + sway
        by = ey + dpy * shaft_full * 0.9 - rise
        tilt = math.atan2(dpy, dpx) + 1.6 * float_u * (1 if seed % 2 else -1)
        hx = bx + math.cos(tilt) * (shaft_full + 3)
        hy = by + math.sin(tilt) * (shaft_full + 3)
        hr = 7.8 * 1.3
        height = 70 + 80 * float_u
    # shadow on whatever is underneath (light from upper left -> shadow down-right)
    if alpha > 0.02:
        g = cv.grid((bx + hx) / 2 + height * 0.25, (by + hy) / 2 + height * 0.3, abs(hx - bx) / 2 + height * 0.6 + 14,
                    abs(hy - by) / 2 + height * 0.6 + 14, jitter=0)
        if g is not None:
            x0, y0, X, Y = g
            X = X + (bx + hx) / 2 + height * 0.25
            Y = Y + (by + hy) / 2 + height * 0.3
            sx, sy = 0.62, 0.72
            sbx, sby = (bx, by) if float_u is None else (bx + height * sx, by + height * sy)
            shx, shy = ex + height * sx * 1.0, ey + height * sy * 1.0
            if float_u is not None:
                shx, shy = hx + height * sx, hy + height * sy
            d, _ = seg_d(X, Y, sbx, sby, shx, shy)
            dh = np.hypot(X - shx, Y - shy)
            soft = 1.0 + 0.04 * height
            sh = np.exp(-(d / soft) ** 2) * 0.6 + np.exp(-(dh / (hr + soft)) ** 2) * 0.7
            sh = np.clip(sh, 0, 0.85) * alpha * (1 if float_u is None else max(0, 1 - float_u * 2))
            cv.rgb[y0:y0 + sh.shape[0], x0:x0 + sh.shape[1]] *= (1 - sh)[..., None]
    # hole
    if ext > 0.05 or float_u is not None:
        g = cv.grid(ex, ey, 4, jitter=0)
        if g is not None:
            x0, y0, X, Y = g
            hole = np.exp(-(X ** 2 + Y ** 2) / 2.0)
            cv.rgb[y0:y0 + hole.shape[0], x0:x0 + hole.shape[1]] *= (1 - 0.9 * hole)[..., None]
    if alpha <= 0.01:
        return None
    # shaft
    g = cv.grid((bx + hx) / 2, (by + hy) / 2, abs(hx - bx) / 2 + hr + 4, abs(hy - by) / 2 + hr + 4, jitter=0)
    if g is None:
        return
    x0, y0, X, Y = g
    X = X + (bx + hx) / 2
    Y = Y + (by + hy) / 2
    d, h = seg_d(X, Y, bx, by, hx, hy)
    sw = 1.15
    a_s = np.clip(0.5 - (d - sw) * 1.2, 0, 1)
    # cylindrical steel shading across shaft
    vx, vy = hx - bx, hy - by
    ln = math.hypot(vx, vy) + 1e-6
    across = ((X - bx) * (-vy) + (Y - by) * vx) / ln
    cyl = np.clip(across / sw, -1, 1)
    steel = (0.3 + 0.9 * np.exp(-((cyl + 0.4) / 0.35) ** 2)) * (0.6 + 0.6 * h)
    srgb = np.stack([steel * 0.9, steel * 0.92, steel * 1.0], -1).astype(f32)
    sg_ = np.exp(-((cyl + 0.4) / 0.3) ** 2) * 1.2
    # head sphere
    dhd = np.hypot(X - hx, Y - hy)
    a_h = np.clip(0.5 - (dhd - hr) * 1.3, 0, 1)
    zz = np.sqrt(np.clip(1 - (dhd / hr) ** 2, 0, 1))
    nx = (X - hx) / hr
    ny = (Y - hy) / hr
    hrgb, hgl = shade(nx, ny, np.maximum(zz, 0.05), np.broadcast_to(col, nx.shape + (3,)), gloss=1.2, rough=0.12, amb=0.15)
    rgb = srgb * (1 - a_h)[..., None] + hrgb * a_h[..., None]
    a = np.maximum(a_s, a_h) * alpha
    gl = (sg_ * (1 - a_h) + hgl * 1.6 * a_h) * (1.0 if float_u is None else 1.5)
    cv.put(x0, y0, rgb, a, gl, shadow=None)
    return (hx, hy, bx, by)


# ----------------------------------------------------------------------------- glitter
def star_kernel(L, npts, rot, aspect=1.0, w=0.7, halo=0.18, core=1.0, sec=0.45):
    r = int(math.ceil(L * 1.12)) + 4
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(f32)
    rr2 = xx * xx + yy * yy
    out = np.zeros((2 * r + 1, 2 * r + 1, 3), f32)
    nl = npts // 2
    for ci, scl in enumerate((1.10, 1.0, 0.90)):
        acc = core * np.exp(-rr2 / (2 * 0.85 ** 2)) + 0.35 * core * np.exp(-rr2 / (2 * 1.8 ** 2))
        acc += halo * np.exp(-rr2 / (2 * (1.5 + 0.10 * L) ** 2))
        for k in range(nl):
            th = rot + k * math.pi / nl
            a = xx * math.cos(th) + yy * math.sin(th)
            b = -xx * math.sin(th) + yy * math.cos(th)
            primary = (k % 2 == 0) if nl == 4 else True
            Lk = L * scl * (aspect if k == 0 else 1.0) * (1.0 if primary else 0.55)
            fall = np.clip(1 - np.abs(a) / Lk, 0, 1) ** 2.0
            wid = w * (0.55 + 0.7 * fall)
            acc += fall * np.exp(-(b / wid) ** 2) * (0.9 if primary else 0.9 * sec)
        out[..., ci] = acc
    return out


def build_bank():
    rng = np.random.default_rng(77)
    bank = []
    for L in np.geomspace(5, 95, 14):
        row = []
        for (npts, rot) in ((4, 0.0), (4, math.radians(7)), (4, math.radians(-5)), (6, math.radians(15)), (8, 0.0)):
            asp = rng.uniform(0.75, 1.35)
            row.append(star_kernel(float(L), npts, rot, aspect=asp))
        bank.append(row)
    return np.geomspace(5, 95, 14), bank


BANK_L, BANK = build_bank()
SPARK_COLS = np.array([(1, 1, 1), (1.0, 0.82, 0.45), (0.5, 0.9, 1.0), (1.0, 0.5, 0.72),
                       (0.72, 0.55, 1.0), (0.6, 1.0, 0.7)], f32)


def splat(dst, k, x, y, col):
    r = k.shape[0] // 2
    x0, y0 = x - r, y - r
    xa, ya = max(x0, 0), max(y0, 0)
    xb, yb = min(x0 + k.shape[1], W), min(y0 + k.shape[0], H)
    if xb <= xa or yb <= ya:
        return
    dst[ya:yb, xa:xb] += k[ya - y0:yb - y0, xa - x0:xb - x0] * col


def glitter(rgb_surface, Wmap, rng, n_dots, n_flares, gain=1.0, Lmax=1.0, forced=()):
    """Returns additive sparkle layer."""
    out = np.zeros((H, W, 3), f32)
    flat = np.nan_to_num(np.clip(Wmap, 0, None)).ravel().astype(np.float64)
    tot = flat.sum()
    if tot <= 0:
        return out
    p = flat / tot
    # --- dots
    idx = rng.choice(flat.size, size=n_dots, p=p)
    ys, xs = np.divmod(idx, W)
    wv = Wmap.ravel()[idx]
    inten = np.clip(wv / (np.percentile(flat[flat > 0], 99) + 1e-6), 0.1, 2.0) * (rng.pareto(2.2, n_dots) + 0.4) * 0.7 * gain
    surf = rgb_surface[ys, xs]
    sl = surf.max(1, keepdims=True) + 1e-4
    tint = surf / sl
    pick = rng.integers(0, len(SPARK_COLS), n_dots)
    mixw = rng.uniform(0, 1, n_dots)[:, None]
    cols = (tint * mixw + SPARK_COLS[pick] * (1 - mixw))
    cols = cols / cols.max(1, keepdims=True)
    pts = np.zeros((H, W, 3), f32)
    pts_c = np.zeros((H, W, 3), f32)
    whiteness = rng.uniform(0.3, 1.0, n_dots)[:, None]
    for c in range(3):
        np.add.at(pts[..., c], (ys, xs), inten * (whiteness[:, 0] + (1 - whiteness[:, 0]) * cols[:, c]))
        np.add.at(pts_c[..., c], (ys, xs), inten * cols[:, c])
    for c in range(3):
        out[..., c] += ndimage.gaussian_filter(pts[..., c], 0.75) * 6.5
        out[..., c] += ndimage.gaussian_filter(pts_c[..., c], 2.0) * 4.5
    # --- flares: concentrate on the strongest highlights
    f2 = flat ** 2
    idx = rng.choice(flat.size, size=n_flares, p=f2 / f2.sum())
    ys, xs = np.divmod(idx, W)
    v = rng.pareto(1.7, n_flares)
    Ls = np.clip(5 + 5 * v, 5, 72 * Lmax)
    order = np.argsort(Ls)
    for i in order:
        li = int(np.argmin(np.abs(BANK_L - Ls[i])))
        vi = rng.choice(5, p=[0.42, 0.18, 0.12, 0.14, 0.14])
        k = BANK[li][vi]
        s = rgb_surface[ys[i], xs[i]]
        s = s / (s.max() + 1e-4)
        pc = SPARK_COLS[rng.integers(0, len(SPARK_COLS))]
        m = rng.uniform(0, 1)
        col = 0.55 + 0.45 * (s * m + pc * (1 - m))
        amp = (0.6 + 1.6 * (Ls[i] / 40.0) ** 1.3) * gain * rng.uniform(0.6, 1.1)
        splat(out, k, xs[i], ys[i], col * amp)
    for (fx, fy, L, amp, vi) in forced:
        li = int(np.argmin(np.abs(BANK_L - L)))
        splat(out, BANK[li][vi], int(round(fx)), int(round(fy)), np.array([1.0, 0.95, 0.9], f32) * amp * gain)
    return out


def far_sparkle(rng_fixed, rng, tloop, n=4200):
    pts = np.zeros((H, W, 3), f32)
    xs = rng_fixed.integers(0, W, n)
    ys = rng_fixed.integers(0, H, n)
    ph = rng_fixed.uniform(0, 1, n)
    base = (rng_fixed.pareto(2.5, n) + 0.3) * 0.05
    cols = SPARK_COLS[rng_fixed.integers(0, len(SPARK_COLS), n)]
    tw = 0.5 + 0.5 * np.sin(TAU * (tloop * 3 + ph)) * rng.uniform(0.4, 1.0, n)
    on = rng.uniform(0, 1, n) < 0.8
    v = base * tw * on
    for c in range(3):
        np.add.at(pts[..., c], (ys, xs), v * cols[:, c])
    # a second, boiled population
    m = 1500
    xs2 = rng.integers(0, W, m)
    ys2 = rng.integers(0, H, m)
    v2 = (rng.pareto(3, m) + 0.2) * 0.04
    c2 = SPARK_COLS[rng.integers(0, len(SPARK_COLS), m)]
    for c in range(3):
        np.add.at(pts[..., c], (ys2, xs2), v2 * c2[:, c])
    out = np.empty_like(pts)
    for c in range(3):
        out[..., c] = ndimage.gaussian_filter(pts[..., c], 0.55) * 3.0
    return out


def bokeh(tloop, rng, pulse_fn):
    out = np.zeros((H, W, 3), f32)
    r0 = np.random.default_rng(4242)
    n = 11
    for i in range(n):
        ang = TAU * (i + r0.uniform(-0.3, 0.3)) / n
        rr = r0.uniform(0.92, 1.12)
        x = CX + 560 * rr * math.cos(ang)
        y = CY + 40 + 700 * rr * math.sin(ang)
        x = min(max(x, -30), W + 30)
        y = min(max(y, -30), H + 30)
        rad = r0.uniform(26, 70)
        col = film(r0.choice([0.0, 0.12, 0.47, 0.78, 0.89]) + r0.uniform(-0.02, 0.02)) * 0.95 + 0.08
        amp = r0.uniform(0.10, 0.26)
        ph = r0.uniform(0, 1)
        hexa = False
        rot = r0.uniform(0, 1)
        x += 14 * math.cos(TAU * (tloop + ph))
        y += 10 * math.sin(TAU * (tloop + ph)) - 6 * math.sin(TAU * (2 * tloop + ph))
        pulse = pulse_fn(np.array([x]), np.array([y]))[0]
        amp = amp * (0.75 + 0.9 * pulse) * rng.uniform(0.9, 1.05)
        x0, x1 = int(max(x - rad - 4, 0)), int(min(x + rad + 5, W))
        y0, y1 = int(max(y - rad - 4, 0)), int(min(y + rad + 5, H))
        if x1 <= x0 or y1 <= y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1, dtype=f32) - x, np.arange(y0, y1, dtype=f32) - y)
        rr = np.hypot(X, Y)
        if hexa:
            ang = np.arctan2(Y, X) + rot
            rr = rr * np.cos(np.mod(ang, np.pi / 3) - np.pi / 6) / np.cos(np.pi / 6)
        disc = sstep(rad + 6, rad - 6, rr)
        rim = np.exp(-((rr - rad + 5) / 5) ** 2) * 0.35
        inner = 0.75 + 0.25 * samp(TEX_S, X * 0.06 + i * 30, Y * 0.06)
        val = (disc * inner + rim * disc) * amp
        out[y0:y1, x0:x1] += val[..., None] * col
    return out


# ----------------------------------------------------------------------------- scene
def ev_phase(t, start):
    return (t - start) % 1.0


PIN_EVENTS = [  # (specimen id, start)
    ('bfl_ul', 0.00), ('rb2', 0.17), ('bfl_lr', 0.33), ('rb6', 0.50), ('fl_ur', 0.67), ('rb9', 0.83)]


def pin_state(sid, t):
    for s, st in PIN_EVENTS:
        if s == sid:
            u = ev_phase(t, st)
            if u < 0.34:
                e = u / 0.34
                return dict(ext=e * e * (3 - 2 * e), float_u=None, alpha=1.0, lift=sstep(0.6, 1.0, e))
            if u < 0.74:
                fu = (u - 0.34) / 0.40
                return dict(ext=1.0, float_u=fu, alpha=1 - sstep(0.55, 1.0, fu), lift=1.0, dissolve=fu)
            if u < 0.88:
                return dict(ext=1.0, float_u=1.0, alpha=0.0, lift=1.0 - sstep(0.74, 0.88, u))
            e = (u - 0.88) / 0.12
            return dict(ext=0.0, float_u=None, alpha=sstep(0.0, 1.0, e), lift=0.0, condense=e)
    return dict(ext=0.0, float_u=None, alpha=1.0, lift=0.0)


def pulse_field(tloop):
    rp = -260 + tloop * 1380

    def f(x, y):
        r = np.hypot(x - CX, (y - CY) * 0.92)
        return np.exp(-((r - rp) / 110.0) ** 2) * sstep(0, 160, r + 40) + 0.5 * np.exp(-((r - rp + 260) / 160.0) ** 2) * sstep(0, 200, r)
    return f


_VEL = {}


def _velvet():
    """crushed-velvet ground lit by a soft spotlight pool; falls to true black at the frame edge."""
    if 'v' in _VEL:
        return _VEL['v']
    Xg, Yg = np.meshgrid(np.arange(W, dtype=f32), np.arange(H, dtype=f32))
    crush = samp(TEX_S, Xg * 0.05, Yg * 0.05)
    nap = 0.55 + 0.45 * np.tanh(2.5 * crush) + 0.25 * samp(TEX_M, Xg * 0.35, Yg * 0.35)
    sheen = np.clip(np.abs(np.gradient(crush * 6, axis=1)) + np.abs(np.gradient(crush * 6, axis=0)), 0, 1)
    pool = np.exp(-(((Xg - CX) / 500) ** 2 + ((Yg - CY) / 640) ** 2) * 1.1)
    v = (0.022 * nap + 0.03 * sheen) * pool ** 1.3
    out = v[..., None] * np.array([0.45, 0.42, 1.0], f32)
    _VEL['v'] = out.astype(f32)
    return _VEL['v']



def render(i, seed=None):
    tloop = (i % NDRAW) / NDRAW
    rng = np.random.default_rng(1000 + i if seed is None else seed)
    jx = (samp(TEX_S, *np.meshgrid(np.arange(W, dtype=f32) * 0.03 + rng.uniform(0, 500),
                                   np.arange(H, dtype=f32) * 0.03 + rng.uniform(0, 500))) * 0.7).astype(f32)
    jy = (samp(TEX_S, *np.meshgrid(np.arange(W, dtype=f32) * 0.03 + rng.uniform(0, 500),
                                   np.arange(H, dtype=f32) * 0.03 + rng.uniform(0, 500))) * 0.7).astype(f32)
    cv = Canvas(jx, jy)
    pf = pulse_field(tloop)
    hue = lambda: rng.uniform(-0.015, 0.015)

    # velvet: near-black with nap, falling to true black
    Xg, Yg = np.meshgrid(np.arange(W, dtype=f32), np.arange(H, dtype=f32))
    vel = _velvet()
    cv.rgb[:] = vel
    cv.rgb += far_sparkle(np.random.default_rng(99), rng, tloop)

    pins = []   # (x, y, colour index, sid)

    # ---- reliquary bead strands (under the specimens)
    bead_ring(cv, CX, CY + 20, 470, 600, 11, 3.2, 0.0, 'gold', hue=hue())
    bead_ring(cv, CX, CY + 20, 486, 616, 9, 2.2, 0.1, 'pearl', hue=hue())
    bead_ring(cv, CX, CY, 372, 372, 10, 3.0, 0.0, 'gold', hue=hue())

    # ---- outer specimens
    # upper butterflies (morpho)
    for sid, sgn in (('bfl_ul', -1), ('bfl_ur', 1)):
        ps = pin_state(sid, tloop)
        ph = 0.0 if sgn < 0 else 0.37
        fold = 0.74 + 0.26 * math.cos(TAU * (tloop + ph))
        fold = fold - 0.2 * ps['lift'] * (0.5 + 0.5 * math.sin(TAU * tloop * 4))
        p = butterfly(cv, CX + sgn * 350, 218, sgn * math.radians(-10), 195, 'morpho', fold, 0.02, lift=ps['lift'], hue=hue(), seed=1 if sgn < 0 else 2)
        pins.append((p, 4, sid))
    for sid, sgn in (('bfl_ll', -1), ('bfl_lr', 1)):
        ps = pin_state(sid, tloop)
        ph = 0.2 if sgn < 0 else 0.62
        fold = 0.74 + 0.26 * math.cos(TAU * (tloop + ph))
        fold = fold - 0.2 * ps['lift'] * (0.5 + 0.5 * math.sin(TAU * tloop * 4))
        p = butterfly(cv, CX + sgn * 345, 1080, sgn * math.radians(-12), 165, 'sunset', fold, 0.46, lift=ps['lift'], hue=hue(), seed=3 if sgn < 0 else 4)
        pins.append((p, 1, sid))
    # mini geodes
    geode(cv, 80, 662, 72, 11, 'emerald', 120, hue=hue())
    geode(cv, W - 80, 662, 72, 12, 'emerald', 120, hue=hue())
    # flowers
    for sid, (fx, fy, t0, npet, sz) in (('fl_ul', (100, 468, 0.93, 6, 52)), ('fl_ur', (W - 100, 468, 0.93, 6, 52)),
                                        ('fl_ll', (100, 858, 0.66, 5, 52)), ('fl_lr', (W - 100, 858, 0.66, 5, 52)),
                                        ('fl_tl', (CX - 158, 112, 0.02, 8, 34)), ('fl_tr', (CX + 158, 112, 0.02, 8, 34))):
        ps = pin_state(sid, tloop)
        p = flower(cv, fx, fy, sz, 0.3 if fx < CX else -0.3, t0, npet, lift=ps['lift'], hue=hue(), seed=len(sid) + fx)
        pins.append((p, 3, sid))
    # scallops & nautilus
    scallop(cv, 88, 1270, 84, math.radians(18), 0.60, hue=hue())
    scallop(cv, W - 88, 1270, 84, math.radians(-18), 0.60, hue=hue())
    nautilus(cv, CX, 1190, 140, math.radians(-90), tloop, hue=hue())

    # ---- beetle ring with gems between
    nring = 10
    rr = 318
    for k in range(nring):
        th = math.radians(-90 + (k + 0.5) * 360 / nring)
        gem(cv, CX + rr * math.cos(th), CY + rr * math.sin(th), 13 if k % 2 else 11, 'pearl' if k % 2 == 0 else 'ruby',
            hue=hue())
    for k in range(nring):
        th = math.radians(-90 + k * 360 / nring)
        bx, by = CX + rr * math.cos(th), CY + rr * math.sin(th)
        yy = (math.sin(th) + 1) / 2   # 0 top .. 1 bottom
        t0 = 0.22 + 0.30 * yy
        kind = k % 2
        L = 112 if kind == 0 else 96
        sid = 'rb%d' % k
        ps = pin_state(sid, tloop)
        tw = math.sin(TAU * (tloop * 2 + k * 0.37)) * (1 if k in (3, 7) else 0.3)
        p = beetle(cv, bx, by, th, L, t0, kind=kind, gait=None, twitch=tw, lift=ps['lift'], hue=hue(), seed=k)
        pins.append((p, (k * 2) % len(PIN_COLS), sid))

    # ---- top: the escaped beetle circling its empty pin
    pcx, pcy = CX, 140
    al = TAU * tloop
    rad = 50
    bx, by = pcx + rad * math.cos(al), pcy + rad * 0.8 * math.sin(al)
    heading = math.atan2(0.8 * math.cos(al), -math.sin(al))
    beetle(cv, bx, by, heading, 68, 0.30, kind=0, gait=tloop * 8, twitch=math.sin(TAU * tloop * 4), hue=hue(), seed=20)
    pins.append(((pcx, pcy), 0, 'empty'))

    # ---- centre: geode and the hummingbird
    bead_ring(cv, CX, CY, 246, 246, 8.5, 3.3, 0.05, 'pearl', hue=hue())
    geode(cv, CX, CY, 228, 7, 'sapphire', 560, hue=hue())
    bob = 5 * math.sin(TAU * tloop * 2)
    hummingbird(cv, CX + 30, CY + 4 + bob, 318, math.radians(4 * math.sin(TAU * tloop)), tloop, rng, hue=hue())

    # ---- pins on top
    dissolve_pts = []
    forced = []
    for p, ci, sid in pins:
        if p is None:
            continue
        ps = pin_state(sid, tloop)
        hp = pin(cv, p[0], p[1], PIN_COLS[ci], ext=ps['ext'], float_u=ps['float_u'], alpha=ps['alpha'], seed=len(sid))
        if hp is None:
            continue
        if ps['float_u'] is not None:
            fu = ps['float_u']
            forced.append((hp[0], hp[1], 26 + 30 * math.sin(math.pi * min(1, fu * 1.6)), 2.2 * ps['alpha'] + 0.4, 0))
            dissolve_pts.append((p, hp, fu))
        elif 0.05 < ps['ext'] < 1:
            forced.append((hp[0], hp[1], 8 + 12 * ps['ext'], 0.6 + 0.6 * ps['ext'], 4))
        elif ps.get('condense') is not None:
            forced.append((hp[0], hp[1], 10 + 30 * (1 - ps['condense']), 1.5 * (1 - ps['condense']) + 0.3, 3))

    surface = cv.rgb.copy()
    # ---- light pulse through the arrangement
    pulse = pf(Xg, Yg)
    lit = cv.rgb * (1 + 0.55 * pulse * cv.cov)[..., None]
    Wm = cv.glit * cv.cov * (0.30 + 1.9 * pulse) + 0.004 * cv.cov
    # pin dissolution: a puff of extra glitter around the dissolving pin
    for (p, hp, fu) in dissolve_pts:
        # a trail of sparkle from the empty pin hole up to the floating pin; pin crumbles into dust as it fades
        x0_, y0_ = int(max(min(p[0], hp[0]) - 60, 0)), int(max(min(p[1], hp[1]) - 60, 0))
        x1_, y1_ = int(min(max(p[0], hp[0]) + 60, W)), int(min(max(p[1], hp[1]) + 60, H))
        sx, sy = Xg[y0_:y1_, x0_:x1_], Yg[y0_:y1_, x0_:x1_]
        d, h = seg_d(sx, sy, p[0], p[1], hp[2], hp[3])
        trail = np.exp(-(d / (4 + 10 * h)) ** 2) * h ** 2 * 0.06
        dh = np.hypot(sx - (hp[0] + hp[2]) / 2, sy - (hp[1] + hp[3]) / 2)
        crumble = np.exp(-(dh / (14 + 30 * fu)) ** 2) * 0.25 * sstep(0.35, 0.9, fu)
        Wm[y0_:y1_, x0_:x1_] += trail + crumble
    sp = glitter(surface, Wm, rng, n_dots=7000, n_flares=650, forced=forced)
    img = lit + sp
    # ---- bloom (halation)
    br = np.clip(img - 0.55, 0, None)
    bl = np.empty_like(br)
    for c in range(3):
        bl[..., c] = ndimage.gaussian_filter(br[..., c], 3.0) * 0.45 + ndimage.gaussian_filter(br[..., c], 14.0) * 0.35
    img = img + bl
    img = img + bokeh(tloop, rng, pf)
    # ---- tone map
    img = np.clip(img, 0, None)
    lm = img.max(-1, keepdims=True)
    tm = 1 - np.exp(-1.25 * lm)
    img = img * (tm / np.maximum(lm, 1e-6))
    img = np.clip(img, 0, 1) ** (1 / 1.4)
    return (img * 255 + rng.uniform(0, 1, img.shape)).clip(0, 255).astype(np.uint8)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        n = int(sys.argv[2])
        t = time.time()
        im = render(n)
        Image.fromarray(im).save(sys.argv[3])
        print('drawing %d in %.1fs' % (n, time.time() - t))
    elif mode == 'frames':
        a, b, od = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        os.makedirs(od, exist_ok=True)
        for n in range(a, b):
            t = time.time()
            Image.fromarray(render(n)).save(os.path.join(od, 'd%03d.png' % n))
            print('drawing %d in %.1fs' % (n, time.time() - t), flush=True)
