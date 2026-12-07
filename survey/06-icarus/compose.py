"""Dither + composite all planes for one frame (no HUD)."""
import numpy as np
from scipy.ndimage import binary_dilation, gaussian_filter, zoom
import background as bg
import figure
import rig

TAU = 2 * np.pi
PERIOD = 8.0
W, H = 1080, 1350

BAYER4 = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + 0.5) / 16.0

FIG_PAL = np.array([(0, 0, 0), (120, 56, 8), (252, 170, 52), (255, 226, 158)], float)
BG_PAL = np.array([(0, 0, 0), (84, 38, 6), (206, 124, 30), (250, 186, 90)], float)
HOT = np.array([255, 252, 238], float)

# ---------------------------------------------------------------- motion field
def _drift_table():
    """vertical relative drift D(t) (px): background streams up while he 'falls', reverses at the reveal.
    D(8) - D(0) = CLOUD_PERIOD so wrapped layers loop."""
    ts = np.linspace(0, PERIOD, 4001)

    def shape(t):
        def ss(a, b, x):
            u = np.clip((x - a) / (b - a), 0, 1)
            return u * u * (3 - 2 * u)
        down = ss(5.45, 6.25, t) * (1 - ss(7.45, 7.98, t))
        return 1 - down, down
    f, r = shape(ts)
    Vr = 150.0
    If = np.trapezoid(f, ts); Ir = np.trapezoid(r, ts)
    Vf = (CLOUD_PERIOD + Vr * Ir) / If
    v = Vf * f - Vr * r
    D = np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(ts))])
    return ts, D, v


CLOUD_PERIOD = 900.0
_TS, _D, _V = _drift_table()


def drift(t):
    """continuous (unwrapped) drift; D(t+8) = D(t) + CLOUD_PERIOD"""
    k = np.floor(t / PERIOD)
    tt = t - k * PERIOD
    return np.interp(tt, _TS, _D) + k * CLOUD_PERIOD


def velocity(t):
    return np.interp(t % PERIOD, _TS, _V)


# cloud spectrum periodic in y with period CLOUD_PERIOD
_r = np.random.default_rng(9)
_n = 26
CL_KY = TAU * _r.integers(1, 9, _n) / CLOUD_PERIOD
CL_KX = _r.uniform(-0.012, 0.012, _n)
CL_P = _r.uniform(0, TAU, _n)
CL_A = 1 / np.sqrt(np.abs(CL_KY) * 300 + np.abs(CL_KX) * 300 + 0.5); CL_A /= CL_A.sum()


def cloud_field(cell, t):
    gh, gw = int(np.ceil(H / cell)), int(np.ceil(W / cell))
    yy, xx = np.mgrid[0:gh, 0:gw]
    X = (xx + 0.5) * cell; Ys = (yy + 0.5) * cell
    Y = Ys + drift(t) * 0.55
    c = np.zeros(X.shape)
    for kx, ky, p, a in zip(CL_KX, CL_KY, CL_P, CL_A):
        c += a * np.sin(kx * X + ky * Y + p + 1.3 * np.sin(X / 210.0 + p))
    fine = np.sin(X / 13.0 + 0.6 * np.sin(Y / 17.0)) * np.sin(Y / 7.0 + X / 31.0)
    v = np.clip((c * 2.6 - 0.42 + 0.12 * fine) / 0.3, 0, 1)
    v *= np.clip((Ys - 600) / 220, 0, 1) * np.clip((bg.HORIZON - 14 - Ys) / 80, 0, 1)
    return v * 0.3


# ---------------------------------------------------------------- dithering
def dither(lum, cell, t=0.0, shimmer=0.035, seed=0, ox=0, oy=0):
    gh, gw = lum.shape
    Bm = np.tile(BAYER4, (gh // 4 + 2, gw // 4 + 2))[oy:oy + gh, ox:ox + gw]
    if shimmer > 0:
        rr = np.random.default_rng(int(t * 30 + 0.5) * 7919 + seed)
        lum = lum + rr.normal(0, shimmer, lum.shape) * (lum > 0.02)
    return lum, Bm


def engrave(lum, Bm):
    """engraving-style quantization: shadows = sparse deep stipple, midtones = gold dots on black,
    lights = gold -> pale.  returns idx in 0..3"""
    v = np.clip(lum, 0, 1.2)
    idx = np.zeros(v.shape, np.int16)
    a = v < 0.14
    idx[a & (v / 0.14 * 0.55 > Bm)] = 1
    b = (v >= 0.14) & (v < 0.78)
    fb = (v - 0.14) / 0.64
    idx[b & (fb > Bm)] = 2
    idx[b & (fb <= Bm) & (Bm < 0.18)] = 1
    c = v >= 0.78
    fc = np.clip((v - 0.86) / 0.45, 0, 1)
    idx[c] = 2
    idx[c & (fc > Bm)] = 3
    return idx


def quantize(lum, Bm, nlev):
    v = np.clip(lum, 0, 1) * (nlev - 1)
    lo = np.floor(v)
    idx = lo + ((v - lo) > Bm)
    return np.clip(idx, 0, nlev - 1).astype(np.int16)


def paint(canvas, idx, pal, cell, gap=1, ox=0, oy=0, colors=None):
    """paint dither cells (idx>0) onto canvas; colors overrides pal lookup if given (gh,gw,3)"""
    gh, gw = idx.shape
    col = pal[idx] if colors is None else colors
    big = np.repeat(np.repeat(col, cell, 0), cell, 1)
    m = np.repeat(np.repeat(idx > 0, cell, 0), cell, 1)
    if gap:
        cm = np.ones((cell, cell), bool)
        cm[cell - gap:, :] = False; cm[:, cell - gap:] = False
        m &= np.tile(cm, (gh, gw))
    big = big[:H - oy, :W - ox] if oy >= 0 else big
    m = m[:H - oy, :W - ox]
    hh, ww = m.shape
    sub = canvas[oy:oy + hh, ox:ox + ww]
    sub[m] = big[:hh, :ww][m]


# ---------------------------------------------------------------- particles
_pr = np.random.default_rng(42)
NP = 26
P_PHASE = _pr.uniform(0, 1, NP)
P_SPAWN = _pr.uniform(0, 1, NP)           # position along broken wing
P_SIDE = np.where(_pr.random(NP) < 0.78, -1, 1)
P_VX = _pr.normal(0, 22, NP)
P_SPIN = _pr.choice([-1, 1], NP) * _pr.uniform(0.6, 2.2, NP)
P_SIZE = _pr.uniform(0.7, 1.3, NP)
P_FG = np.zeros(NP, bool); P_FG[[3, 17]] = True   # two big defocused foreground feathers


def feather_sprite(grid, cell, cx, cy, ang, L, Wd, alpha, bright=1.0):
    gh, gw = grid.shape
    r = L / 2 + 2
    x0 = int(max((cx - r) // cell, 0)); x1 = int(min((cx + r) // cell + 2, gw))
    y0 = int(max((cy - r) // cell, 0)); y1 = int(min((cy + r) // cell + 2, gh))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    X = (xx + 0.5) * cell - cx; Y = (yy + 0.5) * cell - cy
    ca, sa = np.cos(ang), np.sin(ang)
    u = X * ca + Y * sa
    v = -X * sa + Y * ca
    un = u / (L / 2)
    curve = 0.12 * Wd * un * un
    vv = (v - curve)
    width = Wd * (0.35 + 0.65 * np.clip((un + 1) * 0.7, 0, 1)) * np.sqrt(np.clip(1 - un ** 2, 0, 1))
    inside = (np.abs(un) < 1) & (np.abs(vv) < width + 0.3)
    shade = 0.6 + 0.3 * np.clip(-vv / (width + 1e-3), -1, 1) - 0.35 * np.exp(-(vv / max(cell * 0.45, 1)) ** 2) * (np.abs(un) < 0.85)
    val = np.where(inside, shade * alpha * bright, 0)
    grid[y0:y1, x0:x1] = np.maximum(grid[y0:y1, x0:x1], val)


def particle_positions(t, info):
    # screen positions of the peeled feathers: list of (x, y, ang, life, alpha, fg, i)
    wings = info['wings']
    Dt = drift(t)
    out = []
    for i in range(NP):
        life = (t / PERIOD * (2 if not P_FG[i] else 1) + P_PHASE[i]) % 1.0
        dur = PERIOD / (2 if not P_FG[i] else 1)
        tsp = t - life * dur
        side = P_SIDE[i]
        fe = wings[side]['feathers']
        k = int(P_SPAWN[i] * (len(fe) - 1))
        root, d, L = fe[k][1], fe[k][2], fe[k][3]
        p = root + d * L * (0.5 + 0.4 * P_SPAWN[i])
        sx, sy = rig.CX + rig.S * p[0], rig.CY - rig.S * p[1]
        rel = (Dt - drift(tsp)) * (0.75 if not P_FG[i] else 1.25)
        flutter = 26 * np.sin(TAU * life * 2.3 + i) * life
        x = sx + side * (-40) * life * 3 + P_VX[i] * life * 4 + flutter
        y = sy - rel - 30 * life
        ang = P_SPIN[i] * TAU * life + i
        a = np.clip(life / 0.08, 0, 1) * np.clip((1 - life) / 0.25, 0, 1) * (1 - 0.6 * life)
        if P_FG[i]:
            x = (x - 540) * 1.6 + 540
        out.append((x, y, ang, life, a, bool(P_FG[i]), i))
    return out


def particles(t, info, melt):
    # returns (near grid at cell 4, fg grid at cell 8, hot grid at cell 4)
    near = np.zeros((int(np.ceil(H / 4)), int(np.ceil(W / 4))))
    fg = np.zeros((int(np.ceil(H / 8)), int(np.ceil(W / 8))))
    hot = np.zeros_like(near)
    wings = info['wings']
    Dt = drift(t)
    for (x, y, ang, life, a, isfg, i) in particle_positions(t, info):
        if isfg:
            feather_sprite(fg, 8, x, y, ang, 170 * P_SIZE[i], 26 * P_SIZE[i], a * 0.5)
        else:
            feather_sprite(near, 4, x, y, ang, 76 * P_SIZE[i], 13 * P_SIZE[i], a, bright=1.45)
    # wax droplets (white-hot) streaming from the melt point
    rw = wings[-1]['root']
    mx, my = rig.CX + rig.S * rw[0], rig.CY - rig.S * rw[1]
    for j in range(26):
        life = (t / PERIOD * 4 + j / 26.0) % 1.0
        dur = PERIOD / 4
        rel = (Dt - drift(t - life * dur)) * 0.9
        x = mx + 70 * np.sin(j * 2.1) * life + 10 * np.sin(j)
        y = my - rel * 0.8 - 20 * life + 8 * np.cos(j * 1.3)
        gx, gy = int(x // 4), int(y // 4)
        if 0 <= gx < near.shape[1] and 0 <= gy < near.shape[0]:
            a = (1 - life) * (0.3 + 0.7 * melt)
            hot[gy, gx] = max(hot[gy, gx], a)
    return near, fg, hot


# ---------------------------------------------------------------- wind streaks (mid plane)
_sr = np.random.default_rng(17)
NS = 70
S_X = _sr.uniform(0, W, NS); S_Y = _sr.uniform(0, CLOUD_PERIOD, NS)
S_L = _sr.integers(3, 9, NS); S_B = _sr.uniform(0.3, 1.0, NS); S_PAR = _sr.uniform(0.5, 1.2, NS)


def paint_streaks(canvas, t, cell=5):
    """dim vertical dashes that stream past: they rise while he 'falls' and sink when he 'rises'"""
    Dt = drift(t)
    v = velocity(t)
    stretch = np.clip(abs(v) / 120.0, 0.25, 1.6)
    for x, y0, L, b, par in zip(S_X, S_Y, S_L, S_B, S_PAR):
        y = (y0 - Dt * par) % CLOUD_PERIOD * (H / CLOUD_PERIOD)
        n = max(1, int(L * stretch))
        gx = int(x // cell)
        for k in range(n):
            gy = int(y // cell) + (k if v > 0 else -k)
            if 0 <= gy < H // cell:
                a = b * (1 - k / (n + 1))
                col = BG_PAL[2] * a * 0.55 if k == 0 else BG_PAL[1] * a * 1.2
                canvas[gy * cell:gy * cell + cell - 1, gx * cell:gx * cell + cell - 1] = np.maximum(
                    canvas[gy * cell:gy * cell + cell - 1, gx * cell:gx * cell + cell - 1], col)


# ---------------------------------------------------------------- stars
def draw_stars(canvas, t, dim=1.0):
    xs, ys, b, big, ph, m = bg.STARS
    tw = 0.65 + 0.35 * np.sin(TAU * m * t / PERIOD + ph)
    v = np.clip(b * tw * dim, 0, 1)
    xi = xs.astype(int); yi = ys.astype(int)
    for x, y, vv, bb in zip(xi, yi, v, b):
        c = np.array([255, 246, 230]) * vv
        canvas[y, x] = np.maximum(canvas[y, x], c)
        if bb > 0.6:
            canvas[y:y + 2, x:x + 2] = np.maximum(canvas[y:y + 2, x:x + 2], c)


def twinkle_layer(t):
    """4-point twinkle stars as an additive float layer"""
    lay = np.zeros((H, W))
    xs, ys, b, big, ph, m = bg.STARS
    for x, y, p, mm in zip(xs[big], ys[big], ph[big], m[big]):
        s = 0.5 + 0.5 * np.sin(TAU * mm * t / PERIOD + p)
        s = s ** 3
        L = int(6 + 16 * s)
        xi, yi = int(x), int(y)
        for d in range(-L, L + 1):
            a = (1 - abs(d) / (L + 1)) ** 2 * (0.4 + 0.6 * s)
            if 0 <= xi + d < W: lay[yi, xi + d] = max(lay[yi, xi + d], a)
            if 0 <= yi + d < H: lay[yi + d, xi] = max(lay[yi + d, xi], a)
        lay[max(yi - 1, 0):yi + 2, max(xi - 1, 0):xi + 2] = 1.0
    return lay


# ---------------------------------------------------------------- figure
FCELL = 3


def figure_cells(gb, melt):
    """resample the 2px G-buffer shading onto the 3px figure cell grid"""
    lum2 = gb['lum'].astype(np.float64) if 'lum' in gb else figure.shade(gb)
    hit = (gb['mat'] >= 0).astype(float)
    dep = gb['depth'].astype(np.float64)
    dcue = np.where(gb['mat'] >= 0, np.clip(0.85 + 0.6 * (dep + 0.1), 0.65, 1.05), 0)
    lum2 = lum2 * dcue
    # local contrast (engraver's edge emphasis), normalised blur so silhouettes do not darken
    from scipy.ndimage import gaussian_filter as gf
    bl = gf(lum2 * hit, 5.0) / np.maximum(gf(hit, 5.0), 1e-3)
    lum2 = np.where(hit > 0, lum2 + 0.7 * (lum2 - bl), 0)
    gh, gw = H // FCELL, W // FCELL
    f = (gh / lum2.shape[0], gw / lum2.shape[1])
    l3 = np.clip(zoom(lum2, f, order=1), 0, None)
    cov = np.clip(zoom(hit, f, order=1), 0, 1)
    wax = zoom((gb['mat'] == rig.M_WAX).astype(float), f, order=1)
    return l3, cov, wax


def tone_fig(l4, cov):
    v = np.clip(l4 / np.maximum(cov, 1e-3), 0, 1.4)
    v = np.clip((v - 0.08) * 1.22, 0, 1.3) + 0.02
    return np.where(cov > 0.3, v, 0) * np.clip(cov * 1.6, 0, 1)


def compose(t, gb, info, phase):
    """phase: dict with 'melt' (0..1), 'flare' (0..1) story intensities"""
    melt = phase.get('melt', 0.0); flare = phase.get('flare', 0.0)
    canvas = np.zeros((H, W, 3))
    draw_stars(canvas, t)
    # --- figure cells & keyline
    l4, cov, wax = figure_cells(gb, melt)
    fig_mask = cov > 0.3
    key4 = binary_dilation(fig_mask, iterations=2)
    keypx = np.repeat(np.repeat(key4, FCELL, 0), FCELL, 1)[:H, :W]
    # --- sun plane (6px)
    sl, shot = bg.sun_field(6, t, flare)
    sl, Bm = dither(sl, 6, t, 0.03, seed=1)
    sidx = engrave(sl * 0.85, Bm)
    sun_col = BG_PAL[sidx]
    hotm = (shot > 0.12) & (sidx >= 2) & (np.random.default_rng(int(t * 30) + 99).random(sidx.shape) < 0.25 + 0.75 * flare)
    sun_col[hotm] = HOT
    paint(canvas, sidx, BG_PAL, 6, gap=1, colors=sun_col)
    # --- sea plane (6px)
    se = bg.sea_field(6, t, drift(t))
    se, Bm = dither(se, 6, t, 0.03, seed=2, ox=1)
    paint(canvas, engrave(se * 0.7, Bm), BG_PAL, 6, gap=1)
    # --- clouds (5px)
    paint_streaks(canvas, t)
    # keyline: black gap around figure
    canvas[keypx] = 0
    # --- figure (4px)
    fl = tone_fig(l4, cov)
    near, fgp, phot = particles(t, info, melt)
    fl, Bm = dither(fl, FCELL, t, 0.03, seed=4)
    fidx = engrave(fl, Bm)
    fcol = FIG_PAL[fidx]
    # melting wax glows white-hot
    hw = (wax > 0.25) & (fidx >= 2) & (np.random.default_rng(int(t * 30)).random(wax.shape) < 0.35 + 0.65 * melt)
    fcol[hw] = FIG_PAL[3] * (1 - melt) + HOT * melt
    gh, gw = fidx.shape
    paint(canvas, fidx, FIG_PAL, FCELL, gap=0, colors=fcol)
    # --- near particles (4px)
    near, Bm = dither(near, 4, t, 0.02, seed=5)
    nidx = engrave(near, Bm)
    paint(canvas, nidx, FIG_PAL, 4, gap=1)
    hidx = (phot > 0.15).astype(np.int16)
    paint(canvas, hidx * 3, FIG_PAL, 4, gap=1, colors=np.broadcast_to(HOT, hidx.shape + (3,)).copy())
    # --- foreground defocused feathers (8px, dimmer)
    fgp, Bm = dither(fgp, 8, t, 0.0, seed=6)
    paint(canvas, quantize(fgp * 0.9, Bm, 4), BG_PAL, 8, gap=2)
    # --- glow: white-hot accents + twinkles
    hotpx = np.all(canvas > 234, axis=2).astype(float)
    glow = gaussian_filter(hotpx, 6) * 1.6 + gaussian_filter(hotpx, 18) * 1.2
    tw = twinkle_layer(t) * (1 - keypx)
    tw_g = gaussian_filter(tw, 2.0) * 0.6
    canvas += (glow[..., None] * np.array([255, 196, 110]) * 0.5)
    canvas += (np.maximum(tw, tw_g)[..., None] * np.array([255, 244, 225]))
    return np.clip(canvas, 0, 255).astype(np.uint8), dict(fig_mask=fig_mask)
