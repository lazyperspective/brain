"""Icarus rig: builds the SDF primitive list for time t (seconds, period 8).

World: x right, y up, z toward camera. Orthographic camera.
Screen mapping: X = CX + S*x, Y = CY - S*y.
"""
import numpy as np

TAU = 2 * np.pi
PERIOD = 8.0
W, H = 1080, 1350
S = 430.0           # px per world unit
CX, CY = 545.0, 835.0

# primitive types
RCONE, ELL, FEATHER, SHELL = 0, 1, 2, 3
# ops
UNION, SUB = 0, 1
# materials
M_BODY, M_CLOTH, M_FEATHER, M_WAX, M_HAIR, M_QUILL = 0, 1, 2, 3, 4, 5

NCOL = 26


def nrm(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def rot(axis, ang):
    a = nrm(axis)
    x, y, z = a
    c, s = np.cos(ang), np.sin(ang)
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def Rx(a): return rot((1, 0, 0), a)
def Ry(a): return rot((0, 1, 0), a)
def Rz(a): return rot((0, 0, 1), a)


def to_screen(p):
    p = np.asarray(p, float)
    return np.array([CX + S * p[..., 0], CY - S * p[..., 1]]).T


class Builder:
    def __init__(self):
        self.rows = []
        self.groups = []      # list of (start, end)
        self._gstart = None

    def begin(self):
        self._gstart = len(self.rows)

    def end(self):
        if len(self.rows) > self._gstart:
            self.groups.append((self._gstart, len(self.rows)))
        self._gstart = None

    def _row(self, typ, op, k, mat):
        r = np.zeros(NCOL)
        r[0], r[1], r[2], r[3] = typ, op, k, mat
        return r

    def rcone(self, a, b, ra, rb, k=0.02, mat=M_BODY, op=UNION):
        a = np.asarray(a, float); b = np.asarray(b, float)
        if np.linalg.norm(b - a) < abs(ra - rb) + 1e-4:
            b = a + (b - a + 1e-3) * 1.0
            b = a + nrm(b - a) * (abs(ra - rb) + 2e-3)
        r = self._row(RCONE, op, k, mat)
        r[4:7] = a; r[7:10] = b; r[10] = ra; r[11] = rb
        # bound
        r[22:25] = (a + b) / 2; r[25] = np.linalg.norm(b - a) / 2 + max(ra, rb)
        self.rows.append(r)

    def ell(self, c, radii, M=np.eye(3), k=0.02, mat=M_BODY, op=UNION, typ=ELL, extra=0.0):
        """M: rows are local axes expressed in world."""
        r = self._row(typ, op, k, mat)
        r[4:7] = c; r[7:10] = radii; r[10] = extra
        r[12:21] = np.asarray(M, float).reshape(9)
        r[22:25] = c; r[25] = max(radii) * 1.2 + 0.01
        self.rows.append(r)

    def array(self):
        P = np.array(self.rows)
        G = []
        for s, e in self.groups:
            sub = P[s:e]
            lo = (sub[:, 22:25] - sub[:, 25:26]).min(0)
            hi = (sub[:, 22:25] + sub[:, 25:26]).max(0)
            c = (lo + hi) / 2
            rad = np.linalg.norm(hi - lo) / 2 + sub[:, 2].max()
            G.append([s, e, c[0], c[1], c[2], rad])
        return P, np.array(G)


def axes_along(d, up_hint):
    """local frame rows: x along d, y ~ up_hint orthogonalized, z = x cross y"""
    x = nrm(d)
    y = np.asarray(up_hint, float) - x * np.dot(up_hint, x)
    y = nrm(y)
    z = np.cross(x, y)
    return np.array([x, y, z])


def wave(t, freq=1, phase=0.0):
    return np.sin(TAU * (freq * t / PERIOD) + phase)


def fib_sphere(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1)


def build(t):
    """Return (prims, groups, info) for time t (seconds)."""
    B = Builder()
    info = {}
    ph = TAU * t / PERIOD

    # ---------------- global pose: upright, arched, turned 3/4 ----------------
    tumble = 0.025 * np.sin(ph + 0.3)
    Rb = Rz(np.radians(-9) + tumble) @ Rx(np.radians(-6)) @ Ry(np.radians(24))
    origin = np.zeros(3)

    def W_(p):
        return origin + Rb @ np.asarray(p, float)

    def Wd(v):
        return Rb @ np.asarray(v, float)

    def Wm(M=np.eye(3)):
        return (Rb @ np.asarray(M).T).T

    # breathing / arch
    br = 0.006 * np.sin(2 * ph)

    # ---------------- torso ----------------
    B.begin()
    k = 0.045
    B.ell(W_((0, 0.355, -0.005)), (0.14 + br, 0.18, 0.09 + br), Wm(Rx(-0.12)), k=k)          # ribcage
    B.ell(W_((0, 0.18, 0.015)), (0.118, 0.15, 0.08), Wm(), k=k)                               # abdomen
    B.ell(W_((0, 0.005, -0.012)), (0.148, 0.11, 0.098), Wm(), k=k)                            # pelvis
    for sx in (-1, 1):
        B.ell(W_((sx * 0.078, 0.445, 0.05)), (0.09, 0.052, 0.02), Wm(Rz(sx * 0.55) @ Rx(-0.25)), k=0.045)  # pecs (stretched up by raised arms)
        B.ell(W_((sx * 0.105, 0.1, 0.005)), (0.05, 0.09, 0.066), Wm(Rz(-sx * 0.12)), k=0.06)  # obliques
        B.ell(W_((sx * 0.072, -0.045, -0.074)), (0.078, 0.095, 0.07), Wm(), k=0.045)          # glutes
        B.ell(W_((sx * 0.085, 0.36, -0.06)), (0.065, 0.15, 0.055), Wm(Rz(-sx * 0.3)), k=0.05)  # lats
        B.rcone(W_((sx * 0.03, 0.522, 0.045)), W_((sx * 0.15, 0.545, 0.004)), 0.008, 0.009, k=0.06)  # clavicle
        B.ell(W_((sx * 0.085, -0.03, 0.06)), (0.05, 0.02, 0.03), Wm(Rz(sx * 0.9)), k=0.04)  # iliac / adonis line
    for y in (0.265, 0.2, 0.135):
        for sx in (-1, 1):
            B.ell(W_((sx * 0.03, y, 0.078)), (0.028, 0.03, 0.012), Wm(), k=0.045)            # abs
    B.ell(W_((0, 0.535, -0.05)), (0.13, 0.05, 0.06), Wm(), k=0.045)                           # trapezius
    B.end()

    # ---------------- head ----------------
    head_turn = np.radians(28) + 0.07 * np.sin(ph + 1.4)
    head_ext = np.radians(-46) + 0.04 * np.sin(ph + 2.0)
    head_tilt = np.radians(8)
    Rh_body = Rz(head_tilt) @ Rx(head_ext) @ Ry(head_turn)
    neck_pivot = np.array([0, 0.585, -0.012])
    hc_b = neck_pivot + Rh_body @ np.array([0, 0.125, 0.005])
    Rh = Rb @ Rh_body
    hc = W_(hc_b)

    HS = 1.1

    def H_(p):
        return hc + Rh @ (HS * np.asarray(p, float))

    def Hm(M=np.eye(3)):
        return (Rh @ np.asarray(M).T).T

    info['head_c'] = hc
    info['head_R'] = Rh
    info['eye'] = H_((0, 0.004, 0.09))
    info['gaze'] = Rh @ np.array([0, 0.25, 1.0]) / np.linalg.norm([0, 0.25, 1.0])

    def he(c, r, M=np.eye(3), k=0.02, mat=M_BODY, op=UNION):
        B.ell(H_(c), tuple(np.asarray(r) * HS), Hm(M), k=k * HS, mat=mat, op=op)

    B.begin()
    B.rcone(W_((0, 0.5, -0.02)), H_((0, -0.07, -0.025)), 0.05, 0.042, k=0.03)                # neck
    for sx in (-1, 1):
        B.rcone(W_((sx * 0.022, 0.535, 0.045)), H_((sx * 0.048, -0.03, -0.03)), 0.013, 0.011, k=0.025)  # SCM
    he((0, 0.03, -0.014), (0.07, 0.084, 0.09), k=0.03)              # cranium
    he((0, -0.028, 0.026), (0.054, 0.066, 0.064), k=0.03)           # face mass
    he((0, -0.084, 0.054), (0.025, 0.02, 0.024), k=0.022)           # chin
    for sx in (-1, 1):
        he((sx * 0.04, -0.056, 0.006), (0.017, 0.032, 0.042), Rx(0.5), k=0.025)   # jaw
        he((sx * 0.042, -0.004, 0.06), (0.022, 0.017, 0.02), k=0.02)            # cheekbone
        he((sx * 0.071, -0.004, -0.01), (0.011, 0.025, 0.017), k=0.008)         # ear
        he((sx * 0.029, 0.031, 0.08), (0.028, 0.012, 0.017), Rz(sx * 0.15), k=0.018)  # brow
    he((0, 0.06, 0.068), (0.054, 0.04, 0.03), k=0.03)              # forehead
    B.rcone(H_((0, 0.026, 0.092)), H_((0, -0.032, 0.12)), 0.008 * HS, 0.013 * HS, k=0.012)  # nose
    he((0, -0.036, 0.104), (0.018, 0.0095, 0.012), k=0.01)
    he((0, -0.056, 0.094), (0.02, 0.0075, 0.011), k=0.008)         # upper lip
    he((0, -0.07, 0.09), (0.017, 0.0085, 0.011), k=0.008)          # lower lip
    he((0, -0.0632, 0.103), (0.018, 0.003, 0.012), k=0.004, op=SUB)  # parted mouth
    for sx in (-1, 1):
        he((sx * 0.03, 0.007, 0.096), (0.02, 0.014, 0.022), k=0.012, op=SUB)    # deep sockets
    for sx in (-1, 1):
        he((sx * 0.03, 0.004, 0.074), (0.0145, 0.011, 0.0145), k=0.004)          # eyeballs
        he((sx * 0.03, 0.0125, 0.078), (0.017, 0.0055, 0.013), Rx(-0.35), k=0.006)  # lids
    B.end()

    # hair: curls distributed on the cranium (not the face), stretched by the wind
    wind_h = nrm(np.array([0.1, 1.0, -0.35]))
    B.begin()
    dirs = fib_sphere(110)
    for i, dv in enumerate(dirs):
        if dv[2] > 0.58 and dv[1] < 0.4:
            continue
        if dv[2] > 0.75:
            continue
        if dv[1] < -0.45:
            continue
        if abs(dv[0]) > 0.75 and dv[1] < 0.1 and dv[2] > -0.3:
            continue
        p = np.array([0, 0.03, -0.014]) + dv * np.array([0.07, 0.084, 0.09]) * 1.1
        r = 0.019 + 0.006 * ((i * 37) % 5) / 4
        dw = Rh @ dv
        lift = max(0.0, float(np.dot(dw, wind_h))) ** 1.5
        sway = 0.006 * np.sin(2 * ph + i * 0.7) * lift
        p = p + (Rh.T @ wind_h) * (0.045 * lift) + np.array([sway, 0, 0])
        he(p, (r, r * 0.85, r), k=0.007, mat=M_HAIR)
    B.end()

    wind = wind_h

    # ---------------- arms (raised, flung back) ----------------
    aw = 0.025 * np.sin(ph)
    arms = {
        1: (np.array([0.185, 0.5, -0.04]), np.array([0.37, 0.73 + aw, -0.13]),
            np.array([0.5, 0.97 + aw * 1.6, -0.2]), np.array([0.545, 1.09 + aw * 1.8, -0.22])),
        -1: (np.array([-0.185, 0.5, -0.04]), np.array([-0.39, 0.70 - aw, -0.15]),
             np.array([-0.56, 0.92 - aw * 1.6, -0.24]), np.array([-0.62, 1.03 - aw * 1.8, -0.27])),
    }
    for sx, (sh, el, wr, ht) in arms.items():
        B.begin()
        Sw, Ew, Ww, Hw = W_(sh), W_(el), W_(wr), W_(ht)
        ua = nrm(Ew - Sw); fa = nrm(Ww - Ew)
        B.ell(Sw + ua * 0.035 + Wd((0, 0.01, 0.005)), (0.08, 0.06, 0.058), axes_along(ua, Wd((0, 0, 1))), k=0.04)  # deltoid
        B.rcone(Sw, Ew, 0.05, 0.035, k=0.03)
        B.ell(Sw + (Ew - Sw) * 0.52 + Wd((0, -0.01, 0.022)), (0.1, 0.036, 0.034), axes_along(ua, Wd((0, 0, 1))), k=0.03)  # biceps
        B.ell(Sw + (Ew - Sw) * 0.5 + Wd((0, -0.01, -0.025)), (0.11, 0.034, 0.032), axes_along(ua, Wd((0, 0, 1))), k=0.03)  # triceps
        B.rcone(Ew, Ww, 0.038, 0.023, k=0.025)
        B.ell(Ew + (Ww - Ew) * 0.28, (0.09, 0.038, 0.032), axes_along(fa, Wd((0, 0, 1))), k=0.03)
        hd = nrm(Hw - Ww)
        Mh = axes_along(hd, Wd((0, 0, 1)))
        palm_c = Ww + hd * 0.045
        B.ell(palm_c, (0.048, 0.04, 0.016), np.array([Mh[0], Mh[2], Mh[1]]), k=0.015)
        for off in (-0.021, -0.007, 0.007, 0.021):
            f0 = palm_c + hd * 0.038 + Mh[2] * off * sx
            f1 = f0 + nrm(hd - Mh[1] * 0.35 + Mh[2] * off * 1.5) * (0.068 - abs(off) * 0.8)
            B.rcone(f0, f1, 0.0095, 0.0068, k=0.005)
        B.rcone(Ww + Mh[2] * 0.028 * sx, Ww + Mh[2] * 0.05 * sx + hd * 0.05 - Mh[1] * 0.02, 0.012, 0.008, k=0.01)
        B.end()
        info['arm%d' % sx] = (Sw, Ew, Ww, Hw)

    # ---------------- legs (trailing below) ----------------
    lw = 0.035 * np.sin(ph + 0.9)
    legs = {
        1: (np.array([0.088, -0.06, 0.0]), np.array([0.112, -0.48, 0.05]),
            np.array([0.1, -0.875, -0.035 + lw * 0.4]), np.array([0.105, -1.015, 0.03 + lw * 0.6])),
        -1: (np.array([-0.088, -0.06, 0.0]), np.array([-0.16, -0.42, 0.19]),
             np.array([-0.15 + lw * 0.3, -0.66, -0.15 + lw]), np.array([-0.15 + lw * 0.3, -0.72, -0.28 + lw])),
    }
    for sx, (hp, kn, an, to) in legs.items():
        B.begin()
        Hp, Kn, An, To = W_(hp), W_(kn), W_(an), W_(to)
        th = nrm(Kn - Hp); sh_ = nrm(An - Kn); ft = nrm(To - An)
        fwd = Wd((0, 0, 1))
        B.rcone(Hp, Kn, 0.087, 0.048, k=0.04)
        B.ell(Hp + (Kn - Hp) * 0.42 + fwd * 0.025, (0.2, 0.064, 0.06), axes_along(th, fwd), k=0.045)
        B.ell(Hp + (Kn - Hp) * 0.74 + Wd((-sx * 0.028, 0, 0.022)), (0.08, 0.04, 0.035), axes_along(th, fwd), k=0.03)
        B.ell(Hp + (Kn - Hp) * 0.5 + Wd((sx * 0.045, 0, 0.0)), (0.17, 0.035, 0.04), axes_along(th, fwd), k=0.03)  # vastus lateralis
        B.rcone(Hp + (Kn - Hp) * 0.05 + Wd((sx * 0.06, 0, 0.04)), Hp + (Kn - Hp) * 0.85 + Wd((-sx * 0.04, 0, 0.035)),
                0.016, 0.01, k=0.03)  # sartorius
        B.ell(Kn + fwd * 0.03, (0.03, 0.027, 0.02), axes_along(th, fwd), k=0.02)
        B.rcone(Kn, An, 0.049, 0.026, k=0.03)
        back = nrm(np.cross(sh_, Wd((1, 0, 0))))
        if back[2] > 0: back = -back
        B.ell(Kn + (An - Kn) * 0.3 + back * 0.025, (0.12, 0.046, 0.048), axes_along(sh_, back), k=0.035)  # calf
        B.ell(An + back * 0.012, (0.03, 0.03, 0.03), axes_along(ft, fwd), k=0.02)                       # heel/ankle
        B.rcone(An + ft * 0.02, To, 0.03, 0.021, k=0.02)
        B.rcone(To - ft * 0.01, To + ft * 0.04, 0.019, 0.011, k=0.01)
        B.end()
        info['leg%d' % sx] = (Hp, Kn, An, To)

    # ---------------- loincloth band ----------------
    B.begin()
    B.ell(W_((0.0, -0.05, -0.006)), (0.174, 0.11, 0.132), Wm(Rz(0.2)), k=0.01, mat=M_CLOTH, typ=SHELL)
    B.end()

    # ---------------- streaming drapery ribbons ----------------
    ribbons = []
    for ri, (root_b, length, width, rph, side, updir_b, wgrow, amp) in enumerate([
            ((-0.14, -0.06, 0.04), 0.72, 0.042, 0.0, -1.0, (-0.55, 1.0, 0.35), 0.8, 0.013)]):
        p0 = W_(root_b)
        npts = 24
        pts = []
        updir = nrm(Wd(updir_b))
        for j in range(npts):
            s = j / (npts - 1)
            lat = 0.07 * s * np.sin(ph - 5.0 * s + rph) + 0.16 * side * np.sin(1.7 * np.pi * s) * s
            dep = 0.05 * s * np.sin(2 * ph - 5.0 * s + rph * 0.7)
            pts.append(p0 + updir * length * s + np.array([1.0, 0, 0]) * lat + np.array([0, 0, 1.0]) * dep)
        pts = np.array(pts)
        Bs = []; Ns = []; Ws = []; As = []
        for j in range(npts):
            tg = nrm(pts[min(j + 1, npts - 1)] - pts[max(j - 1, 0)])
            s = j / (npts - 1)
            twist = 0.3 + 1.1 * s + 0.4 * s * np.sin(ph - 2.5 * s + rph)
            b0 = nrm(np.cross(tg, [0, 0, 1.0]))
            n0 = np.cross(b0, tg)
            b = b0 * np.cos(twist) + n0 * np.sin(twist)
            Bs.append(b); Ns.append(np.cross(b, tg))
            Ws.append(width * (0.6 + wgrow * s) * (1 - 0.3 * max(0, s - 0.85) / 0.15))
            As.append(amp * (0.4 + 0.6 * s))
        ribbons.append(np.hstack([pts, np.array(Bs), np.array(Ns), np.array(Ws)[:, None],
                                  np.array(As)[:, None], np.full((npts, 1), rph + ph)]))
    info['ribbons'] = ribbons

    # ---------------- wings ----------------
    rng = np.random.default_rng(11)
    wing_info = {}
    for sx in (1, -1):
        sh, el, wr, ht = arms[sx]
        segs = [W_(sh), W_(el), W_(wr), W_(ht)]
        lens = [np.linalg.norm(segs[i + 1] - segs[i]) for i in range(3)]
        tot = sum(lens)

        def arm_at(u, segs=segs, lens=lens, tot=tot):
            d = u * tot
            for i in range(3):
                if d <= lens[i] or i == 2:
                    return segs[i] + (segs[i + 1] - segs[i]) * (d / lens[i]), nrm(segs[i + 1] - segs[i])
                d -= lens[i]

        stir = 0.045 * np.sin(ph + (0.5 if sx == 1 else 2.3))
        out = Wd((sx * 1.0, 0, 0))
        d0 = nrm(out * 1.0 + Wd((0, -0.15, -0.4)))        # secondaries: outward, a little down & back
        broken = (sx == -1)
        nf = 26
        missing = {6, 9, 10, 15, 16, 17, 21} if broken else {12}
        quills = {9, 16, 21} if broken else set()
        loose = {5, 8, 13, 19, 23} if broken else {20}
        feathers = []
        for i in range(nf):
            u = 0.02 + 1.12 * i / (nf - 1)
            root, adir = arm_at(min(u, 1.0))
            if u > 1.0:
                root = root + adir * (u - 1.0) * 0.25
            d1 = nrm(adir * 1.0 + out * 0.25)                 # primaries: along the arm, fanning out
            f = np.clip((u - 0.35) / 0.8, 0, 1) ** 1.2
            d = nrm(d0 * (1 - f) + d1 * f)
            ax_ = nrm(np.cross(d, Wd((0, 0, 1))))
            d = rot(ax_, stir * (0.4 + u)) @ d
            jit = 0.05 * (rng.random() - 0.5)
            if i in loose:
                jit += 0.3 * sx * (0.55 + 0.45 * np.sin(2 * ph + i))
            d = rot(Wd((0, 0, 1)), jit) @ d
            L = 0.3 + 0.45 * min(u, 1.05) ** 1.3
            Wf = 0.042 + 0.014 * u
            nz = np.cross(adir, d)
            if nz[2] < 0: nz = -nz
            nz = nrm(nz)
            feathers.append((i, root, d, L, Wf, nz, u))
        wing_info[sx] = dict(feathers=feathers, missing=missing, quills=quills, loose=loose)
        for ch in (feathers[0:9], feathers[9:18], feathers[18:]):
            B.begin()
            for (i, root, d, L, Wf, nz, u) in ch:
                side = nrm(np.cross(nz, d))
                if i in quills:
                    B.rcone(root, root + d * L * 0.9, 0.007, 0.0025, k=0.004, mat=M_QUILL)
                    B.ell(root + d * L * 0.2, (L * 0.18, Wf * 0.55, 0.006), np.array([d, side, nz]), k=0.005,
                          mat=M_FEATHER, typ=FEATHER, extra=0.6)
                    continue
                if i in missing:
                    continue
                twist = 0.2 * np.sin(i * 2.3) + (0.3 if broken else 0.1)
                st = side * np.cos(twist) + nz * np.sin(twist)
                nt = np.cross(d, st)
                lay = -0.0045 * i
                c = root + d * L * 0.5 + nz * lay
                B.ell(c, (L * 0.5, Wf, 0.0075), np.array([d, st, nt]), k=0.004, mat=M_FEATHER if i % 2 == 0 else 6, typ=FEATHER, extra=0.9)
                B.rcone(root + nz * (lay + 0.0065), root + d * L * 0.93 + nz * (lay + 0.0065), 0.005, 0.0018,
                        k=0.002, mat=M_QUILL)
            for (i, root, d, L, Wf, nz, u) in ch:     # coverts: two shorter rows on top
                if u > 1.0 or (broken and i in (5, 6, 7, 8, 9, 10, 11, 15, 16, 17, 18)):
                    continue
                side = nrm(np.cross(nz, d))
                for row, (Lc, off) in enumerate(((0.19 + 0.08 * u, 0.014), (0.1 + 0.04 * u, 0.024))):
                    c = root + d * (Lc * 0.5 + 0.02) + nz * off
                    B.ell(c, (Lc * 0.5, Wf * (1.1 - 0.2 * row), 0.0065), np.array([d, side, nz]), k=0.004,
                          mat=M_FEATHER, typ=FEATHER, extra=0.6)
            B.end()
        # wax strap along the back of the arm + drips (on the broken wing)
        B.begin()
        backv = Wd((0, 0, -1.0))
        for j in range(7):
            u0 = 0.04 + j * 0.14
            p0_, a0 = arm_at(u0); p1_, a1 = arm_at(min(u0 + 0.14, 1.0))
            nzv = feathers[min(int(u0 * (nf - 1) / 1.12), nf - 1)][5]
            B.rcone(p0_ + backv * 0.03, p1_ + backv * 0.03, 0.016, 0.014, k=0.02, mat=M_WAX)
        B.end()
        wing_info[sx]['root'] = arm_at(0.25)[0]
    info['wings'] = wing_info
    info['Rb'] = Rb
    info['pelvis'] = W_((0, 0, 0))
    info['neck'] = W_((0, 0.56, 0))

    P, G = B.array()
    return P, G, info
