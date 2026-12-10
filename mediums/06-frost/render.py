"""Optical renderer + timeline for the frost piece.

usage:  python render.py still F out.png      (one frame)
        python render.py video                (150 frames -> out/clip.mp4)
"""
import numpy as np, numba as nb, math, os, sys, time, subprocess
from scipy import ndimage as ndi
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from raster import raster
from sim import fbm

W, H = 1080, 1920
NF = 150
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
OUT = os.path.join(HERE, 'out')

SUN = (487.0, 728.0)
HORIZON = 1095.0
CLEAR_C = (500.0, 1060.0); CLEAR_R = (405.0, 585.0)
BREATH_C = (488.0, 1080.0)

# timeline (frames)
F_REGROW = 136       # regrowth starts (g = 0)
GROW_LEN = 88        # frames of growth (wraps through 0)
F_BREATH = 90        # breath fog appears
F_MELT = 95          # first frost melts


def gauss(a, s):
    if s <= 0:
        return a
    if s > 6:
        f = 4 if s > 20 else 2
        small = a[::f, ::f] if a.ndim == 2 else a[::f, ::f, :]
        sig = (s / f, s / f) if a.ndim == 2 else (s / f, s / f, 0)
        b = ndi.gaussian_filter(small, sig, mode='nearest')
        z = (f, f) if a.ndim == 2 else (f, f, 1)
        out = ndi.zoom(b, z, order=1)
        return out[:a.shape[0], :a.shape[1]]
    sig = s if a.ndim == 2 else (s, s, 0)
    return ndi.gaussian_filter(a, sig, mode='nearest')


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def sstep(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ background
def make_background():
    """Defocused dawn landscape behind the glass.  Returns (base, sun) layers."""
    h, w = H // 2, W // 2
    Y, X = np.mgrid[0:h, 0:w].astype(np.float32) * 2
    t = Y / HORIZON
    stops = [(0.0, (0.020, 0.028, 0.075)), (0.30, (0.040, 0.055, 0.13)), (0.58, (0.10, 0.10, 0.20)),
             (0.80, (0.32, 0.20, 0.21)), (0.94, (0.85, 0.45, 0.27)), (1.0, (1.15, 0.64, 0.36))]
    sky = np.zeros((h, w, 3), np.float32)
    for c in range(3):
        sky[..., c] = np.interp(t, [s[0] for s in stops], [s[1][c] for s in stops])
    cl = fbm((h, w), 40, 4, seed=21)
    band = np.clip(cl * 1.3 + 0.1, 0, 1) * smoothstep(0.25, 0.75, t) * (1 - smoothstep(0.9, 1.0, t))
    sky *= (1 + 0.3 * band[..., None] * np.array([1.0, 0.85, 0.75], np.float32))
    rng = np.random.default_rng(3)
    xs = np.arange(w) * 2.0
    img = sky.copy()
    for layer, (base, hmax, col, dens) in enumerate([(HORIZON + 4, 80, (0.10, 0.06, 0.09), 0.08),
                                                     (HORIZON + 30, 150, (0.014, 0.014, 0.026), 0.06)]):
        prof = np.full(w, base, np.float32) - 8
        x = 0.0
        while x < W:
            hh = rng.uniform(0.3, 1.0) * hmax
            ww = hh * rng.uniform(0.22, 0.32)
            tri = base - hh * np.clip(1 - np.abs(xs - x) / ww, 0, 1)
            prof = np.minimum(prof, tri)
            x += rng.exponential(1 / dens)
        m = (Y > prof[None, :]) & (Y < HORIZON + 60 + 40 * layer)
        img = np.where(m[..., None], np.array(col, np.float32), img)
    s = np.clip((Y - HORIZON) / (H - HORIZON), 0, 1)
    snow_top = np.array([0.13, 0.10, 0.14], np.float32)
    snow_bot = np.array([0.03, 0.04, 0.08], np.float32)
    snow = snow_top[None, None] * (1 - s[..., None] ** 0.6) + snow_bot[None, None] * s[..., None] ** 0.6
    drift = fbm((h, w), 50, 3, seed=31)
    snow *= (1 + 0.12 * drift[..., None])
    ground = Y > HORIZON + 100
    img = np.where(ground[..., None], snow, img)
    # sun layer: disc, glow, its light on the treeline rim and a sheen on the snow
    d = np.hypot(X - SUN[0], Y - SUN[1])
    glow = 14.0 * smoothstep(24, 18, d) + 1.5 * np.exp(-d / 40.0) + 0.30 * np.exp(-d / 150.0) + 0.05 * np.exp(-d / 450.0)
    sun = glow[..., None] * np.array([1.0, 0.80, 0.56], np.float32)
    sun = np.where(ground[..., None], 0, sun)
    refl = np.exp(-((X - SUN[0]) / 70.0) ** 2) * np.exp(-(Y - HORIZON - 100) / 200.0) * ground
    sun += (0.25 * refl)[..., None] * np.array([1.0, 0.7, 0.45], np.float32)
    out = []
    for im in (img, sun):
        b = ndi.gaussian_filter(im, (10, 10, 0))   # 20 px at full res: defocus
        b = ndi.zoom(b, (2, 2, 1), order=1)
        out.append(b.astype(np.float32))
    return out


# ------------------------------------------------------------------ data prep
@nb.njit(cache=True)
def compute_r(dyn, par, t, root, root_delay):
    n = t.shape[0]
    entry = np.zeros(n, np.float32); r = np.zeros(n, np.float32)
    for k in range(n):
        if not dyn[k]:
            continue
        p = par[k]
        if p >= 0 and dyn[p]:
            entry[k] = entry[p]
        elif p >= 0:
            entry[k] = t[k]
        else:
            entry[k] = t[k] - root_delay[root[k]]
        r[k] = t[k] - entry[k]
    return r


class Scene:
    def __init__(self):
        D = np.load(os.path.join(WORK, 'sim.npz'))
        self.x0, self.y0, self.x1, self.y1 = D['x0'], D['y0'], D['x1'], D['y1']
        n = len(self.x0)
        w = D['w'].astype(np.float32)
        lev = D['lev']
        blen = D['blen']
        remaining = blen[D['br']] - D['len']
        taper = np.where(lev <= 1, np.clip(0.3 + remaining / 30.0, 0.3, 1.0),
                         np.clip(0.45 + remaining / 5.0, 0.45, 1.0))
        self.w = (w * taper).astype(np.float32)
        rng = np.random.default_rng(9)
        bf = rng.random(len(blen)).astype(np.float32)
        self.fid = bf[D['br']]
        self.lev = lev
        # clearing (dynamic region)
        Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
        cn = fbm((H, W), 90, 3, seed=41)
        e = np.hypot((X - CLEAR_C[0]) / CLEAR_R[0], (Y - CLEAR_C[1]) / CLEAR_R[1]) + 0.12 * cn
        self.clear = e
        mx = ((self.x0 + self.x1) * 0.5).astype(int).clip(0, W - 1)
        my = ((self.y0 + self.y1) * 0.5).astype(int).clip(0, H - 1)
        self.dyn = e[my, mx] < 1.0
        self.r = compute_r(self.dyn, D['par'], D['t'], D['root'], D['root_delay'])
        self.gmax = float(self.r[self.dyn].max()) + 25
        # melt timing: from breath centre outward, thin first
        bd = np.hypot((mx - BREATH_C[0]) / CLEAR_R[0], (my - BREATH_C[1]) / CLEAR_R[1]) + 0.1 * cn[my, mx]
        self.melt0 = (F_MELT + 14 * np.clip(bd, 0, 1.15) + rng.uniform(0, 2, n)).astype(np.float32)
        self.meltdur = (3 + 10 * np.clip(self.w / 3.4, 0, 1) ** 1.2 + rng.uniform(0, 1.5, n)).astype(np.float32)
        print('segments', n, 'dynamic', int(self.dyn.sum()), 'gmax', self.gmax)

        # per-crystal thickness: some colonies thick and glassy, some thin
        rs = rng.uniform(0.7, 1.35, int(D['root'].max()) + 1).astype(np.float32)
        self.hs = rs[D['root']] * np.where(lev == 0, 1.15, 1.0).astype(np.float32)
        # static frost (never changes)
        self.Ts = np.zeros((H, W), np.float32); self.Fs = np.zeros((H, W), np.float32)
        st = (~self.dyn).astype(np.float32)
        raster(self.Ts, self.Fs, self.x0, self.y0, self.x1, self.y1, self.w, self.fid, st, self.hs)
        di = np.nonzero(self.dyn)[0]
        self.di = di
        self.dx0, self.dy0, self.dx1, self.dy1 = self.x0[di], self.y0[di], self.x1[di], self.y1[di]
        self.dw, self.dfid, self.dr = self.w[di], self.fid[di], self.r[di]
        self.dm0, self.dmd = self.melt0[di], self.meltdur[di]
        self.dhs = self.hs[di]
        # full frost (for density masks)
        Tf = self.Ts.copy(); Ff = self.Fs.copy()
        raster(Tf, Ff, self.dx0, self.dy0, self.dx1, self.dy1, self.dw, self.dfid,
               np.ones(len(di), np.float32), self.dhs)
        self.Tfull = Tf
        # backgrounds
        self.bg0, self.bgsun = make_background()
        sd = D['stag_sdf'].astype(np.float32)
        Yg, Xg = np.mgrid[0:H, 0:W].astype(np.float32)
        eye = smoothstep(7.5, 5.0, np.hypot(Xg - 352, Yg - 966))
        self.stag_mask = (smoothstep(3.0, -3.0, sd) * (1 - eye)).astype(np.float32)
        # fixed textures
        r3 = np.random.default_rng(13)
        self.grain_hoar = ndi.gaussian_filter((r3.random((H, W)) > 0.82).astype(np.float32), 0.55)
        self.n_fog = fbm((H, W), 120, 4, seed=51)
        self.n_fog2 = fbm((H, W), 25, 3, seed=52)
        nb_ = fbm((H, W), 9, 2, seed=53)
        self.n_bead = ((nb_ - nb_.min()) / (nb_.max() - nb_.min())).astype(np.float32)
        self.n_edge = fbm((H, W), 40, 3, seed=54)
        # condensation droplets (micro)
        drops = np.zeros((H, W), np.float32)
        nd = 90000
        px = r3.integers(0, W, nd); py = r3.integers(0, H, nd)
        drops[py, px] = r3.uniform(0.3, 1.0, nd)
        self.drops = ndi.gaussian_filter(drops, 0.9) * 6
        self.Y, self.X = Y, X
        # granular hoar film: thick along the bottom of the pane and in the top corners
        nf = fbm((H, W), 70, 4, seed=61)
        bot = smoothstep(1760, 1915, Y + 60 * nf)
        crn = smoothstep(260, 40, np.minimum(np.hypot(X, Y), np.hypot(X - W, Y)) + 80 * nf)
        topb = smoothstep(70, 0, Y + 30 * nf)
        self.film_mask = np.clip(bot + crn + 0.7 * topb, 0, 1).astype(np.float32)
        g2 = ndi.gaussian_filter((r3.random((H, W)) > 0.7).astype(np.float32), 0.7)
        g3 = ndi.gaussian_filter((r3.random((H, W)) > 0.93).astype(np.float32), 1.6)
        self.grain2 = (0.6 * g2 + 1.2 * g3).astype(np.float32)
        # dust and smudges on the glass
        dust = np.zeros((H, W), np.float32)
        nd2 = 420
        dust[r3.integers(0, H, nd2), r3.integers(0, W, nd2)] = r3.uniform(0.3, 1.0, nd2) ** 2
        self.dust = ndi.gaussian_filter(dust, 0.6) * 3
        self.wave_x = (3.0 * fbm((H, W), 260, 2, seed=81) * np.ones((1, 1), np.float32)).astype(np.float32)
        self.wave_y = (1.5 * fbm((H, W), 300, 2, seed=82)).astype(np.float32)
        self.focus_w = np.clip(np.abs(Y - 1050) / 900.0, 0, 1) ** 1.5
        self.smudge = np.clip(fbm((H, W), 220, 3, seed=71) * 1.5, -1, 1).astype(np.float32)
        # glitter candidates: on thick-ish segments
        cand = np.nonzero(self.w > 0.9)[0]
        cand = rng.choice(cand, size=min(9000, len(cand)), replace=False)
        self.gl_idx = cand
        self.gl_x = ((self.x0[cand] + self.x1[cand]) * 0.5).astype(np.float32)
        self.gl_y = ((self.y0[cand] + self.y1[cand]) * 0.5).astype(np.float32)
        self.gl_k = rng.integers(1, 4, len(cand)).astype(np.float32)
        self.gl_ph = rng.uniform(0, 2 * np.pi, len(cand)).astype(np.float32)
        self.gl_a = (rng.random(len(cand)) ** 3).astype(np.float32)
        hue = rng.uniform(0, 1, len(cand))
        self.gl_col = np.stack([1 + 0.25 * np.cos(2 * np.pi * (hue + s)) for s in (0, 1 / 3, 2 / 3)], 1).astype(np.float32)
        # dynamic index map for glitter visibility
        self.dpos = np.full(n, -1, np.int64); self.dpos[di] = np.arange(len(di))

    # -------------------------------------------------------------- timeline
    def seg_scale(self, f):
        """per dynamic segment: width scale (0 = absent) and melt progress"""
        u = (f - F_REGROW) % NF
        n = len(self.dr)
        melt = np.zeros(n, np.float32)
        if F_BREATH <= f < F_REGROW:
            # fully grown, melting
            prog = np.clip((f - self.dm0) / self.dmd, 0, 1)
            sc = (1 - prog) ** 0.7
            melt = prog
        else:
            x = min(u / GROW_LEN, 1.0)
            g = self.gmax * x if x < 1 else self.gmax + 100     # steady growth fronts
            age = g - self.dr
            sc = np.where(age > 0, np.clip(0.35 + age / 45.0, 0, 1), 0.0).astype(np.float32)
        return sc.astype(np.float32), melt

    def presence(self, f):
        if F_BREATH <= f < F_REGROW:
            return 1 - sstep(F_MELT + 2, F_MELT + 22, f)
        u = (f - F_REGROW) % NF
        return sstep(0.25, 0.85, u / GROW_LEN)

    def breath_fog(self, f):
        if f < F_BREATH - 1 or f > 146:
            return None
        d = np.hypot((self.X - BREATH_C[0]) / 1.0, (self.Y - BREATH_C[1]) / 1.12)
        grow = sstep(F_BREATH - 1, F_BREATH + 7, f)
        R_in = 120 + 450 * grow
        # evaporation: radius shrinks, edges first
        ev = sstep(F_MELT + 8, 142, f)
        R = R_in * (1 - ev) ** 0.8
        edge = R + 45 * self.n_edge + 8 * self.n_fog2
        F = smoothstep(edge + 30, edge - 40, d)
        dens = (0.88 + 0.1 * self.n_fog) * (1 - 0.4 * ev)
        return np.clip(F * dens, 0, 1).astype(np.float32)

    # -------------------------------------------------------------- render
    def render(self, f, return_parts=False):
        t0 = time.time()
        sc, melt = self.seg_scale(f)
        T = self.Ts.copy(); FI = self.Fs.copy()
        raster(T, FI, self.dx0, self.dy0, self.dx1, self.dy1, self.dw, self.dfid, sc, self.dhs)
        # melt water (beads along melted crystals)
        Wt = None
        if F_MELT <= f < 148:
            wsc = np.clip(melt, 0, 1) * (1 - sstep(108, 146, f))
            if wsc.max() > 0.01:
                Wr = np.zeros((H, W), np.float32); dummy = np.zeros((H, W), np.float32)
                raster(Wr, dummy, self.dx0, self.dy0, self.dx1, self.dy1, self.dw * 1.6, self.dfid,
                       wsc.astype(np.float32), np.ones(len(sc), np.float32))
                Wb = gauss(Wr, 3.0)
                Wt = gauss(smoothstep(0.3, 0.75, Wb * (0.2 + 1.6 * self.n_bead ** 1.5)), 1.3) * 3.0
        # density & thin ice
        dens = gauss((T > 0.05).astype(np.float32), 9)
        film = 0.22 * gauss(T, 2.5) + 0.15 * smoothstep(0.15, 0.5, dens) * self.grain_hoar \
            + self.film_mask * (0.15 + 0.55 * self.grain2) * (0.5 + 0.5 * dens) \
            + self.stag_mask * (0.22 + 0.35 * self.grain2) * smoothstep(0.2, 0.55, dens)
        Ttot = T + film
        Tsm = gauss(Ttot, 0.9)
        gy, gx = np.gradient(Tsm)
        if Wt is not None:
            wy, wx = np.gradient(Wt)
        else:
            wx = wy = 0.0
        # background with the outside stag fading with the frost stag
        p = self.presence(f)
        sunk = 0.3 + 0.7 * p
        bg = self.bg0 + self.bgsun * sunk
        # refraction
        kr = 4.5
        ox = -kr * gx + 14.0 * wx + self.wave_x; oy = -kr * gy + 14.0 * wy + self.wave_y
        coords_y = np.clip(self.Y + oy, 0, H - 1); coords_x = np.clip(self.X + ox, 0, W - 1)
        refr = np.empty_like(bg)
        for c in range(3):
            refr[..., c] = ndi.map_coordinates(bg[..., c], [coords_y, coords_x], order=1, mode='nearest')
        bg_diff = gauss(bg, 45)
        # fog: ambient condensation + breath
        halo = smoothstep(0.02, 0.18, dens)   # depletion zone near frost
        F0 = np.clip(0.55 * smoothstep(-0.2, 0.5, self.n_fog + 0.4 * self.smudge) * (0.6 + 0.4 * smoothstep(1500, 1700, self.Y)), 0, 1)
        F0 = F0 * (1 - halo) * 0.18
        Fb = self.breath_fog(f)
        Ft = F0 if Fb is None else np.clip(F0 + Fb, 0, 1)
        fogcol = gauss(refr, 16) * 0.55 + bg_diff * 0.55 + np.array([0.10, 0.105, 0.125], np.float32)
        dropt = self.drops * (0.7 + 0.3 * self.n_fog2)
        fogcol = fogcol * (1 + 0.25 * (dropt[..., None] - 0.5))
        trans = refr * (1 - Ft[..., None]) + fogcol * Ft[..., None]
        # ice optics
        s = (1 - np.exp(-1.35 * Ttot)) * (1 - 0.5 * smoothstep(1.6, 3.6, Tsm))
        gm = np.hypot(gx, gy)
        lx = SUN[0] - self.X; ly = SUN[1] - self.Y
        ln = np.hypot(lx, ly) + 300.0
        shade = 0.85 + 0.45 * (-(gx * lx + gy * ly) / ln) / (1 + gm) + 0.55 * np.clip(gm, 0, 1.2)
        shade = np.clip(shade, 0.4, 2.0)
        facet = 0.62 + 0.95 * FI ** 3
        lum_back = bg_diff * 1.05
        sun_d = np.hypot(self.X - SUN[0], self.Y - SUN[1])
        forward = (sunk * 1.1 * np.exp(-sun_d / 330.0) + 0.12)[..., None] * np.array([1.0, 0.78, 0.55], np.float32)
        room = np.array([0.27, 0.285, 0.33], np.float32)
        frost = (lum_back * 0.8 + forward + room) * (shade * facet)[..., None] * np.array([0.93, 0.98, 1.06], np.float32)
        transd = trans * np.exp(-0.6 * gm)[..., None]
        col = transd * (1 - s[..., None]) + frost * s[..., None]
        col += (self.dust * (1 - s))[..., None] * (bg_diff * 0.6 + 0.03)
        # water beads: lens refraction already in trans; add rim darkening and highlight
        if Wt is not None:
            wm = np.clip(Wt / 3.0, 0, 1)
            wg = np.hypot(wx, wy)
            col = col * (1 - 0.45 * np.clip(wg * 2.5, 0, 1) ** 1.5)[..., None] + \
                (np.clip((wx * lx + wy * ly) / ln * 3, 0, 1) ** 3 * wm)[..., None] * 1.2
        # glitter
        em = np.zeros((H, W), np.float32)
        gidx = self.gl_idx
        vis = np.ones(len(gidx), np.float32)
        dp = self.dpos[gidx]
        isd = dp >= 0
        vis[isd] = np.clip(sc[dp[isd]] * 2 - 1, 0, 1)
        tw = np.maximum(0, np.sin(2 * np.pi * self.gl_k * f / NF + self.gl_ph)) ** 24
        sunw = 0.3 + sunk * 1.6 * np.exp(-np.hypot(self.gl_x - SUN[0], self.gl_y - SUN[1]) / 420.0)
        amp = (0.08 + 5.0 * self.gl_a ** 2) * tw * vis * sunw
        on = amp > 0.03
        gxi = self.gl_x[on].astype(int); gyi = self.gl_y[on].astype(int)
        np.add.at(em, (gyi, gxi), amp[on])
        emc = np.zeros((H, W, 3), np.float32)
        for c in range(3):
            e = np.zeros((H, W), np.float32)
            np.add.at(e, (gyi, gxi), amp[on] * self.gl_col[on, c])
            emc[..., c] = e
        glow = ndi.gaussian_filter(emc, (0.7, 0.7, 0)) * 5
        big = np.where(emc > 1.2, emc, 0)
        streak = ndi.uniform_filter1d(ndi.uniform_filter1d(big, 3, axis=0), 21, axis=1) * 2.5 + \
            ndi.uniform_filter1d(ndi.uniform_filter1d(big, 3, axis=1), 21, axis=0) * 2.5
        col = col + glow + streak
        # camera: slight focus fall-off away from the middle of the pane
        col = col + (gauss(col, 1.4) - col) * self.focus_w[..., None]
        # camera: bloom, vignette, tone map, grain
        lum = col.mean(axis=2, keepdims=True)
        hi = np.clip(col - 0.9, 0, None)
        bloom = gauss(hi, 5) * 0.35 + gauss(hi, 24) * 0.3 + gauss(col, 60) * 0.02
        col = col + bloom
        vig = 1 - 0.32 * (((self.X - W / 2) / (W * 0.75)) ** 2 + ((self.Y - H * 0.48) / (H * 0.72)) ** 2)
        col *= vig[..., None]
        expo = 1.05
        x = col * expo
        a, b_, c_, d_, e_ = 2.51, 0.03, 2.43, 0.59, 0.14
        x = np.clip((x * (a * x + b_)) / (x * (c_ * x + d_) + e_), 0, 1)
        x = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)
        # chromatic aberration (tiny radial scale of R and B)
        for c, k in ((0, 1.0009), (2, 0.9991)):
            cy = (self.Y - H / 2) / k + H / 2; cx = (self.X - W / 2) / k + W / 2
            x[..., c] = ndi.map_coordinates(x[..., c], [cy, cx], order=1, mode='nearest')
        rg = np.random.default_rng(1000 + f)
        grain = ndi.gaussian_filter(rg.standard_normal((H, W)).astype(np.float32), 0.6) * 0.022
        x = x + grain[..., None] * (0.6 + 0.4 * (1 - x))
        x = np.clip(x, 0, 1)
        out = (x * 255 + rg.random((H, W, 1))).astype(np.uint8)
        if return_parts:
            return out, dict(T=T, Ft=Ft)
        print('frame', f, '%.1fs' % (time.time() - t0))
        return out


def main():
    mode = sys.argv[1]
    t = time.time()
    S = Scene()
    print('scene', '%.1fs' % (time.time() - t))
    if mode == 'still':
        for f in sys.argv[2].split(','):
            img = S.render(int(f))
            name = sys.argv[3] if len(sys.argv) > 3 else os.path.join(WORK, 'f%03d.png' % int(f))
            if ',' in sys.argv[2]:
                name = os.path.join(WORK, 'f%03d.png' % int(f))
            Image.fromarray(img).save(name)
    elif mode == 'video':
        os.makedirs(OUT, exist_ok=True)
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
               '-r', '30', '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18',
               '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-threads', '1', os.path.join(OUT, 'clip.mp4')]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(NF):
            img = S.render(f)
            p.stdin.write(img.tobytes())
            if f in (0, 40, 78, 92, 104, 116, 132, 149):
                Image.fromarray(img).save(os.path.join(WORK, 'v%03d.png' % f))
        p.stdin.close(); p.wait()
        print('total', '%.1fs' % (time.time() - t))


if __name__ == '__main__':
    main()
