import sys, time, numpy as np
from PIL import Image
sys.path.insert(0, '/home/user/brain/survey/10-narcissus')
import sdf, rig, cam as C
W = int(sys.argv[1]) if len(sys.argv) > 1 else 270
t = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
out = sys.argv[3] if len(sys.argv) > 3 else 'work/prev.png'
H = W * 5 // 4
camv = C.make_cam(C.CAM_POS, C.CAM_TGT, C.VFOV)
mc = C.CAM_POS.copy(); mc[1] = -mc[1]
pa, ca, ea, J = rig.build(t)
pb, cb, eb, J2 = rig.build(t, lag=0.0, gaze=0.0, mirror_cam=mc)
print('prims', pa.shape, 'clusters', ca.shape)
rip = np.zeros((1, 6)); rip[0] = [0, 0, 0, 0, 0.1, 0.3]
t0 = time.time()
tone, acc, kind, cov, dep = sdf.render(pa, ca, ea, pb, cb, eb, camv, W, H, 1, 0.0, C.LIGHTS, rip, 0.002)
print('render', time.time() - t0)
img = np.clip(tone, 0, 1) ** 0.8
Image.fromarray((img * 255).astype(np.uint8)).save(out)
