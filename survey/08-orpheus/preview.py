import os, sys, time
os.environ.setdefault('NUMBA_NUM_THREADS', '2')
import numpy as np
from PIL import Image
import scene as S
import pose

W = int(sys.argv[1]) if len(sys.argv) > 1 else 216
H = W * 5 // 4
t = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
out = sys.argv[3] if len(sys.argv) > 3 else 'work/preview.png'
P, info = pose.build(t)
cam = pose.camera(W, H)
lum = np.zeros((H, W), np.float32); dep = np.zeros((H, W), np.float32)
mat = np.zeros((H, W), np.int32); aux = np.zeros((H, W), np.float32)
t0 = time.time()
S.render(P, cam, W, H, lum, dep, mat, aux)
print('render', time.time() - t0)
img = np.clip(lum, 0, 1) ** 0.8
rgb = np.stack([img * 0.8, img * 0.7, img], -1)
Image.fromarray((rgb * 255).astype(np.uint8)).resize((W * max(1, 540 // W), H * max(1, 540 // W)), Image.NEAREST).save(out)
np.savez_compressed('work/preview_bufs.npz', lum=lum, dep=dep, mat=mat)
