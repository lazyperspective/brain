"""SDF whale + bubbles, sphere-traced in numpy with an orthographic camera.

render_depth(t) -> float32 (H, W) depth map in [0, 1]: 0 = background plane,
1 = nearest to the viewer.
"""
import numpy as np
import cv2

W, H = 1080, 1350
DUR = 3.0

def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)

def rot(ax, ang):
    c, s = np.cos(ang), np.sin(ang)
    if ax == 'x':
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if ax == 'y':
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

def ellipsoid(px, py, pz, rx, ry, rz):
    k0 = np.sqrt((px / rx) ** 2 + (py / ry) ** 2 + (pz / rz) ** 2)
    k1 = np.sqrt((px / rx ** 2) ** 2 + (py / ry ** 2) ** 2 + (pz / rz ** 2) ** 2) + 1e-9
    return k0 * (k0 - 1.0) / k1

def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)

class Pose:
    pass

def pose_at(t):
    """Whale pose: swims rightwards along a gentle rising arc, turning toward the viewer."""
    u = t / DUR
    p = Pose()
    p.L = 640.0                                   # snout -> tail stock, px
    p.c = np.array([470 + 130 * u, -(700 - 90 * np.sin(np.pi * 0.5 * u) + 30 * u), 0.0])
    p.heading = np.radians(12 - 14 * u)           # in screen plane (+ = nose up)
    p.yaw = np.radians(-6 - 12 * ease(u))         # nose turning toward the viewer
    p.roll = np.radians(32 - 6 * u)               # back tilted toward the viewer
    p.omega = 2 * np.pi / 1.5                     # fluke beat: 2 beats in 3 s
    p.t = t
    p.D0 = 0.5 + 0.08 * ease(u)                   # depth of the body axis
    return p

BUBBLES = None

def bubbles_at(t):
    rng = np.random.default_rng(3)
    out = []
    specs = [  # x, y0 (px from bottom), r, depth, rise speed px/s
        (170, 260, 34, 0.24, 60), (900, 100, 28, 0.32, 75), (840, 1000, 40, 0.88, 50),
        (230, 1010, 26, 0.95, 85), (620, 1150, 30, 0.78, 55), (960, 560, 22, 0.97, 95),
        (110, 760, 26, 0.66, 70), (420, 120, 24, 0.86, 90),
    ]
    for (x, y0, r, d, v) in specs:
        y = y0 + v * t
        x2 = x + 10 * np.sin(2.1 * t + x * 0.01)
        out.append((x2, -(H - y), r, d))
    return out

def scene_sdf(P, pose, depth_scale):
    """P: (3, N) world points (x right, y up, z toward viewer; z in px)."""
    L = pose.L
    Rm = pose.Rm
    q = Rm.T @ (P - pose.c[:, None])
    fwd, up, lat = q[0], q[1], q[2]
    xs = L * 0.5 - fwd                            # 0 at snout, L at tail stock
    s = np.clip(xs / L, 0, 1)
    ph = pose.omega * pose.t
    # fluke beat: travelling wave, amplitude growing toward the tail
    amp = 0.085 * L
    yc = amp * s ** 2.4 * np.sin(ph - 2.6 * s) - 0.03 * L * np.sin(np.pi * s)
    # radius profile: blunt rounded head, long taper to a thin tail stock
    rmax = 0.115 * L
    sb = np.clip((s - 0.32) / 0.68, 0, 1)
    r = np.where(s < 0.32, rmax * np.sqrt(np.clip(s / 0.32, 0, 1)) * (1 - 0.12 * (1 - s / 0.32) ** 2),
                 rmax * (1 - sb ** 1.7) ** 0.9 + 0.02 * L * sb ** 3)
    r = np.maximum(r, 0.02 * L * (s > 0.5))
    dy = up - yc
    # belly fuller than back
    dy = np.where(dy < 0, dy * 0.88, dy * 1.02)
    dc = np.sqrt(dy * dy + (lat / 0.92) ** 2) - r
    dxo = np.maximum(np.maximum(-xs, xs - L), 0)
    body = np.sqrt(dxo ** 2 + np.maximum(dc, 0) ** 2) + np.minimum(np.maximum(dc, -dxo), 0)

    # flukes: two swept, flattened lobes following the tail angle
    s1 = 1.0
    slope = amp * (2.4 * s1 ** 1.4 * np.sin(ph - 2.6) - 2.6 * s1 ** 2.4 * np.cos(ph - 2.6)) / L
    tail_y = amp * np.sin(ph - 2.6)
    th = np.arctan(slope) * 1.4
    fx = xs - L
    fy = up - tail_y
    cth, sth = np.cos(th), np.sin(th)
    gx = fx * cth + fy * sth                       # along tail
    gy = -fx * sth + fy * cth                      # across (thickness)
    fl = None
    for sign in (-1, 1):
        sw = np.radians(28)
        lz = lat - sign * 0.13 * L
        lx = gx - 0.055 * L
        ax_ = lx * np.cos(sw) - sign * lz * np.sin(sw)
        az_ = sign * lx * np.sin(sw) + lz * np.cos(sw)
        e = ellipsoid(ax_, gy, az_, 0.05 * L, 0.012 * L, 0.14 * L)
        fl = e if fl is None else np.minimum(fl, e)
    d = smin(body, fl, 0.03 * L)

    # pectoral fins (long, humpback-like): root low on the flank, sweep back, down & out
    for sign in (-1, 1):
        e1 = np.array([0.62, -0.42, 0.66 * sign]); e1 /= np.linalg.norm(e1)
        upv = np.array([0.0, 1.0, 0.0])
        e3 = upv - e1 * (upv @ e1); e3 /= np.linalg.norm(e3)
        e2 = np.cross(e3, e1)
        cen = np.array([0.27 * L, -0.05 * L, 0.06 * L * sign]) + e1 * 0.15 * L
        vx, vy, vz = xs - cen[0], up - cen[1], lat - cen[2]
        a_ = vx * e1[0] + vy * e1[1] + vz * e1[2]
        b_ = vx * e2[0] + vy * e2[1] + vz * e2[2]
        c_ = vx * e3[0] + vy * e3[1] + vz * e3[2]
        e = ellipsoid(a_, b_, c_, 0.16 * L, 0.04 * L, 0.013 * L)
        d = smin(d, e, 0.03 * L)

    # small dorsal fin
    e = ellipsoid(xs - 0.70 * L, up - (yc + 0.055 * L), lat, 0.04 * L, 0.03 * L, 0.012 * L)
    d = smin(d, e, 0.025 * L)

    # bubbles: spheres placed directly in depth units
    for (bx_, by_, br, bd) in pose.bubbles:
        bz_ = bd / depth_scale
        db = np.sqrt((P[0] - bx_) ** 2 + (P[1] - by_) ** 2 + ((P[2] - bz_) / 1.0) ** 2) - br
        d = np.minimum(d, db)
    return d

def render_depth(t, ss=2, return_mask=False):
    pose = pose_at(t)
    pose.Rm = rot('z', pose.heading) @ rot('y', pose.yaw) @ rot('x', pose.roll)
    pose.bubbles = bubbles_at(t)
    # depth mapping: D = D0 + kz * z   (z in px). Body bulge ~ rmax*kz
    kz = 0.0029
    depth_scale = kz
    # shift the whale so its axis sits at depth D0
    pose.c[2] = pose.D0 / kz
    w, h = W // ss, H // ss
    xs = (np.arange(w) + 0.5) * ss
    ys = -((np.arange(h) + 0.5) * ss)
    X, Y = np.meshgrid(xs, ys)
    X = X.ravel(); Y = Y.ravel()
    ztop = 1.3 / kz
    zbot = 0.0
    z = np.full(X.shape, ztop)
    active = np.arange(X.size)
    hit = np.zeros(X.size, bool)
    for it in range(90):
        if active.size == 0:
            break
        P = np.stack([X[active], Y[active], z[active]])
        d = scene_sdf(P, pose, depth_scale)
        z[active] -= np.maximum(d * 0.7, 0.4)
        done_hit = d < 0.3
        done_miss = z[active] <= zbot
        hit[active[done_hit]] = True
        active = active[~(done_hit | done_miss)]
    z = np.where(hit, z, zbot)
    D = np.clip(z * kz, 0, 1).reshape(h, w).astype(np.float32)
    D = cv2.resize(D, (W, H), interpolation=cv2.INTER_CUBIC)
    D = cv2.GaussianBlur(D, (0, 0), 1.2)
    return np.clip(D, 0, 1)

if __name__ == '__main__':
    import sys, time
    from PIL import Image
    t0 = time.time()
    ts = [float(a) for a in sys.argv[2:]] or [1.5]
    ims = []
    for t in ts:
        D = render_depth(t)
        ims.append(D)
    print('time per frame', (time.time() - t0) / len(ts))
    row = np.concatenate(ims, 1)
    Image.fromarray((row * 255).astype(np.uint8)).save(sys.argv[1])
