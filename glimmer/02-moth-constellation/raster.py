"""Numba rasterisers: moths, star-filter sparkles, dust streaks."""
import numpy as np
from numba import njit

# jewel palette, linear RGB, cyclic
PAL = np.array([
    (0.80, 0.03, 0.10),   # 0 ruby
    (1.00, 0.26, 0.46),   # 1 rose
    (1.00, 0.64, 0.14),   # 2 gold
    (0.10, 0.82, 0.38),   # 3 emerald
    (0.02, 0.66, 0.92),   # 4 teal / cyan
    (0.10, 0.24, 1.00),   # 5 sapphire
    (0.50, 0.14, 1.00),   # 6 amethyst
    (0.90, 0.08, 0.74),   # 7 magenta
], np.float32)


@njit(cache=True, inline='always')
def hash3(x, y, z):
    h = (x * 73856093) ^ (y * 19349663) ^ (z * 83492791)
    h = h & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x45d9f3b) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x45d9f3b) & 0xFFFFFFFF
    h ^= h >> 16
    return h / 4294967296.0


@njit(cache=True, inline='always')
def pal(p, out):
    n = 8
    p = p % n
    if p < 0:
        p += n
    i = int(p)
    f = p - i
    j = (i + 1) % n
    # smooth the interpolation a little
    f = f * f * (3 - 2 * f)
    for c in range(3):
        out[c] = PAL[i, c] * (1 - f) + PAL[j, c] * f


@njit(cache=True, inline='always')
def clamp01(x):
    if x < 0:
        return 0.0
    if x > 1:
        return 1.0
    return x


@njit(cache=True, inline='always')
def edge_setup(E, k, ax, ay, bx, by, cx, cy):
    # line through a->b with outward normal (away from centroid c)
    nx = -(by - ay)
    ny = bx - ax
    ln = np.sqrt(nx * nx + ny * ny) + 1e-9
    nx /= ln
    ny /= ln
    if nx * (cx - ax) + ny * (cy - ay) > 0:
        nx = -nx
        ny = -ny
    E[k, 0] = nx
    E[k, 1] = ny
    E[k, 2] = nx * ax + ny * ay


@njit(cache=True, inline='always')
def poly_sd(E, x, y, kk):
    # smooth max of the edge distances -> rounded corners
    acc = 0.0
    for k in range(4):
        acc += np.exp((E[k, 0] * x + E[k, 1] * y - E[k, 2]) / kk)
    return kk * np.log(acc)


@njit(cache=True)
def draw_moths(rgb, alp, X, Y, S, A, OPEN, BEAT, HUE, HSP, VAL, TINT, SAT, EYE, SEED,
               frame, glx, gly, glc, gli, gcount, gmax, gprob, emissive):
    """Draw moths (premultiplied over-compositing) into rgb/alp.

    Pinned-specimen silhouette: polygonal fore/hind wings with rounded corners.
    X,Y centre; S half-span px; A heading angle (head direction, image coords);
    OPEN apparent wing openness (0..1, foreshortening of the beat); BEAT beat phase;
    HUE palette position; HSP hue spread across wing; VAL brightness; TINT light colour (N,3);
    SAT saturation; EYE eyespot style (0 none, 1 forewing, 2 hindwing, 3 both); SEED int.
    """
    Hh, Ww = alp.shape
    col = np.zeros(3, np.float32)
    c2 = np.zeros(3, np.float32)
    c3 = np.zeros(3, np.float32)
    EF = np.zeros((4, 3))
    EH = np.zeros((4, 3))
    n = X.shape[0]
    for m in range(n):
        s = S[m]
        if s < 1.0:
            continue
        cx = X[m]
        cy = Y[m]
        ca = np.cos(A[m])
        sa = np.sin(A[m])
        w = max(OPEN[m], 0.08)
        bt = BEAT[m]
        cbt = np.cos(bt)
        sheen_pos = 0.55 + 0.40 * np.sin(bt)
        sd = SEED[m]
        r1 = hash3(sd, 11, 3)
        r2 = hash3(sd, 12, 5)
        r3 = hash3(sd, 13, 7)
        r4 = hash3(sd, 14, 9)
        r5 = hash3(sd, 15, 2)
        sheen_amp = 0.35 + 0.65 * (0.5 + 0.5 * np.cos(bt * 2.0 + r5 * 6.28))
        hue0 = HUE[m]
        hsp = HSP[m]
        val = VAL[m]
        sat = SAT[m]
        tr = TINT[m, 0]
        tg = TINT[m, 1]
        tb = TINT[m, 2]
        eye = EYE[m]
        if s < 8.0:
            eye = 0
        # forewing polygon (right half; mirrored)
        apx = 1.0
        apy = 0.30 + 0.12 * r1
        tox = 0.66 + 0.08 * r2
        toy = -0.20 - 0.10 * r3
        fcx = (0.05 + apx + tox + 0.07) * 0.25
        fcy = (0.17 + apy + toy - 0.06) * 0.25
        edge_setup(EF, 0, 0.05, 0.17, apx, apy, fcx, fcy)
        edge_setup(EF, 1, apx, apy, tox, toy, fcx, fcy)
        edge_setup(EF, 2, tox, toy, 0.07, -0.06, fcx, fcy)
        edge_setup(EF, 3, 0.07, -0.06, 0.05, 0.17, fcx, fcy)
        # hindwing polygon
        hox = 0.62 + 0.08 * r4
        hoy = -0.10
        hlx = 0.40 + 0.06 * r1
        hly = -0.62 - 0.08 * r2
        hcx = (0.05 + hox + hlx + 0.05) * 0.25
        hcy = (0.02 + hoy + hly - 0.38) * 0.25
        edge_setup(EH, 0, 0.05, 0.02, hox, hoy, hcx, hcy)
        edge_setup(EH, 1, hox, hoy, hlx, hly, hcx, hcy)
        edge_setup(EH, 2, hlx, hly, 0.05, -0.38, hcx, hcy)
        edge_setup(EH, 3, 0.05, -0.38, 0.05, 0.02, hcx, hcy)
        rf = 0.06
        rh = 0.10
        er = (0.10 + 0.05 * r3) * min(1.0, 0.5 + s / 24.0)
        ehue = hue0 + 2.5 + 3.0 * r4
        nveins = 4.5 + 2.0 * r2
        pm_off = r5 * 6.28
        R = s * 1.15 + 2
        x0 = max(int(cx - R), 0)
        x1 = min(int(cx + R) + 1, Ww)
        y0 = max(int(cy - R), 0)
        y1 = min(int(cy + R) + 1, Hh)
        px_scale = s * w  # px per unit across the span (smallest)
        hl_on = s > 12.0
        for py in range(y0, y1):
            for px in range(x0, x1):
                dx = px + 0.5 - cx
                dy = py + 0.5 - cy
                v = -(dx * ca + dy * sa) / s   # +v toward the head... flipped below
                v = -v
                u = (-dx * sa + dy * ca) / s
                au = abs(u)
                uu = au / w
                a = 0.0
                cr = 0.0
                cg = 0.0
                cb = 0.0
                gl = 0.0
                # ---- hindwing
                dh = poly_sd(EH, uu, v, rh) - rh * 0.25
                if dh < 0.02:
                    al = clamp01(-dh * px_scale + 0.5)
                    if al > 0:
                        pal(hue0 + 0.6 + hsp * (0.7 * uu - 0.4 * v) + 0.25 * cbt, col)
                        root = 0.25 + 0.75 * clamp01(uu * 2.2)
                        sh = sheen_amp * np.exp(-((uu - sheen_pos * 0.8) / 0.26) ** 2)
                        k = val * root * (0.45 + 1.3 * sh) * (0.78 + 0.44 * hash3(px, py, sd + 9))
                        cr = col[0] * k
                        cg = col[1] * k
                        cb = col[2] * k
                        if dh > -0.07:
                            mk = 0.55
                            if dh > -0.035 and ((uu * 9.0 - v * 9.0 + 20.0) % 1.0) < 0.35:
                                mk = 1.3
                            cr *= mk
                            cg *= mk
                            cb *= mk
                        if eye == 2 or eye == 3:
                            ex = uu - 0.36
                            ey = v + 0.30
                            rr = np.sqrt(ex * ex + ey * ey) / (er * 1.2)
                            if rr < 1.0:
                                if rr < 0.36:
                                    cr *= 0.08
                                    cg *= 0.08
                                    cb *= 0.10
                                    if hl_on and (ex + 0.02) ** 2 + (ey - 0.02) ** 2 < (er * 0.13) ** 2:
                                        cr = cg = cb = 0.9 * val
                                elif rr < 0.72:
                                    pal(ehue, c3)
                                    k2 = val * (0.9 + 0.8 * sh)
                                    cr = c3[0] * k2
                                    cg = c3[1] * k2
                                    cb = c3[2] * k2
                                    gl += 0.5
                                elif rr < 0.86:
                                    cr *= 0.15
                                    cg *= 0.15
                                    cb *= 0.15
                                else:
                                    cr = cr * 0.6 + 0.35 * val
                                    cg = cg * 0.6 + 0.30 * val
                                    cb = cb * 0.6 + 0.18 * val
                        gl += sh
                        a = al
                # ---- forewing (on top)
                df = poly_sd(EF, uu, v, rf) - rf * 0.2
                if df < 0.02:
                    al = clamp01(-df * px_scale + 0.5)
                    if al > 0:
                        pal(hue0 + hsp * (0.9 * uu + 0.35 * v) + 0.35 * cbt, col)
                        root = 0.22 + 0.78 * clamp01(uu * 2.0)
                        sh = sheen_amp * np.exp(-((uu - sheen_pos) / 0.22) ** 2)
                        k = val * root * (0.42 + 1.5 * sh) * (0.78 + 0.44 * hash3(px, py, sd + 5))
                        spc = sh * sh * val * 0.7
                        fr_ = col[0] * k + spc * (0.5 + 0.5 * col[0])
                        fg_ = col[1] * k + spc * (0.5 + 0.5 * col[1])
                        fb_ = col[2] * k + spc * (0.5 + 0.5 * col[2])
                        # veins radiating from the root
                        phi = np.arctan2(v - 0.04, uu + 0.02)
                        vf = abs(((phi * nveins + r1 + 20.0) % 1.0) - 0.5)
                        if vf < 0.07 and uu > 0.18:
                            fr_ *= 0.5
                            fg_ *= 0.5
                            fb_ *= 0.5
                        # wavy postmedial line
                        pm = abs(uu - (0.62 + 0.035 * np.sin(v * 16.0 + pm_off)))
                        if pm < 0.03:
                            pal(hue0 + 1.6, c2)
                            fr_ = fr_ * 0.3 + c2[0] * val * 1.1
                            fg_ = fg_ * 0.3 + c2[1] * val * 1.1
                            fb_ = fb_ * 0.3 + c2[2] * val * 1.1
                        elif pm < 0.06:
                            fr_ *= 0.55
                            fg_ *= 0.55
                            fb_ *= 0.55
                        # margin band with chequered fringe
                        if df > -0.07:
                            mk = 0.55
                            if df > -0.03 and ((v * 11.0 + uu * 4.0 + 20.0) % 1.0) < 0.3:
                                mk = 1.4
                            fr_ *= mk
                            fg_ *= mk
                            fb_ *= mk
                        if eye == 1 or eye == 3:
                            ex = uu - 0.48
                            ey = v - 0.10
                            rr = np.sqrt(ex * ex + ey * ey) / er
                            if rr < 1.0:
                                if rr < 0.34:
                                    fr_ *= 0.06
                                    fg_ *= 0.06
                                    fb_ *= 0.08
                                    if hl_on and (ex + 0.02) ** 2 + (ey - 0.02) ** 2 < (er * 0.14) ** 2:
                                        fr_ = fg_ = fb_ = 1.0 * val
                                elif rr < 0.70:
                                    pal(ehue + 0.15 * np.sin(np.arctan2(ey, ex) * 9.0), c3)
                                    k2 = val * (1.0 + 0.9 * sh)
                                    fr_ = c3[0] * k2
                                    fg_ = c3[1] * k2
                                    fb_ = c3[2] * k2
                                    gl += 0.6
                                elif rr < 0.84:
                                    fr_ *= 0.12
                                    fg_ *= 0.12
                                    fb_ *= 0.12
                                else:
                                    fr_ = fr_ * 0.6 + 0.4 * val
                                    fg_ = fg_ * 0.6 + 0.34 * val
                                    fb_ = fb_ * 0.6 + 0.2 * val
                        cr = cr * (1 - al) + fr_ * al
                        cg = cg * (1 - al) + fg_ * al
                        cb = cb * (1 - al) + fb_ * al
                        gl = gl * (1 - al) + sh * al
                        a = a + al * (1 - a)
                # ---- body
                bd = (u / (0.062 + 0.02 * clamp01(1 - abs(v + 0.1) * 2.5))) ** 2 + ((v + 0.10) / 0.40) ** 2
                if bd < 1.0:
                    al = clamp01((1.0 - np.sqrt(bd)) * s * 0.12 + 0.3)
                    fur = 0.6 + 0.4 * hash3(px, py, sd)
                    ring = 0.75 + 0.25 * np.cos((v + 0.06) * 28.0)
                    k = val * fur * ring
                    br_ = 0.16 * k
                    bg_ = 0.09 * k
                    bb_ = 0.12 * k
                    if v > 0.05:
                        br_ *= 2.4
                        bg_ *= 2.0
                        bb_ *= 1.4
                    cr = cr * (1 - al) + br_ * al
                    cg = cg * (1 - al) + bg_ * al
                    cb = cb * (1 - al) + bb_ * al
                    a = a + al * (1 - a)
                hd = (u / 0.10) ** 2 + ((v - 0.33) / 0.08) ** 2
                if hd < 1.0:
                    al = clamp01((1.0 - np.sqrt(hd)) * s * 0.15 + 0.2)
                    cr = cr * (1 - al) + 0.30 * val * al
                    cg = cg * (1 - al) + 0.20 * val * al
                    cb = cb * (1 - al) + 0.18 * val * al
                    a = a + al * (1 - a)
                # feathery antennae on the larger moths
                if s > 13.0 and v > 0.34:
                    for sgn in (-1.0, 1.0):
                        ax_ = sgn * 0.5
                        ay_ = 0.866
                        tt = (u * ax_ + (v - 0.36) * ay_)
                        if tt > 0 and tt < 0.42:
                            pd = abs(u * ay_ - (v - 0.36) * ax_)
                            wdt = 0.012 + 0.035 * np.sin(tt / 0.42 * 3.14159) * (0.5 + 0.5 * np.cos(tt * 110.0))
                            if pd < wdt + 0.6 / s:
                                al = clamp01((wdt + 0.6 / s - pd) * s) * 0.7
                                cr = cr * (1 - al) + 0.22 * val * al
                                cg = cg * (1 - al) + 0.18 * val * al
                                cb = cb * (1 - al) + 0.16 * val * al
                                a = a + al * (1 - a)
                if a <= 0.002:
                    continue
                lum = 0.3 * cr + 0.55 * cg + 0.15 * cb
                cr = lum + (cr - lum) * sat
                cg = lum + (cg - lum) * sat
                cb = lum + (cb - lum) * sat
                cr *= tr
                cg *= tg
                cb *= tb
                # scale glitter: re-seeded every drawing
                hz = hash3(px, py, frame * 7919 + sd)
                pg = 0.015 + 0.09 * gl
                if hz < pg:
                    q = hz / pg
                    bump = (1.0 + 2.5 * (1.0 - q) ** 3) * (0.6 + gl)
                    cr *= bump
                    cg *= bump
                    cb *= bump
                cr *= emissive
                cg *= emissive
                cb *= emissive
                rgb[py, px, 0] = rgb[py, px, 0] * (1 - a) + cr * a
                rgb[py, px, 1] = rgb[py, px, 1] * (1 - a) + cg * a
                rgb[py, px, 2] = rgb[py, px, 2] * (1 - a) + cb * a
                alp[py, px] = alp[py, px] * (1 - a) + a
                hz2 = hash3(px * 3 + 1, py * 5 + 2, frame * 104729 + sd * 3)
                p2 = gprob * a * (0.15 + gl) * min(val, 2.0) ** 0.6
                if hz2 < p2 and gcount[0] < gmax:
                    gi = gcount[0]
                    glx[gi] = px + 0.5
                    gly[gi] = py + 0.5
                    lm2 = lum * (tr + tg + tb) / 3 + 1e-3
                    glc[gi, 0] = clamp01(cr / lm2 * 0.5)
                    glc[gi, 1] = clamp01(cg / lm2 * 0.5)
                    glc[gi, 2] = clamp01(cb / lm2 * 0.5)
                    gli[gi] = (0.3 + gl) * min(val, 2.0) ** 0.75 * emissive
                    gcount[0] = gi + 1


@njit(cache=True, inline='always')
def splat(img, x, y, r, g, b):
    Hh = img.shape[0]
    Ww = img.shape[1]
    ix = int(np.floor(x - 0.5))
    iy = int(np.floor(y - 0.5))
    fx = x - 0.5 - ix
    fy = y - 0.5 - iy
    for oy in range(2):
        yy = iy + oy
        if yy < 0 or yy >= Hh:
            continue
        wy = fy if oy == 1 else 1 - fy
        for ox in range(2):
            xx = ix + ox
            if xx < 0 or xx >= Ww:
                continue
            wx = fx if ox == 1 else 1 - fx
            wgt = wx * wy
            img[yy, xx, 0] += r * wgt
            img[yy, xx, 1] += g * wgt
            img[yy, xx, 2] += b * wgt


@njit(cache=True)
def draw_stars(img, X, Y, C, I, L, NP, ROT, HALO):
    """Star-filter sparkles: core + halo + n-point flares with chromatic fringe."""
    Hh = img.shape[0]
    Ww = img.shape[1]
    for k in range(X.shape[0]):
        x = X[k]
        y = Y[k]
        it = I[k]
        if it <= 0:
            continue
        cr = C[k, 0]
        cg = C[k, 1]
        cb = C[k, 2]
        # core (whiter than the tint) + halo
        hs = HALO[k]
        rad = int(hs * 3 + 2)
        xi = int(x)
        yi = int(y)
        for py in range(max(yi - rad, 0), min(yi + rad + 1, Hh)):
            for px in range(max(xi - rad, 0), min(xi + rad + 1, Ww)):
                dx = px + 0.5 - x
                dy = py + 0.5 - y
                d2 = dx * dx + dy * dy
                core = np.exp(-d2 / 0.9) * it
                halo = np.exp(-d2 / (2 * hs * hs)) * it * 0.10
                img[py, px, 0] += core * (0.55 + 0.45 * cr) + halo * cr
                img[py, px, 1] += core * (0.55 + 0.45 * cg) + halo * cg
                img[py, px, 2] += core * (0.55 + 0.45 * cb) + halo * cb
        ln = L[k]
        if ln < 2.5:
            continue
        npt = NP[k]
        for j in range(npt):
            th = ROT[k] + j * 6.283185307 / npt
            lj = ln
            if npt == 8 and j % 2 == 1:
                lj = ln * 0.45
            ct = np.cos(th)
            st = np.sin(th)
            # chromatic fringe: channel lengths differ, giving coloured tips
            steps = int(lj * 1.12 * 2) + 1
            for sidx in range(1, steps):
                t = sidx * 0.5
                fr = t / lj
                base = it * 0.42 * np.exp(-4.0 * fr) * (1 - fr * 0.3)
                # red reaches further, blue shorter
                ar = base * clamp01((1.12 - fr) * 6) * (0.65 + 0.35 * cr)
                ag = base * clamp01((1.0 - fr) * 6) * (0.65 + 0.35 * cg)
                ab = base * clamp01((0.9 - fr) * 6) * (0.65 + 0.35 * cb)
                if ar + ag + ab < 1e-4:
                    break
                splat(img, x + ct * t, y + st * t, ar, ag, ab)


@njit(cache=True)
def draw_streaks(img, X, Y, DX, DY, C, I):
    """short motion streaks (falling glitter dust)."""
    for k in range(X.shape[0]):
        it = I[k]
        if it <= 0:
            continue
        ln = np.sqrt(DX[k] ** 2 + DY[k] ** 2)
        n = int(ln * 2) + 1
        for j in range(n + 1):
            f = j / max(n, 1)
            # head bright, tail fading
            w = it * (0.25 + 0.75 * f) / (n + 1) * 2.2
            splat(img, X[k] - DX[k] * (1 - f), Y[k] - DY[k] * (1 - f), C[k, 0] * w, C[k, 1] * w, C[k, 2] * w)
