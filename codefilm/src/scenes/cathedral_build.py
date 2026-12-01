"""scenes/cathedral_build.py -- the cathedral as architecture: a Gothic church on a night square, typeset in code.

Everything here is independent of time and is built once per process.  The building is drawn the way an architect
draws one, as elevations: each wall, roof slope, tower face and spire face is a flat 2D elevation with its own signed
distance function (silhouette, windows, arches, tracery, mouldings), and a contiguous run of the codebase is typeset
into it with shapes.fill, so the courses of masonry are literally lines of code.  The elevations are then stood up in
3D (shapes.on_plane), so the camera's parallax is real.  Every glyph also learns what it is (wall, glass, tracery,
roof tile, spire lace, crowd...) and where the architecture's edges are, so the light show can hug them.

Units: metres in the building's own frame -- X south, Y up, Z east.  The west front stands on Z = 0 with the portal's
axis at X = 0; the portal's outer arch springs exactly on the axis of the tunnel the scene arrives from, and its radius
(6 m) is the tunnel's ring radius (560 px), so K = 560 / 6 px per metre.

The stone budget is the material itself (m.n glyphs, about 30,000), so glyph sizes are chosen per elevation from the
hero camera: every surface is set so that it reads at about the same type size on screen in the wide shot.
"""
import functools
from dataclasses import dataclass
import numpy as np
from .. import boundaries as B
from ..engine import fields as F, shapes, style as S
from ..engine.state import Camera

K = 560.0 / 6.0                          # px per metre
SPRING = 7.0                             # the portal arch springs here: on the tunnel's axis
AXX, AXY, ZF = 540.0, 675.0, 20000.0     # the tunnel's axis and its first ring = the portal
YG = AXY + SPRING * K                    # world y of the ground

# what a glyph is: the light show reads these
WALL, GLASS, TRACERY, ROSE, ARCH, DOOR, ROOF, SPIRE, PINNACLE, CROWD, PHONE, GROUND, INTERIOR, SPARK = range(14)
KIND_NAMES = "wall glass tracery rose arch door roof spire pinnacle crowd phone ground interior spark".split()

# ---- the hero camera (wide, from the south-west corner of the square, eye height in the crowd)
HERO_EYE = np.array([64.0, 1.9, -62.0])
HERO_AT = np.array([7.0, 48.0, 32.0])
HERO_FOCAL = 1150.0
SIGMA = 0.68                             # target on-screen type size (em / 11 px) of stone in the hero shot

# per surface: (type size multiplier, line spacing).  Line spacing above 1 opens dark joints between the courses,
# which is how ashlar reads, and it is also how 30,000 characters stretch over a whole cathedral.
TUNE = dict(west=(1.0, 1.3), door=(0.9, 1.25), west_glass=(0.95, 1.1), ht_west=(1.15, 1.5), ht_glass=(1.0, 1.2),
            ht_south=(1.2, 1.55), flank=(1.2, 1.75), flank_glass=(1.0, 1.25), buttress=(1.15, 1.45), buttress_side=(1.2, 1.5),
            roof=(1.15, 1.25), roof_gable=(1.1, 1.5), tower0=(0.95, 1.4), tower1=(0.95, 1.4), tower2=(0.95, 1.35),
            tower_glass=(1.0, 1.2), octagon=(1.0, 1.25), spire=(1.0, 1.1), pinnacle=(1.0, 1.1), finial=(1.0, 1.0),
            ground=(1.0, 1.0), crowd=(1.0, 1.0))


def world(P):
    """metres (..., 3) -> world px"""
    P = np.asarray(P, float)
    return np.stack([AXX + K * P[..., 0], YG - K * P[..., 1], ZF + K * P[..., 2]], -1)


def wvec(v):
    """a metric direction -> the same direction in world px (y flips)"""
    v = np.asarray(v, float)
    return np.stack([v[..., 0], -v[..., 1], v[..., 2]], -1)


def metres(P):
    P = np.asarray(P, float)
    return np.stack([(P[..., 0] - AXX) / K, (YG - P[..., 1]) / K, (P[..., 2] - ZF) / K], -1)


def look_from(eye, at, focal=HERO_FOCAL, focus=None, aperture=0.0, roll=0.0):
    """a Camera from an eye and a target in metres; `roll` tilts the horizon (radians)"""
    e, a = world(eye), world(at); f = a - e; f /= np.linalg.norm(f)
    dn = np.array([np.sin(roll), np.cos(roll), 0.0])
    return Camera(e, a, dn, focal=focal, focus=float(np.linalg.norm(a - e)) if focus is None else focus,
                  aperture=aperture, near=60.0)


def hero_camera():
    return look_from(HERO_EYE, HERO_AT)


def _hero_depth(P_m):
    c = hero_camera(); R = c.basis()
    return float((world(P_m) - c.pos) @ R[2])


def screen_scale(P_m, sigma=SIGMA):
    """world glyph scale that reads as `sigma` on screen at point P (metres) in the hero shot"""
    return sigma * _hero_depth(P_m) / HERO_FOCAL


# ================================================================================================================
# 2D elevation primitives (s across, h up, metres; negative inside)
# ================================================================================================================
def arch_pointed(s, h, cx, bottom, spring, hw, k=1.0):
    """a Gothic lancet: a box up to the springing, then two arcs of radius hw (1 + k) meeting in a point
    (k = 1 is the equilateral arch)"""
    R = hw * (1 + k); c = R - hw
    top = np.maximum(np.hypot(s - (cx + c), h - spring) - R, np.hypot(s - (cx - c), h - spring) - R)
    top = np.maximum(top, spring - h)
    box = F.sd_box(s, h, cx, (bottom + spring) / 2, hw, (spring - bottom) / 2)
    return np.minimum(top, box)


def arch_apex(spring, hw, k=1.0):
    R = hw * (1 + k); c = R - hw
    return spring + np.sqrt(max(R * R - c * c, 0))


def arch_round(s, h, cx, bottom, spring, hw):
    top = np.maximum(np.hypot(s - cx, h - spring) - hw, spring - h)
    box = F.sd_box(s, h, cx, (bottom + spring) / 2, hw, (spring - bottom) / 2)
    return np.minimum(top, box)


def gable(s, h, cx, base, hw, apex):
    return F.sd_polygon(s, h, [(cx - hw, base), (cx, apex), (cx + hw, base)])


def crockets(s, h, a, b, step=1.9, r=0.42, out=0.28, side=1.0):
    """little leaf-knobs along the edge a->b (the outward side is to the left of a->b times `side`)"""
    a, b = np.asarray(a, float), np.asarray(b, float); L = np.linalg.norm(b - a); d = (b - a) / L
    nrm = np.array([-d[1], d[0]]) * side; n = max(int(L / step), 1)
    d_ = np.full(np.shape(s), np.inf)
    for i in range(n):
        p = a + d * (L * (i + 0.6) / n) + nrm * out
        d_ = np.minimum(d_, F.sd_circle(s, h, p[0], p[1], r * (1 - 0.35 * i / n)))
    return d_


def pinnacle_sd(s, h, cx, base, top, hw):
    """a pinnacle: a slim shaft, a gabled cap, crockets up its spirelet and a finial knob"""
    neck = base + (top - base) * 0.45
    d = F.sd_box(s, h, cx, (base + neck) / 2, hw, (neck - base) / 2)
    d = np.minimum(d, F.sd_polygon(s, h, [(cx - hw * 1.05, neck), (cx, top), (cx + hw * 1.05, neck)]))
    d = np.minimum(d, crockets(s, h, (cx - hw, neck), (cx, top), step=(top - neck) / 3.2, r=hw * 0.45, out=hw * 0.3, side=1.0))
    d = np.minimum(d, crockets(s, h, (cx + hw, neck), (cx, top), step=(top - neck) / 3.2, r=hw * 0.45, out=hw * 0.3, side=-1.0))
    d = np.minimum(d, F.sd_circle(s, h, cx, top + hw * 0.35, hw * 0.45))
    return d


def ring_line(s, h, cx, cy, r):
    return np.abs(np.hypot(s - cx, h - cy) - r)


# ================================================================================================================
# the layout: every glyph's rest place and what it is
# ================================================================================================================
@dataclass
class Layout:
    pos: np.ndarray        # (N,3) rest position, world px
    u: np.ndarray          # (N,3) baseline direction (world)
    v: np.ndarray          # (N,3) down direction (world)
    scale: np.ndarray      # (N,) glyph scale
    kind: np.ndarray       # (N,) what it is (WALL ... SPARK)
    part: np.ndarray       # (N,) which surface (for occlusion and per-surface lighting)
    nrm: np.ndarray        # (N,3) outward normal, metres frame
    hm: np.ndarray         # (N,) height above the square, metres
    sl: np.ndarray         # (N,) across-surface coordinate, metres
    edge: np.ndarray       # (N,) distance to the nearest architectural edge, metres
    trim: np.ndarray       # (N,) 0..1 moulding / tracery strength
    block: np.ndarray      # (N,) masonry block id (-1 for none)
    feat: np.ndarray       # (N,) feature id: window number, person number, archivolt number, burst number...
    aux: np.ndarray        # (N,2) extra coordinates (rose: radius, angle; roof: tile pattern; crowd: rim)
    bill: np.ndarray       # (N,) bool: billboard (faces the camera)
    order: np.ndarray      # (N,) build order 0..1 for the arrival (portal first)
    names: list            # part names
    tile: np.ndarray       # (N,) roof tile colour index (0 gold, 1 green, 2 black, 3 white; -1 elsewhere)
    hidden: np.ndarray     # (N,) bool: in reserve at rest (interior, sparks)


class _Builder:
    def __init__(self, m):
        self.m = m; self.al = shapes.Allocator(m, 0.0); n = m.n
        self.L = dict(pos=np.zeros((n, 3)), u=np.zeros((n, 3)), v=np.zeros((n, 3)), scale=np.ones(n), kind=np.full(n, -1),
                      part=np.full(n, -1), nrm=np.zeros((n, 3)), hm=np.zeros(n), sl=np.zeros(n), edge=np.full(n, 9.0),
                      trim=np.zeros(n), block=np.full(n, -1), feat=np.full(n, -1), aux=np.zeros((n, 2)),
                      bill=np.zeros(n, bool), tile=np.full(n, -1), hidden=np.zeros(n, bool))
        self.names = []; self.counts = {}; self.crowd_rows = []

    def put(self, ids, name, **kw):
        if name not in self.names: self.names.append(name)
        pid = self.names.index(name)
        self.al.take(ids); self.L["part"][ids] = pid
        for k, v in kw.items(): self.L[k][ids] = v
        self.counts[name] = self.counts.get(name, 0) + len(ids)
        return pid

    def face(self, name, O, U, Up, bbox, sd, scale, classify=None, kind=WALL, gap=0.5, aspect=1.0, start=None,
             relief=None, row_offset=0.0):
        """typeset the elevation sd(s, h) < 0 (metres) onto the plane O + s U + h Up, with glyphs of world scale
        `scale`.  classify(s, h, row) -> dict of per-glyph attributes (kind, edge, trim, feat, relief...)."""
        O, U, Up = (np.asarray(x, float) for x in (O, U, Up))
        tm, ta = TUNE.get(name, (1.0, 1.0)); scale = scale * tm; aspect = aspect * ta
        s0, h0, s1, h1 = bbox
        sdf = lambda x, y: K * sd(x / K, -y / K)
        ids = self.al.peek() if start is None else self.al.peek(start=start)
        if len(ids) == 0: self.counts[name + " (starved)"] = 1; return None
        sl = shapes.fill(self.m, ids, sdf, (s0 * K, -h1 * K, s1 * K, -h0 * K), scale=scale, gap=gap, aspect=aspect,
                         row_offset=row_offset)
        if len(sl.ids) == 0: return None
        s, h = sl.x / K, -sl.y / K
        at = dict(kind=np.full(len(s), kind), edge=np.abs(sl.sd) / K, trim=np.zeros(len(s)), feat=np.full(len(s), -1),
                  relief=np.zeros(len(s)), block=np.full(len(s), -1), aux=np.zeros((len(s), 2)), tile=np.full(len(s), -1))
        if classify is not None: at.update(classify(s, h, sl.row))
        nrm = np.cross(Up, U)
        P = O[None] + s[:, None] * U[None] + h[:, None] * Up[None] + at["relief"][:, None] * nrm[None]
        hm = P[:, 1]
        if at["block"] is not None and kind in (WALL,) and np.all(at["block"] < 0):
            bw = 2.4; course = sl.row // 2; bcol = np.floor((s + 0.5 * bw * (course % 2)) / bw).astype(int)
            at["block"] = (len(self.names) * 100000 + course * 300 + bcol).astype(int)
        self.put(sl.ids, name, pos=world(P), u=np.broadcast_to(wvec(U), P.shape), v=np.broadcast_to(-wvec(Up), P.shape),
                 scale=scale, kind=at["kind"], nrm=np.broadcast_to(nrm, P.shape), hm=hm, sl=s, edge=at["edge"],
                 trim=at["trim"], block=at["block"], feat=at["feat"], aux=at["aux"], tile=at["tile"])
        return sl

    def path(self, name, ids, pts, U_up, scale, kind, feat=-1, nrm=(0, 0, -1)):
        """set a run of glyphs along a 3D polyline (metres), feet toward `U_up`'s opposite: text along a rib"""
        if len(ids) == 0: self.counts[name + " (starved)"] = 1; return 0
        pts = np.asarray(pts, float); seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.r_[0, np.cumsum(seg)]
        adv = shapes.advances(self.m, ids, 0.5, 1.0) * S.CW * scale / K
        start = np.cumsum(adv) - adv + adv / 2; n = int(np.searchsorted(start, cum[-1]))
        if n == 0: return 0
        ids = ids[:n]; d = start[:n] * cum[-1] / max(start[n - 1] + adv[n - 1] / 2, 1e-9)
        P = np.stack([np.interp(d, cum, pts[:, c]) for c in range(3)], -1)
        i = np.clip(np.searchsorted(cum, d) - 1, 0, len(seg) - 1); T = (pts[i + 1] - pts[i]) / seg[i][:, None]
        upv = np.asarray(U_up, float); upv = np.broadcast_to(upv, T.shape)
        Vd = -(upv - T * (upv * T).sum(1, keepdims=True)); Vd /= np.maximum(np.linalg.norm(Vd, axis=1, keepdims=True), 1e-9)
        self.put(ids, name, pos=world(P), u=wvec(T), v=wvec(Vd), scale=scale, kind=kind, nrm=np.broadcast_to(np.asarray(nrm, float), P.shape),
                 hm=P[:, 1], sl=d, edge=0.0, trim=1.0, feat=feat)
        return n


# ---- the west front ---------------------------------------------------------------------------------------------
ROSE_C, ROSE_R = (0.0, 22.2), 4.9
ARCHIVOLTS = 6
AV_R0, AV_DR, AV_DZ = 6.0, 0.24, 0.3                 # outer radius, step inward, step back (m)
LANCETS = [(-8.6, 1), (8.6, 2)]                     # (s, window id) of the tall windows beside the rose
GABLE_APEX = 49.5


def _west_sd(s, h):
    body = F.sd_box(s, h, 0.0, 14.5, 12.0, 14.5)
    d = np.minimum(body, gable(s, h, 0, 28.6, 12.6, GABLE_APEX))
    d = np.minimum(d, crockets(s, h, (-12.6, 28.6), (0, GABLE_APEX), side=1.0))
    d = np.minimum(d, crockets(s, h, (12.6, 28.6), (0, GABLE_APEX), side=-1.0))
    d = np.minimum(d, F.sd_segment(s, h, 0, GABLE_APEX - 1, 0, GABLE_APEX + 3.6, 0.55, 0.12))
    d = np.minimum(d, F.sd_circle(s, h, 0, GABLE_APEX + 3.0, 0.55))
    for cx in (-12.0, 12.0): d = np.minimum(d, pinnacle_sd(s, h, cx, 28.0, 37.5, 0.62))
    holes = np.minimum(arch_round(s, h, 0, -1, SPRING, AV_R0 + 0.35), F.sd_circle(s, h, *ROSE_C, ROSE_R))
    for cx, _ in LANCETS: holes = np.minimum(holes, arch_pointed(s, h, cx, 9.0, 21.0, 1.25))
    holes = np.minimum(holes, F.sd_circle(s, h, 0, 38.6, 1.7))
    return np.maximum(d, -holes)


def _west_lines(s, h):
    """the mouldings: string courses, the gallery of little arches, the cornice, the rose's surround, the gable's
    blind arch and the corner shafts.  Returns distance (m) to the nearest line."""
    d = np.abs(h - 14.2); d = np.minimum(d, np.abs(h - 16.6)); d = np.minimum(d, np.abs(h - 28.2))
    d = np.minimum(d, np.abs(h - 27.0))
    gx = (s + 0.8) % 1.6 - 0.8                                                       # the gallery: little round arches
    gal = np.maximum(np.abs(np.hypot(gx, h - 15.6) - 0.55), -(h - 15.6)); gal = np.minimum(gal, np.maximum(np.abs(np.abs(gx) - 0.55), np.maximum(h - 15.6, 14.4 - h)))
    d = np.where((h > 14.2) & (h < 16.6) & (np.abs(s) < 11.4), np.minimum(d, gal), d)
    d = np.minimum(d, ring_line(s, h, *ROSE_C, ROSE_R + 0.55))
    d = np.minimum(d, np.abs(arch_round(s, h, 0, -1, SPRING, AV_R0 + 0.95)))
    blind = np.abs(arch_pointed(s, h, 0, 29.4, 33.5, 6.4)); d = np.minimum(d, np.where(h > 28.2, blind, 9))
    d = np.minimum(d, np.where(h > 28.2, np.abs(gable(s, h, 0, 28.6, 12.6, GABLE_APEX) + 0.6), 9))
    d = np.minimum(d, ring_line(s, h, 0, 38.6, 2.3))
    for cx, _ in LANCETS: d = np.minimum(d, np.abs(arch_pointed(s, h, cx, 9.0, 21.0, 1.75)))
    d = np.minimum(d, np.where(h < 28.2, np.abs(np.abs(s) - 11.3), 9))
    return d


def _glass_classify(windows, mullions=2):
    """glass panes and their tracery, for pointed windows [(cx, bottom, spring, hw, id)]"""
    def cl(s, h, row):
        kind = np.full(len(s), GLASS); feat = np.full(len(s), -1); edge = np.full(len(s), 9.0); trim = np.zeros(len(s))
        for cx, b, sp, hw, wid in windows:
            d = arch_pointed(s, h, cx, b, sp, hw); inside = d < 0.05
            feat = np.where(inside, wid, feat); edge = np.minimum(edge, np.abs(d))
            # tracery: mullions, a transom, and a circle (or trefoil) in the head
            tr = np.full(len(s), 9.0)
            for k in range(mullions):
                mx = cx - hw + 2 * hw * (k + 1) / (mullions + 1); tr = np.minimum(tr, np.where(h < sp, np.abs(s - mx), 9))
            tr = np.minimum(tr, np.abs(h - (b + 0.5 * (sp - b))))
            hr = hw * 0.55; hc = sp + hw * 0.62
            tr = np.minimum(tr, ring_line(s, h, cx, hc, hr))
            for k in range(3):
                a = np.pi / 2 + k * 2 * np.pi / 3
                tr = np.minimum(tr, ring_line(s, h, cx + 0.45 * hr * np.cos(a), hc + 0.45 * hr * np.sin(a), 0.42 * hr))
            tr = np.minimum(tr, np.where(h < hc, np.minimum(np.abs(s - cx - hw * 0.5) + 0 * h, np.abs(s - cx + hw * 0.5)) + 9 * (h < sp), 9))
            on = inside & (tr < 0.17 + 0.06 * hw)
            kind = np.where(on, TRACERY, kind); trim = np.where(inside, np.exp(-tr / 0.2), trim)
            edge = np.where(inside, np.minimum(edge, tr), edge)
        return dict(kind=kind, feat=feat, edge=edge, trim=trim, relief=np.full(len(s), -0.45))
    return cl


BRAKE_T = 0.42                           # the tunnel's spin brakes with this time constant (s)


def ring_spin(ring):
    """the tunnel's spin per ring (rad/s), as boundaries.tunnel sets it"""
    return np.where(ring % 2 == 0, 1.0, -1.0) * (0.22 + 0.05 * (ring % 3))


def archivolt(i):
    """archivolt i is tunnel ring i, opened at its foot: the ring's lower quarters straighten into the two jambs and
    its upper half is the round arch.  The text keeps running the way it ran round the ring (up the left jamb, over,
    down the right), feet toward the portal's axis.  Returns ids, positions, tangents, feet directions (metres) and
    the glyph scale that keeps the spacing of the ring."""
    ring_of, ang0, nr = B._tunnel_layout()
    ids = np.nonzero(ring_of == i)[0]
    th = ang0[ids] + ring_spin(ring_of[ids]) * BRAKE_T                # where the braked ring comes to rest
    q = ((th - np.pi / 2) % (2 * np.pi)) / (2 * np.pi)                 # 0 at the ring's foot, clockwise on screen
    r = AV_R0 - AV_DR * i; Lp = 2 * SPRING + np.pi * r; d = q * Lp
    phi = np.pi - (d - SPRING) / r
    left, right = d < SPRING, d > SPRING + np.pi * r
    x = np.where(left, -r, np.where(right, r, r * np.cos(phi)))
    y = np.where(left, d, np.where(right, SPRING - (d - SPRING - np.pi * r), SPRING + r * np.sin(phi)))
    tx = np.where(left, 0.0, np.where(right, 0.0, np.sin(phi))); ty = np.where(left, 1.0, np.where(right, -1.0, -np.cos(phi)))
    nx = np.where(left, 1.0, np.where(right, -1.0, -np.cos(phi))); ny = np.where(left | right, 0.0, -np.sin(phi))
    z = np.full(len(ids), AV_DZ * i)
    P = np.stack([x, y, z], -1); T = np.stack([tx, ty, 0 * z], -1); N = np.stack([nx, ny, 0 * z], -1)
    return ids, P, T, N, B.T_SCALE * Lp / (2 * np.pi * AV_R0)


def build_west(b):
    sc = screen_scale((0, 22, 0)); scf = sc * 0.8
    # (1) the portal: seven archivolts, each one ring of the tunnel, text running up a jamb, over and down
    for i in range(ARCHIVOLTS):
        ids, P, T, N, sc_i = archivolt(i)
        b.put(ids, "archivolt", pos=world(P), u=wvec(T), v=wvec(N), scale=sc_i, kind=ARCH, feat=i, trim=1.0, edge=0.0,
              nrm=(0, 0, -1.0), hm=P[:, 1], sl=P[:, 0])
    # (2) the wall of the front: ashlar courses of code
    def cl(s, h, row):
        lines = _west_lines(s, h)
        return dict(edge=np.minimum(lines, np.abs(_west_sd(s, h))), trim=np.exp(-lines / 0.28),
                    relief=np.where((h > 14.2) & (h < 16.6) & (np.abs(s) < 11.4), -0.25, 0.0))
    b.face("west", (0, 0, 0), (1, 0, 0), (0, 1, 0), (-13.2, 0, 13.2, 54.5), _west_sd, sc, cl)
    # (3) the tympanum and the doors, at the back of the portal's depth
    zr = AV_DZ * ARCHIVOLTS + 0.2; ri = AV_R0 - AV_DR * (ARCHIVOLTS - 0.5)
    def door_sd(s, h): return arch_round(s, h, 0, 0, SPRING, ri)
    def door_cl(s, h, row):
        lintel = np.abs(h - SPRING + 0.35); mid = np.abs(s)
        tymp = h > SPRING
        return dict(kind=np.full(len(s), DOOR), edge=np.minimum(np.minimum(lintel, np.where(tymp, 9, mid)), np.abs(door_sd(s, h))),
                    trim=np.where(tymp, 0.5 + 0.5 * np.exp(-ring_line(s, h, 0, SPRING, ri * 0.55) / 0.2), 0.0), feat=np.full(len(s), 0))
    b.face("door", (0, 0, zr), (1, 0, 0), (0, 1, 0), (-ri, 0, ri, SPRING + ri), door_sd, sc, door_cl)
    # (4) the rose window: concentric rings of text, the tunnel again, in miniature
    rc = np.array([ROSE_C[0], ROSE_C[1], 0.3]); srose = sc * 0.62
    lh = 14 * srose / K; r = 0.32
    while r < ROSE_R - lh * 0.3:
        ids = b.al.peek()
        sl = shapes.ring(b.m, ids, world(rc), (0, 0, 1), r * K, scale=srose, gap=0.3, inward=True, phase=0.3 * r)
        ang = np.arctan2(-(sl.pos[:, 1] - world(rc)[1]), sl.pos[:, 0] - world(rc)[0])   # metres frame, up positive
        b.put(sl.ids, "rose", pos=sl.pos, u=sl.u, v=sl.v, scale=srose, kind=ROSE, nrm=(0, 0, -1), hm=ROSE_C[1] + r * np.sin(ang),
              sl=r * np.cos(ang), aux=np.stack([np.full(len(ang), r), ang], -1), feat=0)
        r += lh
    # (5) the lancets and the gable's oculus
    wins = [(cx, 9.0, 21.0, 1.25, wid) for cx, wid in LANCETS]
    b.face("west_glass", (0, 0, 0), (1, 0, 0), (0, 1, 0), (-10.2, 8.8, 10.2, 23.4),
           lambda s, h: np.minimum.reduce([arch_pointed(s, h, cx, 9.0, 21.0, 1.25) for cx, _ in LANCETS]), scf, _glass_classify(wins, 1))
    def ocl(s, h, row):
        rr = np.hypot(s, h - 38.6); a = np.arctan2(h - 38.6, s)
        tr = np.minimum(np.abs(rr - 0.75), np.abs(((a / (2 * np.pi / 6)) % 1 - 0.5)) * rr * 2 * np.pi / 6 + 9 * (rr < 0.75))
        return dict(kind=np.where(tr < 0.16, TRACERY, GLASS), feat=np.full(len(s), 3), edge=np.minimum(np.abs(rr - 1.7), tr),
                    trim=np.exp(-tr / 0.2), relief=np.full(len(s), -0.3))
    b.face("west_glass", (0, 0, 0), (1, 0, 0), (0, 1, 0), (-1.8, 36.8, 1.8, 40.4), lambda s, h: F.sd_circle(s, h, 0, 38.6, 1.7), scf * 0.8, ocl)


# ---- the two slim Romanesque towers that flank the front ----------------------------------------------------------
HT_X, HT_W = 14.8, 2.8              # centre offset and half width


def _ht_sd(s, h):
    d = F.sd_box(s, h, 0, 22.5, HT_W, 22.5)
    d = np.minimum(d, F.sd_box(s, h, 0, 50.0, HT_W * 0.78, 5.2))                # the octagonal belfry
    d = np.minimum(d, F.sd_polygon(s, h, [(-HT_W * 0.86, 55.0), (0, 65.5), (HT_W * 0.86, 55.0)]))
    d = np.minimum(d, crockets(s, h, (-HT_W * 0.86, 55.0), (0, 65.5), step=2.2, r=0.36, side=1.0))
    d = np.minimum(d, crockets(s, h, (HT_W * 0.86, 55.0), (0, 65.5), step=2.2, r=0.36, side=-1.0))
    d = np.minimum(d, F.sd_segment(s, h, 0, 65, 0, 68.6, 0.32, 0.08))
    holes = np.full(np.shape(s), np.inf)
    for y0 in (18.0, 29.0, 39.0):
        holes = np.minimum(holes, arch_round(s, h, 0, y0, y0 + 3.6, 0.75))
    for cx in (-1.15, 1.15): holes = np.minimum(holes, arch_round(s, h, cx, 46.4, 51.4, 0.72))
    return np.maximum(d, -holes)


def _ht_glass_sd(s, h):
    d = np.full(np.shape(s), np.inf)
    for y0 in (18.0, 29.0, 39.0): d = np.minimum(d, arch_round(s, h, 0, y0, y0 + 3.6, 0.75))
    for cx in (-1.15, 1.15): d = np.minimum(d, arch_round(s, h, cx, 46.4, 51.4, 0.72))
    return d


def _ht_classify(s, h, row):
    lines = np.minimum.reduce([np.abs(h - y) for y in (13.0, 26.0, 36.5, 44.8, 55.0)] +
                              [np.where(h < 44.8, np.abs(np.abs(s) - HT_W + 0.35), 9)])
    return dict(edge=np.minimum(lines, np.abs(_ht_sd(s, h))), trim=np.exp(-lines / 0.25))


def build_flanking_towers(b):
    for side, wbase in ((-1, 10), (1, 20)):
        cx = side * HT_X; sc = screen_scale((cx, 30, -0.8))
        b.face("ht_west", (cx, 0, -0.8), (1, 0, 0), (0, 1, 0), (-HT_W - 0.8, 0, HT_W + 0.8, 69.5), _ht_sd, sc, _ht_classify)
        b.face("ht_glass", (cx, 0, -1.0), (1, 0, 0), (0, 1, 0), (-HT_W, 17, HT_W, 56), _ht_glass_sd, sc * 0.85,
               lambda s, h, row, w=wbase: dict(kind=np.full(len(s), GLASS), feat=np.full(len(s), w + (h > 45).astype(int)),
                                               edge=np.abs(_ht_glass_sd(s, h)), relief=np.full(len(s), -0.3)))
    # the south tower's south face (seen from the south-west)
    cx = HT_X; sc = screen_scale((cx + HT_W, 30, 2.4))
    b.face("ht_south", (cx + HT_W, 0, -0.8 + HT_W), (0, 0, 1), (0, 1, 0), (-HT_W - 0.8, 0, HT_W + 0.8, 69.5), _ht_sd, sc, _ht_classify)
    b.face("ht_glass", (cx + HT_W + 0.2, 0, -0.8 + HT_W), (0, 0, 1), (0, 1, 0), (-HT_W, 17, HT_W, 56), _ht_glass_sd, sc * 0.85,
           lambda s, h, row: dict(kind=np.full(len(s), GLASS), feat=np.full(len(s), 30), edge=np.abs(_ht_glass_sd(s, h)),
                                  relief=np.full(len(s), -0.3)))


# ---- the south flank: bays of tall windows between buttresses, gables over the windows ------------------------------
NAVE_HW, EAVE, RIDGE, NAVE_Z0, NAVE_Z1 = 17.0, 27.0, 68.0, 2.0, 84.0
BAYS = [9.0 + 9.4 * k for k in range(9)]            # buttress positions along Z
TOWER_C, TOWER_HW = np.array([24.5, 0.0, 47.0]), 7.0
FLANK_WIN = (4.5, 18.0, 1.75)                       # bottom, springing, half width


def _bay_centres():
    return [(BAYS[k] + BAYS[k + 1]) / 2 for k in range(len(BAYS) - 1) if not (38.5 < (BAYS[k] + BAYS[k + 1]) / 2 < 56)]


def _flank_sd(s, h):
    d = F.sd_box(s, h, (NAVE_Z0 + NAVE_Z1) / 2, EAVE / 2, (NAVE_Z1 - NAVE_Z0) / 2, EAVE / 2)
    ap = arch_apex(FLANK_WIN[1], FLANK_WIN[2])
    for zc in _bay_centres():
        d = np.minimum(d, gable(s, h, zc, EAVE - 2.5, 2.7, EAVE + 5.2))
        d = np.minimum(d, crockets(s, h, (zc - 2.7, EAVE - 2.5), (zc, EAVE + 5.2), step=1.6, r=0.3, side=1.0))
        d = np.minimum(d, crockets(s, h, (zc + 2.7, EAVE - 2.5), (zc, EAVE + 5.2), step=1.6, r=0.3, side=-1.0))
    holes = np.full(np.shape(s), np.inf)
    for zc in _bay_centres(): holes = np.minimum(holes, arch_pointed(s, h, zc, FLANK_WIN[0], FLANK_WIN[1], FLANK_WIN[2]))
    return np.maximum(d, -holes)


def build_flank(b):
    sc = screen_scale((NAVE_HW, 14, 30)) * 1.05
    def cl(s, h, row):
        lines = np.minimum(np.abs(h - EAVE + 0.4), np.abs(h - 3.6))
        for zc in _bay_centres():
            lines = np.minimum(lines, np.abs(arch_pointed(s, h, zc, FLANK_WIN[0], FLANK_WIN[1], FLANK_WIN[2] + 0.45)))
            lines = np.minimum(lines, np.where(h > EAVE - 2.6, np.abs(gable(s, h, zc, EAVE - 2.5, 2.7, EAVE + 5.2) + 0.45), 9))
        return dict(edge=np.minimum(lines, np.abs(_flank_sd(s, h))), trim=np.exp(-lines / 0.28))
    b.face("flank", (NAVE_HW, 0, 0), (0, 0, 1), (0, 1, 0), (NAVE_Z0, 0, NAVE_Z1, EAVE + 6), _flank_sd, sc, cl)
    wins = [(zc, FLANK_WIN[0], FLANK_WIN[1], FLANK_WIN[2], 40 + k) for k, zc in enumerate(_bay_centres())]
    b.face("flank_glass", (NAVE_HW, 0, 0), (0, 0, 1), (0, 1, 0), (NAVE_Z0, FLANK_WIN[0], NAVE_Z1, arch_apex(FLANK_WIN[1], FLANK_WIN[2]) + 0.2),
           lambda s, h: np.minimum.reduce([arch_pointed(s, h, zc, FLANK_WIN[0], FLANK_WIN[1], FLANK_WIN[2]) for zc in _bay_centres()]),
           sc * 0.85, _glass_classify(wins, 2))
    # buttresses: each a slab standing out from the wall, its west side and its south face, with a pinnacle on top
    for k, zb in enumerate(BAYS):
        if 38.5 < zb < 56.5: continue
        depth, hw, top = 2.4, 0.75, EAVE + 2.0
        def bsd(s, h, top=top, hw=hw): return np.minimum(F.sd_box(s, h, 0, top / 2, hw, top / 2), F.sd_polygon(s, h, [(-hw, top - 0.1), (0, top + 1.6), (hw, top - 0.1)]))
        def bcl(s, h, row, top=top): return dict(edge=np.minimum(np.abs(bsd(s, h)), np.minimum(np.abs(h - 9.0), np.abs(h - 18.0))),
                                                  trim=np.exp(-np.minimum(np.abs(h - 9.0), np.abs(h - 18.0)) / 0.25))
        b.face("buttress", (NAVE_HW + depth, 0, zb), (0, 0, 1), (0, 1, 0), (-hw, 0, hw, top + 1.7), bsd, sc, bcl)
        def ssd(s, h, top=top, depth=depth): return F.sd_box(s, h, depth / 2, top / 2 + 0.6, depth / 2, top / 2 - 0.6)
        b.face("buttress_side", (NAVE_HW, 0, zb - hw), (1, 0, 0), (0, 1, 0), (0, 0, depth, top), ssd, sc * 1.1,
               lambda s, h, row, ssd=ssd: dict(edge=np.abs(ssd(s, h))))
        pin(b, (NAVE_HW + depth * 0.6, 0, zb), top + 1.2, top + 8.0, 0.5)


def pin(b, base, y0, y1, hw, name="pinnacle"):
    """a pinnacle standing at `base` (metres), facing the hero camera"""
    c = np.asarray(base, float); e = HERO_EYE.copy(); dvec = e - c; dvec[1] = 0; dvec /= np.linalg.norm(dvec)
    U = np.array([-dvec[2], 0, dvec[0]]); sc = screen_scale((c[0], y0, c[2])) * 0.55
    sd = lambda s, h: pinnacle_sd(s, h, 0, y0, y1, hw)
    b.face(name, (c[0], 0, c[2]), U, (0, 1, 0), (-hw * 2, y0, hw * 2, y1 + hw), sd, sc,
           lambda s, h, row: dict(kind=np.full(len(s), PINNACLE), edge=np.abs(sd(s, h)), trim=np.full(len(s), 0.6)))


# ---- the great roof: a steep slope of glazed tiles in bold chevrons ------------------------------------------------
ROOF_SLOPE = np.array([-NAVE_HW, RIDGE - EAVE, 0.0]) / np.hypot(NAVE_HW, RIDGE - EAVE)
ROOF_LEN = np.hypot(NAVE_HW, RIDGE - EAVE)


def tile_pattern(z, w):
    """the zig-zag: chevron bands along the roof's length, stacked up the slope; 0 gold, 1 green, 2 black, 3 white"""
    period, amp, band = 12.0, 5.5, 3.4
    tri = np.abs(((z / period) % 1.0) - 0.5) * 2                        # 0..1 triangle wave along the roof
    q = (w + amp * tri) / band
    seq = np.array([2, 0, 1, 3, 1, 0])                                  # black gold green white green gold ...
    idx = seq[np.floor(q).astype(int) % len(seq)]
    frac = q - np.floor(q)
    return idx, np.minimum(frac, 1 - frac) * band                       # colour, distance to the band's edge (m)


def build_roof(b):
    sc = screen_scale((10, 45, 35)) * 1.0
    O = np.array([NAVE_HW, EAVE, 0.0])
    def sd(s, h): return F.sd_box(s, h, (NAVE_Z0 + NAVE_Z1) / 2, ROOF_LEN / 2, (NAVE_Z1 - NAVE_Z0) / 2, ROOF_LEN / 2)
    def cl(s, h, row):
        idx, ed = tile_pattern(s, h)
        ridge = np.abs(h - ROOF_LEN); eave = np.abs(h)
        return dict(kind=np.full(len(s), ROOF), tile=idx, edge=np.minimum(ed, np.minimum(ridge, eave)), trim=np.exp(-ridge / 0.5),
                    aux=np.stack([s, h], -1))
    b.face("roof", O, (0, 0, 1), ROOF_SLOPE, (NAVE_Z0, 0, NAVE_Z1, ROOF_LEN), sd, sc, cl, gap=0.0)
    # the roof's west gable end rising behind the front
    def gsd(s, h): return np.maximum(gable(s, h, 0, EAVE, NAVE_HW, RIDGE), 40.0 - h)
    b.face("roof_gable", (0, 0, NAVE_Z0), (1, 0, 0), (0, 1, 0), (-NAVE_HW, 40, NAVE_HW, RIDGE + 0.5), gsd, sc * 0.9,
           lambda s, h, row: dict(edge=np.abs(gsd(s, h))))


# ---- the south tower: four tiers that step in, gables and pinnacles at every setback, then the lace spire ----------
TIERS = [(0.0, 33.0, 7.0), (33.0, 62.0, 6.2), (62.0, 86.0, 5.3)]            # (bottom, top, half width)
OCT = (86.0, 98.0, 4.8)                                                    # the octagon: bottom, top, apothem
SPIRE_DIM = (98.0, 133.0, 4.3)                                             # the spire: base, apex, apothem at base
TIP = 136.4


def _tier_sd(lo, hi, hw, kind):
    def sd(s, h):
        d = F.sd_box(s, h, 0, (lo + hi) / 2, hw, (hi - lo) / 2)
        if kind == 0:   holes = arch_pointed(s, h, 0, 14.5, 25.5, 1.7)
        elif kind == 1: holes = np.minimum(arch_pointed(s, h, -2.2, lo + 3.5, hi - 6.0, 1.0), arch_pointed(s, h, 2.2, lo + 3.5, hi - 6.0, 1.0))
        else:           holes = arch_pointed(s, h, 0, lo + 2.5, hi - 5.6, 1.9)
        # gables over the windows break the tier's top line
        if kind == 1:
            for cx in (-2.2, 2.2): d = np.minimum(d, gable(s, h, cx, hi - 4.0, 1.45, hi + 3.6))
        else: d = np.minimum(d, gable(s, h, 0, hi - 4.0, 2.4, hi + 4.6))
        return np.maximum(d, -holes)
    return sd


def _tier_glass(lo, hi, kind):
    if kind == 0:   return [(0, 14.5, 25.5, 1.7)]
    if kind == 1:   return [(-2.2, lo + 3.5, hi - 6.0, 1.0), (2.2, lo + 3.5, hi - 6.0, 1.0)]
    return [(0, lo + 2.5, hi - 5.6, 1.9)]


def _faces_of_tower():
    """(name, centre offset direction, U) for the west and south faces of the square tiers"""
    return [("tw", np.array([0, 0, -1.0]), np.array([1.0, 0, 0])), ("ts", np.array([1.0, 0, 0]), np.array([0, 0, 1.0]))]


def build_tower(b):
    C = TOWER_C
    for ti, (lo, hi, hw) in enumerate(TIERS):
        for nm, n_, U in _faces_of_tower():
            O = C + n_ * hw; sc = screen_scale(O + np.array([0, (lo + hi) / 2, 0]))
            sd = _tier_sd(lo, hi, hw, ti)
            def cl(s, h, row, lo=lo, hi=hi, hw=hw, sd=sd, ti=ti):
                lines = np.minimum(np.abs(h - lo - 0.6), np.abs(np.abs(s) - hw + 0.5))
                for cx, b0, sp, ww in _tier_glass(lo, hi, ti):
                    lines = np.minimum(lines, np.abs(arch_pointed(s, h, cx, b0, sp, ww + 0.4)))
                return dict(edge=np.minimum(lines, np.abs(sd(s, h))), trim=np.exp(-lines / 0.26))
            b.face("tower%d" % ti, O, U, (0, 1, 0), (-hw, lo, hw, hi + 5), sd, sc, cl)
            wins = [(cx, b0, sp, ww, 60 + 10 * ti + k + (5 if nm == "ts" else 0)) for k, (cx, b0, sp, ww) in enumerate(_tier_glass(lo, hi, ti))]
            b.face("tower_glass", O + n_ * 0.05, U, (0, 1, 0), (-hw, lo, hw, hi), lambda s, h, w=wins: np.minimum.reduce([arch_pointed(s, h, cx, b0, sp, ww) for cx, b0, sp, ww, _ in w]),
                   sc * 0.85, _glass_classify(wins, 1 if ti != 2 else 2))
        # pinnacles at the visible corners of the setback
        for cn in ((-1, -1), (1, -1), (1, 1)):
            base = C + np.array([cn[0] * hw, 0, cn[1] * hw]) * 0.92
            pin(b, base, hi - 1.0, hi + 8.5 - 1.5 * ti, 0.55 - 0.05 * ti)
    # the octagon with its ring of gables, and the spire
    lo, hi, ap = OCT
    for phi in (-45, 0, 45, 90, 135):
        p = np.radians(phi); n_ = np.array([np.sin(p), 0, -np.cos(p)]); U = np.array([np.cos(p), 0, np.sin(p)])
        hw = ap * np.tan(np.pi / 8); O = C + n_ * ap; sc = screen_scale(O + np.array([0, (lo + hi) / 2, 0])) * 0.8
        def osd(s, h, hw=hw): return np.maximum(np.minimum(F.sd_box(s, h, 0, (lo + hi) / 2, hw, (hi - lo) / 2), gable(s, h, 0, hi - 2.2, hw * 0.95, hi + 4.2)),
                                               -arch_pointed(s, h, 0, lo + 2.0, hi - 3.8, hw * 0.5))
        b.face("octagon", O, U, (0, 1, 0), (-hw, lo, hw, hi + 4.5), osd, sc,
               lambda s, h, row, osd=osd, hw=hw: dict(edge=np.abs(osd(s, h)), trim=np.exp(-np.abs(arch_pointed(s, h, 0, lo + 2.0, hi - 3.8, hw * 0.5 + 0.3)) / 0.2)))
    base, apex, ap = SPIRE_DIM
    for phi in (-45, 0, 45, 90, 135):
        p = np.radians(phi); n_ = np.array([np.sin(p), 0, -np.cos(p)]); U = np.array([np.cos(p), 0, np.sin(p)])
        hw0 = ap * np.tan(np.pi / 8)
        O = C + n_ * ap + np.array([0, base, 0]); A = C + np.array([0, apex, 0]); Up = A - O; L = np.linalg.norm(Up); Up /= L
        sc = screen_scale(O + Up * L * 0.4) * 0.5
        def ssd(s, h, L=L, hw0=hw0):
            w = hw0 * (1 - h / L) + 0.05
            d = np.maximum(np.abs(s) - w - 0.25 * np.maximum(np.sin(2 * np.pi * h / 2.1), 0) ** 3, np.maximum(-h, h - L))
            # the lace: a lattice of diamond openings between tiers of solid stone
            tier = (h % 5.6) < 0.9
            da = (0.5 - np.abs(((s + h * 0.55) / 1.05) % 1.0 - 0.5)) * 1.05      # distance to the lattice's bars
            db = (0.5 - np.abs(((s - h * 0.55) / 1.05) % 1.0 - 0.5)) * 1.05
            lace = np.minimum(da, db) - 0.17
            openwork = np.where(tier | (np.abs(s) > w - 0.35), -1.0, lace)
            return np.maximum(d, openwork)
        b.face("spire", O, U, Up, (-hw0 - 0.6, 0, hw0 + 0.6, L), ssd, sc,
               lambda s, h, row, L=L: dict(kind=np.full(len(s), SPIRE), edge=np.full(len(s), 0.0), trim=np.full(len(s), 0.5),
                                          feat=np.floor(h / 5.6).astype(int)))
    # the finial: a cross-flower on the very top
    c = C + np.array([0, apex, 0]); pin(b, c, apex - 0.5, TIP, 0.45, name="finial")


# ---- the square: paving in front of the church, the crowd -----------------------------------------------------------
def build_ground(b):
    sc = screen_scale((5, 0, -8))
    def sd(s, h): return F.sd_box(s, h, 10.0, -6.0, 24.0, 6.0)
    b.face("ground", (0, 0.0, 0), (1, 0, 0), (0, 0, 1), (-14, -12, 34, 0), sd, sc,
           lambda s, h, row: dict(kind=np.full(len(s), GROUND), edge=np.full(len(s), 9.0)), aspect=1.6)


CROWD_EYE = np.array([60.0, 1.9, -68.0])          # the crowd is laid out around the place the ground cameras stand
CROWD_AT = np.array([6.0, 0.0, 26.0])
CROWD_ROWS = [7.5, 11.0, 15.5]   # metres ahead of CROWD_EYE


NEAR_ROW = 4.3                                            # the people right in front of us, built last


def person_sd(s, h, x, H, ln, ph, side):
    """one person seen from behind: head, neck, shoulders and body, and an arm raised with a phone"""
    hd = F.sd_ellipse(s, h, x + ln, H - 0.12, 0.105, 0.125)
    nk = F.sd_box(s, h, x + ln * 0.7, H - 0.3, 0.06, 0.08)
    sh = F.sd_ellipse(s, h, x + ln * 0.3, H - 0.47, 0.25, 0.13)
    body = F.sd_box(s, h, x, (H - 0.5) / 2 - 0.1, 0.235, (H - 0.5) / 2 + 0.1)
    d_ = F.smin(F.smin(hd, nk, 0.05), F.smin(sh, body, 0.08), 0.05)
    if ph:
        ax, ay = x + side * 0.2, H - 0.42; px, py = x + side * 0.33, H + 0.32
        d_ = np.minimum(d_, F.sd_segment(s, h, ax, ay, px, py - 0.08, 0.075, 0.06))
    return d_


RIM_ROWS = 0.0                    # rows nearer than this get a rim of glyphs (none: the rim is the lit backdrop's halo)
CROWD_EM = 8.0                    # on-screen em (px) of the rim glyphs in the ground shots


def build_crowd(b, rows=None, first_index=0, seed=3101, pid0=0):
    """rows of people facing the church.  A person is mostly NOT glyphs: each row is an exact silhouette (rasterised
    once, see crowd_masks) that hides whatever lies behind it, the lit stone and the wet cobbles, so the crowd is a row
    of black cut-outs against the show.  On the nearer rows a thin rim of small, heavy glyphs is typeset just inside the
    outline of heads, shoulders and raised arms, to catch the show's light.  Phones are small bright blocks of glyphs."""
    e = CROWD_EYE.copy(); fwd = CROWD_AT - e; fwd[1] = 0; fwd /= np.linalg.norm(fwd)
    U = np.cross(np.array([0, 1.0, 0]), fwd); U /= np.linalg.norm(U)    # to the right, seen from the camera
    g = np.random.default_rng(seed); pid = pid0
    for ri, d in enumerate(CROWD_ROWS if rows is None else rows, start=first_index):
        c = e + fwd * d; c[1] = 0
        half = d * 0.52 + 1.8
        gap = 1.15 if d < 6 else 0.98 if d < 9 else 0.88 if d < 13 else 0.8   # spaced so every head reads
        n = int(2 * half / gap); xs = np.linspace(-half, half, n) + g.normal(0, 0.1 * gap, n) + (0.5 * gap if (ri % 2) else 0.0)
        hh = 1.58 + 0.20 * g.random(n); lean = g.normal(0, 0.05, n)
        phone = g.random(n) < 0.5; arm_side = np.where(g.random(n) < 0.5, -1, 1)
        people = list(zip(xs, hh, lean, phone, arm_side, range(pid, pid + n))); pid += n
        floor = 0.0
        b.crowd_rows.append(dict(c=c, U=U, fwd=fwd, d=d, half=half, floor=floor, people=people))
        sc = CROWD_EM * d * K / (11.0 * 1100.0)                       # world glyph scale for a small, constant type size
        if d < RIM_ROWS:
            band = 1.0 * 14 * sc / K
            def rim_sd(s, h, people=people, band=band):              # a band inside the outline of head, shoulders, arm
                d_ = np.full(np.shape(s), np.inf); full = np.full(np.shape(s), np.inf)
                for x, H, ln, ph, side, _ in people:
                    if np.all(np.abs(s - x) > 0.6): continue
                    pd = person_sd(s, h, x, H, ln, ph, side); full = np.minimum(full, pd)
                    d_ = np.minimum(d_, np.maximum(pd, (H - 0.56) - h))
                return np.maximum(d_, -(full + band))
            def cl(s, h, row, people=people, rd=d):
                who = np.full(len(s), -1); best = np.full(len(s), np.inf); top = np.zeros(len(s))
                for x, H, ln, ph, side, p in people:
                    near = np.abs(s - x) < 0.6
                    if not near.any(): continue
                    dp = np.where(near, person_sd(s, h, x, H, ln, ph, side), np.inf)
                    bt = dp < best; who = np.where(bt, p, who); best = np.where(bt, dp, best)
                    top = np.where(bt, np.clip((h - (H - 0.62)) / 0.62, 0, 1), top)
                return dict(kind=np.full(len(s), CROWD), feat=who, edge=np.abs(best), aux=np.stack([top, np.full(len(s), rd)], -1))
            b.face("crowd", c, U, (0, 1, 0), (-half, 1.0, half, 2.4), rim_sd, sc, cl, gap=0.0, aspect=0.85)
        # the raised phones: small bright screens held up over the heads
        k_ = 2 if d < 10 else 1
        for x, H, ln, ph, side, p in people:
            if not ph: continue
            free = b.al.peek()[:400]; dense = np.isin(b.m.ch[free], list("#@%&MWBNHQD08$=*"))
            ids = (free[dense][:k_ * k_] if dense.sum() >= k_ * k_ else free[:k_ * k_])
            if len(ids) < k_ * k_: b.counts["phones (starved)"] = 1; continue
            ox = (np.arange(k_ * k_) % k_ - (k_ - 1) / 2) * 0.04; oy = (np.arange(k_ * k_) // k_ - (k_ - 1) / 2) * 0.07
            P = c[None] + U[None] * (x + side * 0.33 + ox)[:, None] + np.stack([0 * ox, H + 0.33 - oy, 0 * ox], -1)
            psc = max(0.07 * K / 14.0, sc * 1.1)
            b.put(ids, "crowd", pos=world(P), u=np.broadcast_to(wvec(U), P.shape), v=np.broadcast_to([0, 1.0, 0], P.shape),
                  scale=psc, kind=PHONE, nrm=(-fwd[0], 0, -fwd[2]), hm=P[:, 1], sl=x, feat=p,
                  aux=np.broadcast_to([1.0, d], (len(ids), 2)), edge=0.0)


@functools.lru_cache(maxsize=1)
def crowd_masks(step=0.015):
    """each crowd row's silhouette rasterised once in its own plane: (signed distance, person id) on a grid of s across
    by h up, in metres.  The scene projects anything behind a row onto its plane and hides it where it lands inside."""
    L = layout(); out = []
    for r in L.crowd_rows:
        ss_ = np.arange(-r["half"] - 0.8, r["half"] + 0.8, step); hs = np.arange(0.0, 2.45, step)
        S_, Hh = np.meshgrid(ss_, hs)
        sd = np.full(S_.shape, 9.0); pid = np.full(S_.shape, -1, np.int64)
        for x, H, ln, ph, side, p in r["people"]:
            j0 = max(int((x - 0.65 - ss_[0]) / step), 0); j1 = min(int((x + 0.65 - ss_[0]) / step) + 1, len(ss_))
            d_ = person_sd(S_[:, j0:j1], Hh[:, j0:j1], x, H, ln, ph, side)
            bt = d_ < sd[:, j0:j1]; sd[:, j0:j1] = np.where(bt, d_, sd[:, j0:j1]); pid[:, j0:j1] = np.where(bt, p, pid[:, j0:j1])
        out.append(dict(s0=ss_[0], step=step, sd=sd.astype(np.float32), pid=pid, c=r["c"], U=r["U"], fwd=r["fwd"], d=r["d"]))
    return out


def build_wet_square(b):
    """the wet cobbles of the square, from the crowd's feet to the church: flat glyphs lying on the ground that catch the
    show's colour.  Set in bands whose type grows with distance, so every band costs about the same."""
    e = CROWD_EYE.copy(); fwd = CROWD_AT - e; fwd[1] = 0; fwd /= np.linalg.norm(fwd)
    U = np.cross(np.array([0, 1.0, 0]), fwd); U /= np.linalg.norm(U)
    O = np.array([e[0], 0.02, e[2]])
    for h0, h1 in ((4.0, 9.0), (9.0, 18.0), (18.0, 36.0), (36.0, 80.0)):
        def sd(s, h, h0=h0, h1=h1):                                    # h: metres ahead of the cameras
            half = h * 0.62 + 3.0
            return np.maximum(np.abs(s) - half, np.maximum(h0 - h, h - h1))
        sc = 1.0 * (h0 + h1) / 2 * K / (11.0 * 1100.0) * 21.0
        b.face("ground", O, U, fwd, (-0.62 * h1 - 3.0, h0, 0.62 * h1 + 3.0, h1), sd, sc,
               lambda s, h, row: dict(kind=np.full(len(s), GROUND), edge=np.full(len(s), 9.0), aux=np.stack([s, h], -1)), aspect=3.6)


# ---- inside: the nave of ribbed vaults the facade reveals when it turns transparent; sparks for the fireworks -------
def build_interior(b):
    sc = screen_scale((0, 15, 30)) * 0.8
    bays = np.arange(6.0, 80.0, 9.4); cols = (-7.5, 7.5)
    for bi, z in enumerate(bays):
        for x in cols:                                                     # clustered piers: three shafts of text
            b.path("pier", b.al.peek(), [(x, 0.2, z), (x, 21.0, z)], (1.0, 0, 0), sc * 2.4, INTERIOR, feat=bi)
        if bi + 1 < len(bays):                                             # ribs: diagonals and the transverse arch
            z2 = bays[bi + 1]
            for (x0, za), (x1, zb) in (((cols[0], z), (cols[1], z2)), ((cols[1], z), (cols[0], z2)), ((cols[0], z), (cols[1], z))):
                tt = np.linspace(0, 1, 24); xs = x0 + (x1 - x0) * tt; zs = za + (zb - za) * tt
                ys = 21.0 + 7.5 * np.sin(np.pi * tt) ** 0.8
                b.path("rib", b.al.peek(), np.stack([xs, ys, zs], -1), (0, 1, 0), sc * 1.5, INTERIOR, feat=bi)
        for x in (-15.5, 15.5):                                            # wall shafts carry the outer vaults
            b.path("pier", b.al.peek(), [(x, 0.2, z), (x, 19.0, z)], (1.0, 0, 0), sc * 1.8, INTERIOR, feat=bi)
            if bi + 1 < len(bays):
                tt = np.linspace(0, 1, 20); xs = x + (np.sign(x) * 7.5 - x) * tt; zs = z + (bays[bi + 1] - z) * tt
                b.path("rib", b.al.peek(), np.stack([xs, 19.0 + 5.0 * np.sin(np.pi * tt) ** 0.8, zs], -1), (0, 1, 0), sc * 1.3, INTERIOR, feat=bi)
    # the ridge rib along the crown of the vault, and the floor: long runs of text up the nave
    b.path("rib", b.al.peek(), [(0.0, 28.4, 6.0), (0.0, 28.4, 80.0)], (0, 1, 0), sc * 1.5, INTERIOR, feat=-1)
    for x in (-3.0, 3.0):
        b.path("floor", b.al.peek(), [(x, 0.05, 3.0), (x, 0.05, 80.0)], (0, 0, 1.0), sc * 1.2, INTERIOR, feat=-2)


SPARK_BURSTS = 7


def build_sparks(b):
    """the fireworks' glyphs wait inside the roof; each burst takes a share"""
    ids = b.al.rest(); n = len(ids)
    if n == 0: return
    burst = np.minimum((np.arange(n) * SPARK_BURSTS) // max(n, 1), SPARK_BURSTS - 1)
    z = NAVE_Z0 + 6 + (NAVE_Z1 - NAVE_Z0 - 12) * F.rand(b.m, 3301)[ids]
    x = (F.rand(b.m, 3302)[ids] - 0.5) * 6.0; y = EAVE + 8 + 20 * F.rand(b.m, 3303)[ids]
    P = np.stack([x, y, z], -1)
    b.put(ids, "sparks", pos=world(P), u=np.broadcast_to([1.0, 0, 0], P.shape), v=np.broadcast_to([0, 1.0, 0], P.shape),
          scale=screen_scale((0, 60, 30)) * 0.9, kind=SPARK, nrm=np.broadcast_to([0, 1.0, 0], P.shape), hm=y, feat=burst, bill=True,
          hidden=True)


@functools.lru_cache(maxsize=1)
def layout():
    m = B.mat(); b = _Builder(m)
    build_west(b); build_flanking_towers(b); build_crowd(b)
    build_flank(b); build_roof(b); build_tower(b)
    build_crowd(b, rows=[NEAR_ROW], first_index=len(CROWD_ROWS), seed=3171, pid0=5000)
    build_wet_square(b)
    build_interior(b); build_sparks(b)
    L = b.L
    L["bill"][L["kind"] == CROWD] = True; L["bill"][L["kind"] == PHONE] = True
    L["hidden"][L["kind"] == INTERIOR] = True
    # build order for the arrival: the portal first, then outward through the front, the towers, the roof, the crowd
    P = metres(L["pos"])
    d = np.hypot(P[:, 0], P[:, 1] - SPRING) + 0.6 * np.maximum(P[:, 2], 0)
    order = np.clip(d / 110.0, 0, 1)
    order[L["kind"] == CROWD] = 0.55 + 0.4 * np.clip(-P[L["kind"] == CROWD, 2] / 60, 0, 1)
    order[L["kind"] == PHONE] = 0.55 + 0.4 * np.clip(-P[L["kind"] == PHONE, 2] / 60, 0, 1)
    out = Layout(pos=L["pos"].astype(np.float32), u=L["u"].astype(np.float32), v=L["v"].astype(np.float32),
                 scale=L["scale"].astype(np.float32), kind=L["kind"], part=L["part"], nrm=L["nrm"], hm=L["hm"], sl=L["sl"],
                 edge=L["edge"], trim=L["trim"], block=L["block"], feat=L["feat"], aux=L["aux"], bill=L["bill"],
                 order=order, names=b.names, tile=L["tile"], hidden=L["hidden"])
    out.counts = b.counts; out.crowd_rows = b.crowd_rows
    return out
