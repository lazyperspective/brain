"""ocean.py -- THE OCEAN (21 to 28 s): a tropical beach at night, the waves breaking in living blue light.

The desert's sand is still streaming past the lens when it turns to spray; we are skimming the wet sand of a beach,
looking out at the surf.  Plankton in the water light up where it is stirred, so the waves are dark until they break,
and then their crests flare electric blue, the light peeling along each crest from where the sandbar first trips
it.  Everything is this file:

  the waves     moving glyph sheets, rows of code laid along each wave's profile: they rise over the bar, steepen,
                curl and break; the breaking crest and the turbulent foam behind it emit light, and the spent wave
                runs up the sand as a thin glowing sheet and sinks into it
  the light     the glowing glyphs, grouped into clusters, light the beach (light.irradiance) and the sea mist; the
                wet sand and the sea mirror them (the water mirror, with a glossy wet-sand surface map)
  the beach     rows of code lying on the sand, lit only by the surf
  the palms     black against the stars, leaning over the sand
  the spray     at the end a wave breaks over the lens, and its blue spray becomes the city's rain
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, noise as N, compose as C, forms as Fm
from ..engine.camera import Camera
from . import water, sky

BIO = S.lin("#1fb8ff")                               # the plankton's light: electric blue
BIO2 = S.lin("#6af2ff")                              # its hottest, almost white-cyan
SAND = S.lin("#b8b4a8")
SKY_TOP, SKY_BOT = S.lin("#01030c"), S.lin("#061636")
HORIZON = (0.47, 0.14, S.lin("#0e3c72") * 0.9)        # the last blue of the sky above the sea, behind the palms
FILL = S.lin("#4d6dff") / S.lin("#4d6dff").mean()
LOOK = dict(exposure=2.1, halation=0.08, streaks=0.04)
DENS = (0.0015, 5.0, 0.00004, 400.0)
SPEED, GAP, NWAVES = 3.6, 9.5, 10
EM = 0.085


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def camera(u):
    into = N.sss(u, 6.3, 7.6)
    x = 10.0 - 2.6 * u                                              # tracking along the shore, the surf beside us
    z = -3.6 + 0.15 * u + 6.0 * into
    y = 0.85 + 0.05 * np.sin(u * 1.3) + 0.6 * into
    pitch = -12.0 * (1 - N.sss(u, 0.0, 1.2)) - 5.0 + 8.0 * into
    yaw = -54.0 + 8.0 * N.sss(u, 1.0, 6.0) + 10.0 * into
    return Camera(np.array([x, float(y), float(z)]), float(yaw), float(pitch), 0.0, 820.0)


def cams(u):
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera(u), camera(u - dt), camera(u + dt)


def ground(x, z):
    """the beach: dry sand rising gently behind us, wet sand to the waterline at z = 0, then the sea floor"""
    return np.where(z < 0, -0.045 * z, -0.03 * z)


def point(x, z):
    """the sandy point the palms stand on, running out into the sea ahead and to the left"""
    return N.ss(1.0 - np.hypot((x + 34.0) / 11.0, (z - 2.0) / 7.0), 0.0, 0.4)


def wet(x, z):
    """the mirror's surface map: sea and glossy wet sand reflect, dry sand does not"""
    sea = N.ss(z, -0.5, 0.5)
    damp = N.ss(z, -6.5, -2.0)
    dry = np.maximum(np.where(z < -7.0, 1.0, 0.0), point(x, z))
    return (0.15 + 0.85 * np.maximum(sea, 0.9 * damp)) * (1 - dry), 0.15 * (1 - sea), 1.0


def breaks_at(x):
    """the sandbar trips each wave at a distance from the shore that varies along the beach"""
    return 6.5 + 2.0 * np.sin(x / 11.0 + 0.7) + 1.2 * np.sin(x / 4.7)


def wave_state(j, u):
    """the crest's distance from the shore (m) for wave j at time u (waves come in every GAP / SPEED seconds)"""
    return 46.3 - SPEED * u + GAP * j


def wave_glyphs(u, cam, A):
    """all the waves' glyphs: positions, orientation, emission (the light) and albedo"""
    P_all, U_all, V_all, E_all, J_all, LF_all = [], [], [], [], [], []
    c = np.asarray(cam.pos)
    tp, _ = material.tape("world/ocean.py", A)
    for j in range(-6, NWAVES):
        d0 = wave_state(j, u)
        if d0 < -2.8 or d0 > 70.0: continue
        life = float(N.ss(d0, -2.8, -1.0) * (1 - N.ss(d0, 58.0, 70.0)))      # waves fade in far out and sink away: no pops
        dist = max(np.hypot(d0 - c[2], 6.0), 4.0)
        half = 0.75 * dist + 8.0
        adv = 0.6 * EM
        xs = np.arange(np.floor((c[0] - half) / adv), np.ceil((c[0] + half) / adv)) * adv
        db = breaks_at(xs)
        brk = N.ss(db - d0, 0.0, 2.5)                                     # 0 before the bar, 1 once broken
        spent = N.ss(-d0, -2.5, 1.5)                                       # running up the sand
        A_ = (0.45 + 2.3 * N.ss(d0, 34.0, 7.0)) * (1 - 0.72 * brk) * (1 - 0.85 * spent)
        # rows along the profile, from the back of the wave (q > 0) over the crest to its face (q < 0)
        qs = np.arange(-2.2, 6.0, S.LINE * EM)
        Q, X = np.meshgrid(qs, xs, indexing="ij"); Q, X = Q.ravel(), X.ravel()
        Ab = np.tile(A_, len(qs)) * max(life, 1e-3); Br = np.tile(brk, len(qs)); Sp = float(spent)
        w = np.where(Q < 0, 0.9 * (1 - 0.45 * Br) + 0.25, 3.8)
        y = Ab * np.exp(-(Q / w) ** 2)
        lip = Br * (1 - Sp) * 2.2 * Ab * (y / np.maximum(Ab, 1e-6)) ** 3 * np.exp(-np.tile(np.clip(db - d0, 0, None), len(qs)) / 4.0)  # the lip curls over
        z = d0 + Q - lip
        P = np.stack([X, y, z], -1)
        # the surface tangent down the profile, for the glyphs' orientation
        dy = np.gradient(y.reshape(len(qs), -1), axis=0).ravel(); dz = np.full(len(y), S.LINE * EM)
        V = np.stack([0 * y, -dy, -dz], -1); V /= np.linalg.norm(V, axis=1, keepdims=True)
        U = np.broadcast_to([1.0, 0.0, 0.0], P.shape)
        # light: the crest where it breaks, the foam on the face behind it, the spent sheet on the sand
        crest = np.exp(-((y - Ab) / (0.28 * Ab + 0.05)) ** 2) * np.exp(-(Q / 1.4) ** 2)
        turb = np.clip(0.5 + 1.4 * N.vnoise3(X / 0.9, Q / 0.5 + j * 7.0, np.full(len(X), u * 2.2), 1601 + j), 0, 1) ** 2
        face = N.ss(-Q, -0.3, 0.6) * N.ss(y, 0.02, 0.15)
        since = np.clip(np.tile(db, len(qs)) - d0, 0, None)                 # metres travelled since breaking
        glow = Br * (3.6 * crest * np.exp(-since / 8.0) + 2.0 * turb * (face + 0.6 * crest) * np.exp(-since / 30.0))
        glow = glow + Sp * turb * 0.7 * N.ss(Q, -2.0, 0.5) * (1 - N.ss(-d0, 2.0, 5.0))
        glow = glow + 0.5 * turb * crest * N.ss(d0, 40.0, 12.0)                 # the sea's sparkle as each wave steepens
        glow = glow * N.ss(np.hypot(X - c[0], z - c[2]), 1.0, 2.5) * life   # the surf never quite reaches the lens
        glow = glow * (1 - np.tile(point(xs, np.full(len(xs), d0)), len(qs)))   # waves wrap round the point
        keep = (glow > 0.004) | (y > 0.03)
        k = np.nonzero(keep)[0]
        P_all.append(P[k]); U_all.append(U[k]); V_all.append(V[k]); E_all.append(glow[k]); J_all.append(np.full(len(k), j))
        LF_all.append(np.full(len(k), life))
    P = np.concatenate(P_all); U = np.concatenate(U_all); V = np.concatenate(V_all); E = np.concatenate(E_all); J = np.concatenate(J_all)
    hot = np.clip(E - 1.2, 0, None)
    col = BIO[None] * E[:, None] * 5.0 + BIO2[None] * hot[:, None] * 4.0 + np.array([0.0008, 0.0012, 0.0025])[None]
    cid = tp[(np.round(P[:, 0] / (0.6 * EM)).astype(np.int64) * 3 + J * 7717 + np.round(P[:, 2] * 4).astype(np.int64) * 131) % len(tp)]
    cid = np.where(cid < 0, tp[(np.arange(len(cid)) * 7) % len(tp)], cid)
    cid = np.where(cid < 0, 40, cid)
    LF = np.concatenate(LF_all)
    g = R.Glyphs(P, np.full(len(P), EM), col.astype(np.float32), (np.clip(0.35 + E * 2, 0, 1) * LF).astype(np.float32),
                 np.clip(0.3 + 0.5 * E, 0, 1), cid, mode=2, u=U, v=V, vel=np.broadcast_to([0.0, 0.0, -SPEED], P.shape))
    return g, E, J


def clusters(g, E, J):
    """the waves' light as point lights: binned by wave and by 3 m along the beach"""
    key = J * 1000 + np.floor(g.pos[:, 0] / 3.0).astype(np.int64)
    uk, inv = np.unique(key, return_inverse=True)
    w = g.color.mean(1) * EM * EM * 0.3
    tot = np.bincount(inv, w)
    ok = tot > 1e-6
    P = np.stack([np.bincount(inv, g.pos[:, d] * w) for d in range(3)], -1) / np.maximum(tot, 1e-12)[:, None]
    Phi = np.stack([np.bincount(inv, g.color[:, d] * EM * EM * 0.3) for d in range(3)], -1) * 40.0
    return P[ok], Phi[ok]


@functools.lru_cache(maxsize=1)
def sand_slots():
    """rows of code lying on the beach: finer near the camera's line, coarser away from it"""
    rows, z = [], -16.0
    while z < 0.6:
        em = 0.018 + 0.010 * abs(z + 3.2) ** 1.3
        rows.append((z, em)); z += S.LINE * em
    P, Em = [], []
    for z, em in rows:
        half = 4.0 + 1.6 * abs(z + 3.2)
        xs = np.arange(-45.0 - half, 25.0 + half, 0.6 * em)
        P.append(np.stack([xs, -0.045 * z * np.ones(len(xs)), np.full(len(xs), z)], -1)); Em.append(np.full(len(xs), em))
    return np.concatenate(P), np.concatenate(Em)


def sand_glyphs(u, cam, A, LP, LPhi):
    P, em = sand_slots()
    c = np.asarray(cam.pos)
    near = np.abs(P[:, 0] - c[0]) < (8.0 + 1.6 * np.abs(P[:, 2] - c[2]))
    P, em = P[near], em[near]
    up = np.broadcast_to([0.0, 1.0, 0.0], P.shape)
    E = Fm.irradiance(P, up, LP, LPhi)
    damp = N.ss(P[:, 2], -6.5, -2.0)
    rad = SAND[None] * (0.55 - 0.35 * damp[:, None]) * (E + 0.16 * FILL[None]) / np.pi
    ch, _ = material.stream("world/ocean.py", A)
    k = np.nonzero(near)[0]
    return R.Glyphs(P, em, (rad * 3.0).astype(np.float32), (1 - 0.6 * damp).astype(np.float32), np.full(len(P), 0.4),
                    ch[k % len(ch)], mode=2, u=np.broadcast_to([1.0, 0, 0], P.shape), v=np.broadcast_to([0, 0, -1.0], P.shape))


@functools.lru_cache(maxsize=1)
def palm_slots():
    """three palms on the left, leaning over the beach: trunks and fronds as glyph silhouettes"""
    P = []
    # on a sandy point running out into the sea ahead of us, leaning over the water
    for k, (base, crown) in enumerate((((-30.0, 0.6, 2.0), (-27.0, 7.4, 6.5)), ((-34.0, 0.6, 0.0), (-31.5, 8.6, 3.0)),
                                       ((-38.0, 0.6, 3.5), (-36.0, 6.6, 8.0)), ((-42.0, 0.6, 1.0), (-41.0, 9.0, 4.5)))):
        base, crown = np.array(base), np.array(crown)
        t = np.linspace(0, 1, 160)[:, None]
        mid = np.array([base[0], crown[1] * 0.75, base[2]])                      # a coconut palm's long curve
        curve = (1 - t) ** 2 * base + 2 * t * (1 - t) * mid + t ** 2 * crown
        for dx in (-0.09, 0.0, 0.09):
            P.append(curve + np.array([dx, 0.0, 0.0]))
        top = crown
        for f in range(9):
            a = 2 * np.pi * f / 9 + k
            s = np.arange(0, 3.2, 0.07)
            fx = top[0] + np.cos(a) * s; fy = top[1] + 0.6 * s - 0.28 * s ** 2; fz = top[2] + np.sin(a) * s * 0.6
            for wv in np.linspace(-0.25, 0.25, 5):
                P.append(np.stack([fx + wv * np.sin(a) * (1 - s / 3.2), fy + wv * 0.3 * (1 - s / 3.2), fz], -1))
    return np.concatenate(P)


def palm_glyphs(u, A):
    P = palm_slots()
    w = np.clip(P[:, 1] - 5.5, 0, None)
    sway = (0.18 * np.sin(u * 1.3 + P[:, 0] * 0.4) + 0.06 * np.sin(u * 3.7 + P[:, 2] * 2.0)) * w / 3
    Q = P + np.stack([sway, -0.25 * np.abs(sway), 0.5 * sway], -1)
    ch, _ = material.stream("world/ocean.py", A)
    col = np.broadcast_to(np.array([0.0006, 0.0010, 0.0025], np.float32), Q.shape)
    return R.Glyphs(Q, np.full(len(Q), 0.12), col, np.ones(len(Q), np.float32), np.full(len(Q), 0.9), ch[(np.arange(len(Q)) * 5) % len(ch)])


def spray(u, cam, A, amount, colour=BIO):
    """spray flying past the lens: at the start the desert's sand turning to water, at the end a wave over us"""
    if amount <= 0: return None
    n = 900; B = cam.basis(); c = np.asarray(cam.pos)
    dirn = np.stack([N.rand(n, 1611) - 0.5, N.rand(n, 1612) - 0.5, 0.15 + N.rand(n, 1613)], -1)
    life = np.mod(u * (0.6 + 0.8 * N.rand(n, 1614)) + N.rand(n, 1615), 1.0)
    depth = 0.25 + 4.5 * life
    rel = dirn[:, :2] * depth[:, None] * 1.6
    P = c[None] + B[0][None] * rel[:, :1] + B[1][None] * rel[:, 1:2] + B[2][None] * (5.0 - depth)[:, None]
    keep = N.rand(n, 1616) < amount
    ch, _ = material.stream("world/ocean.py", A)
    b = (0.4 + 1.2 * N.rand(n, 1617)) * np.sin(np.pi * life)
    col = colour[None] * b[:, None] * 1.4
    vel = -B[2][None] * 8.0 + B[0][None] * rel[:, :1] * 2 + B[1][None] * rel[:, 1:2] * 2
    return R.Glyphs(P[keep], np.full(keep.sum(), 0.02), col[keep].astype(np.float32), np.ones(keep.sum(), np.float32),
                    np.full(keep.sum(), 0.5), ch[np.nonzero(keep)[0] % len(ch)], vel=vel[keep])


MOON = np.array([np.sin(np.radians(-48.0)), np.sin(np.radians(5.0)), np.cos(np.radians(-48.0))])   # low over the sea


def moon_glyphs(A):
    """a low, waning moon over the sea: its glint path is the mirror's work"""
    em = 2.2e4; R_ = 1.0e6 * np.tan(np.radians(2.0))
    xs = np.arange(-R_, R_, 0.5 * em); X, Y = np.meshgrid(xs, xs); X, Y = X.ravel(), Y.ravel()
    r = np.hypot(X, Y) / R_; k = r < 1
    right = np.cross([0, 1.0, 0], MOON); right /= np.linalg.norm(right); up = np.cross(MOON, right)
    P = MOON[None] * 1e6 + X[k, None] * right[None] + Y[k, None] * up[None]
    lit = np.clip((X[k] / R_) * 0.8 + 0.55, 0, 1)                       # a waning gibbous: the shadow side dark
    col = S.lin("#dfe6ff")[None] * (3.0 * lit * (1 - 0.3 * r[k] ** 2))[:, None]
    ch, _ = material.stream("world/ocean.py", A)
    return R.Glyphs(P, np.full(k.sum(), em), col.astype(np.float32), np.ones(k.sum(), np.float32), np.full(k.sum(), 0.9), ch[np.arange(k.sum()) % len(ch)])


def foam_glyphs(u, cam, A):
    """foam left behind each breaking wave: a lace of light on the water that spreads and fades, and the swash
    running up the sand and draining back in glowing lace"""
    c = np.asarray(cam.pos); em = 0.07
    X, Z = np.meshgrid(np.arange(c[0] - 28.0, c[0] + 16.0, 0.6 * em * 1.6), np.arange(-3.2, 16.0, 1.1 * em * 1.6))
    X, Z = X.ravel(), Z.ravel()
    lace = 1 - N.ss(np.abs(N.vnoise3(X / 0.9, Z / 0.9, np.full(len(X), u * 0.6), 1621) + 0.5 * N.vnoise2(X / 0.35, Z / 0.35, 1622)), 0.03, 0.16)
    b = np.zeros(len(X))
    for j in range(-6, NWAVES):
        d0 = wave_state(j, u)
        db = breaks_at(X)
        broken = d0 < db
        # behind the bore: foam left on the water, aging from the moment the bore passed
        age = (Z - d0) / SPEED
        sheet = broken * (Z > d0) * (Z < db) * np.exp(-np.clip(age, 0, None) / 1.4) * N.ss(age, -0.05, 0.1)
        # the swash: once the bore reaches the sand it runs up (to -2.6 m) and drains back over 1.6 s
        t_hit = (d0 - 0.0) / SPEED                                         # seconds until (negative: since) it hit
        since = -t_hit
        run = np.where(since < 0.7, -2.6 * N.ss(since, 0.0, 0.7), -2.6 + 2.6 * N.ss(since, 0.7, 2.3))
        swash = (since > 0) * (Z < 0.0) * (Z > run) * np.exp(-since / 1.3) * (1.0 - 0.6 * N.ss(since, 0.7, 2.3))
        b = np.maximum(b, np.maximum(sheet, swash))
    b = b * lace
    k = b > 0.02
    P = np.stack([X[k], np.where(Z[k] < 0, -0.045 * Z[k], 0.0) + 0.02, Z[k]], -1)
    col = (BIO[None] * 3.2 + BIO2[None] * 1.2 * (b[k, None] > 0.6)) * b[k, None]
    ch, _ = material.stream("world/ocean.py", A)
    return R.Glyphs(P, np.full(k.sum(), em), col.astype(np.float32), np.clip(b[k] * 2, 0, 1).astype(np.float32), np.full(k.sum(), 0.5),
                    ch[np.nonzero(k)[0] % len(ch)], mode=2, u=np.broadcast_to([1.0, 0, 0], P.shape), v=np.broadcast_to([0, 0, -1.0], P.shape))


def whitewater(u, cam, A):
    """where a lip lands it explodes: whitewater spray thrown up and forward, burning blue, falling back"""
    c = np.asarray(cam.pos); n = 2400
    out_P, out_b = [], []
    xs = c[0] - 40.0 + 56.0 * N.rand(n, 1631)
    for j in range(-6, NWAVES):
        d0 = wave_state(j, u)
        db = breaks_at(xs)
        since = (db - d0) / SPEED - 0.25                                 # the lip lands a quarter second after it pitches
        live = (since > 0) & (since < 1.6)
        if not live.any(): continue
        tt = np.where(live, since, 0.0)
        v0 = 3.0 + 3.0 * N.rand(n, 1632 + j % 3)
        P = np.stack([xs + 0.4 * (N.rand(n, 1635) - 0.5) * tt, 0.3 + v0 * tt - 4.9 * tt ** 2, db - SPEED * tt - 1.5 * tt * N.rand(n, 1636)], -1)
        b = live * np.exp(-tt / 0.6) * N.ss(tt, 0.0, 0.1) * (P[:, 1] > 0)
        out_P.append(P[b > 0.01]); out_b.append(b[b > 0.01])
    if not out_P: return None
    P = np.concatenate(out_P); b = np.concatenate(out_b)
    ch, _ = material.stream("world/ocean.py", A)
    return R.Glyphs(P, np.full(len(P), 0.06), (BIO2[None] * 2.5 * b[:, None]).astype(np.float32), np.ones(len(P), np.float32),
                    np.full(len(P), 0.6), ch[np.arange(len(P)) % len(ch)], vel=np.broadcast_to([0.0, 1.0, -SPEED], P.shape))


def crabs(u, cam, A):
    """ghost crabs scuttling sideways on the wet sand, rimmed with the surf's blue"""
    P = []
    for k in range(5):
        x0 = -2.0 - 5.0 * k + 1.2 * np.sin(u * 0.7 + k) + 0.6 * u * (1 if k % 2 else -1)
        z0 = -1.2 - 0.8 * (k % 3)
        for q in range(14):
            a = 2 * np.pi * q / 14
            P.append((x0 + 0.09 * np.cos(a) * (1 + 0.6 * (q % 2)), -0.045 * z0 + 0.03 + 0.02 * np.sin(a), z0 + 0.06 * np.sin(a)))
    P = np.array(P)
    ch, _ = material.stream("world/ocean.py", A)
    return R.Glyphs(P, np.full(len(P), 0.03), np.broadcast_to((BIO * 0.15).astype(np.float32), P.shape), np.ones(len(P), np.float32),
                    np.full(len(P), 0.9), ch[np.arange(len(P)) % len(ch)])


def depth_fn(o, D):
    return C.plane_depth(0.0, -1.0)(o, D)


def hdr(u):
    A = atl()
    cam, cam0, cam1 = cams(u)
    g, E, J = wave_glyphs(u, cam, A)
    LP, LPhi = clusters(g, E, J)
    T_air, L_air = C.air(cam, depth_fn, (np.zeros((0, 3)), np.zeros((0, 3))), LP, LPhi * 0.04, DENS, 1.0, 0.0)
    # the mirror: sky and surf upside down in the sea and the wet sand
    ref = C.background(SKY_BOT, SKY_TOP)[::2, ::2]
    buf = R.new_buffer(0.5)
    fo = foam_glyphs(u, cam, A)
    for gs in list(sky.glyphs(u + 40.0, A, cam)) + [moon_glyphs(A), fo]:
        R.draw(buf, R.project(gs.mirrored(), cam, cam0, cam1, A, 0.5), A)
    R.draw(buf, R.project(g.mirrored(), cam, cam0, cam1, A, 0.5), A)
    ref = ref + buf[..., :3] + C.glow(buf[..., :3], 0.5, 0.0) * 0.8
    ref = C.mirror_air(ref, cam, T_air, L_air)
    img = C.background(SKY_TOP, SKY_BOT, glow=HORIZON)
    buf = R.new_buffer()
    for gs in sky.glyphs(u + 40.0, A, cam):
        R.draw(buf, R.project(gs, cam, cam0, cam1, A), A)
    img = img + buf[..., :3]
    buf[:] = 0; R.draw(buf, R.project(moon_glyphs(A), cam, cam0, cam1, A), A)
    mn = buf[..., :3]
    img = img + 0.3 * mn + 1.2 * cv2.GaussianBlur(mn, (0, 0), 2.0) + 0.6 * C.glow(mn, 1.0, 0.1)
    # the wet sand gleams brighter for a moment each time a wash runs over it
    wash = sum(np.exp(-max(-wave_state(j, u) / SPEED, 0.0) / 1.2) * (wave_state(j, u) < 0) for j in range(-6, NWAVES))
    gleam = 0.8 + 0.4 * min(float(wash), 1.0)
    img = water.reflect(img, ref, u, cam, amp=0.5, body=S.lin("#02040a"), surface=lambda x, z: (wet(x, z)[0] * gleam, wet(x, z)[1], 1.0))
    buf = R.new_buffer(); R.draw(buf, R.project(sand_glyphs(u, cam, A, LP, LPhi), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.8, 2.0)
    buf = R.new_buffer()
    s = Fm.nearest_wins(R.project(g, cam, cam0, cam1, A))
    R.draw(buf, s, A, max_sub=16)
    img = C.solid(img, buf, 0.9, 3.0)
    light_layer = buf[..., :3] / np.maximum(buf[..., 3:4], 1e-8) * np.minimum(buf[..., 4:5], 1.0)
    img = img + C.glow(light_layer, 1.0, 0.12) * 0.9
    buf = R.new_buffer()
    for gg in (fo, whitewater(u, cam, A)):
        if gg is not None: R.draw(buf, R.project(gg, cam, cam0, cam1, A), A, max_sub=16)
    img = img + buf[..., :3] + C.glow(buf[..., :3], 1.0, 0.08) * 0.8
    buf = R.new_buffer(); R.draw(buf, R.project(crabs(u, cam, A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 0.6, 4.0)
    buf = R.new_buffer(); R.draw(buf, R.project(palm_glyphs(u, A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 1.0, 6.0)
    img = img * T_air + L_air
    for amt, col in ((1 - N.sss(u, 0.25, 1.0), S.lin("#c9d6ff") * 2.0), (N.sss(u, 6.6, 7.4), BIO)):
        sp = spray(u, cam, A, float(amt), col)
        if sp is None: continue
        buf = R.new_buffer()
        s = R.project(sp, cam, cam0, cam1, A, near=0.1)
        s.soft = (1.0 + np.clip(1.0 / np.maximum(s.z, 0.1) - 0.3, 0, 6)).astype(np.float32)
        R.draw(buf, s, A, max_sub=24)
        img = img + buf[..., :3] + 0.6 * cv2.GaussianBlur(buf[..., :3], (0, 0), 3.0)
    return img
