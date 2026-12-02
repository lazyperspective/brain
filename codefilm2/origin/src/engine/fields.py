"""fields.py -- the maths a scene paints with: easing, per-glyph randomness, smooth noise, curl noise, 2D signed
distance functions, and the mapping from an analytic field to a glyph's colour, brightness and weight.

Everything is vectorised over glyph arrays and deterministic in t, so any frame can be rendered alone, in any order,
on any core.  Units are world pixels and seconds.
"""
import numpy as np

TAU = 2 * np.pi


# ---- easing -------------------------------------------------------------------------------------------------------
def clamp01(x):
    return np.clip(x, 0.0, 1.0)

def ss(x, a=0.0, b=1.0):
    """smoothstep from a to b"""
    x = clamp01((np.asarray(x, np.float64) - a) / (b - a)); return x * x * (3 - 2 * x)

def sss(x, a=0.0, b=1.0):
    """smootherstep (zero velocity AND acceleration at both ends)"""
    x = clamp01((np.asarray(x, np.float64) - a) / (b - a)); return x * x * x * (x * (6 * x - 15) + 10)

def ease_in(x, k=2.0):
    return clamp01(x) ** k

def ease_out(x, k=2.0):
    return 1 - (1 - clamp01(x)) ** k

def ease_io(x, k=3.0):
    """symmetric ease-in-out of power k"""
    x = clamp01(x); return np.where(x < 0.5, 0.5 * (2 * x) ** k, 1 - 0.5 * (2 - 2 * x) ** k)

def ease_out_back(x, s=1.4):
    x = clamp01(x) - 1; return 1 + x * x * ((s + 1) * x + s)

def ease_out_expo(x, k=7.0):
    x = clamp01(x); return (1 - np.exp(-k * x)) / (1 - np.exp(-k))

def window(t, t0, t1, fade_in=0.25, fade_out=0.25):
    """1 inside [t0, t1], smooth ramps of the given lengths outside"""
    return ss(t, t0 - fade_in, t0) * (1 - ss(t, t1, t1 + fade_out))

def pulse(t, t0, attack=0.03, decay=0.35):
    """an envelope that hits at t0 (a beat) and decays exponentially"""
    d = np.asarray(t, np.float64) - t0
    return np.where(d < 0, np.exp(-(d / max(attack, 1e-4)) ** 2), np.exp(-d / decay))

def stagger(order, t, t0, dur, spread):
    """per-glyph progress 0..1: glyph with order 0 runs t0..t0+dur, order 1 runs t0+spread..t0+spread+dur"""
    return clamp01((t - t0 - spread * np.asarray(order, np.float64)) / dur)


# ---- randomness ---------------------------------------------------------------------------------------------------
def rand(mat, k=0):
    """a fixed uniform random number per glyph for stream k (stable across frames and processes)"""
    h = (mat.hash * (12.9898 + 7.233 * k) + mat.hash2 * (78.233 + 3.71 * k) + 0.1234 * k) * 43758.5453
    return h - np.floor(h)

def rand_normal(mat, k=0):
    u1, u2 = np.maximum(rand(mat, 2 * k + 101), 1e-9), rand(mat, 2 * k + 102)
    return np.sqrt(-2 * np.log(u1)) * np.cos(TAU * u2)

def rand_sphere(mat, k=0):
    """uniform points in the unit ball"""
    z = 2 * rand(mat, k + 201) - 1; a = TAU * rand(mat, k + 202); r = rand(mat, k + 203) ** (1 / 3)
    s = np.sqrt(1 - z * z); return np.stack([s * np.cos(a), s * np.sin(a), z], -1) * r[:, None]

def rand_dir(mat, k=0):
    z = 2 * rand(mat, k + 211) - 1; a = TAU * rand(mat, k + 212); s = np.sqrt(1 - z * z)
    return np.stack([s * np.cos(a), s * np.sin(a), z], -1)


# ---- smooth noise and curl noise ------------------------------------------------------------------------------------
def _waves(seed, n, dim=3):
    g = np.random.default_rng(seed)
    k = g.normal(size=(n, dim)); k /= np.linalg.norm(k, axis=1, keepdims=True)
    k *= (0.6 + 0.8 * g.random(n))[:, None]
    return k, g.random(n) * TAU, (0.5 + g.random(n)), g.normal(size=n)

_WAVES = {}
def _w(seed, n, dim):
    key = (seed, n, dim)
    if key not in _WAVES: _WAVES[key] = _waves(seed, n, dim)
    return _WAVES[key]

def noise(p, t=0.0, scale=300.0, speed=0.3, seed=0, octaves=8):
    """smooth scalar noise in -1..1 over world points p (..., 3) or (..., 2), a sum of travelling plane waves"""
    p = np.asarray(p, np.float64); k, ph, om, _ = _w(seed, octaves, p.shape[-1])
    arg = (p / scale) @ k.T + ph + om * speed * t
    return np.sin(arg).sum(-1) / np.sqrt(octaves / 2) * 0.7

def curl(p, t=0.0, scale=300.0, speed=0.3, seed=0, octaves=6):
    """divergence-free 3D vector field (curl of a sum-of-sines vector potential), roughly unit magnitude.
    Moving glyphs along it gives the smoke-and-starling swirl with no clumping and no sources or sinks."""
    p = np.asarray(p, np.float64); out = np.zeros(p.shape)
    for c in range(3):                                                  # vector potential component c
        k, ph, om, amp = _w(seed * 7 + c + 1, octaves, 3)
        arg = (p / scale) @ k.T + ph + om * speed * t
        g = np.cos(arg) * amp                                           # d/dp of sin = k cos
        grad = g @ k                                                    # (..., 3): gradient of psi_c (times scale)
        if c == 0: out[..., 1] += grad[..., 2]; out[..., 2] -= grad[..., 1]
        if c == 1: out[..., 2] += grad[..., 0]; out[..., 0] -= grad[..., 2]
        if c == 2: out[..., 0] += grad[..., 1]; out[..., 1] -= grad[..., 0]
    return out / np.sqrt(octaves)

def curl2(p, t=0.0, scale=300.0, speed=0.3, seed=0, octaves=6):
    """divergence-free 2D field: the perpendicular gradient of a scalar stream function"""
    p = np.asarray(p, np.float64)[..., :2]; k, ph, om, amp = _w(seed * 7 + 11, octaves, 2)
    arg = (p / scale) @ k.T + ph + om * speed * t
    grad = (np.cos(arg) * amp) @ k
    return np.stack([grad[..., 1], -grad[..., 0]], -1) / np.sqrt(octaves)


# ---- 2D signed distance functions (negative inside), in world px ----------------------------------------------------------
def sd_circle(x, y, cx, cy, r):
    return np.hypot(x - cx, y - cy) - r

def sd_ellipse(x, y, cx, cy, rx, ry):
    """approximate (good near the boundary)"""
    k0 = np.hypot((x - cx) / rx, (y - cy) / ry); k1 = np.hypot((x - cx) / rx ** 2, (y - cy) / ry ** 2)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-9)

def sd_box(x, y, cx, cy, hw, hh, r=0.0):
    qx, qy = np.abs(x - cx) - hw + r, np.abs(y - cy) - hh + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r

def sd_segment(x, y, ax, ay, bx, by, r0, r1=None):
    """a capsule from a to b whose radius tapers from r0 to r1"""
    r1 = r0 if r1 is None else r1
    px, py, vx, vy = x - ax, y - ay, bx - ax, by - ay
    h = np.clip((px * vx + py * vy) / max(vx * vx + vy * vy, 1e-9), 0, 1)
    return np.hypot(px - vx * h, py - vy * h) - (r0 + (r1 - r0) * h)

def sd_polyline(x, y, pts, r):
    """a tapered stroke through points; r is a scalar or one radius per point"""
    pts = np.asarray(pts, float); r = np.broadcast_to(np.asarray(r, float), (len(pts),))
    d = np.full(np.shape(x), np.inf)
    for i in range(len(pts) - 1):
        d = np.minimum(d, sd_segment(x, y, pts[i, 0], pts[i, 1], pts[i + 1, 0], pts[i + 1, 1], r[i], r[i + 1]))
    return d

def sd_polygon(x, y, pts):
    """exact signed distance to a closed polygon"""
    pts = np.asarray(pts, float); x = np.asarray(x, float); y = np.asarray(y, float)
    d = (x - pts[0, 0]) ** 2 + (y - pts[0, 1]) ** 2; s = np.ones_like(x)
    for i in range(len(pts)):
        j = i - 1; ex, ey = pts[j, 0] - pts[i, 0], pts[j, 1] - pts[i, 1]; wx, wy = x - pts[i, 0], y - pts[i, 1]
        h = np.clip((wx * ex + wy * ey) / (ex * ex + ey * ey), 0, 1); bx, by = wx - ex * h, wy - ey * h
        d = np.minimum(d, bx * bx + by * by)
        c1 = y >= pts[i, 1]; c2 = y < pts[j, 1]; c3 = ex * wy > ey * wx
        flip = (c1 & c2 & c3) | (~c1 & ~c2 & ~c3); s = np.where(flip, -s, s)
    return s * np.sqrt(d)

def smin(a, b, k=20.0):
    """smooth union of two distances"""
    h = clamp01(0.5 + 0.5 * (b - a) / k); return b * (1 - h) + a * h - k * h * (1 - h)

def smax(a, b, k=20.0):
    return -smin(-a, -b, k)

def rotate(x, y, cx, cy, ang):
    """coordinates of (x, y) in a frame rotated by ang around (cx, cy)"""
    c, s = np.cos(ang), np.sin(ang); dx, dy = x - cx, y - cy
    return c * dx + s * dy, -s * dx + c * dy

def coverage(sd, soft=1.5):
    """inside-ness 0..1 from a signed distance, anti-aliased over `soft` px"""
    return clamp01(0.5 - np.asarray(sd) / (2 * soft))


# ---- colour ---------------------------------------------------------------------------------------------------------
def ramp(x, stops, colors):
    """piecewise-linear colour ramp: x (N,), stops ascending, colors (len(stops), 3) -> (N, 3)"""
    x = np.asarray(x, np.float64); colors = np.asarray(colors, np.float32)
    return np.stack([np.interp(x, stops, colors[:, c]) for c in range(3)], -1).astype(np.float32)

def tint(base, target, amount):
    """move colours toward a target colour by amount (scalar or per glyph), keeping a trace of the base"""
    a = np.asarray(amount, np.float32); a = a[..., None] if a.ndim else a
    return base * (1 - a) + np.asarray(target, np.float32) * a

def hsv(h, s, v):
    """vectorised HSV -> RGB, h in turns"""
    h = np.asarray(h) % 1.0 * 6; i = np.floor(h).astype(int) % 6; f = h - np.floor(h)
    s = np.asarray(s, float) * np.ones_like(h); v = np.asarray(v, float) * np.ones_like(h)
    p, q, t_ = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t_, v]); g = np.choose(i, [t_, v, v, q, p, p]); b = np.choose(i, [p, p, t_, v, v, q])
    return np.stack([r, g, b], -1).astype(np.float32)


def paint(st, inside, light, palette_in, palette_out=None, syntax_keep=0.2, mat=None,
          w_in=(0.45, 1.0), w_out=(0.0, 0.33), b_in=(0.75, 1.7), b_out=(0.1, 0.9)):
    """the prototype's brush, generalised: an analytic field over glyphs -> colour, brightness and weight.
    inside (N,) 0..1 is how much a glyph belongs to the form; light (N,) 0..1 its shading.
    palette_in / palette_out: ((stops), (colours)) ramps over light.  A trace of each glyph's syntax colour is kept so
    the picture is still visibly code.  Weight is the brush: light glyphs heavy, shadows thin."""
    inside = clamp01(inside); light = clamp01(light)
    cin = ramp(light, *palette_in); cout = ramp(light, *palette_out) if palette_out else cin
    col = cin * inside[:, None] + cout * (1 - inside)[:, None]
    if mat is not None and syntax_keep > 0: col = col * (1 - syntax_keep) + mat.syntax * syntax_keep
    st.color = col.astype(np.float32)
    st.weight = (inside * (w_in[0] + (w_in[1] - w_in[0]) * light) + (1 - inside) * (w_out[0] + (w_out[1] - w_out[0]) * light)).astype(np.float32)
    st.bright = (inside * (b_in[0] + (b_in[1] - b_in[0]) * light ** 1.2) + (1 - inside) * (b_out[0] + (b_out[1] - b_out[0]) * light ** 2)).astype(np.float32)
    return st


def noise_grad(p, t=0.0, scale=300.0, speed=0.3, seed=0, octaves=8):
    """noise() and its spatial gradient (per world px): the gradient lets glyphs be drawn onto the noise's zero set,
    which is how sheets and filaments of gas are made"""
    p = np.asarray(p, np.float64); k, ph, om, _ = _w(seed, octaves, p.shape[-1])
    arg = (p / scale) @ k.T + ph + om * speed * t; c = 0.7 / np.sqrt(octaves / 2)
    return np.sin(arg).sum(-1) * c, (np.cos(arg) @ k) * (c / scale)
