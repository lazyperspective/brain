"""Paint the interlaced-print source views for the lenticular postcard.

Three scene states (calm / erupting / flowers), each built from depth layers.
Each of the NV views is the composite of the layers shifted by their disparity,
so the card has both a flip (between states) and pop-out 3D depth (parallax).
Output: work/views.npy  uint8 [NV, H, W, 3]
"""
import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFont
import math, sys, os

H, W = 1500, 1000
PAD = 80
WP = W + 2 * PAD
SS = 2
NV = 15
ZONE = 5
HERE = os.path.dirname(os.path.abspath(__file__))

rng_master = np.random.default_rng(7)


# ---------------------------------------------------------------- noise utils
def vnoise(h, w, cy, cx, seed):
    r = np.random.default_rng(seed)
    gh, gw = int(h / cy) + 4, int(w / cx) + 4
    g = r.random((gh, gw)).astype(np.float32)
    z = ndimage.zoom(g, (cy, cx), order=3)
    return z[:h, :w]


def fbm(h, w, base, octaves, seed, aniso=1.0, gain=0.5):
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    c = base
    for o in range(octaves):
        if c < 1.5:
            break
        out += amp * vnoise(h, w, c, c * aniso, seed + o * 101)
        tot += amp
        amp *= gain
        c /= 2.0
    return out / tot


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def col(hexs):
    hexs = hexs.lstrip('#')
    return np.array([int(hexs[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def grad_v(stops, h, w):
    """vertical gradient from list of (pos 0..1, color)"""
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    out = np.zeros((h, w, 3), np.float32)
    ps = [p for p, _ in stops]
    for c in range(3):
        out[..., c] = np.interp(y, ps, [cc[c] for _, cc in stops])
    return out


YY, XX = np.mgrid[0:H, 0:WP].astype(np.float32)
XX -= PAD  # print x coords (0..W visible)


# ---------------------------------------------------------------- layers
class Layer:
    def __init__(self, disp):
        self.rgb = np.zeros((H, WP, 3), np.float32)
        self.a = np.zeros((H, WP), np.float32)
        self.disp = disp

    def paint(self, mask, color):
        mask = np.clip(mask, 0, 1)
        if mask.ndim == 2:
            m = mask[..., None]
        if np.ndim(color) == 1:
            color = np.asarray(color, np.float32)[None, None, :]
        self.rgb = self.rgb * (1 - m) + color * m
        self.a = self.a * (1 - mask) + mask

    def paint_rgba(self, rgba):
        """rgba: float [H,WP,4] straight alpha"""
        m = rgba[..., 3:4]
        self.rgb = self.rgb * (1 - m) + rgba[..., :3] * m
        self.a = self.a * (1 - rgba[..., 3]) + rgba[..., 3]


class Canvas:
    """supersampled PIL RGBA drawing canvas, mapped to layer coords"""

    def __init__(self, ss=SS):
        self.ss = ss
        self.img = Image.new('RGBA', (WP * ss, H * ss), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def P(self, x, y):
        return ((x + PAD) * self.ss, y * self.ss)

    def poly(self, pts, fill):
        self.d.polygon([self.P(x, y) for x, y in pts], fill=fill)

    def ellipse(self, cx, cy, rx, ry, fill):
        a = self.P(cx - rx, cy - ry)
        b = self.P(cx + rx, cy + ry)
        self.d.ellipse([a, b], fill=fill)

    def line(self, pts, fill, width):
        self.d.line([self.P(x, y) for x, y in pts], fill=fill, width=max(1, int(width * self.ss)), joint='curve')

    def rgba(self):
        a = np.asarray(self.img, dtype=np.float32) / 255.0
        ss = self.ss
        pm = a.copy()
        pm[..., :3] *= pm[..., 3:4]
        pm = pm.reshape(H, ss, WP, ss, 4).mean(axis=(1, 3))
        al = pm[..., 3:4]
        rgb = np.where(al > 1e-5, pm[..., :3] / np.maximum(al, 1e-5), 0)
        return np.concatenate([rgb, al], axis=-1).astype(np.float32)


def C8(c, a=1.0):
    return tuple(int(np.clip(v, 0, 1) * 255) for v in c) + (int(a * 255),)


# ---------------------------------------------------------------- scene geometry
SUMMIT_X, SUMMIT_Y = 585.0, 300.0
HORIZON = 820.0
CRATER_W = 70.0


def volcano_top(x):
    dx = np.abs(x - SUMMIT_X)
    # concave cone profile with a crater notch and shoulders
    y = SUMMIT_Y + 0.0022 * np.maximum(dx - CRATER_W * 0.5, 0) ** 1.62 * 1.0
    y = y + 0.33 * np.maximum(dx - CRATER_W * 0.5, 0)
    notch = np.exp(-((x - SUMMIT_X) / (CRATER_W * 0.32)) ** 2) * 12
    y = y + notch
    # left shoulder / secondary cone
    sh = np.exp(-((x - 250) / 70) ** 2) * -28
    return y + sh


def lava_paths(seed, n):
    """downhill wandering paths from the crater rim"""
    r = np.random.default_rng(seed)
    paths = []
    for i in range(n):
        side = -1 if i % 2 == 0 else 1
        x = SUMMIT_X + side * r.uniform(5, 30)
        y = SUMMIT_Y + 14
        dirx = side * r.uniform(0.25, 1.05)
        pts = [(x, y)]
        L = r.uniform(380, 560)
        for s in range(160):
            yt = float(volcano_top(np.array([x]))[0])
            if y < yt + 6:
                y = yt + 6
            dirx += r.normal(0, 0.10)
            dirx = np.clip(dirx, -1.4, 1.4)
            x += dirx * 3.2
            y += 3.2
            pts.append((x, y))
            if y > HORIZON + 8 or len(pts) * 3.2 > L:
                break
        paths.append(pts)
    return paths


def flower(cv, cx, cy, r, rot, pc, cc, npet=5, a=1.0, petal_len=1.0):
    # petals as rotated ellipse polygons
    for k in range(npet):
        ang = rot + 2 * math.pi * k / npet
        pts = []
        for t in np.linspace(0, 2 * math.pi, 14, endpoint=False):
            ex = math.cos(t) * r * 0.62 * petal_len + r * 0.55 * petal_len
            ey = math.sin(t) * r * 0.36
            px = cx + ex * math.cos(ang) - ey * math.sin(ang)
            py = cy + (ex * math.sin(ang) + ey * math.cos(ang)) * 0.85
            pts.append((px, py))
        cv.poly(pts, C8(pc, a))
    cv.ellipse(cx, cy, r * 0.26, r * 0.24, C8(cc, a))


FLOWER_PALETTE = [
    (col('ff3d8b'), col('ffe14a')),  # hot pink
    (col('ffffff'), col('ffc21a')),  # plumeria white/yellow
    (col('ff5a1f'), col('7a0010')),  # orange hibiscus
    (col('ffd21f'), col('e04a00')),  # yellow
    (col('c22bd6'), col('ffe14a')),  # magenta
    (col('ff8fc0'), col('ffffff')),  # pale pink
    (col('e8102e'), col('ffe14a')),  # red
]


def shade_jitter(c, r, amt=0.12):
    return np.clip(c * (1 + r.uniform(-amt, amt)) , 0, 1)


# ---------------------------------------------------------------- background layers
def sky_layer(state):
    L = Layer(-2.0)
    if state == 'calm':
        g = grad_v([(0, col('0b3f9e')), (0.25, col('1a6fd0')), (0.45, col('3aa5ea')), (0.55, col('8fd6f2'))], H, WP)
    elif state == 'erupt':
        g = grad_v([(0, col('1a0a2a')), (0.22, col('3a1030')), (0.40, col('a1281a')), (0.52, col('f06a12')), (0.56, col('ffb43a'))], H, WP)
    else:
        g = grad_v([(0, col('3c2fa8')), (0.2, col('8a4fd0')), (0.38, col('f07ab8')), (0.5, col('ffc0a0')), (0.56, col('fff0c0'))], H, WP)
    # airbrush mottling
    n = fbm(H, WP, 220, 5, 11)
    g *= (0.94 + 0.12 * n)[..., None]
    L.rgb[:] = g
    L.a[:] = 1

    # sun (calm/flower)
    if state != 'erupt':
        sx, sy = 170.0, 200.0 if state == 'calm' else 620.0
        d = np.hypot(XX - sx, YY - sy)
        glow = np.exp(-d / (110 if state == 'calm' else 160))
        sc = col('fffbe0') if state == 'calm' else col('ffe6a0')
        L.rgb = L.rgb + glow[..., None] * sc * 0.55
        disc = sstep(48, 44, d)
        L.rgb = L.rgb * (1 - disc[..., None]) + disc[..., None] * (col('fffff4') if state == 'calm' else col('fff2c8'))

    # clouds
    if state == 'calm':
        cl_col, cl_sh = col('ffffff'), col('8fb0d8')
    elif state == 'erupt':
        cl_col, cl_sh = col('ff9a50'), col('3a1428')
    else:
        cl_col, cl_sh = col('fff4f8'), col('c07ab8')
    n1 = fbm(H, WP, 120, 6, 31, aniso=2.6)
    n2 = fbm(H, WP, 40, 4, 37)
    band = np.exp(-((YY - 660) / 90) ** 2) * 0.9 + np.exp(-((YY - 150) / 70) ** 2) * 0.55 * sstep(400, 900, XX)
    dens = n1 * band + 0.1 * n2
    cm = sstep(0.36, 0.50, dens)
    shade = sstep(0.35, 0.75, dens + 0.15 * (n2 - 0.5)) * 0.8 + 0.2
    # flatten: darker bottoms
    yshade = np.clip(1.0 - (ndimage.uniform_filter(cm, 25) - cm) * 0, 0, 1)
    ccol = lerp(cl_sh[None, None, :], cl_col[None, None, :], (shade * yshade)[..., None])
    L.rgb = L.rgb * (1 - cm[..., None]) + ccol * cm[..., None]
    return L


def sea_layer(state):
    L = Layer(-0.6)
    y0 = HORIZON
    t = np.clip((YY - y0) / (H - y0), 0, 1)
    if state == 'calm':
        far, mid, near = col('0b3d8f'), col('0f73b8'), col('19c4c8')
        spark = col('ffffff')
    elif state == 'erupt':
        far, mid, near = col('3a0d22'), col('5a1630'), col('1a4a5a')
        spark = col('ffb040')
    else:
        far, mid, near = col('5a3bb0'), col('3a8fd0'), col('3ae0d0')
        spark = col('fff0f8')
    g = np.where((t < 0.35)[..., None], lerp(far, mid, (t / 0.35)[..., None]), lerp(mid, near, ((t - 0.35) / 0.65)[..., None]))
    streak = fbm(H, WP, 10, 3, 51, aniso=9) - 0.5
    g = g * (1 + streak[..., None] * 0.35 * (0.4 + t[..., None]))
    # sun / glow reflection column
    if state == 'calm':
        rx, rw = 200, 70
    elif state == 'erupt':
        rx, rw = SUMMIT_X, 140
    else:
        rx, rw = 170, 110
    sp = fbm(H, WP, 6, 2, 53, aniso=6)
    colr = np.exp(-((XX - rx) / (rw * (1 + 2.5 * t))) ** 2) * np.exp(-t * 2.5)
    spk = sstep(0.62, 0.8, sp) * colr
    g = g * (1 - spk[..., None]) + spark * spk[..., None]
    if state == 'erupt':
        g = g + np.exp(-((XX - SUMMIT_X) / 260) ** 2)[..., None] * np.exp(-t * 3)[..., None] * col('ff4010') * 0.5
    m = sstep(y0 - 0.5, y0 + 1.0, YY)
    L.paint(m, g)
    return L


def volcano_layer(state, paths):
    L = Layer(-0.9)
    yt = volcano_top(XX)
    inside = sstep(-1.0, 1.0, YY - yt) * sstep(HORIZON + 6, HORIZON - 2, YY)
    # radial gullies
    ang = np.arctan2(XX - SUMMIT_X, YY - SUMMIT_Y + 30)
    rad = np.hypot(XX - SUMMIT_X, YY - SUMMIT_Y + 30)
    gul = fbm(H, WP, 60, 4, 71)  # warp
    ridges = np.sin(ang * 46 + gul * 6 + np.sqrt(rad) * 0.25)
    ridges2 = np.sin(ang * 110 + gul * 9)
    rshade = 0.5 + 0.5 * (0.7 * ridges + 0.3 * ridges2)
    side = np.clip(0.5 - (XX - SUMMIT_X) / 700, 0, 1)  # lit from left
    # zones: rock near top, jungle lower
    veg_line = SUMMIT_Y + 170 + fbm(H, WP, 50, 4, 77) * 140 - 40
    veg = sstep(veg_line - 25, veg_line + 25, YY)
    n = fbm(H, WP, 12, 4, 79)
    if state == 'calm':
        rock_l, rock_d = col('b07a5a'), col('4a2a26')
        veg_l, veg_d = col('6fc23a'), col('0e4a22')
    elif state == 'erupt':
        rock_l, rock_d = col('6a2a22'), col('1a0a10')
        veg_l, veg_d = col('3a3a18'), col('0e100a')
    else:
        rock_l, rock_d = col('d08a90'), col('5a2a4a')
        veg_l, veg_d = col('8ae04a'), col('11552a')
    lit = np.clip(0.25 + 0.55 * side + 0.35 * (rshade - 0.5) * (0.6 + side), 0, 1)
    lit = lit * (0.85 + 0.3 * n)
    rock = lerp(rock_d, rock_l, lit[..., None])
    vegc = lerp(veg_d, veg_l, (lit * (0.75 + 0.5 * fbm(H, WP, 5, 3, 83)))[..., None])
    c = lerp(rock, vegc, veg[..., None])
    # atmospheric haze toward base / horizon
    haze = sstep(HORIZON - 260, HORIZON, YY) * 0.0
    # crater rim highlight
    if state == 'erupt':
        glow = np.exp(-np.hypot(XX - SUMMIT_X, (YY - SUMMIT_Y) * 1.6) / 60)
        c = c + glow[..., None] * col('ff6a10') * 0.9
    L.paint(inside, c)

    # left smaller island hill and coastline jungle band
    hill = HORIZON - 60 * np.exp(-((XX - 60) / 140) ** 2) - 18 * fbm(H, WP, 30, 3, 91)
    hm = sstep(-1, 1, YY - hill) * sstep(HORIZON + 4, HORIZON - 2, YY)
    hc = veg_d * 1.2 if state != 'erupt' else col('140e0c')
    L.paint(hm * (1 - inside), hc * (0.8 + 0.4 * fbm(H, WP, 6, 3, 93))[..., None])

    # lava / flower rivers
    if state == 'erupt':
        cv = Canvas()
        glow = Canvas()
        for p in paths:
            w0 = 5
            for i in range(len(p) - 1):
                w = w0 + i * 0.05
                glow.line([p[i], p[i + 1]], C8(col('ff5010'), 0.5), w * 4)
                cv.line([p[i], p[i + 1]], C8(col('ff8a1a')), w)
            for i in range(0, len(p) - 1, 1):
                cv.line([p[i], p[i + 1]], C8(col('fff08a')), max(1.2, 1.8 - i * 0.004))
        g = glow.rgba()
        g[..., 3] = ndimage.gaussian_filter(g[..., 3], 6) * 1.2
        L.paint_rgba(np.clip(g, 0, 1))
        L.paint_rgba(cv.rgba())
    elif state == 'flowers':
        rr = np.random.default_rng(5)
        cv = Canvas()
        # leafy green underlay along the river
        for p in paths:
            for i in range(len(p) - 1):
                cv.line([p[i], p[i + 1]], C8(col('1a6a2a')), 8 + i * 0.12)
        for p in paths:
            for i in range(0, len(p), 1):
                x, y = p[i]
                w = 4 + i * 0.07
                for k in range(2):
                    fx = x + rr.normal(0, w * 0.5)
                    fy = y + rr.normal(0, 2)
                    pc, cc = FLOWER_PALETTE[rr.integers(len(FLOWER_PALETTE))]
                    flower(cv, fx, fy, rr.uniform(3.0, 5.5) + i * 0.015, rr.uniform(0, 6.3), shade_jitter(pc, rr), cc)
        L.paint_rgba(cv.rgba())
    return L


def plume_layer(state):
    """ash plume (erupt) / blossom cloud (flowers) / steam wisp (calm)"""
    L = Layer(-1.3)
    rr = np.random.default_rng(21)
    if state == 'calm':
        n = fbm(H, WP, 40, 5, 23)
        cx = SUMMIT_X + (SUMMIT_Y - YY) * 0.55 + (n - 0.5) * 40
        wid = 10 + np.clip(SUMMIT_Y - YY, 0, None) * 0.25
        m = np.exp(-((XX - cx) / wid) ** 2) * sstep(SUMMIT_Y + 5, SUMMIT_Y - 20, YY) * sstep(SUMMIT_Y - 330, SUMMIT_Y - 120, YY)
        m = np.clip(m * (0.4 + 0.8 * n), 0, 0.85)
        L.paint(m, col('f4f8ff'))
        return L
    # billows: circles along a rising, widening column, mushrooming at top
    blobs = []
    for i in range(70):
        t = rr.uniform(0, 1) ** 0.8
        y = SUMMIT_Y - 10 - t * 300
        spread = 25 + t * 190 + (t > 0.75) * (t - 0.75) * 400
        x = SUMMIT_X + rr.normal(0, 0.45) * spread + t * 60
        r = 26 + t * 60 + rr.uniform(-8, 12)
        blobs.append((x, y, r))
    if state == 'erupt':
        field = np.zeros((H, WP), np.float32)
        lightf = np.zeros((H, WP), np.float32)
        for (x, y, r) in blobs:
            d = np.hypot(XX - x, YY - y) / r
            b = np.clip(1 - d, 0, 1)
            # shading: lit from below by lava, sphere-ish
            sh = np.clip(((YY - y) / r) * 0.6 + 0.4, 0, 1)
            newmax = b > field
            lightf = np.where(newmax, sh, lightf)
            field = np.maximum(field, b)
        n = fbm(H, WP, 18, 4, 27)
        m = sstep(0.02, 0.12, field + (n - 0.5) * 0.12)
        base = lerp(col('1a1214'), col('5a4a48'), (n * 0.7)[..., None])
        glowy = np.clip(lightf * sstep(SUMMIT_Y - 350, SUMMIT_Y, YY), 0, 1)
        c = base + glowy[..., None] * col('ff5a14') * 0.9
        c = c * (0.85 + 0.3 * fbm(H, WP, 6, 3, 29))[..., None]
        L.paint(m, c)
        # volcanic lightning
        cv = Canvas()
        x, y = SUMMIT_X - 40, SUMMIT_Y - 210
        pts = [(x, y)]
        for k in range(14):
            x += rr.normal(-4, 9)
            y += rr.uniform(8, 16)
            pts.append((x, y))
        cv.line(pts, C8(col('fff6ff')), 2.2)
        lg = cv.rgba()
        L.paint_rgba(lg)
        # fountain of lava bombs
        cv = Canvas()
        for k in range(260):
            v = rr.uniform(0.3, 1.0)
            a = rr.normal(0, 0.45)
            tt = rr.uniform(0, 1)
            px = SUMMIT_X + math.sin(a) * v * 160 * tt
            py = SUMMIT_Y + 8 - (math.cos(a) * v * 260 * tt - 150 * tt * tt)
            r0 = rr.uniform(1.0, 3.2)
            cv.line([(px, py), (px - math.sin(a) * 5, py + 6)], C8(col('ffd040') if rr.random() < 0.6 else col('ff7a1a')), r0)
        L.paint_rgba(cv.rgba())
    else:
        # blossom cloud: same silhouette, packed with flowers
        cv = Canvas()
        field = np.zeros((H, WP), np.float32)
        for (x, y, r) in blobs:
            d = np.hypot(XX - x, YY - y) / r
            field = np.maximum(field, np.clip(1 - d, 0, 1))
        n = fbm(H, WP, 18, 4, 27)
        m = sstep(0.04, 0.14, field + (n - 0.5) * 0.12)
        # pink airbrushed body underneath
        body = lerp(col('f2a0c8'), col('ffe8f2'), sstep(SUMMIT_Y, SUMMIT_Y - 350, YY)[..., None] * 0.6 + n[..., None] * 0.4)
        L.paint(m * 0.95, body)
        ys, xs = np.nonzero(m[::3, ::3] > 0.5)
        idx = rr.permutation(len(ys))[:2600]
        for i in idx:
            y, x = ys[i] * 3, xs[i] * 3 - PAD
            pc, cc = FLOWER_PALETTE[rr.integers(len(FLOWER_PALETTE))]
            if rr.random() < 0.45:
                pc, cc = FLOWER_PALETTE[1] if rr.random() < 0.5 else FLOWER_PALETTE[5]
            depthshade = 0.75 + 0.25 * (1 - (y - (SUMMIT_Y - 350)) / 400)
            flower(cv, x, y, rr.uniform(4, 9), rr.uniform(0, 6.3), shade_jitter(pc * depthshade, rr), cc)
        L.paint_rgba(cv.rgba())
        # fountain of blossoms
        cv = Canvas()
        for k in range(200):
            v = rr.uniform(0.3, 1.0)
            a = rr.normal(0, 0.45)
            tt = rr.uniform(0, 1)
            px = SUMMIT_X + math.sin(a) * v * 160 * tt
            py = SUMMIT_Y + 8 - (math.cos(a) * v * 260 * tt - 150 * tt * tt)
            pc, cc = FLOWER_PALETTE[rr.integers(len(FLOWER_PALETTE))]
            flower(cv, px, py, rr.uniform(3, 6), rr.uniform(0, 6.3), pc, cc)
        L.paint_rgba(cv.rgba())
    return L


def shore_layer(state, paths):
    """beach, lagoon foam, jungle shoreline, little hut + boat"""
    L = Layer(0.0)
    rr = np.random.default_rng(41)
    # beach crescent
    bt = 1135 + 40 * np.sin((XX + 60) / 1000 * 3.0) + 10 * fbm(H, WP, 20, 3, 43)
    beach = sstep(-1, 1.5, YY - bt)
    if state == 'erupt':
        sand_l, sand_d = col('7a3a2a'), col('2a1214')
    elif state == 'flowers':
        sand_l, sand_d = col('ffe0c8'), col('d0907a')
    else:
        sand_l, sand_d = col('fff0c0'), col('d8b070')
    sn = fbm(H, WP, 8, 3, 45)
    sc = lerp(sand_d, sand_l, (0.55 + 0.45 * sn - 0.3 * sstep(bt + 10, bt + 160, YY))[..., None])
    L.paint(beach, sc)
    # foam line
    foam = np.exp(-((YY - bt + 3) / 3.0) ** 2) * (0.5 + 0.5 * fbm(H, WP, 5, 2, 47, aniso=4))
    fc = col('ffffff') if state != 'erupt' else col('ffb070')
    L.paint(foam * 0.9, fc)
    foam2 = np.exp(-((YY - bt + 16 + 6 * np.sin(XX / 40)) / 2.0) ** 2) * sstep(0.5, 0.7, fbm(H, WP, 8, 2, 49, aniso=5))
    L.paint(foam2 * 0.7, fc)

    # floating petals on the lagoon where the flower rivers reach the sea
    if state == 'flowers':
        cv = Canvas()
        for p in paths:
            ex, ey = p[-1]
            for k in range(90):
                fx = ex + rr.normal(0, 60) + (k * 1.2)
                fy = ey + 6 + abs(rr.normal(0, 70)) * (0.6 + 0.4 * rr.random())
                if fy > 1140:
                    continue
                pc, cc = FLOWER_PALETTE[rr.integers(len(FLOWER_PALETTE))]
                flower(cv, fx, fy, rr.uniform(2.5, 5) * (1 + (fy - HORIZON) / 300), rr.uniform(0, 6.3), pc, cc)
        L.paint_rgba(cv.rgba())
    if state == 'erupt':
        # lava hissing into sea: steam
        n = fbm(H, WP, 25, 4, 59)
        for p in paths:
            ex, ey = p[-1]
            m = np.exp(-(((XX - ex) / 40) ** 2 + ((YY - ey + 30) / 45) ** 2)) * n * 1.2
            L.paint(np.clip(m, 0, 0.8), col('d8a0a0'))

    # outrigger sailboat in the lagoon (calm + flowers); a lava-lit one when erupting
    bx, by = 735, 1020
    cv = Canvas()
    hull = col('6a2a12') if state != 'erupt' else col('1a0808')
    sail = col('fff8e8') if state == 'calm' else (col('ff9ac8') if state == 'flowers' else col('ff8a3a'))
    cv.poly([(bx - 22, by), (bx + 22, by), (bx + 16, by + 6), (bx - 16, by + 6)], C8(hull))
    cv.line([(bx - 18, by + 10), (bx + 18, by + 10)], C8(hull), 1.4)
    cv.line([(bx, by), (bx, by - 50)], C8(hull), 1.6)
    cv.poly([(bx + 1, by - 50), (bx + 26, by - 6), (bx + 1, by - 4)], C8(sail))
    cv.poly([(bx - 1, by - 44), (bx - 16, by - 6), (bx - 1, by - 6)], C8(sail * 0.85))
    L.paint_rgba(cv.rgba())
    return L


def palm(cv, base, top, n_fronds, frond_len, rr, trunk_c, leaf_c, leaf_d, width=18):
    bx, by = base
    tx, ty = top
    # trunk: quadratic bezier with a lean
    cx, cy = (bx + tx) / 2 + (tx - bx) * 0.35, (by + ty) / 2 + 40
    pts_l, pts_r = [], []
    N = 60
    path = []
    for i in range(N + 1):
        t = i / N
        x = (1 - t) ** 2 * bx + 2 * (1 - t) * t * cx + t * t * tx
        y = (1 - t) ** 2 * by + 2 * (1 - t) * t * cy + t * t * ty
        path.append((x, y))
    for i in range(N + 1):
        x, y = path[i]
        x2, y2 = path[min(i + 1, N)] if i < N else path[i]
        x1, y1 = path[max(i - 1, 0)]
        dx, dy = x2 - x1, y2 - y1
        l = math.hypot(dx, dy) + 1e-6
        nx, ny = -dy / l, dx / l
        w = width * (1 - 0.45 * i / N)
        pts_l.append((x + nx * w / 2, y + ny * w / 2))
        pts_r.append((x - nx * w / 2, y - ny * w / 2))
    cv.poly(pts_l + pts_r[::-1], C8(trunk_c))
    # rings + light edge
    for i in range(2, N, 2):
        cv.line([pts_l[i], pts_r[i]], C8(trunk_c * 0.55), 1.6)
    cv.line(pts_l[:-2], C8(np.clip(trunk_c * 1.5, 0, 1)), 2.0)
    # coconuts
    for k in range(4):
        cv.ellipse(tx + rr.normal(0, 7), ty + 8 + rr.normal(0, 4), 7, 7, C8(col('5a3a10')))
    # fronds
    for f in range(n_fronds):
        ang = -math.pi / 2 + (f / n_fronds) * 2 * math.pi + rr.normal(0, 0.18)
        L = frond_len * rr.uniform(0.75, 1.1)
        droop = rr.uniform(0.5, 0.9) * L
        dirx, diry = math.cos(ang), math.sin(ang)
        # rachis bezier: out, then droop down
        p0 = (tx, ty)
        p1 = (tx + dirx * L * 0.5, ty + diry * L * 0.5 - 0.35 * L)
        p2 = (tx + dirx * L, ty + diry * L * 0.4 + droop * 0.6)
        M = 30
        rach = []
        for i in range(M + 1):
            t = i / M
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            rach.append((x, y))
        lc = leaf_c * rr.uniform(0.8, 1.1)
        for i in range(1, M):
            x, y = rach[i]
            xn, yn = rach[i + 1]
            dx, dy = xn - x, yn - y
            l = math.hypot(dx, dy) + 1e-6
            tx_, ty_ = dx / l, dy / l
            t = i / M
            ll = L * 0.32 * math.sin(math.pi * min(1, t * 1.1)) + 4
            for s in (-1, 1):
                # leaflet hangs down-and-back
                ox = -ty_ * s * 0.75 + tx_ * 0.35
                oy = tx_ * s * 0.75 + ty_ * 0.35 + 0.55
                ol = math.hypot(ox, oy)
                ox, oy = ox / ol, oy / ol
                ex, ey = x + ox * ll, y + oy * ll
                shade = lc if s > 0 else leaf_d
                cv.poly([(x, y), (x + tx_ * 4, y + ty_ * 4), (ex + tx_ * 1.5, ey + ty_ * 1.5), (ex, ey)], C8(shade))
        cv.line(rach, C8(np.clip(lc * 1.4, 0, 1)), 1.6)


def palms_layer(state, which):
    rr = np.random.default_rng(61 if which == 'L' else 67)
    if state == 'erupt':
        trunk, leaf, leafd = col('2a1610'), col('2a2410'), col('120c08')
    elif state == 'flowers':
        trunk, leaf, leafd = col('a86a4a'), col('3ac24a'), col('0e6a3a')
    else:
        trunk, leaf, leafd = col('9a6a3a'), col('2aa23a'), col('0a5228')
    cv = Canvas()
    if which == 'L':
        L = Layer(2.4)
        palm(cv, (10, 1500), (235, 470), 11, 260, rr, trunk, leaf, leafd, width=34)
    else:
        L = Layer(1.4)
        palm(cv, (990, 1330), (850, 690), 9, 170, rr, trunk, leaf, leafd, width=20)
        palm(cv, (1010, 1260), (945, 800), 7, 120, rr, trunk * 0.9, leaf * 0.9, leafd, width=14)
    L.paint_rgba(cv.rgba())
    if state == 'flowers':
        # blossoms tangled in the fronds
        cv = Canvas()
        ys, xs = np.nonzero(L.a[::4, ::4] > 0.6)
        idx = rr.permutation(len(ys))[: (160 if which == 'L' else 80)]
        for i in idx:
            pc, cc = FLOWER_PALETTE[rr.integers(len(FLOWER_PALETTE))]
            flower(cv, xs[i] * 4 - PAD, ys[i] * 4, rr.uniform(4, 8), rr.uniform(0, 6.3), pc, cc)
        L.paint_rgba(cv.rgba())
    return L


def foreground_layer(state):
    """bottom foliage band with big hibiscus, pops out"""
    L = Layer(3.0)
    rr = np.random.default_rng(81)
    cv = Canvas()
    if state == 'erupt':
        lc, ld = col('2a3010'), col('0a0c06')
    else:
        lc, ld = col('3ab84a'), col('0a4a20')
    # big leaves (monstera-ish / broad tropical)
    for k in range(26):
        x = rr.uniform(-60, 1060)
        y = rr.uniform(1300, 1520)
        a = rr.uniform(-2.6, -0.5)
        Ln = rr.uniform(90, 170)
        w = Ln * 0.33
        dx, dy = math.cos(a), math.sin(a)
        nx, ny = -dy, dx
        pts = []
        for t in np.linspace(0, 1, 16):
            pts.append((x + dx * Ln * t + nx * w * math.sin(math.pi * t), y + dy * Ln * t + ny * w * math.sin(math.pi * t)))
        for t in np.linspace(1, 0, 16):
            pts.append((x + dx * Ln * t - nx * w * math.sin(math.pi * t), y + dy * Ln * t - ny * w * math.sin(math.pi * t)))
        cc = lerp(ld, lc, rr.uniform(0.3, 1.0))
        cv.poly(pts, C8(cc))
        cv.line([(x, y), (x + dx * Ln, y + dy * Ln)], C8(np.clip(cc * 1.5, 0, 1)), 1.5)
    L.paint_rgba(cv.rgba())
    # big hibiscus heads
    cv = Canvas()
    spots = [(70, 1300, 46), (930, 1330, 40), (180, 1390, 30), (820, 1420, 34), (40, 1440, 28)]
    for (x, y, r) in spots:
        if state == 'erupt':
            pc, cc = col('7a1a10'), col('2a0808')
        else:
            pc, cc = (col('ff2a5a'), col('fff04a')) if r > 35 else (col('ffb21a'), col('b0100a'))
        flower(cv, x, y, r, rr.uniform(0, 6.3), pc, cc, petal_len=1.05)
        # stamen
        cv.line([(x, y), (x + r * 0.6, y - r * 0.55)], C8(col('ffe050')), 2.5)
    L.paint_rgba(cv.rgba())
    return L


def text_layer(state):
    L = Layer(3.8)
    img = Image.new('RGBA', (WP * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype('/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf', 62 * SS)
    f2 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 112 * SS)
    if state == 'erupt':
        fill, stroke = (255, 210, 60, 255), (150, 10, 10, 255)
    elif state == 'flowers':
        fill, stroke = (255, 240, 120, 255), (210, 20, 120, 255)
    else:
        fill, stroke = (255, 228, 40, 255), (200, 20, 30, 255)
    def ctext(y, s, f, sw, shadow=True):
        bb = d.textbbox((0, 0), s, font=f, stroke_width=sw)
        x = ((WP * SS) - (bb[2] - bb[0])) // 2
        if shadow:
            d.text((x + 7 * SS, y + 8 * SS), s, font=f, fill=(20, 10, 30, 200), stroke_width=sw, stroke_fill=(20, 10, 30, 200))
        d.text((x, y), s, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)
    ctext(1262 * SS, 'Greetings from', f1, 4 * SS)
    ctext(1330 * SS, 'KALUAVE', f2, 7 * SS)
    a = np.asarray(img, np.float32) / 255
    pm = a.copy()
    pm[..., :3] *= pm[..., 3:4]
    pm = pm.reshape(H, SS, WP, SS, 4).mean(axis=(1, 3))
    al = pm[..., 3:4]
    rgb = np.where(al > 1e-5, pm[..., :3] / np.maximum(al, 1e-5), 0)
    # slight highlight gradient in the letters (70s chrome-ish)
    g = (1.15 - 0.3 * sstep(1330, 1440, YY))[..., None]
    rgb = np.clip(rgb * g, 0, 1)
    L.paint_rgba(np.concatenate([rgb, al], -1))
    return L


def petal_rain_layer(state):
    """flowers state only: loose blossoms drifting in front of everything (max pop-out)"""
    L = Layer(5.0)
    if state != 'flowers':
        return L
    rr = np.random.default_rng(97)
    cv = Canvas()
    for k in range(55):
        x = rr.uniform(0, 1000)
        y = rr.uniform(120, 1250)
        pc, cc = FLOWER_PALETTE[rr.integers(len(FLOWER_PALETTE))]
        flower(cv, x, y, rr.uniform(7, 15), rr.uniform(0, 6.3), pc, cc)
    L.paint_rgba(cv.rgba())
    return L


def border_and_print(view):
    """printed thin white border + offset-litho character"""
    return view


def build_state(state, paths):
    print('state', state, flush=True)
    return [sky_layer(state), plume_layer(state), volcano_layer(state, paths), sea_layer(state),
            shore_layer(state, paths), palms_layer(state, 'R'), palms_layer(state, 'L'),
            foreground_layer(state), text_layer(state), petal_rain_layer(state)]


def composite(layers, k):
    off = (k - (NV - 1) / 2.0)
    out = np.zeros((H, W, 3), np.float32)
    for Lr in layers:
        s = Lr.disp * off
        # fractional horizontal shift
        rgb = ndimage.shift(Lr.rgb, (0, s, 0), order=1, mode='nearest')
        a = ndimage.shift(Lr.a, (0, s), order=1, mode='nearest')
        rgb = rgb[:, PAD:PAD + W]
        a = a[:, PAD:PAD + W, None]
        out = out * (1 - a) + rgb * a
    return out


def print_look(img, seed):
    """70s offset print: punchy saturation, slight plate misregistration, paper tone"""
    r = np.random.default_rng(seed)
    lum = img.mean(-1, keepdims=True)
    img = np.clip(lum + (img - lum) * 1.25, 0, 1)
    # contrast curve
    img = img * img * (3 - 2 * img) * 0.35 + img * 0.65
    # magenta plate shifted (affects G), cyan plate shifted (affects R)
    img[..., 1] = ndimage.shift(img[..., 1], (2.0, 1.2), order=1, mode='nearest')
    img[..., 0] = ndimage.shift(img[..., 0], (-0.8, -0.6), order=1, mode='nearest')
    # ink density grain
    g = fbm(H, W, 3, 2, seed) - 0.5
    img = img * (1 + g[..., None] * 0.06)
    # paper white is never pure white, ink black never pure black
    img = 0.03 + img * 0.93
    return np.clip(img, 0, 1)


if __name__ == '__main__':
    paths = lava_paths(3, 7)
    views = np.zeros((NV, H, W, 3), np.uint8)
    for zi, state in enumerate(['calm', 'erupt', 'flowers']):
        layers = build_state(state, paths)
        for j in range(ZONE):
            k = zi * ZONE + j
            v = composite(layers, k)
            v = print_look(v, 1000 + zi)
            views[k] = (v * 255 + 0.5).astype(np.uint8)
            print(' view', k, flush=True)
        Image.fromarray(views[zi * ZONE + 2]).save(os.path.join(HERE, 'work', f'view_{state}.png'))
        del layers
    np.save(os.path.join(HERE, 'work', 'views.npy'), views)
    print('done')
