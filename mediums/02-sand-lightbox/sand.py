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
SPR_LAG = math.radians(3.0)
F_START, F_END = 8, 100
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
             edge_off, scale, seed):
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
            pres = 0.010 * (1.0 + 0.95 * math.sin(r * 0.23 + 2.5 * math.sin(r * 0.027)))
            if nearf[i] == 1:
                pres = 0.3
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
def k_splat(px, py, pw, lab, appear, n, f, tau):
    h, w = tau.shape
    for i in range(n):
        if lab[i] < 0 or appear[i] > f:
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
def k_fish(px, py, lab, fidx, ffish, flu, flv, fpart, fedge, n, cx, cy, phi,
           wing_a, wing_s, pel_a, tail_a, wru, wrv, pru, prv, tru, flying,
           drop_k, jit, seed):
    np.random.seed(seed)
    for k in range(n):
        i = fidx[k]
        if lab[i] != 5:
            continue
        f = ffish[k]
        if flying[f] > 0.0:
            p = 0.0004 + drop_k[f] * fedge[k] * fedge[k]
            if np.random.random() < p:
                lab[i] = 3          # grain shed: it stays where it is
                continue
            flu[k] += (np.random.random() - 0.5) * jit
            flv[k] += (np.random.random() - 0.5) * jit
        u = flu[k]; v = flv[k]
        pt = fpart[k]
        if pt == 1:
            a = wing_a[f]; s = wing_s[f]
            du = u - wru[f]; dv = v - wrv[f]
            ca = math.cos(a); sa = math.sin(a)
            u = wru[f] + (ca * du - sa * dv) * s
            v = wrv[f] + (sa * du + ca * dv) * s
        elif pt == 2:
            a = pel_a[f]
            du = u - pru[f]; dv = v - prv[f]
            ca = math.cos(a); sa = math.sin(a)
            u = pru[f] + ca * du - sa * dv
            v = prv[f] + sa * du + ca * dv
        elif pt == 3:
            a = tail_a[f]
            du = u - tru[f]; dv = v
            ca = math.cos(a); sa = math.sin(a)
            u = tru[f] + ca * du - sa * dv
            v = sa * du + ca * dv
        c = math.cos(phi[f]); s_ = math.sin(phi[f])
        # e_u = (c, s_), e_v = (-s_, c)  (v is "up" for left-heading fish)
        px[i] = cx[f] + u * c - v * s_ * -1.0 * -1.0 if False else cx[f] + u * c + v * s_
        py[i] = cy[f] + u * s_ - v * c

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


def build_scene():
    t0 = time.time()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # ---------------- sky ----------------
    s = np.clip((HORIZON - yy) / HORIZON, 0, 1)
    sky = 2.3 + 5.6 * s ** 1.25
    moon = (300.0, 360.0)
    dm = np.hypot(xx - moon[0], yy - moon[1])
    sky *= 1 - 0.30 * np.exp(-(dm / 230.0) ** 2)
    # palm-spread texture: broad swirls + fine streaks along sweeping arcs
    ang = np.arctan2(yy - 1500, xx - 200)
    streak = smooth_noise(H, W, 3.0, 40.0, 11)
    sky *= 1 + 0.10 * fbm(H, W, 3, [(140, 1.0), (45, 0.5)]) + 0.06 * streak
    # ---------------- sea ----------------
    t = np.clip((yy - HORIZON) / (H - HORIZON), 0, 1)
    sea = 3.9 + 1.4 * t
    sea *= 1 + 0.07 * smooth_noise(H, W, 6, 90, 12) + 0.06 * fbm(H, W, 4, [(80, 1.0), (20, 0.4)])
    hz = np.clip((yy - HORIZON) / 1.5 + 0.5, 0, 1)
    D = sky * (1 - hz) + sea * hz
    # ---------------- cliff and lighthouse ----------------
    cliff_poly = CLIFF_EDGE + [(1090, 1930)]
    cm = poly_mask([cliff_poly])
    cm = warp(cm, 5.0, 60, 21)
    cm = ndi.gaussian_filter(cm, 1.3)
    lh = poly_mask(lighthouse_polys(), ss=3)
    lh = ndi.gaussian_filter(lh, 0.8)
    solid = np.maximum(cm, lh)
    D_solid = 7.0 * (1 + 0.05 * fbm(H, W, 5, [(30, 1.0)]))
    # stripes on the tower: lighter brushed bands
    band = ((yy > 640) & (yy < 690)) | ((yy > 760) & (yy < 810))
    band = ndi.gaussian_filter(band.astype(np.float32), 2.0)
    D_solid = D_solid * (1 - 0.62 * band * lh)
    Dfin = D * (1 - solid) + D_solid * solid
    # lighter rim of thin sand around the solid shapes
    halo = ndi.gaussian_filter(solid, 7) - solid
    Dfin += np.clip(halo, 0, 1) * 1.0
    labmap = np.where(yy < HORIZON, 0, 1).astype(np.int8)
    labmap[solid > 0.5] = 2
    # scattered stray grains on the whole glass
    Dfin += 0.006 + 0.004 * np.clip(fbm(H, W, 6, [(200, 1.0)]), 0, None)
    particles_from_density(Dfin.astype(np.float32), labmap)
    print('grains after fill', NUSED, round(time.time() - t0, 1), flush=True)

    sky_target = (sky * (1 - hz)).astype(np.float32)
    low = 1.15 + 0.35 * t + 0.0 * yy
    low *= 1 + 0.22 * fbm(H, W, 31, [(160, 1.0), (50, 0.5)]) + 0.12 * smooth_noise(H, W, 4, 60, 32)
    newsky = np.where(yy < HORIZON - 2, sky_target, low).astype(np.float32)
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
    stroke(sp, 11.0, labs=(0,), leave=0.02, smooth=False)
    # crater smudges: a dusting of grains back in the disc
    n = 2600
    a = r.random(n) * 2 * math.pi; rr = 74 * np.sqrt(r.random(n))
    cxs = moon[0] + rr * np.cos(a); cys = moon[1] + rr * np.sin(a)
    keep = r.random(n) < 0.5 + 0.5 * np.sin(cxs * 0.07 + cys * 0.05) * np.cos(cys * 0.09)
    add(cxs[keep].astype(np.float32), cys[keep].astype(np.float32),
        grain_weights(keep.sum(), 0.45), np.full(keep.sum(), 3, np.int8))
    # halo rings
    for R0, Rw, lv in [(118, 2.2, 0.15), (152, 1.4, 0.35)]:
        ring = [(moon[0] + R0 * math.cos(a), moon[1] + R0 * math.sin(a))
                for a in np.linspace(0.3, 0.3 + 2 * math.pi * 0.93, 160)]
        stroke(ring, Rw, labs=(0,), leave=lv)
    # cloud wisps: side of a finger, soft (leaves a lot behind)
    for (x0, y0, L, R) in [(40, 560, 380, 9), (520, 300, 300, 7), (90, 700, 260, 6), (160, 238, 210, 5),
                            (420, 760, 200, 6)]:
        pts = [(x0 + L * u, y0 + 10 * math.sin(u * 5.0) - 18 * u) for u in np.linspace(0, 1, 8)]
        stroke(pts, R, labs=(0,), leave=0.45, rimk=0.6)
    # stars
    stars = []
    for _ in range(70):
        x, y = r.random() * W, r.random() * 980
        if np.hypot(x - moon[0], y - moon[1]) < 175 or (x > 650 and y > 380):
            continue
        stars.append((x, y))
    for (x, y) in stars:
        R = float(r.choice([1.6, 2.2, 2.8, 3.6, 4.6], p=[0.3, 0.3, 0.2, 0.13, 0.07]))
        stroke([(x, y), (x + 0.5, y + 0.3)], R, labs=(0,), leave=0.01, smooth=False)
        if R > 3.5:
            for ang in (0, math.pi / 2):
                L = 9 + 6 * r.random()
                stroke([(x - L * math.cos(ang), y - L * math.sin(ang)),
                        (x + L * math.cos(ang), y + L * math.sin(ang))], [0.4, 1.1, 0.4], labs=(0,), leave=0.03)
    # horizon: a fine nail line catching the light
    hpts = [(x, HORIZON + 1.0 + 0.6 * math.sin(x * 0.02)) for x in np.linspace(-5, 640, 20)]
    stroke(hpts, [0.6, 1.2, 1.4, 1.0, 0.7], labs=(1,), leave=0.15)
    # sea: rows of wavelets drawn with a fingertip, perspective spacing
    y = HORIZON + 7
    k = 0
    while y < H + 10:
        depth = (y - HORIZON) / (H - HORIZON)
        R = 0.9 + 4.2 * depth ** 1.2
        x = -40 + r.random() * 60
        while x < 660:
            L = (30 + 260 * depth) * (0.5 + r.random())
            gap = (14 + 90 * depth) * (0.3 + r.random())
            amp = 1.0 + 5 * depth
            nseg = max(3, int(L / 25))
            ph = r.random() * 6
            pts = [(x + L * u, y + amp * math.sin(ph + u * 3.0) + r.normal() * 0.6 * depth)
                   for u in np.linspace(0, 1, nseg)]
            Rs = [R * 0.35, R, R * 0.9, R * 0.3]
            stroke(pts, Rs, labs=(1,), leave=0.03, rimk=0.35)
            x += L + gap
        y += 7 + 0.075 * (y - HORIZON) + r.random() * 3
        k += 1
    # moon's reflection: a column of broken bright dashes
    for i in range(26):
        depth = i / 26
        yy0 = HORIZON + 12 + 650 * depth ** 1.3
        hw = 18 + 70 * depth
        for j in range(2):
            cx = moon[0] + r.normal() * hw * 0.5
            L = hw * (0.4 + 0.8 * r.random())
            stroke([(cx - L / 2, yy0), (cx + L / 2, yy0 + r.normal())], [0.6, 1.5 + 4 * depth, 0.8], labs=(1,), leave=0.03)
    # surf where the sea meets the cliff foot: small fingertip curls
    for i in range(18):
        yb = 1100 + i * 45 + r.random() * 20
        xb = np.interp(yb, [p[1] for p in CLIFF_EDGE], [p[0] for p in CLIFF_EDGE]) - 8
        pts = [(xb - 6 * u * 6 - 4 * math.sin(u * 7), yb + 5 * math.cos(u * 7)) for u in np.linspace(0, 1, 7)]
        stroke(pts, 1.6 + 1.5 * r.random(), labs=(1,), leave=0.05)
    print('sea done', round(time.time() - t0, 1), flush=True)
    # cliff: fingernail strata and cracks
    for i in range(34):
        x0 = 640 + r.random() * 430
        y0 = 930 + r.random() * 980
        L = 40 + 140 * r.random()
        a = math.radians(8 + 22 * r.random())
        pts = [(x0 + L * u * math.cos(a), y0 + L * u * math.sin(a) + 3 * math.sin(u * 8)) for u in np.linspace(0, 1, 6)]
        stroke(pts, [0.3, 1.0 + r.random(), 0.8, 0.3], labs=(2,), leave=0.06)
    for i in range(10):  # vertical cracks
        x0 = 660 + r.random() * 400; y0 = 1000 + r.random() * 800
        pts = [(x0 + 6 * math.sin(u * 5) + 4 * u, y0 + 90 * u) for u in np.linspace(0, 1, 6)]
        stroke(pts, [0.4, 1.3, 0.9, 0.3], labs=(2,), leave=0.06)
    # lighthouse: lantern cleared between mullions, door, window, cottage window
    cx = LAMP[0]
    for xs in (cx - 18, cx - 2, cx + 14):
        stroke([(xs, 506), (xs, 556)], 6.0, labs=(2,), leave=0.02, smooth=False)
    stroke([(cx - 8, 899), (cx - 8, 880), (cx, 874), (cx + 8, 880), (cx + 8, 899)], 3.5, labs=(2,), leave=0.02)
    stroke([(cx - 1, 720), (cx - 1, 736)], 3.0, labs=(2,), leave=0.02, smooth=False)
    stroke([(cx + 4, 800), (cx + 4, 812)], 2.5, labs=(2,), leave=0.02, smooth=False)
    stroke([(910, 856), (910, 868), (926, 868), (926, 856)], 3.5, labs=(2,), leave=0.02, smooth=False)
    stroke([(945, 856), (958, 856)], 3.0, labs=(2,), leave=0.02, smooth=False)
    # gallery railing: a nail line under the lantern
    stroke([(cx - 46, 568), (cx + 46, 568)], 1.0, labs=(2,), leave=0.1, smooth=False)
    print('strokes done', round(time.time() - t0, 1), flush=True)
    return newsky, solid


# ---------------- fish ----------------
FISH = [  # x0, y0, length, heading (deg, 180=left, >180 up-left), speed px/frame, turn deg/frame, wake
    (150, 1250, 230, 200, 2.6, 0.10, True),
    (430, 1170, 150, 196, 2.2, 0.22, False),
    (120, 1580, 280, 206, 3.0, 0.05, True),
    (380, 1440, 210, 198, 2.6, 0.15, False),
    (250, 1800, 250, 212, 3.1, -0.05, True),
    (40, 1110, 130, 214, 1.8, 0.12, False),
]


def fish_raster(L):
    """Local raster of one flying fish (side view, head toward +u, v up)."""
    umin, umax, vmin, vmax = -0.8, 0.62, -0.42, 0.55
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

    us = np.linspace(-0.40, 0.5, 40)
    hgt = 0.092 * np.clip(1 - ((us - 0.07) / 0.45) ** 2, 0, 1) ** 0.55 + 0.018
    hgt[-1] = 0.0
    top = [(u, 0.012 + hh) for u, hh in zip(us, hgt)]
    bot = [(u, 0.012 - hh * 0.9) for u, hh in zip(us[::-1], hgt[::-1])]
    body = [top + bot]
    tail = [[(-0.36, 0.03), (-0.43, 0.05), (-0.63, 0.16), (-0.56, 0.06), (-0.44, 0.0)],
            [(-0.36, -0.01), (-0.44, 0.0), (-0.58, -0.07), (-0.74, -0.19), (-0.47, -0.04), (-0.39, -0.03)]]
    wing = [[(0.22, 0.03), (0.14, 0.12), (0.03, 0.25), (-0.12, 0.37), (-0.27, 0.45), (-0.38, 0.47),
             (-0.36, 0.42), (-0.33, 0.40), (-0.33, 0.35), (-0.28, 0.33), (-0.27, 0.27), (-0.21, 0.24),
             (-0.19, 0.18), (-0.12, 0.14), (-0.08, 0.08), (0.04, 0.02)]]
    pelv = [[(-0.04, -0.05), (-0.14, -0.12), (-0.27, -0.19), (-0.31, -0.18), (-0.24, -0.11), (-0.16, -0.05)]]
    dors = [[(-0.22, 0.09), (-0.30, 0.13), (-0.34, 0.11), (-0.31, 0.05)]]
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
    for f, (x0, y0, L, hd, sp, turn, wake) in enumerate(FISH):
        lb, lt, lw, lp, (ou, ov) = fish_raster(L)
        phi = math.radians(hd)
        c, s = math.cos(phi), math.sin(phi)
        sel = np.nonzero((np.abs(ax - x0) < L) & (np.abs(ay - y0) < L))[0]
        dx = ax[sel] - x0; dy = ay[sel] - y0
        # world = c0 + u*(c,s) + v*(s,-c)
        u = dx * c + dy * s
        v = dx * s - dy * c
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
    print('fish grains', F.n, flush=True)
    return F


def fish_schedule(F):
    """Per-frame pose of every fish."""
    nf = len(FISH)
    sched = []
    th_frames = np.array([theta_lead(f) for f in range(NF + 1)])
    rel = []
    for f_, (x0, y0, L, hd, sp, turn, wake) in enumerate(FISH):
        th_need = F.meta[f_]['th_max'] + math.radians(1.0)
        fr = int(np.argmax(th_frames >= th_need)) if (th_frames >= th_need).any() else NF
        rel.append(fr)
    F.reveal = rel
    poses = np.zeros((NF + 1, nf, 8), np.float64)  # cx, cy, phi, wing_a, wing_s, pel_a, tail_a, flying
    for f_, (x0, y0, L, hd, sp, turn, wake) in enumerate(FISH):
        x, y, phi = float(x0), float(y0), math.radians(hd)
        fr = rel[f_]
        ph0 = RNG.random() * 6.28
        omega = 2 * math.pi / (15 + 4 * RNG.random())
        for f in range(NF + 1):
            alive = f - fr  # frames since revealed
            amp = np.clip((alive - 2) / 10, 0, 1)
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
            wa = amp * (0.42 * math.sin(t) - 0.05)
            ws = 1.0 - 0.16 * amp * (0.5 - 0.5 * math.cos(2 * t))
            pa = amp * 0.25 * math.sin(t + 0.6)
            ta = amp * 0.12 * math.sin(2 * t + 0.3)
            poses[f, f_] = (x, y + bob, phi + pitch, wa, ws, pa, ta, 1.0 if alive > 9 else 0.0)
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
        self.light = np.array([1.0, 0.80, 0.50], np.float32)
        self.k = np.array([0.80, 1.0, 1.32], np.float32)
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
        for k, th in enumerate(np.linspace(TH0 - BEAM_W + 0.01, TH0, 24)):
            k_plough(px, py, lab, cnt, thr, nearf, NUSED, LAMP[0], LAMP[1], th, BEAM_W, 46.0,
                     self.edge_off, 5.0, 300 + k)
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
        spray = RNG.random(nc) < 0.04
        th[spray] += np.abs(RNG.normal(0, math.radians(2.5), spray.sum()))
        x = LAMP[0] - rr * np.cos(th)
        y = LAMP[1] + rr * np.sin(th)
        ok = (x >= 0) & (x < W - 1) & (y >= 0) & (y < H - 1)
        x, y = x[ok], y[ok]
        d = self.newsky[y.astype(int), x.astype(int)]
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
                             BEAM_W, 46.0, self.edge_off, 5.0, f * 100 + k)
            self.sprinkle(f)
        # fish
        P = F.poses[f]
        nf = len(FISH)
        Ls = np.array([m['L'] for m in F.meta], np.float64)
        k_fish(px, py, lab, F.idx, F.fid, F.u, F.v, F.part, F.edge, F.n,
               P[:, 0].copy(), P[:, 1].copy(), P[:, 2].copy(), P[:, 3].copy(), P[:, 4].copy(),
               P[:, 5].copy(), P[:, 6].copy(),
               0.18 * Ls, 0.03 * Ls, -0.05 * Ls, -0.05 * Ls, -0.36 * Ls, P[:, 7].copy(),
               np.full(nf, 0.010), 0.10, 5000 + f)
        # eye pokes and fin-ray nail lines once a fish is revealed
        for i, fr in enumerate(F.reveal):
            if f == fr + 3:
                self.detail_fish(i)
        # wakes: a fingertip follows each fish through the fresh dust
        for i, (x0, y0, L, hd, sp, turn, wake) in enumerate(FISH):
            if not wake:
                continue
            x, y, phi = P[i, 0], P[i, 1], P[i, 2]
            tx = x - 0.7 * L * math.cos(phi); ty = y - 0.7 * L * math.sin(phi)
            if P[i, 7] > 0:
                self.tail_path[i].append((tx, ty, f))
            path = self.tail_path[i]
            j = self.wake_done[i]
            # carve points that are well inside the dusted sky and at least 12 frames old
            j_end = j
            while j_end < len(path):
                qx, qy, qf = path[j_end]
                th = math.atan2(qy - LAMP[1], -(qx - LAMP[0]))
                if th < theta_spr(f) - math.radians(2.5) and f - qf > 10:
                    j_end += 1
                else:
                    break
            if j_end - j >= 2:
                seg = path[max(0, j - 1):j_end]
                pts = [(a, b) for a, b, _ in seg]
                n0 = len(self.tail_path[i][:j])
                R = 2.0 + 0.008 * L
                rad = np.full(len(pts), R, np.float32)
                if j < 3:  # the stroke starts thin
                    rad[: min(len(rad), 4)] *= np.linspace(0.3, 1, min(len(rad), 4))
                SEED[0] += 1
                k_push(px, py, lab, NUSED, polyline(pts, 1.2), np.full(len(polyline(pts, 1.2)), R, np.float32),
                       (1 << 0) | (1 << 1) | (1 << 3) | (1 << 4), 0.03, 0.3, SEED[0])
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
        x0, y0, L, hd, sp, turn, wake = FISH[i]
        phi = math.radians(hd)
        c, s = math.cos(phi), math.sin(phi)

        def W_(u, v):
            return (x0 + (u * c + v * s) * L, y0 + (u * s - v * c) * L)
        strokes = []
        # eye
        e = W_(0.40, 0.03)
        strokes.append((np.array([e, (e[0] + 0.3, e[1] + 0.2)], np.float32), max(2.2, 0.022 * L)))
        # gill
        g = [W_(0.30 + 0.03 * math.cos(a), 0.012 + 0.07 * math.sin(a)) for a in np.linspace(-1.2, 1.2, 8)]
        strokes.append((catmull(g, 1.0), 0.9))
        # wing rays
        for k in range(5):
            tip = [(-0.34, 0.44), (-0.31, 0.38), (-0.28, 0.31), (-0.21, 0.22), (-0.13, 0.14)][k]
            pts = [W_(0.14 - 0.02 * k, 0.04 + 0.01 * k), W_(tip[0] * 0.9 + 0.01, tip[1] * 0.9)]
            strokes.append((polyline(pts, 1.0), 0.8))
        for k, (pts, R) in enumerate(strokes):
            SEED[0] += 1
            rad = np.full(len(pts), R, np.float32)
            k_push_idx(px, py, idx, pts.astype(np.float32), rad, 0.04, 0.25, SEED[0])
        # re-derive local coordinates for the moved grains (the fish has not flown yet)
        x, y, ph = F.poses[F.reveal[i] + 3, i, 0], F.poses[F.reveal[i] + 3, i, 1], F.poses[F.reveal[i] + 3, i, 2]
        # undo any wing deformation by using the rest pose for re-derivation of non-wing grains only
        c2, s2 = math.cos(phi), math.sin(phi)
        dx = px[idx] - x0; dy = py[idx] - y0
        moved = (np.abs(dx * c2 + dy * s2 - F.u[sel]) + np.abs(dx * s2 - dy * c2 - F.v[sel])) > 0.5
        moved &= F.part[sel] != 1
        F.u[sel[moved]] = (dx * c2 + dy * s2)[moved]
        F.v[sel[moved]] = (dx * s2 - dy * c2)[moved]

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
