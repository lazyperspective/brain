#!/usr/bin/env python3
"""Render stills or the full clip.

  python3 render.py still T [name]     -> work/<name>.png  (full res)
  python3 render.py video              -> out/clip.mp4 (frames piped to ffmpeg)
"""
import os
import sys
import time
import subprocess
import numpy as np
from PIL import Image

os.environ.setdefault('NUMBA_NUM_THREADS', '1')
import frame as FR
import paint as P
import accents as A
import scene as S

HERE = os.path.dirname(os.path.abspath(__file__))


class Renderer:
    def __init__(self):
        self.fr = FR.Frame()
        self.pt = P.Painter()
        self.gl = A.Glitter()
        from scipy.ndimage import maximum_filter, gaussian_filter
        st = self.fr.st
        trees = np.maximum(st.a_side, st.a_far * 0.6)
        trees = np.maximum(trees, np.where(st.water, 0, 0))
        # reflected trees are detail too
        V = st.V; sh = st.shore[None, :]
        vr = np.clip(((2 * sh - V) * S.SC - 0.5).astype(int), 0, S.H0 - 1)
        refl = np.take_along_axis(trees, vr, 0) * st.water
        det = gaussian_filter(maximum_filter(np.maximum(trees, refl * 0.7), 3), 1.5)
        self.pt.set_detail(np.clip(det, 0, 1))
        A._hist['fn'] = lambda tb: FR.skeleton(tb)[2]

    def render(self, t):
        hdr = self.fr.render(t)
        ref = FR.tonemap(hdr)
        # gentle saturation lift before painting
        Y = ref @ np.array([0.3, 0.59, 0.11])
        ref = np.clip(Y[..., None] + (ref - Y[..., None]) * 1.18, 0, 1.2)
        fr = self.fr
        from scipy.ndimage import gaussian_filter as gf
        bvis = fr.beam * (0.3 + fr.fogA)
        bvis = np.clip((bvis - gf(bvis, 6)) * 3.0 + bvis * 1.2 - 0.04, 0, 0.45) * (1 - fr.aG)
        self.pt.set_beams(bvis)
        canvas = self.pt.paint(ref, self.fr.aG, self.fr.wmask, self.fr.Rmap, self.fr.sun, t)
        foot = self.fr.footB
        self.gl.draw(canvas, t, self.fr.sun[0], None)
        A.boat(canvas, t, 0.0)
        A.geese(canvas, t)
        out = self.pt.finish(canvas)
        return (out * 255 + 0.5).astype(np.uint8)


def main():
    mode = sys.argv[1]
    R = Renderer()
    if mode == 'still':
        t = float(sys.argv[2])
        name = sys.argv[3] if len(sys.argv) > 3 else f'still_{t:.2f}'
        t0 = time.time()
        img = R.render(t)
        print('frame time', time.time() - t0)
        Image.fromarray(img).save(os.path.join(HERE, 'work', name + '.png'))
    elif mode == 'video':
        out = os.path.join(HERE, 'out', 'clip.mp4')
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', '1080x1920', '-r', '30', '-i', '-', '-c:v', 'libx264', '-preset', 'slow',
               '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an',
               '-threads', '1', out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for f in range(150):
            img = R.render(f / 30.0)
            pr.stdin.write(img.tobytes())
            if f in (0, 45, 90, 105, 149):
                Image.fromarray(img).save(os.path.join(HERE, 'work', f'vf_{f:03d}.png'))
            if f % 10 == 0:
                print(f, round(time.time() - t0, 1), flush=True)
        pr.stdin.close(); pr.wait()
        print('total', time.time() - t0)


if __name__ == '__main__':
    main()
