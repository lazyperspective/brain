"""raster.py -- glyphs to light: projection, level of detail, visibility, motion blur and the compiled sampling loop.

A world element hands over a Glyphs record: each glyph's world position, em size in metres, colour (linear HDR
radiance), opacity, weight, character, and how it is oriented:
  * a billboard faces the camera (optionally rolled in the picture plane);
  * a STRAND glyph has a world baseline direction `u` and faces the camera across it (a line of code running up a
    beam of light or a kelp stalk converges in perspective with all the others);
  * a SURFACE glyph has world baseline `u` and down `v` and lies in that plane (ice, rock, water, facades).
Solid glyphs also carry a surface normal: they are SURFELS.  zsplat() draws every solid glyph into a quarter-size
depth buffer as a small disc lying in its own tangent plane, so the buffer holds the true depth of the nearest
surface at every cell, even where a surface is seen edge-on; visible() then keeps the glyphs that are that surface.
Once hidden glyphs are gone, everything left simply adds as light, and the depth buffer serves the haze and the lens.
Each glyph's world velocity `vel` and the camera's own motion give it a motion vector over the open shutter.

raster() draws every glyph into a five-channel buffer (colour * w, w, coverage), choosing for each one of two paths:
  * SPLAT  -- under 2.6 px em a glyph is a point of light carrying exactly its ink (atlas.area): the far LOD;
  * GLYPH  -- otherwise every covered pixel samples the atlas level just above its size through the inverse affine,
              bilinearly; a `soft` factor > 1 samples a coarser level, magnified: mild defocus at no extra cost;
both drawn several times along the motion vector (one sub-sample per pixel of travel): per-glyph motion blur.
A reflection is the same world drawn mirrored in the water plane, every glyph's down vector flipped so its letters
are mirror images, as they would be in a real reflection.
"""
import math
import numpy as np
from numba import njit
from . import style as S

SPLAT = 2.6                                     # em size in px below which a glyph is a splat


class Glyphs:
    """a bag of glyphs from one element of the world; arrays of length n.  mode: 0 billboard, 1 strand, 2 surface.
    nrm: surface normals (solid glyphs); target: the em in full-frame px this glyph was typeset for (level of
    detail: it fades out when the camera has made it much larger or smaller than that)"""

    def __init__(self, pos, em, color, alpha, weight, cid, mode=0, u=None, v=None, roll=None, vel=None, nrm=None,
                 target=None):
        n = len(pos)
        self.pos = np.asarray(pos, np.float64); self.em = np.broadcast_to(np.asarray(em, np.float64), (n,))
        self.color = np.asarray(color, np.float32); self.alpha = np.broadcast_to(np.asarray(alpha, np.float32), (n,))
        self.weight = np.broadcast_to(np.asarray(weight, np.float32), (n,)); self.cid = np.asarray(cid, np.int32)
        self.mode, self.u, self.v, self.roll = mode, u, v, roll
        self.vel = None if vel is None else np.broadcast_to(np.asarray(vel, np.float64), (n, 3))
        self.nrm, self.target = nrm, target
        self.flip = False
        self.n = n

    def take(self, k):
        s = lambda a: None if a is None else a[k]
        g = Glyphs(self.pos[k], self.em[k], self.color[k], self.alpha[k], self.weight[k], self.cid[k], self.mode,
                   s(self.u), s(self.v), s(self.roll), s(self.vel), s(self.nrm), s(self.target))
        g.flip = self.flip
        return g

    def mirrored(self, y0=0.0):
        """the reflection: every position, direction and velocity mirrored in the plane y = y0"""
        f = np.array([1.0, -1.0, 1.0])
        P = self.pos * f; P[:, 1] += 2 * y0
        g = Glyphs(P, self.em, self.color, self.alpha, self.weight, self.cid, self.mode,
                   None if self.u is None else self.u * f, None if self.v is None else self.v * f,
                   None if self.roll is None else -self.roll, None if self.vel is None else self.vel * f,
                   None if self.nrm is None else self.nrm * f, self.target)
        g.flip = not self.flip
        return g


def concat(gs):
    """one Glyphs from several of the same mode (absent optional fields are filled with defaults)"""
    gs = [g for g in gs if g is not None and g.n > 0]
    if not gs: return None
    if len(gs) == 1: return gs[0]
    def cat(name, default):
        if all(getattr(g, name) is None for g in gs): return None
        return np.concatenate([getattr(g, name) if getattr(g, name) is not None else default(g) for g in gs])
    out = Glyphs(np.concatenate([g.pos for g in gs]), np.concatenate([g.em for g in gs]),
                 np.concatenate([g.color for g in gs]), np.concatenate([g.alpha for g in gs]),
                 np.concatenate([g.weight for g in gs]), np.concatenate([g.cid for g in gs]), gs[0].mode,
                 cat("u", lambda g: np.tile([1.0, 0, 0], (g.n, 1))), cat("v", lambda g: np.tile([0, -1.0, 0], (g.n, 1))),
                 cat("roll", lambda g: np.zeros(g.n)), cat("vel", lambda g: np.zeros((g.n, 3))),
                 cat("nrm", lambda g: np.full((g.n, 3), np.nan)), cat("target", lambda g: np.zeros(g.n)))
    out.flip = gs[0].flip
    return out


class Screen:
    """projected glyphs ready for raster()"""
    def __init__(self, **kw): self.__dict__.update(kw)

    def take(self, k):
        d = {key: (val[k] if isinstance(val, np.ndarray) and val.ndim >= 1 and len(val) == self.n else val)
             for key, val in self.__dict__.items()}
        d["n"] = len(d["x"]); return Screen(**d)


def project(g, cam, cam0, cam1, atl, scale=1.0, near=0.05, margin=60, lod=True):
    """world glyphs -> screen glyphs at the render's resolution times `scale`.  cam is the camera at t; cam0 and cam1
    at the shutter's opening and closing.  Typeset glyphs fade by level of detail."""
    if g is None or g.n == 0: return None
    sc = S.SCALE * scale
    sx, sy, z = cam.project(g.pos, sc)
    f = cam.focal * sc
    zs = np.maximum(z, 1e-6)
    k = f * g.em / zs                                        # em size in px for a glyph facing the camera
    if g.mode == 0:
        if g.roll is None: b = np.stack([k, 0 * k], -1); d = np.stack([0 * k, k], -1)
        else:
            c, s = np.cos(g.roll), np.sin(g.roll); b = np.stack([k * c, k * s], -1); d = np.stack([-k * s, k * c], -1)
        if g.flip: d = -d
    elif g.mode == 1:                                        # strand: baseline along u, facing the camera across it
        ex, ey, _ = cam.project(g.pos + g.u * g.em[:, None], sc)
        b = np.stack([ex - sx, ey - sy], -1)
        bl = np.maximum(np.linalg.norm(b, axis=1), 1e-9)
        d = np.stack([-b[:, 1], b[:, 0]], -1) / bl[:, None] * k[:, None]
        if g.flip: d = -d
    else:                                                    # surface: both directions in the world
        ex, ey, _ = cam.project(g.pos + g.u * g.em[:, None], sc); fx, fy, _ = cam.project(g.pos + g.v * g.em[:, None], sc)
        b = np.stack([ex - sx, ey - sy], -1); d = np.stack([fx - sx, fy - sy], -1)
    # motion over the shutter: the glyph's own velocity and the camera's
    dt = 0.5 * S.SHUTTER / S.FPS
    if g.vel is None:
        x0, y0, _ = cam0.project(g.pos, sc); x1, y1, _ = cam1.project(g.pos, sc)
    else:
        x0, y0, _ = cam0.project(g.pos - g.vel * dt, sc); x1, y1, _ = cam1.project(g.pos + g.vel * dt, sc)
    mvx, mvy = x1 - x0, y1 - y0
    em_px = np.sqrt(np.maximum((b ** 2).sum(1), (d ** 2).sum(1)))
    alpha = np.asarray(g.alpha, np.float32).copy()
    if lod and g.target is not None:                         # level of detail: fade when far from the typeset size
        r = (k / sc) / np.maximum(g.target, 1e-6)
        alpha *= np.clip((r - 0.42) / 0.2, 0, 1) * np.clip((2.3 - r) / 0.6, 0, 1)
    W, H = S.W * scale, S.H * scale
    mg = margin * sc
    wi = np.clip(np.asarray(g.weight) * 6.999, 0, 6).astype(np.int32)
    vis = (z > near) & (alpha > 2e-3) & (g.cid >= 0) & ~atl.empty[wi, np.maximum(g.cid, 0)]
    vis &= (sx > -mg - 2 * em_px) & (sx < W + mg + 2 * em_px) & (sy > -mg - 2 * em_px) & (sy < H + mg + 2 * em_px)
    vis &= em_px < 900 * sc
    vis &= np.isfinite(mvx) & np.isfinite(mvy) & (np.abs(mvx) < 3000 * sc) & (np.abs(mvy) < 3000 * sc)
    i = np.nonzero(vis)[0]
    nrm = np.full((len(i), 3), np.nan, np.float32) if g.nrm is None else np.asarray(g.nrm, np.float32)[i]
    return Screen(n=len(i), idx=i, x=sx[i].astype(np.float32), y=sy[i].astype(np.float32),
                  m00=b[i, 0].astype(np.float32), m10=b[i, 1].astype(np.float32),
                  m01=d[i, 0].astype(np.float32), m11=d[i, 1].astype(np.float32),
                  mvx=mvx[i].astype(np.float32), mvy=mvy[i].astype(np.float32),
                  z=z[i].astype(np.float32), var=wi[i], cid=g.cid[i].astype(np.int32),
                  color=np.ascontiguousarray(g.color[i], np.float32), alpha=alpha[i],
                  em_px=em_px[i].astype(np.float32), pos=g.pos[i], nrm=nrm, wem=np.asarray(g.em)[i].astype(np.float32),
                  soft=np.ones(len(i), np.float32), occw=np.ones(len(i), np.float32), scale=scale)


def new_buffer(scale=1.0):
    return np.zeros((int(round(S.H * scale)), int(round(S.W * scale)), 5), np.float32)


def draw(buf, s, atl, max_sub=32):
    """rasterise screen glyphs s into buf (in place)"""
    if s is None or s.n == 0: return buf
    flat, base, cw, chh, ax, ay, sizes, ink, area = atl.tables()
    _raster(buf, s.x, s.y, s.m00, s.m01, s.m10, s.m11, s.var, s.cid, s.color, s.alpha, s.occw, s.mvx, s.mvy, s.soft,
            flat, base, cw, chh, ax, ay, sizes, ink, area, max_sub)
    return buf


# ---- visibility: surfels into a quarter-size depth buffer ------------------------------------------------------
ZQ = 4                                          # depth-buffer cell, in render pixels


def zbuffer_shape(scale=1.0):
    return (int(math.ceil(S.H * scale / ZQ)), int(math.ceil(S.W * scale / ZQ)))


@njit(cache=True, fastmath=True)
def zsplat(zb, x, y, z, em_px, P, Nn, o, R, f, W, H, rad):
    """each solid glyph writes the depth of its tangent plane over a disc of radius rad*em_px around its centre"""
    h, w = zb.shape
    for g in range(x.shape[0]):
        nx, ny, nz = Nn[g, 0], Nn[g, 1], Nn[g, 2]
        if nx != nx:                                         # no normal: not a surfel
            continue
        qx = P[g, 0] - o[0]; qy = P[g, 1] - o[1]; qz = P[g, 2] - o[2]
        npq = nx * qx + ny * qy + nz * qz
        if npq > 0.0:                                        # seen from behind
            continue
        r = rad * em_px[g] / ZQ
        if r < 0.5: r = 0.5
        cx = x[g] / ZQ; cy = y[g] / ZQ
        i0 = int(math.floor(cx - r)); i1 = int(math.floor(cx + r)); j0 = int(math.floor(cy - r)); j1 = int(math.floor(cy + r))
        if i0 < 0: i0 = 0
        if j0 < 0: j0 = 0
        if i1 > w - 1: i1 = w - 1
        if j1 > h - 1: j1 = h - 1
        zg = z[g]
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                px = (i + 0.5) * ZQ - W * 0.5; py = (j + 0.5) * ZQ - H * 0.5
                dx = px * R[0, 0] - py * R[1, 0] + f * R[2, 0]
                dy = px * R[0, 1] - py * R[1, 1] + f * R[2, 1]
                dz = px * R[0, 2] - py * R[1, 2] + f * R[2, 2]
                den = nx * dx + ny * dy + nz * dz
                if den > -1e-6:
                    d = zg
                else:
                    d = npq / den * f                        # depth along the view axis (d is scaled by f)
                    if d < 0.6 * zg: d = 0.6 * zg
                    if d > 1.6 * zg: d = 1.6 * zg
                if d < zb[j, i]: zb[j, i] = d
    return zb


@njit(cache=True, fastmath=True)
def visible(zb, x, y, z, em_px, tol):
    """fraction of each glyph not hidden by a nearer surface: five depth tests around its centre"""
    h, w = zb.shape
    out = np.empty(x.shape[0], np.float32)
    for g in range(x.shape[0]):
        r = 0.3 * em_px[g]
        vis = 0.0
        for k in range(5):
            ox = 0.0; oy = 0.0
            if k == 1: ox = r
            elif k == 2: ox = -r
            elif k == 3: oy = r
            elif k == 4: oy = -r
            i = int((x[g] + ox) / ZQ); j = int((y[g] + oy) / ZQ)
            if i < 0 or j < 0 or i >= w or j >= h:
                vis += 1.0
                continue
            if z[g] <= zb[j, i] * (1.0 + tol) + 0.002:
                vis += 1.0
        out[g] = vis / 5.0
    return out


@njit(cache=True, fastmath=True, nogil=True)
def _raster(buf, cx, cy, m00, m01, m10, m11, var, cid, col, alpha, occw, mvx, mvy, soft,
            flat, base, cw, chh, ax, ay, sizes, ink, area, max_sub):
    H, W = buf.shape[0], buf.shape[1]
    nL = sizes.shape[0]
    for g in range(cx.shape[0]):
        a = alpha[g]
        if a <= 0.0:
            continue
        M00 = m00[g]; M01 = m01[g]; M10 = m10[g]; M11 = m11[g]
        Fn = M00 * M00 + M01 * M01 + M10 * M10 + M11 * M11
        det = M00 * M11 - M01 * M10
        disc = Fn * Fn - 4.0 * det * det
        if disc < 0.0:
            disc = 0.0
        smax = math.sqrt(max((Fn + math.sqrt(disc)) * 0.5, 1e-12))
        mx = mvx[g]; my = mvy[g]
        mlen = math.sqrt(mx * mx + my * my)
        ns = int(mlen / 1.2) + 1
        if ns > max_sub:
            ns = max_sub
        cr = col[g, 0]; cg = col[g, 1]; cb = col[g, 2]
        w = occw[g]
        v = var[g]; c = cid[g]
        if smax < 2.6 or abs(det) < 1e-9:
            # ---- SPLAT: a point carrying the glyph's ink, bilinear across four pixels, along the motion vector
            E = area[v, c] * abs(det) * a / ns
            if E <= 0.0:
                continue
            for j in range(ns):
                f = (j + 0.5) / ns - 0.5
                px = cx[g] + mx * f - 0.5
                py = cy[g] + my * f - 0.5
                ix = int(math.floor(px)); iy = int(math.floor(py))
                fx = px - ix; fy = py - iy
                for dy in range(2):
                    yy = iy + dy
                    if yy < 0 or yy >= H:
                        continue
                    wy = fy if dy == 1 else 1.0 - fy
                    for dx in range(2):
                        xx = ix + dx
                        if xx < 0 or xx >= W:
                            continue
                        k = E * wy * (fx if dx == 1 else 1.0 - fx)
                        buf[yy, xx, 0] += cr * k * w
                        buf[yy, xx, 1] += cg * k * w
                        buf[yy, xx, 2] += cb * k * w
                        buf[yy, xx, 3] += k * w
                        buf[yy, xx, 4] += k
            continue
        # ---- GLYPH: sample the atlas level just above (or, if soft, below) its size
        target = smax / soft[g]
        lev = 0
        while lev < nL - 1 and sizes[lev] < target * 0.995:
            lev += 1
        s_l = sizes[lev]
        idt = 1.0 / det
        a1 = s_l * M11 * idt; a2 = -s_l * M01 * idt
        b1 = -s_l * M10 * idt; b2 = s_l * M00 * idt
        u0 = ink[v, c, 0]; u1 = ink[v, c, 1]; v0 = ink[v, c, 2]; v1 = ink[v, c, 3]
        xa = M00 * u0 + M01 * v0; xb = M00 * u1 + M01 * v0; xc = M00 * u0 + M01 * v1; xd = M00 * u1 + M01 * v1
        ya = M10 * u0 + M11 * v0; yb = M10 * u1 + M11 * v0; yc = M10 * u0 + M11 * v1; yd = M10 * u1 + M11 * v1
        xmin = min(min(xa, xb), min(xc, xd)); xmax = max(max(xa, xb), max(xc, xd))
        ymin = min(min(ya, yb), min(yc, yd)); ymax = max(max(ya, yb), max(yc, yd))
        marg = 1.0 + max(smax / s_l, 1.0)
        cwl = cw[lev]; chl = chh[lev]; b0 = base[lev, v, c]
        AX = ax[lev] - 0.5; AY = ay[lev] - 0.5
        wa = a / ns
        for j in range(ns):
            f = (j + 0.5) / ns - 0.5
            ccx = cx[g] + mx * f; ccy = cy[g] + my * f
            x0 = int(math.floor(ccx + xmin - marg)); x1 = int(math.ceil(ccx + xmax + marg))
            y0 = int(math.floor(ccy + ymin - marg)); y1 = int(math.ceil(ccy + ymax + marg))
            if x0 < 0: x0 = 0
            if y0 < 0: y0 = 0
            if x1 > W: x1 = W
            if y1 > H: y1 = H
            for Y in range(y0, y1):
                py = Y + 0.5 - ccy
                tu0 = AX + a2 * py; tv0 = AY + b2 * py
                for X in range(x0, x1):
                    px = X + 0.5 - ccx
                    tu = tu0 + a1 * px; tv = tv0 + b1 * px
                    if tu < 0.0 or tv < 0.0:
                        continue
                    iu = int(tu); iv = int(tv)
                    if iu >= cwl - 1 or iv >= chl - 1:
                        continue
                    fu = tu - iu; fv = tv - iv
                    idx = b0 + iv * cwl + iu
                    t00 = np.float32(flat[idx]); t01 = np.float32(flat[idx + 1])
                    t10 = np.float32(flat[idx + cwl]); t11 = np.float32(flat[idx + cwl + 1])
                    cov = ((t00 + (t01 - t00) * fu) * (1.0 - fv) + (t10 + (t11 - t10) * fu) * fv) * (1.0 / 255.0)
                    if cov <= 0.0:
                        continue
                    k = cov * wa
                    buf[Y, X, 0] += cr * k * w
                    buf[Y, X, 1] += cg * k * w
                    buf[Y, X, 2] += cb * k * w
                    buf[Y, X, 3] += k * w
                    buf[Y, X, 4] += k
    return buf
