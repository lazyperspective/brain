"""film.py -- one frame of SOURCE II: MACHINE from nothing but its time t.

shot.camera(t) places the lens, movement.arrays(t) sets every wheel at its angle across the shutter, studio.lights(t)
hangs the lights, tracer.render() traces one ray per pixel into a linear HDR image with depth and coverage, and
lens.finish() develops it: depth of field with oval bokeh, halation, bloom, anamorphic streaks, chromatic aberration,
an ACES-like filmic curve and grain.
"""
import os, time
import numpy as np
from . import corpus, glyphs, movement, studio, tracer as T
from .camera import W, H, FPS

SHUTTER = 0.25 / FPS                     # a 90-degree shutter: crisp, commercial motion
KMAX = 24                                # most instants sampled across the shutter for a fast part
PROFILE = {}


def bboxes(cam, PF, ANG, PT, order):
    """each part's screen box (px), from its bounding cylinder, so the tracer skips parts a pixel cannot see"""
    n = len(PF); BB = np.zeros((n, 4))
    a = np.linspace(0, 2 * np.pi, 33)[:-1]
    for i in range(n):
        cx, cy, zt, th, rb = PF[i, T.CX], PF[i, T.CY], PF[i, T.ZT], PF[i, T.THK], PF[i, T.RB]
        if PT[i] == T.PLATE: zb = zt
        else: zb = zt - th
        P = np.concatenate([np.stack([cx + rb * np.cos(a), cy + rb * np.sin(a), np.full_like(a, z)], -1) for z in (zt, zb)])
        x, y, z = cam.project(P)
        if (z <= 1e-3).any():
            BB[i] = [-1e9, -1e9, 1e9, 1e9]; continue
        m = 6
        BB[i] = [x.min() - m, y.min() - m, x.max() + m, y.max() + m]
    return BB


def trace(t, cam, flare=None, refine=True, rot=0.0, cam_el=40.0, cam_az=0.0):
    c = corpus.load(); A = glyphs.load()
    PT, PF, PI, ANG, order, eng, OCC = movement.arrays(t, SHUTTER)
    LF = studio.lights(t, flare, rot, cam_el, cam_az)
    BB = bboxes(cam, PF, ANG, PT, order)
    w, h = cam.w, cam.h
    rgb = np.zeros((h, w, 3), np.float32); depth = np.zeros((h, w), np.float32); alpha = np.zeros((h, w), np.float32)
    t0 = time.perf_counter()
    args = (w, h, cam.array(), order, OCC, BB, PT, PF, PI, ANG, LF, A.sd, A.gx, A.gy, c.ids, c.caps, eng, KMAX)
    T.render(*args, rgb, depth, alpha)
    t1 = time.perf_counter()
    if refine:
        pix = detail(rgb, alpha)
        if len(pix): T.refine(pix, *args[:-1], max(KMAX // 3, 4), rgb, alpha)
        PROFILE["refined"] = len(pix) / (w * h)
    PROFILE["trace"] = t1 - t0; PROFILE["refine"] = time.perf_counter() - t1
    return rgb, depth, alpha


def detail(rgb, alpha, thresh=0.045):
    """pixels whose first sample disagrees with a neighbour by more than a hair (in a perceptual, compressed scale):
    edges, glints, letters smaller than a pixel.  These get four more samples."""
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    v = lum / (lum + 0.25) + 0.5 * alpha
    d = np.zeros_like(v)
    for ax in (0, 1):
        g = np.abs(np.diff(v, axis=ax))
        if ax == 0: d[1:] = np.maximum(d[1:], g); d[:-1] = np.maximum(d[:-1], g)
        else: d[:, 1:] = np.maximum(d[:, 1:], g); d[:, :-1] = np.maximum(d[:, :-1], g)
    return np.nonzero(d.ravel() > thresh)[0].astype(np.int64)


def frame(t, scale=1.0, refine=True):
    """the finished picture at time t, uint8 (H, W, 3)"""
    from . import shot, lens
    cam = shot.camera(t, scale)
    rgb, depth, alpha = trace(t, cam, flare=shot.flare(t), refine=refine, rot=shot.studio_turn(t), cam_el=shot.rig(t)["el"],
                              cam_az=shot.rig(t)["az"])
    t0 = time.perf_counter()
    img = lens.finish(rgb, depth, alpha, cam, seed=int(round(t * FPS)) + 1, exposure=shot.exposure(t),
                      aperture=cam.aperture * scale ** 0, focus=cam.focus)
    PROFILE["post"] = time.perf_counter() - t0
    return img
