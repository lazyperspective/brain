#!/usr/bin/env python3
"""look.py -- quick stills of one world on its own (for building a world): python tools/look.py glacier 0.5 2.0 ..."""
import os, sys, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
import importlib
import numpy as np
from PIL import Image
from src.engine import lens, style as S

name = sys.argv[1]; ts = [float(x) for x in sys.argv[2:]]
mod = importlib.import_module("src.world." + name)
if hasattr(mod, "warm"): mod.warm()
os.makedirs(os.path.join(HERE, "work", "look"), exist_ok=True)
for t in ts:
    c0 = time.process_time(); w0 = time.time()
    img = mod.hdr(t)
    if isinstance(img, tuple): img = img[0]
    out = lens.finish(img, int(t * 30), mod.look(t))
    p = os.path.join(HERE, "work", "look", "%s_%05.2f.png" % (name, t))
    Image.fromarray(out).save(p)
    print("%s cpu %.1fs wall %.1fs" % (p, time.process_time() - c0, time.time() - w0), flush=True)
ims = [Image.open(os.path.join(HERE, "work", "look", "%s_%05.2f.png" % (name, t))) for t in ts]
w, h = ims[0].size; k = min(1.0, 1800.0 / (w * len(ims)))
sheet = Image.new("RGB", (int(w * k) * len(ims), int(h * k)))
for i, im in enumerate(ims): sheet.paste(im.resize((int(w * k), int(h * k))), (i * int(w * k), 0))
sheet.save(os.path.join(HERE, "work", "look", "sheet.png"))
