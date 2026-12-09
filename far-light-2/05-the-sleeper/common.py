"""Shared helpers for 05-the-sleeper: noise, colour science."""
import numpy as np
from scipy import ndimage

W, H = 1080, 1920
NF = 60


def rng(seed):
    return np.random.default_rng(seed)


def value_noise(shape, cell, seed, order=3):
    """Smooth noise in [-1,1]-ish, cell = feature size in px."""
    h, w = shape
    gh, gw = int(np.ceil(h / cell)) + 4, int(np.ceil(w / cell)) + 4
    g = rng(seed).standard_normal((gh, gw)).astype(np.float32)
    z = ndimage.zoom(g, cell, order=order, mode='wrap')
    oy = int(cell)
    return z[oy:oy + h, oy:oy + w] * 0.9


def fbm(shape, cell, seed, octaves=4, gain=0.5):
    out = np.zeros(shape, np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        c = max(cell / (2 ** o), 1.5)
        out += amp * value_noise(shape, c, seed + 17 * o)
        tot += amp
        amp *= gain
    return out / tot


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    t = np.asarray(t)
    if t.ndim and np.ndim(a) and np.shape(a)[-1] == 3 and t.shape[-1:] != (3,):
        t = t[..., None]
    return a + (b - a) * t


def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]], np.float32)
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]], np.float32)
_M1i = np.linalg.inv(_M1).astype(np.float32)
_M2i = np.linalg.inv(_M2).astype(np.float32)


def lin_to_oklab(c):
    lms = c @ _M1.T
    lms = np.cbrt(np.maximum(lms, 0))
    return lms @ _M2.T


def oklab_to_lin(lab):
    lms = lab @ _M2i.T
    lms = lms ** 3
    return lms @ _M1i.T


def srgb8(c):
    """hex-ish tuple 0..255 -> linear float"""
    return srgb_to_lin(np.array(c, np.float32) / 255.0)
