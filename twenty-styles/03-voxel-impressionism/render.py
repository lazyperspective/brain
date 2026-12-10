"""Render driver: static pass once, then per-frame water + life + post."""
import json, os, sys, time, subprocess
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import *
import kernels as K
from life import Life

T = NFRAMES / FPS


def load_scene():
    z = np.load(os.path.join(HERE, 'work', 'scene.npz'))
    mat, col = z['mat'], z['col']
    nx, ny, nz = mat.shape
    occ = (mat > 0).reshape(nx // 4, 4, ny // 4, 4, nz // 4, 4).any(axis=(1, 3, 5)).astype(np.uint8)
    anchors = json.load(open(os.path.join(HERE, 'work', 'anchors.json')))
    return mat, col, occ, anchors


def smooth_normals(mat):
    occ = (mat > 0).astype(np.float32)
    bl = ndimage.gaussian_filter(occ, 1.6)
    del occ
    g = np.stack(np.gradient(bl), -1)
    del bl
    n = np.linalg.norm(g, axis=-1, keepdims=True) + 1e-6
    return np.clip(-g / n * 127, -127, 127).astype(np.int8)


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
        self.wn = smooth_normals(self.mat)
        K.static_pass(self.mat, self.col, self.occ, self.wn, H, Wd, self.S, self.cam, self.L, self.fogp, ss, nsky,
                      self.land, self.land_sun, self.wfrac, self.depth, self.hitpos, self.refl, self.under, self.wsh)
        print('static pass %.1fs' % (time.time() - t0), flush=True)
        land2d = (self.mat[:, :, W] > 0)
        self.shore = ndimage.distance_transform_edt(~land2d).astype(np.float64)
        self.life = Life(self.anchors, T)

    def proj(self, pts):
        pts = np.asarray(pts, float)
        q = pts - CW
        sx = self.Wd / 2 + self.S * (q @ RV)
        sy = self.H / 2 - self.S * (q @ UV)
        return sx, sy

    def rect(self, pts, pad=3):
        sx, sy = self.proj(pts)
        return int(sx.min()) - pad, int(sx.max()) + pad + 1, int(sy.min()) - pad, int(sy.max()) + pad + 1

    @staticmethod
    def corners(mocc, o):
        nx, ny, nz = mocc.shape
        return np.array([[o[0] + a * nx, o[1] + b * ny, o[2] + c * nz] for a in (0, 1) for b in (0, 1) for c in (0, 1)])

    def frame(self, fi):
        t = fi / FPS
        lf = self.life
        objs = lf.objects(t)
        refl = self.refl.copy()
        for (mocc, mcol, o, seed, rf, wk) in objs:
            if not rf:
                continue
            c = self.corners(mocc, o)
            cm = c.copy(); cm[:, 2] = 2 * W - cm[:, 2]
            x0, x1, y0, y1 = self.rect(cm)
            K.draw_model(refl, self.depth, self.H, self.Wd, self.S, self.cam, self.L, self.fogp, mcol, mocc, o[0], o[1], o[2],
                         self.mat, self.occ, seed, x0, x1, y0, y1, 1, refl)
        out = self.land.copy()
        wake = lf.wake(t, self.shore.shape)
        K.water_pass(self.H, self.Wd, self.S, self.cam, self.L, self.fogp, t, T, 1.0,
                     self.wfrac, refl, self.under, self.wsh, self.shore, wake, out)
        depth = self.depth.copy()
        for (mocc, mcol, o, seed, rf, wk) in objs:
            c = self.corners(mocc, o)
            s = (c[:, 2] - (W - 1)) / L[2]
            cs = np.concatenate([c, c - s[:, None] * L[None, :]])
            x0, x1, y0, y1 = self.rect(cs)
            K.shadow_model(out, self.land_sun, self.wfrac, self.hitpos, self.H, self.Wd, self.L, mocc, o[0], o[1], o[2], x0, x1, y0, y1)
        for (mocc, mcol, o, seed, rf, wk) in objs:
            x0, x1, y0, y1 = self.rect(self.corners(mocc, o))
            K.draw_model(out, depth, self.H, self.Wd, self.S, self.cam, self.L, self.fogp, mcol, mocc, o[0], o[1], o[2],
                         self.mat, self.occ, seed, x0, x1, y0, y1, 0, refl)
        cubes = lf.smoke(t)
        K.draw_cubes(out, depth, self.H, self.Wd, self.S, self.cam, self.L, self.fogp, cubes, self.mat, self.occ)
        K.draw_birds(out, lf.birds(t, self.S), self.H, self.Wd)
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

    if mode == 'anim':
        r = Renderer(res=1.0, ss=2, nsky=6)
        outp = os.path.join(HERE, 'out', 'clip.mp4')
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (r.Wd, r.H), '-r', str(FPS),
               '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', '-threads', '1', outp]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        keep = [int(x) for x in sys.argv[2:]] if len(sys.argv) > 2 else []
        for fi in range(NFRAMES):
            img = r.frame(fi)
            p.stdin.write(img.tobytes())
            if fi in keep:
                Image.fromarray(img).save(os.path.join(HERE, 'work', 'anim_%03d.png' % fi))
            if fi % 10 == 0:
                print('frame', fi, '%.0fs' % (time.time() - t0), flush=True)
        p.stdin.close(); p.wait()
        print('total %.1fs' % (time.time() - t0))
