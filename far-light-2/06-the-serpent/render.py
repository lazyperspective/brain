"""06-the-serpent: Delft tile panel.

usage: python render.py still [t]     -> work/still.png
       python render.py frames A B    -> work/frames/fNNN.png
"""
import os
import sys
import time
import pickle
import numpy as np
from scipy import ndimage
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scene
import tiles

WORK = os.path.join(HERE, 'work')
CACHE = os.path.join(WORK, 'static.pkl')
NF = 60


def get_static():
    if os.path.exists(CACHE):
        with open(CACHE, 'rb') as f:
            return pickle.load(f)
    t0 = time.time()
    Ds, hubs = scene.static_layer()
    print('static painting %.1fs' % (time.time() - t0))
    t0 = time.time()
    T = tiles.build_tiles()
    print('tiles %.1fs' % (time.time() - t0))
    S = dict(Ds=Ds, hubs=hubs, T=T)
    with open(CACHE, 'wb') as f:
        pickle.dump(S, f, protocol=4)
    return S


def render(S, t):
    Dd, occ = scene.dynamic_layer(t)
    occ = ndimage.binary_dilation(occ > 0.3, iterations=3).astype(np.float32)
    occ = ndimage.gaussian_filter(occ, 1.0)
    D = 1 - (1 - S['Ds'] * (1 - occ)) * (1 - Dd)
    return tiles.compose(D, S['T'])


if __name__ == '__main__':
    os.makedirs(WORK, exist_ok=True)
    mode = sys.argv[1]
    S = get_static()
    if mode == 'still':
        t = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
        t0 = time.time()
        out = render(S, t)
        print('frame %.1fs' % (time.time() - t0))
        Image.fromarray(out).save(os.path.join(WORK, 'still.png'))
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        os.makedirs(os.path.join(WORK, 'frames'), exist_ok=True)
        for i in range(a, b):
            t0 = time.time()
            out = render(S, i / NF)
            Image.fromarray(out).save(os.path.join(WORK, 'frames', 'f%03d.png' % i))
            print('frame', i, '%.1fs' % (time.time() - t0), flush=True)
