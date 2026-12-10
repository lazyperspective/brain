"""Per-pixel fractal poppy: four ruffled petals whose rims are Weierstrass sums."""
import math
import numpy as np
from numba import njit


@njit(cache=True, inline='always')
def _ss(a, b, x):
    t = (x - a) / (b - a)
    if t < 0: t = 0.0
    if t > 1: t = 1.0
    return t * t * (3 - 2 * t)


@njit(cache=True)
def draw_poppy(canvas, height, cx, cy, R, squash, rot, seed, bright, alpha):
    H, W, _ = canvas.shape
    ext = R * 1.45
    x0 = max(0, int(cx - ext)); x1 = min(W, int(cx + ext) + 2)
    y0 = max(0, int(cy - ext)); y1 = min(H, int(cy + ext) + 2)
    cr = math.cos(rot); sr = math.sin(rot)
    # petal params
    pa = np.empty(4); po = np.empty(4); pr = np.empty(4); ph = np.empty((4, 6))
    base = seed * 6.2831
    for k in range(4):
        pa[k] = base + k * 1.5708 + (math.sin(seed * 31.7 + k * 7.1)) * 0.25
        po[k] = 0.36 + 0.05 * math.sin(seed * 11.3 + k * 3.3)
        pr[k] = 0.66 + 0.06 * math.sin(seed * 5.9 + k * 9.7)
        for j in range(6):
            v = math.sin(seed * 91.3 + k * 17.1 + j * 4.7) * 43758.5
            ph[k, j] = (v - math.floor(v)) * 6.2831
    # draw order: petals whose centre is up-screen (far side) first
    order = np.argsort(np.array([math.sin(pa[k]) for k in range(4)]))
    inv = 1.0 / R
    for y in range(y0, y1):
        for x in range(x0, x1):
            dx = (x + 0.5 - cx); dy = (y + 0.5 - cy)
            u = (dx * cr + dy * sr) * inv
            v = (-dx * sr + dy * cr) * inv / squash
            rho = math.sqrt(u * u + v * v)
            if rho > 1.45:
                continue
            col_r = 0.0; col_g = 0.0; col_b = 0.0; a = 0.0
            under_edge = 0.0
            for oi in range(4):
                k = order[oi]
                pcx = math.cos(pa[k]) * po[k]
                pcy = math.sin(pa[k]) * po[k]
                qx = u - pcx; qy = v - pcy
                qd = math.sqrt(qx * qx + qy * qy)
                phi = math.atan2(qy, qx)
                ruf = 0.0
                amp = 0.085
                fr = 3.0
                for j in range(6):
                    ruf += amp * math.sin(fr * phi + ph[k, j])
                    amp *= 0.55
                    fr *= 2.0
                # broader at the outer end: shift boundary outward along petal axis
                ax = math.cos(phi - pa[k])
                bound = pr[k] * (1.0 + ruf) * (0.88 + 0.14 * ax)
                e = (bound - qd) * R * squash + 0.5
                if e <= 0:
                    continue
                if e > 1: e = 1.0
                t = rho
                rim = qd / bound
                # colour: crimson heart -> vermilion -> glowing orange rim
                r_ = 0.58 + 0.38 * _ss(0.05, 0.55, t)
                g_ = 0.05 + 0.20 * _ss(0.15, 0.7, t)
                b_ = 0.07 + 0.03 * _ss(0.1, 0.6, t)
                gl = _ss(0.55, 1.0, rim)
                r_ += (1.0 - r_) * 0.55 * gl
                g_ += (0.48 - g_) * 0.55 * gl
                b_ += (0.20 - b_) * 0.4 * gl
                # far petals in shade, near petals lit
                side = math.sin(pa[k])
                lit = 0.92 + 0.15 * side + 0.12 * (-math.cos(pa[k] + 0.6))
                # veins
                ang = math.atan2(v, u)
                vein = 0.93 + 0.07 * math.sin(ang * 46.0 + seed * 3.0)
                lit *= vein
                # basal blotch
                bl = 1.0 - _ss(0.13, 0.30, t)
                r_ = r_ * (1 - bl) + 0.10 * bl
                g_ = g_ * (1 - bl) + 0.02 * bl
                b_ = b_ * (1 - bl) + 0.07 * bl
                # crease where this petal overlaps an earlier one
                if a > 0.5 and (bound - qd) * R * squash < 1.6:
                    lit *= 0.62
                nr = min(1.0, r_ * lit * bright); ng = min(1.0, g_ * lit * bright); nb = min(1.0, b_ * lit * bright)
                col_r = col_r * (1 - e) + nr * e
                col_g = col_g * (1 - e) + ng * e
                col_b = col_b * (1 - e) + nb * e
                a = a + (1 - a) * e
            # seed pod and stamens
            if rho < 0.30:
                if rho < 0.12:
                    ang = math.atan2(v, u)
                    ray = 0.5 + 0.5 * math.cos(ang * 8.0 + seed)
                    pr_ = 0.36 - 0.12 * ray + 0.10 * (-(u + v))
                    pg = 0.42 - 0.10 * ray + 0.10 * (-(u + v))
                    pb = 0.30 - 0.05 * ray
                    e = min(1.0, (0.12 - rho) * R * squash + 0.5)
                    col_r = col_r * (1 - e) + pr_ * e
                    col_g = col_g * (1 - e) + pg * e
                    col_b = col_b * (1 - e) + pb * e
                    a = a + (1 - a) * e
                elif rho < 0.24:
                    ang = math.atan2(v, u)
                    st = 0.5 + 0.5 * math.sin(ang * 23.0 + seed * 5.0)
                    if st > 0.45:
                        col_r = col_r * 0.3 + 0.08 * 0.7
                        col_g = col_g * 0.3 + 0.04 * 0.7
                        col_b = col_b * 0.3 + 0.10 * 0.7
            if a <= 0:
                continue
            a *= alpha
            canvas[y, x, 0] = canvas[y, x, 0] * (1 - a) + col_r * a
            canvas[y, x, 1] = canvas[y, x, 1] * (1 - a) + col_g * a
            canvas[y, x, 2] = canvas[y, x, 2] * (1 - a) + col_b * a
            height[y, x] = height[y, x] * (1 - a) + a * (0.9 + 0.3 * (1 - rho))
