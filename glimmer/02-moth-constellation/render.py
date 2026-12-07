"""02-moth-constellation: a sleeping face in profile made of moths.

usage:
  python3 render.py still <i> [out.png]
  python3 render.py frames <start> <end>    # writes work/frames/f_XXX.png
"""
import os
import sys
import time
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import face
from raster import draw_moths, draw_stars, draw_streaks

W, H = 1080, 1350
NDRAW = 60
HERE = os.path.dirname(os.path.abspath(__file__))
TAU = 2 * np.pi


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def sample(F, x, y):
    xi = np.clip(x.astype(int), 0, W - 1)
    yi = np.clip(y.astype(int), 0, H - 1)
    return F[yi, xi]


# ---------------------------------------------------------------- timeline
def breath(t):
    """0 exhaled .. 1 inhaled, peak at t=0.5"""
    return 0.5 - 0.5 * np.cos(TAU * t)


def lid_open(t):
    """eyelid opening amount 0..1 (half-open = 1)."""
    return smoothstep(0.37, 0.49, t) * (1 - smoothstep(0.60, 0.74, t))


SWEEP_DIR = np.array([0.55, -0.835])
SWEEP_PERIOD = 2500.0
EYE_PROJ = face.EYE[0] * SWEEP_DIR[0] + face.EYE[1] * SWEEP_DIR[1]


def sweep(x, y, t):
    """diagonal band of light travelling up the face; periodic over the loop"""
    pr = x * SWEEP_DIR[0] + y * SWEEP_DIR[1]
    c = EYE_PROJ + (t - 0.30) * SWEEP_PERIOD
    d = (pr - c + SWEEP_PERIOD / 2) % SWEEP_PERIOD - SWEEP_PERIOD / 2
    return np.exp(-0.5 * (d / 55.0) ** 2) + 0.2 * np.exp(-0.5 * (d / 170.0) ** 2)


def ring(x, y, t):
    """ring of light radiating from the eye after it opens"""
    if t < 0.47:
        return np.zeros_like(x)
    age = (t - 0.47) / 0.53
    r = age * 900.0
    d = np.hypot(x - face.EYE[0], y - face.EYE[1])
    amp = (1 - age) ** 1.5 * smoothstep(0.0, 0.05, age)
    return amp * np.exp(-0.5 * ((d - r) / (40 + 60 * age)) ** 2)


# ---------------------------------------------------------------- scene
def eye_geom(o):
    """aperture of the eye in profile: returns function of x -> (y_up, y_lo)"""
    xs = np.array([p[0] for p in face.EYE_LID], float)
    ys = np.array([p[1] for p in face.EYE_LID], float)
    xf, xb = xs[0] + 2, xs[-1]

    def f(x):
        yl = np.interp(x, xs, ys)
        q = np.clip((xb - x) / (xb - xf), 0, 1)
        front = np.clip((x - xf + 4) / 8.0, 0, 1)
        hgt = o * 30.0 * q ** 0.6 * np.sqrt(front)
        return yl - hgt * 0.85, yl + hgt * 0.15
    return f


def build_scene(seed=7):
    rng = np.random.default_rng(seed)
    F = face.load()
    mask, key, ao, rim, h, edge = F['mask'], F['key'], F['ao'], F['rim'], F['h'], F['edge']
    lum = np.clip((0.10 + 0.95 * key) * ao, 0, 1.3)
    Yg, Xg = np.mgrid[0:H, 0:W].astype(np.float32)

    # dissolve noise
    nz = ndi.gaussian_filter(rng.standard_normal((H // 8 + 1, W // 8 + 1)).astype(np.float32), 3)
    nz = ndi.zoom(nz / nz.std(), 8, order=1)[:H, :W]
    fade_back = np.clip((960 - Xg) / 240 + 0.35 * nz, 0, 1)
    fade_neck = np.clip((1110 - Yg) / 200 + 0.35 * nz, 0, 1)
    # focal spotlight centred near the eye / cheek
    spot = 0.40 + 0.80 * np.exp(-((Xg - 430) ** 2 + (Yg - 590) ** 2) / (2 * 250 ** 2))
    eye_zone = ((Xg - 398) / 34) ** 2 + ((Yg - 518) / 15) ** 2 < 1
    shade = np.clip(lum * spot + 0.6 * rim, 0, 1.2)
    dens = mask * fade_back * fade_neck * (0.18 + 0.82 * np.clip(shade, 0, 1))
    dens = dens * (1 + 0.6 * edge)
    dens[eye_zone] = 0
    dens = np.clip(dens / dens.max(), 0, 1)

    # feature proximity -> smaller moths
    feat = np.zeros((H, W), np.float32)
    for (fx, fy, fs) in [(398, 522, 50), (305, 700, 35), (315, 780, 40), (700, 600, 60), (300, 650, 40), (345, 470, 40)]:
        feat = np.maximum(feat, np.exp(-((Xg - fx) ** 2 + (Yg - fy) ** 2) / (2 * fs * fs)))
    feat = np.maximum(feat, edge * 0.6)

    def rsample(D, N, x0=250, x1=1040, y0=120, y1=1300):
        xs, ys = [], []
        while len(xs) < N:
            cx = rng.uniform(x0, x1, 40000)
            cy = rng.uniform(y0, y1, 40000)
            ok = rng.random(40000) < sample(D, cx, cy)
            xs.extend(cx[ok]); ys.extend(cy[ok])
        return np.array(xs[:N], np.float32), np.array(ys[:N], np.float32)

    # ---- surface moths via rejection sampling
    N_SURF = 6400
    sx, sy = rsample(dens, N_SURF)
    n = N_SURF
    fe = sample(feat, sx, sy)
    size = np.exp(rng.normal(np.log(11.5), 0.35, n)) * (1 - 0.45 * fe)
    size = np.clip(size, 4.5, 24.0)
    kind = np.zeros(n, int)
    # a few hero moths on broad planes
    heroes = [(440, 340, 24), (520, 420, 21), (520, 560, 25), (468, 655, 22), (610, 480, 27),
              (430, 872, 19), (560, 760, 23), (650, 370, 23), (600, 960, 21), (770, 430, 20)]
    hx = np.array([p[0] for p in heroes], np.float32)
    hy = np.array([p[1] for p in heroes], np.float32)
    hs = np.array([p[2] for p in heroes], np.float32)
    # rim moths: small, dense, along the front profile, they draw the silhouette
    outl = face.catmull(face.FRONT, n=40, closed=False)
    seglen = np.hypot(*np.diff(outl, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seglen)])
    N_RIM = 900
    tpos = np.sort(rng.uniform(0, cum[-1], N_RIM))
    rx_ = np.interp(tpos, cum, outl[:, 0]); ry_ = np.interp(tpos, cum, outl[:, 1])
    ok = ry_ < 1080
    tpos, rx_, ry_ = tpos[ok], rx_[ok], ry_[ok]
    tdx = np.interp(tpos + 2, cum, outl[:, 0]) - np.interp(tpos - 2, cum, outl[:, 0])
    tdy = np.interp(tpos + 2, cum, outl[:, 1]) - np.interp(tpos - 2, cum, outl[:, 1])
    tl_ = np.hypot(tdx, tdy) + 1e-6
    nxr, nyr = tdy / tl_, -tdx / tl_          # inward normal (front profile runs top->bottom, face to the right)
    inset = rng.uniform(1, 9, rx_.size)
    rx_ = rx_ + nxr * inset; ry_ = ry_ + nyr * inset
    nr = rx_.size
    rs = np.clip(np.exp(rng.normal(np.log(6.0), 0.25, nr)), 3.5, 10)
    sx = np.concatenate([sx, hx, rx_.astype(np.float32)])
    sy = np.concatenate([sy, hy, ry_.astype(np.float32)])
    size = np.concatenate([size, hs, rs.astype(np.float32)])
    kind = np.concatenate([kind, np.zeros(len(heroes), int), np.ones(nr, int)])
    n = sx.size

    # orientation: contour flow blended with "up"
    gy, gx = np.gradient(ndi.gaussian_filter(h, 14))
    tx, ty = -sample(gy, sx, sy), sample(gx, sx, sy)
    flip = ty > 0
    tx[flip] *= -1; ty[flip] *= -1
    tl = np.hypot(tx, ty) + 1e-6
    dxv = 0.75 * tx / tl + 0.0
    dyv = 0.75 * ty / tl - 0.55
    ang = np.arctan2(dyv, dxv) + rng.normal(0, 0.30, n)
    # rim moths point along the profile, upward
    rimang = np.arctan2(-tdy / tl_, -tdx / tl_)
    ang[kind == 1] = rimang + rng.normal(0, 0.25, nr)

    L = sample(lum, sx, sy)
    Sp = sample(spot, sx, sy)
    Rm = sample(rim, sx, sy)
    Rm[kind == 1] = np.maximum(Rm[kind == 1], 0.5)
    hgt = sample(h, sx, sy)
    # colour script: lit planes warm (rose/gold), midtones teal, shadows sapphire/amethyst
    lit = smoothstep(0.30, 0.90, L * Sp)
    hue = 5.5 + (9.6 - 5.5) * lit + rng.normal(0, 0.28, n)
    hue = np.where(rng.random(n) < 0.04, 3.2 + rng.normal(0, 0.3, n), hue)  # emerald accents
    hue = np.where(Rm > 0.3, 4.2 + rng.normal(0, 0.3, n), hue)
    lips = np.exp(-((sx - 318) ** 2 + (sy - 780) ** 2) / (2 * 24 ** 2))
    hue = np.where(rng.random(n) < lips * 1.5, rng.normal(0.25, 0.25, n), hue)
    ear = np.exp(-((sx - 700) ** 2 / (2 * 45 ** 2) + (sy - 600) ** 2 / (2 * 75 ** 2)))
    hue = np.where(rng.random(n) < ear, 6.9 + rng.normal(0, 0.35, n), hue)
    backz = smoothstep(720, 950, sx)
    hue = hue * (1 - backz) + (6.3 + rng.normal(0, 0.4, n)) * backz
    val = (0.04 + 0.85 * (L * Sp) ** 1.6 + 0.55 * Rm) * rng.uniform(0.7, 1.25, n)
    val *= (1 - 0.72 * backz)
    hsp = rng.uniform(0.25, 0.6, n)
    sat = rng.uniform(0.85, 1.0, n)
    eye = rng.choice([0, 1, 2, 3], n, p=[0.35, 0.35, 0.2, 0.1])
    freq = rng.choice([1, 2, 3], n, p=[0.45, 0.4, 0.15])
    amp = np.where(rng.random(n) < 0.6, rng.uniform(0.25, 0.45, n), rng.uniform(0.05, 0.15, n))
    phase = rng.random(n)
    depth = hgt + rng.normal(0, 12, n) + size * 1.5 + kind * 400
    surf = dict(x=sx, y=sy, s=size, a=ang, hue=hue, hsp=hsp, val=val, sat=sat, eye=eye,
                freq=freq, amp=amp, phase=phase, L=L * Sp, depth=depth)

    # deep micro-moths: the body of the swarm under the visible layer
    N_MIC = 9000
    mx, my = rsample(dens, N_MIC)
    Lm = sample(lum, mx, my) * sample(spot, mx, my)
    bz = smoothstep(720, 950, mx)
    lm = smoothstep(0.30, 0.90, Lm)
    mic = dict(x=mx, y=my, s=np.clip(np.exp(rng.normal(np.log(3.6), 0.25, N_MIC)), 2.2, 6).astype(np.float32),
               a=rng.normal(-np.pi / 2, 0.6, N_MIC),
               hue=(5.5 + (9.6 - 5.5) * lm) * (1 - bz) + 6.3 * bz + rng.normal(0, 0.35, N_MIC),
               hsp=np.full(N_MIC, 0.5), val=(0.03 + 0.5 * Lm ** 1.5) * rng.uniform(0.5, 1.0, N_MIC) * (1 - 0.5 * bz),
               sat=np.full(N_MIC, 0.9), eye=np.zeros(N_MIC, int), freq=rng.choice([2, 3, 4], N_MIC),
               amp=rng.uniform(0.2, 0.45, N_MIC), phase=rng.random(N_MIC), L=Lm,
               depth=np.full(N_MIC, -1000.0) + rng.random(N_MIC))
    surf = {k: np.concatenate([mic[k], surf[k]]) for k in surf}
    order = np.argsort(surf['depth'])
    surf = {k: v[order] for k, v in surf.items()}
    surf['seed'] = rng.integers(1, 2 ** 30, surf['x'].size)

    # ---- eyelid moths (upper lid, between brow and lid line)
    lx, ly = [], []
    while len(lx) < 150:
        cx = rng.uniform(362, 436, 2000)
        cy = rng.uniform(486, 532, 2000)
        yl = np.interp(cx, [p[0] for p in face.EYE_LID], [p[1] for p in face.EYE_LID])
        ok = (cy < yl + 1) & (cy > 490 + (cx - 362) * 0.02) & (sample(mask, cx, cy) > 0.5)
        ok &= ((cx - 398) / 40) ** 2 + ((cy - 514) / 22) ** 2 < 1
        lx.extend(cx[ok]); ly.extend(cy[ok])
    lid = dict(x=np.array(lx[:150], np.float32), y=np.array(ly[:150], np.float32))
    nl = 150
    lid['s'] = rng.uniform(3.8, 6.5, nl).astype(np.float32)
    lid['a'] = (-np.pi / 2 + rng.normal(0, 0.4, nl)).astype(np.float32)
    lid['hue'] = rng.normal(8.6, 0.5, nl)
    lid['val'] = rng.uniform(0.35, 0.7, nl)
    lid['phase'] = rng.random(nl)
    lid['seed'] = rng.integers(1, 2 ** 30, nl)
    # lash moths along the lid line, pointing down/forward
    nla = 15
    lax = np.linspace(370, 428, nla) + rng.normal(0, 0.8, nla)
    lash = dict(x=lax.astype(np.float32), s=np.linspace(6.5, 4.2, nla).astype(np.float32),
                a=(np.pi / 2 + 0.55 + rng.normal(0, 0.12, nla)).astype(np.float32),
                phase=rng.random(nla), seed=rng.integers(1, 2 ** 30, nla))

    # ---- loose cloud moths (dissolving back of the head, drifting hair)
    N_LOOSE = 1150
    lx, ly = [], []
    dist_out = ndi.distance_transform_edt(mask < 0.5)
    cloud_d = np.exp(-dist_out / 70.0) * smoothstep(560, 900, Xg) * (Yg < 1100)
    cloud_d += 0.6 * mask * (1 - fade_back) * (Xg > 650)
    cloud_d += 0.5 * mask * (1 - fade_neck) * (Yg > 950)
    cloud_d += 0.5 * np.exp(-dist_out / 40.0) * (Yg < 330)
    cloud_d = cloud_d / cloud_d.max()
    while len(lx) < N_LOOSE:
        cx = rng.uniform(300, 1080, 30000)
        cy = rng.uniform(80, 1350, 30000)
        ok = rng.random(30000) < sample(cloud_d, cx, cy)
        lx.extend(cx[ok]); ly.extend(cy[ok])
    lx = np.array(lx[:N_LOOSE], np.float32)
    ly = np.array(ly[:N_LOOSE], np.float32)
    nlo = N_LOOSE
    loose = dict(x=lx, y=ly)
    loose['s'] = np.clip(np.exp(rng.normal(np.log(6.5), 0.4, nlo)), 3, 16).astype(np.float32)
    loose['a'] = rng.uniform(-np.pi, np.pi, nlo)
    loose['hue'] = rng.normal(6.2, 0.9, nlo)
    loose['val'] = rng.uniform(0.08, 0.5, nlo) * (0.4 + 0.6 * sample(lum, lx, ly) + 0.3)
    loose['orb'] = rng.uniform(4, 22, nlo)
    loose['ofreq'] = rng.choice([1, 1, 2], nlo)
    loose['ophase'] = rng.random(nlo)
    loose['freq'] = rng.choice([3, 4, 5, 6], nlo)
    loose['phase'] = rng.random(nlo)
    loose['eye'] = rng.choice([0, 1, 2], nlo)
    loose['seed'] = rng.integers(1, 2 ** 30, nlo)
    loose['front'] = rng.random(nlo) < 0.3

    # ---- falling wing dust: spawn on the lower surfaces of the swarm
    N_DUST = 8500
    w_sp = (surf['val'] * (0.3 + smoothstep(450, 950, surf['y'])))
    w_sp = w_sp / w_sp.sum()
    idx = rng.choice(len(surf['x']), N_DUST, p=w_sp)
    dust = dict(x=surf['x'][idx] + rng.normal(0, 6, N_DUST), y=surf['y'][idx] + rng.normal(0, 6, N_DUST))
    dust['ph'] = rng.random(N_DUST)
    dust['fall'] = rng.uniform(120, 520, N_DUST)
    dust['sway'] = rng.uniform(2, 14, N_DUST)
    dust['swf'] = rng.choice([1, 2, 3], N_DUST)
    dust['swp'] = rng.random(N_DUST)
    dcol = np.array([(1, 1, 1), (1, .78, .35), (.5, .9, 1), (1, .45, .7), (.7, .55, 1)], np.float32)
    dust['c'] = dcol[rng.choice(5, N_DUST, p=[0.35, 0.3, 0.15, 0.1, 0.1])]
    dust['i'] = (rng.pareto(2.4, N_DUST) + 0.3) * 0.65
    dust['vel'] = dust['fall']

    # ---- exhale plume from lips / nostril
    N_PL = 700
    src = np.array([(300, 704), (306, 780)], np.float32)
    k = rng.integers(0, 2, N_PL)
    plume = dict(x=src[k, 0] + rng.normal(0, 3, N_PL), y=src[k, 1] + rng.normal(0, 3, N_PL))
    ang_p = rng.normal(np.pi * 1.04, 0.35, N_PL)
    spd = rng.uniform(50, 230, N_PL)
    plume['vx'] = spd * np.cos(ang_p)
    plume['vy'] = -spd * np.sin(ang_p) + 30
    plume['curl'] = rng.uniform(5, 25, N_PL)
    plume['cph'] = rng.random(N_PL) * TAU
    plume['t0'] = rng.uniform(0.53, 0.78, N_PL)
    # a few tiny moths are breathed out with the glitter
    N_EX = 16
    ksrc = rng.integers(0, 2, N_EX)
    exm = dict(x=src[ksrc, 0], y=src[ksrc, 1], vx=rng.uniform(-170, -60, N_EX), vy=rng.uniform(-110, 30, N_EX),
               t0=rng.uniform(0.52, 0.68, N_EX), s=rng.uniform(4.5, 8.0, N_EX), hue=rng.normal(2.0, 0.8, N_EX),
               ph=rng.random(N_EX), seed=rng.integers(1, 2 ** 30, N_EX), wob=rng.uniform(6, 18, N_EX))
    plume['c'] = dcol[rng.choice(5, N_PL, p=[0.3, 0.4, 0.15, 0.1, 0.05])]
    plume['i'] = (rng.pareto(2.5, N_PL) + 0.3) * 0.3

    # ---- far plane micro sparkle
    N_FAR = 2200
    far = dict(x=rng.uniform(0, W, N_FAR), y=rng.uniform(0, H, N_FAR))
    far['i'] = np.exp(rng.normal(np.log(0.045), 0.8, N_FAR))
    far['c'] = dcol[rng.choice(5, N_FAR, p=[0.4, 0.2, 0.2, 0.1, 0.1])] * 0.7 + 0.3

    # ---- near plane bokeh discs (kept away from the focal eye)
    N_BK = 13
    headzone = ndi.gaussian_filter(mask, 40)
    bx, by = [], []
    while len(bx) < N_BK:
        x, y = rng.uniform(-40, W + 40), rng.uniform(-40, H + 40)
        if np.hypot(x - 450, (y - 600) * 0.75) < 430:
            continue
        if headzone[int(np.clip(y, 0, H - 1)), int(np.clip(x, 0, W - 1))] > 0.08:
            continue
        bx.append(x); by.append(y)
    bok = dict(x=np.array(bx), y=np.array(by))
    bok['r'] = np.exp(rng.normal(np.log(26), 0.45, N_BK))
    bok['i'] = rng.uniform(0.03, 0.10, N_BK)
    bcol = np.array([(1, .55, .12), (1, .18, .45), (.1, .6, 1), (.45, .2, 1), (1, .35, .1), (.1, .3, 1)], np.float32)
    bok['c'] = bcol[rng.choice(6, N_BK)]
    bok['orb'] = rng.uniform(8, 40, N_BK)
    bok['ph'] = rng.random(N_BK)

    # near out-of-focus moths drifting across the foreground (periodic paths)
    near_m = dict(cx=np.array([150, 960, 880]), cy=np.array([1180, 170, 1230]),
                  rx=np.array([70, 50, 60]), ry=np.array([30, 40, 25]), s=np.array([120, 80, 95]),
                  hue=np.array([2.0, 4.6, 6.5]), ph=np.array([0.1, 0.5, 0.8]))

    return dict(surf=surf, lid=lid, lash=lash, loose=loose, dust=dust, plume=plume, exm=exm, far=far,
                bok=bok, near=near_m, lum=lum)


# ---------------------------------------------------------------- per drawing
def draw(i, S, save_layers=False):
    t = i / NDRAW
    rng = np.random.default_rng(1000 + i)  # boil
    br = breath(t)
    o = lid_open(t)
    k_scale = 1 + 0.032 * (br - 0.5)
    pivot = np.array([620.0, 700.0])
    tilt = -0.006 * (br - 0.5)  # head tips back on inhale
    ct, st = np.cos(tilt), np.sin(tilt)

    def xform(x, y, kk=k_scale):
        dx, dy = (x - pivot[0]) * kk, (y - pivot[1]) * kk
        return pivot[0] + dx * ct - dy * st, pivot[1] + dx * st + dy * ct

    img = np.zeros((H, W, 3), np.float32)

    # ---- far micro sparkle (twinkling)
    F = S['far']
    tw = rng.random(F['x'].size) ** 2.0 * 1.6
    fi = (F['i'] * tw).astype(np.float32)
    nf = fi.size
    draw_stars(img, F['x'].astype(np.float32), F['y'].astype(np.float32), F['c'].astype(np.float32), fi,
               np.where(fi > 0.25, fi * 10, 0).astype(np.float32), np.full(nf, 4, np.int64),
               np.zeros(nf, np.float32), np.full(nf, 0.8, np.float32))
    # faint cool haze around the head (depth / atmosphere)
    haze = S.get('haze')
    if haze is None:
        Fm = face.load()['mask']
        hz = ndi.gaussian_filter(Fm, 70)
        S['haze'] = haze = (hz[..., None] * np.array([0.0015, 0.002, 0.008], np.float32)).astype(np.float32)
    img += haze * (0.8 + 0.4 * br)

    rgb = np.zeros((H, W, 3), np.float32)
    alp = np.zeros((H, W), np.float32)
    GMAX = 400000
    glx = np.zeros(GMAX, np.float32); gly = np.zeros(GMAX, np.float32)
    glc = np.zeros((GMAX, 3), np.float32); gli = np.zeros(GMAX, np.float32)
    gcount = np.zeros(1, np.int64)
    frame = i + 1

    def moths(x, y, s, a, opn, beat, hue, hsp, val, tint, sat, eye, seed, gprob=0.045, emissive=1.0):
        n = x.size
        f32 = lambda v: np.ascontiguousarray(np.broadcast_to(np.asarray(v, np.float32), (n,)))
        draw_moths(rgb, alp, f32(x), f32(y), f32(s), f32(a), f32(opn), f32(beat), f32(hue), f32(hsp),
                   f32(val), np.ascontiguousarray(np.broadcast_to(np.asarray(tint, np.float32), (n, 3))),
                   f32(sat), np.ascontiguousarray(np.broadcast_to(np.asarray(eye, np.int64), (n,))),
                   np.ascontiguousarray(np.broadcast_to(np.asarray(seed, np.int64), (n,))),
                   frame, glx, gly, glc, gli, gcount, GMAX, gprob, emissive)

    # ---- loose moths behind
    Lo = S['loose']
    ang_o = TAU * (Lo['ofreq'] * t + Lo['ophase'])
    lxx = Lo['x'] + Lo['orb'] * np.cos(ang_o)
    lyy = Lo['y'] + Lo['orb'] * 0.6 * np.sin(ang_o)
    lox, loy = xform(lxx, lyy, 1 + 0.07 * (br - 0.5))
    lox = lox + rng.normal(0, 0.6, lox.size); loy = loy + rng.normal(0, 0.6, loy.size)
    lb_loose = lb = TAU * (Lo['freq'] * t + Lo['phase'])
    lopen = 0.55 + 0.45 * np.cos(lb)
    lang = Lo['a'] + 0.4 * np.sin(ang_o)
    wv = sweep(lox, loy, t) + ring(lox, loy, t)
    lval_lo = lval = Lo["val"] * (1 + 1.5 * wv) * (1 - 0.3 * o)
    back = ~Lo['front']
    tint_l = np.array([0.8, 0.85, 1.15])
    moths(lox[back], loy[back], Lo['s'][back], lang[back], lopen[back], lb[back], Lo['hue'][back] + rng.normal(0, 0.05, back.sum()),
          1.0, lval[back], tint_l, 0.85, Lo['eye'][back], Lo['seed'][back])

    # ---- surface moths
    Sm = S['surf']
    n = Sm['x'].size
    sxx, syy = xform(Sm['x'], Sm['y'])
    # moths very close to the eye are lit by it
    sxx = sxx + rng.normal(0, 0.55, n); syy = syy + rng.normal(0, 0.55, n)
    beat = TAU * (Sm['freq'] * t + Sm['phase'])
    opn = 1 - Sm['amp'] * (1 - np.cos(beat)) - 0.05
    wv = sweep(sxx, syy, t) + 0.45 * ring(sxx, syy, t)
    deye = np.hypot(sxx - face.EYE[0], syy - face.EYE[1])
    eglow = o * (np.exp(-0.5 * (deye / 50.0) ** 2) * 0.6 + np.exp(-0.5 * (deye / 140.0) ** 2) * 0.12)
    sock = 1 - 0.8 * np.exp(-0.5 * ((sxx - 395) ** 2 / 40 ** 2 + (syy - 515) ** 2 / 28 ** 2))
    val = Sm['val'] * sock * (1 + 0.7 * wv) * (1 - 0.38 * o + eglow) + 0.12 * eglow
    warm = np.clip(eglow * 0.6 + wv * 0.25, 0, 1)
    tint = np.stack([1 + 0.25 * warm, 1 + 0.05 * warm, 1 - 0.25 * warm], -1)
    hue = Sm['hue'] + rng.normal(0, 0.06, n) + 0.25 * np.sin(TAU * t + Sm['x'] * 0.01)
    moths(sxx, syy, Sm['s'], Sm['a'] + rng.normal(0, 0.04, n), opn, beat, hue, Sm['hsp'], val, tint,
          Sm['sat'], Sm['eye'], Sm['seed'])

    # ---- eye moth (under the lid, above the surface), clipped to the aperture
    eye_glow = None
    eye_g = (0, 0)
    if o > 0.01:
        rgb_save, alp_save = rgb, alp
        rgb = np.zeros((H, W, 3), np.float32); alp = np.zeros((H, W), np.float32)
        g_before = int(gcount[0])
        ex, ey = xform(np.array([398.0]), np.array([512.0]))
        eb = TAU * (2 * t) + 0.3
        moths(ex, ey, 38.0, -np.pi / 2 + 0.10, 0.88 + 0.12 * np.cos(eb), np.array([eb]), 1.45, 0.7,
              0.8 + 0.9 * o, [1.0, 0.95, 0.85], 1.0, 3, 4242, gprob=0.03, emissive=1.0)
        fap = eye_geom(o)
        Xs = np.arange(W, dtype=np.float32)
        yu, yl = fap(Xs)
        yyc = np.arange(H, dtype=np.float32)[:, None]
        dxe, dye = ex[0] - 398.0, ey[0] - 512.0
        yu2 = np.interp(Xs - dxe, Xs, yu) + dye
        yl2 = np.interp(Xs - dxe, Xs, yl) + dye
        ap = np.clip(np.minimum(yyc - yu2[None, :], yl2[None, :] - yyc) + 0.5, 0, 1)
        ap *= ((Xs > 366 + dxe) & (Xs < 432 + dxe))[None, :]
        eye_glow = (ndi.gaussian_filter(rgb, (7, 7, 0)) * 0.30 + ndi.gaussian_filter(rgb * ap[..., None], (2.5, 2.5, 0)) * 0.35) * o
        halo = ndi.gaussian_filter(rgb[::4, ::4] * ap[::4, ::4, None], (9, 9, 0))
        hl = halo.mean(-1, keepdims=True)
        eye_glow += np.repeat(np.repeat(hl, 4, 0), 4, 1)[:H, :W] * 2.6 * o * np.array([1.0, 0.62, 0.28], np.float32)  # light shining through the lid
        e_rgb = rgb * ap[..., None]
        ealp = alp * ap
        rgb, alp = rgb_save, alp_save
        rgb[:] = rgb * (1 - ealp[..., None]) + e_rgb
        alp[:] = alp * (1 - ealp) + ealp
        gc = int(gcount[0])
        if gc > g_before:
            idx = np.arange(g_before, gc)
            keep = ap[np.clip(gly[idx].astype(int), 0, H - 1), np.clip(glx[idx].astype(int), 0, W - 1)] > 0.3
            kk = idx[keep]
            m = kk.size
            glx[g_before:g_before + m] = glx[kk]; gly[g_before:g_before + m] = gly[kk]
            glc[g_before:g_before + m] = glc[kk]; gli[g_before:g_before + m] = gli[kk] * 0.6
            gcount[0] = g_before + m
            eye_g = (g_before, g_before + m)

    # ---- upper eyelid moths and lashes (fold up as the lid opens)
    Ld = S['lid']
    fap = eye_geom(o)
    yl_closed = np.interp(Ld['x'], [p[0] for p in face.EYE_LID], [p[1] for p in face.EYE_LID])
    yu, _ = fap(Ld['x'])
    top = 488.0
    yy = top + (Ld['y'] - top) * np.clip((yu - top) / (yl_closed - top), 0.12, 1)
    lxx, lyy = xform(Ld['x'], yy)
    lb = TAU * (2 * t + Ld['phase'])
    lval = Ld['val'] * (1 + 0.8 * (sweep(lxx, lyy, t) + ring(lxx, lyy, t))) + o * 0.35
    moths(lxx + rng.normal(0, 0.4, lxx.size), lyy + rng.normal(0, 0.4, lxx.size), Ld['s'], Ld['a'],
          0.8 + 0.15 * np.cos(lb), lb, Ld['hue'], 1.0, lval, [1.0, 0.95, 1.05], 0.9, 0, Ld['seed'])
    La = S['lash']
    yu_l, _ = fap(La['x'])
    lax, lay = xform(La['x'], yu_l + 1.5)
    lbb = TAU * (3 * t + La['phase'])
    moths(lax, lay, La['s'], La['a'] - o * 0.5, 0.7 + 0.25 * np.cos(lbb), lbb, 2.1, 0.5,
          0.6 + 0.8 * o, [1.0, 0.85, 0.6], 1.0, 0, La['seed'])

    # ---- loose moths in front
    fr = Lo['front']
    moths(lox[fr], loy[fr], Lo['s'][fr], lang[fr], lopen[fr], lb_loose[fr],
          Lo["hue"][fr], 1.0, lval_lo[fr] * 1.2, tint_l, 0.85, Lo['eye'][fr], Lo['seed'][fr])

    # ---- tiny moths breathed out with the exhale
    E = S['exm']
    ea = (t - E['t0']) / (0.97 - E['t0'])
    eo = (ea > 0) & (ea < 1)
    if eo.any():
        a_ = ea[eo]
        x0, y0 = xform(E['x'][eo], E['y'][eo])
        exx = x0 + E['vx'][eo] * a_ + E['wob'][eo] * np.sin(a_ * 9 + E['ph'][eo] * TAU)
        eyy = y0 + E['vy'][eo] * a_ + E['wob'][eo] * 0.6 * np.cos(a_ * 7 + E['ph'][eo] * TAU)
        eb_ = TAU * (5 * a_ + E['ph'][eo])
        env = smoothstep(0, 0.12, a_) * (1 - smoothstep(0.55, 1.0, a_))
        moths(exx, eyy, E['s'][eo] * smoothstep(-0.2, 0.25, a_), np.arctan2(E['vy'][eo], E['vx'][eo]) + 0.3 * np.sin(eb_ * 0.5),
              0.5 + 0.5 * np.cos(eb_), eb_, E['hue'][eo], 0.8, 0.9 * env, [1.0, 0.95, 0.85], 1.0, 1, E['seed'][eo])

    img = img * (1 - alp[..., None]) + rgb
    if eye_glow is not None:
        img += eye_glow

    # ---- glints with star-filter flares (re-seeded every drawing)
    gc = int(gcount[0])
    gx, gy, gcol, gi = glx[:gc], gly[:gc], glc[:gc], gli[:gc]
    wv_g = sweep(gx, gy, t) + 0.5 * ring(gx, gy, t)
    u = rng.random(gc)
    base = gi * (0.17 + 1.2 * u ** 9)
    inten = base * (1 + 1.5 * wv_g)
    supp = 1 - 0.9 * np.exp(-0.5 * ((gx - 395) ** 2 / 42 ** 2 + (gy - 514) ** 2 / 32 ** 2))
    supp *= 1 - 0.35 * o
    supp[eye_g[0]:eye_g[1]] = 1.0
    inten *= supp
    # pick the flaring stars: brightest, plus a palette mix toward white/gold/cyan/rose/violet
    pcol = np.array([(1, 1, 1), (1, .8, .4), (.55, .9, 1), (1, .5, .75), (.75, .6, 1)], np.float32)
    mixc = pcol[rng.integers(0, 5, gc)]
    gcol = np.clip(0.5 * np.clip(gcol, 0, 2) / 2 + 0.5 * mixc, 0, 1).astype(np.float32)
    order_ = np.argsort(-inten)
    rank = np.empty(gc, int); rank[order_] = np.arange(gc)
    thr = np.quantile(base, 0.9915) if gc > 100 else 1e9
    flare = (inten > thr) & (rank < 380)
    small_arm = ~flare & (rank < 1500)
    ref = thr * 3.0
    ln = np.where(flare, np.minimum(9 + 42 * np.clip(inten / (ref + 1e-6), 0, 1) ** 0.7 * rng.uniform(0.45, 1.25, gc), 58),
                  np.where(small_arm, 3.0 + 4.0 * rng.random(gc), 0))
    npnt = rng.choice([4, 4, 4, 4, 6, 8], gc)
    rot = np.where(npnt == 6, rng.uniform(0, 1, gc), rng.normal(0, 0.06, gc))
    halo = np.where(flare, 3.0 + 3 * rng.random(gc), 1.2)
    draw_stars(img, gx.astype(np.float32), gy.astype(np.float32), gcol, np.minimum(inten, 3.0).astype(np.float32),
               ln.astype(np.float32), npnt.astype(np.int64), rot.astype(np.float32), halo.astype(np.float32))

    # ---- falling wing dust
    D = S['dust']
    age = (t + D['ph']) % 1.0
    x0, y0 = xform(D['x'], D['y'])
    dy = D['fall'] * (age + 0.6 * age * age) / 1.6
    swp = TAU * (D['swf'] * t + D['swp'])
    dxs = D['sway'] * np.sin(swp)
    px = x0 + dxs
    py = y0 + dy
    env = smoothstep(0.0, 0.06, age) * (1 - age) ** 1.6
    tw = rng.random(px.size) ** 1.5 * 1.8
    wv = sweep(px, py, t)
    di = D['i'] * env * tw * (1 + 1.5 * wv)
    vel = D['fall'] * (1 + 1.2 * age) / 1.6 / NDRAW  # px per drawing
    draw_streaks(img, px.astype(np.float32), py.astype(np.float32), (D['sway'] * 0.1 * np.cos(swp)).astype(np.float32),
                 (vel * 0.4).astype(np.float32), D['c'], di.astype(np.float32))
    big = di > np.quantile(di, 0.985)
    if big.any():
        nb = int(big.sum())
        draw_stars(img, px[big].astype(np.float32), py[big].astype(np.float32), D['c'][big], (di[big] * 0.8).astype(np.float32),
                   np.minimum(5 + 14 * di[big], 26).astype(np.float32), np.full(nb, 4, np.int64), rng.normal(0, 0.05, nb).astype(np.float32),
                   np.full(nb, 2.0, np.float32))

    # ---- exhale plume
    P = S['plume']
    ag = (t - P['t0']) / (1.0 - P['t0'])
    on = (ag > 0) & (ag < 1)
    if on.any():
        a_ = ag[on]
        x0, y0 = xform(P['x'][on], P['y'][on])
        dec = a_ * (1 - 0.45 * a_)
        ppx = x0 + P['vx'][on] * dec + P['curl'][on] * np.sin(a_ * 7 + P['cph'][on]) * a_
        ppy = y0 + P['vy'][on] * dec + 70 * a_ * a_ + P['curl'][on] * np.cos(a_ * 7 + P['cph'][on]) * a_
        pe = smoothstep(0, 0.08, a_) * (1 - a_) ** 1.3 * rng.random(a_.size) ** 2 * 2.6
        npl = a_.size
        pi_ = (P['i'][on] * pe).astype(np.float32)
        draw_stars(img, ppx.astype(np.float32), ppy.astype(np.float32), P['c'][on], pi_,
                   np.where(pi_ > 0.45, 4 + 10 * pi_, 0).astype(np.float32), np.full(npl, 4, np.int64),
                   rng.normal(0, 0.05, npl).astype(np.float32), np.full(npl, 1.5, np.float32))

    # ---- near plane: bokeh + out-of-focus moths (half res, blurred)
    hw, hh = W // 2, H // 2
    near = np.zeros((hh, hw, 3), np.float32)
    B = S['bok']
    yy, xx = np.mgrid[0:hh, 0:hw].astype(np.float32)
    for k in range(B['x'].size):
        a_ = TAU * (t + B['ph'][k])
        cx = (B['x'][k] + B['orb'][k] * np.cos(a_)) / 2
        cy = (B['y'][k] + B['orb'][k] * 0.7 * np.sin(a_) - 12 * br) / 2
        r = B['r'][k] / 2
        x0, x1 = int(max(cx - r - 3, 0)), int(min(cx + r + 3, hw))
        y0, y1 = int(max(cy - r - 3, 0)), int(min(cy + r + 3, hh))
        if x0 >= x1 or y0 >= y1:
            continue
        d = np.hypot(xx[y0:y1, x0:x1] - cx, yy[y0:y1, x0:x1] - cy) / r
        disc = np.clip((1 - d) * r * 0.6, 0, 1) * (0.55 + 0.45 * d ** 3)  # brighter rim
        inten = B['i'][k] * (0.85 + 0.3 * rng.random()) * (1 + 0.6 * np.sin(a_ * 2))
        near[y0:y1, x0:x1] += disc[..., None] * B['c'][k] * inten
    Nm = S['near']
    nrgb = np.zeros((hh, hw, 3), np.float32)
    nalp = np.zeros((hh, hw), np.float32)
    for k in range(3):
        a_ = TAU * (t + Nm['ph'][k])
        cx = (Nm['cx'][k] + Nm['rx'][k] * np.cos(a_)) / 2
        cy = (Nm['cy'][k] + Nm['ry'][k] * np.sin(a_ * 1.0)) / 2
        nb = TAU * (4 * t + Nm['ph'][k])
        draw_moths(nrgb, nalp, np.array([cx], np.float32), np.array([cy], np.float32), np.array([Nm['s'][k] / 2], np.float32),
                   np.array([-np.pi / 2 + 0.6 * np.sin(a_)], np.float32), np.array([0.55 + 0.45 * np.cos(nb)], np.float32),
                   np.array([nb], np.float32), np.array([Nm['hue'][k]], np.float32), np.array([1.2], np.float32),
                   np.array([0.22], np.float32), np.ones((1, 3), np.float32), np.array([0.95], np.float32),
                   np.array([3], np.int64), np.array([77 + k], np.int64), frame,
                   glx, gly, glc, gli, np.zeros(1, np.int64), 0, 0.0, 1.0)
    nrgb = ndi.gaussian_filter(nrgb, (3.5, 3.5, 0))
    nalp = ndi.gaussian_filter(nalp, 3.5)
    near = ndi.gaussian_filter(near, (1.5, 1.5, 0))
    near_full = np.repeat(np.repeat(near, 2, 0), 2, 1)
    nalp_full = np.repeat(np.repeat(nalp, 2, 0), 2, 1)[..., None]
    nrgb_full = np.repeat(np.repeat(nrgb, 2, 0), 2, 1)
    img = img * (1 - 0.85 * nalp_full) + nrgb_full + near_full

    if save_layers:
        np.save(os.path.join(HERE, 'work', 'hdr.npy'), img)
    return finish(img, rng)


def finish(img, rng):
    # bloom at half res
    small = img[::2, ::2]
    bright = np.maximum(small - 0.9, 0)
    bloom = (ndi.gaussian_filter(bright, (1.5, 1.5, 0)) * 0.30 + ndi.gaussian_filter(bright, (6, 6, 0)) * 0.22
             + ndi.gaussian_filter(bright, (22, 22, 0)) * 0.14 + ndi.gaussian_filter(small, (40, 40, 0)) * 0.015)
    bloom = np.repeat(np.repeat(bloom, 2, 0), 2, 1)
    out = img + bloom
    # filmic tone map
    exp_ = 1.0
    out = 1 - np.exp(-out * exp_)
    out = np.clip((out - 0.004) / 0.996, 0, None)
    # subtle chromatic aberration (radial, 1px)
    out[..., 0] = ndi.shift(out[..., 0], (0, 0), order=0)
    out = np.clip(out, 0, 1) ** (1 / 2.2)
    out += rng.normal(0, 0.006, out.shape[:2])[..., None]
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


_SCENE = None


def scene():
    global _SCENE
    if _SCENE is None:
        _SCENE = build_scene()
    return _SCENE


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        i = int(sys.argv[2])
        outp = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, 'work', f'still_{i:02d}.png')
        S = scene()
        t0 = time.time()
        im = draw(i, S)
        print('draw', time.time() - t0)
        Image.fromarray(im).save(outp)
    elif mode == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        os.makedirs(os.path.join(HERE, 'work', 'frames'), exist_ok=True)
        S = scene()
        for i in range(a, b):
            t0 = time.time()
            im = draw(i, S)
            Image.fromarray(im).save(os.path.join(HERE, 'work', 'frames', f'f_{i:03d}.png'))
            print(i, round(time.time() - t0, 2), flush=True)
