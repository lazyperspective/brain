"""Analysis overlay (HUD) for Icarus. Everything is a periodic function of t (8 s loop).

Story:
 0.0-1.1  ACQUIRE      scan line, brackets close on the figure
 1.1-2.7  TRACK        LOCK ICARUS, canon/body axis, parabola drawn in, velocity, countdown starts
 2.7-4.1  SEEK         SEEK WING ROOT, inset zooms the wing root
 4.1-5.45 MELT         MELT POINT, wax temperature climbs to 62 C, countdown -> 00.1
 5.45-6.2 RECALC       RECALCULATING, numbers scramble, CHECK SIGN(v)
 6.2-7.4  INVERTED     the arc flips upward into the sun: NOT FALLING / RISING
 7.4-8.0  RESET        overlay fades back to the idle construction
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import rig
import background as bg

TAU = 2 * np.pi
PERIOD = 8.0
W, H = 1080, 1350
SS = 2  # supersampling for geometry
PHI = (1 + 5 ** 0.5) / 2

WHITE = (238, 238, 232)
GREY = (150, 150, 146)
DGREY = (88, 88, 86)
BLUE = (34, 62, 255)
NAVY = (22, 30, 120)

FONT_P = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf'
FONT_M = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf'
FONT_B = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf'
F_SMALL = ImageFont.truetype(FONT_P, 13)
F_CMD = ImageFont.truetype(FONT_M, 14)
F_MID = ImageFont.truetype(FONT_M, 16)
F_BIG = ImageFont.truetype(FONT_B, 26)
F_HEAD = ImageFont.truetype(FONT_B, 15)


def ss(a, b, x):
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


def win(t, a, b, f=0.25):
    return ss(a, a + f, t) * (1 - ss(b - f, b, t))


def story(t):
    t = t % PERIOD
    return dict(melt=float(ss(4.1, 4.9, t) * (1 - ss(6.3, 7.5, t))),
                flare=float(ss(6.05, 6.6, t) * (1 - ss(7.25, 7.95, t))))


def scr(p):
    return np.array([rig.CX + rig.S * p[0], rig.CY - rig.S * p[1]])


# ------------------------------------------------------------------ geometry helpers
def key_points(info):
    K = {}
    K['eye'] = scr(info['eye'])
    hc = info['head_c']; Rh = info['head_R']
    K['crown'] = scr(hc + Rh @ np.array([0, 0.13, -0.02]))
    K['chin'] = scr(hc + Rh @ np.array([0, -0.1, 0.06]))
    K['pelvis'] = scr(info['pelvis'])
    K['neck'] = scr(info['neck'])
    K['com'] = scr(info['pelvis'] * 0.55 + info['neck'] * 0.45)
    K['toe'] = scr(info['leg1'][3])
    K['toe2'] = scr(info['leg-1'][3])
    K['knee2'] = scr(info['leg-1'][1])
    K['melt'] = scr(info['wings'][-1]['root'])
    K['root_r'] = scr(info['wings'][1]['root'])
    for sx in (1, -1):
        fe = info['wings'][sx]['feathers']
        tips = [scr(r + d * L) for (i, r, d, L, Wf, nz, u) in fe]
        tips = np.array(tips)
        K['tip%d' % sx] = tips[np.argmin(tips[:, 1])]
        K['sh%d' % sx] = scr(info['arm%d' % sx][0])
        K['hand%d' % sx] = scr(info['arm%d' % sx][3])
    return K


def golden(target, height, flip_x, flip_y):
    """golden rectangle (portrait) whose spiral converges on target. returns rect, squares, arcs, limit"""
    w = height / PHI
    # build in local coords (x right, y down), rect [0,w]x[0,h]
    x, y, ww, hh = 0.0, 0.0, w, height
    squares = []
    arcs = []
    d = 0
    for k in range(12):
        if d == 0:      # square on top
            s = ww; squares.append((x, y, s)); arcs.append((x + s, y + s, s, 180, 270)); y += s; hh -= s
        elif d == 1:    # square on the right
            s = hh; squares.append((x + ww - s, y, s)); arcs.append((x + ww - s, y + s, s, 270, 360)); ww -= s
        elif d == 2:    # bottom
            s = ww; squares.append((x, y + hh - s, s)); arcs.append((x, y + hh - s, s, 0, 90)); hh -= s
        else:           # left
            s = hh; squares.append((x, y, s)); arcs.append((x + s, y + hh, s, 90, 180)); x += s; ww -= s
        d = (d + 1) % 4
    lim = np.array([x + ww / 2, y + hh / 2])

    def tf(px, py):
        if flip_x: px = w - px
        if flip_y: py = height - py
        return px, py
    lx, ly = tf(*lim)
    off = np.array(target) - np.array([lx, ly])
    rect = (off[0], off[1], w, height)
    sq = []
    for (sx_, sy_, s) in squares:
        a = tf(sx_, sy_); b = tf(sx_ + s, sy_ + s)
        sq.append((min(a[0], b[0]) + off[0], min(a[1], b[1]) + off[1], s))
    ar = []
    for (cx, cy, r, a0, a1) in arcs:
        c = np.array(tf(cx, cy)) + off
        angs = np.radians(np.linspace(a0, a1, 24))
        px = cx + r * np.cos(angs); py = cy + r * np.sin(angs)
        pts = [np.array(tf(u, v)) + off for u, v in zip(px, py)]
        ar.append(pts)
    return rect, sq, ar


def spiral_polyline(ar):
    pts = []
    for a in ar:
        pts += list(a)
    return np.array(pts)


# trajectory: screen-space parabola y = ya + k (x - xa)^2 through the centre of mass
APEX = np.array([790.0, 150.0])


def parabola(com, flip):
    # falling branch (apex -> COM -> sea), rotated by flip*180 deg about the COM, ordered along the motion
    k = (com[1] - APEX[1]) / (com[0] - APEX[0]) ** 2
    x_imp = APEX[0] - np.sqrt((bg.HORIZON - APEX[1]) / k)
    xs = np.linspace(APEX[0], x_imp, 260)
    ys = APEX[1] + k * (xs - APEX[0]) ** 2
    th = np.pi * flip
    c, s = np.cos(th), np.sin(th)
    dx = xs - com[0]; dy = ys - com[1]
    X = com[0] + c * dx - s * dy
    Y = com[1] + s * dx + c * dy
    m = (X > -20) & (X < W + 20) & (Y > -20) & (Y < H + 20)
    return X, Y, m


# ------------------------------------------------------------------ drawing primitives (on 2x layer)
class Pen:
    def __init__(self):
        self.im = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def line(self, pts, col, a=1.0, w=1.0):
        if a <= 0.01: return
        pts = [(float(x) * SS, float(y) * SS) for x, y in pts]
        self.d.line(pts, fill=col + (int(255 * min(a, 1)),), width=max(1, int(round(w * SS))))

    def dashed(self, pts, col, a=1.0, w=1.0, dash=8, gap=6, phase=0.0):
        if a <= 0.01: return
        pts = np.asarray(pts, float)
        seg = np.hypot(*np.diff(pts, axis=0).T)
        cum = np.concatenate([[0], np.cumsum(seg)])
        per = dash + gap
        s = -(phase % per)
        while s < cum[-1]:
            a0 = max(s, 0); a1 = min(s + dash, cum[-1])
            if a1 > a0:
                q = np.stack([np.interp(np.linspace(a0, a1, 4), cum, pts[:, 0]),
                              np.interp(np.linspace(a0, a1, 4), cum, pts[:, 1])], 1)
                self.line(q, col, a, w)
            s += per

    def circle(self, c, r, col, a=1.0, w=1.0, dashed=False, dash=8, gap=6, phase=0.0, a0=0, a1=360):
        n = max(24, int(r * abs(a1 - a0) / 360 * 0.6))
        ang = np.radians(np.linspace(a0, a1, n))
        pts = np.stack([c[0] + r * np.cos(ang), c[1] + r * np.sin(ang)], 1)
        if dashed:
            self.dashed(pts, col, a, w, dash, gap, phase)
        else:
            self.line(pts, col, a, w)

    def dot(self, c, r, col, a=1.0):
        if a <= 0.01: return
        x, y = c[0] * SS, c[1] * SS
        self.d.ellipse([x - r * SS, y - r * SS, x + r * SS, y + r * SS], fill=col + (int(255 * min(a, 1)),))

    def ring(self, c, r, col, a=1.0, w=1.0):
        if a <= 0.01: return
        x, y = c[0] * SS, c[1] * SS
        self.d.ellipse([x - r * SS, y - r * SS, x + r * SS, y + r * SS], outline=col + (int(255 * min(a, 1)),),
                       width=max(1, int(w * SS)))

    def rect(self, x, y, w, h, col, a=1.0, lw=1.0):
        self.line([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], col, a, lw)

    def brackets(self, x, y, w, h, col, a=1.0, L=10, lw=1.2):
        for (cx, cy, dx, dy) in [(x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)]:
            self.line([(cx + dx * L, cy), (cx, cy), (cx, cy + dy * L)], col, a, lw)

    def arrow(self, p, q, col, a=1.0, w=1.0, head=8):
        p = np.asarray(p, float); q = np.asarray(q, float)
        self.line([p, q], col, a, w)
        d = q - p; d /= (np.linalg.norm(d) + 1e-9)
        n = np.array([-d[1], d[0]])
        self.line([q - d * head + n * head * 0.5, q, q - d * head - n * head * 0.5], col, a, w)


class Writer:
    def __init__(self, img):
        self.im = img
        self.d = ImageDraw.Draw(img, 'RGBA')

    def text(self, xy, s, col=WHITE, a=1.0, font=F_SMALL, box=False, anchor='la'):
        if a <= 0.02 or not s: return
        x, y = int(round(xy[0])), int(round(xy[1]))
        if box:
            bb = self.d.textbbox((x, y), s, font=font, anchor=anchor)
            self.d.rectangle([bb[0] - 5, bb[1] - 4, bb[2] + 5, bb[3] + 4], fill=(8, 10, 16, int(200 * a)))
        self.d.text((x, y), s, font=font, fill=col + (int(255 * min(a, 1)),), anchor=anchor)


def scramble(s, t, amount):
    """replace characters by glyph noise, deterministic in t"""
    if amount <= 0: return s
    r = np.random.default_rng(int(t * 30) * 31 + len(s))
    pool = '0123456789#%/<>=+-'
    out = []
    for ch in s:
        if ch != ' ' and r.random() < amount:
            out.append(pool[r.integers(len(pool))])
        else:
            out.append(ch)
    return ''.join(out)


# ------------------------------------------------------------------ physics read-outs
G = 9.81
V0 = 24.0       # m/s downward when tracking starts
ALT0 = 212.0    # m
T_TRACK = 1.1


def physics(t):
    tau = max(0.0, min(t, 5.45) - T_TRACK)
    v = V0 + G * tau
    alt = ALT0 - (V0 * tau + 0.5 * G * tau * tau)
    # time to impact from current state
    a = 0.5 * G; b = v; c = -alt
    T = (-b + np.sqrt(b * b - 4 * a * c)) / (2 * a)
    return v, alt, T


def feather_track(t, info):
    # follow one freshly peeled feather from the broken wing through the SEEK/MELT window
    import compose
    t0 = 2.75
    best = None
    for (x, y, ang, life, a, isfg, i) in compose.particle_positions(t0, info):
        if isfg or compose.P_SIDE[i] != -1 or life < 0.03:
            continue
        if best is None or life < best[0]:
            best = (life, i)
    if best is None:
        return None
    for (x, y, ang, life, a, isfg, i) in compose.particle_positions(t, info):
        if i == best[1]:
            return (x, y, i)
    return None


# ------------------------------------------------------------------ main
def draw(base, t, info):
    """base: HxWx3 uint8 composited image. returns uint8 with HUD."""
    t = t % PERIOD
    K = key_points(info)
    pen = Pen()
    img = Image.fromarray(base).convert('RGBA')

    reset = 1 - ss(7.4, 7.95, t)                 # global fade of story elements at loop end
    acquire = ss(0.0, 0.9, t)
    track = ss(T_TRACK, T_TRACK + 0.4, t) * reset
    recalc = win(t, 5.45, 6.25, 0.08)
    inverted = ss(6.15, 6.7, t) * reset
    flip = ss(5.95, 6.75, t) * (1 - ss(7.55, 7.98, t))

    eye, com, melt = K['eye'], K['com'], K['melt']
    sun = bg.SUN; R = bg.SUN_R

    # --- frame
    m = 26
    pen.rect(m, m, W - 2 * m, H - 2 * m, GREY, 0.35, 1)
    for x in range(m, W - m + 1, 54):
        pen.line([(x, m), (x, m + (7 if (x - m) % 270 == 0 else 3))], GREY, 0.5)
        pen.line([(x, H - m), (x, H - m - (7 if (x - m) % 270 == 0 else 3))], GREY, 0.5)
    for y in range(m, H - m + 1, 54):
        pen.line([(m, y), (m + (7 if (y - m) % 270 == 0 else 3), y)], GREY, 0.5)
        pen.line([(W - m, y), (W - m - (7 if (y - m) % 270 == 0 else 3), y)], GREY, 0.5)

    # --- golden construction converging on the eye
    rect, sq, ar = golden(eye, 1120, flip_x=True, flip_y=False)
    ga = 0.28 + 0.5 * win(t, T_TRACK + 0.2, 2.7, 0.3) + 0.25 * inverted
    pen.rect(*rect[:2], rect[2], rect[3], WHITE, ga * 0.8, 1)
    for (x, y, s) in sq[:5]:
        pen.rect(x, y, s, s, GREY, ga * 0.7, 1)
    spl = spiral_polyline(ar)
    keep = np.hypot(spl[:, 0] - eye[0], spl[:, 1] - eye[1]) > 34
    cut = int(np.argmin(keep)) if not keep.all() else len(spl)
    spl = spl[:max(cut, 2)]
    pen.line(spl, WHITE, ga + 0.15, 1.3)

    # --- sun construction
    pen.circle(sun, R + 26, WHITE, 0.5, 1, dashed=True, dash=7, gap=6, phase=t / PERIOD * 13 * 6)
    pen.circle(sun, R + 92, GREY, 0.45, 1, dashed=True, dash=3, gap=7, phase=-t / PERIOD * 10 * 6)
    for k in range(36):
        a_ = TAU * k / 36
        r0 = R + 26; r1 = r0 + (9 if k % 9 == 0 else 4)
        pen.line([sun + r0 * np.array([np.cos(a_), np.sin(a_)]), sun + r1 * np.array([np.cos(a_), np.sin(a_)])], GREY, 0.6)
    pen.line([sun - (12, 0), sun + (12, 0)], WHITE, 0.6); pen.line([sun - (0, 12), sun + (0, 12)], WHITE, 0.6)

    # --- gaze line: eye -> sun centre
    ga2 = 0.35 + 0.5 * win(t, 0.4, 2.7) + 0.6 * inverted
    gdir = (sun - eye) / np.linalg.norm(sun - eye)
    pen.dashed([eye + gdir * 40, sun], WHITE, ga2, 1, dash=5, gap=5, phase=-t * 40)

    # --- body axis & canon ticks (TRACK)
    if track > 0.01:
        a_ax = track * (1 - ss(5.4, 5.6, t) * 0.6)
        top = K['crown']; bot = (K['toe'] + K['toe2']) / 2
        bot = K['toe']
        pen.line([top, bot], GREY, a_ax * 0.8, 1)
        hh = np.linalg.norm(K['crown'] - K['chin'])
        d = (bot - top) / np.linalg.norm(bot - top); n = np.array([-d[1], d[0]])
        L = np.linalg.norm(bot - top)
        k = 0
        while k * hh <= L + 1:
            p = top + d * k * hh
            pen.line([p - n * 7, p + n * 7], WHITE, a_ax, 1)
            k += 1
        # wing axes and span
        pen.dashed([K['tip1'], K['tip-1']], GREY, a_ax * 0.6, 1, dash=4, gap=5)

    # --- trajectory parabola
    par_a = ss(T_TRACK + 0.1, T_TRACK + 0.9, t) * reset
    if par_a > 0.01:
        X, Y, msk = parabola(com, flip)
        pts = np.stack([X, Y], 1)
        n = len(pts)
        reveal = ss(T_TRACK, T_TRACK + 1.3, t)
        k = max(2, int(n * reveal))
        flick = 1.0
        if recalc > 0:
            flick = 0.35 + 0.65 * (np.sin(t * 90) > -0.2)
        ic = int(np.argmin(np.hypot(X - com[0], Y - com[1])))
        pen.dashed(pts[:min(k, ic + 1)], GREY, par_a * flick * 0.8, 1.0, dash=6, gap=6)
        if k > ic:
            pen.line(pts[ic:k], WHITE, par_a * flick, 1.8)
        if flip > 0.05:
            X0, Y0, m0 = parabola(com, 0.0)
            pen.dashed(np.stack([X0, Y0], 1), GREY, par_a * min(flip * 2, 1) * 0.45, 1, dash=3, gap=6)
        for j in range(8):
            s_ = ((t / PERIOD) * 4 + j / 8) % 1.0
            idx = int(s_ * (n - 2))
            if idx >= k - 1: continue
            p = pts[idx]; q = pts[idx + 1]
            mv = q - p; mv /= np.linalg.norm(mv) + 1e-9
            nn_ = np.array([-mv[1], mv[0]])
            pen.line([p - mv * 6 + nn_ * 5, p, p - mv * 6 - nn_ * 5], BLUE, par_a * 0.95 * flick, 1.5)
        end = pts[-1]
        ea = par_a * ss(T_TRACK + 0.9, T_TRACK + 1.3, t) * (1 - ss(7.42, 7.56, t))
        pen.line([end - (9, 9), end + (9, 9)], WHITE, ea, 1.4); pen.line([end - (9, -9), end + (9, -9)], WHITE, ea, 1.4)
        pen.ring(end, 16 + 4 * np.sin(t * 6), WHITE, ea * 0.7, 1)
        j0 = min(ic + 6, n - 1)
        vdir = pts[j0] - pts[ic]; vdir /= np.linalg.norm(vdir) + 1e-9
        v_len = 70 + 45 * ss(T_TRACK, 5.4, t)
        pen.arrow(com, com + vdir * v_len, BLUE if flip < 0.5 else WHITE, par_a, 2.0, 11)
        pen.ring(com, 7, WHITE, par_a, 1.2)
        pen.dot(com, 2.5, WHITE, par_a)

    # --- SEEK WING ROOT
    seek = win(t, 2.7, 4.15, 0.15) * reset
    if seek > 0.01:
        u = ss(2.7, 3.3, t)
        size = 160 * (1 - u) + 56 * u
        cx = melt + np.array([60, -40]) * (1 - u) + np.array([3 * np.sin(t * 13), 2 * np.cos(t * 17)]) * (1 - u)
        pen.brackets(cx[0] - size / 2, cx[1] - size / 2, size, size, WHITE, seek, L=12, lw=1.4)
        pen.line([cx - (0, size / 2 + 8), cx - (0, size / 2 - 4)], WHITE, seek); pen.line([cx + (0, size / 2 - 4), cx + (0, size / 2 + 8)], WHITE, seek)

    # --- MELT POINT reticle
    mp = win(t, 4.1, 6.3, 0.2) * reset
    if mp > 0.01:
        pulse = 0.5 + 0.5 * np.sin(t * 14)
        pen.ring(melt, 22 + 3 * pulse, WHITE, mp, 1.4)
        pen.circle(melt, 38, WHITE, mp * 0.8, 1, dashed=True, dash=4, gap=4, phase=t * 30)
        for a_ in (0, 90, 180, 270):
            v = np.array([np.cos(np.radians(a_)), np.sin(np.radians(a_))])
            pen.line([melt + v * 30, melt + v * 46], WHITE, mp, 1.4)

    # --- RECALC: radial search lines from COM
    if recalc > 0.01:
        r = np.random.default_rng(int(t * 30))
        for j in range(9):
            a_ = r.uniform(0, TAU); L = r.uniform(80, 420)
            pen.line([com, com + L * np.array([np.cos(a_), np.sin(a_)])], GREY, recalc * 0.6, 1)

    # --- moving blue dots + constellation lines
    dots = []
    for j, (k, off) in enumerate([(1, 0.1), (2, 0.55), (-1, 0.8)]):
        a_ = TAU * (k * t / PERIOD + off)
        dots.append(sun + (R + 26) * np.array([np.cos(a_), np.sin(a_)]))
    for j, off in enumerate((0.0, 0.5)):
        s = ((t / PERIOD) + off) % 1.0
        idx = int((1 - (1 - s) ** 1.0) * (len(spl) - 1))
        dots.append(spl[idx])
    dots.append(np.array([m, m + (H - 2 * m) * ((t / PERIOD * 2 + 0.3) % 1.0)]))
    dots.append(np.array([m + (W - 2 * m) * ((t / PERIOD + 0.7) % 1.0), H - m]))
    dots.append(eye.copy())
    dots.append(melt.copy())
    dots = np.array(dots)
    sizes = [7, 5, 9, 4, 6, 5, 5, 3, 4]
    cols = [BLUE, BLUE, NAVY, BLUE, BLUE, BLUE, NAVY, BLUE, BLUE]
    links = [(0, 7), (1, 3), (2, 4), (3, 8), (4, 0), (5, 2), (6, 4), (7, 8), (1, 5)]
    for (a_, b_) in links:
        pen.line([dots[a_], dots[b_]], (90, 110, 200), 0.35, 1)
    for j, (p, s_, c_) in enumerate(zip(dots, sizes, cols)):
        if j == 7:
            pen.line([p + (14, -6), p + (66, -34)], GREY, 0.6, 1)
            continue
        if j >= 7:
            pen.ring(p, 5, BLUE, 0.9, 1.4)
            continue
        pen.dot(p, s_, c_, 0.95)
        pen.ring(p, s_ + 6, GREY, 0.25, 1)

    # composite geometry
    geo = pen.im.resize((W, H), Image.LANCZOS)
    img.alpha_composite(geo)

    # ---------------- text
    wr = Writer(img)
    # coordinate labels on dots
    for j in (0, 1, 3, 4, 5, 6, 7):
        p = dots[j]
        off = (12, -16) if j != 7 else (70, -40)
        wr.text(p + off, 'x: %d  y: %d' % (p[0], p[1]), GREY, 0.95)

    # status block
    phase_name = ('ACQUIRE' if t < T_TRACK else 'TRACK' if t < 2.7 else 'SEEK' if t < 4.1 else
                  'MELT' if t < 5.45 else 'RECALC' if t < 6.2 else 'INVERTED' if t < 7.4 else 'RESET')
    v, alt, T = physics(t)
    model = 'BALLISTIC  g -9.81' if t < 5.45 or t >= 7.6 else ('BALLISTIC  g ?' if t < 6.2 else 'ASCENT  v_y > 0')
    lines = ['ICARUS.TRK  //  SOLVER 2.6',
             'PHASE   %s' % phase_name,
             'FRAME   %03d/240   t %05.2fs' % (int(t * 30) % 240, t),
             'MODEL   %s' % scramble(model, t, recalc * 0.5)]
    for i, s in enumerate(lines):
        wr.text((W - 44, 42 + i * 18), s, WHITE if i == 0 else GREY, 0.95, F_SMALL if i else F_HEAD, anchor='ra')

    # ACQUIRE
    if t < 1.3:
        a_ = win(t, 0.0, 1.3, 0.2)
        y = 40 + (H - 80) * ss(0.0, 1.1, t)
        img2 = Pen()
        img2.line([(m, y), (W - m, y)], BLUE, a_ * 0.8, 1)
        bx = np.array([200, 60, 880, 1290], float)
        tgt = np.array([K['tip-1'][0] - 10, K['tip1'][1] - 30, K['tip1'][0] + 10, K['toe'][1] + 14])
        bb = bx + (tgt - bx) * ss(0.0, 0.95, t)
        img2.brackets(bb[0], bb[1], bb[2] - bb[0], bb[3] - bb[1], WHITE, a_, L=22, lw=1.5)
        g2 = img2.im.resize((W, H), Image.LANCZOS)
        img.alpha_composite(g2)
        wr.text((bb[0] + 6, bb[1] - 22), 'ACQUIRE  SUBJECT 01', WHITE, a_, F_CMD, box=True)
        wr.text((44, 42), 'SCAN %03d%%' % int(100 * ss(0, 1.1, t)), WHITE, a_, F_SMALL)

    # LOCK ICARUS
    lk = win(t, T_TRACK, 2.75, 0.15)
    if lk > 0.01:
        p = K['neck'] + (60, 40)
        wr.text(p, 'LOCK ICARUS', WHITE, lk, F_CMD, box=True)
        wr.text(p + (0, 22), 'CANON %.1f H' % (np.linalg.norm(K['toe'] - K['crown']) / np.linalg.norm(K['crown'] - K['chin'])),
                GREY, lk)
        wr.text(K['tip1'] + (-150, -26), 'SPAN %.2f m' % (np.linalg.norm(K['tip1'] - K['tip-1']) / rig.S * 1.08), GREY, lk)

    # gaze label
    ga3 = win(t, 0.4, 2.7) + inverted
    if ga3 > 0.01:
        mid = eye + (sun - eye) * 0.45
        ang = np.degrees(np.arctan2(-(sun - eye)[1], (sun - eye)[0]))
        wr.text(mid + (10, 0), ('GAZE > SOL  %.1f' % ang) + '°', GREY, min(ga3, 1))

    # trajectory labels
    if par_a > 0.01:
        sgn = '-' if flip < 0.5 else '+'
        vv = v if flip < 0.5 else V0
        vtxt = scramble('v_y %s%05.1f m/s' % (sgn, vv), t, recalc * 0.7)
        atxt = scramble('ALT %06.1f m' % (alt if flip < 0.5 else 1240.0), t, recalc * 0.7)
        p = np.array([270.0, 742.0])
        wr.text(p, vtxt, WHITE, par_a, F_SMALL, box=True)
        wr.text(p + (0, 22), atxt, GREY, par_a, F_SMALL)
        wr.text(p + (0, 40), 'g  -9.81 m/s\u00b2', GREY, par_a, F_SMALL)
        X, Y, msk = parabola(com, flip)
        end = np.array([X[-1], Y[-1]])
        lab = 'IMPACT EST.' if flip < 0.5 else 'INTERCEPT'
        wr.text(end + ((-120, -6) if flip < 0.5 else (22, -6)), lab, WHITE, par_a * ss(T_TRACK + 0.9, T_TRACK + 1.3, t) * (1 - win(t, 5.9, 6.6, 0.1)) * (1 - ss(7.42, 7.56, t)), F_SMALL)

    # SEEK WING ROOT
    if seek > 0.01:
        u = ss(2.7, 3.3, t)
        lab = 'SEEK WING ROOT' if t < 3.35 else 'LOCK WING ROOT'
        wr.text(melt + (-235, -64), lab, WHITE, seek, F_CMD, box=True)
        wr.text(melt + (-235, -40), 'x: %d  y: %d' % (melt[0], melt[1]), GREY, seek)

    # MELT POINT
    if mp > 0.01:
        temp = 41.0 + 21.0 * ss(4.1, 5.0, t) + 0.4 * np.sin(t * 9) * ss(5.0, 5.2, t)
        wr.text(melt + (-250, 26), 'MELT POINT', WHITE, mp, F_CMD, box=True)
        wr.text(melt + (-250, 50), 'WAX %04.1f°C / 62.0' % temp, (255, 236, 200) if temp > 61.5 else GREY, mp)
        wr.text(melt + (-250, 68), 'FEATHERS LOST  %02d' % (4 + int(9 * ss(4.1, 5.4, t))), GREY, mp)

    # COUNTDOWN
    cd = ss(T_TRACK + 0.2, T_TRACK + 0.6, t) * reset
    if cd > 0.01:
        x0, y0 = W - 300, 1144
        if t < 5.45:
            s = 'T-%05.2f' % T
            wr.text((x0, y0 - 20), 'IMPACT IN', GREY, cd)
            wr.text((x0, y0), s, WHITE, cd, F_BIG)
        elif t < 6.2:
            wr.text((x0, y0 - 20), scramble('IMPACT IN', t, 0.4), GREY, cd)
            wr.text((x0, y0), scramble('T-00.0%d' % (int(t * 30) % 10), t, 0.6), WHITE, cd * (0.4 + 0.6 * (np.sin(t * 50) > 0)), F_BIG)
        else:
            tt = t - 6.2
            wr.text((x0, y0 - 20), 'NO IMPACT  //  ASCENT', GREY, cd)
            wr.text((x0, y0), 'T+%05.2f' % tt, WHITE, cd, F_BIG)

    # RECALC + REVEAL banners
    if recalc > 0.01:
        p = com + (-240, -150)
        wr.text(p, scramble('RECALCULATING', t, 0.15), WHITE, recalc, F_MID, box=True)
        wr.text(p + (0, 26), 'CHECK SIGN(v_y)', GREY, recalc * (0.5 + 0.5 * (np.sin(t * 40) > 0)))
        wr.text(p + (0, 44), 'CHECK FRAME  y-UP', GREY, recalc * ss(5.7, 5.8, t))
    rv = win(t, 6.25, 7.5, 0.15)
    if rv > 0.01:
        p = com + (-250, -150)
        wr.text(p, 'ARC INVERTED', WHITE, rv, F_MID, box=True)
        wr.text(p + (0, 28), 'SIGN(v_y) = +1', WHITE, rv * ss(6.4, 6.5, t))
        wr.text(p + (0, 46), 'NOT FALLING', GREY, rv * ss(6.55, 6.65, t))
        wr.text(p + (0, 70), 'RISING', (255, 248, 230), rv * ss(6.75, 6.85, t), F_BIG)
        wr.text(sun + (-70, -R - 58), 'INTERCEPT SOL', WHITE, rv * ss(6.9, 7.0, t), F_CMD, box=True)

    # ---------------- insets
    def inset(box, target, cap, a, zoom_=2, sub=''):
        if a <= 0.01: return
        x, y, s = box
        half = s // (2 * zoom_)
        tx = int(np.clip(target[0], half, W - half)); ty = int(np.clip(target[1], half, H - half))
        crop = Image.fromarray(base[ty - half:ty + half, tx - half:tx + half]).resize((s, s), Image.NEAREST)
        crop = crop.convert('RGBA')
        img.alpha_composite(Image.blend(Image.new('RGBA', crop.size, (0, 0, 0, 255)), crop, a), (x, y))
        p2 = Pen()
        p2.rect(x, y, s, s, GREY, a, 1)
        p2.brackets(x - 4, y - 4, s + 8, s + 8, WHITE, a, L=9, lw=1.2)
        p2.rect(tx - half, ty - half, 2 * half, 2 * half, WHITE, a * 0.8, 1)
        # leader line
        near_corner = np.array([x + (s if x < tx else 0), y + (0 if y > ty else s)], float)
        p2.line([near_corner, (tx - half if x < tx else tx + half, ty)], GREY, a * 0.6, 1)
        g3 = p2.im.resize((W, H), Image.LANCZOS)
        img.alpha_composite(g3)
        wr.text((x, y + s + 8), cap, WHITE, a, F_CMD, box=True)
        if sub:
            wr.text((x, y + s + 32), sub, GREY, a)

    boxL = (40, 872, 196)
    boxR = (W - 40 - 196, 872, 196)
    # left inset: gaze -> wing root -> gaze
    if t < 2.7 or t >= 6.3:
        a_ = (ss(0.5, 0.9, t) if t < 2.7 else ss(6.3, 6.6, t)) * (1 - ss(2.45, 2.7, t) if t < 2.7 else 1) * reset
        inset(boxL, eye + (0, -8), 'ZOOM GAZE' if t < 2.7 else 'GAZE LOCKED: SOL', a_, sub='x: %d  y: %d' % (eye[0], eye[1]))
    else:
        a_ = ss(2.75, 3.1, t) * (1 - ss(6.0, 6.3, t))
        inset(boxL, melt, 'ZOOM WING ROOT' if t < 4.1 else 'MELT POINT', a_,
              sub=('x: %d  y: %d' % (melt[0], melt[1])) if t < 4.1 else 'WAX  >62\u00b0C  FAILING')
    # right inset: lead foot -> tracked falling feather -> sun limb
    if t < 2.7:
        a_ = ss(1.4, 1.8, t) * (1 - ss(2.45, 2.7, t))
        inset(boxR, K['toe'] + (0, -30), 'ZOOM LEAD FOOT', a_, sub='ALT REF  SEA LEVEL')
    elif t < 5.45:
        a_ = ss(2.75, 3.1, t) * (1 - ss(5.2, 5.45, t))
        fp = feather_track(t, info)
        if fp is not None:
            inset(boxR, fp[:2], 'TRACK FEATHER %02d' % fp[2], a_, sub='DRIFT  x: %d  y: %d' % (fp[0], fp[1]))
    else:
        a_ = ss(5.5, 5.85, t) * reset
        inset(boxR, sun + (0, R - 6), 'ZOOM SOL LIMB', a_, sub='DIST  CLOSING' if t > 6.3 else 'DIST  ----')

    return np.array(img.convert('RGB'))
