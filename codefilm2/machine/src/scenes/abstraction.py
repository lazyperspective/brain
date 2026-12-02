"""scenes/abstraction.py -- 16.5 to 22.5 s, ABSTRACTION: the drop.

One idea holds the section together: every form here is the same page of text, mapped.  The page is the tunnel's
own: row k is the run of code that will be ring k of the tunnel at 22.5, and a glyph's place along its row is its
angle on that ring.  So each glyph keeps one address (k, a) all the way through, and every change of form is that
page being bent, wound, flipped, unrolled or rolled up, never a crossfade:

  16.5  THE DROP      the stag detonates on the downbeat.  Each row of the page bursts out of the part of the stag
                      its characters were standing in, as three long lines of code shot out on radial streamlines.
  16.5- FLOW          the burst slows and the streamlines bend into curl noise: rivers of syntax colour that surge
                      forward on every kick, a pulse of light running down each river from its source.
  17.42 WIND          the rivers are wound onto a ball like thread, head first: row k becomes latitude k of a globe.
  18.0  SPHERE        the globe turns.  Its rows sit on Mercator latitudes, so glyphs shrink toward the poles keeping
                      their shape; lit from the upper left, weight is the light, back faces are dim.  Kicks spin it.
  18.5  EVERSION      bar 10: the globe turns inside out.  The front pushes through the middle, every glyph spins on
                      its own vertical axis, and the cool outside becomes a warm, readable inner dome.
  19.5  UNROLL        the dome opens at the front seam and flattens into a vast tilted page.
        INTERFERENCE  three sources ring across that page; glyph weight and brightness are the wave's amplitude, and
                      the fringes sweep through the rows of text in moire.  Each kick sends a fresh ring out.
  20.5  ROSETTE       bar 11: the page rolls up, a conformal map (the complex exponential), until its rows are closed
                      rings: a twelve-fold mandala, guilloche rings crossing each other, petals of light blooming
                      outward from the centre, pulsing with the hats.
  21.45 FOLD          on the kick fill the flat rosette folds back into depth, ring by ring, and the camera dives:
                      from 22.0 the picture is boundaries.tunnel(t), exactly, flying at 1600 px/s.

The scene is designed in camera space: a lens of focal 1150 (the tunnel's) at the origin looking down +z.  The camera
itself travels in world space from the stag's camera to the tunnel's, but since every form is placed relative to it,
that journey is invisible; only the last half second, the dive, is a real move.
"""
import functools
import numpy as np
from .. import boundaries as B
from ..engine import style as S, fields as F
from ..engine.state import GlyphState, Camera, Look
from . import abstraction_kit as K

TAU = 2 * np.pi
T0, T1, T_TUNNEL = 16.5, 22.5, 22.0             # scene range; from T_TUNNEL on it is B.tunnel(t), exactly
FOCAL = 1150.0                                    # the tunnel's lens: the whole scene is composed through it
J = 3                                             # each row bursts out as J rivers
CELLS = TAU * B.T_R / (7 * B.T_SCALE)             # cells around one tunnel ring (a glyph plus its spacing)

# the beat map (120 BPM; kicks every half second, snares on 2 and 4, bars at 16.5, 18.5, 20.5)
DROP = 16.5
WIND = (17.42, 18.02)                             # rivers wind onto the globe; whole on the 18.0 kick + snare
EVERT = 18.5                                      # bar 10: inside out
UNROLL = (19.5, 19.98)                            # the dome opens into a page; interference from 19.5
ROLL = (20.5, 20.98)                              # bar 11: the page rolls up into the rosette
FOLD = (21.3, 22.0)                               # rosette -> tunnel: collapses hot through the kick fill, the dive

WHITE = S.ABSTRACT["white"]
P = S.ABSTRACT
COOL = np.stack([P["kw"], P["bi"], P["op"], P["str"], P["op"], P["bi"], P["kw"]])   # the globe's skin, in bands
WARM = np.stack([P["deco"], P["num"], P["deco"], P["self"], P["num"], P["deco"]])  # the inside of the globe
WHEEL = np.stack([P["kw"], P["self"], P["num"], P["deco"], P["str"], P["op"], P["bi"]])   # the burst's colour wheel


# ================================================================================================================
# addresses: every glyph's row k (its tunnel ring) and its place a along it
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def _units():
    ring, ang0, nr = B._tunnel_layout()
    a = ((ang0 - np.pi) / TAU) % 1.0                 # the tunnel sets ring text at angle pi + 2 pi a (reading order)
    aj = (a + (ring * 0.618034) % 1.0) % 1.0          # where a row splits into rivers turns from row to row, so the
    j = np.minimum((aj * J).astype(int), J - 1)        # rivers' ends never line up on the globe as a seam
    river = ring * J + j
    sig = aj * J - j                                   # 0..1 along its river
    return ring, a, nr, river, sig


def _wheel(x, pal):
    """a cyclic palette lookup, x in turns"""
    n = len(pal); x = (np.asarray(x) % 1.0) * n; i = np.floor(x).astype(int) % n; f = (x - np.floor(x))[:, None]
    f = f * f * (3 - 2 * f)
    return pal[i] * (1 - f) + pal[(i + 1) % n] * f


def _ramp(x, pal):
    x = np.clip(np.asarray(x), 0, 1) * (len(pal) - 1); i = np.minimum(np.floor(x).astype(int), len(pal) - 2)
    f = (x - i)[:, None]; return pal[i] * (1 - f) + pal[i + 1] * f


class Form:
    """a picture in camera space: positions, glyph frames and the brush, per glyph"""
    def __init__(self, P, U, V, s, col, b, w, a=None):
        self.P, self.U, self.V, self.s, self.col, self.b, self.w = P, U, V, s, col, b, w
        self.a = np.ones(len(P)) if a is None else a


def blend(A, Bf, p, pos=None):
    """glyph-wise blend of two forms; frames turn along the shortest rotation"""
    p = np.asarray(p, np.float64); pv = p[:, None] if p.ndim else p
    L = lambda x, y: x * (1 - p) + y * p
    U, V = K.turn(A.U, A.V, Bf.U, Bf.V, p)
    return Form(A.P * (1 - pv) + Bf.P * pv if pos is None else pos, U, V, L(A.s, Bf.s),
                A.col * (1 - pv) + Bf.col * pv, L(A.b, Bf.b), L(A.w, Bf.w), L(A.a, Bf.a))


def _ray(sx, sy, z):
    """camera-space point at depth z that is seen at screen offset (sx, sy) from the centre"""
    return np.stack([sx * z / FOCAL, sy * z / FOCAL, z], -1)


# ================================================================================================================
# the camera: from the stag's to the tunnel's.  Rotation and position blend while nothing depends on them; from 21.4
# the camera sits on the tunnel axis and accelerates to 1600 px/s, reaching it at 22.0 with zero acceleration.
# ================================================================================================================
Z22 = B.T_CAM_Z + B.T_SPEED * (T_TUNNEL - 22.5)   # tunnel camera z at 22.0
DIVE = (21.4, 22.0)


def _zcam(t):
    if t >= DIVE[1]: return Z22 + B.T_SPEED * (t - DIVE[1])
    D = DIVE[1] - DIVE[0]; x = float(np.clip((t - DIVE[0]) / D, 0, 1))
    I = x ** 6 - 3 * x ** 5 + 2.5 * x ** 4              # integral of smootherstep
    return Z22 - B.T_SPEED * D * (0.5 - I)


def _camera(t, focus=1400.0, aperture=3.0):
    cA = _b3_plan()["cam"]
    w = float(F.sss((t - 16.55) / (21.2 - 16.55)))
    RA = cA.basis()
    if w <= 0: R = RA
    elif w >= 1: R = np.eye(3)
    else: R = K.mat_slerp(RA.T, np.eye(3), w).T
    pos = (1 - w) * np.asarray(cA.pos, float) + w * np.array([B.T_AX[0], B.T_AX[1], _zcam(t)])
    near = (1 - w) * cA.near + w * 60.0
    return Camera(pos, pos + R[2] * 1000.0, R[1], focal=FOCAL, focus=focus, aperture=aperture, near=near)


# ================================================================================================================
# B3: whatever form the stag scene hands over, seen through our lens
# ================================================================================================================
def _densest(x, y, w, cell=40.0, blur=2.0):
    """the screen point where the handed-over form is densest and brightest, against the band it stands on: the
    figure, not its ground"""
    from scipy.ndimage import gaussian_filter
    H, xe, ye = np.histogram2d(x, y, bins=(int(1080 / cell), int(1350 / cell)), range=((-540, 540), (-675, 675)), weights=w)
    H = gaussian_filter(H, blur)
    H = H - 0.9 * H.mean(0, keepdims=True)            # a ground or a sea is a band across the frame; a figure is not
    i, j = np.unravel_index(np.argmax(H), H.shape)
    return np.array([(xe[i] + xe[i + 1]) / 2, (ye[j] + ye[j + 1]) / 2])


def _crowd(fm, cell=18.0, cap=7.0):
    """light where many glyphs pile onto one patch of screen is shared out, so crowds glow instead of burning white"""
    z = np.maximum(fm.P[:, 2], 1); x = fm.P[:, 0] / z * FOCAL; y = fm.P[:, 1] / z * FOCAL
    nx, ny = int(1300 / cell), int(1600 / cell)
    ix = np.clip(((x + 650) / cell).astype(int), 0, nx - 1); iy = np.clip(((y + 800) / cell).astype(int), 0, ny - 1)
    w = fm.a * np.clip(fm.b, 0, None)
    cnt = np.bincount(ix * ny + iy, w, minlength=nx * ny)[ix * ny + iy]
    k = np.clip(cap / np.maximum(cnt, 1e-6), 0, 1) ** 0.5
    fm.b = fm.b * k
    return fm


def _localize(st):
    """a state -> camera-space positions and frames, depth scaled so the picture is identical through FOCAL"""
    cam = st.camera; R = cam.basis(); k = FOCAL / cam.focal; n = st.n
    Q = (np.asarray(st.pos, np.float64) - np.asarray(cam.pos, float)) @ R.T; Q[:, 2] *= k
    if st.u is None:
        U = np.tile([1.0, 0.0, 0.0], (n, 1)); V = np.tile([0.0, 1.0, 0.0], (n, 1))
    else:
        U = np.asarray(st.u, np.float64) @ R.T; V = np.asarray(st.v, np.float64) @ R.T; U[:, 2] *= k; V[:, 2] *= k
    if st.roll is not None:
        c, s = np.cos(st.roll)[:, None], np.sin(st.roll)[:, None]; U, V = U * c + V * s, V * c - U * s
    return Q, K.unit(U), K.unit(V)


@functools.lru_cache(maxsize=1)
def _b3_plan():
    """where every river starts: the median screen position of its characters that are visible in the stag"""
    m = B.mat(); st = B.B3(T0); ring, a, nr, river, sig = _units(); R = nr * J
    Q, U, V = _localize(st)
    z = np.maximum(Q[:, 2], 1e-3); sx, sy = Q[:, 0] / z * FOCAL, Q[:, 1] / z * FOCAL
    em = 11 * st.scale * FOCAL / z
    vis = ((Q[:, 2] > 2 * st.camera.near * FOCAL / st.camera.focal) & (np.abs(sx) < 620) & (np.abs(sy) < 760)
           & (st.alpha > 0.05) & (st.alpha * st.bright > 0.5) & (em > 2.5))
    if vis.sum() < 50: vis = (Q[:, 2] > 1) & (np.abs(sx) < 620) & (np.abs(sy) < 760) & (st.alpha > 0.05)
    C = _densest(sx[vis], sy[vis], (st.bright * st.alpha)[vis]) if vis.any() else np.zeros(2)
    C = np.clip(C, [-330, -420], [330, 420])
    cnt = np.bincount(river[vis], minlength=R).astype(float)
    mx = np.bincount(river[vis], sx[vis], minlength=R) / np.maximum(cnt, 1)
    my = np.bincount(river[vis], sy[vis], minlength=R) / np.maximum(cnt, 1)
    g = np.random.default_rng(2001)
    ang = g.random(R) * TAU; hr = g.random(R); ph = g.random(R) * TAU
    fall = C[None] + np.stack([np.cos(ang), np.sin(ang)], -1) * (40 + 80 * g.random(R))[:, None]
    seed = np.where((cnt >= 3)[:, None], np.stack([mx, my], -1), fall)
    d0 = seed - C[None]; dn = np.linalg.norm(d0, axis=1, keepdims=True)
    d0 = np.where(dn > 25, d0 / np.maximum(dn, 1e-9), np.stack([np.cos(ang), np.sin(ang)], -1))
    fan = np.stack([np.cos(ang), np.sin(ang)], -1)    # rivers that rise from one place fan out instead of stacking
    d0 = K.unit(d0 + 0.55 * fan)
    rmin = 30 + 230 * g.random(R) ** 0.8               # rivers rise from an annulus, not from one point
    seed = C[None] + d0 * np.maximum(dn, rmin[:, None])
    depth = 0.85 + 2.3 * hr ** 1.6                   # river depth in units of FOCAL: near rivers big, far ones small
    row = np.arange(R) // J                           # hue from the river's direction and its row: every colour
                                                      # runs in bands whichever way the stag throws the rivers
    hue = (0.8 * np.arctan2(d0[:, 1], d0[:, 0]) / TAU + 0.6 * row / max(nr, 1) + 0.04 * g.standard_normal(R)) % 1.0
    return dict(cam=st.camera, look=st.look, vis=vis, C=C, seed=seed, d0=d0, depth=depth, ph=ph, hue=hue, hr=hr)


# ================================================================================================================
# 16.5  THE DROP and the FLOW
# ================================================================================================================
EM_FLOW = 12.5                                    # screen em (px) of a river at depth factor 1
NS = 44                                           # streamline steps
SLIDE_MAX = 420.0


def _slide(t):
    """how far the text has streamed along its river: a steady flow plus a surge on every kick"""
    s = 60.0 * max(t - DROP, 0)
    for tk in K.hits("kick", DROP + 0.1, t): s += 70.0 * (1 - np.exp(-(t - tk) / 0.11))
    return s


def _streamlines(t):
    """every river's centre line on screen: integrated from its seed through a field that turns from a radial burst
    into curl noise.  Returns points (R, NS+1, 2) and the step length per river."""
    pl = _b3_plan(); seed, d0, C, depth = pl["seed"], pl["d0"], pl["C"], pl["depth"]
    L = CELLS / J * 7 * (EM_FLOW / 11) / depth        # river length on screen
    step = (L + SLIDE_MAX / depth) / NS
    c_rad = 1.0 - 0.62 * float(F.ss(t, DROP + 0.05, DROP + 0.75))
    off = np.stack([np.cos(pl["ph"]), np.sin(pl["ph"])], -1) * 90 * (depth[:, None] > 1.6)
    p = seed.copy(); pts = np.empty((len(seed), NS + 1, 2)); pts[:, 0] = p
    for i in range(NS):
        rad = K.unit(p - C[None] + d0 * 70)
        cu = F.curl2(p + off, t, scale=300, speed=0.22, seed=2003)
        v = K.unit(c_rad * rad + (1 - c_rad) * 1.25 * cu + 0.25 * (1 - c_rad) * rad)
        p = p + v * step[:, None]; pts[:, i + 1] = p
    return pts, step, L


def _flow(t):
    m = B.mat(); ring, a, nr, river, sig = _units(); pl = _b3_plan()
    pts, step, L = _streamlines(t); d = pl["depth"][river]
    s = sig * L[river] + _slide(t) / d
    x = np.clip(s / step[river], 0, NS - 1e-6); i0 = np.floor(x).astype(int); f = (x - i0)[:, None]
    p0, p1 = pts[river, i0], pts[river, i0 + 1]
    xy = p0 * (1 - f) + p1 * f
    tg = K.unit(p1 - p0)
    wave = 1 + 0.12 * np.sin(s * d / 260 + pl["ph"][river])
    z = FOCAL * d * wave
    Pp = _ray(xy[:, 0], xy[:, 1], z)
    U = np.stack([tg[:, 0], tg[:, 1], np.zeros(m.n)], -1); V = np.stack([-tg[:, 1], tg[:, 0], np.zeros(m.n)], -1)
    sc = EM_FLOW / 11 * d
    # colour: a wheel of syntax hues around the burst, a trace of each glyph's own colour
    col = _wheel(pl["hue"][river] + 0.04 * ring / nr, WHEEL) * 0.78 + m.syntax * 0.22
    near = np.clip(1.6 - d, 0, 1)
    # kicks: a pulse of light runs down every river from its source
    pulse = np.zeros(m.n)
    for tk in K.hits("kick", DROP + 0.1, t + 1e-9):
        sw = 1500.0 * (t - tk) * (1 + 0.2 * pl["hr"][river])
        pulse += np.exp(-((s * d - sw) / 70.0) ** 2) * np.exp(-(t - tk) / 0.45)
    low = K.energy(t, "low")
    rc = np.hypot(xy[:, 0] - pl["C"][0], xy[:, 1] - pl["C"][1])
    core = 0.3 + 0.7 * F.ss(rc, 20, 340)               # the source itself stays dark: an eye in the burst
    b = (0.78 + 0.22 * near + 0.25 * low + 1.1 * pulse - 0.2 * sig) * core
    w = 0.42 + 0.18 * low + 0.45 * pulse - 0.15 * (d > 2.2)
    return Form(Pp, U, V, sc, col, b, w)


def _burst(t, fl):
    """the first 0.9 s: every glyph leaves the stag (or, if it was not visible there, the source of its river)
    for its place on its river, all at once on the downbeat, the far ones fastest, white hot and cooling"""
    m = B.mat(); ring, a, nr, river, sig = _units(); pl = _b3_plan()
    st = B.B3(min(t, 17.5)); Q, U, V = _localize(st)
    vis = pl["vis"]; d = pl["depth"][river]
    src = _ray(pl["seed"][river, 0], pl["seed"][river, 1], FOCAL * d)
    start = np.where(vis[:, None], Q, src)
    e = (t - DROP) / 0.8
    k_ = 4.5 + 1.5 * F.rand(m, 2011)
    w = (1 - np.exp(-k_ * np.clip(e, 0, 1))) / (1 - np.exp(-k_))
    pos = start * (1 - w[:, None]) + fl.P * w[:, None]
    U2, V2 = K.turn(U, V, fl.U, fl.V, F.ss(w, 0.0, 0.6))
    heat = np.exp(-max(t - DROP, 0) / 0.09) * (t > DROP)
    # the shock: a ring of light running out across the screen
    z = np.maximum(pos[:, 2], 1); sx, sy = pos[:, 0] / z * FOCAL, pos[:, 1] / z * FOCAL
    r = np.hypot(sx - pl["C"][0], sy - pl["C"][1]); rs = 2100 * max(t - DROP, 0) ** 0.8
    shock = np.exp(-((r - rs) / 55.0) ** 2) * np.exp(-max(t - DROP, 0) / 0.35)
    c3 = np.asarray(st.color, np.float64); col = c3 * (1 - F.ss(w, 0, 0.7))[:, None] + fl.col * F.ss(w, 0, 0.7)[:, None]
    hotc = WHITE * 0.45 + _wheel(pl["hue"][river], WHEEL) * 0.55
    col = col * (1 - 0.7 * heat) + hotc * 0.7 * heat
    b = np.asarray(st.bright) * (1 - w) + fl.b * w + 0.9 * heat * (1 - 0.5 * w) + 0.9 * shock
    wt = np.asarray(st.weight) * (1 - w) + fl.w * w + 0.45 * heat + 0.4 * shock
    sc = np.asarray(st.scale) * (1 - w) + fl.s * w
    al = np.where(vis, np.maximum(np.asarray(st.alpha), F.ss(w, 0.0, 0.3)), F.ss(w, 0.02, 0.35))
    return Form(pos, U2, V2, sc, col, b, wt, al)


# ================================================================================================================
# 17.42  the GLOBE, and 18.5 the EVERSION
# ================================================================================================================
SPH_C0 = np.array([0.0, 0.0, 1750.0])


def _sph_c(t):
    """the globe's centre: after it turns inside out we drift in toward the warm dome"""
    return SPH_C0 - np.array([0.0, 0.0, 330.0]) * float(F.sss((t - 18.85) / 0.95))
SPH_R = 600.0
TILT = 0.36                                       # the north pole leans toward us
DM = 2 * TAU / CELLS                              # Mercator row spacing: one line height on the equator
LIGHT = K.unit(np.array([-0.5, -0.6, -0.65]))
EV_N = K.unit(np.array([-0.55, -0.5, -0.67]))     # the globe turns inside out through the plane normal to this:
EV_H = np.eye(3) - 2 * np.outer(EV_N, EV_N)       # the upper-left cap punches through and out of the far side


@functools.lru_cache(maxsize=1)
def _spin_table():
    ts = np.linspace(17.0, 22.5, 2201); om = 0.85 * F.ss(ts, 17.3, 17.9) * (1 - F.ss(ts, 19.2, 19.7))
    beta = np.concatenate([[0], np.cumsum((om[1:] + om[:-1]) / 2 * np.diff(ts))])
    return ts, beta


def _spin(t):
    ts, beta = _spin_table(); b = float(np.interp(t, ts, beta))
    for tk in (18.0, 19.0):                         # kicks give the globe a shove
        if t > tk: b += 0.45 * float(F.ease_out_expo((t - tk) / 0.45, 6))
    return b


def _globe_body():
    """row k on Mercator latitude k, glyph at longitude 2 pi a: positions and frames in the body's own frame"""
    ring, a, nr, river, sig = _units()
    merc = (ring - (nr - 1) / 2) * DM; phi = -K.gd(merc)      # row 0 is the north
    th = TAU * a; cp, sp, ct, st_ = np.cos(phi), np.sin(phi), np.cos(th), np.sin(th)
    Pb = np.stack([cp * st_, -sp, -cp * ct], -1)               # unit sphere; theta = 0 faces the camera
    E = np.stack([ct, np.zeros_like(th), st_], -1)
    Sd = np.stack([sp * st_, cp, -sp * ct], -1)
    return Pb, E, Sd, phi, merc


def _globe_M(t):
    return K.rot_x(TILT) @ K.rot_y(_spin(t))


def _globe(t):
    """the globe at t, with its eversion: (form, everted progress per glyph)"""
    m = B.mat(); ring, a, nr, river, sig = _units()
    Pb, E, Sd, phi, merc = _globe_body(); M = _globe_M(t)
    Pr = (Pb @ M.T) * SPH_R; U = E @ M.T; V = Sd @ M.T
    nout = Pr / SPH_R
    # the eversion: a reflection through the plane normal to EV_N, run as a wave from the upper-left cap across:
    # the cap dimples, pushes through the middle and out of the far side, and every glyph turns round on the way
    o = np.arccos(np.clip(nout @ EV_N, -1, 1)) / np.pi
    s = F.ss(np.clip((t - EVERT - 0.3 * o) / 0.34, 0, 1))
    Pe = Pr - ((1 - np.cos(np.pi * s)) * (Pr @ EV_N))[:, None] * EV_N[None]
    if np.any(s > 0): U, V = K.turn(U, V, U @ EV_H, V @ EV_H, s)
    Pl = _sph_c(t) + Pe
    sc = SPH_R * (TAU / CELLS) * np.cos(phi) / 7
    # light: the skin is lit from the upper left; after the turn the inside glows from within
    lam = np.clip(nout @ LIGHT, 0, 1)
    band = 0.0
    for tk, amp in ((17.5, 0.45), (18.0, 1.0), (19.0, 1.0)):
        if t >= tk:
            kb = (nr + 20) * (t - tk) / 0.5 - 10
            band = band + amp * np.exp(-((ring - kb) / 4.5) ** 2) * np.exp(-(t - tk) / 0.5)
    cool = _ramp(ring / nr + 0.04 * np.sin(TAU * a * 3), COOL) * 0.88 + m.syntax * 0.12
    warm = _ramp(ring / nr + 0.04 * np.sin(TAU * a * 2), WARM) * 0.9 + m.syntax * 0.1
    hot = np.exp(-max(t - EVERT, 0) / 0.18) * (t >= EVERT) * np.clip(1 - 1.5 * o, 0, 1)
    sw = F.ss(s, 0.3, 0.7)[:, None]
    col = cool * (1 - sw) + warm * sw
    col = col * (1 - 0.2 * lam[:, None] ** 14) + WHITE * 0.2 * lam[:, None] ** 14
    b_out = 0.82 + 0.95 * lam ** 1.2 + 0.45 * lam ** 12
    b_in = _dome_light(ring, nr, t)
    b = b_out * (1 - sw[:, 0]) + b_in * sw[:, 0] + 0.9 * band + 1.1 * hot + 0.7 * np.sin(np.pi * s) ** 2
    w = (0.2 + 0.75 * lam) * (1 - sw[:, 0]) + 0.75 * sw[:, 0] + 0.4 * band + 0.3 * hot
    return Form(Pl, U, V, sc, col, b, w), s


def _dome_light(ring, nr, t):
    """inside the turned globe: rings of warm light run from pole to pole, a fresh one on the 19.0 kick"""
    x = ring / nr
    run = np.cos(TAU * (2.5 * x - 1.3 * t)) ** 6
    kb = np.exp(-((x - 1.4 * (t - 19.0)) / 0.06) ** 2) * (t >= 19.0) * np.exp(-max(t - 19.0, 0) / 0.6)
    return 1.3 + 1.3 * run + 1.3 * kb


def _globe_face(fm):
    """dim what faces away: the back of the globe, or the front once it has turned inside out"""
    fac = (np.cross(fm.U, fm.V) * K.unit(fm.P)).sum(1)
    k = 0.15 + 0.85 * np.clip(fac * 1.6, 0, 1) ** 0.8
    fm.b = fm.b * k; fm.w = fm.w * (0.3 + 0.7 * k); fm.a = fm.a * (0.12 + 0.88 * k * k)
    return fm


def _wind(t, fl, gl):
    """the rivers are drawn into a vortex and wound onto the globe like thread onto a ball: every glyph spirals in
    around the line of sight through the globe's centre, its river head first, the whole river turning as one"""
    m = B.mat(); ring, a, nr, river, sig = _units()
    g = np.random.default_rng(2021); rr = g.random(nr * J)[river]; rs = g.random(nr * J)[river]
    o = 0.5 * (1 - sig) + 0.5 * rr                     # each river head first; the rivers in a loose order
    p = F.sss(np.clip((t - WIND[0] - 0.18 * o) / 0.42, 0, 1))
    # polar coordinates about the globe's axis of sight, in screen terms (angle, screen radius, depth)
    def polar(Pp):
        z = Pp[:, 2]; x, y = Pp[:, 0] / z * FOCAL, Pp[:, 1] / z * FOCAL
        return np.arctan2(y, x), np.hypot(x, y), z
    a0, r0, z0 = polar(fl.P); a1, r1, z1 = polar(gl.P)
    turn = (a1 - a0) % TAU                             # everyone turns the same way round, landing exactly
    ang = a0 + turn * p
    rad = r0 * (1 - p) + r1 * p - 120 * np.sin(np.pi * p) * (r0 > r1)     # the vortex pulls in a little tighter
    z = z0 * (1 - p) + z1 * p
    pos = _ray(rad * np.cos(ang), rad * np.sin(ang), z)
    out = blend(fl, gl, p, pos=pos)
    out.b = out.b + 0.15 * np.sin(np.pi * p)
    return out


# ================================================================================================================
# 19.5  the dome UNROLLS into a page; INTERFERENCE.  20.5 the page ROLLS UP into the rosette
# ================================================================================================================
TAU_WALL = 0.42                                   # the page leans back like a floor
A_WALL = np.array([0.0, -70.0, 1560.0])           # where the page's centre (the equator, front) settles
M_C = np.array([0.0, 0.0, 1400.0])                # the rosette's centre
WAVE = 300.0                                      # interference wavelength, world px


def _page():
    """page coordinates (X along the row, Y down the rows) of every glyph, once the globe stops turning"""
    ring, a, nr, river, sig = _units(); M = _globe_M(UNROLL[0] + 0.3)
    f = M.T @ (EV_H @ np.array([0.0, 0.0, 1.0])); thc = np.arctan2(f[0], -f[2])   # lands at the back of the dome
    X = SPH_R * (((TAU * a - thc) + np.pi) % TAU - np.pi)
    Y = SPH_R * (ring - (nr - 1) / 2) * DM
    return X, Y, thc


def _unroll_body(X, Y, kap, thc):
    """the globe -> plane family anchored at the equator point thc: curvature kap (1/R is the globe, 0 the plane)"""
    rho = 1.0 / kap; g = K.gd(kap * Y); cg, sg = np.cos(g), np.sin(g); sx, cx = np.sin(kap * X), np.cos(kap * X)
    Bp = SPH_R * np.array([np.sin(thc), 0, -np.cos(thc)])
    E = np.array([np.cos(thc), 0, np.sin(thc)]); Sd = np.array([0.0, 1.0, 0.0]); N = np.array([-np.sin(thc), 0, np.cos(thc)])
    return Bp[None] + rho * ((sx * cg)[:, None] * E + sg[:, None] * Sd + (1 - cx * cg)[:, None] * N)


def _sheet_pose(t):
    """the unrolling page's rigid motion: from the dome's back to a floor leaning back at TAU_WALL"""
    _, _, thc = _page(); M = _globe_M(t)
    Bp = SPH_R * np.array([np.sin(thc), 0, -np.cos(thc)])
    A = _sph_c(t) + EV_H @ (M @ Bp)
    e = EV_H @ (M @ np.array([np.cos(thc), 0, np.sin(thc)])); s = EV_H @ (M @ np.array([0.0, 1, 0]))
    R0 = np.stack([e, s, np.cross(e, s)], -1)
    ew, sw = np.array([1.0, 0, 0]), np.array([0, np.cos(TAU_WALL), -np.sin(TAU_WALL)])
    R1 = np.stack([ew, sw, np.cross(ew, sw)], -1)
    return A, R0, R1


def _sources(t):
    """two coherent sources above the page, drifting apart, so the fringes between them fan down toward us"""
    D = 520 + 120 * (t - UNROLL[0]); sw = 0.18 * np.sin(1.3 * (t - UNROLL[0]))
    c, s_ = np.cos(sw), np.sin(sw)
    return np.array([[-D * c, -760 - D * s_], [D * c, -760 + D * s_]])


def _sweep(t):
    """the fringes' phase: a steady drift, and a whole band swept on every kick"""
    ph = TAU * 0.7 * (t - UNROLL[0])
    for tk in K.hits("kick", UNROLL[0] + 0.1, t + 1e-9): ph += TAU * float(F.ease_out_expo((t - tk) / 0.32, 6))
    return ph


def _interference(X, Y, t):
    """a ripple-tank photograph made of code: two coherent sources, and the intensity on the page between them is
    cos^2 of half the phase difference, so bright and dark fringes stand on long hyperbolas and sweep with the phase.
    Returns the intensity (0..1) and the fringe's order (which band it is)."""
    S2 = _sources(t)
    d1 = np.hypot(X - S2[0, 0], Y - S2[0, 1]); d2 = np.hypot(X - S2[1, 0], Y - S2[1, 1])
    order = (d1 - d2) / WAVE + _sweep(t) / TAU
    return np.cos(np.pi * order) ** 2, order


FRINGE = np.stack([P["kw"], P["op"], P["str"], P["deco"], P["self"]])


def _sheet(t):
    """19.5 -> 22.0: the everted globe unrolled into a page, the page rolled up into the rosette"""
    m = B.mat(); ring, a, nr, river, sig = _units()
    X, Y, thc = _page(); Y0 = Y.min()
    sc0 = SPH_R * (TAU / CELLS) / 7
    q = float(F.sss((t - UNROLL[0]) / (UNROLL[1] - UNROLL[0])))
    mu = float(F.sss(F.sss((t - ROLL[0]) / (ROLL[1] - ROLL[0]))))   # quick through the half-curled middle
    if mu <= 0:
        kap = max((1 - q) / SPH_R, 1e-7)
        A, R0, R1 = _sheet_pose(t); M = _globe_M(t)
        def place(XX, YY):
            Pb = _unroll_body(XX, YY, kap, thc)
            Pl = _sph_c(t) + (Pb @ M.T) @ EV_H
            Rq = K.mat_slerp(np.eye(3), R1 @ R0.T, q) if q > 0 else np.eye(3)
            return A * (1 - q) + A_WALL * q + (Pl - A) @ Rq.T
        Pl = place(X, Y); eps = 0.5
        U = K.unit(place(X + eps, Y) - Pl); V = place(X, Y + eps) - Pl
        V = K.unit(V - U * (V * U).sum(1, keepdims=True))
        # glyph size: conformal scale cos(latitude) on the globe, 1 on the page
        g = K.gd(kap * Y); sc = sc0 * np.cos(g)
        nrm = np.cross(U, V)
    else:
        tw = TAU_WALL * (1 - mu)
        e1, e2 = np.array([1.0, 0, 0]), np.array([0, np.cos(tw), -np.sin(tw)])
        O = (A_WALL * (1 - mu) + M_C * mu) + np.array([0.0, 330.0, 0.0]) * np.sin(np.pi * mu) ** 1.5   # arch kept central
        lam = 1j * mu / SPH_R
        w_ = X + 1j * (Y - Y0)
        Pc = 1j * (Y0 + (-SPH_R - Y0) * mu)
        if mu < 1e-6: c = Pc + w_
        else: c = Pc + (np.exp(lam * w_) - 1) / lam
        # the rosette: rings counter-rotate, then swell into twelve-fold guilloche
        rot = np.where(ring % 2 == 0, 1.0, -1.0) * (0.35 + 0.1 * (ring % 3)) * max(t - ROLL[0], 0) ** 1.5 * mu
        gamp = 0.055 * float(F.ss(t, ROLL[1] - 0.15, ROLL[1] + 0.3)) * (1 + 0.5 * K.energy(t, "high"))
        cen = Pc - 1 / lam if mu > 1e-6 else Pc + 1e9j
        rel = c - cen; r = np.abs(rel); ph = np.angle(rel) + rot
        psi = ring * 0.52 + 0.6 * t
        rr = r * (1 + gamp * np.sin(12 * ph + psi)); dr = r * gamp * 12 * np.cos(12 * ph + psi)
        c2 = cen + rr * np.exp(1j * ph)
        tang = (dr + 1j * rr) * np.exp(1j * ph); tang = tang / np.maximum(np.abs(tang), 1e-9)
        Pl = O + c2.real[:, None] * e1 + c2.imag[:, None] * e2
        # frames: the conformal map turns each glyph by arg of its derivative; on the rosette, along the ring
        tg = tang                                     # = exp(i arg g'), the conformal map's own turn, when gamp = 0
        U = tg.real[:, None] * e1 + tg.imag[:, None] * e2
        V = -tg.imag[:, None] * e1 + tg.real[:, None] * e2
        sc = sc0 * np.exp(-mu * (Y - Y0) / SPH_R) * (rr / np.maximum(r, 1e-9))
        nrm = np.cross(U, V)
    # light on the dome: warm bands, and the seam glowing as it splits open
    warm = _ramp(ring / nr + 0.04 * np.sin(TAU * a * 2), WARM) * 0.9 + m.syntax * 0.1
    b_in = _dome_light(ring, nr, t)
    open_ = float(np.sin(np.pi * min(q * 1.15, 1.0))) * (mu <= 0)
    seam = np.exp(-((np.pi * SPH_R - np.abs(X)) / 70.0) ** 2) * open_
    pole = (np.exp(-(ring / 2.5) ** 2) + np.exp(-((nr - 1 - ring) / 2.5) ** 2)) * float(np.sin(np.pi * q)) * (mu <= 0)
    edge = np.clip(seam + 0.6 * pole, 0, 1.2)
    # light on the page: interference.  Bright, heavy, readable code on the crests; true dark in the troughs
    I, order = _interference(X, Y, t)
    gi = float(F.ss(t, UNROLL[1] - 0.2, UNROLL[1] + 0.1)) * (1 - float(F.ss(t, ROLL[0] + 0.05, ROLL[0] + 0.3)))
    crest = I ** 6
    icol = (_wheel(order / 7.0, FRINGE) * 0.85 + m.syntax * 0.15) * (1 - 0.45 * crest[:, None]) + WHITE * 0.45 * crest[:, None]
    bI = 0.03 + 1.05 * I ** 2.2 + 0.75 * crest
    wI = 0.95 * I ** 1.5
    aI = 0.18 + 0.82 * F.ss(I, 0.05, 0.5)
    Pl = Pl + (14.0 * (I - 0.5) * gi)[:, None] * nrm
    # while it curls, bands of light run along its rows, so the rows read as they close into rings; the core glows
    rb = np.cos(TAU * (ring / 9.0 - 2.2 * (t - ROLL[0]))) ** 10
    core = (ring / nr) ** 2
    lift = float(np.sin(np.pi * mu)) * (0.35 + 1.25 * rb + 0.9 * core) * float(F.ss(t, ROLL[0], ROLL[0] + 0.12))
    col = warm * (1 - gi) + icol * gi
    col = col * (1 - 0.6 * edge[:, None]) + (WHITE * 0.5 + P["deco"] * 0.5) * 0.6 * edge[:, None]
    b = b_in * (1 - gi) + bI * gi + 1.3 * edge + lift
    w = 0.75 * (1 - gi) + wI * gi + 0.3 * edge + 0.4 * lift
    al = (1 - gi) + aI * gi
    fm = Form(Pl, U, V, sc, col, b, w, al)
    if mu <= 0: fm = _globe_face(fm)
    if mu > 0: fm = _rosette_light(fm, t, mu)
    return fm


def _rosette_light(fm, t, mu):
    """the mandala's light: twelve-fold petals blooming outward from the centre, pulsing with the hats"""
    m = B.mat(); ring, a, nr, river, sig = _units()
    rel = fm.P - M_C; r = np.hypot(rel[:, 0], rel[:, 1]); th = np.arctan2(rel[:, 1], rel[:, 0])
    ell = np.log(np.maximum(r, 1) / SPH_R)
    hat = K.energy(t, "high"); sn = K.hit_env(t, "snare", ROLL[0] - 0.01, 22.1, 0.25)
    sect = TAU / 12
    pet = np.zeros(len(r)); hue = np.zeros(len(r))
    bloom = (t - ROLL[0]) * 0.9
    NL = 6
    for L in range(NL):
        ph = ((L - bloom * 1.2) % NL) / NL                     # 1 = just born at the centre, 0 = leaving past the rim
        c = 0.25 - 3.3 * ph                            # petal layers drift outward and are reborn at the centre
        life = np.sin(np.pi * ph) ** 0.45              # so each is born dark and leaves dark: nothing pops
        off = (L % 2) * sect / 2
        tf = np.abs(((th + off + 0.15 * t) % sect) - sect / 2)
        x = (ell - c) / 0.3; y = tf / (sect * 0.48)
        dd = x * x + y * y / np.maximum(1 - 0.6 * x * x, 0.05)
        e = np.exp(-((dd - 1) / 0.22) ** 2) + 0.35 * (dd < 1)
        pet += e * life * (0.55 + 0.45 * (1 - ph)); hue += e * life * L
    hue = hue / np.maximum(pet, 1e-6)
    pal = np.stack([P["self"], P["num"], P["deco"], P["str"], P["op"], P["kw"]])
    pcol = _wheel(hue / NL + 0.08 * ell, pal) * 0.75 + m.syntax * 0.25
    k = mu * float(F.ss(t, ROLL[0], ROLL[1] - 0.05))
    pv = np.clip(pet, 0, 1.3)
    fm.col = fm.col * (1 - k) + (pcol * (0.55 + 0.45 * pv[:, None])) * k
    fm.b = fm.b * (1 - k) + (0.42 + 1.75 * pv * (0.8 + 0.35 * hat) + 0.3 * sn * pv) * k
    fm.w = fm.w * (1 - k) + (0.1 + 0.8 * np.clip(pv, 0, 1)) * k
    fm.a = fm.a * (1 - k) + k
    return fm


# ================================================================================================================
# 21.45  the FOLD into the tunnel
# ================================================================================================================
def _tunnel_local(t):
    st = B.tunnel(t); cam = _camera(t)
    return Form(np.asarray(st.pos, np.float64) - np.asarray(cam.pos)[None], np.asarray(st.u, np.float64),
                np.asarray(st.v, np.float64), np.asarray(st.scale, np.float64), np.asarray(st.color, np.float64),
                np.asarray(st.bright, np.float64), np.asarray(st.weight, np.float64))


def _fold(t, ro):
    """the rosette collapses into the tunnel, hot and fast: each ring (the far ones first) is drawn inward, turns to
    its tunnel angle and drops back to its depth, with comets of light racing round it as it goes, while the camera
    accelerates into the dive.  By 22.0 every ring is exactly where boundaries.tunnel puts it."""
    m = B.mat(); ring, a, nr, river, sig = _units(); tu = _tunnel_local(t)
    t0 = FOLD[0] + 0.24 * (1 - ring / nr)
    x = np.clip((t - t0) / (FOLD[1] - t0), 0, 1); p = F.sss(x)
    am = np.arctan2(ro.P[:, 1], ro.P[:, 0]); at = np.arctan2(tu.P[:, 1], tu.P[:, 0])
    dlt = (at - am + np.pi) % TAU - np.pi
    ang = am + dlt * p
    zm, zt = ro.P[:, 2], tu.P[:, 2]
    rm = np.hypot(ro.P[:, 0], ro.P[:, 1]) * FOCAL / zm; rt = np.hypot(tu.P[:, 0], tu.P[:, 1]) * FOCAL / zt
    heat = np.sin(np.pi * p) ** 1.2                    # 0 at both ends
    z = zm * (1 - p) + zt * p
    rs = (rm * (1 - p) + rt * p) * (1 - 0.34 * heat)   # drawn inward mid-flight: the collapse
    pos = np.stack([rs * np.cos(ang) * z / FOCAL, rs * np.sin(ang) * z / FOCAL, z], -1)
    c, s_ = np.cos(dlt * p)[:, None], np.sin(dlt * p)[:, None]
    def rz(v): return np.stack([v[:, 0] * c[:, 0] - v[:, 1] * s_[:, 0], v[:, 0] * s_[:, 0] + v[:, 1] * c[:, 0], v[:, 2]], -1)
    ro2 = Form(ro.P, rz(ro.U), rz(ro.V), ro.s, ro.col, ro.b, ro.w)
    em_m = ro.s / zm; em_t = tu.s / zt
    out = blend(ro2, tu, p, pos=pos)
    out.s = (em_m * (1 - p) + em_t * p) * z * (1 - 0.3 * heat)
    # comets: two heads per ring racing round it, rings alternating direction, tails of light behind them
    dirk = np.where(ring % 2 == 0, 1.0, -1.0)
    head = dirk * TAU * 1.7 * (t - FOLD[0]) + ring * 0.9
    behind = ((dirk * (head - ang)) % np.pi)              # angle behind the nearer of two opposite heads
    tail = np.exp(-behind / 0.7)
    hot = WHITE * 0.55 + P["deco"] * 0.45
    k = np.clip(heat * (0.35 + 0.65 * tail), 0, 1)[:, None]
    out.col = out.col * (1 - 0.7 * k) + hot * 0.7 * k
    out.b = out.b + heat * (0.6 + 2.0 * tail)
    out.w = out.w + 0.45 * heat * tail
    # the kick fill: rings of light rush down the tunnel
    for tk in (21.5, 21.75, 21.875):
        if t >= tk:
            kb = nr * (t - tk) / 0.3
            out.b = out.b + 1.4 * np.exp(-((ring - kb) / 6.0) ** 2) * np.exp(-(t - tk) / 0.35) * (1 - p) ** 0.5
    return out


# ================================================================================================================
# looks
# ================================================================================================================
def _look(t):
    void = P["void"]
    lk = Look(bg_top=void * 1.2, bg_bottom=void * 0.8, fog=np.array([0.012, 0.012, 0.03]), fog_density=1 / 5200,
              fog_start=1900, bloom=0.75, bloom_threshold=0.5, bloom_radius=1.15, additive=0.35, occlusion=2.0,
              vignette=0.32, saturation=1.15)
    lk.additive = float(np.interp(t, [16.5, 17.4, 18.0, 18.6, 19.0, 19.6, 19.9, 20.5, 20.8, 21.4],
                                  [0.25, 0.25, 0.3, 0.3, 0.5, 0.45, 0.25, 0.25, 0.45, 0.45]))
    kick = K.hit_env(t, "kick", DROP, 22.0, 0.16)
    lk.bloom = 0.68 + 0.12 * kick + 0.12 * float(F.ss(t, 19.5, 21.4)) + 0.35 * float(np.exp(-max(t - DROP, 0) / 0.15))
    ink = float(F.ss(t, 19.75, 19.95) * (1 - F.ss(t, 20.5, 20.75)))   # the ripple tank: crisp ink, glow on crests only
    lk.bloom_threshold = 0.5 + 0.22 * ink; lk.bloom = lk.bloom * (1 - 0.25 * ink)
    glow = None
    if t < 17.2:                                    # the detonation lights the void
        e = np.exp(-max(t - DROP, 0) / 0.25)
        C = _b3_plan()["C"]
        glow = (540 + C[0], 675 + C[1], 260 + 900 * (t - DROP), np.array([0.32, 0.26, 0.4]) * e)
    elif 18.6 < t < 19.9:                           # the warm heart of the inverted globe
        e = float(F.ss(t, 18.6, 19.0) * (1 - F.ss(t, 19.5, 19.9)))
        glow = (540, 675, 240, np.array([0.07, 0.025, 0.04]) * e)
    elif t > 20.7:
        e = float(F.ss(t, 20.7, 21.2)) * (0.8 + 0.4 * K.energy(t, "high"))
        glow = (540, 675, 170, np.array([0.10, 0.07, 0.16]) * e)
    if glow is not None: lk.bg_glow = glow
    if t < DROP + 0.3:                              # from the stag's look into ours, under the flash
        lk = _b3_plan()["look"].lerp(lk, float(F.ss(t, DROP, DROP + 0.3)))
    if t > FOLD[0]:
        lk = lk.lerp(B.tunnel_look(), float(F.sss((t - FOLD[0]) / (T_TUNNEL - FOLD[0]))))
    return lk


def _lens(t):
    """focus distance and aperture through the section"""
    keys = [(16.5, 1300, 2.5), (17.3, 1500, 3.5), (17.9, 1200, 3.0), (19.3, 1300, 2.0), (19.6, 1500, 0.9),
            (20.45, 1500, 0.9), (20.8, 1420, 1.8), (21.2, 1400, 2.2), (22.0, 1400, 3.0)]
    ts = [k[0] for k in keys]
    return float(np.interp(t, ts, [k[1] for k in keys])), float(np.interp(t, ts, [k[2] for k in keys]))


# ================================================================================================================
# the scene
# ================================================================================================================
def _form(t):
    if t < WIND[0]:
        fl = _flow(t)
        flash = float(np.exp(-max(t - DROP, 0) / 0.12))           # the downbeat itself is allowed to burn
        return _crowd(_burst(t, fl) if t < DROP + 0.85 else fl, cap=7.0 * (1 + 3 * flash))
    if t < WIND[1] + 0.05:
        gl, _ = _globe(t)
        w = float(F.ss(t, WIND[1] - 0.25, WIND[1] + 0.05))       # the limiter lets go as the ball closes
        fm = _globe_face(_wind(t, _flow(t), gl)); b0 = fm.b.copy(); fm = _crowd(fm)
        fm.b = fm.b * (1 - w) + b0 * w
        return fm
    if t < UNROLL[0]:
        gl, _ = _globe(t); return _globe_face(gl)
    ro = _sheet(t)
    if t < FOLD[0]: return ro
    return _fold(t, ro)


def state(t):
    if t <= T0 + 1e-9: return B.B3(t)
    if t >= T_TUNNEL - 1e-9: return B.tunnel(t)
    m = B.mat(); fm = _form(t)
    focus, ap = _lens(t); cam = _camera(t, focus, ap)
    R = cam.basis()
    st = GlyphState(pos=(np.asarray(cam.pos)[None] + fm.P @ R).astype(np.float32),
                    color=np.clip(fm.col, 0, 1).astype(np.float32), bright=np.maximum(fm.b, 0).astype(np.float32),
                    alpha=np.clip(fm.a, 0, 1).astype(np.float32), weight=np.clip(fm.w, 0, 1).astype(np.float32),
                    scale=np.maximum(fm.s, 0.05).astype(np.float32), italic=m.italic.copy(), camera=cam, look=_look(t),
                    u=(fm.U @ R).astype(np.float32), v=(fm.V @ R).astype(np.float32))
    return st


def final_form(t):
    return B.tunnel(t)
