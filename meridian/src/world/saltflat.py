"""saltflat.py -- SALT FLATS AT SUNSET (21 to 28 s): a mirror the size of a country, and flamingos taking flight.

The terraces' flooded paddies flatten into this: a crust of salt cracked into hexagons under a film of brine so
still that the sky lies on it twice.  We drop out of the sky to skim a single ridge of the crust so close that it
reads as a line of this file, then lift until the horizon sits mid-frame and the sky and its reflection meet.  A
flock of flamingos wades ahead; they run, beat their wings and take flight toward the sun, their reflections
flying under them.  The sun sinks and the colour deepens to the red of the rock in canyon.py.

  the crust     a plane typeset with hexagonal ridges (cellular noise), salt-white, lit pink by the low sun
  the brine     a true mirror (mirror.py): the whole world drawn again upside down, through cat's-paws of wind
  the flock     sixty birds, each a few hundred glyphs: body, S-neck, beak, legs, wings that fold and beat
  the sky       sunset gradient, the sun's disc, rose altocumulus, violet mountains on the horizon
  the air       salt dust glinting low over the brine
"""
import functools, math
import numpy as np
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, mirror, dome, particles, material
from ..engine.raster import Glyphs, concat
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/saltflat.py"
Y0 = 80.0                                          # the view's yaw at the macro: this world's +z
T_MACRO = 22.5
T_FLY = 24.4                                       # the first flamingo runs
SALT = S.lin("#f4e6e0"); PINK = S.lin("#ff6f8e"); PINK_LIT = S.lin("#ffb08a"); BLACK = S.lin("#1a1014")
SUNC = S.lin("#ff9c5a"); ROSE = S.lin("#ff6f91"); VIOLET = S.lin("#3a2c6e"); MOUNT = S.lin("#2c1a3c")
SUN_AZ, SUN_EL = -42.0, 2.6
SUN_DIR = np.array([math.sin(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL)), math.sin(math.radians(SUN_EL)),
                    math.cos(math.radians(SUN_AZ)) * math.cos(math.radians(SUN_EL))])

SPEED = J.Track(9.0, [(21.0, 22.2, -7.6), (22.8, 24.8, 4.6), (26.0, 28.4, 3.0)])
HYAW = J.Track(J.ORIENT["yaw"](20.0) - Y0, [s for s in J.ORIENT["yaw"].steps if 20.0 <= s[0] and s[1] <= 30.0])
HPITCH = J.Track(-22.0, [(21.0, 22.9, 22.0), (25.8, 27.8, 13.0)])
PATH = J.Path(19.8, 29.4, T_MACRO, (0.0, 0.75, 0.0), SPEED, HYAW, HPITCH)


def focus(t):
    near = math.exp(-((t - T_MACRO) / 0.9) ** 2)
    flock = N.ss(t, 23.6, 25.0) * (1 - N.ss(t, 27.4, 28.6))
    return float(near * 2.3 + (1 - near) * (60.0 * (1 - flock) + 34.0 * flock))


def camera(t):
    near = math.exp(-((t - T_MACRO) / 0.9) ** 2)
    return J.camera(PATH, t, t, focus=focus(t), aperture=1.5 + 6.5 * near, yaw_offset=-Y0)


# ---- the crust: hexagons of salt, and the one ridge we read --------------------------------------------------------
_c = camera(T_MACRO); _f = _c.basis()[2]
_k = -_c.pos[1] / _f[1]
HX, HZ = float(_c.pos[0] + _f[0] * _k), float(_c.pos[2] + _f[2] * _k)


@njit(fastmath=True)
def crust(x, z):
    f1, f2 = N.worley2d(x / 1.3, z / 1.3, 2201)
    edge = (f2 - f1) * 0.65
    rim = 0.045 * math.exp(-(edge / 0.07) ** 2)
    d = abs(z - HZ)
    if abs(x - HX) < 1.8:
        rim = max(rim, 0.05 * math.exp(-(d / 0.06) ** 2))
    return rim * (0.7 + 0.5 * N.noise2(x * 0.3, z * 0.3, 2202))


@njit(fastmath=True)
def sdf(x, y, z):
    return (y - crust(x, z)) * 0.8


def references():
    return [camera(t) for t in np.arange(20.4, 28.81, 0.3)]


BANDS = [(0.0, 3.0, 12.0), (3.0, 12.0, 9.0), (12.0, 50.0, 7.0), (50.0, 250.0, 5.5), (250.0, 3000.0, 4.2)]


@functools.lru_cache(maxsize=1)
def flat():
    T = typeset.typeset("saltflat", sdf, references(), BANDS,
                        typeset.source_key(sdf, crust, references, BANDS, HX), tmax=3000.0, step=0.5, ao_scale=0.2)
    P = T["P"].astype(np.float64)
    T["rim"] = np.array([crust(x, z) for x, z in zip(P[:, 0], P[:, 2])], np.float32)
    T["row"] = np.floor(P[:, 2] / 0.09).astype(np.int32)
    T["col"] = np.floor(P[:, 0] / 0.055).astype(np.int32)
    return T


def warm():
    flat()


def dusk(t):
    """0 at the macro, 1 at the hand-off to the canyon: the sun sinks and the colour deepens"""
    return float(N.ss(t, 23.0, 28.8))


def crust_glyphs(t, cam):
    T = flat(); idx = kit.select(T, cam)
    P = T["P"][idx]; Nn = T["N"][idx]; rim = T["rim"][idx]
    d = dusk(t)
    ridge = np.clip(rim / 0.04, 0, 1)
    sun = np.clip(Nn @ SUN_DIR, 0, 1) * 6.0 + 0.04
    sky = (0.6 + 0.4 * Nn[:, 1:2]) * (S.lin("#9a7ab0") * (0.5 - 0.2 * d))[None]
    light = sky + (SUNC * (1 - 0.35 * d) + ROSE * 0.4 * d)[None] * sun[:, None] * 0.35
    rad = SALT[None] * light * (0.10 + 0.9 * ridge[:, None])
    alpha = 0.06 + 0.94 * ridge ** 1.5
    return kit.surface(T, idx, rad, "saltflat", FILE, alpha=alpha, wlo=-2.4, whi=0.0, tint=0.12)


@functools.lru_cache(maxsize=1)
def hero_glyphs():
    """the ridge we skim: a line of this file along its crest"""
    g = kit.hero(FILE, "rim = 0.045 * math.exp(", np.array([HX, 0.052, HZ]), np.array([1.0, 0, 0]),
                 np.array([0, -0.25, -1.0]), 0.09, SALT * 1.6)
    return g


def hero_now(t):
    g = hero_glyphs(); d = dusk(t)
    g2 = Glyphs(g.pos, g.em, g.color * (0.55 + 0.45 * math.exp(-((t - T_MACRO) / 1.2) ** 2)) * (SUNC / SUNC.max() * 0.5 + 0.5),
                g.alpha, g.weight, g.cid, mode=2, u=g.u, v=g.v, nrm=g.nrm)
    return g2


# ---- the flock ------------------------------------------------------------------------------------------------------
NB = 64


@functools.lru_cache(maxsize=1)
def template():
    """one flamingo in its own frame (x side, y up, z forward), as named parts"""
    r = np.random.default_rng(31)
    parts = {}
    n = 260; u = r.uniform(0, 1, n); v = r.uniform(0, 2 * np.pi, n)
    th = np.arccos(1 - 2 * u)
    parts["body"] = np.stack([0.16 * np.sin(th) * np.cos(v), 0.17 * np.sin(th) * np.sin(v), 0.34 * np.cos(th)], -1)
    parts["neck"] = np.linspace(0, 1, 34)
    parts["legs"] = np.linspace(0, 1, 14)
    gx, gz = np.meshgrid(np.linspace(0.06, 1.0, 22), np.linspace(-0.5, 0.5, 9))
    parts["wing"] = np.stack([gx.ravel(), gz.ravel()], -1)
    return parts


def flock_state(t):
    """per bird: position of the body, heading, flight (0 wading .. 1 flying), wingbeat phase"""
    r1, r2, r3, r4 = (N.rand(NB, 2300 + k) for k in range(4))
    c = camera(T_FLY)
    yaw = math.radians(J.ORIENT["yaw"](25.4) - Y0)
    centre = c.pos * np.array([1, 0, 1]) + 44.0 * np.array([math.sin(yaw), 0, math.cos(yaw)])
    home = centre[None] + np.stack([(r1 - 0.5) * 34.0, np.zeros(NB), (r2 - 0.5) * 26.0], -1)
    dist0 = np.linalg.norm(home - c.pos[None] * np.array([1, 0, 1]), axis=1)
    t0 = T_FLY + (dist0 - dist0.min()) * 0.05 + 0.5 * r3                # the nearest startle first
    fly_dir = np.array([math.sin(math.radians(SUN_AZ - 4)), 0, math.cos(math.radians(SUN_AZ - 4))])
    tau = t - t0
    wade = 0.25 * np.stack([np.sin(t * 0.3 + r4 * 6), np.zeros(NB), np.cos(t * 0.27 + r3 * 6)], -1)
    s = np.maximum(tau, 0.0)
    run = 11.0 * (s - 1.1 * (1 - np.exp(-s / 1.1)))                   # accelerating to 11 m/s
    a = np.maximum(s - 0.7, 0.0)
    alt = 4.5 * a * a / (1 + 0.25 * a)
    pos = home + wade + fly_dir[None] * run[:, None]
    pos[:, 1] = 0.95 + alt
    heading = np.where(tau > 0, math.atan2(fly_dir[0], fly_dir[2]), (r4 - 0.5) * 2.5 + 0.3 * np.sin(t * 0.2 + r1 * 5))
    flight = N.ss(tau, 0.0, 0.8)
    vel = fly_dir[None] * (11.0 * (1 - np.exp(-s / 1.1)))[:, None] * (tau > 0)[:, None]
    vel[:, 1] = np.where(a > 0, 4.5 * a * (2 + 0.25 * a) / (1 + 0.25 * a) ** 2, 0.0)
    return pos, heading, flight, vel, tau, r1


def birds(t, cam, A):
    pos, heading, flight, vel, tau, r = flock_state(t)
    tp = template()
    ch, _ = material.stream(FILE, A)
    Ps, Cs, Es = [], [], []
    for i in range(NB):
        h = heading[i]; fw = np.array([math.sin(h), 0, math.cos(h)]); sd = np.array([fw[2], 0, -fw[0]]); up = np.array([0, 1.0, 0])
        fl = flight[i]
        def W(loc): return pos[i][None] + loc[:, 0:1] * sd[None] + loc[:, 1:2] * up[None] + loc[:, 2:3] * fw[None]
        pink = PINK * (0.85 + 0.3 * r[i])
        # body
        b = tp["body"]; Ps.append(W(b)); Cs.append(np.tile(pink, (len(b), 1))); Es.append(np.full(len(b), 0.055))
        # neck: an S rising from the breast when wading (dipping to feed now and then), stretched forward in flight
        s = tp["neck"]
        feed = max(0.0, math.sin(t * 0.7 + r[i] * 9)) ** 6 * (1 - fl)
        ny = (0.75 * s - 0.12 * np.sin(s * np.pi * 2)) * (1 - fl) * (1 - feed) + (-0.9 * s) * feed * (1 - fl)
        nz = 0.3 + (0.12 * np.sin(s * np.pi)) * (1 - fl) + 0.75 * s * fl + 0.3 * s * feed
        nl = np.stack([np.zeros_like(s), 0.1 + ny + 0.06 * fl, nz], -1)
        Ps.append(W(nl)); Cs.append(np.tile(pink, (len(s), 1))); Es.append(np.full(len(s), 0.045))
        hd = nl[-1] + np.array([0, -0.03, 0.06]) * np.arange(1, 5)[:, None]
        Ps.append(W(hd)); Cs.append(np.array([pink, pink, SALT * 0.3, BLACK])); Es.append(np.full(4, 0.045))
        # legs: down into the brine while wading, trailing behind in flight
        s = tp["legs"]
        for sx in (-0.05, 0.05):
            stride = 0.25 * math.sin(tau[i] * 14 + (sx > 0) * np.pi) * (tau[i] > 0) * (1 - fl)
            ll = np.stack([np.full_like(s, sx), -0.12 - s * 0.95 * (1 - fl) - 0.03 * s * fl,
                           -0.2 * fl - s * 1.0 * fl + stride * s], -1)
            Ps.append(W(ll)); Cs.append(np.tile(PINK * 0.55, (len(s), 1))); Es.append(np.full(len(s), 0.035))
        # wings: folded on the back while wading, beating in flight (black flight feathers at the tips)
        wg = tp["wing"]; beat = math.sin(2 * np.pi * 2.6 * tau[i] + r[i] * 6) * fl
        ang = 0.15 + 0.9 * beat
        for sgn in (-1, 1):
            span = wg[:, 0] * (0.12 + 0.88 * fl) * 0.85
            wl = np.stack([sgn * (0.12 + span * math.cos(ang)), 0.1 + span * math.sin(ang) + 0.05 * (1 - fl),
                           wg[:, 1] * (0.3 + 0.12 * fl) - 0.05], -1)
            tipc = np.where((wg[:, 0] > 0.62)[:, None] & (fl > 0.2), BLACK[None], pink[None])
            Ps.append(W(wl)); Cs.append(tipc); Es.append(np.full(len(wl), 0.05))
    P = np.concatenate(Ps); C = np.concatenate(Cs); E = np.concatenate(Es)
    n = len(P)
    per = n // NB
    d = dusk(t)
    # lit by the low sun from the side, the shadow side violet
    toward = np.clip(((P - np.repeat(pos, per, 0)[:n]) @ SUN_DIR) / 0.2 + 0.4, 0, 1)
    light = (SUNC * 0.6 + PINK_LIT * 0.6) * (2.2 - 0.6 * d) * toward[:, None] + S.lin("#a08ac0") * 0.5
    col = C * light
    o = np.asarray(cam.pos); nrm = o[None] - P; nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    V_ = np.repeat(vel, per, 0)[:n]
    g = Glyphs(P, E * 1.4, col.astype(np.float32), 1.0, 0.7, ch[(np.arange(n) * 7) % len(ch)], vel=V_, nrm=nrm)
    return g


def splash(t, cam, A):
    """the run across the brine: droplets thrown up by every footfall, catching the sun"""
    pos, heading, flight, vel, tau, r = flock_state(t)
    k = 40; n = NB * k
    b = np.repeat(np.arange(NB), k); rr = N.rand(n, 2401); r2 = N.rand(n, 2402); r3 = N.rand(n, 2403)
    birth = rr * 1.0                                               # over the first second of the run
    age = np.repeat(tau, k) - birth
    live = (age > 0) & (age < 0.7)
    if not live.any(): return None
    b, age, r2, r3, birth = b[live], age[live], r2[live], r3[live], birth[live]
    fw = np.stack([np.sin(heading[b]), np.zeros(len(b)), np.cos(heading[b])], -1)
    s = birth
    run = 11.0 * (s - 1.1 * (1 - np.exp(-s / 1.1)))
    pos0 = pos[b] - fw * (np.repeat(11.0 * (np.maximum(tau, 0) - 1.1 * (1 - np.exp(-np.maximum(tau, 0) / 1.1))), k)[live] - run)[:, None]
    v0 = np.stack([(r2 - 0.5) * 2.4, 1.5 + 2.5 * r3, (r3 - 0.5) * 2.0], -1) + fw * 3.0
    P = pos0 * np.array([1, 0, 1]) + v0 * age[:, None] + np.array([0, -4.9, 0]) * age[:, None] ** 2
    keep = P[:, 1] > 0
    V_ = v0 + np.array([0, -9.8, 0]) * age[:, None]
    col = (SUNC * 2.2 + SALT * 0.4)[None] * np.exp(-age * 3)[:, None]
    ch, _ = material.stream(FILE, A)
    return Glyphs(P[keep], 0.02, col[keep].astype(np.float32), 1.0, 0.5, ch[np.arange(keep.sum()) % len(ch)], vel=V_[keep])


def dust(t, cam, A):
    """salt dust drifting low over the brine, glinting where it crosses the sun"""
    P, Vv, edge, r = particles.field(t, cam, 5000, (10.0, 1.2, 18.0), vel=(1.2, 0.05, 0.4), seed=2501, ahead=0.5,
                                     turb=0.4, turb_scale=1.0, turb_speed=0.4)
    P[:, 1] = np.abs(P[:, 1] - cam.pos[1] + 1.2) * 0.8 + 0.05
    tw = 0.5 + 0.5 * np.sin(t * (2 + 3 * r) + r * 40)
    col = (SUNC * 0.5 * tw[:, None] ** 4 + S.lin("#b08ac0")[None] * 0.05) * edge[:, None]
    ch, _ = material.stream(FILE, A)
    return Glyphs(P, 0.008 + 0.006 * r, col.astype(np.float32), 1.0, 0.5, ch[np.arange(len(P)) % len(ch)], vel=Vv)


# ---- the sky ---------------------------------------------------------------------------------------------------------
def sky_shade(D, t):
    y = D[:, 1]; d = dusk(t)
    c = np.clip(D @ SUN_DIR, -1, 1)
    el = np.clip(y, -0.3, 1)
    hor = S.lin("#ff8a5c") * (1 - 0.3 * d) + S.lin("#e0302a") * 0.4 * d
    mid = S.lin("#b0608a") * (1 - 0.4 * d)
    zen = S.lin("#2a2a6a") * (1 - 0.5 * d)
    k1 = N.ss(el, 0.0, 0.25)[:, None]; k2 = N.ss(el, 0.2, 0.9)[:, None]
    base = hor[None] * (1 - k1) + (mid[None] * (1 - k2) + zen[None] * k2) * k1
    glow = (np.exp((c - 1) * 30.0) * 2.0 + np.exp((c - 1) * 4.0) * 0.5)[:, None] * SUNC[None] * (1 - 0.4 * d)
    sun_el_now = SUN_EL - 2.4 * d
    sd = np.array([SUN_DIR[0], math.sin(math.radians(sun_el_now)), SUN_DIR[2]]); sd /= np.linalg.norm(sd)
    disc = (D @ sd > math.cos(math.radians(0.7))).astype(np.float64)[:, None] * S.lin("#fff0d0")[None] * 26.0
    u = D[:, 0] / np.maximum(y + 0.06, 0.03); w = D[:, 2] / np.maximum(y + 0.06, 0.03)
    cl = N.vfbm2(u * 0.35 + t * 0.02, w * 1.2, 5, 2601)
    cloud = N.ss(cl, 0.0, 0.3) * N.ss(el, 0.03, 0.08) * (1 - N.ss(el, 0.25, 0.6))
    lit = SUNC[None] * (0.6 + 1.6 * np.exp((c - 1) * 3.0)[:, None]) * (1 - 0.3 * d) + ROSE[None] * 0.5 * d
    col = base * 0.45 * (1 - 0.5 * cloud[:, None]) + cloud[:, None] * lit * 0.55 + glow + disc
    # the mountains round the flat: a violet silhouette, its ridge rimmed by the sun
    az = np.arctan2(D[:, 0], D[:, 2])
    m = 0.012 + 0.028 * np.clip(N.vfbm2(az * 2.2, np.zeros(len(az)) + 3.3, 4, 2602) + 0.25, 0, None)
    hill = el < m
    rim = np.exp(-((m - el) / 0.0025) ** 2) * np.exp((c - 1) * 6.0)
    col = np.where(hill[:, None], MOUNT[None] * (0.22 - 0.1 * d) + rim[:, None] * SUNC[None] * 1.5, col)
    return np.where((y < -0.002)[:, None], MOUNT[None] * 0.05, col)


def fog(t):
    d = dusk(t)
    return V.Fog(a=0.0012, y0=0.0, Hs=6.0, b=0.00012, amb=tuple((S.lin("#c08aa0") * (0.25 - 0.1 * d)).tolist()),
                 sun=tuple(SUN_DIR), sun_col=tuple((SUNC * 0.10).tolist()), g=0.75, far=6000.0)


def look(t):
    d = dusk(t)
    return dict(exposure=2.0 - 0.3 * d, bloom=0.08, halation=0.10, streaks=0.10, sat=1.12 + 0.1 * d, contrast=1.06,
                tint=(1.03 + 0.04 * d, 0.98 - 0.04 * d, 0.98 - 0.06 * d), shadows=(0.96, 0.94, 1.08),
                highlights=(1.06, 1.0, 0.9), vignette=0.30)


WIND = mirror.waves(12, 0.05, 2.0, 0.0008, 120.0, 50.0, 2701)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fg = fog(t)
    sky = dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.0, el_min=-0.08)
    b = birds(t, cam, A)
    mf = Frame(cam, cam0, cam1, A, scale=0.5, fog=fg)
    if sky is not None: mf.add(sky.mirrored(0.0), solid=False, fogged=False, max_sub=6)
    mf.add(b.mirrored(0.0), solid=False, max_sub=8)
    ref, _ = mf.render()
    fr = Frame(cam, cam0, cam1, A, fog=fg)
    if sky is not None: fr.add(sky, solid=False, fogged=False, max_sub=6)
    fr.add(b, solid=True, max_sub=16)
    sp = splash(t, cam, A)
    if sp is not None: fr.add(sp, solid=False, max_sub=16)
    img, zb = fr.render(body=0.25)
    img, wet = mirror.reflect(img, ref, t, cam, zb, WIND, 0.0, 0.45, (0.03, 0.02, 0.025), smear=5.0)
    # the crust, lying in the brine
    cf = Frame(cam, cam0, cam1, A, fog=fg)
    cf.add(crust_glyphs(t, cam), solid=False, max_sub=10)
    if abs(t - T_MACRO) < 2.6: cf.add(kit.fade(hero_now(t), t, T_MACRO, 2.6), solid=False, max_sub=16)
    cf.add(dust(t, cam, A), solid=False, max_sub=12)
    ci, _ = cf.render()
    img = img * (1 - 0.35 * np.clip(ci.mean(2, keepdims=True) * 4, 0, 1)) + ci
    img = img + V.air(mirror.plane_depth(cam, zb, 0.0), cam, fg)
    bright = np.maximum(img - 2.5, 0)
    img = img + V.shafts(bright, cam, light_dir=SUN_DIR, steps=40, decay=0.96, reach=0.8, strength=0.25)
    return img
