"""Numba kernels: voxel DDA tracing, shading, static pass."""
import numpy as np
from numba import njit

MISS = (False, 0.0, 0, 0, 0, -1)


@njit(cache=True, fastmath=True)
def trace(mat, coarse, ox, oy, oz, dx, dy, dz, tmax):
    NX, NY, NZ = mat.shape
    t0 = 0.0
    t1 = tmax
    ax = -1
    if dx != 0.0:
        ta = (0.0 - ox) / dx; tb = (NX - ox) / dx
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta; ax = 0
        if tb < t1:
            t1 = tb
    elif ox < 0 or ox >= NX:
        return False, 0.0, 0, 0, 0, -1
    if dy != 0.0:
        ta = (0.0 - oy) / dy; tb = (NY - oy) / dy
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta; ax = 1
        if tb < t1:
            t1 = tb
    elif oy < 0 or oy >= NY:
        return False, 0.0, 0, 0, 0, -1
    if dz != 0.0:
        ta = (0.0 - oz) / dz; tb = (NZ - oz) / dz
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta; ax = 2
        if tb < t1:
            t1 = tb
    elif oz < 0 or oz >= NZ:
        return False, 0.0, 0, 0, 0, -1
    if t0 >= t1:
        return False, 0.0, 0, 0, 0, -1
    t = t0
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    sz = 1 if dz > 0 else -1
    idx = 1.0 / dx if dx != 0.0 else 1e30
    idy = 1.0 / dy if dy != 0.0 else 1e30
    idz = 1.0 / dz if dz != 0.0 else 1e30
    tdx = abs(idx); tdy = abs(idy); tdz = abs(idz)
    while t < t1:
        px = ox + dx * (t + 1e-4); py = oy + dy * (t + 1e-4); pz = oz + dz * (t + 1e-4)
        ix = int(np.floor(px)); iy = int(np.floor(py)); iz = int(np.floor(pz))
        if ix < 0 or iy < 0 or iz < 0 or ix >= NX or iy >= NY or iz >= NZ:
            return False, 0.0, 0, 0, 0, -1
        cx = ix >> 2; cy = iy >> 2; cz = iz >> 2
        if coarse[cx, cy, cz] == 0:
            tn = 1e30; an = -1
            if dx > 0:
                te = ((cx + 1) * 4 - ox) * idx
            elif dx < 0:
                te = (cx * 4 - ox) * idx
            else:
                te = 1e30
            if te < tn:
                tn = te; an = 0
            if dy > 0:
                te = ((cy + 1) * 4 - oy) * idy
            elif dy < 0:
                te = (cy * 4 - oy) * idy
            else:
                te = 1e30
            if te < tn:
                tn = te; an = 1
            if dz > 0:
                te = ((cz + 1) * 4 - oz) * idz
            elif dz < 0:
                te = (cz * 4 - oz) * idz
            else:
                te = 1e30
            if te < tn:
                tn = te; an = 2
            if tn <= t:
                tn = t + 1e-3
            t = tn; ax = an
            continue
        tmx = ((ix + (1 if dx > 0 else 0)) - ox) * idx if dx != 0.0 else 1e30
        tmy = ((iy + (1 if dy > 0 else 0)) - oy) * idy if dy != 0.0 else 1e30
        tmz = ((iz + (1 if dz > 0 else 0)) - oz) * idz if dz != 0.0 else 1e30
        while True:
            if mat[ix, iy, iz] != 0:
                return True, t, ix, iy, iz, ax
            if tmx <= tmy and tmx <= tmz:
                ix += sx; t = tmx; tmx += tdx; ax = 0
            elif tmy <= tmz:
                iy += sy; t = tmy; tmy += tdy; ax = 1
            else:
                iz += sz; t = tmz; tmz += tdz; ax = 2
            if t >= t1:
                return False, 0.0, 0, 0, 0, -1
            if ix < 0 or iy < 0 or iz < 0 or ix >= NX or iy >= NY or iz >= NZ:
                return False, 0.0, 0, 0, 0, -1
            if (ix >> 2) != cx or (iy >> 2) != cy or (iz >> 2) != cz:
                break
    return False, 0.0, 0, 0, 0, -1


@njit(cache=True, inline='always')
def hash3(a, b, c):
    h = (a * 73856093) ^ (b * 19349663) ^ (c * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xffffff) / 16777215.0


@njit(cache=True, inline='always')
def solid(mat, x, y, z):
    NX, NY, NZ = mat.shape
    if x < 0 or y < 0 or z < 0 or x >= NX or y >= NY or z >= NZ:
        return 0.0
    return 1.0 if mat[x, y, z] != 0 else 0.0


@njit(cache=True)
def vertex_ao(mat, ix, iy, iz, ax, sgn, u, v):
    # front cell
    fx = ix; fy = iy; fz = iz
    if ax == 0:
        fx += sgn
    elif ax == 1:
        fy += sgn
    else:
        fz += sgn
    # tangent axes b (u), c (v)
    vals = np.zeros(4)
    k = 0
    for db in (-1, 1):
        for dc in (-1, 1):
            if ax == 0:
                s1 = solid(mat, fx, fy + db, fz); s2 = solid(mat, fx, fy, fz + dc); c = solid(mat, fx, fy + db, fz + dc)
            elif ax == 1:
                s1 = solid(mat, fx + db, fy, fz); s2 = solid(mat, fx, fy, fz + dc); c = solid(mat, fx + db, fy, fz + dc)
            else:
                s1 = solid(mat, fx + db, fy, fz); s2 = solid(mat, fx, fy + dc, fz); c = solid(mat, fx + db, fy + dc, fz)
            if s1 > 0 and s2 > 0:
                a = 0.0
            else:
                a = 3.0 - (s1 + s2 + c)
            vals[k] = a / 3.0
            k += 1
    # bilinear: vals[0]=(-,-) [1]=(-,+) [2]=(+,-) [3]=(+,+)
    a0 = vals[0] * (1 - v) + vals[1] * v
    a1 = vals[2] * (1 - v) + vals[3] * v
    return a0 * (1 - u) + a1 * u


# ------------------------------------------------------------------ lighting
@njit(cache=True, inline='always')
def srgb2lin(c):
    return (c / 255.0) ** 2.2


@njit(cache=True)
def haze_col(fx, fy):
    """atmosphere colour by normalized screen position (0..1)"""
    t = min(max(fy, 0.0), 1.0)
    # gold at the top -> pale luminous cream -> pale aqua low (no muddy orange-over-teal)
    if t < 0.28:
        kk = t / 0.28
        r = 1.30 * (1 - kk) + 1.12 * kk
        g = 0.82 * (1 - kk) + 0.92 * kk
        b = 0.40 * (1 - kk) + 0.66 * kk
    else:
        kk = min(1.0, (t - 0.28) / 0.5)
        r = 1.12 * (1 - kk) + 0.42 * kk
        g = 0.92 * (1 - kk) + 0.70 * kk
        b = 0.66 * (1 - kk) + 0.74 * kk
    gx = fx - 0.12; gy = fy + 0.01
    gl = np.exp(-(gx * gx / 0.07 + gy * gy / 0.028))
    gl2 = np.exp(-(gx * gx / 0.6 + gy * gy / 0.12))
    r += 1.6 * gl + 0.35 * gl2; g += 1.15 * gl + 0.22 * gl2; b += 0.55 * gl + 0.06 * gl2
    return r, g, b


@njit(cache=True)
def shade_hit(mat, col, coarse, wn, ix, iy, iz, ax, sgn, px, py, pz, Lx, Ly, Lz, nsky, seed, do_shadow):
    nx = 0.0; ny = 0.0; nz = 0.0
    if ax == 0:
        nx = float(sgn); u = py - np.floor(py); v = pz - np.floor(pz)
    elif ax == 1:
        ny = float(sgn); u = px - np.floor(px); v = pz - np.floor(pz)
    else:
        nz = float(sgn); u = px - np.floor(px); v = py - np.floor(py)
    m = mat[ix, iy, iz]
    ar = srgb2lin(col[ix, iy, iz, 0]); ag = srgb2lin(col[ix, iy, iz, 1]); ab = srgb2lin(col[ix, iy, iz, 2])
    # ---- brushwork inside the face: face tint, 2x2 dabs, a soft stroke, block seam
    fh = hash3(ix * 3 + ax, iy * 5 + sgn, iz)
    fv = 0.93 + 0.14 * fh
    wc = (hash3(iy, iz * 7 + ax, ix + 11) - 0.5) * 0.10
    su = int(u * 2.0); sv = int(v * 2.0)
    dh = hash3(ix * 2 + su, iy * 2 + sv + ax * 977, iz * 2 + (su + sv) * 13)
    dv = 0.95 + 0.10 * dh
    ang = fh * 6.2831
    stroke = 1.0 + 0.045 * np.sin((u * np.cos(ang) + v * np.sin(ang)) * 9.0 + dh * 6.0)
    e = min(min(u, 1 - u), min(v, 1 - v))
    seam = 1.0
    if e < 0.06:
        seam = 0.80 if m != 2 else 0.92
    elif ax != 2 and v > 0.90:
        seam = 1.07
    k = fv * dv * stroke * seam
    # broken colour: hue shifts at near-constant luminance (face + dab level)
    c1 = (hash3(ix + 7 * ax, iy * 3 + sgn, iz * 11) - 0.5) * 0.34 + (dh - 0.5) * 0.16
    c2 = (hash3(iz + 5, ix * 7 + ax, iy * 13 + sgn) - 0.5) * 0.24 + (hash3(su + ix * 2, sv + iy * 2, iz + ax) - 0.5) * 0.12
    if m == 2:
        c1 *= 0.45; c2 *= 0.45; k = 1.0 + (k - 1.0) * 0.5
    ar = ar * k * (1 + 0.85 * c1 - 0.45 * c2)
    ag = ag * k * (1 + 0.10 * c1 + 0.80 * c2)
    ab = ab * k * (1 - 0.95 * c1 - 0.45 * c2)
    ar = max(ar, 0.0); ag = max(ag, 0.0); ab = max(ab, 0.0)
    # ---- sun (curved terrace walls light with the smooth wall normal, so the voxel steps don't stripe)
    lnx = nx; lny = ny; lnz = nz
    sn0 = wn[ix, iy, iz, 0] / 127.0; sn1 = wn[ix, iy, iz, 1] / 127.0; sn2 = wn[ix, iy, iz, 2] / 127.0
    if sn0 * nx + sn1 * ny + sn2 * nz > 0.05:
        wsm = 0.35
        if m == 2 or m == 1 or m == 3:
            wsm = 0.72
        lnx = (1 - wsm) * nx + wsm * sn0; lny = (1 - wsm) * ny + wsm * sn1; lnz = (1 - wsm) * nz + wsm * sn2
        ll = np.sqrt(lnx * lnx + lny * lny + lnz * lnz) + 1e-9
        lnx /= ll; lny /= ll; lnz /= ll
    ndl = lnx * Lx + lny * Ly + lnz * Lz
    sh = 0.0
    if ndl > 0:
        sh = 1.0
        if do_shadow:
            hit, th, a1, a2, a3, a4 = trace(mat, coarse, px + nx * 1e-3, py + ny * 1e-3, pz + nz * 1e-3, Lx, Ly, Lz, 500.0)
            if hit:
                sh = 0.0
    # ---- ambient: vertex AO + sky visibility
    ao = vertex_ao(mat, ix, iy, iz, ax, sgn, u, v)
    vis = 1.0
    if nsky > 0:
        cnt = 0.0
        for i in range(nsky):
            r1 = hash3(seed * 131 + i * 7, ix + iy * 3, iz + i)
            r2 = hash3(seed * 17 + i * 3, iy + iz * 5, ix + i * 11)
            # cosine-weighted around normal
            phi = 6.2831853 * r1
            sr = np.sqrt(r2)
            ta = np.cos(phi) * sr; tb = np.sin(phi) * sr; tn = np.sqrt(max(0.0, 1 - r2))
            if ax == 0:
                dx = tn * sgn; dy = ta; dz = tb
            elif ax == 1:
                dx = ta; dy = tn * sgn; dz = tb
            else:
                dx = ta; dy = tb; dz = tn * sgn
            hit, th, a1, a2, a3, a4 = trace(mat, coarse, px + nx * 1e-3, py + ny * 1e-3, pz + nz * 1e-3, dx, dy, dz, 26.0)
            if not hit:
                cnt += 1.0
            else:
                cnt += min(1.0, th / 26.0) * 0.6
        vis = cnt / nsky
    amb = (0.22 + 0.78 * ao) * (0.25 + 0.75 * vis)
    # light colours (linear): hot gold sun, cool violet-blue sky in the shadows
    sunr = 3.6; sung = 2.25; sunb = 1.0
    vj = hash3(ix * 5 + ax, iy, iz * 3) - 0.5
    skyr = 0.20 + 0.10 * vj; skyg = 0.25 - 0.02 * vj; skyb = 0.58 + 0.06 * vj
    up = 0.5 + 0.5 * nz
    ndl_ = max(ndl, 0.0)
    lr = sunr * ndl_ * sh + amb * (skyr * (0.55 + 0.45 * up) + 0.22 * (1 - nz) * 0.4)
    lg = sung * ndl_ * sh + amb * (skyg * (0.55 + 0.45 * up) + 0.13 * (1 - nz) * 0.4)
    lb = sunb * ndl_ * sh + amb * (skyb * (0.55 + 0.45 * up) + 0.08 * (1 - nz) * 0.4)
    sr_ = ar * sunr * max(ndl, 0.0) * sh
    sg_ = ag * sung * max(ndl, 0.0) * sh
    sb_ = ab * sunb * max(ndl, 0.0) * sh
    r = ar * lr; g = ag * lg; b = ab * lb
    # foliage translucency: leaves glow when the sun is behind them
    if m == 10 or m == 12:
        tr = 0.35 * amb * (1 - sh * max(ndl, 0)) * (0.5 + 0.5 * hash3(ix, iy, iz + 5))
        r += ar * tr * 1.6; g += ag * tr * 1.5; b += ab * tr * 0.4
    # glass catches gold light
    if m == 8:
        r += 0.10 * sh * max(ndl, 0); g += 0.07 * sh * max(ndl, 0); b += 0.03 * sh * max(ndl, 0)
    if m == 9 or m == 18:
        r += ar * 5.0; g += ag * 3.6; b += ab * 1.6
    return r, g, b, sr_, sg_, sb_


@njit(cache=True)
def fog_amount(px, py, pz, cwx, cwy, cwz, Dx, Dy, Dz, d0, d1, hf):
    dd = (px - cwx) * Dx + (py - cwy) * Dy + (pz - cwz) * Dz
    k = min(1.0, max(0.0, (dd - d0) / (d1 - d0)))
    f = 0.05 + 0.93 * k ** 1.7
    # low sea mist hugging the water far away
    h = max(0.0, pz - 20.0)
    f2 = hf * np.exp(-h / 8.0) * k
    return min(1.0, f + f2 * (1 - f))


@njit(cache=True)
def static_pass(mat, col, coarse, wn, H, Wd, S, cam, Lv, fogp, ss, nsky,
                land, land_sun, wfrac, depth, hitpos, refl, under, wsh):
    cwx, cwy, cwz = cam[0], cam[1], cam[2]
    Rx, Ry, Rz = cam[3], cam[4], cam[5]
    Ux, Uy, Uz = cam[6], cam[7], cam[8]
    Dx, Dy, Dz = cam[9], cam[10], cam[11]
    Wl = cam[12]
    Lx, Ly, Lz = Lv[0], Lv[1], Lv[2]
    for j in range(H):
        for i in range(Wd):
            accr = 0.0; accg = 0.0; accb = 0.0
            asr = 0.0; asg = 0.0; asb = 0.0
            wcount = 0.0
            for sj in range(ss):
                for si in range(ss):
                    fxp = i + (si + 0.5) / ss
                    fyp = j + (sj + 0.5) / ss
                    ox = cwx + (fxp - Wd / 2) / S * Rx + (H / 2 - fyp) / S * Ux - 600 * Dx
                    oy = cwy + (fxp - Wd / 2) / S * Ry + (H / 2 - fyp) / S * Uy - 600 * Dy
                    oz = cwz + (fxp - Wd / 2) / S * Rz + (H / 2 - fyp) / S * Uz - 600 * Dz
                    tw_ = (oz - Wl) / (-Dz)
                    # slight sun jitter per sample for soft shadow edges
                    jl = 0.018
                    lx = Lx + (hash3(i, j, si * 2 + sj) - 0.5) * jl
                    ly = Ly + (hash3(j, i, si * 3 + sj + 7) - 0.5) * jl
                    lz = Lz + (hash3(i + j, i, si + sj * 5) - 0.5) * jl
                    ln = np.sqrt(lx * lx + ly * ly + lz * lz)
                    lx /= ln; ly /= ln; lz /= ln
                    hit, th, ix, iy, iz, ax = trace(mat, coarse, ox, oy, oz, Dx, Dy, Dz, tw_)
                    center = (si == ss // 2) and (sj == ss // 2)
                    if hit:
                        px = ox + Dx * th; py = oy + Dy * th; pz = oz + Dz * th
                        sgn = 1
                        if ax == 0:
                            sgn = -1 if Dx > 0 else 1
                        elif ax == 1:
                            sgn = -1 if Dy > 0 else 1
                        else:
                            sgn = -1 if Dz > 0 else 1
                        r, g, b, sr, sg, sb = shade_hit(mat, col, coarse, wn, ix, iy, iz, ax, sgn, px, py, pz, lx, ly, lz, nsky, sj * ss + si, True)
                        f = fog_amount(px, py, pz, cwx, cwy, cwz, Dx, Dy, Dz, fogp[0], fogp[1], fogp[2])
                        hr, hg, hb = haze_col(fxp / Wd, fyp / H)
                        accr += r * (1 - f) + hr * f; accg += g * (1 - f) + hg * f; accb += b * (1 - f) + hb * f
                        asr += sr * (1 - f); asg += sg * (1 - f); asb += sb * (1 - f)
                        if center:
                            depth[j, i] = th
                            hitpos[j, i, 0] = px; hitpos[j, i, 1] = py; hitpos[j, i, 2] = pz
                            hitpos[j, i, 3] = ax * 2 + (1 if sgn > 0 else 0)
                    else:
                        wcount += 1.0
                        if center:
                            depth[j, i] = tw_
                            hitpos[j, i, 0] = ox + Dx * tw_; hitpos[j, i, 1] = oy + Dy * tw_; hitpos[j, i, 2] = Wl
                            hitpos[j, i, 3] = -1
            n = ss * ss
            land[j, i, 0] = accr / n; land[j, i, 1] = accg / n; land[j, i, 2] = accb / n
            land_sun[j, i, 0] = asr / n; land_sun[j, i, 1] = asg / n; land_sun[j, i, 2] = asb / n
            wfrac[j, i] = wcount / n
            if wcount > 0:
                # water point for pixel centre
                fxp = i + 0.5; fyp = j + 0.5
                ox = cwx + (fxp - Wd / 2) / S * Rx + (H / 2 - fyp) / S * Ux - 600 * Dx
                oy = cwy + (fxp - Wd / 2) / S * Ry + (H / 2 - fyp) / S * Uy - 600 * Dy
                oz = cwz + (fxp - Wd / 2) / S * Rz + (H / 2 - fyp) / S * Uz - 600 * Dz
                tw_ = (oz - Wl) / (-Dz)
                wx = ox + Dx * tw_; wy = oy + Dy * tw_; wz = Wl
                # reflection
                hit, th, ix, iy, iz, ax = trace(mat, coarse, wx, wy, wz + 1e-3, Dx, Dy, -Dz, 400.0)
                if hit:
                    px = wx + Dx * th; py = wy + Dy * th; pz = wz - Dz * th
                    if ax == 0:
                        sgn = -1 if Dx > 0 else 1
                    elif ax == 1:
                        sgn = -1 if Dy > 0 else 1
                    else:
                        sgn = -1 if -Dz > 0 else 1
                    r, g, b, sr, sg, sb = shade_hit(mat, col, coarse, wn, ix, iy, iz, ax, sgn, px, py, pz, Lx, Ly, Lz, 0, 0, True)
                    f = min(1.0, th / 900.0)
                    hr, hg, hb = haze_col(fxp / Wd, fyp / H - 0.15)
                    refl[j, i, 0] = r * (1 - f) + hr * f; refl[j, i, 1] = g * (1 - f) + hg * f; refl[j, i, 2] = b * (1 - f) + hb * f
                else:
                    fx_ = fxp / Wd; fy_ = fyp / H
                    sg_ = np.exp(-((fx_ - 0.14) ** 2) / 0.07) * (1 - fy_) ** 1.5
                    kk = min(1.0, max(0.0, (fy_ - 0.2) / 0.8))
                    refl[j, i, 0] = 0.30 * (1 - kk) + 0.05 * kk + 1.3 * sg_
                    refl[j, i, 1] = 0.42 * (1 - kk) + 0.20 * kk + 0.85 * sg_
                    refl[j, i, 2] = 0.50 * (1 - kk) + 0.34 * kk + 0.25 * sg_
                # under-water view (slightly refracted)
                rdx = Dx * 0.75; rdy = Dy * 0.75; rdz = Dz
                rn = np.sqrt(rdx * rdx + rdy * rdy + rdz * rdz)
                rdx /= rn; rdy /= rn; rdz /= rn
                deepr = 0.004; deepg = 0.075; deepb = 0.105
                hit, th, ix, iy, iz, ax = trace(mat, coarse, wx, wy, wz - 1e-3, rdx, rdy, rdz, 80.0)
                if hit:
                    px = wx + rdx * th; py = wy + rdy * th; pz = wz + rdz * th
                    if ax == 0:
                        sgn = -1 if rdx > 0 else 1
                    elif ax == 1:
                        sgn = -1 if rdy > 0 else 1
                    else:
                        sgn = -1 if rdz > 0 else 1
                    r, g, b, sr, sg, sb = shade_hit(mat, col, coarse, wn, ix, iy, iz, ax, sgn, px, py, pz, Lx, Ly, Lz, 0, 0, False)
                    ar_ = np.exp(-0.11 * th); ag_ = np.exp(-0.035 * th); ab_ = np.exp(-0.035 * th)
                    under[j, i, 0] = r * 0.8 * ar_ + deepr * (1 - ar_)
                    under[j, i, 1] = g * 0.8 * ag_ + deepg * (1 - ag_)
                    under[j, i, 2] = b * 0.8 * ab_ + deepb * (1 - ab_)
                else:
                    under[j, i, 0] = deepr; under[j, i, 1] = deepg; under[j, i, 2] = deepb
                # sun shadow on the water
                hit, th, ix, iy, iz, ax = trace(mat, coarse, wx, wy, wz + 1e-3, Lx, Ly, Lz, 500.0)
                wsh[j, i] = 0.0 if hit else 1.0


@njit(cache=True)
def wave_grad(x, y, t, T):
    gx = 0.0; gy = 0.0
    # (amp, kappa, dirx, diry, temporal multiple, phase)
    for k in range(6):
        if k == 0:
            A = 0.10; kap = 0.55; ddx = 0.80; ddy = 0.60; m = 2.0; ph = 0.3
        elif k == 1:
            A = 0.08; kap = 0.80; ddx = -0.30; ddy = 0.95; m = 3.0; ph = 1.7
        elif k == 2:
            A = 0.05; kap = 1.30; ddx = 0.97; ddy = -0.25; m = 4.0; ph = 4.1
        elif k == 3:
            A = 0.035; kap = 1.9; ddx = 0.45; ddy = 0.89; m = 5.0; ph = 2.2
        elif k == 4:
            A = 0.025; kap = 2.7; ddx = -0.85; ddy = 0.52; m = 6.0; ph = 5.0
        else:
            A = 0.10; kap = 0.21; ddx = 0.6; ddy = -0.8; m = 1.0; ph = 0.9
        w = 6.2831853 * m / T
        c = A * kap * np.cos(kap * (ddx * x + ddy * y) - w * t + ph)
        gx += c * ddx; gy += c * ddy
    return gx, gy


@njit(cache=True)
def water_pass(H, Wd, S, cam, Lv, fogp, t, T, CR, wfrac, refl, under, wsh, shore, wake, out):
    cwx, cwy, cwz = cam[0], cam[1], cam[2]
    Rx, Ry, Rz = cam[3], cam[4], cam[5]
    Ux, Uy, Uz = cam[6], cam[7], cam[8]
    Dx, Dy, Dz = cam[9], cam[10], cam[11]
    Wl = cam[12]
    Lx, Ly, Lz = Lv[0], Lv[1], Lv[2]
    NXs, NYs = shore.shape
    for j in range(H):
        for i in range(Wd):
            wf = wfrac[j, i]
            if wf <= 0:
                continue
            fxp = i + 0.5; fyp = j + 0.5
            ox = cwx + (fxp - Wd / 2) / S * Rx + (H / 2 - fyp) / S * Ux - 600 * Dx
            oy = cwy + (fxp - Wd / 2) / S * Ry + (H / 2 - fyp) / S * Uy - 600 * Dy
            oz = cwz + (fxp - Wd / 2) / S * Rz + (H / 2 - fyp) / S * Uz - 600 * Dz
            tw_ = (oz - Wl) / (-Dz)
            wx = ox + Dx * tw_; wy = oy + Dy * tw_
            cxi = int(np.floor(wx * CR)); cyi = int(np.floor(wy * CR))
            ccx = (cxi + 0.5) / CR; ccy = (cyi + 0.5) / CR
            # local uv inside the water tile
            tu = wx * CR - cxi; tv = wy * CR - cyi
            scx = Wd / 2 + S * ((ccx - cwx) * Rx + (ccy - cwy) * Ry + (Wl - cwz) * Rz)
            scy = H / 2 - S * ((ccx - cwx) * Ux + (ccy - cwy) * Uy + (Wl - cwz) * Uz)
            gx, gy = wave_grad(ccx, ccy, t, T)
            hcell = hash3(cxi, cyi, 77)
            nx = -gx; ny = -gy; nz = 1.0
            nn = np.sqrt(nx * nx + ny * ny + 1.0)
            nx /= nn; ny /= nn; nz /= nn
            # screen offsets for reflection sampling (vertical streak bias)
            offx = (nx * Rx + ny * Ry) * 10.0 * S / 6.6
            offy = -(nx * Ux + ny * Uy) * 70.0 * S / 6.6
            si = int(scx + offx); sj = int(scy + offy)
            si = min(max(si, 0), Wd - 1); sj = min(max(sj, 0), H - 1)
            ci = int(scx); cj = int(scy)
            ci = min(max(ci, 0), Wd - 1); cj = min(max(cj, 0), H - 1)
            rr = refl[sj, si, 0]; rg = refl[sj, si, 1]; rb = refl[sj, si, 2]
            ui = min(max(int(scx + offx * 0.3), 0), Wd - 1); uj = min(max(int(scy - offy * 0.05), 0), H - 1)
            ur = under[uj, ui, 0]; ug = under[uj, ui, 1]; ub = under[uj, ui, 2]
            sh = wsh[cj, ci]
            # sunlit water glows teal; shadowed water goes ultramarine
            lit = 0.5 + 0.5 * sh
            ur = ur * lit + 0.010 * sh; ug = ug * lit + 0.045 * sh; ub = ub * lit + 0.040 * sh
            # fresnel-ish mix, modulated by wave slope
            Fr = 0.34 + 0.20 * (1 - nz) * 8.0 + 0.06 * (hcell - 0.5)
            pt = np.sin(0.043 * ccx + 0.021 * ccy + 1.3) + np.sin(-0.017 * ccx + 0.047 * ccy + 0.4) + 0.6 * np.sin(0.09 * ccx - 0.07 * ccy + 2.0)
            Fr += 0.07 * pt
            Fr = min(max(Fr, 0.12), 0.8)
            r = ur * (1 - Fr) + rr * Fr * 0.92
            g = ug * (1 - Fr) + rg * Fr * 0.95
            b = ub * (1 - Fr) + rb * Fr
            g *= 1.0 + 0.06 * pt; b *= 1.0 - 0.04 * pt
            # glitter (looping flicker)
            dn = Dx * nx + Dy * ny + Dz * nz
            Rrx = Dx - 2 * dn * nx; Rry = Dy - 2 * dn * ny; Rrz = Dz - 2 * dn * nz
            sp = max(0.0, Rrx * Lx + Rry * Ly + Rrz * Lz)
            fl = 0.5 + 0.5 * np.sin(6.2831853 * (3.0 * t / T + hcell))
            fx = fxp / Wd; fy = fyp / H
            path = np.exp(-((fx - 0.18) ** 2) / 0.10) * (0.35 + 0.65 * (1 - fy))
            gl = sh * (sp ** 5) * fl * path * 2.2
            if hash3(cxi, cyi, 5) > 0.82:
                gl *= 2.5
            r += gl * 1.6; g += gl * 1.2; b += gl * 0.6
            # foam at the shore of the turtle, breathing outward in rings
            sx_ = int(ccx); sy_ = int(ccy)
            fo = 0.0
            if sx_ >= 0 and sy_ >= 0 and sx_ < NXs and sy_ < NYs:
                sd = shore[sx_, sy_]
                if sd < 7.0:
                    ph = t / T
                    band = sd - 1.0 - 5.0 * ((ph + hash3(sx_ // 6, sy_ // 6, 3) * 0.0) % 1.0)
                    fo = max(0.0, 1.0 - sd / 1.3) * 0.55
                    fo += max(0.0, 1.0 - abs(band) / 0.6) * 0.25 * (1 - sd / 7.0)
                wk = wake[sx_, sy_]
                fo += wk
            fo *= (0.7 + 0.6 * hash3(cxi, cyi, 9))
            fo = min(fo, 1.0)
            fr_ = 0.85 * (0.45 + 0.55 * sh) + 0.25; fg_ = 0.78 * (0.45 + 0.55 * sh) + 0.25; fb_ = 0.62 * (0.45 + 0.55 * sh) + 0.32
            r = r * (1 - fo) + fr_ * fo; g = g * (1 - fo) + fg_ * fo; b = b * (1 - fo) + fb_ * fo
            # tile brushwork: per-tile tint and a soft seam
            c1 = (hash3(cxi, cyi, 13) - 0.5) * 0.30
            c2 = (hash3(cxi, cyi, 31) - 0.5) * 0.30
            vv = 0.93 + 0.14 * hash3(cxi, cyi, 21)
            e = min(min(tu, 1 - tu), min(tv, 1 - tv))
            if e < 0.06:
                vv *= 0.88
            r *= vv * (1 + 0.9 * c1 - 0.4 * c2); g *= vv * (1 + 0.7 * c2); b *= vv * (1 - 0.6 * c1 - 0.3 * c2)
            # atmosphere
            f = fog_amount(ccx, ccy, Wl, cwx, cwy, cwz, Dx, Dy, Dz, fogp[0], fogp[1], fogp[2])
            hr, hg, hb = haze_col(fx, fy)
            r = r * (1 - f) + hr * f; g = g * (1 - f) + hg * f; b = b * (1 - f) + hb * f
            out[j, i, 0] += r * wf; out[j, i, 1] += g * wf; out[j, i, 2] += b * wf
