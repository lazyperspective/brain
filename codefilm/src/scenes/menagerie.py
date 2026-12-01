"""scenes/menagerie.py -- 10.5 to 16.5 s, THE MENAGERIE.

The whale hangs in the air at the top of its breach and comes apart into birds: the breach's spray and the whale itself
become one murmuration of characters that wheels over the dusk sea.  On every beat the flock lands in a new animal,
each flight a quarter of a second, each animal alive for the rest of its beat:

  11.5  a galloping horse        12.5  a leaping tiger         13.5  a hummingbird at a flower
  14.5  two koi circling         15.5  a stag lifts its head from the water; its antlers branch like a syntax tree

The sea is the page again: the surface the whale broke through, and the spray that falls back onto its own lines.
Every animal is typeset once (shapes.fill) and moved on its skeleton (menagerie_rig), so its text never crawls; the
glyphs a figure does not need become its reflection in the water.  B3 is final_form(t): the stag at rest.
"""
import functools
import numpy as np
from .. import boundaries as B
from ..engine import style as S, fields as F, shapes, flights
from ..engine.state import Camera, Look
from . import deep, menagerie_rig as RG

T0, T1 = 10.5, 16.5
BEATS = (11.5, 12.5, 13.5, 14.5, 15.5)
NAMES = ("horse", "tiger", "hummingbird", "koi", "stag")
FLIGHT = 0.30                                      # each morph is a flight this long, landing on the beat
REST = 16.3                                        # from here on, the picture is final_form(t)
STAGE = np.array([-80.0, -220.0, 0.0])           # the stage: a vertical plane standing on the sea, facing +y
U_, V_, N_ = np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0])
REFLECT = 0.05                                     # share of the flock kept back as glints on the water


def k_(n):
    return 1100 + n


# ================================================================================================================
# who is what
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def pools():
    m = B.mat(); c = deep.cast(); role = c["role"]
    spray, crown = deep._spray_consts()[:2]
    flock = (role == 2) | (role == 3) | (role == 4)                    # the whale and its spray become the flock
    sea = ~flock                                                       # the rest settles back into the sea:
    home_fall = sea & ((role != 1) | crown)                            # the torn crown, and what was below the surface
    return np.nonzero(flock)[0], np.nonzero(sea)[0], np.nonzero(home_fall)[0]


@functools.lru_cache(maxsize=8)
def figure(name):
    """typeset the animal's rest pose with as much of the flock as fits, the rest kept for its reflection"""
    m = B.mat(); flock, _, _ = pools()
    ids = flock[~deep.WH.banner_mask()[flock]]                     # reading order: legible code inside every animal
    A = getattr(RG, name)() if name != "koi" else RG.koi()
    want = int(len(ids) * (1 - REFLECT))
    if name == "stag":
        n_ant = 3000; want -= n_ant
    if name == "hummingbird":
        want -= 2400
    if name == "horse":
        want -= 2000
    if name == "koi":
        want -= 1500
    if name == "koi":
        sdf = A.sdf; bbox = A.bbox
    else:
        sdf = A.sdf; bbox = A.bbox
    def fill(sc):
        if name == "koi":                                          # two fish, each half the glyphs
            a = shapes.fill(m, ids, sdf, bbox, scale=sc, gap=0.25)
            b = shapes.fill(m, ids[len(a.ids):], sdf, bbox, scale=sc, gap=0.25)
            return a, b
        return shapes.fill(m, ids, sdf, bbox, scale=sc, gap=0.25), None
    lo, hi = 0.3, 3.0
    for _ in range(18):                                            # the largest type that still holds `want` glyphs
        mid = (lo + hi) / 2; a, b = fill(mid); n = len(a.ids) + (len(b.ids) if b is not None else 0)
        if n > want: lo = mid
        else: hi = mid
    a, b = fill(hi)
    out = dict(animal=A, scale=hi, a=a, b=b)
    used = np.concatenate([a.ids] + ([b.ids] if b is not None else []))
    left = np.setdiff1d(flock, used, assume_unique=False)
    left = left[np.argsort(F.rand(m, k_(2))[left])]
    if name == "stag":
        out["antler"] = left[:n_ant]; left = left[n_ant:]
    out["left"] = left
    xs = np.concatenate([a.x] + ([b.x] if b is not None else [])); ys = np.concatenate([a.y] + ([b.y] if b is not None else []))
    out["ids"], out["x"], out["y"] = used, xs, ys
    out["which"] = np.concatenate([np.zeros(len(a.ids))] + ([np.ones(len(b.ids))] if b is not None else []))
    if name != "koi":
        wb, part, sd = RG.skin_weights(A, xs, ys)
        out["wb"], out["part"], out["sd"] = wb, part, sd
    else:
        names = list(A.parts); sdp = np.stack([A.parts[q](xs, ys) for q in names])
        out["part"] = np.array(names)[np.argmin(sdp, 0)]; out["sd"] = A.sdf(xs, ys)
    return out


# ================================================================================================================
# the stage, the camera and the light
# ================================================================================================================
def to_world(X, Y, depth=0.0):
    return STAGE[None] + X[:, None] * U_[None] + Y[:, None] * V_[None] + np.asarray(depth)[..., None] * N_[None]


STAGE_CAM = dict(pos=np.array([-80.0, 930.0, -270.0]), target=np.array([-80.0, -220.0, -540.0]), focal=1000.0)


def stage_camera(t):
    p = STAGE_CAM["pos"] + np.array([60 * np.sin(0.35 * (t - T0)), 25 * np.sin(0.27 * (t - T0)), 15 * np.sin(0.5 * (t - T0))])
    return Camera(p, STAGE_CAM["target"], np.array([0, 0, 1.0]), focal=STAGE_CAM["focal"],
                  focus=float(np.linalg.norm(STAGE_CAM["target"] - p)), aperture=2.0, near=30.0)


def camera(t):
    w = float(F.sss((t - T0) / 0.9))
    if w >= 1: return stage_camera(t)
    return deep.camera(t).lerp(stage_camera(t), w)


SKY_TOP, SKY_BOT, HORIZON = deep.DUSK_TOP, deep.DUSK_BOT, deep.DUSK_HORIZON


def stage_look(t):
    return Look(bg_top=SKY_TOP, bg_bottom=SKY_BOT, bg_glow=(540.0, 880.0, 420.0, HORIZON),
                fog=np.array([0.012, 0.018, 0.045]), fog_density=1 / 3400.0, fog_start=1400.0, bloom=0.95, bloom_threshold=0.42,
                bloom_radius=1.35, additive=0.25, occlusion=3.0, vignette=0.38)


def look(t):
    w = float(F.sss((t - T0) / 0.6))
    lk = stage_look(t)
    if w >= 1: return lk
    return deep.look(t, deep.camera(t))[0].lerp(lk, w)


# ================================================================================================================
# the animals, posed at time t: positions (world), roll, colour, brightness, weight, scale
# ================================================================================================================
PAL = S.MENAGERIE
# each animal glows in its own strong colour against the night
GOLD_DEEP, WHITE_GOLD = np.array([0.90, 0.52, 0.12]), np.array([1.0, 0.84, 0.48])
EMBER_RED, FIRE = np.array([0.95, 0.18, 0.05]), np.array([1.0, 0.52, 0.10])
HOT_ORANGE = np.array([1.0, 0.46, 0.06])
MAGENTA = np.array([1.0, 0.12, 0.62])
HIBISCUS_DEEP, HIBISCUS, HIBISCUS_EDGE = np.array([0.85, 0.02, 0.25]), np.array([1.0, 0.16, 0.42]), np.array([1.0, 0.55, 0.70])
KOI_RED = np.array([1.0, 0.14, 0.05])
SILVER, CROWN_GOLD = np.array([0.86, 0.90, 0.98]), np.array([1.0, 0.80, 0.35])
FIG = dict(horse=(0.66, 110.0, 0.0), tiger=(0.60, 20.0, 40.0), hummingbird=(0.86, 225.0, 0.0), koi=(1.0, 0.0, 60.0),
           stag=(0.70, -70.0, 0.0))                                          # each figure's scale and offset on the stage


def _pose_rigged(name, t, angles, root):
    f = figure(name); A = f["animal"]
    X, Y, R = RG.deform(A, f["wb"], f["x"], f["y"], angles, root)
    return X, Y, R


def animal_state(name, t):
    m = B.mat(); f = figure(name); ids = f["ids"]; n = len(ids)
    x, y, sd, part = f["x"], f["y"], f["sd"], f["part"]
    depth = np.clip(-sd, 0, 120) * 0.6                                     # rounder in the middle
    keep = 0.2
    rim = F.ss(sd, -16, -2)                                                # every figure carries a rim of light
    if name == "horse":
        X, Y, R, _, _ = horse_posed(t)
        far = np.char.startswith(part.astype(str), "F")
        light = np.clip(0.62 - (y + 690) / 900 + 0.35 * F.ss(-sd, 0, 60), 0, 1)
        col = F.ramp(light, [0, 0.5, 1], [np.array([0.95, 0.42, 0.05]), np.array([1.0, 0.66, 0.22]), np.array([1.0, 0.86, 0.52])])
        col = np.where(far[:, None], col * 0.48, col)
        depth = np.where(far, -90.0, depth)
        bright = 1.25 + 0.4 * light + 0.55 * rim
        weight = 0.52 + 0.45 * light
        keep = 0.05
    elif name == "tiger":
        A, root = RG.tiger_pose(t); X, Y, R = _pose_rigged(name, t, A, root)
        far = np.isin(part, ["f2u", "f2l", "h2u", "h2l"])
        # stripes: bold bands of true-black, heavy glyphs across the hot orange
        bands = np.sin(0.034 * x + 1.6 * np.sin(0.011 * y + 0.002 * x) + 0.9 * F.noise(np.stack([x, y, 0 * x], -1), 0, scale=90, seed=k_(5)))
        stripe = (np.abs(bands) > 0.78) & (sd < -6) & (part != "head")
        stripe |= (part == "head") & (np.abs(np.sin(0.09 * (x - 420) + 0.5 * np.sin(0.05 * y))) > 0.86) & (y < -40)
        belly = F.ss(y, 40, 110) * (part == "torso") + (part == "head") * F.ss(y, -10, 40) * F.ss(x, 500, 560)
        col = HOT_ORANGE[None] * (0.9 + 0.25 * F.ss(-y, -60, 120))[:, None]
        col = col * (1 - belly[:, None]) + np.array([1.0, 0.95, 0.85])[None] * belly[:, None]
        col = np.where(stripe[:, None], np.array([0.012, 0.006, 0.004])[None], col)
        col = np.where(far[:, None], col * 0.5, col)
        depth = np.where(far, -90.0, depth)
        bright = np.where(stripe, 0.25, 1.6 + 0.6 * rim + 0.2 * belly)
        weight = np.where(stripe, 1.0, 0.55 + 0.25 * belly)
        keep = np.where(stripe, 0.0, 0.12)
    elif name == "hummingbird":
        A, root = RG.hummingbird_pose(t); X, Y, R = _pose_rigged(name, t, A, root)
        bird = np.isin(part, ["body", "bill", "tail"])
        gorget = (part == "body") & (np.hypot(x + 110, y + 600) < 55)
        irid = F.hsv(0.40 + 0.07 * np.sin(x * 0.025 + t * 4) + 0.05 * np.sin(y * 0.03 - t * 3), 0.85, 1.0)   # emerald, shifting
        col = np.where(bird[:, None], irid, 0)
        col = np.where(gorget[:, None], MAGENTA[None] * (0.8 + 0.3 * np.sin(x * 0.05 + t * 5))[:, None], col)
        col = np.where((part == "bill")[:, None], np.array([0.30, 0.26, 0.30])[None], col)
        petal = part == "flower"; centre = np.hypot(x - RG.FLOWER_C[0], y - RG.FLOWER_C[1]) / RG.FLOWER_R
        col = np.where(petal[:, None], F.ramp(centre, [0, 0.25, 0.6, 1.0], [np.array([0.35, 0.0, 0.08]), HIBISCUS_DEEP, HIBISCUS, HIBISCUS_EDGE]), col)
        col = np.where((part == "stamen")[:, None], np.array([1.0, 0.82, 0.25])[None], col)
        col = np.where((part == "stem")[:, None], np.array([0.15, 0.6, 0.35])[None], col)
        bright = 1.55 + 0.6 * rim + 0.3 * bird + 0.5 * (part == "stamen")
        weight = np.where(bird | petal, 0.72, 0.55)
        keep = 0.12
    elif name == "koi":
        which = f["which"]
        X, Y, R = RG.koi_place(x, y, t, which)
        patch = F.noise(np.stack([x * 1.0, y * 1.6, which * 900], -1), 0, scale=120, seed=k_(7)) \
            + 0.35 * F.noise(np.stack([x, y, which * 700], -1), 0, scale=45, seed=k_(8))
        orange = np.where(which == 0, patch > 0.25, patch > -0.45)            # kohaku: white with red; and its twin, red with white
        head = (x < 0.14 * RG.KOI_L)
        orange = np.where(which == 0, orange | head, orange & ~head)          # tancho-red crown on the white one
        finp = part != "body"
        col = np.where(orange[:, None], KOI_RED[None], np.array([1.0, 0.99, 0.96])[None])
        col = np.where(finp[:, None], np.array([1.0, 0.92, 0.85]) * 0.9 + KOI_RED * 0.1, col)
        bright = np.where(finp, 1.1, 1.45 + 0.05 * (~orange)) + 0.55 * rim
        weight = np.where(finp, 0.25, 0.65 + 0.25 * orange)
        alpha_fin = np.where(finp, 0.55, 1.0)
        depth = np.where(finp, depth * 0.3 - 20, depth)
        keep = 0.1
    else:
        X, Y, R, col, bright, weight, depth = stag_body(t, f, x, y, sd, part, depth)
    k, ox, oy = FIG[name]
    if name != "horse": X, Y = X * k + ox, Y * k + oy                     # (the horse is placed by horse_posed)
    P = to_world(X, Y, depth)
    kp = np.broadcast_to(np.asarray(keep, float), (n,))[:, None] * 0.75    # always a trace of the syntax colour
    col = col * (1 - kp) + m.syntax[ids] * kp
    sc = np.full(n, f["scale"] * k)
    alpha = alpha_fin if name == "koi" else np.ones(n)
    return P, R, col, bright, weight, sc, alpha


@functools.lru_cache(maxsize=8)
def horse_posed(t):
    """the horse at time t on the stage: posed glyphs, roll, the bone transforms, and the placement (scale, shift) that
    puts its lowest hoof on the water (lifted clear in the suspension)"""
    f = figure("horse"); A, root = RG.horse_pose(t)
    X, Y, R = RG.deform(f["animal"], f["wb"], f["x"], f["y"], A, root)
    M, _ = RG.fk(f["animal"], A, root)
    k, ox, oy = FIG["horse"]
    hoof = np.char.endswith(f["part"].astype(str), "p")
    shift = -Y[hoof].max() * k - 40 * RG.gallop_air(t)
    return X * k + ox, Y * k + oy + shift, R, M, (k, ox, oy + shift)


def horse_strands(t, n):
    """the mane and the tail, streaming: each a bundle of strands of code that flow back in the wind of the gallop"""
    X0, Y0, R0, M, (k, ox, oy) = horse_posed(t)
    mane, croup = RG.horse_strands(M)
    strands = []                                                          # (anchor, length, direction angle, phase, kind)
    for i, a in enumerate(mane):
        for j in range(3):
            strands.append((a, 230 + 70 * j + 30 * (i % 2), np.pi * (0.97 + 0.04 * j) - 0.12 * (i / len(mane)), i * 0.9 + j * 2.1, 0))
    for i, a in enumerate(croup):
        for j in range(3):
            strands.append((a, 560 + 80 * j + 30 * i, np.pi * (0.965 + 0.025 * j - 0.01 * i), i * 1.3 + j * 0.8, 1))
    L = np.array([q[1] for q in strands]); share = np.floor(n * L / L.sum()).astype(int)
    X, Y, Rr, U, K = [], [], [], [], []
    for (a, ln, ang, ph, kind), cnt in zip(strands, share):
        if cnt < 2: continue
        u = (np.arange(cnt) + 0.5) / cnt
        wave = (16 if kind == 0 else 34) * u ** 1.3 * np.sin(2 * np.pi * GALLOP_WAVE * t - (5 if kind == 0 else 4) * u + ph)
        dx, dy = np.cos(ang), np.sin(ang)
        px = a[0] + ln * u * dx - wave * dy; py = a[1] + ln * u * dy + wave * dx + (70 if kind else 25) * u ** 2
        X.append(px); Y.append(py); U.append(u); K.append(np.full(cnt, kind))
        d = np.gradient(px), np.gradient(py); Rr.append(np.arctan2(d[1], d[0]))
    X, Y, Rr, U, K = map(np.concatenate, (X, Y, Rr, U, K))
    return X * k + ox, Y * k + oy, Rr, U, K


GALLOP_WAVE = 2.0


def stag_body(t, f, x, y, sd, part, depth):
    A, root = RG.stag_pose(t)
    X, Y, R = RG.deform(f["animal"], f["wb"], x, y, A, root)
    yaw = RG.stag_yaw(t)
    head = (part == "head")
    M, cum = RG.fk(f["animal"], A, root)
    hj = f["animal"].bones["head"][1]; m_ = M["head"]
    hx, hy = m_[0, 0] * hj[0] + m_[0, 1] * hj[1] + m_[0, 2], m_[1, 0] * hj[0] + m_[1, 1] * hj[1] + m_[1, 2]
    X = np.where(head, hx + (X - hx) * np.cos(yaw), X)                       # the head turns toward us: foreshortened
    depth = np.where(head, depth + (X - hx) * 0 + 40 * np.sin(yaw), depth)
    far = np.char.startswith(part.astype(str), "F")
    light = np.clip(0.55 - (y + 640) / 800 + 0.4 * F.ss(-sd, 0, 50), 0, 1)
    col = F.ramp(light, [0, 0.55, 1], [GOLD_DEEP * 0.8, SILVER * 0.85 + CROWN_GOLD * 0.15, np.array([1.0, 1.0, 1.0])])
    ruff = (part == "neck") & (x < 330)
    col = np.where(ruff[:, None], col * 0.85 + CROWN_GOLD * 0.15, col)
    col = np.where(far[:, None], col * 0.5, col)
    depth = np.where(far, -80.0, depth)
    rim = F.ss(sd, -16, -2)
    bright = 1.15 + 0.35 * light + 0.55 * rim
    bright = np.where(head, bright * (0.55 + 0.45 * np.cos(yaw)), bright)   # the turned head is denser on screen
    weight = 0.5 + 0.5 * light
    return X, Y, R, col, bright, weight, depth


def koi_streamers(t, n):
    """thin strokes of code trailing from each koi: a fan of tail streamers and long pectoral ribbons, rippling, laid in
    the fish's rest frame and bent round the circle with it"""
    L = RG.KOI_L
    strokes = []
    for w in (0, 1):
        for k in range(7):                                                  # the tail fan
            y0 = (k - 3) / 3 * 0.15 * L
            strokes.append((w, 0.88 * L, y0 * 0.8, 0.42 * L + 0.08 * L * np.cos(k), 0.9 * y0 / L, k * 0.7))
        for sg in (-1, 1):                                                  # pectoral ribbons
            for j in range(2):
                strokes.append((w, 0.26 * L, sg * (0.15 + 0.03 * j) * L, 0.30 * L, sg * (0.5 + 0.2 * j) * 0.25, 3 + sg + j))
    per = max(n // len(strokes), 2)
    i = np.arange(n); k = np.minimum(i // per, len(strokes) - 1); u = (i - k * per) / per
    S_ = np.array(strokes); w, x0, y0, ln, spread, ph = [S_[k, c] for c in range(6)]
    def at(uu):
        x = x0 + ln * uu
        y = y0 + spread * L * uu ** 1.2 + 0.06 * L * uu ** 1.5 * np.sin(2 * np.pi * 1.4 * (t - 14.5) - 5.5 * uu + ph)
        return RG.koi_place(x, y, t, w)
    X, Y, _ = at(u); X2, Y2, _ = at(u + 0.01)
    return X, Y, np.arctan2(Y2 - Y, X2 - X), 1 - u


@functools.lru_cache(maxsize=1)
def antler_layout():
    """text along the branches of the antler tree: each branch is a line of code (beams several lines thick), in
    reading order, the type thinning toward the tips"""
    f = figure("stag"); ids = f["antler"]
    out_pos, out_dir, out_lev, out_sc = [], [], [], []
    k = 0
    for pts, lev, rows in RG.antler_tree():
        seglen = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.r_[0, np.cumsum(seglen)]; Ltot = cum[-1]
        for r in range(rows):
            sc0 = 1.45 if lev == 0 else 1.15
            s_ = 0.0
            while s_ < Ltot and k < len(ids):
                u = s_ / Ltot; sc = sc0 * (1 - 0.4 * u)
                i = min(np.searchsorted(cum, s_, side="right") - 1, len(seglen) - 1); fr = (s_ - cum[i]) / max(seglen[i], 1e-6)
                p = pts[i] + (pts[i + 1] - pts[i]) * fr; d = (pts[i + 1] - pts[i]) / max(seglen[i], 1e-6)
                lat = np.cross(d, [0, 0, 1.0]); lat = lat / max(np.linalg.norm(lat), 1e-6)
                off = (r - (rows - 1) / 2) * 12.5 * sc
                out_pos.append(p + lat * off); out_dir.append(d); out_lev.append(lev + u); out_sc.append(sc)
                k += 1; s_ += 7 * sc * 1.05
    n = k
    return ids[:n], np.array(out_pos), np.array(out_dir), np.array(out_lev), np.array(out_sc), ids[n:]


def antlers(t, f):
    """pose the antler tree on the head: grown by the level of each branch, turned with the head"""
    aids, P, D, lev, sc, spare = antler_layout()
    A, root = RG.stag_pose(t)
    M, cum = RG.fk(f["animal"], A, root)
    m_ = M["head"]; base = np.array([348.0, -1010.0])
    bx, by = m_[0, 0] * base[0] + m_[0, 1] * base[1] + m_[0, 2], m_[1, 0] * base[0] + m_[1, 1] * base[1] + m_[1, 2]
    ang = cum["head"]; yaw = RG.stag_yaw(t)
    # in head space: x forward, y down, z toward the viewer; turn by the head's yaw, then by its pitch in the plane
    c, s = np.cos(yaw), np.sin(yaw)
    x1 = P[:, 0] * c - P[:, 2] * s; z1 = P[:, 0] * s + P[:, 2] * c
    ca, sa = np.cos(ang), np.sin(ang)
    X = bx + x1 * ca - P[:, 1] * sa; Y = by + x1 * sa + P[:, 1] * ca
    dx = D[:, 0] * c - D[:, 2] * s
    R = np.arctan2(dx * sa + D[:, 1] * ca, dx * ca - D[:, 1] * sa)
    grow = np.clip((t - 15.72) / 0.55 * 3.0 - lev, 0, 1) if t < REST else np.ones(len(lev))   # beam, tines, crown, as the head rises
    return aids, X, Y, z1, R, grow, sc, spare


# ================================================================================================================
# the state
# ================================================================================================================
def _flock_center(t):
    """from the whale at the top of its breach, up and out over the sea in a wheeling arc, down onto the stage"""
    P0, fw = _whale_mid(); P0 = P0.copy(); P1 = P0 + np.array([-220.0, -100.0, -600.0])   # sweeping across the frame,
    P2 = STAGE + np.array([-520.0, -40.0, -820.0])                                          # side-on to the camera
    P3 = STAGE + np.array([0.0, 0.0, -640.0])
    s = float(F.sss((t - T0) / (BEATS[0] - T0)))
    return (1 - s) ** 3 * P0 + 3 * (1 - s) ** 2 * s * P1 + 3 * (1 - s) * s * s * P2 + s ** 3 * P3


@functools.lru_cache(maxsize=1)
def _whale_mid():
    p = deep.whale_pose(T0); i = int(0.42 / deep.WH.S_END * (len(p.P) - 1)); return p.P[i].copy(), p.Fw[i].copy()


def pose_all(name, t):
    """every flock glyph for this animal at time t: the figure, and the reflection under it"""
    m = B.mat(); flock, _, _ = pools(); f = figure(name)
    n = m.n
    pos = np.zeros((n, 3)); roll = np.zeros(n); col = np.zeros((n, 3)); br = np.zeros(n); wt = np.zeros(n); sc = np.ones(n)
    al = np.zeros(n)
    P, R, C, Bv, Wv, Sv, Av = animal_state(name, t)
    ids = f["ids"]
    pos[ids] = P; roll[ids] = R; col[ids] = C; br[ids] = Bv; wt[ids] = Wv; sc[ids] = Sv; al[ids] = Av
    left = f["left"]
    if name == "horse":                                                    # mane and tail: strands of code
        ns = min(2000, len(left)); sg = left[:ns]; left = left[ns:]
        X, Y, Rr, U, K = horse_strands(t, ns)
        nn = len(X); sg = sg[:nn]
        pos[sg] = to_world(X, Y, np.where(K == 1, -20.0, 25.0)); roll[sg] = Rr
        fire = F.ramp(U, [0, 0.5, 1], [np.array([1.0, 0.80, 0.32]), FIRE, EMBER_RED])
        col[sg] = fire * 0.9 + m.syntax[sg] * 0.1
        br[sg] = 1.35 + 0.5 * np.sin(np.pi * np.clip(U * 1.4, 0, 1)) - 0.3 * U; wt[sg] = 0.7 - 0.3 * U; sc[sg] = f["scale"] * FIG[name][0] * 1.3; al[sg] = 1 - 0.45 * U ** 2
    if name == "hummingbird":                                              # the wings: their own motion blur
        nw = min(2800, len(left) * 2 // 3); wg = left[:nw]; left = left[nw:]
        # the blur is drawn as the traces of the wing's feathers: concentric arcs, each glyph at an even phase along one
        nr = 11; j = np.arange(nw); ring = j % nr; idx = j // nr; per = int(np.ceil(nw / nr))
        r = 50 + 230 * (ring + 0.5) / nr; ph = (idx + 0.5) / per + 0.06 * ring + 0.35 * t
        side = np.where(idx % 5 < 3, 1.0, -1.0)
        A, root = RG.hummingbird_pose(t)
        wx, wy = RG.wing_fan(r, ph, t, side)
        c, s_ = np.cos(root[2]), np.sin(root[2]); jx, jy = RG.hummingbird().bones["root"][1]
        wx, wy = jx + c * (wx - jx) - s_ * (wy - jy) + root[0], jy + s_ * (wx - jx) + c * (wy - jy) + root[1]
        kf, oxf, oyf = FIG[name]
        pos[wg] = to_world(wx * kf + oxf, wy * kf + oyf, np.where(side > 0, 30.0, -60.0))
        roll[wg] = np.arctan2(wy - (RG.WING_SHOULDER[1] + root[1]), wx - (RG.WING_SHOULDER[0] + root[0])) + np.pi / 2
        irid = F.hsv(0.42 + 0.1 * np.sin(r * 0.02 + 6 * ph), 0.45, 1.0)
        col[wg] = irid * 0.75 + m.syntax[wg] * 0.25; br[wg] = 1.25 + 0.4 * (r / 345); wt[wg] = 0.2
        sc[wg] = f["scale"] * 1.3 * FIG[name][0]; al[wg] = np.where(side > 0, 0.75, 0.45) * (0.55 + 0.45 * (r / 280))
        br[wg] = 1.5 + 0.5 * (r / 345); wt[wg] = 0.35
    if name == "koi":                                                      # long translucent fins and tail streamers
        ns = min(1500, len(left)); sg = left[:ns]; left = left[ns:]
        X, Y, Rr, A_ = koi_streamers(t, ns)
        kf, oxf, oyf = FIG[name]
        pos[sg] = to_world(X * kf + oxf, Y * kf + oyf, -15.0)
        roll[sg] = Rr; col[sg] = np.array([1.0, 0.9, 0.85]) * 0.75 + KOI_RED * 0.25 * (A_ > 0.5)[:, None]
        col[sg] = col[sg] * 0.88 + m.syntax[sg] * 0.12
        br[sg] = 1.6; wt[sg] = 0.3; sc[sg] = f["scale"] * kf * 0.95; al[sg] = 0.6 * A_ + 0.3
    if name == "stag":
        aids, X, Y, Z, Rr, grow, asc, spare = antlers(t, f)
        kf, oxf, oyf = FIG[name]; X, Y, Z = X * kf + oxf, Y * kf + oyf, Z * kf
        pos[aids] = to_world(X, Y, Z * 0.8 + 40)
        roll[aids] = Rr
        lv = antler_layout()[3]; tip = np.clip(lv - np.floor(lv), 0, 1) * (lv > 0.5) + np.clip(lv, 0, 1) * (lv <= 1)
        col[aids] = CROWN_GOLD * (0.75 + 0.25 * tip[:, None]) + np.array([1.0, 0.97, 0.85]) * (0.25 * tip)[:, None]
        col[aids] = col[aids] * 0.88 + m.syntax[aids] * 0.12
        br[aids] = (0.95 + 0.45 * np.clip(lv, 0, 2) / 2) * (0.75 + 0.25 * grow); wt[aids] = 0.55 + 0.3 * np.clip(lv / 2, 0, 1)
        sc[aids] = asc * FIG[name][0]; al[aids] = grow
        hide = grow <= 0
        # ungrown branches wait inside the head, invisible
        pos[aids[hide]] = to_world(X[hide] * 0 + X[0], Y[hide] * 0 + Y[0], 0 * X[hide])
        left = np.concatenate([left, spare])
    # the reflection: the leftover glyphs echo the figure upside down in the water, broken by the swell
    if len(left):
        src = ids[(np.arange(len(left)) * max(len(ids) // max(len(left), 1), 1)) % len(ids)]
        Pm = pos[src].copy(); Pm[:, 2] = -Pm[:, 2] * 0.92                     # mirror in the waterline (z = 0)
        Pm[:, 0] += 14 * np.sin(Pm[:, 2] * 0.05 + 3 * t); Pm[:, 1] -= 30
        pos[left] = Pm; roll[left] = -roll[src]; col[left] = col[src] * 0.5; br[left] = br[src] * 0.6
        wt[left] = wt[src] * 0.5; sc[left] = sc[src] * 0.8; al[left] = 0.30
    return pos, roll, col, br, wt, sc, al


@functools.lru_cache(maxsize=1)
def sea_layout():
    """the dusk sea, typeset for the stage camera: rows of code lying on the water, spaced evenly on screen so the
    sea recedes to a true horizon, each row a contiguous line of the program, type growing with distance"""
    m = B.mat(); _, sea, _ = pools()
    cam = stage_camera(T0 + 3.0); C = np.asarray(cam.pos); f = cam.focal; H = -C[2]
    ids = sea                                                     # reading order
    rows_y, rows_s, rows_w = [], [], []
    ys = np.arange(1560.0, 560.0, -16.0)                          # screen rows, below the frame up to the horizon
    fwd = cam.basis()[2]; pitch = np.arcsin(-fwd[2])
    for sy in ys:
        ang = np.arctan((sy - 675.0) / f) - pitch                  # below the horizontal
        if ang <= 0.004: break
        d = H / np.tan(ang)
        rows_y.append(C[1] - d); rows_s.append(np.clip(0.95 * d / f * (1.0 + 0.0 * d), 0.35, 9.0)); rows_w.append(d * 0.85 + 120)
    pos, sc, k = [], [], 0
    adv = shapes.advances(m, ids, 0.5, 1.0)
    for y, s_, w in zip(rows_y, rows_s, rows_w):
        step = S.CW * s_ * 1.02
        n = int(2 * w / step)
        if k + n > len(ids): n = len(ids) - k
        if n <= 0: break
        a = np.cumsum(adv[k:k + n]) * step; a = a - a[0]
        x0 = C[0] - a[-1] / 2 if len(a) else C[0]
        pos.append(np.stack([x0 + a, np.full(n, y), np.zeros(n)], -1)); sc.append(np.full(n, s_)); k += n
    P = np.concatenate(pos); Sc = np.concatenate(sc)
    used = ids[:k]; spare = ids[k:]
    return used, P, Sc, spare


@functools.lru_cache(maxsize=1)
def _splash_down_all():
    """when each glyph of the breach's spray falls back into the water (end of its ballistic arc)"""
    spray, crown, ang, tl, rad, vup, vout = deep._spray_consts()
    return np.where(spray, np.clip(tl + 0.9 * vup / deep.GRAV, 10.5, 10.75), 10.3)   # past its peak, it turns to mist


def _splash_down(ids):
    return _splash_down_all()[ids] - 0.05


def sea_state(t, base):
    """the sea.  At the breach a ring wave runs out from where the whale came through, and as it passes, the page that
    was the surface settles into the open sea; the plankton and the light come up onto it from below"""
    m = B.mat(); _, sea, home_fall = pools(); h = m.home.astype(np.float64)
    used, P, Sc, spare = sea_layout()
    out = base
    sh = deep.surface_height(P[:, 0], P[:, 1], t)
    Pt = P.copy(); Pt[:, 2] = -sh
    # the old surface fades as the ring wave passes it; the open sea appears behind the wave, glyph by glyph
    d_old = np.hypot(h[used, 0] - deep.BREACH[0], h[used, 1] - deep.BREACH[1])
    d_new = np.hypot(P[:, 0] - deep.BREACH[0], P[:, 1] - deep.BREACH[1])
    jit = 0.12 * F.rand(m, k_(9))[used]
    t_out = np.maximum(np.where(np.isin(used, home_fall), _splash_down(used), 10.45 + d_old / 1800.0 + jit), T0 + 0.005)
    dur = np.where(np.isin(used, home_fall), 0.4, 0.25)
    t_in = np.maximum(10.6 + d_new / 1800.0 + jit, t_out + dur + 0.02)
    fo = F.sss(F.clamp01((t - t_out) / dur)); fi = F.sss(F.clamp01((t - t_in) / 0.35))
    w = (fo >= 1) * 1.0                                                   # switch places only while invisible
    w2 = w[:, None]
    out.pos[used] = out.pos[used] * (1 - w2) + Pt * w2
    out.alpha[used] = out.alpha[used] * (1 - fo) + fi
    w = fi; w2 = w[:, None]
    # dusk on the water: violet lines near us, the horizon's glow on the far water, and a glittering path of light
    # running from the horizon toward us under the figures
    C = STAGE_CAM["pos"]; dist = np.maximum(C[1] - P[:, 1], 1.0)
    far = np.clip(dist / 4000.0, 0, 1)
    lat = (P[:, 0] - C[0]) / dist
    path = np.exp(-(lat / (0.10 + 0.12 * (1 - far))) ** 2)
    glint = np.clip(deep.caustic(P[:, 0] * 0.6, P[:, 1] * 0.25, t * 1.3), 0, 1)
    night = np.array([0.10, 0.20, 0.42]); moon = np.array([1.0, 0.88, 0.62])
    c = night * (1 - far[:, None] * 0.4) + np.array([0.25, 0.30, 0.50]) * (far[:, None] * 0.4)
    c = c * (1 - path[:, None] * 0.75) + moon * (path * 0.75)[:, None]
    c = c * 0.85 + m.syntax[used] * 0.15
    lv = 0.30 + 0.35 * far ** 1.2 + 0.30 * glint + path * (0.3 + 2.2 * glint ** 1.5)
    out.color[used] = out.color[used] * (1 - w2) + c * w2
    out.bright[used] = out.bright[used] * (1 - w) + lv * w
    out.weight[used] = out.weight[used] * (1 - w) + (0.12 + 0.25 * glint + 0.15 * far + 0.45 * path * glint) * w
    out.scale[used] = np.where(fo >= 1, Sc, out.scale[used])
    out.u = None
    # what the sea does not need sinks out of sight
    if len(spare):
        ws = F.sss(F.clamp01((t - 10.6) / 0.6))
        out.alpha[spare] = out.alpha[spare] * (1 - ws)
    return out


def _segment(t):
    """which animal is on stage (index), and whether we are in the flight into the next one"""
    for i, b in enumerate(BEATS):
        if t < b: return i - 1, i
    return len(BEATS) - 1, None


@functools.lru_cache(maxsize=1)
def _flock_local():
    """each flock glyph's place in the unit ball twice over: where it sat in the whale, and where it will sit in the
    horse, so the murmuration starts as the whale loosened and ends as the horse folded up"""
    m = B.mat(); c = deep.cast(); sk = c["skin"]; f = figure("horse")
    ja, jv = deep.spray_jets()                                      # spray: its jets fan out ahead of the head, in order
    lw = np.stack([0.55 + 0.5 * jv, 0.55 * np.sin(ja) * (0.3 + 0.7 * jv), 0.5 * np.cos(ja) * (0.3 + 0.7 * jv)], -1)
    lw[sk.ids] = np.stack([(0.42 - np.clip(sk.s, 0, 1)) * 2.0, -np.clip(sk.b / 260.0, -1, 1) * 0.6, np.clip(sk.z / 260.0, -1, 1) * 0.5], -1)
    lh = F.rand_sphere(m, k_(13)) * 0.9
    x, y = f["x"], f["y"]
    lh[f["ids"]] = np.stack([x / 760, -(y + 560) / 560, 0.4 * (F.rand(m, k_(11))[f["ids"]] * 2 - 1)], -1)
    return lw, lh


def flock(m, t, center, heading, dims, seed=3, local=None, waves=1.0, curl_amt=0.35, up=(0.0, 0.0, -1.0)):
    """flights.flock with an explicit world up (the engine's assumes the page's -y; over the sea, up is -z).
    A thick, folded sheet with a ragged breathing outline and density waves running nose to tail."""
    c = np.asarray(center, float); hd = np.asarray(heading, float); hd = hd / max(np.linalg.norm(hd), 1e-9)
    up = np.asarray(up, float); side = np.cross(hd, up)
    if np.linalg.norm(side) < 1e-6: side = np.array([0.0, 1.0, 0.0])
    side /= np.linalg.norm(side); up = np.cross(side, hd)
    b = np.asarray(local, float)
    b = b + 0.08 * F.curl(b * 300.0, t, scale=320.0, speed=0.45, seed=seed + 5)
    x, y, z = b[:, 0], b[:, 1], b[:, 2]
    fold = 0.30 * np.sin(2.1 * x + 1.25 * t + seed) + 0.10 * np.sin(3.7 * z - 0.8 * t)
    y = 0.75 * y + fold * (0.6 + 0.4 * np.cos(1.3 * z + 0.5 * t))
    z = 0.85 * z + 0.25 * np.cos(1.7 * x - 0.9 * t)
    x = x + waves * 0.10 * np.sin(3.0 * x - t * 5.0)
    p = (x * dims[0])[:, None] * hd + (y * dims[1])[:, None] * up + (z * dims[2])[:, None] * side
    p = p + curl_amt * dims[1] * F.curl(p + c, t, scale=dims[1] * 0.9, speed=0.8, seed=seed)
    return c[None] + p


def flock_state(t, base):
    """the murmuration that the whale becomes: one folded sheet that wheels over the sea and settles into the horse"""
    m = B.mat(); lw, lh = _flock_local()
    w = float(F.sss((t - 10.7) / 0.6))
    loc = lw * (1 - w) + lh * w
    c = _flock_center(t); hd = _flock_center(t + 0.05) - c
    dims = np.array([1250.0, 260.0, 110.0]) * (1 - w) + np.array([700.0, 420.0, 90.0]) * w        # a ribbon, then the horse
    return flock(m, t, c, hd, tuple(dims), seed=k_(13), local=loc, waves=0.8, curl_amt=0.05)


@functools.lru_cache(maxsize=1)
def _depart():
    """the whale comes apart head first, the spray around it a moment later"""
    m = B.mat(); c = deep.cast(); sk = c["skin"]
    d = 0.02 + 0.18 * F.rand(m, k_(14))
    d[sk.ids] = 0.30 * np.clip(sk.s, 0, 1) + 0.05 * F.rand(m, k_(14))[sk.ids]
    return d


def state(t):
    if t >= REST: return final_form(t)
    m = B.mat(); flock, sea, home_fall = pools()
    a = deep.final_form(t) if t < 11.55 else None
    st = (a.copy() if a is not None else final_form(t))
    st.camera = camera(t); st.look = look(t); st.u = st.v = None
    if st.roll is None: st.roll = np.zeros(m.n, np.float32)
    st = sea_state(t, st)
    prev_i, next_i = _segment(t)
    # ---- the murmuration: from the breach (B2) into the flock, then into the horse
    if t < BEATS[0]:
        P = flock_state(t, st)
        g = F.sss(F.clamp01((t - T0 - _depart()) / 0.40))[flock]
        rel = F.clamp01((t - (BEATS[0] - FLIGHT)) / FLIGHT)
        src = st.pos[flock].astype(np.float64)
        Pf = src * (1 - g[:, None]) + P[flock] * g[:, None] + (np.sin(np.pi * g) * 40)[:, None] * F.curl(src, t, scale=400, speed=0.5, seed=k_(15))
        cflock = PAL["ivory"] * 0.55 + m.syntax[flock] * 0.45
        st.color[flock] = st.color[flock] * (1 - g[:, None]) + cflock * g[:, None]
        st.bright[flock] = st.bright[flock] * (1 - g) + 0.72 * g
        st.weight[flock] = st.weight[flock] * (1 - g) + 0.24 * g
        st.scale[flock] = st.scale[flock] * (1 - g) + 1.0 * g
        st.alpha[flock] = st.alpha[flock] * (1 - g) + g
        st.roll[flock] = st.roll[flock] * (1 - g)
        if rel > 0:
            Bp = pose_all("horse", t)
            st = _fly(st, flock, Pf, Bp, t, BEATS[0])
        else:
            st.pos[flock] = Pf
        return st
    # ---- on stage: the current animal, and the flight into the next
    cur = pose_all(NAMES[prev_i], t)
    nxt = None
    if next_i is not None and t >= BEATS[next_i] - FLIGHT:
        nxt = pose_all(NAMES[next_i], t)
    st = _apply(st, flock, cur)
    if nxt is not None:
        st = _fly(st, flock, cur[0][flock], nxt, t, BEATS[next_i])
    return st


def _apply(st, ids, pose):
    pos, roll, col, br, wt, sc, al = pose
    st.pos[ids] = pos[ids]; st.roll[ids] = roll[ids]; st.color[ids] = np.clip(col[ids], 0, 2); st.bright[ids] = br[ids]
    st.weight[ids] = wt[ids]; st.scale[ids] = sc[ids]; st.alpha[ids] = al[ids]
    return st


def _fly(st, ids, src, dst, t, t_land):
    """one quarter-second flight of the whole flock from where it is to the next animal, landing on the beat.
    Departures are staggered from the top of the new figure down, so it is drawn in like a stroke of a pen."""
    m = B.mat(); pos, roll, col, br, wt, sc, al = dst
    order = flights.order_by(m, pos, direction=(0.25, 0.0, 1.0), noise=0.15, k=k_(20))[ids]
    t0 = t_land - FLIGHT + 0.10 * order                                  # staggered departures, every glyph lands on the beat
    p = F.sss(F.clamp01((t - t0) / (t_land - t0)))
    env = np.sin(np.pi * p)[:, None]
    P = src * (1 - p[:, None]) + pos[ids] * p[:, None]
    P = P + env * (np.array([0, 0, -110.0]) + 140 * F.curl(P, t, scale=300, speed=0.8, seed=k_(21)))
    w = p
    st.pos[ids] = P
    st.color[ids] = st.color[ids] * (1 - w[:, None]) + np.clip(col[ids], 0, 2) * w[:, None]
    st.bright[ids] = st.bright[ids] * (1 - w) + br[ids] * w + 0.5 * env[:, 0]
    st.weight[ids] = st.weight[ids] * (1 - w) + wt[ids] * w
    st.scale[ids] = st.scale[ids] * (1 - w) + sc[ids] * w
    st.alpha[ids] = st.alpha[ids] * (1 - w) + al[ids] * w
    st.roll[ids] = st.roll[ids] * (1 - w) + roll[ids] * w
    return st


def final_form(t):
    """B3: the stag at rest over the dusk sea, antlers grown, breathing; valid for t in [15.5, 17.5]"""
    m = B.mat(); flock, sea, home_fall = pools()
    t_ = max(t, REST)
    st = B.blank(m, stage_camera(t), stage_look(t))
    st.roll = np.zeros(m.n, np.float32); st.alpha = np.ones(m.n, np.float32)
    st = sea_state(max(t, 11.5), st)
    st.camera = stage_camera(t)
    pose = pose_all("stag", t_)
    st = _apply(st, flock, pose)
    st.pos = st.pos.astype(np.float32); st.color = st.color.astype(np.float32); st.bright = st.bright.astype(np.float32)
    st.weight = st.weight.astype(np.float32); st.scale = st.scale.astype(np.float32); st.alpha = st.alpha.astype(np.float32)
    st.roll = st.roll.astype(np.float32)
    return st
