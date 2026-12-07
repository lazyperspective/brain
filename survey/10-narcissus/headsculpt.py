import sys, time, numpy as np
from PIL import Image
sys.path.insert(0, '/home/user/brain/survey/10-narcissus')
import sdf, rig, cam as C
out = sys.argv[1]; gaze = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
S = 300
imgs = []
for ang in (0, 35, 'low'):
    pr = rig.Prims()
    M = rig.Ry(np.radians(ang)) if ang != 'low' else rig.Ry(np.radians(-30)) @ rig.Rx(np.radians(42))
    P = rig.pose_params(0.0, 0, gaze)
    camp = np.array([0, 1.0, 0.62])
    J = {}
    rig.head(pr, np.array([0, 1.0, 0]), M, P, camp if gaze > 0 else None, J)
    pa, ca = pr.arrays(); ea = np.zeros((2, 8))
    if ang == 'low': camp = np.array([0, 0.88, 0.60])
    camv = C.make_cam(camp, [0, 1.0, 0], 30); camv[17] = 1.0
    lit = np.r_[rig.nrm([-0.5, 0.6, 0.6]), rig.nrm([0.2, -1, 0.3]), rig.nrm([0.7, 0.3, -0.6])].astype(np.float64)
    rip = np.zeros((1, 6)); rip[0] = [0, 0, 0, 0, 0.1, 0.3]
    tone, acc, kind, cov, dep = sdf.render(pa, ca, ea, pa, ca, ea, camv, S, S, 1, 0.0, lit, rip, 0.0)
    imgs.append(np.clip(tone, 0, 1) ** 0.8)
im = np.concatenate(imgs, 1)
Image.fromarray((im * 255).astype(np.uint8)).save(out)
