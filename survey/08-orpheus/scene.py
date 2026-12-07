"""SDF scene for 08-orpheus: Orpheus climbing out of the underworld, Eurydice below.

Everything is analytic signed distance fields, ray-marched with numba to
luminance / depth / material buffers that are later dithered.
"""
import math
import numpy as np
from numba import njit, prange

# ---------------------------------------------------------------- layout of P
# One humanoid block = NB floats.  Joints (3 floats each):
J_PELVIS, J_CHEST, J_NECK, J_HEAD = 0, 1, 2, 3
J_LSH, J_LEL, J_LHA = 4, 5, 6
J_RSH, J_REL, J_RHA = 7, 8, 9
J_LHIP, J_LKNEE, J_LANK, J_LTOE = 10, 11, 12, 13
J_RHIP, J_RKNEE, J_RANK, J_RTOE = 14, 15, 16, 17
NJ = 18
OFF_HEADM = NJ * 3          # 9 floats head rotation (rows = fwd, up, left)
OFF_TORSOM = OFF_HEADM + 9  # 9 floats torso rotation
OFF_MISC = OFF_TORSOM + 9   # misc scalars
NB = OFF_MISC + 16
# misc: 0 time-phase(rad) 1 scale 2 kind(0 orpheus,1 eurydice) 3 cloak wave phase
#       4 bound radius 5..7 bound center

# lyre block
L_C = 0        # center (3)
L_M = 3        # rotation rows a(width) b(up) n(face normal)  (9)
LB = 12

# global block layout
G_ORPH = 0
G_EURY = NB
G_LYRE = 2 * NB
G_STAIR = 2 * NB + LB       # stair offset x,y ; R, H, W, T
G_HAIR = G_STAIR + 8        # count + 4*N  (head-local curl centers + radius)
MAXCURL = 80
G_LEAF = G_HAIR + 1 + 4 * MAXCURL   # count + 9*N  (leaf segment endpoints + normal)
MAXLEAF = 60
G_END = G_LEAF + 1 + 9 * MAXLEAF


@njit(inline='always', fastmath=True, cache=True)
def clamp(x, a, b):
    return a if x < a else (b if x > b else x)


@njit(inline='always', fastmath=True, cache=True)
def smin(a, b, k):
    h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


@njit(inline='always', fastmath=True, cache=True)
def smax(a, b, k):
    return -smin(-a, -b, k)


@njit(inline='always', fastmath=True, cache=True)
def rcone(px, py, pz, ax, ay, az, bx, by, bz, ra, rb):
    # capsule with linearly varying radius (cheap approximation)
    pax = px - ax; pay = py - ay; paz = pz - az
    bax = bx - ax; bay = by - ay; baz = bz - az
    bb = bax * bax + bay * bay + baz * baz + 1e-9
    h = clamp((pax * bax + pay * bay + paz * baz) / bb, 0.0, 1.0)
    dx = pax - bax * h; dy = pay - bay * h; dz = paz - baz * h
    return math.sqrt(dx * dx + dy * dy + dz * dz) - (ra + (rb - ra) * h)


@njit(inline='always', fastmath=True, cache=True)
def seg_h(px, py, pz, ax, ay, az, bx, by, bz):
    pax = px - ax; pay = py - ay; paz = pz - az
    bax = bx - ax; bay = by - ay; baz = bz - az
    bb = bax * bax + bay * bay + baz * baz + 1e-9
    return clamp((pax * bax + pay * bay + paz * baz) / bb, 0.0, 1.0)


@njit(inline='always', fastmath=True, cache=True)
def ellip(px, py, pz, rx, ry, rz):
    k0 = math.sqrt((px / rx) ** 2 + (py / ry) ** 2 + (pz / rz) ** 2)
    k1 = math.sqrt((px / (rx * rx)) ** 2 + (py / (ry * ry)) ** 2 + (pz / (rz * rz)) ** 2) + 1e-9
    return k0 * (k0 - 1.0) / k1


@njit(inline='always', fastmath=True, cache=True)
def sph(px, py, pz, r):
    return math.sqrt(px * px + py * py + pz * pz) - r


@njit(inline='always', fastmath=True, cache=True)
def jx(P, b, j):
    return P[b + 3 * j]


@njit(inline='always', fastmath=True, cache=True)
def jy(P, b, j):
    return P[b + 3 * j + 1]


@njit(inline='always', fastmath=True, cache=True)
def jz(P, b, j):
    return P[b + 3 * j + 2]


@njit(fastmath=True, cache=True)
def limb(P, b, px, py, pz, j0, j1, r0, r1):
    return rcone(px, py, pz, P[b + 3 * j0], P[b + 3 * j0 + 1], P[b + 3 * j0 + 2],
                 P[b + 3 * j1], P[b + 3 * j1 + 1], P[b + 3 * j1 + 2], r0, r1)


@njit(fastmath=True, cache=True)
def to_local(P, off, cx, cy, cz, px, py, pz):
    dx = px - cx; dy = py - cy; dz = pz - cz
    lx = P[off + 0] * dx + P[off + 1] * dy + P[off + 2] * dz
    ly = P[off + 3] * dx + P[off + 4] * dy + P[off + 5] * dz
    lz = P[off + 6] * dx + P[off + 7] * dy + P[off + 8] * dz
    return lx, ly, lz


# ------------------------------------------------------------------ the head
@njit(fastmath=True, cache=True)
def head_sdf(P, b, px, py, pz, female):
    # local: x forward (face), y up, z to the figure's left
    qx, qy, qz = to_local(P, b + OFF_HEADM, jx(P, b, J_HEAD), jy(P, b, J_HEAD), jz(P, b, J_HEAD), px, py, pz)
    hs = P[b + OFF_MISC + 1]
    qx /= hs; qy /= hs; qz /= hs
    az = abs(qz)
    # cranium + face mass
    d = ellip(qx + 0.012, qy - 0.028, qz, 0.098, 0.102, 0.08)
    jaw = ellip(qx - 0.028, qy + 0.037, qz, 0.07, 0.07, 0.055 if female < 0.5 else 0.05)
    d = smin(d, jaw, 0.035)
    # jaw angle and chin
    d = smin(d, rcone(qx, qy, az, 0.0, -0.045, 0.05, 0.07, -0.085, 0.012, 0.012, 0.012), 0.025)
    d = smin(d, sph(qx - 0.072, qy + 0.086, qz * 1.3, 0.021), 0.02)
    # cheekbones
    d = smin(d, sph(qx - 0.058, qy + 0.006, az - 0.042, 0.02), 0.02)
    # forehead plane flattening (classical profile)
    d = smax(d, qx - 0.096 - 0.8 * max(0.0, qy - 0.02) ** 2, 0.02)
    # brow ridge
    d = smin(d, rcone(qx, qy, az, 0.087, 0.03, 0.006, 0.072, 0.03, 0.05, 0.009, 0.006), 0.014)
    # nose: straight Greek nose continuing the brow
    d = smin(d, rcone(qx, qy, qz, 0.093, 0.022, 0.0, 0.111, -0.027, 0.0, 0.0065, 0.0115), 0.01)
    d = smin(d, sph(qx - 0.098, qy + 0.031, az - 0.01, 0.0075), 0.008)   # alae
    # eye sockets (almond) and lidded eyes
    sock = ellip(qx - 0.097, qy - 0.009, az - 0.033, 0.022, 0.013, 0.02)
    d = smax(d, -sock, 0.01)
    eye = ellip(qx - 0.074, qy - 0.009, az - 0.033, 0.016, 0.0105, 0.0155)
    lid = rcone(qx, qy, az, 0.086, -0.0005, 0.02, 0.087, -0.0005, 0.046, 0.0035, 0.0035)
    lid = smax(lid, -(qy + 0.0035), 0.002)
    eye = smin(eye, lid, 0.003)
    d = smin(d, eye, 0.003)
    # philtrum / mouth
    d = smin(d, ellip(qx - 0.092, qy + 0.047, qz, 0.011, 0.0068, 0.021), 0.006)
    d = smin(d, ellip(qx - 0.087, qy + 0.06, qz, 0.011, 0.0068, 0.018), 0.006)
    d = smax(d, -ellip(qx - 0.099, qy + 0.054, qz, 0.012, 0.0018, 0.019), 0.002)
    # ears
    d = smin(d, ellip(qx + 0.012, qy - 0.0, az - 0.077, 0.016, 0.027, 0.008), 0.006)
    return d * hs


@njit(fastmath=True, cache=True)
def hair_sdf(P, b, px, py, pz):
    qx, qy, qz = to_local(P, b + OFF_HEADM, jx(P, b, J_HEAD), jy(P, b, J_HEAD), jz(P, b, J_HEAD), px, py, pz)
    hs = P[b + OFF_MISC + 1]
    qx /= hs; qy /= hs; qz /= hs
    az = abs(qz)
    # cap: slightly larger than the cranium, bounded by the hairline
    cap = ellip(qx + 0.018, qy - 0.036, qz, 0.106, 0.104, 0.091)
    hl = (qy - 0.058) - 0.55 * (qx - 0.035)             # forehead hairline
    hl = max(hl, -(qx + 0.02))                           # but the back is all hair
    cap = smax(cap, -hl, 0.012)
    cap = smax(cap, -(qy + 0.05 - 0.5 * max(0.0, -qx - 0.03)), 0.015)   # nape line
    # sideburn region in front of the ear stays skin
    sb = max(qx - 0.06, max(-qx - 0.005, max(qy - 0.02, az - 0.09)))
    cap = smax(cap, -(-sb), 0.01) if False else cap
    # tight curl texture
    k = 105.0
    tex = math.sin(qx * k + 1.3 * math.sin(qy * 60.0)) * math.sin(qy * k + 1.1 * math.sin(qz * 70.0)) * math.sin(qz * k + 1.2 * math.sin(qx * 50.0))
    cap -= 0.006 * tex + 0.004
    # larger framing curls
    n = int(P[G_HAIR])
    d = cap
    for i in range(n):
        o = G_HAIR + 1 + 4 * i
        di = sph(qx - P[o], qy - P[o + 1], qz - P[o + 2], P[o + 3])
        d = smin(d, di, 0.008)
    return d * hs


@njit(fastmath=True, cache=True)
def wreath_sdf(P, b, px, py, pz):
    qx, qy, qz = to_local(P, b + OFF_HEADM, jx(P, b, J_HEAD), jy(P, b, J_HEAD), jz(P, b, J_HEAD), px, py, pz)
    hs = P[b + OFF_MISC + 1]
    qx /= hs; qy /= hs; qz /= hs
    bd = ellip(qx + 0.01, qy - 0.07, qz, 0.15, 0.06, 0.14)
    if bd > 0.02:
        return (bd + 0.01) * hs
    n = int(P[G_LEAF])
    d = 1e9
    for i in range(n):
        o = G_LEAF + 1 + 9 * i
        ax = P[o]; ay = P[o + 1]; az_ = P[o + 2]
        bx = P[o + 3] - ax; by = P[o + 4] - ay; bz = P[o + 5] - az_
        nx = P[o + 6]; ny = P[o + 7]; nz = P[o + 8]
        dx = qx - ax; dy = qy - ay; dz = qz - az_
        L2 = bx * bx + by * by + bz * bz
        h = (dx * bx + dy * by + dz * bz) / L2
        hc = clamp(h, 0.0, 1.0)
        ex = dx - bx * hc; ey = dy - by * hc; ez = dz - bz * hc
        dn = ex * nx + ey * ny + ez * nz
        ew = math.sqrt(max(ex * ex + ey * ey + ez * ez - dn * dn, 0.0))
        wid = 0.0075 * math.sin(3.14159 * hc) + 0.0005
        dl = math.sqrt(max(ew - wid, 0.0) ** 2 + dn * dn) - 0.0018
        d = min(d, dl)
    return d * hs


# ------------------------------------------------------------------ the body
@njit(fastmath=True, cache=True)
def torso_sdf(P, b, px, py, pz, female):
    # torso local frame centred on chest joint: x fwd, y up, z left
    cx = jx(P, b, J_CHEST); cy = jy(P, b, J_CHEST); cz = jz(P, b, J_CHEST)
    qx, qy, qz = to_local(P, b + OFF_TORSOM, cx, cy, cz, px, py, pz)
    az = abs(qz)
    if female < 0.5:
        d = ellip(qx + 0.01, qy - 0.01, qz, 0.105, 0.15, 0.165)                # rib cage
        d = smin(d, ellip(qx - 0.035, qy - 0.03, az - 0.075, 0.06, 0.07, 0.085), 0.04)  # pectorals
        d = smin(d, ellip(qx - 0.0, qy + 0.17, qz, 0.09, 0.13, 0.135), 0.07)  # abdomen
        d = smin(d, ellip(qx + 0.01, qy + 0.07, az - 0.1, 0.07, 0.12, 0.06), 0.05)  # obliques
        d = smin(d, ellip(qx + 0.04, qy - 0.1, az - 0.08, 0.05, 0.06, 0.08), 0.05)  # trapezius
        # abdominal grooves (very subtle)
        d += 0.0035 * math.sin(qy * 55.0) * clamp(1.0 - abs(qy + 0.17) * 8.0, 0.0, 1.0) * clamp(1.0 - az * 12.0, 0.0, 1.0)
        # linea alba
        d += 0.004 * clamp(1.0 - az * 50.0, 0.0, 1.0) * clamp(1.0 - abs(qy + 0.12) * 6.0, 0.0, 1.0)
    else:
        d = ellip(qx + 0.01, qy - 0.0, qz, 0.09, 0.14, 0.135)
        d = smin(d, sph(qx - 0.055, qy + 0.035, az - 0.06, 0.055), 0.04)          # breasts
        d = smin(d, ellip(qx - 0.0, qy + 0.17, qz, 0.08, 0.12, 0.11), 0.07)
        d = smin(d, ellip(qx + 0.03, qy - 0.1, az - 0.07, 0.045, 0.055, 0.07), 0.05)
    # pelvis (in the same frame, lower)
    pel = ellip(qx + 0.01, qy + 0.33, qz, 0.11, 0.12, 0.165 if female < 0.5 else 0.175)
    d = smin(d, pel, 0.08)
    # shoulders / deltoids (world joints)
    shr = 0.05 if female < 0.5 else 0.036
    d = smin(d, sph(px - jx(P, b, J_LSH), py - jy(P, b, J_LSH) + 0.01, pz - jz(P, b, J_LSH), shr), 0.06)
    d = smin(d, sph(px - jx(P, b, J_RSH), py - jy(P, b, J_RSH) + 0.01, pz - jz(P, b, J_RSH), shr), 0.06)
    # neck
    d = smin(d, limb(P, b, px, py, pz, J_NECK, J_HEAD, 0.052 if female < 0.5 else 0.043, 0.045), 0.035)
    return d


@njit(fastmath=True, cache=True)
def arms_sdf(P, b, px, py, pz, female):
    s = 0.86 if female > 0.5 else 1.0
    d = 1e9
    for side in range(2):
        sj = J_LSH if side == 0 else J_RSH
        ej = J_LEL if side == 0 else J_REL
        wj = J_LHA if side == 0 else J_RHA
        sx = jx(P, b, sj); sy = jy(P, b, sj); sz = jz(P, b, sj)
        ex = jx(P, b, ej); ey = jy(P, b, ej); ez = jz(P, b, ej)
        wx = jx(P, b, wj); wy = jy(P, b, wj); wz = jz(P, b, wj)
        # upper arm: deltoid taper into biceps/triceps belly
        ua = rcone(px, py, pz, sx, sy, sz, ex, ey, ez, 0.047 * s, 0.034 * s)
        mx = sx * 0.45 + ex * 0.55; my = sy * 0.45 + ey * 0.55; mz = sz * 0.45 + ez * 0.55
        ua = smin(ua, ellip(px - mx, py - my, pz - mz, 0.043 * s, 0.043 * s, 0.043 * s), 0.03)
        # forearm: muscular near the elbow, slim wrist
        fx = ex * 0.7 + wx * 0.3; fy = ey * 0.7 + wy * 0.3; fz = ez * 0.7 + wz * 0.3
        fa = rcone(px, py, pz, ex, ey, ez, fx, fy, fz, 0.034 * s, 0.037 * s)
        fa = smin(fa, rcone(px, py, pz, fx, fy, fz, wx, wy, wz, 0.037 * s, 0.022 * s), 0.03)
        d = min(d, smin(ua, fa, 0.02))
    # hands: flattened lumps beyond the wrist
    for side in range(2):
        e = J_LEL if side == 0 else J_REL
        w = J_LHA if side == 0 else J_RHA
        ex = jx(P, b, e); ey = jy(P, b, e); ez = jz(P, b, e)
        wx = jx(P, b, w); wy = jy(P, b, w); wz = jz(P, b, w)
        dx = wx - ex; dy = wy - ey; dz = wz - ez
        l = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-9
        dx /= l; dy /= l; dz /= l
        hx = wx + dx * 0.075 * s; hy = wy + dy * 0.075 * s; hz = wz + dz * 0.075 * s
        hd = rcone(px, py, pz, wx, wy, wz, hx, hy, hz, 0.027 * s, 0.02 * s)
        d = smin(d, hd, 0.015)
    return d


@njit(fastmath=True, cache=True)
def legs_sdf(P, b, px, py, pz, female):
    s = 0.9 if female > 0.5 else 1.0
    d = 1e9
    for side in range(2):
        hp = J_LHIP if side == 0 else J_RHIP
        kn = J_LKNEE if side == 0 else J_RKNEE
        an = J_LANK if side == 0 else J_RANK
        to = J_LTOE if side == 0 else J_RTOE
        th = limb(P, b, px, py, pz, hp, kn, 0.085 * s, 0.05 * s)
        # calf muscle bulge: two cones
        kx = jx(P, b, kn); ky = jy(P, b, kn); kz = jz(P, b, kn)
        ax = jx(P, b, an); ay = jy(P, b, an); az = jz(P, b, an)
        mx = kx * 0.62 + ax * 0.38; my = ky * 0.62 + ay * 0.38; mz = kz * 0.62 + az * 0.38
        sh = rcone(px, py, pz, kx, ky, kz, mx, my, mz, 0.048 * s, 0.05 * s)
        sh = smin(sh, rcone(px, py, pz, mx, my, mz, ax, ay, az, 0.05 * s, 0.03 * s), 0.04)
        leg = smin(th, sh, 0.03)
        # kneecap
        leg = smin(leg, sph(px - kx - 0.035, py - ky, pz - kz, 0.03 * s), 0.02)
        # foot
        tx = jx(P, b, to); ty = jy(P, b, to); tz = jz(P, b, to)
        ft = rcone(px, py, pz, ax - 0.03, ay - 0.035, az, tx, ty, tz, 0.035 * s, 0.022 * s)
        ft = smax(ft, -(py - min(ay, ty) + 0.045), 0.01)  # flat sole-ish
        leg = smin(leg, ft, 0.03)
        d = min(d, leg)
    return d


@njit(fastmath=True, cache=True)
def skirt_sdf(P, b, px, py, pz, female, tphase):
    # cloth wrapped from waist down: inflated thighs/pelvis with large blend + folds
    s = 0.9 if female > 0.5 else 1.0
    infl = 0.022 if female < 0.5 else 0.015
    lhx = jx(P, b, J_LHIP); lhy = jy(P, b, J_LHIP); lhz = jz(P, b, J_LHIP)
    rhx = jx(P, b, J_RHIP); rhy = jy(P, b, J_RHIP); rhz = jz(P, b, J_RHIP)
    lkx = jx(P, b, J_LKNEE); lky = jy(P, b, J_LKNEE); lkz = jz(P, b, J_LKNEE)
    rkx = jx(P, b, J_RKNEE); rky = jy(P, b, J_RKNEE); rkz = jz(P, b, J_RKNEE)
    d1 = rcone(px, py, pz, lhx, lhy + 0.05, lhz, lkx, lky, lkz, 0.11 * s + infl, 0.06 * s + infl)
    d2 = rcone(px, py, pz, rhx, rhy + 0.05, rhz, rkx, rky, rkz, 0.11 * s + infl, 0.06 * s + infl)
    kk = 0.2 if female < 0.5 else 0.16
    d = smin(d1, d2, kk)
    if female > 0.5:
        # long peplos: a flared bell around the body axis, pushed out by the knees
        lax = jx(P, b, J_LANK); lay = jy(P, b, J_LANK); laz = jz(P, b, J_LANK)
        rax = jx(P, b, J_RANK); ray = jy(P, b, J_RANK); raz = jz(P, b, J_RANK)
        pvx0 = jx(P, b, J_PELVIS); pvy0 = jy(P, b, J_PELVIS); pvz0 = jz(P, b, J_PELVIS)
        hem_y = min(lay, ray) - 0.06
        h = clamp((pvy0 - py) / max(pvy0 - hem_y, 0.3), 0.0, 1.0)
        # axis drifts toward the mean of the feet as it descends
        axx = pvx0 + ((lax + rax) * 0.5 - pvx0) * h * 0.8
        axz = pvz0 + ((laz + raz) * 0.5 - pvz0) * h * 0.8
        hh = clamp((pvy0 + 0.12 - py) / max(pvy0 + 0.12 - hem_y, 0.3), 0.0, 1.0)
        rx = 0.085 + 0.17 * math.sqrt(hh) - 0.02 * hh; rz = 0.1 + 0.17 * math.sqrt(hh) - 0.03 * hh
        dx = (px - axx) / rx; dz = (pz - axz) / rz
        bell = (math.sqrt(dx * dx + dz * dz) - 1.0) * min(rx, rz)
        bell = smax(bell, py - pvy0 - 0.12, 0.04)
        d3 = rcone(px, py, pz, lkx, lky, lkz, lax, lay, laz, 0.06 + infl, 0.07)
        d4 = rcone(px, py, pz, rkx, rky, rkz, rax, ray, raz, 0.06 + infl, 0.07)
        d = smin(bell, smin(d, min(d3, d4), 0.05), 0.07)
        # fabric hanging straight down from each knee to the hem
        for side in range(2):
            kx_ = lkx if side == 0 else rkx
            ky_ = lky if side == 0 else rky
            kz_ = lkz if side == 0 else rkz
            cur = rcone(px, py, pz, kx_ - 0.02, ky_, kz_, kx_ - 0.07, hem_y + 0.02, kz_, 0.075, 0.12)
            cur = max(cur, py - ky_)
            d = smin(d, cur, 0.05)
    pvx = jx(P, b, J_PELVIS); pvy = jy(P, b, J_PELVIS); pvz = jz(P, b, J_PELVIS)
    if female < 0.5:
        d = smin(d, ellip(px - pvx, py - pvy - 0.06, pz - pvz, 0.14 + infl, 0.15, 0.19 + infl), 0.06)
    else:
        d = smin(d, ellip(px - pvx, py - pvy - 0.03, pz - pvz, 0.11, 0.14, 0.15), 0.06)
    # folds: angle around body axis + downward
    ang = math.atan2(pz - pvz, px - pvx)
    h = pvy + 0.12 - py
    amp = 0.012 * clamp(h * 3.0, 0.0, 1.0)
    fold = math.sin(ang * 11.0 + h * 4.0 + 0.6 * math.sin(tphase + h * 3.0)) + 0.5 * math.sin(ang * 23.0 - h * 7.0)
    d += amp * fold
    # tension folds radiating from the knees
    for side in range(2 if female < 0.5 else 0):
        kx = lkx if side == 0 else rkx
        ky = lky if side == 0 else rky
        kz = lkz if side == 0 else rkz
        ddx = px - kx; ddy = py - ky; ddz = pz - kz
        r = math.sqrt(ddx * ddx + ddy * ddy + ddz * ddz)
        a2 = math.atan2(ddy, ddz)
        d += 0.007 * math.sin(a2 * 7.0 + r * 10.0) * clamp(1.0 - r * 3.0, 0.0, 1.0)
    # waist top cut and hem
    top = py - (pvy + 0.16)
    if female < 0.5:
        hemy = min(lky, rky) + 0.02 + 0.03 * math.sin(ang * 3.0 + 1.0) + 0.012 * math.sin(ang * 9.0 + tphase)
        hem = hemy - py
    else:
        hemy = min(jy(P, b, J_LANK), jy(P, b, J_RANK)) - 0.04 + 0.015 * math.sin(ang * 7.0 + tphase)
        hem = hemy - py
        top = -1.0
    d = max(d, top)
    d = smax(d, hem, 0.01)
    return d


@njit(fastmath=True, cache=True)
def sheet_sdf(px, py, pz, ox, oy, oz, ux, uy, uz, vx, vy, vz, nx, ny, nz,
              L, w0, w1, thick, tph, amp, kw, pleat, curl):
    dx = px - ox; dy = py - oy; dz = pz - oz
    u = dx * ux + dy * uy + dz * uz
    v = dx * vx + dy * vy + dz * vz
    w = dx * nx + dy * ny + dz * nz
    uu = clamp(u, 0.0, L)
    t = uu / L
    wid = w0 + (w1 - w0) * t
    # displacement field: travelling wave (flutter) + pleats + curl
    disp = amp * t * t * math.sin(kw * uu - tph + 2.2 * v) \
        + pleat * (0.4 + t) * math.sin(v * 22.0 + uu * 1.5 + 0.7 * math.sin(tph * 0.5 + uu * 3.0)) \
        + curl * t * t
    ds = (abs(w - disp) - thick) * 0.55
    # edge distance
    eu = max(-u, u - L)
    ev = abs(v) - wid * 0.5 + 0.03 * math.sin(uu * 9.0 + tph) * t
    e = max(eu, ev)
    if e > 0.0:
        return math.sqrt(max(ds, 0.0) ** 2 + e * e) if ds > 0.0 else e
    return ds


@njit(fastmath=True, cache=True)
def human(P, b, px, py, pz):
    """returns distance, material (1 skin, 2 cloth, 3 hair)"""
    female = P[b + OFF_MISC + 2]
    tph = P[b + OFF_MISC + 0]
    # bound
    bcx = P[b + OFF_MISC + 5]; bcy = P[b + OFF_MISC + 6]; bcz = P[b + OFF_MISC + 7]
    bd = sph(px - bcx, py - bcy, pz - bcz, P[b + OFF_MISC + 4])
    if bd > 0.15:
        return bd, 0
    mat = 1
    d = torso_sdf(P, b, px, py, pz, female)
    d = smin(d, arms_sdf(P, b, px, py, pz, female), 0.025)
    d = smin(d, legs_sdf(P, b, px, py, pz, female), 0.04)
    dh = head_sdf(P, b, px, py, pz, female)
    d = smin(d, dh, 0.02)
    # garments
    cl = skirt_sdf(P, b, px, py, pz, female, tph)
    cx = jx(P, b, J_CHEST); cy = jy(P, b, J_CHEST); cz = jz(P, b, J_CHEST)
    if female < 0.5:
        # himation band over left shoulder across the chest to the right hip
        qx, qy, qz = to_local(P, b + OFF_TORSOM, cx, cy, cz, px, py, pz)
        tor = torso_sdf(P, b, px, py, pz, female) - 0.022
        # band plane: runs from left shoulder (z+ , y+) to right hip (z-, y-)
        bn = 0.7071 * (qy) - 0.7071 * (qz) + 0.03
        band = max(tor, abs(bn) - 0.085)
        band += 0.0035 * math.sin((qy + qz) * 48.0 + 2.0 * math.sin(qx * 30.0 + qy * 12.0))
        band = smax(band, qy - 0.2, 0.02)
        cl = smin(cl, band, 0.02)
        # cloak hanging from the back of the shoulders, fluttering down/back
        lsx = jx(P, b, J_LSH); lsy = jy(P, b, J_LSH); lsz = jz(P, b, J_LSH)
        rsx = jx(P, b, J_RSH); rsy = jy(P, b, J_RSH); rsz = jz(P, b, J_RSH)
        ox = (lsx + rsx) * 0.5 - 0.11; oy = (lsy + rsy) * 0.5 + 0.03; oz = (lsz + rsz) * 0.5
        sheet = sheet_sdf(px, py, pz, ox, oy, oz,
                          -0.42, -0.907, 0.0,      # u: down and back
                          0.0, 0.0, 1.0,           # v: across
                          -0.907, 0.42, 0.0,       # n
                          1.0, 0.4, 0.8, 0.012, P[b + OFF_MISC + 3], 0.12, 5.5, 0.024, 0.08)
        cl = min(cl, sheet)
    else:
        # peplos: whole torso clothed, overfold below bust
        qx, qy, qz = to_local(P, b + OFF_TORSOM, cx, cy, cz, px, py, pz)
        tor = torso_sdf(P, b, px, py, pz, female) - 0.018
        tor += 0.005 * math.sin(math.atan2(qz, qx) * 14.0 + qy * 10.0)
        tor = smax(tor, qy - 0.11, 0.02)
        girdle = max(tor - 0.008, abs(qy + 0.085) - 0.012)
        cl = smin(cl, min(tor, girdle), 0.01)
        # veil: from crown of head down the back
        hx = jx(P, b, J_HEAD); hy = jy(P, b, J_HEAD); hz = jz(P, b, J_HEAD)
        hood = ellip(px - hx + 0.012, py - hy - 0.03, pz - hz, 0.118, 0.12, 0.105)
        hq = to_local(P, b + OFF_HEADM, hx, hy, hz, px, py, pz)
        hood = max(hood, hq[0] - 0.035 + 0.25 * max(0.0, -hq[1]))
        hood = max(hood, -ellip(px - hx + 0.012, py - hy - 0.03, pz - hz, 0.105, 0.108, 0.093))
        tm = b + OFF_TORSOM
        fx_ = P[tm]; fy_ = P[tm + 1]; fz_ = P[tm + 2]
        ux_ = P[tm + 3]; uy_ = P[tm + 4]; uz_ = P[tm + 5]
        vx_ = P[tm + 6]; vy_ = P[tm + 7]; vz_ = P[tm + 8]
        sux = -0.4 * fx_ - 0.92 * ux_; suy = -0.4 * fy_ - 0.92 * uy_; suz = -0.4 * fz_ - 0.92 * uz_
        sl = math.sqrt(sux * sux + suy * suy + suz * suz)
        sux /= sl; suy /= sl; suz /= sl
        snx = suy * vz_ - suz * vy_; sny = suz * vx_ - sux * vz_; snz = sux * vy_ - suy * vx_
        sheet = sheet_sdf(px, py, pz, hx - 0.075 * fx_, hy + 0.05, hz - 0.075 * fz_,
                          sux, suy, suz, vx_, vy_, vz_, snx, sny, snz,
                          0.95, 0.24, 0.46, 0.01, P[b + OFF_MISC + 3] + 1.0, 0.07, 5.0, 0.008, -0.08)
        cl = min(cl, smin(hood, sheet, 0.04))
    if cl < d:
        mat = 2
    d = min(d, cl)
    if female < 0.5:
        hr = hair_sdf(P, b, px, py, pz)
        wr = wreath_sdf(P, b, px, py, pz)
        hr = min(hr, wr)
        if hr < d:
            mat = 3
        d = min(d, hr)
    return d, mat


# ------------------------------------------------------------------ the lyre
@njit(fastmath=True, cache=True)
def lyre_sdf(P, px, py, pz):
    o = G_LYRE
    cx = P[o]; cy = P[o + 1]; cz = P[o + 2]
    bd = sph(px - cx, py - cy - 0.2, pz - cz, 0.42)
    if bd > 0.1:
        return bd
    dx = px - cx; dy = py - cy; dz = pz - cz
    a = P[o + 3] * dx + P[o + 4] * dy + P[o + 5] * dz
    bb = P[o + 6] * dx + P[o + 7] * dy + P[o + 8] * dz
    n = P[o + 9] * dx + P[o + 10] * dy + P[o + 11] * dz
    aa = abs(a)
    # sound box: rounded, slightly convex back
    qx = aa - 0.13; qy = abs(bb - 0.0) - 0.075; qz = abs(n + 0.005) - 0.028
    box = math.sqrt(max(qx, 0.0) ** 2 + max(qy, 0.0) ** 2 + max(qz, 0.0) ** 2) + min(max(qx, max(qy, qz)), 0.0) - 0.018
    box = smin(box, ellip(a, bb + 0.02, n + 0.03, 0.15, 0.08, 0.035), 0.02)
    # horns (arms): curve outward then in
    h1 = rcone(aa, bb, n * 1.6, 0.115, 0.05, 0.0, 0.18, 0.19, 0.0, 0.038, 0.027)
    h2 = rcone(aa, bb, n * 1.6, 0.18, 0.19, 0.0, 0.155, 0.34, 0.0, 0.027, 0.02)
    h3 = rcone(aa, bb, n * 1.6, 0.155, 0.34, 0.0, 0.175, 0.42, 0.0, 0.02, 0.024)
    horn = smin(smin(h1, h2, 0.03), h3, 0.02)
    d = smin(box, horn, 0.03)
    # yoke / crossbar with knobs
    d = min(d, rcone(a, bb, n, -0.17, 0.385, 0.0, 0.17, 0.385, 0.0, 0.013, 0.013))
    d = smin(d, sph(aa - 0.19, bb - 0.385, n, 0.022), 0.01)
    # bridge
    d = min(d, rcone(a, bb, n, -0.075, 0.07, 0.03, 0.075, 0.07, 0.03, 0.008, 0.008))
    # carved rosette ornament on box face
    d += 0.003 * math.sin(a * 80.0) * clamp(1.0 - abs(bb) * 20.0, 0.0, 1.0)
    return d


# ------------------------------------------------------------------ stairs
@njit(fastmath=True, cache=True)
def box2(px, py, hx, hy):
    qx = abs(px) - hx; qy = abs(py) - hy
    return math.sqrt(max(qx, 0.0) ** 2 + max(qy, 0.0) ** 2) + min(max(qx, qy), 0.0)


@njit(fastmath=True, cache=True)
def stair_sdf(P, px, py, pz):
    o = G_STAIR
    x = px + P[o]; y = py + P[o + 1]
    R = P[o + 2]; H = P[o + 3]; W = P[o + 4]; T = P[o + 5]
    j0 = int(math.floor(x / R + 0.5))
    j1 = int(math.floor(y / H + 0.5))
    lo = min(j0, j1) - 1
    hi = max(j0, j1) + 1
    d = 1e9
    for j in range(lo, hi + 1):
        cx = j * R; cy = j * H - 2.0
        bx = box2(x - cx, y - cy, R * 0.5 + 0.002, 2.0)
        # chipped / worn nosing via hash
        hsh = math.sin((j % 4) * 12.9898 + 0.37) * 43758.5453
        hsh = hsh - math.floor(hsh)
        # chipped nosing: only near the front top edge of each tread
        ex = (x - cx) - R * 0.5; ey = y - j * H
        edge = clamp(1.0 - math.sqrt(ex * ex + ey * ey) * 18.0, 0.0, 1.0)
        bx = bx + 0.02 * hsh * edge * (0.5 + 0.5 * math.sin(pz * 9.0 + hsh * 20.0))
        d = min(d, bx)
    d += 0.004
    # underside slope
    c = math.cos(math.atan(H / R))
    under = ((H / R) * x - T - y) * c
    d = max(d, under)
    # width
    dz = abs(pz - P[o + 6]) - W * 0.5
    d = max(d, dz)
    # small surface wear
    d += 0.0015 * math.sin(x * 23.0 + pz * 17.0 + 2.0 * math.sin(y * 9.0 + pz * 5.0)) * math.sin(pz * 31.0 - y * 13.0 + 3.0 * math.sin(x * 7.0))
    return d


@njit(fastmath=True, cache=True)
def posts_sdf(P, px, py, pz):
    # stone posts on the near edge every 4 steps (broken stumps), and far edge torches
    o = G_STAIR
    x = px + P[o]; y = py + P[o + 1]
    R = P[o + 2]; H = P[o + 3]; W = P[o + 4]
    per = 4.0 * R
    k = math.floor(x / per + 0.5)
    lx = x - k * per
    by = k * 4.0 * H
    zc = P[o + 6] + W * 0.5 - 0.16
    hsh = math.sin(k * 7.31 + 1.7) * 43758.5453
    hsh = hsh - math.floor(hsh)
    hgt = 0.25 + 0.5 * hsh * hsh
    ly = y - by
    # fluted column drum
    rr = math.sqrt(lx * lx + (pz - zc) ** 2)
    ang = math.atan2(pz - zc, lx)
    col = rr - 0.11 - 0.006 * math.cos(ang * 16.0)
    col = max(col, ly - hgt + 0.08 * math.sin(ang * 3.0 + hsh * 6.0) * 0.5 - 0.03 * math.sin(ang * 7.0))
    col = max(col, -ly)
    # base plinth
    pl = max(max(abs(lx) - 0.15, abs(pz - zc) - 0.15), max(-ly, ly - 0.08)) - 0.01
    return min(col, pl)


@njit(fastmath=True, cache=True)
def far_sdf(P, px, py, pz):
    # a second, distant parallel stair deep in the dark (same R,H so it loops)
    o = G_STAIR
    x = px + P[o] + 1.7; y = py + P[o + 1] - 2.2
    R = P[o + 2]; H = P[o + 3]
    zc = -13.0
    j0 = int(math.floor(x / R + 0.5))
    d = 1e9
    for j in range(j0 - 1, j0 + 2):
        bx = box2(x - j * R, y - (j * H - 2.0), R * 0.5, 2.0)
        d = min(d, bx)
    c = math.cos(math.atan(H / R))
    d = max(d, ((H / R) * x - 0.5 - y) * c)
    d = max(d, abs(pz - zc) - 2.0)
    return d


@njit(fastmath=True, cache=True)
def scene(P, px, py, pz):
    d, m = human(P, G_ORPH, px, py, pz)
    mat = m  # 1..3 orpheus
    d2, m2 = human(P, G_EURY, px, py, pz)
    if d2 < d:
        d = d2
        mat = 10 + m2
    d3 = lyre_sdf(P, px, py, pz)
    if d3 < d:
        d = d3
        mat = 5
    d4 = stair_sdf(P, px, py, pz)
    if d4 < d:
        d = d4
        mat = 6
    d6 = far_sdf(P, px, py, pz)
    if d6 < d:
        d = d6
        mat = 8
    return d, mat


@njit(fastmath=True, cache=True)
def scene_d(P, px, py, pz):
    d, m = scene(P, px, py, pz)
    return d


@njit(fastmath=True, cache=True)
def calc_normal(P, px, py, pz, e):
    a = scene_d(P, px + e, py - e, pz - e)
    b = scene_d(P, px - e, py - e, pz + e)
    c = scene_d(P, px - e, py + e, pz - e)
    dd = scene_d(P, px + e, py + e, pz + e)
    nx = a - b - c + dd
    ny = -a - b + c + dd
    nz = -a + b - c + dd
    l = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


@njit(fastmath=True, cache=True)
def calc_ao(P, px, py, pz, nx, ny, nz):
    occ = 0.0
    sca = 1.0
    for i in range(5):
        h = 0.012 + 0.05 * i
        d = scene_d(P, px + nx * h, py + ny * h, pz + nz * h)
        occ += (h - d) * sca
        sca *= 0.75
    return clamp(1.0 - 2.2 * occ, 0.0, 1.0)


@njit(fastmath=True, cache=True)
def soft_shadow(P, px, py, pz, lx, ly, lz, k):
    res = 1.0
    t = 0.02
    for i in range(40):
        h = scene_d(P, px + lx * t, py + ly * t, pz + lz * t)
        res = min(res, k * h / t)
        t += clamp(h, 0.01, 0.25)
        if res < 0.02 or t > 4.0:
            break
    return clamp(res, 0.0, 1.0)


@njit(parallel=True, fastmath=True, cache=True)
def render(P, cam, W, H, lum, dep, mat, aux):
    # cam: pos(3) fwd(3) right(3) up(3) tanhalf(1)
    cpx = cam[0]; cpy = cam[1]; cpz = cam[2]
    th = cam[12]
    aspect = W / H
    # lights
    l1x, l1y, l1z = 0.78, 0.62, -0.05     # key light from the exit, upper right, toward camera
    ll = math.sqrt(l1x * l1x + l1y * l1y + l1z * l1z)
    l1x /= ll; l1y /= ll; l1z /= ll
    l2x, l2y, l2z = -0.75, 0.05, -0.65   # cold rim from the abyss behind-left
    ll = math.sqrt(l2x * l2x + l2y * l2y + l2z * l2z)
    l2x /= ll; l2y /= ll; l2z /= ll
    for iy in prange(H):
        for ix in range(W):
            u = ((ix + 0.5) / W * 2.0 - 1.0) * th * aspect
            v = (1.0 - (iy + 0.5) / H * 2.0) * th
            rdx = cam[3] + cam[6] * u + cam[9] * v
            rdy = cam[4] + cam[7] * u + cam[10] * v
            rdz = cam[5] + cam[8] * u + cam[11] * v
            rl = math.sqrt(rdx * rdx + rdy * rdy + rdz * rdz)
            rdx /= rl; rdy /= rl; rdz /= rl
            t = 0.5
            hit = False
            m = 0
            for step in range(220):
                px = cpx + rdx * t; py = cpy + rdy * t; pz = cpz + rdz * t
                d, m = scene(P, px, py, pz)
                if d < 0.0006 * t:
                    hit = True
                    break
                t += d * 0.9
                if t > 40.0:
                    break
            if not hit:
                lum[iy, ix] = 0.0
                dep[iy, ix] = 1e3
                mat[iy, ix] = 0
                aux[iy, ix] = 0.0
                continue
            px = cpx + rdx * t; py = cpy + rdy * t; pz = cpz + rdz * t
            nx, ny, nz = calc_normal(P, px, py, pz, 0.0006 * t + 0.0004)
            ao = calc_ao(P, px, py, pz, nx, ny, nz)
            kx = l1x; ky = l1y; kz = l1z
            if m >= 6:
                kx, ky, kz = 0.5, 0.84, -0.2
            if m >= 10:
                kx, ky, kz = 0.6, 0.55, 0.58
            dif = max(nx * kx + ny * ky + nz * kz, 0.0)
            sh = 1.0
            if dif > 0.0 and m < 10:
                sh = soft_shadow(P, px + nx * 0.004, py + ny * 0.004, pz + nz * 0.004, l1x, l1y, l1z, 10.0)
            dif2 = max(nx * l2x + ny * l2y + nz * l2z, 0.0)
            # view-dependent rim
            vd = -(nx * rdx + ny * rdy + nz * rdz)
            fres = (1.0 - clamp(vd, 0.0, 1.0)) ** 3
            # marble: wrapped diffuse + soft sss-ish ambient
            wrap = clamp((nx * kx + ny * ky + nz * kz + 0.25) / 1.25, 0.0, 1.0)
            hx = l1x - rdx; hy = l1y - rdy; hz = l1z - rdz
            hl = math.sqrt(hx * hx + hy * hy + hz * hz) + 1e-9
            spec = max((nx * hx + ny * hy + nz * hz) / hl, 0.0) ** 24
            sky = 0.5 + 0.5 * ny
            # fill from the camera side keeps the shadow side readable but low
            fill = max(-(nx * rdx + ny * rdy + nz * rdz), 0.0) if m < 6 else 0.0
            c = 1.25 * wrap * (0.15 + 0.85 * sh) * dif ** 0.6 + 0.05 * sky * ao + 0.32 * dif2 * ao + 0.3 * fres * ao + 0.45 * spec * sh + 0.1 * fill * ao
            c *= (0.35 + 0.65 * ao)
            if m >= 6:
                # stair: fades into the dark below, side faces dim, treads catch the light
                fx = px + 0.4
                fog = math.exp(-max(0.0, -fx) * 0.75) * math.exp(-max(0.0, fx - 1.2) * 0.25)
                fog *= math.exp(-max(0.0, pz - 0.6) * 0.8)
                c *= fog * (0.25 + 0.55 * max(ny, 0.0)) * 0.8
            if m == 8:
                c *= 0.5
            if m >= 10:
                # Eurydice: a shade, faintly self-luminous
                c = 1.0 * c + 0.04 * ao + 0.5 * fres * ao
            lum[iy, ix] = c
            dep[iy, ix] = t
            mat[iy, ix] = m
            aux[iy, ix] = ao
