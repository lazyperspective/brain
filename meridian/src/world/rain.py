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


@functools.lru_cache(maxsize=4)
def _splash_lattice(n, seed):
    return np.stack([N.rand(n, seed), N.rand(n, seed + 1), N.rand(n, seed + 2), N.rand(n, seed + 3)], -1)


def splashes(t, cam, atl, lights, n=900, box=(5.0, 9.0), y=0.0, period=0.7, ring=0.22, region=None, seed=1351):
    """where drops strike water: a crown of droplets thrown up for a tenth of a second, then a ring of light
    spreading over the puddle and fading.  World-anchored on a lattice that wraps round the camera on the ground;
    region(x, z) -> 0..1 says where there is standing water"""
    U = _splash_lattice(n, seed)
    bx, bz = box; c = np.asarray(cam.pos)
    fwd = cam.basis()[2]; ahead = c + np.array([fwd[0], 0.0, fwd[2]]) * bz * 0.6
    X = np.mod(U[:, 0] * 2 * bx - (ahead[0] - bx), 2 * bx) + ahead[0] - bx
    Z = np.mod(U[:, 1] * 2 * bz - (ahead[2] - bz), 2 * bz) + ahead[2] - bz
    ph = np.mod(t / period + U[:, 2], 1.0) * period                    # seconds since this point's last drop
    wet = np.ones(n) if region is None else region(X, Z)
    k = 12; a = 2 * np.pi * np.arange(k) / k
    # the ring: twelve glyphs spreading out
    rr = ring * N.ss(ph, 0.0, 0.55) + 0.01
    fade = np.exp(-ph / 0.25) * wet * N.ss(ph, 0.0, 0.03)
    P = np.stack([X[:, None] + rr[:, None] * np.cos(a)[None], np.full((n, k), y + 0.003), Z[:, None] + rr[:, None] * np.sin(a)[None]], -1).reshape(-1, 3)
    b = np.repeat(fade, k)
    # the crown: six droplets thrown up and out for a tenth of a second
    j = 6; a2 = 2 * np.pi * np.arange(j) / j + U[:, 3:4] * 6.28
    up = np.exp(-ph / 0.06) * N.ss(ph, 0.0, 0.01) * wet
    cr = 0.02 + 0.3 * ph
    Pc = np.stack([X[:, None] + cr[:, None] * np.cos(a2), y + 0.06 * np.sin(np.pi * np.clip(ph / 0.12, 0, 1))[:, None] + 0 * a2,
                   Z[:, None] + cr[:, None] * np.sin(a2)], -1).reshape(-1, 3)
    P = np.concatenate([P, Pc]); b = np.concatenate([b, np.repeat(up, j) * 1.6])
    keep = b > 0.01
    P, b = P[keep], b[keep]
    LP, LPhi = lights
    E = np.zeros((len(P), 3)) + 0.004
    for q in range(len(LP)):
        E += LPhi[q][None] / (((P - LP[q][None]) ** 2).sum(1) + 0.3)[:, None]
    col = (E * 0.08 + 0.01) * b[:, None]
    ch, _ = material.stream("world/rain.py", atl)
    return Glyphs(P, np.full(len(P), 0.012), col.astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 0.6),
                  ch[np.arange(len(P)) % len(ch)])
