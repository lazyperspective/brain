"""Builds stroke layers from the scene fields and renders frames."""
import time
import numpy as np
from scipy import ndimage
import paint as P
import scene as S
from puffs import Puffs
from tree import Tree, BARK
from scene import ramp
from petals import PetalSystem
from scene import W, H, SC, Layer, value_jitter, upsample

NFR = 150


def build_path_layer(sc, dx, dy, xs, ys, lens, step, speed, mask, mid, rng):
    """Trace each seed far enough for its stroke length plus its travel."""
    travel = speed * NFR
    total = lens + travel
    paths, npath = sc.strokes_from_field(dx, dy, xs, ys, total, step, mask, mid, rng)
    return paths, npath


class World:
    def __init__(self):
        t0 = time.time()
        self.sc = sc = S.Scene()
        rng = np.random.default_rng(91)
        X = np.arange(W)[None, :].astype(np.float64)
        Y = np.arange(H)[:, None].astype(np.float64)
        # region map at full res: 0 sky, 1 cloud, 2 far ridge, 3 hill
        reg = np.zeros((H, W), np.uint8)
        Dfull = upsample(sc.cloud_D)
        hc = S.crest(X)
        fr = S.far_ridge(X)
        reg[np.broadcast_to((Y >= fr), (H, W))] = 2
        reg[np.broadcast_to((Y >= hc), (H, W))] = 3
        self.reg = reg
        self.reg_g = reg[::SC, ::SC].copy()
        # ground colour (dark under-painting showing in grooves)
        base = np.zeros((H, W, 3), np.float32)
        for rid, img in ((0, sc.sky_col), (1, sc.cloud_col), (2, sc.far_col), (3, sc.hill_col)):
            up = np.stack([upsample(img[..., c]) for c in range(3)], -1)
            m = reg == rid
            base[m] = up[m]
        self.base = (base * 0.62).astype(np.float32)
        self.layers = []
        # --- sky: long fine strands sliding along the wind streamlines ---
        xs, ys = S.jitter_grid(rng, 8.5, -30, -30, W + 30, 1330)
        keep = (reg[np.clip(ys.astype(int), 0, H - 1), np.clip(xs.astype(int), 0, W - 1)] == 0) | (rng.random(xs.size) < 0.25)
        xs, ys = xs[keep], ys[keep]
        n = xs.size
        lens = rng.uniform(70, 230, n)
        spd = rng.uniform(0.6, 1.4, n)
        paths, npath = build_path_layer(sc, sc.sky_dx, sc.sky_dy, xs, ys, lens, 3.0, spd,
                                        self.reg_g, -1, rng)
        c = sc.sample(sc.sky_col, xs, ys)
        v = value_jitter(rng, n)
        c1 = np.clip(c * v[:, None], 0, 1.2)
        hint = rng.random(n)
        c2 = c1 * rng.uniform(0.85, 1.12, n)[:, None]
        c2 = np.where((hint < 0.12)[:, None], c1 * 0.6 + np.array([0.85, 0.82, 0.66]) * 0.4, c2)
        self.layers.append(Layer(paths, npath, 3.0, lens, rng.uniform(3.2, 6.0, n), c1, c2,
                                 rng.uniform(0.9, 1.5, n), np.full(n, 0.95), np.zeros(n, np.int64),
                                 spd, rng.random(n), rng.integers(0, 2**30, n)))
        # --- cloud tower: billow puffs ---
        self.cloud = self.make_cloud(rng)
        # --- cherry trees ---
        L2 = (0.6, -0.8)
        self.trees = []
        for (x, hgt_, dep, sw, seed, lean, lim, dim) in [
                (1040, 95, 4, 1.1, 15, 0.3, 3, 0.12), (930, 120, 4, 1.1, 14, 0.3, 3, 0.1),
                (790, 150, 5, 1.0, 13, 0.35, 3, 0.06), (40, 120, 4, 1.0, 16, 0.3, 3, 0.1),
                (640, 185, 5, 1.0, 17, 0.35, 3, 0.04),
                (360, 430, 6, 1.0, 12, 0.4, 4, 0.0)]:
            tr = Tree((x, S.crest(x) + 4 + hgt_ * 0.02), hgt_, np.random.default_rng(seed), depth=dep, lean=lean,
                      limbs0=lim, sway=sw, light=L2, dim=dim)
            self.trees.append(tr)
        # --- far ridge ---
        Fg = sc.psi * 0.0 + S.GY - 0.12 * S.GX + 8 * np.sin(S.GX / 40.0)
        fdx, fdy = S.grad_dir(Fg)
        xs, ys = S.jitter_grid(rng, 5.0, -10, 1150, W + 10, 1460)
        keep = reg[np.clip(ys.astype(int), 0, H - 1), np.clip(xs.astype(int), 0, W - 1)] == 2
        xs, ys = xs[keep], ys[keep]
        n = xs.size
        lens = rng.uniform(25, 80, n)
        paths, npath = build_path_layer(sc, fdx, fdy, xs, ys, lens, 2.5, np.zeros(n), self.reg_g, -1, rng)
        c = sc.sample(sc.far_col, xs, ys)
        c1 = np.clip(c * value_jitter(rng, n, 0.07, 0.2, 0.2)[:, None], 0, 1)
        self.layers.append(Layer(paths, npath, 2.5, lens, rng.uniform(2.5, 4.0, n), c1, c1 * 0.95,
                                 rng.uniform(0.7, 1.1, n), np.full(n, 0.95), np.full(n, 2, np.int64),
                                 np.zeros(n), rng.random(n), rng.integers(0, 2**30, n)))
        self.static_layers = len(self.layers)
        self.petals = PetalSystem(sc, self.trees, np.random.default_rng(5))
        # --- foreground tall grass blades ---
        nb = 900
        by = 1500 + 490 * rng.random(nb) ** 0.7
        bx = rng.uniform(-60, W + 40, nb)
        o = np.argsort(by)
        self.bx, self.by = bx[o], by[o]
        near = np.clip((self.by - 1500) / 490, 0, 1)
        self.blen = rng.uniform(140, 330, nb) * (0.6 + 0.7 * near)
        self.bw = rng.uniform(3.0, 5.5, nb) * (0.7 + 0.8 * near)
        self.ba0 = -np.pi / 2 + rng.normal(0.15, 0.18, nb)
        self.bcurv = rng.uniform(0.5, 1.4, nb)
        lit = np.clip(rng.random(nb) ** 1.4 * 0.85 + 0.12 - 0.3 * near, 0, 1)
        self.bc = ramp(lit, [(0, (0.05, 0.08, 0.06)), (0.35, (0.18, 0.23, 0.12)), (0.7, (0.45, 0.45, 0.22)),
                             (1.0, (0.80, 0.72, 0.44))])
        self.bseed = rng.integers(0, 2**30, nb)
        # --- fallen petals in the grass ---
        nf = 2200
        fx, fy = [], []
        for tr in self.trees:
            k = int(nf * (tr.height / 400) ** 2 / 2) + 40
            fx.append(tr.root[0] + rng.normal(60, tr.height * 0.7, k))
            fy.append(tr.root[1] + np.abs(rng.normal(0, tr.height * 0.35, k)) * (0.4 + tr.height / 800))
        fx.append(rng.uniform(0, W, 900)); fy.append(rng.uniform(1250, H, 900))
        fx, fy = np.concatenate(fx), np.concatenate(fy)
        ok = (fy > S.crest(fx) + 4) & (fx > -10) & (fx < W + 10)
        self.fx, self.fy = fx[ok], fy[ok]
        nfp = self.fx.size
        self.fang = rng.normal(0.1, 0.4, nfp)
        self.fl = rng.uniform(4, 8, nfp) * (0.6 + 0.8 * np.clip((self.fy - 1200) / 700, 0, 1))
        self.fc = ramp(rng.random(nfp), [(0, (0.70, 0.48, 0.52)), (0.6, (0.95, 0.75, 0.76)), (1, (1.0, 0.92, 0.88))])
        self.fseed = rng.integers(0, 2**30, nfp)
        # --- grass seeds (retraced every frame; field gusts) ---
        xs, ys = S.jitter_grid(rng, 8.0, -40, 1100, W + 40, H + 20)
        keep = reg[np.clip(ys.astype(int), 0, H - 1), np.clip(xs.astype(int), 0, W - 1)] == 3
        self.gx, self.gy = xs[keep], ys[keep]
        n = self.gx.size
        depth = np.clip((self.gy - S.crest(self.gx)) / 700, 0, 1)
        self.glen = rng.uniform(60, 200, n) * (0.5 + 0.9 * depth)
        self.gw = rng.uniform(3.0, 5.5, n) * (0.6 + 0.8 * depth)
        self.gsign = rng.choice([-1.0, 1.0], n)
        c = sc.sample(sc.hill_col, self.gx, self.gy)
        self.gc1 = np.clip(c * value_jitter(rng, n, 0.12, 0.25, 0.25)[:, None], 0, 1.1)
        self.gseed = rng.integers(0, 2**30, n)
        self.gthick = rng.uniform(1.0, 1.7, n)
        self.g_dark = rng.random(n)
        print(f"world built in {time.time() - t0:.1f}s; strokes: " +
              ", ".join(str(l.paths.shape[0]) for l in self.layers) + f", grass {n}")

    def make_cloud(self, rng):
        cx, cy, r = [], [], []
        for i in range(110):
            u = rng.random() ** 0.8
            y = 1260 - u * 760
            k = (1260 - y) / 760
            w = 250 * (1 - k) + 120 * k
            xc = 870 + 40 * k + 60 * np.sin(k * 5)
            x = xc + rng.uniform(-1, 1) * w
            rr = (125 * (1 - k) + 55 * k) * rng.uniform(0.6, 1.1)
            cx.append(x); cy.append(y); r.append(rr)
        cx, cy, r = map(np.array, (cx, cy, r))
        order = np.argsort(cy + rng.normal(0, 25, cy.size))
        cx, cy, r = cx[order], cy[order], r[order]
        k = np.clip((1260 - cy) / 760, 0, 1)
        amb = -0.32 + 0.45 * k + 0.12 * np.clip((cx - 870) / 200, -1, 1)
        pal = [(0.0, (0.24, 0.32, 0.33)), (0.25, (0.42, 0.47, 0.45)), (0.5, (0.68, 0.66, 0.58)),
               (0.72, (0.88, 0.82, 0.69)), (0.9, (0.98, 0.93, 0.80)), (1.1, (1.0, 0.98, 0.90))]
        return Puffs(cx, cy, r, np.full(cx.size, 0.85), pal, (0.55, -0.83), rng, density=1.0,
                     wrange=(3.0, 5.0), spin=0.35, ambient=amb, thick=1.4)

    def draw_puffs(self, col, hgt, pf, t, dx=None, dy=None, sel=None):
        pts, npts, wid, c1, c2, env = pf.strokes(t, dx, dy)
        if sel is not None:
            pts, npts, wid, c1, c2, env = pts[sel], npts[sel], wid[sel], c1[sel], c2[sel], env[sel]
            seed, th = pf.seed[sel], pf.thick[sel]
        else:
            seed, th = pf.seed, pf.thick
        n = len(npts)
        P.draw(col, hgt, pts, npts, wid, c1, c2, th, np.minimum(1, env * 3) * 0.97, seed,
                       self.reg, np.full(n, -1, np.int64))

    def draw_tree(self, col, hgt, tr, t):
        pf = tr.puffs
        dx, dy = tr.disp(pf.cx, pf.cy, t)
        w = 2 * np.pi
        dx = dx + 1.5 * tr.s * np.sin(w * 3 * t + pf.cx / 30.0)
        back = pf.pid < tr.nback
        self.draw_puffs(col, hgt, pf, t, dx, dy, back)
        pts, lit, wid = tr.limb_strokes(t, (0.6, -0.8))
        n = len(pts)
        c = ramp(lit, BARK) * tr.svj[:, None]
        P.draw(col, hgt, pts, np.full(n, pts.shape[1], np.int64), wid, c, c * 0.85,
               np.full(n, 1.6), np.full(n, 1.0), tr.sseed, self.reg, -1, tr.stap)
        self.draw_puffs(col, hgt, pf, t, dx, dy, ~back)
        # grass tufts over the root
        r = np.random.default_rng(int(tr.root[0]))
        nt = int(14 + tr.height * 0.12)
        bx = tr.root[0] + r.normal(0, tr.height * 0.07, nt)
        by = S.crest(bx) + r.uniform(4, 10 + tr.height * 0.05, nt)
        ln = r.uniform(10, 26, nt) * tr.s ** 0.5
        a = -np.pi / 2 + 0.5 + 0.2 * np.sin(2 * np.pi * 2 * t + bx / 50) + r.normal(0, 0.25, nt)
        kk = np.linspace(0, 1, 5)[None, :]
        pts = np.stack([bx[:, None] + np.cos(a)[:, None] * ln[:, None] * kk + 4 * kk ** 2,
                        by[:, None] + np.sin(a)[:, None] * ln[:, None] * kk], -1)
        c = S.ramp(r.random(nt), [(0, (0.25, 0.30, 0.15)), (1, (0.70, 0.68, 0.36))])
        P.draw(col, hgt, pts, 5, r.uniform(2.2, 3.4, nt), c, c * 0.9, 1.3, 1.0, r.integers(0, 2**30, nt), self.reg)

    def draw_figure(self, col, hgt, t):
        """A tiny witness on the hill, scarf streaming in the gale."""
        fx = 236.0
        fy = float(S.crest(fx)) + 3
        w = 2 * np.pi
        dark = np.array([0.07, 0.08, 0.10])
        strokes = []
        # legs
        strokes.append(([[fx - 3, fy - 16], [fx - 4, fy - 8], [fx - 5, fy]], 3.2, dark))
        strokes.append(([[fx + 2, fy - 16], [fx + 3, fy - 8], [fx + 4, fy]], 3.2, dark))
        # coat, leaning into the wind
        strokes.append(([[fx + 1.5, fy - 36], [fx, fy - 27], [fx - 1, fy - 18], [fx - 2, fy - 12]], 9.0, dark))
        # arm shading the eyes, looking up at the sky
        strokes.append(([[fx + 3, fy - 33], [fx + 8, fy - 38], [fx + 6, fy - 43]], 2.6, dark))
        # head
        strokes.append(([[fx + 2, fy - 42], [fx + 3, fy - 44]], 6.5, dark))
        # scarf
        k = np.linspace(0, 1, 8)
        sx = fx + 3 + 22 * k
        sy = fy - 37 + 3 * k + 3.5 * np.sin(w * (3 * t) - 6 * k) * k
        strokes.append((np.stack([sx, sy], 1), 3.4, np.array([0.86, 0.24, 0.16])))
        for (pts, wd, c) in strokes:
            pts = np.asarray(pts, np.float32)[None]
            P.draw(col, hgt, pts, pts.shape[1], wd, c[None], c[None] * 0.8, 1.6, 1.0, 7, self.reg, -1, 0.3)

    # ------------------------------------------------------------------
    def grass_field(self, t):
        sc = self.sc
        X, Y = S.GX, S.GY
        ph = 2 * np.pi * (2 * t)
        gust = np.sin(ph - X / 210.0 + Y / 400.0)
        F = sc.grass_base + 9.0 * gust * np.clip((Y - S.crest(X)) / 300, 0, 1)
        return S.grad_dir(F), gust

    def render(self, t, verbose=False):
        tt = time.time()
        col = self.base.copy()
        hgt = np.zeros((H, W), np.float32)
        clip = self.reg
        for li, L in enumerate(self.layers):
            if li == 1:
                self.draw_puffs(col, hgt, self.cloud, t)
            pts, npts, wid, env = L.at(t, NFR)
            P.draw(col, hgt, pts, npts, wid.astype(np.float64), L.c1, L.c2,
                           L.thick, L.opac * np.minimum(1, env * 3), L.seeds, clip, L.clipid)
        t1 = time.time()
        # grass
        (gdx, gdy), gust = self.grass_field(t)
        out = np.zeros((self.gx.size, int(self.glen.max() / 3) + 3, 2), np.float32)
        nout = np.zeros(self.gx.size, np.int64)
        nst = np.maximum(2, (self.glen / 3).astype(np.int64))
        P.trace(gdx, gdy, float(SC), self.gx, self.gy, 3.0, nst, self.gsign, self.reg_g,
                np.full(self.gx.size, -1, np.int64), out, nout)
        gs = np.zeros(self.gx.size)
        P.sample1(gust.astype(np.float64), float(SC), self.gx, self.gy, gs)
        sheen = np.clip(gs, 0, 1)[:, None] ** 2 * 0.18 * (self.g_dark > 0.3)[:, None]
        c1 = self.gc1 * (1 - sheen) + np.array([0.88, 0.86, 0.55]) * sheen
        P.draw(col, hgt, out, nout, self.gw, c1, c1 * 0.9, self.gthick,
                       np.full(self.gx.size, 0.95), self.gseed, clip, np.full(self.gx.size, 3, np.int64))
        # fallen petals
        n = self.fx.size
        d = np.stack([np.cos(self.fang), np.sin(self.fang)], 1)
        k = np.array([-0.5, 0.0, 0.5])
        pts = (np.stack([self.fx, self.fy], 1)[:, None, :] + d[:, None, :] * (self.fl[:, None] * k)[..., None]).astype(np.float32)
        P.draw(col, hgt, pts, np.full(n, 3, np.int64), self.fl * 0.5, self.fc, self.fc * 0.9,
                       np.full(n, 1.0), np.full(n, 0.9), self.fseed, clip, np.full(n, 3, np.int64))
        for tr in self.trees:
            self.draw_tree(col, hgt, tr, t)
        self.draw_figure(col, hgt, t)
        # petals and deer
        pts, npts, wd, c1, c2, op, seeds, ppos, sd = self.petals.strokes(t, (0.6, -0.8))
        P.draw(col, hgt, pts, npts, wd, c1, c2, np.full(len(wd), 1.3), op, seeds, clip,
                       np.full(len(wd), -1, np.int64))
        self.ppos, self.psd = ppos, sd
        # foreground blades
        nb = self.bx.size
        NPB = 18
        sline = np.linspace(0, 1, NPB)[None, :]
        gust = np.sin(2 * np.pi * 2 * t - self.bx / 210.0 + self.by / 400.0)
        bend = self.bcurv[:, None] * (0.9 + 0.35 * gust[:, None]) * sline ** 1.5 * 1.25
        ang = self.ba0[:, None] + bend + 0.05 * np.sin(2 * np.pi * 5 * t + self.bx[:, None] / 40)
        stepl = (self.blen / (NPB - 1))[:, None]
        xs = self.bx[:, None] + np.cumsum(np.cos(ang) * stepl, 1) - np.cos(ang[:, :1]) * stepl
        ys = self.by[:, None] + np.cumsum(np.sin(ang) * stepl, 1) - np.sin(ang[:, :1]) * stepl
        pts = np.stack([xs, ys], -1).astype(np.float32)
        bc = self.bc * (1 + 0.15 * np.clip(gust, 0, 1))[:, None]
        P.draw(col, hgt, pts, np.full(nb, NPB, np.int64), self.bw, bc, bc * 0.85,
                       np.full(nb, 1.6), np.full(nb, 1.0), self.bseed, clip, np.full(nb, -1, np.int64))
        t2 = time.time()
        img = np.empty_like(col)
        P.shade(col, hgt, S.LIGHT[0], S.LIGHT[1], S.LIGHT[2], 0.55, 0.22, 30.0, img)
        t3 = time.time()
        img = self.post(img, t)
        if verbose:
            print(f"layers {t1-tt:.2f}s grass {t2-t1:.2f}s shade {t3-t2:.2f}s")
        return img


def _post(self, img, t):
    """Glow around the petal deer and luminous highlights; gentle vignette."""
    q = 4
    hq, wq = H // q, W // q
    g = np.zeros((hq, wq), np.float32)
    p = self.ppos
    m = (self.psd > 0.02) & (p[:, 0] >= 0) & (p[:, 0] < W) & (p[:, 1] >= 0) & (p[:, 1] < H)
    np.add.at(g, ((p[m, 1] / q).astype(int), (p[m, 0] / q).astype(int)), self.psd[m])
    g = ndimage.gaussian_filter(g, 10) * 0.9
    lum = img.mean(2)
    br = np.clip(lum - 0.82, 0, None)[::q, ::q]
    br = ndimage.gaussian_filter(br, 6) * 1.2
    glow = ndimage.zoom(g * 0.35 + br * 0.6, q, order=1)[:H, :W]
    img = img + glow[..., None] * np.array([1.0, 0.82, 0.70], np.float32)
    yy = (np.arange(H)[:, None] / H - 0.5); xx = (np.arange(W)[None, :] / W - 0.5)
    vig = 1 - 0.35 * (xx ** 2 * 1.2 + yy ** 2) ** 1.2 * 2.5
    return img * vig[..., None].astype(np.float32)


World.post = _post


def to8(img):
    return (np.clip(img, 0, 1) ** (1 / 1.0) * 255 + 0.5).astype(np.uint8)
