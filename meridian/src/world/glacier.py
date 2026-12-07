"""glacier.py -- GLACIER CAVE AT DAWN (0 to 7 s, and the film's last three seconds): a cathedral of blue ice.

We open inside the ice, just under the moulin we fell through, gliding toward the cave mouth.  Daylight comes
through the walls: where the ice is thin it glows cyan, where it is thick it is the deep blue of old glacier ice.
A meltwater stream runs down the floor and mirrors the vault; drops fall from the ceiling; diamond dust hangs in the
air.  A frozen waterfall pours from a crack in the vault: we drift past it close enough to read the line of code it
is frozen into.  Then the sun rises over the sea outside, and a shaft of gold floods up the cave, lighting the dust
and the scallops of the walls; we fly out of the mouth into the morning (volcano.py: this cave opens onto its beach,
and both share one camera path and one set of coordinates).

  the ice       typeset from the cave's distance field (typeset.py), each glyph lit through the ice by the light
                outside: transmission falls off with the ice's thickness, blue to cyan; near the mouth the sun's
                gold soaks into it; every glyph keeps its ambient occlusion and its soft sun shadow
  the stream    the water mirror (mirror.py) in a channel down the floor, with small ripples
  the falls     a curtain of fluted ice, and across it, the hero line
  the air       ice-crystal mist: blue in-scatter, and god rays from the mouth when the sun is up
  the weather   falling meltwater drops (streaked by the shutter) and diamond dust
The film ends here too: from the clouds we fall onto the glacier, into the moulin, and arrive at frame 0.
"""
import functools, math
import numpy as np
import cv2
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, mirror, dome, particles, material
from ..engine.raster import Glyphs
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/glacier.py"
MOUTH_Z = 31.0                                   # the glacier's front: the cave opens here onto the beach
DEEP_BLUE = S.lin("#0a3a9e")                     # thick old ice
BLUE = S.lin("#1f7bff")
CYAN = S.lin("#7fe9ff")                          # thin ice
WHITE = S.lin("#eaf6ff")
GOLD = S.lin("#ffb04a")                          # the sun, low over the sea
AMBER = S.lin("#ff8a2a")
SNOW = S.lin("#f4f0ff")
T_MACRO = 2.05                                   # when we read the frozen waterfall

# ---- the camera: falling into the moulin (local time < 0), the glide, the exit, and on over the coast ------------
SPEED = J.Track(55.0, [(-3.0, -0.4, -52.0),      # the fall from the clouds slows into the glide
                       (2.6, 5.0, 1.0), (4.6, 6.6, 5.0),     # out of the mouth
                       (6.8, 8.2, -6.5),                     # hovering over the surf for the wave (the macro)
                       (9.2, 11.4, 11.5), (12.4, 14.6, 6.0)])   # and on to the lava, into the steam
HYAW = J.Track(0.0, [(0.0, 1.2, -12.0), (1.2, 2.6, 12.0),   # sidestep the frozen waterfall
                     (9.3, 11.4, 30.0), (12.4, 14.2, 8.0)])
HPITCH = J.Track(-50.0, [(-2.4, -0.1, 50.0), (6.6, 7.8, -6.0), (7.8, 8.8, 6.0), (9.1, 10.2, 14.0), (10.2, 11.4, -14.0),
                         (12.6, 14.4, 14.0)])
PATH = J.Path(-3.7, 15.0, 0.0, (0.0, 2.2, 0.0), SPEED, HYAW, HPITCH)


def local(t):
    """film time -> this coast's time (the film's last seconds are negative: the fall that becomes frame 0)"""
    return t - J.LAST if t > 40.0 else t


def film_time(tl):
    return tl + J.LAST if tl < 0 else tl


def focus(tl):
    """focus pulls: on the far vault, onto the frozen waterfall for the macro, out to the mouth"""
    near = math.exp(-((tl - T_MACRO) / 0.9) ** 2)
    wave = math.exp(-((tl - 8.9) / 0.8) ** 2)                   # the coast's macro: the lip of the wave, 3.5 m off
    return (14.0 * (1 - near) + 2.0 * near) * (1 - wave) + 3.5 * wave


def camera(tl):
    return J.camera(PATH, tl, film_time(tl), focus=focus(tl), aperture=3.0 + 9.0 * math.exp(-((tl - T_MACRO) / 0.9) ** 2))


def sun_el(tl):
    """the sun's elevation (degrees): below the sea before 3 s, then rising"""
    return -1.6 + 6.6 * float(N.sss((tl - 2.5) / 3.2)) if tl >= 0 else -1.6


SUN_AZ = 0.0
SUN_ELS = (-0.5, 0.8, 2.2, 3.6, 5.0)            # sun elevations whose soft shadows are typeset


def sun_dir(el):
    e, a = math.radians(el), math.radians(SUN_AZ)
    return np.array([math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)])


# ---- the shape of the ice --------------------------------------------------------------------------------------
def _falls_frame():
    """where the frozen waterfall stands: the hero line two metres in front of the lens at the macro moment, the
    curtain of ice just behind it, spread across the view"""
    c = camera(T_MACRO); B = c.basis()
    f = B[2] * np.array([1.0, 0.0, 1.0]); f /= np.linalg.norm(f)
    line = c.pos + f * 2.0
    ctr = line + f * 0.42
    return np.array([ctr[0], 0.0, ctr[2]]), np.array([line[0], c.pos[1], line[2]]), np.array([f[2], 0.0, -f[0]])


FALLS, HERO_AT, ACROSS = _falls_frame()


@njit(fastmath=True)
def top(x, z):
    """the glacier's upper surface: rising inland, broken by crevasses"""
    h = 15.5 - 0.09 * z + 2.0 * N.noise2(x * 0.012, z * 0.012, 11)
    c = 1.0 - abs(N.noise2(x * 0.025 + 0.3 * z * 0.01, z * 0.006, 12)) * 9.0
    return h - 2.5 * max(c, 0.0) ** 2


@njit(fastmath=True)
def centre(z):
    return 0.7 * math.sin(z * 0.19 + 0.4) - 0.3


@njit(fastmath=True)
def sdf(x, y, z):
    # the ice: below the upper surface, behind the front (which leans out a little at the top)
    front = MOUTH_Z + 1.6 * N.noise2(x * 0.08, y * 0.08, 13) - 0.05 * y
    d_ice = max(y - top(x, z), z - front)
    # the tunnel: an arch whose vault swells into a cathedral between z = 2 and 24
    ch = math.exp(-((z - 12.0) / 9.0) ** 2)
    rw = 3.8 + 4.2 * ch; rh = 5.0 + 5.5 * ch
    yc = 0.42 * rh
    ex = (x - centre(z)) / rw; ey = (y - yc) / rh
    e = math.sqrt(ex * ex + ey * ey)
    f1, f2 = N.worley3d(x * 0.85, y * 0.85, z * 0.85, 14)          # scallops: spoon-shaped dimples, sharp rims
    scal = 0.32 * min(f1 * f1, 0.6) + 0.35 * N.noise3d(x * 0.22, y * 0.22, z * 0.22, 15)
    d_tun = (e - 1.0) * min(rw, rh) * 0.75 - scal
    if z < -24.0: d_tun = max(d_tun, -24.0 - z)
    # the moulin: a leaning shaft from the glacier's surface down into the vault, which we fell through
    ax, ay, az = 0.0, 34.0, -36.0; bx, by, bz = 0.0, 6.5, -12.5
    vx, vy, vz = bx - ax, by - ay, bz - az
    s = ((x - ax) * vx + (y - ay) * vy + (z - az) * vz) / (vx * vx + vy * vy + vz * vz)
    s = min(max(s, 0.0), 1.0)
    qx, qy, qz = x - ax - vx * s, y - ay - vy * s, z - az - vz * s
    d_shaft = math.sqrt(qx * qx + qy * qy + qz * qz) - (3.4 + 0.8 * N.noise3d(x * 0.4, y * 0.4, z * 0.4, 16))
    d_air = min(d_tun, d_shaft)
    solid = max(d_ice, -d_air)
    # the floor: gravel and ice, a channel for the meltwater
    xs = centre(z) + 0.9 * math.sin(z * 0.33)
    chan = math.exp(-((x - xs) / 1.1) ** 2)
    hf = 0.12 + 0.08 * N.noise2(x * 1.3, z * 1.3, 17) - 0.55 * chan
    d_floor = max((y - hf) * 0.8, z - front - 0.5)
    # the frozen waterfall: fluted columns of ice from the vault to the floor
    fx = x - FALLS[0]; fz = z - FALLS[2]
    d_f = 1e9
    for k in range(7):
        a = (k - 3) * 0.40; b = 0.16 * math.cos(k * 1.7)
        ox = ACROSS[0] * a - ACROSS[2] * b; oz = ACROSS[2] * a + ACROSS[0] * b
        r = 0.28 + 0.10 * math.sin(k * 2.3) + 0.05 * N.noise2(y * 1.5, k * 3.1, 18) + 0.12 * math.exp(-y * 1.2)
        d_f = min(d_f, math.sqrt((fx - ox) ** 2 + (fz - oz) ** 2) - r)
    d_f = max(d_f, -y - 0.1)
    return min(min(solid, d_floor), d_f)


def references():
    ts = [-3.2, -2.9, -2.6, -2.3, -2.05, -1.8, -1.55, -1.3, -1.05, -0.8, -0.5, -0.25,
          0.0, 0.5, 1.0, 1.4, 1.75, 2.05, 2.35, 2.7, 3.1, 3.6, 4.1, 4.6, 5.1, 5.6, 6.0, 6.4, 6.8, 7.2]
    return [camera(t) for t in ts]


BANDS = [(0.0, 3.0, 13.0), (3.0, 9.0, 9.0), (9.0, 30.0, 7.0), (30.0, 140.0, 5.5), (140.0, 6000.0, 4.2)]


@functools.lru_cache(maxsize=1)
def ice():
    T = typeset.typeset("glacier", sdf, references(), BANDS,
                        typeset.source_key(sdf, top, centre, references, BANDS, FALLS), tmax=4000.0, step=0.7, ao_scale=1.2,
                        suns=[sun_dir(e) for e in SUN_ELS], shadow_max=120.0,
                        keep=lambda P, Nn: P[:, 1] > -0.02)
    P = T["P"].astype(np.float64)
    # how much ice the daylight crosses to reach each glyph: up to the surface, or out to the front
    tops = np.array([top(x, z) for x, z in zip(P[:, 0], P[:, 2])])
    thick = np.maximum(np.minimum(tops - P[:, 1], MOUTH_Z - P[:, 2] + 1.0), 0.3)
    T["thick"] = thick.astype(np.float32)
    T["outside"] = (P[:, 1] > tops - 0.6).astype(np.float32)                # on the glacier's surface
    T["floor"] = (P[:, 1] < 0.45).astype(np.float32)
    T["falls"] = (np.hypot(P[:, 0] - FALLS[0], P[:, 2] - FALLS[2]) < 1.9).astype(np.float32)
    return T


def warm():
    ice(); hero_glyphs()


# ---- light -------------------------------------------------------------------------------------------------------
def sun_vis(T, idx, el):
    """soft shadow from the typeset elevations, interpolated"""
    els = np.array(SUN_ELS)
    k = np.clip(np.searchsorted(els, el) - 1, 0, len(els) - 2)
    f = float(np.clip((el - els[k]) / (els[k + 1] - els[k]), 0, 1))
    return T["sun%d" % k][idx] * (1 - f) + T["sun%d" % (k + 1)][idx] * f


def ice_glyphs(tl, cam):
    T = ice(); idx = kit.select(T, cam)
    P = T["P"][idx].astype(np.float64); Nn = T["N"][idx]; ao = T["ao"][idx]
    thick = T["thick"][idx]; outside = T["outside"][idx]; floor = T["floor"][idx]; falls = T["falls"][idx]
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.2))
    sd = sun_dir(el)
    # daylight through the ice: cyan where thin, deep blue where thick; it breathes a little as clouds pass outside
    daylight = BLUE[None] * 0.9
    thick = thick[:, None]
    glow = daylight * np.exp(-thick / 8.0)          # the ice glows where it is thin
    glow += CYAN[None] * 0.9 * np.exp(-thick / 3.0) + DEEP_BLUE[None] * 0.06
    glow *= (1.0 + 0.15 * N.vnoise2(P[:, 0] * 0.05 + tl * 0.15, P[:, 2] * 0.05, 31))[:, None]
    # the mouth's light falls off up the tunnel; once the sun is up it soaks gold into the ice near the mouth
    dm = np.clip(MOUTH_Z - P[:, 2], 0, 200)
    mouth = np.exp(-dm / 16.0)[:, None]
    face = np.clip(-Nn[:, 2] * 0.6 + 0.5, 0.05, 1.0)[:, None]
    glow += mouth * face * (WHITE[None] * 0.25 + GOLD[None] * 0.9 * up)
    soak = up * np.exp(-dm / 9.0)[:, None] * np.exp(-thick / 9.0) * AMBER[None] * 0.9
    # the sun itself: raking gold on every scallop rim that faces the mouth
    cs = np.clip(Nn @ sd, 0, 1)
    vis = sun_vis(T, idx, el)
    direct = (cs * vis * up)[:, None] * GOLD[None] * 6.0
    # the snow and ice outside, at the end of the film: pre-dawn sky light
    sky = outside[:, None] * (np.clip(Nn[:, 1:2], 0, 1) * S.lin("#b9c6ff")[None] * 0.55 + S.lin("#ff9fb0")[None] * 0.12)
    # the floor is wet gravel: darker, catching glints
    alb = 1.0 - 0.6 * floor
    rad = (glow + soak) * ao[:, None] * alb[:, None] + direct + sky * ao[:, None]
    rad *= (1 + 0.6 * falls)[:, None]
    ch, cl = kit.text(T, "glacier", FILE)
    cid = ch[idx]
    rad = rad * kit.syntax_tint(cl[idx], 0.15)
    lum = rad.mean(1)
    # the hero line replaces the falls' own text where it is written
    alpha = np.ones(len(idx), np.float32)
    hl = hero_glyphs()
    if hl is not None:
        d = np.exp(-((P[:, 1] - HERO_AT[1]) / 0.07) ** 2)
        alpha *= 1 - 0.75 * d * falls
    # ice that brushes the lens thins away instead of vanishing at the near limit (a pillar used to pop at 2.9 s)
    dist = np.linalg.norm(P - np.asarray(cam.pos)[None], axis=1)
    near = N.ss(dist, 0.6, 2.2).astype(np.float32)
    alpha *= near; rad = rad * near[:, None]
    g = Glyphs(P, T["em"][idx], rad.astype(np.float32), alpha, kit.weight(lum, -2.2, 0.0), cid, mode=2,
               u=T["U"][idx], v=T["V"][idx], nrm=Nn, target=T["target"][idx])
    if (near < 0.4).any(): g = g.take(np.nonzero(near >= 0.4)[0])   # (and stops hiding what is behind it)
    return g




@functools.lru_cache(maxsize=1)
def hero_glyphs():
    """the line frozen into the waterfall, facing the camera at the macro moment"""
    v = np.array([0.0, -1.0, 0.0])
    return kit.hero(FILE, "glow = daylight * np.exp(-thick / 8.0)", HERO_AT, ACROSS, v, 0.10, WHITE * 1.6)


def hero_now(tl):
    g = hero_glyphs()
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.2))
    near = float(np.exp(-((tl - T_MACRO) / 1.1) ** 2))
    col = g.color * (0.55 + 0.9 * near) + (GOLD * 0.8 * up)[None]
    out = Glyphs(g.pos, g.em, col.astype(np.float32), g.alpha, g.weight, g.cid, 2, g.u, g.v, None, None, g.nrm)
    return out


def drips(tl, cam, A):
    """meltwater falling from the vault: each drop a character, streaked by the shutter, catching the light"""
    P, Vv, edge, r = particles.field(tl, cam, 900, (5.0, 4.5, 9.0), vel=(0.0, -6.5, 0.0), seed=7301, ahead=0.55)
    ch, _ = material.stream(FILE, A)
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.2))
    near_mouth = np.exp(-np.clip(MOUTH_Z - P[:, 2], 0, 99) / 14.0)
    col = (CYAN[None] * 0.5 + (GOLD[None] * 2.5 * up) * near_mouth[:, None]) * (edge * (0.4 + r))[:, None]
    keep = (P[:, 1] > 0.0) & (P[:, 1] < 9.0) & (r < 0.5)
    g = Glyphs(P[keep], np.full(keep.sum(), 0.016), col[keep].astype(np.float32), 1.0, 0.6,
               ch[np.nonzero(keep)[0] % len(ch)], vel=Vv[keep])
    return g


def dust(tl, cam, A):
    """diamond dust: ice crystals hanging in the air, glinting -- gold once the shaft is in the cave"""
    P, Vv, edge, r = particles.field(tl, cam, 1600, (4.0, 3.5, 7.0), vel=(0.05, -0.08, -0.15), seed=7311, ahead=0.5,
                                     turb=0.25, turb_scale=1.0, turb_speed=0.4)
    ch, _ = material.stream(FILE, A)
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.2))
    tw = np.clip(0.4 + 0.9 * N.vnoise2(np.arange(len(P)) * 0.37, np.full(len(P), tl * 2.2), 7312), 0, 1.4)
    beam = np.exp(-np.clip(MOUTH_Z - P[:, 2], 0, 99) / 20.0) * up
    col = (CYAN[None] * 0.35 + GOLD[None] * 3.5 * beam[:, None]) * (tw * edge)[:, None]
    g = Glyphs(P, np.full(len(P), 0.009), col.astype(np.float32), 1.0, 0.5, ch[(np.arange(len(P)) * 13) % len(ch)], vel=Vv)
    return g


def sky_shade(D, t):
    """the dawn over the glacier at the end of the film: pre-dawn blue, a band of rose on the horizon"""
    y = D[:, 1]
    el = np.clip(y, -1, 1)
    base = S.lin("#1b2d6b")[None] * (1 - N.ss(el, -0.05, 0.6))[:, None] + S.lin("#0b1640")[None] * N.ss(el, -0.05, 0.6)[:, None]
    band = np.exp(-((el - 0.02) / 0.08) ** 2)[:, None] * S.lin("#ff8fa0")[None] * (0.6 + 0.4 * np.clip(D[:, 2], 0, 1))[:, None]
    cl = N.vfbm2(D[:, 0] / np.maximum(y + 0.15, 0.05) * 1.5 + t * 0.02, D[:, 2] / np.maximum(y + 0.15, 0.05) * 1.5, 4, 41)
    cloud = N.ss(cl, 0.0, 0.35)[:, None] * (S.lin("#ffb0c0")[None] * 0.25) * (el > 0)[:, None]
    return (base * 0.6 + band * 0.9 + cloud) * 1.0


FOG = V.Fog(a=0.012, y0=0.0, Hs=6.0, b=0.004, amb=(0.004, 0.012, 0.035), sun=(0, 0.05, 1.0), sun_col=(0, 0, 0), g=0.7, far=400.0)


def fog_now(tl):
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.2))
    f = V.Fog(**FOG.__dict__)
    f.sun = tuple(sun_dir(max(el, 0.5))); f.sun_col = tuple((GOLD * 0.02 * up).tolist())
    if tl < -0.3:                                    # outside, above the glacier at the end of the film: thin air
        k = float(N.ss(tl, -1.6, -0.6))
        f.a = 0.012 * k + 0.0004; f.b = 0.004 * k + 0.0002; f.amb = (0.02, 0.025, 0.05)
    return f


def look(t):
    tl = local(t)
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.6))
    return dict(exposure=2.6 - 0.9 * up, bloom=0.07 + 0.04 * up, halation=0.10, streaks=0.05 + 0.05 * up, sat=1.08,
                contrast=1.06, tint=(0.97, 1.0, 1.04), shadows=(0.92, 0.98, 1.10), highlights=(1.06, 1.0, 0.92), vignette=0.32)


def hdr(t, outside=None, open_out=None):
    """the cave at film time t.  outside: the coast's picture (the same camera), seen wherever the ice is open"""
    tl = local(t)
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, tl)
    fog = fog_now(tl)
    fr = Frame(cam, cam0, cam1, A, fog=fog)
    gi = ice_glyphs(tl, cam)
    fr.add(gi, solid=True, max_sub=16)
    if abs(tl - T_MACRO) < 3.5: fr.add(kit.fade(hero_now(tl), tl, T_MACRO, 3.5), solid=True, max_sub=16)
    fr.add(drips(tl, cam, A), solid=False, max_sub=24)
    fr.add(dust(tl, cam, A), solid=False, max_sub=8)
    if tl < 0 and outside is None:
        fr.add(dome.glyphs(cam, A, FILE, sky_shade, tl, em_px=6.0), solid=False, fogged=False)
    img, zb = fr.render(body=0.35)
    # the meltwater: the vault again, mirrored, through ripples
    # (it fades in as we come down into the cave at the end, rather than switching on)
    wk = float(N.ss(tl, -1.6, -0.6)) if tl < 0 else 1.0
    if wk > 0:
        mf = Frame(cam, cam0, cam1, A, scale=0.5, fog=fog)
        mf.add(gi.mirrored(0.0), solid=True, max_sub=8)
        ref, _ = mf.render()
        im2, wet = mirror.reflect(img, ref, tl, cam, zb, mirror.waves(12, 0.08, 1.2, 0.006, 180.0, 40.0, 811), 0.0, 0.03,
                                  (0.002, 0.006, 0.012), smear=4.0)
        img = im2 if wk >= 1 else img * (1 - wk) + im2 * wk
    open_ = (~np.isfinite(zb)).astype(np.float32)
    open_ = cv2.resize(cv2.GaussianBlur(open_, (0, 0), 0.8), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR)[..., None]
    if wk >= 1: L = V.air(mirror.plane_depth(cam, zb, 0.0), cam, fog)
    elif wk <= 0: L = V.air(zb, cam, fog)
    else: L = V.air(mirror.plane_depth(cam, zb, 0.0), cam, fog) * wk + V.air(zb, cam, fog) * (1 - wk)
    img = img + L * (1 - open_) if outside is not None else img + L
    if outside is not None:
        img = img + outside * open_
        src = outside * open_
    else:
        src = np.zeros_like(img)
    # god rays: the bright mouth (and the sun in it) smeared up the cave through the ice-crystal mist
    el = sun_el(tl); up = float(N.ss(el, -0.8, 1.2))
    if tl > 0:
        sh = V.shafts(np.minimum(src, 30.0), cam, light_dir=sun_dir(max(el, 0.0)), steps=56, decay=0.975, reach=1.0,
                      strength=0.55 + 1.6 * up)
        img = img + sh * (GOLD / GOLD.max() * up + (1 - up) * CYAN / CYAN.max())[None, None] * 0.9
    return img
