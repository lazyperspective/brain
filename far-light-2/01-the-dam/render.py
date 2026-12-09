"""01 - The Dam.  Art Deco stone-lithograph travel poster, drawn in numpy.

usage:  python3 render.py still [frame]      -> work/still_<frame>.png
        python3 render.py frames a b         -> work/frames/f_####.png for a..b-1
"""
import os
import sys
import time
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geom import W, H, PHI0, face_point, proj, CAM  # noqa

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
NF = 60
TAU = 2 * np.pi


# ------------------------------------------------------------------ palette (5 inks + paper)
def C(*rgb):
    return np.array(rgb, np.float32) / 255.0


PAPER = C(237, 227, 200)
CREAM = C(243, 232, 202)
GOLD = C(226, 168, 60)
ORANGE = C(190, 84, 40)
TEAL = C(22, 88, 98)
DEEP = C(16, 42, 52)
SLATE = C(88, 100, 108)


def mix(a, b, t):
    return a + (b - a) * t


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ raster helpers
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


def poly_mask(pts, ss=4):
    pts = np.asarray(pts, float)
    x0 = int(max(np.floor(pts[:, 0].min()) - 1, 0))
    x1 = int(min(np.ceil(pts[:, 0].max()) + 2, W))
    y0 = int(max(np.floor(pts[:, 1].min()) - 1, 0))
    y1 = int(min(np.ceil(pts[:, 1].max()) + 2, H))
    if x1 <= x0 or y1 <= y0:
        return None
    im = Image.new("L", ((x1 - x0) * ss, (y1 - y0) * ss), 0)
    ImageDraw.Draw(im).polygon([((x - x0) * ss, (y - y0) * ss) for x, y in pts], fill=255)
    m = np.asarray(im.resize((x1 - x0, y1 - y0), Image.BOX), np.float32) / 255.0
    return (y0, y1, x0, x1), m


class Layer:
    """RGB + coverage, painted with flat or airbrushed fills"""

    def __init__(self, base=None):
        self.rgb = np.zeros((H, W, 3), np.float32) if base is None else base
        self.a = np.zeros((H, W), np.float32)

    def paint(self, pm, color, alpha=1.0, cover=True):
        if pm is None:
            return
        (y0, y1, x0, x1), m = pm
        if callable(color):
            col = color(YY[y0:y1, x0:x1], XX[y0:y1, x0:x1])
        else:
            col = np.asarray(color, np.float32)
        a = m * alpha
        self.rgb[y0:y1, x0:x1] = self.rgb[y0:y1, x0:x1] * (1 - a[..., None]) + col * a[..., None]
        if cover:
            self.a[y0:y1, x0:x1] = self.a[y0:y1, x0:x1] * (1 - a) + a

    def poly(self, pts, color, alpha=1.0, ss=4, cover=True):
        self.paint(poly_mask(pts, ss), color, alpha, cover)


def over(img, L):
    return mix(img, L.rgb, L.a[..., None])


def vgrad(c0, c1, ya, yb):
    def f(yy, xx):
        t = sstep(ya, yb, yy)
        return mix(c0, c1, t[..., None])
    return f


def disc(cx, cy, r, pad=2, sy=1.0):
    y0, y1 = int(max(cy - r * sy - pad, 0)), int(min(cy + r * sy + pad + 1, H))
    x0, x1 = int(max(cx - r - pad, 0)), int(min(cx + r + pad + 1, W))
    if y1 <= y0 or x1 <= x0:
        return None
    d = np.hypot(XX[y0:y1, x0:x1] - cx, (YY[y0:y1, x0:x1] - cy) / sy) - r
    return (y0, y1, x0, x1), np.clip(0.5 - d, 0, 1)


def noise2(shape, scale, seed, octaves=1):
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        s = max(scale / (2 ** o), 0.5)
        n = rng.standard_normal(shape).astype(np.float32)
        n = ndi.gaussian_filter(n, s, mode="wrap")
        n /= n.std() + 1e-9
        out += amp * n
        tot += amp
        amp *= 0.5
    return out / tot


def fp(phi, v, off=0.0, up=0.0):
    p = face_point(phi, v, off)
    return p + np.array([0.0, up, 0.0])


def pj(P):
    return proj(P)[0]


# ------------------------------------------------------------------ scene constants
SUN = np.array([628.0, 704.0])
SUN_R = 84.0


# ================================================================== sky
def build_sky():
    dx, dy = XX - SUN[0], YY - SUN[1]
    r = np.hypot(dx, dy)
    top = mix(DEEP, TEAL, 0.35)
    img = mix(top, TEAL, sstep(0, 520, YY)[..., None])
    img = mix(img, mix(TEAL, CREAM, 0.42), sstep(380, 760, YY)[..., None])
    # warm airbrushed halo: cream core -> gold -> a narrow orange collar
    halo = np.exp(-(r / 330.0) ** 2.0)
    col = np.where((r < 150)[..., None], CREAM, GOLD)
    col = mix(CREAM, GOLD, sstep(70, 190, r)[..., None])
    col = mix(col, mix(GOLD, ORANGE, 0.55), sstep(190, 360, r)[..., None])
    img = mix(img, col, (halo ** 0.8)[..., None])
    return img


def build_rays():
    dx, dy = XX - SUN[0], YY - SUN[1]
    ang = np.arctan2(dy, dx)
    r = np.hypot(dx, dy)
    rng = np.random.default_rng(7)
    n = 17
    edges = np.linspace(-np.pi - 0.16, 0.16, 2 * n + 1)
    step = edges[1] - edges[0]
    # alternate wide / narrow light wedges
    widths = np.where(np.arange(n) % 2 == 0, 1.25, 0.7)
    rid = np.full((H, W), -1, np.int16)
    soft = np.zeros((H, W), np.float32)
    for i in range(n):
        c = (edges[2 * i] + edges[2 * i + 1]) * 0.5 + step * 0.5
        hw = step * 0.5 * widths[i] + rng.uniform(-0.04, 0.04) * step
        aa = 0.8 / np.maximum(r, 1)
        m = sstep(c - hw - aa, c - hw + aa, ang) * (1 - sstep(c + hw - aa, c + hw + aa, ang))
        sel = m > 0
        rid[sel] = i
        soft[sel] = np.maximum(soft[sel], m[sel])
    fall = np.exp(-(r / 1250.0) ** 1.5) * sstep(SUN_R * 1.2, SUN_R * 2.6, r)
    return rid, soft * fall, r


def far_ridges(L):
    """low, pale, distant canyon rims upstream, airbrushed into the glow (reads as far away)"""
    tone = vgrad(mix(mix(GOLD, CREAM, 0.45), SLATE, 0.16), mix(GOLD, CREAM, 0.62), 560, 690)
    left = [(150, 572), (196, 560), (222, 562), (250, 588), (300, 590), (322, 606), (360, 610),
            (420, 640), (450, 700), (150, 700)]
    L.poly(left, tone)
    right = [(930, 560), (900, 562), (872, 588), (840, 592), (812, 616), (782, 622), (750, 660),
             (740, 720), (930, 720)]
    L.poly(right, tone)
    L.poly([(196, 560), (222, 562), (250, 588), (232, 700), (200, 700)], mix(GOLD, CREAM, 0.7), 0.6)


# ================================================================== canyon walls
def rock(kind, top, bot):
    def f(yy, xx):
        t = sstep(top, bot, yy)[..., None]
        if kind == "lit":
            return mix(mix(GOLD, CREAM, 0.2), ORANGE, sstep(0.0, 0.55, t))
        if kind == "lit2":
            return mix(GOLD, mix(ORANGE, DEEP, 0.15), sstep(0.0, 0.7, t))
        if kind == "mid":
            return mix(mix(ORANGE, DEEP, 0.35), mix(ORANGE, DEEP, 0.75), t)
        if kind == "shade":
            return mix(mix(TEAL, DEEP, 0.3), DEEP, sstep(0.0, 0.8, t))
        if kind == "cool":
            return mix(mix(TEAL, SLATE, 0.3), DEEP, sstep(0.0, 0.9, t))
        if kind == "coolmid":
            return mix(mix(SLATE, TEAL, 0.5), mix(DEEP, SLATE, 0.3), t)
        if kind == "coolrim":
            return mix(mix(GOLD, ORANGE, 0.4), mix(ORANGE, DEEP, 0.4), t)
        return mix(DEEP, DEEP * 0.8, t)
    return f


def facet_wall(L, edge, direction, length, side, rng, top, bot, lit_kinds):
    """crystalline cliff: facets between the canyon-facing edge and parallel ridge lines"""
    edge = np.asarray(edge, float)
    dv = np.asarray(direction, float)
    dv /= np.linalg.norm(dv)
    ends = []
    for i, e in enumerate(edge):
        a = rng.uniform(-0.06, 0.06)
        d = np.array([dv[0] * np.cos(a) - dv[1] * np.sin(a), dv[0] * np.sin(a) + dv[1] * np.cos(a)])
        ends.append(e + d * length)
    ends = np.array(ends)
    for i in range(len(edge) - 1):
        a, b = edge[i], edge[i + 1]
        seg = b - a
        # facets whose edge runs down-and-into the canyon face the light
        faces_light = (seg[0] * side) > 0
        kind = lit_kinds[0] if faces_light else lit_kinds[1]
        poly = [a, b, ends[i + 1], ends[i]]
        L.poly(poly, rock(kind, top, bot))
        # secondary fracture: a thin wedge of darker tone inside lit facets
        if faces_light and rng.random() < 0.8:
            f = rng.uniform(0.35, 0.65)
            p0 = a + seg * f
            q0 = ends[i] + (ends[i + 1] - ends[i]) * (f + rng.uniform(-0.1, 0.1))
            w = rng.uniform(0.12, 0.3)
            p1 = a + seg * min(f + w, 1.0)
            L.poly([p0, p1, q0], rock(lit_kinds[2], top, bot), 0.9)
    return ends


def jag(p0, p1, rng, amp, every=(70, 150), ys=None):
    """polyline from p0 to p1 (top->bottom) with ledge notches; returns points and notch ys"""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    pts = [p0]
    if ys is None:
        ys = []
        y = p0[1] + rng.uniform(*every)
        while y < p1[1] - 40:
            ys.append(y)
            y += rng.uniform(*every)
    off = 0.0
    for y in ys:
        f = (y - p0[1]) / (p1[1] - p0[1])
        x = p0[0] + (p1[0] - p0[0]) * f
        pts.append((x + off, y))
        off = rng.uniform(-amp, amp)
        pts.append((x + off + rng.uniform(-3, 3), y + rng.uniform(6, 16)))
    pts.append(p1)
    return np.array(pts, float), ys


def prow(L, side, top_in, top_edge, bot_in, bot_edge, peak, rng, lit_frac, kinds, lip):
    """one tall rock buttress. side=-1 left wall (canyon face on the right).
    top_in/top_edge: (x,y) of top inner and top canyon-side corners; peak: (x,y) summit."""
    eR, ys = jag(top_edge, bot_edge, rng, 16)
    eL, _ = jag(top_in, bot_in, rng, 10, ys=[y + rng.uniform(-30, 30) for y in ys])
    # arete between the canyon-facing (A) and the turned (B) face
    ta = np.asarray(top_edge) + (np.asarray(top_in) - np.asarray(top_edge)) * lit_frac
    ba = np.asarray(bot_edge) + (np.asarray(bot_in) - np.asarray(bot_edge)) * lit_frac * 1.2
    eA, _ = jag(ta, ba, rng, 12, ys=ys)
    peak = np.asarray(peak, float)
    sil = np.concatenate([[peak], eR, eL[::-1]])
    top, bot = peak[1], max(bot_edge[1], bot_in[1])
    L.poly(sil, rock(kinds[1], top, bot + 200))
    faceA = np.concatenate([[peak], eR, eA[::-1]])
    L.poly(faceA, rock(kinds[0], top - 20, bot + 100))
    # strata: thin tilted shadow lines with sunlit lips, interrupted
    for y in ys:
        if rng.random() < 0.55:
            continue
        xs = np.interp(y, eA[:, 1], eA[:, 0])
        xe = np.interp(y, eR[:, 1], eR[:, 0])
        tilt = -0.16 * side * rng.uniform(0.6, 1.4)
        L.poly([(xs, y + tilt * 0 + 10), (xe, y + 10 + tilt * (xe - xs)), (xe, y + 18 + tilt * (xe - xs)),
                (xs, y + 14)], DEEP, 0.45)
        L.poly([(xs, y + 8.5), (xe, y + 8.5 + tilt * (xe - xs)), (xe, y + 10.5 + tilt * (xe - xs)),
                (xs, y + 10.5)], lip, 0.9)
    # sunlit edge along the arete on the summit side
    L.poly(np.concatenate([[peak], eA[:3], (eA[:3] + [side * -4, 0])[::-1]]), lip, 0.7)
    if side > 0:
        L.poly(np.concatenate([eR, (eR + [5, 0])[::-1]]), lip, 0.8)
    # vertical fracture lines in the turned face
    for j in range(2):
        f = rng.uniform(0.3, 0.8)
        p0 = eA[0] + (eL[0] - eA[0]) * f
        p1 = eA[-1] + (eL[-1] - eA[-1]) * (f + rng.uniform(-0.15, 0.15))
        y0 = p0[1] + rng.uniform(50, 300)
        L.poly([(p0[0], y0), (p0[0] + 2.5, y0), (p1[0] + 2.5, p1[1]), (p1[0], p1[1])], DEEP, 0.5)


def build_walls(L):
    rng = np.random.default_rng(8)
    lipL = mix(GOLD, CREAM, 0.3)
    # ---------- left wall: three receding prows, canyon faces take the sun
    L.poly([(-20, -20), (240, -20), (300, 1600), (-20, 1600)], rock("shade", 0, 1600))
    prow(L, -1, (150, 470), (262, 440), (180, 1610), (380, 1610), (232, 380), rng, 0.42,
         ("lit", "shade"), lipL)
    prow(L, -1, (40, 170), (215, 150), (60, 1610), (318, 1610), (180, 90), rng, 0.40,
         ("lit2", "mid"), lipL)
    prow(L, -1, (-30, -20), (150, -20), (-30, 1610), (215, 1610), (100, -40), rng, 0.45,
         ("lit", "shade"), lipL)
    # ---------- right wall: two prows in shadow with gold rims
    lipR = mix(GOLD, ORANGE, 0.25)
    L.poly([(1100, 300), (950, 320), (880, 1600), (1100, 1600)], rock("cool", 260, 1600))
    prow(L, 1, (1010, 330), (935, 350), (1000, 1610), (860, 1610), (965, 290), rng, 0.5,
         ("coolmid", "cool"), lipR)
    prow(L, 1, (1110, 240), (1010, 262), (1110, 1610), (935, 1610), (1070, 205), rng, 0.55,
         ("coolmid", "cool"), lipR)


# ================================================================== dam
def face_tone(kind, xbias=True):
    """airbrushed face tones: lighter on the left of the arc (it turns toward the light)"""
    tops = dict(lit=mix(CREAM, GOLD, 0.28), front=mix(CREAM, SLATE, 0.36),
                recess=mix(SLATE, CREAM, 0.12), shade=mix(SLATE, DEEP, 0.50))
    bots = dict(lit=mix(CREAM, SLATE, 0.22), front=mix(CREAM, SLATE, 0.50),
                recess=mix(SLATE, CREAM, 0.22), shade=mix(SLATE, TEAL, 0.40))
    c0, c1 = tops[kind], bots[kind]

    def f(yy, xx):
        t = sstep(700, 1460, yy)[..., None]
        col = mix(c0, c1, t)
        if xbias:
            # one big airbrushed sweep: light upper-left, shadowed lower-right
            dark = sstep(-200, 900, xx * 0.9 + (yy - 700) * 0.45)[..., None] * (0.30 if kind != "lit" else 0.18)
            col = mix(col, mix(DEEP, TEAL, 0.4), dark)
        return col
    return f


def build_dam(L):
    nrib = 30
    phis = np.linspace(-PHI0, PHI0, nrib)
    hw = 0.34 * (phis[1] - phis[0])
    vs = np.linspace(0.0, 0.955, 48)
    light = np.array([0.8, 0.25, -0.55])
    light /= np.linalg.norm(light)
    ph = np.linspace(-PHI0 - 0.1, PHI0 + 0.1, 240)
    L.poly(np.concatenate([pj(fp(ph, 1.0)), pj(fp(ph, 0.0))[::-1]]), face_tone("recess"))

    ribs = sorted(((float(proj(fp(p, 0.5, 4.0))[1]), p) for p in phis), reverse=True)
    for z, p in ribs:
        off = 8.0
        Lb, Rb = fp(p - hw, vs), fp(p + hw, vs)
        Lf, Rf = fp(p - hw * 0.78, vs, off), fp(p + hw * 0.78, vs, off)
        faces = []
        for (a, b, name) in ((Lb, Lf, "L"), (Rf, Rb, "R")):
            mid = (a[24] + b[24]) * 0.5
            tang = (Lb[24] - Rb[24]) if name == "L" else (Rb[24] - Lb[24])
            nrm = tang / np.linalg.norm(tang)
            if np.dot(nrm, CAM - mid) <= 0:
                continue
            d = np.dot(nrm, light)
            kind = "lit" if d > 0.2 else "shade"
            faces.append((np.concatenate([pj(a), pj(b)[::-1]]), kind))
        faces.append((np.concatenate([pj(Lf), pj(Rf)[::-1]]), "front"))
        for poly, kind in faces:
            L.poly(poly, face_tone(kind))
        # rib foot: a sloped plinth that flares into the apron
        foot = [pj(fp(p - hw, 0.0, 6)), pj(fp(p + hw, 0.0, 6)), pj(fp(p + hw * 0.78, 0.09, off)),
                pj(fp(p - hw * 0.78, 0.09, off))]
        L.poly(foot, mix(SLATE, DEEP, 0.4), 0.6)

    # ---- crest: corbel table + cornice + parapet
    ph = np.linspace(-PHI0 - 0.1, PHI0 + 0.1, 300)
    under = pj(fp(ph, 0.955, 2.0))
    c_low = pj(fp(ph, 1.0, 10.0, -3.0))
    c_top = pj(fp(ph, 1.0, 10.0, 7.0))
    c_rim = pj(fp(ph, 1.0, 10.0, 8.6))
    L.poly(np.concatenate([c_low, under[::-1]]), mix(SLATE, DEEP, 0.65))
    # corbels under the cornice
    for p in np.linspace(-PHI0, PHI0, 120):
        q = [pj(fp(p - 0.0022, 0.975, 4.0)), pj(fp(p + 0.0022, 0.975, 4.0)),
             pj(fp(p + 0.0022, 1.0, 9.5, -3.0)), pj(fp(p - 0.0022, 1.0, 9.5, -3.0))]
        L.poly(q, mix(SLATE, DEEP, 0.3))
    L.poly(np.concatenate([c_top, c_low[::-1]]),
           lambda yy, xx: mix(mix(CREAM, GOLD, 0.45), mix(SLATE, CREAM, 0.45), sstep(250, 1000, xx)[..., None]))
    # banding line in the cornice
    b0, b1 = pj(fp(ph, 1.0, 10.2, 1.6)), pj(fp(ph, 1.0, 10.2, 2.6))
    L.poly(np.concatenate([b0, b1[::-1]]), mix(SLATE, DEEP, 0.3), 0.85)
    L.poly(np.concatenate([c_rim, c_top[::-1]]), GOLD)

    # ---- apron at the foot
    a_top, a_bot = pj(fp(ph, 0.0, 6.0, 16.0)), pj(fp(ph, 0.0, 26.0, -6.0))
    L.poly(np.concatenate([a_top, a_bot[::-1]]), vgrad(mix(SLATE, TEAL, 0.4), DEEP, 1400, 1540))


GATES = [-0.34, -0.12, 0.10, 0.31]


def build_gates(L):
    for p in GATES:
        dp = 0.05
        pts = [pj(fp(p - dp, 0.0, 22.0, -2)), pj(fp(p + dp, 0.0, 22.0, -2)), pj(fp(p + dp, 0.0, 22.0, 10)),
               pj(fp(p + dp * 0.5, 0.0, 22.0, 13.5)), pj(fp(p - dp * 0.5, 0.0, 22.0, 13.5)),
               pj(fp(p - dp, 0.0, 22.0, 10))]
        L.poly(pts, DEEP * 0.6)
        # gold frame line on the top of the gate hood
        hood = [pj(fp(p - dp * 1.2, 0.0, 22.5, 14.5)), pj(fp(p + dp * 1.2, 0.0, 22.5, 14.5)),
                pj(fp(p + dp * 1.2, 0.0, 22.5, 16.5)), pj(fp(p - dp * 1.2, 0.0, 22.5, 16.5))]
        L.poly(hood, mix(GOLD, CREAM, 0.3))


def gate_xy(p):
    return pj(fp(p, 0.0, 24.0, 5.0))


TOWERS = [(-0.36, 1.25), (-0.15, 1.6), (0.15, 1.6), (0.31, 1.25)]


def build_towers(L):
    tones = [DEEP, mix(DEEP, TEAL, 0.55), mix(TEAL, SLATE, 0.5), mix(SLATE, CREAM, 0.3),
             mix(CREAM, GOLD, 0.2), mix(CREAM, GOLD, 0.55), GOLD]
    for p, hs in TOWERS:
        base = fp(p, 1.0, -6.0, 8.0)
        tang = np.array([np.cos(p), 0.0, -np.sin(p)])
        hgt = 52.0 * hs
        wid = 7.5

        def P(a, h):
            return pj(base + tang * a + np.array([0.0, h, 0.0]))

        prof = [(0, wid), (0.48, wid), (0.50, wid * 0.86), (0.74, wid * 0.86), (0.76, wid * 0.68),
                (0.90, wid * 0.68)]
        capw = wid * 0.68
        nb = len(tones)
        bands = np.linspace(-1, 1, nb + 1)
        for i in range(nb):
            b0, b1 = bands[i], bands[i + 1]
            left, right = [], []
            for f, w in prof:
                left.append(P(b0 * w, f * hgt))
                right.append(P(b1 * w, f * hgt))
            for k in range(1, 10):
                ang = k / 9 * np.pi / 2
                wt = capw * np.cos(ang)
                hh = 0.90 * hgt + capw * np.sin(ang) * 1.25
                left.append(P(b0 * wt, hh))
                right.append(P(b1 * wt, hh))
            L.poly(left + right[::-1], vgrad(tones[i], mix(tones[i], DEEP, 0.3), 380, 720))
        # vertical fins: thin dark lines down the shaft
        for a in (-0.55, 0.0, 0.55):
            L.poly([P(a * wid - 0.35, 0.06 * hgt), P(a * wid + 0.35, 0.06 * hgt),
                    P(a * wid + 0.35, 0.44 * hgt), P(a * wid - 0.35, 0.44 * hgt)], DEEP, 0.85)
        # setback ledges catching the light
        for f, w in ((0.48, wid), (0.74, wid * 0.86)):
            L.poly([P(-w, f * hgt), P(w, f * hgt), P(w, f * hgt + 0.9), P(-w, f * hgt + 0.9)], GOLD)
        # lantern band
        L.poly([P(-capw, 0.80 * hgt), P(capw, 0.80 * hgt), P(capw, 0.84 * hgt), P(-capw, 0.84 * hgt)], DEEP)
        top = 0.90 * hgt + capw * 1.25
        L.poly([P(-0.45, top - 1), P(0.45, top - 1), P(0.0, top + 10)], DEEP)


ENG_PHI = -0.035


def build_railing(L):
    ph = np.linspace(-PHI0 - 0.1, PHI0 + 0.1, 500)
    for p in np.linspace(-PHI0, PHI0, 41):
        b, t = pj(fp(p, 1.0, 9.0, 8.6)), pj(fp(p, 1.0, 9.0, 12.0))
        L.poly([b + (-0.8, 0), b + (0.8, 0), t + (0.6, 0), t + (-0.6, 0)], DEEP)
    for up in (12.0, 10.6):
        r = pj(fp(ph, 1.0, 9.0, up))
        L.poly(np.concatenate([r + (0, -0.65), (r + (0, 0.65))[::-1]]), DEEP)
    for p in np.linspace(-PHI0, PHI0, 13)[1:-1]:
        b, t = pj(fp(p, 1.0, 9.0, 8.6)), pj(fp(p, 1.0, 9.0, 17.5))
        L.poly([b + (-1.0, 0), b + (1.0, 0), t + (0.6, 0), t + (-0.6, 0)], DEEP)
        L.paint(disc(t[0], t[1] - 2.2, 2.6), mix(CREAM, GOLD, 0.2))
        L.paint(disc(t[0] + 0.7, t[1] - 2.8, 1.0), CREAM)


def engineer_anchor():
    return pj(fp(ENG_PHI, 1.0, 9.6, 8.6))


def draw_engineer(img, t):
    bx, by = engineer_anchor()
    fl = 0.7 * np.sin(TAU * t) + 0.3 * np.sin(2 * TAU * t + 1.0)
    coat = [(-2.0, -14.0), (1.9, -14.0), (2.4, -7), (3.2 + fl * 0.6, -2.0), (4.2 + fl, 0.2),
            (0.9, 0.0), (0.3, -1.4), (-0.4, 0.0), (-3.2, 0.2), (-2.7, -7)]
    leg1 = [(-1.5, -0.2), (-0.5, -0.2), (-0.6, 3.8), (-1.7, 3.8)]
    leg2 = [(0.5, -0.2), (1.4, -0.2), (1.6, 3.8), (0.4, 3.8)]
    brim = [(-3.4, -18.2), (3.4, -18.2), (3.1, -17.4), (-3.1, -17.4)]
    crown = [(-1.8, -18.0), (1.8, -18.0), (1.5, -20.8), (-1.5, -20.8)]
    arm = [(1.2, -13.2), (2.6, -12.8), (5.4, -9.6), (4.6, -8.8)]
    col = DEEP * 0.7
    sc = 1.2
    oy = by - 3.8 * sc

    def T(ps):
        return [(bx + x * sc, oy + y * sc) for x, y in ps]

    L = Layer(img)
    for poly in (coat, leg1, leg2, brim, crown, arm):
        L.poly(T(poly), col, ss=8)
    hx, hy = T([(0.0, -15.9)])[0]
    L.paint(disc(hx, hy, 2.0 * sc), col)


# ================================================================== water: jets, billows, mist
SHADE = mix(mix(TEAL, SLATE, 0.45), CREAM, 0.22)
MIDT = mix(mix(TEAL, SLATE, 0.3), CREAM, 0.55)
FOAM = mix(CREAM, PAPER, 0.25) * 1.02


def draw_lobe(L, x, y, r, a=1.0, light=(0.10, -0.30), soft=0.0):
    """deco cloud lobe: crisp disc, cream lit cap, pale-blue mid band, slate-blue shadow"""
    pm = disc(x, y, r, pad=2 + soft)
    if pm is None or a <= 0.003:
        return
    reg, m = pm
    if soft > 0.5:
        d0 = np.hypot(XX[reg[0]:reg[1], reg[2]:reg[3]] - x, YY[reg[0]:reg[1], reg[2]:reg[3]] - y) - r
        m = np.clip(0.5 - d0 / soft, 0, 1) ** 1.5
    xx = XX[reg[0]:reg[1], reg[2]:reg[3]]
    yy = YY[reg[0]:reg[1], reg[2]:reg[3]]
    lx, ly = light
    d_lit = np.hypot(xx - (x + lx * r), yy - (y + ly * r)) - r * 0.90
    d_mid = np.hypot(xx - (x + lx * 0.4 * r), yy - (y + ly * 0.4 * r)) - r * 0.97
    lit = np.clip(0.5 - d_lit, 0, 1)[..., None]
    midm = np.clip(0.5 - d_mid, 0, 1)[..., None]
    col = mix(mix(SHADE, MIDT, midm), FOAM, lit)
    L.paint((reg, m), col, a)


PLUMES = []  # filled lazily: per gate (x, y)


def plume_specs():
    if PLUMES:
        return PLUMES
    for i, p in enumerate(GATES):
        g = gate_xy(p)
        PLUMES.append(dict(g=g, i=i))
    return PLUMES


def plume_lobes(t):
    """all lobes for the spillway plumes, loop-exact (streams advance whole spacings per loop)"""
    out = []
    rng = np.random.default_rng(31)
    for P in plume_specs():
        gx, gy = P["g"]
        i = P["i"]
        lean = (gx - 640) * 0.75
        base_y = 1585.0
        # rising billow column: 3 interleaved streams
        for stream in range(3):
            K = 5
            lat = (stream - 1) * 62
            ph = rng.uniform(0, 1)
            for k in range(K):
                s = ((k + 2 * t + ph) / K) % 1.0
                # rise fast then stall; grow, then sink back behind the newer lobes below
                y = base_y - 40 - 250 * (1 - (1 - s) ** 1.6)
                x = gx + lat * (0.6 + 0.8 * s) + lean * s ** 1.2 + 18 * np.sin(TAU * (s * 1.3 + 0.27 * i + 0.4 * stream))
                r = (46 + 80 * s ** 0.8) * (1 - 0.75 * sstep(0.72, 1.0, s))
                r = r * (0.25 + 0.75 * sstep(0.0, 0.18, s))
                a = 1.0
                out.append((-(s + 0.01 * stream) * 10 - 0.0, x, y, r, a, i))
        # churning base: lobes that orbit and breathe in place
        for k in range(9):
            ang = np.pi * (0.0 + k / 8.0)
            x0 = gx + np.cos(ang) * 120
            y0 = base_y + 30 - np.sin(ang) * 26 + rng.uniform(-8, 8)
            ph = rng.uniform(0, 1)
            x = x0 + 9 * np.cos(TAU * (t + ph))
            y = y0 + 7 * np.sin(TAU * (t + ph))
            r = rng.uniform(42, 62) * (1 + 0.08 * np.sin(TAU * (t + ph) * 1.0 + 1.3))
            out.append((1.0 + 0.01 * k, x, y, r, 1.0, 0.0))
        # the burst at the gate mouth
        for k in range(4):
            f = ((k + 2 * t) / 4) % 1.0
            x = gx + 30 * np.sin(TAU * (f + 0.25 * i)) * f
            y = gy + 8 + 70 * f
            r = 14 + 34 * f
            out.append((0.5 + f * 0.4, x, y, r * sstep(0.0, 0.2, f), 1.0, i))
    out.sort(key=lambda q: q[0])
    return out


def lobe_masks(x, y, r, light=(0.10, -0.30)):
    pm = disc(x, y, r)
    if pm is None:
        return None
    reg, m = pm
    xx = XX[reg[0]:reg[1], reg[2]:reg[3]]
    yy = YY[reg[0]:reg[1], reg[2]:reg[3]]
    lx, ly = light
    lit = np.clip(0.5 - (np.hypot(xx - (x + lx * r), yy - (y + ly * r)) - r * 0.90), 0, 1)
    mid = np.clip(0.5 - (np.hypot(xx - (x + lx * 0.4 * r), yy - (y + ly * 0.4 * r)) - r * 0.97), 0, 1)
    return reg, m, mid * m, lit * m


def draw_mass(L, lobes, arcs=True):
    """paint a billow mass in passes, so shading only shows on the mass's underside and in the
    scallop gaps, like a lithographer's cut-stencil cloud; then thin scallop lines where a nearer
    lobe overlaps one behind it"""
    lobes = [q for q in lobes if q[4] > 0.003]
    ms = [(lobe_masks(q[1], q[2], q[3]), q[4]) for q in lobes]
    for k, col in ((2, SHADE), (3, MIDT), (4, FOAM)):
        for mk, a in ms:
            if mk is None:
                continue
            L.paint((mk[0], mk[1 if k == 2 else k - 1]), col, a)
    if not arcs or not lobes:
        return
    regs = [mk[0] for mk, a in ms if mk is not None]
    if not regs:
        return
    by0 = min(r[0] for r in regs); by1 = max(r[1] for r in regs)
    bx0 = min(r[2] for r in regs); bx1 = max(r[3] for r in regs)
    cov = np.zeros((by1 - by0, bx1 - bx0), np.float32)
    order = sorted(range(len(lobes)), key=lambda k: -lobes[k][0])  # front first
    for k in order:
        mk, a = ms[k]
        if mk is None:
            continue
        (y0, y1, x0, x1), m, mid, lit = mk
        _, x, y, r = lobes[k][:4]
        xx = XX[y0:y1, x0:x1]
        yy = YY[y0:y1, x0:x1]
        inner = np.clip(0.5 - (np.hypot(xx - (x + 0.05 * r), yy - (y - 0.09 * r)) - r * 0.985), 0, 1)
        arc = m * (1 - inner) * lit.clip(0, 1) ** 0 * (1 - cov[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0])
        # only inside the lit body of the mass (the outer underside already carries shading)
        L.paint(((y0, y1, x0, x1), arc), MIDT, 0.9 * a)
        cov[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0] = np.maximum(cov[y0 - by0:y1 - by0, x0 - bx0:x1 - bx0], m * a)


def draw_plumes(L, t):
    # gate tongues: bright wedges of water leaving each gate
    for P in plume_specs():
        gx, gy = P["g"]
        L.poly([(gx - 16, gy - 4), (gx + 16, gy - 4), (gx + 52, gy + 90), (gx - 52, gy + 90)], FOAM)
    lobes = plume_lobes(t)
    cols = [q for q in lobes if q[0] < 1.0]
    base = [q for q in lobes if q[0] >= 1.0]
    for P in plume_specs():
        draw_mass(L, [q for q in cols if q[5] == P["i"]])
    draw_mass(L, base)


def mist(t):
    acc = np.zeros((H, W), np.float32)
    rng = np.random.default_rng(11)
    for j in range(14):
        x0 = rng.uniform(300, 960)
        y0 = rng.uniform(1250, 1450)
        rise = rng.uniform(220, 420)
        drift = rng.uniform(-50, 50)
        rad = rng.uniform(140, 230)
        ph = rng.uniform(0, 1)
        f = (t + ph) % 1.0
        cy, cx = y0 - rise * f, x0 + drift * f
        r = rad * (0.7 + 0.7 * f)
        a = np.sin(np.pi * f) ** 1.5 * 0.24
        pad = int(r * 1.8)
        y0i, y1i = int(max(cy - pad, 0)), int(min(cy + pad, H))
        x0i, x1i = int(max(cx - pad * 1.3, 0)), int(min(cx + pad * 1.3, W))
        if y1i <= y0i or x1i <= x0i:
            continue
        d2 = (((XX[y0i:y1i, x0i:x1i] - cx) / 1.3) ** 2 + (YY[y0i:y1i, x0i:x1i] - cy) ** 2) / (r * r)
        g = np.exp(-d2 * 1.8) * a
        acc[y0i:y1i, x0i:x1i] = 1 - (1 - acc[y0i:y1i, x0i:x1i]) * (1 - g)
    return acc


# ================================================================== river & foreground
def draw_river(img, t):
    top = 1515
    m = sstep(top - 1.5, top + 1.5, YY)
    col = vgrad(mix(TEAL, SLATE, 0.25), DEEP, top, H)(YY, XX)
    img[:] = mix(img, col, m[..., None])
    L = Layer(img)
    # rows of foam dashes drifting toward the viewer; a row's pattern depends only on its
    # position, so the stream repeats exactly every 2 s
    K = 12
    for k in range(K):
        s = ((k + 2 * t) / K) % 1.0
        y = 1600 + 330 * s ** 1.6
        sc = 0.35 + 1.1 * s
        a = sstep(0.0, 0.08, s)
        for j in range(9):
            x = 60 + j * 125 + 40 * np.sin(j * 2.1 + s * 3.0) + (j % 2) * 30
            ln = (22 + 26 * ((j * 7) % 3)) * sc
            th = (1.0 + 1.0 * ((j * 5) % 2)) * sc
            L.poly([(x - ln, y), (x - ln * 0.2, y - th), (x + ln, y), (x - ln * 0.2, y + th)],
                   mix(CREAM, TEAL, 0.32), 0.85 * a, cover=False)


def build_foreground(L):
    left = [(-10, 1650), (110, 1600), (240, 1650), (330, 1700), (410, 1790), (455, 1930), (-10, 1930)]
    L.poly(left, vgrad(mix(DEEP, TEAL, 0.25), DEEP * 0.75, 1600, 1920))
    facet = [(110, 1608), (240, 1658), (330, 1708), (290, 1930), (140, 1930)]
    L.poly(facet, vgrad(mix(DEEP, TEAL, 0.55), DEEP * 0.8, 1600, 1920))
    rim = [(-10, 1650), (110, 1600), (240, 1650), (330, 1700), (410, 1790),
           (404, 1797), (325, 1708), (238, 1660), (110, 1609), (-10, 1659)]
    L.poly(rim, mix(ORANGE, GOLD, 0.45))
    plane = [(240, 1660), (330, 1708), (404, 1797), (440, 1930), (330, 1930)]
    L.poly(plane, vgrad(mix(TEAL, SLATE, 0.4), DEEP, 1660, 1930))
    for y0, x0, x1 in ((1760, 150, 300), (1830, 120, 340)):
        L.poly([(x0, y0), (x1, y0 + 14), (x1, y0 + 17), (x0, y0 + 3)], mix(ORANGE, GOLD, 0.45), 0.7)
    right = [(1090, 1690), (990, 1720), (905, 1800), (865, 1930), (1090, 1930)]
    L.poly(right, vgrad(mix(DEEP, SLATE, 0.25), DEEP * 0.75, 1690, 1920))
    rimr = [(1090, 1690), (990, 1720), (905, 1800), (911, 1803), (993, 1728), (1090, 1699)]
    L.poly(rimr, mix(ORANGE, GOLD, 0.45))


def draw_birds(img, t):
    """two gulls circling in the canyon, one loop per 2 s, three wingbeats per loop"""
    L = Layer(img)
    for j in range(2):
        ang = TAU * (t + 0.5 * j)
        cx = 600 + 175 * np.cos(ang)
        cy = 905 + 46 * np.sin(ang) + 18 * j
        sc = 1.0 + 0.22 * np.sin(ang)        # nearer when lower in the loop
        flap = np.sin(TAU * (3 * t + 0.3 * j))
        wing = 5.5 * flap
        sp = 19 * sc
        bank = 0.18 * np.cos(ang)
        pts = [(-sp, -3 + wing), (-sp * 0.5, -5.0 + wing * 0.45), (-1.2, -0.6), (0, 0.4), (1.2, -0.6),
               (sp * 0.5, -5.0 + wing * 0.45), (sp, -3 + wing), (sp * 0.48, -1.4 + wing * 0.35),
               (1.4, 1.6), (0, 3.2), (-1.4, 1.6), (-sp * 0.48, -1.4 + wing * 0.35)]
        pts = [(cx + x * sc, cy + (y + bank * x) * sc) for x, y in pts]
        L.poly(pts, DEEP * 0.9, ss=8)


# ================================================================== print simulation
MARGIN = 28


def build_print():
    rng = np.random.default_rng(5)
    g = noise2((H, W), 0.55, 1) * 0.75 + noise2((H, W), 1.4, 2) * 0.25
    fib = ndi.gaussian_filter(rng.standard_normal((H, W)).astype(np.float32), (0.6, 2.6))
    fib /= fib.std()
    mott = noise2((H // 8, W // 8), 5, 3, octaves=3)
    mott = np.asarray(Image.fromarray(mott).resize((W, H), Image.BICUBIC))
    ex = np.minimum(XX, W - 1 - XX)
    ey = np.minimum(YY, H - 1 - YY)
    edge = np.exp(-np.minimum(ex, ey) / 60.0)
    crease = np.zeros((H, W), np.float32)
    for yc in (H / 3.0, 2 * H / 3.0):
        crease += np.exp(-((YY - yc - 1.5 * np.sin(XX / 170.0)) / 1.3) ** 2)
    crease += 0.8 * np.exp(-((XX - W / 2 - 1.2 * np.sin(YY / 210.0)) / 1.2) ** 2)
    sp = ndi.gaussian_filter(rng.random((H, W)).astype(np.float32), 0.9)
    sp = (sp - sp.mean()) / sp.std()
    cn = noise2((H, W), 1.0, 9)
    loss = sstep(3.5, 4.2, sp + 1.6 * crease * (cn > 0.3) + 1.2 * edge)
    # image area with a hand-trimmed, very slightly irregular edge
    wob = noise2((H, W), 3.0, 12) * 0.5
    inside = (sstep(MARGIN - 0.6, MARGIN + 0.6, XX + wob) * sstep(MARGIN - 0.6, MARGIN + 0.6, W - XX + wob)
              * sstep(MARGIN - 0.6, MARGIN + 0.6, YY + wob) * sstep(MARGIN - 0.6, MARGIN + 0.6, H - YY + wob))
    return dict(g=g, fib=fib, mott=mott, edge=edge, crease=crease, loss=loss, inside=inside)


def print_sim(img, P):
    lum = img.mean(-1)
    ink = np.clip(1 - lum / PAPER.mean(), 0, 1)
    k = 0.085 * (0.25 + 3.0 * ink * (1 - ink))
    out = PAPER + (img - PAPER) * (1 + k[..., None] * P["g"][..., None])
    out = mix(PAPER, out, P["inside"][..., None])
    out = mix(out, PAPER, 0.8 * P["loss"][..., None])
    out = out * (1 + 0.010 * P["fib"][..., None] + 0.016 * P["mott"][..., None])
    out = mix(out, out * C(236, 210, 168), 0.30 * P["edge"][..., None])
    out = out * (1 - 0.05 * P["crease"][..., None])
    return np.clip(out, 0, 1)


# ================================================================== assembly
STATIC = None


def get_static():
    global STATIC
    if STATIC is not None:
        return STATIC
    t0 = time.time()
    sky = build_sky()
    rid, rs, rr = build_rays()
    back = Layer()
    far_ridges(back)
    mid = Layer()
    build_towers(mid)
    build_dam(mid)
    build_gates(mid)
    build_railing(mid)
    build_walls(mid)
    fg = Layer()
    build_foreground(fg)
    P = build_print()
    STATIC = dict(sky=sky, rid=rid, rs=rs, rr=rr, back=back, mid=mid, fg=fg, P=P)
    print("static built in %.1fs" % (time.time() - t0), flush=True)
    return STATIC


def render(fi):
    S = get_static()
    t = (fi % NF) / NF
    img = S["sky"].copy()
    rid, rs, rr = S["rid"], S["rs"], S["rr"]
    n = rid.max() + 1
    amp = 0.62 + 0.14 * np.sin(TAU * t + np.arange(n) * 2.4)
    reach = 1.0 + 0.06 * np.sin(TAU * t)
    fall = np.exp(-(rr / (1250.0 * reach)) ** 1.5) / np.maximum(np.exp(-(rr / 1250.0) ** 1.5), 1e-6)
    rayamt = np.where(rid >= 0, amp[np.clip(rid, 0, None)], 0) * rs * np.clip(fall, 0, 1.5)
    raycol = mix(mix(CREAM, GOLD, 0.65), CREAM, sstep(150, 700, rr)[..., None])
    img = mix(img, raycol, np.clip(rayamt, 0, 1)[..., None])
    # sun disc, half sunk behind the crest
    Ls = Layer(img)
    Ls.paint(disc(SUN[0], SUN[1], SUN_R + 7), mix(CREAM, GOLD, 0.35))
    Ls.paint(disc(SUN[0], SUN[1], SUN_R), mix(CREAM, PAPER, 0.3) * 1.015)
    img = over(img, S["back"])
    img = over(img, S["mid"])
    draw_engineer(img, t)
    draw_birds(img, t)
    draw_river(img, t)
    m = mist(t)
    img = mix(img, mix(CREAM, SLATE, 0.08), (m * 0.8)[..., None])
    haze = sstep(1100, 1480, YY) * (1 - sstep(1490, 1720, YY)) * 0.45 * sstep(250, 380, XX) * (1 - sstep(820, 900, XX))
    img = mix(img, mix(CREAM, SLATE, 0.15), haze[..., None])
    J = Layer(img)
    draw_plumes(J, t)
    m2 = mist(t + 0.5)
    img = mix(img, mix(CREAM, SLATE, 0.06), (np.clip(m2, 0, 1) * 0.5 * sstep(1450, 1150, YY))[..., None])
    # foreground spray veil in front of everything low
    veil = sstep(1560, 1700, YY) * (1 - sstep(1760, 1920, YY)) * 0.25
    img = mix(img, CREAM, veil[..., None])
    img = over(img, S["fg"])
    return print_sim(img, S["P"])


def save(img, path):
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        fi = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        t0 = time.time()
        img = render(fi)
        save(img, os.path.join(WORK, "still_%02d.png" % fi))
        print("frame %.1fs" % (time.time() - t0))
    elif mode == "frames":
        a, b = int(sys.argv[2]), int(sys.argv[3])
        os.makedirs(os.path.join(WORK, "frames"), exist_ok=True)
        get_static()
        for fi in range(a, b):
            t0 = time.time()
            save(render(fi), os.path.join(WORK, "frames", "f_%04d.png" % fi))
            print("f%d %.1fs" % (fi, time.time() - t0), flush=True)
