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

HAIRLINE_VU = [(0.0, 0.035), (0.04, -0.08), (0.12, -0.20), (0.26, -0.30), (0.40, -0.38),
               (0.55, -0.455), (0.72, -0.52), (0.90, -0.52), (1.05, -0.48), (1.25, -0.43),
               (1.6, -0.405)]
HAIRLINE = curve_vu(HAIRLINE_VU, 16)
YH = func_of_x(HAIRLINE)
YH[: int(X0)] = YP[: int(X0)]
SKULL_C = np.array(fv(0.30, -0.45))
SKULL_R = np.array([0.64 * FH, 0.53 * FH])

EYE = np.array(fv(0.432, -0.105))            # closed eye, lash line centre
CENTERLINE = catmull([(300, 1250), (360, 1390), (500, 1500), (560, 1610), (490, 1720),
                      (405, 1820), (430, 1990)], 20)


def skin_mask():
    m = FIG * smoothstep(-1.5, 1.5, YH[None, :] - YY) * smoothstep(X0 - 2, X0 + 4, XX)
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
def hair_field():
    """Flow direction for hair strands: round the skull, then down the cascade."""
    cx, cy = SKULL_C
    rx, ry = XX - cx, YY - cy
    tx, ty = ry * (SKULL_R[0] / SKULL_R[1]), -rx * (SKULL_R[1] / SKULL_R[0])
    n = np.hypot(tx, ty) + 1e-6
    tx, ty = tx / n, ty / n
    # cascade: tangent of nearest centreline point plus fanning
    cl = CENTERLINE
    tang = np.gradient(cl, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    f = 4
    sx = XX[::f, ::f]
    sy = YY[::f, ::f]
    d2 = (sx[..., None] - cl[None, None, :, 0]) ** 2 + (sy[..., None] - cl[None, None, :, 1]) ** 2
    k = np.argmin(d2, -1)
    ctx = tang[k, 0]
    cty = tang[k, 1]
    off = (sx - cl[k, 0]) * cty - (sy - cl[k, 1]) * ctx   # signed lateral offset
    spread = 0.0011 * off
    ctx2 = ctx - spread * cty
    cty2 = cty + spread * ctx
    ctx2 = ndi.zoom(ctx2, f, order=1)[:H, :W]
    cty2 = ndi.zoom(cty2, f, order=1)[:H, :W]
    offz = ndi.zoom(off, f, order=1)[:H, :W]
    # skull distance (ellipse radius)
    er = np.hypot(rx / SKULL_R[0], ry / SKULL_R[1])
    w = smoothstep(1.25, 0.95, er) * smoothstep(SKULL_C[1] + SKULL_R[1] * 1.05, SKULL_C[1] + 60, YY)
    w = np.maximum(w, smoothstep(cy + 150, cy - 100, YY))
    vx = w * tx + (1 - w) * ctx2
    vy = w * ty + (1 - w) * cty2
    n = np.hypot(vx, vy) + 1e-6
    return (vx / n).astype(np.float32), (vy / n).astype(np.float32), offz.astype(np.float32)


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


def hair_region():
    cx, cy = SKULL_C
    er = np.hypot((XX - cx) / (SKULL_R[0] + 30), (YY - cy) / (SKULL_R[1] + 30))
    head = smoothstep(1.03, 0.97, er + 0.03 * fbm(60, 21, 2))
    cl = CENTERLINE
    f = 4
    sx, sy = XX[::f, ::f], YY[::f, ::f]
    d = np.sqrt(np.min((sx[..., None] - cl[None, None, :, 0]) ** 2 +
                       (sy[..., None] - cl[None, None, :, 1]) ** 2, -1))
    d = ndi.zoom(d, f, order=1)[:H, :W]
    hw = 120 + 230 * smoothstep(1250, 1950, YY)
    casc = smoothstep(1.0, 0.75, d / hw + 0.10 * fbm(90, 23, 3)) * smoothstep(1150, 1300, YY)
    m = np.maximum(head, casc) * FIG
    m = np.maximum(m, FIG * smoothstep(X0 + 10, X0 - 10, XX))  # all hair left of hairline
    return np.clip(m, 0, 1).astype(np.float32), d


def hair(vx, vy):
    r = np.random.default_rng(31)
    region, dcl = hair_region()
    # seeds: around the hairline (strands start at the face) and through the mass
    seeds = []
    hl = HAIRLINE[(HAIRLINE[:, 0] < 900)]
    for k in range(700):
        p = hl[r.integers(len(hl))] + r.normal(0, 6, 2) + np.array([-6.0, 10.0])
        seeds.append(p)
    ys, xs = np.nonzero(region[::6, ::6] > 0.5)
    pick = r.choice(len(xs), 2600, replace=False)
    for i in pick:
        seeds.append([xs[i] * 6 + r.uniform(0, 6), ys[i] * 6 + r.uniform(0, 6)])
    seeds = np.array(seeds)
    fw = trace(vx, vy, seeds, 260, 2.2)
    bw = trace(-vx, -vy, seeds, 120, 2.2)
    acc = np.zeros((H, W), np.float64)
    accw = np.zeros((H, W), np.float64)
    nS = len(seeds)
    bright = r.uniform(0, 1, nS) ** 2.2
    bright[r.random(nS) < 0.06] = 1.0
    strands = []
    for i in range(nS):
        path = np.vstack([bw[i, ::-1], fw[i, 1:]])
        strands.append(path)
        # taper ends, vary along length
        n = len(path)
        t = np.linspace(0, 1, n)
        val = bright[i] * np.sin(np.pi * t) ** 0.4 * (0.75 + 0.25 * np.sin(t * r.uniform(5, 14) + r.uniform(0, 6)))
        # subsample to ~1px spacing
        dense = np.vstack([np.interp(np.linspace(0, n - 1, n * 2), np.arange(n), path[:, k]) for k in (0, 1)]).T
        dv = np.interp(np.linspace(0, n - 1, n * 2), np.arange(n), val)
        splat(acc, dense, dv)
        splat(accw, dense, np.ones_like(dv))
    acc = ndi.gaussian_filter(acc, 0.7)
    s = np.clip(acc / 1.6, 0, 1) ** 0.8
    # sheen bands across the hair
    sheen = 0.55 + 0.45 * smoothstep(-0.6, 1.0, fbm(140, 41, 3))
    rr = np.hypot((XX - SKULL_C[0]) / SKULL_R[0], (YY - SKULL_C[1]) / SKULL_R[1])
    sheen *= 0.7 + 0.5 * np.exp(-((rr - 0.78) / 0.18) ** 2) * smoothstep(1300, 900, YY)
    lum = 0.06 + 0.62 * s * sheen
    # body of the hair darker toward the edges of the cascade
    return np.clip(lum, 0, 1).astype(np.float32), region, strands, bright


# ----------------------------------------------------------------------------
def face_skin():
    L = 0.90 - 0.30 * smoothstep(0, 300, DPROF) - 0.05 * smoothstep(0, 40, DPROF)
    # turning away toward the hairline / jaw
    L -= 0.20 * np.exp(-DHAIR / 26.0)
    # temple hollow
    L -= 0.10 * gblob(*fv(0.20, -0.20), 70, 55)
    # eye socket
    ex, ey = EYE
    L -= 0.26 * gblob(ex - 8, ey - 10, 52, 40, 0.3)
    # brow (soft dark band along the brow ridge, behind the profile)
    brow = curve_vu([(0.300, -0.010), (0.318, -0.060), (0.335, -0.110), (0.36, -0.160)], 10)
    L -= 0.17 * soft_stroke(brow, 9)
    # closed upper lid: bulge, crease, lash line
    lid = gblob(ex - 10, ey - 7, 26, 17, 0.6)
    L += 0.20 * lid
    crease = curve_vu([(0.392, -0.045), (0.397, -0.085), (0.405, -0.125), (0.418, -0.150)], 10)
    L -= 0.20 * soft_stroke(crease, 3.0)
    lash = curve_vu([(0.418, -0.050), (0.432, -0.080), (0.438, -0.112), (0.436, -0.140)], 10)
    L -= 0.55 * soft_stroke(lash, 2.6)
    lashes = np.zeros((H, W), np.float32)
    for k, t in enumerate(np.linspace(0.05, 0.95, 13)):
        i = int(t * (len(lash) - 1))
        p = lash[i]
        ang = np.deg2rad(-28 + 16 * t)
        ln = 9 + 6 * np.sin(np.pi * t)
        q = p + ln * np.array([np.cos(ang), np.sin(ang)])
        mid = p + 0.6 * ln * np.array([np.cos(ang + 0.25), np.sin(ang + 0.25)])
        lashes = np.maximum(lashes, soft_stroke(np.array([p, mid, q]), 1.3))
    L -= 0.45 * lashes
    # lower lid / under-eye
    L -= 0.08 * gblob(ex + 22, ey + 4, 16, 26, 0.2)
    # cheekbone highlight
    L += 0.09 * gblob(*fv(0.55, -0.22), 90, 60, 0.4)
    # nose: ala bulge + crease + nostril
    ax, ay = fv(0.628, 0.035)
    L += 0.06 * gblob(ax, ay, 20, 16)
    ala = curve_vu([(0.585, 0.065), (0.600, 0.015), (0.632, -0.005), (0.660, 0.020), (0.668, 0.050)], 10)
    L -= 0.32 * soft_stroke(ala, 3.5)
    L -= 0.50 * gblob(*fv(0.650, 0.072), 9, 5, 0.5)
    # shadow under the nose tip (the light comes from the sky above her)
    L -= 0.13 * gblob(*fv(0.648, 0.105), 14, 22)
    # nasolabial fold
    nl = curve_vu([(0.665, 0.005), (0.700, -0.030), (0.740, -0.050), (0.775, -0.055)], 10)
    L -= 0.10 * soft_stroke(nl, 10)
    L += 0.05 * soft_stroke(nl + np.array([6, -6]), 8)
    # lips
    lips_top = curve_vu([(0.700, 0.072), (0.722, 0.090), (0.745, 0.086), (0.760, 0.068), (0.778, 0.077), (0.800, 0.080), (0.825, 0.062)], 8)
    lipmask = np.exp(-(dist_to_poly(lips_top) / 26.0) ** 2) * smoothstep(0.69, 0.71, (XX - X0) / FH) * smoothstep(0.835, 0.815, (XX - X0) / FH)
    L -= 0.12 * lipmask
    lipline = curve_vu([(0.760, 0.068), (0.762, 0.035), (0.763, 0.0), (0.768, -0.025)], 10)
    L -= 0.42 * soft_stroke(lipline, 2.6)
    L -= 0.30 * gblob(*fv(0.770, -0.032), 7, 7)
    L += 0.08 * gblob(*fv(0.792, 0.040), 14, 18)   # lower lip catches light
    L += 0.06 * gblob(*fv(0.728, 0.055), 12, 14)
    # mentolabial sulcus and chin
    L -= 0.10 * gblob(*fv(0.862, 0.010), 16, 30)
    L += 0.06 * gblob(*fv(0.935, 0.010), 30, 34)
    # jaw line and neck in shadow
    jaw = curve_vu([(1.005, -0.010), (0.975, -0.150), (0.925, -0.300), (0.86, -0.42), (0.80, -0.50)], 10)
    djaw = dist_to_poly(jaw)
    # neck: right of jaw line (v>1.0) and below
    jx = func_of_y(jaw)
    neck = smoothstep(-6, 12, XX - jx[:, None])
    L -= 0.24 * neck * smoothstep(0, 120, DPROF) + 0.08 * neck
    L -= 0.16 * np.exp(-(djaw / 9.0) ** 2) * smoothstep(0, 60, DPROF)
    # throat highlight along the profile, sternocleidomastoid hint
    L += 0.05 * soft_stroke(curve_vu([(1.12, -0.16), (1.25, -0.25), (1.45, -0.32)], 6), 14)
    # soft subsurface glow at the very edge of the silhouette
    L += 0.04 * np.exp(-DPROF / 6.0)
    L = ndi.gaussian_filter(L, 1.0)
    return np.clip(L, 0, 1).astype(np.float32)


def func_of_y(curve):
    ys = np.arange(H, dtype=np.float64)
    o = np.argsort(curve[:, 1])
    return np.interp(ys, curve[o, 1], curve[o, 0], left=1e5, right=1e5).astype(np.float32)


def build_face():
    sk = sky()
    vx, vy, off = hair_field()
    hl, region, strands, bright = hair(vx, vy)
    skin = face_skin()
    void = 0.07 + 0.02 * fbm(200, 77, 2)
    body = region * hl + (1 - region) * void
    fig = SKIN * skin + (1 - SKIN) * body
    out = FIG * fig + (1 - FIG) * sk
    return np.clip(out, 0, 1).astype(np.float32), dict(sky=sk, strands=strands, bright=bright,
                                                        region=region)


# ----------------------------------------------------------------------------
def build_mountains(sk, strands, bright):
    r = np.random.default_rng(55)
    xs = np.arange(W, dtype=np.float32)
    # jagged ridge following the profile
    j1 = ndi.gaussian_filter1d(r.normal(0, 1, W), 3)
    j2 = ndi.gaussian_filter1d(r.normal(0, 1, W), 12)
    j1 /= j1.std()
    j2 /= j2.std()
    rough = 1.0 - 0.75 * np.exp(-((xs - fv(0.60, 0)[0]) / 30.0) ** 2)
    R = YP + rough * (3.5 * j1 + 7 * j2) - 4
    R = R.astype(np.float32)
    dR = YY - R[None, :]
    FIGm = smoothstep(-1.0, 1.0, dR)
    # sky with horizon glow behind the range
    s = sk + 0.10 * np.exp(-np.clip(-dR, 0, None) / 160.0) * smoothstep(-900, -200, dR)
    # pseudo-terrain: elevation falls away from ridge; ridged noise elongated downslope
    v = dR * 0.42
    n1 = noise(70, 101, (2.4, 0.9))
    n2 = noise(30, 102, (2.2, 0.8))
    n3 = noise(12, 103, (2.0, 0.8))
    rid = (1 - np.abs(n1)) * 1.0 + (1 - np.abs(n2)) * 0.5 + (1 - np.abs(n3)) * 0.25
    Z = -dR * 0.9 + 26 * rid
    gx = np.gradient(Z, axis=1)
    gy = np.gradient(Z, axis=0)
    lit = np.clip(0.55 - 0.55 * gx - 0.15 * (gy + 0.9), 0, 1)
    # snow on the high gentle ground, rock on the steep
    snow = smoothstep(-0.2, 0.6, rid / 1.75 - dR / 420 + 0.25 * noise(40, 104))
    mL = (0.22 + 0.70 * lit) * (0.35 + 0.65 * snow)
    mL *= 1.0 - 0.45 * smoothstep(60, 330, dR)
    mL += 0.07 * np.exp(-np.clip(dR, 0, None) / 5.0)  # rim of moonlight on the crest
    # dark cirque where her eye was
    ex, ey = EYE
    cirq = gblob(ex - 4, ey - 2, 46, 36, 0.25)
    mL = mL * (1 - 0.82 * cirq)
    # forest belt below the snow massif
    fb = smoothstep(YH[None, :] - 90, YH[None, :] + 10, YY)
    trees = np.clip(noise(5, 107) * 0.5 + 0.1, 0, 1) * 0.10
    mL = mL * (1 - fb) + fb * (0.07 + trees * 0.8)
    # crown hill (left): dark wooded dome with a lit rim
    crown = smoothstep(X0 + 20, X0 - 20, XX) * FIGm
    mL = mL * (1 - crown) + crown * (0.08 + 0.06 * np.exp(-np.clip(dR, 0, None) / 10.0) + trees * 0.6)
    # valley mist
    mist_y = 1180 + 25 * np.sin(XX / 170.0)
    mist = np.exp(-((YY - mist_y) / 55.0) ** 2) * (0.5 + 0.5 * smoothstep(-0.8, 1.0, fbm(160, 111, 3)))
    # foothills: dark, with moonlit spurs
    fh = smoothstep(1130, 1220, YY)
    spur = np.zeros((H, W), np.float32)
    for k, (x0, y0, x1, y1) in enumerate([(0, 1300, 380, 1420), (1080, 1270, 640, 1450),
                                         (0, 1560, 300, 1640), (1080, 1600, 700, 1700),
                                         (0, 1800, 230, 1860), (1080, 1820, 800, 1880)]):
        t = np.linspace(0, 1, 40)
        pts = np.stack([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t ** 0.7 - 30 * np.sin(np.pi * t)], 1)
        spur = np.maximum(spur, soft_stroke(pts, 4.0) * (0.6 + 0.4 * (k % 2)))
    hills = 0.05 + 0.04 * fbm(80, 121, 3) * 0.5 + trees * 0.7 + 0.22 * spur
    # streams = the brightest hair strands; main river along the centreline
    st = np.zeros((H, W), np.float64)
    idx = np.argsort(-bright)[:40]
    for i in idx:
        p = strands[i]
        p = p[(p[:, 1] > 1200)]
        if len(p) < 20:
            continue
        splat(st, p, np.full(len(p), 0.8))
    st = np.clip(ndi.gaussian_filter(st, 0.9) * 1.2, 0, 1)
    cl = CENTERLINE
    dcl = dist_to_poly(cl)
    rw = 3 + 85 * smoothstep(1180, 1960, YY) ** 1.6
    river = smoothstep(1.0, 0.6, dcl / rw) * smoothstep(1160, 1230, YY)
    ripple = 0.75 + 0.25 * np.sin(YY * 0.9 + 6 * noise(30, 131)) * smoothstep(1300, 1700, YY)
    rv = 0.86 * river * ripple
    valley = np.maximum(hills, np.maximum(rv, st * 0.7 * smoothstep(1200, 1400, YY)))
    m = mL * (1 - fh) + valley * fh
    m = m + 0.42 * mist * (1 - 0.5 * fh * 0) * smoothstep(900, 1100, YY)
    m = np.clip(m, 0, 1)
    out = FIGm * m + (1 - FIGm) * s
    out = ndi.gaussian_filter(out, 0.8)
    return np.clip(out, 0, 1).astype(np.float32), R


def window_mask():
    ex, ey = EYE
    wx, wy = ex - 6, ey - 2
    rect = smoothstep(5.5, 4.0, np.abs(XX - wx)) * smoothstep(7.0, 5.5, np.abs(YY - wy))
    glow = np.exp(-(np.hypot(XX - wx, (YY - wy) * 0.9) / 22.0) ** 1.5)
    return rect.astype(np.float32), glow.astype(np.float32)


if __name__ == '__main__':
    import time
    t = time.time()
    face, meta = build_face()
    print('face', time.time() - t)
    mount, R = build_mountains(meta['sky'], meta['strands'], meta['bright'])
    print('mount', time.time() - t)
    rect, glow = window_mask()
    np.savez_compressed('work/scene.npz', face=face, mount=mount, rect=rect, glow=glow,
                        region=meta['region'])
    Image.fromarray((face * 255).astype(np.uint8)).save('work/face_tone.png')
    Image.fromarray((np.clip(np.maximum(mount, rect) + 0.15 * glow, 0, 1) * 255).astype(np.uint8)).save('work/mount_tone.png')
