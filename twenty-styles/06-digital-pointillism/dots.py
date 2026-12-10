"""Pointillist pass: hex lattice of round dots, each one pure pigment chosen by
ordered pattern dithering (Knoll) so colours mix optically in the eye."""
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter

W, H = 1080, 1920


def lin(c):
    c = np.asarray(c, np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


# A Neo-Impressionist chromatic palette: pure pigments, a few tints with white,
# and dark blues/crimsons instead of black.
PALETTE_SRGB = [
    (230, 58, 34),    # vermilion
    (248, 128, 26),   # orange
    (252, 196, 36),   # chrome yellow
    (252, 236, 128),  # lemon
    (253, 247, 230),  # lead white
    (242, 108, 118),  # rose madder
    (176, 22, 48),    # crimson lake
    (0, 146, 128),    # emerald
    (14, 116, 138),   # teal / viridian-blue
    (8, 76, 98),      # deep teal
    (116, 216, 212),  # aqua
    (38, 54, 158),    # ultramarine
    (22, 22, 66),     # deep ultramarine-violet
    (6, 38, 56),      # prussian
    (74, 18, 34),     # deep crimson
    (190, 236, 228),  # pale aqua tint
    (252, 206, 166),  # peach tint
    (204, 182, 228),  # lilac tint
    (252, 224, 156),  # pale gold tint
    (248, 186, 186),  # pale rose tint
]
PAL_LIN = np.array([lin(c) for c in PALETTE_SRGB], np.float64)


@njit(cache=True)
def oklab(r, g, b):
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l = np.cbrt(max(l, 0.0)); m = np.cbrt(max(m, 0.0)); s = np.cbrt(max(s, 0.0))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def pal_lab():
    return np.array([oklab(*c) for c in PAL_LIN], np.float64)


PAL_LAB = pal_lab()


@njit(cache=True)
def knoll(cols, thr, jit, pal, plab, ncand, errmul, chroma_w):
    n = cols.shape[0]
    out = np.empty(n, np.int32)
    P = pal.shape[0]
    cand = np.empty(ncand, np.int32)
    lum = np.empty(ncand, np.float64)
    for i in range(n):
        tr = cols[i, 0] * jit[i, 0]
        tg = cols[i, 1] * jit[i, 1]
        tb = cols[i, 2] * jit[i, 2]
        er = 0.0; eg = 0.0; eb = 0.0
        for k in range(ncand):
            ar = tr + er * errmul
            ag = tg + eg * errmul
            ab = tb + eb * errmul
            L, A, B = oklab(min(max(ar, 0.0), 1.2), min(max(ag, 0.0), 1.2), min(max(ab, 0.0), 1.2))
            best = 0
            bd = 1e9
            for p in range(P):
                dl = L - plab[p, 0]
                da = A - plab[p, 1]
                db = B - plab[p, 2]
                d = dl * dl + chroma_w * (da * da + db * db)
                if d < bd:
                    bd = d
                    best = p
            cand[k] = best
            lum[k] = plab[best, 0]
            er += tr - pal[best, 0]
            eg += tg - pal[best, 1]
            eb += tb - pal[best, 2]
        # sort candidates by lightness (insertion sort)
        for a in range(1, ncand):
            kv = cand[a]; lv = lum[a]; b = a - 1
            while b >= 0 and lum[b] > lv:
                cand[b + 1] = cand[b]; lum[b + 1] = lum[b]; b -= 1
            cand[b + 1] = kv; lum[b + 1] = lv
        idx = int(thr[i] * ncand)
        if idx >= ncand:
            idx = ncand - 1
        out[i] = cand[idx]
    return out


@njit(cache=True)
def complements(cols, idx, rnd, plab, rate, lmax):
    """Neo-Impressionist contrast: scatter dots of the complementary hue through
    the shadows (a lifted, hue-flipped version of the local colour)."""
    for i in range(cols.shape[0]):
        L, A, B = oklab(max(cols[i, 0], 0.0), max(cols[i, 1], 0.0), max(cols[i, 2], 0.0))
        if L > lmax:
            continue
        w = rate * (1.0 - L / lmax)
        if rnd[i] > w:
            continue
        tl = L + 0.22
        ta = -A * 2.2
        tb = -B * 2.2
        best = 0
        bd = 1e9
        for p in range(plab.shape[0]):
            d = (tl - plab[p, 0]) ** 2 + 2.0 * ((ta - plab[p, 1]) ** 2 + (tb - plab[p, 2]) ** 2)
            if d < bd:
                bd = d
                best = p
        idx[i] = best


@njit(cache=True)
def sample(img, xs, ys):
    n = xs.shape[0]
    H_, W_ = img.shape[0], img.shape[1]
    out = np.empty((n, 3))
    for i in range(n):
        x = min(max(xs[i] - 0.5, 0.0), W_ - 1.001)
        y = min(max(ys[i] - 0.5, 0.0), H_ - 1.001)
        x0 = int(x); y0 = int(y)
        fx = x - x0; fy = y - y0
        for c in range(3):
            out[i, c] = (img[y0, x0, c] * (1 - fx) * (1 - fy) + img[y0, x0 + 1, c] * fx * (1 - fy)
                         + img[y0 + 1, x0, c] * (1 - fx) * fy + img[y0 + 1, x0 + 1, c] * fx * fy)
    return out


@njit(cache=True)
def draw_dots(canvas, xs, ys, rads, cols, bead):
    H_, W_ = canvas.shape[0], canvas.shape[1]
    for i in range(xs.shape[0]):
        cx, cy, r = xs[i], ys[i], rads[i]
        x0 = max(int(cx - r - 1), 0); x1 = min(int(cx + r + 2), W_)
        y0 = max(int(cy - r - 1), 0); y1 = min(int(cy + r + 2), H_)
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx = x + 0.5 - cx
                dy = y + 0.5 - cy
                d = np.sqrt(dx * dx + dy * dy)
                a = r + 0.5 - d
                if a <= 0:
                    continue
                if a > 1:
                    a = 1.0
                # bead relief: soft light from upper left, darker lower-right rim
                ux = dx / r; uy = dy / r
                rr = ux * ux + uy * uy
                nz = np.sqrt(max(1 - rr, 0.0))
                sh = 1.0 + bead * (0.55 * (-0.45 * ux - 0.6 * uy) + 0.5 * (nz - 0.66))
                hl = ((ux + 0.38) ** 2 + (uy + 0.42) ** 2)
                spec = bead * 0.35 * np.exp(-hl * 18.0)
                for c in range(3):
                    v = cols[i, c] * sh + spec
                    canvas[y, x, c] = canvas[y, x, c] * (1 - a) + v * a


class Pointillist:
    def __init__(self, s=7.0, rad=0.47, seed=1, ncand=8, errmul=0.45, chroma_w=3.0,
                 bead=0.22, ground_k=0.65, halo=0.35, tjit=0.0, cjit=0.02, expo=1.4, sat=1.2):
        self.s = s
        hh = s * np.sqrt(3) / 2
        rows = int(H / hh) + 3
        cols = int(W / s) + 3
        xs, ys, tv = [], [], []
        bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0
        rng = np.random.default_rng(seed)
        for j in range(-1, rows):
            off = (s / 2) if j % 2 else 0.0
            for i in range(-1, cols):
                xs.append(i * s + off)
                ys.append(j * hh)
                tv.append(bayer[j % 4, i % 4])
        self.xs = np.array(xs, np.float64)
        self.ys = np.array(ys, np.float64)
        n = len(xs)
        self.thr = np.clip(np.array(tv) + tjit * rng.uniform(-0.5, 0.5, n) / 16 + 0.5 / 16, 0, 0.9999)
        self.jit = 1.0 + rng.normal(0, cjit, (n, 3))
        self.rnd = rng.uniform(0, 1, n)
        self.rads = s * rad * (1 + rng.normal(0, 0.035, n))
        # tiny positional wobble, hand-placed rather than machine-perfect
        self.px = self.xs + rng.normal(0, 0.18, n) * s * 0.1
        self.py = self.ys + rng.normal(0, 0.18, n) * s * 0.1
        self.ncand, self.errmul, self.chroma_w = ncand, errmul, chroma_w
        self.bead, self.ground_k, self.halo, self.expo, self.sat = bead, ground_k, halo, expo, sat

    @staticmethod
    def tonemap(x, expo=1.0, wp=3.0):
        x = x * expo
        return x * (1 + x / (wp * wp)) / (1 + x)

    def render(self, ref, emi, expo=None, glow=0.35):
        expo = self.expo if expo is None else expo
        tm = self.tonemap(ref, expo).astype(np.float32)
        # Seurat's irradiation: halos of contrast where light meets dark
        L = tm @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        Lb = gaussian_filter(L, 9)
        Ln = np.clip(L + self.halo * (L - Lb), 0, None)
        tm = tm * (Ln / np.maximum(L, 1e-4))[..., None]
        L2 = (tm @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        tm = L2 + (tm - L2) * self.sat
        tm = np.clip(tm, 0, 1)
        sb = np.stack([gaussian_filter(tm[..., c], self.s * 0.33) for c in range(3)], -1)
        cols = sample(sb, self.xs, self.ys)
        idx = knoll(cols, self.thr, self.jit, PAL_LIN, PAL_LAB, self.ncand, self.errmul, self.chroma_w)
        complements(cols, idx, self.rnd, PAL_LAB, 0.26, 0.34)
        dcol = PAL_LIN[idx]
        # ground: a dark, warm-cool underpainting showing between the dots
        g = np.stack([gaussian_filter(tm[..., c], self.s * 1.2) for c in range(3)], -1)
        gl = g @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        g = (g * 0.6 + gl[..., None] * 0.4) * self.ground_k
        canvas = np.ascontiguousarray(g.astype(np.float64))
        draw_dots(canvas, self.px, self.py, self.rads, dcol, self.bead)
        # glowing halos around light sources
        if glow > 0:
            e = self.tonemap(emi, 1.0)
            b = np.stack([gaussian_filter(e[..., c], 14) * 0.6 + gaussian_filter(e[..., c], 48) * 0.6
                          for c in range(3)], -1)
            canvas = canvas + b * glow
        return to_srgb(canvas), idx
