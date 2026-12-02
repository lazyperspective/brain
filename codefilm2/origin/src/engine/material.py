"""material.py -- the only image data this film has: its own source code.

Every .py file under src/ is read at runtime and classified character by character by Python's own tokenizer.  The
non-blank characters, in reading order (file, line, column), are the film's particles.  ORIGIN needs a quarter of a
million of them, more than its own code holds, so the listing is read again from the top as many times as it takes:
pass 0 is the code once, pass 1 the same code again, and so on.  Every glyph is still a real character of this program,
and any consecutive run of ids is still a readable run of it.
"""
import io, os, glob, keyword, builtins, tokenize, hashlib, functools
import numpy as np
from . import style as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # .../origin/src
N_GLYPHS = int(os.environ.get("FILM_N", 250000))
MODULES = {"np", "math", "os", "sys", "io", "re", "json", "glob", "tokenize", "keyword", "builtins", "subprocess", "functools",
           "hashlib", "scipy", "PIL", "Image", "ImageDraw", "ImageFont", "ndimage", "signal", "time", "dataclasses"}


def classify(src):
    """one syntax class per character, as an editor would colour it, straight from Python's own tokenizer"""
    lines = src.split("\n"); cls = [["name"] * len(s) for s in lines]; prev, deco = "", False
    try:
        for tk in tokenize.generate_tokens(io.StringIO(src).readline):
            s, k = tk.string, tk.type
            c = {tokenize.COMMENT: "com", tokenize.STRING: "str", tokenize.NUMBER: "num", tokenize.OP: "op"}.get(k)
            if k == tokenize.OP and s == "@" and prev in ("", "NL"): c, deco = "deco", True
            elif k == tokenize.NAME:
                c = ("deco" if deco else "fn" if prev in ("def", "class") else "kw" if keyword.iskeyword(s)
                     else "self" if s in ("self", "cls") else "bi" if hasattr(builtins, s) or s in MODULES else "name")
                deco = False
            if k not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT): prev = s
            if k in (tokenize.NL, tokenize.NEWLINE): prev = ""
            if c:
                (r0, c0), (r1, c1) = tk.start, tk.end
                for r in range(r0, r1 + 1):
                    if r - 1 >= len(lines): break
                    a, b = (c0 if r == r0 else 0), (c1 if r == r1 else len(lines[r - 1])); cls[r - 1][a:b] = [c] * (b - a)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        for r, s in enumerate(lines):
            h = s.find("#")
            if h >= 0: cls[r][h:] = ["com"] * (len(s) - h)
    return lines, cls


def source_files():
    """every module of the program, in reading order"""
    return sorted(f for f in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True) if "__pycache__" not in f)


class Material:
    """the glyph set: N particles with their characters, syntax classes, places in the code and per-glyph constants"""

    def __init__(self, n=N_GLYPHS):
        files = source_files(); rel = [os.path.relpath(f, os.path.dirname(ROOT)) for f in files]
        texts = [open(f, encoding="utf-8").read().replace("\t", "    ") for f in files]
        ch, cl, fl, ln, co = [], [], [], [], []
        for fi, txt in enumerate(texts):                                  # the listing, once
            lines, cls = classify(txt)
            for li, (s, c) in enumerate(zip(lines, cls)):
                for col, chr_ in enumerate(s):
                    if chr_.isspace(): continue
                    ch.append(chr_); cl.append(S.CLASSES.index(c[col])); fl.append(fi); ln.append(li + 1); co.append(col)
        once = len(ch); reps = -(-n // once)                                # ...read as many times as it takes
        take = lambda a, dt: np.tile(np.array(a, dt), reps)[:n]
        self.n, self.once, self.files, self.texts = n, once, rel, texts
        self.ch = take(ch, "<U1"); self.charset = sorted(set(ch))
        cidx = {c: i for i, c in enumerate(self.charset)}
        self.cid = np.array([cidx[c] for c in self.ch], np.int32)
        self.cls = take(cl, np.int16); self.file = take(fl, np.int16); self.line = take(ln, np.int32); self.col = take(co, np.int32)
        self.passno = (np.arange(n) // once).astype(np.int16)              # which reading of the listing
        self.italic = self.cls == S.CLASSES.index("com")
        self.syntax = np.stack([S.THEME[c] for c in S.CLASSES])[self.cls].astype(np.float32)
        key = np.array([hash_u32(f"{f}:{l}:{c}:{p}") for f, l, c, p in zip(self.file, self.line, self.col, self.passno)], np.uint64)
        self.hash = (key % 1000003).astype(np.float64) / 1000003.0          # a fixed random number per glyph
        self.hash2 = ((key // 1000003) % 999983).astype(np.float64) / 999983.0
        self.signature = hashlib.sha1("".join(texts).encode()).hexdigest()[:12]

    def text_of(self, idx):
        return "".join(self.ch[idx])

    def find(self, path_end, needle, occurrence=0):
        """glyph ids of the `occurrence`-th appearance of `needle` (whitespace ignored) in the first reading of a file"""
        fi = [i for i, f in enumerate(self.files) if f.endswith(path_end)][0]
        ids = np.nonzero((self.file == fi) & (self.passno == 0))[0]; s = "".join(self.ch[ids]); k = -1
        for _ in range(occurrence + 1): k = s.index(needle.replace(" ", ""), k + 1)
        return ids[k:k + len(needle.replace(" ", ""))]


def hash_u32(s):
    return int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "little")


@functools.lru_cache(maxsize=None)
def load(n=N_GLYPHS):
    """the material, built once per process"""
    return Material(n)
