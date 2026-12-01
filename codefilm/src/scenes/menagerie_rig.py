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
        return smin_all([ell(x, y, 0, 5, 350, 125), ell(x, y, 240, -5, 175, 145), ell(x, y, -270, 0, 165, 132),
                         ell(x, y, 360, -25, 115, 105)], 60)                                # neck into the shoulders
    def head(x, y):
        d = smin_all([F.sd_circle(x, y, 478, -52, 96), ell(x, y, 560, -18, 74, 56), ell(x, y, 468, 8, 86, 62)], 30)
        d = np.minimum(d, F.sd_circle(x, y, 430, -140, 30))                            # round ears
        return np.minimum(d, F.sd_circle(x, y, 500, -150, 28))
    def fore_u(x, y): return seg(x, y, 250, 30, 430, 100, 74, 50)
    def fore_l(x, y): return np.minimum(seg(x, y, 430, 100, 600, 128, 46, 38), ell(x, y, 640, 132, 60, 38))
    def fore2_u(x, y): return seg(x, y, 215, 50, 380, 145, 66, 44)
    def fore2_l(x, y): return np.minimum(seg(x, y, 380, 145, 535, 200, 42, 34), ell(x, y, 572, 208, 55, 34))
    def hind_u(x, y): return seg(x, y, -275, 20, -470, 95, 100, 58)
    def hind_l(x, y): return np.minimum(seg(x, y, -470, 95, -680, 118, 46, 36), ell(x, y, -718, 120, 60, 34))
    def hind2_u(x, y): return seg(x, y, -245, 45, -420, 150, 90, 52)
    def hind2_l(x, y): return np.minimum(seg(x, y, -420, 150, -610, 198, 42, 33), ell(x, y, -646, 203, 55, 32))
    def tail1(x, y): return seg(x, y, -430, -30, -640, -90, 36, 31)
    def tail2(x, y): return seg(x, y, -640, -90, -860, -175, 31, 22)
    parts = dict(torso=torso, head=head, fu=fore_u, fl=fore_l, f2u=fore2_u, f2l=fore2_l, hu=hind_u, hl=hind_l,
                 h2u=hind2_u, h2l=hind2_l, t1=tail1, t2=tail2)
    bone_of = dict(torso="root", head="head", fu="fu", fl="fl", f2u="f2u", f2l="f2l", hu="hu", hl="hl", h2u="h2u", h2l="h2l",
                   t1="t1", t2="t2")
    bones = {"root": (None, (0, 0)), "head": ("root", (380, -30)), "fu": ("root", (250, 30)), "fl": ("fu", (430, 100)),
             "f2u": ("root", (215, 50)), "f2l": ("f2u", (380, 145)), "hu": ("root", (-275, 20)), "hl": ("hu", (-470, 95)),
             "h2u": ("root", (-245, 45)), "h2l": ("h2u", (-420, 150)), "t1": ("root", (-430, -30)), "t2": ("t1", (-640, -90))}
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
    x = -260 + 520 * u; y = -560 - 380 * np.sin(np.pi * u) + 100 * u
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
    def bill(x, y): return seg(x, y, -150, -655, -385, -668, 9, 4)
    def tail(x, y):
        return F.sd_polygon(x, y, [(70, -585), (205, -470), (230, -420), (175, -440), (150, -395), (110, -455), (40, -540)])
    def stem(x, y):
        return np.minimum(F.sd_polyline(x, y, [(-575, 0), (-600, -200), (-585, -400), (-540, -520)], [16, 14, 12, 10]),
                          F.sd_polyline(x, y, [(-592, -250), (-690, -330), (-770, -300)], [10, 30, 4]))   # a leaf
    def flower(x, y):
        # a hibiscus turned three-quarters toward the bird: five broad petals with ruffled, curling edges
        dx, dy = (x - FLOWER_C[0]) / 0.68, y - FLOWER_C[1]
        th = np.arctan2(dy, dx); r = np.hypot(dx, dy)
        rr = FLOWER_R * (0.60 + 0.40 * np.abs(np.cos(2.5 * th + 0.3)) ** 0.55) + 9 * np.sin(13 * th) + 6 * np.sin(23 * th + 1)
        d = (r - rr) * 0.68
        return np.minimum(d, seg(x, y, -540, -520, FLOWER_C[0] - 20, FLOWER_C[1] + 40, 14, 22))   # calyx
    def stamen(x, y):
        return np.minimum(seg(x, y, FLOWER_C[0], FLOWER_C[1], -392, -672, 9, 6), F.sd_circle(x, y, -392, -672, 13))
    parts = dict(body=body, bill=bill, tail=tail, stem=stem, flower=flower, stamen=stamen)
    bone_of = dict(body="root", bill="head", tail="tail", stem="stem", flower="flower", stamen="flower")
    bones = {"root": (None, (-20, -590)), "head": ("root", (-120, -640)), "tail": ("root", (60, -560)),
             "stem": (None, (-575, 0)), "flower": ("stem", (-540, -520))}
    return Animal("hummingbird", parts, bone_of, bones, (-800, -820, 260, 10))


def hummingbird_pose(t, t0=13.5):
    tt = t - t0
    A = {"head": 0.04 * np.sin(2 * np.pi * 1.3 * tt), "tail": 0.12 * np.sin(2 * np.pi * 1.6 * tt + 0.5) - 0.05,
         "stem": 0.03 * np.sin(2 * np.pi * 0.6 * tt), "flower": 0.05 * np.sin(2 * np.pi * 0.6 * tt - 0.6)}
    root = (6 * np.sin(2 * np.pi * 1.1 * tt), 10 * np.sin(2 * np.pi * 2.2 * tt), 0.03 * np.sin(2 * np.pi * 1.1 * tt + 1))
    return A, root


WING_SHOULDER = np.array([-30.0, -620.0])
FLOWER_C, FLOWER_R = np.array([-505.0, -655.0]), 150.0


def wing_fan(r, ph, t, side):
    """the hummingbird's wing as its own motion blur: each glyph sits at a fixed phase of the stroke, at a fixed distance
    along the wing, so together they trace the figure-eight the wing sweeps above the body, forward and back"""
    th = -np.pi / 2 + 0.15 + 1.05 * np.sin(2 * np.pi * ph) + 0.08 * np.sin(2 * np.pi * 1.3 * t) + np.where(side < 0, 0.18, 0.0)
    lift = 0.20 * np.sin(4 * np.pi * ph)                                    # the figure eight
    rr = r * (1 + 0.12 * np.sin(4 * np.pi * ph + 0.6))
    x = WING_SHOULDER[0] + rr * np.cos(th + lift) * np.where(side < 0, 0.8, 1.0)
    y = WING_SHOULDER[1] + rr * np.sin(th + lift) * 0.75
    return x, y


# ================================================================================================================
# KOI: a straight fish in its rest pose, bent onto a circle each frame
# ================================================================================================================
KOI_L = 720.0


@functools.lru_cache(maxsize=1)
def koi():
    """one koi, seen from above, head at x = 0, tail toward +x, y lateral"""
    L = KOI_L
    def body(x, y):
        s = np.clip(x / (0.80 * L), 0, 1)
        half = 0.15 * L * np.sin(np.pi * np.clip(s * 0.88 + 0.08, 0, 1)) ** 0.6 * (1 - 0.62 * s ** 1.6)   # plump, blunt-headed
        return np.maximum(np.abs(y) - half, np.maximum(-x, x - 0.80 * L))
    def pecs(x, y):
        d = 1e4
        for sg in (-1, 1):
            d = np.minimum(d, F.sd_polygon(x, y, [(0.18 * L, sg * 0.11 * L), (0.22 * L, sg * 0.19 * L), (0.28 * L, sg * 0.21 * L),
                                                   (0.29 * L, sg * 0.13 * L)]))
        return d
    def tailfin(x, y):
        return F.sd_polygon(x, y, [(0.74 * L, 0), (0.86 * L, 0.13 * L), (0.95 * L, 0.18 * L), (0.93 * L, 0.05 * L),
                                   (0.90 * L, 0), (0.93 * L, -0.05 * L), (0.95 * L, -0.18 * L), (0.86 * L, -0.13 * L)])
    return Animal("koi", dict(body=body, pecs=pecs, tail=tailfin), dict(body="root", pecs="root", tail="root"),
                  {"root": (None, (0, 0))}, (-10, -0.35 * L, 1.08 * L, 0.35 * L))


KOI_R = 335.0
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
        return smin_all([ell(x, y, 210, -650, 150, 185), ell(x, y, 20, -660, 230, 112), ell(x, y, -225, -680, 140, 130),
                         ell(x, y, 150, -785, 100, 60), ell(x, y, 290, -725, 85, 95)], 45)      # deep chest, slim waist
    def neck(x, y):
        ruff = ell(x, y, 300, -790, 100, 115) + 9 * np.sin(np.arctan2(y + 790, x - 300) * 11)       # shaggy mane ruff
        return F.smin(seg(x, y, 255, -720, 350, -935, 100, 58), ruff, 35)
    def head(x, y):
        d = F.smin(seg(x, y, 352, -958, 492, -895, 44, 21), ell(x, y, 378, -930, 56, 44), 20)
        d = np.minimum(d, seg(x, y, 345, -985, 300, -1050, 18, 6))                    # ears
        return np.minimum(d, seg(x, y, 368, -995, 350, -1062, 16, 5))
    def tail(x, y): return seg(x, y, -380, -700, -420, -640, 22, 12)
    parts = dict(torso=torso, neck=neck, head=head, tail=tail)
    bone_of = dict(torso="root", neck="neck", head="head", tail="root")
    bones = {"root": (None, (0, -640)), "neck": ("root", (265, -715)), "head": ("neck", (352, -935))}
    for leg, dx, near in (("NF", 0, True), ("FF", -42, False)):
        r = 1.0 if near else 0.9
        parts[leg + "u"] = (lambda dx, r: lambda x, y: seg(x, y, 215 + dx, -580, 232 + dx, -320, 36 * r, 20 * r))(dx, r)
        parts[leg + "l"] = (lambda dx, r: lambda x, y: np.minimum(seg(x, y, 232 + dx, -320, 236 + dx, -40, 13 * r, 11 * r),
                                                                  ell(x, y, 242 + dx, -17, 18 * r, 16 * r)))(dx, r)
        bones[leg + "u"] = ("root", (215 + dx, -560)); bones[leg + "l"] = (leg + "u", (232 + dx, -320))
        bone_of[leg + "u"] = leg + "u"; bone_of[leg + "l"] = leg + "l"
    for leg, dx, near in (("NH", 0, True), ("FH", 40, False)):
        r = 1.0 if near else 0.9
        parts[leg + "u"] = (lambda dx, r: lambda x, y: seg(x, y, -230 + dx, -640, -190 + dx, -430, 64 * r, 32 * r))(dx, r)
        parts[leg + "m"] = (lambda dx, r: lambda x, y: seg(x, y, -190 + dx, -430, -272 + dx, -262, 26 * r, 15 * r))(dx, r)
        parts[leg + "l"] = (lambda dx, r: lambda x, y: np.minimum(seg(x, y, -272 + dx, -262, -260 + dx, -40, 12 * r, 11 * r),
                                                                  ell(x, y, -252 + dx, -17, 18 * r, 16 * r)))(dx, r)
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
    return 1.05 * float(F.sss((t - 15.7) / (HEAD_UP + 0.15 - 15.7)))


def antler_tree():
    """a red deer's antlers as 3D polylines in head space (x forward, y down, z out to the side), mirrored for the far
    antler: a thick beam curving up, back and out, brow and bez tines reaching forward over the face, a trez tine, and a
    cup-shaped crown of tines at the top.  Returns a list of (points (k,3), depth level, rows of text)."""
    out = []
    for sz in (1.0, -1.0):
        b = np.array([[0, 0, 30], [-40, -90, 95], [-85, -190, 165], [-105, -290, 225], [-95, -385, 265], [-65, -455, 285]], float)
        b[:, 2] *= sz
        out.append((b, 0, 5))
        def tine(p0, d, lev, rows, curl=0.22):
            d = np.asarray(d, float); d[2] *= sz
            mid = p0 + d * 0.5 + np.array([0, -curl * np.linalg.norm(d), 0])
            out.append((np.array([p0, mid, p0 + d]), lev, rows))
        tine(b[0] + (b[1] - b[0]) * 0.35, [175, -55, 30], 1, 3)                 # brow tine, out over the face
        tine(b[1] + (b[2] - b[1]) * 0.10, [155, -80, 25], 1, 3)                 # bez
        tine(b[2] + (b[3] - b[2]) * 0.45, [120, -125, 45], 1, 2)                # trez
        cup = b[-2] + (b[-1] - b[-2]) * 0.5
        for d in ([95, -150, 20], [30, -185, 75], [-50, -165, 110], [-115, -120, 70], [55, -170, -45], [-20, -140, 160]):
            tine(cup, d, 2, 2, curl=0.15)                                          # the crown, a cup of tines
    return out
