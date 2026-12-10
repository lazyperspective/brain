"""10 - volumetric impressionism: scene (reference) renderer.

Renders the HDR 'reference' of the scene at base resolution (540x960):
dawn sky, ring of pines, mist giant (2D volumetric density with
light marching toward the sun), fog band, screen-space god rays and a
mirror lake with ripple rings.  The painter (paint.py) turns this into
broken-colour dabs at full resolution.
"""
import math
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter

W0, H0 = 540, 960
SC = float(W0)            # base pixels per unit u
VH = 1.0667               # far shoreline (v units, v = y / W)
VE = 1.035                # true horizon (eye level)
VG = 1.104                # giant reflection line (its feet)

_rng = np.random.RandomState(1234)
PERM = np.concatenate([_rng.permutation(256)] * 2).astype(np.int64)


# ----------------------------------------------------------------- noise
@njit(cache=True, fastmath=True, inline='always')
def _fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


@njit(cache=True, fastmath=True, inline='always')
def _grad(h, x, y, z):
    h = h & 15
    u = x if h < 8 else y
    if h < 4:
        v = y
    elif h == 12 or h == 14:
        v = x
    else:
        v = z
    r = u if (h & 1) == 0 else -u
    r += v if (h & 2) == 0 else -v
    return r


@njit(cache=True, fastmath=True)
def noise3(x, y, z):
    xf = math.floor(x); yf = math.floor(y); zf = math.floor(z)
    X = int(xf) & 255; Y = int(yf) & 255; Z = int(zf) & 255
    x -= xf; y -= yf; z -= zf
    u = _fade(x); v = _fade(y); w = _fade(z)
    P = PERM
    A = P[X] + Y; AA = P[A] + Z; AB = P[A + 1] + Z
    B = P[X + 1] + Y; BA = P[B] + Z; BB = P[B + 1] + Z
    g1 = _grad(P[AA], x, y, z); g2 = _grad(P[BA], x - 1, y, z)
    g3 = _grad(P[AB], x, y - 1, z); g4 = _grad(P[BB], x - 1, y - 1, z)
    g5 = _grad(P[AA + 1], x, y, z - 1); g6 = _grad(P[BA + 1], x - 1, y, z - 1)
    g7 = _grad(P[AB + 1], x, y - 1, z - 1); g8 = _grad(P[BB + 1], x - 1, y - 1, z - 1)
    l1 = g1 + u * (g2 - g1); l2 = g3 + u * (g4 - g3)
    l3 = g5 + u * (g6 - g5); l4 = g7 + u * (g8 - g7)
    m1 = l1 + v * (l2 - l1); m2 = l3 + v * (l4 - l3)
    return m1 + w * (m2 - m1)


@njit(cache=True, fastmath=True)
def fbm(x, y, z, octs):
    s = 0.0; a = 1.0; n = 0.0
    for o in range(octs):
        s += a * noise3(x, y, z); n += a
        x = x * 2.03 + 17.1; y = y * 2.03 + 5.3; z = z * 1.6 + 3.1
        a *= 0.5
    return s / n


@njit(cache=True, fastmath=True)
def billow(x, y, z, octs):
    s = 0.0; a = 1.0; n = 0.0
    for o in range(octs):
        s += a * abs(noise3(x, y, z)); n += a
        x = x * 2.07 + 11.1; y = y * 2.07 + 7.7; z = z * 1.6 + 1.3
        a *= 0.55
    return s / n


@njit(cache=True, fastmath=True, inline='always')
def sstep(a, b, x):
    t = (x - a) / (b - a)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return t * t * (3.0 - 2.0 * t)


def shore_fn(u):
    u = np.asarray(u, dtype=np.float64)
    s = np.full_like(u, VH)
    a = np.clip((0.30 - u) / 0.30, 0, 1)
    b = np.clip((u - 0.80) / 0.20, 0, 1)
    s = s + 0.040 * a ** 2.0 + 0.026 * b ** 2.0
    return s


def sun_pos(t):
    return 0.335, 1.012 - 0.0040 * t


# ----------------------------------------------------------------- palette
SUN = np.array([1.00, 0.72, 0.42])
SUN_HOT = np.array([1.00, 0.93, 0.74])
SKY_TOP = np.array([0.10, 0.27, 0.42])
SKY_MID = np.array([0.36, 0.55, 0.66])
SKY_LOW = np.array([0.88, 0.66, 0.62])
SKY_HOR = np.array([1.00, 0.70, 0.46])


# ----------------------------------------------------------------- pines
@njit(cache=True, fastmath=True)
def draw_pines(alpha, trees):
    H, W = alpha.shape
    for k in range(trees.shape[0]):
        bx = trees[k, 0]; by = trees[k, 1]; h = trees[k, 2]
        w = trees[k, 3]; seed = trees[k, 4]; lean = trees[k, 5]
        tiers = 5.0 + h * 26.0
        if tiers > 16.0:
            tiers = 16.0
        i0 = int((by - h) * SC) - 2; i1 = int(by * SC) + 3
        j0 = int((bx - w - abs(lean) * h) * SC) - 3
        j1 = int((bx + w + abs(lean) * h) * SC) + 3
        if i0 < 0: i0 = 0
        if i1 > H: i1 = H
        if j0 < 0: j0 = 0
        if j1 > W: j1 = W
        for i in range(i0, i1):
            v = (i + 0.5) / SC
            s = (by - v) / h
            if s < -0.02 or s > 1.0:
                continue
            ph = (s * tiers + seed) % 1.0
            prof = (1.0 - s) ** 0.9
            hw = w * prof * (0.38 + 0.62 * (1.0 - ph) ** 1.6)
            rag = noise3(s * h * SC * 0.30, seed * 13.7, 0.5)
            hw *= 0.82 + 0.45 * rag
            if s < 0.10:
                hw = max(hw * (s / 0.10), w * 0.05)
            if s > 0.93:
                hw = max(hw, w * 0.02 * (1.0 - s) / 0.07)
            cx = bx + lean * s * h + 0.15 * w * noise3(s * 3.0, seed, 2.0) * s
            for j in range(j0, j1):
                u = (j + 0.5) / SC
                dx = abs(u - cx)
                a = (hw - dx) * SC + 0.5
                if a <= 0.0:
                    continue
                if a > 1.0:
                    a = 1.0
                # holes near the branch tips let light through
                if dx > hw * 0.55 and h > 0.15:
                    hn = noise3(u * SC * 0.25, v * SC * 0.25, seed)
                    if hn > 0.18:
                        a *= 0.15
                if a > alpha[i, j]:
                    alpha[i, j] = a


def make_trees():
    r = np.random.RandomState(77)
    far, side, fg = [], [], []
    u = -0.05
    while u < 1.05:
        mass = 0.5 + 0.5 * math.sin(u * 9.0 + 1.3) * math.sin(u * 3.1)
        h = 0.014 + 0.046 * (0.3 + 0.7 * mass) * r.uniform(0.5, 1.0)
        far.append([u, VH + 0.003, h, h * 0.24, r.rand() * 10, r.uniform(-0.03, 0.03)])
        u += r.uniform(0.004, 0.012)
    for side_k in (0, 1):
        u = -0.06 if side_k == 0 else 0.70
        end = 0.30 if side_k == 0 else 1.06
        while u < end:
            sh = float(shore_fn(np.array([u]))[0])
            close = min(max((0.24 - u) / 0.30 if u < 0.5 else (u - 0.78) / 0.26, 0.0), 1.0)
            h = (0.045 + 0.46 * close ** 1.1) * r.uniform(0.55, 1.0)
            side.append([u + r.uniform(-0.004, 0.004), sh - 0.006 * close, h, h * 0.22,
                         r.rand() * 10, r.uniform(-0.02, 0.02)])
            u += r.uniform(0.006, 0.016) * (1 + 1.5 * close)
    fg = np.zeros((0, 6))
    return (np.array(far, dtype=np.float64), np.array(side, dtype=np.float64),
            np.asarray(fg, dtype=np.float64).reshape(-1, 6))


class Static:
    """Everything that does not change over time."""

    def __init__(self):
        ii, jj = np.mgrid[0:H0, 0:W0]
        self.U = ((jj + 0.5) / SC)
        self.V = ((ii + 0.5) / SC)
        self.shore = shore_fn(self.U[0])                       # per column
        far, side, fg = make_trees()
        self.a_far = np.zeros((H0, W0)); draw_pines(self.a_far, far)
        self.a_side = np.zeros((H0, W0)); draw_pines(self.a_side, side)
        self.a_fg = np.zeros((H0, W0)); draw_pines(self.a_fg, fg)
        # forest mass bands at the foot of the tree lines
        U, V = self.U, self.V
        band = np.clip((V - (VH - 0.010 - 0.006 * np.sin(U * 40) ** 2)) * SC, 0, 1) * (V < VH + 0.004)
        self.a_far = np.maximum(self.a_far, band)
        sh = self.shore[None, :]
        bank = (sh > VH + 0.002) & (V < sh)
        bank_top = sh - 0.012
        self.a_side = np.maximum(self.a_side, bank * np.clip((V - bank_top) * SC, 0, 1))
        # distant hills
        hill = VH - 0.050 - 0.040 * (0.5 + 0.5 * np.sin(U * 5.1 + 0.7)) * (0.6 + 0.4 * np.sin(U * 13.0))
        self.a_hill = np.clip((V - hill) * SC * 0.5, 0, 1) * (V < VH + 0.01)
        a_all = np.maximum(np.maximum(self.a_far, self.a_side), self.a_fg)
        self.a_trees = a_all
        # rims (inside edge of silhouettes)
        self.rim_far = np.clip((self.a_far - gaussian_filter(self.a_far, 1.2)) * 3, 0, 1)
        self.rim_side = np.clip((self.a_side - gaussian_filter(self.a_side, 1.5)) * 3, 0, 1)
        self.rim_fg = np.clip((self.a_fg - gaussian_filter(self.a_fg, 2.0)) * 3, 0, 1)
        # water mask
        self.water = (V > sh)
        # dither for ray marching
        self.dither = np.random.RandomState(5).rand(H0, W0)


# ----------------------------------------------------------------- sky
@njit(cache=True, fastmath=True)
def sky_kernel(out, src, t, su, sv, top, mid, low, hor, sun, sunhot):
    H, W = out.shape[0], out.shape[1]
    for i in range(H):
        v = (i + 0.5) / SC
        if v > VH + 0.06:
            break
        h = v / VH
        for c in range(3):
            if h < 0.5:
                k = sstep(0.0, 0.5, h)
                col = top[c] + (mid[c] - top[c]) * k
            elif h < 0.84:
                k = sstep(0.5, 0.84, h)
                col = mid[c] + (low[c] - mid[c]) * k
            else:
                k = sstep(0.84, 1.0, h)
                col = low[c] + (hor[c] - low[c]) * k
            out[i, 0, c] = col  # temp store column-invariant gradient
        g0 = out[i, 0, 0]; g1 = out[i, 0, 1]; g2 = out[i, 0, 2]
        for j in range(W):
            u = (j + 0.5) / SC
            du = u - su; dv = (v - sv)
            d = math.sqrt(du * du + dv * dv)
            # horizon band glow, wider horizontally
            hb = math.exp(-((v - VH) / 0.16) ** 2) * math.exp(-abs(du) / 0.55)
            g_in = math.exp(-d / 0.075)
            g_mid = math.exp(-d / 0.30)
            r = g0; g = g1; b = g2
            r += 0.40 * hb * sun[0] + 0.45 * g_in * sun[0] + 0.20 * g_mid * 1.0
            g += 0.40 * hb * sun[1] + 0.45 * g_in * sun[1] + 0.20 * g_mid * 0.62
            b += 0.40 * hb * sun[2] + 0.45 * g_in * sun[2] + 0.20 * g_mid * 0.50
            # soft stratus banks low in the sky, lit from below by the sun
            if v < 1.0:
                n = fbm(u * 1.5 + t * 0.010, v * 6.5, 3.3 + t * 0.015, 5)
                m = sstep(0.02, 0.32, n) * sstep(0.45, 0.70, v) * sstep(1.0, 0.86, v)
                m2 = sstep(0.10, 0.40, fbm(u * 1.1 - 4.0 + t * 0.008, v * 5.0, 8.0, 4)) \
                    * sstep(0.10, 0.28, v) * sstep(0.48, 0.30, v)
                lit = math.exp(-d / 0.45)
                cr = 0.78 + 0.30 * lit; cg = 0.60 + 0.20 * lit; cb = 0.66 - 0.06 * lit
                k = m * 0.50 + m2 * 0.22
                r += (cr - r) * k; g += (cg - g) * k; b += (cb - b) * k
            # sun disc
            disc = sstep(0.026, 0.019, d)
            s = math.exp(-d / 0.022)
            r += disc * 2.2 * sunhot[0] + 0.8 * s
            g += disc * 2.0 * sunhot[1] + 0.6 * s
            b += disc * 1.4 * sunhot[2] + 0.3 * s
            # thin cloud bars drifting across the rising sun
            bar = 0.0
            if v > 0.90 and v < 1.06:
                nb_ = fbm(u * 2.2 + t * 0.012, v * 34.0, 5.5, 4)
                bar = sstep(0.02, 0.30, nb_) * sstep(0.90, 0.95, v) * sstep(1.06, 1.0, v)
                eg = math.exp(-d / 0.12)
                br_ = 0.50 + 0.65 * eg; bg_ = 0.34 + 0.38 * eg; bb_ = 0.42 + 0.10 * eg
                k = bar * 0.80
                r += (br_ - r) * k; g += (bg_ - g) * k; b += (bb_ - b) * k
            out[i, j, 0] = r; out[i, j, 1] = g; out[i, j, 2] = b
            src[i, j] = (2.5 * disc + 1.2 * g_in + 0.55 * g_mid + 0.25 * hb) * (1.0 - 0.85 * bar)


# ----------------------------------------------------------------- giant
@njit(cache=True, fastmath=True, inline='always')
def _cap(pu, pv, ax, ay, bx, by, ra, rb):
    bau = bx - ax; bav = by - ay
    pau = pu - ax; pav = pv - ay
    h = (pau * bau + pav * bav) / (bau * bau + bav * bav + 1e-12)
    if h < 0.0:
        h = 0.0
    elif h > 1.0:
        h = 1.0
    du = pau - bau * h; dv = pav - bav * h
    return math.sqrt(du * du + dv * dv) - (ra + (rb - ra) * h)


@njit(cache=True, fastmath=True, inline='always')
def _smin(a, b, k):
    h = 0.5 + 0.5 * (b - a) / k
    if h < 0.0:
        h = 0.0
    elif h > 1.0:
        h = 1.0
    return b + (a - b) * h - k * h * (1.0 - h)


@njit(cache=True, fastmath=True)
def giant_density(D, HG, caps, t, hipx, footx, footv, lift, puffx, puff_age, i0, i1, j0, j1):
    for i in range(i0, i1):
        v = (i + 0.5) / SC
        for j in range(j0, j1):
            u = (j + 0.5) / SC
            lu = u - hipx * 0.85
            lv = v
            wx = noise3(lu * 6.0, lv * 6.0 + t * 0.20, t * 0.10)
            wy = noise3(lu * 6.0 + 31.7, lv * 6.0 + t * 0.20, t * 0.10 + 5.0)
            pu = u + 0.009 * wx
            pv = v + 0.009 * wy
            sd = 10.0
            for c in range(caps.shape[0]):
                d = _cap(pu, pv, caps[c, 0], caps[c, 1], caps[c, 2], caps[c, 3], caps[c, 4], caps[c, 5])
                sd = _smin(sd, d, caps[c, 6])
            if sd > 0.16:
                D[i, j] = 0.0
                HG[i, j] = 0.0
                continue
            # sculpted cumulus billows on the surface
            b = billow(lu * 13.0, (lv + t * 0.012) * 13.0, t * 0.06, 4)
            sd2 = sd - 0.030 * (b - 0.25)
            dens = sstep(0.006, -0.022, sd2)
            dens *= 0.78 + 0.30 * fbm(lu * 9.0, lv * 9.0 + t * 0.05, 7.0 + t * 0.05, 3)
            # soft rising wisps curling off the head, shoulders and back
            if sd2 > -0.03:
                hgt = sstep(0.95, 0.25, v)
                su_ = lu * 0.92 - lv * 0.38
                sv_ = lu * 0.38 + lv * 0.92
                n = fbm(su_ * 5.0 - t * 0.03, sv_ * 7.5 + t * 0.12, 2.0 + t * 0.06, 4)
                fall = math.exp(-max(sd2, 0.0) / (0.012 + 0.026 * hgt))
                wisp = fall * sstep(0.10, 0.40, n)
                dens = max(dens, wisp * (0.10 + 0.55 * hgt))
            # mist curtain pouring from the lifted foot
            if lift > 0.003 and v > footv - 0.01:
                du = (u - footx) / (0.018 + 0.02 * (v - footv))
                cur = math.exp(-du * du)
                st = 0.5 + 0.5 * noise3(u * 120.0, v * 8.0 - t * 1.5, 1.0)
                dens = max(dens, cur * st * min(lift / 0.03, 1.0) * 0.55 * sstep(VG + 0.01, VG - 0.02, v))
            # legs dissolve into the water fog
            dens *= 0.55 + 0.45 * sstep(1.11, 1.02, v)
            D[i, j] = dens
            # relief height: rounded limbs + cumulus lobes, for sculpted shading
            dome = math.sqrt(min(max(-sd2 / 0.07, 0.0), 1.0))
            lob = billow(lu * 22.0 + 3.3, (lv + t * 0.010) * 22.0, t * 0.05 + 1.0, 2)
            lob2 = billow(lu * 6.0 + 7.1, (lv + t * 0.008) * 6.0, t * 0.04 + 4.0, 2)
            HG[i, j] = dome * 0.60 + 0.32 * math.sqrt(lob2) + 0.08 * math.sqrt(lob)
    # splash puff when the foot lands
    if puff_age > 0.0:
        R = 0.03 + 0.05 * puff_age ** 0.6
        amp = 0.85 * math.exp(-puff_age / 1.0) * sstep(0.0, 0.15, puff_age)
        cy = VG - 0.012 - 0.025 * puff_age
        for i in range(i0, i1):
            v = (i + 0.5) / SC
            for j in range(j0, j1):
                u = (j + 0.5) / SC
                dx = (u - puffx) / (R * 1.9)
                dy = (v - cy) / R
                r = math.sqrt(dx * dx + dy * dy)
                n = billow(u * 30.0, v * 30.0 - puff_age * 0.6, puff_age * 0.4, 3)
                p = amp * sstep(1.0, 0.3, r + 0.6 * (n - 0.3))
                if p > D[i, j]:
                    D[i, j] = D[i, j] + (p - D[i, j]) * 0.8


@njit(cache=True, fastmath=True)
def _bil(A, x, y):
    H, W = A.shape[0], A.shape[1]
    if x < 0.0: x = 0.0
    if y < 0.0: y = 0.0
    if x > W - 1.001: x = W - 1.001
    if y > H - 1.001: y = H - 1.001
    x0 = int(x); y0 = int(y)
    fx = x - x0; fy = y - y0
    return (A[y0, x0] * (1 - fx) * (1 - fy) + A[y0, x0 + 1] * fx * (1 - fy)
            + A[y0 + 1, x0] * (1 - fx) * fy + A[y0 + 1, x0 + 1] * fx * fy)


@njit(cache=True, fastmath=True)
def light_march(Tsun, D, su, sv, sigma, dither, i0, i1, j0, j1):
    sx = su * SC - 0.5; sy = sv * SC - 0.5
    for i in range(i0, i1):
        for j in range(j0, j1):
            if D[i, j] < 0.002:
                Tsun[i, j] = 1.0
                continue
            dx = sx - j; dy = sy - i
            L = math.sqrt(dx * dx + dy * dy)
            Lm = min(L, 0.42 * SC)
            n = 28
            st = Lm / n
            ux = dx / (L + 1e-9); uy = dy / (L + 1e-9)
            tau = 0.0
            o = dither[i, j]
            for k in range(n):
                s = (k + o) * st
                tau += _bil(D, j + ux * s, i + uy * s)
            tau *= st / SC
            Tsun[i, j] = math.exp(-sigma * tau)


@njit(cache=True, fastmath=True)
def radial_blur(R, S, su, sv, dither, nsteps, decay):
    H, W = S.shape
    sx = su * SC - 0.5; sy = sv * SC - 0.5
    for i in range(H):
        for j in range(W):
            dx = sx - j; dy = sy - i
            acc = 0.0; wsum = 0.0; wk = 1.0
            o = dither[i, j]
            for k in range(nsteps):
                f = (k + o) / nsteps
                acc += _bil(S, j + dx * f, i + dy * f) * wk
                wsum += wk
                wk *= decay
            R[i, j] = acc / wsum


# ----------------------------------------------------------------- water
@njit(cache=True, fastmath=True)
def water_offsets(OFF, HL, shore, rip, t, su, i_start):
    H, W = OFF.shape
    for i in range(i_start, H):
        v = (i + 0.5) / SC
        dv = v - VE
        for j in range(W):
            u = (j + 0.5) / SC
            if v <= shore[j]:
                OFF[i, j] = 0.0
                HL[i, j] = 0.0
                continue
            Z = 0.06 / dv
            X = (u - 0.5) * Z
            # mirror-still water: faint long swell
            m = noise3(X * 9.0, Z * 22.0, t * 0.25) * 0.6 + noise3(X * 25.0, Z * 70.0, t * 0.4) * 0.4
            amp = 0.0010 + 0.0060 * dv
            # sun path: glitter = stronger break-up near the sun column
            off = amp * m
            hl = 0.0
            for s in range(rip.shape[0]):
                age = t - rip[s, 2]
                if age <= 0.0:
                    continue
                us = rip[s, 0]; vs = rip[s, 1]; A = rip[s, 3]; spd = rip[s, 4]
                sq = max((vs - VE) * 2.2, 0.06)
                ddu = u - us; ddv = (v - vs) / sq
                r = math.sqrt(ddu * ddu + ddv * ddv) + 1e-6
                front = spd * age
                wpk = 0.010 + 0.010 * age
                lam = 0.010 + 0.0025 * age
                x = r - front
                if x > 3.0 * wpk or x < -4.0 * wpk:
                    continue
                env = A * math.exp(-age / 5.0) * math.exp(-(x / wpk) ** 2) * min(1.0, r / 0.01)
                wv = math.sin(6.2831853 * x / lam)
                off += env * wv * 0.012 * (ddv / r) * sq
                hl += env * math.cos(6.2831853 * x / lam)
            OFF[i, j] = off
            HL[i, j] = hl


@njit(cache=True, fastmath=True)
def shadow_march(Tr, Oc, su, sv, dither, nsteps, kappa):
    """Transmittance of sunlight from the sun to every pixel through occluders (screen space)."""
    H, W = Oc.shape
    sx = su * SC - 0.5; sy = sv * SC - 0.5
    for i in range(H):
        for j in range(W):
            dx = sx - j; dy = sy - i
            L = math.sqrt(dx * dx + dy * dy)
            if L < 1.0:
                Tr[i, j] = 1.0
                continue
            st = L / nsteps
            o = dither[i, j]
            tau = 0.0
            for k in range(nsteps):
                f = (k + o) / nsteps
                tau += _bil(Oc, j + dx * f, i + dy * f)
            Tr[i, j] = math.exp(-kappa * tau * st)
