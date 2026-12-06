"""sky.py -- the night behind the aurora: a field of stars and the Milky Way, every point of light a character.

Stars live on the celestial sphere, at a distance so great the camera's sixty metres of climb cannot move them.  Their
brightness follows a steep power law, as real magnitudes do: thousands of faint ones that are single splats of ink,
a few hundred that are legible letters, and a handful hot enough to flare the lens.  The Milky Way is forty thousand
fainter characters packed around a great circle, its density carved by noise into star clouds and a dark rift.
Near the horizon the stars twinkle (smooth noise in time, never per-frame jitter).
"""
import functools
import numpy as np
from ..engine import noise as N, style as S, material
from ..engine.raster import Glyphs

FAR = 1.0e9                                        # metres: the celestial sphere
N_STARS, N_MILKY = 22000, 42000
POLE = np.array([0.62, 0.35, -0.70]); POLE /= np.linalg.norm(POLE)   # the Milky Way's plane, crossing the sky diagonally


@functools.lru_cache(maxsize=1)
def _field():
    u, v = N.rand(N_STARS, 11), N.rand(N_STARS, 12)
    y = -0.12 + 1.12 * u                            # elevation from just below the horizon (seen in reflection) up
    th = 2 * np.pi * v
    r = np.sqrt(1 - y * y)
    D = np.stack([r * np.sin(th), y, r * np.cos(th)], -1)
    m = N.rand(N_STARS, 13)
    b = 0.12 * (1.0 / np.maximum(m, 0.004)) ** 0.66  # a power law of brightness: few bright, many faint
    b = np.where(m < 0.0022, b * 6.0, b)               # and some fifty first-magnitude stars, hot enough to flare
    warm = N.rand(N_STARS, 14)
    col = np.where(warm[:, None] < 0.25, S.STAR_WARM[None], S.STAR[None]) * (0.8 + 0.4 * N.rand(N_STARS, 15))[:, None]
    em_px = np.where(b > 1.2, 4.6, np.where(b > 0.4, 3.4, 2.2))
    # the Milky Way: rejection-sample points near the great circle, then sculpt by noise
    k = N_MILKY * 4
    a, c = N.rand(k, 21), N.rand(k, 22)
    e1 = np.cross(POLE, [0, 1, 0]); e1 /= np.linalg.norm(e1); e2 = np.cross(POLE, e1)
    phi = 2 * np.pi * a
    off = 0.16 * N.rand(k, 23) ** 0.5 * np.where(N.rand(k, 24) < 0.5, -1, 1)
    M = np.cos(phi)[:, None] * e1 + np.sin(phi)[:, None] * e2 + off[:, None] * POLE
    M /= np.linalg.norm(M, axis=1, keepdims=True)
    dens = np.clip(0.55 + 1.2 * N.vfbm2(M[:, 0] * 7 + M[:, 2] * 3, M[:, 1] * 7 - M[:, 2] * 2, 4, 31), 0, 1.5)
    rift = 1 - 0.85 * np.exp(-((off - 0.02 * np.sin(phi * 3)) / 0.025) ** 2) * N.ss(np.sin(phi), -0.2, 0.6)
    keep = (c < dens * rift * np.exp(-(off / 0.11) ** 2)) & (M[:, 1] > -0.12)
    M = M[keep][:N_MILKY]
    mb = 0.16 + 0.16 * N.rand(len(M), 25) ** 3
    return D, b, col, em_px, M, mb


def glyphs(t, atl, cam):
    D, b, col, em_px, M, mb = _field()
    ch, _ = material.stream("world/sky.py", atl)
    # twinkle: stronger near the horizon, smooth in time
    tw = 1 + 0.35 * (1 - N.ss(D[:, 1], 0.05, 0.5)) * N.vnoise2(np.arange(len(D)) * 0.37, np.full(len(D), t * 3.0), 41)
    em = em_px * FAR / cam.focal
    stars = Glyphs(D * FAR + cam.pos, em, (col * (b * tw)[:, None]).astype(np.float32), np.ones(len(D)),
                   0.25 + 0.6 * N.ss(b, 0.2, 2.0), ch[np.arange(len(D)) % len(ch)])
    mil = Glyphs(M * FAR + cam.pos, np.full(len(M), 2.0 * FAR / cam.focal), S.MILKY[None] * mb[:, None], np.ones(len(M)),
                 np.full(len(M), 0.3), ch[(np.arange(len(M)) + 7919) % len(ch)])
    return [stars, mil]
