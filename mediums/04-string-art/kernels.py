"""Numba drawing kernels: silk threads, soft shadow masks, nails, nail holes."""
import numpy as np
from numba import njit

# light: from upper-left-front (x right, y down, z toward the camera)
_L = np.array([-0.46, -0.62, 0.64])
LX, LY, LZ = _L / np.linalg.norm(_L)
_H = np.array([LX, LY, LZ + 1.0])
HX, HY, HZ = _H / np.linalg.norm(_H)


@njit(cache=True, fastmath=True)
def _seg(img, x0, y0, x1, y1, w, cr, cg, cb, alpha, phase, twist):
    """Draw one straight piece of silk thread with coverage AA, a cylinder profile and ply twist."""
    H, W = img.shape[0], img.shape[1]
    dx, dy = x1 - x0, y1 - y0
    L = np.sqrt(dx * dx + dy * dy)
    if L < 1e-4:
        return
    tx, ty = dx / L, dy / L
    nx, ny = -ty, tx
    hw = 0.5 * w
    reach = hw + 1.0
    # which side of the thread faces the light (in-plane)
    side = nx * LX + ny * LY
    if abs(dx) >= abs(dy):
        xa = int(np.floor(min(x0, x1) - reach))
        xb = int(np.ceil(max(x0, x1) + reach))
        span = reach / abs(tx)
        for xi in range(max(xa, 0), min(xb + 1, W)):
            px = xi + 0.5
            yc = y0 + (px - x0) * dy / dx
            ya = int(np.floor(yc - span))
            yb = int(np.ceil(yc + span))
            for yi in range(max(ya, 0), min(yb + 1, H)):
                py = yi + 0.5
                rx, ry = px - x0, py - y0
                s = rx * tx + ry * ty
                if s < -0.5 or s > L + 0.5:
                    continue
                d = rx * nx + ry * ny
                cov = hw + 0.5 - abs(d)
                if cov <= 0:
                    continue
                if cov > 1:
                    cov = 1.0
                if w < 1.0:
                    cov *= w
                ce = min(s + 0.5, 1.0) * min(L - s + 0.5, 1.0)
                a = cov * ce * alpha
                if a <= 0:
                    continue
                u = d / (hw + 0.35)
                if u > 1:
                    u = 1.0
                if u < -1:
                    u = -1.0
                prof = 0.72 + 0.28 * np.sqrt(1 - u * u) + 0.14 * u * side
                prof *= 1.0 + twist * np.sin(6.2832 * s / 3.4 + phase)
                img[yi, xi, 0] = img[yi, xi, 0] * (1 - a) + cr * prof * a
                img[yi, xi, 1] = img[yi, xi, 1] * (1 - a) + cg * prof * a
                img[yi, xi, 2] = img[yi, xi, 2] * (1 - a) + cb * prof * a
    else:
        ya = int(np.floor(min(y0, y1) - reach))
        yb = int(np.ceil(max(y0, y1) + reach))
        span = reach / abs(ty)
        for yi in range(max(ya, 0), min(yb + 1, H)):
            py = yi + 0.5
            xc = x0 + (py - y0) * dx / dy
            xa = int(np.floor(xc - span))
            xb = int(np.ceil(xc + span))
            for xi in range(max(xa, 0), min(xb + 1, W)):
                px = xi + 0.5
                rx, ry = px - x0, py - y0
                s = rx * tx + ry * ty
                if s < -0.5 or s > L + 0.5:
                    continue
                d = rx * nx + ry * ny
                cov = hw + 0.5 - abs(d)
                if cov <= 0:
                    continue
                if cov > 1:
                    cov = 1.0
                if w < 1.0:
                    cov *= w
                ce = min(s + 0.5, 1.0) * min(L - s + 0.5, 1.0)
                a = cov * ce * alpha
                if a <= 0:
                    continue
                u = d / (hw + 0.35)
                if u > 1:
                    u = 1.0
                if u < -1:
                    u = -1.0
                prof = 0.72 + 0.28 * np.sqrt(1 - u * u) + 0.14 * u * side
                prof *= 1.0 + twist * np.sin(6.2832 * s / 3.4 + phase)
                img[yi, xi, 0] = img[yi, xi, 0] * (1 - a) + cr * prof * a
                img[yi, xi, 1] = img[yi, xi, 1] * (1 - a) + cg * prof * a
                img[yi, xi, 2] = img[yi, xi, 2] * (1 - a) + cb * prof * a


@njit(cache=True, fastmath=True)
def draw_threads(img, seg, width, col, alpha, sag, light, spec_k, amb):
    """seg: (N,4) endpoints; col: (N,3) albedo; sag: px bow at midpoint (+y = gravity).
    Silk shading: Kajiya-Kay style sheen depending on thread direction vs light."""
    n = seg.shape[0]
    for i in range(n):
        x0, y0, x1, y1 = seg[i, 0], seg[i, 1], seg[i, 2], seg[i, 3]
        dx, dy = x1 - x0, y1 - y0
        L = np.sqrt(dx * dx + dy * dy)
        if L < 0.3:
            continue
        tx, ty = dx / L, dy / L
        tl = tx * LX + ty * LY
        th = tx * HX + ty * HY
        diff = np.sqrt(max(0.0, 1 - tl * tl))
        sp = np.sqrt(max(0.0, 1 - th * th))
        spec = sp ** 40 * 0.9 + sp ** 6 * 0.25
        sh = amb + 0.85 * diff
        mx = max(col[i, 0], max(col[i, 1], col[i, 2])) + 1e-4
        lum = min(1.0, mx / 0.8)
        sk = spec_k * (0.25 + 0.75 * lum)
        cr = col[i, 0] * sh * light[0] + sk * spec * light[0] * (0.4 + 0.6 * col[i, 0] / mx)
        cg = col[i, 1] * sh * light[1] + sk * spec * light[1] * (0.4 + 0.6 * col[i, 1] / mx)
        cb = col[i, 2] * sh * light[2] + sk * spec * light[2] * (0.4 + 0.6 * col[i, 2] / mx)
        # per-thread shimmer
        h = np.sin(i * 12.9898 + 0.7) * 43758.5453
        r01 = h - np.floor(h)
        g = 0.9 + 0.2 * r01
        cr *= g
        cg *= g
        cb *= g
        phase = r01 * 6.28
        sg = sag[i]
        if abs(sg) < 0.35:
            _seg(img, x0, y0, x1, y1, width[i], cr, cg, cb, alpha[i], phase, 0.10)
        else:
            m = 6
            px, py = x0, y0
            for k in range(1, m + 1):
                t = k / m
                qx = x0 + dx * t
                qy = y0 + dy * t + 4 * sg * t * (1 - t)
                _seg(img, px, py, qx, qy, width[i], cr, cg, cb, alpha[i], phase, 0.10)
                px, py = qx, qy


@njit(cache=True, fastmath=True)
def shadow_lines(buf, seg, width, strength):
    """Accumulate line coverage into a single-channel shadow mask (max-combined)."""
    H, W = buf.shape
    n = seg.shape[0]
    for i in range(n):
        x0, y0, x1, y1 = seg[i, 0], seg[i, 1], seg[i, 2], seg[i, 3]
        dx, dy = x1 - x0, y1 - y0
        L = np.sqrt(dx * dx + dy * dy)
        if L < 0.3:
            continue
        tx, ty = dx / L, dy / L
        nx, ny = -ty, tx
        hw = 0.5 * width[i]
        reach = hw + 1.0
        st = strength[i]
        steps = int(L) + 1
        for k in range(steps + 1):
            cxp = x0 + dx * k / steps
            cyp = y0 + dy * k / steps
            xa = int(np.floor(cxp - reach))
            ya = int(np.floor(cyp - reach))
            for yi in range(max(ya, 0), min(ya + int(2 * reach) + 2, H)):
                for xi in range(max(xa, 0), min(xa + int(2 * reach) + 2, W)):
                    rx, ry = xi + 0.5 - x0, yi + 0.5 - y0
                    d = abs(rx * nx + ry * ny)
                    s = rx * tx + ry * ty
                    if s < -0.5 or s > L + 0.5:
                        continue
                    cov = hw + 0.5 - d
                    if cov <= 0:
                        continue
                    if cov > 1:
                        cov = 1.0
                    if hw < 0.5:
                        cov *= 2 * hw
                    v = cov * st
                    if v > buf[yi, xi]:
                        buf[yi, xi] = v


@njit(cache=True, fastmath=True)
def shadow_discs(buf, xs, ys, rs, strength):
    H, W = buf.shape
    for i in range(xs.shape[0]):
        r = rs[i]
        xa, xb = int(xs[i] - r - 1), int(xs[i] + r + 2)
        ya, yb = int(ys[i] - r - 1), int(ys[i] + r + 2)
        for yi in range(max(ya, 0), min(yb, H)):
            for xi in range(max(xa, 0), min(xb, W)):
                d = np.sqrt((xi + 0.5 - xs[i]) ** 2 + (yi + 0.5 - ys[i]) ** 2)
                c = min(max(r + 0.5 - d, 0.0), 1.0) * strength[i]
                if c > buf[yi, xi]:
                    buf[yi, xi] = c


@njit(cache=True, fastmath=True)
def draw_nails(img, xs, ys, rs, metal, wraps, wcol, light):
    """Nail heads: domed metal head with glint, over a little bulb of wound thread."""
    H, W = img.shape[0], img.shape[1]
    for i in range(xs.shape[0]):
        x, y, r = xs[i], ys[i], rs[i]
        nw = wraps[i]
        rw = r + 0.4 + 0.32 * min(nw, 7.0) if nw > 0 else 0.0
        R = max(r, rw) + 1.5
        xa, xb = int(x - R), int(x + R + 1)
        ya, yb = int(y - R), int(y + R + 1)
        for yi in range(max(ya, 0), min(yb + 1, H)):
            for xi in range(max(xa, 0), min(xb + 1, W)):
                ddx = xi + 0.5 - x
                ddy = yi + 0.5 - y
                d = np.sqrt(ddx * ddx + ddy * ddy)
                if nw > 0:
                    cw = min(max(rw + 0.5 - d, 0.0), 1.0)
                    if cw > 0:
                        # wound thread bulb: lit from upper left
                        q = (ddx * LX + ddy * LY) / (rw + 1e-3)
                        sh = 0.35 + 0.55 * max(0.0, -q * 0.8 + 0.4)
                        for c in range(3):
                            img[yi, xi, c] = img[yi, xi, c] * (1 - cw) + wcol[i, c] * sh * light[c] * cw
                ch = min(max(r + 0.5 - d, 0.0), 1.0)
                if ch <= 0:
                    continue
                qx, qy = ddx / r, ddy / r
                q2 = min(qx * qx + qy * qy, 1.0)
                nzz = np.sqrt(1 - 0.72 * q2)
                nxx, nyy = qx * 0.85, qy * 0.85
                nl = np.sqrt(nxx * nxx + nyy * nyy + nzz * nzz)
                nxx, nyy, nzz = nxx / nl, nyy / nl, nzz / nl
                dif = max(0.0, nxx * LX + nyy * LY + nzz * LZ)
                nh = max(0.0, nxx * HX + nyy * HY + nzz * HZ)
                spec = 2.2 * nh ** 60 + 0.35 * nh ** 8
                rim = 1.0 - 0.55 * q2 ** 2
                for c in range(3):
                    v = metal[i, c] * (0.10 + 0.95 * dif) * rim * light[c] + spec * light[c] * (0.35 + 0.65 * metal[i, c])
                    img[yi, xi, c] = img[yi, xi, c] * (1 - ch) + v * ch


@njit(cache=True, fastmath=True)
def draw_holes(alb, xs, ys):
    """Empty nail holes punched into the wood (darken albedo, tiny lit lower-right wall)."""
    H, W = alb.shape[0], alb.shape[1]
    for i in range(xs.shape[0]):
        x, y = xs[i], ys[i]
        for yi in range(max(int(y) - 4, 0), min(int(y) + 5, H)):
            for xi in range(max(int(x) - 4, 0), min(int(x) + 5, W)):
                ddx = xi + 0.5 - x
                ddy = yi + 0.5 - y
                d = np.sqrt(ddx * ddx + ddy * ddy)
                c = min(max(1.5 + 0.5 - d, 0.0), 1.0)
                # crushed fibre ring around the hole
                ring = max(0.0, 1 - abs(d - 2.2) / 0.9) * 0.25
                f = (1 - 0.9 * c) * (1 - ring)
                wall = max(0.0, (ddx * 0.5 + ddy * 0.7) / 1.6) * c * 0.6
                for k in range(3):
                    alb[yi, xi, k] = alb[yi, xi, k] * f + wall * alb[yi, xi, k] * 1.2
