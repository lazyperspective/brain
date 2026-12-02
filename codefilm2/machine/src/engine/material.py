"""material.py -- the only image data this film has: its own source code.

Every .py file under src/ is read at runtime, classified character by character by Python's own tokenizer, and laid out
on one great page.  The editor's viewport is the bottom of src/source.py, the file that ends with run(); the rest of the
codebase continues above it and in columns to either side, the way a desk holds the other pages of a listing.  The
N_GLYPHS characters nearest the caret, taken as whole lines so any run of them is still readable code, become the film's
particles.  Each one keeps its HOME (file, line, column, and the point on the page where the editor drew it), so the
film can leave the editor and land every character back exactly where it came from.
"""
import io, os, glob, keyword, builtins, tokenize, hashlib, functools
import numpy as np
from . import style as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # .../codefilm/src
MAIN = os.path.join(ROOT, "source.py")                                    # the file in the editor
N_GLYPHS = int(os.environ.get("FILM_N", 30000))                           # particles in the film
MODULES = {"np", "math", "os", "sys", "io", "re", "json", "glob", "tokenize", "keyword", "builtins", "subprocess", "functools",
           "hashlib", "scipy", "PIL", "Image", "ImageDraw", "ImageFont", "ndimage", "signal", "time", "dataclasses", "itertools"}


def classify(src):
    """one syntax class per character, as an editor would colour it: straight from Python's own tokenizer"""
    lines = src.split("\n"); cls = [["name"] * len(s) for s in lines]; prev, deco = "", False
    try:
        for tk in tokenize.generate_tokens(io.StringIO(src).readline):
            s, k = tk.string, tk.type
            c = {tokenize.COMMENT: "com", tokenize.STRING: "str", tokenize.NUMBER: "num", tokenize.OP: "op"}.get(k)
            if k == tokenize.OP and s == "@" and prev in ("", "NL"): c, deco = "deco", True
            elif k == tokenize.NAME:
                c = ("deco" if deco else "fn" if prev in ("def", "class") else "kw" if keyword.iskeyword(s) or s in ("match", "case")
                     else "self" if s in ("self", "cls") else "bi" if hasattr(builtins, s) or s in MODULES else "name")
                deco = deco and False
            if k not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT): prev = s
            if k in (tokenize.NL, tokenize.NEWLINE): prev = ""
            if c:
                (r0, c0), (r1, c1) = tk.start, tk.end
                for r in range(r0, r1 + 1):
                    if r - 1 >= len(lines): break
                    a, b = (c0 if r == r0 else 0), (c1 if r == r1 else len(lines[r - 1])); cls[r - 1][a:b] = [c] * (b - a)
    except (tokenize.TokenError, IndentationError, SyntaxError):          # a file mid-edit still has colours:
        for r, s in enumerate(lines):                                     # comments and strings by eye, the rest as names
            h = s.find("#")
            if h >= 0: cls[r][h:] = ["com"] * (len(s) - h)
    return lines, cls


def source_files():
    """every module of the program, in reading order, with the file in the editor last"""
    fs = sorted(f for f in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True) if "__pycache__" not in f)
    return [f for f in fs if f != MAIN] + [MAIN]


class Material:
    """the glyph set: N particles with their characters, syntax classes, homes and a few constants per glyph"""

    def __init__(self, n=N_GLYPHS):
        files = source_files(); rel = [os.path.relpath(f, os.path.dirname(ROOT)) for f in files]
        texts = [open(f, encoding="utf-8").read().rstrip("\n").replace("\t", "    ") for f in files]
        self.files, self.texts = rel, texts
        main_lines, main_cls = classify(texts[-1])
        # ---- the page: lay every line of every file somewhere, then keep the n characters nearest the caret
        L = []                                                            # (file, line, x0, y_row, text, classes)
        last = len(main_lines) - 1
        for i, (s, c) in enumerate(zip(main_lines, main_cls)):           # column 0: source.py, its end on CARET_ROW
            L.append((len(files) - 1, i + 1, 0.0, S.CARET_ROW - (last - i), s, c))
        side = [0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5, -6, 6, -7, 7]       # column 0 continues above source.py
        blocks = [(fi, *classify(texts[fi])) for fi in range(len(files) - 1)]
        stacks = {c: [] for c in side}; heights = {c: 0 for c in side}; heights[0] = len(main_lines) + 2
        for fi, ls, cs in blocks:                                         # whole files onto the lowest column nearby
            c = min(side, key=lambda k: heights[k] + 160 * abs(k)); stacks[c].append((fi, ls, cs)); heights[c] += len(ls) + 2
        width = {c: min(max([len(l.rstrip()) for _, ls, _ in st for l in ls] + [40]), S.COLS) * S.CW + 3 * S.CW
                 for c, st in stacks.items()}                             # side columns as wide as their longest line
        x0 = {0: 0.0}
        for c in range(1, 8):
            if c in stacks: x0[c] = x0[c - 1] + (S.W if c == 1 else width[c - 1])
            if -c in stacks: x0[-c] = x0[-c + 1] - width[-c] - (S.TEXT_X if c == 1 else 0)
        for c, st in stacks.items():                                      # each column ends on the caret's row;
            y = S.CARET_ROW - heights[c] + 2                              # in column 0, above source.py
            for fi, ls, cs in st:
                for i, (s, cc) in enumerate(zip(ls, cs)): L.append((fi, i + 1, x0[c], y + i, s, cc))
                y += len(ls) + 2
        ax, ay = S.TEXT_X + 4 * S.CW, S.TOP + S.CARET_ROW * S.LH           # the caret's neighbourhood on the page
        def dist(e):
            fi, ln, x0, r, s, c = e
            if x0 == 0.0 and 0 <= r < S.ROWS: return -1.0                   # the viewport is always material
            cx = x0 + S.TEXT_X + S.CW * len(s) / 2; cy = S.TOP + r * S.LH
            return np.hypot((cx - ax) * 0.85, (cy - ay) * 1.0)
        L = [e for e in L if e[4].strip()]
        L.sort(key=dist); keep, total = [], 0
        for e in L:
            k = sum(1 for ch in e[4][:S.COLS] if not ch.isspace())
            if total + k > n and total > 0: break
            keep.append(e); total += k
        keep.sort(key=lambda e: (e[0], e[1]))                             # reading order: file, then line
        ch, cl, fl, ln, co, hx, hy = [], [], [], [], [], [], []
        for fi, line, x0, r, s, c in keep:
            for col, chr_ in enumerate(s[:S.COLS]):
                if chr_.isspace(): continue
                ch.append(chr_); cl.append(S.CLASSES.index(c[col])); fl.append(fi); ln.append(line); co.append(col)
                hx.append(x0 + S.TEXT_X + col * S.CW + S.ADVANCE * S.FS / 2)  # glyph centre, on exact atlas texels
                hy.append(S.TOP + r * S.LH + 11 - S.MIDLINE * S.FS)           # baseline at row top + 11
        self.n = len(ch)
        self.ch = np.array(ch); self.charset = sorted(set(ch) | set("0123456789"))
        cidx = {c: i for i, c in enumerate(self.charset)}
        self.cid = np.array([cidx[c] for c in ch], np.int32)
        self.cls = np.array(cl, np.int16); self.file = np.array(fl, np.int16)
        self.line = np.array(ln, np.int32); self.col = np.array(co, np.int32)
        self.home = np.stack([hx, hy, np.zeros(self.n)], -1).astype(np.float32)
        self.italic = self.cls == S.CLASSES.index("com")
        self.syntax = np.stack([S.THEME[c] for c in S.CLASSES])[self.cls].astype(np.float32)
        key = np.array([hash_u32(f"{rel[f]}:{l}:{c}") for f, l, c in zip(fl, ln, co)], np.uint64)
        self.hash = (key % 1000003).astype(np.float64) / 1000003.0          # a fixed random number per character
        self.hash2 = ((key // 1000003) % 999983).astype(np.float64) / 999983.0
        self.main = self.file == len(files) - 1
        row = np.round((self.home[:, 1] - S.TOP - 11 + S.MIDLINE * S.FS) / S.LH).astype(np.int32)
        self.row = row
        self.viewport = self.main & (row >= 0) & (row < S.ROWS) & (self.home[:, 0] < S.W)
        self.typed = self.main & (self.line == len(main_lines))          # r u n ( ) : typed during the first half second
        self.typed_order = np.argsort(np.where(self.typed, self.col, 1 << 30))[: int(self.typed.sum())]
        self.main_lines, self.main_cls, self.n_main = main_lines, main_cls, len(main_lines)
        lastline = main_lines[-1]; indent = len(lastline) - len(lastline.lstrip())
        self.caret_col0 = indent                                          # caret column before run() is typed
        self.caret_home = np.array([S.TEXT_X + indent * S.CW, S.TOP + S.CARET_ROW * S.LH + S.LH / 2, 0.0], np.float32)
        self.order = np.lexsort((self.col, self.line, self.file))         # codebase reading order (already sorted)
        self.signature = hashlib.sha1("".join(texts).encode()).hexdigest()[:12]

    # ---- conveniences for scenes
    def run_of(self, count, start=0.0):
        """`count` glyph indices in reading order starting at fraction `start` of the codebase (wraps): readable code"""
        s = int(start * self.n) % self.n; return np.arange(s, s + count) % self.n

    def text_of(self, idx):
        return "".join(self.ch[idx])


def hash_u32(s):
    return int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "little")


@functools.lru_cache(maxsize=None)
def load(n=N_GLYPHS):
    """the material, built once per process"""
    return Material(n)
