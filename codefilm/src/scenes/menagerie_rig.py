"""scenes/menagerie_rig.py -- the five animals of THE MENAGERIE, as typeset silhouettes on a 2D skeleton.

Each animal is drawn once, in a rest pose, as a union of signed-distance parts (barrel, neck, thigh, cannon, hoof...),
and typeset with shapes.fill so it is solid and crisp-edged.  Every part hangs on a bone.  Each frame the bones are
posed by forward kinematics (a rotation about each joint, composed down the chain) and every glyph moves with the
bones it belongs to, blended softly where parts meet (linear blend skinning), so the text bends at a knee instead of
tearing, and never crawls from row to row.

Stage coordinates: x to the right, y DOWN, the waterline at y = 0, in world px.  Animals face +x.

  horse        a transverse gallop in Muybridge's order: near hind, far hind, near fore, far fore, then the gathered
               suspension with all four hooves off the ground; mane and tail stream back
  tiger        a leap through full extension, forelegs reaching, hind legs driving, bold stripes of heavy dark glyphs
  hummingbird  hovering at a trumpet flower, its wings a blurred figure-eight fan, the bill in the flower
  koi          two koi chasing each other round a circle, yin and yang, orange and white, fins and tails trailing
  stag         lifts its head from the water and turns it to us while its antlers branch like a syntax tree
"""
import functools
from dataclasses import dataclass, field
import numpy as np
from ..engine import fields as F

seg = F.sd_segment
ell = F.sd_ellipse


def smin_all(ds, k=30.0):
    d = ds[0]
    for e in ds[1:]: d = F.smin(d, e, k)
    return d


@dataclass
class Animal:
    name: str
    parts: dict                     # part name -> sdf(x, y)
    bone_of: dict                   # part name -> bone name
    bones: dict                     # bone name -> (parent or None, (jx, jy) rest joint)
    bbox: tuple
    smooth: dict = field(default_factory=dict)   # parts merged with a smooth union into the body (k)

    def sdf(self, x, y):
        ds = [f(x, y) for f in self.parts.values()]
        d = ds[0]
        for e in ds[1:]: d = np.minimum(d, e)
        return d


def fk(animal, angles, root=(0.0, 0.0, 0.0)):
    """forward kinematics: {bone: 2x3 affine} in stage coordinates.  angles: {bone: radians} about each rest joint
    (positive turns clockwise on screen, since y is down); root: (dx, dy, rotation) of the whole animal about the
    root bone's joint"""
    out, cum = {}, {}
    def get(b):
        if b in out: return out[b]
        parent, (jx, jy) = animal.bones[b]
        a = angles.get(b, 0.0)
        c, s = np.cos(a), np.sin(a)
        R = np.array([[c, -s, jx - c * jx + s * jy], [s, c, jy - s * jx - c * jy]])
        if parent is None:
            dx, dy, ra = root; c2, s2 = np.cos(ra), np.sin(ra)
            T = np.array([[c2, -s2, jx - c2 * jx + s2 * jy + dx], [s2, c2, jy - s2 * jx - c2 * jy + dy]])
            M = _compose(T, R); cum[b] = a + ra
        else:
            M = _compose(get(parent), R); cum[b] = cum[parent] + a
        out[b] = M
        return M
    for b in animal.bones: get(b)
    return out, cum


def _compose(A, Bm):
    """A o B for 2x3 affines"""
    return np.array([[A[0, 0] * Bm[0, 0] + A[0, 1] * Bm[1, 0], A[0, 0] * Bm[0, 1] + A[0, 1] * Bm[1, 1], A[0, 0] * Bm[0, 2] + A[0, 1] * Bm[1, 2] + A[0, 2]],
                     [A[1, 0] * Bm[0, 0] + A[1, 1] * Bm[1, 0], A[1, 0] * Bm[0, 1] + A[1, 1] * Bm[1, 1], A[1, 0] * Bm[0, 2] + A[1, 1] * Bm[1, 2] + A[1, 2]]])


def skin_weights(animal, x, y, tau=9.0):
    """per glyph, per bone weights: a soft-min over the parts' signed distances, so glyphs deep in a part move rigidly
    with its bone and glyphs where two parts overlap (a joint) blend between them"""
    names = list(animal.parts); bones = list(animal.bones)
    sd = np.stack([animal.parts[p](x, y) for p in names])                  # (parts, n)
    w = np.exp(-(sd - sd.min(0, keepdims=True)) / tau)
    wb = np.zeros((len(bones), len(x)))
    for i, p in enumerate(names): wb[bones.index(animal.bone_of[p])] += w[i]
    wb /= wb.sum(0, keepdims=True)
    part = np.array(names)[np.argmin(sd, axis=0)]
    return wb, part, sd.min(0)


def deform(animal, wb, x, y, angles, root=(0.0, 0.0, 0.0)):
    """posed positions and in-plane rotation of every glyph"""
    M, cum = fk(animal, angles, root)
    bones = list(animal.bones)
    X = np.zeros_like(x); Y = np.zeros_like(y); A = np.zeros_like(x)
    for i, b in enumerate(bones):
        m = M[b]; w = wb[i]
        X += w * (m[0, 0] * x + m[0, 1] * y + m[0, 2]); Y += w * (m[1, 0] * x + m[1, 1] * y + m[1, 2]); A += w * cum[b]
    return X, Y, A


# ================================================================================================================
# HORSE
# ================================================================================================================
def _leg_fore(dx, near):
    r = 1.0 if near else 0.92
    return {"u": lambda x, y: seg(x, y, 230 + dx, -575, 245 + dx, -330, 54 * r, 33 * r),
            "l": lambda x, y: seg(x, y, 245 + dx, -330, 246 + dx, -112, 25 * r, 21 * r),
            "p": lambda x, y: np.minimum(seg(x, y, 246 + dx, -112, 262 + dx, -28, 22 * r, 24 * r),
                                         F.sd_box(x, y, 266 + dx, -16, 30 * r, 17 * r, 6))}


def _leg_hind(dx, near):
    r = 1.0 if near else 0.92
    return {"u": lambda x, y: seg(x, y, -235 + dx, -640, -175 + dx, -420, 82 * r, 50 * r),
            "m": lambda x, y: seg(x, y, -175 + dx, -420, -275 + dx, -255, 42 * r, 27 * r),
            "l": lambda x, y: seg(x, y, -275 + dx, -255, -262 + dx, -110, 24 * r, 21 * r),
            "p": lambda x, y: np.minimum(seg(x, y, -262 + dx, -110, -248 + dx, -28, 22 * r, 24 * r),
                                         F.sd_box(x, y, -244 + dx, -16, 30 * r, 17 * r, 6))}


@functools.lru_cache(maxsize=1)
def horse():
    def torso(x, y):
        return smin_all([ell(x, y, 0, -655, 300, 140), ell(x, y, 235, -660, 150, 168), ell(x, y, -250, -690, 178, 160),
                         ell(x, y, 160, -770, 130, 70), ell(x, y, -60, -585, 220, 90)], 55)
    def neck(x, y):
        return seg(x, y, 300, -735, 450, -965, 118, 68)
    def head(x, y):
        d = F.smin(seg(x, y, 462, -990, 628, -862, 62, 35), ell(x, y, 498, -935, 72, 56), 25)
        d = np.minimum(d, seg(x, y, 452, -1035, 470, -1100, 15, 4))                  # ears
        return np.minimum(d, seg(x, y, 430, -1030, 438, -1088, 12, 3))
    def mane(x, y):
        # a band along the crest of the neck, its outer edge torn into locks
        t = np.clip(((x - 290) * 150 + (y + 790) * -230) / (150 ** 2 + 230 ** 2), 0, 1)
        cx, cy = 290 + 150 * t, -790 - 230 * t
        nx, ny = -230 / 274.0, -150 / 274.0                                          # outward, up and back
        off = (x - cx) * nx + (y - cy) * ny
        lock = 34 + 26 * np.abs(np.sin(t * 19.0)) * (1 - 0.4 * t)
        return np.maximum(np.maximum(off - lock - 40 * (1 - t), -off - 10), np.abs(t - 0.5) * 2 * 290 - 280)
    def tail(x, y):
        return F.sd_polyline(x, y, [(-410, -735), (-505, -720), (-590, -660), (-655, -575), (-700, -470), (-720, -390)],
                             [42, 46, 44, 38, 26, 10])
    parts = {"torso": torso, "neck": neck, "head": head, "mane": mane, "tail": tail}
    bone_of = {"torso": "root", "neck": "neck", "head": "head", "mane": "neck", "tail": "tail1"}
    bones = {"root": (None, (0, -655)), "neck": ("root", (320, -745)), "head": ("neck", (458, -978)),
             "tail1": ("root", (-410, -725)), "tail2": ("tail1", (-600, -650))}
    for leg, dx, near, hind in (("NF", 0, True, False), ("FF", -46, False, False), ("NH", 0, True, True), ("FH", 44, False, True)):
        P = _leg_hind(dx, near) if hind else _leg_fore(dx, near)
        if hind:
            bones[leg + "u"] = ("root", (-235 + dx, -640)); bones[leg + "m"] = (leg + "u", (-175 + dx, -420))
            bones[leg + "l"] = (leg + "m", (-275 + dx, -255)); bones[leg + "p"] = (leg + "l", (-262 + dx, -110))
        else:
            bones[leg + "u"] = ("root", (230 + dx, -575)); bones[leg + "l"] = (leg + "u", (245 + dx, -330))
            bones[leg + "p"] = (leg + "l", (246 + dx, -112))
        for k, f in P.items():
            parts[leg + k] = f; bone_of[leg + k] = leg + k
    # tail part 2 shares the polyline: split by x
    t1 = parts["tail"]
    parts["tail"] = lambda x, y: np.where(x > -590, t1(x, y), 1e4)
    parts["tailB"] = lambda x, y: np.where(x <= -590, t1(x, y), 1e4)
    bone_of["tailB"] = "tail2"
    return Animal("horse", parts, bone_of, bones, (-760, -1130, 720, 10))


def _ph(t, f, off):
    return (t * f + off) % 1.0


def gallop_air(t, t0=11.5):
    """1 in the gallop's suspension, when all four hooves are off the ground"""
    p = _ph(t - t0 + 0.30, 2.1, -0.42 - 0.30)
    return float(np.sin(np.pi * np.clip(p / 0.28, 0, 1)) * (p < 0.28))


def horse_pose(t, t0=11.5):
    """a transverse gallop (right lead) at 2.1 strides a second.  Footfalls in Muybridge's order: near hind, far hind,
    near fore, far fore; then the suspension, with all four legs gathered under the body."""
    f = 2.1; tt = t - t0 + 0.30
    A = {}
    def fore(leg, off):
        p = _ph(tt, f, off); s = 0.30
        if p < s:
            q = p / s; up = 0.48 - 1.02 * q; lo = 0.0; pa = -0.42 * np.sin(np.pi * q)
        else:
            q = (p - s) / (1 - s); up = -0.54 + 1.02 * F.ss(q, 0.05, 0.85)
            lo = 1.95 * np.sin(np.pi * np.clip(q * 1.1, 0, 1)) ** 1.3; pa = 0.85 * np.sin(np.pi * q)
        A[leg + "u"] = -up; A[leg + "l"] = lo; A[leg + "p"] = pa
    def hind(leg, off):
        p = _ph(tt, f, off); s = 0.30
        if p < s:
            q = p / s; up = 0.42 - 1.0 * q; mid = 0.08 - 0.25 * q; lo = -0.15 * np.sin(np.pi * q); pa = -0.35 * np.sin(np.pi * q)
        else:
            q = (p - s) / (1 - s); up = -0.58 + 1.0 * F.ss(q, 0.05, 0.9)
            mid = -0.17 - 0.5 * np.sin(np.pi * q); lo = -1.15 * np.sin(np.pi * q) ** 1.2; pa = 0.6 * np.sin(np.pi * q)
        A[leg + "u"] = -up; A[leg + "m"] = -mid; A[leg + "l"] = -lo; A[leg + "p"] = pa
    hind("NH", 0.00); hind("FH", -0.10); fore("NF", -0.32); fore("FF", -0.42)
    ph = 2 * np.pi * (tt * f)
    A["neck"] = 0.10 * np.sin(ph + 1.2) - 0.05
    A["head"] = -0.08 * np.sin(ph + 1.2) + 0.05
    A["tail1"] = -0.25 + 0.08 * np.sin(ph * 0.5 + 0.4); A["tail2"] = -0.15 + 0.12 * np.sin(ph * 0.5 + 1.3)
    root = (0.0, -38 * np.sin(ph - 0.6) - 20, 0.06 * np.sin(ph + 0.4))
    return A, root


# ================================================================================================================
# TIGER
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def tiger():
    def torso(x, y):
        return smin_all([ell(x, y, 0, 0, 360, 128), ell(x, y, 250, -10, 170, 140), ell(x, y, -270, 0, 160, 125)], 60)
    def head(x, y):
        d = smin_all([F.sd_circle(x, y, 475, -55, 92), ell(x, y, 560, -25, 70, 52), ell(x, y, 470, 0, 80, 60)], 30)
        d = np.minimum(d, seg(x, y, 430, -135, 445, -160, 26, 14))                     # ears
        return np.minimum(d, seg(x, y, 490, -140, 505, -165, 24, 12))
    def fore_u(x, y): return seg(x, y, 250, 30, 430, 105, 62, 42)
    def fore_l(x, y): return np.minimum(seg(x, y, 430, 105, 610, 135, 40, 32), ell(x, y, 640, 140, 50, 30))
    def fore2_u(x, y): return seg(x, y, 215, 50, 380, 150, 55, 38)
    def fore2_l(x, y): return np.minimum(seg(x, y, 380, 150, 545, 205, 36, 30), ell(x, y, 572, 212, 46, 27))
    def hind_u(x, y): return seg(x, y, -280, 20, -470, 95, 90, 52)
    def hind_l(x, y): return np.minimum(seg(x, y, -470, 95, -690, 120, 40, 30), ell(x, y, -720, 120, 50, 28))
    def hind2_u(x, y): return seg(x, y, -250, 45, -420, 150, 80, 46)
    def hind2_l(x, y): return np.minimum(seg(x, y, -420, 150, -620, 200, 36, 28), ell(x, y, -648, 203, 46, 26))
    def tail1(x, y): return seg(x, y, -430, -30, -640, -90, 34, 30)
    def tail2(x, y): return seg(x, y, -640, -90, -860, -170, 30, 22)
    parts = dict(torso=torso, head=head, fu=fore_u, fl=fore_l, f2u=fore2_u, f2l=fore2_l, hu=hind_u, hl=hind_l,
                 h2u=hind2_u, h2l=hind2_l, t1=tail1, t2=tail2)
    bone_of = dict(torso="root", head="head", fu="fu", fl="fl", f2u="f2u", f2l="f2l", hu="hu", hl="hl", h2u="h2u", h2l="h2l",
                   t1="t1", t2="t2")
    bones = {"root": (None, (0, 0)), "head": ("root", (380, -30)), "fu": ("root", (250, 30)), "fl": ("fu", (430, 105)),
             "f2u": ("root", (215, 50)), "f2l": ("f2u", (380, 150)), "hu": ("root", (-280, 20)), "hl": ("hu", (-470, 95)),
             "h2u": ("root", (-250, 45)), "h2l": ("h2u", (-420, 150)), "t1": ("root", (-430, -30)), "t2": ("t1", (-640, -90))}
    return Animal("tiger", parts, bone_of, bones, (-900, -260, 720, 260))


def tiger_pose(t, t0=12.5):
    """the leap: gathered on take-off, flung out to full extension at the top of the arc, forepaws reaching to land"""
    u = np.clip((t - t0 + 0.35) / 1.15, 0, 1)                         # 0 take-off .. 1 landing
    ext = np.sin(np.pi * np.clip((u - 0.05) / 0.75, 0, 1)) ** 0.8      # full extension in the middle of the flight
    reach = F.ss(u, 0.65, 1.0)
    A = {"fu": 0.55 * (1 - ext) - 0.10 + 0.35 * reach, "fl": -0.6 * (1 - ext) + 0.25 * reach,
         "f2u": 0.45 * (1 - ext) + 0.05 + 0.30 * reach, "f2l": -0.5 * (1 - ext) + 0.2 * reach,
         "hu": -0.75 * (1 - ext) + 0.05, "hl": 0.8 * (1 - ext) + 0.05,
         "h2u": -0.6 * (1 - ext) + 0.15, "h2l": 0.7 * (1 - ext),
         "head": 0.10 * (1 - ext) + 0.18 * reach, "t1": -0.15 + 0.25 * np.sin(2 * np.pi * (t - t0) * 0.9),
         "t2": -0.25 + 0.35 * np.sin(2 * np.pi * (t - t0) * 0.9 - 0.9)}
    # the arc of the leap, right to left across the stage
    x = -420 + 860 * u; y = -620 - 560 * np.sin(np.pi * u) * 0.9 + 120 * u
    rot = -0.30 * (1 - 2 * u) - 0.05
    return A, (x, y, rot)


# ================================================================================================================
# HUMMINGBIRD and its flower
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def hummingbird():
    def body(x, y):
        d = smin_all([F.sd_circle(x, y, -95, -640, 58), ell(x, y, -15, -585, 105, 64), ell(x, y, 60, -545, 70, 50)], 35)
        return d
    def bill(x, y): return seg(x, y, -150, -655, -400, -690, 9, 4)
    def tail(x, y):
        return F.sd_polygon(x, y, [(70, -585), (205, -470), (230, -420), (175, -440), (150, -395), (110, -455), (40, -540)])
    def stem(x, y):
        return np.minimum(F.sd_polyline(x, y, [(-560, 0), (-585, -200), (-560, -420), (-505, -560)], [16, 14, 12, 10]),
                          F.sd_polyline(x, y, [(-575, -260), (-680, -330), (-760, -310)], [10, 26, 4]))   # a leaf
    def flower(x, y):
        # a trumpet flower, its mouth open toward the bird
        p = [(-525, -560), (-470, -620), (-405, -650), (-365, -705), (-385, -720), (-420, -690), (-470, -700), (-505, -690),
             (-545, -640)]
        d = F.sd_polygon(x, y, p)
        d = np.minimum(d, F.sd_polygon(x, y, [(-505, -560), (-545, -520), (-590, -555), (-560, -600)]))   # sepals
        return d
    parts = dict(body=body, bill=bill, tail=tail, stem=stem, flower=flower)
    bone_of = dict(body="root", bill="head", tail="tail", stem="stem", flower="flower")
    bones = {"root": (None, (-20, -590)), "head": ("root", (-120, -640)), "tail": ("root", (60, -560)),
             "stem": (None, (-560, 0)), "flower": ("stem", (-505, -560))}
    return Animal("hummingbird", parts, bone_of, bones, (-780, -760, 260, 10))


def hummingbird_pose(t, t0=13.5):
    tt = t - t0
    A = {"head": 0.04 * np.sin(2 * np.pi * 1.3 * tt), "tail": 0.12 * np.sin(2 * np.pi * 1.6 * tt + 0.5) - 0.05,
         "stem": 0.03 * np.sin(2 * np.pi * 0.6 * tt), "flower": 0.05 * np.sin(2 * np.pi * 0.6 * tt - 0.6)}
    root = (6 * np.sin(2 * np.pi * 1.1 * tt), 10 * np.sin(2 * np.pi * 2.2 * tt), 0.03 * np.sin(2 * np.pi * 1.1 * tt + 1))
    return A, root


WING_SHOULDER = np.array([-30.0, -620.0])


def wing_fan(r, ph, t, side):
    """the hummingbird's wing as its own motion blur: each glyph sits at a fixed phase of the stroke, at a fixed distance
    along the wing, so together they fill the figure-eight the wingtip draws.  The stroke plane rocks slowly."""
    th = np.pi * 1.05 + 0.95 * np.sin(2 * np.pi * ph) * side + 0.12 * np.sin(2 * np.pi * 1.3 * t)
    lift = 0.22 * np.sin(4 * np.pi * ph)                                    # the figure eight
    rr = r * (1 + 0.18 * np.sin(4 * np.pi * ph + 0.6))
    x = WING_SHOULDER[0] + rr * np.cos(th + lift * 0.6) * np.where(side < 0, 0.55, 1.0)
    y = WING_SHOULDER[1] + rr * np.sin(th + lift * 0.6) * 0.9 - 40 * lift * r / 300
    return x, y


# ================================================================================================================
# KOI: a straight fish in its rest pose, bent onto a circle each frame
# ================================================================================================================
KOI_L = 700.0


@functools.lru_cache(maxsize=1)
def koi():
    """one koi, seen from above, head at x = 0, tail toward +x, y lateral"""
    L = KOI_L
    def body(x, y):
        s = np.clip(x / (0.80 * L), 0, 1)
        half = 0.105 * L * np.sin(np.pi * np.clip(s * 0.9 + 0.06, 0, 1)) ** 0.75 * (1 - 0.55 * s ** 2)
        return np.maximum(np.abs(y) - half, np.maximum(-x, x - 0.80 * L))
    def pecs(x, y):
        d = 1e4
        for sg in (-1, 1):
            d = np.minimum(d, F.sd_polygon(x, y, [(0.17 * L, sg * 0.06 * L), (0.24 * L, sg * 0.20 * L), (0.36 * L, sg * 0.25 * L),
                                                   (0.33 * L, sg * 0.10 * L)]))
        return d
    def tailfin(x, y):
        return F.sd_polygon(x, y, [(0.74 * L, 0), (0.92 * L, 0.20 * L), (1.04 * L, 0.24 * L), (0.97 * L, 0.06 * L),
                                   (0.95 * L, 0), (0.97 * L, -0.06 * L), (1.04 * L, -0.24 * L), (0.92 * L, -0.20 * L)])
    return Animal("koi", dict(body=body, pecs=pecs, tail=tailfin), dict(body="root", pecs="root", tail="root"),
                  {"root": (None, (0, 0))}, (-10, -0.27 * L, 1.06 * L, 0.27 * L))


KOI_R = 300.0
KOI_C = np.array([0.0, -680.0])


def koi_place(x, y, t, which, t0=14.5):
    """bend a rest-pose koi onto the circle: arc length along the body becomes angle; each fish chases the other's tail"""
    w = 1.25 + 0.25 * F.ss(t, t0, t0 + 0.5)                               # angular speed, rad/s
    a0 = -np.pi / 2 + which * np.pi + w * (t - t0)                        # head angle
    s = x / KOI_L
    wave = 0.13 * KOI_L * s ** 1.6 * np.sin(2 * np.pi * 1.6 * (t - t0) - 5.5 * s)       # the swimming wave
    flutter = (np.abs(y) > 0.12 * KOI_L) * 14 * np.sin(2 * np.pi * 2.0 * (t - t0) - 4 * s + np.sign(y))
    ang = a0 - x / KOI_R                                                   # trailing behind the head, counterclockwise
    rr = KOI_R + y * 0.92 + wave + flutter
    X = KOI_C[0] + rr * np.cos(ang); Y = KOI_C[1] + rr * np.sin(ang)
    roll = ang - np.pi / 2
    return X, Y, roll


# ================================================================================================================
# STAG
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def stag():
    def torso(x, y):
        return smin_all([ell(x, y, 0, -640, 300, 125), ell(x, y, 225, -655, 135, 150), ell(x, y, -235, -660, 150, 140),
                         ell(x, y, -30, -575, 210, 75)], 50)
    def neck(x, y): return seg(x, y, 250, -700, 345, -925, 100, 58)
    def head(x, y):
        d = F.smin(seg(x, y, 355, -955, 500, -880, 50, 26), ell(x, y, 382, -925, 62, 50), 22)
        d = np.minimum(d, seg(x, y, 340, -985, 285, -1040, 20, 6))                    # ears, laid back
        return np.minimum(d, seg(x, y, 360, -995, 330, -1055, 18, 5))
    def tail(x, y): return seg(x, y, -380, -700, -420, -640, 22, 12)
    parts = dict(torso=torso, neck=neck, head=head, tail=tail)
    bone_of = dict(torso="root", neck="neck", head="head", tail="root")
    bones = {"root": (None, (0, -640)), "neck": ("root", (265, -715)), "head": ("neck", (352, -935))}
    for leg, dx, near in (("NF", 0, True), ("FF", -42, False)):
        r = 1.0 if near else 0.9
        parts[leg + "u"] = (lambda dx, r: lambda x, y: seg(x, y, 215 + dx, -560, 232 + dx, -320, 40 * r, 24 * r))(dx, r)
        parts[leg + "l"] = (lambda dx, r: lambda x, y: np.minimum(seg(x, y, 232 + dx, -320, 236 + dx, -40, 16 * r, 13 * r),
                                                                  ell(x, y, 244 + dx, -18, 22 * r, 18 * r)))(dx, r)
        bones[leg + "u"] = ("root", (215 + dx, -560)); bones[leg + "l"] = (leg + "u", (232 + dx, -320))
        bone_of[leg + "u"] = leg + "u"; bone_of[leg + "l"] = leg + "l"
    for leg, dx, near in (("NH", 0, True), ("FH", 40, False)):
        r = 1.0 if near else 0.9
        parts[leg + "u"] = (lambda dx, r: lambda x, y: seg(x, y, -235 + dx, -620, -195 + dx, -430, 70 * r, 38 * r))(dx, r)
        parts[leg + "m"] = (lambda dx, r: lambda x, y: seg(x, y, -195 + dx, -430, -275 + dx, -260, 30 * r, 18 * r))(dx, r)
        parts[leg + "l"] = (lambda dx, r: lambda x, y: np.minimum(seg(x, y, -275 + dx, -260, -262 + dx, -40, 15 * r, 13 * r),
                                                                  ell(x, y, -254 + dx, -18, 22 * r, 18 * r)))(dx, r)
        bones[leg + "u"] = ("root", (-235 + dx, -620)); bones[leg + "m"] = (leg + "u", (-195 + dx, -430))
        bones[leg + "l"] = (leg + "m", (-275 + dx, -260))
        for k in "uml": bone_of[leg + k] = leg + k
    return Animal("stag", parts, bone_of, bones, (-460, -1080, 540, 10))


HEAD_UP = 16.05                                    # the head is up and turned by here; at rest from 16.3


def stag_pose(t, t0=15.5):
    """from drinking at the water to standing tall: the neck lifts, the head comes up and round toward us"""
    lift = float(F.sss((t - t0 - 0.02) / (HEAD_UP - t0 - 0.02)))
    breathe = np.sin(2 * np.pi * 0.45 * (t - 16.3))
    A = {"neck": 1.05 * (1 - lift) - 0.04 + 0.012 * breathe, "head": 0.75 * (1 - lift) + 0.02 - 0.01 * breathe,
         "NFu": 0.18 * (1 - lift), "NFl": -0.05 * (1 - lift), "FFu": 0.12 * (1 - lift)}
    root = (0.0, 4 * breathe, 0.0)
    return A, root


def stag_yaw(t):
    """how far the stag has turned its head toward us (radians)"""
    return 0.95 * float(F.sss((t - 15.7) / (HEAD_UP + 0.15 - 15.7)))


def antler_tree():
    """the antlers as a tree of 3D polylines in head space (x forward, y down, z toward the viewer), mirrored for the
    far antler: a main beam sweeping up and back with brow, bez and trez tines, ending in a crown.  Returns a list of
    (points (k,3), depth, parent index)."""
    out = []
    def beam(sz):
        P = np.array([[0, 0, 0], [-25, -110, 25], [-55, -230, 55], [-75, -340, 80], [-70, -450, 95], [-45, -540, 100]], float)
        P[:, 2] *= sz
        return P
    for sz in (1.0, -1.0):
        b = beam(sz); ib = len(out); out.append((b, 0, -1))
        def tine(i0, d, depth=1):
            p0 = b[i0]; pts = np.array([p0, p0 + d * 0.5 + np.array([0, -0.15 * np.linalg.norm(d), 0]), p0 + d])
            out.append((pts, depth, ib))
        tine(1, np.array([110, -60, 20 * sz]))                                  # brow tine, forward over the face
        tine(2, np.array([105, -85, 15 * sz]))                                   # bez
        tine(3, np.array([90, -110, 25 * sz]))                                   # trez
        top = b[-1]
        for d in ([60, -120, 20], [-10, -135, 40], [-75, -100, 30], [30, -150, -10]):   # the crown
            dd = np.array(d, float); dd[2] *= sz
            pts = np.array([b[-2], top, top + dd]); out.append((pts, 2, ib))
    return out
