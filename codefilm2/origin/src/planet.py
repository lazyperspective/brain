"""planet.py -- a world, made of the code that makes it.

Every glyph of this file is rock.  It leaves the galaxy with the sun's, and becomes the dusty disc around the
protostar; after ignition the disc breaks into rocks, and the rocks fall together into one world.  Up close, the rows
on its crust are the lines of this file, set on lines of latitude like the sun's.

  8.0  the disc: a dark ring of dust around the newborn star (seen edge-on, it cuts the protostar's glow)
 14.0  the rocks: the disc condenses into a few dozen boulders of code, each a ball of consecutive lines
 18.6  accretion: the boulders spiral in and strike; each one splashes onto its own patch of the world, white-hot
 21.3  a molten world: the whole surface is lava, boiling in convection cells
 22.4  the giant impact (moon.py): a flash where the impactor strikes the limb
 22.8  the crust: it cools to dark basalt, the cracks between its plates glowing orange, then dimming under the rain
 24.0  the land: lit by the sun from the left, a night side to the right; ocean.py floods its basins, sky.py wraps it

Coordinates are the planet's frame P (cosmos.py): the world is at the origin with a radius of 600, the sun far off
toward -x.  The disc lives in the star system's frame S.
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd

T_IN, T_ROCKS, T_FIRST, T_MOLTEN, T_IMPACT, T_CRUST = 8.0, 13.8, 18.6, 21.3, 22.35, 22.8
R = CO.R_PLANET
NROCK = 48
SHUT = 0.5 / S.FPS
LIGHT = -CO.Q_P / np.linalg.norm(CO.Q_P)                  # the direction to the sun, from the planet


def active(t):
    return T_IN <= t


def height(d):
    """the land: continents and basins, -1 .. 1 over unit directions"""
    p = d * 1000.0
    return F.noise(p, 0, 700.0, 0, 41, 7) * 0.8 + F.noise(p, 0, 260.0, 0, 42, 6) * 0.3


@functools.lru_cache(maxsize=None)
def parts():
    ids, d, east, south, s = Wd.sphere_layout("planet.py")
    n = len(ids); g = np.random.default_rng(8); u = g.random((n, 4))
    # rocks: each a patch of the world-to-be (the glyphs nearest one of NROCK directions)
    rd = g.normal(size=(NROCK, 3)); rd /= np.linalg.norm(rd, axis=1, keepdims=True)
    rock = np.argmax(d @ rd.T, axis=1)
    tm = np.sort(T_FIRST - 0.9 + (T_MOLTEN - T_FIRST + 0.9) * g.random(NROCK) ** 0.8)
    tm = tm[g.permutation(NROCK)]
    r0 = 820 + 800 * g.random(NROCK); om = (0.25 + 0.35 * g.random(NROCK)) * np.where(g.random(NROCK) < 0.8, 1, -1)
    size = np.bincount(rock, minlength=NROCK)
    rho = 40.0 * np.sqrt(size / 60.0)                                         # each boulder's radius
    off = g.normal(size=(n, 3)); off /= np.linalg.norm(off, axis=1, keepdims=True)
    off *= ((0.92 + 0.08 * u[:, 0]) * rho[rock])[:, None]                    # a boulder is a shell of code
    # the disc around the protostar (S frame), as a ring with a little thickness, each glyph on its own orbit
    dr = 1100 + 3600 * u[:, 1] ** 0.8; dth = TAU * u[:, 2]; dy = g.normal(size=n) * (8 + 0.02 * dr)
    h = height(d); cell_seed = 43
    return dict(ids=ids, d=d, east=east, south=south, s=s, u=u, rd=rd, rock=rock, tm=tm, r0=r0, om=om, off=off,
                dr=dr, dth=dth, dy=dy, h=h, n=n)


TAU = 2 * np.pi


def merged(t):
    """how far each glyph's boulder has struck (0 in orbit, 1 on the world)"""
    P = parts(); return F.sss((t - P["tm"][P["rock"]]) / 0.6)


def world_radius(t):
    """the growing world: its radius follows the mass that has landed"""
    f = float(np.mean(merged(t)))                                         # (smoothly: each strike settles in)
    return R * max(f, 0.08) ** (1 / 3)


def local(t):
    """every glyph's place in P (and, for the disc, the weight of the disc)"""
    P = parts(); k = P["rock"]; tm = P["tm"][k]
    # boulders: an orbit about the world's axis that spirals down onto the boulder's own patch
    ang = P["om"][k] * (tm - t)
    c, s = np.cos(ang), np.sin(ang); dk = P["rd"][k]
    dkr = np.stack([c * dk[:, 0] - s * dk[:, 2], dk[:, 1], s * dk[:, 0] + c * dk[:, 2]], -1)
    Rw = world_radius(t)
    rr = Rw + (P["r0"][k] - Rw) * F.ss(tm - t, 0.0, 1.6) ** 1.3
    o = boulder_offsets(t)
    boulder = dkr * (rr + 20)[:, None] + o
    surf = P["d"] * Rw
    w = merged(t)
    return boulder * (1 - w)[:, None] + surf * w[:, None]


def boulder_offsets(t):
    """each glyph's place on its boulder's shell, the boulder tumbling"""
    P = parts(); spin = 0.8 * t + P["rock"]
    o = P["off"]; cs, sn = np.cos(spin), np.sin(spin)
    return np.stack([cs * o[:, 0] - sn * o[:, 2], o[:, 1], sn * o[:, 0] + cs * o[:, 2]], -1)


def disc_S(t):
    """the disc in the star system's frame, turning (inner parts faster)"""
    P = parts(); om = 0.10 * (2500.0 / P["dr"]) ** 1.5
    a = P["dth"] + om * (t - T_IN)
    return np.stack([P["dr"] * np.cos(a), P["dy"], P["dr"] * np.sin(a)], -1)


def dress(t, fr):
    P = parts(); ids = P["ids"]; n = P["n"]; u = P["u"]
    win = F.sss((t - T_IN - 0.9 * u[:, 3]) / 1.4)
    wrock = F.sss((t - T_ROCKS - 1.6 * u[:, 2]) / 1.2)                        # the disc condenses into boulders
    # positions: disc (S) and world (P) blended in S, then to G
    dS = disc_S(t); dSp = disc_S(t - SHUT)
    if t < T_ROCKS:
        pos, ppos = dS, dSp
    else:
        wS = CO.P2S(local(t)); wSp = CO.P2S(local(t - SHUT))
        pos = dS * (1 - wrock)[:, None] + wS * wrock[:, None]; ppos = dSp * (1 - wrock)[:, None] + wSp * wrock[:, None]
    m = merged(t)
    sc_disc, sc_rock = 7.0, 4.2 * CO.SIG_P / 1.0
    Rw = world_radius(t)
    sc_world = P["s"] * Rw * 1.45 * CO.SIG_P
    scale = sc_disc * (1 - wrock) + (sc_rock * (1 - m) + sc_world * m) * wrock
    on_surf = m > 0.9
    uu = np.where(on_surf[:, None], P["east"], np.nan); vv = np.where(on_surf[:, None], P["south"], np.nan)
    Wd.put(fr, ids, pos, "S", win, scale, uu if t > T_FIRST else None, vv if t > T_FIRST else None, prev_local=ppos)
    # ---- light
    cam = fr.camera
    lam = np.clip(P["d"] @ LIGHT, 0, 1)
    disc_col = np.array([0.55, 0.28, 0.12]) * 0.10
    nb = boulder_offsets(t); nb /= np.linalg.norm(nb, axis=1, keepdims=True)
    toward = np.asarray(cam.pos) - fr.pos[ids]; toward /= np.maximum(np.linalg.norm(toward, axis=1, keepdims=True), 1e-12)
    rock_col = np.array([0.42, 0.36, 0.32]) * (0.6 * np.clip(nb @ LIGHT, 0, 1) ** 1.2)[:, None] * ((nb * toward).sum(1) > 0)[:, None]
    # molten: each patch white-hot as it lands, then the whole world glows and boils; then the crust
    since = np.maximum(t - P["tm"][P["rock"]], 0)
    T = np.clip(np.exp(-since / 0.9) * F.ss(since, 0.0, 0.3) * 0.8 + 0.55 * F.ss(t, T_FIRST + 0.8, T_MOLTEN) * (1 - F.ss(t, T_CRUST, T_CRUST + 1.4)), 0, 1)
    g = Wd.cell_noise(P["d"] * 1000.0, t, 160.0, 44)
    lava = F.ramp(T * (0.75 + 0.25 * g), [0.0, 0.3, 0.6, 0.85, 1.0], [np.array([0.25, 0.02, 0.0]), np.array([0.9, 0.12, 0.01]),
                  np.array([1.0, 0.38, 0.04]), np.array([1.0, 0.7, 0.25]), np.array([1.0, 0.95, 0.85])])
    lava = lava * (0.6 + 4.0 * T ** 2)[:, None]
    # crust: basalt lit by the sun; cracks along the plates' edges keep glowing
    crack = 1 - F.ss(np.abs(Wd.cell_noise(P["d"] * 1000.0, 0, 60.0, 45)), 0.0, 0.18)   # a fine network of plate edges
    heat = F.ss(t, T_CRUST - 0.4, T_CRUST + 0.6) * (1 - F.ss(t, 24.6, 26.0))
    h = P["h"]
    hue = F.noise(P["d"] * 1000.0, 0, 330.0, 0, 46, 5)                     # deserts and forests
    land = F.ramp(h, [-1.0, 0.3, 0.45, 0.65, 0.85, 1.0], [np.array([0.20, 0.20, 0.22]), np.array([0.13, 0.17, 0.08]),
                  np.array([0.24, 0.24, 0.12]), np.array([0.40, 0.31, 0.18]), np.array([0.33, 0.30, 0.28]), np.array([0.75, 0.74, 0.72])])
    land = land * (1 + 0.5 * np.clip(hue, 0, 1)[:, None] * np.array([0.8, 0.35, -0.1]))   # ochre deserts, muted greens
    young = F.ss(t, 24.5, 26.5)                                           # rain weathers basalt into land
    base = np.array([0.16, 0.15, 0.15]) * (1 - young) + land * young
    sunlit = F.ss(P["d"] @ LIGHT, -0.08, 0.35)
    dusk = np.exp(-((P["d"] @ LIGHT - 0.05) / 0.12) ** 2)                  # the terminator: a warm band
    crust = base * (0.01 + 0.9 * sunlit ** 1.3)[:, None] * (1 + dusk[:, None] * np.array([0.5, 0.1, -0.3])) + np.array([1.0, 0.30, 0.04]) * (2.2 * crack * heat)[:, None]
    wc = F.ss(t, T_CRUST, T_CRUST + 1.4)
    world = lava * (1 - wc) + crust * wc
    if t > 24.8:                                                          # under the sea the land goes dark
        from . import ocean
        wet = F.ss(ocean.sea_level(t) - h, -0.02, 0.04); world = world * (1 - 0.92 * wet)[:, None]
    # the giant impact: a flash spreading from the impact point
    from . import moon
    fl = moon.impact_glow(P["d"], t)
    world = world + F.ramp(np.minimum(fl / 20.0, 1), [0, 0.3, 1], [np.array([1.0, 0.3, 0.05]), np.array([1.0, 0.7, 0.3]), np.array([1.0, 0.97, 0.92])]) * fl[:, None]
    col = disc_col * (1 - wrock)[:, None] + (rock_col * (1 - m)[:, None] + world * m[:, None]) * wrock[:, None]
    # the far side of the world is hidden (it is a solid: the near side occludes it)
    if t > T_FIRST:
        mu = Wd.facing(P["d"], CO.P2G(np.zeros(3)), cam, Rw * CO.SIG_S * CO.SIG_P)
        hide = (m > 0.5) & (mu < -0.02)
        col[hide] = 0
    absorb = np.where(wrock > 0.5, 2.5, 0.9) * (1 - 0.0 * m)
    Wd.set_light(fr, ids, col.astype(np.float32), win * F.ss(win, 0.5, 1.0), absorb=absorb.astype(np.float32),
                 weight=np.where(m > 0.5, 1.0, 0.7), front=True)


def look(t, lk):
    """the young system: deep black, the sun a hard light from the left"""
    if t < 16.8: return lk
    from .engine.state import Look
    lights = [(CO.S2G(np.zeros(3)), 1.0)]
    sys = Look(exposure=1.0, haze=0.0, haze_gas=0.05, haze_color=np.array([1.0, 0.85, 0.7]), rays=0.0, ray_decay=0.985,
               ray_threshold=4.0, lights=lights, irradiance=0.0, dust=1.0, glare=0.05, streak=0.14, streak_threshold=8.0,
               halation=0.16, halation_threshold=1.2, ca=1.6, grain=0.03, vignette=0.32, saturation=1.08, warm=0.4, max_em=240, dust_body=0.4)
    w = float(F.ss(t, 16.8, 18.0))
    return lk.lerp(sys, w) if w < 1 else sys
