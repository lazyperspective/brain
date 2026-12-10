import sys, time
import numpy as np
from PIL import Image
from scene import Scene
from dots import Pointillist, to_srgb

t = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
tag = sys.argv[2] if len(sys.argv) > 2 else 'still'
t0 = time.time()
sc = Scene()
t1 = time.time()
ref, emi = sc.render(t)
np.save('work/ref.npy', ref); np.save('work/emi.npy', emi)
t2 = time.time()
pt = Pointillist()
out, idx = pt.render(ref, emi)
t3 = time.time()
Image.fromarray((out * 255 + 0.5).astype(np.uint8)).save(f'work/{tag}.png')
refv = to_srgb(Pointillist.tonemap(ref, 1.15))
Image.fromarray((refv * 255 + 0.5).astype(np.uint8)).save(f'work/{tag}_ref.png')
print(f'init {t1-t0:.1f}s scene {t2-t1:.1f}s dots {t3-t2:.1f}s; dots={len(idx)}')
