"""04 - The Yard. Orbital shipyard geometry (SDF), camera and static bake.

The bake ray-marches the ship, its dock lattice and the foreground girder once,
shades them into two ink-density channels (blue, orange) with edge
supersampling, and caches the result in work/.
"""
import numpy as np
from numba import njit, prange
from lib import noise3, fbm3, hash1

W1, H1 = 1080, 1920
FOCAL = 1750.0
CAM = np.array([0.0, 0.0, 0.0])
TARGET = np.array([0.0, 300.0, 1700.0])


def basis():
    f = TARGET - CAM; f /= np.linalg.norm(f)
    r = np.cross(np.array([0.0, 1.0, 0.0]), f); r /= np.linalg.norm(r)
    # slight roll for a more dynamic frame
    u = np.cross(f, r)
    roll = np.radians(-4.0)
    r2 = r * np.cos(roll) + u * np.sin(roll)
    u2 = np.cross(f, r2)
    return f, r2, u2


FWD, RIGHT, UP = basis()

# ship frame: nose up-left, leaning away
SHIP_O = np.array([150.0, 700.0, 2700.0])
_ay = np.array([0.8, 1.0, 0.25]); _ay /= np.linalg.norm(_ay)
_ax = np.cross(_ay, np.array([0, 0, 1.0])); _ax /= np.linalg.norm(_ax)
_az = np.cross(_ax, _ay)
SHIP_R = np.stack([_ax, _ay, _az])          # rows: local axes in world
SUN = np.array([0.756, -0.615, 0.226]); SUN /= np.linalg.norm(SUN)

# foreground girder (world)
GIR_A = np.array([16.0, -14.0, 8.0])
GIR_B = np.array([-7.26, -8.86, 52.34])
GIR_HW = 1.6


def project(p, scale=1.0):
    d = np.asarray(p, float) - CAM
    z = d @ FWD; x = d @ RIGHT; y = d @ UP
    f = FOCAL * scale
    return W1 * scale / 2 + f * x / z, H1 * scale / 2 - f * y / z, z


def to_ship(p):
    return SHIP_R @ (np.asarray(p, float) - SHIP_O)


def from_ship(q):
    return SHIP_O + SHIP_R.T @ np.asarray(q, float)


# ------------------------------------------------------------------ SDF ----
NFACE = 10
SECT = 2 * np.pi / NFACE


@njit(cache=True, fastmath=True, inline='always')
def hull_r(y):
    if y < -760.0:
        return 345.0
    if y < -260.0:
        return 318.0
    if y < 380.0:
        return 290.0
    t = (y - 380.0) / 640.0
    if t > 1.0:
        t = 1.0
    return 290.0 * (1.0 - t) ** 0.85 + 6.0


@njit(cache=True, fastmath=True, inline='always')
def sd_box2(x, y, bx, by):
    qx = abs(x) - bx; qy = abs(y) - by
    ox = max(qx, 0.0); oy = max(qy, 0.0)
    return np.sqrt(ox * ox + oy * oy) + min(max(qx, qy), 0.0)


@njit(cache=True, fastmath=True, inline='always')
def sd_box3(x, y, z, bx, by, bz):
    qx = abs(x) - bx; qy = abs(y) - by; qz = abs(z) - bz
    ox = max(qx, 0.0); oy = max(qy, 0.0); oz = max(qz, 0.0)
    return np.sqrt(ox * ox + oy * oy + oz * oz) + min(max(qx, max(qy, qz)), 0.0)


@njit(cache=True, fastmath=True)
def plate_limit(face, ucell):
    # plated below this y; ragged per face/column
    return 120.0 + 420.0 * hash1(face * 131 + ucell * 7 + 3) - 260.0 * hash1(face * 17 + 5)


@njit(cache=True, fastmath=True)
def sd_ship(x, y, z):
    """returns (dist, material, cell id)  mat 1 hull plate, 2 rib/frame, 3 core, 4 dock, 5 engine"""
    rho = np.sqrt(x * x + z * z)
    a = np.arctan2(x, z)
    face = int(np.floor((a + np.pi + SECT * 0.5) / SECT))
    ap = (a + np.pi + SECT * 0.5) - face * SECT - SECT * 0.5
    face = face % NFACE
    radial = rho * np.cos(ap)
    u = rho * np.sin(ap)
    r = hull_r(y)
    best = 1e9; mat = 0; cid = 0.0
    # ---------------- engine nozzles at the stern
    if y < -900.0:
        for k in range(5):
            if k == 0:
                cx = 0.0; cz = 0.0; rr = 120.0
            else:
                an = k * 1.5708 + 0.785
                cx = np.sin(an) * 190.0; cz = np.cos(an) * 190.0; rr = 85.0
            dx = x - cx; dz = z - cz
            q = np.sqrt(dx * dx + dz * dz)
            # bell: radius grows downward
            yy = -y - 1000.0
            bell = rr * (0.75 + 0.35 * min(max(yy / 160.0, 0.0), 1.0))
            dn = max(abs(q - bell) - 6.0, abs(yy - 70.0) - 90.0)
            if dn < best:
                best = dn; mat = 5; cid = k
    dcap = abs(y) - 1000.0
    # ---------------- stern fins: three radial blades with stepped edges
    if y < -150.0:
        afin = (a / (2 * np.pi) + 0.08) * 3.0
        sf = (afin - np.floor(afin + 0.5)) * 2 * np.pi / 3.0
        ft = rho * np.sin(sf); fr = rho * np.cos(sf)
        reach = 445.0 - 60.0 * min(1.0, max(0.0, (y + 400.0) / 250.0))
        dfin = max(max(abs(ft) - 7.0, fr - reach), max(-y - 980.0, y + 160.0))
        dfin = max(dfin, 150.0 - fr)
        # notches along the blade edge
        yn = y - 60.0 * np.floor(y / 60.0 + 0.5)
        dfin = max(dfin, -max(abs(yn) - 12.0, reach - 18.0 - fr))
        if dfin < best:
            best = dfin; mat = 1; cid = 0.37
    # ---------------- collar ring and forward spire
    dcol = max(sd_box2(rho - 335.0, y + 300.0, 22.0, 26.0), -100.0)
    if dcol < best:
        best = dcol; mat = 1; cid = 0.61
    if y > 900.0:
        dsp = max(rho - 6.0 * (1.0 - (y - 900.0) / 420.0) - 1.0, max(900.0 - y, y - 1320.0))
        if dsp < best:
            best = dsp; mat = 2; cid = 0.0
    # ---------------- plated hull with greeble
    face_half = r * np.tan(SECT * 0.5)
    ucell = int(np.floor(u / 64.0 + 8.0))
    ylim = plate_limit(face, ucell)
    plated = y < ylim
    if plated:
        dh = max(radial - r, dcap) * 0.85
        if dh < 60.0:
            # long hull plates (64 x 120) with seams; most flush, a few raised slabs
            cu = (u / 64.0 + 8.0) - ucell - 0.5
            yc = y / 120.0 + 0.37 * (ucell % 2)
            cy = int(np.floor(yc))
            fy = yc - cy - 0.5
            h = hash1(face * 7919 + ucell * 104729 + cy * 1299709)
            raise_ = 1.0 + 3.0 * h + 9.0 * (h > 0.82)
            panel = max(radial - r - raise_, max(abs(cu) * 64.0 - 30.5, abs(fy) * 120.0 - 58.0))
            dh = min(dh, panel)
            su = cu * 64.0; sy = fy * 120.0
            # recessed trench along the face corners
            dtr = max(abs(abs(u) - face_half) - 5.0, r - 7.0 - radial)
            dh = max(dh, -dtr)
            # greeble clusters: dense small boxes in some plates only
            if h < 0.55:
                gi = int(np.floor(su / 8.0)); gj = int(np.floor(sy / 8.0))
                hh = hash1(gi * 31 + gj * 977 + cy * 131 + ucell * 7 + face * 3)
                if hh > 0.35:
                    lx = su - (gi + 0.5) * 8.0; ly = sy - (gj + 0.5) * 8.0
                    bh = 1.5 + 6.0 * hash1(gi * 7 + gj * 13 + cy * 5 + face) ** 2
                    bw = 1.6 + 2.0 * hh
                    db = max(radial - r - raise_ - bh, max(abs(lx) - bw, abs(ly) - 3.6 + hh))
                    dh = min(dh, db)
            # long linear conduits along the hull
            lane = su - 18.0
            dl = np.sqrt(lane * lane + (radial - r - raise_ - 2.5) ** 2) - 2.8
            if ucell % 2 == 0:
                dh = min(dh, dl)
            # superstructure blocks on two faces: towers and bridges
            if (face == 2 or face == 7) and y > -700.0 and y < 300.0:
                ty = y - 150.0 * np.floor(y / 150.0 + 0.5)
                th = 18.0 + 40.0 * hash1(int(np.floor(y / 150.0 + 0.5)) * 13 + face)
                dtw = max(radial - r - th, max(abs(u) - 26.0, abs(ty) - 30.0))
                # stepped top
                dtw = min(dtw, max(radial - r - th - 12.0, max(abs(u) - 12.0, abs(ty) - 14.0)))
                dh = min(dh, dtw)
            cid = h + face * 0.1
        if dh < best:
            best = dh; mat = 1
            if dh >= 60.0:
                cid = 0.0
    else:
        # ---------------- exposed skeleton: frames (ribs) + stringers + inner core
        ym = y - 42.0 * np.floor(y / 42.0 + 0.5)
        drib = max(max(abs(radial - r + 9.0) - 9.0, abs(ym) - 2.6), dcap)
        dstr = max(max(abs(radial - r + 5.0) - 5.0, abs(abs(u) - face_half) - 3.5), dcap)
        dsk = min(drib, dstr)
        # half-plated transition: a few stray panels hang near the edge
        if dsk < best:
            best = dsk; mat = 2
        rc = r * 0.42
        dcore = max(rho - rc, dcap + 20.0)
        if dcore < 30.0:
            # core greeble: rings and boxes
            yc = y / 18.0
            cy = int(np.floor(yc))
            h = hash1(cy * 7 + 11)
            dcore = min(dcore, max(rho - rc - 3.0 - 5.0 * h, abs((yc - cy - 0.5) * 18.0) - 6.0))
            cid = h
        if dcore < best:
            best = dcore; mat = 3
    return best, mat, cid


@njit(cache=True, fastmath=True)
def sd_dock(x, y, z):
    rho = np.sqrt(x * x + z * z)
    a = np.arctan2(x, z)
    RC = 470.0
    best = 1e9
    # rings every 300 along y (truss: 4 chords + rungs)
    k = np.floor((y + 900.0) / 300.0 + 0.5)
    if k < 0:
        k = 0.0
    if k > 6:
        k = 6.0
    yk = -900.0 + 300.0 * k
    dy = y - yk
    dr = rho - RC
    dbox = sd_box2(dr, dy, 8.0, 6.0)
    cutd = -1e9
    if k == 5.0 or k == 1.0:
        # unfinished ring: an arc is missing
        da_ = a - (0.9 + k)
        da_ = da_ - 2 * np.pi * np.floor(da_ / (2 * np.pi) + 0.5)
        cutd = (0.75 - abs(da_)) * rho
        dbox = max(dbox, cutd)
    if dbox < 8.0:
        d = 1e9
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                d = min(d, np.sqrt((dr - sx * 6.5) ** 2 + (dy - sy * 4.5) ** 2) - 1.6)
        # rungs every 1.6 degrees of arc
        n = 220.0
        ar = a * n / (2 * np.pi)
        t = (ar - np.floor(ar + 0.5)) * 2 * np.pi * RC / n
        d = min(d, max(sd_box2(dr, dy, 6.5, 4.5), abs(t) - 0.8))
        # diagonal braces on the outer face
        tt = (ar * 0.5 - np.floor(ar * 0.5)) * 2.0 - 1.0
        dg = abs(dy - tt * 4.5 * np.sign(np.sin(ar * np.pi))) - 0.6
        d = min(d, max(max(dg, abs(dr - 6.5) - 0.7), abs(dy) - 4.5))
        best = min(best, max(d, cutd))
    else:
        best = min(best, dbox)
    # longitudinal girders (16), with periodic cross ribs
    ng = 12.0
    ag = a * ng / (2 * np.pi)
    sec = (ag - np.floor(ag + 0.5)) * 2 * np.pi / ng
    tx = rho * np.sin(sec); tr = rho * np.cos(sec) - RC
    dgir = max(sd_box2(tx, tr, 3.2, 3.2), abs(y) - 905.0)
    if dgir < 6.0:
        ym = y - 24.0 * np.floor(y / 24.0 + 0.5)
        hole = max(sd_box2(tx, tr, 2.2, 7.0), abs(ym) - 9.0)
        dgir = max(dgir, -hole)
    best = min(best, dgir)
    # radial support arms at each ring (4 per ring, staggered)
    na = 4.0
    off = 0.39 * (k % 2)
    aa = (a / (2 * np.pi) + off) * na
    sa = (aa - np.floor(aa + 0.5)) * 2 * np.pi / na
    ax_ = rho * np.sin(sa); ar_ = rho * np.cos(sa)
    rin = hull_r(yk) - 2.0
    darm = max(sd_box2(ax_, dy, 3.0, 3.0), max(rin - ar_, ar_ - RC))
    best = min(best, darm)
    # two rings still being built: arcs missing
    return best


@njit(cache=True, fastmath=True)
def sd_towers(x, y, z):
    # two straight truss gantry towers flanking the dock, with cantilever arms
    best = 1e9
    for side in (-1.0, 1.0):
        cx = side * 600.0; cz = -120.0 * side
        lx = x - cx; lz = z - cz
        if abs(y) > 1060.0:
            continue
        dbb = sd_box2(lx, lz, 22.0, 22.0)
        if dbb < 10.0:
            d = 1e9
            for sx in (-1.0, 1.0):
                for sz in (-1.0, 1.0):
                    d = min(d, sd_box2(lx - sx * 18.0, lz - sz * 18.0, 2.5, 2.5))
            ym = y - 36.0 * np.floor(y / 36.0 + 0.5)
            fr = max(abs(ym) - 1.6, dbb)
            fr = max(fr, -sd_box2(lx, lz, 15.5, 15.5))
            d = min(d, fr)
            # X bracing on faces
            t = (y / 36.0 - np.floor(y / 36.0)) * 2.0 - 1.0
            d = min(d, max(abs(lx - t * 18.0) * 0.7 - 1.0, abs(abs(lz) - 18.0) - 1.0))
            d = min(d, max(abs(lz + t * 18.0) * 0.7 - 1.0, abs(abs(lx) - 18.0) - 1.0))
            best = min(best, max(d, abs(y) - 1060.0))
        else:
            best = min(best, max(dbb, abs(y) - 1060.0))
        # cantilever arms reaching in toward the hull every 360
        ya = y - 360.0 * np.floor(y / 360.0 + 0.5) - 120.0 * side
        # arm along -cx direction (toward axis)
        al = -side * lx
        da = max(sd_box2(ya, lz, 6.0, 8.0), max(-al, al - 300.0))
        best = min(best, max(da, abs(y) - 1000.0))
    return best


@njit(cache=True, fastmath=True)
def sd_girder(px, py, pz, ga, gu, gv1, gv2, L):
    # local coords along the axis
    qx = px - ga[0]; qy = py - ga[1]; qz = pz - ga[2]
    t = qx * gu[0] + qy * gu[1] + qz * gu[2]          # along
    s1 = qx * gv1[0] + qy * gv1[1] + qz * gv1[2]
    s2 = qx * gv2[0] + qy * gv2[1] + qz * gv2[2]
    hw = 1.6
    dbb = max(sd_box2(s1, s2, hw + 0.3, hw + 0.3), max(-t, t - L))
    if dbb > 1.0:
        return dbb
    d = 1e9
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            d = min(d, sd_box2(s1 - sx * hw, s2 - sy * hw, 0.22, 0.22))
    tm = t - 3.2 * np.floor(t / 3.2 + 0.5)
    # cross frames
    fr = max(abs(tm) - 0.14, sd_box2(s1, s2, hw + 0.1, hw + 0.1))
    fr = max(fr, -sd_box2(s1, s2, hw - 0.18, hw - 0.18))
    d = min(d, fr)
    # diagonals on the four faces
    tm2 = (t / 3.2 - np.floor(t / 3.2)) * 2.0 - 1.0
    for f in range(4):
        if f == 0:
            a_ = s1; b_ = s2 - hw
        elif f == 1:
            a_ = s1; b_ = s2 + hw
        elif f == 2:
            a_ = s2; b_ = s1 - hw
        else:
            a_ = s2; b_ = s1 + hw
        dd = abs(a_ - tm2 * hw * (1 if f % 2 == 0 else -1)) * 0.7 - 0.12
        d = min(d, max(dd, abs(b_) - 0.1))
    # end cap plate for the figure to stand on
    d = min(d, max(sd_box2(s1, s2 - hw, hw + 0.25, 0.1), abs(t - L + 1.2) - 1.2))
    return max(d, max(-t, t - L))


@njit(cache=True, fastmath=True)
def scene(px, py, pz, so, sr, ga, gu, gv1, gv2, gl):
    # ship local
    dx = px - so[0]; dy = py - so[1]; dz = pz - so[2]
    lx = sr[0, 0] * dx + sr[0, 1] * dy + sr[0, 2] * dz
    ly = sr[1, 0] * dx + sr[1, 1] * dy + sr[1, 2] * dz
    lz = sr[2, 0] * dx + sr[2, 1] * dy + sr[2, 2] * dz
    best = 1e9; mat = 0; cid = 0.0
    # coarse bound around ship + dock
    rho = np.sqrt(lx * lx + lz * lz)
    bnd = max(rho - 500.0, abs(ly) - 1340.0)
    if bnd < 20.0:
        d, m, c = sd_ship(lx, ly, lz)
        best = d; mat = m; cid = c
        dd = sd_dock(lx, ly, lz)
        if dd < best:
            best = dd; mat = 4; cid = 0.0
    else:
        best = bnd
    btw = max(rho - 680.0, abs(ly) - 1080.0)
    if btw < 20.0:
        dt = sd_towers(lx, ly, lz)
        if dt < best:
            best = dt; mat = 4; cid = 0.0
    else:
        best = min(best, btw)
    dg = sd_girder(px, py, pz, ga, gu, gv1, gv2, gl)
    if dg < best:
        best = dg; mat = 6; cid = 0.0
    return best, mat, cid


@njit(cache=True, fastmath=True)
def march(ox, oy, oz, dx, dy, dz, so, sr, ga, gu, gv1, gv2, gl):
    t = 1.0
    for i in range(700):
        px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
        d, m, c = scene(px, py, pz, so, sr, ga, gu, gv1, gv2, gl)
        if d < 0.0007 * t:
            return t, m, c
        # limit steps near hard-surface greeble (non-exact SDF)
        step = d * 0.8
        if m == 1 or m == 3:
            step = min(step, max(2.0, d))
        t += max(step, 0.0004 * t)
        if t > 6000.0:
            break
    return -1.0, 0, 0.0


@njit(cache=True, fastmath=True)
def calc_normal(px, py, pz, t, so, sr, ga, gu, gv1, gv2, gl):
    e = max(0.02, 0.0006 * t)
    a, _, _ = scene(px + e, py, pz, so, sr, ga, gu, gv1, gv2, gl)
    b, _, _ = scene(px - e, py, pz, so, sr, ga, gu, gv1, gv2, gl)
    c, _, _ = scene(px, py + e, pz, so, sr, ga, gu, gv1, gv2, gl)
    d, _, _ = scene(px, py - e, pz, so, sr, ga, gu, gv1, gv2, gl)
    f, _, _ = scene(px, py, pz + e, so, sr, ga, gu, gv1, gv2, gl)
    g, _, _ = scene(px, py, pz - e, so, sr, ga, gu, gv1, gv2, gl)
    nx = a - b; ny = c - d; nz = f - g
    l = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


@njit(cache=True, fastmath=True)
def shadow(px, py, pz, sx, sy, sz, t0, so, sr, ga, gu, gv1, gv2, gl):
    t = t0
    res = 1.0
    for i in range(220):
        d, m, c = scene(px + sx * t, py + sy * t, pz + sz * t, so, sr, ga, gu, gv1, gv2, gl)
        if d < 0.001 * t + 0.01:
            return 0.0
        res = min(res, 40.0 * d / t)
        t += max(d * 0.8, 0.05 + 0.002 * t)
        if t > 2600.0:
            break
    return max(0.0, res)


@njit(cache=True, fastmath=True)
def shade_px(sxp, syp, w, h, focal, fwd, right, up, sun, so, sr, ga, gu, gv1, gv2, gl, out):
    """out: [hit, B, O, depth, mat, cid]"""
    ux = (sxp - w * 0.5) / focal
    uy = -(syp - h * 0.5) / focal
    dx = fwd[0] + ux * right[0] + uy * up[0]
    dy = fwd[1] + ux * right[1] + uy * up[1]
    dz = fwd[2] + ux * right[2] + uy * up[2]
    l = np.sqrt(dx * dx + dy * dy + dz * dz)
    dx /= l; dy /= l; dz /= l
    t, m, c = march(0.0, 0.0, 0.0, dx, dy, dz, so, sr, ga, gu, gv1, gv2, gl)
    if t < 0:
        out[0] = 0.0
        return
    px = dx * t; py = dy * t; pz = dz * t
    nx, ny, nz = calc_normal(px, py, pz, t, so, sr, ga, gu, gv1, gv2, gl)
    eps = 0.002 * t + 0.05
    ndl = nx * sun[0] + ny * sun[1] + nz * sun[2]
    sh = 0.0
    if ndl > 0:
        sh = shadow(px + nx * eps, py + ny * eps, pz + nz * eps, sun[0], sun[1], sun[2], eps * 2, so, sr, ga, gu, gv1, gv2, gl)
    # occlusion-ish: sample along the normal
    occ = 0.0
    for k in range(1, 5):
        hh = k * k * (0.0012 * t + 0.25)
        dd, _, _ = scene(px + nx * hh, py + ny * hh, pz + nz * hh, so, sr, ga, gu, gv1, gv2, gl)
        occ += max(0.0, hh - dd) / hh * (0.5 ** k)
    ao = max(0.0, 1.0 - 1.6 * occ)
    # cool fill from the ice giant (upper right, in front)
    fx, fy, fz = -0.35, 0.6, -0.72
    fl = np.sqrt(fx * fx + fy * fy + fz * fz)
    fill = max(0.0, (nx * fx + ny * fy + nz * fz) / fl) * 0.7 + 0.15 * (0.5 + 0.5 * ny)
    sunlit = max(0.0, ndl) * sh
    fres = 1.0 - abs(nx * dx + ny * dy + nz * dz)
    # albedo patchwork per panel cell
    alb = 1.0
    if m == 1:
        alb = 0.75 + 0.5 * (c - np.floor(c))
    elif m == 3:
        alb = 0.7 + 0.4 * c
    # ink densities
    lit = min(1.0, max(0.0, sunlit * 1.7 - 0.55) + sunlit * 1.4 * fres * fres)   # hard-ish key + rim
    fillv = min(1.0, fill * ao * alb)
    B = 1.0 - 0.68 * fillv
    q = min(1.0, max(0.0, (0.42 - fillv) / 0.38))
    Od = 0.85 * q * q * (3.0 - 2.0 * q)
    B = B * (1.0 - lit)
    O = max(Od * (1.0 - lit), lit * 1.15)
    if m == 6:
        # near girder: darker, crisp, strong rim
        B = (0.96 + 0.04 * (1 - fill * ao)) * (1.0 - 0.95 * lit)
        O = max(0.5 + 0.3 * (1 - fill * ao), 1.2 * lit)
    out[0] = 1.0
    out[1] = min(1.0, max(0.0, B))
    out[2] = min(1.0, max(0.0, O))
    out[3] = t
    out[4] = m
    out[5] = c


@njit(cache=True, fastmath=True, parallel=True)
def bake_pass(ys, xs, offs, w, h, focal, fwd, right, up, sun, so, sr, ga, gu, gv1, gv2, gl, res):
    n = ys.shape[0]
    ns = offs.shape[0]
    for idx in prange(n):
        acc = np.zeros(6)
        tmp = np.zeros(6)
        hits = 0.0
        best_t = 1e9; best_m = 0.0
        for s in range(ns):
            shade_px(xs[idx] + offs[s, 0], ys[idx] + offs[s, 1], w, h, focal, fwd, right, up, sun,
                     so, sr, ga, gu, gv1, gv2, gl, tmp)
            if tmp[0] > 0:
                hits += 1.0
                acc[1] += tmp[1]; acc[2] += tmp[2]
                if tmp[3] < best_t:
                    best_t = tmp[3]; best_m = tmp[4]
        res[idx, 0] = hits / ns
        if hits > 0:
            res[idx, 1] = acc[1] / hits
            res[idx, 2] = acc[2] / hits
        res[idx, 3] = best_t
        res[idx, 4] = best_m


def girder_frame():
    u = GIR_B - GIR_A
    L = np.linalg.norm(u); u = u / L
    v1 = np.cross(u, np.array([0, 1.0, 0])); v1 /= np.linalg.norm(v1)
    v2 = np.cross(v1, u)
    if v2[1] < 0:
        v2 = -v2; v1 = -v1
    return u, v1, v2, L


def bake(scale=1.0, sub=None):
    w, h = int(W1 * scale), int(H1 * scale)
    u, v1, v2, L = girder_frame()
    args = (w, h, FOCAL * scale, FWD, RIGHT, UP, SUN, SHIP_O, SHIP_R, GIR_A, u, v1, v2, L)
    yy, xx = np.mgrid[0:h, 0:w]
    ys = yy.ravel().astype(np.float64) + 0.5; xs = xx.ravel().astype(np.float64) + 0.5
    res = np.zeros((ys.shape[0], 5))
    bake_pass(ys, xs, np.zeros((1, 2)), *args, res)
    hit = res[:, 0].reshape(h, w); B = res[:, 1].reshape(h, w); O = res[:, 2].reshape(h, w)
    dep = res[:, 3].reshape(h, w); mat = res[:, 4].reshape(h, w)
    if sub:
        # supersample pixels on edges / high-contrast areas
        from scipy import ndimage as ndi
        ld = np.log(np.where(hit > 0, dep, 1e5))
        e = np.zeros((h, w), bool)
        for ax in (0, 1):
            d1 = np.abs(np.diff(ld, axis=ax)) > 0.01
            d2 = np.abs(np.diff(B, axis=ax)) > 0.08
            d3 = np.abs(np.diff(O, axis=ax)) > 0.08
            m = d1 | d2 | d3
            if ax == 0:
                e[1:] |= m; e[:-1] |= m
            else:
                e[:, 1:] |= m; e[:, :-1] |= m
        idx = np.nonzero(e.ravel())[0]
        print('supersampling', len(idx), 'px')
        g = np.array([(-0.375, -0.125), (0.125, -0.375), (0.375, 0.125), (-0.125, 0.375),
                      (0.0, 0.0), (-0.3, 0.3), (0.3, -0.3), (0.25, 0.4), (-0.4, -0.35)])[:sub]
        res2 = np.zeros((len(idx), 5))
        bake_pass(ys[idx], xs[idx], g, *args, res2)
        hit.ravel()[idx] = res2[:, 0]
        B.ravel()[idx] = res2[:, 1]; O.ravel()[idx] = res2[:, 2]
    return dict(hit=hit.astype(np.float32), B=B.astype(np.float32), O=O.astype(np.float32),
                dep=dep.astype(np.float32), mat=mat.astype(np.uint8))


if __name__ == '__main__':
    import sys, time
    from PIL import Image
    sc = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3
    t0 = time.time()
    g = bake(sc)
    print('bake %.1fs' % (time.time() - t0))
    col = np.ones((g['B'].shape[0], g['B'].shape[1], 3))
    blue = np.array([0.17, 0.30, 0.72]); orange = np.array([1.0, 0.45, 0.18])
    B = np.where(g['hit'] > 0, g['B'], 0.85)[..., None]; O = np.where(g['hit'] > 0, g['O'], 0.0)[..., None]
    col = (1 - B * (1 - blue)) * (1 - O * (1 - orange))
    Image.fromarray((col * 255).astype(np.uint8)).save('work/preview.png')
    for p in [GIR_B, SHIP_O, from_ship([0, 1000, 0]), from_ship([0, -1000, 0])]:
        print([round(v) for v in project(p)])
