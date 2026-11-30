"""Procedural dusk fairground (ferris wheel + walkers), rendered DIRECTLY in slit-scan space.

Every pixel (x, y) is evaluated at its own source time tau(x) = t - k * (x - x_anchor).
Because the scene is analytic, the per-column time is exact (no frame buffer, no
temporal staircase): output(x, y) == source(x, y, tau(x)).
"""
import numpy as np
import cv2
from scipy.special import erf

W, H = 1080, 1350
HUB = np.array([540.0, 545.0])      # screen px (y down)
R = 395.0                           # rim radius
OMEGA = 2 * np.pi / 8.0             # wheel: one turn per 8 s (counter-clockwise)
GROUND = 1085.0                     # horizon / plaza line
NS = 16                             # spokes
NB = 112                            # rim bulbs
NG = 16                             # gondolas

def hexc(h):
    h = h.lstrip('#')
    c = np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)

def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

BULB_COLS = np.stack([hexc('#ffd27a'), hexc('#ffb347'), hexc('#ff7a6b'), hexc('#ffe9b8'),
                      hexc('#ff9fc0'), hexc('#ffc768')])

# ---------------------------------------------------------------- static layers
def make_static():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = yy / GROUND
    sky_stops = [(0.0, '#120f33'), (0.28, '#2b1d55'), (0.52, '#6b2d68'), (0.72, '#b8456a'),
                 (0.86, '#f07a5a'), (0.96, '#ffb46e'), (1.0, '#ffd59a')]
    pos = np.array([s[0] for s in sky_stops]); cols = np.stack([hexc(s[1]) for s in sky_stops])
    sky = np.stack([np.interp(np.clip(v, 0, 1), pos, cols[:, c]) for c in range(3)], -1)
    # low sun glow just below the horizon, slightly right
    d = np.hypot((xx - 760) / 1.0, (yy - GROUND - 60) * 1.6)
    sky += (np.exp(-(d / 420) ** 2) * 0.55)[..., None] * hexc('#ffb070')
    sky += (np.exp(-(d / 160) ** 2) * 0.6)[..., None] * hexc('#ffe2b0')
    # faint high cloud streaks
    rng = np.random.default_rng(1)
    cl = np.zeros_like(xx)
    for _ in range(9):
        cy = rng.uniform(150, 820); cx = rng.uniform(-200, 1300)
        wdt = rng.uniform(250, 650); th = rng.uniform(5, 16)
        cl += np.exp(-((xx - cx) / wdt) ** 2 - ((yy - cy - 0.04 * (xx - cx)) / th) ** 2) * rng.uniform(0.3, 0.7)
    sky = sky * (1 - 0.25 * cl[..., None]) + (cl * (0.07 + 0.25 * (yy / GROUND) ** 2))[..., None] * hexc('#ff9a7a')
    # a few early stars high up
    for _ in range(60):
        sx, sy = rng.uniform(0, W), rng.uniform(0, 420)
        b = rng.uniform(0.1, 0.5) * (1 - sy / 450)
        sky += (np.exp(-((xx - sx) ** 2 + (yy - sy) ** 2) / 1.2) * b)[..., None] * hexc('#fff4e0')

    # distant skyline / treeline silhouette
    xs = np.arange(W, dtype=np.float32)
    rng = np.random.default_rng(5)
    hline = np.zeros(W, np.float32)
    x = -20.0
    while x < W + 20:
        wd = rng.uniform(25, 80); ht = rng.uniform(18, 75) * (1.3 if rng.random() < 0.15 else 1)
        hline[(xs >= x) & (xs < x + wd)] = np.maximum(hline[(xs >= x) & (xs < x + wd)], ht)
        x += wd * rng.uniform(0.6, 1.1)
    tree = 22 + 10 * np.sin(xs * 0.031) + 7 * np.sin(xs * 0.093 + 1) + 4 * np.sin(xs * 0.21)
    hline = np.maximum(hline * 0.75, tree)
    hline = cv2.GaussianBlur(hline[None], (0, 0), 0.7)[0]
    sil = sstep(-0.8, 0.8, yy - (GROUND - hline[None, :]))
    sky_col = sky * (1 - sil[..., None]) + sil[..., None] * hexc('#2a1638') * 0.9
    # tiny distant windows in the skyline
    win = np.zeros_like(xx)
    for _ in range(70):
        wx, wy = rng.uniform(0, W), GROUND - rng.uniform(4, 55)
        if GROUND - wy < hline[int(np.clip(wx, 0, W - 1))] - 3:
            win += np.exp(-((xx - wx) ** 2 / 2.0 + (yy - wy) ** 2 / 3.0)) * rng.uniform(0.3, 1)
    emis_static = win[..., None] * hexc('#ffc070') * 0.8

    # A-frame support legs (static), dark steel
    legs = np.zeros_like(xx)
    for (fx, fy) in [(HUB[0] - 250, GROUND + 8), (HUB[0] + 250, GROUND + 8),
                     (HUB[0] - 205, GROUND + 4), (HUB[0] + 205, GROUND + 4)]:
        ax, ay = HUB; bx, by = fx, fy
        px, py = xx - ax, yy - ay; dx, dy = bx - ax, by - ay
        h = np.clip((px * dx + py * dy) / (dx * dx + dy * dy), 0, 1)
        dd = np.hypot(px - dx * h, py - dy * h)
        wdt = 4.5 + 5.5 * h
        legs = np.maximum(legs, 1 - sstep(wdt - 0.8, wdt + 0.8, dd))
    # cross braces between legs
    for hy in (0.45, 0.75):
        y = HUB[1] + (GROUND - HUB[1]) * hy
        half = 250 * hy
        m = (np.abs(yy - y) < 2.5) & (np.abs(xx - HUB[0]) < half)
        legs = np.maximum(legs, m.astype(np.float32) * 0.9)
    # booth / ticket kiosk roofline at ground near the legs, with a strip of bulbs
    kiosk = ((np.abs(xx - HUB[0]) < 120) & (yy > GROUND - 46) & (yy < GROUND + 10)).astype(np.float32)
    kiosk = cv2.GaussianBlur(kiosk, (0, 0), 0.7)
    for i in range(13):
        bx = HUB[0] - 108 + i * 18
        emis_static += (np.exp(-((xx - bx) ** 2 + (yy - (GROUND - 48)) ** 2) / 4.0) * 2.2)[..., None] * BULB_COLS[i % 6]
    emis_static += (np.exp(-((xx - HUB[0]) ** 2 / 9000 + (yy - (GROUND - 22)) ** 2 / 60)) * 0.5)[..., None] * hexc('#ffb860')
    struct = np.maximum(legs, kiosk)
    steel = hexc('#1a0f22')
    base = sky_col * (1 - struct[..., None]) + steel * struct[..., None]
    return base.astype(np.float32), emis_static.astype(np.float32)

# --------------------------------------------------------------- wheel (dynamic)
def wheel_layers(tau, y0, y1, ss=2, expo=0.0):
    """Evaluate the wheel for rows [y0, y1) with per-column time tau (len W).
    Returns (cover (h,W), emissive (h,W,3)) at output resolution (horizontally supersampled)."""
    Ws = W * ss
    xs = (np.arange(Ws, dtype=np.float32) + 0.5) / ss - 0.5
    taus = np.interp(xs, np.arange(W), tau).astype(np.float32)
    ys = np.arange(y0, y1, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    dx = X - HUB[0]; dy = HUB[1] - Y           # y up
    r = np.hypot(dx, dy)
    phi = np.arctan2(dy, dx)
    rot = (OMEGA * taus)[None, :]
    php = phi - rot                            # angle in the wheel's rotating frame
    cover = np.zeros_like(X)
    emis = np.zeros(X.shape + (3,), np.float32)

    # rim: two rings + zig-zag truss between them
    for rr, w in ((R, 3.2), (R - 26, 2.4), (R + 3, 1.2)):
        cover = np.maximum(cover, 1 - sstep(w - 0.7, w + 0.7, np.abs(r - rr)))
    nz = 64
    seg = 2 * np.pi / nz
    a = php / seg
    fr = a - np.floor(a)
    tri = np.abs(fr * 2 - 1)                   # 1..0..1
    rz = (R - 26) + 26 * tri
    inband = sstep(R - 30, R - 26, r) * (1 - sstep(R, R + 4, r))
    cover = np.maximum(cover, (1 - sstep(0.9, 2.3, np.abs(r - rz))) * inband)

    # spokes (pairs, slightly offset) and the hub
    ds = 2 * np.pi / NS
    m = np.round(php / ds)
    dlt = php - m * ds
    dist = np.abs(r * np.sin(dlt))
    spoke = (1 - sstep(1.3, 2.6, dist)) * (r < R - 24) * (np.cos(dlt) > 0)
    cover = np.maximum(cover, spoke)
    hub = 1 - sstep(30, 32, r)
    cover = np.maximum(cover, hub)

    # ---- bulbs, with an analytic exposure streak -------------------------
    # During the exposure [tau - e, tau] a pixel sweeps the rotating-frame angles
    # [php, php + OMEGA*e]; averaging a gaussian bulb over that arc has a closed
    # form (erf), so light trails are exact and smooth, never "dotted".
    dA = OMEGA * expo

    def tang(dang, rr, c):
        """mean over the arc of exp(-(rr*(angle))^2 / c), arc = [dang, dang + dA]."""
        if dA < 1e-5:
            return np.exp(-(rr * dang) ** 2 / c)
        sc = rr / np.sqrt(c)
        return (np.sqrt(np.pi) / (2 * sc * dA)) * (erf(sc * (dang + dA)) - erf(sc * dang))

    def gain(rr, c):
        # long-exposure trails keep ~55% of a static bulb's peak brightness
        return 1.0 + 0.55 * rr * dA / np.sqrt(np.pi * c)

    # rim bulbs: marquee chase
    db = 2 * np.pi / NB
    ring = np.abs(r - R) < 22
    rr_, ph_ = r[ring], php[ring]
    tt_ = np.broadcast_to(taus[None, :], r.shape)[ring]
    acc = np.zeros(rr_.shape + (3,), np.float32)
    marg = 0.07
    j0 = np.floor((ph_ - marg) / db)
    radc = np.exp(-(rr_ - R) ** 2 / 5.0); radh = np.exp(-(rr_ - R) ** 2 / 40.0)
    for n in range(int(np.ceil((dA + 2 * marg) / db)) + 1):
        j = j0 + n
        dang = ph_ - j * db
        jj = np.mod(j, NB).astype(int)
        chase = 0.35 + 0.65 * (0.5 + 0.5 * np.cos(2 * np.pi * (jj / 8.0 - 1.6 * tt_)))
        v = (3.0 * radc * tang(dang, R, 5.0) * gain(R, 5.0)
             + 0.6 * radh * tang(dang, R, 40.0) * gain(R, 40.0)) * chase
        acc += v[:, None] * BULB_COLS[jj % 6]
    emis[ring] += acc

    # bulbs along each spoke: pulses travelling outward
    spr0, sdr = 55.0, 34.0
    nbmax = int((R - 40 - spr0) // sdr)
    disk = (r > spr0 - 10) & (r < R - 30)
    rr_, ph_ = r[disk], php[disk]
    tt_ = np.broadcast_to(taus[None, :], r.shape)[disk]
    nb = np.clip(np.round((rr_ - spr0) / sdr), 0, nbmax)
    rb = spr0 + nb * sdr
    radc = np.exp(-(rr_ - rb) ** 2 / 4.0); radh = np.exp(-(rr_ - rb) ** 2 / 30.0)
    pulse = 0.25 + 0.75 * (0.5 + 0.5 * np.cos(2 * np.pi * (nb / 5.0 - 1.1 * tt_)))
    acc = np.zeros(rr_.shape + (3,), np.float32)
    marg = 4 * np.sqrt(30.0) / np.maximum(rr_, 40)
    m0 = np.floor((ph_ - marg) / ds)
    for n in range(int(np.ceil((dA + 2 * 0.55) / ds)) + 1):
        m = m0 + n
        dang = ph_ - m * ds
        mm = np.mod(m, NS).astype(int)
        alt = np.where(mm % 2 == 0, 0, 3)
        col = BULB_COLS[(alt + nb.astype(int)) % 6]
        v = (2.6 * radc * tang(dang, rb, 4.0) * gain(rb, 4.0)
             + 0.45 * radh * tang(dang, rb, 30.0) * gain(rb, 30.0)) * pulse
        acc += v[:, None] * col
    emis[disk] += acc
    # hub star
    emis += (np.exp(-(r / 14) ** 2) * 2.5)[..., None] * hexc('#fff0c8')

    # gondolas: hang from rim points between spokes, always upright, small swing
    for g in range(NG):
        beta = (g + 0.5) * 2 * np.pi / NG + rot
        pvx = HUB[0] + (R - 13) * np.cos(beta)
        pvy = HUB[1] - (R - 13) * np.sin(beta)
        sw = 0.07 * np.sin(1.9 * taus[None, :] + g * 1.7)
        lx = X - pvx; ly = Y - pvy
        cs, sn = np.cos(sw), np.sin(sw)
        gx = lx * cs - ly * sn; gy = lx * sn + ly * cs
        # hanger bar
        hb = (np.abs(gx) < 1.6) & (gy > 0) & (gy < 22)
        # cabin: rounded box centred 46 px below pivot
        qx = np.abs(gx) - 21; qy = np.abs(gy - 46) - 22
        sd = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - 7
        cab = 1 - sstep(-0.8, 0.8, sd)
        # roof cap
        qy2 = np.abs(gy - 20) - 4; qx2 = np.abs(gx) - 24
        sd2 = np.hypot(np.maximum(qx2, 0), np.maximum(qy2, 0)) + np.minimum(np.maximum(qx2, qy2), 0) - 3
        cab = np.maximum(cab, 1 - sstep(-0.8, 0.8, sd2))
        cover = np.maximum(cover, np.maximum(cab, hb.astype(np.float32)))
        # warm window light
        wq = np.maximum(np.abs(gx) - 15, np.abs(gy - 42) - 11)
        win = 1 - sstep(-1.5, 1.0, wq)
        wc = hexc('#ffb45c') if g % 3 else hexc('#ff8fa8')
        emis += (win * 1.15)[..., None] * wc
        # roof bulb
        d2 = gx * gx + (gy - 14) ** 2
        emis += (np.exp(-d2 / 4.0) * 2.4)[..., None] * BULB_COLS[(g * 2) % 6]

    if ss > 1:
        cover = cover.reshape(len(ys), W, ss).mean(-1)
        emis = emis.reshape(len(ys), W, ss, 3).mean(2)
    return cover, emis

# --------------------------------------------------------------------- walkers
PEOPLE = [  # x0, speed px/s (+ right), height px, feet y, gait phase, coat, balloon colour
    dict(x0=230, v=-105, h=245, fy=1312, ph=0.00, coat=True, balloon=None),
    dict(x0=700, v=-90, h=262, fy=1296, ph=0.40, coat=False, balloon='#ff6f91'),
    dict(x0=800, v=-90, h=178, fy=1300, ph=0.75, coat=False, balloon='#ffd36b'),     # child
    dict(x0=40, v=125, h=255, fy=1328, ph=0.20, coat=True, balloon=None),
    dict(x0=470, v=75, h=215, fy=1236, ph=0.55, coat=False, balloon='#7ad8ff'),
    dict(x0=1010, v=-60, h=190, fy=1196, ph=0.10, coat=True, balloon=None),
    dict(x0=340, v=55, h=172, fy=1176, ph=0.90, coat=False, balloon=None),
    dict(x0=600, v=-70, h=165, fy=1160, ph=0.30, coat=True, balloon='#c59bff'),
    dict(x0=920, v=95, h=240, fy=1262, ph=0.65, coat=False, balloon=None),
]
SPAN = W + 500

def cap(px, py, ax, ay, bx, by, ra, rb):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy + 1e-6
    h = np.clip(((px - ax) * dx + (py - ay) * dy) / l2, 0, 1)
    return np.hypot(px - ax - dx * h, py - ay - dy * h) - (ra + (rb - ra) * h)

def person_sdf(lx, ly, phase, hgt, coat):
    """lx, ly in units of person height, origin at feet centre, y up. phase in [0,1)."""
    s = 2 * np.pi * phase
    hip = (0.0, 0.50 + 0.022 * np.cos(2 * s))
    sh = (0.0, 0.82 + 0.022 * np.cos(2 * s))
    d = cap(lx, ly, hip[0], hip[1], sh[0], sh[1], 0.075, 0.085)       # torso
    d = np.minimum(d, np.hypot(lx - 0.01, ly - 0.925) - 0.062)         # head
    d = np.minimum(d, cap(lx, ly, 0, 0.84, 0.005, 0.88, 0.035, 0.035))  # neck
    for sgn in (1, -1):
        a = 0.42 * np.sin(s) * sgn                                       # thigh swing
        kx, ky = hip[0] + 0.25 * np.sin(a), hip[1] - 0.25 * np.cos(a)
        bend = 0.5 * np.maximum(0, np.sin(s + np.pi / 2 * sgn)) + 0.05
        b = a - bend
        fx, fy = kx + 0.25 * np.sin(b), ky - 0.25 * np.cos(b)
        d = np.minimum(d, cap(lx, ly, hip[0], hip[1], kx, ky, 0.048, 0.036))
        d = np.minimum(d, cap(lx, ly, kx, ky, fx, fy, 0.034, 0.027))
        d = np.minimum(d, cap(lx, ly, fx, fy, fx + 0.06, fy - 0.005, 0.02, 0.018))   # foot
        # arms swing opposite to legs
        aa = -0.35 * np.sin(s) * sgn
        ex, ey = sh[0] + 0.17 * np.sin(aa), sh[1] - 0.02 - 0.17 * np.cos(aa)
        wx, wy = ex + 0.16 * np.sin(aa + 0.25), ey - 0.16 * np.cos(aa + 0.25)
        d = np.minimum(d, cap(lx, ly, sh[0], sh[1] - 0.02, ex, ey, 0.032, 0.027))
        d = np.minimum(d, cap(lx, ly, ex, ey, wx, wy, 0.026, 0.02))
    if coat:  # flared coat hem
        d = np.minimum(d, cap(lx, ly, 0, 0.72, 0, 0.40, 0.085, 0.12))
    return d

def people_layer(tau, rows):
    """Silhouette coverage + rim light for all walkers, rows = (y0, y1)."""
    y0, y1 = rows
    ys = np.arange(y0, y1, dtype=np.float32)
    X, Y = np.meshgrid(np.arange(W, dtype=np.float32), ys)
    cover = np.zeros_like(X)
    rim = np.zeros_like(X)
    emis = np.zeros(X.shape + (3,), np.float32)
    T = tau[None, :]
    for p in PEOPLE:
        h = p['h']
        cx = np.mod(p['x0'] + p['v'] * T + 250, SPAN) - 250
        stride = 0.62 * h                                  # px per gait cycle
        phase = np.mod(p['ph'] + np.abs(p['v']) * T / stride, 1.0)
        dirn = np.sign(p['v'])
        lx = (X - cx) / h * dirn
        ly = (p['fy'] - Y) / h
        sd = person_sdf(lx, ly, phase, h, p['coat']) * h  # px
        c = 1 - sstep(-0.9, 0.9, sd)
        # rim light from the bright wheel behind/above: thin warm edge
        rimv = np.exp(-np.maximum(-sd, 0) / 1.4) * c * np.clip(ly * 1.3 - 0.25, 0.0, 1.0)
        cover = np.maximum(cover, c)
        rim = np.maximum(rim, rimv)
        if p['balloon']:
            # hand-held glowing balloon on a string, bobbing
            bx = cx + dirn * 0.20 * h + 6 * np.sin(2.4 * T + p['ph'] * 6)
            by = p['fy'] - 1.30 * h - 8 * np.sin(1.7 * T + p['ph'] * 4)
            hx = cx + dirn * 0.16 * h; hy = p['fy'] - 0.55 * h
            rb = 0.10 * h
            db = np.hypot((X - bx) / 0.9, Y - by) - rb
            ball = 1 - sstep(-1, 1, db)
            emis += (ball * (0.55 + 0.6 * np.exp(-np.maximum(db + rb * 0.4, 0) / (rb * 0.7))))[..., None] * hexc(p['balloon'])
            emis += (np.exp(-np.maximum(db, 0) / 10) * 0.25)[..., None] * hexc(p['balloon'])
            st = cap(X, Y, hx, hy, bx, by + rb, 0.6, 0.6)
            cover = np.maximum(cover, (1 - sstep(-0.5, 0.8, st)) * 0.7)
    return cover, rim, emis

# --------------------------------------------------------------------- compose
class Renderer:
    def __init__(self):
        self.base, self.emis_static = make_static()
        yy = np.arange(H, dtype=np.float32)[:, None]
        self.ground_mask = sstep(GROUND - 1, GROUND + 1, yy)[..., None]
        self.wy0, self.wy1 = int(HUB[1] - R - 12), int(HUB[1] + R + 80)
        self.py0 = int(min(p['fy'] - 1.45 * p['h'] for p in PEOPLE)) - 30
        rng = np.random.default_rng(9)
        self.dither = (rng.random((H, W, 3)).astype(np.float32) - 0.5) / 255.0

    def frame(self, t, k, expo=0.0, anchor=W * 0.5):
        tau = (t - k * (np.arange(W, dtype=np.float32) - anchor)).astype(np.float32)
        img = self.base.copy()
        emis = self.emis_static.copy()
        cov, em = wheel_layers(tau, self.wy0, self.wy1, expo=expo)
        sl = slice(self.wy0, self.wy1)
        steel = hexc('#1c1026')
        # steel catches a little warm light near bulbs
        img[sl] = img[sl] * (1 - cov[..., None]) + (steel + 0.06 * em) * cov[..., None]
        emis[sl] += em
        # plaza: dark warm floor with a soft, blurred mirror of everything above
        g = int(GROUND)
        src = (img[g - (H - g):g] + emis[g - (H - g):g])[::-1]
        src = cv2.GaussianBlur(src, (0, 0), sigmaX=2.5, sigmaY=9)
        fade = np.exp(-np.arange(H - g, dtype=np.float32) / 140.0)[:, None, None]
        floor = hexc('#1a0e1c') * 0.8 + src * (0.42 * fade)
        img[g:] = floor
        emis[g:] *= 0
        # walkers in front of everything
        pc, prim, pem = people_layer(tau, (self.py0, H))
        sp = slice(self.py0, H)
        body = hexc('#0d0711')
        img[sp] = img[sp] * (1 - pc[..., None]) + body * pc[..., None]
        emis[sp] = emis[sp] * (1 - pc[..., None])
        emis[sp] += pem

        # bloom: multi-scale glow of the emissive layer
        small = cv2.resize(emis, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        b1 = cv2.GaussianBlur(emis, (0, 0), 4)
        b2 = cv2.resize(cv2.GaussianBlur(small, (0, 0), 5), (W, H), interpolation=cv2.INTER_LINEAR)
        b3 = cv2.resize(cv2.GaussianBlur(small, (0, 0), 18), (W, H), interpolation=cv2.INTER_LINEAR)
        lin = img + emis + 0.35 * b1 + 0.35 * b2 + 0.30 * b3
        # thin warm rim on the walkers (after bloom, so it stays a crisp edge)
        lin[sp] += prim[..., None] * hexc('#ffb070') * 0.55
        # filmic tone map (ACES fit), warm grade, vignette
        a = lin * 1.05
        tm = (a * (2.51 * a + 0.03)) / (a * (2.43 * a + 0.59) + 0.14)
        tm = np.clip(tm, 0, 1)
        out = np.where(tm <= 0.0031308, tm * 12.92, 1.055 * np.power(tm, 1 / 2.4) - 0.055)
        out = out * self.vignette() + self.dither
        return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)

    _vig = None
    def vignette(self):
        if self._vig is None:
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            rr = ((xx - W / 2) / W) ** 2 + ((yy - H * 0.45) / H) ** 2
            self._vig = (1 - 0.55 * rr)[..., None].astype(np.float32)
        return self._vig
