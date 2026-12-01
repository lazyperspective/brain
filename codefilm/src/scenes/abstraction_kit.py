"""scenes/abstraction_kit.py -- small tools the drop is built with, kept apart from the choreography.

  * oriented-glyph frames as quaternions, so a glyph lying on one surface can turn smoothly onto another one
    (a sphere's skin, a ring, a flat page) along the shortest rotation, even when it has to turn right round;
  * the score as curves: the kicks, snares and the per-frame energy that plan/beats.json exports from audio/score.py;
  * a few lines of geometry (rotation matrices, the Gudermannian that turns Mercator rows into latitudes).

Everything is vectorised over glyphs and pure in t.
"""
import functools, json, os
import numpy as np

TAU = 2 * np.pi


# ---- frames ---------------------------------------------------------------------------------------------------------
def unit(x):
    n = np.linalg.norm(x, axis=-1, keepdims=True); return x / np.maximum(n, 1e-12)


def quat_from_frame(u, v):
    """(N,3) baseline and down vectors -> (N,4) unit quaternions (w, x, y, z) of the rotation whose columns are
    u, v and u x v.  Shepperd's method, branch-free: all four candidates are formed and the stable one is kept."""
    u = unit(np.asarray(u, np.float64)); n = unit(np.cross(u, np.asarray(v, np.float64))); v = np.cross(n, u)
    m00, m10, m20 = u[:, 0], u[:, 1], u[:, 2]
    m01, m11, m21 = v[:, 0], v[:, 1], v[:, 2]
    m02, m12, m22 = n[:, 0], n[:, 1], n[:, 2]
    tr = m00 + m11 + m22
    cand = np.stack([tr, m00, m11, m22], -1); b = np.argmax(cand, -1)
    s = lambda x: 0.5 * np.sqrt(np.maximum(x, 1e-12))
    w0 = s(1 + tr); x1 = s(1 + m00 - m11 - m22); y2 = s(1 - m00 + m11 - m22); z3 = s(1 - m00 - m11 + m22)
    q = np.empty((len(u), 4))
    qa = np.stack([w0, (m21 - m12) / (4 * w0), (m02 - m20) / (4 * w0), (m10 - m01) / (4 * w0)], -1)
    qb = np.stack([(m21 - m12) / (4 * x1), x1, (m01 + m10) / (4 * x1), (m02 + m20) / (4 * x1)], -1)
    qc = np.stack([(m02 - m20) / (4 * y2), (m01 + m10) / (4 * y2), y2, (m12 + m21) / (4 * y2)], -1)
    qd = np.stack([(m10 - m01) / (4 * z3), (m02 + m20) / (4 * z3), (m12 + m21) / (4 * z3), z3], -1)
    for k, qq in enumerate((qa, qb, qc, qd)): q[b == k] = qq[b == k]
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def frame_from_quat(q):
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    u = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)], -1)
    v = np.stack([2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)], -1)
    return u, v


def slerp(q0, q1, s):
    """per-glyph spherical interpolation of unit quaternions; s scalar or (N,)"""
    s = np.broadcast_to(np.asarray(s, np.float64), (len(q0),))[:, None]
    d = (q0 * q1).sum(1, keepdims=True); q1 = np.where(d < 0, -q1, q1); d = np.abs(d)
    th = np.arccos(np.clip(d, -1, 1)); sn = np.sin(th)
    lin = sn < 1e-4
    a = np.where(lin, 1 - s, np.sin((1 - s) * th) / np.where(lin, 1, sn))
    b = np.where(lin, s, np.sin(s * th) / np.where(lin, 1, sn))
    q = a * q0 + b * q1
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def turn(u0, v0, u1, v1, s):
    """glyph frames turned from (u0, v0) to (u1, v1) by fraction s along the shortest rotation"""
    s = np.asarray(s, np.float64)
    if s.ndim == 0 and s <= 0: return np.asarray(u0, np.float64), np.asarray(v0, np.float64)
    if s.ndim == 0 and s >= 1: return np.asarray(u1, np.float64), np.asarray(v1, np.float64)
    return frame_from_quat(slerp(quat_from_frame(u0, v0), quat_from_frame(u1, v1), s))


def rot_x(a):
    c, s = np.cos(a), np.sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_y(a):
    c, s = np.cos(a), np.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_z(a):
    c, s = np.cos(a), np.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def gd(x):
    """the Gudermannian: Mercator's y (in radii) -> latitude.  Rows evenly spaced in Mercator y carry glyphs whose
    width and height shrink together toward the poles, so text on a globe keeps its shape everywhere."""
    return np.arctan(np.sinh(x))


def axis_angle(axis, ang):
    """rotation matrix about a unit axis"""
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); c, s = np.cos(ang), np.sin(ang)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def mat_slerp(R0, R1, s):
    """interpolate two rotation matrices (rows or columns, consistently) along the shortest rotation"""
    q = slerp(quat_from_frame(R0[:, 0][None], R0[:, 1][None]), quat_from_frame(R1[:, 0][None], R1[:, 1][None]), s)
    u, v = frame_from_quat(q); u, v = u[0], v[0]
    return np.stack([u, v, np.cross(u, v)], -1)


# ---- the score as curves -----------------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def score():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "plan", "beats.json")
    b = json.load(open(p))
    hits = {}
    for h in b["hits"]: hits.setdefault(h["kind"], []).append(h["time"])
    energy = {k: np.asarray(v, np.float64) for k, v in b["energy"].items()}
    return {k: np.asarray(sorted(v)) for k, v in hits.items()}, energy, float(b["fps"])


def hits(kind, t0=-1e9, t1=1e9):
    h = score()[0].get(kind, np.zeros(0)); return h[(h >= t0) & (h <= t1)]


def energy(t, curve="overall"):
    """the score's per-frame energy (0..1) at time t, linearly interpolated between frames"""
    e, fps = score()[1][curve], score()[2]
    x = np.clip(t * fps, 0, len(e) - 1); i = int(np.floor(x)); f = x - i
    return float(e[i] * (1 - f) + e[min(i + 1, len(e) - 1)] * f)


def hit_env(t, kind, t0=-1e9, t1=1e9, decay=0.22, attack=0.0):
    """the sum of decaying envelopes of every hit of `kind` up to t (attack 0: it lands on the frame of the hit)"""
    h = hits(kind, t0, t1); d = t - h; d = d[d >= -attack - 1e-9]
    if attack > 0: return float(np.sum(np.where(d < 0, np.exp(-(d / attack) ** 2), np.exp(-np.maximum(d, 0) / decay))))
    return float(np.sum(np.exp(-d / decay)))


def last_hit(t, kind, t0=-1e9):
    """time of the most recent hit of `kind` at or before t (or None)"""
    h = hits(kind, t0, t + 1e-9); return float(h[-1]) if len(h) else None
