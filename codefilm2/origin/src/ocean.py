"""ocean.py -- water, written by the code that writes it.

This file's glyphs wait out the birth of the sun as an icy belt far out in the dark.  When the crust has formed, they
fall in as comets, hang over the hot world as vapour, and come down as rain: every drop a character of this file,
every streak a line of it falling.  Where they land below the shore they stay, and the basins fill into seas; on the
sunlit side the sea throws back a glint of the sun.

 22.9  comets: the belt falls inward, in streaks of blue
 24.0  rain: from the vapour, lines of code come down on the cooling crust
 25.0  the flood: the sea rises through the basins, the coast advances, the continents stand out
 27.0  the sea: deep blue, the sun's glint sliding across it as the world turns under the camera
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd

T_IN, T_COMET, T_RAIN, T_FLOOD = 8.0, 22.9, 24.0, 25.0
R = CO.R_PLANET
SHUT = 0.5 / S.FPS
LIGHT = -CO.Q_P / np.linalg.norm(CO.Q_P)


def active(t):
    return T_IN <= t


def sea_level(t):
    """the shore, in units of planet.height: below it is sea"""
    return -1.0 + 1.32 * F.ss(t, T_FLOOD, T_FLOOD + 2.0)


@functools.lru_cache(maxsize=None)
def parts():
    from . import planet
    ids, d, east, south, s = Wd.sphere_layout("ocean.py")
    n = len(ids); g = np.random.default_rng(17); u = g.random((n, 5))
    belt_r = 7000 + 3000 * u[:, 0]; belt_a = 2 * np.pi * u[:, 1]; belt_y = g.normal(size=n) * 300
    shell = 680 + 260 * u[:, 2]
    fall0 = T_RAIN + 1.3 * u[:, 3]
    h = planet.height(d)
    return dict(ids=ids, d=d, east=east, south=south, s=s, u=u, belt_r=belt_r, belt_a=belt_a, belt_y=belt_y,
                shell=shell, fall0=fall0, h=h, n=n)


def local_S(t):
    """positions in S: the belt, the comets falling in, the vapour, the rain, the sea"""
    P = parts(); u = P["u"]
    a = P["belt_a"] + 0.02 * t
    belt = np.stack([P["belt_r"] * np.cos(a), P["belt_y"], P["belt_r"] * np.sin(a)], -1)
    wc = F.sss((t - T_COMET - 0.8 * u[:, 4]) / 0.9)
    # rain: from the vapour shell, straight down onto the glyph's own place on the sea
    tf = np.clip(t - P["fall0"], 0, None)
    r = np.maximum(P["shell"] - 1400.0 * tf ** 1.5, R + 2)
    sea = P["d"] * r[:, None]
    vap = P["d"] * P["shell"][:, None] + F.curl(P["d"] * 1000, t, 300, 0.4, 61, 4) * 30
    near = np.where((t >= P["fall0"])[:, None], sea, vap)
    return belt * (1 - wc)[:, None] + CO.P2S(near) * wc[:, None], wc, tf, r


def dress(t, fr):
    P = parts(); ids = P["ids"]; u = P["u"]
    win = F.sss((t - T_IN - 0.9 * u[:, 2]) / 1.4)
    pos, wc, tf, r = local_S(t); ppos, _, _, _ = local_S(t - SHUT)
    landed = r <= R + 2.5
    sc_sea = P["s"] * R * 1.5 * CO.SIG_P
    scale = 9.0 * (1 - wc) + wc * np.where(landed, sc_sea, 2.6 * CO.SIG_P)
    uu = np.where(landed[:, None], P["east"], np.nan); vv = np.where(landed[:, None], P["south"], np.nan)
    Wd.put(fr, ids, pos, "S", win, scale, uu if t > T_RAIN else None, vv if t > T_RAIN else None, prev_local=ppos)
    # ---- light
    cam = fr.camera
    belt = np.array([0.35, 0.55, 1.0]) * 0.08
    comet = np.array([0.55, 0.78, 1.0]) * (0.4 + 1.6 * (wc * (1 - wc)) * 4)[:, None].T[0][:, None]
    vapour = np.array([0.75, 0.82, 0.95]) * 0.015
    falling = np.array([0.70, 0.85, 1.0]) * 0.45
    # the sea: deep blue, lit by the sun, with a specular glint; hidden where the land stands above the shore
    n = P["d"]; mu = Wd.facing(n, CO.P2G(np.zeros(3)), cam, R * CO.SIG_S * CO.SIG_P)
    view = np.asarray(cam.pos) - CO.P2G(n * R); view /= np.linalg.norm(view, axis=1, keepdims=True)
    Hh = LIGHT[None] + view; Hh /= np.linalg.norm(Hh, axis=1, keepdims=True)
    spec = np.clip((n * Hh).sum(1), 0, 1) ** 220
    sunlit = F.ss(n @ LIGHT, -0.06, 0.3)
    wave = 0.85 + 0.15 * F.noise(n * 1000, t, 40, 1.2, 62, 4)
    shelf = F.ss(P["h"] - sea_level(t), -0.25, 0.0)                         # shallows near the coast run turquoise
    water = np.array([0.006, 0.035, 0.16]) * (1 - shelf)[:, None] + np.array([0.02, 0.14, 0.20]) * shelf[:, None]
    glint = np.clip((n * Hh).sum(1), 0, 1); glint = glint ** 300 * 50.0 + glint ** 40 * 2.0
    sea = (water * (0.05 + 3.8 * sunlit * wave)[:, None] + np.array([1.0, 0.86, 0.66]) * (glint * sunlit)[:, None])
    wet = F.ss(sea_level(t) - P["h"], -0.02, 0.04)
    sea = sea * wet[:, None]
    sea[mu < -0.02] = 0
    col = np.where((t >= P["fall0"])[:, None], np.where(landed[:, None], sea, falling), vapour)
    col = col * wc[:, None] + (belt * (1 - wc)[:, None] + comet * (wc > 0)[:, None] * (1 - wc)[:, None])
    absorb = np.where(landed, 2.5 * wet, 0.0).astype(np.float32)
    Wd.set_light(fr, ids, col.astype(np.float32), win * F.ss(win, 0.5, 1.0), absorb=absorb,
                 weight=np.where(landed, 0.9, 0.6), front=True)
    # rain and comets lie along their fall
    if t > T_COMET:
        tan = pos - ppos; nr = np.linalg.norm(tan, axis=1, keepdims=True)
        tg = np.where(nr > 1e-9, tan / np.maximum(nr, 1e-12), np.array([0, 1.0, 0]))
        moving = (~landed) & (wc > 0.05)
        Wd.lay_roll(fr, ids[moving], CO.S2G(tg[moving]) - CO.S2G(np.zeros(3)), 1.0)
