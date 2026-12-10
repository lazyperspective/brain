"""Final accents painted on top: rowboat and rower, geese, sun glitter, drips."""
import math
import numpy as np
from numba import njit
import scene as S

W, H = 1080, 1920
FX = 1080.0               # full-res px per unit u


@njit(cache=True, fastmath=True)
def stroke(canvas, x, y, L, Wd, th, r, g, b, a, curv, soft):
    Hc, Wc = canvas.shape[0], canvas.shape[1]
    ha = L * 0.5; hb = Wd * 0.5
    ct = math.cos(th); st = math.sin(th)
    R = int(max(ha, hb) + 2)
    for iy in range(max(int(y) - R, 0), min(int(y) + R + 1, Hc)):
        dy = iy + 0.5 - y
        for ix in range(max(int(x) - R, 0), min(int(x) + R + 1, Wc)):
            dx = ix + 0.5 - x
            al = dx * ct + dy * st
            ac = -dx * st + dy * ct
            tt = al / ha
            ac = ac - curv * hb * (tt * tt - 0.3)
            e = tt * tt + (ac / hb) ** 2
            if e >= 1.0:
                continue
            aa = a * S.sstep(1.0, soft, e)
            canvas[iy, ix, 0] += (r - canvas[iy, ix, 0]) * aa
            canvas[iy, ix, 1] += (g - canvas[iy, ix, 1]) * aa
            canvas[iy, ix, 2] += (b - canvas[iy, ix, 2]) * aa


@njit(cache=True, fastmath=True)
def add_glow(canvas, x, y, rad, r, g, b, a):
    Hc, Wc = canvas.shape[0], canvas.shape[1]
    R = int(rad * 3)
    for iy in range(max(int(y) - R, 0), min(int(y) + R + 1, Hc)):
        for ix in range(max(int(x) - R, 0), min(int(x) + R + 1, Wc)):
            d2 = ((ix + 0.5 - x) ** 2 + (iy + 0.5 - y) ** 2) / (rad * rad)
            k = a * math.exp(-d2)
            canvas[iy, ix, 0] += r * k
            canvas[iy, ix, 1] += g * k
            canvas[iy, ix, 2] += b * k


BOAT_U, BOAT_V = 0.352, 1.400


def fill_shape(canvas, x0, y0, w, h, inside_fn, col, alpha):
    """Anti-aliased fill of an implicit 2D shape (signed distance in px, <0 inside)."""
    ix0, iy0 = int(x0), int(y0)
    yy, xx = np.mgrid[iy0:iy0 + h, ix0:ix0 + w]
    sd = inside_fn(xx + 0.5, yy + 0.5)
    a = np.clip(0.5 - sd, 0, 1)[..., None] * alpha
    reg = canvas[iy0:iy0 + h, ix0:ix0 + w]
    reg += (np.array(col) - reg) * a


def boat(canvas, t, ripple_off):
    """Rowboat side-on in the sun path; the rower (deep red coat) looks up at the giant."""
    S_ = 1.25
    cx, cy = BOAT_U * FX, BOAT_V * FX
    cy += 0.8 * math.sin(t * 1.3)
    roll = 0.015 * math.sin(t * 1.3 + 0.8)
    dark = (0.085, 0.065, 0.14)
    dark2 = (0.15, 0.10, 0.19)
    rim = (1.00, 0.72, 0.40)
    HL = 58 * S_                     # half length
    # reflection: broken horizontal dashes, darker and cooler
    r = np.random.RandomState(3)
    for k in range(14):
        yy = cy + 10 * S_ + k * 3.2
        wob = 3.0 * math.sin(t * 1.7 + k * 0.9) + ripple_off
        length = 2 * HL * (1 - k / 16.0) * r.uniform(0.55, 1.0)
        stroke(canvas, cx + wob + r.uniform(-8, 8), yy, length, 3.0, 0.0, 0.12, 0.10, 0.22,
               0.55 * (1 - k / 15.0), 0.0, 0.3)
    for k in range(6):
        stroke(canvas, cx + 10 + 2.5 * math.sin(t * 2.0 + k), cy + 22 + k * 6.0, 11 - k, 4.5, 0.0,
               0.32 if k < 4 else 0.14, 0.08, 0.12, 0.45, 0, 0.3)

    def hull(x, y):
        X = (x - cx) / HL
        Y = y - cy - X * HL * roll
        Xc = np.clip(np.abs(X), 0, 1)
        sheer = -4.5 * S_ - 7 * S_ * np.where(X < 0, Xc ** 3.0, 0.6 * Xc ** 3.0)
        bottom = 8.0 * S_ * np.clip(1 - Xc ** 2.2, 0, 1) ** 0.6 - 1.0
        d_top = sheer - Y
        d_bot = Y - bottom
        d_end = (np.abs(X) - 1.0) * HL
        return np.maximum(np.maximum(d_top, d_bot), d_end)

    fill_shape(canvas, cx - HL - 4, cy - 20 * S_, int(2 * HL + 8), int(32 * S_), hull, dark, 1.0)
    # gunwale catching the sun
    for k in range(19):
        X = -0.94 + k * 0.104
        xg = cx + X * HL
        yg = cy - 4.5 * S_ - 7 * S_ * (abs(X) ** 3 if X < 0 else 0.6 * abs(X) ** 3) + X * HL * roll
        stroke(canvas, xg, yg + 0.8, 0.22 * HL, 2.0, 0.0, *rim, 0.55, 0.0, 0.6)
    # oars resting in the rowlocks, blades in the water
    stroke(canvas, cx - 52 * S_, cy + 1 * S_, 56 * S_, 2.8, 0.30, *dark2, 0.95, 0.0, 0.3)
    stroke(canvas, cx - 76 * S_, cy + 8.5 * S_, 13 * S_, 4.8, 0.30, *dark2, 0.9, 0.0, 0.3)
    stroke(canvas, cx + 40 * S_, cy + 1 * S_, 40 * S_, 2.6, -0.32, *dark2, 0.9, 0.0, 0.3)
    # rower: seated amidships, leaning back, face lifted toward the giant
    fx, fy = cx + 6 * S_, cy - 15 * S_
    stroke(canvas, fx, fy, 24 * S_, 14 * S_, 1.32, 0.42, 0.09, 0.09, 1.0, 0.0, 0.5)     # coat
    stroke(canvas, fx - 4 * S_, fy - 1, 18 * S_, 3.5 * S_, 1.32, 0.98, 0.40, 0.20, 0.8, 0.0, 0.35)
    stroke(canvas, fx + 4 * S_, fy + 2, 18 * S_, 5 * S_, 1.32, 0.18, 0.05, 0.08, 0.8, 0.0, 0.35)
    stroke(canvas, fx - 10 * S_, fy + 3 * S_, 14 * S_, 4.2 * S_, 0.55, 0.34, 0.07, 0.08, 1.0, 0.0, 0.4)
    stroke(canvas, fx + 1.5 * S_, fy - 15 * S_, 9.5 * S_, 9.5 * S_, 0.0, 0.13, 0.08, 0.14, 1.0, 0.0, 0.45)
    stroke(canvas, fx - 2.0 * S_, fy - 16 * S_, 3.6 * S_, 5.5 * S_, 0.3, 1.0, 0.74, 0.48, 0.8, 0.0, 0.35)
    stroke(canvas, fx + 2.0 * S_, fy - 19.5 * S_, 14 * S_, 3.2 * S_, -0.3, 0.10, 0.07, 0.13, 1.0, 0.0, 0.5)
    stroke(canvas, fx + 3.0 * S_, fy - 22 * S_, 8 * S_, 5 * S_, -0.3, 0.10, 0.07, 0.13, 1.0, 0.0, 0.5)


def geese(canvas, t):
    """A small skein crossing the sky, giving scale to the giant."""
    lead_u = 0.86 - 0.030 * t
    lead_v = 0.470 + 0.004 * t
    offs = [(0, 0), (0.022, -0.010), (0.044, -0.019), (0.066, -0.027), (0.021, 0.010),
            (0.042, 0.019), (0.064, 0.026), (0.086, 0.034)]
    for k, (du, dv) in enumerate(offs):
        x = (lead_u + du) * FX; y = (lead_v + dv) * FX
        ph = t * 3.1 + k * 0.7
        flap = 0.55 * math.sin(ph)
        col = (0.20, 0.20, 0.32)
        stroke(canvas, x - 5.0, y + flap * 2.0, 11.0, 2.6, -0.35 - flap, *col, 0.9, 0.0, 0.3)
        stroke(canvas, x + 4.5, y + flap * 2.0, 11.0, 2.6, 0.35 + flap, *col, 0.9, 0.0, 0.3)
        stroke(canvas, x - 1.5, y, 7.0, 2.8, 0.1, *col, 0.95, 0.0, 0.3)


class Glitter:
    def __init__(self, n=1600):
        r = np.random.RandomState(11)
        self.v = S.VH + 0.01 + 0.48 * r.rand(n) ** 1.6
        self.su = r.randn(n)
        self.L = r.uniform(4, 15, n)
        self.f = r.uniform(0.4, 1.4, n)
        self.ph = r.rand(n)
        self.c = r.rand(n)

    def draw(self, canvas, t, su, aGmask_full):
        dv = self.v - S.VE
        width = 0.010 + 0.10 * dv
        u = su + self.su * width
        for k in range(self.v.size):
            x = u[k] * FX; y = self.v[k] * FX
            if x < 0 or x >= W or y >= H:
                continue
            tw = max(0.0, math.sin(2 * math.pi * (t * self.f[k] + self.ph[k]))) ** 3
            fall = math.exp(-abs(self.su[k]) * 0.8) * math.exp(-(self.v[k] - S.VH) / 0.25)
            a = tw * fall * 0.85
            if a < 0.03:
                continue
            Lk = self.L[k] * (0.5 + 1.2 * dv[k])
            if self.c[k] < 0.55:
                col = (1.0, 0.92, 0.70)
            elif self.c[k] < 0.85:
                col = (1.0, 0.70, 0.40)
            else:
                col = (1.0, 0.60, 0.55)
            stroke(canvas, x, y, Lk, 2.0 + 1.6 * dv[k], 0.0, *col, a, 0.0, 0.3)


def drips(canvas, t, foot_u, foot_v, lift, T_PLANT):
    """Golden droplets falling from the lifted foot."""
    r = np.random.RandomState(21)
    for k in range(60):
        tb = 0.9 + r.rand() * 2.0
        age = t - tb
        if age < 0:
            continue
        # foot position at birth is approximated by current-frame position history
        bu = foot_u_hist(tb) + r.uniform(-0.018, 0.018)
        bv = foot_v_hist(tb) + r.uniform(-0.004, 0.006)
        v = bv + 0.5 * 0.06 * age * age
        if v > S.VG + 0.005 or bv > S.VG - 0.03:
            continue
        x = bu * FX; y = v * FX
        a = 0.85 * min(1.0, age * 4)
        stroke(canvas, x, y, 2.4 + 6 * age, 2.2, math.pi / 2, 1.0, 0.86, 0.58, a, 0.0, 0.3)


_hist = {}


def foot_u_hist(tb):
    return _hist['fn'](tb)[0]


def foot_v_hist(tb):
    return _hist['fn'](tb)[1]
