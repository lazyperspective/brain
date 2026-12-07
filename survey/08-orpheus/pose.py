"""Per-frame pose / parameter generation for the Orpheus scene (all periodic in 8 s)."""
import math
import numpy as np
import scene as S

LOOP = 8.0
R_RUN, H_RISE = 0.29, 0.215     # stair run / rise (steep, ~36.5 deg)
STEPS_PER_LOOP = 4              # he climbs 4 steps per loop
EURY_BEHIND = 6                 # steps behind him
EURY_Z = -0.35


def nrm(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def frame_rows(fwd, up):
    f = nrm(fwd)
    u = nrm(np.asarray(up, float) - f * np.dot(up, f))
    l = np.cross(f, u)  # left = f x u  (x fwd, y up -> z)
    return np.concatenate([f, u, l])


def rot_y(v, a):
    c, s = math.cos(a), math.sin(a)
    x, y, z = v
    # positive a turns +x toward +z (figure's left / camera side)
    return np.array([c * x - s * z, y, s * x + c * z])


def ik2(a, c, l1, l2, hint):
    a = np.asarray(a, float); c = np.asarray(c, float)
    d = c - a
    dist = np.linalg.norm(d)
    dist_c = min(dist, (l1 + l2) * 0.999)
    dn = d / (dist + 1e-12)
    c2 = a + dn * dist_c
    x = (l1 * l1 - l2 * l2 + dist_c * dist_c) / (2 * dist_c)
    h = math.sqrt(max(l1 * l1 - x * x, 0.0))
    hint = np.asarray(hint, float)
    b = hint - dn * np.dot(hint, dn)
    b = b / (np.linalg.norm(b) + 1e-12)
    return a + dn * x + b * h, c2


# --------------------------------------------------------------- head yaw arc
def head_yaw(t):
    """degrees. Creeps from 0 toward turning, with hesitations, resets before 8 s."""
    u = (t % LOOP) / LOOP
    end = 0.915                 # moment of reset
    if u < end:
        x = u / end
        base = 78.0 * (x ** 1.6)
        # two hesitations: small pull-backs as he resists
        base -= 7.0 * math.exp(-((x - 0.45) / 0.05) ** 2)
        base -= 9.0 * math.exp(-((x - 0.72) / 0.045) ** 2)
        base += 1.2 * math.sin(x * 40.0) * x
        return base
    # snap back to forward over the remaining part, landing smoothly at 0 for the seam
    x = (u - end) / (1 - end)
    peak = 78.0 + 1.2 * math.sin(40.0) * 1.0
    return peak * (1 - smooth(x)) ** 2


def build_hair():
    """framing curls along the hairline and the nape (head-local coords)."""
    out = []
    rng = np.random.default_rng(3)
    # forehead / temple row of curls (follows hairline ellipse)
    for i in range(13):
        a = -1.25 + 2.5 * i / 12          # angle around the head, 0 = front
        x = -0.012 + math.cos(a) * 0.098
        z = math.sin(a) * 0.084
        y = 0.07 + 0.3 * (x - 0.035)
        out.append((x - 0.006, y, z, 0.0155 + 0.003 * rng.random()))
    # side locks over the top of the ears
    for sd in (1, -1):
        for i in range(4):
            out.append((-0.015 - 0.022 * i, 0.034 - 0.004 * i, sd * (0.078 - 0.004 * i), 0.0145))
    # nape / back locks
    for i in range(11):
        a = math.pi - 1.25 + 2.5 * i / 10
        x = -0.02 + math.cos(a) * 0.088
        z = math.sin(a) * 0.08
        out.append((x, -0.035 - 0.012 * rng.random(), z, 0.02 + 0.004 * rng.random()))
    # crown bumps
    for i in range(10):
        a = 2 * math.pi * i / 10
        out.append((-0.03 + math.cos(a) * 0.05, 0.125, math.sin(a) * 0.05, 0.022))
    return out[:S.MAXCURL]


def build_wreath():
    """laurel leaves: (p0, p1, normal) in head-local coords."""
    leaves = []
    nring = 15
    for side in (1, -1):
        for i in range(nring):
            a = side * (0.32 + (math.pi - 0.55) * i / (nring - 1))     # from the brow back
            rx, rz = 0.108, 0.096
            cx = -0.014 + math.cos(a) * rx
            cz = math.sin(a) * rz
            cy = 0.078 - 0.022 * math.cos(a)
            outw = np.array([math.cos(a), 0.15, math.sin(a)])
            outw /= np.linalg.norm(outw)
            # tangent pointing toward the brow
            tg = np.array([-math.sin(a) * rx, 0.0, math.cos(a) * rz]) * (-side)
            tg /= np.linalg.norm(tg)
            for k, up in enumerate((0.75, -0.45)):
                upv = np.array([0, 1.0, 0])
                dirv = tg * 0.85 + upv * up
                dirv /= np.linalg.norm(dirv)
                p0 = np.array([cx, cy, cz]) + outw * 0.0
                p1 = p0 + dirv * 0.028 + outw * 0.004
                nn = outw - dirv * np.dot(outw, dirv)
                nn /= np.linalg.norm(nn)
                leaves.append((*p0, *p1, *nn))
    return leaves[:S.MAXLEAF]


HAIR = build_hair()
WREATH = build_wreath()


def stair_top(j):
    return j * H_RISE


def foot_pose(s, off, jbase, stance=1.3):
    """returns ankle, toe in static stair coordinates and a lift amount"""
    c = s + off
    m = math.floor(c / 2.0)
    u = c - 2 * m
    j0 = 2 * m + jbase
    if u < stance:
        w = 0.0
        heel = smooth((u - (stance - 0.5)) / 0.5) if u > stance - 0.5 else 0.0
    else:
        w = (u - stance) / (2 - stance)
        heel = 1.0 - smooth(w / 0.25)
    ws = smooth(w)
    fx = (j0 + 2 * ws) * R_RUN
    fy = stair_top(j0 + 2 * ws) if w == 0 else stair_top(j0) + 2 * H_RISE * smooth(min(w / 0.7, 1.0)) + 0.1 * math.sin(math.pi * w)
    ankle = np.array([fx - 0.065, fy + 0.085 + 0.06 * heel, 0.0])
    pitch = 0.45 * heel + (0.15 * math.sin(math.pi * w) if w > 0 else 0.0)
    toe = ankle + np.array([0.175 * math.cos(pitch), -0.075 - 0.175 * math.sin(pitch) * 0.6, 0.0])
    return ankle, toe


def humanoid(t, s, kind, yaw_deg, base_off, zoff, scale=1.0, s_cam=None):
    if s_cam is None:
        s_cam = s
    """Joints in the camera-follow frame (static stair coords minus s*(R,H))."""
    shift = np.array([s_cam * R_RUN, s_cam * H_RISE, 0.0])
    st = np.array([base_off * R_RUN, base_off * H_RISE, zoff]) + np.array([(s - s_cam) * R_RUN, (s - s_cam) * H_RISE, 0.0])
    bob = 0.018 * math.cos(2 * math.pi * s)
    sway = 0.02 * math.sin(math.pi * s)
    pelvis = np.array([0.0, 0.95 * scale + 0.08 + bob, sway]) + st
    lean = 0.13 if kind == 0 else 0.1
    tor_up = nrm([math.sin(lean), math.cos(lean), 0.0])
    twist = 0.06 * math.sin(math.pi * s)
    tor_f = rot_y(np.array([math.cos(lean), -math.sin(lean), 0.0]), twist + (0.1 if kind == 0 else 0.45))
    chest = pelvis + tor_up * 0.33 * scale
    neck = pelvis + tor_up * 0.52 * scale
    lft = np.cross(tor_f, tor_up)
    lsh = neck + lft * 0.19 * scale - tor_up * 0.04
    rsh = neck - lft * 0.19 * scale - tor_up * 0.04
    lhip = pelvis + lft * 0.095 * scale - tor_up * 0.06
    rhip = pelvis - lft * 0.095 * scale - tor_up * 0.06
    # feet (static coords minus shift)
    la, lt = foot_pose(s + 0.0, 0.0, 0)
    ra, rt = foot_pose(s + 0.0, 1.0, 1)
    st_f = np.array([base_off * R_RUN, base_off * H_RISE, zoff])
    la = la - shift + st_f + np.array([0, 0, 0.1 * scale]); lt = lt - shift + st_f + np.array([0, 0, 0.11 * scale])
    ra = ra - shift + st_f + np.array([0, 0, -0.1 * scale]); rt = rt - shift + st_f + np.array([0, 0, -0.11 * scale])
    lknee, la = ik2(lhip, la, 0.45 * scale, 0.44 * scale, [1, 0.25, 0.08])
    rknee, ra = ik2(rhip, ra, 0.45 * scale, 0.44 * scale, [1, 0.25, -0.08])
    # head
    yaw = math.radians(yaw_deg)
    pitch_up = math.radians(12.0) if kind == 0 else math.radians(8.0)
    # when turning back he also lowers his gaze
    tilt = pitch_up - math.radians(26.0) * smooth(yaw_deg / 75.0) if kind == 0 else pitch_up
    hf = rot_y(np.array([math.cos(tilt), math.sin(tilt), 0.0]), yaw)
    hu = rot_y(np.array([-math.sin(tilt), math.cos(tilt), 0.0]), yaw)
    roll = math.radians(4.0) * math.sin(yaw) if kind == 0 else 0.0
    hl = np.cross(hf, hu)
    hu = hu * math.cos(roll) + hl * math.sin(roll)
    head = neck + tor_up * 0.13 * scale + np.array([0.025, 0, 0]) + rot_y(np.array([0.0, 0.0, 0.0]), 0)
    J = {}
    J['pelvis'], J['chest'], J['neck'], J['head'] = pelvis, chest, neck, head
    J['lsh'], J['rsh'] = lsh, rsh
    J['lhip'], J['rhip'] = lhip, rhip
    J['lknee'], J['lank'], J['ltoe'] = lknee, la, lt
    J['rknee'], J['rank'], J['rtoe'] = rknee, ra, rt
    J['headm'] = frame_rows(hf, hu)
    J['torsom'] = frame_rows(tor_f, tor_up)
    J['tor_up'], J['tor_f'], J['lft'] = tor_up, tor_f, lft
    return J


def lyre_frame(J, t):
    c = J['chest'] + J['tor_f'] * 0.27 + J['lft'] * 0.1 - J['tor_up'] * 0.25
    nface = nrm(J['tor_f'] * 0.3 + J['lft'] * 0.95)
    up = nrm(np.array([0.12, 1.0, 0.0]))
    up = nrm(up - nface * np.dot(up, nface))
    a = np.cross(up, nface)
    return c, a, up, nface


def pluck_phase(t):
    """returns (sweep position -1..1, time since last pluck) ; 4 plucks per loop"""
    per = LOOP / 4
    u = (t % per) / per
    return u


def build(t):
    P = np.zeros(S.G_END)
    s = STEPS_PER_LOOP * (t % LOOP) / LOOP
    yaw = head_yaw(t)
    # ---------------------------------------------------------- Orpheus
    J = humanoid(t, s, 0, yaw, 0.0, 0.0)
    lc, la, lu, ln = lyre_frame(J, t)
    # left arm: hand behind strings at mid height
    lhand = lc + lu * 0.13 - la * 0.2 + ln * 0.01
    lel, lhand = ik2(J['lsh'], lhand, 0.3, 0.27, -J['tor_up'] * 1.0 + J['lft'] * 0.35 - J['tor_f'] * 0.5)
    # right arm: plucks near the bridge, sweeping across
    pu = pluck_phase(t)
    sweep = -0.09 + 0.2 * smooth(pu / 0.25) if pu < 0.25 else 0.11 - 0.2 * smooth((pu - 0.25) / 0.75)
    rhand = lc + lu * (0.12 + 0.02 * math.sin(2 * math.pi * pu)) + la * sweep - ln * 0.06
    rel, rhand = ik2(J['rsh'], rhand, 0.3, 0.27, -J['tor_up'] - J['lft'] * 0.8 + J['tor_f'] * 0.1)
    J['lel'], J['lha'], J['rel'], J['rha'] = lel, lhand, rel, rhand
    pack_human(P, S.G_ORPH, J, t, 0, s)
    o = S.G_LYRE
    P[o:o + 3] = lc
    P[o + 3:o + 6] = la
    P[o + 6:o + 9] = lu
    P[o + 9:o + 12] = ln
    # ---------------------------------------------------------- Eurydice
    se = s + 0.55  # slightly out of step with him
    E = humanoid(t, se, 1, 38.0, -EURY_BEHIND, EURY_Z, 0.94, s_cam=s)
    # arms: near (left) arm reaching forward toward him, right hand at her chest holding the veil
    reach = 0.5 + 0.5 * math.sin(2 * math.pi * t / LOOP * 2 + 0.6)
    ehand = E['chest'] + E['tor_f'] * (0.3 + 0.05 * reach) + E['tor_up'] * (0.16 + 0.05 * reach) + E['lft'] * 0.14
    eel, ehand = ik2(E['lsh'], ehand, 0.27, 0.24, -E['tor_up'] + E['lft'] * 0.7 - E['tor_f'] * 0.3)
    rh2 = E['chest'] + E['tor_f'] * 0.13 + E['tor_up'] * 0.1 + E['lft'] * 0.02
    rel2, rh2 = ik2(E['rsh'], rh2, 0.27, 0.24, -E['tor_up'] - E['lft'] * 0.8)
    E['lel'], E['lha'], E['rel'], E['rha'] = eel, ehand, rel2, rh2
    pack_human(P, S.G_EURY, E, t, 1, se)
    # ---------------------------------------------------------- stair
    o = S.G_STAIR
    P[o] = s * R_RUN
    P[o + 1] = s * H_RISE
    P[o + 2] = R_RUN
    P[o + 3] = H_RISE
    P[o + 4] = 2.6
    P[o + 5] = 0.9
    P[o + 6] = -0.15
    # ---------------------------------------------------------- hair & wreath
    P[S.G_HAIR] = len(HAIR)
    for i, c in enumerate(HAIR):
        P[S.G_HAIR + 1 + 4 * i: S.G_HAIR + 5 + 4 * i] = c
    P[S.G_LEAF] = len(WREATH)
    for i, c in enumerate(WREATH):
        P[S.G_LEAF + 1 + 9 * i: S.G_LEAF + 10 + 9 * i] = c
    info = dict(s=s, yaw=yaw, J=J, E=E, lyre=(lc, la, lu, ln), pluck=pu, sweep=sweep)
    return P, info


ORDER = ['pelvis', 'chest', 'neck', 'head', 'lsh', 'lel', 'lha', 'rsh', 'rel', 'rha',
         'lhip', 'lknee', 'lank', 'ltoe', 'rhip', 'rknee', 'rank', 'rtoe']


def pack_human(P, b, J, t, kind, s):
    for i, k in enumerate(ORDER):
        P[b + 3 * i: b + 3 * i + 3] = J[k]
    P[b + S.OFF_HEADM: b + S.OFF_HEADM + 9] = J['headm']
    P[b + S.OFF_TORSOM: b + S.OFF_TORSOM + 9] = J['torsom']
    m = b + S.OFF_MISC
    P[m + 0] = 2 * math.pi * s / 2.0
    P[m + 1] = 1.1 if kind == 0 else 1.04
    P[m + 2] = kind
    # cloth wave phase: 3 cycles per loop (must be integer for seamless loop)
    P[m + 3] = 2 * math.pi * 3 * (t % LOOP) / LOOP
    P[m + 4] = 1.45
    P[m + 5:m + 8] = J['pelvis'] + np.array([-0.2, 0.15, 0.0])


CAM_POS = [3.1, 3.0, 5.0]
CAM_TGT = [-0.72, 0.62, 0.0]


def camera(W, H, fov_deg=29.5):
    import os
    pos = np.array(CAM_POS)
    tgt = np.array(CAM_TGT)
    if 'CAMP' in os.environ:
        pos = np.array([float(v) for v in os.environ['CAMP'].split(',')])
        tgt = np.array([float(v) for v in os.environ['CAMT'].split(',')])
        fov_deg = float(os.environ.get('FOV', fov_deg))
    f = nrm(tgt - pos)
    r = nrm(np.cross(f, [0, 1, 0]))
    u = np.cross(r, f)
    cam = np.zeros(13)
    cam[0:3] = pos
    cam[3:6] = f
    cam[6:9] = r
    cam[9:12] = u
    cam[12] = math.tan(math.radians(fov_deg) / 2)
    return cam


def project(cam, W, H, p):
    p = np.asarray(p, float) - cam[0:3]
    z = np.dot(p, cam[3:6])
    x = np.dot(p, cam[6:9]) / (z * cam[12] * (W / H))
    y = np.dot(p, cam[9:12]) / (z * cam[12])
    return np.array([(x + 1) * 0.5 * W, (1 - y) * 0.5 * H]), z
