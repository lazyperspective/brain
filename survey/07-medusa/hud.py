"""Analysis overlay: the machine tracks serpents, maps the face, warns about the
gaze, and its inset feeds turn to stone when she looks up."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import bust

W, H = 1080, 1350
SS = 2                     # supersampling for antialiased geometry
TAU = 2 * math.pi
NF = 240

FONT = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf'
FONTB = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf'
F_SM = ImageFont.truetype(FONT, 12)
F_MD = ImageFont.truetype(FONT, 13)
F_BD = ImageFont.truetype(FONTB, 13)
F_LG = ImageFont.truetype(FONTB, 16)

WHITE = (236, 240, 238)
GREY = (150, 156, 154)
DGREY = (92, 98, 96)
BLUE = (38, 70, 255)
BLUE_D = (24, 40, 150)

# ---------------------------------------------------------------- landmarks
def lpx(q):
    x, y = bust.local_px(q)
    return float(x), float(y)


LM = dict(
    eyeR=lpx((-0.100, 0.0, 0.31)), eyeL=lpx((0.100, 0.0, 0.31)),
    nose=lpx((0, -0.165, 0.45)), mouth=lpx((0, -0.27, 0.42)), chin=lpx((0, -0.44, 0.30)),
    brow=lpx((0, 0.07, 0.36)), hairline=lpx((0, 0.20, 0.33)), crown=lpx((0, 0.52, 0.0)),
    mouthL=lpx((-0.066, -0.27, 0.39)), mouthR=lpx((0.066, -0.27, 0.39)),
    noseb=lpx((0, -0.20, 0.40)), earR=lpx((-0.30, -0.05, 0.0)), earL=lpx((0.30, -0.05, 0.0)),
)
SHOULDER = (283.0, 937.0)


def gaze_to_viewer(e):
    """angle between her gaze and the line to the viewer, degrees."""
    s = e * e * (3 - 2 * e)
    return -43.0 * (1 - s) + (-0.4) * s


# ---------------------------------------------------------------- timeline
def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ramp(f, a, b):
    return smooth((f - a) / max(b - a, 1e-6))


def window(f, a, b, fade=6):
    return min(ramp(f, a, a + fade), 1 - ramp(f, b - fade, b))


LOCKS = [(14, 46, 13), (46, 80, 5), (80, 112, 11), (112, 146, 14)]   # (start, end, serpent index)
PETRIFY = [160, 168, 176, 184]           # inset i freezes at this frame
REBOOT = [204, 209, 214, 219]           # crumble lasts 16 frames -> all live by 235            # inset i crumbles and comes back live
INSET_ORDER = ['eye', 'serpA', 'shoulder', 'serpB']


def geometry_alpha(f):
    """construction geometry builds up, then unwinds before the loop restarts."""
    return min(ramp(f, 4, 40), 1 - ramp(f, 214, 238))


# ---------------------------------------------------------------- drawing helpers
class Canvas:
    def __init__(self):
        self.img = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def line(self, pts, col, a=1.0, w=1.0):
        if a <= 0.01:
            return
        p = [(x * SS, y * SS) for x, y in pts]
        self.d.line(p, fill=col + (int(255 * a),), width=max(1, int(round(w * SS))))

    def dashed(self, pts, col, a=1.0, w=1.0, dash=6, gap=5, offset=0.0):
        if a <= 0.01:
            return
        pts = np.asarray(pts, float)
        seg = np.diff(pts, axis=0)
        ln = np.hypot(seg[:, 0], seg[:, 1])
        cum = np.concatenate([[0], np.cumsum(ln)])
        total = cum[-1]
        period = dash + gap
        s = -(offset % period)
        while s < total:
            a0, a1 = max(s, 0), min(s + dash, total)
            if a1 > a0:
                q = [np.array([np.interp(v, cum, pts[:, 0]), np.interp(v, cum, pts[:, 1])])
                     for v in np.linspace(a0, a1, 3)]
                self.line(q, col, a, w)
            s += period

    def ellipse_pts(self, c, rx, ry, rot=0.0, a0=0.0, a1=TAU, n=180):
        t = np.linspace(a0, a1, n)
        x, y = rx * np.cos(t), ry * np.sin(t)
        cr, sr = math.cos(rot), math.sin(rot)
        return np.stack([c[0] + x * cr - y * sr, c[1] + x * sr + y * cr], 1)

    def dot(self, c, r, col, a=1.0):
        if a <= 0.01:
            return
        x, y = c[0] * SS, c[1] * SS
        self.d.ellipse([x - r * SS, y - r * SS, x + r * SS, y + r * SS], fill=col + (int(255 * a),))

    def ring(self, c, r, col, a=1.0, w=1.0):
        if a <= 0.01:
            return
        x, y = c[0] * SS, c[1] * SS
        self.d.ellipse([x - r * SS, y - r * SS, x + r * SS, y + r * SS], outline=col + (int(255 * a),),
                       width=max(1, int(w * SS)))

    def rect(self, box, col, a=1.0, w=1.0, fill=None):
        x0, y0, x1, y1 = [v * SS for v in box]
        self.d.rectangle([x0, y0, x1, y1], outline=col + (int(255 * a),) if col else None,
                         width=max(1, int(w * SS)), fill=fill)

    def brackets(self, c, r, col, a=1.0, w=1.0, k=0.35):
        x, y = c
        L = r * k
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = x + sx * r, y + sy * r
                self.line([(cx, cy - sy * L), (cx, cy), (cx - sx * L, cy)], col, a, w)

    def final(self):
        return self.img.resize((W, H), Image.LANCZOS)


def put_text(img_rgb, draw, xy, text, font, col, a=1.0, back=True, anchor='la'):
    """text drawn at 1x for crispness, with a dark backing for legibility."""
    if a <= 0.02:
        return
    x, y = int(round(xy[0])), int(round(xy[1]))
    bb = tuple(int(v) for v in draw.textbbox((x, y), text, font=font, anchor=anchor))
    if back:
        pad = 2
        box = (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)
        region = img_rgb.crop(box)
        dark = Image.new('RGB', region.size, (0, 0, 0))
        img_rgb.paste(Image.blend(region, dark, 0.72 * a), box[:2])
    c = tuple(int(v * a) for v in col)
    if a < 1.0:
        # blend toward what is underneath
        region = img_rgb.crop(bb)
        layer = Image.new('RGB', region.size, (0, 0, 0))
        ImageDraw.Draw(layer).text((x - bb[0], y - bb[1]), text, font=font, fill=col, anchor=anchor)
        mask = Image.new('L', region.size, 0)
        ImageDraw.Draw(mask).text((x - bb[0], y - bb[1]), text, font=font, fill=int(255 * a), anchor=anchor)
        region.paste(layer, (0, 0), mask)
        img_rgb.paste(region, bb[:2])
    else:
        draw.text((x, y), text, font=font, fill=col, anchor=anchor)
    return bb


# ---------------------------------------------------------------- golden spiral fitted to her eye
PHI = (1 + 5 ** 0.5) / 2


def golden_construction(pole, width, flip=False):
    """golden rectangle + spiral whose pole sits on `pole`. returns squares and spiral pts."""
    # build in unit space: rectangle [0,PHI]x[0,1], squares cut clockwise
    x0, y0, w, h = 0.0, 0.0, PHI, 1.0
    squares, arcs = [], []
    d = 0
    for i in range(14):
        if d == 0:      # square on the left
            s = h
            sq = (x0, y0, s)
            ctr, a0 = (x0 + s, y0 + s), math.pi
            x0, w = x0 + s, w - s
        elif d == 1:    # top
            s = w
            sq = (x0, y0, s)
            ctr, a0 = (x0, y0 + s), -math.pi / 2
            y0, h = y0 + s, h - s
        elif d == 2:    # right
            s = h
            sq = (x0 + w - s, y0, s)
            ctr, a0 = (x0 + w - s, y0), 0.0
            w = w - s
        else:           # bottom
            s = w
            sq = (x0, y0 + h - s, s)
            ctr, a0 = (x0 + s, y0 + h - s), math.pi / 2
            h = h - s
        squares.append(sq)
        arcs.append((ctr, s, a0))
        d = (d + 1) % 4
    pole_u = np.array([x0 + w / 2, y0 + h / 2])
    sc = width / PHI
    off = np.array(pole) - pole_u * sc * np.array([-1 if flip else 1, 1])

    def tf(p):
        p = np.asarray(p, float)
        return off + p * sc * np.array([-1 if flip else 1, 1])

    rect = [tf(p) for p in [(0, 0), (PHI, 0), (PHI, 1), (0, 1), (0, 0)]]
    sqs = []
    for (sx, sy, s) in squares:
        sqs.append([tf(p) for p in [(sx, sy), (sx + s, sy), (sx + s, sy + s), (sx, sy + s), (sx, sy)]])
    spiral = []
    for (ctr, s, a0) in arcs:
        for tt in np.linspace(0, math.pi / 2, 24):
            a = a0 + tt
            spiral.append(tf((ctr[0] + s * math.cos(a), ctr[1] + s * math.sin(a))))
    return rect, sqs, np.array(spiral)


GOLD = golden_construction(LM['eyeR'], 640, flip=False)


# ---------------------------------------------------------------- insets
INSETS = {
    'eye':      dict(box=(886, 22), cap='ZOOM LEFT EYE'),
    'serpA':    dict(box=(22, 22), cap='ZOOM SERPENT 13'),
    'shoulder': dict(box=(22, 1116), cap='ZOOM FRACTURE R.SHOULDER'),
    'serpB':    dict(box=(886, 1116), cap='ZOOM SERPENT 18'),
}
INS = 172          # inset size (px)
ZOOM = 2           # crop of INS/ZOOM px


def inset_target(name, heads, f):
    if name == 'eye':
        return LM['eyeR']
    if name == 'shoulder':
        return SHOULDER[0] + 10, SHOULDER[1] - 30
    if name == 'serpA':
        return heads[12]
    return heads[17]


def crop_at(img, c):
    half = INS // (2 * ZOOM)
    x, y = int(round(c[0])), int(round(c[1]))
    # snap to the dither grid so cells stay square
    x, y = (x // 4) * 4, (y // 4) * 4
    x = min(max(x, half), W - half)
    y = min(max(y, half), H - half)
    return img[y - half:y + half, x - half:x + half], (x, y)


def to_stone(a, seed=0):
    lum = a.astype(float) @ np.array([0.30, 0.59, 0.11])
    g = np.clip(lum * 1.35 + 8 * (lum > 0), 0, 255)
    # hairline fractures across the frozen frame (snapped to the 4px dot grid)
    rng = np.random.default_rng(seed + 101)
    n = a.shape[0] // 4
    crack = np.zeros((n, n), bool)
    for k in range(3):
        x, y = rng.uniform(0, n), rng.uniform(0, n)
        ang = rng.uniform(0, TAU)
        for s in range(int(n * 1.2)):
            ang += rng.normal(0, 0.35)
            x, y = x + math.cos(ang), y + math.sin(ang)
            if 0 <= int(x) < n and 0 <= int(y) < n:
                crack[int(y), int(x)] = True
    cm = np.repeat(np.repeat(crack, 4, 0), 4, 1)
    g = np.where(cm, g * 0.15, g)
    return np.repeat(g[..., None], 3, 2) * np.array([0.97, 1.0, 0.98])


def crumble(stone, live, k, seed):
    """stone cells fall away (gravity), revealing the live feed. k in 0..1."""
    rng = np.random.default_rng(seed)
    n = INS // 8
    out = live.astype(float).copy()
    delay = rng.uniform(0, 0.55, (n, n)) + np.linspace(0.45, 0, n)[:, None] * 0.6
    for j in range(n):
        for i in range(n):
            tt = k - delay[j, i]
            if tt <= 0:
                out[j * 8:(j + 1) * 8, i * 8:(i + 1) * 8] = stone[j * 8:(j + 1) * 8, i * 8:(i + 1) * 8]
                continue
            dy = int(900 * tt * tt)
            y0 = j * 8 + dy
            if y0 < INS:
                y1 = min(y0 + 8, INS)
                out[y0:y1, i * 8:(i + 1) * 8] = stone[j * 8:j * 8 + (y1 - y0), i * 8:(i + 1) * 8]
    return out


# ---------------------------------------------------------------- the overlay
def draw_hud(rgb, f, info, frozen):
    """rgb: HxWx3 uint8 dithered frame. info: per-frame data. frozen: dict of stone crops."""
    t = f / NF
    e = info['eye']
    heads = info['heads']
    cv = Canvas()
    ga = geometry_alpha(f)
    climax = window(f, 150, 210, 8)

    # ---- halo circle (serpent reach), dashed, rotating dash offset
    hc = (522.0, 470.0)
    hr = 470.0
    pts = cv.ellipse_pts(hc, hr, hr, 0, -math.pi, math.pi, 360)
    cv.dashed(pts, GREY, 0.55 * ga, 1.0, dash=5, gap=7, offset=t * 120)
    # orbiting blue dots on the halo
    for k in range(3):
        a = TAU * (t + k / 3.0) - math.pi / 2
        p = (hc[0] + hr * math.cos(a), hc[1] + hr * math.sin(a))
        cv.dot(p, 5 if k == 0 else 3.5, BLUE, ga)
    # ---- head ellipse + face oval
    fo = cv.ellipse_pts(((LM['hairline'][0] + LM['chin'][0]) / 2, (LM['hairline'][1] + LM['chin'][1]) / 2),
                        112, 160, math.radians(4))
    cv.dashed(fo, GREY, 0.45 * ga, 1.0, 3, 5, -t * 40)
    for k in range(2):
        a = TAU * (-t * 2 + k * 0.5)
        idx = int((a % TAU) / TAU * (len(fo) - 1))
        cv.dot(fo[idx], 3, BLUE, ga)

    # ---- face map: midline, eye line, thirds (builds 40..90)
    fm = ramp(f, 40, 70) * ga
    if fm > 0.01:
        top, bot = np.array(LM['hairline']), np.array(LM['chin'])
        axis = (bot - top) / np.linalg.norm(bot - top)
        perp = np.array([-axis[1], axis[0]])
        # facial axis: drawn above the hairline and below the chin only
        cv.line([tuple(top - axis * 200), tuple(top - axis * 20)], WHITE, 0.6 * fm, 1)
        cv.line([tuple(bot + axis * 14), tuple(bot + axis * 70)], WHITE, 0.6 * fm, 1)
        er, el = np.array(LM['eyeR']), np.array(LM['eyeL'])
        ev = (el - er) / np.linalg.norm(el - er)
        # eye line: outside the face only
        cv.line([tuple(er - ev * 170), tuple(er - ev * 26)], WHITE, 0.55 * fm, 1)
        cv.line([tuple(el + ev * 60), tuple(el + ev * 190)], WHITE, 0.55 * fm, 1)
        # thirds ruler beside the face (her left), with ticks
        ro = perp * -150
        marks = [np.array(LM[k]) for k in ('hairline', 'brow', 'noseb', 'chin')]
        cv.line([tuple(marks[0] + ro), tuple(marks[-1] + ro)], GREY, 0.8 * fm, 1)
        for p in marks:
            cv.line([tuple(p + ro - perp * 7), tuple(p + ro + perp * 7)], WHITE, 0.9 * fm, 1)
            cv.dashed([tuple(p + perp * -60), tuple(p + ro)], GREY, 0.35 * fm, 1, 2, 4)
        cv.dot(LM['eyeR'], 2.5, BLUE, fm)
        cv.dot(LM['eyeL'], 2.5, BLUE, fm)
    # ---- golden construction converging on her eye (reveal 60..110)
    gr = ramp(f, 58, 110) * ga
    if gr > 0.01:
        rect, sqs, spiral = GOLD
        cv.line(rect, GREY, 0.45 * gr, 1)
        nsq = int(len(sqs) * gr)
        for q in sqs[:max(nsq, 1)]:
            cv.line(q, GREY, 0.22 * gr, 1)
        n = max(2, int(len(spiral) * gr))
        cv.line(spiral[:n], WHITE, 0.55 * gr, 1.0)
        # a dot travels down the spiral into the eye
        k = int(((t * 3) % 1.0) * (len(spiral) - 1))
        if k < n:
            cv.dot(spiral[k], 4, BLUE, gr)

    # ---- gaze ray from the eyes
    gz = gaze_to_viewer(e)
    mid = (np.array(LM['eyeR']) + np.array(LM['eyeL'])) / 2
    gl = 180 + 260 * (1 - smooth(e))
    ang = math.radians(90 + 4) * (1 - smooth(e))      # straight down the face when lowered
    gdir = np.array([math.cos(ang), math.sin(ang)])
    if smooth(e) < 0.98:
        cv.dashed([tuple(mid), tuple(mid + gdir * gl * (1 - smooth(e)))], BLUE, 0.9 * ga, 1.2, 7, 5, -t * 192)
    # when she looks at the viewer, the gaze comes out of the screen: expanding rings
    if e > 0.05:
        for k in range(3):
            ph = ((t * 6 + k / 3) % 1.0)
            cv.ring(tuple(mid), 12 + 90 * ph, WHITE, smooth(e) * (1 - ph) * 0.8, 1.2)
        for p in (LM['eyeR'], LM['eyeL']):
            cv.brackets(p, 20, WHITE, smooth(e), 1.2)

    # ---- serpent constellation: dots on every head, nearest-neighbour links
    sa = ramp(f, 2, 30) * ga
    hp = np.array(heads)
    nh = len(hp)
    for i in range(nh):
        appear = ramp(f, 2 + i * 1.2, 8 + i * 1.2) * ga
        d = np.hypot(*(hp - hp[i]).T)
        d[i] = 1e9
        for j in np.argsort(d)[:2]:
            if j > i or i not in np.argsort(np.hypot(*(hp - hp[j]).T))[:3]:
                cv.line([tuple(hp[i]), tuple(hp[j])], BLUE_D, 0.55 * appear, 1)
        if info['vis'][i]:
            cv.dot(tuple(hp[i]), 3.2, BLUE, appear)
        else:
            cv.ring(tuple(hp[i]), 3.5, BLUE, appear * 0.8, 1)
    # active lock
    lock = None
    for (a, b, idx) in LOCKS:
        if a <= f < b:
            lock = (a, b, idx)
    if lock:
        a, b, idx = lock
        w = window(f, a, b, 5)
        p = hp[idx]
        r = 34 - 12 * ramp(f, a, a + 10)
        cv.brackets(tuple(p), r, WHITE, w, 1.4)
        cv.ring(tuple(p), r * 0.55, BLUE, w * 0.9, 1.2)
        cv.line([tuple(p + np.array([r, -r])), tuple(p + np.array([r + 26, -r - 26]))], WHITE, 0.7 * w, 1)

    # ---- inset frames + leader lines to their targets
    for k, name in enumerate(INSET_ORDER):
        ins = INSETS[name]
        x0, y0 = ins['box']
        tgt = inset_target(name, heads, f)
        cv.rect((x0, y0, x0 + INS, y0 + INS), GREY, 0.9, 1)
        # leader from the inset corner to the target
        cx = x0 + INS if x0 < W / 2 else x0
        cy = y0 + INS if y0 < H / 2 else y0
        cv.dashed([(cx, cy), tgt], GREY, 0.45, 1, 3, 4, t * 63)
        cv.brackets(tgt, 14, GREY, 0.9, 1)

    # ---- foreground composite
    over = cv.final()
    base = Image.fromarray(rgb)
    base.paste(over, (0, 0), over)
    draw = ImageDraw.Draw(base)
    arr = None

    # ---- insets content
    src = rgb
    for k, name in enumerate(INSET_ORDER):
        ins = INSETS[name]
        x0, y0 = ins['box']
        tgt = inset_target(name, heads, f)
        live = info['inset'](tgt)
        state = 'live'
        if PETRIFY[k] <= f < REBOOT[k]:
            content = frozen[name]
            state = 'stone'
        elif REBOOT[k] <= f < REBOOT[k] + 16:
            content = crumble(frozen[name], live, (f - REBOOT[k]) / 16.0, k)
            state = 'reboot'
        else:
            content = live
        # a flash at the moment of petrification
        if PETRIFY[k] <= f < PETRIFY[k] + 3:
            content = np.clip(content * 0.4 + 150, 0, 255)
        base.paste(Image.fromarray(content.astype(np.uint8)), (x0, y0))
        ImageDraw.Draw(base).rectangle([x0, y0, x0 + INS - 1, y0 + INS - 1], outline=GREY, width=1)
        cap = ins['cap']
        ly = y0 + INS + 4 if y0 < H / 2 else y0 - 20
        bb = draw.textbbox((x0 + 6, ly + 2), cap, font=F_SM)
        draw.rectangle([x0, ly, x0 + INS - 1, ly + 17], fill=(0, 0, 0), outline=DGREY)
        draw.text((x0 + 6, ly + 2), cap, font=F_SM, fill=GREY if state == 'live' else WHITE)
        sl = {'live': f'x:{int(tgt[0]):4d} y:{int(tgt[1]):4d}', 'stone': 'PETRIFIED',
              'reboot': 'RECALIBRATING'}[state]
        sy = y0 + 5
        put_text(base, draw, (x0 + 6, sy), sl, F_SM, WHITE if state != 'live' else GREY, 1.0)
        if state == 'live':
            # live tick
            if (f // 8) % 2 == 0:
                draw.rectangle([x0 + INS - 12, y0 + 6, x0 + INS - 7, y0 + 11], fill=BLUE)
        elif state == 'stone':
            put_text(base, draw, (x0 + INS - 6, sy), '0 FPS', F_SM, GREY, 1.0, anchor='ra')

    # ---- labels
    # serpent lock label
    if lock:
        a, b, idx = lock
        w = window(f, a, b, 5)
        p = hp[idx]
        r = 34 - 12 * ramp(f, a, a + 10)
        lx, ly = p[0] + r + 30, p[1] - r - 40
        if lx > W - 210:
            lx = p[0] - r - 210
        put_text(base, draw, (lx, ly), f'LOCK SERPENT {idx + 1:02d}', F_BD, WHITE, w)
        put_text(base, draw, (lx, ly + 17), f'x: {int(p[0])}  y: {int(p[1])}', F_SM, GREY, w)
    # coordinate tags on a few heads (live)
    for i in (0, 3, 9, 15):
        if i < len(hp):
            p = hp[i]
            put_text(base, draw, (p[0] + 8, p[1] + 6), f'x: {int(p[0])}  y: {int(p[1])}', F_SM, GREY,
                     0.85 * sa, back=False)
    # counter
    ntr = int(min(len(hp), max(0, (f - 2) / 1.2 + 1))) if f < 214 else len(hp)
    put_text(base, draw, (hc[0] - hr * 0.71 - 150, hc[1] + hr * 0.71 + 4),
             f'SERPENTS {ntr:02d}/{len(hp):02d}', F_MD, WHITE, ga)
    # face map labels
    if fm > 0.01:
        top, bot = np.array(LM['hairline']), np.array(LM['chin'])
        axis = (bot - top) / np.linalg.norm(bot - top)
        perp = np.array([-axis[1], axis[0]])
        ro = perp * -150
        for key, txt in (('hairline', 'HAIRLINE'), ('brow', 'BROW  1.00'), ('noseb', 'NOSE  0.97'),
                         ('chin', 'CHIN  1.03')):
            p = np.array(LM[key]) + ro
            put_text(base, draw, (p[0] + 12, p[1] - 7), txt, F_SM, GREY, fm)
        put_text(base, draw, (LM['eyeL'][0] + 196, LM['eyeL'][1] - 22), 'EYE LINE  4.2°', F_SM, WHITE, fm,
                 anchor='la')
        put_text(base, draw, (LM['crown'][0] - 6, LM['crown'][1] - 34), 'MAP FACE  THIRDS 1:0.97:1.03',
                 F_BD, WHITE, fm * window(f, 40, 150, 8))
    if gr > 0.2:
        rect, sqs, spiral = GOLD
        put_text(base, draw, (max(rect[3][0], 0) + 30, rect[3][1] + 6), 'φ 1.618  POLE → R.EYE', F_SM, GREY, gr)

    # gaze readout next to the eyes
    gl_a = ga
    gtxt = f'GAZE {gz:+.1f}°'
    gx, gy = LM['eyeR'][0] - 168, LM['eyeR'][1] - 8
    put_text(base, draw, (gx, gy), gtxt, F_BD if e > 0.05 else F_MD, WHITE, gl_a)
    status = 'SAFE' if e < 0.05 else ('RISING' if e < 0.85 else 'CONTACT')
    put_text(base, draw, (gx, gy + 18), status, F_SM, WHITE if e > 0.05 else GREY, gl_a)

    # AVOID GAZE warnings: brief on the eye twitches, relentless at the climax
    warn = 0.0
    for (a, b) in ((54, 76), (102, 126)):
        if a <= f < b:
            warn = 1.0 if (f // 3) % 2 == 0 else 0.25
    if 148 <= f < 212:
        warn = 1.0 if (f // 2) % 3 != 0 else 0.3
    if warn > 0:
        txt = 'AVOID GAZE'
        wx, wy = mid[0] + 150, mid[1] - 120
        bb = draw.textbbox((wx, wy), txt, font=F_LG)
        draw.rectangle([bb[0] - 8, bb[1] - 6, bb[2] + 8, bb[3] + 6], fill=(0, 0, 0),
                       outline=tuple(int(v * warn) for v in WHITE), width=1)
        draw.text((wx, wy), txt, font=F_LG, fill=tuple(int(v * warn) for v in WHITE))
        if 148 <= f < 212:
            for k, (ox, oy) in enumerate(((-420, -260), (190, 180), (-430, 250), (250, -330), (-120, 330))):
                if f >= 152 + k * 6:
                    a2 = warn * (0.55 + 0.45 * ((f + k) % 2))
                    put_text(base, draw, (mid[0] + ox, mid[1] + oy), 'AVOID GAZE', F_BD,
                             WHITE if k % 2 == 0 else GREY, a2)

    # ---- event log (bottom centre)
    log = event_log(f)
    lx, ly = 222, 1232
    if f >= 232:
        log = [('> SYSTEM RESET', (f // 3) % 2 == 0)]
    for i, (txt, hi) in enumerate(log[-5:]):
        put_text(base, draw, (lx, ly + i * 17), txt, F_SM, WHITE if hi else GREY, 1.0)
    # frame counter / clock
    put_text(base, draw, (W - 222, 1232 + 4 * 17), f'T {f / 30:4.2f}s  F {f:03d}', F_SM, DGREY, 1.0, anchor='ra')
    return np.asarray(base)


def event_log(f):
    ev = [
        (0, '> ACQUIRE  SUBJECT: GORGON / STONE', False),
        (12, f'> SCAN HALO  SERPENTS 20', False),
        (14, '> LOCK SERPENT 14', False),
        (40, '> MAP FACE  AXIS 4.2°  THIRDS OK', False),
        (46, '> LOCK SERPENT 06', False),
        (54, '! GAZE -38°  AVOID GAZE', True),
        (80, '> LOCK SERPENT 12', False),
        (90, '> FIT φ SPIRAL  POLE = R.EYE', False),
        (102, '! GAZE -31°  AVOID GAZE', True),
        (112, '> LOCK SERPENT 15', False),
        (150, '! EYELIDS RISING', True),
        (166, '! GAZE 0°  CONTACT', True),
        (160, '! FEED 1 PETRIFIED', True),
        (168, '! FEED 2 PETRIFIED', True),
        (176, '! FEED 3 PETRIFIED', True),
        (184, '! FEED 4 PETRIFIED', True),
        (202, '> GAZE LOWERED  SIGNAL LOST', False),
        (204, '> RECALIBRATING FEEDS', False),
        (222, '> FEEDS LIVE  4/4', False),
    ]
    ev.sort(key=lambda x: x[0])
    out = [(txt, hi) for (a, txt, hi) in ev if a <= f]
    return out
