"""moon.py -- the impactor, the ring, and the moon: this file, three times over.

Its glyphs ride the disc with the planet's, then gather into a second, smaller world that comes in from the dark and
strikes the young planet's limb.  The blow throws it out as a glowing ring of code around the planet; the ring cools,
clumps and draws itself together into a moon, which takes up its orbit and keeps it to the end of the film.

  8.0  the disc (like planet.py)
 20.9  the impactor: a molten ball of code, falling in from behind the planet's limb
 22.35 THE IMPACT: a flash at the limb, a fountain of debris
 22.6  the ring: the debris spreads into an inclined ring, orange cooling to grey
 24.2  the moon: the ring gathers into one grey world, lit from the left, cratered by a cellular noise
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd, lens

T_IN, T_GATHER, T_IMPACT, T_RING, T_MOON = 8.0, 20.9, 22.35, 22.6, 24.2
R_IMP, R_MOON, A_MOON = 210.0, 160.0, 2500.0
SHUT = 0.5 / S.FPS
TAU = 2 * np.pi


def active(t):
    return T_IN <= t


@functools.lru_cache(maxsize=None)
def parts():
    ids, d, east, south, s = Wd.sphere_layout("moon.py")
    n = len(ids); g = np.random.default_rng(13); u = g.random((n, 5))
    # where it strikes: the planet's limb as the camera sees it at the moment of impact, a little toward the light
    cam = lens.camera(T_IMPACT); Rb = cam.basis()
    hit = -Rb[0] * 0.80 - Rb[1] * 0.45 - Rb[2] * 0.25; hit /= np.linalg.norm(hit)
    come = Rb[2] * 0.2 - Rb[0] * 1.0 - Rb[1] * 0.1; come /= np.linalg.norm(come)   # it comes from screen-left, behind
    # the ring: an inclined plane through the planet's centre
    nrm = np.array([0.18, -1.0, 0.25]); nrm /= np.linalg.norm(nrm)
    e1 = np.cross(nrm, [0, 0, 1.0]); e1 /= np.linalg.norm(e1); e2 = np.cross(nrm, e1)
    ring_r = 1250 + 1200 * u[:, 0] ** 0.7; ring_a = TAU * u[:, 1]
    # the disc in S, like the planet's
    dr = 1100 + 3600 * u[:, 2] ** 0.8; dth = TAU * u[:, 3]; dy = g.normal(size=n) * 20
    return dict(ids=ids, d=d, east=east, south=south, s=s, u=u, hit=hit, come=come, nrm=nrm, e1=e1, e2=e2,
                ring_r=ring_r, ring_a=ring_a, dr=dr, dth=dth, dy=dy, n=n)


def impact_glow(d, t):
    """the flash on the planet where the impactor strikes (used by planet.py)"""
    if t < T_IMPACT: return np.zeros(len(d))
    P = parts(); ang = np.arccos(np.clip(d @ P["hit"], -1, 1))
    tau = t - T_IMPACT; spread = 0.25 + 1.5 * tau
    flash = 120.0 * np.exp(-tau / 0.25) * F.ss(tau, 0.0, 0.12) * np.exp(-(ang / spread) ** 2)   # white-hot, spreading
    melt = 6.0 * np.exp(-tau / 1.4) * F.ss(tau, 0.0, 0.5) * np.exp(-(ang / 0.75) ** 2)  # the struck hemisphere melts
    return flash + melt


def moon_centre(t):
    """the moon's orbit: inclined like the ring, a slow turn"""
    P = parts(); a = 0.2 + 0.07 * (t - T_MOON)                          # placed to be seen in the planet shots
    return (P["e1"] * np.cos(a) + P["e2"] * np.sin(a)) * A_MOON


def local(t):
    P = parts(); u = P["u"]; d = P["d"]
    # the impactor
    x = np.clip((t - T_GATHER) / (T_IMPACT - T_GATHER), 0, 1)
    c_imp = P["hit"] * (600 + R_IMP) + P["come"] * 5200 * (1 - x) ** 1.3
    imp = c_imp + d * R_IMP * (1 + 0.04 * Wd.cell_noise(d * 900, t, 200, 51))[:, None]
    # the debris: thrown out from the impact point, sheared into the ring
    tau = max(t - T_IMPACT, 0)
    ring_a = P["ring_a"] + 0.25 * (2000 / P["ring_r"]) ** 1.5 * tau
    ring = (P["e1"] * np.cos(ring_a)[:, None] + P["e2"] * np.sin(ring_a)[:, None]) * P["ring_r"][:, None]
    ring += P["nrm"][None] * (25 * (u[:, 2] - 0.5))[:, None]
    imp0 = P["hit"] * (600 + R_IMP) + d * R_IMP                                   # the impactor as it strikes
    burst = imp0 + (P["hit"] + 0.6 * (d - P["hit"] * (d @ P["hit"])[:, None])) * (1500 * (1 - np.exp(-tau / 0.25)) * (0.4 + 0.6 * u[:, 3]))[:, None]
    wr = F.sss((t - T_IMPACT - 0.1 - 0.5 * u[:, 4]) / 0.9)
    debris = burst * (1 - wr)[:, None] + ring * wr[:, None]
    # the moon: the ring gathers
    wm = F.sss((t - T_MOON - 1.1 * u[:, 0]) / 1.2)
    moon = moon_centre(t) + rot_y(d, 0.1 * (t - T_MOON)) * R_MOON
    debris = debris * (1 - wm)[:, None] + moon * wm[:, None]
    return np.where((t < T_IMPACT), imp.T, debris.T).T, wm, wr, x


def rot_y(p, a):
    c, s = np.cos(a), np.sin(a)
    return np.stack([c * p[:, 0] - s * p[:, 2], p[:, 1], s * p[:, 0] + c * p[:, 2]], -1)


def dress(t, fr):
    P = parts(); ids = P["ids"]; u = P["u"]
    win = F.sss((t - T_IN - 0.9 * u[:, 4]) / 1.4)
    om = 0.10 * (2500.0 / P["dr"]) ** 1.5
    def disc(tt):
        a = P["dth"] + om * (tt - T_IN); return np.stack([P["dr"] * np.cos(a), P["dy"], P["dr"] * np.sin(a)], -1)
    wg = F.sss((t - 14.2 - 1.4 * u[:, 2]) / 1.0)                             # leaves the disc for the impactor
    if t < 14.2:
        pos, ppos = disc(t), disc(t - SHUT)
        lp, wm, wr, x = None, 0, 0, 0
    else:
        lp, wm, wr, x = local(t); lpp, _, _, _ = local(t - SHUT)
        pos = disc(t) * (1 - wg)[:, None] + CO.P2S(lp) * wg[:, None]
        ppos = disc(t - SHUT) * (1 - wg)[:, None] + CO.P2S(lpp) * wg[:, None]
    wm = np.broadcast_to(np.asarray(wm, float), (len(ids),)); wr = np.broadcast_to(np.asarray(wr, float), (len(ids),))
    sc_imp = P["s"] * R_IMP * 1.3 * CO.SIG_P; sc_moon = P["s"] * R_MOON * 1.3 * CO.SIG_P; sc_deb = 3.2 * CO.SIG_P
    ws = float(F.sss((t - T_IMPACT) / 0.5))                                 # the impactor's letters break up gradually
    scale = 7.0 * (1 - wg) + wg * (sc_imp * (1 - ws) + (sc_deb * (1 - wm) + sc_moon * wm) * ws)
    on = wm > 0.9
    uu = np.where(on[:, None], rot_y(P["east"], 0.1 * (t - T_MOON)), np.nan)
    vv = np.where(on[:, None], rot_y(P["south"], 0.1 * (t - T_MOON)), np.nan)
    Wd.put(fr, ids, pos, "S", win, scale, uu if t > T_MOON else None, vv if t > T_MOON else None, prev_local=ppos)
    # ---- light
    L = -CO.Q_P / np.linalg.norm(CO.Q_P)
    col = np.zeros((len(ids), 3))
    col[:] = np.array([0.55, 0.28, 0.12]) * 0.10
    if t >= 14.2:
        hot = np.array([1.0, 0.35, 0.06]) * (1.0 + 2.0 * x ** 2)                  # it glows as it falls in
        deb_T = np.exp(-max(t - T_IMPACT, 0) / 0.9)
        deb = F.ramp(np.full(len(ids), deb_T) * (0.6 + 0.4 * u[:, 0]), [0, 0.3, 0.7, 1.0],
                     [np.array([0.35, 0.32, 0.30]) * 0.5, np.array([0.9, 0.2, 0.02]), np.array([1.0, 0.55, 0.12]), np.array([1.0, 0.95, 0.85])])
        deb = deb * (0.8 + 3.0 * deb_T ** 2)
        mc = moon_centre(t); dm = rot_y(P["d"], 0.1 * (t - T_MOON))
        lam = np.clip(dm @ L, 0, 1); crater = Wd.cell_noise(P["d"] * 900, 0, 120, 52)
        moonc = np.array([0.62, 0.60, 0.58]) * ((0.85 + 0.15 * crater) * (0.01 + 2.0 * lam ** 1.1))[:, None]
        mu = Wd.facing(dm, CO.P2G(mc), fr.camera, R_MOON * CO.SIG_S * CO.SIG_P); moonc[mu < -0.02] = 0
        wi = float(F.ss(t, T_IMPACT - 0.05, T_IMPACT + 0.15))           # impactor light -> debris light, over 6 frames
        lit = hot[None] * (1 - wi) + (deb * (1 - wm)[:, None] + moonc * wm[:, None]) * wi
        col = col * (1 - wg)[:, None] + lit * wg[:, None]
    Wd.set_light(fr, ids, col.astype(np.float32), win * F.ss(win, 0.5, 1.0), absorb=np.where(wm > 0.5, 2.5, 0.6).astype(np.float32),
                 weight=0.8, front=True)
