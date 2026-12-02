"""glyphs.py -- every character of the corpus as a solid: a signed distance field, cut once from FreeType outlines.

The engine never draws a glyph as a picture.  It asks, for any point inside a monospaced cell, how far that point is
from the letter's outline (negative inside the ink).  From that one number come the extruded side walls of a gear
tooth, the polished bevel that catches a hot edge of light, the depth of an engraving and the exact anti-aliased
silhouette at any size: an SDF magnifies without blur and shrinks without shimmer.

A cell is 0.6 em wide (JetBrains Mono's advance) and 1.25 em tall; the baseline sits 0.92 em below its top.  Fields
are cut at 256 px per em, stored at 128, in two weights: SemiBold for text that is read, ExtraBold for solids.
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt

FONT = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-%s.ttf"
WEIGHTS = ("SemiBold", "ExtraBold")
SEMIBOLD, EXTRABOLD = 0, 1
RES = 128                                   # texels per em in the stored field
CELL_W, CELL_H, BASE = 0.6, 1.25, 0.92      # cell size and baseline, in em
TW, TH = int(round(CELL_W * RES)), int(round(CELL_H * RES))
CLAMP = 0.35                                # distances are clamped to +-0.35 em
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work", "cache")


def _cut(ch, font):
    """signed distance (em) over one cell for one character, from a 2x raster with a margin on every side"""
    up = 2 * RES; m = int(0.4 * up)
    w, h = int(round(CELL_W * up)) + 2 * m, int(round(CELL_H * up)) + 2 * m
    im = Image.new("L", (w, h))
    ImageDraw.Draw(im).text((m, m + BASE * up), ch, 255, font=font, anchor="ls")
    a = np.asarray(im, np.float32) / 255.0
    inside = a >= 0.5
    if not inside.any(): return np.full((TH, TW), CLAMP, np.float32)
    d_out = distance_transform_edt(~inside); d_in = distance_transform_edt(inside)
    sd = (np.where(inside, -(d_in - 0.5), d_out - 0.5)) / up               # texel-centre correction, then em
    sd = sd[m:m + int(round(CELL_H * up)), m:m + int(round(CELL_W * up))]
    sd = 0.25 * (sd[0::2, 0::2] + sd[1::2, 0::2] + sd[0::2, 1::2] + sd[1::2, 1::2])
    return np.clip(sd[:TH, :TW], -CLAMP, CLAMP).astype(np.float32)


class Atlas:
    """sd[weight, char, y, x] in em, and its gradient (per em) for the normals of bevels and walls"""
    def __init__(self, chars, key):
        os.makedirs(CACHE, exist_ok=True)
        path = os.path.join(CACHE, "sdf_%s.npz" % key)
        if os.path.exists(path):
            z = np.load(path); self.sd = z["sd"]
        else:
            sd = np.zeros((len(WEIGHTS), len(chars), TH, TW), np.float32)
            for wi, wn in enumerate(WEIGHTS):
                font = ImageFont.truetype(FONT % wn, 2 * RES)
                for ci, ch in enumerate(chars):
                    sd[wi, ci] = CLAMP if ch == " " else _cut(ch, font)
            np.savez(path, sd=sd); self.sd = sd
            for f in os.listdir(CACHE):                                       # keep only the current field
                if f.startswith("sdf_") and f != os.path.basename(path): os.remove(os.path.join(CACHE, f))
        gy, gx = np.gradient(self.sd, axis=(2, 3))
        self.gx = (gx * RES).astype(np.float32); self.gy = (gy * RES).astype(np.float32)


_A = {}
def load():
    from . import corpus
    c = corpus.load()
    if c.signature not in _A: _A[c.signature] = Atlas(c.chars, "%s_%d" % (hashlib_key(c.chars), RES))
    return _A[c.signature]


def hashlib_key(chars):
    import hashlib
    return hashlib.sha1(("".join(chars) + repr(WEIGHTS)).encode()).hexdigest()[:10]
