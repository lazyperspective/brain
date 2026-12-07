"""04 - The Yard. Two-ink risograph (ultramarine + fluorescent orange).

Static geometry tones come from scene.py's bake. Each frame adds the moving
parts as ink densities (tugs, weld flashes, stardust glints, nav lights,
planet bands), then screens both separations through fixed stochastic grain
maps (locked to the page), misregisters the orange drum and multiplies the
translucent inks onto paper.
"""
import os, sys, time
import numpy as np
from numba import njit, prange
from PIL import Image
from scipy import ndimage as ndi

from lib import fbm2, fbm2_grid, noise3, hash1, polygon, disc, stroke
import scene as S

W, H = S.W1, S.H1
T = 2.0
NF = 60
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')

PAPER = np.array([0.952, 0.937, 0.900])
BLUE = np.array([0.165, 0.285, 0.735])
ORANGE = np.array([1.000, 0.440, 0.170])


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def proj_arr(P):
    d = P - S.CAM[None]
    z = d @ S.FWD; x = d @ S.RIGHT; y = d @ S.UP
    return W / 2 + S.FOCAL * x / z, H / 2 - S.FOCAL * y / z, z


def grain_screen(seed, shape, s1=0.55, s2=1.4):
    """Stochastic clustered threshold map in [0,1], locked to the page."""
    rng = np.random.RandomState(seed)
    n = rng.rand(*shape).astype(np.float32)
    b = ndi.gaussian_filter(n, s1, mode='wrap') - ndi.gaussian_filter(n, s2, mode='wrap')
    r = b.ravel().argsort().argsort().astype(np.float32) / (b.size - 1)
    return r.reshape(shape)


class Static:
    pass


# ------------------------------------------------------------------ planet --
PLANET_DIR = np.array([-0.136, 0.501, 0.855])
PLANET_DIR /= np.linalg.norm(PLANET_DIR)
PLANET_DIST = 200000.0
PLANET_R = 26500.0
POLE = np.array([-0.32, 1.0, -0.38]); POLE /= np.linalg.norm(POLE)


def build_static():
    st = Static()
    t0 = time.time()
    g = np.load(os.path.join(WORK, 'bake.npz'))
    st.hit = g['hit']; st.B = g['B']; st.O = g['O']; st.dep = g['dep']; st.mat = g['mat']
    # posterise the structure a little: riso separations are drawn as a few flat tones
    def post(x, n):
        q = np.floor(x * n) / n
        f = x * n - np.floor(x * n)
        return q + smoothstep(0.42, 0.58, f) / n
    st.B = (0.35 * st.B + 0.65 * post(st.B, 5)).astype(np.float32)
    st.O = (0.35 * st.O + 0.65 * post(st.O, 4)).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    st.yy, st.xx = yy, xx
    # view rays
    ux = (xx + 0.5 - W / 2) / S.FOCAL; uy = -(yy + 0.5 - H / 2) / S.FOCAL
    D = S.FWD[None, None] + ux[..., None] * S.RIGHT[None, None] + uy[..., None] * S.UP[None, None]
    D /= np.linalg.norm(D, axis=-1, keepdims=True)
    st.D = D.astype(np.float32)

    # ---------------- space: deep ultramarine with slow tonal drift
    f1 = fbm2_grid(H, W, 0.0018, 0.0018, 3.3, 1.1, 5)
    st.space_B = np.clip(0.97 + 0.05 * f1, 0, 1).astype(np.float32)
    # stardust clouds: orange, concentrated low and in a diagonal drift
    c1 = fbm2_grid(H, W, 0.0026, 0.0026, 7.7, 2.2, 6)
    c2 = fbm2_grid(H, W, 0.009, 0.009, 1.9, 5.5, 4)
    band = np.exp(-(((yy - 1560) + 0.55 * (xx - 540)) / 300.0) ** 2) * 1.0 \
        + np.exp(-(((yy - 900) - 0.9 * (xx - 900)) / 190.0) ** 2) * 0.75 \
        + np.exp(-(((yy - 160) + 0.3 * (xx - 760)) / 150.0) ** 2) * 0.5 \
        + smoothstep(1550, 1920, yy) * 0.5
    cloud = np.clip((c1 + 0.25) * 1.6 * band + 0.35 * c2 * band, 0, 1)
    st.cloud = cloud.astype(np.float32)
    # dense speckle (static grain of the dust itself)
    rng = np.random.RandomState(4)
    sp = rng.rand(H, W).astype(np.float32)
    sp2 = ndi.gaussian_filter(sp, 0.8); sp2 = (sp2 - sp2.mean()) / sp2.std()
    c = np.clip(cloud * 1.4, 0, 1)
    sp3 = ndi.gaussian_filter(rng.rand(H, W).astype(np.float32), 1.1); sp3 = (sp3 - sp3.mean()) / sp3.std()
    specks = np.clip((sp2 - (2.6 - 2.9 * c)) * 2.5, 0, 1)
    clumps = np.clip((sp3 - (2.4 - 2.6 * c)) * 2.0, 0, 1)
    glit = np.maximum(np.maximum(specks, clumps), c * 0.28)
    st.dust_O = np.clip(glit, 0, 1).astype(np.float32)
    st.space_B = (st.space_B * (1 - 0.3 * c - 0.15 * np.maximum(specks, clumps))).astype(np.float32)
    # stars (paper knock-outs)
    stars = np.zeros((H, W), np.float32)
    for k in range(900):
        x = rng.uniform(0, W); y = rng.uniform(0, H)
        r = 0.55 + rng.rand() ** 6 * 1.6
        disc(stars, x, y, r, 1.0)
    st.stars = stars

    # ---------------- planet geometry (analytic sphere far away)
    C = PLANET_DIR * PLANET_DIST
    b = D @ C
    disc_ = b * b - (C @ C - PLANET_R ** 2)
    hitp = disc_ > 0
    tp = np.where(hitp, b - np.sqrt(np.maximum(disc_, 0)), np.inf)
    P = D * tp[..., None]
    N = (P - C) / PLANET_R
    st.p_hit = hitp
    st.p_N = np.where(hitp[..., None], N, 0).astype(np.float32)
    # soft AA edge for the limb
    dist_ang = np.arccos(np.clip(D @ PLANET_DIR, -1, 1))
    ang_r = np.arcsin(PLANET_R / PLANET_DIST)
    st.p_cov = np.clip((ang_r - dist_ang) * S.FOCAL + 0.5, 0, 1).astype(np.float32)
    lat = np.arcsin(np.clip(st.p_N @ POLE, -1, 1))
    e1 = np.cross(POLE, np.array([0, 0, 1.0])); e1 /= np.linalg.norm(e1); e2 = np.cross(POLE, e1)
    lon = np.arctan2(st.p_N @ e2, st.p_N @ e1)
    st.p_lat = lat.astype(np.float32); st.p_lon = lon.astype(np.float32)
    # rings: plane through C with normal POLE
    dn = D @ POLE
    tr = (C @ POLE) / np.where(np.abs(dn) < 1e-6, 1e-6, dn)
    Pr = D * tr[..., None]
    rr = np.linalg.norm(Pr - C, axis=-1) / PLANET_R
    ring_t = tr
    ringv = smoothstep(1.45, 1.5, rr) * (1 - smoothstep(2.35, 2.42, rr))
    rb = 0.6 + 0.25 * np.sin(rr * 23.0) + 0.15 * np.sin(rr * 57.0 + 1)
    gap = 1 - 0.85 * np.exp(-((rr - 1.93) / 0.025) ** 2)
    ringv = ringv * gap * np.clip(rb, 0.15, 1)
    # occlusion by planet: ring behind sphere hidden
    behind = hitp & (ring_t > tp)
    ringv = np.where(behind | (tr < 0), 0, ringv)
    # ring shadow on planet: points on the sphere whose sun ray crosses the ring
    Ps = P - C
    ts = -(Ps @ POLE) / (S.SUN @ POLE)
    Q = Ps + ts[..., None] * S.SUN[None, None]
    rq = np.linalg.norm(Q, axis=-1) / PLANET_R
    rshadow = (ts > 0) & (rq > 1.45) & (rq < 2.4) & hitp
    st.ring = ringv.astype(np.float32)
    st.p_rshadow = rshadow.astype(np.float32)
    # thin-ring sun lighting: rings are lit from above
    st.ring_lit = float(max(0.0, S.SUN @ POLE))
    st.band_n = fbm2_grid(H, W, 0.004, 0.004, 1.1, 9.9, 3)

    # grain screens (riso drum + master)
    st.scr_b = grain_screen(101, (2 * H, 2 * W))
    st.scr_o = grain_screen(202, (2 * H, 2 * W))
    Y2, X2 = np.mgrid[0:2 * H, 0:2 * W].astype(np.float32)
    st.Y2 = (Y2 + 0.5) / 2 - 0.5; st.X2 = (X2 + 0.5) / 2 - 0.5
    st.mott_b = fbm2_grid(H, W, 0.006, 0.0025, 4.4, 2.2, 4)
    st.mott_o = fbm2_grid(H, W, 0.005, 0.003, 8.8, 6.6, 4)
    st.voids = (rng.rand(2 * H, 2 * W) < 0.0005).astype(np.float32)
    st.mott_b2 = np.repeat(np.repeat(st.mott_b, 2, 0), 2, 1)
    st.mott_o2 = np.repeat(np.repeat(st.mott_o, 2, 0), 2, 1)
    st.voids = ndi.maximum_filter(st.voids, 2)
    st.paper_n = fbm2_grid(H, W, 0.7, 0.7, 0.2, 0.4, 2)
    print('static %.1fs' % (time.time() - t0))
    setup_dynamic(st)
    return st


# --------------------------------------------------------- moving things ----
def bezier(P0, P1, P2, P3, s):
    s = s[:, None]
    return (1 - s) ** 3 * P0 + 3 * (1 - s) ** 2 * s * P1 + 3 * (1 - s) * s * s * P2 + s ** 3 * P3


def setup_dynamic(st):
    rng = np.random.RandomState(8)
    # tug lanes in ship-local coordinates (from a depot outside the cage to the hull)
    lanes = []
    specs = [
        ([900, -200, -500], [600, -50, -500], [380, 150, -280], [250, 260, -160], 5),
        ([-950, 300, -300], [-700, 400, -380], [-420, 560, -260], [-200, 640, -170], 4),
        ([700, 900, -700], [520, 760, -560], [330, 430, -380], [215, 380, -150], 4),
        ([-800, -700, -600], [-560, -560, -520], [-330, -420, -330], [-245, -380, -160], 4),
        ([1100, 400, 200], [800, 420, -100], [500, 20, -350], [290, -100, -190], 5),
    ]
    for a, b, c, d, n in specs:
        Pw = [S.from_ship(np.array(p, float)) for p in (a, b, c, d)]
        lanes.append((Pw, n))
    st.lanes = lanes
    # weld points: sample bright-ish hull/rib pixels in the skeleton area
    cand = np.nonzero((st.hit > 0.99) & ((st.mat == 2) | (st.mat == 1)) & (st.B > 0.55) & (st.yy < 1250) & (st.yy > 250))
    pick = rng.choice(len(cand[0]), size=min(16, len(cand[0])), replace=False)
    st.welds = [(cand[1][k] + 0.5, cand[0][k] + 0.5, int(rng.choice([1, 1, 2, 3])), rng.rand(), rng.uniform(0.6, 1.2))
                for k in pick]
    # navigation lights on the dock rings
    navs = []
    for k in range(7):
        yk = -900 + 300 * k
        for j in range(10):
            a = j * 2 * np.pi / 10 + 0.3 * k
            p = S.from_ship([np.sin(a) * 452, yk, np.cos(a) * 452])
            sx, sy, z = S.project(p)
            if 0 <= sx < W and 0 <= sy < H:
                iy, ix = int(sy), int(sx)
                if st.dep[iy, ix] + 30 >= z or st.hit[iy, ix] < 0.5:
                    navs.append((sx, sy, (j + k) % 2))
    st.navs = navs
    # stardust glints (particles with 2 s lives), two parallax layers
    n = 6000
    ys = rng.uniform(0, H, n); xs = rng.uniform(0, W, n)
    keep = st.cloud[ys.astype(int), xs.astype(int)] > rng.rand(n) * 0.8
    st.glints = np.stack([xs[keep], ys[keep], rng.rand(keep.sum()), rng.uniform(0.6, 1.6, keep.sum()),
                          (rng.rand(keep.sum()) < 0.5).astype(float)], -1)


def draw_tug(Bf, Of, Wk, sx, sy, scale, ang, alpha, depth, st):
    """small orange tug with a blue hull plate slung beneath."""
    if alpha <= 0.01:
        return
    c, s = np.cos(ang), np.sin(ang)

    def tr(pts):
        pts = np.asarray(pts, float) * scale
        return sx + pts[:, 0] * c - pts[:, 1] * s, sy + pts[:, 0] * s + pts[:, 1] * c

    pad = int(scale * 36) + 4
    x0, y0 = int(sx) - pad, int(sy) - pad
    x1, y1 = x0 + 2 * pad, y0 + 2 * pad
    if x1 < 0 or y1 < 0 or x0 >= W or y0 >= H:
        return
    xa, ya = max(0, x0), max(0, y0)
    xb, yb = min(W, x1), min(H, y1)
    sl = (slice(ya, yb), slice(xa, xb))
    # occlusion against the baked structure
    vis = ~((st.hit[sl] > 0.5) & (st.dep[sl] < depth))
    plate = np.zeros((yb - ya, xb - xa), np.float32)
    vx, vy = tr([(-7, 3.5), (6, 3.0), (7, 7.0), (-6, 7.5)])
    polygon(plate, vx - xa, vy - ya)
    body = np.zeros_like(plate)
    vx, vy = tr([(-6, -0.5), (-2, -3.0), (5, -2.2), (8.5, 0.0), (5, 1.8), (-5, 1.8)])
    polygon(body, vx - xa, vy - ya)
    shade = np.zeros_like(plate)
    vx, vy = tr([(-6, 0.6), (5, 0.6), (8.5, 0.0), (5, 1.8), (-5, 1.8)])
    polygon(shade, vx - xa, vy - ya)
    eng = np.zeros_like(plate)
    vx, vy = tr([(-7.5, -1.4), (-6, -1.6), (-6, 1.2), (-7.5, 1.0)])
    polygon(eng, vx - xa, vy - ya)
    a = alpha * vis
    pa = plate * a
    Bf[sl] = Bf[sl] * (1 - pa) + 0.62 * pa
    Of[sl] = Of[sl] * (1 - pa) + 0.12 * pa
    # top edge of plate catches the sun
    ba = body * a
    st.occ[sl] = np.maximum(st.occ[sl], np.maximum(pa, ba))
    Bf[sl] = Bf[sl] * (1 - ba) + 0.06 * ba
    Of[sl] = Of[sl] * (1 - ba) + 1.0 * ba
    sa = shade * a
    Bf[sl] = Bf[sl] * (1 - sa) + 0.75 * sa
    ea = eng * a
    Wk[sl] = np.maximum(Wk[sl], ea)
    # exhaust: thin fading orange streak trailing behind
    tr_ = np.zeros_like(plate)
    L = 26.0
    vx, vy = tr([(-7.5, -0.6), (-7.5 - L, -0.15), (-7.5 - L, 0.15), (-7.5, 0.6)])
    polygon(tr_, vx - xa, vy - ya)
    ly, lx = np.mgrid[ya:yb, xa:xb].astype(np.float32)
    along = ((lx - sx) * c + (ly - sy) * s) / scale
    fade = np.clip((along + 7.5 + L) / L, 0, 1) ** 1.5
    ta = tr_ * fade * alpha * vis
    Of[sl] = np.maximum(Of[sl], ta)
    Bf[sl] = Bf[sl] * (1 - ta * 0.8)


def render(st, tt):
    w = 2 * np.pi / T
    Bf = st.space_B.copy()
    st.occ = np.zeros((H, W), np.float32)
    Of = st.dust_O.copy()
    Wk = np.zeros((H, W), np.float32)        # paper-white knockouts (both inks off)
    # stars
    Wk = np.maximum(Wk, st.stars * (1 - st.cloud * 0.5))

    # ---------------- planet with creeping bands (cross-faded drift)
    N = st.p_N
    ndl = np.clip(N @ S.SUN, -1, 1)
    lit = smoothstep(-0.12, 0.6, ndl)
    lat = st.p_lat; lon = st.p_lon

    def bands(shift):
        lo = lon + shift
        warp = 0.06 * np.sin(lo * 3 + lat * 14) + 0.04 * np.sin(lo * 7 - lat * 9 + 1)
        L = lat + warp
        b = 0.5 + 0.22 * np.sin(L * 23) + 0.16 * np.sin(L * 51 + 1.2) + 0.1 * np.sin(L * 9 + 0.4)
        b += 0.10 * np.sin(lo * 11 + L * 40) * np.exp(-((L - 0.25) / 0.08) ** 2)
        return b

    u = tt / T
    drift = 0.05
    bnd = (1 - u) * bands(-drift * u) + u * bands(-drift * (u - 1))
    limb = np.clip(N @ (-S.FWD), 0, 1)
    pB = 0.30 + 0.25 * bnd + 0.62 * (1 - lit) + 0.10 * (1 - limb) ** 2
    pB = pB + 0.25 * st.p_rshadow * lit
    pO = 0.32 * (1 - lit) * smoothstep(0.2, 0.9, limb) + 0.55 * np.exp(-((ndl - 0.02) / 0.07) ** 2) * 0.35
    pc = st.p_cov
    Bf = Bf * (1 - pc) + np.clip(pB, 0, 1) * pc
    Of = Of * (1 - pc) + np.clip(pO, 0, 1) * pc
    Wk = Wk * (1 - pc)
    # rings
    rg = st.ring
    Bf = Bf * (1 - rg * 0.8) + 0.42 * rg * 0.8
    Of = Of * (1 - rg * 0.8) + 0.30 * rg * 0.8 * st.ring_lit
    Wk = Wk * (1 - rg)

    # ---------------- baked structure
    hm = st.hit
    Bf = Bf * (1 - hm) + st.B * hm
    Of = Of * (1 - hm) + st.O * hm
    Wk = Wk * (1 - hm)

    # ---------------- nav lights blink (period-matched)
    for (x, y, ph) in st.navs:
        on = 0.5 + 0.5 * np.sin(w * tt * 2 + ph * np.pi)
        if on > 0.4:
            c = np.zeros((9, 9), np.float32)
            disc(c, 4.5 + x - int(x), 4.5 + y - int(y), 1.3 * on, 1.0)
            sl = (slice(int(y) - 4, int(y) + 5), slice(int(x) - 4, int(x) + 5))
            if c.shape == Bf[sl].shape:
                Of[sl] = np.maximum(Of[sl], c)
                Bf[sl] *= 1 - c

    # ---------------- weld flashes
    rng = np.random.RandomState(3)
    for (x, y, k, ph, sz) in st.welds:
        p = np.sin(np.pi * ((k * tt / T + ph) % 1.0)) ** 10
        flick = 0.75 + 0.25 * np.sin(w * tt * 9 + ph * 20)
        inten = p * flick
        R = 22 * sz
        x0, y0 = int(x - R), int(y - R)
        sl = (slice(max(0, y0), y0 + 2 * int(R) + 1), slice(max(0, x0), x0 + 2 * int(R) + 1))
        ly, lx = np.mgrid[sl[0], sl[1]].astype(np.float32)
        r = np.sqrt((lx - x) ** 2 + (ly - y) ** 2)
        glow = np.exp(-(r / (7 * sz * (0.6 + inten))) ** 2) * inten
        Of[sl] = np.maximum(Of[sl], np.clip(glow * 1.6, 0, 1))
        Bf[sl] *= 1 - np.clip(glow * 1.3, 0, 1)
        core = np.clip((2.2 * sz * inten - r) + 0.5, 0, 1)
        Wk[sl] = np.maximum(Wk[sl], core)
        # four-point flare at the peak of the flash
        fl_len = 18 * sz * inten
        ddx = np.abs(lx - x); ddy = np.abs(ly - y)
        flare = np.clip(1.0 - np.minimum(ddx, ddy) / (0.6 + 0.4 * inten), 0, 1) * np.clip(1 - np.maximum(ddx, ddy) / max(fl_len, 1e-3), 0, 1)
        flare *= inten > 0.25
        Of[sl] = np.maximum(Of[sl], flare)
        Bf[sl] *= 1 - flare
        # sparks: short ballistic streaks, all born at the flash peak
        for j in range(7):
            a0 = rng.uniform(0, 2 * np.pi); v = rng.uniform(10, 26) * sz
            u0 = ((k * tt / T + ph) % 1.0)
            life = (u0 - 0.5) * 2.2
            if 0 < life < 1:
                ex = x + np.cos(a0) * v * life; ey = y + np.sin(a0) * v * life + 10 * life * life
                c = np.zeros((7, 7), np.float32)
                disc(c, 3.5 + ex - int(ex), 3.5 + ey - int(ey), 1.0 * (1 - life) + 0.4, 1.0)
                sl2 = (slice(int(ey) - 3, int(ey) + 4), slice(int(ex) - 3, int(ex) + 4))
                if Of[sl2].shape == c.shape:
                    Of[sl2] = np.maximum(Of[sl2], c)
                    Bf[sl2] *= 1 - c

    # ---------------- tugs streaming along lanes (exactly periodic over 2 s)
    for Pw, n in st.lanes:
        for kk in range(n):
            sfrac = (kk + tt / T) / n
            s_arr = np.array([sfrac, min(1.0, sfrac + 0.01)])
            pts = bezier(*Pw, s_arr)
            sx, sy, z = proj_arr(pts)
            ang = np.arctan2(sy[1] - sy[0], sx[1] - sx[0])
            if np.cos(ang) < 0:
                ang += np.pi
            ang = np.clip(((ang + np.pi / 2) % np.pi) - np.pi / 2, -0.5, 0.5)
            alpha = smoothstep(0.0, 0.12, sfrac) * (1 - smoothstep(0.86, 1.0, sfrac))
            scale = 1.5 * 2500.0 / z[0]
            draw_tug(Bf, Of, Wk, sx[0], sy[0], scale, ang, alpha, z[0], st)

    # ---------------- stardust glints: each lives exactly 2 s, drifting with parallax
    for (x, y, ph, sz, layer) in st.glints:
        uu = (tt / T + ph) % 1.0
        a = np.sin(np.pi * uu) ** 2
        v = 14.0 if layer else 5.0
        ex = x + v * (uu - 0.5) * 1.0
        ey = y - v * 0.4 * (uu - 0.5)
        r = sz * (0.5 + 0.7 * a)
        c = np.zeros((9, 9), np.float32)
        disc(c, 4.5 + ex - int(ex), 4.5 + ey - int(ey), r, a)
        sl = (slice(int(ey) - 4, int(ey) + 5), slice(int(ex) - 4, int(ex) + 5))
        if Of[sl].shape == c.shape:
            hmask = 1 - st.hit[sl]
            Of[sl] = np.maximum(Of[sl], c * hmask)
            if sz > 1.25:
                Wk[sl] = np.maximum(Wk[sl], np.clip(c * 2 - 1.2, 0, 1) * hmask)

    # ---------------- the figure on the girder tip, looking up
    draw_figure(st, tt, Bf, Of, Wk)
    st.Df = np.clip(st.dust_O, 0, 1) * (1 - st.hit) * (1 - st.p_cov) * (1 - Wk) * (1 - np.clip(st.occ, 0, 1))
    return np.clip(Bf, 0, 1), np.clip(Of, 0, 1), np.clip(Wk, 0, 1)


def draw_figure(st, tt, Bf, Of, Wk):
    u, v1, v2, L = S.girder_frame()
    foot = S.GIR_A + u * (L - 0.9) + v2 * (S.GIR_HW + 0.12)
    fx, fy, fz = S.project(foot)
    s = S.FOCAL / fz                       # px per metre
    w = 2 * np.pi / T
    sway = 0.010 * np.sin(w * tt)
    # suit seen from behind-left, head tilted back looking up at the ship
    body = [(-0.17, 0.0), (-0.07, 0.0), (-0.05, 0.62), (0.03, 0.62), (0.07, 0.0), (0.18, 0.0),
            (0.16, 0.08), (0.14, 0.78), (0.19, 0.95), (0.21, 1.30), (0.15, 1.44), (0.06, 1.50),
            (-0.10, 1.50), (-0.22, 1.42), (-0.24, 1.10), (-0.17, 0.82), (-0.18, 0.08)]
    pts = np.array(body, float)
    pts[:, 0] += sway * pts[:, 1]
    vx = fx + pts[:, 0] * s; vy = fy - pts[:, 1] * s
    x0, y0 = int(fx - 1.0 * s), int(fy - 2.2 * s)
    x1, y1 = int(fx + 1.0 * s), int(fy + 0.3 * s)
    hh, ww = y1 - y0, x1 - x0
    cov = np.zeros((hh, ww), np.float32)
    polygon(cov, vx - x0, vy - y0)
    hx = fx + (0.01 + sway * 1.66) * s + 0.03 * s; hy = fy - 1.66 * s
    disc(cov, hx - x0, hy - y0, 0.165 * s, 1.0)
    bp = np.array([(-0.20, 0.86), (-0.34, 0.90), (-0.36, 1.40), (-0.20, 1.46)])
    polygon(cov, fx + (bp[:, 0] + sway * bp[:, 1]) * s - x0, fy - bp[:, 1] * s - y0)
    # arm hanging, slight bend
    arm = np.array([(0.15, 1.36), (0.25, 1.05), (0.24, 0.78), (0.18, 0.78), (0.18, 1.05), (0.09, 1.30)])
    polygon(cov, fx + (arm[:, 0] + sway * arm[:, 1]) * s - x0, fy - arm[:, 1] * s - y0)
    # rim light from the right/below: shift the silhouette and subtract
    shifted = ndi.shift(cov, (-0.05 * s, -0.07 * s), order=1)
    rim = np.clip(cov - shifted, 0, 1)
    sl = (slice(y0, y1), slice(x0, x1))
    Bf[sl] = Bf[sl] * (1 - cov) + 1.0 * cov
    Of[sl] = Of[sl] * (1 - cov) + 0.75 * cov
    Bf[sl] = Bf[sl] * (1 - rim * 0.95)
    Of[sl] = np.maximum(Of[sl], rim)
    Wk[sl] = Wk[sl] * (1 - cov)
    st.occ[sl] = np.maximum(st.occ[sl], cov)
    # visor catching the planet light
    vis = np.zeros((hh, ww), np.float32)
    disc(vis, hx + 0.08 * s - x0, hy - 0.04 * s - y0, 0.06 * s, 1.0)
    Wk[sl] = np.maximum(Wk[sl], vis)


# ------------------------------------------------------------- riso print --
def up2(a):
    return np.repeat(np.repeat(a, 2, 0), 2, 1)


def riso(st, Bf, Of, Wk):
    """Screen both separations at 2x through page-locked grain, then downsample."""
    yy, xx = st.yy, st.xx
    Bf = Bf * (1 - Wk); Of = Of * (1 - Wk)
    # orange drum misregistered (sub-pixel offset that varies across the page)
    dx = 1.6 + 0.8 * (yy / H); dy = -1.2 + 0.6 * (xx / W)
    Om = ndi.map_coordinates(Of, [yy - dy, xx - dx], order=1, mode='nearest')
    # dust specks: the blue plate was knocked out under them (trapped to the orange drum)
    Dm = ndi.map_coordinates(st.Df, [yy - dy, xx - dx], order=1, mode='nearest')
    Bf = Bf * (1 - 0.9 * smoothstep(0.3, 0.8, Dm))
    Y2, X2 = st.Y2, st.X2
    B2 = ndi.map_coordinates(Bf, [Y2, X2], order=1, mode='nearest')
    O2 = ndi.map_coordinates(Om, [Y2, X2], order=1, mode='nearest')

    def screen(d, scr, mott, amp=0.55):
        # grain strongest in mid-tones; solids stay solid, paper stays clean
        d = np.clip(d * (0.97 + 0.06 * mott), 0, 1)
        g = 4.0 * d * (1.0 - d)
        c = d + amp * (scr - 0.5) * g
        return smoothstep(0.38, 0.62, c) * 0.6 + np.clip(c, 0, 1) * 0.4
    cb = screen(B2, st.scr_b, st.mott_b2) * (1 - st.voids)
    co = screen(O2, st.scr_o, st.mott_o2) * (1 - np.roll(st.voids, 777, 1))
    cb = cb.reshape(H, 2, W, 2).mean(axis=(1, 3)); co = co.reshape(H, 2, W, 2).mean(axis=(1, 3))
    db = 0.92 + 0.08 * st.mott_b + 0.012 * np.sin(yy * 0.045 + 2 * st.mott_o)
    do = 0.94 + 0.06 * st.mott_o
    paper = PAPER[None, None] * (1 + 0.02 * st.paper_n[..., None])
    col = paper * (1 - (cb * db)[..., None] * (1 - BLUE[None, None])) \
                * (1 - (co * do)[..., None] * (1 - ORANGE[None, None]))
    return (np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)


def frame(st, i):
    tt = i * T / NF
    Bf, Of, Wk = render(st, tt)
    return riso(st, Bf, Of, Wk)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'still'
    st = build_static()
    if mode == 'still':
        i = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        t0 = time.time()
        img = frame(st, i)
        print('frame %.1fs' % (time.time() - t0))
        Image.fromarray(img).save(os.path.join(WORK, 'still_%02d.png' % i))
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        for i in range(a, b):
            t0 = time.time()
            Image.fromarray(frame(st, i)).save(os.path.join(WORK, 'f_%03d.png' % i))
            print('frame', i, '%.1fs' % (time.time() - t0), flush=True)
