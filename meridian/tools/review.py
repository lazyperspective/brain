#!/usr/bin/env python3
"""review.py -- the review set of one iteration, cut from the full-length preview (no re-rendering):

  python tools/review.py work/preview.mp4 it0
    work/review/<it>_strip.png      a frame every 0.5 s (120 frames, 12 per row)
    work/review/<it>_worlds.png     3 stills per world: opening, hero, exit
    work/review/<it>_handoffs.png   every hand-off: 5 frames before, its middle, 5 frames after
The macro crops are cut from full-resolution stills (render.py --stills at the macro times) by --crops.
"""
import os, sys, subprocess
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)

WORLDS = [("glacier", 0.3, 2.05, 6.9), ("volcano", 7.8, 11.9, 13.9), ("terraces", 14.8, 16.2, 20.2),
          ("saltflat", 21.8, 25.8, 27.2), ("canyon", 28.8, 30.5, 34.2), ("kelp", 35.8, 39.8, 42.2),
          ("city", 43.8, 45.5, 50.2), ("space", 51.8, 53.0, 56.5)]
HANDOFFS = [("glacier>volcano", 6.0, 7.6), ("volcano>terraces", 13.4, 14.6), ("terraces>saltflat", 20.4, 21.6),
            ("saltflat>canyon", 27.4, 28.6), ("canyon>kelp", 34.4, 35.6), ("kelp>city", 42.4, 43.6),
            ("city>space", 50.4, 51.6), ("space>glacier", 56.8, 58.0), ("loop seam", 59.9, 0.1)]
MACROS = [("glacier", 2.05), ("volcano", 8.9), ("terraces", 16.2), ("saltflat", 22.5), ("canyon", 30.5), ("kelp", 37.0),
          ("city", 45.5), ("space", 53.0)]


def decode(path):
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
    w, h = int(probe[0]), int(probe[1])
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vf", "scale=%d:%d" % (w // 2, h // 2), "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h // 2, w // 2, 3)


def sheet(images, labels, cols, path, scale=1.0):
    h, w = images[0].shape[:2]; w2, h2 = int(w * scale), int(h * scale)
    rows = (len(images) + cols - 1) // cols
    s = Image.new("RGB", (cols * (w2 + 4) + 4, rows * (h2 + 18) + 4), (20, 20, 24)); d = ImageDraw.Draw(s)
    for i, (im, lb) in enumerate(zip(images, labels)):
        x = 4 + (i % cols) * (w2 + 4); y = 4 + (i // cols) * (h2 + 18)
        s.paste(Image.fromarray(im).resize((w2, h2)), (x, y + 14)); d.text((x, y), lb, fill=(220, 220, 220))
    s.save(path)


def main():
    path, it = sys.argv[1], sys.argv[2]
    out = os.path.join(HERE, "work", "review"); os.makedirs(out, exist_ok=True)
    fr = decode(path); n = len(fr)
    at = lambda t: fr[int(round(t * 30)) % n]
    ts = np.arange(0, 60, 0.5)
    sheet([at(t) for t in ts], ["%.1f" % t for t in ts], 12, os.path.join(out, "%s_strip.png" % it), 0.42)
    ims, lbs = [], []
    for name, a, b, c in WORLDS:
        for t, k in ((a, "open"), (b, "hero"), (c, "exit")): ims.append(at(t)); lbs.append("%s %s %.1f" % (name, k, t))
    sheet(ims, lbs, 6, os.path.join(out, "%s_worlds.png" % it), 0.6)
    ims, lbs = [], []
    for name, a, b in HANDOFFS:
        ka = int(round(a * 30)); kb = int(round(b * 30)) if b > a else int(round(b * 30)) + n
        for k, lab in ((ka - 5, "-5"), ((ka + kb) // 2, "mid"), (kb + 5, "+5")):
            ims.append(fr[k % n]); lbs.append("%s %s f%d" % (name, lab, k % n))
    sheet(ims, lbs, 9, os.path.join(out, "%s_handoffs.png" % it), 0.42)
    print("review set for %s from %s (%d frames)" % (it, path, n))


def crops(it):
    """full-resolution crops round each macro line (from work/stills/t<macro>.png)"""
    out = os.path.join(HERE, "work", "review"); ims, lbs = [], []
    for name, t in MACROS:
        p = os.path.join(HERE, "work", "stills", "t%05.2f.png" % t)
        if not os.path.exists(p): continue
        im = np.asarray(Image.open(p)); h, w = im.shape[:2]
        ims.append(im[h // 2 - 300:h // 2 + 300, :]); lbs.append("%s %.2f (full res, centre 1080x600)" % (name, t))
    sheet(ims, lbs, 2, os.path.join(out, "%s_macros.png" % it), 0.5)


if __name__ == "__main__":
    if "--crops" in sys.argv: crops(sys.argv[2])
    else: main()
