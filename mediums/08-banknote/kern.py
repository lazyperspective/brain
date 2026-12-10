"""Fused numba kernels for the per-frame heavy lifting (single-threaded)."""
import math
import numpy as np
from numba import njit


@njit(cache=True, fastmath=True)
def _lc(f, w, gm, ss):
    d = abs(f - math.floor(f + 0.5)) / gm
    c = (w * 0.5 - d) * ss + 0.5
    return min(1.0, max(0.0, c))


@njit(cache=True, fastmath=True)
def storm(f0, fx, fy, g0, gx, gy, A, region, dens, core, out, tau, ss, target):
    """two interlaced families of conformal spiral lines -> union into out"""
    hh, ww = f0.shape
    K = 2.0
    tp = 2.0 * math.pi
    for j in range(hh):
        for i in range(ww):
            reg = region[j, i]
            c = core[j, i]
            if reg > 0.002:
                ph = tp * (g0[j, i] - 3.0 * tau)
                sn = math.sin(ph); cs = math.cos(ph)
                a = A[j, i]
                base = f0[j, i] + K * tau
                wsc = reg * (0.08 + 0.36 * dens[j, i])
                cov = 0.0
                for s in (1.0, -1.0):
                    f = base + s * a * sn
                    gxx = fx[j, i] + s * a * tp * cs * gx[j, i]
                    gyy = fy[j, i] + s * a * tp * cs * gy[j, i]
                    gm = math.sqrt(gxx * gxx + gyy * gyy) + 1e-6
                    sp = 1.0 / gm
                    # engraver's line drops: keep visible spacing near target by
                    # dropping every other line (power-of-two levels, blended)
                    lev = math.log(target / sp) / math.log(2.0)
                    if lev < 0.0:
                        lev = 0.0
                    if lev > 6.0:
                        lev = 6.0
                    kk = math.floor(lev)
                    t = lev - kk
                    m1 = 2.0 ** kk
                    w = min(sp * m1 * wsc, 2.4)
                    c1 = _lc(f / m1, w, gm / m1, ss)
                    c2 = _lc(f / (2.0 * m1), w, gm / (2.0 * m1), ss)
                    lc = c1 * (1.0 - t) + c2 * t
                    cov = 1.0 - (1.0 - cov) * (1.0 - lc)
                c = 1.0 - (1.0 - c) * (1.0 - cov)
            if c > 0.0:
                out[j, i] = 1.0 - (1.0 - out[j, i]) * (1.0 - c)


@njit(cache=True, fastmath=True)
def shade(alb0, teal, burg, black, red, fold, h, thr_win, thr_text, tx0,
          inkT, inkB, inkK, inkR, L, Hv, sdx, sdy, tanel, tau, ss,
          alb_d, light_d, spec_d):
    HS, WS = h.shape
    H = HS // ss; W = WS // ss
    inv = 1.0 / (ss * ss)
    tw = thr_win.shape[1]
    nst = sdx.shape[0]
    for J in range(H):
        for I in range(W):
            ar = 0.0; ag = 0.0; ab = 0.0; lsum = 0.0; ssum = 0.0
            for dj in range(ss):
                j = J * ss + dj
                jm = max(j - 1, 0); jp = min(j + 1, HS - 1)
                for di in range(ss):
                    i = I * ss + di
                    im = max(i - 1, 0); ip = min(i + 1, WS - 1)
                    r = alb0[j, i, 0]; g = alb0[j, i, 1]; b = alb0[j, i, 2]
                    fk = fold[j, i] * 0.95
                    ct = teal[j, i] * fk; cb = burg[j, i] * fk; ck = black[j, i] * fk
                    r = r * (1 - ct) + inkT[0] * ct; g = g * (1 - ct) + inkT[1] * ct; b = b * (1 - ct) + inkT[2] * ct
                    r = r * (1 - cb) + inkB[0] * cb; g = g * (1 - cb) + inkB[1] * cb; b = b * (1 - cb) + inkB[2] * cb
                    r = r * (1 - ck) + inkK[0] * ck; g = g * (1 - ck) + inkK[1] * ck; b = b * (1 - ck) + inkK[2] * ck
                    cr = red[j, i] * 0.92
                    r = r * (1 - cr) + inkR[0] * cr; g = g * (1 - cr) + inkR[1] * cr; b = b * (1 - cr) + inkR[2] * cr
                    ink = 1.0 - (1.0 - ct) * (1.0 - cb) * (1.0 - ck)
                    met = 0.0
                    ti = i - tx0
                    if ti >= 0 and ti < tw:
                        met = thr_win[j, ti] * (1.0 - thr_text[j, ti] * 0.85)
                        if met > 0.0:
                            hue = 0.5 + 0.5 * math.sin(j / ss / 37.0 + tau * 2 * math.pi)
                            r = r * (1 - met) + (0.62 + 0.12 * hue) * met
                            g = g * (1 - met) + (0.64 + 0.06 * (1 - hue)) * met
                            b = b * (1 - met) + (0.66 + 0.10 * (1 - hue)) * met
                    hc = h[j, i]
                    gxv = (h[j, ip] - h[j, im]) * 0.5 * ss
                    gyv = (h[jp, i] - h[jm, i]) * 0.5 * ss
                    nz = 1.0 / math.sqrt(1.0 + gxv * gxv + gyv * gyv)
                    ndl = (-gxv * L[0] - gyv * L[1] + L[2]) * nz
                    diff = min(3.0, max(0.0, ndl / L[2]))
                    ndh = min(1.0, max(0.0, (-gxv * Hv[0] - gyv * Hv[1] + Hv[2]) * nz))
                    n2 = ndh * ndh; n4 = n2 * n2; n8 = n4 * n4
                    n9 = n8 * ndh
                    n60 = n8 * n8 * n8 * n8 * n8 * n8 * n8 * n4
                    sp = n60 * (0.05 + 0.30 * ink) + n9 * 0.02 + met * n4 * 0.35
                    shd = 0.0
                    for k in range(nst):
                        jj = min(max(j + sdy[k], 0), HS - 1)
                        ii = min(max(i + sdx[k], 0), WS - 1)
                        v = h[jj, ii] - hc - (k + 1) * tanel
                        if v > shd:
                            shd = v
                    shd = min(1.0, shd / 0.6)
                    lt = 0.22 + 0.78 * diff * (1.0 - 0.6 * shd)
                    ar += r; ag += g; ab += b; lsum += lt; ssum += sp
            alb_d[J, I, 0] = ar * inv; alb_d[J, I, 1] = ag * inv; alb_d[J, I, 2] = ab * inv
            light_d[J, I] = lsum * inv; spec_d[J, I] = ssum * inv
