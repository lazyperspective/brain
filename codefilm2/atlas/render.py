#!/usr/bin/env python3
"""render.py -- render SOURCE II: ATLAS (the look test).

  python render.py --stills 0 2.5 5          full-resolution PNG stills -> work/stills/   (prints the time per frame)
  python render.py --strip 0 5 0.25          a contact sheet every 0.25 s -> work/strip.png
  python render.py --film                    out/atlas_test.mp4: 150 frames piped to ffmpeg, with the score
  python render.py --film --step 3           a quick preview (every 3rd frame, held)

Frames are rendered by --workers processes (default 2: the machine is shared), forked after the material, the
atlas and the typeset land are loaded so they share them.  No image sequence ever touches the disk.
"""
import argparse, os, sys, time, subprocess, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import numpy as np
from PIL import Image
from src.engine import style as S

_LOOK = None


def _warm():
    from src import shot
    from src.world import terrain, water, mist, snow
    shot.atl(); terrain.land(); terrain.surface(); terrain.grids(); mist.layout(); snow.flakes()


def _work(arg):
    from src import shot
    t, k = arg
    t0 = time.process_time(); w0 = time.time()
    img = shot.frame(t, k, _LOOK)
    return img.tobytes(), time.process_time() - t0, time.time() - w0


def frames(times, workers):
    _warm()
    args = [(t, int(round(t * S.FPS))) for t in times]
    if workers <= 1:
        for a in args:
            b, c, w = _work(a); yield np.frombuffer(b, np.uint8).reshape(S.H, S.W, 3), c, w
        return
    with mp.get_context("fork").Pool(workers) as pool:
        for b, c, w in pool.imap(_work, args, chunksize=1):
            yield np.frombuffer(b, np.uint8).reshape(S.H, S.W, 3), c, w


def strip(images, path, cols=5, width=216):
    h = int(width * S.H / S.W); rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * width + (cols + 1) * 4, rows * h + (rows + 1) * 4), (24, 24, 28))
    for i, im in enumerate(images):
        sheet.paste(Image.fromarray(im).resize((width, h), Image.LANCZOS), (4 + (i % cols) * (width + 4), 4 + (i // cols) * (h + 4)))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="+", type=float); ap.add_argument("--strip", nargs=3, type=float)
    ap.add_argument("--film", action="store_true"); ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--workers", type=int, default=2); ap.add_argument("--out"); ap.add_argument("--name", default="")
    a = ap.parse_args()
    try: os.nice(10)
    except OSError: pass
    if a.stills:
        out = a.out or os.path.join(HERE, "work", "stills"); os.makedirs(out, exist_ok=True)
        for (img, c, w), t in zip(frames(a.stills, a.workers), a.stills):
            p = os.path.join(out, "%st%05.2f.png" % (a.name, t)); Image.fromarray(img).save(p)
            print("%s  cpu %.2fs  wall %.2fs" % (p, c, w), flush=True)
        return
    if a.strip:
        t0, t1, dt = a.strip
        ts = [round(t * S.FPS) / S.FPS for t in np.arange(t0, t1 + 1e-6, dt)]
        ts = [min(t, (S.DURATION * S.FPS - 1) / S.FPS) for t in ts]
        imgs = [im for im, _, _ in frames(ts, a.workers)]
        p = a.out or os.path.join(HERE, "work", "strip.png"); strip(imgs, p); print(p)
        return
    if a.film:
        from src import score
        n = int(round(S.DURATION * S.FPS)); ts = [k / S.FPS for k in range(n)]
        uniq = ts[::a.step]
        out = a.out or os.path.join(HERE, "out", "atlas_test.mp4"); os.makedirs(os.path.dirname(out), exist_ok=True)
        wav = score.write(os.path.join(HERE, "work", "score.wav"))
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (S.W, S.H),
               "-r", str(S.FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "18",
               "-preset", "slow" if a.step == 1 else "veryfast", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
               "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "320k", "-shortest",
               "-movflags", "+faststart", out]
        ff = subprocess.Popen(["nice", "-n", "10"] + cmd, stdin=subprocess.PIPE)
        t_start, cpu = time.time(), 0.0
        for i, (img, c, w) in enumerate(frames(uniq, a.workers)):
            for _ in range(a.step if i * a.step + a.step <= n else n - i * a.step):
                ff.stdin.write(img.tobytes())
            cpu += c
            if i % 10 == 0 or i == len(uniq) - 1:
                print("  frame %3d/%d  cpu %.2f s/frame  wall %.2f s/frame" % (i + 1, len(uniq), cpu / (i + 1), (time.time() - t_start) / (i + 1)), flush=True)
        ff.stdin.close(); ff.wait()
        print("wrote %s: %.0f s wall, %.2f s cpu per frame" % (out, time.time() - t_start, cpu / len(uniq)))


if __name__ == "__main__":
    main()
