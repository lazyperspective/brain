"""Numba SDF evaluator + orthographic ray marcher for the Icarus figure."""
import numpy as np
from numba import njit, prange
import math


@njit(cache=True, fastmath=True, inline='always')
def smin(a, b, k):
    if k <= 0.0:
        return min(a, b)
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(cache=True, fastmath=True, inline='always')
def smax(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k * 0.25


@njit(cache=True, fastmath=True)
def sd_rcone(px, py, pz, r):
    ax, ay, az = r[4], r[5], r[6]
    bx, by, bz = r[7], r[8], r[9]
    r1, r2 = r[10], r[11]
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
    k = rr * rr * x2
    if rr < 0:
        k = -k
    sz = 1.0 if z > 0 else -1.0
    sy = 1.0 if y > 0 else -1.0
    if sz * a2 * z2 > k:
        return math.sqrt(x2 + z2) * il2 - r2
    if sy * a2 * y2 < k:
        return math.sqrt(x2 + y2) * il2 - r1
    return (math.sqrt(max(x2 * a2 * il2, 0.0)) + y * rr) * il2 - r1


@njit(cache=True, fastmath=True, inline='always')
def local(px, py, pz, r):
    dx = px - r[4]; dy = py - r[5]; dz = pz - r[6]
    qx = r[12] * dx + r[13] * dy + r[14] * dz
    qy = r[15] * dx + r[16] * dy + r[17] * dz
    qz = r[18] * dx + r[19] * dy + r[20] * dz
    return qx, qy, qz


@njit(cache=True, fastmath=True, inline='always')
def ell_sd(qx, qy, qz, rx, ry, rz):
    ax = qx / rx; ay = qy / ry; az = qz / rz
    k0 = math.sqrt(ax * ax + ay * ay + az * az)
    bx = ax / rx; by = ay / ry; bz = az / rz
    k1 = math.sqrt(bx * bx + by * by + bz * bz)
    if k1 < 1e-9:
        return -min(rx, min(ry, rz))
    return k0 * (k0 - 1.0) / k1


@njit(cache=True, fastmath=True)
def sd_prim(px, py, pz, r):
    t = int(r[0])
    if t == 0:
        return sd_rcone(px, py, pz, r)
    qx, qy, qz = local(px, py, pz, r)
    rx, ry, rz = r[7], r[8], r[9]
    if t == 1:
        return ell_sd(qx, qy, qz, rx, ry, rz)
    if t == 2:
        # feather: bent, tapered toward root, slight notch at tip
        u = qx / rx
        qz2 = qz - r[10] * 0.045 * rx * u * u
        taper = 0.55 + 0.45 * min(max((u + 1.0) * 0.8, 0.0), 1.0)
        # vane ridge: shaft side slightly thicker
        d = ell_sd(qx, qy / taper, qz2, rx, ry, rz)
        return d * 0.7 * taper
    if t == 3:
        # cloth band: shell of an ellipsoid, cut to a slab, with radial folds
        ang = math.atan2(qz, qx)
        e = ell_sd(qx, qy, qz, rx, ry, rz)
        e += 0.011 * math.sin(7.0 * ang + 3.0 * qy / ry + 0.4 * math.sin(3.0 * ang)) + 0.003 * math.sin(17.0 * ang)
        shell = abs(e) - 0.007
        h = ry * (0.62 + 0.18 * math.sin(2.0 * ang + 0.8) + 0.1 * math.sin(5.0 * ang))
        slab = abs(qy + 0.15 * ry * math.sin(ang * 1.0)) - h
        return max(shell, slab) * 0.8
    return 1e9


@njit(cache=True, fastmath=True)
def sd_ribbon(px, py, pz, R):
    n = R.shape[0]
    best = 1e18; bi = 0; bt = 0.0
    for i in range(n - 1):
        ax = R[i, 0]; ay = R[i, 1]; az = R[i, 2]
        bx = R[i + 1, 0] - ax; by = R[i + 1, 1] - ay; bz = R[i + 1, 2] - az
        l2 = bx * bx + by * by + bz * bz
        t = ((px - ax) * bx + (py - ay) * by + (pz - az) * bz) / l2
        t = min(max(t, 0.0), 1.0)
        dx = px - ax - bx * t; dy = py - ay - by * t; dz = pz - az - bz * t
        d2 = dx * dx + dy * dy + dz * dz
        if d2 < best:
            best = d2; bi = i; bt = t
    i = bi; t = bt
    cx = R[i, 0] + (R[i + 1, 0] - R[i, 0]) * t
    cy = R[i, 1] + (R[i + 1, 1] - R[i, 1]) * t
    cz = R[i, 2] + (R[i + 1, 2] - R[i, 2]) * t
    Bx = R[i, 3] + (R[i + 1, 3] - R[i, 3]) * t
    By = R[i, 4] + (R[i + 1, 4] - R[i, 4]) * t
    Bz = R[i, 5] + (R[i + 1, 5] - R[i, 5]) * t
    Nx = R[i, 6] + (R[i + 1, 6] - R[i, 6]) * t
    Ny = R[i, 7] + (R[i + 1, 7] - R[i, 7]) * t
    Nz = R[i, 8] + (R[i + 1, 8] - R[i, 8]) * t
    w = R[i, 9] + (R[i + 1, 9] - R[i, 9]) * t
    a = R[i, 10] + (R[i + 1, 10] - R[i, 10]) * t
    ph = R[i, 11]
    s = (i + t) / (n - 1)
    vx = px - cx; vy = py - cy; vz = pz - cz
    b = vx * Bx + vy * By + vz * Bz
    nn = vx * Nx + vy * Ny + vz * Nz
    ex = vx - b * Bx - nn * Nx; ey = vy - b * By - nn * Ny; ez = vz - b * Bz - nn * Nz
    e = math.sqrt(ex * ex + ey * ey + ez * ez)
    bw = b / w
    fold = a * math.sin(bw * 4.2 + ph * 1.0 - s * 7.0) + a * 0.45 * math.sin(bw * 2.1 - ph * 2.0 + s * 5.0)
    fold += 0.5 * a * bw * bw
    dn = abs(nn - fold) - 0.0075
    db = abs(b) - w
    qx = max(db, 0.0); qy = max(dn, 0.0)
    d = math.sqrt(qx * qx + qy * qy + e * e) + min(max(db, dn), 0.0)
    return d * 0.45


@njit(cache=True, fastmath=True)
def scene(px, py, pz, P, G, RB, RBB):
    """returns distance, material"""
    d = 1e9
    mat = 0
    for g in range(G.shape[0]):
        gx = px - G[g, 2]; gy = py - G[g, 3]; gz = pz - G[g, 4]
        bd = math.sqrt(gx * gx + gy * gy + gz * gz) - G[g, 5]
        if bd > d + 0.002:
            if bd < d:
                pass
            continue
        s = int(G[g, 0]); e = int(G[g, 1])
        for i in range(s, e):
            r = P[i]
            if r[1] == 0:
                cx = px - r[22]; cy = py - r[23]; cz = pz - r[24]
                if math.sqrt(cx * cx + cy * cy + cz * cz) - r[25] > d + r[2]:
                    continue
            di = sd_prim(px, py, pz, r)
            if r[1] == 0:
                if di < d:
                    mat = int(r[3])
                d = smin(d, di, r[2])
            else:
                d = smax(d, -di, r[2])
    for j in range(RB.shape[0]):
        gx = px - RBB[j, 0]; gy = py - RBB[j, 1]; gz = pz - RBB[j, 2]
        bd = math.sqrt(gx * gx + gy * gy + gz * gz) - RBB[j, 3]
        if bd > d:
            continue
        di = sd_ribbon(px, py, pz, RB[j])
        if di < d:
            mat = 1
        d = smin(d, di, 0.015)
    return d, mat


@njit(cache=True, fastmath=True)
def dist(px, py, pz, P, G, RB, RBB):
    d, m = scene(px, py, pz, P, G, RB, RBB)
    return d


@njit(cache=True, fastmath=True, parallel=True)
def render(P, G, RB, RBB, RW, RH, step_px, CX, CY, S, zmax, zmin, L, mask,
           lum, mats, depth, nrm_out):
    Lx, Ly, Lz = L[0], L[1], L[2]
    for j in prange(RH):
        for i in range(RW):
            lum[j, i] = 0.0
            mats[j, i] = -1
            depth[j, i] = -10.0
            if not mask[j, i]:
                continue
            X = (i + 0.5) * step_px
            Y = (j + 0.5) * step_px
            px = (X - CX) / S
            py = (CY - Y) / S
            pz = zmax
            hit = False
            for it in range(200):
                d = dist(px, py, pz, P, G, RB, RBB)
                if d < 0.0005:
                    hit = True
                    break
                pz -= max(d, 0.0004)
                if pz < zmin:
                    break
            if not hit:
                continue
            d, m = scene(px, py, pz, P, G, RB, RBB)
            e = 0.0011
            # tetrahedral normal
            d1 = dist(px + e, py - e, pz - e, P, G, RB, RBB)
            d2 = dist(px - e, py - e, pz + e, P, G, RB, RBB)
            d3 = dist(px - e, py + e, pz - e, P, G, RB, RBB)
            d4 = dist(px + e, py + e, pz + e, P, G, RB, RBB)
            nx = d1 - d2 - d3 + d4
            ny = -d1 - d2 + d3 + d4
            nz = -d1 + d2 - d3 + d4
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
            nx /= nl; ny /= nl; nz /= nl
            # ambient occlusion
            ao = 0.0
            sc = 1.0
            for k in range(1, 6):
                h = 0.012 * k * k * 0.55 + 0.004
                dd = dist(px + nx * h, py + ny * h, pz + nz * h, P, G, RB, RBB)
                ao += (h - dd) * sc
                sc *= 0.62
            ao = min(max(1.0 - 3.2 * ao, 0.0), 1.0)
            # soft shadow toward key light
            sh = 1.0
            tt = 0.012
            for k in range(40):
                hx = px + nx * 0.003 + Lx * tt
                hy = py + ny * 0.003 + Ly * tt
                hz = pz + nz * 0.003 + Lz * tt
                dd = dist(hx, hy, hz, P, G, RB, RBB)
                sh = min(sh, 9.0 * dd / tt)
                if sh < 0.02:
                    sh = 0.0
                    break
                tt += min(max(dd, 0.006), 0.08)
                if tt > 1.4:
                    break
            sh = max(sh, 0.0)
            lum[j, i] = sh
            lum[j, i] = sh
            mats[j, i] = m
            depth[j, i] = pz
            nrm_out[j, i, 0] = nx
            nrm_out[j, i, 1] = ny
            nrm_out[j, i, 2] = nz
            nrm_out[j, i, 3] = ao
