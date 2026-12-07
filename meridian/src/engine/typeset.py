"""typeset.py -- any solid world, typeset in its own code: the printer's method for landscapes of glyphs.

A world gives its shape as a signed distance function (compiled with numba), the cameras of its move, and a few
distance bands with the letter size each should have on screen.  From every reference camera one ray is cast
through every cell of a text grid; where it strikes the world a glyph is set there, sized to read at the band's size
from that camera.  A later camera only sets glyphs in cells that no glyph of the right size already covers, so as
the camera flies in, coarse far text that has grown too large is joined by finer text, and at render time every glyph
fades in and out by how far its size on screen has drifted from the size it was set for (raster.project): the level
of detail is a cross-fade of typefaces, and nothing ever slides.

Every glyph keeps its surface normal (it is a surfel, so it occludes), the camera-upright baseline and down vectors
it was set with (it can lie in the surface), its row and column in the grid (each row is a run of the world's own
source, readable left to right), an ambient-occlusion term from the distance field, and its sun visibility for a few
sun directions (soft shadows, marched once).  The result is cached on disk, keyed by the world's own source text.
"""
import os, math, hashlib
import numpy as np
from numba import njit, prange
from . import style as S

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work", "cache")
_KERNELS = {}


def kernels(sdf):
    """compiled marcher, normals, occlusion and soft shadows for one distance function"""
    if sdf in _KERNELS: return _KERNELS[sdf]

    @njit(parallel=True, fastmath=True)
    def trace(o, D, t0, tmax, step, eps):
        n = D.shape[0]; out = np.empty(n)
        for i in prange(n):
            t = t0[i]; hit = -1.0
            for s in range(2400):                    # grazing rays over a flat floor need many steps
                d = sdf(o[0] + D[i, 0] * t, o[1] + D[i, 1] * t, o[2] + D[i, 2] * t)
                if d < eps * t + 1e-4:
                    hit = t; break
                t += d * step
                if t > tmax: break
            out[i] = hit
        return out

    @njit(parallel=True, fastmath=True)
    def normals(P, e):
        n = P.shape[0]; out = np.empty((n, 3))
        for i in prange(n):
            x, y, z = P[i, 0], P[i, 1], P[i, 2]; h = e[i]
            gx = sdf(x + h, y, z) - sdf(x - h, y, z)
            gy = sdf(x, y + h, z) - sdf(x, y - h, z)
            gz = sdf(x, y, z + h) - sdf(x, y, z - h)
            l = math.sqrt(gx * gx + gy * gy + gz * gz) + 1e-12
            out[i, 0] = gx / l; out[i, 1] = gy / l; out[i, 2] = gz / l
        return out

    @njit(parallel=True, fastmath=True)
    def occlusion(P, Nn, scale):
        n = P.shape[0]; out = np.empty(n, np.float32)
        for i in prange(n):
            occ = 0.0; w = 1.0
            for k in range(1, 6):
                h = scale * 0.18 * k * k
                d = sdf(P[i, 0] + Nn[i, 0] * h, P[i, 1] + Nn[i, 1] * h, P[i, 2] + Nn[i, 2] * h)
                occ += w * max(h - d, 0.0) / h
                w *= 0.6
            out[i] = max(0.0, 1.0 - 0.55 * occ)
        return out

    @njit(parallel=True, fastmath=True)
    def shadow(P, Nn, L, tmax, k, start):
        n = P.shape[0]; out = np.empty(n, np.float32)
        for i in prange(n):
            t = start; res = 1.0
            ox = P[i, 0] + Nn[i, 0] * start; oy = P[i, 1] + Nn[i, 1] * start; oz = P[i, 2] + Nn[i, 2] * start
            for s in range(300):
                d = sdf(ox + L[0] * t, oy + L[1] * t, oz + L[2] * t)
                if d < 1e-3:
                    res = 0.0; break
                res = min(res, k * d / t)
                t += max(d * 0.8, 0.002 * t + 0.01)
                if t > tmax: break
            out[i] = min(max(res, 0.0), 1.0)
        return out

    @njit(fastmath=True)
    def paint(occ, x, y, hw, hh, ok):
        H, W = occ.shape
        for g in range(x.shape[0]):
            if not ok[g]: continue
            x0 = int(x[g] - hw[g]) + 40; x1 = int(x[g] + hw[g]) + 41
            y0 = int(y[g] - hh[g]) + 40; y1 = int(y[g] + hh[g]) + 41
            if x0 < 0: x0 = 0
            if y0 < 0: y0 = 0
            if x1 > W: x1 = W
            if y1 > H: y1 = H
            for yy in range(y0, y1):
                for xx in range(x0, x1):
                    occ[yy, xx] = True
        return occ

    _KERNELS[sdf] = (trace, normals, occlusion, shadow, paint)
    return _KERNELS[sdf]


def typeset(name, sdf, cameras, bands, key, tmax=4000.0, step=0.8, eps=0.0006, ao_scale=1.0, suns=(), shadow_max=200.0,
            keep=None):
    """typeset the world `sdf` from `cameras`.  bands: [(d0, d1, em_px)].  suns: unit directions toward the sun for
    which soft shadows are stored.  keep(P, N) -> bool mask drops glyphs (e.g. what lies under water).  Cached."""
    os.makedirs(CACHE, exist_ok=True)
    cams = repr([(tuple(np.round(np.asarray(c.pos, float), 3)), round(c.yaw, 3), round(c.pitch, 3), round(c.roll, 3),
                  round(c.focal, 2)) for c in cameras])
    h = hashlib.sha1((key + cams + repr(bands) + repr((tmax, step, eps, ao_scale, shadow_max))
                      + repr([tuple(np.round(s, 4)) for s in suns])).encode()).hexdigest()[:12]
    f = os.path.join(CACHE, "%s_%s.npz" % (name, h))
    if os.path.exists(f):
        z = np.load(f); return {k: z[k] for k in z.files}
    for old in os.listdir(CACHE):                                  # only the newest typesetting of each world is kept
        if old.startswith(name + "_") and old.endswith(".npz"):
            try: os.remove(os.path.join(CACHE, old))
            except OSError: pass
    trace, normals, occlusion, shadow, paint = kernels(sdf)
    W, H = S.W0, S.H0
    P_all, tgt_all, row_all, col_all, U_all, V_all, em_all = [], [], [], [], [], [], []
    q = 4; ys, xs = np.mgrid[0:H // q + 1, 0:W // q + 1]
    for ci, cam in enumerate(cameras):
        o = np.asarray(cam.pos, np.float64); B = cam.basis()
        D = cam.rays(xs.ravel() * q, ys.ravel() * q, 1.0).reshape(-1, 3)
        dmap = trace(o, D, np.full(len(D), 0.02), tmax, step, eps).reshape(xs.shape)
        occ = np.zeros((H + 80, W + 80), np.bool_)
        if P_all:
            P = np.concatenate(P_all); tg = np.concatenate(tgt_all)
            sx, sy, z = cam.project(P, 1.0)
            zz = np.maximum(z, 1e-3)
            dist = np.linalg.norm(P - o, axis=1)
            ratio = (np.concatenate([e for e in em_all]) * cam.focal / zz) / np.maximum(tg, 1e-6)
            ix = np.clip((sx / q).astype(int), 0, xs.shape[1] - 1); iy = np.clip((sy / q).astype(int), 0, xs.shape[0] - 1)
            dm = dmap[iy, ix]
            ok = (z > 0.05) & (sx > -40) & (sx < W + 40) & (sy > -40) & (sy < H + 40) & (dm > 0) & (dist < dm * 1.05 + 0.05)
            ok &= (ratio > 0.7) & (ratio < 1.5)
            em_now = tg * ratio
            paint(occ, sx, sy, 0.31 * em_now, 0.56 * em_now, ok)
        for bi, (d0, d1, epx) in enumerate(bands):
            cw, lh = 0.62 * epx, 1.12 * epx
            gx = np.arange(-0.03 * W, 1.03 * W, cw); gy = np.arange(-0.02 * H, 1.02 * H, lh)
            X, Y = np.meshgrid(gx, gy)
            col = np.broadcast_to(np.arange(len(gx)), X.shape).ravel(); row = np.broadcast_to(np.arange(len(gy))[:, None], X.shape).ravel()
            X, Y = X.ravel(), Y.ravel()
            ix = np.clip((X / q).astype(int), 0, xs.shape[1] - 2); iy = np.clip((Y / q).astype(int), 0, xs.shape[0] - 2)
            nb = np.stack([dmap[iy, ix], dmap[iy + 1, ix], dmap[iy, ix + 1], dmap[iy + 1, ix + 1]], -1)
            near = np.where(nb > 0, nb, np.inf).min(1)
            cand = np.isfinite(near) & (near * 1.3 > d0) & (near * 0.75 < d1)
            cand &= ~occ[np.clip(Y.astype(int) + 40, 0, H + 79), np.clip(X.astype(int) + 40, 0, W + 79)]
            X, Y, col, row, near = X[cand], Y[cand], col[cand], row[cand], near[cand]
            if len(X) == 0: continue
            Dr = cam.rays(X, Y, 1.0)
            t = trace(o, Dr, np.maximum(near * 0.8 - 0.05, 0.02), tmax, step, eps)
            zc = t * (Dr @ B[2])
            hit = (t > 0) & (zc > d0) & (zc <= d1)
            P = o + Dr[hit] * t[hit, None]
            P_all.append(P); tgt_all.append(np.full(len(P), epx, np.float32))
            em_all.append(epx * zc[hit] / cam.focal)
            row_all.append(row[hit] + 4096 * (ci * 8 + bi)); col_all.append(col[hit])
            U_all.append(np.broadcast_to(B[0], P.shape)); V_all.append(np.broadcast_to(-B[1], P.shape))
        print("  typeset %s: camera %d/%d, %d glyphs" % (name, ci + 1, len(cameras), sum(len(p) for p in P_all)), flush=True)
    P = np.concatenate(P_all); em = np.concatenate(em_all)
    Nn = normals(P, np.maximum(0.25 * em, 0.002))
    out = dict(P=P.astype(np.float32), em=em.astype(np.float32), target=np.concatenate(tgt_all).astype(np.float32),
               row=np.concatenate(row_all).astype(np.int32), col=np.concatenate(col_all).astype(np.int32))
    # the baseline and down vectors: the reference camera's right and down, laid into the tangent plane
    U = np.concatenate(U_all); V = np.concatenate(V_all)
    U = U - (U * Nn).sum(1, keepdims=True) * Nn; U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9)
    V = np.cross(Nn, U); V *= np.sign((V * np.concatenate(V_all)).sum(1, keepdims=True) + 1e-12)
    out["N"] = Nn.astype(np.float32); out["U"] = U.astype(np.float32); out["V"] = V.astype(np.float32)
    out["ao"] = occlusion(P, Nn, ao_scale)
    for k, L in enumerate(suns):
        L = np.asarray(L, np.float64); L = L / np.linalg.norm(L)
        out["sun%d" % k] = shadow(P, Nn, L, shadow_max, 10.0, 0.02)
    if keep is not None:
        m = keep(out["P"].astype(np.float64), out["N"].astype(np.float64))
        out = {k: v[m] for k, v in out.items()}
    np.savez(f + ".tmp.npz", **out); os.replace(f + ".tmp.npz", f)
    print("  typeset %s: %d glyphs -> %s" % (name, len(out["P"]), os.path.basename(f)), flush=True)
    return out


def source_key(*funcs):
    """the text a cache depends on: the source of the functions that shape the world (not its comments elsewhere)"""
    import inspect
    return "".join(inspect.getsource(getattr(f, "py_func", f)) if callable(f) else repr(f) for f in funcs)
