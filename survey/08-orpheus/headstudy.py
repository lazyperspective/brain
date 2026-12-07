import os, sys, math
os.environ.setdefault('NUMBA_NUM_THREADS', '2')
import numpy as np
from PIL import Image
import scene as S, pose
t = float(sys.argv[1]); out = sys.argv[2]
which = sys.argv[3] if len(sys.argv) > 3 else 'o'
P, info = pose.build(t)
if which != 'o':
    P[S.G_STAIR + 6] = 100.0
J = info['J'] if which == 'o' else info['E']
hc = J['head'] if which == 'o' else J['chest'] + np.array([0, -0.25, 0])
W, H = 200, 200
ims = []
for ang in (90, 35, 0, -60):
    a = math.radians(ang)
    pos = hc + np.array([math.cos(a) * 0.9, 0.08, math.sin(a) * 0.9]) if which == 'o' else hc + np.array([math.cos(a) * 4.2, 0.6, math.sin(a) * 4.2])
    f = pose.nrm(hc - pos); r = pose.nrm(np.cross(f, [0, 1, 0])); u = np.cross(r, f)
    cam = np.concatenate([pos, f, r, u, [math.tan(math.radians(20) / 2)]])
    lum = np.zeros((H, W), np.float32); dep = np.zeros((H, W), np.float32); mat = np.zeros((H, W), np.int32); aux = np.zeros((H, W), np.float32)
    S.render(P, cam, W, H, lum, dep, mat, aux)
    ims.append(np.clip(lum * (1 if which == 'o' else 2.2), 0, 1) ** 0.8)
img = np.concatenate(ims, 1)
Image.fromarray((np.stack([img * .8, img * .7, img], -1) * 255).astype(np.uint8)).resize((W * 4 * 2, H * 2), Image.LANCZOS).save(out)
