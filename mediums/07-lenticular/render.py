"""Physically-minded render of a lenticular postcard lying on a table, filmed by a
camera that swings side to side over it.

Per sub-pixel sample: ray -> curled card surface (or table).  On the card the
lenticule under the hit point is found; the viewing angle across the lenses (in
the lens's own frame, so card curl and perspective both matter) selects which
interlaced strip of the print is magnified, with lens crosstalk, per-ink-plate
misregistration and a ghost of the neighbouring flip zone.  The cylindrical
ridge normal drives a Fresnel reflection of the room's window, giving the
glinting vertical ridge highlights.  Then DOF, bloom, grain.
"""
import numpy as np
import numba as nb
from scipy import ndimage
from PIL import Image
import math, os, sys, time, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
OUT = os.path.join(HERE, 'out')

OW, OH = 1080, 1920
FPS, NF = 30, 150

# card (cm)
CW, CH = 10.0, 15.0
CR = 0.55            # corner radius
THICK = 0.055
NLENS = 150
PITCH = CW / NLENS
NV = 15
ZONE_DEG = 13.0      # lens angle per flip zone
SWING = 13.0         # camera swing amplitude (deg)

# table texture
TT = 60.0
TN = 3000


# ---------------------------------------------------------------- precomputed textures
def vnoise(h, w, c, seed, aniso=1.0):
    r = np.random.default_rng(seed)
    g = r.random((int(h / c) + 4, int(w / (c * aniso)) + 4)).astype(np.float32)
    return ndimage.zoom(g, (c, c * aniso), order=3)[:h, :w]


def fbm(h, w, base, octs, seed, aniso=1.0):
    o = np.zeros((h, w), np.float32)
    a, t, c = 1.0, 0.0, base
    for i in range(octs):
        if c < 1.5:
            break
        o += a * vnoise(h, w, c, seed + i * 13, aniso)
        t += a
        a *= 0.5
        c /= 2
    return o / t


def make_table():
    path = os.path.join(WORK, 'table.npy')
    if os.path.exists(path):
        return np.load(path)
    n = TN
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    # straight-ish teak grain running along table x, ~4mm ring spacing, gentle waviness
    warp = (fbm(n, n, 700, 4, 3, aniso=3) - 0.5) * 70 + (fbm(n, n, 90, 3, 5, aniso=4) - 0.5) * 8
    gy = yy + warp
    # growth rings with irregular spacing (phase noise along y) and varying contrast
    ph = (fbm(n, n, 1200, 2, 7) - 0.5) * 40 + (fbm(n, n, 220, 3, 8, aniso=6) - 0.5) * 9
    rings = 0.5 + 0.5 * np.sin(gy * 0.26 + ph)
    rings2 = 0.5 + 0.5 * np.sin(gy * 0.71 + 1.3 + ph * 0.6)
    contrast = 0.35 + 0.9 * fbm(n, n, 300, 3, 19, aniso=5)
    late = (rings ** 5 * 0.8 + rings2 ** 9 * 0.25) * contrast
    pores = fbm(n, n, 1.6, 1, 9, aniso=40)
    pores = np.clip((pores - 0.62) * 4, 0, 1)
    tone = fbm(n, n, 260, 4, 11, aniso=5)
    base = np.array([0.205, 0.098, 0.040], np.float32)
    dark = np.array([0.075, 0.032, 0.013], np.float32)
    t = np.clip(0.62 * late + 0.55 * (tone - 0.5) + 0.35, 0, 1)
    col = base[None, None] * (1 - t[..., None]) + dark[None, None] * t[..., None]
    col *= (1 - 0.35 * pores)[..., None]
    # sheen variation / wear
    col *= (0.9 + 0.2 * fbm(n, n, 500, 3, 17))[..., None]
    col = ndimage.rotate(col, 9, axes=(0, 1), reshape=False, order=1, mode='reflect')
    # a few grains of beach sand spilled on the table (souvenir from the trip)
    r = np.random.default_rng(404)
    def cm2px(u, v):
        return int((u / TT + 0.5) * n), int((v / TT + 0.5) * n)
    for k in range(70):
        if k < 50:
            u, v = r.normal(2.5, 1.6), r.normal(-8.9, 0.6)
        else:
            u, v = r.uniform(-9, 9), r.uniform(-12, 12)
            if abs(u) < 5.3 and abs(v) < 7.8:
                continue
        px, py = cm2px(u, v)
        rad = r.uniform(0.7, 1.5)
        c = np.array([0.40, 0.30, 0.17]) * r.uniform(0.5, 1.1)
        y0, y1, x0, x1 = py - 4, py + 5, px - 4, px + 5
        yy_, xx_ = np.mgrid[y0:y1, x0:x1]
        d = np.hypot(yy_ - py, xx_ - px)
        sh = np.hypot(yy_ - py + 1.5, xx_ - px)          # shadow toward the camera (-v)
        col[y0:y1, x0:x1] *= (1 - 0.5 * np.clip(rad + 0.8 - sh, 0, 1))[..., None]
        m = np.clip(rad - d, 0, 1)[..., None]
        hl = np.clip(1.0 - np.hypot(yy_ - py - rad * 0.4, xx_ - px) / rad, 0, 1)[..., None]
        col[y0:y1, x0:x1] = col[y0:y1, x0:x1] * (1 - m) + m * (c * (0.7 + 0.6 * hl))
    tex = np.clip(col * 255 * 2.5, 0, 255).astype(np.uint8)   # stored x2.5 for precision
    np.save(path, tex)
    return tex


def make_grime():
    """dust, hairline scratches and a faint thumb smudge on the plastic, card coords 1000x1500"""
    path = os.path.join(WORK, 'grime.npy')
    if os.path.exists(path):
        return np.load(path)
    r = np.random.default_rng(99)
    g = np.zeros((1500, 1000), np.float32)
    for k in range(160):  # dust specks
        y, x = r.integers(0, 1500), r.integers(0, 1000)
        g[y, x] = r.uniform(0.5, 1.0)
    g = ndimage.gaussian_filter(g, 0.7) * 6
    from PIL import ImageDraw
    im = Image.new('L', (1000, 1500), 0)
    d = ImageDraw.Draw(im)
    for k in range(25):  # hairline scratches
        x, y = r.uniform(0, 1000), r.uniform(0, 1500)
        a = r.uniform(0, math.pi)
        L = r.uniform(20, 160)
        d.line([(x, y), (x + math.cos(a) * L, y + math.sin(a) * L)], fill=int(r.uniform(40, 110)), width=1)
    g += np.asarray(im, np.float32) / 255
    yy, xx = np.mgrid[0:1500, 0:1000].astype(np.float32)
    # thumb smudge near lower-right corner, whorl texture
    d2 = np.hypot((xx - 820) / 1.0, (yy - 1330) / 1.3)
    whorl = 0.5 + 0.5 * np.sin(d2 * 0.9 + fbm(1500, 1000, 40, 3, 21) * 6)
    sm = np.exp(-(d2 / 110) ** 2) * (0.35 + 0.65 * whorl) * 0.35
    g += sm
    np.save(path, g.astype(np.float32))
    return g.astype(np.float32)


# ---------------------------------------------------------------- numba kernel
@nb.njit(cache=True, fastmath=True)
def smooth(a, b, x):
    t = (x - a) / (b - a)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return t * t * (3.0 - 2.0 * t)


@nb.njit(cache=True, fastmath=True)
def card_h(x, y, curl, twist):
    return THICK + curl * (x / 5.0) ** 2 + 0.25 * curl * (y / 7.5) ** 2 + twist * (x / 5.0) * (y / 7.5)


@nb.njit(cache=True, fastmath=True)
def card_grad(x, y, curl, twist):
    dx = curl * 2.0 * x / 25.0 + twist * (y / 7.5) / 5.0
    dy = 0.25 * curl * 2.0 * y / 56.25 + twist * (x / 5.0) / 7.5
    return dx, dy


@nb.njit(cache=True, fastmath=True)
def rrect_sdf(x, y, hw, hh, r):
    qx = abs(x) - hw + r
    qy = abs(y) - hh + r
    ox = max(qx, 0.0)
    oy = max(qy, 0.0)
    return math.sqrt(ox * ox + oy * oy) + min(max(qx, qy), 0.0) - r


@nb.njit(cache=True, fastmath=True)
def env(rx, ry, rz, sharp):
    """room radiance seen in direction (rx,ry,rz). z up, +y = towards window wall."""
    # base: warm dim room, brighter ceiling
    up = rz
    c0 = 0.10 + 0.10 * max(up, 0.0)
    r = c0 * 1.05
    g = c0 * 0.92
    b = c0 * 0.80
    if ry > 0.05:
        az = math.atan2(rx, ry) * 57.2958
        el = math.asin(max(-1.0, min(1.0, rz))) * 57.2958
        w = sharp
        m = smooth(-16.0 - w, -16.0 + w, az) * smooth(10.0 + w, 10.0 - w, az) * \
            smooth(52.0 - w, 52.0 + w, el) * smooth(63.0 + w, 63.0 - w, el)
        # mullions (cross bars) and frame
        bar = 1.0 - (1.0 - smooth(0.8 + w, 0.8 * 0.2, abs(az + 6.0))) * 0.0
        bar = 1.0 - smooth(1.2 + w * 0.5, 0.5, abs(az + 3.0)) * 0.95
        bar *= 1.0 - smooth(1.2 + w * 0.5, 0.5, abs(el - 58.5)) * 0.95
        # sky gradient in window, slightly blue-white, brighter at top
        sky = 26.0 + 14.0 * smooth(52.0, 63.0, el)
        # distant tree silhouette at bottom of the window
        tree = smooth(54.5, 53.0, el + 2.0 * math.sin(az * 0.5) + 1.5 * math.sin(az * 1.7))
        k = m * bar
        r += k * sky * (1.0 - 0.85 * tree) * 0.95
        g += k * sky * (1.0 - 0.80 * tree) * 0.98
        b += k * sky * (1.0 - 0.85 * tree) * 1.06
    return r, g, b


@nb.njit(cache=True, fastmath=True)
def sample_view(views, k, px, py, ch):
    nv = views.shape[0]
    k = k % nv
    if k < 0:
        k += nv
    H = views.shape[1]
    W = views.shape[2]
    if px < 0.0:
        px = 0.0
    if px > W - 1.001:
        px = W - 1.001
    if py < 0.0:
        py = 0.0
    if py > H - 1.001:
        py = H - 1.001
    x0 = int(px)
    y0 = int(py)
    fx = px - x0
    fy = py - y0
    a = views[k, y0, x0, ch] * (1 - fx) + views[k, y0, x0 + 1, ch] * fx
    b = views[k, y0 + 1, x0, ch] * (1 - fx) + views[k, y0 + 1, x0 + 1, ch] * fx
    return (a * (1 - fy) + b * fy) / 65535.0


@nb.njit(cache=True, fastmath=True)
def sample_tex(tex, u, v):
    """table texture, u,v in cm"""
    n = tex.shape[0]
    px = (u / TT + 0.5) * n
    py = (v / TT + 0.5) * n
    px = min(max(px, 0.0), n - 1.001)
    py = min(max(py, 0.0), n - 1.001)
    x0 = int(px)
    y0 = int(py)
    fx = px - x0
    fy = py - y0
    out = np.empty(3)
    for c in range(3):
        a = tex[y0, x0, c] * (1 - fx) + tex[y0, x0 + 1, c] * fx
        b = tex[y0 + 1, x0, c] * (1 - fx) + tex[y0 + 1, x0 + 1, c] * fx
        out[c] = (a * (1 - fy) + b * fy) / (255.0 * 2.5)
    return out


@nb.njit(cache=True, fastmath=True)
def hash1(i):
    x = math.sin(i * 12.9898 + 78.233) * 43758.5453
    return x - math.floor(x)


@nb.njit(cache=True, fastmath=True)
def shade_card(views, grime, x, y, cam, curl, twist, out):
    """x,y on card (cm). returns linear rgb into out"""
    dzx, dzy = card_grad(x, y, curl, twist)
    # base normal
    nx, ny, nz = -dzx, -dzy, 1.0
    l = math.sqrt(nx * nx + ny * ny + nz * nz)
    nx /= l; ny /= l; nz /= l
    # tangent across lenses
    tx, ty, tz = 1.0, 0.0, dzx
    l = math.sqrt(tx * tx + tz * tz)
    tx /= l; tz /= l
    pz = card_h(x, y, curl, twist)
    vx, vy, vz = cam[0] - x, cam[1] - y, cam[2] - pz
    l = math.sqrt(vx * vx + vy * vy + vz * vz)
    vx /= l; vy /= l; vz /= l

    # lens coordinates
    uu = (x + CW * 0.5) / PITCH
    li = math.floor(uu)
    xl = uu - li
    # skew between lens sheet and print (misregistration) + print-scale mismatch
    vt = vx * tx + vy * ty + vz * tz
    vn = vx * nx + vy * ny + vz * nz
    # refraction into the lens (n=1.49)
    sa = vt / math.sqrt(vt * vt + vn * vn)
    sr = sa / 1.49
    ar = math.asin(sr) * 57.2958 * 1.49   # back to "air" degrees, linearised
    s_base = (NV - 1) * 0.5 + ar / (ZONE_DEG / 5.0)
    s_base += 0.018 * (y) + 0.006 * (x)            # slight lens/print skew
    s_base += 0.10 * math.sin(x * 3.7 + 0.8) + 0.05 * math.sin(x * 9.1 + y * 0.6)   # interlace pitch banding
    s_base += 0.55 * (xl - 0.5)                    # spherical aberration across the lenticule
    # print coords: centre of lenticule (the strip is magnified across the lens)
    px = ((li + 0.5) * PITCH / CW) * 1000.0 + (xl - 0.5) * (1000.0 / NLENS) / NV * 4.0
    py = (CH * 0.5 - y) / CH * 1500.0

    # per-ink misregistration in view-space (R,G,B)
    choff0 = 0.16
    choff2 = -0.13
    ghost = 0.06
    for c in range(3):
        sc = s_base + (choff0 if c == 0 else (choff2 if c == 2 else 0.0))
        k0 = math.floor(sc - 0.5)
        f = sc - 0.5 - k0
        w1 = smooth(0.18, 0.82, f)
        a = sample_view(views, k0, px, py + (0.9 if c == 1 else 0.0), c)
        b = sample_view(views, k0 + 1, px, py + (0.9 if c == 1 else 0.0), c)
        main = a * (1 - w1) + b * w1
        kc = int(math.floor(sc))
        gz = 0.5 * (sample_view(views, kc + 5, px, py, c) + sample_view(views, kc - 5, px, py, c))
        out[c] = main * (1 - ghost) + gz * ghost

    # ridge structure on the print: darker valleys, slight per-lens variation
    valley = smooth(0.06, 0.0, xl) + smooth(0.94, 1.0, xl)
    ridgef = 0.93 + 0.07 * math.sin(xl * 3.14159) - 0.18 * valley
    ridgef *= 0.97 + 0.06 * hash1(li)
    # lighting on the print: window light falls off toward the camera end, shadowed by curl a bit
    illum = 0.95 + 0.06 * (y / 7.5) + 0.25 * dzx * 0.0
    gi = int((CH * 0.5 - y) / CH * 1499.0)
    gj = int((x + CW * 0.5) / CW * 999.0)
    gi = min(max(gi, 0), 1499)
    gj = min(max(gj, 0), 999)
    gr = grime[gi, gj]
    for c in range(3):
        # ink is seen through slightly milky plastic
        out[c] = out[c] * ridgef * illum * (0.95 - 0.03 * c) + 0.005 + 0.02 * gr

    # cylindrical lenticule normal
    sphi = (xl - 0.5) * 2.0 * 0.62
    cphi = math.sqrt(1.0 - sphi * sphi)
    mx = nx * cphi + tx * sphi
    my = ny * cphi + ty * sphi
    mz = nz * cphi + tz * sphi
    ndv = mx * vx + my * vy + mz * vz
    if ndv < 0.02:
        ndv = 0.02
    rx = 2 * ndv * mx - vx
    ry = 2 * ndv * my - vy
    rz = 2 * ndv * mz - vz
    fr = 0.04 + 0.96 * (1 - ndv) ** 5
    er, eg, eb = env(rx, ry, rz, 2.5 + 6.0 * gr)
    # smudge / grime scatter: a broader dull reflection
    fr2 = fr * (1.0 + 2.5 * gr)
    out[0] += fr2 * er
    out[1] += fr2 * eg
    out[2] += fr2 * eb


@nb.njit(cache=True, fastmath=True)
def render(views, grime, table, cam, fwd, rgt, upv, focal, curl, twist, sh_off_x, sh_off_y,
           ssx, ssy, img, depth, seed):
    Hh = img.shape[0]
    Ww = img.shape[1]
    hw = CW * 0.5
    hh = CH * 0.5
    col = np.zeros(3)
    tmp = np.zeros(3)
    for j in range(Hh):
        for i in range(Ww):
            acc0 = 0.0; acc1 = 0.0; acc2 = 0.0; dacc = 0.0
            for sj in range(ssy):
                for si in range(ssx):
                    h = hash1(j * 7919 + i * 104729 + si * 31 + sj * 17 + seed)
                    h2 = hash1(j * 3571 + i * 7907 + si * 13 + sj * 29 + seed + 5)
                    ox = (si + h) / ssx - 0.5
                    oy = (sj + h2) / ssy - 0.5
                    px = i + 0.5 + ox - Ww * 0.5
                    py = j + 0.5 + oy - Hh * 0.5
                    dx = fwd[0] * focal + rgt[0] * px - upv[0] * py
                    dy = fwd[1] * focal + rgt[1] * px - upv[1] * py
                    dz = fwd[2] * focal + rgt[2] * px - upv[2] * py
                    l = math.sqrt(dx * dx + dy * dy + dz * dz)
                    dx /= l; dy /= l; dz /= l
                    # card top surface intersection (height-field iteration)
                    t = (cam[2] - THICK) / (-dz)
                    for it in range(4):
                        x = cam[0] + dx * t
                        y = cam[1] + dy * t
                        hz = card_h(x, y, curl, twist)
                        t = (cam[2] - hz) / (-dz)
                    x = cam[0] + dx * t
                    y = cam[1] + dy * t
                    sd = rrect_sdf(x, y, hw, hh, CR)
                    if sd < 0.0:
                        shade_card(views, grime, x, y, cam, curl, twist, col)
                        # bright thin plastic edge bevel
                        wear = hash1(math.floor((x + y * 3.1) * 9.0))
                        e = smooth(-0.03 - 0.05 * wear * wear, 0.0, sd)
                        if e > 0.0:
                            for c in range(3):
                                col[c] = col[c] * (1 - e) + e * (0.62 + 0.04 * (2 - c))
                        dd = t
                    else:
                        # edge wall? check mid-thickness plane
                        hz = card_h(x, y, curl, twist)
                        tm = (cam[2] - hz * 0.5) / (-dz)
                        xm = cam[0] + dx * tm
                        ym = cam[1] + dy * tm
                        if rrect_sdf(xm, ym, hw, hh, CR) < 0.0:
                            # card edge: clear plastic, picks up print colour + light
                            ex = max(min(xm, hw - 0.01), -hw + 0.01)
                            ey = max(min(ym, hh - 0.01), -hh + 0.01)
                            shade_card(views, grime, ex, ey, cam, curl, twist, col)
                            for c in range(3):
                                col[c] = 0.35 * col[c] + 0.30 + (0.02 if c == 2 else 0.0)
                            dd = tm
                        else:
                            # table at z=0
                            tt = cam[2] / (-dz)
                            x = cam[0] + dx * tt
                            y = cam[1] + dy * tt
                            tx_ = sample_tex(table, x, y)
                            # soft shadow of the card (light from window, +y and above)
                            sd0 = rrect_sdf(x, y, hw, hh, CR)
                            sds = rrect_sdf(x - sh_off_x, y - sh_off_y, hw, hh, CR)
                            pen = 0.25 + 0.02 * abs(y + 7.5)
                            shadow = 1.0 - 0.55 * smooth(pen, -pen * 0.5, sds)
                            ao = 1.0 - 0.45 * math.exp(-max(sd0, 0.0) / 0.12)
                            # window light on the table: brighter toward the window wall
                            light = (0.55 + 0.35 * smooth(-25.0, 18.0, y)) * shadow * ao
                            # varnish sheen: soft reflection of the window
                            vx = cam[0] - x; vy = cam[1] - y; vz = cam[2]
                            lv = math.sqrt(vx * vx + vy * vy + vz * vz)
                            vx /= lv; vy /= lv; vz /= lv
                            er, eg, eb = env(-vx, -vy, vz, 22.0)
                            fr = (0.02 + 0.97 * (1 - vz) ** 5) * 0.05 * shadow
                            col[0] = tx_[0] * light * 1.05 + fr * er
                            col[1] = tx_[1] * light + fr * eg
                            col[2] = tx_[2] * light * 0.95 + fr * eb
                            dd = tt
                    acc0 += col[0]; acc1 += col[1]; acc2 += col[2]; dacc += dd
            n = ssx * ssy
            img[j, i, 0] = acc0 / n
            img[j, i, 1] = acc1 / n
            img[j, i, 2] = acc2 / n
            depth[j, i] = dacc / n


# ---------------------------------------------------------------- camera / motion
def swing_angle(phase):
    x = -math.cos(2 * math.pi * phase)          # -1 .. 1 .. -1, eased at ends
    k = 0.60
    g = x - (k / math.pi) * math.sin(math.pi * x)  # dwell around the middle (erupting) view
    g /= 1.0
    return SWING * g


def camera(phase):
    a = math.radians(swing_angle(phase))
    D = 46.0
    tilt = math.radians(27.0)
    P = np.array([D * math.cos(tilt) * math.sin(a), -D * math.sin(tilt), D * math.cos(tilt) * math.cos(a)])
    # very slight handheld-free drift (periodic)
    P += np.array([0.0, 0.25 * math.sin(2 * math.pi * phase * 2 + 0.7), 0.3 * math.sin(2 * math.pi * phase + 1.3)])
    target = np.array([0.0, 0.35, 0.0])
    f = target - P
    f /= np.linalg.norm(f)
    wu = np.array([0.0, 1.0, 0.0])   # keep the card's long axis vertical in frame (camera arcs about it)
    r = np.cross(f, wu)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return P, f, r, u


# ---------------------------------------------------------------- post
def post(img, depth, seed, focus_d):
    # depth of field (thin-lens-ish, blur in px proportional to |1/z - 1/zf|)
    coc = np.abs(1.0 / depth - 1.0 / focus_d) * 46.0 * 46.0 * 0.11
    coc = np.clip(coc, 0, 6)
    levels = [0, 1.0, 2.2, 4.0, 6.5]
    blurred = [img] + [np.stack([ndimage.gaussian_filter(img[..., c], s) for c in range(3)], -1) for s in levels[1:]]
    cs = ndimage.gaussian_filter(coc, 3)
    out = np.zeros_like(img)
    for i in range(len(levels) - 1):
        lo, hi = levels[i], levels[i + 1]
        w = np.clip((cs - lo) / (hi - lo), 0, 1)
        if i == 0:
            out = blurred[0] * (1 - w[..., None]) + blurred[1] * w[..., None]
        else:
            out = out * (1 - w[..., None]) + blurred[i + 1] * w[..., None]
    img = out
    # bloom / halation
    hi = np.clip(img - 0.85, 0, None)
    bl = np.stack([ndimage.gaussian_filter(hi[..., c], 9) for c in range(3)], -1)
    bl2 = np.stack([ndimage.gaussian_filter(hi[..., c], 35) for c in range(3)], -1)
    img = img + bl * 0.45 + bl2 * 0.25 * np.array([1.0, 0.85, 0.7])
    # exposure + filmic shoulder
    img = img * 1.12
    img = img / (1 + 0.35 * img)
    img = img * 1.35
    # warm grade, slightly lifted blacks
    img = img * np.array([1.03, 1.0, 0.94]) + np.array([0.012, 0.008, 0.012])
    # vignette
    yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
    v = ((xx - OW / 2) / (OW * 0.75)) ** 2 + ((yy - OH / 2) / (OH * 0.72)) ** 2
    img = img * (1 - 0.35 * v)[..., None]
    img = np.clip(img, 0, 1) ** (1 / 2.2)
    # film grain (fresh per frame)
    r = np.random.default_rng(seed)
    g = r.normal(0, 1, (OH // 2, OW // 2)).astype(np.float32)
    g = ndimage.zoom(g, 2, order=1)
    img = img + g[..., None] * 0.012
    return np.clip(img, 0, 1)


def load():
    views = np.load(os.path.join(WORK, 'views.npy'))
    return views, make_grime(), make_table()


def render_frame(fi, views, grime, table, ssx=3, ssy=2):
    phase = fi / NF
    P, f, r, u = camera(phase)
    focal = 540.0 / math.tan(math.radians(7.6))
    curl = 0.16 + 0.015 * 0.0
    twist = 0.035
    img = np.zeros((OH, OW, 3), np.float32)
    depth = np.zeros((OH, OW), np.float32)
    render(views, grime, table, P, f, r, u, focal, curl, twist, 0.0, -0.18, ssx, ssy, img, depth, fi * 1.37)
    focus = np.linalg.norm(P - np.array([0, 0.5, 0]))
    return post(img, depth, fi, focus)


if __name__ == '__main__':
    nb.set_num_threads(1) if hasattr(nb, 'set_num_threads') else None
    views, grime, table = load()
    mode = sys.argv[1] if len(sys.argv) > 1 else 'still'
    if mode == 'still':
        fi = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        name = sys.argv[3] if len(sys.argv) > 3 else f'still_{fi:03d}.png'
        t0 = time.time()
        im = render_frame(fi, views, grime, table)
        print('frame time', time.time() - t0)
        Image.fromarray((im * 255 + 0.5).astype(np.uint8)).save(os.path.join(WORK, name))
    elif mode == 'video':
        t0 = time.time()
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{OW}x{OH}', '-r', str(FPS),
               '-i', '-', '-c:v', 'libx264', '-crf', '18', '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
               '-threads', '1', '-an', os.path.join(OUT, 'clip.mp4')]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for fi in range(NF):
            im = render_frame(fi, views, grime, table)
            p.stdin.write((im * 255 + 0.5).astype(np.uint8).tobytes())
            if fi % 10 == 0:
                print('frame', fi, round(time.time() - t0, 1), flush=True)
                Image.fromarray((im * 255 + 0.5).astype(np.uint8)).save(os.path.join(WORK, f'vf_{fi:03d}.jpg'), quality=88)
        p.stdin.close()
        p.wait()
        print('total', time.time() - t0)
