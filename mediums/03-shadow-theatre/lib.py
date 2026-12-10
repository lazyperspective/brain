"""Shared helpers: noise, curves, leather-part canvas, warping."""
import numpy as np
import numba
from contextlib import contextmanager
from PIL import Image, ImageDraw, ImageChops
from scipy import ndimage as ndi

W, H = 1080, 1920

# --------------------------------------------------------------------------- noise

def fbm(shape, seed, beta=2.0, fmin=0.0, fmax=0.5):
    """Power-law (1/f^beta) Gaussian noise via FFT, unit std."""
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(shape).astype(np.float32)
    F = np.fft.rfft2(n)
    fy = np.fft.fftfreq(shape[0])[:, None]
    fx = np.fft.rfftfreq(shape[1])[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    F *= f ** (-beta / 2.0)
    F[(f < fmin) | (f > fmax)] = 0
    F[0, 0] = 0
    r = np.fft.irfft2(F, s=shape).astype(np.float32)
    r /= (r.std() + 1e-9)
    return r


def loopnoise(t, seed, kmin, kmax, period=5.0, slope=0.5):
    """Periodic 1-D noise in t (loops with `period`), unit-ish amplitude."""
    rng = np.random.default_rng(seed)
    ks = np.arange(kmin, kmax + 1)
    amp = ks.astype(float) ** (-slope) * rng.uniform(0.5, 1.0, len(ks))
    ph = rng.uniform(0, 2 * np.pi, len(ks))
    amp /= np.sqrt((amp ** 2).sum() / 2)
    return float((amp * np.sin(2 * np.pi * ks * t / period + ph)).sum())

# --------------------------------------------------------------------------- curves

def cr(pts, n=10, closed=False):
    """Catmull-Rom spline through points."""
    P = np.asarray(pts, float)
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    if not closed:
        out.append(P[-2][None])
    return np.vstack(out)


def resample(path, step):
    path = np.asarray(path, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
    n = max(2, int(d[-1] / step) + 1)
    s = np.linspace(0, d[-1], n)
    return np.c_[np.interp(s, d, path[:, 0]), np.interp(s, d, path[:, 1])]


def normals(path):
    path = np.asarray(path, float)
    g = np.gradient(path, axis=0)
    g /= (np.hypot(g[:, 0], g[:, 1])[:, None] + 1e-9)
    return np.c_[-g[:, 1], g[:, 0]]


def ribbon(path, w0, w1=None, prof=None):
    """Variable-width stroke polygon along path. widths are full widths."""
    path = np.asarray(path, float)
    n = len(path)
    if w1 is None:
        w1 = w0
    s = np.linspace(0, 1, n)
    w = w0 + (w1 - w0) * s if prof is None else prof(s)
    N = normals(path)
    left = path + N * (w[:, None] / 2)
    right = path - N * (w[:, None] / 2)
    return np.vstack([left, right[::-1]])


def offset(path, d):
    return np.asarray(path, float) + normals(path) * d


def spiral(c, r0, r1, a0, a1, n=80):
    a = np.radians(np.linspace(a0, a1, n))
    r = np.linspace(r0, r1, n)
    return np.c_[c[0] + r * np.cos(a), c[1] + r * np.sin(a)]


def arc(c, r, a0, a1, n=40):
    return spiral(c, r, r, a0, a1, n)


def rot(pts, c, deg):
    a = np.radians(deg)
    ca, sa = np.cos(a), np.sin(a)
    p = np.asarray(pts, float) - c
    return np.c_[p[:, 0] * ca - p[:, 1] * sa, p[:, 0] * sa + p[:, 1] * ca] + c

# --------------------------------------------------------------------------- leather part

HIDE = np.array([0.56, 0.37, 0.21], np.float32)
DYES = {
    'red':     np.array([0.94, 0.12, 0.05], np.float32),
    'saffron': np.array([1.00, 0.76, 0.18], np.float32),
    'jade':    np.array([0.09, 0.66, 0.34], np.float32),
    'indigo':  np.array([0.08, 0.32, 0.95], np.float32),
    'ink':     np.array([0.030, 0.018, 0.012], np.float32),
}
DYE_NAMES = list(DYES)


class Part:
    """A flat piece of dyed, punched leather, drawn at supersampling `ss` in
    rest-pose screen coordinates inside `box`."""

    def __init__(self, name, box, ss=3, seed=0):
        self.name = name
        x0, y0, x1, y1 = box
        self.x0, self.y0 = float(x0), float(y0)
        self.w, self.h = int(x1 - x0), int(y1 - y0)
        self.ss = ss
        self.seed = seed
        self.layers = {}
        self.lift = None      # local (h,w) map 0..1 of how far a region lifts off the screen
        self.T = None

    # -- basic drawing
    @property
    def size(self):
        return (self.w * self.ss, self.h * self.ss)

    def L(self, name):
        if name not in self.layers:
            self.layers[name] = Image.new('L', self.size, 0)
        return self.layers[name]

    def tp(self, pts):
        s = self.ss
        return [((x - self.x0) * s, (y - self.y0) * s) for x, y in np.asarray(pts, float)]

    def _draw(self, d, kind, args, v):
        s = self.ss
        if kind == 'poly':
            d.polygon(self.tp(args[0]), fill=v)
        elif kind == 'circle':
            (cx, cy), r = args[0], args[1]
            ry = args[2] if len(args) > 2 else r
            cx, cy = (cx - self.x0) * s, (cy - self.y0) * s
            d.ellipse([cx - r * s, cy - ry * s, cx + r * s, cy + ry * s], fill=v)
        elif kind == 'line':
            pts, w = args[0], args[1]
            d.line(self.tp(pts), fill=v, width=max(1, int(round(w * s))), joint='curve')
            # round caps
            if w * s >= 3:
                for p in (pts[0], pts[-1]):
                    cx, cy = (p[0] - self.x0) * s, (p[1] - self.y0) * s
                    r = w * s / 2
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=v)
        elif kind == 'rib':
            d.polygon(self.tp(ribbon(*args)), fill=v)

    def add(self, layer, kind, *args, v=255):
        self._draw(ImageDraw.Draw(self.L(layer)), kind, args, v)

    def paint(self, color, kind, *args):
        """Paint dye `color` (erasing other dyes) on a shape."""
        for c in DYE_NAMES:
            self._draw(ImageDraw.Draw(self.L(c)), kind, args, 255 if c == color else 0)

    def region(self, kind, *args):
        m = Image.new('L', self.size, 0)
        self._draw(ImageDraw.Draw(m), kind, args, 255)
        return m

    @contextmanager
    def clip(self, layer, mask, erase=False):
        """Draw a pattern into a temp layer; it's clipped by `mask` then merged."""
        tmp = Image.new('L', self.size, 0)
        d = ImageDraw.Draw(tmp)
        yield (lambda kind, *a: self._draw(d, kind, a, 255))
        if mask is not None:
            tmp = ImageChops.multiply(tmp, mask)
        if erase:
            self.layers[layer] = ImageChops.subtract(self.L(layer), tmp)
        else:
            self.layers[layer] = ImageChops.lighter(self.L(layer), tmp)

    def paint_mask(self, color, mask):
        for c in DYE_NAMES:
            if c == color:
                self.layers[c] = ImageChops.lighter(self.L(c), mask)
            else:
                self.layers[c] = ImageChops.subtract(self.L(c), mask)

    def merge(self, layer, mask, erase=False):
        if erase:
            self.layers[layer] = ImageChops.subtract(self.L(layer), mask)
        else:
            self.layers[layer] = ImageChops.lighter(self.L(layer), mask)

    def np(self, layer):
        return np.asarray(self.L(layer)) > 127

    def from_np(self, arr):
        return Image.fromarray((arr.astype(np.uint8) * 255))

    def wob(self, amp=0.3, seed=0):
        """Smooth multiplicative noise at supersampled res (for hand-painted line widths)."""
        h, w = self.h // 4 + 2, self.w // 4 + 2
        n = fbm((h, w), self.seed * 13 + seed + 99, 2.4)
        n = ndi.zoom(n, (self.h * self.ss / h, self.w * self.ss / w), order=1)[:self.h * self.ss, :self.w * self.ss]
        out = np.ones((self.h * self.ss, self.w * self.ss), np.float32)
        out[:n.shape[0], :n.shape[1]] = 1 + amp * n
        return out

    def dist_inside(self, layer='leather'):
        """Distance (in screen px) from the edge, inside the silhouette."""
        return ndi.distance_transform_edt(self.np(layer)).astype(np.float32) / self.ss

    # -- finalize to a transmission map
    def finalize(self, thick_amp=0.10, grain=0.06):
        size = (self.w, self.h)

        # hand-cut wobble: displace every layer by the same small smooth field
        S_ = self.ss
        sd0 = self.seed * 101 + 5
        dxl = fbm((self.h, self.w), sd0, 1.6, fmin=0.02, fmax=0.25)
        dyl = fbm((self.h, self.w), sd0 + 1, 1.6, fmin=0.02, fmax=0.25)
        dx = ndi.zoom(dxl, S_, order=1) * 0.35 * S_
        dy = ndi.zoom(dyl, S_, order=1) * 0.35 * S_
        yy, xx = np.mgrid[0:self.h * S_, 0:self.w * S_].astype(np.float32)
        coords = np.array([yy + dy[:yy.shape[0], :yy.shape[1]], xx + dx[:yy.shape[0], :yy.shape[1]]])
        del yy, xx, dx, dy
        for k in list(self.layers):
            a = np.asarray(self.layers[k])
            self.layers[k] = Image.fromarray(ndi.map_coordinates(a, coords, order=1, mode='nearest'))
        del coords

        def get(n):
            if n not in self.layers:
                return np.zeros((self.h, self.w), np.float32)
            return np.asarray(self.layers[n].resize(size, Image.BOX), np.float32) / 255.0

        leather = get('leather')
        hole = get('hole')
        Lm = np.clip(leather - hole, 0, 1)
        sd = self.seed * 101 + 7
        n_low = fbm((self.h, self.w), sd, 2.6)
        n_mid = fbm((self.h, self.w), sd + 1, 1.6)
        rr = np.random.default_rng(sd + 2).standard_normal((self.h, self.w)).astype(np.float32)
        n_fib = ndi.gaussian_filter(rr, (0.6, 3.5)) + ndi.gaussian_filter(rr, (3.0, 0.7))
        n_fib = 0.6 * n_fib / (n_fib.std() + 1e-9) + 0.4 * fbm((self.h, self.w), sd + 3, 1.0)
        # dyes: uneven absorption
        Tc = np.zeros((self.h, self.w, 3), np.float32)
        wsum = np.zeros((self.h, self.w), np.float32)
        for i, c in enumerate(DYE_NAMES):
            wgt = np.clip(get(c), 0, 1)
            if c == 'ink':
                continue
            if wgt.any():
                rs = np.random.default_rng(sd + 30 + i).standard_normal((self.h, self.w)).astype(np.float32)
                ang = (sd * 37 + i * 53) % 180
                st = ndi.rotate(ndi.gaussian_filter(ndi.rotate(rs, ang, reshape=False, order=1), (1.5, 14)), -ang, reshape=False, order=1)
                st /= st.std() + 1e-9
                strength = 1.0 + 0.20 * fbm((self.h, self.w), sd + 10 + i, 2.2) + 0.08 * st
            else:
                strength = 1.0
            Tc += wgt[..., None] * DYES[c][None, None, :] ** np.clip(strength, 0.4, 2)[..., None]
            wsum += wgt
        wsum = np.clip(wsum, 0, 1)
        Tc += (1 - wsum)[..., None] * 1.0
        Tc *= HIDE[None, None, :]
        veins = np.clip(1 - np.abs(fbm((self.h, self.w), sd + 4, 1.8)) * 3.0, 0, 1) ** 3
        thick = 1.0 + 0.05 * n_low + 0.03 * n_mid + 0.06 * veins
        Tc = Tc ** np.clip(thick, 0.5, 2.0)[..., None]
        Tc *= np.clip(1 + thick_amp * n_low + 0.05 * n_mid - 0.10 * veins, 0.5, 1.6)[..., None]
        Tc *= (1.0 + grain * n_fib)[..., None]
        ink = np.clip(get('ink'), 0, 1)
        Tc = Tc * (1 - ink[..., None]) + ink[..., None] * DYES['ink'] * (1 + 0.5 * n_mid[..., None] * 0.3)
        # cut edges burnished / thicker
        e = ndi.gaussian_filter(Lm, 1.0)
        edge = np.clip((Lm - e) * 3.0, 0, 1)
        Tc *= (1 - 0.30 * edge)[..., None]
        Tc = np.clip(Tc, 0.0, 1.0)
        self.T = (1 - Lm[..., None] * (1 - Tc)).astype(np.float32)
        self.cov = Lm.astype(np.float32)
        self.layers = {}
        return self

# --------------------------------------------------------------------------- warping

@numba.njit(cache=True, fastmath=True)
def warp3(src, out, ox, oy, a, b, c, d, e, f, border):
    """out[y,x] = bilinear(src, local(ox+x, oy+y)); local = (a X + b Y + c, d X + e Y + f)."""
    h, w = src.shape[0], src.shape[1]
    nc = src.shape[2]
    for yy in range(out.shape[0]):
        Y = oy + yy + 0.5
        for xx in range(out.shape[1]):
            X = ox + xx + 0.5
            u = a * X + b * Y + c - 0.5
            v = d * X + e * Y + f - 0.5
            if u < -1 or v < -1 or u > w or v > h:
                for k in range(nc):
                    out[yy, xx, k] = border
                continue
            iu = int(np.floor(u)); iv = int(np.floor(v))
            fu = u - iu; fv = v - iv
            for k in range(nc):
                acc = 0.0
                for dy in range(2):
                    for dx in range(2):
                        x = iu + dx; y = iv + dy
                        wt = (fu if dx else 1 - fu) * (fv if dy else 1 - fv)
                        if x < 0 or y < 0 or x >= w or y >= h:
                            acc += wt * border
                        else:
                            acc += wt * src[y, x, k]
                out[yy, xx, k] = acc


@numba.njit(cache=True, fastmath=True)
def rod_draw(acc, x0, y0, x1, y1, width, s0, k, dark):
    """Multiply acc by the soft shadow of a thin rod going from (x0,y0) (touching
    the screen) to (x1,y1) (far from the screen): blur grows along it."""
    H, W = acc.shape[0], acc.shape[1]
    L = np.hypot(x1 - x0, y1 - y0) + 1e-6
    dx = (x1 - x0) / L; dy = (y1 - y0) / L
    smax = s0 + k * L
    pad = 3.5 * smax + width
    xa = int(max(0, min(x0, x1) - pad)); xb = int(min(W, max(x0, x1) + pad))
    ya = int(max(0, min(y0, y1) - pad)); yb = int(min(H, max(y0, y1) + pad))
    for y in range(ya, yb):
        for x in range(xa, xb):
            px = x + 0.5 - x0; py = y + 0.5 - y0
            t = px * dx + py * dy
            if t < -2 or t > L:
                continue
            tt = max(t, 0.0)
            dist = abs(px * dy - py * dx)
            sg = s0 + k * tt
            core = width / (sg * 2.5066 + width)
            o = dark * core * np.exp(-dist * dist / (2 * (sg * sg + width * width / 12)))
            if t < 0:
                o *= max(0.0, 1 + t / 2)
            for c in range(3):
                acc[y, x, c] *= 1 - o
