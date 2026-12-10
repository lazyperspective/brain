"""Cherry orchard in a spring gale: flow-line impasto painting, petal deer."""
import numpy as np
from scipy import ndimage
import paint as P

W, H = P.W, P.H
SC = 2
WG, HG = W // SC, H // SC
GX, GY = np.meshgrid(np.arange(WG) * SC + 0.0, np.arange(HG) * SC + 0.0)

SUN = np.array([905.0, 470.0])          # hidden behind the cloud tower
LIGHT = np.array([0.55, -0.62, 0.56])   # impasto light (x right, y down, z out)
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def fbm(seed, scale, octaves=4, shape=(HG, WG)):
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, np.float64)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        s = scale / (2 ** o) / SC
        gh, gw = int(shape[0] / s) + 4, int(shape[1] / s) + 4
        g = rng.standard_normal((gh, gw))
        z = ndimage.zoom(g, s, order=3)[:shape[0], :shape[1]]
        out += amp * z
        tot += amp
        amp *= 0.5
    return out / tot


def ramp(x, stops):
    """x array, stops list of (pos, (r,g,b))."""
    xs = np.array([s[0] for s in stops])
    cs = np.array([s[1] for s in stops], np.float64)
    out = np.empty(x.shape + (3,))
    for c in range(3):
        out[..., c] = np.interp(x, xs, cs[:, c])
    return out


def crest(x):
    """y of main hill top line."""
    x = np.asarray(x, np.float64)
    return 1195 + 0.00062 * (x - 360) ** 2 - 18 * np.exp(-((x - 360) / 90) ** 2) + 10 * np.sin(x / 70.0)


def far_ridge(x):
    x = np.asarray(x, np.float64)
    return 1255 - 60 * np.exp(-((x - 820) / 260) ** 2) + 12 * np.sin(x / 55 + 1) + 8 * np.sin(x / 23)


def grad_dir(F, alpha=None):
    """Direction field along level sets of F (rotated gradient). alpha (radians) tilts the
    direction off the level set so closed rings become spirals."""
    gy, gx = np.gradient(F)
    if alpha is None:
        return gy.astype(np.float32), (-gx).astype(np.float32)
    n = np.sqrt(gx * gx + gy * gy) + 1e-9
    gx, gy = gx / n, gy / n
    ca, sa = np.cos(alpha), np.sin(alpha)
    dx = gy * ca + gx * sa
    dy = -gx * ca + gy * sa
    return dx.astype(np.float32), dy.astype(np.float32)


def jitter_grid(rng, spacing, x0, y0, x1, y1):
    xs = np.arange(x0, x1, spacing)
    ys = np.arange(y0, y1, spacing)
    X, Y = np.meshgrid(xs, ys)
    X = X.ravel() + rng.uniform(-0.5, 0.5, X.size) * spacing
    Y = Y.ravel() + rng.uniform(-0.5, 0.5, Y.size) * spacing
    return X, Y


class Scene:
    def __init__(self):
        rng = np.random.default_rng(9)
        self.rng = rng
        X, Y = GX, GY
        hc = crest(X)
        self.hill_mask = (Y >= crest(X)).astype(np.uint8)          # grid res
        # ---------------- sky stream function -----------------
        psi = 1.0 * Y + 0.32 * X
        vort = []
        # one grand swirl high on the left, the rest scattered
        vort.append((190, 190, 175, -2.4))
        vort.append((640, 110, 130, 2.2))
        vort.append((80, 900, 110, 2.0))
        vort.append((1040, 140, 110, -2.0))
        vort.append((600, 980, 85, -1.9))
        vort.append((470, 360, 70, 1.8))
        for i in range(5):
            for _ in range(50):
                cx, cy = rng.uniform(0, W), rng.uniform(0, 1150)
                if 300 < cy + 0.45 * cx < 700:
                    continue
                if all((cx - v[0]) ** 2 + (cy - v[1]) ** 2 > (v[2] + 90) ** 2 for v in vort):
                    break
            r = rng.uniform(45, 80)
            vort.append((cx, cy, r, rng.choice([-1, 1]) * rng.uniform(1.6, 2.2)))
        self.vort = vort
        alpha = np.zeros_like(X)
        for (cx, cy, r, s) in vort:
            g = np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / (2 * r * r))
            psi += s * r * g
            alpha += np.sign(s) * 0.28 * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / (2 * (0.9 * r) ** 2))
        psi += 45 * fbm(11, 380, 3)
        self.psi = psi
        self.sky_dx, self.sky_dy = grad_dir(psi, alpha)
        # ---------------- cloud tower density -----------------
        blobs = []
        # a towering cumulus rising from behind the hill on the right
        spine = [(1010, 1180, 210), (900, 1120, 190), (760, 1150, 150), (640, 1185, 120),
                 (960, 960, 175), (840, 930, 150), (1060, 860, 140), (900, 780, 140),
                 (790, 800, 105), (960, 660, 120), (860, 640, 100), (1040, 600, 100),
                 (920, 540, 90), (820, 545, 70), (985, 480, 70), (700, 990, 90), (580, 1110, 80)]
        for b in spine:
            blobs.append(b)
        # small billows on the rim
        for i in range(70):
            bx, by, br = spine[rng.integers(len(spine))]
            a = rng.uniform(0, 2 * np.pi)
            rr = br * rng.uniform(0.75, 1.0)
            blobs.append((bx + rr * np.cos(a), by + rr * np.sin(a) * 0.9, br * rng.uniform(0.25, 0.45)))
        D = np.zeros(X.shape)
        for (bx, by, br) in blobs:
            D += np.exp(-((X - bx) ** 2 + (Y - by) ** 2) / (2 * (0.62 * br) ** 2))
        D = np.log(D + 1e-6) + 0.12 * fbm(21, 70, 3)
        D = np.clip(D + 0.45, -3, 3) / 2.0   # ~0 at the silhouette
        self.cloud_D = D
        self.cloud_mask = ((D > 0.0) & (Y < crest(X))).astype(np.uint8)
        # stream function inside cloud: contours of the billows + curls
        Fc = D * 260.0
        cv = []
        for i in range(14):
            for _ in range(40):
                cx, cy = rng.uniform(520, W), rng.uniform(450, 1250)
                if D[int(cy / SC), int(min(cx, W - 1) / SC)] > 0.08:
                    break
            r = rng.uniform(25, 50)
            cv.append((cx, cy, r))
            Fc += rng.choice([-1, 1]) * 1.6 * r * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / (2 * r * r))
        gy_, gx_ = np.gradient(D)
        gm = np.sqrt(gx_ ** 2 + gy_ ** 2) / SC
        calpha = 0.42 * np.exp(-gm / 0.0025)
        self.cloud_dx, self.cloud_dy = grad_dir(Fc, calpha)
        # ---------------- colours -----------------
        self.make_sky_colour()
        self.make_hill()

    # ------------------------------------------------------------------
    def make_sky_colour(self):
        X, Y = GX, GY
        t = Y / 1250.0
        sky = ramp(t, [(0.0, (0.09, 0.21, 0.22)), (0.3, (0.16, 0.33, 0.34)), (0.62, (0.29, 0.47, 0.45)),
                       (0.86, (0.56, 0.66, 0.57)), (1.0, (0.86, 0.80, 0.62))])
        # glow from the hidden sun around the cloud tower
        r = np.sqrt((X - SUN[0]) ** 2 + (Y - SUN[1]) ** 2)
        g = np.exp(-r / 330.0)
        sky = sky * (1 - 0.55 * g[..., None]) + np.array([0.92, 0.86, 0.66]) * 0.55 * g[..., None]
        n = fbm(31, 200, 3)
        sky *= (1 + 0.10 * n)[..., None]
        self.sky_col = sky.astype(np.float32)
        # cloud colour
        D = self.cloud_D
        Dg = ndimage.gaussian_filter(D, 6)
        gy, gx = np.gradient(Dg)
        nrm = np.sqrt(gx ** 2 + gy ** 2) + 1e-6
        nx, ny = -gx / nrm, -gy / nrm      # outward normal
        sd = np.array([0.55, -0.83])
        lam = nx * sd[0] + ny * sd[1]
        inner = np.clip(D * 3.0, 0, 1)
        lit = np.clip(0.5 + 0.5 * lam * (1 - 0.6 * inner) + 0.25 * inner - (Y - 600) / 1800, 0, 1)
        # distance from sun: rim glows
        rr = np.sqrt((X - SUN[0]) ** 2 + (Y - SUN[1]) ** 2)
        lit = np.clip(lit + 0.35 * np.exp(-rr / 220) * (1 - inner), 0, 1.15)
        cc = ramp(lit, [(0.0, (0.30, 0.36, 0.37)), (0.3, (0.52, 0.53, 0.50)), (0.55, (0.76, 0.71, 0.60)),
                        (0.8, (0.93, 0.86, 0.71)), (1.0, (0.99, 0.94, 0.80)), (1.15, (1.0, 0.97, 0.88))])
        self.cloud_col = cc.astype(np.float32)

    def make_hill(self):
        X, Y = GX, GY
        hc = crest(X)
        d = Y - hc
        slope = np.gradient(hc, axis=1) / SC
        # surface normal of hill side (2D), facing up/sideways
        nx, ny = slope, -np.ones_like(slope)
        nn = np.sqrt(nx ** 2 + ny ** 2)
        lam = (nx * 0.55 + ny * -0.83) / nn
        depth = np.clip(d / 700.0, 0, 1)
        # rolling swells across the slope catch the light in bands
        swell = np.sin((d + 0.25 * X) / 95.0 + 1.5 * fbm(44, 300, 2)) * np.exp(-d / 500.0)
        lit = np.clip(0.45 + 0.6 * (lam - 0.6) + 0.35 * np.exp(-d / 60.0) - 0.55 * depth + 0.2 * swell, 0, 1)
        n = fbm(41, 160, 3)
        lit = np.clip(lit + 0.12 * n, 0, 1)
        hc_col = ramp(lit, [(0.0, (0.06, 0.11, 0.11)), (0.25, (0.14, 0.21, 0.15)), (0.5, (0.31, 0.35, 0.19)),
                            (0.75, (0.52, 0.53, 0.28)), (1.0, (0.80, 0.74, 0.46))])
        # ochre / teal patches for broken colour
        n2 = fbm(42, 120, 2)
        hc_col += (np.clip(n2, 0, 1) * 0.08)[..., None] * np.array([0.6, 0.3, -0.3])
        self.hill_col = hc_col.astype(np.float32)
        # far ridge
        fr = far_ridge(X)
        self.far_mask = ((Y >= fr) & (Y < hc)).astype(np.uint8)
        fcol = ramp(np.clip((Y - fr) / 160, 0, 1), [(0, (0.66, 0.66, 0.52)), (0.4, (0.50, 0.53, 0.40)), (1, (0.36, 0.41, 0.31))])
        self.far_col = fcol.astype(np.float32)
        # grass flow field (static part)
        self.grass_base = (Y - hc * np.exp(-np.clip(d, 0, None) / 650.0) - 0.15 * X
                           + 14 * np.sin(X / 75.0 + Y / 160.0) + 30 * fbm(43, 260, 3))

    # ------------------------------------------------------------------
    def strokes_from_field(self, dx, dy, xs, ys, lens, step, mask, mid, rng):
        M = xs.size
        nst = np.maximum(2, (lens / step).astype(np.int64))
        N = int(nst.max()) + 2
        out = np.zeros((M, N, 2), np.float32)
        nout = np.zeros(M, np.int64)
        sign = rng.choice([-1.0, 1.0], M)
        mids = np.full(M, mid, np.int64)
        P.trace(dx, dy, float(SC), xs.astype(np.float64), ys.astype(np.float64), float(step), nst,
                sign, mask, mids, out, nout)
        return out, nout

    def sample(self, img, xs, ys):
        out = np.zeros((xs.size, 3), np.float64)
        P.sample_rgb(img, float(SC), xs.astype(np.float64), ys.astype(np.float64), out)
        return out


# ======================================================================
def upsample(a, order=1):
    return ndimage.zoom(a, SC, order=order)[:H, :W]


class Layer:
    """A set of strokes that slide along precomputed streamline paths."""

    def __init__(self, paths, npath, step, lens, widths, c1, c2, thick, opac, clipid, speed, phase, seeds):
        self.paths, self.npath, self.step = paths, npath, step
        self.lens, self.widths, self.c1, self.c2 = lens, widths, c1, c2
        self.thick, self.opac, self.clipid = thick, opac, clipid
        self.speed, self.phase, self.seeds = speed, phase, seeds

    def at(self, t, nfr=150):
        """Return stroke arrays at loop time t in [0,1)."""
        age = (t + self.phase) % 1.0
        offs = age * self.speed * nfr / self.step              # index offset along path
        n = np.maximum(2, (self.lens / self.step).astype(np.int64))
        N = int(n.max())
        i0 = np.floor(offs).astype(np.int64)
        fr = (offs - i0)[:, None]
        idx = i0[:, None] + np.arange(N)[None, :]
        last = (self.npath - 2)[:, None]
        idx = np.minimum(idx, np.maximum(last, 0))
        rows = np.arange(len(idx))[:, None]
        a = self.paths[rows, idx]
        b = self.paths[rows, np.minimum(idx + 1, self.npath[:, None] - 1)]
        pts = (a * (1 - fr[..., None]) + b * fr[..., None]).astype(np.float32)
        avail = self.npath - 1 - i0
        npts = np.clip(np.minimum(n, avail), 0, N)
        env = np.sin(np.pi * age) ** 0.6
        if np.all(self.speed == 0):
            env = np.ones_like(age)
        return pts, npts.astype(np.int64), self.widths * (0.35 + 0.65 * env), env


def value_jitter(rng, n, spread=0.12, light=0.25, dark=0.22):
    v = rng.normal(1.0, spread, n)
    u = rng.random(n)
    v = np.where(u < light, v * 1.22, v)
    v = np.where(u > 1 - dark, v * 0.74, v)
    return v
