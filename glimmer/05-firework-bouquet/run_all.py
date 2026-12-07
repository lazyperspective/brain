"""Render all 60 drawings with 2 worker processes, then encode out/clip.mp4."""
import os, sys, time, subprocess
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
FR = os.path.join(HERE, 'work', 'frames')


def job(i):
    os.nice(10)
    sys.path.insert(0, HERE)
    import render
    from PIL import Image
    t0 = time.time()
    Image.fromarray(render.render(i)).save(os.path.join(FR, f'd_{i:03d}.png'))
    return i, time.time() - t0


if __name__ == '__main__':
    os.makedirs(FR, exist_ok=True)
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    t0 = time.time()
    with Pool(2) as p:
        for i, dt in p.imap_unordered(job, range(60)):
            print(f'drawing {i} {dt:.1f}s', flush=True)
    print('render wall time %.1fs' % (time.time() - t0))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'out', 'clip.mp4')
    subprocess.run(['nice', 'ffmpeg', '-v', 'error', '-y', '-framerate', '15', '-i', os.path.join(FR, 'd_%03d.png'),
                    '-vf', 'fps=30', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p',
                    '-movflags', '+faststart', '-an', out], check=True)
    print('encoded', out)
