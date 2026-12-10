"""The puppets: whale-god with a city in its belly, waves, boat and rower, clouds."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from lib import (Part, cr, resample, normals, ribbon, offset, spiral, arc, rot, fbm)

CARVE = 1.35     # width of a carved (cut-through) line, px


def far_side(curve, side, far=4000):
    """Polygon covering everything on one side ('up','down','right','left') of a curve."""
    c = np.asarray(curve, float)
    if side in ('up', 'down'):
        c = c[np.argsort(c[:, 0])]
        c = np.vstack([[c[0, 0] - far, c[0, 1]], c, [c[-1, 0] + far, c[-1, 1]]])
        y = -far if side == 'up' else far
        return np.vstack([c, [[c[-1, 0], y], [c[0, 0], y]]])
    c = c[np.argsort(c[:, 1])]
    c = np.vstack([[c[0, 0], c[0, 1] - far], c, [c[-1, 0], c[-1, 1] + far]])
    x = far if side == 'right' else -far
    return np.vstack([c, [[x, c[-1, 1]], [x, c[0, 1]]]])


def mand(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = out & m
    return out


def inset_path(P, outline, d, mask):
    """Offset a closed outline inward by d (screen px), sign chosen via the mask."""
    o1 = offset(outline, d)
    o2 = offset(outline, -d)
    def inside(o):
        k = 0
        for x, y in o[::7]:
            i = int((y - P.y0) * P.ss); j = int((x - P.x0) * P.ss)
            if 0 <= i < mask.shape[0] and 0 <= j < mask.shape[1] and mask[i, j]:
                k += 1
        return k
    return o1 if inside(o1) > inside(o2) else o2


def dotted(P, layer, path, step, r, clipmask=None):
    path = resample(path, step)
    if clipmask is None:
        for p in path:
            P.add(layer, 'circle', p, r)
    else:
        with P.clip(layer, clipmask) as d:
            for p in path:
                d('circle', p, r)


def rivet(P, c, r=5.5):
    """A thread-knot pivot: a ring of thicker leather + dark knot."""
    P.add('ink', 'circle', c, r)
    P.add('hole', 'circle', c, r * 0.28, v=0)


# =========================================================================== whale

WH_UP = [(1052, 600), (1042, 528), (1006, 468), (944, 420), (855, 378), (748, 328), (640, 268),
         (535, 206), (432, 150), (335, 108), (262, 86), (212, 84)]
WH_LO = [(196, 140), (250, 186), (325, 262), (402, 360), (488, 462), (585, 562), (688, 648),
         (792, 712), (888, 742), (966, 726), (1024, 676)]
F1 = [(1000, 497), (900, 468), (800, 428), (700, 376), (600, 318), (500, 258), (400, 196), (300, 140), (220, 108)]
F2 = [(985, 540), (880, 510), (780, 478), (690, 430), (590, 375), (490, 315), (390, 250), (290, 182), (210, 132)]
COLLAR = [(905, 380), (885, 460), (862, 540), (838, 620), (812, 720), (800, 800)]
FIN_PIVOT = (842, 700)
FLUKE_PIVOT = (206, 112)
EYE = (893, 585)


def build_whale(seed=1):
    rng = np.random.default_rng(seed)
    P = Part('whale', (150, 20, 1078, 860), ss=3, seed=seed)
    outline = cr(WH_UP + WH_LO, 14, closed=True)
    P.add('leather', 'poly', outline)

    # crown of flame-tongues on the forehead
    for i, (bx, by, ang, ln) in enumerate([(985, 452, -40, 70), (955, 430, -62, 92), (918, 412, -80, 104),
                                           (880, 397, -98, 88), (845, 382, -114, 66)]):
        a = np.radians(ang)
        d = np.array([np.cos(a), np.sin(a)])
        nrm = np.array([-d[1], d[0]])
        pts = [np.array([bx, by]) - d * 10, np.array([bx, by]) + d * ln * 0.45 + nrm * 8,
               np.array([bx, by]) + d * ln * 0.8 - nrm * 4, np.array([bx, by]) + d * ln + nrm * 9]
        path = cr(pts, 12)
        P.add('leather', 'rib', path, 26, 2)
        P.paint('red' if i % 2 else 'saffron', 'rib', path, 26, 2)
        P.add('hole', 'rib', resample(path[4:-6], 2), 4.0, 1.0)
    # barbels: two long whiskers streaming back under the jaw
    barbels = [cr([(1040, 640), (1020, 700), (985, 760), (935, 805), (880, 830), (845, 822)], 12),
               cr([(1012, 668), (985, 720), (950, 770), (905, 800), (872, 805)], 12)]
    for b in barbels:
        P.add('leather', 'rib', b, 9, 2.5)

    sil = P.np('leather')
    D = P.dist_inside()

    # ---- regions (bool masks at ss)
    head = P.region('poly', far_side(COLLAR, 'right'))
    headm = np.asarray(head) > 127
    back = (np.asarray(P.region('poly', far_side(F1, 'up'))) > 127) & sil & ~headm
    belowF2 = (np.asarray(P.region('poly', far_side(F2, 'down'))) > 127) & sil & ~headm
    stripe = sil & ~back & ~belowF2 & ~headm
    city = belowF2 & (D > 34)
    rim = belowF2 & (D <= 34)

    # ---- base dyes
    P.paint_mask('indigo', P.from_np(back))
    P.paint_mask('jade', P.from_np(stripe))
    P.paint_mask('saffron', P.from_np(rim))
    P.paint_mask('indigo', P.from_np(city))
    # head: indigo crown, saffron throat below mouth, red lips
    mouth = cr([(1050, 618), (1012, 645), (960, 660), (905, 660), (862, 645), (842, 628)], 10)
    headtop = headm & sil
    P.paint_mask('indigo', P.from_np(headtop & (np.asarray(P.region('poly', far_side(mouth, 'up'))) > 127)))
    throat = headtop & (np.asarray(P.region('poly', far_side(mouth, 'down'))) > 127)
    P.paint_mask('saffron', P.from_np(throat))
    for b in barbels:
        P.paint('red', 'rib', b, 9, 2.5)

    # ---- edge treatment: ink border, then a punched dotted line inside it
    P.merge('ink', P.from_np(sil & (D < 4.5)))
    inner = inset_path(P, outline, 9.5, sil)
    dotted(P, 'hole', inner, 7.0, 1.35, P.from_np(D > 7.5))

    # ---- back: fish-scale arcs aligned along the body
    ax = np.array([-0.83, -0.56])
    pr = np.array([0.56, -0.83])
    th = np.degrees(np.arctan2(ax[1], ax[0]))
    backclip = P.from_np(back & (D > 13))
    with P.clip('hole', backclip) as d:
        for i in range(-10, 46):
            for j in range(-14, 14):
                c = np.array([600, 330]) + ax * (i * 24 + (j % 2) * 12) + pr * j * 17
                d('line', arc(c, 13, th - 72, th + 72, 14), CARVE)
                if (i + j) % 3 == 0:
                    d('circle', c + ax * 4, 1.6)
    # row of coin holes along the dorsal edge band
    # ---- stripe: chain of quatrefoils
    path = resample(cr([(965, 522), (880, 492), (785, 455), (690, 405), (595, 348), (495, 288), (395, 224), (300, 160), (232, 124)], 12), 19)
    stripeclip = P.from_np(stripe & (D > 8))
    with P.clip('hole', stripeclip) as d:
        for k, p in enumerate(path):
            for a in range(4):
                aa = np.radians(a * 90 + 45 + th)
                d('circle', p + 4.2 * np.array([np.cos(aa), np.sin(aa)]), 2.6)
    with P.clip('ink', stripeclip) as d:
        for p in path:
            d('circle', p, 1.5)
    # carved lines on the stripe borders (dashed so the leather stays in one piece)
    for curve, dd in ((F1, 0), (F2, 0)):
        seg = resample(cr(curve, 10), 2)
        with P.clip('hole', P.from_np(sil & (D > 9) & ~headm)) as d:
            for s in range(0, len(seg) - 12, 14):
                d('line', seg[s:s + 11], CARVE)

    # ---- belly rim: ventral pleats (carved grooves along the belly)
    lo_path = cr(WH_LO, 14)
    rimclip = P.from_np(rim & (D > 7.0))
    with P.clip('hole', rimclip) as d:
        for k, dd in enumerate([11, 17, 23, 29]):
            op = inset_path(P, lo_path, dd, sil)
            op = resample(op, 2)
            ph = (k * 7) % 20
            for s in range(ph, len(op) - 16, 22):
                d('line', op[s:s + 17], CARVE * 1.05)

    # ---- city in the belly
    build_city(P, city, rng)

    # ---- head ornament
    # mouth: ink lip line + carved line above + baleen comb
    P.add('ink', 'rib', resample(mouth, 2), 5.0, 3.0)
    P.add('hole', 'line', offset(resample(mouth[2:-2], 2), -6), CARVE)
    with P.clip('hole', P.from_np(throat & (D > 8))) as d:
        mm = resample(mouth[3:-6], 6)
        for p, n in zip(mm, normals(mm)):
            d('line', [p + n * 7, p + n * 15], 1.2)
        # throat pleats
        for k, dd in enumerate([26, 38, 50]):
            op = resample(offset(mouth, dd), 2)
            for s in range((k * 5) % 16, len(op) - 12, 16):
                d('line', op[s:s + 11], CARVE)
    # cheek cloud-scroll
    for c, r, a0 in [((975, 548), 22, 0), ((1005, 510), 13, 180)]:
        sp = spiral(c, r, 2, a0, a0 + 640, 120)
        P.add('hole', 'line', sp, CARVE)
        P.add('hole', 'line', spiral(c, r + 5, 6, a0 + 20, a0 + 560, 100), CARVE * 0.9)
    # brow flame over the eye
    brow = cr([(850, 560), (872, 545), (900, 540), (925, 548), (945, 535), (952, 515)], 10)
    P.add('ink', 'rib', brow, 7, 2)
    P.add('hole', 'line', offset(brow, -6)[4:], CARVE)
    # the eye: almond, carved rim, saffron iris, ink pupil, punched catch-light
    eye = np.array(EYE, float)
    t = np.linspace(0, 2 * np.pi, 80)
    alm = np.c_[eye[0] + 24 * np.cos(t), eye[1] + 13 * np.sin(t) * (1 - 0.25 * np.cos(t))]
    alm = rot(alm, eye, -12)
    P.add('hole', 'poly', alm)
    P.add('hole', 'poly', rot(np.c_[eye[0] + 20.5 * np.cos(t), eye[1] + 10 * np.sin(t)], eye, -12), v=0)
    P.paint('saffron', 'circle', eye, 10)
    P.add('ink', 'circle', eye + (2, 0), 6)
    P.add('hole', 'circle', eye + (4, -2), 1.9)
    # collar: a scalloped carved line between head and body
    col = resample(cr(COLLAR[:-1], 10), 2)
    with P.clip('hole', P.from_np(sil & (D > 9))) as d:
        for s in range(0, len(col) - 10, 13):
            d('line', col[s:s + 10], CARVE)
        for p, n in zip(resample(col, 13), normals(resample(col, 13))):
            d('circle', p - n * 9, 2.2)
    # barbel decoration
    for b in barbels:
        dotted(P, 'hole', b[6:-8], 9, 1.0)
    # fin pivot reinforcement + tail pivot
    rivet(P, FIN_PIVOT, 6)
    rivet(P, FLUKE_PIVOT, 5)
    # gentle cockle: the barbels' tips curl off the screen a little
    P.finalize()
    ly, lx = np.mgrid[0:P.h, 0:P.w]
    X = lx + P.x0; Y = ly + P.y0
    P.lift = (np.clip((Y - 720) / 110, 0, 1) * np.clip((X - 840) / 200, 0, 1)).astype(np.float32) * 0.0
    return P


def build_city(P, city, rng):
    ss = P.ss
    # column extents of the city region at 1x
    cm = np.asarray(Image.fromarray(city.astype(np.uint8) * 255).resize((P.w, P.h), Image.BOX)) > 200
    cols = np.where(cm.any(0))[0]
    top = np.full(P.w, np.nan); bot = np.full(P.w, np.nan)
    for x in cols:
        ys = np.where(cm[:, x])[0]
        top[x] = ys.min() + P.y0; bot[x] = ys.max() + P.y0
    def colx(x):
        return int(np.clip(x - P.x0, 0, P.w - 1))
    cityimg = P.from_np(city)
    # stars & a moon in the belly's night sky
    moon = (515, 385)
    with P.clip('hole', cityimg) as d:
        for _ in range(260):
            x = rng.uniform(250, 850); y = rng.uniform(200, 700)
            d('circle', (x, y), rng.choice([0.8, 1.0, 1.2, 1.6]))
        d('circle', moon, 21)
    P.paint('indigo', 'circle', (moon[0] + 9, moon[1] - 5), 18)
    P.add('hole', 'circle', (moon[0] + 9, moon[1] - 5), 18, v=0)
    xmin, xmax = cols.min() + P.x0 + 4, cols.max() + P.x0 - 4

    def building(x, bw, g, h, color, kind):
        x1 = x + bw
        body = [(x, g + 4), (x, g - h), (x1, g - h), (x1, g + 4)]
        roof_h = rng.uniform(6, 11)
        ov = rng.uniform(3, 6)
        roof = cr([(x - ov, g - h + 1), (x - ov * 0.4, g - h - 2), (x + bw * 0.5, g - h - roof_h),
                   (x1 + ov * 0.4, g - h - 2), (x1 + ov, g - h + 1)], 6)
        if kind == 'flat':
            roof = np.array([(x - 1, g - h + 1), (x - 1, g - h - 3), (x1 + 1, g - h - 3), (x1 + 1, g - h + 1)])
        foot = np.vstack([body, roof])
        # clear old windows/stars under this building
        P.add('hole', 'poly', body, v=0)
        P.add('hole', 'poly', roof, v=0)
        P.paint(color, 'poly', body)
        P.paint('red' if color != 'red' else 'saffron', 'poly', roof)
        P.add('ink', 'poly', roof, v=0)
        P.add('ink', 'line', roof, 1.6)
        # carved outline on the walls (sides + under the eave)
        P.add('hole', 'line', [(x + 1.2, g - 1), (x + 1.2, g - h + 2.5), (x1 - 1.2, g - h + 2.5), (x1 - 1.2, g - 1)], 1.15)
        # windows
        ww, wh = rng.choice([(2.6, 3.4), (3.0, 4.2), (2.4, 2.8)])
        gx = ww + rng.uniform(2.2, 3.6)
        gy = wh + rng.uniform(2.6, 4.2)
        nx = int((bw - 6) // gx)
        ny = int((h - 8) // gy)
        if nx < 1 or ny < 1:
            return
        ox = x + (bw - nx * gx + (gx - ww)) / 2
        arched = rng.random() < 0.3
        for iy in range(ny):
            for ix in range(nx):
                if rng.random() < 0.12:
                    continue
                wx = ox + ix * gx
                wy = g - 4 - (iy + 1) * gy
                if arched:
                    P.add('hole', 'poly', [(wx, wy + wh), (wx, wy + 1.2), (wx + ww / 2, wy - 0.4), (wx + ww, wy + 1.2), (wx + ww, wy + wh)])
                else:
                    P.add('hole', 'poly', [(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)])

    def pagoda(xc, g, h, color):
        tiers = rng.integers(3, 6)
        bw = rng.uniform(22, 32)
        th = h / (tiers + 0.6)
        y = g
        for k in range(tiers):
            w_ = bw * (1 - 0.13 * k)
            x = xc - w_ / 2
            body = [(x, y + 2), (x, y - th + 3), (x + w_, y - th + 3), (x + w_, y + 2)]
            P.add('hole', 'poly', body, v=0)
            P.paint(color, 'poly', body)
            ov = 7
            roof = cr([(x - ov, y - th + 6), (x - ov + 2, y - th + 2), (xc, y - th - 2), (x + w_ + ov - 2, y - th + 2), (x + w_ + ov, y - th + 6)], 6)
            P.add('hole', 'poly', np.vstack([roof, roof[::-1] + (0, 2.5)]), v=0)
            P.paint('red', 'rib', roof, 3.6, 3.6)
            P.add('ink', 'line', roof, 1.2)
            # arched windows in a row
            n = max(1, int((w_ - 6) / 6))
            for i in range(n):
                wx = x + (w_ - n * 6) / 2 + i * 6 + 1.5
                wy = y - th * 0.62
                P.add('hole', 'poly', [(wx, wy + 5.5), (wx, wy + 1.5), (wx + 1.5, wy), (wx + 3, wy + 1.5), (wx + 3, wy + 5.5)])
            y -= th
        P.add('ink', 'line', [(xc, y + 2), (xc, y - th * 0.9)], 1.3)
        P.add('hole', 'circle', (xc, y - th * 0.5), 1.4)

    # back row (higher ground, taller, red) then front row (saffron)
    for row in range(2):
        x = xmin + rng.uniform(0, 10)
        while x < xmax - 12:
            bw = rng.uniform(14, 30) if row == 0 else rng.uniform(16, 34)
            xa, xb = colx(x), colx(x + bw)
            if np.isnan(bot[xa:xb + 1]).any():
                x += 4
                continue
            g = np.nanmin(bot[xa:xb + 1]) - (16 if row == 0 else 2)
            lim = np.nanmax(top[xa:xb + 1]) + 12
            avail = g - lim
            # keep the moon clear
            if abs(x + bw / 2 - moon[0]) < 40:
                avail = min(avail, g - (moon[1] + 30))
            if avail < 16:
                x += bw * 0.5
                continue
            if row == 0:
                hgt = avail * rng.uniform(0.55, 0.95)
            else:
                hgt = min(avail - 10, rng.uniform(22, 62))
            if hgt < 12:
                x += bw * 0.5
                continue
            if row == 0 and rng.random() < 0.22 and avail > 70:
                pagoda(x + bw / 2, g, hgt, 'saffron')
                x += 34 + rng.uniform(2, 6)
                continue
            color = 'red' if row == 0 else rng.choice(['saffron', 'saffron', 'jade'])
            building(x, bw, g, hgt, color, rng.choice(['eave', 'eave', 'flat']))
            x += bw + rng.uniform(2.5, 7)
    # a little arched bridge/stair line along the front row ground
    gpath = []
    for x in np.arange(xmin + 4, xmax - 4, 3):
        xi = colx(x)
        if not np.isnan(bot[xi]):
            gpath.append((x, bot[xi] - 1))
    gpath = np.array(gpath)
    P.paint('red', 'rib', gpath, 3.0, 3.0)
    for s in range(0, len(gpath) - 3, 3):
        P.add('hole', 'circle', gpath[s] - (0, 0.2), 0.7)


# =========================================================================== fin & flukes

def build_fin(seed=2):
    P = Part('fin', (440, 630, 905, 1130), ss=3, seed=seed)
    piv = np.array(FIN_PIVOT, float)
    spine = cr([piv, (790, 790), (720, 895), (650, 985), (590, 1060), (565, 1095)], 14)
    spine = resample(spine, 2)
    n = len(spine)
    s = np.linspace(0, 1, n)
    N = normals(spine)
    wl = 34 * (1 - s) ** 0.55 + 6 * np.sin(np.pi * s) + 2
    wr = 26 * (1 - s) ** 0.7 + 14 * np.sin(np.pi * s) ** 1.5 + 1.5
    bumps = 5.5 * np.abs(np.sin(s * np.pi * 10)) * (s > 0.08) * (1 - s)
    left = spine + N * (wl + bumps)[:, None]
    right = spine - N * wr[:, None]
    outline = np.vstack([left, right[::-1]])
    P.add('leather', 'poly', outline)
    P.add('leather', 'circle', piv, 30)
    sil = P.np('leather')
    D = P.dist_inside()
    P.paint_mask('jade', P.from_np(sil))
    P.paint('indigo', 'poly', np.vstack([spine + N * (wl * 0.15)[:, None], (spine - N * wr[:, None])[::-1]]))
    P.merge('ink', P.from_np(sil & (D < 4)))
    # bones: carved lines along the fin
    clipm = P.from_np(sil & (D > 6))
    with P.clip('hole', clipm) as d:
        for f in (-0.55, -0.1, 0.35):
            w = np.where(f < 0, wr, wl)
            path = spine + N * (f * w)[:, None]
            for a in range(8, n - 20, 30):
                d('line', path[a:a + 24], CARVE)
        # tubercle dots on the leading edge
        for k in range(1, 10):
            i = int((k + 0.5) / 10 * (n - 1))
            if s[i] < 0.08:
                continue
            d('circle', spine[i] + N[i] * (wl[i] - 3 + bumps[i] * 0.4), 2.4)
        # crescents on the trailing side
        for a in range(30, n - 30, 26):
            c = spine[a] - N[a] * wr[a] * 0.62
            d('line', arc(c, 4.5, 0, 180, 10), 1.1)
    rivet(P, piv, 6.5)
    P.finalize()
    # tip lifts away from the screen
    ly, lx = np.mgrid[0:P.h, 0:P.w]
    X = lx + P.x0; Y = ly + P.y0
    dist = np.hypot(X - piv[0], Y - piv[1])
    P.lift = np.clip((dist - 120) / 330, 0, 1).astype(np.float32) ** 1.3
    return P


def build_flukes(seed=3):
    P = Part('flukes', (-180, -190, 380, 360), ss=3, seed=seed)
    piv = np.array(FLUKE_PIVOT, float)
    a = np.array([-0.82, -0.57]); p = np.array([0.57, -0.82])
    uv = [(-46, 24), (0, 26), (32, 70), (70, 132), (112, 190), (138, 222), (124, 170), (112, 118), (104, 64),
          (118, 22), (110, 0), (118, -22), (104, -64), (112, -118), (124, -170), (138, -222), (112, -190),
          (70, -132), (32, -70), (0, -26), (-46, -24)]
    pts = [piv + u * a + v * p for u, v in uv]
    outline = cr(pts, 10, closed=True)
    P.add('leather', 'poly', outline)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('indigo', P.from_np(sil))
    # jade inner lobes
    for sgn in (1, -1):
        lobe = [piv + u * a + sgn * v * p for u, v in [(30, 20), (60, 70), (98, 150), (118, 196), (106, 120), (90, 50), (60, 18)]]
        P.paint('jade', 'poly', cr(lobe, 8, closed=True))
    P.merge('ink', P.from_np(sil & (D < 4)))
    with P.clip('hole', P.from_np(sil & (D > 6))) as d:
        for sgn in (1, -1):
            for k in range(7):
                ang = 18 + k * 11
                v0 = np.array([np.cos(np.radians(ang)), np.sin(np.radians(ang))])
                st = piv + a * 20 + (a * v0[0] + sgn * p * v0[1]) * 18
                en = piv + a * 20 + (a * v0[0] + sgn * p * v0[1]) * 175
                path = resample([st, en], 2)
                for q in range(0, len(path) - 10, 13):
                    d('line', path[q:q + 9], CARVE)
    rivet(P, piv, 6)
    P.finalize()
    ly, lx = np.mgrid[0:P.h, 0:P.w]
    X = lx + P.x0; Y = ly + P.y0
    P.lift = np.clip((np.hypot(X - piv[0], Y - piv[1]) - 60) / 180, 0, 1).astype(np.float32)
    return P


# =========================================================================== waves

def build_wave(name, top, bottom, spacing, h, seed, main, alt, phase=0.0, lower_wavy=True):
    rng = np.random.default_rng(seed)
    P = Part(name, (-180, top - 70, 1260, bottom + 40), ss=3, seed=seed)
    xs = np.arange(-160 + phase, 1260, spacing)
    edge = []
    curls = []
    for i, xc in enumerate(xs):
        hh = h * rng.uniform(0.8, 1.15)
        sp = spacing
        edge += [(xc - 0.5 * sp, top + hh), (xc - 0.28 * sp, top + 0.72 * hh), (xc - 0.08 * sp, top + 0.2 * hh), (xc + 0.06 * sp, top + 0.25 * hh)]
        curls.append((xc, hh))
    edge = cr(edge, 8)
    # lower edge
    if lower_wavy:
        lo = [(x, bottom - 18 * np.sin(x / spacing * 2 * np.pi + seed)) for x in np.arange(1260, -181, -40)]
    else:
        lo = [(1260, bottom + 40), (-180, bottom + 40)]
    body = np.vstack([edge, lo])
    P.add('leather', 'poly', body)
    for xc, hh in curls:
        R = 0.36 * hh
        c = np.array([xc + 0.10 * spacing, top + 0.42 * hh])
        sp_ = spiral(c, R * 1.08, R * 0.25, 170, 520, 90)
        P.add('leather', 'rib', sp_, R * 0.7, R * 0.2)
        # foam claws flung forward off the crest
        for k, ang in enumerate([-60, -30, 0, 28]):
            aa = np.radians(ang)
            base = c + R * 1.25 * np.array([np.cos(aa), np.sin(aa)])
            dirv = np.array([np.cos(aa + 0.5), np.sin(aa + 0.5)])
            tip = base + dirv * R * (0.55 + 0.1 * k)
            claw = cr([base - dirv * 4, base + dirv * R * 0.3 + np.array([-dirv[1], dirv[0]]) * 2, tip], 8)
            P.add('leather', 'rib', claw, R * 0.28, 0.8)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask(main, P.from_np(sil))
    # alt colour on the lower half
    P.paint_mask(alt, P.from_np(sil & (np.asarray(P.region('poly', far_side([(-200, top + h + 55), (1300, top + h + 55)], 'down'))) > 127)))
    # saffron curls
    for xc, hh in curls:
        R = 0.36 * hh
        c = np.array([xc + 0.10 * spacing, top + 0.42 * hh])
        P.paint('saffron', 'circle', c, R * 1.25)
    P.merge('ink', P.from_np(sil & (D < 3.6)))
    for xc, hh in curls:
        R = 0.36 * hh
        c = np.array([xc + 0.10 * spacing, top + 0.42 * hh])
        P.add('hole', 'line', spiral(c, R * 0.95, R * 0.12, 175, 520, 70), CARVE)
        P.add('hole', 'circle', c + (R * 0.05, R * 0.05), 1.6)
    # sea-water pattern: nested arc-scales in staggered rows
    clipm = P.from_np(sil & (D > 7))
    r0 = 15
    with P.clip('hole', clipm) as d:
        row = 0
        y = top + h * 0.95
        while y < bottom + 40:
            off = (row % 2) * r0
            for x in np.arange(-180 + off, 1270, 2 * r0):
                c = (x, y)
                for k, rr in enumerate((r0 - 1.5, r0 * 0.68, r0 * 0.38)):
                    d('line', arc(c, rr, 195, 345, 18), CARVE)
                d('circle', (x, y - 1), 1.3)
            y += r0 * 0.95
            row += 1
    # a carved line following the crest edge
    ed = resample(offset(edge, 9), 2)
    with P.clip('hole', P.from_np(sil & (D > 6))) as d:
        for s in range(0, len(ed) - 12, 15):
            d('line', ed[s:s + 11], CARVE)
    P.finalize()
    return P


# =========================================================================== boat & rower

BOAT_C = (335, 1255)


def build_boat(seed=4):
    rng = np.random.default_rng(seed)
    P = Part('boat', (190, 1140, 480, 1290), ss=4, seed=seed)
    gun = cr([(208, 1214), (226, 1228), (300, 1236), (380, 1233), (436, 1220), (462, 1196)], 10)
    keel = cr([(470, 1194), (452, 1222), (410, 1252), (340, 1266), (270, 1262), (228, 1244), (204, 1212)], 10)
    hull = np.vstack([gun, keel])
    P.add('leather', 'poly', hull)
    # canopy arch of woven matting
    can = cr([(298, 1236), (304, 1208), (330, 1191), (362, 1189), (390, 1204), (398, 1234)], 10)
    P.add('leather', 'poly', can)
    # lantern pole & lantern at the prow
    P.add('leather', 'line', [(450, 1210), (458, 1166), (470, 1160)], 2.2)
    P.add('leather', 'circle', (471, 1176), 7.5, 9.5)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('red', P.from_np(sil))
    band = cr([(206, 1215), (228, 1232), (300, 1241), (380, 1238), (438, 1226), (466, 1198)], 10)
    P.paint('saffron', 'rib', band, 11, 11)
    P.paint('jade', 'poly', can)
    P.merge('ink', P.from_np(sil & (D < 2.2)))
    # diamond lattice in the saffron band
    bp = resample(band[2:-2], 9)
    for p in bp:
        P.add('hole', 'poly', [(p[0], p[1] - 3.2), (p[0] + 2.6, p[1]), (p[0], p[1] + 3.2), (p[0] - 2.6, p[1])])
    # plank lines
    for dd in (16, 23):
        pl = resample(offset(band, dd), 2)
        for s in range(0, len(pl) - 10, 13):
            P.add('hole', 'line', pl[s:s + 10], 1.0)
    # woven canopy lattice
    with P.clip('hole', P.from_np((np.asarray(P.region('poly', can)) > 127) & (D > 3))) as d:
        for x in np.arange(296, 404, 6):
            for y in np.arange(1186, 1240, 6):
                o = 3 if (int((y - 1186) / 6) % 2) else 0
                d('poly', [(x + o, y - 1.6), (x + o + 1.8, y), (x + o, y + 1.6), (x + o - 1.8, y)])
    # lantern glow window
    P.add('hole', 'circle', (471, 1176), 4.2, 6.0)
    P.add('ink', 'line', [(471, 1168), (471, 1185)], 0.9)
    rivet(P, (262, 1230), 3.0)
    P.finalize()
    return P


def build_rower(seed=5):
    P = Part('rower', (225, 1110, 315, 1245), ss=4, seed=seed)
    # robe
    robe = cr([(256, 1166), (250, 1190), (247, 1214), (250, 1232), (280, 1232), (282, 1212), (279, 1188), (275, 1166)], 8, closed=True)
    P.add('leather', 'poly', robe)
    P.add('leather', 'line', [(256, 1230), (254, 1240)], 3)
    P.add('leather', 'line', [(273, 1230), (277, 1240)], 3)
    # head looking up and to the right
    P.add('leather', 'circle', (268, 1156), 8.5, 9.5)
    # hat
    hat = [(240, 1150), (266, 1128), (300, 1141), (298, 1145), (268, 1142), (242, 1154)]
    P.add('leather', 'poly', hat)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('indigo', P.from_np(sil))
    P.paint('saffron', 'poly', hat)
    P.paint('red', 'poly', [(250, 1206), (282, 1206), (282, 1216), (249, 1216)])
    # face: carved open profile, Chinese-puppet style
    face = cr([(272, 1149), (277, 1150), (279, 1155), (277, 1158), (279, 1161), (276, 1165)], 6)
    P.add('hole', 'poly', np.vstack([face, [(268, 1163), (267, 1151)]]))
    P.add('ink', 'circle', (274, 1155), 0.9)
    P.merge('ink', P.from_np(sil & (D < 1.6)))
    for y in (1182, 1196):
        P.add('hole', 'line', [(254, y), (278, y + 2)], 0.9)
    for p in [(262, 1222), (270, 1222)]:
        P.add('hole', 'circle', p, 1.4)
    P.add('hole', 'line', [(250, 1149), (288, 1142)], 0.9)
    P.finalize()
    return P


ROWER_SHOULDER = (270, 1172)
OARLOCK = (222, 1232)


def build_arm(seed=6):
    P = Part('arm', (240, 1155, 320, 1210), ss=4, seed=seed)
    arm = cr([ROWER_SHOULDER, (284, 1183), (300, 1188)], 8)
    P.add('leather', 'rib', arm, 7.0, 4.5)
    P.add('leather', 'circle', (301, 1187), 3.6)
    P.add('leather', 'circle', ROWER_SHOULDER, 5)
    P.paint_mask('indigo', P.L('leather'))
    P.paint('saffron', 'circle', (301, 1187), 3.6)
    P.add('hole', 'line', arm[2:-3], 0.9)
    rivet(P, ROWER_SHOULDER, 2.6)
    P.finalize()
    return P


def build_oar(seed=7):
    P = Part('oar', (90, 1160, 320, 1330), ss=4, seed=seed)
    hand = np.array([300, 1188.0]); lock = np.array(OARLOCK, float)
    d = (lock - hand) / np.linalg.norm(lock - hand)
    blade_end = hand + d * 205
    P.add('leather', 'line', [hand - d * 6, hand + d * 150], 3.0)
    blade = ribbon(resample([hand + d * 135, blade_end], 2), 4, 13)
    P.add('leather', 'poly', blade)
    P.paint_mask('saffron', P.L('leather'))
    P.add('ink', 'line', [hand - d * 6, hand + d * 135], 1.4)
    P.add('hole', 'line', resample([hand + d * 150, blade_end - d * 8], 2), 1.1)
    P.finalize()
    return P


# =========================================================================== clouds

def build_cloud(name, c, scale, seed, color='saffron', flip=False):
    rng = np.random.default_rng(seed)
    c = np.array(c, float)
    sgn = -1 if flip else 1
    P = Part(name, (c[0] - 220 * scale, c[1] - 120 * scale, c[0] + 220 * scale, c[1] + 120 * scale), ss=3, seed=seed)
    heads = [((0, 0), 40), ((52, -18), 31), ((-48, 12), 30), ((22, 30), 24)]
    for (dx, dy), r in heads:
        P.add('leather', 'circle', c + np.array([sgn * dx, dy]) * scale, r * scale)
    tail = cr([c + np.array([sgn * -40, 30]) * scale, c + np.array([sgn * -110, 52]) * scale,
               c + np.array([sgn * -170, 40]) * scale, c + np.array([sgn * -200, 14]) * scale], 12)
    P.add('leather', 'rib', tail, 30 * scale, 4 * scale)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask(color, P.from_np(sil))
    P.merge('ink', P.from_np(sil & (D < 3.5)))
    clipm = P.from_np(sil & (D > 5))
    with P.clip('hole', clipm) as d:
        for (dx, dy), r in heads:
            cc = c + np.array([sgn * dx, dy]) * scale
            a0 = rng.uniform(0, 360)
            d('line', spiral(cc, r * scale * 0.78, 2, a0, a0 + sgn * 660, 120), CARVE)
            d('line', spiral(cc, r * scale * 0.62, 2, a0 + sgn * 40, a0 + sgn * 600, 110), CARVE * 0.9)
        tp = resample(tail, 7)
        for p in tp[2:-2]:
            d('circle', p, 1.7)
    for (dx, dy), r in heads[:2]:
        cc = c + np.array([sgn * dx, dy]) * scale
        P.paint('red', 'circle', cc, r * scale * 0.22)
    P.finalize()
    return P
