"""lux.py -- ORIGIN's renderer: a quarter of a million glyphs, lit by each other, seen through a lens, put on film.

Everything on screen is glyph light.  The passes, in order:

  1. PROJECT     every glyph now and half a frame ago (its own position and the camera's): the screen streak it draws.
  2. LOD         a glyph big enough to read is a LETTER, sampled from the FreeType atlas with an affine per glyph; a
                 glyph too small or too defocused to read is a SPLAT, a bilinear point that carries exactly the light
                 its ink would have (the atlas's ink area), so detail level never changes brightness.
  3. MOTION      letters are drawn as up to six copies along their streak, each stretched along the motion so the
                 copies join into a smear; splats are laid down as a dotted line one pixel apart.  Per glyph, true.
  4. FOCUS       glyphs go to depth-of-field layers by circle of confusion; the far layers live at half and quarter
                 resolution and are convolved with an anamorphic oval disc, so a hot glyph out of focus is an oval of
                 light with a bright rim.  Defocus is the cheapest thing the renderer draws.
  5. DUST        dust glyphs are rendered first as optical depth (and its mean depth).  Every emitter is tested against
                 it: behind the dust its light is attenuated by exp(-tau) through the dust's letter-shaped ink.
  6. GLYPH LIGHT emitters are splatted at 1/8 resolution and blurred into an irradiance field; every glyph with an
                 albedo adds back what falls on it, so gas beside a hot core glows and dust lanes get a warm rim.
  7. MEDIUM      the light scatters in a participating haze: a multi-scale in-scatter glow weighted by where the gas
                 is dense, and true radial scattering (god rays) from the brightest sources, computed in polar
                 coordinates around each light as a decaying sum along every ray, then mapped back.  Dust in E
                 casts shadow shafts for free.
  8. LENS        glare, anamorphic streaks from hot glyphs, red-orange halation, lateral chromatic aberration at the
                 edges, natural vignetting.
  9. FILM        exposure, an ACES-fitted filmic curve (rolled off, never clipped), split-tone grade, a blue-black
                 floor, luminance-weighted grain.
"""
import math, time, functools
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.signal import fftconvolve, lfilter
from . import style as S

W, H = S.W, S.H
PW, PH = -(-W // 64) * 64, -(-H // 64) * 64          # padded internal frame, divisible by 64 (the pyramids)
COC = [0.0, 1.5, 3.0, 6.0, 12.0, 24.0, 48.0, 96.0]   # depth-of-field layers: circle of confusion radius in px
SHIFT = [0, 0, 1, 1, 2, 2, 2, 2]                     # ...drawn at 1 / 2**shift resolution
CHUNK = 4_000_000
BUDGET = 14_000_000                                  # letter samples per pass (full-res equivalent)
PROFILE = {}


# ---------------------------------------------------------------------------------------------------------- helpers
def _bucket(x):
    x = np.maximum(x, 1)
    return np.where(x <= 12, x, np.where(x <= 24, (x + 1) // 2 * 2, np.where(x <= 64, (x + 3) // 4 * 4,
                    np.where(x <= 160, (x + 7) // 8 * 8, (x + 31) // 32 * 32))))


def _down2(a):
    return 0.25 * (a[..., 0::2, 0::2] + a[..., 1::2, 0::2] + a[..., 0::2, 1::2] + a[..., 1::2, 1::2])


def _up2(a):
    """2x bilinear upsample along the last two axes"""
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


def _up(a, k):
    for _ in range(k): a = _up2(a)
    return a


def _down(a, k):
    for _ in range(k): a = _down2(a)
    return a


@functools.lru_cache(maxsize=None)
def _oval(r, aspect=0.74):
    """the anamorphic bokeh: an upright oval disc of radius r (px), anti-aliased, brighter toward its rim"""
    R = int(math.ceil(r)) + 1
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    d = np.sqrt((xx / (r * aspect)) ** 2 + (yy / r) ** 2)
    k = np.clip((1 - d) * r * aspect + 0.5, 0, 1) * (0.72 + 0.45 * np.clip(d, 0, 1) ** 4)
    return (k / k.sum()).astype(np.float32)


def _blur_layer(a, L):
    """the depth-of-field kernel of layer L at its own resolution"""
    r = COC[L] / (1 << SHIFT[L])
    if r <= 0: return a
    if r < 2.5: return np.stack([gaussian_filter(c, r * 0.5, mode="constant", truncate=3.0) for c in a])
    k = _oval(round(r, 2))
    return np.stack([fftconvolve(c, k, mode="same") for c in a]).astype(np.float32)


# ---------------------------------------------------------------------------------------------------- the deposits
def _splat(acc, Wl, Hl, x, y, vals):
    """bilinear point deposits at layer resolution; vals (n, C)"""
    x = x - 0.5; y = y - 0.5
    ix = np.floor(x).astype(np.int64); iy = np.floor(y).astype(np.int64); fx = (x - ix).astype(np.float32); fy = (y - iy).astype(np.float32)
    for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        jx, jy = ix + dx, iy + dy; ok = (jx >= 0) & (jx < Wl) & (jy >= 0) & (jy < Hl)
        p = (jy * Wl + jx)[ok]; ww = w[ok]
        for c in range(acc.shape[0]): acc[c] += np.bincount(p, vals[ok, c] * ww, minlength=Hl * Wl)


def _letters(acc, Wl, Hl, cx, cy, M, var, cid, vals, atl):
    """affine-sampled letters from the atlas.  M (n,4): screen px per em along the baseline (m00, m10) and down
    (m01, m11) at layer resolution.  vals (n, C) is multiplied by coverage and summed into acc."""
    if len(cx) == 0: return
    flat = atl.flat
    Fq = (M ** 2).sum(1); dt = M[:, 0] * M[:, 3] - M[:, 1] * M[:, 2]
    smax = np.sqrt(np.maximum((Fq + np.sqrt(np.maximum(Fq * Fq - 4 * dt * dt, 0))) / 2, 1e-12))   # larger singular value
    lev = atl.level_for(smax); s_l = atl.sizes[lev].astype(np.float64)
    ink = atl.ink[var, cid]
    cu = np.stack([ink[:, 0], ink[:, 1], ink[:, 0], ink[:, 1]], -1); cv = np.stack([ink[:, 2], ink[:, 2], ink[:, 3], ink[:, 3]], -1)
    px_ = cx[:, None] + M[:, 0:1] * cu + M[:, 1:2] * cv; py_ = cy[:, None] + M[:, 2:3] * cu + M[:, 3:4] * cv
    marg = 1.0 + np.maximum(smax / s_l, 1.0)
    bx0 = np.maximum(np.floor(px_.min(1) - marg), 0).astype(np.int64); bx1 = np.minimum(np.ceil(px_.max(1) + marg), Wl).astype(np.int64)
    by0 = np.maximum(np.floor(py_.min(1) - marg), 0).astype(np.int64); by1 = np.minimum(np.ceil(py_.max(1) + marg), Hl).astype(np.int64)
    ok = (bx1 > bx0) & (by1 > by0)
    if not ok.any(): return
    cx, cy, M, lev, s_l, var, cid, vals = cx[ok], cy[ok], M[ok], lev[ok], s_l[ok], var[ok], cid[ok], vals[ok]
    bx0, bx1, by0, by1 = bx0[ok], bx1[ok], by0[ok], by1[ok]
    BW = np.minimum(_bucket(bx1 - bx0), Wl); BH = np.minimum(_bucket(by1 - by0), Hl)
    bx0 = np.minimum(bx0, Wl - BW); by0 = np.minimum(by0, Hl - BH)
    det_ = M[:, 0] * M[:, 3] - M[:, 1] * M[:, 2]
    i00, i01, i10, i11 = M[:, 3] / det_, -M[:, 1] / det_, -M[:, 2] / det_, M[:, 0] / det_
    ax, ay = atl.ax[lev].astype(np.float64), atl.ay[lev].astype(np.float64)
    a1, a2 = s_l * i00, s_l * i01; b1, b2 = s_l * i10, s_l * i11
    a0 = ax - 0.5 + a1 * (0.5 - cx) + a2 * (0.5 - cy); b0 = ay - 0.5 + b1 * (0.5 - cx) + b2 * (0.5 - cy)
    cwg = atl.cw[lev]; chg = atl.chh[lev]; base = atl.base[lev, var, cid]
    vals = vals.astype(np.float32); C = acc.shape[0]
    order = np.lexsort((BW, BH)); key = BH[order] * 100000 + BW[order]
    cuts = np.nonzero(np.diff(key))[0] + 1; starts = np.r_[0, cuts]; ends = np.r_[cuts, len(order)]
    pend_p, pend_v, pend_n = [], [], 0
    def flush():
        p = np.concatenate(pend_p)
        for c in range(C):
            acc[c] += np.bincount(p, np.concatenate([(cov * vals[oo, c][:, None, None]).ravel() for cov, oo in pend_v]), minlength=acc.shape[1])
    for s0, e0 in zip(starts, ends):
        o = order[s0:e0]; bh, bw = int(BH[o[0]]), int(BW[o[0]]); step = max(1, CHUNK // (bh * bw))
        for c0 in range(0, len(o), step):
            oo = o[c0:c0 + step]
            X = (bx0[oo][:, None, None] + np.arange(bw)[None, None, :]).astype(np.float32)
            Y = (by0[oo][:, None, None] + np.arange(bh)[None, :, None]).astype(np.float32)
            f32 = lambda q: q[oo].astype(np.float32)[:, None, None]
            tu = f32(a0) + f32(a1) * X + f32(a2) * Y; tv = f32(b0) + f32(b1) * X + f32(b2) * Y
            iu = np.floor(tu); iv = np.floor(tv); fu = tu - iu; fv = tv - iv
            cw3 = cwg[oo][:, None, None]
            inside = (iu >= 0) & (iv >= 0) & (iu <= cw3 - 2) & (iv <= chg[oo][:, None, None] - 2)
            iu = np.clip(iu.astype(np.int64), 0, cw3 - 2); iv = np.clip(iv.astype(np.int64), 0, chg[oo][:, None, None] - 2)
            fi = base[oo][:, None, None] + iv * cw3 + iu
            t00 = flat[fi].astype(np.float32); t01 = flat[fi + 1].astype(np.float32)
            t10 = flat[fi + cw3].astype(np.float32); t11 = flat[fi + cw3 + 1].astype(np.float32)
            top = t00 + (t01 - t00) * fu; bot = t10 + (t11 - t10) * fu
            cov = (top + (bot - top) * fv) * np.where(inside, 1 / 255.0, 0.0).astype(np.float32)
            pix = (Y.astype(np.int64) * Wl + X.astype(np.int64)).ravel()
            pend_p.append(pix); pend_v.append((cov, oo)); pend_n += pix.size
            if pend_n > CHUNK: flush(); pend_p, pend_v, pend_n = [], [], 0
    if pend_p: flush()


def _layers(G, idx, vals, atl, stats):
    """render glyphs `idx` (with per-glyph values (n, C)) through the depth-of-field layers -> (C, PH, PW)"""
    C = vals.shape[1]; out = None
    if len(idx) == 0: return np.zeros((C, PH, PW), np.float32)
    coc = G["coc"][idx]
    lf = np.where(coc < 0.75, 0.0, np.clip(np.log2(np.maximum(coc, 0.75) / 1.5) + 1, 0, len(COC) - 1))
    l0 = np.floor(lf).astype(np.int32); fr = lf - l0
    two = fr > 0.02
    gi = np.concatenate([np.arange(len(idx)), np.nonzero(two)[0]])
    gl = np.concatenate([l0, l0[two] + 1]); gw = np.concatenate([1 - fr, fr[two]]).astype(np.float32)
    keep = (gw > 0.003) & (gl < len(COC)); gi, gl, gw = gi[keep], gl[keep], gw[keep]
    for L in range(len(COC) - 1, -1, -1):
        sel = gi[gl == L]
        if len(sel) == 0: continue
        sh = SHIFT[L]; r = 1.0 / (1 << sh); Wl, Hl = PW >> sh, PH >> sh
        acc = np.zeros((C, Hl * Wl), np.float64)
        g = idx[sel]; v = vals[sel] * gw[gl == L][:, None]
        x0, y0 = G["px"][g] * r, G["py"][g] * r; x1, y1 = G["x"][g] * r, G["y"][g] * r
        em = G["em"][g] * r; dx, dy = x1 - x0, y1 - y0; ln = np.hypot(dx, dy)
        letter = (em >= 3.0) & (G["coc"][g] < 0.6 * G["em"][g])
        if letter.any():                                                # the letter budget: when too much of the
            li = np.nonzero(letter)[0]                                  # frame is big moving letters, the smallest
            cost = (em[li] * 0.9 + np.abs(dx[li]) + 3) * (em[li] * 1.4 + np.abs(dy[li]) + 3)   # fall back to splats
            o = li[np.argsort(-em[li])]; cs = np.cumsum(cost[np.argsort(-em[li])])
            letter[o[cs > BUDGET * 4.0 ** -SHIFT[L]]] = False
        # ---- splats: a dotted line along the streak, one sample per layer pixel
        s = ~letter
        if s.any():
            K = np.clip(np.ceil(ln[s]), 1, 384).astype(np.int64)
            area = (atl.inkarea[G["var"][g[s]], G["cid"][g[s]]] * G["area"][g[s]] * r * r)[:, None]
            vs = v[s] * area / K[:, None]; xs0, ys0, dxs, dys = x0[s], y0[s], dx[s], dy[s]
            cum = np.cumsum(K); cut = np.searchsorted(cum, np.arange(CHUNK, cum[-1] + CHUNK, CHUNK)) + 1
            for a0, a1 in zip(np.r_[0, cut[:-1]], cut):                  # in chunks: a streaking blast is 40M samples
                Kc = K[a0:a1]
                if len(Kc) == 0: continue
                rep = np.repeat(np.arange(a0, a0 + len(Kc)), Kc)
                k = np.arange(len(rep)) - np.repeat(np.cumsum(Kc) - Kc, Kc); f = (k + 0.5) / K[rep]
                _splat(acc, Wl, Hl, xs0[rep] + dxs[rep] * f, ys0[rep] + dys[rep] * f, vs[rep])
                stats["splats"] += len(rep)
        # ---- letters: up to six stretched copies along the streak
        if letter.any():
            gl_ = g[letter]; e = em[letter]; M = G["M"][gl_] * r
            K = np.clip(np.ceil(ln[letter] / (0.45 * e)), 1, 6).astype(np.int64)
            rep = np.repeat(np.arange(letter.sum()), K); k = np.arange(len(rep)) - np.repeat(np.cumsum(K) - K, K)
            f = (k + 0.5) / K[rep]
            ddx, ddy, ll = dx[letter], dy[letter], ln[letter]
            ux, uy = ddx / np.maximum(ll, 1e-6), ddy / np.maximum(ll, 1e-6)
            sig = 1 + (ll / K) / (0.6 * e)                                     # stretch so the copies join up
            Mr = M[rep]; sr = sig[rep]; uxr, uyr = ux[rep], uy[rep]
            a00 = 1 + (sr - 1) * uxr * uxr; a01 = (sr - 1) * uxr * uyr; a11 = 1 + (sr - 1) * uyr * uyr
            M2 = np.stack([a00 * Mr[:, 0] + a01 * Mr[:, 2], a00 * Mr[:, 1] + a01 * Mr[:, 3],
                           a01 * Mr[:, 0] + a11 * Mr[:, 2], a01 * Mr[:, 1] + a11 * Mr[:, 3]], -1)
            vv = (v[letter] / (K * sig)[:, None])[rep]
            _letters(acc, Wl, Hl, x0[letter][rep] + ddx[rep] * f, y0[letter][rep] + ddy[rep] * f, M2,
                     G["var"][gl_][rep], G["cid"][gl_][rep], vv, atl)
            stats["letters"] += len(rep)
        a = _blur_layer(acc.reshape(C, Hl, Wl).astype(np.float32), L)
        if out is None: out = a
        else:
            while out.shape[1] < Hl: out = _up2(out)
            out = out + a
    return np.maximum(_up(out, int(round(math.log2(PH / out.shape[1])))), 0)   # FFT ringing can dip below 0


# ---------------------------------------------------------------------------------------------------------- frame
def frame(fr, atl, profile=False):
    """Frame -> (H, W, 3) uint8"""
    T0 = time.perf_counter(); cam, look = fr.camera, fr.look; stats = dict(splats=0, letters=0)
    x, y, z = cam.project(fr.pos); px, py, pz = fr.prev_camera.project(fr.prev)
    zc = np.maximum(z, 1e-3)
    em = cam.focal * S.K * S.FS * fr.scale / zc
    me = look.max_em * S.K
    fade = np.clip((z - cam.near) / cam.near, 0, 1) * np.clip((me - em) / (0.43 * me), 0, 1)
    bad = pz <= cam.near
    px = np.where(bad, x, px); py = np.where(bad, y, py)
    if cam.aperture > 0 and cam.focus > 0: coc = np.minimum(cam.aperture * S.K * np.abs(1 - cam.focus / zc), COC[-1])
    else: coc = np.zeros_like(z)
    var = np.clip(np.floor(fr.weight * 6 + fr.hash), 0, 6).astype(np.int32) + 7 * fr.italic.astype(np.int32)
    marg = 2 * em + coc + 8
    on = (z > cam.near) & (fade > 0) & ~atl.empty[var, fr.cid]
    on &= (np.maximum(x, px) > -marg) & (np.minimum(x, px) < W + marg) & (np.maximum(y, py) > -marg) & (np.minimum(y, py) < H + marg)
    roll = fr.roll if fr.roll is not None else np.zeros(len(x), np.float32)
    c_, s_ = np.cos(roll), np.sin(roll)
    M = np.stack([em * c_, -em * s_, em * s_, em * c_], -1)              # billboards: px per em, rolled
    if fr.u is not None:                                                  # glyphs lying on a surface: the exact
        o = np.nonzero(np.isfinite(fr.u[:, 0]) & (z > cam.near))[0]       # screen images of their baseline and down
        if len(o):
            ew = (S.FS * fr.scale[o])[:, None]
            xu, yu, _ = cam.project(fr.pos[o] + fr.u[o] * ew * 0.25); xv, yv, _ = cam.project(fr.pos[o] + fr.v[o] * ew * 0.25)
            M[o] = np.stack([(xu - x[o]) * 4, (xv - x[o]) * 4, (yu - y[o]) * 4, (yv - y[o]) * 4], -1)
            Fq = (M[o] ** 2).sum(1); dt_ = M[o, 0] * M[o, 3] - M[o, 1] * M[o, 2]
            em = em.copy(); em[o] = np.sqrt(np.maximum((Fq + np.sqrt(np.maximum(Fq * Fq - 4 * dt_ * dt_, 0))) / 2, 1e-9))
    G = dict(x=x, y=y, px=px, py=py, em=em, coc=coc, var=var, cid=fr.cid, M=M,
             area=np.abs(M[:, 0] * M[:, 3] - M[:, 1] * M[:, 2]))
    emit = fr.emit * fade[:, None]
    T1 = time.perf_counter()
    # ---- dust first: optical depth, and its mean depth so emitters can tell whether they are behind it
    dust_i = np.nonzero(on & (fr.absorb > 0))[0]
    D = None
    if len(dust_i):
        tau = (fr.absorb[dust_i] * fade[dust_i] * look.dust).astype(np.float32)
        Dl = _layers(G, dust_i, np.stack([tau, tau * z[dust_i].astype(np.float32)], -1), atl, stats)
        Dq = gaussian_filter(_down(Dl, 2), (0, 1.5, 1.5))
        # the dust between the letters: each dust glyph's ink also stands for the fine dust around it, a soft body of
        # optical depth under the crisp dark letters, so a dense run of dust glyphs is an opaque lane
        D = Dl[0] + look.dust_body * _up(gaussian_filter(Dq[:1], (0, 2.5, 2.5)), 2)[0]
        Zq = Dq[1] / np.maximum(Dq[0], 1e-6); Dq = Dq[0]
    # ---- glyph light: an irradiance field at 1/8 resolution from every emitter; glyphs with albedo take it back
    em_i = np.nonzero(on & (emit.max(1) > 1e-5))[0]
    if look.irradiance > 0 and len(em_i):
        e8 = np.zeros((3, (PH >> 3) * (PW >> 3)), np.float64)
        area = atl.inkarea[var[em_i], fr.cid[em_i]] * G["area"][em_i] / 64.0
        _splat(e8, PW >> 3, PH >> 3, x[em_i] / 8, y[em_i] / 8, emit[em_i] * area[:, None])
        e8 = e8.reshape(3, PH >> 3, PW >> 3).astype(np.float32)
        I8 = sum(w * np.stack([gaussian_filter(c, s, mode="constant") for c in e8]) for s, w in ((1.5, 0.5), (4.0, 0.3), (10.0, 0.2)))
        lit = np.nonzero(on & (fr.albedo > 0))[0]
        if len(lit):
            cxy = np.stack([np.clip(y[lit] / 8 - 0.5, 0, (PH >> 3) - 1), np.clip(x[lit] / 8 - 0.5, 0, (PW >> 3) - 1)])
            rec = np.stack([map_coordinates(c, cxy, order=1) for c in I8], -1)
            emit = emit.copy(); emit[lit] += rec * (fr.albedo[lit] * look.irradiance * fade[lit])[:, None]
            em_i = np.nonzero(on & (emit.max(1) > 1e-5))[0]
    # ---- emission, split into what is behind the dust and what is in front of it
    if D is not None and len(em_i):
        cxy = np.stack([np.clip(y[em_i] / 4 - 0.5, 0, (PH >> 2) - 1), np.clip(x[em_i] / 4 - 0.5, 0, (PW >> 2) - 1)])
        dq = map_coordinates(Dq, cxy, order=1); zq = map_coordinates(Zq, cxy, order=1)
        behind = (dq > 0.01) & (z[em_i] > zq - 0.03 * zq)
        if fr.front is not None: behind &= ~fr.front[em_i]
        Eb = _layers(G, em_i[behind], emit[em_i[behind]].astype(np.float32), atl, stats)
        Ef = _layers(G, em_i[~behind], emit[em_i[~behind]].astype(np.float32), atl, stats)
        E = Eb * np.exp(-D)[None] + Ef
    else:
        E = _layers(G, em_i, emit[em_i].astype(np.float32), atl, stats)
    # ---- the light buffer for god rays: the glyphs the scene names as light sources (fr.ray > 0), splatted at
    # quarter resolution and shadowed by the dust in front of them
    Lq = None
    if look.rays > 0 and fr.ray is not None:
        ri = np.nonzero(on & (fr.ray > 0))[0]
        if len(ri):
            acc = np.zeros((3, (PH >> 2) * (PW >> 2)), np.float64)
            area = atl.inkarea[var[ri], fr.cid[ri]] * G["area"][ri] / 16.0
            _splat(acc, PW >> 2, PH >> 2, x[ri] / 4, y[ri] / 4, emit[ri] * (fr.ray[ri] * area)[:, None])
            Lq = acc.reshape(3, PH >> 2, PW >> 2).astype(np.float32)
            if D is not None: Lq = Lq * np.exp(-_down(D[None], 2)[0])[None]
    # ---- unresolved starlight: the far glyphs' light, spread wide (the Milky Way's glow, a nebula's haze)
    if look.sky > 0 and fr.sky is not None:
        si = np.nonzero(on & (fr.sky > 0) & (z > cam.near))[0]
        if len(si):
            acc = np.zeros((3, (PH >> 3) * (PW >> 3)), np.float64)
            area = atl.inkarea[var[si], fr.cid[si]] * G["area"][si] / 64.0
            _splat(acc, PW >> 3, PH >> 3, x[si] / 8, y[si] / 8, emit[si] * (fr.sky[si] * area)[:, None])
            sk = acc.reshape(3, PH >> 3, PW >> 3).astype(np.float32)
            sk = _pyramid(sk, 4, [0.15, 0.3, 0.35, 0.2], sigma=2.0)
            occ = 1.0 if D is None else np.exp(-gaussian_filter(np.pad(D, ((0, PH - D.shape[0]), (0, PW - D.shape[1]))), 1.5))[None]
            E = E + _up(sk, 3) * (look.sky * np.asarray(look.sky_tint, np.float32))[:, None, None] * occ   # behind solid bodies
    T2 = time.perf_counter()
    img = finish(E, fr, look, Lq, None if D is None else gaussian_filter(_down(D[None], 2)[0], 1.0))
    T3 = time.perf_counter()
    if profile: PROFILE.update(prep=T1 - T0, raster=T2 - T1, post=T3 - T2, glyphs=int(on.sum()), **stats)
    return img


# ------------------------------------------------------------------------------------------------ medium and lens
def _pyramid(img, levels, wts, sigma=1.2):
    """multi-scale glow: blur, halve, blur...; summed back up with weights (normalised to 1)"""
    cur = img; lv = []
    for i in range(levels):
        cur = np.stack([gaussian_filter(c, sigma, mode="constant") for c in cur]); lv.append(cur)
        if i < levels - 1: cur = _down2(cur)
    acc = lv[-1] * wts[-1]
    for i in range(levels - 2, -1, -1): acc = _up2(acc) + lv[i] * wts[i]
    return acc / sum(wts)


def _rays(src, cx, cy, decay, occ=None, k_occ=0.0, nth=1440):
    """radial scattering in polar coordinates around (cx, cy): every pixel gathers the light between it and the source,
    falling off by `decay` per pixel.  src (3, h, w) -> (3, h, w)"""
    _, h, w = src.shape
    rmax = max(np.hypot(cx - xx, cy - yy) for xx in (0, w) for yy in (0, h)); rmin = 0.0
    nr = int(min(max(rmax, 8), 1400)); dr = rmax / nr
    th = np.linspace(0, 2 * np.pi, nth, endpoint=False)[:, None]; rr = (np.arange(nr) + 0.5)[None, :] * dr
    sx, sy = cx + rr * np.cos(th) - 0.5, cy + rr * np.sin(th) - 0.5
    P = np.stack([map_coordinates(c, [sy, sx], order=1, mode="constant") for c in src])     # (3, nth, nr)
    a = decay ** dr
    Y = lfilter([1 - a], [1, -a], P * dr, axis=-1).astype(np.float32)
    if occ is not None and k_occ > 0:                                   # dust along the way shadows the shaft
        O = map_coordinates(occ, [sy, sx], order=1, mode="constant")
        Y = Y * np.exp(-k_occ * np.cumsum(O, axis=-1) * dr)[None].astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) + 0.5
    ang = (np.arctan2(yy - cy, xx - cx) % (2 * np.pi)) / (2 * np.pi) * nth; rad = np.hypot(xx - cx, yy - cy) / dr - 0.5
    Yp = np.concatenate([Y, Y[:, :1]], 1)                                                  # wrap the angle
    return np.stack([map_coordinates(c, [ang, rad], order=1, mode="nearest") for c in Yp])


def _aces(x):
    """ACES fitted (Hill): sRGB-linear in -> display-linear out, a filmic toe and a rolled shoulder"""
    i = np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]], np.float32)
    o = np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]], np.float32)
    v = np.tensordot(i, x, 1)
    v = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081)
    return np.tensordot(o, v, 1)


def _soft(x, k=0.86):
    """the last guard against clipping: above k the curve bends smoothly toward (never onto) 1"""
    return np.where(x < k, x, k + (1 - k) * (1 - np.exp(-(x - k) / (1 - k))))


def finish(E, fr, look, Lq=None, Dq=None):
    E = E[:, :H, :W].astype(np.float32)
    cam = fr.camera
    # ---- the medium: in-scatter glow, stronger where the gas is dense
    Eq = _down(np.pad(E, ((0, 0), (0, PH - H), (0, PW - W))), 2)              # 1/4 res (480, 272)
    if look.haze > 0 or look.haze_gas > 0:
        glow = _pyramid(Eq, 5, [0.30, 0.25, 0.2, 0.15, 0.10], sigma=1.6)
        lum = np.maximum(Eq.mean(0), 0); dens = gaussian_filter(lum, 3.0); dens = np.sqrt(dens / (dens.mean() * 4 + 1e-6))
        Sx = glow * (look.haze + look.haze_gas * np.clip(dens, 0, 2))[None] * np.asarray(look.haze_color, np.float32)[:, None, None]
    else:
        Sx = np.zeros_like(Eq)
    # ---- god rays from each light source, through the dust (E is already shadowed by it)
    if look.rays > 0 and look.lights and Lq is not None:
        K = look.ray_threshold                                          # a soft cap: a blinding core casts rays,
        src = Lq * (K / (Lq.mean(0, keepdims=True) + K))               # not a fog over the whole frame
        for P, wgt in look.lights:
            lx, ly, lz = cam.project(np.asarray(P, float)[None])
            if lz[0] <= cam.near: continue
            Sx = Sx + look.rays * wgt * _rays(src, lx[0] / 4, ly[0] / 4, look.ray_decay, Dq, look.ray_occlusion) * np.asarray(look.haze_color, np.float32)[:, None, None]
    E = E + _up(Sx, 2)[:, :H, :W]
    # ---- lens: glare, anamorphic streaks, halation
    if look.glare > 0:
        g = _pyramid(np.pad(E, ((0, 0), (0, PH - H), (0, PW - W))), 6, [0.35, 0.25, 0.17, 0.12, 0.07, 0.04], 1.0)[:, :H, :W]
        E = (1 - look.glare) * E + look.glare * g
    if look.streak > 0:
        lum = E.mean(0, keepdims=True)
        hot = E * np.clip((lum - look.streak_threshold) / np.maximum(lum, 1e-6), 0, 1)
        hs = 0.25 * (hot[:, 0::2, 0::2] + hot[:, 1::2, 0::2] + hot[:, 0::2, 1::2] + hot[:, 1::2, 1::2])   # (3, 960, 540)
        hs = gaussian_filter(hs, (0, 0.7, 0))
        acc = 0
        for a, w in ((0.94, 0.5), (0.985, 0.35), (0.996, 0.15)):
            f = lfilter([1 - a], [1, -a], hs, axis=-1); b = lfilter([1 - a], [1, -a], hs[..., ::-1], axis=-1)[..., ::-1]
            acc = acc + w * (f + b)
        tint = np.array([0.30, 0.52, 1.0], np.float32)[:, None, None]
        st = np.repeat(np.repeat(acc, 2, 1), 2, 2)[:, :H, :W]
        E = E + look.streak * gaussian_filter(st, (0, 0.8, 0.8)) * tint
    if look.halation > 0:
        lum = E.mean(0)
        hot = np.clip(lum - look.halation_threshold, 0, None)
        hq = _down(np.pad(hot, ((0, PH - H), (0, PW - W)))[None], 1)[0]
        hal = 0.6 * gaussian_filter(hq, 3.0) + 0.4 * gaussian_filter(hq, 10.0)
        hal = _up(hal[None], 1)[0, :H, :W]
        E = E + look.halation * hal[None] * np.array([1.0, 0.30, 0.07], np.float32)[:, None, None]
    # ---- lateral chromatic aberration: red pushed out, blue pulled in, growing with the square of the radius
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = (xx - W / 2) / (H / 2), (yy - H / 2) / (H / 2); r2 = nx * nx + ny * ny
    if look.ca > 0:
        k = look.ca * S.K / (H / 2) * r2
        for c, sgn in ((0, -1.0), (2, 1.0)):
            E[c] = map_coordinates(E[c], [yy + sgn * k * (yy - H / 2), xx + sgn * k * (xx - W / 2)], order=1, mode="nearest")
    # ---- exposure, vignette, filmic curve
    E = E * look.exposure * (1 - look.vignette * np.clip(0.5 * r2 - 0.05, 0, 1))[None]
    E = np.maximum(E, 0)
    D = _aces(E)
    if look.saturation != 1.0:
        g = (0.2126 * D[0] + 0.7152 * D[1] + 0.0722 * D[2])[None]; D = np.maximum(g + (D - g) * look.saturation, 0)
    if look.warm:
        lum = (0.2126 * D[0] + 0.7152 * D[1] + 0.0722 * D[2])[None]
        hi = np.clip(lum * 1.6, 0, 1); D = D * (1 + look.warm * (hi * np.array([0.06, 0.01, -0.07])[:, None, None]
                                                             + (1 - hi) * np.array([-0.05, 0.01, 0.06])[:, None, None]))
    D = _soft(np.maximum(D, 0)) + np.asarray(look.lift, np.float32)[:, None, None] * (1 - D)
    D = np.where(D <= 0.0031308, 12.92 * D, 1.055 * np.power(np.maximum(D, 0.0031308), 1 / 2.4) - 0.055)
    # ---- grain: luminance-weighted (none in the black), a little chroma, fixed per frame
    if look.grain > 0:
        seed = fr.seed if fr.seed is not None else int(round(fr.t * S.FPS))
        rng = np.random.default_rng(seed + 1009)
        n = rng.standard_normal((H, W), np.float32); n = gaussian_filter(n, 0.55) * 2.2
        nc = gaussian_filter(rng.standard_normal((3, H // 2, W // 2), np.float32), (0, 0.7, 0.7)) * 1.6
        nc = np.repeat(np.repeat(nc, 2, 1), 2, 2)
        L = np.clip(D.mean(0), 0, 1); amp = look.grain * np.sqrt(L) * (1 - 0.75 * L)
        D = D + amp[None] * (n[None] + 0.25 * nc)
    rng = np.random.default_rng((fr.seed if fr.seed is not None else int(round(fr.t * S.FPS))) + 77)
    D = D + (rng.random((1, H, W), np.float32) - 0.5) / 255.0
    return (np.clip(D, 0, 1) * 255 + 0.5).astype(np.uint8).transpose(1, 2, 0).copy()
