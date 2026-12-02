"""cosmos.py -- the nested frames of the universe, and who is made of what.

The film is one continuous camera in one world, the galaxy's frame G (world px; the disc in the x-z plane, y down).
Smaller things live in frames nested inside it, each a point and a scale:

  G   the galaxy                     radius 5200
  S   the star system, around a star-forming knot in the near arm, 1/150 of G: the sun's radius is 420 S-px
  P   the planet's neighbourhood, at the planet's place in the star system, 1/12 of S: the planet's radius is 600 P-px

A chapter builds its subject in its own frame, in comfortable numbers, and hands G positions to the renderer: a glyph's
place is the frame's origin plus scale times its local place, and its size shrinks by the same scale, so a planet is
built from the same letters as a galaxy, only smaller.  The camera dives between frames by flying: nothing is cut.

Every subject is made of its own code: the glyphs of sun.py become the sun, planet.py the planet, moon.py the moon,
ocean.py the sea, sky.py the clouds and the air, city.py the cities, rocket.py the rocket.  Everything else (the engine,
the opener, this file) stays behind as the galaxy, which from inside the star system is the night sky.
"""
import functools
import numpy as np
from .engine import fields as F, material

SIG_S = 1.0 / 150.0                    # S -> G
SIG_P = 1.0 / 12.0                     # P -> S
Q_P = np.array([3300.0, 140.0, 1100.0])  # the planet's place in S (its orbit, frozen: the film is too short for a year)
R_SUN, R_PLANET = 420.0, 600.0
T_FREEZE = (8.6, 10.6)                 # the galaxy stops turning (eased) while we dive into it


def mat():
    return material.load()


@functools.lru_cache(maxsize=None)
def ids_of(name):
    """every glyph of a source file, all readings of it, in reading order"""
    m = mat(); fi = [i for i, f in enumerate(m.files) if f.endswith("src/" + name)]
    return np.nonzero(np.isin(m.file, fi))[0]


@functools.lru_cache(maxsize=None)
def world_ids():
    """the glyphs that will become the world (and so leave the galaxy for the knot)"""
    return np.concatenate([ids_of(f) for f in ("sun.py", "planet.py", "moon.py", "ocean.py", "sky.py", "city.py", "rocket.py")])


def spin_time(t):
    """the galaxy's own clock: it runs with the film until the dive, then eases to a stop"""
    a, b = T_FREEZE
    if t <= a: return t
    x = np.linspace(a, min(t, b), 64); ramp = 1 - F.ss(x, a, b)
    return a + np.trapezoid(ramp, x) if hasattr(np, "trapezoid") else a + np.trapz(ramp, x)


def knot():
    """the star-forming knot we dive into: a point on the near arm, where the galaxy holds it once it stops turning"""
    from . import origin
    r, k = 2350.0, 0
    th = origin.arm_angle(r, k) + 0.15 * (230 + 0.10 * r) / r
    thg = th + origin.omega(r) * (spin_time(T_FREEZE[1] + 1) - origin.T_REF)
    return np.array([r * np.cos(thg), -40.0, r * np.sin(thg)])


@functools.lru_cache(maxsize=1)
def K():
    return knot()


def S2G(q):
    """star-system coordinates -> galaxy coordinates"""
    return K() + np.asarray(q, float) * SIG_S


def P2S(q):
    return Q_P + np.asarray(q, float) * SIG_P


def P2G(q):
    return S2G(P2S(q))
