"""path.py -- the one camera move of the shot.

Five seconds, one take.  We open skimming a metre over black water at ten metres a second, the fjord's walls
streaming past; then the camera rises like a breath drawn in, slowing, climbing sixty metres, and tilts up as the
aurora overhead surges into a corona, until the rays converge in the top of the frame above the peaks and their
mirror image.  Every curve is a smootherstep or a polynomial, so position, velocity and acceleration are continuous.
"""
import numpy as np
from ..engine.camera import Camera
from ..engine import style as S

FOCAL = 1000.0                                   # px: 88 degrees of sky from top to bottom of the vertical frame


def _sss(u):
    u = min(max(u, 0.0), 1.0); return u * u * u * (u * (6 * u - 15) + 10)


def _ss(u):
    u = min(max(u, 0.0), 1.0); return u * u * (3 - 2 * u)


def camera(t):
    """the camera at time t (seconds; the shot runs 0..5 and the curves hold their ends outside it)"""
    u = t / S.DURATION
    z = 10.0 * t + 0.2 * t * t                                    # forward: ten metres a second, easing up to twelve
    y = 0.85 + 58.0 * _sss((t - 0.35) / 4.65) ** 1.15             # skim low, then rise
    x = -1.5 * _ss(u)
    pitch = 2.0 + 31.0 * _sss((t - 0.6) / 4.4)                    # tilt up toward the corona
    yaw = -5.0 - 2.5 * _sss(u)
    roll = 0.6 * np.sin(np.pi * u) * (1 - u)                      # the faintest bank as we lift
    return Camera(np.array([x, y, z]), yaw, pitch, roll, FOCAL)


def references():
    """the cameras the static world (terrain, cabin) is typeset for: the whole move is covered from these"""
    return [camera(t) for t in (0.0, 1.6, 2.8, 3.8, 5.0)]
