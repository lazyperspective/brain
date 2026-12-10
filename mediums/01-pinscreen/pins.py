"""Alexeieff-Parker pinscreen renderer.

A white matte board pierced by a staggered grid of steel pins. Each pin sticks
out of the board by some amount; a single low raking lamp throws its shadow
across the board. Tone = how much of the board is covered by shadow, so the
picture is set only by pin extensions. Rendered at SS x supersampling, then
averaged down. All lengths here are *shadow lengths* on the board (pin height
/ tan(elevation)), in supersampled pixels.
"""
import numpy as np
import numba as nb

W, H = 1080, 1920
P = 3.0            # pin pitch in output px  (360 x 739 = 266k pins)
SS = 3             # supersampling
PS = P * SS        # pitch in SS px
ROWH = PS * np.sqrt(3) / 2
PIN_R = 0.22 * PS  # pin radius (SS px)
PHI = np.deg2rad(24.0)            # shadow azimuth below horizontal (light from upper left)
DX, DY = np.cos(PHI), np.sin(PHI)
TAN_EL = 0.21                     # tan(light elevation) ~ 12 deg
BETA = 0.085                      # penumbra growth per px of distance (lamp size)
LMAX = 4.6 * PS                   # longest shadow used


def pin_grid():
    nrows = int(np.ceil(H * SS / ROWH)) + 9
    ncols = int(np.ceil(W * SS / PS)) + 9
    j = np.arange(nrows)[:, None]
    i = np.arange(ncols)[None, :]
    py = (j - 7.0) * ROWH + np.zeros_like(i, dtype=np.float64)
    px = (i - 7.0 + 0.5 * (j % 2)) * PS
    return px.astype(np.float32), py.astype(np.float32)


@nb.njit(cache=True, fastmath=True)
def raster_shadows(px, py, L, V, r, dx, dy, beta, sig0):
    nr, nc = L.shape
    hh, ww = V.shape
    for j in range(nr):
        for i in range(nc):
            l = L[j, i]
            if l < 0.25:
                continue
            bx = px[j, i]
            by = py[j, i]
            ex = bx + dx * l
            ey = by + dy * l
            pad = r + 2.0 * (sig0 + beta * l) + 1.0
            x0 = int(min(bx, ex) - pad)
            x1 = int(max(bx, ex) + pad) + 1
            y0 = int(min(by, ey) - pad)
            y1 = int(max(by, ey) + pad) + 1
            if x1 < 0 or y1 < 0 or x0 >= ww or y0 >= hh:
                continue
            if x0 < 0:
                x0 = 0
            if y0 < 0:
                y0 = 0
            if x1 > ww:
                x1 = ww
            if y1 > hh:
                y1 = hh
            for y in range(y0, y1):
                qy = y + 0.5 - by
                for x in range(x0, x1):
                    qx = x + 0.5 - bx
                    t = qx * dx + qy * dy
                    if t < -r or t > l + pad:
                        continue
                    s = abs(qx * dy - qy * dx)
                    tt = t if t > 0.0 else 0.0
                    sg = sig0 + beta * tt
                    a = (r - s) / (2.0 * sg) + 0.5
                    if a <= 0.0:
                        continue
                    if a > 1.0:
                        a = 1.0
                    b = (l - t) / (2.0 * sg) + 0.5
                    if b <= 0.0:
                        continue
                    if b > 1.0:
                        b = 1.0
                    # umbra is very dark, penumbra opens up with distance
                    op = a * b * (1.0 - 0.04 * tt / (l + 1.0))
                    V[y, x] *= 1.0 - op


@nb.njit(cache=True, fastmath=True)
def tip_light(px, py, L, r, dx, dy, ps):
    """Fraction of each pin tip that sees the lamp (upwind pins may hide it)."""
    nr, nc = L.shape
    lit = np.ones((nr, nc), dtype=np.float32)
    rowh = ps * 0.8660254
    for j in range(nr):
        for i in range(nc):
            li = L[j, i]
            acc = 1.0
            for jj in range(j - 7, j + 1):
                if jj < 0:
                    continue
                for ii in range(i - 7, i + 2):
                    if ii < 0 or ii >= nc or (jj == j and ii == i):
                        continue
                    qx = px[j, i] - px[jj, ii]
                    qy = py[j, i] - py[jj, ii]
                    t = qx * dx + qy * dy        # distance upwind
                    if t <= 0.0:
                        continue
                    s = abs(qx * dy - qy * dx)
                    if s > 2.2 * r:
                        continue
                    occ = (L[jj, ii] - t - li) / (0.6 * ps)
                    if occ <= 0.0:
                        continue
                    if occ > 1.0:
                        occ = 1.0
                    occ *= min(1.0, (2.2 * r - s) / (1.2 * r))
                    acc *= 1.0 - occ
            lit[j, i] = acc
    return lit


@nb.njit(cache=True, fastmath=True)
def raster_tips(px, py, L, lit, gl, img, r, gx, gy, tipk, tipamb):
    """Steel pin tips seen head-on: dark polished discs with a glint on the
    lamp side of the rounded end. img holds linear radiance (SS res)."""
    nr, nc = L.shape
    hh, ww = img.shape
    for j in range(nr):
        for i in range(nc):
            cx = px[j, i]
            cy = py[j, i]
            x0 = int(cx - r - 2)
            x1 = int(cx + r + 3)
            y0 = int(cy - r - 2)
            y1 = int(cy + r + 3)
            if x1 < 0 or y1 < 0 or x0 >= ww or y0 >= hh:
                continue
            li = lit[j, i]
            ext = L[j, i]
            # steel body colour: mostly reflects the dark room, a little lamp
            col = tipamb + tipk * li * (0.35 + 0.65 * min(1.0, ext / 6.0))
            g = gl[j, i] * li
            hx = cx - gx * r * 0.62
            hy = cy - gy * r * 0.62
            for y in range(max(y0, 0), min(y1, hh)):
                for x in range(max(x0, 0), min(x1, ww)):
                    ddx = x + 0.5 - cx
                    ddy = y + 0.5 - cy
                    d = np.sqrt(ddx * ddx + ddy * ddy)
                    cov = r + 0.5 - d
                    if cov <= 0.0:
                        continue
                    if cov > 1.0:
                        cov = 1.0
                    v = img[y, x] * (1.0 - cov) + col * cov
                    if g > 0.0:
                        ex = x + 0.5 - hx
                        ey = y + 0.5 - hy
                        v += cov * g * np.exp(-(ex * ex + ey * ey) / 0.9)
                    img[y, x] = v
