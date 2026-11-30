"""Texture-based autostereogram (wall-eyed), centre-out, sub-pixel, temporally coherent.

Every frame samples the SAME fixed texture; only the per-pixel texture coordinate u
changes, and it changes continuously with the depth map, so there is no per-frame noise.
"""
import numpy as np
import cv2

P = 120            # far-plane separation (px) = texture period, ~W/9
MU = 0.30          # depth-of-field fraction (Thimbleby et al.)
E = 2 * P          # eye separation in px, so S(0) = P

def S(D):
    """Separation for depth D in [0,1] (1 = nearest)."""
    return E * (1 - MU * D) / (2 - MU * D)

def S_inv(s):
    return (E - 2 * s) / (MU * (E - s))

def _sample_rows(A, xq):
    """Linear-sample each row of A (H,W) at fractional columns xq (H,W)."""
    h, w = A.shape
    return cv2.remap(A.astype(np.float32), xq.astype(np.float32),
                     np.repeat(np.arange(h, dtype=np.float32)[:, None], w, 1),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

def separation_maps(D):
    """sepR(x): pair (x - s, x) whose midpoint depth defines s.  sepL(x): pair (x, x + s)."""
    h, w = D.shape
    xs = np.broadcast_to(np.arange(w, dtype=np.float32), (h, w))
    sR = np.full((h, w), P * 0.9, np.float32)
    sL = sR.copy()
    for _ in range(3):
        sR = S(_sample_rows(D, xs - sR / 2))
        sL = S(_sample_rows(D, xs + sL / 2))
    return sR.astype(np.float32), sL.astype(np.float32)

def texture_coords(D):
    h, w = D.shape
    sR, sL = separation_maps(D)
    u = np.zeros((h, w), np.float64)
    c0 = w // 2 - P // 2
    u[:, c0:c0 + P] = np.arange(P)[None, :] + 0.5
    half = P / 2

    def interp(q):
        i0 = np.floor(q).astype(int)
        f = q - i0
        rows = np.arange(h)
        a = u[rows, i0]
        b = u[rows, i0 + 1]
        d = np.mod(b - a + half, P) - half
        return np.mod(a + f * d, P)

    def interp_rows(q, m):
        rows = np.nonzero(m)[0]
        qq = q[rows]
        i0 = np.floor(qq).astype(int)
        f = qq - i0
        a = u[rows, i0]
        b = u[rows, i0 + 1]
        d = np.mod(b - a + half, P) - half
        return np.mod(a + f * d, P)

    # Seed strip: the pattern is free only until a pixel's partner falls inside it.
    # The seed is therefore row-adaptive (width = local separation, not a fixed P):
    # any pixel whose partner lies at or right of c0 is constrained.
    smin = int(np.floor(sR.min()))
    for x in range(c0 + smin, w):
        q = x - sR[:, x].astype(np.float64)
        m = q >= c0
        if m.all():
            u[:, x] = interp(q)
        elif m.any():
            u[m, x] = interp_rows(q, m)
    for x in range(c0 - 1, -1, -1):
        u[:, x] = interp(x + sL[:, x].astype(np.float64))
    return u

class Stereogram:
    def __init__(self, tex, SX):
        # tex: (H, P*SX, 3) linear light, horizontally periodic. Pad for wrap sampling.
        self.SX = SX
        pad = 4
        self.pad = pad
        self.tex = np.concatenate([tex[:, -pad:], tex, tex[:, :pad]], 1).astype(np.float32)

    def render(self, D):
        h, w = D.shape
        u = texture_coords(D)
        mx = (u * self.SX - 0.5 + self.pad).astype(np.float32)
        my = np.repeat(np.arange(h, dtype=np.float32)[:, None], w, 1)
        return cv2.remap(self.tex, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

def decode(img, smin=90, smax=124, win=13):
    """Recover depth from a stereogram: best repeat offset per pixel (SSD over a window),
    parabolic sub-pixel refinement, then place the result at the pair midpoint."""
    I = img.astype(np.float32)
    h, w = I.shape[:2]
    offs = np.arange(smin, smax + 1)
    cost = np.full((len(offs), h, w), np.inf, np.float32)
    for k, o in enumerate(offs):
        diff = ((I[:, o:] - I[:, :-o]) ** 2).sum(-1)
        c = cv2.boxFilter(diff, -1, (win, win), normalize=True, borderType=cv2.BORDER_REFLECT)
        cost[k, :, o:] = c
    k = np.argmin(cost, 0)
    kk = np.clip(k, 1, len(offs) - 2)
    r = np.arange(h)[:, None]; cidx = np.arange(w)[None, :]
    c0 = cost[kk - 1, r, cidx]; c1 = cost[kk, r, cidx]; c2 = cost[kk + 1, r, cidx]
    den = c0 - 2 * c1 + c2
    sub = np.where((den > 1e-9) & np.isfinite(den), 0.5 * (c0 - c2) / np.where(den > 1e-9, den, 1), 0)
    s = offs[kk] + np.clip(sub, -1, 1)
    valid = np.isfinite(c1) & (np.arange(w)[None, :] >= smax)
    D_at_right = np.clip(S_inv(s), 0, 1)
    # the pair (x - s, x) is perceived at its midpoint: move each estimate to x - s/2
    xs = np.broadcast_to(np.arange(w, dtype=np.float32), (h, w))
    # inverse warp: for each target column, sample the estimate at target + s_target/2 (iterate)
    sT = np.full((h, w), P * 0.9, np.float32)
    for _ in range(3):
        sT = _sample_rows(s.astype(np.float32), xs + sT / 2)
    Dm = _sample_rows(D_at_right.astype(np.float32), xs + sT / 2)
    vm = _sample_rows(valid.astype(np.float32), xs + sT / 2) > 0.99
    return Dm, vm
