"""Frame renderer: lightness field (1080x1920, display 0..1) -> photographed pinscreen."""
import numpy as np
from scipy import ndimage as ndi
import pins
from pins import W, H, SS, PS, PIN_R, DX, DY, BETA, LMAX

PX, PY = pins.pin_grid()
NR, NC = PX.shape
_rng = np.random.default_rng(7)
# per-pin manufacturing scatter: glint strength (heavy tailed) and length error
# most pin ends are dull; a few are polished or bent just right and flare
GLINT = (np.exp(_rng.normal(0.0, 1.0, PX.shape)) * 0.06).astype(np.float32)
_sel = _rng.random(PX.shape)
GLINT[_sel < 0.03] *= 6.0
GLINT[_sel < 0.004] *= 4.0
# pins sit in drilled holes: tiny positional scatter
PX = PX + _rng.normal(0, 0.05 * PS, PX.shape).astype(np.float32)
PY = PY + _rng.normal(0, 0.05 * PS, PX.shape).astype(np.float32)
LJIT = _rng.normal(0.0, 1.0, PX.shape).astype(np.float32)

AMB = 0.035
SIG0 = 0.55
TIPK = 0.03
TIPAMB = 0.004
GLINT_GAIN = 2.2


def board_albedo():
    r = np.random.default_rng(3)
    lo = ndi.gaussian_filter(r.normal(0, 1, (H // 8, W // 8)), 6)
    lo = ndi.zoom(lo / lo.std(), 8, order=1)[:H, :W]
    fine = ndi.gaussian_filter(r.normal(0, 1, (H, W)), 0.8)
    fine /= fine.std()
    return (0.93 + 0.012 * lo + 0.006 * fine).astype(np.float32)


ALB = board_albedo()


def lamp_field():
    # single lamp off the upper-left corner, low and fairly close
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    lx, ly = -900.0, -700.0
    d2 = (x - lx) ** 2 + (y - ly) ** 2
    e = (1300.0 ** 2 + 1400.0 ** 2) / (d2 + 1400.0 ** 2)
    return (e / e.mean()).astype(np.float32)


LAMP = lamp_field()


def to_pins(field):
    """Sample a 1x field at pin positions."""
    return ndi.map_coordinates(field, [PY / SS - 0.5, PX / SS - 0.5], order=1,
                               mode='nearest').astype(np.float32)


def pins_to_1x(f):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rr = (yy + 0.5) * SS / pins.ROWH + 7.0
    cc = (xx + 0.5) * SS / PS + 7.0 - 0.25
    return ndi.map_coordinates(f, [rr, cc], order=1, mode='nearest').astype(np.float32)


def shade(L, glint_t=None):
    """L: shadow lengths per pin (SS px). Returns linear radiance at 1x."""
    V = np.ones((H * SS, W * SS), np.float32)
    pins.raster_shadows(PX, PY, L, V, PIN_R, DX, DY, BETA, SIG0)
    # ambient light from the room, occluded where the pins stand out
    Lb = ndi.gaussian_filter(L, 1.5)
    ao = np.exp(-Lb / (1.4 * PS)).astype(np.float32)
    ao1 = pins_to_1x(ao)
    img = V
    img += AMB * np.repeat(np.repeat(ao1, SS, 0), SS, 1)
    lit = pins.tip_light(PX, PY, L, PIN_R, DX, DY, PS)
    ext = np.clip(L / (0.8 * PS), 0, 1)
    # tips standing proud of their upwind neighbours catch the lamp fully
    up = np.maximum(np.roll(L, 1, axis=1), np.roll(np.roll(L, 1, axis=0), 1, axis=1))
    expo = np.clip((L - up) / (0.5 * PS) + 0.25, 0, 1)
    g = GLINT * GLINT_GAIN * (0.25 + 0.75 * ext) * (0.35 + 0.65 * expo)
    if glint_t is not None:
        g = g * glint_t
    pins.raster_tips(PX, PY, L, lit, g.astype(np.float32), img, PIN_R, DX, DY, TIPK, TIPAMB)
    out = img.reshape(H, SS, W, SS).mean(axis=(1, 3))
    return out * ALB


def calibrate(n=24):
    """Mean board radiance for a uniform field of shadow length L."""
    global PX, PY
    Ls = np.linspace(0, LMAX, n)
    vals = []
    hh, ww = 90, 90
    sub_px = PX[:40, :36]
    sub_py = PY[:40, :36]
    for l in Ls:
        L = np.full(sub_px.shape, l, np.float32)
        V = np.ones((hh * SS, ww * SS), np.float32)
        pins.raster_shadows(sub_px, sub_py, L, V, PIN_R, DX, DY, BETA, SIG0)
        ao = np.exp(-l / (1.4 * PS))
        V += AMB * ao
        lit = pins.tip_light(sub_px, sub_py, L, PIN_R, DX, DY, PS)
        g = np.zeros_like(L)
        pins.raster_tips(sub_px, sub_py, L, lit, g, V, PIN_R, DX, DY, TIPK, TIPAMB)
        c = V[60:240, 60:240]
        vals.append(c.mean())
    return Ls, np.array(vals)


_CAL = None


def lightness_to_L(light):
    """Display lightness 0..1 -> shadow length via the calibrated curve."""
    global _CAL
    if _CAL is None:
        Ls, v = calibrate()
        v = np.minimum.accumulate(v)
        _CAL = (Ls, v)
    Ls, v = _CAL
    lin = np.clip(light, 0, 1) ** 2.2
    tgt = v[-1] + (v[0] - v[-1]) * lin
    # v decreasing in L: interpolate on reversed arrays
    return np.interp(tgt, v[::-1], Ls[::-1]).astype(np.float32)


def film(lin, frame=0, grain=0.013):
    """Camera + print: lamp falloff, halation, film curve, warm tint, grain."""
    x = lin * LAMP
    # halation / bloom around glints and the brightest board
    hi = np.maximum(x - 0.9, 0)
    x = x + 0.10 * ndi.gaussian_filter(hi, 2.0) + 0.05 * ndi.gaussian_filter(x, 18) * 0.4
    x = ndi.gaussian_filter(x, 0.45)  # lens
    expo = 1.02
    y = 1.0 - np.exp(-x * expo * 1.25)       # soft shoulder
    y = y / (1.0 - np.exp(-1.25 * 1.1))
    d = np.clip(y, 0, 1.2) ** (1 / 2.2)
    d = d * (0.55 + 0.45 * np.clip(d, 0, 1))     # print toe: deep velvety blacks
    d = 0.008 + d * 0.99
    # vignette
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rx = (xx - W / 2) / (W / 2)
    ry = (yy - H / 2) / (H / 2)
    vig = 1.0 - 0.16 * (rx * rx * 0.8 + ry * ry * 0.6) ** 1.3
    d = d * vig
    # grain: luminance dependent, slightly clumpy
    r = np.random.default_rng(1000 + frame)
    gn = ndi.gaussian_filter(r.normal(0, 1, (H, W)).astype(np.float32), 0.7) * 1.9
    d = d + grain * gn * (0.35 + 0.65 * np.sqrt(np.clip(d, 0, 1)) * (1.15 - d))
    d = np.clip(d, 0, 1)
    # warm tungsten print tone, cooler deep shadows
    rgb = np.stack([d ** 0.95 * 1.0, d ** 1.0 * 0.985, d ** 1.08 * 0.94], -1)
    return (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
