"""city.py -- the night side lights up, one character at a time.

The cities are this file, typeset onto the continents of the dark hemisphere the way SOURCE typeset its whale: the
page is laid over the night side row by row, and wherever a row crosses land a glyph is set, so the coastlines are
drawn by where the code begins and ends.  It lights the way code is written: a cursor runs along every stretch of
coast-to-coast text, each glyph flaring as it is typed, sodium gold with a trace of the editor's syntax colours.  The
writing starts on one coast and spreads across the world; bright knots of it are the great cities.

 30.9  the first lines, on three coasts
 30.9-33.2  the rest, in a wave; at 33.4 the camera comes down close enough to read them
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd, lens

T_IN, T_WAKE = 8.0, 30.9
R = CO.R_PLANET
SHUT = 0.5 / S.FPS
LIGHT = -CO.Q_P / np.linalg.norm(CO.Q_P)
SC = 0.70                                         # glyph scale on the ground (P units): legible from low orbit


def active(t):
    return T_IN <= t


@functools.lru_cache(maxsize=None)
def night_continent():
    """the centre of the largest land on the night side: the direction, within 40 degrees of midnight, whose 35-degree
    cap holds the most land"""
    from . import planet, ocean
    g = np.random.default_rng(29); s = g.normal(size=(20000, 3)); s /= np.linalg.norm(s, axis=1, keepdims=True)
    land = planet.height(s) > ocean.sea_level(40.0) + 0.04
    c = g.normal(size=(600, 3)); c /= np.linalg.norm(c, axis=1, keepdims=True); c = c[c @ -LIGHT > np.cos(np.radians(40))]
    score = ((c @ s[land].T) > np.cos(np.radians(35))).sum(1)
    return c[np.argmax(score)]


@functools.lru_cache(maxsize=None)
def parts():
    """typeset the file over the night hemisphere (a gnomonic page centred on the point opposite the sun), keeping
    only the cells that fall on land"""
    from . import planet, ocean
    m = Wd.mat(); ids = CO.ids_of("city.py")
    a = night_continent(); e2 = np.array([0, 1.0, 0]) - a * a[1]; e2 /= np.linalg.norm(e2); e1 = np.cross(e2, a)
    cw, lh = Wd.ADV * SC, Wd.LH * SC
    ys = np.arange(-2.2 * R, 2.2 * R, lh); xs = np.arange(-2.2 * R, 2.2 * R, cw)
    X, Y = np.meshgrid(xs, ys)                                               # rows of cells, top to bottom
    q = a[None] * R + e1[None] * X.ravel()[:, None] + e2[None] * Y.ravel()[:, None]
    d = q / np.linalg.norm(q, axis=1, keepdims=True)
    land = (planet.height(d) > ocean.sea_level(40.0) + 0.04) & (np.hypot(X.ravel(), Y.ravel()) < 2.1 * R)
    cells = np.nonzero(land)[0]
    if len(cells) > len(ids): cells = cells[np.linspace(0, len(cells) - 1, len(ids)).astype(int)]   # spread over all the land
    used = ids[:len(cells)]; d = d[cells]
    east = e1 - d * (d @ e1)[:, None]; east /= np.linalg.norm(east, axis=1, keepdims=True)
    south = np.cross(d, east); south *= np.where((south @ e2) >= 0, 1, -1)[:, None]; east = np.cross(d, south)
    # typing: each run of consecutive land cells in a row is one stretch of text, typed left to right; the stretches
    # start in a wave that spreads from the first coast
    row = cells // len(xs); col = cells % len(xs)
    start = np.r_[True, (np.diff(row) != 0) | (np.diff(col) != 1)]
    run = np.cumsum(start) - 1; k_in = np.arange(len(cells)) - np.nonzero(start)[0][run]
    seeds = d[[np.argmin(d @ e1 + 0.4 * (d @ e2)), np.argmax(d @ e1 - 0.3 * (d @ e2)), np.argmax(d @ e2)]]
    dist = np.arccos(np.clip(d @ seeds.T, -1, 1)).min(1) + 0.25 * F.noise(d * 1000.0, 0, 120.0, 0, 84, 5)
    dist = np.clip(dist - dist.min(), 0, None); dist /= dist.max()                # three coasts start writing, raggedly
    t_on = T_WAKE + 2.2 * dist ** 0.9 + 0.004 * k_in
    town = F.noise(d * 1000.0, 0, 260.0, 0, 81, 6) + 0.45 * F.noise(d * 1000.0, 0, 90.0, 0, 82, 5)
    bright = 0.45 + 3.8 * F.ss(town, -0.05, 0.9) ** 2                         # big cities, small towns, all of it lit   # towns, roads, dark between
    rest = ids[len(cells):]
    return dict(ids=used, pos=d * (R + 1.5), east=east, south=south, t_on=t_on, bright=bright, rest=rest,
                syn=S.lin(m.syntax[used]))


def dress(t, fr):
    P = parts(); ids = P["ids"]; n = len(ids)
    g = np.random.default_rng(3).random(n)
    win = F.sss((t - T_IN - 0.9 * g) / 1.4)
    wl = F.sss((t - 28.5 - 1.5 * g) / 1.2)                                  # from the belt to the ground
    k = 2 * np.pi * g
    belt = np.stack([9500 * np.cos(k + 0.02 * t), -200 + 0 * k, 9500 * np.sin(k + 0.02 * t)], -1)
    pos = belt * (1 - wl)[:, None] + CO.P2S(P["pos"]) * wl[:, None]
    beltp = np.stack([9500 * np.cos(k + 0.02 * (t - SHUT)), -200 + 0 * k, 9500 * np.sin(k + 0.02 * (t - SHUT))], -1)
    ppos = beltp * (1 - wl)[:, None] + CO.P2S(P["pos"]) * wl[:, None]
    scale = 9.0 * (1 - wl) + SC * CO.SIG_P * wl
    Wd.put(fr, ids, pos, "S", win, scale, P["east"] if t > 28.5 else None, P["south"] if t > 28.5 else None, prev_local=ppos)
    on = F.ss(t, P["t_on"], P["t_on"] + 0.05)
    d = P["pos"] / np.linalg.norm(P["pos"], axis=1, keepdims=True)
    night = 1 - F.ss(d @ LIGHT, -0.12, 0.02)
    mu = Wd.facing(d, CO.P2G(np.zeros(3)), fr.camera, R * CO.SIG_S * CO.SIG_P)
    flick = 0.9 + 0.1 * np.sin(37 * t + 50 * g)
    col = (np.array([1.0, 0.52, 0.14]) * 0.85 + P["syn"] * 0.15) * (P["bright"] * on * night * flick)[:, None]
    col += np.array([1.0, 0.80, 0.5]) * (1.4 * F.pulse(t, P["t_on"], 0.005, 0.05) * night * (P["bright"] > 0.05))[:, None]   # the keystroke
    col[mu < 0.0] = 0
    col = col * wl[:, None]
    Wd.set_light(fr, ids, col.astype(np.float32), win * F.ss(win, 0.5, 1.0), absorb=0.0, weight=0.75, front=True)
    if len(P["rest"]):
        fr.emit[P["rest"]] = 0; fr.absorb[P["rest"]] = 0
