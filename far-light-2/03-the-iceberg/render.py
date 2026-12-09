"""03-the-iceberg: per-frame compositing + autochrome plate simulation.

usage:
  python3 render.py still [t]        -> work/still_<t>.png (+ crops)
  python3 render.py clip             -> out/clip.mp4 (frames piped to ffmpeg)
"""
import math
import os
import subprocess
import sys
import time

import numpy as np
from numba import njit, prange
from PIL import Image, ImageDraw
from scipy import ndimage

import berg
from berg import hash3

W, H = berg.W, berg.H
F = berg.F
HZ = berg.HORIZON
CAMH = berg.CAM_H
PERIOD = 2.0
NFR = 60
G = 9.81

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
OUT = os.path.join(HERE, 'out')


# ===================================================================== static
def load_static():
    d = np.load(os.path.join(WORK, 'static_1.00.npz'))
    return d['img'], d['depth'], d['refl'], d['wdist']


def tileable_noise(h, w, sigmas, weights, seed):
    """Smooth periodic (wrap) noise field in [0,1]-ish, mean 0.5."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    for s, wt in zip(sigmas, weights):
        n = rng.standard_normal((h, w)).astype(np.float32)
        n = ndimage.gaussian_filter(n, s, mode='wrap')
        n /= n.std() + 1e-9
        acc += wt * n
    acc /= np.sqrt(sum(w_ * w_ for w_ in weights))
    return acc


# ===================================================================== water
def wave_components():
    """Deep-water waves whose periods divide the 2 s loop (dispersion-true)."""
    rng = np.random.default_rng(3)
    comps = []
    # (harmonic n, count, amplitude m, mean direction, spread)
    spec = [(1, 5, 0.005, -0.15, 0.55), (2, 6, 0.0012, 0.1, 0.9),
            (3, 7, 0.0006, 0.0, 1.2), (4, 7, 0.00025, 0.3, 1.5),
            (6, 8, 0.00008, 0.0, 2.0)]
    for n, cnt, amp, md, sp in spec:
        w = math.pi * n                    # omega: period 2/n s
        k = w * w / G
        for c in range(cnt):
            th = md + sp * (rng.random() - 0.5) * 2
            # waves travel mostly toward the camera (-z) and across
            kx = k * math.sin(th); kz = -k * math.cos(th)
            a = amp * (0.6 + 0.8 * rng.random())
            ph = rng.random() * 2 * math.pi
            comps.append((kx, kz, w, a, ph))
    return comps


WAVES = wave_components()


def water_slopes(X, Z, fx, fz, t):
    """Surface slopes with per-pixel band limiting (footprint fx, fz in m)."""
    sx = np.zeros_like(X); sz = np.zeros_like(X); lost = np.zeros_like(X)
    for kx, kz, w, a, ph in WAVES:
        att = np.exp(-0.5 * ((kx * fx) ** 2 + (kz * fz) ** 2) * 1.6)
        c = np.cos(kx * X + kz * Z - w * t + ph) * (a * att)
        sx += -kx * c
        sz += -kz * c
        lost += (a * math.hypot(kx, kz)) ** 2 * (1 - att * att)
    # slow standing swell: breathes in place, period 2 s
    for kx, kz, a, ph in ((0.06, -0.21, 0.0, 0.3), (-0.11, -0.17, 0.0, 2.0)):
        att = np.exp(-0.5 * ((kx * fx) ** 2 + (kz * fz) ** 2))
        st = math.cos(math.pi * t + ph)
        s_ = np.cos(kx * X + kz * Z) * (a * att * st)
        sx += -kx * s_ * 0  # keep standing swell in z only for calm look
        sz += kz * np.sin(kx * X + kz * Z) * (a * att * st)
    return sx, sz, lost


# ===================================================================== boat
BOAT_X, BOAT_Z = 1.2, 78.0


def draw_boat(t, ss=4):
    """Rower in a small wooden boat. Returns (x0, y0, rgb, alpha) at full res,
    and a mirrored layer for the reflection, plus drip points."""
    pxm = F / BOAT_Z                       # px per metre at boat distance
    cx = W / 2 + F * BOAT_X / BOAT_Z
    wl = HZ + F * CAMH / BOAT_Z            # waterline row
    ph = 2 * math.pi * t / PERIOD
    bob = 0.05 * math.sin(ph) + 0.015 * math.sin(2 * ph + 1.0)
    roll = math.radians(1.3) * math.sin(ph - 0.9)
    pitch = 0.015 * math.sin(ph + 0.5)
    bw, bh = 240, 120
    x0 = int(cx - bw / 2); y0 = int(wl - bh + 22)
    S = ss * pxm

    def P(u, v):
        # boat-local metres (u along hull to the right, v up from waterline)
        uu = u; vv = v + bob + pitch * u
        # roll leans the upper body around the waterline
        uu, vv = uu + roll * vv, vv
        return ((cx + uu * pxm - x0) * ss, (wl - vv * pxm - y0) * ss)

    lay_rgb = Image.new('RGB', (bw * ss, bh * ss), (0, 0, 0))
    lay_a = Image.new('L', (bw * ss, bh * ss), 0)
    dr = ImageDraw.Draw(lay_rgb); da = ImageDraw.Draw(lay_a)

    def poly(pts, col):
        q = [P(u, v) for u, v in pts]
        dr.polygon(q, fill=col); da.polygon(q, fill=255)

    def line(pts, col, wid):
        q = [P(u, v) for u, v in pts]
        dr.line(q, fill=col, width=max(1, int(wid * S)), joint='curve')
        da.line(q, fill=255, width=max(1, int(wid * S)), joint='curve')

    def ell(u, v, ru, rv, col):
        a = P(u - ru, v + rv); b = P(u + ru, v - rv)
        dr.ellipse([a, b], fill=col); da.ellipse([a, b], fill=255)

    def c8(rgb):
        return tuple(int(255 * min(1, x) ** (1 / 2.2)) for x in rgb)

    hull = c8((0.050, 0.040, 0.034))
    strake = c8((0.20, 0.16, 0.12))
    coat = c8((0.045, 0.048, 0.055))
    cap = c8((0.30, 0.07, 0.06))
    skin = c8((0.42, 0.26, 0.19))
    wood = c8((0.36, 0.27, 0.17))

    L = 4.3
    # hull: sheer rising at the bow (left) and stern (right)
    n = 24
    sheer = []
    for i in range(n + 1):
        u = -L / 2 + L * i / n
        r = abs(2 * u / L)
        v = 0.42 + 0.30 * r ** 3 + (0.10 if u < 0 else 0.0) * r ** 4
        sheer.append((u, v))
    water = [(L / 2 * 0.90, -0.35), (-L / 2 * 0.92, -0.35)]
    poly(sheer + water, hull)
    # pale rubbing strake just below the gunwale
    line([(u, v - 0.06) for u, v in sheer[2:-2]], strake, 0.05)
    # far-side oar: raised, slanting up behind the rower
    line([(0.25, 0.85), (-0.9, 1.55)], wood, 0.05)
    poly([(-0.85, 1.52), (-1.35, 1.88), (-1.45, 1.80), (-0.95, 1.47)], wood)
    # rower, seated amidships facing the stern (right), hunched
    poly([(0.05, 0.42), (0.55, 0.42), (0.62, 0.86), (0.48, 1.16), (0.18, 1.22),
          (-0.02, 1.02)], coat)
    ell(0.44, 1.29, 0.12, 0.13, skin)
    poly([(0.31, 1.33), (0.57, 1.34), (0.53, 1.46), (0.38, 1.47)], cap)
    # arms reaching to the oar looms
    line([(0.45, 1.08), (0.75, 0.92), (0.92, 0.96)], coat, 0.11)
    # near oar: loom across the gunwale, blade raised high to the right
    line([(0.80, 0.95), (2.6, 1.75)], wood, 0.055)
    poly([(2.5, 1.70), (3.25, 2.08), (3.33, 1.98), (2.6, 1.62)], wood)
    # stern post / bow post tips
    line([(-L / 2 + 0.05, 0.7), (-L / 2 - 0.05, 0.95)], hull, 0.06)

    rgb = np.asarray(lay_rgb.resize((bw, bh), Image.LANCZOS), np.float32) / 255.0
    a = np.asarray(lay_a.resize((bw, bh), Image.LANCZOS), np.float32) / 255.0
    wl_eff = wl - bob * pxm
    rows = np.arange(bh)[:, None] + y0
    a = a * np.clip(wl_eff - rows + 0.5, 0, 1)
    rgb = (np.clip(rgb, 0, 1) ** 2.2) / np.maximum(a[..., None], 1e-3)
    rgb = np.where(a[..., None] > 1e-3, rgb, 0)
    # mirrored layer for reflection (about the waterline row)
    tip_r = P(3.30, 1.96); tip_l = P(-1.42, 1.84)
    drips = [((tip_r[0] / ss + x0), (tip_r[1] / ss + y0)),
             ((tip_l[0] / ss + x0), (tip_l[1] / ss + y0))]
    return x0, y0, rgb, a, wl_eff, drips


def composite_layer(dst, rgb, a, x0, y0):
    h, w = a.shape
    ys = slice(max(0, y0), min(H, y0 + h)); xs = slice(max(0, x0), min(W, x0 + w))
    sa = a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0, None]
    sr = rgb[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    dst[ys, xs] = dst[ys, xs] * (1 - sa) + sr * sa


# ===================================================================== birds
def draw_birds(img, t, ss=4):
    """Three gulls wheeling on one circle, each advancing 1/3 turn per loop."""
    lay = Image.new('L', (W * 1, H * 1), 0)
    out = []
    flocks = [  # centre x, y (m), z, radius, base phase, n
        (-15.0, 40.0, 130.0, 6.0, 0.0, 3, 1),
        (12.0, 34.0, 118.0, 4.0, 1.3, 2, -1),
    ]
    for (bx, by, bz, R, ph0, nb, dirn) in flocks:
        for i in range(nb):
            ang = ph0 + dirn * 2 * math.pi * (i + t / PERIOD) / nb
            X = bx + R * math.cos(ang)
            Z = bz + R * math.sin(ang) * 0.8
            Y = by + 1.5 * math.sin(ang * 2 + 0.5)
            sx = W / 2 + F * X / Z
            sy = HZ - F * (Y - CAMH) / Z
            span = 1.35 * F / Z
            # heading tangent to circle: wing foreshortening
            fore = abs(math.sin(ang)) * 0.45 + 0.55
            flap = math.sin(2 * math.pi * 2.37 * (i + t / PERIOD))  # phase follows the slot
            out.append((sx, sy, span * fore, flap, Z))
    return out


def render_birds(img, birds, ss=6):
    for sx, sy, span, flap, Z in birds:
        bw = int(span * 1.6) + 6
        lay = Image.new('L', (bw * ss, bw * ss), 0)
        d = ImageDraw.Draw(lay)
        c = bw * ss / 2
        s = span * ss / 2
        lift = 0.28 * flap
        pts = [(c - s, c - s * (0.10 + lift)), (c - s * 0.45, c - s * (0.22 + 0.5 * lift)),
               (c, c + s * 0.05), (c + s * 0.45, c - s * (0.22 + 0.5 * lift)),
               (c + s, c - s * (0.10 + lift))]
        # wings as tapered blades: thick at the root, thin at the tips
        for sgn in (-1, 1):
            tip = (c + sgn * s, c - s * (0.10 + lift))
            elb = (c + sgn * s * 0.42, c - s * (0.24 + 0.5 * lift))
            root = (c + sgn * s * 0.08, c)
            th = 0.26 * s
            poly = [root, (elb[0], elb[1] - th * 0.6), tip, (elb[0], elb[1] + th), (root[0], root[1] + th * 1.2)]
            d.polygon(poly, fill=255)
        d.ellipse([c - s * 0.14, c - s * 0.05, c + s * 0.14, c + s * 0.13], fill=255)
        a = np.asarray(lay.resize((bw, bw), Image.LANCZOS), np.float32) / 255.0
        x0 = int(sx - bw / 2); y0 = int(sy - bw / 2)
        T = math.exp(-Z * 0.00135 * 0.9)
        col = np.array([0.05, 0.05, 0.06]) * T + np.array([0.74, 0.72, 0.72]) * (1 - T)
        rgb = np.broadcast_to(col.astype(np.float32), a.shape + (3,))
        composite_layer(img, rgb, np.clip(a * 1.3, 0, 1), x0, y0)


# ===================================================================== fog
class Fog:
    def __init__(self):
        self.n1 = tileable_noise(480, 1080, [34, 14, 5], [1.0, 0.55, 0.25], 11)
        self.n2 = tileable_noise(480, 1080, [40, 16, 6], [1.0, 0.5, 0.25], 12)
        self.n3 = tileable_noise(360, 1080, [22, 9], [1.0, 0.4], 13)

    @staticmethod
    def scroll(n, dx, dy=0.0):
        return ndimage.shift(n, (dy, dx), order=1, mode='wrap')

    def loop_field(self, n, v, t, dy_v=0.0):
        """Drifting noise that loops: two drifting copies cross-faded."""
        w = t / PERIOD
        a = self.scroll(n, v * t, dy_v * t)
        b = self.scroll(n, v * (t - PERIOD), dy_v * (t - PERIOD))
        f = (1 - w) * a + w * b
        return f / np.sqrt((1 - w) ** 2 + w ** 2)


# ===================================================================== autochrome
@njit(parallel=True, cache=True)
def grain_cover(h, w, cell, seed, clump, out):
    """Starch-grain screen: jittered Voronoi grains, colour by clumped choice.
    out[y,x,0..2] = coverage of orange, green, violet grains; remainder is the
    carbon-black packing between grains. 4x4 supersampled per pixel."""
    gw = int(w / cell) + 3
    ss = 4
    for y in prange(h):
        for x in range(w):
            acc0 = 0.0; acc1 = 0.0; acc2 = 0.0
            for sy in range(ss):
                for sx in range(ss):
                    px = x + (sx + 0.5) / ss
                    py = y + (sy + 0.5) / ss
                    gx = int(px / cell); gy = int(py / cell)
                    f1 = 1e9; f2 = 1e9; best = 0
                    bcx = 0; bcy = 0
                    for oy in range(-1, 2):
                        for ox in range(-1, 2):
                            cx = gx + ox; cy = gy + oy
                            hsh = hash3(cx, cy, seed)
                            hsh2 = hash3(cx, cy, seed + 1)
                            qx = (cx + 0.1 + 0.8 * hsh) * cell
                            qy = (cy + 0.1 + 0.8 * hsh2) * cell
                            # grains are flattened, slightly elongated blobs
                            d = math.sqrt((px - qx) ** 2 * 1.0 + (py - qy) ** 2 * 1.15)
                            if d < f1:
                                f2 = f1; f1 = d; bcx = cx; bcy = cy
                            elif d < f2:
                                f2 = d
                    # carbon black in the packing gaps
                    if f2 - f1 < 0.11 * cell:
                        continue
                    # choose grain colour: clump fields + per grain randomness
                    ix = min(w - 1, max(0, int((bcx + 0.5) * cell)))
                    iy = min(h - 1, max(0, int((bcy + 0.5) * cell)))
                    r0 = clump[iy, ix, 0] + 0.9 * (hash3(bcx, bcy, seed + 2) - 0.5)
                    r1 = clump[iy, ix, 1] + 0.9 * (hash3(bcx, bcy, seed + 3) - 0.5)
                    r2 = clump[iy, ix, 2] + 0.9 * (hash3(bcx, bcy, seed + 4) - 0.5)
                    if r0 >= r1 and r0 >= r2:
                        acc0 += 1.0
                    elif r1 >= r2:
                        acc1 += 1.0
                    else:
                        acc2 += 1.0
            n = ss * ss
            out[y, x, 0] = acc0 / n; out[y, x, 1] = acc1 / n; out[y, x, 2] = acc2 / n


def make_plate():
    path = os.path.join(WORK, 'plate.npz')
    if os.path.exists(path):
        d = np.load(path)
        return d['cov'].astype(np.float32) / 255.0, d['blem'].astype(np.float32) / 255.0, d['mott']
    rng = np.random.default_rng(5)
    # each pixel sees dozens of starch grains; what shows is the clumping of
    # same-coloured grains: a fine, locked, three-colour mottle
    def field(s):
        n = rng.standard_normal((H, W, 3)).astype(np.float32)
        if s > 0:
            n = np.stack([ndimage.gaussian_filter(n[..., c], s) for c in range(3)], -1)
        return n / n.std()
    m = 0.75 * field(0.5) + 0.45 * field(1.0) + 0.18 * field(2.4)
    m /= m.std()
    m -= m.mean(-1, keepdims=True)          # colour, not density
    dens = field(0.8)[..., 0] * 0.6 + field(2.0)[..., 0] * 0.4
    frac = np.array([0.31, 0.36, 0.33], np.float32)
    cov = frac * (1 + GRAIN_AMT * m)
    cov *= (0.86 + 0.035 * dens)[..., None]   # carbon-black packing
    cov = np.clip(cov, 0, 1)
    # ---- blemishes: dust (dark), pinholes (bright), hairs and a scratch
    blem = np.zeros((H, W, 2), np.float32)   # [dark alpha, bright alpha]
    dl = Image.new('L', (W * 2, H * 2), 0); dd = ImageDraw.Draw(dl)
    bl = Image.new('L', (W * 2, H * 2), 0); bd = ImageDraw.Draw(bl)
    for i in range(170):
        x = rng.uniform(0, W * 2); y = rng.uniform(0, H * 2)
        r = rng.choice([1.0, 1.4, 2.0, 3.0, 5.0], p=[0.35, 0.3, 0.2, 0.1, 0.05])
        pts = []
        for k in range(9):
            a = 2 * math.pi * k / 9
            rr = r * (0.6 + 0.7 * rng.random())
            pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
        dd.polygon(pts, fill=int(rng.uniform(110, 230)))
    for i in range(30):
        x = rng.uniform(0, W * 2); y = rng.uniform(0, H * 2)
        r = rng.uniform(0.8, 2.2)
        pts = [(x + r * (0.5 + 0.7 * rng.random()) * math.cos(2 * math.pi * k / 7),
                y + r * (0.5 + 0.7 * rng.random()) * math.sin(2 * math.pi * k / 7)) for k in range(7)]
        bd.polygon(pts, fill=int(rng.uniform(60, 170)))
    # two fine hairs
    for i in range(2):
        x = rng.uniform(200, W * 2 - 200); y = rng.uniform(200, H * 2 - 200)
        a = rng.uniform(0, 2 * math.pi)
        pts = []
        for k in range(60):
            a += rng.normal(0, 0.09)
            x += 4 * math.cos(a); y += 4 * math.sin(a)
            pts.append((x, y))
        dd.line(pts[:35], fill=120, width=1)
    # a long faint scratch in the emulsion (bright)
    x = W * 2 * 0.78; y = H * 2 * 0.08
    pts = []
    for k in range(260):
        x += -1.2 + rng.normal(0, 0.15); y += 7.0
        pts.append((x, y))
    bd.line(pts[:60], fill=40, width=1)
    blem[..., 0] = np.asarray(dl.resize((W, H), Image.LANCZOS), np.float32) / 255.0
    blem[..., 1] = np.asarray(bl.resize((W, H), Image.LANCZOS), np.float32) / 255.0
    # ---- large-scale density / colour mottling of the plate
    mott = np.stack([tileable_noise(H // 8, W // 8, [12, 4], [1.0, 0.4], 40 + c) for c in range(3)], -1)
    mott = ndimage.zoom(mott, (8, 8, 1), order=1)[:H, :W]
    np.savez_compressed(path, cov=(cov * 255).round().astype(np.uint8),
                        blem=(blem * 255).round().astype(np.uint8), mott=mott.astype(np.float16))
    return cov, blem, mott.astype(np.float32)


GRAIN_AMT = 0.62
SAT = 2.1
EXPO = 0.80
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
RR = np.sqrt(((XX - W / 2) / (W / 2)) ** 2 * 0.56 + ((YY - H / 2) / (H / 2)) ** 2 * 1.0) / math.sqrt(1.56) * 1.18
RR = RR.astype(np.float32)

# emulsion sensitivity through each filter (rows: orange, green, violet)
SENS = np.array([[0.80, 0.26, 0.02],
                 [0.14, 0.80, 0.14],
                 [0.06, 0.14, 0.86]], np.float32)
# dye colours of the grains as seen in transmitted light (linear)
DYE = np.array([[0.92, 0.30, 0.10],
                [0.20, 0.62, 0.22],
                [0.30, 0.20, 0.82]], np.float32)


def lens(S):
    """Soft, low-contrast uncoated lens: focus falls off toward the edges,
    veiling glare, vignetting."""
    sig = [0.6, 1.4, 2.8, 5.0]
    stack = [np.stack([ndimage.gaussian_filter(S[..., c], s) for c in range(3)], -1) for s in sig]
    # blur radius grows toward the edges
    sr = 0.75 + 4.2 * np.clip(RR - 0.25, 0, None) ** 1.6 / 0.75 ** 1.6
    out = np.zeros_like(S)
    for i in range(len(sig) - 1):
        lo, hi = sig[i], sig[i + 1]
        wgt = np.clip((sr - lo) / (hi - lo), 0, 1)
        m = ((sr >= lo) & ((sr < hi) | (i == len(sig) - 2)))[..., None]
        out = np.where(m, stack[i] * (1 - wgt[..., None]) + stack[i + 1] * wgt[..., None], out)
    glare = np.stack([ndimage.gaussian_filter(out[..., c], 40) for c in range(3)], -1)
    out = 0.93 * out + 0.07 * glare + 0.002
    vig = (1 - 0.38 * RR ** 2.4)
    return out * vig[..., None]


def tone(E):
    """Reversal emulsion: transmission vs exposure (soft toe, gentle shoulder)."""
    E = np.maximum(E, 0) * 1.05
    x = E ** 1.25
    return x / (1 + 0.22 * x) * 1.22


FRAC = np.array([0.31, 0.36, 0.33], np.float32) * 0.86
WHITE = np.array([0.96, 0.93, 0.84], np.float32)
NORM = WHITE / (FRAC @ DYE * (1.0 / (1 + 0.22) * 1.22))


def autochrome(S, plate):
    cov, blem, mott = plate
    lum = S @ np.array([0.3, 0.55, 0.15], np.float32)
    S = lum[..., None] + SAT * (S - lum[..., None])
    S = lens(np.maximum(S, 0)) * EXPO
    E = S @ SENS.T
    tau = tone(E)
    tau = np.clip(tau, 0, 1.05)
    # viewing: each grain passes its own dye colour, scaled by its density
    out = (cov[..., 0:1] * tau[..., 0:1]) * DYE[0] + (cov[..., 1:2] * tau[..., 1:2]) * DYE[1] \
        + (cov[..., 2:3] * tau[..., 2:3]) * DYE[2]
    # plate mottling (density and slight colour unevenness)
    out *= (1 + 0.07 * mott[..., 0:1] + 0.06 * mott)
    # scan: slight optical softness of the grain itself
    out = np.stack([ndimage.gaussian_filter(out[..., c], 0.45) for c in range(3)], -1)
    # normalisation: neutral highlights to a warm cream
    out *= NORM
    # warm, varnish-browned vignette at the plate edges
    ew = np.clip((RR - 0.45) / 0.65, 0, 1)[..., None] ** 1.4
    out = out * (1 - ew * np.array([0.42, 0.55, 0.75], np.float32))
    # blemishes
    out = out * (1 - 0.85 * blem[..., 0:1]) + blem[..., 1:2] * np.array([0.9, 0.85, 0.75], np.float32) * 0.8
    out = np.clip(out, 0, 1)
    return out ** (1 / 2.2)


# ===================================================================== frame
class Scene:
    def __init__(self):
        self.img, self.depth, self.refl, self.wdist = load_static()
        self.fog = Fog()
        self.water = self.wdist > 0
        jj, ii = np.nonzero(self.water)
        self.jj, self.ii = jj, ii
        dy = (HZ - (jj + 0.5)) / F
        dx = (ii + 0.5 - W / 2) / F
        self.Z = CAMH / -dy
        self.X = dx * self.Z
        self.sin_a = (-dy / np.sqrt(dx * dx + dy * dy + 1)).astype(np.float32)
        self.fz = (self.Z * self.Z / (F * CAMH)).astype(np.float32)
        self.fx = (self.Z / F).astype(np.float32)
        ym = 0.5 * CAMH
        sigma = 0.00135 * (0.45 + 1.1 * math.exp(-ym / 30.0))
        self.Tf = np.exp(-self.Z * sigma).astype(np.float32)
        self.skyw = self.img[jj, ii]
        # fill non-water pixels of the reflection map from the nearest water
        inv = ~self.water
        idx = ndimage.distance_transform_edt(inv, return_distances=False, return_indices=True)
        self.refl = self.refl[idx[0], idx[1]]
        # slight softening of the reflected scene (long exposure, tiny ripples)
        self.refl_s = np.stack([ndimage.gaussian_filter(self.refl[..., c], (5.0, 1.5)) for c in range(3)], -1)
        self.plate = make_plate()
        # arch-opening mask (screen space) from the static depth: far pixels
        # inside the berg's silhouette band
        self.far = (self.depth > 600) & (~self.water)

    def frame(self, t):
        img = self.img.copy()
        refl = self.refl_s.copy()
        # --- boat and its reflection (into the reflection map)
        x0, y0, brgb, ba, wl, drips = draw_boat(t)
        # fog veil at boat distance
        Tb = math.exp(-BOAT_Z * 0.00135 * 1.4)
        fogc = np.array([0.80, 0.76, 0.74], np.float32)
        brgb_f = brgb * Tb + fogc * (1 - Tb)
        mrgb = brgb_f[::-1] * 0.85
        ma = ba[::-1]
        wl_i = int(round(wl))
        # mirrored about the waterline row
        my0 = int(round(2 * wl - (y0 + ba.shape[0])))
        composite_layer(refl, mrgb, ma, x0, my0)
        # --- water
        sx, sz, lost = water_slopes(self.X, self.Z, self.fx, self.fz, t)
        # ring ripples under the dripping oar blades
        for k, (dxp, dyp) in enumerate(drips):
            Xd = (dxp - W / 2) * BOAT_Z / F + 0.0
            Zd = BOAT_Z + (0.6 if k == 0 else -0.6)
            r = np.hypot(self.X - Xd, (self.Z - Zd))
            near = r < 4.0
            for m in range(3):
                age = ((t / PERIOD * 3 + m / 3.0 + 0.37 * k) % 1.0) * 0.66
                rad = 0.15 + 2.2 * age
                env = np.exp(-((r[near] - rad) / 0.18) ** 2) * (1 - age / 0.66) * 0.012
                ph = np.sin((r[near] - rad) * 20.0)
                sz[near] += env * ph * ((self.Z[near] - Zd) / (r[near] + 1e-3))
                sx[near] += env * ph * ((self.X[near] - Xd) / (r[near] + 1e-3))
        dyv = -2.0 * F * sz * 0.20
        dxv = 2.0 * F * sx * self.sin_a * 0.6
        # near the boat the reflection stays attached at the waterline
        pxm = F / BOAT_Z
        inb = (self.ii > x0 - 10) & (self.ii < x0 + brgb.shape[1] + 10) & (self.jj >= wl - 2)
        att = np.clip((self.jj[inb] - wl) / (1.6 * pxm), 0, 1)
        dyv[inb] *= att; dxv[inb] *= att
        rows = np.clip(self.jj + dyv, HZ + 1, H - 1)
        cols = np.clip(self.ii + dxv, 0, W - 1)
        rs = np.stack([ndimage.map_coordinates(refl[..., c], [rows, cols], order=1, mode='nearest')
                       for c in range(3)], -1)
        cosi = np.clip(self.sin_a + sz * 1.0, 0.002, 1)
        fr = 0.02 + 0.98 * (1 - cosi) ** 5
        fr = fr[:, None]
        body = np.array([0.022, 0.048, 0.040], np.float32)
        Tf = self.Tf[:, None]
        wc = fr * rs * np.array([0.84, 0.97, 0.90], np.float32) + (1 - fr) * (Tf * body + (1 - Tf) * self.skyw)
        img[self.jj, self.ii] = wc
        # --- fog: low bank over the water, wisps drifting through the arch
        fg = self.fog
        band_y = np.arange(H, dtype=np.float32)
        n1 = fg.loop_field(fg.n1, -26.0, t)          # px / s, drifting left
        n2 = fg.loop_field(fg.n2, -14.0, t)
        # map 480-row noise to the band near the horizon
        y_top = 760
        band = np.zeros((H, W), np.float32)
        rr = slice(y_top, y_top + 480)
        prof = np.clip(1 - np.abs((band_y[rr] - (HZ - 40)) / 330.0), 0, 1) ** 1.6
        wisp = np.clip(0.5 + 0.42 * n1, 0, 1) ** 2.2
        band[rr] = wisp * prof[:, None] * 0.42
        # thicker in the arch opening (far pixels) and right above the water
        lowb = np.clip(1 - np.abs((band_y[rr] - HZ) / 60.0), 0, 1) ** 1.5
        band[rr] += (np.clip(0.5 + 0.5 * n2, 0, 1) ** 1.5) * lowb[:, None] * 0.30
        farb = self.far[rr].astype(np.float32)
        farb = ndimage.gaussian_filter(farb, 3)
        band[rr] += farb * np.clip(0.5 + 0.6 * n2, 0, 1) ** 2 * 0.35
        # the fog is behind the boat
        fogcol = np.array([0.83, 0.79, 0.76], np.float32)
        # nothing of the fog bank lies nearer than the boat
        near = np.clip((wl + 4 - band_y) / 10.0, 0, 1)[:, None]
        a = np.clip(band * near, 0, 0.8)[..., None]
        img = img * (1 - a) + fogcol * a
        # --- boat on top
        composite_layer(img, brgb_f, ba, x0, y0)
        # --- drips from the oar blades and from the arch
        self.draw_drips(img, t, drips)
        # --- birds
        render_birds(img, draw_birds(img, t))
        return img

    def draw_drips(self, img, t, drips):
        # oar drips: short falls into the sea, 3 per loop per blade
        for k, (dx, dy) in enumerate(drips):
            for m in range(3):
                age = ((t / PERIOD * 3 + m / 3.0 + 0.37 * k) % 1.0) * 0.66
                fall = 0.5 * G * age * age * F / BOAT_Z
                y = dy + fall
                wl = HZ + F * CAMH / BOAT_Z
                if y > wl - 1:
                    continue
                y0 = int(y); x0 = int(dx)
                ln = max(1, int(0.033 * G * age * F / BOAT_Z * 0.7))
                img[y0:y0 + ln, x0:x0 + 1] = img[y0:y0 + ln, x0:x0 + 1] * 0.4 + np.array([0.8, 0.82, 0.85]) * 0.6
        # arch drips: thin threads falling from the intrados
        pxm = F / 410.0
        for k, (ax, ay) in enumerate([(400, 790), (432, 775), (455, 805), (372, 835)]):
            for m in range(2):
                age = ((t / PERIOD + m / 2.0 + 0.29 * k) % 1.0) * 2.0
                y = ay + 0.5 * G * age * age * pxm
                if y > HZ + 12:
                    continue
                v = G * age * pxm / 30.0
                ln = int(max(3, v * 1.6))
                y0 = int(y)
                sl = img[y0:y0 + ln, ax:ax + 2]
                img[y0:y0 + ln, ax:ax + 2] = sl * 0.3 + np.array([0.95, 0.96, 0.98]) * 0.7


def save(img8, path):
    Image.fromarray(img8).save(path)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'still'
    sc = Scene()
    if mode == 'still':
        t = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
        t0 = time.time()
        lin = sc.frame(t)
        out = autochrome(lin, sc.plate)
        print('frame', time.time() - t0)
        o8 = (out * 255 + 0.5).astype(np.uint8)
        tag = sys.argv[3] if len(sys.argv) > 3 else 'still'
        save(o8, os.path.join(WORK, f'{tag}.png'))
        # crops at 1:1
        save(o8[700:1300, 240:840], os.path.join(WORK, f'{tag}_crop_arch.png'))
        save(o8[150:750, 0:600], os.path.join(WORK, f'{tag}_crop_top.png'))
        save(o8[1100:1700, 300:900], os.path.join(WORK, f'{tag}_crop_water.png'))
        raw = (np.clip(lin, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
        save(raw, os.path.join(WORK, f'{tag}_scene.png'))
    elif mode == 'clip':
        os.makedirs(OUT, exist_ok=True)
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', f'{W}x{H}', '-r', '30', '-i', '-', '-c:v', 'libx264', '-crf', '18',
               '-preset', 'slow', '-tune', 'grain', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an',
               os.path.join(OUT, 'clip.mp4')]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for i in range(NFR):
            t = i / 30.0
            out = autochrome(sc.frame(t), sc.plate)
            o8 = (out * 255 + 0.5).astype(np.uint8)
            p.stdin.write(o8.tobytes())
            if i in (0, 15, 30, 45, 59):
                save(o8, os.path.join(WORK, f'frame_{i:02d}.png'))
            print(i, round(time.time() - t0, 1), flush=True)
        p.stdin.close(); p.wait()
        print('total', time.time() - t0)


if __name__ == '__main__':
    main()
