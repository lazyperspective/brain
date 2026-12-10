"""Render driver: static pass once, then per-frame water + life + post."""
import json, os, sys, time, subprocess
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import *
import kernels as K

T = NFRAMES / FPS


def load_scene():
    z = np.load(os.path.join(HERE, 'work', 'scene.npz'))
    mat, col = z['mat'], z['col']
    nx, ny, nz = mat.shape
    occ = (mat > 0).reshape(nx // 4, 4, ny // 4, 4, nz // 4, 4).any(axis=(1, 3, 5)).astype(np.uint8)
    anchors = json.load(open(os.path.join(HERE, 'work', 'anchors.json')))
    return mat, col, occ, anchors


def wall_normals():
    X, Y = np.meshgrid(np.arange(NX) + 0.5, np.arange(NY) + 0.5, indexing='ij')
    DX, DY = X - TC[0], Y - TC[1]
    U = DX * HD[0] + DY * HD[1]
    V = DX * LV[0] + DY * LV[1]
    a, b = 80.0, 66.0
    gu, gv = U / a ** 2, V / b ** 2
    gx = gu * HD[0] + gv * LV[0]
    gy = gu * HD[1] + gv * LV[1]
    n = np.sqrt(gx ** 2 + gy ** 2) + 1e-9
    return np.stack([gx / n, gy / n], -1).astype(np.float64)


class Renderer:
    def __init__(self, res=1.0, ss=2, nsky=6):
        self.H, self.Wd = int(HEIGHT * res), int(WIDTH * res)
        self.S = SCALE * res
        self.mat, self.col, self.occ, self.anchors = load_scene()
        self.cam = np.array([*CW, *RV, *UV, *D, W], np.float64)
        self.L = L.astype(np.float64)
        self.fogp = np.array([70.0, 300.0, 0.5])
        H, Wd = self.H, self.Wd
        self.land = np.zeros((H, Wd, 3)); self.land_sun = np.zeros((H, Wd, 3))
        self.wfrac = np.zeros((H, Wd)); self.depth = np.zeros((H, Wd)); self.hitpos = np.zeros((H, Wd, 4))
        self.refl = np.zeros((H, Wd, 3)); self.under = np.zeros((H, Wd, 3)); self.wsh = np.zeros((H, Wd))
        t0 = time.time()
        self.wn = wall_normals()
        K.static_pass(self.mat, self.col, self.occ, self.wn, H, Wd, self.S, self.cam, self.L, self.fogp, ss, nsky,
                      self.land, self.land_sun, self.wfrac, self.depth, self.hitpos, self.refl, self.under, self.wsh)
        print('static pass %.1fs' % (time.time() - t0), flush=True)
        land2d = (self.mat[:, :, W] > 0) | (self.mat[:, :, W - 1] > 0)
        self.shore = ndimage.distance_transform_edt(~land2d).astype(np.float64)

    def frame(self, fi):
        t = fi / FPS
        out = self.land.copy()
        wake = np.zeros_like(self.shore)
        K.water_pass(self.H, self.Wd, self.S, self.cam, self.L, self.fogp, t, T, 1.0,
                     self.wfrac, self.refl, self.under, self.wsh, self.shore, wake, out)
        return self.post(out)

    def post(self, img):
        # bloom
        lum = img.mean(axis=2)
        br = np.clip(img - 1.0, 0, None)
        small = br[::4, ::4]
        b1 = ndimage.gaussian_filter(small, (6, 6, 0))
        b2 = ndimage.gaussian_filter(small, (24, 24, 0))
        bl = ndimage.zoom(b1 * 0.5 + b2 * 0.9, (4, 4, 1), order=1)[:img.shape[0], :img.shape[1]]
        img = img + bl * np.array([1.0, 0.85, 0.65])
        # filmic tonemap (ACES fit)
        x = img * 0.85
        a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
        y = np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0, 1)
        y = y ** (1 / 2.2)
        return (np.clip(y, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        res = float(sys.argv[2]); fi = int(sys.argv[3]); name = sys.argv[4]
        r = Renderer(res=res, ss=2 if res >= 0.99 else 1, nsky=6 if res >= 0.99 else 2)
        t0 = time.time()
        img = r.frame(fi)
        print('frame %.1fs' % (time.time() - t0))
        Image.fromarray(img).save(os.path.join(HERE, 'work', name))
