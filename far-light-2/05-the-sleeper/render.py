"""05-the-sleeper: render a still or the 60-frame loop.

usage: python render.py still [t]     -> work/still.png
       python render.py frames A B    -> work/frames/fNNN.png for A<=i<B
"""
import os
import sys
import time
import pickle
import numpy as np
from scipy import ndimage
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import scene
import paint
import sprites

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
CACHE = os.path.join(WORK, 'static.pkl')


def get_static():
    if os.path.exists(CACHE):
        with open(CACHE, 'rb') as f:
            return pickle.load(f)
    S = scene.build_static()
    S['fb'] = scene.sea_noise()
    S['weave'] = paint.canvas_weave()
    S['dabs'] = paint.layout(S['tier'], S['flow'])
    # glitter density on the sea
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    s = np.clip((yy - scene.HORIZON) / (scene.shore_y(xx[0])[None, :] - scene.HORIZON), 0, 1)
    g = np.exp(-((xx - 430) / 380.0) ** 2) * smoothstep(0.0, 0.08, s) * smoothstep(0.85, 0.35, s)
    g = g * np.clip(0.55 + 0.9 * fbm((H, W), 50, 301, 3), 0, 1.2)
    S['glitter'] = (g * S['sea']).astype(np.float32)
    # region whose dabs change over time
    dyn = S['sea'] | ((yy > scene.shore_y(xx[0])[None, :] - 4) & (yy < scene.shore_y(xx[0])[None, :] + 45))
    dyn &= ~S['headm']
    S['dyn'] = ndimage.binary_dilation(dyn, iterations=8)
    S['cbias'] = (0.07 * (S['beach'] & ~S['headm']) + 0.03 * S['headm']).astype(np.float32)
    with open(CACHE, 'wb') as f:
        pickle.dump(S, f, protocol=4)
    return S


def halo(ref, amount=0.5, sigma=9):
    """Seurat's irradiation: exaggerate light/dark contrast at the edges of forms."""
    lab = lin_to_oklab(ref)
    Lb = ndimage.gaussian_filter(lab[..., 0], sigma)
    lab[..., 0] = np.clip(lab[..., 0] + amount * (lab[..., 0] - Lb), 0, 1)
    return np.clip(oklab_to_lin(lab), 0, 1).astype(np.float32)


def frame_ref(S, t):
    ref = S['ref'].copy()
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rows = slice(int(scene.HORIZON) - 2, 1420)
    X, Y = xx[rows], yy[rows]
    fb = {k: v[rows] for k, v in S['fb'].items()}
    sea = S['sea'][rows] & ~S['headm'][rows]
    seac = scene.sea_color(X, Y, t, fb)
    r = ref[rows]
    r = np.where(sea[..., None], seac, r)
    sheet, wcol, foam, e = scene.swash(X, Y, t, fb)
    m = sheet & ~S['headm'][rows]
    r = np.where(m[..., None], wcol, r)
    # darker freshly-wet band just behind the retreating water
    r = np.where((foam > 0)[..., None] & ~S['headm'][rows][..., None], mix(r, srgb8((252, 252, 246)), foam), r)
    ref[rows] = r
    # the child's reflection in the wet sand and the wash
    cx, cy = scene.CHILD
    win = (slice(int(cy), int(cy + 50)), slice(int(cx - 25), int(cx + 25)))
    Xw, Yw = xx[win], yy[win]
    cc, ca = scene.child_layer(Xw, 2 * cy - Yw + 2)
    ripple = 1 + 0.6 * np.sin(Yw * 1.3 + 2 * np.pi * t * 2)
    ref[win] = mix(ref[win], cc * 0.92, np.clip(0.38 * ca * ripple, 0, 0.6))
    return ref


def render(S, t, sprite_list=True):
    ref = frame_ref(S, t)
    ref = halo(ref, 0.45, 10)
    D = S['dabs']
    xi = np.clip(D['x'].astype(int), 0, W - 1)
    yi = np.clip(D['y'].astype(int), 0, H - 1)
    under = D['layer'] == 0
    rb = np.stack([ndimage.gaussian_filter(ref[..., c], 3.5) for c in range(3)], -1)
    rs = np.stack([ndimage.gaussian_filter(ref[..., c], 0.8) for c in range(3)], -1)
    T = np.where(under[:, None], rb[yi, xi], rs[yi, xi])
    cols = paint.divide(T, D['r1'], D['r2'], D['r3'], D['jl'], comp_bias=S['cbias'][yi, xi])
    # underlayer: local colour, lightly divided (mixed on the palette)
    cols = np.where(under[:, None], 0.55 * T + 0.45 * cols, cols)
    # sea glitter: dabs flash to white/lemon on a fixed per-dab rhythm
    g = S['glitter'][yi, xi]
    n_i = 1 + (D['seed'] * 3).astype(int)
    pulse = np.cos(2 * np.pi * (n_i * t + D['ph'])) * 0.5 + 0.5
    on = (~under) & (pulse ** 6 * g > 0.22 + 0.4 * D['r3'])
    glint = np.where((D['r1'] < 0.5)[:, None], srgb8((255, 252, 236)), srgb8((255, 240, 150)))
    cols = np.where(on[:, None], glint, cols)
    img = np.empty((H, W, 3), np.float32)
    img[:] = srgb8((238, 232, 216))
    img *= (0.92 + 0.08 * S['weave'])[..., None]
    hb = np.zeros((H, W), np.float32)
    cv = np.zeros((H, W), np.float32)
    paint.splat(img, hb, cv, S['weave'], D['x'], D['y'], D['ang'], D['a'], D['b'],
                cols.astype(np.float32), D['alpha'], D['thick'], D['seed'])
    if sprite_list:
        for sp in sprites.all_sprites(t, ref):
            c = paint.divide(sp['T'], sp['r1'], sp['r2'], sp['r3'], sp['jl'])
            if 'mixT' in sp:
                c = sp['mixT'][:, None] * sp['T'] + (1 - sp['mixT'][:, None]) * c
            paint.splat(img, hb, cv, S['weave'], sp['x'], sp['y'], sp['ang'], sp['a'], sp['b'],
                        c.astype(np.float32), sp['alpha'], sp['thick'], sp['seed'])
    return paint.finish(img, hb, cv, S['weave'])


if __name__ == '__main__':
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
