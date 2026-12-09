"""02 - The Diver.  Coloured pencil on mid-blue toned paper, simulated in numpy/numba.

usage:  python3 render.py still [frame]      -> work/still_<frame>.png
        python3 render.py frames a b         -> work/frames/f_####.png
"""
import os
import sys
import time
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pencil import stroke_tex, tooth_tex, deposit, sstep, lay, RGBA, over  # noqa

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
CACHE = os.path.join(WORK, "cache")
W, H = 1080, 1920
NF = 60
TAU = 2 * np.pi


def C(*rgb):
    return np.array(rgb, np.float32) / 255.0


PAPER = C(84, 117, 150)
# pencils
DKNAVY = C(20, 26, 48)
INDIGO = C(36, 44, 86)
PRUSS = C(28, 64, 102)
BLUEGREY = C(76, 104, 134)
TEALP = C(30, 112, 122)
AQUA = C(112, 188, 192)
SKY = C(158, 202, 224)
WHITE = C(247, 246, 239)
CREAMP = C(238, 228, 198)
SANDP = C(216, 194, 148)
OCHRE = C(212, 160, 72)
BRASS = C(180, 132, 54)
BURNT = C(122, 72, 40)
CORAL = C(234, 116, 90)
OLIVE = C(92, 104, 56)
SEPIA = C(60, 42, 36)

YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


# ------------------------------------------------------------------ helpers
def poly_mask_full(polys, shape=(H, W), ss=3, off=(0, 0)):
    """antialiased mask of one or several polygons in a (h,w) canvas with offset (x0,y0)"""
    h, w = shape
    im = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    if polys and np.ndim(polys[0]) == 1:
        polys = [polys]
    for p in polys:
        d.polygon([((x - off[0]) * ss, (y - off[1]) * ss) for x, y in p], fill=255)
    return np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255.0


def line_mask(pts_list, width, shape=(H, W), ss=3, off=(0, 0)):
    h, w = shape
    im = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    for pts in pts_list:
        d.line([((x - off[0]) * ss, (y - off[1]) * ss) for x, y in pts], fill=255, width=max(1, int(width * ss)),
               joint="curve")
    return np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255.0


def soft(m, s):
    return ndi.gaussian_filter(m, s) if s > 0 else m


def lowfreq(shape, scale, seed):
    rng = np.random.default_rng(seed)
    n = rng.standard_normal((shape[0] // 8 + 2, shape[1] // 8 + 2)).astype(np.float32)
    n = ndi.gaussian_filter(n, scale / 8.0)
    n /= n.std() + 1e-9
    return ndi.zoom(n, 8, order=1)[:shape[0], :shape[1]]


def cached(name, fn):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name + ".npy")
    if os.path.exists(p):
        return np.load(p)
    a = fn()
    np.save(p, a)
    return a


def bez(P, u):
    P = np.asarray(P, float)
    u = np.asarray(u, float)[..., None]
    return ((1 - u) ** 3 * P[0] + 3 * (1 - u) ** 2 * u * P[1] + 3 * (1 - u) * u ** 2 * P[2] + u ** 3 * P[3])


@njit(cache=True)
def warp_rows(src, dx):
    """shift each row of src (h,w,c) horizontally by dx[row] with linear interpolation"""
    h, w, c = src.shape
    out = np.zeros_like(src)
    for y in range(h):
        d = dx[y]
        for x in range(w):
            sx = x - d
            x0 = int(np.floor(sx))
            f = sx - x0
            if x0 < 0 or x0 + 1 >= w:
                continue
            for k in range(c):
                out[y, x, k] = src[y, x0, k] * (1 - f) + src[y, x0 + 1, k] * f
    return out


# ------------------------------------------------------------------ textures (locked to paper)
TEX = {}


def textures():
    if TEX:
        return TEX
    t0 = time.time()
    lf = lowfreq((H, W), 90, 3)
    TEX["tooth"] = cached("tooth", lambda: tooth_tex((H, W), 1))
    TEX["water"] = cached("water", lambda: stroke_tex((H, W), np.radians(-62) + 0.12 * lf, L=26, seed=11, width=0.7))
    TEX["water2"] = cached("water2", lambda: stroke_tex((H, W), np.radians(-18) + 0.10 * lf, L=20, seed=12, width=0.7))
    TEX["shaft"] = cached("shaft", lambda: stroke_tex((H, W), np.radians(73.5) + 0.03 * lf, L=30, seed=13, width=0.7))
    TEX["sand"] = cached("sand", lambda: stroke_tex((H, W), np.radians(-7) + 0.15 * lf, L=22, seed=14, width=0.7))
    TEX["gen"] = cached("gen", lambda: stroke_tex((H, W), np.radians(48) + 0.2 * lf, L=14, seed=15, width=0.65))
    TEX["vert"] = cached("vert", lambda: stroke_tex((H, W), np.radians(84) + 0.1 * lf, L=18, seed=16, width=0.65))
    print("textures %.1fs" % (time.time() - t0), flush=True)
    return TEX


# ================================================================== water
def build_water(img):
    T = textures()
    tooth = T["tooth"]
    y = YY
    lf = lowfreq((H, W), 160, 21)
    # surface glow at the top, deep indigo below, vignette into the corners
    cx = np.abs(XX - 560) / 560.0
    deep = sstep(820, 1750, y) * 0.55 + 0.25 * sstep(0.55, 1.0, cx) * sstep(300, 1500, y)
    lay(img, deposit(0.34 * sstep(200, 900, y) + 0.04 * lf, T["water"], tooth), PRUSS, 0.85)
    lay(img, deposit(deep + 0.05 * lf, T["water2"], tooth), INDIGO, 0.85)
    lay(img, deposit(0.42 * (1 - sstep(0, 1150, y)) + 0.06 * lf, T["water"], tooth), SKY, 0.9)
    lay(img, deposit(0.30 * (1 - sstep(0, 650, y)), T["water2"], tooth), WHITE, 0.9)
    lay(img, deposit(0.28 * sstep(300, 900, y) * (1 - sstep(1200, 1700, y)) + 0.05 * lf, T["gen"], tooth), TEALP, 0.7)


# ================================================================== shafts of light
SHAFT_A = np.radians(73.5)
SHAFTS = [(60, 34), (230, 52), (390, 40), (520, 70), (700, 46), (860, 60), (980, 40)]


def shaft_field(t):
    dx, dy = np.cos(SHAFT_A), np.sin(SHAFT_A)
    along = XX * dx + YY * dy
    acc = np.zeros((H, W), np.float32)
    for k, (x0, w0) in enumerate(SHAFTS):
        sway = 7 * np.sin(TAU * t + 1.3 * k)
        # perpendicular distance from the shaft centre line (through (x0+sway, 0))
        perp = (XX - (x0 + sway)) * dy - YY * dx
        wid = w0 * (0.55 + 0.9 * YY / H)
        prof = np.exp(-(perp / wid) ** 2 * 2.2)
        ripple = 0.72 + 0.28 * np.sin(TAU * (along / 260.0 - t) + 2.1 * k) * np.sin(TAU * (along / 610.0 + t) + k)
        fade = 1 - sstep(1450, 1820, YY)
        acc += prof * ripple * fade * (0.8 + 0.2 * np.cos(k * 1.7))
    return np.clip(acc, 0, 1.2)


# ================================================================== whale
WP = [(40, 175), (390, 250), (700, 470), (1040, 565)]


def whale_w(u):
    us = [0.0, 0.08, 0.25, 0.45, 0.62, 0.78, 0.9, 0.96, 1.0]
    ws = [20, 30, 64, 102, 114, 110, 95, 78, 70]
    w = np.interp(u, us, ws)
    return w * np.sqrt(np.clip((1.0 - u) / 0.065, 0, 1))


def whale_frame():
    us = np.linspace(0, 1, 1400)
    sp = bez(WP, us)
    tg = np.gradient(sp, axis=0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True)
    nm = np.stack([-tg[:, 1], tg[:, 0]], 1)  # points "down-left" (near side) for this spine
    if nm[700, 1] < 0:
        nm = -nm
    return us, sp, tg, nm


def build_whale():
    """returns RGBA layer covering the whale (static), and its body mask"""
    T = textures()
    tooth = T["tooth"]
    us, sp, tg, nm = whale_frame()
    tree = cKDTree(sp)
    y0, y1 = 0, 900
    yy, xx = YY[y0:y1], XX[y0:y1]
    pts = np.stack([xx.ravel(), yy.ravel()], 1)
    dist, idx = tree.query(pts)
    idx = idx.reshape(xx.shape)
    u = us[idx]
    dvec = np.stack([xx - sp[idx, 0], yy - sp[idx, 1]], -1)
    d = (dvec * nm[idx]).sum(-1)
    along = (dvec * tg[idx]).sum(-1)
    w = whale_w(u)
    f = d / np.maximum(w, 1e-3)
    inside = np.abs(d) - w
    # beyond the tip / tail: exclude points whose nearest is an end with along-offset
    endcut = ((idx == 0) & (along < -1)) | ((idx == len(us) - 1) & (along > 0.5))
    M = sstep(1.2, -1.2, inside) * (~endcut)
    # flukes at the tail
    t0, n0 = tg[0], nm[0]
    base = sp[0]
    fl = []
    for sgn in (1, -1):
        tip = base + n0 * sgn * 210 - t0 * 70
        lead = [base + t0 * 20 + n0 * sgn * 10, base + n0 * sgn * 120 + t0 * 4, tip + t0 * 18 + n0 * sgn * 10, tip]
        trail = [tip - t0 * 6, base + n0 * sgn * 140 - t0 * 64, base + n0 * sgn * 30 - t0 * 30, base - t0 * 26]
        fl.append(np.array(lead + trail))
    FM = poly_mask_full([p for p in fl], shape=(y1 - y0, W))
    M = np.maximum(M, FM)
    af = np.abs(f)
    belly = sstep(0.42, 0.6, u) * (1 - sstep(0.985, 1.0, u))

    L = RGBA(y1 - y0, W)
    tw = stroke_tex((y1 - y0, W), np.arctan2(tg[idx, 1], tg[idx, 0]).astype(np.float32), L=26, seed=31, width=0.7)
    tx = stroke_tex((y1 - y0, W), (np.arctan2(tg[idx, 1], tg[idx, 0]) + 1.1).astype(np.float32), L=14, seed=32, width=0.7)
    to = tooth[y0:y1]
    lfm = lowfreq((y1 - y0, W), 30, 33)
    # base: prussian everywhere, indigo deepening to the flanks and far (upper) side
    L.lay(deposit(M * 0.78, tw, to, burnish=0.6), PRUSS)
    far = sstep(0.0, -1.0, f)
    L.lay(deposit(M * (0.30 + 0.45 * sstep(0.35, 1.0, af) + 0.22 * far) * (1 - 0.55 * belly * (1 - sstep(0.2, 0.8, af))),
                  tx, to, burnish=0.5), INDIGO)
    L.lay(deposit(M * 0.55 * far * sstep(0.5, 1.0, af), tw, to), DKNAVY, 0.8)
    # mottling: pale dabs scattered over the flanks and tail stock
    rng = np.random.default_rng(5)
    mot = np.zeros_like(M)
    for _ in range(420):
        k = rng.integers(40, 1300)
        ff = rng.uniform(-1, 1)
        if belly[0, 0] * 0 + (us[k] > 0.5 and abs(ff) < 0.55):
            continue
        c = sp[k] + nm[k] * whale_w(us[k]) * ff
        r = rng.uniform(3, 9)
        cy, cx = c[1], c[0]
        ys, xs = int(cy - 12), int(cx - 14)
        if ys < 0 or xs < 0 or ys + 24 > y1 or xs + 28 > W:
            continue
        a = np.arctan2(tg[k, 1], tg[k, 0])
        yy2, xx2 = np.mgrid[ys:ys + 24, xs:xs + 28]
        e1 = ((xx2 - cx) * np.cos(a) + (yy2 - cy) * np.sin(a)) / (r * 1.8)
        e2 = (-(xx2 - cx) * np.sin(a) + (yy2 - cy) * np.cos(a)) / r
        mot[ys:ys + 24, xs:xs + 28] = np.maximum(mot[ys:ys + 24, xs:xs + 28], np.clip(1.2 - (e1 ** 2 + e2 ** 2), 0, 1))
    L.lay(deposit(mot * M * 0.45, tw, to), BLUEGREY)
    L.lay(deposit(mot * M * 0.28, tw, to), SKY, 0.8)
    # belly: paler, cool grey-blue with aqua reflected light
    L.lay(deposit(M * belly * (1 - sstep(0.15, 0.85, af)) * 0.55, tw, to, burnish=0.4), BLUEGREY)
    L.lay(deposit(M * belly * (1 - sstep(0.05, 0.8, af)) * 0.36, tw, to), AQUA, 0.75)
    # rim light along the upper (far) silhouette against the bright surface water
    rim = M * sstep(-0.78, -0.97, f) * (1 - sstep(0.97, 1.0, u))
    L.lay(deposit(rim * 0.55, tw, to), SKY)
    L.lay(deposit(rim * 0.35, tw, to), WHITE, 0.8)
    # throat pleats: dark grooves with white ridges
    pleat_lines = []
    pleat_hi = []
    nP = 26
    for j, fj in enumerate(np.linspace(-0.86, 0.86, nP)):
        ustart = 0.53 + 0.05 * np.abs(np.sin(j * 1.9)) + 0.04 * abs(fj)
        uu = np.linspace(ustart, 0.992, 140)
        ii = np.clip((uu * (len(us) - 1)).astype(int), 0, len(us) - 1)
        p = sp[ii] + nm[ii] * (whale_w(uu) * fj)[:, None]
        q = p + nm[ii] * 2.2
        pleat_lines.append(p)
        pleat_hi.append(q)
    PL = line_mask(pleat_lines, 1.6, shape=(y1 - y0, W)) * M
    PH = line_mask(pleat_hi, 1.6, shape=(y1 - y0, W)) * M
    L.lay(deposit(PL * 0.85, tw, to, burnish=0.6), DKNAVY, 0.9)
    L.shaftmask_hi = PH
    # outline: a firm indigo contour pencilled around the silhouette
    edge = M * (1 - sstep(-2.5, -0.5, inside)) * (FM < 0.5)
    L.lay(deposit(edge * 0.8, tw, to), DKNAVY, 0.8)
    L.mask = M
    L.u, L.f = u, f
    return L


def fin_geometry():
    us, sp, tg, nm = whale_frame()
    k = int(0.665 * (len(us) - 1))
    root = sp[k] + nm[k] * whale_w(us[k]) * 0.72
    dirv = np.array([-0.62, 0.78])
    dirv /= np.linalg.norm(dirv)
    perp = np.array([dirv[1], -dirv[0]])  # toward the head side
    Ln = 245
    v = np.linspace(0, 1, 40)
    curve = 18 * v ** 2
    halfw = 22 * (1 - v) ** 0.7 + 3
    cen = root[None] + dirv[None] * (Ln * v)[:, None] + perp[None] * curve[:, None]
    lead = cen + perp[None] * (halfw * 1.15)[:, None]
    trail = cen - perp[None] * (halfw * 0.85)[:, None]
    tip = cen[-1] + dirv * 6
    poly = np.concatenate([lead, [tip], trail[::-1]])
    return root, poly, lead, cen


def build_fin():
    T = textures()
    root, poly, lead, cen = fin_geometry()
    x0, y0 = int(poly[:, 0].min()) - 30, int(poly[:, 1].min()) - 30
    x1, y1 = int(poly[:, 0].max()) + 30, int(poly[:, 1].max()) + 30
    h, w = y1 - y0, x1 - x0
    M = poly_mask_full([poly], shape=(h, w), off=(x0, y0))
    lm = line_mask([lead], 7, shape=(h, w), off=(x0, y0)) * M
    v = np.zeros((h, w), np.float32)
    # distance along fin for tip whitening
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = (xx - root[0]) * (cen[-1][0] - root[0]) + (yy - root[1]) * (cen[-1][1] - root[1])
    d /= ((cen[-1] - root) ** 2).sum()
    ang = np.arctan2(cen[-1][1] - root[1], cen[-1][0] - root[0])
    tex = stroke_tex((h, w), np.float32(ang), L=18, seed=41, width=0.7)
    to = T["tooth"][y0:y1, x0:x1]
    L = RGBA(h, w)
    L.lay(deposit(M * 0.8, tex, to, burnish=0.5), PRUSS)
    L.lay(deposit(M * (0.35 + 0.3 * (1 - sstep(0.0, 0.6, d))), tex, to), INDIGO)
    L.lay(deposit(M * sstep(0.55, 0.95, d) * 0.7, tex, to, burnish=0.6), SKY)
    L.lay(deposit(M * sstep(0.7, 1.0, d) * 0.75, tex, to, burnish=0.7), WHITE)
    L.lay(deposit(lm * 0.6, tex, to), WHITE, 0.85)
    edge = M * (1 - sstep(0.0, 0.5, ndi.distance_transform_edt(M > 0.5) / 2.0))
    L.lay(deposit(edge * 0.7, tex, to), DKNAVY, 0.8)
    return L, (x0, y0), root


def rotate_layer(L, center, ang):
    """rotate an RGBA layer about center (absolute coords of its own canvas offset applied outside)"""
    h, w = L.A.shape
    cy, cx = center[1], center[0]
    c, s = np.cos(ang), np.sin(ang)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sx = c * (xx - cx) + s * (yy - cy) + cx
    sy = -s * (xx - cx) + c * (yy - cy) + cy
    out = RGBA(h, w)
    out.A = ndi.map_coordinates(L.A, [sy, sx], order=1, mode="constant")
    out.P = np.stack([ndi.map_coordinates(L.P[..., k], [sy, sx], order=1, mode="constant") for k in range(3)], -1)
    return out


# ================================================================== seabed
HORIZON = 1555


def build_seabed(L):
    T = textures()
    tooth = T["tooth"]
    near = sstep(HORIZON - 10, H, YY)
    m = sstep(HORIZON - 25, HORIZON + 35, YY + 10 * np.sin(XX / 140.0) + 6 * np.sin(XX / 53.0 + 1))
    lf = lowfreq((H, W), 60, 51)
    # light pool around the diver from the shafts
    pool = np.exp(-(((XX - 560) / 330.0) ** 2 + ((YY - 1690) / 120.0) ** 2))
    L.lay(deposit(m * (0.22 + 0.45 * near) + 0.05 * lf * m, T["sand"], tooth), SANDP, 0.9)
    L.lay(deposit(m * (0.15 + 0.35 * near) * (0.5 + 0.5 * pool), T["sand"], tooth), CREAMP, 0.85)
    L.lay(deposit(m * pool * 0.42, T["sand"], tooth), WHITE, 0.8)
    # distance haze: blue-grey over the far sand
    L.lay(deposit(m * (1 - sstep(HORIZON, 1720, YY)) * 0.5, T["sand"], tooth), BLUEGREY, 0.8)
    L.lay(deposit(m * (1 - sstep(HORIZON, 1650, YY)) * 0.3, T["water"], tooth), SKY, 0.7)
    # sand ripples: curved ochre lines with perspective spacing
    lines = []
    for k in range(26):
        s = k / 25.0
        y = HORIZON + 30 + (H - HORIZON) * s ** 1.6
        xs = np.linspace(-20, W + 20, 160)
        amp = 3 + 9 * s
        ys = y + amp * np.sin(xs / (60 + 80 * s) + k * 1.3) + 4 * np.sin(xs / 23.0 + k)
        lines.append(np.stack([xs, ys], 1))
    RL = line_mask(lines, 1.0, ss=2)
    L.lay(deposit(RL * m * (0.35 + 0.4 * near) * (0.6 + 0.4 * lf), T["sand"], tooth), OCHRE, 0.7)
    RL2 = ndi.shift(RL, (-2.5, 0), order=1)
    L.lay(deposit(RL2 * m * 0.35 * near, T["sand"], tooth), WHITE, 0.6)
    # rocks with coral accents
    rocks = [((150, 1760), 120, 60), ((930, 1800), 140, 70), ((330, 1640), 50, 22), ((800, 1655), 42, 18)]
    for (cx, cy), rx, ry in rocks:
        e = ((XX - cx) / rx) ** 2 + ((YY - cy) / ry) ** 2
        R = sstep(1.05, 0.95, e) * (YY < cy + ry * 0.45)
        lit = sstep(0.4, -0.6, (XX - cx) / rx + (YY - cy) / ry)
        L.lay(deposit(R * 0.75, T["gen"], tooth, burnish=0.4), BLUEGREY)
        L.lay(deposit(R * (0.25 + 0.5 * (1 - lit)), T["gen"], tooth), INDIGO)
        L.lay(deposit(R * lit * 0.45, T["gen"], tooth), SANDP, 0.8)
    # shadow beneath the diver
    sh = np.exp(-(((XX - 548) / 70.0) ** 2 + ((YY - 1652) / 9.0) ** 2))
    L.lay(deposit(sh * 0.65, T["sand"], tooth), INDIGO, 0.8)


def coral_fans(L):
    T = textures()
    tooth = T["tooth"]
    rng = np.random.default_rng(61)
    fans = [((110, 1735), 70, -0.3), ((205, 1752), 46, 0.25), ((960, 1770), 80, 0.2), ((875, 1790), 52, -0.2),
            ((345, 1628), 30, 0.1)]
    branches = []
    for (x0, y0), hgt, lean in fans:
        stack = [((x0, y0), -np.pi / 2 + lean, hgt, 0)]
        while stack:
            (x, y), a, ln, dep = stack.pop()
            x2, y2 = x + np.cos(a) * ln * 0.45, y + np.sin(a) * ln * 0.45
            branches.append(((x, y), (x2, y2), max(3.2 - dep * 0.7, 0.9)))
            if dep < 4:
                for da in (-0.45, 0.4):
                    stack.append(((x2, y2), a + da + rng.uniform(-0.15, 0.15), ln * 0.78, dep + 1))
    for wdt in (3.2, 2.5, 1.8, 1.2, 0.9):
        segs = [[p, q] for p, q, ww in branches if abs(ww - wdt) < 0.36]
        if not segs:
            continue
        M = line_mask(segs, wdt, ss=3)
        L.lay(deposit(M * 0.85, T["gen"], tooth, burnish=0.5), CORAL, 0.95)
        L.lay(deposit(ndi.shift(M, (0, 1.5)) * M * 0.45, T["gen"], tooth), BURNT, 0.7)


# ================================================================== kelp
KELP = [  # x0, base y, height, bend, depth(0 far,1 mid,2 front), phase
    (150, 1585, 760, 60, 0, 0.1), (300, 1580, 640, -40, 0, 0.6), (880, 1585, 820, -70, 0, 0.35),
    (1000, 1590, 700, 30, 0, 0.8),
    (60, 1700, 1050, 90, 1, 0.25), (250, 1690, 900, 50, 1, 0.55), (790, 1700, 980, -60, 1, 0.9),
    (930, 1720, 1080, -40, 1, 0.15),
    (-30, 1960, 1500, 130, 2, 0.45), (1090, 1960, 1400, -150, 2, 0.7),
]


def kelp_strand(spec, seed):
    x0, yb, hgt, bend, depth, ph = spec
    rng = np.random.default_rng(seed)
    sc = (0.6, 0.85, 1.25)[depth]
    s = np.linspace(0, 1, 200)
    xs = x0 + bend * s ** 2 + 10 * sc * np.sin(3.1 * s + ph * 6)
    ys = yb - hgt * s
    stipe = np.stack([xs, ys], 1)
    pad = int(170 * sc)
    bx0, bx1 = int(xs.min()) - pad, int(xs.max()) + pad
    by0, by1 = int(ys.min()) - pad, int(yb) + 10
    h, w = by1 - by0, bx1 - bx0
    off = (bx0, by0)
    blades_lit, blades_sh, bladders, veins, angs = [], [], [], [], []
    n = int(hgt / (46 * sc))
    for i in range(n):
        sv = 0.06 + 0.92 * (i + rng.uniform(-0.2, 0.2)) / n
        k = int(np.clip(sv, 0, 1) * 199)
        base = stipe[k]
        side = 1 if i % 2 == 0 else -1
        ang = -np.pi / 2 + side * rng.uniform(0.35, 0.75)
        ln = rng.uniform(70, 125) * sc * (1.0 - 0.35 * sv)
        wid = rng.uniform(9, 14) * sc
        droop = rng.uniform(-0.25, 0.1) * side
        v = np.linspace(0, 1, 28)
        dvec = np.array([np.cos(ang), np.sin(ang)])
        pvec = np.array([-dvec[1], dvec[0]])
        cen = base[None] + dvec[None] * (ln * v)[:, None] + pvec[None] * (droop * ln * v ** 2)[:, None]
        hw = wid * np.sin(np.pi * np.clip(v * 0.95 + 0.04, 0, 1)) ** 0.7 * (1 - 0.25 * v)
        up = cen + pvec[None] * hw[:, None]
        dn = cen - pvec[None] * hw[:, None]
        # which half faces the light (up-left)?
        if (pvec[1] < 0):
            lit, sh = up, dn
        else:
            lit, sh = dn, up
        blades_lit.append(np.concatenate([lit, cen[::-1]]))
        blades_sh.append(np.concatenate([cen, sh[::-1]]))
        veins.append(cen)
        bladders.append((base + dvec * 4 * sc, 5.0 * sc))
        angs.append((np.concatenate([lit, sh[::-1]]), ang))
    shape = (h, w)
    STP = line_mask([stipe], (5.0 if depth < 2 else 9.0) * (1.0 if depth else 0.8), shape=shape, off=off)
    ML = poly_mask_full(blades_lit, shape=shape, off=off)
    MS = poly_mask_full(blades_sh, shape=shape, off=off)
    VN = line_mask(veins, 1.1 * sc, shape=shape, off=off)
    BL = np.zeros(shape, np.float32)
    yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
    for (c, r) in bladders:
        BL = np.maximum(BL, np.clip(r + 0.5 - np.hypot(xx - c[0], yy - c[1]), 0, 1))
    # direction field for strokes: blades along their own angle, stipe vertical
    angf = np.full(shape, -np.pi / 2 + 0.05, np.float32)
    for poly, a in angs:
        m = poly_mask_full([poly], shape=shape, off=off, ss=1) > 0.5
        angf[m] = a
    tex = stroke_tex(shape, angf, L=int(16 * sc) + 6, seed=seed + 100, width=0.65)
    tooth = textures()["tooth"]
    to = tooth[np.clip(np.arange(by0, by1), 0, H - 1)][:, np.clip(np.arange(bx0, bx1), 0, W - 1)]
    M = np.clip(ML + MS + STP + BL, 0, 1)
    L = RGBA(h, w)
    if depth == 0:   # far: hazy, blue, low contrast
        L.lay(deposit(M * 0.62, tex, to), BLUEGREY, 0.85)
        L.lay(deposit(MS * 0.4 + STP * 0.3, tex, to), PRUSS, 0.6)
        L.lay(deposit(ML * 0.38, tex, to), AQUA, 0.6)
        L.lay(deposit(ML * 0.16, tex, to), OCHRE, 0.5)
    elif depth == 1:
        L.lay(deposit(M * 0.78, tex, to, burnish=0.5), OLIVE)
        L.lay(deposit(MS * 0.62 + STP * 0.4, tex, to), TEALP, 0.85)
        L.lay(deposit(MS * 0.38, tex, to), INDIGO, 0.8)
        L.lay(deposit(ML * 0.6, tex, to, burnish=0.4), OCHRE, 0.85)
        L.lay(deposit(ML * 0.3, tex, to), SANDP, 0.6)
        L.lay(deposit(VN * M * 0.55, tex, to), BURNT, 0.7)
        L.lay(deposit(BL * 0.7, tex, to, burnish=0.6), BRASS)
        L.lay(deposit(BL * 0.4, tex, to), CREAMP, 0.6)
        # haze toward the water colour
        L.lay(deposit(M * 0.22, tex, to), BLUEGREY, 0.5)
    else:            # front: rich, dark, warm-edged
        L.lay(deposit(M * 0.85, tex, to, burnish=0.7), OLIVE)
        L.lay(deposit(MS * 0.7 + STP * 0.5, tex, to, burnish=0.5), INDIGO, 0.9)
        L.lay(deposit(ML * 0.25 + MS * 0.35, tex, to), TEALP, 0.7)
        L.lay(deposit(ML * 0.62, tex, to, burnish=0.5), BRASS)
        L.lay(deposit(ML * 0.35, tex, to), OCHRE, 0.8)
        L.lay(deposit(VN * M * 0.6, tex, to), SEPIA, 0.8)
        L.lay(deposit(BL * 0.8, tex, to, burnish=0.7), OCHRE)
    # edge accent: a thin darker contour
    e = M * (1 - sstep(0.3, 0.9, ndi.gaussian_filter(M, 1.0) * M))
    L.lay(deposit(e * (0.5 if depth else 0.35), tex, to), INDIGO if depth else PRUSS, 0.7)
    return dict(L=L, off=off, yb=yb, hgt=hgt, depth=depth, ph=ph)


def kelp_frame(K, t):
    L, (bx0, by0) = K["L"], K["off"]
    h, w = L.A.shape
    rows = np.arange(by0, by0 + h, dtype=np.float32)
    f = np.clip((K["yb"] - rows) / K["hgt"], 0, 1.2)
    amp = (10, 18, 26)[K["depth"]]
    dx = amp * f ** 1.6 * np.sin(TAU * (t + K["ph"]) - 1.4 * f) + 0.3 * amp * f ** 2 * np.sin(TAU * (2 * t + K["ph"] * 1.7) - 2.5 * f)
    src = np.concatenate([L.P, L.A[..., None]], -1).astype(np.float32)
    out = warp_rows(src, dx.astype(np.float32))
    R = RGBA(h, w)
    R.P, R.A = out[..., :3], out[..., 3]
    return R


def over_clip(img, L, x0, y0):
    h, w = L.A.shape
    ys0, xs0 = max(y0, 0), max(x0, 0)
    ys1, xs1 = min(y0 + h, H), min(x0 + w, W)
    if ys1 <= ys0 or xs1 <= xs0:
        return
    sub = img[ys0:ys1, xs0:xs1]
    A = L.A[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
    P = L.P[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
    sub *= (1 - A[..., None])
    sub += P


# ================================================================== diver
DX, DY = 548, 1652   # feet


def build_diver():
    T = textures()
    x0, y0, x1, y1 = DX - 140, DY - 340, DX + 140, DY + 16
    h, w = y1 - y0, x1 - x0
    off = (x0, y0)
    sh = (h, w)

    def P(pts):
        return [(DX + x, DY + y) for x, y in pts]

    def pm(pts, ss=4):
        return poly_mask_full([P(pts)], shape=sh, off=off, ss=ss)

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    lx, ly = xx - DX, yy - DY
    to = T["tooth"][y0:y1, x0:x1]
    tv = stroke_tex(sh, np.float32(np.radians(80)), L=12, seed=71, width=0.6)
    tg = stroke_tex(sh, np.float32(np.radians(35)), L=10, seed=72, width=0.6)
    L = RGBA(h, w)

    def disc(cx, cy, r, sy=1.0):
        return np.clip(r + 0.5 - np.hypot(lx - cx, (ly - cy) / sy), 0, 1)

    # -- canvas suit
    legL = pm([(-31, -26), (-7, -26), (-5, -112), (-33, -112)])
    legR = pm([(5, -26), (29, -26), (31, -112), (3, -112)])
    torso = pm([(-38, -112), (36, -112), (40, -160), (44, -200), (-44, -200), (-41, -160)])
    armL = pm([(-44, -200), (-30, -196), (-40, -150), (-46, -128), (-58, -130), (-56, -160)])
    armR = pm([(30, -196), (46, -200), (60, -168), (64, -136), (52, -132), (46, -158)])
    suit = np.clip(legL + legR + torso + armL + armR, 0, 1)
    # light from upper left: shade the right side and creases
    shade = sstep(-20, 40, lx + 0.15 * (ly + 150))
    L.lay(deposit(suit * 0.72, tv, to, burnish=0.4), CREAMP)
    L.lay(deposit(suit * 0.30, tg, to), SANDP, 0.8)
    L.lay(deposit(suit * (0.18 + 0.45 * shade), tg, to), BLUEGREY)
    L.lay(deposit(suit * 0.35 * shade, tv, to), INDIGO, 0.7)
    # creases
    creases = []
    for yc in (-40, -62, -84, -140, -172):
        creases.append([(DX - 30, DY + yc), (DX - 18, DY + yc + 5), (DX - 8, DY + yc)])
        creases.append([(DX + 6, DY + yc + 2), (DX + 17, DY + yc - 3), (DX + 28, DY + yc + 3)])
    CR = line_mask(creases, 1.2, shape=sh, off=off) * suit
    L.lay(deposit(CR * 0.55, tv, to), INDIGO, 0.6)
    L.lay(deposit(ndi.shift(CR, (-1.5, 0)) * suit * 0.45 * (1 - shade), tv, to), WHITE, 0.7)
    # aqua rim light on the right edge (water bounce)
    rimR = suit * (1 - sstep(0.3, 0.9, ndi.shift(suit, (0, 3), order=1)))
    L.lay(deposit(rimR * 0.5, tv, to), AQUA, 0.8)
    # -- belt, weights, boots
    belt = pm([(-40, -110), (38, -110), (38, -121), (-40, -121)])
    L.lay(deposit(belt * 0.9, tg, to, burnish=0.6), SEPIA)
    L.lay(deposit(pm([(-6, -110), (6, -110), (6, -121), (-6, -121)]) * 0.9, tg, to, burnish=0.7), OCHRE)
    wt = pm([(-30, -150), (24, -150), (28, -188), (-34, -188)])
    L.lay(deposit(wt * 0.85, tg, to, burnish=0.5), C(66, 74, 88))
    L.lay(deposit(wt * 0.4 * shade, tg, to), DKNAVY, 0.8)
    L.lay(deposit(wt * 0.35 * (1 - shade), tg, to), SKY, 0.7)
    bootL = pm([(-36, 0), (-2, 0), (-3, -26), (-33, -28), (-40, -10)])
    bootR = pm([(2, 0), (40, 0), (38, -12), (31, -28), (4, -26)])
    boots = np.clip(bootL + bootR, 0, 1)
    L.lay(deposit(boots * 0.95, tg, to, burnish=0.7), SEPIA)
    L.lay(deposit(boots * 0.35 * (1 - shade), tg, to), BLUEGREY, 0.7)
    toes = np.clip(pm([(-38, 0), (-24, 0), (-26, -12), (-39, -9)]) + pm([(26, 0), (40, 0), (38, -11), (27, -12)]), 0, 1)
    L.lay(deposit(toes * 0.9, tg, to, burnish=0.6), BRASS)
    L.lay(deposit(toes * 0.4, tg, to), WHITE, 0.6)
    # gloves
    gl = np.clip(disc(-52, -124, 7.5) + disc(58, -130, 7.5), 0, 1)
    L.lay(deposit(gl * 0.9, tg, to, burnish=0.6), SEPIA)
    # -- breastplate (corselet)
    br = pm([(-50, -196), (50, -196), (46, -214), (30, -226), (-30, -226), (-46, -214)])
    brl = sstep(30, -40, lx + 0.6 * (ly + 210))
    L.lay(deposit(br * 0.9, tg, to, burnish=0.7), OCHRE)
    L.lay(deposit(br * (0.25 + 0.5 * (1 - brl)), tg, to), BURNT, 0.85)
    L.lay(deposit(br * brl * 0.5, tg, to), CREAMP, 0.8)
    for bx in (-40, -26, -12, 2, 16, 30, 42):
        b = disc(bx, -201, 2.2)
        L.lay(deposit(b * 0.9, tg, to), SEPIA, 0.9)
    # -- helmet: brass sphere, tilted back to look up-right
    hc = (4, -258)
    R = 33
    hm = disc(hc[0], hc[1], R)
    dlx, dly = lx - (hc[0] - 12), ly - (hc[1] - 14)
    spec = np.exp(-(dlx ** 2 + dly ** 2) / (2 * 9.0 ** 2))
    body = np.hypot(lx - hc[0], ly - hc[1]) / R
    form = sstep(-0.2, 1.0, ((lx - hc[0]) * 0.6 + (ly - hc[1]) * 0.8) / R)
    L.lay(deposit(hm * 0.92, tg, to, burnish=0.8), OCHRE)
    L.lay(deposit(hm * (0.15 + 0.7 * form), tg, to, burnish=0.6), BRASS)
    L.lay(deposit(hm * 0.55 * sstep(0.35, 1.0, form), tg, to), BURNT, 0.9)
    L.lay(deposit(hm * 0.45 * sstep(0.75, 1.0, body) * sstep(0.2, 0.8, form), tg, to), AQUA, 0.6)
    L.lay(deposit(hm * spec * 1.1, tg, to, burnish=0.9), WHITE)
    L.lay(deposit(hm * spec * 0.6, tg, to), CREAMP, 0.6)
    # faceplate, facing up-right toward the whale
    fc = (19, -270)
    fr = disc(fc[0], fc[1], 14.5, 1.1)
    fg = disc(fc[0], fc[1], 11.0, 1.1)
    L.lay(deposit(fr * 0.95, tg, to, burnish=0.8), BRASS)
    L.lay(deposit(fr * 0.4, tg, to), WHITE, 0.6)
    L.lay(deposit(fg * 0.95, tg, to, burnish=0.8), DKNAVY)
    gl1 = disc(fc[0] - 3, fc[1] - 4, 3.4)
    L.lay(deposit(gl1 * 0.9, tg, to, burnish=0.8), SKY)
    L.lay(deposit(disc(fc[0] + 4, fc[1] + 3, 1.6) * 0.8, tg, to), WHITE)
    # side port and grille on the left
    sp_ = disc(-20, -254, 8.5, 1.15)
    L.lay(deposit(sp_ * 0.95, tg, to, burnish=0.8), BRASS)
    L.lay(deposit(disc(-20, -254, 5.5, 1.15) * 0.95, tg, to, burnish=0.8), DKNAVY)
    L.lay(deposit(disc(-22, -256, 1.8) * 0.8, tg, to), SKY)
    # top port
    L.lay(deposit(disc(-2, -287, 6, 0.6) * 0.9, tg, to, burnish=0.7), BRASS)
    L.lay(deposit(disc(-2, -287, 3.5, 0.6) * 0.9, tg, to), DKNAVY)
    # exhaust valve on the right
    L.lay(deposit(pm([(30, -252), (40, -250), (40, -242), (30, -242)]) * 0.95, tg, to, burnish=0.6), BURNT)
    # helmet outline
    hed = hm * (1 - sstep(0.88, 0.97, body))
    L.lay(deposit(hed * 0.6, tg, to), SEPIA, 0.8)
    # -- air hose: from the back of the helmet, up and away to the left
    hose = bez([(DX - 26, DY - 252), (DX - 90, DY - 300), (DX - 120, DY - 340), (DX - 150, DY - 350)], np.linspace(0, 1, 50))
    HM = line_mask([hose], 7, shape=sh, off=off)
    L.lay(deposit(HM * 0.92, tg, to, burnish=0.6), SEPIA)
    L.lay(deposit(line_mask([hose - [0, 2.2]], 1.6, shape=sh, off=off) * HM * 0.6, tg, to), SKY, 0.8)
    # outline of the suit (careful dark pencil contour)
    allm = np.clip(suit + boots + br + hm, 0, 1)
    ed = allm * (1 - sstep(0.4, 0.95, ndi.gaussian_filter(allm, 1.1)))
    L.lay(deposit(ed * 0.55, tg, to), INDIGO, 0.7)
    return L, (x0, y0)


def hose_up():
    """the hose continues up out of frame (drawn as a static line behind the near kelp)"""
    return bez([(DX - 150, DY - 350), (DX - 250, DY - 400), (DX - 430, DY - 620), (-30, DY - 780)],
               np.linspace(0, 1, 80))


# ================================================================== bubbles & fish
VALVE = (DX + 40, DY - 248)


def bubble_list(t):
    out = []
    for stream, (K, rise, ph, size) in enumerate(((12, 700, 0.0, 1.0), (9, 560, 0.37, 0.75))):
        for k in range(K):
            s = ((k + 2 * t + ph) / K) % 1.0
            y = VALVE[1] - 6 - rise * s
            x = VALVE[0] + 4 + 26 * s + 9 * np.sin(TAU * (s * 3.2 + 0.3 * stream)) * (0.3 + s)
            r = (2.4 + 7.5 * s ** 0.8) * size
            a = sstep(0.0, 0.03, s) * (1 - sstep(0.85, 1.0, s))
            out.append((x, y, r, a))
    return out


def draw_bubbles(img, t):
    T = textures()
    for x, y, r, a in bubble_list(t):
        if a < 0.01:
            continue
        x0, y0 = int(x - r - 4), int(y - r - 4)
        s = int(2 * r + 9)
        if y0 < 0:
            continue
        yy, xx = np.mgrid[y0:y0 + s, x0:x0 + s].astype(np.float32)
        d = np.hypot(xx - x, yy - y)
        ring = np.clip(1.0 - np.abs(d - r) / max(0.9, r * 0.16), 0, 1)
        fill = np.clip(r - d, 0, 1)
        hl = np.clip(r * 0.32 - np.hypot(xx - (x - r * 0.38), yy - (y - r * 0.38)), 0, 1)
        # texture moves with the bubble: a local patch keyed to the bubble's position along its stream
        to = T["tooth"][:s, :s]
        sub = img[y0:y0 + s, x0:x0 + s]
        lay(sub, deposit(fill * 0.30 * a, T["gen"][:s, :s], to), SKY, 0.7)
        lay(sub, deposit(ring * 0.75 * a, T["gen"][:s, :s], to, burnish=0.5), WHITE, 0.9)
        lay(sub, deposit(hl * 0.9 * a, T["gen"][:s, :s], to, burnish=0.8), WHITE)


def build_fish_sprite(col, seed):
    h, w = 34, 64
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = 34, 17
    body = np.clip(1.25 - (((xx - cx) / 20.0) ** 2 + ((yy - cy) / 8.0) ** 2), 0, 1) ** 0.5
    body = sstep(0.05, 0.3, body)
    tail = poly_mask_full([[(15, 17), (3, 7), (6, 17), (3, 27)]], shape=(h, w))
    fin = poly_mask_full([[(30, 10), (40, 5), (44, 10)]], shape=(h, w))
    M = np.clip(body + tail + fin, 0, 1)
    tex = stroke_tex((h, w), np.float32(0.0), L=8, seed=seed, width=0.6)
    to = tooth_tex((h, w), seed + 1)
    L = RGBA(h, w)
    L.lay(deposit(M * 0.88, tex, to, burnish=0.6), col)
    L.lay(deposit(M * sstep(15, 25, yy) * 0.6, tex, to), BURNT, 0.75)
    L.lay(deposit(body * sstep(16, 8, yy) * 0.5, tex, to), CREAMP, 0.8)
    L.lay(deposit(np.clip(2.6 - np.hypot(xx - 47, yy - 14), 0, 1) * 0.95, tex, to), DKNAVY)
    L.lay(deposit(np.clip(0.9 - np.hypot(xx - 46.3, yy - 13.3), 0, 1) * 0.9, tex, to), WHITE)
    L.lay(deposit(M * (1 - sstep(0.3, 0.9, ndi.gaussian_filter(M, 0.8))) * 0.6, tex, to), BURNT, 0.8)
    return L


FISH = [  # x, y, scale, colour index, phase
    (360, 1215, 0.85, 0, 0.00), (400, 1240, 0.75, 1, 0.12), (338, 1262, 0.8, 0, 0.27), (392, 1290, 0.7, 0, 0.4),
    (430, 1200, 0.65, 1, 0.55), (760, 1330, 0.8, 0, 0.68), (720, 1355, 0.7, 1, 0.81),
]
FISH_SPR = []


def draw_fish(img, t):
    if not FISH_SPR:
        FISH_SPR.append(build_fish_sprite(CORAL, 81))
        FISH_SPR.append(build_fish_sprite(OCHRE, 82))
    for x, y, sc, ci, ph in FISH:
        S = FISH_SPR[ci]
        ang = TAU * (t + ph)
        turn = np.cos(np.pi * (0.5 - 0.5 * np.cos(ang)))  # 1 -> -1 -> 1: turns about and back
        fx = x + 16 * np.sin(ang) + 4 * np.sin(2 * ang)
        fy = y + 5 * np.sin(2 * ang + ph * 3)
        h, w = S.A.shape
        sx = max(abs(turn), 0.12) * sc
        sy = sc
        ow, oh = int(w * sc) + 4, int(h * sc) + 4
        yy, xx = np.mgrid[0:oh, 0:ow].astype(np.float32)
        u = (xx - ow / 2) / (sx * np.sign(turn) if abs(turn) > 1e-3 else sx) + w / 2
        v = (yy - oh / 2) / sy + h / 2
        A = ndi.map_coordinates(S.A, [v, u], order=1, mode="constant")
        Pp = np.stack([ndi.map_coordinates(S.P[..., k], [v, u], order=1, mode="constant") for k in range(3)], -1)
        # foreshortened fish look darker at the edge-on moment
        R = RGBA(oh, ow)
        R.A, R.P = A, Pp
        over_clip(img, R, int(fx - ow / 2), int(fy - oh / 2))


# ================================================================== frame edge: strokes trail off into bare paper
def build_vignette():
    T = textures()
    ex = np.minimum(XX, W - 1 - XX)
    ey = np.minimum(YY, H - 1 - YY)
    e = np.minimum(ex, ey)
    v = (e - 26) / 70.0 + 0.22 * T["water"] + 0.12 * T["tooth"]
    return np.clip(v * 1.6, 0, 1)


# ================================================================== assembly
STATIC = {}


def get_static():
    if STATIC:
        return STATIC
    t0 = time.time()
    T = textures()
    paper = np.ones((H, W, 3), np.float32) * PAPER * (1 + 0.035 * T["tooth"][..., None])
    STATIC["paper"] = paper.copy()
    img = paper.copy()
    build_water(img)
    STATIC["water"] = img
    STATIC["whale"] = build_whale()
    STATIC["fin"] = build_fin()
    sea = RGBA(H, W)
    build_seabed(sea)
    coral_fans(sea)
    STATIC["sea"] = sea
    STATIC["kelp"] = [kelp_strand(k, 200 + i) for i, k in enumerate(KELP)]
    STATIC["diver"] = build_diver()
    STATIC["vig"] = build_vignette()
    print("static %.1fs" % (time.time() - t0), flush=True)
    return STATIC


def render(fi):
    S = get_static()
    T = textures()
    tooth = T["tooth"]
    t = (fi % NF) / NF
    img = S["water"].copy()
    # whale with a slow bob, fin sculling slightly
    WL = S["whale"]
    bob = 2.0 * np.sin(TAU * t)
    h = WL.A.shape[0]
    Ab = ndi.shift(WL.A, (bob, 0), order=1)
    Pb = ndi.shift(WL.P, (bob, 0, 0), order=1)
    sub = img[:h]
    sub *= (1 - Ab[..., None])
    sub += Pb
    FL, (fx0, fy0), root = S["fin"]
    rot = rotate_layer(FL, (root[0] - fx0, root[1] - fy0), np.radians(4.5) * np.sin(TAU * t - 0.6))
    over_clip(img, rot, fx0, int(fy0 + round(bob)))
    # sun shafts: white and aqua pencil at light pressure, strokes locked to the paper
    sf = shaft_field(t)
    onwhale = np.zeros((H, W), np.float32)
    onwhale[:h] = Ab
    lay(img, deposit(sf * (0.36 - 0.12 * onwhale), T["shaft"], tooth), AQUA, 0.65)
    lay(img, deposit(sf * (0.33 - 0.10 * onwhale), T["shaft"], tooth), WHITE, 0.85)
    # pleat ridges catch the shafts
    PH = ndi.shift(WL.shaftmask_hi, (bob, 0), order=1)
    lay(img[:h], deposit(PH * (0.25 + 0.7 * np.clip(sf[:h], 0, 1)), T["shaft"][:h], tooth[:h], burnish=0.6), WHITE, 0.9)
    over(img, S["sea"])
    # light pools on the sand ripple with the shafts
    pool = np.clip(sf, 0, 1) * sstep(HORIZON + 20, 1700, YY)
    lay(img, deposit(pool * 0.32, T["sand"], tooth), WHITE, 0.8)
    for K in S["kelp"]:
        if K["depth"] == 0:
            R = kelp_frame(K, t)
            over_clip(img, R, *K["off"])
    for K in S["kelp"]:
        if K["depth"] == 1:
            R = kelp_frame(K, t)
            over_clip(img, R, *K["off"])
    # air hose up and out of frame
    if "hose" not in S:
        S["hose"] = line_mask([hose_up()], 6.5)
    HM = S["hose"]
    lay(img, deposit(HM * 0.85, T["gen"], tooth, burnish=0.5), SEPIA, 0.9)
    DL, (dx0, dy0) = S["diver"]
    over_clip(img, DL, dx0, dy0)
    draw_bubbles(img, t)
    draw_fish(img, t)
    for K in S["kelp"]:
        if K["depth"] == 2:
            R = kelp_frame(K, t)
            over_clip(img, R, *K["off"])
    v = S["vig"][..., None]
    img = S["paper"] * (1 - v) + img * v
    return np.clip(img, 0, 1)


def save(img, path):
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        fi = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        t0 = time.time()
        img = render(fi)
        save(img, os.path.join(WORK, "still_%02d.png" % fi))
        print("total %.1fs" % (time.time() - t0))
    elif mode == "frames":
        a, b = int(sys.argv[2]), int(sys.argv[3])
        os.makedirs(os.path.join(WORK, "frames"), exist_ok=True)
        get_static()
        for fi in range(a, b):
            t0 = time.time()
            save(render(fi), os.path.join(WORK, "frames", "f_%04d.png" % fi))
            print("f%d %.1fs" % (fi, time.time() - t0), flush=True)
