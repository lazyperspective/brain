#!/usr/bin/env python3
"""render.py -- render a piece of SOURCE.

  python render.py --scene editor                 # a scene's range -> out/segments/editor.mp4
  python render.py --range 2.0 4.0                # any range -> out/segments/range_2.00_4.00.mp4 (or --name)
  python render.py --stills 0 0.5 1.2 2.5         # PNG stills -> out/stills/ (or --out DIR)
  python render.py --strip 0 2.5 12               # a contact sheet of 12 frames across the range -> out/stills/
  python render.py --scene deep --step 2 --fast   # preview: every 2nd frame (held), fast encoder preset
  python render.py --scene return --audio         # mux the matching slice of audio/score.wav

Frames are t = k / 30 for integer k with start <= t < end.  Use `nice`: this script already lowers its priority.
"""
import argparse, os, sys, time, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from src import timeline as TL
from src.engine import video, render as R, material, atlas, style as S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene"); ap.add_argument("--range", nargs=2, type=float); ap.add_argument("--name")
    ap.add_argument("--stills", nargs="+", type=float); ap.add_argument("--strip", nargs=3, type=float)
    ap.add_argument("--out"); ap.add_argument("--workers", type=int, default=4); ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--fast", action="store_true"); ap.add_argument("--audio", action="store_true")
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--seams", action="store_true", help="check every join numerically against boundaries.py")
    a = ap.parse_args()
    try: os.nice(5)
    except OSError: pass
    fn = TL.state_at
    if a.seams: return seams()
    if a.stills:
        out = a.out or os.path.join(HERE, "out", "stills"); os.makedirs(out, exist_ok=True)
        for t in a.stills:
            t0 = time.time(); m = material.load(); at = atlas.get(m.charset)
            img = R.frame(fn(t), m, at, profile=True)
            from PIL import Image
            p = os.path.join(out, "%s%06.3f.png" % ((a.name + "_") if a.name else "t", t)); Image.fromarray(img).save(p)
            print("%s  %.2fs  %s" % (p, time.time() - t0, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in R.PROFILE.items()}))
        return
    if a.strip:
        t0, t1, n = a.strip; ts = list(np.linspace(t0, t1, int(n), endpoint=False)) if n > 1 else [t0]
        ts = [round(t * S.FPS) / S.FPS for t in ts]
        imgs = [im for im, _ in video.frames(ts, fn, a.workers)]
        out = a.out or os.path.join(HERE, "out", "stills"); os.makedirs(out, exist_ok=True)
        p = os.path.join(out, "%sstrip_%.2f_%.2f.png" % ((a.name + "_") if a.name else "", t0, t1)); video.strip(imgs, p); print(p)
        return
    if a.scene:
        s = TL.scene(a.scene); t0, t1, name = s[3], s[4], a.name or a.scene
    elif a.range:
        (t0, t1), name = a.range, a.name or "range_%.2f_%.2f" % tuple(a.range)
    else:
        ap.error("give --scene, --range, --stills or --strip")
    k0, k1 = int(np.ceil(t0 * S.FPS - 1e-6)), int(np.ceil(t1 * S.FPS - 1e-6))
    ts = [k / S.FPS for k in range(k0, k1)]
    if a.step > 1: ts = [ts[(i // a.step) * a.step] for i in range(len(ts))]
    path = os.path.join(a.out or os.path.join(HERE, "out", "segments"), name + ".mp4")
    uniq = sorted(set(ts)); cache = {}
    def fn_cached(t): return fn(t)
    print("rendering %s: %d frames %.3f..%.3f -> %s" % (name, len(ts), ts[0], ts[-1], path))
    if a.step > 1:                                                     # render unique frames, hold them
        imgs = dict(zip(uniq, (im for im, _ in video.frames(uniq, fn, a.workers))))
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (S.W, S.H),
                               "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", path],
                              stdin=subprocess.PIPE)
        for t in ts: ff.stdin.write(imgs[t].tobytes())
        ff.stdin.close(); ff.wait(); print(path); return
    audio = None
    if a.audio:
        wav = os.path.join(HERE, "audio", "score.wav"); audio = os.path.join(HERE, "out", "segments", name + "_audio.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "%.4f" % ts[0], "-t", "%.4f" % (len(ts) / S.FPS), "-i", wav, audio], check=True)
    info = video.encode(ts, fn, path, a.workers, preset="veryfast" if a.fast else "slow", audio=audio)
    if audio: os.remove(audio)
    print("done %s  %s" % (path, info))


def seams():
    """the boundary contract, checked: the outgoing scene's last frame and the incoming scene's first frame must both
    equal the boundary state (positions in world px, colours 0..1, camera position in px)"""
    from src import boundaries as B
    fns = {"B1": B.B1, "B2": B.B2, "B3": B.B3, "B4": B.B4, "B5": B.B5}
    def diff(a, b):
        v = a.alpha > 0.01
        return "pos %8.3f  col %.4f  bright %.4f  alpha %.4f  cam %8.3f" % (
            np.abs(a.pos - b.pos)[v].max() if v.any() else 0, np.abs(a.color - b.color)[v].max() if v.any() else 0,
            np.abs(a.bright - b.bright)[v].max() if v.any() else 0, np.abs(a.alpha - b.alpha).max(),
            np.abs(np.asarray(a.camera.pos) - np.asarray(b.camera.pos)).max())
    for T, bid, name, joins in TL.BOUNDARIES:
        out_s, in_s = TL.scene_at(T - 1e-6), TL.scene_at(T)
        mo, mi = TL.module(out_s[0]), TL.module(in_s[0])
        tl = (round(T * S.FPS) - 1) / S.FPS
        print("%s %-10s t=%5.2f  %s -> %s" % (bid, name, T, out_s[0], in_s[0]))
        print("   outgoing %-12s last frame  %s" % (out_s[0], diff(mo.state(tl), fns[bid](tl)) if mo else "(not written yet)"))
        print("   incoming %-12s first frame %s" % (in_s[0], diff(mi.state(T), fns[bid](T)) if mi else "(not written yet)"))
    m = material.load(); at = atlas.get(m.charset)
    a0, a1 = R.frame(TL.state_at(0.0), m, at), R.frame(TL.state_at((TL.NFRAMES - 1) / S.FPS), m, at)
    print("B0 loop: frame 0 vs frame %d: max pixel difference %d" % (TL.NFRAMES - 1, np.abs(a0.astype(int) - a1).max()))


if __name__ == "__main__":
    main()
