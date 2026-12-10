"""The two pictures the pins are set to: a sleeping woman lying face-up in
profile, and the mountain range she becomes. Both are display-lightness fields
(1 = bare white board, 0 = pins fully out) at 1080x1920.
"""
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

W, H = 1080, 1920
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)

# face frame: v runs hairline->chin (to the right), u is "forward" (up)
X0, Y0, FH = 250.0, 850.0, 560.0


def fv(v, u):
    return X0 + v * FH, Y0 - u * FH


def catmull(pts, n=12):
    pts = np.asarray(pts, np.float64)
    p = np.vstack([pts[0] * 2 - pts[1], pts, pts[-1] * 2 - pts[-2]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(p[-2])
    return np.array(out)


def curve_vu(pts, n=12):
    c = catmull(pts, n)
    x, y = fv(c[:, 0], c[:, 1])
    return np.stack([x, y], 1)


def func_of_x(curve):
    """Curve monotone in x -> y(x) sampled at every column."""
    xs = np.arange(W, dtype=np.float64)
    o = np.argsort(curve[:, 0])
    return np.interp(xs, curve[o, 0], curve[o, 1]).astype(np.float32)


def noise(scale, seed, aniso=(1.0, 1.0)):
    """Smooth gaussian noise, unit std, feature size ~scale px."""
    r = np.random.default_rng(seed)
    f = max(1, int(scale / 4))
    h, w = H // f + 4, W // f + 4
    n = r.normal(0, 1, (h, w))
    n = ndi.gaussian_filter(n, (scale / f * 0.5 * aniso[0], scale / f * 0.5 * aniso[1]), mode='wrap')
    n = ndi.zoom(n, f, order=1)[:H, :W]
    return (n / (n.std() + 1e-9)).astype(np.float32)


def fbm(scale, seed, octaves=4, gain=0.5, aniso=(1.0, 1.0)):
    s, a, tot, acc = scale, 1.0, 0.0, 0.0
    for o in range(octaves):
        acc = acc + a * noise(s, seed + o * 17, aniso)
        tot += a
        s *= 0.5
        a *= gain
    return acc / tot


def dist_to_poly(pts, closed=False):
    """Distance (px) from every pixel to a polyline."""
    im = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(im)
    pl = [tuple(p) for p in np.asarray(pts)]
    if closed:
        pl = pl + [pl[0]]
    d.line(pl, fill=255, width=1)
    m = np.array(im) > 0
    return ndi.distance_transform_edt(~m).astype(np.float32)


def gblob(cx, cy, rx, ry, ang=0.0):
    c, s = np.cos(ang), np.sin(ang)
    dx, dy = XX - cx, YY - cy
    a = (dx * c + dy * s) / rx
    b = (-dx * s + dy * c) / ry
    return np.exp(-(a * a + b * b)).astype(np.float32)


def stroke(pts, width, soft=1.0, closed=False):
    d = dist_to_poly(pts, closed)
    return np.clip((width * 0.5 - d) / soft + 0.5, 0, 1).astype(np.float32)


def soft_stroke(pts, sigma):
    d = dist_to_poly(pts)
    return np.exp(-(d / sigma) ** 2).astype(np.float32)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------------------
# geometry shared by both pictures
PROFILE_VU = [
    (-0.50, -0.70), (-0.42, -0.43), (-0.36, -0.235), (-0.25, -0.085), (-0.12, 0.0),
    (0.00, 0.035), (0.10, 0.060), (0.20, 0.071), (0.29, 0.070), (0.335, 0.064),
    (0.378, 0.046), (0.42, 0.060), (0.50, 0.105), (0.565, 0.160), (0.600, 0.182),
    (0.622, 0.176), (0.638, 0.148), (0.655, 0.100), (0.672, 0.070), (0.695, 0.072),
    (0.722, 0.090), (0.745, 0.086), (0.760, 0.068), (0.778, 0.077), (0.800, 0.080),
    (0.830, 0.060), (0.866, 0.040), (0.910, 0.054), (0.945, 0.056), (0.985, 0.032),
    (1.010, -0.008), (1.05, -0.080), (1.11, -0.150), (1.24, -0.185), (1.40, -0.215),
    (1.55, -0.200),
]
PROFILE = curve_vu(PROFILE_VU, 16)
YP = func_of_x(PROFILE)                      # silhouette y(x)
FIG = smoothstep(-1.2, 1.2, YY - YP[None, :])  # 1 below silhouette

HAIRLINE_VU = [(0.0, 0.035), (0.03, -0.07), (0.10, -0.20), (0.22, -0.28), (0.34, -0.33),
               (0.42, -0.40), (0.52, -0.44), (0.64, -0.465), (0.74, -0.50), (0.84, -0.575),
               (0.95, -0.61), (1.10, -0.59), (1.30, -0.56), (1.6, -0.53)]
HAIRLINE = curve_vu(HAIRLINE_VU, 16)
YH = func_of_x(HAIRLINE)
YH[: int(X0)] = YP[: int(X0)]
SKULL_C = np.array(fv(0.30, -0.45))
SKULL_R = np.array([0.64 * FH, 0.53 * FH])

EYE = np.array(fv(0.432, -0.105))            # closed eye, lash line centre
EAR_C = np.array(fv(0.555, -0.515))
EAR_ANG = -0.22
CENTERLINE = catmull([(320, 1250), (400, 1390), (560, 1500), (630, 1610), (560, 1720),
                      (470, 1820), (500, 1990)], 20)


def skin_mask():
    m = FIG * smoothstep(-5.0, 5.0, YH[None, :] - YY + 2.5 * noise(8, 5)) * smoothstep(X0 - 2, X0 + 4, XX)
    return m.astype(np.float32)


SKIN = skin_mask()
DPROF = np.clip(YY - YP[None, :], 0, None)
DHAIR = np.clip(YH[None, :] - YY, 0, None)


# ----------------------------------------------------------------------------
def sky():
    r = np.random.default_rng(11)
    base = 0.085 + 0.035 * np.clip(YY / 900.0, 0, 1)
    base += 0.02 * fbm(260, 5, 3)
    moon_c = (815.0, 300.0)
    rm = np.hypot(XX - moon_c[0], YY - moon_c[1])
    halo = 0.20 * np.exp(-(rm / 120.0) ** 1.4) + 0.06 * np.exp(-(rm / 330.0) ** 2)
    disc = smoothstep(47.0, 44.0, rm)
    mare = 0.10 * smoothstep(0.4, 1.3, fbm(22, 9, 2)) + 0.07 * gblob(800, 288, 16, 12, 0.4) \
        + 0.06 * gblob(828, 316, 13, 10, -0.3)
    limb = 0.08 * smoothstep(30, 47, rm)
    moon = disc * (0.97 - mare - limb)
    s = np.maximum(base + halo, moon)
    # stars: single pins and tiny clusters pushed back
    st = np.zeros((H, W), np.float32)
    n = 110
    xs = r.uniform(10, W - 10, n)
    ys = r.uniform(10, 760, n)
    mags = r.uniform(0, 1, n) ** 3
    # (vectorised star splat)
    for x, y, m in zip(xs, ys, mags):
        if np.hypot(x - moon_c[0], y - moon_c[1]) < 140:
            continue
        rad = 1.4 + 2.4 * m
        x0, y0 = int(x) - 9, int(y) - 9
        sub = np.exp(-((XX[y0:y0 + 19, x0:x0 + 19] - x) ** 2 + (YY[y0:y0 + 19, x0:x0 + 19] - y) ** 2) / rad ** 2)
        st[y0:y0 + 19, x0:x0 + 19] = np.maximum(st[y0:y0 + 19, x0:x0 + 19], (0.30 + 0.62 * m) * sub)
    return np.clip(np.maximum(s, st + base * (1 - st)), 0, 1).astype(np.float32)


# ----------------------------------------------------------------------------
def norm2(vx, vy):
    n = np.hypot(vx, vy) + 1e-6
    return (vx / n).astype(np.float32), (vy / n).astype(np.float32)


def centerline_dist():
    cl = CENTERLINE
    f = 4
    sx, sy = XX[::f, ::f], YY[::f, ::f]
    d2 = (sx[..., None] - cl[None, None, :, 0]) ** 2 + (sy[..., None] - cl[None, None, :, 1]) ** 2
    return sx, sy, d2


def hair_field():
    """Strand direction: away from the hairline, sagging with gravity (she lies
    face up, so hair falls toward the bottom of the frame), then down the cascade."""
    hl_ext = np.vstack([HAIRLINE, [[W + 200, HAIRLINE[-1, 1]]]])
    dh = dist_to_poly(hl_ext)
    dh = ndi.gaussian_filter(dh, 4)
    gy, gx = np.gradient(dh)
    gx, gy = norm2(gx, gy)
    g = 0.25 + 0.6 * smoothstep(20, 380, dh)
    hx, hy = norm2(gx * (1 - g), gy * (1 - g) + g)
    # cascade: smooth blend of centreline tangents, fanning out as it widens
    cl = CENTERLINE
    tang = np.gradient(cl, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    sx, sy, d2 = centerline_dist()
    wk = np.exp(-d2 / (2 * 110.0 ** 2))
    cx_ = (wk * tang[None, None, :, 0]).sum(-1) / (wk.sum(-1) + 1e-9)
    cy_ = (wk * tang[None, None, :, 1]).sum(-1) / (wk.sum(-1) + 1e-9)
    k = np.argmin(d2, -1)
    off = (sx - cl[k, 0]) * cy_ - (sy - cl[k, 1]) * cx_
    off = ndi.gaussian_filter(off, 6)
    spread = 0.0009 * off
    ccx = cx_ - spread * cy_
    ccy = cy_ + spread * cx_
    ccx = ndi.zoom(ccx, 4, order=1)[:H, :W]
    ccy = ndi.zoom(ccy, 4, order=1)[:H, :W]
    ccx, ccy = norm2(ccx, ccy)
    bottom = SKULL_C[1] + SKULL_R[1]
    w = smoothstep(bottom - 170, bottom + 40, YY)
    vx = (1 - w) * hx + w * ccx
    vy = (1 - w) * hy + w * ccy
    vx = ndi.gaussian_filter(vx, 10)
    vy = ndi.gaussian_filter(vy, 10)
    vx, vy = norm2(vx, vy)
    # soft waves through the long hair: rotate the flow back and forth
    ph = 2 * np.pi * (YY + 0.25 * XX) / (260.0 + 40 * noise(300, 62)) + 0.7 * noise(300, 61) + 2.2 * noise(70, 63, (3.0, 0.6))
    amp = 0.30 * smoothstep(SKULL_C[1], bottom + 120, YY) + 0.06
    da = amp * np.sin(ph)
    c, s_ = np.cos(da), np.sin(da)
    vx, vy = norm2(vx * c - vy * s_, vx * s_ + vy * c)
    return vx, vy


def trace(vx, vy, seeds, steps, h=2.0):
    p = seeds.astype(np.float64).copy()
    out = [p.copy()]
    for _ in range(steps):
        xi = np.clip(p[:, 0], 0, W - 1.001)
        yi = np.clip(p[:, 1], 0, H - 1.001)
        ax = ndi.map_coordinates(vx, [yi, xi], order=1)
        ay = ndi.map_coordinates(vy, [yi, xi], order=1)
        mid = p + 0.5 * h * np.stack([ax, ay], 1)
        xi = np.clip(mid[:, 0], 0, W - 1.001)
        yi = np.clip(mid[:, 1], 0, H - 1.001)
        bx = ndi.map_coordinates(vx, [yi, xi], order=1)
        by = ndi.map_coordinates(vy, [yi, xi], order=1)
        p = p + h * np.stack([bx, by], 1)
        out.append(p.copy())
    return np.stack(out, 1)  # (n, steps+1, 2)


def splat(acc, pts, vals):
    x = pts[:, 0]
    y = pts[:, 1]
    ok = (x >= 0) & (x < W - 1) & (y >= 0) & (y < H - 1)
    x, y, v = x[ok], y[ok], vals[ok]
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    for dx, dy, wgt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)),
                        (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        np.add.at(acc, (y0 + dy, x0 + dx), v * wgt)


def densify(path, val, step=0.7):
    seg = np.linalg.norm(np.diff(path, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.arange(0, s[-1], step)
    p = np.stack([np.interp(t, s, path[:, 0]), np.interp(t, s, path[:, 1])], 1)
    return p, np.interp(t, s, val)


def hair_region():
    cx, cy = SKULL_C
    er = np.hypot((XX - cx) / (SKULL_R[0] + 25), (YY - cy) / (SKULL_R[1] + 25))
    head = smoothstep(1.03, 0.96, er + 0.035 * fbm(50, 21, 3))
    sx, sy, d2 = centerline_dist()
    d = ndi.zoom(np.sqrt(d2.min(-1)), 4, order=1)[:H, :W]
    hw = 150 + 260 * smoothstep(1250, 1950, YY)
    casc = smoothstep(1.0, 0.72, d / hw + 0.12 * fbm(110, 23, 3)) * smoothstep(1100, 1300, YY)
    m = np.maximum(head, casc) * FIG
    m = np.maximum(m, FIG * smoothstep(X0 + 10, X0 - 10, XX))
    return np.clip(m, 0, 1).astype(np.float32), d


HXY = np.array([0.40, -0.92]) / np.hypot(0.40, 0.92)


def hair(vx, vy):
    r = np.random.default_rng(31)
    region, dcl = hair_region()
    seeds = []
    hl = HAIRLINE[(HAIRLINE[:, 0] < 1000)]
    for k in range(900):
        p = hl[r.integers(len(hl))] + r.normal(0, 4, 2)
        seeds.append(p)
    ys, xs = np.nonzero(region[::5, ::5] > 0.5)
    pick = r.choice(len(xs), 3200, replace=False)
    for i in pick:
        seeds.append([xs[i] * 5 + r.uniform(0, 5), ys[i] * 5 + r.uniform(0, 5)])
    seeds = np.array(seeds)
    fw = trace(vx, vy, seeds, 330, 2.2)
    bw = trace(-vx, -vy, seeds, 90, 2.2)
    acc = np.zeros((H, W), np.float64)
    nS = len(seeds)
    bright = r.uniform(0, 1, nS) ** 2.0
    bright[r.random(nS) < 0.07] = 1.0
    strands = []
    for i in range(nS):
        path = np.vstack([bw[i, ::-1], fw[i, 1:]])
        # stop strands that leave the hair
        inside = ndi.map_coordinates(region * (1 - SKIN), [np.clip(path[:, 1], 0, H - 1), np.clip(path[:, 0], 0, W - 1)], order=1) > 0.5
        if inside.sum() < 10:
            continue
        idx = np.nonzero(inside)[0]
        path = path[idx[0]:idx[-1] + 1]
        strands.append((path, bright[i]))
        n = len(path)
        t = np.linspace(0, 1, n)
        tg = np.gradient(path, axis=0)
        tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
        th = tg[:, 0] * HXY[0] + tg[:, 1] * HXY[1]
        spec = (1 - th * th) ** 4
        arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
        val = bright[i] * (0.15 + 0.85 * smoothstep(10, 70, arc)) * smoothstep(0, 60, arc[-1] - arc) * (0.22 + 0.95 * spec)
        dp, dv = densify(path, val)
        splat(acc, dp, dv)
    acc = ndi.gaussian_filter(acc, 0.75)
    s = np.clip(acc / 1.1, 0, 1) ** 0.75
    # volume light: the crown catches the moon, underside in shadow
    ex = (XX - SKULL_C[0]) / SKULL_R[0]
    ey = (YY - SKULL_C[1]) / SKULL_R[1]
    en = np.hypot(ex, ey) + 1e-6
    vol = np.clip(0.55 - 0.65 * ey / en * smoothstep(0.3, 1.0, en) + 0.2 * ex / en, 0, 1)
    vol = vol * (1 - smoothstep(SKULL_C[1] + SKULL_R[1] * 0.6, SKULL_C[1] + SKULL_R[1] * 1.3, YY)) \
        + smoothstep(SKULL_C[1] + SKULL_R[1] * 0.6, SKULL_C[1] + SKULL_R[1] * 1.3, YY) * \
        (0.45 + 0.4 * smoothstep(-0.7, 1.0, fbm(170, 41, 3)))
    vol = vol * (1 - 0.55 * np.exp(-np.clip(YY - YH[None, :], 0, None) / 45.0) * smoothstep(X0 + 120, X0 + 300, XX))
    edge = smoothstep(0.0, 0.25, region)
    rim = 0.30 * np.exp(-DPROF / 14.0) * smoothstep(X0 + 5, X0 - 40, XX)   # moonlit crown
    lum = (0.05 + 0.10 * vol) * edge + 0.80 * s * (0.30 + 0.70 * vol + rim * 2) * edge + rim * edge
    return np.clip(lum, 0, 1).astype(np.float32), region, strands


# ----------------------------------------------------------------------------
def func_of_y(curve):
    ys = np.arange(H, dtype=np.float64)
    o = np.argsort(curve[:, 1])
    return np.interp(ys, curve[o, 1], curve[o, 0], left=1e5, right=curve[o[-1], 0]).astype(np.float32)


def face_relief():
    """Bas-relief depth (px, toward camera) of the side of her face."""
    xs = np.arange(W, dtype=np.float32)
    vx = (xs - X0) / FH
    redge = np.interp(vx, [0.0, 0.3, 0.42, 0.55, 0.62, 0.68, 0.82, 0.95, 1.05, 1.3],
                      [70, 70, 45, 26, 20, 30, 30, 45, 50, 75])
    redge = ndi.gaussian_filter1d(redge, 30, mode='nearest').astype(np.float32)[None, :]
    t = np.clip(DPROF / redge, 0, 1)
    z = redge * np.sqrt(1 - (1 - t) ** 2) * 1.1
    # head turns away toward the hairline
    dhs = np.clip(YH[None, :] - YY, -80, None)
    z -= 30 * np.exp(-dhs / 32.0) * smoothstep(X0, X0 + 40, XX)
    ex, ey = EYE
    z -= 24 * gblob(ex - 4, ey - 10, 54, 40, 0.3)                  # orbit
    z += 17 * gblob(ex - 12, ey - 6, 28, 18, 0.6)                  # closed lid on the eyeball
    brow = curve_vu([(0.300, -0.010), (0.318, -0.060), (0.335, -0.110), (0.36, -0.160)], 10)
    z += 7 * soft_stroke(brow, 14)
    nose_poly = curve_vu([(0.378, 0.046), (0.50, 0.105), (0.60, 0.182), (0.638, 0.148),
                          (0.672, 0.070), (0.655, -0.005), (0.60, -0.030), (0.50, -0.035),
                          (0.42, -0.015)], 6)
    im = Image.new('L', (W, H), 0)
    ImageDraw.Draw(im).polygon([tuple(p) for p in nose_poly], fill=255)
    nm = ndi.gaussian_filter(np.array(im, np.float32) / 255.0, 7)
    z += 18 * nm
    ax, ay = fv(0.628, 0.030)
    z += 9 * gblob(ax, ay, 20, 15, -0.3)
    ala = curve_vu([(0.585, 0.060), (0.598, 0.012), (0.630, -0.008), (0.660, 0.018), (0.668, 0.048)], 10)
    z -= 4 * soft_stroke(ala, 4.5)
    z -= 12 * gblob(*fv(0.652, 0.070), 8, 5, 0.5)
    z += 16 * gblob(*fv(0.53, -0.24), 105, 70, 0.4)                # cheekbone
    nl = curve_vu([(0.665, 0.0), (0.700, -0.032), (0.740, -0.052), (0.780, -0.058)], 10)
    z -= 6 * soft_stroke(nl, 9)
    lips = curve_vu([(0.700, 0.072), (0.722, 0.090), (0.745, 0.086), (0.760, 0.068),
                     (0.778, 0.077), (0.800, 0.080), (0.825, 0.062)], 8)
    z += 8 * np.exp(-(dist_to_poly(lips) / 22.0) ** 2) * smoothstep(0.69, 0.71, (XX - X0) / FH) \
        * smoothstep(0.835, 0.815, (XX - X0) / FH)
    lipline = curve_vu([(0.760, 0.068), (0.762, 0.035), (0.764, 0.0), (0.770, -0.028)], 10)
    z -= 7 * soft_stroke(lipline, 2.4)
    z -= 6 * gblob(*fv(0.772, -0.034), 7, 8)
    z -= 6 * gblob(*fv(0.862, 0.012), 14, 26)
    z += 10 * gblob(*fv(0.935, 0.000), 34, 36)
    jaw = curve_vu([(1.005, -0.010), (0.975, -0.150), (0.925, -0.300), (0.885, -0.43),
                    (0.80, -0.50), (0.70, -0.535), (0.60, -0.56)], 10)
    jx = func_of_y(jaw)
    neck = smoothstep(-20, 22, XX - jx[:, None])
    z -= 26 * neck
    z += 4 * gblob(*fv(0.70, -0.47), 22, 14)   # ear lobe peeking from the hair
    z += 22 * neck * np.clip(DPROF / 80.0, 0, 1) ** 0.5 * smoothstep(1.0, 1.2, (XX - X0) / FH)
    z -= 10 * gblob(*fv(0.20, -0.20), 70, 55)                       # temple
    return ndi.gaussian_filter(z, 1.4)


def ear_relief():
    c, s_ = np.cos(EAR_ANG), np.sin(EAR_ANG)
    dx, dy = XX - EAR_C[0], YY - EAR_C[1]
    a = dx * c + dy * s_          # along the ear (top of ear at a<0, lobe a>0)
    b = -dx * s_ + dy * c         # b<0 faces the face (front)
    th = np.arctan2(b / 1.0, a)
    rx = 70.0
    ry = 40.0 * (1 - 0.22 * np.cos(th))
    rr = np.hypot(a / rx, b / ry)
    shape = smoothstep(1.02, 0.90, rr)
    z = 8 * ndi.gaussian_filter(shape, 3.0)
    # helix rim: ridge just inside the outline, open toward the front
    rim = np.exp(-((rr - 0.86) / 0.07) ** 2) * smoothstep(-0.5, 0.3, b / 46.0 + 0.6 * np.cos(th) * 0 + 0.55)
    z += 3.5 * ndi.gaussian_filter(rim, 2.0)
    z -= 6 * np.exp(-((rr - 0.70) / 0.06) ** 2) * smoothstep(-0.2, 0.4, b / 46.0 + 0.5)  # scapha groove
    # concha hollow and canal, tragus in front of it
    def loc(pa, pb, ra, rb):
        return np.exp(-(((a - pa) / ra) ** 2 + ((b - pb) / rb) ** 2))
    z -= 10 * loc(2, -6, 28, 17)
    z -= 6 * loc(6, -16, 10, 8)
    z += 7 * loc(10, -36, 11, 9)
    # antihelix arc
    z += 6 * np.exp(-((np.hypot((a + 4) / 52.0, (b + 6) / 30.0) - 1.0) / 0.12) ** 2) * smoothstep(-10, 15, b + 0.3 * a)
    z += 6 * loc(58, 4, 22, 18)    # lobe
    return z


def face_skin():
    z = face_relief()
    gy, gx = np.gradient(z)
    nx, ny, nz = -gx, -gy, np.ones_like(z)
    n = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / n, ny / n, nz / n
    l = np.array([0.35, -0.80, 0.40])
    l /= np.linalg.norm(l)
    d = nx * l[0] + ny * l[1] + nz * l[2]
    wrap = 0.35
    shade = np.clip((d + wrap) / (1 + wrap), 0, 1) ** 1.35
    # cavities collect less light
    cav = np.clip(ndi.gaussian_filter(z, 8) - z, 0, None)
    shade *= np.exp(-cav / 9.0)
    L = 0.05 + 0.92 * shade ** 1.1
    # lashes and lid line are drawn, not modelled
    ex, ey = EYE
    lash = curve_vu([(0.418, -0.050), (0.432, -0.080), (0.438, -0.112), (0.436, -0.140)], 10)
    L -= 0.42 * soft_stroke(lash, 3.4)
    L -= 0.14 * soft_stroke(lash + np.array([6.0, 0.0]), 7.0)
    lashes = np.zeros((H, W), np.float32)
    for t in np.linspace(0.04, 0.96, 15):
        i = int(t * (len(lash) - 1))
        p = lash[i]
        ang = np.deg2rad(-30 + 22 * t)
        ln = 11 + 9 * np.sin(np.pi * t)
        q = p + ln * np.array([np.cos(ang), np.sin(ang)])
        mid = p + 0.55 * ln * np.array([np.cos(ang + 0.3), np.sin(ang + 0.3)])
        lashes = np.maximum(lashes, soft_stroke(np.array([p, mid, q]), 1.6))
    L -= 0.30 * ndi.gaussian_filter(lashes, 1.0)
    crease = curve_vu([(0.392, -0.045), (0.397, -0.085), (0.405, -0.125), (0.418, -0.150)], 10)
    L -= 0.12 * soft_stroke(crease, 2.5)
    brow = curve_vu([(0.300, -0.010), (0.318, -0.060), (0.335, -0.110), (0.36, -0.160)], 10)
    L -= 0.16 * soft_stroke(brow, 9)
    L -= 0.35 * gblob(*fv(0.652, 0.072), 7, 4, 0.5)                 # nostril
    L -= 0.06 * np.exp(-(dist_to_poly(curve_vu([(0.700, 0.072), (0.722, 0.090), (0.745, 0.086), (0.760, 0.068), (0.778, 0.077), (0.800, 0.080), (0.825, 0.062)], 8)) / 18.0) ** 2) \
        * smoothstep(0.69, 0.71, (XX - X0) / FH) * smoothstep(0.835, 0.815, (XX - X0) / FH)
    L += 0.05 * np.exp(-DPROF / 4.0)
    return np.clip(ndi.gaussian_filter(L, 1.2), 0, 1).astype(np.float32)


def build_face():
    sk = sky()
    vx, vy = hair_field()
    hl, region, strands = hair(vx, vy)
    skin = face_skin()
    void = 0.06 + 0.015 * fbm(200, 77, 2)
    sh = gblob(1080, 1330, 300, 170, -0.25)
    void = void + 0.24 * sh * smoothstep(1180, 1300, YY) * (0.6 + 0.4 * np.clip(-(YY - 1250) / 120, 0, 1))
    body = region * hl + (1 - region) * void
    sk_soft = ndi.gaussian_filter(SKIN, 1.2)
    fig = sk_soft * skin + (1 - sk_soft) * body
    out = FIG * fig + (1 - FIG) * sk
    return np.clip(out, 0, 1).astype(np.float32), dict(sky=sk, strands=strands, region=region)


# ----------------------------------------------------------------------------
def sample(field, yc, xc):
    return ndi.map_coordinates(field, [yc, xc], order=1, mode='mirror')


def build_mountains(sk, strands):
    r = np.random.default_rng(55)
    xs = np.arange(W, dtype=np.float32)
    j1 = ndi.gaussian_filter1d(r.normal(0, 1, W), 2.5)
    j2 = ndi.gaussian_filter1d(r.normal(0, 1, W), 10)
    j1 /= j1.std()
    j2 /= j2.std()
    rough = 1.0 - 0.7 * np.exp(-((xs - fv(0.60, 0)[0]) / 26.0) ** 2)
    rough *= smoothstep(X0 - 30, X0 + 30, xs)
    R = YP + rough * (2.5 * np.abs(j1) * -1 + 6 * j2) - 3
    # conifers on the crown hill (left): serrated crest
    trees_x = np.zeros(W, np.float32)
    x = 0.0
    while x < X0 + 10:
        wdt = r.uniform(5, 9)
        ht = r.uniform(6, 14)
        sel = (xs > x - wdt) & (xs < x + wdt)
        trees_x[sel] = np.maximum(trees_x[sel], ht * (1 - np.abs(xs[sel] - x) / wdt))
        x += r.uniform(3, 8)
    R = R - trees_x * smoothstep(X0 + 10, X0 - 30, xs)
    R = R.astype(np.float32)
    dR = YY - R[None, :]
    FIGm = smoothstep(-0.8, 0.8, dR)
    s = sk + 0.11 * np.exp(-np.clip(-dR, 0, None) / 170.0) * (1 - FIGm)
    # pseudo-terrain: domain-warped ridged noise in (x, depth-below-crest) coords
    base = [noise(s_, 200 + i, (1.0, 1.0)) for i, s_ in enumerate((110, 52, 24, 11))]
    wx = 30 * noise(90, 210)
    wy = 30 * noise(90, 211)
    yc = np.clip(dR, 0, None) * 0.55 + 300 + wy
    xc = XX * 1.0 + wx
    Z = -dR * 0.75
    amp = 34.0
    for i, b in enumerate(base):
        n = sample(b, yc * (0.7 ** 0), xc)
        Z = Z + amp * (1 - np.abs(n)) ** 2
        amp *= 0.5
    Z = ndi.gaussian_filter(Z, 1.0)
    gy, gx = np.gradient(Z)
    lit_n = np.clip(0.50 - 0.85 * gx - 0.25 * (gy + 0.75), 0, 1) ** 0.9
    # big facets: a face below a ridge descending to the right looks toward the moon
    dd = np.clip(dR, 0, None)
    sig = [5, 12, 28, 60, 110]
    slopes = np.stack([np.gradient(ndi.gaussian_filter1d(R.astype(np.float64), s_, mode='nearest')) for s_ in sig])
    fi = np.interp(dd, [0, 30, 90, 190, 330], [0, 1, 2, 3, 4])
    i0 = np.clip(np.floor(fi).astype(int), 0, 3)
    fr = fi - i0
    cols = np.arange(W)[None, :].repeat(H, 0)
    S = slopes[i0, cols] * (1 - fr) + slopes[i0 + 1, cols] * fr
    S = S + 0.25 * noise(35, 225, (2.0, 0.7))
    lit_big = np.clip(0.45 + 1.6 * S, 0, 1)
    lit = 0.62 * lit_big + 0.38 * lit_n
    snow = smoothstep(0.05, 0.55, (Z + dR * 0.75) / 55.0 - dR / 380.0 + 0.15 * noise(30, 220))
    mL = (0.18 + 0.82 * lit) * (0.42 + 0.58 * snow)
    depth_fade = smoothstep(60, 340, dR)
    mL = mL * (1 - 0.45 * depth_fade) + 0.16 * depth_fade
    mL += 0.10 * np.exp(-np.clip(dR, 0, None) / 4.0) * smoothstep(X0, X0 + 40, XX)
    ex, ey = EYE
    cirq = gblob(ex - 4, ey - 2, 58, 44, 0.25)
    mL = mL * (1 - 0.9 * cirq)
    # forest belt at the foot of the massif
    fb = smoothstep(YH[None, :] - 110, YH[None, :] - 10, YY)
    speck = np.clip(noise(4, 107), 0, None) * 0.05
    mL = mL * (1 - fb) + fb * (0.11 + speck)
    crown = smoothstep(X0 + 20, X0 - 25, XX) * FIGm
    mL = mL * (1 - crown) + crown * (0.10 + 0.20 * np.exp(-np.clip(dR, 0, None) / 8.0) + 0.06 * smoothstep(-1, 1.5, fbm(60, 230, 3)) + speck)
    m = mL
    # valley: receding layers of wooded spurs with mist between them
    m = m + 0.50 * np.exp(-((YY - (1165 + 20 * np.sin(XX / 150.0))) / 60.0) ** 2) * \
        (0.6 + 0.4 * smoothstep(-0.8, 1.0, fbm(160, 111, 3)))
    cl = CENTERLINE
    rx_at = lambda yv: np.interp(yv, cl[:, 1], cl[:, 0])
    layers = [  # side, y at outer edge, y at river end, value, gap to river
        ('L', 1205, 1250, 0.42, 30), ('R', 1215, 1265, 0.39, 30),
        ('R', 1290, 1360, 0.33, 40), ('L', 1330, 1420, 0.28, 45),
        ('R', 1430, 1540, 0.23, 60), ('L', 1520, 1650, 0.19, 70),
        ('R', 1640, 1770, 0.15, 90), ('L', 1760, 1880, 0.12, 110),
    ]
    for k, (side, ya, yb, val, gap) in enumerate(layers):
        xr = rx_at(yb)
        if side == 'L':
            xe = xr - gap
            t = np.clip(xs / xe, 0, 3)
        else:
            xe = xr + gap
            t = np.clip((W - xs) / (W - xe), 0, 3)
        crest = ya + (yb - ya) * t ** 1.4 + 260 * np.exp((t - 1) / 0.07)
        crest = crest + 12 * ndi.gaussian_filter1d(r.normal(0, 1, W), 25) * 3
        tr = np.zeros(W, np.float32)
        xx = 0.0
        while xx < W:
            wdt = r.uniform(3.5, 6) * (1 + 0.5 * k / 8)
            ht = r.uniform(4, 10) * (1 + 0.8 * k / 8)
            sel = (xs > xx - wdt) & (xs < xx + wdt)
            tr[sel] = np.maximum(tr[sel], ht * (1 - np.abs(xs[sel] - xx) / wdt))
            xx += r.uniform(2.5, 7) * (1 + 0.5 * k / 8)
        crest = crest - tr
        msk = smoothstep(-0.8, 0.8, YY - crest[None, :])
        dd = np.clip(YY - crest[None, :], 0, None)
        rim = 0.22 * np.exp(-dd / 3.5) * (0.6 + 0.4 * (side == 'R'))
        lay = val * (0.85 + 0.3 * np.exp(-dd / 40.0)) + rim + speck * 0.8
        lay = lay + 0.14 * smoothstep(50, 200, dd) * (1 - k / 9)
        lay = lay * (0.85 + 0.15 * smoothstep(-1, 1, fbm(50, 240 + k, 3)))
        firs = np.clip(noise(4 + k * 0.4, 260 + k, (1.8, 0.6)), -1, 2) * (0.025 + 0.004 * k)
        lay = lay + firs * smoothstep(0, 25, dd)
        m = m * (1 - msk) + msk * lay
    # river along the centreline, widening toward us
    dcl = dist_to_poly(cl)
    rw = 2.5 + 80 * smoothstep(1180, 1960, YY) ** 1.7
    river = smoothstep(1.0, 0.65, dcl / rw) * smoothstep(1175, 1215, YY)
    rip = 0.86 + 0.14 * noise(10, 131, (0.25, 3.0))
    glit = 0.12 * np.clip(noise(4, 132, (0.4, 2.0)), 0, None)
    rv = (0.72 + 0.2 * smoothstep(1250, 1900, YY)) * rip + glit
    bank = smoothstep(1.4, 1.0, dcl / rw) * (1 - river)
    m = m * (1 - river) + river * rv
    m = m * (1 - 0.5 * bank)
    # tributaries: the brightest hair strands become streams
    st = np.zeros((H, W), np.float64)
    strong = sorted(strands, key=lambda q: -q[1])[:60]
    for path, b in strong:
        p = path[path[:, 1] > 1230]
        if len(p) < 30:
            continue
        dp, dv = densify(p, np.full(len(p), 0.5))
        splat(st, dp, dv)
    st = np.clip(ndi.gaussian_filter(st, 0.8), 0, 1)
    m = np.maximum(m, st * 0.45)
    m = np.clip(m, 0, 1)
    out = FIGm * m + (1 - FIGm) * s
    out = ndi.gaussian_filter(out, 0.7)
    return np.clip(out, 0, 1).astype(np.float32), R


def window_mask():
    ex, ey = EYE
    wx, wy = ex - 6, ey - 2
    rect = smoothstep(8.5, 7.0, np.abs(XX - wx)) * smoothstep(10.0, 8.5, np.abs(YY - wy))
    # mullions: one pin wide
    mull = np.maximum(smoothstep(1.8, 0.8, np.abs(XX - wx)), smoothstep(1.8, 0.8, np.abs(YY - wy + 1)))
    rect = rect * (1 - 0.75 * mull)
    glow = np.exp(-(np.hypot(XX - wx, (YY - wy) * 0.9) / 26.0) ** 1.4)
    glow += 0.6 * np.exp(-(np.abs(XX - wx) / 16.0) ** 2 - np.clip(YY - wy - 10, 0, None) / 40.0) * (YY > wy + 8)
    return rect.astype(np.float32), glow.astype(np.float32)


if __name__ == '__main__':
    import time
    t = time.time()
    face, meta = build_face()
    print('face', time.time() - t)
    mount, R = build_mountains(meta['sky'], meta['strands'])
    print('mount', time.time() - t)
    rect, glow = window_mask()
    np.savez_compressed('work/scene.npz', face=face, mount=mount, rect=rect, glow=glow,
                        region=meta['region'])
    Image.fromarray((face * 255).astype(np.uint8)).save('work/face_tone.png')
    Image.fromarray((np.clip(np.maximum(mount, rect) + 0.15 * glow, 0, 1) * 255).astype(np.uint8)).save('work/mount_tone.png')
