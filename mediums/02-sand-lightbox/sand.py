"""Sand animation on a backlit glass table -- 02-sand-lightbox.

Every grain of sand is a particle.  The picture is the optical depth of the
grains splatted onto the glass, lit from below by a warm light table and seen
through a (simulated) video camera.  All changes to the picture are made by
moving grains: finger strokes push them aside, the beam's palm-edge ploughs
them into a bank, a fist sprinkles new grains, and the sand fish carry their
own grains away as they fly.

usage:  python sand.py still FRAME OUT.png
        python sand.py video OUT.mp4
"""
import sys, time, math
import numpy as np
from numba import njit
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

W, H = 1080, 1920
FPS, NF = 30, 150
HORIZON = 1080.0
LAMP = (790.0, 528.0)
BEAM_W = math.radians(11.0)
TH0, TH1 = math.radians(34.0), math.radians(70.0)
SPR_LAG = math.radians(0.0)
F_START, F_END = 6, 86
RNG = np.random.default_rng(7)

# ----------------------------------------------------------------------------
# noise helpers


def smooth_noise(h, w, sy, sx, seed):
    r = np.random.default_rng(seed)
    gh, gw = int(h / sy) + 4, int(w / sx) + 4
    g = r.standard_normal((gh, gw)).astype(np.float32)
    up = ndi.zoom(g, (sy, sx), order=3)[:h, :w]
    up -= up.mean()
    return up / (up.std() + 1e-6)


def fbm(h, w, seed, octs):
    out = np.zeros((h, w), np.float32)
    for i, (s, a) in enumerate(octs):
        out += a * smooth_noise(h, w, s, s, seed * 31 + i)
    return out


def theta_lead(f):
    if f <= F_START:
        return TH0
    if f >= F_END:
        return TH1
    s = (f - F_START) / (F_END - F_START)
    s = 0.5 - 0.5 * math.cos(math.pi * s)
    return TH0 + (TH1 - TH0) * s


def theta_spr(f):
    return theta_lead(f) - BEAM_W - SPR_LAG

# ----------------------------------------------------------------------------
# particle store

CAP = 14_000_000
px = np.zeros(CAP, np.float32)
py = np.zeros(CAP, np.float32)
pw = np.zeros(CAP, np.float32)
lab = np.full(CAP, -1, np.int8)       # -1 dead, 0 sky, 1 sea, 2 solid, 3 static, 4 dust, 5 fish
cnt = np.zeros(CAP, np.int8)
thr = np.zeros(CAP, np.int8)
appear = np.zeros(CAP, np.int16)
nearf = np.zeros(CAP, np.int8)
NUSED = 0


def add(xs, ys, ws, labs, app=None):
    global NUSED
    n = len(xs)
    s = slice(NUSED, NUSED + n)
    px[s] = xs; py[s] = ys; pw[s] = ws; lab[s] = labs
    cnt[s] = 0
    thr[s] = RNG.integers(2, 11, n)
    appear[s] = 0 if app is None else app
    NUSED += n


def grain_weights(n, tg):
    sig = 0.5
    w = RNG.lognormal(0.0, sig, n).astype(np.float32) / math.exp(sig * sig / 2)
    big = RNG.random(n) < 0.03
    w[big] *= 2.2
    return w * tg


def particles_from_density(D, labmap):
    """Poisson-sample grains from an optical-depth map."""
    tg = np.clip(0.5 + 0.25 * (D - 2.5), 0.5, 1.6).astype(np.float32)
    lam = D / tg
    n = RNG.poisson(lam).astype(np.int32)
    yy, xx = np.nonzero(n)
    reps = n[yy, xx]
    xs = np.repeat(xx, reps).astype(np.float32) + RNG.random(reps.sum(), np.float32)
    ys = np.repeat(yy, reps).astype(np.float32) + RNG.random(reps.sum(), np.float32)
    t = np.repeat(tg[yy, xx], reps)
    labs = np.repeat(labmap[yy, xx], reps)
    add(xs, ys, grain_weights(len(xs), t), labs)

# ----------------------------------------------------------------------------
# numba kernels


@njit(cache=True)
def k_push(px, py, lab, n, pts, rad, labmask, leave, rimk, seed):
    """Drag a fingertip along pts: grains inside the tip are pushed out of it."""
    np.random.seed(seed)
    m = pts.shape[0]
    rmax = rad.max()
    x0 = pts[:, 0].min() - rmax - 2; x1 = pts[:, 0].max() + rmax + 2
    y0 = pts[:, 1].min() - rmax - 2; y1 = pts[:, 1].max() + rmax + 2
    for i in range(n):
        L = lab[i]
        if L < 0 or ((labmask >> L) & 1) == 0:
            continue
        x = px[i]; y = py[i]
        if x < x0 or x > x1 or y < y0 or y > y1:
            continue
        for j in range(m):
            R = rad[j]
            dx = x - pts[j, 0]; dy = y - pts[j, 1]
            d2 = dx * dx + dy * dy
            if d2 < R * R:
                if np.random.random() < leave:
                    break
                d = math.sqrt(d2)
                if d < 1e-3:
                    a = np.random.random() * 6.2831853
                    dx = math.cos(a); dy = math.sin(a); d = 1.0
                nd = R + (rimk * R + 0.6) * (-math.log(np.random.random() + 1e-9))
                x = pts[j, 0] + dx / d * nd
                y = pts[j, 1] + dy / d * nd
        px[i] = x; py[i] = y


@njit(cache=True)
def k_push_idx(px, py, idx, pts, rad, leave, rimk, seed):
    np.random.seed(seed)
    m = pts.shape[0]
    for k in range(idx.shape[0]):
        i = idx[k]
        x = px[i]; y = py[i]
        for j in range(m):
            R = rad[j]
            dx = x - pts[j, 0]; dy = y - pts[j, 1]
            d2 = dx * dx + dy * dy
            if d2 < R * R:
                if np.random.random() < leave:
                    break
                d = math.sqrt(d2)
                if d < 1e-3:
                    a = np.random.random() * 6.2831853
                    dx = math.cos(a); dy = math.sin(a); d = 1.0
                nd = R + (rimk * R + 0.6) * (-math.log(np.random.random() + 1e-9))
                x = pts[j, 0] + dx / d * nd
                y = pts[j, 1] + dy / d * nd
        px[i] = x; py[i] = y


@njit(cache=True)
def k_plough(px, py, lab, cnt, thr, nearf, n, lx, ly, th_cur, width, rmin,
             edge_off, scale, rtab, seed):
    """The palm edge of the beam: grains inside the wedge are shoved ahead of
    the leading edge into a bank; some are left as arc-shaped residue, some are
    scooped up by the hand (they come back later as the sprinkle)."""
    np.random.seed(seed)
    ne = edge_off.shape[0]
    for i in range(n):
        L = lab[i]
        if L != 0 and L != 1:
            continue
        dx = px[i] - lx; dy = py[i] - ly
        r = math.sqrt(dx * dx + dy * dy)
        if r < rmin:
            continue
        th = math.atan2(dy, -dx)
        ri = int(r)
        if ri >= ne:
            ri = ne - 1
        te = th_cur + edge_off[ri] / r
        if th <= te and th > te - width:
            ti = int(th * 400.0)
            if ti < 0:
                ti = 0
            if ti >= rtab.shape[1]:
                ti = rtab.shape[1] - 1
            q = rtab[ri, ti] - 0.7
            pres = 0.003 + (0.035 * q if q > 0 else 0.0)
            if nearf[i] == 1:
                pres = 0.12
            if np.random.random() < pres:
                lab[i] = 3
                px[i] += (np.random.random() - 0.5) * 1.5
                continue
            c = cnt[i] + 1
            cnt[i] = c
            if c > thr[i]:
                lab[i] = -1
                continue
            d = 0.4 + scale * (-math.log(np.random.random() + 1e-9))
            tn = te + d / r
            rr = r + (np.random.random() - 0.5) * 1.2
            px[i] = lx - rr * math.cos(tn)
            py[i] = ly + rr * math.sin(tn)


@njit(cache=True)
def k_splat(px, py, pw, lab, appear, n, f, tau, skipmask=0):
    h, w = tau.shape
    for i in range(n):
        if lab[i] < 0 or appear[i] > f or ((skipmask >> lab[i]) & 1) == 1:
            continue
        x = px[i] - 0.5; y = py[i] - 0.5
        ix = int(math.floor(x)); iy = int(math.floor(y))
        if ix < 0 or iy < 0 or ix >= w - 1 or iy >= h - 1:
            continue
        fx = x - ix; fy = y - iy
        a = pw[i]
        tau[iy, ix] += a * (1 - fx) * (1 - fy)
        tau[iy, ix + 1] += a * fx * (1 - fy)
        tau[iy + 1, ix] += a * (1 - fx) * fy
        tau[iy + 1, ix + 1] += a * fx * fy


@njit(cache=True)
def k_fish(px, py, lab, fidx, ffish, flu, flv, fpart, fedge, flag, n, poses, f, mir,
           wru, wrv, pru, prv, tru, drop_k, jit, seed):
    """Move every fish grain with its fish.  Each grain follows the pose of a
    slightly earlier frame (edge grains lag most), so the silhouette drags a
    little and sheds grains like sand being slid across glass."""
    np.random.seed(seed)
    for k in range(n):
        i = fidx[k]
        if lab[i] != 5:
            continue
        fi = ffish[k]
        if poses[f, fi, 7] > 0.0:
            p = 0.0004 + drop_k * fedge[k] * fedge[k]
            if np.random.random() < p:
                lab[i] = 3          # grain shed: it stays where it is
                continue
            flu[k] += (np.random.random() - 0.5) * jit
            flv[k] += (np.random.random() - 0.5) * jit
        g = f - flag[k]
        if g < 0.0:
            g = 0.0
        g0 = int(g)
        if g0 >= f:
            g0 = f
        g1 = g0 + 1 if g0 < f else g0
        al = g - g0
        q = np.empty(7)
        for c in range(7):
            q[c] = poses[g0, fi, c] * (1.0 - al) + poses[g1, fi, c] * al
        u = flu[k]; v = flv[k]
        pt = fpart[k]
        if pt == 1:
            a = q[3]; s = q[4]
            du = u - wru[fi]; dv = v - wrv[fi]
            ca = math.cos(a); sa = math.sin(a)
            u = wru[fi] + (ca * du - sa * dv) * s
            v = wrv[fi] + (sa * du + ca * dv) * s
        elif pt == 2:
            a = q[5]
            du = u - pru[fi]; dv = v - prv[fi]
            ca = math.cos(a); sa = math.sin(a)
            u = pru[fi] + ca * du - sa * dv
            v = prv[fi] + sa * du + ca * dv
        elif pt == 3:
            a = q[6]
            du = u - tru[fi]; dv = v
            ca = math.cos(a); sa = math.sin(a)
            u = tru[fi] + ca * du - sa * dv
            v = sa * du + ca * dv
        c = math.cos(q[2]); s_ = math.sin(q[2])
        # e_u = (c, s), e_v = (-s, c): v is 'up' for a left-heading fish
        v = v * mir[fi]
        px[i] = q[0] + u * c - v * s_
        py[i] = q[1] + u * s_ + v * c


# ----------------------------------------------------------------------------
# scene construction


def polyline(pts, step=1.5):
    pts = np.asarray(pts, np.float64)
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        L = np.hypot(*(b - a))
        k = max(1, int(L / step))
        for t in range(1, k + 1):
            out.append(a + (b - a) * t / k)
    return np.array(out, np.float32)


def catmull(pts, step=1.5):
    p = np.asarray(pts, np.float64)
    p = np.vstack([p[0], p, p[-1]])
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        L = np.hypot(*(c - b))
        k = max(2, int(L / step))
        for t in np.linspace(0, 1, k, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3))
    out.append(p[-2])
    return np.array(out, np.float32)


SEED = [1000]


def stroke(pts, R, labs=(0, 1), leave=0.035, rimk=0.3, smooth=True):
    pts = catmull(pts) if smooth and len(pts) > 2 else polyline(pts)
    if np.isscalar(R):
        rad = np.full(len(pts), R, np.float32)
    else:
        rad = np.interp(np.linspace(0, 1, len(pts)), np.linspace(0, 1, len(R)), R).astype(np.float32)
    mask = 0
    for L in labs:
        mask |= 1 << L
    SEED[0] += 1
    k_push(px, py, lab, NUSED, pts, rad, mask, leave, rimk, SEED[0])


def poly_mask(polys, ss=2):
    im = Image.new('L', (W * ss, H * ss), 0)
    d = ImageDraw.Draw(im)
    for p in polys:
        d.polygon([(x * ss, y * ss) for x, y in p], fill=255)
    a = np.asarray(im, np.float32) / 255.0
    return a.reshape(H, ss, W, ss).mean(axis=(1, 3))


def warp(a, amp, scale, seed):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    wx = smooth_noise(H, W, scale, scale, seed) * amp
    wy = smooth_noise(H, W, scale, scale, seed + 1) * amp
    wx += smooth_noise(H, W, scale / 4, scale / 4, seed + 2) * amp * 0.35
    wy += smooth_noise(H, W, scale / 4, scale / 4, seed + 3) * amp * 0.35
    return ndi.map_coordinates(a, [yy + wy, xx + wx], order=1, mode='nearest').astype(np.float32)


CLIFF_EDGE = [(1090, 862), (1040, 866), (990, 874), (950, 880), (900, 884), (860, 888), (820, 896),
              (760, 899), (720, 903), (690, 910), (668, 924), (652, 948), (641, 984), (633, 1020),
              (618, 1052), (606, 1080), (614, 1112), (598, 1150), (594, 1200), (606, 1250),
              (588, 1310), (585, 1380), (603, 1430), (592, 1500), (600, 1570), (618, 1620),
              (606, 1700), (622, 1780), (614, 1860), (628, 1930)]


def lighthouse_polys():
    cx = LAMP[0]
    P = []
    # tower (tapered)
    P.append([(cx - 52, 906), (cx + 52, 906), (cx + 33, 580), (cx - 33, 580)])
    # gallery
    P.append([(cx - 50, 562), (cx + 50, 562), (cx + 47, 580), (cx - 47, 580)])
    # lantern cage (cleared later)
    P.append([(cx - 28, 500), (cx + 28, 500), (cx + 28, 562), (cx - 28, 562)])
    # dome
    dome = [(cx + 34 * math.cos(a), 502 - 30 * math.sin(a)) for a in np.linspace(0, math.pi, 30)]
    P.append(dome)
    # finial
    P.append([(cx - 3, 474), (cx + 3, 474), (cx + 2, 448), (cx - 2, 448)])
    # cottage
    P.append([(870, 892), (990, 888), (990, 836), (870, 840)])
    P.append([(860, 842), (998, 838), (955, 800), (905, 802)])
    P.append([(962, 820), (976, 820), (976, 790), (962, 790)])
    return P


def wobbly_ring(c, R0, a0, a1, n, rng, wob=2.5):
    ph = rng.random(3) * 6.28
    pts = []
    for a in np.linspace(a0, a1, n):
        r_ = R0 + wob * (math.sin(3 * a + ph[0]) + 0.5 * math.sin(7 * a + ph[1]))
        pts.append((c[0] + r_ * math.cos(a), c[1] + r_ * math.sin(a)))
    return pts


def area_path(x0, y0, x1, y1, R):
    """zig-zag fingertip path that clears a small rectangle"""
    pts = []
    y = y0
    k = 0
    while y <= y1 + 0.01:
        pts += [(x0, y), (x1, y)] if k % 2 == 0 else [(x1, y), (x0, y)]
        y += R * 0.9
        k += 1
    return pts


def build_scene():
    t0 = time.time()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # ---------------- sky ----------------
    s = np.clip((HORIZON - yy) / HORIZON, 0, 1)
    sky = 2.0 + 6.0 * s ** 1.35
    moon = (300.0, 360.0)
    dm = np.hypot(xx - moon[0], yy - moon[1])
    sky *= 1 - 0.32 * np.exp(-(dm / 240.0) ** 2)
    dl = np.hypot(xx - LAMP[0], (yy - LAMP[1]) * 1.1)
    sky *= 1 - 0.55 * np.exp(-(dl / 95.0) ** 2) - 0.2 * np.exp(-(dl / 220.0) ** 2)
    # palm-spread texture: the sky was laid with circling palm smears
    tex = np.zeros((H, W), np.float32)
    for (cx_, cy_, sc, amp) in [(150, 900, 1.0, 1.0), (900, 250, 1.0, 0.8), (-200, 300, 1.0, 0.7)]:
        rr_ = np.hypot(xx - cx_, yy - cy_)
        aa_ = np.arctan2(yy - cy_, xx - cx_)
        tab = smooth_noise(700, 900, 2.2, 30.0, int(cx_ + cy_) % 997)
        ri_ = np.clip(rr_ / 4.0, 0, 699)
        ai_ = (aa_ + math.pi) / (2 * math.pi) * 899
        tex += amp * ndi.map_coordinates(tab, [ri_, ai_], order=1)
    clump = fbm(H, W, 41, [(2.5, 1.0), (6, 0.7), (16, 0.6)])
    sky *= 1 + 0.06 * tex + 0.10 * fbm(H, W, 3, [(140, 1.0), (45, 0.5)]) + 0.08 * clump
    # ---------------- sea ----------------
    t = np.clip((yy - HORIZON) / (H - HORIZON), 0, 1)
    sea = 3.6 + 1.6 * t
    sea *= 1 + 0.08 * smooth_noise(H, W, 5, 110, 12) + 0.06 * fbm(H, W, 4, [(80, 1.0), (20, 0.4)]) + 0.07 * clump
    hz = np.clip((yy - HORIZON) / 1.5 + 0.5, 0, 1)
    D = sky * (1 - hz) + sea * hz
    # ---------------- cliff and lighthouse ----------------
    cliff_poly = CLIFF_EDGE + [(1090, 1930)]
    cm = poly_mask([cliff_poly])
    cm = warp(cm, 6.0, 50, 21)
    cm = ndi.gaussian_filter(cm, 1.4)
    lh = poly_mask(lighthouse_polys(), ss=3)
    lh = warp(lh, 1.2, 18, 45)          # drawn by hand: edges not ruler-straight
    lh = ndi.gaussian_filter(lh, 0.7)
    solid = np.maximum(cm, lh)
    D_solid = 7.0 * (1 + 0.05 * fbm(H, W, 5, [(30, 1.0)]))
    # rock ledges: sand thinned just under each ledge line so the rock catches light
    rs = np.random.default_rng(23)
    ledges = []
    for i in range(16):
        x0 = 640 + rs.random() * 380
        y0 = 950 + i * 60 + rs.normal() * 18
        slope = 0.18 + 0.25 * rs.random()
        xa, xb = x0 - 40 - 120 * rs.random(), x0 + 60 + 200 * rs.random()
        ledges.append((x0, y0, slope, xa, xb))
    lit = np.zeros((H, W), np.float32)
    nz = smooth_noise(H, W, 12, 12, 24)
    for (x0, y0, slope, xa, xb) in ledges:
        d = yy - (y0 + slope * (xx - x0) + 4 * nz)
        seg = np.clip((xx - xa) / 30, 0, 1) * np.clip((xb - xx) / 30, 0, 1)
        lit = np.maximum(lit, np.where(d > 0, np.exp(-np.clip(d, 0, None) / 20.0), 0) * seg * (d < 90))
    lit = warp(lit, 3.0, 25, 25) * np.clip(0.7 + 0.5 * fbm(H, W, 26, [(10, 1.0), (30, 0.6)]), 0, 1)
    D_solid = D_solid * (1 - 0.62 * lit * cm)
    # stripes on the tower: lighter brushed bands
    band = ((yy > 640) & (yy < 690)) | ((yy > 760) & (yy < 810))
    band = warp(band.astype(np.float32), 1.5, 20, 44)
    band = ndi.gaussian_filter(band, 1.8)
    D_solid = D_solid * (1 - 0.6 * band * lh)
    Dfin = D * (1 - solid) + D_solid * solid
    halo = ndi.gaussian_filter(solid, 7) - solid
    Dfin += np.clip(halo, 0, 1) * 1.2
    labmap = np.where(yy < HORIZON, 0, 1).astype(np.int8)
    labmap[solid > 0.5] = 2
    # scattered stray grains on the whole glass
    Dfin += 0.006 + 0.004 * np.clip(fbm(H, W, 6, [(200, 1.0)]), 0, None)
    particles_from_density(Dfin.astype(np.float32), labmap)
    print('grains after fill', NUSED, round(time.time() - t0, 1), flush=True)

    sky_target = (sky * (1 - hz)).astype(np.float32)
    low = 1.0 + 1.2 * t ** 1.2
    low *= 1 + 0.25 * fbm(H, W, 31, [(160, 1.0), (50, 0.5)]) + 0.10 * smooth_noise(H, W, 4, 60, 32) + 0.12 * clump
    wsk = np.clip((yy - HORIZON + 25 * smooth_noise(H, W, 30, 30, 35)) / 30.0 + 0.5, 0, 1)
    newsky = (sky * (1 - wsk) + low * wsk).astype(np.float32)
    newsky *= (1 - np.clip(solid * 1.5, 0, 1))
    newsky = np.clip(newsky, 0, None)

    # ---------------- finger work ----------------
    r = np.random.default_rng(5)
    # moon: fingertip spiral clears the disc, pushing sand into a rim
    sp = []
    for tt in np.linspace(0, 1, 900):
        rr = 4 + 70 * tt
        a = tt * 2 * math.pi * 9
        sp.append((moon[0] + rr * math.cos(a), moon[1] + rr * math.sin(a)))
    stroke(sp, 11.0, labs=(0,), leave=0.015, smooth=False)
    # maria: a few soft dabs of thin sand dropped back into the disc
    for (mx, my, mr, md) in [(-22, -18, 26, 0.55), (14, -30, 18, 0.45), (24, 12, 22, 0.5), (-10, 26, 14, 0.4),
                             (-34, 8, 12, 0.35), (36, -6, 10, 0.3)]:
        n = int(mr * mr * 3.14 * md / 0.45 * 1.4)
        a = r.random(n) * 2 * math.pi
        rr = mr * np.sqrt(r.random(n)) * (1 + 0.25 * np.sin(3 * a + mx))
        cxs = moon[0] + mx + rr * np.cos(a); cys = moon[1] + my + rr * np.sin(a)
        keep = (np.hypot(cxs - moon[0], cys - moon[1]) < 76) & (r.random(n) < np.exp(-(rr / mr) ** 2 * 1.2))
        add(cxs[keep].astype(np.float32), cys[keep].astype(np.float32),
            grain_weights(keep.sum(), 0.45), np.full(keep.sum(), 0, np.int8))
    for (mx, my, R) in [(-20, -16, 4.5), (20, 14, 3.5), (8, 40, 3.0), (-40, 20, 2.5)]:   # crater pokes
        stroke([(moon[0] + mx, moon[1] + my), (moon[0] + mx + 0.5, moon[1] + my)], R, labs=(0,), leave=0.01, smooth=False)
    # halo rings, hand drawn: wobbly, pressure varying, not closed
    ring = wobbly_ring(moon, 120, 0.5, 0.5 + 2 * math.pi * 0.86, 120, r, 2.5)
    stroke(ring, [0.5, 2.0, 2.6, 1.8, 2.4, 1.2, 0.4], labs=(0,), leave=0.12)
    ring = wobbly_ring(moon, 158, 2.2, 2.2 + 2 * math.pi * 0.55, 90, r, 3.5)
    stroke(ring, [0.3, 1.3, 1.6, 1.0, 0.3], labs=(0,), leave=0.3)
    # cloud wisps: two or three fingers dragged together, tapering, soft
    for (x0, y0, L, R, bend) in [(10, 570, 420, 7, -30), (560, 290, 330, 6, 20), (70, 690, 280, 5, -15),
                                 (120, 228, 240, 4, 12), (470, 770, 170, 4, -10)]:
        for k in range(3):
            off = (k - 1) * R * 1.9 + r.normal() * 1.5
            Lk = L * (0.75 + 0.3 * r.random())
            xs0 = x0 + r.normal() * 15
            pts = [(xs0 + Lk * u, y0 + off + bend * math.sin(u * math.pi) - 14 * u + 4 * math.sin(u * 9 + k))
                   for u in np.linspace(0, 1, 9)]
            Rk = R * (1.0 - 0.3 * k * r.random())
            stroke(pts, [0.2 * Rk, 0.8 * Rk, Rk, 0.9 * Rk, 0.6 * Rk, 0.2 * Rk], labs=(0,), leave=0.32, rimk=0.6)
    # stars
    stars = []
    for _ in range(95):
        x, y = r.random() * W, r.random() * 990
        if np.hypot(x - moon[0], y - moon[1]) < 180 or (x > 650 and y > 380) or (abs(x - LAMP[0]) < 70 and y > 420):
            continue
        stars.append((x, y))
    for (x, y) in stars:
        R = float(r.choice([1.3, 1.8, 2.4, 3.0, 4.2], p=[0.32, 0.3, 0.2, 0.12, 0.06]))
        stroke([(x, y), (x + 0.5, y + 0.3)], R, labs=(0,), leave=0.01, smooth=False)
        if R > 3.5:
            ang0 = r.random() * 0.5
            for ang in (ang0, ang0 + math.pi / 2):
                L = 10 + 8 * r.random()
                stroke([(x - L * math.cos(ang), y - L * math.sin(ang)),
                        (x + L * math.cos(ang), y + L * math.sin(ang))], [0.3, 1.0, 0.3], labs=(0,), leave=0.05)
    # horizon: a fine nail line catching the light
    hpts = [(x, HORIZON + 1.0 + 0.6 * math.sin(x * 0.02)) for x in np.linspace(-5, 640, 20)]
    stroke(hpts, [0.6, 1.2, 1.4, 1.0, 0.7], labs=(1,), leave=0.15)
    # sea: rows of wavelets drawn with a fingertip, perspective spacing
    y = HORIZON + 7
    while y < H + 10:
        depth = (y - HORIZON) / (H - HORIZON)
        R = 0.9 + 4.0 * depth ** 1.2
        x = -40 + r.random() * 60
        while x < 660:
            L = (30 + 240 * depth) * (0.4 + r.random())
            gap = (14 + 90 * depth) * (0.3 + r.random())
            amp = 1.0 + 5 * depth
            nseg = max(3, int(L / 25))
            ph = r.random() * 6
            pts = [(x + L * u, y + amp * math.sin(ph + u * 3.0) + r.normal() * 0.6 * depth)
                   for u in np.linspace(0, 1, nseg)]
            Rs = [R * 0.3, R * (0.7 + 0.5 * r.random()), R * 0.9, R * 0.25]
            stroke(pts, Rs, labs=(1,), leave=0.03, rimk=0.35)
            x += L + gap
        y += 7 + 0.075 * (y - HORIZON) + r.random() * 3
    # moon's reflection: a column of broken bright dashes
    for i in range(26):
        depth = i / 26
        yy0 = HORIZON + 12 + 650 * depth ** 1.3
        hw = 18 + 70 * depth
        for j in range(2):
            cx = moon[0] + r.normal() * hw * 0.5
            L = hw * (0.4 + 0.8 * r.random())
            stroke([(cx - L / 2, yy0), (cx + L / 2, yy0 + r.normal())], [0.6, 1.5 + 4 * depth, 0.8], labs=(1,), leave=0.03)
    # surf at the cliff foot: clustered fingertip dabs and short broken curls
    ey = np.array([p[1] for p in CLIFF_EDGE]); ex = np.array([p[0] for p in CLIFF_EDGE])
    for i in range(140):
        yb = 1095 + r.random() * 830
        depth = (yb - HORIZON) / (H - HORIZON)
        xb = np.interp(yb, ey, ex) - 4 - abs(r.normal()) * (8 + 26 * depth)
        R = (0.8 + 2.2 * depth) * (0.6 + 0.8 * r.random())
        stroke([(xb, yb), (xb - 1 - 3 * r.random(), yb + r.normal())], R, labs=(1,), leave=0.05, smooth=False)
    for i in range(16):
        yb = 1110 + i * 50 + r.random() * 25
        depth = (yb - HORIZON) / (H - HORIZON)
        xb = np.interp(yb, ey, ex) - 6
        L = 25 + 60 * depth
        pts = [(xb - L * u, yb + 6 * depth * math.sin(u * 4 + i) - 4 * u) for u in np.linspace(0, 1, 6)]
        stroke(pts, [0.4, 1.4 + 2 * depth, 1.0, 0.3], labs=(1,), leave=0.06)
    print('sea done', round(time.time() - t0, 1), flush=True)
    # cliff: a nail line along the lip of each ledge
    for (x0, y0, slope, xa, xb) in ledges:
        xs_ = np.linspace(xa + 15, xb - 15, 8)
        pts = [(x, y0 + slope * (x - x0) + r.normal() * 1.2) for x in xs_]
        stroke(pts, [0.3, 1.6, 2.0, 1.4, 1.8, 0.9, 0.3], labs=(2,), leave=0.08, rimk=0.3)
    for i in range(18):
        x0 = 640 + r.random() * 430
        y0 = 930 + r.random() * 980
        L = 20 + 70 * r.random()
        a = math.radians(10 + 25 * r.random())
        pts = [(x0 + L * u * math.cos(a), y0 + L * u * math.sin(a) + 2 * math.sin(u * 8)) for u in np.linspace(0, 1, 5)]
        stroke(pts, [0.3, 0.8 + 0.5 * r.random(), 0.3], labs=(2,), leave=0.1)
    for i in range(12):  # vertical cracks
        x0 = 660 + r.random() * 400; y0 = 1000 + r.random() * 800
        pts = [(x0 + 6 * math.sin(u * 5) + 4 * u, y0 + 90 * u) for u in np.linspace(0, 1, 6)]
        stroke(pts, [0.4, 1.3, 0.9, 0.3], labs=(2,), leave=0.06)
    # grass tufts on the cliff top: quick upward flicks that drag sand out of the edge
    for i in range(70):
        x0 = 650 + r.random() * 430
        if abs(x0 - LAMP[0]) < 60 or 860 < x0 < 1000:
            continue
        ytop = np.interp(x0, ex[::-1], ey[::-1]) if False else None
        # top edge height: from the polygon's top run
        tx = np.array([p[0] for p in CLIFF_EDGE[:12]])[::-1]; ty = np.array([p[1] for p in CLIFF_EDGE[:12]])[::-1]
        ytop = float(np.interp(x0, tx, ty))
        L = 8 + 14 * r.random()
        lean = r.normal() * 0.5 - 0.25
        pts = [(x0, ytop + 6), (x0 + lean * L * 0.5, ytop - L * 0.4), (x0 + lean * L, ytop - L)]
        stroke(pts, [1.6, 1.0, 0.4], labs=(2,), leave=0.02, rimk=0.15)
    # lighthouse: lantern glass cleared, two thin mullions kept; door, windows, cottage
    cx = LAMP[0]
    inl = (lab[:NUSED] == 2) & (np.abs(px[:NUSED] - cx) < 24) & (py[:NUSED] > 504) & (py[:NUSED] < 558)
    kill = inl & (r.random(NUSED) < 0.985)
    lab[:NUSED][kill] = -1
    for k in range(14):   # nail rays around the lantern (not on the beam side)
        a = math.radians(-150 + 300 * k / 13.0) if False else math.radians(-100 + 15 * k)
        if math.cos(a) < -0.3 and math.sin(a) > -0.2:
            continue
        r0, r1 = 52 + 6 * r.random(), 85 + 45 * r.random()
        stroke([(cx + r0 * math.cos(a), 530 + r0 * math.sin(a)), (cx + r1 * math.cos(a), 530 + r1 * math.sin(a))],
               [0.3, 1.2, 0.3], labs=(0,), leave=0.08)
    for xm in (cx - 9, cx + 9):
        n = 260
        add((xm + r.normal(0, 0.9, n)).astype(np.float32), (504 + 54 * r.random(n)).astype(np.float32),
            grain_weights(n, 0.9), np.full(n, 3, np.int8))
    stroke(area_path(cx - 7, 884, cx + 7, 902, 3.0) + [(cx, 878)], 3.0, labs=(2,), leave=0.02, smooth=False)
    stroke(area_path(cx - 3, 714, cx + 3, 734, 2.5), 2.5, labs=(2,), leave=0.03, smooth=False)
    stroke(area_path(cx + 2, 832, cx + 6, 844, 2.2), 2.2, labs=(2,), leave=0.03, smooth=False)
    for (wx, wy) in [(902, 852), (938, 850)]:
        stroke(area_path(wx, wy, wx + 14, wy + 14, 3.2), 3.2, labs=(2,), leave=0.03, smooth=False)
        n = 80
        add((wx + 7 + r.normal(0, 0.6, n)).astype(np.float32), (wy - 2 + 18 * r.random(n)).astype(np.float32),
            grain_weights(n, 0.8), np.full(n, 3, np.int8))
        add((wx - 2 + 18 * r.random(n)).astype(np.float32), (wy + 7 + r.normal(0, 0.6, n)).astype(np.float32),
            grain_weights(n, 0.8), np.full(n, 3, np.int8))
    stroke([(862, 843), (996, 839)], 1.0, labs=(2,), leave=0.1, smooth=False)   # eave line
    stroke([(cx - 46, 569), (cx + 46, 569)], 1.0, labs=(2,), leave=0.1, smooth=False)  # gallery rail
    print('strokes done', round(time.time() - t0, 1), flush=True)
    return newsky, solid


# ---------------- fish ----------------
FISH = [  # x0, y0, length, heading deg (180 = left, 270 = up), speed px/frame, turn deg/frame, wake, mirror
    (335, 1170, 170, 207, 2.2, 0.15, False, 1),
    (130, 1335, 240, 216, 2.6, 0.10, True, 1),
    (250, 1480, 220, 213, 2.7, 0.12, True, 1),
    (110, 1790, 270, 222, 3.1, 0.08, True, 1),
    (170, 1140, 100, 212, 1.6, 0.15, False, 1),
    (430, 1300, 130, 203, 2.0, 0.12, False, 1),
    (50, 1150, 80, 232, 1.4, 0.10, False, 1),
    (230, 1262, 75, 209, 1.4, 0.10, False, 1),
    (500, 1120, 70, 204, 1.3, 0.10, False, 1),
    (60, 1520, 150, 220, 2.2, 0.10, False, 1),
]
WING_ROOT = (0.17, 0.03)
WING_RAYS = [(142, 0.63), (149, 0.66), (156, 0.62), (163, 0.55), (170, 0.47), (177, 0.38), (184, 0.27)]
PELV_ROOT = (-0.04, -0.06)
PELV_RAYS = [(190, 0.24), (196, 0.21), (202, 0.16), (208, 0.10)]


def fin_poly(root, rays, scallop=0.86):
    pts = [root]
    for k, (a, L) in enumerate(rays):
        a = math.radians(a)
        pts.append((root[0] + L * math.cos(a), root[1] + L * math.sin(a)))
        if k < len(rays) - 1:
            a2 = math.radians(rays[k + 1][0]); L2 = rays[k + 1][1]
            am = 0.5 * (a + a2); Lm = 0.5 * (L + L2) * scallop
            pts.append((root[0] + Lm * math.cos(am), root[1] + Lm * math.sin(am)))
    pts.append((root[0] + 0.05, root[1] - 0.012))
    return pts


def fish_raster(L):
    """Local raster of one flying fish (side view, head toward +u, v up)."""
    umin, umax, vmin, vmax = -0.82, 0.58, -0.40, 0.60
    ss = 3
    w = int((umax - umin) * L * ss) + 2
    h = int((vmax - vmin) * L * ss) + 2

    def P(u, v):
        return ((u - umin) * L * ss, (vmax - v) * L * ss)

    def layer(polys):
        im = Image.new('L', (w, h), 0)
        d = ImageDraw.Draw(im)
        for p in polys:
            d.polygon([P(u, v) for u, v in p], fill=255)
        a = np.asarray(im, np.float32) / 255
        a = a[: h - h % ss, : w - w % ss]
        return a.reshape(a.shape[0] // ss, ss, a.shape[1] // ss, ss).mean(axis=(1, 3))

    us = np.linspace(-0.40, 0.5, 60)
    hgt = np.where(us < 0.12, 0.024 + 0.076 * np.clip((us + 0.40) / 0.52, 0, 1) ** 0.8,
                   0.10 * np.sqrt(np.clip(1 - ((us - 0.12) / 0.38) ** 2, 0, 1)))
    top = [(u, hh) for u, hh in zip(us, hgt)]
    bot = [(u, -0.85 * hh - 0.004) for u, hh in zip(us[::-1], hgt[::-1])]
    body = [top + bot]
    tail = [[(-0.37, 0.02), (-0.45, 0.05), (-0.62, 0.17), (-0.66, 0.16), (-0.55, 0.05), (-0.47, 0.0)],
            [(-0.37, -0.01), (-0.47, 0.0), (-0.60, -0.08), (-0.72, -0.17), (-0.68, -0.17), (-0.49, -0.05), (-0.39, -0.03)]]
    wing = [fin_poly(WING_ROOT, WING_RAYS)]
    pelv = [fin_poly(PELV_ROOT, PELV_RAYS, 0.8)]
    dors = [[(-0.24, 0.05), (-0.30, 0.10), (-0.34, 0.09), (-0.33, 0.03)]]
    lb = layer(body + dors)
    lt = layer(tail)
    lw = layer(wing)
    lp = layer(pelv)
    origin = (umin * L, vmax * L)
    return lb, lt, lw, lp, origin


class Fishes:
    pass


def capture_fish(newsky):
    """Grains of the sea that lie inside each hidden fish become that fish."""
    F = Fishes()
    idx_l, fid_l, u_l, v_l, part_l, edge_l = [], [], [], [], [], []
    F.meta = []
    act = np.nonzero((lab[:NUSED] == 0) | (lab[:NUSED] == 1))[0]
    ax = px[act]; ay = py[act]
    for f, (x0, y0, L, hd, sp, turn, wake, mir) in enumerate(FISH):
        lb, lt, lw, lp, (ou, ov) = fish_raster(L)
        phi = math.radians(hd)
        c, s = math.cos(phi), math.sin(phi)
        sel = np.nonzero((np.abs(ax - x0) < L) & (np.abs(ay - y0) < L))[0]
        dx = ax[sel] - x0; dy = ay[sel] - y0
        # world = c0 + u*(c,s) + v*(-s,c)
        u = dx * c + dy * s
        v = (-dx * s + dy * c) * mir
        ci = np.clip(((u - ou)).astype(int), 0, lb.shape[1] - 1)
        ri = np.clip(((ov - v)).astype(int), 0, lb.shape[0] - 1)
        inb = (u > ou) & (u < ou + lb.shape[1]) & (v < ov) & (v > ov - lb.shape[0])
        mb, mt, mw, mp = lb[ri, ci], lt[ri, ci], lw[ri, ci], lp[ri, ci]
        m = np.maximum.reduce([mb, mt, mw, mp]) * inb
        thrs = 0.5 + 0.3 * (RNG.random(len(m)) - 0.5)
        inside = m > thrs
        near = (m > 0.02) & ~inside
        gi = act[sel]
        nearf[gi[near]] = 1
        part = np.zeros(len(m), np.int8)
        part[(mt > mb) & (mt >= mw)] = 3
        part[(mw > mb) & (mw >= mt) & (mw >= mp)] = 1
        part[(mp > mb) & (mp > mw)] = 2
        ii = np.nonzero(inside)[0]
        idx_l.append(gi[ii]); fid_l.append(np.full(len(ii), f, np.int8))
        u_l.append(u[ii].astype(np.float32)); v_l.append(v[ii].astype(np.float32))
        part_l.append(part[ii])
        edge = 1 - np.clip((m[ii] - 0.5) / 0.45, 0, 1)
        edge_l.append(edge.astype(np.float32))
        lab[gi[ii]] = 5
        # the angle (from the lamp) beyond which the plough has passed the whole fish
        th = np.arctan2(py[gi[ii]] - LAMP[1], -(px[gi[ii]] - LAMP[0]))
        F.meta.append(dict(L=L, th_max=float(th.max()), th_mean=float(th.mean())))
    F.idx = np.concatenate(idx_l).astype(np.int64)
    F.fid = np.concatenate(fid_l)
    F.u = np.concatenate(u_l); F.v = np.concatenate(v_l)
    F.part = np.concatenate(part_l); F.edge = np.concatenate(edge_l)
    F.n = len(F.idx)
    F.lag = (3.0 * F.edge ** 2 + 0.6 * RNG.random(F.n) * (0.3 + F.edge)).astype(np.float64)
    print('fish grains', F.n, flush=True)
    return F


def fish_schedule(F):
    """Per-frame pose of every fish."""
    nf = len(FISH)
    sched = []
    th_frames = np.array([theta_lead(f) for f in range(NF + 1)])
    rel = []
    for f_, (x0, y0, L, hd, sp, turn, wake, mir) in enumerate(FISH):
        th_need = 0.5 * (F.meta[f_]['th_max'] + F.meta[f_]['th_mean']) + math.radians(1.0)
        fr = int(np.argmax(th_frames >= th_need)) if (th_frames >= th_need).any() else NF
        rel.append(fr)
    F.reveal = rel
    poses = np.zeros((NF + 1, nf, 11), np.float64)  # cx, cy, phi, wing_a, wing_s, pel_a, tail_a, flying, x, y, heading (unbobbed)
    for f_, (x0, y0, L, hd, sp, turn, wake, mir) in enumerate(FISH):
        x, y, phi = float(x0), float(y0), math.radians(hd)
        fr = rel[f_]
        ph0 = RNG.random() * 6.28
        omega = 2 * math.pi / (24 + 8 * RNG.random())
        for f in range(NF + 1):
            alive = f - fr  # frames since revealed
            amp = np.clip((alive - 4) / 10, 0, 1)
            go = np.clip((alive - 9) / 26, 0, 1)
            go = go * go * (3 - 2 * go)
            if alive > 9:
                v = sp * go
                phi += math.radians(turn) * go
                x += v * math.cos(phi)
                y += v * math.sin(phi)
            t = f * omega + ph0
            bob = 4.0 * math.sin(0.5 * t) * go
            pitch = 0.06 * math.sin(t + 1.2) * go
            wa = amp * (0.34 * math.sin(t) - 0.04)
            ws = 1.0 - 0.16 * amp * (0.5 - 0.5 * math.cos(2 * t))
            pa = amp * 0.25 * math.sin(t + 0.6)
            ta = amp * 0.12 * math.sin(2 * t + 0.3)
            poses[f, f_] = (x, y + bob, phi + pitch, wa, ws, pa, ta, 1.0 if alive > 9 else 0.0, x, y, phi)
    F.poses = poses
    return F

# ----------------------------------------------------------------------------
# optics / camera


class Optics:
    def __init__(self):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        e = 1.0 - 0.30 * ((xx - 560) / 760.0) ** 2 - 0.24 * ((yy - 900) / 1150.0) ** 2
        e = e * (1 + 0.025 * fbm(H, W, 77, [(400, 1.0), (120, 0.4)]))
        e = e * (1 + 0.006 * fbm(H, W, 78, [(3, 1.0), (9, 0.6)]))  # diffuser plate texture
        self.E = e.astype(np.float32)
        self.light = np.array([1.0, 0.78, 0.44], np.float32)
        self.k = np.array([0.74, 1.0, 1.42], np.float32)
        self.albedo = np.array([0.42, 0.26, 0.14], np.float32)
        r2 = ((xx - W / 2) ** 2 + (yy - H / 2) ** 2) / ((W / 2) ** 2 + (H / 2) ** 2)
        self.vig = (1 - 0.22 * r2).astype(np.float32)
        self.rng = np.random.default_rng(99)

    def render(self, tau, f):
        tau_b = ndi.gaussian_filter(tau, 0.55)
        # slightly translucent sand: thin layers glow, light diffuses a little in the grains
        scat = ndi.gaussian_filter(tau_b, 2.0)
        img = np.empty((H, W, 3), np.float32)
        ex = 1.75 * (1 + 0.004 * math.sin(f * 0.9))
        for c in range(3):
            T = np.exp(-tau_b * self.k[c])
            Ts = np.exp(-scat * self.k[c] * 1.25)
            img[..., c] = self.E * self.light[c] * (0.93 * T + 0.07 * Ts) * ex
        # faint room light on top of the sand: relief of piles, grains, ridges
        hp = tau_b - ndi.gaussian_filter(tau_b, 1.6)
        sm = ndi.gaussian_filter(tau_b, 3.0)
        gy, gx = np.gradient(sm)
        shade = np.clip(0.5 - 0.10 * (gx * 0.6 + gy * 0.8), 0, 1.5)
        cover = 1 - np.exp(-tau_b * 0.9)
        refl = cover * (0.022 + 0.020 * shade + 0.012 * np.clip(hp, -1, 1))
        img += refl[..., None] * self.albedo
        # lens bloom
        small = img[::4, ::4]
        b1 = np.stack([ndi.gaussian_filter(small[..., c], 3.0) for c in range(3)], -1)
        b2 = np.stack([ndi.gaussian_filter(small[..., c], 14.0) for c in range(3)], -1)
        b = 0.07 * b1 + 0.07 * b2
        b = ndi.zoom(b, (4, 4, 1), order=1)[:H, :W]
        img = img * 0.93 + b
        img *= self.vig[..., None]
        # tone (soft shoulder), to display gamma
        img = 1 - np.exp(-img * 1.05)
        img = np.clip(img, 0, 1) ** (1 / 2.2)
        lum0 = img.mean(-1, keepdims=True)
        img = lum0 + 1.18 * (img - lum0)
        # sensor noise, a touch chroma, slightly soft (demosaic)
        lum = img.mean(-1)
        n = self.rng.standard_normal((H, W), np.float32)
        n = ndi.gaussian_filter(n, 0.6) * 1.6
        img += (n * (0.006 + 0.012 * np.sqrt(lum)))[..., None]
        nc = self.rng.standard_normal((H // 2, W // 2, 3), np.float32) * 0.004
        img += np.repeat(np.repeat(nc, 2, 0), 2, 1)
        return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)

# ----------------------------------------------------------------------------
# the performance


class Show:
    def __init__(self):
        self.newsky, self.solid = build_scene()
        self.F = capture_fish(self.newsky)
        fish_schedule(self.F)
        r = np.arange(0, 2600)
        eo = (1.6 * np.sin(r * 0.045 + 1) + 1.0 * np.sin(r * 0.13 + 2) + 0.6 * np.sin(r * 0.31))
        self.edge_off = eo.astype(np.float32)
        # the beam as first drawn: palm edge swept from the upper side to the start angle
        self.rtab = smooth_noise(2600, 680, 2.5, 22.0, 404).astype(np.float32)
        for k, th in enumerate(np.linspace(TH0 - BEAM_W + 0.01, TH0, 24)):
            k_plough(px, py, lab, cnt, thr, nearf, NUSED, LAMP[0], LAMP[1], th, th - (TH0 - BEAM_W), 32.0,
                     self.edge_off, 5.0, self.rtab, 300 + k)
        self.f = 0
        self.wake_done = [0] * len(FISH)
        self.tail_path = [[] for _ in FISH]
        self.new_stars = self.make_new_stars()
        self.optics = Optics()

    def make_new_stars(self):
        r = np.random.default_rng(17)
        out = []
        while len(out) < 16:
            x, y = r.random() * 560, 1120 + r.random() * 780
            th = math.atan2(y - LAMP[1], -(x - LAMP[0]))
            if th < TH1 - BEAM_W - SPR_LAG - 0.03:
                out.append((x, y, th, float(r.choice([1.8, 2.4, 3.2, 4.2]))))
        return out

    def sprinkle(self, f):
        a0 = max(theta_spr(f - 1), TH0 - BEAM_W)
        a1 = theta_spr(f)
        if a1 <= a0:
            return
        rmin, rmax = 60.0, 2300.0
        dmax = 8.5
        area = 0.5 * (a1 - a0) * (rmax ** 2 - rmin ** 2)
        tg = 0.5
        nc = int(area * dmax / tg)
        u = RNG.random(nc)
        rr = np.sqrt(u * (rmax ** 2 - rmin ** 2) + rmin ** 2)
        th = a0 + (a1 - a0) * RNG.random(nc)
        # a fraction lands as a spray ahead of the falling front (into the beam)
        spray = RNG.random(nc) < 0.03
        th[spray] += np.abs(RNG.normal(0, math.radians(3.0), spray.sum()))
        x = LAMP[0] - rr * np.cos(th)
        y = LAMP[1] + rr * np.sin(th)
        ok = (x >= 0) & (x < W - 1) & (y >= 0) & (y < H - 1)
        x, y = x[ok], y[ok]
        # the hand fills in where the sand is thinner than the sky it wants
        d = self.newsky[y.astype(int), x.astype(int)] - self.cur[y.astype(int), x.astype(int)]
        keep = RNG.random(len(x)) * dmax < d
        x, y = x[keep].astype(np.float32), y[keep].astype(np.float32)
        n = len(x)
        app = f + np.minimum(RNG.geometric(0.3, n) - 1, 10)
        add(x, y, grain_weights(n, tg), np.full(n, 4, np.int8), app.astype(np.int16))

    def step(self, f):
        """advance the sand to frame f (called once per frame, in order)"""
        F = self.F
        if f > 0:
            # beam palm edge: sub-steps so fast sweeps stay continuous
            a0, a1 = theta_lead(f - 1), theta_lead(f)
            if a1 > a0:
                ns = max(1, int((a1 - a0) / math.radians(0.12)))
                for k in range(1, ns + 1):
                    th = a0 + (a1 - a0) * k / ns
                    k_plough(px, py, lab, cnt, thr, nearf, NUSED, LAMP[0], LAMP[1], th,
                             BEAM_W, 32.0, self.edge_off, 5.0, self.rtab, f * 100 + k)
            cur = np.zeros((H, W), np.float32)
            k_splat(px, py, pw, lab, appear, NUSED, f + 30, cur, (1 << 4) | (1 << 5))
            self.cur = ndi.gaussian_filter(cur, 1.2)
            self.sprinkle(f)
        # fish
        P = F.poses[f]
        nf = len(FISH)
        Ls = np.array([m['L'] for m in F.meta], np.float64)
        k_fish(px, py, lab, F.idx, F.fid, F.u, F.v, F.part, F.edge, F.lag, F.n, F.poses, f,
               np.array([fs[7] for fs in FISH], np.float64),
               WING_ROOT[0] * Ls, WING_ROOT[1] * Ls, PELV_ROOT[0] * Ls, PELV_ROOT[1] * Ls, -0.37 * Ls,
               0.02, 0.10, 5000 + f)
        # eye pokes and fin-ray nail lines once a fish is revealed
        for i, fr in enumerate(F.reveal):
            if f == fr + 3:
                self.detail_fish(i)
        # wakes: a fingertip follows each fish through the fresh dust
        for i, (x0, y0, L, hd, sp, turn, wake, mir) in enumerate(FISH):
            if not wake:
                continue
            x, y, phi = P[i, 8], P[i, 9], P[i, 10]
            tx = x - 0.85 * L * math.cos(phi); ty = y - 0.85 * L * math.sin(phi)
            if P[i, 7] > 0:
                self.tail_path[i].append((tx, ty, f))
            path = self.tail_path[i]
            j = self.wake_done[i]
            # carve points that are well inside the dusted sky and at least 12 frames old
            j_end = j
            while j_end < len(path):
                qx, qy, qf = path[j_end]
                th = math.atan2(qy - LAMP[1], -(qx - LAMP[0]))
                if th < theta_spr(f) - math.radians(1.0) and f - qf > 6:
                    j_end += 1
                else:
                    break
            if j_end - j >= 2:
                seg = path[max(0, j - 1):j_end]
                pts = [(a, b) for a, b, _ in seg]
                n0 = len(self.tail_path[i][:j])
                R = 1.2 + 0.006 * L
                R *= min(1.0, 0.25 + j_end / 25.0)   # the stroke starts thin
                SEED[0] += 1
                pl = polyline(pts, 1.2)
                k_push(px, py, lab, NUSED, pl, np.full(len(pl), R, np.float32),
                       (1 << 0) | (1 << 1) | (1 << 3) | (1 << 4), 0.10, 0.3, SEED[0])
                self.wake_done[i] = j_end
        # new stars poked into the new sky
        for (x, y, th, R) in self.new_stars:
            fpoke = None
            for ff in range(NF):
                if theta_spr(ff) > th + 0.05:
                    fpoke = ff + 14
                    break
            if fpoke is not None and f == fpoke:
                stroke([(x, y), (x + 0.4, y + 0.3)], R, labs=(3, 4), leave=0.01, smooth=False)
                if R > 3.5:
                    for ang in (0.3, 0.3 + math.pi / 2):
                        Lr = 10
                        stroke([(x - Lr * math.cos(ang), y - Lr * math.sin(ang)),
                                (x + Lr * math.cos(ang), y + Lr * math.sin(ang))], [0.4, 1.0, 0.4], labs=(3, 4), leave=0.03)

    def detail_fish(self, i):
        F = self.F
        sel = np.nonzero(F.fid == i)[0]
        idx = F.idx[sel]
        x0, y0, L, hd, sp, turn, wake, mir = FISH[i]
        phi = math.radians(hd)
        c, s = math.cos(phi), math.sin(phi)

        def W_(u, v):
            v = v * mir
            return (x0 + (u * c - v * s) * L, y0 + (u * s + v * c) * L)
        strokes = []
        # eye
        e = W_(0.40, 0.025)
        strokes.append((np.array([e, (e[0] + 0.3, e[1] + 0.2)], np.float32), max(2.4, 0.028 * L)))
        # gill
        g = [W_(0.29 + 0.035 * math.cos(a), 0.06 * math.sin(a)) for a in np.linspace(-1.3, 1.3, 8)]
        strokes.append((catmull(g, 1.0), 1.0))
        # fin membranes between rays: nail lines fanning from the root
        for (root, rays, R) in ((WING_ROOT, WING_RAYS, 1.25), (PELV_ROOT, PELV_RAYS, 0.9)):
            for k in range(len(rays) - 1):
                am = math.radians(0.5 * (rays[k][0] + rays[k + 1][0]))
                Lm = 0.5 * (rays[k][1] + rays[k + 1][1])
                p0 = W_(root[0] + 0.15 * Lm * math.cos(am), root[1] + 0.15 * Lm * math.sin(am))
                p1 = W_(root[0] + 0.80 * Lm * math.cos(am), root[1] + 0.80 * Lm * math.sin(am))
                strokes.append((polyline([p0, p1], 1.0), R))
        for k, (pts, R) in enumerate(strokes):
            SEED[0] += 1
            rad = np.full(len(pts), R, np.float32)
            k_push_idx(px, py, idx, pts.astype(np.float32), rad, 0.04, 0.25, SEED[0])
        # re-derive local coordinates for the moved grains (the fish has not flown yet)
        x, y, ph = F.poses[F.reveal[i] + 3, i, 0], F.poses[F.reveal[i] + 3, i, 1], F.poses[F.reveal[i] + 3, i, 2]
        # undo any wing deformation by using the rest pose for re-derivation of non-wing grains only
        c2, s2 = math.cos(phi), math.sin(phi)
        dx = px[idx] - x0; dy = py[idx] - y0
        moved = (np.abs(dx * c2 + dy * s2 - F.u[sel]) + np.abs((-dx * s2 + dy * c2) * mir - F.v[sel])) > 0.5
        F.u[sel[moved]] = (dx * c2 + dy * s2)[moved]
        F.v[sel[moved]] = ((-dx * s2 + dy * c2) * mir)[moved]

    def frame(self, f):
        tau = np.zeros((H, W), np.float32)
        k_splat(px, py, pw, lab, appear, NUSED, f, tau)
        return self.optics.render(tau, f)


def main():
    mode = sys.argv[1]
    t0 = time.time()
    show = Show()
    print('setup', round(time.time() - t0, 1), 's  grains', NUSED, flush=True)
    if mode == 'still':
        target = int(sys.argv[2])
        for f in range(target + 1):
            show.step(f)
        img = show.frame(target)
        Image.fromarray(img).save(sys.argv[3])
        print('done', round(time.time() - t0, 1), 's', flush=True)
    elif mode == 'video':
        import subprocess
        out = sys.argv[2]
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
               '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18',
               '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-threads', '1', '-an', out]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        keep = [int(a) for a in sys.argv[3:]]
        for f in range(NF):
            show.step(f)
            img = show.frame(f)
            p.stdin.write(img.tobytes())
            if f in keep:
                Image.fromarray(img).save(out.replace('.mp4', f'_f{f:03d}.png'))
            if f % 10 == 0:
                print('frame', f, round(time.time() - t0, 1), 's', NUSED, flush=True)
        p.stdin.close(); p.wait()
        print('done', round(time.time() - t0, 1), 's', flush=True)


if __name__ == '__main__':
    main()
