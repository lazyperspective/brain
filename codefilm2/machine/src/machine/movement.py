"""movement.py -- the calibre: a hand-wound movement, every part of it cut from this program's text.

World units are millimetres, z is up, the dial side is underneath and we look at the bridges (the side a collector
sees through a sapphire caseback).  The going train runs from the barrel (upper left) through the centre, third and
fourth wheels to the escape wheel and the lever, which feed the balance (lower right) four times a second.

What every part is made of:
  plate           rhodium, perlage: overlapping whirls of micro code, hundreds of thousands of letters
  wheels          gold, faces in a spiral of code in relief, crossings, every tooth a capital letter of the source
  bridges         rhodium with Geneva stripes of micro code, polished anglage, engraved lines of this file in gilt
  balance         gold rim, timing screws that are the letter T, a blued hairspring that is a spiral of code
  jewels          ruby domes faceted with rings of letters, in gold chatons held by blued screws
  ratchet, crown  steel, a sunray of log-polar code that grows as it leaves the centre
The text on every surface starts at a different place in the corpus, so no two parts say the same thing.
"""
import math, functools
import numpy as np
from . import corpus, tracer as T

TICK = 0.25                                      # the escapement ticks four times a second
NPF, NPI = 80, 8


class Part:
    def __init__(self, kind, name, x, y, ztop, thick, bound, mat, **kw):
        self.kind, self.name = kind, name
        self.f = np.zeros(NPF); self.i = np.zeros(NPI, np.int64)
        self.f[T.CX], self.f[T.CY], self.f[T.ZT], self.f[T.THK], self.f[T.RB], self.f[T.MAT] = x, y, ztop, thick, bound, mat
        self.f[T.MSTEP] = kw.get("mstep", 0.2)
        self.f[T.BEV] = kw.get("bevel", 0.0)
        self.f[T.ROUGH] = kw.get("rough", 0.0)
        self.f[T.ANISO] = kw.get("aniso", 0.0)
        self.spin = kw.get("spin", None)          # angle(t) -> radians, or None for a part that never moves
        self.link = kw.get("link", None)          # the hairspring follows the balance

    def finish(self, lay, em, rel, r0=0.0, off=0.0):
        n = corpus.load().ids.shape[0]
        self.f[T.MLAY], self.f[T.MEM], self.f[T.MREL], self.f[T.MR0] = lay, em, rel, r0
        self.i[0] = int(off * n) % n
        return self


# ---------------------------------------------------------------------------------------------------------------------
# motion: everything is a pure function of t, locked to the tick
# ---------------------------------------------------------------------------------------------------------------------
def balance_angle(t, amp=0.58):
    """the balance swings through zero on every tick (2 Hz, so 4 ticks a second)"""
    return amp * math.sin(2 * math.pi * t / (2 * TICK))


def stepper(step, ratio=1.0):
    """a wheel of the going train: it jumps on every tick (the impulse takes 34 ms, then a hair of recoil) and rests"""
    def f(t):
        n = math.floor(t / TICK + 1e-9); x = (t - n * TICK) / 0.034
        e = x * x * (3 - 2 * x) if x < 1 else 1.0 - 0.05 * math.exp(-(x - 1) * 1.8) * math.sin((x - 1) * 3.2)
        return step * ratio * (n + e)
    return f


def lever_angle(t, amp=0.11):
    n = math.floor(t / TICK + 1e-9); x = min((t - n * TICK) / 0.03, 1.0); s = 1 if n % 2 == 0 else -1
    e = x * x * (3 - 2 * x)
    return amp * (-s + 2 * s * e)


# ---------------------------------------------------------------------------------------------------------------------
def wheel(name, x, y, ztop, thick, r, teeth, spokes, mat=T.GOLD, spin=None, off=0.0, face_em=0.075, hub=None,
          rim=None, spoke_w=None, arbor=0.16, tooth_off=0.0, lay=T.LAY_SPIRAL, rel=0.9, bevel=0.035, rough=0.0, aniso=0.0,
          phase=0.0):
    c = corpus.load()
    em = 2 * math.pi * r / (teeth * 0.6) if teeth else 0.3
    p = Part(T.WHEEL, name, x, y, ztop, thick, r + 0.85 * em + 0.02, mat, spin=spin, bevel=bevel, rough=rough,
             aniso=aniso, mstep=0.12 * em)
    f = p.f; P0 = T.P0
    f[P0], f[P0 + 1], f[P0 + 2] = r, em, teeth
    f[P0 + 3] = rim if rim is not None else r - max(0.55, 0.16 * r)
    f[P0 + 4] = hub if hub is not None else max(0.42, 0.16 * r)
    f[P0 + 5] = spokes
    f[P0 + 6] = spoke_w if spoke_w is not None else max(0.28, 0.11 * r)
    f[P0 + 7] = arbor; f[P0 + 8] = 1; f[P0 + 9] = phase
    p.i[6] = int(tooth_off * len(c.caps))
    p.finish(lay, face_em, rel, r0=0.25 if lay != T.LAY_SUNRAY else 40, off=off)
    if lay == T.LAY_SUNRAY: f[P0 + 10] = 0.3
    return p


def bridge(name, caps, holes, ztop, thick, smooth=0.6, eng=None, mat=T.RHODIUM, off=0.0, stripe=(math.radians(28), 0.8)):
    """a bridge: a smooth union of tapered capsules (x0, y0, x1, y1, r), minus holes (x, y, r); engraved with up to
    two whole lines of the program (eng = (line1, line2, x, y, angle, em))"""
    pts = np.array([[c[0], c[1]] for c in caps] + [[c[2], c[3]] for c in caps])
    cx, cy = pts.mean(0)
    bound = max(max(np.hypot(c[0] - cx, c[1] - cy), np.hypot(c[2] - cx, c[3] - cy)) + c[4] + smooth for c in caps)
    p = Part(T.BRIDGE, name, cx, cy, ztop, thick, bound, mat, bevel=0.07, rough=0.2, aniso=0.55, mstep=0.25)
    f = p.f; P0 = T.P0
    f[P0], f[P0 + 1] = len(caps), smooth
    for k, (x0, y0, x1, y1, r) in enumerate(caps):
        f[P0 + 2 + 5 * k: P0 + 7 + 5 * k] = [x0 - cx, y0 - cy, x1 - cx, y1 - cy, r]
    f[P0 + 27] = len(holes)
    for k, (hx, hy, hr) in enumerate(holes):
        f[P0 + 28 + 3 * k: P0 + 31 + 3 * k] = [hx - cx, hy - cy, hr]
    p.finish(T.LAY_STRIPES, 0.030, 0.35, r0=stripe[0], off=off)
    f[P0 + 60] = stripe[1]
    if eng is not None:
        l1, l2, ex, ey, ang, em = eng
        p.eng = (l1, l2)
        f[P0 + 49], f[P0 + 50], f[P0 + 51], f[P0 + 52] = ex - cx, ey - cy, ang, em
    return p


def jewel(name, x, y, zbase, a, glow=0.5):
    h = 0.42 * a
    p = Part(T.JEWEL, name, x, y, zbase + h, h, a + 0.01, T.RUBY)
    p.f[T.P0], p.f[T.P0 + 1] = a, h
    p.f[T.GLOWP] = glow
    p.finish(T.LAY_RINGS, 0.022 * a / 0.3, 0.0, r0=0.0, off=(x * 0.013 + y * 0.029) % 1)
    return p


def chaton(name, x, y, zbase, a, w=0.26):
    """a gold setting around a jewel: a ring of code"""
    p = wheel(name, x, y, zbase + 0.09, 0.2, a + w, 0, 0, mat=T.GOLD, arbor=a, lay=T.LAY_RINGS, face_em=0.022, rel=0.8,
              bevel=0.03, off=(x * 0.031 + y * 0.017) % 1)
    p.f[T.P0 + 3] = a
    return p


def screw(name, x, y, zbase, r, slot_ch, mat=T.BLUED, turn=0.0):
    p = Part(T.SCREW, name, x, y, zbase + 0.16 * r / 0.4, 0.16 * r / 0.4 + 0.05, r + 0.01, mat, bevel=0.06 * r / 0.4,
             rough=0.07, spin=(lambda t, a=turn: a))
    p.f[T.P0], p.f[T.P0 + 1], p.f[T.P0 + 2] = r, 0.12 * r, 1.25 * r
    p.i[7] = slot_ch
    return p


# ---------------------------------------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def calibre():
    c = corpus.load()
    parts = []
    add = parts.append
    # ---- geometry of the going train (centres chosen so each wheel's teeth reach the next arbor)
    BAR = (-3.9, 3.6); CEN = (0.6, 0.0); THI = (3.0, -4.1); FOU = (1.9, -7.9); ESC = (5.5, -7.4)
    BAL = (9.0, -3.5); LEV = (6.95, -5.75)
    step = 2 * math.pi / 20                                 # the escape wheel advances one tooth per tick
    esc = stepper(-step); fou = stepper(step, 0.32); thi = stepper(-step, 0.11); cen = stepper(step, 0.04)
    bar = stepper(-step, 0.012)
    B2 = (6.2, 6.8); MID = (0.4, 7.7)                       # the second barrel, and the wheel that couples the two
    DIF = [(-8.3, -3.5), (-10.7, -6.4), (-7.6, -7.5)]         # a power-reserve differential, out in the open

    plate = Part(T.PLATE, "plate", 0, 0, 0.0, 4.0, 15.05, T.PLATED, rough=0.26, aniso=0.6)
    plate.f[T.P0] = 15.0
    add(plate.finish(T.LAY_PERLAGE, 0.024, 0.55, r0=0.37, off=0.0))
    # the movement ring: one ring of code around the plate's edge, raised in gold
    ring = wheel("ring", 0, 0, 0.42, 0.42, 15.4, 0, 0, mat=T.GOLD, arbor=13.9, lay=T.LAY_RINGS, face_em=0.27, rel=1.0,
                 bevel=0.06, off=0.61)
    ring.f[T.P0 + 3] = 13.9; ring.f[T.MR0] = 14.0; add(ring)

    # ---- the going train
    add(wheel("barrel", *BAR, 1.95, 1.5, 4.7, 90, 0, spin=bar, off=0.05, tooth_off=0.0, face_em=0.09))
    add(wheel("second barrel", *B2, 1.95, 1.5, 4.0, 80, 0, spin=stepper(step, 0.012), off=0.11, tooth_off=0.05, face_em=0.09))
    add(wheel("centre", *CEN, 2.42, 0.22, 3.75, 80, 4, spin=cen, off=0.17, tooth_off=0.2, phase=0.3))
    add(wheel("third", *THI, 1.45, 0.22, 3.05, 72, 4, spin=thi, off=0.29, tooth_off=0.4, phase=0.1))
    add(wheel("fourth", *FOU, 2.42, 0.22, 2.75, 70, 5, spin=fou, off=0.41, tooth_off=0.6, phase=0.5))
    add(wheel("escape", *ESC, 1.75, 0.2, 1.55, 20, 4, mat=T.STEEL, spin=esc, off=0.53, tooth_off=0.8, face_em=0.05,
              lay=T.LAY_RINGS, rel=0.6, rough=0.08, spoke_w=0.2, hub=0.35))
    # the lever: a polished steel fork that flips on every tick
    lev = bridge("lever", [(0, 0, 1.55, 1.55, 0.2), (-0.9, -0.6, 0.9, 0.55, 0.16), (1.55, 1.55, 1.9, 1.62, 0.13)], [], 1.92, 0.14,
                 smooth=0.15, mat=T.STEEL)
    lev.f[T.CX], lev.f[T.CY] = LEV
    lev.f[T.P0 + 2: T.P0 + 2 + 15] = [0, 0, 1.55, 1.55, 0.2, -0.9, -0.6, 0.9, 0.55, 0.16, 1.55, 1.55, 1.9, 1.62, 0.13]
    lev.f[T.RB] = 2.6; lev.f[T.MLAY] = T.LAY_NONE; lev.f[T.ROUGH] = 0.06; lev.f[T.ANISO] = 0.0; lev.f[T.BEV] = 0.03
    lev.spin = lever_angle; add(lev)

    # ---- bridges (rhodium, Geneva stripes, engraved in gilt with lines of this program)
    eng_train = (c.line_with("def stepper"), c.line_with("def balance_angle"))
    eng_cock = (c.line_with("TICK = 0.25"), "")
    add(bridge("barrel bridge", [(-7.4, 6.6, -2.2, 2.0, 3.4), (-9.6, 1.0, -4.0, 8.2, 2.6), (-6.0, 9.6, 2.5, 8.8, 1.7),
                                 (B2[0], B2[1], 2.5, 8.8, 3.3), (B2[0], B2[1], 10.6, 4.2, 2.5)], [],
               3.05, 0.42, smooth=0.5, off=0.07,
               eng=(c.line_with("def balance_angle"), c.line_with("return amp * math.sin"), -10.4, 3.3, math.radians(62), 0.2)))
    # the going train is held by narrow skeleton arms, so the wheels' faces and teeth stay in view
    add(bridge("train bridge", [(-4.6, -6.2, CEN[0], CEN[1], 0.78), (CEN[0], CEN[1], THI[0], THI[1], 0.62),
                                (THI[0], THI[1], FOU[0], FOU[1], 0.62), (FOU[0], FOU[1], -2.8, -10.6, 0.72),
                                (-4.6, -6.2, -2.8, -10.6, 0.95)],
               [], 3.0, 0.42, smooth=0.35, off=0.23, eng=(eng_train[0], "", -4.38, -6.62, math.radians(-67.7), 0.145)))
    add(bridge("pallet bridge", [(ESC[0], ESC[1], LEV[0], LEV[1], 0.95), (ESC[0], ESC[1], 5.2, -11.6, 0.9)], [], 2.95, 0.38,
               smooth=0.6, off=0.31))
    add(bridge("balance cock", [(13.4, -7.6, BAL[0], BAL[1], 1.05), (BAL[0], BAL[1], BAL[0] + 0.01, BAL[1], 1.32),
                                (13.4, -7.6, 11.4, -10.2, 1.3)], [], 4.45, 0.42, smooth=0.4, off=0.45,
               eng=(eng_cock[0], eng_cock[1], 10.6, -6.35, math.radians(-34.5), 0.17)))

    # ---- the balance and its hairspring
    bal = Part(T.BALANCE, "balance", *BAL, 3.55, 0.34, 4.5, T.GOLD, spin=balance_angle, bevel=0.035, rough=0.1, mstep=0.08)
    f = bal.f; P0 = T.P0
    f[P0], f[P0 + 1], f[P0 + 2], f[P0 + 3], f[P0 + 4] = 3.45, 3.95, 3, 0.42, 0.55
    f[P0 + 5], f[P0 + 6], f[P0 + 7] = 14, 0.34, 0.16
    bal.i[7] = c.index["T"]
    bal.finish(T.LAY_RINGS, 0.06, 0.9, r0=0.55, off=0.66)
    add(bal)
    spr = Part(T.SPRING, "hairspring", *BAL, 3.86, 0.05, 2.65, T.BLUED, link="balance", rough=0.12, mstep=0.02)
    f = spr.f
    f[P0], f[P0 + 1], f[P0 + 2], f[P0 + 3], f[P0 + 4] = 0.62, 0.155, 12, 0.068, 0.10
    spr.finish(T.LAY_NONE, 0.068, 0.0, off=0.77)
    add(spr)

    # ---- the keyless works: ratchet and crown wheels, steel, sunray
    add(wheel("ratchet", *BAR, 3.33, 0.26, 3.1, 64, 0, mat=T.STEEL, spin=None, lay=T.LAY_SUNRAY, face_em=0.03, rel=0.5,
              rough=0.12, aniso=0.7, off=0.84, tooth_off=0.1, bevel=0.05))
    add(wheel("second ratchet", *B2, 3.33, 0.26, 3.4, 70, 0, mat=T.STEEL, lay=T.LAY_SUNRAY, face_em=0.03, rel=0.5,
              rough=0.12, aniso=0.7, off=0.47, tooth_off=0.3, bevel=0.05))
    add(wheel("crown", *MID, 3.3, 0.24, 1.7, 36, 0, mat=T.STEEL, lay=T.LAY_SUNRAY, face_em=0.03, rel=0.5, rough=0.12,
              aniso=0.7, off=0.9, tooth_off=0.5, bevel=0.04))

    # ---- the differential: three gold wheels in the open, on their own little bridge
    for k, ((x, y), r, n) in enumerate(zip(DIF, (1.9, 1.5, 1.3), (54, 44, 38))):
        add(wheel("differential %d" % k, x, y, 3.35 + 0.18 * k, 0.2, r, n, 5, spin=stepper((-1) ** k * step, 0.05 / r),
                  off=0.6 + 0.07 * k, tooth_off=0.7 + 0.05 * k, face_em=0.05, phase=k))
    add(bridge("differential bridge", [(DIF[0][0], DIF[0][1], DIF[1][0], DIF[1][1], 0.62), (DIF[1][0], DIF[1][1], DIF[2][0], DIF[2][1], 0.5),
                                       (DIF[1][0], DIF[1][1], -12.6, -6.9, 0.55)], [], 4.25, 0.3, smooth=0.3, off=0.37))
    # ---- jewels in gold chatons, and blued screws
    J = [("centre", CEN, 3.0, 0.34), ("third", THI, 3.0, 0.3), ("fourth", FOU, 3.0, 0.3), ("escape", ESC, 2.95, 0.26),
         ("lever", LEV, 2.95, 0.24), ("balance", BAL, 4.45, 0.52), ("diff a", DIF[0], 4.25, 0.24), ("diff b", DIF[1], 4.25, 0.24),
         ("diff c", DIF[2], 4.25, 0.22)]
    slot = c.index["-"]
    for nm, (x, y), zb, a in J:
        add(chaton("chaton " + nm, x, y, zb, a, w=0.26 if a < 0.5 else 0.34))
        add(jewel("jewel " + nm, x, y, zb + 0.06, a, glow=0.55 if a < 0.5 else 0.9))
        if nm in ("centre", "third", "fourth", "balance"):
            for k in range(3):                                   # chaton screws
                an = k * 2 * math.pi / 3 + 0.4
                rr = a + (0.42 if a < 0.5 else 0.55)
                add(screw("chaton screw", x + rr * math.cos(an), y + rr * math.sin(an), zb, 0.17, slot, turn=an * 2.3))
    for (x, y, zb, r) in ([(-8.6, 6.9, 3.05, 0.46), (-6.6, 0.8, 3.05, 0.46), (-2.6, 9.2, 3.05, 0.42), (-4.6, -6.2, 3.0, 0.46),
                          (-2.9, -10.4, 3.0, 0.46), (5.2, -11.2, 2.95, 0.4), (12.9, -8.6, 4.45, 0.5), (BAR[0], BAR[1], 3.33, 0.62),
                          (MID[0], MID[1], 3.3, 0.4), (B2[0], B2[1], 3.33, 0.66), (10.4, 4.4, 3.05, 0.44), (3.4, 9.6, 3.05, 0.42),
                          (-12.4, -6.9, 4.25, 0.36)]
                          + [(14.65 * math.cos(a), 14.65 * math.sin(a), 0.42, 0.4) for a in np.radians([20, 80, 140, 200, 250, 315])]):
        add(screw("screw", x, y, zb, r, slot, turn=x * 1.7 + y))
    # the engravings' text lives in one array the shader indexes
    eng = []
    for p in parts:
        if hasattr(p, "eng"):
            for k, s in enumerate(p.eng):
                p.i[2 + 2 * k] = len(eng); p.i[3 + 2 * k] = len(s); eng.extend(c.encode(s))
    for p in parts:                                              # the hairspring follows the balance
        if p.link: p.i[1] = [q.name for q in parts].index(p.link)
    return parts, np.array(eng + [0], np.int32)


def arrays(t, shutter):
    """the calibre at time t: part tables, angles at shutter open / close / mid"""
    parts, eng = calibre()
    n = len(parts)
    PT = np.array([p.kind for p in parts], np.int64)
    PF = np.stack([p.f for p in parts]); PI = np.stack([p.i for p in parts])
    ANG = np.zeros((n, 3))
    for k, p in enumerate(parts):
        if p.spin is not None:
            ANG[k] = [p.spin(t - shutter / 2), p.spin(t + shutter / 2), p.spin(t)]
    order = np.argsort(-PF[:, T.ZT], kind="stable").astype(np.int64)
    return PT, PF, PI, ANG, order, eng, occluders()


@functools.lru_cache(maxsize=1)
def occluders(reach=5.0):
    """for every part, the parts above it that could shadow it (they overlap it in plan, within reach)"""
    parts, _ = calibre()
    PF = np.stack([p.f for p in parts]); n = len(parts)
    zb = PF[:, T.ZT] - np.where(np.array([p.kind for p in parts]) == T.PLATE, 0.0, PF[:, T.THK])
    lists = []
    for i in range(n):
        d = np.hypot(PF[:, T.CX] - PF[i, T.CX], PF[:, T.CY] - PF[i, T.CY])
        ok = (PF[:, T.ZT] > zb[i] + 1e-4) & (d < PF[:, T.RB] + PF[i, T.RB] + reach) & (np.arange(n) != i)
        ok &= np.array([p.kind != T.PLATE for p in parts])
        lists.append(np.nonzero(ok)[0][np.argsort(-PF[ok, T.ZT])])
    m = max(len(l) for l in lists)
    OCC = -np.ones((n, max(m, 1)), np.int64)
    for i, l in enumerate(lists): OCC[i, :len(l)] = l
    return OCC
