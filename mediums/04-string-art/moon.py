"""Greedy 'thread portrait' of a full moon on a circle of nails (one continuous thread).

The result is a nail sequence: the thread runs seq[0] -> seq[1] -> ... and is wound in that order.
"""
import numpy as np
from numba import njit
from scipy import ndimage as ndi

N_NAILS = 200
R_NAIL = 196.0    # px, radius of nail circle
R_MOON = 178.0    # px, radius of the lunar disc inside it


def moon_target(size, seed=3):
    rng = np.random.default_rng(seed)
    c = size / 2
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    X, Y = (x - c) / R_MOON, (y - c) / R_MOON
    r = np.sqrt(X ** 2 + Y ** 2)
    disc = np.clip((1 - r) * R_MOON + 0.5, 0, 1)
    b = np.ones_like(X) * 0.95
    # maria (rough layout of the near side) as soft blobs, broken up by noise
    maria = [(-0.30, -0.38, 0.30), (0.18, -0.30, 0.20), (0.33, -0.05, 0.22), (-0.55, 0.05, 0.30),
             (-0.20, 0.22, 0.17), (0.45, -0.38, 0.12), (0.05, 0.05, 0.12), (-0.40, 0.45, 0.13)]
    m = np.zeros_like(X)
    for mx, my, mr in maria:
        m += np.exp(-((X - mx) ** 2 + (Y - my) ** 2) / (2 * mr ** 2))
    nz = ndi.gaussian_filter(rng.standard_normal((size, size)), 9) * 12
    m = np.clip(m * 1.1 + nz * 0.5 - 0.15, 0, 1)
    b -= 0.58 * m
    # a bright rayed crater low in the disc
    tx, ty = 0.08, 0.62
    d = np.sqrt((X - tx) ** 2 + (Y - ty) ** 2)
    b += 0.25 * np.exp(-(d / 0.05) ** 2)
    ang = np.arctan2(Y - ty, X - tx)
    rays = np.clip(np.cos(ang * 7 + 0.4) * np.cos(ang * 11), 0, 1) ** 3 * np.exp(-d / 0.5) * 0.25
    b += rays
    # limb softening
    b *= (0.86 + 0.14 * np.sqrt(np.clip(1 - r ** 2, 0, 1)))
    return np.clip(b, 0, 1.1) * disc


@njit(cache=True)
def _line_sum(res, x0, y0, x1, y1):
    L = np.hypot(x1 - x0, y1 - y0)
    n = int(L) + 1
    s = 0.0
    for k in range(n):
        t = k / n
        xi = int(x0 + (x1 - x0) * t)
        yi = int(y0 + (y1 - y0) * t)
        s += res[yi, xi]
    return s, n


@njit(cache=True)
def _line_sub(res, x0, y0, x1, y1, amt):
    L = np.hypot(x1 - x0, y1 - y0)
    n = int(L) + 1
    for k in range(n):
        t = k / n
        xi = int(x0 + (x1 - x0) * t)
        yi = int(y0 + (y1 - y0) * t)
        res[yi, xi] -= amt


@njit(cache=True)
def _greedy(res, nx, ny, n_lines, min_skip, amt):
    N = nx.shape[0]
    seq = np.empty(n_lines + 1, np.int64)
    used = np.zeros((N, N), np.uint8)
    a = 0
    seq[0] = a
    for it in range(n_lines):
        best = -1e18
        bi = -1
        for b in range(N):
            dd = abs(b - a)
            dd = min(dd, N - dd)
            if dd < min_skip or used[a, b]:
                continue
            s, n = _line_sum(res, nx[a], ny[a], nx[b], ny[b])
            if s > best:
                best = s
                bi = b
        if bi < 0:
            return seq[:it + 1]
        used[a, bi] = 1
        used[bi, a] = 1
        _line_sub(res, nx[a], ny[a], nx[bi], ny[bi], amt)
        a = bi
        seq[it + 1] = a
    return seq


def build(n_lines=760):
    size = int(2 * R_NAIL + 8)
    c = size / 2
    tgt = moon_target(size)
    # thread width ~0.8 px: each pass adds ~0.32 of local brightness on the 1px sampled path
    res = tgt * 1.0 - 0.02
    ang = np.linspace(0, 2 * np.pi, N_NAILS, endpoint=False) - np.pi / 2
    nx = c + R_NAIL * np.cos(ang)
    ny = c + R_NAIL * np.sin(ang)
    nx = np.clip(nx, 0, size - 1.001)
    ny = np.clip(ny, 0, size - 1.001)
    seq = _greedy(res, nx, ny, n_lines, 14, 0.34)
    return seq, ang


if __name__ == "__main__":
    import time
    t0 = time.time()
    seq, ang = build()
    np.save("work/moon_seq.npy", seq)
    print(len(seq), time.time() - t0)
