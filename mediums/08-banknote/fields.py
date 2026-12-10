"""Shared helpers: grids, noise, engraved-line coverage."""
import os
import numpy as np
from scipy import ndimage as ndi

W, H = 1080, 1920
SS = int(os.environ.get('SS', '2'))
WS, HS = W * SS, H * SS
F32 = np.float32


def grid(x0, x1, y0, y1):
    """SS-pixel-centre coordinates (in final px units) for final-px box."""
    xs = (np.arange(x0 * SS, x1 * SS, dtype=F32) + 0.5) / SS
    ys = (np.arange(y0 * SS, y1 * SS, dtype=F32) + 0.5) / SS
    return np.meshgrid(xs, ys)


def sl(x0, x1, y0, y1):
    return (slice(y0 * SS, y1 * SS), slice(x0 * SS, x1 * SS))


def clipbox(x0, x1, y0, y1):
    return max(0, int(x0)), min(W, int(np.ceil(x1))), max(0, int(y0)), min(H, int(np.ceil(y1)))


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def gnoise(shape, sigma, seed):
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(shape).astype(F32)
    n = ndi.gaussian_filter(n, sigma, mode='wrap')
    n /= (n.std() + 1e-9)
    return n


def gnoise_big(shape, sigma, seed, down=4):
    """Low-frequency noise computed at reduced resolution then upsampled."""
    sh = (shape[0] // down + 2, shape[1] // down + 2)
    n = gnoise(sh, sigma / down, seed)
    n = ndi.zoom(n, down, order=1)[:shape[0], :shape[1]]
    return n.astype(F32)


def gradmag(f):
    """|grad f| per final px, numerically."""
    gy, gx = np.gradient(f)
    return np.hypot(gx, gy) * SS + 1e-6


def line_cov(f, width, gm, rough=None, minsp=1.25, fade=1.0, avg=False):
    """Coverage of engraved lines at integer level sets of f.

    width: line width in final px (array or scalar); gm: |grad f| per final px.
    Lines whose spacing drops below minsp px fade to a flat tone (prevents
    aliasing mush in converging fields)."""
    d = np.abs(f - np.rint(f)) / gm
    w = width if rough is None else width * (1.0 + rough)
    cov = np.clip((w * 0.5 - d) * SS + 0.5, 0, 1)
    sp = 1.0 / gm
    if minsp:
        k = np.clip((sp - minsp) / fade, 0, 1)
        if avg:
            cov = cov * k + (1 - k) * np.clip(np.asarray(width) * gm, 0, 1)
        else:
            cov = cov * k
    return cov.astype(F32)


def over(base, cov):
    """union of ink coverages"""
    return 1 - (1 - base) * (1 - cov)
