#!/usr/bin/env python3
"""film.py -- render SOURCE II: ORIGIN.

  python film.py --stills 0.3 9.5 14.2           # full-resolution PNGs -> work/stills/ (timing printed)
  python film.py --strip                         # every 0.5 s on one contact sheet -> work/strip_05s.png
  python film.py --strip-range 11 17 12          # 12 frames across a range
  python film.py --render                        # the film: out/origin_film.mp4 (with audio/score.wav)
  python film.py --render --range 11 17 --step 2 # a piece of it, every 2nd frame held
  FILM_SCALE=0.5 python film.py --render ...     # half-resolution preview (540 x 960)

Frames are t = k / 30.  Lowered priority, two workers by default (the machine is shared).
"""
import argparse, os, sys, time, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from src.engine import video, lux, material, atlas, style as S
from src import timeline, origin


def warm():
    m = material.load(); atlas.get(m.charset); origin.layout(); origin.readable()
    for ch in timeline.chapters():
        if hasattr(ch, "warm"): ch.warm()


def render_t(t, profile=False):
    m = material.load(); a = atlas.get(m.charset)
    return lux.frame(timeline.frame(t), a, profile=profile)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="+", type=float); ap.add_argument("--strip", action="store_true")
    ap.add_argument("--strip-range", nargs=3, type=float); ap.add_argument("--render", action="store_true")
    ap.add_argument("--range", nargs=2, type=float); ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--step", type=int, default=1); ap.add_argument("--fast", action="store_true")
    ap.add_argument("--out"); ap.add_argument("--name", default=""); ap.add_argument("--loopcheck", action="store_true")
    a = ap.parse_args()
    try: os.nice(10)
    except OSError: pass
    if a.loopcheck:
        warm(); f0, f1 = render_t(0.0), render_t(timeline.LOOP_T)
        print("frame 0 vs frame %d: max pixel difference %d" % (S.NFRAMES - 1, np.abs(f0.astype(int) - f1).max())); return
    if a.stills:
        out = a.out or os.path.join(HERE, "work", "stills"); os.makedirs(out, exist_ok=True); warm()
        from PIL import Image
        for t in a.stills:
            t0 = time.time(); c0 = time.process_time()
            img = render_t(t, profile=True)
            p = os.path.join(out, "%st%06.3f.png" % (a.name, t)); Image.fromarray(img).save(p)
            print("%s  %.2fs wall %.2fs cpu  %s" % (p, time.time() - t0, time.process_time() - c0,
                  {k: (round(v, 3) if isinstance(v, float) else v) for k, v in lux.PROFILE.items()}), flush=True)
        return
    if a.strip or a.strip_range:
        if a.strip_range: t0, t1, n = a.strip_range; ts = list(np.linspace(t0, t1, int(n), endpoint=False))
        else: ts = list(np.arange(0, S.DURATION, 0.5))
        ts = [round(t * S.FPS) / S.FPS for t in ts]
        imgs = [im for im, _, _ in video.frames(ts, render_t, a.workers, warm)]
        p = a.out or os.path.join(HERE, "work", "strip_05s.png"); video.strip(imgs, p, cols=10 if len(ts) > 30 else 5, width=162 if len(ts) > 30 else 216)
        print(p); return
    if a.render:
        k0, k1 = (0, S.NFRAMES) if not a.range else (int(round(a.range[0] * S.FPS)), int(round(a.range[1] * S.FPS)))
        ts = [k / S.FPS for k in range(k0, k1)]
        path = a.out or os.path.join(HERE, "out", "origin_film.mp4")
        wav = os.path.join(HERE, "audio", "score.wav")
        if a.step > 1:
            uniq = ts[::a.step]; imgs = dict(zip(uniq, (im for im, _, _ in video.frames(uniq, render_t, a.workers, warm))))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            ff = subprocess.Popen(["nice", "-n", "10", "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                   "-s", "%dx%d" % (S.W, S.H), "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                                   "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
            for i, t in enumerate(ts): ff.stdin.write(imgs[ts[(i // a.step) * a.step]].tobytes())
            ff.stdin.close(); ff.wait(); print(path); return
        info = video.encode(ts, render_t, path, a.workers, crf=18, preset="veryfast" if a.fast else "slow",
                            audio=wav if (os.path.exists(wav) and not a.range) else None, warm=warm)
        print("done", path, info); return
    ap.error("give --stills, --strip, --render or --loopcheck")


if __name__ == "__main__":
    main()
