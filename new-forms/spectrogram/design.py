"""Picture design in the time-frequency plane.

Coordinates: x = time (PPS px per second), y = pixel row on a log-frequency axis
(row 0 = top = F_HI, row H = bottom = F_LO).  Everything that makes sound is a
primitive here; the same primitives drive both target.png and the synthesiser.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator

SR = 48000
DUR = 3.0
H = 1350            # display rows
PPS = 450           # display px per second
F_LO = 392.0        # G4 at the bottom edge
NSEMI = 48          # 4 octaves tall -> top ~6.3 kHz
PX_SEMI = H / NSEMI  # 28 px per semitone
DT = 0.0005         # control-rate for trajectories

PENT = [s for s in range(0, NSEMI + 1) if s % 12 in (0, 2, 4, 7, 9)]  # G major pentatonic


def semi2y(s):
    return H - np.asarray(s, float) * PX_SEMI


def y2f(y):
    return F_LO * 2.0 ** ((H - np.asarray(y, float)) / PX_SEMI / 12.0)


def f2y(f):
    return H - 12.0 * np.log2(np.asarray(f, float) / F_LO) * PX_SEMI


from scipy.special import erf


def gstep(x):
    """0->1 over x in [0,1] with an (almost) Gaussian spectrum: no splatter in the picture"""
    x = np.clip(x, 0, 1)
    return 0.5 * (1 + erf((x - 0.5) * 4.4)) / 0.99908 - 0.00046


def smooth01(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


class Design:
    def __init__(self):
        self.partials = []   # dict(t, y, a)
        self.bursts = []     # dict(t, ytop, ybot, amp)
        self.bands = []      # dict(t, ytop, ybot, a)  noise-filled regions

    # ------------------------------------------------------------------ helpers
    def partial(self, t, y, a, fade=0.012):
        t = np.asarray(t, float); y = np.asarray(y, float); a = np.asarray(a, float) * np.ones_like(t)
        if len(t) < 2:
            return
        # soft ends so nothing clicks
        ramp = np.minimum(gstep((t - t[0]) / fade), gstep((t[-1] - t) / fade))
        self.partial_raw(t, y, a * ramp)

    def partial_raw(self, t, y, a):
        self.partials.append(dict(t=t, y=y, a=a))

    def tone(self, t0, t1, semi, amp, att=0.008, rel=0.03, decay=0.0):
        t = np.arange(t0, t1 + rel, DT)
        env = np.where(t < t1, gstep((t - t0) / att), gstep(1 - (t - t1) / rel))
        env = env * np.exp(-decay * (t - t0))
        self.partial_raw(t, np.full_like(t, semi2y(semi)), amp * env)


# ---------------------------------------------------------------------------
def build(seed=7):
    rng = np.random.default_rng(seed)
    D = Design()

    # ======================= 1. BIRD (0.05 - 0.95 s) ==========================
    tc, half = 0.60, 0.53
    y_body, R = 560.0, 165.0
    # leading-edge height profile of a gull wing vs distance from body (0..1)
    prof = PchipInterpolator([0, 0.08, 0.25, 0.42, 0.65, 0.85, 1.0],
                             [0, 0.20, 0.72, 1.00, 0.93, 0.72, 0.45])
    thick = lambda a: 6 + 92 * (1 - a) ** 1.4 * smooth01(a / 0.06 + 0.5)
    t = np.arange(tc - half, tc + half, DT)
    s = (t - tc) / half
    a = np.abs(s)
    tilt = 12 * s                               # slight bank: right wing higher
    lead = y_body - R * prof(a) - tilt
    lead = lead + 10 * np.exp(-(s / 0.05) ** 2)  # soften the V at the body
    trail = lead + thick(a)
    tipfade = smooth01((1 - a) / 0.10)
    # (a) bright leading-edge chirp: one continuous gliding partial (an arc)
    D.partial(t, lead, 0.09 * tipfade, fade=0.03)
    # (b) harmonic stack: the same glide at ratios 3/2 and 2 drawn BELOW the edge
    #     would land off-picture, so the "harmonics" are the wing's feathers:
    #     parallel chirps a pentatonic interval apart, ending at staggered points
    for k, (dsemi, reach, amp) in enumerate([(2, 0.92, 0.06), (4, 0.80, 0.05), (7, 0.62, 0.042)]):
        dy = dsemi * PX_SEMI
        m = a < reach
        fade = smooth01((reach - a) / 0.12)
        yy = np.minimum(lead + dy, trail - 2)
        D.partial(t[m], yy[m], (amp * fade * tipfade)[m], fade=0.03)
    # (c) soft feather fill between the edges (air under the wing)
    D.bands.append(dict(t=t, ytop=lead + 6, ybot=trail, a=0.03 * tipfade))
    # body + head: a small closed arc pair
    bt = np.arange(tc - 0.045, tc + 0.045, DT)
    u = (bt - tc) / 0.045
    cy = y_body + 40
    D.partial(bt, cy - 34 * np.sqrt(np.clip(1 - u * u, 0, 1)), 0.07, fade=0.01)
    D.partial(bt, cy + 30 * np.sqrt(np.clip(1 - u * u, 0, 1)), 0.06, fade=0.01)

    # ===================== 2. SKYLINE + SUN (1.05 - 2.95 s) ====================
    T0, STEP = 1.20, 0.1088
    st = lambda k: T0 + k * STEP
    # (start step, end step, roof semitone)
    blds = [(0.0, 1.5, 16), (1.5, 3.0, 26), (3.0, 4.5, 12), (5.0, 6.5, 19), (6.5, 7.5, 9),
            (8.5, 9.5, 12), (10.0, 12.0, 28), (12.0, 13.5, 16), (14.0, 16.0, 21)]
    rects = []
    for (k0, k1, roof) in blds:
        t0, t1 = st(k0), st(k1)
        yr = semi2y(roof)
        rects.append((t0, t1, yr))
        # vertical walls = broadband bursts from street level to the roof
        D.bursts.append(dict(t=t0, ytop=yr, ybot=H + 320, amp=1.0, dir="up"))
        D.bursts.append(dict(t=t1, ytop=yr, ybot=H + 320, amp=0.85, dir="down"))
        # roofline: a held pentatonic tone between the rounded corners
        D.tone(t0 + 0.012, t1 - 0.045, roof, 0.07, att=0.03, rel=0.04)
        # windows: short pentatonic tones on a grid inside the building
        rows = [p for p in PENT if 4 <= p <= roof - 3]
        ia, ib = t0 + 0.035, t1 - 0.035
        ncol = max(1, int(round((ib - ia) / 0.07)))
        for c in range(ncol):
            wt0 = ia + (c + 0.15) * (ib - ia) / ncol
            wt1 = ia + (c + 0.85) * (ib - ia) / ncol
            for r in rows:
                if rng.random() < 0.5:
                    amp = 0.10 * (0.65 + 0.35 * rng.random()) / np.sqrt(len(rows) / 5)
                    D.tone(wt0 - 0.012, wt1 - 0.02, r, amp, att=0.04, rel=0.05, decay=2.0)
    # buildings that share a wall: keep only the taller wall (two sweeps at once would beat)
    keep = {}
    for b in D.bursts:
        k = round(b["t"], 4)
        if k not in keep or b["ytop"] < keep[k]["ytop"]:
            keep[k] = b
    D.bursts = list(keep.values())
    # antenna on the tallest tower
    tt = st(11.0)
    D.bursts.append(dict(t=tt, ytop=semi2y(34), ybot=semi2y(28), amp=0.7))
    D.tone(tt - 0.012, tt + 0.03, 35 if 35 in PENT else 36, 0.05)

    def occluded(tq, yq):
        occ = np.zeros(np.shape(tq), bool)
        for (t0, t1, yr) in rects:
            occ |= (tq > t0 - 0.012) & (tq < t1 + 0.012) & (yq > yr - 12)
        return occ

    # sun: concentric tone circles, centre between the low buildings
    sc_t, sc_y = st(8.0), semi2y(25)
    rad_px = [200, 140, 82]
    for i, r in enumerate(rad_px):
        rt = r / PPS
        tt_ = np.arange(sc_t - rt, sc_t + rt, DT)
        u = (tt_ - sc_t) / rt
        h = r * np.sqrt(np.clip(1 - u * u, 0, 1))
        amp = 0.105 - 0.014 * i
        for sign in (-1, 1):
            yy = sc_y + sign * h
            vis = ~occluded(tt_, yy)
            # split into visible runs
            idx = np.flatnonzero(np.diff(np.r_[0, vis.astype(int), 0]))
            for j0, j1 in zip(idx[::2], idx[1::2]):
                if j1 - j0 > 8:
                    D.partial(tt_[j0:j1], yy[j0:j1], amp, fade=0.025)
    # sun core: a warm filled disc of noise (very soft)
    tt_ = np.arange(sc_t - 26 / PPS, sc_t + 26 / PPS, DT)
    u = (tt_ - sc_t) / (26 / PPS)
    hh = 26 * np.sqrt(np.clip(1 - u * u, 0, 1))
    D.partial(tt_, sc_y - hh, 0.08, fade=0.006); D.partial(tt_, sc_y + hh, 0.08, fade=0.006)
    D.tone(sc_t - 10 / PPS, sc_t + 10 / PPS, 25, 0.09, att=0.006, rel=0.012)
    # stars: tiny high glints (quiet) scattered over the sky
    for k in range(16):
        ts_ = rng.uniform(0.05, 2.9)
        sm = rng.choice([p for p in PENT if 36 <= p <= 46])
        yy_ = semi2y(sm)
        if 0.02 < ts_ < 1.2 and yy_ > 330:
            continue
        D.tone(ts_, ts_ + 0.014, sm, 0.03 * rng.uniform(0.5, 1), att=0.006, rel=0.02)
    # below-picture warmth: a soft pad under the visible range (98-196 Hz, off the bottom edge)
    for (t0, t1, notes) in [(0.0, 1.17, (-24, -17)), (1.15, 2.07, (-27, -20)), (2.05, 3.0, (-24, -17, -12))]:
        for nsm in notes:
            tt_ = np.arange(t0, t1, DT)
            env = smooth01((tt_ - t0) / 0.06) * smooth01((t1 - tt_) / 0.06)
            D.partial_raw(tt_, np.full_like(tt_, semi2y(nsm)), 0.08 * env)
    # rays
    for ang in np.radians(np.arange(12, 169, 13)):
        r0, r1 = 232, 292
        x0, x1 = r0 * np.cos(ang), r1 * np.cos(ang)
        y0, y1 = sc_y - r0 * np.sin(ang), sc_y - r1 * np.sin(ang)
        if abs(x1 - x0) < 14:   # near-vertical ray -> a band-limited burst
            if not occluded(np.array(sc_t + x0 / PPS), np.array(y0)):
                D.bursts.append(dict(t=sc_t + 0.5 * (x0 + x1) / PPS, ytop=min(y0, y1), ybot=max(y0, y1), amp=1.0))
            continue
        n = max(int(abs(x1 - x0) / PPS / DT), 3)
        tt_ = sc_t + np.linspace(x0, x1, n) / PPS
        yy = np.linspace(y0, y1, n)
        if x1 < x0:
            tt_, yy = tt_[::-1], yy[::-1]
        vis = ~occluded(tt_, yy)
        if vis.mean() > 0.6:
            D.partial(tt_[vis], yy[vis], 0.06, fade=0.006)
    D.rects = rects
    D.sun = (sc_t, sc_y, rad_px)
    return D
