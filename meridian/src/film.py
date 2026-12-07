"""film.py -- MERIDIAN.  Sixty seconds, one camera, eight places on Earth and above it, all of them code.

    0 -  7   GLACIER CAVE   dawn in a vault of blue ice; a frozen waterfall; the sunrise floods the cave with gold
    7 - 14   VOLCANIC COAST out of the mouth onto black sand: a wave rises, breaks, and strikes the lava in gold steam
   14 - 21   TEA TERRACES   the steam is the valley's mist: monsoon, a hedge we read, the sun lighting row by row
   21 - 28   SALT FLATS     the flooded paddies flatten into a mirror; sunset; flamingos take flight
   28 - 35   SLOT CANYON    the red deepens to rock: beams, pouring sand, the rush up into blinding sky
   35 - 43   KELP FOREST    the sky is the sea's surface: kelp, a shoal, a whale shark; bubbles rise
   43 - 51   MEGACITY       the bubbles are windows: rain, neon, trains, the dive and the climb into cloud
   51 - 60   EDGE OF SPACE  the curve of the Earth, cities, aurora, the dawn line; the fall home into the cave

Every place is a module of its own (world/<place>.py) whose glyphs are its own source.  The cave opens onto the
coast through its own mouth (the coast is drawn wherever the ice is open: one camera, one set of coordinates);
every other pair of places meets inside light or vapour that fills the frame in both -- mist, the mirror's glare,
the blinding sky, the bubbles, the cloud deck -- where the picture passes from one to the other over 1.2 s.
Each place's light is exposed by its own exposure before the mix, so brightness never jumps.  The last frame is
exactly the first.
"""
import numpy as np
from .engine import style as S, lens
from . import journey as J
from .world import glacier, volcano, terraces, saltflat, canyon, kelp, city, space

FPS = S.FPS
NFRAMES = S.NFRAMES
LAST = J.LAST

#            name         module      on screen
SCENES = [("glacier",   glacier,   (0.0, 8.2)),
          ("volcano",   volcano,   (7.0, 14.6)),
          ("terraces",  terraces,  (13.4, 21.6)),
          ("saltflat",  saltflat,  (20.4, 28.6)),
          ("canyon",    canyon,    (27.4, 35.6)),
          ("kelp",      kelp,      (34.4, 43.6)),
          ("city",      city,      (42.4, 51.6)),
          ("space",     space,     (50.4, 58.0)),
          ("return",    glacier,   (56.8, LAST + 1.0))]
BRIDGES = [(7.0, 8.2), (13.4, 14.6), (20.4, 21.6), (27.4, 28.6), (34.4, 35.6), (42.4, 43.6), (50.4, 51.6), (56.8, 58.0)]
PORTAL = (3.4, 4.6)                                # the coast fades up in the cave's mouth as the sun rises
EXIT = (6.0, 8.2)                                  # the look passes from the cave's to the coast's as we fly out
WORLDS = [glacier, volcano, terraces, saltflat, canyon, kelp, city, space]


def sss(x):
    x = float(np.clip(x, 0, 1)); return x * x * x * (x * (6 * x - 15) + 10)


def active(t):
    """the scenes on screen at time t, with their weights (they sum to one)"""
    out = [[n, m, 1.0] for n, m, (a, b) in SCENES if a - 1e-9 <= t < b - 1e-9]
    if len(out) == 2:
        a, b = next(br for br in BRIDGES if br[0] - 1e-9 <= t <= br[1] + 1e-9)
        w = sss((t - a) / (b - a))
        out[0][2], out[1][2] = 1 - w, w
    return out


def _looks(t):
    """[(weight, look dict)] for the scene mix at t (the cave's exit blends the cave's look into the coast's)"""
    out = []
    for name, mod, w in active(t):
        if name == "glacier" and t >= EXIT[0]:
            k = sss((t - EXIT[0]) / (EXIT[1] - EXIT[0]))
            out += [(w * (1 - k), glacier.look(t)), (w * k, volcano.look(t))]
        else:
            out.append((w, mod.look(t)))
    return out


def look(t):
    L = {}
    for w, items in _looks(t):
        for k, v in items.items():
            L[k] = L.get(k, 0.0) + w * np.asarray(v, np.float64)
    return {k: (tuple(v.tolist()) if np.ndim(v) else float(v)) for k, v in L.items()}


_COAST = {}
def _coast(t):
    """the coast's picture at t (used twice during the walk out of the cave: once through the mouth, once alone)"""
    if t not in _COAST:
        _COAST.clear(); _COAST[t] = volcano.hdr(t)
    return _COAST[t]


def hdr(t):
    """the scenes' light, each already multiplied by its own exposure"""
    img = None
    for name, mod, w in active(t):
        if w <= 1e-4: continue
        e = mod.look(t)["exposure"]
        if name == "glacier" and t >= EXIT[0]:
            k = sss((t - EXIT[0]) / (EXIT[1] - EXIT[0]))
            e = glacier.look(t)["exposure"] * (1 - k) + volcano.look(t)["exposure"] * k
        if name == "glacier" and t >= PORTAL[0] and t < 40:
            k = sss((t - PORTAL[0]) / (PORTAL[1] - PORTAL[0]))
            x = glacier.hdr(t, outside=_coast(t) * (k * volcano.look(t)["exposure"] / e))
        elif name == "volcano":
            x = _coast(t)
        else:
            x = mod.hdr(t)
        if isinstance(x, tuple): x = x[0]
        x = x * (w * e)
        img = x if img is None else img + x
    return img


def time_of(k):
    k = int(k) % NFRAMES
    return 0.0 if k == NFRAMES - 1 else k / FPS    # the last frame shows the first frame's instant


def frame(k, raw=False):
    """frame k of the film (0..1799) as an 8-bit image; frame 1799 is frame 0"""
    t = time_of(k)
    img = np.nan_to_num(hdr(t), nan=0.0, posinf=0.0, neginf=0.0)
    if raw: return img
    L = look(t); L["exposure"] = 1.0
    return lens.finish(img, int(k) % (NFRAMES - 1), L)


def warm():
    for m in WORLDS:
        if hasattr(m, "warm"): m.warm()
