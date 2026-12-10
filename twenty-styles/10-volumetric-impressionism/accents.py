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
    """Rowboat silhouette against the sun path, with a small warm accent (rower's coat)."""
    cx, cy = BOAT_U * FX, BOAT_V * FX
    bob = 0.6 * math.sin(t * 1.3)
    cy += bob
    dark = (0.10, 0.08, 0.17)
    dark2 = (0.16, 0.11, 0.20)
    rim = (1.00, 0.70, 0.38)
    # reflection first (broken horizontal dashes)
    r = np.random.RandomState(3)
    for k in range(16):
        yy = cy + 7 + k * 2.6
        wob = 2.5 * math.sin(t * 2.0 + k * 0.9) + ripple_off
        length = 78 * (1 - k / 18.0) * r.uniform(0.6, 1.0)
        stroke(canvas, cx + wob + r.uniform(-6, 6), yy, length, 2.6, 0.0, 0.14, 0.11, 0.22,
               0.55 * (1 - k / 17.0), 0.0, 0.3)
    # figure reflection (smaller, darker, inverted)
    stroke(canvas, cx + 4 + 2 * math.sin(t * 2.2), cy + 22, 6, 22, 0.0, 0.17, 0.10, 0.18, 0.45, 0, 0.3)
    stroke(canvas, cx + 4 + 2 * math.sin(t * 2.2 + 1), cy + 22, 3, 18, 0.0, 0.38, 0.12, 0.10, 0.35, 0, 0.3)
    # hull: long curved crescent
    stroke(canvas, cx, cy + 2, 92, 11, 0.0, *dark, 1.0, 0.55, 0.35)
    stroke(canvas, cx - 40, cy - 1, 18, 7, -0.25, *dark, 1.0, 0.0, 0.4)     # bow lifts
    stroke(canvas, cx, cy - 3, 86, 2.2, 0.0, *rim, 0.75, 0.5, 0.4)          # gunwale rim light
    # oars resting, dipping into the water
    stroke(canvas, cx - 18, cy + 5, 54, 2.2, 0.28, *dark2, 0.95, 0.0, 0.3)
    stroke(canvas, cx + 22, cy + 6, 50, 2.2, -0.30, *dark2, 0.95, 0.0, 0.3)
    # rower, seated, face lifted toward the giant (up-right)
    fx, fy = cx + 4, cy - 14
    stroke(canvas, fx, fy, 22, 12, 1.45, 0.46, 0.12, 0.10, 1.0, 0.0, 0.35)    # coat (deep red)
    stroke(canvas, fx - 2, fy - 2, 14, 3, 1.45, 0.95, 0.40, 0.22, 0.85, 0.0, 0.3)  # sunlit edge
    stroke(canvas, fx + 2, fy + 2, 16, 5, 1.45, 0.22, 0.06, 0.08, 0.8, 0.0, 0.3)
    stroke(canvas, fx + 1, fy - 14, 9, 8.5, 0.0, 0.14, 0.09, 0.15, 1.0, 0.0, 0.35)   # head
    stroke(canvas, fx - 2, fy - 15, 4, 5, 0.0, 1.0, 0.72, 0.45, 0.8, 0.0, 0.3)  # lit face edge
    stroke(canvas, fx + 1, fy - 18.5, 13, 3.2, -0.08, 0.10, 0.08, 0.14, 1.0, 0.0, 0.4)  # hat brim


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
        stroke(canvas, x - 4.0, y + flap * 1.5, 9.0, 2.2, -0.35 - flap, *col, 0.85, 0.0, 0.3)
        stroke(canvas, x + 3.5, y + flap * 1.5, 9.0, 2.2, 0.35 + flap, *col, 0.85, 0.0, 0.3)
        stroke(canvas, x - 1.0, y, 5.5, 2.4, 0.1, *col, 0.9, 0.0, 0.3)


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
        tb = 0.55 + r.rand() * 2.6
        age = t - tb
        if age < 0:
            continue
        # foot position at birth is approximated by current-frame position history
        bu = foot_u_hist(tb) + r.uniform(-0.018, 0.018)
        bv = foot_v_hist(tb) + r.uniform(-0.004, 0.006)
        v = bv + 0.5 * 0.022 * age * age
        if v > S.VG + 0.01:
            continue
        x = bu * FX; y = v * FX
        a = 0.85 * min(1.0, age * 4)
        stroke(canvas, x, y, 2.4 + 6 * age, 2.2, math.pi / 2, 1.0, 0.86, 0.58, a, 0.0, 0.3)


_hist = {}


def foot_u_hist(tb):
    return _hist['fn'](tb)[0]


def foot_v_hist(tb):
    return _hist['fn'](tb)[1]
