"""Numba kernels: brush-stroke stamping, sphere z-buffer, cloud shading."""
import math
import numpy as np
from numba import njit


@njit(cache=True, inline='always')
def hash1(x):
    v = math.sin(x * 12.9898 + 78.233) * 43758.5453
    return v - math.floor(v)


@njit(cache=True)
def paint_strokes(canvas, height, owner, under, underh, cov,
                  pts, cols, wid, starts, alpha, seed, hgt, clip_id, clip_buf,
                  sid0):
    """Stamp a batch of polyline strokes.

    pts (N,2) x,y ; cols (N,3) ; wid (N) half-widths ; starts (S+1)
    alpha (S) ; seed (S) ; hgt (S) paint thickness ; clip_id (S) (-1 = none)
    Each pixel's coverage within a stroke is max-combined, so overlapping
    stamps of one stroke never darken.  Returns next free stroke id.
    """
    H, W = owner.shape
    S = starts.shape[0] - 1
    sid = sid0
    for s in range(S):
        a0 = starts[s]
        a1 = starts[s + 1]
        if a1 - a0 < 1:
            continue
        sid += 1
        sd = seed[s]
        al = alpha[s]
        hh = hgt[s]
        cid = clip_id[s]
        # total length for along-param
        total = 0.0
        for k in range(a0, a1 - 1):
            dx = pts[k + 1, 0] - pts[k, 0]
            dy = pts[k + 1, 1] - pts[k, 1]
            total += math.sqrt(dx * dx + dy * dy)
        if total < 1e-3:
            total = 1e-3
        acc = 0.0
        nseg = max(1, a1 - a0 - 1)
        for k in range(a0, a0 + nseg):
            k1 = k + 1 if (a1 - a0) > 1 else k
            x0 = pts[k, 0]; y0 = pts[k, 1]
            x1 = pts[k1, 0]; y1 = pts[k1, 1]
            dx = x1 - x0; dy = y1 - y0
            seg = math.sqrt(dx * dx + dy * dy)
            if seg > 1e-4:
                tx = dx / seg; ty = dy / seg
            else:
                tx = 1.0; ty = 0.0
            nx = -ty; ny = tx
            hwmax = max(wid[k], wid[k1])
            step = max(0.6, hwmax * 0.45)
            nst = int(seg / step) + 1
            for j in range(nst + (1 if k == a0 + nseg - 1 else 0)):
                f = j / nst if nst > 0 else 0.0
                if f > 1.0:
                    f = 1.0
                px = x0 + dx * f
                py = y0 + dy * f
                hw = wid[k] + (wid[k1] - wid[k]) * f
                if hw < 0.35:
                    continue
                cr = cols[k, 0] + (cols[k1, 0] - cols[k, 0]) * f
                cg = cols[k, 1] + (cols[k1, 1] - cols[k, 1]) * f
                cb = cols[k, 2] + (cols[k1, 2] - cols[k, 2]) * f
                u = (acc + seg * f) / total
                # tail dry-brush threshold
                dry = 0.0
                if u > 0.72:
                    dry = (u - 0.72) / 0.28 * 0.75
                nb = max(3.0, hw * 1.1)
                ix0 = int(math.floor(px - hw - 1)); ix1 = int(math.ceil(px + hw + 1))
                iy0 = int(math.floor(py - hw - 1)); iy1 = int(math.ceil(py + hw + 1))
                if ix1 < 0 or iy1 < 0 or ix0 >= W or iy0 >= H:
                    continue
                if ix0 < 0: ix0 = 0
                if iy0 < 0: iy0 = 0
                if ix1 > W - 1: ix1 = W - 1
                if iy1 > H - 1: iy1 = H - 1
                for iy in range(iy0, iy1 + 1):
                    for ix in range(ix0, ix1 + 1):
                        if cid >= 0 and clip_buf[iy, ix] != cid:
                            continue
                        ex = ix + 0.5 - px
                        ey = iy + 0.5 - py
                        d = math.sqrt(ex * ex + ey * ey)
                        e = hw + 0.5 - d
                        if e <= 0.0:
                            continue
                        if e > 1.0:
                            e = 1.0
                        off = (ex * nx + ey * ny) / hw  # -1..1 across
                        bq = (off + 1.0) * 0.5 * nb
                        bi = math.floor(bq)
                        bf = bq - bi
                        bf = bf * bf * (3 - 2 * bf)
                        b0 = hash1(bi + sd * 17.0)
                        b1 = hash1(bi + 1.0 + sd * 17.0)
                        br = b0 + (b1 - b0) * bf
                        a = al * e
                        if dry > 0.0 and br < dry:
                            a *= 0.15
                        if owner[iy, ix] != sid:
                            owner[iy, ix] = sid
                            under[iy, ix, 0] = canvas[iy, ix, 0]
                            under[iy, ix, 1] = canvas[iy, ix, 1]
                            under[iy, ix, 2] = canvas[iy, ix, 2]
                            underh[iy, ix] = height[iy, ix]
                            cov[iy, ix] = 0.0
                        if a > cov[iy, ix]:
                            cov[iy, ix] = a
                            tone = 0.94 + 0.12 * br
                            canvas[iy, ix, 0] = under[iy, ix, 0] * (1 - a) + cr * tone * a
                            canvas[iy, ix, 1] = under[iy, ix, 1] * (1 - a) + cg * tone * a
                            canvas[iy, ix, 2] = under[iy, ix, 2] * (1 - a) + cb * tone * a
                            prof = math.sqrt(max(0.0, 1.0 - off * off))
                            height[iy, ix] = underh[iy, ix] * (1 - a * 0.85) + a * hh * (0.45 + 0.55 * prof) * (0.6 + 0.8 * br)
            acc += seg
    return sid


@njit(cache=True)
def zbuffer_spheres(cx, cy, cz, r, base_y, zbuf, idb, alpha):
    H, W = idb.shape
    n = cx.shape[0]
    for i in range(n):
        rr = r[i]
        if rr < 0.4:
            continue
        x0 = int(cx[i] - rr - 1); x1 = int(cx[i] + rr + 2)
        y0 = int(cy[i] - rr - 1); y1 = int(cy[i] + rr + 2)
        if x0 < 0: x0 = 0
        if y0 < 0: y0 = 0
        if x1 > W: x1 = W
        if y1 > H: y1 = H
        for y in range(y0, y1):
            py = y + 0.5
            if py > base_y + 1.0:
                continue
            for x in range(x0, x1):
                px = x + 0.5
                dx = px - cx[i]; dy = py - cy[i]
                d2 = dx * dx + dy * dy
                d = math.sqrt(d2)
                e = rr + 0.5 - d
                if e <= 0:
                    continue
                if e > 1.0:
                    e = 1.0
                be = base_y + 1.0 - py
                if be < 1.0:
                    e *= be
                if e > alpha[y, x]:
                    alpha[y, x] = e
                z = cz[i] + math.sqrt(max(0.0, rr * rr - d2))
                if z > zbuf[y, x]:
                    zbuf[y, x] = z
                    idb[y, x] = i


@njit(cache=True)
def density_map(cx, cy, cz, r, base_y, scale, dens):
    Hc, Wc = dens.shape
    n = cx.shape[0]
    for i in range(n):
        rr = r[i] / scale
        if rr < 0.3:
            continue
        ccx = cx[i] / scale; ccy = cy[i] / scale
        x0 = int(ccx - rr - 1); x1 = int(ccx + rr + 2)
        y0 = int(ccy - rr - 1); y1 = int(ccy + rr + 2)
        if x0 < 0: x0 = 0
        if y0 < 0: y0 = 0
        if x1 > Wc: x1 = Wc
        if y1 > Hc: y1 = Hc
        for y in range(y0, y1):
            if (y + 0.5) * scale > base_y:
                continue
            for x in range(x0, x1):
                dx = x + 0.5 - ccx; dy = y + 0.5 - ccy
                d2 = dx * dx + dy * dy
                if d2 < rr * rr:
                    t = 2.0 * math.sqrt(rr * rr - d2) * scale
                    if t > dens[y, x]:
                        dens[y, x] = dens[y, x] * 0.5 + t
                    else:
                        dens[y, x] += t * 0.5


@njit(cache=True)
def shadow_march(dens, lx, ly, step, nstep, k, out):
    Hc, Wc = dens.shape
    for y in range(Hc):
        for x in range(Wc):
            acc = 0.0
            px = x + 0.5; py = y + 0.5
            for s in range(1, nstep + 1):
                qx = px + lx * step * s
                qy = py + ly * step * s
                ix = int(qx); iy = int(qy)
                if ix < 0 or iy < 0 or ix >= Wc or iy >= Hc:
                    break
                acc += dens[iy, ix]
            out[y, x] = math.exp(-k * acc)


@njit(cache=True)
def splat_disc(canvas, cx, cy, rad, col, a):
    H, W, _ = canvas.shape
    x0 = int(cx - rad - 1); x1 = int(cx + rad + 2)
    y0 = int(cy - rad - 1); y1 = int(cy + rad + 2)
    for y in range(max(0, y0), min(H, y1)):
        for x in range(max(0, x0), min(W, x1)):
            d = math.sqrt((x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2)
            e = rad + 0.5 - d
            if e <= 0:
                continue
            if e > 1:
                e = 1.0
            e *= a
            for c in range(3):
                canvas[y, x, c] = canvas[y, x, c] * (1 - e) + col[c] * e
