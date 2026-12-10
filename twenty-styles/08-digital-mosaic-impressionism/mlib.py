"""Mosaic kernels: tile rasteriser (numba) and opus-vermiculatum row layout."""
import math
import numpy as np
from numba import njit
from scipy import ndimage


# ----------------------------------------------------------------------------
# Rasteriser: convex quads, rounded corners, grout bed + border, bevel,
# per-tile tilt, raking + point light, specular glints.
# ----------------------------------------------------------------------------
@njit(cache=True, fastmath=True)
def _hash(x, y):
    h = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


@njit(cache=True, fastmath=True)
def raster(img, quads, cols, tilt, kspec, groups, light, grout):
    H, W = img.shape[0], img.shape[1]
    sx, sy, Lz = light[0], light[1], light[2]
    ldx, ldy, ldz = light[3], light[4], light[5]
    spp, spd, kd = light[6], light[7], light[8]
    lr, lg, lb = light[9], light[10], light[11]
    # half vector for directional light
    hx, hy, hz = ldx, ldy, ldz + 1.0
    hn = math.sqrt(hx * hx + hy * hy + hz * hz)
    hx /= hn; hy /= hn; hz /= hn
    nx_ = np.zeros(4); ny_ = np.zeros(4); ox_ = np.zeros(4); oy_ = np.zeros(4)
    for gi in range(groups.shape[0]):
        s0 = groups[gi, 0]; s1 = groups[gi, 1]; bedw = groups[gi, 2] / 10.0
        for passn in range(2):
            if passn == 0 and bedw <= 0.0:
                continue
            for i in range(s0, s1):
                # winding
                area = 0.0
                for j in range(4):
                    k = (j + 1) % 4
                    area += quads[i, j, 0] * quads[i, k, 1] - quads[i, k, 0] * quads[i, j, 1]
                area *= 0.5
                sgn = 1.0
                if area < 0:
                    sgn = -1.0
                    area = -area
                if area < 0.6:
                    continue
                ok = True
                for j in range(4):
                    k = (j + 1) % 4
                    ex = quads[i, k, 0] - quads[i, j, 0]
                    ey = quads[i, k, 1] - quads[i, j, 1]
                    el = math.sqrt(ex * ex + ey * ey)
                    if el < 1e-4:
                        ok = False
                        break
                    # inward normal for CCW (in y-down coords sign handled by sgn)
                    nx_[j] = -ey / el * sgn
                    ny_[j] = ex / el * sgn
                    ox_[j] = quads[i, j, 0]
                    oy_[j] = quads[i, j, 1]
                if not ok:
                    continue
                size = math.sqrt(area)
                g = min(1.7, max(0.85, 0.12 * size))
                ext = g + bedw if passn == 0 else g
                rc = min(1.6, 0.18 * size)
                bw = max(1.2, 0.2 * size)
                x0 = quads[i, 0, 0]; x1 = x0; y0 = quads[i, 0, 1]; y1 = y0
                for j in range(1, 4):
                    x0 = min(x0, quads[i, j, 0]); x1 = max(x1, quads[i, j, 0])
                    y0 = min(y0, quads[i, j, 1]); y1 = max(y1, quads[i, j, 1])
                ix0 = max(0, int(x0 - ext - 2)); ix1 = min(W - 1, int(x1 + ext + 2))
                iy0 = max(0, int(y0 - ext - 2)); iy1 = min(H - 1, int(y1 + ext + 2))
                cr = cols[i, 0]; cg = cols[i, 1]; cb = cols[i, 2]
                tx = tilt[i, 0]; ty = tilt[i, 1]; ks = kspec[i]
                for py in range(iy0, iy1 + 1):
                    fy = py + 0.5
                    for px in range(ix0, ix1 + 1):
                        fx = px + 0.5
                        d1 = 1e9; d2 = 1e9; j1 = 0
                        for j in range(4):
                            dj = (fx - ox_[j]) * nx_[j] + (fy - oy_[j]) * ny_[j]
                            if dj < d1:
                                d2 = d1; d1 = dj; j1 = j
                            elif dj < d2:
                                d2 = dj
                        if d2 < rc:
                            a_ = rc - d1; b_ = rc - d2
                            d = rc - math.sqrt(a_ * a_ + b_ * b_)
                        else:
                            d = d1
                        ag = d + ext + 0.5
                        if ag <= 0.0:
                            continue
                        if ag > 1.0:
                            ag = 1.0
                        if passn == 0:
                            for c in range(3):
                                img[py, px, c] = img[py, px, c] * (1 - ag) + grout[c] * ag
                            continue
                        as_ = d + 0.5
                        if as_ > 1.0:
                            as_ = 1.0
                        r0 = img[py, px, 0] * (1 - ag) + grout[0] * ag
                        g0 = img[py, px, 1] * (1 - ag) + grout[1] * ag
                        b0 = img[py, px, 2] * (1 - ag) + grout[2] * ag
                        if as_ > 0.0:
                            bv = 1.0 - d / bw
                            if bv < 0.0:
                                bv = 0.0
                            if bv > 1.0:
                                bv = 1.0
                            bv = bv * bv
                            nx = tx - nx_[j1] * bv * 0.85
                            ny = ty - ny_[j1] * bv * 0.85
                            nz = 1.0
                            nn = math.sqrt(nx * nx + ny * ny + 1.0)
                            nx /= nn; ny /= nn; nz /= nn
                            # point light
                            lx = sx - fx; ly = sy - fy; lz = Lz
                            ln = math.sqrt(lx * lx + ly * ly + lz * lz)
                            lx /= ln; ly /= ln; lz /= ln
                            dp = nx * lx + ny * ly + nz * lz - lz
                            dd = nx * ldx + ny * ldy + nz * ldz - ldz
                            shade = 1.0 + kd * (dd + 0.5 * dp)
                            # specular
                            px_ = lx; py_ = ly; pz_ = lz + 1.0
                            pn = math.sqrt(px_ * px_ + py_ * py_ + pz_ * pz_)
                            sp = (nx * px_ + ny * py_ + nz * pz_) / pn
                            sp = max(sp, 0.0)
                            sp = sp ** 90
                            sd = max(nx * hx + ny * hy + nz * hz, 0.0)
                            sd = sd ** 60
                            spec = (spp * sp + spd * sd) * ks
                            nz_ = (_hash(px, py) - 0.5) * 0.035
                            sh = shade * (1.0 + nz_)
                            r1 = cr * sh + spec * lr
                            g1 = cg * sh + spec * lg
                            b1 = cb * sh + spec * lb
                            r0 = r0 * (1 - as_) + r1 * as_
                            g0 = g0 * (1 - as_) + g1 * as_
                            b0 = b0 * (1 - as_) + b1 * as_
                        img[py, px, 0] = r0
                        img[py, px, 1] = g0
                        img[py, px, 2] = b0


# ----------------------------------------------------------------------------
# Opus vermiculatum layout: trace level sets of a distance field into rows,
# drop tiles along them at (jittered) arc-length spacing.
# ----------------------------------------------------------------------------
@njit(cache=True)
def _trace(d, mask, w, L, seed):
    np.random.seed(seed)
    H, W = d.shape
    vis = np.zeros((H, W), np.uint8)
    occ = np.full((H, W), -1, np.int32)
    out = np.zeros((400000, 4), np.float32)  # x, y, len, row
    n = 0
    half = 0.62
    rad = int(L * 0.6) + 1
    for y0 in range(1, H - 1):
        for x0 in range(1, W - 1):
            if mask[y0, x0] == 0 or vis[y0, x0]:
                continue
            q = d[y0, x0] / w - 0.5
            k = int(math.floor(q + 0.5))
            if k < 0 or abs(d[y0, x0] - (k + 0.5) * w) > half:
                continue
            cx = x0; cy = y0
            acc = L * np.random.random()
            Lc = L * (0.8 + 0.45 * np.random.random())
            pdx = 0.0; pdy = 0.0
            while True:
                vis[cy, cx] = 1
                # thin: mark band neighbours visited
                best = -1e9; bx = -1; by = -1
                for oy in range(-1, 2):
                    for ox in range(-1, 2):
                        if ox == 0 and oy == 0:
                            continue
                        xx = cx + ox; yy = cy + oy
                        if xx < 1 or yy < 1 or xx >= W - 1 or yy >= H - 1:
                            continue
                        if vis[yy, xx] or mask[yy, xx] == 0:
                            continue
                        if abs(d[yy, xx] - (k + 0.5) * w) > half:
                            continue
                        ll = math.sqrt(ox * ox + oy * oy)
                        sc = (ox * pdx + oy * pdy) / ll - 0.3 * abs(d[yy, xx] - (k + 0.5) * w)
                        if sc > best:
                            best = sc; bx = xx; by = yy
                for oy in range(-1, 2):
                    for ox in range(-1, 2):
                        xx = cx + ox; yy = cy + oy
                        if abs(d[yy, xx] - (k + 0.5) * w) <= half and not (xx == bx and yy == by):
                            vis[yy, xx] = 1
                if bx < 0:
                    break
                stp = math.sqrt((bx - cx) ** 2 + (by - cy) ** 2)
                pdx = 0.6 * pdx + 0.4 * (bx - cx) / stp
                pdy = 0.6 * pdy + 0.4 * (by - cy) / stp
                pn = math.sqrt(pdx * pdx + pdy * pdy) + 1e-9
                pdx /= pn; pdy /= pn
                cx = bx; cy = by
                acc += stp
                if acc >= Lc:
                    # spacing check against tiles of same row
                    okk = True
                    for oy in range(-rad, rad + 1):
                        for ox in range(-rad, rad + 1):
                            xx = cx + ox; yy = cy + oy
                            if xx < 0 or yy < 0 or xx >= W or yy >= H:
                                continue
                            o = occ[yy, xx]
                            if o >= 0 and int(out[o, 3]) == k and ox * ox + oy * oy < (0.62 * L) ** 2:
                                okk = False
                    if okk and n < out.shape[0]:
                        out[n, 0] = cx + 0.5; out[n, 1] = cy + 0.5
                        out[n, 2] = Lc; out[n, 3] = k
                        occ[cy, cx] = n
                        n += 1
                    acc = 0.0
                    Lc = L * (0.8 + 0.45 * np.random.random())
    return out[:n]


@njit(cache=True)
def _cover(quads, H, W):
    cov = np.zeros((H, W), np.uint8)
    for i in range(quads.shape[0]):
        x0 = quads[i, :, 0].min(); x1 = quads[i, :, 0].max()
        y0 = quads[i, :, 1].min(); y1 = quads[i, :, 1].max()
        for py in range(max(0, int(y0)), min(H, int(y1) + 1)):
            for px in range(max(0, int(x0)), min(W, int(x1) + 1)):
                fx = px + 0.5; fy = py + 0.5
                inside = True
                sg = 0.0
                for j in range(4):
                    k = (j + 1) % 4
                    cr = (quads[i, k, 0] - quads[i, j, 0]) * (fy - quads[i, j, 1]) - \
                         (quads[i, k, 1] - quads[i, j, 1]) * (fx - quads[i, j, 0])
                    if sg == 0.0:
                        sg = 1.0 if cr >= 0 else -1.0
                    elif cr * sg < 0:
                        inside = False
                        break
                if inside:
                    cov[py, px] = 1
    return cov


def rect_quads(cx, cy, tx, ty, hl, hw, jit=None):
    """Oriented rectangles: centre, unit tangent, half-length, half-width."""
    nx, ny = -ty, tx
    q = np.empty((len(cx), 4, 2), np.float32)
    for j, (a, b) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        q[:, j, 0] = cx + a * hl * tx + b * hw * nx
        q[:, j, 1] = cy + a * hl * ty + b * hw * ny
    if jit is not None:
        q += jit
    return q


def vermiculatum(mask, dist, w, L, seed, gap_fill=True, smooth=1.5):
    """Return tile centres, tangents, half sizes, row index for a region.
    mask: uint8 region; dist: distance-to-features field (px)."""
    H, W = mask.shape
    ds = ndimage.gaussian_filter(dist.astype(np.float32), smooth) if smooth > 0 else dist.astype(np.float32)
    seeds = _trace(dist.astype(np.float32), mask.astype(np.uint8), float(w), float(L), seed)
    gy, gx = np.gradient(ds)
    xi = np.clip(seeds[:, 0].astype(int), 0, W - 1); yi = np.clip(seeds[:, 1].astype(int), 0, H - 1)
    nx = gx[yi, xi]; ny = gy[yi, xi]
    nn = np.hypot(nx, ny) + 1e-6
    tx = -ny / nn; ty = nx / nn
    cx = seeds[:, 0]; cy = seeds[:, 1]
    hl = seeds[:, 2] * 0.5 * 1.04
    hw = np.full(len(cx), w * 0.5, np.float32)
    row = seeds[:, 3]
    if gap_fill and len(cx):
        q = rect_quads(cx, cy, tx, ty, hl, hw)
        cov = _cover(q, H, W)
        hole = (mask > 0) & (cov == 0)
        hd = ndimage.distance_transform_edt(hole)
        fx, fy, ft = [], [], []
        rng = np.random.default_rng(seed)
        occ = np.zeros_like(hole)
        ys, xs = np.nonzero(hd > 0.3 * w)
        order = np.argsort(-hd[ys, xs])
        r = int(0.5 * w)
        for o in order:
            y, x = ys[o], xs[o]
            if occ[y, x]:
                continue
            occ[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1] = True
            fx.append(x + 0.5); fy.append(y + 0.5)
        if fx:
            fx = np.array(fx, np.float32); fy = np.array(fy, np.float32)
            xi = fx.astype(int); yi = fy.astype(int)
            nx = gx[yi, xi]; ny = gy[yi, xi]; nn = np.hypot(nx, ny) + 1e-6
            cx = np.concatenate([cx, fx]); cy = np.concatenate([cy, fy])
            tx = np.concatenate([tx, -ny / nn]); ty = np.concatenate([ty, nx / nn])
            sz = np.minimum(hd[yi, xi] * 0.9, w * 0.5).astype(np.float32)
            hl = np.concatenate([hl, sz]); hw = np.concatenate([hw, sz])
            row = np.concatenate([row, np.full(len(fx), -1, np.float32)])
    return (cx.astype(np.float32), cy.astype(np.float32), tx.astype(np.float32),
            ty.astype(np.float32), hl.astype(np.float32), hw.astype(np.float32), row)
