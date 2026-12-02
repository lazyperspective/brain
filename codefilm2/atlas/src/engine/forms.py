"""forms.py -- typesetting text onto solid forms: planes, cylinders, ellipsoids.

Every form returns its glyph slots as (P positions, U baselines, V downs, N outward normals), all (n, 3), with the
text laid in rows: along U one advance apart, down V one line apart, so any run of slots is a readable line of code.
shade() lights such slots from point lights (lanterns, windows, neon) with the cosine law and inverse square, hides
the faces turned away from the camera, and makes the nearest glyphs win where forms overlap.
"""
import numpy as np
from . import style as S, light


def plane(origin, u, v, width, height, em, line=S.LINE):
    u = np.asarray(u, float); v = np.asarray(v, float); origin = np.asarray(origin, float)
    nu, nv = max(int(width / (0.6 * em)), 1), max(int(height / (line * em)), 1)
    i, j = np.meshgrid(np.arange(nu), np.arange(nv))
    P = origin[None] + ((i.ravel() + 0.5) * 0.6 * em)[:, None] * u[None] + ((j.ravel() + 0.5) * line * em)[:, None] * v[None]
    n = np.cross(u, v); n /= np.linalg.norm(n)                       # the side the text reads from
    k = len(P)
    return P, np.broadcast_to(u, (k, 3)).copy(), np.broadcast_to(v, (k, 3)).copy(), np.broadcast_to(n, (k, 3)).copy()


def cylinder(base, radius, height, em, line=S.LINE, phase=0.0):
    """an upright cylinder from base (x, y, z) up `height`; rows run round it"""
    base = np.asarray(base, float)
    nr = max(int(2 * np.pi * radius / (0.6 * em)), 3); nv = max(int(height / (line * em)), 1)
    i, j = np.meshgrid(np.arange(nr), np.arange(nv))
    a = phase + 2 * np.pi * (i.ravel() + 0.5) / nr
    y = height - (j.ravel() + 0.5) * line * em
    N_ = np.stack([np.sin(a), 0 * a, -np.cos(a)], -1)
    P = base[None] + N_ * radius + np.stack([0 * a, y, 0 * a], -1)
    U = np.stack([np.cos(a), 0 * a, np.sin(a)], -1)
    V = np.broadcast_to(np.array([0.0, -1.0, 0.0]), U.shape).copy()
    return P, U, V, N_


def ellipsoid(centre, rx, ry, em, line=S.LINE, cap=0.0):
    """rows of text on latitudes of an ellipsoid of revolution (radius rx round, half-height ry); cap trims the poles"""
    centre = np.asarray(centre, float)
    Ps, Us, Vs, Ns = [], [], [], []
    meridian = np.pi * (rx + ry) / 2
    nv = max(int(meridian / (line * em)), 2)
    for j in range(nv):
        th = np.pi * (j + 0.5) / nv
        if np.cos(th) > 1 - cap or np.cos(th) < -(1 - cap): continue
        r = rx * np.sin(th); y = ry * np.cos(th)
        nr = max(int(2 * np.pi * r / (0.6 * em)), 3)
        a = 2 * np.pi * (np.arange(nr) + 0.5 * (j % 2)) / nr
        P = centre[None] + np.stack([r * np.sin(a), np.full(nr, y), -r * np.cos(a)], -1)
        U = np.stack([np.cos(a), 0 * a, np.sin(a)], -1)
        V = np.stack([rx * np.cos(th) * np.sin(a), np.full(nr, -ry * np.sin(th)), -rx * np.cos(th) * np.cos(a)], -1)
        V /= np.linalg.norm(V, axis=1, keepdims=True)
        N_ = np.stack([np.sin(th) * np.sin(a) / rx, np.full(nr, np.cos(th) / ry), -np.sin(th) * np.cos(a) / rx], -1)
        N_ /= np.linalg.norm(N_, axis=1, keepdims=True)
        Ps.append(P); Us.append(U); Vs.append(V); Ns.append(N_)
    return tuple(np.concatenate(x) for x in (Ps, Us, Vs, Ns))


def join(*forms):
    return tuple(np.concatenate([f[i] for f in forms]) for i in range(4))


def irradiance(P, N_, LP, LPhi):
    """light from point lights (no shadows) onto surfaces"""
    hor = np.full((len(P), 1), -1.0, np.float32)
    return light.irradiance(np.ascontiguousarray(P, np.float64), np.ascontiguousarray(N_, np.float64), hor,
                            np.asarray(LP, np.float64).reshape(-1, 3), np.asarray(LPhi, np.float64).reshape(-1, 3),
                            np.array([0.0, -1e6, 0.0]), np.zeros(3), np.array([0.0, 1.0, 0.0]))


def facing(P, N_, cam):
    """1 where a surface faces the camera, fading to 0 edge-on and behind"""
    d = np.asarray(cam.pos)[None] - P
    c = (d * N_).sum(1) / np.maximum(np.linalg.norm(d, axis=1), 1e-9)
    return np.clip(c * 6.0 + 0.3, 0, 1)


def nearest_wins(screen, power=3.0, ref=10.0):
    """within one solid layer, nearer glyphs dominate where glyphs overlap"""
    screen.occw = np.clip((ref / np.maximum(screen.z, 0.05)) ** power, 1e-6, 1e8).astype(np.float32)
    return screen
