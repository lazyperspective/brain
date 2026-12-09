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
def layer(img, C, col, texs, tooth, op=0.9, burnish=0.0, k=None, grain=1.0):
    """several overlapping passes of one pencil in different stroke directions: denser, more even
    coverage, as an artist builds a passage up in layers"""
    k = k or (1.0 / len(texs) ** 0.45)
    keep = np.ones(C.shape, np.float32)
    for tx in texs:
        keep *= 1 - deposit(C * k, tx, tooth, burnish=burnish, grain=grain)
    lay(img, 1 - keep, col, op)


def build_water(img):
    T = textures()
    tooth = T["tooth"]
    y = YY
    lf = lowfreq((H, W), 160, 21)
    cx = np.abs(XX - 560) / 560.0
    A, B, S_, G = T["water"], T["water2"], T["shaft"], T["gen"]
    deep = sstep(800, 1450, y) * 0.48 * (1 - 0.55 * sstep(1450, 1600, y)) + 0.25 * sstep(0.55, 1.0, cx) * sstep(300, 1500, y)
    layer(img, 0.30 + 0.16 * sstep(150, 900, y) + 0.04 * lf, PRUSS, [A, B], tooth, 0.85, grain=0.8)
    layer(img, deep + 0.05 * lf, INDIGO, [B, A], tooth, 0.85)
    layer(img, 0.28 * sstep(300, 900, y) * (1 - sstep(1200, 1700, y)) + 0.05 * lf, TEALP, [G, A], tooth, 0.6)
    # surface glow: sky blue then white, built in crossing passes and burnished near the top
    layer(img, 0.46 * (1 - sstep(0, 1000, y)) + 0.04 * lf, SKY, [A, S_, B], tooth, 0.85, burnish=0.7, grain=0.6)
    layer(img, 0.30 * (1 - sstep(0, 380, y)), WHITE, [S_, A], tooth, 0.75, burnish=0.9, grain=0.6)
    layer(img, 0.22 * (1 - sstep(0, 1100, y)), AQUA, [G], tooth, 0.45)


# ================================================================== shafts of light
SHAFT_A = np.radians(73.5)
SHAFTS = [(120, 46), (330, 70), (520, 92), (720, 58), (900, 74)]


def shaft_field(t):
    dx, dy = np.cos(SHAFT_A), np.sin(SHAFT_A)
    along = XX * dx + YY * dy
    acc = np.zeros((H, W), np.float32)
    for k, (x0, w0) in enumerate(SHAFTS):
        sway = 7 * np.sin(TAU * t + 1.3 * k)
        # perpendicular distance from the shaft centre line (through (x0+sway, 0))
        perp = (XX - (x0 + sway)) * dy - YY * dx
        wid = w0 * (0.55 + 0.9 * YY / H)
        prof = 0.6 * np.exp(-(perp / wid) ** 2 * 1.6) + 0.5 * np.exp(-(perp / wid) ** 2 * 6.0)
        ripple = 0.72 + 0.28 * np.sin(TAU * (along / 260.0 - t) + 2.1 * k) * np.sin(TAU * (along / 610.0 + t) + k)
        fade = 1 - sstep(1450, 1820, YY)
        acc += prof * ripple * fade * (0.8 + 0.2 * np.cos(k * 1.7))
    return np.clip(acc, 0, 1.2)


# ================================================================== whale
# whale in its own frame: x from the snout tip toward the tail (0..WL), y toward the belly
WL = 1420.0
SNOUT = np.array([1012.0, 700.0])
EX = np.array([-np.cos(np.radians(21)), -np.sin(np.radians(21))])
EY = np.array([-EX[1], EX[0]]) * -1
if EY[1] < 0:
    EY = -EY


def w2i(x, y):
    """whale-local -> image"""
    x = np.asarray(x, float)
    y = np.asarray(y, float) + bendc(x / WL)
    return SNOUT[0] + x * EX[0] + y * EY[0], SNOUT[1] + x * EX[1] + y * EY[1]


def bendc(s):
    return -34.0 * np.clip(s, 0, 1.2) ** 2


def depth_prof(s):
    ss = [0.0, 0.015, 0.05, 0.1, 0.18, 0.28, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    dd = [0, 58, 108, 152, 186, 206, 212, 204, 182, 148, 104, 64, 40]
    return np.interp(s, ss, dd)


def outline(s):
    """(back, belly) offsets from the centre line; seen from below the belly side reads wider,
    and the throat bulges"""
    D = depth_prof(s)
    bulge = 24 * np.exp(-((s - 0.2) / 0.11) ** 2)
    return -0.40 * D, 0.60 * D + bulge


def mouth_y(s):
    # mouth line: from the snout tip back, dipping then rising to the corner near the eye
    return -0.06 * depth_prof(s) + 10 * np.sin(np.pi * np.clip(s / 0.2, 0, 1))


def build_whale():
    T = textures()
    y0, y1 = 0, 900
    hh = y1 - y0
    yy, xx = YY[y0:y1], XX[y0:y1]
    dx, dy = xx - SNOUT[0], yy - SNOUT[1]
    lx = dx * EX[0] + dy * EX[1]
    ly = dx * EY[0] + dy * EY[1]
    s = lx / WL
    ly = ly - bendc(s)
    bk, bl = outline(s)
    inside = np.maximum(bk - ly, ly - bl)        # <0 inside
    M = sstep(1.2, -1.2, inside) * (s > -0.01) * (s < 1.0)
    # rounded snout: clip with an ellipse at the tip
    M *= sstep(1.15, 0.95, np.where(s < 0.035, ((lx - 50) / 52.0) ** 2 + ((ly - 14) / 92.0) ** 2, 0.0))
    v = np.where(ly < 0, ly / np.minimum(bk, -1e-3) * -1, ly / np.maximum(bl, 1e-3))   # -1 back .. +1 belly
    # flukes (seen from below, plane roughly facing us), partly off the frame
    fl = []
    for sg in (1, -1):
        pts = []
        for t in np.linspace(0, 1, 30):
            pts.append((WL - 10 + 40 * t + 90 * t ** 2, sg * (20 + 260 * t ** 0.9)))
        for t in np.linspace(1, 0, 30):
            pts.append((WL + 10 + 150 * t ** 1.3 - 30 * (1 - t) * t, sg * (20 + 250 * t)))
        fl.append(np.stack(w2i(*np.array(pts).T), 1))
    FM = poly_mask_full(fl, shape=(hh, W))
    M = np.maximum(M, FM)
    ang = np.float32(np.arctan2(EX[1], EX[0]))
    tw = stroke_tex((hh, W), ang, L=30, seed=31, width=0.55, spacing=4.0)
    tx = stroke_tex((hh, W), np.float32(ang + 1.2), L=16, seed=32, width=0.55, spacing=4.4)
    to = T["tooth"][y0:y1]
    lfm = lowfreq((hh, W), 40, 33)
    head = 1 - sstep(0.3, 0.5, s)
    throat = (1 - sstep(0.36, 0.48, s)) * sstep(0.0, 0.05, s) * sstep(0.0, 0.25, v)
    L = RGBA(hh, W)
    rim = sstep(-0.82, -0.98, v) * (s < 0.98)
    core = np.exp(-((v + 0.62) / 0.26) ** 2)
    nearsh = sstep(0.6, 1.0, v)
    L.lay(deposit(M * 0.80, tw, to, burnish=0.55), BLUEGREY)
    L.lay(deposit(M * (0.42 + 0.28 * core + 0.18 * nearsh + 0.06 * lfm), tx, to, burnish=0.4), PRUSS, 0.9)
    L.lay(deposit(M * (0.42 + 0.45 * core + 0.32 * nearsh) * (1 - 0.6 * throat), tw, to, burnish=0.5), INDIGO, 0.9)
    L.lay(deposit(M * 0.42 * core * sstep(-0.3, -0.7, v), tw, to), DKNAVY, 0.7)
    L.lay(deposit(M * FM * 0.35, tx, to), INDIGO, 0.8)
    mid = M * np.exp(-((v - 0.15) / 0.45) ** 2)
    L.lay(deposit(mid * 0.34, tw, to), SKY, 0.7)
    # mottling
    rng = np.random.default_rng(5)
    cs, an, rs, cs2, an2, rs2 = [], [], [], [], [], []
    for _ in range(700):
        sx = rng.uniform(0.04, 1.0)
        vy = rng.uniform(-1, 1)
        if sx < 0.46 and vy > 0.1:
            continue
        b0, b1 = outline(sx)
        ly_ = b1 * vy if vy > 0 else -b0 * vy * -1
        c = np.array(w2i(sx * WL, ly_))
        a = ang + rng.uniform(-0.3, 0.3)
        if rng.random() < 0.6:
            cs.append(c); an.append(a); rs.append(rng.uniform(2.5, 7.5))
        else:
            cs2.append(c); an2.append(a); rs2.append(rng.uniform(2, 5))
    mot = ellipse_dabs((hh, W), cs, an, rs) * M
    mot2 = ellipse_dabs((hh, W), cs2, an2, rs2) * M
    L.lay(deposit(mot * 0.45, tw, to), SKY, 0.65)
    L.lay(deposit(mot2 * 0.42, tw, to), INDIGO, 0.7)
    # throat: pale, burnished, aqua reflected light
    L.lay(deposit(M * throat * 0.66, tw, to, burnish=0.7), SKY, 0.9)
    L.lay(deposit(M * throat * 0.26, tw, to), AQUA, 0.6)
    L.lay(deposit(M * throat * 0.32, tw, to, burnish=0.6), WHITE, 0.7)
    # rim light along the back against the bright water
    L.lay(deposit(M * rim * 0.62, tw, to, burnish=0.5), SKY)
    L.lay(deposit(M * rim * 0.40, tw, to), WHITE, 0.8)
    # ventral pleats: grooves parallel to the throat outline, from chin to navel
    grooves, ridges = [], []
    nP = 19
    for j in range(1, nP + 1):
        fr = j / (nP + 0.6)
        s_end = 0.40 + 0.07 * np.sin(j * 1.7) ** 2
        ss = np.linspace(0.025 + 0.02 * fr, s_end, 120)
        m0 = mouth_y(ss)
        b0, b1 = outline(ss)
        yv = m0 + (b1 - m0) * fr
        gx, gy = w2i(ss * WL, yv)
        rx, ry = w2i(ss * WL, yv + 2.6)
        grooves.append(np.stack([gx, gy], 1))
        ridges.append(np.stack([rx, ry], 1))
    PL = line_mask(grooves, 1.6, shape=(hh, W)) * M
    PH = line_mask(ridges, 1.8, shape=(hh, W)) * M
    L.lay(deposit(PL * 0.85, tw, to, burnish=0.5), INDIGO, 0.95)
    L.lay(deposit(PH * 0.42, tw, to, burnish=0.4), WHITE, 0.8)
    L.shaftmask_hi = PH
    # mouth line and eye
    ss = np.linspace(0.012, 0.215, 90)
    mx, my = w2i(ss * WL, mouth_y(ss))
    MLm = line_mask([np.stack([mx, my], 1)], 2.6, shape=(hh, W)) * M
    L.lay(deposit(MLm * 0.9, tw, to, burnish=0.6), DKNAVY, 0.9)
    ex_, ey_ = w2i(0.235 * WL, mouth_y(0.215) - 12)
    eye = np.clip(5.0 + 0.5 - np.hypot((xx - ex_) / 1.4, yy - ey_), 0, 1)
    L.lay(deposit(eye * 0.95, tw, to, burnish=0.8), DKNAVY)
    L.lay(deposit(np.clip(1.4 - np.hypot(xx - ex_ + 1.5, yy - ey_ + 1.2), 0, 1) * 0.8, tw, to), SKY, 0.8)
    # blowhole bump on the back
    # dorsal fin: small, far back
    dpts = [w2i(0.74 * WL, outline(0.74)[0] + 2), w2i(0.80 * WL, outline(0.80)[0] - 20),
            w2i(0.83 * WL, outline(0.83)[0] - 22), w2i(0.80 * WL, outline(0.80)[0] + 2)]
    DF = poly_mask_full([np.array(dpts).reshape(-1, 2)], shape=(hh, W))
    L.lay(deposit(DF * 0.85, tw, to, burnish=0.5), INDIGO)
    L.lay(deposit(DF * 0.35, tw, to), SKY, 0.6)
    M = np.maximum(M, DF)
    # firm contour
    edge = M * (1 - sstep(0.25, 0.9, ndi.gaussian_filter(M, 1.3)))
    L.lay(deposit(edge * 0.8, tw, to), DKNAVY, 0.75)
    L.mask = M
    return L


def ellipse_dabs(shape, centers, tg_angles, radii, aspect=1.9):
    m = np.zeros(shape, np.float32)
    for (cx, cy), a, r in zip(centers, tg_angles, radii):
        R = int(r * aspect + 3)
        ys, xs = int(cy - R), int(cx - R)
        if ys < 0 or xs < 0 or ys + 2 * R > shape[0] or xs + 2 * R > shape[1]:
            continue
        yy2, xx2 = np.mgrid[ys:ys + 2 * R, xs:xs + 2 * R].astype(np.float32)
        e1 = ((xx2 - cx) * np.cos(a) + (yy2 - cy) * np.sin(a)) / (r * aspect)
        e2 = (-(xx2 - cx) * np.sin(a) + (yy2 - cy) * np.cos(a)) / r
        m[ys:ys + 2 * R, xs:xs + 2 * R] = np.maximum(m[ys:ys + 2 * R, xs:xs + 2 * R], np.clip(1.3 - (e1 ** 2 + e2 ** 2), 0, 1))
    return m


def fin_geometry():
    s0 = 0.27
    root = np.array(w2i(s0 * WL, outline(s0)[1] * 0.55))
    # fin points back toward the tail and down
    tipl = np.array(w2i(s0 * WL + 200, outline(s0)[1] + 170))
    dirv = tipl - root
    Ln = np.linalg.norm(dirv)
    dirv /= Ln
    perp = np.array([dirv[1], -dirv[0]])
    if perp[0] < 0:
        perp = -perp
    v = np.linspace(0, 1, 50)
    curve = 30 * v ** 1.6
    halfw = 42 * (1 - v) ** 0.8 * (0.8 + 0.2 * np.sin(np.pi * np.clip(v * 1.4, 0, 1))) + 2.5
    cen = root[None] + dirv[None] * (Ln * v)[:, None] + perp[None] * curve[:, None]
    lead = cen + perp[None] * (halfw * 1.1)[:, None]
    trail = cen - perp[None] * (halfw * 0.9)[:, None]
    tip = cen[-1] + dirv * 6
    poly = np.concatenate([lead, [tip], trail[::-1]])
    return root, poly, lead, cen


def build_fin():
    T = textures()
    root, poly, lead, cen = fin_geometry()
    x0, y0 = int(poly[:, 0].min()) - 40, int(poly[:, 1].min()) - 40
    x1, y1 = int(poly[:, 0].max()) + 40, int(poly[:, 1].max()) + 40
    h, w = y1 - y0, x1 - x0
    M = poly_mask_full([poly], shape=(h, w), off=(x0, y0))
    lm = line_mask([lead], 6, shape=(h, w), off=(x0, y0)) * M
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dv = cen[-1] - root
    d = ((xx - root[0]) * dv[0] + (yy - root[1]) * dv[1]) / (dv ** 2).sum()
    ang = np.float32(np.arctan2(dv[1], dv[0]))
    tex = stroke_tex((h, w), ang, L=20, seed=41, width=0.55)
    to = T["tooth"][y0:y1, x0:x1]
    L = RGBA(h, w)
    L.lay(deposit(M * 0.8, tex, to, burnish=0.5), BLUEGREY)
    L.lay(deposit(M * 0.55 * (1 - sstep(0.0, 0.35, d)), tex, to), INDIGO, 0.85)
    L.lay(deposit(M * (0.35 + 0.3 * sstep(0.2, 0.9, d)), tex, to, burnish=0.6), SKY, 0.9)
    L.lay(deposit(M * sstep(0.55, 1.0, d) * 0.6, tex, to, burnish=0.7), WHITE, 0.85)
    L.lay(deposit(lm * 0.55, tex, to), PRUSS, 0.8)
    edge = M * (1 - sstep(0.0, 1.0, ndi.distance_transform_edt(M > 0.5) / 2.2))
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
HORIZON = 1575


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
    rocks = [((150, 1772), 128, 66, 1), ((935, 1808), 146, 72, 2), ((330, 1646), 52, 24, 3), ((800, 1660), 44, 20, 4),
             ((640, 1760), 26, 11, 5), ((470, 1795), 18, 8, 6), ((720, 1850), 34, 14, 7)]
    for (cx, cy), rx, ry, sd in rocks:
        rng = np.random.default_rng(sd)
        ang = np.arctan2((YY - cy) / ry, (XX - cx) / rx)
        wob = 1 + sum(rng.uniform(0.03, 0.08) * np.cos(k * ang + rng.uniform(0, 6)) for k in (2, 3, 5))
        e = np.sqrt(((XX - cx) / rx) ** 2 + ((YY - cy) / ry) ** 2) / wob
        R = sstep(1.03, 0.97, e) * sstep(cy + ry * 0.55, cy + ry * 0.35, YY)
        # dome normal, lit from the upper left
        hgt = np.sqrt(np.clip(1 - e ** 2, 0, 1))
        nx, ny = (XX - cx) / rx, (YY - cy) / ry
        lit = np.clip((-0.55 * nx - 0.75 * ny + 0.45 * hgt), 0, 1)
        # cast shadow onto the sand, down and right
        es = np.sqrt(((XX - cx - rx * 0.35) / (rx * 1.1)) ** 2 + ((YY - cy - ry * 0.45) / (ry * 0.5)) ** 2)
        L.lay(deposit(sstep(1.0, 0.6, es) * (1 - R) * 0.5, T["sand"], tooth), INDIGO, 0.7)
        L.lay(deposit(R * 0.8, T["gen"], tooth, burnish=0.5), BLUEGREY)
        L.lay(deposit(R * (0.15 + 0.6 * (1 - lit)), T["gen"], tooth, burnish=0.3), INDIGO)
        L.lay(deposit(R * (1 - lit) * 0.3, T["vert"], tooth), PRUSS, 0.7)
        L.lay(deposit(R * lit * 0.5, T["gen"], tooth), SANDP, 0.8)
        L.lay(deposit(R * sstep(0.6, 0.95, lit) * 0.45, T["gen"], tooth), WHITE, 0.7)
        edge = R * (1 - sstep(0.8, 0.97, 1 - e))
        L.lay(deposit(R * sstep(0.85, 1.0, e) * 0.4, T["gen"], tooth), DKNAVY, 0.6)
    # a few starfish and shells in coral and cream
    for (sx, sy, r, rot) in ((268, 1858, 15, 0.3), (845, 1712, 10, 1.1), (705, 1905, 13, 0.7)):
        ang = np.arctan2(YY - sy, XX - sx) - rot
        rr = np.hypot(XX - sx, (YY - sy) * 1.5)
        arm = r * (0.42 + 0.58 * np.abs(np.cos(2.5 * ang)) ** 3)
        S = sstep(arm + 0.8, arm - 0.8, rr)
        L.lay(deposit(S * 0.9, T["gen"], tooth, burnish=0.6), CORAL)
        L.lay(deposit(S * 0.4 * sstep(0, r, rr), T["gen"], tooth), BURNT, 0.7)
        L.lay(deposit(S * 0.35 * sstep(r * 0.4, 0, rr), T["gen"], tooth), CREAMP, 0.7)
    for (sx, sy, r) in ((410, 1720, 6), (612, 1838, 5), (990, 1700, 7), (98, 1690, 5)):
        sh_ = sstep(1.05, 0.9, np.hypot((XX - sx) / r, (YY - sy) / (r * 0.7)))
        L.lay(deposit(sh_ * 0.8, T["gen"], tooth, burnish=0.6), CREAMP)
        L.lay(deposit(sh_ * sstep(sy - r, sy + r * 0.7, YY) * 0.45, T["gen"], tooth), SANDP, 0.8)
    # shadow beneath the diver
    sh = np.exp(-(((XX - DX) / 80.0) ** 2 + ((YY - DY) / 10.0) ** 2))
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
KELP = [  # x0, base y, height, lean, depth(0 far,1 mid,2 front), phase
    (175, 1590, 700, 40, 0, 0.1), (330, 1585, 560, -30, 0, 0.6), (860, 1592, 760, -50, 0, 0.35),
    (985, 1596, 620, 30, 0, 0.8), (700, 1588, 520, 20, 0, 0.5),
    (95, 1720, 1020, 70, 1, 0.25), (285, 1705, 860, 40, 1, 0.55), (810, 1712, 940, -50, 1, 0.9),
    (955, 1735, 1080, -30, 1, 0.15),
    (-10, 1990, 1560, 120, 2, 0.45), (1085, 1990, 1460, -140, 2, 0.7),
]


def kelp_strand(spec, seed):
    """giant kelp: a slender stipe with long, ruffled ribbon blades streaming upward, each with a
    gas bladder at its base; drawn at rest, swayed later by a row warp"""
    x0, yb, hgt, lean, depth, ph = spec
    rng = np.random.default_rng(seed)
    sc = (0.62, 0.85, 1.3)[depth]
    s = np.linspace(0, 1, 240)
    xs = x0 + lean * s ** 2 + 8 * sc * np.sin(2.6 * s + ph * 6)
    ys = yb - hgt * s
    stipe = np.stack([xs, ys], 1)
    pad = int(200 * sc)
    bx0, bx1 = int(xs.min()) - pad, int(xs.max()) + pad
    by0, by1 = int(ys.min()) - pad, int(yb) + 10
    h, w = by1 - by0, bx1 - bx0
    off = (bx0, by0)
    shape = (h, w)
    lits, shs, veins, blads, angpolys = [], [], [], [], []
    n = int(hgt / (72 * sc)) + 1
    for i in range(n):
        sv = 0.05 + 0.95 * (i + rng.uniform(-0.25, 0.25)) / n
        sv = float(np.clip(sv, 0.02, 0.995))
        k = int(sv * 239)
        base = stipe[k]
        side = 1 if (i + seed) % 2 == 0 else -1
        ang = -np.pi / 2 + side * rng.uniform(0.10, 0.42)
        if sv > 0.92:
            ang = -np.pi / 2 + side * rng.uniform(0.02, 0.2)
        ln = rng.uniform(170, 290) * sc * (1.0 - 0.3 * sv)
        wid = rng.uniform(8.0, 12.5) * sc
        sway = rng.uniform(-0.12, 0.30) * side
        v = np.linspace(0, 1, 48)
        dvec = np.array([np.cos(ang), np.sin(ang)])
        pvec = np.array([-dvec[1], dvec[0]])
        wav = 9.0 * sc * np.sin(v * rng.uniform(5, 8) + i)
        cen = base[None] + dvec[None] * (ln * v)[:, None] + pvec[None] * (sway * ln * v ** 2 + wav * v)[:, None]
        ruff = 1 + 0.22 * np.sin(v * rng.uniform(20, 30) + i * 1.7)
        hw = wid * np.clip(v / 0.08, 0, 1) ** 0.6 * (1 - v) ** 0.3 * ruff
        a_side = cen + pvec[None] * hw[:, None]
        b_side = cen - pvec[None] * hw[:, None]
        lit, sh = (a_side, b_side) if pvec[0] < 0 else (b_side, a_side)   # light from the left
        lits.append(np.concatenate([lit, cen[::-1]]))
        shs.append(np.concatenate([cen, sh[::-1]]))
        veins.append(cen[: int(48 * 0.85)])
        blads.append((base + dvec * 5 * sc, 4.5 * sc, ang))
        angpolys.append((np.concatenate([lit, sh[::-1]]), ang))
    ML = poly_mask_full(lits, shape=shape, off=off)
    MS = poly_mask_full(shs, shape=shape, off=off)
    STP = line_mask([stipe], 3.6 * sc + 1.0, shape=shape, off=off)
    VN = line_mask(veins, 0.9 * sc, shape=shape, off=off)
    yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
    BL = np.zeros(shape, np.float32)
    for (c, r, a) in blads:
        e1 = ((xx - c[0]) * np.cos(a) + (yy - c[1]) * np.sin(a)) / (r * 1.6)
        e2 = (-(xx - c[0]) * np.sin(a) + (yy - c[1]) * np.cos(a)) / r
        BL = np.maximum(BL, sstep(1.15, 0.85, e1 ** 2 + e2 ** 2))
    angf = np.full(shape, -np.pi / 2 + 0.03, np.float32)
    for poly, a in angpolys:
        angf[poly_mask_full([poly], shape=shape, off=off, ss=1) > 0.5] = a
    tex = stroke_tex(shape, angf, L=int(18 * sc) + 8, seed=seed + 100, width=0.55, hatch=0.25, spacing=3.6 + 0.8 * sc)
    tooth = textures()["tooth"]
    to = tooth[np.clip(np.arange(by0, by1), 0, H - 1)][:, np.clip(np.arange(bx0, bx1), 0, W - 1)]
    M = np.clip(ML + MS + STP + BL, 0, 1)
    along = sstep(by1, by0, yy)  # 0 at base, 1 at top (light from above)
    L = RGBA(h, w)
    if depth == 0:   # far: hazy blue silhouettes
        L.lay(deposit(M * 0.58, tex, to), BLUEGREY, 0.8)
        L.lay(deposit(MS * 0.35 + STP * 0.3, tex, to), PRUSS, 0.55)
        L.lay(deposit(ML * 0.30, tex, to), AQUA, 0.5)
        L.lay(deposit(ML * 0.14 * along, tex, to), OCHRE, 0.45)
    elif depth == 1:
        L.lay(deposit(M * 0.72, tex, to, burnish=0.4), OLIVE)
        L.lay(deposit(M * 0.30, tex, to), TEALP, 0.55)
        L.lay(deposit(ML * (0.25 + 0.4 * along), tex, to, burnish=0.5), OCHRE, 0.9)
        L.lay(deposit(MS * 0.55 + STP * 0.45, tex, to), BURNT, 0.8)
        L.lay(deposit(MS * 0.35, tex, to), TEALP, 0.6)
        L.lay(deposit(ML * 0.28 * along, tex, to), CREAMP, 0.55)
        L.lay(deposit(VN * M * 0.5, tex, to), BURNT, 0.75)
        L.lay(deposit(BL * 0.85, tex, to, burnish=0.7), BRASS)
        L.lay(deposit(BL * 0.35, tex, to), CREAMP, 0.6)
        L.lay(deposit(M * (0.30 - 0.18 * along), tex, to), BLUEGREY, 0.55)   # haze lower down
    else:            # front: rich and dark, warm-lit edges
        L.lay(deposit(M * 0.84, tex, to, burnish=0.7), OLIVE)
        L.lay(deposit(MS * 0.68 + STP * 0.55, tex, to, burnish=0.5), SEPIA, 0.85)
        L.lay(deposit(MS * 0.3, tex, to), INDIGO, 0.6)
        L.lay(deposit(ML * (0.55 + 0.2 * along), tex, to, burnish=0.6), BRASS)
        L.lay(deposit(ML * 0.38 * along, tex, to), OCHRE, 0.85)
        L.lay(deposit(VN * M * 0.6, tex, to), SEPIA, 0.8)
        L.lay(deposit(BL * 0.85, tex, to, burnish=0.7), OCHRE)
        L.lay(deposit(BL * 0.35, tex, to), WHITE, 0.5)
    e = M * (1 - sstep(0.35, 0.9, ndi.gaussian_filter(M, 0.9) * M))
    L.lay(deposit(e * (0.5 if depth else 0.3), tex, to), SEPIA if depth else PRUSS, 0.7)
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
DX, DY = 545, 1690   # feet


def chaikin(pts, n=2):
    p = np.asarray(pts, float)
    for _ in range(n):
        q = np.roll(p, -1, 0)
        p = np.stack([0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q], 1).reshape(-1, 2)
    return p


def build_diver():
    T = textures()
    x0, y0, x1, y1 = DX - 170, DY - 430, DX + 170, DY + 16
    h, w = y1 - y0, x1 - x0
    off = (x0, y0)
    sh = (h, w)

    def P(pts, smooth=2):
        q = chaikin(pts, smooth) if smooth else np.asarray(pts, float)
        return [(DX + x, DY + y) for x, y in q]

    def pm(pts, smooth=2):
        return poly_mask_full([P(pts, smooth)], shape=sh, off=off, ss=4)

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    lx, ly = xx - DX, yy - DY
    to = T["tooth"][y0:y1, x0:x1]
    tv = stroke_tex(sh, np.float32(np.radians(78)), L=12, seed=71, width=0.5, spacing=3.4)
    tg = stroke_tex(sh, np.float32(np.radians(32)), L=10, seed=72, width=0.5, spacing=3.4)
    L = RGBA(h, w)

    def disc(cx, cy, r, sy=1.0):
        return np.clip(r + 0.5 - np.hypot(lx - cx, (ly - cy) / sy), 0, 1)

    # ---- canvas suit (bulky, creased)
    legL = pm([(-38, -30), (-8, -30), (-5, -96), (-3, -150), (-44, -152), (-44, -96)])
    legR = pm([(8, -30), (36, -30), (42, -96), (42, -152), (3, -150), (5, -96)])
    torso = pm([(-46, -148), (44, -148), (50, -206), (56, -262), (-56, -262), (-52, -206)])
    armL = pm([(-56, -262), (-40, -254), (-44, -210), (-52, -172), (-68, -170), (-70, -216)])
    armR = pm([(38, -254), (56, -262), (72, -218), (78, -174), (62, -170), (54, -210)])
    suit = np.clip(legL + legR + torso + armL + armR, 0, 1)
    shade = sstep(-26, 52, lx + 0.18 * (ly + 180))
    # per-limb roundness: light from the upper left, each form darkens away from it
    form = np.zeros_like(suit)
    for part in (legL, legR, torso, armL, armR):
        lit_ = ndi.gaussian_filter(ndi.shift(part, (5, 6), order=1), 5.0)
        form = np.maximum(form, part * sstep(0.85, 0.25, lit_ / (ndi.gaussian_filter(part, 5.0) + 1e-3)))
    shade = np.clip(0.55 * shade + 0.75 * form, 0, 1)
    L.lay(deposit(suit * 0.74, tv, to, burnish=0.4), CREAMP)
    L.lay(deposit(suit * 0.32, tg, to), SANDP, 0.8)
    L.lay(deposit(suit * (0.16 + 0.48 * shade), tg, to), BLUEGREY)
    L.lay(deposit(suit * 0.34 * shade, tv, to), INDIGO, 0.7)
    L.lay(deposit(suit * 0.30 * (1 - shade), tv, to), WHITE, 0.7)
    # gaps between legs / arms and torso: darker seams
    seams = [[(DX - 3, DY - 40), (DX - 1, DY - 146)], [(DX - 46, DY - 250), (DX - 52, DY - 175)],
             [(DX + 46, DY - 250), (DX + 60, DY - 175)]]
    L.lay(deposit(line_mask(seams, 2.2, shape=sh, off=off) * suit * 0.7, tv, to), INDIGO, 0.8)
    creases = []
    for yc in (-62, -112, -196):
        creases.append([(DX - 44, DY + yc), (DX - 30, DY + yc + 6), (DX - 12, DY + yc + 1)])
        creases.append([(DX + 8, DY + yc + 3), (DX + 24, DY + yc - 4), (DX + 42, DY + yc + 4)])
    for yc in (-190, -226):
        creases.append([(DX - 74, DY + yc), (DX - 60, DY + yc + 7), (DX - 46, DY + yc + 2)])
        creases.append([(DX + 60, DY + yc + 2), (DX + 72, DY + yc - 5), (DX + 82, DY + yc + 3)])
    CR = line_mask(creases, 1.4, shape=sh, off=off) * suit
    L.lay(deposit(CR * 0.6, tv, to), INDIGO, 0.6)
    L.lay(deposit(ndi.shift(CR, (-2.0, 0)) * suit * 0.5 * (1 - shade), tv, to), WHITE, 0.75)
    rimR = suit * (1 - sstep(0.3, 0.9, ndi.shift(suit, (0, 3), order=1)))
    L.lay(deposit(rimR * 0.55, tv, to), AQUA, 0.8)
    # ---- belt, back weights, boots, gloves
    belt = pm([(-48, -144), (46, -144), (46, -158), (-48, -158)], 1)
    L.lay(deposit(belt * 0.92, tg, to, burnish=0.6), SEPIA)
    L.lay(deposit(pm([(-7, -143), (7, -143), (7, -159), (-7, -159)], 0) * 0.9, tg, to, burnish=0.8), OCHRE)
    bootL = pm([(-50, 0), (-2, 0), (-3, -32), (-44, -35), (-55, -14)])
    bootR = pm([(2, 0), (52, 0), (50, -14), (40, -35), (4, -32)])
    boots = np.clip(bootL + bootR, 0, 1)
    L.lay(deposit(boots * 0.95, tg, to, burnish=0.7), SEPIA)
    L.lay(deposit(boots * 0.4 * (1 - shade), tg, to), BLUEGREY, 0.7)
    toes = np.clip(pm([(-54, 0), (-34, 0), (-36, -15), (-54, -11)]) + pm([(34, 0), (53, 0), (51, -13), (36, -15)]), 0, 1)
    L.lay(deposit(toes * 0.92, tg, to, burnish=0.7), BRASS)
    L.lay(deposit(toes * 0.4, tg, to), WHITE, 0.6)
    gl = np.clip(disc(-60, -164, 10) + disc(70, -168, 10), 0, 1)
    cuffs = np.clip(pm([(-70, -170), (-50, -172), (-50, -178), (-70, -176)], 0) + pm([(60, -172), (80, -174), (80, -180), (60, -178)], 0), 0, 1)
    L.lay(deposit(cuffs * 0.9, tg, to), SEPIA, 0.9)
    L.lay(deposit(gl * 0.92, tg, to, burnish=0.6), SEPIA)
    L.lay(deposit(gl * 0.3 * (1 - shade), tg, to), SKY, 0.6)
    # ---- corselet (breastplate)
    br = pm([(-62, -256), (62, -256), (58, -280), (38, -296), (-38, -296), (-58, -280)])
    brl = sstep(40, -50, lx + 0.6 * (ly + 270))
    L.lay(deposit(br * 0.92, tg, to, burnish=0.8), OCHRE)
    L.lay(deposit(br * (0.22 + 0.55 * (1 - brl)), tg, to, burnish=0.5), BURNT, 0.85)
    L.lay(deposit(br * brl * 0.55, tg, to, burnish=0.6), CREAMP, 0.8)
    L.lay(deposit(br * brl * 0.35 * sstep(-280, -262, ly) * (1 - sstep(-262, -256, ly)), tg, to), WHITE, 0.8)
    for bx in np.linspace(-52, 52, 9):
        L.lay(deposit(disc(bx, -263, 2.6) * 0.95, tg, to), SEPIA, 0.9)
        L.lay(deposit(disc(bx - 0.8, -264, 1.0) * 0.9, tg, to), WHITE, 0.7)
    # ---- helmet: burnished brass sphere tilted to look up-right
    hc = (8, -340)
    R = 51
    hm = disc(hc[0], hc[1], R)
    rr = np.hypot(lx - hc[0], ly - hc[1]) / R
    form = sstep(-0.3, 1.0, ((lx - hc[0]) * 0.62 + (ly - hc[1]) * 0.78) / R)
    spec = np.exp(-((lx - (hc[0] - 18)) ** 2 + (ly - (hc[1] - 20)) ** 2) / (2 * 11.0 ** 2))
    L.lay(deposit(hm * 0.94, tg, to, burnish=0.9), OCHRE)
    L.lay(deposit(hm * (0.12 + 0.70 * form), tg, to, burnish=0.7), BRASS)
    L.lay(deposit(hm * 0.62 * sstep(0.4, 1.0, form), tg, to, burnish=0.5), BURNT, 0.9)
    L.lay(deposit(hm * 0.5 * sstep(0.72, 1.0, rr) * sstep(0.3, 0.9, form), tg, to), AQUA, 0.65)
    L.lay(deposit(hm * 0.5 * sstep(0.55, 0.2, form) * sstep(0.3, 0.6, rr), tg, to), CREAMP, 0.7)
    L.lay(deposit(hm * spec * 1.15, tg, to, burnish=1.0), WHITE)
    # bonnet ring where helmet meets corselet
    ring = pm([(-40, -294), (44, -294), (42, -306), (-38, -306)], 1)
    L.lay(deposit(ring * 0.9, tg, to, burnish=0.7), BURNT)
    L.lay(deposit(ring * 0.4 * (1 - shade), tg, to), CREAMP, 0.6)
    # faceplate (looking up toward the whale's head)
    fc = (30, -356)
    fr = disc(fc[0], fc[1], 22, 1.1)
    fgl = disc(fc[0], fc[1], 16.5, 1.1)
    L.lay(deposit(fr * 0.95, tg, to, burnish=0.8), BRASS)
    L.lay(deposit(fr * 0.45 * sstep(0.0, -12, (lx - fc[0]) + (ly - fc[1])), tg, to), CREAMP, 0.8)
    L.lay(deposit(fgl * 0.96, tg, to, burnish=0.9), DKNAVY)
    L.lay(deposit(fgl * 0.35, tg, to), PRUSS, 0.6)
    L.lay(deposit(disc(fc[0] - 4, fc[1] - 5, 4.2) * 0.95, tg, to, burnish=0.8), SKY)
    L.lay(deposit(disc(fc[0] + 5, fc[1] + 4, 1.8) * 0.85, tg, to), WHITE)
    # guard bars over the faceplate
    bars = [[(DX + fc[0] - 15, DY + fc[1] - 5), (DX + fc[0] + 15, DY + fc[1] - 8)],
            [(DX + fc[0] - 14, DY + fc[1] + 7), (DX + fc[0] + 15, DY + fc[1] + 4)]]
    L.lay(deposit(line_mask(bars, 1.6, shape=sh, off=off) * 0.85, tg, to), BRASS, 0.9)
    # side port and top port
    L.lay(deposit(disc(-2, -389, 9, 0.6) * 0.92, tg, to, burnish=0.8), BRASS)
    L.lay(deposit(disc(-2, -389, 5, 0.6) * 0.92, tg, to), DKNAVY)
    # exhaust valve
    L.lay(deposit(pm([(50, -326), (64, -324), (64, -312), (50, -312)], 1) * 0.95, tg, to, burnish=0.6), BURNT)
    L.lay(deposit(disc(64, -318, 4) * 0.9, tg, to), OCHRE)
    # careful contour
    hed = hm * (1 - sstep(0.9, 0.98, rr))
    L.lay(deposit(hed * 0.55, tg, to), SEPIA, 0.8)
    # ---- air hose leaving the back of the helmet
    hose = bez([(DX - 30, DY - 306), (DX - 80, DY - 306), (DX - 125, DY - 350), (DX - 165, DY - 380)], np.linspace(0, 1, 60))
    HM = line_mask([hose], 8.5, shape=sh, off=off)
    L.lay(deposit(HM * 0.92, tg, to, burnish=0.6), SEPIA)
    L.lay(deposit(line_mask([hose - [0, 2.6]], 1.8, shape=sh, off=off) * HM * 0.6, tg, to), SKY, 0.8)
    allm = np.clip(suit + boots + br + hm, 0, 1)
    ed = allm * (1 - sstep(0.4, 0.95, ndi.gaussian_filter(allm, 1.1)))
    L.lay(deposit(ed * 0.55, tg, to), INDIGO, 0.7)
    return L, (x0, y0)


def hose_up():
    """the hose continues up and out of frame on the left, behind the near kelp"""
    return bez([(DX - 165, DY - 380), (DX - 260, DY - 400), (DX - 420, DY - 560), (-40, DY - 720)],
               np.linspace(0, 1, 80))


# ================================================================== bubbles & fish
VALVE = (DX + 66, DY - 320)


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
    (360, 1215, 1.05, 0, 0.00), (405, 1242, 0.95, 1, 0.12), (338, 1268, 1.0, 0, 0.27), (396, 1296, 0.9, 0, 0.4),
    (440, 1198, 0.85, 1, 0.55), (770, 1330, 1.0, 0, 0.68), (726, 1358, 0.9, 1, 0.81),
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
    whl = S["whale"]
    bob = 2.0 * np.sin(TAU * t)
    h = whl.A.shape[0]
    Ab = ndi.shift(whl.A, (bob, 0), order=1)
    Pb = ndi.shift(whl.P, (bob, 0, 0), order=1)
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
    layer(img, sf * (0.30 - 0.10 * onwhale), AQUA, [T["shaft"]], tooth, 0.55, grain=0.8)
    layer(img, sf * (0.40 - 0.14 * onwhale), WHITE, [T["shaft"], T["water"]], tooth, 0.8, burnish=0.5, grain=0.7)
    # pleat ridges catch the shafts
    PH = ndi.shift(whl.shaftmask_hi, (bob, 0), order=1)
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
