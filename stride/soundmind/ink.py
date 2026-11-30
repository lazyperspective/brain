"""Hand-drawn ink: the scribble storm cloud and the ribbon each strand unspools into.

Every strand is a single continuous pen path. Untangling is done on the path
itself: loops near the 'pull front' relax (their high-frequency curl is damped)
and the pulled section is laid out along a flowing world-space ribbon that
streams back behind the runner.
"""
import numpy as np
import numba as nb
from scipy.ndimage import gaussian_filter1d
import rig
import scene

NSTRAND = 5
NPTS = 3400


def _noise1(rng, n, scale):
    x = rng.standard_normal(n // scale + 4)
    xs = np.arange(n) / scale
    i = np.floor(xs).astype(int)
    f = xs - i
    f = f * f * (3 - 2 * f)
    return x[i] * (1 - f) + x[i + 1] * f


def gen_strand(k, seed=11):
    rng = np.random.default_rng(seed + 31 * k)
    centers = [(-0.50, 0.08), (0.44, 0.04), (0.0, 0.26), (-0.22, -0.18), (0.05, -0.0)]
    radii = [(0.40, 0.28), (0.40, 0.28), (0.50, 0.22), (0.40, 0.22), (0.36, 0.24)]
    c = np.array(centers[k])
    rx, ry = radii[k]
    ds = 0.0030
    kap = 22 * _noise1(rng, NPTS, 70) + 12 * _noise1(rng, NPTS, 17)
    # bias to loop in one direction for long runs (knots)
    kap += 24 * np.sign(_noise1(rng, NPTS, 160)) * (0.6 + 0.4 * np.abs(_noise1(rng, NPTS, 300)))
    # zigzag scrawls (crossing out)
    zz = (_noise1(rng, NPTS, 110) > 1.1)
    alt = np.where((np.arange(NPTS) // 11) % 2 == 0, 1.0, -1.0)
    pts = np.zeros((NPTS, 2))
    p = c + rng.uniform(-0.1, 0.1, 2)
    th = rng.uniform(0, 2 * np.pi)
    for i in range(NPTS):
        pts[i] = p
        kk = kap[i]
        if zz[i]:
            kk = 0.0
            if i % 11 == 0:
                th += alt[i] * 2.7
        th += kk * ds
        # steer back inside the ellipse
        q = (p - c) / np.array([rx, ry])
        r = np.hypot(*q)
        if r > 0.8:
            ang = np.arctan2(c[1] - p[1], c[0] - p[0])
            dth = (ang - th + np.pi) % (2 * np.pi) - np.pi
            th += dth * min(0.35, (r - 0.8) * 0.9)
        p = p + ds * np.array([np.cos(th), np.sin(th)])
    pw = 0.75 + 0.25 * np.clip(_noise1(rng, NPTS, 40), -1.5, 1.5) / 1.5    # pressure
    return pts, pw


STRANDS = [gen_strand(k) for k in range(NSTRAND)]
STRAND_LP = [gaussian_filter1d(s[0], 90, axis=0, mode='nearest') for s in STRANDS]


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)


def untangle_times():
    starts = [rig.CONTACTS[k] - 0.02 for k in range(NSTRAND)]
    durs = [0.62, 0.62, 0.6, 0.58, 0.46]
    return starts, durs


def cloud_center(t):
    P = rig.pelvis_pos(t)
    return np.array([P[0] + 0.02, 0.05, 2.28])


def ribbon_start(t):
    # starts at the trailing side of the cloud, ends just behind the head
    P = rig.pose(t)
    head = P['head']
    st, du = untangle_times()
    g = ease((t - st[3]) / 1.0)
    a = cloud_center(t) + np.array([-0.30, 0.02, -0.05])
    b = head + np.array([-0.16, 0.03, 0.06])
    return a * (1 - g) + b * g


def ribbon(a, t, k, conv):
    """World points along the ribbon. a: distance behind start (m)."""
    S = ribbon_start(t)
    f = a / (a + 0.6)
    x = S[0] - 0.80 * a
    y = S[1] + 0.42 * a + 0.20 * np.sin(0.9 * a - 2.2 * t + 0.6) * f
    z = S[2] + 0.10 * a + 0.20 * np.sin(1.5 * a - 2.8 * t + 0.4) * f
    # strand separation (a loose bundle that converges to one line)
    off = (1 - conv)
    ky = [0.0, 0.10, -0.09, 0.16, 0.05][k]
    kz = [0.0, 0.09, -0.07, -0.13, 0.12][k]
    y = y + ky * off * f * 1.6 + 0.04 * off * np.sin(2.1 * a + k - 2 * t)
    z = z + kz * off * f * 1.6 + 0.03 * off * np.sin(1.7 * a + 2 * k - 2.4 * t)
    return np.stack([x, y, z], -1)


def strand_world(k, t, cam, sc):
    pts, pw = STRANDS[k]
    lp = STRAND_LP[k]
    st, du = untangle_times()
    p = ease((t - st[k]) / du[k])
    u = np.linspace(0, 1, NPTS)
    front = p * 1.35 - 0.2
    w = ease((front - u) / 0.2 + 0.5)                 # 1 = pulled onto ribbon
    near = np.exp(-((u - front) / 0.25) ** 2)
    relax = np.clip(0.55 * near + 0.9 * w + 0.35 * p, 0, 1)
    # boil: the nest writhes
    rng_ph = 1.7 * k
    bx = 0.010 * np.sin(u * 97 + t * 9.0 + rng_ph) + 0.006 * np.sin(u * 231 - t * 13 + rng_ph)
    by = 0.010 * np.cos(u * 83 - t * 8.0 + rng_ph) + 0.006 * np.cos(u * 199 + t * 11 + rng_ph)
    loc = lp + (pts - lp) * (1 - relax)[:, None]
    loc = loc + np.stack([bx, by], -1) * (1 - w)[:, None] * (1 - p * 0.5)
    loc = loc * sc
    # breathing
    loc = loc * (1 + 0.025 * np.sin(t * 7.0 + k))
    C = cloud_center(t)
    r, upv = cam[6:9], cam[9:12]
    knot = C[None, :] + loc[:, :1] * r[None, :] + loc[:, 1:2] * upv[None, :]
    # pulled part: arc position along ribbon
    Lr = 4.6
    a = np.clip(front - u - 0.12 * p, 0, None) * Lr
    conv = ease((t - (st[k] + 0.2)) / max(2.8 - st[k] - 0.2, 0.3))
    if k == NSTRAND - 1:
        conv = 1.0
    rib = ribbon(a, t, k, conv)
    P = knot * (1 - w)[:, None] + rib * w[:, None]
    # width: tangled pen ~ thin, ribbon ~ calligraphic swell
    taper = np.clip(a / 0.35, 0, 1) * np.clip((4.8 - a) / 2.6, 0.0, 1)
    wid_k = 0.0068 * pw
    wid_r = (0.009 + 0.013 * np.sin(a * 1.1 + 0.5) ** 2) * (0.25 + 0.75 * taper)
    wid = wid_k * (1 - w) + wid_r * w
    return P, wid, w, p


def cloud_scale(t):
    st, du = untangle_times()
    s = 1.0
    for k in range(NSTRAND):
        s -= 0.12 * ease((t - st[k]) / (du[k] + 0.3))
    return s


@nb.njit(cache=True, fastmath=True)
def raster(xs, ys, ws, ds, al, cov, dep, W, H):
    n = xs.shape[0]
    for s in range(n - 1):
        x0, y0, x1, y1 = xs[s], ys[s], xs[s + 1], ys[s + 1]
        w0, w1 = ws[s], ws[s + 1]
        hw = max(w0, w1) * 0.5 + 1.5
        ix0 = int(max(min(x0, x1) - hw, 0))
        ix1 = int(min(max(x0, x1) + hw + 1, W - 1))
        iy0 = int(max(min(y0, y1) - hw, 0))
        iy1 = int(min(max(y0, y1) + hw + 1, H - 1))
        if ix1 < ix0 or iy1 < iy0:
            continue
        vx, vy = x1 - x0, y1 - y0
        L2 = vx * vx + vy * vy + 1e-9
        a = al[s]
        for j in range(iy0, iy1 + 1):
            for i in range(ix0, ix1 + 1):
                px, py = i + 0.5 - x0, j + 0.5 - y0
                h = min(max((px * vx + py * vy) / L2, 0.0), 1.0)
                dx, dy = px - vx * h, py - vy * h
                d = np.sqrt(dx * dx + dy * dy)
                ww = (w0 + (w1 - w0) * h) * 0.5
                c = min(max(ww - d + 0.5, 0.0), 1.0) * a
                if c > cov[j, i]:
                    cov[j, i] = c
                dd = ds[s] + (ds[s + 1] - ds[s]) * h
                if c > 0.05 and dd < dep[j, i]:
                    dep[j, i] = dd


def draw(t, cam):
    """Returns ink coverage (H,W), ink depth (H,W), ribbon-calm mask (H,W)."""
    W, H = scene.W, scene.H
    cov = np.zeros((H, W), np.float64)
    dep = np.full((H, W), 1e9)
    covr = np.zeros((H, W), np.float64)
    depr = np.full((H, W), 1e9)
    sc = cloud_scale(t)
    for k in range(NSTRAND):
        P, wid, w, p = strand_world(k, t, cam, sc)
        sx, sy, z = scene.project(cam, P)
        wpx = np.maximum(wid * cam[12] / z, 0.9)
        al = np.ones_like(sx) * 0.95
        # tangled part and ribbon part drawn into separate layers
        sel_k = w < 0.5
        idx = np.arange(len(sx))
        for mask, cv, dp in ((sel_k, cov, dep), (~sel_k, covr, depr)):
            m = mask.copy()
            # include neighbours so the two layers join seamlessly
            m[1:] |= mask[:-1]
            m[:-1] |= mask[1:]
            if m.sum() < 2:
                continue
            # break into runs
            edges = np.flatnonzero(np.diff(m.astype(int)) != 0) + 1
            runs = np.split(idx, edges)
            for rr in runs:
                if len(rr) < 2 or not m[rr[0]]:
                    continue
                raster(sx[rr].astype(np.float64), sy[rr].astype(np.float64), wpx[rr].astype(np.float64),
                       z[rr].astype(np.float64), al[rr], cv, dp, W, H)
    return cov, dep, covr, depr
