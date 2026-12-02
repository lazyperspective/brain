"""corpus.py -- the only material SOURCE II has: its own source code, read at runtime.

Every .py file under src/ is opened, in sorted order, and poured into one long stream of characters.  Runs of
whitespace collapse to a single space, so the stream is code exactly as a typesetter would set it in a narrow column:
every word, every operator, nothing else.  That stream is engraved, embossed, extruded and spun into every surface of
the watch.  Two smaller streams are cut from it: the capitals and digits (monospaced, all the same height: the teeth
of every wheel), and the source's own lines, kept whole, for the engravings that must be read.
"""
import os, glob, functools, hashlib
import numpy as np

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))           # .../machine/src


def files():
    return sorted(f for f in glob.glob(os.path.join(SRC, "**", "*.py"), recursive=True) if "__pycache__" not in f)


class Corpus:
    def __init__(self):
        fs = files()
        texts = [open(f, encoding="utf-8").read() for f in fs]
        self.files = [os.path.relpath(f, os.path.dirname(SRC)) for f in fs]
        flat = " ".join(" ".join(t.split()) for t in texts)                 # whitespace runs -> one space
        self.text = flat
        self.chars = [" "] + sorted(set(flat) - {" "})                     # atlas index 0 is the empty glyph
        index = {c: i for i, c in enumerate(self.chars)}
        self.ids = np.array([index[c] for c in flat], np.int32)
        caps = [index[c] for c in flat if ("A" <= c <= "Z") or ("0" <= c <= "9")]
        self.caps = np.array(caps, np.int32)                                # the teeth: capitals and digits
        self.lines = [ln.strip() for t in texts for ln in t.split("\n") if ln.strip()]
        self.index = index
        self.signature = hashlib.sha1(flat.encode()).hexdigest()[:10]

    def encode(self, s):
        return np.array([self.index.get(c, 0) for c in s], np.int32)

    def line_with(self, needle):
        """the first whole source line that contains `needle`: an engraving is always a real line of this program"""
        for ln in self.lines:
            if needle in ln: return ln
        raise KeyError(needle)

    @property
    def n_glyphs(self):
        return int((self.ids > 0).sum())


@functools.lru_cache(maxsize=1)
def load():
    return Corpus()
