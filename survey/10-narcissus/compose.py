"""2D pass: background plane, stars, particles, dither, HUD."""
import os, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scene3d as S
import cam as C
import rig

W, H = 1080, 1350
CELL = 4
GW, GH = S.GW, S.GH
TAU = 2 * math.pi

# pearl white with a cold blue tint
PAL = np.array([
    [3, 5, 9],
    [26, 36, 60],
    [66, 84, 118],
    [132, 150, 182],
    [200, 212, 232],
    [246, 249, 255],
], np.float32)
ACC = np.array([255, 208, 64], np.float32)   # narcissus yellow

BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16.0 + 1 / 32.


def bayer(h, w):
    return np.tile(BAYER4, (h // 4 + 1, w // 4 + 1))[:h, :w]


def hash2(x, y, s=0):
    v = np.sin(x * 127.1 + y * 311.7 + s * 74.7) * 43758.5453
    return v - np.floor(v)


def waterline_row():
    p = C.project(C.make_cam(C.CAM_POS, C.CAM_TGT, C.VFOV), rig.L2W([0.0, -rig.LEDGE, 0.45]), W, H)
    return p[1]


def tonemap(tone):
    v = (1 - np.exp(-1.8 * 1.3 * np.maximum(tone, 0))) / (1 - math.exp(-1.8 * 1.3 * 1.1))
    return np.clip(v, 0, 1) ** 1.5


def cells_to_rgb(level, lum, acc, cell=CELL, dot=3, w=W, h=H):
    """level: int grid (0..5), acc: accent weight grid. returns RGB image (h,w,3) uint8"""
    gh, gw = level.shape
    col = PAL[level] * lum[..., None]
    a = np.clip(acc, 0, 1)[..., None]
    col = col * (1 - a) + ACC * a * np.maximum(lum[..., None], 0.6) * (level[..., None] > 0)
    img = np.zeros((gh * cell, gw * cell, 3), np.float32)
    big = np.repeat(np.repeat(col, cell, 0), cell, 1)
    mask = np.zeros((cell, cell), np.float32)
    o = (cell - dot) // 2
    mask[o:o + dot, o:o + dot] = 1
    m = np.tile(mask, (gh, gw))
    img = big * m[..., None]
    return img[:h, :w]


# ---------------------------------------------------------------- static layers
_static = {}


def static_layers():
    if _static:
        return _static
    rng = np.random.RandomState(11)
    hz = waterline_row()
    # stars
    n = 1400
    sx = rng.rand(n) * W
    sy = rng.rand(n) * hz * 0.98
    sb = rng.rand(n) ** 3.0
    sph = rng.rand(n) * TAU
    sk = rng.randint(1, 4, n)
    _static['stars'] = (sx, sy, sb, sph, sk)
    # background grove (8px cells)
    BC = 6
    bw, bh = (W + BC - 1) // BC, (H + BC - 1) // BC
    xs = np.arange(bw) + 0.5
    # far mountain ridges (two ranges), low behind the figure, higher at the edges
    def ridge(seed, base, amp, edge):
        r = np.random.RandomState(seed)
        p = np.full(bw, base, np.float64)
        for k in range(1, 7):
            p += amp / k * np.sin(xs * 0.035 * k * (1 + r.rand()) + r.rand() * 6.28)
        p += edge * (np.abs(xs - bw / 2) / (bw / 2)) ** 2
        return p
    far = ridge(4, 17, 8.0, 22)
    near = ridge(9, 8, 4.5, 12)
    prof = np.maximum(far, near)
    hzc = hz / BC
    yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32) + 0.5
    above = (hzc - yy)
    inf = (above < far[None, :]) & (above > 0)
    inn = (above < near[None, :]) & (above > 0)
    tex = (np.sin(xx * 0.9 + np.sin(yy * 0.7) * 2) * np.sin(yy * 1.1 + np.sin(xx * 0.5) * 2) + 1) * 0.5
    ef = np.clip(1 - (far[None, :] - above) / 3, 0, 1)
    en = np.clip(1 - (near[None, :] - above) / 3, 0, 1)
    bg = np.where(inf, 0.035 + 0.02 * tex + 0.22 * ef ** 2, 0)
    bg = np.where(inn, 0.07 + 0.04 * tex + 0.25 * en ** 2, bg)
    _static['bg'] = bg.astype(np.float32)
    _static['bgprof'] = prof
    _static['hz'] = hz
    # moon
    _static['moon'] = (318.0, 122.0, 27.0)
    return _static


def moon_tone(xx, yy, mx, my, mr):
    dx = (xx - mx) / mr; dy = (yy - my) / mr
    r2 = dx * dx + dy * dy
    disc = r2 < 1
    nz = np.sqrt(np.clip(1 - r2, 0, 1))
    lam = np.clip(-0.45 * dx - 0.2 * dy + 0.85 * nz, 0, 1)
    crat = 0.25 * (np.sin(dx * 9 + 1) * np.sin(dy * 7 - 2) > 0.55) + 0.18 * (np.sin(dx * 15 + dy * 4) * np.sin(dy * 13) > 0.7)
    v = np.where(disc, 0.55 + 0.45 * lam - crat, 0)
    halo = np.exp(-np.clip(np.sqrt(r2) - 1, 0, None) * 1.6) * 0.20 * (~disc)
    return v, halo


# ---------------------------------------------------------------- main compositor (no HUD)
def compose_scene(fi, d3):
    t = fi / S.FPS
    ph = TAU * t / S.LOOP
    st = static_layers()
    hz = st['hz']
    img = np.zeros((H, W, 3), np.float32) + PAL[0]

    # ---- stars (and their reflection)
    sx, sy, sb, sph, sk = st['stars']
    tw = 0.65 + 0.35 * np.sin(ph * sk + sph)
    vals = sb * tw
    ix = sx.astype(int); iy = sy.astype(int)
    starc = np.array([200, 214, 240], np.float32)
    for (yy_, k) in ((iy, 1.0), ((2 * hz - sy + 0.0).astype(int), 0.35)):
        jx = ix if k == 1.0 else (ix + (2.2 * np.sin(yy_ * 0.35 + ph * 2)).astype(int))
        ok = (yy_ >= 0) & (yy_ < H) & (jx >= 0) & (jx < W)
        img[yy_[ok], jx[ok]] = np.maximum(img[yy_[ok], jx[ok]], starc * (vals[ok, None] * k))
        big = ok & (sb > 0.45)
        y2 = np.clip(yy_[big] + 1, 0, H - 1); x2 = np.clip(jx[big] + 1, 0, W - 1)
        for (a, b) in ((yy_[big], x2), (y2, jx[big]), (y2, x2)):
            img[a, b] = np.maximum(img[a, b], starc * (vals[big, None] * k))

    # ---- background plane, 8px cells, mirrored with ripple
    bg = st['bg']
    bh, bw = bg.shape
    BC = 6
    hzc = hz / BC
    yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32) + 0.5
    mx, my, mr = st['moon']
    upper = bg
    # mirror rows: reflected row index
    ry = 2 * hzc - yy
    wob = 1.3 * np.sin(yy * 0.9 + ph * 3) + 0.8 * np.sin(yy * 2.3 - ph * 2 + xx * 0.05)
    rxi = np.clip((xx + wob).astype(int), 0, bw - 1)
    ryi = np.clip(ry.astype(int), 0, bh - 1)
    refl = upper[ryi, rxi] * 0.45 * (np.sin(yy * 1.7 + ph * 3 + xx * 0.03) > -0.5)
    # moon glitter path: broken horizontal dashes
    lower = refl
    btone = np.where(yy < hzc, upper, lower)
    bt = np.clip(btone, 0, 1)
    shim = 0.06 * np.sin(ph * ((xx * 7 + yy * 3) % 3 + 1) + hash2(xx, yy) * TAU)
    lev = np.clip(np.floor(bt * 5 + bayer(bh, bw) * 0.94 + shim * (bt > 0.02)), 0, 5).astype(int)
    lev = np.minimum(lev, 2)
    bimg = cells_to_rgb(lev, np.ones_like(bt) * 0.95, np.zeros_like(bt), cell=BC, dot=4)
    m = (lev > 0)[..., None]
    mb = np.repeat(np.repeat(m, BC, 0), BC, 1)[:H, :W]
    img = np.where(mb & (bimg.sum(-1, keepdims=True) > 0), bimg, img)

    # ---- moon (4px cells) and its broken reflection
    gy4, gx4 = np.mgrid[0:GH, 0:GW].astype(np.float32) + 0.5
    mt, mh = moon_tone(gx4 * 4, gy4 * 4, mx, my, mr)
    mh = np.where(mh > 0.06, mh, 0)
    mm4 = mt + mh
    hz4 = hz / 4
    ry4 = 2 * hz4 - gy4
    wob4 = 2.5 * np.sin(gy4 * 0.55 + ph * 3) + 1.5 * np.sin(gy4 * 1.7 - ph * 2)
    mref = moon_tone((gx4 + wob4) * 4, ry4 * 4, mx, my, mr)[0] * 0.55
    mref *= (np.sin(gy4 * 1.9 + ph * 4) > -0.2)
    mtot = np.where(gy4 < hz4, mm4, mref)
    lvm = np.clip(np.floor(np.clip(mtot, 0, 1) * 5 + bayer(GH, GW)), 0, 5).astype(int)
    mimg0 = cells_to_rgb(lvm, np.ones_like(mtot), np.zeros_like(mtot))
    mk = np.repeat(np.repeat((lvm > 0)[..., None], 4, 0), 4, 1)[:H, :W]
    img = np.where(mk, mimg0, img)

    # ---- main plane
    tone = d3['tone'].astype(np.float32)
    cov = d3['cov']; wat = d3['wat']; acc = d3['acc']
    v = tonemap(tone)
    v = np.where(wat > 0.5, v * 0.78, v)
    v, cov = particles(t, v, cov)
    gh, gw = v.shape
    gy, gx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    shim = 0.07 * np.sin(ph * (hash2(gx, gy, 3) * 3).astype(int).clip(1, 3) + hash2(gx, gy, 1) * TAU)
    lev = np.clip(np.floor(np.clip(v, 0, 1) * 5 + bayer(gh, gw) * 0.94 + shim * (v > 0.02)), 0, 5).astype(int)
    mimg = cells_to_rgb(lev, np.ones_like(v), acc)
    mm = np.repeat(np.repeat((cov > 0.3)[..., None], 4, 0), 4, 1)[:H, :W]
    img = np.where(mm, mimg, img)
    img = twinkles(img, ph, hz)
    return img


TWINK = [(52, 548, 1.3, 0), (452, 30, 1.0, 1), (792, 330, 1.2, 2), (1012, 382, 1.4, 1), (262, 250, 0.9, 3),
         (930, 560, 0.8, 2), (560, 410, 0.8, 1)]


def twinkles(img, ph, hz):
    out = img.copy()
    for (x, y, s, k) in TWINK:
        for (yy, gain) in ((y, 1.0), (2 * hz - y, 0.35)):
            b = gain * s * (0.55 + 0.45 * math.sin(ph * (k + 1) + x * 0.01))
            L = int(8 + 14 * b)
            for d in range(-L, L + 1):
                w = (1 - abs(d) / (L + 1)) ** 2 * b
                for (px, py) in ((x + d, int(yy)), (x, int(yy) + d)):
                    if 0 <= px < W and 0 <= py < H:
                        out[py, px] = np.maximum(out[py, px], np.array([225, 234, 255]) * min(w * 1.2, 1))
            # soft core
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    px, py = x + dx, int(yy) + dy
                    if 0 <= px < W and 0 <= py < H:
                        w = b * math.exp(-(dx * dx + dy * dy) / 2.0)
                        out[py, px] = np.maximum(out[py, px], np.array([240, 245, 255]) * min(w, 1))
    return out


# ---------------------------------------------------------------- particles (petals, pollen)
_cam = None


def get_cam():
    global _cam
    if _cam is None:
        _cam = C.make_cam(C.CAM_POS, C.CAM_TGT, C.VFOV)
    return _cam


def stamp(v, cov, x, y, a, b, ang, val, behind=False):
    """ellipse in cell units centred at pixel (x,y)"""
    gx, gy = x / CELL, y / CELL
    r = int(max(a, b)) + 2
    ca, sa = math.cos(ang), math.sin(ang)
    for j in range(int(gy) - r, int(gy) + r + 1):
        for i in range(int(gx) - r, int(gx) + r + 1):
            if 0 <= j < v.shape[0] and 0 <= i < v.shape[1]:
                dx, dy = i + 0.5 - gx, j + 0.5 - gy
                u = (dx * ca + dy * sa) / max(a, 0.3); w = (-dx * sa + dy * ca) / max(b, 0.3)
                q = u * u + w * w
                if q < 1.0:
                    if behind and cov[j, i] > 0.3:
                        continue
                    vv = val * (1 - 0.35 * q)
                    if vv > v[j, i] or cov[j, i] < 0.3:
                        v[j, i] = vv
                    cov[j, i] = 1.0


def particles(t, v, cov):
    v = v.copy(); cov = cov.copy()
    camv = get_cam()
    for p in S.PETALS:
        pos, tum, alpha, floating = S.petal_state(t, p)
        if alpha <= 0.02:
            continue
        sc = 1.0 / max(np.linalg.norm(pos - C.CAM_POS), 0.5) * 3.35
        pa = C.project(camv, pos, W, H)
        if floating:
            stamp(v, cov, pa[0], pa[1], 3.4 * sc, 1.0 * sc, 0.1, 0.85 * alpha)
            continue
        a = 3.4 * sc; b = (0.7 + 1.8 * abs(math.cos(tum))) * sc
        stamp(v, cov, pa[0], pa[1], a, b, tum * 0.7, 0.95 * alpha)
        pb = C.mirror_project(camv, pos, W, H)
        stamp(v, cov, pb[0], pb[1], a, b, -tum * 0.7, 0.55 * alpha)
    # ripple rings on the surface (petal impacts and the fingertip)
    rip = S.ripples(t)
    for (x, z, age, amp, wl, spd) in rip:
        if amp < 2e-4 or age > 5.5:
            continue
        for ring in range(2):
            r = age * spd - ring * wl * 1.2
            if r <= 0.005:
                continue
            nseg = int(24 + r * 160)
            for k in range(nseg):
                th = TAU * k / nseg
                q = np.array([x + r * math.cos(th), 0.0, z + r * math.sin(th)])
                pq = C.project(camv, q, W, H)
                val = min(0.75, amp * 220) * (1 - 0.4 * ring)
                if val > 0.06:
                    stamp(v, cov, pq[0], pq[1], 0.5, 0.5, 0, val)
    # pollen / dust motes (periodic drift)
    rng = np.random.RandomState(21)
    ph = TAU * t / S.LOOP
    for k in range(70):
        bx, by, bz = rng.rand() * 2.4 - 1.1, 0.05 + rng.rand() * 0.9, rng.rand() * 1.6 - 0.4
        kk = rng.randint(1, 3)
        q = np.array([bx + 0.05 * math.sin(ph * kk + k), by + 0.04 * math.sin(ph * kk * 2 + k * 1.7), bz])
        pa = C.project(camv, q, W, H)
        val = 0.22 + 0.25 * (0.5 + 0.5 * math.sin(ph * 3 + k))
        stamp(v, cov, pa[0], pa[1], 0.45, 0.45, 0, val, True)
        pb = C.mirror_project(camv, q, W, H)
        stamp(v, cov, pb[0], pb[1], 0.45, 0.45, 0, val * 0.55, True)
    return v, cov
