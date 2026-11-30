"""Ocean-themed texture, exactly periodic horizontally with period P.

Returns a float32 RGB array of shape (H, P*SX, 3): SX samples per output pixel
horizontally (band-limited, so it can be resampled at any sub-pixel offset
without shimmer). Vertically it does not need to tile, so it also carries the
light-to-deep water gradient.
"""
import numpy as np
import cv2

def hexc(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)

def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)

def periodic_noise(rng, X, Y, P, H, nmodes=40, fmin=1, fmax=6, ymin=1.0, ymax=10.0, slope=1.0):
    """Sum of random plane waves; integer horizontal frequency -> exact period P."""
    out = np.zeros_like(X)
    tot = 0.0
    for _ in range(nmodes):
        n = rng.integers(fmin, fmax + 1) * rng.choice([-1, 1])
        m = rng.uniform(ymin, ymax) * rng.choice([-1, 1])
        k = np.hypot(n, m * P / H)
        a = 1.0 / (k ** slope)
        ph = rng.uniform(0, 2 * np.pi)
        out += a * np.cos(2 * np.pi * (n * X / P + m * Y / H) + ph)
        tot += a * a
    return out / np.sqrt(tot / 2)

def ramp(t, stops):
    """Piecewise-linear colour ramp. stops: list of (pos, rgb)."""
    t = np.clip(t, 0, 1)
    pos = np.array([s[0] for s in stops])
    cols = np.stack([s[1] for s in stops])
    out = np.empty(t.shape + (3,), np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, pos, cols[:, c])
    return out

def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def make_texture(P=120, H=1350, SX=4, SY=2, seed=7):
    rng = np.random.default_rng(seed)
    W2, H2 = P * SX, H * SY
    # coordinates in output-pixel units
    xs = (np.arange(W2) + 0.5) / SX
    ys = (np.arange(H2) + 0.5) / SY
    X, Y = np.meshgrid(xs, ys)
    X = X.astype(np.float32); Y = Y.astype(np.float32)

    # ---- marbled water base -------------------------------------------------
    wx = periodic_noise(rng, X, Y, P, H, 30, 1, 3, 2, 14) * 9.0
    wy = periodic_noise(rng, X, Y, P, H, 30, 1, 3, 2, 14) * 9.0
    base = periodic_noise(rng, X + wx, Y + wy, P, H, 50, 1, 5, 3, 30, slope=1.2)
    depth = Y / H  # 0 top, 1 bottom

    deep = [(0.0, hexc('#010818')), (0.3, hexc('#041d52')), (0.55, hexc('#0a3f86')),
            (0.78, hexc('#0d6f98')), (1.0, hexc('#25b3ad'))]
    t = 0.3 + 0.2 * base + 0.42 * (0.4 - depth)
    col = srgb_to_lin(ramp(t, deep))

    # flowing current lines (contours of a warped field)
    g = periodic_noise(rng, X + 0.6 * wx, Y + 0.6 * wy, P, H, 40, 1, 4, 2, 18, slope=1.4)
    gy, gx = np.gradient(g, 1.0 / SY, 1.0 / SX)
    gm = np.hypot(gx, gy) + 1e-4
    K = 7.0
    v = g * K
    dist = np.abs(v - np.round(v)) / (gm * K)   # distance (px) to the nearest contour
    line = 1.0 - smooth(0.1, 0.8, dist)
    line_col = srgb_to_lin(hexc('#7ff0e0'))
    la = (0.42 - 0.12 * depth)[..., None] * line[..., None]
    col = col * (1 - la) + line_col * la

    # ---- irregular seigaiha scales (concentric wave-scales, layered by y) --
    ring_sets = [
        [hexc('#1d7fbf'), hexc('#0a2f6b'), hexc('#2fb5c0'), hexc('#bff6ee')],
        [hexc('#2aa3b5'), hexc('#082a63'), hexc('#1c6fb5'), hexc('#9eeaf5')],
        [hexc('#1a62ad'), hexc('#06214f'), hexc('#3cc4b8'), hexc('#f0d79c')],  # warm sand rim
        [hexc('#3a8fd8'), hexc('#0b2763'), hexc('#26a0c4'), hexc('#d6f7ff')],
    ]
    region = periodic_noise(rng, X, Y, P, H, 20, 1, 2, 2, 8)  # where scales cluster
    layer = np.zeros_like(col)
    alpha = np.zeros(X.shape, np.float32)
    n_disks = 560
    cy = np.sort(rng.uniform(-30, H + 30, n_disks))
    for i in range(n_disks):
        cx = rng.uniform(0, P)
        r = rng.uniform(9, 21)
        rs = ring_sets[rng.integers(len(ring_sets))]
        y0 = max(0, int((cy[i] - r - 2) * SY)); y1 = min(H2, int((cy[i] + r + 2) * SY) + 1)
        if y1 <= y0:
            continue
        sl = slice(y0, y1)
        dx = X[sl] - cx
        dx = dx - P * np.round(dx / P)   # wrap -> periodic
        dy = Y[sl] - cy[i]
        d = np.sqrt(dx * dx + dy * dy)
        # cluster mask: fewer scales where region < 0
        keep = smooth(-0.35, 0.05, region[sl])
        cover = (1 - smooth(r - 0.6, r + 0.6, d)) * keep
        rr = d / r
        nring = 4
        idx = np.clip((rr * nring).astype(int), 0, nring - 1)
        stack = np.stack(rs)  # outer colour last
        c = stack[idx]
        # thin dark separation between rings + sheen toward the top
        fr = rr * nring - np.floor(rr * nring)
        edge = smooth(0.0, 0.12, fr) * (1 - smooth(0.88, 1.0, fr))
        sheen = 0.8 + 0.3 * np.clip(-dy / r, -1, 1)
        c = srgb_to_lin(c) * (0.35 + 0.65 * edge)[..., None] * sheen[..., None]
        a = cover[..., None]
        layer[sl] = layer[sl] * (1 - a) + c * a
        alpha[sl] = alpha[sl] * (1 - cover) + cover
    # scales sit a little darker/deeper toward the bottom
    layer *= (1.05 - 0.6 * depth)[..., None]
    col = col * (1 - alpha[..., None]) + layer

    # ---- coral sprigs: small warm branching blobs (few) --------------------
    coral = np.zeros(X.shape, np.float32)
    for _ in range(11):
        cx = rng.uniform(0, P); cy0 = rng.uniform(H * 0.25, H)
        L = rng.uniform(10, 22)
        pts = [(cx, cy0)]
        ang = -np.pi / 2 + rng.uniform(-0.4, 0.4)
        segs = []
        stackp = [(cx, cy0, ang, L, 2.4)]
        while stackp:
            px, py, a0, l, w = stackp.pop()
            qx, qy = px + l * np.cos(a0), py + l * np.sin(a0)
            segs.append((px, py, qx, qy, w))
            if l > 5:
                for da in (-0.55, 0.5):
                    stackp.append((qx, qy, a0 + da + rng.uniform(-0.2, 0.2), l * 0.68, w * 0.75))
        for (px, py, qx, qy, w) in segs:
            y0 = max(0, int((min(py, qy) - 4) * SY)); y1 = min(H2, int((max(py, qy) + 4) * SY) + 1)
            if y1 <= y0:
                continue
            sl = slice(y0, y1)
            ax = X[sl] - px; ax = ax - P * np.round(ax / P)
            ay = Y[sl] - py
            bx, by = qx - px, qy - py
            h = np.clip((ax * bx + ay * by) / (bx * bx + by * by), 0, 1)
            dd = np.hypot(ax - bx * h, ay - by * h)
            coral[sl] = np.maximum(coral[sl], 1 - smooth(w - 0.7, w + 0.7, dd))
    coral_col = srgb_to_lin(hexc('#ff9473')) * (0.95 - 0.5 * depth)[..., None]
    col = col * (1 - 0.85 * coral[..., None]) + coral_col * (0.85 * coral[..., None])

    # ---- sparkles / plankton -----------------------------------------------
    for _ in range(200):
        cx = rng.uniform(0, P); cy0 = rng.uniform(0, H)
        r = rng.uniform(0.8, 2.2)
        y0 = max(0, int((cy0 - 6) * SY)); y1 = min(H2, int((cy0 + 6) * SY) + 1)
        sl = slice(y0, y1)
        dx = X[sl] - cx; dx = dx - P * np.round(dx / P)
        d = np.hypot(dx, Y[sl] - cy0)
        s = np.exp(-(d / r) ** 2) * 1.2 + 0.25 * np.exp(-(d / (2.5 * r)) ** 2)
        col[sl] += (s * (1.1 - 0.7 * depth[sl]))[..., None] * srgb_to_lin(hexc('#e6fffb'))

    # ---- light from above: soft caustic brightening near the top -----------
    caus = periodic_noise(rng, X + wx, Y * 0.6, P, H, 30, 2, 6, 4, 24)
    caus = np.exp(-3.0 * np.abs(caus)) * np.exp(-depth * 4.0)
    col += caus[..., None] * srgb_to_lin(hexc('#bdfcf3')) * 0.55
    col *= (1.2 - 0.75 * depth)[..., None]
    col = col / (1 + 0.35 * col)  # gentle shoulder
    lum = (col * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(-1, keepdims=True)
    col = np.maximum(lum + 1.3 * (col - lum), 0)

    # band-limit (~0.5 output px), wrapping horizontally so the period stays exact
    pad = 8 * SX
    colp = np.concatenate([col[:, -pad:], col, col[:, :pad]], axis=1)
    colp = cv2.GaussianBlur(colp, (0, 0), sigmaX=0.5 * SX, sigmaY=0.4 * SY)
    col = colp[:, pad:-pad]
    col = col.reshape(H, SY, W2, 3).mean(1)          # (H, P*SX, 3), linear light
    return col.astype(np.float32), SX

if __name__ == '__main__':
    import sys
    from PIL import Image
    P = 120
    tex, SX = make_texture(P)
    img = lin_to_srgb(tex[:, ::SX])
    tiled = np.tile(img, (1, 9, 1))
    Image.fromarray((tiled * 255 + 0.5).astype(np.uint8)).save(sys.argv[1] if len(sys.argv) > 1 else 'tex.png')
