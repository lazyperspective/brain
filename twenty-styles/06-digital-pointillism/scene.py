"""Continuous-tone reference scene (linear RGB) for the pointillist pass.

Dawn balloon festival over a winding river valley; one balloon is a giant
glowing jellyfish.  t in [0,1] is clip time.
"""
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter
from noise import fbm, vnoise

W, H = 1080, 1920
HZ = 1190.0          # horizon line
SUNX, SUNY0, SUNR = 690.0, 1160.0, 56.0


def lin(c):
    c = np.asarray(c, np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def progress(t):
    """Rise progress: steady, then eases to a calm hold over the last ~20%."""
    t1, t2 = 0.70, 0.93
    if t <= t1:
        return t
    u = min((t - t1) / (t2 - t1), 1.0)
    return t1 + (t2 - t1) * 2 / np.pi * np.sin(u * np.pi / 2)


# --------------------------------------------------------------------------- sky
SKY_KEYS = np.array([0.0, 0.30, 0.56, 0.76, 0.90, 1.0], np.float32)
SKY_COLS = np.stack([lin(c) for c in [
    (12, 52, 74), (24, 98, 118), (72, 154, 156), (206, 204, 176), (244, 176, 140), (232, 128, 112)]])


def sky_grad(yn):
    out = np.empty(yn.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(yn, SKY_KEYS, SKY_COLS[:, c])
    return out


@njit(cache=True)
def _clouds(H_, W_, HZ_, tt, seed):
    out = np.zeros((H_, W_), np.float32)
    for y in range(int(HZ_)):
        for x in range(W_):
            # two thin calm bands of stratus
            yn = y / HZ_
            band = 0.0
            b1 = np.exp(-((yn - 0.18) / 0.045) ** 2)
            b2 = np.exp(-((yn - 0.47) / 0.05) ** 2) * 0.9
            b3 = np.exp(-((yn - 0.80) / 0.035) ** 2) * 0.9
            band = 0.0 * b1 + 0.7 * b2 + b3
            if band < 0.02:
                continue
            n = fbm(x * 0.0021 + tt * 0.35, y * 0.016, 5, seed)
            n2 = fbm(x * 0.006 - tt * 0.2, y * 0.04, 3, seed + 9)
            d = (n * 0.8 + n2 * 0.35) * band - 0.42
            if d > 0:
                v = d * 3.2
                out[y, x] = v if v < 1.0 else 1.0
    return out


# --------------------------------------------------------------------------- balloons
@njit(cache=True)
def _profile(v):
    # unit sphere crown, tangent cone to mouth at (0.21, 1.45)
    v0, r0 = 0.5745, 0.8185
    if v < -1.0:
        return 0.0, 0.0
    if v <= v0:
        r = np.sqrt(max(1.0 - v * v, 0.0))
        dr = -v / max(r, 1e-3)
        return r, dr
    if v <= 1.45:
        k = (0.21 - r0) / (1.45 - v0)
        return r0 + (v - v0) * k, k
    return 0.0, 0.0


@njit(cache=True)
def draw_balloon(img, emi, bx, by, R, pat, c1, c2, c3, rot, tilt, burn, haze, hazec,
                 sunx, suny, sunc, skyc, seed):
    H_, W_ = img.shape[0], img.shape[1]
    x0 = max(int(bx - 1.1 * R) - 2, 0)
    x1 = min(int(bx + 1.1 * R) + 3, W_)
    y0 = max(int(by - 1.1 * R) - 2, 0)
    y1 = min(int(by + 2.05 * R) + 3, H_)
    ct = np.cos(tilt)
    st = np.sin(tilt)
    # light direction (sun is low, behind the scene)
    lx = (sunx - bx) / 1920.0
    ly = (suny - by) / 1920.0
    lz = -0.55
    ln = np.sqrt(lx * lx + ly * ly + lz * lz)
    lx /= ln; ly /= ln; lz /= ln
    back = max(-lz, 0.0)
    ngore = 12 + 4 * (seed % 2)
    for y in range(y0, y1):
        for x in range(x0, x1):
            dx = x + 0.5 - bx
            dy = y + 0.5 - by
            u = (ct * dx + st * dy) / R
            v = (-st * dx + ct * dy) / R
            # -------- basket, cables, flame
            if v > 1.45:
                if v > 1.58 and v < 1.82 and abs(u) < 0.16:
                    shade = 0.05 + 0.05 * (u + 0.16) / 0.32
                    a = min(1.0, (0.16 - abs(u)) * R * 0.7, (v - 1.58) * R * 0.7, (1.82 - v) * R * 0.7)
                    for c in range(3):
                        col = shade * (0.55, 0.28, 0.12)[c] + 0.15 * burn * (1.0, 0.5, 0.15)[c]
                        col = col * (1 - haze) + hazec[c] * haze
                        img[y, x, c] = img[y, x, c] * (1 - a) + col * a
                    continue
                # cables
                if v < 1.58:
                    tq = (v - 1.45) / 0.13
                    for side in (-1.0, 1.0):
                        cx = side * (0.21 + (0.15 - 0.21) * tq)
                        dd = abs(u - cx) * R
                        if dd < 0.9:
                            a = (0.9 - dd) * 0.8
                            for c in range(3):
                                col = 0.04 * (1 - haze) + hazec[c] * haze
                                img[y, x, c] = img[y, x, c] * (1 - a) + col * a
                # flame
                if burn > 0.01:
                    fv = (v - 1.30) / 0.30
                    if fv > 0 and fv < 1:
                        fw = 0.10 * np.sqrt(fv) * (1 - fv) * 2.2
                        if abs(u) < fw:
                            k = burn * (1 - abs(u) / fw)
                            for c in range(3):
                                fc = (1.0, 0.75, 0.32)[c] * 6.0 * k
                                img[y, x, c] += fc
                                emi[y, x, c] += fc
                continue
            r, dr = _profile(v)
            if r <= 0.0:
                continue
            ed = (r - abs(u)) * R  # pixels inside edge
            if ed <= 0:
                continue
            a = min(ed, 1.0)
            s = u / r
            if s > 1.0:
                s = 1.0
            if s < -1.0:
                s = -1.0
            th = np.arcsin(s)
            nzc = np.sqrt(max(1 - s * s, 0.0))
            nx, ny, nz = s, -dr, nzc
            nn = np.sqrt(nx * nx + ny * ny + nz * nz)
            nx /= nn; ny /= nn; nz /= nn
            # ---------- pattern
            ga = (th + rot) * ngore / (2 * np.pi) + 100.0
            gi = int(np.floor(ga))
            gf = ga - gi
            col0 = c1
            if pat == 0:
                col0 = c1 if gi % 2 == 0 else c2
                if v > 0.95:
                    col0 = c3
            elif pat == 1:
                m = gi % 3
                col0 = c1 if m == 0 else (c2 if m == 1 else c3)
            elif pat == 2:
                tri = abs(gf - 0.5) * 2
                if abs(v - 0.05 - 0.22 * tri) < 0.13:
                    col0 = c2
                elif abs(v - 0.05 - 0.22 * tri) < 0.19:
                    col0 = c3
                else:
                    col0 = c1
            elif pat == 3:
                if v < -0.62:
                    col0 = c3
                elif v > 0.75:
                    col0 = c2
                else:
                    col0 = c1 if gi % 2 == 0 else c2
            elif pat == 4:
                k = int(np.floor((v + 1.2) * 3.2))
                tri = abs(gf - 0.5)
                col0 = c1 if (gi + k) % 2 == 0 else c2
                if abs((v + 1.2) * 3.2 - k - 0.5) < 0.5 - tri:
                    col0 = c3 if (gi + k) % 2 == 0 else c1
            else:
                k = int(np.floor(ga * 0.5 + v * 2.2))
                col0 = c1 if k % 3 == 0 else (c2 if k % 3 == 1 else c3)
            # seams
            seam = 1.0
            if R > 60:
                gd = min(gf, 1 - gf) * (2 * np.pi / ngore) * r * R * nz
                if gd < 0.8:
                    seam = 0.78 + 0.22 * gd / 0.8
            # ---------- lighting
            ndl = nx * lx + ny * ly + nz * lz
            diff = max(ndl, 0.0)
            wrap = max((ndl + 0.35) / 1.35, 0.0)
            trans = back ** 2 * (0.25 + 0.75 * max((ndl + 0.6) / 1.6, 0.0) ** 2)
            amb_up = 0.30 + 0.30 * max(-ny, 0.0) + 0.12 * nz
            glow = 0.0
            if burn > 0.01:
                glow = burn * np.exp(-(1.45 - v) * 2.2) * (0.6 + 0.4 * nz)
            # limb darkening of opaque fabric
            limb = 0.55 + 0.45 * nz
            for c in range(3):
                alb = col0[c]
                L = alb * (skyc[c] * amb_up * limb + sunc[c] * (diff * 1.6 + wrap * 0.35)) \
                    + alb * np.sqrt(alb) * sunc[c] * trans * 3.2 \
                    + alb * (1.0, 0.55, 0.2)[c] * glow * 2.2
                L *= seam
                L = L * (1 - haze) + hazec[c] * haze
                img[y, x, c] = img[y, x, c] * (1 - a) + L * a
                if glow > 0:
                    emi[y, x, c] += alb * (1.0, 0.55, 0.2)[c] * glow * 0.6 * a


# --------------------------------------------------------------------------- jellyfish
@njit(cache=True)
def draw_jelly_bell(img, emi, jx, jy, R, pulse, tt, seed):
    """Bell: dome above rim line at jy. Translucent, self-luminous."""
    H_, W_ = img.shape[0], img.shape[1]
    Rx = R * (1.0 + 0.07 * pulse)
    Ry = R * 0.78 * (1.0 - 0.08 * pulse)
    x0 = max(int(jx - Rx * 1.1), 0)
    x1 = min(int(jx + Rx * 1.1) + 1, W_)
    y0 = max(int(jy - Ry * 1.1), 0)
    y1 = min(int(jy + R * 0.25) + 1, H_)
    aqua = (0.10, 0.80, 0.78)
    core = (0.70, 1.0, 0.95)
    pink = (1.0, 0.30, 0.20)
    for y in range(y0, y1):
        for x in range(x0, x1):
            u = (x + 0.5 - jx) / Rx
            v = (y + 0.5 - jy) / Ry      # -1 top .. 0 rim
            # rim: lappets & slight flare
            ang = np.arcsin(max(-1.0, min(1.0, u)))
            lap = 0.06 * abs(np.sin(ang * 8.0 + 0.3)) + 0.02
            flare = 0.05 * u * u
            vrim = 0.0 + lap + flare
            rr = u * u + (min(v, 0.0)) ** 2
            if rr >= 1.0 or v > vrim:
                continue
            edge = min((1.0 - np.sqrt(rr)) * Rx, (vrim - v) * Ry)
            a = min(edge / 1.5, 1.0)
            nz = np.sqrt(max(1.0 - rr, 0.0))
            fres = (1.0 - nz) ** 1.6
            # interior anatomy
            # radial canals (meridians)
            th = ang
            can = 0.0
            for k in range(-3, 4):
                ck = np.sin(k * 0.42)
                cu = ck * np.sqrt(max(1.0 - v * v, 0.0)) if v < 0 else ck
                d = abs(u - cu) * Rx
                if d < 2.2:
                    can = max(can, 1.0 - d / 2.2)
            # four horseshoe gonads (two in front, two behind)
            gon = 0.0
            for g in range(4):
                gx = (-0.38, 0.38, -0.12, 0.14)[g] * (1 + 0.05 * pulse)
                gy = (-0.40, -0.40, -0.55, -0.55)[g]
                gw = (1.0, 1.0, 0.55, 0.55)[g]
                d = np.sqrt(((u - gx) / 0.20) ** 2 + ((v - gy) / 0.24) ** 2)
                ring = np.exp(-((d - 0.78) / 0.34) ** 2) * (1.0 if (v - gy) < 0.12 else 0.4)
                gon = max(gon, ring * gw)
            # warm burner heart inside the bell
            hd = np.sqrt((u / 0.16) ** 2 + ((v + 0.16) / 0.26) ** 2)
            heart = np.exp(-hd * hd * 1.6)
            # shimmer of bioluminescence running down the bell
            sh = 0.5 + 0.5 * np.sin(v * 14.0 - tt * 2 * np.pi * 2.0 + u * 3.0)
            rimb = np.exp(-((v - vrim) * Ry / 5.0) ** 2)
            for c in range(3):
                base = core[c] * (0.04 + 0.08 * nz) + aqua[c] * (0.75 * fres + 0.16)
                base += aqua[c] * can * 0.35 * (0.6 + 0.4 * sh)
                base = base * (1 - 0.8 * gon) + pink[c] * gon * 1.0
                base += (1.0, 0.62, 0.25)[c] * heart * 1.6
                base += core[c] * rimb * 1.2
                base *= 1.0 + 0.15 * sh
                tr = 0.55 + 0.4 * fres
                img[y, x, c] = img[y, x, c] * (1 - a * tr) + base * a
                emi[y, x, c] += base * a * 0.55


@njit(cache=True)
def splat_line(img, emi, xs, ys, rads, col, alpha, emk):
    H_, W_ = img.shape[0], img.shape[1]
    n = xs.shape[0]
    # accumulate max-coverage mask along the polyline then composite
    for i in range(n - 1):
        ax, ay, bx, by = xs[i], ys[i], xs[i + 1], ys[i + 1]
        ra, rb = rads[i], rads[i + 1]
        rm = max(ra, rb) + 1.5
        x0 = max(int(min(ax, bx) - rm), 0)
        x1 = min(int(max(ax, bx) + rm) + 1, W_)
        y0 = max(int(min(ay, by) - rm), 0)
        y1 = min(int(max(ay, by) + rm) + 1, H_)
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy + 1e-9
        for y in range(y0, y1):
            for x in range(x0, x1):
                px, py = x + 0.5 - ax, y + 0.5 - ay
                h = (px * vx + py * vy) / L2
                if h < 0:
                    h = 0.0
                if h > 1:
                    h = 1.0
                dx, dy = px - vx * h, py - vy * h
                d = np.sqrt(dx * dx + dy * dy)
                r = ra + (rb - ra) * h
                cov = r + 0.5 - d
                if cov <= 0:
                    continue
                if cov > 1:
                    cov = 1.0
                a = cov * alpha[i]
                # avoid double-darkening on joints: use max blend toward colour
                for c in range(3):
                    target = col[i, c]
                    cur = img[y, x, c]
                    nv = cur * (1 - a) + target * a
                    if emk > 0:
                        nv = cur + target * a * 0.6
                        emi[y, x, c] += target * a * emk
                    img[y, x, c] = nv


# --------------------------------------------------------------------------- terrain
def ridge(x, base, amp, freq, seed, oct=5):
    n = np.array([fbm(xx * freq, 0.37, oct, seed) for xx in x], np.float32)
    return base - amp * (n - 0.5) * 2


class Scene:
    def __init__(self):
        rng = np.random.default_rng(7)
        self.yy, self.xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.yy += 0.5
        self.xx += 0.5
        xs = np.arange(W, dtype=np.float32) + 0.5
        # --- terrain silhouettes (static)
        self.far = ridge(xs, HZ - 14, 14, 0.006, 3) - 26 * np.exp(-((xs - 180) / 260) ** 2) \
            - 10 * np.exp(-((xs - 950) / 160) ** 2)
        # valley sides: paper-cut layers that slope down into the valley floor
        def side(x0, ytop, xend, base, p, seed, amp, left=True):
            u = smoothstep(0, 1, (xs - x0) / (xend - x0)) if left else smoothstep(0, 1, (x0 - xs) / (x0 - xend))
            sil = base - (base - ytop) * (1 - u) ** p
            bump = ridge(xs, 0, amp, 0.009, seed) * (1 - u)
            return (sil + bump).astype(np.float32), np.float32(base)
        lay = []
        lay.append(side(0, HZ - 95, 620, HZ + 16, 1.25, 5, 12) + (0.10, 0))
        lay.append(side(1080, HZ - 72, 780, HZ + 12, 1.3, 6, 10, False) + (0.12, 0))
        lay.append(side(0, HZ - 30, 520, HZ + 70, 1.5, 7, 14) + (0.38, 1))
        lay.append(side(1080, HZ - 12, 820, HZ + 96, 1.6, 8, 12, False) + (0.42, 1))
        lay.append(side(0, HZ + 70, 470, HZ + 240, 1.7, 9, 16) + (0.66, 2))
        lay.append(side(1080, HZ + 140, 860, HZ + 330, 1.8, 10, 14, False) + (0.72, 2))
        self.layers = lay
        # foreground hill on the left where the watcher stands, and a near right bank
        FG = 1585 + 50 * smoothstep(0, 420, xs) + 520 * smoothstep(380, 700, xs) ** 1.6 \
            - 26 * np.exp(-((xs - 300) / 110) ** 2) + ridge(xs, 0, 6, 0.02, 11, 3)
        R4 = H + 60 - (H + 60 - (HZ + 470)) * smoothstep(800, 1080, xs) ** 0.9 + ridge(xs, 0, 8, 0.015, 12) * smoothstep(800, 1080, xs)
        self.fg = FG.astype(np.float32)
        self.r4 = R4.astype(np.float32)
        # field texture for floor and hills
        self.tex = np.zeros((H, W), np.float32)
        self.tex2 = np.zeros((H, W), np.float32)
        _tex(self.tex, self.tex2)
        # --- balloons
        self.balloons = self._make_balloons(rng)

    def _make_balloons(self, rng):
        P = {k: lin(v) for k, v in dict(
            verm=(226, 64, 40), orange=(246, 128, 30), gold=(250, 196, 52), cream=(246, 232, 200),
            teal=(20, 132, 136), deep=(24, 52, 96), rose=(236, 104, 110), red=(176, 28, 36),
            aqua=(110, 200, 196), plum=(110, 40, 70)).items()}
        combos = [
            ('verm', 'gold', 'cream'), ('orange', 'cream', 'teal'), ('gold', 'verm', 'deep'),
            ('teal', 'cream', 'orange'), ('red', 'gold', 'cream'), ('cream', 'orange', 'verm'),
            ('deep', 'gold', 'verm'), ('rose', 'cream', 'gold'), ('orange', 'deep', 'gold'),
            ('verm', 'cream', 'teal'), ('gold', 'teal', 'cream'), ('aqua', 'cream', 'verm'),
            ('plum', 'red', 'plum'),
        ]
        # hand-placed key balloons: x, y, R, pattern, combo, burn period phase
        key = [
            (905, 640, 118, 2, 0),
            (140, 1030, 66, 0, 1),
            (985, 1010, 50, 4, 3),
            (700, 905, 40, 1, 4),
            (300, 1170, 30, 3, 5),
            (95, 300, 62, 5, 2),
            (760, 160, 40, 0, 6),
            (450, 120, 26, 3, 7),
            (SUNX - 6, SUNY0 - 22, 19, 0, 8),
        ]
        out = []
        for i, (x, y, R, pat, ci) in enumerate(key):
            out.append(dict(x=x, y=y, R=R, pat=pat, cols=[P[k] for k in combos[ci]], seed=i))
        # distant swarm lifting out of the mist above the valley
        n = 0
        tries = 0
        while n < 20 and tries < 4000:
            tries += 1
            x = rng.uniform(60, 1040)
            dep = rng.uniform(0, 1) ** 1.6
            y = HZ - 25 - dep * 420 - rng.uniform(0, 50)
            R = 9 + 20 * dep + rng.uniform(0, 4)
            ok = True
            for b in out:
                if np.hypot(b['x'] - x, b['y'] + 0.4 * b['R'] - y - 0.4 * R) < (b['R'] + R) * 1.35:
                    ok = False
                    break
            if np.hypot(x - SUNX, y - SUNY0) < 110:
                ok = False
            if abs(x - 410) < 290 and y < 1160:  # keep clear of the jelly's tentacles
                ok = False
            if not ok:
                continue
            out.append(dict(x=x, y=y, R=R, pat=int(rng.integers(0, 6)),
                            cols=[P[k] for k in combos[int(rng.integers(0, len(combos)))]], seed=100 + n))
            n += 1
        for b in out:
            b['phase'] = rng.uniform(0, 2 * np.pi)
            b['burnph'] = rng.uniform(0, 1)
            b['rot0'] = rng.uniform(0, 6.28)
        out.sort(key=lambda b: b['R'])
        return out

    # ------------------------------------------------------------------ render
    def render(self, t):
        p = progress(t)
        yy, xx = self.yy, self.xx
        suny = SUNY0 - 22 * p
        glowk = 0.85 + 0.45 * p
        img = np.zeros((H, W, 3), np.float32)
        emi = np.zeros((H, W, 3), np.float32)
        # ----- sky
        yn = np.clip(yy / HZ, 0, 1.2)
        sky = sky_grad(np.minimum(yn, 1.0))
        dx = (xx - SUNX) / H
        dy = (yy - suny) / H
        d = np.sqrt(dx * dx * 0.8 + dy * dy)
        d2 = np.sqrt(dx * dx + dy * dy)
        sunc = lin((255, 196, 120))
        g = (1.5 * np.exp(-d / 0.022) + 0.65 * np.exp(-d / 0.07) + 0.14 * np.exp(-d / 0.2)) * glowk
        sky += g[..., None] * sunc
        cl = _clouds(H, W, HZ, t, 21)
        # cloud colour: underlit rose/orange, brighter nearer the sun
        cup = lin((236, 132, 118)) * 0.9
        cdn = lin((255, 176, 104))
        ccol = cup + (cdn - cup) * smoothstep(0.3, 0.95, yn)[..., None]
        ccol = ccol * (0.75 + 1.2 * np.exp(-d / 0.18))[..., None]
        sky = sky * (1 - cl[..., None]) + ccol * cl[..., None]
        # sun disc
        sd = np.sqrt((xx - SUNX) ** 2 + (yy - suny) ** 2)
        disc = np.clip(SUNR + 0.5 - sd, 0, 1)
        sky += disc[..., None] * lin((255, 244, 214)) * 7.0
        emi += disc[..., None] * lin((255, 236, 190)) * 6.0
        img[:] = sky
        # ----- far ridge (above horizon)
        far = self.far[None, :]
        fm = np.clip(yy - far, 0, 1) * (yy < HZ + 4)
        hazy = sky_grad(np.full((H, W), 0.97, np.float32)) * 0.62 + lin((150, 120, 170)) * 0.25
        hazy += (0.9 * np.exp(-d2 / 0.05) * glowk)[..., None] * sunc
        img = img * (1 - fm[..., None]) + hazy * fm[..., None]
        # ----- valley floor + river (below horizon)
        self._floor(img, emi, t, suny, glowk, d2)
        # ----- far balloons, then paper-cut valley layers with mist pooled at their feet
        balloons = self.balloons
        skyc = lin((150, 180, 196)) * 0.9
        for b in balloons:
            if b['R'] < 16:
                self._balloon(img, emi, b, t, p, suny, skyc)
        self._mist(img, t, glowk, d2, 0, HZ - 50, HZ + 24, 0.8)
        L = self.layers
        for i in range(0, 6, 2):
            for k in (i, i + 1):
                self._layer(img, *L[k], t, glowk, d2)
            base = max(L[i][1], L[i + 1][1])
            self._mist(img, t, glowk, d2, i // 2 + 1, min(L[i][1], L[i + 1][1]) - 30, base + 40,
                       (0.92, 0.88, 0.8)[i // 2])
            if i == 0:
                for b in balloons:
                    if 16 <= b['R'] < 35:
                        self._balloon(img, emi, b, t, p, suny, skyc)
        for b in balloons:
            if 35 <= b['R'] < 100:
                self._balloon(img, emi, b, t, p, suny, skyc)
        self._jelly(img, emi, t, p)
        for b in balloons:
            if b['R'] >= 100:
                self._balloon(img, emi, b, t, p, suny, skyc)
        # foreground hill, trees, watcher
        self._foreground(img, emi, t, glowk, d2)
        return img, emi

    def _floor(self, img, emi, t, suny, glowk, d2):
        yy, xx = self.yy, self.xx
        m = yy > HZ
        q = np.clip((yy - HZ) / (H - HZ), 1e-3, 1)
        z = 1.0 / q
        # fields: cool shadowed teal, hazed to gold toward horizon
        base = lin((24, 70, 76)) * (0.75 + 0.5 * self.tex[..., None]) + lin((90, 70, 40)) * 0.25 * self.tex2[..., None]
        haze = np.exp(-q * 13.0)[..., None]
        hz = lin((240, 190, 130)) * (0.55 + 1.1 * np.exp(-np.abs(xx - SUNX) / 240))[..., None]
        fl = base * (1 - haze) + hz * haze
        # river: perspective meander converging on the sun
        wz = 230 * np.sin(1.1 * z + 2.2) + 90 * np.sin(2.6 * z + 0.4)
        cx = SUNX + (wz + (650 - SUNX) - 230 * np.sin(1.1 + 2.2) - 90 * np.sin(2.6 + 0.4)) * q
        hw = 3 + 80 * q
        rd = np.abs(xx - cx) / hw
        river = np.clip((1 - rd) * hw * 0.8, 0, 1) * (q > 0.003)
        ym = HZ - (yy - HZ) * 0.9
        refl = sky_grad(np.clip(ym / HZ, 0, 1)) * 0.5
        rip = 0.5 + 0.5 * np.sin(z * 70 + 2.5 * np.sin(xx * 0.017 + z * 3) + t * 2 * np.pi)
        refl = refl * (0.35 + 0.95 * rip ** 2)[..., None]
        # soft gold path under the sun, broken into glints
        col = np.exp(-np.abs(xx - SUNX) / (18 + 90 * q))
        nz = self.tex2 * 0 + np.sin(yy * 0.55 + 3 * np.sin(xx * 0.045 + yy * 0.013) + t * 25) * 0.5 + 0.5
        glint = (nz ** 16) * np.exp(-np.abs(xx - SUNX) / (50 + 200 * q))
        rv = refl + (col * 0.16 * glowk)[..., None] * lin((255, 196, 120)) \
            + (glint * 2.0 * glowk)[..., None] * lin((255, 230, 170))
        # darker banks
        bank = np.clip((rd - 0.78) / 0.22, 0, 1)[..., None]
        rv = rv * (1 - 0.5 * bank)
        fl = fl * (1 - river[..., None]) + rv * river[..., None]
        img[m] = fl[m]

    LAYER_COLS = [((176, 112, 128), (128, 96, 132)), ((48, 104, 116), (30, 78, 96)), ((16, 54, 70), (12, 38, 54))]

    def _layer(self, img, curve, base, dep, idx, t, glowk, d2):
        yy, xx = self.yy, self.xx
        s = curve[None, :]
        cov = np.clip(yy - s, 0, 1) * np.clip(base - yy, 0, 1)
        top_c, bot_c = [lin(c) for c in self.LAYER_COLS[idx]]
        fr = np.clip((yy - s) / np.maximum(base - s, 20), 0, 1)[..., None]
        colr = top_c + (bot_c - top_c) * fr
        colr = colr * (0.9 + 0.2 * self.tex[..., None])
        sunw = np.exp(-d2 / 0.14)[..., None] * glowk
        colr = colr + lin((240, 160, 110)) * (0.55 * (1 - dep)) * sunw
        # warm rim of dawn light along the crest
        rim = np.exp(-np.clip(yy - s, 0, 1e9) / 3.0)[..., None]
        colr = colr + rim * lin((255, 160, 80)) * (0.35 + 1.6 * sunw) * (1.0 - 0.4 * dep)
        img[:] = img * (1 - cov[..., None]) + colr * cov[..., None]

    def _mist(self, img, t, glowk, d2, which, y0, y1, amax):
        out = np.zeros((H, W), np.float32)
        _mist_numba(out, int(y0), int(y1), (y0 + y1) / 2 + (y1 - y0) * 0.15, t, which)
        mc_far = lin((236, 206, 200))
        mc_sun = lin((255, 210, 150))
        mc = mc_far + (mc_sun - mc_far) * np.exp(-d2 / 0.2)[..., None]
        mc = mc * (0.75 + 0.9 * np.exp(-d2 / 0.12) * glowk)[..., None]
        mc = mc * (1.05 - 0.35 * smoothstep(y0, y1 + 60, self.yy))[..., None]
        edge = np.clip(out * (1 - out) * 4, 0, 1)[..., None]
        mc = mc * (1.0 + 0.3 * edge)
        a = (out * amax)[..., None]
        img[:] = img * (1 - a) + mc * a

    def _balloon(self, img, emi, b, t, p, suny, skyc):
        R = b['R']
        speed = 0.8 * R  # nearer (bigger) balloons climb faster on screen
        by = b['y'] - speed * p
        sway = 0.06 * R * np.sin(2 * np.pi * (t * 0.6) + b['phase'])
        bx = b['x'] + sway
        tilt = 0.035 * np.cos(2 * np.pi * (t * 0.6) + b['phase'])
        rot = b['rot0'] + 0.25 * t * (1 if b['seed'] % 2 else -1)
        # burner: on in bursts
        ph = (t * 1.3 + b['burnph']) % 1.0
        burn = 1.0 if ph < 0.32 else 0.0
        if R < 10:
            burn = 0.0
        burn *= 0.85 + 0.15 * np.sin(t * 120 + b['seed'])
        dep = np.clip((R - 6) / 140, 0, 1)
        haze = float(0.42 * (1 - dep) ** 2.5)
        if b['seed'] == 8:
            haze = 0.0
        hy = np.clip(by / HZ, 0, 1)
        hazec = sky_grad(np.array([hy], np.float32))[0] * 1.0
        hazec = hazec + lin((255, 196, 120)) * 0.6 * np.exp(-np.hypot(bx - SUNX, by - suny) / H / 0.09)
        sunc = lin((255, 178, 108)) * 1.25
        c1, c2, c3 = [tuple(float(v) for v in c) for c in b['cols']]
        draw_balloon(img, emi, bx, by, R, b['pat'], c1, c2, c3, rot, tilt, burn, haze,
                     hazec.astype(np.float32), SUNX, suny, sunc.astype(np.float32),
                     skyc.astype(np.float32), b['seed'])

    def _jelly(self, img, emi, t, p):
        R = 250.0
        jx = 410 + 14 * np.sin(2 * np.pi * t * 0.5 + 0.7)
        jy = 548 - 60 * p
        # bell pulse: two slow contractions over the clip
        ph = 2 * np.pi * t * 2.0
        pulse = np.sin(ph) * 0.5 + 0.5
        pulse = pulse ** 1.5
        # tentacles behind the bell
        rng = np.random.default_rng(3)
        ntent = 15
        for i in range(ntent):
            phi = np.pi * (i + 0.5) / ntent
            ox = jx + R * (1 + 0.06 * pulse) * np.cos(phi) * 0.98
            oy = jy + 0.06 * R * np.sin(phi) * 0.8 + 6
            Lt = R * rng.uniform(2.6, 3.7)
            n = 140
            s = np.linspace(0, 1, n)
            amp = 4 + 32 * s ** 1.3
            wave = amp * np.sin(6.0 * s * np.pi - 2 * np.pi * t * 1.0 + i * 0.7) \
                + 10 * s * np.sin(2 * np.pi * t * 0.5 + i)
            xs = ox + wave - (ox - jx) * 0.35 * s ** 0.8 + 30 * s ** 2
            ys = oy + Lt * s * (1 - 0.05 * pulse)
            rad = (5.0 - 3.2 * s).astype(np.float64)
            # beaded nematocyst clusters
            beads = 0.5 + 0.5 * np.cos(s * 44 + i)
            rad = rad + 2.2 * (beads > 0.80) * (1 - 0.6 * s)
            col = np.zeros((n, 3))
            pk = lin((255, 140, 150))
            aq = lin((150, 245, 240))
            mix = (beads > 0.80)[:, None] * 1.0
            col[:] = (aq * (1 - mix) + pk * mix) * (1.1 - 0.7 * s)[:, None]
            alpha = (0.95 * (1 - s ** 2)).astype(np.float64)
            splat_line(img, emi, xs.astype(np.float64), ys.astype(np.float64), rad, col, alpha, 0.7)
        # oral arms: frilled ribbons
        for i in range(4):
            off = (-0.22, -0.07, 0.08, 0.23)[i] * R
            n = 160
            s = np.linspace(0, 1, n)
            Lt = R * (2.0 + 0.25 * i % 2)
            wave = (8 + 26 * s) * np.sin(4.0 * s * np.pi - 2 * np.pi * t * 1.0 + i * 1.7)
            xs = jx + off * (1 - 0.4 * s) + wave
            ys = jy + 8 + Lt * s
            frill = 1 + 0.45 * np.sin(s * 90 + i * 2) ** 2
            rad = ((13 - 9 * s) * frill).astype(np.float64)
            col = np.zeros((n, 3))
            col[:] = (lin((255, 150, 140)) * (1 - s)[:, None] * 1.0 + lin((255, 214, 196)) * s[:, None] * 0.7)
            alpha = (0.85 * (1 - s ** 1.5)).astype(np.float64)
            splat_line(img, emi, xs.astype(np.float64), ys.astype(np.float64), rad, col, alpha, 0.6)
        # basket hanging inside the oral arms, with a tiny pilot
        bxk, byk = jx + 2, jy + 0.62 * R
        x0, x1 = int(bxk - 13), int(bxk + 13)
        y0, y1 = int(byk), int(byk + 22)
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * 0.1 + lin((70, 34, 18)) * 0.9
        img[y0 - 9:y0, int(bxk) - 3:int(bxk) + 4] = lin((40, 20, 30))
        for sgn in (-1, 1):
            xs = np.linspace(jx + sgn * 0.16 * R, bxk + sgn * 12, 40)
            ys = np.linspace(jy + 6, byk, 40)
            splat_line(img, emi, xs, ys, np.full(40, 0.6), np.tile(lin((60, 40, 50)), (40, 1)).astype(np.float64),
                       np.full(40, 0.9), 0.0)
        draw_jelly_bell(img, emi, jx, jy, R, pulse, t, 1)
        self.jelly_pos = (jx, jy, R)

    def _foreground(self, img, emi, t, glowk, d2):
        yy, xx = self.yy, self.xx
        s = self.fg[None, :]
        cov = np.clip(yy - s, 0, 1)
        base = lin((16, 38, 48)) * (0.7 + 0.6 * self.tex[..., None])
        base = base + lin((60, 40, 70)) * 0.4 * self.tex2[..., None]
        rim = np.exp(-np.clip(yy - s, 0, 1e9) / 3.0)[..., None]
        base = base + rim * lin((255, 160, 80)) * 0.9
        img[:] = img * (1 - cov[..., None]) + base * cov[..., None]
        s4 = self.r4[None, :]
        cov4 = np.clip(yy - s4, 0, 1)
        rim4 = np.exp(-np.clip(yy - s4, 0, 1e9) / 3.0)[..., None]
        b4 = lin((14, 36, 50)) * (0.75 + 0.5 * self.tex[..., None]) + rim4 * lin((255, 160, 80)) * 0.8
        img[:] = img * (1 - cov4[..., None]) + b4 * cov4[..., None]
        # bead trees on the hill (round crowns of clustered dabs)
        trees = [(70, 0, 100), (200, 0, 66), (470, 0, 40), (1040, 0, 54), (960, 0, 34)]
        for (tx, ty, tr) in trees:
            gy = np.interp(tx, np.arange(W), np.minimum(self.fg, self.r4))
            ty = gy - tr * 0.95
            _tree(img, tx, ty, tr, gy, t, int(tx))
        # the watcher on the crest
        fx = 300.0
        gy = float(np.interp(fx, np.arange(W), self.fg))
        _figure(img, emi, fx, gy, t)


@njit(cache=True)
def _tex(tex, tex2):
    H_, W_ = tex.shape
    for y in range(H_):
        for x in range(W_):
            tex[y, x] = fbm(x * 0.012, y * 0.03, 4, 77)
            tex2[y, x] = max(fbm(x * 0.006, y * 0.015, 3, 91) - 0.5, 0.0) * 2


@njit(cache=True)
def _mist_numba(out, y0, y1, yc, t, which):
    """A fog bank: billowy top edge around the upper part of [y0,y1], dense core,
    fading out below y1, plus thin wisps drifting above."""
    span = y1 - y0
    for x in range(out.shape[1]):
        dr = t * (0.18 + 0.07 * which)
        top = y0 + span * (0.15 + 0.55 * fbm(x * 0.0042 + dr + which * 3.1, 0.3 + which, 5, 40 + which))
        for y in range(max(int(y0 - span * 0.6), 0), min(int(y1 + 90), out.shape[0])):
            soft = 16.0
            d = (y - top) / soft
            bank = 0.0
            if d > 0:
                bank = 1.0 - np.exp(-d * 1.4)
            # fade below the bank's floor
            if y > y1:
                bank *= np.exp(-(y - y1) / 45.0)
            bil = 0.82 + 0.3 * fbm(x * 0.012 + dr * 2, y * 0.03, 3, 60 + which)
            # wisps above the bank
            wy = (top - y) / (span * 0.6 + 1)
            wisp = 0.0
            if wy > 0 and wy < 1:
                n = fbm(x * 0.0028 + dr * 1.6, y * 0.05, 4, 80 + which)
                wisp = max(n - 0.55, 0.0) * 2.6 * (1 - wy)
            v = bank * bil + wisp
            if v > 1.0:
                v = 1.0
            if v > out[y, x]:
                out[y, x] = v


@njit(cache=True)
def _tree(img, tx, ty, tr, gy, t, seed):
    H_, W_ = img.shape[0], img.shape[1]
    # trunk
    for y in range(int(ty), int(gy) + 2):
        for x in range(int(tx - tr * 0.07), int(tx + tr * 0.07) + 1):
            if 0 <= x < W_ and 0 <= y < H_:
                for c in range(3):
                    img[y, x, c] = (0.012, 0.010, 0.016)[c]
    for y in range(int(ty - tr * 1.25), int(ty + tr * 0.8)):
        for x in range(int(tx - tr * 1.2), int(tx + tr * 1.2)):
            if not (0 <= x < W_ and 0 <= y < H_):
                continue
            u = (x - tx) / tr
            v = (y - ty) / tr
            ang = np.arctan2(v, u)
            rr = 0.86 + 0.16 * (fbm(np.cos(ang) * 2 + seed, np.sin(ang) * 2, 3, seed) - 0.5) * 2
            # lumpy cumulus-like crown
            d = np.sqrt(u * u + (v * 1.08) ** 2)
            lump = fbm(x * 0.05, y * 0.05, 3, seed + 3)
            if d > rr + 0.12 * (lump - 0.5):
                continue
            # light from the sun (right, low, behind): warm rim on right edge
            edge = (rr - d) * tr
            rim = np.exp(-edge / 4.0) * max(u, 0.0) * 1.6
            sh = 0.6 + 0.8 * lump
            for c in range(3):
                bc = (0.010, 0.034, 0.040)[c] * sh + (0.02, 0.008, 0.03)[c] * (1 - lump)
                bc += (1.0, 0.45, 0.14)[c] * rim * 0.9
                img[y, x, c] = bc


@njit(cache=True)
def _figure(img, emi, fx, gy, t):
    # a tiny cloaked figure (about 50 px) holding up a lantern, watching the sky
    hgt = 66.0
    for y in range(int(gy - hgt - 2), int(gy) + 1):
        for x in range(int(fx - 16), int(fx + 16)):
            v = (gy - y) / hgt    # 0 feet .. 1 head top
            u = (x + 0.5 - fx)
            inside = False
            col = (0.006, 0.008, 0.014)
            if v < 0.30:  # legs
                if abs(u + 2.6) < 2.2 or abs(u - 2.6) < 2.2:
                    inside = True
            elif v < 0.80:  # long coat, flaring at the hem
                w = 6.0 + (0.80 - v) * 12
                if abs(u + 0.6 * (0.8 - v) * 3) < w:
                    inside = True
            elif v < 0.86:  # scarf
                if abs(u) < 5.0 or (u < 0 and u > -15 and v > 0.80 and v < 0.85):
                    inside = True
                    col = (0.70, 0.05, 0.02)
            else:
                if (u - 0.4) ** 2 + ((v - 0.93) * hgt) ** 2 < 4.8 ** 2:
                    inside = True
            # raised arm toward the lantern
            if v > 0.62 and v < 0.80:
                ax = 5.0 + (v - 0.62) / 0.18 * 9.0
                if abs(u - ax) < 2.2:
                    inside = True
            if inside:
                for c in range(3):
                    img[y, x, c] = col[c]
    # lantern held out at shoulder height
    lx, ly = fx + 15.0, gy - hgt * 0.80 + 8
    fl = 0.9 + 0.1 * np.sin(t * 60.0)
    for y in range(int(ly - 60), int(ly + 60)):
        for x in range(int(lx - 60), int(lx + 60)):
            d = np.sqrt((x + 0.5 - lx) ** 2 + ((y + 0.5 - ly) * 0.8) ** 2)
            k = np.exp(-d * d / 30.0) * 8.0 * fl + np.exp(-d / 14.0) * 0.45 * fl
            for c in range(3):
                e = (1.0, 0.62, 0.22)[c] * k
                img[y, x, c] += e
                emi[y, x, c] += e * 2.0
