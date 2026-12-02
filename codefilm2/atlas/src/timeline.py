"""timeline.py -- the edit: six scenes on a 120 BPM grid, the beat-locked events, and the dispatch from a time to a
scene's state.  This table is the single source of truth; plan/edit.json and plan/beats.json are exported from it
(python -m src.timeline), and the score is written against the same numbers.

The grid: a beat every half second, a bar every two.  Enter is struck on the first downbeat at 0.5 s, so bars start
at 0.5 + 2n and the half second before it is the pickup in which the caret types run().  Forty seconds is exactly
twenty bars, so the film loops on the grid.
"""
import importlib, json, os
import numpy as np

BPM, BEAT, BAR, T0 = 120, 0.5, 2.0, 0.5           # T0: the first downbeat (Enter)
FPS, DURATION = 30, 40.0
NFRAMES = int(FPS * DURATION)                     # 1200 frames, t = k / 30

#        name           module              owner  start  end    what happens
SCENES = [("editor",      "scenes.editor",      "lead", 0.0,  2.5,  "the caret types run(); Enter on the downbeat lifts every character off the page"),
          ("deep",        "scenes.deep",        "A",    2.5,  10.5, "the characters rain down into an ocean; a humpback, a manta, a bait ball; into the eye; the breach"),
          ("menagerie",   "scenes.menagerie",   "A",    10.5, 16.5, "the splash becomes a murmuration that morphs on the beat: horse, tiger, hummingbird, koi, stag"),
          ("abstraction", "scenes.abstraction", "B",    16.5, 22.5, "the drop: antlers fracture into flow, a sphere turned inside out, interference, a mandala, a tunnel"),
          ("cathedral",   "scenes.cathedral",   "C",    22.5, 36.5, "the tunnel opens on a night square: a Gothic cathedral of code and a projection-mapped light show"),
          ("return",      "scenes.return_",     "lead", 36.5, 40.0, "every glyph lifts off the cathedral and streams home to its line and column; the caret blinks")]

BOUNDARIES = [(2.5, "B1", "weightless", "editor -> deep"), (10.5, "B2", "breach", "deep -> menagerie (inside A)"),
              (16.5, "B3", "stag", "menagerie -> abstraction"), (22.5, "B4", "tunnel", "abstraction -> cathedral"),
              (36.5, "B5", "cathedral", "cathedral -> return")]

# beat-locked events: (time, scene, event, sound).  The score plays every one of these; pictures must hit them.
EVENTS = [
    (0.10, "editor", "key r", "click"), (0.17, "editor", "key u", "click"), (0.24, "editor", "key n", "click"),
    (0.33, "editor", "key (", "click"), (0.40, "editor", "key )", "click"),
    (0.50, "editor", "ENTER: the caret drops a line and the ripple of lift-off leaves the caret", "bell"),
    (1.50, "editor", "the ripple crosses the top of the screen; the camera begins to lay the page back", "shimmer"),
    (2.50, "deep", "B1: the characters, weightless, begin to rain", "rain"),
    (3.50, "deep", "the swell forms: lines of code bend into rolling water", "swell"),
    (4.50, "deep", "the humpback enters (first call)", "whale call"),
    (5.50, "deep", "the manta banks past in the foreground", "whoosh"),
    (6.50, "deep", "bait ball swirls and splits around the whale (second call)", "whale call"),
    (7.50, "deep", "push into the whale's eye: legible code", "swell"),
    (8.50, "deep", "pull out; the whale turns upward", "whale call"),
    (10.0, "deep", "the breach", "riser"),
    (10.50, "menagerie", "B2: splash scatters into a murmuration", "splash"),
    (11.50, "menagerie", "morph: galloping horse", "morph"), (12.50, "menagerie", "morph: leaping tiger", "morph"),
    (13.50, "menagerie", "morph: hummingbird at a flower", "morph"), (14.50, "menagerie", "morph: koi circling", "morph"),
    (15.50, "menagerie", "morph: stag; antlers grow like branching code through 16.5", "morph"),
    (16.50, "abstraction", "B3 THE DROP: antlers fracture into a flow field of syntax colour", "drop"),
    (17.50, "abstraction", "a sphere of code forms and rotates", "kick"),
    (18.50, "abstraction", "the sphere turns inside out", "kick+snare"),
    (19.50, "abstraction", "interference waves", "kick"),
    (20.50, "abstraction", "a sacred-geometry mandala blooms", "kick+snare"),
    (21.50, "abstraction", "rings of text form a tunnel; the camera dives in", "riser"),
    (22.50, "cathedral", "B4: the tunnel opens onto a night square", "organ chord"),
    (24.50, "cathedral", "the full facade: crane up the spire", "organ chord"),
    (26.50, "cathedral", "light show: scanning lines trace every arch", "organ chord"),
    (28.50, "cathedral", "stones fall out of the wall and rebuild", "organ chord"),
    (30.50, "cathedral", "push into the rose window: kaleidoscope; stained glass floods the windows", "organ chord + choir"),
    (32.50, "cathedral", "colour waves climb the spire; the building breathes and turns transparent", "organ chord + choir"),
    (34.50, "cathedral", "FINALE: the whole facade bursts into colour, the crowd lit in its glow", "tutti"),
    (36.50, "return", "B5: every glyph lifts off the cathedral (reverse ripple)", "release"),
    (38.50, "return", "glyphs land home in a cascade converging on the caret", "key clicks"),
    (39.40, "return", "the last glyph lands; the caret blinks", "silence")]


def beat_index(t):
    return np.floor((np.asarray(t) - T0) / BEAT + 1e-9).astype(int)

def beat_phase(t):
    """0..1 position inside the current beat (0 = on the beat)"""
    x = (np.asarray(t) - T0) / BEAT; return x - np.floor(x)

def bar_phase(t):
    x = (np.asarray(t) - T0) / BAR; return x - np.floor(x)

def beat_time(k):
    return T0 + BEAT * k

def bar_time(n):
    """start of bar n (1-based): bar 1 starts on Enter at 0.5 s"""
    return T0 + BAR * (n - 1)

def beats(t0=0.0, t1=DURATION):
    k0, k1 = int(np.ceil((t0 - T0) / BEAT)), int(np.floor((t1 - T0) / BEAT))
    return [beat_time(k) for k in range(k0, k1 + 1)]

def scene_at(t):
    for s in SCENES:
        if s[3] <= t < s[4]: return s
    return SCENES[-1]

def scene(name):
    for s in SCENES:
        if s[0] == name: return s
    raise KeyError(name)


_MODS = {}
def module(name):
    """the scene's module, or None if it has not been written yet"""
    s = scene(name)
    if name not in _MODS:
        try: _MODS[name] = importlib.import_module("src." + s[1])
        except ModuleNotFoundError as e:
            if ("src." + s[1]) not in str(e) and s[1].split(".")[-1] not in str(e): raise
            _MODS[name] = None
    return _MODS[name]


def state_at(t):
    """the GlyphState of the film at time t: the scene that owns t, or a stand-in flight between its boundaries"""
    from . import boundaries
    s = scene_at(t); m = module(s[0])
    if m is not None and hasattr(m, "state"): return m.state(t)
    return boundaries.standin(s[0], t)


def export(root=None):
    root = root or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plan")
    os.makedirs(root, exist_ok=True)
    edit = dict(fps=FPS, duration=DURATION, frames=NFRAMES, bpm=BPM, beat=BEAT, bar=BAR, first_downbeat=T0,
                resolution=[1080, 1350],
                scenes=[dict(name=n, module="src." + m, owner=o, start=a, end=b, frames=[int(round(a * FPS)), int(round(b * FPS))],
                             bars=[(a - T0) / BAR + 1, (b - T0) / BAR + 1], what=w) for n, m, o, a, b, w in SCENES],
                boundaries=[dict(time=t, id=i, name=n, joins=j, frame=int(round(t * FPS))) for t, i, n, j in BOUNDARIES],
                events=[dict(time=t, frame=int(round(t * FPS)), scene=s, event=e, sound=snd) for t, s, e, snd in EVENTS])
    json.dump(edit, open(os.path.join(root, "edit.json"), "w"), indent=1)
    bl = [dict(time=round(b, 3), frame=int(round(b * FPS)), beat=int(beat_index(b)), bar=int((b - T0) // BAR) + 1,
               beat_in_bar=int(beat_index(b) % 4) + 1, downbeat=bool(beat_index(b) % 4 == 0)) for b in beats(0, DURATION)]
    return edit, bl


if __name__ == "__main__":
    e, bl = export()
    print(json.dumps(e["scenes"], indent=1))
