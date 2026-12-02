"""atlas.py -- every character in every weight at every size, rendered once by FreeType and cached on disk.

A mip pyramid of glyph bitmaps: em sizes from 2.5 px to 190 px in quarter-octave steps, plus the editor's exact 11 px,
for the seven upright weights ExtraLight .. ExtraBold and their italics.  The renderer samples it bilinearly with an
affine map per glyph, choosing the smallest level at least as large as the glyph on screen, so text is anti-aliased
and crisp at any size, any sub-pixel position, any rotation.  At the editor's own size and on whole pixels the sample
lands exactly on texel centres and the editor is a perfect copy of what FreeType drew.
"""
import os, glob, hashlib, string
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import style as S

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cache")
SIZES = sorted(set([round(2.5 * 2 ** (k / 4), 3) for k in range(26)] + [float(S.FS)]))
BASE_CHARS = string.printable[:95] + "—–·×→←↑↓…°±≤≥√∑πθλμσφψω•█▓▒░─│┌┐└┘é"
PAD = 2


def variants():
    """(font file, weight index, italic) for the 14 variants; variant id = weight + 7 * italic"""
    out = []
    for it in (0, 1):
        for wi, wn in enumerate(S.WEIGHT_NAMES):
            name = wn + ("Italic" if it else "")
            if name == "RegularItalic": name = "Italic"
            out.append(os.path.join(S.FONT_DIR, "JetBrainsMono-%s.ttf" % name))
    return out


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
        key = hashlib.sha1(("|".join(self.chars) + repr(SIZES) + "v3").encode()).hexdigest()[:10]
        path = os.path.join(CACHE, "atlas_%s.npy" % key); meta = path.replace(".npy", "_meta.npz")
        nv, nc, nl = 14, len(self.chars), len(SIZES)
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
            flat = np.zeros(off, np.uint8); fonts = variants(); ink = np.zeros((nv, nc, 4), np.float32)
            for l, s in enumerate(SIZES):
                w, h, ox, base = geo[l]
                for v, fp in enumerate(fonts):
                    f = ImageFont.truetype(fp, s)
                    for c, chr_ in enumerate(self.chars):
                        im = Image.new("L", (w, h)); ImageDraw.Draw(im).text((ox, base), chr_, 255, font=f, anchor="ls")
                        a = np.asarray(im, np.uint8); flat[self.base[l, v, c]:self.base[l, v, c] + w * h] = a.ravel()
                        if l == nl - 1:                                    # ink box in em, from the largest level
                            ys, xs = np.nonzero(a > 0)
                            if len(xs): ink[v, c] = [(xs.min() - self.ax[l]) / s, (xs.max() + 1 - self.ax[l]) / s,
                                                     (ys.min() - self.ay[l]) / s, (ys.max() + 1 - self.ay[l]) / s]
            np.save(path + ".tmp.npy", flat); os.replace(path + ".tmp.npy", path); np.savez(meta, ink=ink)
            olds = sorted(glob.glob(os.path.join(CACHE, "atlas_*.npy")), key=os.path.getmtime)[:-2]
            for f in olds:                                                 # keep the disk lean: the two newest atlases
                for g in (f, f.replace(".npy", "_meta.npz")):
                    try: os.remove(g)
                    except OSError: pass
        self.flat = np.load(path, mmap_mode="r")
        self.ink = np.load(meta)["ink"]
        self.empty = (self.ink[..., 1] - self.ink[..., 0]) <= 0             # space-like glyphs draw nothing
        # ink area of every glyph in em^2 (the sum of its coverage), measured at a ~22 px level: a glyph too small to
        # draw as a letter is splatted as a point carrying exactly this much light, so LOD never changes the energy
        l = int(np.searchsorted(self.sizes, 22.0)); s = float(self.sizes[l]); n = self.cw[l] * self.chh[l]
        blk = np.asarray(self.flat[self.base[l, 0, 0]:self.base[l, 0, 0] + nv * nc * n]).reshape(nv, nc, n)
        self.inkarea = (blk.astype(np.float32).sum(-1) / 255.0 / (s * s)).astype(np.float32)

    def ids(self, chars):
        return np.array([self.index[c] for c in chars], np.int32)

    def level_for(self, px):
        """smallest level whose em size is >= px (with a hair of tolerance so exact sizes pick themselves)"""
        return np.clip(np.searchsorted(self.sizes, px * 0.995), 0, len(SIZES) - 1)


_ATLAS = {}
def get(charset=""):
    k = "".join(sorted(set(charset)))
    if k not in _ATLAS: _ATLAS[k] = Atlas(charset)
    return _ATLAS[k]
