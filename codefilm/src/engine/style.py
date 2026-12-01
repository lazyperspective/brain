"""style.py -- the style bible in code: the editor's geometry, its night theme, and the palettes every scene draws from.

All colours are display RGB in 0..1 (sRGB-encoded, the way an editor theme is written).  A glyph's final emission is
colour * brightness, so a palette colour at brightness 1.0 is the colour itself, and brightness above 1 starts to bloom.
"""
import numpy as np

W, H, FPS = 1080, 1350, 30                      # the frame: 4:5 portrait, thirty frames a second
DURATION = 40.0                                  # seconds; frame k is shown at t = k / FPS, and the last frame equals frame 0

FONT_DIR = "/usr/share/fonts/truetype/jetbrains-mono/"
WEIGHT_NAMES = ["ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold"]   # weight 0.0 .. 1.0
REGULAR, BOLD, EXTRABOLD, EXTRALIGHT = 2 / 6, 5 / 6, 1.0, 0.0                               # handy weight values
ASCENT, DESCENT, ADVANCE, MIDLINE = 1.02, 0.30, 0.60, 0.36   # JetBrains Mono metrics in em; MIDLINE = baseline to centre

# ---- the editor: an 11 px font on a 7 px cell and a 14 px line, which gives 96 rows of up to 146 columns on screen
FS, CW, LH = 11, 7, 14                           # font size (em, px), cell advance (px), line height (px)
GUTTER = 44                                      # width of the line-number gutter in px
TEXT_X = GUTTER + 10                             # x of column 0
TOP = 3                                          # y of the top of row 0
ROWS = (H - TOP) // LH                           # visible rows
COLS = (W - TEXT_X - 4) // CW                    # visible columns
CARET_ROW = ROWS - 5                             # the row on which the caret types run(): the file ends here
CAM_D = 1600.0                                   # editor camera distance: the page at z = 0 is drawn 1:1 in pixels

def rgb(h):
    """'#rrggbb' -> np.array([r, g, b]) in 0..1"""
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)

# ---- the night theme the film is set in (the editor's own colours, from the prototype)
THEME = dict(kw=rgb("#bb9af7"), str=rgb("#9ece6a"), num=rgb("#ff9e64"), com=rgb("#5c6691"), op=rgb("#89ddff"),
             bi=rgb("#7aa2f7"), fn=rgb("#7dcfff"), name=rgb("#c0caf5"), deco=rgb("#e0af68"), self=rgb("#f7768e"))
CLASSES = list(THEME)                            # syntax class ids index this list
EDITOR_BG_TOP, EDITOR_BG_BOT = rgb("#06080f"), rgb("#030409")   # editor background, a whisper of vertical gradient
LINE_BAR = rgb("#11141f")                        # the current-line bar
GUTTER_INK = rgb("#3b4261")                      # line numbers
GUTTER_INK_CUR = rgb("#737aa2")                  # the current line's number
CARET = rgb("#c0caf5")

# ---- palettes per act.  Scenes may mix their own, but stay inside these families.
DEEP = dict(abyss=rgb("#02060c"), water=rgb("#0b2a3c"), teal=rgb("#1b5d6e"), swell=rgb("#3aa0b5"), foam=rgb("#d6f4ff"),
            steel=rgb("#5d86c8"), belly=rgb("#e4eefc"), sun=rgb("#ffe7b0"), plankton=rgb("#9ff5d9"), manta=rgb("#233046"))
MENAGERIE = dict(dusk=rgb("#0a0712"), ember=rgb("#ff9e64"), gold=rgb("#e0af68"), rose=rgb("#f7768e"), jade=rgb("#73daca"),
                 sky=rgb("#7dcfff"), ivory=rgb("#f2ecdf"), violet=rgb("#bb9af7"))
ABSTRACT = dict(void=rgb("#030308"), kw=THEME["kw"], str=THEME["str"], num=THEME["num"], op=THEME["op"], bi=THEME["bi"],
                self=THEME["self"], deco=THEME["deco"], white=rgb("#f4f6ff"))
CATHEDRAL = dict(night=rgb("#04050b"), stone=rgb("#8a7a64"), sodium=rgb("#ffb35c"), moon=rgb("#b8c8ff"), ruby=rgb("#e0244a"),
                 sapphire=rgb("#2f5bff"), emerald=rgb("#19c37d"), amber=rgb("#ffb000"), violet=rgb("#9d4dff"),
                 projector=rgb("#eaf6ff"), phone=rgb("#cfe6ff"), tile_a=rgb("#e7c24a"), tile_b=rgb("#1f6b4f"))
