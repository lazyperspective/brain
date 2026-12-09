"""Pointillist painter: canvas, dab layout, divisionist colour choice, dab splatting."""
import numpy as np
from numba import njit
from scipy import ndimage
from common import *

# ---------------------------------------------------------------- pigments
# Seurat/Signac style palette: pure spectral pigments, mixed only with white.
PIG_SRGB = np.array([
    (250, 234, 92),    # lemon / zinc yellow
    (247, 196, 40),    # cadmium yellow
    (240, 140, 36),    # orange
    (222, 74, 40),     # vermilion
    (206, 64, 96),     # rose madder
    (162, 86, 168),    # cobalt violet
    (92, 66, 170),     # violet (ultramarine + madder)
    (40, 54, 160),     # ultramarine
    (38, 96, 190),     # cobalt blue
    (60, 152, 206),    # cerulean
    (34, 160, 140),    # viridian/emerald blue-green
    (52, 166, 90),     # emerald green
    (150, 192, 58),    # yellow green
], np.float32)
WHITE_SRGB = np.array((248, 245, 234), np.float32)

PIG_LAB = lin_to_oklab(srgb_to_lin(PIG_SRGB / 255.0)).astype(np.float32)
WHITE_LAB = lin_to_oklab(srgb_to_lin(WHITE_SRGB / 255.0)).astype(np.float32)
PIG_H = np.arctan2(PIG_LAB[:, 2], PIG_LAB[:, 1])
PIG_C = np.hypot(PIG_LAB[:, 1], PIG_LAB[:, 2])
NP = len(PIG_SRGB)


def _angdist(a, b):
    d = np.abs(a - b) % (2 * np.pi)
    return np.minimum(d, 2 * np.pi - d)


def pigment_at(k, L):
    """colour of pigment k mixed with white (or deepened) to lightness L. returns lab, chroma."""
    P = PIG_LAB[k]
    Lp = P[..., 0]
    s = np.clip((WHITE_LAB[0] - L) / (WHITE_LAB[0] - Lp), 0, 1)
    lab_t = P * s[..., None] + WHITE_LAB * (1 - s[..., None])
    f = np.clip(L / Lp, 0.05, 1.0) ** 0.6
    lab_d = np.stack([L, P[..., 1] * f, P[..., 2] * f], -1)
    dark = (L < Lp)[..., None]
    lab = np.where(dark, lab_d, lab_t)
    lab[..., 0] = L
    return lab, np.hypot(lab[..., 1], lab[..., 2])


def divide(T_lin, r1, r2, r3, jl, comp_bias=0.0, vib=1.0):
    """Choose one pure-pigment dab colour per target colour.

    T_lin: (N,3) target linear rgb; r1,r2,r3,jl: fixed per-dab random numbers.
    The expected optical mixture of the dabs equals the target: the share of
    complementary dabs and the strength of the main dabs are balanced so.
    """
    lab = lin_to_oklab(np.maximum(T_lin, 0))
    L = np.clip(lab[:, 0], 0.05, 0.99)
    a, b = lab[:, 1], lab[:, 2]
    C = np.hypot(a, b)
    h = np.arctan2(b, a)
    idx = np.arange(len(h))
    # hue distance plus a penalty for pigments too light to reach the target value
    reach = np.maximum(PIG_LAB[None, :, 0] - L[:, None] - 0.10, 0) * 6.0
    d = _angdist(h[:, None], PIG_H[None, :]) + reach
    order = np.argsort(d, axis=1)
    k1, k2 = order[:, 0], order[:, 1]
    d1 = d[idx, k1]
    d2 = d[idx, k2]
    p1 = d2 / (d1 + d2 + 1e-6)
    main = np.where(r1 < p1, k1, k2)
    dc = _angdist((h + np.pi)[:, None], PIG_H[None, :]) + reach
    comp = np.argmin(dc, axis=1)
    _, Cm = pigment_at(main, L)
    _, Cc = pigment_at(comp, L)
    Cc = Cc * 0.75
    pc = np.clip((Cm - C) / (Cm + Cc + 1e-4), 0.035 * vib, 0.42) + comp_bias
    pc = np.clip(pc, 0, 0.5) * (0.55 + 0.45 * smoothstep(0.3, 0.6, L))
    # main dabs greyed (a touch of complement on the palette) if still too strong
    ksat = np.clip((C + pc * Cc) / ((1 - pc) * Cm + 1e-4), 0.5, 1.0)
    role = np.where(r2 < pc, 1, np.where(r2 > 1 - 0.04 * vib, 2, 0))
    acc = (main + np.where(r3 < 0.5, -1, 1) * (1 + (r3 * 4).astype(int) % 2)) % NP
    k = np.where(role == 0, main, np.where(role == 1, comp, acc))
    Ld = L + jl * np.where(role == 1, 0.03, 0.05)
    Ld = np.where((role == 1) & (L < 0.55), Ld + 0.05, Ld)
    Ld = np.clip(Ld, 0.12, 0.985)
    out_lab, _ = pigment_at(k, Ld)
    sat = np.where(role == 0, ksat, np.where(role == 1, 0.75, 0.8))
    out_lab[:, 1:] *= sat[:, None]
    return np.clip(oklab_to_lin(out_lab), 0, 1).astype(np.float32)


# ---------------------------------------------------------------- canvas
def canvas_weave(seed=5, period=3.7):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    wob = fbm((H, W), 80, seed, 2)
    u = (xx + 2.0 * wob) / period
    v = (yy + 2.0 * fbm((H, W), 80, seed + 1, 2)) / period
    # thread thickness irregularities (slubs) per thread
    r = rng(seed)
    tx = r.normal(0, 1, int(W / period) + 4).astype(np.float32)
    ty = r.normal(0, 1, int(H / period) + 4).astype(np.float32)
    thx = 1 + 0.18 * ndimage.gaussian_filter1d(tx, 0.8)[np.clip(u.astype(int), 0, len(tx) - 1)]
    thy = 1 + 0.18 * ndimage.gaussian_filter1d(ty, 0.8)[np.clip(v.astype(int), 0, len(ty) - 1)]
    vert = (0.5 + 0.5 * np.cos(2 * np.pi * u)) ** 0.8 * thx
    horz = (0.5 + 0.5 * np.cos(2 * np.pi * v)) ** 0.8 * thy
    over = 0.5 + 0.5 * np.sin(np.pi * u + 0.5) * np.sin(np.pi * v + 0.5) * 1.6
    over = np.clip(over, 0, 1)
    hgt = np.maximum(vert * (0.55 + 0.45 * over), horz * (0.55 + 0.45 * (1 - over)))
    hgt += 0.12 * fbm((H, W), 3, seed + 2, 2)
    return hgt.astype(np.float32)


# ---------------------------------------------------------------- dab layout
def layout(tier, flow, seed=7, s0=6.4, under_s=11.0):
    r = rng(seed)
    dabs = []
    # underlayer: broad crisscross strokes
    gy, gx = np.mgrid[0:int(H / under_s) + 1, 0:int(W / under_s) + 1].astype(np.float32)
    x = (gx + 0.5 + r.uniform(-0.45, 0.45, gx.shape)) * under_s
    y = (gy + 0.5 + r.uniform(-0.45, 0.45, gy.shape)) * under_s
    x, y = x.ravel(), y.ravel()
    ok = (x > -4) & (x < W + 4) & (y > -4) & (y < H + 4)
    x, y = x[ok], y[ok]
    n = len(x)
    fi = flow[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)]
    U = dict(x=x, y=y, ang=fi + r.normal(0, 0.55, n) + np.where(r.random(n) < 0.5, 0.0, 0.9),
             a=under_s * r.uniform(1.2, 1.6, n), b=under_s * r.uniform(0.42, 0.55, n), layer=np.zeros(n, np.int8))
    # dot layer, three tiers of fineness
    tiers = [(s0, 0), (s0 * 0.66, 1), (s0 * 0.44, 2)]
    lev = tier * 2.0
    D = []
    for s, k in tiers:
        gy, gx = np.mgrid[0:int(H / s) + 1, 0:int(W / s) + 1].astype(np.float32)
        x = (gx + 0.5 + r.uniform(-0.42, 0.42, gx.shape)) * s
        y = (gy + 0.5 + r.uniform(-0.42, 0.42, gy.shape)) * s
        x, y = x.ravel(), y.ravel()
        ok = (x > -3) & (x < W + 3) & (y > -3) & (y < H + 3)
        x, y = x[ok], y[ok]
        lv = lev[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)]
        pick = np.floor(lv + r.random(len(x))).astype(int)
        pick = np.minimum(pick, 2)
        sel = pick == k
        x, y = x[sel], y[sel]
        n = len(x)
        fi = flow[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)]
        el = r.uniform(1.0, 1.45, n)
        size = s * r.uniform(0.56, 0.74, n)
        D.append(dict(x=x, y=y, ang=fi + r.normal(0, 0.35, n), a=size * el ** 0.5, b=size / el ** 0.5,
                      layer=np.full(n, 1 + k, np.int8)))
    D = {key: np.concatenate([d[key] for d in D]) for key in D[0]}
    perm = r.permutation(len(D['x']))
    D = {k: v[perm] for k, v in D.items()}
    out = {k: np.concatenate([U[k], D[k]]) for k in U}
    n = len(out['x'])
    out['r1'] = r.random(n).astype(np.float32)
    out['r2'] = r.random(n).astype(np.float32)
    out['r3'] = r.random(n).astype(np.float32)
    out['jl'] = r.normal(0, 1, n).astype(np.float32).clip(-2, 2)
    out['seed'] = r.random(n).astype(np.float32)
    out['ph'] = r.random(n).astype(np.float32)
    out['thick'] = np.where(out['layer'] == 0, r.uniform(0.25, 0.45, n), r.uniform(0.7, 1.1, n)).astype(np.float32)
    out['alpha'] = np.where(out['layer'] == 0, 0.92, 1.0).astype(np.float32)
    for k in ('x', 'y', 'ang', 'a', 'b'):
        out[k] = out[k].astype(np.float32)
    return out


# ---------------------------------------------------------------- splatting
@njit(cache=True, fastmath=True)
def splat(img, hb, cv, weave, xs, ys, angs, As, Bs, cols, alphas, thicks, seeds):
    h, w = hb.shape
    n = xs.shape[0]
    for i in range(n):
        cx = xs[i]; cy = ys[i]
        a = As[i]; b = Bs[i]
        c = np.cos(angs[i]); s = np.sin(angs[i])
        sd = seeds[i]
        e2 = 0.06 + 0.06 * ((sd * 7.31) % 1.0)
        e3 = 0.03 + 0.05 * ((sd * 13.7) % 1.0)
        e5 = 0.02 + 0.03 * ((sd * 29.3) % 1.0)
        p2 = sd * 40.0; p3 = sd * 91.0; p5 = sd * 17.0
        R = max(a, b) * 1.3 + 2.0
        x0 = max(0, int(cx - R)); x1 = min(w - 1, int(cx + R) + 1)
        y0 = max(0, int(cy - R)); y1 = min(h - 1, int(cy + R) + 1)
        cr = cols[i, 0]; cg = cols[i, 1]; cb = cols[i, 2]
        al = alphas[i]; th = thicks[i]
        mn = min(a, b)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx = x - cx; dy = y - cy
                p = dx * c + dy * s
                q = -dx * s + dy * c
                pa = p / a; qb = q / b
                r0 = np.sqrt(pa * pa + qb * qb)
                if r0 > 1.35:
                    continue
                th_ = np.arctan2(qb, pa)
                rm = 1.0 + e2 * np.cos(2 * th_ + p2) + e3 * np.cos(3 * th_ + p3) + e5 * np.cos(5 * th_ + p5)
                rho = r0 / rm
                cov = (1.0 - rho) * mn * 1.1 + 0.5
                if cov <= 0.0:
                    continue
                if cov > 1.0:
                    cov = 1.0
                # dry edges: paint skips the valleys of the weave
                if rho > 0.55:
                    dk = (weave[y, x] + 0.75 - (rho - 0.55) * 1.6) * 2.5
                    if dk < 0.0:
                        dk = 0.0
                    if dk < 1.0:
                        cov *= dk
                al_ = cov * al
                br = 0.5 + 0.5 * np.sin(q * 2.3 + sd * 60.0)
                tone = 1.0 + 0.06 * (br - 0.5) - 0.05 * rho * rho
                ht = th * (1.0 - min(rho * rho, 1.0)) ** 0.6 * (0.75 + 0.5 * br)
                img[y, x, 0] = img[y, x, 0] * (1 - al_) + cr * tone * al_
                img[y, x, 1] = img[y, x, 1] * (1 - al_) + cg * tone * al_
                img[y, x, 2] = img[y, x, 2] * (1 - al_) + cb * tone * al_
                hb[y, x] = hb[y, x] * (1 - 0.55 * al_) + (ht + 0.3 * hb[y, x]) * al_
                cv[y, x] = 1.0 - (1.0 - cv[y, x]) * (1.0 - al_)


def finish(img, hb, cv, weave, relief=1.0):
    """light the paint relief and canvas from the upper left, return srgb uint8."""
    ht = weave * 1.0 * (1 - 0.45 * cv) + hb * 1.0
    ht = ndimage.gaussian_filter(ht, 0.6)
    gx = np.zeros_like(ht); gy = np.zeros_like(ht)
    gx[:, 1:-1] = (ht[:, 2:] - ht[:, :-2]) * 0.5
    gy[1:-1, :] = (ht[2:, :] - ht[:-2, :]) * 0.5
    k = 1.4 * relief
    nx, ny, nz = -gx * k, -gy * k, np.ones_like(gx)
    nn = np.sqrt(nx * nx + ny * ny + nz * nz)
    lx, ly, lz = -0.55, -0.6, 0.58
    ll = np.sqrt(lx * lx + ly * ly + lz * lz)
    ndl = (nx * lx + ny * ly + nz * lz) / (nn * ll)
    shade = 0.80 + 0.36 * ndl / (lz / ll)
    hx, hy, hz = lx / ll, ly / ll, lz / ll + 1
    hn = np.sqrt(hx * hx + hy * hy + hz * hz)
    ndh = np.clip((nx * hx + ny * hy + nz * hz) / (nn * hn), 0, 1)
    spec = ndh ** 60 * 0.05 * cv
    out = img * shade[..., None] + spec[..., None]
    return (lin_to_srgb(out) * 255 + 0.5).astype(np.uint8)
