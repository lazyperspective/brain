#!/usr/bin/env python3
"""IMPOSSIBLE SPACE -- an endless Penrose staircase, rendered from real geometry.

The staircase is a REAL 3D object: an open spiral of stone steps whose two ends are
separated by a vector d that points exactly along the (orthographic) line of sight.
From the camera, d projects to zero, so the top step lands visually on the bottom
step and the loop closes.  The camera drifts; every frame the geometry is re-solved
(tread depths of two flights change by ~2%) so the gap stays aligned with the view.

Renderer: numpy orthographic box/ellipsoid ray-caster (2x supersampled).  Light =
soft sun (jittered shadow maps) + sky light (32-direction shadow-map ambient occlusion).

usage:  render.py still <frame> out.png  |  render.py video out.mp4
"""
import math
import subprocess
import sys

import numpy as np
from scipy import ndimage

W, H = 1080, 1350
SS = 2
FPS = 30
NF = 90  # 3.0 s seamless loop
T0 = 400.0


def hexlin(h):
    h = h.lstrip('#')
    c = np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


SAND = hexlin('#dcb88e')
SAND_TOP = hexlin('#e4c79f')
SAND_IN = hexlin('#c99a6e')
ROBE = hexlin('#a8432e')
HOOD = hexlin('#8e3324')
WINDOW = hexlin('#3a4d68')
SKY_ZEN = hexlin('#3f86c9')
SKY_HOR = hexlin('#bfe0f4')
HAZE = hexlin('#d6eaf6')
SUN_COL = hexlin('#fff0d8') * 2.2
BOUNCE = hexlin('#e9b98a')

# ------------------------------------------------------------------ geometry
DELTA = 0.32      # riser
TREAD = 1.0
WID = 2.4         # stair width
NA, NB, N3, N4, N1 = 2, 2, 4, 10, 10
YFLOOR = -70.0
NSTEP = NA + 1 + N3 + 1 + N4 + 1 + N1 + 1 + NB  # 32
NFIG = 8


def cam_angles(t):
    ph = 2 * math.pi * t / (NF / FPS)
    az = math.radians(45.0 + 3.0 * math.sin(ph))
    el = math.radians(50.0 + 1.6 * math.sin(ph + 1.3))
    return az, el


def basis(az, el):
    c = np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
    r = np.array([math.cos(az), 0.0, -math.sin(az)])
    v = -c
    u = np.cross(r, v)
    return r, u, c


def build(az, el):
    """returns list of steps: dict(bmin,bmax,beta,center,top,kind)"""
    Htot = NSTEP * DELTA
    k = Htot / math.sin(el)
    dvec = k * np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
    dhx, dhz = dvec[0], dvec[2]
    w1 = (dhx + N3 * TREAD) / N1
    w4 = (dhz + (NA + NB) * TREAD) / N4
    seq = []
    seq += [('A', -2, TREAD)] * NA          # dir index: 0:+x 1:+z 2:-x(-) ... use vectors below
    seq += [('C2', -2, None)]
    seq += [('F3', -1, TREAD)] * N3
    seq += [('C3', -1, None)]
    seq += [('F4', 2, w4)] * N4
    seq += [('C4', 2, None)]
    seq += [('F1', 1, w1)] * N1
    seq += [('C1', 1, None)]
    seq += [('B', -2, TREAD)] * NB
    dirs = {1: np.array([1.0, 0.0]), -1: np.array([-1.0, 0.0]), 2: np.array([0.0, 1.0]), -2: np.array([0.0, -1.0])}
    nxt = {'C2': -1, 'C3': 2, 'C4': 1, 'C1': -2}
    p = np.array([0.0, 0.0])
    steps = []
    for i, (name, di, w) in enumerate(seq):
        D = dirs[di]
        Pp = np.array([-D[1], D[0]])
        top = i * DELTA
        beta = 1.0 if name in ('C4', 'F1', 'C1', 'B') else 0.0
        if w is None:
            a = p
            b = p + WID * D
            cen = p + WID / 2 * D
            p = cen + WID / 2 * dirs[nxt[name]]
        else:
            a = p
            b = p + w * D
            cen = p + w / 2 * D
            p = b
        c1 = a + Pp * WID / 2
        c2 = b - Pp * WID / 2
        lo = np.minimum(c1, c2)
        hi = np.maximum(c1, c2)
        steps.append(dict(bmin=np.array([lo[0], YFLOOR, lo[1]]), bmax=np.array([hi[0], top, hi[1]]),
                          beta=beta, center=np.array([cen[0], top, cen[1]]), name=name, idx=i))
    return steps, dvec


def figures(t, steps, dvec):
    """procession of hooded figures; seamless over NF frames (each advances NSTEP/NFIG steps)."""
    per = NSTEP / NFIG
    out = []
    for f in range(NFIG):
        sigma = (f * per + per * (t / (NF / FPS)) + 0.15) % NSTEP
        j = int(math.floor(sigma))
        fr = sigma - j
        j2 = (j + 1) % NSTEP
        p0 = steps[j]['center'].copy()
        p1 = steps[j2]['center'].copy()
        if j2 == 0:          # crossing the seam: continue in the virtual frame
            p1 = p1 + dvec
        # move on tread, hop up the riser in the middle of the stride
        e = fr * fr * (3 - 2 * fr)
        pos = p0 + (p1 - p0) * e
        y = p0[1] + (p1[1] - p0[1]) * (np.clip((fr - 0.25) / 0.5, 0, 1))
        bob = 0.07 * math.sin(math.pi * fr)
        pos[1] = y + bob
        if j2 == 0 and fr > 0.5:
            pos = pos - dvec
        heading = (p1 - p0)[[0, 2]]
        heading = heading / (np.linalg.norm(heading) + 1e-9)
        out.append((pos, heading))
    return out


def fig_ellipsoids(figs):
    ells = []
    for pos, hd in figs:
        h3 = np.array([hd[0], 0, hd[1]])
        ells.append((pos + np.array([0, 0.40, 0]), np.array([0.21, 0.42, 0.21]), 1))     # robe
        ells.append((pos + np.array([0, 0.86, 0]) + h3 * 0.03, np.array([0.135, 0.15, 0.135]), 2))  # hood
    return ells


# ------------------------------------------------------------------ rasteriser
class View:
    def __init__(self, r, u, c, X0, Y0, pix, nx, ny):
        self.r, self.u, self.c = r, u, c
        self.X0, self.Y0, self.pix, self.nx, self.ny = X0, Y0, pix, nx, ny
        self.v = -c

    def to_pix(self, P):
        X = P @ self.r
        Y = P @ self.u
        fx = (X - self.X0) / self.pix + self.nx / 2 - 0.5
        fy = self.ny / 2 - 0.5 - (Y - self.Y0) / self.pix
        return fx, fy


def raster(view, boxes, ells, gbuf=False):
    nx, ny = view.nx, view.ny
    z = np.full((ny, nx), np.inf, np.float32)
    if gbuf:
        oid = np.full((ny, nx), -1, np.int32)
        nrm = np.zeros((ny, nx, 3), np.float32)
    r, u, c, v = view.r, view.u, view.c, view.v
    inv = 1.0 / np.where(np.abs(v) < 1e-7, 1e-7, v)

    def region(P8):
        fx, fy = view.to_pix(P8)
        x0, x1 = max(0, int(math.floor(fx.min()))), min(nx, int(math.ceil(fx.max())) + 1)
        y0, y1 = max(0, int(math.floor(fy.min()))), min(ny, int(math.ceil(fy.max())) + 1)
        if x0 >= x1 or y0 >= y1:
            return None
        Xs = view.X0 + (np.arange(x0, x1) - nx / 2 + 0.5) * view.pix
        Ys = view.Y0 + (ny / 2 - 0.5 - np.arange(y0, y1)) * view.pix
        O = Xs[None, :, None] * r + Ys[:, None, None] * u + T0 * c
        return x0, x1, y0, y1, O

    for bi, (bmin, bmax) in enumerate(boxes):
        P8 = np.array([[bmin[0] if i & 1 else bmax[0], bmin[1] if i & 2 else bmax[1], bmin[2] if i & 4 else bmax[2]] for i in range(8)])
        reg = region(P8)
        if reg is None:
            continue
        x0, x1, y0, y1, O = reg
        t1 = (bmin - O) * inv
        t2 = (bmax - O) * inv
        tmn = np.minimum(t1, t2)
        tmx = np.maximum(t1, t2)
        tn = tmn.max(-1)
        tf = tmx.min(-1)
        hit = (tn <= tf) & (tn < z[y0:y1, x0:x1])
        if not hit.any():
            continue
        z[y0:y1, x0:x1] = np.where(hit, tn, z[y0:y1, x0:x1])
        if gbuf:
            ax = tmn.argmax(-1)
            nn = np.zeros(ax.shape + (3,), np.float32)
            for a in range(3):
                nn[..., a] = np.where(ax == a, -np.sign(v[a]), 0)
            oid[y0:y1, x0:x1] = np.where(hit, bi, oid[y0:y1, x0:x1])
            nrm[y0:y1, x0:x1] = np.where(hit[..., None], nn, nrm[y0:y1, x0:x1])
    for ei, (cen, rad, mat) in enumerate(ells):
        P8 = np.array([cen + rad * np.array([sx, sy, sz]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        reg = region(P8)
        if reg is None:
            continue
        x0, x1, y0, y1, O = reg
        Oc = (O - cen) / rad
        Dd = v / rad
        a = Dd @ Dd
        b = (Oc * Dd).sum(-1)
        cc = (Oc * Oc).sum(-1) - 1
        disc = b * b - a * cc
        tt = (-b - np.sqrt(np.maximum(disc, 0))) / a
        hit = (disc > 0) & (tt < z[y0:y1, x0:x1])
        if not hit.any():
            continue
        z[y0:y1, x0:x1] = np.where(hit, tt, z[y0:y1, x0:x1])
        if gbuf:
            Ph = O + tt[..., None] * v
            nn = (Ph - cen) / rad ** 2
            nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
            oid[y0:y1, x0:x1] = np.where(hit, 10000 + ei, oid[y0:y1, x0:x1])
            nrm[y0:y1, x0:x1] = np.where(hit[..., None], nn, nrm[y0:y1, x0:x1])
    if gbuf:
        return z, oid, nrm
    return z


def shadow_view(omega, bounds_c, bounds_r, res):
    # orthographic view looking along -omega, covering a sphere of radius bounds_r at bounds_c
    up0 = np.array([0, 1.0, 0]) if abs(omega[1]) < 0.95 else np.array([1.0, 0, 0])
    r = np.cross(up0, omega)
    r /= np.linalg.norm(r)
    u = np.cross(omega, r)
    pix = 2 * bounds_r / res
    return View(r, u, omega, bounds_c @ r, bounds_c @ u, pix, res, res)


def lookup_nn(view, zmap, P, bias):
    fx, fy = view.to_pix(P)
    tP = T0 - P @ view.c
    xi = np.clip(np.rint(fx).astype(np.int32), 0, view.nx - 1)
    yi = np.clip(np.rint(fy).astype(np.int32), 0, view.ny - 1)
    return (tP - bias <= zmap[yi, xi]).astype(np.float32)


def lookup(view, zmap, P, bias):
    fx, fy = view.to_pix(P)
    tP = T0 - P @ view.c
    x0 = np.floor(fx).astype(np.int32)
    y0 = np.floor(fy).astype(np.int32)
    ax = (fx - x0).astype(np.float32)
    ay = (fy - y0).astype(np.float32)
    nx, ny = view.nx, view.ny
    res = np.zeros(P.shape[0], np.float32)
    for dx, dy, wgt in ((0, 0, (1 - ax) * (1 - ay)), (1, 0, ax * (1 - ay)), (0, 1, (1 - ax) * ay), (1, 1, ax * ay)):
        xi = np.clip(x0 + dx, 0, nx - 1)
        yi = np.clip(y0 + dy, 0, ny - 1)
        vis = (tP - bias <= zmap[yi, xi]).astype(np.float32)
        res += vis * wgt
    return res


def hemi_dirs(n):
    out = []
    ga = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        y = 1 - (i + 0.5) / n          # uniform in solid angle over the upper hemisphere
        y = max(y, 0.04)
        rr = math.sqrt(max(0, 1 - y * y))
        a = i * ga
        out.append(np.array([rr * math.cos(a), y, rr * math.sin(a)]))
    return out


AO_DIRS = hemi_dirs(32)
SUN = np.array([-0.52, 0.70, 0.50])
SUN /= np.linalg.norm(SUN)


def sun_dirs(n, spread=0.035):
    rng = np.random.default_rng(3)
    out = []
    t1 = np.cross(SUN, [0, 1, 0])
    t1 /= np.linalg.norm(t1)
    t2 = np.cross(SUN, t1)
    for i in range(n):
        a = 2 * math.pi * (i + rng.random() * 0.5) / n
        rr = spread * math.sqrt((i + 0.5) / n)
        d = SUN + t1 * rr * math.cos(a) + t2 * rr * math.sin(a)
        out.append(d / np.linalg.norm(d))
    return out


SUN_DIRS = sun_dirs(10)


def sky_rad(d):
    y = np.clip(d[..., 1], 0, 1)
    return (SKY_HOR + (SKY_ZEN - SKY_HOR) * (y ** 0.6)[..., None]) * 1.05


# ------------------------------------------------------------------ helpers
def hash2(a, b):
    x = np.sin(a * 127.1 + b * 311.7) * 43758.5453
    return x - np.floor(x)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def vnoise(x, y, seed=0):
    xi, yi = np.floor(x), np.floor(y)
    xf, yf = x - xi, y - yi
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    h = lambda i, j: hash2(xi + i + seed * 17.0, yi + j + seed * 31.0)
    return (h(0, 0) * (1 - u) + h(1, 0) * u) * (1 - v) + (h(0, 1) * (1 - u) + h(1, 1) * u) * v


def fbm(x, y, oct=4):
    s, a, f = 0, 0.5, 1.0
    for i in range(oct):
        s = s + a * vnoise(x * f, y * f, i)
        a *= 0.5
        f *= 2.0
    return s


def tonemap(x):
    x = np.maximum(x, 0)
    y = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
    y = np.clip(y, 0, 1)
    return np.where(y <= 0.0031308, 12.92 * y, 1.055 * y ** (1 / 2.4) - 0.055)


# ------------------------------------------------------------------ framing (fixed)
def framing():
    az, el = cam_angles(0.0)
    az, el = math.radians(45), math.radians(50)
    r, u, c = basis(az, el)
    steps, dvec = build(az, el)
    pts = np.array([s['bmax'] for s in steps] + [[s['bmin'][0], s['bmax'][1], s['bmin'][2]] for s in steps])
    X = pts @ r
    Y = pts @ u
    span = X.max() - X.min()
    pix = span / (W * SS * 0.80)
    Xc = (X.max() + X.min()) / 2
    Ytop = Y.max()
    # place the top of the structure ~17% from the top of frame
    Y0 = Ytop - (0.5 - 0.17) * H * SS * pix
    return Xc, Y0, pix


FRAME = None


def render(f):
    global FRAME
    if FRAME is None:
        FRAME = framing()
    Xc, Y0, pix = FRAME
    t = f / FPS
    az, el = cam_angles(t)
    r, u, c = basis(az, el)
    steps, dvec = build(az, el)
    figs = figures(t, steps, dvec)
    ells = fig_ellipsoids(figs)
    boxes = [(s['bmin'], s['bmax']) for s in steps]
    # anchor the rotation on the structure centre so the drift is a gentle sway, not a slide
    cen = np.mean([s['center'] for s in steps], 0)
    cen[1] = NSTEP * DELTA * 0.5
    cam0 = basis(math.radians(45), math.radians(50))
    X0 = Xc + cen @ r - cen @ cam0[0]
    Y0f = Y0 + cen @ u - cen @ cam0[1]
    nx, ny = W * SS, H * SS
    view = View(r, u, c, X0, Y0f, pix, nx, ny)
    z, oid, nrm = raster(view, boxes, ells, gbuf=True)

    hit = np.isfinite(z)
    # sky background
    yy = np.linspace(0, 1, ny, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, nx, dtype=np.float32)[None, :]
    sky = SKY_ZEN * (1 - yy[..., None]) ** 1.4 + SKY_HOR * (1 - (1 - yy[..., None]) ** 1.4)
    sky = sky * 0.95
    cl = fbm(xx * 3.0 + 0.5, yy * 7.0, 5)
    cl = smoothstep(0.55, 0.85, cl) * smoothstep(0.15, 0.6, yy) * 0.25
    sky = sky + (HAZE * 1.1 - sky) * cl[..., None]
    img = sky.copy()

    idx = np.nonzero(hit)
    Xs = X0 + (idx[1] - nx / 2 + 0.5) * pix
    Ys = Y0f + (ny / 2 - 0.5 - idx[0]) * pix
    tz = z[idx]
    P = Xs[:, None] * r + Ys[:, None] * u + T0 * c + tz[:, None] * (-c)
    N = nrm[idx]
    ids = oid[idx]
    isbox = ids < 10000

    # ---- lighting maps (ghost of the last step placed before the first, for consistent contact shading)
    last = steps[-1]
    ghost = (last['bmin'] - dvec, last['bmax'] - dvec)
    lboxes = boxes + [ghost]
    lo = np.array([min(b[0][0] for b in boxes), 0, min(b[0][2] for b in boxes)])
    hi = np.array([max(b[1][0] for b in boxes), NSTEP * DELTA, max(b[1][2] for b in boxes)])
    bc = (lo + hi) / 2
    bc[1] = NSTEP * DELTA / 2 - 6
    br = np.linalg.norm(hi - lo) / 2 + 12
    Pn = (P + N * 0.02).astype(np.float32)
    sunv = np.zeros(len(P), np.float32)
    for d in SUN_DIRS:
        sv = shadow_view(d, bc, br, 1400)
        zm = raster(sv, lboxes, ells)
        sunv += lookup(sv, zm, Pn, 0.03)
    sunv /= len(SUN_DIRS)
    skyl = np.zeros((len(P), 3), np.float32)
    aoavg = np.zeros(len(P), np.float32)
    Pa = (P + N * 0.06).astype(np.float32)
    for d in AO_DIRS:
        sv = shadow_view(d, bc, br, 560)
        zm = raster(sv, lboxes, ells)
        vis = lookup_nn(sv, zm, Pa, 0.08)
        cosw = np.clip(N @ d, 0, 1)
        skyl += (vis * cosw)[:, None] * sky_rad(d[None])[0]
        aoavg += vis
    skyl *= 2.0 / len(AO_DIRS)
    aoavg /= len(AO_DIRS)

    # ---- materials
    beta = np.zeros(len(P), np.float32)
    names = np.array([s['name'] for s in steps])
    sidx = np.where(isbox, ids, 0)
    betas = np.array([s['beta'] for s in steps], np.float32)
    beta = np.where(isbox, betas[sidx], 0)
    Pv = P - beta[:, None] * dvec[None]       # virtual coordinates (consistent across the seam)
    tops = np.array([s['bmax'][1] for s in steps])
    top_here = tops[sidx]
    up = N[:, 1] > 0.5
    vert = np.abs(N[:, 1]) < 0.5
    alb = np.tile(SAND, (len(P), 1))
    # treads: per-step tint + crisp nosing
    stept = hash2(sidx.astype(np.float32), 3.0)
    alb = np.where(up[:, None], SAND_TOP * (0.94 + 0.10 * stept)[:, None], alb)
    # stone courses on vertical faces (virtual coords)
    hcoord = np.where(np.abs(N[:, 0]) > 0.5, Pv[:, 2], Pv[:, 0])
    yv = Pv[:, 1]
    course = 0.55
    row = np.floor(yv / course)
    off = (row % 2) * 0.6
    col = np.floor((hcoord + off) / 1.2)
    fy = yv / course - row
    fx = (hcoord + off) / 1.2 - col
    jpx = pix * 0.8
    mort = np.minimum(np.minimum(fy, 1 - fy) * course, np.minimum(fx, 1 - fx) * 1.2)
    mort_a = 1 - smoothstep(0.012, 0.012 + jpx, mort)
    btint = 0.92 + 0.12 * hash2(row + 0.31 * N[:, 0] * 7, col + 0.17 * N[:, 2] * 5)
    vfac = btint * (1 - 0.18 * mort_a)
    alb = np.where(vert[:, None], alb * vfac[:, None], alb)
    # stone grain
    g = fbm(Pv[:, 0] * 2.3 + Pv[:, 1] * 1.7, Pv[:, 2] * 2.3 - Pv[:, 1] * 1.1, 4)
    alb = alb * (0.93 + 0.12 * g)[:, None]
    # windows on the outer facades (front +z and right +x), arched, in virtual coordinates
    outer = vert & isbox & (((N[:, 2] > 0.5) & np.isin(names[sidx], ['F1', 'C4', 'C1'])) |
                            ((N[:, 0] > 0.5) & np.isin(names[sidx], ['A', 'B', 'C1', 'C2'])))
    wsp = 2.4
    wx = (hcoord / wsp) % 1.0 - 0.5
    wwid = 0.17
    winy = []
    win = np.zeros(len(P), np.float32)
    for ytop in (-5.2, -10.2, -15.2, -20.2, -25.2):
        yb = ytop - 2.1
        archc = ytop - wwid * wsp
        inrect = (np.abs(wx) * wsp < wwid * wsp) & (yv < archc) & (yv > yb)
        inarch = (np.hypot(wx * wsp, yv - archc) < wwid * wsp) & (yv >= archc)
        win = np.maximum(win, (inrect | inarch).astype(np.float32))
    win = win * outer
    alb = np.where(win[:, None] > 0, WINDOW, alb)
    # courtyard (inner) faces a little deeper in tone
    inner = vert & isbox & ~outer & (win == 0)
    alb = np.where(inner[:, None], alb * (SAND_IN / SAND), alb)
    # figures
    fig = ~isbox
    eid = np.where(fig, ids - 10000, 0)
    fmat = np.array([e[2] for e in ells])[eid] if len(ells) else np.zeros(len(P))
    alb = np.where((fig & (fmat == 1))[:, None], ROBE, alb)
    alb = np.where((fig & (fmat == 2))[:, None], HOOD, alb)

    # ---- shading
    ndl = np.clip(N @ SUN, 0, 1)
    direct = (sunv * ndl)[:, None] * SUN_COL
    bounce = BOUNCE * (0.18 * np.clip(-N[:, 1] * 0.5 + 0.5, 0, 1) * (0.4 + 0.6 * aoavg))[:, None]
    # warm light bouncing off lit treads onto risers
    bounce += BOUNCE * (0.10 * vert * aoavg)[:, None]
    win_dark = np.where(win > 0, 0.35, 1.0)[:, None]
    colr = alb * (direct * win_dark + skyl * 0.62 + bounce)
    # fresnel sheen on the robes
    # haze: the tower dissolves into the sky below (virtual height)
    hz = smoothstep(-4.0, -30.0, yv)
    hz = np.where(fig, 0, hz)
    skyp = sky[idx]
    colr = colr * (1 - hz[:, None]) + (skyp * 0.6 + HAZE * 0.5) * hz[:, None]
    img[idx] = colr

    # ---- downsample + grade
    img = img.reshape(H, SS, W, SS, 3).mean((1, 3))
    lum = img.mean(-1, keepdims=True)
    glow = ndimage.gaussian_filter(np.clip(img - 1.1, 0, None), (12, 12, 0))
    img = img + glow * 0.12
    o = tonemap(img * 0.95)
    yv_, xv_ = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.18 * (((xv_ - W / 2) / W) ** 2 + ((yv_ - H / 2) / H) ** 2) * 2
    o = o * vig[..., None]
    rng = np.random.default_rng(f)
    o = o + rng.normal(0, 0.006, o.shape).astype(np.float32)
    return (np.clip(o, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == '__main__':
    from PIL import Image
    if sys.argv[1] == 'still':
        Image.fromarray(render(int(sys.argv[2]))).save(sys.argv[3])
    elif sys.argv[1] == 'video':
        out = sys.argv[2]
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                              '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '16',
                              '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out],
                             stdin=subprocess.PIPE)
        import multiprocessing as mp
        nw = int(sys.argv[3]) if len(sys.argv) > 3 else 2
        with mp.Pool(nw) as pool:
            for f, fr in enumerate(pool.imap(render, range(NF))):
                p.stdin.write(fr.tobytes())
                print('frame', f, flush=True)
        p.stdin.close()
        p.wait()
