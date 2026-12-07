"""Numba SDF kernel: data-driven primitive lists, clustered bounds, ray-march with water mirror.

Primitive row layout (float64, 24 wide):
 0 type  1 op  2 k  3 mat  4-6 bound centre  7 bound radius
 8.. params:
   type 0 round cone : a(8-10) b(11-13) ra(14) rb(15)
   type 1 ellipsoid  : c(8-10) radii(11-13) R rows (14-22)   (local = R @ (p-c))
   type 2 round box  : c(8-10) half(11-13) R(14-22)  round in slot 23
   type 3 torus      : c(8-10) Rmaj(11) rmin(12) R(14-22)  (axis = local y)
   type 4 sphere     : c(8-10) r(11)
   type 5 lid shell  : c(8-10) r(11) th(12) R(14-22)  shell where local y>0
   type 6 sheet      : drapery curtain, custom params (see below)
   type 7 rock       : round box + stony displacement, as type 2
 op: 0 smooth union, 1 smooth subtract, 2 smooth intersect
Clusters (float64, 20 wide): start, end, cx, cy, cz, radius, disp flag, G(7-9), B1(10-12), B2(13-15), nfold, amp, phase
"""
import numpy as np
from numba import njit, prange
import math

NP = 24


@njit(fastmath=True, inline='always')
def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(fastmath=True, inline='always')
def smax(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k * 0.25


@njit(fastmath=True)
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
    sg = 1.0 if rr > 0 else (-1.0 if rr < 0 else 0.0)
    k = sg * rr * rr * x2
    sz = 1.0 if z > 0 else -1.0
    sy = 1.0 if y > 0 else -1.0
    if sz * a2 * z2 > k:
        return math.sqrt(x2 + z2) * il2 - r2
    if sy * a2 * y2 < k:
        return math.sqrt(x2 + y2) * il2 - r1
    return (math.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1


@njit(fastmath=True)
def prim_dist(P, i, px, py, pz, t):
    typ = int(P[i, 0])
    if typ == 0:
        return round_cone(px, py, pz, P[i, 8], P[i, 9], P[i, 10], P[i, 11], P[i, 12], P[i, 13], P[i, 14], P[i, 15])
    if typ == 4:
        dx = px - P[i, 8]; dy = py - P[i, 9]; dz = pz - P[i, 10]
        return math.sqrt(dx * dx + dy * dy + dz * dz) - P[i, 11]
    dx = px - P[i, 8]; dy = py - P[i, 9]; dz = pz - P[i, 10]
    if typ == 1:
        lx = P[i, 14] * dx + P[i, 15] * dy + P[i, 16] * dz
        ly = P[i, 17] * dx + P[i, 18] * dy + P[i, 19] * dz
        lz = P[i, 20] * dx + P[i, 21] * dy + P[i, 22] * dz
        rx = P[i, 11]; ry = P[i, 12]; rz = P[i, 13]
        ax = lx / rx; ay = ly / ry; az = lz / rz
        k0 = math.sqrt(ax * ax + ay * ay + az * az)
        bx = ax / rx; by = ay / ry; bz = az / rz
        k1 = math.sqrt(bx * bx + by * by + bz * bz)
        if k1 < 1e-9:
            return -min(rx, min(ry, rz))
        return k0 * (k0 - 1.0) / k1
    if typ == 2 or typ == 7:
        lx = P[i, 14] * dx + P[i, 15] * dy + P[i, 16] * dz
        ly = P[i, 17] * dx + P[i, 18] * dy + P[i, 19] * dz
        lz = P[i, 20] * dx + P[i, 21] * dy + P[i, 22] * dz
        rd = P[i, 23]
        qx = abs(lx) - P[i, 11] + rd
        qy = abs(ly) - P[i, 12] + rd
        qz = abs(lz) - P[i, 13] + rd
        mx = max(qx, 0.0); my = max(qy, 0.0); mz = max(qz, 0.0)
        d = math.sqrt(mx * mx + my * my + mz * mz) + min(max(qx, max(qy, qz)), 0.0) - rd
        if typ == 7 and d < 0.08:
            # stony surface: layered strata + chisel facets
            n = (0.012 * math.sin(px * 9.1 + 1.3 * math.sin(pz * 5.3)) * math.sin(pz * 7.7 + px * 2.1)
                 + 0.005 * math.sin(py * 23.0 + px * 2.0 + 1.5 * math.sin(pz * 4.0)))
            d = d + n
        return d
    if typ == 3:
        lx = P[i, 14] * dx + P[i, 15] * dy + P[i, 16] * dz
        ly = P[i, 17] * dx + P[i, 18] * dy + P[i, 19] * dz
        lz = P[i, 20] * dx + P[i, 21] * dy + P[i, 22] * dz
        q = math.sqrt(lx * lx + lz * lz) - P[i, 11]
        return math.sqrt(q * q + ly * ly) - P[i, 12]
    if typ == 5:
        lx = P[i, 14] * dx + P[i, 15] * dy + P[i, 16] * dz
        ly = P[i, 17] * dx + P[i, 18] * dy + P[i, 19] * dz
        lz = P[i, 20] * dx + P[i, 21] * dy + P[i, 22] * dz
        r = math.sqrt(lx * lx + ly * ly + lz * lz)
        sh = abs(r - P[i, 11]) - P[i, 12]
        # rounded lid edge
        return smax(sh, -ly, 0.003)
    if typ == 6:
        # drapery curtain. local frame: x across, y up, z out. profile in (y,z):
        # follows a quarter round of radius rc about the ledge edge at (ey, ez)
        lx = P[i, 14] * dx + P[i, 15] * dy + P[i, 16] * dz
        ly = P[i, 17] * dx + P[i, 18] * dy + P[i, 19] * dz
        lz = P[i, 20] * dx + P[i, 21] * dy + P[i, 22] * dz
        halfw = P[i, 11]
        rc = P[i, 12]
        drop = P[i, 13]
        amp = P[i, 23]
        # signed distance to the centre curve: horizontal part (z<0, y=0) then arc then vertical (z=rc, y<-rc)
        if lz < 0.0:
            s = lz
            dn = ly          # outward normal = +y
        elif ly > -rc:
            cy = -rc
            vy = ly - cy; vz = lz
            rr = math.sqrt(vy * vy + vz * vz) + 1e-9
            dn = rr - rc
            s = rc * math.atan2(vz, vy)
        else:
            dn = lz - rc
            s = rc * 1.5708 + (-rc - ly)
        # folds: amplitude grows with s (gathered at top, spreading as it hangs)
        g = min(max((s + 0.05) / 0.25, 0.0), 1.0)
        ph = t
        f1 = math.sin(lx * 62.0 + 0.8 * math.sin(s * 9.0 - ph) + ph * 0.0)
        f2 = math.sin(lx * 27.0 - 1.7 + 0.6 * math.sin(s * 5.0 + ph))
        off = amp * g * (0.65 * (1.0 - abs(f1)) + 0.55 * f2) + amp * 0.3 * g * math.sin(s * 14.0 - ph * 2.0) * f2
        d = (abs(dn - off) - 0.006) * 0.55
        # extent across, ragged hem along s
        ex = abs(lx) - halfw * (1.0 - 0.25 * max(s, 0.0))
        hem = s - (drop + 0.025 * math.sin(lx * 41.0 + ph) + 0.03 * math.sin(lx * 13.0))
        top = -s - 0.30
        e = max(ex, max(hem, top))
        return max(d, e)
    return 1e9


@njit(fastmath=True)
def scene_d(P, C, px, py, pz, t):
    """returns distance, material"""
    d = 1e9
    mat = 0.0
    nc = C.shape[0]
    for c in range(nc):
        dx = px - C[c, 2]; dy = py - C[c, 3]; dz = pz - C[c, 4]
        db = math.sqrt(dx * dx + dy * dy + dz * dz) - C[c, 5]
        if db > 0.04:
            if db < d:
                d = db
                mat = 0.0
            continue
        s = int(C[c, 0]); e = int(C[c, 1])
        dc = 1e9
        mc = 0.0
        first = True
        for i in range(s, e):
            op = int(P[i, 1])
            k = P[i, 2]
            bx = px - P[i, 4]; by = py - P[i, 5]; bz = pz - P[i, 6]
            bd = math.sqrt(bx * bx + by * by + bz * bz) - P[i, 7]
            if op == 0:
                if bd > dc + k and not first:
                    continue
                di = prim_dist(P, i, px, py, pz, t)
                if first:
                    dc = di; mc = P[i, 3]; first = False
                else:
                    if di < dc:
                        mc = P[i, 3]
                    dc = smin(dc, di, k)
            elif op == 1:
                if bd > k or first:
                    continue
                di = prim_dist(P, i, px, py, pz, t)
                dc = smax(dc, -di, k)
            else:
                if first:
                    continue
                di = prim_dist(P, i, px, py, pz, t)
                dc = smax(dc, di, k)
        if C[c, 6] > 0.5 and dc < 0.05:
            # radial drapery folds gathered at G
            wx = px - C[c, 7]; wy = py - C[c, 8]; wz = pz - C[c, 9]
            a1 = wx * C[c, 10] + wy * C[c, 11] + wz * C[c, 12]
            a2 = wx * C[c, 13] + wy * C[c, 14] + wz * C[c, 15]
            rr = math.sqrt(wx * wx + wy * wy + wz * wz)
            if C[c, 6] > 1.5:
                # near-parallel folds across B1, flowing along B2
                x = C[c, 16] * a1 + 1.1 * math.sin(a2 * 11.0 + C[c, 18]) + 0.35 * math.sin(a2 * 19.0 - a1 * 9.0 - C[c, 18])
                rr = 1.0
            else:
                ang = math.atan2(a2, a1)
                x = C[c, 16] * ang + 1.3 * math.sin(rr * 17.0 + C[c, 18]) + 0.5 * math.sin(rr * 41.0 - ang * 3.0)
            hgt = abs(math.sin(x))
            hgt = math.sqrt(hgt)
            fall = min(rr / 0.12, 1.0)
            dc = (dc - C[c, 17] * fall * (hgt - 0.5)) * 0.7
        if dc < d:
            d = dc
            mat = mc
    return d, mat


@njit(fastmath=True)
def calc_normal(P, C, x, y, z, t, e):
    d1, m = scene_d(P, C, x + e, y - e, z - e, t)
    d2, m = scene_d(P, C, x - e, y - e, z + e, t)
    d3, m = scene_d(P, C, x - e, y + e, z - e, t)
    d4, m = scene_d(P, C, x + e, y + e, z + e, t)
    nx = d1 - d2 - d3 + d4
    ny = -d1 - d2 + d3 + d4
    nz = -d1 + d2 - d3 + d4
    l = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


@njit(fastmath=True)
def march(P, C, ox, oy, oz, dx, dy, dz, tmax, t):
    tt = 0.0
    for it in range(160):
        x = ox + dx * tt; y = oy + dy * tt; z = oz + dz * tt
        d, m = scene_d(P, C, x, y, z, t)
        if d < 0.00025 * (1.0 + tt):
            for r in range(4):
                d, m = scene_d(P, C, ox + dx * tt, oy + dy * tt, oz + dz * tt, t)
                tt += d
            return tt, m
        tt += d * 0.9
        if tt > tmax:
            break
    return -1.0, 0.0


@njit(fastmath=True)
def soft_shadow(P, C, ox, oy, oz, lx, ly, lz, t):
    res = 1.0
    tt = 0.02
    for it in range(40):
        d, m = scene_d(P, C, ox + lx * tt, oy + ly * tt, oz + lz * tt, t)
        res = min(res, 10.0 * d / tt)
        if res < 0.02:
            return 0.0
        tt += min(max(d, 0.008), 0.12)
        if tt > 2.0:
            break
    return max(res, 0.0)


@njit(fastmath=True)
def ambient_occ(P, C, x, y, z, nx, ny, nz, t):
    occ = 0.0
    sca = 1.0
    for i in range(5):
        h = 0.006 + 0.022 * i
        d, m = scene_d(P, C, x + nx * h, y + ny * h, z + nz * h, t)
        occ += (h - d) * sca
        sca *= 0.75
    return min(max(1.0 - 4.5 * occ, 0.0), 1.0)


@njit(fastmath=True)
def caustic(x, z, t):
    # water caustic light pattern (periodic in t over 2pi)
    a = math.sin(x * 11.0 + 2.0 * math.sin(z * 8.0 + t) + t)
    b = math.sin(z * 10.0 - 1.7 * math.sin(x * 9.0 - t) - 2.0 * t)
    c = math.sin((x + z) * 7.0 + t * 1.0)
    v = (a + b + 0.6 * c) / 2.6
    v = 1.0 - abs(v)
    return v * v


@njit(fastmath=True)
def shade(P, C, E, x, y, z, rdx, rdy, rdz, mat, t, lit):
    """returns tone, accent"""
    nx, ny, nz = calc_normal(P, C, x, y, z, t, 0.0008)
    ao = ambient_occ(P, C, x, y, z, nx, ny, nz, t)
    # key: moonlight from upper left front
    kx, ky, kz = lit[0], lit[1], lit[2]
    dk = nx * kx + ny * ky + nz * kz
    sh = 0.0
    if dk > 0.0:
        sh = soft_shadow(P, C, x + nx * 0.004, y + ny * 0.004, z + nz * 0.004, kx, ky, kz, t)
    # wrap for a marble/sss feel
    diff = max((dk + 0.18) / 1.18, 0.0) * (0.25 + 0.75 * sh)
    # light bounced up from the pool, with caustics
    ux, uy, uz = lit[3], lit[4], lit[5]
    du = max(nx * ux + ny * uy + nz * uz, 0.0)
    cst = caustic(x, z, t)
    under = du * (0.45 + 1.0 * cst) * min(max(1.15 - y * 0.6, 0.3), 1.0)
    # rim from behind
    rx, ry, rz = lit[6], lit[7], lit[8]
    fr = 1.0 + (nx * rdx + ny * rdy + nz * rdz)
    rim = fr * fr * fr * max(nx * rx + ny * ry + nz * rz, 0.0)
    gx_, gy_, gz_ = lit[9], lit[10], lit[11]
    dg = nx * gx_ + ny * gy_ + nz * gz_
    glow = 0.0
    if dg > 0.0:
        glow = dg * dg * (0.6 + 0.7 * cst)
    # fine cavity (crevices: lids, lips, nostrils, curls)
    cav = 0.0
    for q in range(3):
        hq = 0.0025 + 0.003 * q
        dq, mq = scene_d(P, C, x + nx * hq, y + ny * hq, z + nz * hq, t)
        cav += (hq - dq) / hq
    cav = min(max(cav / 3.0, 0.0), 1.0)
    amb = 0.05 + 0.04 * ny
    alb = 1.0
    m = int(mat + 0.5)
    if m == 2:
        alb = 0.86
    elif m == 3:
        alb = 0.95
    elif m == 4:
        alb = 0.24
    elif m == 5 or m == 8:
        alb = 1.0
    tone = alb * (1.0 * diff + 0.15 * under + 0.38 * glow + 0.75 * rim + amb) * (0.12 + 0.88 * ao * ao) * (1.0 - 0.75 * cav)
    acc = 0.0
    if m == 8:
        acc = E[0, 7]
    if m == 6:
        # eyeball: find which eye, accent where the iris faces the gaze
        best = 0.0
        for e in range(E.shape[0]):
            ex = x - E[e, 0]; ey = y - E[e, 1]; ez = z - E[e, 2]
            l = math.sqrt(ex * ex + ey * ey + ez * ez) + 1e-9
            if l < E[e, 6] * 1.3:
                cs = (ex * E[e, 3] + ey * E[e, 4] + ez * E[e, 5]) / l
                if cs > 0.80:
                    best = max(best, E[e, 7] * min((cs - 0.80) / 0.08, 1.0))
        acc = best
    return tone, acc


@njit(parallel=True, fastmath=True)
def render(PA, CA, EA, PB, CB, EB, cam, W, H, ss, t, lit, ripples, wave_amp):
    """cam: ox oy oz, fx fy fz (forward), rx ry rz (right), ux uy uz (up), tanhalf_v
    ripples: N x 6 (x, z, age, amp, wavelength, speed)
    out: tone, accent, kind(0 sky,1 direct,2 reflected), depth"""
    tone = np.zeros((H, W), np.float32)
    accb = np.zeros((H, W), np.float32)
    kind = np.zeros((H, W), np.float32)
    cov = np.zeros((H, W), np.float32)
    dep = np.zeros((H, W), np.float32)
    ox = cam[0]; oy = cam[1]; oz = cam[2]
    th = cam[12]
    wu0 = cam[13]; wu1 = cam[14]; wv0 = cam[15]; wv1 = cam[16]; aspect = cam[17]
    nr = ripples.shape[0]
    for j in prange(H):
        for i in range(W):
            ts = 0.0; ac = 0.0; kd = 0.0; dp = 0.0; cv = 0.0
            for sj in range(ss):
                for si in range(ss):
                    u = (wu0 + (i + (si + 0.5) / ss) / W * (wu1 - wu0)) * th * aspect
                    v = (wv0 + (j + (sj + 0.5) / ss) / H * (wv1 - wv0)) * th
                    dx = cam[3] + u * cam[6] + v * cam[9]
                    dy = cam[4] + u * cam[7] + v * cam[10]
                    dz = cam[5] + u * cam[8] + v * cam[11]
                    l = math.sqrt(dx * dx + dy * dy + dz * dz)
                    dx /= l; dy /= l; dz /= l
                    # water plane y=0
                    tw = 1e9
                    if dy < 0.0:
                        tw = -oy / dy
                    th_, m = march(PA, CA, ox, oy, oz, dx, dy, dz, min(tw, 12.0), t)
                    if th_ > 0.0:
                        x = ox + dx * th_; y = oy + dy * th_; z = oz + dz * th_
                        a, b = shade(PA, CA, EA, x, y, z, dx, dy, dz, m, t, lit)
                        ts += a; ac += b; cv += 1.0; dp += th_
                    elif tw < 1e8:
                        x = ox + dx * tw; z = oz + dz * tw
                        # ripple normal perturbation
                        gx = 0.0; gz = 0.0
                        gx += wave_amp * (math.cos(x * 9.0 + z * 2.0 + t) * 9.0 * 0.5 + math.cos(x * 4.0 - z * 6.0 - 2.0 * t) * 4.0 * 0.4)
                        gz += wave_amp * (math.cos(x * 9.0 + z * 2.0 + t) * 2.0 * 0.5 - math.cos(x * 4.0 - z * 6.0 - 2.0 * t) * 6.0 * 0.4
                                          + math.cos(z * 30.0 + x * 3.0 - 3.0 * t) * 30.0 * 0.12)
                        for r in range(nr):
                            rx = x - ripples[r, 0]; rz = z - ripples[r, 1]
                            rr = math.sqrt(rx * rx + rz * rz) + 1e-6
                            age = ripples[r, 2]
                            front = age * ripples[r, 5]
                            kk = 6.2831853 / ripples[r, 4]
                            ph = kk * (rr - front)
                            env = math.exp(-((rr - front) / (0.6 * ripples[r, 4] + 0.25 * front)) ** 2) * ripples[r, 3]
                            g = env * kk * math.cos(ph)
                            gx += g * rx / rr; gz += g * rz / rr
                        nx = -gx; ny = 1.0; nz = -gz
                        nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                        nx /= nl; ny /= nl; nz /= nl
                        dd = dx * nx + dy * ny + dz * nz
                        rdx = dx - 2.0 * dd * nx; rdy = dy - 2.0 * dd * ny; rdz = dz - 2.0 * dd * nz
                        if rdy < 0.002:
                            rdy = 0.002
                        rl = math.sqrt(rdx * rdx + rdy * rdy + rdz * rdz)
                        rdx /= rl; rdy /= rl; rdz /= rl
                        th2, m2 = march(PB, CB, x, 0.0, z, rdx, rdy, rdz, 12.0, t)
                        if th2 > 0.0:
                            x2 = x + rdx * th2; y2 = rdy * th2; z2 = z + rdz * th2
                            a, b = shade(PB, CB, EB, x2, y2, z2, rdx, rdy, rdz, m2, t, lit)
                            ts += a; ac += b; cv += 1.0; dp += tw + th2
                        kd += 1.0
                    # else sky: nothing
            n = ss * ss
            tone[j, i] = ts / n
            accb[j, i] = ac / n
            kind[j, i] = kd / n
            cov[j, i] = cv / n
            dep[j, i] = dp / max(cv, 1.0)
    return tone, accb, kind, cov, dep
