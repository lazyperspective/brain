"""Per-frame animation + physical print/material/camera rendering."""
import math
import numpy as np
from scipy import ndimage as ndi
from fields import *
import layers as LY
import engrave_portrait as EP

NF = 150

PAPER = np.array([0.935, 0.915, 0.858], F32)
INK_K = np.array([0.085, 0.095, 0.13], F32)
INK_T = np.array([0.10, 0.30, 0.31], F32)
INK_B = np.array([0.43, 0.13, 0.12], F32)
INK_R = np.array([0.74, 0.12, 0.10], F32)
UND = [np.array(c, F32) for c in ((0.98, 0.80, 0.70), (0.80, 0.90, 0.78), (0.76, 0.82, 0.96))]


# ------------------------------------------------------------- motion curves
def tick(tau, offset=0.0):
    """clockwork escapement: 5 ticks per loop, each eased with overshoot."""
    s = (tau * 5.0 - offset) % 5.0
    k = math.floor(s); p = s - k
    d = 0.30
    if p < d:
        x = p / d
        c1 = 1.70158 * 1.4; c3 = c1 + 1
        e = 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2   # easeOutBack
    else:
        e = 1.0
    return (k + e)


def gear_angle(g, tau):
    if g['name'] in ('A', 'B'):
        rot = tick(tau, 0.0) * 2 * math.pi / LY.GEARS[0]['N']
    else:
        rot = -tick(tau, 0.5) * 2 * math.pi / LY.GEARS[2]['N']
    return g['phase0'] + g['ratio'] * rot


def ship_state(tau):
    """position (final px), scale, rotation for the ship, or None."""
    T_END = 0.90
    if tau >= T_END:
        return None
    u = tau / T_END
    P0 = np.array(LY.SHIP_START); P1 = np.array((830.0, 1846.0))
    P2 = np.array((870.0, 1200.0)); P3 = np.array(EP_PUPIL)
    # arc-length-ish easing: slow along the border, gliding into the eye
    s = u ** 1.08
    b = lambda s: (1 - s) ** 3 * P0 + 3 * (1 - s) ** 2 * s * P1 + 3 * (1 - s) * s * s * P2 + s ** 3 * P3
    pos = b(s)
    tan = b(min(s + 1e-3, 1)) - b(max(s - 1e-3, 0))
    rem = np.linalg.norm(P3 - pos)
    scale = 0.205 * min(1.0, (rem / 900.0)) ** 0.85
    ang = math.atan2(-tan[1], -tan[0])  # bow points -x in sprite space
    ang = max(-0.45, min(0.45, ang)) * 0.6
    ang += 0.05 * math.sin(2 * math.pi * tau * 7) + 0.03 * math.sin(2 * math.pi * tau * 11 + 1)
    pos = pos + np.array([0.0, 2.5 * math.sin(2 * math.pi * tau * 7 + 0.5)]) * min(1, rem / 300)
    return pos, scale, ang


def _pupil():
    pc = EP.local_to_screen(EP.EYE_C + 0.135 * EP.gaze_local())
    return (pc[0], pc[1])


EP_PUPIL = _pupil()


# ------------------------------------------------------------- dynamic inks
def gear_cov(g, gs, alpha):
    R = g['R']; m = g['m']; N = g['N']; sym = g['sym']
    r = gs['r']; tp = gs['t'] - alpha
    tooth = np.clip(1.7 * np.cos(N * tp), -1, 1)
    rout = R - 0.125 * m + 1.125 * m * tooth
    body = np.clip((rout - r) * SS + 0.5, 0, 1)
    e = r - rout
    cov = np.clip((0.65 - np.abs(e) / gradmag(e)) * SS + 0.5, 0, 1)
    rroot = R - 1.25 * m
    ring = lambda rc, w: np.clip((w * 0.5 - np.abs(r - rc)) * SS + 0.5, 0, 1)
    cov = over(cov, ring(rroot - 2.5, 1.0))
    cov = over(cov, ring(rroot - 9.0, 1.4))
    # radial hatching in the toothed rim
    fr = 4 * N * tp / (2 * np.pi)
    rim = (r > rroot - 2.5) & (r < rout)
    cov = over(cov, line_cov(fr, 0.85, gradmag(fr), minsp=1.3) * rim * body)
    # guilloche rosette band
    ra, rb = 0.50 * R, rroot - 11
    s = 2.9
    n = 3 * sym
    env = np.sin(np.clip((r - ra) / (rb - ra), 0, 1) * np.pi)
    band = (r > ra) & (r < rb)
    for sgn in (1, -1):
        f = (r - ra) / s + sgn * 2.6 * np.cos(n * tp) * env
        cov = over(cov, line_cov(f, 0.9, gradmag(f), minsp=1.3) * band)
    f = (r - ra) / s + 1.3 * np.cos(2 * n * tp + np.pi) * env
    cov = over(cov, line_cov(f, 0.55, gradmag(f), minsp=1.3) * band * 0.9)
    cov = over(cov, ring(ra, 1.2)); cov = over(cov, ring(rb, 1.0))
    # spokes with open windows
    S = g['spokes']
    sw = 0.16 * R
    ang = (tp * S / (2 * np.pi)) % 1.0
    dsp = np.abs(ang - 0.5) * (2 * np.pi / S) * r   # distance to spoke centre line (px, approx)
    spoke = (dsp < sw * 0.5)
    hubr = 0.19 * R
    spoke_reg = (r > hubr) & (r < ra)
    fl = r / 2.6
    sp_lines = line_cov(fl, 0.9, gradmag(fl), minsp=1.3) * spoke * spoke_reg
    edge = np.clip((1.1 * 0.5 - np.abs(dsp - sw * 0.5)) * SS + 0.5, 0, 1) * spoke_reg
    cov = over(cov, sp_lines); cov = over(cov, edge)
    cov = over(cov, ring(hubr, 1.2))
    # hub: tiny dense rosette + axle
    fh = r / 2.2 + 1.4 * np.cos(2 * sym * tp) * smooth(2, hubr, r)
    cov = over(cov, line_cov(fh, 0.8, gradmag(fh), minsp=1.2) * (r < hubr))
    cov = over(cov, np.clip((4.5 - r) * SS + 0.5, 0, 1))
    return cov * np.clip((rout + 1 - r) * SS, 0, 1), np.clip((rout + 2 - r) * SS, 0, 1)


def storm_cov(stm, tau):
    K = 2.0
    ph = 2 * np.pi * (stm['g0'] - 3.0 * tau)
    sn = np.sin(ph); cs = np.cos(ph)
    A = stm['A']
    cov = np.zeros_like(sn)
    base = stm['f0'] + K * tau
    wscale = stm['region'] * (0.10 + 0.34 * stm['dens']) * (1 + 0.25 * stm['hair'])
    hv = stm['hair']
    for sgn in (1.0, -1.0):
        f = base + sgn * A * sn + (0.5 * hv if sgn < 0 else 0.0)
        gxx = stm['fx'] + sgn * A * 2 * np.pi * cs * stm['gx']
        gyy = stm['fy'] + sgn * A * 2 * np.pi * cs * stm['gy']
        gm = np.hypot(gxx, gyy) + 1e-6
        sp = 1 / gm
        w = np.minimum(sp * wscale, 2.2)
        cov = over(cov, line_cov(f, w, gm, minsp=1.7, fade=2.0, avg=True))
    return cov


def shawl_cov(sh, tau):
    """engraved sea: two interleaved families of travelling, crested wave lines"""
    cov = np.zeros(sh['fb'].shape, F32)
    for off, lag in ((0.0, 0.0), (0.5, 1.1)):
        ph = sh['ph'] - 2 * np.pi * tau + lag
        sn = np.sin(ph) + 0.30 * np.sin(2 * ph - 0.6)
        cs = np.cos(ph) + 0.60 * np.cos(2 * ph - 0.6)
        A = 0.42
        f = sh['fb'] + off + A * sn
        gx = sh['fbx'] + A * cs * sh['phx']
        gy = sh['fby'] + A * cs * sh['phy']
        gm = np.hypot(gx, gy) + 1e-6
        w = np.minimum((1 / gm) * (0.10 + 0.40 * sh['shade']) * sh['taper'], 2.2)
        cov = over(cov, line_cov(f, w, gm, minsp=1.5))
    cov = cov * sh['region']
    return over(cov, sh['lace'])


def iris_cov(por, tau, pulse):
    rho = por['rho']; az = por['az']
    eye = por['eyeball']
    ri = 0.47; rp = 0.17 + 0.07 * pulse
    q = rho / ri
    iris = (q < 1.0) & (eye > 0.5)
    beta = 2 * np.pi * tau / 12.0
    cov = np.zeros_like(rho)
    for sgn in (1, -1):
        f = q * 10.0 + sgn * 1.1 * np.cos(12 * (az - beta * sgn)) * np.sin(np.clip((q - rp / ri) / (1 - rp / ri), 0, 1) * np.pi)
        cov = over(cov, line_cov(f, 0.9, gradmag(f), minsp=1.1) * iris)
    fr = 48 * (az + beta) / (2 * np.pi)
    cov = over(cov, line_cov(fr, 0.7, gradmag(fr), minsp=1.2) * iris * (q > 0.55))
    limb = np.clip((1.3 * 0.5 - np.abs(q - 1.0) / (gradmag(q) + 1e-6)) * SS + 0.5, 0, 1) * (eye > 0.5)
    cov = over(cov, limb)
    pupil = smooth(rp + 0.01, rp - 0.01, rho) * (eye > 0.5)
    # catch-light left open in the pupil
    cl = np.hypot(np.sin(az) * rho - 0.08, np.cos(az) * rho - 0.03)
    pupil *= smooth(0.035, 0.06, cl)
    cov = over(cov, pupil)
    return cov


_SHIP_CACHE = {}


def ship_layer(st, tau):
    s = ship_state(tau)
    if s is None:
        return None
    (px, py), scale, ang = s
    spr = st['ship']
    S = spr.shape[0]
    half = S * scale * 0.75 + 4
    x0, x1, y0, y1 = clipbox(px - half, px + half, py - half, py + half)
    if x1 <= x0 or y1 <= y0:
        return None
    X, Y = grid(x0, x1, y0, y1)
    ca, sa = math.cos(ang), math.sin(ang)
    dx = (X - px) / scale; dy = (Y - py) / scale
    u = ca * dx + sa * dy + 500
    v = -sa * dx + ca * dy + 760
    # prefilter for minification
    sig = max(0.0, 0.5 / (scale * SS) - 0.3)
    key = round(sig, 1)
    if key not in _SHIP_CACHE:
        _SHIP_CACHE.clear()
        _SHIP_CACHE[key] = (ndi.gaussian_filter(spr, key) if key > 0 else spr,
                            ndi.gaussian_filter(st['ship_sil'], max(key, 1.0)))
    a, sil = _SHIP_CACHE[key]
    cov = ndi.map_coordinates(a, [v, u], order=1, mode='constant', cval=0).astype(F32)
    knock = ndi.map_coordinates(sil, [v, u], order=1, mode='constant', cval=0).astype(F32)
    # sharpen thin minified lines back to ink-like coverage
    cov = np.clip(cov * 1.45, 0, 1)
    return (x0, x1, y0, y1), cov, knock


# ------------------------------------------------------------- compositing
def render(st, tau, out_f32=False):
    teal = st['teal'].copy(); burg = st['burg'].copy()
    black = np.zeros((HS, WS), F32)
    # portrait
    por = st['por']
    pb = por['box']
    ps = sl(*pb)
    black[ps] = por['face']
    # storm hair
    stm = st['storm']
    ss_ = sl(*stm['box'])
    black[ss_] = over(black[ss_], over(storm_cov(stm, tau), stm['core']))
    # shawl of sea-waves (teal), knocking out the neck engraving beneath it
    sh = st['shawl']; s_ = sl(*sh['box'])
    black[s_] *= 1 - sh['region']
    teal[s_] = over(teal[s_], shawl_cov(sh, tau))
    # eyes
    pulse = math.exp(-((tau - 0.885) / 0.035) ** 2)
    es = sl(*por['eye_box'])
    black[es] = over(black[es], iris_cov(por, tau, pulse))
    # gears
    for g, gs in zip(LY.GEARS, st['gears']):
        c, body = gear_cov(g, gs, gear_angle(g, tau))
        s = sl(*gs['box'])
        ko = 1 - body * 0.97
        black[s] *= ko; teal[s] *= ko; burg[s] *= ko
        if g['ink'] == 'teal':
            teal[s] = over(teal[s], c)
        else:
            burg[s] = over(burg[s], c)
    # ship (iron-red/burgundy ink) with knock-out halo in the other inks
    shp = ship_layer(st, tau)
    if shp is not None:
        b, cov, knock = shp
        s = sl(*b)
        k = 1 - np.clip(knock * 1.6, 0, 1) * 0.92
        black[s] *= k; teal[s] *= k
        burg[s] = over(burg[s] * k, cov)
    return shade(st, teal, burg, black, tau, out_f32)


def finalize_static(st):
    """fold static paper/print properties into compact arrays; free the rest."""
    alb = np.empty((HS, WS, 3), np.float16)
    pa = st['paper_a']
    wb = st['wm_box']; ws = sl(*wb)
    u = st['under'] * 0.55
    u[ws] *= 1 - st['wm_clear']
    s = st['under_s']
    t0 = np.clip(s * 2, 0, 1); t1 = np.clip(s * 2 - 1, 0, 1)
    tx0, tx1 = st['thr_box']; tsl = sl(tx0, tx1, 0, H)
    for c in range(3):
        a = PAPER[c] * pa
        if c == 1:
            a = a * (1 - st['fib_r'] * 0.5) * (1 - st['fib_b'] * 0.25)
        elif c == 2:
            a = a * (1 - st['fib_r'] * 0.45)
        else:
            a = a * (1 - st['fib_b'] * 0.45)
        a[ws] *= 1 + 0.22 * (st['wm'] - 0.12)
        col = UND[0][c] * (1 - t0) + UND[1][c] * t0
        col = col * (1 - t1) + UND[2][c] * t1
        a *= 1 - u * (1 - col)
        a[tsl] *= 1 - 0.05 * st['thr_band'] * (1 - st['thr_win'])
        alb[..., c] = a
        del a, col
    st['alb0'] = alb
    h = st['paper_h'] * 0.22
    h[ws] += st['wm'] * 0.35
    h += st['fold_h']
    h -= ndi.gaussian_filter(st['red'], 0.8 * SS) * 0.8
    h[tsl] += st['thr_band'] * 0.5 - st['thr_win'] * 0.2
    st['h0'] = h.astype(F32)
    for k in ('paper_a', 'paper_h', 'fib_r', 'fib_b', 'under', 'under_s', 'fold_h', 'wm', 'wm_clear'):
        st.pop(k, None)
    st['fold_crack'] = st['fold_crack'].astype(np.float16)
    por = st['por']
    for k in ('hairm', 'skin', 'hit', 'dif', 'sh', 'T', 'lx', 'near_eye'):
        por.pop(k, None)
    # crop the eye parameterisation to the eyeballs' bounding box
    ys, xs = np.nonzero(por['eyeball'] > 0.5)
    px0, px1, py0, py1 = por['box']
    ex0 = px0 + int(xs.min()) // SS - 2; ex1 = px0 + int(xs.max()) // SS + 3
    ey0 = py0 + int(ys.min()) // SS - 2; ey1 = py0 + int(ys.max()) // SS + 3
    loc = (slice((ey0 - py0) * SS, (ey1 - py0) * SS), slice((ex0 - px0) * SS, (ex1 - px0) * SS))
    for k in ('eyeball', 'rho', 'az'):
        por[k] = por[k][loc].copy()
    por['eye_box'] = (ex0, ex1, ey0, ey1)
    stm = st['storm']
    for k in ('fx', 'fy', 'gx', 'gy', 'region', 'dens', 'A', 'core', 'hair'):
        stm[k] = stm[k].astype(np.float16)


LH = np.array([-0.80, -0.60]); EL = math.radians(20)
LV = np.array([LH[0] * math.cos(EL), LH[1] * math.cos(EL), math.sin(EL)], F32)
HV = LV + np.array([0, 0, 1.0], F32); HV = (HV / np.linalg.norm(HV)).astype(F32)


def shade(st, teal, burg, black, tau, out_f32=False):
    fold = st['fold_crack']
    # total intaglio ink (for embossing): computed full-frame at low res
    inkall = over(over(teal, burg), black) * 0.95
    emb = ndi.gaussian_filter(inkall[::4, ::4], 4.0 * SS / 4)
    emb = ndi.zoom(emb, 4, order=1)
    tx0, tx1 = st['thr_box']
    alb_d = np.empty((H, W, 3), F32); light_d = np.empty((H, W), F32); spec_d = np.empty((H, W), F32)
    NS = 6
    M = 16 * SS // 2 * 2
    rows_per = HS // NS
    for k in range(NS):
        ya, yb = k * rows_per, (k + 1) * rows_per if k < NS - 1 else HS
        ra, rb = max(0, ya - M), min(HS, yb + M)
        R = slice(ra, rb)
        alb = st['alb0'][R].astype(F32)
        fk = fold[R].astype(F32) * 0.95
        for cov, col in ((teal[R], INK_T), (burg[R], INK_B), (black[R], INK_K)):
            c_ = cov * fk
            for c in range(3):
                alb[..., c] = alb[..., c] * (1 - c_) + col[c] * c_
        red = st['red'][R] * 0.92
        for c in range(3):
            alb[..., c] = alb[..., c] * (1 - red) + INK_R[c] * red
        # metallic window of the thread with negative microtext
        met = st['thr_win'][R] * (1 - st['thr_text'][R] * 0.85)
        Ys = (np.arange(ra, rb, dtype=F32) / SS)[:, None]
        hue = 0.5 + 0.5 * np.sin(Ys / 37.0 + tau * 2 * np.pi)
        foil = (0.62 + 0.12 * hue, 0.64 + 0.06 * (1 - hue), 0.66 + 0.1 * (1 - hue))
        xs_ = slice(tx0 * SS, tx1 * SS)
        for c in range(3):
            a_ = alb[:, xs_, c]
            alb[:, xs_, c] = a_ * (1 - met) + foil[c] * met
        ink = inkall[R]
        h = st['h0'][R] + emb[R] * 2.2 + ndi.gaussian_filter(ink, 0.35 * SS) * 0.9
        h[:, xs_] -= met * 0.0
        gy, gx = np.gradient(h)
        gx *= SS; gy *= SS
        nz = 1.0 / np.sqrt(1 + gx * gx + gy * gy)
        ndl = (-gx * LV[0] - gy * LV[1] + LV[2]) * nz
        diff = np.clip(ndl / LV[2], 0, 3.0)
        ndh = np.clip((-gx * HV[0] - gy * HV[1] + HV[2]) * nz, 0, 1)
        del gx, gy, nz, ndl
        spec = (ndh ** 60) * (0.05 + 0.30 * ink) + (ndh ** 9) * 0.02
        spec[:, xs_] += met * (ndh[:, xs_] ** 4) * 0.35
        del ndh
        sh = np.zeros_like(h)
        for kk in range(1, 7):
            dx = int(round(-LH[0] * kk * SS)); dy = int(round(-LH[1] * kk * SS))
            hs = np.roll(np.roll(h, dy, 0), dx, 1)
            np.maximum(sh, hs - h - kk * math.tan(EL), out=sh)
        sh = np.clip(sh / 0.6, 0, 1)
        light = 0.22 + 0.78 * diff * (1 - 0.6 * sh)
        del sh, diff, h
        ca, cb = ya - ra, ya - ra + (yb - ya)
        fa, fb = ya // SS, yb // SS
        def down(x):
            x = x[ca:cb]
            if SS == 1:
                return x
            return x.reshape((cb - ca) // SS, SS, W, SS, *x.shape[2:]).mean(axis=(1, 3))
        alb_d[fa:fb] = down(alb); light_d[fa:fb] = down(light); spec_d[fa:fb] = down(spec)
        del alb, light, spec
    del inkall, emb
    # ---- illumination falloff of a single raking lamp + lens vignette
    yy, xx = np.mgrid[0:H, 0:W].astype(F32)
    dl = np.hypot((xx + 500) / 1080.0, (yy + 400) / 1920.0 * 0.9)
    lamp = 1.30 - 0.40 * dl
    vig = 1 - 0.22 * (((xx - 540) / 600) ** 2 + ((yy - 900) / 1150) ** 2)
    lampcol = np.array([1.0, 0.96, 0.89], F32)
    img = alb_d * (light_d * lamp * vig)[..., None] * lampcol + (spec_d * lamp)[..., None] * np.array([1.0, 0.97, 0.92], F32)
    del alb_d, light_d, spec_d
    img = dof(img, yy, xx)
    bl = ndi.gaussian_filter(img[::4, ::4], (3.5, 3.5, 0))
    bl = np.repeat(np.repeat(bl, 4, 0), 4, 1)[:H, :W]
    img = img + 0.06 * np.clip(bl - 0.75, 0, 1)
    del bl
    img = chroma_ab(img, xx, yy)
    img = np.clip(img, 0, None)
    img = img / (1 + 0.10 * img)
    img = np.clip(img * 1.13, 0, 1) ** (1 / 1.08)
    rng = np.random.default_rng(int(round(tau * 1000)) + 17)
    gr = ndi.gaussian_filter(rng.standard_normal((H, W)).astype(F32), 0.7)
    img = img + gr[..., None] * 0.016 * (0.4 + img)
    img = np.clip(img, 0, 1)
    if out_f32:
        return img
    return (img * 255 + 0.5).astype(np.uint8)


def dof(img, yy, xx):
    fy = 790.0
    d = (yy - fy) / 1920.0 + 0.08 * (xx - 540) / 1080.0
    sig = np.clip(np.abs(d) * 4.0 - 0.5, 0, 3.0)
    levels = [0.0, 1.0, 2.0, 3.0]
    blurred = [img] + [ndi.gaussian_filter(img, (s, s, 0)) for s in levels[1:]]
    out = np.zeros_like(img)
    for i in range(len(levels) - 1):
        a, b = levels[i], levels[i + 1]
        wgt = np.clip((sig - a) / (b - a), 0, 1)
        inside = (sig >= a) & (sig <= b)
        mix = blurred[i] * (1 - wgt[..., None]) + blurred[i + 1] * wgt[..., None]
        out = np.where(inside[..., None], mix, out)
    return out


def chroma_ab(img, xx, yy):
    k = 0.00035
    cx, cy = 540, 960
    out = img.copy()
    for c, s in ((0, 1 + k), (2, 1 - k)):
        mx = cx + (xx - cx) * s; my = cy + (yy - cy) * s
        out[..., c] = ndi.map_coordinates(img[..., c], [my, mx], order=1, mode='nearest')
    return out


def add_fold(st):
    """a soft diagonal fold crease: height + cracked ink along it"""
    X, Y = grid(0, W, 0, H)
    # line through (0, 1240) and (1080, 1105)
    a, b = -0.125, 1240.0
    d = (Y - (a * X + b)) / math.sqrt(1 + a * a)
    d = d + 6 * np.sin(X / 260.0) + 2.0 * np.sin(X / 47.0)
    amp = 0.55 + 0.45 * np.sin(X / 170.0 + 1.0) ** 2
    st['fold_h'] = (amp * (-0.8 * np.exp(-(d / 2.4) ** 2) + 0.55 * np.exp(-(d / 20.0) ** 2))).astype(F32)
    rng = np.random.default_rng(9)
    n = gnoise((HS, WS // 4), 3 * SS, 91)
    n = np.repeat(n, 4, axis=1)[:, :WS] if n.shape[1] * 4 >= WS else n
    crack = np.clip((np.abs(d) < 1.3) * (n > 0.2), 0, 1).astype(F32)
    crack = ndi.gaussian_filter(crack, 0.4 * SS)
    st['fold_crack'] = (1 - 0.7 * crack).astype(F32)
    del X, Y, d


def ship_sil(spr):
    m = (ndi.gaussian_filter(spr, 3) > 0.06).astype(F32)
    m = ndi.binary_fill_holes(ndi.binary_closing(m > 0.5, iterations=6)).astype(F32)
    m = ndi.maximum_filter(m, 13)
    m = ndi.gaussian_filter(m, 5)
    return m.astype(F32)
