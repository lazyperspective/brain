"""style.py -- the frame, the type and the shared palette of MERIDIAN.

The frame is 1080 x 1920, vertical, thirty frames a second, sixty seconds.  Previews render the same film at a
fraction of the size (MERIDIAN_SCALE=0.5 gives 540 x 960): every length in pixels anywhere in the engine is written
for the full frame and multiplied by SCALE, so a preview is the same picture, only smaller.
All colours are LINEAR light; a colour is written as the sRGB hex an artist would pick and converted once with lin().
"""
import os
import numpy as np

SCALE = float(os.environ.get("MERIDIAN_SCALE", "1.0"))
W0, H0 = 1080, 1920                              # the delivery frame
W, H = int(round(W0 * SCALE)), int(round(H0 * SCALE))
FPS = 30
NFRAMES = 1800
SHUTTER = 0.5                                    # 180-degree shutter: each frame integrates 1/60 s of motion

FONT_DIR = "/usr/share/fonts/truetype/jetbrains-mono/"
WEIGHT_NAMES = ["ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold"]   # weight 0.0 .. 1.0
REGULAR, BOLD = 2 / 6, 5 / 6
ASCENT, DESCENT, ADVANCE, MIDLINE = 1.02, 0.30, 0.60, 0.36   # JetBrains Mono metrics in em
LINE = 1.30                                      # line height in em when code is typeset in rows


def px(v):
    """a length written in full-frame pixels, at this render's scale"""
    return v * SCALE


def srgb(h):
    """'#rrggbb' -> display RGB 0..1"""
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def lin(h):
    """'#rrggbb' -> linear RGB (the sRGB transfer curve undone)"""
    c = srgb(h); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


# ---- syntax: the editor's theme survives as a whisper of hue in every glyph
THEME = dict(kw=srgb("#bb9af7"), str=srgb("#9ece6a"), num=srgb("#ff9e64"), com=srgb("#5c6691"), op=srgb("#89ddff"),
             bi=srgb("#7aa2f7"), fn=srgb("#7dcfff"), name=srgb("#c0caf5"), deco=srgb("#e0af68"), self=srgb("#f7768e"))
CLASSES = list(THEME)
