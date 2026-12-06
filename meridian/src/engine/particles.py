"""particles.py -- weather and life in the air: rain, snow, steam, sand, pollen, spray, bubbles, plankton.

Every particle has a fixed place on a lattice that travels with the camera but is anchored to the world: it wraps
round a box ahead of the lens, so a particle stays put (or falls, drifts, rises) as we fly through it and the
wrapping is never seen (particles fade near the box's faces).  Smooth noise, never per-frame jitter, gives each
its turbulence.  Their velocity streaks them over the open shutter (raster), and the lens's defocus layers turn the
ones near the lens into oval bokeh (shot).
"""
import functools
import numpy as np
from . import noise as N


@functools.lru_cache(maxsize=16)
def lattice(n, seed):
    return np.stack([N.rand(n, seed), N.rand(n, seed + 1), N.rand(n, seed + 2)], -1), N.rand(n, seed + 3)


def field(t, cam, n, box, vel=(0.0, 0.0, 0.0), seed=7000, ahead=0.5, turb=0.0, turb_scale=1.0, turb_speed=0.5):
    """positions (n,3), velocities (n,3), edge fade (n,) and a per-particle random (n,) of a wrapped lattice.
    box: half sizes (x, y, z) in metres; the box is centred `ahead` of its depth in front of the camera"""
    U, r = lattice(n, seed)
    b = np.asarray(box, np.float64); v = np.asarray(vel, np.float64)
    c = np.asarray(cam.pos, np.float64) + cam.basis()[2] * b[2] * ahead
    base = U * 2 * b + v[None] * t
    rel = np.mod(base - c[None] + b, 2 * b) - b
    P = c[None] + rel
    V = np.broadcast_to(v, P.shape).copy()
    if turb > 0:
        k = np.arange(n) * 0.173
        for a in range(3):
            P[:, a] += turb * N.vnoise2(k + a * 31.7, np.full(n, t * turb_speed) + r * 5.0, 7100 + a + seed)
            V[:, a] += turb * turb_speed * 0.6 * N.vnoise2(k + a * 31.7 + 0.5, np.full(n, t * turb_speed + 0.3) + r * 5.0, 7100 + a + seed)
    edge = np.ones(n)
    for a in range(3):
        edge *= 1 - N.ss(np.abs(rel[:, a]) / b[a], 0.72, 1.0)
    return P, V, edge, r
