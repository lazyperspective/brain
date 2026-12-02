"""rain.py -- rain, every drop a character, for any place that has weather.

The drops live in a box that travels with the camera but is anchored to the world: each drop has a fixed place on a
lattice that wraps round the camera (so it stays put as we fly through it) and falls at terminal speed.  A drop near
the edge of the box fades, so wrapping is never seen.  Over the open shutter each drop smears into a streak along
its fall: the streaks are the rain.  A drop is lit by the place's lights (lanterns, neon, the aurora) by the inverse
square, so rain shows where it is lit and vanishes in the dark, as real rain does; drops near the lens are drawn
soft (out of focus).
"""
import functools
import numpy as np
from ..engine import noise as N, material
from ..engine.raster import Glyphs

FALL = 7.5                                       # m/s, a steady rain


@functools.lru_cache(maxsize=4)
def lattice(n, seed):
    return np.stack([N.rand(n, seed), N.rand(n, seed + 1), N.rand(n, seed + 2)], -1), 0.010 + 0.010 * N.rand(n, seed + 3)


def glyphs(t, cam, atl, lights, n=7000, box=(14.0, 11.0, 18.0), wind=(0.8, 0.0, 0.0), amount=1.0, glow=0.0,
           ambient=(0.0, 0.0, 0.0), seed=1301):
    """the rain at time t around camera cam.  lights = (positions (K,3), power (K,3)); glow adds light of its own"""
    if amount <= 0: return None
    U, size = lattice(n, seed)
    bx, by, bz = box
    c = np.asarray(cam.pos)
    vel = np.array([wind[0], -FALL, wind[2]])
    base = U * np.array([2 * bx, 2 * by, 2 * bz]) + vel[None] * t
    # wrap round the camera, world-anchored
    rel = np.mod(base - c[None] + np.array([bx, by, bz]), np.array([2 * bx, 2 * by, 2 * bz])) - np.array([bx, by, bz])
    P = c[None] + rel
    edge = (1 - N.ss(np.abs(rel[:, 0]) / bx, 0.75, 1.0)) * (1 - N.ss(np.abs(rel[:, 1]) / by, 0.75, 1.0)) * (1 - N.ss(np.abs(rel[:, 2]) / bz, 0.75, 1.0))
    keep = (edge > 0.01) & (N.rand(n, seed + 4) < amount)
    P, size, edge = P[keep], size[keep], edge[keep]
    LP, LPhi = lights
    E = np.zeros((len(P), 3))
    for k in range(len(LP)):
        r2 = ((P - LP[k][None]) ** 2).sum(1) + 0.15
        E += LPhi[k][None] / r2[:, None]
    col = (E * 0.06 + np.asarray(ambient)[None] + glow) * edge[:, None]
    ch, _ = material.stream("world/rain.py", atl)
    m = len(P)
    return Glyphs(P, size, col.astype(np.float32), np.ones(m, np.float32), np.full(m, 0.5), ch[np.nonzero(keep)[0] % len(ch)],
                  vel=np.broadcast_to(vel, (m, 3)))
