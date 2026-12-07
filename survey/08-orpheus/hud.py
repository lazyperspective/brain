"""Analysis overlay: the machine watches Orpheus's head angle, measures the gap to
Eurydice, and counts toward the turn.  Everything periodic over 8 s."""
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pose
import compose as C

SC = 2                                   # supersampled overlay
W, H = C.OUT_W, C.OUT_H
FONT_R = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf'
FONT_B = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf'
FONT_M = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf'
_fonts = {}


def font(sz, kind='r'):
    k = (sz, kind)
    if k not in _fonts:
        path = {'r': FONT_R, 'b': FONT_B, 'm': FONT_M}[kind]
        _fonts[k] = ImageFont.truetype(path, sz * SC)
    return _fonts[k]


WHITE = (236, 236, 244, 255)
GREY = (150, 150, 162, 255)
DIM = (96, 96, 110, 255)
BLUE = (34, 64, 255, 255)
BLUE_L = (70, 110, 255, 255)
PHI = (1 + 5 ** 0.5) / 2


def sm(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def win(u, a, b, fade=0.02):
    """1 inside [a,b] with soft edges (u, a, b in loop fraction)"""
    return sm((u - a) / fade) * (1 - sm((u - b) / fade))


def alpha(c, a):
    return (c[0], c[1], c[2], int(c[3] * max(0.0, min(1.0, a))))


class Pen:
    def __init__(self):
        self.im = Image.new('RGBA', (W * SC, H * SC), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def P(self, p):
        return (p[0] * SC, p[1] * SC)

    def line(self, a, b, col, w=1.0):
        self.d.line([self.P(a), self.P(b)], fill=col, width=max(1, int(round(w * SC))))

    def poly(self, pts, col, w=1.0):
        self.d.line([self.P(p) for p in pts], fill=col, width=max(1, int(round(w * SC))), joint='curve')

    def dashed(self, a, b, col, dash=6, gap=5, w=1.0, phase=0.0):
        a = np.asarray(a, float); b = np.asarray(b, float)
        L = np.linalg.norm(b - a)
        if L < 1:
            return
        d = (b - a) / L
        s = -(phase % (dash + gap))
        while s < L:
            s0, s1 = max(s, 0), min(s + dash, L)
            if s1 > s0:
                self.line(a + d * s0, a + d * s1, col, w)
            s += dash + gap

    def circle(self, c, r, col, w=1.0, fill=None):
        x, y = c
        self.d.ellipse([(x - r) * SC, (y - r) * SC, (x + r) * SC, (y + r) * SC], outline=col, fill=fill,
                       width=max(1, int(round(w * SC))))

    def dcircle(self, c, r, col, n=None, w=1.0, rot=0.0, duty=0.55):
        n = n or max(12, int(r * 0.9))
        for i in range(n):
            a0 = rot + 2 * math.pi * i / n
            a1 = a0 + 2 * math.pi / n * duty
            self.d.arc([(c[0] - r) * SC, (c[1] - r) * SC, (c[0] + r) * SC, (c[1] + r) * SC],
                       math.degrees(a0), math.degrees(a1), fill=col, width=max(1, int(round(w * SC))))

    def arc(self, c, r, a0, a1, col, w=1.0):
        self.d.arc([(c[0] - r) * SC, (c[1] - r) * SC, (c[0] + r) * SC, (c[1] + r) * SC],
                   a0, a1, fill=col, width=max(1, int(round(w * SC))))

    def rect(self, x0, y0, x1, y1, col, w=1.0, fill=None):
        self.d.rectangle([x0 * SC, y0 * SC, x1 * SC, y1 * SC], outline=col, fill=fill, width=max(1, int(round(w * SC))))

    def text(self, p, s, col, sz=13, kind='r', anchor='la'):
        self.d.text(self.P(p), s, fill=col, font=font(sz, kind), anchor=anchor)

    def tlen(self, s, sz=13, kind='r'):
        return self.d.textlength(s, font=font(sz, kind)) / SC

    def dot(self, c, r, col=BLUE, ring=True, ringcol=DIM):
        self.circle(c, r, None, fill=col)
        if ring:
            self.dcircle(c, r + 5, ringcol, n=10, w=1)

    def bracket(self, c, r, col, w=1.2, k=0.35):
        x, y = c
        L = r * k
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = x + sx * r, y + sy * r
                self.line((cx, cy), (cx - sx * L, cy), col, w)
                self.line((cx, cy), (cx, cy - sy * L), col, w)

    def label(self, p, s, col=WHITE, sz=13, kind='m', box=False, inv=False, a=1.0):
        tw = self.tlen(s, sz, kind)
        x, y = p
        if inv:
            self.rect(x - 5, y - 3, x + tw + 5, y + sz + 4, None, fill=alpha(WHITE, a))
            self.text((x, y), s, (0, 0, 0, int(255 * a)), sz, kind)
        else:
            if box:
                self.rect(x - 5, y - 3, x + tw + 5, y + sz + 4, alpha(col, a * 0.8), 1, fill=(0, 0, 0, int(150 * a)))
            self.text((x, y), s, alpha(col, a), sz, kind)
        return tw


def coord_text(p):
    # coordinates in the HUD's own 400 x 500 analysis space
    return f"x: {int(p[0] / W * 400):3d}  y: {int(p[1] / H * 500):3d}"


# ------------------------------------------------------------------ the golden construction
def golden_squares(n=9):
    """rectangle [0,PHI]x[0,1]; returns list of squares (x,y,s,corner) and arcs, plus eye"""
    x, y, w, h = 0.0, 0.0, PHI, 1.0
    sq = []
    for i in range(n):
        k = i % 4
        if k == 0:      # square on the left
            s = h; sq.append((x, y, s, 'L')); x += s; w -= s
        elif k == 1:    # square on top
            s = w; sq.append((x, y, s, 'T')); y += s; h -= s
        elif k == 2:    # square on right
            s = h; sq.append((x + w - s, y, s, 'R')); w -= s
        else:           # bottom
            s = w; sq.append((x, y + h - s, s, 'B')); h -= s
    eye = (x + w / 2, y + h / 2)
    return sq, eye


SQ, EYE = golden_squares(10)


def spiral_pts(sq, xf):
    pts = []
    for (x, y, s, k) in sq:
        # arc centres so the spiral is continuous (L: centre at bottom-right ... )
        if k == 'L':
            c, a0 = (x + s, y + s), math.pi
        elif k == 'T':
            c, a0 = (x, y + s), 1.5 * math.pi
        elif k == 'R':
            c, a0 = (x, y), 0.0
        else:
            c, a0 = (x + s, y), 0.5 * math.pi
        for j in range(13):
            a = a0 + (math.pi / 2) * j / 12
            pts.append(xf((c[0] + s * math.cos(a), c[1] + s * math.sin(a))))
    return pts


def ecg(ph):
    """one heartbeat shape over phase 0..1"""
    v = 0.0
    v += 0.12 * math.exp(-((ph - 0.12) / 0.03) ** 2)
    v -= 0.12 * math.exp(-((ph - 0.2) / 0.008) ** 2)
    v += 1.0 * math.exp(-((ph - 0.225) / 0.009) ** 2)
    v -= 0.28 * math.exp(-((ph - 0.25) / 0.01) ** 2)
    v += 0.22 * math.exp(-((ph - 0.42) / 0.045) ** 2)
    return v


def bpm_at(t):
    u = (t % 8.0) / 8.0
    if u < 0.915:
        return 58 + 66 * (u / 0.915) ** 1.7
    return 124 - 66 * sm((u - 0.915) / 0.085)


# beat phase integrated and normalised to an integer number of beats per loop
_TS = np.linspace(0, 8, 4001)
_B = np.array([bpm_at(x) for x in _TS]) / 60.0
_PH = np.concatenate([[0], np.cumsum((_B[1:] + _B[:-1]) / 2 * np.diff(_TS))])
NBEATS = round(_PH[-1])
_PH *= NBEATS / _PH[-1]


def beat_phase(t):
    k = math.floor(t / 8.0)
    return float(np.interp(t - 8 * k, _TS, _PH)) + NBEATS * k


# ------------------------------------------------------------------ inset render of the head
def head_inset(t, info, cam, size, who='o', fov=21.0):
    """zoomed re-render of Orpheus's head through the same camera direction, dithered"""
    import scene as S
    P, _ = pose.build(t)
    J = info['J'] if who == 'o' else info['E']
    hc = J['head'] + np.array([0.0, 0.02, 0.0]) if who == 'o' else J['chest'] * 0.5 + J['head'] * 0.5
    if who != 'o':
        P[S.G_STAIR + 6] = 100.0      # isolate her (no stair) in the zoom
    dirv = pose.nrm(cam[0:3] - hc)
    pos = hc + dirv * 1.25
    f = pose.nrm(hc - pos); r = pose.nrm(np.cross(f, [0, 1, 0])); u = np.cross(r, f)
    camh = np.concatenate([pos, f, r, u, [math.tan(math.radians(fov) / 2)]])
    cells = size // 4
    R = cells * 2
    lum = np.zeros((R, R), np.float32); dep = np.zeros((R, R), np.float32)
    mat = np.zeros((R, R), np.int32); aux = np.zeros((R, R), np.float32)
    S.render(P, camh, R, R, lum, dep, mat, aux)
    tone = C.tonemap(lum, mat).reshape(cells, 2, cells, 2).mean(axis=(1, 3))
    bay = C.bayer_grid(cells, cells)
    f_ = int(round(t * C.FPS)) % C.NFR
    rs = np.random.default_rng(77 + f_ // 2)
    sh = (rs.random((cells, cells)) - 0.5) * 0.08
    v = np.clip(tone, 0, 1) * 5
    lvl = np.clip(np.floor(v) + ((v - np.floor(v)) > (bay + sh)), 0, 5).astype(np.int32)
    if who != 'o':
        dens = C.eury_density(t)
        oy, ox = (f_ * 3) % 8, (f_ * 5) % 8
        b8 = np.roll(np.roll(C.bayer8(), oy, 0), ox, 1)
        b8 = np.tile(b8, (cells // 8 + 1, cells // 8 + 1))[:cells, :cells]
        lvl = np.where(b8 < 0.35 + 0.65 * dens, lvl, np.maximum(lvl - 1, 0))
    col = C.VIOLET[lvl]
    blk = np.repeat(np.repeat(col, 4, 0), 4, 1)
    m = np.zeros((4, 4), np.float32); m[:3, :3] = 1
    img = blk * np.tile(m, (cells, cells))[..., None]
    # head-local axes projected in the inset camera (for the protractor)
    hm = J['headm']
    def proj(p):
        q = p - pos
        z = np.dot(q, f)
        x = np.dot(q, r) / (z * camh[12]); y = np.dot(q, u) / (z * camh[12])
        return np.array([(x + 1) * 0.5 * size, (1 - y) * 0.5 * size])
    eye = J['head'] + hm[0:3] * 0.085 * 1.1 + hm[3:6] * 0.0
    return img.astype(np.float32), proj, eye


def draw(img, t, info, cam, extra):
    u = (t % 8.0) / 8.0
    f = int(round(t * C.FPS)) % C.NFR
    pen = Pen()
    Wc, Hc = C.CW * C.CELL, C.CH * C.CELL

    def pj(p):
        s, z = pose.project(cam, Wc, Hc, p)
        return s

    J, E = info['J'], info['E']
    yaw = info['yaw']
    hm = J['headm']
    o_head = pj(J['head'] + np.array([0, 0.01, 0]))
    o_eye = pj(J['head'] + hm[0:3] * 0.095 * 1.1 + hm[3:6] * 0.0)
    gaze_end = pj(J['head'] + hm[0:3] * 0.9)
    e_head = pj(E['head'])
    lc, la, lu, ln = info['lyre']
    lyre_c = pj(lc + lu * 0.22)
    o_foot_f = pj(J['rtoe'])
    o_foot_b = pj(J['ltoe'])
    e_hand = pj(E['lha'])
    o_top = pj(J['head'] + np.array([0, 0.15, 0]))
    reset = u >= 0.915
    rz = sm((u - 0.915) / 0.02) * (1 - sm((u - 0.975) / 0.02))     # reset flash envelope
    calm = 1 - sm((u - 0.915) / 0.02)          # story elements: gone after the reset
    geo = 1 - rz                               # base geometry: returns after the flash
    rest = sm((u - 0.95) / 0.05)               # base geometry retracts to its opening state

    # ---------------------------------------------------------- stair incline guide (always)
    R_, H_ = pose.R_RUN, pose.H_RISE
    s = info['s']
    zc = 0.0
    nos = []
    for j in range(-14, 12):
        x = (j + 0.5) * R_ - s * R_
        y = j * H_ - s * H_ + 0.01
        nos.append(pj([x, y, zc]))
    a_lo, a_hi = nos[2], nos[-3]
    draw_in = sm(u / 0.1) * (1 - rest)
    mid = a_lo + (a_hi - a_lo) * draw_in
    pen.dashed(a_lo, mid, alpha(GREY, 0.75 * geo), 7, 6, 1, phase=-u * 13 * 8)
    for k, p in enumerate(nos[2:-3]):
        if p[0] < mid[0] and 0 < p[0] < W:
            d = (a_hi - a_lo) / np.linalg.norm(a_hi - a_lo)
            nrm = np.array([d[1], -d[0]])
            pen.line(p - nrm * 4, p + nrm * 4, alpha(GREY, 0.6 * geo), 1)
    ang = math.degrees(math.atan2(-(a_hi - a_lo)[1], (a_hi - a_lo)[0]))
    # incline angle readout near the lower end
    base = nos[13]
    pen.arc(base, 46, -ang, 0, alpha(WHITE, 0.8 * geo), 1)
    pen.line(base, base + np.array([70, 0]), alpha(DIM, geo), 1)
    pen.label(base + np.array([54, -26]), f"INCLINE {math.degrees(math.atan2(H_, R_)):.1f}°", GREY, 11, 'r', a=geo)

    # ---------------------------------------------------------- golden construction around the pair
    # spiral eye pinned to his eye, unrolling down the stair to her
    span = np.linalg.norm(e_head - o_eye)
    ref = np.array([0.5 - EYE[0], -(0.5 - EYE[1])])          # eye -> centre of first square (y flipped)
    want = (e_head - o_eye)
    rot = math.atan2(want[1], want[0]) - math.atan2(ref[1], ref[0])
    scale = span / np.linalg.norm(ref) * 0.62
    cr, sr = math.cos(rot), math.sin(rot)
    def xf(q):
        qx = (q[0] - EYE[0]) * scale
        qy = -(q[1] - EYE[1]) * scale
        return (o_eye[0] + cr * qx - sr * qy, o_eye[1] + sr * qx + cr * qy)
    def quad(x, y, w_, h_, col, wd=1):
        pts = [xf((x, y)), xf((x + w_, y)), xf((x + w_, y + h_)), xf((x, y + h_)), xf((x, y))]
        pen.poly(pts, col, wd)
    gl = 0.85 * geo
    quad(0, 0, PHI, 1, alpha(GREY, 0.6 * gl))
    for (x, y, sq, k) in SQ[:7]:
        quad(x, y, sq, sq, alpha(DIM, 0.6 * gl))
    sp = spiral_pts(SQ, xf)
    nsp = int(len(sp) * (0.25 + 0.75 * sm(u / 0.16) * (1 - rest)))
    pen.poly(sp[:nsp], alpha(WHITE, 0.85 * gl), 1.3)
    cc = xf((0.5, 0.5))
    pen.dcircle(cc, 0.5 * scale, alpha(DIM, gl), n=48, rot=u * 2 * math.pi)

    # ---------------------------------------------------------- travelling dots on the geometry
    for i in range(6):
        ph = (u * (1 + i % 2) + i / 6) % 1.0
        k = int(ph * (len(sp) - 1) * 0.6)
        p = np.array(sp[k])
        pen.dot(p, 4 if i % 3 else 7, BLUE, ring=True)
        if i % 2 == 0:
            pen.text(p + np.array([12, -16]), coord_text(p), alpha(GREY, geo), 11)
    for i in range(4):
        ph = (u * 2 + i / 4) % 1.0
        p = a_lo + (a_hi - a_lo) * ph
        pen.dot(p, 3.5, BLUE_L, ring=False)
    # thin connecting web between dots and key points
    web = [o_eye, e_head, lyre_c, o_foot_f, nos[6]]
    for i in range(len(web)):
        for j2 in range(i + 1, len(web)):
            if (i + j2 + f // 60) % 3 == 0:
                pen.line(web[i], web[j2], alpha((70, 80, 150, 255), 0.5 * geo), 1)

    # ---------------------------------------------------------- phase: lock the head
    lockh = sm((u - 0.06) / 0.04) * calm
    if lockh > 0:
        r = 52 + 30 * (1 - sm((u - 0.06) / 0.05))
        pen.bracket(o_head, r, alpha(WHITE, lockh), 1.3)
        pen.label(o_head + np.array([r + 12, -r]), "LOCK HEAD", WHITE, 12, 'm', box=True, a=lockh)
        pen.text(o_head + np.array([r + 12, -r + 20]), coord_text(o_head), alpha(GREY, lockh), 11)

    # ---------------------------------------------------------- phase: seek / lock the follower
    seek = win(u, 0.17, 0.27, 0.015) * calm
    lockf = sm((u - 0.27) / 0.03) * calm
    if seek > 0:
        for k in range(3):
            rr = 30 + ((u * 40 + k / 3) % 1.0) * 90
            pen.dcircle(e_head, rr, alpha(BLUE_L, seek * (1 - rr / 120)), n=28, w=1.2)
        pen.label(e_head + np.array([-150, -110]), "SEEK FOLLOWER", WHITE, 12, 'm', box=True, a=seek)
        sig = 0.2 + 0.25 * abs(math.sin(u * 90))
        pen.text(e_head + np.array([-150, -88]), f"SIGNAL {sig:0.2f}  WEAK", alpha(GREY, seek), 11)
    dens = C.eury_density(t)
    if lockf > 0:
        flick = 0.55 + 0.45 * dens
        pen.bracket(e_head + np.array([0, 60]), 70, alpha(WHITE, lockf * flick), 1.2, 0.25)
        pen.label(e_head + np.array([-150, -110]), "LOCK EURYDICE", WHITE, 12, 'm', box=True, a=lockf)
        pen.text(e_head + np.array([-150, -88]), f"PRESENCE {dens:0.2f}", alpha(GREY, lockf), 11)

    # ---------------------------------------------------------- the gap: his eye to her
    gap = win(u, 0.32, 0.93, 0.02)
    if gap > 0:
        g = gap * calm
        a, b = o_eye, e_head
        ln_ = np.linalg.norm(b - a)
        d = (b - a) / ln_
        nn = np.array([-d[1], d[0]])
        pen.line(a, a + (b - a) * sm((u - 0.32) / 0.05), alpha(WHITE, 0.9 * g), 1.2)
        steps = pose.EURY_BEHIND
        for k in range(steps + 1):
            p = a + (b - a) * k / steps
            pen.line(p - nn * 6, p + nn * 6, alpha(WHITE, 0.8 * g), 1)
        midp = a + (b - a) * 0.5 + nn * 26
        dist = np.linalg.norm(E['head'] - J['head'])
        pen.label(midp + np.array([-60, -8]), f"GAP {steps} STEPS  {dist:.2f} m", WHITE, 12, 'm', box=True, a=g)

    # ---------------------------------------------------------- gaze ray + yaw arc on the main image
    gz = sm((u - 0.1) / 0.05) * calm
    if gz > 0:
        dv = gaze_end - o_eye
        dv = dv / (np.linalg.norm(dv) + 1e-9)
        pen.dashed(o_eye, o_eye + dv * 150, alpha(WHITE, gz), 5, 4, 1.2, phase=-u * 120)
        pen.dot(o_eye, 3, BLUE, ring=False)

    # ---------------------------------------------------------- inset A: the head, watched
    ia_x, ia_y, ia_s = 40, 104, 296
    show_a = sm((u - 0.07) / 0.05) * calm + rz * 0.0
    if show_a > 0.01:
        inset, proj, eye3 = head_inset(t, info, cam, ia_s)
        y0, x0 = ia_y, ia_x
        reg = img[y0:y0 + ia_s, x0:x0 + ia_s]
        img[y0:y0 + ia_s, x0:x0 + ia_s] = reg * (1 - show_a) + inset * show_a
        pen.rect(x0, y0, x0 + ia_s, y0 + ia_s, alpha(GREY, show_a), 1)
        # protractor around the head inside the inset
        hc = proj(J['head'])
        hc = (x0 + hc[0], y0 + hc[1])
        rr = 112
        pen.dcircle(hc, rr, alpha(DIM, show_a), n=60, rot=0)
        # forward reference (yaw 0 direction) and current gaze, as seen in the inset
        fw0 = pose.rot_y(np.array([1.0, 0, 0]), 0.0)
        p0 = proj(J['head'] + fw0 * 0.2); p0 = np.array([x0 + p0[0], y0 + p0[1]])
        pg = proj(J['head'] + hm[0:3] * 0.2); pg = np.array([x0 + pg[0], y0 + pg[1]])
        pb = proj(J['head'] + pose.rot_y(np.array([1.0, 0, 0]), math.radians(90)) * 0.2)
        pb = np.array([x0 + pb[0], y0 + pb[1]])
        hcv = np.array(hc)
        def ray(p, col, w=1.0, dash=False):
            dv = p - hcv
            dv = dv / (np.linalg.norm(dv) + 1e-9)
            if dash:
                pen.dashed(hcv, hcv + dv * rr, col, 4, 4, w)
            else:
                pen.line(hcv, hcv + dv * rr, col, w)
            return hcv + dv * rr
        e0 = ray(p0, alpha(GREY, show_a), 1)
        el = ray(pb, alpha(WHITE, show_a), 1, dash=True)
        eg = ray(pg, alpha(BLUE_L, show_a), 2)
        pen.dot(eg, 4, BLUE, ring=False)
        pen.text(el + np.array([-8, -18]), "LIMIT", alpha(WHITE, show_a), 10, 'm')
        pen.text(e0 + np.array([4, 4]), "0°", alpha(GREY, show_a), 10)
        # caption bar
        cap = f"WATCH HEAD ANGLE"
        pen.rect(x0, y0 + ia_s, x0 + ia_s, y0 + ia_s + 22, alpha(GREY, show_a), 1, fill=(0, 0, 0, int(200 * show_a)))
        pen.text((x0 + 8, y0 + ia_s + 4), cap, alpha(WHITE, show_a), 11, 'm')
        warn = yaw > 45
        pen.text((x0 + ia_s - 8, y0 + ia_s + 4), f"YAW {yaw:+05.1f}° / 90°", alpha(WHITE if warn else GREY, show_a), 11, 'b' if warn else 'r', anchor='ra')
        # yaw bar
        bw = ia_s - 16
        pen.rect(x0 + 8, y0 + ia_s + 28, x0 + 8 + bw, y0 + ia_s + 34, alpha(DIM, show_a), 1)
        pen.rect(x0 + 8, y0 + ia_s + 28, x0 + 8 + bw * min(yaw / 90.0, 1), y0 + ia_s + 34, None, fill=alpha(BLUE if yaw < 60 else WHITE, show_a))
        pen.text((x0, y0 - 18), "A", alpha(GREY, show_a), 11, 'b')
        pen.text((x0 + 14, y0 - 18), coord_text(o_head), alpha(DIM, show_a), 11)
        # leader from the inset to the head on the main image
        pen.dashed((x0 + ia_s, y0 + ia_s * 0.5), o_head + np.array([-50, 0]), alpha(DIM, show_a), 3, 4, 1)

    # ---------------------------------------------------------- inset B: the follower (crop of the image)
    ib_x, ib_y, ib_s = 40, 800, 188
    show_b = sm((u - 0.28) / 0.04) * calm
    if show_b > 0.01:
        insb, projb, _ = head_inset(t, info, cam, ib_s, who='e', fov=24.0)
        reg = img[ib_y:ib_y + ib_s, ib_x:ib_x + ib_s]
        img[ib_y:ib_y + ib_s, ib_x:ib_x + ib_s] = reg * (1 - show_b) + insb * show_b
        pen.rect(ib_x, ib_y, ib_x + ib_s, ib_y + ib_s, alpha(GREY, show_b), 1)
        pen.dashed((ib_x + ib_s, ib_y + ib_s / 2), e_head + np.array([-40, 20]), alpha(DIM, show_b), 3, 4, 1)
        hb = projb(E['head']); hb = (ib_x + hb[0], ib_y + hb[1])
        pen.bracket(hb, 22, alpha(WHITE, show_b * (0.5 + 0.5 * dens)), 1, 0.4)
        pen.rect(ib_x, ib_y + ib_s, ib_x + ib_s, ib_y + ib_s + 22, alpha(GREY, show_b), 1, fill=(0, 0, 0, int(200 * show_b)))
        pen.text((ib_x + 8, ib_y + ib_s + 4), "TRACK FOLLOWER", alpha(WHITE, show_b), 11, 'm')
        # presence trace
        for k in range(46):
            tt = t - (45 - k) * 0.033
            dv = C.eury_density(tt % 8.0)
            xx = ib_x + 6 + k * 4
            pen.line((xx, ib_y + ib_s + 52), (xx, ib_y + ib_s + 52 - dv * 20), alpha(BLUE_L if k == 45 else GREY, show_b), 2)
        pen.text((ib_x, ib_y + ib_s + 56), f"PRESENCE {dens:0.2f}  {'SOLID' if dens > 0.55 else 'SPARSE'}", alpha(GREY, show_b), 10)
        pen.text((ib_x, ib_y - 18), "B", alpha(GREY, show_b), 11, 'b')

    # ---------------------------------------------------------- inset C: lyre strings
    ic_x, ic_y, ic_s = 352, 104, 160
    show_c = sm((u - 0.12) / 0.04) * calm
    if show_c > 0.01:
        pen.rect(ic_x, ic_y, ic_x + ic_s, ic_y + ic_s, alpha(GREY, show_c), 1, fill=(0, 0, 0, int(210 * show_c)))
        pu = info['pluck']
        since = pu - 0.18 if pu > 0.18 else pu + 0.82
        amp = math.exp(-since * 3.0)
        struck = [3, 5, 1, 4][int((t % 8.0) // 2)]
        for k in range(7):
            xx = ic_x + 22 + k * (ic_s - 44) / 6
            a_k = amp * (1.0 if k == struck else 0.25 * math.exp(-abs(k - struck)))
            pts = []
            for j in range(41):
                v = j / 40
                ph = 2 * math.pi * (t * 7 * (1 + 0.125 * k)) + k
                pts.append((xx + a_k * 9 * math.sin(math.pi * v) * math.sin(ph), ic_y + 16 + v * (ic_s - 40)))
            pen.poly(pts, alpha(WHITE if k == struck else GREY, show_c), 1.4 if k == struck else 1)
            pen.text((xx, ic_y + ic_s - 18), str(k + 1), alpha(BLUE_L if k == struck else DIM, show_c), 9, anchor='ma')
        pen.dot((ic_x + 22 + struck * (ic_s - 44) / 6, ic_y + 16 + 0.5 * (ic_s - 40)), 3, BLUE, ring=False)
        cx, cy = int(lyre_c[0]) - 40, int(lyre_c[1]) - 40
        pen.bracket(lyre_c, 46, alpha(WHITE, show_c * 0.8), 1, 0.3)
        pen.rect(ic_x, ic_y + ic_s, ic_x + ic_s, ic_y + ic_s + 22, alpha(GREY, show_c), 1, fill=(0, 0, 0, int(200 * show_c)))
        pen.text((ic_x + 8, ic_y + ic_s + 4), "LOCK LYRE STRINGS", alpha(WHITE, show_c), 11, 'm')
        pu = info['pluck']
        since = pu - 0.18 if pu > 0.18 else pu + 0.82
        amp = math.exp(-since * 3.0)
        note = ['E4 329.6', 'G4 392.0', 'A4 440.0', 'D4 293.7'][int((t % 8.0) // 2)]
        pen.text((ic_x, ic_y + ic_s + 28), f"STRING {struck + 1}  {note} Hz", alpha(GREY, show_c), 10)
        pen.text((ic_x, ic_y + ic_s + 42), f"AMPL {amp:0.2f}", alpha(GREY, show_c), 10)
        pen.text((ic_x, ic_y - 18), "C", alpha(GREY, show_c), 11, 'b')
        pen.dashed((ic_x + ic_s, ic_y + ic_s * 0.6), lyre_c + np.array([-46, 0]), alpha(DIM, show_c), 3, 4, 1)

    # ---------------------------------------------------------- heartbeat
    ex, ey, ew, eh = 724, 1196, 320, 92
    pen.rect(ex, ey, ex + ew, ey + eh, alpha(GREY, 0.8 * calm + 0.2), 1, fill=(0, 0, 0, 170))
    pts = []
    for k in range(ew - 12):
        tt = t - (ew - 12 - k) * (2.6 / (ew - 12))
        ph = beat_phase(tt) % 1.0
        v = ecg(ph)
        pts.append((ex + 6 + k, ey + eh * 0.62 - v * eh * 0.48))
    pen.poly(pts, alpha(WHITE, 0.95), 1.3)
    pen.dot(pts[-1], 3, BLUE, ring=False)
    bpm = bpm_at(t)
    pen.text((ex + 8, ey + 6), "PULSE", alpha(GREY, 1), 10, 'm')
    pen.text((ex + ew - 8, ey + 6), f"{bpm:5.1f} BPM", alpha(WHITE, 1), 12, 'b', anchor='ra')
    pen.text((ex, ey - 18), "D", alpha(GREY, 1), 11, 'b')
    pen.text((ex + 14, ey - 18), "HEART OF THE CLIMBER", alpha(DIM, 1), 10)

    # ---------------------------------------------------------- DO NOT TURN
    dnt = win(u, 0.42, 0.915, 0.01)
    if dnt > 0:
        rate = 1.2 + 9.0 * ((u - 0.42) / 0.5) ** 2
        on = (math.sin(2 * math.pi * rate * (u - 0.42) * 8) > -0.2) or u < 0.5
        txt = "DO NOT TURN"
        p = o_head + np.array([-250, -132])
        if on:
            pen.label(p, txt, WHITE, 18, 'b', inv=u > 0.7, box=u <= 0.7, a=dnt)
        if u > 0.62:
            pen.label(p + np.array([0, 30]), f"HEAD YAW {yaw:4.1f}°  LIMIT 90°", WHITE, 11, 'm', a=dnt)
        if u > 0.8:
            pen.label(p + np.array([0, 48]), "TURN IMMINENT", WHITE, 11, 'b', a=dnt * (0.6 + 0.4 * math.sin(u * 300)))

    # ---------------------------------------------------------- reset
    if rz > 0.01:
        pen.label((W / 2 - 92, H * 0.42), "LOOP RESET", WHITE, 22, 'b', inv=True, a=rz)
        pen.text((W / 2 - 92, H * 0.42 + 36), "HEAD YAW -> 0.0°   GAP -> HOLD", alpha(GREY, rz), 11)
        pen.text((W / 2 - 92, H * 0.42 + 52), "ASCENT RESTARTS AT STEP 0", alpha(GREY, rz), 11)

    # ---------------------------------------------------------- header + log
    pen.text((40, 36), "ORPHEUS / ASCENT FROM THE UNDERWORLD", alpha(WHITE, 1), 13, 'm')
    pen.text((40, 56), "SUBJECT A ORPHEUS   SUBJECT B EURYDICE", alpha(GREY, 1), 11)
    steps_left = 4 - int(info['s'])
    pen.text((W - 40, 36), f"DAYLIGHT IN {steps_left:02d} STEPS", alpha(WHITE, 1), 13, 'm', anchor='ra')
    pen.text((W - 40, 56), f"T {t % 8.0:05.2f} / 08.00 S", alpha(GREY, 1), 11, anchor='ra')
    log = [(0.0, "SEEK ASCENT VECTOR", "OK"), (0.07, "LOCK HEAD / SUBJECT A", "OK"),
           (0.12, "LOCK LYRE STRINGS", "OK"), (0.17, "SEEK FOLLOWER", "WEAK"),
           (0.27, "LOCK EURYDICE", "FLICKER"), (0.34, "MEASURE GAP", "6 STEPS"),
           (0.42, "RULE: DO NOT TURN", "ARMED"), (0.62, "HEAD YAW RISING", "WARN"),
           (0.8, "TURN IMMINENT", "!!"), (0.915, "RESET", "LOOP")]
    shown = [l for l in log if u >= l[0]][-5:]
    if u >= 0.975:
        shown = [log[0]]
    for i, (t0, a, b) in enumerate(shown):
        yy = 1206 + i * 17
        age = u - t0
        col = WHITE if age < 0.06 else GREY
        pen.text((40, yy), f"> {a}", alpha(col, 1), 11)
        pen.text((330, yy), b, alpha(col, 1), 11, 'b' if b in ('WARN', '!!', 'LOOP') else 'r', anchor='ra')

    ov = pen.im.resize((W, H), Image.LANCZOS)
    ov = np.asarray(ov).astype(np.float32)
    a = ov[..., 3:4] / 255.0
    out = img * (1 - a) + ov[..., :3] * a
    # reset glitch: horizontal band displacement for a few frames
    if 0.915 <= u < 0.95:
        rs = np.random.default_rng(f)
        for _ in range(9):
            y0 = rs.integers(0, H - 40); hgt = rs.integers(4, 40); dx = rs.integers(-40, 40)
            out[y0:y0 + hgt] = np.roll(out[y0:y0 + hgt], dx, axis=1)
    return out
