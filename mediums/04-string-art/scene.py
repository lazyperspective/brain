"""Scene geometry + timeline for the string-art heron.

Everything is nails (points) and threads (nail-to-nail segments).  The heron is a 3D rig whose
nails are projected each frame; threads keep a fixed topology so they move with their nails.
"""
import numpy as np
import moon as moonmod

W, H = 1080, 1920
NF = 150
rng0 = np.random.default_rng(11)

# thread albedos (linear)
WHITE = np.array([0.86, 0.84, 0.79])
BLUE = np.array([0.075, 0.19, 0.36])
OCHRE = np.array([0.60, 0.30, 0.065])
BRASS = np.array([0.62, 0.42, 0.17])
STEEL = np.array([0.42, 0.42, 0.43])

SHADOW_DIR = np.array([0.52, 0.85]) / np.linalg.norm([0.52, 0.85])


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def bez(P, t):
    P = np.asarray(P, float)
    t = np.asarray(t, float)[..., None]
    return ((1 - t) ** 3) * P[0] + 3 * ((1 - t) ** 2) * t * P[1] + 3 * (1 - t) * t * t * P[2] + t ** 3 * P[3]


# ----------------------------------------------------------------------------------------------
# Heron rig
# ----------------------------------------------------------------------------------------------
NECK_STAND = np.array([[62, 30], [128, 100], [40, 170], [96, 238]], float)
NECK_FLY = np.array([[70, 22], [132, 52], [58, 78], [122, 78]], float)
N_BODY, N_NECK, N_HEAD, N_WING = 36, 15, 14, 26
SPAN, ARM = 300.0, 0.42


def rotz(p, a):
    c, s = np.cos(a), np.sin(a)
    x, y = p[..., 0], p[..., 1]
    out = p.copy()
    out[..., 0] = c * x - s * y
    out[..., 1] = s * x + c * y
    return out


def wing_points(shoulder, alpha, lag, zs, us, vs):
    """3D wing surface points; u along span (0..1), v backward along chord (px)."""
    d1 = np.array([-0.10, np.sin(alpha), zs * np.cos(alpha)])
    a2 = alpha + lag
    d2 = np.array([-0.32, np.sin(a2), zs * np.cos(a2)])
    d1 /= np.linalg.norm(d1)
    d2 /= np.linalg.norm(d2)
    us = np.asarray(us, float)
    base = np.where(us[:, None] < ARM, shoulder + us[:, None] * SPAN * d1,
                    shoulder + ARM * SPAN * d1 + (us[:, None] - ARM) * SPAN * d2)
    back = np.array([-1.0, 0.0, 0.0])
    return base + np.asarray(vs, float)[:, None] * back


def chord_len(u):
    return 112 * (1 - u ** 1.7) * (1 + 0.15 * np.sin(np.pi * np.clip(u / 0.5, 0, 1))) + 18


def heron_local(pose):
    """Return dict part -> (n,3) local 3D points (before body pitch / camera)."""
    nb, lb, alpha, lag, pitch = pose["nb"], pose["lb"], pose["alpha"], pose["lag"], pose["pitch"]
    parts = {}
    # body: egg with tail
    th = np.linspace(0, 2 * np.pi, N_BODY, endpoint=False)
    bx = 112 * np.cos(th) - 26 * np.clip(-np.cos(th), 0, 1) ** 4
    by = 44 * np.sin(th) * (1 + 0.18 * np.cos(th)) - 6 * np.clip(-np.cos(th), 0, 1) ** 3
    body = np.stack([bx, by, np.zeros_like(bx)], -1)
    # neck
    P = lerp(NECK_STAND, NECK_FLY, nb)
    t = np.linspace(0, 1, N_NECK)
    c = bez(P, t)
    dc = np.gradient(c, axis=0)
    dc /= np.linalg.norm(dc, axis=1, keepdims=True)
    nrm = np.stack([-dc[:, 1], dc[:, 0]], -1)
    hw = lerp(21, 8.5, t ** 0.8)[:, None]
    nl = c + nrm * hw
    nr = c - nrm * hw
    z0 = np.zeros((N_NECK, 1))
    parts["neckL"] = np.hstack([nl, z0])
    parts["neckR"] = np.hstack([nr, z0])
    head_c = c[-1] + dc[-1] * 6
    bang = lerp(-0.30, 0.02, nb)
    bd = np.array([np.cos(bang), np.sin(bang)])
    bn = np.array([-bd[1], bd[0]])
    th = np.linspace(0, 2 * np.pi, N_HEAD, endpoint=False)
    hx = 25 * np.cos(th) + 3 * np.cos(2 * th)
    hy = 15 * np.sin(th)
    head2 = head_c + np.outer(hx, bd) + np.outer(hy, bn)
    parts["head"] = np.hstack([head2, np.zeros((N_HEAD, 1))])
    # crest plumes trailing back from the head
    back = -bd
    plume = np.array([head_c + back * 70 + bn * 6 - bn * 0, head_c + back * 92 - bn * 2 + bn * 10])
    parts["plume"] = np.hstack([plume, np.zeros((2, 1))])
    # beak (ochre): base top/bottom + edges to tip
    bl = 82
    base = head_c + bd * 19
    tip = base + bd * bl
    k = np.linspace(0, 1, 7)
    up = base[None] + np.outer(k, tip - base) + np.outer(6.5 * (1 - k) ** 1.2, bn)
    lo = base[None] + np.outer(k, tip - base) - np.outer(5.0 * (1 - k) ** 1.2, bn)
    parts["beakU"] = np.hstack([up, np.zeros((7, 1))])
    parts["beakL"] = np.hstack([lo, np.zeros((7, 1))])
    parts["eye"] = np.array([[*(head_c + bd * 5 + bn * 3.5), 0.0]])
    # legs (ochre) : standing pose is vertical in world, flight pose trails behind in body frame
    legs = {}
    for side, zz in (("N", 6.0), ("F", -6.0)):
        hip = np.array([-14, -30.0]) + (np.array([4, 0]) if side == "F" else 0)
        st = np.array([hip, [-12, -150], [-6, -268], [30, -272], [-42, -270], [6, -276]], float)
        if side == "F":
            st = st + np.array([18, 0])
        # standing pose is in world frame: un-rotate so that after body pitch it is vertical
        st = rotz(st, -pitch)
        fl = np.array([hip, [-120, -42], [-232, -52], [-268, -40], [-262, -64], [-272, -52]], float)
        if side == "F":
            fl = fl + np.array([6, 8])
        p = lerp(st, fl, lb)
        legs[side] = np.hstack([p, np.full((6, 1), zz)])
    parts["legN"], parts["legF"] = legs["N"], legs["F"]
    # wings
    u = np.linspace(0.0, 1.0, N_WING)
    vle = -10 * np.sin(np.pi * np.clip(u / 0.86, 0, 1))
    scal = 7 * np.abs(np.sin(u * np.pi * 9))
    vte = chord_len(u) + scal * (u < 0.7)
    for side, zs in (("N", 1.0), ("F", -1.0)):
        sh = np.array([28, 30, 12 * zs])
        parts["wL" + side] = wing_points(sh, alpha, lag, zs, u, vle)
        parts["wT" + side] = wing_points(sh, alpha, lag, zs, u, vte)
        # primaries: 6 feather tips fanning from the hand
        fu = np.array([0.74, 0.80, 0.86, 0.91, 0.96, 1.0])
        tips = wing_points(sh, alpha, lag * 1.25, zs, np.minimum(fu + 0.22, 1.24), np.array([60, 48, 36, 22, 10, -2.0]))
        parts["wP" + side] = tips
    parts["body"] = body
    return parts


PART_ORDER = ["wLF", "wTF", "wPF", "legF", "body", "legN", "neckL", "neckR", "head", "plume",
              "beakU", "beakL", "eye", "wLN", "wTN", "wPN"]


def heron_topology():
    """Fixed nail index layout + chord list [(i, j, colour, group, unwind_key)]."""
    pose = pose_at(0)
    parts = heron_local(pose)
    idx, n = {}, 0
    for p in PART_ORDER:
        m = len(parts[p])
        idx[p] = np.arange(n, n + m)
        n += m
    ch = []

    def add(i, j, col, grp, key=-1):
        ch.append((int(i), int(j), col, grp, key))

    # far wing first (behind), drawn darker later by group tag
    for side in ("F", "N"):
        Lw, Tw, Pw = idx["wL" + side], idx["wT" + side], idx["wP" + side]
        g = "wing" + side
        for i in range(N_WING - 1):
            add(Lw[i], Lw[i + 1], 0, g)
            add(Tw[i], Tw[i + 1], 0, g)
        add(Lw[0], Tw[0], 0, g)
        for i in range(N_WING):
            for s in (6, -4):
                j = i + s
                if 0 <= j < N_WING:
                    add(Lw[i], Tw[j], 0, g, key=max(i, j))
        for k in range(len(Pw)):
            for i in (N_WING - 9 + k, N_WING - 6 + k // 2, N_WING - 1):
                i = min(i, N_WING - 1)
                add(Tw[i], Pw[k], 0, g)
            add(Lw[min(N_WING - 4 + k // 2, N_WING - 1)], Pw[k], 0, g)
        if side == "F":
            leg = idx["legF"]
            for a, b in ((0, 1), (1, 2), (2, 3), (2, 4), (2, 5)):
                add(leg[a], leg[b], 2, "legF")
            B = idx["body"]
            for i in range(N_BODY):
                add(B[i], B[(i + 1) % N_BODY], 0, "body")
                for s in (11, 16):
                    add(B[i], B[(i + s) % N_BODY], 0, "body")
            leg = idx["legN"]
            for a, b in ((0, 1), (1, 2), (2, 3), (2, 4), (2, 5)):
                add(leg[a], leg[b], 2, "legN")
            NL, NR = idx["neckL"], idx["neckR"]
            for i in range(N_NECK - 1):
                add(NL[i], NL[i + 1], 0, "neck")
                add(NR[i], NR[i + 1], 0, "neck")
            for i in range(N_NECK):
                for s in (3,):
                    if i + s < N_NECK:
                        add(NL[i], NR[i + s], 0, "neck")
                        add(NR[i], NL[i + s], 0, "neck")
            # neck root into the body
            for i in range(3):
                add(NL[i], B[2 + 2 * i], 0, "neck")
                add(NR[i], B[N_BODY - 4 + i], 0, "neck")
            HD = idx["head"]
            for i in range(N_HEAD):
                add(HD[i], HD[(i + 1) % N_HEAD], 0, "head")
                for s in (4, 6):
                    add(HD[i], HD[(i + s) % N_HEAD], 0, "head")
            add(NL[-1], HD[N_HEAD // 2], 0, "head")
            add(NR[-1], HD[N_HEAD // 2 + 2], 0, "head")
            PL = idx["plume"]
            add(HD[N_HEAD // 2 - 1], PL[0], 0, "plume")
            add(HD[N_HEAD // 2 + 1], PL[1], 0, "plume")
            add(HD[N_HEAD // 2], PL[1], 0, "plume")
            BU, BL = idx["beakU"], idx["beakL"]
            for i in range(6):
                add(BU[i], BU[i + 1], 2, "beak")
                add(BL[i], BL[i + 1], 2, "beak")
            for i in range(6):
                add(BU[i], BL[min(i + 2, 6)], 2, "beak")
                add(BL[i], BU[min(i + 2, 6)], 2, "beak")
            add(BU[0], BL[0], 2, "beak")
    return idx, n, ch


# ----------------------------------------------------------------------------------------------
# Timeline
# ----------------------------------------------------------------------------------------------
LIFT = 16.0          # frame where the downstroke tears it off the board
ARRIVE = 112.0       # frame where it reaches its glide spot beside the moon
PATH = np.array([[548, 1352], [520, 1040], [250, 930], [318, 690]], float)
MOON_C = np.array([742.0, 392.0])
POND_C = np.array([556.0, 1648.0])


def progress(f):
    x = np.clip((f - LIFT) / (ARRIVE - LIFT), 0, 1)
    # slow take-off, fast climb, soft arrival
    return x * x * (3 - 2 * x) * 0.85 + 0.15 * x ** 1.6


def flap(f):
    """Wing angle (rad) and hand lag."""
    period = 27.0
    if f < LIFT - 4:
        a = np.radians(64 + 6 * sstep(0, LIFT - 4, f))
        lag = np.radians(-8)
    else:
        ph = 2 * np.pi * (f - (LIFT - 4)) / period
        a_fl = np.radians(18 + 54 * np.cos(ph))
        lag_fl = np.radians(-30) * np.sin(ph) - np.radians(6)
        glide = sstep(ARRIVE - 18, ARRIVE + 10, f)
        a_gl = np.radians(16 + 7 * np.sin(2 * np.pi * (f - ARRIVE) / 60.0))
        a = lerp(a_fl, a_gl, glide)
        lag = lerp(lag_fl, np.radians(-14), glide)
    return a, lag


def pose_at(f):
    f = float(f)
    p = progress(f)
    crouch = 7 * sstep(4, LIFT - 2, f) * (1 - sstep(LIFT, LIFT + 6, f))
    pos = bez(PATH, p) + np.array([0, crouch])
    a, lag = flap(f)
    # body bobs opposite to the wing stroke
    fl = sstep(LIFT, LIFT + 10, f) * (1 - sstep(ARRIVE - 10, ARRIVE + 10, f))
    pos = pos + np.array([0, 9 * np.sin(a) * fl])
    pos = pos + np.array([0, 4 * np.sin(2 * np.pi * (f - ARRIVE) / 60.0) * sstep(ARRIVE - 10, ARRIVE + 10, f)])
    elev = sstep(LIFT - 1, ARRIVE, f)
    pose = dict(pos=pos, alpha=a, lag=lag,
                nb=sstep(LIFT - 2, LIFT + 34, f), lb=sstep(LIFT + 2, LIFT + 48, f),
                pitch=np.radians(lerp(27, 6, sstep(LIFT - 2, LIFT + 30, f))),
                scale=1.0 + 0.10 * elev, elev=elev)
    return pose


YAW, TILT = np.radians(-16), np.radians(17)


def project(pose, parts):
    out = {}
    cy, sy = np.cos(YAW), np.sin(YAW)
    ct, st = np.cos(TILT), np.sin(TILT)
    for k, P in parts.items():
        P = rotz(P, pose["pitch"])
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        x2 = cy * x + sy * z
        z2 = -sy * x + cy * z
        y3 = ct * y - st * z2
        out[k] = np.stack([pose["pos"][0] + pose["scale"] * x2, pose["pos"][1] - pose["scale"] * y3], -1)
    return out


HERON_IDX, HERON_N, HERON_CH = heron_topology()


def heron_nails(f):
    pose = pose_at(f)
    pr = project(pose, heron_local(pose))
    pts = np.concatenate([pr[p] for p in PART_ORDER], 0)
    return pts, pose


def wingtip(pts, side):
    return pts[HERON_IDX["wL" + side][-1]]


# ----------------------------------------------------------------------------------------------
# Static board pieces: pond rings, moon nails, trail
# ----------------------------------------------------------------------------------------------
def build_pond():
    rings = []
    for j in range(9):
        rx = 62 + 60 * j + 3 * j * j
        ry = rx * (0.24 + 0.004 * j)
        circ = 2 * np.pi * np.sqrt((rx * rx + ry * ry) / 2)
        N = int(max(16, circ / 15))
        th = np.linspace(0, 2 * np.pi, N, endpoint=False) + rng0.uniform(0, 1)
        jit = rng0.normal(0, 0.9, (N, 2))
        pts = POND_C + np.stack([rx * np.cos(th), ry * np.sin(th)], -1) + jit
        k = max(2, int(round(N * np.arccos(0.86) / np.pi)))
        chords = [(i, (i + k) % N) for i in range(N)]
        k2 = max(1, int(round(N * np.arccos(0.95) / np.pi)))
        chords += [(i, (i + k2) % N) for i in range(N)]
        # winding order: start at the front (bottom), go round both ways
        ang = (th - np.pi / 2) % (2 * np.pi)
        order = np.minimum(ang, 2 * np.pi - ang) / np.pi        # 0 front .. 1 back
        rings.append(dict(pts=pts, chords=chords, order=order, N=N))
    return rings


POND = build_pond()
# horizontal water lines (long threads between far nails)
WATER = []
for i, (yy, xa, xb) in enumerate([(1468, 70, 1010), (1500, 30, 690), (1530, 380, 1060), (1770, 20, 520),
                                  (1810, 600, 1070), (1850, 140, 940), (1440, 200, 900)]):
    WATER.append((np.array([xa, yy + rng0.normal(0, 3)]), np.array([xb, yy + rng0.normal(0, 3)])))

MOON_SEQ = np.load(__file__.rsplit("/", 1)[0] + "/work/moon_seq.npy") if True else None
_ang = np.linspace(0, 2 * np.pi, moonmod.N_NAILS, endpoint=False) - np.pi / 2
MOON_NAILS = MOON_C + moonmod.R_NAIL * np.stack([np.cos(_ang), np.sin(_ang)], -1)
MOON_T0, MOON_T1 = 100.0, 141.0
_nm = len(MOON_SEQ) - 1
MOON_TIMES = MOON_T0 + (MOON_T1 - MOON_T0) * (np.arange(_nm + 1) / _nm) ** 0.42


def build_trail():
    fs = np.linspace(LIFT + 4, ARRIVE - 4, 400)
    c = np.array([bez(PATH, progress(f)) for f in fs]) + np.array([-6, 26])
    seg = np.linalg.norm(np.diff(c, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    n = int(s[-1] / 25)
    ss = np.linspace(0, s[-1], n)
    pts = np.stack([np.interp(ss, s, c[:, 0]), np.interp(ss, s, c[:, 1])], -1)
    fcatch = np.interp(ss, s, fs) + 3.0
    d = np.gradient(pts, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    nrm = np.stack([-d[:, 1], d[:, 0]], -1)
    hw = 22 * (0.6 + 0.4 * np.sin(np.linspace(0, np.pi, n)))
    rowA = pts + nrm * hw[:, None]
    rowB = pts - nrm * hw[:, None]
    seqA = [rowA[i] if i % 2 == 0 else rowB[i] for i in range(n)]
    seqB = [rowB[i] if i % 2 == 0 else rowA[i] for i in range(n)]
    return np.array(seqA), np.array(seqB), fcatch, np.concatenate([rowA, rowB])


TRAIL_A, TRAIL_B, TRAIL_T, TRAIL_NAILS = build_trail()
NT = len(TRAIL_T)
UNW_T0, UNW_T1 = 94.0, 128.0
UNW_TIMES = UNW_T0 + (UNW_T1 - UNW_T0) * np.arange(NT) / NT   # release time of nail j
WING_UNW_T0, WING_UNW_T1 = LIFT + 6, ARRIVE - 6


# ----------------------------------------------------------------------------------------------
# Frame assembly
# ----------------------------------------------------------------------------------------------
class Lists:
    def __init__(self):
        self.seg, self.w, self.col, self.a, self.sag, self.h = [], [], [], [], [], []

    def add(self, p, q, w, col, a=1.0, sag=0.0, h=(5.0, 5.0)):
        self.seg.append((p[0], p[1], q[0], q[1]))
        self.w.append(w)
        self.col.append(col)
        self.a.append(a)
        self.sag.append(sag)
        self.h.append(h)

    def arrays(self):
        n = len(self.seg)
        if n == 0:
            return (np.zeros((0, 4)), np.zeros(0), np.zeros((0, 3)), np.zeros(0), np.zeros(0), np.zeros((0, 2)))
        return (np.array(self.seg, float), np.array(self.w, float), np.array(self.col, float),
                np.array(self.a, float), np.array(self.sag, float), np.array(self.h, float))


def taut_sag(p, q, k=1.0):
    L = np.hypot(*(q - p))
    return k * 1.2e-6 * L * L * abs((q - p)[0]) / (L + 1e-6) * 1.0 + 0.0


def frame_scene(f):
    """Return board threads, heron threads, nails, holes for frame time f (float)."""
    board = Lists()
    nails = []   # (x, y, r, metal(3), wraps, wrapcol(3), layer)  layer 0 board, 1 heron
    wraps = {}

    def bnail(key, p, r=2.5, metal=BRASS, col=WHITE):
        nails.append([p[0], p[1], r, metal, 0, col, 0, key])

    # ---- pond rings ----
    for j, ring in enumerate(POND):
        pts, N = ring["pts"], ring["N"]
        if j <= 3:
            t0 = -100
        else:
            t0 = LIFT + 4 + (j - 4) * 11
        dur = 26.0
        for ci, (a, b) in enumerate(ring["chords"]):
            o = ring["order"][a]
            fam = 0 if ci < N else 1
            tc = t0 + dur * (o + 0.12 * fam)
            prog = np.clip((f - tc) / 2.5, 0, 1)
            if prog <= 0:
                continue
            p, q = pts[a], pts[b]
            q2 = p + (q - p) * prog
            board.add(p, q2, 1.45 if fam == 0 else 1.25, BLUE * (1.0 if fam == 0 else 0.8),
                      sag=taut_sag(p, q) + (1 - prog) * 3, h=(4.0 + 2 * fam, 4.0 + 2 * fam))
        for i in range(N):
            bnail(("p", j, i), pts[i], 2.3, STEEL * 1.05, BLUE)
    for p, q in WATER:
        board.add(p, q, 1.3, BLUE * 1.15, sag=taut_sag(p, q), h=(7.0, 7.0))
        bnail(("w", p[0]), p, 2.3, STEEL * 1.05, BLUE)
        bnail(("w", q[0]), q, 2.3, STEEL * 1.05, BLUE)

    # ---- moon ----
    for i in range(len(MOON_NAILS)):
        bnail(("m", i), MOON_NAILS[i], 2.2, BRASS, WHITE)
    moon_active = []
    for i in range(len(MOON_SEQ) - 1):
        t = MOON_TIMES[i]
        if f < t:
            break
        gap = MOON_TIMES[i + 1] - t
        dur = max(0.5, gap * 1.6)
        prog = np.clip((f - t) / dur, 0, 1)
        p, q = MOON_NAILS[MOON_SEQ[i]], MOON_NAILS[MOON_SEQ[i + 1]]
        q2 = p + (q - p) * (prog if prog < 1 else 1)
        board.add(p, q2, 0.78, WHITE * 1.02, sag=taut_sag(p, q) + (1 - prog) * 2.5, h=(6.0, 6.0))
        if prog < 1:
            moon_active.append(q2)
    moon_anchor = None
    if f >= MOON_T0:
        k = np.searchsorted(MOON_TIMES, f) - 1
        k = int(np.clip(k, 0, len(MOON_SEQ) - 1))
        moon_anchor = MOON_NAILS[MOON_SEQ[k]] if not moon_active else moon_active[-1]

    # ---- heron ----
    pts, pose = heron_nails(f)
    elev = pose["elev"]
    hz = 6 + 70 * elev          # height above the board in shadow-offset px
    heron = Lists()
    nwing_fill = {"wingN": [], "wingF": []}
    for ci, (i, j, col, grp, key) in enumerate(HERON_CH):
        if key >= 0:
            nwing_fill[grp].append((key, ci))
    # wing fill chords unwind tip-first while it flies
    unw = {}
    for g, lst in nwing_fill.items():
        lst.sort(key=lambda x: -x[0])
        n_un = int(len(lst) * 0.55)
        for r, (key, ci) in enumerate(lst[:n_un]):
            tr = WING_UNW_T0 + (WING_UNW_T1 - WING_UNW_T0) * r / n_un
            unw[ci] = tr
    colmap = [WHITE, BLUE, OCHRE]
    far = HERON_IDX["wLF"][0]
    for ci, (i, j, col, grp, key) in enumerate(HERON_CH):
        p, q = pts[i], pts[j]
        c = colmap[col]
        if grp in ("wingF", "legF"):
            c = c * 0.78
        sag = 0.0
        if ci in unw:
            pr = np.clip((f - unw[ci]) / 3.0, 0, 1)
            if pr >= 1:
                continue
            if pr > 0:
                p = p + (q - p) * pr
                sag = 3 * np.sin(np.pi * pr)
        w = 1.5 if col == 0 else 1.35
        if grp == "plume":
            w = 1.1
        heron.add(p, q, w, c, sag=sag)
    hnails = []
    for k in range(HERON_N):
        part = [pn for pn in PART_ORDER if k in HERON_IDX[pn]][0]
        metal = BRASS
        r = 2.4
        if part == "eye":
            metal = np.array([0.03, 0.03, 0.03]); r = 3.4
        if part in ("wLF", "wTF", "wPF", "legF"):
            metal = BRASS * 0.75
        hnails.append([pts[k][0], pts[k][1], r * pose["scale"], metal, 3, WHITE if "beak" not in part and "leg" not in part else OCHRE, 1, ("h", k)])

    # ---- trail laid by the two wingtip threads, then reeled back up and wound into the moon ----
    tether = Lists()
    tips = {"A": wingtip(pts, "N"), "B": wingtip(pts, "F")}
    for name, seq in (("A", TRAIL_A), ("B", TRAIL_B)):
        caught = np.nonzero(TRAIL_T <= f)[0]
        if f < LIFT + 2:
            continue
        last = caught[-1] if len(caught) else -1
        # chords between consecutive caught nails, minus the released ones
        for j in range(0, last):
            rel = UNW_TIMES[j]
            p, q = seq[j], seq[j + 1]
            if f >= rel:
                pr = np.clip((f - rel) / 4.0, 0, 1)
                if pr >= 1:
                    continue
                p = p + (q - p) * pr
                board.add(p, q, 1.35, WHITE * 0.97, sag=4 * np.sin(np.pi * pr), h=(4.0, 4.0))
            else:
                board.add(p, q, 1.35, WHITE * 0.97, sag=taut_sag(p, q), h=(4.0, 4.0))
        for j in range(NT):
            bnail(("t" + name, j), seq[j], 2.2, BRASS, WHITE)
        tip = tips[name]
        if last >= 0 and f < UNW_TIMES[min(last, NT - 1)] + 4:
            anchor = seq[last]
            if f >= UNW_TIMES[last]:
                anchor = tip + (anchor - tip) * (1 - np.clip((f - UNW_TIMES[last]) / 4, 0, 1))
            tether.add(tip, anchor, 1.3, WHITE * 0.95, sag=2.0, h=(hz, 4.0))
        elif last < 0:
            tether.add(tip, seq[0], 1.3, WHITE * 0.95, sag=2.0, h=(hz, 4.0))
        if moon_anchor is not None and name == "A":
            tether.add(tip, moon_anchor, 1.2, WHITE, sag=1.0, h=(hz, 6.0))
        if moon_anchor is not None and name == "B" and f > MOON_T0 + 8:
            # far wing thread holds the very first moon nail
            tether.add(tip, MOON_NAILS[MOON_SEQ[0]], 1.2, WHITE * 0.85, sag=1.5, h=(hz, 6.0))

    # nail holes where the heron's nails were pulled out
    holes = None
    if elev > 0.003:
        p0, _ = heron_nails(0)
        holes = p0
    # wrap counts on board nails
    return dict(board=board, heron=heron, tether=tether, nails=nails, hnails=hnails, holes=holes,
                pose=pose, hz=hz)
