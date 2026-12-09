"""3D geometry of the dam and the camera projection (shared by render.py)."""
import numpy as np

W, H = 1080, 1920

# --- dam (metres) ---------------------------------------------------------
HD = 220.0           # dam height
RTOP = 300.0         # crest arc radius
BATTER = 75.0        # how much further downstream the base face sits
PHI0 = 0.78          # arc half angle
ZC = 140.0           # centre of curvature (downstream, camera side)

# --- camera ---------------------------------------------------------------
CAM = np.array([-80.0, 4.0, 120.0])
YAW = np.radians(9.0)     # turn right
PITCH = np.radians(24.0)
FOC = 1250.0
CX, CY = W * 0.5, H * 0.48


def radius(v):
    """face radius at fractional height v (0 base, 1 crest)"""
    v = np.asarray(v, float)
    return RTOP - BATTER * (1.0 - v) ** 1.9


def face_point(phi, v, off=0.0):
    """point on the downstream face; off>0 moves toward the viewer (outward)"""
    r = radius(v) - off
    x = r * np.sin(phi)
    z = ZC + r * np.cos(phi)
    y = HD * np.asarray(v, float)
    return np.stack(np.broadcast_arrays(x, y, z), -1)


def to_cam(P):
    d = np.asarray(P, float) - CAM
    cy, sy = np.cos(YAW), np.sin(YAW)
    x = d[..., 0] * cy - d[..., 2] * sy
    z = d[..., 0] * sy + d[..., 2] * cy
    y = d[..., 1]
    cp, sp = np.cos(PITCH), np.sin(PITCH)
    y2 = y * cp - z * sp
    z2 = y * sp + z * cp
    return x, y2, z2


def proj(P):
    x, y, z = to_cam(P)
    u = CX + FOC * x / z
    vv = CY - FOC * y / z
    return np.stack([u, vv], -1), z
