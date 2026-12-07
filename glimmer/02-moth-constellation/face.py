"""Procedural profile-head geometry: mask, height field, normals, shading, flow.

Everything here is static (computed once) and cached to work/face.npz.
Frame: 1080 x 1350, face in profile looking left.
"""
import os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

W, H = 1080, 1350
HERE = os.path.dirname(os.path.abspath(__file__))

# front profile, top -> bottom (x, y)
FRONT = [
    (560, 168), (470, 192), (408, 240), (376, 300), (360, 370), (356, 425),
    (348, 456), (347, 470), (356, 492), (358, 505), (350, 540), (330, 592),
    (306, 640), (288, 668), (283, 684), (290, 698), (305, 706), (322, 711),
    (326, 722), (320, 740), (309, 756), (310, 767), (322, 777), (315, 788),
    (312, 800), (321, 816), (343, 832), (346, 846), (338, 872), (341, 898),
    (360, 922), (400, 938), (450, 950), (485, 975), (500, 1040), (508, 1140),
    (515, 1250), (520, 1400),
]
# back of head / nape, bottom -> top
BACK = [
    (900, 1400), (870, 1230), (845, 1080), (858, 960), (905, 860),
    (960, 740), (985, 600), (975, 470), (935, 350), (860, 255), (740, 190),
    (650, 168),
]

EYE = (398, 522)          # centre of the closed eye
EYE_LID = [(368, 516), (382, 524), (398, 529), (414, 529), (428, 524)]
EAR = (700, 600)


def catmull(pts, n=12, closed=True):
    p = np.array(pts, float)
    if closed:
        p = np.vstack([p[-1], p, p[0], p[1]])
    else:
        p = np.vstack([p[0], p, p[-1]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    return np.array(out)


def seg_dist(X, Y, pts):
    """distance from grid to a polyline"""
    d = np.full(X.shape, 1e9, np.float32)
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy + 1e-9
        t = np.clip(((X - ax) * vx + (Y - ay) * vy) / L2, 0, 1)
        dx = X - (ax + t * vx)
        dy = Y - (ay + t * vy)
        d = np.minimum(d, np.sqrt(dx * dx + dy * dy))
    return d


def g(X, Y, cx, cy, sx, sy=None, ang=0.0):
    sy = sx if sy is None else sy
    c, s = np.cos(ang), np.sin(ang)
    u = (X - cx) * c + (Y - cy) * s
    v = -(X - cx) * s + (Y - cy) * c
    return np.exp(-0.5 * ((u / sx) ** 2 + (v / sy) ** 2))


def build():
    outline = catmull(FRONT + BACK, n=10)
    img = Image.new('L', (W, H), 0)
    ImageDraw.Draw(img).polygon([tuple(p) for p in outline], fill=255)
    mask = np.asarray(img, np.float32) / 255.0
    inside = mask > 0.5
    d = ndi.distance_transform_edt(inside).astype(np.float32)

    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    R = 150.0
    q = np.clip(d / R, 0, 1)
    h = R * np.sqrt(1 - (1 - q) ** 2)
    # features (units ~ px of height)
    h += 16 * g(X, Y, 388, 458, 40, 15, 0.1)             # brow ridge
    h -= 18 * g(X, Y, 402, 512, 26, 20)                  # eye socket
    h += 16 * g(X, Y, 400, 514, 24, 12, 0.1)             # closed lid bulge
    h -= 9 * np.exp(-seg_dist(X, Y, [(372, 502), (395, 498), (420, 503), (435, 512)]) ** 2 / 12)  # lid crease
    h += 30 * g(X, Y, 470, 600, 55, 38, -0.3)            # cheekbone
    h += 16 * g(X, Y, 410, 690, 55, 55)                  # cheek
    h += 20 * g(X, Y, 334, 690, 18, 15)                  # nose wing
    h -= 14 * g(X, Y, 314, 702, 9, 6)                    # nostril
    h += 24 * g(X, Y, 312, 620, 26, 60, 0.6)             # nose ridge
    h += 16 * g(X, Y, 322, 752, 18, 13)                  # upper lip
    h += 18 * g(X, Y, 324, 802, 18, 13)                  # lower lip
    h -= 12 * np.exp(-seg_dist(X, Y, [(306, 776), (330, 780), (350, 786)]) ** 2 / 18)  # mouth line
    h -= 14 * np.exp(-seg_dist(X, Y, [(345, 706), (362, 745), (366, 790)]) ** 2 / 90)  # nasolabial
    h += 22 * g(X, Y, 352, 878, 30, 26)                  # chin
    h -= 14 * g(X, Y, 540, 450, 50, 60)                  # temple
    # jaw: shadow under the jaw line
    jaw = [(372, 924), (470, 905), (575, 860), (630, 790), (650, 720)]
    jd = seg_dist(X, Y, jaw)
    below = (Y > 900 - (X - 372) * 0.5).astype(np.float32)
    h -= 26 * np.exp(-jd ** 2 / 900) * ndi.gaussian_filter(below, 12)
    # neck muscle
    h += 20 * np.exp(-seg_dist(X, Y, [(670, 720), (600, 900), (540, 1100)]) ** 2 / 1400)
    # ear: shell + helix ridge + concha hollow
    ear_e = g(X, Y, EAR[0], EAR[1], 40, 70, -0.25)
    h += 28 * ear_e
    eu = (X - EAR[0]) * np.cos(-0.25) + (Y - EAR[1]) * np.sin(-0.25)
    ev = -(X - EAR[0]) * np.sin(-0.25) + (Y - EAR[1]) * np.cos(-0.25)
    er = np.sqrt((eu / 38) ** 2 + (ev / 66) ** 2)
    h += 16 * np.exp(-((er - 0.82) / 0.1) ** 2) * (er < 1.3)
    h -= 22 * g(X, Y, EAR[0] - 6, EAR[1] + 8, 15, 26, -0.25)
    h -= 12 * np.exp(-((er - 1.12) / 0.08) ** 2)          # groove behind ear

    h = ndi.gaussian_filter(h, 2.0) * mask
    gy, gx = np.gradient(ndi.gaussian_filter(h, 3.0))
    k = 1.6
    nx, ny, nz = -gx * k, -gy * k, np.ones_like(h)
    nl = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / nl, ny / nl, nz / nl

    L = np.array([-0.62, -0.55, 0.56]); L /= np.linalg.norm(L)
    key = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    # rim from the front-left (cool), strongest at grazing normals
    rim = np.clip(-nx, 0, 1) ** 2 * (1 - nz) ** 1.0
    # ambient occlusion-ish: cavities darker
    hb = ndi.gaussian_filter(h, 18)
    ao = np.clip(1 + (h - hb) / 25, 0.35, 1.15)

    # flow direction: contour tangent of a smoothed height (perpendicular to grad)
    sy_, sx_ = np.gradient(ndi.gaussian_filter(h, 10))
    ang = np.arctan2(sx_, -sy_)  # tangent

    edge = np.clip(1 - d / 22, 0, 1) * inside  # near silhouette
    return dict(mask=mask, d=d, h=h, nx=nx, ny=ny, nz=nz, key=key, rim=rim, ao=ao,
                flow=ang.astype(np.float32), edge=edge.astype(np.float32),
                outline=outline.astype(np.float32))


def load():
    p = os.path.join(HERE, 'work', 'face.npz')
    if os.path.exists(p) and os.path.getmtime(p) > os.path.getmtime(__file__):
        z = np.load(p)
        return {k: z[k] for k in z.files}
    f = build()
    np.savez_compressed(p, **f)
    return f


if __name__ == '__main__':
    f = load()
    shade = (0.15 + 0.85 * f['key']) * f['ao'] * f['mask'] + 0.6 * f['rim'] * f['mask']
    v = np.clip(shade, 0, 1)
    rgb = np.stack([v, v * 0.9, v * 1.1], -1)
    Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).save(os.path.join(HERE, 'work', 'face_shade.png'))
    print('ok')
