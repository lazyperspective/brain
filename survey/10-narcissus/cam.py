import numpy as np, math
from rig import nrm

def make_cam(pos, target, vfov_deg, roll=0.0):
    pos = np.asarray(pos, float); f = nrm(np.asarray(target, float) - pos)
    r = nrm(np.cross(f, [0, 1, 0])); u = np.cross(r, f)
    th = math.tan(math.radians(vfov_deg) / 2)
    return np.r_[pos, f, r, u, th, -1.0, 1.0, 1.0, -1.0, 1080 / 1350].astype(np.float64)


def window(cam, x0, y0, x1, y1, W=1080, H=1350):
    """sub-window of the full frame (pixel coords) as an off-axis camera"""
    c = cam.copy()
    c[13] = x0 / W * 2 - 1; c[14] = x1 / W * 2 - 1
    c[15] = 1 - y0 / H * 2; c[16] = 1 - y1 / H * 2
    return c

def project(cam, p, W, H):
    """world point -> pixel (x,y) in an image W x H"""
    pos = cam[0:3]; f = cam[3:6]; r = cam[6:9]; u = cam[9:12]; th = cam[12]
    d = np.asarray(p, float) - pos
    z = d @ f
    x = (d @ r) / z / (th * 1080 / 1350); y = (d @ u) / z / th
    return np.array([(x + 1) * 0.5 * W, (1 - y) * 0.5 * H])

def mirror_project(cam, p, W, H):
    q = np.array(p, float).copy(); q[1] = -q[1]
    return project(cam, q, W, H)

CAM_POS = np.array([0.04, 0.06, 3.35])
CAM_TGT = np.array([0.04, 0.0, 0.0])
VFOV = 30.5
LIGHTS = np.r_[ nrm([-0.62, 0.55, 0.56]), nrm([0.15, -1.0, 0.35]), nrm([-0.35, 0.45, -0.82]), nrm([0.55, -0.65, 0.50]) ].astype(np.float64)


def make_cam_roll(pos, target, vfov_deg, roll):
    c = make_cam(pos, target, vfov_deg)
    r = c[6:9].copy(); u = c[9:12].copy()
    cr, sr = math.cos(roll), math.sin(roll)
    c[6:9] = r * cr - u * sr
    c[9:12] = r * sr + u * cr
    c[17] = 1.0
    return c
