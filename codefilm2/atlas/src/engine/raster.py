"""raster.py -- glyphs to light: projection, level of detail, motion blur and the compiled sampling loop.

A world element hands over a Glyphs record: each glyph's world position, em size in metres, colour (linear HDR
radiance), opacity, weight, character, and how it is oriented:
  * a billboard faces the camera (optionally rolled in the picture plane);
  * a STRAND glyph has a world baseline direction `u` and faces the camera across it, so a line of code can run up an
    auroral ray and converge with all the others in perspective;
  * a SURFACE glyph has world baseline `u` and down `v` and lies in that plane (ripples on the water).
Its world velocity `vel` and the camera's own motion give each glyph a motion vector over the open shutter.

project() turns that into screen-space affine maps.  raster() then draws every glyph into a layer buffer with five
channels (colour * w, w, coverage), choosing for each one of three paths:
  * SPLAT  -- under 2.6 px em a glyph is a point of light carrying exactly its ink (atlas.area): the cheap far LOD;
  * GLYPH  -- otherwise every covered pixel samples the atlas level just above its size through the inverse affine,
              bilinearly; a `soft` factor > 1 samples a coarser level, magnified, which is how mild defocus is drawn;
  * both are drawn several times along their motion vector (one sub-sample per pixel of travel), which is real
    per-glyph motion blur: streaking snowflakes, rays streaming upward, stars sliding as the camera tilts.
A reflection is the same world drawn mirrored in the water plane: positions mirrored, and every glyph's down vector
flipped so its letters are mirror images, as they would be in a real reflection.
"""
import math
import numpy as np
from numba import njit
from . import style as S

SPLAT = 2.6                                     # em size in px below which a glyph is a splat


class Glyphs:
    """a bag of glyphs from one element of the world; arrays of length n.  mode: 0 billboard, 1 strand, 2 surface"""

    def __init__(self, pos, em, color, alpha, weight, cid, mode=0, u=None, v=None, roll=None, vel=None, coc=None):
        n = len(pos)
        self.pos = np.asarray(pos, np.float64); self.em = np.asarray(em, np.float64)
        self.color = np.asarray(color, np.float32); self.alpha = np.asarray(alpha, np.float32)
        self.weight = np.asarray(weight, np.float32); self.cid = np.asarray(cid, np.int32)
        self.mode, self.u, self.v, self.roll = mode, u, v, roll
        self.vel = np.zeros((n, 3)) if vel is None else np.asarray(vel, np.float64)
        self.coc = coc                                       # optional per-glyph circle of confusion (px), see snow
        self.n = n

    def take(self, k):
        s = lambda a: None if a is None else a[k]
        g = Glyphs(self.pos[k], self.em[k], self.color[k], self.alpha[k], self.weight[k], self.cid[k], self.mode,
                   s(self.u), s(self.v), s(self.roll), self.vel[k], s(self.coc))
        return g

    def mirrored(self):
        """the reflection: every position, direction and velocity mirrored in the plane y = 0"""
        f = np.array([1.0, -1.0, 1.0])
        g = Glyphs(self.pos * f, self.em, self.color, self.alpha, self.weight, self.cid, self.mode,
                   None if self.u is None else self.u * f, None if self.v is None else self.v * f,
                   None if self.roll is None else -self.roll,
                   self.vel * f, self.coc)
        g.flip = True
        return g


class Screen:
    """projected glyphs ready for raster()"""
    def __init__(self, **kw): self.__dict__.update(kw)

    def take(self, k):
        d = {key: (val[k] if isinstance(val, np.ndarray) and val.ndim >= 1 and len(val) == self.n else val)
             for key, val in self.__dict__.items()}
        d["n"] = len(d["x"]); return Screen(**d)


def project(g, cam, cam0, cam1, atl, scale=1.0, near=0.08, margin=60):
    """world glyphs -> screen glyphs.  cam is the camera at t; cam0 and cam1 at the shutter's opening and closing."""
    flip = getattr(g, "flip", False)
    sx, sy, z = cam.project(g.pos)
    f = cam.focal
    zs = np.maximum(z, 1e-6)
    k = f * g.em / zs                                        # em size in px for a glyph facing the camera
    if g.mode == 0:
        if g.roll is None: b = np.stack([k, 0 * k], -1); d = np.stack([0 * k, k], -1)
        else:
            c, s = np.cos(g.roll), np.sin(g.roll); b = np.stack([k * c, k * s], -1); d = np.stack([-k * s, k * c], -1)
        if flip: d = -d
    elif g.mode == 1:                                        # strand: baseline along u, facing the camera across it
        ex, ey, _ = cam.project(g.pos + g.u * g.em[:, None])
        b = np.stack([ex - sx, ey - sy], -1)
        bl = np.maximum(np.linalg.norm(b, axis=1), 1e-9)
        d = np.stack([-b[:, 1], b[:, 0]], -1) / bl[:, None] * k[:, None]
        if flip: d = -d
    else:                                                    # surface: both directions in the world
        ex, ey, _ = cam.project(g.pos + g.u * g.em[:, None]); fx, fy, _ = cam.project(g.pos + g.v * g.em[:, None])
        b = np.stack([ex - sx, ey - sy], -1); d = np.stack([fx - sx, fy - sy], -1)
    # motion over the shutter: the glyph's own velocity and the camera's
    dt = 0.5 * S.SHUTTER / S.FPS
    x0, y0, _ = cam0.project(g.pos - g.vel * dt); x1, y1, _ = cam1.project(g.pos + g.vel * dt)
    mvx, mvy = x1 - x0, y1 - y0
    em_px = np.sqrt(np.maximum((b ** 2).sum(1), (d ** 2).sum(1)))
    vis = (z > near) & (g.alpha > 1e-4) & (g.cid >= 0) & ~atl.empty[np.clip(g.weight * 6.999, 0, 6).astype(np.int32), np.maximum(g.cid, 0)]
    vis &= (sx > -margin - 2 * em_px) & (sx < S.W + margin + 2 * em_px) & (sy > -margin - 2 * em_px) & (sy < S.H + margin + 2 * em_px)
    vis &= em_px < 1400
    vis &= np.isfinite(mvx) & np.isfinite(mvy) & (np.abs(mvx) < 4000) & (np.abs(mvy) < 4000)
    i = np.nonzero(vis)[0]
    var = np.clip((g.weight[i] * 6.999).astype(np.int32), 0, 6)
    coc = np.zeros(len(i), np.float32) if g.coc is None else np.asarray(g.coc, np.float32)[i]
    return Screen(n=len(i), idx=i, x=(sx[i] * scale).astype(np.float32), y=(sy[i] * scale).astype(np.float32),
                  m00=(b[i, 0] * scale).astype(np.float32), m10=(b[i, 1] * scale).astype(np.float32),
                  m01=(d[i, 0] * scale).astype(np.float32), m11=(d[i, 1] * scale).astype(np.float32),
                  mvx=(mvx[i] * scale).astype(np.float32), mvy=(mvy[i] * scale).astype(np.float32),
                  z=z[i].astype(np.float32), var=var, cid=g.cid[i].astype(np.int32),
                  color=np.ascontiguousarray(g.color[i], np.float32), alpha=g.alpha[i].astype(np.float32),
                  em_px=(em_px[i] * scale).astype(np.float32), coc=coc * scale,
                  soft=np.ones(len(i), np.float32), occw=np.ones(len(i), np.float32))


def new_buffer(scale=1.0):
    return np.zeros((int(round(S.H * scale)), int(round(S.W * scale)), 5), np.float32)


def draw(buf, s, atl, max_sub=48):
    """rasterise screen glyphs s into buf (in place)"""
    if s.n == 0: return buf
    flat, base, cw, chh, ax, ay, sizes, ink, area = atl.tables()
    _raster(buf, s.x, s.y, s.m00, s.m01, s.m10, s.m11, s.var, s.cid, s.color, s.alpha, s.occw, s.mvx, s.mvy, s.soft,
            flat, base, cw, chh, ax, ay, sizes, ink, area, max_sub)
    return buf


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
