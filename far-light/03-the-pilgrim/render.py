"""03 - The Pilgrim. Three-ink screen print (black, vermilion, sand orange) on warm paper.

All layers are built as ink-coverage separations at 2x resolution, then
roughened, misregistered, downsampled and overprinted onto procedural paper.
"""
import os, sys, time
import numpy as np
from numba import njit, prange
from PIL import Image
from scipy import ndimage as ndi

from lib import (noise3, fbm2, fbm3, hash1, hash2i, fbm2_grid, stroke, polygon, disc, downsample,
                 polygon_sd)
import statue as S

SC = 2
W, H = S.W1 * SC, S.H1 * SC
FOC = S.FOCAL * SC
T = 2.0
NF = 60
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')

# ink colours (sRGB 0-1)
PAPER = np.array([0.925, 0.872, 0.770])
ORANGE = np.array([0.905, 0.560, 0.285])
RED = np.array([0.880, 0.200, 0.115])
BLACK = np.array([0.075, 0.105, 0.105])


def proj(p):
    sx, sy, z = S.project(p, SC)
    return sx, sy, z


# ------------------------------------------------------------------------
# generic line / dot screens
# ------------------------------------------------------------------------
def lines(phase, spacing_px, width_frac):
    """AA coverage of engraved lines.  phase in line units, width as fraction."""
    dd = np.abs(phase - np.round(phase)) * spacing_px
    return np.clip(width_frac * spacing_px * 0.5 - dd + 0.5, 0.0, 1.0)


@njit(cache=True, fastmath=True, parallel=True)
def stipple_kernel(dark, out, cell, seed, rmin, rmax):
    h, w = dark.shape
    for j in prange(h):
        for i in range(w):
            ci = i // cell; cj = j // cell
            acc = 0.0
            for oj in range(-1, 2):
                for oi in range(-1, 2):
                    gi = ci + oi; gj = cj + oj
                    px = (gi + 0.15 + 0.7 * hash2i(gi, gj, seed)) * cell
                    py = (gj + 0.15 + 0.7 * hash2i(gi, gj, seed + 1)) * cell
                    xi = int(px); yj = int(py)
                    if xi < 0 or yj < 0 or xi >= w or yj >= h:
                        continue
                    D = dark[yj, xi]
                    thr = hash2i(gi, gj, seed + 2)
                    if thr > D * 3.0:
                        continue
                    if D >= 0.5:
                        continue
                    r = cell * np.sqrt(D / 3.1416) * (0.8 + 0.4 * hash2i(gi, gj, seed + 3)) * rmax + rmin
                    d = np.sqrt((i + 0.5 - px) ** 2 + (j + 0.5 - py) ** 2)
                    c = r - d + 0.5
                    if c > acc:
                        acc = c
            # inverse stipple (light dots in black) for dark tones
            D0 = dark[j, i]
            if D0 >= 0.5:
                lacc = 0.0
                for oj in range(-1, 2):
                    for oi in range(-1, 2):
                        gi = ci + oi; gj = cj + oj
                        px = (gi + 0.15 + 0.7 * hash2i(gi, gj, seed + 7)) * cell
                        py = (gj + 0.15 + 0.7 * hash2i(gi, gj, seed + 8)) * cell
                        xi = int(px); yj = int(py)
                        if xi < 0 or yj < 0 or xi >= w or yj >= h:
                            continue
                        D = dark[yj, xi]
                        r = cell * np.sqrt((1.0 - D) / 3.1416) * (0.7 + 0.6 * hash2i(gi, gj, seed + 9)) * rmax + rmin * 0.5
                        d = np.sqrt((i + 0.5 - px) ** 2 + (j + 0.5 - py) ** 2)
                        c = r - d + 0.5
                        if c > lacc:
                            lacc = c
                acc = 1.0 - min(1.0, lacc)
            out[j, i] = min(1.0, acc)


def stipple(dark, cell=5, seed=11, rmin=1.0, rmax=2.6):
    out = np.zeros(dark.shape, np.float32)
    stipple_kernel(dark.astype(np.float32), out, cell, seed, rmin, rmax)
    return out


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------------
# static scene pieces
# ------------------------------------------------------------------------
class Static:
    pass


def island_sdf(X, Z):
    """Delta sand banks in world XZ (negative inside)."""
    isl = [  # cx, cz, rx, rz, angle
        (-62, -40, 30, 7, 0.10), (-30, -46, 9, 3.0, 0.0), (58, -36, 34, 7, -0.08), (24, -48, 8, 2.5, 0.2),
        (-24, -64, 6.0, 1.8, 0.05), (4, -66, 8.5, 2.0, -0.05),
        (-25, -98, 4.0, 1.3, 0.1), (-7, -94, 4.8, 1.4, -0.1),
        (-13.6, -124, 2.6, 0.8, 0.15), (-25.8, -126, 1.6, 0.6, -0.2),
    ]
    d = np.full(X.shape, 1e9, np.float32)
    for cx, cz, rx, rz, a in isl:
        c, s = np.cos(a), np.sin(a)
        x = X - cx; z = Z - cz
        xr = c * x + s * z; zr = -s * x + c * z
        e = np.sqrt((xr / rx) ** 2 + (zr / rz) ** 2) - 1.0
        d = np.minimum(d, e * min(rx, rz))
    return d, isl


def build_static():
    st = Static()
    t0 = time.time()
    g = np.load(os.path.join(WORK, 'gbuf.npz'))
    st.mat = g['mat']; st.depth = g['t']; st.P = g['p']; st.N = g['n']; st.ao = g['ao']
    st.fl = g['fl']; st.rim = g['rim']
    st.hz = S.horizon_y(SC)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    st.yy, st.xx = yy, xx
    smask = st.mat > 0

    # ---------------- statue hatch phases (static, locked to the form)
    N = st.N
    nxv = N @ S.RIGHT.astype(np.float32)
    nyv = N @ S.UP.astype(np.float32)
    P = st.P
    warp = np.zeros((H, W), np.float32)
    idx = np.nonzero(smask)
    pv = P[idx]
    st.idx = idx
    # vectorised noise via numba grid helper on the object coordinates
    warp_v = _noise_pts(pv[:, 0] * 0.25, pv[:, 1] * 0.018, pv[:, 2] * 0.25) * 30.0 + \
        _noise_pts(pv[:, 0] * 0.08, pv[:, 1] * 0.04, pv[:, 2] * 0.08) * 20.0
    warp[idx] = warp_v
    asn = np.arcsin(np.clip(nxv, -0.999, 0.999))
    sv = 10.0
    st.ph_v = (xx + (asn - nxv) * 70.0 + warp) / sv
    st.sv = sv
    # cross contours: world height on walls, depth lines on up-facing surfaces
    sh = 12.0
    pxu = S.FOCAL * SC / np.maximum(st.depth, 1.0)              # px per world unit
    st.pxu = pxu
    wy = P[..., 1]
    wz = P[..., 2]
    warp2 = np.zeros((H, W), np.float32)
    warp2[idx] = _noise_pts(pv[:, 0] * 0.15, pv[:, 1] * 0.15, pv[:, 2] * 0.15) * 1.2
    st.ph_h = (wy + warp2) * pxu / sh
    st.ph_z = (wz + warp2) * pxu / sh
    st.wup = smoothstep(0.45, 0.75, N[..., 1])
    st.sh = sh
    st.ph_d = (xx * 0.8 - yy * 0.6) / 9.0
    # per-pixel line-weight jitter (engraver's swell)
    st.jit = (1.0 + 0.35 * fbm2_grid(H, W, 0.02, 0.004, 3.1, 7.7, 3)).astype(np.float32)

    # outlines from depth / material / normal discontinuities
    dep = np.where(smask, st.depth, 1e4).astype(np.float32)
    ld = np.log(dep)
    e = np.zeros((H, W), bool)
    for ax in (0, 1):
        dd = np.abs(np.diff(ld, axis=ax))
        m = dd > 0.012
        if ax == 0:
            e[1:] |= m; e[:-1] |= m
        else:
            e[:, 1:] |= m; e[:, :-1] |= m
    nd = np.zeros((H, W), np.float32)
    for ax in (0, 1):
        dn = 1.0 - (N * np.roll(N, 1, axis=ax)).sum(-1)
        nd = np.maximum(nd, dn)
    e |= (nd > 0.75) & smask & (np.abs(np.diff(ld, axis=0, prepend=ld[:1])) > 0.004)
    mt = st.mat.astype(np.int16)
    e |= ((mt != np.roll(mt, 1, 0)) | (mt != np.roll(mt, 1, 1))) & ((mt == 3) | (np.roll(mt, 1, 0) == 3) | (np.roll(mt, 1, 1) == 3))
    st.edge = ndi.gaussian_filter(ndi.binary_dilation(e).astype(np.float32), 0.8) * 1.6
    st.smask = smask.astype(np.float32)

    # ---------------- sky
    hz = st.hz
    el = (hz - yy) / FOC              # elevation angle approx
    cloud = fbm2_grid(H, W, 0.0009, 0.0042, 1.3, 2.9, 5)
    dsky = 0.42 + 0.50 * smoothstep(0.0, 0.45, el) + 0.10 * cloud
    # a low band of paler haze just above the horizon
    dsky -= 0.20 * np.exp(-((el - 0.03) / 0.05) ** 2)
    streak = fbm2_grid(H, W, 0.0006, 0.03, 9.1, 3.3, 3)
    dsky -= 0.10 * smoothstep(0.05, 0.25, streak) * np.exp(-((el - 0.12) / 0.1) ** 2)
    st.dsky = np.clip(dsky, 0.12, 0.95).astype(np.float32)
    st.sky_k = stipple(st.dsky, cell=7, seed=21, rmin=0.3, rmax=1.0)
    # stars: knocked-out paper dots
    rng = np.random.RandomState(5)
    stars = np.zeros((H, W), np.float32)
    for k in range(260):
        x = rng.uniform(0, W); y = rng.uniform(0, hz - 300)
        r = rng.uniform(0.9, 2.2) if rng.rand() < 0.9 else rng.uniform(2.5, 3.6)
        disc(stars, x, y, r, 1.0)
    st.stars = stars

    # ---------------- ground plane coords below horizon
    below = yy > hz + 1
    dirs_y0 = int(np.ceil(hz + 1))
    sub = np.mgrid[dirs_y0:H, 0:W].astype(np.float32)
    d = S.ray_dir(sub[1] + 0.5, sub[0] + 0.5, SC)
    t = -S.CAM[1] / d[..., 1]
    X = np.full((H, W), 0, np.float32); Z = np.full((H, W), 1e4, np.float32)
    X[dirs_y0:] = S.CAM[0] + d[..., 0] * t
    Z[dirs_y0:] = S.CAM[2] + d[..., 2] * t
    st.X, st.Z = X, Z
    st.y0 = dirs_y0
    st.dist = np.where(below, np.sqrt((X - S.CAM[0]) ** 2 + (Z - S.CAM[2]) ** 2), 1e4).astype(np.float32)

    # islands
    isd, st.isl = island_sdf(X, Z)
    edge_n = fbm2_grid(H, W, 0.006, 0.02, 4.4, 1.2, 3) * 1.4
    isd = isd + edge_n
    pxw = FOC * S.CAM[1] / np.maximum(st.dist, 1) ** 2   # px per unit of depth on the plane (vertical)
    st.island = np.where(below, np.clip(-isd * np.maximum(pxw, 0.2) * 4 + 0.5, 0, 1), 0).astype(np.float32)
    # shoreline dark lip: thin line along the front edge of each bank
    st.isd = isd
    st.sand_k = stipple(np.full((H, W), 0.12, np.float32) + 0.1 * fbm2_grid(H, W, 0.01, 0.03, 1, 2, 2), cell=6, seed=44, rmin=0.2, rmax=1.0)

    # water engraving phase (screen horizontal lines with log spacing)
    yrel = np.maximum(yy - hz, 0)
    A, c = 200.0, 600.0
    st.ph_w = A * np.log(yrel + c)
    st.water_sp = (yrel + c) / A         # local spacing in px
    st.wnoise = fbm2_grid(H, W, 0.004, 0.06, 2.2, 8.8, 3)
    st.wbreak = fbm2_grid(H, W, 0.012, 0.25, 6.6, 1.1, 2)
    st.wrow = fbm2_grid(H, W, 0.0015, 0.09, 3.3, 5.5, 3)

    # mirror line for statue reflection
    st.ymirror = proj(S.obj_to_world([0.0, 0.0, -20.0]))[1]

    # far shore silhouette profile
    xs = np.arange(W, dtype=np.float32)
    prof = 5 + 4 * np.array([fbm2(x * 0.004, 1.7, 4) for x in xs])
    rng = np.random.RandomState(31)
    for k in range(26):                       # distant tree clumps on the far bank
        cx = rng.uniform(0, W); wdt = rng.uniform(10, 45); ht = rng.uniform(8, 30)
        bump = ht * np.sqrt(np.clip(1 - ((xs - cx) / wdt) ** 2, 0, 1))
        bump *= 1 + 0.25 * np.array([fbm2(x * 0.08, k, 2) for x in xs])
        prof = np.maximum(prof, bump)
    # a far ruined pillar: another relic of the same people
    for cx, ht, wdt in ((215, 92, 7), (1890, 54, 6)):
        prof = np.maximum(prof, np.where(np.abs(xs - cx) < wdt, ht - 3 * np.abs(xs - cx) / wdt, 0))
    st.shore_top = (hz - prof).astype(np.float32)
    st.shore_bot = hz + 16
    print('static built %.1fs' % (time.time() - t0))

    # paper / ink textures at 1x
    h1, w1 = S.H1, S.W1
    st.paper_n = fbm2_grid(h1, w1, 0.9, 0.9, 0.3, 0.1, 2) * 0.6 + fbm2_grid(h1, w1, 0.15, 0.03, 5.3, 2.2, 3) * 0.6
    st.mottle = fbm2_grid(h1, w1, 0.012, 0.012, 8.1, 1.4, 4)
    rngp = np.random.RandomState(9)
    st.pin = (rngp.rand(H, W) < 0.0006).astype(np.float32)
    st.pin = ndi.maximum_filter(st.pin, 2)
    st.rough = fbm2_grid(H, W, 0.45, 0.45, 2.7, 9.9, 2)
    return st


@njit(cache=True, fastmath=True, parallel=True)
def _noise_kernel(x, y, z, out):
    for i in prange(x.shape[0]):
        out[i] = noise3(x[i], y[i], z[i])


def _noise_pts(x, y, z):
    out = np.empty(x.shape[0], np.float32)
    _noise_kernel(x.astype(np.float64), y.astype(np.float64), z.astype(np.float64), out)
    return out


# ------------------------------------------------------------------------
# reeds
# ------------------------------------------------------------------------
class Reed:
    __slots__ = ('X', 'Z', 'h', 'lean', 'w', 'phase', 'amp', 'plume', 'leaves', 'seed', 'depth', 'kind')


def make_reeds(st):
    rng = np.random.RandomState(3)
    reeds = []
    # reed beds on islands
    for cx, cz, rx, rz, a in st.isl:
        area = rx * rz
        n = int(area * (6.0 if cz > -55 else 34.0))
        c, s = np.cos(a), np.sin(a)
        for k in range(n):
            u = rng.uniform(-1, 1); v = rng.uniform(-1, 1)
            if u * u + v * v > 1:
                continue
            xr = u * rx * 0.92; zr = v * rz * 0.85
            X = cx + c * xr - s * zr; Z = cz + s * xr + c * zr
            # thin out toward the channel in front of the statue
            psx, psy, pd = S.project([X, 0, Z])
            chan = 189 + (1689 - psy) / 289 * 351
            if abs(psx - chan) < 2.4 * 2235 / pd and Z < -40:
                continue
            r = Reed(); r.X = X; r.Z = Z
            r.h = rng.uniform(2.2, 4.2) * (1.0 - 0.5 * (u * u + v * v))
            r.lean = rng.normal(0, 0.12); r.w = rng.uniform(0.035, 0.06)
            r.phase = rng.uniform(0, 2 * np.pi); r.amp = rng.uniform(0.03, 0.07)
            r.plume = rng.rand() < 0.6; r.leaves = rng.randint(0, 3); r.seed = rng.randint(1e6)
            r.kind = 0
            reeds.append(r)
    # foreground framing clumps (left and right)
    for side, xr_, n in ((-1, (-25.8, -22.6), 80), (1, (-16.4, -13.6), 42)):
        for k in range(n):
            r = Reed()
            r.X = rng.uniform(*xr_); r.Z = rng.uniform(-156.5, -149.0)
            r.h = rng.uniform(3.0, 6.2)
            r.lean = rng.normal(0.06 * -side, 0.1); r.w = rng.uniform(0.03, 0.052)
            r.phase = rng.uniform(0, 2 * np.pi); r.amp = rng.uniform(0.04, 0.08)
            r.plume = rng.rand() < 0.7; r.leaves = rng.randint(1, 5); r.seed = rng.randint(1e6)
            r.kind = 1
            reeds.append(r)
    for r in reeds:
        r.depth = (np.array([r.X, 0, r.Z]) - S.CAM) @ S.FWD
    reeds.sort(key=lambda r: -r.depth)
    return reeds


def proj_arr(P):
    d = P - S.CAM[None]
    z = d @ S.FWD; x = d @ S.RIGHT; y = d @ S.UP
    return W / 2 + FOC * x / z, H / 2 - FOC * y / z, z


@njit(cache=True, fastmath=True)
def ink_stroke(O, R, K, xs, ys, ws, mode, lit, zb, zval):
    """Rasterise a tapered stroke into local bbox buffers, then composite
    with knockout into the ink separations.
    mode 0: red body, black outline and shadow-side engraving
    mode 1: solid black          mode 2: solid red (black outline)
    mode 3: orange body, black lines (wood)"""
    Hh, Ww = O.shape
    n = xs.shape[0]
    wm = 0.0
    for k in range(n):
        wm = max(wm, ws[k])
    xa = int(max(0, np.floor(xs.min() - wm - 2))); xb = int(min(Ww - 1, np.ceil(xs.max() + wm + 2)))
    ya = int(max(0, np.floor(ys.min() - wm - 2))); yb = int(min(Hh - 1, np.ceil(ys.max() + wm + 2)))
    if xa > xb or ya > yb:
        return
    bw = xb - xa + 1; bh = yb - ya + 1
    cov = np.zeros((bh, bw), np.float32)
    side = np.zeros((bh, bw), np.float32)
    alng = np.zeros((bh, bw), np.float32)
    wid = np.zeros((bh, bw), np.float32)
    acc = 0.0
    for k in range(n - 1):
        x0 = xs[k]; y0 = ys[k]; x1 = xs[k + 1]; y1 = ys[k + 1]
        w0 = ws[k]; w1 = ws[k + 1]
        dx = x1 - x0; dy = y1 - y0
        L2 = dx * dx + dy * dy
        L = np.sqrt(L2) + 1e-9
        m = max(w0, w1) + 1.5
        sxa = int(max(xa, np.floor(min(x0, x1) - m))); sxb = int(min(xb, np.ceil(max(x0, x1) + m)))
        sya = int(max(ya, np.floor(min(y0, y1) - m))); syb = int(min(yb, np.ceil(max(y0, y1) + m)))
        for py in range(sya, syb + 1):
            for px in range(sxa, sxb + 1):
                qx = px + 0.5 - x0; qy = py + 0.5 - y0
                t = (qx * dx + qy * dy) / (L2 + 1e-9)
                tc = min(1.0, max(0.0, t))
                ex = qx - dx * tc; ey = qy - dy * tc
                d = np.sqrt(ex * ex + ey * ey)
                wv = w0 + (w1 - w0) * tc
                c = wv - d + 0.5
                if c <= 0.0:
                    continue
                if c > 1.0:
                    c = 1.0
                ly = py - ya; lx = px - xa
                if c > cov[ly, lx]:
                    cov[ly, lx] = c
                    side[ly, lx] = (qx * dy - qy * dx) / L / (wv + 1e-6)
                    alng[ly, lx] = acc + tc * L
                    wid[ly, lx] = wv
        acc += L
    for ly in range(bh):
        for lx in range(bw):
            c = cov[ly, lx]
            if c <= 0:
                continue
            py = ly + ya; px = lx + xa
            if zb[py, px] < zval:
                continue
            s = side[ly, lx] * lit
            wv = wid[ly, lx]
            dedge = (1.0 - abs(s)) * wv          # px from the edge
            if mode == 1:
                o, r, kk = 1.0, 0.0, 1.0
            elif mode == 4:
                o = 1.0; r = 1.0
                kk = 1.0
                if s < -0.35:
                    kk = 0.0
                elif s < 0.2 and wv > 2.5:
                    sp = 3.6
                    ph = s * wv / sp
                    dd = abs(ph - np.floor(ph + 0.5)) * sp
                    wf = 0.35 + 1.2 * (s + 0.35)
                    kk = min(1.0, wf * sp * 0.5 - dd + 0.5)
                if dedge < 1.0 and s < 0:
                    kk = 1.0
            elif mode == 3:
                o = 1.0; r = 0.0
                kk = 1.0 if dedge < 1.3 else 0.0
                if s > 0.1:
                    ph = s * wv / 3.2
                    dd = abs(ph - np.floor(ph + 0.5)) * 3.2
                    kk = max(kk, min(1.0, 1.4 - dd))
            else:
                o = 1.0; r = 1.0
                kk = 0.0
                if wv < 2.2:
                    kk = 1.0 if s > 0.25 else 0.0
                else:
                    if dedge < 1.25 and s > -0.6:
                        kk = 1.0
                    if s > 0.05 and mode == 0:
                        # engraved lines running along the stem on the shadow side
                        sp = 3.4
                        ph = s * wv / sp
                        dd = abs(ph - np.floor(ph + 0.5)) * sp
                        wf = 0.25 + 0.75 * s
                        kk = max(kk, min(1.0, wf * sp * 0.5 - dd + 0.5))
                        if s > 0.75:
                            kk = 1.0
            O[py, px] = O[py, px] * (1 - c) + o * c
            R[py, px] = R[py, px] * (1 - c) + r * c
            K[py, px] = K[py, px] * (1 - c) + kk * c


def draw_reed(r, tt, O, R, K, zb, flame_sx):
    w = 2 * np.pi / T
    # coherent gust travelling across the delta + individual flutter
    gust = 0.6 * np.sin(w * tt - r.X * 0.08 + r.Z * 0.03) + 0.4 * np.sin(2 * w * tt + r.phase)
    sway = r.amp * gust
    nseg = 10 if r.kind == 1 else 6
    u = np.linspace(0, 1, nseg + 1)
    bend = (r.lean + sway) * u ** 1.6 * r.h
    P = np.stack([r.X + bend, r.h * u, r.Z + 0.25 * r.lean * u * r.h], -1)
    sx, sy, z = proj_arr(P)
    pxu = FOC / z
    wst = r.w * (1.0 - 0.55 * u) * pxu
    if wst.max() < 0.45:
        wst = np.maximum(wst, 0.45)
    lit = 1.0 if sx[0] > flame_sx else -1.0
    rng = np.random.RandomState(r.seed)
    fmode = 4 if r.kind == 1 else 0
    # leaves first (behind/around the stem)
    for li in range(r.leaves):
        ul = rng.uniform(0.15, 0.6)
        k = int(ul * nseg)
        base = P[k]
        dirx = rng.choice([-1, 1]) * rng.uniform(0.12, 0.5)
        L = rng.uniform(0.4, 1.0) * min(r.h * 0.45, 1.6)
        v = np.linspace(0, 1, 11)
        grav = rng.uniform(0.1, 1.3)
        lx = base[0] + dirx * L * v + sway * L * v * 1.5
        ly = base[1] + L * (0.95 * v - grav * v ** 2.2) * 0.85
        lz = base[2] + rng.uniform(-0.2, 0.2) * v
        lsx, lsy, lz_ = proj_arr(np.stack([lx, ly, lz], -1))
        lw = r.w * (2.0 if r.kind == 1 else 0.9) * (1 - v) ** 0.8 * np.clip(v * 6, 0.3, 1) * FOC / lz_
        ink_stroke(O, R, K, lsx, lsy, np.maximum(lw, 0.4), fmode if lw.max() > 2.0 else 2, lit, zb, z[0])
    ink_stroke(O, R, K, sx, sy, wst, fmode, lit, zb, z[0])
    if r.plume:
        nstr = 46 if r.kind == 1 else 9
        plen = r.h * (0.2 if r.kind == 1 else 0.17)
        wind = 0.35 * np.sign(r.lean + 1e-3) + sway * 6
        for q in range(nstr):
            ua = 1.0 - rng.uniform(0, 0.13)
            k = min(nseg - 1, int(ua * nseg))
            fr = ua * nseg - k
            base = P[k] + (P[k + 1] - P[k]) * fr
            ln = plen * rng.uniform(0.35, 1.0) * (0.4 + 0.6 * (1 - (1 - ua) / 0.13))
            v = np.linspace(0, 1, 6)
            out = rng.uniform(0.2, 1.0)
            dx = (wind * out + rng.normal(0, 0.15)) * ln * v
            dy = ln * (0.25 * v - (0.5 + 0.6 * out) * v * v)
            Pp = np.stack([base[0] + dx, base[1] + dy, base[2] + rng.uniform(-0.05, 0.05) + 0 * v], -1)
            psx, psy, pz = proj_arr(Pp)
            pw = r.w * (0.16 if r.kind == 1 else 0.22) * (1 - 0.7 * v) * FOC / pz
            ink_stroke(O, R, K, psx, psy, np.maximum(pw, 0.35), 1 if (q % 3 == 0 or ua < 0.93) else 2, lit, zb, z[0])


# ------------------------------------------------------------------------
# pilgrim + raft
# ------------------------------------------------------------------------
RAFT = np.array([-21.6, 0.0, -144.0])


def fill_poly(O, R, K, vx, vy, o, r, k):
    """Knock-out fill of a polygon with constant inks or per-pixel callables."""
    bx0, bx1 = int(vx.min()) - 3, int(vx.max()) + 4
    by0, by1 = int(vy.min()) - 3, int(vy.max()) + 4
    bx0 = max(bx0, 0); by0 = max(by0, 0)
    cov = np.zeros((by1 - by0, bx1 - bx0), np.float32)
    polygon(cov, vx - bx0, vy - by0)
    sl = (slice(by0, by1), slice(bx0, bx1))
    ly, lx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
    vals = []
    for v in (o, r, k):
        vals.append(v(lx, ly, cov) if callable(v) else v)
    O[sl] = O[sl] * (1 - cov) + vals[0] * cov
    R[sl] = R[sl] * (1 - cov) + vals[1] * cov
    K[sl] = K[sl] * (1 - cov) + vals[2] * cov
    return cov, sl


def draw_pilgrim(st, tt, O, R, K):
    w = 2 * np.pi / T
    ph = w * tt
    bob = 0.025 * np.sin(ph * 2 + 0.7)
    hd = np.array([0.25, 0, 1.0]); hd /= np.linalg.norm(hd)
    sd_ = np.array([hd[2], 0, -hd[0]])
    up = np.array([0, 1.0, 0])

    def P(a, b, y):
        return RAFT + sd_ * a + hd * b + up * (y + bob)

    # reflection of figure + raft: darker water directly beneath
    feet = P(0.0, 0.1, 0.14)
    fx, fy, fz = proj_arr(feet[None]); fx, fy, fz = fx[0], fy[0], fz[0]
    s = FOC / fz * 1.12
    yy0 = int(fy); yy1 = int(min(H, fy + 1.5 * s))
    xx0 = int(fx - 0.6 * s); xx1 = int(fx + 0.6 * s)
    sl = (slice(yy0, yy1), slice(xx0, xx1))
    ly, lx = np.mgrid[yy0:yy1, xx0:xx1].astype(np.float32)
    u = (ly - fy) / (1.5 * s)
    wob = 0.06 * s * np.sin(ly * 0.13 + ph) + 0.05 * s * st.wrow[sl] * 6
    band = np.clip(0.36 * s * (1 - u) - np.abs(lx - fx - 0.05 * s - wob) + 0.5, 0, 1) * (1 - u) ** 0.5
    rl = lines(st.ph_w[sl] + st.wnoise[sl] * 0.8, st.water_sp[sl], 0.85)
    K[sl] = np.maximum(K[sl], band * rl)
    R[sl] *= 1 - band

    # raft deck: lashed logs seen from behind
    nl = 7
    for i in range(nl):
        a0 = (i - (nl - 1) / 2) * 0.2
        q = np.stack([P(a0, -1.35 + 0.06 * np.sin(i * 3.1), 0.08), P(a0, 1.25 + 0.07 * np.cos(i * 1.7), 0.08)])
        sx, sy, z = proj_arr(np.stack([q[0] + (q[1] - q[0]) * v for v in np.linspace(0, 1, 6)]))
        ink_stroke(O, R, K, sx, sy, 0.105 * FOC / z, 3, 1.0, st.zinf, -1.0)
    # dark waterline under the near edge
    q = np.stack([P(a, -1.38, 0.0) for a in np.linspace(-0.75, 0.75, 6)])
    sx, sy, z = proj_arr(q)
    ink_stroke(O, R, K, sx, sy + 0.02 * s, np.full(6, 0.05 * FOC / z.mean()), 1, 1.0, st.zinf, -1.0)
    for v in (-1.05, 0.9):
        q = np.stack([P(-0.72, v, 0.19), P(0.72, v, 0.19)]); sx, sy, z = proj_arr(q)
        ink_stroke(O, R, K, sx, sy, 0.035 * FOC / z, 1, 1.0, st.zinf, -1.0)

    lean = 0.045 * np.sin(ph) + 0.03
    push = 0.5 + 0.5 * np.sin(ph - 0.6)

    def tr(pts):
        pts = np.asarray(pts, float)
        x = pts[:, 0] + lean * pts[:, 1]
        return fx + x * s, fy - pts[:, 1] * s

    # pole: from the river bed behind-right up past the head
    pole_top = np.array([-0.85 + 0.12 * push, 3.0 - 0.22 * push])
    pole_bot = np.array([0.80, -0.75])
    pts = np.stack([pole_bot + (pole_top - pole_bot) * v for v in np.linspace(0, 1, 8)])
    px, py = tr(pts)
    ink_stroke(O, R, K, px, py, np.full(8, 0.03 * s), 1, 1.0, st.zinf, -1.0)
    # robe: hooded, heavy cloth pooling on the logs
    hem = 0.03 * np.sin(ph * 2 + np.linspace(0, 3, 7))
    robe = [(-0.42, 0.02 + hem[0]), (-0.26, -0.01 + hem[1]), (-0.08, 0.01 + hem[2]), (0.1, -0.01 + hem[3]),
            (0.27, 0.01 + hem[4]), (0.43, 0.03 + hem[5]),
            (0.36, 0.45), (0.31, 0.95), (0.30, 1.22), (0.27, 1.38), (0.19, 1.47),
            (0.17, 1.60), (0.12, 1.72), (0.05, 1.80), (-0.03, 1.86), (-0.07, 1.80), (-0.15, 1.66),
            (-0.18, 1.50), (-0.27, 1.42), (-0.32, 1.25), (-0.36, 0.70)]
    vx, vy = tr(robe)

    def robe_r(lx, ly, cov):
        ux = (lx - fx) / s; uy = (fy - ly) / s
        xn = ux - lean * uy
        sd = _sd_poly_grid(vx - lx[0, 0], vy - ly[0, 0], cov.shape)
        rim = (1 - smoothstep(0.0, 0.035 * s, -sd)) * smoothstep(0.0, 0.2, xn + 0.02 * uy)
        # a few long fold highlights on the flame side
        fold = lines(xn * 9 + 0.6 * np.sin(uy * 3.0 + xn * 4), 0.11 * s, 0.22) * smoothstep(0.05, 0.3, xn) * (uy < 1.45)
        return np.clip(np.maximum(rim, fold), 0, 1)

    cov, sl = fill_poly(O, R, K, vx, vy, 1.0, robe_r, lambda lx, ly, c: 1 - robe_r(lx, ly, c))
    # arms reaching to the pole
    for sh, el, f in (((0.22, 1.36), (0.30, 1.12), 0.47), ((-0.2, 1.36), (-0.12, 1.55), 0.66)):
        arm = np.stack([np.array(sh), np.array(el), pole_bot + (pole_top - pole_bot) * f])
        ax_, ay_ = tr(arm)
        ink_stroke(O, R, K, ax_, ay_, np.array([0.085, 0.075, 0.055]) * s, 1, 1.0, st.zinf, -1.0)
    return (fx, fy, s, pole_bot, tr)


@njit(cache=True, fastmath=True)
def _sd_poly_kernel(vx, vy, out):
    h, w = out.shape
    for j in range(h):
        for i in range(w):
            out[j, i] = polygon_sd(i + 0.5, j + 0.5, vx, vy)


def _sd_poly_grid(vx, vy, shape):
    out = np.zeros(shape, np.float32)
    _sd_poly_kernel(vx.astype(np.float64), vy.astype(np.float64), out)
    return out


# ------------------------------------------------------------------------
# the frame
# ------------------------------------------------------------------------
def flame_intensity(tt):
    w = 2 * np.pi / T
    return 1.0 + 0.10 * np.sin(w * tt) + 0.05 * np.sin(3 * w * tt + 1.3) + 0.035 * np.sin(7 * w * tt + 0.4)


def render(st, tt, reeds, fast=False):
    w = 2 * np.pi / T
    I = flame_intensity(tt)
    O = np.zeros((H, W), np.float32)
    R = np.zeros((H, W), np.float32)
    K = np.zeros((H, W), np.float32)
    hz = st.hz
    fsx, fsy, fz = proj(S.FLAME_W)
    yy, xx = st.yy, st.xx
    rr = np.sqrt((xx - fsx) ** 2 + ((yy - fsy) * 1.1) ** 2)
    glow = np.exp(-(rr / (330.0 * (0.9 + 0.1 * I))) ** 2)

    # ---- sky
    sky = yy < hz + 2
    O[:] = 1.0
    K[:] = st.sky_k * (1 - st.stars)
    O[:] *= 1 - st.stars * 0.85

    # ---- far shore band
    band = (yy >= st.shore_top[None, :]) & (yy < st.shore_bot)
    tick = lines(xx / 5.0 + 0.4 * np.sin(yy * 0.3), 5.0, 0.6)
    K = np.where(band, np.maximum(0.82, tick), K)
    R = np.where(band & (yy > hz), 0.0, R)

    # ---- statue shading (per frame for the breathing flame light)
    m = st.smask
    kd = np.array([-0.62, 0.50, -0.60], np.float32); kd /= np.linalg.norm(kd)
    lam = np.clip(st.N @ kd, 0, 1)
    tone = (st.fl * 3.4 * I + lam * 0.62 + st.rim * 0.5 + 0.04) * st.ao ** 1.3 + glow * 0.5 * I * m
    tone = np.clip(tone, 0, 1.2)
    D = np.clip(1.0 - tone, 0, 1)
    st.D = D
    jit = st.jit
    k1 = lines(st.ph_v, st.sv, np.clip(D * 1.05, 0.07, 0.88) * jit)
    k2w = np.clip((D - 0.78) * 2.0, 0, 0.45) * jit
    k2 = lines(st.ph_h, st.sh, k2w) * (1 - st.wup) + lines(st.ph_z, st.sh, k2w) * st.wup
    k3 = lines(st.ph_d, 9.0, np.clip((D - 0.88) * 3.0, 0, 0.8))
    ks = np.maximum(np.maximum(k1, k2), k3)
    # shrine: architectural engraving, horizontal courses + clean outline
    ksh = np.maximum(lines(st.ph_h * 1.3, st.sh / 1.3, np.clip(D * 0.9, 0.05, 0.85)),
                     lines(st.ph_d, 9.0, np.clip((D - 0.7) * 2, 0, 0.8)))
    ks = np.where(st.mat == 3, ksh, ks)
    ks = np.maximum(ks, np.clip(st.edge, 0, 1) * smoothstep(0.1, 0.4, D + 0.2))
    ks = np.where(D > 0.96, 1.0, ks)
    shrine = st.mat == 3
    O = O * (1 - m) + m
    rc = np.sqrt((xx - fsx) ** 2 + (yy - fsy + 8) ** 2) / (95 * (0.94 + 0.06 * I))
    tri = np.abs(st.ph_v - np.round(st.ph_v)) * 2
    core = np.clip((1 - rc - 0.55 * tri) * 6 + 0.5, 0, 1) * m
    R = R * (1 - m) + m * np.where(shrine & (tone > 0.95), 0.0, 1.0)
    K = K * (1 - m) + m * ks
    R = R * (1 - core)
    K = K * (1 - core * 0.6)

    # ---- water
    wat = (yy > hz) & ~band & (m < 0.5)
    yrel = yy - hz
    # reflected sky darkness: mirror elevation
    el = yrel / FOC
    dref = 0.35 + 0.45 * smoothstep(0.0, 0.25, el)
    # statue reflection (screen-space mirror with ripple distortion)
    ripple_dx = (np.sin(yy * 0.11 + w * tt) * 0.5 + st.wrow * 4.0 + st.wnoise * 1.0) * (3 + 0.02 * yrel)
    ry = (2 * st.ymirror - yy).astype(np.int32)
    rx = np.clip((xx + ripple_dx).astype(np.int32), 0, W - 1)
    valid = wat & (ry > 0) & (ry < H)
    ry = np.clip(ry, 0, H - 1)
    rm = st.smask[ry, rx] * valid
    rtone = tone[ry, rx] * 0.8
    dref = np.where(rm > 0.5, np.clip(1 - rtone * 0.9, 0.3, 1.0) * 0.95, dref)
    # flame glitter column
    col = np.exp(-((xx - fsx - ripple_dx * 1.5) / (18 + 0.06 * yrel)) ** 2)
    glit = col * smoothstep(0.15, 0.55, st.wbreak + 0.25 * np.sin(yy * 0.35 - w * tt * 2)) * np.exp(-yrel / 900)
    dref = dref - glit * 0.9 * I
    # ripples from the raft and pole
    rd = np.sqrt((st.X - RAFT[0]) ** 2 + ((st.Z - RAFT[2]) * 1.0) ** 2)
    env = np.exp(-rd / 2.2) * smoothstep(0.6, 1.4, rd)
    rip = np.sin(2 * np.pi * (rd / 0.9 - tt / T)) * env
    phw = st.ph_w + st.wnoise * 0.8 + 0.18 * np.sin(xx * 0.004 + yy * 0.02 + w * tt) + rip * 0.35
    wid = np.clip(dref * 1.1 - 0.1, 0.06, 0.9) * (0.7 + 0.6 * smoothstep(-0.2, 0.3, st.wbreak))
    kw = lines(phw, st.water_sp, wid)
    kw = np.maximum(kw, (np.abs(rip) > 0.5) * env * 0.0)
    redw = rm * smoothstep(0.1, 0.45, rtone) * np.exp(-np.maximum(yy - st.ymirror, 0) / 700) + glit * 0.7
    O = np.where(wat, 1.0, O)
    R = np.where(wat, np.clip(redw, 0, 1), R)
    K = np.where(wat, kw, K)
    # glitter knock-outs to paper
    pap = wat & (glit * I > 0.45)
    O = np.where(pap & (glit > 0.6), 0.0, O)
    R = np.where(pap, 0.0, R)

    # ---- islands (sand banks): sand orange with sparse engraved lines
    isl = st.island * (m < 0.5)
    lip = smoothstep(-0.35, -0.1, st.isd) * isl
    ksand = st.sand_k
    ksand = np.maximum(ksand, lip)
    O = O * (1 - isl) + isl
    R = R * (1 - isl)
    K = K * (1 - isl) + isl * ksand

    st.zinf = st._zinf
    zb = np.where(st.smask > 0.5, st.depth, 1e9).astype(np.float32)
    # ---- hanging moss from the undersides of sleeves, hands and cowl
    for (ax_, ay_, d0, L, ph0, wv) in st.moss:
        n = 7
        v = np.linspace(0, 1, n)
        sw = 3.0 * np.sin(w * tt + ph0) * v ** 1.5
        xs_ = ax_ + sw + 2.5 * np.sin(v * 5 + ph0) * v
        ys_ = ay_ + L * v
        ws_ = wv * (1 - 0.6 * v)
        ink_stroke(O, R, K, xs_, ys_, ws_, 0, 1.0, zb, d0 - 0.3)
    # ---- reeds (depth sorted, occluded by statue where behind it)
    for r in reeds:
        draw_reed(r, tt, O, R, K, zb, fsx)
    # pilgrim drawn before the foreground clumps that are nearer than the raft
    return O, R, K, I, (fsx, fsy)


def render_full(st, tt, reeds):
    w = 2 * np.pi / T
    far = [r for r in reeds if r.depth > 29]
    near = [r for r in reeds if r.depth <= 29]
    O, R, K, I, (fsx, fsy) = render(st, tt, far)
    draw_pilgrim(st, tt, O, R, K)
    zb = st._zinf
    for r in near:
        draw_reed(r, tt, O, R, K, zb, fsx)

    # ---- flame (knock out to paper), with flicker
    fl_h = 66.0 * (1 + 0.08 * np.sin(w * tt * 3 + 0.5) + 0.05 * np.sin(w * tt * 5)) * I
    lean = 4.0 * np.sin(w * tt * 2 + 1.0) + 2.0 * np.sin(w * tt * 3)
    v = np.linspace(0, 1, 40)
    shape = np.sin(np.pi * v ** 0.8) * (1 - v) ** 0.35
    fw = 20.0
    xs_r = fsx + shape * fw + lean * v ** 2
    xs_l = fsx - shape * fw + lean * v ** 2
    ys_ = fsy + 10 - v * fl_h
    vx = np.concatenate([xs_r, xs_l[::-1]]); vy = np.concatenate([ys_, ys_[::-1]])
    outer = np.zeros((H, W), np.float32)
    polygon(outer, vx, vy)
    inner = np.zeros((H, W), np.float32)
    polygon(inner, fsx + (vx - fsx) * 0.55, fsy + 10 + (vy - fsy - 10) * 0.7)
    halo = np.zeros((H, W), np.float32)
    polygon(halo, fsx + (vx - fsx) * 1.6, fsy + 12 + (vy - fsy - 12) * 1.25)
    K *= 1 - halo
    R = R * (1 - outer) + 0 * outer
    O = O * (1 - inner)
    R = np.maximum(R * (1 - outer), halo * (1 - outer))

    # ---- embers rising from the shrine
    rng = np.random.RandomState(77)
    for e in range(18):
        u = (tt / T + rng.rand()) % 1.0
        x0 = fsx + rng.normal(0, 14)
        drift = rng.uniform(-30, 70)
        rise = rng.uniform(220, 420)
        x = x0 + drift * u + 9 * np.sin(2 * np.pi * (u * 2 + rng.rand()))
        y = fsy - 60 - rise * u
        a = np.sin(np.pi * u) ** 0.7
        rad = rng.uniform(5.0, 8.5) * (1 - 0.45 * u)
        c = np.zeros((int(rad * 2 + 8), int(rad * 2 + 8)), np.float32)
        x0i, y0i = int(x - rad - 4), int(y - rad - 4)
        disc(c, x - x0i, y - y0i, rad, 1.0)
        c *= a
        sl = (slice(max(0, y0i), y0i + c.shape[0]), slice(max(0, x0i), x0i + c.shape[1]))
        cc = c[: K[sl].shape[0], : K[sl].shape[1]]
        K[sl] *= 1 - cc
        R[sl] = R[sl] * (1 - cc)
        O[sl] = np.maximum(O[sl], cc) * (1 - (cc > 0.6) * (u < 0.35))
    return O, R, K


def print_sim(st, O, R, K):
    """Rough ink edges, misregister, downsample and overprint on paper."""
    def crisp(c, noise_amp=0.18):
        c = np.clip(c + st.rough * noise_amp, 0, 1)
        return smoothstep(0.32, 0.68, c)
    Kc = crisp(K) * (1 - st.pin)
    Rc = crisp(R) * (1 - np.roll(st.pin, 517, 1))
    Oc = crisp(O, 0.1) * (1 - np.roll(st.pin, 1303, 0))
    # misregistration (2x pixels)
    Rc = np.roll(Rc, (2, 3), (0, 1))
    Oc = np.roll(Oc, (-3, -2), (0, 1))
    k = downsample(Kc); r = downsample(Rc); o = downsample(Oc)
    mott = st.mottle
    dens_o = 0.92 + 0.08 * mott
    dens_r = 0.93 + 0.07 * np.roll(mott, 200, 0)
    dens_k = 0.95 + 0.05 * np.roll(mott, 333, 1)
    pap = PAPER[None, None] * (1 + 0.035 * st.paper_n[..., None])
    col = pap.copy()
    # orange, then red, then black; semi-opaque inks with a little transparency
    for cov, ink, dens, tr in ((o, ORANGE, dens_o, 0.30), (r, RED, dens_r, 0.18), (k, BLACK, dens_k, 0.06)):
        a = (cov * dens)[..., None]
        layer = ink[None, None] * ((1 - tr) + tr * col / np.maximum(PAPER[None, None], 1e-3))
        col = col * (1 - a) + layer * a
    # paper grain also shows through ink a little
    col *= 1 + 0.025 * st.paper_n[..., None]
    return (np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)


def frame(st, reeds, i):
    tt = i * T / NF
    O, R, K = render_full(st, tt, reeds)
    return print_sim(st, O, R, K)


def setup():
    st = build_static()
    st._zinf = np.full((H, W), 1e9, np.float32)
    # moss anchors: downward-facing stone with something below to hang over
    rng = np.random.RandomState(12)
    cand = np.nonzero((st.N[..., 1] < -0.45) & (st.mat == 1) & (st.yy < st.hz - 40))
    pick = rng.choice(len(cand[0]), size=min(420, len(cand[0])), replace=False)
    st.moss = []
    for k in pick:
        y, x = cand[0][k], cand[1][k]
        d0 = st.depth[y, x]
        L = rng.uniform(12, 70) * (1 + rng.rand() ** 4 * 2)
        st.moss.append((float(x), float(y), float(d0), L, rng.uniform(0, 6.28), rng.uniform(1.2, 2.4)))
    reeds = make_reeds(st)
    return st, reeds


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'still'
    st, reeds = setup()
    if mode == 'still':
        i = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        t0 = time.time()
        img = frame(st, reeds, i)
        print('frame %.1fs' % (time.time() - t0))
        Image.fromarray(img).save(os.path.join(WORK, 'still_%02d.png' % i))
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        for i in range(a, b):
            t0 = time.time()
            img = frame(st, reeds, i)
            Image.fromarray(img).save(os.path.join(WORK, 'f_%03d.png' % i))
            print('frame', i, '%.1fs' % (time.time() - t0), flush=True)
