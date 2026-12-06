"""cabin.py -- a small log cabin on a headland, one window lit.

The walls are courses of logs and every log is a line of code from this file, set along the wall; the roof is two
planes of code under a skin of snow; the window is a few glyphs burning amber, bright enough to flare the lens, to
throw a long broken streak across the water and to glow in the mist around it (it is a light in light.py too).
"""
import functools
import numpy as np
from ..engine import noise as N, style as S, material
from ..engine.raster import Glyphs
from . import terrain

X, Z = terrain.CABIN
YAW = np.radians(150.0)                               # the front faces south-south-east, toward the camera's path
FRONT = np.array([np.sin(YAW), 0.0, np.cos(YAW)])     # outward normal of the front wall
ALONG = np.array([np.cos(YAW), 0.0, -np.sin(YAW)])    # along the front wall, left to right seen from outside
WIDTH, DEPTH, WALL, RIDGE = 10.0, 7.0, 3.6, 7.4
EM = 0.42
GROUND = float(terrain.height(X, Z))
CENTRE = np.array([X, GROUND, Z])
WINDOW = CENTRE + FRONT * (DEPTH / 2 + 0.12) + ALONG * 1.6 + np.array([0, 1.55, 0])


def _plane(origin, u, v, nu, nv, em):
    """a grid of glyph centres on a plane: nu along u, nv down v (spacing one advance, one line)"""
    i, j = np.meshgrid(np.arange(nu), np.arange(nv))
    return origin[None] + (i.ravel() * 0.6 * em)[:, None] * u[None] + (j.ravel() * S.LINE * em)[:, None] * v[None]


@functools.lru_cache(maxsize=1)
def build():
    P, U, V, Nn, kind = [], [], [], [], []
    down = np.array([0.0, -1.0, 0.0])
    half_w, half_d = WIDTH / 2, DEPTH / 2
    for normal, along, w in ((FRONT, ALONG, WIDTH), (-FRONT, -ALONG, WIDTH), (ALONG, -FRONT, DEPTH), (-ALONG, FRONT, DEPTH)):
        hw = (half_d if w == WIDTH else half_w)
        origin = CENTRE + normal * hw - along * (w / 2) + np.array([0, WALL, 0])
        nu, nv = int(w / (0.6 * EM)), int(WALL / (S.LINE * EM)) + 1
        p = _plane(origin, along, down, nu, nv, EM)
        P.append(p); U.append(np.broadcast_to(along, p.shape)); V.append(np.broadcast_to(down, p.shape))
        Nn.append(np.broadcast_to(normal, p.shape)); kind.append(np.zeros(len(p), int))
        if w == DEPTH:                                         # the gables: rows shortening to the ridge
            for r in range(1, int((RIDGE - WALL) / (S.LINE * EM)) + 1):
                y = WALL + r * S.LINE * EM; frac = 1 - (y - WALL) / (RIDGE - WALL)
                n = int(w * frac / (0.6 * EM))
                if n <= 0: continue
                o = CENTRE + normal * hw - along * (w * frac / 2) + np.array([0, y, 0])
                p = o[None] + (np.arange(n) * 0.6 * EM)[:, None] * along[None]
                P.append(p); U.append(np.broadcast_to(along, p.shape)); V.append(np.broadcast_to(down, p.shape))
                Nn.append(np.broadcast_to(normal, p.shape)); kind.append(np.zeros(len(p), int))
    # the roof: two slopes from the ridge to the eaves, overhanging, snow-covered
    slope = np.array([0, -(RIDGE - WALL), half_d + 0.6]); slen = np.linalg.norm(slope)
    for sgn in (1, -1):
        dirn = FRONT * sgn * (half_d + 0.6) / slen + np.array([0, -(RIDGE - WALL) / slen, 0])
        ridge = CENTRE + np.array([0, RIDGE + 0.15, 0]) - ALONG * (WIDTH / 2 + 0.5)
        nu, nv = int((WIDTH + 1.0) / (0.6 * EM)), int(slen / (S.LINE * EM)) + 1
        p = _plane(ridge, ALONG, dirn, nu, nv, EM)
        nrm = np.cross(dirn, ALONG); nrm = nrm if nrm[1] > 0 else -nrm
        P.append(p); U.append(np.broadcast_to(ALONG, p.shape)); V.append(np.broadcast_to(dirn, p.shape))
        Nn.append(np.broadcast_to(nrm, p.shape)); kind.append(np.ones(len(p), int))
    # the window: two panes of light in the front wall
    o = WINDOW - ALONG * 0.55 + np.array([0, 0.45, 0]) + FRONT * 0.05
    p = _plane(o, ALONG, down, 5, 2, EM * 0.9)
    P.append(p); U.append(np.broadcast_to(ALONG, p.shape)); V.append(np.broadcast_to(down, p.shape))
    Nn.append(np.broadcast_to(FRONT, p.shape)); kind.append(np.full(len(p), 2))
    P, U, V, Nn, kind = map(np.concatenate, (P, U, V, Nn, kind))
    # the window panes replace the logs behind them
    rel = P - WINDOW
    behind = (kind == 0) & (np.abs(rel @ ALONG) < 0.75) & (np.abs(rel[:, 1]) < 0.62) & (np.abs(rel @ FRONT) < 0.3)
    keep = ~behind
    return P[keep], U[keep], V[keep], Nn[keep], kind[keep]


def glyphs(t, atl, lights, lamp_phi):
    from ..engine import light
    P, U, V, Nn, kind = build()
    ch, _ = material.stream("world/cabin.py", atl)
    n = len(P)
    hor = np.full((n, 16), -1.0, np.float32)
    E = light.irradiance(P, Nn, hor, lights[0], lights[1], WINDOW + FRONT * 2.0, lamp_phi * 0.0, FRONT)
    snow = N.ss(N.vnoise2(P[:, 0] * 2.1, P[:, 2] * 2.1, 71), -0.35, 0.1)
    alb = np.where(kind[:, None] == 1, S.SNOW[None] * (0.55 + 0.35 * snow[:, None]) + S.TIMBER[None] * 0.1 * (1 - snow[:, None]),
                   S.TIMBER[None] * 0.22)
    El = E.mean(1, keepdims=True)                                   # as on the land: white snow, tinted, cool fill
    rad = alb * ((El + 0.6 * (E - El)) + 0.45 * El.mean() * S.SKYFILL[None] + 0.004) / np.pi
    flick = 1 + 0.04 * N.vnoise2(np.arange(n) * 0.0, np.full(n, t * 6.0), 72)
    rad = np.where(kind[:, None] == 2, S.WINDOW[None] * 38.0 * flick[:, None], rad * 3.0)
    wgt = np.where(kind == 2, 0.95, np.where(kind == 1, 0.55, 0.25))
    return Glyphs(P, np.where(kind == 2, EM * 0.9, EM), rad.astype(np.float32), np.ones(n, np.float32), wgt,
                  ch[np.arange(n) % len(ch)], mode=2, u=U, v=V)
