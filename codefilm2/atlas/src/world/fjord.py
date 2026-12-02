"""fjord.py -- THE FJORD (0 to 7 s, and the film's last second and a half): the northern lights over a fjord.

The look test, now the film's first and last place.  hdr(t) builds the world at fjord time t and photographs it:

  1. the sky        stars, the Milky Way and the aurora's curtains, drawn as light; the aurora's own glow
  2. the reflection the same world mirrored in the water plane at half resolution, seen through the moving water
                    (each pixel displaced by the slope of the waves under it) and weighted by Fresnel
  3. the ripples    rows of code lying on the water, catching the reflection where they tilt toward it
  4. the land       four depth layers of typeset mountain, far to near, each occluding what is behind it by its own
                    ink, lit by the aurora (light.irradiance) and the cabin's window
  5. the cabin
  6. the air        mist and haze per pixel, in-scattered aurora light; the same air in the mirror
  7. the mist and the snow, and from 5.6 s the rain: the corona's rays stream down at us and become rain
Fjord time runs from -1.35 s (the film's closing descent, see path.py) to 7 s.
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, light, noise as N, compose as C
from . import path, sky, aurora, terrain, water, cabin, snow, mist, rain

LAMP = np.array([cabin.WINDOW[0], cabin.WINDOW[1], cabin.WINDOW[2]])
LAMP_PHI = S.WINDOW * 2500.0                      # the window's radiant power, in the same units as the clusters
LIGHT_GAIN = 1.5                                   # how much of the aurora's light reaches the air
LAND_GAIN = 3.0                                    # and the land (snow is a far better reflector than mist)
DENS = (0.00045, 26.0, 0.000022, 900.0)            # mist on the water, haze in the valley
LOOK = dict(exposure=2.0)


def look(t):
    """the opening is brighter (the eye has not yet adjusted to the night), settling as the corona rises"""
    return dict(exposure=2.0 + 0.9 * (1 - float(N.sss(abs(t) if t > 0 else 0.0, 1.0, 3.5))))


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def cams(t):
    dt = 0.5 * S.SHUTTER / S.FPS
    return path.camera(t), path.camera(t - dt), path.camera(t + dt)


def land_glyphs(t, lights, A):
    L = terrain.land(); sf = terrain.surface(); ch, cl = terrain.text(A)
    LP, LPhi = lights
    E = light.irradiance(L["P"], L["nrm"], L["hor"], LP, LPhi * LAND_GAIN, LAMP, LAMP_PHI, cabin.FRONT)
    # snow is white: the curtains' hue survives only on the faces they shine on, and only as a tint
    El = E.mean(1, keepdims=True); E = El + 0.6 * (E - El)
    # the rest of the night sky lights every face it can see with a cool blue-white
    d = LP - np.asarray(path.camera(t).pos); r2 = (d ** 2).sum(1)
    E_up = (LPhi * LAND_GAIN * (np.clip(d[:, 1] / np.sqrt(r2), 0, 1) / r2)[:, None]).sum(0)
    ny = L["nrm"][:, 1:2]
    amb = 0.45 * E_up.mean() * S.SKYFILL[None] * (0.3 + 0.7 * ny) + np.array([0.0016, 0.0022, 0.0045], np.float32)[None]
    rad = sf["albedo"] * (E + amb) / np.pi
    syn = material.syntax_rgb()[cl]
    rad = rad * (0.82 + 0.18 * syn / syn.mean(1, keepdims=True))             # a whisper of syntax colour
    lum = rad.mean(1)
    wgt = 0.08 + 0.85 * N.ss(np.log10(np.maximum(lum, 1e-6)), -3.2, -1.0)   # weight is the brush: light is heavy
    return R.Glyphs(L["P"], L["em"], rad * 3.2, np.ones(len(lum), np.float32), wgt, ch,
                    roll=terrain.fall(path.camera(t))), L["band"]


def draw_world(img, t, cam, cam0, cam1, A, parts, scale=1.0, mirror=False):
    """sky (additive) then the land's layers, far to near, then the cabin"""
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
    img = img + stars + 0.75 * aur + C.glow(aur, scale)
    for b in (3, 2, 1, 0):
        buf[:] = 0
        R.draw(buf, R.project(f(land_g.take(band == b)), cam, cam0, cam1, A, scale), A)
        em = terrain.BANDS[b][2] * scale
        img = C.solid(img, buf, max(0.55 * em, 0.8), 9.0)
    if cab_g is not None:
        buf[:] = 0
        R.draw(buf, R.project(f(cab_g), cam, cam0, cam1, A, scale), A)
        img = C.solid(img, buf, 0.8 * scale, 6.0)
    return img


def depth_fn(o, D):
    fine, coarse = terrain.grids()
    d = terrain._march_many(fine, coarse, o, D, np.full(len(D), 0.3), 40000.0)
    wd = np.where(D[:, 1] < 0, o[1] / np.maximum(-D[:, 1], 1e-9), -1.0)      # the water plane
    return np.where(d == -2.0, wd, d)


def hdr(t):
    """the fjord at fjord time t, as linear light"""
    A = atl()
    cam, cam0, cam1 = cams(t)
    aur_g, lights = aurora.glyphs(t, A)
    sky_g = sky.glyphs(t, A, cam)
    land_g, band = land_glyphs(t, lights, A)
    cab_g = cabin.glyphs(t, A, (lights[0], lights[1] * LAND_GAIN), LAMP_PHI)
    parts = (sky_g, aur_g, land_g, band, cab_g)
    T_air, L_air = C.air(cam, depth_fn, lights, LAMP[None], LAMP_PHI[None], DENS, LIGHT_GAIN, 0.6)
    ref = draw_world(np.zeros((S.H // 2, S.W // 2, 3), np.float32), t, cam, cam0, cam1, A, parts, 0.5, mirror=True)
    ref = C.mirror_air(ref, cam, T_air, L_air)
    img = C.background(S.NIGHT_TOP, S.NIGHT_BOTTOM)
    img = water.reflect(img, ref, t, cam)
    img = water.draw_ripples(img, t, cam, cam0, cam1, A, ref)
    img = draw_world(img, t, cam, cam0, cam1, A, parts, 1.0)
    img = img * T_air + L_air
    img = mist.draw(img, t, cam, cam0, cam1, A, lights)
    img = snow.draw(img, t, cam, cam0, cam1, A, lights)
    # the corona's rays come down to us as rain: drops lit by the curtains overhead, catching more light as they near
    k = N.sss(t, 5.4, 6.8)
    if k > 0:
        g = rain.glyphs(t, cam, A, (np.zeros((0, 3)), np.zeros((0, 3))), amount=float(k),
                        glow=float(k) * np.array([0.10, 0.55, 0.38]) * (1 + 1.5 * N.ss(t, 6.2, 7.0)))
        if g is not None:
            buf = R.new_buffer()
            s = R.project(g, cam, cam0, cam1, A, near=0.15)
            s.soft = (1.0 + np.clip(1.6 / np.maximum(s.z, 0.1) - 0.5, 0, 6)).astype(np.float32)
            R.draw(buf, s, A, max_sub=24)
            img = img + buf[..., :3] + 0.6 * cv2.GaussianBlur(buf[..., :3], (0, 0), 3.0)
    return img
