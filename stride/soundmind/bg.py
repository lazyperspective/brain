"""Background city street: analytic ray tracing in numba.

Outputs two shadings per pixel (overcast grey world, warm dawn world) plus
world position / depth so the colour flood can be resolved per pixel.
"""
import numpy as np
import numba as nb

ROAD_Y1 = 9.5          # far curb
CURB_H = 0.14
FACADE_Y = 14.0
CENTER_Y = 2.3


def build_city(seed=7):
    rng = np.random.default_rng(seed)
    blds, boxes, awns, poles = [], [], [], []
    walls = [(0.80, 0.76, 0.68), (0.62, 0.60, 0.57), (0.72, 0.66, 0.58), (0.55, 0.40, 0.32),
             (0.70, 0.73, 0.70), (0.84, 0.82, 0.78), (0.36, 0.30, 0.26), (0.60, 0.66, 0.70)]
    signs = [(0.18, 0.32, 0.36), (0.60, 0.22, 0.16), (0.82, 0.62, 0.28), (0.20, 0.20, 0.24),
             (0.86, 0.84, 0.78), (0.34, 0.46, 0.34)]
    awcols = [(0.76, 0.34, 0.22), (0.16, 0.42, 0.44), (0.86, 0.64, 0.30), (0.84, 0.48, 0.40),
              (0.30, 0.34, 0.44)]
    x = -60.0
    i = 0
    while x < 30:
        w = rng.uniform(4.2, 8.5)
        yf = FACADE_Y + rng.choice([0.0, 0.0, 0.35, 0.7])
        fl = rng.choice([1, 2, 2, 3], p=[0.35, 0.3, 0.25, 0.1])
        h = 3.2 + 2.9 * (fl - 1) + rng.uniform(0.3, 0.8)
        style = rng.integers(0, 4)
        wall = walls[rng.integers(len(walls))]
        shop = rng.choice([0, 0, 1, 2])
        sign = signs[rng.integers(len(signs))]
        has_aw = 1.0 if (shop != 1 and rng.random() < 0.6) else 0.0
        awc = awcols[rng.integers(len(awcols))]
        roof = 1.0 if rng.random() < 0.45 else 0.0
        b = [x, x + w, yf, h, style, *wall, shop, *sign, rng.uniform(0, 100), fl, has_aw, *awc, roof]
        blds.append(b)
        boxes.append([x, yf, 0.0, x + w, yf + 12.0, h, 0, i, *wall])
        if roof:
            boxes.append([x - 0.15, yf - 0.55, h - 0.35, x + w + 0.15, yf + 1.0, h - 0.05, 1, i, 0.22, 0.24, 0.27])
        if has_aw:
            awns.append([x + 0.25, x + w - 0.25, yf, 2.95, 1.15, 0.42, *awc])
            boxes.append([x + 0.25, yf - 1.17, 2.32, x + w - 0.25, yf - 1.13, 2.55, 6, len(awns) - 1, *awc])
        # vending machine on some
        if rng.random() < 0.28:
            vx = x + rng.uniform(0.4, max(0.5, w - 1.6))
            boxes.append([vx, yf - 0.75, CURB_H, vx + 1.0, yf - 0.02, CURB_H + 1.83, 2, i, 0.88, 0.88, 0.86])
        # AC units on upper floors
        if fl >= 2 and rng.random() < 0.7:
            ax_ = x + rng.uniform(0.5, w - 1.2)
            az = 3.4 + 2.9 * rng.integers(0, fl - 1)
            boxes.append([ax_, yf - 0.32, az, ax_ + 0.8, yf, az + 0.6, 3, i, 0.80, 0.80, 0.78])
        # planter
        if rng.random() < 0.35:
            px_ = x + rng.uniform(0.3, w - 1.0)
            boxes.append([px_, yf - 0.55, CURB_H, px_ + 0.8, yf - 0.05, CURB_H + 0.45, 7, i, 0.42, 0.36, 0.30])
        x += w + (rng.uniform(2.5, 5.0) if rng.random() < 0.18 else 0.0)
        i += 1
    # distant skyline in haze
    xs = -140.0
    while xs < 80:
        w = rng.uniform(10, 22)
        h = rng.uniform(14, 46)
        y0 = rng.uniform(70, 110)
        boxes.append([xs, y0, 0, xs + w, y0 + 15, h, 5, 0, 0.6, 0.6, 0.62])
        xs += w + rng.uniform(-3, 6)
    for px in (-38.0, -12.5, 13.5):
        poles.append([px, ROAD_Y1 + 0.45, 0.15, 9.2])
        boxes.append([px - 0.08, ROAD_Y1 - 0.3, 8.1, px + 0.08, ROAD_Y1 + 1.2, 8.22, 4, 0, 0.3, 0.3, 0.3])
        boxes.append([px - 0.08, ROAD_Y1 - 0.2, 7.3, px + 0.08, ROAD_Y1 + 1.1, 7.4, 4, 0, 0.3, 0.3, 0.3])
    return (np.array(blds, dtype=np.float64), np.array(boxes, dtype=np.float64),
            np.array(awns, dtype=np.float64), np.array(poles, dtype=np.float64))


# ------------------------------------------------------------------ noise
@nb.njit(cache=True, fastmath=True)
def hash3(x, y, z):
    h = (x * 374761393 + y * 668265263 + z * 1274126177) & 0x7fffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0x7fffffff
    return ((h ^ (h >> 16)) & 0xffff) / 65535.0


@nb.njit(cache=True, fastmath=True)
def vnoise(x, y, z):
    ix, iy, iz = int(np.floor(x)), int(np.floor(y)), int(np.floor(z))
    fx, fy, fz = x - ix, y - iy, z - iz
    ux, uy, uz = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy), fz * fz * (3 - 2 * fz)
    a = hash3(ix, iy, iz) + (hash3(ix + 1, iy, iz) - hash3(ix, iy, iz)) * ux
    b = hash3(ix, iy + 1, iz) + (hash3(ix + 1, iy + 1, iz) - hash3(ix, iy + 1, iz)) * ux
    c = hash3(ix, iy, iz + 1) + (hash3(ix + 1, iy, iz + 1) - hash3(ix, iy, iz + 1)) * ux
    d = hash3(ix, iy + 1, iz + 1) + (hash3(ix + 1, iy + 1, iz + 1) - hash3(ix, iy + 1, iz + 1)) * ux
    e = a + (b - a) * uy
    f = c + (d - c) * uy
    return e + (f - e) * uz


@nb.njit(cache=True, fastmath=True)
def fbm(x, y, z, oct):
    s = 0.0
    a = 0.5
    for k in range(oct):
        s += a * vnoise(x, y, z)
        x *= 2.03
        y *= 2.01
        z *= 1.97
        a *= 0.5
    return s


@nb.njit(cache=True, fastmath=True)
def sstep(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ geometry
@nb.njit(cache=True, fastmath=True)
def ray_box(ox, oy, oz, dx, dy, dz, b):
    tmin = -1e9
    tmax = 1e9
    ax = 0
    sg = 1.0
    for k in range(3):
        o = ox if k == 0 else (oy if k == 1 else oz)
        d = dx if k == 0 else (dy if k == 1 else dz)
        lo = b[k]
        hi = b[k + 3]
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return 1e9, 0, 0.0
            continue
        t1 = (lo - o) / d
        t2 = (hi - o) / d
        s = -1.0
        if t1 > t2:
            t1, t2 = t2, t1
            s = 1.0
        if t1 > tmin:
            tmin = t1
            ax = k
            sg = s
        if t2 < tmax:
            tmax = t2
    if tmax < max(tmin, 1e-4):
        return 1e9, 0, 0.0
    if tmin < 1e-4:
        return 1e9, 0, 0.0
    return tmin, ax, sg


@nb.njit(cache=True, fastmath=True)
def trace(ox, oy, oz, dx, dy, dz, boxes, awns, poles, any_hit, tlim):
    """returns t, kind, idx, nx, ny, nz.
    kinds: 0 sky, 1 road, 2 sidewalk, 3 curb, 10+k box kind, 20 awning, 21 pole"""
    bt = tlim
    kind = 0
    idx = -1
    nx, ny, nz = 0.0, 0.0, 1.0
    if dz < 0:
        t = (CURB_H - oz) / dz
        if t > 1e-4 and t < bt and oy + dy * t >= ROAD_Y1:
            bt, kind, nx, ny, nz = t, 2, 0.0, 0.0, 1.0
        t = (0.0 - oz) / dz
        if t > 1e-4 and t < bt and oy + dy * t < ROAD_Y1:
            bt, kind, nx, ny, nz = t, 1, 0.0, 0.0, 1.0
    if dy != 0:
        t = (ROAD_Y1 - oy) / dy
        z = oz + dz * t
        if t > 1e-4 and t < bt and z >= 0 and z <= CURB_H:
            bt, kind, nx, ny, nz = t, 3, 0.0, -np.sign(dy), 0.0
    if any_hit and bt < tlim:
        return bt, kind, idx, nx, ny, nz
    for i in range(boxes.shape[0]):
        t, ax, sg = ray_box(ox, oy, oz, dx, dy, dz, boxes[i])
        if t < bt:
            bt = t
            kind = 10 + int(boxes[i, 6])
            idx = i
            nx, ny, nz = 0.0, 0.0, 0.0
            if ax == 0:
                nx = sg
            elif ax == 1:
                ny = sg
            else:
                nz = sg
            if any_hit:
                return bt, kind, idx, nx, ny, nz
    for i in range(awns.shape[0]):
        a = awns[i]
        # plane through (yw, ztop) and (yw-depth, ztop-drop); normal (0,-drop,depth)
        ny_ = -a[5]
        nz_ = a[4]
        L = np.sqrt(ny_ * ny_ + nz_ * nz_)
        ny_ /= L
        nz_ /= L
        den = dy * ny_ + dz * nz_
        if abs(den) < 1e-9:
            continue
        t = ((a[2] - oy) * ny_ + (a[3] - oz) * nz_) / den
        if t < 1e-4 or t >= bt:
            continue
        hx = ox + dx * t
        hy = oy + dy * t
        if hx < a[0] or hx > a[1] or hy < a[2] - a[4] or hy > a[2]:
            continue
        bt = t
        kind = 20
        idx = i
        s = -1.0 if den > 0 else 1.0
        nx, ny, nz = 0.0, ny_ * s, nz_ * s
        if any_hit:
            return bt, kind, idx, nx, ny, nz
    for i in range(poles.shape[0]):
        p = poles[i]
        fx = ox - p[0]
        fy = oy - p[1]
        A = dx * dx + dy * dy
        if A < 1e-12:
            continue
        B = 2 * (fx * dx + fy * dy)
        C = fx * fx + fy * fy - p[2] * p[2]
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        t = (-B - np.sqrt(disc)) / (2 * A)
        if t < 1e-4 or t >= bt:
            continue
        z = oz + dz * t
        if z < 0 or z > p[3]:
            continue
        bt = t
        kind = 21
        idx = i
        hx = fx + dx * t
        hy = fy + dy * t
        L = np.sqrt(hx * hx + hy * hy)
        nx, ny, nz = hx / L, hy / L, 0.0
        if any_hit:
            return bt, kind, idx, nx, ny, nz
    return bt, kind, idx, nx, ny, nz


# ------------------------------------------------------------------ sky
@nb.njit(cache=True, fastmath=True)
def sky_warm(dx, dy, dz, sun):
    e = max(dz, 0.0)
    a = sstep(0.0, 0.17, e)
    b = sstep(0.12, 0.32, e)
    c = sstep(0.26, 0.50, e)
    r = 1.55 * (1 - a) + 1.22 * a
    g = 0.86 * (1 - a) + 0.70 * a
    bl = 0.42 * (1 - a) + 0.52 * a
    r = r * (1 - b) + 1.02 * b
    g = g * (1 - b) + 0.66 * b
    bl = bl * (1 - b) + 0.58 * b
    r = r * (1 - c) + 0.36 * c
    g = g * (1 - c) + 0.60 * c
    bl = bl * (1 - c) + 0.68 * c
    sd = max(dx * sun[0] + dy * sun[1] + dz * sun[2], 0.0)
    gl = sd ** 6 * 0.55 + sd ** 40 * 0.9
    r += 1.0 * gl
    g += 0.68 * gl
    bl += 0.36 * gl
    # faint high wisps catching light
    if dz > 0.02:
        u = dx / (dz + 0.25) * 2.0
        v = dy / (dz + 0.25) * 2.0
        w = fbm(u * 0.9, v * 3.2, 7.0, 4)
        c = sstep(0.55, 0.85, w) * 0.22 * sstep(0.02, 0.2, dz)
        r += c * 1.0
        g += c * 0.62
        bl += c * 0.5
    return r * 1.05, g * 1.05, bl * 1.05


@nb.njit(cache=True, fastmath=True)
def sky_grey(dx, dy, dz):
    e = max(dz, 0.0)
    u = dx / (dz + 0.3) * 1.6
    v = dy / (dz + 0.3) * 1.6
    w = fbm(u, v, 3.0, 5)
    base = 0.50 + 0.10 * (1 - sstep(0.0, 0.5, e))
    c = base - 0.16 * sstep(0.4, 0.8, w) + 0.05 * sstep(0.2, 0.5, w)
    return c * 0.84, c * 0.92, c * 1.06


# ------------------------------------------------------------------ materials
@nb.njit(cache=True, fastmath=True)
def facade(b, u, v, depth_from_front):
    """Return albedo rgb, glass(0..1), glow(0..1), recess shading."""
    w = b[1] - b[0]
    h = b[3]
    style = b[4]
    wr, wg, wb = b[5], b[6], b[7]
    shop = b[8]
    seed = b[12]
    fl = b[13]
    # wall texture
    n = fbm(u * 1.5 + seed, v * 1.5, seed, 4)
    tex = 0.88 + 0.24 * n
    if style == 1:
        # small tiles
        gu = abs((u / 0.22) - np.floor(u / 0.22) - 0.5)
        gv = abs((v / 0.11) - np.floor(v / 0.11) - 0.5)
        tex *= 1.0 - 0.18 * sstep(0.42, 0.5, max(gu, gv))
    elif style == 2:
        tex *= 0.86 + 0.14 * np.abs(np.sin(u * np.pi / 0.09))
    elif style == 3:
        f = v / 0.19 - np.floor(v / 0.19)
        tex *= 1.0 - 0.22 * sstep(0.88, 0.97, f) + 0.06 * hash3(int(v / 0.19), int(seed), 3)
    r, g, bl = wr * tex, wg * tex, wb * tex
    glass = 0.0
    glow = 0.0
    shade = 1.0
    gf = 3.1
    if v < gf:
        if v > 2.6:
            # fascia band, plain
            r, g, bl = b[9], b[10], b[11]
            if v < 2.65 or v > 3.05:
                r, g, bl = r * 0.6, g * 0.6, bl * 0.6
        elif u > 0.3 and u < w - 0.3:
            uu = u - 0.3
            ww = w - 0.6
            if shop == 0:
                nb_ = max(1, int(ww / 1.4))
                bw = ww / nb_
                fu = uu - bw * np.floor(uu / bw)
                frame = min(fu, bw - fu)
                door = int(uu / bw) == int(seed) % nb_
                lo = 0.0 if door else 0.45
                if v < lo:
                    r, g, bl = 0.32, 0.31, 0.30
                else:
                    if frame < 0.05 or v < lo + 0.05 or v > 2.52:
                        r, g, bl = 0.16, 0.16, 0.17
                    else:
                        glass = 1.0
                        glow = 0.6 + 0.4 * fbm(u * 0.7, v * 0.7, seed, 2)
            elif shop == 1:
                if v < 2.5:
                    rib = 0.5 + 0.5 * np.sin(v * 2 * np.pi / 0.09)
                    q = 0.62 + 0.06 * rib
                    r, g, bl = q * 0.98, q, q * 1.02
                    shade = 0.92 + 0.08 * rib
                else:
                    r, g, bl = 0.25, 0.25, 0.26
            else:
                # wooden lattice (koshi) with warm light behind
                slat = (uu / 0.075) - np.floor(uu / 0.075)
                if v < 0.3 or v > 2.5:
                    r, g, bl = 0.24, 0.17, 0.12
                elif slat < 0.55:
                    r, g, bl = 0.36, 0.24, 0.15
                    shade = 0.8 + 0.4 * slat
                else:
                    glass = 0.3
                    glow = 0.9
                    r, g, bl = 0.1, 0.08, 0.06
        else:
            r, g, bl = r * 0.8, g * 0.8, bl * 0.8
    else:
        vv = v - gf
        fi = np.floor(vv / 2.9)
        fv = vv - fi * 2.9
        top = h - 0.3
        if v > top:
            r, g, bl = r * 0.7, g * 0.7, bl * 0.7
        elif fi < fl - 1:
            nb_ = max(1, int((w - 0.6) / 1.9))
            bw = (w - 0.6) / nb_
            uu = u - 0.3
            if uu > 0 and uu < w - 0.6:
                fu = uu - bw * np.floor(uu / bw)
                cu = abs(fu - bw * 0.5)
                if cu < 0.6 and fv > 0.75 and fv < 2.15:
                    if cu > 0.54 or fv < 0.81 or fv > 2.09 or abs(cu) < 0.025:
                        r, g, bl = 0.82, 0.82, 0.80
                    else:
                        glass = 1.0
                        hh = hash3(int(uu / bw), int(fi), int(seed))
                        glow = 0.35 if hh > 0.7 else 0.0
                        if hh < 0.35:
                            # curtain
                            glass = 0.35
                            r, g, bl = 0.78, 0.74, 0.66
                elif cu < 0.66 and fv > 0.7 and fv < 2.2:
                    shade = 0.7
                # balcony rail
                if b[16] > 0.5 and fv > 0.75 and fv < 1.25 and cu < 0.8:
                    rr = (u / 0.12) - np.floor(u / 0.12)
                    if rr < 0.18 or fv > 1.2:
                        r, g, bl = 0.25, 0.26, 0.27
                        glass = 0.0
    return r, g, bl, glass, glow, shade


@nb.njit(cache=True, fastmath=True)
def ground_albedo(x, y, kind):
    if kind == 1:
        n = fbm(x * 0.8, y * 0.8, 1.0, 4)
        n2 = vnoise(x * 9.0, y * 9.0, 2.0)
        a = 0.13 + 0.05 * n + 0.02 * n2
        # patches
        p = fbm(x * 0.15 + 3, y * 0.3, 5.0, 3)
        if p > 0.62:
            a *= 0.85
        r, g, b = a, a * 1.0, a * 1.04
        # edge line
        if abs(y - (ROAD_Y1 - 0.35)) < 0.075:
            w = 0.62 * (0.85 + 0.15 * n2)
            r, g, b = w, w, w * 0.98
        # dashed centre
        if abs(y - CENTER_Y) < 0.075:
            if (x / 6.0 - np.floor(x / 6.0)) < 0.5:
                w = 0.6 * (0.85 + 0.15 * n2)
                r, g, b = w, w, w * 0.98
        # manholes
        for mx in (-9.0, 7.0):
            d = np.sqrt((x - mx) ** 2 + (y - 4.2) ** 2)
            if d < 0.32:
                rr = 0.2 + 0.05 * np.sin(d * 120.0)
                r, g, b = rr, rr * 0.97, rr * 0.95
            elif d < 0.36:
                r, g, b = 0.1, 0.1, 0.1
        return r, g, b
    if kind == 2:
        tx = x / 0.3
        ty = (y - ROAD_Y1) / 0.3
        gx = abs(tx - np.floor(tx) - 0.5)
        gy = abs(ty - np.floor(ty) - 0.5)
        hh = hash3(int(np.floor(tx)), int(np.floor(ty)), 9)
        a = 0.40 + 0.08 * hh + 0.05 * fbm(x * 2, y * 2, 4.0, 2)
        a *= 1.0 - 0.3 * sstep(0.44, 0.5, max(gx, gy))
        if y < ROAD_Y1 + 0.35:
            # curb stones
            a = 0.5 + 0.06 * hash3(int(x / 0.6), 3, 3)
            if (x / 0.6 - np.floor(x / 0.6)) < 0.03:
                a *= 0.7
        return a * 1.02, a, a * 0.96
    a = 0.48 + 0.06 * hash3(int(x / 0.6), 3, 3)
    return a, a, a * 0.98


@nb.njit(cache=True, fastmath=True)
def shade_hit(ox, oy, oz, dx, dy, dz, t, kind, idx, nx, ny, nz,
              blds, boxes, awns, poles, sun, refl_depth):
    """returns warm rgb, grey rgb"""
    px, py, pz = ox + dx * t, oy + dy * t, oz + dz * t
    if kind == 0:
        wr, wg, wb = sky_warm(dx, dy, dz, sun)
        gr, gg, gb = sky_grey(dx, dy, dz)
        return wr, wg, wb, gr, gg, gb
    glass = 0.0
    glow = 0.0
    shade = 1.0
    ao = 1.0
    emis = 0.0
    er, eg, eb = 1.0, 0.68, 0.38
    spec = 0.0
    haze_far = 0.0
    if kind <= 3:
        r, g, b = ground_albedo(px, py, kind)
        if kind == 1:
            spec = 0.16
        # ao near facades / curb
        if kind == 2:
            ao = 0.55 + 0.45 * sstep(0.0, 1.4, FACADE_Y - py)
        if kind == 1:
            ao = 0.75 + 0.25 * sstep(0.0, 0.5, ROAD_Y1 - py)
    elif kind == 10:
        bi = int(boxes[idx, 7])
        bb = blds[bi]
        if abs(ny) > 0.5:
            u = px - bb[0]
        else:
            u = py - bb[2]
        r, g, b, glass, glow, shade = facade(bb, u, pz, 0.0)
        if abs(nx) > 0.5:
            glass = 0.0
            glow = 0.0
            r, g, b = bb[5] * 0.9, bb[6] * 0.9, bb[7] * 0.9
        if nz > 0.5:
            r, g, b = 0.3, 0.3, 0.32
        ao = 0.6 + 0.4 * sstep(0.0, 1.0, pz)
        # under awning darker
        for k in range(awns.shape[0]):
            a = awns[k]
            if px > a[0] and px < a[1] and pz < a[3] and py > a[2] - 0.1 and py < a[2] + 0.2:
                ao *= 0.6
    elif kind == 11:
        r, g, b = boxes[idx, 8], boxes[idx, 9], boxes[idx, 10]
        if nz < -0.5:
            r, g, b = r * 0.5, g * 0.5, b * 0.5
        else:
            # tile ridges
            r *= 0.85 + 0.15 * np.abs(np.sin(px * np.pi / 0.25))
    elif kind == 12:
        r, g, b = boxes[idx, 8], boxes[idx, 9], boxes[idx, 10]
        if ny < -0.5:
            # lit display front: abstract rows of small coloured items, no text
            ly = pz - boxes[idx, 2]
            lx = px - boxes[idx, 0]
            if ly > 0.95 and ly < 1.7 and lx > 0.08 and lx < 0.92:
                row = int((ly - 0.95) / 0.19)
                col = int((lx - 0.08) / 0.105)
                fy_ = (ly - 0.95) / 0.19 - row
                fx_ = (lx - 0.08) / 0.105 - col
                emis = 0.9
                er, eg, eb = 0.95, 0.97, 1.0
                if fy_ > 0.25 and fy_ < 0.85 and fx_ > 0.2 and fx_ < 0.8:
                    hh = hash3(row, col, idx)
                    er = 0.9 if hh < 0.3 else (0.3 if hh < 0.6 else 0.95)
                    eg = 0.4 if hh < 0.3 else (0.6 if hh < 0.6 else 0.8)
                    eb = 0.3 if hh < 0.3 else (0.8 if hh < 0.6 else 0.3)
                r, g, b = 0.0, 0.0, 0.0
            elif ly > 0.5 and ly < 0.75 and lx > 0.6 and lx < 0.9:
                r, g, b = 0.15, 0.15, 0.16
    elif kind == 13:
        r, g, b = boxes[idx, 8], boxes[idx, 9], boxes[idx, 10]
        if ny < -0.5:
            lx = px - boxes[idx, 0]
            ly = pz - boxes[idx, 2]
            d = np.sqrt((lx - 0.5) ** 2 + (ly - 0.3) ** 2)
            if d < 0.22:
                r, g, b = 0.3 + 0.2 * np.abs(np.sin(d * 90)), 0.3, 0.3
    elif kind == 14:
        r, g, b = 0.28, 0.28, 0.29
    elif kind == 15:
        # distant skyline: windows faint, heavy haze
        r, g, b = 0.55, 0.56, 0.6
        if abs(ny) > 0.5:
            fu = (px / 1.6) - np.floor(px / 1.6)
            fz = (pz / 3.2) - np.floor(pz / 3.2)
            if fu > 0.3 and fu < 0.75 and fz > 0.35 and fz < 0.8:
                r, g, b = 0.42, 0.45, 0.5
        haze_far = 1.0
    elif kind == 16:
        r, g, b = boxes[idx, 8], boxes[idx, 9], boxes[idx, 10]
    elif kind == 17:
        r, g, b = boxes[idx, 8], boxes[idx, 9], boxes[idx, 10]
        if nz > 0.5:
            r, g, b = 0.18, 0.3, 0.14
    elif kind == 20:
        a = awns[idx]
        r, g, b = a[6], a[7], a[8]
        r *= 0.92 + 0.08 * np.sin((px - a[0]) * np.pi / 0.25)
        if nz < 0:
            r, g, b = r * 0.55, g * 0.55, b * 0.55
            emis = 0.0
    else:
        r, g, b = 0.42, 0.40, 0.38
        ao = 1.0
    r *= shade
    g *= shade
    b *= shade
    # ---- lighting (warm dawn)
    ndl = nx * sun[0] + ny * sun[1] + nz * sun[2]
    sh = 0.0
    if ndl > 0:
        st, sk, si, _, _, _ = trace(px + nx * 0.003, py + ny * 0.003, pz + nz * 0.003,
                                    sun[0], sun[1], sun[2], boxes, awns, poles, True, 200.0)
        sh = 1.0 if sk == 0 else 0.0
    skyl = 0.5 + 0.5 * nz
    # warm ambient: sky dome (blue-ish above, warm horizon) + bounce
    ar = 0.22 * skyl + 0.24 * (1 - skyl)
    ag = 0.28 * skyl + 0.15 * (1 - skyl)
    ab = 0.38 * skyl + 0.09 * (1 - skyl)
    sun_i = 4.6
    wr = r * (ar * ao + 1.0 * sun_i * max(ndl, 0.0) * sh)
    wg = g * (ag * ao + 0.70 * sun_i * max(ndl, 0.0) * sh)
    wb = b * (ab * ao + 0.42 * sun_i * max(ndl, 0.0) * sh)
    lum = 0.3 * r + 0.55 * g + 0.15 * b
    gl_ = lum * 0.42 * ao * (0.8 + 0.2 * nz) + lum * 0.08
    gr, gg, gb = gl_ * 0.86, gl_ * 0.95, gl_ * 1.10
    if glass > 0 or spec > 0:
        # reflection
        dn = dx * nx + dy * ny + dz * nz
        rx, ry, rz = dx - 2 * dn * nx, dy - 2 * dn * ny, dz - 2 * dn * nz
        fres = 0.04 + 0.96 * (1 + dn) ** 5
        kr = glass * (0.25 + 0.75 * fres) + spec * fres
        if refl_depth > 0:
            rt, rk, ri, rnx, rny, rnz = trace(px + nx * 0.003, py + ny * 0.003, pz + nz * 0.003,
                                              rx, ry, rz, boxes, awns, poles, False, 300.0)
            if rk == 1 or rk == 2 or rk == 3:
                q = ground_albedo(px + rx * rt, py + ry * rt, rk)
                cr, cg, cb = q[0] * 0.6, q[1] * 0.55, q[2] * 0.5
                qr, qg, qb = q[0] * 0.3, q[1] * 0.3, q[2] * 0.33
            else:
                cr, cg, cb, qr, qg, qb = shade_hit(px, py, pz, rx, ry, rz, rt, rk, ri, rnx, rny, rnz,
                                                   blds, boxes, awns, poles, sun, refl_depth - 1)
        else:
            cr, cg, cb = sky_warm(rx, ry, max(rz, 0.05), sun)
            qr, qg, qb = sky_grey(rx, ry, max(rz, 0.05))
        base = 1.0 - glass
        wr = wr * base + glass * r * 0.05 + kr * cr
        wg = wg * base + glass * g * 0.05 + kr * cg
        wb = wb * base + glass * b * 0.05 + kr * cb
        gr = gr * base + kr * qr * 0.8
        gg = gg * base + kr * qg * 0.8
        gb = gb * base + kr * qb * 0.8
        if glow > 0:
            wr += glass * glow * (1 - fres) * 0.85
            wg += glass * glow * (1 - fres) * 0.55
            wb += glass * glow * (1 - fres) * 0.28
            gr += glass * glow * (1 - fres) * 0.06
            gg += glass * glow * (1 - fres) * 0.065
            gb += glass * glow * (1 - fres) * 0.07
    if emis > 0:
        wr += emis * er
        wg += emis * eg
        wb += emis * eb
        gr += emis * 0.35
        gg += emis * 0.37
        gb += emis * 0.40
    # aerial perspective
    hz = 1.0 - np.exp(-t * 0.0045)
    if haze_far > 0:
        hz = 0.72
    sr, sg, sb = sky_warm(dx, dy, 0.03, sun)
    wr = wr * (1 - hz) + sr * hz * 0.95
    wg = wg * (1 - hz) + sg * hz * 0.95
    wb = wb * (1 - hz) + sb * hz * 0.95
    gr = gr * (1 - hz) + 0.44 * hz
    gg = gg * (1 - hz) + 0.49 * hz
    gb = gb * (1 - hz) + 0.57 * hz
    return wr, wg, wb, gr, gg, gb


@nb.njit(parallel=True, cache=True, fastmath=True)
def render(cam, W, H, blds, boxes, awns, poles, sun, out_w, out_g, out_p, out_t, out_k):
    offs = np.array([[0.25, 0.25], [-0.25, -0.25], [0.25, -0.25], [-0.25, 0.25]])
    ns = 2
    ox, oy, oz = cam[0], cam[1], cam[2]
    for j in nb.prange(H):
        for i in range(W):
            acc = np.zeros(6)
            for s in range(ns):
                sx = (i + 0.5 + offs[s, 0] - W * 0.5)
                sy = -(j + 0.5 + offs[s, 1] - H * 0.5)
                dx = cam[3] * cam[12] + cam[6] * sx + cam[9] * sy
                dy = cam[4] * cam[12] + cam[7] * sx + cam[10] * sy
                dz = cam[5] * cam[12] + cam[8] * sx + cam[11] * sy
                il = 1.0 / np.sqrt(dx * dx + dy * dy + dz * dz)
                dx *= il
                dy *= il
                dz *= il
                t, k, idx, nx, ny, nz = trace(ox, oy, oz, dx, dy, dz, boxes, awns, poles, False, 1e4)
                c = shade_hit(ox, oy, oz, dx, dy, dz, t, k, idx, nx, ny, nz,
                              blds, boxes, awns, poles, sun, 1)
                for q in range(6):
                    acc[q] += c[q]
                if s == 0:
                    tt = t if k != 0 else 400.0
                    out_p[j, i, 0] = ox + dx * tt
                    out_p[j, i, 1] = oy + dy * tt
                    out_p[j, i, 2] = oz + dz * tt
                    out_t[j, i] = tt
                    out_k[j, i] = k
            for q in range(3):
                out_w[j, i, q] = acc[q] / ns
                out_g[j, i, q] = acc[q + 3] / ns
