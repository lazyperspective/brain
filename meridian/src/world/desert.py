"""desert.py -- THE DESERT (14 to 21 s): a dune crest under a huge rising moon.

Out of the great lantern's light we are inside the light of the moon: a long lens fills the frame with it, rows of
this file written across its face.  The lens pulls back (26000 px to 1050 px of focal length) and a caravan walks
along a ridge across the bottom of the disk, black against it.  Then the camera turns away from the moon, up to the
Milky Way, which a falling star crosses; and walks over the crest, where the wind takes the sand off the ridge in
streams of code that blow past the lens.

  the dunes     a field of transverse dunes, gentle windward slopes and steep slip faces, typeset by engine/land.py
                and lit by the moon with their own shadows (light.irradiance with horizon maps), the shadows filled
                with the indigo of the sky
  the moon      a disk of glyphs, maria and craters, a million metres away and three degrees wide
  the caravan   five camels and their riders, signed-distance silhouettes filled with glyphs, legs walking
  the streams   ribbons of text flowing off the crests downwind, glowing where the moon is behind them
  the sky       stars and the Milky Way (sky.py), brighter than anywhere else in the film, and a falling star
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, noise as N, compose as C, light, forms as Fm
from ..engine.camera import Camera
from ..engine.land import Land
from . import sky

MOON_EL = np.radians(1.30)
MOON_DIR = np.array([0.0, np.sin(MOON_EL), np.cos(MOON_EL)])
MOON_D, MOON_R = 1.0e6, 1.0e6 * np.tan(np.radians(1.6))
CREST = 0.0                                          # the camera stands on the crest at z ~ 0
SAND = S.lin("#efdcae")                               # pale silver-gold where the moon reaches
SILVER = S.lin("#e8eeff")
INDIGO = S.lin("#3a3fa8") / S.lin("#3a3fa8").mean()
SKY_TOP, SKY_BOT = S.lin("#03061c"), S.lin("#0d1440")
LOOK = dict(exposure=2.4, halation=0.10, streaks=0.035)
DENS = (0.00012, 180.0, 0.000035, 1500.0)
CARAVAN_Z = 350.0


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def height(x, z):
    """a sea of transverse dunes: long windward slopes up to razor crests, steep slip faces behind them, in ranks
    that wander in plan and recede to the horizon; plus the dune we stand on and the caravan's ridge"""
    x = np.asarray(x, np.float64); z = np.asarray(z, np.float64)
    warp = 70.0 * N.vfbm2(x / 520.0, z / 520.0, 3, 1501) + 0.12 * x
    def dune(zz, lam):
        ph = zz / lam + 0.25; p = ph - np.floor(ph)
        return np.where(p < 0.74, (p / 0.74) ** 1.35, ((1 - p) / 0.26) ** 1.6)          # a cusp at the crest
    amp = 46.0 + 22.0 * N.vfbm2(x / 700.0 + 3.0, z / 700.0, 3, 1502)
    field = amp * dune(z + warp, 260.0) + 0.30 * amp * dune(z * 0.9 + x * 0.35 + 1.6 * warp, 110.0)
    field = field * (1 - 0.85 * np.exp(-(x / 260.0) ** 2) * N.ss(z, 30.0, 90.0) * (1 - N.ss(z, 280.0, 330.0)))
    def ridge(z0, a, w): return a * np.exp(-((z + 0.25 * warp - z0) / w) ** 2) * (1 + 0.15 * N.vfbm2(x / 300.0, z / 300.0, 2, 1505))
    big = np.maximum(ridge(0.0, 34.0, 55.0), ridge(CARAVAN_Z, 35.5, 45.0))
    return np.maximum(field * 0.8, big + 0.3 * field) + 2.0 * N.vfbm2(x / 90.0, z / 90.0, 3, 1504)


def ground_y(x, z):
    return float(height(np.array([x]), np.array([z]))[0])


@functools.lru_cache(maxsize=1)
def _base():
    """where the camera stands: on the crest nearest the origin"""
    zs = np.linspace(-60, 60, 1201); hs = height(np.zeros_like(zs), zs)
    z0 = zs[np.argmax(hs)]
    return np.array([0.0, hs.max() + 1.7, z0])


def _lerp_log(a, b, w):
    return float(np.exp(np.log(a) * (1 - w) + np.log(b) * w))


def camera(u):
    b = _base()
    zoom = N.sss(u, 0.5, 3.2)
    turn = N.sss(u, 3.0, 5.5)
    walk = N.sss(u, 5.3, 7.6)
    f = _lerp_log(26000.0, 1050.0, zoom)
    yaw = 42.0 * turn + 6.0 * walk
    pitch = np.degrees(MOON_EL) * (1 - zoom) - 1.0 * zoom + 7.0 * turn - 22.0 * walk
    ry = np.radians(yaw)
    fwd = np.array([np.sin(ry), 0.0, np.cos(ry)])
    p = b + fwd * 34.0 * walk
    end = b + np.array([np.sin(np.radians(48.0)), 0.0, np.cos(np.radians(48.0))]) * 34.0
    p[1] = b[1] + (ground_y(end[0], end[2]) + 3.2 - b[1]) * walk   # over the crest and down, one smooth glide
    return Camera(p, float(yaw), float(pitch), 0.0, f)


def cams(u):
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera(u), camera(u - dt), camera(u + dt)


BOXES = ((-900.0, -500.0, 1.0, 1800, 2200), (-20000.0, -12000.0, 16.0, 2500, 2400))


@functools.lru_cache(maxsize=1)
def dunes():
    """the dune field, typeset for the wide part of the shot"""
    refs = [camera(u) for u in (2.2, 3.2, 4.3, 5.4, 6.5, 7.6)]
    return Land("dunes", height, *BOXES, refs, [(0.0, 60.0, 6.0), (60.0, 400.0, 4.4), (400.0, 2000.0, 3.2), (2000.0, 1e9, 2.5)],
                open(__file__).read(), floor=0.0, ceiling=400.0, reach=2500.0)


@functools.lru_cache(maxsize=1)
def ridge():
    """the caravan's ridge, typeset finely for the long lens (seen only while the lens is long)"""
    refs = [camera(u) for u in (0.6, 1.3, 1.8, 2.3)]
    return Land("ridge", height, *BOXES, refs, [(250.0, 700.0, 3.5)], open(__file__).read(), floor=0.0, ceiling=400.0, reach=2500.0)


def warm():
    dunes().grids; ridge().glyphs; sand_rows()


def moon_light(u=0.0, gain=1.0):
    """the moon as a light; it climbs (a little faster than the real one) once we have turned away from it"""
    w = N.sss(u, 2.8, 5.0)
    el = MOON_EL + np.radians(7.5) * w; az = np.radians(-62.0) * w
    d = np.array([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)])
    return d[None] * MOON_D, (S.lin("#fff4e6") * 1.1e12 * gain)[None]


@functools.lru_cache(maxsize=1)
def moon_slots():
    em = 340.0
    xs = np.arange(-MOON_R, MOON_R, 0.42 * em); ys = np.arange(-MOON_R, MOON_R, 0.72 * em)
    X, Y = np.meshgrid(xs, ys); X, Y = X.ravel(), Y.ravel()
    r = np.hypot(X, Y) / MOON_R
    keep = r < 1.0
    X, Y, r = X[keep], Y[keep], r[keep]
    maria = N.ss(N.vfbm2(X / 11000.0 + 2, Y / 11000.0, 3, 1511), 0.0, 0.35)   # the seas: broad, soft-edged
    alb = (1.0 - 0.38 * maria) * (1 - 0.28 * r ** 2)                              # and limb darkening
    up = np.array([0.0, np.cos(MOON_EL), -np.sin(MOON_EL)]); right = np.array([1.0, 0.0, 0.0])
    P = MOON_DIR[None] * MOON_D + X[:, None] * right[None] - Y[:, None] * up[None] * -1
    return P, np.full(len(P), em), alb, r


def moon_glyphs(A):
    P, em, alb, r = moon_slots()
    ch, _ = material.tape("world/desert.py", A)
    cid = ch[np.arange(len(P)) % len(ch)]
    col = SILVER[None] * (3.2 * alb)[:, None]
    return R.Glyphs(P, em, col.astype(np.float32), N.ss(1 - r, 0.0, 0.04).astype(np.float32), np.full(len(P), 0.95), cid)


def _camel(px, py, t, phase):
    """inside-ness of one camel and rider at local coordinates (metres, y up, facing +x), walking"""
    d = np.full(px.shape, 1e9)
    def ell(cx, cy, rx, ry): return np.hypot((px - cx) / rx, (py - cy) / ry) - 1.0
    def seg(ax, ay, bx, by, r):
        vx, vy = bx - ax, by - ay; tt = np.clip(((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy), 0, 1)
        return np.hypot(px - ax - vx * tt, py - ay - vy * tt) / r - 1.0
    d = np.minimum(d, ell(0.0, 1.55, 0.95, 0.42))                  # body
    d = np.minimum(d, ell(-0.05, 1.95, 0.42, 0.32))                # hump
    d = np.minimum(d, seg(0.8, 1.6, 1.25, 2.15, 0.13))             # neck
    d = np.minimum(d, ell(1.38, 2.18, 0.24, 0.12))                 # head
    for k, (lx, ph) in enumerate(((0.62, 0.0), (0.45, np.pi), (-0.55, np.pi * 0.5), (-0.72, np.pi * 1.5))):
        sw = 0.22 * np.sin(2 * np.pi * 0.9 * t + phase + ph)
        d = np.minimum(d, seg(lx, 1.35, lx + sw * 0.4, 0.68, 0.075))
        d = np.minimum(d, seg(lx + sw * 0.4, 0.68, lx + sw, 0.0, 0.06))
    flap = 0.08 * np.sin(2 * np.pi * 1.7 * t + phase + 6 * (px + 0.05))
    d = np.minimum(d, seg(-0.05, 2.1, 0.0, 2.75, 0.17))             # the rider, robed
    d = np.minimum(d, ell(0.0, 2.88, 0.12, 0.13))
    robe = (px < 0.0) & (px > -0.38 + flap) & (py > 2.2) & (py < 2.55 + 0.5 * flap + 0.35 * px)
    d = np.where(robe, -1.0, d)                                     # the robe streaming back in the wind
    if phase == 0.0:                                                # the lead rider carries a banner
        d = np.minimum(d, seg(0.15, 2.4, 0.15, 4.3, 0.025))
        wave = 0.10 * np.sin(2 * np.pi * (1.3 * t - 1.6 * (0.15 - px)))
        ban = (px < 0.15) & (px > -0.75) & (py > 3.65 + wave + 0.08 * (0.15 - px)) & (py < 4.25 + wave)
        d = np.where(ban, -1.0, d)
    return d < 0


def caravan_glyphs(u, A):
    em = 0.055
    gx = np.arange(-0.9, 1.7, 0.45 * em); gy = np.arange(0.0, 4.4, 0.8 * em)
    X, Y = np.meshgrid(gx, gy); X, Y = X.ravel(), Y.ravel()
    P_all = []
    for k in range(5):
        x0 = -13.0 + 1.6 * u + k * 4.0
        z0 = CARAVAN_Z + 3.0 * np.sin(k * 1.3)
        inside = _camel(X, Y, u, k * 1.7 if k else 0.0)
        y0 = ground_y(x0, z0)
        P_all.append(np.stack([x0 + X[inside], y0 + Y[inside], np.full(inside.sum(), z0)], -1))
    P = np.concatenate(P_all)
    ch, _ = material.stream("world/desert.py", A)
    col = np.broadcast_to(np.array([0.0015, 0.0016, 0.0035], np.float32), P.shape)
    return R.Glyphs(P, np.full(len(P), em), col, np.ones(len(P), np.float32), np.full(len(P), 0.9), ch[(np.arange(len(P)) * 3) % len(ch)],
                    vel=np.broadcast_to([1.6, 0, 0], P.shape))


BANDS_D = (0.0, 60.0, 400.0, 2000.0, 1e9)


@functools.lru_cache(maxsize=1)
def sand_rows():
    """the dunes' skin: rows of code lying on the sand, parallel to the crests like wind ripples, finer near us and
    coarser far away (a row spacing proportional to distance: level of detail by construction), with normals and
    horizons (their shadows); cached on disk by this file's code"""
    import hashlib, os
    from ..engine import land as LD
    key = hashlib.sha1(open(__file__).read().encode()).hexdigest()[:10]
    f = os.path.join(LD.CACHE, "sandrows_%s.npz" % key)
    if os.path.exists(f):
        d = np.load(f); return {k: d[k] for k in d.files}
    b = _base(); rows = []; z = b[2] - 90.0
    while z < b[2] + 7000.0:
        d = max(abs(z - b[2]), 5.0); em = max(0.0118 * d, 0.06)
        rows.append((z, em, d)); z += 1.12 * em
    P, E, RW, CL = [], [], [], []
    for j, (z, em, d) in enumerate(rows):
        adv = 0.6 * em
        i = np.arange(np.floor((-1.0 * d - 70.0) / adv), np.ceil((3.2 * d + 70.0) / adv))
        x = i * adv
        P.append(np.stack([x, height(x, np.full(len(x), z)), np.full(len(x), z)], -1))
        E.append(np.full(len(x), em)); RW.append(np.full(len(x), j)); CL.append(i.astype(np.int64))
    P = np.concatenate(P); em = np.concatenate(E)
    eps = np.maximum(em, 0.3)
    hx = (height(P[:, 0] + eps, P[:, 2]) - height(P[:, 0] - eps, P[:, 2])) / (2 * eps)
    hz = (height(P[:, 0], P[:, 2] + eps) - height(P[:, 0], P[:, 2] - eps)) / (2 * eps)
    nrm = np.stack([-hx, np.ones(len(P)), -hz], -1); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    fine, coarse = dunes().grids
    hor = LD.horizon(fine, coarse, dunes().G, P, 16, 2500.0)
    out = dict(P=P, em=em, row=np.concatenate(RW), col=np.concatenate(CL), nrm=nrm, hor=hor,
               dist=np.linalg.norm(P[:, [0, 2]] - b[[0, 2]], axis=1))
    np.savez(f + ".tmp.npz", **out); os.replace(f + ".tmp.npz", f)
    return out


def sand_glyphs(u, A):
    L = sand_rows()
    LP, LPhi = moon_light(u)
    E = light.irradiance(L["P"], L["nrm"], L["hor"], LP, LPhi, np.array([0, -1e6, 0.0]), np.zeros(3), np.array([0, 1.0, 0]))
    ny = L["nrm"][:, 1:2]
    P = L["P"]
    # the caravan's long shadows, thrown toward us by the low moon
    if u < 3.0:
        el = np.arcsin(np.clip(LP[0, 1] / np.linalg.norm(LP[0]), 0.005, 1)); Ls = 2.6 / np.tan(el)
        sh = np.zeros(len(P))
        for k in range(5):
            x0 = -13.0 + 1.6 * u + k * 4.0; z0 = CARAVAN_Z + 3.0 * np.sin(k * 1.3)
            sh = np.maximum(sh, (np.abs(P[:, 0] - x0) < 0.7) * N.ss(P[:, 2], z0 - Ls, z0 - Ls * 0.8) * (P[:, 2] < z0))
        E = E * (1 - 0.9 * sh[:, None])
    # wind ripples crawling across the near sand
    near = N.ss(L["dist"], 120.0, 15.0)
    rip = np.sin(2 * np.pi * ((P[:, 2] + 0.35 * P[:, 0]) / 0.7 - 0.25 * u))
    E = E * (1 + 0.35 * near * rip)[:, None]
    fill = 0.075 * (0.4 + 0.6 * ny)                                             # deep indigo in every shadow
    rad = SAND[None] * 0.8 * E / np.pi + S.lin("#2c3290")[None] * fill / np.pi
    # footprints over the crest ahead of us, where someone walked before the wind
    b = _base(); fwd = np.array([np.sin(np.radians(48.0)), 0.0, np.cos(np.radians(48.0))])
    rel = P - b; along = rel @ fwd; across = rel @ np.array([fwd[2], 0, -fwd[0]])
    side = np.where(np.mod(np.floor(along / 0.75), 2) == 0, -0.18, 0.18)
    foot = (along > 2) & (along < 60) & (np.hypot(np.mod(along, 0.75) - 0.37, (across - side) / 0.6) < 0.16)
    rad = rad * np.where(foot, 0.25, 1.0)[:, None]
    lum = rad.mean(1)
    wgt = 0.15 + 0.75 * N.ss(np.log10(np.maximum(lum, 1e-6)), -2.6, -0.5)
    ch, _ = material.stream("world/desert.py", A)
    cid = ch[(L["row"].astype(np.int64) * 409 + L["col"]) % len(ch)]
    return R.Glyphs(L["P"], L["em"], (rad * 3.0).astype(np.float32), np.ones(len(lum), np.float32), wgt, cid)


def dune_glyphs(u, A, land=None):
    """the long lens's finer typesetting of the caravan's ridge, lit exactly as the sand rows are"""
    L = (land or dunes()).glyphs
    LP, LPhi = moon_light(u)
    E = light.irradiance(L["P"], L["nrm"], L["hor"], LP, LPhi, np.array([0, -1e6, 0.0]), np.zeros(3), np.array([0, 1.0, 0]))
    ny = L["nrm"][:, 1:2]
    rad = SAND[None] * 0.8 * E / np.pi + S.lin("#2c3290")[None] * 0.075 * (0.4 + 0.6 * ny) / np.pi
    lum = rad.mean(1)
    wgt = 0.15 + 0.75 * N.ss(np.log10(np.maximum(lum, 1e-6)), -2.6, -0.5)
    ch, _ = material.stream("world/desert.py", A)
    cid = ch[(L["row"].astype(np.int64) * 911 + L["col"]) % len(ch)]
    return R.Glyphs(L["P"], L["em"], (rad * 3.0).astype(np.float32), np.ones(len(lum), np.float32), wgt, cid), L["band"]


@functools.lru_cache(maxsize=1)
def stream_seeds(n=900):
    """the crests the wind takes sand from: points along every ridgeline, near and far"""
    x = -300 + 900 * N.rand(n, 1521); z = -60 + 1500 * N.rand(n, 1522) ** 1.6
    # snap each seed to the nearest crest along z
    zs = z[:, None] + np.linspace(-90, 90, 181)[None]
    hs = height(np.repeat(x[:, None], 181, 1).ravel(), zs.ravel()).reshape(zs.shape)
    zc = zs[np.arange(n), np.argmax(hs, 1)]
    return np.stack([x, height(x, zc), zc], -1)


def stream_glyphs(u, cam, A, extra=0.0):
    """ribbons of code blowing off the crests: each a line of desert.py flowing along its own path"""
    S0 = stream_seeds(); S0 = S0[np.linalg.norm(S0[:, [0, 2]] - _base()[[0, 2]], axis=1) > 35.0]; n = len(S0)
    wind = np.array([1.0, 0.0, 0.25]); wind /= np.linalg.norm(wind)
    dist0 = np.linalg.norm(S0[:, [0, 2]] - _base()[[0, 2]], axis=1)
    scl = np.maximum(dist0 / 60.0, 1.0)                                 # far streamers are bigger (they are far)
    nslot = 70
    k = np.tile(np.arange(nslot), n); r = np.repeat(np.arange(n), nslot)
    adv = 0.6 * 0.07 * scl[r]
    speed = (5.0 + 2.0 * N.rand(n, 1523))[r] * np.sqrt(scl[r])
    L = nslot * adv * 3.0
    s = np.mod(k * adv * 3.0 + speed * u, L)
    lift = 0.6 * s - 0.035 * s ** 2 / scl[r]
    swirl = np.stack([N.vnoise2(s * 0.35 + r * 3.1, np.full(len(s), u * 0.8), 1524),
                      0.5 * N.vnoise2(s * 0.30 + r * 1.7, np.full(len(s), u * 0.8), 1525),
                      N.vnoise2(s * 0.33 / scl[r] + r * 2.3, np.full(len(s), u * 0.8), 1526)], -1) * (0.25 * s)[:, None]
    P = S0[r] + wind[None] * s[:, None] + np.stack([0 * s, lift, 0 * s], -1) + swirl
    fade = N.ss(s, 0.0, 1.0) * (1 - N.ss(s, 0.6 * L, L))
    gust = N.ss(N.vnoise2(r * 0.7, np.full(len(r), u * 0.5), 1527), -0.2, 0.4)
    # back-lit by the moon: sand glows when it is between us and the moon
    vd = P - np.asarray(cam.pos)[None]; vd /= np.maximum(np.linalg.norm(vd, axis=1, keepdims=True), 1e-9)
    back = np.clip(vd @ MOON_DIR, 0, 1) ** 6
    b = (0.45 + 1.8 * back) * fade * gust * N.ss(np.linalg.norm(P - np.asarray(cam.pos)[None], axis=1), 12.0, 28.0)
    b = b * (1 - N.ss(cam.focal, 1500.0, 3000.0))                     # not under the long lens: they would be boulders
    ch, _ = material.tape("world/desert.py", A)
    cid = ch[(r * 409 + k) % len(ch)]
    keep = (b > 0.004) & (cid >= 0)
    col = SILVER[None] * b[keep, None] * 1.4
    vel = (wind * 6.0)
    return R.Glyphs(P[keep], 0.07 * scl[r][keep], col.astype(np.float32), np.ones(keep.sum(), np.float32),
                    np.full(keep.sum(), 0.4), cid[keep], vel=wind[None] * speed[keep, None])


AVALANCHE = 5.6                                         # the slip face lets go at 19.2 s in the film


@functools.lru_cache(maxsize=1)
def _slipface():
    """a slip face in view after the turn: the steepest lee slope 25-60 m ahead along the view at u = 5.6"""
    c = camera(AVALANCHE); fwd = c.basis()[2]; fwd = np.array([fwd[0], 0, fwd[2]]); fwd /= np.linalg.norm(fwd)
    best = None
    for d in np.linspace(90.0, 200.0, 56):
        for off in np.linspace(-30.0, 30.0, 13):
            p = c.pos + fwd * d + np.array([fwd[2], 0, -fwd[0]]) * off
            e = 0.5; hz = (ground_y(p[0], p[2] + e) - ground_y(p[0], p[2] - e)) / (2 * e)
            hx = (ground_y(p[0] + e, p[2]) - ground_y(p[0] - e, p[2])) / (2 * e)
            slope = np.hypot(hx, hz)
            if best is None or slope > best[0]: best = (slope, p[0], p[2], hx, hz)
    _, x, z, hx, hz = best
    down = -np.array([hx, 0.0, hz]) / max(np.hypot(hx, hz), 1e-6)
    return np.array([x, ground_y(x, z), z]), down


def avalanche(u, A):
    """the hero moment: a slip face lets go, and a sheet of sand-code pours down it, smoking"""
    a = u - AVALANCHE
    if a < 0 or a > 2.2: return None
    top, down = _slipface()
    across = np.array([down[2], 0.0, -down[0]])
    n_w, n_l = 140, 90
    i, j = np.meshgrid(np.arange(n_w), np.arange(n_l)); i, j = i.ravel(), j.ravel()
    w = (i / n_w - 0.5) * 40.0 * (0.5 + 0.5 * N.ss(a, 0.0, 0.6))
    front = 14.0 * a + 3.0 * a * a                                        # the front runs down, accelerating
    s = j / n_l * front - 0.4 * N.vnoise2(w / 3.0, np.full(len(w), 1.0), 1541) * front
    P = top[None] + down[None] * s[:, None] + across[None] * w[:, None]
    P[:, 1] = np.array([ground_y(x, z) for x, z in zip(P[:, 0], P[:, 2])]) + 0.12 + 0.6 * N.ss(s / max(front, 1e-3), 0.85, 1.0)
    tongue = 0.55 + 0.45 * N.vnoise2(w / 1.6, s / 3.0 - a * 2.0, 1542)            # it runs in tongues, not a sheet
    edge = 1 - N.ss(np.abs(w) / (20.0 * (0.6 + 0.4 * tongue)), 0.5, 1.0)
    life = N.ss(a, 0.0, 0.15) * (1 - N.ss(a, 1.3, 2.2)) * edge * N.ss(tongue, 0.35, 0.7)
    b = (0.25 + 0.9 * N.ss(s / max(front, 1e-3), 0.75, 1.0)) * life
    # a plume of dust thrown up at the running front
    dust = N.ss(s / max(front, 1e-3), 0.8, 1.0) * N.rand(len(s), 1543)
    P[:, 1] += 1.8 * dust * a * (0.5 + N.vnoise2(w / 2.0, np.full(len(w), a * 3.0), 1544))
    ch, _ = material.tape("world/desert.py", A)
    cid = ch[(i * 131 + j) % len(ch)]; keep = (cid >= 0) & (b > 0.01)
    col = (SAND * 2.6 + SILVER * 0.8)[None] * b[keep, None]
    return R.Glyphs(P[keep], np.full(keep.sum(), 0.30), col.astype(np.float32), np.ones(keep.sum(), np.float32),
                    np.full(keep.sum(), 0.5), cid[keep], vel=np.broadcast_to(down * (9.0 + 3.0 * a), (keep.sum(), 3)))


@functools.lru_cache(maxsize=1)
def scrub_slots():
    """dry scrub on the near sand: small tangles of twigs, each a little cluster of glyphs"""
    b = _base(); P = []
    for k in range(60):
        r = 6 + 70 * N.rand(60, 1551)[k] ** 1.5; a = np.radians(-30 + 140 * N.rand(60, 1552)[k])
        x, z = b[0] + r * np.sin(a), b[2] + r * np.cos(a); y = ground_y(x, z)
        for q in range(40):
            t = N.rand(40 * 60, 1553)[k * 40 + q]; ang = 6.28 * N.rand(40 * 60, 1554)[k * 40 + q]
            P.append((x + 0.5 * t * np.cos(ang), y + 0.45 * t * (1.2 - t), z + 0.5 * t * np.sin(ang)))
    return np.array(P)


def scrub_glyphs(A):
    P = scrub_slots()
    ch, _ = material.stream("world/desert.py", A)
    return R.Glyphs(P, np.full(len(P), 0.05), np.broadcast_to(np.array([0.004, 0.0035, 0.006], np.float32), P.shape),
                    np.ones(len(P), np.float32), np.full(len(P), 0.9), ch[(np.arange(len(P)) * 11) % len(ch)])


def lens_streams(u, cam, A, amount):
    """at the end the wind blows sand right past the lens: streams across the frame, close and fast"""
    if amount <= 0: return None
    n, nslot = 520, 70
    B = cam.basis(); c = np.asarray(cam.pos)
    k = np.tile(np.arange(nslot), n); r = np.repeat(np.arange(n), nslot)
    depth = 0.4 + 5.0 * N.rand(n, 1531) ** 1.5
    yoff = (N.rand(n, 1532) - 0.5) * 2.2 * depth
    em = 0.006 + 0.006 * N.rand(n, 1533)
    s = np.mod(k * 0.6 * em[r] + (7.0 + 3 * N.rand(n, 1534))[r] * u, nslot * 0.6 * em[r] * 4) - 1.3 * depth[r]
    wav = 0.08 * depth[r] * np.sin(s * 1.3 + r)
    P = c[None] + B[2][None] * depth[r, None] + B[0][None] * s[:, None] + B[1][None] * (yoff[r] + wav)[:, None]
    ch, _ = material.tape("world/desert.py", A)
    cid = ch[(r * 677 + k) % len(ch)]
    keep = (cid >= 0) & (N.rand(n, 1535)[r] < amount)
    col = SILVER[None] * 2.0 * np.ones((keep.sum(), 1))
    return R.Glyphs(P[keep], em[r][keep], col.astype(np.float32), np.ones(keep.sum(), np.float32), np.full(keep.sum(), 0.5), cid[keep],
                    vel=np.broadcast_to(B[0] * 8.0, (keep.sum(), 3)))


METEORS = (4.55, 6.35)                                 # 17.95 s and 19.75 s in the film


def meteor(u, A):
    """falling stars: lines of code burning across the Milky Way, with long fading trails"""
    t0 = next((m for m in METEORS if m < u < m + 0.9), None)
    if t0 is None: return None
    second = t0 != METEORS[0]
    k = np.arange(48)
    a = (u - t0) / 0.9
    F = np.array([0.629, 0.342, 0.698]); Rt = np.array([0.766, 0.0, -0.643]); Up = np.cross(F, Rt) * -1
    d0 = F - 0.22 * Rt + 0.38 * Up; d1 = F + 0.30 * Rt - 0.02 * Up
    if second: F2 = camera(t0 + 0.4).basis(); d0 = F2[2] + 0.25 * F2[0] - 0.35 * F2[1]; d1 = F2[2] - 0.2 * F2[0] - 0.05 * F2[1]
    head = d0 * (1 - a) + d1 * a; head /= np.linalg.norm(head)
    trail = d1 - d0; trail /= np.linalg.norm(trail)
    D = head[None] - trail[None] * (k * 0.0035)[:, None]
    D /= np.linalg.norm(D, axis=1, keepdims=True)
    P = D * 1e7
    life = np.sin(np.pi * a) ** 0.7
    b = 25.0 * np.exp(-k / 14.0) * life
    ch, _ = material.tape("world/desert.py", A)
    col = np.stack([b * 0.85, b * 0.95, b * 1.0], -1)
    return R.Glyphs(P, np.full(48, 1e7 * 4.5 / 1050.0), col.astype(np.float32), np.ones(48, np.float32), np.full(48, 0.8),
                    ch[(k + 5000) % len(ch)], vel=np.broadcast_to(trail * 1e7 * 0.9, (48, 3)))


def shimmer(img, u, cam):
    """the air over the sand still holds the day's heat: a band of haze along the horizon, and the rows near it
    wavering"""
    hy = float(cam.project(np.asarray(cam.pos)[None] + np.array([[np.sin(np.radians(cam.yaw)) * 1e6, 0.0, np.cos(np.radians(cam.yaw)) * 1e6]]))[1][0])
    if not (-200 < hy < S.H + 200): return img
    ys = np.arange(S.H, dtype=np.float32)[:, None]; xs = np.arange(S.W, dtype=np.float32)[None, :]
    band = np.exp(-((ys - hy) / 26.0) ** 2)
    dx = 1.6 * band * np.sin(xs / 23.0 + u * 7.0 + ys * 0.9)
    dy = 1.2 * band * np.sin(xs / 41.0 - u * 5.0 + ys * 0.37)
    out = cv2.remap(img, (xs + dx).astype(np.float32), (ys + dy).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    haze = np.exp(-((ys - hy + 8) / 45.0) ** 2)[..., None] * (S.lin("#3a3f8c") * 0.05 + SAND * 0.012)[None, None]
    return out + haze


def depth_fn(o, D):
    return dunes().depth(o, D, 20000.0)


def hdr(u):
    A = atl()
    cam, cam0, cam1 = cams(u)
    LP, LPhi = moon_light(u)
    T_air, L_air = C.air(cam, depth_fn, (LP, LPhi * 0.07), None, None, DENS, 1.0, 0.7, INDIGO)
    img = C.background(SKY_TOP, SKY_BOT)
    buf = R.new_buffer()
    stars, milky = sky.glyphs(u + 20.0, A, cam)
    tw = 1 + 0.45 * N.vnoise2(np.arange(stars.n) * 0.71, np.full(stars.n, u * 6.0), 1561)          # the desert air: stars twinkle
    stars.color = stars.color * (2.2 * tw)[:, None].astype(np.float32)
    R.draw(buf, R.project(stars, cam, cam0, cam1, A), A)
    m = meteor(u, A)
    if m is not None: R.draw(buf, R.project(m, cam, cam0, cam1, A), A, max_sub=48)
    img = img + buf[..., :3]
    buf[:] = 0                                                   # the Milky Way: its glyphs, as a soft glowing band
    milky.color = milky.color * 26.0
    R.draw(buf, R.project(milky, cam, cam0, cam1, A), A)
    mw = buf[..., :3]
    img = img + 0.25 * mw + 0.6 * cv2.GaussianBlur(mw, (0, 0), 3.0) + 0.6 * cv2.GaussianBlur(mw, (0, 0), 12.0)
    buf[:] = 0
    R.draw(buf, R.project(moon_glyphs(A), cam, cam0, cam1, A), A)
    moon = buf[..., :3].copy()
    soft = max(2.5, cam.focal / 3000.0)                          # the moon's face: soft and luminous, its letters faint
    img = img + 0.25 * moon + 1.6 * cv2.GaussianBlur(moon, (0, 0), soft) + 0.6 * C.glow(moon, 1.0, 0.12)
    g = sand_glyphs(u, A); dist = sand_rows()["dist"]
    tele = float(N.ss(cam.focal, 2500.0, 6000.0))
    if tele > 0:                                                 # under the long lens the fine ridge replaces the coarse one
        g.alpha = (g.alpha * np.where(dist > 240.0, 1 - tele, 1.0)).astype(np.float32)
    for b in range(len(BANDS_D) - 2, -1, -1):
        buf[:] = 0
        sel = (dist >= BANDS_D[b]) & (dist < BANDS_D[b + 1])
        R.draw(buf, Fm.nearest_wins(R.project(g.take(sel), cam, cam0, cam1, A)), A)
        img = C.solid(img, buf, 1.6, 6.0)
        if b == 1:
            if tele > 0:                                         # the long lens sees the ridge in finer letters
                gr, _ = dune_glyphs(u, A, ridge()); gr.alpha = gr.alpha * tele
                buf[:] = 0
                R.draw(buf, R.project(gr, cam, cam0, cam1, A), A)
                img = C.solid(img, buf, 1.2, 9.0)
            buf[:] = 0                                           # the caravan walks the ridge
            R.draw(buf, R.project(caravan_glyphs(u, A), cam, cam0, cam1, A), A)
            img = C.solid(img, buf, 1.2, 14.0)
    buf[:] = 0
    R.draw(buf, R.project(scrub_glyphs(A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.8, 6.0)
    img = img * T_air + L_air
    img = shimmer(img, u, cam)
    for gl in (stream_glyphs(u, cam, A), avalanche(u, A), lens_streams(u, cam, A, float(N.sss(u, 6.4, 7.4)))):
        if gl is None: continue
        buf[:] = 0
        s = R.project(gl, cam, cam0, cam1, A, near=0.1)
        s.soft = (1.0 + np.clip(1.2 / np.maximum(s.z, 0.1) - 0.3, 0, 6)).astype(np.float32)
        R.draw(buf, s, A, max_sub=24)
        img = img + buf[..., :3] + 0.5 * cv2.GaussianBlur(buf[..., :3], (0, 0), 3.0)
    return img
