"""lens.py -- the glass and the film stock: everything between the light leaving the movement and the frame.

All of it works on the tracer's linear HDR image, so a specular glint ten times brighter than white stays ten times
brighter until the very end and every effect below is derived from the glyphs' own light:

  depth of field   a thin lens: each pixel's circle of confusion from its depth, the frame split into depth layers,
                   each layer convolved with an anamorphic (taller than wide), creamy, softly-edged oval aperture and
                   composited back to front, so out-of-focus foreground glyphs veil what is behind them and a hot
                   highlight becomes a bright oval of bokeh
  halation         the red-orange glow film gets around hot edges, from light scattering off the film base
  bloom            a wide, faint veil from the brightest highlights
  streaks          anamorphic flares: horizontal blue lines through every hot specular
  aberration       lateral chromatic aberration, red out and blue in, growing toward the corners
  grade            exposure, a gentle teal-and-gold split, the ACES RRT+ODT fit (highlights desaturate and roll off;
                   the curve is scaled so that nothing ever reaches code value 255), sRGB
  grain            fine, luminance-weighted film grain, a fixed pattern per frame
"""
import math
import numpy as np
import cv2

cv2.setNumThreads(2)
BINS = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0]           # CoC radii (px) of the depth layers
OVAL = 1.35                                                     # anamorphic bokeh: taller than wide


def _kernel(r):
    """a creamy oval aperture of radius r (px): flat, a touch brighter toward the centre, soft at the rim"""
    ry, rx = r * OVAL ** 0.5, r / OVAL ** 0.5
    hy, hx = int(math.ceil(ry + 1)), int(math.ceil(rx + 1))
    y, x = np.mgrid[-hy:hy + 1, -hx:hx + 1].astype(np.float32)
    d = np.sqrt((x / max(rx, 0.5)) ** 2 + (y / max(ry, 0.5)) ** 2)
    edge = 1.0 / max(min(rx, ry), 0.5)
    k = np.clip((1.0 - d) / edge + 0.5, 0, 1) * (1.0 - 0.18 * np.minimum(d, 1) ** 2)
    return k / k.sum()


_K = {}
def kernel(r):
    if r not in _K: _K[r] = _kernel(r)
    return _K[r]


def _blur_layer(img4, r):
    """convolve a premultiplied RGBA layer with the aperture of radius r, at reduced resolution for big radii"""
    s = 1 if r < 12 else (2 if r < 40 else 4)
    if s > 1:
        h, w = img4.shape[:2]
        small = cv2.resize(img4, (w // s, h // s), interpolation=cv2.INTER_AREA)
        out = cv2.filter2D(small, -1, kernel(r / s), borderType=cv2.BORDER_REPLICATE)
        return cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    return cv2.filter2D(img4, -1, kernel(r), borderType=cv2.BORDER_REPLICATE)


def defocus(rgb, depth, alpha, focus, aperture, fpx):
    """thin-lens depth of field.  aperture is the entrance pupil diameter in world mm."""
    if aperture <= 0: return rgb
    z = np.maximum(depth, 1e-3)
    coc = fpx * aperture * (z - focus) / (z * focus)             # signed radius in px: < 0 in front of focus
    coc = np.where(alpha > 1e-4, coc, 0.0)                       # empty sky is at infinity but has nothing to blur
    a = np.abs(coc)
    lf = np.where(a < BINS[0], 0.0, np.minimum(np.log2(np.maximum(a, BINS[0])) + 1, len(BINS)))
    l0 = np.floor(lf).astype(np.int32); fr = (lf - l0).astype(np.float32)
    rgba = np.dstack([rgb, alpha]).astype(np.float32)
    acc = np.zeros_like(rgba)
    def layer(level, sel):
        w = np.where(l0 == level, 1 - fr, 0) + np.where(l0 + 1 == level, fr, 0)
        w = (w * sel).astype(np.float32)
        if w.max() < 1e-4: return None
        L = rgba * w[..., None]
        r = 0.0 if level == 0 else BINS[level - 1]
        return L if r < 0.75 else _blur_layer(L, r)
    far = coc > 0
    # back to front: the far field from most to least blurred, the sharp layer, then the near field from least to most
    for level in range(len(BINS), 0, -1):
        L = layer(level, far)
        if L is not None: acc = acc * (1 - np.clip(L[..., 3:], 0, 1)) + L
    L = layer(0, np.ones_like(far))
    if L is not None: acc = acc * (1 - np.clip(L[..., 3:], 0, 1)) + L
    for level in range(1, len(BINS) + 1):
        L = layer(level, ~far)
        if L is not None: acc = acc * (1 - np.clip(L[..., 3:], 0, 1)) + L
    return acc[..., :3]


def glow(rgb, halation=0.12, bloom=0.06, streak=0.05, streak_len=1.0):
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    h, w = lum.shape
    out = rgb.copy()
    # halation: tight, warm, from the hot edges only
    hot = np.clip(lum - 1.8, 0, 8)[..., None] * np.array([1.0, 0.34, 0.12], np.float32)
    out += halation * (cv2.GaussianBlur(hot, (0, 0), 5) + 0.6 * cv2.GaussianBlur(hot, (0, 0), 16))
    # bloom: a pyramid of wide, faint veils
    b = np.clip(rgb - 0.9, 0, 30)
    small = cv2.resize(b, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    veil = sum(wt * cv2.GaussianBlur(small, (0, 0), s) for wt, s in ((0.5, 2), (0.3, 6), (0.2, 18)))
    out += bloom * cv2.resize(veil, (w, h), interpolation=cv2.INTER_LINEAR)
    # anamorphic streaks: horizontal, blue, from the hottest speculars
    s = np.clip(lum - 3.0, 0, 40)
    sm = cv2.resize(s, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    line = 0.55 * cv2.GaussianBlur(sm, (0, 0), sigmaX=60 * streak_len, sigmaY=0.6) + 0.45 * cv2.GaussianBlur(sm, (0, 0), sigmaX=14 * streak_len, sigmaY=0.5)
    line = cv2.resize(line, (w, h), interpolation=cv2.INTER_LINEAR)
    out += streak * line[..., None] * np.array([0.45, 0.70, 1.25], np.float32)
    return out


def aberrate(rgb, k=0.0004):
    """lateral chromatic aberration: red magnified a hair, blue shrunk, about the centre"""
    h, w = rgb.shape[:2]
    out = rgb.copy()
    for c, s in ((0, 1 + k), (2, 1 - k)):
        M = np.array([[s, 0, (1 - s) * w / 2], [0, s, (1 - s) * h / 2]], np.float32)
        out[..., c] = cv2.warpAffine(rgb[..., c], M, (w, h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    return out


ACES_IN = np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]], np.float32)
ACES_OUT = np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]], np.float32)


def filmic(x):
    """the ACES RRT+ODT fit; its asymptote is scaled below 1 so a highlight can approach white but never clip"""
    v = x @ ACES_IN.T
    a = v * (v + 0.0245786) - 0.000090537
    b = v * (0.983729 * v + 0.4329510) + 0.238081
    y = (a / b) @ ACES_OUT.T
    return np.clip(y * (0.975 * 0.983729), 0, 1)


def srgb(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 0.0031308), 1 / 2.4) - 0.055)


def grade(rgb, exposure=1.0, vignette=0.25, split=0.035):
    h, w = rgb.shape[:2]
    y = (np.arange(h, dtype=np.float32) - h / 2) / (h / 2); x = (np.arange(w, dtype=np.float32) - w / 2) / (w / 2)
    v = 1 - vignette * np.clip(0.5 * (y[:, None] ** 2 * 0.7 + x[None, :] ** 2) - 0.05, 0, 1) ** 1.3
    img = rgb * (exposure * v)[..., None]
    # split tone: shadows lean teal, highlights lean gold (a commercial grade, gently)
    lum = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    t = np.clip(lum / (lum + 0.18), 0, 1)[..., None]
    img = img * (1 + split * ((1 - t) * np.array([-0.35, -0.05, 0.45], np.float32) + t * np.array([0.3, 0.06, -0.35], np.float32)))
    return srgb(filmic(np.maximum(img, 0)))


def grain(img, seed, amount=0.011):
    """fine film grain in display space: strongest in the mid-tones, gone in deep black and near white"""
    g = np.random.default_rng(seed).standard_normal(img.shape[:2]).astype(np.float32)
    g = cv2.GaussianBlur(g, (0, 0), 0.65) * 1.9
    lum = img.mean(-1, keepdims=True)
    k = amount * np.sqrt(np.clip(lum, 0, 1)) * (1.15 - lum)
    return img + g[..., None] * k


def despeckle(rgb, ratio=3.2):
    """a firefly clamp: a pixel far brighter than every neighbour is a sub-pixel glint the tracer could not
    integrate; pull it down to what its neighbourhood supports.  A line of light (a bevel) has bright neighbours
    along itself and survives untouched."""
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    k = np.ones((3, 3), np.float32); k[1, 1] = 0; k /= 8
    nb = cv2.filter2D(lum, -1, k, borderType=cv2.BORDER_REPLICATE)
    mx = cv2.dilate(np.where(np.ones_like(lum, bool), lum, 0), np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], np.uint8))
    cap = np.maximum(ratio * nb, 0.5 * mx)
    cap = np.maximum(cap, 0.35)
    s = np.minimum(1.0, cap / np.maximum(lum, 1e-6))
    return rgb * s[..., None]


def finish(rgb, depth, alpha, cam, seed, exposure=1.0, aperture=0.0, focus=None, halation=0.12, bloom=0.06,
           streak=0.05, streak_len=1.0, grain_amt=0.011):
    focus = cam.focus_distance() if focus is None else focus
    img = defocus(despeckle(rgb), depth, alpha, focus, aperture, cam.fpx)
    img = glow(img, halation, bloom, streak, streak_len)
    img = aberrate(img)
    img = grade(img, exposure)
    img = grain(img, seed, grain_amt)
    dither = (np.random.default_rng(seed + 7).random(img.shape[:2], np.float32)[..., None] - 0.5) / 255.0
    return (np.clip(img + dither, 0, 254.4 / 255) * 255 + 0.5).astype(np.uint8)   # never code value 255
