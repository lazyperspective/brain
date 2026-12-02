"""source.py -- SOURCE, a forty-second film in which every pixel is a character of the film's own source code.

This is the file you see in the editor in the first frame.  Its last line, run(), is the one the caret types; when
Enter is struck the film begins, and when the film ends every character has flown home to the line and column it
left, so the last frame is the first.  The program reads every .py file under src/ (this one, the glyph engine, the
scenes, the joins between them) and those characters are the only material it has: no image, no sprite, no shape.
The ocean, the whale, the animals, the abstraction and the cathedral are all this text, recoloured, re-weighted,
moved and lit.  Run it with  python -m src.source  (or python assemble.py), and it writes out/source.mp4.
"""
import os, sys, subprocess, time                                                             # Margin notes, to be read top to bottom. You are
import numpy as np                                                                           # looking at the last page of source.py, the file
from .engine import style, material, atlas, render, video                                    # that makes the film you are watching. In a moment
from . import timeline                                                                       # the caret will type run(), and Enter will fall on
                                                                                             # the first beat of the score. From then on nothing
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))                           # is drawn but these characters.
OUT = os.path.join(HERE, "out")                                                              #
FILM, SILENT = os.path.join(OUT, "source.mp4"), os.path.join(OUT, "source_silent.mp4")       # The program opens every Python file it is made of:
SCORE = os.path.join(HERE, "audio", "score.py")                                              # the glyph engine, the scenes, the joins between
WAV = os.path.join(HERE, "audio", "score.wav")                                               # them and this page. It asks Python's own tokenizer
FPS, NFRAMES = timeline.FPS, timeline.NFRAMES                                                # what each character is, so that each can be
ACTS = dict(                                                                                 # coloured the way an editor colours it: keywords
    editor=("a night editor", "key clicks, then a bell"),                                    # violet, strings green, numbers orange, comments a
    deep=("an ocean, a humpback, a manta", "a warm pad, whale song"),                        # quiet slate in italics. About thirty thousand
    menagerie=("a murmuration, five animals", "plucked arpeggios"),                          # characters become particles. Each one remembers
    abstraction=("flow, a sphere, rings, a mandala", "the drop"),                            # the line and column it came from. That is its
    cathedral=("a cathedral and its light show", "organ, bass and choir"),                   # home.
    ret=("every glyph flies home", "key clicks again"),                                      #
)                                                                                            # Weight is the brush. A letter set in ExtraBold
                                                                                             # carries about three times the light of the same
                                                                                             # letter in ExtraLight, so by choosing for every
def frame(t):                                                                                # character a weight, a colour and a size, the film
    """one picture: every glyph's state at time t, drawn"""                                  # paints with text the way an engraver paints with
    m = material.load()                                                                      # lines.
    st = timeline.state_at(t)                                                                #
    return render.frame(st, m, atlas.get(m.charset))                                         # The ocean is lines of code bent into swell. The
                                                                                             # whale is a region of the screen typeset with code,
                                                                                             # the way a printer sets a paragraph inside a shape,
def describe():                                                                              # justified to both edges so that nothing is ragged.
    """the edit, as the film understands it"""                                               # The first version of this idea was a whale two and
    for name, _, owner, a, b, what in timeline.SCENES:                                       # a half seconds long, and its weakness was holes:
        print("%5.1f-%4.1f  %-11s %s" % (a, b, name, what))                                  # code is all indentation and short lines, and the
                                                                                             # whale showed it. Here a character is free to leave
                                                                                             # its line, so a form never waits for text to happen
def frames(start=0.0, end=None):                                                             # to cover it. Stop the film on any animal and look
    """the times of the frames between start and end"""                                      # at its brightest part, and you will be reading the
    end = timeline.DURATION if end is None else end                                          # program, often the very lines that shape it.
    k0, k1 = round(start * FPS), round(end * FPS)                                            #
    return [k / FPS for k in range(k0, k1)]                                                  # The animals are made of the same characters as the
                                                                                             # sea, and the cathedral of the same characters as
                                                                                             # the animals. Nothing is added between scenes and
def check(path=FILM):                                                                        # nothing is thrown away. When a form changes, its
    """loudness and true peak, by ffmpeg's EBU R128 meter"""                                 # characters fly: a murmuration, a dissolve on the
    r = subprocess.run(                                                                      # wind, a shatter, a pour, each flight timed to the
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path,                                   # score, which is written in numpy too, an organ and
         "-af", "ebur128=peak=true", "-f", "null", "-"],                                     # a choir and a whale made of sine waves. The scenes
        capture_output=True, text=True)                                                      # were built separately and meet at five boundaries
    tail = r.stderr[r.stderr.rfind("Summary:"):]                                             # written down exactly in boundaries.py, so that
    return " ".join(tail.split())                                                            # where one scene ends and the next begins the same
                                                                                             # characters stand in the same places at the same
                                                                                             # moment.
def score():                                                                                 #
    """write audio/score.wav if it is older than its program"""                              # The score runs at 120 beats a minute, a bar every
    old = not os.path.exists(WAV)                                                            # two seconds, and the edit is written against the
    if not old:                                                                              # same clock: Enter on the first downbeat, the drop
        old = os.path.getmtime(WAV) < os.path.getmtime(SCORE)                                # on the ninth bar, the organ on the twelfth, the
    if old:                                                                                  # finale on the eighteenth. Forty seconds is exactly
        subprocess.run([sys.executable, SCORE], check=True)                                  # twenty bars, so the film loops on the beat.
    return WAV                                                                               #
                                                                                             # Each frame is computed from nothing but its time.
                                                                                             # No frame remembers the one before it, so the film
def mux(silent=SILENT, wav=WAV, film=FILM):                                                  # can be drawn in any order on any number of cores,
    """the score under the picture, the picture untouched"""                                 # and any instant of it can be printed as a still.
    subprocess.run(                                                                          # There is a camera with a lens, so far glyphs are
        ["ffmpeg", "-y", "-loglevel", "error",                                               # small and soft and blue with distance, and near
         "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a",                              # ones are large enough to read. Every glyph is
         "-c:v", "copy", "-c:a", "aac", "-b:a", "320k",                                      # drawn from a pyramid of bitmaps that FreeType
         "-shortest", "-movflags", "+faststart", film],                                      # rendered once, sampled through its own small
        check=True)                                                                          # affine map, so text stays crisp at any size and
    return film                                                                              # any angle.
                                                                                             #
                                                                                             # At the end every character lifts off the cathedral
def run(workers=4, start=0.0, end=None, preset="slow"):                                      # and flies home to exactly the line and column it
    """the whole film, from this text"""                                                     # left, and the last frame is the first. The caret
    os.makedirs(OUT, exist_ok=True)                                                          # blinks. If you change one line of this file the
    t0 = time.time()                                                                         # film changes, because the film is this file. Thank
    m = material.load()                                                                      # you for reading the margin.
    print("SOURCE: %d glyphs, %d files" % (m.n, len(m.files)))
    describe()
    times = frames(start, end)
    info = video.encode(times, timeline.state_at, SILENT,
                        workers=workers, crf=16, preset=preset)
    mux(SILENT, score(), FILM)
    took = time.time() - t0
    print("wrote %s in %.0f s" % (FILM, took))
    print("%.2f s of cpu a frame" % info["cpu_per_frame"])
    print(check(FILM))
    return FILM


if __name__ == "__main__":
    run()
