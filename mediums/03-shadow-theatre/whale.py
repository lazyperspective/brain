"""The whale-god: body with a terraced city in its belly, jointed pectoral fin and flukes."""
import numpy as np
from PIL import Image
from lib import Part, cr, resample, normals, ribbon, offset, spiral, arc, rot, fbm
from scene import far_side, inset_path, dotted, rivet, CARVE

SC = 1.0


def T(pts):
    p = np.asarray(pts, float)
    return p.copy()


WH_UP = T([(1050, 585), (1040, 495), (1002, 418), (936, 356), (848, 310), (740, 280), (622, 268), (502, 272),
           (392, 288), (295, 308), (222, 326), (172, 340)])
WH_LO = T([(170, 392), (226, 418), (318, 478), (425, 548), (545, 608), (668, 652), (790, 690), (900, 712),
           (980, 698), (1032, 655)])
COLLAR = T([(905, 335), (885, 425), (862, 515), (840, 605), (820, 690), (810, 770)])
MOUTH = T([(1048, 605), (1008, 640), (952, 660), (896, 660), (860, 645), (842, 625)])
EYE = T((893, 588))
FIN_PIVOT = (868, 684)
FLUKE_PIVOT = (168, 366)


def dorsal_offset(d):
    up = cr(WH_UP, 14)
    up = up[np.argsort(up[:, 0])]
    xs = np.arange(up[0, 0] + 30, up[-1, 0] - 20, 30)
    ys = np.interp(xs, up[:, 0], up[:, 1]) + d
    return np.c_[xs, ys]


def build_whale(seed=1):
    rng = np.random.default_rng(seed)
    P = Part('whale', (100, 220, 1076, 790), ss=3, seed=seed)
    outline = cr(np.vstack([WH_UP, WH_LO]), 14, closed=True)
    P.add('leather', 'poly', outline)
    sil = P.np('leather')
    D = P.dist_inside()

    F1 = dorsal_offset(60)
    F2 = dorsal_offset(90)
    head = np.asarray(P.region('poly', far_side(COLLAR, 'right'))) > 127
    back = (np.asarray(P.region('poly', far_side(F1, 'up'))) > 127) & sil & ~head
    belowF2 = (np.asarray(P.region('poly', far_side(F2, 'down'))) > 127) & sil & ~head
    stripe = sil & ~back & ~belowF2 & ~head
    city = belowF2 & (D > 30)
    rim = belowF2 & (D <= 30)
    above_mouth = np.asarray(P.region('poly', far_side(cr(MOUTH, 10), 'up'))) > 127
    headtop = head & sil & above_mouth
    throat = head & sil & ~above_mouth

    P.paint_mask('indigo', P.from_np(back))
    P.paint_mask('jade', P.from_np(stripe))
    P.paint_mask('red', P.from_np(rim))
    P.paint_mask('saffron', P.from_np(city))
    P.paint_mask('indigo', P.from_np(headtop))
    P.paint_mask('saffron', P.from_np(throat))

    # edge: ink border and a punched dotted line inside it
    P.merge('ink', P.from_np(sil & (D < 4.5 * P.wob())))
    inner = inset_path(P, outline, 10, sil)
    dotted(P, 'hole', inner, 7.5, 1.4, P.from_np(D > 7.5))

    # back: fish-scale arcs following the body
    ax = np.array([-0.99, 0.05]); ax /= np.linalg.norm(ax)
    pr = np.array([-ax[1], ax[0]])
    th = np.degrees(np.arctan2(ax[1], ax[0]))
    with P.clip('hole', P.from_np(back & (D > 13))) as d:
        for i in range(-30, 30):
            for j in range(-20, 20):
                c = np.array([600, 330]) + ax * (i * 25 + (j % 2) * 12.5) + pr * j * 17
                d('line', arc(c, 13.5, th - 70, th + 70, 14), CARVE)
                if (i + j) % 3 == 0:
                    d('circle', c + ax * 4.5, 1.6)
    # stripe: chain of quatrefoils + carved borders
    mid = (F1 + F2) / 2
    path = resample(cr(mid, 8), 20)
    sclip = P.from_np(stripe & (D > 8))
    with P.clip('hole', sclip) as d:
        for p in path:
            for a in range(4):
                aa = np.radians(a * 90 + 45)
                d('circle', p + 4.6 * np.array([np.cos(aa), np.sin(aa)]), 2.8)
    with P.clip('ink', sclip) as d:
        for p in path:
            d('circle', p, 1.6)
    with P.clip('hole', P.from_np(sil & (D > 9) & ~head)) as d:
        for curve in (F1 + (0, 3), F2 - (0, 3)):
            seg = resample(cr(curve, 10), 2)
            for s in range(0, len(seg) - 12, 15):
                d('line', seg[s:s + 11], CARVE)

    # belly rim: ventral pleats
    lo_path = cr(WH_LO, 14)
    with P.clip('hole', P.from_np(rim & (D > 7.0))) as d:
        for k, dd in enumerate([12, 18.5, 25]):
            op = resample(inset_path(P, lo_path, dd, sil), 2)
            for s in range((k * 7) % 20, len(op) - 16, 22):
                d('line', op[s:s + 17], CARVE)

    build_city(P, city, sil, D, rng)

    # ---- the head
    mouth = cr(MOUTH, 10)
    P.add('ink', 'rib', resample(mouth, 2), 6.0, 3.0)
    P.add('hole', 'line', offset(resample(mouth[6:-8], 2), -7), CARVE)
    with P.clip('hole', P.from_np(throat & (D > 8))) as d:
        mm = resample(mouth[8:-14], 6.5)
        for p, n in zip(mm, normals(mm)):
            d('line', [p + n * 8, p + n * 17], 1.25)
        for k, dd in enumerate([30, 43, 56, 69]):
            op = resample(offset(mouth, dd), 2)
            for s in range((k * 5) % 16, len(op) - 12, 16):
                d('line', op[s:s + 11], CARVE)
    # cheek cloud-scroll
    for c, r, a0 in [((975, 520), 24, 0), ((1008, 478), 14, 180)]:
        P.add('hole', 'line', spiral(c, r, 2, a0, a0 + 640, 120), CARVE)
        P.add('hole', 'line', spiral(c, r + 5, 6, a0 + 20, a0 + 560, 100), CARVE * 0.9)
    # brow
    brow = cr([(855, 562), (877, 548), (907, 542), (934, 550), (957, 536), (965, 514)], 10)
    P.add('ink', 'rib', brow, 8, 2)
    P.add('hole', 'line', offset(brow, -7)[4:], CARVE)
    # rows of punched dots following the crown of the head
    hclip = P.from_np(headtop & (D > 13))
    for dd, st, r in [(17, 8, 1.6), (27, 10, 1.15), (37, 13, 0.9)]:
        dotted(P, 'hole', inset_path(P, outline, dd, sil), st, r, hclip)
    # fine knife-hatching following the head's contour (keeps clear of eye and scrolls)
    ly, lx = np.mgrid[0:sil.shape[0], 0:sil.shape[1]]
    X = lx / P.ss + P.x0; Y = ly / P.ss + P.y0
    keep = (np.hypot(X - EYE[0], Y - EYE[1]) > 52) & (np.hypot(X - 975, Y - 520) > 40) & (np.hypot(X - 1008, Y - 478) > 26)
    del ly, lx, X, Y
    hclip2 = P.from_np(headtop & (D > 44) & keep)
    with P.clip('hole', hclip2) as d:
        for k, dd in enumerate([48, 60, 72, 84, 96]):
            ip = resample(inset_path(P, outline, dd, sil), 5.0 + k * 0.3)
            nn = normals(ip)
            for q, (p, n) in enumerate(zip(ip, nn)):
                if q % 9 == 8:
                    continue
                d('line', [p - n * 3.2, p + n * 3.2], 1.05)
    # the eye: the iris is cut right through, so the flame looks out of it
    eye = np.array(EYE, float)
    t = np.linspace(0, 2 * np.pi, 90)
    alm = rot(np.c_[eye[0] + 27 * np.cos(t), eye[1] + 15 * np.sin(t) * (1 - 0.25 * np.cos(t))], eye, -10)
    P.add('ink', 'poly', alm)
    P.paint('saffron', 'poly', rot(np.c_[eye[0] + 23 * np.cos(t), eye[1] + 11.5 * np.sin(t) * (1 - 0.25 * np.cos(t))], eye, -10))
    P.add('ink', 'poly', rot(np.c_[eye[0] + 23 * np.cos(t), eye[1] + 11.5 * np.sin(t) * (1 - 0.25 * np.cos(t))], eye, -10), v=0)
    P.add('hole', 'circle', eye + (2, 0), 10.5)
    P.add('hole', 'circle', eye + (2, 0), 4.2, 7.5, v=0)      # pupil left as leather...
    P.add('ink', 'circle', eye + (2, 0), 4.2, 7.5)
    P.add('hole', 'line', [eye + (2, -11), eye + (2, 11)], 1.0, v=0)  # ...held by two thin bridges
    P.add('ink', 'line', [eye + (2, -11), eye + (2, 11)], 1.0)
    P.add('hole', 'line', arc(eye, 31, 200, 340, 20), CARVE)
    # collar: carved line + necklace of coins
    col = resample(cr(COLLAR[:-1], 10), 2)
    with P.clip('hole', P.from_np(sil & (D > 9))) as d:
        for s in range(0, len(col) - 10, 13):
            d('line', col[s:s + 10], CARVE)
        cc = resample(col, 15)
        for p, n in zip(cc, normals(cc)):
            q = p + n * 10
            d('circle', q, 3.4)
    with P.clip('ink', P.from_np(sil & (D > 9))) as d:
        cc = resample(col, 15)
        for p, n in zip(cc, normals(cc)):
            q = p + n * 10
            d('poly', [q + (-1.3, -1.3), q + (1.3, -1.3), q + (1.3, 1.3), q + (-1.3, 1.3)])
    # a blowhole on the crown
    bh = np.array([948.0, 352.0])
    P.add('hole', 'line', arc(bh + (0, 10), 9, 200, 340, 16), CARVE * 1.2)
    rivet(P, FIN_PIVOT, 4.5)
    rivet(P, FLUKE_PIVOT, 6)
    P.finalize()
    return P


def build_city(P, city, sil, D, rng):
    cm = np.asarray(Image.fromarray(city.astype(np.uint8) * 255).resize((P.w, P.h), Image.BOX)) > 200
    cols = np.where(cm.any(0))[0]
    top = np.full(P.w, np.nan); bot = np.full(P.w, np.nan)
    for x in cols:
        ys = np.where(cm[:, x])[0]
        top[x] = ys.min() + P.y0; bot[x] = ys.max() + P.y0
    def cx(x):
        return int(np.clip(x - P.x0, 0, P.w - 1))
    def span(arr, x0, x1, fn):
        a = arr[cx(x0):cx(x1) + 1]
        return np.nan if np.isnan(a).all() else fn(a[~np.isnan(a)])
    cityimg = P.from_np(city)
    xmin, xmax = cols.min() + P.x0 + 3, cols.max() + P.x0 - 3

    # moon in the belly sky
    moonx = 470
    moony = span(top, moonx - 5, moonx + 5, np.max) + 34
    with P.clip('hole', cityimg) as d:
        for _ in range(90):
            x = rng.uniform(xmin, xmax); y = rng.uniform(250, 800)
            d('circle', (x, y), rng.choice([0.8, 0.9, 1.1, 1.5]))
        d('circle', (moonx, moony), 19)
    P.add('hole', 'circle', (moonx + 8, moony - 5), 16, v=0)

    def eave_roof(x, x1, y, oh, rh):
        w = x1 - x
        return cr([(x - oh, y + 1.5), (x - oh * 0.55, y - 1.5), (x + w * 0.2, y - rh * 0.75), (x + w * 0.5, y - rh),
                   (x1 - w * 0.2, y - rh * 0.75), (x1 + oh * 0.55, y - 1.5), (x1 + oh, y + 1.5)], 6)

    def clear(poly):
        P.add('hole', 'poly', poly, v=0)
        P.add('ink', 'poly', poly, v=0)

    def house(x, bw, g, h, wall):
        x1 = x + bw
        body = [(x, g + 3), (x, g - h), (x1, g - h), (x1, g + 3)]
        rh = rng.uniform(5, 9); oh = rng.uniform(3.5, 6)
        roof = eave_roof(x, x1, g - h, oh, rh)
        roofpoly = np.vstack([roof, roof[::-1] + (0, 3.2)])
        clear(body); clear(roofpoly)
        P.paint(wall, 'poly', body)
        P.paint('red', 'poly', roofpoly)
        P.add('ink', 'line', roof, 1.3)
        for q in range(1, int(bw / 4)):
            xx = x + q * 4
            P.add('hole', 'line', [(xx, g - h - rh * 0.55), (xx, g - h + 1)], 0.8)
        # dark pillars at the corners
        P.add('ink', 'line', [(x + 1.0, g), (x + 1.0, g - h + 2)], 1.6)
        P.add('ink', 'line', [(x1 - 1.0, g), (x1 - 1.0, g - h + 2)], 1.6)
        # lit windows, storey by storey
        kind = rng.choice(['sq', 'sq', 'tall', 'arch', 'round'])
        ww, wh = (3.6, 4.8) if kind != 'tall' else (2.6, 6.5)
        pitch = rng.uniform(6.0, 8.0) if kind != 'tall' else rng.uniform(5.0, 6.0)
        nx = max(1, int((bw - 5) // pitch))
        fl = 10.5
        ny = max(1, int((h - 9) // fl))
        ox = x + (bw - nx * pitch) / 2 + (pitch - ww) / 2
        dark = rng.random() < 0.15
        for iy in range(ny):
            wy = g - h + 5 + iy * fl
            if iy > 0:
                P.add('ink', 'line', [(x - 1.5, wy - 2.2), (x1 + 1.5, wy - 2.2)], 1.3)
            for ix in range(nx):
                if rng.random() < (0.55 if dark else 0.14):
                    continue
                wx = ox + ix * pitch
                if kind == 'round':
                    P.add('hole', 'circle', (wx + 1.8, wy + 2.4), 2.2)
                elif kind == 'arch':
                    P.add('hole', 'poly', [(wx, wy + wh + 1), (wx, wy + 1.7), (wx + ww / 2, wy), (wx + ww, wy + 1.7), (wx + ww, wy + wh + 1)])
                else:
                    P.add('hole', 'poly', [(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)])
                    if kind == 'sq':
                        P.add('hole', 'line', [(wx + ww / 2, wy), (wx + ww / 2, wy + wh)], 0.6, v=0)
        if bw > 14 and rng.random() < 0.6:
            dx = x + bw / 2
            P.add('hole', 'poly', [(dx - 2.3, g), (dx - 2.3, g - 6), (dx, g - 8), (dx + 2.3, g - 6), (dx + 2.3, g)])
        if rng.random() < 0.5:
            for lx in (x + 2, x1 - 2):
                P.add('ink', 'line', [(lx, g - h + 1), (lx, g - h + 4)], 0.7)
                P.add('hole', 'circle', (lx, g - h + 5.5), 1.5)

    def pagoda(xc, g, h):
        tiers = int(rng.integers(3, 6))
        bw = rng.uniform(22, 30)
        th = h / (tiers + 0.7)
        y = g
        for k in range(tiers):
            w_ = bw * (1 - 0.12 * k)
            x = xc - w_ / 2
            body = [(x, y + 2), (x, y - th + 4), (x + w_, y - th + 4), (x + w_, y + 2)]
            roof = eave_roof(x, x + w_, y - th + 4, 7, 5)
            rp = np.vstack([roof, roof[::-1] + (0, 3.4)])
            clear(body); clear(rp)
            P.paint('ink' if k % 2 == 0 else 'red', 'poly', body)
            P.paint('red', 'poly', rp)
            P.add('ink', 'line', roof, 1.2)
            n = max(1, int((w_ - 5) / 6))
            for i in range(n):
                wx = x + (w_ - n * 6) / 2 + i * 6 + 1.5
                wy = y - th * 0.68
                P.add('hole', 'poly', [(wx, wy + 6), (wx, wy + 1.6), (wx + 1.5, wy), (wx + 3, wy + 1.6), (wx + 3, wy + 6)])
            for lx in (x - 6, x + w_ + 6):
                P.add('hole', 'circle', (lx, y - th + 8), 1.3)
            y -= th
        P.add('ink', 'line', [(xc, y + 4), (xc, y - th * 1.0)], 1.4)
        for k in range(3):
            P.add('ink', 'circle', (xc, y - th * 0.25 - k * th * 0.22), 2.4 - 0.4 * k)

    TERR = 50
    nrows = 4
    for row in range(nrows - 1, -1, -1):
        x = xmin + rng.uniform(0, 14)
        lift = row * TERR + 3
        while x < xmax - 10:
            bw = rng.uniform(16, 38)
            b = span(bot, x, x + bw, np.min)
            tp = span(top, x, x + bw, np.max)
            if np.isnan(b) or np.isnan(tp):
                x += 5; continue
            g = b - lift
            lim = tp + 10
            if abs(x + bw / 2 - moonx) < 42:
                lim = max(lim, moony + 26)
            avail = g - lim
            if avail < 16:
                x += 6; continue
            if row >= 1 and rng.random() < 0.13 and avail > 80:
                pagoda(x + 15, g, min(avail - 6, rng.uniform(85, 150)))
                x += 36
                continue
            if rng.random() < 0.13 and avail > 34:
                r_ = rng.uniform(8, 12)
                tc = np.array([x + r_ + 2, g - r_ - 7])
                clear(np.array([(tc[0] - r_ - 1, g + 2), (tc[0] - r_ - 1, tc[1] - r_ - 1), (tc[0] + r_ + 1, tc[1] - r_ - 1), (tc[0] + r_ + 1, g + 2)]))
                P.add('ink', 'line', [(tc[0], g + 1), (tc[0], tc[1])], 2.0)
                for k in range(5):
                    a_ = np.radians(rng.uniform(0, 360)); rr = r_ * rng.uniform(0.35, 0.7)
                    P.paint('jade', 'circle', tc + rr * np.array([np.cos(a_), np.sin(a_)]), r_ * 0.62)
                P.paint('jade', 'circle', tc, r_ * 0.8)
                for k in range(7):
                    a_ = np.radians(rng.uniform(0, 360)); rr = r_ * rng.uniform(0.1, 0.75)
                    P.add('hole', 'circle', tc + rr * np.array([np.cos(a_), np.sin(a_)]), 1.1)
                x += 2 * r_ + 5
                continue
            hgt = min(avail - 6, rng.uniform(24, 58) + row * 4)
            if hgt < 14:
                x += 6; continue
            house(x, bw, g, hgt, rng.choice(['ink', 'ink', 'ink', 'red', 'indigo']))
            x += bw + rng.uniform(1.5, 5)
        # terrace wall under this row
        gp = []
        for xx in np.arange(xmin, xmax, 3):
            b = bot[cx(xx)]
            if not np.isnan(b) and (b - lift) - top[cx(xx)] > 8:
                gp.append((xx, b - lift + 4.5))
        if len(gp) > 3:
            gp = np.array(gp)
            clear(ribbon(gp, 3.6, 3.6))
            P.paint('ink', 'rib', gp, 3.6, 3.6)
        # strings of paper lanterns slung across the terrace
        for k in range(int(rng.integers(0, 3))):
            xa = rng.uniform(xmin + 20, xmax - 90); xb = xa + rng.uniform(40, 90)
            ya = bot[cx(xa)] - lift - rng.uniform(30, 60); yb = bot[cx(xb)] - lift - rng.uniform(30, 60)
            if np.isnan(ya) or np.isnan(yb):
                continue
            tt = np.linspace(0, 1, 30)
            sag = 9 * 4 * tt * (1 - tt)
            line = np.c_[xa + (xb - xa) * tt, ya + (yb - ya) * tt + sag]
            P.add('ink', 'line', line, 0.9)
            for q in range(2, 28, 4):
                P.add('hole', 'circle', line[q] + (0, 2.2), 1.5)
    # re-ink the terrace edges so the leather stays in one piece
    P.merge('ink', P.from_np(sil & (D < 4.5 * P.wob())))


# =========================================================================== fin & flukes

def build_fin(seed=2):
    piv = np.array(FIN_PIVOT, float)
    spine = cr([piv, (822, 778), (758, 872), (692, 955), (636, 1025), (610, 1062)], 14)
    spine = resample(spine, 2)
    box = (spine[:, 0].min() - 70, spine[:, 1].min() - 50, spine[:, 0].max() + 60, spine[:, 1].max() + 50)
    P = Part('fin', box, ss=3, seed=seed)
    n = len(spine)
    s = np.linspace(0, 1, n)
    N = normals(spine)
    wl = 38 * (1 - s) ** 0.55 + 8 * np.sin(np.pi * s) + 2
    wr = 28 * (1 - s) ** 0.7 + 16 * np.sin(np.pi * s) ** 1.5 + 1.5
    bumps = 6 * np.abs(np.sin(s * np.pi * 10)) * (s > 0.08) * (1 - s)
    outline = np.vstack([spine + N * (wl + bumps)[:, None], (spine - N * wr[:, None])[::-1]])
    P.add('leather', 'poly', outline)
    P.add('leather', 'circle', piv, 24)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('jade', P.from_np(sil))
    P.paint('indigo', 'poly', np.vstack([spine + N * (wl * 0.1)[:, None], (spine - N * wr[:, None])[::-1]]))
    P.merge('ink', P.from_np(sil & (D < 4 * P.wob())))
    with P.clip('hole', P.from_np(sil & (D > 6))) as d:
        for f in (-0.55, -0.12, 0.38):
            w = wr if f < 0 else wl
            path = spine + N * (f * w)[:, None]
            for a in range(18, n - 20, 30):
                d('line', path[a:a + 24], CARVE)
        for k in range(1, 10):
            i = int((k + 0.5) / 10 * (n - 1))
            if s[i] < 0.08:
                continue
            d('circle', spine[i] + N[i] * (wl[i] - 3 + bumps[i] * 0.4), 2.5)
        for a in range(34, n - 30, 26):
            c = spine[a] - N[a] * wr[a] * 0.66
            d('line', arc(c, 4.5, 0, 180, 10), 1.15)
    rivet(P, piv, 4.5)
    P.finalize()
    ly, lx = np.mgrid[0:P.h, 0:P.w]
    dist = np.hypot(lx + P.x0 - piv[0], ly + P.y0 - piv[1])
    P.lift = (np.clip((dist - 140) / 360, 0, 1) ** 1.3).astype(np.float32)
    return P


def build_flukes(seed=3):
    piv = np.array(FLUKE_PIVOT, float)
    a = np.array([-0.85, -0.53]); a /= np.linalg.norm(a)
    p = np.array([-a[1], a[0]])
    k = SC
    uv = [(-24, 27), (0, 28), (34, 74), (74, 140), (118, 200), (146, 236), (130, 178), (118, 124), (110, 66),
          (124, 22), (114, 0), (124, -22), (110, -66), (118, -124), (130, -178), (146, -236), (118, -200),
          (74, -140), (34, -74), (0, -28), (-24, -27)]
    pts = [piv + k * (u * a + v * p) for u, v in uv]
    pts = np.array(pts)
    box = (pts[:, 0].min() - 20, pts[:, 1].min() - 20, pts[:, 0].max() + 20, pts[:, 1].max() + 20)
    P = Part('flukes', box, ss=3, seed=seed)
    outline = cr(pts, 10, closed=True)
    P.add('leather', 'poly', outline)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('indigo', P.from_np(sil))
    for sgn in (1, -1):
        lobe = [piv + k * (u * a + sgn * v * p) for u, v in [(30, 22), (62, 74), (102, 158), (124, 206), (110, 126), (94, 52), (62, 20)]]
        P.paint('jade', 'poly', cr(lobe, 8, closed=True))
    P.merge('ink', P.from_np(sil & (D < 4 * P.wob())))
    with P.clip('hole', P.from_np(sil & (D > 6))) as d:
        for sgn in (1, -1):
            for q in range(7):
                ang = np.radians(18 + q * 11)
                v0 = a * np.cos(ang) + sgn * p * np.sin(ang)
                path = resample([piv + a * 22 + v0 * 20, piv + a * 22 + v0 * 205], 2)
                for r in range(0, len(path) - 10, 13):
                    d('line', path[r:r + 9], CARVE)
        d('line', arc(piv, 14, 0, 360, 60), CARVE)
    rivet(P, piv, 6)
    P.finalize()
    ly, lx = np.mgrid[0:P.h, 0:P.w]
    P.lift = np.clip((np.hypot(lx + P.x0 - piv[0], ly + P.y0 - piv[1]) - 70) / 200, 0, 1).astype(np.float32)
    return P


BLOWHOLE = (950.0, 366.0)


def build_spout(seed=8):
    """A filigree water-spout rising from the blowhole, holding up a flaming pearl."""
    bh = np.array(BLOWHOLE)
    P = Part('spout', (840, 120, 1080, 390), ss=3, seed=seed)
    left = cr([bh + (-4, 6), (938, 318), (926, 272), (906, 238), (882, 226), (868, 236), (874, 250), (888, 248)], 10)
    right = cr([bh + (4, 6), (962, 318), (978, 274), (1000, 242), (1024, 232), (1038, 244), (1030, 258), (1016, 254)], 10)
    jet = cr([bh + (0, 8), (950, 300), (951, 250), (952, 222)], 10)
    P.add('leather', 'rib', left, 13, 4)
    P.add('leather', 'rib', right, 13, 4)
    P.add('leather', 'rib', jet, 11, 7)
    pc = np.array([952.0, 196.0])
    P.add('leather', 'circle', pc, 22)
    flames = []
    for k in range(9):
        a = np.radians(-90 + (k - 4) * 26)
        dv = np.array([np.cos(a), np.sin(a)]); nv = np.array([-dv[1], dv[0]])
        ln = 26 if k % 2 == 0 else 18
        f = cr([pc + dv * 16, pc + dv * (20 + ln * 0.5) + nv * 4, pc + dv * (20 + ln) - nv * 3], 8)
        flames.append(f)
        P.add('leather', 'rib', f, 11, 1.5)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('jade', P.from_np(sil))
    for f in flames:
        P.paint('red', 'rib', f, 11, 1.5)
    P.paint('saffron', 'circle', pc, 22)
    P.merge('ink', P.from_np(sil & (D < 2.6 * P.wob())))
    P.add('hole', 'circle', pc, 11)
    P.add('hole', 'line', arc(pc, 16.5, 0, 360, 60), 1.1)
    for path in (left, right, jet):
        for p in resample(path, 9)[1:-2]:
            P.add('hole', 'circle', p, 1.5)
    for f in flames:
        P.add('hole', 'line', resample(f[3:-3], 1.5), 1.0)
    P.finalize()
    ly, lx = np.mgrid[0:P.h, 0:P.w]
    P.lift = np.clip((bh[1] - (ly + P.y0) - 60) / 140, 0, 1).astype(np.float32)
    return P
