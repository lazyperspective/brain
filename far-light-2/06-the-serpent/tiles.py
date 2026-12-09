"""The tile panel: square tin-glazed tiles with grout, uneven edges, crackle, pinholes and glaze sheen."""
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from brush import W, H, rng, fbm, smoothstep

PITCH = 180
GROUT = 5.0
OY = -30.0
S = PITCH - GROUT


def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def build_tiles(seed=11):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ti = np.floor(xx / PITCH).astype(int)
    tj = np.floor((yy - OY) / PITCH).astype(int)
    tid = tj * 10 + ti
    lu = xx - ti * PITCH - GROUT / 2
    lv = yy - (OY + tj * PITCH) - GROUT / 2
    # rounded-rectangle SDF per tile, with an uneven hand-cut edge
    rc = 4.5
    qx = np.abs(lu - S / 2) - (S / 2 - rc)
    qy = np.abs(lv - S / 2) - (S / 2 - rc)
    sdf = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - rc
    sdf = sdf + 0.9 * fbm((H, W), 14, seed, 3) + 0.4 * fbm((H, W), 4, seed + 1, 2)
    nt_i, nt_j = W // PITCH + 1, int((H - OY) // PITCH) + 2
    r = rng(seed + 2)
    P = {}
    for j in range(nt_j):
        for i in range(nt_i):
            P[j * 10 + i] = dict(off=r.normal(0, 1.4, 2).clip(-2.8, 2.8), tilt=r.normal(0, 0.014, 2),
                                 inten=1 + r.normal(0, 0.06), tint=r.normal(0, 1, 3), dome=r.uniform(0.5, 1.5),
                                 chip=(r.random() < 0.3, int(r.integers(4)), r.uniform(4, 9)))
    tilt_x = np.zeros((H, W), np.float32)
    tilt_y = np.zeros((H, W), np.float32)
    inten = np.ones((H, W), np.float32)
    tint = np.zeros((H, W, 3), np.float32)
    dome = np.zeros((H, W), np.float32)
    chipm = np.zeros((H, W), np.float32)
    for k, p in P.items():
        m = tid == k
        if not m.any():
            continue
        tilt_x[m] = p['tilt'][0]
        tilt_y[m] = p['tilt'][1]
        inten[m] = p['inten']
        tint[m] = p['tint']
        dome[m] = p['dome']
        has, corner, rad = p['chip']
        if has:
            cu = S if corner in (1, 2) else 0
            cv = S if corner in (2, 3) else 0
            d = np.hypot(lu[m] - cu, lv[m] - cv)
            chipm[m] = np.clip((rad + 2.0 * fbm((H, W), 3, seed + k, 2)[m] - d) / 1.2, 0, 1)
    tile = sdf < 0
    # glaze surface height: rounded bevel at the edges, gentle dome, orange-peel
    inner = np.clip(-sdf, 0, None)
    hgt = 3.0 * smoothstep(0, 7, inner) ** 0.7
    cdist = np.hypot(lu - S / 2, lv - S / 2) / (S / 2)
    hgt += 0.8 * dome * (1 - np.clip(cdist, 0, 1.4) ** 2 * 0.5)
    hgt += 0.12 * fbm((H, W), 10, seed + 5, 3)
    hgt = np.where(tile, hgt, -1.5 + 0.3 * fbm((H, W), 3, seed + 6, 2))
    hgt = ndimage.gaussian_filter(hgt, 0.8)
    # crackle: voronoi cell borders, two scales, uneven visibility
    crack = np.zeros((H, W), np.float32)
    for sc, amt, sd in ((26.0, 1.0, 21), (11.0, 0.45, 22)):
        n = int(W * H / (sc * sc))
        pts = rng(seed + sd).random((n, 2)) * [W, H]
        tree = cKDTree(pts)
        q = np.stack([xx.ravel(), yy.ravel()], -1)
        q = q + np.stack([fbm((H, W), 12, sd, 2).ravel(), fbm((H, W), 12, sd + 1, 2).ravel()], -1) * 3
        d, _ = tree.query(q, k=2, workers=2)
        e = (d[:, 1] - d[:, 0]).reshape(H, W)
        line = np.clip(1 - e / 0.9, 0, 1)
        vis = np.clip(fbm((H, W), 60, seed + sd + 3, 3) * 2.0 + 0.45, 0, 1)
        crack = np.maximum(crack, line * vis * amt)
    crack *= tile
    # pinholes
    pin = np.zeros((H, W), np.float32)
    pr = rng(seed + 30)
    for k in range(int(W * H / 9000)):
        x, y = pr.random() * W, pr.random() * H
        rad = pr.uniform(0.5, 1.2)
        x0, y0 = int(x), int(y)
        sl = (slice(max(y0 - 3, 0), min(y0 + 4, H)), slice(max(x0 - 3, 0), min(x0 + 4, W)))
        d = np.hypot(xx[sl] - x, yy[sl] - y)
        pin[sl] = np.maximum(pin[sl], np.clip((rad - d) / 0.6 + 0.5, 0, 1))
    pin *= tile
    glaze_mottle = fbm((H, W), 30, seed + 40, 4)
    grout_grain = fbm((H, W), 2.0, seed + 41, 2) * 0.6 + fbm((H, W), 12, seed + 42, 2) * 0.4
    return dict(tid=tid, sdf=sdf.astype(np.float32), tile=tile, hgt=hgt.astype(np.float32),
                tilt_x=tilt_x, tilt_y=tilt_y, inten=inten, tint=tint, crack=crack.astype(np.float32),
                pin=pin, chip=chipm * tile, mottle=glaze_mottle, grain=grout_grain, P=P)


def register(D, T):
    """each tile carries its own slightly offset piece of the painting."""
    out = np.zeros_like(D)
    m = 4
    for k, p in T['P'].items():
        j, i = divmod(k, 10)
        x0 = i * PITCH
        y0 = int(OY + j * PITCH)
        xa, xb = max(x0 - m, 0), min(x0 + PITCH + m, W)
        ya, yb = max(y0 - m, 0), min(y0 + PITCH + m, H)
        if xb <= xa or yb <= ya:
            continue
        crop = ndimage.shift(D[ya:yb, xa:xb], (p['off'][1], p['off'][0]), order=1, mode='nearest')
        cx0, cx1 = max(x0, 0), min(x0 + PITCH, W)
        cy0, cy1 = max(y0, 0), min(y0 + PITCH, H)
        out[cy0:cy1, cx0:cx1] = crop[cy0 - ya:cy1 - ya, cx0 - xa:cx1 - xa]
    return out


K = np.array([4.46, 3.47, 1.50], np.float32) * 1.0


def compose(D, T):
    Dt = register(D, T)
    # cobalt bleeds into the molten glaze: soft core plus a faint halo
    Db = 0.72 * ndimage.gaussian_filter(Dt, 0.75) + 0.28 * ndimage.gaussian_filter(Dt, 2.4)
    Db = Db * T['inten']
    tile = T['tile']
    glaze = srgb_to_lin(np.array([236, 238, 233], np.float32) / 255.0)
    g = glaze[None, None, :] * (1 + 0.012 * T['tint'] + 0.015 * T['mottle'][..., None])
    # glaze pools thicker and a little bluer toward the edges
    edge = np.exp(-np.clip(-T['sdf'], 0, None) / 5.0)
    g = g * (1 - 0.05 * edge[..., None] * np.array([1.0, 0.8, 0.3]))
    col = g * np.exp(-K[None, None, :] * Db[..., None])
    # crackle and pinholes
    col = col * (1 - 0.13 * T['crack'][..., None] * np.array([1.0, 1.0, 0.92]))
    col = col * (1 - 0.45 * T['pin'][..., None])
    # chipped corners expose the buff earthenware body
    biscuit = srgb_to_lin(np.array([214, 184, 146], np.float32) / 255.0)
    col = col * (1 - T['chip'][..., None]) + biscuit * T['chip'][..., None] * 0.9
    # grout
    grout = srgb_to_lin(np.array([196, 192, 182], np.float32) / 255.0) * (1 + 0.12 * T['grain'][..., None])
    ao = 1 - 0.45 * np.exp(-np.clip(T['sdf'], 0, None) / 1.8)
    gsh = ndimage.shift(tile.astype(np.float32), (1.6, 1.6), order=1)
    grout = grout * ao[..., None] * (1 - 0.35 * gsh[..., None])
    soft = np.clip(0.5 - T['sdf'] / 0.9, 0, 1)[..., None]
    col = col * soft + grout * (1 - soft)
    # lighting of the relief
    h = T['hgt']
    gx = np.gradient(h, axis=1)
    gy = np.gradient(h, axis=0)
    nx = -gx * 0.35 + T['tilt_x']
    ny = -gy * 0.35 + T['tilt_y']
    nz = np.ones_like(nx)
    nn = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / nn, ny / nn, nz / nn
    L = np.array([-0.45, -0.55, 0.70]); L = L / np.linalg.norm(L)
    ndl = nx * L[0] + ny * L[1] + nz * L[2]
    shade = 1 + 0.9 * (ndl - L[2])
    col = col * shade[..., None]
    # specular: reflection of a large window up and to the left, seen from a camera in front
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    f = 2200.0
    vx, vy, vz = (W / 2 - xx) / f, (H * 0.45 - yy) / f, np.ones_like(xx)
    vn = np.sqrt(vx * vx + vy * vy + vz * vz)
    vx, vy, vz = vx / vn, vy / vn, vz / vn
    d = nx * vx + ny * vy + nz * vz
    rx, ry, rz = 2 * d * nx - vx, 2 * d * ny - vy, 2 * d * nz - vz
    w0 = np.array([-0.12, -0.17, 1.0]); w0 = w0 / np.linalg.norm(w0)
    cosr = rx * w0[0] + ry * w0[1] + rz * w0[2]
    window = np.exp(-(1 - cosr) / 0.0025)
    sharp = np.exp(-(1 - cosr) / 0.0004)
    glossy = tile * (1 - T['chip'])
    spec = (0.07 * window + 0.13 * sharp) * glossy
    # a sharp light glint along the bevels facing the lamp
    L2 = np.array([-0.6, -0.6, 0.53]); L2 = L2 / np.linalg.norm(L2)
    hv = L2 + np.array([0, 0, 1.0]); hv = hv / np.linalg.norm(hv)
    ndh = np.clip(nx * hv[0] + ny * hv[1] + nz * hv[2], 0, 1)
    spec += 0.35 * ndh ** 120 * glossy
    col = col + spec[..., None] * np.array([1.0, 0.99, 0.96])
    # photographic falloff
    vig = 1 - 0.10 * (((xx - W / 2) / W) ** 2 + ((yy - H * 0.45) / H) ** 2) * 2.2
    col = col * vig[..., None]
    return (lin_to_srgb(col) * 255 + 0.5).astype(np.uint8)
