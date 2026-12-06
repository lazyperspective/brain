"""lens.py -- the glass and the film: everything that happens to light after the world has made it.

The image arrives as scene-referred linear HDR.  In the order a real camera would apply them:

  bloom        an energy-conserving glow: a few percent of every pixel's light spread through a pyramid of blurs
  halation     light passing through the film base reflects off the pressure plate and re-exposes the red layer: a
               warm red-orange fringe around hot points, the signature of film at night
  streaks      an anamorphic lens smears the hottest points into long horizontal blue lines (stars, the window)
  aberration   the red image is a hair larger than the blue one, so edges near the frame's corners split
  vignette     the lens is darker at its corners
  grade        white balance, exposure, saturation and contrast, a split tone (one colour into the shadows, another
               into the highlights), and the ACES filmic tone curve (with its input and output colour matrices) whose
               shoulder approaches white but never reaches it: nothing clips, and the darks stay deep
  grain        luminance-dependent film grain, new every frame, a little larger than a pixel
Oval bokeh and per-glyph motion blur are made upstream, in shot.py and the rasteriser.  Every length here is
written for the full 1080 x 1920 frame and scaled with the render (S.px).
"""
import numpy as np
import cv2
from . import style as S

ACES_IN = np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]], np.float32)
ACES_OUT = np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]], np.float32)


def _blur(img, sigma):
    return cv2.GaussianBlur(img, (0, 0), sigmaX=sigma, sigmaY=sigma, borderType=cv2.BORDER_REPLICATE)


def _down(img, f):
    h, w = img.shape[:2]; return cv2.resize(img, (max(w // f, 1), max(h // f, 1)), interpolation=cv2.INTER_AREA)


def _up(img, shape):
    return cv2.resize(img, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)


def bloom(hdr, strength=0.05):
    acc = np.zeros_like(hdr); cur = hdr; wsum = 0.0
    for i, w in enumerate((1.0, 0.9, 0.8, 0.7, 0.6, 0.5)):
        cur = _down(cur, 2)
        acc += w * _up(_blur(cur, 1.5), hdr.shape); wsum += w
    return hdr * (1 - strength) + acc * (strength / wsum)


def halation(hdr, strength=0.12, threshold=1.2):
    hot = np.maximum(hdr - threshold, 0)
    h = _down(hot, 2)
    glow = 0.6 * _blur(h, S.px(4.0)) + 0.4 * _blur(h, S.px(12.0))
    lum = glow.mean(axis=2, keepdims=True)
    return hdr + strength * _up(lum * np.array([1.0, 0.30, 0.10], np.float32), hdr.shape)


def streaks(hdr, strength=0.10, threshold=2.0):
    # only points flare: a star or a window is much brighter than the light around it, a curtain is not
    peak = np.maximum(hdr - _blur(hdr, S.px(4.0)) * 1.15, 0)
    lum = peak.max(axis=2, keepdims=True)
    hot = peak * np.clip((lum - threshold) / np.maximum(lum, 1e-6), 0, 1)
    h = cv2.resize(hot, (hot.shape[1] // 4, hot.shape[0] // 4), interpolation=cv2.INTER_AREA) * 16.0
    # a thin line with a long, roughly exponential tail: three horizontal blurs, brightest in the middle
    s = sum(wt * cv2.GaussianBlur(h, (0, 0), sigmaX=S.px(sx), sigmaY=0.4, borderType=cv2.BORDER_CONSTANT)
            for wt, sx in ((1.0, 3.0), (0.8, 12.0), (0.6, 40.0), (0.35, 110.0)))
    s = s.mean(axis=2, keepdims=True) * np.array([0.45, 0.70, 1.0], np.float32) + 0.25 * s
    return hdr + strength * _up(s, hdr.shape)


def aberration(hdr, k=0.0012):
    out = hdr.copy(); h, w = hdr.shape[:2]
    for c, s in ((0, 1 + k), (2, 1 - k)):
        M = np.array([[s, 0, (1 - s) * w / 2], [0, s, (1 - s) * h / 2]], np.float32)
        out[..., c] = cv2.warpAffine(hdr[..., c], M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out


def vignette(hdr, amount=0.35):
    h, w = hdr.shape[:2]
    y = (np.arange(h, dtype=np.float32) - h / 2) / (h / 2); x = (np.arange(w, dtype=np.float32) - w / 2) / (h / 2)
    r2 = y[:, None] ** 2 + x[None, :] ** 2
    return hdr * (1 - amount * np.clip(r2 * 0.6, 0, 1) ** 1.4)[..., None]


def aces(x):
    x = x @ ACES_IN.T
    y = (x * (x + 0.0245786) - 0.000090537) / (x * (0.983729 * x + 0.4329510) + 0.238081)
    y = np.maximum(y, 0) @ ACES_OUT.T
    y = np.maximum(y, 0)
    k = 0.86                                                       # a soft knee: approach 1, never touch it
    return np.where(y < k, y, k + (1 - k) * np.tanh((y - k) / (1 - k)))


def srgb(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 0.0031308), 1 / 2.4) - 0.055)


def grain(img, frame, amount=0.022):
    rng = np.random.default_rng(1000 + frame)
    h, w = img.shape[:2]
    g = rng.standard_normal((h, w, 3)).astype(np.float32)
    g = 0.7 * g + 0.3 * g.mean(axis=2, keepdims=True)              # mostly monochrome, a little colour
    g = cv2.GaussianBlur(g, (0, 0), max(S.px(0.65), 0.3))
    lum = img.mean(axis=2, keepdims=True)
    amp = amount * (0.35 + 1.6 * np.sqrt(lum) * (1 - lum))         # strongest in the mid-tones, as film is
    return img + g * amp * 1.6


def grade(x, look):
    """white balance, saturation, contrast (about middle grey, in log) and a split tone, all in scene-linear light"""
    tint = np.asarray(look.get("tint", (1.0, 1.0, 1.0)), np.float32)
    x = x * tint
    lum = (x * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(2, keepdims=True)
    sat = float(look.get("sat", 1.0))
    x = np.maximum(lum + (x - lum) * sat, 0)
    con = float(look.get("contrast", 1.0))
    if con != 1.0:
        x = 0.18 * (np.maximum(x, 1e-6) / 0.18) ** con
    sh = np.asarray(look.get("shadows", (1.0, 1.0, 1.0)), np.float32); hi = np.asarray(look.get("highlights", (1.0, 1.0, 1.0)), np.float32)
    lum = (x * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(2, keepdims=True)
    k = np.clip(np.log2(np.maximum(lum, 1e-6) / 0.18) * 0.25 + 0.5, 0, 1)        # 0 in the darks, 1 in the lights
    return x * (sh * (1 - k) + hi * k)


def finish(hdr, frame, look=None):
    look = look or {}
    hdr = np.ascontiguousarray(hdr, np.float32)
    hdr = np.nan_to_num(hdr, nan=0.0, posinf=50.0, neginf=0.0)
    hdr = bloom(hdr, float(look.get("bloom", 0.05)))
    hdr = halation(hdr, float(look.get("halation", 0.10)), float(look.get("hal_threshold", 1.2)))
    hdr = streaks(hdr, float(look.get("streaks", 0.06)), float(look.get("streak_threshold", 2.0)))
    hdr = aberration(hdr, float(look.get("aberration", 0.0010)))
    hdr = vignette(hdr, float(look.get("vignette", 0.30)))
    x = hdr * float(look.get("exposure", 1.0))
    x = grade(x, look)
    x = x + np.asarray(look.get("lift", (0.0004, 0.0005, 0.0008)), np.float32)    # never quite black
    img = srgb(aces(x))
    img = grain(img, frame, float(look.get("grain", 0.020)))
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
