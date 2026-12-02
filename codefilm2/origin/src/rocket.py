"""rocket.py -- a launch, written out across the sky.

From a city on the night side a rocket goes up.  Its flame is the brightest thing on the planet; its trail is this file,
one line after another laid along the path it flies, so the curve it draws against the dark can be read: it starts
with the line that launches it.  The trail bends over and climbs toward the camera, and the flame passes the lens.

 33.6  ignition: a flash on the ground in the middle of a city
 33.7  lift-off; the trail of code rises, curves, and arcs toward us
 35.9  the flame crosses the lens: a great anamorphic flare
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd, lens

T_IN, T_LAUNCH, T_PASS = 8.0, 33.6, 35.95
R = CO.R_PLANET
SHUT = 0.5 / S.FPS
STRANDS = 8
SC = 2.2                                           # trail glyph scale (P units)


def active(t):
    return T_IN <= t


@functools.lru_cache(maxsize=None)
def parts():
    from . import city
    ids = CO.ids_of("rocket.py"); m = Wd.mat()
    first = [i for i, f in enumerate(m.files) if f.endswith("src/rocket.py")][0]
    # the trail starts with the line that launches it
    lines = m.texts[first].split("\n"); li = [k for k, l in enumerate(lines) if l.strip().startswith("def launch(")][0] + 1
    p0 = ids[(m.line[ids] >= li) & (m.passno[ids] == m.passno[ids].min())]
    trail = np.concatenate([p0, np.setdiff1d(ids, p0)])[:4200]
    flame = np.setdiff1d(ids, trail)[:60]
    C = city.parts(); cam = lens.camera(33.4)
    pick = np.argmin(np.linalg.norm(CO.P2G(C["pos"]) - cam.pos, axis=1) + 0 * C["t_on"] + 1e9 * (C["t_on"] > 33.2))
    site = C["pos"][pick]; up = site / np.linalg.norm(site)
    end = lens.camera(T_PASS + 0.05); toP = (end.pos - CO.P2G(np.zeros(3))) / (CO.SIG_S * CO.SIG_P)
    E = toP + (end.basis()[0] * 25 - end.basis()[1] * 15) / 1.0             # it passes just beside the lens
    ctrl = site + up * 1500
    # the path, sampled finely with its arc length
    sg = np.linspace(0, 1, 4000)[:, None]
    B = (1 - sg) ** 2 * site + 2 * (1 - sg) * sg * ctrl + sg ** 2 * E
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(B, axis=0), axis=1))]
    return dict(trail=trail, flame=flame, site=site, B=B, arc=arc, up=up)


def launch(t):
    """how far along its path the flame has flown at time t: slow off the pad, then faster and faster"""
    P = parts(); x = np.clip((t - T_LAUNCH - 0.12) / (T_PASS - T_LAUNCH - 0.12), 0, 1.4)
    x = np.where(x < 1, x ** 2.1, 1 + 2.1 * (x - 1) - 1.6 * (x - 1) ** 2)      # it climbs, then eases past the lens
    return P["arc"][-1] * 0.93 * x


def at(s):
    P = parts(); s = np.clip(s, 0, P["arc"][-1])
    i = np.clip(np.searchsorted(P["arc"], s) - 1, 0, len(P["arc"]) - 2)
    f = (s - P["arc"][i]) / np.maximum(P["arc"][i + 1] - P["arc"][i], 1e-9)
    p = P["B"][i] * (1 - f)[:, None] + P["B"][i + 1] * f[:, None]
    tan = P["B"][i + 1] - P["B"][i]; tan /= np.maximum(np.linalg.norm(tan, axis=1, keepdims=True), 1e-9)
    return p, tan


def local(t):
    P = parts(); h = launch(t); nt = len(P["trail"]); K = STRANDS
    j = np.arange(nt) // K; k = np.arange(nt) % K                            # eight lines of code side by side
    gap = Wd.ADV * SC * (1 + 0.6 * F.ss(h, 0, 2500))                        # the lines stretch as it speeds up
    s = h - 30 - j * gap
    tp, tan = at(s)
    side = np.cross(tan, P["up"]); side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    up2 = np.cross(side, tan)
    age = np.clip(h - s, 0, None)
    spread = Wd.LH * SC * (0.9 + age / 260.0)                               # the plume widens as it ages
    ang = 2 * np.pi * k / K + 0.002 * s
    tp = tp + (side * np.cos(ang)[:, None] + up2 * np.sin(ang)[:, None]) * (spread * (0.4 + 0.6 * (k % 2)))[:, None]
    tp = np.where((s > 0)[:, None], tp, P["site"])
    fp, _ = at(np.full(len(P["flame"]), h))
    rng = np.random.default_rng(int(t * 30) % 7)
    fp = fp + np.random.default_rng(5).normal(size=fp.shape) * 6
    return tp, tan, s, fp


def dress(t, fr):
    P = parts(); tr, fl = P["trail"], P["flame"]
    win = 1.0
    if t < T_LAUNCH - 0.3:
        fr.emit[tr] = 0; fr.emit[fl] = 0; fr.absorb[tr] = 0; fr.absorb[fl] = 0
        return
    tp, tan, s, fp = local(t); tpp, _, _, fpp = local(t - SHUT)
    Wd.put(fr, tr, CO.P2S(tp), "S", 1.0, np.full(len(tr), SC * CO.SIG_P), prev_local=CO.P2S(tpp))
    Wd.put(fr, fl, CO.P2S(fp), "S", 1.0, np.full(len(fl), 2.2 * CO.SIG_P), prev_local=CO.P2S(fpp))
    age = (launch(t) - s) / 700.0
    lit = (s > 0) & (s < launch(t))
    col = np.array([1.0, 0.80, 0.50]) * (7.0 * np.exp(-age * 1.6))[:, None] + np.array([1.0, 0.45, 0.15]) * (2.0 * np.exp(-age * 0.6))[:, None] \
        + np.array([0.5, 0.6, 0.8]) * (0.5 * np.exp(-age * 0.2))[:, None]
    col[~lit] = 0
    col *= 1 - F.sss((t - 35.9) / 0.7)                                   # the trail thins as we pull away
    gap = np.linalg.norm(CO.P2G(tp) - fr.camera.pos, axis=1) / (CO.SIG_S * CO.SIG_P)
    col *= F.ss(gap, 120.0, 520.0)[:, None]                              # and no letter is ever drawn on the lens
    Wd.set_light(fr, tr, col.astype(np.float32), 1.0, absorb=0.0, weight=0.8, front=True)
    ign = float(F.pulse(t, T_LAUNCH, 0.08, 0.35))
    fcol = np.array([1.0, 0.85, 0.6]) * (40.0 + 120.0 * ign) * F.ss(t, T_LAUNCH - 0.25, T_LAUNCH)
    fgap = np.linalg.norm(CO.P2G(fp) - fr.camera.pos, axis=1) / (CO.SIG_S * CO.SIG_P)
    fk = F.ss(fgap, 200.0, 900.0) * (1 - F.sss((t - 35.6) / 0.5))         # the flame burns out before it reaches us
    Wd.set_light(fr, fl, (fcol[None] * fk[:, None]).astype(np.float32), 1.0, absorb=0.0, weight=1.0, front=True)
    Wd.lay_roll(fr, tr, CO.S2G(CO.P2S(tan)) - CO.S2G(CO.P2S(np.zeros(3))), 1.0)
