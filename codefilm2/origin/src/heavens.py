"""heavens.py -- the sky behind everything: distant galaxies, the colours of the stars, the walls of the local bubble,
and the zodiacal light.  None of it is painted: it is all glyphs, and the soft glow between them is their own light
spread wide by the renderer (lux.py's unresolved starlight), the way the Milky Way's glow is starlight too faint to see
one star at a time.

  DISTANT GALAXIES   a third of the cosmos (the bang's fastest glyphs, frozen far out) gathered into forty small
                     galaxies: spirals and ellipticals, blue-white, gold and rose, scattered across the deep sky
  STAR COLOURS       from inside the galaxy its stars are not all alike: blue-white young stars, gold suns, red giants
  THE LOCAL BUBBLE   the galaxy's gas that the dive pushed aside piles up in a shell around the star system; lit by the
                     young stars inside, its walls glow in wisps of violet, teal and rose behind the sun and the planet
  ZODIACAL LIGHT     this file's own glyphs: a thin, faint, warm lane of dust in the plane of the young system, glowing
                     where it is lit by the sun

Everything here fades in over a second and more and never moves a visible glyph abruptly.
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO

N_GAL = 40
ZODI = (10.2, 11.8, 35.4, 36.2)                    # zodiacal light: fade in from, fully in, fade out from, gone by


def far_galaxies(cdir, cdist, members, g):
    """move `members` of the cosmos into N_GAL small galaxies; returns new cdir, cdist and per-glyph (hue, glow)"""
    n = members.sum(); idx = np.nonzero(members)[0]
    centre = g.normal(size=(N_GAL, 3)); centre /= np.linalg.norm(centre, axis=1, keepdims=True)
    dist = 30000 + 30000 * g.random(N_GAL); size = 500 + 1300 * g.random(N_GAL)
    spiral = g.random(N_GAL) < 0.6
    k = g.integers(0, N_GAL, n)
    nrm = g.normal(size=(N_GAL, 3)); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    e1 = np.cross(nrm, [0.3, 1.0, 0.1]); e1 /= np.linalg.norm(e1, axis=1, keepdims=True); e2 = np.cross(nrm, e1)
    r = size[k] * g.exponential(0.35, n).clip(0, 1.2)
    arm = np.where(spiral[k], np.pi * (g.random(n) < 0.5) + 2.2 * np.log(1 + r / size[k] * 6) + g.normal(0, 0.35, n), 2 * np.pi * g.random(n))
    flat = np.where(spiral[k], 0.08, 0.6)
    local = (e1[k] * (r * np.cos(arm))[:, None] + e2[k] * (r * np.sin(arm))[:, None]
             + nrm[k] * (g.normal(size=n) * r * flat)[:, None])
    p = centre[k] * dist[k][:, None] + local
    d = np.linalg.norm(p, axis=1)
    cdir = cdir.copy(); cdist = cdist.copy(); cdir[idx] = p / d[:, None]; cdist[idx] = d
    hue = np.where(spiral[k], g.choice([0, 1, 2], n, p=[0.55, 0.3, 0.15]), 1)       # 0 blue-white, 1 gold, 2 rose
    core = np.exp(-r / (0.15 * size[k]))
    return cdir, cdist, idx, hue, core


GAL_COL = np.array([[0.55, 0.72, 1.0], [1.0, 0.78, 0.45], [1.0, 0.45, 0.62]], np.float32)
STAR_COL = np.array([[0.62, 0.78, 1.0], [1.0, 0.86, 0.62], [1.0, 0.42, 0.20]], np.float32)   # blue-white, gold, red giant


@functools.lru_cache(maxsize=None)
def parts():
    from . import origin
    m = origin.mat(); L = origin.layout(); g = np.random.default_rng(57)
    gal = ~np.isin(np.arange(m.n), CO.world_ids())
    kind = g.choice([0, 1, 2], m.n, p=[0.55, 0.30, 0.15])
    ids = CO.ids_of("heavens.py"); u = g.random((len(ids), 3))
    zr = 900 + 9000 * u[:, 0] ** 0.8; za = 2 * np.pi * u[:, 1]; zy = g.normal(size=len(ids)) * (10 + 0.012 * zr)
    zodi = np.stack([zr * np.cos(za), zy, zr * np.sin(za)], -1)
    hue = F.noise(np.stack([np.cos(za), zy / 300, np.sin(za)], -1) * 1000, 0, 700, 0, 58, 5)
    return dict(gal=gal, kind=kind, zids=ids, zodi=zodi, zu=u, zhue=hue)


def dress(t, fr, sc, pushed):
    """the sky's light on top of the scene: star colours, bubble walls, zodiacal light, and what feeds the sky glow"""
    from . import origin
    P = parts()
    L = origin.layout(); cz = L["P"]["cosmos"]
    if fr.sky is None: fr.sky = np.zeros(len(fr.pos), np.float32)
    fr.sky[cz] = 1.0
    inside = float(F.ss(-np.log(sc), 0.3, 2.5))                           # how far inside the galaxy we are
    if inside > 0:
        gal = P["gal"]; c = STAR_COL[P["kind"]]
        lum = fr.emit[gal].max(1, keepdims=True)
        fr.emit[gal] = (fr.emit[gal] * (1 - 0.7 * inside) + c[gal] * lum * 0.7 * inside).astype(np.float32)
        fr.sky[gal] = np.maximum(fr.sky[gal], inside)
    # the bubble's walls: the glyphs the dive pushed aside, glowing in wisps
    if pushed is not None and pushed.any():
        w = pushed.astype(np.float32); d = fr.pos[pushed] - CO.K(); d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        wisp = F.ss(F.noise(d * 1000.0, t, 260.0, 0.05, 59, 6), -0.05, 0.6) ** 1.5
        hue = F.noise(d * 1000.0, 0, 600.0, 0, 60, 4)
        col = F.ramp(hue, [-0.8, -0.2, 0.3, 0.8], [np.array([0.35, 0.25, 1.0]), np.array([0.15, 0.75, 0.80]),
                     np.array([1.0, 0.30, 0.55]), np.array([1.0, 0.65, 0.35])])
        k = F.ss(np.linalg.norm(fr.pos[pushed] - fr.camera.pos, axis=1) / sc, 5000, 18000)[:, None]   # none at the lens
        k = k * (1 - F.sss((t - 35.9) / 0.7))                             # on the way home they go back to being stars
        fr.emit[pushed] = (fr.emit[pushed] * 0.6 + col * (1.6 * wisp * sc ** -0.4)[:, None] * k * inside).astype(np.float32)
        fr.sky[pushed] = 8.0 * wisp * sc ** -0.35 * k[:, 0]                         # (seen from deep inside, the walls are far
                                                                          # and their glyphs tiny: their glow carries them)
    # zodiacal light: this file, a faint warm lane in the young system's plane
    a, b, c_, d_ = ZODI
    if a < t < d_:
        z = P["zids"]; vis = float(F.sss((t - a) / (b - a)) * (1 - F.sss((t - c_) / (d_ - c_))))
        swap = float(F.sss((t - (a - 1.2)) / 1.0) * (1 - F.sss((t - d_) / 1.0)))   # out of the galaxy, unseen
        p = CO.S2G(P["zodi"])
        fr.pos[z] = p; fr.prev[z] = p
        r = np.linalg.norm(P["zodi"], axis=1)
        glow = (1800.0 / (r + 600)) ** 1.5 * (0.6 + 0.4 * P["zu"][:, 2])
        col = F.ramp(P["zhue"], [-0.6, 0.0, 0.6], [np.array([1.0, 0.70, 0.45]), np.array([1.0, 0.85, 0.65]), np.array([0.9, 0.75, 0.85])])
        clear = F.ss(np.linalg.norm(P["zodi"] - CO.Q_P, axis=1), 700, 1800)     # the planet's lane is swept clear
        near = F.ss(np.linalg.norm(p - fr.camera.pos, axis=1) / sc, 2500, 7000)    # and nothing hangs at the lens
        fr.emit[z] = (col * (0.9 * glow * vis * clear * near)[:, None]).astype(np.float32)
        fr.scale[z] = np.float32(2.5 * CO.SIG_S); fr.absorb[z] = 0; fr.roll[z] = 0
        fr.sky[z] = 2.5 * vis * clear
    elif d_ <= t < d_ + 1.0 or a - 1.2 < t <= a:
        fr.emit[P["zids"]] = 0                                             # in transit, unseen


def sky_look(t):
    """(strength, tint) of the sky glow per stretch of the film: never flat black"""
    keys = [(0.0, 0.0, (1, 1, 1)), (5.0, 0.6, (0.8, 0.85, 1.0)), (8.0, 1.5, (0.85, 0.80, 1.0)), (10.5, 4.0, (0.75, 0.55, 1.0)),
            (14.0, 3.0, (0.9, 0.6, 0.7)), (17.0, 9.0, (0.45, 0.85, 0.95)), (21.0, 14.0, (0.55, 0.6, 1.0)),
            (25.0, 12.0, (1.0, 0.7, 0.45)), (29.0, 14.0, (0.55, 0.45, 1.0)), (33.0, 10.0, (0.4, 0.55, 1.0)),
            (36.5, 4.0, (0.8, 0.6, 1.0)), (38.6, 0.6, (1, 1, 1)), (39.2, 0.0, (1, 1, 1)), (40.0, 0.0, (1, 1, 1))]
    ts = np.array([k[0] for k in keys]); v = np.array([k[1] for k in keys]); c = np.array([k[2] for k in keys])
    i = int(np.clip(np.searchsorted(ts, t, side="right") - 1, 0, len(ts) - 2)); u = float(F.sss((t - ts[i]) / (ts[i + 1] - ts[i])))
    return v[i] * (1 - u) + v[i + 1] * u, c[i] * (1 - u) + c[i + 1] * u
