import os, sys, time
os.environ.setdefault('NUMBA_NUM_THREADS', '2')
import numpy as np
from PIL import Image
import scene as S
import pose
import compose as C

HERE = os.path.dirname(os.path.abspath(__file__))


def render_buffers(t):
    P, info = pose.build(t)
    cam = pose.camera(C.RW, C.RH)
    lum = np.zeros((C.RH, C.RW), np.float32); dep = np.zeros((C.RH, C.RW), np.float32)
    mat = np.zeros((C.RH, C.RW), np.int32); aux = np.zeros((C.RH, C.RW), np.float32)
    S.render(P, cam, C.RW, C.RH, lum, dep, mat, aux)
    return (lum, dep, mat), info, cam


def make_frame(f, use_cache=False, hud=True):
    t = f / C.FPS
    cpath = os.path.join(HERE, 'work', f'buf_{f:03d}.npz')
    if use_cache and os.path.exists(cpath):
        z = np.load(cpath)
        bufs = (z['lum'], z['dep'], z['mat'])
        P, info = pose.build(t)
        cam = pose.camera(C.RW, C.RH)
    else:
        bufs, info, cam = render_buffers(t)
        if use_cache:
            np.savez_compressed(cpath, lum=bufs[0].astype(np.float16), dep=bufs[1], mat=bufs[2].astype(np.int8))
    lvl, goldm, extra = C.compose(bufs, info, cam, t)
    img = C.rasterize(lvl, goldm, t)
    occ = lvl > 0
    img = C.stars(img, t, occ)
    img = C.twinkles(img, t)
    if hud:
        import hud as HUD
        img = HUD.draw(img, t, info, cam, extra)
    return np.clip(img, 0, 255).astype(np.uint8)


if __name__ == '__main__':
    f = int(sys.argv[1])
    out = sys.argv[2]
    hud = len(sys.argv) < 4 or sys.argv[3] != 'nohud'
    t0 = time.time()
    im = make_frame(f, use_cache=True, hud=hud)
    Image.fromarray(im).save(out)
    print('frame', f, time.time() - t0)
