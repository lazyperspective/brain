"""Peacock Nebula - procedural glitter loop.

A peacock in profile whose train is a spiral galaxy.  Everything is computed
here: tail (numba per-pixel kernel in log-polar space), bird (numpy SDFs),
glitter (numba splatting), bokeh, bloom and tonemap.

usage: python render.py still i [name]   -> work/<name>.png  (drawing i of 60)
       python render.py frames a b        -> work/frames/d_XXX.png for drawings a..b-1
"""
import os, sys, math, time
import numpy as np
from numba import njit, prange, set_num_threads
from scipy import ndimage
from PIL import Image

set_num_threads(2)

W, H = 1080, 1350
ND = 60                      # drawings per loop
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')

# ---------------------------------------------------------------- tail layout
CX, CY = 640.0, 775.0
BIRD_DY = -40.0              # bird drawn in its own coords, shifted up with the galaxy        # galaxy core = where the train leaves the bird's back
TILT = -0.12                 # fan tilt (rad)
SQUASH = 0.92                # fan seen slightly from the side
NK = 34                      # feathers per row
STEP = 2 * math.pi / NK
NJ = 13                      # rows of eyes
R0 = 86.0                    # innermost eye radius (px)
DU = STEP * 0.80             # row spacing in log-radius
U0 = math.log(R0)
TW = 0.55                    # feather shaft twist (spiral) d(theta)/d(u)
RHO = STEP * 0.62            # eye radius in log units
KSP = 2.0                    # spiral arm winding
UCORE = math.log(34.0)
ARMPH = 0.115 + 0.25 + 0.5 * STEP   # stationary density-wave arms; inter-arm lane behind the head


def tileable_noise(n, beta, seed):
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((n, n))
    f = np.fft.fftfreq(n)
    fx, fy = np.meshgrid(f, f)
    k = np.sqrt(fx * fx + fy * fy)
    k[0, 0] = 1.0
    amp = 1.0 / k ** beta
    amp[0, 0] = 0
    out = np.real(np.fft.ifft2(np.fft.fft2(w) * amp))
    out = (out - out.mean()) / (out.std() * 3.2) + 0.5
    return np.clip(out, 0, 1).astype(np.float32)


TEX_A = tileable_noise(512, 1.7, 1)   # cloudy
TEX_B = tileable_noise(512, 1.05, 2)  # grainy / filamentary
TEX_C = tileable_noise(256, 2.3, 3)   # very smooth


@njit(fastmath=True, cache=True)
def tex(t, x, y):
    n = t.shape[0]
    x = x - math.floor(x / n) * n
    y = y - math.floor(y / n) * n
    ix = int(x); iy = int(y)
    fx = x - ix; fy = y - iy
    ix = ix % n; iy = iy % n
    ix1 = (ix + 1) % n; iy1 = (iy + 1) % n
    a = t[iy, ix] * (1 - fx) + t[iy, ix1] * fx
    b = t[iy1, ix] * (1 - fx) + t[iy1, ix1] * fx
    return a * (1 - fy) + b * fy


@njit(fastmath=True, cache=True)
def sstep(e0, e1, x):
    t = (x - e0) / (e1 - e0)
    if t < 0: t = 0.0
    if t > 1: t = 1.0
    return t * t * (3 - 2 * t)


@njit(fastmath=True, cache=True)
def wrap_pi(a):
    return a - 2 * math.pi * math.floor((a + math.pi) / (2 * math.pi))


@njit(fastmath=True, cache=True)
def pal(h, out):
    # iridescent cosine palette: 0 gold-orange, .1 rose, .2 magenta, .3 violet,
    # .4 sapphire, .5 cyan, .6 teal-emerald, .7 green, .8 chartreuse, .9 gold
    out[0] = 0.5 + 0.5 * math.cos(6.2832 * (h + 0.00))
    out[1] = 0.5 + 0.5 * math.cos(6.2832 * (h + 0.30))
    out[2] = 0.5 + 0.5 * math.cos(6.2832 * (h + 0.62))


def pal_np(h):
    return np.stack([0.5 + 0.5 * np.cos(6.2832 * (h + o)) for o in (0.0, 0.30, 0.62)], -1)


@njit(parallel=True, fastmath=True, cache=True)
def tail_kernel(col, alp, glo, jdx, jdy, eye_th, eye_rho, eye_br, eye_ap, eye_hue,
                eye_hs, eye_ox, eye_oy, eye_ox2, eye_oy2, tmix, rot,
                texa, texb, texc, edge_r, sweep_ph, boil):
    Hh, Ww = alp.shape
    cn = math.cos(TILT); sn = math.sin(TILT)
    nrm = math.sqrt(1 + TW * TW)
    for y in prange(Hh):
        tmp = np.zeros(3)
        for x in range(Ww):
            px = x + jdx[y, x] - CX
            py = y + jdy[y, x] - CY
            qx = cn * px + sn * py
            qy = (-sn * px + cn * py) / SQUASH
            r = math.sqrt(qx * qx + qy * qy) + 1e-3
            u = math.log(r)
            th = math.atan2(qy, qx)
            # galaxy arm field (rotates with the tail)
            ap = th - KSP * (u - U0) - ARMPH
            arm = 0.5 + 0.5 * math.cos(2 * ap)
            armA = 0.5 + 0.5 * math.cos(ap)
            er = edge_r[0] + edge_r[1] * math.cos(th - edge_r[2]) + edge_r[3] * math.cos(2 * (th - edge_r[2]))
            uedge = math.log(er)
            nz = tex(texb, x * 1.3 + boil * 37.0, y * 1.3 + boil * 11.0)
            nzc = tex(texa, qx * 0.30 + 50, qy * 0.30 + 80)
            cr = 0.0; cg = 0.0; cb = 0.0; a_acc = 0.0; g_acc = 0.0
            # ------- faint galactic disc haze (dust lit by the core), mostly in the arms
            dh = math.exp(-(r / 300.0) ** 2) * (0.15 + 0.85 * arm ** 2) * (0.2 + 1.2 * nzc * nzc)
            pal(0.55 - 0.25 * (1 - armA) + 0.15 * nzc, tmp)
            hz = 0.06 * dh
            cr += hz * tmp[0]; cg += hz * tmp[1]; cb += hz * tmp[2]
            # ------- feathers: outer rows first (back), inner rows last (front)
            for jj in range(NJ - 1, -1, -1):
                uj = U0 + jj * DU
                a_u = u - uj
                if a_u > RHO * 1.8: continue
                base = (jj % 2) * 0.5 * STEP + TW * (uj - U0) + rot
                kc = int(math.floor((th - base - TW * a_u) / STEP + 0.5))
                for dk in range(-1, 2):
                    k = (kc + dk) % NK
                    br = eye_br[jj, k]
                    if br <= 0.002: continue
                    eth = eye_th[jj, k]
                    b = wrap_pi(th - eth)
                    along = (a_u + TW * b) / nrm
                    across = (b - TW * a_u) / nrm
                    rho = eye_rho[jj, k]
                    if along > rho * 1.4 or along < -(uj - UCORE): continue
                    if abs(across) > rho * 1.5: continue
                    vv = eye_hue[jj, k]
                    ex0 = along / (rho * (1.12 + 0.25 * vv))
                    ey0 = across / rho
                    tl = (vv - 0.5) * 0.5
                    ex = math.cos(tl) * ex0 + math.sin(tl) * ey0
                    ey = -math.sin(tl) * ex0 + math.cos(tl) * ey0
                    ey *= 1.0 + 0.10 * ex      # egg shape: wider toward the tip
                    n1 = tex(texa, ex * 70.0 + eye_ox[jj, k], ey * 70.0 + eye_oy[jj, k])
                    n2 = tex(texa, ex * 70.0 + eye_ox2[jj, k], ey * 70.0 + eye_oy2[jj, k])
                    nn = (1 - tmix) * n1 + tmix * n2
                    nn = 0.5 + (nn - 0.5) / math.sqrt((1 - tmix) ** 2 + tmix ** 2)
                    g1 = tex(texb, ex * 55.0 + eye_ox[jj, k] * 2, ey * 55.0 + eye_oy[jj, k])
                    g2 = tex(texb, ex * 55.0 + eye_ox2[jj, k] * 2, ey * 55.0 + eye_oy2[jj, k])
                    gg = (1 - tmix) * g1 + tmix * g2
                    gg = 0.5 + (gg - 0.5) / math.sqrt((1 - tmix) ** 2 + tmix ** 2)
                    d = math.sqrt(ex * ex + ey * ey)
                    dw = d + 0.20 * (nn - 0.5) + 0.06 * (gg - 0.5)
                    hue = eye_hue[jj, k]
                    hs = eye_hs[jj, k]
                    # ----- vane: loose metallic barbs along the shaft (star streams)
                    va = 0.0
                    vr = 0.0; vg = 0.0; vb = 0.0
                    L = uj - UCORE
                    sfr = -along / L
                    if sfr < 0: sfr = 0.0
                    wid = rho * (1.15 - 0.85 * sfr) * (0.8 + 0.4 * nn)
                    ac = abs(across)
                    if ac < wid * 1.2 and along < 0.3 * rho:
                        ph = (along - ac * 1.9) * r / 4.5 + 3.5 * nn
                        bid = math.floor(ph)
                        fr = ph - bid
                        bl = math.exp(-((fr - 0.5) ** 2) / 0.010)
                        # each barb has its own brightness and breaks into dashes (star streams)
                        hb = math.sin(bid * 12.9898 + k * 78.233 + jj * 3.1) * 43758.5453
                        hb = hb - math.floor(hb)
                        dash = sstep(0.35, 0.65, tex(texb, ac * r * 0.6 + bid * 17.0, bid * 5.0 + k * 31.0))
                        bl *= (0.15 + 0.85 * hb) * (0.3 + 0.7 * dash)
                        env = (1 - sstep(wid * 0.40, wid * 1.2, ac)) * (0.10 + 0.90 * (1 - sfr) ** 2.5)
                        va = env * (0.04 + 0.50 * bl) * (0.5 + 0.8 * gg)
                        pal(0.74 + hs * 0.6 + 0.14 * (ac / wid) + 0.10 * (nn - 0.5), tmp)
                        ems = (0.15 + 1.1 * bl) * br * 0.42 * (0.4 + 0.6 * (1 - sfr))
                        vr = (0.6 * tmp[0] + 0.25) * ems
                        vg = (0.7 * tmp[1] + 0.20) * ems
                        vb = (0.6 * tmp[2] + 0.05) * ems
                    # rachis
                    swd = 0.8 / r
                    sh = math.exp(-(across * across) / (swd * swd)) * (1 - sstep(-0.2 * rho, 0.3 * rho, along)) * (1 - sfr) ** 2.5
                    if sh > 0.01:
                        va = va + sh * 0.35 * (1 - va)
                        vr += sh * 0.30 * br; vg += sh * 0.24 * br; vb += sh * 0.12 * br
                    # ----- eye (nebula)
                    ea = 0.0
                    er_ = 0.0; eg = 0.0; eb = 0.0
                    if dw < 1.05:
                        apert = eye_ap[jj, k]
                        pd = math.sqrt((ex * 1.05 + 0.06) ** 2 + (ey * 1.10) ** 2) + 0.12 * (nn - 0.5)
                        pd += 0.10 * math.exp(-((ex + 0.30) ** 2 + ey * ey * 4) / 0.010)   # kidney notch
                        w_rim = sstep(0.99, 0.90, dw) * sstep(0.80, 0.87, dw)
                        w_grn = sstep(0.88, 0.80, dw) * sstep(0.58, 0.64, dw)
                        w_brz = sstep(0.64, 0.58, dw) * sstep(0.44, 0.49, dw)
                        w_cyn = sstep(0.49, 0.44, dw) * sstep(0.27, 0.33, pd)
                        w_pup = sstep(0.33, 0.27, pd)
                        gr = (dw - 0.6) / 0.25
                        ang = math.atan2(ey, ex)
                        fib = 0.5 + 0.5 * math.cos(ang * (36.0 + 20.0 * vv) + 9.0 * nn + 3.0 * gg)
                        fib2 = 0.5 + 0.5 * math.cos(ang * 23.0 - 5.0 * nn)
                        fz = sstep(0.55, 0.75, dw)
                        fibm = 1.0 - fz + fz * (0.30 + 0.9 * fib * fib + 0.2 * fib2)
                        pal(0.27 + hs * 0.5 + 0.05 * nn, tmp)          # thin lilac fringe
                        rr = w_rim * tmp[0] * 0.40; rg = w_rim * tmp[1] * 0.35; rb = w_rim * tmp[2] * 0.45
                        pal(0.66 + 0.16 * gr + hs + 0.06 * (gg - 0.5), tmp)   # emerald -> green-gold
                        rr += w_grn * tmp[0] * 0.75; rg += w_grn * tmp[1] * 0.80; rb += w_grn * tmp[2] * 0.55
                        rr += w_brz * (0.62 + 0.15 * nn); rg += w_brz * (0.30 + 0.1 * nn); rb += w_brz * 0.08   # bronze
                        pal(0.47 + hs + 0.05 * (nn - 0.5), tmp)          # turquoise
                        rr += w_cyn * tmp[0] * 1.1; rg += w_cyn * tmp[1] * 1.15; rb += w_cyn * tmp[2] * 1.2
                        pal(0.36 + hs * 0.7, tmp)                        # indigo pupil
                        pc = sstep(0.24, 0.03, pd)
                        rr += w_pup * tmp[0] * (0.35 + 0.3 * nn) * (1 - 0.85 * pc)
                        rg += w_pup * tmp[1] * (0.25 + 0.2 * nn) * (1 - 0.85 * pc)
                        rb += w_pup * tmp[2] * (0.55 + 0.4 * nn) * (1 - 0.80 * pc)
                        # catch-light: a tiny white star sitting in each pupil, like a wet eye
                        cl = math.exp(-((ex - 0.06) ** 2 + (ey + 0.07) ** 2) / 0.0035)
                        st1 = tex(texb, ex * 260.0 + eye_ox[jj, k], ey * 260.0 + eye_oy[jj, k] * 3)
                        st2 = tex(texb, ex * 260.0 + eye_ox2[jj, k], ey * 260.0 + eye_oy2[jj, k] * 3)
                        stv = (1 - tmix) * sstep(0.80, 0.92, st1) + tmix * sstep(0.80, 0.92, st2)
                        cl += stv * (w_pup + 0.5 * w_cyn) * 0.9 * sstep(0.05, 0.35, pd)
                        wisp = 0.45 + 1.2 * (nn - 0.5) + 0.7 * (gg - 0.5) + 0.35 * nn * nn
                        if wisp < 0.10: wisp = 0.10
                        emis = br * wisp * 1.15 * fibm
                        er_ = rr * emis + cl * br * 1.2
                        eg = rg * emis + cl * br * 1.2
                        eb = rb * emis + cl * br * 1.3
                        ea = sstep(1.0, 0.84, dw) * (0.55 + 0.45 * gg)
                        if dw < 0.80: ea = 0.96
                        ea *= 1.0 - sstep(0.62, 0.95, dw) * (1.0 - fib) * 0.85
                        ea *= sstep(0.0, 0.55, br)
                        # ---- eyelid (blink): the inner eye hides behind an almond aperture
                        if apert < 0.999 and dw < 0.82:
                            lim = apert * 0.80 * math.sqrt(max(0.0, 1 - (ex / 0.86) ** 2))
                            cov = sstep(lim - 0.035, lim + 0.035, abs(ey))
                            lidc = 0.30 * br
                            pal(0.70 + hs + 0.1 * gg, tmp)
                            lr = lidc * tmp[0] * (0.5 + 0.6 * gg); lg = lidc * tmp[1] * (0.5 + 0.6 * nn); lb = lidc * tmp[2] * (0.4 + 0.4 * gg)
                            seam = math.exp(-((abs(ey) - lim) ** 2) / 0.0010) * sstep(0.82, 0.6, dw)
                            er_ = er_ * (1 - cov) + lr * cov + seam * 0.55 * br
                            eg = eg * (1 - cov) + lg * cov + seam * 0.45 * br
                            eb = eb * (1 - cov) + lb * cov + seam * 0.25 * br
                    # luminous gas: turquoise / violet glow spilling past the eye (additive)
                    if dw < 1.8 and br > 0.3:
                        dsg = sstep(uedge + 0.05, uedge - 0.30, uj + along)
                        gw = br * 0.045 * math.exp(-((dw - 0.45) ** 2) / 0.22) * (0.5 + nn) * dsg
                        pal(0.46 + hs, tmp)
                        cr += gw * tmp[0] * 0.6; cg += gw * tmp[1]; cb += gw * tmp[2]
                    fa = ea + va * (1 - ea)
                    if fa > 0.0005:
                        fr_ = er_ + vr * va * (1 - ea)
                        fg_ = eg + vg * va * (1 - ea)
                        fb_ = eb + vb * va * (1 - ea)
                        # outer dissolve into deep space: soft fade and grain break-up
                        ue = uj + along
                        dis = sstep(uedge + 0.05, uedge - 0.32, ue)
                        dis *= 1.0 - (1.0 - dis) * sstep(0.3, 0.7, nz)
                        fa *= dis
                        fr_ *= dis; fg_ *= dis; fb_ *= dis
                        cr = cr * (1 - fa) + fr_
                        cg = cg * (1 - fa) + fg_
                        cb = cb * (1 - fa) + fb_
                        a_acc = a_acc * (1 - fa) + fa
                        g_acc = g_acc * (1 - fa) + fa * (0.35 + 0.65 * (ea > 0.5)) * br
            # ------- light sweep (two-armed spiral front travelling outward)
            sw_ = sweep_ph - (u - U0) * 0.40 + (ap / (2 * math.pi))
            sw_ = sw_ - math.floor(sw_)
            sw2 = sw_ * 2 - math.floor(sw_ * 2)
            swb = math.exp(-((sw2 - 0.5) ** 2) / 0.004)
            boost = 1.0 + 0.32 * swb
            # ------- core bulge with dust lanes
            core = math.exp(-(r / 55.0) ** 2) * 3.0 + math.exp(-(r / 130.0) ** 2) * 0.45 + math.exp(-(r / 260.0) ** 2) * 0.06
            lane = 1.0 - 0.75 * sstep(0.6, 0.95, arm) * sstep(30, 70, r) * sstep(240, 120, r) * (0.3 + nzc)
            core *= (0.75 + 0.5 * nzc)
            col[y, x, 0] = (cr * boost + core * 1.00) * lane
            col[y, x, 1] = (cg * boost + core * 0.80) * lane
            col[y, x, 2] = (cb * boost + core * 0.52) * lane
            alp[y, x] = a_acc
            glo[y, x] = g_acc * (1.0 + 0.6 * swb)


# ---------------------------------------------------------------- glitter splatting
@njit(fastmath=True, cache=True)
def _dep(img, x, y, c0, c1, c2):
    Hh = img.shape[0]; Ww = img.shape[1]
    ix = int(math.floor(x)); iy = int(math.floor(y))
    fx = x - ix; fy = y - iy
    for oy in range(2):
        yy = iy + oy
        if yy < 0 or yy >= Hh: continue
        wy = fy if oy == 1 else 1 - fy
        for ox in range(2):
            xx = ix + ox
            if xx < 0 or xx >= Ww: continue
            w = wy * (fx if ox == 1 else 1 - fx)
            img[yy, xx, 0] += w * c0
            img[yy, xx, 1] += w * c1
            img[yy, xx, 2] += w * c2


@njit(fastmath=True, cache=True)
def splat(img, sp):
    """sp rows: x y r g b I sig halo_sig halo_I spike_L nspk ang spike_I"""
    Hh = img.shape[0]; Ww = img.shape[1]
    chl = (1.12, 1.0, 0.86)          # chromatic fringe: red reaches further than blue
    for i in range(sp.shape[0]):
        x = sp[i, 0]; y = sp[i, 1]
        cr = sp[i, 2]; cg = sp[i, 3]; cb = sp[i, 4]; I = sp[i, 5]
        sig = sp[i, 6]; hs = sp[i, 7]; hI = sp[i, 8]
        L = sp[i, 9]; ns = int(sp[i, 10]); ang = sp[i, 11]; sI = sp[i, 12]
        rad = int(max(3 * sig, 3 * hs if hI > 0 else 0) + 1)
        x0 = int(x); y0 = int(y)
        for yy in range(max(0, y0 - rad), min(Hh, y0 + rad + 2)):
            for xx in range(max(0, x0 - rad), min(Ww, x0 + rad + 2)):
                dx = xx - x; dy = yy - y
                d2 = dx * dx + dy * dy
                v = I * math.exp(-d2 / (2 * sig * sig))
                if hI > 0:
                    v += I * hI * math.exp(-d2 / (2 * hs * hs))
                img[yy, xx, 0] += v * cr
                img[yy, xx, 1] += v * cg
                img[yy, xx, 2] += v * cb
        if ns > 0 and L > 1.5:
            for m in range(ns):
                a = ang + m * (2 * math.pi / ns)
                Lm = L
                if ns == 8 and m % 2 == 1:
                    Lm = L * 0.45
                ca = math.cos(a); sa = math.sin(a)
                s = 1.0
                while s < Lm * 1.12:
                    v0 = 0.0; v1 = 0.0; v2 = 0.0
                    f = 1 - s / (Lm * chl[0])
                    if f > 0: v0 = f * f * f
                    f = 1 - s / (Lm * chl[1])
                    if f > 0: v1 = f * f * f
                    f = 1 - s / (Lm * chl[2])
                    if f > 0: v2 = f * f * f
                    k = I * sI * 0.5
                    # spikes whiten near the core, keep the star's tint further out
                    wt = math.exp(-s / (0.25 * Lm + 1))
                    _dep(img, x + s * ca, y + s * sa,
                         k * v0 * (wt + (1 - wt) * cr), k * v1 * (wt + (1 - wt) * cg), k * v2 * (wt + (1 - wt) * cb))
                    s += 0.5


@njit(fastmath=True, cache=True)
def splat_disc(img, dl):
    """bokeh discs: x y R r g b I"""
    Hh = img.shape[0]; Ww = img.shape[1]
    for i in range(dl.shape[0]):
        x = dl[i, 0]; y = dl[i, 1]; R = dl[i, 2]
        I = dl[i, 6]
        for yy in range(max(0, int(y - R - 3)), min(Hh, int(y + R + 4))):
            for xx in range(max(0, int(x - R - 3)), min(Ww, int(x + R + 4))):
                d = math.sqrt((xx - x) ** 2 + (yy - y) ** 2) / R
                if d > 1.15: continue
                e = 1 - sstep(0.88, 1.06, d)
                rim = math.exp(-((d - 0.94) ** 2) / 0.003) * 0.9
                body = 0.30 + 0.35 * d * d + 0.05 * math.cos(d * 19.0)
                v = I * (e * body + rim * e)
                img[yy, xx, 0] += v * dl[i, 3]
                img[yy, xx, 1] += v * dl[i, 4]
                img[yy, xx, 2] += v * dl[i, 5]


# ---------------------------------------------------------------- helpers
def h01(*a):
    """deterministic hash -> [0,1)"""
    M = (1 << 64) - 1
    x = 1469598103934665603
    for v in a:
        x = ((x ^ (int(v) & 0xffffffff)) * 1099511628211) & M
    x ^= x >> 29
    x = (x * 0xbf58476d1ce4e5b9) & M
    x ^= x >> 32
    return (x & 0xffffff) / float(0x1000000)


def hashgrid(seed):
    a = np.zeros((NJ, NK + 1))
    for j in range(NJ):
        for k in range(NK + 1):
            a[j, k] = h01(seed, j, k % NK)
    return a


HG = {s: hashgrid(s) for s in range(8)}


def blink_delay(uj, ap):
    return (uj - U0) / (NJ * DU) * 0.70 + 0.5 * ((ap / (2 * np.pi)) % 0.5)


def eye_attrs(t, rng):
    """per-eye attributes at loop time t in [0,1)"""
    rot = t * STEP                   # one feather step per loop -> seamless
    j = np.arange(NJ)[:, None]
    k = np.arange(NK)[None, :]
    def blend(s):                    # attribute travels with its eye: h(k) -> h(k+1)
        g = HG[s]
        return (1 - t) * g[:, :NK] + t * g[:, 1:NK + 1]
    uj = U0 + j * DU
    th0 = k * STEP + (j % 2) * 0.5 * STEP + TW * (uj - U0) + rot
    # shiver: train-rattle ripple travelling around the fan (position based -> loop safe)
    amp = (0.3 + 0.7 * j / NJ)
    shiv = 0.011 * np.sin(2 * np.pi * (6 * t) - 5 * th0 + 0.7 * j) * amp
    shiv += 0.005 * np.sin(2 * np.pi * (13 * t) + 3 * th0 - 1.3 * j) * amp
    eth = th0 + shiv
    ap = eth - KSP * (uj - U0) - ARMPH      # position based: feathers rotate through the arms
    arm = 0.5 + 0.5 * np.cos(2 * ap)
    armA = 0.5 + 0.5 * np.cos(ap)
    pulse = 1 + 0.18 * np.sin(2 * np.pi * (2 * t) - 2 * eth + 0.9 * j)
    rho = RHO * (0.55 + 0.55 * arm) * (0.92 + 0.14 * blend(0)) * (1 + 0.04 * (pulse - 1) / 0.18)
    rho = rho * (0.70 + 0.30 * np.clip(j / 4.0, 0, 1))
    br = (0.04 + 1.25 * arm ** 2.2) * (0.70 + 0.6 * blend(1)) * pulse
    br *= 0.55 + 0.65 * np.clip((j - 1) / 6.0, 0, 1)
    hue = np.clip(blend(2) + rng.normal(0, 0.02, (NJ, NK)), 0, 1)    # per-eye shape variation (+boil)
    hs = -0.20 * (1 - armA) ** 1.5 + 0.05 * (blend(5) - 0.5) + 0.04 * (j / NJ) + rng.normal(0, 0.008, (NJ, NK))  # arm B -> amethyst/sapphire
    delay = blink_delay(uj, ap)
    ph = (t - delay) % 1.0
    win = 0.09
    s = np.clip(ph / win, 0, 1)
    apert = np.where(ph < win, 1 - np.sin(np.pi * s) ** 0.6, 1.0)
    flash = np.exp(-((ph - win * 1.5) / 0.05) ** 2)
    br = br * (1 + 0.4 * flash)
    ox1 = HG[3][:, :NK] * 512; oy1 = HG[4][:, :NK] * 512
    ox2 = HG[3][:, 1:] * 512; oy2 = HG[4][:, 1:] * 512
    return dict(eth=eth, rho=rho, br=br, ap=apert, hue=hue, hs=hs,
                ox=ox1, oy=oy1, ox2=ox2, oy2=oy2, rot=rot, arm=arm, uj=uj + 0 * eth, flash=flash)


EDGE = np.array([520.0, 40.0, -math.pi / 2, -30.0])


def smooth_jitter(rng, amp, cell=8):
    a = ndimage.gaussian_filter(rng.standard_normal((H // cell + 2, W // cell + 2)), 1.5)
    a = ndimage.zoom(a / (a.std() + 1e-6) * amp, cell, order=1)[:H, :W]
    return np.ascontiguousarray(a, dtype=np.float32)


def render_tail(t, rng, boil):
    ea = eye_attrs(t, rng)
    col = np.zeros((H, W, 3), np.float32)
    alp = np.zeros((H, W), np.float32)
    glo = np.zeros((H, W), np.float32)
    jx = smooth_jitter(rng, 0.7); jy = smooth_jitter(rng, 0.7)
    c = np.ascontiguousarray
    tail_kernel(col, alp, glo, jx, jy,
                c(ea['eth']), c(ea['rho']), c(ea['br']), c(ea['ap']), c(ea['hue']), c(ea['hs']),
                c(ea['ox']), c(ea['oy']), c(ea['ox2']), c(ea['oy2']), float(t), float(ea['rot']),
                TEX_A, TEX_B, TEX_C, EDGE, float(t), float(boil))
    return col, alp, glo, ea


def tail_to_px(u, th):
    """log-polar tail coords -> pixel"""
    r = np.exp(u)
    qx = r * np.cos(th); qy = r * np.sin(th) * SQUASH
    cn, sn = math.cos(TILT), math.sin(TILT)
    return CX + cn * qx - sn * qy, CY + sn * qx + cn * qy


# ---------------------------------------------------------------- bird
BX0, BX1, BY0, BY1 = 300, 820, 430, 1190


def sd_ellipse(X, Y, cx, cy, a, b, ang):
    c, s = math.cos(ang), math.sin(ang)
    lx = c * (X - cx) + s * (Y - cy)
    ly = -s * (X - cx) + c * (Y - cy)
    k = np.sqrt((lx / a) ** 2 + (ly / b) ** 2)
    return (k - 1) * min(a, b), lx, ly


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def bezier(P, n):
    t = np.linspace(0, 1, n)[:, None]
    P = [np.array(p, float) for p in P]
    return ((1 - t) ** 3) * P[0] + 3 * ((1 - t) ** 2) * t * P[1] + 3 * (1 - t) * t * t * P[2] + t ** 3 * P[3]


def sd_tube(X, Y, pts, rads):
    """distance to a polyline tube with varying radius; returns sd, param s (0..1), lateral l"""
    best = np.full(X.shape, 1e9); bs = np.zeros(X.shape); bl = np.zeros(X.shape); br_ = np.ones(X.shape)
    n = len(pts) - 1
    for i in range(n):
        ax, ay = pts[i]; bx, by = pts[i + 1]
        vx, vy = bx - ax, by - ay
        ll = vx * vx + vy * vy
        h = np.clip(((X - ax) * vx + (Y - ay) * vy) / ll, 0, 1)
        dx = X - ax - h * vx; dy = Y - ay - h * vy
        d = np.sqrt(dx * dx + dy * dy)
        rr = rads[i] * (1 - h) + rads[i + 1] * h
        sd = d - rr
        m = sd < best
        best = np.where(m, sd, best)
        bs = np.where(m, (i + h) / n, bs)
        side = np.sign(vx * dy - vy * dx)
        bl = np.where(m, side * d, bl)
        br_ = np.where(m, rr, br_)
    return best, bs, bl, br_


def scales(U, V, sx, sy):
    """scalloped scale texture: returns (bump 0..1, edge 0..1, cell id)"""
    U = U + 0.35 * sx * (TEX_A[(np.abs(V * 3).astype(int)) % 512, (np.abs(U * 3).astype(int)) % 512] - 0.5) * 2
    v = V / sy
    row = np.floor(v)
    u = U / sx + 0.5 * (row % 2)
    fu = u - np.floor(u) - 0.5
    fv = v - row
    d = np.sqrt((fu * 1.0) ** 2 + ((fv - 0.15) * 0.9) ** 2)
    bump = np.clip(1 - d * 1.6, 0, 1)
    edge = np.exp(-((d - 0.55) ** 2) / 0.01)
    cid = (np.floor(u) * 13.7 + row * 7.3) % 1.0
    return bump, edge, cid


def render_bird(t, rng):
    ys, xs = np.mgrid[BY0:BY1, BX0:BX1].astype(np.float64)
    jx = smooth_jitter(rng, 0.6, 6)[BY0:BY1, BX0:BX1]     # boil: outline jitter
    jy = smooth_jitter(rng, 0.6, 6)[BY0:BY1, BX0:BX1]
    X = xs + jx; Y = ys + jy - BIRD_DY
    tp = 2 * math.pi * t
    yaw = 0.24 * math.sin(tp)                    # head turns toward / away from us
    nod = 0.06 * math.sin(tp + 1.1)
    breathe = 1 + 0.010 * math.sin(2 * tp)
    # ---- body: breast + body + rump tapering into the train
    sdbr, brx, bry = sd_ellipse(X, Y, 512, 866, 64 * breathe, 74 * breathe, 0.10)
    sdbo, blx, bly = sd_ellipse(X, Y, 588, 862, 116 * breathe, 66 * breathe, -0.26)
    sdru, rux, ruy = sd_ellipse(X, Y, 668, 818, 58, 36, -0.80)
    sdb = smin(smin(sdbr, sdbo, 30), sdru, 34)
    # ---- neck (slender S curve); head sways with the turn
    hx = 456 + 4 * math.sin(tp + 0.4); hy = 648 + 3 * math.sin(tp + 1.1)
    P = [(512, 840), (478, 780), (504, 722), (hx + 9, hy + 15)]
    pts = bezier(P, 44)
    ss = np.linspace(0, 1, 44)
    rads = 15.0 + 30 * (1 - ss) ** 1.8 + 2.5 * np.exp(-((ss - 0.86) / 0.07) ** 2)
    sdn, ns, nl, nr = sd_tube(X, Y, pts, rads)
    # ---- head (rotated by nod around its centre), foreshortened by yaw
    ca, sa = math.cos(nod), math.sin(nod)
    HX = ca * (X - hx) + sa * (Y - hy)
    HY = -sa * (X - hx) + ca * (Y - hy)
    sx = 1 - 0.16 * abs(yaw)
    sdh, hlx, hly = sd_ellipse(HX / sx, HY, 0, 0, 25, 18.5, -0.18)
    # beak: short, slightly down-curved, foreshortened by the turn
    blen = 24 * (0.80 + 0.20 * math.cos(yaw * 2.5 + 0.5))
    b0x, b0y = -18 * sx, 3.0
    btx, bty = b0x - blen, b0y + 7.5
    bvx, bvy = btx - b0x, bty - b0y
    hh = np.clip(((HX - b0x) * bvx + (HY - b0y) * bvy) / (bvx * bvx + bvy * bvy), 0, 1)
    dbx = HX - b0x - hh * bvx; dby = HY - b0y - hh * bvy + 2.5 * hh * (1 - hh)
    sdk = np.sqrt(dbx ** 2 + dby ** 2) - (6.0 * (1 - hh) ** 0.8 + 0.8 * hh)
    sdb = sdb + 1.6 * (TEX_B[(ys.astype(int) * 2) % 512, (xs.astype(int) * 2 + 100) % 512] - 0.5)
    sd_body = smin(sdb, sdn, 16)
    sd_all = smin(sd_body, sdh, 9)
    sd_all = np.minimum(sd_all, sdk)
    # ---- legs (short, partly hidden by belly plumage)
    legs = []
    for (ax, ay, bx, by, ph) in [(552, 915, 545, 1040, 0.0), (594, 912, 608, 1036, 0.5)]:
        bx2 = bx + 1.5 * math.sin(tp + ph)
        lp = np.array([(ax, ay), ((ax + bx2) / 2 + 3, (ay + by) / 2), (bx2, by)])
        sdl, ls, _, _ = sd_tube(X, Y, lp, [8.0, 5.2, 4.4])
        for (tx, ty) in [(-26, 7), (-15, 11), (12, 6)]:
            sdt, _, _, _ = sd_tube(X, Y, np.array([(bx2, by), (bx2 + tx * 0.55, by + ty * 0.7), (bx2 + tx, by + ty)]), [3.2, 2.2, 1.1])
            sdl = np.minimum(sdl, sdt)
        legs.append(sdl)
    sd_leg = np.minimum(legs[0], legs[1])
    # ---- shading normals from a pseudo height field
    hgt = np.sqrt(np.clip(-sd_all, 0, 34) / 34.0)
    hgt = ndimage.gaussian_filter(hgt, 1.2)
    gy, gx = np.gradient(hgt)
    nx = -gx * 22; ny = -gy * 22
    # ---- scale micro-texture, attached to each part's own coordinates
    inneck = np.clip((sdb - sdn) / 6 + 0.5, 0, 1)
    inhead = np.clip((sdn - sdh) / 3 + 0.5, 0, 1) * (sdh < 4)
    nlen = 220.0
    sc_n, ed_n, id_n = scales(nl, ns * nlen, 3.4, 2.6)
    sc_b, ed_b, id_b = scales(blx, bly, 5.2, 3.8)
    sc_h, ed_h, id_h = scales(hlx, hly, 2.4, 2.0)
    bump = sc_b + (sc_n - sc_b) * inneck
    bump = bump + (sc_h - bump) * inhead
    edge = ed_b + (ed_n - ed_b) * inneck
    edge = edge + (ed_h - edge) * inhead
    cid = id_b + (id_n - id_b) * inneck
    # perturb normals with the scale bumps
    sgy, sgx = np.gradient(ndimage.gaussian_filter(bump, 0.7))
    nx = nx - sgx * 1.6; ny = ny - sgy * 1.6
    nz = np.ones_like(nx)
    nn_ = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx /= nn_; ny /= nn_; nz /= nn_
    Lx, Ly, Lz = -0.50, -0.60, 0.62
    diff = np.clip(nx * Lx + ny * Ly + nz * Lz, 0, 1)
    hx_, hy_, hz_ = Lx, Ly, Lz + 1
    hn = math.sqrt(hx_ ** 2 + hy_ ** 2 + hz_ ** 2)
    ndh = np.clip((nx * hx_ + ny * hy_ + nz * hz_) / hn, 0, 1)
    spec = ndh ** 40 + 0.25 * ndh ** 8
    cxv = CX - X; cyv = (CY - BIRD_DY) - Y
    cd = np.sqrt(cxv ** 2 + cyv ** 2) + 1e-3
    rimdir = np.clip((nx * cxv + ny * cyv) / cd, 0, 1)
    rim = rimdir ** 1.2 * (1 - nz) ** 0.8 * np.exp(-cd / 210.0) * 5.0
    fres = (1 - nz) ** 2
    nzt = TEX_A[(ys.astype(int) * 3) % 512, (xs.astype(int) * 3) % 512]
    # ---- plumage: deep sapphire neck, green-bronze back, iridescent sheen shifting with angle
    hue = 0.40 + 0.13 * nx - 0.05 * ny + 0.06 * (nzt - 0.5) + 0.04 * (cid - 0.5) + rng.normal(0, 0.006)
    back = np.clip((X - 545) / 110, 0, 1) * (1 - inneck)
    hue = hue + 0.15 * back
    base = pal_np(hue) ** 1.8 * np.array([0.8, 0.9, 1.0])
    stre = TEX_B[(np.abs(nl * 9).astype(int)) % 512, (np.abs(ns * nlen * 1.2).astype(int)) % 512]
    streb = TEX_B[(np.abs(bly * 5).astype(int)) % 512, (np.abs(blx * 0.8).astype(int)) % 512]
    stre = streb + (stre - streb) * inneck
    bump = 0.55 + 0.22 * (bump - 0.5) + 0.5 * (stre - 0.5)
    edge = edge * 0.3
    tone = (0.012 + 0.62 * diff ** 1.6) * (0.45 + 0.75 * bump) * (1 - 0.45 * edge) * (1 - 0.45 * back)
    col = base * tone[..., None]
    sheen = 0.5 + 0.5 * np.cos((Y * 0.045 + X * 0.02) + 4 * nx + 3 * nzt)
    col += pal_np(hue + 0.06) * (bump ** 3 * (0.05 + 0.35 * diff + 0.3 * fres))[..., None]
    col += pal_np(hue + 0.10 + 0.08 * sheen) * ((spec * 1.6 + fres * 0.45 + 0.10 * sheen * diff) * (0.4 + bump))[..., None]
    # folded wing: barred buff coverts with dark bars, chestnut primaries
    sdw, wlx, wly = sd_ellipse(X, Y, 606, 872, 96, 42, 0.38)
    sdp, plx, ply = sd_ellipse(X, Y, 672, 925, 50, 15, 0.62)      # drooping chestnut primaries
    sdw = smin(sdw, sdp, 12)
    wing = np.clip(-sdw / 3, 0, 1) * (1 - inneck)
    sd_all = np.minimum(sd_all, sdw)
    sw_, ew_, iw_ = scales(wlx, wly, 13.0, 9.0)
    sw_, ew_, iw_ = scales(-wlx, wly, 15.0, 10.0)
    dsc = np.clip(1 - sw_, 0, 1)
    bars = 0.5 + 0.5 * np.cos(dsc * 16.0 + 0.6 * iw_ * 6)
    bars = np.clip(bars * 2.4 - 0.7, 0, 1) * (0.6 + 0.4 * sw_)
    cov = np.stack([0.70 * (0.08 + 0.92 * bars), 0.55 * (0.07 + 0.93 * bars), 0.33 * (0.06 + 0.94 * bars)], -1)
    tipblue = pal_np(0.45 + 0.1 * iw_) * 0.35
    wcol = cov * (0.45 + 0.55 * sw_)[..., None] + tipblue * (ew_ * 0.9)[..., None]
    prim = np.clip((wlx - 30) / 40, 0, 1)
    chest = np.array([0.50, 0.19, 0.07]) * (0.30 + 0.70 * (0.5 + 0.5 * np.cos(ply * 0.9 + plx * 0.06)) ** 2)[..., None]
    wcol = wcol * (1 - prim[..., None]) + chest * prim[..., None]
    wcol = wcol * (0.10 + 0.85 * diff)[..., None] + (spec[..., None] * 0.5 + fres[..., None] * 0.1) * np.array([1.0, 0.8, 0.5])
    col = col * (1 - wing[..., None]) + wcol * wing[..., None]
    # rump: train coverts glow green-gold as they become the galaxy
    rmp = np.clip(((X - 620) + (880 - Y) * 0.6) / 80, 0, 1) * (1 - inneck)
    col = col + pal_np(0.72 + 0.1 * nzt) * (rmp * (0.25 + 0.6 * bump) * 0.7)[..., None]
    # belly: velvet dark underside
    belly = np.clip((bly - 10) / 45, 0, 1) * (1 - inneck) * (1 - wing)
    col *= (1 - 0.75 * belly)[..., None]
    # face: white bare-skin stripes above and below the eye, dark eye with catch-light
    ex_, ey_ = HX / sx + 5 + 5 * yaw, HY - 1.5
    eye = np.exp(-(ex_ ** 2 + ey_ ** 2) / 7.0)
    stripe1 = np.exp(-((ey_ + 5.0 + 0.025 * ex_ ** 2) ** 2) / 1.6) * np.clip(1 - np.abs(ex_ - 1) / 11, 0, 1)
    stripe2 = np.exp(-((ey_ - 6.2 - 0.018 * ex_ ** 2) ** 2) / 2.8) * np.clip(1 - np.abs(ex_ - 3) / 12, 0, 1)
    face = np.clip(stripe1 + stripe2, 0, 1) * inhead
    col = col * (1 - face[..., None]) + np.array([0.92, 0.92, 1.0]) * (face * (0.35 + 0.65 * diff))[..., None]
    col *= (1 - 0.97 * np.clip(eye * 1.4, 0, 1) * inhead)[..., None]
    catch = np.exp(-((ex_ + 0.9) ** 2 + (ey_ + 0.9) ** 2) / 0.5) * inhead
    col += np.array([1.6, 1.7, 1.9]) * catch[..., None]
    # beak: horn / ivory
    beak = np.clip(-sdk / 1.2, 0, 1) * np.clip((sdh - sdk) / 2 + 0.5, 0, 1)
    bkc = np.array([0.55, 0.47, 0.36]) * (0.30 + 0.9 * np.clip(0.5 - dby * 0.12, 0, 1))[..., None]
    col = col * (1 - beak[..., None]) + bkc * beak[..., None]
    # rim light from the core behind the bird + iridescent edge sheen
    col += np.array([1.0, 0.80, 0.50]) * rim[..., None]
    lrim = np.clip(-nx, 0, 1) ** 2 * (1 - nz) * 0.9
    col += np.array([0.25, 0.85, 1.0]) * lrim[..., None]
    a = np.clip(-sd_all / 1.2, 0, 1)
    # rump dissolves into the train
    a *= 1 - 0.9 * np.clip(((X - 690) + (860 - Y) * 0.6) / 45, 0, 1)
    legm = np.clip(-sd_leg / 1.1, 0, 1) * (1 - a)
    legc = np.array([0.16, 0.14, 0.15]) * (0.55 + 0.6 * np.clip(0.5 - (X - 570) * 0.02, 0, 1))[..., None] \
        + np.array([0.9, 0.75, 0.5]) * (np.clip(-(X - CX) / 120, 0, 1) * 0)[..., None]
    out = col * a[..., None] + legc * legm[..., None]
    alpha = np.clip(a + legm, 0, 1)
    # crest: fan of thin bare shafts ending in little spatulate tips (they are stars)
    crest_pts = []
    cbx, cby = hx + 2, hy - 15
    full = np.zeros(X.shape)
    tipc = np.zeros(X.shape + (3,))
    for i in range(10):
        aa = -math.pi / 2 - 0.42 + i * 0.10 + nod * 0.8 + 0.04 * math.sin(tp * 2 + i)
        Lc = 34 + 7 * math.sin(i * 1.7) ** 2
        aa2 = aa + 0.10
        p0 = (cbx + (i - 4.5) * 1.6 * sx, cby + abs(i - 4.5) * 0.6)
        p1 = (p0[0] + math.cos(aa) * Lc * 0.5, p0[1] + math.sin(aa) * Lc * 0.5)
        p2 = (p0[0] + math.cos(aa2) * Lc * sx, p0[1] + math.sin(aa2) * Lc)
        sdc, _, _, _ = sd_tube(X, Y, np.array([p0, p1, p2]), [0.9, 0.6, 0.5])
        stalk = np.clip(1 - np.abs(sdc + 0.4) / 0.9, 0, 1) * (sdc < 0.5)
        tip, tlx, tly = sd_ellipse(X, Y, p2[0], p2[1], 4.8, 2.6, aa2)
        tm = np.clip(-tip / 1.0, 0, 1)
        full = np.maximum(full, np.maximum(stalk * 0.85, tm))
        tcol = pal_np(0.42 + 0.10 * np.clip(tlx / 5, -1, 1))
        tipc += tcol * tm[..., None] * 0.9
        tipc += np.array([0.12, 0.14, 0.18]) * stalk[..., None]
        crest_pts.append((p2[0], p2[1] + BIRD_DY))
    out = out * (1 - full[..., None]) + tipc
    alpha = np.maximum(alpha, full)
    gl = (0.2 + 0.8 * bump) * (0.25 + diff + 2.5 * spec + rim + fres) * a * (1 - 0.7 * belly)
    gl = gl + legm * 0.08 + full * 0.5
    return out.astype(np.float32), alpha.astype(np.float32), gl.astype(np.float32), crest_pts, (hx, hy + BIRD_DY)


# ---------------------------------------------------------------- glitter population
GLIT_COLS = np.array([
    [1.00, 1.00, 1.00], [1.00, 0.97, 0.92], [1.00, 0.82, 0.45], [0.55, 0.95, 1.00],
    [1.00, 0.55, 0.80], [0.75, 0.60, 1.00], [0.50, 1.00, 0.70]], np.float32)
GLIT_W = np.array([0.30, 0.18, 0.16, 0.14, 0.08, 0.09, 0.05])


def make_sparkles(rng, prob, surf_col, n, kind):
    """sample n sparkles from probability map; kind in tiny/small/med/big"""
    p = prob.ravel().astype(np.float64)
    s = p.sum()
    if s <= 0: return np.zeros((0, 13), np.float32)
    idx = rng.choice(p.size, size=n, p=p / s)
    yy, xx = np.divmod(idx, W)
    x = xx + rng.random(n); y = yy + rng.random(n)
    sc = surf_col.reshape(-1, 3)[idx]
    scn = sc / (sc.max(1, keepdims=True) + 1e-4)
    gc = GLIT_COLS[rng.choice(len(GLIT_COLS), n, p=GLIT_W)]
    mix = rng.random(n)[:, None] * 0.7
    c = gc * (1 - mix) + (0.3 + 0.7 * scn) * mix
    lw = prob.ravel()[idx] / (prob.max() + 1e-6)
    sp = np.zeros((n, 13), np.float32)
    sp[:, 0] = x; sp[:, 1] = y; sp[:, 2:5] = c
    e = rng.random(n)
    if kind == 'tiny':
        sp[:, 5] = (0.25 + 1.1 * e ** 3) * (0.5 + 0.8 * lw)
        sp[:, 6] = 0.45 + 0.35 * rng.random(n)
    elif kind == 'small':
        sp[:, 5] = (0.8 + 1.4 * e ** 2) * (0.6 + 0.6 * lw)
        sp[:, 6] = 0.7 + 0.3 * rng.random(n)
        sp[:, 7] = 2.2; sp[:, 8] = 0.06
        sp[:, 9] = 3 + 7 * e ** 2; sp[:, 10] = 4; sp[:, 12] = 0.6
    elif kind == 'med':
        sp[:, 5] = (1.8 + 2.5 * e ** 2)
        sp[:, 6] = 0.9 + 0.4 * rng.random(n)
        sp[:, 7] = 3.5 + 3 * rng.random(n); sp[:, 8] = 0.08
        sp[:, 9] = 10 + 22 * e ** 1.5
        sp[:, 10] = rng.choice([4, 4, 4, 6, 8], n); sp[:, 12] = 0.55
    else:
        sp[:, 5] = (3.5 + 4.0 * e)
        sp[:, 6] = 1.2 + 0.6 * rng.random(n)
        sp[:, 7] = 6 + 6 * rng.random(n); sp[:, 8] = 0.10
        sp[:, 9] = 30 + 55 * e
        sp[:, 10] = rng.choice([4, 4, 8, 8, 6], n); sp[:, 12] = 0.5
    sp[:, 11] = rng.normal(0, 0.06, n)            # star filter: mostly upright crosses
    sp[:, 11] += np.where(rng.random(n) < 0.18, math.pi / 4, 0)
    return sp


STAR_RNG = np.random.default_rng(77)
FAR_STARS = np.stack([STAR_RNG.random(3600) * W, STAR_RNG.random(3600) * H,
                      STAR_RNG.random(3600), STAR_RNG.random(3600)], 1)


def far_plane(rng, t):
    """deep-space pin-points (persisting, twinkling) + a few faint distant galaxies"""
    n = len(FAR_STARS)
    sp = np.zeros((n, 13), np.float32)
    sp[:, 0] = FAR_STARS[:, 0]; sp[:, 1] = FAR_STARS[:, 1]
    hue = FAR_STARS[:, 2]
    c = GLIT_COLS[(hue * 6.999).astype(int)]
    sp[:, 2:5] = 0.5 * c + 0.5
    tw = rng.random(n)
    sp[:, 5] = (0.04 + 0.35 * FAR_STARS[:, 3] ** 6) * (0.4 + 1.0 * tw)
    sp[:, 6] = 0.42
    big = FAR_STARS[:, 3] > 0.985
    sp[big, 9] = 3 + 4 * tw[big]; sp[big, 10] = 4; sp[big, 12] = 0.5; sp[big, 5] *= 2.5
    return sp


def stardust_streams(rng, t, rot):
    """outer feathers dissolving: particles drifting outward along spiral streams (loop-periodic)"""
    ns = 340
    srng = np.random.default_rng(5)
    th0 = srng.random(ns) * 2 * np.pi
    s0 = srng.random(ns)
    per = 6
    k = np.arange(per)
    s = (s0[:, None] + k[None, :] / per + t) % 1.0          # loop-periodic outward drift
    th = th0[:, None] + 0.5 * s + 0.004 * srng.standard_normal((ns, per))
    er = EDGE[0] + EDGE[1] * np.cos(th - EDGE[2]) + EDGE[3] * np.cos(2 * (th - EDGE[2]))
    rr = er * (0.82 + 0.55 * s) * (1 + 0.03 * srng.standard_normal((ns, per)))
    x, y = tail_to_px(np.log(rr), th)
    x = x.ravel(); y = y.ravel(); s = s.ravel()
    n = x.size
    fade = np.sin(np.pi * s) ** 1.5 * (1 - s) ** 0.6
    sp = np.zeros((n, 13), np.float32)
    sp[:, 0] = x + rng.normal(0, 0.4, n); sp[:, 1] = y + rng.normal(0, 0.4, n)
    hh = np.repeat(srng.random(ns), per)
    sp[:, 2:5] = pal_np(0.45 + 0.4 * hh) * 0.6 + 0.4
    sp[:, 5] = fade * (0.25 + 0.9 * rng.random(n) ** 3)
    sp[:, 6] = 0.5 + 0.3 * rng.random(n)
    return sp


def bokeh(t):
    """near plane: big soft out-of-focus discs, loop-periodic wander"""
    brng = np.random.default_rng(11)
    n = 16
    # keep them around the frame edges, away from the head
    pts = []
    while len(pts) < n:
        x, y = brng.random() * W, brng.random() * H
        if (x - 470) ** 2 + (y - 600) ** 2 < 210 ** 2: continue
        rr_ = math.hypot(x - CX, (y - CY) / 0.92)
        if (rr_ > 600 or rr_ < 230) and brng.random() < 0.85: continue
        pts.append((x, y))
    pts = np.array(pts)
    ph = brng.random(n) * 2 * np.pi
    tp = 2 * np.pi * t
    R = 14 + 50 * brng.random(n) ** 2.0
    dl = np.zeros((n, 7))
    dl[:, 0] = pts[:, 0] + 18 * np.cos(tp + ph); dl[:, 1] = pts[:, 1] + 24 * np.sin(tp + ph) - 10 * np.cos(2 * tp + ph)
    dl[:, 2] = R
    dl[:, 3:6] = pal_np(brng.choice([0.0, 0.1, 0.25, 0.45, 0.5, 0.92], n) + 0.03 * brng.random(n)) ** 1.5 + 0.08
    pulse = 0.5 + 0.5 * np.sin(tp * np.array([1, 2])[brng.integers(0, 2, n)] + ph)
    dl[:, 6] = (0.06 + 0.10 * brng.random(n)) * (0.5 + 0.7 * pulse) * (30 / R) ** 0.5
    return dl


# ---------------------------------------------------------------- compose
def tonemap(img):
    lum = 0.2126 * img[..., 0] + 0.7152 * img[..., 1] + 0.0722 * img[..., 2]
    # filmic-ish on luminance, keep chroma, soft desaturate highlights
    lm = lum * (1 + lum / 9.0) / (1 + lum)
    ratio = lm / (lum + 1e-6)
    out = img * ratio[..., None]
    mx = out.max(-1)
    over = np.clip(mx - 1, 0, None)
    out = out + over[..., None] * 0.6
    out = np.clip(out, 0, 1)
    out = np.clip((out - 0.003) / 0.997, 0, 1)        # keep true black black
    a = 0.055
    srgb = np.where(out <= 0.0031308, out * 12.92, (1 + a) * out ** (1 / 2.4) - a)
    return srgb


def bloom(img):
    small = img[::2, ::2]
    bright = np.clip(small - 0.8, 0, None)
    acc = np.zeros_like(small)
    for sg, w in [(2.0, 0.30), (7.0, 0.20), (22.0, 0.14), (60.0, 0.10)]:
        acc += w * np.stack([ndimage.gaussian_filter(bright[..., c], sg) for c in range(3)], -1)
    up = np.repeat(np.repeat(acc, 2, 0), 2, 1)[:H, :W]
    return img + up


def render_drawing(i, boil_seed=None):
    t = (i % ND) / ND
    rng = np.random.default_rng(1000 + i if boil_seed is None else boil_seed)
    T = {}
    t0 = time.time()
    tcol, talp, tglo, ea = render_tail(t, rng, i)
    T['tail'] = time.time() - t0; t0 = time.time()
    bcol, balp, bglo, crest, head = render_bird(t, rng)
    T['bird'] = time.time() - t0; t0 = time.time()
    img = tcol.copy()
    sub = img[BY0:BY1, BX0:BX1]
    sub[:] = sub * (1 - balp[..., None]) + bcol
    gl = tglo.copy()
    gl[BY0:BY1, BX0:BX1] = gl[BY0:BY1, BX0:BX1] * (1 - balp) + bglo * balp
    surf = img.copy()
    lum = (0.3 * surf[..., 0] + 0.55 * surf[..., 1] + 0.15 * surf[..., 2])
    prob = np.clip(gl, 0, None) * np.clip(lum, 0, 2.5) ** 0.7
    prob[ndimage.gaussian_filter((np.hypot(*np.mgrid[0:H, 0:W][::-1] - np.array([CX, CY])[:, None, None]) < 45).astype(np.float32), 3) > 0.5] *= 0.2
    gimg = np.zeros((H, W, 3), np.float32)
    # far plane
    splat(gimg, far_plane(rng, t))
    # surface glitter
    for kind, n in [('tiny', 14000), ('small', 2200), ('med', 300), ('big', 26)]:
        pk = prob ** (1.0 if kind in ('tiny', 'small') else 1.8)
        splat(gimg, make_sparkles(rng, pk, surf, n, kind))
    # dissolving edge
    splat(gimg, stardust_streams(rng, t, ea['rot']))
    # catch-lights of eyes that are mid-flash: hero flares
    fl = ea['flash'] * (ea['br'] > 0.5) * (np.arange(NJ)[:, None] > 4)
    eth_ = ea['eth']
    er_ = EDGE[0] + EDGE[1] * np.cos(eth_ - EDGE[2]) + EDGE[3] * np.cos(2 * (eth_ - EDGE[2]))
    fl = fl * (ea['uj'] < np.log(er_) - 0.12)          # only eyes still inside the dissolving rim
    jj, kk = np.nonzero(fl > 0.35)
    if len(jj):
        ux = ea['uj'][jj, kk]
        px, py = tail_to_px(ux, ea['eth'][jj, kk])
        hsp = np.zeros((len(jj), 13), np.float32)
        hsp[:, 0] = px; hsp[:, 1] = py; hsp[:, 2:5] = [0.85, 0.95, 1.0]
        hsp[:, 5] = 3 + 3 * fl[jj, kk]; hsp[:, 6] = 1.3; hsp[:, 7] = 7; hsp[:, 8] = 0.12
        hsp[:, 9] = 30 + 30 * fl[jj, kk]; hsp[:, 10] = 4; hsp[:, 11] = rng.normal(0, 0.04, len(jj)); hsp[:, 12] = 0.55
        splat(gimg, hsp)
    # crest tips are stars
    cs = np.zeros((len(crest), 13), np.float32)
    for q, (px, py) in enumerate(crest):
        cs[q] = [px, py, 0.6, 0.9, 1.0, 1.2 + 1.5 * rng.random(), 0.9, 3.0, 0.15, 6 + 14 * rng.random() ** 2, 4,
                 rng.normal(0, 0.05), 0.5]
    splat(gimg, cs)
    # near-plane bokeh (in front of everything)
    bimg = np.zeros((H, W, 3), np.float32)
    splat_disc(bimg, bokeh(t))
    bimg = np.stack([ndimage.gaussian_filter(bimg[..., c], 2.5) for c in range(3)], -1)
    T['glitter'] = time.time() - t0; t0 = time.time()
    hdr = img * 0.95 + gimg + bimg
    hdr = bloom(hdr)
    out = tonemap(hdr)
    T['post'] = time.time() - t0
    return (out * 255 + 0.5).astype(np.uint8), T


if __name__ == '__main__':
    os.makedirs(WORK, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else 'still'
    if mode == 'still':
        i = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        name = sys.argv[3] if len(sys.argv) > 3 else 'still_%02d' % i
        t0 = time.time()
        im, T = render_drawing(i)
        Image.fromarray(im).save(os.path.join(WORK, name + '.png'))
        print(name, 'total %.1fs' % (time.time() - t0), {k: round(v, 2) for k, v in T.items()})
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        fd = os.path.join(WORK, 'frames'); os.makedirs(fd, exist_ok=True)
        for i in range(a, b):
            t0 = time.time()
            im, T = render_drawing(i)
            Image.fromarray(im).save(os.path.join(fd, 'd_%03d.png' % i))
            print(i, '%.1fs' % (time.time() - t0), flush=True)
