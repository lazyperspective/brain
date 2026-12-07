"""Compose cached 3D frames into final PNGs and encode. usage: render.py a b [step]"""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
import scene3d as S, compose as K, hud

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work', 'frames')


def frame(fi):
    d3 = S.cached(fi)
    img = K.compose_scene(fi, d3)
    img = hud.hud(fi, d3, img)
    return np.clip(img, 0, 255).astype(np.uint8)


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    a, b = int(sys.argv[1]), int(sys.argv[2])
    step = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    for fi in range(a, b, step):
        t0 = time.time()
        Image.fromarray(frame(fi)).save(os.path.join(OUT, 'f%03d.png' % fi))
        print(fi, '%.1fs' % (time.time() - t0), flush=True)
