"""Ferrofluid style test: heightfield ray tracer (numba, single thread) + physical-ish post.

World: x right, y away from camera, z up. Mirror plate is z=0.
Fluid is a heightfield h(x,y) on an N x N grid, rebuilt every frame from
analytic pieces (pool, petal ridges, Rosensweig spikes, liquid towers, ripples).
"""
import os, sys, time, math
os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import numpy as np
from numba import njit

HERE = os.path.dirname(os.path.abspath(__file__))
FPS, NFR = 30, 150
DUR = NFR / FPS

# ---------------------------------------------------------------- grid
L = 1.32            # grid half extent (world units)
N = 1600            # grid resolution
DX = 2 * L / (N - 1)
B = 8               # max-mip block

rng = np.random.default_rng(7)
PLATE_R = 4.6
PLATE_F0 = 0.45

# ---------------------------------------------------------------- helpers
def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)

def sst(a, b, x):  # scalar
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)

def spring(x, zeta=0.45, w=9.0):
    """0->1 with overshoot; x in seconds since start (<=0 -> 0)."""
    if x <= 0:
        return 0.0
    wd = w * math.sqrt(1 - zeta * zeta)
    return 1 - math.exp(-zeta * w * x) * (math.cos(wd * x) + zeta * w / wd * math.sin(wd * x))

# ---------------------------------------------------------------- scene layout (static)
P = 7                         # petals
TH0 = 0.31                    # petal phase
PET_S0, PET_S1 = 0.40, 1.16   # petal radial extent
SPACING = 0.068
SATS = []

def petal_axis(k):
    return TH0 + 2 * math.pi * k / P

def petal_halfwidth(u):
    f = (u - PET_S0) / (PET_S1 - PET_S0)
    if f <= 0 or f >= 1:
        return 0.0
    return 0.215 * math.sin(math.pi * f ** 0.85) ** 0.8

TWIST = 0.42                  # radians of spiral over petal length

def petal_point(k, u, v):
    """petal-local (u along, v across, in world units) -> world xy"""
    ang = petal_axis(k) + TWIST * (u - PET_S0) ** 1.3
    ax, ay = math.cos(ang), math.sin(ang)
    return u * ax - v * ay, u * ay + v * ax, ang

def build_spikes():
    S = []   # x, y, R, H, leanx, leany, t_on, group, extra
    for k in range(P):
        row = 0
        u = PET_S0 + 0.03
        while u < PET_S1 - 0.02:
            w = petal_halfwidth(u)
            off = 0.5 * SPACING if row % 2 else 0.0
            nv = int(w / SPACING) + 1
            for j in range(-nv - 1, nv + 2):
                v = j * SPACING + off
                if abs(v) > w * 0.92:
                    continue
                vv = v + rng.normal(0, 0.0018)
                uu = u + rng.normal(0, 0.0018)
                x, y, ang = petal_point(k, uu, vv)
                f = (uu - PET_S0) / (PET_S1 - PET_S0)
                prof = math.sin(math.pi * min(max(f, 0.02), 0.98) ** 0.75) ** 0.6
                acr = 1 - 0.55 * (abs(v) / max(w, 1e-3)) ** 2
                Hs = 0.118 * prof * acr * (1 + rng.normal(0, 0.035))
                Rs = SPACING * (0.62 + 0.18 * prof)
                # lean outward along petal and slightly away from petal axis
                lean = 0.14 + 0.05 * f
                lx = math.cos(ang) * lean - math.sin(ang) * (v / max(w, 1e-3)) * 0.06
                ly = math.sin(ang) * lean + math.cos(ang) * (v / max(w, 1e-3)) * 0.06
                ton = 0.55 + 0.10 * k / P + 0.95 * f + 0.06 * abs(v) / 0.2 + rng.normal(0, 0.02)
                S.append([x, y, Rs, max(Hs, 0.025), lx, ly, ton, 0, f])
            u += SPACING * 0.866
            row += 1
    # satellite droplets on the plate, each raises one spike
    for (r, a, R0) in SATS:
        S.append([r * math.cos(a), r * math.sin(a), R0 * 0.85, 0.02 + 0.55 * R0, 0.25 * math.cos(a), 0.25 * math.sin(a), 0.62 + 0.4 * (r - 1.1), 2, 1.0])
    # stamen ring around the city
    nring = 26
    for i in range(nring):
        a = 2 * math.pi * (i + 0.5) / nring + 0.05
        r = 0.355 + 0.012 * math.sin(5 * a)
        S.append([r * math.cos(a), r * math.sin(a), 0.036, 0.055 * (1 + rng.normal(0, 0.1)),
                  0.10 * math.cos(a), 0.10 * math.sin(a), 0.45 + 0.004 * i, 1, 0.0])
    return np.array(S, dtype=np.float64)

def build_towers():
    # cx, cy, a, b, rot, H, tiers, t_on
    T = [
        (-0.05, 0.10, 0.075, 0.065, 0.08, 1.10, 3, 1.95),
        (0.13, 0.02, 0.060, 0.055, -0.06, 0.84, 3, 2.02),
        (-0.20, 0.00, 0.055, 0.060, 0.18, 0.72, 2, 2.08),
        (0.05, -0.14, 0.050, 0.048, 0.25, 0.56, 2, 2.12),
        (0.27, 0.10, 0.045, 0.050, 0.10, 0.62, 2, 2.06),
        (-0.12, -0.17, 0.048, 0.042, -0.12, 0.44, 2, 2.18),
        (0.11, 0.23, 0.050, 0.046, 0.30, 0.95, 2, 2.00),
        (-0.23, 0.19, 0.046, 0.044, -0.2, 0.64, 2, 2.10),
        (-0.30, -0.10, 0.038, 0.040, 0.05, 0.34, 1, 2.22),
        (0.24, -0.14, 0.040, 0.038, 0.3, 0.38, 1, 2.20),
        (0.31, -0.01, 0.032, 0.034, 0.0, 0.29, 1, 2.25),
        (-0.02, -0.27, 0.040, 0.034, -0.1, 0.25, 1, 2.28),
        (0.00, 0.31, 0.040, 0.036, 0.2, 0.50, 2, 2.15),
        (-0.32, 0.08, 0.034, 0.036, 0.1, 0.40, 1, 2.16),
        (0.17, -0.27, 0.030, 0.030, 0.0, 0.21, 1, 2.30),
        (-0.17, -0.29, 0.030, 0.032, 0.4, 0.19, 1, 2.32),
    ]
    return np.array(T, dtype=np.float64)

TIER_STEP = 0.17

SPIKES = build_spikes()
TOWERS = build_towers()

# iridescence film thickness field (static, low frequency)
def make_noise(n, scales, seed):
    r = np.random.default_rng(seed)
    out = np.zeros((n, n))
    from scipy.ndimage import zoom
    for s, amp in scales:
        g = r.normal(size=(s, s))
        out += amp * zoom(g, n / s, order=3)[:n, :n]
    return out
FILM = (335 + 45 * make_noise(256, [(6, 1.0), (14, 0.5)], 3)).astype(np.float64)

# ---------------------------------------------------------------- timeline
T_BLOOM0 = 0.40
T_COLL = 3.62     # field off

def field_on(t):
    return sst(0.25, 0.7, t) * (1 - sst(T_COLL, T_COLL + 0.12, t))

def struct_amount(t):
    """overall amount of fluid pulled into structure (for volume)"""
    return sst(0.4, 1.6, t) * (1 - sst(T_COLL, T_COLL + 0.5, t))

# ---------------------------------------------------------------- numba kernels
@njit(cache=True, fastmath=True)
def add_spikes(Hf, S, amps, Lg, dx, pw):
    n = Hf.shape[0]
    for q in range(S.shape[0]):
        a = amps[q]
        if abs(a) < 1e-5:
            continue
        x0, y0, R, lx, ly = S[q, 0], S[q, 1], S[q, 2], S[q, 4], S[q, 5]
        Hh = a
        # lean scales with height so the tip offset is lean*H
        ext = R + abs(Hh) * (abs(lx) + abs(ly)) + 2 * dx
        i0 = max(int((x0 - ext + Lg) / dx), 0); i1 = min(int((x0 + ext + Lg) / dx) + 1, n - 1)
        j0 = max(int((y0 - ext + Lg) / dx), 0); j1 = min(int((y0 + ext + Lg) / dx) + 1, n - 1)
        e = 0.05
        norm = math.sqrt(1 + e * e) - e
        for j in range(j0, j1 + 1):
            y = -Lg + j * dx
            for i in range(i0, i1 + 1):
                x = -Lg + i * dx
                z = 0.0
                for it in range(3):
                    ddx = x - x0 - lx * z
                    ddy = y - y0 - ly * z
                    s = math.sqrt(ddx * ddx + ddy * ddy) / R
                    if s >= 1.0:
                        z = 0.0
                        break
                    s2 = (math.sqrt(s * s + e * e) - e) / norm
                    z = Hh * (1 - s2) ** pw
                    if Hh < 0:
                        break
                if z != 0.0:
                    Hf[j, i] += z

@njit(cache=True, fastmath=True)
def add_towers(Hf, T, hs, spread, Lg, dx):
    n = Hf.shape[0]
    for q in range(T.shape[0]):
        Ht = hs[q]
        if Ht < 1e-4:
            continue
        cx, cy, a, b, rot, ntier = T[q, 0], T[q, 1], T[q, 2], T[q, 3], T[q, 4], int(T[q, 6])
        sp = spread[q]
        a = a * sp; b = b * sp
        cr, sr = math.cos(rot), math.sin(rot)
        ext = max(a, b) * 1.9 + 0.08
        i0 = max(int((cx - ext + Lg) / dx), 0); i1 = min(int((cx + ext + Lg) / dx) + 1, n - 1)
        j0 = max(int((cy - ext + Lg) / dx), 0); j1 = min(int((cy + ext + Lg) / dx) + 1, n - 1)
        for j in range(j0, j1 + 1):
            y = -Lg + j * dx
            for i in range(i0, i1 + 1):
                x = -Lg + i * dx
                u = (x - cx) * cr + (y - cy) * sr
                v = -(x - cx) * sr + (y - cy) * cr
                # superellipse distance in units of a/b
                pu = abs(u) / a; pv = abs(v) / b
                qn = (pu ** 4 + pv ** 4) ** 0.25
                # vertical flutes on the walls
                ang = math.atan2(v / b, u / a)
                qn = qn * (1.0 + 0.022 * math.cos(ang * 24.0))
                best = 0.0
                am = 0.5 * (a + b)
                flute = 0.0006 * math.cos(ang * 16.0)
                for k in range(ntier):
                    sk = 1.0 - 0.17 * k
                    if ntier == 1:
                        zk = Ht
                    else:
                        zk = Ht * (0.58 + 0.42 * (k / (ntier - 1)) ** 0.8)
                    # near-vertical liquid wall (constant slope) with a soft rounded shoulder
                    dist = (sk - qn) * am + flute
                    ramp = zk / (7.0 * dx) * dist + 0.5 * zk
                    if ramp > 0:
                        kr = 0.022
                        hh = max(kr - abs(ramp - zk), 0.0) / kr
                        val = min(ramp, zk) - hh * hh * kr * 0.25
                        if val > best:
                            best = val
                # meniscus skirt at the foot
                dq = qn - 1.0
                if dq > 0:
                    skirt = min(0.07, 0.5 * Ht) * math.exp(-dq * 6.0) * (1.0 - min(dq / 0.9, 1.0))
                    if skirt > best:
                        best = skirt
                Hf[j, i] = max(Hf[j, i], best + Hf[j, i] * 0.0) if best > 0 else Hf[j, i]

@njit(cache=True)
def maxmip(Hf, Bk):
    n = Hf.shape[0]
    m = (n - 1) // Bk + 1
    M = np.zeros((m, m), dtype=np.float32)
    for cj in range(m):
        for ci in range(m):
            mx = 0.0
            for j in range(cj * Bk, min(cj * Bk + Bk + 1, n)):
                for i in range(ci * Bk, min(ci * Bk + Bk + 1, n)):
                    if Hf[j, i] > mx:
                        mx = Hf[j, i]
            M[cj, ci] = mx
    return M

@njit(cache=True, fastmath=True)
def hs(Hf, x, y, Lg, dx):
    n = Hf.shape[0]
    fx = (x + Lg) / dx; fy = (y + Lg) / dx
    if fx < 0 or fy < 0 or fx >= n - 1 or fy >= n - 1:
        return 0.0
    i = int(fx); j = int(fy)
    tx = fx - i; ty = fy - j
    h00 = Hf[j, i]; h10 = Hf[j, i + 1]; h01 = Hf[j + 1, i]; h11 = Hf[j + 1, i + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty

@njit(cache=True, fastmath=True)
def bil(G, x, y, Lg, dx):
    return hs(G, x, y, Lg, dx)

@njit(cache=True, fastmath=True)
def trace(Hf, M, Hmax, Lg, dx, Bk, ox, oy, oz, rx, ry, rz):
    """returns (t, kind) kind: 0 miss, 1 fluid, 2 plate"""
    INF = 1e30
    if rz >= 0 and oz >= Hmax:
        return INF, 0
    t0 = 0.0
    if oz > Hmax:
        t0 = (Hmax - oz) / rz
    tplane = INF
    if rz < 0:
        tplane = -oz / rz
    tend = tplane
    if rz > 0:
        tend = min(tend, (Hmax + 1e-4 - oz) / rz)
    # grid box clip
    for c in range(2):
        o = ox if c == 0 else oy
        r = rx if c == 0 else ry
        if abs(r) > 1e-12:
            ta = (-Lg - o) / r; tb = (Lg - o) / r
            if ta > tb:
                ta, tb = tb, ta
            if tb < tend:
                if tb < t0:
                    # never inside box
                    return (tplane, 2) if tplane < INF else (INF, 0)
                # leaving box before plane: after that height is 0 -> plate
                tend = tb
            if ta > t0:
                t0 = ta
        else:
            if o < -Lg or o > Lg:
                return (tplane, 2) if tplane < INF else (INF, 0)
    if t0 >= tend:
        return (tplane, 2) if tplane < INF else (INF, 0)
    hl = math.sqrt(rx * rx + ry * ry)
    dt_xy = 0.55 * dx / max(hl, 1e-9)
    dt_z = 0.0025 / max(abs(rz), 1e-9)
    dt = min(dt_xy, dt_z)
    t = t0
    m = M.shape[0]
    cell = Bk * dx
    prev_t = t
    prev_f = (oz + rz * t) - hs(Hf, ox + rx * t, oy + ry * t, Lg, dx)
    if prev_f < 0:
        return t, 1
    while t < tend:
        x = ox + rx * t; y = oy + ry * t; z = oz + rz * t
        ci = int((x + Lg) / cell); cj = int((y + Lg) / cell)
        if ci < 0: ci = 0
        if cj < 0: cj = 0
        if ci >= m: ci = m - 1
        if cj >= m: cj = m - 1
        # exit of this coarse cell
        tx = INF; ty = INF
        if rx > 1e-12:
            tx = ((ci + 1) * cell - Lg - ox) / rx
        elif rx < -1e-12:
            tx = (ci * cell - Lg - ox) / rx
        if ry > 1e-12:
            ty = ((cj + 1) * cell - Lg - oy) / ry
        elif ry < -1e-12:
            ty = (cj * cell - Lg - oy) / ry
        tc = min(tx, ty, tend)
        if tc <= t:
            tc = t + dt
        zmin = min(z, oz + rz * tc)
        if zmin > M[cj, ci] + 1e-5:
            t = tc + 1e-7
            prev_t = t
            prev_f = (oz + rz * t) - hs(Hf, ox + rx * t, oy + ry * t, Lg, dx)
            continue
        # fine march to the cell exit
        while t < tc:
            t2 = min(t + dt, tc)
            f2 = (oz + rz * t2) - hs(Hf, ox + rx * t2, oy + ry * t2, Lg, dx)
            if f2 < 0:
                a = prev_t if prev_t < t2 else t
                fa = prev_f
                b = t2
                for it in range(8):
                    mid = 0.5 * (a + b)
                    fm = (oz + rz * mid) - hs(Hf, ox + rx * mid, oy + ry * mid, Lg, dx)
                    if fm < 0:
                        b = mid
                    else:
                        a = mid
                th = 0.5 * (a + b)
                hh = hs(Hf, ox + rx * th, oy + ry * th, Lg, dx)
                if hh < 2e-4:
                    return th, 2
                return th, 1
            prev_t = t2; prev_f = f2
            t = t2
        t = tc + 1e-7
    if tplane < INF and tend >= tplane - 1e-9:
        return tplane, 2
    if tplane < INF and rz < 0:
        # left the grid box: rest is plate
        return tplane, 2
    return INF, 0

@njit(cache=True, fastmath=True)
def rectlight(az, el, a0, a1, e0, e1, soft):
    # soft-edged rectangle in (az, el) degrees, with diffuser hot-centre
    if az < a0 - 3 * soft or az > a1 + 3 * soft or el < e0 - 3 * soft or el > e1 + 3 * soft:
        return 0.0
    fa = min(az - a0, a1 - az) / soft
    fe = min(el - e0, e1 - el) / soft
    f = min(fa, fe)
    m = 1.0 / (1.0 + math.exp(-2.2 * f))
    ca = (az - 0.5 * (a0 + a1)) / (0.5 * (a1 - a0))
    ce = (el - 0.5 * (e0 + e1)) / (0.5 * (e1 - e0))
    hot = 1.0 - 0.28 * (ca * ca + ce * ce)
    return m * max(hot, 0.3)

@njit(cache=True, fastmath=True)
def env(dx_, dy_, dz_, EP):
    R = 0.0; G = 0.0; Bc = 0.0
    if dz_ < 0:
        dz_ = 0.0
    el = math.degrees(math.asin(min(dz_, 1.0)))
    az = math.degrees(math.atan2(dx_, dy_))   # 0 = away from camera
    azb = az - 180.0 if az > 0 else az + 180.0
    # dark studio
    amb = 0.0035 + 0.006 * math.exp(-el / 18.0)
    R += amb * 0.95; G += amb; Bc += amb * 1.1
    # luminous backdrop glow behind the subject (graded sweep)
    g = math.exp(-0.5 * (az / 30.0) ** 2) * math.exp(-0.5 * ((el - 15.0) / 8.5) ** 2)
    g += 0.12 * math.exp(-0.5 * (az / 60.0) ** 2) * math.exp(-0.5 * ((el - 8.0) / 14.0) ** 2)
    I = EP[0] * g
    R += I * 0.86; G += I * 0.93; Bc += I * 1.05
    # key softbox overhead, slightly behind camera
    o = rectlight(azb, el, -15.0, 15.0, 50.0, 68.0, 1.1)
    if o > 0:
        I = EP[1] * o
        R += I; G += I; Bc += I
    # top light directly over subject
    o2 = rectlight(az, el, -13.0, 13.0, 66.0, 82.0, 1.0)
    if o2 > 0:
        I = EP[2] * o2
        R += I; G += I * 0.99; Bc += I * 0.98
    # two tall strip lights, rear-sides (rim light)
    s1 = rectlight(az, el, -112.0, -105.0, 3.0, 58.0, 0.7)
    if s1 > 0:
        I = EP[3] * s1
        R += I * 1.0; G += I * 0.78; Bc += I * 0.55
    s2 = rectlight(az, el, 102.0, 108.0, 3.0, 58.0, 0.7)
    if s2 > 0:
        I = EP[4] * s2
        R += I * 0.75; G += I * 0.88; Bc += I * 1.0
    # tall vertical softbox behind camera, left (gives building faces their sheen)
    v1 = rectlight(azb, el, -26.0, -9.0, 4.0, 52.0, 1.2)
    if v1 > 0:
        I = EP[8] * v1
        R += I; G += I; Bc += I
    v2 = rectlight(azb, el, 12.0, 24.0, 10.0, 44.0, 1.2)
    if v2 > 0:
        I = EP[8] * 0.45 * v2
        R += I * 0.95; G += I; Bc += I * 1.06
    # soft backlight panel low behind the subject (seen in the plate behind the city)
    bk = rectlight(az, el, -30.0, 30.0, 13.0, 30.5, 0.6)
    if bk > 0:
        # softbox face with two thin seams
        if abs(az + 8.7) < 0.35 or abs(az - 8.7) < 0.35:
            bk *= 0.25
        I = EP[9] * bk
        R += I * 0.9; G += I * 0.95; Bc += I
    # low front fill card behind camera
    f = rectlight(azb, el, -50.0, 50.0, 6.0, 20.0, 4.0)
    if f > 0:
        I = EP[5] * f
        R += I; G += I; Bc += I
    return R, G, Bc

@njit(cache=True, fastmath=True)
def film_tint(FILMg, x, y, cosi, amp):
    n = FILMg.shape[0]
    fx = (x + 1.4) / 2.8 * (n - 1); fy = (y + 1.4) / 2.8 * (n - 1)
    fx = min(max(fx, 0.0), n - 1.001); fy = min(max(fy, 0.0), n - 1.001)
    i = int(fx); j = int(fy); tx = fx - i; ty = fy - j
    d = (FILMg[j, i] * (1 - tx) + FILMg[j, i + 1] * tx) * (1 - ty) + (FILMg[j + 1, i] * (1 - tx) + FILMg[j + 1, i + 1] * tx) * ty
    nf = 1.42
    s2 = (1 - cosi * cosi) / (nf * nf)
    ct = math.sqrt(max(1 - s2, 0.0))
    opd = 4 * math.pi * nf * d * ct
    r = 1 + amp * math.cos(opd / 640.0)
    g = 1 + amp * math.cos(opd / 545.0 + 0.3)
    b = 1 + amp * math.cos(opd / 455.0 + 0.6)
    l = 0.3 * r + 0.55 * g + 0.15 * b
    return r / l, g / l, b / l

@njit(cache=True, fastmath=True)
def shade_ray(Hf, M, GX, GY, FILMg, Hmax, Lg, dx, Bk, ox, oy, oz, rx, ry, rz, EP, maxdepth):
    """returns rgb, focus distance"""
    thr = 1.0; tg = 1.0; tb = 1.0
    R = 0.0; G = 0.0; Bc = 0.0
    focus = 1e4
    pathlen = 0.0
    mirror_chain = True
    for depth in range(maxdepth):
        t, kind = trace(Hf, M, Hmax, Lg, dx, Bk, ox, oy, oz, rx, ry, rz)
        if kind == 0:
            er, eg, eb = env(rx, ry, rz, EP)
            R += thr * er; G += tg * eg; Bc += tb * eb
            if mirror_chain:
                focus = 60.0
            break
        px = ox + rx * t; py = oy + ry * t; pz = oz + rz * t
        pathlen += t
        if kind == 2:
            # polished steel / chrome plate
            if depth == 0:
                focus = t
            pz = 0.0
            rpl = math.sqrt(px * px + py * py)
            if rpl > PLATE_R:
                # beyond the plate: dark velvet table, faintly lit
                tv = 0.0045 * math.exp(-(rpl - PLATE_R) / 3.0)
                R += thr * tv; G += tg * tv; Bc += tb * tv * 1.08
                break
            nx = 0.0; ny = 0.0; nz = 1.0
            if rpl > PLATE_R - 0.05:
                be = (rpl - (PLATE_R - 0.05)) / 0.05 * 1.2
                nx = px / rpl * math.sin(be); ny = py / rpl * math.sin(be); nz = math.cos(be)
            cosi = -(rx * nx + ry * ny + rz * nz)
            Fm = PLATE_F0 + (1 - PLATE_F0) * (1 - max(cosi, 0.0)) ** 5
            # faint haze
            R += thr * 0.0015; G += tg * 0.0016; Bc += tb * 0.0018
            thr *= Fm * 0.97; tg *= Fm * 0.985; tb *= Fm * 1.0
            d2 = 2 * (rx * nx + ry * ny + rz * nz)
            rx -= d2 * nx; ry -= d2 * ny; rz -= d2 * nz
            if rz < 1e-4:
                rz = 1e-4
            ox = px; oy = py; oz = 1e-5
        else:
            gx = bil(GX, px, py, Lg, dx); gy = bil(GY, px, py, Lg, dx)
            nl = math.sqrt(gx * gx + gy * gy + 1.0)
            nx = -gx / nl; ny = -gy / nl; nz = 1.0 / nl
            if mirror_chain:
                focus = pathlen
                if depth == 1 and EP[6] > 0:
                    # the city seen only in the mirror is inhabited: lit windows
                    gm = math.sqrt(gx * gx + gy * gy)
                    rr = math.sqrt(px * px + py * py)
                    if gm > 2.5 and rr < 0.36 and pz > 0.07:
                        hx = -gy / gm; hy = gx / gm
                        sc = px * hx + py * hy
                        face = int((math.atan2(gy, gx) + math.pi) / (2 * math.pi) * 12.0)
                        cu = sc / 0.0175; cv = pz / 0.026
                        col = math.floor(cu); row = math.floor(cv)
                        fu = cu - col; fv = cv - row
                        h1 = math.sin(col * 12.9898 + row * 78.233 + face * 37.719) * 43758.5453
                        h1 -= math.floor(h1)
                        h2 = math.sin(col * 39.346 + row * 11.135 + face * 83.155) * 24634.6345
                        h2 -= math.floor(h2)
                        if h1 < EP[7]:
                            wu = max(0.0, 1.0 - abs(fu - 0.5) / 0.30)
                            wv = max(0.0, 1.0 - abs(fv - 0.5) / 0.24)
                            wm = min(1.0, wu * 4.0) * min(1.0, wv * 4.0)
                            I = EP[6] * wm * (0.45 + 0.9 * h2) * min(1.0, gm / 6.0)
                            R += thr * I * 1.0; G += tg * I * (0.55 + 0.15 * h2); Bc += tb * I * (0.22 + 0.1 * h2)
            mirror_chain = False
            cosi = -(rx * nx + ry * ny + rz * nz)
            if cosi < 0:
                # back-facing due to interpolation: bend normal
                cosi = 0.02
            F0 = 0.062
            Fr = F0 + (1 - F0) * (1 - cosi) ** 5
            ir, ig, ib = film_tint(FILMg, px, py, cosi, 0.10)
            # tiny body colour (very dark brown-black)
            R += thr * 0.0010; G += tg * 0.0009; Bc += tb * 0.0008
            thr *= Fr * ir; tg *= Fr * ig; tb *= Fr * ib
            d2 = 2 * (rx * nx + ry * ny + rz * nz)
            rx -= d2 * nx; ry -= d2 * ny; rz -= d2 * nz
            ox = px + nx * 2.5e-3; oy = py + ny * 2.5e-3; oz = pz + nz * 2.5e-3 + 1e-4
        if thr + tg + tb < 0.002:
            break
        if depth == maxdepth - 1:
            er, eg, eb = env(rx, ry, rz, EP)
            R += thr * er; G += tg * eg; Bc += tb * eb
    return R, G, Bc, focus

@njit(cache=True, fastmath=True)
def render(Hf, M, GX, GY, FILMg, Hmax, Lg, dx, Bk, W, Hh, cam, EP, spp, seed, maxdepth):
    img = np.zeros((Hh, W, 3), dtype=np.float32)
    foc = np.zeros((Hh, W), dtype=np.float32)
    np.random.seed(seed)
    cx, cy, cz = cam[0], cam[1], cam[2]
    fx, fy, fz = cam[3], cam[4], cam[5]
    rxv, ryv, rzv = cam[6], cam[7], cam[8]
    ux, uy, uz = cam[9], cam[10], cam[11]
    tanv = cam[12]
    aspect = W / Hh
    for j in range(Hh):
        for i in range(W):
            ar = 0.0; ag = 0.0; ab = 0.0; af = 0.0
            for s in range(spp):
                if spp == 1:
                    jx = 0.5; jy = 0.5
                else:
                    jx = ((s % 2) + 0.25 + 0.5 * np.random.random()) / 2.0 if spp == 4 else np.random.random()
                    jy = ((s // 2) + 0.25 + 0.5 * np.random.random()) / 2.0 if spp == 4 else np.random.random()
                sx = (2 * (i + jx) / W - 1) * tanv * aspect
                sy = (1 - 2 * (j + jy) / Hh) * tanv
                dxr = fx + sx * rxv + sy * ux
                dyr = fy + sx * ryv + sy * uy
                dzr = fz + sx * rzv + sy * uz
                nl = math.sqrt(dxr * dxr + dyr * dyr + dzr * dzr)
                dxr /= nl; dyr /= nl; dzr /= nl
                r, g, b, f = shade_ray(Hf, M, GX, GY, FILMg, Hmax, Lg, dx, Bk, cx, cy, cz, dxr, dyr, dzr, EP, maxdepth)
                ar += r; ag += g; ab += b; af += f
            img[j, i, 0] = ar / spp; img[j, i, 1] = ag / spp; img[j, i, 2] = ab / spp
            foc[j, i] = af / spp
    return img, foc

@njit(cache=True, fastmath=True)
def refine(img, foc, mask, Hf, M, GX, GY, FILMg, Hmax, Lg, dx, Bk, cam, EP, extra, seed, maxdepth):
    Hh, W = mask.shape
    np.random.seed(seed)
    cx, cy, cz = cam[0], cam[1], cam[2]
    fx, fy, fz = cam[3], cam[4], cam[5]
    rxv, ryv, rzv = cam[6], cam[7], cam[8]
    ux, uy, uz = cam[9], cam[10], cam[11]
    tanv = cam[12]
    aspect = W / Hh
    for j in range(Hh):
        for i in range(W):
            if not mask[j, i]:
                continue
            ar = img[j, i, 0]; ag = img[j, i, 1]; ab = img[j, i, 2]; af = foc[j, i]
            for s in range(extra):
                jx = (((s + 1) % 2) + np.random.random()) / 2.0
                jy = (((s + 1) // 2 % 2) + np.random.random()) / 2.0
                sx = (2 * (i + jx) / W - 1) * tanv * aspect
                sy = (1 - 2 * (j + jy) / Hh) * tanv
                dxr = fx + sx * rxv + sy * ux
                dyr = fy + sx * ryv + sy * uy
                dzr = fz + sx * rzv + sy * uz
                nl = math.sqrt(dxr * dxr + dyr * dyr + dzr * dzr)
                dxr /= nl; dyr /= nl; dzr /= nl
                r, g, b, f = shade_ray(Hf, M, GX, GY, FILMg, Hmax, Lg, dx, Bk, cx, cy, cz, dxr, dyr, dzr, EP, maxdepth)
                ar += r; ag += g; ab += b; af += f
            n = extra + 1
            img[j, i, 0] = ar / n; img[j, i, 1] = ag / n; img[j, i, 2] = ab / n
            foc[j, i] = af / n

# ---------------------------------------------------------------- heightfield per frame
XX = None
def grids():
    global XX, YY, RR, AA
    if XX is None:
        g = np.linspace(-L, L, N)
        XX, YY = np.meshgrid(g, g)
        RR = np.hypot(XX, YY)
        AA = np.arctan2(YY, XX)
    return XX, YY, RR, AA

RIDGE_STATIC = None
def petal_ridge_field(bloom):
    """smooth raised ridge under each petal's spikes (static shape x radial reach)"""
    global RIDGE_STATIC
    X, Y, Rr, A = grids()
    if bloom <= 0:
        return 0.0
    if RIDGE_STATIC is None:
        out = np.zeros_like(Rr)
        for k in range(P):
            ang_axis = petal_axis(k) + TWIST * np.clip(Rr - PET_S0, 0, None) ** 1.3
            dang = np.mod(A - ang_axis + np.pi, 2 * np.pi) - np.pi
            v = dang * Rr
            f = (Rr - PET_S0) / (PET_S1 - PET_S0)
            w = 0.215 * np.sin(np.pi * np.clip(f, 0, 1) ** 0.85) ** 0.8 + 1e-4
            m = np.clip(1 - (v / (w * 1.12)) ** 2, 0, None) ** 0.6
            m *= sstep(PET_S0 - 0.12, PET_S0 + 0.02, Rr)
            out = np.maximum(out, m * (0.030 + 0.020 * np.sin(np.pi * np.clip(f, 0, 1))))
        RIDGE_STATIC = out
    reach = PET_S0 + (PET_S1 - PET_S0) * bloom
    return RIDGE_STATIC * (1 - sstep(reach - 0.06, reach + 0.04, Rr)) * bloom

def ripples(t):
    """capillary ring waves after the field is switched off"""
    X, Y, Rr, A = grids()
    out = np.zeros_like(Rr)
    tc = t - T_COLL - 0.08
    if tc <= 0:
        return out
    fade = (1 - sst(0.0, 1.05, tc)) ** 1.5
    if fade <= 0:
        return out
    srcs = [(0.0, 0.0, 0.010, 0.0)]
    for k in range(P):
        a = petal_axis(k) + 0.15
        srcs.append((0.78 * math.cos(a), 0.78 * math.sin(a), 0.0045, 0.06 * k / P))
    for (sx, sy, amp, dly) in srcs:
        tt = tc - dly
        if tt <= 0:
            continue
        d = np.hypot(X - sx, Y - sy)
        front = 0.95 * tt
        k = 2 * math.pi / 0.085
        env_ = np.exp(-((d - front * 0.75) / (0.25 + 0.4 * tt)) ** 2) * (d < front + 0.05)
        out += amp * fade * np.sin(k * d - 2 * math.pi * 3.6 * tt) * env_ / (1 + 2.5 * d)
    return out

def tower_state(t):
    n = len(TOWERS)
    hsv = np.zeros(n); spread = np.ones(n)
    for q in range(n):
        ton = TOWERS[q, 7]
        Hm = TOWERS[q, 5]
        rise = spring(t - ton, zeta=0.55, w=7.0)
        # collapse: slump fast, widen
        c = sst(T_COLL + 0.02 + 0.02 * q / n, T_COLL + 0.42, t)
        h = Hm * rise * (1 - c) ** 1.6
        hsv[q] = max(h, 0.0)
        spread[q] = (0.55 + 0.45 * min(rise, 1.0)) * (1 + 1.3 * c)
    return hsv, spread

def spike_amps(t):
    S = SPIKES
    n = len(S)
    amps = np.zeros(n)
    fon = field_on(t)
    for q in range(n):
        ton = S[q, 6]
        Hm = S[q, 3]
        a = spring(t - ton, zeta=0.42, w=11.0)
        # breathing while held
        a *= 1 + 0.035 * math.sin(2 * math.pi * 1.4 * t + 3 * S[q, 0] + 2 * S[q, 1])
        # collapse: damped oscillation down through a dimple
        tc = t - T_COLL - 0.03 * S[q, 8]
        if tc > 0:
            a *= math.exp(-6.5 * tc) * math.cos(2 * math.pi * 2.6 * tc)
        amps[q] = Hm * a
    return amps

def build_height(t):
    X, Y, Rr, A = grids()
    sa = struct_amount(t)
    bloom = min(max((t - 0.50) / 1.25, 0.0), 1.0)
    bloom = bloom * bloom * (3 - 2 * bloom) * (1 - sst(T_COLL, T_COLL + 0.55, t))
    # pool: flat-topped puddle, outline scalloped between petals as fluid is drawn in
    hp = 0.052 - 0.014 * sa
    scal = 0.5 - 0.5 * np.cos(P * (A - TH0 - TWIST * 0.35))
    Rp = 1.0 - 0.13 * bloom * (1 - scal) + 0.010 * np.sin(3 * A + 1.0)
    d = Rp - Rr
    pool = hp * np.tanh(np.clip(d, 0, None) / 0.050) ** 0.85
    for (r, a, R0) in SATS:
        dd = np.hypot(X - r * math.cos(a), Y - r * math.sin(a))
        cap = np.sqrt(np.clip(1 - (dd / R0) ** 2, 0, None)) * R0 * 0.55
        pool = np.maximum(pool, cap)
    Hf = pool + petal_ridge_field(bloom)
    # central mound under the city
    city = sst(1.85, 2.4, t) * (1 - sst(T_COLL, T_COLL + 0.5, t))
    if city > 0:
        Hf += city * 0.045 * np.exp(-(Rr / 0.34) ** 4)
    rip = ripples(t)
    inside = sstep(0.0, 0.03, Hf)
    Hf = Hf + rip * inside
    # subtle onset texture: Rosensweig hex dimples appear across the pool as field ramps
    on = sst(0.30, 0.65, t) * (1 - sst(0.75, 1.2, t))
    if on > 0:
        k = 2 * math.pi / 0.075
        Xw = X + 0.025 * np.sin(2.1 * Y + 0.7) + 0.015 * np.sin(3.7 * X - 1.0)
        Yw = Y + 0.025 * np.sin(1.9 * X + 2.1) + 0.015 * np.sin(3.3 * Y + 0.4)
        hexp = (np.cos(k * Xw) + np.cos(k * (0.5 * Xw + 0.866 * Yw)) + np.cos(k * (0.5 * Xw - 0.866 * Yw)))
        # onset front sweeps outward from the centre
        front = sstep(0.0, 0.25, (0.25 + (t - 0.30) * 2.2) - Rr)
        Hf += on * 0.009 * np.clip(hexp + 1.5, 0, None) ** 1.5 / 8.0 * inside * front
    Hf = Hf.astype(np.float64)
    add_spikes(Hf, SPIKES, spike_amps(t), L, DX, 1.65)
    hsv, spread = tower_state(t)
    add_towers(Hf, TOWERS, hsv, spread, L, DX)
    # roof spikes on towers: spike gardens on roofs, ledge spikes, antennas
    crown = []
    for q in range(len(TOWERS)):
        if hsv[q] < 0.02:
            continue
        cx, cy, a, b, rot, Hm, ntier, ton = TOWERS[q]
        ntier = int(ntier)
        cr, sr = math.cos(rot), math.sin(rot)
        sp = spread[q]
        grow = min(max((t - ton - 0.30) / 0.40, 0), 1)
        g = grow * (1 - sst(T_COLL, T_COLL + 0.18, t))
        if g <= 0:
            continue
        def put(u, v, R, Hh, lean=(0.0, 0.0)):
            x = cx + u * cr - v * sr; y = cy + u * sr + v * cr
            crown.append((x, y, R, Hh, lean[0], lean[1]))
        top_s = (1.0 - TIER_STEP * (ntier - 1)) * sp
        at, bt = a * top_s, b * top_s
        if Hm > 0.8:
            put(0, 0, 0.5 * min(at, bt), (0.04 + 0.08 * Hm) * g)
            for (su, sv) in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                put(su * at * 0.62, sv * bt * 0.62, 0.30 * min(at, bt), 0.035 * g, (0.10 * su, 0.10 * sv))
        else:
            m = 3 if min(at, bt) > 0.042 else 2
            for iu in range(m):
                for iv in range(m):
                    u = (iu - (m - 1) / 2) / ((m - 1) / 2) * at * 0.58
                    v = (iv - (m - 1) / 2) / ((m - 1) / 2) * bt * 0.58
                    put(u, v, 0.95 * min(at, bt) / m, (0.030 + 0.012 * ((iu + iv * 2 + q) % 3)) * g,
                        (0.05 * np.sign(u), 0.05 * np.sign(v)))
        # ledge spikes on setbacks
        for k in range(ntier - 1):
            s_out = (1.0 - TIER_STEP * k) * sp
            s_in = (1.0 - TIER_STEP * (k + 1)) * sp
            sm = 0.5 * (s_out + s_in) * 0.96
            for (su, sv) in ((1, 1), (-1, 1), (1, -1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1)):
                put(su * a * sm, sv * b * sm, 0.013 * sp, 0.022 * g, (0.08 * su, 0.08 * sv))
    if crown:
        C = np.zeros((len(crown), 9))
        C[:, :6] = np.array(crown)
        add_spikes(Hf, C, C[:, 3].copy(), L, DX, 1.8)
    Hf = np.maximum(Hf - 0.0015, 0.0)
    return Hf

# ---------------------------------------------------------------- camera
def make_cam(W, Hh, elev=28.0, dist=8.4, target=(0.0, 0.10, 0.42), vfov=28.0):
    e = math.radians(elev)
    tx, ty, tz = target
    c = np.array([tx, ty - dist * math.cos(e), tz + dist * math.sin(e)])
    f = np.array(target) - c; f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    tanv = math.tan(math.radians(vfov / 2))
    return np.array([*c, *f, *r, *u, tanv], dtype=np.float64), np.linalg.norm(np.array(target) - c)

EP_DEFAULT = np.array([0.30, 36.0, 12.0, 38.0, 32.0, 0.20], dtype=np.float64)
EP_V1 = 7.0
EP_BK = 1.0
WINDOW_I = 0.9

NSMOOTH = 1.6
FOCUS_PT = np.array([0.0, -0.30, 0.22])
APERTURE = 55.0

def window_state(t):
    lit = sst(2.35, 3.05, t) * (1 - sst(T_COLL - 0.05, T_COLL + 0.15, t))
    return 0.34 * lit

def render_frame(t, W=1080, Hh=1920, spp=1, extra=8, seed=1, maxdepth=4, EP=None):
    if EP is None:
        EP = np.concatenate([EP_DEFAULT, [WINDOW_I, window_state(t), EP_V1, EP_BK]])
    Hf = build_height(t)
    M = maxmip(Hf, B)
    Hmax = float(Hf.max()) + 1e-3
    GY, GX = np.gradient(Hf, DX)
    from scipy.ndimage import gaussian_filter
    GX = gaussian_filter(GX, NSMOOTH); GY = gaussian_filter(GY, NSMOOTH)
    cam, _ = make_cam(W, Hh)
    fd = float(np.linalg.norm(FOCUS_PT - cam[:3]))
    img, foc = render(Hf, M, GX, GY, FILM, Hmax, L, DX, B, W, Hh, cam, EP, spp, seed, maxdepth)
    if extra > 0:
        lum = np.log(1e-3 + img.mean(2))
        from scipy.ndimage import maximum_filter, minimum_filter
        c = maximum_filter(lum, 3) - minimum_filter(lum, 3)
        coc = APERTURE * W / 1080 * np.abs(1.0 / fd - 1.0 / np.maximum(foc, 1e-3)) * fd
        mask = (c > 0.30) & (coc < 3.0)
        refine(img, foc, mask, Hf, M, GX, GY, FILM, Hmax, L, DX, B, cam, EP, extra, seed + 1, maxdepth)
    return img, foc, fd, Hf

# ---------------------------------------------------------------- post: lens + film
def disc_kernel(r):
    r = max(r, 0.5)
    n = int(math.ceil(r)) + 1
    y, x = np.mgrid[-n:n + 1, -n:n + 1]
    d = np.hypot(x, y)
    k = np.clip(r + 0.5 - d, 0, 1)
    # slightly brighter rim like real bokeh
    k *= 1 + 0.25 * np.clip(d / max(r, 1), 0, 1) ** 4
    return k / k.sum()

def fft_blur(img, r):
    from scipy.signal import fftconvolve
    k = disc_kernel(r)
    if img.ndim == 2:
        return fftconvolve(img, k, mode="same")
    return np.stack([fftconvolve(img[..., c], k, mode="same") for c in range(img.shape[2])], -1)

def down(img, s):
    if s == 1:
        return img
    h, w = img.shape[:2]
    h2, w2 = h // s, w // s
    im = img[:h2 * s, :w2 * s]
    return im.reshape(h2, s, w2, s, *img.shape[2:]).mean((1, 3))

def up(img, s, shape):
    if s == 1:
        return img
    from scipy.ndimage import zoom
    z = [s, s] + [1] * (img.ndim - 2)
    out = zoom(img, z, order=1)
    h, w = shape
    out2 = np.zeros((h, w) + img.shape[2:], dtype=out.dtype)
    hh, ww = min(h, out.shape[0]), min(w, out.shape[1])
    out2[:hh, :ww] = out[:hh, :ww]
    if hh < h: out2[hh:] = out2[hh - 1:hh]
    if ww < w: out2[:, ww:] = out2[:, ww - 1:ww]
    return out2

def fft_blur4(img, r):
    """disc blur of an (h, w, c) float32 stack in one FFT pass"""
    import scipy.fft as sf
    k = disc_kernel(r).astype(np.float32)
    kh, kw = k.shape
    h, w, c = img.shape
    H2, W2 = sf.next_fast_len(h + kh - 1), sf.next_fast_len(w + kw - 1)
    K = sf.rfft2(k, s=(H2, W2))
    I = sf.rfft2(img, s=(H2, W2), axes=(0, 1))
    o = sf.irfft2(I * K[..., None], s=(H2, W2), axes=(0, 1))
    oy, ox = kh // 2, kw // 2
    return o[oy:oy + h, ox:ox + w].astype(np.float32)

def up_fast(img, s, shape):
    from PIL import Image
    if s == 1:
        return img
    h, w = shape
    out = np.empty((h, w, img.shape[2]), np.float32)
    for c in range(img.shape[2]):
        out[..., c] = np.asarray(Image.fromarray(np.ascontiguousarray(img[..., c]), mode="F").resize((w, h), Image.BILINEAR))
    return out

def dof(img, foc, fd, W, aperture_px=95.0):
    """layered depth of field with soft layer membership. coc (px) = A * (1/fd - 1/d) * fd"""
    img = img.astype(np.float32)
    d = np.maximum(foc, 1e-3)
    coc = (aperture_px * (1.0 / fd - 1.0 / d) * fd).astype(np.float32)   # + far, - near
    centers = [-44, -22, -11, -5.5, -2.4, 0, 2.4, 5.5, 11, 22, 40, 64]
    coc = np.clip(coc, centers[0], centers[-1])
    h, w = coc.shape
    out = np.zeros_like(img)
    acc_a = np.zeros((h, w), np.float32)
    n = len(centers)
    for li in range(n - 1, -1, -1):        # far to near
        c0 = centers[li]
        m = np.zeros((h, w), np.float32)
        if li > 0:
            cl = centers[li - 1]
            sel = (coc >= cl) & (coc <= c0)
            m[sel] = ((coc[sel] - cl) / (c0 - cl))
        if li < n - 1:
            cr = centers[li + 1]
            sel = (coc > c0) & (coc <= cr)
            m[sel] = ((cr - coc[sel]) / (cr - c0))
        if li == 0:
            m[coc <= c0] = 1.0
        if li == n - 1:
            m[coc >= c0] = 1.0
        if not m.any():
            continue
        r = abs(c0)
        prem = np.concatenate([img * m[..., None], m[..., None]], -1)
        if r < 0.8:
            bl = prem
        else:
            sc = 1 if r < 4 else (2 if r < 10 else (4 if r < 24 else 8))
            bl = up_fast(fft_blur4(down(prem, sc), r / sc), sc, (h, w))
        a = np.clip(bl[..., 3], 0, 1)
        out = bl[..., :3] + out * (1 - a[..., None])
        acc_a = a + acc_a * (1 - a)
    return out / np.maximum(acc_a, 1e-4)[..., None]

def finish(hdr, seed=0, exposure=1.0):
    from scipy.ndimage import gaussian_filter
    from PIL import Image
    h, w, _ = hdr.shape
    x = hdr.astype(np.float32) * exposure
    # glare / veiling bloom from highlights (computed at quarter res)
    hi = down(np.maximum(x - 1.0, 0), 4)
    bl = np.zeros_like(hi)
    for s_, a_ in ((1.2, 0.06), (5, 0.04), (16, 0.03)):
        bl += a_ * np.stack([gaussian_filter(hi[..., c], s_) for c in range(3)], -1)
    x = x + up(bl, 4, (h, w))
    # lateral chromatic aberration (tiny radial scale of R and B about the centre)
    from scipy.ndimage import affine_transform
    for c, k in ((0, 1.0006), (2, 0.9994)):
        x[..., c] = affine_transform(x[..., c], [1 / k, 1 / k], offset=[(h - 1) / 2 * (1 - 1 / k), (w - 1) / 2 * (1 - 1 / k)], order=1, mode="nearest")
    # vignette
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2 * 0.8
    x *= (1 - 0.9 * r2)[..., None]
    # filmic tonemap (ACES fit)
    a, b, c_, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    y = np.clip((x * (a * x + b)) / (x * (c_ * x + d) + e), 0, 1)
    # grain
    r = np.random.default_rng(seed)
    g = gaussian_filter(r.standard_normal((h, w), dtype=np.float32), 0.6)
    lum = y.mean(2, keepdims=True)
    y = y + g[..., None] * 0.015 * (0.3 + lum) * (1 - lum)
    y = np.clip(y, 0, 1)
    srgb = np.where(y <= 0.0031308, 12.92 * y, 1.055 * np.power(y, 1 / 2.4) - 0.055)
    return (np.clip(srgb, 0, 1) * 255 + 0.5).astype(np.uint8)

REFINE = 2
def full_frame(fi, W=1080, Hh=1920, extra=REFINE, aperture=None):
    aperture = APERTURE if aperture is None else aperture
    t = fi / FPS
    img, foc, fd, Hf = render_frame(t, W, Hh, extra=extra)
    lin = dof(img, foc, fd, W, aperture_px=aperture * W / 1080)
    return finish(lin, seed=fi), img, foc

if __name__ == "__main__":
    from PIL import Image
    mode = sys.argv[1]
    if mode == "still":
        fi = int(sys.argv[2]); scale = float(sys.argv[3]); out = sys.argv[4]
        W, Hh = int(1080 * scale), int(1920 * scale)
        t0 = time.time()
        rgb, img, foc = full_frame(fi, W, Hh, extra=REFINE)
        Image.fromarray(rgb).save(out)
        np.save(out.replace(".png", "_foc.npy"), foc)
        print("time", time.time() - t0)
    elif mode == "video":
        import subprocess
        out = sys.argv[2]
        f0 = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        f1 = int(sys.argv[4]) if len(sys.argv) > 4 else NFR
        sc = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0
        VW, VH = int(1080 * sc) // 2 * 2, int(1920 * sc) // 2 * 2
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}",
               "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "slow",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", out]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        T0 = time.time()
        for fi in range(f0, f1):
            t1 = time.time()
            rgb, _, _ = full_frame(fi, VW, VH, extra=REFINE if sc >= 1 else 0)
            p.stdin.write(rgb.tobytes())
            print(f"frame {fi} {time.time()-t1:.1f}s total {time.time()-T0:.0f}s", flush=True)
        p.stdin.close(); p.wait()
        print("done", time.time() - T0)
