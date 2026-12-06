"""style.py -- the frame, the type and the palette of SOURCE II: ATLAS.

The frame is 1080 x 1920, vertical, thirty frames a second.  All colours here are LINEAR light (the renderer works in
scene-referred HDR and only the filmic grade at the very end turns light into display values), so a colour is written
as the sRGB hex an artist would pick and converted once with lin().
"""
import numpy as np

W, H, FPS = 1080, 1920, 30                       # the frame: 9:16 portrait
DURATION = 5.0                                   # the look test: one continuous shot of five seconds
SHUTTER = 0.5                                    # 180-degree shutter: each frame integrates 1/60 s of motion

FONT_DIR = "/usr/share/fonts/truetype/jetbrains-mono/"
WEIGHT_NAMES = ["ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold"]   # weight 0.0 .. 1.0
REGULAR, BOLD = 2 / 6, 5 / 6
ASCENT, DESCENT, ADVANCE, MIDLINE = 1.02, 0.30, 0.60, 0.36   # JetBrains Mono metrics in em
LINE = 1.30                                      # line height in em when code is typeset in rows


def srgb(h):
    """'#rrggbb' -> display RGB 0..1"""
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def lin(h):
    """'#rrggbb' -> linear RGB (the sRGB transfer curve undone)"""
    c = srgb(h); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


# ---- the light of the night: every emitter and every surface draws from these
AURORA_GREEN = lin("#3dff8a")                    # oxygen 557.7 nm: the body of every curtain
AURORA_TEAL = lin("#2ee6c8")                     # where green thins into the upper rays
AURORA_VIOLET = lin("#8a5cff")                   # nitrogen blue-violet at the tops of sunlit rays
AURORA_PINK = lin("#ff3d9a")                     # the nitrogen hem along the lower edge when the curtain surges
AURORA_RED = lin("#ff3050")                      # high oxygen red, faint, above everything
STAR = lin("#dfe8ff")
STAR_WARM = lin("#ffe2c4")
MILKY = lin("#aab8e0")
SNOW = lin("#f2f6ff")                            # albedo colour of snow (lit only by what the sky gives it)
ROCK = lin("#3a4152")                            # albedo colour of wet dark gneiss
TIMBER = lin("#5a3a26")                          # the cabin's logs
WINDOW = lin("#ffb35a")                          # the one warm window: tungsten through old glass
SKYFILL = lin("#9db4ff") / lin("#9db4ff").mean()  # hue of the night sky's fill light (unit mean)
NIGHT_TOP, NIGHT_BOTTOM = lin("#03061a"), lin("#050914")   # what is left of the sky where nothing shines

# ---- syntax: the editor's night theme survives as a whisper of hue in every glyph
THEME = dict(kw=srgb("#bb9af7"), str=srgb("#9ece6a"), num=srgb("#ff9e64"), com=srgb("#5c6691"), op=srgb("#89ddff"),
             bi=srgb("#7aa2f7"), fn=srgb("#7dcfff"), name=srgb("#c0caf5"), deco=srgb("#e0af68"), self=srgb("#f7768e"))
CLASSES = list(THEME)
