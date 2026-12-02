"""water.py -- the fjord's surface: a moving mirror, and rows of code riding on it.

The water is a sum of sixteen travelling waves, from 25 cm ripples to a 30 m swell, mostly running down the fjord
toward us.  It is drawn in two parts.

THE MIRROR.  The whole world above the water, mirrored and drawn by shot.py at half resolution, is what the water
reflects.  For each pixel that looks down at the water we find the point it sees, the slope of the waves there and
the exact reflected direction; the reflection is fetched from where that direction lands in the mirrored image, so
every wave bends it.  Waves finer than the pixel's footprint cannot be resolved (far away at a grazing angle they
average out); they are removed from the slope and their energy becomes a soft vertical smear instead, which is what
makes a distant reflection streak.  Fresnel weights it all: black glass straight down, a mirror toward the horizon.

THE RIPPLES.  Rows of glyphs lie on the surface, each a line of code from water.py, across the fjord.  Their layout
is a clipmap: rows sit on a world grid of 2 cm, and a row's level is the number of times its index halves, so where
the camera needs rows only every 8 m the rows of level 9 and up are drawn, fading in and out by distance, and
nothing ever slides.  The glyphs' size follows distance the same way, by powers of two, cross-faded.  Each glyph tilts
with the wave under it and shows the reflection its own tilted face catches: code made of reflected light.
"""
import functools, math
import numpy as np
import cv2
from numba import njit, prange
from ..engine import noise as N, style as S, material
from ..engine.raster import Glyphs
from . import terrain

G = 9.81
BODY = np.array([0.0003, 0.0006, 0.0017], np.float32)     # the water's own darkness (upwelling light)
ROW0 = 0.02                                                # the finest row spacing, metres
EM0 = 0.004                                                # the finest glyph em, metres


@functools.lru_cache(maxsize=1)
def waves():
    k = 16
    lam = 0.45 * (30.0 / 0.45) ** (np.arange(k) / (k - 1))
    ang = np.radians(180.0 + 55.0 * (N.rand(k, 801) - 0.5) * 2) + 0.4 * (N.rand(k, 806) - 0.5)
    kx, kz = np.sin(ang) * 2 * np.pi / lam, np.cos(ang) * 2 * np.pi / lam
    steep = 0.0032 * (0.7 + 0.6 * N.rand(k, 802))
    amp = steep * lam / (2 * np.pi)
    omega = np.sqrt(G * 2 * np.pi / lam)
    phase = 2 * np.pi * N.rand(k, 803)
    return np.stack([kx, kz, amp, omega, phase, lam], -1)


@njit(cache=True)
def fresnel(c):
    """reflectance at an angle whose cosine to the normal is c: Schlick's curve, lifted the way a polariser-free
    night exposure records still water (dark looking straight down, a mirror toward the horizon)"""
    return 0.16 + 0.84 * (1.0 - c) ** 3


@njit(cache=True, fastmath=True)
def _surface(W, x, z, t, fa, fp, vx, vz):
    """height, slopes and the slope variance removed by a footprint (fa along the view, fp across it)"""
    h = 0.0; sx = 0.0; sz = 0.0; lost = 0.0
    for i in range(W.shape[0]):
        kx, kz, a, om, ph, lam = W[i, 0], W[i, 1], W[i, 2], W[i, 3], W[i, 4], W[i, 5]
        kk = math.sqrt(kx * kx + kz * kz)
        ca = abs(kx * vx + kz * vz) / kk; sa = math.sqrt(max(1 - ca * ca, 0.0))
        foot = math.sqrt((fa * ca) ** 2 + (fp * sa) ** 2)
        att = math.exp(-(2.2 * foot / lam) ** 2)
        th = kx * x + kz * z - om * t + ph
        s, c = math.sin(th), math.cos(th)
        h += a * s * att
        sx += a * kx * c * att; sz += a * kz * c * att
        lost += 0.5 * (a * kk) ** 2 * (1 - att * att)
    return h, sx, sz, lost


@njit(cache=True, fastmath=True)
def _mirror_map(W, R, o, f, t, q, h, w, Wf, Hf):
    """per pixel of a q-reduced grid: where to fetch the reflection (full-res screen coords), Fresnel, roughness"""
    mx = np.full((h, w), -1.0, np.float32); my = np.full((h, w), -1.0, np.float32)
    F = np.zeros((h, w), np.float32); rough = np.zeros((h, w), np.float32)
    wx = np.zeros((h, w), np.float32); wz = np.zeros((h, w), np.float32)
    for j in range(h):
        for i in range(w):
            sx_ = (i + 0.5) * q; sy_ = (j + 0.5) * q
            dx = (sx_ - Wf / 2) * R[0, 0] - (sy_ - Hf / 2) * R[1, 0] + f * R[2, 0]
            dy = (sx_ - Wf / 2) * R[0, 1] - (sy_ - Hf / 2) * R[1, 1] + f * R[2, 1]
            dz = (sx_ - Wf / 2) * R[0, 2] - (sy_ - Hf / 2) * R[1, 2] + f * R[2, 2]
            nn = math.sqrt(dx * dx + dy * dy + dz * dz); dx /= nn; dy /= nn; dz /= nn
            if dy > -1e-4: continue
            s = o[1] / -dy
            x = o[0] + dx * s; z = o[2] + dz * s
            wx[j, i] = x; wz[j, i] = z
            hl = math.sqrt(dx * dx + dz * dz)
            fp = s / f; fa = fp / max(-dy, 1e-3)
            hh, gx, gz, lost = _surface(W, x, z, t, fa, fp, dx / hl, dz / hl)
            nx, ny, nz = -gx, 1.0, -gz
            l = math.sqrt(nx * nx + ny * ny + nz * nz); nx /= l; ny /= l; nz /= l
            dn = dx * nx + dy * ny + dz * nz
            rx = dx - 2 * dn * nx; ry = dy - 2 * dn * ny; rz = dz - 2 * dn * nz
            # the mirrored world is drawn as if seen from the same camera: the reflected ray's mirror image
            ry = -ry
            cx = rx * R[0, 0] + ry * R[0, 1] + rz * R[0, 2]
            cy = rx * R[1, 0] + ry * R[1, 1] + rz * R[1, 2]
            cz = rx * R[2, 0] + ry * R[2, 1] + rz * R[2, 2]
            if cz < 1e-3: cz = 1e-3
            mx[j, i] = Wf / 2 + f * cx / cz
            my[j, i] = Hf / 2 - f * cy / cz
            c = min(max(-dn, 0.0), 1.0)
            F[j, i] = fresnel(c)
            rough[j, i] = min(math.sqrt(lost) * 18.0, 1.0)
    return mx, my, F, rough, wx, wz


def reflect(img, ref, t, cam, amp=1.0, body=None, surface=None):
    """the mirror: img below the horizon becomes the water's body plus the moving reflection of ref (half-res).
    Other places use the same mirror for wet ground: amp scales the waves (0.2 for puddles shivering in rain), body
    is the surface's own colour, and surface(x, z) -> (reflectance, roughness, body weight) maps where it is wet."""
    q = 2; h, w = S.H // q, S.W // q
    R = cam.basis(); o = np.asarray(cam.pos, np.float64)
    Wv = waves().copy(); Wv[:, 2] *= amp
    mx, my, F, rough, wx, wz = _mirror_map(Wv, R, o, cam.focal, t, q, h, w, S.W, S.H)
    BODY_ = BODY if body is None else np.asarray(body, np.float32)
    if surface is not None:
        kF, kr, kb = surface(wx, wz)
        F = F * kF; rough = np.clip(rough + kr, 0, 1); kb = np.broadcast_to(np.asarray(kb, np.float32), F.shape)
    else:
        kb = None
    sharp = cv2.remap(ref, mx * 0.5 - 0.5, my * 0.5 - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    soft_ref = cv2.GaussianBlur(ref, (0, 0), sigmaX=0.8, sigmaY=7.0)
    soft = cv2.remap(soft_ref, mx * 0.5 - 0.5, my * 0.5 - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    r = rough[..., None]
    bod = BODY_[None, None] if kb is None else kb[..., None] * BODY_[None, None]
    water = bod * (1 - F[..., None]) + F[..., None] * (sharp * (1 - r) + soft * r)
    wet = (mx >= 0).astype(np.float32)
    water = cv2.resize(water, (S.W, S.H), interpolation=cv2.INTER_LINEAR)
    wet = cv2.resize(wet, (S.W, S.H), interpolation=cv2.INTER_LINEAR)[..., None]
    return img * (1 - wet) + water * wet


# ---- the ripples ------------------------------------------------------------------------------------------------
def _levels(j):
    """the level of row j: how many times its index halves (row 0 is of every level)"""
    j = np.asarray(j, np.int64); lv = np.zeros(j.shape, np.int64); jj = j.copy()
    for k in range(20):
        m = (jj % 2 == 0) & (jj != 0); lv += m; jj = np.where(m, jj // 2, jj)
    return np.where(j == 0, 20, lv)


@njit(cache=True, fastmath=True)
def _heights(W, x, z, t, em):
    n = x.shape[0]; out = np.empty((n, 3))
    for i in range(n):
        h, sx, sz, _ = _surface(W, x[i], z[i], t, em[i], em[i], 0.0, 1.0)
        out[i, 0] = h; out[i, 1] = sx; out[i, 2] = sz
    return out


def ripples(t, cam, atl):
    """this frame's rows of code on the water (world-anchored, chosen by the clipmap rule)"""
    o = np.asarray(cam.pos); f = cam.focal; h = max(o[1], 0.3)
    R = cam.basis(); fwd = R[2]; hfwd = fwd[[0, 2]] / np.linalg.norm(fwd[[0, 2]])
    # nearest visible water ahead, and the far limit of the ripple rows
    bottom_el = np.radians(cam.pitch - np.degrees(np.arctan(S.H / 2 / f)))
    d_near = h / np.tan(-bottom_el) if bottom_el < -0.01 else 1e9
    d_near = max(d_near * 0.92, 0.25); d_far = 2600.0
    out_P, out_em, out_a, out_cid, out_row = [], [], [], [], []
    tp, _ = material.tape("world/water.py", atl)
    # rows: walk through distance bands by level
    for L in range(0, 17):
        dz = ROW0 * 2 ** L
        # rows of level L are drawn wherever the spacing needed there is under 2 dz (finer places use them too);
        # needed spacing: rows a few pixels apart on screen, and no closer than the glyphs are tall
        def need(d):
            dist = np.hypot(d, h)
            return np.maximum(7.0 * dist ** 2 / (f * h), 1.15 * 15.0 * dist / f)
        ds = np.geomspace(d_near, d_far, 400); nd = need(ds)
        sel = nd < 2 * dz
        if not sel.any(): continue
        d0, d1 = ds[sel].min(), ds[sel].max()
        zc0 = o[2] + d0 * hfwd[1] - 30; zc1 = o[2] + d1 * hfwd[1] + 30
        j = np.arange(int(np.floor(zc0 / dz)), int(np.ceil(zc1 / dz)) + 1)
        j = j[(j % 2 == 1) | (L == 16)] if L > 0 else j[j % 2 == 1]
        zr = j * dz
        d = np.maximum((zr - o[2]) / max(hfwd[1], 0.2), 1e-3)
        lvn = np.log2(np.maximum(need(d), 1e-6) / ROW0)
        alpha_r = np.clip(L + 1.0 - lvn, 0, 1) * (d > d_near * 0.85) * (1 - N.ss(d, 250.0, d_far))
        keep = alpha_r > 0.01
        if not keep.any(): continue
        zr, d, alpha_r, jr = zr[keep], d[keep], alpha_r[keep], j[keep] * 2 ** L
        dist = np.hypot(d, h)
        # glyph size: about 11 px across, larger near the lens; two power-of-two levels cross-faded
        em_need = 15.0 * dist / f * (1 + 0.8 * np.exp(-dist / 3.0))
        lg = np.log2(em_need / EM0); g0 = np.floor(lg).astype(int); fr = lg - g0
        half = np.tan(np.radians(31.0)) * dist + 2.0
        xc = o[0] + d * hfwd[0] / max(hfwd[1], 0.2)
        for gl, wgt in ((g0, 1 - fr), (g0 + 1, fr)):
            em = EM0 * 2.0 ** gl; adv = 0.6 * em
            i0 = np.floor((xc - half) / adv).astype(np.int64); i1 = np.ceil((xc + half) / adv).astype(np.int64)
            cnt = np.maximum(i1 - i0, 0); cnt = np.where(wgt > 0.03, cnt, 0)
            tot = int(cnt.sum())
            if tot == 0: continue
            r = np.repeat(np.arange(len(zr)), cnt)
            ii = np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt) + i0[r]
            x = ii * adv[r]
            # text: each row is a run of water.py's tape, the same letters wherever the row is seen from
            off = (jr[r] * 7919 + gl[r] * 104729) % len(tp)
            cid = tp[(off + ii) % len(tp)]
            ok = cid >= 0
            # stay on the water, between the walls
            cxz = np.array([terrain.centre(zz) for zz in zr])
            wall = 290.0 + 0.05 * zr
            ok &= np.abs(x - cxz[r]) < wall[r] - 15
            out_P.append(np.stack([x[ok], np.zeros(ok.sum()), zr[r][ok]], -1))
            out_em.append(em[r][ok]); out_a.append((alpha_r * wgt)[r][ok]); out_cid.append(cid[ok]); out_row.append(jr[r][ok])
    if not out_P: return None
    P = np.concatenate(out_P); em = np.concatenate(out_em); a = np.concatenate(out_a); cid = np.concatenate(out_cid)
    hs = _heights(waves(), P[:, 0], P[:, 2], t, em * 1.5)
    P[:, 1] = hs[:, 0]
    u = np.stack([np.ones(len(P)), hs[:, 1], np.zeros(len(P))], -1); u /= np.linalg.norm(u, axis=1, keepdims=True)
    # each glyph rides the face of its wave, the side turned toward us, so it leans up out of the flat
    v = np.stack([np.zeros(len(P)), hs[:, 2] - 0.9, -np.ones(len(P))], -1); v /= np.linalg.norm(v, axis=1, keepdims=True)
    nrm = np.stack([-hs[:, 1], np.ones(len(P)), -hs[:, 2]], -1); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    return P, em, a, cid, u, v, nrm


def sample(img, x, y):
    """bilinear samples of img at many points (laid out as a 2D map, as OpenCV wants)"""
    n = len(x); w = 1024; h = (n + w - 1) // w
    mx = np.full(h * w, -10, np.float32); my = np.full(h * w, -10, np.float32); mx[:n] = x; my[:n] = y
    out = cv2.remap(img, mx.reshape(h, w), my.reshape(h, w), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return out.reshape(h * w, -1)[:n]


def draw_ripples(img, t, cam, cam0, cam1, atl, ref):
    """the rows of code, each glyph showing what its own tilted face reflects, and a sheen of the whole sky"""
    sheen = cv2.resize(ref, (8, 8), interpolation=cv2.INTER_AREA).reshape(-1, 3).mean(0).mean() * 2.0 * np.array([0.6, 0.85, 1.55])
    from ..engine import raster as R_
    rp = ripples(t, cam, atl)
    if rp is None: return img                                         # looking up: no water in the frame
    P, em, a, cid, u, v, nrm = rp
    o = np.asarray(cam.pos)
    d = P - o; dist = np.linalg.norm(d, axis=1); d /= dist[:, None]
    dn = (d * nrm).sum(1)
    r = d - 2 * dn[:, None] * nrm
    r[:, 1] *= -1                                                     # into the mirrored image
    sx, sy, z = cam.project(o + r * 1e6)
    col = sample(ref, sx * 0.5 - 0.5, sy * 0.5 - 0.5)
    c = np.clip(-dn, 0, 1); F = fresnel(c)
    col = col * (F * 1.5)[:, None] + BODY[None] * 0.5 + (F * 0.6)[:, None] * sheen[None]
    g = Glyphs(P, em, col.astype(np.float32), a, np.full(len(P), 0.45), cid, mode=2, u=u, v=v)
    s = R_.project(g, cam, cam0, cam1, atl)
    # near the lens the ripples fall out of focus (the lens is focused on the mountains)
    s.soft = (1.0 + np.clip(6.0 / np.maximum(s.z, 0.05) - 0.6, 0, 7.0)).astype(np.float32)
    buf = R_.new_buffer()
    R_.draw(buf, s, atl, max_sub=20)
    cov = buf[..., 4:5]
    ink = buf[..., :3] / np.maximum(buf[..., 3:4], 1e-8) * np.minimum(cov, 1)
    op = np.minimum(cov, 1)
    return img * (1 - 0.3 * op) + 0.9 * ink                         # glints: they show where they catch light
