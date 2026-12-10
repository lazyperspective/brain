"""Static layers of the note: paper, underprint, borders, microtext, lettering,
watermark, security thread, fold; plus precomputed fields for the animated
parts (storm hair, gears, iris, ship sprite)."""
import math
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw, ImageFont
from fields import *
import engrave_portrait as EP
import portrait as P

FONT_SERIF = '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf'
FONT_SERIF_B = '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf'
FONT_CAPS = '/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf'
FONT_SANS_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_MONO = '/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf'

# ---------------------------------------------------------------- layout
BORDER_L = (22, 152)          # left band x range
BORDER_B = (1770, 1898)       # bottom band y range
GEARS = [
    # A: a clockwork brooch at her throat, B meshing below-left; C/D top-left
    dict(name='A', cx=565.0, cy=1408.0, N=30, m=9.0, ink='burg', sym=6, spokes=6),
    dict(name='B', cx=0.0, cy=0.0, N=20, m=9.0, ink='teal', sym=4, spokes=4, mesh='A', ang=math.radians(143)),
    dict(name='C', cx=212.0, cy=242.0, N=30, m=8.0, ink='teal', sym=6, spokes=6),
    dict(name='D', cx=0.0, cy=0.0, N=20, m=8.0, ink='burg', sym=4, spokes=4, mesh='C', ang=math.radians(-30)),
]
WATERMARK = (258.0, 1030.0, 86.0, 132.0)   # cx, cy, rx, ry
THREAD_X = 1022.0
SHIP_START = (1170.0, 1838.0)
VORTS = [  # storm singularities: x, y, m (integer winding), b (spiral)
    (575.0, 800.0, 6, 0.95),     # source inside the face: hair combs back radially
    (905.0, 300.0, -1, 1.5),
    (655.0, 165.0, 1, -1.3),
    (1040.0, 800.0, -1, 1.1),
    (790.0, 545.0, 1, -0.6),
]
NECK_Y = lambda x: 1150.0 + 0.0007 * (x - 520.0) ** 2 - 0.13 * (x - 520.0)


def resolve_gears():
    by = {g['name']: g for g in GEARS}
    for g in GEARS:
        g['R'] = g['N'] * g['m'] / 2.0
    for g in GEARS:
        if 'mesh' in g:
            a = by[g['mesh']]
            d = a['R'] + g['R']
            g['cx'] = a['cx'] + d * math.cos(g['ang'])
            g['cy'] = a['cy'] + d * math.sin(g['ang'])
            # phase so that a's tooth meets g's gap at the contact direction
            a.setdefault('phase0', g['ang'])
            g['phase0'] = g['ang'] + math.pi - math.pi / g['N']
            g['ratio'] = -a['N'] / g['N'] * a.get('ratio', 1.0)
    for g in GEARS:
        g.setdefault('phase0', 0.0)
        g.setdefault('ratio', 1.0)
    return GEARS


resolve_gears()

WORDS = ['SOMNIVERA', 'ORELI', 'QUORVENTI', 'MAREL', 'VAUNTESSE', 'ILDRAVO', 'SEVRANNE',
         'TOLMÉ', 'ASTRAVEL', 'NUVO', 'KESSARIN', 'OMBRELO', 'DRAVENA', 'LUCETTE', 'XL']


def microtext_strip(length_px, height_px, seed, size=None, font=FONT_SANS_B, neg=False):
    """Render a line of invented microtext into a coverage strip (SS res)."""
    rng = np.random.default_rng(seed)
    words = []
    while len(' '.join(words)) * height_px * 0.75 < length_px * 1.3:
        words.append(rng.choice(WORDS))
    txt = ' · '.join(words)
    hs = int(height_px * SS)
    fs = size or int(hs * 1.18)
    f = ImageFont.truetype(font, fs)
    im = Image.new('L', (int(length_px * SS) + 40, hs + 8), 0)
    d = ImageDraw.Draw(im)
    d.text((0, (hs + 8) // 2), txt, fill=255, font=f, anchor='lm')
    a = np.asarray(im, dtype=F32)[4:4 + hs, :int(length_px * SS)] / 255.0
    return a


def text_mask(txt, font, size_px, box_w, box_h, anchor='mm', spacing=0):
    """text coverage, SS res, centred in box"""
    f = ImageFont.truetype(font, int(size_px * SS))
    im = Image.new('L', (int(box_w * SS), int(box_h * SS)), 0)
    d = ImageDraw.Draw(im)
    if spacing:
        # manual letter spacing
        widths = [d.textlength(c, font=f) for c in txt]
        total = sum(widths) + spacing * SS * (len(txt) - 1)
        x = (box_w * SS - total) / 2
        for c, w in zip(txt, widths):
            d.text((x, box_h * SS / 2), c, fill=255, font=f, anchor='lm')
            x += w + spacing * SS
    else:
        d.text((box_w * SS / 2, box_h * SS / 2), txt, fill=255, font=f, anchor=anchor)
    return np.asarray(im, dtype=F32) / 255.0


def engraved_letters(mask, angle_deg=0.0, spacing=3.2, width=1.3, outline=1.1):
    """Letters as an engraver cuts them: an outline plus parallel hatch fill."""
    hh, ww = mask.shape
    yy, xx = np.mgrid[0:hh, 0:ww].astype(F32) / SS
    a = math.radians(angle_deg)
    f = (yy * math.cos(a) - xx * math.sin(a)) / spacing
    hatch = np.clip((width * 0.5 - np.abs(f - np.rint(f)) * spacing) * SS + 0.5, 0, 1)
    m = ndi.gaussian_filter(mask, 0.6 * SS)
    inner = ndi.gaussian_filter((m > 0.5).astype(F32), 0.4 * SS)
    er = ndi.binary_erosion(m > 0.5, iterations=max(1, int(outline * SS)))
    edge = np.clip(inner - ndi.gaussian_filter(er.astype(F32), 0.4 * SS), 0, 1)
    return np.clip(over(edge, hatch * inner), 0, 1).astype(F32)


# ---------------------------------------------------------------- paper
def build_paper():
    rng = np.random.default_rng(3)
    shape = (HS, WS)
    # formation: cloudy fibre distribution
    form = gnoise_big(shape, 26 * SS, 4) * 0.6 + gnoise_big(shape, 7 * SS, 5) * 0.4
    hp = form * 0.35
    alb = 1.0 + form * 0.018
    # fibres: many thin curved strokes in height + slight albedo
    fib = Image.new('L', (WS, HS), 0)
    d = ImageDraw.Draw(fib)
    n = int(14000 * (SS ** 2) / 4)
    for i in range(n):
        x = rng.uniform(-50, WS + 50); y = rng.uniform(-50, HS + 50)
        L = rng.uniform(25, 160) * SS / 2
        a = rng.uniform(0, math.pi)
        c = rng.uniform(-0.04, 0.04)
        pts = []
        for s in np.linspace(0, 1, 7):
            aa = a + c * s * 12
            pts.append((x, y))
            x += math.cos(aa) * L / 6; y += math.sin(aa) * L / 6
        d.line(pts, fill=int(rng.uniform(40, 140)), width=max(1, int(rng.uniform(0.6, 1.4) * SS)))
    fib = np.asarray(fib, dtype=F32) / 255.0
    fib = ndi.gaussian_filter(fib, 0.5 * SS)
    hp += fib * 1.1
    alb *= 1.0 + fib * 0.025
    # coloured security fibres (red & blue), few
    col = np.zeros((HS, WS, 3), F32)
    cf = Image.new('L', (WS, HS), 0); dcf = ImageDraw.Draw(cf)
    cf2 = Image.new('L', (WS, HS), 0); dcf2 = ImageDraw.Draw(cf2)
    for i in range(70):
        dd = dcf if i % 2 == 0 else dcf2
        x = rng.uniform(0, WS); y = rng.uniform(0, HS)
        L = rng.uniform(40, 110) * SS
        a = rng.uniform(0, math.pi); c = rng.uniform(-0.08, 0.08)
        pts = []
        for s in range(9):
            aa = a + c * s
            pts.append((x, y)); x += math.cos(aa) * L / 8; y += math.sin(aa) * L / 8
        dd.line(pts, fill=int(rng.uniform(120, 230)), width=max(1, int(1.1 * SS)))
    red = ndi.gaussian_filter(np.asarray(cf, dtype=F32) / 255.0, 0.45 * SS)
    blue = ndi.gaussian_filter(np.asarray(cf2, dtype=F32) / 255.0, 0.45 * SS)
    hp += (red + blue) * 0.8
    return hp.astype(F32), alb.astype(F32), red.astype(F32), blue.astype(F32)


def build_watermark(spr):
    """multitone watermark: the ghost of the same three-master, plus a bright
    electrotype '40' below it (paper thickness; >0 thicker, <0 thinner)"""
    cx, cy, rx, ry = WATERMARK
    x0, x1, y0, y1 = clipbox(cx - rx - 20, cx + rx + 20, cy - ry - 20, cy + ry + 20)
    X, Y = grid(x0, x1, y0, y1)
    u = (X - cx) / rx; v = (Y - cy) / ry
    # ship tone from the sprite: blurred line density + filled silhouette
    sil = ndi.binary_fill_holes(ndi.binary_closing(ndi.gaussian_filter(spr, 3) > 0.05, iterations=8)).astype(F32)
    tone = ndi.gaussian_filter(spr, 7) * 1.5 + ndi.gaussian_filter(sil, 4) * 0.22
    sc = 0.17
    su = (X - cx) / sc + 500; sv = (Y - (cy + 10)) / sc + 640
    th = ndi.map_coordinates(tone.astype(F32), [sv, su], order=1, mode='constant', cval=0)
    th = np.clip(th, 0, 1.2)
    # electrotype numerals (thin paper -> bright when backlit)
    tm = text_mask('40', FONT_CAPS, 46, x1 - x0, y1 - y0)
    tm = np.roll(tm, int(96 * SS), axis=0)
    th -= ndi.gaussian_filter(tm, 0.6 * SS) * 0.9
    ov = smooth(1.05, 0.80, np.hypot(u, v))
    th = th * ov - ov * 0.06
    th = ndi.gaussian_filter(th, 0.9 * SS)
    clear = smooth(1.08, 0.95, np.hypot(u, v))
    return (x0, x1, y0, y1), th.astype(F32), clear.astype(F32)


# ---------------------------------------------------------------- underprint
def build_underprint():
    """offset-litho rainbow underprint: hair-fine pastel line patterns, flat"""
    cov_all = np.zeros((HS, WS), F32); s_all = np.zeros((HS, WS), F32)
    step = 160
    for y0 in range(0, H, step):
        y1 = min(H, y0 + step)
        a0, a1 = max(0, y0 - 2), min(H, y1 + 2)
        X, Y = grid(0, W, a0, a1)
        f = Y / 6.2 + 1.6 * np.sin(X / 41.0 + 1.3 * np.sin(Y / 97.0)) + 0.9 * np.sin(X / 13.0 + Y / 70.0)
        cov = line_cov(f, 0.75, gradmag(f), minsp=1.2)
        f2 = Y / 6.2 - 1.6 * np.sin(X / 41.0 + 1.3 * np.sin(Y / 97.0) + 1.7)
        cov = over(cov, line_cov(f2, 0.6, gradmag(f2), minsp=1.2) * 0.8)
        r = np.hypot(X - 560, Y - 900); t = np.arctan2(Y - 900, X - 560)
        m = smooth(720, 600, r) * smooth(80, 200, r)
        fr = r / 7.0 + 3.0 * np.cos(36 * t) * smooth(150, 600, r)
        fr2 = r / 7.0 - 3.0 * np.cos(36 * t) * smooth(150, 600, r)
        cov = over(cov, (line_cov(fr, 0.7, gradmag(fr)) + line_cov(fr2, 0.7, gradmag(fr2))).clip(0, 1) * m)
        sv = np.clip((X * 0.6 + (H - Y) * 0.35) / 1400.0, 0, 1)
        c0 = (y0 - a0) * SS; c1 = c0 + (y1 - y0) * SS
        cov_all[y0 * SS:y1 * SS] = cov[c0:c1]; s_all[y0 * SS:y1 * SS] = sv[c0:c1]
    return cov_all, s_all


# ---------------------------------------------------------------- borders
def band_braid(u, v, halfw, lam, s, A):
    """interlaced wave braid. u along band, v across (0 at centre)."""
    env = np.sqrt(np.clip(1 - (v / halfw) ** 2, 0, 1))
    cov = np.zeros_like(u)
    for sgn, ph in ((1, 0.0), (-1, 0.0)):
        f = v / s + sgn * A * np.sin(2 * np.pi * u / lam + ph) * env
        cov = over(cov, line_cov(f, 0.95, gradmag(f), minsp=1.3))
    return cov * (np.abs(v) < halfw)


def build_borders():
    teal = np.zeros((HS, WS), F32)
    burg = np.zeros((HS, WS), F32)
    # ---- left band
    x0, x1 = BORDER_L
    X, Y = grid(x0 - 4, x1 + 4, 0, BORDER_B[0] + 2)
    s = sl(x0 - 4, x1 + 4, 0, BORDER_B[0] + 2)
    rule = lambda c, w: np.clip((w * 0.5 - np.abs(X - c)) * SS + 0.5, 0, 1)
    c = over(rule(x0, 1.6), rule(x0 + 4, 0.8))
    c = over(c, rule(x1, 1.6)); c = over(c, rule(x1 - 4, 0.8))
    c = over(c, rule(x0 + 22, 0.8)); c = over(c, rule(x1 - 22, 0.8))
    mid = (x0 + x1) / 2
    c = over(c, band_braid(Y, X - mid, (x1 - x0) / 2 - 26, 46.0, 4.4, 1.7))
    teal[s] = over(teal[s], c)
    # microtext columns (vertical)
    for k, xc in enumerate((x0 + 13, x1 - 13)):
        L = BORDER_B[0]
        strip = microtext_strip(L, 9.0, 100 + k)  # (h, L*SS)
        strip = np.rot90(strip, 1 if k == 0 else -1)
        hh, ww = strip.shape
        xs = int((xc - 4.5) * SS)
        ys = 0
        teal[ys:ys + hh, xs:xs + ww] = over(teal[ys:ys + hh, xs:xs + ww], strip[:HS - ys, :])
    # ---- bottom band (the sea the ship sails on)
    y0, y1 = BORDER_B
    X, Y = grid(x0 - 4, W, y0 - 4, y1 + 4)
    s = sl(x0 - 4, W, y0 - 4, y1 + 4)
    ruley = lambda c, w: np.clip((w * 0.5 - np.abs(Y - c)) * SS + 0.5, 0, 1)
    c = over(ruley(y0, 1.6), ruley(y0 + 4, 0.8))
    c = over(c, ruley(y1, 1.6)); c = over(c, ruley(y1 - 4, 0.8))
    c = over(c, ruley(y0 + 22, 0.8)); c = over(c, ruley(y1 - 22, 0.8))
    c *= (X >= x0 - 0.5)
    midy = (y0 + y1) / 2
    br = band_braid(X, Y - midy, (y1 - y0) / 2 - 26, 46.0, 4.4, 1.7) * smooth(652, 660, X)
    br = over(br, np.clip((0.6 - np.abs(X - 648)) * SS + 0.5, 0, 1) * (np.abs(Y - midy) < (y1 - y0) / 2 - 22))
    c = over(c, br)
    teal[s] = over(teal[s], c)
    for k, yc in enumerate((y0 + 13, y1 - 13)):
        L = W - x1
        strip = microtext_strip(L, 9.0, 200 + k)
        hh, ww = strip.shape
        ys = int((yc - 4.5) * SS); xs = int(x1 * SS)
        ww = min(ww, WS - xs)
        teal[ys:ys + hh, xs:xs + ww] = over(teal[ys:ys + hh, xs:xs + ww], strip[:, :ww])
    # ---- corner rosette
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    X, Y = grid(x0, x1, y0, y1)
    s = sl(x0, x1, y0, y1)
    r = np.hypot(X - cx, Y - cy); t = np.arctan2(Y - cy, X - cx)
    cc = np.zeros_like(X)
    for sgn in (1, -1):
        f = r / 3.0 + sgn * 2.2 * np.cos(12 * t) * smooth(8, 40, r)
        cc = over(cc, line_cov(f, 0.9, gradmag(f)))
    cc *= smooth(60, 56, r)
    cc = over(cc, np.clip((1.0 - np.abs(r - 60)) * SS + 0.5, 0, 1))
    burg[s] = over(burg[s], cc)
    return teal, burg


def build_lettering():
    teal = np.zeros((HS, WS), F32); burg = np.zeros((HS, WS), F32)
    # country name, in the bottom frame band
    bx0, bx1, by0, by1 = 160, 644, 1793, 1876
    m = text_mask('SOMNIVERA', FONT_CAPS, 60, bx1 - bx0, by1 - by0, spacing=6)
    burg[sl(bx0, bx1, by0, by1)] = over(burg[sl(bx0, bx1, by0, by1)], engraved_letters(m, 0, 2.6, 1.1))
    # denomination, top right: big numerals
    bx0, bx1, by0, by1 = 780, 1080, 30, 250
    m = text_mask('40', FONT_CAPS, 215, bx1 - bx0, by1 - by0)
    burg[sl(bx0, bx1, by0, by1)] = over(burg[sl(bx0, bx1, by0, by1)], engraved_letters(m, -20, 3.0, 1.2, 1.4))
    # small denomination word in a cartouche, below numerals
    bx0, bx1, by0, by1 = 800, 1060, 246, 290
    m = text_mask('QUORVENTI ORELI', FONT_CAPS, 21, bx1 - bx0, by1 - by0, spacing=1)
    burg[sl(bx0, bx1, by0, by1)] = over(burg[sl(bx0, bx1, by0, by1)], np.clip(ndi.gaussian_filter(m, 0.3 * SS), 0, 1))
    return teal, burg


def build_serial():
    """letterpress serial number (red), returns coverage"""
    red = np.zeros((HS, WS), F32)
    # vertical, in the clear margin left of the portrait
    m = text_mask('ŠV 0471993', FONT_SANS_B, 29, 280, 44, spacing=3)
    m = np.rot90(m, 1)
    bx0, by0 = 178, 600
    hh, ww = m.shape
    red[by0 * SS:by0 * SS + hh, bx0 * SS:bx0 * SS + ww] = np.clip(ndi.gaussian_filter(m, 0.35 * SS) * 1.1, 0, 1)
    return red


def build_thread():
    """windowed security thread: returns mask of windows, thread band, local v"""
    x = THREAD_X; w = 15.0
    X, Y = grid(int(x - 20), int(x + 20), 0, H)
    band = smooth(w / 2 + 0.8, w / 2 - 0.8, np.abs(X - x))
    period, wl = 128.0, 66.0
    ph = (Y + 40) % period
    win = smooth(-1, 2, ph) * smooth(wl + 1, wl - 2, ph) * band
    return (int(x - 20), int(x + 20)), band.astype(F32), win.astype(F32), X, Y


def thread_text(X, Y):
    x = THREAD_X
    hh = int(H * SS); ww = int(40 * SS)
    strip = microtext_strip(H, 8.0, 77, font=FONT_SANS_B)
    strip = np.rot90(strip, -1)
    out = np.zeros((hh, ww), F32)
    xs = int((x - 4) * SS - (int(x) - 20) * SS)
    out[:, xs:xs + strip.shape[1]] = strip[:hh]
    return out


# ---------------------------------------------------------------- portrait & storm
def build_portrait():
    return EP.build()


def build_storm(por):
    """precompute the conformal 'storm' fields for the hair."""
    x0, x1, y0, y1 = 150, W, 0, 1300
    X, Y = grid(x0, x1, y0, y1)
    z = (X + 1j * (-Y)).astype(np.complex64)
    F = np.zeros_like(z); dF = np.zeros_like(z); Gl = np.zeros(X.shape, F32)
    for (cx, cy, m, b) in VORTS:
        zz = z - (cx - 1j * cy)
        c = m * (1 + 1j * b)
        F += c * np.log(zz)
        dF += c / zz
        Gl += m * np.log(np.abs(zz) + 1e-3)
    N = 62
    f0 = (N * F.imag / (2 * np.pi)).astype(F32)
    # d(Im F)/dx = Im F' ; d(Im F)/dy_screen = -Re F'
    fx = (N * dF.imag / (2 * np.pi)).astype(F32)
    fy = (-N * dF.real / (2 * np.pi)).astype(F32)
    g0 = (7.0 * Gl / (2 * np.pi)).astype(F32)
    gy, gx = np.gradient(g0)
    gx *= SS; gy *= SS
    # storm region: hair on head + cloud around
    hair = np.zeros(X.shape, F32); skin = np.zeros(X.shape, F32); hit = np.zeros(X.shape, F32)
    px0, px1, py0, py1 = por['box']
    ox0, ox1 = max(px0, x0), min(px1, x1); oy0, oy1 = max(py0, y0), min(py1, y1)
    dst = (slice((oy0 - y0) * SS, (oy1 - y0) * SS), slice((ox0 - x0) * SS, (ox1 - x0) * SS))
    src = (slice((oy0 - py0) * SS, (oy1 - py0) * SS), slice((ox0 - px0) * SS, (ox1 - px0) * SS))
    hair[dst] = por['hairm'][src]; skin[dst] = por['skin'][src]; hit[dst] = por['hit'][src]
    dif = np.zeros(X.shape, F32); dif[dst] = por['dif'][src]
    # cloud: blobs around vortices and behind the head
    cloud = np.zeros(X.shape, F32)
    for (cx, cy, rr, a) in ((905, 300, 330, 1.0), (480, 110, 260, 0.9), (1050, 760, 260, 0.9),
                            (760, 600, 260, 0.8), (700, 300, 300, 1.0), (330, 330, 150, 0.6),
                            (980, 1050, 200, 0.6), (600, 440, 250, 1.0)):
        cloud += a * np.exp(-(((X - cx) ** 2 + (Y - cy) ** 2) / rr ** 2) ** 1.5)
    cloud += gnoise_big(X.shape, 60 * SS, 31) * 0.18
    # hair volume: the scalp region grown outward a little (soft)
    hv = ndi.gaussian_filter(ndi.maximum_filter(hair, size=int(30 * SS)), 10 * SS)
    region = np.clip(smooth(0.35, 0.95, cloud) + hv * 1.3, 0, 1) * (1 - skin)
    region *= smooth(160, 200, X)
    # leave the denomination mostly clear, and stay above the shawl
    region *= 1 - 0.75 * smooth(30, 0, np.maximum(np.maximum(780 - X, X - 1080), np.maximum(40 - Y, Y - 300)))
    region *= smooth(NECK_Y(X) + 20, NECK_Y(X) - 60, Y)
    wcx, wcy, wrx, wry = WATERMARK
    region *= smooth(1.0, 1.15, np.hypot((X - wcx) / wrx, (Y - wcy) / wry))
    # storm eyes: tiny concentric engraved cores
    core = np.zeros(X.shape, F32)
    for (cx, cy, m, b) in VORTS[1:]:
        r = np.hypot(X - cx, Y - cy)
        region *= smooth(19, 25, r)
        fr = r / 2.8
        core = over(core, line_cov(fr, 0.85, gradmag(fr), minsp=1.0) * smooth(23, 20, r))
        core = over(core, np.clip((2.5 - r) * SS + 0.5, 0, 1))
    dens = np.clip(0.35 + 0.65 * smooth(0.3, 1.4, cloud), 0, 1)
    # hair volume shading on the head
    hd = np.clip(0.62 + 0.38 * (1 - np.clip(dif, 0, 1)), 0, 1)
    hw = np.clip(hv * 1.5, 0, 1)
    # a lighter halo just outside the coiffure so its silhouette reads
    halo = ndi.gaussian_filter(ndi.maximum_filter(hair, size=int(90 * SS)), 14 * SS)
    dens = dens * (1 - 0.6 * np.clip(halo - hw, 0, 1))
    dens = dens * (1 - hw) + hd * hw
    A = (0.08 + 0.32 * smooth(0.0, 1.0, (1 - hv) * cloud)).astype(F32)
    return dict(box=(x0, x1, y0, y1), f0=f0, fx=fx, fy=fy, g0=g0, gx=gx.astype(F32), gy=gy.astype(F32),
                region=region.astype(F32), dens=dens.astype(F32), A=A, core=core.astype(F32), hair=np.clip(hv * 1.4, 0, 1).astype(F32))


# ---------------------------------------------------------------- shawl (the sea)
def build_shawl():
    x0, x1, y0, y1 = 160, W, 1150, BORDER_B[0]
    X, Y = grid(x0, x1, y0, y1)
    yt = NECK_Y(X)
    v = Y - yt
    # drapery folds bending the lines
    fold = 10 * np.sin(2 * np.pi * X / 260 + 1.1 * np.sin(Y / 160.0)) * smooth(0, 220, v)
    s = 6.4
    fb = (v + fold) / s
    gyb, gxb = np.gradient(fb)
    lam = 88.0
    ph = 2 * np.pi * X / lam + v / 30.0 + 0.6 * np.sin(Y / 55.0)
    gyp, gxp = np.gradient(ph)
    shade = 0.5 + 0.5 * np.cos(2 * np.pi * X / 260 + 1.1 * np.sin(Y / 160.0) + 1.2)
    shade = np.clip(0.18 * shade + 0.55 * smooth(200, 0, v) + 0.22 + 0.2 * smooth(380, 560, v) + 0.25 * smooth(650, 1000, X), 0, 1)
    region = np.clip(v * SS + 0.5, 0, 1) * smooth(170, 260, X) * smooth(BORDER_B[0] - 2, BORDER_B[0] - 30, Y)
    taper = smooth(170, 330, X) * smooth(0, 14, v)
    # lace trim of little loops along the neckline
    xs = X / 19.0
    cxl = (np.floor(xs) + 0.5) * 19.0
    rr = np.hypot(X - cxl, (Y - (NECK_Y(cxl) - 3)) * 1.25)
    lace = np.clip((0.6 - np.abs(rr - 8.0)) * SS + 0.5, 0, 1) * (Y < NECK_Y(cxl) + 3)
    lace = over(lace, np.clip((0.7 - np.abs(v)) * SS + 0.5, 0, 1))
    lace *= smooth(175, 260, X)
    return dict(box=(x0, x1, y0, y1), fb=fb.astype(F32), fbx=(gxb * SS).astype(F32), fby=(gyb * SS).astype(F32),
                ph=ph.astype(F32), phx=(gxp * SS).astype(F32), phy=(gyp * SS).astype(F32),
                shade=shade.astype(F32), region=region.astype(F32), taper=taper.astype(F32), lace=lace.astype(F32))


# ---------------------------------------------------------------- gears
def gear_static(g):
    R = g['R']; ad = g['m'] * 1.1
    x0, x1, y0, y1 = clipbox(g['cx'] - R - ad - 4, g['cx'] + R + ad + 4, g['cy'] - R - ad - 4, g['cy'] + R + ad + 4)
    X, Y = grid(x0, x1, y0, y1)
    r = np.hypot(X - g['cx'], Y - g['cy']).astype(F32)
    t = np.arctan2(Y - g['cy'], X - g['cx']).astype(F32)
    return dict(box=(x0, x1, y0, y1), r=r, t=t)


def ship_sprite():
    """engraved three-master, drawn once at high resolution; coverage map.
    sprite space: 1000x1000, waterline at y=760, bow pointing left."""
    S = 1000
    k = 2  # extra supersampling of the sprite
    im = Image.new('L', (S * k, S * k), 0)
    d = ImageDraw.Draw(im)
    # hull outline polygon (bow left)
    hull = [(130, 690), (190, 760), (300, 800), (640, 805), (780, 780), (850, 700), (860, 640), (790, 660),
            (600, 690), (330, 690), (200, 670)]
    hullm = Image.new('L', (S * k, S * k), 0); dh = ImageDraw.Draw(hullm)
    dh.polygon([(x * k, y * k) for x, y in hull], fill=255)
    hullm = np.asarray(hullm, dtype=F32) / 255
    yy, xx = np.mgrid[0:S * k, 0:S * k].astype(F32) / k
    # hull hatching: curved lines following the planking
    fpl = (yy - 0.00025 * (xx - 520) ** 2) / 9.0
    hatch = np.clip((2.6 - np.abs(fpl - np.rint(fpl)) * 9.0) * k * 0.5, 0, 1)
    shade = np.clip((yy - 680) / 120, 0, 1)
    fx2 = (xx + yy * 0.6) / 10.0
    cross = np.clip(((1.0 + 3 * shade) - np.abs(fx2 - np.rint(fx2)) * 10.0) * k * 0.5, 0, 1) * (shade > 0.35)
    cov = hullm * np.clip(hatch + cross, 0, 1)
    # gunwale & keel lines
    d.line([(x * k, y * k) for x, y in hull] + [(hull[0][0] * k, hull[0][1] * k)], fill=255, width=4 * k)
    d.line([(200 * k, 700 * k), (790 * k, 690 * k)], fill=255, width=3 * k)
    # gun ports
    for i in range(7):
        x = 300 + i * 62
        d.rectangle([x * k, 720 * k, (x + 18) * k, 734 * k], fill=255)
    # masts
    masts = [(320, 240), (500, 150), (680, 250)]
    for mx, top in masts:
        d.line([(mx * k, 700 * k), (mx * k, top * k)], fill=255, width=5 * k)
    # bowsprit
    d.line([(150 * k, 680 * k), (30 * k, 600 * k)], fill=255, width=4 * k)
    sails = Image.new('L', (S * k, S * k), 0); ds = ImageDraw.Draw(sails)
    sail_list = []
    for mx, top in masts:
        h = 700 - top
        for j, (a, b, wd) in enumerate(((0.08, 0.34, 1.0), (0.38, 0.62, 0.92), (0.66, 0.86, 0.8))):
            ya = top + h * a; yb = top + h * b
            wa = 95 * wd; wb = 110 * wd
            if mx == 500:
                wa *= 1.15; wb *= 1.15
            pts = [(mx - wa, ya), (mx + wa, ya), (mx + wb + 12, (ya + yb) / 2), (mx + wb, yb), (mx - wb, yb), (mx - wb - 12, (ya + yb) / 2)]
            ds.polygon([(x * k, y * k) for x, y in pts], fill=255)
            sail_list.append((mx, ya, yb, wa, wb))
            d.line([((mx - wa - 6) * k, ya * k), ((mx + wa + 6) * k, ya * k)], fill=255, width=4 * k)
    # jib sails
    ds.polygon([(495 * k, 200 * k), (60 * k, 610 * k), (300 * k, 640 * k)], fill=255)
    ds.polygon([(315 * k, 300 * k), (150 * k, 650 * k), (305 * k, 660 * k)], fill=255)
    sails = np.asarray(sails, dtype=F32) / 255
    # sail shading: curved vertical lines, denser on the shadow (right) side of each sail
    fsv = (xx + 30 * np.sin(yy / 60.0)) / 7.0
    wsv = np.zeros_like(xx)
    for mx, ya, yb, wa, wb in sail_list:
        m = (yy >= ya) & (yy <= yb) & (np.abs(xx - mx) < wb + 14)
        loc = np.clip((xx - (mx - wb)) / (2 * wb), 0, 1)
        wsv = np.where(m, 0.6 + 2.6 * loc ** 1.6, wsv)
    wsv = np.where(wsv == 0, 1.4, wsv)
    sl_cov = np.clip((wsv * 0.5 - np.abs(fsv - np.rint(fsv)) * 7.0) * k, 0, 1)
    cov = np.maximum(cov, sails * sl_cov)
    # sail outlines
    so = sails - ndi.binary_erosion(sails > 0.5, iterations=3 * k)
    cov = np.maximum(cov, np.clip(so, 0, 1))
    # rigging lines
    for mx, top in masts:
        d.line([(mx * k, top * k), (140 * k, 690 * k)], fill=200, width=2 * k)
        d.line([(mx * k, top * k), (850 * k, 660 * k)], fill=200, width=2 * k)
    # pennants
    for mx, top in masts:
        d.polygon([(mx * k, top * k), ((mx + 70) * k, (top + 10) * k), (mx * k, (top + 20) * k)], fill=255)
    lines = np.asarray(im, dtype=F32) / 255
    cov = np.maximum(cov, lines)
    # sea under the ship: short engraved wave strokes
    sea = np.zeros_like(cov)
    fw = (yy - 8 * np.sin(xx / 30.0) - 3 * np.sin(xx / 11.0)) / 13.0
    wv = np.clip((2.2 - np.abs(fw - np.rint(fw)) * 13.0) * k * 0.5, 0, 1)
    seam = smooth(770, 790, yy) * smooth(920, 860, yy) * smooth(0, 120, xx) * smooth(S, S - 120, xx)
    brk = 0.5 + 0.5 * np.sin(xx / 23.0 + np.rint(fw) * 2.1)
    sea = wv * seam * (brk > 0.35)
    cov = np.maximum(cov * (1 - hullm * 0) , sea * (1 - hullm))
    cov = cov.reshape(S, k, S, k).mean(axis=(1, 3))
    return cov.astype(F32)


def build_all():
    st = {}
    st['paper_h'], st['paper_a'], st['fib_r'], st['fib_b'] = build_paper()
    st['ship'] = ship_sprite()
    st['wm_box'], st['wm'], st['wm_clear'] = build_watermark(st['ship'])
    st['under'], st['under_s'] = build_underprint()
    teal, burg = build_borders()
    t2, b2 = build_lettering()
    st['teal'] = over(teal, t2); st['burg'] = over(burg, b2)
    st['red'] = build_serial()
    tb, st['thr_band'], st['thr_win'], X, Y = build_thread()
    st['thr_box'] = tb
    st['thr_text'] = thread_text(X, Y)
    por = build_portrait()
    st['por'] = por
    st['storm'] = build_storm(por)
    st['shawl'] = build_shawl()
    st['gears'] = [gear_static(g) for g in GEARS]
    return st
