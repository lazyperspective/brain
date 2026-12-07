"""Numba SDF ray-marcher for the labyrinth scene.

World: y up, floor y=0, labyrinth disc centred on the origin.
Outputs per pixel: luminance, material id, hit distance, red emission.
"""
import math
import numpy as np
from numba import njit, prange

# materials
M_NONE, M_WALL, M_FLOOR, M_ROCK, M_FIG, M_CLOTH, M_TORCH, M_MINO, M_EYE, M_AXE, M_ALTAR = 0, 1, 2, 3, 10, 11, 12, 20, 21, 22, 30

TWO_PI = 2.0 * math.pi


@njit(cache=True)
def hash11(n):
    m = int(math.floor(n * 7.0)) * 2654435761
    m = (m ^ (m >> 15)) * 2246822519
    m = m ^ (m >> 13)
    return (m & 0xFFFFFF) / 16777215.0


@njit(cache=True)
def hash21(a, b):
    m = int(math.floor(a * 7.0)) * 2654435761 + int(math.floor(b * 3.0)) * 40503 + 12345
    m = (m ^ (m >> 15)) * 2246822519
    m = m ^ (m >> 13)
    return (m & 0xFFFFFF) / 16777215.0


@njit(cache=True)
def ihash3(x, y, z):
    n = (x * 73856093) ^ (y * 19349663) ^ (z * 83492791)
    n = (n ^ (n >> 13)) * 1274126177
    n = n ^ (n >> 16)
    return (n & 0xFFFFFF) / 16777215.0


@njit(cache=True, fastmath=True)
def vnoise3(x, y, z):
    fx0 = math.floor(x); fy0 = math.floor(y); fz0 = math.floor(z)
    ix = int(fx0); iy = int(fy0); iz = int(fz0)
    fx = x - fx0; fy = y - fy0; fz = z - fz0
    ux = fx * fx * (3 - 2 * fx); uy = fy * fy * (3 - 2 * fy); uz = fz * fz * (3 - 2 * fz)
    res = 0.0
    for dz in range(2):
        for dy in range(2):
            for dx in range(2):
                h = ihash3(ix + dx, iy + dy, iz + dz)
                wx = ux if dx == 1 else 1 - ux
                wy = uy if dy == 1 else 1 - uy
                wz = uz if dz == 1 else 1 - uz
                res += h * wx * wy * wz
    return res


@njit(cache=True, fastmath=True)
def smin(a, b, k):
    if k <= 0.0:
        return min(a, b)
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


# ---------------------------------------------------------------- maze
@njit(cache=True, fastmath=True)
def maze_sdf(px, py, pz, arc, rad, NS, R0, W, thick, Hw):
    """returns (distance, u-coordinate along nearest wall, wall id hash, kind)"""
    N = NS.shape[0]
    rho = math.sqrt(px * px + pz * pz)
    th = math.atan2(pz, px)
    if th < 0:
        th += TWO_PI
    best = 1e9
    pil = 1e9
    bu = 0.0
    bid = 0.0
    kf = (rho - R0) / W + 1.0
    k0 = int(math.floor(kf))
    for k in range(k0, k0 + 2):
        if k < 1 or k > N + 1:
            continue
        n = NS[min(k, N) - 1]
        r = R0 + (k - 1) * W
        s = int(th / TWO_PI * n)
        for ds in range(-1, 2):
            j = (s + ds) % n
            if arc[k, j] == 0:
                continue
            a0 = j / n * TWO_PI
            a1 = (j + 1) / n * TWO_PI
            dth = th - a0
            if dth < 0:
                dth += TWO_PI
            if dth <= a1 - a0:
                d = abs(rho - r)
                u = r * th
            else:
                ex = r * math.cos(a0) - px; ez = r * math.sin(a0) - pz
                d0 = math.sqrt(ex * ex + ez * ez)
                ex = r * math.cos(a1) - px; ez = r * math.sin(a1) - pz
                d1 = math.sqrt(ex * ex + ez * ez)
                if d0 < d1:
                    d = d0; u = r * a0
                else:
                    d = d1; u = r * a1
            if d < best:
                best = d
                bu = u
                bid = k * 61.0 + j * 1.0
    i0 = int(math.floor((rho - R0) / W)) + 1
    for ii in range(i0 - 1, i0 + 2):
        if ii < 1 or ii > N:
            continue
        n = NS[ii - 1]
        b = int(math.floor(th / TWO_PI * n + 0.5))
        r0 = R0 + (ii - 1) * W
        r1 = r0 + W
        for db in range(-1, 2):
            bb = (b + db) % n
            if rad[ii, bb] == 0:
                continue
            a = bb / n * TWO_PI
            c = math.cos(a); s_ = math.sin(a)
            t = px * c + pz * s_
            if t < r0:
                t = r0
            if t > r1:
                t = r1
            ex = px - t * c; ez = pz - t * s_
            d = math.sqrt(ex * ex + ez * ez)
            if d < best:
                best = d
                bu = t + 50.0
                bid = 1000.0 + ii * 61.0 + bb
            # pillars at both ends of every radial wall
            for e in range(2):
                rr = r0 if e == 0 else r1
                ex = px - rr * c; ez = pz - rr * s_
                dp = math.sqrt(ex * ex + ez * ez)
                if dp < pil:
                    pil = dp
    if best > 0.5:
        best = 0.5
    d2 = best - thick * 0.5
    # top: block-wise irregular height, a few ruined stretches
    blk = math.floor(bu / 0.42)
    hv = hash21(bid, blk)
    htop = Hw - 0.05 * hv * hv
    ruin = hash11(bid * 3.1)
    if ruin > 0.88:
        # broken stretch: lower and jagged
        htop -= (0.25 + 0.35 * hash21(bid, blk + 7.0)) * (ruin - 0.88) / 0.12
    dy = py - htop
    # extrusion
    ox = max(d2, 0.0); oy = max(dy, 0.0)
    d = min(max(d2, dy), 0.0) + math.sqrt(ox * ox + oy * oy)
    # masonry: rustication and joints on faces (only close to the surface)
    if d < 0.04:
        course = math.floor(py / 0.25)
        uu = bu + (0.27 if (course % 2) == 0 else 0.0)
        bj = math.floor(uu / 0.54)
        fy = py / 0.25 - course
        fu = uu / 0.54 - bj
        gy = min(fy, 1 - fy) * 0.25
        gu = min(fu, 1 - fu) * 0.54
        g = min(gy, gu)
        groove = max(0.0, 1.0 - g / 0.022)
        d += 0.014 * groove * groove
        d -= 0.010 * hash21(bid + course * 13.0, bj)
        # weathering
        d += 0.012 * (vnoise3(px * 9.0, py * 9.0, pz * 9.0) - 0.5)
    # pillar: shaft + capital, a little taller than the wall
    if pil < 0.0:
        rs = 0.165 + 0.004 * math.cos(math.atan2(pz, px) * 0.0)
        dsh = pil - rs
        dcap = pil - 0.205
        y0 = Hw + 0.04
        cap_lo = Hw - 0.02
        cap_hi = Hw + 0.1
        d_sh = max(dsh, py - y0)
        d_cp = max(dcap, max(py - cap_hi, cap_lo - py))
        dp = min(d_sh, d_cp)
        dp = max(dp, -py - 0.1)
        if dp < d:
            d = dp
    return d, bu, bid


@njit(cache=True, fastmath=True)
def floor_sdf(px, py, pz, Rplat):
    rho = math.sqrt(px * px + pz * pz)
    # island body tapering below
    d = max(py, rho - (Rplat + 0.45 * min(py, 0.0)))
    d = max(d, -py - 5.0)
    if d < 0.05 and py > -0.2 and rho < Rplat + 0.05:
        # flagstones
        sx = 0.38
        row = math.floor(pz / sx)
        xx = px + (0.19 if (row % 2) == 0 else 0.0)
        col = math.floor(xx / sx)
        fx = xx / sx - col
        fz = pz / sx - row
        g = min(min(fx, 1 - fx), min(fz, 1 - fz)) * sx
        groove = max(0.0, 1.0 - g / 0.02)
        d += 0.012 * groove
        d -= 0.006 * hash21(row, col)
        d += 0.006 * (vnoise3(px * 11.0, 0.0, pz * 11.0) - 0.5)
    # rim bevel underside roughness
    if py < -0.05:
        d += 0.12 * (vnoise3(px * 2.3, py * 2.3, pz * 2.3) - 0.5)
    return d


@njit(cache=True, fastmath=True)
def altar_sdf(px, py, pz):
    # low round altar / broken column drum in the arena
    rho = math.sqrt(px * px + pz * pz)
    d1 = max(rho - 0.34, py - 0.16)
    d2 = max(rho - 0.24, py - 0.38)
    # fluting on the drum
    th = math.atan2(pz, px)
    d2 += 0.012 * (0.5 + 0.5 * math.cos(th * 16.0))
    d = min(d1, d2)
    d = max(d, -py - 0.1)
    return d


@njit(cache=True, fastmath=True)
def rocks_sdf(px, py, pz, rocks):
    best = 1e9
    for i in range(rocks.shape[0]):
        cx = rocks[i, 0]; cy = rocks[i, 1]; cz = rocks[i, 2]; r = rocks[i, 3]
        ex = px - cx; ey = py - cy; ez = pz - cz
        dd = math.sqrt(ex * ex + ey * ey + ez * ez) - r
        if dd < best + r * 0.5:
            sd = rocks[i, 4]
            f = 2.2 / r
            dd += r * 0.35 * (vnoise3(ex * f + sd, ey * f, ez * f) - 0.5)
            # flat broken top (they are fragments of the floor)
            dd = max(dd, ey - r * 0.35)
            dd *= 0.8
        if dd < best:
            best = dd
    return best


# ---------------------------------------------------------------- figure primitives
# prim layout: 0 type, 1 mat, 2 blend, 3-5 a, 6-8 b, 9 ra, 10 rb, 11-13 radii, 14-22 rot (world->prim, row major), 23-25 extra

@njit(cache=True, fastmath=True)
def round_cone(px, py, pz, ax, ay, az, bx, by, bz, r1, r2):
    bax = bx - ax; bay = by - ay; baz = bz - az
    l2 = bax * bax + bay * bay + baz * baz
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pax = px - ax; pay = py - ay; paz = pz - az
    y = pax * bax + pay * bay + paz * baz
    z = y - l2
    qx = pax * l2 - bax * y; qy = pay * l2 - bay * y; qz = paz * l2 - baz * y
    x2 = qx * qx + qy * qy + qz * qz
    y2 = y * y * l2
    z2 = z * z * l2
    k = math.copysign(1.0, rr) * rr * rr * x2
    if math.copysign(1.0, z) * a2 * z2 > k:
        return math.sqrt(x2 + z2) * il2 - r2
    if math.copysign(1.0, y) * a2 * y2 < k:
        return math.sqrt(x2 + y2) * il2 - r1
    return (math.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1


@njit(cache=True, fastmath=True)
def prim_sdf(P, i, px, py, pz):
    t = int(P[i, 0])
    if t == 0:
        ex = px - P[i, 3]; ey = py - P[i, 4]; ez = pz - P[i, 5]
        return math.sqrt(ex * ex + ey * ey + ez * ez) - P[i, 9]
    if t == 1:
        return round_cone(px, py, pz, P[i, 3], P[i, 4], P[i, 5], P[i, 6], P[i, 7], P[i, 8], P[i, 9], P[i, 10])
    ex = px - P[i, 3]; ey = py - P[i, 4]; ez = pz - P[i, 5]
    qx = P[i, 14] * ex + P[i, 15] * ey + P[i, 16] * ez
    qy = P[i, 17] * ex + P[i, 18] * ey + P[i, 19] * ez
    qz = P[i, 20] * ex + P[i, 21] * ey + P[i, 22] * ez
    if t == 2:
        rx = P[i, 11]; ry = P[i, 12]; rz = P[i, 13]
        k0 = math.sqrt((qx / rx) ** 2 + (qy / ry) ** 2 + (qz / rz) ** 2)
        k1 = math.sqrt((qx / (rx * rx)) ** 2 + (qy / (ry * ry)) ** 2 + (qz / (rz * rz)) ** 2)
        if k1 < 1e-9:
            return -min(rx, min(ry, rz))
        return k0 * (k0 - 1.0) / k1
    if t == 3:
        r = P[i, 9]
        dx = abs(qx) - P[i, 11] + r; dy = abs(qy) - P[i, 12] + r; dz = abs(qz) - P[i, 13] + r
        ox = max(dx, 0.0); oy = max(dy, 0.0); oz = max(dz, 0.0)
        return math.sqrt(ox * ox + oy * oy + oz * oz) + min(max(dx, max(dy, dz)), 0.0) - r
    if t == 4:
        # skirt: tapered cone along local -y from a, length P[10]... radii ra (top) rb(bottom) via 11,12; folds 23 amp 24 freq 25 phase
        L = P[i, 13]
        h = -qy / L
        hc = min(max(h, 0.0), 1.0)
        rr = P[i, 11] + (P[i, 12] - P[i, 11]) * hc
        ang = math.atan2(qz, qx)
        rr += P[i, 23] * hc * math.sin(ang * P[i, 24] + P[i, 25] + h * 2.0)
        rho = math.sqrt(qx * qx + qz * qz)
        dside = (rho - rr) * 0.8
        dcap = max(qy, -qy - L)
        return max(dside, dcap)
    if t == 5:
        # cloak sheet hanging along local -y, billowing toward +z (back)
        L = P[i, 13]
        h = min(max(-qy / L, 0.0), 1.0)
        wdt = P[i, 11] * (1.0 + 0.55 * h)
        bil = P[i, 12]
        xs = qx / max(wdt, 1e-3)
        zs = bil * h ** 1.4 + 0.10 * P[i, 11] * (1 - xs * xs) * (0.3 + h) \
            + P[i, 23] * h * math.sin(qx * P[i, 24] + P[i, 25] + h * 3.0)
        d = abs(qz - zs) * 0.55 - P[i, 9]
        d = max(d, (abs(qx) - wdt) * 0.8)
        d = max(d, max(qy, -qy - L))
        return d
    if t == 6:
        # crest: elliptic-section torus in the y-z plane, upper part only
        ra = P[i, 9]; hh = P[i, 11]; ww = P[i, 12]
        l = math.sqrt(qy * qy + qz * qz) - ra
        d = (math.sqrt((l / hh) ** 2 + (qx / ww) ** 2) - 1.0) * min(hh, ww)
        d = max(d, -qy + P[i, 13])
        return d
    if t == 7:
        # axe blade: thin crescent slab in local x-y plane (thickness z)
        rx = P[i, 11]; ry = P[i, 12]; th = P[i, 13]
        e = math.sqrt((qx / rx) ** 2 + (qy / ry) ** 2)
        d2 = (e - 1.0) * min(rx, ry)
        d2 = max(d2, -qx)  # half disc
        # concave inner cut
        cx = qx + rx * 0.55
        d2 = max(d2, -(math.sqrt(cx * cx + qy * qy) - rx * 0.75))
        dz = abs(qz) - th * (1.0 - 0.6 * min(max(qx / rx, 0.0), 1.0))
        return max(d2, dz)
    return 1e9


@njit(cache=True, fastmath=True)
def figure_sdf(figs, P, f, px, py, pz):
    ox = figs[f, 0]; oy = figs[f, 1]; oz = figs[f, 2]
    ch = figs[f, 3]; sh = figs[f, 4]; sc = figs[f, 5]
    wx = px - ox; wy = py - oy; wz = pz - oz
    lx = (ch * wx - sh * wz) / sc
    ly = wy / sc
    lz = (sh * wx + ch * wz) / sc
    s0 = int(figs[f, 10]); s1 = int(figs[f, 11])
    d = 1e9
    mat = 0
    for i in range(s0, s1):
        di = prim_sdf(P, i, lx, ly, lz)
        if di < d:
            mat = int(P[i, 1])
        d = smin(d, di, P[i, 2])
    return d * sc, mat


@njit(cache=True, fastmath=True)
def scene(px, py, pz, arc, rad, NS, G, figs, P, rocks):
    """returns distance and material"""
    R0 = G[0]; W = G[1]; thick = G[2]; Hw = G[3]; Rplat = G[4]
    d = 1e9
    mat = 0
    rho2 = px * px + pz * pz
    if rho2 < (Rplat + 0.3) ** 2 and py < Hw + 0.2:
        dm, bu, bid = maze_sdf(px, py, pz, arc, rad, NS, R0, W, thick, Hw)
        d = dm
        mat = M_WALL
    elif py >= Hw + 0.2:
        d = py - (Hw + 0.15)
    df = floor_sdf(px, py, pz, Rplat)
    if df < d:
        d = df
        mat = M_FLOOR
    da = altar_sdf(px - G[5], py, pz - G[6])
    if da < d:
        d = da
        mat = M_ALTAR
    if rocks.shape[0] > 0:
        dr = rocks_sdf(px, py, pz, rocks)
        if dr < d:
            d = dr
            mat = M_ROCK
    for f in range(figs.shape[0]):
        ex = px - figs[f, 6]; ey = py - figs[f, 7]; ez = pz - figs[f, 8]
        db = math.sqrt(ex * ex + ey * ey + ez * ez) - figs[f, 9]
        if db > 0.05:
            if db < d:
                d = db
                mat = 0
        else:
            dfg, mf = figure_sdf(figs, P, f, px, py, pz)
            if dfg < d:
                d = dfg
                mat = mf
    return d, mat


@njit(cache=True, fastmath=True)
def calc_normal(px, py, pz, arc, rad, NS, G, figs, P, rocks, e):
    d1, m = scene(px + e, py - e, pz - e, arc, rad, NS, G, figs, P, rocks)
    d2, m = scene(px - e, py - e, pz + e, arc, rad, NS, G, figs, P, rocks)
    d3, m = scene(px - e, py + e, pz - e, arc, rad, NS, G, figs, P, rocks)
    d4, m = scene(px + e, py + e, pz + e, arc, rad, NS, G, figs, P, rocks)
    nx = d1 - d2 - d3 + d4
    ny = -d1 - d2 + d3 + d4
    nz = -d1 + d2 - d3 + d4
    l = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


@njit(cache=True, fastmath=True)
def soft_shadow(px, py, pz, lx, ly, lz, tmax, k, arc, rad, NS, G, figs, P, rocks):
    res = 1.0
    t = 0.03
    ph = 1e10
    for it in range(120):
        if t > tmax:
            break
        h, m = scene(px + lx * t, py + ly * t, pz + lz * t, arc, rad, NS, G, figs, P, rocks)
        if h < 0.0005:
            return 0.0
        y = h * h / (2.0 * ph)
        dd = math.sqrt(max(h * h - y * y, 0.0))
        res = min(res, k * dd / max(1e-4, t - y))
        ph = h
        t += min(max(h * 0.8, 0.006), 0.1)
    res = min(max(res, 0.0), 1.0)
    return res * res * (3.0 - 2.0 * res)


@njit(cache=True, fastmath=True)
def ambient_occ(px, py, pz, nx, ny, nz, arc, rad, NS, G, figs, P, rocks, scale):
    occ = 0.0
    sca = 1.0
    for i in range(5):
        h = scale * (0.02 + 0.12 * i)
        d, m = scene(px + nx * h, py + ny * h, pz + nz * h, arc, rad, NS, G, figs, P, rocks)
        occ += (h - d) * sca
        sca *= 0.75
    return min(max(1.0 - 2.2 * occ / scale, 0.0), 1.0)


@njit(cache=True, parallel=True, fastmath=True)
def render(Wd, Ht, cam, arc, rad, NS, G, figs, P, rocks, L, out_lum, out_mat, out_t, out_red):
    """cam: [pos3, fwd3, right3, up3, tan_half_fov_x, shift_x, shift_y]
    L: lights [moon dir3, moon I, torch pos3, torch I, ambient, eye glow, rim, torch_radius]"""
    aspect = Ht / Wd
    for yy in prange(Ht):
        for xx in range(Wd):
            u = ((xx + 0.5) / Wd * 2.0 - 1.0) * cam[12] + cam[13]
            v = (1.0 - (yy + 0.5) / Ht * 2.0) * cam[12] * aspect + cam[14]
            dx = cam[3] + u * cam[6] + v * cam[9]
            dy = cam[4] + u * cam[7] + v * cam[10]
            dz = cam[5] + u * cam[8] + v * cam[11]
            l = math.sqrt(dx * dx + dy * dy + dz * dz)
            dx /= l; dy /= l; dz /= l
            ox = cam[0]; oy = cam[1]; oz = cam[2]
            # skip empty air down to just above wall tops
            t = 0.0
            top = G[3] + 0.6
            if oy > top and dy < 0:
                t = (oy - top) / (-dy)
            hit = False
            mat = 0
            for it in range(260):
                px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
                d, mat = scene(px, py, pz, arc, rad, NS, G, figs, P, rocks)
                if d < 0.0007 * (1.0 + t * 0.3):
                    hit = True
                    break
                t += d * 0.85
                if t > G[7] or py < -8.0:
                    break
            if not hit:
                out_lum[yy, xx] = 0.0
                out_mat[yy, xx] = 0
                out_t[yy, xx] = 1e9
                out_red[yy, xx] = 0.0
                continue
            px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
            nx, ny, nz = calc_normal(px, py, pz, arc, rad, NS, G, figs, P, rocks, 0.0015 * (1.0 + t * 0.05))
            # albedo
            alb = 0.8
            fig = mat >= 10
            if mat == M_FLOOR:
                alb = 0.55
            elif mat == M_ROCK:
                alb = 0.5
            elif mat == M_WALL:
                alb = 0.78
            elif mat == M_FIG:
                alb = 1.0
            elif mat == M_CLOTH:
                alb = 0.85
            elif mat == M_TORCH:
                alb = 0.6
            elif mat == M_MINO:
                alb = 0.5
            elif mat == M_AXE:
                alb = 0.8
            elif mat == M_ALTAR:
                alb = 0.85
            # moon
            mlx = L[0]; mly = L[1]; mlz = L[2]
            ndl = nx * mlx + ny * mly + nz * mlz
            moon = 0.0
            if ndl > 0:
                tmx = (G[3] + 0.8 - py) / max(mly, 0.05)
                sh = soft_shadow(px + nx * 0.012, py + ny * 0.012, pz + nz * 0.012, mlx, mly, mlz, tmx, 22.0,
                                 arc, rad, NS, G, figs, P, rocks)
                # drifting cloud shadows (offset moves on a closed loop -> periodic)
                cl = vnoise3(px * 0.33 + L[12], 0.5, pz * 0.33 + L[13]) * 0.65 + vnoise3(px * 0.8 + L[13], 2.5, pz * 0.8 - L[12]) * 0.35
                cl = min(max((cl - 0.28) * 2.4, 0.0), 1.0)
                moon = ndl * sh * L[3] * (0.3 + 0.7 * cl)
            # torch
            torch = 0.0
            tx = L[4] - px; ty = L[5] - py; tz = L[6] - pz
            td = math.sqrt(tx * tx + ty * ty + tz * tz)
            if td < L[11] and L[7] > 0:
                tx /= td; ty /= td; tz /= td
                ndt = nx * tx + ny * ty + nz * tz
                if ndt > 0:
                    sh = soft_shadow(px + nx * 0.012, py + ny * 0.012, pz + nz * 0.012, tx, ty, tz, td - 0.06, 24.0,
                                     arc, rad, NS, G, figs, P, rocks)
                    fall = 1.0 / (1.0 + (td / 0.32) ** 2)
                    fall *= max(0.0, 1.0 - td / L[11])
                    torch = (0.35 + 0.65 * ndt) * sh * fall * L[7]
            ao = ambient_occ(px, py, pz, nx, ny, nz, arc, rad, NS, G, figs, P, rocks, 0.35 if not fig else 0.12)
            # sky light: what a deep corridor sees of the sky falls off toward the floor
            hf = min(max(py / G[3], 0.0), 1.0)
            hf = hf * hf
            sky = L[8] * (0.25 + 0.75 * hf) * (0.6 + 0.4 * max(ny, 0.0)) * ao
            lum = alb * (moon + torch + sky)
            # sculptural rim for figures
            if fig:
                vd = -(nx * dx + ny * dy + nz * dz)
                rim = (1.0 - max(vd, 0.0)) ** 3
                lum += L[10] * rim * (0.4 + 0.6 * ao)
                lum *= (0.75 + 0.25 * ao)
            red = 0.0
            if mat == M_EYE:
                red = L[9]
                lum += 0.15 * L[9]
            out_lum[yy, xx] = lum
            out_mat[yy, xx] = mat
            out_t[yy, xx] = t
            out_red[yy, xx] = red
