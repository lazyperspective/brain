"""dome.py -- the sky, written: a sphere of glyphs at infinity, anchored in direction, so it never crawls.

Rows of glyphs run round the sky at fixed elevations, one line-height of angle apart; along each row the glyphs sit
at fixed azimuths, one advance apart.  Only the part of the sphere inside the lens is generated each frame.  A world
colours its dome with a shading function of direction and time (a dawn gradient, the glow round the sun, clouds of
noise drifting across it, the Snell's window over a kelp forest), so the sky is as much code as the land.  Brighter
glyphs are set heavier, as light is.
"""
import numpy as np
from . import style as S, material
from .raster import Glyphs

FAR = 1.0e7


def glyphs(cam, atl, name, shade, t=0.0, em_px=7.0, ref_focal=1000.0, el_min=-0.35, el_max=1.5707, seed=0):
    """the visible part of the dome.  shade(D (n,3), t) -> rgb (n,3) linear radiance"""
    dth = em_px * S.LINE * 0.86 / ref_focal
    dph = 0.62 * em_px / ref_focal
    B = cam.basis(); fwd = B[2]
    half = np.arctan(np.hypot(S.W0 / 2, S.H0 / 2) / cam.focal) * 1.08
    elc = np.arcsin(np.clip(fwd[1], -1, 1))
    e0, e1 = max(elc - half, el_min), min(elc + half, el_max)
    if e1 <= e0: return None
    j = np.arange(int(np.floor(e0 / dth)), int(np.ceil(e1 / dth)) + 1)
    el = j * dth
    ncol = np.maximum(np.round(2 * np.pi * np.cos(el) / dph), 1).astype(np.int64)
    azc = np.arctan2(fwd[0], fwd[2])
    span = np.where(np.abs(el) + 1.15 * half > 1.45, np.pi, np.minimum(1.35 * half / np.maximum(np.cos(np.abs(el) + 0.5 * half), 0.05), np.pi))
    step = 2 * np.pi / ncol
    i0 = np.floor((azc - span) / step).astype(np.int64); i1 = np.ceil((azc + span) / step).astype(np.int64)
    full = span >= np.pi - 1e-6
    i0 = np.where(full, 0, i0); i1 = np.where(full, ncol, i1)
    cnt = np.maximum(i1 - i0, 0)
    tot = int(cnt.sum())
    if tot == 0: return None
    r = np.repeat(np.arange(len(j)), cnt)
    ii = np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt) + i0[r]
    az = ii * step[r] + 0.37 * (j[r] % 2) * step[r]
    e = el[r]
    D = np.stack([np.cos(e) * np.sin(az), np.sin(e), np.cos(e) * np.cos(az)], -1)
    rgb = shade(D, t)
    lum = rgb.mean(1)
    ch, _ = material.stream(name, atl)
    cid = ch[(np.mod(j[r], 100003) * 7919 + np.mod(ii, ncol[r])) % len(ch)]
    wgt = np.clip(0.2 + 0.25 * np.log2(np.maximum(lum, 1e-4) / 0.05), 0.08, 0.95)
    g = Glyphs(np.asarray(cam.pos)[None] + D * FAR, np.full(tot, em_px / ref_focal * FAR), rgb.astype(np.float32),
               np.ones(tot, np.float32), wgt.astype(np.float32), cid)
    g.dirs = D
    return g
