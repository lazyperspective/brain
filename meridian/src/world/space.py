"""space.py -- EDGE OF SPACE (51 to 58 s): the curve of the Earth, its cities, an aurora, and the dawn.

We come up out of the city's cloud deck into the dark at the top of the sky.  Below, the night side of the Earth:
coastlines of city lights, a thin blue line of air on the limb, the stars.  An aurora hangs over the curve; we read a
line written along its hem.  Then the dawn line races across the planet toward us, the sun breaks the limb, and we
fall back through the clouds into the morning over the glacier -- where the film began (glacier.py).

All in kilometres.  The Earth is a sphere typeset like any other world (typeset.py), its glyphs lit by the sun or
by its own cities; the air is the dome; the aurora is strands of glyphs a hundred kilometres tall.
"""
import functools, math
import numpy as np
from numba import njit
from ..engine import style as S, noise as N, kit, typeset, volume as V, dome, material
from ..engine.raster import Glyphs
from ..engine.shot import Frame
from .. import journey as J

FILE = "world/space.py"
Y0 = 58.0
R = 1500.0                                         # a small planet (km): its curve reads from sixty kilometres up
T_MACRO = 53.0
T_DAWN = 56.0                                      # the sun breaks the limb
OCEAN = S.lin("#0a2a5a"); LAND = S.lin("#3a5a3a"); CLOUDC = S.lin("#e8eef8"); CITY = S.lin("#ffb24a")
LIMB = S.lin("#4a9aff"); DAWN = S.lin("#ff8a3a"); AUR = S.lin("#3aff9a"); AUR_TOP = S.lin("#c04aff")

SPEED = J.Track(1.2, [(55.4, 56.8, 48.0), (57.2, 58.4, -48.6)])
HYAW = J.Track(J.ORIENT["yaw"](50.0) - Y0, [s for s in J.ORIENT["yaw"].steps if 49.0 <= s[0] and s[1] <= 59.0])
HPITCH = J.Track(25.0, [(51.0, 53.0, -25.0), (55.6, 56.8, -55.0), (57.4, 58.6, 40.0)])
PATH = J.Path(50.0, 58.8, 58.4, (0.0, 1.5, 0.0), SPEED, HYAW, HPITCH)


def alt(P):
    return np.linalg.norm(np.asarray(P) - np.array([0, -R, 0]), axis=-1) - R


def camera(t):
    return J.camera(PATH, t, t, focus=1e4, aperture=0.0, yaw_offset=-Y0)


def sun_dir(t):
    """the sun climbs from below the limb ahead of us to just above it"""
    e = math.radians(-24.0 + 20.0 * float(N.sss(t, 53.5, 58.0)))     # the limb is 16 degrees down: it breaks at ~55.6 s
    az = math.radians(J.ORIENT["yaw"](56.0) - Y0)
    return np.array([math.sin(az) * math.cos(e), math.sin(e), math.cos(az) * math.cos(e)])


@njit(fastmath=True)
def sdf(x, y, z):
    return math.sqrt(x * x + (y + R) ** 2 + z * z) - R


def references():
    return [camera(t) for t in np.arange(50.4, 58.41, 0.25)]


BANDS = [(0.0, 15.0, 12.0), (15.0, 80.0, 9.0), (80.0, 300.0, 7.0), (300.0, 1200.0, 5.5), (1200.0, 6000.0, 4.2)]


@functools.lru_cache(maxsize=1)
def earth():
    T = typeset.typeset("space", sdf, references(), BANDS, typeset.source_key(sdf, references, BANDS, R), tmax=8000.0,
                        step=0.95, eps=0.00002, ao_scale=0.0)
    P = T["P"].astype(np.float64)
    T["land"] = N.ss(N.vfbm3(P[:, 0] * 0.0012, P[:, 1] * 0.0012, P[:, 2] * 0.0012, 5, 6101), 0.02, 0.08).astype(np.float32)
    T["cloud"] = N.ss(N.vfbm3(P[:, 0] * 0.004, P[:, 1] * 0.004 + 3, P[:, 2] * 0.004, 5, 6102), 0.05, 0.35).astype(np.float32)
    cty = N.vfbm3(P[:, 0] * 0.09, P[:, 1] * 0.09, P[:, 2] * 0.09, 3, 6103)
    coast = np.exp(-((N.vfbm3(P[:, 0] * 0.0012, P[:, 1] * 0.0012, P[:, 2] * 0.0012, 5, 6101) - 0.05) / 0.02) ** 2)
    T["city"] = (N.ss(cty, 0.12, 0.3) * T["land"] * (0.3 + 0.7 * coast)).astype(np.float32)
    return T


def warm():
    earth()


def earth_glyphs(t, cam):
    T = earth(); idx = kit.select(T, cam)
    Nn = T["N"][idx].astype(np.float64); land = T["land"][idx][:, None]; cl = T["cloud"][idx][:, None]; city = T["city"][idx]
    L = sun_dir(t)
    c = Nn @ L
    day = N.ss(c, -0.02, 0.12)[:, None]
    term = np.exp(-((c - 0.02) / 0.05) ** 2)[:, None]
    alb = OCEAN[None] * (1 - land) + LAND[None] * land
    alb = alb * (1 - cl) + CLOUDC[None] * cl
    moon = S.lin("#6a8ac8")[None] * (0.16 + 0.75 * cl)                          # moonlight on the night side: the clouds show the sphere
    rad = alb * day * 1.4 + DAWN[None] * term * (0.03 + 0.6 * cl) + moon * (1 - day)
    lights = city * (1 - N.ss(c, -0.05, 0.05)) * (1 - 0.7 * T["cloud"][idx])
    tw = 0.85 + 0.15 * np.sin(t * 3 + idx * 0.7)
    rad = rad + CITY[None] * (lights * 5.0 * tw)[:, None]
    # the aurora lights the cloud tops beneath it green
    foot = curtain_line(np.linspace(0, 1, 40), t)
    ctr = np.array([0.0, -R, 0.0]); foot = ctr[None] + (foot - ctr[None]) * (R / (R + 100.0))   # beneath the curtain
    P = T["P"][idx]
    d2 = np.full(len(idx), np.inf)
    for q in foot: d2 = np.minimum(d2, ((P - q[None]) ** 2).sum(1))
    fade = 1 - N.ss(t, T_DAWN - 1.0, T_DAWN + 1.0) * 0.7
    rad = rad + AUR[None] * (0.6 * np.exp(-d2 / (130.0 ** 2)) * (0.25 + 0.75 * T["cloud"][idx]) * fade)[:, None]
    return kit.surface(T, idx, rad, "space", FILE, wlo=-2.6, whi=0.3, tint=0.12)


# ---- the aurora ----------------------------------------------------------------------------------------------------
def curtain_line(s, t):
    """the foot of the aurora: an arc ahead and to the left, its folds drifting"""
    c = PATH(T_MACRO); yaw = math.radians(J.ORIENT["yaw"](T_MACRO) - Y0)
    f = np.array([math.sin(yaw), 0, math.cos(yaw)]); side = np.array([f[2], 0, -f[0]])
    centre = c + f * 150.0
    x = (s - 0.5) * 900.0
    fold = 25.0 * np.sin(s * 19 + t * 0.35) + 10.0 * np.sin(s * 53 - t * 0.6)
    P = centre[None] + side[None] * x[:, None] + f[None] * (fold + 0.0004 * x * x)[:, None]
    P[:, 1] = -R + np.sqrt(np.maximum((R + 100.0) ** 2 - P[:, 0] ** 2 - P[:, 2] ** 2, 0))
    return P


def aurora(t, cam, A):
    ns, nh = 900, 70
    s = np.linspace(0, 1, ns)
    foot = curtain_line(s, t)
    h = np.linspace(0, 1, nh)
    up = (foot + np.array([0, R, 0])) / (R + 100.0)
    P = foot[:, None] + up[:, None] * (h[None, :, None] * 220.0)
    P = P.reshape(-1, 3)
    hh = np.tile(h, ns); ss = np.repeat(s, nh)
    ray = 0.5 + 0.5 * np.sin(ss * 260 + t * 2.0 + 3 * np.sin(ss * 40 + t))
    k = np.exp(-hh * 3.0) * (0.3 + 0.7 * ray) * N.ss(hh, 0.0, 0.03)
    col = (AUR[None] * (1 - hh[:, None]) + AUR_TOP[None] * hh[:, None] * 0.7) * k[:, None] * 0.9
    col *= (1 - N.ss(t, T_DAWN - 1.0, T_DAWN + 1.0) * 0.7)
    up_ = np.repeat(up, nh, 0)
    ch, _ = material.stream(FILE, A)
    o = np.asarray(cam.pos)
    d = np.linalg.norm(P - o, axis=1)
    return Glyphs(P, np.maximum(d * 8.0 / cam.focal, 0.5), col.astype(np.float32), 1.0, 0.5, ch[np.arange(len(P)) % len(ch)],
                  mode=1, u=up_)


def hero_glyphs(t, cam):
    """a line along the aurora's hem, where we look at the macro"""
    foot = curtain_line(np.array([0.5]), t)[0]
    c = PATH(T_MACRO); yaw = math.radians(J.ORIENT["yaw"](T_MACRO) - Y0)
    f = np.array([math.sin(yaw), 0, math.cos(yaw)]); side = np.array([f[2], 0, -f[0]])
    up = (foot + np.array([0, R, 0])) / np.linalg.norm(foot + np.array([0, R, 0]))
    g = kit.hero(FILE, "k = np.exp(-hh * 3.0) * (0.3 + 0.7 * ray)", foot + up * 5.0, side, -up, 3.6, AUR * 2.2)
    return g


def sky_shade(D, t):
    """black, stars, and the thin bright line of the air along the limb, warm toward the sun"""
    y = D[:, 1]
    h = max(alt(PATH(t)), 0.5)
    dip = -math.acos(R / (R + h))
    el = np.arcsin(np.clip(y, -1, 1))
    a = el - dip
    L = sun_dir(t); c = D @ L
    dawn = float(N.ss(t, T_DAWN - 2.5, T_DAWN + 0.5))
    limb = np.exp(-np.maximum(a, 0) / 0.022) * N.ss(a, -0.004, 0.002)
    col = LIMB[None] * (limb * (1.6 + 1.2 * dawn))[:, None]
    # airglow: a thin green shell just above the limb, the night side's own light, drawing the planet's curve
    glow = np.exp(-((a - 0.020) / 0.009) ** 2) * (1 - 0.6 * dawn)
    col += S.lin("#5aff8a")[None] * (0.5 * glow)[:, None]
    col += DAWN[None] * (limb * np.exp((c - 1) * 6) * (0.5 + 3.0 * dawn))[:, None]
    col += S.lin("#fff2d0")[None] * (np.exp((c - 1) * 2000) * 60 * dawn)[:, None] + DAWN[None] * (np.exp((c - 1) * 150) * 0.6 * dawn)[:, None]
    stars = (np.mod(np.sin(D[:, 0] * 1912.9 + D[:, 1] * 771.3 + D[:, 2] * 381.7) * 43758.5, 1.0) > 0.994)
    col += stars[:, None] * 0.5 * (1 - 0.8 * dawn) * N.ss(a, 0.01, 0.05)[:, None]
    # low in the air (after the fall) the sky becomes the dawn over the glacier
    low = float(N.ss(-h, -12.0, -3.0))
    blue = S.lin("#1b2d6b") * 0.6 * (1 - N.ss(y, -0.05, 0.6))[:, None] + S.lin("#0b1640") * 0.6 * N.ss(y, -0.05, 0.6)[:, None]
    return col * (1 - low) + blue * low


def clouds(t, cam, A):
    """the deck we fall through, a few kilometres up"""
    n = 30000
    r1, r2, r3 = (N.rand(n, 6300 + k) for k in range(3))
    c = PATH(57.8)
    P = np.stack([c[0] + (r1 - 0.5) * 60, 3.5 + 2.0 * r3, c[2] + (r2 - 0.5) * 60], -1)
    dens = N.ss(N.vnoise3(P[:, 0] * 0.12, P[:, 2] * 0.12, P[:, 1] * 0.4, 6310), -0.1, 0.35)
    keep = dens > 0.02
    P, dens = P[keep], dens[keep]
    lit = float(N.ss(t, T_DAWN, T_DAWN + 1.5))
    col = (S.lin("#ffc8a8") * 0.6 * lit + S.lin("#5a6a90") * 0.08)[None] * dens[:, None]
    ch, _ = material.stream(FILE, A)
    d = np.linalg.norm(P - np.asarray(cam.pos)[None], axis=1)
    return Glyphs(P, np.maximum(d * 9.0 / cam.focal, 0.05) * (1 + dens), col.astype(np.float32) * 2.0, dens, 0.25,
                  ch[np.arange(len(P)) % len(ch)], vel=np.tile([0.01, 0, 0], (len(P), 1)))


def look(t):
    dawn = float(N.ss(t, T_DAWN - 1.0, T_DAWN + 1.0))
    return dict(exposure=2.6 - 0.6 * dawn, bloom=0.08 + 0.06 * dawn, halation=0.10, streaks=0.08 + 0.12 * dawn, sat=1.1,
                contrast=1.08, tint=(1.0, 1.0, 1.02), shadows=(0.92, 0.96, 1.12), highlights=(1.08, 1.0, 0.92), vignette=0.3)


def hdr(t):
    A = kit.atl()
    cam, cam0, cam1 = kit.shutter(camera, t)
    fr = Frame(cam, cam0, cam1, A)
    fr.add(earth_glyphs(t, cam), solid=True, max_sub=8)
    fr.add(aurora(t, cam, A), solid=False, max_sub=8)
    if abs(t - T_MACRO) < 2.4: fr.add(kit.fade(hero_glyphs(t, cam), t, T_MACRO, 2.4, 0.8), solid=False, max_sub=12)
    if t > 56.0: fr.add(clouds(t, cam, A), solid=False, max_sub=6, gas=20.0)
    fr.add(dome.glyphs(cam, A, FILE, sky_shade, t, em_px=6.0, el_min=-0.4), solid=False, fogged=False, max_sub=6)
    img, zb = fr.render(body=0.2)
    dawn = float(N.ss(t, T_DAWN - 1.0, T_DAWN + 1.0))
    if dawn > 0:
        bright = np.maximum(img - 3.0, 0)
        img = img + V.shafts(bright, cam, light_dir=sun_dir(t), steps=32, decay=0.95, reach=0.6, strength=0.3 * dawn)
    return img
