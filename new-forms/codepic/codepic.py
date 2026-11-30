#!/usr/bin/env python3
# codepic.py -- THE CODE IS THE PICTURE.  This program opens its own source file, sets it in a code editor, and then recolours,
# re-weights and nudges every character it finds until, from across the room, the listing is a humpback whale swimming through
# it.  Up close it is still code: every glyph is a real character of this file, in its real place, give or take a few pixels.
# Nothing else is drawn.  No sprite, no mask, no image file: the whale exists only as syntax colour, font weight and position.
import io, os, sys, math, keyword, builtins, tokenize, subprocess     # Margin notes, read top to bottom. This column is a comment
import numpy as np                                                    # that runs down the right side of the program, the way a
from PIL import Image, ImageDraw, ImageFont                           # scholar writes in the margin of a book. It is here for two
from scipy.ndimage import gaussian_filter, zoom                       # reasons. The first is honest: a picture made of text needs
                                                                      # text everywhere, and code alone is ragged, all indentation
SRC = open(os.path.abspath(__file__), encoding="utf-8").read()        # <- the only "image data" this film has: its own text
W, H, FPS, DUR, SS = 1080, 1350, 30, 2.5, 2                           # frame size, frame rate, seconds, supersampling factor
FS, LH, GUT, TOP = 13, 16, 44, 3                                      # font px, line height px, gutter width, top margin
CW = 15.59375 / SS                                                    # JetBrains Mono advance at 26 px (2x), i.e. 0.6 em
FONT = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-%s.ttf"   # and short lines, full of holes. The second is that a
WEIGHTS = ["ExtraLight", "Regular", "Bold", "ExtraBold", "Italic"]   # weight is a brush: light = shadow, extra-bold = highlight
THEME = dict(kw=(187, 154, 247), str=(158, 206, 106), num=(255, 158, 100), com=(92, 102, 145), op=(137, 221, 255),   # program
             bi=(122, 162, 247), fn=(125, 207, 255), name=(192, 202, 245))   # a quiet night theme, the editor's own colours
L, TAIL_HZ, FAT = 880.0, 0.72, 1.32                                              # whale length in px, tail-beat frequency
                                                                      # which draws itself ought to say what it is doing while it
                                                                      # does it. So: you are looking at a file called codepic.py.
def ss(x, a, b):                                                      # When it runs, it opens itself, reads every character it
    x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)   # contains, asks Python's own tokenizer what each one is
                                                                      # (keyword, string, number, name, operator, comment) and
                                                                      # paints it in the colours a code editor would use. For
def whale(px, py, t):                                                 # three tenths of a second that is all you see: an editor, a
    """the humpback, as a field over character positions: returns (inside 0..1, light 0..1, kind, vertical nudge in px)"""
    ph = 2 * math.pi * TAIL_HZ * t + 0.6                              # caret blinking on line seven, a listing like any other.
    ox, oy, th = 150 - 44 * t, 455 + 10 * math.sin(1.4 * t), 0.30 + 0.03 * math.sin(ph - 1.2)       # snout position, pitch
    lx = (px - ox) * math.cos(th) + (py - oy) * math.sin(th); ly = -(px - ox) * math.sin(th) + (py - oy) * math.cos(th)
    u = lx / L                                                        # Then every character begins to drift. It lifts a few
    amp = lambda q: 0.085 * L * ss(q, 0.38, 1.0) ** 1.4               # pixels, wanders, and settles back almost exactly where it
    yc = lambda q: amp(q) * np.sin(ph - 3.6 * q) - 0.25 * amp(0.93) * math.sin(ph - 3.3)         # travelling body wave
    U = [0, .015, .05, .10, .18, .28, .40, .52, .62, .72, .82, .89, .94]   # was, but by the time it lands it has been given a new
    top = np.interp(u, U, [0, .016, .036, .055, .071, .081, .084, .080, .070, .052, .032, .019, .015]) * L * FAT   # colour, a new
    top += 0.018 * L * np.exp(-((u - 0.655) / 0.025) ** 2)                                         # small dorsal fin
    bot = np.interp(u, U, [0, .020, .044, .072, .094, .104, .098, .082, .062, .042, .025, .016, .013]) * L * FAT   # weight and a
    d = ly - yc(u); v = np.where(d < 0, d / np.maximum(top, 1e-3), d / np.maximum(bot, 1e-3))   # small vertical nudge. The whale
    sd = np.minimum(np.minimum(top - np.abs(np.minimum(d, 0)), bot - np.maximum(d, 0)), np.minimum(lx, (0.95 - u) * L))
    body = ss(sd, -3.0, 4.0)                                          # is nothing but those three choices made nearly seven
    light = 0.42 + 0.52 * ss(v, -0.35, 0.55) + 0.55 * np.exp(-((v + 0.93) / 0.16) ** 2)         # countershading + rim light
    groove = ss(u, 0.03, 0.08) * (1 - ss(u, 0.38, 0.52)) * ss(v, 0.22, 0.40)                       # throat grooves, two rows apart
    light = light * (1 - groove * 0.32 * (1 - np.cos(2 * np.pi * d / 32.0)) / 2)   # thousand times. Characters inside the body
    light = np.where((u > .05) & (u < .17) & (v < -.55), light + 0.3 * (np.sin(u * 150) > .6), light)   # knobs on the head
    ex, ey = 0.205 * L, yc(0.205) + 0.012 * L                                                   # the eye
    eye = np.exp(-(((lx - ex) / 7.0) ** 2 + ((ly - ey) / 6.0) ** 2))   # turn steel blue on the back and pale on the belly, the
    mouth = np.exp(-((ly - (yc(u) + 0.004 * L + 0.11 * L * np.clip(u / 0.24, 0, 1) ** 1.6)) / 3.0) ** 2) * (u < 0.24) * (u > 0.01)
    light = light * (1 - 0.85 * eye) * (1 - 0.6 * mouth)              # way real humpbacks are countershaded so that from above
    kind = np.where(groove > 0.5, 1, 0)                               # they vanish into the dark and from below they vanish into
    # flukes: a crescent hinged at the peduncle, pitched by the local slope of the wave (so the tail visibly beats)
    q = 0.93; tx, ty = q * L, yc(q); slope = (yc(q + 0.01) - yc(q - 0.01)) / (0.02 * L)   # the light. The pleated grooves of the
    al = math.atan(slope) * 1.7                                       # throat are every other line of text dimmed. The long
    fx = (lx - tx) * math.cos(al) + (ly - ty) * math.sin(al); fy = -(lx - tx) * math.sin(al) + (ly - ty) * math.cos(al)
    s_ = np.abs(fy) / (0.12 * L)                                      # pectoral fin, which in a humpback can reach a third of the
    front, back = 0.12 * L * s_ ** 1.4 - 0.01 * L, 0.075 * L + 0.085 * L * s_ ** 2.2 - 0.012 * L * np.exp(-(s_ / 0.12) ** 2)
    fsd = np.minimum(np.minimum(fx - front, back - fx), (1 - s_) * 0.12 * L)   # body length and is the reason for its scientific
    fl = ss(fsd, -3.0, 4.0) * (fx > -0.03 * L)                        # name, Megaptera, big wing, is the brightest code on the
    # pectoral fin: long, pale, knobbed leading edge, sculling slowly
    rx, ry = 0.27 * L, yc(0.27) + 0.07 * L; be = 1.05 + 0.13 * math.sin(0.5 * ph + 1.0)   # screen, set in extra bold. The eye is
    sx = (lx - rx) * math.cos(be) + (ly - ry) * math.sin(be); sy = -(lx - rx) * math.sin(be) + (ly - ry) * math.cos(be)
    sp = sx / (0.32 * L); wid = 0.040 * L * (1 - np.clip(sp, 0, 1)) ** 0.55 * (0.75 + 0.25 * ss(sp, 0, .15))   # a few characters
    wid = wid + 0.006 * L * (np.sin(sp * 38) > 0.2) * (sy < 0)        # turned almost black. Everything outside the whale is the
    fin = ss(np.minimum(wid - np.abs(sy), np.minimum(sx, (1 - sp) * 0.32 * L)), -3.0, 4.0)   # sea: light weights, deep teal, with
    inside = np.maximum(np.maximum(body, fl), fin)                    # slanting bands of brighter characters for the shafts of
    light = np.where(fin > body, 0.98 - 0.25 * ss(sy, 0, wid + 1e-3), np.where(fl > body, 0.62 + 0.4 * ss(-np.abs(fsd), -6, -1), light))
    kind = np.where(fin > body, 2, np.where(fl > body, 3, kind))      # sun that come down through the water, and rings of
    nudge = np.where(inside > 0.5, np.clip(0.35 * (yc(np.clip(u, 0, 1)) - yc(0.0)), -5, 5), 0.0)  # text lines bend with the body
    return inside, np.clip(light, 0, 1.3), kind, nudge, (ox + 0.04 * L, oy + 0.01 * L)   # characters for bubbles rising from the
                                                                      # mouth. Nothing is painted behind the text. There is no
                                                                      # sprite, no mask, no image file anywhere: the whale exists
def ocean(px, py, t, mouth):                                          # only as a function, whale(), that is evaluated at the
    """the water around the whale: god rays sliding through the listing, depth falloff, and bubbles made of characters"""
    rays = np.maximum(0, np.sin(0.011 * (px - 0.42 * py) + 0.35 * t)) ** 6 * (1.15 - py / H) + 0.5 * np.maximum(0, np.sin(0.023 * (px - 0.42 * py) - 1.3 + 0.2 * t)) ** 8 * (1 - py / H)
    lum = 0.22 + 0.26 * rays * 1.0 + 0.10 * (1 - py / H)              # position of each glyph, and that function is written in
    bub = np.zeros_like(px)                                           # the very lines it lights up. Look closely at the brightest
    for k, (dx, r, sp) in enumerate([(-10, 15, 110), (14, 9, 140), (-4, 22, 90), (20, 7, 160), (2, 12, 125)]):   # text and you
        cy = mouth[1] - 40 - sp * (t - 0.25 - 0.17 * k); cx = mouth[0] + dx + 8 * math.sin(3 * t + k)   # will probably find you
        bub = np.maximum(bub, np.exp(-((np.hypot(px - cx, py - cy) - r) / 3.2) ** 2) * (t > 0.25 + 0.17 * k))   # are reading the
    return lum, bub                                                   # arithmetic of the tail. The tail beats because a
                                                                      # travelling wave runs down the body, growing from nothing
                                                                      # at the head to its full height at the flukes, and the
def tokens(src):                                                      # flukes pitch with the slope of that wave, which is how a
    """syntax-highlight classes for every character of the source, straight from Python's own tokenizer"""   # whale swims: up and
    lines = src.split("\n"); cls = [["name"] * len(s) for s in lines]; prev = ""   # down, not side to side like a fish.
    for tk in tokenize.generate_tokens(io.StringIO(src).readline):    # Characters near the body ride the wave a little, so the
        s, k = tk.string, tk.type                                     # lines of code inside the whale bend with it, and the sea
        c = {tokenize.COMMENT: "com", tokenize.STRING: "str", tokenize.NUMBER: "num", tokenize.OP: "op"}.get(k)   # around it
        if k == tokenize.NAME:                                        # wobbles as if seen through water. Up close it all still
            c = "fn" if prev in ("def", "class") else "kw" if keyword.iskeyword(s) else "bi" if hasattr(builtins, s) or s == "np" else "name"
        prev = s if k == tokenize.NAME else prev if k in (tokenize.NL, tokenize.COMMENT) else ""   # reads as code, because it is
        if c:                                                         # code, in its own place, in its own order, shifted by at
            (r0, c0), (r1, c1) = tk.start, tk.end                     # most a few pixels. From across the room the code goes away
            for r in range(r0, r1 + 1):                               # and the whale is left. That is the whole trick, and the
                a, b = (c0 if r == r0 else 0), (c1 if r == r1 else len(lines[r - 1])); cls[r - 1][a:b] = [c] * (b - a)
    return lines, cls                                                 # reason it works is the same reason a newspaper photo
                                                                      # works: your eye averages small marks into tone. Here the
                                                                      # marks happen to be a program. The glyphs are JetBrains
def layout():                                                         # Mono at thirteen pixels, rendered at twice the size and
    """lay the source out like an editor would; if it runs out of lines before the screen does, it wraps round to line 1"""
    lines, cls = tokens(SRC.rstrip("\n")); n, cols = len(lines), int((W - GUT - 10) / CW); G = []   # averaged down so they stay
    for row in range(int((H - TOP) / LH)):                            # crisp while they move by half pixels, and the brightest
        i = row % n                                                   # ones are allowed to bloom a little, like light in water.
        for col, ch in enumerate(lines[i][:cols]):                    # It takes a couple of minutes on four cores to make two and
            if not ch.isspace():                                      # a half seconds of film. If you change a single line of
                G.append((GUT + 8 + col * CW, TOP + row * LH, ch, cls[i][col], row, col))   # this file, the whale changes too,
    x, y, ch, cl, row, col = zip(*G)                                  # because the whale is made of this file. Thank you for
    return np.array(x), np.array(y), list(ch), list(cl), np.array(row), np.array(col), n   # reading the margin. The rest of the
                                                                      # listing is the editor itself: the tokenizer, the layout,
                                                                      # the glyph atlas and the frame loop that writes every
def atlas(chars):                                                     # picture straight into the video encoder.
    """every glyph of every weight, rendered once, anti-aliased, at 2x"""
    A = {}
    for wi, wname in enumerate(WEIGHTS):
        f = ImageFont.truetype(FONT % wname, FS * SS)
        for ch in set(chars):
            im = Image.new("L", (int(CW * SS) + 10, LH * SS + 10)); ImageDraw.Draw(im).text((5, 5 + 24), ch, 255, font=f, anchor="ls")
            A[ch, wi] = np.asarray(im, np.float32) / 255
    return A


def frame(t, G, A):
    x, y, ch, cl, row, col, n = G
    cx, cy = x + CW / 2, y + LH / 2
    ins, wl, kind, nudge, mouth = whale(cx, cy, t)
    ol, bub = ocean(cx, cy, t, mouth)
    h = np.sin(row * 12.9898 + col * 78.233) * 43758.5453 % 1.0                 # a fixed random number per character
    p = ss(t - 0.30 - 0.42 * np.clip(np.hypot(cx - 520, cy - 640) / 700, 0, 1) - 0.12 * h, 0.0, 0.5)   # 0 = editor, 1 = picture
    syn = np.array([THEME[c] for c in cl], np.float32) / 255
    lum = np.where(ins > 0.02, ins * wl + (1 - ins) * ol, ol); lum = np.maximum(lum, 0.95 * bub)
    deep = np.array([0.20, 0.42, 0.62], np.float32); steel = np.array([0.42, 0.62, 0.92], np.float32)
    pale = np.array([0.86, 0.94, 1.00], np.float32)
    whale_col = steel[None] * (1 - ss(wl, 0.45, 0.95))[:, None] + pale[None] * ss(wl, 0.45, 0.95)[:, None]
    tgt = (deep[None] * (1 - ins)[:, None] + whale_col * ins[:, None]) * 0.8 + syn * 0.2              # keep a trace of the syntax hue
    gain = ins * (0.80 + 0.90 * wl ** 1.2) + (1 - ins) * (0.10 + 0.85 * ol ** 2) + 0.9 * bub          # the picture is brightness
    col_ = (syn * 0.92)[:, :] * (1 - p)[:, None] + (tgt * gain[:, None]) * p[:, None]
    wt = np.where(np.array(cl) == "com", 4, 1)                                                     # comments in italic
    wimg = np.where(lum * (0.35 + 0.65 * ins) > 0.72, 3, np.where(ins > 0.5, 2, np.where(lum > 0.42, 1, 0)))
    wt = np.where(p > 0.5, wimg, wt)
    drift = np.sin(p * math.pi) * 7.0                                                              # chars lift, swirl, settle
    dx = drift * np.cos(h * 6.283 + 2 * t); dy = drift * np.sin(h * 6.283 + 2 * t) + nudge * p
    dx = dx + p * (1 - ins) * 1.2 * np.sin(0.02 * cy + 2.2 * t)                                    # water refracts the rest
    C = np.zeros((H * SS, W * SS, 3), np.float32); C[:] = np.array([0.020, 0.026, 0.048]) * (1.0 - 0.35 * np.linspace(0, 1, H * SS))[:, None, None]
    tp = ss(t, 0.25, 0.75)
    hl = 6 * LH + TOP                                                                              # editor current-line bar
    C[hl * SS:(hl + LH) * SS, GUT * SS:] += (1 - tp) * np.array([0.022, 0.026, 0.05], np.float32)
    for i in np.argsort(lum):
        a = A[ch[i], int(wt[i])]; X = int(round((x[i] + dx[i]) * SS)) - 5; Y = int(round((y[i] + dy[i]) * SS)) - 5
        y0, x0 = max(Y, 0), max(X, 0); y1, x1 = min(Y + a.shape[0], H * SS), min(X + a.shape[1], W * SS)
        if y1 > y0 and x1 > x0:
            c = C[y0:y1, x0:x1]; c += a[y0 - Y:y1 - Y, x0 - X:x1 - X, None] * (col_[i] - c)
    for r in range(int((H - TOP) / LH)):                                                           # gutter: line numbers, dim
        num = str(r % n + 1); g = (0.20 - 0.12 * tp) * np.array([0.55, 0.6, 0.8], np.float32)
        for k, d_ in enumerate(num):
            a = A[d_, 0]; X = int((GUT - 6 - (len(num) - k) * CW) * SS) - 5; Y = (TOP + r * LH) * SS - 5
            y0 = max(Y, 0); c = C[y0:Y + a.shape[0], X:X + a.shape[1]]; c += a[y0 - Y:y0 - Y + c.shape[0], :c.shape[1], None] * (g - c)
    if t < 0.62 and (t * 2.2) % 1 < 0.6:                                                           # blinking caret
        C[(hl + 2) * SS:(hl + LH - 2) * SS, int((GUT + 8 + 62 * CW) * SS):int((GUT + 8 + 62 * CW) * SS) + 3] = (1 - tp) * 0.8
    img = C.reshape(H, SS, W, SS, 3).mean((1, 3))
    sm = img.reshape(H // 6, 6, W // 6, 6, 3).mean((1, 3)); b = np.clip(sm - 0.30, 0, None)
    glow = sum(w_ * np.stack([gaussian_filter(b[..., k], s_) for k in range(3)], -1) for s_, w_ in ((1.2, 1.1), (4, 0.8), (11, 0.45)))
    img = img + zoom(glow, (6, 6, 1), order=1)
    img = img / (1 + 0.35 * np.maximum(img - 0.6, 0))                                              # soft shoulder, no clipping
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__)); G = layout(); A = atlas(G[2] + list("0123456789"))
    if len(sys.argv) > 1:                                                                          # stills: python codepic.py 0.1 1.5
        for a in sys.argv[1:]:
            Image.fromarray(frame(float(a), G, A)).save(os.environ.get("OUT", here) + "/still_" + a + ".png")
        sys.exit()
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                           os.path.join(here, "codepic.mp4")], stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)):
        ff.stdin.write(frame((i + 0.5) / FPS, G, A).tobytes())
    ff.stdin.close(); ff.wait()
