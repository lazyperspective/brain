"""timeline.py -- the film, composed: forty seconds, one camera, one material.

  0.0   the caret, the bang, lines of code thrown past the lens, the pillars          origin.py (all the code)
  4.4   def ignite: the cloud falls into a galaxy, which forms and turns              origin.py
  7.8   the dive: into the near arm, past its clusters, toward one knot               lens.py, cosmos.py
 11.0   a star is born: collapse, jets, ignition, a living sun, a flare                sun.py
 16.5   out along the solar wind into the disk; rocks merge; a molten world; the moon  planet.py, moon.py
 24.0   rain, and the sea; clouds, lightning, the air's glow, a sunrise                ocean.py, sky.py
 31.0   the night side: cities written across the continents; a launch                 city.py, rocket.py
 36.0   the return: planet, sun, galaxy, a point of light, the caret                   this file

The opener (origin.py) places every glyph; each chapter then takes the glyphs made of its own source file and puts
them where its subject is, in its own frame (cosmos.py).  The galaxy's glyphs stay where they are: from inside the
star system they are the night sky.  The last frame is the first: the film loops on the caret.
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from .engine.state import Look
from . import origin, lens, cosmos as CO

LOOP_T = (S.NFRAMES - 1) / S.FPS          # the last frame, which is frame 0 again
CHAPTERS = []                             # modules with ids(), active(t), pos(t), light(t), dress(t, fr)


def chapters():
    if not CHAPTERS:
        from . import sun, planet, moon, ocean, sky, city, rocket
        CHAPTERS.extend([sun, planet, moon, ocean, sky, city, rocket])
    return CHAPTERS


def bubble(p, t):
    """the knot's neighbourhood empties as we dive: stars that would hang in front of the lens drift out of the way"""
    w = float(F.sss((t - 8.6) / 2.0) * (1 - F.sss((t - 36.0) / 1.2)))  # (on the way home the arm closes round us)
    if w <= 0: return p
    d = p - CO.K(); r = np.linalg.norm(d, axis=1)
    # the gas of the arm within 450 px gathers into a shell 95-160 px round the knot: the walls of its bubble
    target = np.where(r < 450, 95.0 + 0.145 * r * (1 + 0.15 * np.sin(r)), r)
    return CO.K() + d / np.maximum(r, 1e-6)[:, None] * (r + (target - r) * w)[:, None]


def pushed(t):
    """the galaxy glyphs that lie in the knot's bubble (their light becomes its walls)"""
    if not (8.6 < t < 37.2): return None
    from . import heavens
    L = origin.layout(); p = origin.galaxy_pos(t)[0]
    return (np.linalg.norm(p - CO.K(), axis=1) < 450.0) & heavens.parts()["gal"] & ~cluster_mask()


@functools.lru_cache(maxsize=None)
def cluster_mask():
    m = np.zeros(origin.mat().n, bool); m[cluster_parts()["ids"]] = True; m[origin.readable()["special"]] = True
    return m


def frame(t):
    """the Frame at film time t"""
    if t >= LOOP_T - 1e-6:                                               # the loop: the last frame IS frame 0
        fr = frame(0.0); fr.seed = 0; return fr
    fr = origin.frame(t)
    fr.pos = bubble(fr.pos, t); fr.prev = bubble(fr.prev, t - origin.SHUTTER)
    sc = lens.path(t)[5]
    if sc < 0.999:                                                       # inside the galaxy its stars are points:
        k = 1 - F.ss(t, 36.0, 36.9)                                      # (on the way home they grow back, and stream past)
        fr.scale = (fr.scale * sc ** (0.78 * k)).astype(np.float32)      # they shrink as the camera does, and keep
        fr.emit = (fr.emit * sc ** (-0.75 * k)).astype(np.float32)       # most of their light
        v = float(F.sss((t - 35.8) / 0.5) * (1 - F.sss((t - 38.2) / 0.8)))
        if v > 0:                                                        # streaming home, the stars nearest the lens
            from . import heavens                                        # (nearer than half our distance from the
            g = heavens.parts()["gal"]; cam = fr.camera.pos              #  knot) are let go: no streak across the lens
            dc = np.linalg.norm(cam - CO.K()); gap = np.linalg.norm(fr.pos[g] - cam, axis=1)
            fr.emit[g] = (fr.emit[g] * (1 - v * (1 - F.ss(gap, 0.6 * dc, 1.8 * dc)))[:, None]).astype(np.float32)
    if 8.4 < t < 11.4: clusters(t, fr)
    from . import heavens
    heavens.dress(t, fr, sc, pushed(t))
    for ch in chapters():
        if ch.active(t): ch.dress(t, fr)
    fr.look = look(t, fr.look)
    fr.look.sky, fr.look.sky_tint = heavens.sky_look(t)
    if t > T_CRUNCH: crunch(t, fr)
    return fr


@functools.lru_cache(maxsize=None)
def cluster_parts():
    """star clusters along the dive: some of the arm's young stars, gathered into a dozen clusters set beside the
    camera's path, so that during the fall they stream past the lens"""
    L = origin.layout(); m = origin.mat(); g = np.random.default_rng(37)
    pool = np.nonzero(L["P"]["arm"] & ~np.isin(np.arange(m.n), CO.world_ids()) & ~origin.readable()["special"])[0]
    ids = pool[:: max(1, len(pool) // 24000)][:24000]; NC = 12; k = np.arange(len(ids)) * NC // len(ids)
    tk = np.linspace(8.95, 10.55, NC)
    centre = np.zeros((NC, 3)); rad = np.zeros(NC)
    for i, tt in enumerate(tk):
        cam = lens.camera(tt); Rb = cam.basis(); d = np.linalg.norm(cam.pos - CO.K())
        side = np.array([(-1) ** i * (0.18 + 0.12 * g.random()), (g.random() - 0.5) * 0.35])
        centre[i] = cam.pos + d * (side[0] * Rb[0] + side[1] * Rb[1] + 0.05 * Rb[2]); rad[i] = d * (0.035 + 0.03 * g.random())
    off = g.normal(size=(len(ids), 3)); off /= np.linalg.norm(off, axis=1, keepdims=True)
    off *= (rad[k] * g.random(len(ids)) ** 1.8)[:, None]                    # concentrated cores
    col = np.where((g.random(len(ids)) < 0.7)[:, None], np.array([0.55, 0.72, 1.0]), np.array([1.0, 0.78, 0.45]))
    return dict(ids=ids, pos=centre[k] + off, rad=rad[k], tk=tk[k], col=col, br=1.4 + 5.0 * g.random(len(ids)) ** 4)


def clusters(t, fr):
    C = cluster_parts(); ids = C["ids"]
    vis = F.ss(t, C["tk"] - 1.1, C["tk"] - 0.6) * (1 - F.ss(t, C["tk"] + 0.25, C["tk"] + 0.5)) * (1 - F.ss(t, 10.9, 11.3))
    fr.pos[ids] = C["pos"]; fr.prev[ids] = C["pos"]
    fr.scale[ids] = (C["rad"] * 0.0035).astype(np.float32)
    gap = np.linalg.norm(C["pos"] - fr.camera.pos, axis=1); dk = np.linalg.norm(fr.camera.pos - CO.K())
    vis = vis * F.ss(gap, 0.30 * dk, 0.75 * dk)                          # they pass beside the lens, never through it
    fr.emit[ids] = (C["col"] * (C["br"] * vis)[:, None]).astype(np.float32)
    fr.absorb[ids] = 0; fr.weight[ids] = 0.85; fr.roll[ids] = 0


T_CRUNCH, T_POINT, T_CARET = 38.0, 39.2, 39.27


def crunch(t, fr):
    """the return: every glyph of the universe falls back into the caret it came from, a point of light that dims
    to a single bar, which blinks once and goes out.  The next frame is frame 0."""
    c = lambda tt: 1 - F.ss(tt, T_CRUNCH, T_POINT) ** 1.4
    k, kp = c(t), c(t - origin.SHUTTER)
    fr.pos = fr.pos * k; fr.prev = fr.prev * kp
    fr.scale = (fr.scale * max(k, 0.015) ** 0.7).astype(np.float32)
    glow = (1 + 2.5 * F.ss(t, T_CRUNCH + 0.4, T_POINT)) * (1 - F.ss(t, T_POINT - 0.05, T_CARET + 0.02))
    fr.emit = (fr.emit * glow).astype(np.float32); fr.absorb = fr.absorb * (1 - F.ss(t, T_CRUNCH, T_CRUNCH + 0.5))
    car = origin.layout()["caret"]
    on = float(F.ss(t, T_CARET - 0.03, T_CARET)) * (t < 39.62)
    fr.emit[car] = (S.lin(S.CARET) * 3.5 * on + fr.emit[car] * (1 - on)).astype(np.float32)
    fr.pos[car] = 0; fr.prev[car] = 0; fr.scale[car] = 4.6; fr.weight[car] = 0.5; fr.roll[car] = 0
    if fr.u is not None: fr.u[car] = np.nan
    if t > T_CARET: fr.look.haze = 0; fr.look.haze_gas = 0; fr.look.rays = 0


def look(t, lk):
    """the light per chapter: the opener's own until the dive, then each chapter's"""
    for ch in chapters():
        if ch.active(t) and hasattr(ch, "look"):
            lk = ch.look(t, lk)
    return lk
