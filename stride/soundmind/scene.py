"""Camera, timeline and lighting constants."""
import numpy as np
import rig

W, H = 1080, 1350
FPS = 30
NFRAMES = 90

# low dawn sun: from behind the runner (-X), camera side (-Y), low
SUN = np.array([-0.80, -0.50, 0.21])
SUN = SUN / np.linalg.norm(SUN)

CAM_DIST = 4.4
CAM_PHI = np.radians(52.0)      # angle from runner's forward axis
CAM_H = 0.62
VFOV = np.radians(36.0)


def camera(t):
    P = rig.pelvis_pos(t)
    # tracking dolly: constant speed, smooth (does not follow the bob)
    cx = rig.V * t
    pos = np.array([cx + CAM_DIST * np.cos(CAM_PHI), -CAM_DIST * np.sin(CAM_PHI), CAM_H])
    # very slight drift: dolly eases in a touch over the shot
    pos[0] += -0.10 * (t / 3.0)
    pos[1] += 0.18 * (t / 3.0)
    look = np.array([cx + 0.18, 0.0, 1.22])
    f = look - pos
    f /= np.linalg.norm(f)
    r = np.cross(f, np.array([0, 0, 1.0]))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    focal = (H * 0.5) / np.tan(VFOV * 0.5)
    return np.r_[pos, f, r, u, focal]


def project(cam, P):
    """P (...,3) -> screen x,y (pixels), depth along forward."""
    o, f, r, u, focal = cam[0:3], cam[3:6], cam[6:9], cam[9:12], cam[12]
    d = P - o
    z = d @ f
    x = d @ r
    y = d @ u
    sx = W * 0.5 + focal * x / z
    sy = H * 0.5 - focal * y / z
    return sx, sy, z


def rays(cam):
    o, f, r, u, focal = cam[0:3], cam[3:6], cam[6:9], cam[9:12], cam[12]
    i = np.arange(W) + 0.5 - W * 0.5
    j = -(np.arange(H) + 0.5 - H * 0.5)
    D = f[None, None, :] * focal + r[None, None, :] * i[None, :, None] + u[None, None, :] * j[:, None, None]
    D /= np.linalg.norm(D, axis=2, keepdims=True)
    return D
