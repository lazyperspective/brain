#!/usr/bin/env python3
"""01 - The Visitor.  Airbrushed 1970s paperback sci-fi painting, drawn by code.

Usage:
  python3 render.py still [frame] [outfile]
  python3 render.py frames a b          (renders frames a..b-1 into work/frames)
"""
import os, sys, time, math
import numpy as np
from numba import njit
from scipy.ndimage import zoom, gaussian_filter, map_coordinates
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
NF = 60
YH = 1188.0            # horizon
F = 1400.0             # focal length (px)
HC = 3.5               # camera height (m)
CX = W / 2

def S(x):
    return np.clip(x, 0.0, 1.0)

def smoothstep(a, b, x):
    t = S((x - a) / (b - a))
    return t * t * (3 - 2 * t)

def mix(a, b, t):
    return a + (b - a) * t

def col(*c):
    return np.array(c, np.float32)

def noise(h, w, sy, sx, seed):
    """smooth gaussian-ish value noise, unit-ish variance, scales in px"""
    rng = np.random.default_rng(seed)
    gh, gw = int(h / sy) + 4, int(w / sx) + 4
    g = rng.standard_normal((gh, gw)).astype(np.float32)
    z = zoom(g, (sy, sx), order=3, prefilter=False)
    oy, ox = int(sy), int(sx)
    return z[oy:oy + h, ox:ox + w]

def fbm(h, w, s, seed, oct=5, aniso=1.0, gain=0.5):
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(oct):
        sy = max(s / (2 ** o), 1.5)
        out += amp * noise(h, w, sy, sy * aniso, seed + o * 17)
        tot += amp
        amp *= gain
    return out / tot

def over(dst, rgb, a):
    a = a[..., None]
    dst *= (1 - a)
    dst += rgb * a

def poly_mask(h, w, polys, ss=4, offset=(0, 0)):
    """antialiased coverage of polygons (list of [(x,y),...]) in a h x w patch"""
    im = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    ox, oy = offset
    for p in polys:
        d.polygon([((x - ox) * ss, (y - oy) * ss) for x, y in p], fill=255)
    im = im.resize((w, h), Image.BOX)
    return np.asarray(im, np.float32) / 255.0

# ---------------------------------------------------------------- palette
SKY_TOP = col(0.12, 0.27, 0.31)
SKY_UP = col(0.26, 0.45, 0.47)
SKY_MID = col(0.52, 0.66, 0.62)
SKY_LOW = col(0.84, 0.76, 0.62)
SKY_HOR = col(0.97, 0.76, 0.58)
HAZE = col(0.93, 0.78, 0.64)

# ---------------------------------------------------------------- vessel geometry (1x coords)
PROW = (905.0, 1012.0)
XL = -80.0
SPINE_L = 690.0
SHOULDER_L = 792.0
KEEL_L = 1080.0
UNDER_L = 1250.0

def line_y(yl, x):
    # line from (XL, yl) to PROW
    t = (x - XL) / (PROW[0] - XL)
    return yl + (PROW[1] - yl) * t


def sky_layer():
    y = np.arange(H, dtype=np.float32)[:, None] / H
    x = np.arange(W, dtype=np.float32)[None, :] / W
    yy = y + 0 * x
    # vertical ramp teal -> peach, airbrush smooth
    c = np.zeros((H, W, 3), np.float32)
    stops = [(0.0, SKY_TOP), (0.20, SKY_UP), (0.42, SKY_MID), (0.56, SKY_LOW), (YH / H, SKY_HOR)]
    for i in range(len(stops) - 1):
        a0, c0 = stops[i]
        a1, c1 = stops[i + 1]
        t = smoothstep(a0, a1, yy)[..., None]
        if i == 0:
            c[:] = c0
        c = mix(c, np.broadcast_to(c1, c.shape), t)
    # afterglow on the right, near horizon
    gx = np.exp(-((x - 0.95) ** 2) / 0.12)
    gy = np.exp(-((yy - YH / H) ** 2) / 0.010)
    glow = (gx * gy)[..., None]
    c = c + glow * col(0.06, 0.03, -0.02)
    c = mix(c, np.broadcast_to(col(1.0, 0.86, 0.68), c.shape), (glow * 0.35))
    # very slow large mottling, as a hand-sprayed sky has
    m = noise(H, W, 300, 300, 3)[..., None]
    c *= 1 + 0.012 * m
    return c


def planet_layer(c):
    pcx, pcy, R = 345.0, 505.0, 470.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = (xx - pcx) / R, (yy - pcy) / R
    r2 = dx * dx + dy * dy
    inside = r2 < 1.0
    nz = np.sqrt(S(1 - r2))
    L = np.array([0.74, 0.50, 0.10]); L /= np.linalg.norm(L)
    ndl = dx * L[0] + dy * L[1] + nz * L[2]
    lit = smoothstep(-0.10, 0.32, ndl)
    # surface: soft maria and faint craters in sphere coordinates
    lon = np.arcsin(np.clip(dx / np.maximum(np.sqrt(S(1 - dy * dy)), 1e-3), -1, 1))
    lat = np.arcsin(np.clip(dy, -1, 1))
    u = (lon / np.pi + 0.5) * 900
    v = (lat / np.pi + 0.5) * 900
    base = fbm(1024, 1024, 160, 41, oct=6) - 1.3 * smoothstep(0.25, 1.0, noise(1024, 1024, 190, 190, 44)) + 0.5 * smoothstep(0.5, 1.2, noise(1024, 1024, 90, 90, 45))
    # craters
    rng = np.random.default_rng(9)
    cr = np.zeros((1024, 1024), np.float32)
    gy_, gx_ = np.mgrid[0:1024, 0:1024].astype(np.float32)
    for i in range(70):
        cx_, cy_ = rng.uniform(0, 1024, 2)
        rad = rng.uniform(6, 40) * (1 if rng.random() < 0.8 else 2.2)
        d = np.sqrt((gx_ - cx_) ** 2 + (gy_ - cy_) ** 2) / rad
        cr += 0.25 * np.exp(-((d - 1.0) ** 2) / 0.02) - 0.35 * (d < 1) * (1 - d * d)
    tex = base + 0.25 * cr
    tex = map_coordinates(tex, [np.clip(v, 0, 1023), np.clip(u, 0, 1023)], order=1)
    albedo = 0.78 + 0.16 * tex
    # foreshorten texture contrast toward limb
    albedo = mix(0.80, albedo, S(nz * 1.6))
    lit_col = col(0.99, 0.92, 0.82)
    pc = lit_col * albedo[..., None]
    # dark side: sky in front, slightly dimmed and cooled
    dark = c * col(0.86, 0.92, 0.95) + (0.02 * tex)[..., None]
    pcol = mix(dark, pc, (lit * 0.92)[..., None])
    # atmosphere of the planet: thin bright limb on lit side
    limb = np.exp(-((np.sqrt(r2) - 1.0) ** 2) / 0.00012) * smoothstep(-0.25, 0.6, ndl)
    edge = S((1.0 - np.sqrt(r2)) * R + 0.5)   # AA disc edge
    out = mix(c, pcol, edge[..., None])
    out += (limb * 0.16)[..., None] * col(0.85, 0.95, 0.95)
    # our own atmosphere in front: stronger toward horizon
    yy01 = yy / H
    veil = (0.12 + 0.45 * smoothstep(0.22, 0.60, yy01))[..., None]
    out = mix(out, c, veil * edge[..., None])
    return out


def clouds_and_stars(c):
    h, w = H, W
    yy = np.arange(h, dtype=np.float32)[:, None] + np.zeros((1, w), np.float32)
    xx = np.zeros((h, 1), np.float32) + np.arange(w, dtype=np.float32)[None, :]
    # long thin airbrushed stratus bands near the horizon
    n1 = noise(h, w, 30, 420, 71)
    n2 = noise(h, w, 9, 160, 72)
    bands = [(1020, 26, 0.35), (1085, 18, 0.45), (1130, 12, 0.55), (950, 14, 0.22)]
    for (yc, th, a) in bands:
        yc2 = yc + 30 * noise(1, w, 1, 380, int(yc))[0][None, :]
        d = (yy - yc2) / th
        prof = np.exp(-d * d) * S(0.55 + 0.6 * n1 + 0.25 * n2)
        topl = np.exp(-((d + 0.6) ** 2) * 2.0)
        cc = mix(col(0.97, 0.80, 0.70), col(1.0, 0.90, 0.80), 0.5)
        under = col(0.78, 0.62, 0.62)
        cl = mix(under, cc, S(topl * 1.3)[..., None])
        over(c, cl, prof * a)
    # distant flat mesas on the far horizon, nearly lost in haze
    ridge = np.zeros(w, np.float32)
    rr = np.random.default_rng(88)
    for (xa, xb, hgt) in [(760, 1010, 9), (930, 1080, 14), (-20, 140, 6), (300, 420, 4)]:
        xs_ = np.arange(w)
        prof = hgt * S((xs_ - xa) / 18.0) * S((xb - xs_) / 25.0)
        ridge = np.maximum(ridge, prof)
    ridge += noise(1, w, 1, 12, 89)[0] * 0.6 * (ridge > 0.5)
    m = S(ridge[None, :] - (YH - yy) + 0.5) * (yy <= YH + 2)
    over(c, mix(HAZE, col(0.62, 0.62, 0.66), 0.35), m * 0.55)
    # stars, faint, only in the high sky
    rng = np.random.default_rng(5)
    for i in range(140):
        x, y = rng.uniform(0, w), rng.uniform(0, 520) ** 1.0
        b = rng.uniform(0.05, 0.35) * (1 - y / 600)
        r = rng.uniform(0.5, 1.0)
        x0, y0 = int(x), int(y)
        if 3 < x0 < w - 4 and 3 < y0 < h - 4:
            gy_, gx_ = np.mgrid[y0 - 2:y0 + 3, x0 - 2:x0 + 3]
            g = np.exp(-((gx_ - x) ** 2 + (gy_ - y) ** 2) / (r * r))
            c[y0 - 2:y0 + 3, x0 - 2:x0 + 3] += (b * g)[..., None] * col(0.9, 0.95, 1.0)
    return c


# ---------------------------------------------------------------- vessel (rendered at 2x, returns 1x RGBA)
def panels(along, v, nrows, rowh, cellw, seed, p=0.7):
    """hard-edged greeble panels in (along-px, v) space; rowh = row height in px (array).
    returns luminance offset with lit ledges, cast shadows, seams."""
    r = np.random.default_rng(seed)
    vr = v * nrows
    ri = np.clip(np.floor(vr).astype(np.int64), 0, nrows + 1)
    fy = (vr - np.floor(vr)) * rowh
    offs = r.uniform(0, 4 * cellw, nrows + 2).astype(np.float32)
    wmul = r.choice([0.5, 1.0, 1.0, 2.0, 3.0, 6.0, 12.0], nrows + 2).astype(np.float32)
    kind = r.random(nrows + 2)
    cw = cellw * wmul[ri]
    ax = (along + offs[ri]) / cw
    ci = np.floor(ax).astype(np.int64)
    fx = (ax - ci) * cw
    hsh = (ci * 73856093 ^ (ri * 19349663) ^ (seed * 83492791)) % 1000003
    tone = ((hsh % 997) / 997.0 - 0.5)
    present = ((hsh // 997) % 100) < p * 100
    raised = ((hsh // 99700) % 2) == 0
    hl_r = (fy < 1.6)
    sh_r = (fy > rowh - 3.0)
    sh_c = (fy < 3.5)
    hl_c = (fy > rowh - 1.4)
    lum = np.where(raised, 0.95 * hl_r - 0.55 * sh_r, -0.55 * sh_c + 0.6 * hl_c)
    seam = (fx < 1.3) * -0.45 + ((fx > 1.3) & (fx < 2.6)) * 0.15
    lum = present * (0.30 * tone + lum + seam)
    # conduit rows: one long bright pipe line, no cells
    cond = kind[ri] < 0.12
    pipe = np.exp(-((fy - rowh * 0.5) / 1.1) ** 2) * 0.9 - (np.abs(fy - rowh * 0.5) < 3.0) * 0.0
    lum = np.where(cond, pipe - 0.25, lum)
    fade = smoothstep(2.5, 6.0, rowh)
    return lum * fade


def vessel_layer():
    SS = 2
    y0, y1 = 300, 1240  # 1x band containing the vessel
    hh, ww = (y1 - y0) * SS, W * SS
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    X = xx / SS + 0.25
    Y = yy / SS + y0 + 0.25
    spine = line_y(SPINE_L, X)
    shoulder = line_y(SHOULDER_L, X)
    keel = line_y(KEEL_L, X)
    under = line_y(UNDER_L, X)
    px = 1.0 / SS
    inx = S((PROW[0] - X) / px + 0.5)
    a_body = S((Y - spine) / px + 0.5) * S((under - Y) / px + 0.5) * inx
    m_top = S((shoulder - Y) / px + 0.5)
    m_side = S((Y - shoulder) / px + 0.5) * S((keel - Y) / px + 0.5)
    m_under = S((Y - keel) / px + 0.5)
    u = S((X - XL) / (PROW[0] - XL))
    v_side = (Y - shoulder) / np.maximum(keel - shoulder, 1e-3)
    v_top = (Y - spine) / np.maximum(shoulder - spine, 1e-3)
    v_und = (Y - keel) / np.maximum(under - keel, 1e-3)
    along = X * SS
    rng = np.random.default_rng(1234)

    def streaks(v, nrows, ncols, seed):
        r = np.random.default_rng(seed)
        tab = r.standard_normal((nrows + 1, ncols)).astype(np.float32)
        tab *= r.uniform(0.3, 1.4, (nrows + 1, 1)).astype(np.float32)
        ri = np.clip((v * nrows).astype(np.int32), 0, nrows)
        uc = u * (ncols - 1)
        i0 = np.clip(uc.astype(np.int32), 0, ncols - 2)
        f = uc - i0
        return tab[ri, i0] * (1 - f) + tab[ri, i0 + 1] * f

    # ---------------- side face: broad airbrushed bands + long panel lines + greeble belts
    th_side = (keel - shoulder) * SS
    rb = np.random.default_rng(501)
    nb = 11
    edges = np.sort(np.concatenate([[0.0, 1.0], rb.uniform(0.03, 0.97, nb - 1)]))
    lum = np.zeros_like(v_side)
    mach = np.zeros_like(v_side)
    windows = np.zeros_like(v_side)
    for i in range(nb):
        va, vb = edges[i], edges[i + 1]
        inb = S((v_side - va) * th_side + 0.5) * S((vb - v_side) * th_side + 0.5)
        fb = S((v_side - va) / max(vb - va, 1e-4))
        tone = rb.uniform(-0.22, 0.18)
        kind = rb.random()
        # airbrushed step: lit near the top of each band, falling into shade lower down
        grad = 0.28 * (1 - fb) ** 2 - 0.30 * fb ** 3
        if kind < 0.3:      # recessed trench: darker, with shadow from the ledge above
            grad = -0.30 - 0.35 * np.exp(-fb * (vb - va) * th_side / 6.0)
        lum += inb * (tone + grad)
        if 0.3 <= kind < 0.5:
            mach += inb
        bh = (vb - va) * th_side
        dpx0 = (v_side - va) * th_side
        bmax = float((vb - va) * th_side.max())
        if kind < 0.3 and bmax > 10:      # rows of tiny lit windows inside trenches
            for (yy_, sp, pr) in [(0.55, rb.uniform(5, 9), rb.uniform(0.2, 0.5)), (0.78, rb.uniform(7, 12), rb.uniform(0.1, 0.35))]:
                cell = np.floor(along / sp)
                fx_ = along - cell * sp - sp * 0.5
                hs = ((cell.astype(np.int64) * 2654435761 + i * 97) % 1000) / 1000.0
                win = (hs < pr) * np.exp(-(fx_ ** 2) / 0.7 - ((dpx0 - bh * yy_) ** 2) / 0.5)
                windows += inb * win * smoothstep(0.15, 0.6, u) * smoothstep(7, 12, bh)
        elif 0.6 <= kind < 0.8 and bmax > 8:   # vertical ribs / bulkheads
            sp = rb.uniform(14, 40)
            fx_ = np.mod(along + rb.uniform(0, sp), sp)
            lum += inb * (-0.45 * S(1.0 - np.abs(fx_ - 1.0) / 1.0) + 0.35 * S(1.0 - np.abs(fx_ - 2.6) / 0.8)) * smoothstep(3, 8, bh)
        # crisp ledge highlight at the top edge of every band, cast shadow just below it
        dpx = (v_side - va) * th_side
        lum += 1.5 * S(1.0 - np.abs(dpx - 0.9) / 1.1) * (u < 0.985)
        lum -= 0.5 * S((dpx - 1.6) / 1.0) * S((5.5 - dpx) / 2.0)
    # long linear panel lines (rows), random lengths along the hull
    def lines(nrows, seed, amp):
        r = np.random.default_rng(seed)
        vr = v_side * nrows
        ri = np.clip(np.floor(vr).astype(np.int64), 0, nrows)
        rowh = th_side / nrows
        fy = (vr - np.floor(vr)) * rowh
        kind = r.random(nrows + 1)
        ua = r.uniform(-0.2, 1.0, nrows + 1)
        ub = ua + r.uniform(0.08, 0.7, nrows + 1)
        on = (u >= ua[ri]) & (u <= ub[ri])
        prof = S(1.0 - np.abs(fy - rowh * 0.5) / 0.9)
        sgn = np.where(kind[ri] < 0.45, 1.0, np.where(kind[ri] < 0.9, -0.8, 0.0))
        return amp * sgn * on * prof * smoothstep(1.8, 4.0, rowh)
    lum += lines(140, 601, 0.75) + lines(330, 602, 0.18)
    # greeble belts: hard little boxes with lit tops and shadowed undersides
    gb = panels(along, v_side, 90, th_side / 90, 26, 23, 0.35) * 0.25 + panels(along, v_side, 36, th_side / 36, 90, 24, 0.6) * 0.85
    lum += gb * S(mach)
    lum += 0.10 * streaks(v_side, 60, 14, 13) * (1 - S(mach))
    side = mix(col(0.30, 0.36, 0.42), col(0.11, 0.14, 0.19), (S(v_side) ** 0.8)[..., None])
    side = side + (smoothstep(0.65, 1.0, v_side)[..., None]) * col(0.07, 0.035, 0.0)
    side = side * np.maximum(1 + lum, 0.12)[..., None]
    side = side + (S(lum - 0.5) * 0.12)[..., None] * col(0.7, 0.85, 0.9)
    # warm light creeping onto the forward hull, and lit windows
    side = side * (1 + 0.18 * smoothstep(0.55, 1.0, u) * (1 - S(v_side)))[..., None] * mix(col(1, 1, 1), col(1.08, 1.0, 0.92), smoothstep(0.5, 1.0, u)[..., None])
    side = side + (S(windows * 1.6) * 0.9)[..., None] * col(1.0, 0.82, 0.58)

    # ---------------- top chamfer (faces the sky)
    th_top = (shoulder - spine) * SS
    tl = (panels(along, v_top, 6, th_top / 6, 120, 31, 0.85) * 0.5
          + panels(along, v_top, 22, th_top / 22, 40, 32, 0.7) * 0.5)
    tl += 0.08 * streaks(v_top, 40, 20, 33)
    top = mix(col(0.62, 0.67, 0.66), col(0.46, 0.53, 0.56), S(v_top)[..., None])
    top = top * np.maximum(1 + tl, 0.2)[..., None]
    rim = np.exp(-S(v_top) * th_top / 3.0)[..., None]
    top = mix(top, col(1.0, 0.84, 0.64), rim * 0.75 * smoothstep(0.05, 0.9, u)[..., None])

    # ---------------- underside
    th_u = (under - keel) * SS
    ul = panels(along, v_und, 10, th_u / 10, 200, 41, 0.8) * 0.35 + 0.08 * streaks(v_und, 60, 16, 42)
    und = mix(col(0.12, 0.13, 0.18), col(0.30, 0.27, 0.31), S(v_und)[..., None])
    und = und * np.maximum(1 + ul, 0.2)[..., None]
    # keel edge catches a thin line of warm bounce light from the plain
    und = und + (np.exp(-np.maximum(Y - keel, 0) * SS / 2.0) * 0.25)[..., None] * col(1.0, 0.75, 0.55)

    rgb = side * m_side[..., None] + top * m_top[..., None] + und * m_under[..., None]
    rgb = rgb * (1 + 0.12 * u)[..., None]

    # ---------------- spires & superstructure (perpendicular to the tilted deck)
    dxs = PROW[0] - XL
    dys = PROW[1] - SPINE_L
    ln = math.hypot(dxs, dys)
    tx, ty = dxs / ln, dys / ln
    nx, ny = ty, -tx
    k = 4.0
    im = Image.new("L", (ww * 2, hh * 2), 0)
    imL = Image.new("L", (ww * 2, hh * 2), 0)
    d = ImageDraw.Draw(im)
    dL = ImageDraw.Draw(imL)
    def P(s, h):
        x = XL + tx * s + nx * h
        y = SPINE_L + ty * s + ny * h
        return (x * k, (y - y0) * k)
    def box(s, w_, h_, base=-2.0, lit=0.3):
        d.polygon([P(s, base), P(s, h_), P(s + w_, h_), P(s + w_, base)], fill=255)
        dL.polygon([P(s + w_ * (1 - lit), h_), P(s + w_, h_), P(s + w_, base), P(s + w_ * (1 - lit), base)], fill=255)
        dL.polygon([P(s, h_), P(s + w_, h_), P(s + w_, h_ - 0.6), P(s, h_ - 0.6)], fill=255)
    centres = [(90, 70, 1.0), (330, 50, 0.8), (520, 40, 0.9), (700, 35, 0.6), (880, 25, 0.5)]
    def dens(s):
        return 0.12 + sum(a * math.exp(-((s - c) / w) ** 2) for c, w, a in centres)
    # a great command tower complex near the stern
    box(60, 70, 18, lit=0.15); box(75, 40, 34, lit=0.15); box(85, 18, 58, lit=0.2); box(91, 5, 92, lit=0.4)
    box(100, 1.2, 120, lit=0.5); box(140, 30, 12, lit=0.2)
    s = 0.0
    while s < ln - 22:
        frac = s / ln
        scale = 1.0 - 0.5 * frac
        dn = dens(s)
        r = rng.random()
        if r < 0.55:   # low hab blocks, layered
            w_ = rng.uniform(4, 22) * scale
            h_ = rng.uniform(1.5, 7 + 6 * dn) * scale
            box(s, w_, h_, lit=0.15)
            if rng.random() < 0.4 + 0.4 * min(dn, 1):
                box(s + w_ * rng.uniform(0.1, 0.5), w_ * rng.uniform(0.2, 0.5), h_ + rng.uniform(2, 10) * scale, lit=0.2)
            s += w_ * rng.uniform(0.4, 1.0) + rng.uniform(0, 30) * (1 - min(dn, 1)) ** 2
        elif r < 0.55 + 0.35 * min(dn, 1):  # stepped tower (only in clusters)
            w_ = rng.uniform(5, 13) * scale
            h_ = rng.uniform(10, 26 + 30 * dn) * scale
            box(s, w_, h_ * 0.45, lit=0.15)
            box(s + w_ * 0.2, w_ * 0.6, h_ * 0.8, lit=0.18)
            box(s + w_ * 0.35, w_ * 0.3, h_, lit=0.25)
            if rng.random() < 0.4:
                box(s + w_ * 0.48, 0.8, h_ + rng.uniform(8, 30) * scale, lit=0.5)
            s += w_ * rng.uniform(0.5, 1.1)
        elif r < 0.97:
            s += rng.uniform(2, 10)
        else:  # rare needle spire
            w_ = rng.uniform(2.5, 4.5) * scale
            h_ = rng.uniform(45, 120) * scale
            d.polygon([P(s, -2), P(s + w_ * 0.42, h_), P(s + w_ * 0.5, h_ + 10 * scale), P(s + w_ * 0.58, h_), P(s + w_, -2)], fill=255)
            dL.polygon([P(s + w_ * 0.5, h_ + 10 * scale), P(s + w_ * 0.58, h_), P(s + w_, -2), P(s + w_ * 0.75, -2)], fill=255)
            hf = h_ * rng.uniform(0.12, 0.3)
            d.polygon([P(s - 4 * scale, -2), P(s + w_ * 0.45, hf), P(s + w_ + 4 * scale, -2)], fill=255)
            s += rng.uniform(10, 30)
    im = np.asarray(im.resize((ww, hh), Image.BOX), np.float32) / 255
    imL = np.asarray(imL.resize((ww, hh), Image.BOX), np.float32) / 255
    above = S((spine - Y) / px + 1.0)
    sp_a = im * above
    litf = S(imL / np.maximum(im, 1e-3))
    sp_dark = col(0.30, 0.36, 0.43)
    sp_lit = col(1.0, 0.78, 0.52)
    hgt = S((spine - Y) / 80)
    spc = mix(sp_dark * (1 + 0.35 * hgt)[..., None], sp_lit, (litf * (0.45 + 0.55 * hgt))[..., None])
    rgb = rgb * a_body[..., None] * (1 - sp_a[..., None]) + spc * sp_a[..., None]
    alpha = S(a_body + sp_a)

    # ---------------- atmospheric haze: underside lost, far stern paler than near prow
    hazec = mix(col(0.56, 0.67, 0.68), HAZE, smoothstep(800, 1180, Y)[..., None])
    hz = 0.08 + 0.30 * (1 - u) ** 1.5 + 0.80 * smoothstep(1060, 1200, Y)
    hz += 0.15 * m_under * smoothstep(0.0, 0.7, v_und)
    hz = S(hz)
    rgb = mix(rgb, hazec * alpha[..., None], hz[..., None])
    fade = 1 - smoothstep(1150, 1205, Y)
    alpha = alpha * fade
    rgb = rgb * fade[..., None]

    def down(a):
        return a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2, *a.shape[2:]).mean(axis=(1, 3))
    return down(rgb), down(alpha), y0


def spine_lights():
    """positions of blinking lights in 1x coords, with phases"""
    rng = np.random.default_rng(77)
    pts = []
    dxs = PROW[0] - XL
    for i in range(38):
        x = rng.uniform(40, 880)
        kind = rng.random()
        if kind < 0.6:
            y = line_y(SPINE_L, x) - rng.uniform(1, 4)
        else:
            vv = rng.uniform(0.05, 0.6)
            y = mix(line_y(SHOULDER_L, x), line_y(KEEL_L, x), vv)
        c = [col(1.0, 0.45, 0.30), col(1.0, 0.85, 0.6), col(0.75, 0.95, 1.0)][rng.integers(0, 3)]
        n = rng.integers(1, 3)  # blinks per loop
        ph = rng.random()
        pts.append((x, y, c, n, ph, rng.uniform(0.6, 1.4)))
    return pts


# ---------------------------------------------------------------- ground
_FL = None
def field_light(Xw, Z):
    """large soft light/shadow patches on the plain, in world coords (static)"""
    global _FL
    if _FL is None:
        _FL = (noise(1000, 800, 40, 60, 707) * 0.75 + noise(1000, 800, 10, 14, 708) * 0.25).astype(np.float32)
    zi = np.clip(Z, 0, 999)
    xi = np.clip(Xw + 400, 0, 799)
    return 1 + 0.32 * map_coordinates(_FL, [zi, xi], order=1)


def ground_static():
    yy = np.arange(H, dtype=np.float32)[:, None] + np.zeros((1, W), np.float32)
    xx = np.zeros((H, 1), np.float32) + np.arange(W, dtype=np.float32)[None, :]
    dy = np.maximum(yy - YH, 0.6)
    Z = F * HC / dy
    Xw = (xx - CX) * Z / F
    # base field: pale gold, darker/denser near, hazed far
    near = smoothstep(YH, H, yy)
    gold_far = col(0.88, 0.76, 0.58)
    gold_mid = col(0.80, 0.66, 0.44)
    gold_near = col(0.40, 0.31, 0.22)
    c = mix(gold_far, gold_mid, smoothstep(0, 0.25, near)[..., None])
    c = mix(c, gold_near, smoothstep(0.2, 1.0, near)[..., None])
    # horizontal streaky field texture (perspective compressed)
    t1 = noise(H, W, 2.5, 60, 101)
    t2 = noise(H, W, 6, 220, 102)
    t3 = noise(H, W, 40, 300, 103)
    tex = 0.05 * t1 + 0.06 * t2 + 0.07 * t3
    c = c * (1 + tex)[..., None]
    # patches of darker scrub & lighter grass in the far plain
    patch = smoothstep(0.25, 0.9, noise(H, W, 14, 120, 104))
    c = mix(c, c * col(0.80, 0.80, 0.86), (patch * 0.5 * (1 - near))[..., None])
    # haze into the horizon
    hz = np.exp(-(yy - YH) / 28.0) * 0.85 + np.exp(-(yy - YH) / 160.0) * 0.25
    c = mix(c, HAZE, S(hz)[..., None])
    c = c * field_light(Xw, Z)[..., None]
    # cool dusk ambient on the near ground
    c = mix(c, c * col(0.80, 0.86, 0.95), (near * 0.5)[..., None])
    return c, Z, Xw


def far_trees():
    """tiny flat-topped savanna trees on the far plain, heavily hazed. returns rgb, alpha (full frame)"""
    rng = np.random.default_rng(303)
    k = 6
    y0, y1 = int(YH - 60), int(YH + 60)
    hh = y1 - y0
    im = Image.new("L", (W * k, hh * k), 0)
    d = ImageDraw.Draw(im)
    rgb = np.zeros((hh, W, 3), np.float32)
    alpha = np.zeros((hh, W), np.float32)
    specs = []
    xs = [150, 178, 600, 640, 905, 1030]
    for x in xs:
        x += rng.uniform(-20, 20)
        dy = rng.uniform(4, 16)
        specs.append((x, YH + dy))
    specs.sort(key=lambda p: p[1])
    for (x, y) in specs:
        dy = y - YH
        pxm = dy / HC
        th = rng.uniform(4.5, 7.5) * pxm          # tree height px
        cw = rng.uniform(7, 12) * pxm * 0.5       # half crown width
        ch = th * 0.22
        layer = Image.new("L", (W * k, hh * k), 0)
        dd = ImageDraw.Draw(layer)
        def E(cx, cy, rx, ry):
            dd.ellipse([(cx - rx) * k, (cy - y0 - ry) * k, (cx + rx) * k, (cy - y0 + ry) * k], fill=255)
        ytop = y - th
        # flat umbrella crown from many clumps
        for j in range(26):
            fx = rng.uniform(-1, 1)
            E(x + fx * cw, ytop + ch * 0.5 + rng.uniform(-0.3, 0.4) * ch * (1 - abs(fx) * 0.5),
              cw * rng.uniform(0.15, 0.32), ch * rng.uniform(0.35, 0.6))
        # trunk forking into the crown
        tw = max(0.35, 0.18 * pxm)
        fork = y - th * 0.45
        dd.polygon([((x - tw) * k, (y - y0) * k), ((x - tw * 0.7) * k, (fork - y0) * k),
                    ((x + tw * 0.7) * k, (fork - y0) * k), ((x + tw) * k, (y - y0) * k)], fill=255)
        for sgn in (-1, 1):
            ex = x + sgn * cw * rng.uniform(0.3, 0.6)
            dd.line([(x * k, (fork - y0) * k), (ex * k, (ytop + ch * 0.6 - y0) * k)], fill=255, width=max(1, int(tw * k * 1.2)))
        m = np.asarray(layer.resize((W, hh), Image.BOX), np.float32) / 255
        hz = S(np.exp(-dy / 16.0) * 0.95 + 0.38)
        tc = mix(col(0.22, 0.24, 0.26), HAZE, hz)
        rgb = rgb * (1 - m[..., None]) + tc * m[..., None]
        alpha = alpha + m * (1 - alpha)
    return rgb, alpha, y0


# ---------------------------------------------------------------- grass blades (numba)
@njit(cache=True, fastmath=True)
def draw_blades(img, B, nseg):
    Hh, Ww = img.shape[0], img.shape[1]
    for i in range(B.shape[0]):
        x0, y0, hgt, w0 = B[i, 0], B[i, 1], B[i, 2], B[i, 3]
        lean, bend = B[i, 4], B[i, 5]
        cr, cg, cb = B[i, 6], B[i, 7], B[i, 8]
        tr, tg, tb = B[i, 9], B[i, 10], B[i, 11]
        alpha, plume = B[i, 12], B[i, 13]
        px, py = x0, y0
        seg = hgt / nseg
        for k in range(nseg):
            s0 = k / nseg
            s1 = (k + 1) / nseg
            sm = 0.5 * (s0 + s1)
            ang = lean * sm + bend * sm * sm
            qx = px + math.sin(ang) * seg
            qy = py - math.cos(ang) * seg
            # width profile, with a seed-head swelling near the tip
            wa = w0 * (1.0 - s0) ** 0.8 + 0.35
            wb = w0 * (1.0 - s1) ** 0.8 + 0.35
            if plume > 0:
                bump0 = math.exp(-((s0 - 0.86) / 0.11) ** 2) * plume
                bump1 = math.exp(-((s1 - 0.86) / 0.11) ** 2) * plume
                wa += bump0
                wb += bump1
            r0 = 0.5 * wa
            r1 = 0.5 * wb
            rm = max(r0, r1)
            xmin = int(math.floor(min(px, qx) - rm - 1.5))
            xmax = int(math.ceil(max(px, qx) + rm + 1.5))
            ymin = int(math.floor(min(py, qy) - rm - 1.5))
            ymax = int(math.ceil(max(py, qy) + rm + 1.5))
            if xmax < 0 or ymax < 0 or xmin >= Ww or ymin >= Hh:
                px, py = qx, qy
                continue
            if xmin < 0: xmin = 0
            if ymin < 0: ymin = 0
            if xmax >= Ww: xmax = Ww - 1
            if ymax >= Hh: ymax = Hh - 1
            dx, dy = qx - px, qy - py
            L2 = dx * dx + dy * dy + 1e-9
            tc = s1  # colour param
            mr = cr + (tr - cr) * tc
            mg = cg + (tg - cg) * tc
            mb = cb + (tb - cb) * tc
            pr = cr + (tr - cr) * s0
            pg = cg + (tg - cg) * s0
            pb = cb + (tb - cb) * s0
            for yy in range(ymin, ymax + 1):
                fy = yy + 0.5
                for xx in range(xmin, xmax + 1):
                    fx = xx + 0.5
                    t = ((fx - px) * dx + (fy - py) * dy) / L2
                    if t < 0.0: t = 0.0
                    if t > 1.0: t = 1.0
                    ex = px + dx * t - fx
                    ey = py + dy * t - fy
                    dist = math.sqrt(ex * ex + ey * ey)
                    rr = r0 + (r1 - r0) * t
                    cov = rr - dist + 0.5
                    if rr < 0.5:
                        cov = cov * rr * 2.0 if cov < 1.0 else rr * 2.0
                    if cov <= 0.0:
                        continue
                    if cov > 1.0: cov = 1.0
                    a = cov * alpha
                    # avoid double-hitting joints too hard
                    rcol = pr + (mr - pr) * t
                    gcol = pg + (mg - pg) * t
                    bcol = pb + (mb - pb) * t
                    img[yy, xx, 0] += (rcol - img[yy, xx, 0]) * a
                    img[yy, xx, 1] += (gcol - img[yy, xx, 1]) * a
                    img[yy, xx, 2] += (bcol - img[yy, xx, 2]) * a
            px, py = qx, qy


def make_blades(seed=7):
    """static blade population. columns: x, y, height_m, width_px, lean0, bend0, base rgb, tip rgb, alpha, plume, phase, isfront"""
    rng = np.random.default_rng(seed)
    rows = []
    y = YH + 55.0
    while y < H + 40:
        dy = y - YH
        Z = F * HC / dy
        pxm = F / Z                         # px per metre at this row
        spacing = max(2.0, 0.045 * pxm)      # px between tufts
        n = int(W / spacing * 1.15)
        xs = rng.uniform(-40, W + 40, n)
        ys = y + rng.uniform(0, max(1.0, 0.05 * pxm), n)
        rows.append(np.stack([xs, ys], 1))
        y += max(1.3, 0.028 * pxm)
    P = np.concatenate(rows, 0)
    P = P[np.argsort(P[:, 1])]
    n = P.shape[0]
    x, y = P[:, 0], P[:, 1]
    dy = y - YH
    Z = F * HC / dy
    pxm = F / Z
    Xw = (x - CX) * Z / F
    # height field: clumpy, a little lower near the figure (a trodden patch)
    hn = np.random.default_rng(seed + 1)
    hm = rng.uniform(0.45, 1.15, n) * (0.85 + 0.3 * np.sin(Xw * 0.7 + Z * 0.33) * np.sin(Xw * 0.23 - Z * 0.51))
    Zf = F * HC / (FIG_Y - YH)
    Xf = (FIG_X - CX) * Zf / F
    dd2 = (Xw - Xf) ** 2 + ((Z - Zf) * 1.3) ** 2
    hm = hm * (1 - 0.40 * np.exp(-dd2 / 6.0))
    hgt = hm * pxm
    wpx = np.clip(rng.uniform(0.010, 0.022, n) * pxm, 0.45, 9)
    lean0 = rng.normal(-0.12, 0.16, n)
    bend0 = rng.normal(-0.25, 0.25, n)
    plume = np.where(rng.random(n) < 0.35, rng.uniform(0.010, 0.022, n) * pxm, 0.0)
    near = np.clip((y - YH) / (H - YH), 0, 1)
    v = rng.uniform(0, 1, n)
    # base colours: shadowed ochre at the root, pale gold / straw tips catching sky light
    base = np.stack([0.34 + 0.10 * v, 0.25 + 0.08 * v, 0.18 + 0.05 * v], 1)
    base = base * (1 + 0.5 * (1 - near))[:, None]
    tip = np.stack([0.88 + 0.08 * v, 0.77 + 0.08 * v, 0.56 + 0.08 * v], 1) * (0.94 + 0.12 * (x / W))[:, None]
    # some cooler, greyer stalks, and some warm rusty ones
    sel = rng.random(n) < 0.18
    tip[sel] = tip[sel] * np.array([0.82, 0.86, 0.92])
    sel = rng.random(n) < 0.10
    tip[sel] = tip[sel] * np.array([1.0, 0.85, 0.72])
    # atmospheric haze on far blades
    hz = np.clip(np.exp(-dy / 70.0) * 0.8, 0, 1)[:, None]
    base = base * (1 - hz) + HAZE[None, :] * hz
    tip = tip * (1 - hz) + HAZE[None, :] * hz
    fl = field_light(Xw, Z)[:, None] * (1 - 0.38 * np.clip((near - 0.55) / 0.45, 0, 1) ** 1.3)[:, None]
    base = base * fl
    tip = tip * fl
    alpha = np.clip(0.6 + 0.4 * near, 0, 1) * rng.uniform(0.75, 1.0, n)
    phase = rng.uniform(0, 1, n)
    B = np.zeros((n, 20), np.float32)
    B[:, 0], B[:, 1], B[:, 2], B[:, 3] = x, y, hgt, wpx
    B[:, 4], B[:, 5] = lean0, bend0
    B[:, 6:9], B[:, 9:12] = base, tip
    B[:, 12], B[:, 13] = alpha, plume
    B[:, 14] = phase
    B[:, 15] = Xw
    B[:, 16] = Z
    B[:, 17] = pxm
    return B


def wind_phase(Xw, Z, t):
    """travelling gust waves, periodic in t (t in [0,1) = one loop)"""
    warp = 0.9 * np.sin(Xw * 0.11 + 1.3) + 0.6 * np.sin(Z * 0.07 + Xw * 0.05)
    return 2 * np.pi * (t + Xw / 14.0) + 2 * np.pi * Z / 31.0 + warp


def blades_at(B, t):
    Bt = B.copy()
    ph = wind_phase(B[:, 15], B[:, 16], t)
    gust = 0.5 + 0.5 * np.sin(ph)
    gust = gust ** 1.5
    flutter = 0.04 * np.sin(2 * np.pi * (2 * t + B[:, 14]))
    Bt[:, 4] = B[:, 4] - 0.32 * gust + flutter
    Bt[:, 5] = B[:, 5] - 0.25 * gust
    # bent blades show their paler, sky-lit side
    sheen = (1.0 + 0.26 * gust)[:, None]
    Bt[:, 9:12] = np.clip(B[:, 9:12] * sheen, 0, 1)
    return Bt


def make_stalks(seed=17):
    rng = np.random.default_rng(seed)
    st = []
    for i in range(11):
        left = i < 7
        x = rng.uniform(-20, 230) if left else rng.uniform(900, 1100)
        y = rng.uniform(H + 10, H + 80)
        h = rng.uniform(330, 560) * (1.0 if left else 0.72)
        sp = []
        for j in range(rng.integers(34, 52)):
            sj = rng.uniform(0.60, 1.0)
            side = 1 if j % 2 == 0 else -1
            sp.append((sj, side * rng.uniform(0.25, 0.75), rng.uniform(9, 24) * (1.15 - 0.6 * (sj - 0.6)) * h / 450,
                       rng.uniform(1.6, 3.0), rng.random(), rng.uniform(0, 1)))
        st.append(dict(x=x, y=y, h=h, w=rng.uniform(2.4, 3.8), lean=rng.normal(-0.02, 0.06),
                       bend=rng.normal(-0.10, 0.06), ph=rng.random(), v=rng.random(), sp=sp))
    return st


def stalks_at(st, t, nseg=7):
    rows = []
    for d in st:
        dy = d["y"] - YH
        Z = F * HC / dy
        Xw = (d["x"] - CX) * Z / F
        g = 0.5 + 0.5 * math.sin(float(wind_phase(np.array([Xw]), np.array([Z]), t)[0]))
        g = g ** 1.5
        fl = 0.025 * math.sin(2 * math.pi * (2 * t + d["ph"]))
        lean = d["lean"] - 0.16 * g + fl
        bend = d["bend"] - 0.12 * g
        v = d["v"]
        rows.append([d["x"], d["y"], d["h"], d["w"], lean, bend,
                     0.11 + 0.04 * v, 0.08 + 0.03 * v, 0.06 + 0.02 * v,
                     0.42 + 0.1 * v, 0.31 + 0.07 * v, 0.21 + 0.05 * v, 1.0, 0.0])
        # stem polyline (same integration as draw_blades)
        pts = [(d["x"], d["y"])]
        px_, py_ = d["x"], d["y"]
        seg = d["h"] / nseg
        angs = []
        for k in range(nseg):
            sm = (k + 0.5) / nseg
            ang = lean * sm + bend * sm * sm
            px_ += math.sin(ang) * seg
            py_ -= math.cos(ang) * seg
            pts.append((px_, py_))
            angs.append(ang)
        for (sj, da, ln, w, ph, vv) in d["sp"]:
            f = sj * nseg
            k = min(int(f), nseg - 1)
            fr = f - k
            bx = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * fr
            by = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * fr
            ang = angs[k] + da - 0.25 * g + 0.10 * math.sin(2 * math.pi * (2 * t + ph))
            light = 0.75 + 0.25 * vv
            rows.append([bx, by, ln, w, ang, -0.25 * np.sign(da) * 0.5 - 0.2 * g,
                         0.30 * light, 0.22 * light, 0.15 * light,
                         0.86 * light, 0.68 * light, 0.46 * light, 1.0, 0.0])
    A = np.zeros((len(rows), 20), np.float32)
    A[:, :14] = np.array(rows, np.float32)
    return A


# ---------------------------------------------------------------- the figure
FIG_X, FIG_Y, FIG_H = 735.0, 1448.0, 130.0

def figure_layer(t):
    """returns (x0, y0, rgb, alpha) patch for the cloaked figure with a staff"""
    x0, y0 = int(FIG_X - 60), int(FIG_Y - FIG_H - 70)
    w, h = 120, int(FIG_H + 80)
    s = FIG_H / 120.0
    cx, fy = FIG_X, FIG_Y
    ph = 2 * np.pi * t
    hem = [1.2 * math.sin(ph + 0.0), 1.6 * math.sin(ph + 0.9), 2.0 * math.sin(ph + 1.7)]
    # cloak body silhouette (back view, hood up), wind pushing hem left
    top = fy - FIG_H
    body = [
        (cx - 3.5 * s, top + 1.5 * s), (cx + 1.0 * s, top + 0.0 * s), (cx + 4.0 * s, top + 1.0 * s),   # hood crown
        (cx + 7.0 * s, top + 5 * s), (cx + 7.8 * s, top + 11 * s), (cx + 7.2 * s, top + 16 * s),        # hood back
        (cx + 11 * s, top + 19 * s), (cx + 15.5 * s, top + 22.5 * s), (cx + 17 * s, top + 28 * s),     # right shoulder
        (cx + 17.2 * s, top + 45 * s), (cx + 18.5 * s, top + 70 * s), (cx + 20.5 * s, top + 95 * s),
        (cx + 22.5 * s + hem[0], fy - 3 * s), (cx + 17 * s + hem[1], fy + 0.5 * s),
        (cx + 6 * s, fy + 1.5 * s), (cx - 6 * s + hem[2], fy + 1.0 * s),
        (cx - 17 * s + 1.4 * hem[2], fy - 1.5 * s), (cx - 25 * s + 1.8 * hem[1], fy - 5 * s),        # trailing hem
        (cx - 22 * s + 1.2 * hem[0], top + 92 * s), (cx - 18.5 * s, top + 62 * s),
        (cx - 16.5 * s, top + 36 * s), (cx - 15.5 * s, top + 26 * s),
        (cx - 12 * s, top + 21 * s), (cx - 8.0 * s, top + 17 * s),                                     # left shoulder
        (cx - 8.6 * s, top + 10 * s), (cx - 7.0 * s, top + 4.5 * s),
    ]
    a_body = poly_mask(h, w, [body], ss=6, offset=(x0, y0))
    # staff held in the right hand, leaning slightly
    sx0, sy0 = cx + 24 * s, fy + 2
    sx1, sy1 = cx + 20.5 * s, top - 26 * s
    st = [(sx0 - 1.3, sy0), (sx1 - 1.0, sy1), (sx1 - 2.6, sy1 - 3.0), (sx1 - 1.0, sy1 - 6.5), (sx1 + 1.6, sy1 - 6.0), (sx1 + 1.0, sy1 - 4.6), (sx1 - 0.4, sy1 - 4.8), (sx1 - 0.9, sy1 - 3.0), (sx1 + 0.9, sy1 - 0.5), (sx0 + 1.3, sy0)]
    hand = [(cx + 16 * s, top + 46 * s), (cx + 22.5 * s, top + 44 * s), (cx + 23.5 * s, top + 51 * s), (cx + 17 * s, top + 54 * s)]
    a_staff = poly_mask(h, w, [st], ss=6, offset=(x0, y0))
    a_hand = poly_mask(h, w, [hand], ss=6, offset=(x0, y0))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    X = xx + x0 + 0.5
    Y = yy + y0 + 0.5
    # cloak shading: ochre-red, lit rim on the right (afterglow), folds
    rel = (X - cx) / (18 * s)
    base = mix(col(0.30, 0.10, 0.07), col(0.64, 0.25, 0.12), S(0.45 + 0.65 * rel)[..., None])
    fold = 0.0
    for fx_, k in [(-0.55, 0.9), (-0.15, 0.7), (0.25, 0.8), (0.6, 0.6)]:
        spread = fx_ * (1 + 0.6 * S((Y - top) / FIG_H))
        fold = fold + k * np.exp(-((rel - spread) / 0.09) ** 2) * S((Y - top - 28 * s) / 30)
    base = base * (1 - 0.22 * fold)[..., None]
    rim = np.exp(-((rel - 0.92) / 0.10) ** 2) * S((Y - top - 8 * s) / 20)
    base = mix(base, col(0.95, 0.55, 0.32), (rim * 0.55)[..., None])
    # hood: a little darker, cooler top from sky
    hood = S((top + 22 * s - Y) / 6)
    base = mix(base, base * col(0.80, 0.82, 0.92), (hood * 0.5)[..., None])
    # lower hem darkened by grass shadow
    base = base * (1 - 0.35 * smoothstep(fy - 40 * s, fy, Y))[..., None]
    rgb = base * a_body[..., None]
    staffc = mix(col(0.20, 0.13, 0.09), col(0.75, 0.50, 0.32), S((X - (sx1 + (sx0 - sx1) * (Y - sy1) / (sy0 - sy1))) + 0.5)[..., None] * 0.6)
    rgb = mix(rgb, staffc, a_staff[..., None])
    rgb = mix(rgb, col(0.55, 0.24, 0.12), a_hand[..., None])
    alpha = S(a_body + a_staff + a_hand)
    return x0, y0, rgb, alpha


# ---------------------------------------------------------------- dust motes
def motes(img, t):
    rng = np.random.default_rng(55)
    for i in range(70):
        bx, by = rng.uniform(0, W), rng.uniform(1150, 1900)
        r = rng.uniform(3, 14)
        n = rng.integers(1, 3)
        ph = rng.random()
        a = 2 * np.pi * (t * n + ph)
        x = bx + r * math.cos(a) - 6 * math.sin(2 * np.pi * t + ph * 3)
        y = by + 0.6 * r * math.sin(a)
        tw = max(0.0, math.sin(2 * np.pi * (t + ph * 2))) ** 3
        size = rng.uniform(0.7, 1.8)
        b = rng.uniform(0.35, 1.0) * (0.15 + 0.85 * tw)
        x0, y0 = int(x) - 4, int(y) - 4
        if x0 < 0 or y0 < 0 or x0 + 9 >= W or y0 + 9 >= H:
            continue
        gy_, gx_ = np.mgrid[y0:y0 + 9, x0:x0 + 9].astype(np.float32) + 0.5
        g = np.exp(-((gx_ - x) ** 2 + (gy_ - y) ** 2) / (size * size))
        img[y0:y0 + 9, x0:x0 + 9] += (b * g)[..., None] * col(1.0, 0.88, 0.70)


# ---------------------------------------------------------------- frame assembly
class Scene:
    def __init__(self):
        t0 = time.time()
        bg = sky_layer()
        bg = planet_layer(bg)
        bg = clouds_and_stars(bg)
        bloom = gaussian_filter(np.maximum(bg - 0.62, 0), (14, 14, 0))
        self.bg = bg + 0.55 * bloom
        self.vrgb, self.va, self.vy0 = vessel_layer()
        g, self.Z, self.Xw = ground_static()
        self.trgb, self.ta, self.ty0 = far_trees()
        self.ground = g
        self.lights = spine_lights()
        self.B = make_blades()
        self.stalks = make_stalks()
        fy = FIG_Y
        self.back = self.B[:, 1] <= fy + 1
        rng = np.random.default_rng(999)
        # painted grain: fine, locked to the canvas
        self.grain = (noise(H, W, 1.2, 1.2, 501) * 0.6 + noise(H, W, 3.0, 3.0, 502) * 0.4).astype(np.float32)
        self.spatter = (rng.random((H, W)) < 0.004).astype(np.float32) * rng.uniform(-1, 1, (H, W)).astype(np.float32)
        self.spatter = gaussian_filter(self.spatter, 0.6)
        # haze bank texture for slow drift (crossfaded)
        self.haze_tex = noise(260, W + 400, 18, 260, 601)
        print(f"static built in {time.time() - t0:.1f}s", flush=True)

    def frame(self, fi):
        t = fi / NF
        img = self.bg.copy()
        # vessel with imperceptible periodic drift (sub-pixel, cubic resample)
        dyv = 1.1 * math.sin(2 * np.pi * t)
        dxv = 0.6 * math.sin(2 * np.pi * t + 0.8)
        vr = self.vrgb
        va = self.va
        if abs(dyv) > 1e-4 or abs(dxv) > 1e-4:
            from scipy.ndimage import shift as ndshift
            va = np.clip(ndshift(self.va, (dyv, dxv), order=3, mode="constant"), 0, 1)
            vr = np.stack([ndshift(self.vrgb[..., k], (dyv, dxv), order=3, mode="constant") for k in range(3)], -1)
        y0 = self.vy0
        sub = img[y0:y0 + va.shape[0]]
        sub *= (1 - va[..., None])
        sub += vr
        # spine lights
        for (x, y, c, n, ph, sz) in self.lights:
            x += dxv; y += dyv
            on = 0.5 + 0.5 * math.cos(2 * np.pi * (t * n + ph))
            on = on ** 6
            if on < 0.01:
                continue
            xi, yi = int(x) - 5, int(y) - 5
            gy_, gx_ = np.mgrid[yi:yi + 11, xi:xi + 11].astype(np.float32) + 0.5
            d2 = (gx_ - x) ** 2 + (gy_ - y) ** 2
            g = np.exp(-d2 / (0.6 * sz) ** 2) * 0.9 + np.exp(-d2 / (2.2 * sz) ** 2) * 0.18
            img[yi:yi + 11, xi:xi + 11] += (on * g)[..., None] * c
        # glint on the prow tip, catching the last light
        gx, gy = PROW[0] - 3 + dxv, PROW[1] - 1 + dyv
        xi, yi = int(gx) - 30, int(gy) - 30
        gy_, gx_ = np.mgrid[yi:yi + 61, xi:xi + 61].astype(np.float32) + 0.5
        ddx, ddy = gx_ - gx, gy_ - gy
        r2 = ddx * ddx + ddy * ddy
        pulse = 0.85 + 0.15 * math.sin(2 * np.pi * t)
        gl = (np.exp(-r2 / 3.0) * 0.9 + np.exp(-r2 / 60.0) * 0.12
              + np.exp(-(ddy ** 2) / 0.5) * np.exp(-np.abs(ddx) / 9.0) * 0.35
              + np.exp(-(ddx ** 2) / 0.5) * np.exp(-np.abs(ddy) / 5.0) * 0.18) * pulse
        img[yi:yi + 61, xi:xi + 61] += gl[..., None] * col(1.0, 0.86, 0.66)
        # haze bank sitting on the horizon, drifting slowly (crossfaded drift)
        hb_y0 = int(YH - 200)
        off = 60.0
        # drift crossfaded between two copies one period apart -> seamless
        tex1 = self._hz(off + off * t)
        tex2 = self._hz(off * t)
        tex = (tex1 * (1 - t) + tex2 * t) / math.sqrt((1 - t) ** 2 + t ** 2)
        yy = np.arange(hb_y0, hb_y0 + 260, dtype=np.float32)[:, None]
        prof = np.exp(-((yy - (YH - 12)) / 46.0) ** 2) * 0.55 + np.exp(-((yy - (YH - 50)) / 90.0) ** 2) * 0.25
        hzA = S(prof * (0.85 + 0.35 * tex))
        # thin airbrushed stratus streaks drifting in front of the vessel's underside
        streak = (np.exp(-((yy - 1118) / 7.0) ** 2) * 0.55 + np.exp(-((yy - 1146) / 5.0) ** 2) * 0.45
                  + np.exp(-((yy - 1086) / 4.0) ** 2) * 0.30)
        hzA = S(hzA + streak * S(0.35 + 0.9 * tex) * (0.6 + 0.4 * np.linspace(1, 0, W)[None, :]))
        reg = img[hb_y0:hb_y0 + 260]
        over(reg, HAZE, hzA)
        # ground below horizon
        gy0 = int(YH)
        gnd = self.ground[gy0:].copy()
        # wind sheen rolling through the far field (where blades are too small to draw)
        Zg, Xg = self.Z[gy0:], self.Xw[gy0:]
        ph = wind_phase(Xg, Zg, t)
        dyg = np.arange(gy0, H, dtype=np.float32)[:, None] - YH
        wl = (dyg / 14.0)       # screen wavelength proxy
        amp = 0.07 * S(wl / 3.0) * (1 - 0.6 * smoothstep(400, 700, dyg))
        gnd *= (1 + amp * (np.sin(ph) ** 1 * 0.9))[..., None]
        img[gy0:] = gnd
        reg = img[self.ty0:self.ty0 + self.ta.shape[0]]
        reg *= (1 - self.ta[..., None])
        reg += self.trgb * self.ta[..., None]
        # grass behind the figure
        Bt = blades_at(self.B, t)
        draw_blades(img, Bt[self.back], 7)
        # figure
        fx0, fy0, frgb, fa = figure_layer(t)
        reg = img[fy0:fy0 + fa.shape[0], fx0:fx0 + fa.shape[1]]
        reg *= (1 - fa[..., None])
        reg += frgb
        # grass in front
        draw_blades(img, Bt[~self.back], 7)
        draw_blades(img, stalks_at(self.stalks, t), 7)
        # dust motes
        motes(img, t)
        # grain + spatter (locked)
        img *= (1 + 0.022 * self.grain + 0.05 * self.spatter)[..., None]
        # gentle vignette
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        vg = 1 - 0.18 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.55) / (H * 0.7)) ** 2)
        img *= vg[..., None]
        return img

    def _hz(self, o):
        i = int(o)
        f = o - i
        a = self.haze_tex[:, i:i + W]
        b = self.haze_tex[:, i + 1:i + 1 + W]
        return a * (1 - f) + b * f


def to8(img, seed=0):
    rng = np.random.default_rng(1)
    dither = rng.uniform(-0.5, 0.5, img.shape).astype(np.float32)  # static dither, locked
    return np.clip(img * 255 + dither + 0.5, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        fi = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "work", "still.png")
        sc = Scene()
        t0 = time.time()
        im = sc.frame(fi)
        print(f"frame in {time.time() - t0:.1f}s")
        Image.fromarray(to8(im)).save(out)
    elif mode == "frames":
        a, b = int(sys.argv[2]), int(sys.argv[3])
        od = os.path.join(HERE, "work", "frames")
        os.makedirs(od, exist_ok=True)
        sc = Scene()
        for fi in range(a, b):
            t0 = time.time()
            im = sc.frame(fi)
            Image.fromarray(to8(im)).save(os.path.join(od, f"f{fi:03d}.png"))
            print(f"frame {fi} {time.time() - t0:.1f}s", flush=True)
