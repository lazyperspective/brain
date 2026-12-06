"""volume.py -- the air: fog, aerial perspective, and light scattered by the haze from glowing glyphs.

A world's air is an exponential layer (dense at y0, thinning with scale height Hs) plus a uniform haze.  Along any
ray the optical depth has a closed form, so:

  transmittance()  per glyph, from the camera to the glyph: far glyphs sink into the air exactly;
  air()            per pixel (quarter size), to whatever the depth buffer says the ray meets: the light the haze
                   scatters toward the lens, from the world's ambient sky and from the sun through a forward
                   Henyey-Greenstein phase (the glow around a low sun, the brightness of the air toward the light);
  shafts()         light shafts: the bright glyphs of a source (the sun's disc, a cave mouth, a slot of sky, the
                   lava, a neon sign) are smeared toward the light along screen-space rays and decay as they go, so
                   the haze shows a beam wherever light passes between occluders (god rays through ice, mist, water);
  glow()           the halo a luminous layer throws into the air around it, made from its own glyphs.
"""
import math
from dataclasses import dataclass, field
import numpy as np
import cv2
from numba import njit
from . import style as S


@dataclass
class Fog:
    a: float = 0.0                    # density (1/m) of the exponential layer at height y0
    y0: float = 0.0
    Hs: float = 50.0                  # its scale height (m)
    b: float = 0.0                    # uniform haze density (1/m)
    amb: object = (0.0, 0.0, 0.0)     # ambient in-scatter colour, rgb or a function of view directions (n,3) -> (n,3)
    sun: tuple = (0.0, 1.0, 0.0)      # unit direction toward the sun
    sun_col: tuple = (0.0, 0.0, 0.0)  # its in-scatter colour
    g: float = 0.6                    # forward scattering
    far: float = 20000.0              # where a ray that meets nothing stops counting


def optical_depth(o, D, dist, fog):
    """closed-form optical depth along rays o + s D (D unit, (n,3)) for s in [0, dist]"""
    dy = D[:, 1]
    e0 = np.exp(np.clip(-(o[1] - fog.y0) / fog.Hs, -60, 40))
    k = dy * dist / fog.Hs
    small = np.abs(k) < 1e-3
    expo = np.where(small, dist * (1 - 0.5 * k), fog.Hs / np.where(small, 1.0, dy) * (1 - np.exp(np.clip(-k, -60, 40))))
    return fog.a * e0 * expo + fog.b * dist


def transmittance(P, o, fog):
    o = np.asarray(o, np.float64); d = np.asarray(P, np.float64) - o[None]
    dist = np.linalg.norm(d, axis=1); D = d / np.maximum(dist, 1e-9)[:, None]
    return np.exp(-optical_depth(o, D, np.minimum(dist, fog.far), fog)).astype(np.float32)


def air(zb, cam, fog, scale=1.0):
    """in-scattered light per pixel (full render size) for the depth buffer zb (view-axis depth, inf = nothing)"""
    h, w = zb.shape
    q = S.W * scale / w
    ys, xs = np.mgrid[0:h, 0:w]
    D = cam.rays((xs.ravel() + 0.5) * q, (ys.ravel() + 0.5) * q, S.SCALE * scale)
    fwd = cam.basis()[2]
    z = zb.ravel()
    dist = np.where(np.isfinite(z), z / np.maximum(D @ fwd, 1e-3), fog.far)
    T = np.exp(-optical_depth(np.asarray(cam.pos, np.float64), D, np.minimum(dist, fog.far), fog))
    amb = fog.amb(D) if callable(fog.amb) else np.broadcast_to(np.asarray(fog.amb, np.float64), D.shape)
    c = D @ np.asarray(fog.sun, np.float64); g = fog.g
    ph = (1 - g * g) / (4 * np.pi * (1 + g * g - 2 * g * c) ** 1.5) * 4 * np.pi
    L = (1 - T)[:, None] * (amb + np.asarray(fog.sun_col, np.float64)[None] * ph[:, None])
    L = cv2.resize(L.reshape(h, w, 3).astype(np.float32), (int(round(S.W * scale)), int(round(S.H * scale))),
                   interpolation=cv2.INTER_LINEAR)
    return L


@njit(cache=True, fastmath=True)
def _shafts(src, lx, ly, steps, decay, reach):
    h, w, _ = src.shape
    out = np.zeros_like(src)
    for j in range(h):
        for i in range(w):
            dx = (lx - i) * reach / steps; dy = (ly - j) * reach / steps
            x = i + 0.0; y = j + 0.0
            acc0 = 0.0; acc1 = 0.0; acc2 = 0.0; wgt = 1.0
            for k in range(steps):
                x += dx; y += dy
                ix = int(x); iy = int(y)
                if ix < 0 or iy < 0 or ix >= w - 1 or iy >= h - 1:
                    break
                fx = x - ix; fy = y - iy
                for c in range(3):
                    v = ((src[iy, ix, c] * (1 - fx) + src[iy, ix + 1, c] * fx) * (1 - fy)
                         + (src[iy + 1, ix, c] * (1 - fx) + src[iy + 1, ix + 1, c] * fx) * fy)
                    if c == 0: acc0 += v * wgt
                    elif c == 1: acc1 += v * wgt
                    else: acc2 += v * wgt
                wgt *= decay
            out[j, i, 0] = acc0 / steps; out[j, i, 1] = acc1 / steps; out[j, i, 2] = acc2 / steps
    return out


def shafts(src, cam, light_dir=None, light_xy=None, steps=48, decay=0.965, reach=0.9, strength=1.0, q=4):
    """god rays from the source image src (full render size, linear) toward a light given by its world direction
    (at infinity) or its screen position.  Fades out as the light goes behind the camera."""
    H, W = src.shape[:2]
    if light_xy is None:
        d = np.asarray(light_dir, np.float64); fwd = cam.basis()[2]
        facing = float(np.clip((d @ fwd) * 3.0, 0, 1))
        if facing <= 0: return np.zeros_like(src)
        x, y, _ = cam.project(np.asarray(cam.pos, np.float64)[None] + d[None] * 1e6, S.SCALE * W / S.W)
        lx, ly = float(x[0]), float(y[0])
    else:
        lx, ly = light_xy; facing = 1.0
    small = cv2.resize(src, (W // q, H // q), interpolation=cv2.INTER_AREA).astype(np.float32)
    lx_, ly_ = float(np.clip(lx / q, -4 * W, 5 * W)), float(np.clip(ly / q, -4 * H, 5 * H))
    out = _shafts(np.ascontiguousarray(small), lx_, ly_, steps, decay, reach)
    return cv2.resize(out, (W, H), interpolation=cv2.INTER_LINEAR) * (strength * facing)


def glow(layer, sigma=10.0, wide=0.07):
    """a luminous layer's halo in the air: a narrow and a wide blur of its own light (sigma in full-frame px)"""
    s = S.SCALE * layer.shape[1] / S.W
    small = cv2.resize(layer, (max(layer.shape[1] // 4, 1), max(layer.shape[0] // 4, 1)), interpolation=cv2.INTER_AREA)
    wd = cv2.resize(cv2.GaussianBlur(small, (0, 0), max(sigma * 1.2 * s, 0.5)), (layer.shape[1], layer.shape[0]),
                    interpolation=cv2.INTER_LINEAR)
    return (0.55 * cv2.GaussianBlur(layer, (0, 0), max(2.5 * s, 0.4)) + 0.38 * cv2.GaussianBlur(layer, (0, 0), max(sigma * s, 0.5))
            + wide * wd)


def upsample(zb, scale=1.0):
    """the depth buffer at full render size (inf kept)"""
    z = np.where(np.isfinite(zb), zb, 1e9).astype(np.float32)
    return cv2.resize(z, (int(round(S.W * scale)), int(round(S.H * scale))), interpolation=cv2.INTER_NEAREST)
