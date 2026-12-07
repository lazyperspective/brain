"""Numba primitive rasterizer for the chandelier meadow.

Every primitive is a row of floats in a (N, NP) array; rows are drawn in order
(painter's algorithm) into a plane buffer of shape (H, W, 8):
    0-2 premultiplied colour, 3 alpha, 4 gloss (glitter affinity), 5-7 emission.
Shapes are signed-distance based with ~1px analytic anti-aliasing.
"""
import math
import numpy as np
from numba import njit

NP = 32
T_CAP, T_DROP, T_OCTA, T_SPEAR, T_BALL, T_RING, T_LEAF, T_GLOW, T_FLAME, T_ELL = range(1, 11)
# slots
S_TINT = 11   # 11,12,13
S_LIT = 14
S_SEED = 15
S_OPA = 16
S_GLOSS = 17
S_SPIN = 18
S_TILT = 19
S_BOIL = 20
S_BRIGHT = 21
S_MAT = 22
S_EMIT = 23   # self emission (glowing rising drops)


@njit(cache=True, fastmath=True)
def fract(x):
    return x - math.floor(x)


@njit(cache=True, fastmath=True)
def h11(x):
    return fract(math.sin(x * 12.9898 + 78.233) * 43758.5453)


@njit(cache=True, fastmath=True)
def h21(a, b):
    return fract(math.sin(a * 127.1 + b * 311.7 + 17.13) * 43758.5453)


@njit(cache=True, fastmath=True)
def spectral(h):
    # saturated rainbow, h in [0,1)
    r = 0.5 + 0.5 * math.cos(6.2831853 * (h + 0.0))
    g = 0.5 + 0.5 * math.cos(6.2831853 * (h - 0.3333))
    b = 0.5 + 0.5 * math.cos(6.2831853 * (h - 0.6667))
    # push saturation
    m = min(r, min(g, b))
    r = (r - m) * 1.35
    g = (g - m) * 1.35
    b = (b - m) * 1.35
    return r, g, b


@njit(cache=True, fastmath=True)
def smooth(e0, e1, x):
    t = (x - e0) / (e1 - e0)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return t * t * (3.0 - 2.0 * t)


@njit(cache=True, fastmath=True)
def comp(buf, y, x, r, g, b, a, gl):
    ia = 1.0 - a
    buf[y, x, 0] = buf[y, x, 0] * ia + r * a
    buf[y, x, 1] = buf[y, x, 1] * ia + g * a
    buf[y, x, 2] = buf[y, x, 2] * ia + b * a
    buf[y, x, 3] = buf[y, x, 3] * ia + a
    buf[y, x, 4] = buf[y, x, 4] * ia + gl * a
    # emission behind glass is partly hidden
    k = 1.0 - 0.55 * a
    buf[y, x, 5] *= k
    buf[y, x, 6] *= k
    buf[y, x, 7] *= k


@njit(cache=True, fastmath=True)
def lobe(rx, ry, rz, lx, ly, lz, p):
    d = rx * lx + ry * ly + rz * lz
    if d <= 0.0:
        return 0.0
    return d ** p


@njit(cache=True, fastmath=True)
def envflash(rx, ry, rz, seed):
    """environment made of many small random lights: a facet whose reflection
    vector lands in a 'lit' cell flashes. Swinging rotates r across cells."""
    cx = math.floor(rx * 4.5 + 20.0)
    cy = math.floor(ry * 4.5 + 20.0)
    v = h21(cx + seed * 0.0, cy)
    if v < 0.66:
        return 0.0, 0.0
    k = (v - 0.66) / 0.34
    return k * k, h21(cx + 7.1, cy + 3.3)


@njit(cache=True, fastmath=True)
def crystal(nx, ny, nz, tr, tg, tb, lit, fr, hue, bright, out, body_k, fscale=1.0):
    """Cut-crystal shading for a facet with normal n (view space, z to viewer)."""
    rx = 2.0 * nz * nx
    ry = 2.0 * nz * ny
    rz = 2.0 * nz * nz - 1.0
    # body: near black, tinted, thicker glass toward the silhouette
    g = 1.0 - nz
    body = body_k * (0.02 + 0.07 * fr + 0.5 * g * g)
    R = tr * body
    G = tg * body
    B = tb * body
    # coherent key lights with dispersion
    for c in range(3):
        dl = (c - 1) * 0.06
        lx = -0.42 + dl
        ly = -0.62 - dl * 0.5
        lz = 0.66
        n = math.sqrt(lx * lx + ly * ly + lz * lz)
        s1 = lobe(rx, ry, rz, lx / n, ly / n, lz / n, 90.0) * 1.3
        lx = 0.08 + dl
        ly = -0.86
        lz = 0.5 + dl
        n = math.sqrt(lx * lx + ly * ly + lz * lz)
        s2 = lobe(rx, ry, rz, lx / n, ly / n, lz / n, 40.0) * (0.15 + 2.4 * lit)
        lx = 0.62 - dl
        ly = -0.22
        lz = 0.75
        n = math.sqrt(lx * lx + ly * ly + lz * lz)
        s3 = lobe(rx, ry, rz, lx / n, ly / n, lz / n, 120.0) * 0.9
        if c == 0:
            R += s1 * 0.85 + s2 * 1.0 + s3 * 0.9
        elif c == 1:
            G += s1 * 0.92 + s2 * 0.75 + s3 * 0.88
        else:
            B += s1 * 1.05 + s2 * 0.42 + s3 * 1.0
    # random environment flashes (white or spectral fire)
    fk, fh = envflash(rx, ry, rz, 0.0)
    if fk > 0.0:
        amp = fk * (0.45 + 1.1 * lit) * (0.5 + fr) * fscale
        if fh > 0.55:
            sr, sg, sb = spectral(fract(hue + fh * 2.7))
            # coloured glass pulls fire toward its tint
            R += amp * (sr * 0.6 + tr * 0.5)
            G += amp * (sg * 0.6 + tg * 0.5)
            B += amp * (sb * 0.6 + tb * 0.5)
        else:
            R += amp * (0.75 + 0.25 * tr)
            G += amp * (0.75 + 0.25 * tg)
            B += amp * (0.8 + 0.2 * tb)
    # refractive fire through the facet: spectral, mostly from candles
    tx = -1.7 * nx
    ty = -1.7 * ny
    tz = nz
    n = math.sqrt(tx * tx + ty * ty + tz * tz)
    tx /= n
    ty /= n
    tz /= n
    fi = lobe(tx, ty, tz, 0.05, -0.8, 0.6, 14.0) * (0.05 + 1.0 * lit)
    fi *= fr * fr * fr
    hh = fract(hue + fr * 0.9 + 0.8 * (tx * 1.7 + ty * 1.1))
    fr_, fg_, fb_ = spectral(hh)
    R += fi * (fr_ * 0.6 + tr * 0.4)
    G += fi * (fg_ * 0.6 + tg * 0.4)
    B += fi * (fb_ * 0.6 + tb * 0.4)
    out[0] = R * bright
    out[1] = G * bright
    out[2] = B * bright


@njit(cache=True, fastmath=True)
def brass(nx, ny, nz, lit, mat, out):
    rx = 2.0 * nz * nx
    ry = 2.0 * nz * ny
    rz = 2.0 * nz * nz - 1.0
    if mat == 1:  # wax
        dif = max(0.0, -0.42 * nx - 0.62 * ny + 0.66 * nz)
        w = 0.1 + 0.25 * dif
        out[0] = 0.9 * w + 0.55 * lit
        out[1] = 0.78 * w + 0.36 * lit
        out[2] = 0.6 * w + 0.16 * lit
        return
    br, bg, bb = 0.95, 0.66, 0.28
    # metal: reflection of a dark world with a warm glowing horizon band and sharp lights
    band = math.exp(-((ry - 0.2) * 3.0) ** 2) * (0.3 + 0.7 * lit)
    sky = 0.1 + 0.08 * max(0.0, -ry) + 0.1 * lit
    s = lobe(rx, ry, rz, -0.42, -0.62, 0.66, 60.0) * 0.9
    s += lobe(rx, ry, rz, 0.093, -0.86, 0.5, 30.0) * (0.15 + 1.8 * lit)
    s += lobe(rx, ry, rz, 0.63, -0.2, 0.75, 80.0) * 0.6
    e = sky + band
    out[0] = br * e + s * 1.0
    out[1] = bg * e + s * 0.82
    out[2] = bb * e + s * 0.52


@njit(cache=True, fastmath=True)
def sd_uneven(px, py, r1, r2, h):
    # iq uneven capsule: r1 at origin, r2 at (0,h), y up
    px = abs(px)
    b = (r1 - r2) / h
    a = math.sqrt(max(1e-6, 1.0 - b * b))
    k = -b * px + a * py
    if k < 0.0:
        return math.sqrt(px * px + py * py) - r1, 0
    if k > a * h:
        return math.sqrt(px * px + (py - h) * (py - h)) - r2, 2
    return a * px + b * py - r1, 1


@njit(cache=True, fastmath=True)
def sd_oct(px, py, r):
    kx, ky, kz = -0.9238795325, 0.3826834323, 0.4142135623
    px = abs(px)
    py = abs(py)
    d = min(kx * px + ky * py, 0.0)
    px -= 2.0 * d * kx
    py -= 2.0 * d * ky
    d = min(-kx * px + ky * py, 0.0)
    px -= 2.0 * d * (-kx)
    py -= 2.0 * d * ky
    cx = min(max(px, -kz * r), kz * r)
    px -= cx
    py -= r
    l = math.sqrt(px * px + py * py)
    return l if py > 0 else -l


@njit(cache=True, fastmath=True)
def raster(buf, P, ss, frame_seed):
    H = buf.shape[0]
    W = buf.shape[1]
    out = np.zeros(3)
    for i in range(P.shape[0]):
        p = P[i]
        typ = int(p[0])
        tr, tg, tb = p[S_TINT], p[S_TINT + 1], p[S_TINT + 2]
        lit = p[S_LIT]
        seed = p[S_SEED]
        opa = p[S_OPA]
        gls = p[S_GLOSS]
        spin = p[S_SPIN]
        tilt = p[S_TILT]
        boil = p[S_BOIL]
        bright = p[S_BRIGHT]
        mat = int(p[S_MAT])
        emit = p[S_EMIT]
        aa = 1.0  # one pixel at buffer resolution
        if typ == T_CAP or typ == T_RING or typ == T_ELL:
            if typ == T_CAP:
                x0, y0, x1, y1 = p[1] * ss, p[2] * ss, p[3] * ss, p[4] * ss
                r0, r1 = p[5] * ss, p[6] * ss
                rm = max(r0, r1) + 2
                bx0, bx1 = min(x0, x1) - rm, max(x0, x1) + rm
                by0, by1 = min(y0, y1) - rm, max(y0, y1) + rm
            elif typ == T_RING:
                cx, cy, ang = p[1] * ss, p[2] * ss, p[3]
                ha, hb, th = p[4] * ss, p[5] * ss, p[6] * ss
                rm = ha + hb + th + 2
                bx0, bx1, by0, by1 = cx - rm, cx + rm, cy - rm, cy + rm
                ca, sa = math.cos(ang), math.sin(ang)
            else:
                cx, cy, ang = p[1] * ss, p[2] * ss, p[3]
                ea, eb = p[4] * ss, p[5] * ss
                rm = max(ea, eb) + 2
                bx0, bx1, by0, by1 = cx - rm, cx + rm, cy - rm, cy + rm
                ca, sa = math.cos(ang), math.sin(ang)
            ix0 = max(0, int(bx0))
            ix1 = min(W, int(bx1) + 1)
            iy0 = max(0, int(by0))
            iy1 = min(H, int(by1) + 1)
            for y in range(iy0, iy1):
                fy = y + 0.5
                for x in range(ix0, ix1):
                    fx = x + 0.5
                    if typ == T_CAP:
                        pax, pay = fx - x0, fy - y0
                        bax, bay = x1 - x0, y1 - y0
                        bb = bax * bax + bay * bay + 1e-9
                        h = (pax * bax + pay * bay) / bb
                        if h < 0.0:
                            h = 0.0
                        elif h > 1.0:
                            h = 1.0
                        qx, qy = pax - bax * h, pay - bay * h
                        r = r0 + (r1 - r0) * h
                        dist = math.sqrt(qx * qx + qy * qy)
                        d = dist - r
                        if d > aa:
                            continue
                        rr = max(r, 0.3)
                        s = min(dist / rr, 0.999)
                        gx, gy = qx / (dist + 1e-9), qy / (dist + 1e-9)
                    elif typ == T_RING:
                        lx = (fx - cx) * ca + (fy - cy) * sa
                        ly = -(fx - cx) * sa + (fy - cy) * ca
                        sx = min(max(lx, -ha), ha)
                        qx, qy = lx - sx, ly
                        dc = math.sqrt(qx * qx + qy * qy) + 1e-9
                        e = dc - hb
                        d = abs(e) - th
                        if d > aa:
                            continue
                        s = min(abs(e) / max(th, 0.3), 0.999)
                        sg = 1.0 if e > 0 else -1.0
                        ux, uy = qx / dc * sg, qy / dc * sg
                        gx = ux * ca - uy * sa
                        gy = ux * sa + uy * ca
                    else:
                        lx = (fx - cx) * ca + (fy - cy) * sa
                        ly = -(fx - cx) * sa + (fy - cy) * ca
                        q = math.sqrt((lx / ea) ** 2 + (ly / eb) ** 2)
                        d = (q - 1.0) * min(ea, eb)
                        if d > aa:
                            continue
                        s = min(q, 0.999) * 0.85
                        gx = (lx * ca - ly * sa) / (q * ea + 1e-9)
                        gy = (lx * sa + ly * ca) / (q * eb + 1e-9)
                        gl = math.sqrt(gx * gx + gy * gy) + 1e-9
                        gx /= gl
                        gy /= gl
                    cov = 0.5 - d / aa
                    if cov <= 0.0:
                        continue
                    if cov > 1.0:
                        cov = 1.0
                    nz = math.sqrt(1.0 - s * s)
                    nx, ny = gx * s, gy * s
                    brass(nx, ny, nz, lit, mat, out)
                    a = cov * opa
                    comp(buf, y, x, out[0] * bright, out[1] * bright, out[2] * bright, a, gls)
            continue

        if typ == T_GLOW:
            cx, cy, sig, inten = p[1] * ss, p[2] * ss, p[3] * ss, p[4]
            rm = sig * 3.2
            ix0 = max(0, int(cx - rm))
            ix1 = min(W, int(cx + rm) + 1)
            iy0 = max(0, int(cy - rm))
            iy1 = min(H, int(cy + rm) + 1)
            inv = 1.0 / (2.0 * sig * sig)
            for y in range(iy0, iy1):
                dy = y + 0.5 - cy
                for x in range(ix0, ix1):
                    dx = x + 0.5 - cx
                    e = math.exp(-(dx * dx + dy * dy) * inv) * inten
                    buf[y, x, 5] += tr * e
                    buf[y, x, 6] += tg * e
                    buf[y, x, 7] += tb * e
            continue

        if typ == T_FLAME:
            cx, cy, ang, fh, fw = p[1] * ss, p[2] * ss, p[3], p[4] * ss, p[5] * ss
            rm = fh + fw + 2
            ix0 = max(0, int(cx - rm))
            ix1 = min(W, int(cx + rm) + 1)
            iy0 = max(0, int(cy - rm))
            iy1 = min(H, int(cy + rm) + 1)
            ca, sa = math.cos(ang), math.sin(ang)
            for y in range(iy0, iy1):
                for x in range(ix0, ix1):
                    dx = x + 0.5 - cx
                    dy = y + 0.5 - cy
                    lx = dx * ca + dy * sa
                    ly = -dx * sa + dy * ca
                    # flame body centre slightly above base, tip upward
                    d, reg = sd_uneven(lx, -(ly + fw * 0.2), fw, fw * 0.08, fh)
                    if d > fw:
                        continue
                    core = smooth(fw * 0.6, -fw * 0.7, d)
                    edge = smooth(fw * 0.9, -fw * 0.1, d)
                    # blue base
                    bl = smooth(fw * 0.2, -fw * 1.2, ly + fw * 0.6) * 0.0
                    e1 = edge * lit
                    e2 = core * lit
                    buf[y, x, 5] += e1 * 1.4 * tr + e2 * 1.6
                    buf[y, x, 6] += e1 * 0.75 * tg + e2 * 1.45
                    buf[y, x, 7] += e1 * 0.25 * tb + e2 * 1.1 + bl
            continue

        # ---------------- crystal shapes ----------------
        if typ == T_DROP:
            cx, cy, ang = p[1] * ss, p[2] * ss, p[3]
            R, L, rt = p[4] * ss, p[5] * ss, p[6] * ss
            nf = int(p[7])
            rm = R + L + 2
        elif typ == T_OCTA:
            cx, cy, R, ang = p[1] * ss, p[2] * ss, p[3] * ss, p[4]
            rm = R * 1.1 + 2
        elif typ == T_SPEAR:
            cx, cy, ang = p[1] * ss, p[2] * ss, p[3]
            sw, sl = p[4] * ss, p[5] * ss
            rm = sl + sw + 2
        elif typ == T_BALL:
            cx, cy, R = p[1] * ss, p[2] * ss, p[3] * ss
            ang = 0.0
            rm = R + 2
        elif typ == T_LEAF:
            cx, cy, ang = p[1] * ss, p[2] * ss, p[3]
            LL, LW, bend = p[4] * ss, p[5] * ss, p[6]
            nf = int(p[7])
            rm = LL + LW + abs(bend) * LL + 2
        else:
            continue
        ca, sa = math.cos(ang), math.sin(ang)
        ix0 = max(0, int(cx - rm))
        ix1 = min(W, int(cx + rm) + 1)
        iy0 = max(0, int(cy - rm))
        iy1 = min(H, int(cy + rm) + 1)
        for y in range(iy0, iy1):
            for x in range(ix0, ix1):
                dx = x + 0.5 - cx
                dy = y + 0.5 - cy
                # local frame: u across, w "down" along axis
                u = dx * ca + dy * sa
                w = -dx * sa + dy * ca
                edge_line = 0.0
                if typ == T_DROP:
                    d, reg = sd_uneven(u, -w, R, rt, L)
                    if d > aa:
                        continue
                    if reg == 0 or w > 0:
                        rho = math.sqrt(u * u + w * w) / R
                        phi = math.atan2(u, w) + spin
                        band = 0 if rho < 0.38 else (1 if rho < 0.74 else 2)
                        sec = 6.2831853 / nf
                        off = 0.5 * sec if band == 1 else 0.0
                        k = math.floor((phi + off) / sec)
                        pc = (k + 0.5) * sec - off
                        rc = 0.0 if band == 0 else (0.56 if band == 1 else 0.86)
                        fid = k * 7.0 + band * 31.0
                        if band == 0:
                            nx, ny, nz = 0.0, 0.0, 1.0
                        else:
                            sphi = math.sin(pc - spin)
                            cphi = math.cos(pc - spin)
                            nx = sphi * rc
                            ny = cphi * rc
                            nz = math.sqrt(1.0 - rc * rc)
                        # facet edge distance
                        pr = rho * R
                        da = (phi + off) / sec
                        da = abs(da - math.floor(da + 0.5)) * sec
                        el = pr * da if band > 0 else 99.0
                        eb = min(abs(rho - 0.38), abs(rho - 0.74)) * R * 1.6
                        edge_line = smooth(0.9, 0.0, min(el, eb))
                    else:
                        # tip region: long kite facets
                        tt = -w / L  # 0 at body centre, 1 at tip
                        side = 1.0 if u > 0 else -1.0
                        seg = math.floor(tt * 3.0)
                        fid = 100.0 + side * 3.0 + seg
                        nx = side * 0.62
                        ny = -0.35 + 0.12 * seg
                        nz = math.sqrt(max(0.05, 1.0 - nx * nx - ny * ny))
                        # rotate normal by twist
                        nx *= math.cos(spin * 0.5) + 0.3
                        el = abs(u)
                        eb = abs(tt * 3.0 - math.floor(tt * 3.0 + 0.5)) * L / 3.0
                        edge_line = smooth(1.0, 0.0, min(el, eb))
                elif typ == T_OCTA:
                    d = sd_oct(u, w, R)
                    if d > aa:
                        continue
                    di = sd_oct(u, w, R * 0.48)
                    if di < 0:
                        nx, ny, nz = 0.0, 0.0, 1.0
                        fid = 0.0
                    else:
                        phi = math.atan2(w, u)
                        k = math.floor(phi / 0.785398 + 0.5)
                        pc = k * 0.785398
                        nx = math.cos(pc) * 0.62
                        ny = math.sin(pc) * 0.62
                        nz = 0.78
                        fid = k + 3.0
                        da = phi / 0.785398 + 0.5
                        da = abs(da - math.floor(da + 0.5)) * 0.785398 * math.sqrt(u * u + w * w)
                        edge_line = smooth(0.9, 0.0, da)
                    edge_line = max(edge_line, smooth(0.9, 0.0, abs(di)))
                elif typ == T_SPEAR:
                    # pointed hexagonal prism, axis along w
                    aw = abs(w)
                    tip = sl * 0.3
                    prof = sw * min(1.0, max(0.0, (sl - aw) / tip))
                    d = max(abs(u) - prof, aw - sl) * 0.85
                    if d > aa:
                        continue
                    side = 1.0 if u > 0 else -1.0
                    center = abs(u) < prof * 0.38
                    seg = 0 if w < -(sl - tip) else (2 if w > (sl - tip) else 1)
                    fid = side * 5.0 + seg * 11.0 + (7.0 if center else 0.0)
                    if center:
                        nx = 0.0
                    else:
                        nx = side * 0.7
                    ny = (-0.55 if seg == 0 else (0.55 if seg == 2 else 0.0))
                    nz = math.sqrt(max(0.05, 1.0 - nx * nx - ny * ny))
                    cs = math.cos(spin)
                    nx = nx * cs
                    el = abs(abs(u) - prof * 0.38)
                    eb = min(abs(aw - (sl - tip)), 99.0)
                    edge_line = smooth(0.9, 0.0, min(el, eb))
                elif typ == T_BALL:
                    rr = math.sqrt(u * u + w * w)
                    d = rr - R
                    if d > aa:
                        continue
                    # faceted sphere: quantize latitude/longitude
                    sx = u / R
                    sy = w / R
                    s2 = sx * sx + sy * sy
                    if s2 > 0.999:
                        s2 = 0.999
                    sz = math.sqrt(1.0 - s2)
                    lat = math.asin(max(-1.0, min(1.0, sy)))
                    lon = math.atan2(sx, sz) + spin
                    nl = 4.0
                    li = math.floor(lat / 3.14159 * nl + 0.5)
                    lo = math.floor(lon / 3.14159 * nl * 1.2 + 0.5 * (li % 2))
                    lat_c = li * 3.14159 / nl
                    lon_c = (lo - 0.5 * (li % 2)) * 3.14159 / (nl * 1.2) - spin
                    nx = math.cos(lat_c) * math.sin(lon_c)
                    ny = math.sin(lat_c)
                    nz = math.cos(lat_c) * math.cos(lon_c)
                    fid = li * 13.0 + lo
                    a1 = lat / 3.14159 * nl + 0.5
                    a1 = abs(a1 - math.floor(a1 + 0.5)) * R * 3.14159 / nl
                    a2 = lon / 3.14159 * nl * 1.2 + 0.5 * (li % 2) + 0.5
                    a2 = abs(a2 - math.floor(a2 + 0.5)) * R * sz * 3.14159 / (nl * 1.2)
                    edge_line = smooth(0.9, 0.0, min(a1, a2)) * sz
                else:  # LEAF, base at (cx,cy), grows along -w (upward when ang=0)
                    v = -w
                    if v < -1 or v > LL + 1:
                        continue
                    t = max(0.0, min(1.0, v / LL))
                    uc = bend * t * t * LL
                    uu = u - uc
                    hw = LW * (math.sin(3.14159 * t) ** 0.75) * (1.0 - 0.35 * t)
                    d = max(abs(uu) - hw, max(-v, v - LL))
                    if d > aa:
                        continue
                    side = 1.0 if uu > 0 else -1.0
                    rel = abs(uu) / (hw + 1e-6)
                    cut = t * nf + rel * 1.3
                    seg = math.floor(cut)
                    cut2 = rel * 2.0 - t * nf * 0.5
                    seg2 = math.floor(cut2)
                    fid = seg * 2.0 + (1.0 if side > 0 else 0.0) + seg2 * 37.0
                    rf = h21(seed + fid, 3.1)
                    tilt_s = 0.2 + 0.5 * rf * (0.4 + rel)
                    lnx = side * tilt_s
                    lny = -0.35 + 0.7 * h21(seed + fid, 7.7)
                    # rotate to screen frame
                    nx = lnx * ca - lny * sa
                    ny = lnx * sa + lny * ca
                    nz = math.sqrt(max(0.05, 1.0 - lnx * lnx - lny * lny))
                    el = abs(cut - math.floor(cut + 0.5)) * LL / max(nf, 1) * 0.8
                    el2 = abs(cut2 - math.floor(cut2 + 0.5)) * hw * 0.5
                    em = abs(uu)
                    margin = -d
                    edge_line = max(smooth(0.8, 0.0, min(min(el, el2), em)) * 0.6, smooth(1.3, 0.0, margin) * 1.2)
                    nx, ny = nx, ny
                    # leaves use tint for hue, iridescent via normal
                cov = 0.5 - d / aa
                if cov <= 0.0:
                    continue
                if cov > 1.0:
                    cov = 1.0
                if typ != T_LEAF and typ != T_BALL and typ != T_OCTA:
                    # rotate local normal into screen frame (drop/spear axes)
                    nx2 = nx * ca - ny * sa
                    ny2 = nx * sa + ny * ca
                    nx, ny = nx2, ny2
                elif typ == T_OCTA:
                    nx2 = nx * ca - ny * sa
                    ny2 = nx * sa + ny * ca
                    nx, ny = nx2, ny2
                # tilt: in-plane rotation of normals (swing makes facets flash)
                if tilt != 0.0:
                    ct, st = math.cos(tilt), math.sin(tilt)
                    nx2 = nx * ct - ny * st
                    ny2 = nx * st + ny * ct
                    nx, ny = nx2, ny2
                fr = h21(seed * 1.31 + fid, 5.3)
                fb = h21(seed + fid * 1.7, boil)
                fr = fr * 0.8 + fb * 0.2
                hue = fract(seed * 0.173 + fid * 0.0917)
                # per-facet normal jitter: real cuts are never perfectly regular
                jx = (h21(seed + fid, 1.1) - 0.5) * 0.3
                jy = (h21(seed + fid, 2.3) - 0.5) * 0.3
                nx += jx
                ny += jy
                nn = math.sqrt(nx * nx + ny * ny + nz * nz)
                nx /= nn
                ny /= nn
                nz /= nn
                # silhouette rim: thin light line on the lit side, Fresnel
                rim = smooth(1.6, 0.0, -d)
                if typ == T_LEAF:
                    # iridescent glass leaf: tint hue drifts gently with facet angle
                    sh = (nx * 0.5 + ny * 0.3) * 0.5 + (fr - 0.5) * 0.25
                    lr = tr * (1.0 - 0.5 * max(0.0, sh)) + 0.1 * max(0.0, sh)
                    lg = tg * (1.0 - 0.2 * abs(sh))
                    lb = tb * (1.0 + 0.6 * max(0.0, -sh)) + 0.1 * max(0.0, -sh)
                    crystal(nx, ny, nz, lr, lg, lb, lit, fr, hue, bright, out, 2.6)
                else:
                    crystal(nx, ny, nz, tr, tg, tb, lit, fr, hue, bright, out, 1.0 + 2.2 * (max(tr, max(tg, tb)) - min(tr, min(tg, tb))), 0.45 if typ == T_BALL else 1.0)
                el = edge_line * (0.07 + 0.22 * lit) * bright * (0.4 + 1.2 * fr)
                el += rim * (0.12 + 0.3 * lit) * bright
                r_ = out[0] + el * (0.6 + 0.4 * tr) + emit * (1.0 + tr) * 0.5
                g_ = out[1] + el * (0.6 + 0.4 * tg) + emit * (1.0 + tg) * 0.5
                b_ = out[2] + el * (0.65 + 0.4 * tb) + emit * (1.0 + tb) * 0.5
                comp(buf, y, x, r_, g_, b_, cov * opa, gls)
    return 0


@njit(cache=True, fastmath=True)
def splat_sparkles(img, S, flare_rot):
    """Additive star-filter sparkles. S rows: x, y, bright, r, g, b, core_sigma,
    halo_sigma, flare_len, npts, rot, halo_amp."""
    H = img.shape[0]
    W = img.shape[1]
    for i in range(S.shape[0]):
        x0, y0, b = S[i, 0], S[i, 1], S[i, 2]
        cr, cg, cb = S[i, 3], S[i, 4], S[i, 5]
        cs, hs, fl = S[i, 6], S[i, 7], S[i, 8]
        npts = int(S[i, 9])
        rot = S[i, 10]
        ha = S[i, 11]
        # core + halo
        rm = max(cs * 3.0, hs * 3.0) + 1
        ix0 = max(0, int(x0 - rm))
        ix1 = min(W, int(x0 + rm) + 2)
        iy0 = max(0, int(y0 - rm))
        iy1 = min(H, int(y0 + rm) + 2)
        ic = 1.0 / (2 * cs * cs)
        ih = 1.0 / (2 * hs * hs) if hs > 0 else 0.0
        for y in range(iy0, iy1):
            dy = y + 0.5 - y0
            for x in range(ix0, ix1):
                dx = x + 0.5 - x0
                r2 = dx * dx + dy * dy
                e = math.exp(-r2 * ic) * b
                eh = math.exp(-r2 * ih) * b * ha if hs > 0 else 0.0
                # core whiter than halo; halo has faint chromatic fringe (blue outer)
                img[y, x, 0] += e * (0.55 + 0.45 * cr) + eh * cr * 0.9
                img[y, x, 1] += e * (0.55 + 0.45 * cg) + eh * cg * 0.9
                img[y, x, 2] += e * (0.55 + 0.45 * cb) + eh * (cb * 0.9 + 0.12)
        if fl <= 0.5 or npts == 0:
            continue
        for k in range(npts):
            a = rot + k * 6.2831853 / npts
            # 8-point: diagonals shorter
            lmul = 1.0
            if npts == 8 and (k % 2 == 1):
                lmul = 0.45
            ux, uy = math.cos(a), math.sin(a)
            for c in range(3):
                Lc = fl * lmul * (1.12 if c == 0 else (1.0 if c == 1 else 0.86))
                col = cr if c == 0 else (cg if c == 1 else cb)
                col = 0.45 + 0.55 * col
                ns = int(Lc * 1.5) + 1
                for j in range(1, ns):
                    s = j / 1.5
                    if s >= Lc:
                        break
                    q = s / Lc
                    inten = b * 0.55 * col * (1.0 - q) * (1.0 - q) * (0.35 + 0.65 * math.exp(-4.0 * q)) / 1.5
                    px = x0 + ux * s - 0.5
                    py = y0 + uy * s - 0.5
                    ixx = int(math.floor(px))
                    iyy = int(math.floor(py))
                    fx = px - ixx
                    fy = py - iyy
                    if ixx < 0 or iyy < 0 or ixx + 1 >= W or iyy + 1 >= H:
                        continue
                    img[iyy, ixx, c] += inten * (1 - fx) * (1 - fy)
                    img[iyy, ixx + 1, c] += inten * fx * (1 - fy)
                    img[iyy + 1, ixx, c] += inten * (1 - fx) * fy
                    img[iyy + 1, ixx + 1, c] += inten * fx * fy
    return 0


@njit(cache=True, fastmath=True)
def splat_bokeh(img, B):
    """Large soft discs: x, y, radius, r, g, b, amp, rim, soft."""
    H = img.shape[0]
    W = img.shape[1]
    for i in range(B.shape[0]):
        x0, y0, R = B[i, 0], B[i, 1], B[i, 2]
        cr, cg, cb, amp, rim, soft = B[i, 3], B[i, 4], B[i, 5], B[i, 6], B[i, 7], B[i, 8]
        rm = R + soft * 2 + 2
        ix0 = max(0, int(x0 - rm))
        ix1 = min(W, int(x0 + rm) + 1)
        iy0 = max(0, int(y0 - rm))
        iy1 = min(H, int(y0 + rm) + 1)
        for y in range(iy0, iy1):
            dy = y + 0.5 - y0
            for x in range(ix0, ix1):
                dx = x + 0.5 - x0
                r = math.sqrt(dx * dx + dy * dy)
                cov = smooth(R + soft, R - soft, r)
                if cov <= 0:
                    continue
                rr = r / R
                prof = 0.55 + 0.45 * rr * rr + rim * smooth(0.7, 1.0, rr) * smooth(1.08, 0.95, rr)
                # onion-ring texture, faint
                prof *= 0.92 + 0.08 * math.cos(rr * 23.0 + i)
                e = cov * prof * amp
                img[y, x, 0] += cr * e
                img[y, x, 1] += cg * e
                img[y, x, 2] += cb * e
    return 0
