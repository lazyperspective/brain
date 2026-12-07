"""Narcissus: pose rig and primitive builder. Units: metres. World: y up, water plane y=0."""
import numpy as np
import math

TAU = 2 * math.pi
LOOP = 8.0


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def nrm(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def frame_from(fwd, up):
    """rotation matrix with columns x(left), y(up), z(fwd)"""
    z = nrm(fwd)
    x = nrm(np.cross(up, z))
    y = np.cross(z, x)
    return np.stack([x, y, z], 1)


class Prims:
    def __init__(self):
        self.rows = []
        self.clusters = []
        self.cur = None

    def begin(self, disp=None):
        self.cur = [len(self.rows), disp]

    def end(self):
        s, disp = self.cur
        e = len(self.rows)
        if e == s:
            return
        rows = np.array(self.rows[s:e])
        cs = rows[:, 4:7]
        rs = rows[:, 7]
        lo = (cs - rs[:, None]).min(0)
        hi = (cs + rs[:, None]).max(0)
        c = (lo + hi) / 2
        R = (np.linalg.norm(cs - c, axis=1) + rs).max() + 0.01
        row = np.zeros(20)
        row[0] = s; row[1] = e; row[2:5] = c; row[5] = R
        if disp is not None:
            row[6] = disp.get('mode', 1)
            row[7:10] = disp['G']; row[10:13] = disp['B1']; row[13:16] = disp['B2']
            row[16] = disp['nf']; row[17] = disp['amp']; row[18] = disp['ph']
        self.clusters.append(row)

    def _row(self, typ, op, k, mat, bc, br):
        r = np.zeros(24)
        r[0] = typ; r[1] = op; r[2] = k; r[3] = mat; r[4:7] = bc; r[7] = br
        return r

    def cone(self, a, b, ra, rb, k=0.02, mat=1, op=0):
        a = np.asarray(a, float); b = np.asarray(b, float)
        r = self._row(0, op, k, mat, (a + b) / 2, np.linalg.norm(b - a) / 2 + max(ra, rb))
        r[8:11] = a; r[11:14] = b; r[14] = ra; r[15] = rb
        self.rows.append(r)

    def sph(self, c, rad, k=0.02, mat=1, op=0):
        r = self._row(4, op, k, mat, c, rad)
        r[8:11] = c; r[11] = rad
        self.rows.append(r)

    def ell(self, c, radii, M=None, k=0.02, mat=1, op=0):
        """M: columns are ellipsoid axes in world"""
        if M is None:
            M = np.eye(3)
        r = self._row(1, op, k, mat, c, max(radii))
        r[8:11] = c; r[11:14] = radii; r[14:23] = M.T.reshape(-1)
        self.rows.append(r)

    def box(self, c, half, M=None, rd=0.01, k=0.02, mat=1, op=0, rock=False):
        if M is None:
            M = np.eye(3)
        r = self._row(7 if rock else 2, op, k, mat, c, np.linalg.norm(half) + 0.02)
        r[8:11] = c; r[11:14] = half; r[14:23] = M.T.reshape(-1); r[23] = rd
        self.rows.append(r)

    def torus(self, c, R, rr, M, k=0.01, mat=2, op=0):
        r = self._row(3, op, k, mat, c, R + rr)
        r[8:11] = c; r[11] = R; r[12] = rr; r[14:23] = M.T.reshape(-1)
        self.rows.append(r)

    def lid(self, c, rad, th, M, k=0.004, mat=1):
        r = self._row(5, 0, k, mat, c, rad + th)
        r[8:11] = c; r[11] = rad; r[12] = th; r[14:23] = M.T.reshape(-1)
        self.rows.append(r)

    def sheet(self, c, M, halfw, rc, drop, amp, k=0.03, mat=3, bound=0.5):
        r = self._row(6, 0, k, mat, c, bound)
        r[8:11] = c; r[11] = halfw; r[12] = rc; r[13] = drop; r[14:23] = M.T.reshape(-1); r[23] = amp
        self.rows.append(r)

    def arrays(self):
        return np.array(self.rows, np.float64), np.array(self.clusters, np.float64)


# ---------------------------------------------------------------- scene constants
YAW = math.radians(58.0)          # body faces mostly +x, turned toward camera
LEDGE = 0.08                       # height of ledge top above water
ORIGIN = np.array([-0.22, LEDGE, -0.18])
RB = Ry(YAW)                       # body-local -> world rotation


def L2W(p):
    return ORIGIN + RB @ np.asarray(p, float)


def smooth01(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def two_bone(S, W, l1, l2, pole):
    d = W - S
    L = np.linalg.norm(d)
    L = min(L, (l1 + l2) * 0.999)
    dn = d / (np.linalg.norm(d) + 1e-9)
    a = (l1 * l1 + L * L - l2 * l2) / (2 * l1 * L)
    a = min(max(a, -1), 1)
    h = l1 * math.sqrt(1 - a * a)
    pl = pole - np.dot(pole, dn) * dn
    pl = nrm(pl)
    E = S + dn * (a * l1) + pl * h
    Wr = S + dn * L
    return E, Wr


# ---------------------------------------------------------------- pose
def pose_params(t, lag=0.0, gaze=0.0):
    """t in seconds (periodic over LOOP). lag: reflection delay seconds. gaze: 0..1 reflection looks at viewer"""
    tt = t - lag
    ph = TAU * tt / LOOP
    p = {}
    p['ph'] = ph
    p['breath'] = math.sin(2 * ph)
    p['lean'] = math.radians(66 + 2.5 * math.sin(ph - 0.6) + 1.0 * math.sin(2 * ph))
    p['neck'] = math.radians(-16 + 3.0 * math.sin(ph + 0.4))
    p['head'] = math.radians(2 + 5.0 * math.sin(ph - 0.2) + 3.0 * math.sin(2 * ph + 0.5))
    p['hyaw'] = math.radians(-32 + 5.0 * math.sin(ph + 1.2))
    p['hroll'] = math.radians(-6.0)
    # fingertip: dips to touch the water around t~1.3s
    dip = (0.5 + 0.5 * math.cos(2 * (ph - TAU * 1.3 / LOOP))) ** 1.5
    p['reach'] = dip
    p['gaze'] = gaze
    # the reflection lifts its head toward the viewer when it looks up
    p['head'] -= math.radians(13.0) * gaze
    p['hyaw'] -= math.radians(9.0) * gaze
    p['hair'] = ph
    return p


def build(t, lag=0.0, gaze=0.0, cam_pos=None, mirror_cam=None):
    """Return prims, clusters, eyes, joints(dict of world points) for time t."""
    P = pose_params(t, lag, gaze)
    pr = Prims()
    J = {}
    br = P['breath']

    # ------------------------------------------------------------ rock ledge (static)
    pr.begin()
    pr.box(L2W([0.12, -0.30, -0.30]), [0.70, 0.30, 0.75], RB @ Ry(0.04), rd=0.035, k=0.05, mat=4, rock=True)
    pr.box(L2W([1.00, -0.25, -0.15]), [0.26, 0.36, 0.45], RB @ Ry(0.25) @ Rz(-0.10), rd=0.06, k=0.08, mat=4, rock=True)
    pr.end()

    # ------------------------------------------------------------ skeleton (body local)
    P0 = np.array([0.0, 0.285, -0.05])
    L = P['lean']
    Rt = Rx(L) @ Ry(math.radians(-8)) @ Rz(math.radians(5))   # lean, twist, dip right shoulder

    def T(v):
        return L2W(P0 + Rt @ np.asarray(v, float))

    def TM(M=None):
        M = np.eye(3) if M is None else M
        return RB @ Rt @ M

    hipR = L2W([-0.085, 0.275, -0.06]); hipL = L2W([0.085, 0.275, -0.06])
    kneeR = L2W([-0.13, 0.05, 0.27]); kneeL = L2W([0.10, 0.05, 0.25])
    ankR = L2W([-0.11, 0.045, -0.15]); ankL = L2W([0.10, 0.045, -0.17])
    toeR = L2W([-0.11, 0.022, -0.33]); toeL = L2W([0.10, 0.022, -0.35])

    sc = 1.0 + 0.012 * br
    # ------------------------------------------------------------ torso cluster
    pr.begin()
    pr.ell(T([0, 0.0, -0.005]), [0.150, 0.105, 0.105], TM(), k=0.04)                 # pelvis
    pr.ell(T([0, 0.135, 0.02]), [0.122, 0.12, 0.085 * sc], TM(), k=0.05)              # abdomen
    pr.ell(T([0, 0.305, 0.0]), [0.133 * sc, 0.155, 0.098 * sc], TM(), k=0.06)         # ribcage
    pr.ell(T([0, 0.25, -0.05]), [0.10, 0.17, 0.06], TM(), k=0.05)                     # back mass
    for s in (-1, 1):
        pr.ell(T([s * 0.066, 0.352, 0.062 * sc]), [0.074, 0.052, 0.036], TM(Rz(s * 0.25) @ Rx(-0.25)), k=0.035)  # pecs
        pr.ell(T([s * 0.098, 0.26, -0.035]), [0.055, 0.13, 0.055], TM(Rz(s * 0.12)), k=0.04)   # lats
        pr.ell(T([s * 0.078, 0.37, -0.07]), [0.06, 0.07, 0.022], TM(Rz(s * 0.3)), k=0.03)   # scapula
        pr.cone(T([s * 0.022, 0.462, 0.052]), T([s * 0.150, 0.452, 0.020]), 0.013, 0.012, k=0.025)  # clavicle
        pr.cone(T([0.0, 0.50, -0.03]), T([s * 0.150, 0.445, -0.025]), 0.048, 0.030, k=0.04)          # trapezius
        pr.ell(T([s * 0.112, 0.17, 0.045]), [0.04, 0.09, 0.05], TM(Rz(s * -0.15)), k=0.04)          # obliques
        for i in range(3):
            pr.ell(T([s * 0.030, 0.055 + 0.058 * i, 0.088]), [0.028, 0.024, 0.014], TM(), k=0.03)  # rectus
        pr.ell(T([s * 0.115, 0.30, 0.055]), [0.02, 0.06, 0.03], TM(Rz(s * 0.4)), k=0.03)           # serratus
    pr.sph(T([0, 0.072, 0.094]), 0.008, k=0.006, op=1)   # navel
    pr.ell(T([0, 0.255, 0.098]), [0.012, 0.05, 0.01], TM(), k=0.015, op=1)  # sternum groove

    # neck + head frame
    Nb = T([0, 0.475, -0.005])
    Mn = RB @ Rt @ Rx(P['neck'])
    Ntop = Nb + Mn @ np.array([0, 0.085, 0.012])
    pr.cone(Nb, Ntop, 0.056, 0.047, k=0.03)
    for s in (-1, 1):   # sternocleidomastoid
        pr.cone(T([s * 0.02, 0.465, 0.05]), Ntop + Mn @ np.array([s * 0.045, 0.02, -0.02]), 0.014, 0.012, k=0.02)
    Mh = RB @ Rt @ Rx(P['neck'] + P['head']) @ Ry(P['hyaw']) @ Rz(P['hroll'])
    Oh = Ntop - Mh @ np.array([0.0, -0.068, -0.020])
    J['neck'] = Nb

    # shoulders / arms
    SR = T([-0.168, 0.438, -0.01]); SL = T([0.168, 0.438, -0.01])
    J['shR'] = SR; J['shL'] = SL
    for S, s in ((SR, -1), (SL, 1)):
        pr.ell(S + TM() @ np.array([s * 0.006, 0.0, 0.004]), [0.050, 0.046, 0.052], TM(Rz(s * -0.4)), k=0.04)  # deltoid

    # left (far) arm reaches down to the water; right (near) arm braces on the rock
    reach = P['reach']
    tipL = L2W([0.06, 0.0, 0.66])
    tipL[1] = 0.002 + 0.060 * (1 - reach)
    hand_dir = nrm(np.array([0.0, -1.0, 0.0]) * 0.8 + RB @ np.array([-0.15, 0, 1.0]) * 0.30)
    WL_t = tipL - hand_dir * 0.172
    EL, WL = two_bone(SL, WL_t, 0.30, 0.265, RB @ np.array([1.0, 0.2, -0.3]))
    J['tipL'] = tipL
    WR_t = L2W([-0.20, 0.050, 0.34])
    ER, WR = two_bone(SR, WR_t, 0.30, 0.265, RB @ np.array([-0.7, 0.0, -0.7]))

    for S, E, Wr, s in ((SR, ER, WR, -1), (SL, EL, WL, 1)):
        pr.cone(S, E, 0.047, 0.035, k=0.03)
        ua = nrm(E - S)
        side = nrm(np.cross(ua, RB @ np.array([0, 1, 0.0])))
        Mu = frame_from(ua, side)
        pr.ell(S + (E - S) * 0.55 + Mu @ np.array([0, 0.0, 0]) + nrm(np.cross(ua, side)) * 0.012, [0.036, 0.038, 0.085], Mu, k=0.03)  # biceps/triceps
        pr.cone(E, Wr, 0.036, 0.024, k=0.03)
        fa = nrm(Wr - E)
        Mf = frame_from(fa, side)
        pr.ell(E + (Wr - E) * 0.28, [0.036, 0.032, 0.075], Mf, k=0.03)  # forearm muscle

    # ------------------------------------------------------------ legs
    for H_, K_, A_, To_ in ((hipR, kneeR, ankR, toeR), (hipL, kneeL, ankL, toeL)):
        pr.cone(H_, K_, 0.078, 0.047, k=0.04)
        th = nrm(K_ - H_)
        pr.ell(H_ + (K_ - H_) * 0.5 + RB @ np.array([0, 0.02, 0]), [0.062, 0.06, 0.15], frame_from(th, RB @ np.array([0, 1.0, 0])), k=0.04)
        pr.cone(K_, A_, 0.043, 0.027, k=0.03)
        sh = nrm(A_ - K_)
        pr.ell(K_ + (A_ - K_) * 0.33 + RB @ np.array([0, 0.03, 0]), [0.045, 0.042, 0.10], frame_from(sh, RB @ np.array([0, 1.0, 0])), k=0.04)  # calf
        pr.cone(A_, To_, 0.030, 0.020, k=0.02)
        pr.ell(A_ + (To_ - A_) * 0.5, [0.040, 0.020, 0.09], frame_from(To_ - A_, RB @ np.array([0, 1.0, 0])), k=0.02)
    pr.end()

    # ------------------------------------------------------------ hands
    pr.begin()
    hand(pr, WL, nrm(tipL - WL), RB @ np.array([0.2, 0.0, 1.0]), curl=0.22, J=J, tag='L')
    hand(pr, WR, RB @ nrm(np.array([-0.2, -0.22, 1.0])), RB @ np.array([-1.0, 0.0, 0.0]) * 1 + np.array([0, -0.6, 0]), curl=0.12, flat=True, J=J, tag='R')
    pr.end()

    # ------------------------------------------------------------ head
    eyes = head(pr, Oh, Mh, P, mirror_cam, J)

    # ------------------------------------------------------------ drapery
    G = T([0.13, 0.03, 0.06])   # knot at left hip
    B2 = nrm(RB @ np.array([0.25, -0.45, 0.86]))
    B1 = nrm(np.cross(B2, RB @ np.array([0, 0.3, 1.0])))
    pr.begin(disp=dict(G=G, B1=B1, B2=B2, nf=55.0, amp=0.026, ph=P['ph'], mode=2))
    pr.ell(T([0, -0.01, 0.0]), [0.168, 0.125, 0.122], TM(), k=0.05, mat=3)
    for H_, K_ in ((hipR, kneeR), (hipL, kneeL)):
        pr.cone(H_ + RB @ np.array([0, 0.01, 0]), K_ + (H_ - K_) * 0.18 + RB @ np.array([0, 0.012, 0]), 0.095, 0.066, k=0.06, mat=3)
    # lap fold mass between the knees spilling forward
    pr.ell(L2W([-0.02, 0.07, 0.25]), [0.15, 0.06, 0.12], RB, k=0.06, mat=3)
    pr.ell(L2W([-0.07, 0.02, 0.38]), [0.17, 0.035, 0.09], RB, k=0.05, mat=3)
    pr.end()
    pr.begin()
    edge = L2W([-0.07, 0.008, 0.452])
    pr.sheet(edge, RB @ Ry(0.0), 0.20, 0.045, 0.215, 0.030, mat=3, bound=0.45)
    pr.end()

    # ------------------------------------------------------------ narcissus flowers on the ledge
    flowers(pr, P['ph'])

    prims, clusters = pr.arrays()
    J['head'] = Oh
    J['Mh'] = Mh
    J['kneeR'] = kneeR; J['kneeL'] = kneeL
    J['elbL'] = EL; J['wrR'] = WR; J['wrL'] = WL
    J['hip'] = T([0, 0, 0])
    return prims, clusters, eyes, J


def hand(pr, W, hdir, palm_side, curl, J, tag, flat=False):
    """W wrist, hdir: wrist->fingers, palm_side: rough direction the palm faces"""
    h = nrm(hdir)
    n = nrm(palm_side - np.dot(palm_side, h) * h)   # palm normal
    sd = np.cross(n, h)
    M = np.stack([sd, n, h], 1)
    pr.box(W + h * 0.048 + n * 0.002, [0.037, 0.012, 0.042], M, rd=0.011, k=0.02)
    pr.ell(W + h * 0.03 + sd * 0.025 + n * 0.012, [0.016, 0.014, 0.03], M, k=0.015)   # thenar
    lens = [(0.044, 0.028, 0.021), (0.048, 0.030, 0.023), (0.046, 0.029, 0.022), (0.036, 0.022, 0.019)]
    xs = [0.026, 0.009, -0.008, -0.024]
    spread = [0.10, 0.03, -0.04, -0.12]
    for f in range(4):
        base = W + h * 0.090 + sd * xs[f]
        d = nrm(h + sd * spread[f])
        ang = curl * (1.0 + 0.25 * f)
        p0 = base
        rad = 0.0095 if f < 3 else 0.0085
        for s in range(3):
            if flat and s == 0:
                d2 = nrm(d * math.cos(ang * 0.3) + n * math.sin(ang * 0.3))
            else:
                d2 = nrm(d * math.cos(ang) + n * math.sin(ang))
            p1 = p0 + d2 * lens[f][s]
            pr.cone(p0, p1, rad, rad * 0.88, k=0.006)
            p0 = p1; d = d2; rad *= 0.88
        if f == 1:
            J['tip' + tag + 'f'] = p0
    # thumb
    tb = W + h * 0.022 + sd * 0.030 + n * 0.012
    td = nrm(h * 0.7 + sd * 0.6 + n * 0.45)
    p0 = tb
    rad = 0.012
    for s, l in enumerate((0.040, 0.030, 0.024)):
        td = nrm(td + n * 0.15 - sd * 0.15)
        p1 = p0 + td * l
        pr.cone(p0, p1, rad, rad * 0.85, k=0.008)
        p0 = p1; rad *= 0.85


def head(pr, O, M, P, mirror_cam, J):
    def H(v):
        return O + M @ np.asarray(v, float)

    def HM(R=None):
        return M if R is None else M @ R

    pr.begin()
    pr.ell(H([0, 0.024, -0.012]), [0.074, 0.084, 0.093], HM(), k=0.03)           # cranium
    pr.ell(H([0, -0.030, 0.030]), [0.064, 0.072, 0.068], HM(), k=0.035)          # face mass
    pr.ell(H([0, 0.036, 0.048]), [0.062, 0.046, 0.046], HM(), k=0.03)            # forehead
    for s in (-1, 1):
        pr.cone(H([s * 0.060, -0.028, -0.020]), H([s * 0.030, -0.094, 0.050]), 0.016, 0.015, k=0.03)  # jaw
        pr.ell(H([s * 0.046, -0.016, 0.056]), [0.021, 0.015, 0.021], HM(), k=0.02)                     # cheekbone
        pr.ell(H([s * 0.038, -0.048, 0.052]), [0.022, 0.027, 0.021], HM(), k=0.03)                     # cheek fullness
        pr.ell(H([s * 0.030, 0.0235, 0.0785]), [0.032, 0.0105, 0.0150], HM(Rz(s * -0.10)), k=0.014)     # brow
        pr.ell(H([s * 0.073, -0.008, -0.008]), [0.010, 0.027, 0.017], HM(Rx(0.15)), k=0.008)          # ear
        pr.ell(H([s * 0.0805, -0.006, -0.004]), [0.004, 0.016, 0.009], HM(Rx(0.15)), k=0.004, op=1)   # ear bowl
    pr.ell(H([0, -0.101, 0.066]), [0.025, 0.019, 0.020], HM(), k=0.022)           # chin
    # eye sockets
    for s in (-1, 1):
        pr.ell(H([s * 0.031, 0.002, 0.085]), [0.021, 0.0145, 0.0135], HM(), k=0.010, op=1)
    # nose
    pr.cone(H([0, 0.022, 0.082]), H([0, -0.030, 0.1035]), 0.0088, 0.0105, k=0.010)
    pr.ell(H([0, -0.032, 0.097]), [0.0115, 0.009, 0.0085], HM(), k=0.008)
    for s in (-1, 1):
        pr.ell(H([s * 0.0128, -0.0335, 0.0905]), [0.0088, 0.0072, 0.008], HM(), k=0.006)   # alae
        pr.sph(H([s * 0.0072, -0.0405, 0.0955]), 0.0036, k=0.002, op=1)                    # nostrils
    # mouth
    for s in (-1, 1):
        pr.ell(H([s * 0.0085, -0.0545, 0.0885]), [0.0125, 0.0065, 0.010], HM(Rz(s * 0.22)), k=0.006)  # upper lip (cupid bow)
    pr.ell(H([0, -0.0675, 0.0850]), [0.0175, 0.0080, 0.0105], HM(), k=0.008)            # lower lip
    pr.ell(H([0, -0.0607, 0.0975]), [0.0225, 0.0013, 0.010], HM(), k=0.002, op=1)       # lip parting
    pr.ell(H([0, -0.0475, 0.0960]), [0.0040, 0.0060, 0.004], HM(), k=0.004, op=1)       # philtrum
    pr.ell(H([0, -0.0800, 0.0880]), [0.0170, 0.0042, 0.006], HM(), k=0.006, op=1)       # mentolabial
    for s in (-1, 1):
        pr.sph(H([s * 0.0225, -0.0605, 0.087]), 0.0026, k=0.003, op=1)                    # mouth corners
    # eyes
    eyes = []
    gaze = P['gaze']
    for s in (-1, 1):
        c = H([s * 0.031, 0.002, 0.0665])
        g_rest = M @ nrm(np.array([0.0, -0.62, 1.0]))
        g = g_rest
        if mirror_cam is not None and gaze > 0:
            g_view = nrm(mirror_cam - c)
            g = nrm(g_rest * (1 - gaze) + g_view * gaze)
            gl = M.T @ g
            if gl[2] < 0.6:
                gl[2] = 0.6
            g = M @ nrm(gl)
        pr.sph(c, 0.0136, k=0.003, mat=6)
        Mg = frame_from(g, M @ np.array([0, 1.0, 0]))
        Mt = Mg @ Rx(math.pi / 2)  # torus axis (local y) along gaze
        pr.torus(c + g * 0.0127, 0.0060, 0.0010, Mt, k=0.001, mat=6, op=1)
        pr.sph(c + g * 0.0150, 0.0036, k=0.001, mat=6, op=1)
        close = 1.0 - gaze      # 1 = downcast heavy lids, 0 = wide open
        a_up = math.radians(-24 + 40 * close)
        pr.lid(c, 0.0151, 0.0023, M @ Rx(a_up), k=0.004)
        pr.ell(c + M @ np.array([0, 0.0135, 0.0105]), [0.014, 0.0022, 0.004], M @ Rx(-0.5), k=0.003, op=1)   # lid crease
        b_lo = math.radians(30 - 6 * close)
        pr.lid(c, 0.0148, 0.0015, M @ Rx(math.pi + b_lo), k=0.004)
        eyes.append(np.r_[c, g, 0.0136, gaze])
    J['eyeR'] = H([-0.031, 0.002, 0.08]); J['eyeL'] = H([0.031, 0.002, 0.08])
    J['nose'] = H([0, -0.031, 0.106]); J['chin'] = H([0, -0.11, 0.075])
    J['crown'] = H([0, 0.125, -0.02]); J['mouth'] = H([0, -0.061, 0.095])
    pr.end()

    # ------------------------------------------------------------ hair
    ph = P['hair']
    rng = np.random.RandomState(7)
    rad = np.array([0.081, 0.093, 0.101])
    cen = np.array([0, 0.028, -0.016])
    pr.begin()
    pr.ell(H([0, 0.040, -0.030]), [0.080, 0.088, 0.090], HM(Rx(-0.15)), k=0.02, mat=2)
    pr.end()
    n = 270
    gold = math.pi * (3 - math.sqrt(5))
    groups = {}
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(1 - y * y)
        a = gold * i
        d = np.array([math.cos(a) * r, y, math.sin(a) * r])
        if -0.6 * d[1] + 0.8 * d[2] > 0.60:
            continue    # face side of hairline (curls overhang the brow a little)
        if d[1] * 1.0 + d[2] * 0.45 < -0.55:
            continue    # below nape line
        if abs(d[0]) > 0.70 and d[1] < -0.12 and d[2] > -0.40:
            continue    # keep the ears clear
        key = (int(d[0] > 0), int(d[1] > 0.35), int(d[2] > 0))
        groups.setdefault(key, []).append((i, d))
    for key, lst in groups.items():
        pr.begin()
        for i, d in lst:
            loc = cen + d * rad
            nn = nrm(d / rad)
            jig = 0.0038 * np.array([math.sin(ph + i * 1.7), math.sin(ph * 2 + i * 2.3), math.cos(ph + i * 0.9)])
            R0 = 0.0120 + 0.0060 * rng.rand()
            c = loc + nn * (R0 * 0.20) + jig
            pr.sph(H(c), R0, k=0.006, mat=2)
            if rng.rand() < 0.45:
                tg = nrm(np.cross(nn, [0.2, 1.0, 0.1]))
                pr.sph(H(c + nn * (R0 * 1.0) + tg * R0 * 0.2), R0 * 0.24, k=0.003, mat=2, op=1)
        pr.end()
    return np.array(eyes)


def flowers(pr, ph):
    """clumps of narcissus (poeticus) growing from cracks in the ledge"""
    rng = np.random.RandomState(3)
    clumps = [(-0.58, 0.05, 3, 0.85), (0.66, 0.18, 3, 0.9), (0.45, 0.40, 1, 0.7)]
    fi = 0
    for (cx, cz, nfl, scl) in clumps:
        pr.begin()
        base0 = L2W([cx, -0.005, cz])
        # strap leaves
        for k in range(5):
            a = rng.rand() * TAU
            d = np.array([math.cos(a) * 0.35, 1.0, math.sin(a) * 0.35])
            ln = (0.10 + 0.10 * rng.rand()) * scl
            p0 = base0 + np.array([math.cos(a), 0, math.sin(a)]) * 0.012
            wid = 0.0045
            for sgi in range(3):
                d = nrm(d + np.array([math.cos(a), -0.35, math.sin(a)]) * 0.45)
                p1 = p0 + d * ln / 3
                pr.cone(p0, p1, wid, wid * 0.8, k=0.004, mat=5)
                p0 = p1; wid *= 0.8
        for k in range(nfl):
            a = rng.rand() * TAU
            hgt = (0.16 + 0.10 * rng.rand()) * scl
            off = np.array([math.cos(a), 0, math.sin(a)]) * 0.02
            base = base0 + off
            sway = 0.012 * math.sin(ph + fi * 1.3) + 0.006 * math.sin(2 * ph + fi)
            top = base + np.array([math.cos(a) * 0.05 + sway, hgt, math.sin(a) * 0.05 + 0.03])
            mid = (base + top) / 2 + np.array([0, 0, 0.01])
            pr.cone(base, mid, 0.0042, 0.0038, k=0.003, mat=5)
            pr.cone(mid, top, 0.0038, 0.0034, k=0.003, mat=5)
            fd = nrm(np.array([0.35 * math.cos(a) + 0.1, -0.25, 1.0]))
            Mf = frame_from(fd, [0, 1, 0])
            c = top + fd * 0.012
            pr.cone(top, c, 0.0045, 0.006, k=0.003, mat=5)      # spathe / ovary
            for q in range(6):
                aa = q * math.pi / 3 + fi
                pd = Mf @ np.array([math.cos(aa), math.sin(aa), -0.12])
                Mp = frame_from(pd, fd)
                pr.ell(c + pd * 0.017 * scl, [0.0085 * scl, 0.0018, 0.017 * scl], Mp, k=0.002, mat=5)
            pr.cone(c, c + fd * 0.007, 0.0065, 0.0075, k=0.002, mat=8)   # corona
            pr.sph(c + fd * 0.009, 0.0052, k=0.002, mat=8, op=1)
            fi += 1
        pr.end()


def build_tip(t):
    P = pose_params(t)
    tip = L2W([0.06, 0.0, 0.66])
    tip[1] = 0.002 + 0.060 * (1 - P['reach'])
    return tip
