"""05 firework bouquet: a hand in a dark sleeve holds a bouquet of slow fireworks.

All geometry, light and glitter are procedural. Rendered as an HDR light buffer
with numba kernels, then glow + filmic tonemap.
"""
import math
import numpy as np
from scipy import ndimage as ndi
import kernels as K

W, H = 1080, 1350
T = 4.0
NDRAW = 60
TAU = 2 * math.pi

FIST = np.array([548.0, 985.0])      # where stems converge (inside the grip)
WAVE_SPEED = 1350.0                  # px per loop: the ignition wave radius per cycle

# ------------------------------------------------------------------ palette
PAL = {
    'ruby':     (1.00, 0.10, 0.16),
    'crimson':  (0.85, 0.04, 0.10),
    'rose':     (1.00, 0.30, 0.55),
    'magenta':  (0.95, 0.15, 0.70),
    'gold':     (1.00, 0.62, 0.18),
    'amber':    (1.00, 0.42, 0.06),
    'pale':     (1.00, 0.88, 0.62),
    'white':    (1.00, 0.95, 0.90),
    'sapph':    (0.10, 0.30, 1.00),
    'cyan':     (0.25, 0.80, 1.00),
    'ice':      (0.70, 0.85, 1.00),
    'violet':   (0.55, 0.20, 1.00),
    'amethyst': (0.75, 0.30, 1.00),
    'emerald':  (0.10, 0.95, 0.40),
    'lime':     (0.55, 1.00, 0.25),
}
GLITTER = np.array([PAL['white'], PAL['white'], PAL['pale'], PAL['gold'], PAL['cyan'],
                    PAL['rose'], PAL['violet'], PAL['ice']], dtype=np.float32)


def C(name):
    return np.array(PAL[name], dtype=np.float32)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ blooms
def fib_sphere(n, rng):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = math.pi * (1 + 5 ** 0.5) * i + rng.uniform(0, TAU)
    d = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)
    d += rng.normal(0, 0.06, d.shape)
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def rot_matrix(rx, ry, rz):
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


class Shell:
    """One shell of stars of a firework bloom."""

    def __init__(self, rng, n, speed, lobes=0, lobe_depth=0.0, lobe_phase=0.0, drag=2.0,
                 grav=0.15, trail=0.35, head=('white',), tail=('gold',), head2=None,
                 hsize=1.3, hint=1.0, tint=0.35, twidth=0.7, crackle=0.0, discrete=0.0,
                 flat=0.0, jitter=0.04, cone=None, cone_w=0.6):
        d = fib_sphere(n * (4 if cone is not None else 1), rng)
        if cone is not None:  # keep directions inside a cone: a one-sided spray
            cv = np.array(cone, float); cv /= np.linalg.norm(cv)
            keep = np.argsort(-(d @ cv))[:n]
            d = d[keep]
            d = d + cv * (1 - cone_w)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
        if flat > 0:  # squash toward the view plane so petals read as a flower face
            d[:, 2] *= (1 - flat)
            d /= np.linalg.norm(d, axis=1, keepdims=True)
        az = np.arctan2(d[:, 1], d[:, 0])
        sp = speed * (1 + rng.normal(0, jitter, n))
        if lobes:
            lobe = 0.5 + 0.5 * np.cos(lobes * (az - lobe_phase))
            sp *= (1 - lobe_depth) + lobe_depth * lobe ** 0.6
        self.d = d
        self.sp = sp
        self.drag = drag
        self.grav = grav * (1 + rng.normal(0, 0.15, n))
        self.trail = trail * (1 + rng.normal(0, 0.12, n))
        ci = rng.integers(0, len(head), n)
        self.hcol = np.array([PAL[head[i]] for i in ci], np.float32)
        self.hcol2 = None if head2 is None else np.array([PAL[head2[i % len(head2)]] for i in ci], np.float32)
        ti = rng.integers(0, len(tail), n)
        self.tcol = np.array([PAL[tail[i]] for i in ti], np.float32)
        self.hsize = hsize * (1 + rng.uniform(-0.25, 0.35, n))
        self.hint = hint * (1 + rng.uniform(-0.3, 0.3, n))
        self.tint = tint
        self.twidth = twidth
        self.crackle = crackle
        self.discrete = discrete
        self.seed = rng.integers(0, 2 ** 31)


class Bloom:
    def __init__(self, name, c, R, shells, rot=(0, 0, 0), phase_extra=0.0, sway=6.0, back=False,
                 light=('gold', 1.0), stem_bend=0.0, amin=0.28, open_frac=0.38, rng=None):
        self.name = name
        self.back = back
        self.c0 = np.array(c, float)
        self.R = R
        self.shells = shells
        self.M = rot_matrix(*rot)
        self.sway = sway
        self.light_col = C(light[0])
        self.light_int = light[1]
        self.stem_bend = stem_bend
        self.amin = amin
        self.open_frac = open_frac
        d = np.linalg.norm(self.c0 - FIST)
        # the ignition wave reaches the bloom at this loop phase
        self.trig = (d / WAVE_SPEED + phase_extra) % 1.0
        self.sway_ph = rng.uniform(0, TAU)

    def center(self, t):
        u = t / T
        return self.c0 + self.sway * np.array([math.sin(TAU * u + self.sway_ph),
                                               0.5 * math.sin(TAU * u * 2 + self.sway_ph * 1.7)])

    def openness(self, t):
        """Fast-ish opening after ignition, slow fold back. Periodic in T."""
        u = (t / T - self.trig) % 1.0
        f = self.open_frac
        if u < f:
            x = u / f
            o = 1 - (1 - x) ** 2.2
        else:
            x = (u - f) / (1 - f)
            o = 0.5 + 0.5 * math.cos(math.pi * x)
        return o, u

    def flash(self, t):
        o, u = self.openness(t)
        return math.exp(-u / 0.05) + math.exp(-(1 - u) / 0.01)


def make_blooms():
    rng = np.random.default_rng(5)
    B = []
    # Focal peony: layered lobed shells read as petals; ruby outer, rose middle, gold pistil.
    B.append(Bloom('peony', (468, 450), 252, [
        Shell(rng, 360, 1.00, lobes=7, lobe_depth=0.55, lobe_phase=0.2, drag=2.6, grav=0.10, trail=0.34,
              head=('ruby', 'crimson', 'ruby'), head2=('magenta', 'rose', 'ruby'), tail=('amber', 'ruby'),
              hsize=0.95, hint=2.4, tint=0.6, flat=0.8),
        Shell(rng, 220, 0.66, lobes=7, lobe_depth=0.5, lobe_phase=0.2 + 3.14159 / 7, drag=2.6, grav=0.08,
              trail=0.42, head=('rose', 'magenta'), head2=('pale', 'rose'), tail=('ruby',), hsize=0.9, hint=2.0,
              tint=0.5, flat=0.75),
        Shell(rng, 110, 0.38, lobes=5, lobe_depth=0.45, lobe_phase=1.1, drag=2.5, grav=0.05, trail=0.55,
              head=('gold', 'amber'), tail=('amber',), hsize=0.9, hint=1.6, tint=0.55, flat=0.6),
        Shell(rng, 40, 0.13, drag=2.0, grav=0.0, trail=0.8, head=('pale', 'gold'), tail=('gold',),
              hsize=0.9, hint=1.8, tint=0.6),
    ], phase_extra=0.0, rot=(0.35, -0.2, 0.0), sway=5, light=('ruby', 1.4), stem_bend=-30, rng=rng))
    # Chrysanthemum: long fine ray petals, sapphire heads, silver trails.
    B.append(Bloom('chrys', (812, 312), 165, [
        Shell(rng, 330, 1.0, drag=1.6, grav=0.12, trail=0.85, head=('cyan', 'ice', 'sapph'), flat=0.7,
              tail=('ice', 'sapph', 'cyan'), hsize=0.8, hint=1.6, tint=0.36, twidth=0.55, crackle=0.5,
              jitter=0.06),
        Shell(rng, 70, 0.35, drag=1.5, grav=0.05, trail=0.6, head=('white',), tail=('ice',), hsize=1.2,
              hint=2.0, tint=0.5),
    ], phase_extra=0.22, rot=(0.95, 0.35, 0.3), sway=7, light=('sapph', 1.2), stem_bend=40, back=True, rng=rng))
    # Willow: heavy drooping gold strands.
    B.append(Bloom('willow', (842, 612), 205, [
        Shell(rng, 140, 1.0, drag=4.5, grav=1.15, trail=1.2, head=('pale', 'gold'), tail=('gold', 'amber'),
              hsize=0.85, hint=1.5, tint=0.5, twidth=0.7, discrete=0.6, flat=0.2),
    ], phase_extra=-0.18, rot=(0.2, 0.0, 0.2), sway=8, light=('gold', 1.2), stem_bend=60, rng=rng))
    # Kamuro: falling-gold spray, crackling.
    B.append(Bloom('kamuro', (205, 625), 150, [
        Shell(rng, 230, 1.0, drag=2.8, grav=0.45, trail=0.55, head=('pale', 'white', 'gold'),
              tail=('gold', 'pale'), hsize=0.8, hint=1.5, tint=0.40, twidth=0.6, discrete=1.0, crackle=1.0,
              flat=0.3),
    ], phase_extra=0.38, rot=(0.0, 0.0, 0.0), sway=7, light=('pale', 0.9), stem_bend=-70, rng=rng))
    # Amethyst dahlia: fat violet stars, cyan tips.
    B.append(Bloom('dahlia', (252, 345), 150, [
        Shell(rng, 120, 1.0, drag=2.2, grav=0.04, trail=1.0, head=('amethyst', 'violet'),
              head2=('cyan', 'ice'), tail=('violet', 'magenta'), hsize=1.2, hint=2.2, tint=0.5,
              cone=(0.15, -1.0, 0.35), cone_w=0.85, jitter=0.08),
        Shell(rng, 30, 0.22, head=('white', 'ice'), tail=('violet',), hsize=1.1, hint=1.6, tint=0.5),
    ], phase_extra=-0.3, rot=(0.3, 0.4, 0.0), sway=6, light=('violet', 0.9), stem_bend=-40, back=True, rng=rng))
    # Emerald palm: few thick arms like fronds / leaves.
    B.append(Bloom('palm', (612, 168), 122, [
        Shell(rng, 16, 1.0, drag=2.0, grav=0.5, trail=0.95, head=('lime', 'emerald'), tail=('emerald', 'gold'),
              hsize=2.2, hint=2.2, tint=0.75, twidth=1.4, discrete=0.5, crackle=0.6, flat=0.5),
        Shell(rng, 40, 0.45, head=('emerald', 'cyan'), tail=('emerald',), hsize=1.2, hint=1.6, tint=0.5),
    ], phase_extra=0.12, rot=(0.5, 0.0, 0.0), sway=9, light=('emerald', 0.7), stem_bend=10, back=True, rng=rng))
    # Buds and small blooms
    B.append(Bloom('bud1', (382, 735), 62, [
        Shell(rng, 70, 1.0, lobes=5, lobe_depth=0.3, drag=2.5, grav=0.1, trail=0.4, head=('rose', 'magenta'),
              tail=('ruby',), hsize=1.3, hint=1.8, tint=0.5),
    ], sway=4, light=('rose', 0.5), stem_bend=-20, amin=0.2, phase_extra=0.45, rng=rng))
    B.append(Bloom('bud2', (668, 742), 52, [
        Shell(rng, 60, 1.0, drag=2.0, grav=0.1, trail=0.6, head=('cyan', 'ice'), tail=('sapph',), hsize=1.2,
              hint=1.8, tint=0.5),
    ], sway=4, light=('cyan', 0.4), stem_bend=20, amin=0.2, phase_extra=0.6, rng=rng))
    B.append(Bloom('bud3', (98, 455), 48, [
        Shell(rng, 50, 1.0, drag=2.2, grav=0.2, trail=0.5, head=('gold', 'pale'), tail=('amber',), hsize=1.2,
              hint=1.6, tint=0.5),
    ], sway=5, light=('gold', 0.3), stem_bend=-80, amin=0.15, back=True, rng=rng))
    B.append(Bloom('bud4', (985, 430), 46, [
        Shell(rng, 55, 1.0, drag=2.2, grav=0.2, trail=0.5, head=('magenta', 'violet'), tail=('rose',),
              hsize=1.2, hint=1.6, tint=0.5),
    ], sway=5, light=('magenta', 0.3), stem_bend=80, amin=0.15, phase_extra=0.5, back=True, rng=rng))
    B.append(Bloom('bud5', (520, 600), 40, [
        Shell(rng, 40, 1.0, drag=2.2, grav=0.1, trail=0.5, head=('pale', 'white'), tail=('gold',),
              hsize=1.1, hint=1.6, tint=0.5),
    ], sway=3, light=('gold', 0.2), stem_bend=0, amin=0.15, phase_extra=0.3, rng=rng))
    return B


def bezier(p0, p1, p2, n):
    s = np.linspace(0, 1, n)[:, None]
    return (1 - s) ** 2 * p0 + 2 * (1 - s) * s * p1 + s ** 2 * p2


# ------------------------------------------------------------------ hand & sleeve geometry
def capsule_field(X, Y, a, b, ra, rb, zb_a, zb_b, sz):
    a = np.asarray(a, float); b = np.asarray(b, float)
    ab = b - a
    L2 = ab @ ab
    t = np.clip(((X - a[0]) * ab[0] + (Y - a[1]) * ab[1]) / L2, 0, 1)
    cx = a[0] + t * ab[0]; cy = a[1] + t * ab[1]
    r = ra + t * (rb - ra)
    d2 = (X - cx) ** 2 + (Y - cy) ** 2
    sd = np.sqrt(d2) - r
    h = np.where(d2 < r * r, sz * np.sqrt(np.maximum(r * r - d2, 0)) + zb_a + t * (zb_b - zb_a), -1e4)
    return sd, h, t


def build_hand():
    """Right hand, back of hand toward the viewer, fingers wrapped round the
    stems pointing left, thumb on top. Arm runs down-right into the sleeve."""
    x0, y0, x1, y1 = 330, 800, W, H
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    prims = []  # (a, b, ra, rb, za, zb, sz, part)
    # back of hand: broad flattened slab from knuckle line to wrist
    kn = [(572, 918), (580, 962), (585, 1006), (584, 1048)]
    prims.append(((612, 960), (690, 1068), 72, 64, 20, 18, 0.55, 'skin'))
    # knuckle bumps
    for k in kn:
        prims.append(((k[0] + 2, k[1] - 2), (k[0] + 4, k[1] + 2), 17, 17, 50, 50, 0.8, 'skin'))
    # metacarpal ridges
    for i, k in enumerate(kn):
        prims.append(((k[0] + 10, k[1]), (680 - i * 4, 1040 + i * 12), 21 - i * 1.5, 18, 30, 20, 0.7, 'skin'))
    # fingers: proximal phalanx heading left, then middle phalanx curling away
    fr = [24.5, 25, 23, 19.5]
    for i, k in enumerate(kn):
        pip = (k[0] - 74 + i * 4, k[1] + 6 + i * 2)
        prims.append(((k[0] + 6, k[1]), pip, fr[i] + 2, fr[i], 44, 38, 1.0, 'skin'))
        dip = (pip[0] - 16, pip[1] + 14)
        prims.append((pip, dip, fr[i], fr[i] * 0.93, 38, 22, 1.0, 'skin'))
    # thumb: from base near wrist, up and over the index finger, tip pointing left/down
    prims.append(((668, 972), (616, 918), 34, 26, 34, 60, 0.9, 'skin'))
    prims.append(((616, 918), (552, 912), 25, 21.5, 60, 72, 1.0, 'skin'))
    prims.append(((552, 912), (508, 930), 21.5, 17.5, 72, 74, 1.0, 'skin'))
    # wrist
    prims.append(((672, 1040), (752, 1135), 66, 70, 14, 14, 0.8, 'skin'))
    # sleeve cuff (band round the wrist) and sleeve (to off-frame bottom right)
    prims.append(((738, 1118), (790, 1158), 92, 100, 36, 40, 0.7, 'cuff'))
    prims.append(((780, 1160), (1180, 1460), 112, 175, 30, 60, 0.75, 'sleeve'))

    n = len(prims)
    SD = np.full(X.shape, 1e4, np.float32)
    Hs = np.full(X.shape, -1e4, np.float32)
    part = np.zeros(X.shape, np.int8)  # 0 none 1 skin 2 cuff 3 sleeve
    sleeve_t = np.zeros(X.shape, np.float32)
    kexp = 3.0
    acc = np.zeros(X.shape, np.float64)
    hmax = np.full(X.shape, -1e4, np.float32)
    fields = []
    for (a, b, ra, rb, za, zb, sz, p) in prims:
        sd, h, t = capsule_field(X, Y, a, b, ra, rb, za, zb, sz)
        fields.append((sd, h, t, p))
        hmax = np.maximum(hmax, h)
    for (sd, h, t, p) in fields:
        SD = np.minimum(SD, sd)
        acc += np.where(h > -1e3, np.exp((h - hmax) / kexp), 0)
    Hs = hmax + kexp * np.log(np.maximum(acc, 1e-12))
    # part = primitive owning the top surface
    for (sd, h, t, p) in fields:
        own = (h >= hmax - 1e-3) & (h > -1e3)
        code = {'skin': 1, 'cuff': 2, 'sleeve': 3}[p]
        part[own] = code
        if p == 'sleeve':
            sleeve_t[own] = t[own]
    inside = SD < 0
    Hs = np.where(inside, Hs, 0).astype(np.float32)
    alpha = np.clip(0.5 - SD, 0, 1).astype(np.float32)

    # fabric folds on sleeve and cuff: height bumps across the arm axis
    ax = np.array([400.0, 300.0]); ax /= np.linalg.norm(ax)
    s_along = (X - 780) * ax[0] + (Y - 1160) * ax[1]
    s_perp = -(X - 780) * ax[1] + (Y - 1160) * ax[0]
    rng = np.random.default_rng(11)
    folds = np.zeros_like(X)
    for k in range(9):
        c = rng.uniform(-40, 500); wdt = rng.uniform(10, 26); amp = rng.uniform(6, 16)
        bend = rng.uniform(-0.004, 0.004); tilt = rng.uniform(-0.35, 0.35)
        cen = c + tilt * s_perp + bend * s_perp ** 2
        folds += amp * np.exp(-((s_along - cen) / wdt) ** 2)
    # long drape folds along the arm
    for k in range(5):
        c = rng.uniform(-120, 120); wdt = rng.uniform(12, 30); amp = rng.uniform(5, 12)
        folds += amp * np.exp(-((s_perp - c - 0.08 * s_along) / wdt) ** 2) * smoothstep(-50, 120, s_along)
    sleevem = (part == 3)
    skinm = (part == 1)
    # skin detail: joint creases across the fingers, knuckle wrinkles, a thumbnail
    det = np.zeros_like(X)
    nail = np.zeros_like(X)
    for i, k in enumerate(kn):
        pip = np.array([k[0] - 74 + i * 4, k[1] + 6 + i * 2], float)
        for off, depth in [(0, 3.5), (8, 2.0), (-7, 1.6)]:
            q = pip + np.array([off, 0.0])
            det -= depth * np.exp(-((X - q[0]) / 1.6) ** 2) * np.exp(-((Y - q[1]) / 16) ** 2)
        # knuckle wrinkles
        for w_ in range(3):
            q = np.array([k[0] + 4 + w_ * 5, k[1] - 2])
            det -= 1.2 * np.exp(-((X - q[0] + 0.3 * (Y - q[1])) / 1.3) ** 2) * np.exp(-((Y - q[1]) / 10) ** 2)
    # thumbnail on the distal segment (tip at 508, 930), lying along the segment
    tdir = np.array([508 - 552, 930 - 912.0]); tdir /= np.linalg.norm(tdir)
    cx_, cy_ = 523, 922
    ua = (X - cx_) * tdir[0] + (Y - cy_) * tdir[1]
    va = -(X - cx_) * tdir[1] + (Y - cy_) * tdir[0]
    e = (ua / 15) ** 2 + ((va + 3) / 10.5) ** 2
    nail = np.clip(1 - e, 0, 1)
    det += 2.5 * nail ** 0.5 - 1.5 * np.exp(-((np.sqrt(e) - 1.0) / 0.08) ** 2) * (e < 1.6)
    # fine skin texture
    det += ndi.gaussian_filter(rng.normal(0, 1, X.shape), 1.2).astype(np.float32) * 0.8
    Hs = Hs + np.where(skinm, det, 0)
    Hs = Hs + np.where(sleevem, folds, 0)
    # cuff: ribbed band
    cuffm = (part == 2)
    cs = s_perp + 0.15 * s_along
    Hs = Hs + np.where(cuffm, 1.3 * np.sin(cs / 2.0) - 6 * np.exp(-((s_along + 18) / 10) ** 2), 0)

    Hb = ndi.gaussian_filter(Hs, 1.2)
    gy, gx = np.gradient(Hb)
    nrm = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    # ambient occlusion from height cavity
    blur = ndi.gaussian_filter(Hs, 10)
    ao = np.clip(1 - 0.035 * np.maximum(blur - Hs, 0), 0.25, 1)
    blur2 = ndi.gaussian_filter(Hs, 3)
    ao *= np.clip(1 - 0.08 * np.maximum(blur2 - Hs, 0), 0.35, 1)
    return dict(box=(x0, y0, x1, y1), X=X, Y=Y, alpha=alpha, H=Hs, n=nrm.astype(np.float32), nail=nail * skinm,
                part=part, ao=ao.astype(np.float32), sleeve_t=sleeve_t, s_along=s_along, s_perp=s_perp)
