"""boundaries.py -- the joins.  Scenes are built independently; they meet here.

The contract: the glyph state at each scene boundary is a deterministic function of time, defined over a bridge window
around the boundary, and both neighbours use it.  The outgoing scene ENDS in it (it may simply return it for the last
frames, or blend into it with weights that reach 1 at the boundary); the incoming scene STARTS from it (it evaluates
it at its own t and transforms it).  Because the bridge keeps moving through the window, positions and velocities both
match, and the join is invisible.

  B0  home        t = 0 and t = 40  every glyph at home in the editor, caret on the last line          (lead)
  B1  weightless  t = 2.5           the codebase lifted off its page, hovering over it; camera laid back (lead -> A)
  B2  breach      t = 10.5          inside A: A defines it in scenes/deep.py as final_form(t)           (A -> A)
  B3  stag        t = 16.5          A's stag at rest, published by scenes/menagerie.py as final_form(t) (A -> B)
  B4  tunnel      t = 22.5          rings of text along +z, camera flying through at 1600 px/s          (B -> C)
  B5  cathedral   t = 36.5          C's cathedral at rest, published by scenes/cathedral.py as final_form(t) (C -> lead)

B0, B1 and B4 are fixed here, exactly.  B2, B3 and B5 are figurative forms that belong to the scene that builds them:
that scene publishes `final_form(t)` (valid at least over the bridge window), and B3()/B5() below return it, falling
back to a stand-in until the scene exists.  The incoming scene must therefore treat its start state as data: break,
blow or lift whatever it is given, never assume the stand-in's layout.
"""
import functools
import numpy as np
from .engine import style as S, fields as F, material, shapes
from .engine.state import GlyphState, Camera, Look, blank, mix
from . import timeline as TL

BRIDGE = 1.0                                       # bridge windows run from boundary - 1 s to boundary + 1 s


def mat():
    return material.load()


# ================================================================================================================
# B0  HOME: the editor at rest.  Frame 0 and the last frame are this, exactly.
# ================================================================================================================
def editor_look():
    return Look(bg_top=S.EDITOR_BG_TOP, bg_bottom=S.EDITOR_BG_BOT, bloom=0.22, bloom_threshold=0.62, additive=0.0, occlusion=0.0)


def chrome(t, ui=1.0, typed=0, entered=False, caret=True, cam_alpha=1.0):
    """the editor's own furniture as (extra glyphs, quads): line numbers, the current-line bar and the caret.
    typed: how many characters of run() are on screen; entered: Enter has been struck (the caret is on a new line)."""
    m = mat(); last = m.n_main
    cur_row = S.CARET_ROW + (1 if entered else 0); cur_line = last + (1 if entered else 0)
    rows = np.arange(S.ROWS); lines = last - (S.CARET_ROW - rows)
    ch, pos, col = [], [], []
    for r, ln in zip(rows, lines):
        if ln < 1 or ln > cur_line: continue
        s = str(ln); c = S.GUTTER_INK_CUR if r == cur_row else S.GUTTER_INK
        for k, d in enumerate(s):
            x = S.GUTTER - 4 - (len(s) - k) * S.CW + S.ADVANCE * S.FS / 2
            ch.append(d); pos.append((x, S.TOP + r * S.LH + 11 - S.MIDLINE * S.FS, 0.0)); col.append(c)
    k = len(ch)
    extra = dict(ch=ch, pos=np.array(pos, np.float32), color=np.array(col, np.float32), alpha=np.full(k, ui, np.float32),
                 bright=np.ones(k, np.float32), weight=np.full(k, S.REGULAR, np.float32), scale=np.ones(k, np.float32))
    y0 = S.TOP + cur_row * S.LH
    bar = (np.array([[S.GUTTER, y0, 0], [S.W, y0, 0], [S.W, y0 + S.LH, 0], [S.GUTTER, y0 + S.LH, 0]], float), S.LINE_BAR, ui)
    rects = [bar]
    if caret:
        cc = m.caret_col0 + (0 if entered else typed); x = S.TEXT_X + cc * S.CW - 1
        rects.append((np.array([[x, y0 + 1, 0], [x + 2, y0 + 1, 0], [x + 2, y0 + S.LH - 1, 0], [x, y0 + S.LH - 1, 0]], float),
                      S.CARET, ui * cam_alpha))
    return extra, rects


def caret_on(t):
    """the caret blinks with a 1 s period, solid while typing; it is ON at t = 0 and through the film's last half second"""
    if t < 0.62: return True
    if t >= 39.5: return True
    return (t % 1.0) >= 0.5 if t > 38.0 else (t % 1.0) < 0.55


def home(t=0.0, typed=0):
    """B0: all glyphs at home, the run() glyphs hidden until typed (frame 0 has none typed)"""
    m = mat(); st = blank(m, Camera.editor(), editor_look())
    hide = np.zeros(m.n, bool); hide[m.typed_order[typed:]] = True
    st.alpha = np.where(hide, 0.0, 1.0).astype(np.float32)
    st.extra, st.rects = chrome(t, typed=typed, caret=caret_on(t))
    return st


# ================================================================================================================
# B1  WEIGHTLESS: the lift-off.  Defined for every t >= 0: before Enter it is the editor; from Enter a ripple leaves
#     the caret at 1700 px/s and every character rises off the page, goes ExtraLight, and hangs in the air, turning
#     slowly, while the camera cranes back until the page is a plain of code under a sky of floating characters.
# ================================================================================================================
ENTER = 0.5
WAVE_SPEED = 1700.0


@functools.lru_cache(maxsize=1)
def _lift_constants():
    m = mat(); h = m.home.astype(np.float64)
    origin = m.caret_home.astype(np.float64) + np.array([2.5 * S.CW, 0, 0])
    d = np.hypot(h[:, 0] - origin[0], h[:, 1] - origin[1])
    tau = ENTER + d / WAVE_SPEED + 0.025 * F.rand(m, 1)
    tau = np.where(m.typed, ENTER, tau)
    key = m.file.astype(np.int64) * 100000 + m.line                     # one id per line of code
    _, line_id = np.unique(key, return_inverse=True)
    g = np.random.default_rng(17); nl = line_id.max() + 1
    rl, ph_l, tilt_l = g.random(nl)[line_id], g.random(nl)[line_id] * F.TAU, g.normal(size=nl)[line_id]
    H = 60 + 330 * (0.5 + 0.5 * F.noise(h, 0, scale=760, seed=3)) + 300 * rl ** 2      # each line floats at its height
    lum = m.syntax * 0.72 + np.array([0.80, 0.90, 1.0], np.float32) * 0.28    # syntax colours, lit from within
    return origin, d, tau, H, ph_l, tilt_l, rl, lum


LIFT_CAM = dict(pivot=(150.0, 150.0), dist=2600.0, elev=56.0, yaw=9.0, aperture=5.0)


def lift_camera(t):
    """the crane: from the editor camera to a camera laid back over the plain of code, still drifting after B1"""
    P = LIFT_CAM
    c = float(F.sss((t - 0.65) / 2.75)) + 0.035 * max(t - 3.4, 0)       # keeps drifting gently into scene A
    pivot = np.array([540 + (P["pivot"][0] - 540) * c, 675 + (P["pivot"][1] - 675) * c, 0.0])
    dist = S.CAM_D + (P["dist"] - S.CAM_D) * c
    el, yaw = np.radians(P["elev"]) * c, np.radians(P["yaw"]) * c
    off = np.array([0.0, np.sin(el) * dist, -np.cos(el) * dist]); dn = np.array([0.0, np.cos(el), np.sin(el)])
    cy, sy = np.cos(yaw), np.sin(yaw); Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return Camera(pivot + Rz @ off, pivot - np.array([0, 0, 120.0 * c]), Rz @ dn, focal=S.CAM_D,
                  focus=dist, aperture=P["aperture"] * c * (1 - 0.5 * surge(t)))     # sharper as the ribbons come


def surge(t):
    """0 -> 1 from 1.6 s: the floating codebase gathers energy and comes toward us before it falls into the sea"""
    return float(F.ss(t, 1.6, 2.75))


def _toward_camera():
    """the direction from the plain toward the laid-back camera (B1's camera at the end of the crane)"""
    P = LIFT_CAM; el, yaw = np.radians(P["elev"]), np.radians(P["yaw"])
    d = np.array([0.0, np.sin(el), -np.cos(el)]); cy, sy = np.cos(yaw), np.sin(yaw)
    return np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]]) @ d


def lift_look(t):
    c = float(F.sss((t - 0.5) / 2.5))
    lk = editor_look()
    lk.bloom = 0.22 + 0.55 * c; lk.bloom_threshold = 0.62 - 0.17 * c; lk.additive = 0.35 * c; lk.occlusion = 3.0 * c
    lk.fog = np.array([0.012, 0.016, 0.03]); lk.fog_density = 1 / 4200 * c; lk.fog_start = 1500
    lk.bg_top = S.EDITOR_BG_TOP * (1 - c) + np.array([0.010, 0.014, 0.030]) * c
    lk.bg_bottom = S.EDITOR_BG_BOT * (1 - c) + np.array([0.004, 0.006, 0.014]) * c
    lk.vignette = 0.35 * c
    g = surge(t) * (1 - float(F.ss(t, 2.7, 3.3)))                       # the glow rises with the surge, and hands
    lk.bloom += 0.25 * g; lk.bloom_threshold -= 0.07 * g; lk.exposure = 1.0 + 0.12 * g
    lk.bg_bottom = lk.bg_bottom + np.array([0.020, 0.012, 0.004]) * g   # a warm light under the plain
    return lk


def weightless(t):
    """B1 (and the whole of the editor scene after Enter).  Lines of code peel off the page from the end nearest the
    caret, rise to their own heights and float there as ribbons, rippling slowly, turning a little, still readable."""
    m = mat(); origin, d, tau, H, ph_l, tilt_l, rl, lum = _lift_constants()
    age = np.maximum(t - tau, 0.0)
    p = 1 - np.exp(-age / 0.42) * (1 + age / 0.42)                    # critically damped: leaves the page smoothly
    st = blank(m, lift_camera(t), lift_look(t))
    h = m.home.astype(np.float64); x = h[:, 0]
    k, om = 1 / 160.0, 1.3                                             # each ribbon ripples along its length
    wave = 26 * np.sin(k * x - om * t + ph_l) * p
    slope = 26 * k * np.cos(k * x - om * t + ph_l) * p
    drift = F.curl(h, t * 0.5, scale=900, speed=0.2, seed=11) * (55 * p)[:, None]
    pos = h + drift
    pos[:, 2] -= H * p + 10 * age * p + wave
    pos[:, 1] -= 18 * p * np.sin(0.7 * t + ph_l)                       # lines bob a little, out of step
    g = surge(t)                                                       # a gentle surge toward us, then a drift
    toward = (170 * g * g + 70 * max(t - 2.75, 0)) * (0.8 + 0.4 * rl)
    pos = pos + _toward_camera()[None] * toward[:, None] * p[:, None]
    st.pos = pos.astype(np.float32)
    flash = np.exp(-((t - tau - 0.05) / 0.09) ** 2) * (t > ENTER - 0.05)
    rich = np.clip(m.syntax * 1.12 + np.array([0.10, 0.05, 0.0], np.float32), 0, 1)   # syntax colour, warmed
    col = m.syntax * (1 - 0.8 * p[:, None]) + lum * 0.8 * p[:, None]
    gp = (g * p)[:, None]
    st.color = (col * (1 - 0.65 * gp) + rich * 0.65 * gp).astype(np.float32)
    gb = g * (1 - float(F.ss(t, 2.7, 3.3)))                            # over to the rain's own light as it pours
    st.bright = ((1.0 + 0.35 * p + 0.35 * p * rl) * (1 + 0.5 * gb * p) + 1.5 * flash).astype(np.float32)
    st.weight = (S.REGULAR * (1 - p) + (0.17 + 0.16 * g) * p + 0.45 * flash).astype(np.float32)
    # orientation: a glyph lies along its ribbon (tangent follows the ripple) and the ribbon pitches a little
    u = np.stack([np.ones_like(x), np.zeros_like(x), -slope], -1); u /= np.linalg.norm(u, axis=1, keepdims=True)
    beta = (0.28 * tilt_l + 0.12 * np.sin(0.9 * t + ph_l)) * p
    v = np.stack([np.zeros_like(x), np.cos(beta), np.sin(beta)], -1)
    v = v - u * (v * u).sum(1, keepdims=True); v /= np.linalg.norm(v, axis=1, keepdims=True)
    st.u, st.v = u.astype(np.float32), v.astype(np.float32)
    st.scale = (1.0 + 0.10 * p).astype(np.float32)
    ui = float(1 - F.ss(t, 0.55, 0.95))
    st.extra, st.rects = chrome(t, ui=ui, typed=5, entered=t >= ENTER, caret=caret_on(t))
    return st


def _rot(vec, axis, th):
    """rotate a fixed vector about per-glyph unit axes by per-glyph angles (Rodrigues)"""
    c, s = np.cos(th), np.sin(th); v = np.broadcast_to(vec, axis.shape)
    return v * c + np.cross(axis, v) * s + axis * (axis @ vec)[:, None] * (1 - c)


B1 = weightless


# ================================================================================================================
# B4  TUNNEL: concentric rings of text along +z.  Ring k sits at z = Z0 + k * GAP, radius R, rotating alternately;
#     the camera flies down the axis at SPEED px/s and is at z = CAM_Z(22.5) on the boundary.  Every glyph is on a ring,
#     in reading order, ring after ring.  Rings glow in syntax colours that cycle along the tunnel; the far end is the
#     brightest, the light the square will open into.
# ================================================================================================================
T_AX = np.array([540.0, 675.0])                   # the tunnel's axis in x, y (world)
T_R, T_GAP, T_Z0, T_SPEED, T_SCALE = 560.0, 150.0, 20000.0, 1600.0, 1.55
T_CAM_Z = T_Z0 - 700.0                            # camera z at 22.5


@functools.lru_cache(maxsize=1)
def _tunnel_layout():
    m = mat(); ids = np.arange(m.n); k, ring_of, pos0, u0, v0, ang0 = 0, np.zeros(m.n, int), np.zeros((m.n, 3)), None, None, np.zeros(m.n)
    U, V = np.zeros((m.n, 3)), np.zeros((m.n, 3)); r = 0
    while k < m.n:
        sl = shapes.ring(m, ids[k:], (T_AX[0], T_AX[1], T_Z0 + r * T_GAP), (0, 0, 1), T_R, scale=T_SCALE, gap=0.6, inward=True)
        n = len(sl.ids); ring_of[k:k + n] = r; pos0[k:k + n] = sl.pos; U[k:k + n] = sl.u; V[k:k + n] = sl.v
        ang0[k:k + n] = np.arctan2(sl.pos[:, 1] - T_AX[1], sl.pos[:, 0] - T_AX[0]); k += n; r += 1
    return ring_of, ang0, r


def tunnel_camera(t):
    z = T_CAM_Z + T_SPEED * (t - 22.5)
    return Camera(np.array([T_AX[0], T_AX[1], z]), np.array([T_AX[0], T_AX[1], z + 1000.0]), focal=1150.0,
                  focus=1400.0, aperture=3.0, near=60.0)


def tunnel_look():
    return Look(bg_top=np.array([0.004, 0.004, 0.012]), bg_bottom=np.array([0.004, 0.004, 0.012]),
                bg_glow=(540, 675, 160, np.array([0.10, 0.08, 0.16])), fog=np.array([0.02, 0.015, 0.04]),
                fog_density=1 / 5200, fog_start=1500, bloom=0.85, bloom_threshold=0.5, additive=0.5, occlusion=2.0, vignette=0.3)


TUNNEL_COLORS = np.stack([S.THEME[c] for c in ("kw", "op", "str", "num", "fn", "self", "deco", "bi")])


def tunnel(t):
    """B4"""
    m = mat(); ring_of, ang0, nr = _tunnel_layout()
    spin = np.where(ring_of % 2 == 0, 1.0, -1.0) * (0.22 + 0.05 * (ring_of % 3))
    ang = ang0 + spin * (t - 22.5)
    breathe = 1 + 0.035 * np.sin(F.TAU * (t - 22.5) * 2 - ring_of * 0.5)          # rings breathe on the beat (2 Hz)
    rad = T_R * breathe
    z = T_Z0 + ring_of * T_GAP
    pos = np.stack([T_AX[0] + rad * np.cos(ang), T_AX[1] + rad * np.sin(ang), z], -1)
    radial = np.stack([np.cos(ang), np.sin(ang), np.zeros_like(ang)], -1)
    tang = np.stack([-np.sin(ang), np.cos(ang), np.zeros_like(ang)], -1)
    st = blank(m, tunnel_camera(t), tunnel_look())
    st.pos = pos.astype(np.float32); st.u = tang.astype(np.float32); st.v = (-radial).astype(np.float32)
    hue = (ring_of * 0.37 + (t - 22.5) * 1.0) % len(TUNNEL_COLORS)
    i0 = np.floor(hue).astype(int); fr = (hue - i0)[:, None]
    base = TUNNEL_COLORS[i0] * (1 - fr) + TUNNEL_COLORS[(i0 + 1) % len(TUNNEL_COLORS)] * fr
    st.color = (base * 0.75 + m.syntax * 0.25).astype(np.float32)
    beat = F.pulse(TL.beat_phase(t) * TL.BEAT, 0.0, 0.02, 0.18)
    st.bright = (1.0 + 0.5 * beat + 0.25 * np.sin(ang * 3 + ring_of)).astype(np.float32)
    st.weight = np.full(m.n, 0.55, np.float32); st.scale = np.full(m.n, T_SCALE, np.float32)
    return st


B4 = tunnel


# ================================================================================================================
# B2, B3, B5: published by their owners.  The stand-ins are deliberately plain, only good enough to develop against.
# ================================================================================================================
def _published(name):
    mod = TL.module(name)
    return getattr(mod, "final_form", None) if mod is not None else None


def B2(t):
    f = _published("deep"); return f(t) if f else _standin_breach(t)


def B3(t):
    f = _published("menagerie"); return f(t) if f else _standin_stag(t)


def B5(t):
    f = _published("cathedral"); return f(t) if f else _standin_cathedral(t)


def _silhouette_state(t, sdf, bbox, scale, palette, cam, look, z=0.0, rest_z=4000.0):
    """a stand-in form: the silhouette typeset with code, everything else a dim field far behind it"""
    m = mat(); al = shapes.Allocator(m, 0.1)
    sl = shapes.fill(m, al.peek(), sdf, bbox, scale=scale); al.take(sl.ids)
    st = blank(m, cam, look); rest = al.rest()
    g = np.random.default_rng(5); n = len(rest)
    st.pos[rest] = np.stack([g.uniform(-3000, 4000, n), g.uniform(-2500, 3500, n), z + rest_z + g.uniform(0, 3000, n)], -1)
    st.pos[sl.ids] = sl.pos + np.array([0, 0, z]); st.pos[sl.ids, 1] += 0
    inside = np.ones(len(sl.ids)); light = F.clamp01(0.5 - sl.y / 2000 + 0.3 * F.rand(m, 9)[sl.ids])
    st.color[sl.ids] = F.ramp(light, (0, 1), palette) * 0.8 + m.syntax[sl.ids] * 0.2
    st.bright[sl.ids] = 0.9 + 0.6 * light; st.weight[sl.ids] = 0.5 + 0.4 * light
    st.bright[rest] = 0.35; st.weight[rest] = 0.1; st.color[rest] = m.syntax[rest] * 0.6
    return st


@functools.lru_cache(maxsize=1)
def _stag_cache():
    def sdf(x, y):
        d = F.sd_ellipse(x, y, 520, 820, 250, 120)
        d = F.smin(d, F.sd_segment(x, y, 700, 760, 790, 520, 70, 45), 30)                  # neck
        d = F.smin(d, F.sd_ellipse(x, y, 830, 480, 90, 48), 20)                            # head
        for lx in (330, 400, 620, 690):
            d = F.smin(d, F.sd_segment(x, y, lx, 860, lx + 10, 1180, 26, 12), 12)          # legs
        for sgn in (-1, 1):                                                                 # antlers: branching
            pts = [(800, 440), (760 + 40 * sgn, 330), (700 + 90 * sgn, 200), (640 + 140 * sgn, 90)]
            d = np.minimum(d, F.sd_polyline(x, y, pts, [14, 11, 8, 5]))
            for (bx, by), L in zip(pts[1:3], (90, 70)):
                d = np.minimum(d, F.sd_segment(x, y, bx, by, bx + 60 * sgn, by - L, 8, 4))
        return d
    return sdf


@functools.lru_cache(maxsize=2)
def _standin_stag_static():
    return _standin_stag_build(0.0)


def _standin_stag(t):
    return _standin_stag_static().copy()


def _standin_stag_build(t):
    from .engine.state import Look
    look = Look(bg_top=S.MENAGERIE["dusk"], bg_bottom=np.array([0.01, 0.008, 0.02]), bloom=0.5, additive=0.2)
    return _silhouette_state(t, _stag_cache(), (0, 0, S.W, S.H), 1.0, [S.MENAGERIE["ember"], S.MENAGERIE["ivory"]],
                             Camera.editor(), look)


def _standin_breach(t):
    return _standin_stag(t)


@functools.lru_cache(maxsize=1)
def _cathedral_cache():
    def sdf(x, y):
        d = F.sd_box(x, y, 540, 900, 330, 360)                                              # nave front
        d = np.minimum(d, F.sd_polygon(x, y, [(210, 560), (540, 260), (870, 560)]))       # gable
        d = np.minimum(d, F.sd_polygon(x, y, [(480, 1260), (480, 300), (540, -260), (600, 300), (600, 1260)]))  # spire
        d = np.maximum(d, -F.sd_circle(x, y, 540, 640, 70))                                 # rose window (dark)
        return d
    return sdf


@functools.lru_cache(maxsize=2)
def _standin_cathedral_static():
    return _standin_cathedral_build(0.0)


def _standin_cathedral(t):
    return _standin_cathedral_static().copy()


def _standin_cathedral_build(t):
    look = Look(bg_top=S.CATHEDRAL["night"], bg_bottom=np.array([0.02, 0.015, 0.01]), bloom=0.6, additive=0.2,
                vignette=0.3)
    cam = Camera(np.array([540, 900, -2600.0]), np.array([540, 520, 0.0]), focal=1600.0)
    return _silhouette_state(t, _cathedral_cache(), (0, -400, S.W, S.H), 1.0, [S.CATHEDRAL["stone"], S.CATHEDRAL["sodium"]],
                             cam, look)


# ================================================================================================================
# stand-ins for whole scenes that do not exist yet: a murmuration from the opening boundary to the closing one
# ================================================================================================================
OPEN = {"deep": B1, "menagerie": B2, "abstraction": B3, "cathedral": B4, "return": B5}
CLOSE = {"editor": B1, "deep": B2, "menagerie": B3, "abstraction": B4, "cathedral": B5, "return": lambda t: home(0.0)}


def standin(name, t):
    """a scene that does not exist yet: its opening boundary flies to its closing one as a murmuration, the camera
    easing between the two boundaries' cameras and the flock kept 1800 px in front of it"""
    from .engine import flights
    s = TL.scene(name); t0, t1 = s[3], s[4]
    a, b = OPEN.get(name, home)(t0), CLOSE[name](t1)
    def cam(tt):
        return a.camera.lerp(b.camera, float(F.sss((tt - t0) / (t1 - t0))))
    def center(tt):
        c = cam(tt); return np.asarray(c.pos) + c.basis()[2] * 1800.0
    out = flights.murmuration(a, b, t, t0, t1, mat(), center, radius=420.0, bright=0.6, weight=0.2)
    out.camera = cam(t); out.look = a.look.lerp(b.look, float(F.sss((t - t0) / (t1 - t0))))
    out.look.additive = min(out.look.additive, 0.25); out.look.bloom = min(out.look.bloom, 0.5)
    return out
