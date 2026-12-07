"""05-the-eclipse: composes the ray-marched scene with sky, corona, grass, mist,
then reproduces it as a 1970s four-colour halftone magazine print.

usage:  python3 render.py still [scale] [t]
        python3 render.py frames <start> <stop> [step]
"""
import os, sys, math, time
import numpy as np
from scipy import ndimage
from PIL import Image
from numba import njit
import scene

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
NF = 60


# ------------------------------------------------------------------ helpers
def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise_tex(shape, sigma, seed, wrap=True):
    rng = np.random.default_rng(seed)
    a = rng.standard_normal(shape).astype(np.float32)
    a = ndimage.gaussian_filter(a, sigma, mode='wrap' if wrap else 'reflect')
    a /= a.std() + 1e-9
    return a


def fbm_tex(shape, base_sigma, octaves, seed, gain=0.55):
    out = np.zeros(shape, np.float32)
    amp = 1.0; tot = 0
    for o in range(octaves):
        s = base_sigma / (2 ** o)
        if s < 0.6:
            break
        out += amp * noise_tex(shape, s, seed + o)
        tot += amp
        amp *= gain
    return out / tot


# ------------------------------------------------------------------ static scene
def get_static(scale):
    fn = os.path.join(WORK, f'static_{scale:.3f}.npz')
    if os.path.exists(fn):
        z = np.load(fn)
        return z['L'], z['m'], z['d'], z['w']
    t0 = time.time()
    L, m, d, w = scene.render_static(scale)
    print('static render', time.time() - t0, flush=True)
    np.savez_compressed(fn, L=L.astype(np.float32), m=m.astype(np.int8), d=d.astype(np.float32), w=w.astype(np.float32))
    return L.astype(np.float32), m.astype(np.int8), d.astype(np.float32), w.astype(np.float32)


# ------------------------------------------------------------------ grass blades
@njit(cache=True)
def terrain_vec(x, z):
    out = np.empty(x.shape[0])
    for i in range(x.shape[0]):
        out[i] = scene.terrain(x[i], z[i])
    return out


def make_blades(seed=5):
    """Moor grass as tussocks: fountains of blades from shared bases, plus sparse
    short grass between them."""
    rng = np.random.default_rng(seed)
    xs = []; zs = []; hs = []; angs = []; leans = []; tones = []; drys = []
    # tussock centres, density uniform over the visible ground
    NC = 9000
    cz = np.sqrt(rng.uniform(5.0 ** 2, 33.0 ** 2, NC))
    cx = rng.uniform(-1, 1, NC) * (0.29 * cz + 0.8)
    ok = np.hypot(cx - scene.FX, cz - scene.FZ) > 0.9
    pm = np.array([scene.path_mask(a, b) for a, b in zip(cx, cz)])
    ok &= rng.uniform(0, 1, NC) > pm * 0.9
    cx = cx[ok]; cz = cz[ok]
    for x0, z0 in zip(cx, cz):
        size = rng.uniform(0.6, 1.4)
        nb = int(rng.integers(25, 70) * size)
        rad = rng.uniform(0.05, 0.12) * size
        r = np.sqrt(rng.uniform(0, 1, nb)) * rad
        a = rng.uniform(0, 2 * np.pi, nb)
        bx = x0 + r * np.cos(a); bz = z0 + r * np.sin(a) * 0.8
        outer = r / rad
        # blades fan outward from the tussock centre
        ang = a + rng.normal(0, 0.5, nb)
        lean = np.clip(0.1 + 0.55 * outer + rng.normal(0, 0.12, nb), 0.02, 0.85)
        h = rng.uniform(0.6, 1.0, nb) * 0.42 * size * (1.1 - 0.3 * outer)
        # lit side (light from the left / behind) and self-shadowed core
        lit = 0.5 - 0.5 * np.cos(a) * 0.8
        tone = (0.45 + 0.75 * outer * lit + 0.25 * lit) * rng.uniform(0.75, 1.25, nb)
        xs.append(bx); zs.append(bz); hs.append(h); angs.append(ang); leans.append(lean); tones.append(tone)
        drys.append((rng.uniform(0, 1, nb) < 0.3).astype(np.float64))
    # sparse short grass between tussocks
    N2 = 60000
    z2 = np.sqrt(rng.uniform(5.0 ** 2, 33.0 ** 2, N2))
    x2 = rng.uniform(-1, 1, N2) * (0.29 * z2 + 0.8)
    ok = np.hypot(x2 - scene.FX, z2 - scene.FZ) > 0.8
    x2 = x2[ok]; z2 = z2[ok]; n2 = x2.size
    xs.append(x2); zs.append(z2); hs.append(rng.uniform(0.04, 0.14, n2)); angs.append(rng.uniform(0, 2 * np.pi, n2))
    leans.append(rng.uniform(0.1, 0.6, n2)); tones.append(rng.uniform(0.4, 0.9, n2)); drys.append((rng.uniform(0, 1, n2) < 0.4).astype(np.float64))
    x = np.concatenate(xs); z = np.concatenate(zs)
    n = x.size
    y = terrain_vec(x, z)
    return dict(x=x, y=y, z=z, h=np.concatenate(hs), ang=np.concatenate(angs), lean=np.concatenate(leans),
                curl=rng.uniform(0.3, 1.0, n), w=rng.uniform(0.004, 0.008, n), tone=np.concatenate(tones),
                dry=np.concatenate(drys), ph=rng.uniform(-0.15, 0.15, n))


@njit(cache=True)
def draw_blades(order, P0x, P0y, P1x, P1y, P2x, P2y, wpx, dist, tone, dry, L, D, M, Wm, Lbase):
    H, W = L.shape
    for oi in range(order.shape[0]):
        b = order[oi]
        x0 = P0x[b]; y0 = P0y[b]; x1 = P1x[b]; y1 = P1y[b]; x2 = P2x[b]; y2 = P2y[b]
        w0 = wpx[b]
        ln = math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x1, y2 - y1)
        if ln < 0.6:
            continue
        nseg = int(min(max(ln / 3.0, 2), 40))
        # base lighting from the ground under the blade
        bxi = int(min(max(x0, 0), W - 1)); byi = int(min(max(y0, 0), H - 1))
        lg = Lbase[byi, bxi]
        db = dist[b]
        px = x0; py = y0
        for s in range(1, nseg + 1):
            u = s / nseg
            qx = (1 - u) * (1 - u) * x0 + 2 * (1 - u) * u * x1 + u * u * x2
            qy = (1 - u) * (1 - u) * y0 + 2 * (1 - u) * u * y1 + u * u * y2
            um = (s - 0.5) / nseg
            hw = 0.5 * w0 * (1.0 - um) ** 0.7 + 0.28
            col = lg * tone[b] * (0.15 + 1.9 * um ** 1.3) + dry[b] * 0.06 * um
            xa = min(px, qx) - hw - 1; xb = max(px, qx) + hw + 1
            ya = min(py, qy) - hw - 1; yb = max(py, qy) + hw + 1
            ia = max(int(xa), 0); ib = min(int(xb) + 1, W)
            ja = max(int(ya), 0); jb = min(int(yb) + 1, H)
            dx = qx - px; dy = qy - py
            dd = dx * dx + dy * dy + 1e-9
            for j in range(ja, jb):
                for i in range(ia, ib):
                    if db > D[j, i] * 1.03:
                        continue
                    cx = i + 0.5 - px; cy = j + 0.5 - py
                    tt = (cx * dx + cy * dy) / dd
                    if tt < 0: tt = 0.0
                    elif tt > 1: tt = 1.0
                    ex = cx - tt * dx; ey = cy - tt * dy
                    dist_ = math.sqrt(ex * ex + ey * ey)
                    a = hw - dist_ + 0.5
                    if a <= 0:
                        continue
                    if a > 1: a = 1.0
                    a *= 0.92
                    L[j, i] = L[j, i] * (1 - a) + col * a
                    Wm[j, i] = Wm[j, i] * (1 - a) + (0.2 + 0.6 * dry[b]) * a
                    if a > 0.5:
                        M[j, i] = 1
            px = qx; py = qy


def blades_frame(B, t, scale, L, D, M, Wm, Lbase):
    x, y, z, h = B['x'], B['y'], B['z'], B['h']
    # wind: travelling gust waves, exactly periodic over the loop
    wave = np.sin(2 * np.pi * (t - x / 9.0 - z / 23.0) + B['ph'] * 6) * 0.6 \
        + 0.4 * np.sin(2 * np.pi * (2 * t - x / 4.0 + z / 11.0) + B['ph'] * 9)
    sway = (0.10 + 0.10 * wave) * h
    lx = np.cos(B['ang']) * B['lean'] * h + sway
    lz = np.sin(B['ang']) * B['lean'] * h
    up = h * np.sqrt(np.clip(1 - B['lean'] ** 2 * 0.6, 0.2, 1))
    P0 = np.stack([x, y - 0.02, z], -1)
    P1 = np.stack([x + lx * 0.25, y + up * 0.75, z + lz * 0.25], -1)
    P2 = np.stack([x + lx, y + up * (1 - 0.25 * B['curl'] * B['lean']), z + lz], -1)
    s0x, s0y, d0 = scene.project(P0, scale)
    s1x, s1y, _ = scene.project(P1, scale)
    s2x, s2y, _ = scene.project(P2, scale)
    W_, H_, f, _, _ = scene.camera(scale)
    wpx = B['w'] * f / d0
    order = np.argsort(-d0).astype(np.int64)
    draw_blades(order, s0x, s0y, s1x, s1y, s2x, s2y, wpx, d0, B['tone'], B['dry'], L, D, M, Wm, Lbase)


# ------------------------------------------------------------------ sky
ECL = (540.0, 420.0)
ECL_R = 88.0


def angnoise(n, smooth, seed):
    rng = np.random.default_rng(seed)
    a = rng.standard_normal(n)
    a = ndimage.gaussian_filter1d(a, smooth, mode='wrap')
    return a / (a.std() + 1e-9)


class Sky:
    def __init__(self, W, H, scale):
        self.W, self.H, self.s = W, H, scale
        cx, cy, R = ECL[0] * scale, ECL[1] * scale, ECL_R * scale
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        dx = xx - cx; dy = yy - cy
        self.r = np.sqrt(dx * dx + dy * dy) / R
        self.th = np.arctan2(dy, dx)
        r = np.maximum(self.r, 1.0)
        th = self.th
        tilt = 0.42
        thr = th - tilt
        A = 4096
        idx = lambda a: ((a % (2 * np.pi)) / (2 * np.pi) * A).astype(np.int32) % A
        # fine radial striations: two fields, shimmer blends between them
        s1 = angnoise(A, 2.0, 1); s2 = angnoise(A, 2.5, 2); s3 = angnoise(A, 9.0, 3)
        bend = 0.05 * np.sin(2 * thr) * (r - 1)
        ia = idx(th + bend)
        self.str1 = s1[ia]; self.str2 = s2[ia]
        self.shim_phase = (angnoise(A, 60.0, 4) * 2.0)[idx(th)]
        broad = s3[idx(th + bend * 2)]
        # helmet streamers: broad at the limb, narrowing into long rays
        streams = np.zeros_like(r)
        rng = np.random.default_rng(9)
        specs = [(0.05, 0.55, 1.0, 2.5), (np.pi - 0.1, 0.6, 0.85, 2.8), (0.62, 0.30, 0.45, 1.5),
                 (np.pi - 0.75, 0.32, 0.50, 1.7), (-0.5, 0.26, 0.40, 1.2), (np.pi + 0.55, 0.26, 0.38, 1.3),
                 (2.05, 0.16, 0.18, 0.8), (-2.35, 0.18, 0.20, 0.8)]
        for (c, wdt, amp, ln) in specs:
            c2 = c + tilt + rng.uniform(-0.05, 0.05)
            a = np.angle(np.exp(1j * (th - c2 - 0.05 * (r - 1) * np.sign(np.sin(c) + 1e-3))))
            w = wdt * np.exp(-(r - 1) / 1.1) + 0.045
            streams += amp * np.exp(-(a / w) ** 2) * np.exp(-(r - 1) / ln) * (1 + 0.6 * np.exp(-(r - 1) * 3))
        # polar plumes: brush-like fine rays near the poles
        pol = np.abs(np.sin(thr)) ** 4
        plumes = pol * np.exp(-(r - 1) / 0.55) * 0.35
        base = 0.85 * r ** -4.5 + 0.26 * r ** -2.2
        inner = 0.55 * np.exp(-(r - 1) * 7.0)
        lumpy = 1 + 0.25 * broad
        self.c_base = (base * lumpy + inner) * (r ** -0.5)
        self.c_plume = plumes
        self.c_streams = streams * (r ** -0.6)
        self.disc = self.r < 1.0
        # edge of the moon: sharp, very slightly soft
        self.disc_a = np.clip((self.r - 1.0) * R / 1.2 + 0.5, 0, 1)
        # star field
        rng = np.random.default_rng(21)
        n = int(3600 * scale * scale)
        sx = rng.uniform(0, W, n); sy = rng.uniform(0, H * 0.75, n)
        mag = rng.uniform(0, 1, n)
        b = 0.07 * (1 - mag) ** -1.35
        b = np.clip(b, 0, 4.0)
        self.stars = (sx, sy, b, rng.uniform(0, 1, n), rng.uniform(0, 1, n) < 0.25)
        self.yy = yy
        # sky gradient: deep black with the faint all-round horizon glow of totality
        hz = 1190 * scale
        g = np.exp(-np.clip(hz - yy, 0, None) / (260 * scale))
        self.grad = 0.003 + 0.035 * g + 0.012 * np.exp(-((self.r - 1) / 7.0) ** 2)

    def star_layer(self, t):
        sx, sy, b, ph, tw = self.stars
        f = np.where(tw, 1.0 + 0.45 * np.sin(2 * np.pi * (t + ph)), 1.0)
        acc = np.zeros((self.H, self.W), np.float32)
        ix = np.clip(sx.astype(int), 0, self.W - 1); iy = np.clip(sy.astype(int), 0, self.H - 1)
        np.add.at(acc, (iy, ix), (b * f).astype(np.float32))
        st = ndimage.gaussian_filter(acc, 0.65 * max(self.s, 0.5)) * 3.0
        big = np.where(b > 0.6, b * f, 0).astype(np.float32)
        acc2 = np.zeros_like(acc); np.add.at(acc2, (iy, ix), big)
        st += ndimage.gaussian_filter(acc2, 2.2 * self.s) * 0.9
        return st

    def frame(self, t):
        ph = 2 * np.pi * t
        wgt = 0.5 + 0.5 * np.sin(ph + self.shim_phase)
        striation = self.str1 * wgt + self.str2 * (1 - wgt)
        cor = self.c_base * (0.92 + 0.08 * striation) + self.c_streams * (0.85 + 0.20 * striation) \
            + self.c_plume * (0.5 + 0.8 * np.clip(striation, -1, 2))
        cor *= (1.0 + 0.04 * np.sin(ph + 0.7 * self.th))
        cor = cor * self.disc_a
        sky = self.grad + cor * 0.75 + self.star_layer(t) * smoothstep(1.05, 1.8, self.r)
        sky = np.where(self.disc, 0.0, sky)
        return sky


# ------------------------------------------------------------------ distant ridges + mist
class Far:
    def __init__(self, W, H, scale):
        self.W, self.H, self.s = W, H, scale
        x = np.arange(W)
        hz = 1190 * scale
        f = 2000 * scale
        self.ridges = []
        for k, (D, h0, h1, lum, sd) in enumerate([(2600, 55, 70, 0.11, 3), (1300, 20, 50, 0.075, 7), (700, 6, 22, 0.05, 11)]):
            rng = np.random.default_rng(sd)
            n = np.zeros(W)
            for o in range(5):
                n += rng.uniform(0.5, 1.0) * 0.55 ** o * np.sin(x / W * (2 + 3 * o * 1.7) * np.pi * (0.6 + rng.uniform(0, 0.4)) + rng.uniform(0, 6))
            hm = h0 + (h1 - h0) * (0.5 + 0.35 * n)
            top = hz - hm * f / D - 2.0 * scale
            self.ridges.append((D, top, lum))
        # mist textures (wide, horizontally stretched)
        self.mt = []
        for k in range(3):
            sh = (H // 4 + 1, W // 2 + 1)
            a = np.zeros(sh, np.float32); amp = 1.0
            for o in range(5):
                sg = (6.0 * scale / 2 ** o * 2 + 0.5, 40.0 * scale / 2 ** o * 2 + 0.8)
                a += amp * noise_tex(sh, sg, 100 + k * 10 + o); amp *= 0.55
            a /= a.std()
            a = ndimage.zoom(a, (H / a.shape[0], 2 * W / a.shape[1]), order=1)[:H, :2 * W]
            self.mt.append(a)

    def ridge_layer(self, L, D):
        H, W = L.shape
        yy = np.arange(H)[:, None]
        for (dist, top, lum) in self.ridges:
            inside = (yy >= top[None, :]) & (D > dist)
            # aerial perspective: a little lighter towards the base (valley mist)
            val = lum * (1.0 + 2.2 * smoothstep(0, 60 * self.s, yy - top[None, :]))
            edge = np.clip(yy - top[None, :] + 0.5, 0, 1)
            L[:] = np.where(inside, L * (1 - edge) + val * edge, L)
            D[:] = np.where(inside & (edge > 0.5), dist, D)

    def mist(self, L, D, t):
        H, W = L.shape
        s = self.s
        yy = np.arange(H)[:, None].astype(np.float32)
        sheets = [  # depth, centre y, half-thickness, drift px/loop, strength, lum
            (60.0, 1188, 50, 34, 0.85, 0.38),
            (27.0, 1222, 30, 52, 0.55, 0.40),
            (19.5, 1200, 60, 70, 0.35, 0.40),
        ]
        for k, (dist, cy, th, v, stg, lum) in enumerate(sheets):
            tex = self.mt[k]
            def sample(off):
                o = int(round(off * s)) % (2 * W)
                return np.roll(tex, o, axis=1)[:, :W]
            # seamless drift: cross-fade between two offsets one loop-length apart
            a = (1 - t) * sample(v * t) + t * sample(v * (t - 1))
            prof = np.exp(-((yy - cy * s) / (th * s)) ** 2)
            prof = prof * (1 + 0.3 * a)
            alpha = np.clip(smoothstep(0.0, 1.6, a) * prof * stg, 0, 0.9)
            alpha = alpha * smoothstep(dist - 4.0, dist + 4.0, D)
            L[:] = L * (1 - alpha) + lum * alpha


# ------------------------------------------------------------------ grading
GEN = np.array([  # luminance stop, r, g, b  (target printed colour, sRGB)
    [0.00, 0.014, 0.013, 0.016],
    [0.07, 0.014, 0.026, 0.055],
    [0.14, 0.018, 0.068, 0.140],
    [0.30, 0.030, 0.205, 0.450],
    [0.52, 0.150, 0.470, 0.780],
    [0.72, 0.560, 0.760, 0.930],
    [0.88, 0.900, 0.920, 0.960],
    [1.00, 1.000, 0.975, 0.900]])
ROBE = np.array([
    [0.00, 0.20, 0.04, 0.03],
    [0.25, 0.62, 0.15, 0.04],
    [0.55, 0.90, 0.38, 0.06],
    [0.80, 1.00, 0.62, 0.20],
    [1.00, 1.00, 0.88, 0.62]])


def palette(v, P):
    return np.stack([np.interp(v, P[:, 0], P[:, c]) for c in (1, 2, 3)], -1)


def tone(L, exposure=1.0):
    x = np.maximum(L * exposure, 0)
    v = x / (x + 0.42) * 1.42  # soft shoulder
    v = np.clip(v, 0, 1)
    # crushed toe
    v = np.clip((v - 0.035) / 0.965, 0, 1)
    v = v ** 1.12
    return v


# ------------------------------------------------------------------ print simulation
PAPER = np.array([0.945, 0.915, 0.845])
INKS = {  # solid ink on paper, sRGB
    'c': np.array([0.00, 0.56, 0.86]),
    'm': np.array([0.86, 0.08, 0.45]),
    'y': np.array([0.99, 0.87, 0.04]),
    'k': np.array([0.10, 0.09, 0.09]),
}


def s2l(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def l2s(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def trans(name):
    return np.clip(s2l(INKS[name]) / s2l(PAPER), 0, 1)


def gcr_k(lum):
    return np.clip(smoothstep(0.24, 0.02, lum) ** 1.5, 0, 1)


def build_lut(n=25):
    fn = os.path.join(WORK, f'seplut_{n}.npy')
    if os.path.exists(fn):
        return np.load(fn)
    g = np.linspace(0, 1, n)
    R, G, B = np.meshgrid(g, g, g, indexing='ij')
    tgt = np.stack([R, G, B], -1).reshape(-1, 3)
    lum = tgt @ np.array([0.30, 0.59, 0.11])
    k = gcr_k(lum)
    Tc, Tm, Ty, Tk = trans('c'), trans('m'), trans('y'), trans('k')
    P = s2l(PAPER)
    def fwd(c, m, y):
        r = P * (1 - c[:, None] * (1 - Tc)) * (1 - m[:, None] * (1 - Tm)) * (1 - y[:, None] * (1 - Ty)) * (1 - k[:, None] * (1 - Tk))
        return l2s(r)
    tg = np.clip(tgt, 0, 1)
    c = np.clip(1 - tgt[:, 0], 0, 1); m = np.clip(1 - tgt[:, 1], 0, 1); y = np.clip(1 - tgt[:, 2], 0, 1)
    def loss(c, m, y):
        return ((fwd(c, m, y) - tg) ** 2).sum(1) + 0.0001 * (c + y) + 0.0012 * m
    lr = 0.6
    eps = 1e-3
    for it in range(1500):
        l0 = loss(c, m, y)
        gc = (loss(c + eps, m, y) - l0) / eps
        gm = (loss(c, m + eps, y) - l0) / eps
        gy = (loss(c, m, y + eps) - l0) / eps
        c = np.clip(c - lr * gc, 0, 1); m = np.clip(m - lr * gm, 0, 1); y = np.clip(y - lr * gy, 0, 1)
    lut = np.stack([c, m, y, k], -1).reshape(n, n, n, 4).astype(np.float32)
    np.save(fn, lut)
    return lut


def separate(rgb, lut):
    n = lut.shape[0]
    coords = np.clip(rgb, 0, 1).reshape(-1, 3).T * (n - 1)
    out = np.empty(rgb.shape[:2] + (4,), np.float32)
    for ch in range(4):
        out[..., ch] = ndimage.map_coordinates(lut[..., ch], coords, order=1, mode='nearest').reshape(rgb.shape[:2])
    return out


class Press:
    """Locked-to-page halftone screens, paper and wear."""
    def __init__(self, W, H, scale):
        self.W, self.H, self.s = W, H, scale
        fn = os.path.join(WORK, f'press_{W}x{H}.npz')
        cell = 4.8 * scale
        angles = {'c': 15, 'm': 75, 'y': 0, 'k': 45}
        if os.path.exists(fn):
            z = np.load(fn)
            self.spot = {k: z['spot_' + k] for k in 'cmyk'}
            self.paper = z['paper']; self.wear = z['wear']; self.dens = {k: z['dens_' + k] for k in 'cmyk'}
        else:
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            self.spot = {}; self.dens = {}
            rag = {k: noise_tex((H, W), 0.7 * max(scale, 0.5), 300 + i) for i, k in enumerate('cmyk')}
            for i, (k, a) in enumerate(angles.items()):
                th = math.radians(a)
                u = (xx * math.cos(th) + yy * math.sin(th)) / cell
                v = (-xx * math.sin(th) + yy * math.cos(th)) / cell
                fu = u - np.floor(u) - 0.5; fv = v - np.floor(v) - 0.5
                sp = 1.0 - 2.0 * (fu * fu + fv * fv)
                self.spot[k] = (sp + 0.05 * rag[k]).astype(np.float32)
                self.dens[k] = (1.0 + 0.025 * fbm_tex((H, W), 40 * scale + 1, 4, 400 + i)
                                + 0.03 * noise_tex((H, W), 1.2, 450 + i)).astype(np.float32)
            # paper: fibres, slight yellowing and darkening toward edges
            fib = noise_tex((H, W), (0.6, 3.0), 501) * 0.5 + noise_tex((H, W), 1.0, 502) * 0.5
            blot = fbm_tex((H, W), 120 * scale + 1, 4, 503)
            ex = np.minimum(xx, W - 1 - xx) / W; ey = np.minimum(yy, H - 1 - yy) / H
            edge = np.exp(-np.minimum(ex, ey) * 30)
            paper = np.ones((H, W, 3), np.float32) * PAPER
            paper *= (1 + 0.018 * fib)[..., None]
            paper *= (1 + 0.012 * blot)[..., None]
            paper *= (1 - 0.06 * edge)[..., None] * np.array([1.0, 0.99, 0.95])
            self.paper = paper.astype(np.float32)
            # wear: scuffs and hairline scratches where ink rubbed off
            wear = np.zeros((H, W), np.float32)
            rng = np.random.default_rng(77)
            for i in range(0):
                x0 = rng.uniform(0, W); y0 = rng.uniform(0, H)
                ang = rng.uniform(-0.6, 0.6) + (np.pi / 2 if rng.uniform() < 0.3 else 0)
                ln = rng.uniform(30, 140) * scale
                tt = np.linspace(0, 1, int(ln) + 2)
                px = x0 + np.cos(ang) * ln * tt + 6 * scale * np.sin(tt * 3 + i)
                py = y0 + np.sin(ang) * ln * tt
                ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
                wear[py[ok].astype(int), px[ok].astype(int)] = rng.uniform(0.15, 0.3)
            wear = ndimage.gaussian_filter(wear, 0.5) * 1.5
            sc = fbm_tex((H, W), 30 * scale + 1, 4, 601)
            wear += np.clip(sc - 2.1, 0, None) * 0.6
            specks = (np.random.default_rng(78).uniform(0, 1, (H, W)) < 0.00006).astype(np.float32)
            wear = np.clip(wear, 0, 0.8) - ndimage.gaussian_filter(specks, 0.7) * 6
            self.wear = wear.astype(np.float32)
            np.savez(fn, paper=self.paper, wear=self.wear,
                     **{'spot_' + k: self.spot[k] for k in 'cmyk'}, **{'dens_' + k: self.dens[k] for k in 'cmyk'})
        # calibrate coverage->threshold for the dot shape
        g = np.linspace(0, 1, 400, endpoint=False) + 0.5 / 400
        U, V = np.meshgrid(g, g)
        sp = np.sort((1.0 - 2.0 * ((U - 0.5) ** 2 + (V - 0.5) ** 2)).ravel())
        cov = np.linspace(0, 1, 257)
        self.cal_cov = cov
        self.cal_thr = np.interp(1 - cov, np.linspace(0, 1, sp.size), sp)
        self.aa = (2.0 / (4.8 * scale)) * 0.45
        self.offsets = {'c': (0, 0), 'm': (1, 1), 'y': (-2, 1), 'k': (0, 0)}

    def print(self, sep):
        out = self.paper.copy()
        wear = np.clip(self.wear, 0, 1)
        for i, k in enumerate('cmyk'):
            v = sep[..., i]
            dy, dx = self.offsets[k]
            dy = int(round(dy * self.s)); dx = int(round(dx * self.s))
            if dx or dy:
                v = np.roll(v, (dy, dx), (0, 1))
            v = v + 0.10 * v * (1 - v)       # dot gain
            thr = np.interp(v, self.cal_cov, self.cal_thr)
            cov = np.clip((self.spot[k] - thr) / self.aa + 0.5, 0, 1)
            cov = np.where(v > 0.95, 1.0, cov)
            cov = np.where(v < 0.004, 0.0, cov)
            cov = cov * (1 - wear) * self.dens[k]
            T = s2l(INKS[k]) / s2l(PAPER)
            out *= (1 - np.clip(cov, 0, 1)[..., None] * (1 - T)[None, None, :])
        # dark specks of dust (negative wear)
        out *= (1 + np.clip(self.wear, -1, 0) * 0.8)[..., None]
        return out


# ------------------------------------------------------------------ frame
class Renderer:
    def __init__(self, scale=1.0):
        self.scale = scale
        self.W, self.H, *_ = scene.camera(scale)
        self.L0, self.m0, self.d0, self.w0 = get_static(scale)
        self.sky = Sky(self.W, self.H, scale)
        self.far = Far(self.W, self.H, scale)
        self.blades = make_blades()
        self.press = Press(self.W, self.H, scale)
        self.lut = build_lut()
        self.grain = (noise_tex((self.H, self.W), 0.8 * max(scale, 0.5), 900) * 0.6 +
                      noise_tex((self.H, self.W), 2.0 * scale + 0.3, 901) * 0.4).astype(np.float32)
        self.figbox = None

    def compose(self, t):
        s = self.scale
        L = self.L0.copy(); M = self.m0.copy(); D = self.d0.copy(); Wm = self.w0.copy()
        sl, Lf, mf, df, wf = scene.render_figure(t, s)
        sel = mf > 0
        for A, B in ((L, Lf), (M, mf), (D, df), (Wm, wf)):
            A[sl] = np.where(sel, B, A[sl])
        # sky + far land behind everything
        skyv = self.sky.frame(t)
        skym = M == 0
        L = np.where(skym, skyv, L)
        self.far.ridge_layer(L, D)
        Lbase = L.copy()
        blade_mask = np.zeros_like(L)
        self.blade_pre = L.copy()
        blades_frame(self.blades, t, s, L, D, M, Wm, Lbase)
        self.far.mist(L, D, t)
        # depth of field (focus on the ring)
        f = 2000 * s
        coc = 0.022 * f * np.abs(1.0 / np.maximum(D, 0.5) - 1.0 / 24.0)
        coc = np.where(D > 24, np.minimum(coc, 0.5 * s), coc)
        levels = [0.0, 1.0, 2.2, 4.5, 7.5]
        stack = [L] + [ndimage.gaussian_filter(L, sg * s) for sg in levels[1:]]
        cs = np.clip(coc / s, 0, levels[-1])
        out = np.zeros_like(L)
        for i in range(len(levels) - 1):
            a, b = levels[i], levels[i + 1]
            wgt = np.clip((cs - a) / (b - a), 0, 1)
            inr = (cs >= a) & (cs <= b)
            out = np.where(inr, stack[i] * (1 - wgt) + stack[i + 1] * wgt, out)
        L = out
        # natural fall-off toward the bottom of the frame (draws the eye up)
        yy = np.arange(self.H)[:, None] / self.H
        L = L * (1 - 0.45 * smoothstep(0.72, 1.0, yy))
        # halation / bloom from the corona and bright mist
        hi = np.clip(L - 0.6, 0, None)
        L = L + ndimage.gaussian_filter(hi, 5 * s) * 0.35 + ndimage.gaussian_filter(hi, 22 * s) * 0.25
        return L, M, Wm

    def grade(self, L, M, Wm):
        v = tone(L, 1.0)
        v = np.clip(v * (1 + 0.035 * self.grain) + 0.012 * self.grain, 0, 1)
        rgb = palette(v, GEN)
        warm = np.clip(Wm, 0, 1)[..., None] * (M[..., None] > 0)
        rgb = rgb * (1 - 0.10 * warm) + 0.10 * warm * rgb * np.array([1.10, 1.02, 0.80])
        robe = (M == 3)
        if robe.any():
            # soften the mask edge a touch
            ra = ndimage.gaussian_filter(robe.astype(np.float32), 0.6 * self.scale)
            rrgb = palette(np.clip(v * 1.05, 0, 1), ROBE)
            rgb = rgb * (1 - ra[..., None]) + rrgb * ra[..., None]
        return np.clip(rgb, 0, 1)

    def frame(self, t, cont=False):
        L, M, Wm = self.compose(t)
        rgb = self.grade(L, M, Wm)
        if cont:
            return rgb
        sep = separate(rgb, self.lut)
        out = self.press.print(sep)
        return l2s(np.clip(out, 0, 1))


def save(arr, fn):
    Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8)).save(fn)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        scale = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
        t = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
        t0 = time.time()
        R = Renderer(scale)
        print('init', time.time() - t0, flush=True)
        t1 = time.time()
        img = R.frame(t)
        print('frame', time.time() - t1, flush=True)
        save(img, os.path.join(WORK, f'still_{scale:.2f}.png'))
        save(R.frame(t, cont=True), os.path.join(WORK, f'cont_{scale:.2f}.png'))
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        step = int(sys.argv[4]) if len(sys.argv) > 4 else 1
        R = Renderer(1.0)
        os.makedirs(os.path.join(WORK, 'frames'), exist_ok=True)
        for i in range(a, b, step):
            t0 = time.time()
            img = R.frame(i / NF)
            save(img, os.path.join(WORK, 'frames', f'f{i:03d}.png'))
            print('frame', i, time.time() - t0, flush=True)
