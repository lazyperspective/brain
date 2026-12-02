"""style.py -- the frame, the type and the light of SOURCE II: ORIGIN.

The picture is 1080 x 1920 (9:16), 30 frames a second.  Glyphs are JetBrains Mono, the editor's face.  Unlike SOURCE,
whose colours were the editor's theme in display RGB, ORIGIN works in scene-linear light: a glyph's colour times its
brightness is radiance, it can be a thousand times brighter than white, and the camera's tone curve decides how it
lands on the screen.  The syntax theme survives as a trace in the gas, the way SOURCE kept it in the sea.
"""
import numpy as np

import os
DW, DH = 1080, 1920                                      # the design frame: every screen position is given in these px
K = float(os.environ.get("FILM_SCALE", 1.0))             # render scale (0.5 = the half-resolution preview)
W, H, FPS = int(round(DW * K)), int(round(DH * K)), 30
DURATION = 40.0
NFRAMES = int(round(DURATION * FPS))                     # 150

FONT_DIR = "/usr/share/fonts/truetype/jetbrains-mono/"
WEIGHT_NAMES = ["ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold"]   # weight 0.0 .. 1.0
REGULAR, BOLD, EXTRABOLD, EXTRALIGHT = 2 / 6, 5 / 6, 1.0, 0.0
ASCENT, DESCENT, ADVANCE, MIDLINE = 1.02, 0.30, 0.60, 0.36     # JetBrains Mono metrics in em
FS = 11                                                         # em size in world px of a glyph at scale 1


def rgb(h):
    """'#rrggbb' -> display RGB 0..1"""
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def lin(c):
    """display sRGB -> scene-linear"""
    c = np.asarray(c, np.float32); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


# ---- the editor's night theme, kept as each glyph's syntax colour (a trace of it is mixed into the gas)
THEME = dict(kw=rgb("#bb9af7"), str=rgb("#9ece6a"), num=rgb("#ff9e64"), com=rgb("#5c6691"), op=rgb("#89ddff"),
             bi=rgb("#7aa2f7"), fn=rgb("#7dcfff"), name=rgb("#c0caf5"), deco=rgb("#e0af68"), self=rgb("#f7768e"))
CLASSES = list(THEME)
CARET = rgb("#c0caf5")

# ---- ORIGIN's palette, scene-linear.  Black-body cooling, then the galaxy: a golden core, blue arms, pink HII knots.
COSMOS = dict(
    void=lin(rgb("#010204")),                 # the black: blue-black, never neutral
    white_hot=np.array([1.00, 0.97, 0.93], np.float32),
    gold=np.array([1.00, 0.62, 0.22], np.float32),
    orange=np.array([1.00, 0.33, 0.06], np.float32),
    ember=np.array([0.70, 0.07, 0.02], np.float32),
    violet=np.array([0.32, 0.06, 0.55], np.float32),
    core=np.array([1.00, 0.78, 0.48], np.float32),
    arm_blue=np.array([0.32, 0.55, 1.00], np.float32),
    ice=np.array([0.62, 0.80, 1.00], np.float32),
    hii=np.array([1.00, 0.20, 0.45], np.float32),
    dust=np.array([0.55, 0.22, 0.08], np.float32),
    old_star=np.array([1.00, 0.72, 0.42], np.float32),
)
