"""tracer.py -- the machine's eye: one ray per pixel through a stack of solid parts cut from glyphs, lit by glyphs.

A watch movement is a stack of flat parts: plate, wheels, bridges, balance, each a slab of metal between two heights.
Every part is a 2D signed distance field (in millimetres, in the part's own turning frame) swept between its bottom
and top: a wheel's teeth are capital letters standing on its rim, its face is a spiral of code in relief, a bridge is
brushed steel engraved with whole lines of this program.  A ray is intersected with each slab it passes (top face
first, then sphere-traced down the side walls), so extruded letters have real walls, real silhouettes and real
parallax.  Edges are anti-aliased analytically from the distance field and the pixel's footprint, never sampled.

Light comes only from the studio (studio.py): softboxes, strips and a ring whose faces are rows of code, looked up in
the reflected direction with a cone as wide as the surface is rough.  Shading is physically based: Schlick Fresnel
on metal F0s (gold, rhodium, steel, blued steel), roughness from the finish (polished bevels, frosted floors, Geneva
stripes, perlage), anisotropy along the brushing of every machined surface, and three soft visibility rays per pixel
(reflection, ambient, key light) marched through the parts above, which give contact shadows, ambient occlusion and the
dark reflections of a gear seen under its bridge.  Ruby jewels are dielectric glass with Beer-Lambert absorption and
an inner glow.  Fast parts (the balance and its hairspring) are sampled at several instants across the shutter, so
their motion blur is per glyph and exact.
"""
import math
import numpy as np
from numba import njit, prange

from .glyphs import RES, TW, TH, BASE, CELL_W, CELL_H

# ---- part types ------------------------------------------------------------------------------------------------------
PLATE, WHEEL, BRIDGE, BALANCE, SPRING, JEWEL, SCREW = 0, 1, 2, 3, 4, 5, 6
# ---- common parameters (PF columns) ----------------------------------------------------------------------------------
CX, CY, ZT, THK, RB, BEV, MAT, MEM, MREL, MLAY, MR0, MSTEP, ROUGH, ANISO, GLOWP = range(15)
P0 = 16                                   # type-specific parameters start here
# ---- materials ------------------------------------------------------------------------------------------------------
GOLD, RHODIUM, STEEL, BLUED, RUBY, PLATED = 0, 1, 2, 3, 4, 5
# ---- micro-finish layouts (the tiny text every machined surface is made of) ------------------------------------------
LAY_NONE, LAY_RINGS, LAY_SPIRAL, LAY_SUNRAY, LAY_PERLAGE, LAY_STRIPES = 0, 1, 2, 3, 4, 5
# ---- light types ----------------------------------------------------------------------------------------------------
L_RECT, L_RING = 0, 1
TAU = 2.0 * math.pi
BIG = 1e9
AVG_INK = 0.30                            # mean ink coverage of a cell of code: what unresolved micro text averages to


# =====================================================================================================================
# glyph fields
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def gsd(SD, GX, GY, w, c, u, v):
    """signed distance (em) to character c at cell coordinates (u along the baseline, v down from the cell top), with
    its gradient d/du, d/dv; the empty glyph is far away"""
    if c <= 0:
        return 0.35, 0.0, 0.0
    x = u * RES - 0.5
    y = v * RES - 0.5
    if x < 0.0: x = 0.0
    if y < 0.0: y = 0.0
    if x > TW - 1.001: x = TW - 1.001
    if y > TH - 1.001: y = TH - 1.001
    ix = int(x); iy = int(y); fx = x - ix; fy = y - iy
    a = SD[w, c, iy, ix]; b = SD[w, c, iy, ix + 1]; cc = SD[w, c, iy + 1, ix]; d = SD[w, c, iy + 1, ix + 1]
    s = (a * (1 - fx) + b * fx) * (1 - fy) + (cc * (1 - fx) + d * fx) * fy
    a = GX[w, c, iy, ix]; b = GX[w, c, iy, ix + 1]; cc = GX[w, c, iy + 1, ix]; d = GX[w, c, iy + 1, ix + 1]
    gu = (a * (1 - fx) + b * fx) * (1 - fy) + (cc * (1 - fx) + d * fx) * fy
    a = GY[w, c, iy, ix]; b = GY[w, c, iy, ix + 1]; cc = GY[w, c, iy + 1, ix]; d = GY[w, c, iy + 1, ix + 1]
    gv = (a * (1 - fx) + b * fx) * (1 - fy) + (cc * (1 - fx) + d * fx) * fy
    return s, gu, gv


@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def smin(a, b, k):
    if k <= 0.0:
        return min(a, b)
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def sd_capsule(x, y, ax, ay, bx, by, r0, r1):
    """tapered capsule from a (radius r0) to b (radius r1)"""
    px = x - ax; py = y - ay; dx = bx - ax; dy = by - ay
    L2 = dx * dx + dy * dy
    h = 0.0
    if L2 > 1e-12:
        h = (px * dx + py * dy) / L2
        if h < 0.0: h = 0.0
        if h > 1.0: h = 1.0
    qx = px - dx * h; qy = py - dy * h
    return math.sqrt(qx * qx + qy * qy) - (r0 + (r1 - r0) * h)


@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def wrap(i, n):
    i = i % n
    return i + n if i < 0 else i


# =====================================================================================================================
# part shapes: 2D signed distance in the part's own frame (mm).  Returns sd and a region code for the shader.
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True)
def ring_glyph(SD, GX, GY, STREAM, off, x, y, r_base, em, n, weight, sparse):
    """a ring of n letters standing on radius r_base, feet on the rim, heads outward: a wheel's teeth or a balance's
    screws.  Returns the distance in mm (BIG outside every cell)."""
    r = math.sqrt(x * x + y * y)
    th = math.atan2(y, x)
    dth = TAU / n
    k = math.floor(th / dth + 0.5)
    a = th - k * dth
    xr = r * math.cos(a); yt = r * math.sin(a)
    h = xr - r_base + 0.05 * em                      # the feet sink a hair into the rim, so letter and wheel are one
    v = BASE - h / em
    u = 0.5 * CELL_W - yt / em
    if v < 0.0 or v > CELL_H or u < 0.0 or u > CELL_W:
        # outside the cell: distance to the cell box is a safe lower bound for the march
        du = max(-u, u - CELL_W, 0.0); dv = max(-v, v - CELL_H, 0.0)
        return max(math.sqrt(du * du + dv * dv) * em, 1e-3)
    c = STREAM[wrap(off + int(k), STREAM.shape[0])]
    if sparse > 0:
        c = sparse
    s, gu, gv = gsd(SD, GX, GY, weight, c, u, v)
    return s * em


@njit(cache=True, error_model="numpy", fastmath=True)
def shape(t, i, x, y, aux, PF, PI, SD, GX, GY, TXT, CAPS):
    """signed distance (mm) of part i at local (x, y); aux carries a linked angle (the hairspring's balance)"""
    if t == PLATE:
        return math.sqrt(x * x + y * y) - PF[i, P0]
    if t == WHEEL:
        r = math.sqrt(x * x + y * y)
        rr = PF[i, P0]; ns = PF[i, P0 + 5]
        if ns > 0.5:
            body = max(r - rr, PF[i, P0 + 3] - r)                       # rim
            body = min(body, r - PF[i, P0 + 4])                          # hub
            th = math.atan2(y, x) - PF[i, P0 + 9]
            ds = TAU / ns
            a = th - math.floor(th / ds + 0.5) * ds
            along = r * math.cos(a); across = abs(r * math.sin(a))
            hw = 0.5 * PF[i, P0 + 6] * (1.0 + 0.6 * max(0.0, 1.0 - along / max(rr, 1e-6)))  # crossings flare at the hub
            sp = across - hw
            if along < 0.0: sp = BIG
            body = smin(body, sp, 0.12 * PF[i, P0 + 6])
        else:
            body = r - rr
        body = max(body, PF[i, P0 + 7] - r)                              # the arbor's hole
        if PF[i, P0 + 2] > 0.5:
            tooth = ring_glyph(SD, GX, GY, CAPS, PI[i, 6], x, y, rr, PF[i, P0 + 1], PF[i, P0 + 2], int(PF[i, P0 + 8]), 0)
            body = min(body, tooth)
        return body
    if t == BRIDGE:
        nc = int(PF[i, P0]); k = PF[i, P0 + 1]
        d = BIG
        for c in range(nc):
            b = P0 + 2 + 5 * c
            dc = sd_capsule(x, y, PF[i, b], PF[i, b + 1], PF[i, b + 2], PF[i, b + 3], PF[i, b + 4], PF[i, b + 4])
            d = smin(d, dc, k)
        nh = int(PF[i, P0 + 27])
        for c in range(nh):
            b = P0 + 28 + 3 * c
            hx = x - PF[i, b]; hy = y - PF[i, b + 1]
            d = max(d, PF[i, b + 2] - math.sqrt(hx * hx + hy * hy))
        return d
    if t == BALANCE:
        r = math.sqrt(x * x + y * y)
        ro = PF[i, P0 + 1]
        body = max(r - ro, PF[i, P0] - r)
        na = PF[i, P0 + 2]
        th = math.atan2(y, x)
        ds = TAU / na
        a = th - math.floor(th / ds + 0.5) * ds
        along = r * math.cos(a); across = abs(r * math.sin(a))
        arm = across - 0.5 * PF[i, P0 + 3]
        if along < 0.0: arm = BIG
        body = smin(body, arm, 0.25 * PF[i, P0 + 3])
        body = min(body, r - PF[i, P0 + 4])
        body = max(body, PF[i, P0 + 7] - r)
        if PF[i, P0 + 5] > 0.5:                                          # timing screws: letters on the rim
            sc = ring_glyph(SD, GX, GY, CAPS, 0, x, y, ro, PF[i, P0 + 6], PF[i, P0 + 5], 1, PI[i, 7])
            body = min(body, sc)
        return body
    if t == SPRING:
        s, _, _, _, _ = spring_field(i, x, y, aux, PF, PI, SD, GX, GY, TXT)
        return s
    if t == SCREW or t == JEWEL:
        return math.sqrt(x * x + y * y) - PF[i, P0]
    return BIG


@njit(cache=True, error_model="numpy", fastmath=True)
def spring_field(i, x, y, bal, PF, PI, SD, GX, GY, TXT):
    """the hairspring: an Archimedean spiral of code whose inner end turns with the balance and whose outer end is
    pinned, so the coils breathe.  Returns sd (mm), the letter's gradient (x, y) and its local em."""
    r0 = PF[i, P0]; pitch = PF[i, P0 + 1]; turns = PF[i, P0 + 2]; em = PF[i, P0 + 3]
    r1 = r0 + pitch * turns
    r = math.sqrt(x * x + y * y) + 1e-9
    th = math.atan2(y, x)
    f = (r - r0) / (r1 - r0)
    if f < 0.0: f = 0.0
    if f > 1.0: f = 1.0
    th = th - bal * (1.0 - f) * (1.0 - f)                    # breathing: the collet turns, the stud holds
    tcw = (-th) % TAU
    n = math.floor((r - r0) / pitch - tcw / TAU + 0.5)
    if n < 0: n = 0.0
    if n > turns - 1: n = turns - 1
    rc = r0 + pitch * (tcw / TAU + n)
    d = r - rc
    strand = abs(d) - PF[i, P0 + 4] * em                      # the strike-through that ties the letters into one blade
    phi = tcw + TAU * n
    s = r0 * phi + pitch * phi * phi / (2.0 * TAU)
    col = math.floor(s / (CELL_W * em))
    u = s / em - CELL_W * col
    v = 0.62 - d / em
    sd = strand
    gx = 0.0; gy = 0.0
    if v >= 0.0 and v <= CELL_H:
        c = TXT[wrap(PI[i, 0] + int(col), TXT.shape[0])]
        g, gu, gv = gsd(SD, GX, GY, 1, c, u, v)
        if g * em < sd:
            sd = g * em
            # u runs clockwise, v runs inward
            ct = math.cos(th); st = math.sin(th)
            gx = gu * st - gv * ct
            gy = -gu * ct - gv * st
    if gx == 0.0 and gy == 0.0:
        sg = 1.0 if d > 0 else -1.0
        gx = sg * x / r; gy = sg * y / r
    if phi < 0.0 or phi > TAU * turns:
        sd = max(sd, 0.05)
    return sd, gx, gy, em, d


# =====================================================================================================================
# the studio: lights made of rows of code
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def sbox(x, h, soft):
    """a soft-edged window: 1 inside |x| < h, 0 outside, a smooth edge `soft` wide"""
    q = (h - abs(x)) / soft + 0.5
    if q <= 0.0: return 0.0
    if q >= 1.0: return 1.0
    return q * q * (3.0 - 2.0 * q)


@njit(cache=True, error_model="numpy", fastmath=True)
def text_cov(SD, GX, GY, TXT, off, cols, x, y, row_h, w):
    """coverage of a page of code at angular coordinates (x, y), filtered by the cone half-width w (radians)"""
    em = row_h / CELL_H
    fw = w / em + 0.03
    if fw > 0.6:
        return AVG_INK
    row = math.floor(y / row_h)
    col = math.floor(x / (CELL_W * em))
    u = x / em - CELL_W * col
    v = (y - row * row_h) / em
    c = TXT[wrap(off + int(row) * cols + int(col), TXT.shape[0])]
    s, _, _ = gsd(SD, GX, GY, 0, c, u, v)
    q = 0.5 - s / fw
    if q < 0.0: q = 0.0
    if q > 1.0: q = 1.0
    k = (fw - 0.2) / 0.4
    if k < 0.0: k = 0.0
    if k > 1.0: k = 1.0
    return q * (1.0 - k) + AVG_INK * k


@njit(cache=True, error_model="numpy", fastmath=True)
def lights(Rx, Ry, Rz, w, LF, SD, GX, GY, TXT, out):
    """radiance arriving from direction R through a cone of half-width w: every studio light, plus the room"""
    # the room: a dim, cool field above, a dark floor below (the diffuse glow of all the code in the studio)
    # below the horizon a ray meets the plate, which glows with the studio it reflects
    up = Rz
    if up >= 0.0:
        amb = 0.008 + 0.014 * up
    else:
        amb = 0.008 + 0.09 * min(-up * 3.0, 1.0)
    out[0] = amb * 0.86; out[1] = amb * 0.94; out[2] = amb * 1.08
    for j in range(LF.shape[0]):
        I = LF[j, 13]
        if I <= 0.0:
            continue
        cx = LF[j, 1]; cy = LF[j, 2]; cz = LF[j, 3]
        ca = Rx * cx + Ry * cy + Rz * cz
        ax = Rx * LF[j, 4] + Ry * LF[j, 5] + Rz * LF[j, 6]
        bx = Rx * LF[j, 7] + Ry * LF[j, 8] + Rz * LF[j, 9]
        soft = LF[j, 12] + w
        if LF[j, 0] == L_RECT:
            if ca <= 0.0:
                continue
            x = math.atan2(ax, ca); y = math.atan2(bx, ca)
            win = sbox(x, LF[j, 10], soft) * sbox(y, LF[j, 11], soft)
            # a long soft tail (the GGX skirt of a real highlight), so rough metal still glows near a light
            dx = max(abs(x) - LF[j, 10], 0.0); dy = max(abs(y) - LF[j, 11], 0.0)
            tw = 0.04 + 2.5 * w
            tail = LF[j, 19] * tw * tw / (dx * dx + dy * dy + tw * tw)
            if win <= 0.0 and tail < 1e-4:
                continue
            fall = 1.0 - LF[j, 20] * (y / max(LF[j, 11], 1e-6)) ** 2      # softboxes are hottest in the middle
            tx = text_cov(SD, GX, GY, TXT, int(LF[j, 17]), int(LF[j, 18]), x + LF[j, 21], y + LF[j, 22], LF[j, 16], w) if win > 0.0 else AVG_INK
            base = LF[j, 23]
            e = I * (win * fall * (base + (1.0 - base) * tx) + tail)
        else:
            # a ring of text around the axis c, radius LF[10] (radians), half-width LF[11]
            ang = math.acos(min(max(ca, -1.0), 1.0))
            d = ang - LF[j, 10]
            win = sbox(d, LF[j, 11], soft)
            tw = 0.03 + 2.5 * w
            dd = max(abs(d) - LF[j, 11], 0.0)
            tail = LF[j, 19] * tw * tw / (dd * dd + tw * tw)
            if win <= 0.0 and tail < 1e-4:
                continue
            az = math.atan2(bx, ax)
            tx = text_cov(SD, GX, GY, TXT, int(LF[j, 17]), int(LF[j, 18]), az * math.sin(LF[j, 10]) + LF[j, 21], d + LF[j, 11] + LF[j, 22], LF[j, 16], w) if win > 0.0 else AVG_INK
            base = LF[j, 23]
            e = I * (win * (base + (1.0 - base) * tx) + tail)
        out[0] += e * LF[j, 14]; out[1] += e * LF[j, 15]; out[2] += e * LF[j, 24]


# =====================================================================================================================
# visibility: soft occlusion along a ray by every part above
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True)
def visibility(px, py, pz, dx, dy, dz, cone, self_i, OCC, PT, PF, PI, ANG, SD, GX, GY, TXT, CAPS, steps):
    if dz < 0.02:
        dz = 0.02
    dl = math.sqrt(dx * dx + dy * dy + dz * dz)
    dx /= dl; dy /= dl; dz /= dl
    v = 1.0
    for oi in range(OCC.shape[1]):
        j = OCC[self_i, oi]
        if j < 0:
            break
        t = PT[j]
        if t == PLATE:
            continue
        zt = PF[j, ZT]; zb = zt - PF[j, THK]
        if zt <= pz + 1e-4:
            continue
        ta = max((zb - pz) / dz, 0.002); tb = (zt - pz) / dz
        if tb <= ta:
            continue
        # bounding circle against the segment's xy span
        ax = px + dx * ta - PF[j, CX]; ay = py + dy * ta - PF[j, CY]
        bx = px + dx * tb - PF[j, CX]; by = py + dy * tb - PF[j, CY]
        ex = bx - ax; ey = by - ay; L2 = ex * ex + ey * ey
        h = 0.0
        if L2 > 1e-12:
            h = -(ax * ex + ay * ey) / L2
            h = min(max(h, 0.0), 1.0)
        qx = ax + ex * h; qy = ay + ey * h
        rb = PF[j, RB] + cone * tb + 0.01
        if qx * qx + qy * qy > rb * rb:
            continue
        ca = math.cos(-ANG[j, 2]); sa = math.sin(-ANG[j, 2])
        for k in range(steps):
            tt = ta + (tb - ta) * (k + 0.5) / steps
            wx = px + dx * tt - PF[j, CX]; wy = py + dy * tt - PF[j, CY]
            lx = ca * wx - sa * wy; ly = sa * wx + ca * wy
            s = shape(t, j, lx, ly, ANG[PI[j, 1], 2] if t == SPRING else 0.0, PF, PI, SD, GX, GY, TXT, CAPS)
            q = 0.5 + 0.5 * s / (cone * tt + 0.004)
            if q < v:
                v = max(q, 0.0)
                if v <= 0.0:
                    return 0.0
    return v


# =====================================================================================================================
# micro-finishes: the tiny text every machined surface is made of.  Each returns the distance to the nearest letter
# (em), that letter's gradient in the part's frame, the em (mm), and the direction the surface was brushed.
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True)
def micro(lay, i, x, y, wx, wy, PF, PI, SD, GX, GY, TXT):
    em = PF[i, MEM]
    off = PI[i, 0]
    if lay == LAY_RINGS or lay == LAY_SPIRAL:
        r = math.sqrt(x * x + y * y) + 1e-9
        th = math.atan2(y, x)
        ct = math.cos(th); st = math.sin(th)
        rowh = CELL_H * em
        r0 = PF[i, MR0]
        tcw = (-th) % TAU
        if lay == LAY_RINGS:
            k = math.floor((r - r0) / rowh)
            yin = r - r0 - k * rowh
            rm = r0 + (k + 0.5) * rowh
            nk = max(math.floor(TAU * max(rm, rowh) / (CELL_W * em)), 1.0)
            cang = TAU / nk
            colf = tcw / cang
            col = math.floor(colf)
            u = (colf - col) * CELL_W
            idx = off + int(TAU / (CELL_W * em) * (k * r0 + rowh * k * k * 0.5)) + int(col)
        else:
            n = math.floor((r - r0) / rowh - tcw / TAU)
            rb = r0 + rowh * (tcw / TAU + n)
            yin = r - rb
            phi = tcw + TAU * n
            s = r0 * phi + rowh * phi * phi / (2.0 * TAU)
            colf = s / (CELL_W * em)
            col = math.floor(colf)
            u = (colf - col) * CELL_W
            idx = off + int(col)
        v = CELL_H - yin / em
        c = TXT[wrap(idx, TXT.shape[0])]
        s, gu, gv = gsd(SD, GX, GY, 0, c, u, v)
        return s, gu * st - gv * ct, -gu * ct - gv * st, em, st, -ct
    if lay == LAY_SUNRAY:
        # log-polar text: rays of code that grow as they leave the centre, every letter the same shape
        r = math.sqrt(x * x + y * y) + 1e-9
        th = math.atan2(y, x)
        K = PF[i, MR0] * CELL_H / TAU
        ut = K * math.log(r / max(PF[i, P0 + 10], 1e-3) + 1e-9)
        vt = -K * th
        row = math.floor(vt / CELL_H)
        v = vt - row * CELL_H
        col = math.floor(ut / CELL_W)
        u = ut - col * CELL_W
        c = TXT[wrap(off + int(row) * 131 + int(col), TXT.shape[0])]
        s, gu, gv = gsd(SD, GX, GY, 0, c, u, v)
        ct = math.cos(th); st = math.sin(th)
        # u grows outward, v grows clockwise
        return s, gu * ct + gv * st, gu * st - gv * ct, r / K, ct, st
    if lay == LAY_PERLAGE:
        # overlapping circular graining: hexagonal spots, each a small whirl of code, later spots over earlier ones
        D = PF[i, MR0]; Rs = 0.72 * D; hy = D * 0.8660254
        j0 = math.floor(y / hy + 0.5)
        best = -1e18; bx = 0.0; by = 0.0; bi = 0; bj = 0
        for jj in range(int(j0) - 1, int(j0) + 2):
            sh = 0.5 * (jj & 1)
            i0 = math.floor(x / D - sh + 0.5)
            for ii in range(int(i0) - 1, int(i0) + 2):
                px = (ii + sh) * D; py = jj * hy
                dx = x - px; dy = y - py
                if dx * dx + dy * dy < Rs * Rs:
                    o = jj * 100000.0 + ii
                    if o > best:
                        best = o; bx = dx; by = dy; bi = ii; bj = jj
        r = math.sqrt(bx * bx + by * by) + 1e-9
        th = math.atan2(by, bx)
        ct = math.cos(th); st = math.sin(th)
        rowh = CELL_H * em
        k = math.floor(r / rowh)
        yin = r - k * rowh
        rm = (k + 0.5) * rowh
        nk = max(math.floor(TAU * rm / (CELL_W * em)), 1.0)
        tcw = (-th) % TAU
        colf = tcw / (TAU / nk)
        col = math.floor(colf)
        u = (colf - col) * CELL_W
        v = CELL_H - yin / em
        c = TXT[wrap(off + bi * 7919 + bj * 104729 + int(k) * 61 + int(col), TXT.shape[0])]
        s, gu, gv = gsd(SD, GX, GY, 0, c, u, v)
        # the spot is a shallow dish: its own slope rides on top of the letters
        return s, gu * st - gv * ct + 0.0, -gu * ct - gv * st, em, st, -ct
    if lay == LAY_STRIPES:
        # Geneva stripes, continuous across every bridge (world coordinates): bands of straight rows of code
        al = PF[i, MR0]
        ca = math.cos(al); sa = math.sin(al)
        a = wx * ca + wy * sa
        cacr = -wx * sa + wy * ca
        rowh = CELL_H * em
        row = math.floor(cacr / rowh)
        v = CELL_H - (cacr - row * rowh) / em
        colf = a / (CELL_W * em)
        col = math.floor(colf)
        u = (colf - col) * CELL_W
        c = TXT[wrap(off + int(row) * 173 + int(col), TXT.shape[0])]
        s, gu, gv = gsd(SD, GX, GY, 0, c, u, v)
        # world gradient (the shader rotates part-frame vectors; stripes are already in world, so undo nothing here)
        return s, gu * ca + gv * sa, gu * sa - gv * ca, em, ca, sa
    return 1.0, 0.0, 0.0, em, 1.0, 0.0


@njit(cache=True, error_model="numpy", fastmath=True)
def perlage_spot(x, y, D):
    """offset of (x, y) from the centre of the perlage spot on top there"""
    Rs = 0.72 * D; hy = D * 0.8660254
    j0 = math.floor(y / hy + 0.5)
    best = -1e18; bx = 0.0; by = 0.0
    for jj in range(int(j0) - 1, int(j0) + 2):
        sh = 0.5 * (jj & 1)
        i0 = math.floor(x / D - sh + 0.5)
        for ii in range(int(i0) - 1, int(i0) + 2):
            dx = x - (ii + sh) * D; dy = y - jj * hy
            if dx * dx + dy * dy < Rs * Rs:
                o = jj * 100000.0 + ii
                if o > best:
                    best = o; bx = dx; by = dy
    return bx, by


@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


@njit(cache=True, error_model="numpy", fastmath=True)
def set_metal(S, mat):
    """F0 (linear) and base roughness of each metal"""
    if mat == GOLD:
        S[2] = 1.00; S[3] = 0.68; S[4] = 0.25; S[5] = 0.16
    elif mat == RHODIUM:
        S[2] = 0.70; S[3] = 0.72; S[4] = 0.76; S[5] = 0.22
    elif mat == STEEL:
        S[2] = 0.62; S[3] = 0.64; S[4] = 0.67; S[5] = 0.10
    elif mat == BLUED:
        S[2] = 0.05; S[3] = 0.16; S[4] = 0.62; S[5] = 0.10
    elif mat == PLATED:
        S[2] = 0.40; S[3] = 0.42; S[4] = 0.46; S[5] = 0.30
    else:
        S[2] = 0.08; S[3] = 0.08; S[4] = 0.08; S[5] = 0.05


@njit(cache=True, error_model="numpy", fastmath=True)
def surface(t, i, lx, ly, wx, wy, side, sd0, fp, aux, PF, PI, SD, GX, GY, TXT, CAPS, ENG, S):
    """the finish at a point of part i: S <- [tilt x, tilt y (part frame), F0 rgb, roughness, anisotropy,
    brush tangent x, y (part frame), cavity, emission rgb, glass, tangent-is-world]"""
    for k in range(17):
        S[k] = 0.0
    S[9] = 1.0
    mat = int(PF[i, MAT])
    set_metal(S, mat)
    rough = PF[i, ROUGH]
    if rough > 0.0:
        S[5] = rough
    S[6] = PF[i, ANISO]
    if side:
        # side walls: straight-grained, a little rougher, the grain runs around the part
        S[5] = S[5] + 0.08
        S[6] = 0.25
        S[7] = 0.0; S[8] = 0.0
        S[9] = 0.85
        return
    # ---- the micro-finish of the face
    lay = int(PF[i, MLAY])
    if lay != LAY_NONE:
        ms, mgx, mgy, mem, tx, ty = micro(lay, i, lx, ly, wx, wy, PF, PI, SD, GX, GY, TXT)
        S[7] = tx; S[8] = ty
        if lay == LAY_STRIPES:
            S[16] = 1.0
        epx = mem / fp
        q = clamp01((epx - 2.0) / 5.0)                     # how well the letters are resolved by this pixel
        rel = PF[i, MREL]
        cov = clamp01(0.5 - ms * mem / max(fp, 1e-9))     # how much of this pixel is letter
        cov = cov * q + AVG_INK * (1.0 - q)
        bw = 0.07
        # the bevel of each letter is bw em wide: only tilt the normal where the pixel can resolve it, otherwise its
        # light is averaged into the surface's roughness (no sparkle, no shimmer)
        qb = clamp01((bw * epx - 0.6) / 1.4)
        if ms < 0.0 and ms > -bw:
            slope = rel * qb
            S[0] += slope * mgx; S[1] += slope * mgy
        S[5] = S[5] + 0.12 * rel * q * (1.0 - qb)
        # letters are polished, the ground between them is frosted and sits in shadow
        S[5] = S[5] * (0.55 + 0.45 * (1.0 - cov)) + 0.10 * (1.0 - cov) * rel
        S[9] = 1.0 - 0.35 * rel * (1.0 - cov)
        if lay == LAY_PERLAGE:
            # each spot of the graining is a shallow dish, its brushing running round it
            bx, by = perlage_spot(lx, ly, PF[i, MR0])
            Rs = 0.72 * PF[i, MR0]
            S[0] += -0.07 * bx / Rs; S[1] += -0.07 * by / Rs
        if lay == LAY_STRIPES:
            al = PF[i, MR0]
            cacr = -wx * math.sin(al) + wy * math.cos(al)
            B = PF[i, P0 + 60]
            f = cacr / B - math.floor(cacr / B) - 0.5
            tilt = 0.06 * math.sin(math.pi * f) * (1.0 - 0.5 * f * f)
            S[0] += -math.sin(al) * tilt; S[1] += math.cos(al) * tilt
    # ---- type-specific features
    if t == BRIDGE and PI[i, 3] > 0:
        # an engraving: a whole line of the program cut into the steel and filled with gold
        for ln in range(2):
            n = PI[i, 3 + 2 * ln]
            if n <= 0:
                continue
            em = PF[i, P0 + 52]
            ex = PF[i, P0 + 49]; ey = PF[i, P0 + 50] - ln * 1.45 * em
            ang = PF[i, P0 + 51]
            ca = math.cos(ang); sa = math.sin(ang)
            dx = lx - ex; dy = ly - ey
            sx = dx * ca + dy * sa                   # along the line
            sy = -dx * sa + dy * ca                  # up from the baseline
            col = math.floor(sx / (CELL_W * em))
            if col < 0 or col >= n:
                continue
            u = sx / em - col * CELL_W
            v = BASE - sy / em
            if v < 0.0 or v > CELL_H:
                continue
            c = ENG[PI[i, 2 + 2 * ln] + int(col)]
            es, gu, gv = gsd(SD, GX, GY, 0, c, u, v)
            epx = em / fp
            ecov = clamp01(0.5 - es * em / max(fp, 1e-9))
            if es < 0.0 and es > -0.06:
                k = -0.9 * clamp01((0.06 * epx - 0.6) / 1.4)
                gx = gu * ca - gv * (-sa)
                gy = gu * sa - gv * ca
                S[0] += k * gx; S[1] += k * gy
            if ecov > 0.0:
                # the gilt fill, frosted
                S[2] = S[2] * (1 - ecov) + 0.95 * ecov; S[3] = S[3] * (1 - ecov) + 0.66 * ecov
                S[4] = S[4] * (1 - ecov) + 0.28 * ecov
                S[5] = S[5] * (1 - ecov) + 0.30 * ecov
                S[6] = S[6] * (1 - ecov)
                S[9] = S[9] * (1 - 0.25 * ecov)
    if t == SCREW:
        # a domed head with a slot cut in the shape of one character of the code
        R = PF[i, P0]
        r = math.sqrt(lx * lx + ly * ly)
        dome = PF[i, P0 + 1] / max(R, 1e-6)
        S[0] += lx / R * dome * 1.6; S[1] += ly / R * dome * 1.6
        em = PF[i, P0 + 2]
        u = lx / em + 0.5 * CELL_W
        v = BASE - 0.36 + ly / em
        if u > 0.0 and u < CELL_W and v > 0.0 and v < CELL_H:
            es, gu, gv = gsd(SD, GX, GY, 1, PI[i, 7], u, v)
            ecov = clamp01(0.5 - es * em / max(fp, 1e-9))
            if es < 0.0 and es > -0.08:
                S[0] -= gu * 0.8; S[1] += gv * 0.8
            S[9] = S[9] * (1.0 - 0.85 * ecov)
            S[5] = S[5] + 0.3 * ecov
        S[7] = -ly; S[8] = lx
        S[6] = 0.15
    if t == WHEEL or t == BALANCE:
        # the teeth and screws are polished; so are the hub and the crossings' flanks
        r = math.sqrt(lx * lx + ly * ly)
        rr = PF[i, P0] if t == WHEEL else PF[i, P0 + 1]
        if r > rr:
            S[5] = 0.07
            S[0] *= 0.3; S[1] *= 0.3
            S[9] = 1.0
    if t == SPRING:
        S[5] = 0.12
    # ---- anglage: a polished 45-degree bevel along every edge of the face
    bev = PF[i, BEV]
    if bev > 0.0 and sd0 > -bev - fp:
        # the bevel's share of this pixel: the band [-bev, 0] of distance against the pixel's footprint, so a bevel
        # thinner than a pixel is a steady thin line of light instead of a row of sparks
        lo = sd0 - 0.5 * fp; hi = min(sd0 + 0.5 * fp, 0.0)
        wb = 0.0
        if hi > lo:
            wb = max(min(hi, 0.0) - max(lo, -bev), 0.0) / (hi - lo)
        a = 1.0 - wb
        S[0] = S[0] * a
        S[1] = S[1] * a
        S[13] = wb                                   # bevel weight (the shader tilts the normal 45 degrees outward)
        S[5] = S[5] * a + 0.035 * wb
        S[6] = S[6] * a
        S[9] = S[9] * a + 1.0 * wb


@njit(cache=True, error_model="numpy", fastmath=True, inline="always")
def schlick(f0, cosv, rough):
    m = 1.0 - cosv
    if m < 0.0: m = 0.0
    m5 = m * m * m * m * m
    top = max(1.0 - rough, f0)
    return f0 + (top - f0) * m5


# =====================================================================================================================
# shading
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True)
def shade_metal(t, i, px, py, pz, dx, dy, dz, lx, ly, side, sd0, gwx, gwy, fp, ang, aux, vis_cache,
                OCC, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG, S, Lb, out):
    surface(t, i, lx, ly, px, py, side, sd0, fp, aux, PF, PI, SD, GX, GY, TXT, CAPS, ENG, S)
    ca = math.cos(ang); sa = math.sin(ang)
    gl = math.sqrt(gwx * gwx + gwy * gwy) + 1e-12
    if side and gl < 1e-9:
        side = False
    if side:
        nx = gwx / gl; ny = gwy / gl; nz = 0.0
    else:
        tx = ca * S[0] - sa * S[1]; ty = sa * S[0] + ca * S[1]
        nx = tx; ny = ty; nz = 1.0
        if S[13] > 0.0:                                    # the anglage: 45 degrees, facing out of the part
            b = S[13]
            nx = nx * (1 - b) + b * gwx / gl; ny = ny * (1 - b) + b * gwy / gl; nz = (1 - b) + b * 1.0
    nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    nx /= nl; ny /= nl; nz /= nl
    vx = -dx; vy = -dy; vz = -dz
    cosv = nx * vx + ny * vy + nz * vz
    if cosv < 0.02:                                        # a bump turned away from the eye: lean it back
        k = 0.02 - cosv
        nx += k * vx; ny += k * vy; nz += k * vz
        nl = math.sqrt(nx * nx + ny * ny + nz * nz); nx /= nl; ny /= nl; nz /= nl
        cosv = 0.02
    rough = S[5]
    w = 0.006 + 1.25 * rough * rough
    # brushing: the highlight stretches across the brush lines (taps along the binormal of the brush tangent)
    an = S[6]
    Lr = 0.0; Lg = 0.0; Lbb = 0.0
    if an > 0.01 and (S[7] != 0.0 or S[8] != 0.0) and not side:
        if S[16] > 0.0:
            bx_ = S[7]; by_ = S[8]
        else:
            bx_ = ca * S[7] - sa * S[8]; by_ = sa * S[7] + ca * S[8]
        # binormal in the surface: perpendicular to the brush direction
        qx = -by_; qy = bx_
        ntap = 5
        for k in range(ntap):
            s = (k - 2) * 0.09 * an
            mx = nx + s * qx; my = ny + s * qy; mz = nz
            ml = math.sqrt(mx * mx + my * my + mz * mz); mx /= ml; my /= ml; mz /= ml
            dn = dx * mx + dy * my + dz * mz
            rx = dx - 2 * dn * mx; ry = dy - 2 * dn * my; rz = dz - 2 * dn * mz
            lights(rx, ry, rz, w, LF, SD, GX, GY, TXT, Lb)
            Lr += Lb[0]; Lg += Lb[1]; Lbb += Lb[2]
        Lr /= ntap; Lg /= ntap; Lbb /= ntap
    elif side:
        # vertical straight graining on the walls: taps up and down
        for k in range(3):
            mz = (k - 1) * 0.35
            mx = nx; my = ny
            ml = math.sqrt(mx * mx + my * my + mz * mz); mx /= ml; my /= ml; mz /= ml
            dn = dx * mx + dy * my + dz * mz
            rx = dx - 2 * dn * mx; ry = dy - 2 * dn * my; rz = dz - 2 * dn * mz
            lights(rx, ry, rz, w, LF, SD, GX, GY, TXT, Lb)
            Lr += Lb[0]; Lg += Lb[1]; Lbb += Lb[2]
        Lr /= 3; Lg /= 3; Lbb /= 3
    else:
        dn = dx * nx + dy * ny + dz * nz
        rx = dx - 2 * dn * nx; ry = dy - 2 * dn * ny; rz = dz - 2 * dn * nz
        lights(rx, ry, rz, w, LF, SD, GX, GY, TXT, Lb)
        Lr = Lb[0]; Lg = Lb[1]; Lbb = Lb[2]
    # ---- visibility through the parts above (computed once per fragment, reused across the shutter)
    if vis_cache[3] < 0.5:
        dn = dx * nx + dy * ny + dz * nz
        rx = dx - 2 * dn * nx; ry = dy - 2 * dn * ny; rz = dz - 2 * dn * nz
        e = 0.004
        ox = px + nx * e; oy = py + ny * e; oz = pz + nz * e
        vr = visibility(ox, oy, oz, rx, ry, rz, w + 0.03, i, OCC, PT, PF, PI, ANG, SD, GX, GY, TXT, CAPS, 5)
        ao = visibility(ox, oy, oz, nx * 0.6, ny * 0.6, 1.0, 0.55, i, OCC, PT, PF, PI, ANG, SD, GX, GY, TXT, CAPS, 4)
        vk = visibility(ox, oy, oz, LF[0, 1], LF[0, 2], LF[0, 3], 0.12, i, OCC, PT, PF, PI, ANG, SD, GX, GY, TXT, CAPS, 5)
        vis_cache[0] = vr; vis_cache[1] = ao; vis_cache[2] = vk; vis_cache[3] = 1.0
    vr = vis_cache[0]; ao = vis_cache[1]; vk = vis_cache[2]
    kr = clamp01(rough * 2.5)
    occ = (vr * (1 - kr) + vk * kr) * (0.45 + 0.55 * ao) * S[9]
    occ = occ * 0.94 + 0.06 * ao * S[9]                    # the underside of a bridge still glints a little
    out[0] = schlick(S[2], cosv, rough) * Lr * occ
    out[1] = schlick(S[3], cosv, rough) * Lg * occ
    out[2] = schlick(S[4], cosv, rough) * Lbb * occ


@njit(cache=True, error_model="numpy", fastmath=True)
def shade_jewel(i, px, py, pz, dx, dy, dz, nx, ny, nz, rloc, fp, glow, OCC, PT, PF, PI, ANG, LF, SD, GX, GY, TXT,
                CAPS, Lb, out):
    """a ruby: polished dielectric dome (n = 1.77) over a body that absorbs everything but red, glowing from within.
    Its face is cut into rings of letters, so every facet is a glyph and sparkles on its own."""
    a = PF[i, P0]; h = PF[i, P0 + 1]
    # facets: rings of code across the dome
    em = PF[i, MEM]
    lx = px - PF[i, CX]; ly = py - PF[i, CY]
    ms, mgx, mgy, mem, tx, ty = micro(LAY_RINGS, i, lx, ly, px, py, PF, PI, SD, GX, GY, TXT)
    q = clamp01((0.09 * mem / fp - 0.6) / 1.4)
    if ms < 0.0 and ms > -0.09:
        nx += 0.35 * q * mgx; ny += 0.35 * q * mgy
    nl = math.sqrt(nx * nx + ny * ny + nz * nz); nx /= nl; ny /= nl; nz /= nl
    cosv = -(dx * nx + dy * ny + dz * nz)
    if cosv < 0.02: cosv = 0.02
    F = schlick(0.077, cosv, 0.0)
    dn = dx * nx + dy * ny + dz * nz
    rx = dx - 2 * dn * nx; ry = dy - 2 * dn * ny; rz = dz - 2 * dn * nz
    lights(rx, ry, rz, 0.008, LF, SD, GX, GY, TXT, Lb)
    vr = visibility(px, py, pz, rx, ry, rz, 0.04, i, OCC, PT, PF, PI, ANG, SD, GX, GY, TXT, CAPS, 4)
    rr = Lb[0] * vr; rg = Lb[1] * vr; rb = Lb[2] * vr
    # refraction in, a bounce off the polished sink below, refraction out: the studio seen through red glass
    eta = 1.0 / 1.77
    k = 1.0 - eta * eta * (1.0 - dn * dn)
    tx_ = eta * dx - (eta * dn + math.sqrt(max(k, 0.0))) * nx
    ty_ = eta * dy - (eta * dn + math.sqrt(max(k, 0.0))) * ny
    tz_ = eta * dz - (eta * dn + math.sqrt(max(k, 0.0))) * nz
    path = (h * (1.0 - (rloc / a) ** 2) + 0.15 * h) / max(-tz_, 0.2) * 2.0
    lights(tx_ * 1.6, ty_ * 1.6, -tz_, 0.22, LF, SD, GX, GY, TXT, Lb)
    ar = math.exp(-0.35 * path / h); ag = math.exp(-9.0 * path / h); ab = math.exp(-6.0 * path / h)
    edge = (rloc / a) ** 3
    gl = glow * (0.25 + 1.6 * edge * edge)                    # light trapped by total internal reflection glows at the rim
    pivot = clamp01((rloc - 0.16 * a) / max(fp, 0.02 * a))     # the pivot hole: a dark eye at the centre
    core = 0.35 + 0.65 * clamp01((rloc / a - 0.2) / 0.6)       # the body darkens toward the deep centre
    tr = (Lb[0] * 0.8 * ar * core + gl * 0.42) * pivot
    tg = (Lb[1] * 0.8 * ag * core + gl * 0.004) * pivot
    tb = (Lb[2] * 0.8 * ab * core + gl * 0.05) * pivot
    out[0] = F * rr + (1 - F) * tr
    out[1] = F * rg + (1 - F) * tg
    out[2] = F * rb + (1 - F) * tb


# =====================================================================================================================
# intersection
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True)
def hit_slab(t, i, ox, oy, oz, dx, dy, dz, ang, aux, fpk, PF, PI, SD, GX, GY, TXT, CAPS, res, need=True):
    """ray against part i's slab.  res <- [coverage, t, side, local x, local y, sd at the point, world grad x, y]"""
    res[0] = 0.0
    if dz > -1e-6:
        return
    zt = PF[i, ZT]; zb = zt - PF[i, THK]
    t0 = (zt - oz) / dz; t1 = (zb - oz) / dz
    if t1 <= 1e-6:
        return
    if t0 < 1e-6:
        t0 = 1e-6
    ca = math.cos(-ang); sa = math.sin(-ang)
    wx0 = ox - PF[i, CX]; wy0 = oy - PF[i, CY]
    lox = ca * wx0 - sa * wy0; loy = sa * wx0 + ca * wy0
    ldx = ca * dx - sa * dy; ldy = sa * dx + ca * dy
    # bounding circle
    ax = lox + ldx * t0; ay = loy + ldy * t0
    bx = lox + ldx * t1; by = loy + ldy * t1
    ex = bx - ax; ey = by - ay; L2 = ex * ex + ey * ey
    hh = 0.0
    if L2 > 1e-14:
        hh = min(max(-(ax * ex + ay * ey) / L2, 0.0), 1.0)
    qx = ax + ex * hh; qy = ay + ey * hh
    rb = PF[i, RB] + 2.0 * fpk * t1
    if qx * qx + qy * qy > rb * rb:
        return
    s = shape(t, i, ax, ay, aux, PF, PI, SD, GX, GY, TXT, CAPS)
    side = 0
    th = t0; sdmin = s; tmin = t0
    if s >= 0.0:
        dxy = math.sqrt(ldx * ldx + ldy * ldy)
        found = False
        if dxy > 1e-9:
            tt = t0; ss = s
            mstep = PF[i, MSTEP]
            for it in range(64):
                step = max(min(ss, mstep), 0.35 * fpk * tt) / dxy
                tn = tt + step
                last = False
                if tn >= t1:
                    tn = t1; last = True
                sn = shape(t, i, lox + ldx * tn, loy + ldy * tn, aux, PF, PI, SD, GX, GY, TXT, CAPS)
                if sn < sdmin:
                    sdmin = sn; tmin = tn
                if sn < 0.0:
                    lo = tt; hi = tn
                    for b in range(6):
                        mid = 0.5 * (lo + hi)
                        sm = shape(t, i, lox + ldx * mid, loy + ldy * mid, aux, PF, PI, SD, GX, GY, TXT, CAPS)
                        if sm < 0.0: hi = mid
                        else: lo = mid
                    th = hi; found = True; side = 1
                    break
                if last:
                    break
                tt = tn; ss = sn
        if not found:
            fp = fpk * tmin
            cov = 0.5 - sdmin / fp
            if cov <= 0.0:
                return
            res[0] = min(cov, 1.0)
            th = tmin
            side = 0 if tmin <= t0 + 1e-9 else 1
        else:
            res[0] = 1.0
    else:
        res[0] = 1.0
    lx = lox + ldx * th; ly = loy + ldy * th
    fp = fpk * th
    res[1] = th; res[2] = side; res[3] = lx; res[4] = ly; res[8] = 0.0
    if not need:
        return
    sd = shape(t, i, lx, ly, aux, PF, PI, SD, GX, GY, TXT, CAPS)
    e = max(0.25 * fp, 2e-4)
    gx = shape(t, i, lx + e, ly, aux, PF, PI, SD, GX, GY, TXT, CAPS) - shape(t, i, lx - e, ly, aux, PF, PI, SD, GX, GY, TXT, CAPS)
    gy = shape(t, i, lx, ly + e, aux, PF, PI, SD, GX, GY, TXT, CAPS) - shape(t, i, lx, ly - e, aux, PF, PI, SD, GX, GY, TXT, CAPS)
    # back to world: rotate the local gradient by +ang
    c2 = math.cos(ang); s2 = math.sin(ang)
    gwx = c2 * gx - s2 * gy; gwy = s2 * gx + c2 * gy
    res[8] = 0.0
    if side == 0 and res[0] >= 1.0 and sd > -fp:
        # a top face near its own edge: if the wall below faces away from us, the edge is a silhouette; if it faces
        # us, part of this pixel sees the wall
        if gx * ldx + gy * ldy > 0.0:
            res[0] = clamp01(0.5 - sd / fp)
        else:
            res[8] = clamp01(0.5 + sd / fp)
    elif side == 1:
        # a wall near the top edge: part of this pixel sees the top face
        dtop = (zt - (oz + dz * th)) * math.sqrt(dx * dx + dy * dy)
        res[8] = clamp01(0.5 - dtop / fp)
    res[1] = th; res[2] = side; res[3] = lx; res[4] = ly; res[5] = sd; res[6] = gwx; res[7] = gwy


@njit(cache=True, error_model="numpy", fastmath=True)
def hit_dome(i, ox, oy, oz, dx, dy, dz, fpk, PF, res):
    """ray against a jewel's spherical cap"""
    res[0] = 0.0
    a = PF[i, P0]; h = PF[i, P0 + 1]
    Rs = (a * a + h * h) / (2.0 * h)
    cx = PF[i, CX]; cy = PF[i, CY]; cz = PF[i, ZT] - Rs
    zb = PF[i, ZT] - h
    lx = ox - cx; ly = oy - cy; lz = oz - cz
    b = lx * dx + ly * dy + lz * dz
    c = lx * lx + ly * ly + lz * lz - Rs * Rs
    disc = b * b - c
    if disc > 0.0:
        th = -b - math.sqrt(disc)
        if th > 1e-6:
            pz = oz + dz * th
            if pz >= zb:
                px = ox + dx * th; py = oy + dy * th
                res[0] = 1.0; res[1] = th
                res[2] = (px - cx) / Rs; res[3] = (py - cy) / Rs; res[4] = (pz - cz) / Rs
                res[5] = math.sqrt((px - cx) ** 2 + (py - cy) ** 2)
                return
    # near miss: anti-alias the rim against the base plane
    if dz > -1e-6:
        return
    tb = (zb - oz) / dz
    if tb <= 0:
        return
    px = ox + dx * tb; py = oy + dy * tb
    r = math.sqrt((px - cx) ** 2 + (py - cy) ** 2)
    fp = fpk * tb
    cov = 0.5 - (r - a) / fp
    if cov <= 0.0:
        return
    res[0] = min(cov, 1.0); res[1] = tb
    nz = 0.25; k = math.sqrt(1 - nz * nz) / max(r, 1e-9)
    res[2] = (px - cx) * k; res[3] = (py - cy) * k; res[4] = nz; res[5] = min(r, a)


# =====================================================================================================================
# the frame
# =====================================================================================================================
@njit(cache=True, error_model="numpy", fastmath=True)
def trace_pixel(fx, fy, W, H, CAM, ORDER, OCC, BB, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG, KMAX,
                S, Lb, res, col, vc, out):
    """one primary ray through screen point (fx, fy): out <- [r, g, b, view depth, coverage]"""
    ox = CAM[0]; oy = CAM[1]; oz = CAM[2]
    f = CAM[12]
    fpk = 1.0 / f
    px = int(fx); py = int(fy)
    sx = (fx - 0.5 * W) / f; sy = (fy - 0.5 * H) / f
    dx = CAM[9] + sx * CAM[3] + sy * CAM[6]
    dy = CAM[10] + sx * CAM[4] + sy * CAM[7]
    dz = CAM[11] + sx * CAM[5] + sy * CAM[8]
    dl = math.sqrt(dx * dx + dy * dy + dz * dz); dx /= dl; dy /= dl; dz /= dl
    T = 1.0
    r_ = 0.0; g_ = 0.0; b_ = 0.0
    best = 0.0; depth = 1e4
    for oi in range(ORDER.shape[0]):
        i = ORDER[oi]
        if px < BB[i, 0] or px > BB[i, 2] or py < BB[i, 1] or py > BB[i, 3]:
            continue
        t = PT[i]
        fr = 0.0; fg = 0.0; fb = 0.0; fc = 0.0; ft = 1e9
        vc[3] = 0.0
        if t == JEWEL:
            hit_dome(i, ox, oy, oz, dx, dy, dz, fpk, PF, res)
            if res[0] > 0.0:
                th = res[1]
                shade_jewel(i, ox + dx * th, oy + dy * th, oz + dz * th, dx, dy, dz, res[2], res[3], res[4],
                            res[5], fpk * th, PF[i, GLOWP], OCC, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS,
                            Lb, col)
                fc = res[0]; fr = col[0] * fc; fg = col[1] * fc; fb = col[2] * fc; ft = th
        else:
            a0 = ANG[i, 0]; a1 = ANG[i, 1]
            x0 = 0.0; x1 = 0.0
            if t == SPRING:
                bi = PI[i, 1]; x0 = ANG[bi, 0]; x1 = ANG[bi, 1]
            dmov = abs(a1 - a0) + abs(x1 - x0)
            K = 1
            if dmov > 1e-6:
                tz = (PF[i, ZT] - oz) / min(dz, -1e-6)
                qx = ox + dx * tz - PF[i, CX]; qy = oy + dy * tz - PF[i, CY]
                rr = math.sqrt(qx * qx + qy * qy)
                if t == SPRING:
                    # the hairspring only turns with the balance near its collet; its outer coils barely move
                    ff = clamp01((rr - PF[i, P0]) / (PF[i, P0 + 1] * PF[i, P0 + 2]))
                    dmov *= (1.0 - ff) * (1.0 - ff) + 0.05
                mpx = dmov * rr / (fpk * max(tz, 1e-3))
                # a part far out of focus is a smear of bokeh anyway: it needs fewer instants
                coc = 0.0
                if CAM[14] > 0.0:
                    zz = max(tz, 1e-3)
                    coc = abs(CAM[14] * (zz - CAM[13]) / (zz * CAM[13])) / fpk
                K = min(max(int(mpx / max(2.8, 0.6 * coc)) + 1, 1), KMAX)
            stride = max(K // 6, 1)
            cs = 0.0; sr = 0.0; sg = 0.0; sb = 0.0
            for k in range(K):
                fk = (k + 0.5) / K
                ang = a0 + (a1 - a0) * fk
                aux = x0 + (x1 - x0) * fk
                want = K == 1 or cs <= 0.0 or (k % stride) == stride // 2
                hit_slab(t, i, ox, oy, oz, dx, dy, dz, ang, aux, fpk, PF, PI, SD, GX, GY, TXT, CAPS, res, want)
                if res[0] <= 0.0:
                    continue
                th = res[1]
                c = res[0]
                fc += c
                ft = min(ft, th)
                if not want:
                    continue                      # coverage from every instant, colour from a few of them
                shade_metal(t, i, ox + dx * th, oy + dy * th, oz + dz * th, dx, dy, dz, res[3], res[4],
                            res[2] > 0.5, res[5], res[6], res[7], fpk * th, ang, aux, vc,
                            OCC, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG, S, Lb, col)
                if res[8] > 0.01:
                    # the pixel straddles the top face and a wall: shade the other face too, and mix
                    o = res[8]
                    c0 = col[0]; c1 = col[1]; c2 = col[2]
                    shade_metal(t, i, ox + dx * th, oy + dy * th, oz + dz * th, dx, dy, dz, res[3], res[4],
                                res[2] < 0.5, res[5], res[6], res[7], fpk * th, ang, aux, vc,
                                OCC, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG, S, Lb, col)
                    col[0] = c0 * (1 - o) + col[0] * o; col[1] = c1 * (1 - o) + col[1] * o; col[2] = c2 * (1 - o) + col[2] * o
                sr += col[0] * c; sg += col[1] * c; sb += col[2] * c; cs += c
            if fc > 0.0:
                fc /= K
                fr = sr / cs * fc; fg = sg / cs * fc; fb = sb / cs * fc
        if fc <= 0.0:
            continue
        if fc > 1.0: fc = 1.0
        r_ += T * fr; g_ += T * fg; b_ += T * fb
        wgt = T * fc
        if wgt > best:
            best = wgt; depth = ft
        T *= (1.0 - fc)
        if T < 0.002:
            break
    out[0] = r_; out[1] = g_; out[2] = b_
    out[3] = depth * (dx * CAM[9] + dy * CAM[10] + dz * CAM[11])
    out[4] = 1.0 - T


@njit(cache=True, error_model="numpy", fastmath=True, parallel=True)
def render(W, H, CAM, ORDER, OCC, BB, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG, KMAX, out_rgb, out_depth, out_alpha):
    """one ray through the centre of every pixel"""
    for py in prange(H):
        S = np.zeros(20); Lb = np.zeros(3); res = np.zeros(10); col = np.zeros(3); vc = np.zeros(4); o = np.zeros(5)
        for px in range(W):
            trace_pixel(px + 0.5, py + 0.5, W, H, CAM, ORDER, OCC, BB, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG,
                        KMAX, S, Lb, res, col, vc, o)
            out_rgb[py, px, 0] = o[0]; out_rgb[py, px, 1] = o[1]; out_rgb[py, px, 2] = o[2]
            out_depth[py, px] = o[3]; out_alpha[py, px] = o[4]


@njit(cache=True, error_model="numpy", fastmath=True, parallel=True)
def refine(PIX, W, H, CAM, ORDER, OCC, BB, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG, KMAX, out_rgb, out_alpha):
    """adaptive supersampling: the listed pixels (where the first pass found detail finer than a pixel) are traced
    again at four rotated-grid points and averaged with the first sample"""
    n = PIX.shape[0]
    for q in prange(n):
        S = np.zeros(20); Lb = np.zeros(3); res = np.zeros(10); col = np.zeros(3); vc = np.zeros(4); o = np.zeros(5)
        px = PIX[q] % W; py = PIX[q] // W
        r = out_rgb[py, px, 0]; g = out_rgb[py, px, 1]; b = out_rgb[py, px, 2]; a = out_alpha[py, px]
        for k in range(4):
            ox_ = 0.125 if k == 0 else (0.625 if k == 1 else (0.375 if k == 2 else 0.875))
            oy_ = 0.375 if k == 0 else (0.125 if k == 1 else (0.875 if k == 2 else 0.625))
            trace_pixel(px + ox_, py + oy_, W, H, CAM, ORDER, OCC, BB, PT, PF, PI, ANG, LF, SD, GX, GY, TXT, CAPS, ENG,
                        KMAX, S, Lb, res, col, vc, o)
            r += o[0]; g += o[1]; b += o[2]; a += o[4]
        out_rgb[py, px, 0] = r / 5.0; out_rgb[py, px, 1] = g / 5.0; out_rgb[py, px, 2] = b / 5.0
        out_alpha[py, px] = a / 5.0
