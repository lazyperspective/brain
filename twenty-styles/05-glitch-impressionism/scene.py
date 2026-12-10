"""Static geometry + lighting of the night station, ray-cast analytically with numpy.

Coordinates: x across the shed (right +), y up, z along the tracks (away from camera +).
Everything static is computed once and cached; per-frame code only adds flicker, steam,
horses and the glitch brushwork.
"""
import numpy as np

W, H = 1080, 1920
F = 900.0                      # focal length in px
CAM = np.array([3.2, 1.7, 0.0], np.float32)
YAW = np.radians(3.0)
PITCH = np.radians(12.0)

# shed
RAD = 24.0      # vault radius == half width
YC = 12.0       # springing height of the vault
ZEND = 190.0
RIB_DZ = 12.0
# tracks: centers; platforms are the gaps between
TRACKS = [-12.5, 0.0, 12.5]
TRACK_HW = 2.5
TRACK_Y = -1.1

# palette (linear-ish rgb)
NAVY = np.array([0.020, 0.032, 0.085], np.float32)
DEEP = np.array([0.008, 0.012, 0.035], np.float32)
ORANGE = np.array([1.00, 0.42, 0.10], np.float32)
AMBER = np.array([1.00, 0.62, 0.25], np.float32)
CREAM = np.array([1.00, 0.88, 0.70], np.float32)
MOON = np.array([0.55, 0.70, 1.00], np.float32)

LOCO_Z = 16.0
HEADLAMP = np.array([0.0, 3.25, LOCO_Z - 0.3], np.float32)


def cam_basis():
    cy, sy = np.cos(YAW), np.sin(YAW)
    cp, sp = np.cos(PITCH), np.sin(PITCH)
    fwd = np.array([sy * cp, sp, cy * cp], np.float32)
    right = np.array([cy, 0.0, -sy], np.float32)
    up = np.cross(fwd, right)
    up = up / np.linalg.norm(up)
    return fwd, right, up


FWD, RIGHT, UP = cam_basis()


def project(p):
    """world point(s) (...,3) -> screen x, y (px), depth along view."""
    p = np.asarray(p, np.float32) - CAM
    d = p @ FWD
    x = p @ RIGHT
    y = p @ UP
    return W / 2 + F * x / d, H / 2 - F * y / d, d


def rays():
    j = np.arange(W, dtype=np.float32) + 0.5 - W / 2
    i = H / 2 - (np.arange(H, dtype=np.float32) + 0.5)
    jj, ii = np.meshgrid(j, i)
    d = FWD[None, None] * F + RIGHT[None, None] * jj[..., None] + UP[None, None] * ii[..., None]
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    return d.astype(np.float32)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def hash2(a, b):
    """cheap deterministic hash of integer arrays -> [0,1)"""
    a = np.asarray(a, np.int64)
    b = np.asarray(b, np.int64)
    h = (a * 374761393 + b * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float32) / float(0x1000000)


def box_hit(O, D, lo, hi):
    """slab test; returns t (inf if miss) and face normal axis index/sign."""
    inv = 1.0 / np.where(np.abs(D) < 1e-6, 1e-6, D)
    t1 = (lo[None, None] - O) * inv
    t2 = (hi[None, None] - O) * inv
    tmin = np.minimum(t1, t2)
    tmax = np.maximum(t1, t2)
    tn = tmin.max(-1)
    tf = tmax.min(-1)
    hit = (tf >= tn) & (tn > 0)
    axis = tmin.argmax(-1)
    return np.where(hit, tn, np.inf).astype(np.float32), axis


def build_static():
    D = rays()
    O = CAM[None, None]
    Dx, Dy, Dz = D[..., 0], D[..., 1], D[..., 2]
    shape = Dx.shape
    tbest = np.full(shape, np.inf, np.float32)
    mat = np.zeros(shape, np.int8)
    col = np.zeros(shape + (3,), np.float32)      # albedo-ish / emissive base
    emis = np.zeros(shape + (3,), np.float32)
    nrm = np.zeros(shape + (3,), np.float32)

    def put(mask, t, m):
        nonlocal tbest
        mask = mask & (t < tbest) & (t > 0)
        tbest = np.where(mask, t, tbest)
        mat[mask] = m
        return mask

    # ---------------- roof vault + walls
    ox, oy = CAM[0], CAM[1] - YC
    a = Dx * Dx + Dy * Dy
    b = 2 * (ox * Dx + oy * Dy)
    c = ox * ox + oy * oy - RAD * RAD
    tr = (-b + np.sqrt(np.maximum(b * b - 4 * a * c, 0))) / (2 * a + 1e-9)
    P = O + D * tr[..., None]
    roof = P[..., 1] >= YC
    tw = (np.sign(Dx) * RAD - CAM[0]) / np.where(np.abs(Dx) < 1e-6, 1e-6, Dx)
    t_shell = np.where(roof, tr, tw)
    m = put(np.ones(shape, bool), t_shell, 1)
    mat[m & ~roof] = 3

    # ---------------- floor: platforms + track beds
    t0 = (0.0 - CAM[1]) / np.minimum(Dy, -1e-6)
    P0 = O + D * t0[..., None]
    in_track = np.zeros(shape, bool)
    for tc in TRACKS:
        in_track |= np.abs(P0[..., 0] - tc) < TRACK_HW
    down = Dy < 0
    put(down & ~in_track, t0, 4)
    t1 = (TRACK_Y - CAM[1]) / np.minimum(Dy, -1e-6)
    P1 = O + D * t1[..., None]
    in_track1 = np.zeros(shape, bool)
    for tc in TRACKS:
        in_track1 |= np.abs(P1[..., 0] - tc) < TRACK_HW
    put(down & in_track & in_track1, t1, 5)
    # platform edge faces
    for tc in TRACKS:
        for s in (-1, 1):
            xe = tc + s * TRACK_HW
            te = (xe - CAM[0]) / np.where(np.abs(Dx) < 1e-6, 1e-6, Dx)
            Pe = O + D * te[..., None]
            ok = down & in_track & ~in_track1 & (Pe[..., 1] < 0) & (Pe[..., 1] > TRACK_Y)
            ok &= (np.abs(P0[..., 0] - tc) < TRACK_HW)
            put(ok, te, 6)

    # ---------------- end screen
    tz = (ZEND - CAM[2]) / np.maximum(Dz, 1e-6)
    put(np.ones(shape, bool), tz, 7)

    # ---------------- trains: loco on track 0 (x=0), a standing train on track -12.5
    boxes = []
    # loco: boiler as a box-ish cylinder approximated by box for side, front disc separately
    boxes.append(("frame", np.array([-1.45, -0.6, LOCO_Z - 0.6]), np.array([1.45, 0.95, LOCO_Z + 14]), 11))
    boxes.append(("chimney", np.array([-0.32, 3.0, LOCO_Z + 0.9]), np.array([0.32, 4.1, LOCO_Z + 1.6]), 10))
    boxes.append(("dome", np.array([-0.5, 3.0, LOCO_Z + 4.5]), np.array([0.5, 3.6, LOCO_Z + 5.6]), 10))
    boxes.append(("cab", np.array([-1.5, 0.95, LOCO_Z + 8.5]), np.array([1.5, 4.2, LOCO_Z + 11.5]), 12))
    boxes.append(("tender", np.array([-1.5, -0.3, LOCO_Z + 12]), np.array([1.5, 3.2, LOCO_Z + 18]), 11))
    z = LOCO_Z + 18.8
    while z < ZEND - 5:
        boxes.append(("car", np.array([-1.5, -0.4, z]), np.array([1.5, 3.4, z + 19.0]), 13))
        z += 19.8
    z = 18.0
    while z < ZEND - 5:
        boxes.append(("car2", np.array([-12.5 - 1.5, -0.4, z]), np.array([-12.5 + 1.5, 3.4, z + 19.0]), 14))
        z += 19.8
    for name, lo, hi, mid in boxes:
        t, axis = box_hit(O, D, lo.astype(np.float32), hi.astype(np.float32))
        mm = put(np.isfinite(t), t, mid)
        nrm[mm] = 0
        ax = axis[mm]
        sgn = -np.sign(D[mm][np.arange(ax.size), ax])
        nn = np.zeros((ax.size, 3), np.float32)
        nn[np.arange(ax.size), ax] = sgn
        nrm[mm] = nn
    # boiler: cylinder along z
    bx, by = CAM[0] - 0.0, CAM[1] - 2.0
    a2 = Dx * Dx + Dy * Dy
    b2 = 2 * (bx * Dx + by * Dy)
    c2 = bx * bx + by * by - 1.05 ** 2
    disc = b2 * b2 - 4 * a2 * c2
    tb = (-b2 - np.sqrt(np.maximum(disc, 0))) / (2 * a2 + 1e-9)
    Pb = O + D * tb[..., None]
    okb = (disc > 0) & (Pb[..., 2] > LOCO_Z + 0.3) & (Pb[..., 2] < LOCO_Z + 8.5)
    mm = put(okb, tb, 10)
    nb = np.stack([Pb[..., 0], Pb[..., 1] - 2.0, 0 * tb], -1) / 1.05
    nrm[mm] = nb[mm]
    # smokebox front disc
    tf = (LOCO_Z + 0.35 - CAM[2]) / np.maximum(Dz, 1e-6)
    Pf = O + D * tf[..., None]
    rr = np.hypot(Pf[..., 0], Pf[..., 1] - 2.0)
    mm = put(rr < 1.15, tf, 15)
    nrm[mm] = (0, 0, -1)

    # ---------------- roof trusses (iron), drawn as planes of lattice at each rib
    truss_t = np.full(shape, np.inf, np.float32)
    truss_lit = np.zeros(shape, np.float32)
    for k in range(1, int(ZEND / RIB_DZ) + 1):
        zk = k * RIB_DZ - 4.0
        tk = (zk - CAM[2]) / np.maximum(Dz, 1e-6)
        Pk = O + D * tk[..., None]
        dx, dy = Pk[..., 0], Pk[..., 1] - YC
        r = np.hypot(dx, np.maximum(dy, 0))
        depth = 1.5
        # vault part
        inv = (dy > 0) & (r < RAD) & (r > RAD - depth)
        # wall column part
        colm = (dy <= 0) & (np.abs(dx) > RAD - depth) & (np.abs(dx) < RAD) & (Pk[..., 1] > 0)
        s = np.where(dy > 0, np.arctan2(dx, dy) * RAD, np.sign(dx) * (np.pi / 2 * RAD - dy))
        rd = np.where(dy > 0, RAD - r, RAD - np.abs(dx))
        chord = (rd < 0.22) | ((rd > depth - 0.25) & (rd < depth))
        ph = (s / 1.3)
        zig1 = np.abs(((ph + rd / 1.3) % 1.0) - 0.5) < 0.07
        zig2 = np.abs(((ph - rd / 1.3) % 1.0) - 0.5) < 0.07
        lat = (inv | colm) & (chord | zig1 | zig2)
        sel = lat & (tk < truss_t) & (tk > 0)
        truss_t = np.where(sel, tk, truss_t)
        truss_lit = np.where(sel, np.where(rd > depth - 0.25, 1.0, 0.45), truss_lit)
    mm = put(np.isfinite(truss_t), truss_t, 2)

    P = O + D * np.where(np.isfinite(tbest), tbest, 400)[..., None]
    return dict(D=D, t=np.where(np.isfinite(tbest), tbest, 400).astype(np.float32), mat=mat, P=P.astype(np.float32),
                nrm=nrm, truss_lit=truss_lit)


LAMPS = []
for zl in np.arange(8.0, 180.0, 18.0):
    for xl in (-6.25, 6.25, -19.5, 19.5):
        LAMPS.append((xl, 7.2, float(zl)))
LAMPS = np.array(LAMPS, np.float32)


def shade_static(g):
    """returns dict of layers: base (lit by ambient + lamps), head (headlamp light), reflect mask etc."""
    D, P, mat, nrm, t = g["D"], g["P"], g["mat"], g["nrm"], g["t"]
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    shape = mat.shape
    alb = np.zeros(shape + (3,), np.float32)
    emis = np.zeros(shape + (3,), np.float32)
    N = nrm.copy()
    wet = np.zeros(shape, np.float32)

    # roof glass: navy panes, bars, faint orange reflections
    m = mat == 1
    th = np.arctan2(x - 0, y - YC) * RAD
    bar = (np.abs(((th / 1.6) % 1) - 0.5) > 0.46) | (np.abs(((z / 3.0) % 1) - 0.5) > 0.47)
    pane = hash2(np.floor(th / 1.6), np.floor(z / 3.0))
    glass = NAVY * (0.18 + 0.32 * pane[..., None])
    glass = glass + (pane[..., None] > 0.97) * np.array([0.012, 0.016, 0.035], np.float32)  # a few moonlit panes
    emis[m] = np.where(bar[m][:, None], DEEP * 0.5, glass[m])
    N[m] = 0
    # walls: dark brick with arcade of lit windows (offices) low down
    m = mat == 3
    wz = z
    arch = (np.abs(((wz / 6.0) % 1) - 0.5) < 0.3) & (y > 1.0) & (y < 5.5)
    lit = hash2(np.floor(wz / 6.0), np.sign(x).astype(np.int64) + 7) > 0.45
    alb[m] = np.array([0.10, 0.07, 0.06], np.float32)
    emis[m & arch & lit] = AMBER * 0.35
    emis[m & arch & ~lit] = DEEP
    N[m] = np.stack([-np.sign(x), 0 * x, 0 * x], -1)[m]
    # platforms: wet stone flags with light coping edge
    m = mat == 4
    flag = hash2(np.floor(x / 0.55), np.floor(z / 0.8))
    joint = (np.abs(((x / 0.55) % 1) - 0.5) > 0.46) | (np.abs(((z / 0.8) % 1) - 0.5) > 0.46)
    distedge = np.full(shape, 99.0, np.float32)
    for tc in TRACKS:
        distedge = np.minimum(distedge, np.abs(np.abs(x - tc) - TRACK_HW))
    coping = distedge < 0.45
    base = 0.06 + 0.02 * flag
    base = np.where(joint, base * 0.93, base)
    base = np.where(coping, 0.30, base)
    alb[m] = (np.array([0.55, 0.55, 0.62], np.float32) * base[..., None])[m]
    wet[m] = (0.55 + 0.35 * hash2(np.floor(x / 2.3), np.floor(z / 3.1)))[m]
    N[m] = (0, 1, 0)
    # track bed: ballast, sleepers, rails (rails are mirror-like)
    m = mat == 5
    alb[m] = (0.035 + 0.02 * hash2(np.floor(x * 9), np.floor(z * 9)))[m][:, None] * np.array([1, 0.95, 0.9], np.float32)
    rail = np.zeros(shape, bool)
    for tc in TRACKS:
        for s in (-0.72, 0.72):
            rail |= np.abs(x - (tc + s)) < 0.045 + 0.0012 * t
    sleeper = np.abs(((z / 0.68) % 1) - 0.5) < 0.17
    alb[m & sleeper] = np.array([0.06, 0.045, 0.035], np.float32)
    alb[m & rail] = np.array([0.25, 0.25, 0.28], np.float32)
    wet[m & rail] = 0.6
    wet[m & ~rail] = 0.15
    N[m] = (0, 1, 0)
    m = mat == 6
    alb[m] = np.array([0.08, 0.07, 0.07], np.float32)
    N[m] = np.stack([-np.sign(D[..., 0]), 0 * x, 0 * x], -1)[m]
    # end screen: open lower arch with night sky + signal lamps, glazed fan above
    m = mat == 7
    r = np.hypot(x, y - YC)
    ang = np.arctan2(x, y - YC)
    sky = NAVY * 1.6 + np.array([0.02, 0.025, 0.05], np.float32) * smooth(30, 0, y)[..., None]
    fan = (y > YC) & (r < RAD)
    mull = (np.abs(((ang / 0.13) % 1) - 0.5) > 0.42) | (np.abs(((r / 4.0) % 1) - 0.5) > 0.44)
    e = np.where(fan[..., None] & mull[..., None], DEEP, sky)
    e = np.where((np.abs(x) > RAD)[..., None], DEEP, e)
    emis[m] = e[m]
    # trains
    for mid, c in ((10, (0.07, 0.06, 0.06)), (11, (0.04, 0.03, 0.03)), (12, (0.05, 0.04, 0.035)),
                   (13, (0.05, 0.03, 0.035)), (14, (0.04, 0.03, 0.03)), (15, (0.05, 0.045, 0.05))):
        alb[mat == mid] = c
    m = mat == 15
    rr = np.hypot(x, y - 2.0)
    ring = (rr > 0.95) & (rr < 1.1) & (y > 2.3)
    emis[m & ring] = AMBER * 0.05
    emis[m & (np.hypot(x, y - 2.0) < 0.12)] = AMBER * 0.15

    # carriage windows lit warm
    for mid in (13, 14):
        m = mat == mid
        side = np.abs(N[..., 0]) > 0.5
        wz = (z - (LOCO_Z + 18.8)) % 19.8 if mid == 13 else (z - 18.0) % 19.8
        win = (np.abs(((wz / 2.2) % 1) - 0.5) < 0.30) & (y > 1.1) & (y < 2.4) & (wz > 1.0) & (wz < 18)
        lit = hash2(np.floor(wz / 2.2), np.floor(z / 19.8) + mid) > 0.18
        emis[m & side & win & lit] = AMBER * 0.55
        emis[m & side & win & ~lit] = np.array([0.03, 0.02, 0.015], np.float32)
    # trusses: dark iron
    m = mat == 2
    alb[m] = np.array([0.03, 0.025, 0.025], np.float32)

    # ----- lighting
    lightc = np.zeros(shape + (3,), np.float32)
    # ambient: cool sky fill from above
    amb = 0.04 + 0.05 * np.clip(N[..., 1], 0, 1)
    lightc += amb[..., None] * MOON[None, None] * 0.6
    # hanging lamps (amber), cheap: distance falloff * lambert
    for L in LAMPS:
        v = L[None, None] - P
        d2 = (v * v).sum(-1) + 0.5
        lam = np.clip((N * v).sum(-1) / np.sqrt(d2), 0, 1)
        lam = np.where((N * N).sum(-1) < 0.5, 0.3, lam)
        lightc += (AMBER * 1.4)[None, None] * (lam / d2)[..., None]
    # headlamp: strong cone toward -z
    v = HEADLAMP[None, None] - P
    d2 = (v * v).sum(-1) + 0.3
    dirn = -v / np.sqrt(d2)[..., None]
    cone = smooth(0.55, 0.97, -dirn[..., 2])
    lam = np.clip((N * v).sum(-1) / np.sqrt(d2), 0, 1)
    lam = np.where((N * N).sum(-1) < 0.5, 0.3, lam)
    head = (lam * cone / d2 * 260.0)
    head = np.where(P[..., 2] > HEADLAMP[2], 0, head)

    lit = alb * lightc + emis
    headl = alb * (head[..., None] * np.array([1.0, 0.55, 0.22], np.float32))
    # trusses rim-lit from the headlamp glow when near the loco
    m = mat == 2
    rim = g["truss_lit"] * np.exp(-np.hypot(P[..., 0], P[..., 2] - LOCO_Z) / 30.0)
    headl[m] += (ORANGE * 0.06)[None] * rim[m][:, None]
    return dict(lit=lit, head=headl, wet=wet, alb=alb)
