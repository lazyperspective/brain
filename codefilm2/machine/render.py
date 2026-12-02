#!/usr/bin/env python3
"""render.py -- render SOURCE II: MACHINE (the look test).

  python render.py --stills 0.5 2.0 3.4 5.0     # full-resolution stills -> work/stills/ (times printed)
  python render.py --strip                      # every 0.25 s, half resolution -> work/strip.png
  python render.py --film                       # 150 frames, 1080x1920, piped to ffmpeg -> out/machine_test.mp4

Two threads only (NUMBA_NUM_THREADS=2, OpenCV 2): this machine is shared.  Frames go straight into the encoder;
no image sequence ever touches the disk.
"""
import os, sys, time, argparse, subprocess
os.environ.setdefault("NUMBA_NUM_THREADS", "2")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from PIL import Image
from src.machine import film
from src.machine.camera import W, H, FPS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="+", type=float); ap.add_argument("--strip", action="store_true")
    ap.add_argument("--film", action="store_true"); ap.add_argument("--scale", type=float, default=None)
    ap.add_argument("--out"); ap.add_argument("--norefine", action="store_true")
    ap.add_argument("--range", nargs=2, type=float, default=(0.0, 5.0))
    a = ap.parse_args()
    try: os.nice(10)
    except OSError: pass
    if a.stills:
        out = a.out or os.path.join(HERE, "work", "stills"); os.makedirs(out, exist_ok=True)
        for t in a.stills:
            t0 = time.time(); img = film.frame(t, a.scale or 1.0, not a.norefine)
            p = os.path.join(out, "machine_%05.2f.png" % t); Image.fromarray(img).save(p)
            print("%s  %.1fs  %s" % (p, time.time() - t0, {k: round(v, 3) for k, v in film.PROFILE.items()}), flush=True)
    if a.strip:
        s = a.scale or 0.5; ts = np.arange(0, 5.0001, 0.25)
        ims = []
        for t in ts:
            t0 = time.time(); ims.append(film.frame(min(t, 149 / FPS), s, not a.norefine))
            print("t=%.2f %.1fs" % (t, time.time() - t0), flush=True)
        cols = 7; w, h = 270, 480; rows = (len(ims) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (w + 4) + 4, rows * (h + 22) + 4), (24, 24, 28))
        from PIL import ImageDraw
        d = ImageDraw.Draw(sheet)
        for i, (t, im) in enumerate(zip(ts, ims)):
            x, y = 4 + (i % cols) * (w + 4), 4 + (i // cols) * (h + 22)
            sheet.paste(Image.fromarray(im).resize((w, h), Image.LANCZOS), (x, y + 18)); d.text((x + 2, y + 2), "%.2f s" % t, fill=(200, 200, 200))
        p = a.out or os.path.join(HERE, "work", "strip.png"); sheet.save(p); print(p)
    if a.film:
        out = a.out or os.path.join(HERE, "out", "machine_silent.mp4"); os.makedirs(os.path.dirname(out), exist_ok=True)
        k0, k1 = int(round(a.range[0] * FPS)), int(round(a.range[1] * FPS))
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
               "-i", "-", "-c:v", "libx264", "-threads", "2", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
               "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", out]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE); T0 = time.time()
        for k in range(k0, k1):
            t0 = time.time(); img = film.frame(k / FPS, 1.0, True); ff.stdin.write(img.tobytes())
            print("frame %3d  t=%.3f  %.1fs  (%.0f s elapsed)  %s" % (k, k / FPS, time.time() - t0, time.time() - T0,
                  {q: round(v, 2) for q, v in film.PROFILE.items()}), flush=True)
        ff.stdin.close(); ff.wait(); print(out)


if __name__ == "__main__":
    main()
