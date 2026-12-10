"""Render one still: python3 still.py <tau> <out.png> [crop specs]"""
import sys, time
import numpy as np
from PIL import Image
import layers as LY
import frame as FR


def build_static():
    t0 = time.time()
    st = LY.build_all()
    FR.add_fold(st)
    st['ship_sil'] = FR.ship_sil(st['ship'])
    print('static built in %.1fs' % (time.time() - t0), flush=True)
    return st


if __name__ == '__main__':
    tau = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
    out = sys.argv[2] if len(sys.argv) > 2 else 'work/still.png'
    st = build_static()
    t0 = time.time()
    img = FR.render(st, tau)
    print('frame in %.1fs' % (time.time() - t0))
    Image.fromarray(img).save(out)
