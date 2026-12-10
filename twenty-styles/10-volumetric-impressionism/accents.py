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


def boat(canvas, t, ripple_off):
    """Rowboat silhouette in the sun path; the rower (deep red coat) looks up at the giant."""
    cx, cy = BOAT_U * FX, BOAT_V * FX
    cy += 0.7 * math.sin(t * 1.3)
    roll = 0.012 * math.sin(t * 1.3 + 0.8)
    dark = (0.09, 0.07, 0.15)
    dark2 = (0.15, 0.10, 0.19)
    rim = (1.00, 0.72, 0.40)
    # reflection: broken horizontal dashes, darker and cooler
    r = np.random.RandomState(3)
    for k in range(14):
        yy = cy + 9 + k * 3.0
        wob = 3.0 * math.sin(t * 1.7 + k * 0.9) + ripple_off
        length = 104 * (1 - k / 16.0) * r.uniform(0.55, 1.0)
        stroke(canvas, cx + wob + r.uniform(-8, 8), yy, length, 3.0, 0.0, 0.12, 0.10, 0.22,
               0.55 * (1 - k / 15.0), 0.0, 0.3)
    for k in range(5):
        stroke(canvas, cx + 6 + 2.5 * math.sin(t * 2.0 + k), cy + 18 + k * 5.5, 9 - k, 4.0, 0.0,
               0.30 if k < 3 else 0.14, 0.08, 0.12, 0.45, 0, 0.3)
    # hull: shallow banana shape, sheer rising to bow (left) and stern (right)
    stroke(canvas, cx, cy + 3, 112, 12, roll, *dark, 1.0, 1.1, 0.4)
    stroke(canvas, cx, cy + 6, 96, 8, roll, *dark, 1.0, 0.6, 0.4)
    stroke(canvas, cx - 50, cy - 2, 20, 6, -0.35 + roll, *dark, 1.0, 0.0, 0.45)
    stroke(canvas, cx + 52, cy - 1, 16, 6, 0.30 + roll, *dark, 1.0, 0.0, 0.45)
    stroke(canvas, cx - 2, cy - 2.5, 104, 2.4, roll, *rim, 0.8, 1.2, 0.4)     # gunwale catching the sun
    # oars resting across the gunwales, blades in the water
    stroke(canvas, cx - 30, cy + 7, 66, 2.4, 0.22, *dark2, 0.95, 0.0, 0.3)
    stroke(canvas, cx - 62, cy + 14, 10, 4, 0.22, *dark2, 0.9, 0.0, 0.3)
    stroke(canvas, cx + 30, cy + 7, 60, 2.4, -0.24, *dark2, 0.95, 0.0, 0.3)
    # rower seated aft of centre, leaning back, face lifted up-left to the giant
    fx, fy = cx + 10, cy - 13
    stroke(canvas, fx, fy, 26, 15, 1.40, 0.40, 0.09, 0.09, 1.0, 0.0, 0.45)       # coat
    stroke(canvas, fx - 4, fy - 1, 20, 4, 1.40, 0.95, 0.38, 0.20, 0.85, 0.0, 0.35)   # sunlit edge
    stroke(canvas, fx + 4, fy + 2, 20, 6, 1.40, 0.18, 0.05, 0.08, 0.8, 0.0, 0.35)
    stroke(canvas, fx - 9, fy + 2, 13, 4.5, 0.50, 0.32, 0.07, 0.08, 1.0, 0.0, 0.35)  # arm on the oar
    stroke(canvas, fx - 1, fy - 17, 10, 10, 0.0, 0.13, 0.08, 0.14, 1.0, 0.0, 0.4)    # head
    stroke(canvas, fx - 4.5, fy - 18, 4, 6, 0.3, 1.0, 0.74, 0.48, 0.85, 0.0, 0.3)    # lit face
    stroke(canvas, fx, fy - 21.5, 15, 3.4, -0.25, 0.10, 0.07, 0.13, 1.0, 0.0, 0.45)  # hat brim
    stroke(canvas, fx + 1, fy - 24, 8, 5, -0.25, 0.10, 0.07, 0.13, 1.0, 0.0, 0.45)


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
        self.v = S.VH + 0.01 + (1.777 - S.VH) * r.rand(n) ** 1.4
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
            fall = math.exp(-abs(self.su[k]) * 0.8) * (0.5 + 0.5 * math.exp(-(self.v[k] - S.VH) / 0.35))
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
