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


PRE = 1.35                                       # the film's last seconds arrive here from above: t in [-PRE, 0)


def camera(t):
    """the camera at fjord time t: -PRE..0 the descent that closes the film's loop, 0..5 the glide and the rise,
    5..7 the tilt up into the corona as its rays turn to rain"""
    u = min(max(t, 0.0), 5.0) / 5.0
    z = 10.0 * t + 0.2 * t * t                                    # forward: ten metres a second, easing up to twelve
    y = 0.85 + 58.0 * _sss((t - 0.35) / 4.65) ** 1.15 + 6.0 * _sss((t - 4.6) / 2.4)   # skim low, then rise
    x = -1.5 * _ss(u)
    pitch = 2.0 + 31.0 * _sss((t - 0.6) / 4.4) + 44.0 * _sss((t - 4.7) / 2.1)      # tilt up into the corona
    yaw = -5.0 - 2.5 * _sss(u)
    roll = 0.6 * np.sin(np.pi * u) * (1 - u)                      # the faintest bank as we lift
    if t < 0:                                                     # the descent: falling out of the sky into the glide
        k = _sss(-t / PRE)                                         # C2 at both ends: from rest above, into the glide
        y = 0.85 + 48.0 * k
        pitch = 2.0 + 18.0 * k
        yaw = -5.0 - 4.0 * k
    return Camera(np.array([x, y, z]), yaw, pitch, roll, FOCAL)


def references():
    """the cameras the static world (terrain, cabin) is typeset for: the whole move is covered from these"""
    return [camera(t) for t in (0.0, 1.6, 2.8, 3.8, 5.0, -PRE, -0.6, 6.2)]
