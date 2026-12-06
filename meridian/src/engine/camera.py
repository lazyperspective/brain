"""camera.py -- a pinhole camera in metres, with a lens: focal length, focus distance and aperture.

World: x east (right), y up, z north (forward).  The camera is placed by its position and three angles in degrees
(yaw to the right of north is positive, pitch up is positive, roll clockwise is positive) and a focal length in
FULL-FRAME pixels: at a distance of `focal` metres one metre is one pixel of the 1080 x 1920 frame.  At preview
scale the same camera simply projects onto the smaller frame.  Screen x runs right and y runs DOWN.

The lens: `focus` is the in-focus distance in metres; `aperture` is the radius in full-frame pixels of the circle of
confusion of a point at infinity, so coc(z) = aperture * |1 - focus / z|.
"""
from dataclasses import dataclass
import numpy as np
from . import style as S


@dataclass
class Camera:
    pos: np.ndarray
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    focal: float = 1000.0
    focus: float = 10.0
    aperture: float = 0.0

    def basis(self):
        """rows: right, up, forward (unit vectors in world space)"""
        y, p, r = np.radians([self.yaw, self.pitch, self.roll])
        f = np.array([np.sin(y) * np.cos(p), np.sin(p), np.cos(y) * np.cos(p)])
        rt = np.array([np.cos(y), 0.0, -np.sin(y)])
        up = np.cross(f, rt)
        c, s = np.cos(r), np.sin(r)
        return np.stack([rt * c - up * s, up * c + rt * s, f])

    def dims(self, scale=None):
        s = S.SCALE if scale is None else scale
        return S.W0 * s, S.H0 * s, self.focal * s

    def project(self, P, scale=None):
        """world (N,3) -> screen x, screen y, depth along the view axis (at the render's scale, or `scale`)"""
        W, H, f = self.dims(scale)
        R = self.basis(); Q = (np.asarray(P, np.float64) - np.asarray(self.pos, np.float64)) @ R.T
        z = Q[..., 2]; zs = np.where(np.abs(z) < 1e-9, 1e-9, z)
        return W / 2 + f * Q[..., 0] / zs, H / 2 - f * Q[..., 1] / zs, z

    def rays(self, xs, ys, scale=None):
        """unit world directions through screen points"""
        W, H, f = self.dims(scale)
        R = self.basis()
        d = ((np.asarray(xs, np.float64) - W / 2)[..., None] * R[0] - (np.asarray(ys, np.float64) - H / 2)[..., None] * R[1]
             + f * R[2])
        return d / np.linalg.norm(d, axis=-1, keepdims=True)

    def coc(self, z):
        """circle of confusion radius in full-frame pixels at depth z"""
        return self.aperture * np.abs(1.0 - self.focus / np.maximum(z, 1e-3))

    def moved(self, **kw):
        d = dict(pos=self.pos, yaw=self.yaw, pitch=self.pitch, roll=self.roll, focal=self.focal, focus=self.focus,
                 aperture=self.aperture)
        d.update(kw); return Camera(**d)
