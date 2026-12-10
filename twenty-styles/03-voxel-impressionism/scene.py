"""Build the static voxel world: a harbour city on the terraced shell of a sleeping sea turtle.
Writes work/scene.npz (mat, col) and work/anchors.json (dynamic anchors)."""
import json, os, sys
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

HERE = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(7)

mat = np.zeros((NX, NY, NZ), np.uint8)
col = np.zeros((NX, NY, NZ, 3), np.uint8)

# material ids
SHELL, SKIN, MASON, GROUND, GRASS, WALL, ROOF, WIN, LIT, LEAF, TRUNK, FRUIT, TOWER, WOOD, CLOTH, DARK, QUAY, LAMP, FIG, COPPER = range(1, 21)
EMISSIVE = [LIT, LAMP]


def hx(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def paint(base, n, val=0.07, hue=0.05, broken=0.0, accents=None):
    """impressionist jitter: value, warm/cool and green/magenta shifts, plus occasional broken accents"""
    base = np.asarray(base, float)
    if base.ndim == 1:
        base = np.broadcast_to(base, (n, 3))
    v = 1 + rng.normal(0, val, n)
    wc = rng.normal(0, hue, n)
    gm = rng.normal(0, hue * 0.6, n)
    c = base * v[:, None] + wc[:, None] * np.array([0.9, 0.15, -0.8]) + gm[:, None] * np.array([-0.4, 0.8, -0.4])
    if broken > 0 and accents is not None:
        pick = rng.random(n) < broken
        if pick.any():
            acc = np.array([hx(a) for a in accents])
            ai = rng.integers(0, len(acc), pick.sum())
            t = rng.uniform(0.35, 0.7, pick.sum())[:, None]
            c[pick] = c[pick] * (1 - t) + acc[ai] * t
    return np.clip(c * 255, 0, 255).astype(np.uint8)


def setv(ix, iy, iz, m, colors):
    ok = (ix >= 0) & (ix < NX) & (iy >= 0) & (iy < NY) & (iz >= 0) & (iz < NZ)
    ix, iy, iz = ix[ok], iy[ok], iz[ok]
    if np.ndim(m) == 0:
        mat[ix, iy, iz] = m
    else:
        mat[ix, iy, iz] = np.asarray(m)[ok]
    colors = np.asarray(colors)
    if colors.ndim == 2:
        colors = colors[ok]
    col[ix, iy, iz] = colors


def box(x0, x1, y0, y1, z0, z1, m, base, **kw):
    x0, x1, y0, y1, z0, z1 = [int(round(t)) for t in (x0, x1, y0, y1, z0, z1)]
    g = np.mgrid[x0:x1, y0:y1, z0:z1].reshape(3, -1)
    if g.shape[1] == 0:
        return
    setv(g[0], g[1], g[2], m, paint(base, g.shape[1], **kw))


def vnoise2(shape, cell, seed):
    r = np.random.default_rng(seed)
    gs = (int(shape[0] / cell) + 3, int(shape[1] / cell) + 3)
    g = r.random(gs)
    z = ndimage.zoom(g, cell, order=3)
    return z[:shape[0], :shape[1]]


# ---------------------------------------------------------------- 2D turtle maps
X, Y = np.meshgrid(np.arange(NX) + 0.5, np.arange(NY) + 0.5, indexing='ij')
DX, DY = X - TC[0], Y - TC[1]
U = DX * HD[0] + DY * HD[1]
V = DX * LV[0] + DY * LV[1]
A_SH, B_SH = 80.0, 66.0
TH = np.arctan2(V / B_SH, U / A_SH)          # 0 = front (head), + = screen right
ang_noise = (0.018 * np.sin(3 * TH + 1.3) + 0.012 * np.sin(7 * TH + 0.4) + 0.008 * np.sin(13 * TH + 2.1))
RHO = np.sqrt((U / A_SH) ** 2 + (V / B_SH) ** 2) * (1 + ang_noise)

BOUNDS = [1.0, 0.86, 0.715, 0.57, 0.43, 0.27]
ZTOP = [W + 12, W + 20, W + 28, W + 36, W + 44, W + 51]
inside = RHO < 1.0
RING = np.full((NX, NY), -1, int)
RING[inside] = 0
for k in range(1, 6):
    RING[RHO < BOUNDS[k]] = k
TOPZ = np.full((NX, NY), -1, int)
for k in range(6):
    TOPZ[RING == k] = ZTOP[k]

THD = np.degrees(TH)
HARB0, HARB1 = 14.0, 62.0
harb = (THD > HARB0) & (THD < HARB1)
QUAY_Z = W + 3
quay = harb & (RHO < 1.09) & ((RING == 0) | (RING == -1))
TOPZ[quay] = QUAY_Z
RING[quay] = 0

# ---------------------------------------------------------------- shell body
# plastron / under-body
zz = np.arange(NZ)
noise_a = vnoise2((NX, NY), 9, 1)
noise_b = vnoise2((NX, NY), 4, 2)

# along-wall coordinate for wall patterns
S_ARC = TH * (A_SH + B_SH) / 2.0

Z0 = np.full((NX, NY), 0, int); Z1 = np.full((NX, NY), 0, int)
has_top = TOPZ > 0
Z0[has_top] = W - 12; Z1[has_top] = TOPZ[has_top]
lip = (~has_top) & (RHO < 1.035)
Z0[lip] = W - 2; Z1[lip] = W + 2
qo = quay & (RHO > 1.0)
Z0[qo] = W - 4
zg = np.arange(NZ)[None, None, :]
m3 = (zg >= Z0[..., None]) & (zg < Z1[..., None])
ix, iy, iz = np.nonzero(m3)
del m3
n = len(ix)
mat[ix, iy, iz] = SHELL
thd = THD[ix, iy]
NPAN = 17
panel = (thd + 180) / 360 * NPAN
pid = np.floor(panel).astype(int)
pf = panel - pid
seam = (pf < 0.035) | (pf > 0.965) | (np.abs(iz - (W + 6)) < 0.5)
NSm = vnoise2((700, NZ + 8), 7, 3)
NSf = vnoise2((700, NZ + 8), 2.5, 4)
s_all = S_ARC[ix, iy] + 340
si_ = np.clip(s_all.astype(int), 0, 699)
blot = NSm[si_, iz] * 0.75 + NSf[si_, iz] * 0.45
# radiating streaks from each scute's growth origin
pu = (pf - 0.5) * 9.0
z0 = np.where(iz < W + 6, W - 1.0, W + 5.0)
angp = np.arctan2(pu, iz - z0 + 0.5)
streak = np.sin(angp * 7.0 + pid * 1.7) * 0.5 + np.sin(angp * 13.0 + pid * 3.1) * 0.3
growth = np.sin(np.hypot(pu, iz - z0) * 1.6)
c_amber = hx('#c98a32'); c_dark = hx('#4e2614'); c_gold = hx('#ecb94e'); c_red = hx('#a84e22')
t = (0.5 + 0.5 * growth)[:, None]
cc = c_amber * (1 - t * 0.4) + c_gold * t * 0.4
dk = blot + 0.25 * streak
b1 = dk > 0.78; b2 = (dk > 0.66) & ~b1; b3 = (dk < 0.42)
cc[b1] = c_dark * 0.85 + cc[b1] * 0.15
cc[b2] = c_red * 0.6 + cc[b2] * 0.4
cc[b3] = c_gold * 0.6 + cc[b3] * 0.4
cc[seam] = hx('#3a2010')
uw = iz < W - 1
cc[uw] = cc[uw] * 0.8 + hx('#7a6a3a') * 0.2
hi = iz >= W + 12
s_ = S_ARC[ix[hi], iy[hi]]
zh = iz[hi]
brow = zh // 2
bid = np.floor((s_ + (brow % 2) * 2.0) / 4.0).astype(np.int64)
hsh = ((bid * 73856093) ^ (brow * 19349663)) & 0xffff
course = np.array([hx(c) for c in ('#e9c99a', '#dcae80', '#efd5aa', '#d9a47c', '#e6bf98')])
cc[hi] = course[brow % len(course)] * (0.93 + 0.07 * ((hsh >> 3) % 5) / 4.0)[:, None]
mortar = (zh % 2 == 0)
cc[hi][mortar] *= 0.97
q = quay[ix, iy] & (iz >= W - 4)
qpal = np.array([hx(c) for c in ('#cdb28c', '#bfa27e', '#d8c09a', '#b99a7a')])
hh = (ix * 31 + iy * 17 + iz * 7) % 4
cc[q] = qpal[hh[q]]
col[ix, iy, iz] = paint(cc, n, val=0.05, hue=0.03)
del ix, iy, iz, cc

# ---------------------------------------------------------------- top surfaces / zones
used = np.zeros((NX, NY), bool)     # footprint occupied by a building / feature
road = np.zeros((NX, NY), bool)
for k in range(6):
    outer = BOUNDS[k]
    rw = 0.034 if k < 5 else 0.0
    road |= (RING == k) & (RHO > outer - rw) & (RHO <= outer - 0.012) & ~quay
parapet = np.zeros((NX, NY), bool)
for k in range(1, 6):
    parapet |= (RING == k) & (RHO > BOUNDS[k] - 0.012)
parapet |= (RING == 0) & (RHO > 0.988) & ~quay

orchard = np.zeros((NX, NY), bool)
for (a0, a1, rings) in [(-158, -72, (1, 2, 3)), (140, 181, (1, 2)), (-181, -150, (1, 2, 3)), (108, 140, (2,)), (-60, -40, (0,))]:
    orchard |= (THD > a0) & (THD < a1) & np.isin(RING, rings) & ~road & ~parapet

topmask = TOPZ > 0


def top_paint():
    xs, ys = np.nonzero(topmask)
    zt = TOPZ[xs, ys] - 1
    n = len(xs)
    base = np.tile(hx('#b79a62'), (n, 1))       # earth
    g = orchard[xs, ys]
    base[g] = hx('#8e9a45')
    r = road[xs, ys]
    base[r] = hx('#d9b98a')
    q = quay[xs, ys]
    base[q] = hx('#d6c09c')
    crown = RING[xs, ys] == 5
    base[crown] = hx('#e0c9a0')
    m = np.full(n, GROUND, np.uint8)
    m[g] = GRASS
    col_ = paint(base, n, val=0.06, hue=0.05, broken=0.08, accents=['#e8a95a', '#7e8fb5', '#b7c25c'])
    setv(xs, ys, zt, m, col_)
    # parapets
    p = parapet[xs, ys]
    px, py = xs[p], ys[p]
    setv(px, py, TOPZ[px, py], MASON, paint(hx('#e8cfa4'), p.sum(), val=0.05, hue=0.03))
    used[px, py] = True


top_paint()

anchors = {'chimneys': [], 'windmills': [], 'carts': [], 'lamps': []}

WALLS = ['#f1e3c6', '#efd2a2', '#f0c9a8', '#e9dfcf', '#f4d58e', '#e7b993', '#dccfb8', '#f2e8d6', '#cfd6cf', '#ecc39c']
ROOFS = ['#c4532d', '#b8472b', '#d0683a', '#a9452f', '#cf7a45', '#b65a3a', '#8e5b4c', '#c45a3e']


def world_of(k_rho, th):
    u = k_rho * A_SH * np.cos(th)
    v = k_rho * B_SH * np.sin(th)
    return tw(u, v)


def footprint_ok(x0, x1, y0, y1, ring, allow_orchard=False):
    if x0 < 1 or y0 < 1 or x1 >= NX - 1 or y1 >= NY - 1:
        return False
    sl = (slice(x0, x1), slice(y0, y1))
    if (RING[sl] != ring).any() or used[sl].any() or road[sl].any() or parapet[sl].any():
        return False
    if not allow_orchard and orchard[sl].any():
        return False
    if (TOPZ[sl] != TOPZ[x0, y0]).any():
        return False
    return True


def put_house(x0, x1, y0, y1, zb, h, wallc=None, roofc=None, flat=False, chimney=False):
    wallc = hx(wallc or WALLS[rng.integers(len(WALLS))])
    roofc = hx(roofc or ROOFS[rng.integers(len(ROOFS))])
    box(x0, x1, y0, y1, zb, zb + h, WALL, wallc, val=0.05, hue=0.04, broken=0.06, accents=['#f6b6a0', '#a8c0e0', '#ffe08a'])
    # windows on all four faces at alternating positions
    for z in range(zb + 1, zb + h - 1, 3):
        for x in range(x0 + 1, x1 - 1, 2):
            for y in (y0, y1 - 1):
                if rng.random() < 0.6:
                    lit = rng.random() < 0.10
                    mat[x, y, z] = LIT if lit else WIN
                    col[x, y, z] = paint(hx('#ffc56a') if lit else hx('#3c3a52'), 1, val=0.08)[0]
        for y in range(y0 + 1, y1 - 1, 2):
            for x in (x0, x1 - 1):
                if rng.random() < 0.6:
                    lit = rng.random() < 0.10
                    mat[x, y, z] = LIT if lit else WIN
                    col[x, y, z] = paint(hx('#ffc56a') if lit else hx('#3c3a52'), 1, val=0.08)[0]
    top = zb + h
    if flat:
        box(x0, x1, y0, y1, top, top + 1, WALL, wallc * 0.95, val=0.04)
        # rooftop parapet + a little garden / awning
        if rng.random() < 0.5:
            box(x0 + 1, x1 - 1, y0 + 1, y1 - 1, top, top + 1, GRASS, hx('#7f9a48'), val=0.1, hue=0.06)
            for _ in range(2):
                bx, by = rng.integers(x0 + 1, x1 - 1), rng.integers(y0 + 1, y1 - 1)
                box(bx, bx + 1, by, by + 1, top + 1, top + 2, LEAF, hx('#5e8a3a'), val=0.12)
        roof_top = top + 1
    else:
        wx, wy = x1 - x0, y1 - y0
        along_x = wx >= wy
        span = wy if along_x else wx
        layers = (span + 1) // 2
        for i in range(layers + 1):
            z = top + i
            if along_x:
                a0, a1 = y0 - 1 + i, y1 + 1 - i
                if a1 <= a0:
                    break
                box(x0 - 1, x1 + 1, a0, a1, z, z + 1, ROOF, roofc, val=0.07, hue=0.05, broken=0.05, accents=['#f0a060', '#8a5a7a'])
            else:
                a0, a1 = x0 - 1 + i, x1 + 1 - i
                if a1 <= a0:
                    break
                box(a0, a1, y0 - 1, y1 + 1, z, z + 1, ROOF, roofc, val=0.07, hue=0.05, broken=0.05, accents=['#f0a060', '#8a5a7a'])
        roof_top = top + layers
    if chimney:
        cx = x0 + 1 if rng.random() < 0.5 else x1 - 2
        cy = y0 + 1 if rng.random() < 0.5 else y1 - 2
        ztop = roof_top + 2
        box(cx, cx + 1, cy, cy + 1, top, ztop, MASON, hx('#d9b08a'), val=0.05)
        box(cx, cx + 1, cy, cy + 1, ztop, ztop + 1, DARK, hx('#4a3a35'), val=0.05)
        anchors['chimneys'].append([cx + 0.5, cy + 0.5, ztop + 1.0])
    used[x0 - 1:x1 + 1, y0 - 1:y1 + 1] = True
    return roof_top


def put_tower(cx, cy, w, zb, h, roof='pyramid', roofc='#5f9e8f', wallc='#ead3a8'):
    x0, y0 = int(cx - w / 2), int(cy - w / 2)
    x1, y1 = x0 + w, y0 + w
    box(x0, x1, y0, y1, zb, zb + h, TOWER, hx(wallc), val=0.05, hue=0.04, broken=0.05, accents=['#f5b490', '#b0c4dc'])
    # slit windows & bands
    for z in range(zb + 3, zb + h - 2, 4):
        for x in range(x0 + 1, x1 - 1, 2):
            mat[x, y0, z] = WIN; col[x, y0, z] = paint(hx('#3a3550'), 1)[0]
            mat[x, y0, z + 1] = WIN; col[x, y0, z + 1] = paint(hx('#3a3550'), 1)[0]
        for y in range(y0 + 1, y1 - 1, 2):
            mat[x0, y, z] = WIN; col[x0, y, z] = paint(hx('#3a3550'), 1)[0]
            mat[x0, y, z + 1] = WIN; col[x0, y, z + 1] = paint(hx('#3a3550'), 1)[0]
    top = zb + h
    box(x0 - 1, x1 + 1, y0 - 1, y1 + 1, top, top + 1, TOWER, hx(wallc) * 0.97, val=0.05)
    if roof == 'pyramid':
        i = 0
        while True:
            a0, a1 = x0 - 1 + i // 2 + (1 if i > 0 else 0), x1 + 1 - i // 2 - (1 if i > 0 else 0)
            b0, b1 = y0 - 1 + i // 2 + (1 if i > 0 else 0), y1 + 1 - i // 2 - (1 if i > 0 else 0)
            if a1 <= a0 or b1 <= b0:
                break
            box(a0, a1, b0, b1, top + 1 + i, top + 2 + i, COPPER, hx(roofc), val=0.07, hue=0.05, broken=0.1, accents=['#9fd3c0', '#3e6f73', '#e0b060'])
            i += 1
        box(cx - 0.5, cx + 0.5, cy - 0.5, cy + 0.5, top + 1 + i, top + 3 + i, DARK, hx('#e8c060'), val=0.05)
        return top + 3 + i
    else:  # crenellated
        for x in range(x0 - 1, x1 + 1):
            for y in range(y0 - 1, y1 + 1):
                edge = x in (x0 - 1, x1) or y in (y0 - 1, y1)
                if edge and (x + y) % 2 == 0:
                    box(x, x + 1, y, y + 1, top + 1, top + 2, TOWER, hx(wallc), val=0.05)
        return top + 2


def put_windmill(cx, cy, zb, facing):
    h = 12
    for z in range(zb, zb + h):
        r = 2.9 - 0.9 * (z - zb) / h
        g = np.mgrid[int(cx - 4):int(cx + 5), int(cy - 4):int(cy + 5)].reshape(2, -1)
        d = np.hypot(g[0] + 0.5 - cx, g[1] + 0.5 - cy)
        ok = d < r
        n = ok.sum()
        setv(g[0][ok], g[1][ok], np.full(n, z), WALL, paint(hx('#f3e6cc'), n, val=0.05, hue=0.04))
        if (z - zb) in (4, 8):
            # small window facing camera
            wx, wy = int(round(cx - r * 0.7071)), int(round(cy - r * 0.7071))
            if mat[wx, wy, z]:
                mat[wx, wy, z] = WIN; col[wx, wy, z] = paint(hx('#40394f'), 1)[0]
    # conical cap
    for i in range(4):
        r = 2.6 - 0.7 * i
        z = zb + h + i
        g = np.mgrid[int(cx - 4):int(cx + 5), int(cy - 4):int(cy + 5)].reshape(2, -1)
        d = np.hypot(g[0] + 0.5 - cx, g[1] + 0.5 - cy)
        ok = d < r
        n = ok.sum()
        setv(g[0][ok], g[1][ok], np.full(n, z), ROOF, paint(hx('#7a4b3a'), n, val=0.08, hue=0.05))
    hub = [cx + facing[0] * 3.2, cy + facing[1] * 3.2, zb + h + 0.5]
    anchors['windmills'].append({'hub': hub, 'facing': list(facing)})
    used[int(cx - 4):int(cx + 5), int(cy - 4):int(cy + 5)] = True


def put_tree(cx, cy, zb, r=2.3, kind='fruit'):
    box(cx, cx + 1, cy, cy + 1, zb, zb + 2, TRUNK, hx('#6b4a33'), val=0.08)
    g = np.mgrid[int(cx - 3):int(cx + 4), int(cy - 3):int(cy + 4), zb + 1:zb + 6].reshape(3, -1)
    cz = zb + 3.2
    d = np.sqrt((g[0] + 0.5 - cx - 0.5) ** 2 + (g[1] + 0.5 - cy - 0.5) ** 2 + ((g[2] + 0.5 - cz) * 1.2) ** 2)
    ok = (d < r + rng.normal(0, 0.35, d.shape)) & (mat[np.clip(g[0], 0, NX - 1), np.clip(g[1], 0, NY - 1), np.clip(g[2], 0, NZ - 1)] == 0)
    n = ok.sum()
    if kind == 'fruit':
        base = hx('#6f9a3c') if rng.random() < 0.6 else hx('#86a246')
    elif kind == 'olive':
        base = hx('#8ea36a')
    else:
        base = hx('#4f7a38')
    cl = paint(base, n, val=0.12, hue=0.07, broken=0.22, accents=['#d8d45a', '#3d6a6a', '#a6c95a', '#5d5a8a'])
    m = np.full(n, LEAF, np.uint8)
    if kind == 'fruit':
        fr = rng.random(n) < 0.13
        cl[fr] = paint(hx('#f08a2a') if rng.random() < 0.6 else hx('#e8c040'), fr.sum(), val=0.1)
        m[fr] = FRUIT
    setv(g[0][ok], g[1][ok], g[2][ok], m, cl)


def put_cypress(cx, cy, zb, h=None):
    h = h or int(rng.integers(6, 10))
    box(cx, cx + 1, cy, cy + 1, zb, zb + 1, TRUNK, hx('#5a4030'))
    for z in range(zb + 1, zb + h):
        t = (z - zb) / h
        r = 1.25 * np.sin(np.pi * min(1, t * 1.15)) ** 0.6 + 0.2
        g = np.mgrid[int(cx - 2):int(cx + 3), int(cy - 2):int(cy + 3)].reshape(2, -1)
        d = np.hypot(g[0] - cx, g[1] - cy)
        ok = d < r
        n = ok.sum()
        setv(g[0][ok], g[1][ok], np.full(n, z), LEAF, paint(hx('#3f6236'), n, val=0.12, hue=0.07, broken=0.15, accents=['#6a8f3a', '#2e4a5a']))
    used[int(cx - 1):int(cx + 2), int(cy - 1):int(cy + 2)] = True


# ---------------------------------------------------------------- landmarks first
def at(k_rho, th_deg):
    x, y = world_of(k_rho, np.radians(th_deg))
    return x, y


# crown towers (skyline)
for (rr, th, w, h, rf, rc) in [(0.06, 20, 6, 30, 'pyramid', '#5f9e8f'), (0.16, -60, 5, 24, 'pyramid', '#c4532d'),
                               (0.17, 110, 5, 20, 'cren', None), (0.15, -150, 4, 18, 'pyramid', '#5f9e8f'),
                               (0.35, 50, 4, 17, 'pyramid', '#c4532d'), (0.33, -25, 4, 15, 'pyramid', '#5f9e8f'),
                               (0.48, 15, 4, 13, 'cren', None), (0.79, 64, 5, 14, 'pyramid', '#5f9e8f'),
                               (0.5, 160, 4, 14, 'pyramid', '#c4532d')]:
    x, y = at(rr, th)
    k = RING[int(x), int(y)]
    zb = TOPZ[int(x), int(y)]
    if rf == 'pyramid':
        put_tower(x, y, w, zb, h, 'pyramid', rc)
    else:
        put_tower(x, y, w, zb, h, 'cren')
    used[int(x - w / 2 - 2):int(x + w / 2 + 2), int(y - w / 2 - 2):int(y + w / 2 + 2)] = True

# windmills on terrace edges (silhouettes)
for (rr, th) in [(0.62, -98), (0.76, -122), (0.48, 98), (0.62, 78), (0.90, -62), (0.76, 128), (0.47, -160), (0.92, 112)]:
    x, y = at(rr, th)
    zb = TOPZ[int(x), int(y)]
    fac = -F[:2] * 0.8 + RV[:2] * rng.uniform(-0.6, 0.6)
    fac /= np.linalg.norm(fac)
    put_windmill(x, y, zb, fac)

# ---------------------------------------------------------------- houses along each terrace
for k in range(6):
    outer = BOUNDS[k]
    inner = BOUNDS[k + 1] if k < 5 else 0.0
    if k == 5:
        continue
    band_rho = [inner + 0.01, outer - 0.034]
    ths = np.linspace(-np.pi, np.pi, 900, endpoint=False)
    rng.shuffle(ths)
    for th in ths:
        if k == 0 and HARB0 - 2 < np.degrees(th) < HARB1 + 2:
            continue
        rr = rng.uniform(*band_rho)
        x, y = world_of(rr, th)
        w = int(rng.integers(3, 7))
        d = int(rng.integers(3, 7))
        x0, y0 = int(x - w / 2), int(y - d / 2)
        if not footprint_ok(x0 - 1, x0 + w + 1, y0 - 1, y0 + d + 1, k):
            continue
        zb = TOPZ[x0, y0]
        h = int(rng.integers(3, 6)) + (1 if k < 2 else 0)
        if rng.random() < 0.12:
            h += 3
        flat = rng.random() < 0.22
        put_house(x0, x0 + w, y0, y0 + d, zb, h, flat=flat, chimney=rng.random() < 0.28)

# ---------------------------------------------------------------- orchards and gardens
xs, ys = np.nonzero(orchard & ~used)
order = rng.permutation(len(xs))
for i in order:
    x, y = xs[i], ys[i]
    if (x + 2 * y) % 5 != 0 or (y - x) % 4 != 0 and rng.random() < 0.7:
        continue
    if used[x - 2:x + 3, y - 2:y + 3].any() or road[x - 1:x + 2, y - 1:y + 2].any() or parapet[x - 1:x + 2, y - 1:y + 2].any():
        continue
    if (TOPZ[x - 2:x + 3, y - 2:y + 3] != TOPZ[x, y]).any():
        continue
    put_tree(x, y, TOPZ[x, y], r=rng.uniform(1.8, 2.5), kind='fruit' if rng.random() < 0.75 else 'olive')
    used[x - 2:x + 3, y - 2:y + 3] = True

# scattered cypresses and garden trees in free tread spots
xs, ys = np.nonzero((TOPZ > 0) & ~used & ~road & ~parapet & ~quay & ~orchard)
order = rng.permutation(len(xs))
cnt = 0
for i in order:
    x, y = xs[i], ys[i]
    if used[x - 1:x + 2, y - 1:y + 2].any() or road[x - 1:x + 2, y - 1:y + 2].any() or parapet[x - 1:x + 2, y - 1:y + 2].any():
        continue
    if (TOPZ[x - 1:x + 2, y - 1:y + 2] != TOPZ[x, y]).any():
        continue
    r = rng.random()
    if r < 0.05:
        put_cypress(x, y, TOPZ[x, y])
    elif r < 0.09:
        if not used[x - 2:x + 3, y - 2:y + 3].any():
            put_tree(x, y, TOPZ[x, y], r=1.9, kind='garden')
            used[x - 2:x + 3, y - 2:y + 3] = True
    elif r < 0.16:
        box(x, x + 1, y, y + 1, TOPZ[x, y], TOPZ[x, y] + 1, LEAF, hx('#6e8f3e'), val=0.15, hue=0.08, broken=0.3, accents=['#e07a9a', '#f0d070', '#c8a0e0'])
        used[x, y] = True

# ---------------------------------------------------------------- harbour: quay market, piers, sea-gate
GATE_TH = 40.0
gx, gy = at(0.93, GATE_TH)
# tunnel carve
gdir = np.array(world_of(0.6, np.radians(GATE_TH))) - np.array(world_of(1.15, np.radians(GATE_TH)))
glen = np.linalg.norm(gdir); gdir /= glen
gperp = np.array([-gdir[1], gdir[0]])
g0 = np.array(world_of(1.15, np.radians(GATE_TH)))
gx_, gy_ = np.meshgrid(np.arange(NX) + 0.5, np.arange(NY) + 0.5, indexing='ij')
along = (gx_ - g0[0]) * gdir[0] + (gy_ - g0[1]) * gdir[1]
lat = (gx_ - g0[0]) * gperp[0] + (gy_ - g0[1]) * gperp[1]
GW = 4.2
tun = (along > -2) & (along < glen + 4) & (np.abs(lat) < GW + 1.5)
txs, tys = np.nonzero(tun)
for x, y in zip(txs, tys):
    l = abs(lat[x, y])
    if l < GW:
        ztop = W + 9 + np.sqrt(max(0.0, GW ** 2 - l ** 2)) * 0.9
        mat[x, y, W - 8:int(ztop)] = 0
    # arch voussoirs on the riser face
    if GW - 0.2 <= l < GW + 1.5:
        pass
# light-coloured arch ring where the tunnel meets walls
for x, y in zip(txs, tys):
    l = abs(lat[x, y])
    for z in range(W - 2, W + 16):
        if mat[x, y, z] == 0:
            continue
        r = np.hypot(l, max(0, z - (W + 9)) / 0.9) if z > W + 9 else l
        if GW - 0.1 < r < GW + 1.4:
            mat[x, y, z] = MASON
            col[x, y, z] = paint(hx('#f2dcb0') if (z // 2 + int(l)) % 2 else hx('#d9b88a'), 1, val=0.05)[0]
used |= tun
anchors['gate'] = {'p0': g0.tolist(), 'dir': gdir.tolist(), 'len': float(glen)}

# piers
pier_ths = [26.0, 33.0, 50.0, 57.0]
anchors['piers'] = []
for pth in pier_ths:
    p_in = np.array(world_of(1.06, np.radians(pth)))
    p_out = np.array(world_of(1.27, np.radians(pth)))
    dvec = p_out - p_in
    L_ = np.linalg.norm(dvec); dvec /= L_
    for s in np.arange(0, L_, 0.35):
        p = p_in + dvec * s
        for o in (-1.0, -0.3, 0.4, 1.0):
            q = p + np.array([-dvec[1], dvec[0]]) * o
            x, y = int(q[0]), int(q[1])
            mat[x, y, W + 1] = WOOD
            col[x, y, W + 1] = paint(hx('#9a6a45'), 1, val=0.1, hue=0.05)[0]
        if int(s) % 4 == 0:
            for o in (-1.2, 1.2):
                q = p + np.array([-dvec[1], dvec[0]]) * o
                x, y = int(q[0]), int(q[1])
                for z in range(W - 4, W + 3):
                    mat[x, y, z] = WOOD
                    col[x, y, z] = paint(hx('#6e4a30'), 1, val=0.1)[0]
    anchors['piers'].append({'in': p_in.tolist(), 'out': p_out.tolist(), 'dir': dvec.tolist()})

# market stalls on the quay + warehouses
qx, qy = np.nonzero(quay & ~used & (RHO < 0.995) & (RHO > 0.875))
order = rng.permutation(len(qx))
AWN = [('#d6453a', '#f3e6cf'), ('#e9b23c', '#f6efdc'), ('#2f8c8a', '#f1e7cf'), ('#d86a2a', '#f7e3b8'), ('#3f6aa8', '#f3e8d0')]
for i in order:
    x, y = qx[i], qy[i]
    if rng.random() < 0.5:
        if used[x - 2:x + 3, y - 2:y + 3].any() or not quay[x - 2:x + 3, y - 2:y + 3].all():
            continue
        if abs(lat[x, y]) < GW + 3 and along[x, y] < glen + 2:
            continue
        a, b = AWN[rng.integers(len(AWN))]
        zb = QUAY_Z
        for (px_, py_) in ((x - 1, y - 1), (x + 1, y - 1), (x - 1, y + 1), (x + 1, y + 1)):
            box(px_, px_ + 1, py_, py_ + 1, zb, zb + 2, WOOD, hx('#7a5236'))
        for xx in range(x - 1, x + 2):
            for yy in range(y - 1, y + 2):
                c = a if (xx + yy) % 2 == 0 else b
                box(xx, xx + 1, yy, yy + 1, zb + 2, zb + 3, CLOTH, hx(c), val=0.06, hue=0.04)
        # goods
        box(x, x + 1, y, y + 1, zb, zb + 1, FRUIT, hx(['#f08a2a', '#e8c040', '#b8452e', '#8fae3a'][rng.integers(4)]), val=0.15)
        used[x - 2:x + 3, y - 2:y + 3] = True
# warehouses on the inner part of the quay against the cliff
for th in np.linspace(np.radians(HARB0 + 3), np.radians(HARB1 - 3), 40):
    rr = 0.875
    x, y = world_of(rr, th)
    w, d = int(rng.integers(4, 7)), int(rng.integers(4, 6))
    x0, y0 = int(x - w / 2), int(y - d / 2)
    sl = (slice(x0 - 1, x0 + w + 1), slice(y0 - 1, y0 + d + 1))
    if used[sl].any() or not (quay[sl] | (RING[sl] >= 1)).all() or (TOPZ[x0:x0 + w, y0:y0 + d] != QUAY_Z).any():
        continue
    put_house(x0, x0 + w, y0, y0 + d, QUAY_Z, int(rng.integers(4, 7)), wallc=['#e8c89a', '#d9a77a', '#efd9b5'][rng.integers(3)], chimney=rng.random() < 0.3)

# ---------------------------------------------------------------- turtle head, neck, flippers (SDF)
def seg_dist(p, a, b):
    ab = b - a
    t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1), t


def local(gx, gy, gz):
    dx, dy = gx + 0.5 - TC[0], gy + 0.5 - TC[1]
    return np.stack([dx * HD[0] + dy * HD[1], dx * LV[0] + dy * LV[1], gz + 0.5], 1)


def fill_region(bb_uv, zr, sdf_fn, color_fn, m=SKIN):
    # bb in local coords -> world bbox
    corners = [tw(u, v) for u in bb_uv[0] for v in bb_uv[1]]
    xs_ = [c[0] for c in corners]; ys_ = [c[1] for c in corners]
    x0, x1 = max(0, int(min(xs_)) - 1), min(NX, int(max(xs_)) + 2)
    y0, y1 = max(0, int(min(ys_)) - 1), min(NY, int(max(ys_)) + 2)
    g = np.mgrid[x0:x1, y0:y1, zr[0]:zr[1]].reshape(3, -1)
    p = local(g[0], g[1], g[2])
    d = sdf_fn(p)
    ok = d < 0
    g = g[:, ok]; p = p[ok]; d = d[ok]
    keep = mat[g[0], g[1], g[2]] == 0
    g = g[:, keep]; p = p[keep]; d = d[keep]
    c = color_fn(p, d)
    setv(g[0], g[1], g[2], m, paint(c, len(d), val=0.035, hue=0.03, broken=0.03, accents=['#d9b45a', '#3f6f6a', '#a0785a']))
    return g, p


def scale_colors(p, cell, seeds_seed, base_a, base_b, seam_c, seam_w=0.18):
    r = np.random.default_rng(seeds_seed)
    lo, hi = p.min(0) - cell, p.max(0) + cell
    n = int(np.prod((hi - lo) / cell) * 1.0) + 10
    seeds = lo + r.random((n, 3)) * (hi - lo)
    tree = cKDTree(seeds)
    dd, ii = tree.query(p, k=2)
    edge = (dd[:, 1] - dd[:, 0]) < seam_w * cell
    t = r.random(n)[ii[:, 0]]
    c = base_a[None] * (1 - t[:, None]) + base_b[None] * t[:, None]
    # paler centres
    cen = np.clip(1 - dd[:, 0] / (cell * 0.7), 0, 1)
    c = c * (0.85 + 0.25 * cen[:, None])
    c[edge] = seam_c
    return c


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


HA = np.array([0.12, 0.99]); HA /= np.linalg.norm(HA)     # head axis (local u,v): turned to its right, 3/4 profile
HB = np.array([-HA[1], HA[0]])                              # head side that faces the camera
if HB @ np.array([0.891, -0.454]) < 0:
    HB = -HB
NECK0 = np.array([58.0, -16.0, W + 1.0])
NECK1 = np.array([98.0, -14.0, W + 4.0])
HEAD_C = np.array([NECK1[0] + HA[0] * 12.0 + 3.0, NECK1[1] + HA[1] * 12.0, W + 7.0])


def hloc(p):
    q = p - HEAD_C
    a_ = q[:, 0] * HA[0] + q[:, 1] * HA[1]
    b_ = q[:, 0] * HB[0] + q[:, 1] * HB[1]
    return a_, b_, q[:, 2]


def ell(p, c, r):
    q = (p - c) / r
    return (np.linalg.norm(q, axis=1) - 1) * r.min()


def head_sdf(p):
    a_, b_, z_ = hloc(p)
    h3 = np.stack([a_, b_, z_], 1)
    cran = ell(h3, np.array([0.0, 0, 0]), np.array([19.0, 14.5, 12.5]))
    snout = ell(h3, np.array([14.0, 0, -1.5]), np.array([12.5, 9.5, 9.5]))
    jaw = ell(h3, np.array([6.0, 0, -6.0]), np.array([18.0, 12.5, 6.5]))
    dn, _ = seg_dist(p, NECK0, NECK1)
    dn = dn - 13.0
    d = smin(cran, snout, 4.0)
    d = smin(d, jaw, 3.0)
    d = smin(d, dn, 6.0)
    return d


def head_col(p, d):
    a_, b_, z_ = hloc(p)
    n = len(p)
    rr = np.random.default_rng(5)
    # olive-bronze skin, warmer on the crown
    base = np.tile(hx('#6e5f30'), (n, 1))
    c = base * (0.9 + 0.2 * np.clip(z_ / 10, 0, 1))[:, None]
    # large crown plates with pale seams
    plates = scale_colors(p, 5.0, 11, hx('#76632f'), hx('#8a7036'), hx('#cdb57a'), 0.09)
    crown = z_ > 6.5
    c[crown] = plates[crown]
    # neck: loose folded skin, paler and greener
    neck = a_ < -16
    c[neck] = scale_colors(p, 3.0, 13, hx('#7a7440'), hx('#8c8048'), hx('#a89a62'), 0.12)[neck]
    # cream jaw and throat
    low = z_ < -6.0
    c[low] = hx('#dcc58c') * 0.8 + c[low] * 0.2
    # mouth line (gentle smile from beak back to below the eye)
    mz = -4.0 + 0.0035 * (26 - a_) ** 2 * 0.0 - 0.05 * (a_ - 10)
    mouth = (np.abs(z_ - mz) < 0.75) & (a_ > -6) & (a_ < 27)
    c[mouth] = hx('#2a2015')
    # hooked beak tip darker horn
    beak = (a_ > 23.0)
    c[beak] = hx('#4e3f24') * 0.7 + c[beak] * 0.3
    # nostril on the camera side
    nn = (np.linalg.norm(np.stack([a_ - 24.0, b_ - 3.0, z_ - 4.0], 1), axis=1) < 1.3) | (np.linalg.norm(np.stack([a_ - 24.0, b_ + 3.0, z_ - 4.0], 1), axis=1) < 1.3)
    c[nn] = hx('#1d1610')
    # closed eyes on both sides: sunken socket, heavy pale lid, dark crease
    for side in (-1, 1):
        ea, ez = 8.0, 4.5
        da, dz = a_ - ea, z_ - ez
        r = np.sqrt((da / 6.2) ** 2 + (dz / 3.8) ** 2)
        near = (np.sign(b_) == side) & (np.abs(b_) > 7.0)
        sock = near & (r < 1.38) & (r > 1.0)
        lid = near & (r <= 1.0)
        crease = near & (r <= 1.05) & (np.abs(dz - (-0.3 - 0.045 * da ** 2)) < 0.7)
        lash = near & (r <= 1.05) & (np.abs(dz - (-0.3 - 0.045 * da ** 2) + 1.2) < 0.55)
        c[sock] = hx('#3a2c1a')
        c[lid] = hx('#b9a066')
        c[lash] = hx('#8a6f40')
        c[crease] = hx('#140f0a')
    return c


fill_region(((45, 140), (-40, 60)), (W - 12, W + 26), head_sdf, head_col)


def flipper_sdf_factory(pts, radii, flat=2.3):
    pts = [np.array(q) for q in pts]

    def f(p):
        best = np.full(len(p), 1e9)
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            ab = b - a
            pp = p.copy()
            t = np.clip(((pp - a) @ ab) / (ab @ ab), 0, 1)
            cpt = a + t[:, None] * ab
            q = pp - cpt
            q[:, 2] *= flat
            r = radii[i] * (1 - t) + radii[i + 1] * t
            dd = np.linalg.norm(q, axis=1) - r
            best = np.minimum(best, dd)
        return best
    return f


def flip_col(p, d):
    return scale_colors(p, 3.2, 21, hx('#55552c'), hx('#76683a'), hx('#bfae78'), 0.12)


flips = [
    ([(52, 46, W - 3), (88, 72, W - 1.2), (126, 56, W - 1.4)], [9.5, 7.5, 3.6]),     # right front: harbour mole
    ([(52, -50, W - 3.0), (82, -86, W - 2.6), (104, -118, W - 3.2)], [10.0, 8.0, 3.6]),   # left front
    ([(-55, 40, W - 4.6), (-86, 70, W - 4.4)], [8.5, 4.0]),
    ([(-55, -40, W - 4.6), (-86, -70, W - 4.4)], [8.5, 4.0]),
    ([(-72, 0, W - 4), (-96, 0, W - 4.5)], [5.0, 1.5]),
]
for pts, radii in flips:
    us = [q[0] for q in pts]; vs = [q[1] for q in pts]
    fill_region(((min(us) - 12, max(us) + 12), (min(vs) - 12, max(vs) + 12)), (W - 16, W + 6),
                flipper_sdf_factory(pts, radii), flip_col)

# plastron under the shell
def plas_sdf(p):
    return (np.sqrt((p[:, 0] / 78) ** 2 + (p[:, 1] / 63) ** 2 + ((p[:, 2] - (W - 6)) / 9) ** 2) - 1) * 9


fill_region(((-80, 80), (-66, 66)), (W - 16, W - 2), plas_sdf, lambda p, d: np.tile(hx('#b49a5a'), (len(p), 1)), m=SHELL)

# beacon on the mole tip + walkway on the flipper
tipx, tipy = tw(122, 55)
tipx, tipy = int(tipx), int(tipy)
ztop_f = W + 2
for z in range(W - 2, W + 3):
    if mat[tipx, tipy, z]:
        ztop_f = z + 1
put_tower(tipx + 0.5, tipy + 0.5, 3, ztop_f, 9, 'pyramid', '#c4532d', '#f2e4c8')
# lamp at top of beacon
bz = ztop_f + 9
mat[tipx - 1:tipx + 2, tipy - 1:tipy + 2, bz] = TOWER
for (dx_, dy_) in ((-1, 0), (0, -1)):
    mat[tipx + dx_, tipy + dy_, bz - 2] = LAMP
    col[tipx + dx_, tipy + dy_, bz - 2] = paint(hx('#ffd27a'), 1)[0]
anchors['lamps'].append([tipx + 0.5, tipy + 0.5, bz - 1.5])

# tiny figure in red on the turtle's head, with a lantern
fx, fy = tw(HEAD_C[0] - HA[0] * 3, HEAD_C[1] - HA[1] * 3)
fx, fy = int(fx), int(fy)
fz = W
while mat[fx, fy, fz]:
    fz += 1
mat[fx, fy, fz:fz + 2] = FIG; col[fx, fy, fz] = paint(hx('#c8322a'), 1)[0]; col[fx, fy, fz + 1] = paint(hx('#d83a2e'), 1)[0]
mat[fx, fy, fz + 2] = FIG; col[fx, fy, fz + 2] = paint(hx('#f0c8a0'), 1)[0]
lx, ly = fx - 1, fy
mat[lx, ly, fz + 1] = LAMP; col[lx, ly, fz + 1] = paint(hx('#ffcc66'), 1)[0]
anchors['lamps'].append([lx + 0.5, ly + 0.5, fz + 1.5])
anchors['figure'] = [fx + 0.5, fy + 0.5, fz]

# ---------------------------------------------------------------- cart rings (roads)
for k in (0, 1, 2, 3):
    rr = BOUNDS[k] - 0.024
    anchors['carts'].append({'ring': k, 'rho': rr, 'z': ZTOP[k]})

anchors['A_SH'] = A_SH; anchors['B_SH'] = B_SH; anchors['harb'] = [HARB0, HARB1]

np.savez_compressed(os.path.join(HERE, 'work', 'scene.npz'), mat=mat, col=col)
json.dump(anchors, open(os.path.join(HERE, 'work', 'anchors.json'), 'w'), indent=1)
print('voxels', (mat > 0).sum(), 'chimneys', len(anchors['chimneys']), 'windmills', len(anchors['windmills']))
