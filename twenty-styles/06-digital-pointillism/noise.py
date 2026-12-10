import numpy as np
from numba import njit, prange


@njit(cache=True, inline='always')
def _hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 982451653) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF) / 16777216.0


@njit(cache=True, inline='always')
def vnoise(x, y, seed):
    ix = int(np.floor(x))
    iy = int(np.floor(y))
    fx = x - ix
    fy = y - iy
    ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    uy = fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    a = _hash(ix, iy, seed)
    b = _hash(ix + 1, iy, seed)
    c = _hash(ix, iy + 1, seed)
    d = _hash(ix + 1, iy + 1, seed)
    return (a + (b - a) * ux) + ((c + (d - c) * ux) - (a + (b - a) * ux)) * uy


@njit(cache=True)
def fbm(x, y, octaves, seed):
    s = 0.0
    amp = 0.5
    norm = 0.0
    for o in range(octaves):
        s += amp * vnoise(x, y, seed + o * 17)
        norm += amp
        x = x * 2.03 + 11.7
        y = y * 2.03 + 5.3
        amp *= 0.5
    return s / norm


@njit(cache=True)
def fbm1(x, octaves, seed):
    return fbm(x, 0.5, octaves, seed)
