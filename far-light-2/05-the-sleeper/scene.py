"""Scene reference ("the painter's intent") for 05-the-sleeper.

Builds a smooth full-resolution colour image in linear RGB that the pointillist
renderer then re-paints with separate dabs of divided colour.
"""
import numpy as np
from numba import njit
from scipy import ndimage
from common import *

HORIZON = 720.0

# light (camera coords: X right, Y up, Z toward viewer)
SUN = np.array([-0.52, 0.62, 0.58], np.float32)
SUN /= np.linalg.norm(SUN)

SUNCOL = srgb8((255, 236, 196)) * 1.05
SKYCOL = srgb8((156, 156, 240))
BOUNCE = srgb8((250, 200, 140))


def shore_y(x):
    """mean waterline (image y) as a function of x."""
    x = np.asarray(x, np.float32)
    return 990 + 0.235 * (1080 - x) + 10 * np.sin(x / 70.0) + 6 * np.sin(x / 23.0 + 1.0)


# ---------------------------------------------------------------- head
HEAD_C = (700.0, 1165.0)
HEAD_A = 470.0
HEAD_TILT = -0.30
HEAD_ROLL = np.deg2rad(6.0)


def _gauss(x):
    return np.exp(-x * x)


def head_geometry(nu=1700, nv=1500):
    u = np.linspace(-1.03, 1.03, nu, dtype=np.float32)
    v = np.linspace(-0.92, 0.92, nv, dtype=np.float32)
    U, V = np.meshgrid(u, v)
    vhalf = 0.74 * (1 - 0.33 * smoothstep(-0.10, -1.05, U)) + 0.05 * smoothstep(0.2, 0.9, U)
    vn = V / vhalf
    r2 = U * U + vn * vn
    inside = r2 < 1.0
    r2c = np.minimum(r2, 1.0)
    rho = np.sqrt(r2c)
    Dz = 0.80
    zf = Dz * (1 - rho ** 2.5) ** 0.40
    zb = -Dz * 0.98 * np.sqrt(1 - r2c)
    av = np.abs(V)
    front = smoothstep(0.98, 0.55, rho)  # features fade toward the sides
    d = np.zeros_like(U)
    # brow ridge
    d += 0.055 * _gauss((U - 0.17) / 0.055) * smoothstep(0.52, 0.30, av)
    # forehead swell
    d += 0.04 * _gauss((U - 0.32) / 0.14) * smoothstep(0.6, 0.2, av)
    # eye sockets
    d -= 0.13 * _gauss((U - 0.035) / 0.11) * _gauss((av - 0.27) / 0.17)
    # closed eyelids (convex), seam groove curving down
    el = ((U - 0.02) / 0.08) ** 2 + ((av - 0.27) / 0.155) ** 2
    d += 0.085 * np.clip(1 - el / 1.6, 0, 1) ** 2
    seam_u = -0.035 + 0.034 * ((av - 0.27) / 0.15) ** 2
    d -= 0.026 * _gauss((U - seam_u) / 0.012) * smoothstep(0.18, 0.11, np.abs(av - 0.27))
    # upper lid fold
    d -= 0.012 * _gauss((U - 0.085 - 0.02 * ((av - 0.27) / 0.13) ** 2) / 0.014) * smoothstep(0.17, 0.08, np.abs(av - 0.27))
    # nose
    t = smoothstep(0.13, -0.33, U)
    width = 0.045 + 0.05 * t
    ridge = (0.03 + 0.115 * t ** 1.3) * _gauss(V / width) * smoothstep(-0.43, -0.34, U) * smoothstep(0.18, 0.08, U)
    d += ridge
    d += 0.05 * _gauss((U + 0.33) / 0.05) * _gauss(V / 0.07)
    d += 0.05 * _gauss((U + 0.355) / 0.04) * _gauss((av - 0.085) / 0.045)
    d -= 0.02 * _gauss((U + 0.385) / 0.018) * _gauss((av - 0.055) / 0.03)  # nostrils
    # philtrum
    d -= 0.01 * _gauss((U + 0.45) / 0.04) * _gauss(V / 0.02)
    # lips
    bow = 0.012 * np.cos(V / 0.06 * np.pi * 0.5).clip(-1, 1)
    d += 0.055 * _gauss((U + 0.515 + bow * 0) / 0.035) * smoothstep(0.24, 0.12, av)
    d += 0.060 * _gauss((U + 0.615) / 0.040) * smoothstep(0.22, 0.10, av)
    mouth_u = -0.565 + 0.012 * _gauss(V / 0.05) - 0.02 * (av / 0.2) ** 2
    d -= 0.03 * _gauss((U - mouth_u) / 0.009) * smoothstep(0.235, 0.19, av)
    d -= 0.02 * _gauss((U + 0.57) / 0.02) * _gauss((av - 0.235) / 0.02)
    # chin
    d += 0.055 * _gauss((U + 0.84) / 0.10) * _gauss(V / 0.17)
    d -= 0.015 * _gauss((U + 0.70) / 0.025) * _gauss(V / 0.12)
    # cheekbones and cheeks
    d += 0.04 * _gauss((U + 0.10) / 0.12) * _gauss((av - 0.43) / 0.12)
    d += 0.03 * _gauss((U + 0.40) / 0.15) * _gauss((av - 0.36) / 0.12)
    d -= 0.015 * _gauss((U + 0.47) / 0.06) * _gauss((av - 0.27) / 0.05)  # nasolabial
    # temples hollow
    d -= 0.02 * _gauss((U - 0.22) / 0.08) * _gauss((av - 0.60) / 0.07)
    # hair: stylised classical locks above hairline
    hair_u = 0.50 - 0.40 * (av / 0.74) ** 2.5
    hairm = smoothstep(hair_u - 0.03, hair_u + 0.09, U)
    ang = np.arctan2(V, U - 0.05)
    rr = np.sqrt((U - 0.05) ** 2 + V ** 2)
    wav = ang * 9 + 2.2 * np.sin(rr * 7.0 + ang * 2)
    locks = 0.5 + 0.5 * np.cos(wav * 2)
    locks = locks ** 0.7
    curls = 0.5 + 0.5 * np.sin(rr * 30 - ang * 4)
    hair = (0.012 + 0.03 * locks + 0.012 * curls * locks) * hairm
    d += hair
    zf = zf + d * front
    # the hair continues round the back as a cap
    zb = zb - (0.03 + 0.028 * locks + 0.01 * curls * locks) * smoothstep(-0.35, 0.05, U)
    hair_back = smoothstep(-0.35, 0.10, U).astype(np.float32)
    return U, V, zf, zb, inside, hairm * front + hair_back * 0, hair_back


@njit(cache=True)
def _sample(g, fu, fv):
    nv, nu = g.shape
    if fu < 0 or fv < 0 or fu >= nu - 1 or fv >= nv - 1:
        return 0.0
    i = int(fu); j = int(fv)
    a = fu - i; b = fv - j
    return (g[j, i] * (1 - a) * (1 - b) + g[j, i + 1] * a * (1 - b)
            + g[j + 1, i] * (1 - a) * b + g[j + 1, i + 1] * a * b)


@njit(cache=True)
def _inside(zf, zb, u, v, z, u0, du, v0, dv):
    fu = (u - u0) / du
    fv = (v - v0) / dv
    f = _sample(zf, fu, fv)
    if f <= -0.5:
        return False
    b = _sample(zb, fu, fv)
    return z < f and z > b and f > b


@njit(cache=True)
def raycast_head(zf, zb, u0, du, v0, dv, A, cx, cy, ca, sa, cr, sr, x0, x1, y0, y1,
                 depth, uvz, hit):
    for y in range(y0, y1):
        for x in range(x0, x1):
            Xc = x - cx
            Yc = cy - y
            X = Xc * cr + Yc * sr
            Y2 = -Xc * sr + Yc * cr
            d = 1.1 * A
            prev = d
            found = False
            while d > -1.1 * A:
                Y = Y2 * ca + d * sa
                Z = -Y2 * sa + d * ca
                if _inside(zf, zb, X / A, Y / A, Z / A, u0, du, v0, dv):
                    found = True
                    break
                prev = d
                d -= 1.0
            if not found:
                continue
            lo = d; hi = prev
            for it in range(12):
                m = 0.5 * (lo + hi)
                Y = Y2 * ca + m * sa
                Z = -Y2 * sa + m * ca
                if _inside(zf, zb, X / A, Y / A, Z / A, u0, du, v0, dv):
                    lo = m
                else:
                    hi = m
            Y = Y2 * ca + lo * sa
            Z = -Y2 * sa + lo * ca
            depth[y, x] = lo
            uvz[y, x, 0] = X / A
            uvz[y, x, 1] = Y / A
            uvz[y, x, 2] = Z / A
            hit[y, x] = True


@njit(cache=True)
def shadow_head(zf, zb, u0, du, v0, dv, A, uvz, hit, lu, lv, lz, step, maxd):
    h, w = hit.shape
    out = np.ones((h, w), np.float32)
    for y in range(h):
        for x in range(w):
            if not hit[y, x]:
                continue
            u = uvz[y, x, 0]; v = uvz[y, x, 1]; z = uvz[y, x, 2]
            s = 3.0 / A
            while s < maxd:
                if _inside(zf, zb, u + lu * s, v + lv * s, z + lz * s, u0, du, v0, dv):
                    out[y, x] = 0.0
                    break
                s += step
    return out


def render_head():
    U, V, zf, zb, inside, hairm, hairb = head_geometry()
    u0, du = float(U[0, 0]), float(U[0, 1] - U[0, 0])
    v0, dv = float(V[0, 0]), float(V[1, 0] - V[0, 0])
    zf = np.where(inside, zf, -1.0).astype(np.float32)
    zb = np.where(inside, zb, 0.0).astype(np.float32)
    A = HEAD_A
    ca, sa = np.cos(HEAD_TILT), np.sin(HEAD_TILT)
    cr, sr = np.cos(HEAD_ROLL), np.sin(HEAD_ROLL)
    depth = np.zeros((H, W), np.float32)
    uvz = np.zeros((H, W, 3), np.float32)
    hit = np.zeros((H, W), np.bool_)
    cx, cy = HEAD_C
    x0, x1 = int(max(0, cx - 1.1 * A)), int(min(W, cx + 1.1 * A))
    y0, y1 = int(max(0, cy - 1.0 * A)), int(min(H, cy + 1.0 * A))
    raycast_head(zf, zb, u0, du, v0, dv, A, cx, cy, ca, sa, cr, sr, x0, x1, y0, y1, depth, uvz, hit)
    # normals from the depth map (camera space)
    dzdx = np.gradient(depth, axis=1)
    dzdy = -np.gradient(depth, axis=0)
    N = np.stack([-dzdx, -dzdy, np.ones_like(depth)], -1)
    N /= np.linalg.norm(N, axis=-1, keepdims=True)
    # silhouette: depth gradient explodes -> use a mild blur of normals inside the mask
    for k in range(3):
        N[..., k] = np.where(hit, ndimage.gaussian_filter(np.where(hit, N[..., k], 0), 1.2) /
                             np.maximum(ndimage.gaussian_filter(hit.astype(np.float32), 1.2), 1e-3), 0)
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
    # sun in object space
    L = SUN
    Lx = L[0] * cr + L[1] * sr
    Ly2 = -L[0] * sr + L[1] * cr
    Ly = Ly2 * ca + L[2] * sa
    Lz = -Ly2 * sa + L[2] * ca
    sh = shadow_head(zf, zb, u0, du, v0, dv, A, uvz, hit, float(Lx), float(Ly), float(Lz), 1.5 / A, 1.6)
    sh = ndimage.gaussian_filter(sh, 5.0)
    # hair mask in uv
    U_, V_ = uvz[..., 0], uvz[..., 1]
    av = np.abs(V_)
    hair_u = 0.50 - 0.40 * (av / 0.74) ** 2.5
    front = uvz[..., 2] > 0.25
    hairm = np.where(front, smoothstep(hair_u - 0.01, hair_u + 0.04, U_), smoothstep(-0.35, 0.05, U_))
    return hit, depth, N, uvz, sh, hairm * hit


def sand_line(x):
    """image y above which the head is visible (sand drifts cover below)."""
    x = np.asarray(x, np.float32)
    base = 1372 + 14 * np.sin(x / 80.0) + 5 * np.sin(x / 31.0 + 2)
    # the dune climbs over the crown at the right
    mound = 420 * smoothstep(820, 1080, x) ** 1.3
    # sand heaped against the cheek in the middle
    mid = 60 * np.exp(-((x - 610) / 130.0) ** 2)
    # chin end resting on flat wet sand
    chin = -30 * smoothstep(460, 260, x)
    return base - mound - mid - chin


# ================================================================ static scene
CHILD = (128.0, 1236.0)      # feet position
CHILD_H = 48.0
CHILD_S = 1.22
HAND = (CHILD[0] - 11 * CHILD_S, CHILD[1] - 54 * CHILD_S)


def sdf_capsule(X, Y, ax, ay, bx, by, r):
    px, py = X - ax, Y - ay
    bx_, by_ = bx - ax, by - ay
    h = np.clip((px * bx_ + py * by_) / (bx_ * bx_ + by_ * by_), 0, 1)
    return np.hypot(px - bx_ * h, py - by_ * h) - r


def cov(d, aa=0.7):
    return np.clip(0.5 - d / aa, 0, 1)


def sky_color(X, Y):
    ty = np.clip(Y / HORIZON, 0, 1)
    top = srgb8((128, 176, 226))
    mid = srgb8((166, 204, 236))
    low = srgb8((226, 222, 226))
    hz = srgb8((240, 214, 200))
    c = mix(top, mid, smoothstep(0.0, 0.55, ty))
    c = mix(c, low, smoothstep(0.45, 0.92, ty))
    c = mix(c, hz, smoothstep(0.88, 1.0, ty))
    # large soft variation (air, heat)
    n = fbm(X.shape, 260, 11, 3)
    c = c * (1 + 0.05 * n[..., None])
    # warm glow toward the upper left (sun side)
    g = np.exp(-(((X + 200) / 700) ** 2 + ((Y + 150) / 500) ** 2))
    c = mix(c, srgb8((250, 236, 200)), 0.35 * g)
    # low cumulus banks on the horizon
    cl = fbm(X.shape, 70, 21, 4)
    yb = HORIZON - 8
    band = smoothstep(yb - 150, yb - 25, Y) * smoothstep(yb + 4, yb - 6, Y)
    ramp = (0.55 * smoothstep(380, 1080, X) + 0.45 * smoothstep(380, 0, X)) + 0.15
    dens = np.clip((cl * 1.4 + band * 1.25 * ramp - 0.95) * 3.0, 0, 1)
    top_lit = smoothstep(HORIZON - 30, HORIZON - 120, Y + 25 * cl)
    ccol = mix(srgb8((214, 206, 222)), srgb8((255, 248, 232)), top_lit)
    c = mix(c, ccol, dens * band)
    # a summer cumulus, high on the right, lit from the upper left
    r = rng(23)
    blobs = [(905, 250, 150), (760, 300, 115), (1040, 190, 140), (650, 345, 80), (840, 175, 105),
             (990, 330, 120), (560, 372, 52), (720, 220, 70), (1090, 330, 110)]
    dens2 = np.zeros_like(X)
    litc = np.zeros_like(X)
    en = fbm(X.shape, 38, 24, 4)
    for bx, by, br in blobs:
        dd = np.hypot(X - bx, (Y - by) * 1.15) / br
        f = smoothstep(1.05, 0.80, dd + 0.16 * en)
        nxx = (X - bx) / br
        nyy = (Y - by) / br
        l = np.clip(0.55 - 0.6 * nxx - 0.75 * nyy, 0, 1)
        litc = np.where(f > dens2, l, litc) * 0 + np.maximum(litc * (dens2 >= f), l * (f > dens2)) + litc * (f <= dens2) * 0
        dens2 = np.maximum(dens2, f)
    base = smoothstep(395, 330, Y + 20 * en)  # flat-ish base
    dens2 *= base
    litc = np.clip(litc * smoothstep(400, 200, Y) + 0.15 * en, 0, 1)
    ccol2 = mix(srgb8((196, 192, 226)), srgb8((255, 250, 236)), smoothstep(0.15, 0.75, litc))
    ccol2 = mix(ccol2, srgb8((250, 226, 214)), 0.35 * smoothstep(0.8, 0.4, litc) * smoothstep(0.1, 0.4, litc))
    c = mix(c, ccol2, dens2)
    # high thin streaks
    st = fbm(X.shape, 120, 31, 3)
    streak = np.clip(np.sin(Y / 23.0 + 3 * st) * 0.5 + 0.5, 0, 1) ** 6 * smoothstep(0.1, 0.5, ty) * smoothstep(0.85, 0.5, ty)
    streak *= np.clip(fbm(X.shape, 300, 41, 2) * 2.0 + 0.2, 0, 1)
    c = mix(c, srgb8((246, 240, 236)), 0.22 * streak)
    return c


def sea_color(X, Y, t, fb):
    """sea for region rows. t in [0,1) loop phase. fb: dict of cached noise."""
    sy = shore_y(X[0])[None, :]
    s = np.clip((Y - HORIZON) / (sy - HORIZON), 0, 1)
    c = mix(srgb8((52, 78, 150)), srgb8((54, 106, 170)), smoothstep(0.0, 0.25, s))
    c = mix(c, srgb8((64, 146, 178)), smoothstep(0.2, 0.65, s))
    c = mix(c, srgb8((96, 182, 178)), smoothstep(0.6, 0.9, s))
    c = mix(c, srgb8((170, 214, 200)), smoothstep(0.88, 1.0, s))
    # perspective wave rows, slowly travelling toward shore (one cycle per loop)
    zz = 2600.0 / np.maximum(Y - HORIZON + 14.0, 1.0)
    ph = 2 * np.pi * t
    rows = np.sin(zz * 1.3 + fb['n1'] * 3.0 + ph) * 0.5 + np.sin(zz * 2.9 + fb['n2'] * 4.0 - ph * 2) * 0.3
    c = c * (1 + 0.10 * rows[..., None])
    # paler sky reflections in the troughs, far away more
    refl = smoothstep(0.35, 1.0, rows) * smoothstep(0.6, 0.0, s)
    c = mix(c, srgb8((170, 196, 228)), 0.25 * refl)
    # incoming swells near the shore: two lines a half-loop apart, each walking in once per loop
    for k in range(2):
        f = (t + 0.5 * k) % 1.0
        pos = 0.70 + 0.27 * f
        amp = np.sin(np.pi * f) ** 1.5
        d = (s - pos - 0.015 * fb['n1']) / 0.012
        foam = np.exp(-d * d) * amp * np.clip(0.6 + fb['n3'] * 1.5, 0, 1)
        trough = np.exp(-((s - pos + 0.03) / 0.02) ** 2) * amp
        c = c * (1 - 0.12 * trough[..., None])
        c = mix(c, srgb8((250, 250, 244)), 0.9 * np.clip(foam, 0, 1))
    return c


def swash(X, Y, t, fb):
    """thin sheet of water washing in and out over the wet sand."""
    sy = shore_y(X[0])[None, :]
    sc = 1.0 + (Y - 1000) * 0.001
    ph = 2 * np.pi * (t - X / 1080.0 * 0.5)
    e = sy + sc * (16 + 21 * np.sin(ph))
    sheet = (Y >= sy - 2) & (Y < e)
    col = mix(srgb8((150, 204, 206)), srgb8((206, 222, 240)), smoothstep(sy, e, Y))
    edge = np.exp(-((Y - e + 1.5) / (1.8 * sc)) ** 2) * np.clip(0.5 + 1.5 * fb['n3'], 0.2, 1)
    lace = np.exp(-((Y - e + 6 * sc + 3 * fb['n2']) / 1.5) ** 2) * (fb['n4'] > 0.1)
    return sheet, col, np.clip(edge + 0.7 * lace, 0, 1), e


def dune_height(X, Y):
    """an abstract 'height' used only for light & shade on the sand."""
    h = np.zeros_like(X)
    h += 30 * fbm(X.shape, 300, 51, 3)
    h += 6 * fbm(X.shape, 90, 52, 3)
    # foreground dune swelling up toward the bottom right
    h += 260 * smoothstep(1430, 1950, Y + 0.35 * X)
    # mound piled over the crown
    h += 200 * np.exp(-(((X - 1060) / 220) ** 2 + ((Y - 1195) / 210) ** 2))
    h += 90 * np.exp(-(((X - 560) / 200) ** 2 + ((Y - 1385) / 70) ** 2))
    return h


def foreground_crest(x):
    x = np.asarray(x, np.float32)
    return 1700 - 0.30 * x + 30 * np.sin(x / 140.0 + 0.5) + 10 * np.sin(x / 47.0)


def sea_noise():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    sh = (H, W)
    n1 = fbm(sh, 90, 101, 3)
    n2 = fbm(sh, 40, 102, 3)
    n3 = fbm(sh, 18, 103, 3)
    n4 = fbm(sh, 6, 104, 2)
    return dict(n1=n1, n2=n2, n3=n3, n4=n4)


def child_layer(X, Y):
    """the child in her white smock, seen from behind, flying the kite. returns colour, alpha."""
    cx, cy = CHILD
    X = cx + (X - cx) / CHILD_S
    Y = cy + (Y - cy) / CHILD_S
    skin = srgb8((222, 160, 116))
    white_l = srgb8((255, 252, 242))
    white_s = srgb8((170, 180, 230))
    hair = srgb8((150, 100, 58))
    col = np.zeros(X.shape + (3,), np.float32)
    al = np.zeros(X.shape, np.float32)

    def put(c, a):
        nonlocal col, al
        col = col * (1 - a[..., None]) + c * a[..., None]
        al = al + (1 - al) * a

    legs = np.minimum(sdf_capsule(X, Y, cx - 2.6, cy - 14, cx - 3.2, cy - 1, 1.5),
                      sdf_capsule(X, Y, cx + 2.6, cy - 14, cx + 3.4, cy - 1, 1.5))
    put(mix(skin * 0.7, skin, smoothstep(cx + 2, cx - 3, X)), cov(legs))
    yt, yb = cy - 37, cy - 12
    frac = np.clip((Y - yt) / (yb - yt), 0, 1)
    halfw = 4.2 + 6.0 * frac ** 0.9
    hem = yb + 1.2 * np.sin((X - cx) / 2.2)
    smock = np.maximum(np.abs(X - cx - 0.5) - halfw, np.maximum(yt - Y, Y - hem))
    lit_side = smoothstep(cx + 4, cx - 6, X)
    folds = 0.5 + 0.5 * np.cos((X - cx) / (halfw + 0.1) * 5.5)
    scol = mix(white_s, white_l, np.clip(0.25 + 0.75 * lit_side - 0.15 * folds * (1 - lit_side), 0, 1))
    put(scol, cov(smock))
    hx, hy = cx - 11, cy - 54
    arm_up = sdf_capsule(X, Y, cx - 3.5, cy - 35, hx, hy, 1.5)
    put(mix(skin, skin * 1.08, 0.5), cov(arm_up))
    sx, sy = cx - 3.5 + 0.3 * (hx - cx + 3.5), cy - 35 + 0.3 * (hy - cy + 35)
    put(white_l, cov(sdf_capsule(X, Y, cx - 3.5, cy - 35, sx, sy, 2.4)))
    arm_dn = sdf_capsule(X, Y, cx + 5.5, cy - 34, cx + 8, cy - 21, 1.5)
    put(skin * 0.75, cov(arm_dn))
    put(white_s * 1.05, cov(sdf_capsule(X, Y, cx + 5.5, cy - 34, cx + 6.5, cy - 29, 2.3)))
    neck = sdf_capsule(X, Y, cx, cy - 37, cx, cy - 40, 1.8)
    put(skin * 0.9, cov(neck))
    hd_ = np.hypot((X - cx + 0.3) / 1.0, (Y - (cy - 43)) / 1.08) - 5.0
    put(mix(hair * 0.75, hair * 1.3, smoothstep(cx + 3, cx - 4, X) * smoothstep(cy - 38, cy - 47, Y)), cov(hd_))
    ribbon = sdf_capsule(X, Y, cx - 4.5, cy - 44.5, cx + 4.5, cy - 45.5, 0.8)
    put(srgb8((220, 50, 50)), cov(ribbon) * (hd_ < 0.6))
    return col, al


def build_static():
    t0 = __import__('time').time()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    X, Y = xx, yy
    ref = np.zeros((H, W, 3), np.float32)
    flow = np.zeros((H, W), np.float32)
    tier = np.zeros((H, W), np.float32)

    # ---- sky
    sky = Y < HORIZON + 1
    ref[:] = sky_color(X, Y)
    flow[:] = 0.08 * fbm(X.shape, 200, 61, 2)

    # ---- sea (static base; animated part is redone per frame)
    sy = shore_y(X[0])[None, :]
    dune_top = (sand_line(X[0]) - 6)[None, :]
    sy = np.where(X[0][None, :] > 880, np.minimum(sy, np.maximum(dune_top, HORIZON + 200)), sy)
    sea = (Y >= HORIZON) & (Y < sy)
    flow = np.where(sea, 0.0 + 0.04 * fbm(X.shape, 150, 62, 2), flow)
    fb = sea_noise()
    ref = np.where(sea[..., None], sea_color(X, Y, 0.0, fb), ref)

    # ---- sand
    hd = dune_height(X, Y)
    hs_ = ndimage.gaussian_filter(hd, 10)
    gx = np.gradient(hs_, axis=1)
    gy = np.gradient(hs_, axis=0)
    lit = 0.97 + 0.9 * (gx * 0.40 + gy * 0.55)
    lit += 0.035 * fbm(X.shape, 60, 71, 3)
    # wind ripples
    rip = np.sin((Y + 0.25 * X + 14 * fbm(X.shape, 120, 72, 2)) / np.maximum(2.6 + 0.010 * (Y - HORIZON), 1.0))
    near = smoothstep(1330, 1900, Y)
    lit += 0.045 * rip * near
    crest = foreground_crest(X[0])[None, :]
    crest_d = Y - crest
    # trough in the lee of the foreground dune crest
    lit -= 0.10 * smoothstep(-90, -6, crest_d) * (crest_d < 0) * smoothstep(-130, -60, crest_d + 0 * X)
    lit = np.clip(lit, 0.45, 1.2)
    sand_lit = srgb8((250, 232, 194))
    sand_shade = srgb8((206, 188, 206))
    sand = mix(sand_shade, sand_lit, smoothstep(0.62, 1.0, lit)) * (0.9 + 0.1 * lit)[..., None]
    hv = fbm(X.shape, 150, 75, 3)
    sand = mix(sand, sand * srgb8((255, 222, 214)) * 1.12, np.clip(hv * 2.2, 0, 1) * 0.8)
    sand = mix(sand, sand * srgb8((236, 246, 255)) * 1.05, np.clip(-hv * 2.2, 0, 1) * 0.7)
    far = smoothstep(1330, 1030, Y)
    sand = mix(sand, srgb8((238, 224, 204)), 0.35 * far)
    wet_w = 26 + 0.07 * (Y - 900)
    wet = smoothstep(sy + wet_w + 10, sy + wet_w - 4, Y) * (Y >= sy)
    sand = mix(sand, srgb8((196, 204, 222)), 0.6 * wet)
    sand = mix(sand, srgb8((255, 238, 196)), 0.45 * smoothstep(0, 5, crest_d) * smoothstep(24, 6, crest_d))
    beach = ~sky & ~sea
    ref = np.where(beach[..., None], sand, ref)
    sflow = np.arctan2(gy, gx) + np.pi / 2
    flow = np.where(beach, 0.6 * np.arctan2(np.sin(sflow), np.abs(np.cos(sflow)) + 0.6) * 0.5, flow)

    # ---- head
    hit, depth, N, uvz, shd, hairm = render_head()
    sl = sand_line(X[0])[None, :] + 3 * fbm(X.shape, 25, 81, 2)
    headm = hit & (Y < sl)
    U_, V_ = uvz[..., 0], uvz[..., 1]
    stone = srgb8((222, 216, 206))
    tex = fbm(X.shape, 60, 91, 4)
    # texture in uv space would be nicer; uv-locked enough since the head is static
    stone = stone * (1 + 0.07 * tex[..., None])
    lich = np.clip(fbm(X.shape, 35, 92, 4) * 3 - 0.9, 0, 1)
    stone = mix(stone, srgb8((190, 192, 168)), 0.35 * lich)
    stone = mix(stone, srgb8((180, 168, 156)), 0.3 * hairm)
    # weathering streaks running "down" the original statue (along -v)
    streaks = np.clip(np.sin(U_ * 160 + 4 * fbm(X.shape, 50, 93, 2)) * 0.5 + 0.5, 0, 1) ** 8
    stone = stone * (1 - 0.03 * streaks[..., None])
    # cracks
    cr_n = fbm(X.shape, 90, 94, 4)
    crack = np.exp(-(cr_n / 0.010) ** 2) * (fbm(X.shape, 260, 95, 2) > 0.32)
    stone = stone * (1 - 0.45 * crack[..., None])
    ndl = np.clip((N * SUN).sum(-1), 0, 1) ** 1.25 * shd
    ao_d = ndimage.gaussian_filter(np.where(hit, depth, depth.min()), 10) - depth
    ao = np.clip(1 - np.clip(ao_d, 0, None) / 22, 0.35, 1)
    sky_amt = 0.5 + 0.5 * N[..., 1]
    bounce_amt = np.clip(-N[..., 1], 0, 1) * 0.8 + 0.15
    light = (SUNCOL * ndl[..., None] * 1.0 + SKYCOL * (0.56 * sky_amt * ao)[..., None]
             + srgb8((236, 170, 160)) * (0.16 * bounce_amt * ao)[..., None])
    hcol = stone * light
    # contact with the sand: cool occlusion just above the sand line
    contact = smoothstep(-22, 0, Y - sl)
    hcol = mix(hcol, hcol * srgb8((150, 140, 200)) * 1.6, 0.6 * contact)
    ref = np.where(headm[..., None], hcol, ref)
    hflow = np.arctan2(-N[..., 1], N[..., 0]) + np.pi / 2
    flow = np.where(headm, hflow, flow)
    # face features get finer dabs
    feat = np.exp(-(((U_ + 0.25) / 0.55) ** 2 + (V_ / 0.42) ** 2))
    tier = np.where(headm, 0.55 * feat, tier)
    # sand drift edge: thin lit lip of sand over the stone
    lip = headm.astype(np.float32)
    lipm = (~headm) & hit & (Y < sl + 10)
    ref = np.where(lipm[..., None], mix(ref, srgb8((255, 236, 186)), 0.5), ref)
    # head's cast shadow on the dune (falls right & away)
    shx, shy = 42, -18
    hs = np.zeros((H, W), np.float32)
    hs[max(0, -shy):, :W - shx] = hit[:H - max(0, -shy), shx:] if shy <= 0 else 0
    hs = ndimage.shift(headm.astype(np.float32), (shy, shx), order=1)
    hs = ndimage.gaussian_filter(hs, 4) * (~headm) * beach
    ref = mix(ref, ref * srgb8((150, 150, 215)) * 1.5, 0.75 * hs)

    # ---- child: only her shadow is on the canvas layer; she is painted as a sprite
    cx, cy = CHILD
    sub = (slice(int(cy - 70), int(cy + 40)), slice(int(cx - 40), int(cx + 40)))
    Xs, Ys = X[sub], Y[sub]
    col = ref[sub].copy()
    shadow = cov(sdf_capsule(Xs, Ys, cx + 2, cy, cx + 24, cy - 9, 2.6), 2.0)
    col = mix(col, col * srgb8((140, 140, 210)) * 1.5, 0.8 * shadow)
    ref[sub] = col
    tier[int(cy - 75):int(cy + 30), int(cx - 35):int(cx + 40)] = 1.0

    print('static scene %.1fs' % (__import__('time').time() - t0))
    return dict(ref=ref.astype(np.float32), flow=flow.astype(np.float32), tier=tier.astype(np.float32),
                sea=sea, sky=sky, beach=beach, headm=headm, hd=hd)
