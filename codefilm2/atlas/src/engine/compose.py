"""compose.py -- the darkroom every place shares: how layers of glyphs become one picture of light.

  background()     what is left of a sky where nothing shines (a vertical gradient: the only non-glyph pixels)
  additive()       light layers (stars, aurora, lanterns, neon, foam): their glyphs simply add
  glow()           the soft halo a luminous layer throws into the air around it, made from its own glyphs
  solid()          solid layers (mountains, gates, towers): letters where they are, and their blurred ink as an
                   occluder, so a form is opaque and its silhouette is made of letters
  air()            per-pixel transmittance and in-scattered light through mist and haze, from a place's lights
  mirror_air()     the same air seen in a mirror (reflected rays pass through the air toward their mirror image)
  desaturate()     keeps only part of a light's hue in the air and on white surfaces, so each place's emitters
                   stay its only saturated colours
"""
import numpy as np
import cv2
from . import style as S, light


def background(top, bottom, glow=None):
    """a vertical gradient; glow = (y in 0..1, width, rgb) adds a soft band (a horizon's afterglow)"""
    y = np.linspace(0, 1, S.H, dtype=np.float32)[:, None, None]
    img = np.asarray(top, np.float32) * (1 - y) + np.asarray(bottom, np.float32) * y
    if glow is not None:
        gy, gw, gc = glow
        img = img + np.exp(-((y - gy) / gw) ** 2) * np.asarray(gc, np.float32)
    return np.broadcast_to(img, (S.H, S.W, 3)).astype(np.float32).copy()


def solid(img, buf, sigma, gain):
    cov = buf[..., 4]
    ink = buf[..., :3] / np.maximum(buf[..., 3:4], 1e-8) * np.minimum(cov, 1.0)[..., None]
    occ = np.clip(cv2.GaussianBlur(cov, (0, 0), sigma) * gain, 0, 1)[..., None]
    occ = np.maximum(occ, np.minimum(cov, 1.0)[..., None])
    return img * (1 - occ) + ink


def glow(layer, scale=1.0, wide=0.07):
    small = cv2.resize(layer, (layer.shape[1] // 4, layer.shape[0] // 4), interpolation=cv2.INTER_AREA)
    w = cv2.resize(cv2.GaussianBlur(small, (0, 0), 12.0 * scale), (layer.shape[1], layer.shape[0]), interpolation=cv2.INTER_LINEAR)
    return (0.55 * cv2.GaussianBlur(layer, (0, 0), 2.5 * scale) + 0.38 * cv2.GaussianBlur(layer, (0, 0), 10.0 * scale)
            + wide * w)


def desaturate(c, k, fill=None):
    """keep (1 - k) of a light's hue; the rest goes to `fill` (the place's air colour).  Warm light keeps its colour."""
    fill = S.SKYFILL if fill is None else np.asarray(fill, np.float32)
    lum = c.mean(-1, keepdims=True)
    warm = np.clip((c[..., :1] - c[..., 1:2]) / np.maximum(lum, 1e-9), 0, 1)
    kk = k * (1 - warm)
    return c * (1 - kk) + lum * fill * kk


def air(cam, depth_fn, lights, lamps, lamp_phis, dens, gain=1.0, desat=0.6, fill=None, q=4):
    """transmittance and in-scattered light per pixel at 1/q resolution; depth_fn(origin, dirs) gives the distance
    to whatever each ray meets (negative: nothing)"""
    h, w = S.H // q, S.W // q
    ys, xs = np.mgrid[0:h, 0:w]
    D = cam.rays((xs.ravel() + 0.5) * q, (ys.ravel() + 0.5) * q)
    o = np.asarray(cam.pos, np.float64)
    depth = depth_fn(o, D)
    lamps = np.zeros((0, 3)) if lamps is None else np.asarray(lamps, np.float64).reshape(-1, 3)
    lamp_phis = np.zeros((0, 3)) if lamp_phis is None else np.asarray(lamp_phis, np.float64).reshape(-1, 3)
    T, L = light.inscatter(o, D, depth, lights[0], lights[1] * gain, lamps, lamp_phis, np.asarray(dens, np.float64))
    L = desaturate(L, desat, fill)
    T = cv2.resize(T.reshape(h, w), (S.W, S.H), interpolation=cv2.INTER_LINEAR)[..., None]
    L = cv2.resize(L.reshape(h, w, 3), (S.W, S.H), interpolation=cv2.INTER_LINEAR)
    return T, L


def mirror_air(ref, cam, T_air, L_air):
    h, w = ref.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w]
    D = cam.rays((xs.ravel() + 0.5) * 2, (ys.ravel() + 0.5) * 2)
    D[:, 1] = np.abs(D[:, 1])
    sx, sy, _ = cam.project(np.asarray(cam.pos) + D * 1e6)
    mx = np.clip(sx, 0, S.W - 1).astype(np.float32).reshape(h, w); my = np.clip(sy, 0, S.H - 1).astype(np.float32).reshape(h, w)
    T = cv2.remap(np.ascontiguousarray(T_air[..., 0]), mx, my, cv2.INTER_LINEAR)[..., None]
    L = cv2.remap(L_air, mx, my, cv2.INTER_LINEAR)
    return ref * T + L


def plane_depth(y=0.0, far=-1.0):
    """a depth function for a world that is a ground plane at height y under open sky"""
    def fn(o, D):
        return np.where(D[:, 1] < -1e-4, (o[1] - y) / np.maximum(-D[:, 1], 1e-9), far)
    return fn
