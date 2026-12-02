"""aurora.py -- the northern lights: curtains of rays, every ray a line of this program.

An aurora is light emitted along the Earth's magnetic field.  Its curtains hang from a folded base line about 100 km
up, and every ray in them is parallel to the field, which over Norway dips steeply toward the north.  Parallel lines
seen in perspective meet at one vanishing point, and that is all a corona is: when a curtain drifts overhead, its rays
seem to burst from a single point high in the sky.  So we build it the way nature does.  Each curtain is a base curve;
from every point of it a ray rises along FIELD; each ray is a column of code, set upward from the tape of aurora.py,
scrolling up as the electrons stream down.  Nothing is drawn as a corona: the perspective makes it.

Colour comes from height above the base, as oxygen and nitrogen give it: a pink nitrogen hem below the sharp lower
edge, the 557.7 nm green filling the curtain and fading upward, violet in the tall rays, a breath of red above.
Brightness lives on the base curve as bundles of rays that travel and flicker, and on the rays as pulses running up.

Three curtains:
  ARC     far to the north over the peaks, long and calm
  BAND    nearer, folding, drifting toward the zenith
  CORONA  a spiral of curtain around the magnetic zenith that surges into a corona from 1.8 s
Each one also hands light.py its light: the glyphs grouped into clusters, the clusters light the land and the mist.
"""
import functools
import numpy as np
from ..engine import noise as N, style as S, material
from ..engine.raster import Glyphs

KM = 1000.0
BASE = 100 * KM                                   # height of the lower edge of every curtain
EL, AZ = np.radians(62.0), np.radians(-5.0)        # the magnetic zenith: where the rays converge
FIELD = np.array([np.sin(AZ) * np.cos(EL), np.sin(EL), np.cos(AZ) * np.cos(EL)])   # unit, pointing up the rays
UNDER = BASE / FIELD[1] * np.array([FIELD[0], 0.0, FIELD[2]])                      # the foot of our own field line
STREAM = 9.0 * KM                                 # rays scroll upward at this speed (m/s)
GAIN = 20.0                                       # radiance of a curtain's brightest glyphs


def surge(t):
    """the corona's swell: a slow rise, a surge from 1.8 s, peaking at 4.1 s"""
    return 0.08 + 0.92 * N.sss(t, 1.6, 4.1)


class Curtain:
    def __init__(self, name, rays, length, em, gain, seed, fold, speed):
        self.name, self.rays, self.length, self.em, self.gain, self.seed = name, rays, length, em, gain, seed
        self.fold, self.speed = fold, speed

    def base(self, s, t):
        """(x, z) of the base curve at parameter s in 0..1, and the unit normal of the curve in the ground plane"""
        raise NotImplementedError


class Arc(Curtain):
    def base(self, s, t):
        x = (s - 0.5) * 900 * KM
        z = (235 * KM + 30 * KM * np.sin(s * 5.1 + 0.4) + self.fold * KM * N.vnoise2(s * 9.0 - t * 0.05, np.full_like(s, 0.3), self.seed)
             + 0.5 * self.fold * KM * N.vnoise2(s * 31.0 - t * 0.15, np.full_like(s, 1.3), self.seed + 7))
        return x, z


class Band(Curtain):
    def base(self, s, t):
        x = (s - 0.5) * 640 * KM + 20 * KM * t
        drift = 118 * KM - 11 * KM * t                                          # drifting toward the zenith
        z = (drift + 34 * KM * np.sin(s * 7.0 - 0.25 * t + 1.1) + self.fold * KM * N.vnoise2(s * 13.0 - t * 0.12, np.full_like(s, 1.7), self.seed)
             + 0.45 * self.fold * KM * N.vnoise2(s * 41.0 - t * 0.3, np.full_like(s, 2.3), self.seed + 7))
        return x, z


class South(Curtain):
    """a curtain behind us, low in the southern sky: out of the frame, but it lights every face turned toward us"""
    def base(self, s, t):
        x = (s - 0.5) * 520 * KM - 8 * KM * t
        z = -95 * KM + 25 * KM * np.sin(s * 6.0 + 0.3 * t) + self.fold * KM * N.vnoise2(s * 11.0 - t * 0.1, np.full_like(s, 3.3), self.seed)
        return x, z


class Corona(Curtain):
    def base(self, s, t):
        th = 0.6 + s * 3.3 * np.pi + 0.10 * t                                   # a slow, wide spiral round the zenith
        R = (130 - 100 * s) * KM * (1.0 + 0.25 * (1 - surge(t)))
        R = R + self.fold * KM * N.vnoise2(s * 16.0 - 0.10 * t, np.full_like(s, 2.9), self.seed) * (0.6 + 0.6 * surge(t))
        return UNDER[0] + R * np.sin(th), UNDER[2] + R * np.cos(th)


CURTAINS = [Arc("arc", 820, 105 * KM, 1.15 * KM, 0.85, 501, 30.0, 0.05),
            Band("band", 760, 125 * KM, 0.80 * KM, 1.0, 502, 30.0, 0.12),
            Corona("corona", 1000, 560 * KM, 0.95 * KM, 1.25, 503, 18.0, 0.10),
            South("south", 260, 110 * KM, 2.0 * KM, 1.1, 504, 30.0, 0.1)]


def colour(a, hem, decay=26.0):
    """emission per unit brightness at height a (metres above the curtain's base)"""
    ak = a / KM
    green = np.exp(-np.maximum(ak, 0) / decay) * N.ss(ak, -1.2, 0.8)
    teal = 0.30 * np.exp(-((ak - 30) / 22) ** 2)
    violet = 0.42 * np.exp(-((ak - 80) / 40) ** 2) + 0.20 * np.exp(-np.maximum(ak - 60, 0) / 230.0) * N.ss(ak, 40, 90)
    red = 0.16 * np.exp(-((ak - 135) / 45) ** 2)
    pink = hem * 0.9 * np.exp(-((ak + 1.8) / 1.6) ** 2)
    c = (green[:, None] * S.AURORA_GREEN[None] + teal[:, None] * S.AURORA_TEAL[None] + violet[:, None] * S.AURORA_VIOLET[None]
         + red[:, None] * S.AURORA_RED[None] + pink[:, None] * S.AURORA_PINK[None])
    return c


@functools.lru_cache(maxsize=4)
def _layout(ci, atl_key):
    """the fixed part of a curtain: which slots of which rays hold which characters"""
    from ..engine import atlas
    atl = atlas.get(material.corpus().charset)
    c = CURTAINS[ci]
    ch, cl = material.tape("world/aurora.py", atl)
    adv = 0.6 * c.em
    nslot = int(c.length / adv)
    r = np.repeat(np.arange(c.rays), nslot); k = np.tile(np.arange(nslot), c.rays)
    off = (np.arange(c.rays) * 211 + ci * 100003) % len(ch)
    cid = ch[(off[r] + k) % len(ch)]
    keep = cid >= 0
    return r[keep], k[keep], cid[keep], nslot


def glyphs(t, atl):
    """every auroral glyph at time t, and the light clusters it makes"""
    out, lights = [], []
    for ci, c in enumerate(CURTAINS):
        r, k, cid, nslot = _layout(ci, id(atl))
        nr = c.rays
        s_r = (np.arange(nr) + 0.5) / nr
        bx, bz = c.base(s_r, t)
        # brightness on the base line: bundles of rays that travel along the curtain, and their flicker
        bund = np.clip(0.5 + 0.9 * N.vnoise2(s_r * 22.0 - t * 0.55 * (1 + ci * 0.3), np.full(nr, 0.5 + ci), 600 + ci), 0, 1.4)
        flick = 0.75 + 0.25 * N.vnoise2(s_r * 140.0, np.full(nr, t * 2.2), 610 + ci)
        # ray structure at three scales: bundles of tens of rays, groups of a few, single rays
        mid = np.clip(0.6 + 0.8 * N.vnoise2(s_r * nr * 0.08, np.full(nr, 0.35 * t + ci), 630 + ci), 0.15, 1.5)
        one = (0.3 + 0.7 * np.clip(0.5 + 1.2 * N.vnoise2(s_r * nr * 0.45, np.full(nr, 0.6 * t + ci), 640 + ci), 0, 1)) ** 1.5
        fine = mid ** 1.5 * one
        env = N.ss(s_r, 0.0, 0.08) * N.ss(1 - s_r, 0.0, 0.08)
        if c.name == "corona":
            g = surge(t); env = env * g * (0.35 + 0.65 * N.ss(s_r, 0.0, 0.25 + 0.6 * (1 - g)) ** 0.5)
            hem = 0.25 + 0.9 * g
        elif c.name == "band":
            env = env * (0.9 - 0.25 * N.ss(t, 3.0, 5.0)); hem = 0.35
        elif c.name == "south":
            hem = 0.3
        else:
            hem = 0.15
        ray_b = GAIN * c.gain * bund ** 1.6 * flick * fine * env
        ray_len = c.length * (0.55 + 0.45 * N.vnoise2(s_r * 31.0, np.full(nr, 4.2 + ci), 620 + ci) + 0.25 * (c.name == "corona") * surge(t))
        # each ray's slots scroll up its length; text wraps from the top back to the hem
        adv = 0.6 * c.em; L = nslot * adv
        a = np.mod(k * adv + STREAM * t * (1.0 + 0.3 * np.sin(r * 1.7)), L) - 4 * KM
        rl = ray_len[r]
        fade = N.ss(a, -4 * KM, -2.5 * KM) * (1 - N.ss(a, rl * 0.75, rl))
        pulse = 0.72 + 0.28 * np.sin(2 * np.pi * (a / (38 * KM) - 0.8 * t) + r * 0.37)
        b = ray_b[r] * fade * pulse
        keep = b > 0.004 * GAIN
        r_, a_, b_, cid_ = r[keep], a[keep], b[keep], cid[keep]
        P = np.stack([bx[r_], np.full(len(r_), BASE), bz[r_]], -1) + a_[:, None] * FIELD[None]
        col = colour(a_, hem, 26.0 + 30.0 * (c.name == "corona") * surge(t)) * b_[:, None]
        n = len(P)
        g = Glyphs(P, np.full(n, c.em), col, np.ones(n, np.float32), 0.20 + 0.55 * np.clip(b_, 0, 1), cid_, mode=1,
                   u=np.broadcast_to(FIELD, (n, 3)), vel=np.broadcast_to(FIELD * STREAM, (n, 3)))
        out.append(g)
        # light: group rays into clusters along the curtain and three heights
        area = 0.3 * c.em * c.em
        grp = (r_ * 24 // nr) * 3 + np.clip((a_ / (30 * KM)).astype(int), 0, 2)   # 24 along the curtain x 3 heights
        w = np.bincount(grp, minlength=72)
        Pm = np.stack([np.bincount(grp, P[:, d] * b_, minlength=72) / np.maximum(np.bincount(grp, b_, minlength=72), 1e-9) for d in range(3)], -1)
        Phi = np.stack([np.bincount(grp, col[:, d], minlength=72) for d in range(3)], -1) * area
        ok = w > 0
        lights.append((Pm[ok], Phi[ok]))
    P = np.concatenate([l[0] for l in lights]); Phi = np.concatenate([l[1] for l in lights])
    return out, (P, Phi.astype(np.float64))
