"""Ray-marched SDF head of an old woman -> tone / position / normal maps.

Rendered once; the engraving line fields are derived from these maps.
Output: work/portrait.npz in final-resolution pixel space (1080x1920),
covering the box PX0..PX1, PY0..PY1.
"""
import numpy as np
from numba import njit
import math, os, sys, time

W, H = 1080, 1920
# head placement (final pixels)
HX, HY = 565.0, 790.0          # head origin on screen
SCALE = 395.0                  # px per SDF unit
PX0, PX1, PY0, PY1 = 180, 940, 280, 1300
YAW = math.radians(-24.0)      # negative: face turns to image-left
PITCH = math.radians(-6.0)
ROLL = math.radians(4.0)


@njit(cache=True, fastmath=True)
def sd_ell(px, py, pz, cx, cy, cz, rx, ry, rz):
    x = (px - cx); y = (py - cy); z = (pz - cz)
    k0 = math.sqrt((x / rx) ** 2 + (y / ry) ** 2 + (z / rz) ** 2)
    k1 = math.sqrt((x / (rx * rx)) ** 2 + (y / (ry * ry)) ** 2 + (z / (rz * rz)) ** 2)
    if k1 < 1e-9:
        return -min(rx, min(ry, rz))
    return k0 * (k0 - 1.0) / k1


@njit(cache=True, fastmath=True)
def ss(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


@njit(cache=True, fastmath=True)
def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@njit(cache=True, fastmath=True)
def smax(a, b, k):
    return -smin(-a, -b, k)


@njit(cache=True, fastmath=True)
def sd_capsule(px, py, pz, ax, ay, az, bx, by, bz, ra, rb):
    pax = px - ax; pay = py - ay; paz = pz - az
    bax = bx - ax; bay = by - ay; baz = bz - az
    h = (pax * bax + pay * bay + paz * baz) / (bax * bax + bay * bay + baz * baz)
    h = min(max(h, 0.0), 1.0)
    dx = pax - bax * h; dy = pay - bay * h; dz = paz - baz * h
    return math.sqrt(dx * dx + dy * dy + dz * dz) - (ra + (rb - ra) * h)


@njit(cache=True, fastmath=True)
def to_local(x, y, z, cyaw, syaw, cp, sp, cr, sr):
    # inverse of world = Rz(roll) Ry(yaw) Rx(pitch) local
    # undo roll
    x1 = cr * x + sr * y
    y1 = -sr * x + cr * y
    z1 = z
    # undo yaw
    x2 = cyaw * x1 - syaw * z1
    z2 = syaw * x1 + cyaw * z1
    y2 = y1
    # undo pitch
    y3 = cp * y2 + sp * z2
    z3 = -sp * y2 + cp * z2
    return x2, y3, z3


@njit(cache=True, fastmath=True)
def sdf_local(x, y, z, detail):
    ax = abs(x)  # bilateral symmetry for paired features
    d = sd_ell(x, y, z, 0.0, 0.30, -0.18, 0.72, 0.86, 0.86)
    d = smin(d, sd_ell(x, y, z, 0.0, -0.16, 0.10, 0.60, 0.70, 0.66), 0.25)
    d = smin(d, sd_ell(x, y, z, 0.0, -0.55, 0.12, 0.49, 0.31, 0.50), 0.22)
    # chin (small, soft)
    d = smin(d, sd_ell(x, y, z, 0.0, -0.77, 0.44, 0.15, 0.12, 0.12), 0.16)
    # cheekbones / full cheeks
    d = smin(d, sd_ell(ax, y, z, 0.37, -0.11, 0.40, 0.21, 0.17, 0.21), 0.13)
    d = smin(d, sd_ell(ax, y, z, 0.30, -0.33, 0.44, 0.17, 0.16, 0.17), 0.12)
    # sagging jowls
    d = smin(d, sd_ell(ax, y, z, 0.31, -0.57, 0.30, 0.17, 0.14, 0.17), 0.16)
    # brow ridge (soft)
    d = smin(d, sd_ell(ax, y, z, 0.26, 0.20, 0.55, 0.21, 0.06, 0.09), 0.10)
    # forehead roundness
    d = smin(d, sd_ell(x, y, z, 0.0, 0.42, 0.40, 0.45, 0.30, 0.30), 0.15)
    # temples hollow
    d = smax(d, -sd_ell(ax, y, z, 0.62, 0.18, 0.28, 0.10, 0.16, 0.14), 0.10)
    # muzzle
    d = smin(d, sd_ell(x, y, z, 0.0, -0.46, 0.50, 0.29, 0.19, 0.28), 0.12)
    # eye sockets
    d = smax(d, -sd_ell(ax, y, z, 0.27, 0.04, 0.64, 0.18, 0.115, 0.17), 0.07)
    # under-eye bags
    d = smin(d, sd_ell(ax, y, z, 0.28, -0.075, 0.555, 0.12, 0.036, 0.06), 0.05)
    # hooded upper lid fold
    d = smin(d, sd_ell(ax, y, z, 0.275, 0.108, 0.572, 0.15, 0.042, 0.07), 0.05)
    # nose: slimmer bridge + tip + alae
    d = smin(d, sd_capsule(x, y, z, 0.0, 0.13, 0.62, 0.0, -0.22, 0.83, 0.042, 0.06), 0.07)
    d = smin(d, sd_ell(x, y, z, 0.0, -0.245, 0.835, 0.068, 0.064, 0.07), 0.05)
    d = smin(d, sd_ell(ax, y, z, 0.072, -0.275, 0.74, 0.056, 0.048, 0.062), 0.04)
    d = smax(d, -sd_ell(ax, y, z, 0.042, -0.32, 0.78, 0.025, 0.014, 0.028), 0.02)
    # lips
    ys_ = y - 0.55 * x * x  # corners of the mouth lifted: a faint smile
    d = smin(d, sd_ell(x, ys_, z, 0.0, -0.455, 0.69, 0.175, 0.042, 0.08), 0.04)
    d = smin(d, sd_ell(x, ys_, z, 0.0, -0.535, 0.67, 0.150, 0.048, 0.085), 0.04)
    d = smax(d, -sd_ell(x, ys_, z, 0.0, -0.495, 0.75, 0.185, 0.007, 0.12), 0.012)
    # neck
    d = smin(d, sd_capsule(x, y, z, 0.0, -0.45, -0.08, 0.02, -2.2, -0.05, 0.37, 0.46), 0.22)

    if detail:
        disp = 0.0
        fz = ss(0.15, 0.45, z)   # front-facing mask
        # forehead lines
        m = ss(0.22, 0.30, y) * (1.0 - ss(0.52, 0.62, y)) * (1.0 - ss(0.25, 0.48, abs(x))) * fz
        ww = math.sin((y + 0.035 * math.sin(x * 6.0)) * 85.0)
        disp += 0.0045 * m * ww * ww * ww
        # crow's feet
        cx = ax - 0.45; cy = y - 0.03
        r = math.sqrt(cx * cx + cy * cy)
        a = math.atan2(cy, cx)
        disp += 0.003 * math.exp(-(r / 0.07) ** 2) * ss(0.02, 0.05, r) * math.sin(a * 9.0 + r * 25.0) * fz
        # nasolabial folds
        t = (y + 0.28) / (-0.24)
        gx = 0.155 + 0.11 * t - 0.03 * t * t
        dd = (ax - gx)
        tm = ss(-0.25, 0.1, t) * (1.0 - ss(0.95, 1.25, t)) * ss(0.35, 0.55, z)
        disp -= 0.018 * math.exp(-(dd / 0.026) ** 2) * tm
        disp += 0.010 * math.exp(-((dd + 0.05) / 0.04) ** 2) * tm
        # marionette lines
        t2 = (y + 0.52) / (-0.22)
        dd = ax - (0.18 + 0.03 * t2)
        disp -= 0.008 * math.exp(-(dd / 0.02) ** 2) * ss(0.0, 0.2, t2) * (1.0 - ss(0.7, 1.0, t2)) * fz
        # neck rings
        disp += 0.0015 * math.sin(y * 24.0 + 0.6 * math.sin(x * 3.0)) * (1.0 - ss(-1.05, -0.92, y))
        d -= disp
    return d


@njit(cache=True, fastmath=True)
def eye_parts(x, y, z):
    """returns (dist to eyeball/lid structure, material) material: 1 eyeball, 2 lid"""
    ax = abs(x)
    ex, ey, ez = 0.27, 0.035, 0.49
    deb = math.sqrt((ax - ex) ** 2 + (y - ey) ** 2 + (z - ez) ** 2) - 0.135
    # lids: shell around eyeball outside the opening
    dl = math.sqrt((ax - ex) ** 2 + (y - ey) ** 2 + (z - ez) ** 2) - 0.148
    u = (ax - ex) / 0.12
    yu = ey + 0.020 - 0.045 * u * u + 0.010 * u
    yl = ey - 0.042 + 0.022 * u * u
    dopen = max(y - yu, yl - y)
    lids = max(dl, -dopen * 0.6)
    return deb, lids


@njit(cache=True, fastmath=True)
def scene(x, y, z, cyaw, syaw, cp, sp, cr, sr, detail):
    lx, ly, lz = to_local(x, y, z, cyaw, syaw, cp, sp, cr, sr)
    d = sdf_local(lx, ly, lz, detail)
    deb, lids = eye_parts(lx, ly, lz)
    mat = 0
    if deb < d:
        d = deb
        mat = 1
    if lids < d:
        d = lids
        mat = 2
    return d, mat


@njit(cache=True, fastmath=True)
def render(px0, px1, py0, py1, hx, hy, scale, cyaw, syaw, cp, sp, cr, sr,
           lx, ly, lz, out):
    # out channels: 0 hit, 1 diffuse, 2 ao, 3 shadow, 4..6 local pos, 7..9 normal(world), 10 mat, 11 depth
    for j in range(py1 - py0):
        for i in range(px1 - px0):
            X = (px0 + i + 0.5 - hx) / scale
            Y = -(py0 + j + 0.5 - hy) / scale
            Z = 2.5
            t = 0.0
            hit = False
            mat = 0
            for it in range(160):
                d, mat = scene(X, Y, Z - t, cyaw, syaw, cp, sp, cr, sr, True)
                if d < 0.0004:
                    hit = True
                    break
                t += d * 0.8
                if t > 5.0:
                    break
            if not hit:
                continue
            pz = Z - t
            e = 0.0015
            nx = scene(X + e, Y, pz, cyaw, syaw, cp, sp, cr, sr, True)[0] - scene(X - e, Y, pz, cyaw, syaw, cp, sp, cr, sr, True)[0]
            ny = scene(X, Y + e, pz, cyaw, syaw, cp, sp, cr, sr, True)[0] - scene(X, Y - e, pz, cyaw, syaw, cp, sp, cr, sr, True)[0]
            nz = scene(X, Y, pz + e, cyaw, syaw, cp, sp, cr, sr, True)[0] - scene(X, Y, pz - e, cyaw, syaw, cp, sp, cr, sr, True)[0]
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
            nx /= nl; ny /= nl; nz /= nl
            dif = nx * lx + ny * ly + nz * lz
            # ao
            ao = 0.0
            w = 1.0
            for k in range(1, 6):
                h = 0.02 + 0.05 * k
                dd = scene(X + nx * h, Y + ny * h, pz + nz * h, cyaw, syaw, cp, sp, cr, sr, False)[0]
                ao += w * (h - dd)
                w *= 0.6
            ao = max(0.0, 1.0 - 2.2 * ao)
            # soft shadow
            sh = 1.0
            tt = 0.02
            for k in range(48):
                qx = X + nx * 0.003 + lx * tt
                qy = Y + ny * 0.003 + ly * tt
                qz = pz + nz * 0.003 + lz * tt
                dd = scene(qx, qy, qz, cyaw, syaw, cp, sp, cr, sr, False)[0]
                sh = min(sh, 10.0 * dd / tt)
                if sh < 0.0:
                    sh = 0.0
                    break
                tt += max(dd, 0.01)
                if tt > 2.0:
                    break
            loc = to_local(X, Y, pz, cyaw, syaw, cp, sp, cr, sr)
            out[j, i, 0] = 1.0
            out[j, i, 1] = dif
            out[j, i, 2] = ao
            out[j, i, 3] = sh
            out[j, i, 4] = loc[0]
            out[j, i, 5] = loc[1]
            out[j, i, 6] = loc[2]
            out[j, i, 7] = nx
            out[j, i, 8] = ny
            out[j, i, 9] = nz
            out[j, i, 10] = mat
            out[j, i, 11] = pz


def main():
    t0 = time.time()
    L = np.array([-0.62, 0.55, 0.56]); L /= np.linalg.norm(L)
    out = np.zeros((PY1 - PY0, PX1 - PX0, 12), np.float32)
    render(PX0, PX1, PY0, PY1, HX, HY, SCALE,
           math.cos(YAW), math.sin(YAW), math.cos(PITCH), math.sin(PITCH),
           math.cos(ROLL), math.sin(ROLL), L[0], L[1], L[2], out)
    os.makedirs('work', exist_ok=True)
    np.savez_compressed('work/portrait.npz', m=out, box=np.array([PX0, PX1, PY0, PY1]))
    print('portrait rendered in %.1fs' % (time.time() - t0))
    # quick preview of plain shading
    from PIL import Image
    hit = out[..., 0]
    shade = np.clip(0.25 + 0.75 * np.clip(out[..., 1], 0, 1) * (0.4 + 0.6 * out[..., 3]), 0, 1) * (0.5 + 0.5 * out[..., 2])
    img = np.where(hit > 0, shade, 0.9)
    Image.fromarray((img * 255).astype(np.uint8)).save('work/portrait_shade.png')


if __name__ == '__main__':
    main()
