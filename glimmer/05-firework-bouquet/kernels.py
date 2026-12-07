"""Numba drawing kernels: additive gaussian splats, strokes, star flares, discs."""
import math
import numpy as np
from numba import njit


@njit(cache=True, fastmath=True)
def splat(buf, x, y, s, r, g, b):
    H, W = buf.shape[0], buf.shape[1]
    rad = int(3.0 * s + 1.0)
    ix = int(x + 0.5)
    iy = int(y + 0.5)
    if ix + rad < 0 or ix - rad >= W or iy + rad < 0 or iy - rad >= H:
        return
    inv = 1.0 / (2.0 * s * s)
    for yy in range(max(0, iy - rad), min(H, iy + rad + 1)):
        dy = yy - y
        for xx in range(max(0, ix - rad), min(W, ix + rad + 1)):
            dx = xx - x
            w = math.exp(-(dx * dx + dy * dy) * inv)
            buf[yy, xx, 0] += r * w
            buf[yy, xx, 1] += g * w
            buf[yy, xx, 2] += b * w


@njit(cache=True, fastmath=True)
def splats(buf, xs, ys, ss, cols):
    for i in range(xs.shape[0]):
        splat(buf, xs[i], ys[i], ss[i], cols[i, 0], cols[i, 1], cols[i, 2])


@njit(cache=True, fastmath=True)
def strokes(buf, xs, ys, ws, cols, offs):
    """Polylines. offs[k]..offs[k+1] index points of polyline k.
    cols are per-point intensity*colour per unit length."""
    for k in range(offs.shape[0] - 1):
        a = offs[k]
        bnd = offs[k + 1]
        for i in range(a, bnd - 1):
            x0 = xs[i]; y0 = ys[i]; x1 = xs[i + 1]; y1 = ys[i + 1]
            L = math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2)
            n = int(L / 0.6) + 1
            step = L / n
            for j in range(n):
                t = (j + 0.5) / n
                x = x0 + (x1 - x0) * t
                y = y0 + (y1 - y0) * t
                w = ws[i] + (ws[i + 1] - ws[i]) * t
                r = (cols[i, 0] + (cols[i + 1, 0] - cols[i, 0]) * t) * step
                g = (cols[i, 1] + (cols[i + 1, 1] - cols[i, 1]) * t) * step
                b = (cols[i, 2] + (cols[i + 1, 2] - cols[i, 2]) * t) * step
                nw = 1.0 / (6.2832 * w * w) * 2.5066 * w  # 1/(sqrt(2pi) w): line density
                splat(buf, x, y, w, r * nw, g * nw, b * nw)


@njit(cache=True, fastmath=True)
def flare(buf, x, y, inten, L, narms, ang, r, g, b, fringe):
    """Star-filter flare: thin tapered arms + core + halo, chromatic fringe."""
    # core and halo
    splat(buf, x, y, 0.9, r * inten * 1.2, g * inten * 1.2, b * inten * 1.2)
    splat(buf, x, y, 2.2, r * inten * 0.22, g * inten * 0.22, b * inten * 0.22)
    hs = 4.0 + L * 0.12
    splat(buf, x, y, hs, r * inten * 0.035, g * inten * 0.035, b * inten * 0.035)
    for k in range(narms):
        th = ang + k * (2.0 * math.pi / narms)
        # alternate arm lengths for 6/8 point stars
        Lk = L
        if narms > 4 and (k % 2 == 1):
            Lk = L * 0.55
        ca = math.cos(th); sa = math.sin(th)
        n = int(Lk / 0.7) + 1
        for j in range(1, n):
            s = j * 0.7
            u = s / Lk
            fall = (1.0 - u)
            fall = fall * fall * fall
            wid = 0.55 + 0.25 * (1.0 - u)
            px = x + ca * s; py = y + sa * s
            # chromatic: red reaches further, blue shorter; slight lateral shift
            ur = s / (Lk * (1.0 + fringe))
            ub = s / (Lk * (1.0 - fringe))
            fr = max(0.0, 1.0 - ur); fr = fr * fr * fr
            fb = max(0.0, 1.0 - ub); fb = fb * fb * fb
            sc = inten * 0.42
            splat(buf, px, py, wid, r * fr * sc, g * fall * sc, b * fb * sc)


@njit(cache=True, fastmath=True)
def flares(buf, xs, ys, ints, Ls, narms, angs, cols, fringe):
    for i in range(xs.shape[0]):
        flare(buf, xs[i], ys[i], ints[i], Ls[i], narms[i], angs[i],
              cols[i, 0], cols[i, 1], cols[i, 2], fringe[i])


@njit(cache=True, fastmath=True)
def bokeh(buf, x, y, rad, r, g, b, blades, rot):
    """Out-of-focus disc: polygonal aperture, soft edge, brighter rim."""
    H, W = buf.shape[0], buf.shape[1]
    R = int(rad + 3)
    ix = int(x); iy = int(y)
    cosb = math.cos(math.pi / blades)
    for yy in range(max(0, iy - R), min(H, iy + R + 1)):
        dy = yy - y
        for xx in range(max(0, ix - R), min(W, ix + R + 1)):
            dx = xx - x
            d = math.sqrt(dx * dx + dy * dy)
            if d > rad + 3:
                continue
            th = math.atan2(dy, dx) - rot
            seg = 2.0 * math.pi / blades
            a = (th % seg) - seg * 0.5
            # polygon radius at this angle
            pr = rad * cosb / math.cos(a)
            e = (pr - d) / 4.0
            if e < -3.0:
                continue
            cov = 1.0 / (1.0 + math.exp(-e * 2.0))
            rim = 0.55 + 0.6 * (d / rad) ** 5 + 0.06 * math.cos(d / rad * 9.0)
            w = cov * rim
            buf[yy, xx, 0] += r * w
            buf[yy, xx, 1] += g * w
            buf[yy, xx, 2] += b * w
