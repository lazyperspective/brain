"""noise.py -- smooth deterministic noise, compiled: the hand that carves ice, folds sandstone and moves water.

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


@njit(cache=True, inline="always")
def _grad3(h, x, y, z):
    a = (h & 0xFFFF) * (6.283185307179586 / 65536.0)
    c = ((h >> 16) & 0xFFFF) * (2.0 / 65536.0) - 1.0
    s = math.sqrt(max(1.0 - c * c, 0.0))
    return math.cos(a) * s * x + math.sin(a) * s * y + c * z


@njit(cache=True)
def noise3d(x, y, z, seed):
    """true 3D gradient noise in about -0.8..0.8 (ice scallops, sandstone, steam, clouds)"""
    ix = math.floor(x); iy = math.floor(y); iz = math.floor(z)
    fx = x - ix; fy = y - iy; fz = z - iz
    i = int(ix); j = int(iy); k = int(iz)
    u = _fade(fx); v = _fade(fy); w = _fade(fz)
    n000 = _grad3(_hash(i, j, k, seed), fx, fy, fz)
    n100 = _grad3(_hash(i + 1, j, k, seed), fx - 1, fy, fz)
    n010 = _grad3(_hash(i, j + 1, k, seed), fx, fy - 1, fz)
    n110 = _grad3(_hash(i + 1, j + 1, k, seed), fx - 1, fy - 1, fz)
    n001 = _grad3(_hash(i, j, k + 1, seed), fx, fy, fz - 1)
    n101 = _grad3(_hash(i + 1, j, k + 1, seed), fx - 1, fy, fz - 1)
    n011 = _grad3(_hash(i, j + 1, k + 1, seed), fx, fy - 1, fz - 1)
    n111 = _grad3(_hash(i + 1, j + 1, k + 1, seed), fx - 1, fy - 1, fz - 1)
    a = (n000 + (n100 - n000) * u) * (1 - v) + (n010 + (n110 - n010) * u) * v
    b = (n001 + (n101 - n001) * u) * (1 - v) + (n011 + (n111 - n011) * u) * v
    return a + (b - a) * w


@njit(cache=True)
def fbm3(x, y, z, octaves, seed):
    s = 0.0; a = 0.5; f = 1.0
    for o in range(octaves):
        s += a * noise3d(x * f, y * f, z * f, seed + o * 31)
        f *= 2.03; a *= 0.5
    return s


@njit(cache=True)
def vnoise3d(x, y, z, seed):
    out = np.empty(x.shape[0], np.float64)
    for i in range(x.shape[0]): out[i] = noise3d(x[i], y[i], z[i], seed)
    return out


@njit(cache=True)
def vfbm3(x, y, z, octaves, seed):
    out = np.empty(x.shape[0], np.float64)
    for i in range(x.shape[0]): out[i] = fbm3(x[i], y[i], z[i], octaves, seed)
    return out


@njit(cache=True)
def worley3d(x, y, z, seed):
    """cellular noise: distances to the nearest and second-nearest of a jittered lattice of points (F1, F2).
    F2 - F1 is zero on the ridges between cells: the rims of ice scallops, the cracks of cooling lava"""
    ix = math.floor(x); iy = math.floor(y); iz = math.floor(z)
    f1 = 9.0; f2 = 9.0
    for dk in range(-1, 2):
        for dj in range(-1, 2):
            for di in range(-1, 2):
                i = int(ix) + di; j = int(iy) + dj; k = int(iz) + dk
                h = _hash(i, j, k, seed)
                px = i + (h & 1023) / 1023.0; py = j + ((h >> 10) & 1023) / 1023.0; pz = k + ((h >> 20) & 1023) / 1023.0
                d = (x - px) ** 2 + (y - py) ** 2 + (z - pz) ** 2
                if d < f1:
                    f2 = f1; f1 = d
                elif d < f2:
                    f2 = d
    return math.sqrt(f1), math.sqrt(f2)


@njit(cache=True)
def worley2d(x, y, seed):
    ix = math.floor(x); iy = math.floor(y)
    f1 = 9.0; f2 = 9.0
    for dj in range(-1, 2):
        for di in range(-1, 2):
            i = int(ix) + di; j = int(iy) + dj
            h = _hash(i, j, 0, seed)
            px = i + (h & 1023) / 1023.0; py = j + ((h >> 10) & 1023) / 1023.0
            d = (x - px) ** 2 + (y - py) ** 2
            if d < f1:
                f2 = f1; f1 = d
            elif d < f2:
                f2 = d
    return math.sqrt(f1), math.sqrt(f2)


@njit(cache=True)
def vworley2d(x, y, seed):
    out = np.empty((x.shape[0], 2), np.float64)
    for i in range(x.shape[0]):
        a, b = worley2d(x[i], y[i], seed); out[i, 0] = a; out[i, 1] = b
    return out
