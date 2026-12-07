#!/usr/bin/env python3
"""02 - The Keeper.  Deep cobalt monochrome, dense mechanical detail, drawn by code.

Relief renderer: every object is a height field (built from hard-edged primitives at 2x),
shaded with a fixed light from the shaft above, ambient occlusion, depth fog, then mapped
through a cobalt palette.  Gears are evaluated procedurally in polar coordinates each frame.

Usage:
  python3 render.py still [frame] [outfile]
  python3 render.py frames a b
"""
import os, sys, time, math
import numpy as np
from scipy.ndimage import gaussian_filter, zoom
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
NF = 60
SS = 2
TAU = 2 * np.pi


def S(x):
    return np.clip(x, 0.0, 1.0)


def smoothstep(a, b, x):
    t = S((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


def col(*c):
    return np.array(c, np.float32)


def noise(h, w, sy, sx, seed):
    rng = np.random.default_rng(seed)
    gh, gw = int(h / sy) + 4, int(w / sx) + 4
    g = rng.standard_normal((gh, gw)).astype(np.float32)
    z = zoom(g, (sy, sx), order=3, prefilter=False)
    oy, ox = int(sy), int(sx)
    return z[oy:oy + h, ox:ox + w]


def down2(a):
    return a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2, *a.shape[2:]).mean(axis=(1, 3))


# ---------------------------------------------------------------- palette & light
PAL_X = np.array([0.0, 0.06, 0.16, 0.32, 0.52, 0.75, 1.0, 1.4], np.float32)
PAL_C = np.array([
    [0.004, 0.008, 0.022],
    [0.010, 0.025, 0.070],
    [0.020, 0.065, 0.165],
    [0.040, 0.150, 0.330],
    [0.090, 0.320, 0.560],
    [0.250, 0.560, 0.800],
    [0.600, 0.850, 0.970],
    [0.920, 0.990, 1.000]], np.float32)


def palette(b):
    b = np.clip(b, 0, 1.4)
    out = np.empty(b.shape + (3,), np.float32)
    for k in range(3):
        out[..., k] = np.interp(b, PAL_X, PAL_C[:, k])
    return out


# light shaft axis (from the opening above, slanting slightly right as it falls)
AX0, AX1 = (500.0, -40.0), (700.0, 1920.0)


def shaft(X, Y):
    """intensity of the falling light shaft at screen point"""
    dx, dy = AX1[0] - AX0[0], AX1[1] - AX0[1]
    ln = math.hypot(dx, dy)
    nx, ny = -dy / ln, dx / ln
    d = (X - AX0[0]) * nx + (Y - AX0[1]) * ny
    w = 130 + 0.24 * np.maximum(Y, 0)
    core = np.exp(-(d / w) ** 2 * 1.2)
    decay = np.exp(-np.maximum(Y, 0) / 1900.0)
    return core * decay


def ambient(Y):
    return 0.13 * np.exp(-np.maximum(Y, 0) / 1200.0) + 0.03


LVEC = np.array([0.18, -0.80, 0.58], np.float32)
LVEC /= np.linalg.norm(LVEC)


def shade(h, alb, X, Y, depth, hscale=6.0, blur=1.0, spec=0.35, warm=None):
    """relief shading -> rgb (2x grid).  h: height, alb: albedo (scalar or array)."""
    hb = gaussian_filter(h, blur) * hscale
    gy, gx = np.gradient(hb)
    nz = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    nx, ny = -gx * nz, -gy * nz
    lam = S(nx * LVEC[0] + ny * LVEC[1] + nz * LVEC[2])
    cav = gaussian_filter(h, 7.0) - h
    occ = np.clip(1.0 - 1.8 * cav, 0.25, 1.0)
    I = shaft(X, Y) * (1.0 - 0.45 * depth)
    A = ambient(Y) * (1.0 - 0.5 * depth)
    # facing-up rim: strong cool edge light
    rim = S(-ny * 1.6)
    b = alb * occ * (A * (0.55 + 0.45 * nz) + I * (0.06 + 1.35 * lam)) + spec * (lam ** 14) * I + rim * alb * (1.0 * I + 1.1 * A)
    # depth fog into blue darkness
    fog = S(depth * 0.62)
    fogb = 0.03 + 0.20 * shaft(X, Y) + 0.04 * np.exp(-np.maximum(Y, 0) / 900)
    b = mix(b, fogb, fog)
    rgb = palette(b)
    if warm is not None:
        rgb += warm[..., None] * col(1.0, 0.55, 0.18) * alb
    return rgb


# ---------------------------------------------------------------- gears
class Gear:
    """procedural gear in polar coordinates.  rotation per loop = p teeth.
    every angular feature count n must satisfy n*p/T integer (seamless loop)."""

    def __init__(self, cx, cy, T, m, p, depth, style, direction=1, phase=0.0, escape=False, ticks=0, alb=1.0):
        self.cx, self.cy, self.T, self.m, self.p = cx, cy, T, m, p
        self.depth, self.style, self.dir = depth, style, direction
        self.phase, self.escape, self.ticks, self.alb = phase, escape, ticks, alb
        self.Rp = T * m / 2.0
        self.Rt = self.Rp + m
        self.Rr = self.Rp - 1.25 * m
        for key in ("holes", "spokes", "ribs", "bolts"):
            if key in style:
                n = style[key][0]
                assert (n * p) % T == 0, (key, n, p, T)

    def rot(self, t):
        if self.escape and self.ticks:
            # stepped motion: each tick advances p/ticks teeth with a little recoil
            k = math.floor(t * self.ticks)
            f = t * self.ticks - k
            step = smoothstep(0.0, 0.12, f) - 0.10 * math.exp(-((f - 0.16) / 0.05) ** 2)
            adv = (k + float(step)) / self.ticks
        else:
            adv = t
        return self.phase + self.dir * TAU * self.p / self.T * adv

    def render(self, t, light_warm=None):
        R = self.Rt + 2
        x0, y0 = int(math.floor(self.cx - R)), int(math.floor(self.cy - R))
        x1, y1 = int(math.ceil(self.cx + R)), int(math.ceil(self.cy + R))
        # clip to frame
        cx0, cy0 = max(x0, 0), max(y0, 0)
        cx1, cy1 = min(x1, W), min(y1, H)
        if cx1 <= cx0 or cy1 <= cy0:
            return None
        hh, ww = (cy1 - cy0) * SS, (cx1 - cx0) * SS
        yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
        X = cx0 + (xx + 0.5) / SS
        Y = cy0 + (yy + 0.5) / SS
        dx, dy = X - self.cx, Y - self.cy
        r = np.sqrt(dx * dx + dy * dy)
        th = np.arctan2(dy, dx) - self.rot(t)
        h, a = self.height(r, th)
        alb = self.alb * (1 + 0.06 * np.cos(r * 0.11))  # turned-metal ring sheen (rotation invariant)
        rgb = shade(h, alb, X, Y, self.depth)
        return cx0, cy0, down2(rgb * a[..., None]), down2(a)

    def height(self, r, th):
        st = self.style
        T, m = self.T, self.m
        px = 1.0 / SS
        u = (T * th / TAU) % 1.0 - 0.5          # tooth coordinate, tooth centred at 0
        if self.escape:
            # hooked saw teeth
            v = u + 0.5
            ext = (1.25 * m + m) * np.where(v < 0.78, (v / 0.78) ** 1.6, S((0.86 - v) / 0.08))
            rout = self.Rr + ext
        else:
            ext = (2.25 * m) * S((0.30 - np.abs(u)) / 0.12)
            rout = self.Rr + ext
        a = S((rout - r) / px + 0.5)
        rim_w = st.get("rim", 0.10) * self.Rp
        rim_in = self.Rr - rim_w
        h = np.full(r.shape, 1.0, np.float32)
        # web
        web = r < rim_in
        h = np.where(web, st.get("web_h", 0.45), h)
        # a raised lip just inside the rim
        h += 0.25 * S(1.0 - np.abs(r - (rim_in + 2.5)) / 2.0)
        hub = st.get("hub", 0.16) * self.Rp
        # spokes: web is open except spokes
        if "spokes" in st:
            n, wsp = st["spokes"]
            v = (n * th / TAU) % 1.0 - 0.5
            ad = np.abs(v) * TAU / n * r
            wloc = wsp * (1.0 + 0.8 * S((hub * 1.8 - r) / (hub)))    # flare near hub
            spoke = S((wloc / 2 - ad) / px + 0.5)
            open_ = (r < rim_in - 0.5) & (r > hub)
            a = np.where(open_, a * spoke, a)
            h = np.where(open_, 0.85 + 0.25 * S(1 - ad / (wloc / 2 + 1e-3)) ** 0.5, h)
        if "holes" in st:
            n, rr_, hr = st["holes"]
            rr_ *= self.Rp
            hr *= self.Rp
            v = (n * th / TAU) % 1.0 - 0.5
            dth = v * TAU / n
            ex = r * np.cos(dth) - rr_
            ey = r * np.sin(dth)
            dd = np.sqrt(ex * ex + ey * ey)
            a = a * S((dd - hr) / px + 0.5)
            h += 0.30 * S(1.0 - np.abs(dd - hr - 3.0) / 3.0)    # raised collar round each hole
        if "ribs" in st:
            n, rw = st["ribs"]
            v = (n * th / TAU) % 1.0 - 0.5
            ad = np.abs(v) * TAU / n * r
            ribm = S((rw / 2 - ad) / px + 0.5) * (r < rim_in) * (r > hub)
            h += 0.22 * ribm
        for (n, rf, pw, ph, dh) in st.get("plates", []):
            assert (n * self.p) % T == 0, ("plates", n)
            rc = rf * self.Rp
            v = (n * th / TAU) % 1.0 - 0.5
            dth = v * TAU / n
            ex = r * np.cos(dth) - rc
            ey = r * np.sin(dth)
            pm = S((pw / 2 - np.abs(ey)) / px + 0.5) * S((ph / 2 - np.abs(ex)) / px + 0.5)
            h += dh * pm
            # a dark seam in the middle of each plate for extra detail
            h -= 0.5 * dh * pm * S((0.8 - np.abs(ex)) / px + 0.5)
        for (rc, wdt, dh) in st.get("rings", []):
            rc *= self.Rp
            h += dh * S((wdt / 2 - np.abs(r - rc)) / px + 0.5)
        # hub
        h = np.where(r < hub, 1.3, h)
        h += 0.25 * S((hub * 0.55 - r) / px + 0.5)
        h -= 0.6 * S((hub * 0.18 - r) / px + 0.5)
        if "bolts" in st:
            n, br, bs = st["bolts"]
            br *= self.Rp
            v = (n * th / TAU) % 1.0 - 0.5
            dth = v * TAU / n
            ex = r * np.cos(dth) - br
            ey = r * np.sin(dth)
            dd = np.sqrt(ex * ex + ey * ey)
            h += 0.35 * S((bs - dd) / px + 0.5)
        return h.astype(np.float32), a.astype(np.float32)


# ---------------------------------------------------------------- static relief: walls, ceiling
def rect_relief(h, rng, x0, y0, x1, y1, n, wmin, wmax, hmin, hmax, val=(0.2, 1.0), aspect=(0.3, 3.0)):
    for i in range(n):
        w = rng.uniform(wmin, wmax)
        hh_ = w * rng.uniform(*aspect)
        hh_ = min(max(hh_, hmin), hmax)
        x = rng.uniform(x0, x1 - w)
        y = rng.uniform(y0, y1 - hh_)
        a, b = int(x * SS), int((x + w) * SS)
        c, d = int(y * SS), int((y + hh_) * SS)
        v = rng.uniform(*val)
        sub = h[c:d, a:b]
        if rng.random() < 0.7:
            sub[...] = np.maximum(sub, sub.mean() * 0 + v)
        else:
            sub += v * 0.35


def pipes(h, rng, x0, x1, y0, y1, n, rmin, rmax, vertical=True):
    hh, ww = h.shape
    for i in range(n):
        r = rng.uniform(rmin, rmax) * SS
        if vertical:
            xc = rng.uniform(x0, x1) * SS
            a, b = int(max(xc - r, 0)), int(min(xc + r, ww))
            ya, yb = int(rng.uniform(y0, y1) * SS), int(rng.uniform(y0, y1) * SS)
            ya, yb = min(ya, yb), max(ya, yb)
            xs = np.arange(a, b) + 0.5
            prof = np.sqrt(S(1 - ((xs - xc) / r) ** 2)) * 1.2 + 0.4
            seg = h[ya:yb, a:b]
            h[ya:yb, a:b] = np.maximum(seg, prof[None, :])
            # flange rings
            for yf in range(ya, yb, int(rng.uniform(40, 120) * SS)):
                h[yf:yf + int(3 * SS), max(a - 2, 0):b + 2] = np.maximum(h[yf:yf + int(3 * SS), max(a - 2, 0):b + 2], 1.7)
        else:
            yc = rng.uniform(y0, y1) * SS
            a, b = int(max(yc - r, 0)), int(min(yc + r, hh))
            xa, xb = int(rng.uniform(x0, x1) * SS), int(rng.uniform(x0, x1) * SS)
            xa, xb = min(xa, xb), max(xa, xb)
            ys = np.arange(a, b) + 0.5
            prof = np.sqrt(S(1 - ((ys - yc) / r) ** 2)) * 1.2 + 0.4
            h[a:b, xa:xb] = np.maximum(h[a:b, xa:xb], prof[:, None])


def discs(h, rng, x0, x1, y0, y1, n, rmin, rmax):
    hh, ww = h.shape
    for i in range(n):
        R = rng.uniform(rmin, rmax) * SS
        xc, yc = rng.uniform(x0, x1) * SS, rng.uniform(y0, y1) * SS
        a, b = int(max(xc - R - 2, 0)), int(min(xc + R + 2, ww))
        c, d = int(max(yc - R - 2, 0)), int(min(yc + R + 2, hh))
        if b <= a or d <= c:
            continue
        yy, xx = np.mgrid[c:d, a:b].astype(np.float32)
        rr = np.sqrt((xx - xc) ** 2 + (yy - yc) ** 2)
        kind = rng.random()
        base = h[c:d, a:b]
        inside = rr < R
        if kind < 0.4:   # port: raised ring, recessed centre
            v = np.where(rr < R * 0.7, base - 0.5, base + 0.8) * inside + base * (~inside)
        elif kind < 0.75:  # static cog
            T = int(rng.integers(10, 30))
            th = np.arctan2(yy - yc, xx - xc)
            u = (T * th / TAU) % 1 - 0.5
            rout = R * (0.88 + 0.12 * S((0.3 - np.abs(u)) / 0.1))
            ins = rr < rout
            v = np.where(ins, base + 0.6 + 0.4 * (rr < R * 0.3), base)
            v = np.where(ins & (rr > R * 0.45) & (rr < R * 0.75), base + 0.3, v)
        else:            # domed cap
            v = base + np.sqrt(S(1 - (rr / R) ** 2)) * 1.2
        h[c:d, a:b] = v


def cables(img_h, rng, n, x0, x1, y0, y1):
    """catenary-ish cables drawn into a height map"""
    hh, ww = img_h.shape
    for i in range(n):
        xa, xb = rng.uniform(x0, x1), rng.uniform(x0, x1)
        ya = rng.uniform(y0, y1)
        yb = ya + rng.uniform(-80, 80)
        sag = rng.uniform(20, 160)
        wdt = rng.uniform(1.0, 3.0) * SS
        s = np.linspace(0, 1, 600)
        xs = (xa + (xb - xa) * s) * SS
        ys = (ya + (yb - ya) * s + sag * 4 * s * (1 - s)) * SS
        for (x, y) in zip(xs, ys):
            a, b = int(x - wdt), int(x + wdt) + 1
            c, d = int(y - wdt), int(y + wdt) + 1
            if a < 0 or c < 0 or b >= ww or d >= hh:
                continue
            img_h[c:d, a:b] = np.maximum(img_h[c:d, a:b], 1.4)


def wall_layer(seed, region, depth, density=1.0, mask_fn=None, alb=0.9, voids=0.0):
    """dense greeble wall over a region (x0,y0,x1,y1) in 1x; returns rgb, alpha at 1x full frame"""
    x0, y0, x1, y1 = region
    rng = np.random.default_rng(seed)
    hh, ww = (y1 - y0) * SS, (x1 - x0) * SS
    h = np.zeros((hh, ww), np.float32)
    # big structural panels, then progressively finer greeble
    lw, lh = x1 - x0, y1 - y0
    rect_relief(h, rng, 0, 0, lw, lh, int(60 * density * lw * lh / 5e5), 60, 220, 30, 260, (0.2, 0.7))
    rect_relief(h, rng, 0, 0, lw, lh, int(400 * density * lw * lh / 5e5), 14, 70, 6, 90, (0.4, 1.1))
    discs(h, rng, 0, lw, 0, lh, int(40 * density * lw * lh / 5e5), 8, 55)
    rect_relief(h, rng, 0, 0, lw, lh, int(1800 * density * lw * lh / 5e5), 3, 16, 2, 22, (0.6, 1.4))
    pipes(h, rng, 0, lw, 0, lh, int(30 * density * lw * lh / 5e5), 2, 9, vertical=True)
    pipes(h, rng, 0, lw, 0, lh, int(16 * density * lw * lh / 5e5), 2, 7, vertical=False)
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    X = x0 + (xx + 0.5) / SS
    Y = y0 + (yy + 0.5) / SS
    a = np.ones_like(h) if mask_fn is None else mask_fn(X, Y)
    albv = alb * (1 + 0.10 * noise(hh, ww, 30, 30, seed + 1))
    if voids > 0:
        vn = noise(hh, ww, 260, 160, seed + 2)
        albv = albv * (1 - voids * smoothstep(-0.2, 0.6, vn))
    rgb = shade(h, albv, X, Y, depth, hscale=5.0)
    return down2(rgb * a[..., None]), down2(a), (x0, y0)


# ---------------------------------------------------------------- the scene
class Scene:
    def __init__(self):
        t0 = time.time()
        m = 5.0
        # main train: A (great wheel) meshes P1; B coaxial with P1; B meshes P2
        A = Gear(640, 610, 120, m, 2, 0.30, dict(holes=(60, 0.80, 0.030), ribs=(60, 2.2), bolts=(120, 0.22, 2.2),
                                                 rings=[(0.62, 3, 0.25), (0.55, 2, -0.2), (0.35, 4, 0.3)], rim=0.08, hub=0.14,
                                                 plates=[(60, 0.47, 10, 16, 0.35), (120, 0.585, 4, 7, 0.4), (60, 0.27, 6, 12, 0.3), (60, 0.91, 5, 4, 0.3)]), 1)
        phiP = math.radians(125)
        P1x, P1y = A.cx + math.cos(phiP) * (A.Rp + 60), A.cy + math.sin(phiP) * (A.Rp + 60)
        # mesh alignment: A tooth at phiP, P1 gap at phiP+pi
        rotA0 = 0.0
        P1 = Gear(P1x, P1y, 24, m, 2, 0.30, dict(holes=(12, 0.55, 0.12), rings=[(0.85, 2, 0.3)], hub=0.30), -1)
        P1.phase = (phiP + math.pi) - (0.5) * TAU / 24 - 0.0
        A.phase = phiP - 0 * TAU / 120
        B = Gear(P1x, P1y, 96, m, 8, 0.48, dict(spokes=(12, 9.0), rings=[(0.80, 3, 0.3)], rim=0.07, hub=0.13,
                                                bolts=(24, 0.10, 2.0), plates=[(48, 0.87, 6, 8, 0.4), (12, 0.5, 14, 30, 0.35)]), -1)
        phiQ = math.radians(28)
        P2x, P2y = B.cx + math.cos(phiQ) * (B.Rp + 80), B.cy + math.sin(phiQ) * (B.Rp + 80)
        P2 = Gear(P2x, P2y, 32, m, 8, 0.48, dict(spokes=(4, 10.0), rim=0.18, hub=0.25), 1)
        B.phase = phiQ
        P2.phase = (phiQ + math.pi) - 0.5 * TAU / 32
        # escape wheel with anchor, ticking once a second
        E = Gear(300, 300, 30, 7.0, 1, 0.34, dict(holes=(30, 0.56, 0.05), plates=[(30, 0.76, 5, 7, 0.4)], rings=[(0.40, 3, 0.3), (0.66, 2, 0.3)], rim=0.12, hub=0.22),
                 1, escape=True, ticks=2)
        # deep lower wheel, sprocket
        C = Gear(300, 1640, 84, m, 2, 0.66, dict(holes=(42, 0.70, 0.08), plates=[(42, 0.5, 8, 14, 0.35)], rings=[(0.4, 4, 0.3)], hub=0.15), 1)
        Sp = Gear(905, 985, 12, 10.0, 2, 0.40, dict(spokes=(6, 8.0), rim=0.25, hub=0.3), 1)
        # background wheels, deeper in the fog
        G1 = Gear(955, 260, 90, 5.0, 2, 0.70, dict(holes=(45, 0.72, 0.06), rings=[(0.5, 3, 0.3), (0.3, 3, 0.3)], hub=0.18), -1)
        G2 = Gear(95, 820, 80, 5.0, 2, 0.72, dict(holes=(40, 0.6, 0.10), rings=[(0.85, 2, 0.3)], hub=0.18), 1)
        G3 = Gear(990, 1420, 90, 5.0, 2, 0.78, dict(holes=(45, 0.65, 0.08), hub=0.2), 1)
        # foreground silhouette wheel at the bottom right
        Fg = Gear(1020, 1900, 130, 5.0, 2, 0.0, dict(holes=(65, 0.80, 0.04), ribs=(65, 3.0), rings=[(0.6, 4, 0.3)], hub=0.12), -1, alb=0.28)
        self.back_gears = [G1, G2, G3]
        self.mid_gears = [C, B, P2, Sp]
        self.front_gears = [A, P1, E]
        self.fg_gears = []
        self.E = E
        self.Sp = Sp
        # static layers
        self.bg = self.build_background()
        self.pillars = self.build_pillars()
        self.gantry = self.build_gantry()
        self.grain = (noise(H, W, 1.3, 1.3, 901) * 0.7 + noise(H, W, 4, 4, 902) * 0.3).astype(np.float32)
        self.brush = (noise(H, W, 40, 3, 903) * 0.6 + noise(H, W, 90, 6, 904) * 0.4).astype(np.float32)
        self.rays = self.build_rays()
        print(f"static built in {time.time() - t0:.1f}s", flush=True)

    # ------------------------------------------------------------ static layers
    def build_background(self):
        # far wall of the hall: dense greeble, deep in fog, a deeper void behind the mechanism
        def vmask(X, Y):
            return np.ones_like(X)
        rgb, a, (x0, y0) = wall_layer(11, (0, 0, W, H), 0.92, density=1.0, alb=0.75, voids=0.7)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        deep = 0.30 + 0.70 * smoothstep(180, 470, np.abs(xx - 600))
        img = rgb * deep[..., None] + (1 - deep[..., None]) * palette(0.03 + 0.10 * shaft(xx, yy))
        # mid-depth buttresses with vertical rhythm
        def bmask(X, Y):
            m = np.zeros_like(X)
            for (xc, wd) in [(40, 110), (265, 64), (840, 70), (1050, 120)]:
                m = np.maximum(m, S((wd / 2 - np.abs(X - xc)) / 0.5 + 0.5))
            return m
        rgb2, a2, _ = wall_layer(12, (0, 0, W, H), 0.55, density=1.5, mask_fn=bmask, alb=0.95)
        img = img * (1 - a2[..., None]) + rgb2
        # ceiling ring around the opening, seen from below
        k = SS
        hh, ww = 260 * k, W * k
        Y2, X2 = np.mgrid[0:hh, 0:ww].astype(np.float32)
        X2 = (X2 + 0.5) / k
        Y2 = (Y2 + 0.5) / k
        ex = (X2 - 500) / 300
        ey = (Y2 + 20) / 120
        rr = np.sqrt(ex * ex + ey * ey)
        ang = np.arctan2(ey, ex)
        ring = (rr > 0.62) & (rr < 1.0 + 0.04 * np.sin(ang * 40))
        hgt = np.where(ring, 0.8 + 0.5 * (np.abs(np.sin(ang * 36)) > 0.85) + 0.4 * ((rr > 0.66) & (rr < 0.70)), 0.0)
        hgt += 0.6 * ((rr > 0.80) & (rr < 0.84))
        ar = gaussian_filter(ring.astype(np.float32), 0.6)
        cr = shade(hgt.astype(np.float32), 0.9, X2, Y2, 0.25, hscale=7.0)
        # inner lip glows with the light coming through
        lip = np.exp(-((rr - 0.63) / 0.03) ** 2) * (ey > -0.2)
        cr += lip[..., None] * col(0.5, 0.85, 1.0) * 0.8
        cr, ar = down2(cr * ar[..., None]), down2(ar)
        img[:260] = img[:260] * (1 - ar[..., None]) + cr
        # a few small amber indicator screens far off in the machinery (the only other warm notes)
        glow = np.zeros((H, W), np.float32)
        for (sx, sy, sw, sh, br) in [(262, 1290, 7, 4, 0.6), (258, 560, 6, 4, 0.5), (130, 1310, 5, 3, 0.35),
                                     (1000, 720, 7, 5, 0.5), (560, 1700, 5, 3, 0.3), (270, 1460, 5, 3, 0.4),
                                     (995, 560, 4, 3, 0.35), (830, 1240, 5, 3, 0.35)]:
            img[sy:sy + sh, sx:sx + sw] = col(1.0, 0.70, 0.30) * br * 1.6
            img[sy + 1:sy + sh - 1:2, sx:sx + sw] *= 0.75
            glow[sy:sy + sh, sx:sx + sw] = br
        img += (gaussian_filter(glow, 4) * 2.0 + gaussian_filter(glow, 16) * 3.0)[..., None] * col(1.0, 0.55, 0.16) * 0.5
        # loose cables drooping from the ceiling ring, silhouetted against the light
        ci = Image.new("L", (W * 4, 900 * 4), 0)
        cd = ImageDraw.Draw(ci)
        for (xa, ya, xb, yb, sag, wd) in [(380, 70, 170, 640, 90, 2.4), (420, 75, 520, 300, 70, 1.6), (600, 70, 860, 180, 80, 1.8), (760, 60, 1010, 520, 140, 2.4)]:
            pts = []
            for j in range(80):
                u = j / 79
                x = xa + (xb - xa) * u + sag * 0.3 * math.sin(math.pi * u)
                y = ya + (yb - ya) * u + sag * 4 * u * (1 - u)
                pts.append((x * 4, y * 4))
            cd.line(pts, fill=255, width=int(wd * 4), joint="curve")
        ca = np.asarray(ci.resize((W, 900), Image.BOX), np.float32) / 255
        Yc = np.arange(900, dtype=np.float32)[:, None] + np.zeros((1, W), np.float32)
        Xc = np.zeros((900, 1), np.float32) + np.arange(W, dtype=np.float32)[None, :]
        cc = palette(0.02 + 0.10 * shaft(Xc, Yc))
        cedge = S(-np.gradient(gaussian_filter(ca, 0.7), axis=0) * 3) * shaft(Xc, Yc)
        cc = cc + cedge[..., None] * col(0.4, 0.75, 1.0) * 0.8
        img[:900] = img[:900] * (1 - ca[..., None]) + cc * ca[..., None]
        # the opening itself
        oc = np.exp(-(((xx - 500) / 190) ** 2 + ((yy + 20) / 72) ** 2))
        img += (S(oc * 1.5) ** 1.4)[..., None] * col(0.78, 0.95, 1.0)
        return img

    def build_pillars(self):
        """near side walls framing the hall (left & right), with the gantry anchor"""
        def mask(X, Y):
            left = S((46 + 14 * (Y > 1240) - X) / 0.5 + 0.5)
            right = S((X - (1040 - 16 * (Y > 700))) / 0.5 + 0.5)
            top = S((170 - Y - 0.25 * np.abs(X - 520)) / 0.5 + 0.5) * 0  # no ceiling slab
            return np.maximum(np.maximum(left, right), top)
        rgb, a, _ = wall_layer(21, (0, 0, W, H), 0.10, density=1.4, mask_fn=mask, alb=0.45)
        return rgb, a

    def build_gantry(self):
        """gantry, desk, keeper: static RGBA at 1x (+ warm glow map)"""
        k = 4
        y0, y1 = 980, 1230
        hh = y1 - y0
        L = Image.new("L", (W * k, hh * k), 0)      # silhouettes (metal)
        Lt = Image.new("L", (W * k, hh * k), 0)     # top-facing lit edges
        Lk = Image.new("L", (W * k, hh * k), 0)     # keeper (cloth)
        Ls = Image.new("L", (W * k, hh * k), 0)     # screens (emissive)
        d, dt, dk, ds = ImageDraw.Draw(L), ImageDraw.Draw(Lt), ImageDraw.Draw(Lk), ImageDraw.Draw(Ls)

        def P(x, y):
            return (x * k, (y - y0) * k)

        def rect(dr, x0_, y0_, x1_, y1_):
            dr.polygon([P(x0_, y0_), P(x1_, y0_), P(x1_, y1_), P(x0_, y1_)], fill=255)

        def line(dr, xa, ya, xb, yb, w):
            dr.line([P(xa, ya), P(xb, yb)], fill=255, width=max(1, int(w * k)))

        gy = 1150.0      # deck level
        gx1 = 610.0      # deck end
        # deck plate + truss
        rect(d, 0, gy, gx1, gy + 4)
        rect(dt, 0, gy, gx1, gy + 1.0)
        rect(d, 0, gy + 13, gx1, gy + 16)
        for x in np.arange(0, gx1 - 10, 18):
            line(d, x, gy + 4, x + 9, gy + 13, 1.1)
            line(d, x + 9, gy + 13, x + 18, gy + 4, 1.1)
        # railing
        for x in np.arange(4, gx1, 26):
            line(d, x, gy, x, gy - 21, 1.2)
        line(d, 0, gy - 21, gx1, gy - 21, 1.4)
        line(dt, 0, gy - 21.5, gx1, gy - 21.5, 0.8)
        line(d, 0, gy - 11, gx1, gy - 11, 0.8)
        # hanging tie rods up into the dark
        for x in [120, 330, 560]:
            line(d, x, gy - 21, x + 10, y0, 1.3)
        # end bracket and lamp post
        rect(d, gx1 - 6, gy - 30, gx1, gy + 16)
        # desk: small console with dial bank, angled top
        dx0, dx1 = 372, 432
        d.polygon([P(dx0, gy), P(dx0 + 3, gy - 22), P(dx1 - 2, gy - 26), P(dx1, gy)], fill=255)
        rect(dt, dx0 + 3, gy - 23, dx1 - 2, gy - 22)
        # screen housing rising behind the desk
        d.polygon([P(dx0 + 10, gy - 22), P(dx0 + 12, gy - 46), P(dx1 - 4, gy - 50), P(dx1 - 3, gy - 24)], fill=255)
        # screens & dials (emissive)
        rect(ds, dx0 + 14, gy - 44, dx0 + 29, gy - 34)
        rect(ds, dx0 + 31, gy - 46, dx1 - 6, gy - 36)
        for (cx_, cy_, rr_) in [(dx0 + 18, gy - 28, 3.2), (dx0 + 27, gy - 29, 2.6), (dx0 + 37, gy - 30, 3.4), (dx0 + 47, gy - 31, 2.4)]:
            ds.ellipse([P(cx_ - rr_, cy_ - rr_), P(cx_ + rr_, cy_ + rr_)], fill=255)
        rect(ds, dx0 + 14, gy - 32, dx0 + 22, gy - 31)
        # keeper on a stool, facing the desk (to the right), back three-quarter
        kx = 352.0
        line(d, kx - 4, gy, kx - 2, gy - 14, 1.2)  # stool legs
        line(d, kx + 6, gy, kx + 4, gy - 14, 1.2)
        rect(d, kx - 6, gy - 15, kx + 7, gy - 13)
        # seated, hunched toward the dials; long coat falls past the stool
        coat = [(kx - 8, gy - 2), (kx - 10, gy - 12), (kx - 9, gy - 24), (kx - 6, gy - 34), (kx - 1, gy - 40),
                (kx + 5, gy - 42), (kx + 10, gy - 39), (kx + 12, gy - 33), (kx + 11, gy - 26), (kx + 9, gy - 20),
                (kx + 9, gy - 15), (kx + 4, gy - 12), (kx - 2, gy - 9), (kx - 3, gy - 2)]
        dk.polygon([P(x, y) for x, y in coat], fill=255)
        # thigh forward to the desk, shin down
        dk.polygon([P(kx + 2, gy - 17), P(kx + 20, gy - 16), P(kx + 21, gy - 11), P(kx + 2, gy - 11)], fill=255)
        dk.polygon([P(kx + 16, gy - 13), P(kx + 21, gy - 13), P(kx + 22, gy), P(kx + 17, gy)], fill=255)
        # arm reaching to the console
        dk.polygon([P(kx + 6, gy - 37), P(kx + 11, gy - 36), P(kx + 22, gy - 27), P(kx + 24, gy - 25), P(kx + 20, gy - 23), P(kx + 8, gy - 30)], fill=255)
        # head, bowed toward the screens
        dk.ellipse([P(kx + 3, gy - 51), P(kx + 12, gy - 41.5)], fill=255)
        Lr = [np.asarray(im.resize((W, hh), Image.BOX), np.float32) / 255 for im in (L, Lt, Lk, Ls)]
        metal, topl, keeper, scr = Lr
        yy, xx = np.mgrid[0:hh, 0:W].astype(np.float32)
        X, Y = xx + 0.5, yy + y0 + 0.5
        # warm glow from the screens onto nearby surfaces
        glow_src = gaussian_filter(scr, 2.0)
        warm = gaussian_filter(scr, 9.0) * 7.0 + gaussian_filter(scr, 30.0) * 10.0
        # metal colour: dark silhouettes with cool top edges (shaft light), warm near the desk
        I = shaft(X, Y) * 0.8 + ambient(Y)
        mb = 0.10 + 0.35 * I
        mrgb = palette(mb) + topl[..., None] * palette(0.35 + 0.9 * I) * 0.8
        mrgb = mrgb + (S(warm) * 0.55)[..., None] * col(1.0, 0.52, 0.16) * 0.6
        # keeper: dark coat, warm rim from the screens on the right, cool shaft rim on top
        kr = palette(0.05 + 0.10 * I)
        kb = gaussian_filter(keeper, 0.9)
        gyk, gxk = np.gradient(kb)
        rimw = S(-gxk * 2.5) * 1.2
        rimc = S(gyk * 2.5) * 1.0
        kr = kr + rimw[..., None] * col(1.0, 0.55, 0.20) + rimc[..., None] * col(0.35, 0.70, 1.0) * (0.3 + I)[..., None]
        kr = kr + (S(warm) * 0.25)[..., None] * col(1.0, 0.5, 0.15) * 0.4
        head = S((gy - 41 - Y) / 1.0) * keeper
        kr = kr + (head * S((X - kx - 7) / 3))[..., None] * col(0.85, 0.45, 0.20) * 0.7
        rgb = mrgb * metal[..., None]
        alpha = S(metal)
        rgb = rgb * (1 - keeper[..., None]) + kr * keeper[..., None]
        alpha = S(alpha + keeper)
        scol = col(1.0, 0.72, 0.30)
        rgb = rgb * (1 - scr[..., None]) + (scr[..., None] * scol * (0.95 + 0.2 * np.sin(Y * 3.1))[..., None])
        alpha = S(alpha + scr)
        self.dial = (dx0 + 37, gy - 30, 3.4)
        self.gy0 = y0
        # glow (additive, applied after) as full-res map in band
        glow = gaussian_filter(scr, 6) * 0.9 + gaussian_filter(scr, 22) * 0.9 + gaussian_filter(scr, 60) * 0.8
        return rgb, alpha, glow

    def build_rays(self):
        """static god-ray streak pattern inside the shaft (angular noise from the source)"""
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        sx, sy = 480.0, -250.0
        ang = np.arctan2(xx - sx, yy - sy)
        n1 = np.interp(ang, np.linspace(-1.2, 1.2, 400), np.random.default_rng(3).standard_normal(400))
        n1 = gaussian_filter(n1, (0, 0))
        streak = gaussian_filter(n1, 1.5)
        return 0.75 + 0.25 * streak

    # ------------------------------------------------------------ dynamic pieces
    @staticmethod
    def chain_strip(img, x, ytop, ybot, pitch, shift, depth, ra=9.0, shadow=True):
        """vertical chain of alternating face-on / edge-on links, sliding by `shift` px"""
        y0, y1 = max(int(ytop), 0), min(int(ybot), H)
        half = int(ra + 8)
        hh = (y1 - y0) * SS
        ww = 2 * half * SS
        yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
        X = int(x) - half + (xx + 0.5) / SS
        Y = y0 + (yy + 0.5) / SS
        s = (Y - shift) % (2 * pitch)
        lx = X - x
        f1 = s / pitch
        k = np.floor(f1)
        fr = f1 - k
        face = (k % 2) == 0
        ey = (fr - 0.5) * pitch
        rb = pitch * 0.62
        e = np.sqrt((lx / ra) ** 2 + (ey / rb) ** 2)
        ring = S((0.22 - np.abs(e - 0.78)) * 14)
        bw = ra * 0.33
        bar = S((bw - np.abs(lx)) * 1.5) * S((pitch * 0.64 - np.abs(ey)) * 0.6)
        h = np.where(face, ring, bar)
        a = S(h * 3)
        hgt = np.where(face, 1 - np.abs(e - 0.78) * 4, np.sqrt(S(1 - (lx / bw) ** 2)))
        rgb = shade(hgt.astype(np.float32) * a, 1.0, X, Y, depth, hscale=4.0, blur=0.7)
        rgbd, ad = down2(rgb * a[..., None]), down2(a)
        xi = int(x) - half
        if shadow:
            sh = gaussian_filter(ad, 4)
            img[y0 + 10:y1, xi + 6:xi + 6 + 2 * half] *= (1 - 0.5 * sh[:y1 - y0 - 10])[..., None]
        reg = img[y0:y1, xi:xi + 2 * half]
        reg *= (1 - ad[..., None])
        reg += rgbd

    @staticmethod
    def weight(img, cx, cy, pr, bw, bh, depth):
        """pulley block with a ribbed cylindrical counterweight hanging below it"""
        y0, y1 = int(cy - pr - 4), min(int(cy + pr + 30 + bh), H)
        x0 = int(cx - bw - 6)
        ww, hh = int(2 * bw + 12), y1 - y0
        yy, xx = np.mgrid[0:hh * SS, 0:ww * SS].astype(np.float32)
        X = x0 + (xx + 0.5) / SS
        Y = y0 + (yy + 0.5) / SS
        lx = X - cx
        rp = np.sqrt(lx ** 2 + (Y - cy) ** 2)
        pul = S((pr + 3 - rp) * SS)
        strap = S((pr * 0.35 - np.abs(lx)) * SS) * (Y > cy) * (Y < cy + pr + 34)
        top = cy + pr + 30
        bodyy = (Y > top) & (Y < top + bh)
        body = S((bw - np.abs(lx)) * SS) * bodyy
        hw = bw * (0.4 + 0.6 * S((Y - (top - 22)) / 22))
        cone = S((hw - np.abs(lx)) * SS) * (Y > top - 22) * (Y <= top)
        a = np.maximum.reduce([pul, strap, body, cone])
        cyl = np.sqrt(S(1 - (lx / bw) ** 2))
        ribs = 0.25 * (((Y - top) % 26) < 3) + 0.2 * (((Y - top) % 78) < 7)
        hgt = np.where(body > 0, cyl * 1.6 + ribs, 0.0) + pul * (1.0 + 0.4 * (np.abs(rp - pr * 0.55) < 2.5) - 0.3 * (rp < pr * 0.2)) + strap * 0.8
        hgt = np.where(cone > 0, np.maximum(hgt, np.sqrt(S(1 - (lx / np.maximum(hw, 1)) ** 2)) * 1.4), hgt)
        albw = np.where(body + cone > 0, 0.25 + 0.75 * cyl ** 0.7, 0.95)
        rgb = shade(hgt.astype(np.float32), albw, X, Y, depth, hscale=6.0)
        band = (np.exp(-((lx / bw + 0.35) / 0.10) ** 2) * 0.9 + np.exp(-((lx / bw - 0.55) / 0.06) ** 2) * 0.35) * (body + cone)
        rgb += (band * (0.25 + 1.2 * shaft(X, Y)))[..., None] * col(0.30, 0.62, 0.95)
        rgbd, ad = down2(rgb * a[..., None]), down2(a)
        reg = img[y0:y1, x0:x0 + ww]
        reg *= (1 - ad[..., None])
        reg += rgbd

    def chains(self, img, t):
        """chains running into the darkness; links slide exactly 2 pitches per loop"""
        Sp = self.Sp
        pitch = TAU * Sp.Rp / Sp.T
        shift = 2 * pitch * t
        sway = 1.0 * math.sin(TAU * t)
        self.chain_strip(img, Sp.cx - Sp.Rp, Sp.cy, H, pitch, shift, 0.42)
        self.chain_strip(img, Sp.cx + Sp.Rp, Sp.cy, H, pitch, -shift, 0.42)

    def main_chains(self, img, t):
        """the great counterweight chains, falling from the dark above through the shaft"""
        pitch = 34.0
        shift = 2 * pitch * t
        sway = 0.8 * math.sin(TAU * t + 1.0)
        cx, cy = 690.0, 1400.0
        self.chain_strip(img, cx - 40 + sway * 0.3, -10, cy, pitch, shift, 0.50, ra=11.0)
        self.chain_strip(img, cx + 40 + sway * 0.3, -10, cy, pitch, -shift, 0.50, ra=11.0)
        self.weight(img, cx + sway, cy, 42, 90, 300, 0.30)

    def anchor(self, img, t):
        """escapement anchor rocking above the escape wheel, synced to its ticks"""
        E = self.E
        f = (t * E.ticks) % 1.0
        k = int(math.floor(t * E.ticks)) % 2
        swing = 0.07 * (1 if k == 0 else -1) * (1 - 2 * smoothstep(0.0, 0.14, f)) * -1
        px_, py_ = E.cx, E.cy - E.Rt - 70
        img_ = Image.new("L", (300 * 4, 320 * 4), 0)
        dd = ImageDraw.Draw(img_)
        ox, oy = px_ - 150, py_ - 60
        def P(ang, r):
            a = ang + swing
            return ((px_ + math.sin(a) * r - ox) * 4, (py_ + math.cos(a) * r - oy) * 4)
        # arms
        for sgn in (-1, 1):
            pts = []
            for j in range(12):
                aa = sgn * (0.05 + 0.55 * j / 11)
                pts.append(P(aa, 46 + 60 * (j / 11) ** 0.8))
            for j in range(11, -1, -1):
                aa = sgn * (0.05 + 0.55 * j / 11)
                pts.append(P(aa, 24 + 60 * (j / 11) ** 0.8))
            dd.polygon(pts, fill=255)
            # pallet hooks
            dd.polygon([P(sgn * 0.58, 84), P(sgn * 0.64, 118), P(sgn * 0.52, 112), P(sgn * 0.50, 86)], fill=255)
        dd.ellipse([((px_ - 20 - ox) * 4, (py_ - 20 - oy) * 4), ((px_ + 20 - ox) * 4, (py_ + 20 - oy) * 4)], fill=255)
        # crutch rod up into the dark
        dd.polygon([P(math.pi - 0.02, 20), P(math.pi - 0.006, 120), P(math.pi + 0.006, 120), P(math.pi + 0.02, 20)], fill=255)
        a = np.asarray(img_.resize((300, 320), Image.BOX), np.float32) / 255
        X = ox + np.arange(300, dtype=np.float32)[None, :] + 0.5 + np.zeros((320, 1), np.float32)
        Y = oy + np.arange(320, dtype=np.float32)[:, None] + 0.5 + np.zeros((1, 300), np.float32)
        a2 = np.asarray(img_.resize((600, 640), Image.BOX), np.float32) / 255
        X2 = ox + (np.arange(600, dtype=np.float32)[None, :] + 0.5) / 2 + np.zeros((640, 1), np.float32)
        Y2 = oy + (np.arange(640, dtype=np.float32)[:, None] + 0.5) / 2 + np.zeros((1, 600), np.float32)
        rgb = shade(gaussian_filter(a2, 1.2), 1.0, X2, Y2, 0.36, hscale=8.0)
        rgb = down2(rgb * a2[..., None])
        x0, y0 = int(ox), int(oy)
        cy0, cx0 = max(y0, 0), max(x0, 0)
        reg = img[cy0:y0 + 320, cx0:x0 + 300]
        sa = a[cy0 - y0:, cx0 - x0:]
        sr = rgb[cy0 - y0:, cx0 - x0:]
        reg *= (1 - sa[..., None])
        reg += sr

    def dust(self, img, t):
        if not hasattr(self, "_dust"):
            rng = np.random.default_rng(77)
            n = 420
            self._dust = dict(y0=rng.uniform(-100, H, n), L=rng.uniform(40, 140, n), ph=rng.random(n),
                              frac=rng.normal(0, 0.55, n), ph1=rng.random(n), big=rng.random(n) < 0.06,
                              sb=rng.uniform(2.5, 5.0, n), ss=rng.uniform(0.5, 1.3, n), ph2=rng.random(n),
                              br=rng.uniform(0.4, 1.0, n))
        D = self._dust
        for i in range(len(D["y0"])):
            u = (t + D["ph"][i]) % 1.0
            yy = D["y0"][i] + D["L"][i] * u
            env = math.sin(math.pi * u) ** 0.5      # fades in/out exactly where it wraps
            w = 130 + 0.24 * max(yy, 0)
            xa = AX0[0] + (AX1[0] - AX0[0]) * (yy - AX0[1]) / (AX1[1] - AX0[1])
            ph = D["ph1"][i]
            x = xa + D["frac"][i] * w + 4 * math.sin(TAU * (t + ph)) + 2 * math.sin(TAU * (2 * t + ph * 1.7))
            big = D["big"][i]
            size = D["sb"][i] if big else D["ss"][i]
            r = int(size * 3) + 2
            xi, yi = int(x) - r, int(yy) - r
            if xi < 0 or yi < 0 or xi + 2 * r + 1 >= W or yi + 2 * r + 1 >= H:
                continue
            I = float(shaft(np.float32(x), np.float32(yy)))
            tw = 0.6 + 0.4 * math.sin(TAU * (t * 2 + D["ph2"][i]))
            b = I * tw * env * (0.25 if big else D["br"][i])
            if b < 0.01:
                continue
            gy_, gx_ = np.mgrid[yi:yi + 2 * r + 1, xi:xi + 2 * r + 1].astype(np.float32) + 0.5
            g = np.exp(-((gx_ - x) ** 2 + (gy_ - yy) ** 2) / (size * size))
            img[yi:yi + 2 * r + 1, xi:xi + 2 * r + 1] += (b * g)[..., None] * col(0.70, 0.90, 1.0)

    def frame(self, fi):
        t = fi / NF
        img = self.bg.copy()
        for g in self.back_gears:
            self.put(img, g.render(t), shadow=(14, 10, 0.55), thick=(5, col(0.015, 0.04, 0.10)))
        self.main_chains(img, t)
        for g in self.mid_gears:
            self.put(img, g.render(t), shadow=(26, 16, 0.65), thick=(8, col(0.02, 0.06, 0.14)))
        self.chains(img, t)
        for g in self.front_gears:
            self.put(img, g.render(t), shadow=(34, 20, 0.6), thick=(11, col(0.03, 0.08, 0.18)))
        self.anchor(img, t)
        # side walls
        prgb, pa = self.pillars
        img = img * (1 - pa[..., None]) + prgb
        # gantry, desk, keeper
        grgb, ga, glow = self.gantry
        y0 = self.gy0
        reg = img[y0:y0 + ga.shape[0]]
        reg *= (1 - ga[..., None])
        reg += grgb
        # dial needle tick-tock (one jump each second, with a damped wobble)
        cx_, cy_, rr_ = self.dial
        f = (t * 2) % 1.0
        k = int(math.floor(t * 2)) % 2
        target = 0.35 if k == 0 else -0.35
        prev = -target
        e = math.exp(-f / 0.05)
        ang = target + (prev - target) * e * math.cos(f * 60)
        ang -= math.pi / 2
        for j in range(12):
            s = j / 11 * rr_ * 0.9
            x = cx_ + math.cos(ang) * s
            yv = cy_ + math.sin(ang) * s
            xi, yi = int(x), int(yv)
            fx, fy = x - xi, yv - yi
            for (ox_, oy_, wgt) in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                img[yi + oy_, xi + ox_] = img[yi + oy_, xi + ox_] * (1 - 0.8 * wgt) + col(0.25, 0.08, 0.02) * 0.8 * wgt
        # screen glow + flicker
        flick = 0.92 + 0.05 * math.sin(TAU * 4 * t) + 0.03 * math.sin(TAU * 7 * t + 1.0)
        img[y0:y0 + glow.shape[0]] += (glow * flick)[..., None] * col(1.0, 0.55, 0.16) * 0.55
        # foreground silhouette gear
        for g in self.fg_gears:
            self.put(img, g.render(t))
        # the depths fall away into darkness
        yy_ = np.arange(H, dtype=np.float32)[:, None]
        xx_ = np.arange(W, dtype=np.float32)[None, :]
        dark = 0.62 * smoothstep(1150, 1920, yy_) * (1 - 0.6 * shaft(xx_, yy_))
        img *= (1 - dark)[..., None]
        # volumetric shaft
        yy = np.arange(H, dtype=np.float32)[:, None]
        xx = np.arange(W, dtype=np.float32)[None, :]
        sh = shaft(xx, yy)
        vol = sh * self.rays * (0.20 + 0.14 * np.exp(-yy / 500))
        img += vol[..., None] * col(0.35, 0.70, 1.0)
        self.dust(img, t)
        # bloom
        bl = gaussian_filter(np.maximum(img - 0.55, 0), (10, 10, 0))
        img += bl * 0.6
        # locked grain
        img *= (1 + 0.035 * self.grain + 0.05 * self.brush)[..., None]
        img += (0.006 * self.grain)[..., None]
        return img

    @staticmethod
    def put(img, res, shadow=None, thick=None):
        if res is None:
            return
        x0, y0, rgb, a = res
        h_, w_ = a.shape
        if shadow is not None:
            off, sig, k = shadow
            pad = int(off + 3 * sig + 2)
            can = np.zeros((h_ + 2 * pad, w_ + 2 * pad), np.float32)
            can[pad + off:pad + off + h_, pad:pad + w_] = a
            can = gaussian_filter(can, sig)
            ya, xa = y0 - pad, x0 - pad
            ca, cb = max(ya, 0), min(ya + can.shape[0], H)
            cc, cd = max(xa, 0), min(xa + can.shape[1], W)
            if cb > ca and cd > cc:
                img[ca:cb, cc:cd] *= (1 - k * can[ca - ya:cb - ya, cc - xa:cd - xa])[..., None]
        if thick is not None:
            tpx, tcol = thick
            for j in range(1, tpx + 1):
                ya = y0 + j
                cb = min(ya + h_, H)
                if cb <= ya:
                    continue
                reg = img[ya:cb, x0:x0 + w_]
                aa = a[:cb - ya] * (0.9 if j < tpx else 0.6)
                shade_j = tcol * (0.7 + 0.6 * (j == tpx))
                reg *= (1 - aa[..., None])
                reg += aa[..., None] * shade_j
        reg = img[y0:y0 + h_, x0:x0 + w_]
        reg *= (1 - a[..., None])
        reg += rgb


def to8(img):
    rng = np.random.default_rng(1)
    dither = rng.uniform(-0.5, 0.5, img.shape).astype(np.float32)
    return np.clip(img * 255 + dither + 0.5, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        fi = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "work", "still.png")
        sc = Scene()
        t0 = time.time()
        im = sc.frame(fi)
        print(f"frame in {time.time() - t0:.1f}s")
        Image.fromarray(to8(im)).save(out)
    elif mode == "frames":
        a, b = int(sys.argv[2]), int(sys.argv[3])
        od = os.path.join(HERE, "work", "frames")
        os.makedirs(od, exist_ok=True)
        sc = Scene()
        for fi in range(a, b):
            t0 = time.time()
            im = sc.frame(fi)
            Image.fromarray(to8(im)).save(os.path.join(od, f"f{fi:03d}.png"))
            print(f"frame {fi} {time.time() - t0:.1f}s", flush=True)
