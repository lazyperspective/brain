"""sun.py -- a star is born, and this file is the star.

Every glyph of this file, in every reading of it, is the matter of one sun.  Up close, what you are reading on its
surface is this: the rows of the photosphere are the lines of this file, set on lines of latitude, and the loops of
fire above the limb are its last lines, flowing along their magnetic arcs.

  8.0  INFALL     the glyphs leave the galaxy and condense in the knot: a cloud of glowing pink hydrogen
 11.0  COLLAPSE   the cloud falls in and spins up.  The inside becomes a protostar, a red ball of code with a dusty
                  disc around it (planet.py), and the outer glyphs are thrown out along the poles as two jets
 13.55 IGNITION   the core reaches fusion: a blinding flash, a shock that clears the cloud, a star
 13.7  THE SUN    a photosphere of code that boils with granulation, two dark spots, and loops of plasma arcing
                  between them, the code flowing along each loop
 15.6  THE FLARE  the largest loop brightens white, snaps, and throws its plasma out into space

Coordinates are the star system's frame S (cosmos.py): the sun sits at the origin with a radius of 420.
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd

T_IN, T_COLLAPSE, T_IGNITE, T_FLARE = 8.0, 11.0, 13.55, 15.6
R_SUN, R_PROTO, R_CLOUD = CO.R_SUN, 150.0, 1900.0
SPHERE_FRACTION = 0.74                                  # the photosphere; the rest are jets, then loops
TAU = 2 * np.pi
SHUT = 0.5 / S.FPS


def active(t):
    return T_IN <= t


@functools.lru_cache(maxsize=None)
def parts():
    """the glyphs, and every constant of their motion"""
    ids = CO.ids_of("sun.py"); n = len(ids); ns = int(n * SPHERE_FRACTION)
    sp, d, east, south, s = Wd.sphere_layout("sun.py", 0, ns)
    loops = ids[ns:]; g = np.random.default_rng(5)
    # the cloud: each glyph's place in the pink cloud, near the direction it will have on the sphere (so the collapse
    # is a fall straight in), clumped into filaments by a noise
    u = g.random((n, 3))
    dirs = np.concatenate([d, g.normal(size=(len(loops), 3))]); dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    rad = R_CLOUD * (0.25 + 0.75 * u[:, 0] ** 0.6)
    cl = dirs * rad[:, None]
    cl = cl + np.stack([F.noise(cl, 0, 900, 0, s_, 6) for s_ in (11, 12, 13)], -1) * 520
    cl[:, 1] *= 0.75
    glow = F.ss(F.noise(cl, 0, 700, 0, 14, 6), -0.3, 0.7)
    # loops: K magnetic arcs between two active regions near the sun's centre as the camera sees it at 15 s
    K = 9; lk = np.arange(len(loops)) * K // len(loops)                       # each loop a run of consecutive code
    lpos = np.arange(len(loops)) - np.searchsorted(lk, lk)                     # place along its loop
    llen = np.bincount(lk, minlength=K)
    foot_a = np.array([-0.55, -0.62, -0.35]); foot_b = np.array([0.15, -0.70, -0.45])
    cam_dir = np.array([0.2, -0.32, -1.0]); cam_dir /= np.linalg.norm(cam_dir)
    A, B = [], []
    for k in range(K):
        a = foot_a + g.normal(size=3) * 0.12; b = foot_b + g.normal(size=3) * 0.12
        A.append(a / np.linalg.norm(a)); B.append(b / np.linalg.norm(b))
    A, B = np.array(A), np.array(B)
    height = 0.22 + 0.40 * g.random(K); height[np.argmax(height)] = 1.55       # one huge arch; it flares
    big = int(np.argmax(height))
    jet_side = np.where(np.arange(len(loops)) % 2 == 0, -1.0, 1.0)             # alternate lines to the two poles
    return dict(ids=ids, sp=sp, d=d, east=east, south=south, s=s, loops=loops, cl=cl, glow=glow, u=u, lk=lk,
                lpos=lpos, llen=llen, A=A, B=B, height=height, big=big, K=K, jet_side=jet_side, ns=ns)


def radius(t):
    """the star's radius: a protostar, then the swell of ignition with a little overshoot"""
    x = (t - T_IGNITE) / 0.8
    if x <= 0: return R_PROTO
    r = R_PROTO + (R_SUN - R_PROTO) * F.ease_out_back(np.clip(x, 0, 1), 1.2)
    # seen from the planet the sun must be a small, fierce disc: it draws in while it is out of shot (17.6-18.6)
    return r * (1 - 0.64 * F.ss(t, 17.6, 18.6))


def sphere_pos(t):
    """photosphere glyphs: cloud -> protostar -> sun, with granulation lifting the bright cells"""
    P = parts(); ns = P["ns"]; d = P["d"]; u = P["u"][:ns]
    # infall: the cloud turns, and falls in toward the glyph's own place on the star, inside first
    spin = 0.05 * (t - T_IN) + 0.9 * F.ss(t, T_COLLAPSE, T_IGNITE) ** 2
    cl = rot_y(P["cl"][:ns], spin)
    fall = F.sss((t - T_COLLAPSE - 1.8 * u[:, 0] ** 1.5 * 0.9) / 1.0)
    surf = d * radius(t)
    if t > T_IGNITE:
        g = Wd.cell_noise(d * 600.0, t, 70.0, 21); surf = surf * (1 + 0.012 * g)[:, None]
    pos = cl * (1 - fall)[:, None] + rot_y(surf, 0.08 * (t - T_IGNITE)) * fall[:, None]
    return pos, fall


def rot_y(p, a):
    c, s = np.cos(a), np.sin(a)
    return np.stack([c * p[:, 0] - s * p[:, 2], p[:, 1], s * p[:, 0] + c * p[:, 2]], -1)


def loop_pos(t):
    """the outer glyphs: cloud -> jets -> prominence loops -> (the big one) the flare's ejection"""
    P = parts(); ns = P["ns"]; nl = len(P["loops"]); u = P["u"][ns:]
    spin = 0.05 * (t - T_IN) + 0.9 * F.ss(t, T_COLLAPSE, T_IGNITE) ** 2
    cl = rot_y(P["cl"][ns:], spin)
    # jets: from 11.8 each line of code is launched along a pole, one after another, and streams out
    i = np.arange(nl); launch = 11.7 + 1.6 * (i / nl)
    a = np.clip(t - launch, 0, None) * 1500.0 * (0.7 + 0.6 * u[:, 1])
    side = P["jet_side"]
    jet = np.stack([40 * np.sin(a / 260 + u[:, 2] * 6) + 25 * u[:, 0], side * (R_PROTO + a), 40 * np.cos(a / 260 + u[:, 2] * 6)], -1)
    wj = F.ss(t, launch, launch + 0.15) * (1 - F.ss(t, T_IGNITE, T_IGNITE + 0.3))
    # loops: from ignition each loop's code flows along its arc between two footpoints
    k = P["lk"]; A, B = P["A"][k], P["B"][k]; h = P["height"][k]
    s = (P["lpos"] / P["llen"][k] + 0.18 * (t - T_IGNITE)) % 1.0
    mid = (A + B); mid /= np.linalg.norm(mid, axis=1, keepdims=True)
    base = A * np.cos(np.pi * s)[:, None] ** 2 + B * np.sin(np.pi * s)[:, None] ** 2
    base = (A * (1 - s)[:, None] + B * s[:, None]); base /= np.linalg.norm(base, axis=1, keepdims=True)
    lift = 1 + h * np.sin(np.pi * s) * F.ss(t, T_IGNITE + 0.1, T_IGNITE + 0.9)
    loop = base * (radius(t) * lift)[:, None] + mid * (8 * np.sin(s * 40 + u[:, 0] * 6))[:, None]
    loop = rot_y(loop, 0.08 * (t - T_IGNITE))
    # the flare: the big loop snaps and its plasma is thrown out
    big = k == P["big"]; ej = np.clip(t - T_FLARE - 0.25, 0, None)
    if ej > 0:
        out = mid[big] * 0.9 + np.array([0.35, -0.25, -0.2]); out /= np.linalg.norm(out, axis=1, keepdims=True)
        loop[big] = loop[big] + out * (ej * (700 + 900 * u[big, 0]))[:, None] + rot_y(mid[big], 0) * 0
    wl = np.full(nl, float(F.ss(t, T_IGNITE, T_IGNITE + 0.5)))
    pos = cl * (1 - np.maximum(wj, wl))[:, None] + jet * wj[:, None] + loop * wl[:, None]
    # after ignition the shock throws whatever was not a loop yet outward (none: every outer glyph becomes a loop)
    return pos, wj, wl, s


def dress(t, fr):
    P = parts(); ids = P["ids"]; ns = P["ns"]; sp = ids[:ns]; lo = P["loops"]
    win = F.sss((t - T_IN - 0.9 * P["u"][:, 2]) / 1.4)                         # arrival from the galaxy
    # ---- photosphere
    pos, fall = sphere_pos(t); ppos, _ = sphere_pos(t - SHUT)
    R = radius(t); sc = np.full(ns, P["s"] * R * 1.3) * (0.55 + 0.45 * F.ss(t, T_COLLAPSE + 1.5, T_IGNITE))
    cloud_sc = 6.5
    scale = cloud_sc * (1 - fall) + sc * fall
    on_surf = F.ss(t, T_IGNITE + 0.2, T_IGNITE + 0.6)
    u_ = Wd.rot_y_vec(P["east"], 0.08 * (t - T_IGNITE)) if hasattr(Wd, "rot_y_vec") else rot_y(P["east"], 0.08 * (t - T_IGNITE))
    v_ = rot_y(P["south"], 0.08 * (t - T_IGNITE))
    Wd.put(fr, sp, pos, "S", win[:ns], scale, u_ if on_surf > 0.5 else None, v_ if on_surf > 0.5 else None, prev_local=ppos)
    # light: pink cloud -> red protostar -> the sun's photosphere with granulation and limb darkening
    pink = np.array([1.0, 0.22, 0.42]) * (0.03 + 1.5 * P["glow"][:ns] ** 3)[:, None] * (0.6 + 0.4 * F.ss(t, T_IN + 0.8, T_COLLAPSE))
    heat = F.ss(t, T_COLLAPSE + 0.6, T_IGNITE)
    proto = np.array([1.0, 0.30, 0.08]) * (0.8 + 2.5 * heat ** 2)
    c = pink * (1 - fall)[:, None] + proto[None] * fall[:, None]
    ti = max(t - T_IGNITE, 0); ramp = float(F.ss(ti, 0.0, 0.12))       # (a flash builds over four frames)
    flash = (40.0 * np.exp(-ti / 0.12) + 4 * np.exp(-ti / 0.4)) * ramp * (t >= T_IGNITE)
    if t > T_IGNITE:
        dG = rot_y(P["d"], 0.08 * (t - T_IGNITE))
        mu = np.clip(Wd.facing(dG, CO.S2G(np.zeros(3)), fr.camera, radius(t) * CO.SIG_S), 0, 1)
        g = Wd.cell_noise(P["d"] * 600.0, t, 70.0, 21)
        spot = spots(P["d"])
        cell = 0.5 + 0.5 * g                                               # convection cells: bright tops, dark lanes
        limbd = mu ** 1.0                                                   # limb darkening: white centre, red rim
        hot = (0.30 + 0.70 * cell) * (0.15 + 0.85 * limbd) * (1 - 0.85 * spot)
        col = F.ramp(hot, [0.0, 0.25, 0.5, 0.75, 1.0], [np.array([0.45, 0.04, 0.0]), np.array([1.0, 0.22, 0.02]),
                     np.array([1.0, 0.52, 0.10]), np.array([1.0, 0.82, 0.48]), np.array([1.0, 0.97, 0.90])])
        far = F.ss(t, 17.6, 18.6)                                         # from the planet: a fierce white disc
        sun = col * (0.5 + 11.0 * hot ** 2.6)[:, None] * (mu > -0.05)[:, None]
        sun = sun * (1 - far) + np.outer(14.0 + 8.0 * hot, [1.0, 0.93, 0.80]) * far
        c = c * (1 - on_surf) + sun * on_surf
        c = c + np.array([0.85, 0.9, 1.0]) * flash * np.where(t > T_IGNITE + 0.3, mu > 0, 1.0)[:, None]
    c = c * limb_extinction(fr.camera, t) * edge_fade(fr.camera, t)       # rising over the limb; entering the frame
    Wd.set_light(fr, sp, c.astype(np.float32), win[:ns] * F.ss(win[:ns], 0.6, 1.0), absorb=0.0, weight=np.where(fall > 0.5, 1.0, 0.45))
    if t > T_IGNITE and fr.front is None: fr.front = np.zeros(len(fr.pos), bool)
    if t > T_IGNITE: fr.front[sp] = t < 17.5              # (once we leave it, the planet may hide it)
    # ---- jets and loops
    lp, wj, wl, s = loop_pos(t); lpp, _, _, _ = loop_pos(t - SHUT)
    Wd.put(fr, lo, lp, "S", win[ns:], np.full(len(lo), 6.5 * (1 - wl) + 2.3 * wl * radius(t) / R_SUN) * (1 - 0.45 * wj), prev_local=lpp)
    pinkl = np.array([1.0, 0.22, 0.42]) * (0.03 + 1.5 * P["glow"][ns:] ** 3)[:, None]
    jetc = np.array([0.45, 0.65, 1.0]) * 0.8
    k = P["lk"]; big = k == P["big"]
    fl = F.pulse(t, T_FLARE, 0.06, 0.5)
    prom = F.ramp(np.sin(np.pi * s), [0, 0.5, 1], [np.array([1.0, 0.35, 0.06]), np.array([1.0, 0.65, 0.25]), np.array([1.0, 0.85, 0.55])]) \
        * (0.9 + 2.4 * np.sin(np.pi * s) ** 2)[:, None]                     # hot gold-white at the top of each arch
    prom[big] = prom[big] * (1 + 3 * fl) + np.array([1.0, 0.85, 0.7]) * 4 * fl
    prom[big] *= (1 - F.ss(t, T_FLARE + 0.6, T_FLARE + 1.6))
    cl = pinkl * (1 - np.maximum(wj, wl))[:, None] + jetc * wj[:, None] + prom * wl[:, None]
    cl = cl + np.array([0.85, 0.9, 1.0]) * flash * 0.2
    cl = cl * limb_extinction(fr.camera, t) * edge_fade(fr.camera, t)
    Wd.set_light(fr, lo, cl.astype(np.float32), win[ns:] * F.ss(win[ns:], 0.6, 1.0), absorb=0.0, weight=0.75)
    # code along its own line: jets along the pole, loops along their arcs
    tan = lp - lpp; nrm = np.linalg.norm(tan, axis=1, keepdims=True)
    tg = np.where(nrm > 1e-6, tan / np.maximum(nrm, 1e-9), np.array([0, 1.0, 0]))
    Wd.lay_roll(fr, lo, tg, np.maximum(wj, wl))
    fr.ray[sp] = 25.0 * on_surf * (np.linalg.norm(P["d"], axis=1) > 0) + 60.0 * (t >= T_IGNITE) * np.exp(-max(t - T_IGNITE, 0) / 0.3)


def limb_extinction(cam, t):
    """seen from near the planet, the sun dims and reddens as it sinks into the planet's limb, and comes back as it
    rises: a sunrise takes a few frames, never one"""
    if t < 19.0: return 1.0
    from . import planet
    sunG, plG = CO.S2G(np.zeros(3)), CO.P2G(np.zeros(3))
    a, b = sunG - cam.pos, plG - cam.pos; da, db = np.linalg.norm(a), np.linalg.norm(b)
    rp = planet.world_radius(t) * CO.SIG_S * CO.SIG_P * 1.05                    # with its air
    if db <= rp: return 0.0
    sep = np.arccos(np.clip(a @ b / (da * db), -1, 1)) - np.arcsin(rp / db)
    if da < db: return 1.0                                                      # the sun is in front of the planet
    k = float(F.ss(sep, -0.012, 0.05))
    return np.array([1.0, 0.55 + 0.45 * k, 0.25 + 0.75 * k]) * k


def edge_fade(cam, t):
    """once the sun is a far, fierce disc, its glare would pop in the instant it crosses the frame's edge (the renderer
    has no pixels outside the frame to spread it from).  So it is brought up over the last 250 px before the edge."""
    if t < 17.5: return 1.0
    x, y, z = cam.project(CO.S2G(np.zeros(3))[None]); x, y = x[0] / S.K, y[0] / S.K
    if z[0] <= 0: return 0.0
    inside = min(x, S.DW - x, y, S.DH - y)
    return float(F.ss(inside, -250.0, 60.0))


def spots(d):
    """two sunspots, the loops' footpoints: dark cores with a penumbra"""
    P = parts(); out = np.zeros(len(d))
    for c, r in ((np.array([-0.55, -0.62, -0.35]), 0.10), (np.array([0.15, -0.70, -0.45]), 0.08)):
        c = c / np.linalg.norm(c); ang = np.arccos(np.clip(d @ c, -1, 1))
        out = np.maximum(out, 1 - F.ss(ang, r * 0.6, r * 1.4))
    return out


def look(t, lk):
    """the knot's light: pink haze; the star's: glare, long streaks, rays from the sun"""
    from .engine.state import Look
    lights = [(CO.S2G(np.zeros(3)), 1.0)]
    if t < T_IN + 0.2: return lk
    w = float(F.ss(t, T_IN + 0.2, T_COLLAPSE))
    knot = Look(exposure=1.0, haze=0.0, haze_gas=0.35, haze_color=np.array([1.0, 0.75, 0.85]), rays=0.0, ray_decay=0.985,
                ray_threshold=4.0, lights=lights, irradiance=0.6, dust=1.0, glare=0.03, streak=0.08, streak_threshold=6.0,
                halation=0.12, halation_threshold=1.0, ca=1.6, grain=0.03, vignette=0.32, saturation=1.08, warm=0.5, max_em=300)
    out = lk.lerp(knot, w) if w < 1 else knot
    if t > T_IGNITE - 0.3:
        star = Look(exposure=0.62, haze=0.0, haze_gas=0.75, haze_color=np.array([1.0, 0.55, 0.22]), rays=0.0, ray_decay=0.985,
                    ray_threshold=4.0, lights=lights, irradiance=0.0, dust=1.0, glare=0.09, streak=0.14, streak_threshold=14.0,
                    halation=0.22, halation_threshold=1.5, ca=1.8, grain=0.03, vignette=0.32, saturation=1.12, warm=0.5, max_em=260)
        x = float(F.ss(t, T_IGNITE - 0.3, T_IGNITE + 0.6))
        out = out.lerp(star, x)
        out.exposure *= 1 - 0.8 * np.exp(-max(t - T_IGNITE, 0) / 0.25) * (t >= T_IGNITE)   # the iris clamps
    return out
