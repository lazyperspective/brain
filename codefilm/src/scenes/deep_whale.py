"""scenes/deep_whale.py -- the humpback of THE DEEP, made of its own code.

The whale is typeset once and posed every frame.  Its skin is four charts of text, each set with shapes.fill into a
2D outline and then lifted onto the body:

  side     the near flank, seen from the side: snout to peduncle, with the knobbed head, the gape and the hump
  belly    the underside, typeset in rows that run from chin to tail, so the rows of text ARE the throat pleats
  pecs     two pectoral fins a third of the body long, white, with a scalloped (tubercled) leading edge
  fluke    the tail, a horizontal blade with a serrated trailing edge, pale below and dark above

and a fifth, the eye: rings of text around the eye whose size grows with their radius (log-polar), so the eye is
self-similar.  From across the sea it is a dark bead; pushed into, the iris is ring after ring of legible code.

Posing: the spine follows the path the head has swum (so turns bend the body), a travelling dorsoventral wave grows
toward the tail (a whale beats up and down, not side to side), the flukes pitch with the slope of that wave, and the
pectorals scull.  Shading is done per frame from world-space normals: sunlight from the surface, countershading
(steel back, pale belly), a rim of light where the skin turns away, and weight as the brush.
"""
import functools
from dataclasses import dataclass
import numpy as np
from .. import boundaries as B
from ..engine import style as S, fields as F, shapes

L = 2300.0                                       # body length, snout to fluke notch, in world px
SC = 1.22                                        # glyph scale of the skin

# ---- the body profile, as fractions of L along the body (s = 0 at the snout)
PS = np.array([0, .012, .04, .08, .14, .20, .28, .36, .46, .56, .64, .72, .80, .87, .92, .955])
PTOP = np.array([.004, .014, .026, .038, .052, .064, .077, .086, .090, .087, .078, .062, .044, .030, .021, .015])
PBOT = np.array([.006, .021, .039, .057, .075, .090, .104, .110, .106, .094, .076, .057, .038, .025, .016, .012])
PWID = np.array([.010, .028, .044, .056, .066, .074, .082, .086, .084, .076, .062, .044, .026, .016, .011, .008])
S_END = PS[-1]                                   # the spine ends where the flukes begin
EYE_S, EYE_B, EYE_R = 0.262, 0.018, 0.0085      # the eye: along the body, below the spine, radius (all x L)
EYE_ZONE = 0.040                                 # radius of the eye's ring-set skin (x L)
GAPE_END = 0.245                                 # the corner of the mouth
PEC_S, PEC_B = 0.305, 0.062                      # pectoral root
PEC_LEN = 0.31                                   # a third of the body: Megaptera, "big wing"
FLUKE_SPAN = 0.30
Q_CUT = 0.70                                     # where the flank chart hands over to the belly chart


def _bumps(s, centers, radius):
    """semicircular knobs (tubercles) of the given radius at the given centres, as an added height"""
    d = (np.asarray(s)[..., None] - np.asarray(centers)[None]) / radius
    return (radius * np.sqrt(np.clip(1 - d * d, 0, 1))).max(-1)


KNOB_TOP = 0.016 + 0.0155 * np.arange(10)       # tubercles along the top of the rostrum
KNOB_JAW = 0.020 + 0.0170 * np.arange(8)        # and along the lower lip


def top(s):
    s = np.asarray(s, float)
    t = np.interp(s, PS, PTOP)
    t = t + 0.024 * F.ss(s, .600, .652) * (1 - F.ss(s, .652, .684))       # the small, falcate dorsal fin
    t = t + 0.006 * np.exp(-((s - .58) / .03) ** 2)                         # the hump in front of it
    t = t + _bumps(s, KNOB_TOP, 0.0052) * (s < 0.18)
    return t * L


def bot(s):
    s = np.asarray(s, float)
    b = np.interp(s, PS, PBOT)
    b = b + _bumps(s, KNOB_JAW, 0.0045) * (s < 0.16)
    return b * L


def wid(s):
    return np.interp(np.asarray(s, float), PS, PWID) * L


def gape(s):
    """the mouth line below the spine (x L): from the snout tip, arching down to the corner of the mouth"""
    s = np.asarray(s, float); x = np.clip(s / GAPE_END, 0, 1)
    return (0.004 + 0.040 * x ** 1.35 - 0.006 * np.sin(np.pi * x)) * L


# ---- 2D outlines.  Fill coordinates: X runs toward the snout (so text reads nose-ward), Y is down (ventral).
def side_sdf(X, Y):
    a = L - X; s = a / L
    tp, bt = top(s), bot(s)
    cut = bt * (Q_CUT + (1 - Q_CUT) * F.ss(s, 0.70, 0.79))                 # the belly chart takes the underside
    d = np.maximum(-Y - tp, Y - cut)
    d = np.maximum(d, np.maximum(-a, a - S_END * L))
    return d


def belly_half(s):
    """half-width of the belly chart: the lateral extent of the underside below the hand-over line"""
    q = Q_CUT + (1 - Q_CUT) * F.ss(s, 0.70, 0.79)
    return wid(s) * np.sqrt(np.clip(1 - q * q, 0, 1))


def belly_sdf(X, Y):
    a = L - X; s = a / L
    d = np.abs(Y) - belly_half(s)
    return np.maximum(d, np.maximum(0.012 * L - a, a - 0.79 * L))


def pec_shape(r):
    """pectoral fin in its own plane: r along the span (0..1); returns (leading edge, trailing edge) chord offsets x L.
    The leading edge carries the tubercles that scallop it."""
    r = np.asarray(r, float)
    sweep = 0.030 * r ** 2                                                   # the fin curves back toward its tip
    chord = 0.072 * np.clip(1 - r ** 3.2, 0, 1) ** 0.55 * (0.78 + 0.22 * F.ss(r, 0.0, 0.22)) + 0.003
    knobs = 0.0048 * np.maximum(np.sin(np.pi * (r * 10.5 + 0.2)), 0) ** 0.7 * F.ss(r, 0.06, 0.16) * (1 - F.ss(r, 0.88, 0.98))
    le = -0.36 * chord - knobs
    te = 0.64 * chord * (1 - 0.12 * np.sin(np.pi * np.clip(r, 0, 1)))     # trailing edge gently concave
    return le + sweep, te + sweep


def pec_sdf(X, Y):
    r = X / (PEC_LEN * L); le, te = pec_shape(r)
    d = np.maximum(le * L - Y, Y - te * L)
    return np.maximum(d, np.maximum(-X, X - PEC_LEN * L))


def fluke_shape(y):
    """fluke seen from below: y is the lateral position (-1..1 of the half span); returns (leading, trailing) edges,
    measured backward from the root, x L.  Swept-back leading edge; serrated trailing edge with a notch."""
    y = np.abs(np.asarray(y, float))
    le = 0.010 + 0.070 * y ** 1.7
    te = 0.052 + 0.034 * y ** 2.2 - 0.013 * np.exp(-(y / 0.07) ** 2)
    serr = 0.0055 * np.abs(np.sin(np.pi * 6.5 * y)) ** 0.7 * F.ss(y, 0.12, 0.25)  # the scalloped trailing edge
    te = te + serr
    tip = 0.081 + 0.004 * (1 - y)
    return le, np.minimum(te, tip + 0.03 * (1 - y))


def fluke_sdf(X, Y):
    h = FLUKE_SPAN / 2 * L; y = X / h; le, te = fluke_shape(y)
    d = np.maximum(le * L - Y, Y - te * L)
    return np.maximum(d, np.abs(X) - h)


@dataclass
class Skin:
    ids: np.ndarray       # glyph ids
    part: np.ndarray      # 0 side, 1 belly, 2 near pec, 3 far pec, 4 fluke, 5 eye
    s: np.ndarray         # along the body (x L) for body glyphs
    b: np.ndarray         # vertical offset (px, + ventral) for body glyphs; chord offset for fins
    z: np.ndarray         # lateral offset (px, + toward the whale's right) for body glyphs; span offset for fins
    edge: np.ndarray      # signed distance to the chart outline (px, negative inside)
    row: np.ndarray       # text row (pleats)
    ring: np.ndarray      # eye: ring radius in px (0 elsewhere)
    scale: np.ndarray
    noise: np.ndarray     # a fixed mottle per glyph
    n_body: int
    th: np.ndarray = None # eye: angle of the glyph around the eye


def _lift_side(X, Y):
    a = L - X; s = a / L; tp, bt = top(s), bot(s); w = wid(s)
    q = np.where(Y < 0, -Y / np.maximum(tp, 1e-6), Y / np.maximum(bt, 1e-6))
    z = w * np.sqrt(np.clip(1 - q * q, 0, 1))
    return s, Y, z


def _eye_rings(m, ids):
    """the eye: rings of text whose glyph size is proportional to their radius (log-polar).  Ring n has radius
    r0 * g**n, and every ring holds the same number of glyphs, so the pattern is self-similar under zoom."""
    k = SC / (EYE_ZONE * L)                       # glyph scale per px of radius: matches the skin at the zone edge
    r0, rmax = 1.4, EYE_ZONE * L
    g = 1 + S.LH * k * 0.92                    # ring spacing: one line height
    rings = []; r = r0
    while r < rmax:
        rings.append(r); r *= g
    out_ids, out_r, out_th = [], [], []
    p = 0
    for i, r in enumerate(rings):
        sl = shapes.ring(m, ids[p:], (0, 0, 0), (0, 0, 1), r, scale=k * r, gap=0.4, inward=False,
                         phase=0.37 * i)
        n = len(sl.ids); out_ids.append(sl.ids); out_r.append(np.full(n, r))
        out_th.append(np.arctan2(sl.pos[:, 1], sl.pos[:, 0])); p += n
    return np.concatenate(out_ids), np.concatenate(out_r), np.concatenate(out_th), k


@functools.lru_cache(maxsize=1)
def banner_mask():
    """glyphs on banner-comment lines (# ==== / # ----): typeset inside a silhouette they read as a seam, so forms skip
    them and they live in the sea and the plankton instead"""
    m = B.mat()
    key = m.file.astype(np.int64) * 100000 + m.line
    _, inv = np.unique(key, return_inverse=True)
    rule = np.isin(m.ch, ["=", "-", "~", "*", "_"])
    frac = np.bincount(inv, rule) / np.maximum(np.bincount(inv), 1)
    return frac[inv] > 0.6


@functools.lru_cache(maxsize=1)
def skin(start_frac=0.0, exclude=None):
    """typeset the whale once.  `exclude` is a boolean mask (as bytes) of glyphs other parts of the scene own."""
    m = B.mat(); al = shapes.Allocator(m, start_frac)
    if exclude is not None: al.used |= np.frombuffer(exclude, bool)
    al.used |= banner_mask()
    parts = []
    # the eye first, so that the eye's rings are the start of the run: the code nearest the whale's own definition
    eids, er, eth, ek = _eye_rings(m, al.peek())
    al.take(eids)
    ex = (1 - EYE_S) * L; ey = EYE_B * L
    X = ex + er * np.cos(eth); Y = ey + er * np.sin(eth)
    s, b, z = _lift_side(X, Y)
    parts.append((eids, 5, s, b, z, er - EYE_ZONE * L, np.zeros(len(eids), int), er, ek * er))
    # the flank, with the eye zone cut out of it
    def side_cut(X, Y):
        return np.maximum(side_sdf(X, Y), EYE_ZONE * L - np.hypot(X - ex, Y - ey))
    sl = shapes.fill(m, al.peek(), side_cut, (0, -0.12 * L, L, 0.12 * L), scale=SC, gap=0.3, aspect=0.86); al.take(sl.ids)
    s, b, z = _lift_side(sl.x, sl.y)
    parts.append((sl.ids, 0, s, b, z, side_sdf(sl.x, sl.y), sl.row, 0 * s, np.full(len(s), SC)))
    # the belly: rows run chin to tail, one row of text per throat pleat
    sl = shapes.fill(m, al.peek(), belly_sdf, (0, -0.07 * L, L, 0.07 * L), scale=SC * 0.95, gap=0.35, aspect=1.22)
    al.take(sl.ids)
    a = L - sl.x; s = a / L; zz = -sl.y; w = wid(s)
    q = np.sqrt(np.clip(1 - (zz / np.maximum(w, 1e-6)) ** 2, 0, 1)); b = q * bot(s)
    parts.append((sl.ids, 1, s, b, zz, belly_sdf(sl.x, sl.y), sl.row, 0 * s, np.full(len(s), SC * 0.95)))
    n_body = sum(len(p[0]) for p in parts)
    # pectoral fins (near, far): rows along the span
    for part in (2, 3):
        sl = shapes.fill(m, al.peek(), pec_sdf, (0, -0.04 * L, PEC_LEN * L, 0.07 * L), scale=SC * 0.9, gap=0.3)
        al.take(sl.ids)
        parts.append((sl.ids, part, sl.x / (PEC_LEN * L), sl.y, 0 * sl.x, pec_sdf(sl.x, sl.y), sl.row, 0 * sl.x,
                      np.full(len(sl.x), SC * 0.9)))
    # the fluke: rows along the span, chord backward
    h = FLUKE_SPAN / 2 * L
    sl = shapes.fill(m, al.peek(), fluke_sdf, (-h, 0, h, 0.13 * L), scale=SC * 0.95, gap=0.3); al.take(sl.ids)
    parts.append((sl.ids, 4, sl.x / h, sl.y, sl.x, fluke_sdf(sl.x, sl.y), sl.row, 0 * sl.x, np.full(len(sl.x), SC * 0.95)))
    cat = lambda i: np.concatenate([p[i] for p in parts])
    ids = cat(0)
    part = np.concatenate([np.full(len(p[0]), p[1]) for p in parts])
    th = np.zeros(len(ids)); th[:len(eids)] = eth
    return Skin(ids, part, cat(2), cat(3), cat(4), cat(5), cat(6), cat(7), cat(8),
                _mottle(cat(2), cat(3), cat(4), part), n_body, th)


def _mottle(s, b, z, part):
    p = np.stack([s * L, b, z + 1000 * part], -1)
    return 0.5 + 0.5 * F.noise(p, 0.0, scale=70.0, seed=104)


# ---------------------------------------------------------------------------------------------------------------
# the spine: a path the head has swum, sampled by arc length, plus the travelling wave
# ---------------------------------------------------------------------------------------------------------------
NS = 160
SG = np.linspace(0.0, S_END, NS)                  # spine samples along the body (x L)


def frames_along(P, right_ref):
    """orthonormal frames (forward to the snout, ventral, right) along a polyline P (NS,3) ordered snout -> tail"""
    Fw = np.gradient(-P, axis=0); Fw /= np.linalg.norm(Fw, axis=1, keepdims=True)
    R = right_ref - (right_ref * Fw).sum(1, keepdims=True) * Fw; R /= np.linalg.norm(R, axis=1, keepdims=True)
    D = np.cross(Fw, R)                                                       # ventral = forward x right
    return Fw, D, R


@dataclass
class Pose:
    P: np.ndarray        # (NS,3) spine points
    Fw: np.ndarray
    D: np.ndarray
    R: np.ndarray
    pec: tuple           # ((alpha, beta) near, (alpha, beta) far): fin stroke angles
    fluke: float         # extra fluke pitch (radians)
    gape: float          # 0 closed .. 1 open (throat distension)
    t: float
    iris: float = 0.0    # how far the iris rings have turned (radians); alternate rings turn the other way


def spine_from_path(path_fn, t, speed_hint, wave_amp, wave_phase, roll=0.0, right_hint=(0.0, 1.0, 0.0)):
    """spine at time t.  path_fn(times) -> (k,3) positions of the snout; the body follows the snout's own track, found
    by arc length, so the whale bends through its turns.  The dorsoventral wave grows from the shoulders to the tail."""
    taus = t - np.linspace(0, 1.0, 241) ** 1.0 * (S_END * L / max(speed_hint, 60.0)) * 2.2
    H = path_fn(taus)
    seg = np.linalg.norm(np.diff(H, axis=0), axis=1); arc = np.r_[0, np.cumsum(seg)]
    want = SG * L
    if arc[-1] < want[-1]:                                                     # path too short: extend straight back
        back = H[-1] + (H[-1] - H[-2]) / max(seg[-1], 1e-6) * (want[-1] - arc[-1] + 1)
        H = np.vstack([H, back]); arc = np.r_[arc, want[-1] + 1]
    P = np.stack([np.interp(want, arc, H[:, k]) for k in range(3)], -1)
    rr = np.asarray(right_hint, float)
    Fw, D, R = frames_along(P, rr)
    if roll:
        c, s_ = np.cos(roll), np.sin(roll); R, D = R * c + D * s_, D * c - R * s_
    env = F.ss(SG, 0.30, 0.95) ** 1.5
    wv = wave_amp * env * np.sin(wave_phase - 5.2 * SG) - wave_amp * 0.25 * np.sin(wave_phase - 0.5)
    P = P + wv[:, None] * D
    Fw, D2, R2 = frames_along(P, R.mean(0) if True else rr)
    # keep the roll: re-project R onto the new frames
    R2 = R - (R * Fw).sum(1, keepdims=True) * Fw; R2 /= np.linalg.norm(R2, axis=1, keepdims=True); D2 = np.cross(Fw, R2)
    return P, Fw, D2, R2


def _rot(v, axis, ang):
    """rotate vectors v (n,3) about unit axes (n,3) by angles (n,)"""
    c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
    return v * c + np.cross(axis, v) * s + axis * (axis * v).sum(1, keepdims=True) * (1 - c)


def _interp_frames(pose, s):
    i = np.clip(s / S_END * (NS - 1), 0, NS - 1.0001); i0 = np.floor(i).astype(int); f = (i - i0)[:, None]
    lerp = lambda A: A[i0] * (1 - f) + A[i0 + 1] * f
    return lerp(pose.P), lerp(pose.Fw), lerp(pose.D), lerp(pose.R)


def place(pose):
    """world positions, outward normals and baseline directions of every skin glyph for this pose"""
    sk = skin_cached(); n = len(sk.ids)
    pos = np.zeros((n, 3)); nrm = np.zeros((n, 3)); udir = np.zeros((n, 3))
    body = sk.part <= 1; eye = sk.part == 5; bodyish = body | eye
    s = np.where(bodyish, sk.s, 0.0)
    eb, ez = sk.b, sk.z
    if eye.any() and pose.iris:                                               # the iris rings turn, alternately
        ex, ey = (1 - EYE_S) * L, EYE_B * L
        ring_k = np.round(np.log(np.maximum(sk.ring, 1.4) / 1.4) / np.log(1 + S.LH * SC / (EYE_ZONE * L) * 0.92))
        turn = pose.iris * np.where(ring_k % 2 == 0, 1.0, -0.7) * np.exp(-sk.ring / (EYE_R * L * 1.5))
        thn = sk.th + turn
        X = ex + sk.ring * np.cos(thn); Y = ey + sk.ring * np.sin(thn)
        s2, b2, z2 = _lift_side(X, Y)
        s = np.where(eye, s2, s); eb = np.where(eye, b2, sk.b); ez = np.where(eye, z2, sk.z)
    P, Fw, D, R = _interp_frames(pose, s)
    # throat distension: the pleated belly balloons a little when the whale lunges
    swell = 1 + 0.35 * pose.gape * F.ss(s, 0.03, 0.12) * (1 - F.ss(s, 0.42, 0.6))
    bb = np.where(eb > 0, eb * swell, eb)
    pos[bodyish] = (P + bb[:, None] * D + ez[:, None] * R)[bodyish]
    tp, bt, w = top(s), bot(s) * swell, wid(s)
    av = np.where(eb < 0, tp, bt)
    nn = (bb / np.maximum(av, 1) ** 2)[:, None] * D + (ez / np.maximum(w, 1) ** 2)[:, None] * R
    taper = np.gradient(np.interp(SG, PS, (PTOP + PBOT) / 2))[np.clip((s / S_END * (NS - 1)).astype(int), 0, NS - 1)]
    nn = nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9) + (taper * 8)[:, None] * Fw
    nrm[bodyish] = nn[bodyish]
    udir[bodyish] = Fw[bodyish]
    if eye.any():                                                             # rings run around the eye
        ex, ey = (1 - EYE_S) * L, EYE_B * L
        th = np.arctan2(eb[eye] - ey, (L - s[eye] * L) - ex)
        tang = (-np.sin(th))[:, None] * (-Fw[eye]) + np.cos(th)[:, None] * D[eye]
        udir[eye] = -tang
    # pectorals: hinged at the shoulder, sculling
    for part, side in ((2, 1.0), (3, -1.0)):
        sel = sk.part == part
        if not sel.any(): continue
        Pr, Fr, Dr, Rr = _interp_frames(pose, np.full(sel.sum(), PEC_S))
        al, be = pose.pec[0] if side > 0 else pose.pec[1]
        root = Pr + (PEC_B * L) * Dr + side * (wid(PEC_S) * 0.72) * Rr
        A = -0.40 * Fr + 0.80 * Dr + side * 0.45 * Rr; A /= np.linalg.norm(A, axis=1, keepdims=True)
        A = _rot(A, Fr, np.full(sel.sum(), -side * al)); A = _rot(A, Dr, np.full(sel.sum(), side * be))
        C = -Fr - (-Fr * A).sum(1, keepdims=True) * A; C /= np.linalg.norm(C, axis=1, keepdims=True)
        rr = sk.s[sel] * PEC_LEN * L
        bend = (0.10 * al) * (sk.s[sel] ** 2) * PEC_LEN * L                   # the fin flexes as it strokes
        N = np.cross(A, C)
        pos[sel] = root + rr[:, None] * A + sk.b[sel][:, None] * C + bend[:, None] * N
        nrm[sel] = N * side; udir[sel] = A
    sel = sk.part == 4
    if sel.any():                                                             # the fluke, pitched by the wave
        P, Fw, D, R = pose.P[-1], pose.Fw[-1], pose.D[-1], pose.R[-1]
        slope = pose.fluke
        Fl = Fw * np.cos(slope) + D * np.sin(slope); Dl = np.cross(Fl, R)
        yy = sk.z[sel]; xb = sk.b[sel]
        flex = 0.06 * np.sin(slope) * (np.abs(yy) / (FLUKE_SPAN / 2 * L)) ** 2 * L * 0.25
        pos[sel] = P[None] - xb[:, None] * Fl[None] + yy[:, None] * R[None] + flex[:, None] * Dl[None]
        nrm[sel] = Dl[None]; udir[sel] = R[None]
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    return pos, nrm, udir


_SKIN = {}
def set_skin(sk):
    _SKIN["sk"] = sk

def skin_cached():
    return _SKIN["sk"]


# ---------------------------------------------------------------------------------------------------------------
# the brush
# ---------------------------------------------------------------------------------------------------------------
STEEL_DARK = np.array([0.40, 0.58, 0.88], np.float32)
STEEL = S.DEEP["steel"]
BELLY = S.DEEP["belly"]
FIN_WHITE = np.array([0.90, 0.95, 1.0], np.float32)
RIM = np.array([0.62, 0.92, 1.0], np.float32)
IRIS = [np.array([0.05, 0.03, 0.02]), np.array([0.55, 0.30, 0.10]), np.array([1.0, 0.72, 0.36]), np.array([0.95, 0.85, 0.55])]


def shade(pose, pos, nrm, cam_pos, light_dir, light=1.0):
    """colour, brightness and weight of every skin glyph: countershading x sunlight + rim, weight as the brush"""
    m = B.mat(); sk = skin_cached(); n = len(sk.ids)
    V = np.asarray(cam_pos, float)[None] - pos; V /= np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)
    ndl = (nrm * light_dir[None]).sum(1)
    fac = (nrm * V).sum(1)
    part = sk.part
    # countershading on the body: dark above, pale below, with a mottled, irregular boundary
    tp = np.maximum(top(sk.s), 1); bt = np.maximum(bot(sk.s), 1)
    v = np.where(sk.b < 0, sk.b / tp, sk.b / bt)                           # -1 dorsal ridge .. +1 keel
    v = np.where(part == 1, 1.0 - 0.3 * np.abs(sk.z) / np.maximum(wid(sk.s), 1), v)
    pale = F.ss(v + 0.35 * (sk.noise - 0.5), 0.05, 0.55)
    pale = np.where(sk.s < 0.24, np.maximum(pale, F.ss(v, -0.05, 0.4) * 0.8), pale)   # pale chin and throat
    alb = STEEL_DARK[None] * (1 - pale[:, None]) + BELLY[None] * pale[:, None]
    alb = alb * (0.75 + 0.5 * sk.noise[:, None])                              # mottling and scars
    # pectorals: white, with a little steel at the root and on the upper surface
    fin = (part == 2) | (part == 3)
    finc = FIN_WHITE[None] * (0.82 + 0.25 * sk.noise[:, None]) * (1 - 0.35 * F.ss(0.12 - sk.s, 0, 0.12))[:, None]
    alb = np.where(fin[:, None], finc, alb)
    # fluke: from below, pale with a dark serrated rim and dark spots; from above, dark
    fl = part == 4
    below = F.ss(-(nrm * V).sum(1), -0.1, 0.1)                                # 1 when we see its ventral face
    rim = F.ss(sk.edge, -0.012 * L, -0.002 * L)
    under = FIN_WHITE[None] * (0.85 - 0.75 * rim - 0.4 * F.ss(sk.noise, 0.7, 0.8))[:, None]
    over = STEEL_DARK[None] * (0.9 + 0.3 * sk.noise[:, None])
    flc = under * below[:, None] + over * (1 - below[:, None])
    alb = np.where(fl[:, None], flc, alb)
    lam = np.clip((ndl + 0.45) / 1.45, 0, 1)                                 # wrapped: water scatters the sun
    lum = 0.70 + 0.62 * lam ** 1.2 + 0.18 * np.clip(-ndl, 0, 1)              # sun from above, bounce from below
    rimv = (1 - np.abs(fac)) ** 4 * F.ss(ndl, -0.2, 0.5)
    col = alb * lum[:, None] + RIM[None] * (0.28 * rimv)[:, None]
    # tubercles: knobs on the head catch the light and throw a little shadow
    knob = np.zeros(n)
    body = part <= 1
    hd = body & (sk.s < 0.2)
    if hd.any():
        kd = np.min(np.abs(sk.s[hd, None] - np.r_[KNOB_TOP, KNOB_JAW][None]), axis=1) * L
        knob[hd] = np.exp(-(kd / 10.0) ** 2) * (F.ss(-np.abs(sk.b[hd] + top(sk.s[hd]) * 0.75), -40, -5)
                                               + F.ss(-np.abs(sk.b[hd] - gape(sk.s[hd]) - 0.02 * L), -40, -5))
    # side-of-head knobs scattered on the rostrum, in rows like real ones
    hd2 = (part == 0) & (sk.s < 0.21) & (sk.b < gape(sk.s))
    knob += hd2 * (np.sin(sk.s * L / 22.0 + 1.3) * np.sin(sk.b / 17.0) > 0.75) * 0.8
    col = col * (1 + 0.65 * knob[:, None])
    # the gape: a dark line of the mouth
    mouth = (part == 0) & (sk.s < GAPE_END + 0.01)
    md = np.abs(sk.b - gape(sk.s))
    mline = mouth * np.exp(-(md / 7.0) ** 2) * F.ss(sk.s, 0.004, 0.02)
    col = col * (1 - 0.8 * mline[:, None])
    # pleats on the flank too: every other text row dimmed from the chin to the navel
    pleat_zone = F.ss(sk.s, 0.03, 0.08) * (1 - F.ss(sk.s, 0.46, 0.58))
    pl = ((part == 1) | ((part == 0) & (sk.b > gape(sk.s) + 6))) * pleat_zone
    col = col * (1 - 0.42 * pl[:, None] * (sk.row % 2 == 1)[:, None])
    # the eye
    eye = part == 5
    if eye.any():
        r = sk.ring[eye] / (EYE_R * L)
        th_e = np.arctan2(*(_eye_xy(sk)[eye][:, ::-1].T))
        iris = F.ramp(r, [0.0, 0.32, 0.55, 0.95], IRIS)
        iris = iris * (0.75 + 0.35 * (0.5 + 0.5 * np.sin(th_e * 23 + r * 9)))[:, None]   # the iris's fibres
        lid = F.ss(r, 1.0, 1.2) * (1 - F.ss(r, 1.6, 2.6))
        skin_c = col[eye]
        wr = 0.9 + 0.14 * np.cos(np.log(np.maximum(sk.ring[eye], 1)) * 9.0) * (1 - F.ss(r, 2.5, 4.5))   # wrinkles around the eye
        ce = np.where((r < 1.0)[:, None], iris, skin_c * (wr * (1 - 0.55 * lid))[:, None])
        rimlid = np.exp(-((r - 1.08) / 0.09) ** 2)
        ce = ce + np.array([0.55, 0.65, 0.75])[None] * (0.25 * rimlid)[:, None]
        # the catchlight, toward the light
        hx, hy = _eye_xy(sk)[eye].T
        cl = np.exp(-(((hx / (EYE_R * L)) + 0.30) ** 2 + ((hy / (EYE_R * L)) + 0.32) ** 2) / 0.006)
        ce = ce + np.array([1.0, 0.97, 0.9])[None] * (1.2 * cl)[:, None]
        col[eye] = ce
    lumc = col.max(1)
    # edge light: a thin bright rim around every chart's outline where it is the true silhouette
    edge = F.ss(sk.edge, -12.0, -3.0) * np.where(part <= 1, (sk.b < 0) * 1.0, np.where(part == 5, 0.0, 0.6))
    col = col + RIM[None] * (0.10 * edge * light)[:, None]
    keep = 0.18
    col = col * (1 - keep) + m.syntax[sk.ids] * keep * np.clip(lumc, 0.25, 1.0)[:, None]
    weight = np.clip(0.42 + 0.6 * np.clip(lumc, 0, 1.1) ** 1.2, 0, 1)                   # dark skin is still dense ink
    bright = 1.2 + 0.5 * np.clip(lumc, 0, 1.25) + 0.05 * edge
    if eye.any():
        r = sk.ring[eye] / (EYE_R * L)
        weight[eye] = np.where(r < 1.0, 0.55 + 0.4 * (r > 0.32), weight[eye])
        bright[eye] = bright[eye] + np.where(r < 1, 0.15, 0)
    return np.clip(col, 0, 1.6).astype(np.float32), (bright * light).astype(np.float32), weight.astype(np.float32)


def _eye_xy(sk):
    """each glyph's offset from the eye centre in the flank's 2D chart (px), for eye rings"""
    ex, ey = (1 - EYE_S) * L, EYE_B * L
    return np.stack([(L - sk.s * L) - ex, sk.b - ey], -1)


def eye_world(pose):
    s = np.array([EYE_S]); X = (1 - EYE_S) * L; Y = EYE_B * L
    _, b, z = _lift_side(np.array([X]), np.array([Y]))
    P, Fw, D, R = _interp_frames(pose, s)
    return (P + b[:, None] * D + z[:, None] * R)[0], R[0], Fw[0], D[0]
