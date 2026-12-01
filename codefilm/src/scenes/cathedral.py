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
KEYS = [(24.45, (63.0, 0.85, -70.0),     (8.0, 61.5, 31.0),     1140.0, 0.04),   # the square: the church appears
        (25.4,  (61.0, 0.85, -67.0),     (8.0, 57.5, 31.0),     1180.0, 0.04),   # coloured tracing
        (26.45, (22.0, 0.85, -52.0),     (2.0, 23.0, 0.0),      1100.0, 0.04),   # the whale: the west front, held
        (27.25, (22.6, 0.85, -52.4),     (2.2, 23.3, 0.2),      1100.0, 0.04),
        (27.9,  (61.5, 0.85, -67.0),     (11.5, 59.5, 31.0),    1120.0, 0.04),   # the murmuration, the stag
        (28.8,  (74.0, 10.0, -48.0),    (11.0, 46.0, 36.0),    1180.0, 0.3),    # stones fall; crane round to the south
        (29.85, (64.0, 30.0, 4.0),      (6.0, 46.0, 46.0),     1250.0, 0.3),    # the roof
        (30.9,  (24.0, 7.5, -40.0),     (0.3, 23.0, 0.0),      1600.0, 0.8),    # the rose
        (32.15, (12.0, 9.0, -34.0),     (0.3, 22.0, 0.0),      1600.0, 0.8),
        (32.8,  (2.0, 12.0, -27.0),     (0.0, 17.0, 45.0),     950.0, 0.5),     # down the nave
        (33.4,  (3.0, 13.0, -22.0),     (0.0, 18.0, 48.0),     950.0, 0.5),
        (33.95, (38.0, 14.0, -32.0),    (24.5, 84.0, 47.0),    1220.0, 0.4),    # up the tower
        (34.35, (46.0, 24.0, -38.0),    (24.5, 122.0, 47.0),   1300.0, 0.35),
        (34.58, (47.0, 25.0, -40.0),    (24.5, 128.0, 47.0),   1250.0, 0.35),   # the first shell over the spire
        (34.98, (63.0, 0.85, -70.0),     (9.0, 70.0, 32.0),     1000.0, 0.04),   # the finale, wide
        (35.2,  (62.0, 0.85, -69.5),     (8.0, 68.0, 30.0),     1010.0, 0.04),
        (36.2,  (58.0, 1.3, -68.0),     (5.0, 44.0, 22.0),     1100.0, 0.35)]   # B5


def _spline(t):
    ts = np.array([k[0] for k in KEYS]); vals = np.array([np.r_[k[1], k[2], k[3], k[4]] for k in KEYS])
    if t <= ts[0]: return vals[0]
    if t >= ts[-1]: return vals[-1]
    i = int(np.searchsorted(ts, t) - 1); u = (t - ts[i]) / (ts[i + 1] - ts[i])
    def tan(j):                                                    # zero tangents at the ends and at held keys
        if j <= 0 or j >= len(ts) - 1: return 0 * vals[j]
        if min(np.linalg.norm(vals[j, :3] - vals[j - 1, :3]), np.linalg.norm(vals[j, :3] - vals[j + 1, :3])) < 1.5:
            return 0 * vals[j]                                     # a hold: the camera settles and stays (no overshoot)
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
    rimc = 0.5 + 0.5 * top
    col[crowd] = (warm * 0.8)[None] * rimc[crowd][:, None] + m.syntax[crowd] * 0.1
    bright[crowd] = 0.7 + 0.6 * rimc[crowd]; weight[crowd] = 1.0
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
    sw = sway(L.feat[cr], CB.metres(L.pos[cr])[:, 1], t)
    U = L.u[cr]; st.pos[cr] = st.pos[cr] + U * (sw * CB.K)[:, None]
    return st


def sway(pid, h, t):
    """how far (metres, across the row) person `pid` leans at height h and time t"""
    ph = (np.asarray(pid) * 0.6180339) % 1.0
    return 0.03 * np.sin(2 * np.pi * (0.23 + 0.1 * ph) * t + 6.28 * ph) * np.clip(np.asarray(h) / 1.7, 0, 1)


def crowd_hide(pos, cam, t):
    """the crowd as black cut-outs: per glyph, how much of it the people in front hide.  Each glyph's line of sight is
    intersected with every crowd row's plane between it and the camera, and looked up in that row's silhouette
    (cathedral_build.crowd_masks), with each person's sway.  Anything behind a person, stone, cobbles, a further row,
    disappears, so heads and shoulders cut crisp black shapes into the lit church."""
    C_ = np.asarray(cam.pos, float); P = np.asarray(pos, float); D = P - C_
    vis = np.ones(len(P)); halo = np.zeros(len(P))
    for r in CB.crowd_masks():
        n = CB.wvec(r["fwd"]); cw = CB.world(r["c"]); Uw = CB.wvec(r["U"])
        den = D @ n; num = (cw - C_) @ n
        lam = np.where(np.abs(den) > 1e-6, num / np.where(np.abs(den) > 1e-6, den, 1.0), -1.0)
        ok = (lam > 0) & (lam < 0.999)
        if not ok.any(): continue
        idx = np.nonzero(ok)[0]; X = C_ + lam[idx, None] * D[idx]
        sx = (X - cw) @ Uw / CB.K; hy = (CB.YG - X[:, 1]) / CB.K
        sd, pidg, s0, st_ = r["sd"], r["pid"], r["s0"], r["step"]
        def look(sv, hv, grid, fill):
            j = np.round((sv - s0) / st_).astype(np.int64); i = np.round(hv / st_).astype(np.int64)
            inb = (j >= 0) & (j < grid.shape[1]) & (i >= 0) & (i < grid.shape[0])
            out = np.full(len(sv), fill, grid.dtype); out[inb] = grid[i[inb], j[inb]]; return out
        who = look(sx, hy, pidg, -1)
        sx2 = sx - np.where(who >= 0, sway(who, hy, t), 0.0)
        d_ = look(sx2, hy, sd, 9.0)
        vis[idx] *= np.clip(0.5 + d_ / 0.02, 0, 1)                        # hidden inside, a soft edge 2 cm wide
        w = 11.0 * r["d"] / 1100.0                                        # about 11 px on screen in the ground shots
        halo[idx] = np.maximum(halo[idx], np.exp(-np.maximum(d_, 0) / w) * (d_ > 0))
    return vis, halo * vis


def apply_crowd(st, t, weight=1.0):
    """cut the crowd out of the picture, and light the backdrop's edge around every head and shoulder: the rim"""
    L = CB.layout()
    fwd = CB.CROWD_AT - CB.CROWD_EYE; fwd[1] = 0; fwd /= np.linalg.norm(fwd)  # we stand behind the crowd, or not at all
    ahead = float((CB.metres(np.asarray(st.camera.pos)[None])[0] - CB.CROWD_EYE) @ fwd)
    weight = weight * float(F.ss(CB.NEAR_ROW - ahead, 1.5, 3.0))
    ph = L.kind == CB.PHONE
    st.alpha[ph] = (st.alpha[ph] * weight).astype(np.float32)
    if weight <= 0: return st
    vis, halo = crowd_hide(st.pos, st.camera, t)
    halo = halo * ((L.kind != CB.PHONE) & (L.kind != CB.SPARK))
    col, w = spill(t); w_ = np.clip(0.6 + 0.3 * w, 0, 1.2)
    sat = col - col.min(); sat = sat / max(sat.max(), 1e-6) * 0.7 + 0.3       # the rim takes the show's hue, saturated
    hc = (halo * weight * w_)[:, None]
    st.color = (st.color * (1 - 0.7 * hc) + sat * 0.7 * hc).astype(np.float32)
    st.bright = (st.bright * (1 + 0.9 * hc[:, 0]) + 0.3 * hc[:, 0]).astype(np.float32)
    st.weight = np.clip(st.weight + 0.6 * hc[:, 0], 0, 1).astype(np.float32)
    st.alpha = (st.alpha * (1 - weight + weight * vis)).astype(np.float32)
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
    gr = L.kind == CB.GROUND                                                 # only the distant cobbles glint
    st.alpha = np.where(gr, st.alpha * F.ss(dcam, 1500.0, 3200.0), st.alpha).astype(np.float32)
    crowd = (L.kind == CB.CROWD) | (L.kind == CB.PHONE)
    st.alpha = (st.alpha * np.where(crowd, F.ss(dcam, 140.0, 300.0), F.ss(dcam, 350.0, 1100.0))).astype(np.float32)
    if occl > 0:
        solid = b["solid"] & (st.alpha > 0.5)
        if solid_extra is not None: solid = solid & solid_extra
        vis = occlusion(st.pos, st.camera, solid, b["occ_part"])
        st.alpha = (st.alpha * (1 - occl + occl * vis)).astype(np.float32)
    apply_crowd(st, t)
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
    """one motion: the tunnel draws back into the doorway, and the church blooms out of the door, the stone nearest
    the portal first, the crowd pouring out toward us, the spire last"""
    m = B.mat(); L = CB.layout(); ring_of, ang0, nr = B._tunnel_layout(); rnd = F.rand(m, 3011)
    crowd = (L.kind == CB.CROWD) | (L.kind == CB.PHONE)
    t_dep = 23.0 + 0.9 * L.order + 0.03 * rnd
    t_dep = np.where(L.kind == CB.ARCH, 99.0, t_dep)
    dur = np.where(crowd, 0.75, 0.62)
    nw = CB.wvec(L.nrm)
    arch = np.nonzero(L.kind == CB.ARCH)[0]
    return dict(ring=ring_of, ang0=ang0, t_dep=t_dep, dur=dur, nw=nw, reserve=L.hidden.copy(), crowd=crowd, arch=arch, rnd=rnd)


def _ring_now(t, P):
    """the braking tunnel: the spin decays and every ring behind the portal draws in to the doorway's size, so the
    tunnel carries on through the door like a nave"""
    tau = t - T0; ring = P["ring"]; r = ring.astype(float)
    th = P["ang0"] + CB.ring_spin(ring) * CB.BRAKE_T * (1 - np.exp(-tau / CB.BRAKE_T))
    br = 1 + 0.035 * np.sin(F.TAU * tau * 2 - ring * 0.5) * (1 - F.sss(tau / 0.7))
    inner = 1 - 0.56 * F.sss(tau / 0.8) * (ring >= CB.ARCHIVOLTS)
    rad = B.T_R * br * inner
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
    c1 = A + (Bp - A) / 3.0; c2 = A + (Bp - A) * (2.0 / 3.0)                # straight out of the door: a clean bloom
    cr = P["crowd"]
    door = CB.world(np.array([0.0, 0.8, -3.0]))
    c1[cr] = door; c2[cr] = Bp[cr] + np.array([0, -30.0, 0])
    pp = p[:, None]
    pos = ((1 - pp) ** 3) * A + 3 * ((1 - pp) ** 2) * pp * c1 + 3 * (1 - pp) * pp * pp * c2 + pp ** 3 * Bp
    U = tang * (1 - pp) + b.u * pp; V = feet * (1 - pp) + b.v * pp
    w_c = F.sss((p - 0.1) / 0.6)[:, None]
    w_c[cr] = F.sss(p[cr] / 0.3)[:, None]                                    # people go dark at once
    col = a.color * (1 - w_c) + b.color * w_c
    bright = a.bright * (1 - w_c[:, 0]) + b.bright * w_c[:, 0]
    bright = bright * (1 - 0.7 * np.sin(np.pi * p) ** 2)                    # streams stay quiet; landings read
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
    wc = float(F.ss(t, 24.0, 24.6))                                          # the crowd's cut-outs arrive with the crowd
    if wc > 0: apply_crowd(st, t, wc)
    return st


def _unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


# ================================================================================================================
# the light show.  Every layer is light added to the moonlit stone: it changes a glyph's colour, brightness and weight
# (light is heavy), and it is computed from what the glyph is: its edges, its window, its course of stone, its tier.
# ================================================================================================================
GLASS_PAL = np.stack([C["ruby"], C["sapphire"], C["amber"], C["sapphire"], C["emerald"], C["ruby"], C["violet"], C["amber"]])
SHOW_PAL = np.stack([C["amber"], C["ruby"], C["sapphire"], C["emerald"], C["violet"], C["sodium"]])
CYAN, MAGENTA = S.THEME["op"], np.array([1.0, 0.28, 0.78], np.float32)
MANDALA_PAL = np.stack([S.ABSTRACT[c] for c in ("kw", "op", "num", "self", "str", "deco")])

# the running order (seconds; bars start on 24.5, 26.5, 28.5, 30.5, 32.5, 34.5)
T_TRACE, T_WHALE, T_STAG, T_STONES, T_ROOF, T_GLASS, T_XRAY, T_CLIMB, T_FINALE = 25.3, 26.5, 27.5, 28.5, 29.5, 30.5, 32.5, 33.5, 34.5

# the projector: the imagery is mapped onto the stone from the crowd's corner of the square, as real shows are
PROJ_EYE, PROJ_AT, PROJ_F = np.array([60.0, 2.0, -68.0]), np.array([10.0, 46.0, 30.0]), 1120.0


@functools.lru_cache(maxsize=1)
def _show_consts():
    m = B.mat(); L = CB.layout(); k = L.kind; Pm = CB.metres(L.pos)
    stone = (k == CB.WALL) | (k == CB.TRACERY) | (k == CB.ARCH) | (k == CB.PINNACLE) | (k == CB.SPIRE) | (k == CB.DOOR)
    lines = (np.exp(-L.edge / 0.42) * ((k <= CB.PINNACLE) & (k != CB.GLASS) & (k != CB.ROSE))).astype(float)
    lines[k == CB.SPIRE] = 0.7
    dist = np.linalg.norm(Pm, axis=1)                                   # how far along the building from the portal
    tower = (np.abs(Pm[:, 0] - CB.TOWER_C[0]) < 9.5) & (np.abs(Pm[:, 2] - CB.TOWER_C[2]) < 9.5) & (k <= CB.PINNACLE)
    tiers = np.array([0, 33, 62, 86, 98, 104, 110, 116, 122, 128, 140.0])
    tier = np.clip(np.searchsorted(tiers, Pm[:, 1]) - 1, 0, len(tiers) - 2)
    # the tracing's three systems: the stone's edges (cyan), the windows and their tracery (magenta), and everything
    # that climbs, the towers, pinnacles, spire and the roof's crest and chevrons (gold)
    climbs = tower | (k == CB.PINNACLE) | (k == CB.SPIRE) | (np.abs(Pm[:, 0] - CB.HT_X * np.sign(Pm[:, 0])) < CB.HT_W + 0.9) & (Pm[:, 2] < 6)
    sys_gold = np.where(climbs & (k <= CB.PINNACLE), lines, 0.0) + np.where(k == CB.ROOF, np.exp(-L.edge / 0.3), 0.0)
    sys_mag = np.where((k == CB.GLASS) | (k == CB.TRACERY), np.exp(-L.edge / 0.22), 0.0)
    sys_cyan = np.where(~climbs & (k <= CB.PINNACLE) & (k != CB.GLASS) & (k != CB.TRACERY), lines, 0.0)
    # masonry blocks: which fall, and when (a diagonal cascade across each surface)
    blk = L.block; fall = (k == CB.WALL) & (blk >= 0)
    hb = (blk.astype(np.int64) * 2654435761) % 1000003 / 1000003.0
    falls = fall & (hb > 0.42)
    worder = np.clip((Pm[:, 1] * 0.012 + (Pm[:, 0] - Pm[:, 2] * 0.6 + 40) * 0.006), 0, 1)
    worder = (worder - worder[fall].min()) / max(np.ptp(worder[fall]), 1e-6) if fall.any() else worder
    # glass: a mosaic of panes, each window its own palette offset, filling from its sill
    pane = (np.floor(L.sl / 0.62) * 7 + np.floor(L.hm / 0.85) * 13 + L.feat * 5).astype(np.int64)
    ph = (pane * 2654435761) % 1000003 / 1000003.0
    gidx = np.floor(ph * len(GLASS_PAL)).astype(int) % len(GLASS_PAL)
    glass = (k == CB.GLASS) | (k == CB.TRACERY)
    f = np.where(L.feat >= 0, L.feat, 0); nf = f.max() + 1
    lo = np.full(nf, np.inf); hi = np.full(nf, -np.inf); np.minimum.at(lo, f[glass], L.hm[glass]); np.maximum.at(hi, f[glass], L.hm[glass])
    wfill = np.clip((L.hm - lo[f]) / np.maximum(hi[f] - lo[f], 0.5), 0, 1)
    glass = k == CB.GLASS
    # the screen: every surface of the building a projector can reach, and each glyph's place in the projector's image
    screen = (k <= CB.PINNACLE) | (k == CB.ROOF)
    pc = CB.look_from(PROJ_EYE, PROJ_AT, focal=PROJ_F); px, py, _, _ = pc.project(L.pos)
    # the west front, for the mandala round the rose
    front = (np.abs(Pm[:, 2]) < 3.5) & (np.abs(Pm[:, 0]) < 19.5) & screen & (k != CB.GLASS) & (k != CB.ROSE)
    return dict(stone=stone, lines=lines, dist=dist, tower=tower, tier=tier, falls=falls, worder=worder, hb=hb, wfill=wfill,
                gidx=gidx, glass=glass, Pm=Pm, ntier=len(tiers) - 1, sys_gold=sys_gold, sys_mag=sys_mag, sys_cyan=sys_cyan,
                screen=screen, px=px, py=py, front=front)


def _bass(t):
    """the synth bass in 16ths from 26.5 (before it, the same grid): a sharp pulse every eighth of a second"""
    ph = ((t - 26.5) / 0.125) % 1.0
    return float(np.exp(-ph * 6.0))


SPILL = [(24.3, 25.3, C["moon"] * 0.5 + C["sodium"] * 0.5, 0.5), (25.3, 26.5, CYAN * 0.5 + MAGENTA * 0.3 + C["amber"] * 0.2, 0.9),
         (26.5, 27.5, S.DEEP["swell"], 1.0), (27.5, 28.5, S.MENAGERIE["ember"], 1.1), (28.5, 29.5, C["amber"], 1.0),
         (29.5, 30.5, C["tile_a"] * 0.6 + C["tile_b"] * 0.4, 1.0), (30.5, 32.5, C["ruby"] * 0.5 + C["amber"] * 0.3 + C["sapphire"] * 0.2, 1.2),
         (32.5, 33.5, CYAN * 0.6 + C["amber"] * 0.4, 0.9), (33.5, 34.5, C["violet"] * 0.5 + C["sapphire"] * 0.5, 1.0),
         (34.5, 35.7, C["amber"] * 0.7 + C["projector"] * 0.3, 1.6)]


def spill(t):
    """the show's light on the square: (colour, strength) for the crowd's rims, backs and phones"""
    cols, ws = [C["moon"] * 0.4 + C["sodium"] * 0.6], [0.3]
    for t0, t1, c, w in SPILL:
        cols.append(c); ws.append(w * F.window(t, t0, t1, 0.08, 0.15))
    w = np.array(ws); c = (np.array(cols) * w[:, None]).sum(0) / max(w.sum(), 1e-6)
    return c, float(w.sum())


# ---- projected imagery: the film's own pictures, mapped across the stone -------------------------------------------
def _bez(P, s):
    P = np.asarray(P, float); s = float(np.clip(s, 0, 1))
    pt = ((1 - s) ** 3) * P[0] + 3 * ((1 - s) ** 2) * s * P[1] + 3 * (1 - s) * s * s * P[2] + s ** 3 * P[3]
    d = 3 * ((1 - s) ** 2) * (P[1] - P[0]) + 6 * (1 - s) * s * (P[2] - P[1]) + 3 * s * s * (P[3] - P[2])
    return pt, d / max(np.linalg.norm(d), 1e-9)


@functools.lru_cache(maxsize=1)
def _whale_screen():
    """the whale is mapped from where the audience stands at 26.95, so it is undistorted in the shot"""
    x, y, _, _ = camera(26.95).project(CB.layout().pos); return x, y


WHALE_PATH = [(520.0, 745.0), (550.0, 740.0), (580.0, 728.0), (615.0, 708.0)]      # in the shot's own image
WHALE_BODY = np.array([(0.50, 0.0), (0.47, -0.045), (0.38, -0.085), (0.22, -0.11), (0.05, -0.115), (-0.10, -0.10),
                       (-0.18, -0.085), (-0.21, -0.118), (-0.235, -0.085), (-0.30, -0.055), (-0.38, -0.02), (-0.41, -0.01),
                       (-0.41, 0.012), (-0.30, 0.04), (-0.15, 0.075), (0.0, 0.10), (0.15, 0.115), (0.30, 0.105),
                       (0.42, 0.07), (0.48, 0.035)])
WHALE_FLUKE = np.array([(-0.39, -0.01), (-0.47, -0.13), (-0.53, -0.145), (-0.49, -0.07), (-0.455, 0.0), (-0.49, 0.07),
                        (-0.53, 0.145), (-0.47, 0.13), (-0.39, 0.01)])


def _whale(t, x, y):
    """the humpback of the deep, projected across the front, the flank and onto the tower: a classic side profile in
    near-white (long pectoral fin angled down, a clear fluke, a hard belly line with throat pleats, an eye) cut out by a
    dark gap, over a dim deep-blue sea with fine caustics.  Returns (intensity, colour, darkness) per glyph."""
    tau = t - 26.45; s = float(np.clip(tau / 1.05, 0, 1))
    c, hd = _bez(WHALE_PATH, s)
    Lw = 610.0
    dx, dy = x - c[0], y - c[1]
    a = (dx * hd[0] + dy * hd[1]) / Lw; q = (-dx * hd[1] + dy * hd[0]) / Lw
    ph = F.TAU * 1.3 * tau
    q2 = q - 0.035 * np.sin(ph - 3.0 * a) * (np.clip(-a, 0, 0.55) / 0.55) ** 2     # the tail stock beats
    tail = 0.035 * np.sin(ph - 1.65)
    body = F.sd_polygon(a, q2, WHALE_BODY)
    fl = F.sd_polygon(a, q2 - tail, WHALE_FLUKE)
    flap = 0.06 * np.sin(ph * 0.8)
    fin = F.sd_segment(a, q2, 0.25, 0.085, -0.02, 0.33 + flap, 0.035, 0.012)
    sd = np.minimum(np.minimum(body, fl), fin) * Lw                     # px in the projector's image
    inside = (sd < 0).astype(float)
    gap = ((sd >= 0) & (sd < 12.0)).astype(float)                       # the dark gap around it
    belly = (q2 > 0.02 + 0.04 * np.clip(-a, 0, 1)) & (a > -0.2)
    pleats = belly & (a > 0.06) & (a < 0.46) & (np.abs(((q2 * Lw) % 13.0) - 6.5) < 1.6)
    eye = F.sd_circle(a, q2, 0.37, 0.0, 0.011) < 0
    mouth = F.sd_segment(a, q2, 0.50, 0.0, 0.33, 0.04, 0.004, 0.004) < 0
    caus = F.ss(0.65, 0.95, 0.5 + 0.5 * np.sin(x / 28.0 + 2.0 * np.sin(y / 44.0 + 1.9 * t) + 2.6 * t)) \
        * (0.5 + 0.5 * np.sin(y / 37.0 - 1.3 * np.sin(x / 53.0 - t)))
    sea_c = np.array([0.08, 0.28, 0.95]) * (1 - caus[:, None]) + np.array([0.45, 0.85, 1.0]) * caus[:, None]
    sea_i = 0.75 + 0.45 * caus
    dark_marks = (pleats | eye | mouth) & (inside > 0)
    whale_c = np.where(belly[:, None], np.array([1.0, 1.0, 1.0]), np.array([0.82, 0.93, 1.0]))
    col = np.where((inside > 0)[:, None], whale_c, sea_c)
    I = np.where(inside > 0, np.where(dark_marks, 0.25, 2.6), sea_i * (1 - gap))
    dark = np.maximum(gap, dark_marks.astype(float))
    return I, col, dark


def _stag(t, x, y):
    """a sunset across the stone; a murmuration of dark birds wheels over it and settles into the stag on 28.0,
    its antlers lit like branching code"""
    tau = t - 27.45
    sky = F.ramp(np.clip(y / 1300.0, 0, 1), (0.0, 0.3, 0.62, 1.0),
                 [np.array([0.95, 0.12, 0.62]), np.array([1.0, 0.25, 0.35]), np.array([1.0, 0.48, 0.08]), np.array([1.0, 0.72, 0.15])])
    d = np.full(len(x), np.inf)
    for i in range(3):
        cx = 360 + 170 * np.sin(1.4 * tau + 2.1 * i) + 90 * np.sin(0.7 * tau + i)
        cy = 720 + 150 * np.sin(1.9 * tau + 1.3 * i)
        ang = 0.6 * np.sin(1.1 * tau + i); xr, yr = F.rotate(x, y, cx, cy, ang)
        d = np.minimum(d, F.sd_ellipse(xr, yr, 0, 0, 230 - 40 * i, 95 + 20 * i))
    d = d + 38 * F.noise(np.stack([x, y, 0 * x], -1), t, scale=90, speed=1.4, seed=3301)
    stag = B._stag_cache(); sx = (x - 330.0) / 0.6 + 560.0; sy = (y - 760.0) / 0.6 + 660.0
    ds = stag(sx, sy) * 0.6
    w = F.sss((t - 27.92) / 0.32)
    dm = d * (1 - w) + ds * w
    dark = F.coverage(dm, 4.0) * 0.97
    antler = w * F.ss(t, 28.0, 28.3) * (sy < 420) * F.coverage(ds - 6.0, 3.0)
    gold = np.array([1.0, 0.78, 0.25])
    col = sky * (1 - antler[:, None]) + gold * antler[:, None]
    I = 1.45 * (1 - dark) + 3.0 * antler
    dark = dark * (1 - antler)
    return I, col, dark


def _mandala(t, Pm):
    """bar 16: the abstraction's mandala, locked to the rose, blooming across the west front"""
    tau = t - T_GLASS
    dx, dy = Pm[:, 0] - CB.ROSE_C[0], Pm[:, 1] - CB.ROSE_C[1]; r = np.hypot(dx, dy); th = np.arctan2(dy, dx)
    rr = r / CB.ROSE_R; reach = 5.0 + 24.0 * F.sss(tau / 0.75)
    pet = 0.5 + 0.5 * np.cos(8 * (th - 0.45 * tau)); pet2 = 0.5 + 0.5 * np.cos(16 * (th + 0.3 * tau))
    rings = 0.5 + 0.5 * np.cos(F.TAU * (rr * 1.25 - 0.8 * tau))
    v = F.ss(0.5, 0.95, 0.45 * pet + 0.2 * pet2 + 0.45 * rings) * (r > CB.ROSE_R + 0.5) * F.ss(reach - r, 0.0, 2.5)
    ci = np.floor(rr * 1.25 - 0.8 * tau).astype(int) % len(MANDALA_PAL)
    return v, MANDALA_PAL[ci]


def show(st, t):
    """apply the projection show at time t to a rest state (positions, light)"""
    m = B.mat(); L = CB.layout(); K_ = _show_consts(); k = L.kind; n = m.n
    Lc = np.zeros((n, 3)); Li = np.zeros(n)
    def add(I, col):
        nonlocal Lc, Li
        I = np.asarray(I, float); col = np.asarray(col, float)
        Lc = Lc + I[:, None] * (col if col.ndim == 2 else col[None]); Li = Li + I
    lines, dist, scr = K_["lines"], K_["dist"], K_["screen"]
    # the house lights go down for the projection on 25.3 and come back for the finale
    dark = 0.5 * F.ss(t, 25.2, 25.35) * (1 - F.ss(t, 34.42, 34.56))
    sh = (k <= CB.PINNACLE) | (k == CB.ROOF)
    st.bright = np.where(sh, st.bright * (1 - dark), st.bright).astype(np.float32)
    st.weight = np.where(sh, st.weight * (1 - 0.4 * dark), st.weight).astype(np.float32)
    # ---- 24.5: on the chord the moonlight swells and settles; a candle glow breathes in the windows
    if 24.3 < t < 25.6:
        add(F.pulse(t, 24.5, 0.04, 0.5) * 0.45 * (k <= CB.PINNACLE) * (0.4 + 0.6 * lines), C["moon"])
        add(F.window(t, 24.6, 25.3, 0.3, 0.2) * 0.55 * (k == CB.GLASS), C["sodium"])
    # ---- 25.3: coloured light races along the architecture: cyan on the stone, magenta in the windows, gold up
    #      the towers and over the roof.  Dashes on a 16th-note grid; the outline stays under the imagery, on the bass.
    if 25.2 < t < 29.6:
        u = t - T_TRACE
        env = F.window(t, T_TRACE, 26.3, 0.05, 0.15); keep = 0.18 * F.window(t, 27.5, 29.5, 0.1, 0.2) * (0.6 + 0.4 * _bass(t))
        for sysm, c, v, lag in ((K_["sys_cyan"], CYAN, 210.0, 0.0), (K_["sys_mag"], MAGENTA, 180.0, 0.04), (K_["sys_gold"], C["amber"], 290.0, 0.06)):
            uu = u - lag; reach = 1.25 * F.ss(uu - dist / v, -0.05, 0.12)
            dash = np.exp(-(((uu - dist / v) % 0.125) / 0.03) ** 2) * (uu > dist / v - 0.02)
            front = np.exp(-((uu - dist / v) / 0.06) ** 2)
            add(sysm * (env * (2.4 * dash + 1.2 * reach + 2.0 * front) + keep * reach), c)
    # ---- 26.5: the humpback swims across the front and up round the tower
    scr_dim = 0.82 * F.window(t, 26.45, 28.55, 0.08, 0.1)
    st.bright = np.where(scr, st.bright * (1 - scr_dim), st.bright).astype(np.float32)
    on = F.window(t, 26.45, 27.5, 0.08, 0.1)
    if on > 0:
        wx, wy = _whale_screen(); I, col, dk = _whale(t, wx, wy); add(I * on * scr, col)
        shade = dk * on * scr                                                   # the gap and the pleats are black
        st.bright = (st.bright * (1 - 0.95 * shade)).astype(np.float32)
        st.weight = np.where(scr, np.maximum(st.weight, 0.6 * on), st.weight).astype(np.float32)   # a solid screen
    # ---- 27.5: sunset; a murmuration settles into the stag; at 28.5 the picture breaks with the falling stones
    on = F.window(t, 27.45, 28.62, 0.06, 0.35)
    if on > 0:
        I, col, dk = _stag(min(t, 28.5), K_["px"], K_["py"]); add(I * on * scr, col)
        shade = dk * on * scr                                                   # the silhouette is a hard black shadow
        st.bright = (st.bright * (1 - 0.97 * shade)).astype(np.float32); st.weight = (st.weight * (1 - 0.8 * shade)).astype(np.float32)
    # ---- 28.5: the wall is lit as projected masonry; the stones fall out of it and fly back on 29.0 (see _stones)
    if 28.4 < t < 29.7:
        wl = (k == CB.WALL) * F.window(t, 28.5, 29.5, 0.04, 0.2)
        add(wl * (0.32 + 0.35 * F.pulse(t, 28.5, 0.01, 0.3) + 0.3 * F.pulse(t, 29.0, 0.01, 0.3)), C["amber"] * 0.55 + C["sodium"] * 0.45)
    # ---- 29.5: the roof: its glazed chevrons blaze in their own colours and ripple up the slope (see _roof)
    # ---- 30.5: stained glass floods every window from the sill; the rose turns kaleidoscope; the mandala blooms
    g_on = F.window(t, T_GLASS, 34.55, 0.02, 0.25)
    if g_on > 0:
        gl = K_["glass"]; wid = L.feat
        start = T_GLASS + 0.03 * (wid % 13) + 0.004 * dist
        fill = F.ss((t - start) / 0.5 - K_["wfill"], -0.12, 0.12) * gl
        add(fill * 2.3 * g_on, GLASS_PAL[K_["gidx"]])
        st.weight[gl] = np.maximum(st.weight[gl], (0.9 * fill * g_on)[gl]).astype(np.float32)
        trc = L.kind == CB.TRACERY
        st.bright[trc] = (st.bright[trc] * (1 - 0.6 * g_on)).astype(np.float32)
    on = F.window(t, T_GLASS + 0.05, 32.45, 0.1, 0.2)
    if on > 0:
        v, col = _mandala(t, K_["Pm"]); add(v * 0.45 * on * K_["front"], col)
    # ---- 33.5: colour climbs the tower tier by tier on the snare roll
    if 33.4 < t < 34.6:
        tw = K_["tower"]; tier = K_["tier"]; t_on = T_CLIMB + 0.085 * tier
        on = F.ss(t - t_on, 0.0, 0.07) * tw
        fresh = np.exp(-np.maximum(t - t_on, 0) / 0.22)
        tc = np.where((tier % 2 == 0)[:, None], C["amber"][None], CYAN[None])
        add(on * (0.3 + 0.55 * fresh) * (0.5 + 0.5 * lines + 0.2 * (k == CB.SPIRE)), tc)
        add(on * lines * 0.7, np.where((tier % 2 == 0)[:, None], CYAN[None], C["amber"][None]))
    # ---- 34.5: the finale, all of it at once, then the afterglow
    fin = F.ss(t, 34.485, 34.505) * (1 - F.ss(t, 35.4, 36.15))
    if fin > 0:
        hit = 1.6 * F.pulse(t, 34.5, 0.005, 0.35) + sum(F.pulse(t, tb, 0.01, 0.3) for tb in (35.0, 35.5))
        warm = C["amber"] * 0.6 + C["sodium"] * 0.4
        add(np.where(K_["stone"], 0.75, 0.0) * fin * (1 + 0.4 * hit), warm)
        add(lines * fin * (1.2 + 0.6 * hit) * np.where(K_["tower"], 0.4, 1.0), C["projector"] * 0.4 + C["amber"] * 0.6)
        add(K_["glass"] * fin * 1.5, GLASS_PAL[K_["gidx"]])
        tier = K_["tier"]                                                    # the tower: bands of gold and cyan, saturated
        add(K_["tower"] * fin * 0.9, np.where((tier % 2 == 0)[:, None], C["amber"][None], CYAN[None]))
        roof = k == CB.ROOF
        glint = np.exp(-((L.sl - (CB.NAVE_Z0 + (t - 34.5) * 70.0)) / 6.0) ** 2) * roof
        add(glint * 2.0 * fin + roof * 0.5 * fin, TILE_RGB[np.clip(L.tile, 0, 3)] * 0.6 + 0.4)
    # ---- combine: light tints the stone, brightens it, and makes it heavier
    a = Li / (Li + 0.55)
    ac = Li / (Li + 0.12)                                                     # projected colour takes the stone over fast
    lc = Lc / np.maximum(Li, 1e-6)[:, None]
    lit = Li > 1e-4
    st.color = np.where(lit[:, None], st.color * (1 - ac[:, None] * 0.88) + lc * ac[:, None] * 0.88, st.color).astype(np.float32)
    st.bright = (st.bright + 1.3 * Li ** 0.8).astype(np.float32)
    cap = 2.3                                                                 # highlights roll off; stone never clips white
    st.bright = np.where(st.bright > 1.6, 1.6 + (cap - 1.6) * (1 - np.exp(-(st.bright - 1.6) / (cap - 1.6))), st.bright).astype(np.float32)
    st.weight = np.clip(st.weight + 0.6 * a, 0, 1).astype(np.float32)
    _roof(st, t)
    _rose(st, t)
    _stones(st, t)
    _crowd_light(st, t)
    _interior(st, t)
    _sparks(st, t)
    return st


def _roof(st, t):
    """29.5: the roof's hero moment.  The glazed tiles light in their own colours, the zig-zag bands flow up the slope
    as the projection ripples along the roof, and the seams between the bands flash gold"""
    env = F.window(t, T_ROOF - 0.05, 30.55, 0.12, 0.25)
    if env <= 0: return
    L = CB.layout(); m = B.mat(); idx = np.nonzero(L.kind == CB.ROOF)[0]
    z, w = L.aux[idx, 0], L.aux[idx, 1]; u = t - T_ROOF
    ti, ed = CB.tile_pattern(z, w - 4.5 * max(u, 0))
    ripple = 0.7 + 0.45 * np.sin(F.TAU * (z / 16.0 - 1.4 * u) + w * 0.35)
    I = np.array([1.7, 1.35, 0.12, 1.9])[ti] * ripple + 1.4 * np.exp(-ed / 0.22) * (ti != 2)
    col = TILE_RGB[ti] * 0.88 + m.syntax[idx] * 0.12
    col = np.where((np.exp(-ed / 0.22) > 0.5)[:, None], C["amber"] * 0.7 + 0.3, col)
    st.color[idx] = (st.color[idx] * (1 - env) + col * env).astype(np.float32)
    st.bright[idx] = (st.bright[idx] * (1 - env) + I * env).astype(np.float32)
    st.weight[idx] = (st.weight[idx] * (1 - env) + np.where(ti == 2, 0.1, 0.9) * env).astype(np.float32)


def _rose(st, t):
    """the rose window: concentric rings of text that spin alternately (the tunnel again, in miniature) while a
    kaleidoscope of glass colour turns through them; the stone spokes stay where they are"""
    L = CB.layout(); m = B.mat(); idx = np.nonzero(L.kind == CB.ROSE)[0]
    on = F.window(t, T_GLASS, 32.6, 0.25, 0.4) + F.window(t, T_FINALE, 35.6, 0.05, 0.6)
    if on <= 0: return
    r, ang0 = L.aux[idx, 0], L.aux[idx, 1]
    ring = np.round(r / (r.max() / 14)).astype(int)
    spin_t = (np.clip(t - T_GLASS, 0, 2.3) - 0.5 * np.clip(t - 32.0, 0, 0.6) + np.clip(t - T_FINALE, 0, 1.2)) * 1.4
    ang = ang0 + np.where(ring % 2 == 0, 1.0, -1.0) * spin_t * (0.7 + 0.05 * ring)
    c = CB.world(np.array([CB.ROSE_C[0], CB.ROSE_C[1], 0.3]))
    st.pos[idx] = np.stack([c[0] + r * CB.K * np.cos(ang), c[1] - r * CB.K * np.sin(ang), np.full(len(idx), c[2])], -1)
    tang = np.stack([-np.sin(ang), -np.cos(ang), 0 * ang], -1)
    st.u[idx] = -tang; st.v[idx] = np.stack([np.cos(ang), -np.sin(ang), 0 * ang], -1) * -1
    sector = (ang * 6 / np.pi) % 2.0; mirror = np.abs(sector - 1.0)
    q = np.floor(r / CB.ROSE_R * 4 + mirror * 2.5 + (t - T_GLASS) * 1.2)
    kc = GLASS_PAL[q.astype(int) % len(GLASS_PAL)]
    spoke = np.abs(((ang0 / (2 * np.pi / 12)) % 1.0) - 0.5) > 0.42
    tr = spoke | (np.abs(r - 1.25) < 0.16) | (r < 0.55) | (r > CB.ROSE_R - 0.45)
    w = on * np.where(tr, 0.15, 1.0)
    st.color[idx] = (st.color[idx] * (1 - 0.9 * w[:, None]) + (kc * 0.85 + m.syntax[idx] * 0.15) * 0.9 * w[:, None]).astype(np.float32)
    st.bright[idx] = (st.bright[idx] * (1 - w) + w * (1.25 + 0.35 * mirror)).astype(np.float32)
    st.weight[idx] = np.where(tr, st.weight[idx], 0.35 + 0.4 * w).astype(np.float32)


def _stones(st, t):
    """28.5: blocks of masonry fall out of the wall in a cascade, leaving dark voids, and fly back to rebuild on 29.0.
    A block is a few glyphs of two courses; it falls and tumbles as one piece, carrying its piece of the picture."""
    if not (28.45 < t < 29.85): return
    L = CB.layout(); m = B.mat(); K_ = _show_consts(); idx = np.nonzero(K_["falls"])[0]
    o = K_["worder"][idx]; hb = K_["hb"][idx]; bid = L.block[idx]
    t_out = T_STONES + 0.32 * o + 0.04 * hb; t_back = 29.0 + 0.32 * o + 0.04 * hb
    pout = F.ease_in(np.clip((t - t_out) / 0.42, 0, 1), 2.0)
    pin = F.sss(np.clip((t - t_back) / 0.4, 0, 1))
    q = pout * (1 - pin)
    _, inv = np.unique(bid, return_inverse=True)
    cen = np.zeros((inv.max() + 1, 3)); cnt = np.bincount(inv).astype(float)
    for c in range(3): cen[:, c] = np.bincount(inv, st.pos[idx, c]) / cnt
    rel = st.pos[idx] - cen[inv]
    n_ = CB.wvec(L.nrm[idx]); uu = st.u[idx]
    ang = q * (hb - 0.5) * 1.6
    rel2 = rel * np.cos(ang)[:, None] + n_ * ((rel * uu).sum(1) * np.sin(ang))[:, None]
    out = (1.6 + 1.6 * hb) * CB.K; drop = (4.0 + 2.5 * hb) * CB.K
    st.pos[idx] = cen[inv] + rel2 + n_ * (out * q)[:, None] + np.array([0, 1.0, 0]) * (drop * q * q)[:, None]
    st.alpha[idx] = (st.alpha[idx] * (1 - 0.8 * F.ss(q, 0.5, 1.0))).astype(np.float32)
    home = np.exp(-np.maximum(t - t_back - 0.4, 0) / 0.12) * (t > t_back + 0.28)
    lit = np.clip(F.ss(t, 28.45, 28.55) * (1 - pin) * np.maximum(F.ss(q, 0.0, 0.15), F.pulse(t, 28.5, 0.01, 0.3)), 0, 1)
    warm = C["amber"] * 0.65 + C["sodium"] * 0.35
    st.color[idx] = (st.color[idx] * (1 - 0.5 * lit[:, None]) + warm * 0.5 * lit[:, None]).astype(np.float32)
    st.bright[idx] = (st.bright[idx] * (1 + 0.5 * lit) + 0.8 * home).astype(np.float32)
    st.weight[idx] = np.clip(st.weight[idx] + 0.5 * lit, 0, 1).astype(np.float32)
    st._moved = np.zeros(m.n, bool); st._moved[idx] = q > 0.05


def _crowd_light(st, t):
    """the crowd stands in the show's light: black cut-outs (see crowd_hide) whose heads and shoulders carry a crisp rim
    in the show's current colour, phones whose tiny screens copy the show, and the wet cobbles of the square glistening
    in the same hue behind and between them"""
    L = CB.layout(); m = B.mat(); cr = L.kind == CB.CROWD
    col, w = spill(t)
    if cr.any():                                                           # rim glyphs, if a build sets any
        top = L.aux[cr, 0]; a = np.clip(0.7 + 0.25 * w, 0, 1) * (0.55 + 0.45 * top)
        st.color[cr] = ((col * 0.88 + m.syntax[cr] * 0.12) * a[:, None]).astype(np.float32)
        st.bright[cr] = (0.9 + 1.0 * a * (0.6 + 0.4 * w)).astype(np.float32); st.weight[cr] = 1.0
    ph = L.kind == CB.PHONE
    hue = (m.hash[ph] + 0.35 * t) % 1.0                                    # each little screen shows a piece of the show
    screen = F.ramp(hue, (0, 0.33, 0.66, 1.0), [col, C["amber"], CYAN * 0.6 + col * 0.4, col])
    st.color[ph] = (C["phone"] * 0.35 + screen * 0.65).astype(np.float32)
    st.bright[ph] = 2.0; st.weight[ph] = 1.0
    gr = L.kind == CB.GROUND
    if gr.any():
        glint = F.ss(0.1, 0.85, 0.5 + 0.5 * F.noise(L.pos[gr] * np.array([1.0, 0.0, 0.35]), t, scale=130.0, speed=0.35, seed=3061))
        st.color[gr] = (col * (0.8 + 0.2 * glint[:, None]) * 0.88 + m.syntax[gr] * 0.12).astype(np.float32)
        st.bright[gr] = ((0.45 + 1.0 * glint) * (0.55 + 0.45 * min(w, 1.4))).astype(np.float32)
        st.weight[gr] = (0.5 + 0.4 * glint).astype(np.float32)


def _interior(st, t):
    """32.5: the stone turns to glass and the vaulted nave inside glows: seen straight down its axis, piers and ribs
    receding in perspective"""
    on = F.ss(t, T_XRAY, T_XRAY + 0.25) * (1 - F.ss(t, 33.42, 33.6))
    if on <= 0: return
    L = CB.layout(); K_ = _show_consts(); k = L.kind
    inside = np.nonzero(k == CB.INTERIOR)[0]; Pm = K_["Pm"]
    sweep = F.ss(t - T_XRAY - Pm[inside, 2] / 190.0, 0.0, 0.2)
    breath = 0.88 + 0.12 * np.sin(F.TAU * 2 * (t - T_XRAY))
    st.alpha[inside] = (on * sweep).astype(np.float32)
    rib = L.part[inside] == L.names.index("rib") if "rib" in L.names else np.zeros(len(inside), bool)
    depth = np.clip(Pm[inside, 2] / 80.0, 0, 1)
    st.color[inside] = np.where(rib[:, None], C["amber"] * 0.6 + C["projector"] * 0.4, C["sodium"] * 0.75 + C["amber"] * 0.25).astype(np.float32)
    st.bright[inside] = ((2.3 + 0.6 * rib) * breath * (1 - 0.35 * depth)).astype(np.float32); st.weight[inside] = 0.95
    shell = (k <= CB.PINNACLE) | (k == CB.ROOF)
    keep = np.maximum(K_["lines"] * 0.8, 0.06)
    st.alpha[shell] = (st.alpha[shell] * (1 - on * (1 - keep[shell]))).astype(np.float32)
    x, y, z, _ = st.camera.project(CB.world(np.array([[0.0, 16.0, 40.0]])))
    lk = Look(**{f: getattr(st.look, f) for f in st.look.__dataclass_fields__})
    lk.bg_glow = (float(x[0]), float(y[0]), 380.0, np.array([0.12, 0.075, 0.03]) * on)
    st.look = lk
    ln = K_["lines"][shell]
    st.bright[shell] = (st.bright[shell] * (1 - 0.3 * on) + on * 2.0 * ln).astype(np.float32)
    st.weight[shell] = np.clip(st.weight[shell] + on * 0.4 * ln, 0, 1).astype(np.float32)
    st.color[shell] = (st.color[shell] * (1 - on * 0.75 * ln[:, None]) + CYAN * on * 0.75 * ln[:, None]).astype(np.float32)


# ---- the fireworks ----------------------------------------------------------------------------------------------------
#        burst time  centre (metres)          colour            radius
BURSTS = [(34.5,  (26.0, 162.0, 48.0),  C["amber"],       40.0),
          (34.75, (-22.0, 128.0, 40.0), MAGENTA,          32.0),
          (35.0,  (52.0, 128.0, 78.0),  CYAN,             34.0),
          (35.3,  (6.0, 150.0, 60.0),   C["emerald"] * 0.5 + C["amber"] * 0.5, 44.0)]
TRAIL, CRACKLE = 8, 1                                         # glyphs per streak: a trail, and crackle at the tip


@functools.lru_cache(maxsize=1)
def _spark_plan():
    """each burst is a shell of radial streaks (directions on a Fibonacci sphere); each streak is a short trail of glyphs
    plus two crackle glyphs at its tip"""
    L = CB.layout(); m = B.mat(); idx = np.nonzero(L.kind == CB.SPARK)[0]
    per = len(idx) // len(BURSTS); out = []
    for i in range(len(BURSTS)):
        ii = idx[i * per:(i + 1) * per]; ns = len(ii) // (TRAIL + CRACKLE); ii = ii[:ns * (TRAIL + CRACKLE)]
        j = np.arange(len(ii)); s_ = j // (TRAIL + CRACKLE); q = j % (TRAIL + CRACKLE)
        gold = np.pi * (3 - np.sqrt(5)); zz = 1 - 2 * (s_ + 0.5) / max(ns, 1); rr = np.sqrt(1 - zz * zz)
        d = np.stack([rr * np.cos(gold * s_), zz, rr * np.sin(gold * s_)], -1)
        jit = F.rand_sphere(m, 3031 + i)[ii] * 0.08
        out.append((ii, s_, q, d + jit, F.rand(m, 3041 + i)[ii]))
    rest = np.setdiff1d(idx, np.concatenate([o[0] for o in out])) if out else idx
    return out, rest


def _sparks(st, t):
    """the finale's fireworks: each shell rises as a comet in the beat before, bursts on its hit with a white core
    flash into radial streaks that drag, droop under gravity, leave fading trails and crackle at their tips"""
    L = CB.layout(); m = B.mat(); plan, spare = _spark_plan()
    st._spark_dir = {}
    if not (33.9 < t < 36.25): return
    for i, (ii, s_, q, d, rnd) in enumerate(plan):
        tb, ctr, col, R0 = BURSTS[i]; ctr = np.asarray(ctr, float); dt = t - tb
        launch = ctr + np.array([-16.0, -70.0, -14.0])                 # from the square beside the tower: the trail reads
        if dt < -0.5: continue
        trail = q < TRAIL; qq = np.where(trail, q, 0).astype(float)
        if dt < 0:                                                    # the comet climbs: head bright, trail fading
            u = F.ease_out((dt + 0.5) / 0.5, 2.0)
            lag = np.clip(qq * 0.045, 0, 0.5)
            ul = np.clip(u - lag, 0, 1); Pm = launch[None] + (ctr - launch)[None] * ul[:, None]
            st.pos[ii] = CB.world(Pm)
            a = (1 - qq / TRAIL) ** 1.2 * (s_ < 3) * trail * (u > lag)
            st.pos[ii] = st.pos[ii] + (CB.wvec(d) * 0.35 * CB.K * (s_ > 0)[:, None])  # three strands make a thick comet
            st.alpha[ii] = a.astype(np.float32); st.color[ii] = C["amber"] * 0.5 + np.array([1.0, 0.95, 0.85]) * 0.5
            st.bright[ii] = (2.4 - 0.15 * qq).astype(np.float32)
            st.weight[ii] = 0.9; st.scale[ii] = (L.scale[ii] * (2.6 - 0.15 * qq)).astype(np.float32)
            st._spark_dir[i] = (ii, np.broadcast_to(ctr - launch, (len(ii), 3)) / np.linalg.norm(ctr - launch))
            continue
        tau = np.maximum(dt - qq * 0.045, 0.0)                        # each trail glyph is where the head was a moment ago
        Rt = R0 * (0.92 + 0.08 * rnd) * (0.06 + 0.94 * (1 - np.exp(-tau / 0.5)))
        g = 9.0
        Pm = ctr[None] + d * Rt[:, None] - np.array([0, 1.0, 0]) * (0.5 * g * tau * tau)[:, None]
        vel = d * (R0 / 0.5 * np.exp(-tau / 0.5))[:, None] - np.array([0, 1.0, 0]) * (g * tau)[:, None]
        cr = ~trail                                                   # crackle: tips that sparkle late in the burst
        Pm[cr] = Pm[cr] + F.rand_sphere(m, 3051)[ii[cr]] * 1.4 * F.ss(dt, 0.5, 0.8)
        st.pos[ii] = CB.world(Pm)
        life = min(1.25, 36.15 - tb)
        fade = 1 - F.ss(dt, 0.55 * life, life)
        tw = 0.5 + 0.5 * np.sin(F.TAU * 7.0 * dt + rnd * 6.28)
        a_tr = (1 - qq / TRAIL) ** 1.4 * fade
        a_cr = F.window(dt, 0.6, life - 0.05, 0.1, 0.1) * (0.4 + 0.6 * tw)
        st.alpha[ii] = (np.where(trail, a_tr, a_cr) * np.where(qq > 0, F.ss(dt, 0.0, 0.08), F.ss(dt, 0.0, 0.05))).astype(np.float32)
        white = np.exp(-dt / 0.07)
        cc = col * (1 - white) + np.array([1.0, 0.97, 0.9]) * white
        st.color[ii] = np.where(trail[:, None], cc[None] * (1 - 0.25 * qq[:, None] / TRAIL) + 0.0, np.array([1.0, 0.95, 0.85])[None]).astype(np.float32)
        core = 1.1 * np.exp(-dt / 0.08)
        st.bright[ii] = np.where(trail, (2.4 + core) * (1 - 0.55 * qq / TRAIL), 2.0 + 1.0 * tw).astype(np.float32)
        st.weight[ii] = np.where(trail, 0.9 - 0.06 * qq, 0.7).astype(np.float32)
        st.scale[ii] = (L.scale[ii] * np.where(trail, 2.7 - 0.12 * qq, 1.6)).astype(np.float32)
        st._spark_dir[i] = (ii, vel)


def state(t):
    if t < T0 + 1e-9: return B.tunnel(t)
    if t >= REST: return final_form(t)
    if t < 24.9:
        st = arrival(t)
        if t >= 24.3: st = show(st, t)
        else: _crowd_light(st, t)
        return st
    st = rest(t)
    st = show(st, t)
    moved = getattr(st, "_moved", None)
    st = finish(st, t, solid_extra=None if moved is None else ~moved)
    w = F.sss((t - 35.6) / (REST - 35.6))
    if w > 0:                                                          # settle into the afterglow, B5
        b5 = final_form(t)
        st = mix(st, b5, float(w)); st.camera = camera(t); st.look = b5.look if w > 0.999 else st.look
    return st
