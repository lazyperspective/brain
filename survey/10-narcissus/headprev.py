import sys, time, numpy as np
from PIL import Image
sys.path.insert(0, '/home/user/brain/survey/10-narcissus')
import sdf, rig, cam as C
W = int(sys.argv[1]); t = float(sys.argv[2]); out = sys.argv[3]
mode = sys.argv[4] if len(sys.argv) > 4 else 'cam'
gaze = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
H = W
mc = C.CAM_POS.copy(); mc[1] = -mc[1]
pa, ca, ea, J = rig.build(t, gaze=gaze, mirror_cam=mc)
hc = J['head']
if mode == 'cam':
    pos = hc + (C.CAM_POS - hc) * 0.16
elif mode == 'mirror':
    pos = hc + (mc - hc) * 0.16
elif mode == 'front':
    pos = hc + J['Mh'] @ np.array([0, 0, 0.5])
elif mode == 'side':
    pos = hc + J['Mh'] @ np.array([-0.5, 0, 0.05])
camv = C.make_cam(pos, hc, 32 if mode in ('cam','mirror') else 30)
rip = np.zeros((1, 6)); rip[0] = [0, 0, 0, 0, 0.1, 0.3]
t0 = time.time()
tone, acc, kind, cov, dep = sdf.render(pa, ca, ea, pa, ca, ea, camv, W, H, 1, 0.0, C.LIGHTS, rip, 0.0)
print('render', time.time() - t0)
img = np.clip(tone, 0, 1) ** 0.8
rgb = np.stack([img, img, img], -1); rgb[..., 2] = np.maximum(rgb[..., 2], acc)
Image.fromarray((rgb * 255).astype(np.uint8)).save(out)
