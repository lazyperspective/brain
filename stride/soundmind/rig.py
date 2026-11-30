"""Procedural running rig: world-space joint positions over (video) time.

Coordinates: X forward along the street, Y to the runner's left, Z up. Metres.
The shot is slow motion: real gait at ~170 spm / 4.2 m/s played at 0.63x.
"""
import numpy as np

SLOWMO = 0.63
V = 4.2 * SLOWMO            # video-time forward speed (m/s)
TSTEP = 0.56                # video seconds per step
TSTRIDE = 2 * TSTEP
TSTANCE = 0.302             # contact time per foot (video s)
T_RCONTACT = 0.22           # first right-foot contact
CONTACTS = [T_RCONTACT + k * TSTEP for k in range(6)]   # alternating R, L, R, L, R, (L)

L1, L2 = 0.44, 0.43         # thigh, shank
HIP_W = 0.088
FOOT_Y = 0.05
BALL = np.array([0.14, 0.0, 0.0])    # foot-local (ankle-projection origin)
HEEL = np.array([-0.07, 0.0, 0.0])
ANK_H = 0.10
LAND_BALL = 0.42            # ball lands this far ahead of the pelvis centre


def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def pelvis_pos(t):
    ph = 2 * np.pi * (t - T_RCONTACT - 0.13) / TSTEP
    x = V * t - 0.012 * np.sin(2 * np.pi * (t - T_RCONTACT) / TSTEP)
    z = 0.91 - 0.03 * np.cos(ph)
    # lateral sway toward stance leg (right = -Y at right contact)
    y = -0.012 * np.cos(2 * np.pi * (t - T_RCONTACT - 0.12) / TSTRIDE)
    return np.array([x, y, z])


def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def roty(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rotx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def pelvis_frame(t):
    ph = 2 * np.pi * (t - T_RCONTACT + 0.03) / TSTRIDE
    yaw = np.radians(6.0) * np.cos(ph)                 # + => right hip forward
    roll = np.radians(3.0) * np.sin(2 * np.pi * (t - T_RCONTACT - 0.1) / TSTRIDE)
    tilt = np.radians(12.0)                            # anterior tilt (pitch forward)
    return rotz(yaw) @ rotx(roll) @ roty(tilt * 0.3)


def hip_joint(t, side):
    s = -1.0 if side == 'R' else 1.0
    R = pelvis_frame(t)
    return pelvis_pos(t) + R @ np.array([0.0, s * HIP_W, 0.0])


def foot_contact_time(t, side):
    """Return the most recent contact time for this foot (<= t)."""
    base = T_RCONTACT if side == 'R' else T_RCONTACT + TSTEP
    k = np.floor((t - base) / TSTRIDE)
    return base + k * TSTRIDE


def heel_angle_stance(u):
    """foot pitch during stance (radians, + = heel up), u in [0,1]."""
    toe_up = -np.radians(6.0) * (1 - smooth(u / 0.16))
    heel_up = np.radians(44.0) * smooth((u - 0.42) / 0.58) ** 1.3
    return toe_up + heel_up


def foot_from_ball(ball, alpha):
    """Ankle position given world ball point and pitch alpha (heel up +)."""
    # ankle relative to ball in flat pose
    rel = np.array([-BALL[0], 0.0, ANK_H])
    if alpha >= 0:
        c, s = np.cos(alpha), np.sin(alpha)
        # rotating about ball, heel rising: rotate in x-z plane clockwise (viewed from -Y)
        r = np.array([rel[0] * c + rel[2] * s, 0.0, -rel[0] * s + rel[2] * c])
        return ball + r
    else:
        heel = ball + np.array([HEEL[0] - BALL[0], 0, 0])
        relh = np.array([-HEEL[0], 0.0, ANK_H])
        c, s = np.cos(alpha), np.sin(alpha)
        r = np.array([relh[0] * c + relh[2] * s, 0.0, -relh[0] * s + relh[2] * c])
        return heel + r


def stance_state(t, side):
    tc = foot_contact_time(t, side)
    u = (t - tc) / TSTANCE
    ball_x = pelvis_pos(tc)[0] + LAND_BALL
    s = -1.0 if side == 'R' else 1.0
    ball = np.array([ball_x, s * FOOT_Y, 0.0])
    alpha = heel_angle_stance(u)
    ank = foot_from_ball(ball, alpha)
    return ank, alpha


def ik_sagittal(hip, ank):
    """Return (theta_hip, kappa) in the sagittal plane (x,z)."""
    dx = ank[0] - hip[0]
    dz = ank[2] - hip[2]
    d = np.hypot(dx, dz)
    d = min(d, 0.9995 * (L1 + L2))
    beta = np.arctan2(dx, -dz)
    a = np.arccos(np.clip((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1))
    kap = np.pi - np.arccos(np.clip((L1 * L1 + L2 * L2 - d * d) / (2 * L1 * L2), -1, 1))
    return beta + a, kap


def fk_sagittal(th, kap):
    knee = L1 * np.array([np.sin(th), -np.cos(th)])
    ank = knee + L2 * np.array([np.sin(th - kap), -np.cos(th - kap)])
    return knee, ank


# swing keys: s, theta_hip(deg), kappa(deg), ankle plantarflex psi(deg)
SWING_KEYS = np.array([
    [0.18, -16.0, 62.0, 18.0],
    [0.36, 2.0, 108.0, 8.0],
    [0.52, 30.0, 112.0, 0.0],
    [0.68, 49.0, 78.0, -4.0],
    [0.82, 51.0, 36.0, -8.0],
    [0.93, 41.0, 22.0, -8.0],
])


def stance_angles(t, side):
    ank, alpha = stance_state(t, side)
    hip = hip_joint(t, side)
    th, kap = ik_sagittal(hip, ank)
    psi = alpha - (kap - th)      # foot pitch = shank lean + plantarflex
    return np.array([th, kap, psi])


def hermite(p0, p1, m0, m1, u):
    u2, u3 = u * u, u * u * u
    return ((2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 +
            (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1)


def swing_angles(t, side):
    tc = foot_contact_time(t, side)
    t0 = tc + TSTANCE
    t1 = tc + TSTRIDE
    Tsw = t1 - t0
    s = (t - t0) / Tsw
    eps = 1e-3
    a0 = stance_angles(t0 - 1e-6, side)
    a0p = stance_angles(t0 - eps, side)
    a1 = stance_angles(t1 + 1e-6, side)
    a1n = stance_angles(t1 + eps, side)
    d0 = (a0 - a0p) / eps * Tsw     # derivative wrt s
    d1 = (a1n - a1) / eps * Tsw
    ks = np.concatenate([[0.0], SWING_KEYS[:, 0], [1.0]])
    kv = np.vstack([a0, np.radians(SWING_KEYS[:, 1:]), a1])
    n = len(ks)
    # Catmull-Rom style tangents (non-uniform), ends from stance
    tans = np.zeros_like(kv)
    tans[0] = d0
    tans[-1] = d1
    for i in range(1, n - 1):
        tans[i] = (kv[i + 1] - kv[i - 1]) / (ks[i + 1] - ks[i - 1])
    i = np.searchsorted(ks, s) - 1
    i = int(np.clip(i, 0, n - 2))
    h = ks[i + 1] - ks[i]
    u = (s - ks[i]) / h
    return hermite(kv[i], kv[i + 1], tans[i] * h, tans[i + 1] * h, u)


def leg_angles(t, side):
    tc = foot_contact_time(t, side)
    if t - tc < TSTANCE:
        return stance_angles(t, side), True
    return swing_angles(t, side), False


def leg_points(t, side):
    """World points: hip, knee, ankle, plus foot frame (ankle, pitch)."""
    s = -1.0 if side == 'R' else 1.0
    hip = hip_joint(t, side)
    (th, kap, psi), stance = leg_angles(t, side)
    if stance:
        ank, alpha = stance_state(t, side)
        th, kap = ik_sagittal(hip, ank)
    else:
        kn2, an2 = fk_sagittal(th, kap)
        ank = hip + np.array([an2[0], 0.0, an2[1]])
        ank[1] = s * FOOT_Y
        alpha = (kap - th) + psi
    # knee via 3D two-bone IK with forward pole
    knee = two_bone(hip, ank, np.array([1.0, s * 0.08, 0.0]))
    return hip, knee, ank, alpha


def two_bone(a, c, pole, la=L1, lb=L2):
    d = c - a
    dist = np.linalg.norm(d)
    dist = min(dist, 0.9995 * (la + lb))
    dn = d / max(np.linalg.norm(d), 1e-9)
    x = (la * la - lb * lb + dist * dist) / (2 * dist)
    h = np.sqrt(max(la * la - x * x, 0.0))
    p = pole - np.dot(pole, dn) * dn
    p /= max(np.linalg.norm(p), 1e-9)
    return a + dn * x + p * h


def torso_frame(t):
    ph = 2 * np.pi * (t - T_RCONTACT + 0.03) / TSTRIDE
    yaw = -np.radians(11.0) * np.cos(ph)
    lean = np.radians(9.0) + np.radians(1.5) * np.cos(2 * np.pi * (t - T_RCONTACT - 0.25) / TSTEP)
    roll = -np.radians(2.0) * np.sin(2 * np.pi * (t - T_RCONTACT - 0.1) / TSTRIDE)
    return rotz(yaw) @ roty(lean) @ rotx(roll)


def arm_points(t, side, T):
    """Shoulder, elbow, wrist, hand-centre in world. T: torso frame dict."""
    s = -1.0 if side == 'R' else 1.0
    R = T['R']
    sh = T['chest_top'] + R @ np.array([-0.01, s * 0.175, -0.02])
    # right arm most forward just before left contact
    tpk = T_RCONTACT + TSTEP - 0.06 if side == 'R' else T_RCONTACT - 0.06
    ph = 2 * np.pi * (t - tpk) / TSTRIDE
    c = np.cos(ph)
    sig = np.radians(-6.0 + 38.0 * c)              # shoulder flexion
    elb = np.radians(88.0 + 16.0 * c)              # elbow flexion, more bent forward
    abd = np.radians(9.0 - 3.0 * c)
    # upper arm direction in torso frame: down, rotated forward by sig, out by abd
    ua = np.array([np.sin(sig), s * np.sin(abd), -np.cos(sig) * np.cos(abd)])
    ua /= np.linalg.norm(ua)
    # forearm: rotate ua by elbow flexion about an axis ~ lateral, tilted so hand comes inward
    ax = np.array([0.0, 1.0, 0.0])
    ax = rotz(-s * np.radians(14.0 + 6.0 * c)) @ ax
    ax = ax - np.dot(ax, ua) * ua
    ax /= np.linalg.norm(ax)
    fa = rodrigues(ua, ax, -elb)
    UA, FA = 0.29, 0.26
    elbow = sh + R @ (ua * UA)
    wrist = elbow + R @ (fa * FA)
    hand = wrist + R @ (fa * 0.05)
    return sh, elbow, wrist, hand, R @ fa


def rodrigues(v, k, a):
    k = k / np.linalg.norm(k)
    return v * np.cos(a) + np.cross(k, v) * np.sin(a) + k * np.dot(k, v) * (1 - np.cos(a))


def pose(t):
    P = pelvis_pos(t)
    Rp = pelvis_frame(t)
    Rt = torso_frame(t)
    waist = P + Rp @ np.array([0.0, 0.0, 0.10])
    chest_top = waist + Rt @ np.array([0.0, 0.0, 0.40])
    T = dict(R=Rt, waist=waist, chest_top=chest_top)
    out = dict(t=t, pelvis=P, Rp=Rp, Rt=Rt, waist=waist, chest_top=chest_top)
    for side in 'RL':
        hip, knee, ank, alpha = leg_points(t, side)
        out['hip' + side] = hip
        out['knee' + side] = knee
        out['ank' + side] = ank
        out['alpha' + side] = alpha
        sh, el, wr, ha, fdir = arm_points(t, side, T)
        out['sh' + side] = sh
        out['elb' + side] = el
        out['wr' + side] = wr
        out['hand' + side] = ha
        out['fdir' + side] = fdir
    # neck/head: head stays nearly level, slight counter to lean
    neck_base = chest_top + Rt @ np.array([0.0, 0.0, 0.02])
    Rh = rotz(np.arctan2(Rt[1, 0], Rt[0, 0]) * 0.25) @ roty(np.radians(3.0))
    head = neck_base + Rh @ np.array([0.02, 0.0, 0.17])
    out['neck'] = neck_base
    out['head'] = head
    out['Rh'] = Rh
    return out
