"""snow.py -- snowflakes drifting past the lens, each one a single character.

Flakes are scattered along the camera's path, a few metres ahead of where the lens will be, and fall and sway in a
slow wind (smooth noise, never jitter).  As we glide through them they come at the lens: a few in the focal plane at
three metres are sharp letters; nearer ones open into oval bokeh, the shape an anamorphic lens gives an out-of-focus
point; all of them streak with the camera's motion.  They are lit by the sky (the aurora's light, from above) and
glint a little in the cabin's colour when it is near.

The defocus is real convolution: each flake is drawn sharp into one of five layers by the size of its circle of
confusion (with its light split between the two nearest), and each layer is convolved with an oval disc whose rim is a
touch brighter than its centre, as real bokeh is.
"""
import functools
import numpy as np
import cv2
from ..engine import noise as N, style as S, material, raster as R
from ..engine.raster import Glyphs
from . import path

COUNT = 2000
FOCUS, APERTURE = 3.0, 26.0                     # focal plane (m) and blur scale: coc(px) = A |1/d - 1/F|
BINS = [(3.0, 1.0), (6.0, 1.0), (12.0, 0.5), (24.0, 0.5), (48.0, 0.25)]   # (coc radius px, layer scale)


@functools.lru_cache(maxsize=1)
def flakes():
    n = COUNT
    tau = -0.6 + 6.0 * N.rand(n, 901)
    fwd = 0.35 + 7.0 * N.rand(n, 902) ** 1.5
    lat = (N.rand(n, 903) - 0.5) * 2 * (0.25 + 0.75 * fwd)
    ver = (N.rand(n, 904) - 0.5) * 2 * (0.4 + 1.1 * fwd)
    base = np.zeros((n, 3))
    for i in range(n):
        c = path.camera(tau[i]); B = c.basis()
        base[i] = c.pos + B[2] * fwd[i] + B[0] * lat[i] + B[1] * ver[i]
    size = 0.014 + 0.028 * N.rand(n, 905) ** 2
    return tau, base, size


def state(t):
    tau, base, size = flakes()
    n = len(tau)
    dt = t - tau
    fall = np.array([0.35, -0.75, -0.25])
    sway = np.stack([N.vnoise2(np.arange(n) * 0.13, np.full(n, t * 0.6), 911),
                     0.4 * N.vnoise2(np.arange(n) * 0.17, np.full(n, t * 0.5), 912),
                     N.vnoise2(np.arange(n) * 0.11, np.full(n, t * 0.6), 913)], -1) * 0.35
    P = base + dt[:, None] * fall[None] + sway
    vel = np.broadcast_to(fall, P.shape) + 0.0
    return P, vel, size


def draw(img, t, cam, cam0, cam1, atl, lights):
    P, vel, size = state(t)
    ch, _ = material.stream("world/snow.py", atl)
    n = len(P)
    # sky light from above: sum of the clusters seen by a flake facing up, with a little sparkle
    LP, LPhi = lights
    d = LP - cam.pos; r2 = (d ** 2).sum(1); up = np.clip(d[:, 1] / np.sqrt(r2), 0, 1)
    E = (LPhi * (up / r2)[:, None]).sum(0) * 1.5
    sparkle = 0.75 + 0.5 * np.clip(N.vnoise2(np.arange(n) * 0.31, np.full(n, t * 2.0), 921) + 0.5, 0, 1.5)
    lit = 0.25 * E / np.pi + 0.75 * (E / np.pi).mean() * np.array([0.8, 0.92, 1.25])   # white, a little of the light's hue
    col = (S.SNOW * lit)[None] * sparkle[:, None] * 9.0 + 0.015
    g = Glyphs(P, size, col.astype(np.float32), np.ones(n, np.float32), np.full(n, 0.55), ch[np.arange(n) % len(ch)], vel=vel)
    s = R.project(g, cam, cam0, cam1, atl, near=0.12)
    if s.n == 0: return img
    coc = APERTURE * np.abs(1.0 / np.maximum(s.z, 0.05) - 1.0 / FOCUS)
    # sharp (and nearly sharp) flakes straight into the image
    sharp = coc < 2.0
    buf = R.new_buffer()
    ss_ = s.take(sharp); ss_.soft = (1.0 + 0.6 * coc[sharp]).astype(np.float32)
    R.draw(buf, ss_, atl, max_sub=40)
    img = img + buf[..., :3]
    # bokeh layers
    radii = np.array([b[0] for b in BINS])
    lf = np.interp(coc, radii, np.arange(len(BINS)))
    for bi, (rad, sc) in enumerate(BINS):
        w = np.clip(1 - np.abs(lf - bi), 0, 1) * (~sharp)
        if bi == 0: w = np.where((~sharp) & (coc < radii[0]), 1.0, w)
        if bi == len(BINS) - 1: w = np.where(coc > radii[-1], 1.0, w)
        sel = w > 0.01
        if not sel.any(): continue
        s2 = s.take(sel); s2.alpha = s2.alpha * w[sel].astype(np.float32)
        for k in ("x", "y", "m00", "m01", "m10", "m11", "mvx", "mvy"): setattr(s2, k, getattr(s2, k) * sc)
        lay = R.new_buffer(sc)
        R.draw(lay, s2, atl, max_sub=24)
        img = img + cv2.resize(bokeh(lay[..., :3], rad * sc), (S.W, S.H), interpolation=cv2.INTER_LINEAR)
    return img


@functools.lru_cache(maxsize=16)
def _kernel(r):
    """an oval disc (taller than wide, as an anamorphic lens draws it) with a slightly bright rim, unit sum"""
    rx, ry = max(r, 1.0), max(r * 1.35, 1.0)
    h, w = int(np.ceil(ry)) + 2, int(np.ceil(rx)) + 2
    y, x = np.mgrid[-h:h + 1, -w:w + 1].astype(np.float32)
    q = np.sqrt((x / rx) ** 2 + (y / ry) ** 2)
    k = np.clip((1.0 - q) * max(rx, 2) * 0.9 + 0.5, 0, 1) * (0.8 + 0.35 * np.clip(q, 0, 1) ** 3)
    return (k / k.sum()).astype(np.float32)


def bokeh(layer, r):
    return cv2.filter2D(layer, -1, _kernel(round(r, 1)), borderType=cv2.BORDER_CONSTANT)
