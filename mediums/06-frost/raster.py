import numpy as np, numba as nb, math


@nb.njit(cache=True)
def raster(T, FID, x0, y0, x1, y1, w, fid, scale, hscale):
    """Max-composite rounded ridges (ice height) for each segment.
    scale[k] multiplies width (0 = invisible); hscale multiplies height."""
    Hh, Ww = T.shape
    for k in range(x0.shape[0]):
        s = scale[k]
        if s <= 0.02:
            continue
        r = 0.5 * w[k] * s
        R = r + 0.65
        hgt = w[k] * s * hscale[k]
        ax = x0[k]; ay = y0[k]; bx = x1[k]; by = y1[k]
        dx = bx - ax; dy = by - ay
        l2 = dx * dx + dy * dy + 1e-9
        xa = int(min(ax, bx) - R - 1); xb = int(max(ax, bx) + R + 2)
        ya = int(min(ay, by) - R - 1); yb = int(max(ay, by) + R + 2)
        if xa < 0: xa = 0
        if ya < 0: ya = 0
        if xb > Ww: xb = Ww
        if yb > Hh: yb = Hh
        for yy in range(ya, yb):
            for xx in range(xa, xb):
                px = xx + 0.5 - ax; py = yy + 0.5 - ay
                t = (px * dx + py * dy) / l2
                if t < 0: t = 0.0
                if t > 1: t = 1.0
                ex = px - dx * t; ey = py - dy * t
                d2 = ex * ex + ey * ey
                if d2 < R * R:
                    h = hgt * math.sqrt(1.0 - d2 / (R * R))
                    if h > T[yy, xx]:
                        T[yy, xx] = h
                        FID[yy, xx] = fid[k]
