"""Frame renderer: composite cached bust + live snakes, shade, dither, HUD."""
import os, sys, math, time
import numpy as np
from numba import njit
from scipy import ndimage as ndi
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bust, snakes, cache, hud

W, H = 1080, 1350
NF = 240
CELL = 4
GW, GH = W // CELL, (H + CELL - 1) // CELL      # 270 x 338
TAU = 2 * math.pi

# ---------------------------------------------------------------- palette
JADE = np.array([
    [0, 0, 0],
    [12, 66, 46],
    [28, 140, 94],
    [84, 220, 156],
    [214, 255, 236],
], float)
STONE = np.array([
    [0, 0, 0],
    [62, 64, 63],
    [118, 121, 119],
    [170, 173, 171],
    [226, 228, 227],
], float)
CRIMSON = np.array([
    [0, 0, 0],
    [96, 8, 20],
    [186, 18, 40],
    [240, 52, 70],
    [255, 170, 175],
], float)
NL = len(JADE) - 1

BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], float)
BAYER8 = np.zeros((8, 8))
for _y in range(8):
    for _x in range(8):
        BAYER8[_y, _x] = 4 * BAYER4[_y % 4, _x % 4] + [[0, 2], [3, 1]][_y // 4][_x // 4]
BAYER8 = (BAYER8 + 0.5) / 64.0


# ---------------------------------------------------------------- timeline
def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def bump(f, a, b):
    if f <= a or f >= b:
        return 0.0
    return math.sin(math.pi * (f - a) / (b - a)) ** 2


def eye_lift(f):
    """0 = lowered, 1 = looking at the viewer. Two small twitches, then the climax."""
    e = 0.2 * bump(f, 54, 76) + 0.35 * bump(f, 102, 126)
    if 150 <= f < 174:
        e = smooth((f - 150) / 24)
    elif 174 <= f < 200:
        e = 1.0
    elif 200 <= f < 228:
        e = 1.0 - smooth((f - 200) / 28)
    return e


def breath(f):
    """0..1 chest rise, two breaths per loop."""
    return 0.5 - 0.5 * math.cos(TAU * 2 * f / NF)


# ---------------------------------------------------------------- caches
_C = {}


def caches():
    if not _C:
        d = cache.OUT
        g = dict(np.load(f'{d}/bust.npz'))
        _C['bust'] = g
        _C['lm'] = np.load(f'{d}/lightmap.npy')
        _C['eyes'] = dict(np.load(f'{d}/eyes.npz'))
        yy, xx = np.mgrid[0:H, 0:W]
        _C['yy'], _C['xx'] = yy, xx
        _C['stars'] = make_stars()
        _C['shield'] = make_shield()
        _C['cracks'] = make_cracks()
    return _C


# ---------------------------------------------------------------- bust per frame
def bust_frame(f):
    C = caches()
    g = {k: v.copy() for k, v in C['bust'].items()}
    e = eye_lift(f)
    if e > 0:
        k = int(round(e * (cache.NEYE - 1)))
        x0, y0, x1, y1 = cache.EYE_BOX
        for key in g:
            g[key][y0:y1, x0:x1] = C['eyes'][key][k]
    # breathing: lift and widen the chest, fading out toward the neck
    b = breath(f)
    if b > 1e-3:
        yy, xx = C['yy'], C['xx']
        w = np.clip((yy - 800) / 260.0, 0, 1)
        w = w * w * (3 - 2 * w)
        sy = np.clip(np.round(yy + 6.0 * b * w), 0, H - 1).astype(np.int32)
        sx = np.clip(np.round(xx - (xx - 560) * 0.008 * b * w), 0, W - 1).astype(np.int32)
        for key in g:
            g[key] = g[key][sy, sx]
    return g


# ---------------------------------------------------------------- shadow map for snakes
@njit(fastmath=True)
def splat_ortho(C, R, lr, lu, lf, x0, y0, res, dist, out):
    hh, ww = out.shape
    for k in range(C.shape[0]):
        u = C[k, 0] * lr[0] + C[k, 1] * lr[1] + C[k, 2] * lr[2]
        v = C[k, 0] * lu[0] + C[k, 1] * lu[1] + C[k, 2] * lu[2]
        d = C[k, 0] * lf[0] + C[k, 1] * lf[1] + C[k, 2] * lf[2] + dist
        ci = (u - x0) / res - 0.5
        cj = (v - y0) / res - 0.5
        rp = R[k] / res
        for j in range(max(int(cj - rp), 0), min(int(cj + rp + 2), hh)):
            for i in range(max(int(ci - rp), 0), min(int(ci + rp + 2), ww)):
                q = 1.0 - ((i - ci) / rp) ** 2 - ((j - cj) / rp) ** 2
                if q > 0:
                    z = d - R[k] * math.sqrt(q)
                    if z < out[j, i]:
                        out[j, i] = z


def shadow_lookup(lm, P, bias):
    i, j, d = bust.to_light(P)
    hh, ww = lm.shape
    lit = np.zeros(P.shape[:-1])
    # 3x3 PCF
    for oy in (-1.5, 0, 1.5):
        for ox in (-1.5, 0, 1.5):
            ii = np.clip(np.round(i + ox).astype(np.int32), 0, ww - 1)
            jj = np.clip(np.round(j + oy).astype(np.int32), 0, hh - 1)
            lit += (lm[jj, ii] > d - bias)
    return lit / 9.0


# ---------------------------------------------------------------- shading
VIEW_FILL = np.array([0.75, -0.1, 0.65]); VIEW_FILL /= np.linalg.norm(VIEW_FILL)
RIM = np.array([0.8, 0.35, -0.5]); RIM /= np.linalg.norm(RIM)


def shade_frame(f, t):
    C = caches()
    g = bust_frame(f)
    geo = snakes.snake_geometry(t)
    s = snakes.raster_snakes(geo, 1.0)
    # snake light-map
    slm = np.full_like(C['lm'], 1e9)
    Cs = np.concatenate([q['P'] for q in geo])
    Rs = np.concatenate([q['r'] for q in geo])
    splat_ortho(Cs, Rs, bust.LR, bust.LU, bust.LF, bust.LM_X0, bust.LM_Y0, bust.LM_RES,
                bust.LM_DIST, slm)
    bt = np.where(g['m'] >= 0, g['t'], 1e9)
    front = s['z'] < bt
    hit = front | (g['m'] >= 0)
    N = np.where(front[..., None], s['n'], g['n'])
    P = np.where(front[..., None], s['p'], g['p'])
    Z = np.where(front, s['z'], bt)
    mat = np.where(front, 10 + s['u'], g['m'])     # 10 body, 12 head, 13 eye
    # shadows
    sh_b = g['sh'].astype(float)
    sh = np.ones((H, W))
    sl = shadow_lookup(slm, P, 0.02)
    sh_bust_on_snake = shadow_lookup(C['lm'], P, 0.02)
    sh = np.where(front, np.minimum(sl, sh_bust_on_snake), np.minimum(sh_b, sl))
    sh = ndi.gaussian_filter(sh, 1.2)
    # AO: cached SDF AO for bust, screen-space AO for everything
    zc = np.where(hit, Z, 9.0)
    zb = ndi.gaussian_filter(zc, 7)
    ssao = np.clip(1.0 - 6.0 * np.clip(zc - zb, 0, None), 0.25, 1.0)
    zb2 = ndi.gaussian_filter(zc, 2.5)
    ssao *= np.clip(1.0 - 10.0 * np.clip(zc - zb2, 0, None), 0.3, 1.0)
    ao = np.where(front, 1.0, g['ao']) * ssao
    # lighting
    ndl = np.clip((N @ bust.LIGHT) * 0.9 + 0.1, 0, 1)
    V = bust.CAM - P
    V /= np.linalg.norm(V, axis=-1, keepdims=True) + 1e-9
    ndv = np.clip((N * V).sum(-1), 0, 1)
    rim = np.clip(N @ RIM, 0, 1) * (1 - ndv) ** 1.5
    fill = np.clip(N @ VIEW_FILL, 0, 1)
    Hh = bust.LIGHT + V
    Hh /= np.linalg.norm(Hh, axis=-1, keepdims=True)
    spec = np.clip((N * Hh).sum(-1), 0, 1) ** 60
    alb = np.ones((H, W))
    # snake pattern: dorsal diamonds, pale belly
    th = s['th']
    uu = s['u']
    ph = (uu / 0.085) % 1.0
    dia = np.abs(th) / 0.8 + np.abs(ph - 0.5) * 2.0
    salb = np.where(dia < 0.8, 0.68, 1.0)
    salb = np.where(np.abs(th) > 2.2, 1.1, salb)
    alb = np.where(front & (uu < 2), salb, alb)
    alb = np.where(front & (uu >= 3), 0.25, alb)      # snake eyes: dark
    alb = np.where(~front & (g['m'] == 2), 0.80, alb)  # hair
    alb = np.where(~front & (g['m'] == 3), 0.97, alb)  # drapery
    # cavity / convexity from screen-space normal divergence (engraved creases)
    ns_x = ndi.gaussian_filter(N @ bust.CR, 1.6)
    ns_y = ndi.gaussian_filter(N @ bust.CU, 1.6)
    curv = np.gradient(ns_x, axis=1) - np.gradient(ns_y, axis=0)
    zjump = np.abs(ndi.gaussian_filter(zc, 1.5) - zc) > 0.01
    curv = np.where(zjump | ~hit, 0.0, curv)
    curv = np.where(front, 0.3 * curv, curv)
    cav = np.clip(1.0 + 9.0 * curv, 0.35, 1.2)
    L = alb * (0.01 + 0.62 * ndl * (0.1 + 0.9 * sh) + 0.16 * fill) * ao * cav
    L += 0.32 * rim * (0.4 + 0.6 * ao) + 0.10 * spec * sh
    # chiaroscuro: a soft spotlight centred on the face
    yy, xx = C['yy'], C['xx']
    spot = np.exp(-(((xx - 520) / 600.0) ** 2 + ((yy - 470) / 560.0) ** 2))
    L *= 0.22 + 0.85 * spot
    # when she looks up, the eyes light from within
    e = eye_lift(f)
    if e > 0.05:
        eyem = ~front & ((g['m'] == 1) | (g['m'] == 4))
        L = np.where(eyem, L + 0.3 * smooth(e) * (0.5 + 0.5 * ndv), L)
    L = np.where(hit, L, 0.0)
    # weathering cracks where her shoulder is flaking away
    crk = C['cracks']
    L = np.where(~front, L * crk, L)
    # engraved separation: pixels just behind a nearer silhouette go black
    zmin = ndi.minimum_filter(zc, size=7)
    gap = (zc - zmin) > 0.035
    L = np.where(gap, L * 0.08, L)
    # bust termination fades into the dark at the bottom
    yy = C['yy']
    L *= np.clip((1340 - yy) / 260.0, 0, 1) ** 1.3
    hit = hit.copy()
    flakes(L, hit, t)
    info = dict(geo=geo, front=front, mat=mat, hit=hit, Z=Z)
    return L, hit, info


def make_cracks():
    """voronoi-edge cracks around the eroding right shoulder (viewer left)."""
    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:H, 0:W]
    out = np.ones((H, W))
    cx, cy = 300, 905
    pts = np.stack([rng.normal(cx, 70, 60), rng.normal(cy, 45, 60)], 1)
    y0, y1, x0, x1 = 760, 1060, 120, 520
    sub_y, sub_x = yy[y0:y1, x0:x1], xx[y0:y1, x0:x1]
    d = np.sqrt((sub_x[..., None] - pts[:, 0]) ** 2 + (sub_y[..., None] - pts[:, 1]) ** 2)
    d.sort(axis=-1)
    edge = d[..., 1] - d[..., 0]
    wgt = np.exp(-(((sub_x - cx) / 110.0) ** 2 + ((sub_y - cy) / 70.0) ** 2))
    c = 1.0 - 0.85 * np.clip(1.0 - edge / 2.2, 0, 1) * (wgt > 0.25)
    # a few chipped-out pits
    pit = np.zeros_like(c)
    for k in range(9):
        px, py = rng.normal(cx - 10, 50), rng.normal(cy - 10, 30)
        pit = np.maximum(pit, np.exp(-(((sub_x - px) / 9.0) ** 2 + ((sub_y - py) / 6.0) ** 2)))
    c *= 1.0 - 0.8 * pit * (wgt > 0.2)
    out[y0:y1, x0:x1] = c
    return out


FLAKES = None


def make_flakes():
    rng = np.random.default_rng(23)
    n = 34
    return dict(
        ox=rng.normal(300, 40, n), oy=rng.normal(905, 22, n),
        vx=rng.uniform(-260, -40, n), vy=rng.uniform(-330, -120, n),
        cyc=rng.choice([1, 1, 2], n), ph=rng.uniform(0, 1, n),
        size=rng.uniform(4, 11, n), spin=rng.choice([-2, -1, 1, 2], n) * 1.0,
        sph=rng.uniform(0, TAU, n), asp=rng.uniform(0.4, 0.9, n),
        wob=rng.uniform(6, 22, n))


def flakes(L, hit, t):
    """stone flakes peel off the shoulder and drift up into the dark."""
    global FLAKES
    if FLAKES is None:
        FLAKES = make_flakes()
    F = FLAKES
    for i in range(len(F['ox'])):
        age = (t * F['cyc'][i] + F['ph'][i]) % 1.0
        # flakes only detach after a short hold on the surface
        if age < 0.12:
            continue
        a = (age - 0.12) / 0.88
        x = F['ox'][i] + F['vx'][i] * a + F['wob'][i] * math.sin(TAU * a * 1.5 + F['sph'][i])
        y = F['oy'][i] + F['vy'][i] * a - 60 * a * a
        rot = F['sph'][i] + F['spin'][i] * TAU * a
        s = F['size'][i] * (1 - 0.4 * a)
        br = (0.35 + 0.65 * abs(math.cos(rot * 1.3))) * (1 - a) ** 1.2 * 0.9
        c, sn = math.cos(rot), math.sin(rot)
        r = int(s + 2)
        xi, yi = int(x), int(y)
        if xi - r < 0 or yi - r < 0 or xi + r >= W or yi + r >= H:
            continue
        yy, xx = np.mgrid[yi - r:yi + r + 1, xi - r:xi + r + 1]
        u = (xx - x) * c + (yy - y) * sn
        v = -(xx - x) * sn + (yy - y) * c
        m = (np.abs(u) < s) & (np.abs(v) < s * F['asp'][i] * (0.6 + 0.4 * abs(math.sin(rot))))
        sl = L[yi - r:yi + r + 1, xi - r:xi + r + 1]
        sl[m] = np.maximum(sl[m], br * (0.75 + 0.25 * (u[m] / s)))
        hit[yi - r:yi + r + 1, xi - r:xi + r + 1] |= m


# ---------------------------------------------------------------- dither
def cell_mean(a, cell=CELL):
    hh = (a.shape[0] // cell) * cell
    ww = (a.shape[1] // cell) * cell
    return a[:hh, :ww].reshape(hh // cell, cell, ww // cell, cell).mean((1, 3))


def dither_levels(v, phase=0, bay=BAYER8, dens_full=0.55, bands=(0.2, 0.46, 0.8)):
    """density + colour-band dither (like an engraving made of light):
    tone below `dens_full` is carried by dot density, above it by dot colour."""
    gh, gw = v.shape
    thr = np.tile(bay, (gh // 8 + 1, gw // 8 + 1))[:gh, :gw]
    thr2 = np.tile(np.roll(np.roll(bay, 3, 0), 5, 1), (gh // 8 + 1, gw // 8 + 1))[:gh, :gw]
    lit = thr < np.clip(v / dens_full, 0, 1) ** 1.15
    # colour level with dithered transitions: 1 dark, 2 main, 3 bright, 4 pale
    edges = np.array((0.0,) + tuple(bands) + (1.0,))
    pos = np.interp(v, edges, np.arange(len(edges)) * 1.0)   # 0..4
    lev = np.floor(pos + (thr2 - 0.5) * 0.9 + 0.5).astype(np.int32)
    lev = np.clip(lev, 1, NL)
    lev[~lit] = 0
    return lev


def draw_dots(img, lev, pal, cell, ox=0, oy=0, sizes=(0, 3, 3, 3, 4), alpha=1.0, mask=None):
    """paint square dots for each cell (level>0) into img (float RGB)."""
    gh, gw = lev.shape
    for L in range(1, NL + 1):
        sz = sizes[L]
        m = lev == L
        if mask is not None:
            m &= mask
        if not m.any():
            continue
        js, is_ = np.nonzero(m)
        col = pal[L] if pal.ndim == 2 else None
        off = (cell - sz) // 2
        for dy in range(sz):
            for dx in range(sz):
                yy = js * cell + off + dy + oy
                xx = is_ * cell + off + dx + ox
                ok = (yy >= 0) & (yy < img.shape[0]) & (xx >= 0) & (xx < img.shape[1])
                if pal.ndim == 2:
                    img[yy[ok], xx[ok]] = img[yy[ok], xx[ok]] * (1 - alpha) + pal[L] * alpha
                else:
                    c = pal[js[ok], is_[ok], L]
                    img[yy[ok], xx[ok]] = img[yy[ok], xx[ok]] * (1 - alpha) + c * alpha


# ---------------------------------------------------------------- background
def make_stars():
    rng = np.random.default_rng(11)
    n = 900
    st = dict(x=rng.uniform(0, W, n), y=rng.uniform(0, H, n),
              b=rng.uniform(0.15, 0.8, n) ** 2, ph=rng.uniform(0, TAU, n),
              k=rng.integers(1, 4, n), depth=rng.uniform(0.2, 1.0, n))
    big = [(92, 214), (968, 150), (1010, 690), (70, 820), (885, 1190), (205, 1240), (760, 74)]
    st['big'] = big
    return st


def make_shield():
    """Perseus' polished shield: relief disc (height field) far behind her."""
    R = 500
    n = 2 * R
    yy, xx = np.mgrid[0:n, 0:n] - R + 0.5
    r = np.hypot(xx, yy) / R
    a = np.arctan2(yy, xx)
    h = np.zeros_like(r)
    h += np.where(r < 1.0, 0.0, -1)
    rim = np.exp(-((r - 0.965) / 0.022) ** 2) * 1.0
    rim2 = np.exp(-((r - 0.90) / 0.008) ** 2) * 0.4
    # band of running-wave ornament
    band = (r > 0.80) & (r < 0.885)
    wave = np.sin(a * 48 + 6 * np.sin((r - 0.8) / 0.085 * math.pi)) * 0.25 + 0.25
    inner = np.exp(-((r - 0.785) / 0.007) ** 2) * 0.35
    # radial flutes toward the boss
    flutes = np.where(r < 0.7, (0.5 + 0.5 * np.cos(a * 36)) * 0.12 * np.clip((0.7 - r) / 0.5, 0, 1), 0)
    boss = np.exp(-(r / 0.12) ** 2) * 1.2
    h = rim + rim2 + band * wave + inner + flutes + boss + (1 - r ** 2) * 0.4
    gy, gx = np.gradient(h * 60.0)
    nz = 1.0 / np.sqrt(gx ** 2 + gy ** 2 + 1)
    nx, ny = -gx * nz, gy * nz
    L = np.clip(nx * -0.6 + ny * 0.6 + nz * 0.55, 0, 1)
    rimlight = np.clip(nx * 0.7 + ny * 0.3, 0, 1) * 0.3
    val = (0.18 + 0.55 * L ** 2 + rimlight) * (r < 1.0)
    # polished field: darker centre (it is a mirror)
    val *= np.where(r < 0.78, 0.45 + 0.4 * r, 1.0)
    val = ndi.gaussian_filter(val, 2.0)
    alpha = np.clip((1.0 - r) * 120, 0, 1)
    return dict(val=val.astype(np.float32), alpha=alpha.astype(np.float32), R=R)


SHIELD_C = (540, 540)
SH_CELL = 6


def draw_background(img, f, t):
    C = caches()
    st = C['stars']
    px = 6 * math.sin(TAU * t)
    py = 3 * math.sin(TAU * t + 1.0)
    # stars (far plane)
    tw = 0.6 + 0.4 * np.sin(TAU * st['k'] * t + st['ph'])
    xs = (st['x'] + px * 0.4 * st['depth']) % W
    ys = (st['y'] + py * 0.4 * st['depth']) % H
    b = st['b'] * tw
    xi, yi = xs.astype(int), ys.astype(int)
    col = np.array([0.85, 0.95, 0.92])[None, :] * b[:, None] * 255
    img[yi, xi] = np.maximum(img[yi, xi], col)
    big = st['b'] > 0.45
    for dx, dy in ((1, 0), (0, 1), (1, 1)):
        yy, xx = np.clip(yi[big] + dy, 0, H - 1), np.clip(xi[big] + dx, 0, W - 1)
        img[yy, xx] = np.maximum(img[yy, xx], col[big] * 0.8)
    # shield (mid plane), coarse dither, parallax
    sh = C['shield']
    R = sh['R']
    cx = SHIELD_C[0] + px * 1.6
    cy = SHIELD_C[1] + py * 1.6
    gx0 = int((cx - R) // SH_CELL)
    gy0 = int((cy - R) // SH_CELL)
    # sample shield value per coarse cell
    gw = int(2 * R / SH_CELL) + 2
    jj, ii = np.mgrid[0:gw, 0:gw]
    sx = ((gx0 + ii + 0.5) * SH_CELL - (cx - R)).astype(int)
    sy = ((gy0 + jj + 0.5) * SH_CELL - (cy - R)).astype(int)
    ok = (sx >= 0) & (sx < 2 * R) & (sy >= 0) & (sy < 2 * R)
    v = np.zeros((gw, gw))
    v[ok] = sh['val'][sy[ok], sx[ok]] * sh['alpha'][sy[ok], sx[ok]]
    # gentle shimmer of the polished surface
    v *= 0.85 + 0.15 * np.sin(TAU * t + (ii + jj) * 0.05)
    lev = dither_levels(np.clip(v * 0.62, 0, 1), 0)
    lev = np.minimum(lev, 3)
    sub = np.zeros((gw * SH_CELL, gw * SH_CELL, 3))
    draw_dots(sub, lev, JADE * np.array([0.5, 0.56, 0.56]), SH_CELL, sizes=(0, 3, 4, 4, 5))
    X0, Y0 = gx0 * SH_CELL, gy0 * SH_CELL
    ys0, xs0 = max(Y0, 0), max(X0, 0)
    ys1, xs1 = min(Y0 + sub.shape[0], H), min(X0 + sub.shape[1], W)
    region = sub[ys0 - Y0:ys1 - Y0, xs0 - X0:xs1 - X0]
    img[ys0:ys1, xs0:xs1] = np.maximum(img[ys0:ys1, xs0:xs1], region)


def twinkle_stars(img, t):
    st = caches()['stars']
    for k, (x, y) in enumerate(st['big']):
        a = 0.5 + 0.5 * math.sin(TAU * t * (1 + k % 3) + k * 1.7)
        ln = int(4 + 9 * a)
        c = np.array([235, 255, 245]) * (0.55 + 0.45 * a)
        for d in range(-ln, ln + 1):
            fall = (1 - abs(d) / (ln + 1)) ** 2
            for (xx, yy) in ((x + d, y), (x, y + d)):
                if 0 <= xx < W and 0 <= yy < H:
                    img[yy, xx] = np.maximum(img[yy, xx], c * fall)
        img[y - 1:y + 2, x - 1:x + 2] = np.maximum(img[y - 1:y + 2, x - 1:x + 2], c)


# ---------------------------------------------------------------- figure
def figure_levels(L, hit, f, t):
    v = cell_mean(np.pad(L, ((0, GH * CELL - H), (0, 0))))
    cov = cell_mean(np.pad(hit.astype(float), ((0, GH * CELL - H), (0, 0))))
    v = np.clip(v, 0, 1)
    # tone curve: lift mids, keep blacks deep
    v = np.clip(v * 1.4, 0, 1)
    # subtle shimmer: periodic per-cell jitter around the thresholds
    jj, ii = np.mgrid[0:GH, 0:GW]
    ph = (ii * 12.9898 + jj * 78.233)
    ph = np.sin(ph) * 43758.5453
    ph = (ph - np.floor(ph)) * TAU
    v = v + 0.035 * np.sin(TAU * 3 * t + ph) * (cov > 0.2)
    lev = dither_levels(np.clip(v, 0, 1), 0)
    lev[cov < 0.25] = 0
    return lev, v, cov


def foreground_dust(img, t):
    """a few big, defocused motes very close to the lens (coarse 8px cells)."""
    rng = np.random.default_rng(3)
    for k in range(7):
        x0, y0 = rng.uniform(0, W), rng.uniform(0, H)
        cyc = 1
        x = (x0 + 140 * math.sin(TAU * (t * cyc) + k)) % W
        y = (y0 - H * ((t + k / 7.0) % 1.0)) % H
        rad = rng.uniform(10, 22)
        b = 0.25 + 0.2 * math.sin(TAU * t * 2 + k)
        gx0, gy0 = int((x - rad) // 8), int((y - rad) // 8)
        for gy in range(gy0, gy0 + int(2 * rad // 8) + 2):
            for gx in range(gx0, gx0 + int(2 * rad // 8) + 2):
                cx, cy = gx * 8 + 4, gy * 8 + 4
                d = math.hypot(cx - x, cy - y) / rad
                if d < 1 and BAYER4[gy % 4, gx % 4] / 16.0 < b * (1 - d * d):
                    if 0 <= cy - 3 and cy + 3 < img.shape[0] and 0 <= cx - 3 and cx + 3 < W:
                        img[cy - 3:cy + 3, cx - 3:cx + 3] = np.maximum(
                            img[cy - 3:cy + 3, cx - 3:cx + 3], JADE[2] * 0.55)


def inset_view(L, hit, iris, e, c, t):
    """zoom lens: re-dither the region around c at twice the resolution (2px source cells)."""
    half = hud.INS // 4                       # 43 px of source each side
    x = int(np.clip((int(c[0]) // 2) * 2, half, W - half))
    y = int(np.clip((int(c[1]) // 2) * 2, half, H - half))
    Lr = L[y - half:y + half, x - half:x + half]
    hr = hit[y - half:y + half, x - half:x + half].astype(float)
    v = cell_mean(Lr, 2)
    cov = cell_mean(hr, 2)
    v = np.clip(v * 1.4, 0, 1)
    jj, ii = np.mgrid[0:v.shape[0], 0:v.shape[1]]
    ph = np.sin(ii * 12.9898 + jj * 78.233) * 43758.5453
    ph = (ph - np.floor(ph)) * TAU
    v = v + 0.03 * np.sin(TAU * 3 * t + ph) * (cov > 0.2)
    lev = dither_levels(np.clip(v, 0, 1))
    lev[cov < 0.25] = 0
    out = np.zeros((v.shape[0] * 4, v.shape[1] * 4, 3))
    draw_dots(out, lev, JADE, 4)
    if e > 0.3:
        ir = cell_mean(iris[y - half:y + half, x - half:x + half].astype(float), 2) > 0.3
        m = ir & (lev > 0)
        draw_dots(out, np.where(m, np.clip(lev, 1, 3), 0), CRIMSON, 4, alpha=smooth((e - 0.3) / 0.5), mask=m)
    return out


def render_frame(f, with_hud=True, frozen=None):
    t = f / NF
    img = np.zeros((GH * CELL, W, 3))
    draw_background(img, f, t)
    L, hit, info = shade_frame(f, t)
    lev, v, cov = figure_levels(L, hit, f, t)
    occ = np.repeat(np.repeat(cov > 0.25, CELL, 0), CELL, 1)
    img[occ] = 0
    draw_dots(img, lev, JADE, CELL)
    # crimson irises when she looks up (the accent, used once)
    e = eye_lift(f)
    if e > 0.3:
        iris = (info['mat'] == 4) & ~info['front']
        frac = cell_mean(np.pad(iris.astype(float), ((0, GH * CELL - H), (0, 0))))
        glow = smooth((e - 0.3) / 0.5)
        core = frac > 0.25
        halo = ndi.binary_dilation(core, iterations=1) & ~core
        lv = np.where(core, np.clip(lev, 1, 3), 0).astype(np.int32)
        core &= lev > 0
        draw_dots(img, lv, CRIMSON, CELL, alpha=glow, mask=core)
        draw_dots(img, np.where(halo, 1, 0), CRIMSON, CELL, alpha=0.7 * glow, mask=halo & (lev < 3))
    twinkle_stars(img, t)
    foreground_dust(img, t)
    out = np.clip(img[:H], 0, 255).astype(np.uint8)
    info['eye'] = e
    info['heads'] = snakes.head_screen(info['geo'])
    vis = []
    for g, (hx, hy) in zip(info['geo'], info['heads']):
        xi, yi = int(np.clip(hx, 0, W - 1)), int(np.clip(hy, 0, H - 1))
        c = g['P'][-1] + g['f'] * 0.04 * g['sc']
        dz = np.linalg.norm(c - bust.CAM)
        vis.append(bool(abs(info['Z'][yi, xi] - dz) < 0.06 and 0 <= hy < H))
    info['vis'] = vis
    iris = (info['mat'] == 4) & ~info['front']
    info['inset'] = lambda c: inset_view(L, hit, iris, e, c, t)
    if with_hud:
        out = hud.draw_hud(out, f, info, frozen)
    return out, info


def frozen_insets():
    """capture each inset's view at its petrification frame, greyed to stone."""
    path = os.path.join(HERE, 'work', 'frozen.npz')
    if os.path.exists(path):
        return dict(np.load(path))
    res = {}
    for k, name in enumerate(hud.INSET_ORDER):
        f = hud.PETRIFY[k]
        im, info = render_frame(f, with_hud=False)
        tgt = hud.inset_target(name, info['heads'], f)
        res[name] = hud.to_stone(info['inset'](tgt), k)
    np.savez(path, **res)
    return res


if __name__ == '__main__':
    f = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    t0 = time.time()
    fr = frozen_insets()
    im, info = render_frame(f, True, fr)
    print('frame', f, time.time() - t0)
    Image.fromarray(im).save(sys.argv[2] if len(sys.argv) > 2 else f'work/f{f:03d}.png')
