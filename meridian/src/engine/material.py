"""material.py -- the only image data MERIDIAN has: its own source code.

Every .py file under src/ is read at runtime and classified character by character by Python's own tokenizer.  The
world asks for text in two forms:

  tape(start)    the whole program as one long line, lines joined by a few spaces, beginning at the file `start` and
                 wrapping round the codebase.  Spaces are kept (as -1), so a ray of the aurora or a ripple on the water
                 that is set from the tape is a readable line of code with its words apart.
  stream(start)  the same text with every space removed: for solid forms (a mountainside, a log wall) where a gap
                 would be a hole.

Each element of the world starts reading at its own file, so the aurora is set in the code that makes the aurora, the
water in water.py, the mountains in terrain.py; when an element needs more text than its file has, it reads on into
the rest of the program, and only when it has used the whole program does it begin again.
"""
import io, os, glob, keyword, builtins, tokenize, functools
import numpy as np
from . import style as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # .../meridian/src
MODULES = {"np", "math", "os", "sys", "io", "re", "json", "glob", "tokenize", "keyword", "builtins", "subprocess", "functools",
           "hashlib", "scipy", "PIL", "Image", "ImageDraw", "ImageFont", "cv2", "numba", "time", "wave", "string"}


def classify(src):
    """one syntax class per character, as an editor would colour it: straight from Python's own tokenizer"""
    lines = src.split("\n"); cls = [["name"] * len(s) for s in lines]; prev = ""
    try:
        for tk in tokenize.generate_tokens(io.StringIO(src).readline):
            s, k = tk.string, tk.type
            c = {tokenize.COMMENT: "com", tokenize.STRING: "str", tokenize.NUMBER: "num", tokenize.OP: "op"}.get(k)
            if k == tokenize.OP and s == "@" and prev == "": c = "deco"
            elif k == tokenize.NAME:
                c = ("fn" if prev in ("def", "class") else "kw" if keyword.iskeyword(s) else "self" if s in ("self", "cls")
                     else "bi" if hasattr(builtins, s) or s in MODULES else "name")
            if k not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT): prev = s
            if k in (tokenize.NL, tokenize.NEWLINE): prev = ""
            if c:
                (r0, c0), (r1, c1) = tk.start, tk.end
                for r in range(r0, r1 + 1):
                    if r - 1 >= len(lines): break
                    a, b = (c0 if r == r0 else 0), (c1 if r == r1 else len(lines[r - 1])); cls[r - 1][a:b] = [c] * (b - a)
    except (tokenize.TokenError, IndentationError, SyntaxError):           # a file mid-edit still has colours
        for r, s in enumerate(lines):
            h = s.find("#")
            if h >= 0: cls[r][h:] = ["com"] * (len(s) - h)
    return lines, cls


def source_files():
    return sorted(f for f in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True) if "__pycache__" not in f)


class Corpus:
    """the program, read once: per file its lines and per-character syntax classes"""

    def __init__(self):
        self.files = source_files()
        self.names = [os.path.relpath(f, ROOT) for f in self.files]
        self.lines, self.cls = [], []
        for f in self.files:
            ls, cs = classify(open(f, encoding="utf-8").read().replace("\t", "    "))
            self.lines.append(ls); self.cls.append(cs)
        self.charset = sorted(set("".join("".join(ls) for ls in self.lines)) - {" "})
        self.nonspace = sum(len(l.replace(" ", "")) for ls in self.lines for l in ls)

    def index_of(self, name):
        for i, n in enumerate(self.names):
            if n.endswith(name): return i
        return 0


@functools.lru_cache(maxsize=None)
def corpus():
    return Corpus()


@functools.lru_cache(maxsize=None)
def _tape(start, gap, keep_space, char_ids):
    """(characters, classes) of the whole program from file `start` on, as one line (see the module docstring)"""
    C = corpus(); i0 = C.index_of(start); idx = {c: k for k, c in enumerate(char_ids)}
    ch, cl = [], []
    for fi in list(range(i0, len(C.files))) + list(range(0, i0)):
        for s, c in zip(C.lines[fi], C.cls[fi]):
            body = s.strip()
            if not body: continue
            lead = len(s) - len(s.lstrip())
            for k, chr_ in enumerate(body):
                if chr_ == " ":
                    if keep_space: ch.append(-1); cl.append(0)
                    continue
                ch.append(idx[chr_]); cl.append(S.CLASSES.index(c[lead + k]))
            if keep_space: ch.extend([-1] * gap); cl.extend([0] * gap)
    return np.array(ch, np.int32), np.array(cl, np.int16)


def tape(start, atl, gap=3):
    """readable text with spaces as -1: character ids in the atlas `atl` and syntax classes"""
    return _tape(start, gap, True, tuple(atl.chars))


def stream(start, atl):
    """the same text with no spaces at all"""
    return _tape(start, 0, False, tuple(atl.chars))


def syntax_rgb():
    """(10, 3) display colours of the syntax classes"""
    return np.stack([S.THEME[c] for c in S.CLASSES]).astype(np.float32)


def line(name, contains, atl):
    """one line of one file, exactly as written (leading indent dropped, spaces kept as -1): the hero lines that the
    camera comes close enough to read.  Returns (character ids, syntax classes, text)."""
    C = corpus(); fi = C.index_of(name)
    for s, c in zip(C.lines[fi], C.cls[fi]):
        if contains in s:
            code = s.split("  #")[0] if "  #" in s else s                     # the code, not its comment
            body = code.strip(); lead = len(s) - len(s.lstrip())
            ids = np.array([-1 if ch == " " else atl.index[ch] for ch in body], np.int32)
            cl = np.array([S.CLASSES.index(c[lead + k]) for k in range(len(body))], np.int16)
            return ids, cl, body
    raise KeyError("no line containing %r in %s" % (contains, name))
