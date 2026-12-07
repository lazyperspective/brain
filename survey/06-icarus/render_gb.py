"""Stage 1: ray-march the figure for all 240 frames and cache shaded luminance + material + depth."""
import os, sys, time
import numpy as np
import figure

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work', 'gb')
os.makedirs(OUT, exist_ok=True)
N = 240


def main(frames):
    t_all = time.time()
    for i in frames:
        fn = os.path.join(OUT, 'gb_%03d.npz' % i)
        if os.path.exists(fn):
            continue
        t = i / 30.0
        t0 = time.time()
        gb, info = figure.gbuffer(t)
        lum = figure.shade(gb)
        np.savez_compressed(fn, lum=lum.astype(np.float16), mat=gb['mat'], depth=gb['depth'].astype(np.float16))
        print('frame %03d  %.1fs' % (i, time.time() - t0), flush=True)
    print('total %.1fs' % (time.time() - t_all), flush=True)


if __name__ == '__main__':
    a = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    b = int(sys.argv[2]) if len(sys.argv) > 2 else N
    main(range(a, b))
