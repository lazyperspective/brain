"""Medusa bust: signed-distance sculpture, ray-marched to G-buffers (numba).

World: y up, x to viewer's right, z toward the camera.  Units: head height ~1.
"""
import math
import numpy as np
import numba as nb
from numba import njit, prange

# ---------------------------------------------------------------- camera
W, H = 1080, 1350
CAM = np.array([0.0, -0.22, 7.2])
LOOK = np.array([0.0, -0.46, 0.0])
FPX = 3350.0           # focal length in px at full res
CX, CY = W / 2.0, H / 2.0


def cam_basis():
    f = LOOK - CAM
    f = f / np.linalg.norm(f)
    r = np.cross(f, np.array([0.0, 1.0, 0.0]))
    r = r / np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f


CR, CU, CF = cam_basis()


def project(P):
    """world (...,3) -> pixel x, y, depth (full res)."""
    d = P - CAM
    z = d @ CF
    x = CX + FPX * (d @ CR) / z
    y = CY - FPX * (d @ CU) / z
    return x, y, z


def rotx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def roty(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rotz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


# head pose: turned to her right (viewer left), pitched down, slight roll
HEAD_POS = np.array([0.0, -0.06, 0.0])
HEAD_R = roty(math.radians(-13)) @ rotx(math.radians(13)) @ rotz(math.radians(4))
HEAD_RT = HEAD_R.T.copy()          # world -> head-local
TORSO_R = roty(math.radians(10))
TORSO_RT = TORSO_R.T.copy()

LIGHT = np.array([-0.72, 0.58, 0.44])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def head_to_world(q):
    return q @ HEAD_R.T + HEAD_POS


# ---------------------------------------------------------------- primitives
@njit(inline='always', fastmath=True)
def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(inline='always', fastmath=True)
def smax(a, b, k):
    return -smin(-a, -b, k)


@njit(inline='always', fastmath=True)
def sabs(x, e):
    return math.sqrt(x * x + e * e)


@njit(inline='always', fastmath=True)
def ell(px, py, pz, rx, ry, rz):
    k0 = math.sqrt((px / rx) ** 2 + (py / ry) ** 2 + (pz / rz) ** 2)
    k1 = math.sqrt((px / (rx * rx)) ** 2 + (py / (ry * ry)) ** 2 + (pz / (rz * rz)) ** 2)
    if k1 < 1e-9:
        return -min(rx, min(ry, rz))
    return k0 * (k0 - 1.0) / k1


@njit(inline='always', fastmath=True)
def cap(px, py, pz, ax, ay, az, bx, by, bz, r):
    pax, pay, paz = px - ax, py - ay, pz - az
    bax, bay, baz = bx - ax, by - ay, bz - az
    h = (pax * bax + pay * bay + paz * baz) / (bax * bax + bay * bay + baz * baz)
    h = min(max(h, 0.0), 1.0)
    dx, dy, dz = pax - bax * h, pay - bay * h, paz - baz * h
    return math.sqrt(dx * dx + dy * dy + dz * dz) - r


@njit(inline='always', fastmath=True)
def capv(px, py, pz, ax, ay, az, bx, by, bz, r1, r2):
    """capsule with linearly varying radius (cheap round cone)."""
    pax, pay, paz = px - ax, py - ay, pz - az
    bax, bay, baz = bx - ax, by - ay, bz - az
    h = (pax * bax + pay * bay + paz * baz) / (bax * bax + bay * bay + baz * baz)
    h = min(max(h, 0.0), 1.0)
    dx, dy, dz = pax - bax * h, pay - bay * h, paz - baz * h
    return math.sqrt(dx * dx + dy * dy + dz * dz) - (r1 + (r2 - r1) * h)


@njit(inline='always', fastmath=True)
def sph(px, py, pz, cx, cy, cz, r):
    return math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2) - r


# ---------------------------------------------------------------- head (local)
@njit(fastmath=True)
def eye_sdf(qx, qy, qz, sx, eyep):
    """one eye (sx=+-1). returns (d, mat). mat 1 eyeball, 4 iris."""
    ex, ey, ez = sx * 0.100, 0.0, 0.254
    re = 0.060
    lx, ly, lz = qx - ex, qy - ey, qz - ez
    r = math.sqrt(lx * lx + ly * ly + lz * lz)
    ball = r - re
    # gaze
    gp = eyep[1]
    gy = eyep[2] + sx * 0.0
    gdx = math.sin(gy) * math.cos(gp)
    gdy = math.sin(gp)
    gdz = math.cos(gy) * math.cos(gp)
    px, py, pz = ex + gdx * re, ey + gdy * re, ez + gdz * re
    dp = math.sqrt((qx - px) ** 2 + (qy - py) ** 2 + (qz - pz) ** 2)
    # drilled pupil + engraved iris ring
    pup = math.sqrt((qx - (px + gdx * 0.013)) ** 2 + (qy - (py + gdy * 0.013)) ** 2
                    + (qz - (pz + gdz * 0.013)) ** 2) - 0.019
    ball = smax(ball, -pup, 0.006)
    ring = abs(dp - 0.030) - 0.0028
    ball = smax(ball, -ring, 0.003)
    mat = 1.0
    if dp < 0.036:
        mat = 4.0
    # lids
    lid_open = eyep[0]
    au = -0.10 + 0.55 * lid_open        # upper lid edge elevation (rad)
    al = -0.62 + 0.10 * lid_open        # lower lid edge elevation
    shell = abs(r - (re + 0.010)) - 0.012
    # elevation-based half spaces, slight almond via x
    ca, sa = math.cos(au), math.sin(au)
    up = ly * ca - lz * sa + 0.9 * (lx * sx) * (lx * sx) * 6.0 * 0.0
    up = up + 0.35 * (abs(lx) * abs(lx)) * 10.0  # edge rises toward corners
    upper = smax(shell, -up, 0.008)
    cl, sl = math.cos(al), math.sin(al)
    lo = -(ly * cl - lz * sl) + 0.25 * (abs(lx) * abs(lx)) * 10.0
    lower = smax(shell - 0.002, -lo, 0.008)
    # keep lids from wrapping behind the socket
    back = -(lz + 0.025)
    upper = smax(upper, back, 0.01)
    lower = smax(lower, back, 0.01)
    lids = min(upper, lower)
    if lids < ball:
        mat = 0.0
    d = smin(ball, lids, 0.005)
    return d, mat


@njit(fastmath=True)
def head_sdf(qx, qy, qz, eyep):
    ax = sabs(qx, 0.004)
    # cranium + face mass (soft oval, classical)
    d = ell(qx, qy - 0.10, qz + 0.06, 0.29, 0.35, 0.38)
    face = ell(qx, qy + 0.11, qz - 0.10, 0.25, 0.33, 0.27)
    d = smin(d, face, 0.10)
    # jaw sweeping to a small rounded chin
    jaw = capv(ax, qy, qz, 0.21, -0.15, -0.02, 0.07, -0.385, 0.205, 0.08, 0.06)
    d = smin(d, jaw, 0.09)
    chin = ell(qx, qy + 0.405, qz - 0.235, 0.085, 0.068, 0.072)
    d = smin(d, chin, 0.06)
    # full cheeks
    cheek = ell(ax - 0.16, qy + 0.075, qz - 0.235, 0.09, 0.055, 0.08)
    d = smin(d, cheek, 0.07)
    cheek2 = ell(ax - 0.125, qy + 0.18, qz - 0.255, 0.09, 0.09, 0.085)
    d = smin(d, cheek2, 0.08)
    # brow and forehead, continuous with the nose (Greek profile)
    brow = capv(ax, qy, qz, 0.0, 0.07, 0.335, 0.165, 0.065, 0.265, 0.045, 0.032)
    d = smin(d, brow, 0.06)
    fore = ell(qx, qy - 0.17, qz - 0.215, 0.21, 0.13, 0.12)
    d = smin(d, fore, 0.09)
    # eye sockets
    sock = ell(ax - 0.102, qy - 0.004, qz - 0.35, 0.072, 0.040, 0.05)
    d = smax(d, -sock, 0.045)
    # temple hollows
    temple = ell(ax - 0.262, qy - 0.04, qz - 0.13, 0.05, 0.08, 0.07)
    d = smax(d, -temple, 0.06)
    # nose: straight bridge from the brow, small rounded tip
    nose = capv(qx, qy, qz, 0.0, 0.02, 0.338, 0.0, -0.158, 0.425, 0.024, 0.032)
    d = smin(d, nose, 0.035)
    tip = sph(qx, qy, qz, 0.0, -0.162, 0.418, 0.033)
    d = smin(d, tip, 0.02)
    wing = ell(ax - 0.034, qy + 0.176, qz - 0.382, 0.026, 0.022, 0.028)
    d = smin(d, wing, 0.018)
    nostril = ell(ax - 0.021, qy + 0.196, qz - 0.398, 0.010, 0.006, 0.012)
    d = smax(d, -nostril, 0.007)
    # philtrum groove
    phil = ell(qx, qy + 0.222, qz - 0.414, 0.010, 0.024, 0.010)
    d = smax(d, -phil, 0.01)
    # mouth: muzzle, lips, line, corners
    muzzle = ell(qx, qy + 0.255, qz - 0.325, 0.115, 0.08, 0.09)
    d = smin(d, muzzle, 0.06)
    bow = 0.010 * math.exp(-(ax / 0.018) ** 2)
    ul = ell(qx, qy + 0.251 + bow, qz - 0.397, 0.062, 0.020, 0.030)
    d = smin(d, ul, 0.012)
    ll = ell(qx, qy + 0.289, qz - 0.390, 0.052, 0.025, 0.032)
    d = smin(d, ll, 0.014)
    mline = ell(qx, qy + 0.269 + 0.35 * ax * ax, qz - 0.42, 0.066, 0.0065, 0.05)
    d = smax(d, -mline, 0.004)
    corner = ell(ax - 0.068, qy + 0.272, qz - 0.365, 0.011, 0.015, 0.02)
    d = smax(d, -corner, 0.012)
    under = ell(qx, qy + 0.327, qz - 0.37, 0.045, 0.013, 0.028)   # mentolabial sulcus
    d = smax(d, -under, 0.02)
    # eyes
    mat = 0.0
    for s in range(2):
        sx = -1.0 if s == 0 else 1.0
        de, me = eye_sdf(qx, qy, qz, sx, eyep)
        if de < d:
            mat = me
        d = smin(d, de, 0.004)
    return d, mat


@njit(fastmath=True)
def hair_sdf(qx, qy, qz):
    ax = abs(qx)
    base = ell(qx, qy - 0.12, qz + 0.06, 0.34, 0.40, 0.42)
    side = ell(ax - 0.26, qy + 0.06, qz + 0.03, 0.12, 0.2, 0.2)
    base = smin(base, side, 0.1)
    bun = ell(qx, qy - 0.08, qz + 0.42, 0.2, 0.2, 0.16)
    base = smin(base, bun, 0.1)
    # locks fanning from the centre part down and back toward the temples
    fa = math.atan2(ax, 0.62 - qy + 0.3 * qz)
    rr = math.sqrt(ax * ax + (0.62 - qy) ** 2)
    u = fa * 17.0 + 1.4 * math.sin(rr * 26.0 - qz * 6.0)
    wave = math.sin(u)
    groove = 0.032 * (0.5 + 0.5 * wave) ** 2
    lock = 0.010 * math.sin(rr * 26.0 + fa * 3.0)
    d = base + groove - lock
    # center part
    part = ell(qx, qy - 0.5, qz - 0.05, 0.012, 0.06, 0.32)
    d = smax(d, -part, 0.02)
    # restrict to behind the hairline
    zz = qz + 1.1 * qx * qx
    hl = 0.27 * (qy - 0.165) - 0.34 * (zz - 0.33)
    d = smax(d, -hl * 3.0, 0.03)
    return d


# ---------------------------------------------------------------- body (world)
@njit(fastmath=True)
def body_sdf(px, py, pz, breath):
    # torso local coords
    c, s = math.cos(math.radians(10.0)), math.sin(math.radians(10.0))
    tx = c * px - s * pz
    tz = s * px + c * pz
    ty = py
    ax = sabs(tx, 0.02)
    b = breath
    # neck
    d = capv(tx, ty, tz, 0.0, -0.90, -0.06, 0.02, -0.30, -0.03, 0.195, 0.175)
    ty = ty - 0.07
    # sternocleidomastoid
    scm = capv(ax, ty, tz, 0.14, -0.30, -0.07, 0.035, -0.90, 0.12, 0.045, 0.04)
    d = smin(d, scm, 0.06)
    # trapezius slope
    trap = capv(ax, ty, tz, 0.06, -0.72, -0.12, 0.52, -1.00, -0.10, 0.12, 0.13)
    d = smin(d, trap, 0.14)
    # rib cage / torso
    torso = ell(tx, ty + 1.55 - 0.02 * b, tz + 0.05, 0.50 + 0.01 * b, 0.62, 0.30 + 0.012 * b)
    d = smin(d, torso, 0.18)
    # shoulders / deltoids
    sh = capv(ax, ty, tz, 0.15, -0.98, -0.06, 0.53, -1.08, -0.06, 0.15, 0.15)
    d = smin(d, sh, 0.12)
    delt = ell(ax - 0.585, ty + 1.2, tz + 0.04, 0.155, 0.24, 0.18)
    d = smin(d, delt, 0.1)
    arm = capv(ax, ty, tz, 0.61, -1.2, -0.04, 0.66, -1.95, -0.06, 0.15, 0.13)
    d = smin(d, arm, 0.06)
    # pectorals / breasts
    pec = ell(tx, ty + 1.16, tz - 0.13, 0.40, 0.16, 0.12)
    d = smin(d, pec, 0.2)
    br = ell(ax - 0.215, ty + 1.40 - 0.01 * b, tz - 0.205, 0.165, 0.15, 0.13)
    d = smin(d, br, 0.12)
    # clavicles
    clav = capv(ax, ty, tz, 0.05, -0.935, 0.14, 0.40, -0.94, 0.05, 0.018, 0.016)
    d = smin(d, clav, 0.06)
    # jugular notch
    return d


@njit(fastmath=True)
def drape_sdf(px, py, pz, body):
    """garment: shell over the body restricted to a region, with radiating folds."""
    c, s = math.cos(math.radians(10.0)), math.sin(math.radians(10.0))
    tx = c * px - s * pz
    tz = s * px + c * pz
    ty = py - 0.07
    # region: below a neckline dipping between the breasts and over her left shoulder
    # neckline: from her right underarm (-0.62,-1.35) rising across to her left shoulder (0.38,-0.92)
    nl = -1.32 + 0.42 * (tx + 0.62) / 1.0
    if tx > 0.38:
        nl = -0.92 + 0.15 * (tx - 0.38)
    region = (nl - ty)         # >0 below the neckline
    # clasp on her left shoulder
    kx, ky = 0.40, -0.96
    vx, vy = tx - kx, ty - ky
    rr = math.sqrt(vx * vx + vy * vy)
    ang = math.atan2(vy, vx)
    warp = 0.35 * math.sin(rr * 7.0) + 0.15 * math.sin(tx * 11.0)
    f1 = 0.5 + 0.5 * math.sin(ang * 15.0 + warp)
    amp = 0.012 + 0.05 * min(rr / 0.9, 1.0)
    folds = amp * f1 * f1
    # lower vertical folds
    vf = 0.5 + 0.5 * math.sin(tx * 26.0 + 1.4 * math.sin(ty * 5.0))
    lowmix = min(max((-ty - 1.45) / 0.35, 0.0), 1.0)
    folds = folds * (1.0 - lowmix) + lowmix * 0.045 * vf * vf
    g = body - 0.035 - folds
    # hem roll along the neckline
    hem = abs(region - 0.0) - 0.0
    g = smax(g, -region * 2.0, 0.03)
    # rolled edge
    roll = math.sqrt((region * 1.0) ** 2 + (body - 0.03) ** 2) - 0.03
    g = smin(g, roll, 0.02)
    # round brooch at the clasp
    bx, by, bz = tx - 0.405, ty + 0.955, tz - 0.165
    br = ell(bx, by, bz, 0.062, 0.062, 0.03)
    ring = abs(math.sqrt(bx * bx + by * by) - 0.04) - 0.006
    br = smax(br, -smax(ring, -(bz - 0.012), 0.004), 0.006)
    boss = ell(bx, by, bz - 0.02, 0.022, 0.022, 0.016)
    br = smin(br, boss, 0.01)
    g = smin(g, br, 0.012)
    return g


@njit(fastmath=True)
def scene_sdf(px, py, pz, eyep, breath, want_mat):
    # head local
    qx0, qy0, qz0 = px - HEAD_POS[0], py - HEAD_POS[1], pz - HEAD_POS[2]
    qx = HEAD_RT[0, 0] * qx0 + HEAD_RT[0, 1] * qy0 + HEAD_RT[0, 2] * qz0
    qy = HEAD_RT[1, 0] * qx0 + HEAD_RT[1, 1] * qy0 + HEAD_RT[1, 2] * qz0
    qz = HEAD_RT[2, 0] * qx0 + HEAD_RT[2, 1] * qy0 + HEAD_RT[2, 2] * qz0
    mat = 0.0
    # bounding for head
    hb = math.sqrt(qx * qx + (qy - 0.0) ** 2 + qz * qz) - 0.75
    if hb > 0.32:
        d = hb
    else:
        d, mat = head_sdf(qx, qy, qz, eyep)
        hd = hair_sdf(qx, qy, qz)
        if hd < d:
            mat = 2.0
        d = smin(d, hd, 0.02)
    bd = body_sdf(px, py, pz, breath)
    dd = drape_sdf(px, py, pz, bd)
    if dd < bd:
        bd2 = dd
        bm = 3.0
    else:
        bd2 = bd
        bm = 0.0
    if bd2 < d:
        if want_mat:
            if d - bd2 > 0.0:
                mat = bm
    d = smin(d, bd2, 0.05)
    # bust termination: curved cut below and behind
    cut = -(py + 1.92 - 0.22 * px * px)
    d = smax(d, cut, 0.03)
    back = pz + 0.42
    d = smax(d, -back, 0.03)
    # chipped stone at her right shoulder edge
    return d, mat


@njit(fastmath=True)
def sdf_d(px, py, pz, eyep, breath):
    d, m = scene_sdf(px, py, pz, eyep, breath, False)
    return d


@njit(fastmath=True)
def calc_normal(px, py, pz, eyep, breath):
    e = 0.0012
    a = sdf_d(px + e, py - e, pz - e, eyep, breath)
    b = sdf_d(px - e, py - e, pz + e, eyep, breath)
    c = sdf_d(px - e, py + e, pz - e, eyep, breath)
    d = sdf_d(px + e, py + e, pz + e, eyep, breath)
    nx = a - b - c + d
    ny = -a - b + c + d
    nz = -a + b - c + d
    l = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


@njit(parallel=True, fastmath=True)
def render(x0, y0, x1, y1, scale, cam, cr, cu, cf, fpx, cx, cy, light, eyep, breath,
           out_t, out_n, out_m, out_ao, out_sh, out_p):
    hh = y1 - y0
    ww = x1 - x0
    for j in prange(hh):
        for i in range(ww):
            sx = (x0 + i + 0.5) / scale
            sy = (y0 + j + 0.5) / scale
            dx = cf[0] + ((sx - cx) * cr[0] - (sy - cy) * cu[0]) / fpx
            dy = cf[1] + ((sx - cx) * cr[1] - (sy - cy) * cu[1]) / fpx
            dz = cf[2] + ((sx - cx) * cr[2] - (sy - cy) * cu[2]) / fpx
            l = math.sqrt(dx * dx + dy * dy + dz * dz)
            dx /= l
            dy /= l
            dz /= l
            t = 5.6
            hit = False
            for it in range(260):
                px = cam[0] + dx * t
                py = cam[1] + dy * t
                pz = cam[2] + dz * t
                d = sdf_d(px, py, pz, eyep, breath)
                if d < 0.0004 * t / 7.0:
                    hit = True
                    break
                t += d * 0.8
                if t > 8.6:
                    break
            out_t[j, i] = t if hit else 1e9
            if not hit:
                out_m[j, i] = -1
                continue
            px = cam[0] + dx * t
            py = cam[1] + dy * t
            pz = cam[2] + dz * t
            nx, ny, nz = calc_normal(px, py, pz, eyep, breath)
            dd, mm = scene_sdf(px, py, pz, eyep, breath, True)
            out_m[j, i] = mm
            out_n[j, i, 0] = nx
            out_n[j, i, 1] = ny
            out_n[j, i, 2] = nz
            out_p[j, i, 0] = px
            out_p[j, i, 1] = py
            out_p[j, i, 2] = pz
            # ambient occlusion
            occ = 0.0
            w = 1.0
            for k in range(1, 7):
                h = 0.008 * k * k
                dk = sdf_d(px + nx * h, py + ny * h, pz + nz * h, eyep, breath)
                occ += w * max(h - dk, 0.0)
                w *= 0.72
            out_ao[j, i] = max(0.0, 1.0 - 3.2 * occ)
            # soft shadow toward the key light (improved penumbra estimate)
            res = 1.0
            tt = 0.006
            ph = 1e9
            for k in range(110):
                qx = px + light[0] * tt + nx * 0.005
                qy = py + light[1] * tt + ny * 0.005
                qz = pz + light[2] * tt + nz * 0.005
                h = sdf_d(qx, qy, qz, eyep, breath)
                y2 = h * h / (2.0 * ph)
                dd2 = math.sqrt(max(h * h - y2 * y2, 0.0))
                res = min(res, 7.0 * dd2 / max(0.0, tt - y2) if tt - y2 > 1e-6 else res)
                ph = h
                if res < -0.2:
                    break
                tt += min(max(h * 0.7, 0.003), 0.05)
                if tt > 1.6:
                    break
            res = max(res, 0.0)
            res = res * res * (3.0 - 2.0 * res)
            out_sh[j, i] = res


def render_buffers(eyep, breath=0.0, scale=1.0, box=None):
    """render G-buffers at `scale` x the 1080x1350 frame.  box in scaled px."""
    if box is None:
        box = (0, 0, int(W * scale), int(H * scale))
    x0, y0, x1, y1 = box
    hh, ww = y1 - y0, x1 - x0
    t = np.zeros((hh, ww))
    n = np.zeros((hh, ww, 3))
    m = np.full((hh, ww), -1.0)
    ao = np.ones((hh, ww))
    sh = np.ones((hh, ww))
    p = np.zeros((hh, ww, 3))
    render(x0, y0, x1, y1, scale, CAM, CR, CU, CF, FPX, CX, CY, LIGHT,
           np.asarray(eyep, dtype=np.float64), float(breath), t, n, m, ao, sh, p)
    return dict(t=t, n=n, m=m, ao=ao, sh=sh, p=p)


def shade_preview(g):
    n = g['n']
    m = g['m']
    hit = m >= 0
    ndl = np.clip((n @ LIGHT), 0, 1)
    rim = np.clip(n @ np.array([0.7, 0.2, -0.3]), 0, 1)
    L = 0.08 + 0.85 * ndl * g['sh'] + 0.25 * rim
    L = L * (0.35 + 0.65 * g['ao'])
    L[~hit] = 0
    return np.clip(L, 0, 1)


EYES_DOWN = (0.0, math.radians(-30), math.radians(4))
EYES_UP = (1.0, math.radians(13), math.radians(11))

if __name__ == '__main__':
    import sys, time
    from PIL import Image
    sc = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
    ep = EYES_UP if (len(sys.argv) > 2 and sys.argv[2] == 'up') else EYES_DOWN
    t0 = time.time()
    g = render_buffers(ep, 0.0, sc)
    print('render', time.time() - t0)
    L = shade_preview(g)
    Image.fromarray((L ** (1 / 1.4) * 255).astype(np.uint8)).save(
        sys.argv[3] if len(sys.argv) > 3 else 'work/preview.png')


def local_px(q, scale=1.0):
    """head-local point -> pixel coords at scale."""
    P = head_to_world(np.asarray(q, dtype=float))
    x, y, z = project(P)
    return x * scale, y * scale


# ---------------------------------------------------------------- light-space depth (for shadows on snakes)
LM_RES = 0.004
LM_X0, LM_X1, LM_Y0, LM_Y1 = -1.5, 1.5, -2.4, 1.6
LM_DIST = 4.0


def light_basis():
    lf = -LIGHT
    lr = np.cross(lf, np.array([0.0, 1.0, 0.0]))
    lr /= np.linalg.norm(lr)
    lu = np.cross(lr, lf)
    return lr, lu, lf


LR, LU, LF = light_basis()


@njit(parallel=True, fastmath=True)
def _render_lightmap(lr, lu, lf, x0, y0, res, dist, eyep, out):
    hh, ww = out.shape
    for j in prange(hh):
        for i in range(ww):
            u = x0 + (i + 0.5) * res
            v = y0 + (j + 0.5) * res
            ox = lr[0] * u + lu[0] * v - lf[0] * dist
            oy = lr[1] * u + lu[1] * v - lf[1] * dist
            oz = lr[2] * u + lu[2] * v - lf[2] * dist
            t = 0.0
            hit = False
            for it in range(300):
                d = sdf_d(ox + lf[0] * t, oy + lf[1] * t, oz + lf[2] * t, eyep, 0.0)
                if d < 0.0005:
                    hit = True
                    break
                t += d * 0.85
                if t > 2 * dist:
                    break
            out[j, i] = t if hit else 1e9


def render_lightmap(eyep):
    ww = int((LM_X1 - LM_X0) / LM_RES)
    hh = int((LM_Y1 - LM_Y0) / LM_RES)
    out = np.zeros((hh, ww))
    _render_lightmap(LR, LU, LF, LM_X0, LM_Y0, LM_RES, LM_DIST, np.asarray(eyep, float), out)
    return out


def to_light(P):
    """world points -> (i, j, depth) in light-map coords."""
    u = P @ LR
    v = P @ LU
    d = P @ LF + LM_DIST
    return (u - LM_X0) / LM_RES - 0.5, (v - LM_Y0) / LM_RES - 0.5, d
