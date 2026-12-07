#!/usr/bin/env python3
"""render.py -- render MERIDIAN.

  python render.py --film                      out/meridian.mp4: 1800 full-resolution frames piped to ffmpeg + score
  python render.py --preview                   work/preview.mp4: all 1800 frames at 540x960 (same pipeline)
  python render.py --stills 2.05 8.9 ...       full-resolution PNG stills -> work/stills/   (prints time per frame)
  python render.py --frames 0 1799 --raw       raw HDR frames compared (loop check)

Frames are rendered by --workers processes (default 3), forked after the material, the atlas and every world's
typesetting are loaded so they share them.  No image sequence ever touches the disk.  Each frame's difference from
the one before (on a 135x240 grey copy) is logged to work/diffs_<name>.npy for the spike check.
"""
import argparse, os, sys, time, subprocess, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
if "--preview" in sys.argv: os.environ["MERIDIAN_SCALE"] = "0.5"
os.environ.setdefault("NUMBA_NUM_THREADS", "1")
os.environ.setdefault("NUMBA_THREADING_LAYER", "workqueue")      # fork-safe (GNU OpenMP kills forked workers)
import numpy as np
import cv2
from PIL import Image
cv2.setNumThreads(1)


def _work(k):
    from src import film
    t0 = time.process_time(); w0 = time.time()
    img = film.frame(k)
    return k, img.tobytes(), time.process_time() - t0, time.time() - w0


def frames(ks, workers):
    from src import film
    from src.engine import style as S
    # typeset anything missing in a separate process with every core; this process then only loads the caches
    env = dict(os.environ, NUMBA_NUM_THREADS="4")
    subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); from src import film; film.warm()" % HERE],
                   env=env, check=True)
    film.warm()
    shape = (S.H, S.W, 3)
    if workers <= 1:
        for k in ks:
            _, b, c, w = _work(k); yield k, np.frombuffer(b, np.uint8).reshape(shape), c, w
        return
    with mp.get_context("fork").Pool(workers) as pool:
        for k, b, c, w in pool.imap(_work, ks, chunksize=1):
            yield k, np.frombuffer(b, np.uint8).reshape(shape), c, w


def small(img):
    g = np.asarray(Image.fromarray(img).convert("L").resize((135, 240), Image.BILINEAR), np.float32)
    return g


def film_out(path, ks, workers, preset, name):
    from src import score
    from src.engine import style as S
    wav = os.path.join(HERE, "work", "score.wav")
    if not os.path.exists(wav): score.write(wav)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cmd = ["nice", "-n", "10", "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
           "%dx%d" % (S.W, S.H), "-r", str(S.FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
           "-crf", "18", "-preset", preset, "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
           "-color_trc", "bt709", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest", "-movflags", "+faststart", path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t_start, cpu = time.time(), 0.0
    diffs = np.zeros(len(ks)); prev = None; first = None
    for i, (k, img, c, w) in enumerate(frames(ks, workers)):
        ff.stdin.write(img.tobytes()); cpu += c
        g = small(img)
        if prev is not None: diffs[i] = np.abs(g - prev).mean()
        else: first = img.copy()
        prev = g
        if i == len(ks) - 1 and first is not None:
            np.save(os.path.join(HERE, "work", "loop_%s.npy" % name), np.array([np.abs(img.astype(int) - first.astype(int)).max()]))
        if i % 30 == 0 or i == len(ks) - 1:
            print("  frame %4d/%d  cpu %.2f s/frame  wall %.2f s/frame" % (i + 1, len(ks), cpu / (i + 1),
                  (time.time() - t_start) / (i + 1)), flush=True)
    ff.stdin.close(); ff.wait()
    np.save(os.path.join(HERE, "work", "diffs_%s.npy" % name), diffs)
    with open(os.path.join(HERE, "work", "cost_%s.txt" % name), "w") as f:
        f.write("%d frames %dx%d: %.0f s wall, %.2f s cpu/frame, %.2f s wall/frame\n" % (len(ks), S.W, S.H, time.time() - t_start,
                cpu / len(ks), (time.time() - t_start) / len(ks)))
    print("wrote %s: %.0f s wall, %.2f s cpu per frame" % (path, time.time() - t_start, cpu / len(ks)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="+", type=float); ap.add_argument("--film", action="store_true")
    ap.add_argument("--preview", action="store_true"); ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out"); ap.add_argument("--name", default=""); ap.add_argument("--range", nargs=2, type=int)
    a = ap.parse_args()
    try: os.nice(10)
    except OSError: pass
    if a.stills:
        from src.engine import style as S
        out = a.out or os.path.join(HERE, "work", "stills"); os.makedirs(out, exist_ok=True)
        ks = [int(round(t * S.FPS)) for t in a.stills]
        for (k, img, c, w), t in zip(frames(ks, min(a.workers, len(ks))), a.stills):
            p = os.path.join(out, "%st%05.2f.png" % (a.name, t)); Image.fromarray(img).save(p)
            print("%s  cpu %.2fs  wall %.2fs" % (p, c, w), flush=True)
        return
    if a.film or a.preview:
        from src.engine import style as S
        k0, k1 = (a.range if a.range else (0, S.NFRAMES))
        ks = list(range(k0, k1))
        if a.film:
            film_out(a.out or os.path.join(HERE, "out", "meridian.mp4"), ks, a.workers, "slow", a.name or "film")
        else:
            film_out(a.out or os.path.join(HERE, "work", "preview.mp4"), ks, a.workers, "veryfast", a.name or "preview")


if __name__ == "__main__":
    main()
