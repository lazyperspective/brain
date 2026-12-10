"""Core numba kernels: flow-field tracing, textured impasto stroke rasterisation, lighting."""
import os
os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import numpy as np
from numba import njit

W, H = 1080, 1920
NB = 10  # bristles per stroke


@njit(cache=True, inline='always')
def hash01(a, b):
    h = (a * 374761393 + b * 668265263 + 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return h / 4294967296.0


@njit(cache=True, inline='always')
def sstep(a, b, x):
    t = (x - a) / (b - a)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return t * t * (3.0 - 2.0 * t)


@njit(cache=True)
def draw_strokes(col, hgt, pts, npts, width, c1, c2, thick, opac, seed, clip, clipid, tap):
    """Rasterise textured strokes (polyline centre-lines) in order.
    col (H,W,3) float32, hgt (H,W) float32, pts (M,N,2), npts (M,), width (M,),
    c1/c2 (M,3), thick (M,), opac (M,), seed (M,) int, clip (H,W) uint8, clipid (M,) int (-1 none)."""
    Hh, Ww = hgt.shape
    M = pts.shape[0]
    br = np.empty(NB + 1)
    br2 = np.empty(NB + 1)
    cum = np.empty(pts.shape[1])
    for k in range(M):
        n = npts[k]
        if n < 2 or width[k] < 0.3 or opac[k] <= 0.0:
            continue
        sd = seed[k]
        for b in range(NB + 1):
            br[b] = hash01(sd, b)
            br2[b] = hash01(sd + 7919, b)
        cum[0] = 0.0
        for i in range(1, n):
            dx = pts[k, i, 0] - pts[k, i - 1, 0]
            dy = pts[k, i, 1] - pts[k, i - 1, 1]
            cum[i] = cum[i - 1] + np.sqrt(dx * dx + dy * dy)
        total = cum[n - 1]
        if total < 0.5:
            continue
        hw = width[k] * 0.5
        cid = clipid[k]
        th = thick[k]
        op = opac[k]
        r1 = c1[k, 0]; g1 = c1[k, 1]; b1 = c1[k, 2]
        r2 = c2[k, 0]; g2 = c2[k, 1]; b2 = c2[k, 2]
        for i in range(n - 1):
            ax = pts[k, i, 0]; ay = pts[k, i, 1]
            bx = pts[k, i + 1, 0]; by = pts[k, i + 1, 1]
            dx = bx - ax; dy = by - ay
            L = np.sqrt(dx * dx + dy * dy)
            if L < 1e-4:
                continue
            tx = dx / L; ty = dy / L
            nx = -ty; ny = tx
            ua = cum[i] / total; ub = cum[i + 1] / total
            # taper: rounded start, long pointed end
            tp = tap[k]
            wa = hw * (1.0 - tp * 0.45 * (1.0 - sstep(0.0, 0.12, ua))) * (1.0 - tp * 0.8 * sstep(0.55, 1.0, ua))
            wb = hw * (1.0 - tp * 0.45 * (1.0 - sstep(0.0, 0.12, ub))) * (1.0 - tp * 0.8 * sstep(0.55, 1.0, ub))
            wm = max(wa, wb) + 1.5
            x0 = int(np.floor(min(ax, bx) - wm)); x1 = int(np.ceil(max(ax, bx) + wm))
            y0 = int(np.floor(min(ay, by) - wm)); y1 = int(np.ceil(max(ay, by) + wm))
            if x0 < 0: x0 = 0
            if y0 < 0: y0 = 0
            if x1 > Ww - 1: x1 = Ww - 1
            if y1 > Hh - 1: y1 = Hh - 1
            if x0 > x1 or y0 > y1:
                continue
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    if cid >= 0 and clip[y, x] != cid:
                        continue
                    px = x - ax; py = y - ay
                    s = (px * tx + py * ty) / L
                    off = px * nx + py * ny
                    if s < 0.0:
                        if i == 0:
                            d = np.sqrt(px * px + py * py)
                            if d > wa + 0.7:
                                continue
                            edge = wa - d + 0.5
                            off = d if off >= 0 else -d
                            s = 0.0
                        elif s < -0.08:
                            continue
                        else:
                            s = 0.0
                            edge = 99.0
                    elif s > 1.0:
                        if s > 1.08:
                            continue
                        s = 1.0
                        edge = 99.0
                    else:
                        edge = 99.0
                    w = wa + (wb - wa) * s
                    if w < 0.05:
                        continue
                    aoff = abs(off)
                    e2 = w - aoff + 0.5
                    if e2 < edge:
                        edge = e2
                    if edge <= 0.0:
                        continue
                    if edge > 1.0:
                        edge = 1.0
                    v = off / w
                    if v > 1.0: v = 1.0
                    if v < -1.0: v = -1.0
                    u = ua + (ub - ua) * s
                    bp = (v * 0.5 + 0.5) * NB
                    bi = int(bp)
                    if bi >= NB: bi = NB - 1
                    bf = bp - bi
                    bb = br[bi] * (1 - bf) + br[bi + 1] * bf
                    q2 = br2[bi] * (1 - bf) + br2[bi + 1] * bf
                    # dry brush near the tail
                    dry = sstep(0.55, 1.0, u) * 0.9 * tp
                    adry = (bb - dry) * 5.0 + 0.5
                    if adry <= 0.0:
                        continue
                    if adry > 1.0: adry = 1.0
                    a = edge * adry * op
                    m = (q2 - 0.55) * 3.0
                    if m < 0.0: m = 0.0
                    if m > 1.0: m = 1.0
                    val = 0.9 + 0.2 * bb
                    cr = (r1 + (r2 - r1) * m) * val
                    cg = (g1 + (g2 - g1) * m) * val
                    cb = (b1 + (b2 - b1) * m) * val
                    load = 1.15 - 0.45 * u
                    hs = th * load * ((0.6 + 0.4 * bb) * (1.0 - 0.45 * v * v) + 0.35 * sstep(0.55, 0.95, abs(v)))
                    col[y, x, 0] += (cr - col[y, x, 0]) * a
                    col[y, x, 1] += (cg - col[y, x, 1]) * a
                    col[y, x, 2] += (cb - col[y, x, 2]) * a
                    hgt[y, x] = hgt[y, x] * (1.0 - 0.75 * a) + hs * a
    return


@njit(cache=True, inline='always')
def bil(a, x, y):
    h, w = a.shape
    if x < 0: x = 0.0
    if y < 0: y = 0.0
    if x > w - 1.001: x = w - 1.001
    if y > h - 1.001: y = h - 1.001
    i = int(x); j = int(y)
    fx = x - i; fy = y - j
    return (a[j, i] * (1 - fx) + a[j, i + 1] * fx) * (1 - fy) + (a[j + 1, i] * (1 - fx) + a[j + 1, i + 1] * fx) * fy


@njit(cache=True)
def trace(dx, dy, sc, sx, sy, step, nst, sign, mask, mid, out, nout):
    """Trace streamlines of direction field (dx,dy) given at grid = full/sc.
    Start points sx,sy (full px), nst steps each (array), sign +1/-1 per stroke.
    Stops when leaving the image or when mask (grid res) != mid (if mid>=0)."""
    M = sx.shape[0]
    Hg, Wg = dx.shape
    for k in range(M):
        x = sx[k]; y = sy[k]
        px = 0.0; py = 0.0
        out[k, 0, 0] = x; out[k, 0, 1] = y
        cnt = 1
        for i in range(nst[k]):
            gx = x / sc; gy = y / sc
            vx = bil(dx, gx, gy); vy = bil(dy, gx, gy)
            nrm = np.sqrt(vx * vx + vy * vy)
            if nrm < 1e-6:
                break
            vx /= nrm; vy /= nrm
            vx *= sign[k]; vy *= sign[k]
            if i > 0 and vx * px + vy * py < 0:
                vx = -vx; vy = -vy
            # midpoint (RK2)
            mx = x + vx * step * 0.5; my = y + vy * step * 0.5
            wx = bil(dx, mx / sc, my / sc); wy = bil(dy, mx / sc, my / sc)
            n2 = np.sqrt(wx * wx + wy * wy)
            if n2 < 1e-6:
                break
            wx /= n2; wy /= n2
            if wx * vx + wy * vy < 0:
                wx = -wx; wy = -wy
            x += wx * step; y += wy * step
            px = wx; py = wy
            if x < -20 or y < -20 or x > W + 20 or y > H + 20:
                break
            if mid[k] >= 0:
                ix = int(x / sc); iy = int(y / sc)
                if ix < 0 or iy < 0 or ix >= Wg or iy >= Hg or mask[iy, ix] != mid[k]:
                    break
            out[k, cnt, 0] = x; out[k, cnt, 1] = y
            cnt += 1
        nout[k] = cnt
    return


@njit(cache=True)
def sample_rgb(img, sc, xs, ys, out):
    for k in range(xs.shape[0]):
        gx = xs[k] / sc; gy = ys[k] / sc
        for c in range(3):
            out[k, c] = bil(img[:, :, c], gx, gy)


@njit(cache=True)
def sample1(a, sc, xs, ys, out):
    for k in range(xs.shape[0]):
        out[k] = bil(a, xs[k] / sc, ys[k] / sc)


@njit(cache=True)
def shade(col, hgt, lx, ly, lz, kd, ks, shin, out):
    Hh, Ww = hgt.shape
    hx_ = lx + 0.0; hy_ = ly + 0.0; hz_ = lz + 1.0
    hn = np.sqrt(hx_ * hx_ + hy_ * hy_ + hz_ * hz_)
    hx_ /= hn; hy_ /= hn; hz_ /= hn
    flat_spec = hz_ ** shin
    for y in range(Hh):
        y0 = y - 1 if y > 0 else 0
        y1 = y + 1 if y < Hh - 1 else Hh - 1
        for x in range(Ww):
            x0 = x - 1 if x > 0 else 0
            x1 = x + 1 if x < Ww - 1 else Ww - 1
            gx = (hgt[y, x1] - hgt[y, x0]) * 0.5
            gy = (hgt[y1, x] - hgt[y0, x]) * 0.5
            nx = -gx; ny = -gy; nz = 1.0
            nn = np.sqrt(nx * nx + ny * ny + 1.0)
            nx /= nn; ny /= nn; nz /= nn
            d = (nx * lx + ny * ly + nz * lz) / lz
            sh = 1.0 + kd * (d - 1.0)
            if sh < 0.2: sh = 0.2
            sp = nx * hx_ + ny * hy_ + nz * hz_
            if sp < 0: sp = 0.0
            sp = sp ** shin - flat_spec
            if sp < 0: sp = 0.0
            sp *= ks
            for c in range(3):
                out[y, x, c] = col[y, x, c] * sh + sp
    return


def draw(col, hgt, pts, npts, width, c1, c2, thick, opac, seed, clip, clipid=None, tap=None):
    m = pts.shape[0]
    f = lambda a, dt=np.float64: np.ascontiguousarray(np.broadcast_to(np.asarray(a, dt), (m,)))
    if clipid is None:
        clipid = -1
    if tap is None:
        tap = 1.0
    draw_strokes(col, hgt, np.ascontiguousarray(pts, np.float32), f(npts, np.int64), f(width),
                 np.ascontiguousarray(np.broadcast_to(c1, (m, 3)), np.float64),
                 np.ascontiguousarray(np.broadcast_to(c2, (m, 3)), np.float64),
                 f(thick), f(opac), f(seed, np.int64), clip, f(clipid, np.int64), f(tap))
