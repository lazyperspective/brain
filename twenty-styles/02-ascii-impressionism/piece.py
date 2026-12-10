"""02 - ASCII impressionism: rainy boulevard at dusk, puddles that remember summer.

python3 piece.py still <frame> [out.png]   -> full-size still (+ underpainting in work/)
python3 piece.py anim                      -> out/clip.mp4 (frames piped to ffmpeg)
"""
import sys, time, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates, zoom
import scene as S

W, H = 1080, 1920
CW, CH = 8, 14
COLS, ROWS = W // CW, H // CH      # 135 x 137
PADT = (H - ROWS * CH) // 2
NF = 150
HERE = __file__.rsplit('/', 1)[0] if '/' in __file__ else '.'


# ================================================================= ground
def make_ground(t):
    if 'pud' not in G_CACHE:
        G_CACHE['pud'] = make_puddles()
    gm, xg, zg, pud = G_CACHE['pud']
    return make_ripples(t, gm, xg, zg, pud)


def make_puddles():
    v = S.V; u = S.U
    below = v < -1e-4
    tg = np.where(below, S.HC / np.maximum(-v, 1e-4), 1e4)
    xg = u * tg; zg = tg
    gm = below & (np.abs(xg) < S.FAC)

    # ---- puddles (world space) -------------------------------------------------
    n1 = S.fbm(xg * 0.8, zg * 0.8, 3, seed=401)
    main = ((xg + 0.5) / 1.8) ** 2 + ((zg - 7.4) / 2.3) ** 2 + 1.0 * (n1 - 0.5)
    pud = S.smoothstep(1.02, 0.94, main) * (zg > 2.0)
    n2 = S.fbm(xg / 1.2 + 7, zg / 2.4, 4, seed=402)
    side = S.smoothstep(0.69, 0.71, n2) * (zg > 6.5) * (zg < 60) * (np.abs(xg) < 8.6)
    # keep the lamp's reflection column mostly on bare wet asphalt
    lampcol = np.exp(-((xg - 1.3 * zg / 15.5) / 0.45) ** 2) * (zg < 15)
    side = side * (1 - lampcol)
    pud = np.maximum(pud, side)
    pud = np.where(gm, pud, 0)
    return gm, xg, zg, pud


def make_ripples(t, gm, xg, zg, pud):
    # ---- ripples: periodic wave field (integer cycles per loop) -----------------
    gx = np.zeros_like(xg); gz = np.zeros_like(xg)
    rng = np.random.default_rng(7)
    for i in range(7):
        th = rng.uniform(0, 2 * np.pi); k = rng.uniform(6, 16); m = rng.integers(1, 4) * rng.choice([-1, 1])
        ph = rng.uniform(0, 6.28); A = 1.0 / k
        arg = k * (xg * np.cos(th) + zg * np.sin(th)) - 2 * np.pi * m * t / S.T + ph
        c = np.cos(arg) * A * k
        gx += c * np.cos(th); gz += c * np.sin(th)
    # raindrop rings (periodic)
    rings = np.zeros_like(xg)
    rng = np.random.default_rng(8)
    for i in range(140):
        x0 = rng.uniform(-6, 6); z0 = np.exp(rng.uniform(np.log(2.4), np.log(30)))
        per = S.T / rng.integers(2, 6); ph = rng.uniform(0, 1)
        age = ((t / per + ph) % 1.0) * per
        if age > 0.9:
            continue
        r_ = 0.05 + 0.55 * age
        rad = r_ + 0.15
        # pixel window
        sx = S.CX + S.F * x0 / z0; sy = S.CY + S.F * S.HC / z0
        wx = S.F * rad / z0 + 3; wy = S.F * S.HC / z0 - S.F * S.HC / (z0 + rad) + 3
        i0, i1 = int(max(sx - wx, 0)), int(min(sx + wx + 1, S.SW))
        j0, j1 = int(max(sy - wy * 1.2, 0)), int(min(sy + wy * 1.5 + 1, S.SH))
        if i1 <= i0 or j1 <= j0:
            continue
        dxx = xg[j0:j1, i0:i1] - x0; dzz = zg[j0:j1, i0:i1] - z0
        rr = np.sqrt(dxx ** 2 + dzz ** 2) + 1e-4
        amp = (1 - age / 0.9) ** 2
        wave = np.sin((rr - r_) * 45) * np.exp(-((rr - r_) / 0.05) ** 2) * amp
        gx[j0:j1, i0:i1] += wave * dxx / rr * 1.6
        gz[j0:j1, i0:i1] += wave * dzz / rr * 1.6
        rings[j0:j1, i0:i1] += np.abs(wave)
    return dict(gm=gm, xg=xg, zg=zg, pud=pud, gx=gx, gz=gz, rings=rings)


def S_lum(c):
    return 0.27 * c[..., 0] + 0.62 * c[..., 1] + 0.11 * c[..., 2]


def sample(img, yy, xx, order=1):
    return np.stack([map_coordinates(img[..., c], [yy, xx], order=order, mode='nearest') for c in range(3)], -1)


G_CACHE = {}


def ground_static(x, z, gm):
    street = np.abs(x) < S.CURB - 0.15
    curb = (np.abs(x) >= S.CURB - 0.15) & (np.abs(x) < S.CURB + 0.08)
    row = np.floor(z / 0.17)
    cx_ = x / 0.21 + 0.5 * (row % 2)
    pv_fx = (np.abs(x) - S.CURB) / 0.9; pv_fz = z / 0.9
    pj = np.minimum(np.abs(pv_fx - np.round(pv_fx)), np.abs(pv_fz - np.round(pv_fz)))
    joint = np.where(street, 0.0, S.smoothstep(0.03, 0.0, pj))
    mott = S.fbm(x * 1.5, z * 1.5, 3, seed=88)
    tone = S.hash2(np.floor(cx_).astype(np.int64), row.astype(np.int64), 5)
    alb = np.array([0.012, 0.015, 0.026], np.float32) * np.where(street, 0.8 + 0.4 * mott, 0.85 + 0.3 * tone)[:, None]
    alb = np.where(curb[:, None], np.array([0.035, 0.035, 0.045], np.float32), alb)
    E = S.lamp_light(x, np.zeros_like(x), z, 'up')
    direct = alb * (0.6 + 70 * E[:, None] * S.LAMP_COL)
    cosv = np.clip(-S.V[gm] / np.sqrt(1 + S.V[gm] ** 2), 0, 1)
    fres = 0.28 + 0.62 * (1 - cosv) ** 6
    fres = fres * (0.85 + 0.3 * mott) * np.where(street, 1.0, 1 - 0.3 * (1 - joint))
    glint = (S.fbm(x * 30, z * 30, 2, seed=5) > 0.8) * E * 6
    direct = direct + glint[:, None] * S.LAMP_COL * street[:, None]
    return direct, fres, street, E


def ground_painter(t, G, R, Rs):
    """returns a function that paints wet ground into the main canvas."""
    def pre(cv):
        gm = G['gm']; xg = G['xg']; zg = G['zg']; pud = G['pud']
        jj, ii = np.nonzero(gm)
        x = xg[gm]; z = zg[gm]; p = pud[gm]
        gx = G['gx'][gm]; gz = G['gz'][gm]
        persp = np.clip(6.0 / z, 0.15, 2.0)
        # ---- wet asphalt: glossy, anisotropic (long vertical streaks) -----------
        Rb = gaussian_filter(R, sigma=(7, 1.2, 0))
        Rh = np.maximum(R - 0.35, 0)
        Rstreak = gaussian_filter(Rh, sigma=(34, 1.6, 0)) * 1.6 + gaussian_filter(Rh, sigma=(12, 0.8, 0)) * 0.8
        yy = jj + gz * 3.5 * persp + gx * 1.5
        xx = ii + gx * 2.0 * persp
        refl_rough = sample(Rb, yy, xx) + sample(Rstreak, yy, xx)
        # ---- puddles: sharp mirror of a summer afternoon -----------------------
        yy2 = jj + gz * 1.3 * persp
        xx2 = ii + gx * 1.0 * persp
        refl_sum = sample(Rs['col'], yy2, xx2)
        lm = S_lum(refl_sum)[:, None]
        refl_sum = np.maximum(lm + (refl_sum - lm) * 1.5, 0)
        figR = map_coordinates(Rs['fig'], [yy2, xx2], order=1, mode='nearest')
        if 'static' not in G_CACHE:
            G_CACHE['static'] = ground_static(x, z, gm)
        direct, fres, street, E = G_CACHE['static']
        col = direct * (1 - fres[:, None] * 0.6) + refl_rough * fres[:, None]
        # puddle composite: a warm window into a sunny afternoon
        pc = refl_sum * 0.26 + G['rings'][gm][:, None] * 0.25
        rim = S.smoothstep(0.0, 0.25, p) * S.smoothstep(1.0, 0.6, p)
        col = col * (1 - p[:, None]) + pc * p[:, None] + rim[:, None] * np.array([0.25, 0.22, 0.18]) * 0.5
        col = S.fogmix(col, z[:, None], 'dusk')
        cv.col[gm] = col
        mats = np.where(p > 0.5, np.where(figR > 0.5, S.M_FIG, np.where(Rs['mat'][jj, ii] == S.M_FLOWER, S.M_FLOWER, S.M_PUDDLE)), S.M_GROUND)
        cv.mat[gm] = mats
        cv.pud = np.zeros((S.SH, S.SW), np.float32); cv.pud[gm] = p
    return pre


def render_scene(t):
    G = make_ground(t)
    rd = S.render_layer(-S.HC, -1, 'dusk', t)
    rs = S.render_layer(-S.HC, -1, 'summer', t)
    Rs = dict(col=rs.col, fig=rs.fig, mat=rs.mat)
    cv = S.render_layer(S.HC, 1, 'dusk', t, pre=ground_painter(t, G, rd.col, Rs))
    return cv, G


# ================================================================= glyphs
CHARS = " .,'`:;-_~^\"=+*!|/\\()[]<>ilI1rcvxostjnmuwaeAHMWN#@%&8BO0QDXK$"
FONT_R = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'


def build_atlas():
    ss = 4
    glyphs, names = [], []
    for fpath, tag in ((FONT_R, 'r'), (FONT_B, 'b')):
        font = ImageFont.truetype(fpath, 13 * ss)
        asc, desc = font.getmetrics()
        for ch in CHARS:
            if tag == 'b' and ch in " .,'`":
                continue
            im = Image.new('L', (CW * ss, CH * ss), 0)
            d = ImageDraw.Draw(im)
            adv = font.getlength(ch)
            d.text(((CW * ss - adv) / 2, (CH * ss - (asc + desc)) / 2 + 2), ch, font=font, fill=255)
            a = np.asarray(im, np.float32).reshape(CH, ss, CW, ss).mean((1, 3)) / 255.0
            glyphs.append(a); names.append(ch + tag)
    A = np.array(glyphs, np.float32)
    covg = A.mean((1, 2))
    # 3x4 descriptor (3 wide, 4 tall)
    desc = np.array([np.asarray(Image.fromarray(a, 'F').resize((3, 4), Image.BOX)) for a in A]).reshape(len(A), 12)
    return A, covg, desc, names


ATLAS, COV, DESC, NAMES = build_atlas()
NG = len(NAMES)


def allowed(chars, bold=True):
    m = np.zeros(NG, bool)
    for i, n in enumerate(NAMES):
        if n[0] in chars and (bold or n[1] == 'r'):
            m[i] = True
    m[NAMES.index(' r')] = True
    return m


MASKS = {
    S.M_SKY: allowed(" .'`,:;", bold=False),
    S.M_HALO: allowed(" .'`,:*+", bold=False),
    S.M_FAC: allowed(" .,:'=|!+[]#HIlnm1i"),
    S.M_EMIS: allowed(" .:+*#@%&8BMWHN0OQ$o"),
    S.M_GROUND: allowed(" .,:;'`|!il1I*#H"),
    S.M_PUDDLE: allowed(" .,:;+*xo%&@#80O="),
    S.M_FLOWER: allowed(" .:*o0O@%&8#+x"),
    S.M_UMB: allowed(" .'`^/\\()nmAMW#*"),
    S.M_FIG: allowed(" .'`^-_~/\\()nmAMW#*@%&8"),
    S.M_BODY: allowed(" .:|!lI[]#HMA"),
    S.M_POST: allowed(" .:|!lI#H"),
    S.M_LAMP: allowed(" *+o0O@#%&8$Q"),
}
SHAPEW = np.array([0.15, 0.8, 0.6, 0.8, 0.35, 0.8, 1.0, 1.0, 1.0, 1.0, 0.9, 0.1], np.float32)
NOISEW = np.array([0.4, 0.15, 0.15, 0.25, 0.6, 0.15, 0.1, 0.15, 0.15, 0.15, 0.2, 0.4], np.float32)
JIT = np.array([1, 1, 1, 1, 0.3, 1, 0.5, 1, 1, 1, 0.5, 1], np.float32)
MASKARR = np.stack([MASKS.get(i, np.ones(NG, bool)) for i in range(12)])

RNG = np.random.default_rng(1234)
CELL_NOISE = RNG.random((ROWS * COLS, NG)).astype(np.float32)
CELL_R1 = RNG.random((ROWS, COLS)).astype(np.float32)
CELL_R2 = RNG.random((ROWS, COLS)).astype(np.float32)
CELL_R3 = RNG.random((ROWS, COLS)).astype(np.float32)
CELL_R4 = RNG.random((ROWS, COLS)).astype(np.float32)


# ================================================================= colour helpers
def rgb2hsv(c):
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    mx = c.max(-1); mn = c.min(-1); d = mx - mn + 1e-8
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6.0
    s = np.where(mx > 1e-6, (mx - mn) / (mx + 1e-8), 0)
    return np.stack([h % 1.0, s, mx], -1)


def hsv2rgb(h):
    hh, s, v = h[..., 0] * 6, h[..., 1], h[..., 2]
    i = np.floor(hh) % 6; f = hh - np.floor(hh)
    p = v * (1 - s); q = v * (1 - s * f); t = v * (1 - s * (1 - f))
    r = np.choose(i.astype(int), [v, q, p, p, t, v])
    g = np.choose(i.astype(int), [t, v, v, q, p, p])
    b = np.choose(i.astype(int), [p, p, t, v, v, q])
    return np.stack([r, g, b], -1)


def tonemap(c, exp=1.0):
    x = c * exp
    return 1 - np.exp(-x)


def box_down(img, w, h):
    out = []
    for c in range(img.shape[-1]):
        out.append(np.asarray(Image.fromarray(np.ascontiguousarray(img[..., c]).astype(np.float32), 'F').resize((w, h), Image.BOX)))
    return np.stack(out, -1)


# ================================================================= ascii
EXPO = 1.8
CMAX = 0.40


def lum(c):
    return 0.27 * c[..., 0] + 0.62 * c[..., 1] + 0.11 * c[..., 2]


def to_ascii(cv, t, fi):
    C = cv.col
    Ccell = box_down(C, COLS, ROWS)                  # linear HDR per cell
    Tl = tonemap(Ccell, EXPO)                        # linear display 0..1
    Y = lum(Tl).reshape(-1)
    Lsc = tonemap(lum(C), EXPO)
    P = box_down(Lsc[..., None], COLS * 3, ROWS * 4)[..., 0]
    P = P.reshape(ROWS, 4, COLS, 3).transpose(0, 2, 1, 3).reshape(ROWS * COLS, 12)
    yc = ((np.arange(ROWS) + 0.5) * S.SH / ROWS).astype(int)
    xc = ((np.arange(COLS) + 0.5) * S.SW / COLS).astype(int)
    mat = cv.mat[yc][:, xc]
    hal = box_down(cv.halo[..., None], COLS, ROWS)[..., 0]
    base = lum(Ccell) - hal * 0.6
    mat = np.where((hal > 1.2 * np.maximum(base, 0)) & (mat != S.M_LAMP) & (mat != S.M_FIG), S.M_HALO, mat).reshape(-1)
    ct = CMAX * np.clip(Y / 0.7, 0, 1) ** 0.9
    # sparse haze is dithered: below C0 a cell holds either nothing or a light mark
    C0 = 0.055
    ct0 = ct.copy()
    dith = CELL_R4.reshape(-1)
    low = ct < C0
    keep = dith < (ct / C0) ** 2.2
    ct = np.where(low, np.where(keep, C0 * (0.7 + 0.5 * CELL_R2.reshape(-1)), 0), ct)
    ish = mat == S.M_HALO
    hk = CELL_R4.reshape(-1) < np.clip(Y * 1.6, 0, 0.6) ** 1.6
    ct = np.where(ish, np.where(hk, np.clip(ct, 0.03, 0.12), 0), ct)
    Prel = P / (P.mean(1, keepdims=True) + 1e-4) * ct[:, None]
    dist = ((Prel[:, None, :] - DESC[None]) ** 2).mean(-1) * SHAPEW[mat][:, None] + 3.0 * (COV[None] - ct[:, None]) ** 2
    dist = dist / (ct[:, None] + 0.03) ** 2 + NOISEW[mat][:, None] * CELL_NOISE
    dist[~MASKARR[mat]] = 1e9
    gi = dist.argmin(1)
    cov = np.maximum(COV[gi], 0.015)
    b = np.clip(0.42 * np.maximum(Y, 0.0) / cov, 0, 1.0)
    b = np.where(low & keep, np.clip(0.42 * Y / np.maximum(ct0, 1e-3), 0, 1), b)
    b = np.where(gi == 0, 0, b)
    # ---- impressionist broken colour ------------------------------------------
    Cn = Ccell / (Ccell.max(-1, keepdims=True) + 1e-6)
    hsv = rgb2hsv(np.clip(Cn, 0, 1) ** (1 / 1.6)).reshape(-1, 3)
    r1 = CELL_R1.reshape(-1); r2 = CELL_R2.reshape(-1); r3 = CELL_R3.reshape(-1)
    s = np.clip(hsv[:, 1] * np.where(mat == S.M_PUDDLE, 1.25, 1.15) + 0.03, 0, 1)
    jit = JIT[mat]
    h = hsv[:, 0] + (r1 - 0.5) * 0.07 * jit
    b = b * (0.82 + 0.36 * r2)
    warm = (np.abs(((h - 0.07 + 0.5) % 1.0) - 0.5) < 0.10) & (s > 0.3)
    cool = (np.abs(((h - 0.62 + 0.5) % 1.0) - 0.5) < 0.13) & (s > 0.2)
    flip = r3 < 0.08 * jit
    h = np.where(flip & warm, 0.63 + 0.08 * r1, h)
    s = np.where(flip & warm, s * 0.8, s)
    b = np.where(flip & warm, b * 0.8, b)
    h = np.where(flip & cool & (Y > 0.02), 0.06 + 0.05 * r1, h)
    c = hsv2rgb(np.stack([h % 1.0, s, np.ones_like(s)], -1)) ** 2.2
    c = c / (lum(c)[:, None] + 1e-4)
    gcol = c * b[:, None]
    m = gcol.max(1, keepdims=True)
    gcol = gcol / np.maximum(m, 1.0)
    return gi.reshape(ROWS, COLS), gcol.reshape(ROWS, COLS, 3).astype(np.float32), Tl


def compose(gi, gcol):
    A = ATLAS[gi]                                   # R,C,16,9
    img = A[..., None] * gcol[:, :, None, None, :]
    img = img.transpose(0, 2, 1, 3, 4).reshape(ROWS * CH, COLS * CW, 3)
    out = np.zeros((H, W, 3), np.float32)
    out[PADT:PADT + ROWS * CH, :COLS * CW] = img
    return out


# ================================================================= rain & drips
RAIN = None


def init_rain():
    rng = np.random.default_rng(42)
    drops = []
    for layer, (n, spd, ln, br) in enumerate([(520, 1, 4, 0.45), (260, 2, 6, 0.7), (70, 3, 9, 1.0)]):
        for i in range(n):
            drops.append((rng.uniform(-60, W + 20), rng.uniform(0, 2200), spd, ln, br, rng.uniform(0.6, 1.0)))
    return drops


def rain_layer(img, t, light):
    """streams of characters falling; brightness from the local light field."""
    global RAIN
    if RAIN is None:
        RAIN = init_rain()
    wrap = 2200.0
    slant = 0.13
    idx_bar = [NAMES.index(c) for c in ('|r', '!r', ':r', "'r", '.r')]
    idx_bold = NAMES.index('|b')
    Hh, Ww = light.shape[:2]
    for (x0, y0, spd, ln, br, rnd) in RAIN:
        y = (y0 + spd * wrap * t / S.T) % wrap - 200
        x = x0 + slant * y
        for k in range(ln):
            yy = y - k * CH * 0.8
            xx = x - slant * k * CH * 0.8
            if yy < -CH or yy > H or xx < -CW or xx > W:
                continue
            if k == 0:
                g = idx_bold if spd == 3 else idx_bar[0]
            else:
                g = idx_bar[min(k, 4)] if k < ln - 1 else idx_bar[4]
            fade = (1 - k / ln) ** 1.3
            ly = int(np.clip(yy / H * Hh, 0, Hh - 1)); lx = int(np.clip(xx / W * Ww, 0, Ww - 1))
            c = light[ly, lx] ** 1.5 * br * rnd * fade * 1.4
            stamp(img, g, int(xx), int(yy), c)


def stamp(img, g, x, y, c):
    a = ATLAS[g]
    y0, x0 = max(y, 0), max(x, 0)
    y1, x1 = min(y + CH, H), min(x + CW, W)
    if y1 <= y0 or x1 <= x0:
        return
    sub = a[y0 - y:y1 - y, x0 - x:x1 - x]
    img[y0:y1, x0:x1] += sub[..., None] * c


def drips(img, t, light):
    """water dripping from the rim of the red umbrella."""
    rng = np.random.default_rng(77)
    fig = S.FIGURE
    for i in range(7):
        lx = rng.uniform(-0.95, 0.95) * fig['R']
        rim_y = fig['hu'] - 0.03 * 0 + 0.0
        per = S.T / rng.integers(3, 7)
        age = ((t / per + rng.uniform()) % 1.0) * per
        hgt = rim_y - 0.5 * 9.8 * age ** 2
        if hgt < 0:
            continue
        z = fig['z']; x = fig['x'] + lx - fig['tilt'] * 0.0
        sx = (S.CX + S.F * x / z) * 2; sy = (S.CY - S.F * (hgt - S.HC) / z) * 2
        c = np.array([1.0, 0.55, 0.35], np.float32) * 0.9
        stamp(img, NAMES.index("'r" if age > 0.1 else '.r'), int(sx - CW / 2), int(sy - CH / 2), c)


# ================================================================= frame
def bloom(lin):
    sm = lin.reshape(H // 4, 4, W // 4, 4, 3).mean((1, 3))
    hi = np.maximum(sm - 0.16, 0)
    b1 = gaussian_filter(hi, (1.5, 1.5, 0)); b2 = gaussian_filter(hi, (6, 6, 0)); b3 = gaussian_filter(hi, (24, 24, 0))
    b = 0.30 * b1 + 0.28 * b2 + 0.05 * b3
    return zoom(b, (H / sm.shape[0], W / sm.shape[1], 1), order=1)


YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
VIG = (1 - 0.30 * (((XX - W / 2) / (W * 0.75)) ** 2 + ((YY - H * 0.55) / (H * 0.7)) ** 2))[..., None]


def frame(fi, save_under=None):
    t = fi / NF * S.T
    cv, G = render_scene(t)
    gi, gcol, Tl = to_ascii(cv, t, fi)
    img = compose(gi, gcol)
    # light field for rain: blurred scene light
    Cd = tonemap(cv.col, EXPO)
    light = gaussian_filter(Cd, (5, 5, 0)) * 1.6 + np.array([0.01, 0.015, 0.03], np.float32)
    light = np.clip(light, 0, 1)
    rain_layer(img, t, light)
    drips(img, t, light)
    lin = img + bloom(img)
    under = gaussian_filter(np.maximum(zoom(Cd, (0.25, 0.25, 1), order=1) - 0.2, 0), (5, 5, 0))
    lin = lin + 0.03 * zoom(under, (H / under.shape[0], W / under.shape[1], 1), order=1)
    lin = (lin + np.array([0.0006, 0.0009, 0.0025], np.float32)) * VIG
    out = np.clip((1 - np.exp(-1.7 * lin)) / (1 - np.exp(-1.7)), 0, 1) ** (1 / 2.2)
    out8 = (out * 255 + 0.5).astype(np.uint8)
    if save_under:
        Image.fromarray((np.clip(tonemap(cv.col, EXPO), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)).save(save_under)
    return out8


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        fi = int(sys.argv[2]); out = sys.argv[3] if len(sys.argv) > 3 else f'{HERE}/work/still_{fi:03d}.png'
        t0 = time.time()
        im = frame(fi, save_under=f'{HERE}/work/under_{fi:03d}.png')
        Image.fromarray(im).save(out)
        print('frame', fi, 'time', round(time.time() - t0, 2))
    elif mode == 'anim':
        t0 = time.time()
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', '30', '-i', '-',
                              '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an',
                              '-threads', '1', f'{HERE}/out/clip.mp4'], stdin=subprocess.PIPE)
        for fi in range(NF):
            im = frame(fi)
            p.stdin.write(im.tobytes())
            if fi % 10 == 0:
                print('frame', fi, round(time.time() - t0, 1), flush=True)
        p.stdin.close(); p.wait()
        print('total', round(time.time() - t0, 1))
