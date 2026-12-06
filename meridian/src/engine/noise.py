"""noise.py -- smooth deterministic noise, compiled: the hand that shapes mountains, folds curtains and moves water.

Gradient noise in 1, 2 and 3 dimensions from an integer hash (no tables, no state), fractal sums of it (fbm) and the
ridged variant whose creases become the aretes and couloirs of the fjord walls.  Every function is a pure function of
its arguments, so any frame can be computed alone on any core.  Scalar kernels are @njit; the v* wrappers map them
over numpy arrays.
"""
import math
import numpy as np
from numba import njit, prange


@njit(cache=True, inline="always")
def _hash(i, j, k, seed):
    h = (i * 374761393 + j * 668265263 + k * 2147483647 + seed * 144665) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) & 0xFFFFFFFF


@njit(cache=True, inline="always")
def _grad2(h, x, y):
    a = (h & 0xFFFF) * (6.283185307179586 / 65536.0)
    return math.cos(a) * x + math.sin(a) * y


@njit(cache=True, inline="always")
def _fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


@njit(cache=True)
def noise2(x, y, seed):
    """gradient noise in about -0.7..0.7, smooth (C2), period-free"""
    ix = math.floor(x); iy = math.floor(y)
    fx = x - ix; fy = y - iy
    i = int(ix); j = int(iy)
    u = _fade(fx); v = _fade(fy)
    n00 = _grad2(_hash(i, j, 0, seed), fx, fy)
    n10 = _grad2(_hash(i + 1, j, 0, seed), fx - 1.0, fy)
    n01 = _grad2(_hash(i, j + 1, 0, seed), fx, fy - 1.0)
    n11 = _grad2(_hash(i + 1, j + 1, 0, seed), fx - 1.0, fy - 1.0)
    return (n00 + (n10 - n00) * u) * (1.0 - v) + (n01 + (n11 - n01) * u) * v


@njit(cache=True)
def noise3(x, y, z, seed):
    """2D noise morphing smoothly through a third coordinate (time): two slices, blended"""
    iz = math.floor(z); fz = z - iz; k = int(iz)
    a = noise2(x + 17.31 * k, y - 9.73 * k, seed)
    b = noise2(x + 17.31 * (k + 1), y - 9.73 * (k + 1), seed)
    w = _fade(fz)
    return a + (b - a) * w


@njit(cache=True)
def fbm2(x, y, octaves, seed):
    s = 0.0; a = 0.5; f = 1.0
    for o in range(octaves):
        s += a * noise2(x * f, y * f, seed + o * 31)
        f *= 2.03; a *= 0.5
    return s


@njit(cache=True)
def ridged2(x, y, octaves, seed):
    """sharp creases where the noise crosses zero: ridges, aretes, gullies"""
    s = 0.0; a = 0.5; f = 1.0; wgt = 1.0
    for o in range(octaves):
        r = 1.0 - abs(noise2(x * f, y * f, seed + o * 57) * 1.4)
        r = r * r * wgt
        s += a * r
        wgt = min(max(r * 1.6, 0.0), 1.0)
        f *= 2.07; a *= 0.5
    return s


@njit(cache=True, parallel=False)
def vnoise2(x, y, seed):
    out = np.empty(x.shape[0], np.float64)
    for i in range(x.shape[0]): out[i] = noise2(x[i], y[i], seed)
    return out


@njit(cache=True)
def vnoise3(x, y, z, seed):
    out = np.empty(x.shape[0], np.float64)
    for i in range(x.shape[0]): out[i] = noise3(x[i], y[i], z[i], seed)
    return out


@njit(cache=True)
def vfbm2(x, y, octaves, seed):
    out = np.empty(x.shape[0], np.float64)
    for i in range(x.shape[0]): out[i] = fbm2(x[i], y[i], octaves, seed)
    return out


def rand(n, k):
    """a fixed uniform random number per index for stream k"""
    i = np.arange(n, dtype=np.uint64)
    h = (i * np.uint64(2654435761) + np.uint64(k) * np.uint64(40503) + np.uint64(97)) & np.uint64(0xFFFFFFFF)
    h ^= h >> np.uint64(15); h = (h * np.uint64(2246822519)) & np.uint64(0xFFFFFFFF); h ^= h >> np.uint64(13)
    h = (h * np.uint64(3266489917)) & np.uint64(0xFFFFFFFF); h ^= h >> np.uint64(16)
    return h.astype(np.float64) / 4294967296.0


def ss(x, a=0.0, b=1.0):
    x = np.clip((np.asarray(x, np.float64) - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)


def sss(x, a=0.0, b=1.0):
    x = np.clip((np.asarray(x, np.float64) - a) / (b - a), 0, 1); return x * x * x * (x * (6 * x - 15) + 10)
