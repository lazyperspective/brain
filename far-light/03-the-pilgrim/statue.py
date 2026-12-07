"""Colossal kneeling cowled statue: SDF, camera and G-buffer bake."""
import numpy as np
from numba import njit, prange
from lib import noise3, fbm3

# ---------------------------------------------------------------- camera ---
W1, H1 = 1080, 1920
FOCAL = 2235.0                       # px at 1x
CAM = np.array([-20.0, 4.0, -172.0])
TARGET = np.array([-4.0, 34.0, 0.0])


def camera_basis():
    f = TARGET - CAM; f /= np.linalg.norm(f)
    r = np.cross(np.array([0.0, 1.0, 0.0]), f); r /= np.linalg.norm(r)
    u = np.cross(f, r)
    return f, r, u


FWD, RIGHT, UP = camera_basis()
YAW = np.radians(16.0)          # statue turned slightly toward the left
FLAME_OBJ = np.array([0.0, 43.2, -19.5])


def obj_to_world(p):
    c, s = np.cos(YAW), np.sin(YAW)
    x, y, z = p
    return np.array([c * x + s * z, y, -s * x + c * z])


def world_to_obj(p):
    c, s = np.cos(YAW), np.sin(YAW)
    x, y, z = p
    return np.array([c * x - s * z, y, s * x + c * z])


FLAME_W = obj_to_world(FLAME_OBJ)


def project(p, scale=1.0):
    """World point -> (sx, sy, depth) at given resolution scale."""
    d = np.asarray(p, float) - CAM
    z = d @ FWD
    x = d @ RIGHT
    y = d @ UP
    f = FOCAL * scale
    return W1 * scale / 2 + f * x / z, H1 * scale / 2 - f * y / z, z


def ray_dir(sx, sy, scale=1.0):
    f = FOCAL * scale
    x = (sx - W1 * scale / 2) / f
    y = -(sy - H1 * scale / 2) / f
    d = FWD[None] + x[..., None] * RIGHT[None] + y[..., None] * UP[None]
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def horizon_y(scale=1.0):
    # direction with zero vertical component straight ahead
    fh = FWD.copy(); fh[1] = 0; fh /= np.linalg.norm(fh)
    sx, sy, _ = project(CAM + fh * 1e6, scale)
    return sy


# ------------------------------------------------------------------ SDF ----
@njit(cache=True, fastmath=True, inline='always')
def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(cache=True, fastmath=True, inline='always')
def sd_ell(px, py, pz, rx, ry, rz):
    k0 = np.sqrt((px / rx) ** 2 + (py / ry) ** 2 + (pz / rz) ** 2)
    k1 = np.sqrt((px / (rx * rx)) ** 2 + (py / (ry * ry)) ** 2 + (pz / (rz * rz)) ** 2)
    return k0 * (k0 - 1.0) / (k1 + 1e-9)


@njit(cache=True, fastmath=True, inline='always')
def sd_rcone(px, py, pz, ax, ay, az, bx, by, bz, r1, r2):
    # capsule with linearly varying radius (approximate, good enough)
    dx = bx - ax; dy = by - ay; dz = bz - az
    qx = px - ax; qy = py - ay; qz = pz - az
    L2 = dx * dx + dy * dy + dz * dz
    t = (qx * dx + qy * dy + qz * dz) / L2
    t = min(1.0, max(0.0, t))
    ex = qx - dx * t; ey = qy - dy * t; ez = qz - dz * t
    return np.sqrt(ex * ex + ey * ey + ez * ez) - (r1 + (r2 - r1) * t)


@njit(cache=True, fastmath=True, inline='always')
def sd_box(px, py, pz, bx, by, bz):
    qx = abs(px) - bx; qy = abs(py) - by; qz = abs(pz) - bz
    ox = max(qx, 0.0); oy = max(qy, 0.0); oz = max(qz, 0.0)
    return np.sqrt(ox * ox + oy * oy + oz * oz) + min(max(qx, max(qy, qz)), 0.0)


@njit(cache=True, fastmath=True)
def sd_shrine(x, y, z):
    # local frame centred on shrine base
    lx = x; ly = y - 40.4; lz = z + 19.5
    d = sd_box(lx, ly, lz, 6.2, 0.9, 5.0) - 0.15
    d = min(d, sd_box(lx, ly - 1.25, lz, 5.4, 0.35, 4.3))
    # pillars
    ax = abs(lx) - 4.5; az = abs(lz) - 3.5
    dp = np.sqrt(ax * ax + az * az) - 0.55
    dp = max(dp, abs(ly - 3.6) - 2.6)
    d = min(d, dp)
    # roof: pyramid with flared eaves
    ry = ly - 6.4
    if ry > -1.5:
        ax2 = abs(lx); az2 = abs(lz)
        m = max(ax2, az2 * 1.15)
        # curved roof profile
        h = 5.6 * (1.0 - min(1.0, m / 7.6)) ** 1.6
        droof = (ry - h) * 0.55
        droof = max(droof, -ry - 0.5)
        droof = max(droof, m - 7.6)
        d = min(d, droof)
        # finial
        d = min(d, np.sqrt(lx * lx + lz * lz + (ry - 6.2) ** 2) - 0.7)
    return d


@njit(cache=True, fastmath=True)
def sd_body(x, y, z):
    ax = abs(x)
    # robe pooled on the river bed
    d = sd_ell(x, y + 4.0, z - 2.0, 40.0, 10.0, 34.0)
    # lap / folded thighs
    d = smin(d, sd_ell(x, y - 7.0, z + 4.0, 29.0, 13.0, 26.0), 6.0)
    # torso bell
    d = smin(d, sd_rcone(x, y, z, 0.0, 14.0, 6.0, 0.0, 60.0, 7.5, 22.0, 13.5), 8.0)
    # sloping shoulders
    d = smin(d, sd_ell(x, y - 61.0, z - 7.0, 25.0, 8.0, 12.5), 7.0)
    # cowl flowing into shoulders
    d = smin(d, sd_rcone(x, y, z, 0.0, 73.0, 6.5, 0.0, 60.0, 7.5, 12.0, 18.0), 5.0)
    hood = sd_ell(x, y - 77.0, z - 5.0, 11.5, 14.5, 12.5)
    # pointed cowl peak leaning forward over the hidden face
    hood = smin(hood, sd_rcone(x, y, z, 0.0, 82.0, 6.0, 0.0, 93.0, 4.0, 8.5, 1.5), 6.0)
    hood = smin(hood, sd_rcone(x, y, z, 0.0, 84.0, 2.0, 0.0, 78.0, -6.5, 7.5, 6.0), 3.0)
    d = smin(d, hood, 3.0)
    # arms (symmetric)
    arm = sd_rcone(ax, y, z, 19.5, 58.0, 6.5, 19.5, 36.0, -2.0, 7.2, 6.6)
    arm = smin(arm, sd_rcone(ax, y, z, 19.5, 36.0, -2.0, 7.5, 35.5, -17.0, 6.6, 5.2), 2.5)
    # drooping sleeve cloth
    arm = smin(arm, sd_rcone(ax, y, z, 18.5, 32.0, -4.0, 11.5, 27.5, -12.0, 7.0, 4.5), 3.0)
    d = smin(d, arm, 3.0)
    # cupped hands
    d = smin(d, sd_ell(x, y - 35.6, z + 18.8, 10.5, 4.2, 7.2), 2.5)
    # face opening of the cowl: deep cavity
    cav = sd_ell(x, y - 74.0, z + 7.0, 7.0, 10.0, 10.0)
    d = max(d, -cav)
    return d


@njit(cache=True, fastmath=True)
def displace(x, y, z):
    # broad erosion
    e = fbm3(x * 0.075, y * 0.075, z * 0.075, 4) * 2.4
    # vertical weathering streaks / drapes (stretched noise)
    s = noise3(x * 0.42, y * 0.03, z * 0.42) * 1.3 + noise3(x * 1.1, y * 0.08, z * 1.1) * 0.45
    # robe folds radiating from the hood
    ang = np.arctan2(x, -z)
    f = np.sin(ang * 11.0 + noise3(x * 0.05, y * 0.05, z * 0.05) * 4.0) * 0.8 * min(1.0, max(0.0, (60.0 - y) / 30.0))
    fine = noise3(x * 0.6, y * 0.6, z * 0.6) * 0.3
    return e + s + f + fine


MAXROOT = 64


@njit(cache=True, fastmath=True)
def sd_roots(x, y, z, rp, rr, rb, nroots):
    best = 1e9
    for i in range(nroots):
        # bounding-box rejection
        bx = max(rb[i, 0] - x, 0.0, x - rb[i, 3])
        by = max(rb[i, 1] - y, 0.0, y - rb[i, 4])
        bz = max(rb[i, 2] - z, 0.0, z - rb[i, 5])
        bd = np.sqrt(bx * bx + by * by + bz * bz)
        if bd > best:
            continue
        for k in range(rp.shape[1] - 1):
            if rr[i, k + 1] <= 0.0:
                break
            dd = sd_rcone(x, y, z, rp[i, k, 0], rp[i, k, 1], rp[i, k, 2],
                          rp[i, k + 1, 0], rp[i, k + 1, 1], rp[i, k + 1, 2], rr[i, k], rr[i, k + 1])
            if dd < best:
                best = dd
    return best


@njit(cache=True, fastmath=True)
def sdf(x, y, z, rp, rr, rb, nroots):
    """returns distance and material (0 stone, 1 root, 2 shrine)."""
    d = sd_body(x, y, z)
    if d < 4.0:
        d += displace(x, y, z) * 0.9
    mat = 0
    if nroots > 0:
        dr = sd_roots(x, y, z, rp, rr, rb, nroots)
        if dr < 3.0:
            dr += noise3(x * 0.8, y * 0.25, z * 0.8) * 0.25
        if dr < d:
            mat = 1
        d = smin(d, dr, 0.9)
    ds = sd_shrine(x, y, z)
    if ds < d:
        d = ds; mat = 2
    return d, mat


@njit(cache=True, fastmath=True)
def sdf_body_only(x, y, z):
    d = sd_body(x, y, z)
    if d < 4.0:
        d += displace(x, y, z) * 0.9
    return d


# ---------------------------------------------------------------- march ----
BOX_LO = np.array([-46.0, -2.0, -42.0])
BOX_HI = np.array([46.0, 100.0, 42.0])


@njit(cache=True, fastmath=True)
def march(ox, oy, oz, dx, dy, dz, tmax, rp, rr, rb, nroots):
    # slab test against object box
    t0 = 0.0; t1 = tmax
    lo = (-46.0, -2.0, -42.0); hi = (46.0, 100.0, 42.0)
    o = (ox, oy, oz); dd = (dx, dy, dz)
    for a in range(3):
        if abs(dd[a]) < 1e-9:
            if o[a] < lo[a] or o[a] > hi[a]:
                return -1.0, 0
        else:
            ta = (lo[a] - o[a]) / dd[a]; tb = (hi[a] - o[a]) / dd[a]
            if ta > tb:
                ta, tb = tb, ta
            t0 = max(t0, ta); t1 = min(t1, tb)
    if t0 >= t1:
        return -1.0, 0
    t = t0
    for i in range(400):
        px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
        d, m = sdf(px, py, pz, rp, rr, rb, nroots)
        if d < 0.004 * t * 0.25 + 0.01:
            return t, m
        t += d * 0.55
        if t > t1:
            break
    return -1.0, 0


@njit(cache=True, fastmath=True)
def normal(px, py, pz, rp, rr, rb, nroots):
    e = 0.06
    a, _ = sdf(px + e, py, pz, rp, rr, rb, nroots)
    b, _ = sdf(px - e, py, pz, rp, rr, rb, nroots)
    c, _ = sdf(px, py + e, pz, rp, rr, rb, nroots)
    d, _ = sdf(px, py - e, pz, rp, rr, rb, nroots)
    f, _ = sdf(px, py, pz + e, rp, rr, rb, nroots)
    g, _ = sdf(px, py, pz - e, rp, rr, rb, nroots)
    nx = a - b; ny = c - d; nz = f - g
    l = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


@njit(cache=True, fastmath=True)
def ambient_occ(px, py, pz, nx, ny, nz, rp, rr, rb, nroots):
    occ = 0.0; sca = 1.0
    for i in range(1, 6):
        h = 0.6 * i * i
        d, _ = sdf(px + nx * h, py + ny * h, pz + nz * h, rp, rr, rb, nroots)
        occ += (h - d) * sca
        sca *= 0.6
    return max(0.0, min(1.0, 1.0 - 0.09 * occ))


@njit(cache=True, fastmath=True)
def soft_shadow(px, py, pz, lx, ly, lz, rp, rr, rb, nroots):
    dx = lx - px; dy = ly - py; dz = lz - pz
    L = np.sqrt(dx * dx + dy * dy + dz * dz)
    dx /= L; dy /= L; dz /= L
    res = 1.0; t = 0.35
    for i in range(80):
        if t > L - 1.2:
            break
        d, m = sdf(px + dx * t, py + dy * t, pz + dz * t, rp, rr, rb, nroots)
        res = min(res, 6.0 * d / t)
        if res < 0.001:
            return 0.0
        t += max(d * 0.7, 0.08)
    return max(0.0, res)


@njit(cache=True, fastmath=True, parallel=True)
def bake_kernel(ys, xs, h, w, focal, cam, fwd, right, up, yaw, flame,
                rp, rr, rb, nroots, out_t, out_mat, out_p, out_n, out_ao, out_fl, out_rim):
    cy = np.cos(yaw); sy = np.sin(yaw)
    n = ys.shape[0]
    for idx in prange(n):
        j = ys[idx]; i = xs[idx]
        ux = (i + 0.5 - w * 0.5) / focal
        uy = -(j + 0.5 - h * 0.5) / focal
        dwx = fwd[0] + ux * right[0] + uy * up[0]
        dwy = fwd[1] + ux * right[1] + uy * up[1]
        dwz = fwd[2] + ux * right[2] + uy * up[2]
        l = np.sqrt(dwx * dwx + dwy * dwy + dwz * dwz)
        dwx /= l; dwy /= l; dwz /= l
        # water plane limit
        tw = 1e9
        if dwy < 0:
            tw = -cam[1] / dwy
        # to object space (inverse yaw)
        ox = cy * cam[0] - sy * cam[2]; oy = cam[1]; oz = sy * cam[0] + cy * cam[2]
        dx = cy * dwx - sy * dwz; dy = dwy; dz = sy * dwx + cy * dwz
        t, m = march(ox, oy, oz, dx, dy, dz, min(tw, 600.0), rp, rr, rb, nroots)
        if t < 0:
            continue
        px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
        nx, ny, nz = normal(px, py, pz, rp, rr, rb, nroots)
        out_t[j, i] = t
        out_mat[j, i] = m + 1
        out_p[j, i, 0] = px; out_p[j, i, 1] = py; out_p[j, i, 2] = pz
        # normal to world
        out_n[j, i, 0] = cy * nx + sy * nz
        out_n[j, i, 1] = ny
        out_n[j, i, 2] = -sy * nx + cy * nz
        ao = ambient_occ(px, py, pz, nx, ny, nz, rp, rr, rb, nroots)
        out_ao[j, i] = ao
        # flame light (object space)
        lx = flame[0] - px; ly = flame[1] - py; lz = flame[2] - pz
        L = np.sqrt(lx * lx + ly * ly + lz * lz)
        ndl = (nx * lx + ny * ly + nz * lz) / L
        if ndl > 0:
            sh = soft_shadow(px + nx * 0.05, py + ny * 0.05, pz + nz * 0.05,
                             flame[0], flame[1], flame[2], rp, rr, rb, nroots)
            att = 1.0 / (1.0 + (L / 20.0) ** 2)
            out_fl[j, i] = ndl * att * sh
        # cool rim from the sky behind (upper back-left)
        bx, by, bz = -0.45, 0.55, 0.70
        bl = np.sqrt(bx * bx + by * by + bz * bz)
        rim = max(0.0, (nx * bx + ny * by + nz * bz) / bl)
        fres = 1.0 - abs(nx * dx + ny * dy + nz * dz)
        out_rim[j, i] = rim * fres ** 2 + 0.25 * max(0.0, ny)


# ---------------------------------------------------------------- roots ----
def grow_roots(seed=7):
    rng = np.random.RandomState(seed)
    roots = []

    def sd(p):
        return sdf_body_only(p[0], p[1], p[2])

    def grad(p):
        e = 0.2
        g = np.array([sd(p + [e, 0, 0]) - sd(p - [e, 0, 0]),
                      sd(p + [0, e, 0]) - sd(p - [0, e, 0]),
                      sd(p + [0, 0, e]) - sd(p - [0, 0, e])])
        return g / (np.linalg.norm(g) + 1e-9)

    starts = []
    # from the hood crown and shoulders, mostly on the visible front/side
    for k in range(26):
        ang = rng.uniform(-2.4, 2.4)            # around the figure, 0 = front
        if abs(ang) < 0.55:
            ang = np.sign(ang + 1e-3) * rng.uniform(0.55, 1.0)
        yy = rng.uniform(56, 88)
        r = 30.0
        starts.append(np.array([np.sin(ang) * r, yy, -np.cos(ang) * r]))
    for k in range(10):                        # a few from the lap / forearms
        ang = rng.uniform(-1.4, 1.4)
        yy = rng.uniform(24, 40)
        starts.append(np.array([np.sin(ang) * 30, yy, -np.cos(ang) * 30]))
    for s in starts:
        # snap start to surface
        p = s.copy()
        for _ in range(40):
            p = p - grad(p) * sd(p)
        pts = [p.copy()]
        r0 = rng.uniform(0.22, 0.4)
        wander = rng.uniform(-1, 1)
        seg = 2.2
        for k in range(MAXROOT - 1):
            g = grad(p)
            # downhill direction along surface
            down = np.array([0, -1.0, 0]) - g * (-g[1])
            down /= np.linalg.norm(down) + 1e-9
            side = np.cross(g, down)
            wander += rng.normal(0, 0.35)
            wander = np.clip(wander, -1.2, 1.2)
            step = down + side * wander * 0.55
            step /= np.linalg.norm(step)
            p = p + step * seg
            # stay hugging the surface
            dist = sd(p)
            p = p - grad(p) * (dist - 0.35)
            if p[1] < 2.0:
                # spread out into the water
                outward = np.array([p[0], 0, p[2] - 2.0]); outward /= np.linalg.norm(outward) + 1e-9
                for q in range(4):
                    p = p + outward * 2.5 + np.array([0, -0.9, 0])
                    pts.append(p.copy())
                break
            pts.append(p.copy())
        pts = np.array(pts)
        n = len(pts)
        if n < 4:
            continue
        rad = r0 + (np.linspace(0, 1, n) ** 1.3) * rng.uniform(0.3, 1.0)
        roots.append((pts, rad))
    nr = len(roots)
    M = max(len(r[0]) for r in roots)
    rp = np.zeros((nr, M, 3)); rr = np.zeros((nr, M)); rb = np.zeros((nr, 6))
    for i, (pts, rad) in enumerate(roots):
        rp[i, :len(pts)] = pts; rr[i, :len(pts)] = rad
        m = rad.max()
        rb[i, :3] = pts.min(0) - m; rb[i, 3:] = pts.max(0) + m
    return rp, rr, rb, nr


def bake(scale, rect=None, roots=True):
    w, h = int(W1 * scale), int(H1 * scale)
    if roots:
        rp, rr, rb, nr = grow_roots()
    else:
        rp = np.zeros((1, 2, 3)); rr = np.zeros((1, 2)); rb = np.zeros((1, 6)); nr = 0
    # candidate pixels: project the object box
    corners = []
    for cx in (BOX_LO[0], BOX_HI[0]):
        for cy_ in (BOX_LO[1], BOX_HI[1]):
            for cz in (BOX_LO[2], BOX_HI[2]):
                sx, sy, _ = project(obj_to_world([cx, cy_, cz]), scale)
                corners.append((sx, sy))
    corners = np.array(corners)
    x0 = int(max(0, corners[:, 0].min() - 2)); x1 = int(min(w, corners[:, 0].max() + 2))
    y0 = int(max(0, corners[:, 1].min() - 2)); y1 = int(min(h, corners[:, 1].max() + 2))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    ys = yy.ravel().astype(np.int64); xs = xx.ravel().astype(np.int64)
    out_t = np.full((h, w), np.inf, np.float32)
    out_mat = np.zeros((h, w), np.uint8)
    out_p = np.zeros((h, w, 3), np.float32)
    out_n = np.zeros((h, w, 3), np.float32)
    out_ao = np.zeros((h, w), np.float32)
    out_fl = np.zeros((h, w), np.float32)
    out_rim = np.zeros((h, w), np.float32)
    bake_kernel(ys, xs, h, w, FOCAL * scale, CAM, FWD, RIGHT, UP, YAW, FLAME_OBJ,
                rp, rr, rb, nr, out_t, out_mat, out_p, out_n, out_ao, out_fl, out_rim)
    return dict(t=out_t, mat=out_mat, p=out_p, n=out_n, ao=out_ao, fl=out_fl, rim=out_rim,
                roots=(rp, rr, rb, nr))


if __name__ == '__main__':
    import sys, time
    from PIL import Image
    sc = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
    t0 = time.time()
    g = bake(sc)
    print('bake', time.time() - t0, 'horizon', horizon_y(1.0), 'flame', project(FLAME_W))
    m = g['mat'] > 0
    shade = np.clip(g['fl'] * 2.0 + g['rim'] * 0.5, 0, 1) * g['ao']
    img = np.where(m, shade, 0.15)
    hz = horizon_y(sc)
    img[int(hz):, :][~m[int(hz):, :]] = 0.3
    Image.fromarray((img * 255).astype(np.uint8)).save('work/preview_statue.png')
