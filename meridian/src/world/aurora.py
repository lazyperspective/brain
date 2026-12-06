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

The curtains:
  ARC      far to the north over the peaks, long and calm
  BAND     nearer, folding, drifting toward the zenith
  CORONA   two spirals of curtain round the magnetic zenith, folded at three scales and rippling, that surge into a
           corona from 1.8 s; their rays climb into the vanishing point and crowd there into a glow
  SOUTH    behind us: never in frame, but it lights every face turned toward the lens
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
    """a spiral of curtain round the magnetic zenith, folded and rippling, whose rays climb thousands of kilometres:
    seen from beneath, they all stream into one point"""
    def __init__(self, *a, r0=130.0, r1=30.0, turns=3.3, phase=0.6, **kw):
        super().__init__(*a, **kw); self.r0, self.r1, self.turns, self.phase = r0, r1, turns, phase

    def base(self, s, t):
        g = surge(t)
        th = self.phase + s * self.turns * np.pi + 0.10 * t
        R = (self.r0 - (self.r0 - self.r1) * s) * KM * (1.0 + 0.25 * (1 - g))
        # folds of three sizes, rolling along the curtain: the big ones swell as the corona surges
        z1 = np.full_like(s, 2.9)
        R = R + KM * self.fold * (0.6 + 0.7 * g) * (N.vnoise2(s * 11.0 - 0.25 * t, z1, self.seed)
                                                    + 0.55 * N.vnoise2(s * 37.0 - 0.9 * t, z1 + 1, self.seed + 3)
                                                    + 0.25 * N.vnoise2(s * 120.0 - 2.4 * t, z1 + 2, self.seed + 5))
        return UNDER[0] + R * np.sin(th), UNDER[2] + R * np.cos(th)


CURTAINS = [Arc("arc", 820, 105 * KM, 1.15 * KM, 0.85, 501, 30.0, 0.05),
            Band("band", 760, 125 * KM, 0.80 * KM, 1.0, 502, 30.0, 0.12),
            Corona("corona", 1000, 640 * KM, 0.95 * KM, 1.25, 503, 30.0, 0.10),
            Corona("corona2", 560, 640 * KM, 0.85 * KM, 0.9, 505, 22.0, 0.10, r0=95.0, r1=12.0, turns=2.3, phase=2.9),
            South("south", 260, 110 * KM, 2.0 * KM, 1.1, 504, 30.0, 0.1)]
WARP = 190 * KM                                    # coronal rays: slot spacing grows with height (see glyphs)


def colour(a, hem, decay=26.0, zen=0.0):
    """emission per unit brightness at height a (metres above the curtain's base); zen lights the far tops of the
    coronal rays, where thousands of them crowd into the vanishing point and glow"""
    ak = a / KM
    green = np.exp(-np.maximum(ak, 0) / decay) * N.ss(ak, -1.2, 0.8)
    teal = 0.30 * np.exp(-((ak - 30) / 22) ** 2)
    violet = 0.42 * np.exp(-((ak - 80) / 40) ** 2) + 0.20 * np.exp(-np.maximum(ak - 60, 0) / 230.0) * N.ss(ak, 40, 90)
    red = 0.16 * np.exp(-((ak - 135) / 45) ** 2)
    pink = hem * 0.9 * np.exp(-((ak + 1.8) / 1.6) ** 2)
    c = (green[:, None] * S.AURORA_GREEN[None] + teal[:, None] * S.AURORA_TEAL[None] + violet[:, None] * S.AURORA_VIOLET[None]
         + red[:, None] * S.AURORA_RED[None] + pink[:, None] * S.AURORA_PINK[None])
    if zen > 0:
        z = zen * N.ss(ak, 150, 2500)
        c = c + z[:, None] * (0.45 * S.AURORA_VIOLET + 0.35 * S.AURORA_GREEN + 0.2 * S.STAR)[None]
    return c


@functools.lru_cache(maxsize=None)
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
        nr = c.rays; cor = c.name.startswith("corona")
        s_r = (np.arange(nr) + 0.5) / nr
        bx, bz = c.base(s_r, t)
        # the base line is not level: the curtain's foot rises and falls by kilometres (depth in the folds)
        by = BASE + 9 * KM * N.vnoise2(s_r * 7.0 + 0.15 * t, np.full(nr, 5.5 + ci), 650 + ci)
        # brightness on the base line: bundles that drift, waves that race along the curtain, and flicker
        bund = np.clip(0.5 + 0.9 * N.vnoise2(s_r * 22.0 - t * 0.9 * (1 + ci * 0.3), np.full(nr, 0.5 + ci), 600 + ci), 0, 1.4)
        race = 0.55 + 0.45 * np.clip(0.5 + 0.8 * np.sin(2 * np.pi * (s_r * (9.0 + 4 * ci) - (0.9 + 0.25 * ci) * t)
                                                         + 2.0 * N.vnoise2(s_r * 5.0, np.full(nr, ci + 0.3), 660 + ci)), 0, 1)
        flick = 0.5 + 0.5 * np.clip(0.5 + N.vnoise2(s_r * 160.0, np.full(nr, t * 5.5), 610 + ci), 0, 1)
        # ray structure at three scales: bundles of tens of rays, groups of a few, single rays
        mid = np.clip(0.6 + 0.8 * N.vnoise2(s_r * nr * 0.08 - 0.8 * t, np.full(nr, 0.35 * t + ci), 630 + ci), 0.15, 1.5)
        one = (0.3 + 0.7 * np.clip(0.5 + 1.2 * N.vnoise2(s_r * nr * 0.45, np.full(nr, 0.6 * t + ci), 640 + ci), 0, 1)) ** 1.5
        fine = mid ** 1.5 * one
        env = N.ss(s_r, 0.0, 0.08) * N.ss(1 - s_r, 0.0, 0.08)
        if cor:
            g = surge(t); env = env * g * (0.35 + 0.65 * N.ss(s_r, 0.0, 0.25 + 0.6 * (1 - g)) ** 0.5)
            hem = 0.25 + 0.9 * g
        elif c.name == "band":
            env = env * (0.9 - 0.25 * N.ss(t, 3.0, 5.0)); hem = 0.35
        elif c.name == "south":
            hem = 0.3
        else:
            hem = 0.15
        ray_b = GAIN * c.gain * bund ** 1.6 * race * flick * fine * env
        # ragged tops: every ray its own length
        rag = 0.55 + 0.45 * N.vnoise2(s_r * 31.0, np.full(nr, 4.2 + ci), 620 + ci) + 0.18 * N.vnoise2(s_r * nr * 0.37, np.full(nr, 0.2 * t + ci), 625 + ci)
        ray_len = c.length * np.clip(np.where(cor, 0.97 + 0.0 * rag, rag), 0.2, 1.3)   # coronal rays reach the point
        # each ray's slots scroll up its length; text wraps from the top back to the hem.  On coronal rays the slots
        # are spaced in a warped height u, a = WARP (e^(u/WARP) - 1), and the letters grow with it, so a ray can climb
        # two thousand kilometres into the vanishing point with the same few hundred characters
        adv = 0.6 * c.em; L = nslot * adv
        u = np.mod(k * adv + STREAM * t * (1.0 + 0.3 * np.sin(r * 1.7)), L) - 4 * KM
        stretch = np.exp(np.maximum(u, 0) / WARP) if cor else np.ones(len(u))
        a = WARP * (stretch - 1) + np.minimum(u, 0) if cor else u
        rl = ray_len[r]
        fade = N.ss(u, -4 * KM, -2.5 * KM) * (1 - N.ss(u, rl * (0.93 if cor else 0.7), rl))
        pulse = 0.65 + 0.35 * np.sin(2 * np.pi * (u / (38 * KM) - 1.1 * t) + r * 0.37)
        b = ray_b[r] * fade * pulse
        keep = b > 0.004 * GAIN
        r_, a_, b_, cid_, st_ = r[keep], a[keep], b[keep], cid[keep], stretch[keep]
        P = np.stack([bx[r_], by[r_], bz[r_]], -1) + a_[:, None] * FIELD[None]
        col = colour(a_, hem, 26.0 + 30.0 * cor * surge(t), 0.32 * cor * surge(t)) * b_[:, None]
        n = len(P); em = c.em * st_
        g = Glyphs(P, em, col, np.ones(n, np.float32), 0.20 + 0.55 * np.clip(b_, 0, 1), cid_, mode=1,
                   u=np.broadcast_to(FIELD, (n, 3)), vel=FIELD[None] * (STREAM * st_)[:, None])
        out.append(g)
        # light: group rays into clusters along the curtain and three heights
        area = 0.3 * em * em
        grp = (r_ * 24 // nr) * 3 + np.clip((a_ / (30 * KM)).astype(int), 0, 2)   # 24 along the curtain x 3 heights
        w = np.bincount(grp, minlength=72)
        Pm = np.stack([np.bincount(grp, P[:, d] * b_, minlength=72) / np.maximum(np.bincount(grp, b_, minlength=72), 1e-9) for d in range(3)], -1)
        Phi = np.stack([np.bincount(grp, col[:, d] * area, minlength=72) for d in range(3)], -1)
        ok = w > 0
        lights.append((Pm[ok], Phi[ok]))
    P = np.concatenate([l[0] for l in lights]); Phi = np.concatenate([l[1] for l in lights])
    return out, (P, Phi.astype(np.float64))
