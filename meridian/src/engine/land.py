"""land.py -- any landscape, typeset: the fjord's method made general (dunes, beaches, whatever a place needs).

A place gives a height function (vectorised over arrays of x, z, in metres), the boxes over which to tabulate it
(fine near, coarse far), the cameras its shot will be seen from, and its distance bands with their glyph sizes.
From each camera one ray is cast through every cell of a text grid; where it strikes the land a glyph is set there,
sized to be the band's letter size on screen; later cameras fill only what earlier ones left bare.  Each glyph keeps
its normal and its horizon in sixteen directions (the land's own shadow map), so any light (the moon, a wave of
living light) can light it with shadows through light.irradiance.  The result is cached on disk by the place's code.
"""
import os, math, hashlib, functools
import numpy as np
from numba import njit, prange
from . import style as S

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work", "cache")


@njit(cache=True)
def lookup(fine, coarse, G, x, z):
    u = (x - G[0]) / G[2]; v = (z - G[1]) / G[2]
    if u >= 0 and v >= 0 and u < G[3] - 1 and v < G[4] - 1:
        g = fine
    else:
        u = (x - G[5]) / G[7]; v = (z - G[6]) / G[7]
        if u < 0 or v < 0 or u >= G[8] - 1 or v >= G[9] - 1:
            return G[10]
        g = coarse
    i = int(u); j = int(v); fu = u - i; fv = v - j
    return ((g[j, i] * (1 - fu) + g[j, i + 1] * fu) * (1 - fv) + (g[j + 1, i] * (1 - fu) + g[j + 1, i + 1] * fu) * fv)


@njit(cache=True)
def march(fine, coarse, G, ox, oy, oz, dx, dy, dz, t0, tmax):
    """distance to the land along a ray; -1 for sky"""
    t = t0; prev = t0
    while t < tmax:
        py = oy + dy * t
        if py > G[11] and dy > 0: return -1.0
        gap = py - lookup(fine, coarse, G, ox + dx * t, oz + dz * t)
        if gap < 0.0:
            a = prev; b = t
            for k in range(22):
                mm = 0.5 * (a + b)
                if oy + dy * mm - lookup(fine, coarse, G, ox + dx * mm, oz + dz * mm) < 0: b = mm
                else: a = mm
            return b
        prev = t
        t += max(gap * 0.3, 0.008 * t + 0.02)
    return -1.0


@njit(cache=True, parallel=True)
def march_par(fine, coarse, G, o, d, t0, tmax):
    n = d.shape[0]; out = np.empty(n)
    for i in prange(n):
        out[i] = march(fine, coarse, G, o[0], o[1], o[2], d[i, 0], d[i, 1], d[i, 2], t0[i], tmax)
    return out


@njit(cache=True)
def march_many(fine, coarse, G, o, d, t0, tmax):
    n = d.shape[0]; out = np.empty(n)
    for i in range(n):
        out[i] = march(fine, coarse, G, o[0], o[1], o[2], d[i, 0], d[i, 1], d[i, 2], t0[i], tmax)
    return out


@njit(cache=True, parallel=True)
def horizon(fine, coarse, G, P, naz, reach):
    n = P.shape[0]; out = np.empty((n, naz), np.float32)
    for i in prange(n):
        x, y, z = P[i, 0], P[i, 1] + 0.05 * reach / 100.0, P[i, 2]
        for a in range(naz):
            th = 2 * math.pi * a / naz; cx, cz = math.sin(th), math.cos(th)
            best = -1.0; s = reach / 600.0
            while s < reach:
                tn = (lookup(fine, coarse, G, x + cx * s, z + cz * s) - y) / s
                if tn > best: best = tn
                s *= 1.12
            out[i, a] = best
    return out


class Land:
    def __init__(self, name, vheight, fine, coarse, cameras, bands, key, floor=-10.0, ceiling=3000.0, reach=3000.0):
        """fine, coarse: (x0, z0, step, nx, nz); bands: [(d0, d1, em px, columns?)]; key: text the cache depends on"""
        self.name, self.vheight, self.fine_box, self.coarse_box = name, vheight, fine, coarse
        self.cameras, self.bands, self.key, self.reach = cameras, bands, key, reach
        self.G = np.array(list(fine) + list(coarse) + [floor, ceiling], np.float64)

    @functools.cached_property
    def grids(self):
        out = []
        for x0, z0, d, nx, nz in (self.fine_box, self.coarse_box):
            xs = x0 + np.arange(nx) * d; g = np.empty((nz, nx), np.float32)
            for j in range(nz):
                g[j] = self.vheight(xs, np.full(nx, z0 + j * d))
            out.append(g)
        return tuple(out)

    def depth(self, o, D, tmax=30000.0):
        fine, coarse = self.grids
        return march_many(fine, coarse, self.G, np.asarray(o, np.float64), D, np.full(len(D), 0.1), tmax)

    def normals(self, P, eps):
        hx = (self.vheight(P[:, 0] + eps, P[:, 2]) - self.vheight(P[:, 0] - eps, P[:, 2])) / (2 * eps)
        hz = (self.vheight(P[:, 0], P[:, 2] + eps) - self.vheight(P[:, 0], P[:, 2] - eps)) / (2 * eps)
        n = np.stack([-hx, np.ones(len(P)), -hz], -1)
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    def _place(self):
        fine, coarse = self.grids
        P_all, em_all, band_all, row_all, col_all = [], [], [], [], []
        q = 4; ys, xs = np.mgrid[0:S.H // q + 1, 0:S.W // q + 1]
        for ci, cam in enumerate(self.cameras):
            o = np.asarray(cam.pos, np.float64)
            dmap = march_par(fine, coarse, self.G, o, cam.rays(xs.ravel() * q, ys.ravel() * q).reshape(-1, 3),
                             np.full(xs.size, 0.1), 30000.0).reshape(xs.shape)
            occ = None
            if P_all:
                P = np.concatenate(P_all); em = np.concatenate(em_all)
                sx, sy, z = cam.project(P); dist = np.linalg.norm(P - o, axis=1)
                ix = np.clip((sx / q).astype(int), 0, xs.shape[1] - 1); iy = np.clip((sy / q).astype(int), 0, xs.shape[0] - 1)
                dm = dmap[iy, ix]
                ok = (z > 0.1) & (sx > -40) & (sx < S.W + 40) & (sy > -40) & (sy < S.H + 40) & ((dm < 0) | (dist < dm * 1.04 + 1))
                occ = np.zeros((S.H + 80, S.W + 80), bool)
                empx = cam.focal * em / np.maximum(z, 1e-3)
                hw = np.maximum(0.33 * empx, 0.5); hh = np.maximum(0.6 * empx, 0.5)
                for a, b, c, d in zip((sx - hw)[ok], (sx + hw)[ok], (sy - hh)[ok], (sy + hh)[ok]):
                    occ[max(int(c) + 40, 0):max(int(d) + 41, 0), max(int(a) + 40, 0):max(int(b) + 41, 0)] = True
            for bi, (d0, d1, epx) in enumerate(self.bands):
                cw, lh = 0.62 * epx, 1.12 * epx
                gx = np.arange(-0.06 * S.W, 1.06 * S.W, cw); gy = np.arange(-0.04 * S.H, 1.04 * S.H, lh)
                X, Y = np.meshgrid(gx, gy)
                col = np.broadcast_to(np.arange(len(gx)), X.shape).ravel(); row = np.broadcast_to(np.arange(len(gy))[:, None], X.shape).ravel()
                X, Y = X.ravel(), Y.ravel()
                ix = np.clip((X / q).astype(int), 0, xs.shape[1] - 2); iy = np.clip((Y / q).astype(int), 0, xs.shape[0] - 2)
                nb = np.stack([dmap[iy, ix], dmap[iy + 1, ix], dmap[iy, ix + 1], dmap[iy + 1, ix + 1]], -1)
                landd = np.where(nb > 0, nb, np.inf).min(1)
                cand = np.isfinite(landd) & (landd * 1.25 > d0) & (landd * 0.8 < d1)
                if occ is not None:
                    cand &= ~occ[np.clip(Y.astype(int) + 40, 0, occ.shape[0] - 1), np.clip(X.astype(int) + 40, 0, occ.shape[1] - 1)]
                X, Y, col, row, landd = X[cand], Y[cand], col[cand], row[cand], landd[cand]
                D = cam.rays(X, Y)
                t = march_par(fine, coarse, self.G, o, D, np.maximum(landd * 0.85 - 1, 0.1), 30000.0)
                hit = (t > d0) & (t <= d1)
                P = o + D[hit] * t[hit, None]
                zc = (P - o) @ cam.basis()[2]
                P_all.append(P); em_all.append(epx * zc / cam.focal); band_all.append(np.full(len(P), bi))
                row_all.append(row[hit] + 100000 * (ci * 8 + bi)); col_all.append(col[hit])
        P = np.concatenate(P_all)
        dist = np.linalg.norm(P - np.asarray(self.cameras[0].pos), axis=1)
        nrm = self.normals(P, np.maximum(0.05, 0.002 * dist))
        hor = horizon(fine, coarse, self.G, P, 16, self.reach)
        return dict(P=P, em=np.concatenate(em_all), band=np.concatenate(band_all), row=np.concatenate(row_all),
                    col=np.concatenate(col_all), nrm=nrm, hor=hor)

    @functools.cached_property
    def glyphs(self):
        os.makedirs(CACHE, exist_ok=True)
        cams = repr([(tuple(np.round(c.pos, 3)), c.yaw, c.pitch, c.roll, c.focal) for c in self.cameras])
        k = hashlib.sha1((self.key + cams + repr(self.bands) + repr(self.G.tolist())).encode()).hexdigest()[:10]
        f = os.path.join(CACHE, "%s_%s.npz" % (self.name, k))
        if os.path.exists(f):
            z = np.load(f); return {n: z[n] for n in z.files}
        d = self._place()
        np.savez(f + ".tmp.npz", **d); os.replace(f + ".tmp.npz", f)
        return d
