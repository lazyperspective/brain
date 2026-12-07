import os, sys, math
os.environ.setdefault('NUMBA_NUM_THREADS', '2')
import numpy as np
from PIL import Image
import scene as S, pose
P, info = pose.build(float(sys.argv[1]))
lc, la, lu, ln = info['lyre']
ctr = lc + lu * 0.2
W = H = 220
ims = []
for d in (ln, pose.nrm(ln * 0.7 + la * 0.7), la):
    pos = ctr + d * 1.4
    f = pose.nrm(ctr - pos); r = pose.nrm(np.cross(f, lu)); u = np.cross(r, f)
    cam = np.concatenate([pos, f, r, u, [math.tan(math.radians(28) / 2)]])
    lum = np.zeros((H, W), np.float32); dep = np.zeros((H, W), np.float32); mat = np.zeros((H, W), np.int32); aux = np.zeros((H, W), np.float32)
    S.render(P, cam, W, H, lum, dep, mat, aux)
    ims.append(np.clip(lum, 0, 1) ** 0.8)
img = np.concatenate(ims, 1)
Image.fromarray((img * 255).astype(np.uint8)).resize((W * 3 * 2, H * 2)).save(sys.argv[2])
