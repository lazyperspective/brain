"""Pre-render the expensive, static parts: bust G-buffer (full res), the eye
window for a range of eye states, and the bust's light-space depth map."""
import os, sys, time, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bust

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work', 'cache')
EYE_BOX = (400, 440, 624, 600)      # full-res pixel window around the eyes
NEYE = 13


def eye_state(e):
    """e in [0,1]: 0 = lowered, 1 = lifted to the viewer."""
    a, b = np.array(bust.EYES_DOWN), np.array(bust.EYES_UP)
    s = e * e * (3 - 2 * e)
    return tuple(a + (b - a) * s)


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    if not os.path.exists(f'{OUT}/bust.npz'):
        g = bust.render_buffers(bust.EYES_DOWN, 0.0, 1.0)
        np.savez_compressed(f'{OUT}/bust.npz', **{k: v.astype(np.float32) for k, v in g.items()})
        print('bust', time.time() - t0, flush=True)
    if not os.path.exists(f'{OUT}/lightmap.npy'):
        lm = bust.render_lightmap(bust.EYES_DOWN)
        np.save(f'{OUT}/lightmap.npy', lm.astype(np.float32))
        print('lightmap', time.time() - t0, flush=True)
    if not os.path.exists(f'{OUT}/eyes.npz'):
        res = {}
        for k in range(NEYE):
            g = bust.render_buffers(eye_state(k / (NEYE - 1)), 0.0, 1.0, EYE_BOX)
            for key, v in g.items():
                res.setdefault(key, []).append(v.astype(np.float32))
        np.savez_compressed(f'{OUT}/eyes.npz', **{k: np.stack(v) for k, v in res.items()})
        print('eyes', time.time() - t0, flush=True)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'clean':
        import shutil
        shutil.rmtree(OUT, ignore_errors=True)
    main()
