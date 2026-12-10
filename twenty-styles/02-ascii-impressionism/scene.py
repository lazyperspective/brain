"""Procedural 2.5D scene renderer for the rainy boulevard (HDR linear RGB).

Camera: pinhole, horizontal view, eye height HC, looking down +z along a
Haussmann-style boulevard.  Reflections in the wet ground are rendered
exactly as a second view from a mirrored camera (hc=-HC, v -> -v).
"""
import numpy as np

SW, SH = 540, 960            # scene buffer (half of the final 1080x1920)
F = 1663.0 / 2               # focal length in scene px
CX, CY = SW / 2.0, 0.42 * SH
HC = 3.0                     # eye height (m): a first-floor view down the boulevard
T = 5.0                      # loop length (s)
FAC = 9.0                    # facade distance from centre line (m)
CURB = 5.3

PX = np.arange(SW, dtype=np.float32) + 0.5
PY = np.arange(SH, dtype=np.float32) + 0.5
U = ((PX - CX) / F)[None, :].repeat(SH, 0)
V = ((CY - PY) / F)[:, None].repeat(SW, 1)

# materials
M_SKY, M_FAC, M_EMIS, M_GROUND, M_PUDDLE, M_UMB, M_FIG, M_BODY, M_POST, M_LAMP, M_FLOWER, M_HALO = range(12)

LAMP_COL = np.array([1.0, 0.50, 0.17], np.float32)


# ----------------------------------------------------------------- noise
def _hash(ix, iy, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float32) / 65535.0


def hash2(ix, iy, seed=0):
    return _hash(np.asarray(ix), np.asarray(iy), seed)


def vnoise(x, y, seed=0):
    x = np.asarray(x, np.float32); y = np.asarray(y, np.float32)
    ix = np.floor(x); iy = np.floor(y)
    fx = x - ix; fy = y - iy
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    ix = ix.astype(np.int64); iy = iy.astype(np.int64)
    a = _hash(ix, iy, seed); b = _hash(ix + 1, iy, seed)
    c = _hash(ix, iy + 1, seed); d = _hash(ix + 1, iy + 1, seed)
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def fbm(x, y, octaves=4, seed=0, lac=2.03, gain=0.5):
    s = 0.0; amp = 0.5; norm = 0.0
    for o in range(octaves):
        s = s + amp * vnoise(x, y, seed + 17 * o)
        norm += amp
        x = x * lac + 3.1; y = y * lac - 1.7
        amp *= gain
    return s / norm


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------- layout
def _blocks(seed):
    rng = np.random.default_rng(seed)
    z = 0.0
    out = []  # (z0, z1, height, kind) kind 0 building, 1 gap
    nb = 0
    while z < 700:
        if nb >= 3 and rng.random() < 0.45:
            w = rng.uniform(11, 15)
            out.append((z, z + w, 0.0, 1)); z += w; nb = 0
        else:
            w = rng.uniform(16, 34)
            out.append((z, z + w, rng.uniform(17.5, 22.5), 0)); z += w; nb += 1
    return np.array(out, np.float32)


BLOCKS = {-1: _blocks(11), 1: _blocks(23)}
BLOCKS[-1][0] = (0, 40, 21.0, 0)   # no gaps close to the camera
BLOCKS[1][0] = (0, 46, 20.0, 0)


def lamps():
    """(x, z, intensity) of every lamp. The central one is the focal light."""
    L = [(1.3, 15.5, 4.5)]
    for k in range(22):
        L.append((-CURB - 0.1, 17.0 + 16 * k, 0.55))
        L.append((CURB + 0.1, 25.0 + 16 * k, 0.55))
    return np.array(L, np.float32)


LAMPS = lamps()
LAMP_H = 4.6


def lamp_light(px, py, pz, normal=None):
    """Warm irradiance from all lamps at world points (arrays). Returns scalar field."""
    px = np.asarray(px, np.float32); py = np.asarray(py, np.float32); pz = np.asarray(pz, np.float32)
    shp = np.broadcast(px, py, pz).shape
    px, py, pz = [np.broadcast_to(a, shp).reshape(-1) for a in (px, py, pz)]
    E = np.zeros(px.shape, np.float32)
    LX, LZ, LI = LAMPS[:, 0], LAMPS[:, 1], LAMPS[:, 2]
    for i0 in range(0, len(px), 20000):
        sl = slice(i0, i0 + 20000)
        dx = LX[None] - px[sl, None]; dy = LAMP_H - py[sl, None]; dz = LZ[None] - pz[sl, None]
        d2 = dx * dx + dy * dy + dz * dz + 0.15
        if normal == 'up':
            cos = np.clip(dy / np.sqrt(d2), 0, 1)
        elif normal == 'x':
            cos = np.clip(np.abs(dx) / np.sqrt(d2), 0, 1)
        else:
            cos = 1.0
        E[sl] = (LI[None] * cos / d2).sum(1)
    return E.reshape(shp)


# ----------------------------------------------------------------- sky
def sky(u, ve, mode, t):
    out = np.zeros(u.shape + (3,), np.float32)
    e = np.maximum(ve, 0.004)
    if mode == 'dusk':
        g = np.clip(e / 0.55, 0, 1)[..., None]
        hor = np.array([0.15, 0.065, 0.04], np.float32)       # dim amber city glow
        mid = np.array([0.020, 0.045, 0.14], np.float32)      # cobalt
        top = np.array([0.006, 0.012, 0.050], np.float32)    # deep navy
        a = smoothstep(0, 0.12, g)
        col = hor * (1 - a) + mid * a
        b = smoothstep(0.15, 1.0, g)
        col = col * (1 - b) + top * b
        # rain clouds on a plane: dark slate with warm undersides near horizon
        cx = u / e * 0.9; cz = 1.0 / e
        n = fbm(cx * 0.9, cz * 1.4, 5, seed=5)
        cl = smoothstep(0.42, 0.75, n)[..., None]
        cloud = np.array([0.010, 0.015, 0.035], np.float32) + hor * 0.35 * (1 - g) ** 3
        col = col * (1 - 0.65 * cl) + cloud * 0.65 * cl
        vp = np.exp(-e / 0.035) * np.exp(-(u / 0.22) ** 2)
        col = col + FOG_WARM[None, None] * 0.8 * vp[..., None]
        return col
    else:  # summer afternoon
        g = np.clip(e / 0.75, 0, 1)[..., None]
        hor = np.array([0.95, 0.85, 0.62], np.float32)    # warm haze low down
        mid = np.array([0.20, 0.55, 1.10], np.float32)
        top = np.array([0.04, 0.24, 0.95], np.float32)
        a1 = smoothstep(0.0, 0.12, g); a2 = smoothstep(0.25, 0.9, g)
        col = hor * (1 - a1) + mid * a1
        col = col * (1 - a2) + top * a2
        # cumulus puffs in direction space, flat-ish bases
        ph = 0.0
        n = fbm(u * 2.2 + ph, e * 3.2, 5, seed=9) + 0.18 * np.sin(e * 9.0)
        cl = smoothstep(0.53, 0.63, n)
        shade = smoothstep(0.55, 0.9, fbm(u * 6 + ph, e * 8, 3, seed=19) + 0.4 * (n - 0.6))
        cloud = np.array([1.9, 1.75, 1.5], np.float32)[None, None] * (0.75 + 0.35 * shade[..., None]) \
            - np.array([0.9, 0.75, 0.3], np.float32) * (1 - smoothstep(0.5, 0.9, n))[..., None]
        col = col * (1 - cl[..., None]) + cloud * cl[..., None]
        # sun glow from upper left
        sg = np.exp(-((u + 0.35) ** 2 + (e - 0.45) ** 2) / 0.12)[..., None]
        col += np.array([1.0, 0.75, 0.40], np.float32) * sg * 0.35
        return col


# ----------------------------------------------------------------- facades
def facade_tex(side, z, h, height, mode, t):
    """colour + material for facade points (side=+-1, arrays z,h)."""
    n = z.shape
    col = np.zeros(n + (3,), np.float32)
    mat = np.full(n, M_FAC, np.int8)
    bz = np.floor(z / 3.1)                    # window bays
    fz = z / 3.1 - bz
    roof0 = height - 3.4
    floor_i = np.where(h < 4.6, -1, np.floor((h - 4.6) / 3.2))
    fh = (h - 4.6) / 3.2 - floor_i
    stone_n = fbm(z * 1.3, h * 1.3, 3, seed=31 + side)
    win = (np.abs(fz - 0.5) < 0.21) & (fh > 0.18) & (fh < 0.80) & (h > 4.6) & (h < roof0)
    shop = (h < 4.0) & (h > 0.5) & (np.abs(((z / 4.4) % 1.0) - 0.5) < 0.38)
    awning = (h >= 4.0) & (h < 4.55)
    cornice = (np.abs(h - 4.6) < 0.12) | (np.abs(h - roof0) < 0.18) | (np.abs(fh - 0.05) < 0.03) & (h > 4.6)
    balcony = ((floor_i == 0) | (floor_i == 3)) & (fh > 0.12) & (fh < 0.33) & (h < roof0)
    roof = h >= roof0
    dorm = roof & (np.abs(((z / 6.2) % 1.0) - 0.5) < 0.12) & (h < roof0 + 2.2) & (h > roof0 + 0.5)
    rid = hash2(np.floor(z / 3.1).astype(np.int64), floor_i.astype(np.int64) + 50 * side, 7)
    if mode == 'dusk':
        E = lamp_light(np.full(n, side * FAC, np.float32), h, z, 'x')
        base = np.array([0.005, 0.007, 0.016], np.float32) * (0.75 + 0.5 * stone_n)[..., None]
        col[:] = base + LAMP_COL * (E * 1.6)[..., None] * (0.12 + 0.05 * stone_n)[..., None]
        col[cornice] *= 1.7
        col[roof] = np.array([0.004, 0.005, 0.012], np.float32)
        lit = win & (rid < 0.26)
        warm = np.stack([0.95 + 0.1 * rid, 0.50 + 0.25 * rid, 0.16 + 0.2 * rid], -1) * (0.25 + 1.6 * rid)[..., None]
        glass = np.array([0.012, 0.022, 0.065], np.float32)
        col[win] = glass
        col[lit] = warm[lit] * (0.8 + 0.3 * fbm(z[lit] * 4, h[lit] * 4, 2, seed=3))[..., None]
        mat[lit] = M_EMIS
        dl = dorm & (rid > 0.6)
        col[dl] = warm[dl] * 0.7; mat[dl] = M_EMIS
        sid = hash2(np.floor(z / 4.4).astype(np.int64), np.full(n, side, np.int64), 99)
        sh = shop & (sid < 0.8)
        shopcol = np.stack([1.4 + 0 * sid, 0.68 + 0.25 * sid, 0.22 + 0.15 * sid], -1) * (0.12 + 0.5 * sid ** 2)[..., None]
        col[sh] = shopcol[sh] * (0.7 + 0.5 * fbm(z[sh] * 2, h[sh] * 3, 2, seed=4))[..., None]
        mat[sh] = M_EMIS
        col[awning] = np.array([0.05, 0.03, 0.04], np.float32) + LAMP_COL * 0.05
        col[balcony & ~win] *= 0.5
    else:
        sunlit = side < 0
        shadow_line = 6.0 + 0.04 * z
        base = np.array([0.80, 0.66, 0.48], np.float32) * (0.85 + 0.3 * stone_n)[..., None]
        if sunlit:
            lightk = np.where(h > shadow_line, 1.25, 0.42)[..., None]
            tint = np.where((h > shadow_line)[..., None], np.array([1.1, 0.92, 0.70], np.float32), np.array([0.55, 0.58, 0.85], np.float32))
        else:
            lightk = 0.45
            tint = np.array([0.55, 0.62, 0.95], np.float32)
        col[:] = base * lightk * tint
        col[cornice] *= 1.15
        col[roof] = np.array([0.20, 0.26, 0.40], np.float32) * (1.2 if sunlit else 0.7)
        col[win] = np.array([0.04, 0.07, 0.14], np.float32) + 0.1 * rid[win][..., None]
        # shutters, open, painted sage green
        shut = (np.abs(np.abs(fz - 0.5) - 0.27) < 0.055) & (fh > 0.18) & (fh < 0.80) & (h > 4.6) & (h < roof0)
        col[shut] = np.array([0.18, 0.38, 0.30], np.float32) * (1.2 if sunlit else 0.6)
        # flower boxes under every window + overflowing balconies
        box = ((np.abs(fz - 0.5) < 0.36) & (fh > 0.02) & (fh < 0.26) & (h > 4.6) & (h < roof0)) | (balcony & (fh < 0.30))
        fn = fbm(z * 5, h * 5, 3, seed=61 + side)
        pick = hash2(np.floor(z * 1.6).astype(np.int64), np.floor(h * 1.6).astype(np.int64), 77)
        petals = np.stack([np.where(pick < 0.45, 1.2, np.where(pick < 0.7, 1.15, np.where(pick < 0.85, 1.2, 0.9))),
                           np.where(pick < 0.45, 0.08, np.where(pick < 0.7, 0.35, np.where(pick < 0.85, 0.85, 0.3))),
                           np.where(pick < 0.45, 0.10, np.where(pick < 0.7, 0.55, np.where(pick < 0.85, 0.15, 0.85)))], -1)
        leaf = np.array([0.10, 0.35, 0.08], np.float32)
        fl = box & (fn > 0.38)
        lv = box & ~fl
        lk = 1.2 if sunlit else 0.6
        col[fl] = petals[fl] * lk; mat[fl] = M_FLOWER
        col[lv] = leaf * lk; mat[lv] = M_FLOWER
        # striped awnings over the shops
        aw = (h > 3.3) & (h < 4.5)
        stripe = (np.floor(z * 2.2) % 2 == 0)
        awc = np.where(stripe[..., None], np.array([0.85, 0.12, 0.10], np.float32), np.array([0.95, 0.9, 0.8], np.float32))
        col[aw] = awc[aw] * lk
        sh = shop & (h < 3.3)
        col[sh] = np.array([0.12, 0.10, 0.09], np.float32)
    return col, mat


# ----------------------------------------------------------------- base layer
_BASE = {}


def render_base(hc, vs, mode, t):
    key = (hc, vs, mode)
    if key not in _BASE:
        _BASE[key] = _render_base(hc, vs, mode, 0.0)
    c, m, d = _BASE[key]
    return c.copy(), m.copy(), d


def _render_base(hc, vs, mode, t):
    """sky + facades (+ ground mask) for a camera at height hc; vs=-1 mirrored."""
    ve = V * vs
    col = sky(U, ve, mode, t)
    mat = np.full((SH, SW), M_SKY, np.int8)
    depth = np.full((SH, SW), 1e4, np.float32)
    au = np.abs(U) + 1e-6
    tf = FAC / au
    hf = hc + ve * tf
    side = np.where(U > 0, 1, -1)
    for s in (-1, 1):
        B = BLOCKS[s]
        m = (side == s) & (hf > 0)
        if not m.any():
            continue
        z = tf[m]; h = hf[m]
        idx = np.clip(np.searchsorted(B[:, 1], z), 0, len(B) - 1)
        height = B[idx, 2]; kind = B[idx, 3]
        # mansard roof slope + chimneys
        zz = z
        chim = (np.abs(((zz / 7.3) % 1.0) - 0.3) < 0.05)
        top = height + np.where(chim, 1.4, 0.0)
        bld = (kind == 0) & (h < top)
        c, mt = facade_tex(s, z, h, height, mode, t)
        sub = col[m]; subm = mat[m]; subd = depth[m]
        sub[bld] = c[bld]; subm[bld] = mt[bld]; subd[bld] = z[bld]
        # cross streets: far facades at 45 m
        gap = (kind == 1)
        if gap.any():
            t2 = 45.0 / au[m][gap]
            h2 = hc + ve[m][gap] * t2
            far = h2 < 19
            fc = np.zeros(far.shape + (3,), np.float32)
            if mode == 'dusk':
                fc[:] = np.array([0.02, 0.03, 0.06], np.float32)
                w = hash2(np.floor(t2 / 2.5).astype(np.int64), np.floor(h2 / 3).astype(np.int64), 5) < 0.3
                fc[w] = np.array([0.6, 0.3, 0.1], np.float32)
            else:
                fc[:] = np.array([0.55, 0.48, 0.42], np.float32)
            gsub = sub[gap]; gm = subm[gap]; gd = subd[gap]
            gsub[far] = fc[far]; gm[far] = M_FAC; gd[far] = (z[gap])[far]
            sub[gap] = gsub; subm[gap] = gm; subd[gap] = gd
        col[m] = sub; mat[m] = subm; depth[m] = subd
    # fog on facades
    fac = (mat != M_SKY)[..., None]
    col = np.where(fac, fogmix(col, depth[..., None], mode), col)
    return col, mat, depth


# ----------------------------------------------------------------- billboards
class Canvas:
    def __init__(self, col, mat, hc, vs):
        self.col = col; self.mat = mat; self.hc = hc; self.vs = vs
        self.fig = np.zeros((SH, SW), np.float32)   # coverage of the red figure
        self.halo = np.zeros((SH, SW), np.float32)

    def region(self, x, z, lx0, lx1, ly0, ly1):
        if z < 0.5:
            return None
        sx0 = CX + F * (x + lx0) / z; sx1 = CX + F * (x + lx1) / z
        ya = CY - self.vs * F * (ly0 - self.hc) / z
        yb = CY - self.vs * F * (ly1 - self.hc) / z
        sy0, sy1 = min(ya, yb), max(ya, yb)
        i0 = max(int(np.floor(sx0)) - 1, 0); i1 = min(int(np.ceil(sx1)) + 1, SW)
        j0 = max(int(np.floor(sy0)) - 1, 0); j1 = min(int(np.ceil(sy1)) + 1, SH)
        if i1 <= i0 or j1 <= j0:
            return None
        px = PX[i0:i1][None, :]; py = PY[j0:j1][:, None]
        lx = (px - CX) * z / F - x
        ly = self.hc + self.vs * (CY - py) * z / F
        lx, ly = np.broadcast_arrays(lx, ly)
        return (slice(j0, j1), slice(i0, i1)), lx, ly, z / F

    def put(self, sl, rgb, a, mat_id, fig=False):
        a = a[..., None]
        self.col[sl] = self.col[sl] * (1 - a) + rgb * a
        self.mat[sl] = np.where(a[..., 0] > 0.5, mat_id, self.mat[sl])
        if fig:
            self.fig[sl] = np.maximum(self.fig[sl] * (1 - a[..., 0]), a[..., 0])
        else:
            self.fig[sl] = self.fig[sl] * (1 - a[..., 0])


def capsule(px, py, ax, ay, bx, by, r):
    pax = px - ax; pay = py - ay; bax = bx - ax; bay = by - ay
    h = np.clip((pax * bax + pay * bay) / (bax * bax + bay * bay), 0, 1)
    return np.sqrt((pax - bax * h) ** 2 + (pay - bay * h) ** 2) - r


def figure_sdf(lx, ly, hu, tilt):
    """the lone woman: long fitted coat, head, raised arm holding the shaft."""
    # coat profile: hem 0.36 (flared), waist 0.98, shoulders 1.36
    yy = np.clip(ly, 0.36, 1.36)
    hw = np.interp(yy, [0.36, 0.7, 0.98, 1.22, 1.36], [0.25, 0.20, 0.150, 0.175, 0.17])
    coat = np.maximum(np.abs(lx + 0.01 * np.sin(ly * 9)) - hw, np.maximum(ly - 1.36, 0.36 - ly))
    sh = capsule(lx, ly, -0.12, 1.34, 0.12, 1.34, 0.055)
    neck = capsule(lx, ly, 0.0, 1.36, 0.0, 1.47, 0.045)
    head = np.sqrt((lx / 0.088) ** 2 + ((ly - 1.56) / 0.112) ** 2) * 0.095 - 0.095
    bun = np.sqrt((lx + 0.06) ** 2 + (ly - 1.60) ** 2) - 0.05
    legs = np.minimum(capsule(lx, ly, -0.065, 0.02, -0.06, 0.40, 0.04), capsule(lx, ly, 0.065, 0.02, 0.06, 0.40, 0.04))
    shoe = np.minimum(capsule(lx, ly, -0.09, 0.02, -0.04, 0.02, 0.025), capsule(lx, ly, 0.04, 0.02, 0.09, 0.02, 0.025))
    arm = np.minimum(capsule(lx, ly, 0.15, 1.30, 0.21, 1.06, 0.045), capsule(lx, ly, 0.21, 1.06, 0.04, 1.20, 0.04))
    shaft = capsule(lx, ly, 0.04 + tilt * (1.20 - hu), 1.20, 0.0, hu, 0.013)
    d = np.minimum(np.minimum(coat, sh), np.minimum(neck, head))
    d = np.minimum(d, np.minimum(np.minimum(legs, shoe), np.minimum(arm, shaft)))
    return np.minimum(d, bun)


def cov(sdf, pix):
    return np.clip(0.5 - sdf / pix, 0, 1)


FOG_BLUE = np.array([0.022, 0.028, 0.065], np.float32)
FOG_WARM = np.array([0.42, 0.19, 0.075], np.float32)


def fogmix(c, z, mode):
    if mode == 'dusk':
        w = smoothstep(35.0, 260.0, np.asarray(z, np.float32))
        fogc = FOG_BLUE * (1 - w) + FOG_WARM * w
    else:
        fogc = np.array([0.75, 0.82, 0.92], np.float32)
    k = 1 - np.exp(-z / (140.0 if mode == 'dusk' else 260.0))
    return c * (1 - k) + fogc * k


def draw_walker(cv, x, z, p, t, mode):
    """p: dict with R, hu, ucol, phase, kind ('walk'/'fig')."""
    R = p['R']; hu = p['hu']
    reg = cv.region(x, z, -R - 0.05, R + 0.05, -0.02, hu + 0.40)
    if reg is None:
        return
    sl, lx, ly, pix = reg
    pix = max(pix, 1e-4)
    fig = p.get('fig', False)
    tilt = p.get('tilt', 0.0)
    ph = p['phase']
    swing = 0.0 if fig else np.sin(2 * np.pi * 4 * t / T + ph)
    bob = 0.0 if fig else 0.025 * np.abs(np.sin(2 * np.pi * 4 * t / T + ph))
    lyb = ly - bob
    # canopy (dome), tilted a little
    cx_ = lx - tilt * (lyb - hu)
    q = (cx_ / R) ** 2 + ((lyb - hu) / 0.34) ** 2
    scallop = 0.035 * np.abs(np.sin((cx_ / R) * np.pi * 4))
    dome = np.maximum(np.sqrt(q) - 1, -(lyb - hu + 0.02 - scallop) / 0.34) * 0.34
    under = (np.sqrt((cx_ / R) ** 2 + ((lyb - hu) / 0.07) ** 2) - 1) * 0.07
    canopy = np.minimum(dome, np.maximum(under, lyb - hu)) if cv.hc < hu else dome
    shaft = np.maximum(np.abs(lx - 0.01) - 0.012, np.maximum(lyb - hu, hu - 0.62 - lyb))
    head = np.sqrt((lx - 0.02) ** 2 + (lyb - (hu - 0.33)) ** 2) - 0.10
    top_b = hu - 0.42
    hem = 0.72 if not fig else 0.36
    w = 0.15 + 0.05 * np.clip((top_b - lyb) / (top_b - hem), 0, 1)
    torso = np.maximum(np.abs(lx) - w, np.maximum(lyb - top_b, hem - lyb))
    shoulder = np.sqrt(lx ** 2 + (lyb - top_b) ** 2) - 0.19
    legs = 1e3
    for sgn in (-1, 1):
        lxx = lx - sgn * 0.06 - sgn * swing * 0.12 * np.clip((hem + 0.05 - ly) / (hem + 0.05), 0, 1)
        legs = np.minimum(legs, np.maximum(np.abs(lxx) - 0.045, np.maximum(ly - hem - 0.05, -ly)))
    body = np.minimum(np.minimum(torso, shoulder), np.minimum(head, legs))
    body = np.minimum(body, shaft)
    if fig:
        body = figure_sdf(lx, ly, hu, tilt)
        w = 0.15 + 0.09 * np.clip((1.0 - ly) / 0.62, 0, 1)
    a_c = cov(canopy, pix); a_b = cov(body, pix) * (1 - a_c)
    # lighting
    if mode == 'dusk':
        E = float(lamp_light(np.float32(x), np.float32(hu + 0.3), np.float32(z), 'up'))
        Eb = float(lamp_light(np.float32(x), np.float32(1.0), np.float32(z)))
        amb = np.array([0.018, 0.024, 0.05], np.float32)
        ucol = p['ucol']
        g = np.clip((lyb - hu) / 0.34, 0, 1)[..., None]
        spec = np.exp(-((g - 0.82) / 0.12) ** 2) * (0.4 + 0.6 * np.clip(1 - np.abs(cx_ / R), 0, 1))[..., None]
        if fig:
            # translucent scarlet canopy, glowing under the lamp
            lit = ucol * (0.5 + 3.5 * E) * (0.55 + 0.6 * g) + LAMP_COL * spec * E * 1.6
            ribs = np.abs(np.sin((cx_ / R) * np.pi * 4)) ** 8
            lit = lit * (1 - 0.35 * ribs[..., None])
            und = np.array([0.35, 0.02, 0.02], np.float32) * (0.4 + E)
            lit = np.where((lyb < hu)[..., None], und, lit)
        else:
            lit = ucol * (amb * 6 + LAMP_COL * E * 1.2) * (0.5 + 0.7 * g) + (LAMP_COL * (E * 1.6 + 0.05) + amb * 4) * spec
            lit = np.where((lyb < hu)[..., None], ucol * amb * 2, lit)
        bcol = np.array([0.010, 0.012, 0.022], np.float32) + LAMP_COL * Eb * 0.05
        if fig:
            # rim light from the lamp (to her right) on coat edge
            rim = np.clip((lx - w + 0.07) / 0.07, 0, 1) ** 2 + 0.25 * np.clip((lx + 0.02) / 0.3, 0, 1) ** 2
            bcol = bcol + LAMP_COL * (0.55 * E * rim)[..., None]
    else:
        ucol = p['ucol']
        g = np.clip((lyb - hu) / 0.34, 0, 1)[..., None]
        sun = np.clip(0.5 - cx_ / R * 0.5, 0, 1)[..., None]
        lit = ucol * (0.6 + 1.1 * sun) * (0.7 + 0.5 * g) * 1.4
        lit = np.where((lyb < hu)[..., None], ucol * 0.45, lit)
        bcol = np.array([0.08, 0.09, 0.14], np.float32) * (1 + np.clip(-lx / 0.2, 0, 1))[..., None]
    lit = fogmix(lit, z, mode)
    bcol = fogmix(np.broadcast_to(bcol, lit.shape).astype(np.float32), z, mode)
    cv.put(sl, bcol, a_b, M_BODY, fig)
    cv.put(sl, lit, a_c, M_FIG if fig else M_UMB, fig)


def draw_lamp(cv, x, z, I, mode):
    reg = cv.region(x, z, -0.35, 0.35, 0, LAMP_H + 0.6)
    if reg is None:
        return
    sl, lx, ly, pix = reg
    pix = max(pix, 1e-4)
    post_w = 0.06 + 0.10 * np.exp(-ly / 0.4)
    post = np.maximum(np.abs(lx) - post_w, np.maximum(ly - (LAMP_H - 0.25), -ly))
    lw = 0.13 + 0.06 * np.clip((ly - (LAMP_H - 0.25)) / 0.55, 0, 1)
    lant = np.maximum(np.abs(lx) - lw, np.maximum(ly - (LAMP_H + 0.30), (LAMP_H - 0.25) - ly))
    cap = np.maximum(np.abs(lx) - (0.30 - 0.25 * np.clip((ly - LAMP_H - 0.3) / 0.25, 0, 1)), np.maximum(ly - (LAMP_H + 0.55), (LAMP_H + 0.28) - ly))
    a_p = cov(np.minimum(post, cap), pix)
    a_l = cov(lant, pix) * (1 - cov(cap, pix))
    if mode == 'dusk':
        pc = np.array([0.012, 0.014, 0.025], np.float32) + LAMP_COL * (0.10 + 0.5 * np.clip((ly - 1.5) / (LAMP_H - 1.5), 0, 1) ** 2)[..., None] * np.clip(lx / 0.08 + 0.6, 0, 1)[..., None] * (I > 1)
        lc = np.array([5.0, 3.0, 1.2], np.float32) * I * (0.8 + 0.4 * np.exp(-(lx / 0.12) ** 2))[..., None]
        cv.put(sl, fogmix(np.broadcast_to(pc, lx.shape + (3,)).astype(np.float32), z, mode), a_p, M_POST)
        cv.put(sl, fogmix(lc, z, mode) if I < 1 else lc, a_l, M_LAMP)
    else:
        pc = np.array([0.04, 0.12, 0.08], np.float32) * (0.6 + 1.2 * np.clip(-lx / 0.1, 0, 1))[..., None]
        cv.put(sl, fogmix(np.broadcast_to(pc, lx.shape + (3,)).astype(np.float32), z, mode), a_p, M_POST)
        cv.put(sl, fogmix(np.broadcast_to(np.array([0.5, 0.55, 0.5], np.float32), lx.shape + (3,)).astype(np.float32), z, mode), a_l, M_POST)
        # hanging flower basket
        bas = np.sqrt((lx - 0.0) ** 2 + ((ly - 3.1) / 0.8) ** 2) - 0.42
        fn = fbm(lx * 14 + x, ly * 14 + z, 2, seed=int(z) % 97)
        a_b = cov(bas + 0.06 * fn, pix)
        pick = hash2(np.floor(lx * 12 + 40).astype(np.int64), np.floor(ly * 12).astype(np.int64), int(z))
        fc = np.where((pick < 0.5)[..., None], np.array([1.3, 0.12, 0.35], np.float32),
                      np.where((pick < 0.75)[..., None], np.array([1.3, 0.75, 0.10], np.float32), np.array([0.12, 0.45, 0.1], np.float32)))
        cv.put(sl, fogmix(fc, z, mode), a_b, M_FLOWER)


def draw_garland(cv, zg, mode):
    reg = cv.region(0.0, zg, -FAC, FAC, 5.2, 8.2)
    if reg is None:
        return
    sl, lx, ly, pix = reg
    pix = max(pix, 1e-4)
    yc = 7.6 - 1.7 * (1 - (lx / FAC) ** 2)
    # leafy rope
    leaf_d = np.abs(ly - yc) - 0.07
    # round blossoms strung along it
    step = 0.26
    best = np.full(lx.shape, 1e3, np.float32); bk = np.zeros(lx.shape, np.int64)
    for o in (0, 1):
        k = np.floor(lx / step).astype(np.int64) + o
        jx = (hash2(k, np.full_like(k, int(zg)), 41) - 0.5) * 0.10
        jy = (hash2(k, np.full_like(k, int(zg)), 42) - 0.5) * 0.18
        r = 0.12 + 0.07 * hash2(k, np.full_like(k, int(zg)), 43)
        cx_ = k * step + jx
        cy_ = 7.6 - 1.7 * (1 - (cx_ / FAC) ** 2) + jy
        d = np.sqrt((lx - cx_) ** 2 + (ly - cy_) ** 2) - r
        upd = d < best
        best = np.where(upd, d, best); bk = np.where(upd, k, bk)
    pick = hash2(bk, np.full_like(bk, int(zg)), 44)
    petal = np.where((pick < 0.38)[..., None], np.array([1.5, 0.10, 0.28], np.float32),
                     np.where((pick < 0.62)[..., None], np.array([1.5, 0.95, 0.10], np.float32),
                              np.where((pick < 0.82)[..., None], np.array([1.5, 0.45, 0.75], np.float32), np.array([1.5, 1.4, 1.3], np.float32))))
    a_l = cov(leaf_d, pix); a_b = cov(best, pix)
    cv.put(sl, fogmix(np.broadcast_to(np.array([0.10, 0.38, 0.08], np.float32), lx.shape + (3,)).astype(np.float32), zg, mode), a_l, M_FLOWER)
    cv.put(sl, fogmix(petal, zg, mode), a_b, M_FLOWER)


def draw_tree(cv, x, z):
    """summer only: a flowering street tree (pink and white blossom)."""
    reg = cv.region(x, z, -3.0, 3.0, 0, 10.5)
    if reg is None:
        return
    sl, lx, ly, pix = reg
    pix = max(pix, 1e-4)
    seed = int(z * 7) % 991
    trunk = np.maximum(np.abs(lx + 0.08 * np.sin(ly * 1.3)) - (0.16 - 0.01 * ly), np.maximum(ly - 6.0, -ly))
    n = fbm(lx * 1.1 + seed, ly * 1.1, 4, seed=seed)
    crown = np.sqrt((lx / 2.3) ** 2 + ((ly - 7.2) / 2.6) ** 2) - 1 + 0.45 * (n - 0.5)
    a_t = cov(trunk, pix); a_c = cov(crown * 2.5, pix)
    # light from the upper left (sun), dappled
    sh = np.clip(0.55 + 0.5 * (-(lx / 2.7) * 0.6 + (ly - 6.9) / 3.0 * 0.8) + 0.5 * (n - 0.5), 0.1, 1.2)
    fine = fbm(lx * 2.2 + seed, ly * 2.2, 3, seed=seed + 1)
    pick = hash2(np.floor(lx * 5 + 50).astype(np.int64), np.floor(ly * 5).astype(np.int64), seed)
    leaf = np.array([0.10, 0.36, 0.08], np.float32)
    pink = np.array([1.35, 0.42, 0.62], np.float32)
    white = np.array([1.4, 1.25, 1.15], np.float32)
    bl = (fine > 0.52)[..., None]
    fc = np.where(bl, np.where((pick < 0.65)[..., None], pink, white), leaf)
    col = fc * sh[..., None] * 1.1
    tc = np.array([0.10, 0.07, 0.05], np.float32) * (0.6 + 0.8 * np.clip(-lx / 0.15, 0, 1))[..., None]
    cv.put(sl, fogmix(tc, z, 'summer'), a_t * (1 - a_c), M_POST)
    cv.put(sl, fogmix(col, z, 'summer'), a_c, M_FLOWER)


# ----------------------------------------------------------------- crowd
FIGURE = dict(x=-0.15, z=10.0, R=0.68, hu=1.82, ucol=np.array([1.0, 0.05, 0.035], np.float32), phase=0.0, fig=True, tilt=-0.10)
FIGURE_SUMMER = dict(FIGURE, ucol=np.array([1.0, 0.08, 0.05], np.float32))


def _lanes():
    L = []
    for s in (-1, 1):
        for i, xo in enumerate([5.9, 6.6, 7.4, 8.2]):
            L.append(dict(x=s * xo, dir=(1 if (i % 2 == 0) == (s > 0) else -1), d=2.5, M=3, zmax=200, seed=100 + 10 * i + (s > 0)))
        L.append(dict(x=s * 3.3, dir=(-1 if s > 0 else 1), d=4.0, M=2, zmax=140, seed=300 + (s > 0)))
        L.append(dict(x=s * 2.5 - 0.3, dir=(1 if s > 0 else -1), d=3.4, M=2, zmax=120, seed=320 + (s > 0)))
        L.append(dict(x=s * 4.3, dir=(1 if s > 0 else -1), d=3.0, M=3, zmax=150, seed=340 + (s > 0)))
    for ln in L:
        ln['zmin'] = max(F * (abs(ln['x']) - 0.75) / (SW / 2) - 0.3, 3.0)
    return L


LANES = _lanes()
UCOLS = [np.array(c, np.float32) for c in [
    (0.10, 0.11, 0.16), (0.07, 0.08, 0.12), (0.12, 0.10, 0.10), (0.06, 0.10, 0.16),
    (0.16, 0.14, 0.12), (0.05, 0.05, 0.07), (0.20, 0.08, 0.05), (0.08, 0.13, 0.12),
    (0.04, 0.22, 0.24), (0.34, 0.21, 0.05), (0.22, 0.05, 0.14), (0.05, 0.08, 0.26)]]


def walkers(t):
    out = []
    for ln in LANES:
        rng = np.random.default_rng(ln['seed'])
        span = ln['zmax'] - ln['zmin']
        N = int(round(span / ln['d'] / ln['M'])) * ln['M']
        Lz = N * ln['d']
        variants = []
        for v in range(ln['M']):
            variants.append(dict(R=rng.uniform(0.42, 0.56), hu=rng.uniform(1.78, 2.02),
                                 ucol=UCOLS[rng.integers(len(UCOLS))] * rng.uniform(0.7, 1.3),
                                 phase=rng.uniform(0, 6.28), dx=rng.uniform(-0.25, 0.25), dz=rng.uniform(-0.5, 0.5)))
        speed = ln['M'] * ln['d'] / T
        off = rng.uniform(0, ln['d'])
        for k in range(N):
            p = variants[k % ln['M']]
            z = ln['zmin'] + ((k * ln['d'] + off + ln['dir'] * speed * t) % Lz)
            out.append((ln['x'] + p['dx'], z + p['dz'] * 0, p))
    return out


def render_layer(hc, vs, mode, t, pre=None):
    col, mat, depth = render_base(hc, vs, mode, t)
    cv = Canvas(col, mat, hc, vs)
    if pre is not None:
        pre(cv)
    items = []
    for lx_, lz_, I in LAMPS:
        items.append((lz_, 'lamp', (lx_, lz_, I)))
    if mode == 'dusk':
        for x, z, p in walkers(t):
            items.append((z, 'walk', (x, z, p)))
        items.append((FIGURE['z'], 'walk', (FIGURE['x'], FIGURE['z'], FIGURE)))
    else:
        for zg in (20.0, 27.0, 35.0, 45.0, 57.0):
            items.append((zg, 'garland', zg))
        for k in range(0):
            for sgn in (-1, 1):
                zt = 40.0 + 22.0 * k + (11.0 if sgn > 0 else 0)
                items.append((zt, 'tree', (sgn * 4.3, zt)))
        items.append((FIGURE['z'], 'walk', (FIGURE['x'], FIGURE['z'], FIGURE_SUMMER)))
    items.sort(key=lambda it: -it[0])
    for z, kind, a in items:
        if kind == 'lamp':
            draw_lamp(cv, a[0], a[1], a[2], mode)
        elif kind == 'walk':
            draw_walker(cv, a[0], a[1], a[2], t, mode)
        elif kind == 'tree':
            draw_tree(cv, a[0], a[1])
        else:
            draw_garland(cv, a, mode)
    if mode == 'dusk':
        add_glows(cv)
    return cv


def add_glows(cv):
    for x, z, I in LAMPS:
        if z < 1:
            continue
        sx = CX + F * x / z
        sy = CY - cv.vs * F * (LAMP_H + 0.05 - cv.hc) / z
        s1 = max(0.30 * F / z, 1.0); s2 = max(0.9 * F / z, 2.5)
        rad = int(min(5 * s2, 400))
        i0 = max(int(sx) - rad, 0); i1 = min(int(sx) + rad, SW)
        j0 = max(int(sy) - rad, 0); j1 = min(int(sy) + rad, SH)
        if i1 <= i0 or j1 <= j0:
            continue
        dx = PX[i0:i1][None, :] - sx; dy = PY[j0:j1][:, None] - sy
        r2 = dx * dx + dy * dy
        k = np.exp(-z / 160.0)
        g = I * k * (1.0 * np.exp(-r2 / (2 * s1 * s1)) + 0.07 / (1 + r2 / (s2 * s2)) ** 1.5)
        cv.col[j0:j1, i0:i1] += g[..., None] * LAMP_COL
        cv.halo[j0:j1, i0:i1] += g
