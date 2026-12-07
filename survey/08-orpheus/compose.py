"""Dither compositing: buffers -> violet engraving of light on black, with stars,
particles, lyre strings, the gold daylight and Eurydice's flicker."""
import math
import numpy as np
from scipy.ndimage import gaussian_filter
import pose

CELL = 4
CW, CH = 270, 338            # cell grid (1080 x 1352, cropped to 1350)
SS = 2                       # supersampling per cell axis
RW, RH = CW * SS, CH * SS
OUT_W, OUT_H = 1080, 1350
FPS = 30
NFR = 240

VIOLET = np.array([
    [0, 0, 0],
    [46, 26, 104],
    [98, 68, 196],
    [156, 126, 248],
    [204, 190, 255],
    [244, 240, 255],
], np.float32)
GOLD = np.array([
    [0, 0, 0],
    [92, 70, 36],
    [150, 120, 66],
    [205, 176, 110],
    [238, 214, 160],
    [255, 244, 214],
], np.float32)

BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16.0 + 1 / 32


def bayer_grid(h, w):
    return np.tile(BAYER4, (h // 4 + 1, w // 4 + 1))[:h, :w]


BAY = bayer_grid(CH, CW)


def bayer8():
    b = np.array([[0, 2], [3, 1]])
    for _ in range(2):
        b = np.block([[4 * b, 4 * b + 2], [4 * b + 3, 4 * b + 1]])
    return (b + 0.5) / b.size


BAY8 = np.tile(bayer8(), (CH // 8 + 1, CW // 8 + 1))[:CH, :CW].astype(np.float32)
RNG = np.random.default_rng(11)
CELL_HASH = RNG.random((CH, CW)).astype(np.float32)

# ------------------------------------------------------------------ stars
NSTAR = 900
STAR = dict(
    x=RNG.random(NSTAR) * OUT_W, y=RNG.random(NSTAR) * OUT_H,
    b=RNG.random(NSTAR) ** 3, ph=RNG.random(NSTAR) * 2 * np.pi,
    fr=RNG.integers(1, 4, NSTAR), sz=(RNG.random(NSTAR) < 0.12).astype(int) + 1,
)
TWINKLE = [(842, 92, 1.0, 0.3), (118, 560, 0.8, 1.7), (980, 640, 0.7, 4.1), (420, 64, 0.65, 2.2),
           (60, 1010, 0.7, 5.0), (700, 1290, 0.55, 3.3)]

# ------------------------------------------------------------------ particles (ash / embers)
NP = 170
PART = dict(
    x0=RNG.random(NP), y0=RNG.random(NP), ph=RNG.random(NP),
    depth=RNG.random(NP) ** 1.5, wob=RNG.random(NP) * 2 * np.pi, cyc=RNG.integers(1, 3, NP),
)


def tonemap(lum, mat):
    lum = np.maximum(lum.astype(np.float32), 0)
    t = np.zeros_like(lum)
    o = (mat >= 1) & (mat <= 5)
    t[o] = np.clip(0.07 + 0.93 * np.minimum(lum[o], 1.3) ** 0.88, 0, 1)
    e = mat >= 10
    t[e] = np.clip(0.06 + 0.94 * np.clip((lum[e] - 0.05) * 2.7, 0, 1) ** 0.85, 0, 0.95)
    st = (mat >= 6) & (mat < 10)
    t[st] = np.clip(1.7 * lum[st] ** 0.95, 0, 0.8)
    return t


def downsample(lum, dep, mat):
    l = tonemap(lum, mat).reshape(CH, SS, CW, SS).mean(axis=(1, 3))
    d = dep.reshape(CH, SS, CW, SS).min(axis=(1, 3))
    m = mat.reshape(CH, SS, CW, SS)
    covE = (m >= 10).mean(axis=(1, 3))
    covO = ((m >= 1) & (m <= 5)).mean(axis=(1, 3))
    covS = (m >= 6).mean(axis=(1, 3)) * (m < 10).mean(axis=(1, 3))
    far = (m == 8).mean(axis=(1, 3))
    return l, d, covE, covO, covS, far


def eury_density(t):
    """flicker between solid and sparse dither, periodic over the loop"""
    u = t / 8.0 * 2 * np.pi
    base = 0.62 + 0.2 * math.sin(u * 2 + 0.4) + 0.12 * math.sin(u * 5 + 1.3) + 0.06 * math.sin(u * 11)
    f = int(round(t * FPS)) % NFR
    h = (math.sin(f * 12.9898) * 43758.5453) % 1.0
    if h < 0.1:
        base *= 0.35        # brief dropouts
    # she grows faint as his head turns toward her
    yaw = pose.head_yaw(t)
    base *= 1.0 - 0.45 * min(max((yaw - 30) / 45.0, 0.0), 1.0)
    return float(np.clip(base, 0.12, 1.0))


def gold_amount(t):
    """accent intensity: strings flare on plucks, everything warms toward the climax"""
    yaw = pose.head_yaw(t)
    return min(max((yaw - 50.0) / 25.0, 0.0), 1.0)


def strings_layer(info, cam, dep_cell, t):
    """returns brightness layer and mask for the 7 strings (cell grid)"""
    lay = np.zeros((CH, CW), np.float32)
    lc, la, lu, ln = info['lyre']
    pu = info['pluck']
    since = pu - 0.18 if pu > 0.18 else pu + 0.82
    amp0 = 0.007 * math.exp(-since * 3.0) + 0.0012
    for i in range(7):
        ax = (i - 3) * 0.022
        p0 = lc + la * ax * 0.9 + lu * 0.07 + ln * 0.03
        p1 = lc + la * ax * 1.15 + lu * 0.385 + ln * 0.012
        for k in range(3):  # blur envelope of the vibration
            ph = 2 * math.pi * (t * 6 * (1 + 0.125 * i)) + k * 2.1 + i
            for v in np.linspace(0, 1, 60):
                disp = amp0 * math.sin(math.pi * v) * math.sin(ph) * 1.0
                p = p0 + (p1 - p0) * v + la * disp
                sp, z = pose.project(cam, CW, CH, p)
                cx, cy = int(sp[0]), int(sp[1])
                if 0 <= cx < CW and 0 <= cy < CH:
                    if z * 0.999 < dep_cell[cy, cx] + 0.02:
                        lay[cy, cx] = max(lay[cy, cx], 0.95 - 0.2 * k)
    return lay


def compose(bufs, info, cam, t):
    lum, dep, mat = bufs
    l, d, covE, covO, covS, far = downsample(lum, dep, mat)
    tone = l
    # depth of field: far stair + Eurydice softer
    farb = gaussian_filter(tone * far, 1.2)
    tone = tone * (1 - far) + farb
    eraw = tone * covE
    blurE = gaussian_filter(eraw, 0.55)
    blurC = gaussian_filter(covE, 0.55)
    tone = tone * (1 - covE) * (1 - 0.6 * blurC) + blurE
    tone = np.clip(tone, 0, 1)
    # ---- dither to levels (with a slow shimmer of the threshold)
    f = int(round(t * FPS)) % NFR
    rs = np.random.default_rng(1000 + (f // 2))
    shimmer = (rs.random((CH, CW)).astype(np.float32) - 0.5) * 0.10
    v = tone * 5.0
    lvl = np.floor(v + 1.0 - BAY - shimmer * (tone > 0.02)).astype(np.int32) - 1 + 1
    lvl = np.clip(np.floor(v) + ((v - np.floor(v)) > (BAY + shimmer)), 0, 5).astype(np.int32)
    # Eurydice: sparse flicker mask
    dens = eury_density(t)
    rs2 = np.random.default_rng(5000 + f)
    # ordered screen (not white noise) so the dissolve reads as a deliberate dither
    oy, ox = (f * 3) % 8, (f * 5) % 8
    b8 = np.roll(np.roll(BAY8, oy, 0), ox, 1)
    mask = b8 < dens
    ezone = blurC > 0.04
    edge = (blurC > 0.04) & (blurC < 0.6)
    lvl = np.where(ezone & ~mask, np.where(edge, np.maximum(lvl - 1, 0), np.maximum(lvl - 2, 0)), lvl)
    lvl = np.where(ezone & mask & (lvl == 0) & (blurC > 0.3) & (rs2.random((CH, CW)) < 0.25 * dens), 1, lvl)
    # strings
    gl = gold_amount(t)
    sl = strings_layer(info, cam, d, t)
    smask = sl > 0
    slvl = np.clip(np.floor(sl * 5 + 0.5), 0, 5).astype(np.int32)
    lvl = np.where(smask, np.maximum(lvl, slvl), lvl)
    goldm = np.zeros((CH, CW), bool)
    if gl > 0:
        goldm |= smask & (CELL_HASH < 0.35 + 0.65 * gl)
    # ---- the daylight: a pale gold opening at the top right where the stair leads
    gy, gx = np.mgrid[0:CH, 0:CW].astype(np.float32)
    ox, oy = CW + 4, -10
    r = np.sqrt((gx - ox) ** 2 + ((gy - oy) * 1.1) ** 2)
    glow = np.exp(-r / 13.0) * (1.0 + 0.6 * gl)
    # light shafts falling down the stair direction
    ang = np.arctan2(gy - oy, gx - ox)
    shafts = np.clip(np.sin(ang * 23 + 0.7) * np.sin(ang * 9 - 1.1), 0, 1) ** 2 * np.exp(-r / 34.0) * 0.5
    gtone = np.clip(glow + shafts * (covO + covS + covE < 0.1), 0, 1)
    glvl = np.clip(np.floor(gtone * 5 + BAY - 0.5), 0, 5).astype(np.int32)
    gsel = (glvl > lvl) & (glvl > 0)
    lvl = np.where(gsel, glvl, lvl)
    goldm |= gsel
    # ---- particles: ash rising from the abyss toward the light
    plvl = np.zeros((CH, CW), np.int32)
    big = []
    u = t / 8.0
    for i in range(NP):
        dpt = PART['depth'][i]
        cyc = PART['cyc'][i]
        ph = (u * cyc + PART['ph'][i]) % 1.0
        x = (PART['x0'][i] * 1.3 - 0.15 + ph * 0.55 * (0.4 + dpt)) % 1.15 - 0.05
        y = (PART['y0'][i] - ph * 0.75 * (0.4 + dpt)) % 1.1 - 0.05
        x += 0.01 * math.sin(2 * math.pi * (u * 2 + PART['wob'][i]))
        cx, cy = int(x * CW), int(y * CH)
        fade = math.sin(math.pi * ph)
        if dpt > 0.88:
            # near plane: faster, larger 2x2-cell flakes
            x = (PART['x0'][i] * 1.3 - 0.15 + ph * 1.1) % 1.15 - 0.05
            y = (PART['y0'][i] - ph * 1.5) % 1.1 - 0.05
            cx, cy = int(x * CW), int(y * CH)
            if 0 <= cx < CW - 1 and 0 <= cy < CH - 1:
                lv = int(1 + 2.5 * fade)
                plvl[cy:cy + 2, cx:cx + 2] = np.maximum(plvl[cy:cy + 2, cx:cx + 2], lv)
            continue
        if 0 <= cx < CW and 0 <= cy < CH:
            lv = int(1 + 3 * fade * (0.3 + dpt))
            plvl[cy, cx] = max(plvl[cy, cx], min(lv, 4))
    lvl = np.where((plvl > 0) & (lvl <= 1), np.maximum(plvl, lvl), lvl)
    return lvl, goldm, dict(tone=tone, depth=d, covE=covE, covO=covO, big=big, gold=gl)


def rasterize(lvl, goldm, t):
    img = np.zeros((CH * CELL, CW * CELL, 3), np.float32)
    col = VIOLET[lvl]
    colg = GOLD[lvl]
    col = np.where(goldm[..., None], colg, col)
    # 3x3 dot inside each 4x4 cell
    block = np.repeat(np.repeat(col, CELL, 0), CELL, 1)
    m = np.zeros((CELL, CELL), np.float32)
    m[:3, :3] = 1.0
    mm = np.tile(m, (CH, CW))
    img = block * mm[..., None]
    return img[:OUT_H]


def stars(img, t, occupied):
    u = t / 8.0 * 2 * np.pi
    for i in range(NSTAR):
        x, y = int(STAR['x'][i]), int(STAR['y'][i])
        if y >= OUT_H or x >= OUT_W:
            continue
        if occupied[min(y // CELL, CH - 1), min(x // CELL, CW - 1)]:
            continue
        b = STAR['b'][i] * (0.6 + 0.4 * math.sin(u * STAR['fr'][i] + STAR['ph'][i]))
        c = 70 + 185 * b
        s = STAR['sz'][i]
        img[y:y + s, x:x + s] = np.maximum(img[y:y + s, x:x + s], np.array([c, c, c * 1.04]))
    return img


def twinkles(img, t):
    u = t / 8.0 * 2 * np.pi
    H, W = img.shape[:2]
    for (x, y, b, ph) in TWINKLE:
        k = b * (0.55 + 0.45 * math.sin(u * 2 + ph)) ** 2
        L = int(8 + 22 * k)
        for d in range(-L, L + 1):
            a = (1 - abs(d) / L) ** 2 * 255 * k
            for (xx, yy) in ((x + d, y), (x, y + d)):
                if 0 <= xx < W and 0 <= yy < H:
                    img[yy, xx] = np.maximum(img[yy, xx], [a, a, a])
        yy, xx = np.mgrid[-8:9, -8:9]
        g = np.exp(-(xx ** 2 + yy ** 2) / 14.0) * 160 * k
        y0, x0 = y - 8, x - 8
        if 0 <= y0 and y0 + 17 <= H and 0 <= x0 and x0 + 17 <= W:
            img[y0:y0 + 17, x0:x0 + 17] = np.maximum(img[y0:y0 + 17, x0:x0 + 17], g[..., None] * np.array([0.9, 0.9, 1.0]))
    return img


def bokeh(img, big, t):
    """near-foreground ash: large out-of-focus dithered squares (parallax plane)"""
    H, W = img.shape[:2]
    for (x, y, dpt, fade) in big:
        r = int(10 + 14 * (dpt - 0.9) * 10)
        x0, y0 = int(x) - r, int(y) - r
        for yy in range(y0, y0 + 2 * r, 4):
            for xx in range(x0, x0 + 2 * r, 4):
                dx, dy = xx + 1 - x, yy + 1 - y
                rr = math.sqrt(dx * dx + dy * dy) / r
                if rr > 1:
                    continue
                if ((xx // 4 + yy // 4) % 2) == 0 and rr < 0.8:
                    continue
                if 0 <= xx < W - 3 and 0 <= yy < H - 3:
                    c = VIOLET[2] * fade * (0.9 if rr > 0.75 else 0.55)
                    img[yy:yy + 3, xx:xx + 3] = np.maximum(img[yy:yy + 3, xx:xx + 3], c)
    return img
