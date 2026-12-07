"""Sculpted figures as lists of SDF primitives (local metres, y up, facing +z).
A figure's right side is -x."""
import numpy as np
from engine import M_FIG, M_CLOTH, M_TORCH, M_MINO, M_EYE, M_AXE

NP = 26


def _row():
    r = np.zeros(NP)
    r[14] = r[18] = r[22] = 1.0
    return r


def basis_from_y(d, hint=(0, 0, 1)):
    """rows = local axes (x, y, z) in figure coords with local y along d"""
    y = np.asarray(d, float)
    y = y / np.linalg.norm(y)
    h = np.asarray(hint, float)
    if abs(np.dot(h, y)) > 0.95:
        h = np.array([1.0, 0, 0])
    x = np.cross(y, h)
    x /= np.linalg.norm(x)
    z = np.cross(x, y)
    return np.stack([x, y, z])


def rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Fig:
    def __init__(self):
        self.rows = []

    def add(self, r):
        self.rows.append(r)

    def sph(self, c, r, mat, k=0.0):
        p = _row(); p[0] = 0; p[1] = mat; p[2] = k; p[3:6] = c; p[9] = r
        self.add(p)

    def cap(self, a, b, ra, rb=None, mat=M_FIG, k=0.0):
        if rb is None:
            rb = ra
        p = _row(); p[0] = 1; p[1] = mat; p[2] = k; p[3:6] = a; p[6:9] = b; p[9] = ra; p[10] = rb
        self.add(p)

    def ell(self, c, radii, R=None, mat=M_FIG, k=0.0):
        p = _row(); p[0] = 2; p[1] = mat; p[2] = k; p[3:6] = c; p[11:14] = radii
        if R is not None:
            p[14:23] = np.asarray(R).reshape(-1)
        self.add(p)

    def box(self, c, half, rnd, R=None, mat=M_FIG, k=0.0):
        p = _row(); p[0] = 3; p[1] = mat; p[2] = k; p[3:6] = c; p[11:14] = half; p[9] = rnd
        if R is not None:
            p[14:23] = np.asarray(R).reshape(-1)
        self.add(p)

    def skirt(self, top, rtop, rbot, L, amp, freq, phase, R=None, mat=M_CLOTH, k=0.0):
        p = _row(); p[0] = 4; p[1] = mat; p[2] = k; p[3:6] = top; p[11] = rtop; p[12] = rbot; p[13] = L
        p[23] = amp; p[24] = freq; p[25] = phase
        if R is not None:
            p[14:23] = np.asarray(R).reshape(-1)
        self.add(p)

    def cloak(self, anchor, width, billow, L, thick, amp, freq, phase, R=None, mat=M_CLOTH, k=0.0):
        p = _row(); p[0] = 5; p[1] = mat; p[2] = k; p[3:6] = anchor; p[11] = width; p[12] = billow; p[13] = L
        p[9] = thick; p[23] = amp; p[24] = freq; p[25] = phase
        if R is not None:
            p[14:23] = np.asarray(R).reshape(-1)
        self.add(p)

    def crest(self, c, ra, hh, ww, ycut, R=None, mat=M_FIG, k=0.0):
        p = _row(); p[0] = 6; p[1] = mat; p[2] = k; p[3:6] = c; p[9] = ra; p[11] = hh; p[12] = ww; p[13] = ycut
        if R is not None:
            p[14:23] = np.asarray(R).reshape(-1)
        self.add(p)

    def blade(self, c, rx, ry, th, R=None, mat=M_AXE, k=0.0):
        p = _row(); p[0] = 7; p[1] = mat; p[2] = k; p[3:6] = c; p[11] = rx; p[12] = ry; p[13] = th
        if R is not None:
            p[14:23] = np.asarray(R).reshape(-1)
        self.add(p)

    def array(self):
        return np.array(self.rows)


def chain(f, pts, radii, mat, k=0.0, k0=None):
    for i in range(len(pts) - 1):
        f.cap(pts[i], pts[i + 1], radii[i], radii[i + 1], mat, k if (i > 0 or k0 is None) else k0)


def leg(f, hip, swing, bend, thr, shr, mat, k, foot_len=0.15, hoof=False):
    """swing: thigh angle forward (rad), bend: knee bend (rad)"""
    hip = np.asarray(hip, float)
    tl, sl = thr[2], shr[2]
    knee = hip + tl * np.array([0, -np.cos(swing), np.sin(swing)])
    a2 = swing - bend
    ankle = knee + sl * np.array([0, -np.cos(a2), np.sin(a2)])
    f.cap(hip, knee, thr[0], thr[1], mat, k)
    f.cap(knee, ankle, shr[0], shr[1], mat, k)
    # knee cap
    f.sph(knee + np.array([0, 0.0, 0.035]), thr[1] * 0.8, mat, k * 0.6)
    if hoof:
        f.cap(ankle, ankle + np.array([0, -0.07, 0.06]), shr[1] * 1.1, shr[1] * 1.25, mat, k * 0.5)
    else:
        toe = ankle + np.array([0, -0.045, foot_len])
        f.cap(ankle + np.array([0, -0.02, -0.03]), toe, shr[1] * 0.9, shr[1] * 0.6, mat, k * 0.5)
    return knee, ankle


def theseus(phase=0.0, walk=1.0, flutter=0.0, head_yaw=0.0, torch_lift=1.0):
    """phase: gait phase (rad); walk: 0..1 stride amount"""
    f = Fig()
    S = M_FIG
    sw = 0.42 * walk
    bob = 0.025 * walk * np.cos(2 * phase)
    lean = 0.08 * walk
    sL = sw * np.sin(phase)
    sR = -sw * np.sin(phase)
    bL = 0.12 + 0.75 * walk * max(0.0, np.sin(phase + 1.9)) ** 1.5
    bR = 0.12 + 0.75 * walk * max(0.0, np.sin(phase + 1.9 + np.pi)) ** 1.5
    py = 0.0 + bob
    hipL = np.array([0.095, 0.96 + py, 0.0])
    hipR = np.array([-0.095, 0.96 + py, 0.0])
    for hip, s_, b_ in ((hipL, sL, bL), (hipR, sR, bR)):
        knee, ankle = leg(f, hip, s_, b_, (0.088, 0.058, 0.46), (0.056, 0.036, 0.44), S, 0.045)
        f.ell(0.62 * knee + 0.38 * ankle + np.array([0, 0, -0.025]), (0.05, 0.11, 0.055), mat=S, k=0.04)   # calf
        f.ell(0.5 * hip + 0.5 * knee + np.array([0, 0, 0.02]), (0.08, 0.15, 0.08), R=basis_from_y(knee - hip), mat=S, k=0.05)
    up = lambda v: np.array([v[0], v[1] + py, v[2] + lean * (v[1] - 0.95)])
    # tunic + armour
    f.skirt(up([0, 1.08, 0.0]), 0.15, 0.23, 0.36, 0.014, 13.0, phase * 0.5, R=rot_x(-lean), mat=M_CLOTH, k=0.03)
    f.ell(up([0, 1.13, 0.0]), (0.15, 0.14, 0.11), mat=S, k=0.05)
    f.ell(up([0, 1.33, 0.012]), (0.205, 0.165, 0.125), R=rot_x(-lean), mat=S, k=0.06)
    for sx in (1, -1):
        f.ell(up([0.09 * sx, 1.37, 0.085]), (0.085, 0.065, 0.05), mat=S, k=0.04)   # pectoral plate
        f.ell(up([0.2 * sx, 1.42, 0.0]), (0.075, 0.06, 0.07), mat=S, k=0.05)     # deltoid / pauldron
    # belt
    f.ell(up([0, 1.06, 0.0]), (0.158, 0.03, 0.118), mat=M_CLOTH, k=0.01)
    # shoulders + neck + head
    shL = up([0.205, 1.43, 0.0]); shR = up([-0.205, 1.43, 0.0])
    f.sph(shL, 0.066, S, 0.05); f.sph(shR, 0.066, S, 0.05)
    neckb = up([0, 1.45, 0.0]); neckt = up([0, 1.57, 0.02])
    f.cap(neckb, neckt, 0.055, 0.048, S, 0.04)
    Rh = rot_y(head_yaw)
    hc = up([0, 1.655, 0.02])

    def H(v):
        return hc + Rh @ np.asarray(v, float)

    f.ell(H([0, 0, 0]), (0.083, 0.105, 0.098), R=Rh.T, mat=S, k=0.02)
    f.ell(H([0, -0.06, 0.055]), (0.05, 0.04, 0.045), R=Rh.T, mat=S, k=0.03)     # jaw
    f.cap(H([0, 0.0, 0.09]), H([0, -0.03, 0.115]), 0.014, 0.017, S, 0.01)          # nose
    # helmet bowl and cheek guards
    f.ell(H([0, 0.035, -0.01]), (0.099, 0.09, 0.112), R=Rh.T, mat=S, k=0.012)
    for sx in (1, -1):
        f.ell(H([0.07 * sx, -0.03, 0.04]), (0.022, 0.06, 0.045), R=Rh.T, mat=S, k=0.01)
    f.crest(H([0, 0.03, -0.015]), 0.125, 0.075, 0.02, 0.0, R=Rh.T, mat=M_CLOTH, k=0.01)
    f.ell(H([0, -0.04, -0.17]), (0.024, 0.13, 0.05), R=(Rh @ rot_x(0.25)).T, mat=M_CLOTH, k=0.03)  # plume tail
    # torch arm (right, -x): raised forward
    lift = torch_lift
    elR = shR + np.array([-0.11, -0.06, 0.19])
    haR = elR + np.array([0.04, 0.22 * lift + 0.02, 0.13])
    f.cap(shR, elR, 0.05, 0.042, S, 0.03)
    f.cap(elR, haR, 0.042, 0.033, S, 0.02)
    f.sph(haR, 0.04, S, 0.02)
    tb = haR + np.array([0.0, -0.1, -0.04])
    tt = haR + np.array([0.01, 0.23, 0.09])
    f.cap(tb, tt, 0.018, 0.03, M_TORCH, 0.0)
    f.cap(tt, tt + np.array([0, 0.05, 0.01]), 0.034, 0.03, M_TORCH, 0.01)
    flame = tt + np.array([0.0, 0.11, 0.02])
    # thread arm (left, +x): low, forward, swinging a little
    asw = 0.12 * walk * np.sin(phase + np.pi)
    elL = shL + np.array([0.05, -0.23, 0.04 + asw])
    haL = elL + np.array([-0.03, -0.2, 0.15 + asw])
    f.cap(shL, elL, 0.05, 0.042, S, 0.03)
    f.cap(elL, haL, 0.042, 0.033, S, 0.02)
    f.sph(haL, 0.038, S, 0.02)
    ball = haL + np.array([0.0, -0.02, 0.05])
    f.sph(ball, 0.055, M_CLOTH, 0.005)
    # sword in scabbard at the left hip
    f.cap(up([0.17, 1.02, -0.02]), up([0.21, 0.66, -0.17]), 0.022, 0.018, M_TORCH, 0.005)
    f.cap(up([0.16, 1.05, 0.02]), up([0.175, 1.0, -0.0]), 0.03, 0.03, M_TORCH, 0.005)
    # cloak (chlamys) from the shoulders, billowing back
    bil = 0.18 + 0.12 * walk + 0.04 * np.sin(flutter)
    f.cloak(up([0, 1.47, -0.11]), 0.235, bil, 1.02, 0.012, 0.045, 17.0, flutter * 1.3, R=rot_y(np.pi), mat=M_CLOTH, k=0.035)
    f.cap(shL + np.array([0, 0.02, -0.04]), shR + np.array([0, 0.02, -0.04]), 0.035, 0.035, M_CLOTH, 0.03)
    return f.array(), flame, ball


def minotaur(phase=0.0, walk=0.0, breath=0.0, head_yaw=0.0, head_pitch=0.0, axe_raise=0.0):
    f = Fig()
    S = M_MINO
    sw = 0.38 * walk
    bob = 0.03 * walk * np.cos(2 * phase)
    sL = 0.08 + sw * np.sin(phase)
    sR = 0.08 - sw * np.sin(phase)
    bL = 0.35 + 0.6 * walk * max(0.0, np.sin(phase + 1.9)) ** 1.5
    bR = 0.35 + 0.6 * walk * max(0.0, np.sin(phase + 1.9 + np.pi)) ** 1.5
    py = bob
    hipL = np.array([0.2, 1.18 + py, -0.04]); hipR = np.array([-0.2, 1.18 + py, -0.04])
    for hip, s_, b_ in ((hipL, sL, bL), (hipR, sR, bR)):
        knee, ankle = leg(f, hip, s_, b_, (0.16, 0.11, 0.56), (0.1, 0.075, 0.56), S, 0.07, hoof=True)
        # calf
        f.ell(0.6 * knee + 0.4 * ankle + np.array([0, 0, -0.05]), (0.1, 0.17, 0.1), mat=S, k=0.06)
    up = lambda v: np.array([v[0], v[1] + py, v[2]])
    br = 1.0 + 0.03 * breath
    # pelvis, loincloth
    f.ell(up([0, 1.26, -0.02]), (0.3, 0.2, 0.21), mat=S, k=0.08)
    f.skirt(up([0, 1.3, -0.01]), 0.31, 0.36, 0.38, 0.02, 11.0, 0.7, mat=S, k=0.03)
    # torso, hunched forward
    f.ell(up([0, 1.54, 0.04]), (0.3 * br, 0.25, 0.22 * br), mat=S, k=0.12)
    f.ell(up([0, 1.86, 0.13]), (0.46 * br, 0.3, 0.29 * br), R=rot_x(-0.3), mat=S, k=0.12)
    for sx in (1, -1):
        f.ell(up([0.17 * sx, 1.86, 0.33]), (0.17, 0.13, 0.08 * br), R=rot_x(-0.3), mat=S, k=0.06)  # pecs
        f.ell(up([0.07 * sx, 1.55, 0.25]), (0.06, 0.18, 0.04), mat=S, k=0.05)  # abs columns
    f.ell(up([0, 2.1, -0.02]), (0.36, 0.2, 0.26), R=rot_x(-0.5), mat=S, k=0.12)  # hump / trapezius
    shL = up([0.5, 2.0, 0.12]); shR = up([-0.5, 2.0, 0.12])
    f.sph(shL, 0.18, S, 0.1); f.sph(shR, 0.18, S, 0.1)
    # neck to bull head
    Rh = rot_y(head_yaw) @ rot_x(head_pitch)
    hb = up([0, 2.2, 0.33])

    def H(v):
        return hb + Rh @ np.asarray(v, float)

    f.cap(up([0, 2.05, 0.12]), H([0, 0.03, 0.06]), 0.22, 0.17, S, 0.12)
    f.ell(H([0, 0.12, 0.12]), (0.17, 0.155, 0.19), R=Rh.T, mat=S, k=0.08)       # cranium
    f.cap(H([0, 0.08, 0.24]), H([0, -0.06, 0.46]), 0.13, 0.105, S, 0.06)         # muzzle
    f.ell(H([0, -0.08, 0.48]), (0.115, 0.085, 0.075), R=Rh.T, mat=S, k=0.04)     # snout
    f.ell(H([0, -0.08, 0.3]), (0.1, 0.07, 0.15), R=Rh.T, mat=S, k=0.06)          # jaw
    f.ell(H([0, 0.21, 0.2]), (0.12, 0.05, 0.1), R=Rh.T, mat=S, k=0.05)           # brow boss
    eyes = [H([0.115 * sx, 0.13, 0.29]) for sx in (1, -1)]
    for sx in (1, -1):
        f.sph(H([0.05 * sx, -0.06, 0.55]), 0.025, S, -0.0)                        # nostril knobs
        f.ell(H([0.21 * sx, 0.12, 0.08]), (0.1, 0.03, 0.055), R=(Rh @ rot_z(-0.5 * sx)).T, mat=S, k=0.03)  # ears
        f.sph(H([0.115 * sx, 0.13, 0.27]), 0.028, M_EYE, 0.0)                    # eyes
        # horns: out, back, up and forward
        hp = [H([0.12 * sx, 0.22, 0.1]), H([0.32 * sx, 0.26, 0.04]), H([0.52 * sx, 0.34, 0.08]),
              H([0.62 * sx, 0.5, 0.2]), H([0.58 * sx, 0.66, 0.36])]
        chain(f, hp, [0.085, 0.066, 0.048, 0.03, 0.01], M_FIG, 0.02, k0=0.05)
    # arms
    for sx, sh in ((1, shL), (-1, shR)):
        if sx < 0:  # right arm holds the labrys
            el = sh + np.array([-0.13, -0.4, 0.07])
            wr = el + np.array([0.04, -0.33 + 0.25 * axe_raise, 0.25])
        else:
            el = sh + np.array([0.16, -0.4, -0.08])
            wr = el + np.array([-0.02, -0.3, 0.22])
        f.cap(sh, el, 0.15, 0.115, S, 0.07)
        f.ell(0.55 * sh + 0.45 * el + np.array([0, 0, 0.05]), (0.12, 0.17, 0.11), R=basis_from_y(el - sh), mat=S, k=0.06)
        f.cap(el, wr, 0.115, 0.085, S, 0.06)
        f.sph(wr + (wr - el) * 0.2, 0.1, S, 0.05)
        if sx < 0:
            fist = wr + (wr - el) * 0.2
            hd = np.array([0.0, 1.0, -0.35 - 0.5 * axe_raise]); hd /= np.linalg.norm(hd)
            h0 = fist - hd * 0.55; h1 = fist + hd * 0.8
            f.cap(h0, h1, 0.03, 0.026, M_AXE, 0.0)
            Rb = basis_from_y(hd, hint=(0, 0, 1))
            c = h1 - hd * 0.12
            # blades extend along local x of Rb on both sides
            f.blade(c + Rb[0] * 0.03, 0.3, 0.2, 0.018, R=Rb, mat=M_AXE)
            Rb2 = np.stack([-Rb[0], Rb[1], -Rb[2]])
            f.blade(c - Rb[0] * 0.03, 0.3, 0.2, 0.018, R=Rb2, mat=M_AXE)
    return f.array(), eyes
