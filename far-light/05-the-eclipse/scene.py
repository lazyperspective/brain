"""Ray-marched 3D scene for 05-the-eclipse: moor hill, ring of standing stones,
robed figure. Produces a monochrome 'photograph' (radiance + material ids + depth)
that print.py later grades and screens as a vintage halftone print."""
import math
import numpy as np
from numba import njit, prange

# ---------------------------------------------------------------- noise
@njit(cache=True, inline='always')
def hash3(ix, iy, iz):
    h = (ix * 374761393 + iy * 668265263 + iz * 1440662683) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    h = h ^ (h >> 16)
    return (h & 0xffffff) * (1.0 / 16777215.0)


@njit(cache=True, inline='always')
def fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


@njit(cache=True)
def vnoise2(x, z, seed):
    ix = math.floor(x); iz = math.floor(z)
    fx = x - ix; fz = z - iz
    ix = int(ix); iz = int(iz)
    a = hash3(ix, iz, seed); b = hash3(ix + 1, iz, seed)
    c = hash3(ix, iz + 1, seed); d = hash3(ix + 1, iz + 1, seed)
    ux = fade(fx); uz = fade(fz)
    return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz


@njit(cache=True)
def vnoise3(x, y, z, seed):
    ix = math.floor(x); iy = math.floor(y); iz = math.floor(z)
    fx = x - ix; fy = y - iy; fz = z - iz
    ix = int(ix); iy = int(iy); iz = int(iz)
    ux = fade(fx); uy = fade(fy); uz = fade(fz)
    s = seed * 7919
    a = hash3(ix, iy, iz + s); b = hash3(ix + 1, iy, iz + s)
    c = hash3(ix, iy + 1, iz + s); d = hash3(ix + 1, iy + 1, iz + s)
    e = hash3(ix, iy, iz + 1 + s); f = hash3(ix + 1, iy, iz + 1 + s)
    g = hash3(ix, iy + 1, iz + 1 + s); h = hash3(ix + 1, iy + 1, iz + 1 + s)
    x1 = a + (b - a) * ux; x2 = c + (d - c) * ux
    x3 = e + (f - e) * ux; x4 = g + (h - g) * ux
    y1 = x1 + (x2 - x1) * uy; y2 = x3 + (x4 - x3) * uy
    return y1 + (y2 - y1) * uz


@njit(cache=True)
def fbm2(x, z, octaves, seed):
    s = 0.0; a = 0.5; norm = 0.0
    for i in range(octaves):
        s += a * vnoise2(x, z, seed + i)
        norm += a
        nx = 0.8 * x - 0.6 * z; nz = 0.6 * x + 0.8 * z
        x = nx * 2.03 + 1.7; z = nz * 2.03 - 3.1
        a *= 0.5
    return s / norm


@njit(cache=True)
def fbm3(x, y, z, octaves, seed):
    s = 0.0; a = 0.5; norm = 0.0
    for i in range(octaves):
        s += a * vnoise3(x, y, z, seed + i)
        norm += a
        x = x * 2.01 + 1.3; y = y * 2.03 - 2.1; z = z * 1.99 + 0.7
        a *= 0.5
    return s / norm


# ---------------------------------------------------------------- scene constants
ZC = 24.0          # circle centre z
XC = 0.0
HC = 5.0           # hill height
RING = 7.5
LB = np.array([-0.30, 0.36, 0.88]) / math.sqrt(0.30**2 + 0.36**2 + 0.88**2)

def make_stones(seed=11):
    rng = np.random.default_rng(seed)
    # (phi deg, height, width, thickness, extra yaw) chosen for the composition
    layout = [(-34, 4.4, 1.7, 0.95, 0.2), (34, 4.1, 1.9, 1.0, -0.15),
              (-58, 3.6, 1.6, 0.9, 0.1), (58, 3.3, 1.5, 0.8, 0.0),
              (-82, 3.0, 1.4, 0.8, 0.0), (82, 3.4, 1.5, 0.9, 0.0),
              (-104, 3.1, 1.5, 0.8, 0.1), (104, 2.8, 1.4, 0.8, 0.0),
              (124, 3.4, 1.5, 0.85, 0.25), (146, 2.1, 1.3, 0.9, -0.2),
              (168, 4.5, 1.25, 0.8, 0.1), (190, 3.3, 1.7, 0.85, -0.3),
              (213, 3.9, 1.4, 0.75, 0.2), (236, 2.6, 1.6, 0.9, -0.1)]
    st = []
    planes = []
    for (pd, hgt, wid, thk, dy) in layout:
        phi = math.radians(pd)
        r = RING + rng.uniform(-0.3, 0.3)
        cx = XC + r * math.sin(phi)
        cz = ZC - r * math.cos(phi)
        st.append([cx, cz, hgt, wid, thk, phi + dy, 0.0, 0.0, 0.0, 0.0, float(len(st))])
    st.append([XC - 2.9, ZC + 1.6, 0.75, 1.3, 3.1, 0.75, 0.0, 0.0, 0.0, 0.0, 99.0])
    # moorland boulders in the foreground
    for (bx, bz, bh, bw, bt, yw) in [(-1.9, 8.6, 0.55, 1.2, 0.9, 0.4), (2.3, 11.5, 0.45, 1.0, 0.8, -0.3),
                                     (-4.6, 14.0, 0.5, 1.3, 0.9, 0.9), (4.0, 7.4, 0.35, 0.8, 0.7, 0.2)]:
        st.append([bx, bz, bh, bw, bt, yw, 0.0, 0.0, 0.0, 0.0, 98.0])
    for S in st:
        hgt, wid, thk = S[2], S[3], S[4]
        pl = []
        ns = 11
        off = rng.uniform(0, 2 * math.pi)
        lean_x = rng.uniform(-0.08, 0.08)
        for j in range(ns):
            th = off + j / ns * 2 * math.pi + rng.uniform(-0.22, 0.22)
            ex = 0.5 * wid * math.cos(th); ez = 0.5 * thk * math.sin(th)
            nx = math.cos(th) / (0.5 * wid); nz = math.sin(th) / (0.5 * thk)
            nn = math.hypot(nx, nz); nx /= nn; nz /= nn
            # random facet twist
            nx += rng.uniform(-0.15, 0.15); nz += rng.uniform(-0.15, 0.15)
            ny = rng.uniform(0.02, 0.17) - lean_x * nx
            l = math.sqrt(nx * nx + ny * ny + nz * nz)
            nx /= l; ny /= l; nz /= l
            o = (nx * ex + nz * ez) * rng.uniform(0.9, 1.08) + ny * hgt * 0.12
            pl.append([nx, ny, nz, o])
        for j in range(3):
            a = rng.uniform(0, 2 * math.pi)
            sl = rng.uniform(0.5, 1.4) if j else rng.uniform(0.1, 0.5)
            nx = math.cos(a) * sl; nz = math.sin(a) * sl * 0.4; ny = 1.0
            l = math.sqrt(nx * nx + ny * ny + nz * nz)
            nx /= l; ny /= l; nz /= l
            cxp = rng.uniform(-0.25, 0.25) * wid
            o = nx * cxp + ny * hgt * rng.uniform(0.93, 1.0) + (rng.uniform(0.0, 0.2) if j else 0.0)
            pl.append([nx, ny, nz, o])
        planes.append(pl)
    return np.array(st, dtype=np.float64), np.array(planes, dtype=np.float64)


STONES, PLANES = make_stones()


@njit(cache=True)
def terrain(x, z):
    dx = (x - XC) / 15.0
    dz = (z - ZC) / 16.0
    r2 = dx * dx + dz * dz
    h = HC * math.exp(-0.5 * r2 ** 1.5)
    # knoll the camera stands on
    h += 2.4 * math.exp(-(z / 6.0) ** 2) * math.exp(-(x / 30.0) ** 2)
    h += (fbm2(x * 0.035 + 11.0, z * 0.035, 3, 3) - 0.5) * 2.2
    h += (fbm2(x * 0.55 + 3.1, z * 0.55, 4, 17) - 0.5) * 0.45   # tussocks
    h += (fbm2(x * 1.6, z * 1.6, 3, 41) - 0.5) * 0.20
    # worn path leading up to the entrance
    if z < ZC - 6.0 and z > 2.0:
        xp = XC + 0.9 * math.sin(z * 0.16 + 0.7) + 0.4 * math.sin(z * 0.41)
        u = (x - xp) / 0.55
        h -= 0.09 * math.exp(-u * u)
    return h


@njit(cache=True)
def path_mask(x, z):
    if z < ZC - 6.5 and z > 2.0:
        xp = XC + 0.9 * math.sin(z * 0.16 + 0.7) + 0.4 * math.sin(z * 0.41)
        u = (x - xp) / 0.45
        m = math.exp(-u * u)
        m *= min(1.0, (ZC - 6.5 - z) / 3.0)
        return m
    return 0.0


@njit(cache=True)
def stone_sdf(px, py, pz, S, P, detail):
    cx = S[0]; cz = S[1]
    yaw = S[5]
    by = terrain(cx, cz) - (0.25 if S[10] >= 98.0 else 0.45)
    x = px - cx; y = py - by; z = pz - cz
    c = math.cos(yaw); s = math.sin(yaw)
    lx = c * x + s * z
    lz = -s * x + c * z
    # smooth max of facet planes (rounded edges)
    k = 0.04
    m = -1e9
    np_ = P.shape[0]
    for j in range(np_):
        dj = P[j, 0] * lx + P[j, 1] * y + P[j, 2] * lz - P[j, 3]
        if dj > m:
            m = dj
    acc = 0.0
    for j in range(np_):
        dj = P[j, 0] * lx + P[j, 1] * y + P[j, 2] * lz - P[j, 3]
        acc += math.exp((dj - m) / k)
    d = m + k * math.log(acc)
    d = max(d, -y - 0.2 + 0.0 * y)
    if detail and d < 0.35:
        sd = S[10] * 13.7
        n1 = fbm3(px * 0.8 + sd, py * 0.45, pz * 0.8, 3, 5)
        n2 = fbm3(px * 3.2, py * 2.2 + sd, pz * 3.2, 4, 9)
        run = vnoise2(lx * 6.0 + sd, y * 0.4, 23)
        cr = abs(vnoise2(lx * 2.5 + sd, y * 1.7 + lz * 2.0, 29) - 0.5)
        d += (n1 - 0.5) * 0.14 + (n2 - 0.5) * 0.07 + (run - 0.5) * 0.03 - 0.015 * math.exp(-cr * 14.0)
    return d


# figure: located in the centre of the ring
FX = XC + 0.25
FZ = ZC + 0.3


@njit(cache=True)
def figure_sdf(px, py, pz, t):
    gy = terrain(FX, FZ)
    x = (px - FX) / 1.12; y = (py - gy + 0.04) / 1.12; z = (pz - FZ) / 1.12
    rxz = math.sqrt(x * x + z * z)
    if rxz > 1.0 or y > 2.2 or y < -0.3:
        qa = max(rxz - 0.9, 0.0); qb = max(max(y - 2.1, -0.2 - y), 0.0)
        return max(math.sqrt(qa * qa + qb * qb), 0.02)
    ph = 2.0 * math.pi * t
    # wind pushes the lower robe to +x, periodic in t
    k = max(0.0, 1.0 - y / 1.38)
    x2 = x - k * k * (0.05 + 0.03 * math.sin(ph))
    z2 = z + k * k * 0.04
    yn = min(max(y / 1.38, 0.0), 1.0)
    rx = 0.31 + (0.165 - 0.31) * yn ** 0.8
    rz = 0.27 + (0.12 - 0.27) * yn ** 0.8
    if z2 < 0:
        rz *= 1.0 + 0.5 * k ** 4
    ang = math.atan2(z2, x2)
    fold_amp = 0.028 * (1.0 - yn) ** 1.2 + 0.005
    fold = math.sin(ang * 9.0 + 1.1 * math.sin(y * 2.3) + 0.8 * math.sin(ph + ang * 2.0) * (1.0 - yn)) \
        + 0.45 * math.sin(ang * 17.0 + 2.0 + y * 3.0)
    rr = math.sqrt((x2 / rx) ** 2 + (z2 / rz) ** 2)
    d_body = (rr - 1.0) * min(rx, rz) - fold_amp * fold
    hem = 0.0 + 0.035 * math.sin(ang * 3.0 + ph) + 0.025 * math.sin(ang * 5.0 - ph)
    d_body = max(d_body, hem - y)
    d_body = max(d_body, y - 1.30)
    # sloping shoulders
    sx = x / 0.195; sy = (y - 1.30) / 0.17; sz = z / 0.125
    d_sh = (math.sqrt(sx * sx + sy * sy + sz * sz) - 1.0) * 0.12
    kk = 0.07
    hb = min(max(0.5 + 0.5 * (d_sh - d_body) / kk, 0.0), 1.0)
    d = d_sh * (1 - hb) + d_body * hb - kk * hb * (1 - hb)
    # bunched hood lying on the back of the neck
    cx_ = x / 0.12; cy_ = (y - 1.42) / 0.075; cz_ = (z + 0.065) / 0.08
    d_hd = (math.sqrt(cx_ * cx_ + cy_ * cy_ + cz_ * cz_) - 1.0) * 0.065
    hb = min(max(0.5 + 0.5 * (d_hd - d) / 0.04, 0.0), 1.0)
    d = d_hd * (1 - hb) + d * hb - 0.04 * hb * (1 - hb)
    # neck + head tilted back (looking up)
    hx = x; hy = y - 1.565; hz = z + 0.05
    # rotate head ellipsoid back by ~35 degrees about x
    ca = 0.82; sa = 0.57
    ry_ = hy * ca - hz * sa; rz_ = hy * sa + hz * ca
    dh = math.sqrt((hx / 0.098) ** 2 + (ry_ / 0.118) ** 2 + (rz_ / 0.105) ** 2) - 1.0
    dh *= 0.098
    nx = x; ny = y - 1.50; nz = z + 0.02
    dn = math.sqrt(nx * nx + nz * nz) - 0.05
    dn = max(dn, abs(ny) - 0.07)
    dhead = min(dh, dn)
    return min(d, dhead) * 1.12


@njit(cache=True)
def figure_mat(px, py, pz):
    gy = terrain(FX, FZ)
    y = (py - gy) / 1.12
    if y > 1.475:
        return 4  # skin / head
    return 3      # robe


@njit(cache=True)
def scene_sdf(px, py, pz, t, with_fig, detail):
    # returns distance, material id (1 ground, 2 stone, 3 robe, 4 head)
    hgt = terrain(px, pz)
    d = (py - hgt) * 0.55
    mat = 1
    ns = STONES.shape[0]
    for i in range(ns):
        S = STONES[i]
        dx = px - S[0]; dz = pz - S[1]
        br = max(S[3], S[4]) * 0.6 + 0.5
        if S[10] >= 98.0:
            br = 2.2
        bd = math.sqrt(dx * dx + dz * dz) - br
        if bd > d:
            continue
        ds = stone_sdf(px, py, pz, S, PLANES[i], detail) * 0.7
        if ds < d:
            d = ds; mat = 2
    if with_fig:
        df = figure_sdf(px, py, pz, t) * 0.8
        if df < d:
            d = df
            mat = figure_mat(px, py, pz)
    return d, mat


@njit(cache=True)
def sdf_only(px, py, pz, t, with_fig):
    d, m = scene_sdf(px, py, pz, t, with_fig, True)
    return d


@njit(cache=True)
def soft_shadow(px, py, pz, lx, ly, lz, t, with_fig):
    res = 1.0
    tt = 0.05
    for i in range(56):
        d, m = scene_sdf(px + lx * tt, py + ly * tt, pz + lz * tt, t, with_fig, False)
        res = min(res, 10.0 * d / tt)
        if res < 0.005:
            return 0.0
        tt += min(max(d, 0.04), 1.2)
        if tt > 30.0 or py + ly * tt > 14.0:
            break
    return max(res, 0.0)


@njit(cache=True, parallel=True)
def render_region(W, H, f, eye_y, pitch, x0, y0, x1, y1, t, with_fig, Lk, out_L, out_m, out_d, out_w, oz0=0.0):
    cp = math.cos(pitch); sp = math.sin(pitch)
    for j in prange(y0, y1):
        for i in range(x0, x1):
            cx = (i + 0.5 - W * 0.5) / f
            cy = -(j + 0.5 - H * 0.5) / f
            dy = cy * cp + sp
            dz = -cy * sp + cp
            dx = cx
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + dz * dz)
            dx *= inv; dy *= inv; dz *= inv
            ox = 0.0; oy = eye_y; oz = oz0
            tt = 1.0
            hit = False
            mat = 0
            for s in range(420):
                px = ox + dx * tt; py = oy + dy * tt; pz = oz + dz * tt
                if py > 13.0 and dy > 0:
                    break
                d, mat = scene_sdf(px, py, pz, t, with_fig, True)
                if d < 0.0006 * tt:
                    hit = True
                    break
                tt += d
                if tt > 400.0:
                    break
            if not hit:
                out_L[j, i] = 0.0; out_m[j, i] = 0; out_d[j, i] = 1e9; out_w[j, i] = 0.0
                continue
            px = ox + dx * tt; py = oy + dy * tt; pz = oz + dz * tt
            e = 0.0015 * tt
            nx = sdf_only(px + e, py, pz, t, with_fig) - sdf_only(px - e, py, pz, t, with_fig)
            ny = sdf_only(px, py + e, pz, t, with_fig) - sdf_only(px, py - e, pz, t, with_fig)
            nz = sdf_only(px, py, pz + e, t, with_fig) - sdf_only(px, py, pz - e, t, with_fig)
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
            nx /= nl; ny /= nl; nz /= nl
            # ambient occlusion
            ao = 0.0; sca = 1.0
            for k in range(5):
                hr = 0.04 + 0.12 * k
                dd = sdf_only(px + nx * hr, py + ny * hr, pz + nz * hr, t, with_fig)
                ao += (hr - dd) * sca
                sca *= 0.7
            ao = min(max(1.0 - 1.6 * ao, 0.0), 1.0)
            if mat == 2:
                # fine granular bump on the stone (normal only)
                bs = 11.0; be = 0.02
                b0 = fbm3(px * bs, py * bs, pz * bs, 3, 131)
                gx = (fbm3((px + be) * bs, py * bs, pz * bs, 3, 131) - b0) / be
                gy_ = (fbm3(px * bs, (py + be) * bs, pz * bs, 3, 131) - b0) / be
                gz = (fbm3(px * bs, py * bs, (pz + be) * bs, 3, 131) - b0) / be
                bump = 0.045
                nx -= bump * gx; ny -= bump * gy_; nz -= bump * gz
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
                nx /= nl; ny /= nl; nz /= nl
            ndl = nx * Lk[0] + ny * Lk[1] + nz * Lk[2]
            sh = 0.0
            if ndl > 0:
                sh = soft_shadow(px + nx * 0.02, py + ny * 0.02, pz + nz * 0.02, Lk[0], Lk[1], Lk[2], t, with_fig)
            diff = max(ndl, 0.0) * sh
            # back light from the eclipse direction: long shadows toward the viewer
            bdl = nx * LB[0] + ny * LB[1] + nz * LB[2]
            bsh = 0.0
            if bdl > 0:
                bsh = soft_shadow(px + nx * 0.02, py + ny * 0.02, pz + nz * 0.02, LB[0], LB[1], LB[2], t, with_fig)
            back = max(bdl, 0.0) * bsh
            sky = 0.5 + 0.5 * ny
            # rim light from the eclipse (behind, high)
            ex = 0.0; ey = 0.45; ez = 0.89
            rim = max(0.0, nx * ex + ny * ey + nz * ez)
            fres = (1.0 + (nx * dx + ny * dy + nz * dz)) ** 3
            warm = 0.0
            if mat == 1:
                pm = path_mask(px, pz)
                hv = fbm2(px * 0.22, pz * 0.22, 3, 61)
                heather = min(max((hv - 0.50) * 6.0, 0.0), 1.0)
                g1 = fbm2(px * 1.7, pz * 1.7, 3, 71)
                alb = 0.24 + 0.22 * (g1 - 0.5)
                alb = alb * (1 - heather) + 0.13 * heather
                alb = alb * (1 - pm) + 0.48 * pm
                warm = 0.25 + 0.6 * pm + 0.5 * (g1 - 0.5)
            elif mat == 2:
                l1 = fbm3(px * 1.3, py * 1.3, pz * 1.3, 4, 81)
                lich = min(max((l1 - 0.52) * 5.0, 0.0), 1.0)
                l2 = fbm3(px * 7.0, py * 7.0, pz * 7.0, 2, 91)
                alb = 0.28 + 0.08 * lich + 0.14 * (l2 - 0.5)
                # crusty lichen rosettes and dark rain runnels
                lsp = vnoise3(px * 5.5, py * 5.5, pz * 5.5, 141)
                sp2 = vnoise3(px * 13.0, py * 13.0, pz * 13.0, 143)
                crust = min(max((lsp * 0.6 + sp2 * 0.4 - 0.62) * 9.0, 0.0), 1.0)
                alb = alb * (1 - crust) + 0.62 * crust
                rn = vnoise2(px * 9.0 + pz * 9.0, py * 0.35, 151)
                alb *= 1.0 - 0.35 * min(max((rn - 0.6) * 4.0, 0.0), 1.0)
                # darker, damp base
                gy = terrain(px, pz)
                damp = min(max(1.0 - (py - gy) / 0.6, 0.0), 1.0)
                alb *= 1.0 - 0.45 * damp
                warm = 0.15 + 0.5 * lich
            elif mat == 3:
                alb = 0.36
                warm = 1.0
            else:
                alb = 0.22
                warm = 0.3
            L = alb * (1.5 * diff + 1.3 * back + 0.20 * sky * ao + 0.30 * rim * fres * ao) * (0.5 + 0.5 * ao)
            out_L[j, i] = L
            out_m[j, i] = mat
            out_d[j, i] = tt
            out_w[j, i] = warm


def camera(scale=1.0):
    W = int(round(1080 * scale)); H = int(round(1920 * scale))
    f = 2000.0 * scale
    eye_y = terrain(XC, ZC) + 0.95
    pitch = math.radians(6.2)
    return W, H, f, eye_y, pitch


LK = np.array([-0.78, 0.40, -0.30])
LK = LK / np.linalg.norm(LK)


def render_static(scale=1.0):
    W, H, f, eye_y, pitch = camera(scale)
    L = np.zeros((H, W)); m = np.zeros((H, W), np.int32); d = np.zeros((H, W)); w = np.zeros((H, W))
    render_region(W, H, f, eye_y, pitch, 0, 0, W, H, 0.0, False, LK, L, m, d, w)
    return L, m, d, w


def project(P, scale=1.0):
    W, H, f, eye_y, pitch = camera(scale)
    vx = P[..., 0]; vy = P[..., 1] - eye_y; vz = P[..., 2]
    cp = math.cos(pitch); sp = math.sin(pitch)
    zc = vy * sp + vz * cp
    yc = vy * cp - vz * sp
    return W * 0.5 + f * vx / zc - 0.5, H * 0.5 - f * yc / zc - 0.5, np.sqrt(vx * vx + vy * vy + vz * vz)


def figure_bbox(scale=1.0):
    gy = terrain(FX, FZ)
    pts = []
    for dx in (-0.8, 0.8):
        for dz in (-0.8, 0.8):
            for dy in (-0.2, 2.0):
                pts.append([FX + dx, gy + dy, FZ + dz])
    sx, sy, _ = project(np.array(pts), scale)
    W, H, *_ = camera(scale)
    return (max(0, int(sx.min()) - 4), max(0, int(sy.min()) - 4),
            min(W, int(sx.max()) + 6), min(H, int(sy.max()) + 6))


def render_figure(t, scale=1.0):
    W, H, f, eye_y, pitch = camera(scale)
    x0, y0, x1, y1 = figure_bbox(scale)
    L = np.zeros((H, W)); m = np.zeros((H, W), np.int32); d = np.zeros((H, W)); w = np.zeros((H, W))
    render_region(W, H, f, eye_y, pitch, x0, y0, x1, y1, t, True, LK, L, m, d, w)
    sl = (slice(y0, y1), slice(x0, x1))
    return sl, L[sl], m[sl], d[sl], w[sl]
