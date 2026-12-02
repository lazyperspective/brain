"""render.py -- one frame from one GlyphState: project, sample the atlas, composite, focus, glow.

The rasteriser is pure numpy.  Each visible glyph is an affine map from screen pixels to texels of one atlas level;
glyphs are grouped by the size of their screen box, so a whole group is sampled at once as a (glyphs, rows, cols)
block with bilinear filtering, and every sample is accumulated with np.bincount into five buffers: colour * weight
(three), weight, and coverage.  Resolving those buffers gives an order-independent composite in which nearer glyphs
win where glyphs overlap (weighted by depth) and dense crowds can add like light.  Depth of field is done in layers:
a glyph whose blur is between two layer radii is split between them, blurred layers are drawn at half, quarter,
eighth resolution (so out-of-focus glyphs are also the cheapest), then blurred and folded back up a pyramid.
"""
import math, time
import numpy as np
from scipy.ndimage import gaussian_filter
from . import style as S
from . import atlas as A_

W, H = S.W, S.H
PW, PH = 1088, 1408                                        # padded internal size: divisible by 64 for the pyramids
LAYER_SIGMA = [0.0, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0]         # depth-of-field layers: blur radius in full-res px
LAYER_SHIFT = [0, 0, 1, 2, 3, 4, 5]                         # drawn at 1 / 2**shift resolution (blur 1 px there)
CHUNK = 3_000_000                                           # samples per accumulation flush
_BG_CACHE, PROFILE = {}, {}


def _bucket(x):
    """round box sizes up so glyphs of similar size share one vectorised block"""
    x = np.maximum(x, 1)
    return np.where(x <= 12, x, np.where(x <= 24, (x + 1) // 2 * 2, np.where(x <= 64, (x + 3) // 4 * 4,
                    np.where(x <= 160, (x + 7) // 8 * 8, (x + 31) // 32 * 32))))


def background(look):
    key = (tuple(np.round(look.bg_top, 4)), tuple(np.round(look.bg_bottom, 4)),
           None if look.bg_glow is None else tuple(np.round(np.concatenate([np.ravel(np.asarray(v, float)) for v in look.bg_glow]), 2)))
    if key in _BG_CACHE: return _BG_CACHE[key]
    y = (np.arange(PH, dtype=np.float32) + 0.5) / H
    bg = np.asarray(look.bg_top, np.float32)[None, None] * (1 - y)[:, None, None] + np.asarray(look.bg_bottom, np.float32)[None, None] * y[:, None, None]
    bg = np.broadcast_to(bg, (PH, PW, 3)).copy()
    if look.bg_glow is not None:
        gx, gy, gr, gc = look.bg_glow
        yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32)
        bg += np.exp(-((xx - gx) ** 2 + (yy - gy) ** 2) / (2 * float(gr) ** 2))[..., None] * np.asarray(gc, np.float32)[None, None]
    if len(_BG_CACHE) > 16: _BG_CACHE.clear()
    _BG_CACHE[key] = bg
    return bg


def _quads(img, rects, cam):
    """flat world-space quads (current-line bar, caret) composited over the background, anti-aliased by 4x4 coverage"""
    for corners, col, alpha in rects:
        if alpha <= 0.002: continue
        x, y, z, _ = cam.project(np.asarray(corners, float))
        if np.any(z <= cam.near): continue
        x0, x1 = int(max(math.floor(x.min()), 0)), int(min(math.ceil(x.max()), W)); y0, y1 = int(max(math.floor(y.min()), 0)), int(min(math.ceil(y.max()), H))
        if x1 <= x0 or y1 <= y0: continue
        cov = np.zeros((y1 - y0, x1 - x0), np.float32)
        for sy in range(4):
            for sx in range(4):
                py = np.arange(y0, y1)[:, None] + (sy + 0.5) / 4; px = np.arange(x0, x1)[None, :] + (sx + 0.5) / 4
                inside = np.ones(cov.shape, bool)
                for k in range(4):
                    ax, ay, bx, by = x[k], y[k], x[(k + 1) % 4], y[(k + 1) % 4]
                    inside &= ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) >= 0
                cov += inside
        cov /= 16.0
        if cov.max() == 0:                                             # winding the other way round
            cov = np.zeros_like(cov)
            for sy in range(4):
                for sx in range(4):
                    py = np.arange(y0, y1)[:, None] + (sy + 0.5) / 4; px = np.arange(x0, x1)[None, :] + (sx + 0.5) / 4
                    inside = np.ones(cov.shape, bool)
                    for k in range(4):
                        ax, ay, bx, by = x[k], y[k], x[(k + 1) % 4], y[(k + 1) % 4]
                        inside &= ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) <= 0
                    cov += inside
            cov /= 16.0
        a = (cov * alpha)[..., None]; c = np.asarray(col, np.float32)[None, None]
        img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - a) + c * a


def _up2(a):
    """2x bilinear upsample along the last two axes (half-pixel centres, edges clamped)"""
    *lead, h, w = a.shape
    o = np.empty((*lead, 2 * h, w), np.float32)
    o[..., 0::2, :] = a; o[..., 1::2, :] = a; o *= 0.75
    o[..., 2::2, :] += 0.25 * a[..., :-1, :]; o[..., 0, :] += 0.25 * a[..., 0, :]
    o[..., 1:-1:2, :] += 0.25 * a[..., 1:, :]; o[..., -1, :] += 0.25 * a[..., -1, :]
    p = np.empty((*lead, 2 * h, 2 * w), np.float32)
    p[..., 0::2] = o; p[..., 1::2] = o; p *= 0.75
    p[..., 2::2] += 0.25 * o[..., :-1]; p[..., 0] += 0.25 * o[..., 0]
    p[..., 1:-1:2] += 0.25 * o[..., 1:]; p[..., -1] += 0.25 * o[..., -1]
    return p


def _down2(a):
    return 0.25 * (a[..., 0::2, 0::2] + a[..., 1::2, 0::2] + a[..., 0::2, 1::2] + a[..., 1::2, 1::2])


def _gather(st, mat, atl):
    """material glyphs + editor chrome glyphs as flat arrays (character ids are the atlas's)"""
    pos, col, br, al = st.pos, st.color, st.bright, st.alpha
    wt, sc, it, hh = st.weight, st.scale, st.italic, mat.hash
    if getattr(mat, "_atl_map", None) is None or mat._atl_key is not atl: mat._atl_map, mat._atl_key = atl.ids(mat.charset), atl
    cid = mat._atl_map[mat.cid]; roll, u, v = st.roll, st.u, st.v
    if st.extra is not None and len(st.extra["pos"]):
        e = st.extra; k = len(e["pos"])
        f = lambda key, d: np.asarray(e.get(key, np.full(k, d, np.float32)))
        pos = np.concatenate([pos, e["pos"]]); col = np.concatenate([col, e["color"]]); br = np.concatenate([br, f("bright", 1.0)])
        al = np.concatenate([al, f("alpha", 1.0)]); wt = np.concatenate([wt, f("weight", S.REGULAR)])
        sc = np.concatenate([sc, f("scale", 1.0)]); it = np.concatenate([it, np.zeros(k, bool)]); hh = np.concatenate([hh, np.full(k, 0.5)])
        cid = np.concatenate([cid, atl.ids(e["ch"])])
        if roll is not None: roll = np.concatenate([roll, np.zeros(k, np.float32)])
        if u is not None:
            R = st.camera.basis(); u = np.concatenate([u, np.broadcast_to(R[0], (k, 3))]); v = np.concatenate([v, np.broadcast_to(R[1], (k, 3))])
    return pos, col, br, al, wt, sc, it, hh, cid, roll, u, v


def frame(st, mat, atl=None, profile=False):
    """GlyphState -> (H, W, 3) uint8"""
    t0 = time.perf_counter(); atl = atl or A_.get(mat.charset); cam, look = st.camera, st.look
    pos, col, br, al, wt, sc, it, hh, cid, roll, u, v = _gather(st, mat, atl)
    sx, sy, z, Q = cam.project(pos)
    em = S.FS * sc.astype(np.float64)
    near = cam.near
    al = al * np.clip((z - near) / near, 0, 1)
    rgb = col.astype(np.float32) * br[:, None].astype(np.float32)
    # ---- the screen-space affine of every glyph: columns are the screen images of one em along the baseline and down
    if u is None:
        k = cam.focal * em / np.where(z > 1e-3, z, 1e-3)
        if roll is None: m00, m01, m10, m11 = k, 0 * k, 0 * k, k
        else:
            c, s = np.cos(roll), np.sin(roll); m00, m01, m10, m11 = k * c, -k * s, k * s, k * c
    else:
        R = cam.basis(); uu, vv = np.asarray(u, np.float64), np.asarray(v, np.float64)
        if roll is not None:
            c, s = np.cos(roll)[:, None], np.sin(roll)[:, None]; uu, vv = uu * c + vv * s, vv * c - uu * s
        Uc, Vc = uu @ R.T, vv @ R.T; zz = np.where(z > 1e-3, z, 1e-3); fz = cam.focal / zz
        m00 = fz * (Uc[:, 0] - Q[:, 0] / zz * Uc[:, 2]) * em; m10 = fz * (Uc[:, 1] - Q[:, 1] / zz * Uc[:, 2]) * em
        m01 = fz * (Vc[:, 0] - Q[:, 0] / zz * Vc[:, 2]) * em; m11 = fz * (Vc[:, 1] - Q[:, 1] / zz * Vc[:, 2]) * em
    F = m00 ** 2 + m01 ** 2 + m10 ** 2 + m11 ** 2; det = m00 * m11 - m01 * m10
    smax = np.sqrt(np.maximum((F + np.sqrt(np.maximum(F * F - 4 * det * det, 0))) / 2, 1e-12))
    # ---- atmosphere
    if look.fog_density > 0:
        T = np.exp(-look.fog_density * np.maximum(z - look.fog_start, 0)).astype(np.float32)
        fog = np.asarray(look.fog if look.fog is not None else (np.asarray(look.bg_top) + np.asarray(look.bg_bottom)) / 2, np.float32)
        rgb = rgb * T[:, None] + fog[None] * (1 - T)[:, None]
        al = al * (0.25 + 0.75 * T)
    # ---- cull: behind the camera, invisible, sub-pixel, or far off screen
    var = np.clip(np.floor(wt * 6 + hh), 0, 6).astype(np.int32) + 7 * it.astype(np.int32)
    vis = (z > near) & (al > 0.003) & (rgb.max(1) > 0.002) & (smax > 0.25) & ~atl.empty[var, cid] & (np.abs(det) > 1e-6)
    vis &= (sx > -3 * smax - 50) & (sx < W + 3 * smax + 50) & (sy > -3 * smax - 50) & (sy < H + 3 * smax + 50)
    big = smax > 900; al = np.where(big, al * np.clip((1400 - smax) / 500, 0, 1), al)
    tiny = smax < atl.sizes[0]                                      # dust: draw at the smallest level, keep its energy
    boost = np.where(tiny, atl.sizes[0] / np.maximum(smax, 1e-6), 1.0)
    al = al * np.where(tiny, 1 / boost ** 2, 1.0)
    m00, m01, m10, m11, smax = m00 * boost, m01 * boost, m10 * boost, m11 * boost, smax * boost
    # ---- depth of field: blur sigma in px, split between the two nearest layers
    if cam.aperture > 0 and cam.focus > 0:
        sig = np.minimum(cam.aperture * np.abs(1 - cam.focus / np.maximum(z, 1)), LAYER_SIGMA[-1])
    else:
        sig = np.zeros_like(z)
    lf = np.where(sig < 0.5, 0.0, np.minimum(np.log2(np.maximum(sig, 0.5)) + 1, len(LAYER_SIGMA) - 1))
    l0 = np.floor(lf).astype(np.int32); fr = (lf - l0).astype(np.float32)
    occw = np.clip((cam.focal / np.maximum(z, 1)) ** look.occlusion, 1e-6, 1e6).astype(np.float32)
    idx = np.nonzero(vis)[0]
    gl = np.concatenate([idx, idx[fr[idx] > 0.02]])
    glay = np.concatenate([l0[idx], l0[idx][fr[idx] > 0.02] + 1])
    gw = np.concatenate([1 - fr[idx], fr[idx][fr[idx] > 0.02]])
    keep = (gw > 0.003) & (glay < len(LAYER_SIGMA)); gl, glay, gw = gl[keep], glay[keep], gw[keep]
    t1 = time.perf_counter()
    acc_total, nsamp = None, 0
    flat = atl.flat
    for L in range(len(LAYER_SIGMA) - 1, -1, -1):
        sel = glay == L; g = gl[sel]
        r = 1.0 / (1 << LAYER_SHIFT[L]); Wl, Hl = PW >> LAYER_SHIFT[L], PH >> LAYER_SHIFT[L]
        if len(g) == 0: continue
        acc = np.zeros((5, Hl * Wl), np.float64)
        if len(g):
            a_ = (al[g] * gw[sel]).astype(np.float32)
            cx, cy = sx[g] * r, sy[g] * r
            M = np.stack([m00[g], m01[g], m10[g], m11[g]], -1) * r
            lev = atl.level_for(smax[g] * r); s_l = atl.sizes[lev].astype(np.float64)
            vv_ = var[g]; cc_ = cid[g]
            ink = atl.ink[vv_, cc_]                                     # em box (u0, u1, v0, v1)
            cu = np.stack([ink[:, 0], ink[:, 1], ink[:, 0], ink[:, 1]], -1); cv = np.stack([ink[:, 2], ink[:, 2], ink[:, 3], ink[:, 3]], -1)
            px_ = cx[:, None] + M[:, 0:1] * cu + M[:, 1:2] * cv; py_ = cy[:, None] + M[:, 2:3] * cu + M[:, 3:4] * cv
            marg = 1.0 + np.maximum(smax[g] * r / s_l, 1.0)              # bilinear support, in px
            bx0 = np.floor(px_.min(1) - marg).astype(np.int64); bx1 = np.ceil(px_.max(1) + marg).astype(np.int64)
            by0 = np.floor(py_.min(1) - marg).astype(np.int64); by1 = np.ceil(py_.max(1) + marg).astype(np.int64)
            bx0 = np.maximum(bx0, 0); by0 = np.maximum(by0, 0); bx1 = np.minimum(bx1, Wl); by1 = np.minimum(by1, Hl)
            ok = (bx1 > bx0) & (by1 > by0)
            g, a_, cx, cy, M, lev, s_l, vv_, cc_ = g[ok], a_[ok], cx[ok], cy[ok], M[ok], lev[ok], s_l[ok], vv_[ok], cc_[ok]
            bx0, bx1, by0, by1 = bx0[ok], bx1[ok], by0[ok], by1[ok]
            if len(g) == 0: continue
            BW = _bucket(bx1 - bx0); BH = _bucket(by1 - by0)
            BW = np.minimum(BW, Wl); BH = np.minimum(BH, Hl)
            bx0 = np.minimum(bx0, Wl - BW); by0 = np.minimum(by0, Hl - BH)
            # affine pixel -> texel (with the -0.5 of bilinear sampling folded in)
            det_ = M[:, 0] * M[:, 3] - M[:, 1] * M[:, 2]
            i00, i01, i10, i11 = M[:, 3] / det_, -M[:, 1] / det_, -M[:, 2] / det_, M[:, 0] / det_
            ax, ay = atl.ax[lev].astype(np.float64), atl.ay[lev].astype(np.float64)
            a1, a2 = s_l * i00, s_l * i01; b1, b2 = s_l * i10, s_l * i11
            a0 = ax - 0.5 + a1 * (0.5 - cx) + a2 * (0.5 - cy); b0 = ay - 0.5 + b1 * (0.5 - cx) + b2 * (0.5 - cy)
            cwg = atl.cw[lev]; chg = atl.chh[lev]; base = atl.base[lev, vv_, cc_]
            wcol = (rgb[g] * (a_ * occw[g])[:, None]).astype(np.float32); wgt = (a_ * occw[g]).astype(np.float32)
            order = np.lexsort((BW, BH)); key = BH[order] * 100000 + BW[order]
            cuts = np.nonzero(np.diff(key))[0] + 1; starts = np.r_[0, cuts]; ends = np.r_[cuts, len(order)]
            pend_p, pend_v, pend_n = [], [], 0
            for s0, e0 in zip(starts, ends):
                o = order[s0:e0]; bh, bw = int(BH[o[0]]), int(BW[o[0]])
                for c0 in range(0, len(o), max(1, CHUNK // (bh * bw))):
                    oo = o[c0:c0 + max(1, CHUNK // (bh * bw))]
                    X = (bx0[oo][:, None, None] + np.arange(bw)[None, None, :]).astype(np.float32)
                    Y = (by0[oo][:, None, None] + np.arange(bh)[None, :, None]).astype(np.float32)
                    f32 = lambda q: q[oo].astype(np.float32)[:, None, None]
                    tu = f32(a0) + f32(a1) * X + f32(a2) * Y; tv = f32(b0) + f32(b1) * X + f32(b2) * Y
                    iu = np.floor(tu); iv = np.floor(tv); fu = tu - iu; fv = tv - iv
                    cw3 = cwg[oo][:, None, None]
                    iu = np.clip(iu.astype(np.int64), 0, cw3 - 2); iv = np.clip(iv.astype(np.int64), 0, chg[oo][:, None, None] - 2)
                    fi = base[oo][:, None, None] + iv * cw3 + iu
                    t00 = flat[fi].astype(np.float32); t01 = flat[fi + 1].astype(np.float32)
                    t10 = flat[fi + cw3].astype(np.float32); t11 = flat[fi + cw3 + 1].astype(np.float32)
                    top = t00 + (t01 - t00) * fu; bot = t10 + (t11 - t10) * fu
                    cov = (top + (bot - top) * fv) * (1 / 255.0)
                    pix = (Y.astype(np.int64) * Wl + X.astype(np.int64)).ravel()
                    pend_p.append(pix); pend_v.append((cov, oo)); pend_n += pix.size
                    if pend_n > CHUNK: _flush(acc, pend_p, pend_v, wcol, wgt, a_); pend_p, pend_v, pend_n = [], [], 0; nsamp += CHUNK
            if pend_p: _flush(acc, pend_p, pend_v, wcol, wgt, a_); nsamp += pend_n
        acc = acc.reshape(5, Hl, Wl).astype(np.float32)
        if LAYER_SIGMA[L] > 0:
            sl = LAYER_SIGMA[L] * r
            acc = np.stack([gaussian_filter(acc[k], sl, mode="nearest", truncate=3.0) for k in range(5)])
        if acc_total is None: acc_total = acc
        else:
            while acc_total.shape[1] < Hl: acc_total = _up2(acc_total)
            acc_total = acc_total + acc
    if acc_total is None: acc_total = np.zeros((5, PH, PW), np.float32)
    while acc_total.shape[1] < PH: acc_total = _up2(acc_total)
    t2 = time.perf_counter()
    # ---- resolve the order-independent composite
    Cw, Aw, Aa = acc_total[:3], acc_total[3], acc_total[4]
    colr = Cw / np.maximum(Aw, 1e-8)[None]
    cov = np.minimum(Aa, 1.0)
    extra = look.additive * np.log1p(np.maximum(Aa - 1.0, 0))
    img = background(look).copy()
    if st.rects: _quads(img, st.rects, cam)
    img = img * (1 - cov * (1 - look.additive))[..., None] + (colr * (cov + extra)[None]).transpose(1, 2, 0)
    img = img[:H, :W]
    img = finish(img, look)
    t3 = time.perf_counter()
    if profile: PROFILE.update(prep=t1 - t0, raster=t2 - t1, post=t3 - t2, samples=nsamp, glyphs=len(gl))
    return img


def _flush(acc, pend_p, pend_v, wcol, wgt, a_):
    p = np.concatenate(pend_p)
    covs = [c for c, _ in pend_v]; oos = [o for _, o in pend_v]
    for k in range(5):
        if k < 3: vals = [c * wcol[o, k][:, None, None] for c, o in zip(covs, oos)]
        elif k == 3: vals = [c * wgt[o][:, None, None] for c, o in zip(covs, oos)]
        else: vals = [c * a_[o][:, None, None] for c, o in zip(covs, oos)]
        acc[k] += np.bincount(p, np.concatenate([x.ravel() for x in vals]), minlength=acc.shape[1])


def bloom(img, strength, threshold, radius=1.0):
    """glow from the bright parts: a soft threshold at half resolution, then a pyramid of blurs added back"""
    if strength <= 0: return img
    pad = np.zeros((3, PH, PW), np.float32); pad[:, :H, :W] = img.transpose(2, 0, 1)
    half = _down2(pad)
    q = np.clip((half.max(0) - threshold) * (1.0 / max(1 - threshold, 1e-3)), 0, None)
    cur = half * (q * np.sqrt(q) * 0.9)[None]
    levels = []
    for i in range(5):
        cur = np.stack([gaussian_filter(cur[k], 1.2 * radius, mode="nearest") for k in range(3)]); levels.append(cur)
        if i < 4: cur = _down2(cur)
    wts = [0.9, 0.75, 0.6, 0.45, 0.35]
    acc = levels[-1] * wts[-1]
    for i in range(len(levels) - 2, -1, -1): acc = _up2(acc) + levels[i] * wts[i]
    acc = _up2(acc)
    return img + strength * acc[:, :H, :W].transpose(1, 2, 0)


_DITHER = None
def finish(img, look):
    global _DITHER
    img = bloom(img, look.bloom, look.bloom_threshold, look.bloom_radius)
    img = img * look.exposure
    if look.saturation != 1.0:
        g = img.mean(-1, keepdims=True); img = g + (img - g) * look.saturation
    if look.tint is not None: img = img * np.asarray(look.tint, np.float32)[None, None]
    if look.vignette > 0:
        yy = (np.arange(H, dtype=np.float32) - H / 2) / (H / 2); xx = (np.arange(W, dtype=np.float32) - W / 2) / (W / 2)
        img = img * (1 - look.vignette * np.clip(0.55 * (yy[:, None] ** 2 + 0.8 * xx[None, :] ** 2) - 0.12, 0, 1))[..., None]
    k = np.float32(0.72)                                               # soft shoulder: nothing clips, highlights roll off
    img = np.maximum(img, 0, dtype=np.float32)
    img = np.minimum(img, k) + (1 - k) * (1 - np.exp(-np.maximum(img - k, 0) * (1 / (1 - k))))
    if _DITHER is None: _DITHER = (np.random.default_rng(7).random((H, W, 1), np.float32) - 0.5) / 255.0
    return (np.clip(img + _DITHER, 0, 1) * 255 + 0.5).astype(np.uint8)
