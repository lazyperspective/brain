"""Analysis overlay: mirrored geometry, tracking, insets, story labels."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import scene3d as S
import cam as C
import rig
import compose as K

W, H = 1080, 1350
SSA = 2   # supersampling for vector geometry
TAU = 2 * math.pi
FONT = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf'
FONTB = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf'
F11 = ImageFont.truetype(FONT, 11)
F12 = ImageFont.truetype(FONT, 12)
F13 = ImageFont.truetype(FONTB, 13)
F15 = ImageFont.truetype(FONTB, 15)
F22 = ImageFont.truetype(FONTB, 22)

WHITE = (236, 240, 248)
GREY = (150, 158, 172)
DGREY = (92, 98, 112)
BLUE = (38, 82, 255)
BLUE2 = (90, 130, 255)
AMBER = (255, 208, 64)

INS = 224
BOX_A = (832, 36)       # subject head inset
BOX_B = (832, 1090)     # reflection inset (flipped)
BOX_D = (24, 36)        # difference inset


def ss(a, b, x):
    return S.sstep(a, b, x)


def win(t, a, b, fade=0.18):
    """1 inside [a,b] with soft edges, periodic"""
    t = t % S.LOOP
    return ss(a - fade, a, t) * (1 - ss(b, b + fade, t))


# ---------------------------------------------------------------- measurements
KEYS = ['crown', 'eyeR', 'nose', 'chin', 'shL', 'elbL', 'wrL', 'tipL', 'neck', 'hip', 'kneeR']


def measure(d3):
    cam = K.get_cam()
    P = {}
    for k in KEYS + ['eyeL', 'head', 'mouth', 'shR', 'wrR', 'kneeL']:
        P['A_' + k] = C.project(cam, d3['A_' + k], W, H)
        P['E_' + k] = C.mirror_project(cam, d3['A_' + k], W, H)   # where the reflection should be
        P['B_' + k] = C.mirror_project(cam, d3['B_' + k], W, H)   # where it is
    dev = np.mean([np.linalg.norm(P['B_' + k] - P['E_' + k]) for k in KEYS])
    return P, dev


def stats(t, dev):
    st = S.story(t)
    gz = st['gaze']
    gaze_deg = 64.0 * gz
    sym = 99.8 - 0.42 * dev - 31.0 * gz
    return dict(sym=sym, lag=st['lag'], gaze=gz, gaze_deg=gaze_deg, dev=dev)


# ---------------------------------------------------------------- drawing helpers
class Pen:
    def __init__(self):
        self.g = Image.new('RGBA', (W * SSA, H * SSA), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.g)
        self.txt = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        self.td = ImageDraw.Draw(self.txt)
        self.insets = []
        self.post_lines = []

    def line(self, pts, col, w=1.0, a=255):
        p = [(x * SSA, y * SSA) for x, y in pts]
        self.d.line(p, fill=col + (a,), width=max(1, int(round(w * SSA))))

    def dashed(self, pts, col, w=1.0, a=255, dash=7, gap=6, off=0.0):
        pts = np.asarray(pts, float)
        seg = np.diff(pts, axis=0)
        L = np.linalg.norm(seg, axis=1)
        cum = np.r_[0, np.cumsum(L)]
        total = cum[-1]
        s = -(off % (dash + gap))
        while s < total:
            a0, a1 = max(s, 0), min(s + dash, total)
            if a1 > a0:
                p0 = self._at(pts, cum, a0); p1 = self._at(pts, cum, a1)
                self.line([p0, p1], col, w, a)
            s += dash + gap

    def _at(self, pts, cum, s):
        i = np.searchsorted(cum, s) - 1
        i = min(max(i, 0), len(pts) - 2)
        L = cum[i + 1] - cum[i]
        f = 0 if L == 0 else (s - cum[i]) / L
        return tuple(pts[i] + (pts[i + 1] - pts[i]) * f)

    def circle(self, c, r, col, w=1.0, a=255, fill=None):
        x, y = c[0] * SSA, c[1] * SSA
        R = r * SSA
        self.d.ellipse([x - R, y - R, x + R, y + R], outline=col + (a,) if col else None,
                       width=max(1, int(round(w * SSA))), fill=(fill + (a,)) if fill else None)

    def dot(self, c, r, col=BLUE, a=255, halo=True):
        if halo:
            self.circle(c, r * 2.4, (110, 130, 170), 0.6, int(a * 0.55))
        self.circle(c, r, None, fill=col, a=a)

    def poly_arc(self, c, r, a0, a1, n=90):
        th = np.linspace(a0, a1, n)
        return np.stack([c[0] + r * np.cos(th), c[1] + r * np.sin(th)], 1)

    def text(self, xy, s, col=WHITE, font=F12, a=255, box=False, anchor='la'):
        x, y = xy
        if box:
            bb = self.td.textbbox((x, y), s, font=font, anchor=anchor)
            self.td.rectangle([bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3], fill=(5, 7, 12, int(228 * a / 255)))
        self.td.text((x, y), s, font=font, fill=col + (a,), anchor=anchor)

    def bracket(self, x0, y0, x1, y1, col=WHITE, a=255, L=10, w=1.0):
        for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            self.line([(x, y + dy * L), (x, y), (x + dx * L, y)], col, w, a)

    def compose(self, img):
        g = self.g.resize((W, H), Image.LANCZOS)
        base = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert('RGBA')
        base = Image.alpha_composite(base, g)
        base = Image.alpha_composite(base, self.txt)
        return np.asarray(base.convert('RGB')).astype(np.float32)


def fmt_xy(p):
    # coordinates in a 0..400 x 0..500 measurement frame, like a plotter readout
    return 'x: %d  y: %d' % (int(p[0] / W * 400), int(p[1] / H * 500))


# ---------------------------------------------------------------- insets
def inset_rgb(tone, acc, cov, flip=False, frozen=None, ph=0.0):
    v = K.tonemap(tone * 0.82)
    if flip:
        v = v[::-1]; acc = acc[::-1]; cov = cov[::-1]
    n = v.shape[0]
    gy, gx = np.mgrid[0:n, 0:n].astype(np.float32)
    shim = 0.06 * np.sin(ph * 2 + K.hash2(gx, gy, 5) * TAU)
    lev = np.clip(np.floor(v * 5 + K.bayer(n, n) * 0.94 + shim * (v > 0.02)), 0, 5).astype(int)
    img = K.cells_to_rgb(lev, np.ones_like(v), acc, cell=4, dot=3, w=n * 4, h=n * 4)
    return img, v


def draw_inset(img, pen, box, rgb, caption, sub, a=1.0):
    pen.insets.append((box, rgb, caption, sub, a))


def finish_insets(img, pen0):
    pen = Pen()
    for (box, rgb, caption, sub, a) in pen0.insets:
        x0, y0 = box
        region = img[y0:y0 + INS, x0:x0 + INS]
        img[y0:y0 + INS, x0:x0 + INS] = region * (1 - a) + (rgb * 0.98 + 2) * a
        pen.line([(x0, y0), (x0 + INS, y0), (x0 + INS, y0 + INS), (x0, y0 + INS), (x0, y0)], GREY, 1.0, int(200 * a))
        pen.bracket(x0 - 4, y0 - 4, x0 + INS + 4, y0 + INS + 4, WHITE, int(255 * a), 9, 1.2)
        pen.td.rectangle([x0, y0 + INS + 4, x0 + INS, y0 + INS + 20], fill=(6, 10, 20, int(225 * a)), outline=GREY + (int(160 * a),))
        pen.text((x0 + 6, y0 + INS + 6), caption, WHITE, F11, int(255 * a))
        if sub:
            pen.text((x0 + INS - 6, y0 + INS + 6), sub, GREY, F11, int(255 * a), anchor='ra')
    for (pts, col, al) in pen0.post_lines:
        pen.line(pts, col, 1.0, al)
    return pen.compose(img)


# ---------------------------------------------------------------- main HUD
def hud(fi, d3, img):
    t = fi / S.FPS
    ph = TAU * t / S.LOOP
    tl = t % S.LOOP
    st0 = K.static_layers()
    hz = st0['hz']
    P, dev = measure(d3)
    M = stats(t, dev)
    pen = Pen()
    img = img.copy()

    # ---------------- mirror axis (draws itself in, then stays)
    ax_in = 1.0
    pen.line([(0, hz), (W, hz)], WHITE, 1.0, 150)
    for x in range(0, W, 24):
        L = 6 if x % 120 == 0 else 3
        pen.line([(x, hz - L), (x, hz + L)], GREY, 1.0, 150)
    # travelling dots on the axis
    for k in range(3):
        x = (W * (k / 3 + tl / S.LOOP)) % W
        pen.dot((x, hz), 3.2, BLUE, 230)
    pen.text((10, hz - 18), 'MIRROR AXIS  y: %d' % int(hz / H * 500), GREY, F11, 230, box=True)

    eyeA = (P['A_eyeR'] + P['A_eyeL']) / 2
    eyeE = (P['E_eyeR'] + P['E_eyeL']) / 2
    eyeB = (P['B_eyeR'] + P['B_eyeL']) / 2
    phi = (1 + 5 ** 0.5) / 2

    # ---------------- golden rectangle over the subject (solid) and its mirror image (dashed)
    gy0 = 54.0
    gh_ = hz - gy0
    gw_ = gh_ * phi
    gx0 = (W - gw_) / 2
    sq, arcs = golden(gx0, gy0, gw_, gh_, eyeA)
    def mir(pts):
        return [(x, 2 * hz - y) for x, y in pts]
    reveal = 1.0
    for (rx, ry, rs) in sq:
        box = [(rx, ry), (rx + rs, ry), (rx + rs, ry + rs), (rx, ry + rs), (rx, ry)]
        pen.line(box, GREY, 1.0, 105)
        pen.dashed(mir(box), GREY, 1.0, 95, 4, 5)
    for arc in arcs:
        pen.line([tuple(p) for p in arc], WHITE, 1.2, 215)
        pen.dashed(mir([tuple(p) for p in arc]), WHITE, 1.0, 165, 6, 5)
    # dots travelling along the spiral (subject) and its mirror
    allarc = np.concatenate(arcs, 0)
    n = len(allarc)
    for k in range(3):
        i = int(((k / 3 + tl / S.LOOP) % 1.0) * (n - 1))
        pen.dot(tuple(allarc[i]), 3.0, BLUE, 255)
        pm = allarc[n - 1 - i]
        pen.dot((pm[0], 2 * hz - pm[1]), 2.6, BLUE, 220)

    # ---------------- head circles: subject, ideal mirror, measured reflection
    rh = 74
    pen.circle(P['A_head'], rh, WHITE, 1.0, 170)
    pen.dashed(pen.poly_arc(P['E_head'], rh, 0, TAU, 120), WHITE, 1.0, 150, 5, 5, off=tl * 8)
    disagree = min(1.0, max(0.0, (M['dev'] - 1.5) / 5.0))
    if disagree > 0.02:
        pen.circle(P['B_head'], rh, BLUE2, 1.2, int(220 * disagree))
        pen.line([tuple(P['E_head']), tuple(P['B_head'])], WHITE, 1.0, int(220 * disagree))

    # ---------------- contact circle: centred where the fingertip meets the water, through the eye
    T_ = P['A_tipL']
    cpt = (T_[0], hz)
    rc = math.hypot(eyeA[0] - cpt[0], eyeA[1] - cpt[1])
    pen.dashed(pen.poly_arc(cpt, rc, 0, TAU, 260), GREY, 1.0, 150, 3, 6, off=-tl * 5)
    for k in range(2):
        a = -math.pi / 2 + (k * math.pi) + ph
        pen.dot((cpt[0] + rc * math.cos(a), cpt[1] + rc * math.sin(a)), 3.4, BLUE, 255)
    pen.text((cpt[0] + rc * 0.71 + 8, cpt[1] - rc * 0.71), 'r: %d' % int(rc / H * 500), GREY, F11, 220)

    # ---------------- correspondence lines (subject point <-> reflection point)
    show = ['crown', 'eyeR', 'chin', 'shL', 'elbL', 'tipL', 'hip', 'kneeR']
    for i, k in enumerate(show):
        a_ = P['A_' + k]; b_ = P['B_' + k]; e_ = P['E_' + k]
        reveal = ss(0.15 + i * 0.12, 0.45 + i * 0.12, tl) if tl < 7.6 else 1.0
        al = int(200 * reveal)
        if al < 5:
            continue
        d = np.linalg.norm(b_ - e_)
        pen.dashed([tuple(a_), tuple(b_)], (150, 170, 220) if d > 2.5 else GREY, 1.0, al, 3, 4, off=-tl * 10)
        pen.dot(a_, 2.6, BLUE, al)
        pen.dot(b_, 2.6, BLUE if d < 2.5 else BLUE2, al)
        if d > 2.5:
            pen.circle(e_, 3.0, WHITE, 1.0, int(al * 0.8))   # expected position (hollow)
            pen.line([tuple(e_), tuple(b_)], WHITE, 1.0, al)
    # coordinate readouts on a few tracked points
    for k, dx, dy in (('crown', 18, -14), ('tipL', -150, -30), ('hip', -150, -18), ('kneeR', -150, 10)):
        pa = P['A_' + k]
        pen.text((pa[0] + dx, pa[1] + dy), fmt_xy(pa), (196, 202, 214), F11, 235, box=True)
    for k, dx, dy in (('crown', 18, 6), ('tipL', 16, 10), ('hip', -150, 6)):
        pb = P['B_' + k]
        pen.text((pb[0] + dx, pb[1] + dy), fmt_xy(pb), (176, 184, 200), F11, 220, box=True)

    # ---------------- line of sight: subject eye -> water -> reflection eye
    gz = M['gaze']
    hitx = eyeA[0] + (eyeE[0] - eyeA[0]) * (hz - eyeA[1]) / (eyeE[1] - eyeA[1] + 1e-6)
    pen.dashed([tuple(eyeA), (hitx, hz)], WHITE, 1.0, 200, 8, 5, off=-tl * 20)
    pen.dashed([(hitx, hz), tuple(eyeB)], WHITE if gz < 0.3 else WHITE, 1.0, 200, 8, 5, off=tl * 20)

    # ---------------- head brackets
    for (pt, lbl, dy) in ((P['A_head'], 'SUBJECT', -96), (P['B_head'], 'REFLECTION', 86)):
        x, y = pt
        pen.bracket(x - 84, y - 84, x + 84, y + 84, WHITE, 200, 12, 1.1)

    # ---------------- insets
    tA, vA = inset_rgb(d3['insA'], d3['insA_acc'], d3['insA_cov'], ph=ph)
    tB, vB = inset_rgb(d3['insB'], d3['insB_acc'], d3['insB_cov'], flip=False, ph=ph)
    tE, vE = inset_rgb(d3['insE'], d3['insE_acc'], d3['insE_cov'], flip=False, ph=ph)
    eyes_mode = win(tl, 4.75, 7.05, 0.25)
    draw_inset(img, pen, BOX_A, tA, 'SUBJECT HEAD', 'ROT %+d' % int(math.degrees(-d3['insA_roll'][0])))
    if eyes_mode < 0.01:
        draw_inset(img, pen, BOX_B, tB, 'REFLECTION HEAD', 'ROT %+d' % int(math.degrees(-d3['insB_roll'][0])))
    else:
        wy = int(INS * eyes_mode)
        mix = tB.copy(); mix[:wy] = tE[:wy]
        if 0 < wy < INS:
            pen.post_lines.append(([(BOX_B[0], BOX_B[1] + wy), (BOX_B[0] + INS, BOX_B[1] + wy)], WHITE, 230))
        if eyes_mode > 0.5:
            draw_inset(img, pen, BOX_B, mix, 'REFLECTION EYES', 'x5.3')
        else:
            draw_inset(img, pen, BOX_B, mix, 'REFLECTION HEAD', 'SCAN')
    # difference inset: |subject - flipped reflection|
    vX = K.tonemap(d3['insX'] * 0.82)
    diff = np.abs(vB - vX)
    nD = diff.shape[0]
    lev = np.clip(np.floor(np.clip(diff * 2.2, 0, 1) * 4 + K.bayer(nD, nD) * 0.94), 0, 5).astype(int)
    dimg = K.cells_to_rgb(lev, np.ones_like(diff), np.zeros_like(diff), cell=4, dot=3, w=nD * 4, h=nD * 4)
    # tint the difference map blue so it reads as analysis, not image
    dimg = dimg * np.array([0.55, 0.7, 1.15], np.float32)
    draw_inset(img, pen, BOX_D, dimg, 'DIFF  EXPECTED / ACTUAL', '%.1f%%' % (100 - M['sym']))
    # leader lines from insets to their targets
    pen.dashed([(BOX_A[0], BOX_A[1] + INS / 2), (P['A_head'][0] + 82, P['A_head'][1])], GREY, 1.0, 150, 3, 4)
    pen.dashed([(BOX_B[0], BOX_B[1] + INS / 2), (P['B_head'][0] + 82, P['B_head'][1])], GREY, 1.0, 150, 3, 4)
    # inset frames for the regions sampled
    for key in ('insA', 'insB'):
        bx = d3[key + '_box']
        pen.dashed([(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3]), (bx[0], bx[1])], BLUE2, 1.0, 120, 2, 4)

    # ---------------- status block
    sx0, sy0 = 24, 300
    status, scol = 'MATCH', WHITE
    if M['lag'] > 0.03:
        status, scol = 'DELAY', WHITE
    if gz > 0.25:
        status, scol = 'ANOMALY', WHITE
    if tl > 6.95 or (M['lag'] > 0.03 and tl > 6.8):
        status, scol = 'RECALIBRATE', WHITE
    pen.text((sx0, sy0), 'MIRROR TEST 04', WHITE, F13, 255)
    rows = [('SYMMETRY', '%5.1f %%' % M['sym']),
            ('PHASE LAG', '%+.2f s' % M['lag']),
            ('OFFSET', '%5.1f px' % M['dev']),
            ('GAZE DELTA', '%5.1f deg' % M['gaze_deg'])]
    for i, (k, v) in enumerate(rows):
        pen.text((sx0, sy0 + 22 + i * 16), k, GREY, F11, 255)
        pen.text((sx0 + 160, sy0 + 22 + i * 16), v, WHITE, F11, 255, anchor='ra')
    pen.text((sx0, sy0 + 22 + 4 * 16 + 4), 'STATUS', GREY, F11, 255)
    pen.text((sx0 + 160, sy0 + 22 + 4 * 16 + 4), status, scol, F12, 255, anchor='ra')

    # ---------------- phase graph (scrolling 3 s window): subject vs reflection motion
    gx0, gy0, gw, gh = 24, 1158, 248, 110
    pen.line([(gx0, gy0), (gx0 + gw, gy0), (gx0 + gw, gy0 + gh), (gx0, gy0 + gh), (gx0, gy0)], DGREY, 1.0, 200)
    pen.line([(gx0, gy0 + gh / 2), (gx0 + gw, gy0 + gh / 2)], DGREY, 1.0, 120)
    tsA, tsB = [], []
    for i in range(121):
        tt = t - 3.0 + 3.0 * i / 120
        lag = S.story(tt)['lag']
        sA = rig.pose_params(tt)['reach']
        sB = rig.pose_params(tt, lag=lag)['reach']
        x = gx0 + gw * i / 120
        tsA.append((x, gy0 + gh * (0.85 - 0.7 * sA)))
        tsB.append((x, gy0 + gh * (0.85 - 0.7 * sB)))
    pen.line(tsA, WHITE, 1.2, 230)
    pen.line(tsB, BLUE2, 1.2, 230)
    pen.dot(tsA[-1], 2.6, BLUE, 255, halo=False)
    pen.text((gx0, gy0 - 16), 'FINGERTIP HEIGHT  SUBJECT / REFLECTION', GREY, F11, 230)
    pen.text((gx0 + 6, gy0 + gh + 5), '-3.0 s', DGREY, F11, 230)
    pen.text((gx0 + gw - 6, gy0 + gh + 5), 'now', DGREY, F11, 230, anchor='ra')
    pen.text((gx0 + gw - 6, gy0 + 5), 'LAG %+.2f s' % M['lag'], BLUE2 if M['lag'] > 0.03 else GREY, F11, 255, anchor='ra')

    # ---------------- story commands
    cmds = []
    def cmd(a, b, xy, s, col=WHITE, f=F12):
        al = win(tl, a, b)
        if al > 0.02:
            pen.text(xy, s, col, f, int(255 * al), box=True)
            return al
        return 0

    tip = P['A_tipL']; tipB = P['B_tipL']
    cmd(0.55, 1.6, (40, hz + 14), 'LOCK MIRROR AXIS')
    cmd(-0.6, 0.45, (40, hz + 14), 'RECALIBRATE AXIS')
    a = cmd(0.8, 2.2, (tip[0] + 22, tip[1] - 34), 'LOCK FINGERTIP  ' + fmt_xy(tip))
    if a:
        pen.bracket(tip[0] - 14, tip[1] - 14, tip[0] + 14, tip[1] + 14, WHITE, int(255 * a), 6)
    cmd(1.25, 2.4, (tip[0] + 22, hz + 18), 'CONTACT  t+1.30 s')
    cmd(1.8, 3.4, (BOX_B[0] - 4, BOX_B[1] - 26), 'ALIGN + COMPARE HEADS')
    a = cmd(2.6, 4.7, (tipB[0] + 22, tipB[1] + 26), 'REFLECTION LATE  %+.2f s' % M['lag'])
    cmd(3.4, 4.8, (P['B_head'][0] - 190, P['B_head'][1] - 110), 'RE-MEASURE  OFFSET %.1f px' % M['dev'])
    cmd(4.6, 5.5, (BOX_B[0] - 4, BOX_B[1] - 26), 'SEEK REFLECTION EYES')
    cmd(5.4, 6.95, (BOX_B[0] - 4, BOX_B[1] - 26), 'REFLECTION GAZE: VIEWER')
    cmd(5.4, 6.95, (P['A_head'][0] - 236, P['A_head'][1] - 104), 'SUBJECT GAZE: DOWN  -62 deg')
    cmd(5.7, 6.95, (P['B_head'][0] - 236, P['B_head'][1] + 92), 'GAZE VECTOR MISMATCH')
    cmd(6.95, 7.95, (P['B_head'][0] - 236, P['B_head'][1] + 92), 'RECALIBRATE  SYMMETRY')
    cmd(0.0, 1.5, (P['A_head'][0] - 330, P['A_head'][1] + 4), 'MIRROR TEST  SYMMETRY %.1f%%' % M['sym'])
    # climax reticle on the reflection's eyes
    if gz > 0.05:
        for k in range(3):
            r = 10 + k * 9 + 4 * math.sin(ph * 4 + k)
            pen.circle(eyeB, r, WHITE if k == 0 else BLUE2, 1.0, int(220 * gz))
        pen.line([(eyeB[0] - 46, eyeB[1]), (eyeB[0] - 14, eyeB[1])], WHITE, 1.0, int(220 * gz))
        pen.line([(eyeB[0] + 14, eyeB[1]), (eyeB[0] + 46, eyeB[1])], WHITE, 1.0, int(220 * gz))
    img = pen.compose(img)
    img = finish_insets(img, pen)
    return img



def golden(x0, y0, w, h, target, n=9):
    """golden subdivision of a landscape rectangle; orientation flipped so the spiral
    pole lands nearest to target. returns squares and quarter arcs"""
    best = None
    for fx in (False, True):
        for fy in (False, True):
            sq = []
            arcs = []
            rx, ry, rw, rh = 0.0, 0.0, w, h
            for i in range(n):
                d = i % 4
                if d == 0:      # square on the left
                    s_ = rh; sq.append((rx, ry, s_)); c = (rx + s_, ry + s_); a0, a1 = math.pi, 1.5 * math.pi
                    rx += s_; rw -= s_
                elif d == 1:    # square on top
                    s_ = rw; sq.append((rx, ry, s_)); c = (rx, ry + s_); a0, a1 = 1.5 * math.pi, 2 * math.pi
                    ry += s_; rh -= s_
                elif d == 2:    # square on the right
                    s_ = rh; sq.append((rx + rw - s_, ry, s_)); c = (rx + rw - s_, ry); a0, a1 = 0, 0.5 * math.pi
                    rw -= s_
                else:           # square at the bottom
                    s_ = rw; sq.append((rx, ry + rh - s_, s_)); c = (rx + s_, ry + rh - s_); a0, a1 = 0.5 * math.pi, math.pi
                    rh -= s_
                th = np.linspace(a0, a1, 24)
                arcs.append(np.stack([c[0] + s_ * np.cos(th), c[1] + s_ * np.sin(th)], 1))
            pole = np.array([rx + rw / 2, ry + rh / 2])

            def tf(p):
                p = np.array(p, float)
                if fx: p[..., 0] = w - p[..., 0]
                if fy: p[..., 1] = h - p[..., 1]
                p[..., 0] += x0; p[..., 1] += y0
                return p
            P0 = tf(pole)
            sq2 = []
            for (a, b, s_) in sq:
                q = tf([[a, b], [a + s_, b + s_]])
                sq2.append((q[:, 0].min(), q[:, 1].min(), s_))
            arcs2 = [tf(a) for a in arcs]
            dist = np.linalg.norm(P0 - np.asarray(target))
            if best is None or dist < best[0]:
                best = (dist, sq2, arcs2)
    return best[1], best[2]
