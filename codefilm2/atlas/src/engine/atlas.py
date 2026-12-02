"""atlas.py -- every character in every weight at every size, rendered once by FreeType and cached on disk.

A mip pyramid of glyph bitmaps: em sizes from 2.5 px to 190 px in quarter-octave steps, for the seven upright weights
ExtraLight .. ExtraBold.  The rasteriser samples it bilinearly through one affine map per glyph, choosing the smallest
level at least as large as the glyph on screen, so text is crisp at any size, sub-pixel position and angle.  A glyph
smaller than the smallest level is not sampled at all: it becomes a splat that carries exactly its ink (ink_area), so
a distant mountain of code keeps the brightness its letters would have had.  Choosing a level SMALLER than the glyph on
purpose draws it from a coarser bitmap, magnified: that is how slightly defocused glyphs are drawn for free.
"""
import os, glob, hashlib, string
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import style as S

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work", "cache")
SIZES = [round(2.5 * 2 ** (k / 4), 3) for k in range(26)]
BASE_CHARS = string.printable[:95]
PAD = 2


def geometry(s):
    """cell size and glyph anchor (centre of the em box at the midline) in texels for a level of em size s"""
    asc, desc = int(np.ceil(S.ASCENT * s)), int(np.ceil(S.DESCENT * s))
    ox = PAD + int(np.ceil(0.14 * s)); base = PAD + asc + int(np.ceil(0.04 * s))
    w = ox + int(np.ceil(0.84 * s)) + PAD; h = base + desc + int(np.ceil(0.06 * s)) + PAD
    return w, h, ox, base


class Atlas:
    def __init__(self, charset):
        self.chars = sorted(set(BASE_CHARS) | set(charset))
        self.index = {c: i for i, c in enumerate(self.chars)}
        key = hashlib.sha1(("|".join(self.chars) + repr(SIZES) + "atlas-v1").encode()).hexdigest()[:10]
        path = os.path.join(CACHE, "atlas_%s.npy" % key); meta = path.replace(".npy", "_meta.npz")
        nv, nc, nl = 7, len(self.chars), len(SIZES)
        self.sizes = np.array(SIZES, np.float32)
        geo = [geometry(s) for s in SIZES]
        self.cw = np.array([g[0] for g in geo], np.int64); self.chh = np.array([g[1] for g in geo], np.int64)
        self.ax = np.array([g[2] + S.ADVANCE * s / 2 for g, s in zip(geo, SIZES)], np.float32)   # anchor x in texels
        self.ay = np.array([g[3] - S.MIDLINE * s for g, s in zip(geo, SIZES)], np.float32)       # anchor y in texels
        cell = self.cw * self.chh
        self.base = np.zeros((nl, nv, nc), np.int64); off = 0
        for l in range(nl):
            self.base[l] = off + np.arange(nv * nc).reshape(nv, nc) * cell[l]; off += nv * nc * cell[l]
        if not (os.path.exists(path) and os.path.exists(meta)):
            os.makedirs(CACHE, exist_ok=True)
            flat = np.zeros(off, np.uint8); ink = np.zeros((nv, nc, 4), np.float32); area = np.zeros((nv, nc), np.float32)
            fonts = [os.path.join(S.FONT_DIR, "JetBrainsMono-%s.ttf" % w) for w in S.WEIGHT_NAMES]
            for l, s in enumerate(SIZES):
                w, h, ox, base = geo[l]
                for v, fp in enumerate(fonts):
                    f = ImageFont.truetype(fp, s)
                    for c, chr_ in enumerate(self.chars):
                        im = Image.new("L", (w, h)); ImageDraw.Draw(im).text((ox, base), chr_, 255, font=f, anchor="ls")
                        a = np.asarray(im, np.uint8); flat[self.base[l, v, c]:self.base[l, v, c] + w * h] = a.ravel()
                        if l == nl - 1:                                    # ink box and ink area in em, from the largest level
                            ys, xs = np.nonzero(a > 0)
                            if len(xs): ink[v, c] = [(xs.min() - self.ax[l]) / s, (xs.max() + 1 - self.ax[l]) / s,
                                                     (ys.min() - self.ay[l]) / s, (ys.max() + 1 - self.ay[l]) / s]
                            area[v, c] = a.sum() / 255.0 / (s * s)
            np.save(path + ".tmp.npy", flat); os.replace(path + ".tmp.npy", path); np.savez(meta, ink=ink, area=area)
            for f in sorted(glob.glob(os.path.join(CACHE, "atlas_*.npy")), key=os.path.getmtime)[:-1]:
                for g in (f, f.replace(".npy", "_meta.npz")):               # keep the disk lean: only the newest atlas
                    try: os.remove(g)
                    except OSError: pass
        self.flat = np.load(path, mmap_mode="r")
        meta = np.load(meta)
        self.ink, self.area = meta["ink"].astype(np.float32), meta["area"].astype(np.float32)
        self.empty = (self.ink[..., 1] - self.ink[..., 0]) <= 0             # space-like glyphs draw nothing

    def ids(self, chars):
        return np.array([self.index[c] for c in chars], np.int32)

    def tables(self):
        """the arrays the rasteriser needs, as plain numpy (the bitmap itself stays memory-mapped and shared)"""
        return (np.asarray(self.flat), self.base, self.cw, self.chh, self.ax, self.ay, self.sizes, self.ink, self.area)


_ATLAS = {}
def get(charset=""):
    k = "".join(sorted(set(charset)))
    if k not in _ATLAS: _ATLAS[k] = Atlas(charset)
    return _ATLAS[k]
