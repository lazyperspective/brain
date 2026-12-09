"""Coloured-pencil simulation helpers: paper tooth, directional stroke textures (LIC), deposit."""
import numpy as np
from numba import njit
from scipy import ndimage as ndi


@njit(cache=True)
def _lic(noise, ang, L):
    H, W = noise.shape
    out = np.zeros_like(noise)
    for y in range(H):
        for x in range(W):
            acc = noise[y, x]
            ws = 1.0
            for sgn in (-1.0, 1.0):
                px = x + 0.0
                py = y + 0.0
                for i in range(1, L):
                    iy = int(py + 0.5)
                    ix = int(px + 0.5)
                    if iy < 0 or iy >= H or ix < 0 or ix >= W:
                        break
                    a = ang[iy, ix]
                    px += sgn * np.cos(a)
                    py += sgn * np.sin(a)
                    if py < 0 or py >= H - 1 or px < 0 or px >= W - 1:
                        break
                    x0 = int(px)
                    y0 = int(py)
                    fx = px - x0
                    fy = py - y0
                    v = (noise[y0, x0] * (1 - fx) * (1 - fy) + noise[y0, x0 + 1] * fx * (1 - fy)
                         + noise[y0 + 1, x0] * (1 - fx) * fy + noise[y0 + 1, x0 + 1] * fx * fy)
                    w = 1.0 - i / L
                    acc += v * w
                    ws += w
            out[y, x] = acc / ws
    return out


def stroke_tex(shape, ang, L=16, seed=0, width=0.9, density=1.0, hatch=0.6, spacing=4.2):
    """directional pencil-stroke field, ~N(0,1).  Mix of (a) LIC-smeared noise (grainy streaks of
    finite length) and (b) quasi-parallel hatching lines whose phase wanders slowly, broken into
    strokes of varying pressure."""
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(shape).astype(np.float32)
    n = ndi.gaussian_filter(n, width)
    ang = np.broadcast_to(np.asarray(ang, np.float32), shape).astype(np.float32).copy()
    t = _lic(n, ang, int(L))
    t = (t - t.mean()) / (t.std() + 1e-9)
    if hatch > 0:
        yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
        wob = ndi.gaussian_filter(rng.standard_normal(shape).astype(np.float32), 30.0)
        wob /= wob.std() + 1e-9
        jit = ndi.gaussian_filter(rng.standard_normal(shape).astype(np.float32), 1.2)
        jit /= jit.std() + 1e-9
        am = float(np.angle(np.mean(np.exp(1j * ang.astype(np.float64)))))
        perp = -xx * np.sin(am) + yy * np.cos(am)
        hl = np.cos(2 * np.pi * perp / spacing + 2.0 * wob + 0.35 * jit)
        hl = np.sign(hl) * np.abs(hl) ** 0.6
        # strokes of finite length: modulate by a long LIC streak of coarse noise
        n2 = ndi.gaussian_filter(rng.standard_normal(shape).astype(np.float32), 2.0)
        seg = _lic(n2, ang, int(L * 1.6))
        seg = (seg - seg.mean()) / (seg.std() + 1e-9)
        hz = hl * (0.65 + 0.35 * np.tanh(seg))
        hz = (hz - hz.mean()) / (hz.std() + 1e-9)
        t = (1 - hatch) * t + hatch * hz
        t = (t - t.mean()) / (t.std() + 1e-9)
    return t.astype(np.float32)


def tooth_tex(shape, seed=1):
    rng = np.random.default_rng(seed)
    a = ndi.gaussian_filter(rng.standard_normal(shape).astype(np.float32), 0.65)
    b = ndi.gaussian_filter(rng.standard_normal(shape).astype(np.float32), 1.8)
    t = a / a.std() * 0.8 + b / b.std() * 0.45
    return (t / t.std()).astype(np.float32)


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def deposit(C, tex, tooth, burnish=0.0, grain=1.0):
    """pencil coverage from pressure map C (0..1), the stroke field and the paper tooth.
    Light pressure leaves a broken film on tooth peaks and stroke cores; heavy (burnished)
    pressure fills the tooth and goes waxy-smooth."""
    p = np.clip(C, 0, 1)
    burn = burnish * sstep(0.55, 1.0, p)
    D = p * 1.06 + (0.19 * tex + 0.19 * tooth) * (1 - 0.8 * burn) * (0.5 + 0.5 * np.sqrt(p)) * grain - 0.05
    D = np.clip(D, 0, 1)
    return sstep(0, 1, D) * sstep(0.0, 0.05, p)


class RGBA:
    """premultiplied pencil layer on transparent"""

    def __init__(self, h, w):
        self.P = np.zeros((h, w, 3), np.float32)
        self.A = np.zeros((h, w), np.float32)

    def lay(self, D, col, op=0.92):
        d = (D * op)[..., None]
        self.P = self.P * (1 - d) + np.asarray(col, np.float32) * d
        self.A = self.A * (1 - d[..., 0]) + d[..., 0]


def lay(img, D, col, op=0.92):
    d = (D * op)[..., None]
    img *= (1 - d)
    img += np.asarray(col, np.float32) * d


def over(img, L, y0=0, x0=0):
    h, w = L.A.shape
    sub = img[y0:y0 + h, x0:x0 + w]
    sub *= (1 - L.A[..., None])
    sub += L.P
