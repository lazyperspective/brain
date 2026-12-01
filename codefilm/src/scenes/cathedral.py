"""scenes/cathedral.py -- 22.5 to 36.5 s, THE CATHEDRAL, the hero.

The tunnel brakes on the organ's first chord.  Its nearest rings stop turning and open at their feet: the lower
quarters straighten into jambs and each ring becomes one of the receding archivolts of a deep Romanesque portal, while
the camera pulls back out of it and swings round into a night square.  Every deeper ring opens outward and streams into
the church as it appears around the portal: the west front with its rose and slim towers, the south flank, the great
roof of glazed chevrons, the south tower and its lace spire, and, pouring out through the door toward us, the crowd.

Then a projection-mapped light show plays on the stone, one movement per bar of the organ:
  bar 13 (24.5)  moonlight settles; the camera cranes up; a projector's test line wipes down the front
  bar 14 (26.5)  scanning light races along every edge (arches, mullions, buttresses, the spire's ribs) on the bass
  bar 15 (28.5)  the masonry falls out of the wall in a cascade, leaving dark voids, and flies back to rebuild
  bar 16 (30.5)  the rose turns into a spinning kaleidoscope and stained glass floods every window; light on the crowd
  bar 17 (32.5)  colour climbs the tower tier by tier with the choir as the camera cranes up the spire;
         (33.5)  on the A chord the stone turns transparent and the vaulted nave inside glows through
  bar 18 (34.5)  FINALE in D major: the whole church blazes, fireworks of glyphs burst over the spire, the camera
                 pushes in toward the rose, and everything settles into a soft glow: final_form(t), B5.
Every element of the show is computed from what each glyph is (cathedral_build.Layout), so light hugs the real
architecture: edges, windows, tracery, courses of stone, tiers of the tower.
"""
import functools, json, os
import numpy as np
from .. import boundaries as B, timeline as TL
from ..engine import fields as F, style as S
from ..engine.state import GlyphState, Camera, Look, blank, mix
from . import cathedral_build as CB

T0, T1, REST = 22.5, 36.5, 36.2
BAR = {n: TL.bar_time(n) for n in range(12, 20)}                 # bar 12 starts at 22.5, bar 18 (finale) at 34.5
C = S.CATHEDRAL
NIGHT_TOP, NIGHT_BOT = np.array([0.007, 0.010, 0.026]), np.array([0.022, 0.026, 0.050])


@functools.lru_cache(maxsize=1)
def _energy():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "plan", "beats.json")
    try: e = json.load(open(p))["energy"]
    except (OSError, KeyError, ValueError): return None
    return {k: np.asarray(v, float) for k, v in e.items()}


def energy(t, band="overall"):
    e = _energy()
    if e is None: return 0.5
    f = t * S.FPS; i = int(np.clip(np.floor(f), 0, len(e[band]) - 2)); w = f - i
    return float(e[band][i] * (1 - w) + e[band][i + 1] * w)


# ================================================================================================================
# the camera: a crane and dolly through key positions (metres), smooth (Catmull-Rom) and held at both ends
# ================================================================================================================
#         time    eye                      target                 focal  aperture
KEYS = [(24.45, (63.0, 1.3, -70.0),     (8.0, 50.0, 31.0),     1140.0, 0.35),
        (26.4,  (61.0, 4.6, -66.0),     (7.0, 52.0, 31.0),     1210.0, 0.35),
        (28.4,  (57.0, 2.2, -66.0),     (5.0, 44.0, 28.0),     1170.0, 0.35),
        (30.4,  (44.0, 2.4, -62.0),     (2.0, 32.0, 6.0),      1220.0, 0.7),
        (32.3,  (22.0, 7.5, -38.0),     (0.3, 23.0, 0.0),      1650.0, 0.8),
        (32.9,  (38.0, 12.0, -52.0),    (18.0, 66.0, 38.0),    1260.0, 0.5),
        (33.35, (50.0, 24.0, -48.0),    (24.5, 112.0, 47.0),   1420.0, 0.4),
        (34.05, (59.0, 2.0, -69.0),     (6.0, 32.0, 30.0),     1120.0, 0.5),
        (34.45, (63.0, 1.3, -70.0),     (9.0, 52.0, 32.0),     1000.0, 0.35),
        (35.05, (62.0, 1.3, -69.5),     (8.0, 50.0, 30.0),     1010.0, 0.35),
        (36.2,  (58.0, 1.3, -68.0),     (5.0, 44.0, 22.0),     1100.0, 0.35)]


def _spline(t):
    ts = np.array([k[0] for k in KEYS]); vals = np.array([np.r_[k[1], k[2], k[3], k[4]] for k in KEYS])
    if t <= ts[0]: return vals[0]
    if t >= ts[-1]: return vals[-1]
    i = int(np.searchsorted(ts, t) - 1); u = (t - ts[i]) / (ts[i + 1] - ts[i])
    def tan(j):                                                    # zero tangents at the ends: the move eases in and out
        if j <= 0 or j >= len(ts) - 1: return 0 * vals[j]
        return (vals[j + 1] - vals[j - 1]) / (ts[j + 1] - ts[j - 1])
    h = ts[i + 1] - ts[i]; u2, u3 = u * u, u * u * u
    return ((2 * u3 - 3 * u2 + 1) * vals[i] + (u3 - 2 * u2 + u) * h * tan(i) + (-2 * u3 + 3 * u2) * vals[i + 1]
            + (u3 - u2) * h * tan(i + 1))


def _cam_from(v):
    return CB.look_from(v[0:3], v[3:6], focal=float(v[6]), aperture=float(v[7]))


def final_camera(t):
    """B5's camera: the front, glowing, the crowd before it; a slow drift so the picture still breathes"""
    v = _spline(KEYS[-1][0]).copy(); d = t - KEYS[-1][0]
    v[0] -= 0.35 * d; v[2] += 0.12 * d
    return _cam_from(v)


def camera(t):
    if t >= KEYS[-1][0]: return final_camera(t)
    if t >= 24.45: return _cam_from(_spline(t))
    return arrival_camera(t)


def arrival_camera(t):
    """the brake and the pull-back: continuous with the tunnel's camera (position and velocity) at 22.5, then out of
    the portal along a widening orbit into the first key"""
    tau = max(t - T0, 0.0); k = KEYS[0]
    P0 = CB.world(np.array([0.0, CB.SPRING, 0.0])); E1 = CB.world(np.array(k[1])); A1 = CB.world(np.array(k[2]))
    d0 = P0[2] - B.T_CAM_Z; d1 = np.linalg.norm(E1 - P0); v0 = B.T_SPEED / d0
    Ta = k[0] - T0
    s = float(F.sss(tau / Ta)); lnd = np.log(d0) + np.log(d1 / d0) * s - v0 * tau * np.exp(-tau / 0.16)
    d = np.exp(lnd)
    # direction from the portal to the eye: straight back down the tunnel's axis, then swinging out to the south-west
    w = float(F.sss((tau - 0.62) / (Ta - 0.62)))
    dir0 = np.array([0.0, 0.0, -1.0]); dir1 = (E1 - P0) / d1
    om = np.arccos(np.clip(dir0 @ dir1, -1, 1)); dirv = (np.sin((1 - w) * om) * dir0 + np.sin(w * om) * dir1) / np.sin(om)
    eye = P0 + dirv * d
    wt = float(F.sss((tau - 0.45) / (Ta - 0.45))); tgt = P0 * (1 - wt) + A1 * wt
    if tau < 1e-9: tgt = P0
    f = B.tunnel_camera(T0).focal * (1 - s) + k[3] * s
    tc = B.tunnel_camera(T0)
    wf = float(F.sss(tau / 0.8))
    focus = tc.focus * (1 - wf) + (np.linalg.norm(P0 - eye) * (1 - wt) + np.linalg.norm(A1 - E1) * wt) * wf
    cam = Camera(eye, tgt, np.array([0.0, 1.0, 0.0]), focal=float(f), focus=float(focus),
                 aperture=float(tc.aperture * (1 - s) + k[4] * s), near=60.0)
    return cam


# ================================================================================================================
# per-glyph constants: the moonlit baseline
# ================================================================================================================
MOON = np.array([0.40, 0.60, -0.69]); MOON /= np.linalg.norm(MOON)           # from the south-west, high
SODIUM = np.array([0.72, 0.18, -0.67]); SODIUM /= np.linalg.norm(SODIUM)     # lamps in the square, south-west, low
TILE_RGB = np.stack([C["tile_a"], C["tile_b"], np.array([0.06, 0.07, 0.09], np.float32), np.array([0.92, 0.93, 0.95], np.float32)])
TILE_W = np.array([0.62, 0.48, 0.10, 0.70])


@functools.lru_cache(maxsize=1)
def _base():
    """the building at rest under the moon: colour, brightness, weight for every glyph (independent of t)"""
    L = CB.layout(); m = B.mat(); n = m.n; k = L.kind
    nl = L.nrm / np.maximum(np.linalg.norm(L.nrm, axis=1, keepdims=True), 1e-9)
    moon = np.clip(nl @ MOON, 0, 1); sod = np.clip(nl @ SODIUM, 0, 1)
    hm = L.hm
    lamp = np.exp(-np.maximum(hm, 0) / 14.0) * (0.45 + 0.55 * sod)               # warm floodlight, dying with height
    sky = 0.28 + 0.12 * np.clip(nl[:, 1], 0, 1)
    cool = C["moon"] * 0.6 + C["stone"] * 0.4; warm = C["sodium"] * 0.6 + C["stone"] * 0.4
    lum = sky + 0.55 * moon + 0.9 * lamp
    col = (cool[None] * (sky + 0.55 * moon)[:, None] + warm[None] * (0.9 * lamp)[:, None]) / np.maximum(lum, 1e-6)[:, None]
    col = col * 0.8 + m.syntax * 0.2
    bright = 0.55 + 0.70 * lum + 0.40 * L.trim
    weight = 0.48 + 0.36 * lum + 0.25 * L.trim
    rim = np.exp(-L.edge / 0.22) * (k <= CB.PINNACLE)                            # a thin bright line on every edge
    bright = bright + 0.22 * rim; weight = weight + 0.14 * rim
    # glass: a dark void, deep blue-black with a breath of its syntax colour
    gl = (k == CB.GLASS) | (k == CB.ROSE)
    col[gl] = np.array([0.10, 0.14, 0.30]) * 0.8 + m.syntax[gl] * 0.2; bright[gl] = 0.22; weight[gl] = 0.0
    # the rose's tracery: spokes, rings and cusps in stone
    rr, ang = L.aux[:, 0], L.aux[:, 1]
    spokes = np.abs(((ang / (2 * np.pi / 12)) % 1.0) - 0.5) * 2 * np.pi / 12 * rr       # distance to a spoke, m (approx)
    rose_tr = (k == CB.ROSE) & ((np.minimum(np.abs(spokes - 0.0), 9) > 0) & ((np.abs(((ang / (2 * np.pi / 12)) % 1.0) - 0.5) > 0.42)
                                | (np.abs(rr - 1.25) < 0.16) | (rr < 0.55) | (np.abs(rr - CB.ROSE_R + 0.2) < 0.22)))
    col[rose_tr] = cool * 0.8 + m.syntax[rose_tr] * 0.2; bright[rose_tr] = 0.85; weight[rose_tr] = 0.5
    tracery = k == CB.TRACERY
    col[tracery] = cool * 0.8 + m.syntax[tracery] * 0.2; bright[tracery] = 0.80; weight[tracery] = 0.45
    # the portal's archivolts are in the porch's shadow; the door is dark oak
    arch = k == CB.ARCH; depth = L.feat.astype(float)
    bright[arch] = 0.95 - 0.07 * depth[arch]; weight[arch] = 0.42; col[arch] = (warm * 0.45 + cool * 0.55) * 0.8 + m.syntax[arch] * 0.2
    door = k == CB.DOOR; bright[door] = 0.35 + 0.35 * L.trim[door]; weight[door] = 0.18 + 0.3 * L.trim[door]
    col[door] = np.array([0.45, 0.34, 0.26]) * 0.8 + m.syntax[door] * 0.2
    # the roof: glazed tiles in chevrons, their own colours even by moonlight
    roof = k == CB.ROOF; ti = np.clip(L.tile, 0, 3)
    col[roof] = TILE_RGB[ti[roof]] * 0.85 + m.syntax[roof] * 0.15
    bright[roof] = (0.85 + 0.35 * moon[roof] + 0.25 * lamp[roof]) * np.where(L.tile[roof] == 2, 0.5, 1.0) + 0.25 * L.trim[roof]
    weight[roof] = TILE_W[ti[roof]]
    # the crowd: black, heavy; the phones: small cold screens
    crowd = k == CB.CROWD; top = L.aux[:, 0]
    rimc = (0.25 + 0.75 * top ** 3) * np.exp(-L.edge / 0.04)
    col[crowd] = np.array([0.018, 0.022, 0.036]) + m.syntax[crowd] * 0.02 + (warm * 0.55)[None] * rimc[crowd][:, None]
    bright[crowd] = 1.0 + 0.4 * rimc[crowd]; weight[crowd] = 1.0
    ph = k == CB.PHONE; col[ph] = C["phone"]; bright[ph] = 1.7; weight[ph] = 0.85
    gr = k == CB.GROUND; col[gr] = (warm * 0.6 + cool * 0.4) * 0.7 + m.syntax[gr] * 0.3; bright[gr] = 0.30; weight[gr] = 0.15
    inside = k == CB.INTERIOR; col[inside] = C["sodium"] * 0.7 + m.syntax[inside] * 0.3; bright[inside] = 1.2; weight[inside] = 0.55
    sp = k == CB.SPARK; col[sp] = C["amber"]; bright[sp] = 1.5; weight[sp] = 0.6
    alpha = np.where(L.hidden, 0.0, 1.0)
    # occlusion parts: each crowd row is its own surface
    # occlusion surfaces: a wall and its own windows, tracery and doors are one surface
    group = {"west_glass": "west", "rose": "west", "door": "west", "archivolt": "west", "ht_glass": "ht_west",
             "ht_south": "ht_west", "flank_glass": "flank", "tower_glass": "tower0", "tower1": "tower0", "tower2": "tower0",
             "octagon": "tower0", "spire": "tower0", "finial": "tower0", "buttress_side": "buttress"}
    remap = np.array([L.names.index(group.get(nm, nm)) if group.get(nm, nm) in L.names else i for i, nm in enumerate(L.names)])
    occ_part = np.where(L.part >= 0, remap[np.maximum(L.part, 0)], L.part); cr = (k == CB.CROWD) | (k == CB.PHONE)
    occ_part[cr] = 1000 + np.round(L.aux[cr, 1] * 10).astype(int)
    solid = (k != CB.SPARK) & (k != CB.INTERIOR) & (k >= 0)
    return dict(col=col.astype(np.float32), bright=bright.astype(np.float32), weight=np.clip(weight, 0, 1).astype(np.float32),
                alpha=alpha.astype(np.float32), occ_part=occ_part, solid=solid, moon=moon, lamp=lamp, rose_tr=rose_tr)


# ================================================================================================================
# occlusion: a coarse z-buffer of the glyphs themselves (the renderer blends overlapping glyphs; a building must hide
# what is behind it).  Generic: any scene with solid surfaces could use it.
# ================================================================================================================
def occlusion(pos, cam, solid, part, cell=8.0, tol=0.02, close=(3, 2)):
    """per-glyph visibility 0..1: a glyph is hidden when, in its screen cell, a glyph of a different surface is nearer
    by more than `tol` (relative depth).  The depth grid is closed with a small minimum filter (that remembers which
    surface each minimum came from) so courses of text with dark joints still hide what is behind them."""
    x, y, z, _ = cam.project(pos)
    nx, ny = int((S.W + 128) / cell) + 1, int((S.H + 128) / cell) + 1
    gx = np.clip(np.floor((x + 64) / cell), 0, nx - 1).astype(np.int64); gy = np.clip(np.floor((y + 64) / cell), 0, ny - 1).astype(np.int64)
    key = gy * nx + gx
    idx = np.nonzero(solid & (z > cam.near))[0]
    zg = np.full(nx * ny, np.inf); pg = np.full(nx * ny, -1)
    if len(idx):
        o = np.lexsort((z[idx], key[idx])); ko = key[idx][o]; first = np.r_[True, ko[1:] != ko[:-1]]
        zg[ko[first]] = z[idx][o][first]; pg[ko[first]] = part[idx][o][first]
    zg, pg = zg.reshape(ny, nx), pg.reshape(ny, nx)
    zf, pf = zg.copy(), pg.copy()
    for dy in range(-(close[0] // 2), close[0] - close[0] // 2):
        for dx in range(-(close[1] // 2), close[1] - close[1] // 2):
            if dx == 0 and dy == 0: continue
            zs = np.roll(np.roll(zg, dy, 0), dx, 1); ps = np.roll(np.roll(pg, dy, 0), dx, 1)
            take = zs < zf; zf = np.where(take, zs, zf); pf = np.where(take, ps, pf)
    zc, pc = zf.ravel()[key], pf.ravel()[key]
    rel = np.where(np.isfinite(zc), (z - zc) / np.maximum(np.where(np.isfinite(zc), zc, 1.0), 1.0), 0.0)
    hidden = F.ss(rel, tol, 2.5 * tol) * (pc != part)
    return (1.0 - hidden).astype(np.float32)


# ================================================================================================================
# the state
# ================================================================================================================
def night_look(t=None, glow=0.0):
    return Look(bg_top=NIGHT_TOP, bg_bottom=NIGHT_BOT, bg_glow=(170.0, 150.0, 320.0, np.array([0.028, 0.034, 0.062])),
                fog=np.array([0.020, 0.024, 0.045]), fog_density=1 / 26000.0, fog_start=7000.0,
                bloom=0.85, bloom_threshold=0.30, bloom_radius=1.6, additive=0.12, occlusion=3.0, vignette=0.32)


def rest(t, cam=None):
    """the cathedral at rest under the moon, seen from camera(t)"""
    m = B.mat(); L = CB.layout(); b = _base(); cam = cam or camera(t)
    st = blank(m, cam, night_look(t))
    st.pos = L.pos.copy(); st.u = L.u.copy(); st.v = L.v.copy(); st.scale = L.scale.copy()
    st.color = b["col"].copy(); st.bright = b["bright"].copy(); st.weight = b["weight"].copy(); st.alpha = b["alpha"].copy()
    st.italic = m.italic.copy()
    # the crowd sways a little, each person in their own time
    cr = (L.kind == CB.CROWD) | (L.kind == CB.PHONE)
    ph = (L.feat[cr] * 0.6180339) % 1.0
    sway = 0.05 * np.sin(2 * np.pi * (0.23 + 0.1 * ph) * t + 6.28 * ph) * np.clip(CB.metres(L.pos[cr])[:, 1] / 1.7, 0, 1)
    U = L.u[cr]; st.pos[cr] = st.pos[cr] + U * (sway * CB.K)[:, None]
    return st


def _billboards(st, L):
    R = st.camera.basis(); bb = L.bill
    st.u[bb] = R[0]; st.v[bb] = R[1]


def finish(st, t, occl=1.0, solid_extra=None):
    """billboards face the camera; sparks streak outward; nothing blocks the lens; the building hides what is behind it"""
    L = CB.layout(); b = _base()
    _billboards(st, L)
    R = st.camera.basis()
    for ii, dv in getattr(st, "_spark_dir", {}).values():
        d = CB.wvec(dv); d = d - R[2][None] * (d @ R[2])[:, None]; d = _unit(d + 1e-6 * R[0][None])
        st.u[ii] = d; st.v[ii] = _unit(np.cross(R[2][None], d))
    dcam = np.linalg.norm(st.pos - st.camera.pos, axis=1)
    crowd = (L.kind == CB.CROWD) | (L.kind == CB.PHONE)
    st.alpha = (st.alpha * np.where(crowd, F.ss(dcam, 500.0, 1300.0), F.ss(dcam, 350.0, 1100.0))).astype(np.float32)
    if occl > 0:
        solid = b["solid"] & (st.alpha > 0.5)
        if solid_extra is not None: solid = solid & solid_extra
        vis = occlusion(st.pos, st.camera, solid, b["occ_part"])
        st.alpha = (st.alpha * (1 - occl + occl * vis)).astype(np.float32)
    return st


def final_form(t):
    """B5: the cathedral at rest after the finale, glowing softly; every glyph accounted for (interior and sparks in
    reserve inside the building).  Valid for t in [35.5, 37.6]."""
    st = rest(t, final_camera(t))
    st = glow_after(st, t)
    _crowd_light(st, 37.0)
    return finish(st, t)


def glow_after(st, t):
    """the afterglow the finale leaves: warm light in every window, a lit rose, gold on the stone's edges"""
    L = CB.layout(); m = B.mat(); k = L.kind
    gl = (k == CB.GLASS) | (k == CB.ROSE)
    hue = (L.feat * 0.37) % 1.0
    glass = F.ramp(hue, (0, 0.33, 0.66, 1.0), [C["amber"], C["ruby"], C["sapphire"], C["amber"]])
    rose_tr = _base()["rose_tr"]; g2 = gl & ~rose_tr
    st.color[g2] = glass[g2] * 0.75 + m.syntax[g2] * 0.25; st.bright[g2] = 1.15; st.weight[g2] = 0.5
    stone = (k <= CB.PINNACLE) & ~gl & (k != CB.TRACERY)
    warm = C["sodium"] * 0.5 + C["stone"] * 0.5
    st.color[stone] = (st.color[stone] * 0.5 + warm * 0.5).astype(np.float32)
    edge = np.exp(-L.edge / 0.3) * (k <= CB.PINNACLE) * (k != CB.GLASS)
    st.color = (st.color * (1 - 0.4 * edge[:, None]) + C["amber"] * 0.4 * edge[:, None]).astype(np.float32)
    st.bright = (st.bright * np.where(stone, 1.18, 1.0) + 0.4 * edge).astype(np.float32)
    return st


# ================================================================================================================
# the arrival: the tunnel becomes the portal, and everything else streams out of it into the church and the square
# ================================================================================================================
@functools.lru_cache(maxsize=1)
def _arrival_plan():
    m = B.mat(); L = CB.layout(); ring_of, ang0, nr = B._tunnel_layout()
    r = ring_of.astype(float); rnd = F.rand(m, 3011)
    # each course of stone is laid as a ribbon: its glyphs leave their ring together, typed on left to right
    key = L.part.astype(np.int64) * 100000 + np.round(L.hm * 3).astype(np.int64)
    _, row = np.unique(key, return_inverse=True)
    lo = np.full(row.max() + 1, np.inf); hi = np.full(row.max() + 1, -np.inf)
    np.minimum.at(lo, row, L.sl); np.maximum.at(hi, row, L.sl)
    along = (L.sl - lo[row]) / np.maximum(hi[row] - lo[row], 1e-6)
    t_dep = 22.74 + 0.0068 * r + 0.07 * along + 0.01 * rnd
    dur = np.full(m.n, 1.05)
    crowd = (L.kind == CB.CROWD) | (L.kind == CB.PHONE)
    rowd = L.aux[:, 1]
    t_dep = np.where(crowd, 23.0 + 0.5 * np.clip((40 - rowd) / 31.5, 0, 1) + 0.12 * along + 0.04 * rnd, t_dep)
    t_dep = np.where(L.kind == CB.ARCH, 99.0, t_dep)
    nw = CB.wvec(L.nrm)
    arch = np.nonzero(L.kind == CB.ARCH)[0]
    return dict(ring=ring_of, ang0=ang0, t_dep=t_dep, dur=dur, nw=nw, reserve=L.hidden.copy(), crowd=crowd, arch=arch, rnd=rnd)


def _ring_now(t, P):
    """the braking tunnel: spin decays and the rings concertina toward the portal; each ring opens outward, a ripple,
    just before its glyphs leave for the church"""
    tau = t - T0; ring = P["ring"]; r = ring.astype(float)
    th = P["ang0"] + CB.ring_spin(ring) * CB.BRAKE_T * (1 - np.exp(-tau / CB.BRAKE_T))
    br = 1 + 0.035 * np.sin(F.TAU * tau * 2 - ring * 0.5) * (1 - F.sss(tau / 0.7))
    inner = 1 - 0.56 * F.sss(tau / 0.8) * (ring >= CB.ARCHIVOLTS)              # the waiting rings draw into the doorway
    opening = 1.5 * F.sss((t - (P["t_dep"] - 0.25)) / 0.4)
    rad = B.T_R * br * inner * (1 + opening)
    z = B.T_Z0 + r * B.T_GAP * (1 - 0.45 * F.sss(tau / 1.1))
    pos = np.stack([B.T_AX[0] + rad * np.cos(th), B.T_AX[1] + rad * np.sin(th), z], -1)
    tang = np.stack([-np.sin(th), np.cos(th), 0 * th], -1); radial = np.stack([np.cos(th), np.sin(th), 0 * th], -1)
    return pos, tang, -radial, radial, th


def _archivolt_now(t, th, w):
    """rings 0..5 straighten into the portal's archivolts; w is each glyph's morph progress"""
    out = {}
    for i in range(CB.ARCHIVOLTS):
        ids, Pm, T, N, sc = CB.archivolt(i)
        q = ((th[ids] - np.pi / 2) % (2 * np.pi)) / (2 * np.pi)
        rr = CB.AV_R0 - CB.AV_DR * i; Lp = 2 * CB.SPRING + np.pi * rr; d = q * Lp
        phi = np.pi - (d - CB.SPRING) / rr; left, right = d < CB.SPRING, d > CB.SPRING + np.pi * rr
        x = np.where(left, -rr, np.where(right, rr, rr * np.cos(phi)))
        y = np.where(left, d, np.where(right, CB.SPRING - (d - CB.SPRING - np.pi * rr), CB.SPRING + rr * np.sin(phi)))
        tx = np.where(left | right, 0.0, np.sin(phi)); ty = np.where(left, 1.0, np.where(right, -1.0, -np.cos(phi)))
        nx = np.where(left, 1.0, np.where(right, -1.0, -np.cos(phi))); ny = np.where(left | right, 0.0, -np.sin(phi))
        Pw = CB.world(np.stack([x, y, np.full(len(ids), CB.AV_DZ * i)], -1))
        out[i] = (ids, Pw, CB.wvec(np.stack([tx, ty, 0 * x], -1)), CB.wvec(np.stack([nx, ny, 0 * x], -1)), sc)
    return out


def arrival(t):
    m = B.mat(); L = CB.layout(); P = _arrival_plan(); tau = t - T0
    a = B.tunnel(t); b = rest(t)
    ring_pos, tang, feet, radial, th = _ring_now(t, P)
    st = b.copy()
    # flight progress for everything that leaves a ring
    p = F.sss((t - P["t_dep"]) / P["dur"])
    A = ring_pos; Bp = b.pos.astype(np.float64); D = np.linalg.norm(Bp - A, axis=1, keepdims=True)
    c1 = A + radial * (0.18 * D) + (Bp - A) * 0.2
    c2 = Bp - L.u.astype(np.float64) * np.minimum(0.3 * D, 450.0)          # each course slides in along itself
    cr = P["crowd"]
    door = CB.world(np.array([0.0, 0.6, -4.0])); toward = CB.wvec(CB.CROWD_AT - CB.CROWD_EYE); toward[1] = 0
    toward = toward / np.linalg.norm(toward)
    c1[cr] = door + (A[cr] - door) * 0.1; c2[cr] = Bp[cr] + toward * (0.35 * D[cr]) + np.array([0, 40.0, 0])
    pp = p[:, None]
    pos = ((1 - pp) ** 3) * A + 3 * ((1 - pp) ** 2) * pp * c1 + 3 * (1 - pp) * pp * pp * c2 + pp ** 3 * Bp
    U = tang * (1 - pp) + b.u * pp; V = feet * (1 - pp) + b.v * pp
    w_c = F.sss((p - 0.1) / 0.6)[:, None]
    w_c[cr] = F.sss(p[cr] / 0.3)[:, None]                                    # people go dark at once
    col = a.color * (1 - w_c) + b.color * w_c
    bright = a.bright * (1 - w_c[:, 0]) + b.bright * w_c[:, 0]
    bright = bright * (1 - 0.55 * np.sin(np.pi * p) ** 2)                   # streams stay quiet; landings read
    waiting = (p <= 0) & ~cr
    bright = np.where(waiting, bright * (1 - 0.6 * F.sss(tau / 0.8)), bright)
    alpha_wait = 1 - 0.8 * F.sss(tau / 0.7) * np.clip((P["ring"] - CB.ARCHIVOLTS) / 25.0, 0.3, 1.0)
    land = np.exp(-np.maximum(t - P["t_dep"] - P["dur"], 0) / 0.15) * F.ss(p, 0.85, 1.0) * ~cr
    bright = bright * (1 + 0.45 * land)
    weight = a.weight * (1 - w_c[:, 0]) + b.weight * w_c[:, 0]
    scale = a.scale * (1 - pp[:, 0]) + b.scale * pp[:, 0]
    alpha = a.alpha * (1 - pp[:, 0]) + b.alpha * pp[:, 0]
    alpha = np.where(waiting, alpha * alpha_wait, alpha)
    # the reserve (the tunnel's far end) goes dark instead of flying
    rv = P["reserve"]; fade = 1 - F.sss((tau - 0.15 - 0.004 * (P["ring"] - P["ring"][rv].min()).clip(0)) / 0.55)
    pos[rv] = A[rv]; U[rv] = tang[rv]; V[rv] = feet[rv]; col[rv] = a.color[rv]; bright[rv] = a.bright[rv]
    weight[rv] = a.weight[rv]; scale[rv] = a.scale[rv]; alpha[rv] = fade[rv]
    # the portal: the nearest rings open at their feet into archivolts
    arc = _archivolt_now(t, th, None)
    for i, (ids, Pw, Tw, Nw, sc) in arc.items():
        w = float(F.sss((tau - 0.04 - 0.05 * i) / 0.6))
        pos[ids] = A[ids] * (1 - w) + Pw * w
        U[ids] = tang[ids] * (1 - w) + Tw * w; V[ids] = feet[ids] * (1 - w) + Nw * w
        wc = float(F.sss((tau - 0.3 - 0.07 * i) / 1.2))
        col[ids] = a.color[ids] * (1 - wc) + b.color[ids] * wc; bright[ids] = a.bright[ids] * (1 - wc) + b.bright[ids] * wc
        weight[ids] = a.weight[ids] * (1 - wc) + b.weight[ids] * wc; scale[ids] = a.scale[ids] * (1 - w) + sc * w
        alpha[ids] = 1.0
    st.pos = pos.astype(np.float32)
    st.u = _unit(U).astype(np.float32); st.v = _unit(V).astype(np.float32)
    st.color = col.astype(np.float32); st.bright = bright.astype(np.float32); st.weight = np.clip(weight, 0, 1).astype(np.float32)
    st.scale = scale.astype(np.float32); st.alpha = np.clip(alpha, 0, 1).astype(np.float32)
    wl = float(F.sss(tau / 1.4)); st.look = a.look.lerp(night_look(t), wl)
    st.camera = camera(t)
    # billboards turn to face the camera only as they land; occlusion only among the landed
    R = st.camera.basis(); bb = L.bill & ~rv
    st.u[bb] = _unit(U[bb] * (1 - pp[bb]) + R[0] * pp[bb]); st.v[bb] = _unit(V[bb] * (1 - pp[bb]) + R[1] * pp[bb])
    landed = (p > 0.985) | np.isin(np.arange(m.n), P["arch"])
    dcam = np.linalg.norm(st.pos - st.camera.pos, axis=1)                    # nothing flies into the lens
    st.alpha = (st.alpha * np.where(landed, 1.0, F.ss(dcam, 300.0, 900.0))).astype(np.float32)
    b_ = _base(); vis = occlusion(st.pos, st.camera, b_["solid"] & landed, b_["occ_part"])
    st.alpha = (st.alpha * vis).astype(np.float32)
    return st


def _unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


# ================================================================================================================
# the light show.  Every layer is light added to the moonlit stone: it changes a glyph's colour, brightness and weight
# (light is heavy), and it is computed from what the glyph is: its edges, its window, its course of stone, its tier.
# ================================================================================================================
GLASS_PAL = np.stack([C["ruby"], C["sapphire"], C["amber"], C["sapphire"], C["emerald"], C["ruby"], C["violet"], C["amber"]])
SHOW_PAL = np.stack([C["amber"], C["ruby"], C["sapphire"], C["emerald"], C["violet"], C["sodium"]])


@functools.lru_cache(maxsize=1)
def _show_consts():
    m = B.mat(); L = CB.layout(); k = L.kind; Pm = CB.metres(L.pos)
    stone = (k == CB.WALL) | (k == CB.TRACERY) | (k == CB.ARCH) | (k == CB.PINNACLE) | (k == CB.SPIRE) | (k == CB.DOOR)
    lines = (np.exp(-L.edge / 0.42) * ((k <= CB.PINNACLE) & (k != CB.GLASS) & (k != CB.ROSE))).astype(float)
    lines[k == CB.SPIRE] = 0.7
    dist = np.linalg.norm(Pm - np.array([0.0, 0.0, 0.0]), axis=1)       # how far along the building from the portal
    tower = (np.abs(Pm[:, 0] - CB.TOWER_C[0]) < 9.5) & (np.abs(Pm[:, 2] - CB.TOWER_C[2]) < 9.5) & (k <= CB.PINNACLE)
    tiers = np.array([0, 33, 62, 86, 98, 104, 110, 116, 122, 128, 140.0])
    tier = np.clip(np.searchsorted(tiers, Pm[:, 1]) - 1, 0, len(tiers) - 2)
    # masonry blocks: which fall, and when (a diagonal cascade across each surface)
    blk = L.block; fall = (k == CB.WALL) & (blk >= 0)
    hb = (blk.astype(np.int64) * 2654435761) % 1000003 / 1000003.0
    falls = fall & (hb > 0.42)
    worder = np.clip((Pm[:, 1] * 0.012 + (Pm[:, 0] - Pm[:, 2] * 0.6 + 40) * 0.006), 0, 1)
    worder = (worder - worder[fall].min()) / max(np.ptp(worder[fall]), 1e-6) if fall.any() else worder
    # glass: a mosaic of panes, each window its own palette offset
    pane = (np.floor(L.sl / 0.62) * 7 + np.floor(L.hm / 0.85) * 13 + L.feat * 5).astype(np.int64)
    ph = (pane * 2654435761) % 1000003 / 1000003.0
    gidx = np.floor(ph * len(GLASS_PAL)).astype(int) % len(GLASS_PAL)
    glass = (k == CB.GLASS) | (k == CB.TRACERY)
    f = np.where(L.feat >= 0, L.feat, 0); nf = f.max() + 1
    lo = np.full(nf, np.inf); hi = np.full(nf, -np.inf); np.minimum.at(lo, f[glass], L.hm[glass]); np.maximum.at(hi, f[glass], L.hm[glass])
    wfill = np.clip((L.hm - lo[f]) / np.maximum(hi[f] - lo[f], 0.5), 0, 1)
    glass = k == CB.GLASS
    return dict(stone=stone, lines=lines, dist=dist, tower=tower, tier=tier, falls=falls, worder=worder, hb=hb, wfill=wfill,
                gidx=gidx, glass=glass, Pm=Pm, ntier=len(tiers) - 1)


def _bass(t):
    """the synth bass in 16ths from 26.5: a sharp pulse every eighth of a second"""
    if t < 26.5: return 0.0
    ph = ((t - 26.5) / 0.125) % 1.0
    return float(np.exp(-ph * 6.0))


def spill(t):
    """the show's light on the square: (colour, strength) for the crowd's rims and the paving"""
    cols, ws = [C["moon"] * 0.4 + C["sodium"] * 0.6], [0.35]
    cols.append(C["projector"]); ws.append(0.6 * F.window(t, 26.5, 28.4, 0.1, 0.3))
    cols.append(C["ruby"] * 0.5 + C["amber"] * 0.5); ws.append(1.0 * F.window(t, 30.5, 32.6, 0.2, 0.3))
    cols.append(C["sapphire"] * 0.4 + C["violet"] * 0.6); ws.append(0.7 * F.window(t, 32.6, 34.4, 0.1, 0.2))
    cols.append(C["amber"] * 0.7 + C["projector"] * 0.3); ws.append(1.5 * F.window(t, 34.5, 35.4, 0.03, 0.8))
    w = np.array(ws); c = (np.array(cols) * w[:, None]).sum(0) / max(w.sum(), 1e-6)
    return c, float(w.sum())


def show(st, t):
    """apply the projection show at time t to a rest state (positions, light)"""
    m = B.mat(); L = CB.layout(); K_ = _show_consts(); k = L.kind; n = m.n
    Lc = np.zeros((n, 3)); Li = np.zeros(n)
    def add(I, col):
        nonlocal Lc, Li
        I = np.asarray(I, float); col = np.asarray(col, float)
        Lc = Lc + I[:, None] * (col if col.ndim == 2 else col[None]); Li = Li + I
    lines, dist = K_["lines"], K_["dist"]
    # the house lights go down for the projection: the stone dims on 26.5 and comes back for the finale
    dark = 0.45 * F.ss(t, 26.42, 26.56) * (1 - F.ss(t, 34.42, 34.56))
    sh = (k <= CB.PINNACLE) | (k == CB.ROOF)
    st.bright = np.where(sh, st.bright * (1 - dark), st.bright).astype(np.float32)
    st.weight = np.where(sh, st.weight * (1 - 0.4 * dark), st.weight).astype(np.float32)
    # ---- bar 13: on the chord the moonlight swells and settles; a candle glow breathes in the windows
    if 24.3 < t < 26.6:
        sw = F.pulse(t, 24.5, 0.04, 0.6)
        add(sw * 0.45 * (k <= CB.PINNACLE) * (0.4 + 0.6 * lines), C["moon"])
        add(F.window(t, 24.6, 26.3, 0.5, 0.3) * 0.55 * (k == CB.GLASS), C["sodium"])
    # ---- bar 13: the projector's test line wipes down the building on the melody's third beat
    if 25.3 < t < 26.2:
        y = 150.0 - (t - 25.45) / 0.6 * 160.0
        add(1.6 * np.exp(-((K_["Pm"][:, 1] - y) / 1.2) ** 2) * (k <= CB.PINNACLE), C["projector"])
    # ---- bar 14: scanning light races along every edge, dashes on the bass's 16ths, launched from the portal
    if 26.35 < t < 30.6:
        u = t - 26.5; v = 75.0
        reached = F.ss(u - dist / v, -0.05, 0.25)
        dash = np.exp(-(((u - dist / v) % 0.125) / 0.03) ** 2) * (u > dist / v - 0.02)
        front = np.exp(-((u - dist / v) / 0.06) ** 2)
        hold = reached * (0.55 + 0.45 * _bass(t)) + 2.0 * front
        env = F.window(t, 26.5, 28.45, 0.06, 0.5)
        kick = F.pulse(t, 26.5, 0.02, 0.25) + F.pulse(t, 27.5, 0.02, 0.25)
        col = np.where((u % 2.0 < 1.0), 1, 0)
        c = C["projector"] if (t < 27.5) else C["projector"] * 0.5 + C["amber"] * 0.5
        add(lines * env * (2.4 * dash + 1.4 * hold + 0.9 * kick * reached), c)
        add(lines * 0.3 * F.window(t, 28.45, 30.4, 0.05, 0.3), C["amber"])          # the outline stays, warm
    # ---- bar 15: the wall is lit as projected masonry; the stones fall out of it and fly back (see _stones)
    if 28.4 < t < 30.7:
        wl = (k == CB.WALL) * F.window(t, 28.5, 30.45, 0.04, 0.3)
        add(wl * (0.32 + 0.35 * F.pulse(t, 28.5, 0.01, 0.35) + 0.25 * F.pulse(t, 29.5, 0.01, 0.3)), C["amber"] * 0.55 + C["sodium"] * 0.45)
    # ---- bar 16: stained glass floods every window, from the bottom up; the rose turns kaleidoscope
    g_on = F.window(t, 30.5, 34.55, 0.02, 0.25)
    if g_on > 0:
        gl = K_["glass"]; wid = L.feat
        start = 30.5 + 0.03 * (wid % 13) + 0.004 * dist
        fill = F.ss((t - start) / 0.5 - K_["wfill"], -0.12, 0.12) * gl          # each window fills from its sill up
        gc = GLASS_PAL[K_["gidx"]]
        add(fill * 2.3 * g_on, gc)
        st.weight[gl] = np.maximum(st.weight[gl], (0.9 * fill * g_on)[gl]).astype(np.float32)
        trc = L.kind == CB.TRACERY                                                # tracery turns to dark lead
        st.bright[trc] = (st.bright[trc] * (1 - 0.6 * g_on)).astype(np.float32)
        add(lines * 0.25 * g_on * F.window(t, 30.5, 32.5, 0.1, 0.3), C["amber"])
    # ---- bar 17: colour climbs the tower tier by tier with the choir
    if 32.4 < t < 34.6:
        tw = K_["tower"]; tier = K_["tier"]; t_on = 32.5 + 0.1 * tier
        on = F.ss(t - t_on, 0.0, 0.08) * tw
        fresh = np.exp(-np.maximum(t - t_on, 0) / 0.25)
        tc = SHOW_PAL[(tier * 2 + 1) % len(SHOW_PAL)]
        env = 1.0 - F.ss(t, 33.45, 33.9) * 0.6
        add(on * (0.35 + 0.9 * fresh) * env * (0.5 + 0.5 * lines + 0.3 * (k == CB.SPIRE)), tc)
        add(on * lines * 1.2 * env, C["projector"] * 0.5 + tc * 0.5)
    # ---- bar 18: the finale, all of it at once, then the afterglow
    fin = F.ss(t, 34.485, 34.505) * (1 - F.ss(t, 35.4, 36.15))
    if fin > 0:
        hit = 1.6 * F.pulse(t, 34.5, 0.005, 0.35) + sum(F.pulse(t, tb, 0.01, 0.3) for tb in (35.0, 35.5))
        stone = K_["stone"]
        wash = np.where(stone, 0.75, 0.0) * fin
        warm = C["amber"] * 0.6 + C["sodium"] * 0.4
        add(wash * (1 + 0.4 * hit), warm)
        add(lines * fin * (1.2 + 0.6 * hit), C["projector"] * 0.6 + C["amber"] * 0.4)
        add(K_["glass"] * fin * 1.5, GLASS_PAL[K_["gidx"]])
        tier = K_["tier"]; add(K_["tower"] * fin * 0.6, SHOW_PAL[(tier + 2) % len(SHOW_PAL)])
        roof = k == CB.ROOF
        glint = np.exp(-((L.sl - (CB.NAVE_Z0 + (t - 34.5) * 70.0)) / 6.0) ** 2) * roof
        add(glint * 2.0 * fin + roof * 0.5 * fin, TILE_RGB[np.clip(L.tile, 0, 3)] * 0.6 + 0.4)
    # ---- combine: light tints the stone, brightens it, and makes it heavier
    a = Li / (Li + 0.55)
    lc = Lc / np.maximum(Li, 1e-6)[:, None]
    lit = Li > 1e-4
    st.color = np.where(lit[:, None], st.color * (1 - a[:, None] * 0.85) + lc * a[:, None] * 0.85 + m.syntax * 0.0, st.color).astype(np.float32)
    st.bright = (st.bright + 1.3 * Li ** 0.8).astype(np.float32)
    st.weight = np.clip(st.weight + 0.6 * a, 0, 1).astype(np.float32)
    _rose(st, t)
    _stones(st, t)
    _crowd_light(st, t)
    _interior(st, t)
    _sparks(st, t)
    return st


def _rose(st, t):
    """the rose window: concentric rings of text that spin alternately (the tunnel again, in miniature) while a
    kaleidoscope of glass colour turns through them; the stone spokes stay where they are"""
    L = CB.layout(); m = B.mat(); idx = np.nonzero(L.kind == CB.ROSE)[0]
    on = F.window(t, 30.5, 32.6, 0.25, 0.4) + F.window(t, 34.5, 35.6, 0.05, 0.6)
    if on <= 0: return
    r, ang0 = L.aux[idx, 0], L.aux[idx, 1]
    ring = np.round(r / (r.max() / 14)).astype(int)
    spin_t = (np.clip(t - 30.5, 0, 2.3) - 0.5 * np.clip(t - 32.0, 0, 0.6) + np.clip(t - 34.5, 0, 1.2)) * 1.4
    ang = ang0 + np.where(ring % 2 == 0, 1.0, -1.0) * spin_t * (0.7 + 0.05 * ring)
    c = CB.world(np.array([CB.ROSE_C[0], CB.ROSE_C[1], 0.3]))
    P = np.stack([c[0] + r * CB.K * np.cos(ang), c[1] - r * CB.K * np.sin(ang), np.full(len(idx), c[2])], -1)
    st.pos[idx] = P
    tang = np.stack([-np.sin(ang), -np.cos(ang), 0 * ang], -1)                    # world: clockwise on screen
    st.u[idx] = -tang; st.v[idx] = np.stack([np.cos(ang), -np.sin(ang), 0 * ang], -1) * -1
    sector = (ang * 6 / np.pi) % 2.0; mirror = np.abs(sector - 1.0)
    q = np.floor(r / CB.ROSE_R * 4 + mirror * 2.5 + (t - 30.5) * 1.2)
    kc = GLASS_PAL[q.astype(int) % len(GLASS_PAL)]
    spoke = np.abs(((ang0 / (2 * np.pi / 12)) % 1.0) - 0.5) > 0.42
    tr = spoke | (np.abs(r - 1.25) < 0.16) | (r < 0.55) | (r > CB.ROSE_R - 0.45)
    w = on * np.where(tr, 0.15, 1.0)
    st.color[idx] = (st.color[idx] * (1 - 0.9 * w[:, None]) + (kc * 0.85 + m.syntax[idx] * 0.15) * 0.9 * w[:, None]).astype(np.float32)
    st.bright[idx] = (st.bright[idx] * (1 - w) + w * (1.25 + 0.35 * mirror)).astype(np.float32)
    st.weight[idx] = np.where(tr, st.weight[idx], 0.35 + 0.4 * w).astype(np.float32)


def _stones(st, t):
    """bar 15: blocks of masonry fall out of the wall in a cascade, leaving dark voids, and fly back to rebuild on 29.5.
    A block is a few glyphs of two courses; it falls and tumbles as one piece."""
    if not (28.45 < t < 30.6): return
    L = CB.layout(); m = B.mat(); K_ = _show_consts(); idx = np.nonzero(K_["falls"])[0]
    o = K_["worder"][idx]; hb = K_["hb"][idx]; bid = L.block[idx]
    t_out = 28.5 + 0.7 * o + 0.05 * hb; t_back = 29.5 + 0.7 * o + 0.05 * hb
    pout = F.ease_in(np.clip((t - t_out) / 0.6, 0, 1), 2.0)
    pin = F.sss(np.clip((t - t_back) / 0.42, 0, 1))
    q = pout * (1 - pin)
    _, inv = np.unique(bid, return_inverse=True)
    cen = np.zeros((inv.max() + 1, 3)); cnt = np.bincount(inv).astype(float)
    for c in range(3): cen[:, c] = np.bincount(inv, st.pos[idx, c]) / cnt
    rel = st.pos[idx] - cen[inv]
    n_ = CB.wvec(L.nrm[idx]); uu = st.u[idx]
    ang = q * (hb - 0.5) * 1.6                                         # the block tips out about its own centre
    rel2 = rel * np.cos(ang)[:, None] + n_ * ((rel * uu).sum(1) * np.sin(ang))[:, None]
    out = (1.6 + 1.6 * hb) * CB.K; drop = (5.0 + 3.0 * hb) * CB.K
    st.pos[idx] = cen[inv] + rel2 + n_ * (out * q)[:, None] + np.array([0, 1.0, 0]) * (drop * q * q)[:, None]
    st.alpha[idx] = (st.alpha[idx] * (1 - 0.8 * F.ss(q, 0.5, 1.0))).astype(np.float32)
    home = np.exp(-np.maximum(t - t_back - 0.42, 0) / 0.12) * (t > t_back + 0.3)
    # the blocks carry the projector's light as they fall; the wall that stays goes dark around the voids
    lit = np.clip(F.ss(t, 28.45, 28.55) * (1 - pin) * np.maximum(F.ss(q, 0.0, 0.15), F.pulse(t, 28.5, 0.01, 0.3)), 0, 1)
    warm = C["amber"] * 0.65 + C["sodium"] * 0.35
    st.color[idx] = (st.color[idx] * (1 - 0.8 * lit[:, None]) + warm * 0.8 * lit[:, None]).astype(np.float32)
    st.bright[idx] = (st.bright[idx] * (1 + 0.5 * lit) + 0.8 * home).astype(np.float32)
    st.weight[idx] = np.clip(st.weight[idx] + 0.5 * lit, 0, 1).astype(np.float32)
    # the stones that stay are lit from the void's edge
    st._moved = np.zeros(m.n, bool); st._moved[idx] = q > 0.05


def _crowd_light(st, t):
    """the crowd is backlit by the church: dark silhouettes, a bright rim along every outline (strongest on heads and
    shoulders), a faint spill of the show's colour on their backs, and phones that take a little of it too"""
    L = CB.layout(); cr = L.kind == CB.CROWD
    col, w = spill(t)
    top = L.aux[cr, 0]; rim = (0.1 + 0.9 * top ** 4) * np.exp(-L.edge[cr] / 0.035)
    a = np.clip(0.35 + 0.45 * w, 0, 1) * rim
    back = np.clip(0.015 + 0.02 * w, 0, 0.06) * (0.4 + 0.6 * top)
    st.color[cr] = (st.color[cr] * (1 - a[:, None]) + col * a[:, None] + col * back[:, None]).astype(np.float32)
    st.bright[cr] = (st.bright[cr] + 0.9 * a * (0.6 + 0.4 * w)).astype(np.float32)
    ph = L.kind == CB.PHONE; tint = np.clip(w * 0.25, 0, 0.5)
    st.color[ph] = (C["phone"] * (1 - tint) + col * tint).astype(np.float32)


def _interior(st, t):
    """bar 17, on the A chord: the stone turns transparent and the vaulted nave inside glows through"""
    on = F.ss(t, 33.5, 33.85) * (1 - F.ss(t, 34.3, 34.49))
    if on <= 0: return
    L = CB.layout(); K_ = _show_consts(); k = L.kind
    inside = np.nonzero(k == CB.INTERIOR)[0]; Pm = K_["Pm"]
    sweep = F.ss(t - 33.5 - Pm[inside, 2] / 160.0, 0.0, 0.25)
    breath = 0.85 + 0.15 * np.sin(F.TAU * 2 * (t - 33.5))
    st.alpha[inside] = (on * sweep).astype(np.float32)
    rib = L.part[inside] == L.names.index("rib") if "rib" in L.names else np.zeros(len(inside), bool)
    st.color[inside] = np.where(rib[:, None], C["amber"] * 0.7 + C["projector"] * 0.3, C["sodium"] * 0.8 + C["amber"] * 0.2).astype(np.float32)
    st.bright[inside] = ((1.9 + 0.5 * rib) * breath).astype(np.float32); st.weight[inside] = 0.9
    shell = (k <= CB.PINNACLE) | (k == CB.ROOF)
    keep = np.maximum(K_["lines"] * 0.8, 0.08)
    st.alpha[shell] = (st.alpha[shell] * (1 - on * (1 - keep[shell]))).astype(np.float32)
    x, y, z, _ = st.camera.project(CB.world(np.array([[0.0, 16.0, 34.0]])))
    lk = Look(**{f: getattr(st.look, f) for f in st.look.__dataclass_fields__})
    lk.bg_glow = (float(x[0]), float(y[0]), 340.0, np.array([0.11, 0.07, 0.025]) * on)
    st.look = lk
    ln = K_["lines"][shell]
    st.bright[shell] = (st.bright[shell] * (1 - 0.3 * on) + on * 2.0 * ln).astype(np.float32)
    st.weight[shell] = np.clip(st.weight[shell] + on * 0.4 * ln, 0, 1).astype(np.float32)
    cyan = C["projector"] * 0.55 + C["sapphire"] * 0.45
    st.color[shell] = (st.color[shell] * (1 - on * 0.75 * ln[:, None]) + cyan * on * 0.75 * ln[:, None]).astype(np.float32)


BURSTS = [(34.5, (30.0, 158.0, 45.0), C["amber"]), (34.5, (-24.0, 122.0, 40.0), C["ruby"]),
          (34.75, (48.0, 126.0, 80.0), C["sapphire"]), (35.0, (6.0, 148.0, 62.0), C["emerald"]),
          (35.0, (-32.0, 100.0, 22.0), C["violet"]), (35.25, (56.0, 104.0, 58.0), C["amber"]),
          (35.5, (-8.0, 128.0, 70.0), C["projector"])]


def _sparks(st, t):
    """the finale's fireworks: each burst rises from the roof as a comet in the beat before, bursts on its hit into a
    sphere of glyphs that drags, droops and fades"""
    if not (33.9 < t < 36.25): return
    L = CB.layout(); m = B.mat(); idx = np.nonzero(L.kind == CB.SPARK)[0]; b = L.feat[idx]
    dirs = F.rand_dir(m, 3021)[idx]; sp = 0.84 + 0.16 * F.rand(m, 3022)[idx] ** 0.5         # a shell, not a ball
    for i, (tb, ctr, col) in enumerate(BURSTS):
        sel = b == i
        if not sel.any(): continue
        ii = idx[sel]; ctr = np.asarray(ctr, float)
        launch = np.array([ctr[0] * 0.6, CB.RIDGE + 2.0, ctr[2] * 0.6 + 10.0])
        dt = t - tb
        if dt < -0.42: continue
        if dt < 0:                                                    # the comet
            u = F.ease_out((dt + 0.42) / 0.42, 2.0)
            head = launch + (ctr - launch) * u
            lag = F.rand(m, 3023)[ii] * 0.22
            ul = np.clip(u - lag, 0, 1); Pm = launch[None] + (ctr - launch)[None] * ul[:, None]
            st.pos[ii] = CB.world(Pm); st.alpha[ii] = (np.exp(-lag * 12) * 0.9).astype(np.float32)
            st.color[ii] = C["sodium"] * 0.5 + 0.5; st.bright[ii] = 1.8; st.weight[ii] = 0.7
            continue
        R = 30.0 * (1 - np.exp(-dt / 0.28)) * sp[sel]
        Pm = ctr[None] + dirs[sel] * R[:, None] - np.array([0, 1.0, 0]) * (2.5 * dt * dt + 1.5 * dt)
        st.pos[ii] = CB.world(Pm)
        fade = 1 - F.ss(dt, 0.35, 0.95)
        st.alpha[ii] = fade.astype(np.float32)
        white = np.exp(-dt / 0.12)
        st.color[ii] = (col * (1 - white) + np.array([1.0, 0.97, 0.9]) * white).astype(np.float32)
        st.bright[ii] = (1.7 + 1.6 * np.exp(-dt / 0.35)).astype(np.float32)
        st.scale[ii] = (L.scale[ii] * 1.9).astype(np.float32)
        st.weight[ii] = (0.85 * np.exp(-dt / 0.6) + 0.1).astype(np.float32)
        st._spark_dir = getattr(st, "_spark_dir", {}); st._spark_dir[i] = (ii, dirs[sel])


def state(t):
    if t < T0 + 1e-9: return B.tunnel(t)
    if t >= REST: return final_form(t)
    if t < 24.9:
        st = arrival(t); _crowd_light(st, t); return st
    st = rest(t)
    st = show(st, t)
    moved = getattr(st, "_moved", None)
    st = finish(st, t, solid_extra=None if moved is None else ~moved)
    w = F.sss((t - 35.6) / (REST - 35.6))
    if w > 0:                                                          # settle into the afterglow, B5
        b5 = final_form(t)
        st = mix(st, b5, float(w)); st.camera = camera(t); st.look = b5.look if w > 0.999 else st.look
    return st
