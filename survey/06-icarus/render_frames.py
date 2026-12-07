"""Stage 2: composite cached G-buffers into final frames (2 workers), then encode with ffmpeg."""
import os, sys, time, subprocess
import numpy as np
from multiprocessing import Pool
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
GB = os.path.join(HERE, 'work', 'gb')
FR = os.path.join(HERE, 'work', 'frames')
N = 240


def one(i):
    sys.path.insert(0, HERE)
    import rig, frame
    fn = os.path.join(FR, 'f_%03d.png' % i)
    if os.path.exists(fn):
        return i, 0.0
    t0 = time.time()
    t = i / 30.0
    d = np.load(os.path.join(GB, 'gb_%03d.npz' % i))
    gb = dict(lum=d['lum'], mat=d['mat'], depth=d['depth'])
    _, _, info = rig.build(t)
    img, base = frame.make(t, gb, info)
    Image.fromarray(img).save(fn, compress_level=1)
    return i, time.time() - t0


if __name__ == '__main__':
    os.makedirs(FR, exist_ok=True)
    frames = list(range(int(sys.argv[1]) if len(sys.argv) > 1 else 0, int(sys.argv[2]) if len(sys.argv) > 2 else N))
    t0 = time.time()
    with Pool(2) as p:
        for i, dt in p.imap_unordered(one, frames):
            print('frame %03d %.1fs' % (i, dt), flush=True)
    print('total %.1fs' % (time.time() - t0), flush=True)
    if len(frames) == N:
        out = os.path.join(HERE, 'out', 'clip.mp4')
        subprocess.run(['nice', 'ffmpeg', '-y', '-v', 'error', '-framerate', '30', '-i', os.path.join(FR, 'f_%03d.png'),
                        '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                        '-threads', '2', '-an', out], check=True)
        print('encoded', out)
