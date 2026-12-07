"""Render all 240 frames (one process, 2 numba threads), then encode."""
import os, sys, time
os.environ.setdefault('NUMBA_NUM_THREADS', '2')
import numpy as np
from PIL import Image
import frame as F

out = os.path.join(F.HERE, 'work', 'frames')
os.makedirs(out, exist_ok=True)
a = int(sys.argv[1]) if len(sys.argv) > 1 else 0
b = int(sys.argv[2]) if len(sys.argv) > 2 else 240
t0 = time.time()
for f in range(a, b):
    p = os.path.join(out, f'{f:03d}.png')
    if os.path.exists(p):
        continue
    im = F.make_frame(f, use_cache=False, hud=True)
    Image.fromarray(im).save(p)
    print(f, round(time.time() - t0, 1), flush=True)
print('done', time.time() - t0)
