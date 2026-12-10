"""Compose a frame: lit stained board, thread shadows, threads, nails, heron, camera response.

  python3 render.py still F out.png      # one full-size frame at time F (frames, float ok)
  python3 render.py video out.mp4        # 150 frames piped to ffmpeg
"""
import os
import sys
import time
import subprocess
import numpy as np
from scipy import ndimage as ndi
from PIL import Image

import kernels as K
import scene as S
from wood import make_wood

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = S.W, S.H
LIGHT = np.array([1.0, 0.90, 0.77])
EXPOSURE = 1.55


def load_wood():
    cache = os.path.join(HERE, "work", "wood_cache.npz")
    if os.path.exists(cache):
        z = np.load(cache)
        return z["a"], z["s"], z["h"]
    a, s, h = make_wood()
    np.savez(cache, a=a, s=s, h=h)
    return a, s, h


ALB, SHEEN, HGT = load_wood()
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
# soft key from the upper left (a big window/softbox), falling off across the board
KEY = (0.42 + 0.95 * np.exp(-(((xx - 180) / 900) ** 2 + ((yy - 380) / 1250) ** 2))).astype(np.float32)
# satin-finish reflection of the softbox, broken up by the grain
GLOSS = (0.030 * np.exp(-(((xx - 300) / 420) ** 2 + ((yy - 520) / 640) ** 2)) * SHEEN).astype(np.float32)
VIGN = (1 - 0.38 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.70)) ** 2)).astype(np.float32)
VIGN = np.clip(VIGN, 0, 1) ** 1.4


def lists_arrays(L):
    return L.arrays()


def shadow_segs(seg, h, extra=0.0):
    out = seg.copy()
    d = S.SHADOW_DIR
    out[:, 0] += d[0] * h[:, 0] + extra
    out[:, 1] += d[1] * h[:, 0]
    out[:, 2] += d[0] * h[:, 1]
    out[:, 3] += d[1] * h[:, 1]
    return out


def nails_arrays(nl):
    if not nl:
        z = np.zeros(0)
        return z, z, z, np.zeros((0, 3)), z, np.zeros((0, 3))
    xs = np.array([n[0] for n in nl], float)
    ys = np.array([n[1] for n in nl], float)
    rs = np.array([n[2] for n in nl], float)
    metal = np.array([n[3] for n in nl], float)
    wr = np.array([n[4] for n in nl], float)
    wc = np.array([n[5] for n in nl], float)
    return xs, ys, rs, metal, wr, wc


def tonemap(x):
    x = x * EXPOSURE
    y = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
    y = np.clip(y, 0, 1)
    return np.where(y <= 0.0031308, 12.92 * y, 1.055 * np.power(y, 1 / 2.4) - 0.055)


def render(f, seed=None):
    sc = S.frame_scene(f)
    alb = ALB.copy()
    if sc["holes"] is not None:
        K.draw_holes(alb, sc["holes"][:, 0].copy(), sc["holes"][:, 1].copy())
    # ---------- board shadows ----------
    sb = np.zeros((H, W), np.float32)
    seg, w, col, a, sag, h = sc["board"].arrays()
    if len(seg):
        K.shadow_lines(sb, shadow_segs(seg, h), w * 1.25, np.full(len(w), 0.62) * np.minimum(a, 1))
    xs, ys, rs, metal, wr, wc = nails_arrays(sc["nails"])
    d = S.SHADOW_DIR
    nseg = np.stack([xs, ys, xs + d[0] * 10, ys + d[1] * 10], -1)
    K.shadow_lines(sb, nseg, np.full(len(xs), 1.7), np.full(len(xs), 0.75))
    K.shadow_discs(sb, xs + d[0] * 11, ys + d[1] * 11, rs * 0.95, np.full(len(xs), 0.55))
    tseg, tw, tcol, ta, tsag, th = sc["tether"].arrays()
    if len(tseg):
        K.shadow_lines(sb, shadow_segs(tseg, th), tw * 1.4, np.full(len(tw), 0.45))
    sb = ndi.gaussian_filter(sb, 1.1)
    # ---------- lit board ----------
    lit = alb * (KEY * (1 - 0.82 * sb))[..., None] * LIGHT + (GLOSS * (1 - sb))[..., None] * LIGHT
    img = lit.astype(np.float64)
    # ---------- board threads + nails ----------
    if len(seg):
        K.draw_threads(img, seg, w, col, a, sag, LIGHT * 1.0, 0.55, 0.22)
    K.draw_nails(img, xs, ys, rs, metal, wr, wc, LIGHT)
    # ---------- heron shadow ----------
    hseg, hw, hcol, ha, hsag, hh = sc["heron"].arrays()
    hz = sc["hz"]
    elev = sc["pose"]["elev"]
    sh = np.zeros((H, W), np.float32)
    off = d * hz
    hs = hseg.copy()
    hs[:, [0, 2]] += off[0]
    hs[:, [1, 3]] += off[1]
    K.shadow_lines(sh, hs, hw * (1.3 + 1.5 * elev), np.full(len(hw), 0.7))
    hx, hy, hr, hm, hwr, hwc = nails_arrays(sc["hnails"])
    K.shadow_discs(sh, hx + off[0], hy + off[1], hr * 1.1, np.full(len(hx), 0.7))
    sigma = 1.0 + 9.0 * elev
    sh = ndi.gaussian_filter(sh, sigma) * (1.0 - 0.35 * elev)
    img *= (1 - 0.85 * sh)[..., None]
    # ---------- heron + tethers (180-degree shutter: 3 sub-frame samples) ----------
    subs = [sc]
    if 0 < f < S.NF - 1:
        subs = [S.frame_scene(f - 0.25), sc, S.frame_scene(f + 0.25)]
    acc = np.zeros_like(img)
    for s2 in subs:
        im2 = img.copy()
        tseg, tw, tcol, ta, tsag, th = s2["tether"].arrays()
        hseg, hw, hcol, ha, hsag, hh = s2["heron"].arrays()
        hx, hy, hr, hm, hwr, hwc = nails_arrays(s2["hnails"])
        if len(tseg):
            K.draw_threads(im2, tseg, tw, tcol, ta, tsag, LIGHT * (1.0 + 0.08 * elev), 0.55, 0.22)
        K.draw_threads(im2, hseg, hw, hcol, ha, hsag, LIGHT * (1.0 + 0.10 * elev), 0.55, 0.22)
        K.draw_nails(im2, hx, hy, hr, hm, hwr, hwc, LIGHT * (1.0 + 0.1 * elev))
        acc += im2
    img = acc / len(subs)
    return post(img, f if seed is None else seed)


def post(img, seed):
    img = img.astype(np.float32)
    # lens: bloom/halation of bright thread masses
    br = np.clip(img - 0.55, 0, None)
    bloom = ndi.gaussian_filter(br, (5, 5, 0)) * 0.22 + ndi.gaussian_filter(br, (28, 28, 0)) * 0.16
    img = img + bloom * np.array([1.0, 0.92, 0.8], np.float32)
    img *= VIGN[..., None]
    out = tonemap(img)
    # slight lateral chromatic aberration
    for c, s in ((0, 1.0007), (2, 0.9993)):
        out[..., c] = ndi.affine_transform(out[..., c], np.array([1 / s, 1 / s]),
                                           offset=np.array([H / 2 * (1 - 1 / s), W / 2 * (1 - 1 / s)]), order=1,
                                           mode="nearest")
    rng = np.random.default_rng(int(seed * 1000) % 2 ** 31)
    g = rng.standard_normal((H, W)).astype(np.float32)
    g = ndi.gaussian_filter(g, 0.6) * 0.022
    out = out + g[..., None] * (0.6 + 0.4 * (1 - out))
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        f = float(sys.argv[2])
        t0 = time.time()
        im = render(f)
        Image.fromarray(im).save(sys.argv[3])
        print("frame %.1f  %.2fs" % (f, time.time() - t0))
    elif mode == "video":
        outp = sys.argv[2]
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", "-threads", "1", "-an", outp]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for i in range(S.NF):
            im = render(float(i))
            p.stdin.write(im.tobytes())
            if i % 10 == 0:
                print(i, "%.1fs" % (time.time() - t0), flush=True)
        p.stdin.close()
        p.wait()
        print("total %.1fs" % (time.time() - t0))
