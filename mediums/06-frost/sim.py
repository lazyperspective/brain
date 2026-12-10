"""Fern-frost growth simulation.

Grows dendritic ice crystals (stems -> side branches -> barbs at 60 degrees)
tip by tip in time steps, with an occupancy grid so crystals compete for space
and a guide field that shapes the colony into a frozen forest and a stag.
Every recorded segment keeps its birth time and its parent, so the renderer can
replay growth along the real branching fronts.
"""
import numpy as np, numba as nb, math, time, os
from scipy import ndimage as ndi

W, H = 1080, 1920
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')

TREE, STAG, GROUND, STAR, CORNER, ANTLER, SKY = range(7)
NM, NL = 7, 4


@nb.njit(cache=True)
def angdiff(a, b):
    d = b - a
    while d > math.pi:
        d -= 2 * math.pi
    while d < -math.pi:
        d += 2 * math.pi
    return d


@nb.njit(cache=True)
def simulate(G, occ, seeds, paths, pstart, plen,
             P_spd, P_wid, P_spc, P_cang, P_mlo, P_mhi, P_droop, P_nz, P_fork,
             P_pair, P_maxlev, P_ignmask, P_curv, rngseed, maxit, NB, NS):
    np.random.seed(rngseed)
    Hh, Ww = G.shape
    bx = np.zeros(NB); by = np.zeros(NB); ba = np.zeros(NB)
    blev = np.zeros(NB, np.int32); bmode = np.zeros(NB, np.int32)
    bpath = np.full(NB, -1, np.int32); bcur = np.zeros(NB, np.int32)
    bpar = np.full(NB, -1, np.int32); bgp = np.full(NB, -1, np.int32)
    bseg = np.full(NB, -1, np.int32); blen = np.zeros(NB); bmax = np.zeros(NB)
    bnext = np.zeros(NB); bside = np.ones(NB); bthr = np.zeros(NB)
    bcurv = np.zeros(NB); bstop = np.zeros(NB); broot = np.zeros(NB, np.int32)
    brx = np.zeros(NB); bry = np.zeros(NB); bscl = np.ones(NB)

    sx0 = np.zeros(NS, np.float32); sy0 = np.zeros(NS, np.float32)
    sx1 = np.zeros(NS, np.float32); sy1 = np.zeros(NS, np.float32)
    st = np.zeros(NS, np.float32); sw = np.zeros(NS, np.float32)
    slev = np.zeros(NS, np.int8); spar = np.full(NS, -1, np.int32)
    sbr = np.zeros(NS, np.int32); slen = np.zeros(NS, np.float32)
    sroot = np.zeros(NS, np.int32)

    act = np.zeros(NB, np.int32); nxt = np.zeros(NB, np.int32)
    nact = 0; nb_ = 0; ns = 0; sp = 0
    nseeds = seeds.shape[0]
    for it in range(maxit):
        while sp < nseeds and seeds[sp, 6] <= it:
            i = nb_; nb_ += 1
            bx[i] = seeds[sp, 0]; by[i] = seeds[sp, 1]; ba[i] = seeds[sp, 2]
            bmode[i] = int(seeds[sp, 3]); blev[i] = int(seeds[sp, 4])
            bpath[i] = int(seeds[sp, 5]); bstop[i] = seeds[sp, 7]
            broot[i] = int(seeds[sp, 8]); bscl[i] = seeds[sp, 9]
            m = bmode[i]; L = blev[i]
            bmax[i] = seeds[sp, 10]
            bnext[i] = P_spc[m, L] * bscl[i] * (0.3 + 0.7 * np.random.random())
            bthr[i] = 0.3 + 0.35 * np.random.random()
            bcurv[i] = np.random.normal() * P_curv[m, L]
            bside[i] = 1.0 if np.random.random() < 0.5 else -1.0
            brx[i] = bx[i]; bry[i] = by[i]
            act[nact] = i; nact += 1
            sp += 1
        if nact == 0 and sp >= nseeds:
            break
        nn = 0
        for k in range(nact):
            i = act[k]
            m = bmode[i]; L = blev[i]
            if it >= bstop[i]:
                continue
            spd = P_spd[m, L]
            a = ba[i]
            guided = bpath[i] >= 0
            if guided:
                p0 = pstart[bpath[i]]; n = plen[bpath[i]]
                c = bcur[i]
                la = 10.0
                while c < n - 1:
                    dx = paths[p0 + c, 0] - bx[i]; dy = paths[p0 + c, 1] - by[i]
                    if dx * dx + dy * dy < la * la:
                        c += 1
                    else:
                        break
                bcur[i] = c
                dx = paths[p0 + c, 0] - bx[i]; dy = paths[p0 + c, 1] - by[i]
                if c >= n - 1 and dx * dx + dy * dy < 100.0:
                    continue
                des = math.atan2(dy, dx)
                d = angdiff(a, des)
                if d > 0.3: d = 0.3
                if d < -0.3: d = -0.3
                a += d + np.random.normal() * P_nz[m, L]
            else:
                a += bcurv[i] * spd + np.random.normal() * P_nz[m, L] * math.sqrt(spd)
                dr = P_droop[m, L]
                if dr != 0.0:
                    d = angdiff(a, 0.5 * math.pi)
                    s = 1.0 if d > 0 else -1.0
                    mag = abs(d)
                    if mag > 1.0: mag = 1.0
                    a += dr * spd * s * mag
            ca = math.cos(a); sa = math.sin(a)
            nx = bx[i] + spd * ca; ny = by[i] + spd * sa
            if nx < 1 or ny < 1 or nx >= Ww - 2 or ny >= Hh - 2:
                continue
            if (not guided) and P_ignmask[m] == 0:
                if G[int(ny), int(nx)] < bthr[i]:
                    continue
            if guided and m == 0 and G[int(ny), int(nx)] < 0.05 and blen[i] > 30:
                continue
            wv = P_wid[m, L] * bscl[i]
            if (not guided) and blen[i] > 2.0:
                hit = False
                for q in range(2):
                    la = (spd + 1.2 + 0.5 * wv) * (0.55 if q == 0 else 1.0)
                    cx = int(bx[i] + la * ca + 0.5); cy = int(by[i] + la * sa + 0.5)
                    if cx < 0 or cy < 0 or cx >= Ww or cy >= Hh:
                        continue
                    v = occ[cy, cx] - 1
                    if v >= 0 and v != i and v != bpar[i] and v != bgp[i] and bpar[v] != i:
                        hit = True
                if hit:
                    continue
            bx[i] = nx; by[i] = ny; ba[i] = a
            blen[i] += spd
            rr = 0.5 * wv + 0.6
            ir = int(rr + 1)
            for yy in range(int(ny) - ir, int(ny) + ir + 1):
                for xx in range(int(nx) - ir, int(nx) + ir + 1):
                    if 0 <= xx < Ww and 0 <= yy < Hh:
                        if (xx - nx) ** 2 + (yy - ny) ** 2 <= rr * rr:
                            occ[yy, xx] = i + 1
            finished = blen[i] >= bmax[i]
            dxr = nx - brx[i]; dyr = ny - bry[i]
            if dxr * dxr + dyr * dyr >= 1.4 * 1.4 or finished:
                if ns < NS:
                    sx0[ns] = brx[i]; sy0[ns] = bry[i]; sx1[ns] = nx; sy1[ns] = ny
                    st[ns] = it; sw[ns] = wv; slev[ns] = L; spar[ns] = bseg[i]
                    sbr[ns] = i; slen[ns] = blen[i]; sroot[ns] = broot[i]
                    bseg[i] = ns; ns += 1
                brx[i] = nx; bry[i] = ny
            if finished:
                continue
            while blen[i] >= bnext[i] and L < P_maxlev[m]:
                bnext[i] += P_spc[m, L] * bscl[i] * (0.75 + 0.5 * np.random.random())
                npair = 2 if P_pair[m, L] == 1 else 1
                for pp in range(npair):
                    if nb_ >= NB:
                        break
                    if npair == 1:
                        bside[i] = -bside[i]
                        side = bside[i]
                    else:
                        side = 1.0 if pp == 0 else -1.0
                    cl = L + 1
                    ang = P_cang[m, L]
                    if np.random.random() < P_fork[m, L]:
                        cl = L
                    j = nb_; nb_ += 1
                    bx[j] = nx; by[j] = ny
                    ba[j] = a + side * ang * (1.0 + 0.05 * np.random.normal())
                    blev[j] = cl; bmode[j] = m; bpath[j] = -1
                    bpar[j] = i; bgp[j] = bpar[i]; bseg[j] = bseg[i]
                    blen[j] = 0.0
                    bscl[j] = bscl[i]
                    bmax[j] = (P_mlo[m, cl] + (P_mhi[m, cl] - P_mlo[m, cl]) * np.random.random()) * bscl[i]
                    bnext[j] = P_spc[m, cl] * bscl[i] * (0.4 + 0.6 * np.random.random())
                    bside[j] = side
                    bthr[j] = 0.3 + 0.35 * np.random.random()
                    bcurv[j] = np.random.normal() * P_curv[m, cl] + side * 0.0
                    bstop[j] = bstop[i]; broot[j] = broot[i]
                    brx[j] = nx; bry[j] = ny
                    nxt[nn] = j; nn += 1
            nxt[nn] = i; nn += 1
        for k in range(nn):
            act[k] = nxt[k]
        nact = nn
    return (sx0[:ns], sy0[:ns], sx1[:ns], sy1[:ns], st[:ns], sw[:ns], slev[:ns],
            spar[:ns], sbr[:ns], slen[:ns], sroot[:ns], blen[:nb_].copy(), it)


# ---------------------------------------------------------------- composition

def fbm(shape, scale, octaves=4, seed=0):
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, np.float32)
    amp = 1.0; tot = 0
    for o in range(octaves):
        s = scale / (2 ** o)
        gh, gw = int(shape[0] / s) + 3, int(shape[1] / s) + 3
        g = rng.standard_normal((gh, gw)).astype(np.float32)
        z = ndi.zoom(g, (s, s), order=3)
        out += amp * z[:shape[0], :shape[1]]
        tot += amp; amp *= 0.5
    return out / tot


def capsule_sdf(X, Y, a, b, ra, rb):
    ax, ay = a; bx_, by_ = b
    pax, pay = X - ax, Y - ay
    bax, bay = bx_ - ax, by_ - ay
    h = np.clip((pax * bax + pay * bay) / (bax * bax + bay * bay + 1e-9), 0, 1)
    d = np.hypot(pax - bax * h, pay - bay * h)
    return d - (ra + (rb - ra) * h)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def polyline(pts, step=3.0):
    pts = np.asarray(pts, float)
    out = [pts[0]]
    for p, q in zip(pts[:-1], pts[1:]):
        n = max(1, int(np.hypot(*(q - p)) / step))
        for t in np.linspace(0, 1, n + 1)[1:]:
            out.append(p + (q - p) * t)
    return np.array(out)


def smooth_path(pts, n=200):
    """Catmull-Rom through control points."""
    P = np.asarray(pts, float)
    P = np.vstack([P[0] * 2 - P[1], P, P[-1] * 2 - P[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        seg = max(2, int(np.hypot(*(p2 - p1)) / 3))
        for t in np.linspace(0, 1, seg, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2])
    return np.array(out)


def path_len(p):
    return float(np.sum(np.hypot(*np.diff(p, axis=0).T)))


def build():
    rng = np.random.default_rng(7)
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    n1 = fbm((H, W), 60, 4, seed=1)
    n2 = fbm((H, W), 18, 3, seed=2)

    # ---------------- stag (facing left), capsules: (a, b, ra, rb)
    body = [((470, 1262), (790, 1246), 92, 86),     # torso
            ((478, 1268), (478, 1268), 102, 102),   # deep chest
            ((790, 1236), (790, 1236), 90, 90),     # rump
            ((520, 1188), (610, 1180), 40, 34),     # withers
            ((470, 1225), (418, 1080), 76, 56),     # neck (arched)
            ((418, 1080), (378, 990), 56, 44),
            ((382, 962), (300, 996), 44, 27),       # head
            ((372, 952), (372, 952), 38, 38),       # forehead
            ((362, 994), (298, 1010), 30, 20),      # jaw
            ((300, 996), (256, 1012), 27, 19),      # muzzle
            ((400, 950), (456, 916), 13, 4),        # ears
            ((390, 944), (428, 904), 11, 4),
            ((468, 1320), (482, 1462), 34, 14),     # near front leg
            ((482, 1462), (470, 1572), 13, 10),
            ((470, 1572), (462, 1594), 10, 9),
            ((512, 1322), (526, 1464), 28, 13),     # far front leg
            ((526, 1464), (518, 1574), 12, 9),
            ((518, 1574), (510, 1594), 9, 8),
            ((792, 1262), (796, 1372), 70, 40),     # near hind: thigh
            ((796, 1372), (822, 1468), 38, 15),     #   gaskin -> hock
            ((822, 1468), (804, 1594), 14, 9),      #   cannon
            ((748, 1282), (758, 1382), 52, 30),     # far hind
            ((758, 1382), (780, 1474), 28, 13),
            ((780, 1474), (768, 1594), 12, 8),
            ((852, 1206), (864, 1240), 11, 6),      # tail
            ]
    sd = np.full((H, W), 1e4, np.float32)
    for a, b, ra, rb in body:
        sd = smin(sd, capsule_sdf(X, Y, a, b, ra, rb), 12.0)
    stag_sdf = sd + 2.0 * n2

    # antlers ("royal" crown, the low sun sits between the beams)
    near_beam = [(378, 948), (390, 880), (408, 812), (417, 742), (410, 672), (424, 612), (448, 562)]
    far_beam = [(404, 944), (440, 882), (490, 822), (538, 762), (562, 692), (568, 622), (598, 572)]
    tines = [
        ('n', [(384, 922), (345, 896), (302, 880)]),            # brow
        ('n', [(394, 862), (352, 838), (322, 832)]),            # bez
        ('n', [(414, 772), (372, 744), (350, 712)]),            # trez
        ('n', [(412, 654), (384, 616), (372, 574)]),            # crown
        ('n', [(424, 612), (416, 562), (424, 520)]),
        ('n', [(440, 576), (470, 538), (484, 500)]),
        ('f', [(414, 926), (388, 892), (374, 860)]),
        ('f', [(452, 866), (428, 834), (418, 804)]),
        ('f', [(536, 764), (520, 722), (518, 686)]),
        ('f', [(566, 662), (552, 616), (554, 574)]),
        ('f', [(570, 624), (604, 590), (616, 548)]),
        ('f', [(596, 576), (640, 560), (668, 530)]),
    ]
    ant_paths = [smooth_path(near_beam), smooth_path(far_beam)]
    ant_kind = ['beam', 'beam']
    for b, pts in tines:
        ant_paths.append(smooth_path(pts)); ant_kind.append(b)
    ant_sdf = np.full((H, W), 1e4, np.float32)
    for pi, p in enumerate(ant_paths):
        n = len(p)
        for k in range(n - 1):
            u0, u1 = k / (n - 1), (k + 1) / (n - 1)
            r0 = (15 - 7 * u0) if pi < 2 else (11 - 6 * u0)
            r1 = (15 - 7 * u1) if pi < 2 else (11 - 6 * u1)
            x0, y0 = p[k]; x1, y1 = p[k + 1]
            bb = (slice(int(max(0, min(y0, y1) - 25)), int(min(H, max(y0, y1) + 25))),
                  slice(int(max(0, min(x0, x1) - 25)), int(min(W, max(x0, x1) + 25))))
            ant_sdf[bb] = np.minimum(ant_sdf[bb], capsule_sdf(X[bb], Y[bb], p[k], p[k + 1], r0, r1))
    figure_sdf = np.minimum(stag_sdf, ant_sdf)
    halo = np.clip((figure_sdf - 9.0) / 12.0, 0, 1)   # 0 near the figure, 1 away

    G = np.zeros((H, W), np.float32)
    G = np.maximum(G, (stag_sdf < 0).astype(np.float32))
    G = np.maximum(G, (ant_sdf < 0).astype(np.float32))
    G[np.hypot(X - 352, Y - 966) < 6.5] = 0.0          # the eye stays clear glass

    # ---------------- ground band
    gx = np.arange(W)
    ground_y = 1592 + 22 * np.sin(gx / 140.0 + 1.3) + 14 * np.sin(gx / 53.0) + 30 * fbm((1, W), 120, 3, 5)[0]
    ground = (Y > ground_y[None, :] + 6 * n2).astype(np.float32)
    G = np.maximum(G, ground * halo)

    # ---------------- trees: (x, base_y, height, half-width, scale)
    trees = [(70, 1700, 1380, 230, 1.15), (1010, 1700, 1520, 240, 1.15),
             (215, 1640, 820, 150, 0.9), (905, 1650, 980, 170, 0.95),
             (300, 1615, 520, 95, 0.75), (842, 1625, 560, 100, 0.75),
             (150, 1612, 380, 70, 0.65), (650, 1610, 330, 60, 0.6),
             (960, 1612, 360, 66, 0.65), (585, 1606, 250, 45, 0.55),
             (370, 1606, 270, 50, 0.55)]
    treeG = np.zeros((H, W), np.float32)
    tree_paths = []
    for (tx, ty, th, tw, sc) in trees:
        u = (ty - Y) / th
        valid = (u > -0.05) & (u < 1.0)
        tiers = 7 + int(th / 180)
        saw = (u * tiers) % 1.0
        hw = tw * np.clip(1 - u, 0, 1) ** 0.95 * (0.72 + 0.28 * saw ** 0.7) + 6
        hw = hw * (1 + 0.12 * n1)
        m = (np.abs(X - tx) < hw) & valid
        treeG = np.maximum(treeG, m.astype(np.float32))
        sway = rng.uniform(-1, 1)
        ph = rng.uniform(0, 6.28)
        pts = [(tx + sway * 9 * np.sin(t * 4.5 + ph) + 5 * np.sin(t * 11 + 2 * ph), ty - t * th) for t in np.linspace(0, 1, 16)]
        tp = smooth_path(pts)
        fs = figure_sdf[np.clip(tp[:, 1].astype(int), 0, H - 1), np.clip(tp[:, 0].astype(int), 0, W - 1)]
        bad = np.nonzero(fs < 18)[0]
        if len(bad):
            tp = tp[:max(2, bad[0])]
        tree_paths.append(tp)
    G = np.maximum(G, treeG * halo)

    # ---------------- top corners / edges (window frame frost)
    cornerG = np.zeros((H, W), np.float32)
    dtl = np.hypot(X, Y) - (230 + 70 * n1)
    dtr = np.hypot(X - W, Y) - (260 + 70 * n1)
    top = Y - (55 + 35 * n1)
    cornerG = np.maximum(cornerG, ((dtl < 0) | (dtr < 0) | (top < 0)).astype(np.float32))
    G = np.maximum(G, cornerG * halo)

    # ---------------- seeds
    # columns: x,y,angle,mode,level,path,t_seed,t_stop,root_id,scale,maxlen
    seeds = []
    paths = []
    root_delay = []

    def add_path(p):
        paths.append(np.asarray(p, np.float32))
        return len(paths) - 1

    def add_seed(x, y, ang, mode, path=-1, t0=0, tstop=1e9, scale=1.0, maxlen=1e9, level=0, delay=0.0):
        rid = len(root_delay)
        root_delay.append(delay)
        seeds.append([x, y, ang, mode, level, path, t0, tstop, rid, scale, maxlen])

    # stag: grows from the chest.  Body stems: 3 horizontal feathers chest->rump
    STAG_T0 = 0
    v0 = 2.0

    def stag_stem(pts, t0, mode=STAG, scale=1.0):
        p = smooth_path(pts) if len(pts) > 2 else polyline(pts)
        pid = add_path(p)
        ang = math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])
        add_seed(p[0][0], p[0][1], ang, mode, pid, STAG_T0 + t0, 1e9, scale, 1e9, 0, t0)
        return path_len(p)

    stag_stem([(452, 1250), (560, 1262), (680, 1258), (800, 1240), (858, 1215)], 0)        # mid body
    stag_stem([(470, 1200), (540, 1180), (650, 1178), (760, 1186), (845, 1200)], 10)       # spine
    stag_stem([(452, 1312), (560, 1340), (680, 1338), (770, 1310)], 14)                    # belly
    stag_stem([(480, 1250), (440, 1150), (405, 1060), (382, 985)], 4)                      # neck
    stag_stem([(386, 975), (340, 985), (296, 998), (258, 1010)], 4 + 135)                  # head
    stag_stem([(400, 955), (452, 918)], 150)                                               # ears
    stag_stem([(392, 948), (426, 906)], 155)
    stag_stem([(468, 1300), (482, 1462), (470, 1572), (462, 1592)], 30)                    # legs
    stag_stem([(512, 1305), (526, 1464), (518, 1574), (510, 1592)], 40)
    stag_stem([(780, 1235), (796, 1372), (822, 1468), (804, 1592)], 150)
    stag_stem([(740, 1255), (758, 1382), (780, 1474), (768, 1592)], 135)
    stag_stem([(850, 1200), (864, 1240)], 200)
    # antlers
    ant_t0 = 175
    beam_t = {}
    for pi, (p, kind) in enumerate(zip(ant_paths, ant_kind)):
        if kind == 'beam':
            t0 = ant_t0 + (0 if pi == 0 else 6)
            pid = add_path(p)
            ang = math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])
            add_seed(p[0][0], p[0][1], ang, ANTLER, pid, t0, 1e9, 1.0, 1e9, 0, t0)
            beam_t['n' if pi == 0 else 'f'] = (p, t0)
    for pi, (p, kind) in enumerate(zip(ant_paths, ant_kind)):
        if kind == 'beam':
            continue
        bp, bt0 = beam_t[kind]
        d = np.hypot(bp[:, 0] - p[0][0], bp[:, 1] - p[0][1])
        k = int(np.argmin(d))
        arc = path_len(bp[:k + 1])
        t0 = bt0 + arc / 1.6 + 4
        pid = add_path(p)
        ang = math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])
        add_seed(p[0][0], p[0][1], ang, ANTLER, pid, t0, 1e9, 0.85, 1e9, 0, t0)

    # trees
    for (tx, ty, th, tw, sc), p in zip(trees, tree_paths):
        pid = add_path(p)
        t0 = rng.uniform(0, 30)
        add_seed(p[0][0], min(p[0][1], H - 3), -math.pi / 2, TREE, pid, t0, t0 + th / v0 + 40, sc, 1e9, 0,
                 rng.uniform(0, 60))
    # ground carpet: seeds along the bottom edge and scattered nuclei in the band
    for x in np.arange(6, W - 6, 26):
        x2 = x + rng.uniform(-10, 10)
        ang = -math.pi / 2 + rng.uniform(-0.8, 0.8)
        add_seed(x2, H - 4, ang, GROUND, -1, rng.uniform(0, 60), 1e9, rng.uniform(0.8, 1.1),
                 rng.uniform(120, 420), 0, rng.uniform(0, 80))
    for _ in range(40):
        x2 = rng.uniform(10, W - 10); y2 = rng.uniform(1700, H - 20)
        add_seed(x2, y2, rng.uniform(-math.pi, 0), GROUND, -1, rng.uniform(0, 80), 1e9, 0.8,
                 rng.uniform(60, 200), 0, rng.uniform(0, 80))
    # corners / top edge: feathers growing in from the frame
    for x in np.arange(5, W - 5, 34):
        add_seed(x + rng.uniform(-8, 8), 3, math.pi / 2 + rng.uniform(-0.7, 0.7), CORNER, -1,
                 rng.uniform(0, 60), 1e9, rng.uniform(0.7, 1.0), rng.uniform(60, 380), 0, rng.uniform(0, 60))
    for y in np.arange(5, 330, 30):
        add_seed(3, y, rng.uniform(-0.6, 0.6), CORNER, -1, rng.uniform(0, 60), 1e9, 0.85,
                 rng.uniform(80, 300), 0, rng.uniform(0, 60))
        add_seed(W - 4, y, math.pi + rng.uniform(-0.6, 0.6), CORNER, -1, rng.uniform(0, 60), 1e9, 0.85,
                 rng.uniform(80, 300), 0, rng.uniform(0, 60))
    # stellar crystals scattered on the open glass (only where nothing else grows)
    free = (G < 0.05) & (figure_sdf > 25)
    free = ndi.binary_erosion(free, iterations=18)
    cand = np.argwhere(free[::4, ::4]) * 4
    rng.shuffle(cand)
    placed = []
    for (cy, cx) in cand:
        if len(placed) > 40:
            break
        if cy > 1500:
            continue
        if all((cy - py) ** 2 + (cx - px) ** 2 > 120 ** 2 for py, px in placed):
            placed.append((cy, cx))
    for (cy, cx) in placed:
        r = rng.uniform(5, 26) * (1.0 if rng.random() < 0.7 else 0.5)
        a0 = rng.uniform(0, math.pi / 3)
        t0 = rng.uniform(0, 200)
        d = rng.uniform(0, 300)
        rid_first = len(root_delay)
        if rng.random() < 0.35:
            # a stray little fern feather instead of a star
            add_seed(cx + 0.5, cy + 0.5, rng.uniform(-math.pi, math.pi), SKY, -1, t0, 1e9, rng.uniform(0.5, 0.8),
                     rng.uniform(25, 70), 0, d)
            continue
        arms = 6
        for k in range(6):
            if arms == 3 and k % 2:
                continue
            add_seed(cx + 0.5, cy + 0.5, a0 + k * math.pi / 3, STAR, -1, t0, 1e9, r / 20.0,
                     r * rng.uniform(0.35, 1.1), 0, d)

    seeds = np.array(seeds, np.float64)
    order = np.argsort(seeds[:, 6], kind='stable')
    seeds = seeds[order]
    pstart = np.zeros(len(paths), np.int32); plen = np.zeros(len(paths), np.int32)
    flat = []
    o = 0
    for i, p in enumerate(paths):
        pstart[i] = o; plen[i] = len(p); o += len(p); flat.append(p)
    flat = np.vstack(flat).astype(np.float64)
    return dict(G=G, seeds=seeds, paths=flat, pstart=pstart, plen=plen,
                root_delay=np.array(root_delay, np.float32), stag_sdf=stag_sdf, ant_sdf=ant_sdf,
                figure_sdf=figure_sdf, ground=ground, treeG=treeG)


def params():
    z = lambda: np.zeros((NM, NL))
    P = dict(spd=z(), wid=z(), spc=z(), cang=z(), mlo=z(), mhi=z(), droop=z(), nz=z(), fork=z(),
             pair=np.zeros((NM, NL), np.int32), curv=z())
    maxlev = np.array([3, 3, 3, 2, 3, 2, 3], np.int32)
    ign = np.array([0, 0, 0, 1, 0, 0, 1], np.int32)
    d60 = math.radians(60)
    for m in range(NM):
        P['spd'][m] = [2.0, 0.8, 0.45, 0.35]
        P['wid'][m] = [3.0, 1.55, 0.95, 0.6]
        P['spc'][m] = [6.0, 4.2, 3.0, 3.0]
        P['cang'][m] = [d60, d60, d60, d60]
        P['mlo'][m] = [1e9, 30, 5, 2]
        P['mhi'][m] = [1e9, 120, 16, 6]
        P['nz'][m] = [0.02, 0.025, 0.03, 0.03]
        P['curv'][m] = [0.0, 0.002, 0.004, 0.0]
    # trees: near-horizontal drooping boughs
    P['spd'][TREE] = [2.0, 0.42, 0.3, 0.25]
    P['cang'][TREE] = [math.radians(74), d60, d60, d60]
    P['droop'][TREE] = [0, 0.0015, 0, 0]
    P['spc'][TREE] = [8.5, 3.6, 3.0, 3]
    P['mlo'][TREE] = [1e9, 400, 5, 2]
    P['mhi'][TREE] = [1e9, 400, 12, 4]
    P['wid'][TREE] = [2.0, 1.4, 0.9, 0.6]
    # stag: fur-like feathers, fill to the silhouette
    P['spd'][STAG] = [2.0, 0.9, 0.5, 0.35]
    P['cang'][STAG] = [math.radians(62), d60, d60, d60]
    P['spc'][STAG] = [4.2, 3.6, 3.0, 3]
    P['mlo'][STAG] = [1e9, 400, 5, 2]
    P['mhi'][STAG] = [1e9, 400, 12, 5]
    P['wid'][STAG] = [1.9, 1.45, 0.9, 0.6]
    # antlers: thick beam with short frosty barbs
    P['spd'][ANTLER] = [1.6, 0.45, 0.35, 0.3]
    P['wid'][ANTLER] = [4.4, 1.4, 0.9, 0.6]
    P['spc'][ANTLER] = [3.2, 3.0, 3, 3]
    P['cang'][ANTLER] = [math.radians(58), d60, d60, d60]
    P['mlo'][ANTLER] = [1e9, 6, 3, 2]
    P['mhi'][ANTLER] = [1e9, 22, 7, 3]
    # ground: wild branching hoar
    P['fork'][GROUND] = [0.0, 0.05, 0, 0]
    P['spd'][GROUND] = [1.6, 0.8, 0.45, 0.35]
    P['mlo'][GROUND] = [1e9, 40, 6, 2]
    P['mhi'][GROUND] = [1e9, 160, 18, 6]
    P['curv'][GROUND] = [0.004, 0.004, 0.004, 0]
    P['fork'][CORNER] = [0.0, 0.06, 0, 0]
    P['curv'][CORNER] = [0.004, 0.004, 0.004, 0]
    P['mhi'][CORNER] = [1e9, 140, 16, 6]
    P['curv'][SKY] = [0.006, 0.004, 0.004, 0]
    P['mhi'][SKY] = [1e9, 30, 10, 4]
    P['mlo'][SKY] = [1e9, 8, 4, 2]
    # stars
    P['spd'][STAR] = [0.6, 0.3, 0.25, 0.2]
    P['wid'][STAR] = [1.5, 0.8, 0.6, 0.5]
    P['spc'][STAR] = [3.0, 3.0, 3, 3]
    P['pair'][STAR] = [1, 0, 0, 0]
    P['mlo'][STAR] = [1e9, 2, 1, 1]
    P['mhi'][STAR] = [1e9, 8, 3, 2]
    P['nz'][STAR] = [0.005, 0.01, 0.01, 0.01]
    return P, maxlev, ign


def run():
    t = time.time()
    C = build()
    P, maxlev, ign = params()
    print('build', time.time() - t, 'seeds', len(C['seeds']))
    occ = np.zeros((H, W), np.int32)
    t = time.time()
    out = simulate(C['G'], occ, C['seeds'], C['paths'], C['pstart'], C['plen'],
                   P['spd'], P['wid'], P['spc'], P['cang'], P['mlo'], P['mhi'], P['droop'], P['nz'],
                   P['fork'], P['pair'], maxlev, ign, P['curv'], 11, 4000, 3_000_000, 6_000_000)
    names = ['x0', 'y0', 'x1', 'y1', 't', 'w', 'lev', 'par', 'br', 'len', 'root', 'blen', 'iters']
    D = {k: v for k, v in zip(names, out)}
    print('sim', time.time() - t, 'segs', len(D['x0']), 'branches', len(D['blen']), 'iters', D['iters'])
    D['root_delay'] = C['root_delay']
    for k in ('figure_sdf', 'stag_sdf', 'ground', 'G'):
        D[k] = C[k].astype(np.float16)
    np.savez_compressed(os.path.join(WORK, 'sim.npz'), **D)
    return D


if __name__ == '__main__':
    run()
