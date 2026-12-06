"""mirror.py -- still and moving water as a true mirror: the world drawn again, upside down, seen through waves.

The world above the water plane y = y0 is drawn a second time, mirrored in it, at half size (shot.Frame with every
glyph mirrored, its letters flipped).  For every pixel that looks down at the water, the point it sees on the plane,
the slope of the waves there and the exact reflected ray are found; the reflection is fetched where that ray's
mirror image lands in the mirrored picture, so every wave bends it.  Waves finer than the pixel's footprint cannot be
resolved: they are filtered out of the slope and their energy becomes a vertical smear instead, which is why a far
reflection streaks.  Fresnel (Schlick) weighs mirror against body: a glass floor straight down, a mirror toward the
horizon.  The water is only where the depth buffer says nothing solid stands in front of it.
"""
import functools, math
import numpy as np
import cv2
from numba import njit
from . import style as S, noise as N

G = 9.81


@functools.lru_cache(maxsize=16)
def waves(k=16, lam0=0.3, lam1=30.0, steep=0.0032, heading=180.0, spread=55.0, seed=801):
    """k travelling deep-water waves from lam0 to lam1 metres, mostly heading `heading` degrees (0 = +z)"""
    lam = lam0 * (lam1 / lam0) ** (np.arange(k) / max(k - 1, 1))
    ang = np.radians(heading + spread * (N.rand(k, seed) - 0.5) * 2)
    kx, kz = np.sin(ang) * 2 * np.pi / lam, np.cos(ang) * 2 * np.pi / lam
    st = steep * (0.7 + 0.6 * N.rand(k, seed + 1))
    amp = st * lam / (2 * np.pi)
    omega = np.sqrt(G * 2 * np.pi / lam)
    phase = 2 * np.pi * N.rand(k, seed + 2)
    return np.stack([kx, kz, amp, omega, phase, lam], -1)


@njit(cache=True, fastmath=True)
def surface(W, x, z, t, fa, fp, vx, vz):
    """height, slopes and the slope variance removed by a footprint (fa along the view, fp across it)"""
    h = 0.0; sx = 0.0; sz = 0.0; lost = 0.0
    for i in range(W.shape[0]):
        kx, kz, a, om, ph, lam = W[i, 0], W[i, 1], W[i, 2], W[i, 3], W[i, 4], W[i, 5]
        kk = math.sqrt(kx * kx + kz * kz)
        ca = abs(kx * vx + kz * vz) / kk; sa = math.sqrt(max(1 - ca * ca, 0.0))
        foot = math.sqrt((fa * ca) ** 2 + (fp * sa) ** 2)
        att = math.exp(-(2.2 * foot / lam) ** 2)
        th = kx * x + kz * z - om * t + ph
        s, c = math.sin(th), math.cos(th)
        h += a * s * att
        sx += a * kx * c * att; sz += a * kz * c * att
        lost += 0.5 * (a * kk) ** 2 * (1 - att * att)
    return h, sx, sz, lost


@njit(cache=True, fastmath=True)
def heights(W, x, z, t, foot):
    n = x.shape[0]; out = np.empty((n, 3))
    for i in range(n):
        h, sx, sz, _ = surface(W, x[i], z[i], t, foot[i], foot[i], 0.0, 1.0)
        out[i, 0] = h; out[i, 1] = sx; out[i, 2] = sz
    return out


@njit(cache=True, fastmath=True)
def _map(W, R, o, f, t, q, h, w, Wf, Hf, y0, F0):
    mx = np.full((h, w), -1.0, np.float32); my = np.full((h, w), -1.0, np.float32)
    F = np.zeros((h, w), np.float32); rough = np.zeros((h, w), np.float32)
    wx = np.zeros((h, w), np.float32); wz = np.zeros((h, w), np.float32); zd = np.full((h, w), np.inf, np.float32)
    oy = o[1] - y0
    for j in range(h):
        for i in range(w):
            sx_ = (i + 0.5) * q; sy_ = (j + 0.5) * q
            dx = (sx_ - Wf / 2) * R[0, 0] - (sy_ - Hf / 2) * R[1, 0] + f * R[2, 0]
            dy = (sx_ - Wf / 2) * R[0, 1] - (sy_ - Hf / 2) * R[1, 1] + f * R[2, 1]
            dz = (sx_ - Wf / 2) * R[0, 2] - (sy_ - Hf / 2) * R[1, 2] + f * R[2, 2]
            nn = math.sqrt(dx * dx + dy * dy + dz * dz); dx /= nn; dy /= nn; dz /= nn
            if dy > -1e-5 or oy <= 0: continue
            s = oy / -dy
            x = o[0] + dx * s; z = o[2] + dz * s
            wx[j, i] = x; wz[j, i] = z
            zd[j, i] = s * (dx * R[2, 0] + dy * R[2, 1] + dz * R[2, 2])
            hl = math.sqrt(dx * dx + dz * dz)
            fp = s / f; fa = fp / max(-dy, 1e-3)
            hh, gx, gz, lost = surface(W, x, z, t, fa, fp, dx / hl, dz / hl)
            nx, ny, nz = -gx, 1.0, -gz
            l = math.sqrt(nx * nx + ny * ny + nz * nz); nx /= l; ny /= l; nz /= l
            dn = dx * nx + dy * ny + dz * nz
            rx = dx - 2 * dn * nx; ry = dy - 2 * dn * ny; rz = dz - 2 * dn * nz
            ry = -ry                                     # the mirrored world is drawn as seen from the same camera
            cx = rx * R[0, 0] + ry * R[0, 1] + rz * R[0, 2]
            cy = rx * R[1, 0] + ry * R[1, 1] + rz * R[1, 2]
            cz = rx * R[2, 0] + ry * R[2, 1] + rz * R[2, 2]
            if cz < 1e-3: cz = 1e-3
            mx[j, i] = Wf / 2 + f * cx / cz
            my[j, i] = Hf / 2 - f * cy / cz
            c = min(max(-dn, 0.0), 1.0)
            F[j, i] = F0 + (1.0 - F0) * (1.0 - c) ** 5
            rough[j, i] = min(math.sqrt(lost) * 18.0, 1.0)
    return mx, my, F, rough, wx, wz, zd


def reflect(img, ref, t, cam, zb, W, y0=0.0, F0=0.02, body=(0.0, 0.0, 0.0), surf=None, smear=7.0):
    """img with the water drawn in: body colour plus the moving reflection of ref (mirrored world at half size).
    zb is the main frame's depth buffer (the water shows only where it is nearer than any solid glyph).
    surf(x, z) -> (reflectance factor, extra roughness, body factor) maps puddles, wet sand, flooded salt."""
    Hh, Ww = img.shape[:2]
    q = 2.0
    h, w = int(Hh / q), int(Ww / q)
    R = cam.basis(); o = np.asarray(cam.pos, np.float64)
    f = cam.focal * S.SCALE * Ww / S.W
    mx, my, F, rough, wx, wz, zd = _map(np.ascontiguousarray(W), R, o, f, t, q, h, w, float(Ww), float(Hh), y0, F0)
    bod = np.asarray(body, np.float32)[None, None] * np.ones((h, w, 1), np.float32)
    if surf is not None:
        kF, kr, kb = surf(wx, wz)
        F = F * kF; rough = np.clip(rough + kr, 0, 1); bod = bod * np.asarray(kb, np.float32)[..., None]
    rs = ref.shape[1] / Ww
    sharp = cv2.remap(ref, mx * rs - 0.5, my * rs - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    soft_ref = cv2.GaussianBlur(ref, (0, 0), sigmaX=max(S.px(0.8), 0.3), sigmaY=max(S.px(smear), 0.5))
    soft = cv2.remap(soft_ref, mx * rs - 0.5, my * rs - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    r = rough[..., None]
    water = bod * (1 - F[..., None]) + F[..., None] * (sharp * (1 - r) + soft * r)
    zq = cv2.resize(np.where(np.isfinite(zb), zb, 1e9).astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST)
    wet = (np.isfinite(zd) & (zd < zq * 0.995)).astype(np.float32)
    water = cv2.resize(water, (Ww, Hh), interpolation=cv2.INTER_LINEAR)
    wet = cv2.resize(wet, (Ww, Hh), interpolation=cv2.INTER_LINEAR)
    wet = cv2.GaussianBlur(wet, (0, 0), max(S.px(1.2), 0.5))[..., None]
    return img * (1 - wet) + water * wet, wet[..., 0]


def plane_depth(cam, zb, y0=0.0, scale=1.0):
    """the depth buffer with the water plane in it: view-axis depth of the nearer of the glyphs and the plane"""
    h, w = zb.shape
    q = S.W * scale / w
    ys, xs = np.mgrid[0:h, 0:w]
    D = cam.rays((xs.ravel() + 0.5) * q, (ys.ravel() + 0.5) * q, S.SCALE * scale)
    oy = cam.pos[1] - y0
    s = np.where(D[:, 1] < -1e-5, oy / np.maximum(-D[:, 1], 1e-9), np.inf) if oy > 0 else np.full(len(D), np.inf)
    zp = (s * (D @ cam.basis()[2])).reshape(h, w)
    return np.minimum(zb, zp).astype(np.float32)