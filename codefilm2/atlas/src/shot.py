"""shot.py -- SOURCE II: ATLAS, the look test.  One shot, five seconds: the northern lights over a fjord, all of it code.

frame(t) builds the world at time t and photographs it:

  1. the sky        stars, the Milky Way and the aurora's curtains, drawn as light (additive); the aurora's own glow
  2. the reflection the same world mirrored in the water plane and drawn again at half resolution, then seen through
                    the moving water: each pixel is displaced by the slope of the waves under it, softened where the
                    waves are finer than the pixel, and weighted by Fresnel (dark looking down, a mirror at the horizon)
  3. the ripples    rows of code lying on the water, catching the reflection where they tilt toward it
  4. the land       four depth layers of typeset mountain, far to near, each occluding what is behind it by its own
                    ink, lit by the aurora (light.irradiance) and the cabin's window
  5. the cabin
  6. the air        mist and haze per pixel: transmittance to whatever the ray meets, and in-scattered aurora light
  7. the mist       slow wisps of faint code over the water, lit by the same light
  8. the snow       flakes near the lens: sharp in the focal plane, oval bokeh before and behind it, streaked by motion
  9. the lens       bloom, halation, anamorphic streaks, aberration, vignette, ACES, grain (engine/lens.py)
"""
import functools
import numpy as np
import cv2
from .engine import style as S, material, atlas, raster as R, light, lens, noise as N
from .world import path, sky, aurora, terrain, water, cabin, snow, mist

EXPOSURE = 1.75
LAMP = np.array([cabin.WINDOW[0], cabin.WINDOW[1], cabin.WINDOW[2]])
LAMP_PHI = S.WINDOW * 2500.0                      # the window's radiant power, in the same units as the clusters
LIGHT_GAIN = 1.5                                   # how much of the aurora's light reaches the air
SKYFILL = S.SKYFILL
LAND_GAIN = 3.0                                    # and the land (snow is a far better reflector than mist)


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def cams(t):
    dt = 0.5 * S.SHUTTER / S.FPS
    return path.camera(t), path.camera(t - dt), path.camera(t + dt)


def background():
    y = np.linspace(0, 1, S.H, dtype=np.float32)[:, None, None]
    return np.broadcast_to(S.NIGHT_TOP * (1 - y) + S.NIGHT_BOTTOM * y, (S.H, S.W, 3)).astype(np.float32).copy()


def add(buf):
    return buf[..., :3]


def solid(img, buf, sigma, gain):
    """composite a solid layer: its letters where they are, and their blurred ink as an occluder behind them"""
    cov = buf[..., 4]
    ink = buf[..., :3] / np.maximum(buf[..., 3:4], 1e-8) * np.minimum(cov, 1.0)[..., None]
    occ = np.clip(cv2.GaussianBlur(cov, (0, 0), sigma) * gain, 0, 1)[..., None]
    occ = np.maximum(occ, np.minimum(cov, 1.0)[..., None])
    return img * (1 - occ) + ink


def land_glyphs(t, lights, A):
    L = terrain.land(); sf = terrain.surface(); ch, cl = terrain.text(A)
    LP, LPhi = lights
    E = light.irradiance(L["P"], L["nrm"], L["hor"], LP, LPhi * LAND_GAIN, LAMP, LAMP_PHI, cabin.FRONT)
    # snow is white: the curtains' hue survives only on the faces they shine on, and only as a tint
    El = E.mean(1, keepdims=True); E = El + 0.6 * (E - El)
    # the rest of the night sky (stars, airglow, the scattered glow of the whole display) lights every face it can
    # see with a cool blue-white: the light that makes snow read as snow on a winter night
    d = LP - np.asarray(path.camera(t).pos); r2 = (d ** 2).sum(1)
    E_up = (LPhi * LAND_GAIN * (np.clip(d[:, 1] / np.sqrt(r2), 0, 1) / r2)[:, None]).sum(0)
    ny = L["nrm"][:, 1:2]
    amb = 0.45 * E_up.mean() * SKYFILL[None] * (0.3 + 0.7 * ny) + np.array([0.0010, 0.0014, 0.0032], np.float32)[None]
    rad = sf["albedo"] * (E + amb) / np.pi
    syn = material.syntax_rgb()[cl]
    rad = rad * (0.82 + 0.18 * syn / syn.mean(1, keepdims=True))             # a whisper of syntax colour
    lum = rad.mean(1)
    wgt = 0.08 + 0.85 * N.ss(np.log10(np.maximum(lum, 1e-6)), -3.2, -1.0)   # weight is the brush: light is heavy
    return R.Glyphs(L["P"], L["em"], rad * 3.2, np.ones(len(lum), np.float32), wgt, ch,
                    roll=terrain.fall(path.camera(t))), L["band"]


def draw_world(img, t, cam, cam0, cam1, A, parts, scale=1.0, mirror=False):
    """sky (additive) then the land's layers, far to near, then the cabin.  Returns the image and the aurora layer."""
    sky_g, aur_g, land_g, band, cab_g = parts
    f = (lambda g: g.mirrored()) if mirror else (lambda g: g)
    buf = R.new_buffer(scale)
    for g in sky_g:
        R.draw(buf, R.project(f(g), cam, cam0, cam1, A, scale), A)
    stars = buf[..., :3].copy()
    buf[:] = 0
    for g in aur_g:
        R.draw(buf, R.project(f(g), cam, cam0, cam1, A, scale), A)
    aur = buf[..., :3].copy()
    small = cv2.resize(aur, (aur.shape[1] // 4, aur.shape[0] // 4), interpolation=cv2.INTER_AREA)
    wide = cv2.resize(cv2.GaussianBlur(small, (0, 0), 12.0 * scale), (aur.shape[1], aur.shape[0]), interpolation=cv2.INTER_LINEAR)
    glow = 0.55 * cv2.GaussianBlur(aur, (0, 0), 2.5 * scale) + 0.38 * cv2.GaussianBlur(aur, (0, 0), 10.0 * scale) + 0.07 * wide
    img = img + stars + 0.75 * aur + 1.0 * glow
    for b in (3, 2, 1, 0):
        buf[:] = 0
        s = R.project(f(land_g.take(band == b)), cam, cam0, cam1, A, scale)
        R.draw(buf, s, A)
        em = terrain.BANDS[b][2] * scale
        img = solid(img, buf, max(0.55 * em, 0.8), 9.0)
    if cab_g is not None:
        buf[:] = 0
        R.draw(buf, R.project(f(cab_g), cam, cam0, cam1, A, scale), A)
        img = solid(img, buf, 0.8 * scale, 6.0)
    return img, aur


def frame(t, k=None, look=None, raw=False):
    A = atl()
    cam, cam0, cam1 = cams(t)
    aur_g, lights = aurora.glyphs(t, A)
    sky_g = sky.glyphs(t, A, cam)
    land_g, band = land_glyphs(t, lights, A)
    cab_g = cabin.glyphs(t, A, (lights[0], lights[1] * LAND_GAIN), LAMP_PHI)
    parts = (sky_g, aur_g, land_g, band, cab_g)
    T_air, L_air = air_maps(t, cam, lights)
    # ---- the reflection: the world mirrored in y = 0, at half resolution, seen through the same air
    ref, _ = draw_world(np.zeros((S.H // 2, S.W // 2, 3), np.float32), t, cam, cam0, cam1, A, parts, 0.5, mirror=True)
    ref = reflected_air(ref, cam, T_air, L_air)
    img = background()
    img = water.reflect(img, ref, t, cam)
    img = water.draw_ripples(img, t, cam, cam0, cam1, A, ref)
    img, aur = draw_world(img, t, cam, cam0, cam1, A, parts, 1.0)
    # ---- the air
    img = img * T_air + L_air
    img = mist.draw(img, t, cam, cam0, cam1, A, lights)
    img = snow.draw(img, t, cam, cam0, cam1, A, lights)
    if raw: return img
    return lens.finish(img, k if k is not None else int(round(t * S.FPS)), EXPOSURE, look)


def desaturate(c, k):
    """keep only (1 - k) of a light's hue, the rest goes to the cool blue-white of the night air; warm lamp light
    (red above green) keeps its colour, so the cabin stays the one warm thing in the frame"""
    lum = c.mean(-1, keepdims=True)
    warm = np.clip((c[..., :1] - c[..., 1:2]) / np.maximum(lum, 1e-9), 0, 1)
    kk = k * (1 - warm)
    return c * (1 - kk) + lum * SKYFILL * kk


def reflected_air(ref, cam, T_air, L_air):
    """the air seen in the mirror: each reflected ray passes through the same air as the ray toward its mirror image"""
    h, w = ref.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w]
    D = cam.rays((xs.ravel() + 0.5) * 2, (ys.ravel() + 0.5) * 2)
    D[:, 1] = np.abs(D[:, 1])
    sx, sy, _ = cam.project(np.asarray(cam.pos) + D * 1e6)
    mx = np.clip(sx, 0, S.W - 1).astype(np.float32).reshape(h, w); my = np.clip(sy, 0, S.H - 1).astype(np.float32).reshape(h, w)
    T = cv2.remap(np.ascontiguousarray(T_air[..., 0]), mx, my, cv2.INTER_LINEAR)[..., None]
    L = cv2.remap(L_air, mx, my, cv2.INTER_LINEAR)
    return ref * T + L


def air_maps(t, cam, lights, q=4):
    """transmittance and in-scattering per pixel, at quarter resolution (the mist is soft)"""
    fine, coarse = terrain.grids()
    h, w = S.H // q, S.W // q
    ys, xs = np.mgrid[0:h, 0:w]
    D = cam.rays((xs.ravel() + 0.5) * q, (ys.ravel() + 0.5) * q)
    o = np.asarray(cam.pos, np.float64)
    depth = terrain._march_many(fine, coarse, o, D, np.full(len(D), 0.3), 40000.0)
    wd = np.where(D[:, 1] < 0, o[1] / np.maximum(-D[:, 1], 1e-9), -1.0)      # the water plane
    depth = np.where(depth == -2.0, wd, depth)
    T, L = light.inscatter(o, D, depth, lights[0], lights[1] * LIGHT_GAIN, LAMP, LAMP_PHI)
    L = desaturate(L, 0.6)
    T = cv2.resize(T.reshape(h, w), (S.W, S.H), interpolation=cv2.INTER_LINEAR)[..., None]
    L = cv2.resize(L.reshape(h, w, 3), (S.W, S.H), interpolation=cv2.INTER_LINEAR)
    return T, L
