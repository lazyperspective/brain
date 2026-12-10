"""Impressionist painter: turns the reference frame into broken-colour dabs."""
import math
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter, zoom
import scene as S

W, H = 1080, 1920
F = 2.0                      # full-res px per base px


@njit(cache=True, fastmath=True, inline='always')
def hash1(n):
    x = math.sin(n * 12.9898 + 78.233) * 43758.5453
    return x - math.floor(x)


@njit(cache=True, fastmath=True, inline='always')
def bil3(A, x, y, c):
    Hh, Ww = A.shape[0], A.shape[1]
    if x < 0.0: x = 0.0
    if y < 0.0: y = 0.0
    if x > Ww - 1.001: x = Ww - 1.001
    if y > Hh - 1.001: y = Hh - 1.001
    x0 = int(x); y0 = int(y)
    fx = x - x0; fy = y - y0
    return (A[y0, x0, c] * (1 - fx) * (1 - fy) + A[y0, x0 + 1, c] * fx * (1 - fy)
            + A[y0 + 1, x0, c] * (1 - fx) * fy + A[y0 + 1, x0 + 1, c] * fx * fy)


# accent palettes (luminance-normalised later)
WARM = np.array([[1.00, 0.80, 0.40], [1.00, 0.56, 0.52], [1.00, 0.64, 0.30], [1.00, 0.90, 0.70]])
COOL = np.array([[0.55, 0.45, 1.00], [0.38, 0.52, 1.00], [0.42, 0.62, 0.80], [0.75, 0.60, 0.98]])


@njit(cache=True, fastmath=True)
def paint_layer(canvas, ref, thv, imp, x0, y0, L, Wd, per, pha, rr, t, jit, opac,
                use_imp, warm, cool, strength, wscale):
    Hc, Wc = canvas.shape[0], canvas.shape[1]
    n = x0.shape[0]
    for k in range(n):
        f = t / per[k] + pha[k]
        cyc = math.floor(f)
        fr = f - cyc
        life = S.sstep(0.0, 0.22, fr) * S.sstep(1.0, 0.78, fr)
        if life < 0.02:
            continue
        hx = hash1(k * 0.731 + cyc * 17.13)
        hy = hash1(k * 1.379 + cyc * 7.77 + 3.1)
        x = x0[k] + (hx - 0.5) * jit
        y = y0[k] + (hy - 0.5) * jit
        bx = x / 2.0 - 0.25; by = y / 2.0 - 0.25
        a = opac * life
        detm = bil3(wscale, bx / 1.0, by / 1.0, 2)
        if use_imp:
            a *= min(bil3(imp, bx, by, 0) + detm, 1.0)
            if a < 0.03:
                continue
        else:
            a *= 1.0 - 0.85 * detm
            if a < 0.03:
                continue
        cr = bil3(ref, bx, by, 0); cg = bil3(ref, bx, by, 1); cb = bil3(ref, bx, by, 2)
        c2 = bil3(thv, bx, by, 0); s2 = bil3(thv, bx, by, 1)
        sc = bil3(wscale, bx, by, 0)       # >1: elongate (water)
        calm = bil3(wscale, bx, by, 1)
        det = bil3(wscale, bx, by, 2)
        es = bil3(imp, bx, by, 0)
        th = 0.5 * math.atan2(s2, c2) + (rr[k, 0] - 0.5) * 0.30
        # ---- broken colour
        Y = 0.30 * cr + 0.59 * cg + 0.11 * cb
        warmth = (cr - cb) * 0.6
        thr = 0.28 + 0.40 * rr[k, 1]
        ww = S.sstep(thr - 0.15, thr + 0.15, Y + warmth)
        iw = int(rr[k, 2] * 3.999); ic = int(rr[k, 3] * 3.999)
        wr = warm[iw, 0]; wg = warm[iw, 1]; wb = warm[iw, 2]
        kr = cool[ic, 0]; kg = cool[ic, 1]; kb = cool[ic, 2]
        Yw = 0.30 * wr + 0.59 * wg + 0.11 * wb
        Yk = 0.30 * kr + 0.59 * kg + 0.11 * kb
        ar = (wr / Yw * ww + kr / Yk * (1 - ww)) * Y
        ag = (wg / Yw * ww + kg / Yk * (1 - ww)) * Y
        ab = (wb / Yw * ww + kb / Yk * (1 - ww)) * Y
        m = strength * calm * (0.35 + 0.65 * rr[k, 4])
        lj = 1.0 + 0.22 * calm * (rr[k, 5] - 0.5)
        pr = (cr * (1 - m) + ar * m) * lj
        pg = (cg * (1 - m) + ag * m) * lj
        pb = (cb * (1 - m) + ab * m) * lj
        # ---- stroke geometry
        Lk = L[k] * (0.7 + 0.3 * sc) * (1.0 + 0.6 * (sc - 1.0))
        Wk = Wd[k] / (0.8 + 0.2 * sc)
        if not use_imp:
            Lk *= 1.0 - 0.55 * es
            Wk *= 1.0 - 0.45 * es
        ha = Lk * 0.5; hb = Wk * 0.5
        ct = math.cos(th); stt = math.sin(th)
        R = int(ha + 2)
        ix0 = int(x) - R; ix1 = int(x) + R + 1
        iy0 = int(y) - R; iy1 = int(y) + R + 1
        if ix0 < 0: ix0 = 0
        if iy0 < 0: iy0 = 0
        if ix1 > Wc: ix1 = Wc
        if iy1 > Hc: iy1 = Hc
        nb = 2.0 + rr[k, 6] * 3.0
        bph = rr[k, 7] * 6.28
        curv = (rr[k, 8] - 0.5) * 0.5
        for iy in range(iy0, iy1):
            dy = iy + 0.5 - y
            for ix in range(ix0, ix1):
                dx = ix + 0.5 - x
                al = dx * ct + dy * stt
                ac = -dx * stt + dy * ct
                tt = al / ha
                ac = ac - curv * hb * (tt * tt - 0.3) * 1.6
                e = tt * tt + (ac / hb) ** 2
                if e >= 1.0:
                    continue
                shape = S.sstep(1.0, 0.72, e)
                br = 0.92 + 0.08 * math.sin(ac / hb * nb * 3.14159 + bph)
                load = 1.0 - 0.38 * S.sstep(-1.0, 1.0, tt)
                aa = a * shape * br * load
                if aa <= 0.0:
                    continue
                hl = 1.0 + 0.05 * (br - 0.92) / 0.08
                canvas[iy, ix, 0] += (pr * hl - canvas[iy, ix, 0]) * aa
                canvas[iy, ix, 1] += (pg * hl - canvas[iy, ix, 1]) * aa
                canvas[iy, ix, 2] += (pb * hl - canvas[iy, ix, 2]) * aa


@njit(cache=True, fastmath=True)
def paint_beams(canvas, ref, bv, x0, y0, L, Wd, per, pha, rr, t, jit, sx, sy):
    Hc, Wc = canvas.shape[0], canvas.shape[1]
    for k in range(x0.shape[0]):
        f = t / per[k] + pha[k]
        cyc = math.floor(f)
        fr = f - cyc
        life = S.sstep(0.0, 0.3, fr) * S.sstep(1.0, 0.7, fr)
        if life < 0.02:
            continue
        x = x0[k] + (hash1(k * 0.531 + cyc * 13.1) - 0.5) * jit
        y = y0[k] + (hash1(k * 1.113 + cyc * 5.7 + 1.0) - 0.5) * jit
        bx = x / 2.0 - 0.25; by = y / 2.0 - 0.25
        a = bil3(bv, bx, by, 0) * life
        if a < 0.03:
            continue
        cr = bil3(ref, bx, by, 0); cg = bil3(ref, bx, by, 1); cb = bil3(ref, bx, by, 2)
        m = 0.45
        pr = cr * (1 - m) + 1.00 * m * min(1.0, 0.75 + cr * 0.4)
        pg = cg * (1 - m) + 0.86 * m * min(1.0, 0.75 + cr * 0.4)
        pb = cb * (1 - m) + 0.62 * m * min(1.0, 0.75 + cr * 0.4)
        th = math.atan2(y - sy, x - sx)
        ha = L[k] * 0.5; hb = Wd[k] * 0.5
        ct = math.cos(th); st = math.sin(th)
        R = int(ha + 2)
        for iy in range(max(int(y) - R, 0), min(int(y) + R + 1, Hc)):
            dy = iy + 0.5 - y
            for ix in range(max(int(x) - R, 0), min(int(x) + R + 1, Wc)):
                dx = ix + 0.5 - x
                al = dx * ct + dy * st
                ac = -dx * st + dy * ct
                tt = al / ha
                e = tt * tt + (ac / hb) ** 2
                if e >= 1.0:
                    continue
                aa = a * S.sstep(1.0, 0.5, e) * (1.0 - 0.5 * S.sstep(-1.0, 1.0, tt))
                canvas[iy, ix, 0] += (pr - canvas[iy, ix, 0]) * aa
                canvas[iy, ix, 1] += (pg - canvas[iy, ix, 1]) * aa
                canvas[iy, ix, 2] += (pb - canvas[iy, ix, 2]) * aa


def make_layer(spacing, Lr, Wr, per_r, seed):
    r = np.random.RandomState(seed)
    nx = int(W / spacing) + 2; ny = int(H / spacing) + 2
    gx, gy = np.meshgrid(np.arange(nx), np.arange(ny))
    x0 = (gx.ravel() + r.rand(gx.size)) * spacing - spacing * 0.5
    y0 = (gy.ravel() + r.rand(gx.size)) * spacing - spacing * 0.5
    order = r.permutation(x0.size)
    x0 = x0[order]; y0 = y0[order]
    n = x0.size
    L = r.uniform(*Lr, n); Wd = r.uniform(*Wr, n)
    per = r.uniform(*per_r, n); pha = r.rand(n)
    rr = r.rand(n, 9)
    return dict(x0=x0, y0=y0, L=L, Wd=Wd, per=per, pha=pha, rr=rr, jit=spacing * 1.2)


class Painter:
    def __init__(self):
        self.layers = [
            (make_layer(15.0, (40, 62), (15, 21), (1.8, 3.4), 1), 0.92, False, 0.50),
            (make_layer(9.5, (19, 29), (8.5, 12.5), (1.4, 2.8), 2), 0.92, False, 0.55),
            (make_layer(5.6, (10, 15), (4.6, 6.6), (1.0, 2.2), 3), 0.95, True, 0.55),
        ]
        self.beams = make_layer(13.0, (70, 130), (2.6, 4.6), (1.2, 2.4), 7)
        r = np.random.RandomState(9)
        n = gaussian_filter(r.randn(H // 2, W // 2), 1.0)
        n2 = gaussian_filter(r.randn(H // 2, W // 2), 0.6)
        yy, xx = np.mgrid[0:H, 0:W]
        weave = 0.5 + 0.25 * np.sin(xx * 1.55) * np.sin(yy * 1.55 + 0.6) + 0.25 * np.sin((xx + yy) * 0.11)
        self.canvas_tex = (1.0 + 0.030 * zoom(n / n.std(), 2, order=1) * 0.5
                           + 0.018 * (weave - 0.5) + 0.012 * zoom(n2 / n2.std(), 2, order=1) * 0.5)[..., None]
        sn = np.zeros((S.H0, S.W0))
        U, V = np.meshgrid((np.arange(S.W0) + 0.5) / S.SC, (np.arange(S.H0) + 0.5) / S.SC)
        from frame import _fbm_arr
        _fbm_arr(sn.ravel(), (U * 3.0).ravel(), (V * 5.0).ravel(), np.full(U.size, 2.0), 3)
        self.flow_noise = sn
        self.U, self.V = U, V
        vy, vx = np.mgrid[0:H, 0:W]
        cx, cy = W / 2, H * 0.46
        d = np.sqrt(((vx - cx) / W) ** 2 + ((vy - cy) / H) ** 2)
        self.vign = (1 - 0.30 * np.clip((d - 0.30) / 0.45, 0, 1) ** 1.6)[..., None]

    def orientation(self, ref, aG, water, Rmap, sun):
        su, sv = sun
        Y = gaussian_filter(ref @ np.array([0.3, 0.59, 0.11]), 1.0)
        Yb = gaussian_filter(Y, 2.0)
        gy, gx = np.gradient(Y)
        Jxx = gaussian_filter(gx * gx, 3.0); Jyy = gaussian_filter(gy * gy, 3.0)
        Jxy = gaussian_filter(gx * gy, 3.0)
        th_g = 0.5 * np.arctan2(2 * Jxy, Jxx - Jyy)        # gradient direction
        th_iso = th_g + np.pi / 2
        l1 = 0.5 * (Jxx + Jyy) + np.sqrt(0.25 * (Jxx - Jyy) ** 2 + Jxy ** 2)
        l2 = 0.5 * (Jxx + Jyy) - np.sqrt(0.25 * (Jxx - Jyy) ** 2 + Jxy ** 2)
        coh = ((l1 - l2) / (l1 + l2 + 1e-7)) ** 2
        strength = np.clip(np.sqrt(l1) * 60, 0, 1)
        U, V = self.U, self.V
        w = water.astype(np.float64)
        th_sky = 0.18 * self.flow_noise * 3
        th_rad = np.arctan2(V - sv, U - su)
        th_gi = -np.pi / 2 + 0.9 * self.flow_noise * 3
        comps = [
            (th_iso, coh * strength * (0.8 + 2.0 * aG + 1.5 * (1 - w))),
            (th_sky, 0.7 * (1 - aG) * (1 - w)),
            (th_rad, np.clip(Rmap * 3.0, 0, 1.5) * (1 - aG) * (1 - w)),
            (th_gi, 0.5 * aG),
            (np.zeros_like(U) + 0.05 * self.flow_noise, 4.0 * w),
        ]
        c = sum(wt * np.cos(2 * th) for th, wt in comps)
        s = sum(wt * np.sin(2 * th) for th, wt in comps)
        c = gaussian_filter(c, 3.0); s = gaussian_filter(s, 3.0)
        thv = np.stack([c, s], -1)
        gyb, gxb = np.gradient(Yb)
        eb = np.sqrt(gxb ** 2 + gyb ** 2)
        ga = gaussian_filter(aG, 1.5)
        gya, gxa = np.gradient(ga)
        ea = np.sqrt(gxa ** 2 + gya ** 2)
        imp = np.clip((eb - 0.012) * 25 * (1 - 0.85 * np.clip(aG * 1.3, 0, 1))
                      + (ea - 0.01) * 12 + np.clip((Y - 0.85) * 3, 0, 1) * 0.3, 0, 1)
        imp = gaussian_filter(imp, 1.5)[..., None] * 0.95 + 0.05
        near = np.exp(-np.sqrt((U - su) ** 2 + (V - sv) ** 2) / 0.25)
        calm = 0.38 + 0.62 * np.clip(aG * 0.55 + w * 0.8 + near * 0.8, 0, 1)
        wsc = np.stack([1.0 + 1.3 * w, calm, self.detail], -1)
        return thv, imp, wsc

    def set_beams(self, bv):
        self.beamvis = np.ascontiguousarray(bv[..., None])

    def set_detail(self, det):
        self.detail = det

    def paint(self, ref, aG, water, Rmap, sun, t):
        ref = np.ascontiguousarray(ref)
        thv, imp, wsc = self.orientation(ref, aG, water, Rmap, sun)
        det = self.detail[..., None]
        under = gaussian_filter(ref, (2.5, 2.5, 0)) * (1 - det) + gaussian_filter(ref, (0.6, 0.6, 0)) * det
        under = zoom(under, (2, 2, 1), order=1)
        canvas = np.ascontiguousarray(under)
        for lay, opac, use_imp, strength in self.layers:
            paint_layer(canvas, ref, thv, imp, lay['x0'], lay['y0'], lay['L'], lay['Wd'],
                        lay['per'], lay['pha'], lay['rr'], t, lay['jit'], opac, use_imp,
                        WARM, COOL, strength, wsc)
        b = self.beams
        paint_beams(canvas, ref, self.beamvis, b['x0'], b['y0'], b['L'], b['Wd'], b['per'], b['pha'],
                    b['rr'], t, b['jit'], sun[0] * S.SC * 2.0, sun[1] * S.SC * 2.0)
        return canvas

    def finish(self, canvas):
        small = canvas[::4, ::4]
        Y = small @ np.array([0.3, 0.59, 0.11])
        br = small * np.clip((Y - 0.80) / 0.2, 0, 1)[..., None]
        bloom = gaussian_filter(br, (12, 12, 0)) * 0.30 + gaussian_filter(br, (3, 3, 0)) * 0.10
        bloom = zoom(bloom, (4, 4, 1), order=1)
        out = canvas + bloom * np.array([1.0, 0.85, 0.65])
        out = out * self.canvas_tex * self.vign
        return np.clip(out, 0, 1)
