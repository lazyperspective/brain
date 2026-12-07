import sys, os, time
sys.path.insert(0, '/home/user/brain/survey/10-narcissus')
import numpy as np
from PIL import Image
import scene3d as S, compose as K
fi = int(sys.argv[1]); out = sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else 'reuse'
fn = '/home/user/brain/survey/10-narcissus/work/tmp_d3_%03d.npz' % fi
t0 = time.time()
if mode == 'new' or not os.path.exists(fn):
    d3 = S.render3d(fi, verbose=True); np.savez(fn, **d3)
else:
    d3 = dict(np.load(fn))
img = K.compose_scene(fi, d3)
import hud
img = hud.hud(fi, d3, img)
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print('total %.1f' % (time.time() - t0))
