"""camera.py -- a pinhole camera in metres.

World: x east (right), y up, z north (into the fjord); the water is the plane y = 0.  The camera is placed by its
position and three angles in degrees (yaw to the left of north is negative, pitch up is positive, roll clockwise is
positive) and a focal length in pixels: at a distance of `focal` metres, one metre is one pixel.
Screen x runs right and screen y runs DOWN, from the top-left corner of the 1080 x 1920 frame.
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

    def basis(self):
        """rows: right, up, forward (unit vectors in world space)"""
        y, p, r = np.radians([self.yaw, self.pitch, self.roll])
        f = np.array([np.sin(y) * np.cos(p), np.sin(p), np.cos(y) * np.cos(p)])
        rt = np.array([np.cos(y), 0.0, -np.sin(y)])
        up = np.cross(f, rt)
        c, s = np.cos(r), np.sin(r)
        return np.stack([rt * c - up * s, up * c + rt * s, f])

    def project(self, P):
        """world (N,3) -> screen x, screen y, depth along the view axis"""
        R = self.basis(); Q = (np.asarray(P, np.float64) - np.asarray(self.pos, np.float64)) @ R.T
        z = Q[:, 2]; zs = np.where(np.abs(z) < 1e-9, 1e-9, z)
        return S.W / 2 + self.focal * Q[:, 0] / zs, S.H / 2 - self.focal * Q[:, 1] / zs, z

    def rays(self, xs, ys):
        """unit world directions through screen points"""
        R = self.basis()
        d = ((np.asarray(xs, np.float64) - S.W / 2)[..., None] * R[0] - (np.asarray(ys, np.float64) - S.H / 2)[..., None] * R[1]
             + self.focal * R[2])
        return d / np.linalg.norm(d, axis=-1, keepdims=True)
