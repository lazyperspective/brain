"""scenes/menagerie_worlds.py -- the living worlds of THE MENAGERIE, made of code.

Every animal has its own place, built from the glyphs of the sea the whale broke through:

  horse        night surf: breaking crests of code curling toward us, wind streaks racing past, spray kicked up in
               arcs at every footfall
  tiger        a jungle: big leaves and ferns near and far, hanging vines; the leaves it brushes burst outward
  hummingbird  a garden in bloom: hibiscus at every depth, leaves, soft blooms right against the lens, pollen drifting,
               petals falling
  koi          a pond seen from above: a sheet of the water's text that the two fish twist into a vortex, lily pads and
               lotus, ripple rings spreading from every stroke, moonlight glinting
  stag         a misty clearing: birch trunks of code at every depth, moonbeams, fireflies, ground mist rolling

Each element is typeset once (shapes.fill, or text laid along a line) and moved as a whole, so nothing crawls.
Coordinates are the stage's: X right, Y down from the waterline, D toward the camera, in world px.
"""
import functools
import numpy as np
from .. import boundaries as B
from ..engine import fields as F, shapes, style as S

SHOTS = ("horse", "tiger", "hummingbird", "koi", "stag")


def k_(n):
    return 1200 + n


class Lay:
    """a layout: per glyph stage coordinates, a base colour, scale, roll, and free per-element data"""
    def __init__(self):
        self.ids, self.X, self.Y, self.D, self.col, self.sc, self.roll, self.el, self.kind = [], [], [], [], [], [], [], [], []

    def add(self, ids, X, Y, D, col, sc, roll=0.0, el=0, kind=0):
        n = len(ids)
        if n == 0: return
        b = lambda v: np.broadcast_to(np.asarray(v, float), (n,) + np.shape(v)[1:] if np.ndim(v) > 1 else (n,))
        self.ids.append(np.asarray(ids)); self.X.append(b(X)); self.Y.append(b(Y)); self.D.append(b(D))
        self.col.append(np.broadcast_to(np.asarray(col, float), (n, 3))); self.sc.append(b(sc)); self.roll.append(b(roll))
        self.el.append(np.full(n, el)); self.kind.append(np.full(n, kind))

    def done(self):
        for k in ("ids", "X", "Y", "D", "col", "sc", "roll", "el", "kind"):
            v = getattr(self, k); setattr(self, k, np.concatenate(v) if v else np.zeros(0))
        self.ids = self.ids.astype(int); self.el = self.el.astype(int); self.kind = self.kind.astype(int)
        return self


class Pool:
    """hands out ids in reading order, chunk by chunk"""
    def __init__(self, ids):
        self.ids = np.asarray(ids); self.k = 0

    def peek(self):
        return self.ids[self.k:]

    def take(self, n):
        out = self.ids[self.k:self.k + n]; self.k += len(out); return out


def place_fill(lay, pool, sdf, bbox, scale, cx, cy, d, col, el, kind=0, gap=0.3, aspect=1.0, rot=0.0):
    """typeset a shape (sdf in local coordinates) and put it at (cx, cy, d), turned by rot"""
    m = B.mat()
    if len(pool.peek()) < 2: return 0
    sl = shapes.fill(m, pool.peek(), sdf, bbox, scale=scale, gap=gap, aspect=aspect)
    pool.take(len(sl.ids))
    c, s = np.cos(rot), np.sin(rot)
    lay.add(sl.ids, cx + c * sl.x - s * sl.y, cy + s * sl.x + c * sl.y, d, col, scale, rot, el, kind)
    return len(sl.ids)


def place_line(lay, pool, pts, n_rows, scale, d, col, el, kind=0, row_gap=12.0):
    """lay text along a polyline (in X, Y), several rows thick"""
    pts = np.asarray(pts, float); seglen = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.r_[0, np.cumsum(seglen)]
    for r in range(n_rows):
        step = S.CW * scale * 1.05; ns = int(cum[-1] / step)
        ids = pool.take(ns)
        if len(ids) == 0: return
        s_ = (np.arange(len(ids)) + 0.5) * step
        i = np.clip(np.searchsorted(cum, s_, side="right") - 1, 0, len(seglen) - 1); fr = (s_ - cum[i]) / np.maximum(seglen[i], 1e-6)
        P = pts[i] + (pts[i + 1] - pts[i]) * fr[:, None]; dd = (pts[i + 1] - pts[i]) / np.maximum(seglen[i], 1e-6)[:, None]
        nrm = np.stack([-dd[:, 1], dd[:, 0]], -1); off = (r - (n_rows - 1) / 2) * row_gap
        P = P + nrm * off
        lay.add(ids, P[:, 0], P[:, 1], d, col, scale, np.arctan2(dd[:, 1], dd[:, 0]), el, kind)


# ---- shapes ---------------------------------------------------------------------------------------------------------
def leaf_sdf(L, W):
    def f(x, y):
        u = np.clip(x / L, 0, 1); half = W * np.sin(np.pi * u) ** 0.75 * (1 - 0.25 * u)
        return np.maximum(np.abs(y) - half, np.maximum(-x, x - L))
    return f


def bloom_sdf(R, lobes=5, squash=0.72, ruffle=1.0):
    def f(x, y):
        dx, dy = x / squash, y; th = np.arctan2(dy, dx); r = np.hypot(dx, dy)
        rr = R * (0.58 + 0.42 * np.abs(np.cos(lobes / 2 * th + 0.3)) ** 0.55) + ruffle * (0.06 * R * np.sin(13 * th) + 0.04 * R * np.sin(23 * th + 1))
        return (r - rr) * squash
    return f


def pad_sdf(R):
    def f(x, y):
        d = np.hypot(x, y) - R
        th = np.arctan2(y, x); notch = (np.abs(((th - 0.6) + np.pi) % (2 * np.pi) - np.pi) < 0.22)
        return np.where(notch, np.maximum(d, 6.0), d)
    return f


def lotus_sdf(R):
    def f(x, y):
        th = np.arctan2(y, x); r = np.hypot(x, y)
        return r - R * (0.45 + 0.55 * np.abs(np.cos(4 * th)) ** 1.6)
    return f


def add_moon(lay, pool, x, y, d, R, scale, el=900):
    """a full moon of code far behind everything, its seas a little darker"""
    place_fill(lay, pool, lambda X, Y: np.hypot(X, Y) - R, (-R, -R, R, R), scale, x, y, d, (1.0, 0.94, 0.80), el=el, kind=9)


def add_clouds(lay, pool, n, g, el0=910):
    for k in range(n):
        x0 = g.uniform(-2200, 600); y0 = g.uniform(-1900, -1100); d0 = g.uniform(-1500, -1000)
        for r in range(2):
            place_line(lay, pool, [(x0, y0 + 26 * r), (x0 + g.uniform(1300, 2200), y0 + 26 * r + g.uniform(-60, 60))], 1, 2.0,
                       d0, (0.45, 0.55, 0.80), el=el0 + k, kind=8)


# ================================================================================================================
# the layouts, built once
# ================================================================================================================
@functools.lru_cache(maxsize=8)
def layout(name, extra_key):
    """typeset world `name` from the spare sea glyphs (extra_key is the ids as bytes, so the cache is per material)"""
    extra = np.frombuffer(extra_key, dtype=np.int64)
    m = B.mat(); pool = Pool(extra); lay = Lay(); g = np.random.default_rng({"horse": 31, "tiger": 32, "hummingbird": 33,
                                                                              "koi": 34, "stag": 35}[name])
    if name == "horse":
        # breaking crests: rows of code following the curl of a wave, in front of the horse and behind it
        curl = np.array([(0, 0), (20, -95), (70, -175), (140, -195)], float)
        for ci, (d, y0, sc_) in enumerate(((520, 10, 1.45), (180, 0, 1.3), (-380, -5, 1.25), (-900, -5, 1.4))):
            for r, (dd, dy) in enumerate(curl):
                place_line(lay, pool, [(-1600, y0 + dy), (1600, y0 + dy)], 1, sc_, d + dd, (0.55, 0.78, 1.0), el=ci, kind=r)
        # wind streaks racing past
        for k in range(36):
            ids = pool.take(22)
            x0 = g.uniform(-2000, 2000); y0 = g.uniform(-1150, -150); d0 = g.uniform(-700, 700)
            lay.add(ids, x0 + np.arange(len(ids)) * 9.0, y0, d0, (0.75, 0.85, 1.0), 0.8, 0.0, el=100 + k, kind=0)
        # hoof spray: bursts at the footfalls (positions are filled in per frame)
        ids = pool.take(1300)
        lay.add(ids, 0.0, 0.0, 0.0, (0.75, 0.9, 1.0), 0.9, 0.0, el=200, kind=0)
        add_moon(lay, pool, -430, -1500, -1500, 420, 2.2)
        add_clouds(lay, pool, 3, g)
    elif name == "tiger":
        # big leaves near and far; ferns rising from the ground; vines hanging from above
        leaves = [(-560, -1000, 520, 380, 2.2, 1.0), (520, -1080, 560, 360, 0.9, 1.0), (-620, -260, 650, 420, -0.4, 1.1),
                  (600, -320, 680, 440, 3.4, 1.1), (-300, -1250, -600, 300, 1.7, 0.85), (350, -1300, -650, 320, 1.2, 0.85),
                  (-850, -700, -900, 380, 0.3, 0.8), (850, -650, -900, 380, 2.9, 0.8), (0, -1450, -1100, 340, 1.57, 0.8),
                  (-150, -200, -800, 300, -0.9, 0.85), (200, -150, -850, 300, 4.0, 0.85), (-950, -1200, 300, 360, 0.6, 1.0)]
        for i, (x, y, d, L, ang, sc) in enumerate(leaves):
            place_fill(lay, pool, leaf_sdf(L, L * 0.28), (0, -L * 0.3, L, L * 0.3), sc * 1.3, x, y, d, (0.10, 0.55, 0.30), el=i, rot=ang)
        for i, (x, d, h, lean) in enumerate(((-700, 450, 560, 0.5), (720, 500, 600, -0.5), (-420, -500, 520, 0.35),
                                            (460, -600, 540, -0.3), (-980, -300, 640, 0.6), (980, -250, 600, -0.6),
                                            (-200, 700, 420, 0.4), (260, 750, 440, -0.45))):
            t_ = np.linspace(0, 1, 12)
            rach = np.stack([x + lean * h * t_ ** 1.5, -h * np.sin(t_ * np.pi * 0.5)], -1)
            place_line(lay, pool, rach, 1, 1.0, d, (0.18, 0.65, 0.35), el=50 + i)
            for j in range(1, 11):
                p = rach[j]; dir_ = rach[j] - rach[j - 1]; dir_ /= np.linalg.norm(dir_); nrm = np.array([-dir_[1], dir_[0]])
                for sg in (-1, 1):
                    q = [p, p + sg * nrm * (70 - 4 * j) + dir_ * 25]
                    place_line(lay, pool, q, 1, 0.8, d, (0.20, 0.75, 0.38), el=50 + i)
        for i, (x, d, ang) in enumerate(((-700, 300, 0.4), (-250, -200, 1.2), (250, 150, 2.0), (720, 350, 2.7),
                                          (-950, -400, 0.9), (950, -300, 2.3))):          # the canopy overhead
            place_fill(lay, pool, leaf_sdf(560, 160), (0, -170, 560, 170), 1.35, x, -1350 - 120 * np.sin(i), d,
                       (0.12, 0.62, 0.28), el=20 + i, rot=ang)
        for i in range(12):
            x = g.uniform(-950, 950); d = g.uniform(-700, 650); bottom = g.uniform(-850, -350)
            pts = np.stack([x + 25 * np.sin(np.linspace(0, 3, 10)), np.linspace(-1700, bottom, 10)], -1)
            place_line(lay, pool, pts, 1, 0.95, d, (0.25, 0.60, 0.30), el=80 + i)
    elif name == "hummingbird":
        cols = [(1.0, 0.12, 0.55), (0.95, 0.10, 0.25), (1.0, 0.70, 0.15), (1.0, 0.40, 0.45), (0.75, 0.25, 1.0),
                (1.0, 0.20, 0.70), (1.0, 0.55, 0.10), (0.90, 0.15, 0.40), (1.0, 0.85, 0.30), (0.85, 0.20, 0.95)]
        blooms = [(-560, -900, -500, 170, 5), (-180, -1180, -700, 150, 6), (560, -1050, -400, 160, 5), (380, -300, -300, 140, 5),
                  (-450, -360, -200, 150, 6), (760, -620, -800, 170, 5), (-820, -560, -650, 160, 5), (120, -820, -900, 140, 6),
                  (-60, -260, 150, 120, 5), (0, 0, 0, 0, 0)]
        blooms[3] = (123, -721, 0, 118, 5); blooms[8] = (-281, -936, 0, 118, 5)    # where the bird darts to
        # flowers where the bird will dart to (filled in by the scene: see DART), and the rest of the garden
        for i, (x, y, d, R, lob) in enumerate(blooms[:-1]):
            place_fill(lay, pool, bloom_sdf(R, lob), (-R, -R * 1.1, R, R * 1.1), 0.95, x, y, d, cols[i], el=i, kind=1)
        for i in range(12):
            x = g.uniform(-950, 950); y = g.uniform(-1300, -120); d = g.uniform(-900, 300); L = g.uniform(180, 300)
            place_fill(lay, pool, leaf_sdf(L, L * 0.32), (0, -L * 0.35, L, L * 0.35), 1.1, x, y, d, (0.08, 0.62, 0.32),
                       el=30 + i, kind=2, rot=g.uniform(0, 6.28))
        for i, (x, y, R, c) in enumerate(((-700, -1250, 300, cols[0]), (760, -150, 320, cols[4]), (820, -1350, 260, cols[2]))):
            place_fill(lay, pool, bloom_sdf(R, 5, 0.8, 0.5), (-R, -R * 1.1, R, R * 1.1), 1.6, x, y, 820, c, el=60 + i, kind=3)
        ids = pool.take(900)                                               # pollen
        lay.add(ids, g.uniform(-1000, 1000, len(ids)), g.uniform(-1450, -50, len(ids)), g.uniform(-800, 600, len(ids)),
                (1.0, 0.85, 0.35), 0.6, 0.0, el=70, kind=4)
        ids = pool.take(320)                                               # petals: 32 small clusters falling
        k = np.arange(len(ids)); grp = k // 10
        lay.add(ids, g.uniform(-900, 900, 40)[grp] + (k % 5) * 6.0, g.uniform(-1500, -100, 40)[grp] + (k % 10 // 5) * 10.0,
                g.uniform(-600, 500, 40)[grp], (1.0, 0.35, 0.6), 0.8, 0.0, el=71, kind=5)
    elif name == "koi":
        for i, (x, y, R) in enumerate(((-480, -1120, 120), (470, -1180, 105), (-560, -220, 130), (520, -170, 115),
                                       (-680, -660, 95), (690, -720, 100), (40, -1300, 90), (-60, 80, 110), (300, -1350, 80))):
            place_fill(lay, pool, pad_sdf(R), (-R, -R, R, R), 0.85, x, y, -20, (0.12, 0.55, 0.25), el=i, kind=1)
        for i, (x, y, R) in enumerate(((-480, -1120, 70), (520, -170, 65), (-680, -660, 55), (690, -720, 55), (-60, 80, 60))):
            place_fill(lay, pool, lotus_sdf(R), (-R, -R, R, R), 0.75, x + 10, y - 8, -5, (1.0, 0.45, 0.70), el=20 + i, kind=2)
        for i, (x, y, R) in enumerate(((-250, -1500, 140), (250, 300, 150), (-900, -1000, 160), (900, -300, 150),
                                       (-850, 200, 150), (880, -1400, 160), (-120, -1700, 120))):
            place_fill(lay, pool, pad_sdf(R), (-R, -R, R, R), 0.9, x, y, -20, (0.10, 0.50, 0.22), el=30 + i, kind=1)
        ids = pool.take(700)                                               # stars and moon glints on the water
        lay.add(ids, g.uniform(-1000, 1000, len(ids)), g.uniform(-1500, 300, len(ids)), -30, (0.85, 0.92, 1.0), 0.7, 0.0, el=60, kind=3)
    elif name == "stag":
        trunks = [(-760, -1100, 80), (-430, -700, 70), (390, -1200, 78), (640, -600, 74), (100, -1700, 70), (-990, 450, 100),
                  (960, 520, 104)]
        for i, (x, d, w) in enumerate(trunks):
            place_fill(lay, pool, lambda X, Y, w=w: F.sd_box(X, Y, 0, -1150, w / 2, 1250), (-w, -2450, w, 120), 2.0, x, 0, d,
                       (0.86, 0.88, 0.95), el=i, kind=1)
        for k in range(4):                                                 # moonbeams
            ids = pool.take(300)
            u = g.uniform(0, 1, len(ids)); w = g.normal(0, 1, len(ids))
            x0 = (-700 + 480 * k); lay.add(ids, x0 + 600 * u + 45 * w, -1600 + 1600 * u, g.uniform(-900, 300) + 30 * w,
                                           (0.70, 0.80, 1.0), 1.2, np.arctan2(1600, 600), el=40 + k, kind=2)
        add_moon(lay, pool, 420, -1600, -1700, 400, 2.2)
        for k in range(3):                                                 # more moonbeams
            ids = pool.take(320)
            u = g.uniform(0, 1, len(ids)); w = g.normal(0, 1, len(ids))
            x0 = (-950 + 650 * k); lay.add(ids, x0 + 600 * u + 55 * w, -1600 + 1600 * u, g.uniform(-700, 200) + 40 * w,
                                           (0.70, 0.80, 1.0), 1.2, np.arctan2(1600, 600), el=44 + k, kind=2)
        ids = pool.take(900)                                               # fireflies
        lay.add(ids, g.uniform(-950, 950, len(ids)), g.uniform(-1200, -60, len(ids)), g.uniform(-900, 600, len(ids)),
                (0.85, 1.0, 0.45), 0.7, 0.0, el=50, kind=3)
        ids = pool.take(1100)                                              # ground mist
        lay.add(ids, g.uniform(-1600, 1600, len(ids)), -g.uniform(0, 260, len(ids)) ** 1.0, g.uniform(-1200, 700, len(ids)),
                (0.70, 0.80, 0.95), 1.3, 0.0, el=60, kind=4)
    lay = lay.done()
    lay.spare = pool.peek()
    return lay


@functools.lru_cache(maxsize=1)
def pond_sheet(rows_key):
    """the koi pond's water: the sea's own rows typeset into a disc around the fish, rows of the water's text"""
    rows = np.frombuffer(rows_key, dtype=np.int64)
    m = B.mat()
    sl = shapes.fill(m, rows, lambda x, y: np.hypot(x, y) - 860, (-860, -860, 860, 860), scale=1.05, gap=0.5, aspect=2.2)
    return sl.ids, sl.x, sl.y


# ================================================================================================================
# per frame
# ================================================================================================================
def world(name, t, extra, ctx):
    """stage coordinates and looks of the world's glyphs at time t.  ctx carries what the scene knows (hoof landings,
    the tiger's path, the bird's darts, the koi tails).  Returns (ids, X, Y, D, col, bright, weight, scale, alpha, roll)."""
    m = B.mat(); L = layout(name, np.asarray(extra, np.int64).tobytes())
    X, Y, D = L.X.copy(), L.Y.copy(), L.D.copy(); col = L.col.copy(); n = len(L.ids)
    br = np.ones(n); wt = np.full(n, 0.45); al = np.ones(n); roll = L.roll.copy(); sc = L.sc.copy()
    r1 = F.rand(m, k_(1))[L.ids]; r2 = F.rand(m, k_(2))[L.ids]
    if name == "horse":
        crest = L.el < 100; streak = (L.el >= 100) & (L.el < 200); spray = L.el == 200
        speed = 1400.0 * float(F.ss(t, 11.2, 11.6))
        X = np.where(crest, ((X - speed * (t - 11.2) * (0.6 + 0.25 * L.el) + 1600) % 3200) - 1600, X)   # the surf runs past us
        Y = np.where(crest, Y + 14 * np.sin(X / 90.0 - 6 * t) - 30 * np.sin(X / 260.0 + L.el) ** 2, Y)
        lip = L.kind / 3.0
        col = np.where(crest[:, None], (np.array([0.35, 0.60, 1.0]) * (1 - lip[:, None]) + np.array([0.9, 0.97, 1.0]) * lip[:, None]), col)
        br = np.where(crest, 0.62 + 0.55 * lip + 0.3 * np.sin(X / 70.0 - 7 * t) ** 2, br)
        wt = np.where(crest, 0.32 + 0.35 * lip, wt)
        xs = ((X - 2600.0 * (t - 11.2) * (0.6 + 0.8 * r1) + 2000) % 4000) - 2000          # wind streaks
        X = np.where(streak, xs, X)
        edge = F.ss(2000 - np.abs(xs), 0, 400)
        al = np.where(streak, 0.85 * edge, al); br = np.where(streak, 1.25, br); wt = np.where(streak, 0.3, wt)
        roll = np.where(streak, 0.0, roll)
        if spray.any():                                                    # arcs of spray at every footfall
            hits = ctx.get("hoofs", [])
            si = np.nonzero(spray)[0]; nb = max(len(hits), 1); per = len(si) // nb
            al[si] = 0.0
            for b, (th, hx, hy) in enumerate(hits):
                sel = si[b * per:(b + 1) * per]; dt = t - th
                if dt < 0 or dt > 0.7 or len(sel) == 0: continue
                u = np.linspace(0, 1, len(sel)); ang = np.pi * (0.95 + 0.45 * u) + 0.25 * np.sin(u * 37)
                v = 600 + 500 * np.sin(np.pi * u) * (0.7 + 0.3 * r1[sel])
                X[sel] = hx + np.cos(ang) * v * dt; Y[sel] = hy + np.sin(ang) * v * dt + 1800 * dt * dt
                D[sel] = 40 * (r2[sel] - 0.5)
                al[sel] = (1 - F.ss(dt, 0.4, 0.7)); br[sel] = 1.7 - dt; wt[sel] = 0.45; sc[sel] = 1.2
                roll[sel] = ang
    elif name == "tiger":
        sway = 25 * np.sin(1.3 * t + L.el * 0.7)
        X = X + np.where(L.el >= 80, sway * F.ss(-Y, -1700, -500) * 0 + sway * (1 + Y / 1700.0), 0.4 * sway)
        leaf = L.el < 50
        br = np.where(leaf, 1.15 + 0.35 * np.sin(X / 40.0 + Y / 60.0) ** 2, 1.1); wt = np.where(leaf, 0.6, 0.5)
        col = col * (0.85 + 0.3 * r1[:, None]) + np.array([0.05, 0.15, 0.0]) * (L.el % 3)[:, None]
        # the leaves the tiger brushes burst outward behind it
        path = ctx.get("tiger_path")
        if path is not None:
            tp, PX, PY = path
            cx = np.array([X[L.el == e].mean() if (L.el == e).any() else 0 for e in range(50)])
            cy = np.array([Y[L.el == e].mean() if (L.el == e).any() else 0 for e in range(50)])
            dist = np.hypot(cx[:, None] - PX[None], cy[:, None] - PY[None]); j = np.argmin(dist, 1)
            tpass = np.where(dist[np.arange(50), j] < 520, tp[j], 99.0)
            e = np.clip(L.el, 0, 49); tb = tpass[e]
            burst = F.ss(t - tb, 0.0, 0.5) * leaf
            ox, oy = X - cx[e], Y - cy[e]; rr = np.hypot(ox, oy) + 1e-6
            X = X + burst * (ox / rr * 380 + 120 * (r1 - 0.5)); Y = Y + burst * (oy / rr * 300 - 160 + 200 * burst * burst)
            roll = roll + burst * (r2 - 0.5) * 6
            al = np.where(leaf, 1 - 0.6 * F.ss(t - tb, 0.4, 0.8), al)
    elif name == "hummingbird":
        bloom = L.kind == 1; lf = L.kind == 2; bok = L.kind == 3; pol = L.kind == 4; pet = L.kind == 5
        sway = 12 * np.sin(1.1 * t + L.el)
        X = X + sway * (bloom | lf | bok)
        br = np.where(bloom, 1.45 + 0.4 * r1, br); wt = np.where(bloom, 0.7, wt)
        br = np.where(lf, 1.0 + 0.3 * r1, br); wt = np.where(lf, 0.55, wt)
        br = np.where(bok, 1.2, br); al = np.where(bok, 0.75, al)
        P0 = np.stack([X, Y, D], -1)
        dr = 60 * F.curl(P0, t, scale=300, speed=0.6, seed=k_(9))                       # pollen drifts and glows
        X = np.where(pol, X + dr[:, 0] + 30 * (t - 13.5), X); Y = np.where(pol, Y + dr[:, 1] - 20 * (t - 13.5), Y)
        br = np.where(pol, 1.2 + 1.2 * np.clip(np.sin(7 * t + r1 * 40), 0, 1) ** 4, br); wt = np.where(pol, 0.6, wt)
        al = np.where(pol, 0.85, al)
        fall = ((Y + 180 * (t - 13.2) + 1500) % 1450) - 1500                           # petals fall, turning
        Y = np.where(pet, fall, Y); X = np.where(pet, X + 30 * np.sin(2 * t + L.el + Y / 200), X)
        roll = np.where(pet, 3 * t + r1 * 6, roll); br = np.where(pet, 1.2, br)
        al = np.where(pet, F.ss(-fall, 60, 200), al)
    elif name == "koi":
        pad = L.kind == 1
        c = ctx["koi_c"]; ang = np.arctan2(Y - c[1], X - c[0]); rr = np.hypot(X - c[0], Y - c[1])
        tw = ctx["vortex"](rr, t); ang = ang + tw
        X = c[0] + rr * np.cos(ang); Y = c[1] + rr * np.sin(ang)
        roll = roll + tw
        rip = ctx["ripple"](X, Y, t)
        star = L.kind == 3
        br = np.where(pad, 1.0 + 0.6 * rip, 1.3 + 0.5 * rip); wt = np.where(pad, 0.6, 0.6)
        tw_ = np.clip(np.sin(2.3 * t + r1 * 50), 0, 1) ** 3
        br = np.where(star, 0.6 + 1.4 * tw_, br); al = np.where(star, 0.3 + 0.7 * tw_, al); wt = np.where(star, 0.5, wt)
    elif name == "stag":
        trunk = L.kind == 1; beam = L.kind == 2; fly = L.kind == 3; mist = L.kind == 4
        band = np.abs(np.sin(Y / 23.0 + r1 * 0.0 + np.sin(Y / 61.0) * 2)) > 0.93          # birch: dark bands on white bark
        col = np.where((trunk & band)[:, None], np.array([0.05, 0.05, 0.08]), col)
        far = np.clip(-D / 1800.0, 0, 1)
        br = np.where(trunk, (1.05 - 0.35 * far) * np.where(band, 0.4, 1.0), br); wt = np.where(trunk, np.where(band, 0.95, 0.45), wt)
        bl = 0.4 + 0.3 * np.sin(1.7 * t + L.el)
        br = np.where(beam, bl + 0.35, br); al = np.where(beam, 0.7, al); wt = np.where(beam, 0.25, wt)
        drift = 50 * F.curl(np.stack([X, Y, D], -1), t, scale=250, speed=0.7, seed=k_(11))
        X = np.where(fly, X + drift[:, 0], X); Y = np.where(fly, Y + drift[:, 1], Y)
        blink = np.clip(np.sin(3.1 * t + r1 * 60), 0, 1) ** 3
        br = np.where(fly, 0.6 + 1.6 * blink, br); al = np.where(fly, 0.2 + 0.8 * blink, al); wt = np.where(fly, 0.7, wt)
        X = np.where(mist, ((X + 60 * (t - 15.5) * (0.5 + r1) + 1600) % 3200) - 1600, X)
        roll_band = 0.5 + 0.5 * np.sin(X / 260.0 + 0.8 * t + D / 300.0)
        br = np.where(mist, 0.35 + 0.35 * roll_band, br); al = np.where(mist, 0.25 + 0.25 * roll_band, al)
        wt = np.where(mist, 0.12, wt)
    moon = L.kind == 9; cloud = L.kind == 8
    if moon.any():
        mx, my = X[moon].mean(), Y[moon].mean(); rr = np.hypot(X - mx, Y - my)
        mare = F.noise(np.stack([X, Y, 0 * X], -1), 0, scale=160, seed=k_(20)) > 0.25
        br = np.where(moon, 2.1 - 0.6 * mare - 0.4 * (rr / max(rr[moon].max(), 1)) ** 4, br); wt = np.where(moon, 0.7, wt)
        al = np.where(moon, 1.0, al)
    if cloud.any():
        X = np.where(cloud, X + 40 * (t - 11.0), X)
        br = np.where(cloud, 0.9 + 0.3 * np.sin(X / 300.0 + t), br); al = np.where(cloud, 0.7, al); wt = np.where(cloud, 0.25, wt)
    keep = 0.15
    col = col * (1 - keep) + m.syntax[L.ids] * keep
    return L.ids, X, Y, D, col, br, wt, sc, al, roll, L.spare
