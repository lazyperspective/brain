"""camera.py -- a macro lens on a motion-control rig: position, target, focal length, focus distance and aperture."""
import math
from dataclasses import dataclass
import numpy as np

W, H, FPS = 1080, 1920, 30


@dataclass
class Camera:
    pos: tuple
    target: tuple
    vfov: float = 30.0                  # vertical field of view, degrees
    focus: float = 0.0                  # focus distance along the view axis, mm (0 = on the target)
    roll: float = 0.0                   # degrees
    aperture: float = 0.0               # entrance pupil diameter, mm (0 = pinhole)
    scale: float = 1.0                  # render scale (0.5 for quick previews)

    @property
    def w(self): return int(round(W * self.scale))

    @property
    def h(self): return int(round(H * self.scale))

    def basis(self):
        p = np.asarray(self.pos, float); f = np.asarray(self.target, float) - p; f /= np.linalg.norm(f)
        r = np.cross(f, [0.0, 0.0, 1.0]); r /= np.linalg.norm(r)
        d = np.cross(f, r)
        a = math.radians(self.roll)
        r, d = r * math.cos(a) + d * math.sin(a), -r * math.sin(a) + d * math.cos(a)
        return r, d, f

    @property
    def fpx(self):
        return 0.5 * self.h / math.tan(math.radians(self.vfov) / 2)

    def array(self):
        r, d, f = self.basis()
        return np.concatenate([np.asarray(self.pos, float), r, d, f, [self.fpx, self.focus_distance(), self.aperture]])

    def focus_distance(self):
        if self.focus > 0: return self.focus
        r, d, f = self.basis()
        return float(np.dot(np.asarray(self.target, float) - np.asarray(self.pos, float), f))

    def project(self, P):
        r, d, f = self.basis(); Q = np.asarray(P, float) - np.asarray(self.pos, float)
        z = Q @ f; zs = np.where(np.abs(z) < 1e-9, 1e-9, z)
        return self.w / 2 + self.fpx * (Q @ r) / zs, self.h / 2 + self.fpx * (Q @ d) / zs, z
