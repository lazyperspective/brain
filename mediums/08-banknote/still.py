"""Render one still: python3 still.py <tau> <out.png>"""
import os, sys, time
if os.environ.get('MALLOC_MMAP_THRESHOLD_') is None:
    # large numpy buffers via mmap so freed memory goes back to the OS
    os.environ['MALLOC_MMAP_THRESHOLD_'] = '1048576'
    os.execv(sys.executable, [sys.executable] + sys.argv)
import numpy as np
from PIL import Image
import layers as LY
import frame as FR


def build_static():
    t0 = time.time()
    st = LY.build_all()
    FR.add_fold(st)
    st['ship_sil'] = FR.ship_sil(st['ship'])
    FR.finalize_static(st)
    import gc; gc.collect()
    print('static built in %.1fs' % (time.time() - t0), flush=True)
    return st


if __name__ == '__main__':
    tau = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
    out = sys.argv[2] if len(sys.argv) > 2 else 'work/still.png'
    st = build_static()
    t0 = time.time()
    if os.environ.get('PROFILE'):
        import cProfile, pstats
        cProfile.run('img = FR.render(st, tau)', '/tmp/claude-0/s/416957202716/scratchpad/prof')
        pstats.Stats('/tmp/claude-0/s/416957202716/scratchpad/prof').sort_stats('tottime').print_stats(18)
    img = FR.render(st, tau)
    print('frame in %.1fs' % (time.time() - t0))
    Image.fromarray(img).save(out)
