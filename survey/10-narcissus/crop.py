import sys, time, numpy as np
from PIL import Image
sys.path.insert(0, '/home/user/brain/survey/10-narcissus')
import sdf, rig, cam as C, scene3d as S
x0, y0, x1, y1 = [int(v) for v in sys.argv[1:5]]
scale = float(sys.argv[5]); fi = int(sys.argv[6]); out = sys.argv[7]
t = fi / 30
st = S.story(t)
camv = C.window(C.make_cam(C.CAM_POS, C.CAM_TGT, C.VFOV), x0, y0, x1, y1)
mc = C.CAM_POS.copy(); mc[1] = -mc[1]
pa, ca, ea, J = rig.build(t)
pb, cb, eb, J2 = rig.build(t, lag=st['lag'], gaze=st['gaze'], mirror_cam=mc)
W = int((x1 - x0) * scale); H = int((y1 - y0) * scale)
tone, acc, wat, cov, dep = sdf.render(pa, ca, ea, pb, cb, eb, camv, W, H, 1, 2 * np.pi * t / 8, C.LIGHTS, S.ripples(t), S.WAVE)
import compose; img = compose.tonemap(tone)
Image.fromarray((img * 255).astype(np.uint8)).save(out)
