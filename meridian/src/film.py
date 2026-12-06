"""film.py -- SOURCE II: ATLAS.  Forty seconds, one camera, six places on Earth at night, all of them code.

    0 -  7   THE FJORD    the northern lights; the corona bursts and its rays stream down to us as rain
    7 - 14   KYOTO        the same rain, in lantern light, on a path through a tunnel of vermilion gates
   14 - 21   THE DESERT   out through the light of the last lantern into the light of a huge moon; dunes, a caravan,
                          the Milky Way and a falling star; the wind takes the crest and the sand streams past us
   21 - 28   THE OCEAN    the streams become spray: a beach where the waves break in living blue light
   28 - 35   THE CITY     through a wave into rain and neon; the city writes its windows line by line; we rise
   35 - 40   ABOVE        through the cloud deck to the edge of space, the aurora on the curve of the Earth;
                          we tip over, fall through the light and land in the fjord on the film's first frame

Every place is a module of its own (world/<place>.py) whose glyphs are its own source.  Places meet only in light:
for about half a second each pair is rendered together while something luminous fills the frame in both (rain,
the lantern and the moon, streaming sand and spray, spray and neon rain, cloud, the aurora), and the picture passes
from one to the other inside that light.  The last frame is exactly the first.
"""
import numpy as np
from .engine import style as S, lens
from .world import fjord, kyoto, desert, ocean, city, above

FPS = S.FPS
NFRAMES = 1200
DURATION = NFRAMES / FPS
LAST = (NFRAMES - 1) / FPS                        # the last frame is fjord time 0: frame 0 again

#            name      module  local time = t - offset    on screen
SCENES = [("fjord",   fjord,   0.0,                    (0.0, 7.2)),
          ("kyoto",   kyoto,   6.4,                    (6.2, 14.5)),
          ("desert",  desert,  13.6,                   (13.3, 21.4)),
          ("ocean",   ocean,   20.6,                   (20.4, 28.4)),
          ("city",    city,    27.6,                   (27.4, 35.4)),
          ("above",   above,   34.6,                   (34.4, 39.4)),
          ("return",  fjord,   LAST,                   (38.6, DURATION))]
# every hand-off is a smootherstep cross-dissolve of 1.0 to 1.2 s, inside light that fills the frame in both places
BRIDGES = [(6.2, 7.2), (13.3, 14.5), (20.4, 21.4), (27.4, 28.4), (34.4, 35.4), (38.6, 39.4)]
from .score import SYNC                           # one sync map for picture and sound


def active(t):
    """the scenes on screen at time t, with their weights (they sum to one)"""
    out = []
    for name, mod, off, (a, b) in SCENES:
        if a - 1e-9 <= t < b + 1e-9: out.append([name, mod, off, 1.0])
    if len(out) == 2:
        a, b = next(br for br in BRIDGES if br[0] - 1e-9 <= t <= br[1] + 1e-9)
        w = float(np.clip((t - a) / (b - a), 0, 1)); w = w * w * w * (w * (6 * w - 15) + 10)
        out[0][3], out[1][3] = 1 - w, w
    return out


def look(t):
    L = {}
    for name, mod, off, w in active(t):
        items = mod.look(t - off) if hasattr(mod, "look") else mod.LOOK
        for k, v in items.items(): L[k] = L.get(k, 0.0) + w * v
    return L


def hdr(t):
    img = None
    for name, mod, off, w in active(t):
        if w <= 1e-4: continue
        x = mod.hdr(t - off) * w
        img = x if img is None else img + x
    return img


def frame(k, raw=False):
    """frame k of the film (0..1199) as an image; frame 1199 is frame 0"""
    k = int(k) % NFRAMES
    t = k / FPS
    if k == NFRAMES - 1: t = LAST                  # exactly fjord time 0
    img = hdr(t)
    if raw: return img
    L = look(t)
    return lens.finish(img, k % (NFRAMES - 1), L.pop("exposure", 1.0), L)
