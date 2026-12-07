"""Serpent hair: procedural centerlines (curvature/torsion integration with a
travelling wave), rasterised as sphere chains + analytic ellipsoid heads into
a z-buffered G-buffer that matches the bust's buffers."""
import math
import numpy as np
from numba import njit
import bust

TAU = 2 * math.pi

# Each snake: anchor angle on the scalp (deg from top, + toward her left / viewer
# right), depth offset, outward tilt toward the viewer, length, radius, base
# curvature control points (1/units at u=0,1/3,2/3,1), wave amp, wave count,
# temporal cycles per loop, phase, torsion, head roll (deg), gape.
def _make_specs():
    rng = np.random.default_rng(7)
    specs = []
    # front crown: angle, depth offset, tilt, length, radius, sign
    front = [(-6, 0.10, 0.45, 0.60, 0.050, 1), (24, 0.10, 0.50, 0.62, 0.050, -1),
             (-36, 0.12, 0.55, 0.66, 0.052, -1), (52, 0.12, 0.55, 0.70, 0.052, 1),
             (-66, 0.14, 0.60, 0.74, 0.054, 1), (80, 0.14, 0.60, 0.76, 0.054, -1),
             (-98, 0.12, 0.65, 0.80, 0.055, -1), (108, 0.12, 0.65, 0.80, 0.055, 1),
             (-128, 0.10, 0.75, 0.86, 0.054, 1), (134, 0.10, 0.75, 0.84, 0.054, -1),
             (-150, 0.02, 0.50, 0.95, 0.050, -1), (156, 0.02, 0.50, 0.95, 0.050, 1)]
    back = [(-20, -0.22, -0.15, 0.60, 0.040, -1), (12, -0.22, -0.15, 0.62, 0.040, 1),
            (40, -0.22, -0.15, 0.66, 0.042, -1), (-48, -0.22, -0.15, 0.66, 0.042, 1),
            (70, -0.18, -0.05, 0.70, 0.044, 1), (-80, -0.18, -0.05, 0.72, 0.044, -1),
            (98, -0.15, 0.0, 0.72, 0.044, -1), (-110, -0.15, 0.0, 0.72, 0.044, 1)]
    for lst, layer in ((back, 1), (front, 0)):
        for (ang, z, dz, L, r, sg) in lst:
            k1 = rng.uniform(7, 11)
            k2 = rng.uniform(9, 14)
            k3 = rng.uniform(6, 10)
            kc = (sg * k1, -sg * k2, sg * k3, -sg * rng.uniform(4, 9))
            specs.append(dict(a=ang, z=z, dz=dz, L=L, r=r, kc=kc,
                              A=rng.uniform(2.0, 2.8), nw=rng.uniform(1.1, 1.7), k=1,
                              ph=rng.uniform(0, TAU), tor=rng.uniform(-0.6, 0.6),
                              roll=sg * rng.uniform(0, 35),
                              gape=0.0,
                              layer=layer))
    # a few serpents strike with open jaws, seen in profile
    for i, gp in ((13, 0.9), (16, 0.8), (6, 0.7), (11, 0.8)):
        specs[i]['gape'] = gp
        specs[i]['roll'] = 80 * (1 if specs[i]['roll'] >= 0 else -1)
    return specs


SPECS = _make_specs()
NS = len(SPECS)
DS = 0.0045

HAIR_C = np.array([0.0, 0.10, -0.06])
HAIR_R = np.array([0.30, 0.36, 0.38])
FACE_C = np.array([0.0, -0.14, 0.26])
FACE_R = np.array([0.30, 0.40, 0.30])


def centerline(sp, t):
    """returns head-local points, frames and radius for snake spec sp at loop time t."""
    a = math.radians(sp['a'])
    dirxy = np.array([math.sin(a), math.cos(a), 0.0])
    anchor = HAIR_C + dirxy * HAIR_R * 0.92 + np.array([0, 0, sp['z']])
    T = dirxy + np.array([0, 0, sp['dz']])
    T /= np.linalg.norm(T)
    B = np.array([0.0, 0.0, 1.0])
    B = B - T * (B @ T)
    B /= np.linalg.norm(B)
    N = np.cross(B, T)
    L = sp['L']
    n = int(L / DS) + 1
    kc = np.array(sp['kc'])
    P = np.zeros((n, 3))
    Ts = np.zeros((n, 3))
    Ns = np.zeros((n, 3))
    Bs = np.zeros((n, 3))
    p = anchor.copy()
    for i in range(n):
        s = i * DS
        u = s / L
        P[i], Ts[i], Ns[i], Bs[i] = p, T, N, B
        kb = np.interp(u, [0, 1 / 3, 2 / 3, 1], kc)
        env = min(1.0, u * 3.0)
        kap = kb + sp['A'] * env * math.sin(TAU * (sp['nw'] * u - sp['k'] * t) + sp['ph'])
        tau = sp['tor'] + 0.8 * math.sin(TAU * (0.7 * u - sp['k'] * t) + sp['ph'] * 1.3)
        # integrate frame
        T2 = T + DS * kap * N
        N2 = N + DS * (-kap * T + tau * B)
        B2 = B + DS * (-tau * N)
        T = T2 / np.linalg.norm(T2)
        B2 = B2 - T * (B2 @ T)
        B = B2 / np.linalg.norm(B2)
        N = np.cross(B, T)
        p = p + T * DS
    # keep the face clear: push points out of the face ellipsoid (front only)
    for it in range(3):
        rel = (P - FACE_C) / FACE_R
        e = np.sqrt((rel ** 2).sum(1))
        m = (e < 1.0) & (P[:, 2] > 0.0)
        if m.any():
            P[m] = FACE_C + (P[m] - FACE_C) / e[m, None]
        # smoothing (fixed endpoints)
        P[1:-1] = 0.5 * P[1:-1] + 0.25 * (P[:-2] + P[2:])
    # re-derive tangents after pushing
    Tg = np.gradient(P, axis=0)
    Tg /= np.linalg.norm(Tg, axis=1)[:, None]
    Bs = Bs - Tg * (Bs * Tg).sum(1)[:, None]
    Bs /= np.linalg.norm(Bs, axis=1)[:, None]
    Ns = np.cross(Bs, Tg)
    u = np.arange(n) * DS / L
    r = 0.82 * sp['r'] * np.interp(u, [0, 0.1, 0.55, 0.88, 0.96, 1.0], [0.45, 0.70, 1.0, 0.78, 0.62, 0.62])
    return P, Tg, Ns, Bs, r


def snake_geometry(t, breath_warp=None):
    """all snakes in world space at loop time t (0..1)."""
    out = []
    R = bust.HEAD_R
    for i, sp in enumerate(SPECS):
        P, T, N, B, r = centerline(sp, t)
        Pw = P @ R.T + bust.HEAD_POS
        Tw, Nw, Bw = T @ R.T, N @ R.T, B @ R.T
        # head frame: forward = last tangent, up = B rolled
        f = Tw[-1]
        up = Bw[-1]
        side = np.cross(f, up)
        roll = math.radians(sp['roll']) + 0.25 * math.sin(TAU * t * sp['k'] + sp['ph'])
        up2 = up * math.cos(roll) + side * math.sin(roll)
        side2 = np.cross(f, up2)
        sc = sp['r'] / 0.032
        gape = sp['gape'] * (0.6 + 0.4 * math.sin(TAU * 2 * t + sp['ph'] * 2.1)) if sp['gape'] > 0 else 0.0
        out.append(dict(P=Pw, T=Tw, N=Nw, B=Bw, r=r, f=f, up=up2, side=side2, sc=sc, gape=gape, id=i))
    return out


# ---------------------------------------------------------------- raster
@njit(fastmath=True)
def splat_spheres(C, R, sval, sid, Nf, Bf, cam, cr, cu, cf, fpx, cx, cy, scale,
                  zb, nb, pb, ib, ub, thb):
    Hh, Ww = zb.shape
    for k in range(C.shape[0]):
        dx0 = C[k, 0] - cam[0]
        dy0 = C[k, 1] - cam[1]
        dz0 = C[k, 2] - cam[2]
        zc = dx0 * cf[0] + dy0 * cf[1] + dz0 * cf[2]
        sx = (cx + fpx * (dx0 * cr[0] + dy0 * cr[1] + dz0 * cr[2]) / zc) * scale
        sy = (cy - fpx * (dx0 * cu[0] + dy0 * cu[1] + dz0 * cu[2]) / zc) * scale
        rp = fpx * R[k] / zc * scale
        dist = math.sqrt(dx0 * dx0 + dy0 * dy0 + dz0 * dz0)
        x0 = max(int(sx - rp - 1), 0)
        x1 = min(int(sx + rp + 2), Ww)
        y0 = max(int(sy - rp - 1), 0)
        y1 = min(int(sy + rp + 2), Hh)
        for y in range(y0, y1):
            for x in range(x0, x1):
                ox = (x + 0.5 - sx) / rp
                oy = (y + 0.5 - sy) / rp
                q = 1.0 - ox * ox - oy * oy
                if q <= 0.0:
                    continue
                nz = math.sqrt(q)
                depth = dist - R[k] * nz
                if depth < zb[y, x]:
                    zb[y, x] = depth
                    wx = ox * cr[0] - oy * cu[0] - nz * cf[0]
                    wy = ox * cr[1] - oy * cu[1] - nz * cf[1]
                    wz = ox * cr[2] - oy * cu[2] - nz * cf[2]
                    nb[y, x, 0] = wx
                    nb[y, x, 1] = wy
                    nb[y, x, 2] = wz
                    pb[y, x, 0] = C[k, 0] + wx * R[k]
                    pb[y, x, 1] = C[k, 1] + wy * R[k]
                    pb[y, x, 2] = C[k, 2] + wz * R[k]
                    ib[y, x] = sid[k]
                    ub[y, x] = sval[k]
                    # angle around the body: 0 = dorsal (B), +-pi = ventral
                    a = wx * Bf[k, 0] + wy * Bf[k, 1] + wz * Bf[k, 2]
                    b = wx * Nf[k, 0] + wy * Nf[k, 1] + wz * Nf[k, 2]
                    thb[y, x] = math.atan2(b, a)


@njit(fastmath=True)
def splat_ellipsoids(C, M, Rad, kind, sid, cam, cr, cu, cf, fpx, cx, cy, scale,
                     zb, nb, pb, ib, ub, thb):
    """M[k] rows = axes (unit), Rad[k] = radii. kind written to ub as 2+kind."""
    Hh, Ww = zb.shape
    for k in range(C.shape[0]):
        dx0 = C[k, 0] - cam[0]
        dy0 = C[k, 1] - cam[1]
        dz0 = C[k, 2] - cam[2]
        zc = dx0 * cf[0] + dy0 * cf[1] + dz0 * cf[2]
        sx = (cx + fpx * (dx0 * cr[0] + dy0 * cr[1] + dz0 * cr[2]) / zc) * scale
        sy = (cy - fpx * (dx0 * cu[0] + dy0 * cu[1] + dz0 * cu[2]) / zc) * scale
        rmax = max(Rad[k, 0], max(Rad[k, 1], Rad[k, 2]))
        rp = fpx * rmax / zc * scale
        x0 = max(int(sx - rp - 1), 0)
        x1 = min(int(sx + rp + 2), Ww)
        y0 = max(int(sy - rp - 1), 0)
        y1 = min(int(sy + rp + 2), Hh)
        # ray origin in ellipsoid unit space
        ox = (cam[0] - C[k, 0])
        oy = (cam[1] - C[k, 1])
        oz = (cam[2] - C[k, 2])
        o0 = (ox * M[k, 0, 0] + oy * M[k, 0, 1] + oz * M[k, 0, 2]) / Rad[k, 0]
        o1 = (ox * M[k, 1, 0] + oy * M[k, 1, 1] + oz * M[k, 1, 2]) / Rad[k, 1]
        o2 = (ox * M[k, 2, 0] + oy * M[k, 2, 1] + oz * M[k, 2, 2]) / Rad[k, 2]
        for y in range(y0, y1):
            for x in range(x0, x1):
                px = (x + 0.5) / scale
                py = (y + 0.5) / scale
                rx = cf[0] + ((px - cx) * cr[0] - (py - cy) * cu[0]) / fpx
                ry = cf[1] + ((px - cx) * cr[1] - (py - cy) * cu[1]) / fpx
                rz = cf[2] + ((px - cx) * cr[2] - (py - cy) * cu[2]) / fpx
                l = math.sqrt(rx * rx + ry * ry + rz * rz)
                rx /= l
                ry /= l
                rz /= l
                d0 = (rx * M[k, 0, 0] + ry * M[k, 0, 1] + rz * M[k, 0, 2]) / Rad[k, 0]
                d1 = (rx * M[k, 1, 0] + ry * M[k, 1, 1] + rz * M[k, 1, 2]) / Rad[k, 1]
                d2 = (rx * M[k, 2, 0] + ry * M[k, 2, 1] + rz * M[k, 2, 2]) / Rad[k, 2]
                a = d0 * d0 + d1 * d1 + d2 * d2
                b = 2.0 * (o0 * d0 + o1 * d1 + o2 * d2)
                c = o0 * o0 + o1 * o1 + o2 * o2 - 1.0
                disc = b * b - 4 * a * c
                if disc <= 0.0:
                    continue
                t = (-b - math.sqrt(disc)) / (2 * a)
                if t <= 0.0 or t >= zb[y, x]:
                    continue
                zb[y, x] = t
                p0 = o0 + t * d0
                p1 = o1 + t * d1
                p2 = o2 + t * d2
                n0 = p0 / Rad[k, 0]
                n1 = p1 / Rad[k, 1]
                n2 = p2 / Rad[k, 2]
                wx = n0 * M[k, 0, 0] + n1 * M[k, 1, 0] + n2 * M[k, 2, 0]
                wy = n0 * M[k, 0, 1] + n1 * M[k, 1, 1] + n2 * M[k, 2, 1]
                wz = n0 * M[k, 0, 2] + n1 * M[k, 1, 2] + n2 * M[k, 2, 2]
                nl = math.sqrt(wx * wx + wy * wy + wz * wz)
                nb[y, x, 0] = wx / nl
                nb[y, x, 1] = wy / nl
                nb[y, x, 2] = wz / nl
                pb[y, x, 0] = cam[0] + rx * t
                pb[y, x, 1] = cam[1] + ry * t
                pb[y, x, 2] = cam[2] + rz * t
                ib[y, x] = sid[k]
                ub[y, x] = 2.0 + kind[k]
                thb[y, x] = 0.0


def head_parts(g):
    """ellipsoids for one snake head: skull, snout, lower jaw, 2 eyes."""
    f, up, side, sc = g['f'], g['up'], g['side'], g['sc']
    tip = g['P'][-1]
    gape = g['gape']
    parts = []
    # one tapered head: broad skull blended into a shorter snout
    c = tip + f * 0.034 * sc + up * 0.004 * sc
    parts.append((c, np.array([f, side, up]), np.array([0.050, 0.043, 0.025]) * sc, 0))
    ga = 0.5 * gape
    fu = f * math.cos(ga) + up * math.sin(ga)
    uu = up * math.cos(ga) - f * math.sin(ga)
    c = tip + f * 0.052 * sc + fu * 0.020 * sc + up * 0.003 * sc
    parts.append((c, np.array([fu, side, uu]), np.array([0.036, 0.030, 0.019]) * sc, 0))
    if gape > 0.05:
        gl = -0.85 * gape
        fl = f * math.cos(gl) + up * math.sin(gl)
        ul = up * math.cos(gl) - f * math.sin(gl)
        c = tip + f * 0.036 * sc + fl * 0.028 * sc - up * 0.010 * sc
        parts.append((c, np.array([fl, side, ul]), np.array([0.036, 0.024, 0.009]) * sc, 0))
    # eyes, half sunk into the skull
    for s in (-1, 1):
        c = tip + f * 0.050 * sc + side * s * 0.030 * sc + up * 0.011 * sc
        parts.append((c, np.array([f, side, up]), np.array([0.0085, 0.0075, 0.0075]) * sc, 1))
    return parts


def raster_snakes(geo, scale=1.0, warp=None):
    Hs, Ws = int(bust.H * scale), int(bust.W * scale)
    zb = np.full((Hs, Ws), 1e9)
    nb = np.zeros((Hs, Ws, 3))
    pb = np.zeros((Hs, Ws, 3))
    ib = np.full((Hs, Ws), -1.0)
    ub = np.zeros((Hs, Ws))
    thb = np.zeros((Hs, Ws))
    Cs, Rs, Ss, Is, Ns_, Bs_ = [], [], [], [], [], []
    EC, EM, ER, EK, EI = [], [], [], [], []
    for g in geo:
        n = len(g['P'])
        Cs.append(g['P'])
        Rs.append(g['r'])
        Ss.append(np.arange(n) * DS)
        Is.append(np.full(n, g['id'], float))
        Ns_.append(g['N'])
        Bs_.append(g['B'])
        for c, m, r, k in head_parts(g):
            EC.append(c); EM.append(m); ER.append(r); EK.append(k); EI.append(g['id'])
    C = np.concatenate(Cs)
    args = (bust.CAM, bust.CR, bust.CU, bust.CF, bust.FPX, bust.CX, bust.CY, scale)
    splat_spheres(C, np.concatenate(Rs), np.concatenate(Ss), np.concatenate(Is),
                  np.concatenate(Ns_), np.concatenate(Bs_), *args, zb, nb, pb, ib, ub, thb)
    splat_ellipsoids(np.array(EC), np.array(EM), np.array(ER), np.array(EK, float),
                     np.array(EI, float), *args, zb, nb, pb, ib, ub, thb)
    return dict(z=zb, n=nb, p=pb, id=ib, u=ub, th=thb)


def head_screen(geo):
    """screen positions (full res) of each snake head."""
    out = []
    for g in geo:
        c = g['P'][-1] + g['f'] * 0.04 * g['sc']
        x, y, z = bust.project(c)
        out.append((float(x), float(y)))
    return out
