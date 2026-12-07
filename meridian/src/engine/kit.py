"""kit.py -- small tools every world uses: the atlas, the shutter's three cameras, choosing the typeset glyphs a
camera can see, the characters of a world's own source, light-is-heavy weights, and the hero lines.
"""
import functools
import numpy as np
from . import style as S, material, atlas, noise as N
from .raster import Glyphs


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def shutter(camera_fn, t):
    """the camera at t and at the shutter's opening and closing (for motion blur)"""
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera_fn(t), camera_fn(t - dt), camera_fn(t + dt)


def select(T, cam, lo=0.42, hi=2.3, margin=0.08):
    """indices of the typeset glyphs (dict from typeset) inside the frame and inside their level-of-detail window"""
    sx, sy, z = cam.project(T["P"], 1.0)
    zz = np.maximum(z, 1e-4)
    r = cam.focal * T["em"] / zz / np.maximum(T["target"], 1e-6)
    mx, my = S.W0 * margin, S.H0 * margin
    k = (z > 0.04) & (r > lo) & (r < hi) & (sx > -mx) & (sx < S.W0 + mx) & (sy > -my) & (sy < S.H0 + my)
    return np.nonzero(k)[0]


_TEXT = {}
def text(T, key, name):
    """each typeset row is a run of the world's own file: character ids per glyph, and syntax classes"""
    if key not in _TEXT:
        ch, cl = material.stream(name, atl())
        k = (T["row"].astype(np.int64) * 977 + T["col"]) % len(ch)
        _TEXT[key] = (ch[k], cl[k])
    return _TEXT[key]


def weight(lum, lo=-2.5, hi=0.3, w0=0.1, w1=0.92):
    """light is heavy: ExtraLight in the shadows, ExtraBold in the highlights"""
    return (w0 + (w1 - w0) * N.ss(np.log10(np.maximum(lum, 1e-7)), lo, hi)).astype(np.float32)


def syntax_tint(cl, amount=0.18):
    """a whisper of each glyph's syntax colour (unit mean), so it is always visibly code"""
    syn = material.syntax_rgb()[cl]
    return (1 - amount) + amount * syn / syn.mean(1, keepdims=True)


def hero(name, contains, centre, u, v, em, color, weight_=0.75, glow=None):
    """a line of a world's own source set in the world at `centre` (its middle), baseline u, down v, em in metres:
    the line the camera comes close enough to read"""
    A = atl()
    ids, cl, body = material.line(name, contains, A)
    n = len(ids)
    u = np.asarray(u, float); v = np.asarray(v, float); u /= np.linalg.norm(u); v /= np.linalg.norm(v)
    off = (np.arange(n) - (n - 1) / 2) * S.ADVANCE * em
    P = np.asarray(centre, float)[None] + off[:, None] * u[None]
    keep = ids >= 0
    col = np.broadcast_to(np.asarray(color, np.float32), (n, 3)) * syntax_tint(cl, 0.25)
    nrm = np.cross(u, v); nrm /= np.linalg.norm(nrm)
    g = Glyphs(P[keep], np.full(keep.sum(), em), col[keep].astype(np.float32), np.ones(keep.sum(), np.float32),
               np.full(keep.sum(), weight_, np.float32), ids[keep], mode=2, u=np.tile(u, (keep.sum(), 1)),
               v=np.tile(v, (keep.sum(), 1)), nrm=np.tile(nrm, (keep.sum(), 1)))
    g.text = body
    return g


def sample(img, x, y):
    """bilinear samples of img at many points (laid out as a 2D map, as OpenCV wants)"""
    import cv2
    n = len(x); w = 1024; h = (n + w - 1) // w
    mx = np.full(h * w, -10, np.float32); my = np.full(h * w, -10, np.float32); mx[:n] = x; my[:n] = y
    out = cv2.remap(img, mx.reshape(h, w), my.reshape(h, w), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out.reshape(h * w, -1)[:n]


def surface(T, idx, rad, key, name, alpha=1.0, wlo=-2.4, whi=0.3, tint=0.15, P=None):
    """the typeset glyphs idx of a world, given their radiance: characters from the world's own file, a whisper of
    syntax colour, light-is-heavy weights, lying in their surface"""
    ch, cl = text(T, key, name)
    rad = rad * syntax_tint(cl[idx], tint)
    return Glyphs(T["P"][idx] if P is None else P, T["em"][idx], rad.astype(np.float32), alpha,
                  weight(rad.mean(1), wlo, whi), ch[idx], mode=2, u=T["U"][idx], v=T["V"][idx], nrm=T["N"][idx],
                  target=T["target"][idx])


def lit(Nn, L, vis=1.0):
    """the cosine law toward a unit light direction, with a shadow factor"""
    return np.clip(Nn @ np.asarray(L, np.float64), 0, 1) * vis


def fade(g, t, tc, half, ramp=0.6):
    """a hero set faded in and out over `ramp` seconds at the ends of its window |t - tc| < half (no pops)"""
    if g is None: return None
    k = float(N.ss(half - abs(t - tc), 0.0, ramp))
    g = g.take(np.arange(g.n))                       # a copy: hero sets are often cached
    g.color = (g.color * k).astype(np.float32); g.alpha = (np.asarray(g.alpha) * k).astype(np.float32)
    return g
