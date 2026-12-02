"""terrain.py -- the fjord: two walls of dark gneiss, snow on every ledge, and a great white peak at its head.

The land is one height function h(x, z) in metres: a drowned glacial valley whose cliffs rise straight out of the
water, creased by ridged noise into aretes and couloirs, climbing beyond their crests to higher summits, and closed at
the far end by a massif and a single pyramid of a peak.  A low headland on the west shore carries the cabin.

The mountains are typeset, not scattered.  From each of the reference cameras of the shot we cast one ray through
every cell of a grid of text (rows of code, one line-height apart), and where a ray strikes rock a glyph is set on
the rock: its size chosen so it is a letter of about the same size on screen wherever it is (6 px on the near walls,
2.6 px on the far peaks, which makes them fine as an etching), its text continuous along the row.  Later cameras only
fill what earlier ones left bare.  This is level of detail by construction: near glyphs are crisp letters, far ones
are cheap splats, and there are no holes.

Every glyph also records the land's normal, its snow cover and its horizon in sixteen directions, so that each frame
the aurora can light it with shadows (light.py): snow takes the green of the curtains and the violet of the corona.
"""
import os, math, hashlib, functools
import numpy as np
from numba import njit, prange
from ..engine import noise as N, style as S, material
from . import path

CABIN = (-72.0, 215.0)                          # x, z of the cabin on its headland
BANDS = [(0.0, 800.0, 5.4), (800.0, 2200.0, 4.0), (2200.0, 5200.0, 3.1), (5200.0, 1e9, 2.5)]   # distance, em px
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "work", "cache")


@njit(cache=True)
def _sm(x):
    x = min(max(x, 0.0), 1.0); return x * x * (3.0 - 2.0 * x)


@njit(cache=True)
def centre(z):
    """the fjord's centre line: a gentle bend, swinging east beyond the head"""
    return 70.0 * math.sin(z / 1900.0) + 340.0 * _sm((z - 3000.0) / 5000.0)


@njit(cache=True)
def height(x, z):
    """the land, in metres above the water (negative under it)"""
    cx = centre(z)
    side = 1.0 if x > cx else -1.0
    w = 290.0 + 0.05 * z + 85.0 * N.fbm2(z / 650.0, side * 3.7, 3, 13)        # spurs and bays along the shore
    d = abs(x - cx) - w
    crest = 560.0 + 820.0 * N.ridged2(z / 1300.0, side * 4.1, 3, 11)           # summits, saddles, summits
    dd = max(d, 0.0)
    rise = 1.0 - math.exp(-dd / 210.0)
    h = crest * rise ** 0.75
    h += 700.0 * _sm((d - 650.0) / 2300.0) * (0.55 + 0.7 * N.fbm2(x / 2600.0, z / 2600.0, 3, 5))
    r = N.ridged2(x / 560.0, z / 560.0, 6, 23)
    h += (r - 0.42) * 420.0 * rise
    b = N.ridged2(z / 270.0 + 0.5 * N.noise2(x / 500.0, z / 500.0, 7), dd / 1100.0, 4, 61)   # buttresses up the walls
    h += (b - 0.45) * 300.0 * rise * (1.0 - 0.3 * rise)
    # couloirs: deep gullies cut straight down the walls, a big set and a fine set
    G = N.ridged2(z / 165.0 + 0.7 * N.noise2(x / 450.0, z / 450.0, 4), dd / 1300.0, 2, 43)
    h -= 120.0 * G * G * rise * (1.0 - 0.4 * rise)
    g = N.ridged2(z / 85.0 + 0.6 * N.noise2(x / 300.0, z / 300.0, 3), dd / 700.0, 3, 41)
    h -= 35.0 * g * rise * (1.0 - 0.5 * rise)
    # the head of the fjord: the floor climbs into a massif, crowned by one pyramid
    e = _sm((z - 5400.0) / 2200.0)
    m = e * (700.0 + 1100.0 * N.ridged2(x / 1500.0, z / 1500.0, 4, 77) + (r - 0.42) * 420.0)
    px, pz = cx + 230.0, 7000.0
    # the peak: a pyramid of four faces meeting in sharp aretes (the largest of four planes wins)
    q = 0.0
    for k in range(4):
        a = 0.35 + k * 1.5708 + 0.18 * math.sin(k * 2.3)
        q = max(q, (x - px) * math.cos(a) + (z - pz) * math.sin(a))
    q = q * 1.35 + 0.25 * math.sqrt((x - px) ** 2 + (z - pz) ** 2)
    pk = 2350.0 * max(1.0 - q / 2000.0, 0.0) ** 1.15 + (r - 0.42) * 340.0 * _sm(1.0 - q / 2000.0)
    m = max(m, pk)
    if d < 0.0:
        h = -10.0 + 0.04 * d
    h = max(h, m - 12.0) if m > 12.0 else h
    # the headland of the cabin: a low spit of rock from the west wall
    ax, az, bx, bz = -320.0, 190.0, CABIN[0] + 12.0, CABIN[1] + 4.0
    vx, vz = bx - ax, bz - az
    tt = min(max(((x - ax) * vx + (z - az) * vz) / (vx * vx + vz * vz), 0.0), 1.0)
    ds = math.sqrt((x - ax - vx * tt) ** 2 + (z - az - vz * tt) ** 2)
    spit = 5.5 * _sm(1.0 - ds / 46.0) + 3.0 * N.noise2(x / 9.0, z / 9.0, 9) * _sm(1.0 - ds / 40.0) - 1.2
    h = max(h, spit)
    return h


@njit(cache=True)
def vheight(x, z):
    out = np.empty(x.shape[0])
    for i in range(x.shape[0]): out[i] = height(x[i], z[i])
    return out


@njit(cache=True)
def normal(x, z, e):
    hx = (height(x + e, z) - height(x - e, z)) / (2 * e)
    hz = (height(x, z + e) - height(x, z - e)) / (2 * e)
    l = math.sqrt(hx * hx + 1.0 + hz * hz)
    return -hx / l, 1.0 / l, -hz / l


# ---- a tabulated copy of the height for fast ray marching: fine near, coarse far
FX0, FZ0, FD, FNX, FNZ = -2600.0, -400.0, 2.5, 2400, 3800      # fine: 6 x 9.5 km at 2.5 m
CX0, CZ0, CD, CNX, CNZ = -14000.0, -3000.0, 12.0, 2400, 2300   # coarse: 29 x 28 km at 12 m


@njit(cache=True, parallel=True)
def _tabulate(x0, z0, dx, nx, nz):
    out = np.empty((nz, nx), np.float32)
    for j in prange(nz):
        for i in range(nx):
            out[j, i] = height(x0 + i * dx, z0 + j * dx)
    return out


@njit(cache=True)
def _lookup(fine, coarse, x, z):
    u = (x - FX0) / FD; v = (z - FZ0) / FD
    if u >= 0 and v >= 0 and u < FNX - 1 and v < FNZ - 1:
        g = fine; x0 = 0
    else:
        u = (x - CX0) / CD; v = (z - CZ0) / CD
        if u < 0 or v < 0 or u >= CNX - 1 or v >= CNZ - 1:
            return -10.0
        g = coarse
    i = int(u); j = int(v); fu = u - i; fv = v - j
    return ((g[j, i] * (1 - fu) + g[j, i + 1] * fu) * (1 - fv) + (g[j + 1, i] * (1 - fu) + g[j + 1, i + 1] * fu) * fv)


@njit(cache=True)
def _march(fine, coarse, ox, oy, oz, dx, dy, dz, t0, tmax):
    """distance along the ray to the land, -1 for sky, -2 for water"""
    t = t0; prev = t0
    while t < tmax:
        py = oy + dy * t
        if py > 2700.0 and dy > 0: return -1.0
        if py < 0.0: return -2.0
        gap = py - _lookup(fine, coarse, ox + dx * t, oz + dz * t)
        if gap < 0.0:
            a = prev; b = t
            for k in range(22):
                mm = 0.5 * (a + b)
                if oy + dy * mm - _lookup(fine, coarse, ox + dx * mm, oz + dz * mm) < 0: b = mm
                else: a = mm
            if oy + dy * b < 0.15: return -2.0
            return b
        prev = t
        t += max(gap * 0.3, 0.012 * t + 0.05)
    return -1.0


@njit(cache=True, parallel=True)
def _march_par(fine, coarse, o, d, t0, tmax):
    """many rays at once, on all threads (only for the one-time typesetting, before any worker is forked)"""
    n = d.shape[0]; out = np.empty(n)
    for i in prange(n):
        out[i] = _march(fine, coarse, o[0], o[1], o[2], d[i, 0], d[i, 1], d[i, 2], t0[i], tmax)
    return out


@njit(cache=True)
def _march_many(fine, coarse, o, d, t0, tmax):
    """many rays at once, on one thread (per frame, inside a worker)"""
    n = d.shape[0]; out = np.empty(n)
    for i in range(n):
        out[i] = _march(fine, coarse, o[0], o[1], o[2], d[i, 0], d[i, 1], d[i, 2], t0[i], tmax)
    return out


@njit(cache=True, parallel=True)
def _horizon(fine, coarse, P, naz):
    """tangent of the horizon's elevation in naz directions around each point (its shadow map)"""
    n = P.shape[0]; out = np.empty((n, naz), np.float32)
    for i in prange(n):
        x, y, z = P[i, 0], P[i, 1] + 1.0, P[i, 2]
        for a in range(naz):
            th = 2 * math.pi * a / naz; cx, cz = math.sin(th), math.cos(th)
            best = -1.0; s = 6.0
            while s < 9000.0:
                h = _lookup(fine, coarse, x + cx * s, z + cz * s)
                tn = (h - y) / s
                if tn > best: best = tn
                s *= 1.12
            out[i, a] = best
    return out


def _key():
    src = open(__file__).read() + open(path.__file__).read()
    return hashlib.sha1(src.encode()).hexdigest()[:10]


@functools.lru_cache(maxsize=1)
def grids():
    return _tabulate(FX0, FZ0, FD, FNX, FNZ), _tabulate(CX0, CZ0, CD, CNX, CNZ)


def _place():
    """typeset the land from the reference cameras (see the module docstring)"""
    fine, coarse = grids()
    P_all, em_all, band_all, row_all, col_all = [], [], [], [], []
    for ci, cam in enumerate(path.references()):
        o = np.asarray(cam.pos, np.float64)
        # a coarse depth map first, to start each cell's ray just short of the land
        q = 4; ys, xs = np.mgrid[0:S.H // q + 1, 0:S.W // q + 1]
        dmap = _march_par(fine, coarse, o, cam.rays(xs.ravel() * q, ys.ravel() * q).reshape(-1, 3),
                           np.full(xs.size, 0.3), 30000.0).reshape(xs.shape)
        occ = None
        if P_all:
            P = np.concatenate(P_all); em = np.concatenate(em_all)
            sx, sy, z = cam.project(P)
            dist = np.linalg.norm(P - o, axis=1)
            ix = np.clip((sx / q).astype(int), 0, xs.shape[1] - 1); iy = np.clip((sy / q).astype(int), 0, xs.shape[0] - 1)
            dm = dmap[iy, ix]
            ok = (z > 1) & (sx > -40) & (sx < S.W + 40) & (sy > -40) & (sy < S.H + 40) & ((dm < 0) | (dist < dm * 1.04 + 8))
            occ = np.zeros((S.H + 80, S.W + 80), bool)
            empx = cam.focal * em / np.maximum(z, 1e-3)
            hw = np.maximum(0.31 * empx, 0.5); hh = np.maximum(0.64 * empx, 0.5)
            for a, b, c, d in zip((sx - hw)[ok], (sx + hw)[ok], (sy - hh)[ok], (sy + hh)[ok]):
                occ[max(int(c) + 40, 0):max(int(d) + 41, 0), max(int(a) + 40, 0):max(int(b) + 41, 0)] = True
        for bi, (d0, d1, epx) in enumerate(BANDS):
            # near walls are set in COLUMNS, text running down the fall line (glyphs are turned to it every frame);
            # far land in rows closed up tight: texture, not text
            if bi < 2: cw, lh = (S.LINE, 1.18)[bi] * epx, 0.62 * epx
            else: cw, lh = 0.62 * epx, (1.05, 0.98)[bi - 2] * epx
            gx = np.arange(-0.06 * S.W, 1.06 * S.W, cw); gy = np.arange(-0.04 * S.H, 1.04 * S.H, lh)
            X, Y = np.meshgrid(gx, gy); col = np.broadcast_to(np.arange(len(gx)), X.shape); row = np.broadcast_to(np.arange(len(gy))[:, None], X.shape)
            if bi < 2: col, row = row, col                                 # reading order runs down each column
            X, Y, col, row = X.ravel(), Y.ravel(), col.ravel(), row.ravel()
            # coarse depth around the cell: start the ray at 85% of the nearest land there
            ix = np.clip((X / q).astype(int), 0, xs.shape[1] - 2); iy = np.clip((Y / q).astype(int), 0, xs.shape[0] - 2)
            nb = np.stack([dmap[iy, ix], dmap[iy + 1, ix], dmap[iy, ix + 1], dmap[iy + 1, ix + 1]], -1)
            land = np.where(nb > 0, nb, np.inf).min(1)
            cand = np.isfinite(land) & (land * 1.25 > d0) & (land * 0.8 < d1)
            if occ is not None:
                cand &= ~occ[np.clip(Y.astype(int) + 40, 0, occ.shape[0] - 1), np.clip(X.astype(int) + 40, 0, occ.shape[1] - 1)]
            X, Y, col, row, land = X[cand], Y[cand], col[cand], row[cand], land[cand]
            D = cam.rays(X, Y)
            t = _march_par(fine, coarse, o, D, np.maximum(land * 0.85 - 5, 0.3), 30000.0)
            hit = (t > d0) & (t <= d1)
            P = o + D[hit] * t[hit, None]
            zc = (P - o) @ cam.basis()[2]
            P_all.append(P); em_all.append(epx * zc / cam.focal); band_all.append(np.full(len(P), bi))
            row_all.append(row[hit] + 100000 * (ci * 4 + bi)); col_all.append(col[hit])
    P = np.concatenate(P_all); em = np.concatenate(em_all); band = np.concatenate(band_all)
    row = np.concatenate(row_all); col = np.concatenate(col_all)
    # the surface: exact normals (smoothed with distance), snow, and the horizon in 16 directions
    dist = np.linalg.norm(P - np.asarray(path.camera(0).pos), axis=1)
    nrm = np.array([normal(x, z, max(2.0, 0.003 * d)) for x, z, d in zip(P[:, 0], P[:, 2], dist)])
    hor = _horizon(fine, coarse, P, 16)
    return dict(P=P, em=em, band=band, row=row, col=col, nrm=nrm, hor=hor)


@functools.lru_cache(maxsize=1)
def land():
    """the typeset land, computed once and cached on disk (keyed by the code of this file and the camera path)"""
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, "terrain_%s.npz" % _key())
    if os.path.exists(f):
        z = np.load(f); return {k: z[k] for k in z.files}
    d = _place()
    np.savez(f + ".tmp.npz", **d); os.replace(f + ".tmp.npz", f)
    return d


@functools.lru_cache(maxsize=1)
def surface():
    """per glyph: albedo (linear rgb), snow cover, and the characters (rows of terrain.py and on)"""
    L = land(); P, n = L["P"], L["nrm"]
    h = P[:, 1]; ny = n[:, 1]
    k = np.arange(len(P))
    patch = N.vfbm2(P[:, 0] / 140.0, P[:, 2] / 140.0, 4, 301)
    fine = N.vnoise2(P[:, 0] / 22.0, P[:, 2] / 22.0, 302)
    lo = 0.58 - 0.22 * N.ss(h, 300, 1300)
    snow = N.ss(ny + 0.35 * patch + 0.12 * fine, lo, lo + 0.16) * N.ss(h, 1.5, 8.0)
    # snow lies in the couloirs (where the land is concave) and on the ledges of the layered rock
    e = np.maximum(14.0, 0.006 * np.linalg.norm(P - np.asarray(path.camera(0).pos), axis=1))
    hs = (vheight(P[:, 0] + e, P[:, 2]) + vheight(P[:, 0] - e, P[:, 2]) + vheight(P[:, 0], P[:, 2] + e) + vheight(P[:, 0], P[:, 2] - e)) / 4
    concave = (hs - vheight(P[:, 0], P[:, 2])) / e
    snow = np.maximum(snow, N.ss(concave + 0.04 * patch, 0.05, 0.16) * N.ss(h, 30, 200))
    ledge = N.ss(np.sin(h / 13.0 + 9.0 * patch + 4.0 * fine), 0.6, 0.95) * N.ss(ny, 0.2, 0.45) * N.ss(h, 60, 300)
    ledge *= N.ss(N.vnoise2(P[:, 0] / 70.0, P[:, 2] / 70.0, 303), 0.05, 0.35)          # broken into short shelves
    snow = np.maximum(snow, 0.7 * ledge)
    snow = np.maximum(snow, N.ss(h + 260 * patch, 1350, 1700))                 # the summits are white
    snow = np.clip(snow, 0, 1)
    albedo = S.ROCK[None] * (0.18 + 0.14 * fine[:, None]) * (1 - snow[:, None]) + S.SNOW[None] * 0.92 * snow[:, None]
    return dict(albedo=albedo.astype(np.float32), snow=snow.astype(np.float32))


def fall(cam):
    """per glyph, the in-picture angle of the land's fall line (straight down a gully), for the glyph's baseline"""
    L = land(); P, n = L["P"], L["nrm"]
    ny = np.maximum(n[:, 1], 0.05)
    d = np.stack([n[:, 0], -(n[:, 0] ** 2 + n[:, 2] ** 2) / ny, n[:, 2]], -1)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    x0, y0, _ = cam.project(P); x1, y1, _ = cam.project(P + d * L["em"][:, None])
    flat = ny > 0.93                                                         # level snow: keep the rows level
    return np.where(flat, 0.0, np.arctan2(y1 - y0, x1 - x0))


def text(atl):
    """the characters: each row of the typesetting grid is a run of the program, read from terrain.py on"""
    L = land(); ch, cl = material.stream("world/terrain.py", atl)
    k = (L["row"].astype(np.int64) * 977 + L["col"]) % len(ch)
    return ch[k], cl[k]
