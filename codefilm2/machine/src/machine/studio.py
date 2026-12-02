"""studio.py -- the light.  A product studio built from code: every lamp is a page of this program, lit from behind.

Watch photography is a black room with a few big, soft, very bright sources whose reflections ARE the picture: a
softbox over the movement paints the flat bridges, two strips draw lines of fire along every polished bevel, a ring
around the lens gives each jewel and screw head its catchlight.  Here each source is a window of rows of code (the
shader reads the letters through a cone as wide as the surface is rough, so a mirror-polished arm reflects legible
code and a frosted plate sees a soft glow).  One extra strip, the sweep, crosses the studio on the final tick.

Directions are world vectors (z up).  A light row: type, centre direction, two axes, half-sizes, edge softness,
intensity, colour, text row height (radians), text offset and columns, tail, falloff, text scroll, base glow.
"""
import math
import numpy as np
from . import corpus

NL = 25


def _dir(az_deg, el_deg):
    a, e = math.radians(az_deg), math.radians(el_deg)
    return np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


def _frame(c, roll_deg=0.0):
    """two axes across a light facing direction c: a horizontal one and one toward the zenith"""
    z = np.array([0.0, 0.0, 1.0])
    a = np.cross(z, c); a = a / max(np.linalg.norm(a), 1e-9)
    b = np.cross(c, a)
    r = math.radians(roll_deg)
    return a * math.cos(r) + b * math.sin(r), -a * math.sin(r) + b * math.cos(r)


def rect(az, el, hw, hh, I, rgb, row_deg=1.1, off=0, cols=90, tail=0.06, fall=0.35, base=0.42, soft=0.02, roll=0.0,
         scroll=(0.0, 0.0)):
    c = _dir(az, el); a, b = _frame(c, roll)
    L = np.zeros(NL)
    L[0] = 0; L[1:4] = c; L[4:7] = a; L[7:10] = b
    L[10], L[11] = math.radians(hw), math.radians(hh); L[12] = soft
    L[13] = I; L[14], L[15], L[24] = rgb
    L[16] = math.radians(row_deg); L[17] = off; L[18] = cols; L[19] = tail; L[20] = fall
    L[21], L[22] = scroll; L[23] = base
    return L


def ring(radius_deg, width_deg, I, rgb, row_deg=0.9, off=0, cols=400, tail=0.04, base=0.35, axis=(0, 0, 1)):
    c = np.asarray(axis, float); c = c / np.linalg.norm(c)
    a = np.cross([0.0, 1.0, 0.0], c)
    if np.linalg.norm(a) < 1e-6: a = np.array([1.0, 0, 0])
    a = a / np.linalg.norm(a); b = np.cross(c, a)
    L = np.zeros(NL)
    L[0] = 1; L[1:4] = c; L[4:7] = a; L[7:10] = b
    L[10], L[11] = math.radians(radius_deg), math.radians(width_deg); L[12] = 0.01
    L[13] = I; L[14], L[15], L[24] = rgb
    L[16] = math.radians(row_deg); L[17] = off; L[18] = cols; L[19] = tail; L[23] = base
    return L


COOL = (0.92, 0.97, 1.06)
NEUTRAL = (1.0, 1.0, 1.0)
WARM = (1.08, 0.93, 0.76)


def sweep_pos(t, t0, t1):
    """azimuth of the sweep light at time t (it crosses the studio once, on the final tick)"""
    if t <= t0 or t >= t1: return None
    x = (t - t0) / (t1 - t0)
    x = x * x * (3 - 2 * x)
    return -26.0 + 52.0 * x, x                      # degrees either side of the point opposite the camera


def lights(t, flare=None, rot=0.0, cam_el=40.0, cam_az=0.0):
    """the studio at time t, turned by `rot` degrees about the vertical (the rig turns the studio with the camera
    a little, as a gaffer would) and with its softbox hung just above the camera's mirror angle, so every flat polished
    surface shows the softbox's soft lower edge as a gradient.  The key light must be row 0: it casts the shadows."""
    n = corpus.load().ids.shape[0]
    rows = [
        rect(95, cam_el + 13, 34, 11, 6.5, COOL, row_deg=2.6, off=int(0.11 * n), cols=80, base=0.45, fall=0.55, soft=0.06),  # key softbox, high behind
        rect(90, cam_el - 9, 55, 10, 0.55, COOL, row_deg=1.6, off=int(0.19 * n), cols=120, base=0.5, fall=0.9, soft=0.12),   # a low gradient panel
        rect(8, 30, 1.6, 26, 22.0, NEUTRAL, row_deg=0.9, off=int(0.37 * n), cols=4, base=0.5, fall=0.2),            # right strip
        rect(168, 26, 1.5, 22, 16.0, WARM, row_deg=0.9, off=int(0.53 * n), cols=4, base=0.5, fall=0.2),              # left strip, warm
        ring(26, 1.6, 4.5, NEUTRAL, off=int(0.71 * n), cols=600, base=0.4),                                          # ring around the zenith
        rect(268, 14, 36, 1.4, 3.0, WARM, row_deg=0.8, off=int(0.83 * n), cols=200, base=0.5, fall=0.0, soft=0.03),  # low kicker, front
    ]
    R = np.array([[math.cos(math.radians(rot)), -math.sin(math.radians(rot)), 0], [math.sin(math.radians(rot)), math.cos(math.radians(rot)), 0], [0, 0, 1]])
    for L in rows:
        for a in (1, 4, 7): L[a:a + 3] = R @ L[a:a + 3]
    if flare is not None:
        az, x = flare
        I = 38.0 * math.sin(math.pi * x) ** 0.8
        rows.append(rect(cam_az + 180.0 + az, cam_el + 1.0, 1.1, 14, I, (1.05, 0.98, 0.9), row_deg=0.8, off=int(0.27 * n), cols=3, base=0.6,
                         fall=0.5, tail=0.015, soft=0.01, roll=12.0))
    return np.array(rows, np.float64)
