"""Background planes: stars, sun disc + corona + rays, distant sea, cloud wisps.
All luminance fields are periodic in t with period 8 s."""
import numpy as np

TAU = 2 * np.pi
PERIOD = 8.0
W, H = 1080, 1350
SUN = np.array([560.0, 262.0])
SUN_R = 218.0
HORIZON = 1228.0

_rng = np.random.default_rng(1234)


def _waves(n, kmin, kmax, seed, aniso=(1.0, 1.0), tmax=3):
    r = np.random.default_rng(seed)
    ang = r.uniform(0, TAU, n)
    k = np.exp(r.uniform(np.log(kmin), np.log(kmax), n))
    kx = np.cos(ang) * k * aniso[0]
    ky = np.sin(ang) * k * aniso[1]
    amp = 1.0 / np.sqrt(k / kmin)
    m = r.integers(-tmax, tmax + 1, n)
    phs = r.uniform(0, TAU, n)
    return kx, ky, amp / amp.sum(), m, phs


def wavefield(x, y, t, spec, warp=0.0):
    kx, ky, amp, m, phs = spec
    out = np.zeros(np.broadcast(x, y).shape)
    wt = TAU * t / PERIOD
    for i in range(len(kx)):
        out += amp[i] * np.sin(kx[i] * x + ky[i] * y + m[i] * wt + phs[i])
    return out


GRAN = _waves(26, 0.05, 0.22, 3, tmax=2)
GRAN2 = _waves(18, 0.02, 0.06, 4, tmax=1)
CLOUD = _waves(22, 0.004, 0.05, 9, aniso=(0.35, 1.0), tmax=0)
SEA = _waves(16, 0.03, 0.12, 21, aniso=(0.25, 1.0), tmax=2)

# corona flame spectrum (integer angular orders)
_r = np.random.default_rng(77)
COR_N = _r.integers(3, 40, 24)
COR_M = _r.choice([-2, -1, 1, 2], 24)
COR_P = _r.uniform(0, TAU, 24)
COR_A = 1.0 / np.sqrt(COR_N)
COR_A /= COR_A.sum()


def corona_profile(theta, t, extra=0.0):
    wt = TAU * t / PERIOD
    f = np.zeros_like(theta)
    for n, m, p, a in zip(COR_N, COR_M, COR_P, COR_A):
        f += a * np.sin(n * theta + m * wt + p + extra)
    return f


def stars():
    """static star list: x, y, brightness, size, twinkle phase"""
    r = np.random.default_rng(5)
    n = 900
    xs = r.uniform(0, W, n); ys = r.uniform(0, H, n)
    b = r.uniform(0.15, 1.0, n) ** 2.2
    big = r.random(n) < 0.012
    ph = r.uniform(0, TAU, n)
    m = r.integers(1, 4, n)
    return xs, ys, b, big, ph, m


STARS = stars()


def sun_field(cell, t, flare=0.0):
    """luminance grid for the sun plane at given cell size; also returns hot field (accent)"""
    gh, gw = int(np.ceil(H / cell)), int(np.ceil(W / cell))
    yy, xx = np.mgrid[0:gh, 0:gw]
    X = (xx + 0.5) * cell; Y = (yy + 0.5) * cell
    dx = X - SUN[0]; dy = Y - SUN[1]
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)
    rn = r / SUN_R
    lum = np.zeros_like(r)
    hot = np.zeros_like(r)
    inside = rn < 1.0
    # disc: granulation + concentric engraving bands + limb darkening reversed (bright rim)
    g = wavefield(X, Y, t, GRAN) * 0.6 + wavefield(X, Y, t, GRAN2) * 0.4
    mu = np.sqrt(np.clip(1 - rn ** 2, 0, 1))
    rings = 0.5 + 0.5 * np.sin(rn * 46 - TAU * t / PERIOD * 2 + 0.6 * g)
    disc = 0.03 + 0.07 * mu + 0.09 * g + 0.3 * rings ** 4 * (0.3 + 0.7 * rn)
    disc += 0.75 * np.exp(-((1 - rn) / 0.03) ** 2)        # bright limb ring
    disc += 0.25 * np.exp(-((0.93 - rn) / 0.012) ** 2)    # inner engraved ring
    core = np.exp(-(rn / 0.42) ** 2)
    disc += 0.12 * core
    lum = np.where(inside, disc, 0)
    hot += np.where(inside, np.clip(core * (0.35 + 0.65 * flare) - 0.25, 0, 1) * flare, 0)
    hot += flare * np.exp(-((1 - rn) / 0.05) ** 2)
    # corona flames: tongues whose angle swirls with distance (churning), periodic in t
    dd = (rn - 1.0)
    out = (rn >= 1.0)
    wt = TAU * t / PERIOD
    thw = th + 0.9 * dd * np.sin(3 * th + wt) + 0.5 * dd * np.sin(7 * th - 2 * wt)
    fl = corona_profile(thw, t)
    fl2 = corona_profile(thw * 1.0, t, extra=1.7)
    height = 0.03 + 0.3 * np.clip(fl * 4.0, 0, 1) ** 2 + 0.06 * np.clip(0.5 + 2 * fl2, 0, 1) + 0.12 * flare
    tongue = np.clip(1 - dd / height, 0, 1)
    stri = 0.5 + 0.5 * np.sin(thw * 110 + 5 * fl2 - wt * 3)
    cor = tongue ** 1.6 * (0.25 + 0.75 * stri) * (1.0 + 0.3 * flare) + 0.45 * np.exp(-dd / 0.025)
    lum = np.where(out, cor, lum)
    hot += np.where(out, flare * np.clip(tongue * 1.6 - 0.3, 0, 1), 0)
    # long rays (rotate by one ray spacing per loop)
    NR = 36
    rot = TAU / NR * (t / PERIOD)
    a = np.mod(th - rot, TAU / NR) / (TAU / NR) - 0.5
    rlen = np.where((np.floor((th - rot) / (TAU / NR)) % 2) == 0, 1.55, 1.95)
    ray = np.exp(-(a / 0.06) ** 2) * np.clip((rlen - rn) / (rlen - 1.0), 0, 1) ** 1.6
    ray *= (rn > 1.05)
    lum = np.maximum(lum, ray * 0.36)
    # faint halo
    lum = np.maximum(lum, np.where(out, 0.12 * np.exp(-dd / 0.12), 0) * (0.4 + 0.6 * stri))
    return lum, hot


def sea_field(cell, t, drift):
    """distant sea: rows of horizontal crest dashes, denser toward the viewer, glitter path under the sun"""
    gh, gw = int(np.ceil(H / cell)), int(np.ceil(W / cell))
    yy, xx = np.mgrid[0:gh, 0:gw]
    X = (xx + 0.5) * cell; Y = (yy + 0.5) * cell
    below = Y > HORIZON + 2
    depth = np.clip((Y - HORIZON) / (H - HORIZON), 0, 1)
    row = yy.astype(float)
    rh = np.sin(row * 12.9898) * 43758.5453; rh = rh - np.floor(rh)
    k = 0.035 / (0.25 + depth)
    wt = TAU * t / PERIOD
    crest = np.sin(X * k + rh * TAU + wt * (1 + (row % 3))) * 0.6 + 0.4 * np.sin(X * k * 2.7 - rh * 9 - wt * 2)
    glitter = np.exp(-((X - SUN[0]) / (50 + 170 * depth)) ** 2)
    thr = 0.55 - 0.35 * glitter
    lum = np.clip((crest - thr) / 0.25, 0, 1) * (0.18 + 0.32 * depth + 0.45 * glitter)
    lum *= below
    lum += 0.6 * np.exp(-((Y - HORIZON) / 2.5) ** 2) * (0.3 + 0.7 * glitter)
    isl = (X > 70) & (X < 330)
    u = np.clip((X - 70) / 260, 0, 1)
    prof = 16 * np.sin(u * np.pi) ** 0.7 + 7 * np.sin(X / 23.0) ** 2 * np.sin(u * np.pi)
    island = isl & (Y < HORIZON) & (Y > HORIZON - prof)
    lum = np.where(island, 0.12 + 0.1 * (np.sin(X / 5.0 + Y / 3.0) > 0.3), lum)
    return lum


def cloud_field(cell, t, drift):
    """cloud wisps; drift = vertical displacement in px (positive = clouds move up)"""
    gh, gw = int(np.ceil(H / cell)), int(np.ceil(W / cell))
    yy, xx = np.mgrid[0:gh, 0:gw]
    X = (xx + 0.5) * cell; Y = (yy + 0.5) * cell + drift
    c = wavefield(X, Y, 0.0, CLOUD)
    band = 0.5 + 0.5 * np.sin(Y / 115.0 + 0.8 * np.sin(X / 300.0))
    v = np.clip((c * 1.8 + band * 0.6 - 0.62) / 0.35, 0, 1)
    # fade near the top (sun) and keep to the lower two thirds
    Ys = (yy + 0.5) * cell
    v *= np.clip((Ys - 560) / 260, 0, 1) * np.clip((HORIZON - 10 - Ys) / 60, 0, 1)
    edge = 0.5 + 0.5 * np.sin(X / 9.0 + Y / 6.0)
    return v * (0.22 + 0.12 * edge)
