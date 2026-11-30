"""Runner body as a smooth SDF built from the rig; numba ray-marcher -> G-buffer."""
import numpy as np
import numba as nb
import rig

# material rules
M_SKIN, M_SHORTS, M_TOP, M_THIGH, M_WAIST, M_CHEST, M_UPPER, M_SOLE, M_HAIR, M_SHIN, M_BAND = range(11)

NP = 26


def _prim(typ, mat, k, a, b, r1, r2, o=None, R=None, s=None):
    p = np.zeros(NP)
    p[0], p[1], p[2] = typ, mat, k
    p[3:6] = 0 if o is None else o
    p[6:15] = (np.eye(3) if R is None else R).ravel()
    p[15:18] = 1 if s is None else s
    p[18:21] = a
    p[21:24] = b
    p[24], p[25] = r1, r2
    return p


def cone(mat, k, a, b, r1, r2):
    return _prim(0, mat, k, a, b, r1, r2)


def ell(mat, k, c, Rw, radii):
    """Ellipsoid centred at c, local axes = columns of Rw (local->world)."""
    return _prim(1, mat, k, radii, np.zeros(3), 0, 0, o=c, R=Rw.T)


def lcone(mat, k, o, Rw, s, a, b, r1, r2):
    """Round cone in a local scaled frame."""
    return _prim(2, mat, k, a, b, r1, r2, o=o, R=Rw.T, s=s)


def foot_frame(ank, alpha, side, yaw=0.0):
    # local x forward along foot, z up; pitch alpha (heel up +) about local y
    c, s = np.cos(alpha), np.sin(alpha)
    Rpitch = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])  # heel up => toe down
    sgn = -1.0 if side == 'R' else 1.0
    Ryaw = rig.rotz(sgn * np.radians(-6.0) + yaw)   # slight toe-out
    return Ryaw @ Rpitch


def build(pose, hair_chain):
    groups = []
    P = pose
    Rp, Rt = P['Rp'], P['Rt']
    up_t = Rt[:, 2]
    # ---- torso group
    g = []
    pel = P['pelvis'] + Rp @ np.array([-0.01, 0, 0.03])
    g.append(ell(M_SHORTS, 0.0, pel, Rp, np.array([0.115, 0.155, 0.11])))
    for s in (-1, 1):
        g.append(ell(M_SHORTS, 0.05, P['pelvis'] + Rp @ np.array([-0.06, s * 0.065, -0.02]), Rp,
                     np.array([0.075, 0.085, 0.09])))
    waist = P['waist']
    g.append(cone(M_WAIST, 0.07, waist, waist + up_t * 0.22 + Rt[:, 0] * 0.005, 0.105, 0.115))
    chest_c = waist + Rt @ np.array([0.015, 0.0, 0.27])
    g.append(ell(M_CHEST, 0.06, chest_c, Rt, np.array([0.105, 0.155, 0.15])))
    # bust
    for s in (-1, 1):
        g.append(ell(M_CHEST, 0.03, waist + Rt @ np.array([0.07, s * 0.055, 0.26]), Rt,
                     np.array([0.055, 0.06, 0.05])))
    # shoulder yoke
    g.append(cone(M_CHEST, 0.06, P['shR'] + Rt @ np.array([0, 0.03, 0.01]),
                  P['shL'] + Rt @ np.array([0, -0.03, 0.01]), 0.055, 0.055))
    g.append(cone(M_SKIN, 0.05, P['chest_top'] + Rt @ np.array([-0.01, 0, -0.03]),
                  P['neck'] + Rt @ np.array([0.0, 0, 0.09]), 0.05, 0.045))
    for s, sd in ((-1, 'R'), (1, 'L')):
        g.append(ell(M_SKIN, 0.04, P['sh' + sd] + Rt @ np.array([0.0, 0.0, -0.005]), Rt,
                     np.array([0.068, 0.062, 0.066])))
    groups.append(g)
    # ---- head group
    g = []
    Rh = P['Rh']
    hc = P['head']
    g.append(cone(M_SKIN, 0.0, P['neck'] + Rt @ np.array([0.0, 0, 0.03]), hc + Rh @ np.array([-0.02, 0, -0.07]), 0.048, 0.045))
    g.append(ell(M_SKIN, 0.03, hc, Rh, np.array([0.098, 0.077, 0.112])))
    g.append(ell(M_SKIN, 0.03, hc + Rh @ np.array([0.045, 0, -0.06]), Rh, np.array([0.055, 0.055, 0.055])))
    g.append(ell(M_HAIR, 0.01, hc + Rh @ np.array([-0.014, 0, 0.016]), Rh, np.array([0.103, 0.083, 0.112])))
    g.append(ell(M_SKIN, 0.012, hc + Rh @ np.array([0.097, 0, -0.012]), Rh, np.array([0.022, 0.014, 0.03])))
    for s in (-1, 1):
        g.append(ell(M_SKIN, 0.006, hc + Rh @ np.array([-0.005, s * 0.078, -0.01]), Rh, np.array([0.022, 0.012, 0.03])))
        g.append(ell(M_SKIN, 0.01, hc + Rh @ np.array([0.07, s * 0.04, 0.025]), Rh, np.array([0.03, 0.03, 0.015])))
    # ponytail
    pts = hair_chain
    rads = np.linspace(0.032, 0.012, len(pts))
    rads[1] = 0.038
    for i in range(len(pts) - 1):
        g.append(cone(M_HAIR, 0.02, pts[i], pts[i + 1], rads[i], rads[i + 1]))
    groups.append(g)
    # ---- legs
    for side in 'RL':
        s = -1.0 if side == 'R' else 1.0
        g = []
        hip, knee, ank = P['hip' + side], P['knee' + side], P['ank' + side]
        g.append(ell(M_SHORTS, 0.0, P['pelvis'] + Rp @ np.array([-0.01, s * 0.07, 0.0]), Rp,
                     np.array([0.09, 0.08, 0.1])))
        g.append(cone(M_THIGH, 0.05, hip + np.array([0, 0, 0.02]), knee, 0.085, 0.052))
        # quad and hamstring bulges
        th = knee - hip
        thn = th / np.linalg.norm(th)
        fwd = np.cross(thn, Rp[:, 1] * s) * s
        fwd = fwd / np.linalg.norm(fwd)
        if fwd[0] < 0:
            fwd = -fwd
        g.append(cone(M_THIGH, 0.04, hip + th * 0.25 + fwd * 0.02, hip + th * 0.85 + fwd * 0.015, 0.068, 0.045))
        sh = ank - knee
        shn = sh / np.linalg.norm(sh)
        back = np.cross(shn, Rp[:, 1]) * -1
        back = back / np.linalg.norm(back)
        if back[0] > 0:
            back = -back
        g.append(cone(M_SKIN, 0.03, knee + shn * 0.01, ank - shn * 0.02, 0.047, 0.032))
        g.append(cone(M_SKIN, 0.04, knee + sh * 0.18 + back * 0.025, knee + sh * 0.55 + back * 0.012, 0.05, 0.034))
        g.append(cone(M_BAND, 0.015, ank - shn * 0.06, ank + shn * 0.01, 0.034, 0.036))
        # shoe in foot frame
        F = foot_frame(ank, P['alpha' + side], side)
        g.append(lcone(M_SOLE, 0.01, ank, F, np.array([1.0, 0.62, 1.6]),
                       np.array([-0.06, 0, -0.08 * 1.6]), np.array([0.17, 0, -0.088 * 1.6]), 0.03, 0.02))
        g.append(lcone(M_UPPER, 0.02, ank, F, np.array([1.0, 0.9, 1.15]),
                       np.array([-0.05, 0, -0.045 * 1.15]), np.array([0.16, 0, -0.07 * 1.15]), 0.04, 0.022))
        g.append(lcone(M_UPPER, 0.03, ank, F, np.array([1.0, 0.95, 1.0]),
                       np.array([-0.03, 0, -0.012]), np.array([0.07, 0, -0.035]), 0.04, 0.03))
        groups.append(g)
    # ---- arms
    for side in 'RL':
        g = []
        sh, el, wr, ha = P['sh' + side], P['elb' + side], P['wr' + side], P['hand' + side]
        g.append(cone(M_SKIN, 0.0, sh, el, 0.052, 0.038))
        g.append(cone(M_SKIN, 0.04, sh + (el - sh) * 0.12, sh + (el - sh) * 0.55, 0.058, 0.044))
        g.append(cone(M_SKIN, 0.03, el, wr, 0.036, 0.025))
        g.append(cone(M_SKIN, 0.03, el + (wr - el) * 0.1, el + (wr - el) * 0.45, 0.04, 0.032))
        fd = P['fdir' + side]
        g.append(cone(M_SKIN, 0.03, wr + fd * 0.02, ha + fd * 0.025, 0.03, 0.033))
        groups.append(g)
    prims = []
    ranges = []
    bounds = []
    for g in groups:
        i0 = len(prims)
        prims += g
        ranges.append((i0, len(prims)))
        pts = []
        for p in g:
            if p[0] == 0:
                pts += [(p[18:21], p[24]), (p[21:24], p[25])]
            elif p[0] == 1:
                pts.append((p[3:6], p[18:21].max()))
            else:
                Rw = p[6:15].reshape(3, 3).T
                sc = p[15:18]
                for q, r in ((p[18:21], p[24]), (p[21:24], p[25])):
                    pts.append((p[3:6] + Rw @ (q / sc), r / sc.min()))
        c = np.mean([q for q, r in pts], axis=0)
        rad = max(np.linalg.norm(q - c) + r for q, r in pts) + 0.06
        bounds.append(np.r_[c, rad])
    return np.array(prims), np.array(ranges, dtype=np.int64), np.array(bounds)


@nb.njit(cache=True, fastmath=True)
def _rcone(px, py, pz, ax, ay, az, bx, by, bz, r1, r2):
    # iq round cone
    bax, bay, baz = bx - ax, by - ay, bz - az
    l2 = bax * bax + bay * bay + baz * baz
    rr = r1 - r2
    a2 = l2 - rr * rr
    il2 = 1.0 / l2
    pax, pay, paz = px - ax, py - ay, pz - az
    y = pax * bax + pay * bay + paz * baz
    z = y - l2
    qx = pax * l2 - bax * y
    qy = pay * l2 - bay * y
    qz = paz * l2 - baz * y
    x2 = qx * qx + qy * qy + qz * qz
    y2 = y * y * l2
    z2 = z * z * l2
    k = np.sign(rr) * rr * rr * x2
    if np.sign(z) * a2 * z2 > k:
        return np.sqrt(x2 + z2) * il2 - r2
    if np.sign(y) * a2 * y2 < k:
        return np.sqrt(x2 + y2) * il2 - r1
    return (np.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1


@nb.njit(cache=True, fastmath=True)
def prim_sdf(pr, px, py, pz):
    typ = pr[0]
    if typ == 0:
        return _rcone(px, py, pz, pr[18], pr[19], pr[20], pr[21], pr[22], pr[23], pr[24], pr[25])
    dx, dy, dz = px - pr[3], py - pr[4], pz - pr[5]
    lx = pr[6] * dx + pr[7] * dy + pr[8] * dz
    ly = pr[9] * dx + pr[10] * dy + pr[11] * dz
    lz = pr[12] * dx + pr[13] * dy + pr[14] * dz
    if typ == 1:
        rx, ry, rz = pr[18], pr[19], pr[20]
        k0 = np.sqrt((lx / rx) ** 2 + (ly / ry) ** 2 + (lz / rz) ** 2)
        k1 = np.sqrt((lx / (rx * rx)) ** 2 + (ly / (ry * ry)) ** 2 + (lz / (rz * rz)) ** 2)
        if k1 < 1e-9:
            return -min(rx, min(ry, rz))
        return k0 * (k0 - 1.0) / k1
    sx, sy, sz = pr[15], pr[16], pr[17]
    return _rcone(lx * sx, ly * sy, lz * sz, pr[18], pr[19], pr[20], pr[21], pr[22], pr[23], pr[24], pr[25]) / max(sx, max(sy, sz))


@nb.njit(cache=True, fastmath=True)
def smin(a, b, k):
    if k <= 0.0:
        return min(a, b)
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


@nb.njit(cache=True, fastmath=True)
def scene_sdf(prims, ranges, bounds, px, py, pz):
    d = 1e9
    for g in range(ranges.shape[0]):
        bx, by, bz, br = bounds[g, 0], bounds[g, 1], bounds[g, 2], bounds[g, 3]
        bd = np.sqrt((px - bx) ** 2 + (py - by) ** 2 + (pz - bz) ** 2) - br
        if bd > d:
            continue
        if bd > 0.05:
            d = min(d, bd + 0.02)
            continue
        dg = 1e9
        for i in range(ranges[g, 0], ranges[g, 1]):
            di = prim_sdf(prims[i], px, py, pz)
            if dg > 1e8:
                dg = di
            else:
                dg = smin(dg, di, prims[i, 2])
        d = min(d, dg)
    return d


@nb.njit(cache=True, fastmath=True)
def nearest_prim(prims, ranges, bounds, px, py, pz):
    best = 1e9
    bi = 0
    for i in range(prims.shape[0]):
        di = prim_sdf(prims[i], px, py, pz) - prims[i, 2] * 0.1
        if di < best:
            best = di
            bi = i
    return bi


@nb.njit(parallel=True, cache=True, fastmath=True)
def march(prims, ranges, bounds, cam, x0, y0, x1, y1, W, H, sun,
          out_a, out_n, out_d, out_mat, out_p, out_ao, out_sh):
    """cam: [ox,oy,oz, fx,fy,fz, rx,ry,rz, ux,uy,uz, focal_px]"""
    ox, oy, oz = cam[0], cam[1], cam[2]
    # global bound
    gcx = 0.0
    gcy = 0.0
    gcz = 0.0
    G = bounds.shape[0]
    for g in range(G):
        gcx += bounds[g, 0] / G
        gcy += bounds[g, 1] / G
        gcz += bounds[g, 2] / G
    grad = 0.0
    for g in range(G):
        r = np.sqrt((bounds[g, 0] - gcx) ** 2 + (bounds[g, 1] - gcy) ** 2 + (bounds[g, 2] - gcz) ** 2) + bounds[g, 3]
        grad = max(grad, r)
    pixang = 1.0 / cam[12]
    for j in nb.prange(y0, y1):
        for i in range(x0, x1):
            sx = (i + 0.5 - W * 0.5)
            sy = -(j + 0.5 - H * 0.5)
            dx = cam[3] * cam[12] + cam[6] * sx + cam[9] * sy
            dy = cam[4] * cam[12] + cam[7] * sx + cam[10] * sy
            dz = cam[5] * cam[12] + cam[8] * sx + cam[11] * sy
            il = 1.0 / np.sqrt(dx * dx + dy * dy + dz * dz)
            dx *= il
            dy *= il
            dz *= il
            # bounding sphere
            lx, ly, lz = gcx - ox, gcy - oy, gcz - oz
            tca = lx * dx + ly * dy + lz * dz
            d2 = lx * lx + ly * ly + lz * lz - tca * tca
            if d2 > grad * grad:
                continue
            thc = np.sqrt(grad * grad - d2)
            t = max(tca - thc, 0.01)
            tmax = tca + thc
            hit = False
            mind = 1e9
            mint = t
            for it in range(160):
                px, py, pz = ox + dx * t, oy + dy * t, oz + dz * t
                d = scene_sdf(prims, ranges, bounds, px, py, pz)
                rr = d / (t * pixang)
                if rr < mind:
                    mind = rr
                    mint = t
                if d < 0.0004 * t:
                    hit = True
                    break
                t += d * 0.85
                if t > tmax:
                    break
            if hit:
                a = 1.0
            else:
                a = 1.0 - mind / 1.0
                if a <= 0.0:
                    continue
                t = mint
            px, py, pz = ox + dx * t, oy + dy * t, oz + dz * t
            e = 0.0007
            n0 = scene_sdf(prims, ranges, bounds, px + e, py - e, pz - e)
            n1 = scene_sdf(prims, ranges, bounds, px - e, py - e, pz + e)
            n2 = scene_sdf(prims, ranges, bounds, px - e, py + e, pz - e)
            n3 = scene_sdf(prims, ranges, bounds, px + e, py + e, pz + e)
            nx = n0 - n1 - n2 + n3
            ny = -n0 - n1 + n2 + n3
            nz = -n0 + n1 - n2 + n3
            nl = 1.0 / max(np.sqrt(nx * nx + ny * ny + nz * nz), 1e-12)
            nx *= nl
            ny *= nl
            nz *= nl
            if not hit:
                dd = scene_sdf(prims, ranges, bounds, px, py, pz)
                px -= nx * dd
                py -= ny * dd
                pz -= nz * dd
            out_a[j, i] = min(a, 1.0)
            out_n[j, i, 0] = nx
            out_n[j, i, 1] = ny
            out_n[j, i, 2] = nz
            out_d[j, i] = t
            out_p[j, i, 0] = px
            out_p[j, i, 1] = py
            out_p[j, i, 2] = pz
            out_mat[j, i] = nearest_prim(prims, ranges, bounds, px, py, pz)
            # AO
            occ = 0.0
            sca = 1.0
            for k in range(5):
                h = 0.012 + 0.03 * k
                dd = scene_sdf(prims, ranges, bounds, px + nx * h, py + ny * h, pz + nz * h)
                occ += (h - dd) * sca
                sca *= 0.75
            out_ao[j, i] = max(0.0, min(1.0, 1.0 - 2.2 * occ))
            # soft shadow toward sun
            res = 1.0
            tt = 0.02
            for k in range(40):
                qx = px + nx * 0.004 + sun[0] * tt
                qy = py + ny * 0.004 + sun[1] * tt
                qz = pz + nz * 0.004 + sun[2] * tt
                h = scene_sdf(prims, ranges, bounds, qx, qy, qz)
                res = min(res, 10.0 * h / tt)
                if res < 0.001:
                    break
                tt += max(h, 0.01)
                if tt > 1.6:
                    break
            out_sh[j, i] = max(0.0, res)


@nb.njit(parallel=True, cache=True, fastmath=True)
def ground_shadow(prims, ranges, bounds, P, valid, sun, out):
    """Soft shadow of the runner on world points P (H,W,3)."""
    H, W = valid.shape
    for j in nb.prange(H):
        for i in range(W):
            if not valid[j, i]:
                continue
            px, py, pz = P[j, i, 0], P[j, i, 1], P[j, i, 2]
            res = 1.0
            tt = 0.03
            for k in range(48):
                qx = px + sun[0] * tt
                qy = py + sun[1] * tt
                qz = pz + sun[2] * tt
                if qz > 2.2:
                    break
                h = scene_sdf(prims, ranges, bounds, qx, qy, qz)
                res = min(res, 6.0 * h / tt)
                if res < 0.001:
                    break
                tt += max(h, 0.02)
            out[j, i] = max(0.0, res)


def hair_sim(t_end, dt=1.0 / 240):
    """Ponytail as a damped chain; physics in real units mapped to video time."""
    N = 7
    seg = 0.05
    g = 9.81 * rig.SLOWMO ** 2
    t = -2.0
    pose = rig.pose(t)
    base, dirb = _hair_base(pose)
    pts = np.array([base + dirb * seg * i for i in range(N)])
    prev = pts.copy()
    out = {}
    times = []
    while t <= t_end + 1e-9:
        pose = rig.pose(t)
        base, dirb = _hair_base(pose)
        vel = (pts - prev) * 0.985
        prev = pts.copy()
        pts = pts + vel
        pts[:, 2] -= g * dt * dt
        # stiffness toward rest direction near base
        for i in range(1, N):
            rest = base + dirb * seg * i + np.array([0, 0, -0.012 * i * i * 0.3])
            kk = 0.10 / i
            pts[i] += (rest - pts[i]) * kk
        pts[0] = base
        for _ in range(4):
            for i in range(1, N):
                d = pts[i] - pts[i - 1]
                L = np.linalg.norm(d)
                pts[i] = pts[i - 1] + d / L * seg
            # keep out of head/neck
            hc = pose['head']
            for i in range(1, N):
                d = pts[i] - hc
                L = np.linalg.norm(d)
                if L < 0.13:
                    pts[i] = hc + d / L * 0.13
        times.append(t)
        out[round(t * 240)] = pts.copy()
        t += dt
    return out


def _hair_base(pose):
    Rh = pose['Rh']
    base = pose['head'] + Rh @ np.array([-0.085, 0.0, 0.055])
    dirb = Rh @ np.array([-0.75, 0.0, -0.66])
    dirb /= np.linalg.norm(dirb)
    return base, dirb
