"""mist.py -- banks of vapour lying on the water, made of faint code and lit by the aurora.

The air itself is computed per pixel in light.inscatter; these are its visible wisps.  A few dozen banks sit on the
water between the walls, from the near shore to the head of the fjord.  Each bank is a block of short lines of code,
one line-height apart, its density carved by noise in both directions into torn wisps that thin out at their edges and
drift slowly down the fjord.  Every glyph is lit by the light it scatters toward the lens (the same clusters, the same
forward-scattering phase function); the layer is mostly softened, so the code reads as vapour, and stays faintly
legible where a wisp is dense and near.
"""
import functools, math
import numpy as np
import cv2
from numba import njit
from ..engine import noise as N, style as S, material, raster as R, light
from ..engine.raster import Glyphs
from . import terrain

BANKS, LINES = 46, 9


@functools.lru_cache(maxsize=1)
def layout():
    """glyph slots of every bank: position, em, bank, line and slot index"""
    zb = 160.0 * (3200.0 / 160.0) ** (N.rand(BANKS, 951) ** 1.1)       # distances, denser near
    yb = 2.0 + 10.0 * N.rand(BANKS, 952) * (0.5 + zb / 2500.0)           # height of each bank's base
    xb = (N.rand(BANKS, 954) - 0.5) * 2.0                                 # where across the fjord it sits
    P, E, bank, line, slot = [], [], [], [], []
    for k in range(BANKS):
        em = 0.0042 * zb[k]
        cx = terrain.centre(zb[k]); w = 290 + 0.05 * zb[k]
        width = w * (0.35 + 0.5 * N.rand(BANKS, 955)[k])
        x0 = cx + xb[k] * (w - width) * 0.8 - width
        x = np.arange(x0, x0 + 2 * width, 0.6 * em)
        for j in range(LINES):
            P.append(np.stack([x, np.full(len(x), yb[k] + j * S.LINE * em), np.full(len(x), zb[k] + j * 3.0)], -1))
            E.append(np.full(len(x), em)); bank.append(np.full(len(x), k)); line.append(np.full(len(x), j)); slot.append(np.arange(len(x)))
    return tuple(np.concatenate(a) for a in (P, E, bank, line, slot))


@njit(cache=True, fastmath=True)
def _scatter(P, o, LP, LPhi, g):
    n = P.shape[0]; out = np.zeros((n, 3), np.float32); g2 = g * g
    for i in range(n):
        vx = P[i, 0] - o[0]; vy = P[i, 1] - o[1]; vz = P[i, 2] - o[2]
        vl = math.sqrt(vx * vx + vy * vy + vz * vz); vx /= vl; vy /= vl; vz /= vl
        r_ = 0.0; g_ = 0.0; b_ = 0.0
        for k in range(LP.shape[0]):
            lx = LP[k, 0] - P[i, 0]; ly = LP[k, 1] - P[i, 1]; lz = LP[k, 2] - P[i, 2]
            r2 = lx * lx + ly * ly + lz * lz; r = math.sqrt(r2)
            c = -(vx * lx + vy * ly + vz * lz) / r
            ph = (1 - g2) / (4 * math.pi * (1 + g2 + 2 * g * c) ** 1.5)
            w = ph / r2
            r_ += LPhi[k, 0] * w; g_ += LPhi[k, 1] * w; b_ += LPhi[k, 2] * w
        out[i, 0] = r_; out[i, 1] = g_; out[i, 2] = b_
    return out


def draw(img, t, cam, cam0, cam1, atl, lights):
    P, em, bank, line, slot = layout()
    tp, _ = material.tape("engine/light.py", atl)
    n = len(P)
    drift = 2.2 * t
    X = P[:, 0] + drift
    # wisps: noise across and up the bank, morphing slowly; thinning toward the bank's top and its ends
    u = (P[:, 0] - drift * 0.3) / (60.0 + 0.05 * P[:, 2])
    dens = N.vnoise3(u, line * 0.35 + bank * 7.1, np.full(n, t * 0.2) + bank * 0.37, 961)
    dens = N.ss(dens + 0.25 * N.vnoise2(u * 3.1, line * 0.9 + bank, 962), 0.0, 0.45)
    dens *= (1 - line / LINES) ** 1.5 * N.ss(P[:, 2], 160, 420)
    keep = dens > 0.03
    k = np.nonzero(keep)[0]
    Pk = np.stack([X[k], P[k, 1], P[k, 2]], -1)
    cid = tp[(bank[k] * 4099 + line[k] * 613 + slot[k]) % len(tp)]
    S_ = _scatter(Pk, np.asarray(cam.pos, np.float64), lights[0], lights[1], light.G_PHASE)
    S_ = S_.mean(1, keepdims=True) * np.array([0.62, 0.82, 1.5], np.float32) * 0.6 + 0.4 * S_   # mostly the night's cool
    col = S_ * dens[k, None] * 4.0
    g = Glyphs(Pk, em[k], col.astype(np.float32), dens[k].astype(np.float32), np.full(len(k), 0.15), cid,
               vel=np.broadcast_to(np.array([2.2, 0.0, 0.0]), (len(k), 3)))
    buf = R.new_buffer()
    R.draw(buf, R.project(g, cam, cam0, cam1, atl), atl)
    m = buf[..., :3]
    return img + 0.15 * m + 0.45 * cv2.GaussianBlur(m, (0, 0), 2.5) + 0.40 * cv2.GaussianBlur(m, (0, 0), 9.0)
