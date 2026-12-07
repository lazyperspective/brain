"""Render all 240 frames with 2 workers, encode the clip, pick the still."""
import os, sys, time, subprocess, shutil
os.environ.setdefault('NUMBA_NUM_THREADS', '1')
import numpy as np
from multiprocessing import Pool
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FR = os.path.join(HERE, 'work', 'frames')
OUT = os.path.join(HERE, 'out')
_fz = None


def work(f):
    global _fz
    import render
    if _fz is None:
        _fz = render.frozen_insets()
    p = os.path.join(FR, f'f{f:03d}.png')
    if os.path.exists(p):
        return f, 0.0
    t0 = time.time()
    im, _ = render.render_frame(f, True, _fz)
    Image.fromarray(im).save(p)
    return f, time.time() - t0


def main():
    os.makedirs(FR, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    import cache
    cache.main()
    import render
    render.frozen_insets()
    t1 = time.time()
    frames = [int(a) for a in sys.argv[1:]] or list(range(240))
    with Pool(2) as pool:
        for f, dt in pool.imap_unordered(work, frames):
            print(f'frame {f:03d} {dt:5.1f}s  elapsed {time.time() - t0:6.0f}s', flush=True)
    t2 = time.time()
    if len(frames) == 240:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', os.path.join(FR, 'f%03d.png'),
                        '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                        '-an', os.path.join(OUT, 'clip.mp4')], check=True)
        shutil.copy(os.path.join(FR, 'f180.png'), os.path.join(OUT, 'still.png'))
    print(f'cache+freeze {t1 - t0:.0f}s  frames {t2 - t1:.0f}s  total {time.time() - t0:.0f}s')


if __name__ == '__main__':
    main()
