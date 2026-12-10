"""Compose one HDR reference frame (base resolution) from the scene parts."""
import math
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
import scene as S
from scene import SC, W0, H0, VH, VG, VE

GIANT_BOX = (0.04, 1.17, 0.0, 1.0)    # v0, v1, u0, u1


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


T_PLANT = 3.30


FWD = np.array([-0.74, 0.0, 0.67]); FWD /= np.linalg.norm(FWD)
SIDE = np.array([-FWD[2], 0.0, FWD[0]]) * -1.0     # points screen-right, toward camera
UP = np.array([0.0, 1.0, 0.0])
ROOT_U = 0.600
HALF = 0.13


def proj(P):
    return np.array([ROOT_U + P[0], 1.104 - P[1] + 0.12 * P[2]])


def skeleton(t):
    """Capsules (ax, ay, bx, by, ra, rb, blend) for the walking giant (3D -> screen)."""
    p = smooth((t - 0.25) / 3.35)
    pr = smooth((t - 0.05) / 3.75)
    root = FWD * (2 * HALF * pr)
    A = SIDE * 0.065 + FWD * HALF
    B = -SIDE * 0.065 + FWD * (-HALF + 4 * HALF * smooth(p * 1.08 - 0.04))
    lift = 0.105 * math.sin(math.pi * p) ** 1.5
    B = B + UP * lift
    settle = 0.004 * math.sin(max(t - 3.4, 0) * 2.2) * math.exp(-max(t - 3.4, 0))
    hipy = 0.518 + 0.010 * math.sin(math.pi * p) - settle
    hip = root + UP * hipy
    caps = []

    def cap(a3, b3, ra, rb, k=0.035):
        a2 = proj(a3); b2 = proj(b3)
        caps.append([a2[0], a2[1], b2[0], b2[1], ra, rb, k])

    def knee(h, f, L1=0.272, L2=0.272):
        d = f - h
        dist = np.linalg.norm(d)
        dc = min(dist, L1 + L2 - 1e-4)
        a = (L1 * L1 - L2 * L2 + dc * dc) / (2 * dc)
        hh = math.sqrt(max(L1 * L1 - a * a, 0))
        dn = d / dist
        bend = FWD - dn * np.dot(FWD, dn)
        bend /= np.linalg.norm(bend) + 1e-9
        return h + dn * a + bend * hh

    hA = hip + SIDE * 0.068; hB = hip - SIDE * 0.068
    kA = knee(hA, A); kB = knee(hB, B)
    # far leg first
    cap(hB, kB, 0.070, 0.047); cap(kB, B, 0.047, 0.029)
    cap(B, B + FWD * 0.06, 0.028, 0.020, 0.02)
    cap(hA, kA, 0.072, 0.048); cap(kA, A, 0.048, 0.030)
    cap(A, A + FWD * 0.06, 0.029, 0.020, 0.02)
    pel = hip + UP * 0.03
    waist = hip + UP * 0.13 + FWD * 0.008
    chest = hip + UP * 0.235 + FWD * 0.018
    neck = hip + UP * 0.335 + FWD * 0.026
    cap(pel, waist, 0.090, 0.078, 0.05)
    cap(waist, chest, 0.078, 0.112, 0.05)
    cap(chest, neck - UP * 0.03, 0.112, 0.090, 0.05)
    sN = neck - UP * 0.045 + SIDE * 0.150
    sF = neck - UP * 0.045 - SIDE * 0.150
    cap(sN, sF, 0.062, 0.062, 0.05)
    head = neck + UP * 0.076 + FWD * 0.034
    cap(neck - UP * 0.01, head, 0.042, 0.042, 0.025)
    cap(head + UP * 0.018, head - UP * 0.016 + FWD * 0.018, 0.060, 0.046, 0.02)

    def arm(s3, out, swing, bend, L1=0.215, L2=0.195):
        d1 = -UP * math.cos(swing) + FWD * math.sin(swing)
        d1 = d1 * math.cos(out) + out_dir * 0 if False else d1
        d1 = d1 + out * 0.22
        d1 /= np.linalg.norm(d1)
        el = s3 + d1 * L1
        d2 = d1 * math.cos(bend) + FWD * math.sin(bend)
        d2 /= np.linalg.norm(d2)
        hand = el + d2 * L2
        cap(s3, el, 0.046, 0.036, 0.035)
        cap(el, hand, 0.034, 0.028, 0.03)
        cap(hand, hand + d2 * 0.06, 0.031, 0.022, 0.025)

    sw = (p - 0.5) * 0.55
    arm(sF, -SIDE, sw, 0.25 + max(sw, 0) * 0.5)
    arm(sN, SIDE, -sw, 0.25 + max(-sw, 0) * 0.5)
    hip2 = proj(hip)
    B2 = proj(B - UP * lift)
    return np.array(caps, dtype=np.float64), hip2, np.array([B2[0], proj(B)[1]]), lift


_pa = proj(SIDE * 0.065 + FWD * HALF); _pb0 = proj(-SIDE * 0.065 - FWD * HALF); _pb1 = proj(-SIDE * 0.065 + FWD * 3 * HALF)
FOOT_A, FOOT_B0, FOOT_B1 = _pa[0], _pb0[0], _pb1[0]
FOOT_AV, FOOT_B0V, FOOT_B1V = _pa[1], _pb0[1], _pb1[1]


def ripple_sources(t):
    src = [
        # u, v, t0, amplitude, speed
        [FOOT_A, FOOT_AV, -2.2, 1.0, 0.034],
        [FOOT_B0, FOOT_B0V, -4.4, 0.9, 0.034],
        [*proj(SIDE * 0.065 - FWD * 3 * HALF), -6.6, 0.8, 0.034],
        [*proj(-SIDE * 0.065 - FWD * 5 * HALF), -8.8, 0.7, 0.034],
        [FOOT_B0, FOOT_B0V, 0.55, 0.45, 0.030],
        [FOOT_B1, FOOT_B1V, T_PLANT, 1.3, 0.036],
        [FOOT_B1, FOOT_B1V, T_PLANT + 0.45, 0.7, 0.030],
        # boat: oar drips and gentle hull ring
        [0.352, 1.400, -0.6, 0.12, 0.020],
        [0.352, 1.400, 1.5, 0.12, 0.020],
        [0.352, 1.400, 3.6, 0.12, 0.020],
        [0.330, 1.402, -3.0, 0.15, 0.018],
    ]
    return np.array(src, dtype=np.float64)


class Frame:
    def __init__(self):
        self.st = S.Static()
        self.D = np.zeros((H0, W0))
        self.T = np.ones((H0, W0))
        self.R = np.zeros((H0, W0))
        self.HG = np.zeros((H0, W0))

    def render(self, t):
        st = self.st
        U, V = st.U, st.V
        su, sv = S.sun_pos(t)
        sunc = S.SUN
        # ---------------- sky
        sky = np.zeros((H0, W0, 3)); src = np.zeros((H0, W0))
        S.sky_kernel(sky, src, t, su, sv, S.SKY_TOP, S.SKY_MID, S.SKY_LOW, S.SKY_HOR, S.SUN, S.SUN_HOT)
        # haze colour (aerial perspective) = sky at the horizon row, per column
        hrow = int((VH - 0.012) * SC)
        haze = sky[hrow][None, :, :]
        dsun = np.sqrt((U - su) ** 2 + (V - sv) ** 2)
        glow = np.exp(-dsun / 0.16)[..., None]
        B = sky.copy()
        hillc = haze * 0.80 + np.array([0.36, 0.42, 0.55]) * 0.20
        B = B + (hillc - B) * (st.a_hill * 0.55)[..., None]
        farc = np.array([0.10, 0.16, 0.26]) * 0.62 + haze * 0.38
        farc = farc + glow * 0.45 * sunc * st.rim_far[..., None] + glow * 0.10 * sunc
        B = B + (farc - B) * st.a_far[..., None]
        sidec = np.array([0.04, 0.08, 0.14]) * 0.88 + haze * 0.12
        sidec = sidec + glow * 0.7 * sunc * st.rim_side[..., None]
        B = B + (sidec - B) * st.a_side[..., None]
        # ---------------- giant
        caps, hip, footB, lift = skeleton(t)
        v0, v1, u0, u1 = GIANT_BOX
        i0, i1 = int(v0 * SC), int(v1 * SC); j0, j1 = int(u0 * SC), int(u1 * SC)
        D = self.D; D[:] = 0
        puff_age = t - T_PLANT
        self.HG[:] = 0
        S.giant_density(D, self.HG, caps, t, hip[0], footB[0], footB[1] + lift * 0.0, lift,
                        FOOT_B1, puff_age, i0, i1, j0, j1)
        T = self.T; T[:] = 1
        S.light_march(T, D, su, sv, 26.0, st.dither, i0, i1, j0, j1)
        Db = gaussian_filter(D, 7)
        aG = 1 - np.exp(-3.5 * D ** 1.3)
        # sculpted relief shading: density as a height field, lit toward the sun
        Dh = gaussian_filter(self.HG * np.clip(D * 1.5, 0, 1), 2.4)
        gy, gx = np.gradient(Dh)
        k = 24.0
        nx, ny, nz = -gx * k, -gy * k, np.ones_like(Dh)
        nn = np.sqrt(nx * nx + ny * ny + nz * nz); nx /= nn; ny /= nn; nz /= nn
        lx, ly = (su - U), (sv - V)
        ll = np.sqrt(lx * lx + ly * ly) + 1e-6
        Lx, Ly, Lz = lx / ll * 0.55 - 0.35, ly / ll * 0.55 - 0.25, 0.45
        Ln = math.sqrt(1) if False else np.sqrt(Lx * Lx + Ly * Ly + Lz * Lz)
        diff = np.clip((nx * Lx + ny * Ly + nz * Lz) / Ln * 1.25 - 0.05, 0, 1.0)
        selfsh = 0.45 + 0.55 * T ** 0.22
        lit = diff * selfsh
        kk = np.clip((V - 0.2) / 0.9, 0, 1)[..., None]
        sh_top = np.array([0.50, 0.54, 0.78]); sh_low = np.array([0.30, 0.31, 0.52])
        kk2 = np.clip((V - 0.25) / 0.80, 0, 1)[..., None] ** 1.3
        shadow = (sh_top + (sh_low - sh_top) * kk2) * (1 - 0.18 * np.clip(Db, 0, 1))[..., None]
        near = np.exp(-dsun / 0.35)[..., None]
        litc = np.array([1.00, 0.80, 0.64]) * (1 - near) + np.array([1.05, 0.78, 0.48]) * near
        litc = litc * (0.85 + 0.55 * near)
        Lg = shadow + (litc - shadow) * lit[..., None]
        edge = np.clip(D * (1.2 - D) * 3.0, 0, 1)
        Lg = Lg + S.SUN_HOT * (edge * T * (0.25 + 1.4 * np.exp(-dsun / 0.25)))[..., None]
        glowtop = np.clip((0.55 - V) / 0.35, 0, 1) * (0.35 + 0.65 * lit)
        Lg = Lg + np.array([0.20, 0.08, 0.10]) * glowtop[..., None]
        Lg = Lg + S.SUN * (T * np.exp(-dsun / 0.08) * 0.5)[..., None]
        # giant composited over the back layers
        Cup = B * (1 - aG[..., None]) + Lg * aG[..., None]
        # ---------------- fog band at the far waterline
        fn = np.zeros((H0, W0))
        band = np.exp(-((V - 1.072) / 0.030) ** 2) + 0.35 * np.exp(-((V - 1.05) / 0.07) ** 2)
        rows = slice(int(0.85 * SC), int(1.22 * SC))
        Uu, Vv = U[rows], V[rows]
        fnoise = 0.5 + 0.5 * self._fbm_grid(Uu * 3.0 - t * 0.030, Vv * 26.0, 4.0 + t * 0.06)
        fn[rows] = fnoise
        fF = band * (0.25 + 0.95 * fn)
        aF = 1 - np.exp(-fF * 1.35)
        LF = sunc * (0.30 + 0.95 * np.exp(-dsun / 0.13) + 0.25 * np.exp(-dsun / 0.45))[..., None] \
            + haze * 0.55
        Cup = Cup * (1 - aF[..., None]) + LF * aF[..., None]
        # foreground pines (in front of everything above water)
        fgc = np.array([0.035, 0.075, 0.105]) + haze * 0.05
        fgc = fgc + np.exp(-dsun / 0.30)[..., None] * 0.85 * sunc * st.rim_fg[..., None]
        # ---------------- god rays
        occl = (1 - st.a_trees) * (1 - 0.92 * aG) * (1 - 0.5 * aF)
        Ssrc = src * occl
        R = self.R
        S.radial_blur(R, Ssrc, su, sv, st.dither, 56, 0.985)
        R = R * np.exp(-dsun / 0.9)
        self.Rmap = R
        fogA = 0.5 + 0.5 * self._fbm_grid(U * 2.5 - t * 0.02, V * 4.0, 9.0 + t * 0.05)
        fogA = np.clip(fogA, 0, 1) ** 1.5 * (0.55 + 0.9 * np.exp(-np.abs(VH - V) / 0.30))
        # sun transmittance through giant / trees / cloud bars -> beams and shadow beams
        Oc = np.clip(aG * 1.1 + st.a_trees + 0.35 * aF, 0, 1.5)
        Tr = np.empty_like(Oc)
        S.shadow_march(Tr, Oc, su, sv - 0.004, st.dither, 90, 0.07)
        pen = np.clip(dsun / 0.55, 0, 1)
        Tr = gaussian_filter(Tr, 1.2) * (1 - pen) + gaussian_filter(Tr, 7.0) * pen
        self.Tr = Tr
        Id = 0.55 * np.exp(-dsun / 0.28) + 0.22 * np.exp(-dsun / 0.9)
        beam = Tr * Id
        self.beam = beam
        self.fogA = fogA
        shafts = (beam * (0.30 + 1.30 * fogA) + 0.35 * np.clip(R - 0.08, 0, None) * fogA)[..., None] * sunc
        # ---------------- water
        shore = st.shore
        istart = int((VH - 0.002) * SC)
        OFF = np.zeros((H0, W0)); HL = np.zeros((H0, W0))
        S.water_offsets(OFF, HL, shore, ripple_sources(t), t, su, istart)
        wmask = st.water
        Iw, Jw = np.nonzero(wmask)
        vw = V[Iw, Jw]
        offw = OFF[Iw, Jw]
        vr_b = 2 * shore[Jw] - vw + offw
        vr_g = 2 * VG - vw + offw
        jj = Jw.astype(np.float64)

        def samp(img, vr):
            yy = vr * SC - 0.5
            if img.ndim == 2:
                return map_coordinates(img, [yy, jj], order=1, mode='nearest')
            return np.stack([map_coordinates(img[..., c], [yy, jj], order=1, mode='nearest')
                             for c in range(3)], -1)

        Bm = samp(B, vr_b)
        Lgm = samp(Lg, vr_g); aGm = samp(aG, vr_g)
        LFm = samp(LF, vr_b); aFm = samp(aF, vr_b)
        Rm = samp(R * fogA * 0.3, vr_b)
        refl = Bm * (1 - aGm[:, None]) + Lgm * aGm[:, None]
        refl = refl * (1 - aFm[:, None]) + LFm * aFm[:, None]
        refl = refl + Rm[:, None] * sunc * 1.1
        dvw = vw - VE
        fres = (0.70 - 0.30 * np.clip(dvw / 0.7, 0, 1))[:, None]
        deep = np.array([0.04, 0.09, 0.20])
        wcol = refl * fres * np.array([0.88, 0.96, 1.06]) + deep * (1 - fres)
        hlw = HL[Iw, Jw]
        wcol = wcol * (1 + 0.20 * hlw)[:, None]
        # low mist wisps lying on the water
        Z = 0.06 / np.maximum(dvw, 0.01)
        X = (U[Iw, Jw] - 0.5) * Z
        wn = 0.5 + 0.5 * self._fbm_pts(X * 1.6 + t * 0.025, Z * 3.2, 2.0 + t * 0.05)
        wd = np.clip((wn - 0.52) / 0.3, 0, 1) ** 1.3 * (0.12 + 0.9 * np.exp(-(vw - VH) / 0.14))
        aW = 1 - np.exp(-wd * 1.1)
        dsw = dsun[Iw, Jw]
        LW = (sunc * (0.30 + 1.2 * np.exp(-dsw / 0.25)))[...] if False else \
            sunc[None, :] * (0.20 + 0.8 * np.exp(-dsw / 0.25))[:, None] + (haze[0, Jw] * 0.25 + np.array([0.30, 0.36, 0.55]) * 0.25)
        LW = LW + (R[Iw, Jw] * 1.6)[:, None] * sunc
        wcol = wcol * (1 - aW[:, None]) + LW * aW[:, None]
        # shafts in the air above the water too
        wcol = wcol + (Tr[Iw, Jw] * (0.6 * np.exp(-dsw / 0.45)) * (0.25 + 0.9 * fogA[Iw, Jw]) * (0.4 + aW * 1.5))[:, None] * sunc
        out = Cup + shafts
        out[Iw, Jw] = wcol
        out = out + (fgc - out) * st.a_fg[..., None]
        self.aG = aG; self.wmask = wmask; self.hip = hip; self.footB = footB; self.lift = lift
        self.sun = (su, sv)
        return out

    # helpers: fbm over arrays via numba point loop
    def _fbm_grid(self, X, Y, z):
        out = np.empty(X.shape)
        _fbm_arr(out.ravel(), np.ascontiguousarray(X).ravel(), np.ascontiguousarray(Y).ravel(),
                 np.broadcast_to(np.asarray(z, dtype=np.float64), X.shape).ravel().copy(), 4)
        return out

    def _fbm_pts(self, X, Y, z):
        return self._fbm_grid(X, Y, z)


from numba import njit


@njit(cache=True, fastmath=True)
def _fbm_arr(out, X, Y, Z, octs):
    for k in range(X.shape[0]):
        out[k] = S.fbm(X[k], Y[k], Z[k], octs)


def tonemap(x):
    """Hue-preserving highlight roll-off, so glows stay gold instead of going white."""
    x = np.maximum(x, 0)
    Y = x @ np.array([0.30, 0.59, 0.11]) + 1e-6
    k = 0.62
    Yt = np.where(Y < k, Y, k + (1 - k) * (1 - np.exp(-(Y - k) / (1 - k))))
    y = x * (Yt / Y)[..., None]
    # only a little desaturation where a channel would clip
    m = y.max(-1, keepdims=True)
    over = np.clip(m - 1.0, 0, None)
    y = y / np.maximum(m, 1.0) + over * 0.35
    return np.clip(y, 0, 1)
