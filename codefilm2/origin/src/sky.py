"""sky.py -- weather and air, made of the code that turns them.

Two layers of this file's glyphs wrap the world.  The lower is cloud: it is drawn where a noise, twisted around a
few storm centres, rises above a threshold, so the cloud bands swirl into cyclones as the film runs.  On the night side
the storms light up from inside: lightning is a cell of cloud glyphs flashing blue-white for two frames.  The upper
layer is the air: its glyphs glow only near the limb, where a line of sight grazes the atmosphere, blue by day and
gold and red at the terminator, which is where the sun rises.

 24.6  vapour thins into cloud
 27.0  the blue marble: swirling bands, two cyclones, the limb glowing blue
 29.0  sunrise: the camera slides round to the night side and the sun comes up over the limb
 31.0  storms in the dark, lightning
"""
import functools
import numpy as np
from .engine import style as S, fields as F
from . import cosmos as CO, world as Wd

T_IN, T_CLOUD = 8.0, 24.6
R = CO.R_PLANET
SHUT = 0.5 / S.FPS
LIGHT = -CO.Q_P / np.linalg.norm(CO.Q_P)
CLOUD_FRACTION = 0.75
FLASHES = [(31.25, 0), (31.50, 0), (31.95, 1), (32.30, 2), (32.42, 2), (32.85, 3), (33.30, 1), (33.75, 0), (34.35, 2), (34.70, 3), (35.30, 1)]
STORMS_OFF = np.array([[-0.35, -0.15, 0.10], [0.20, 0.30, -0.25], [-0.10, 0.35, 0.30], [0.30, -0.25, -0.05]])   # storms around the night continent
CYCLONES = np.array([[-0.6, -0.45, -0.65], [0.1, 0.55, -0.83], [0.7, -0.35, 0.6], [-0.3, 0.2, -0.93]])


def active(t):
    return T_IN <= t


@functools.lru_cache(maxsize=None)
def parts():
    ids = Wd.CO.ids_of("sky.py"); nc = int(len(ids) * CLOUD_FRACTION)
    ci, cd, ce, cs, csc = Wd.sphere_layout("sky.py", 0, nc)
    ai, ad, ae, as_, asc = Wd.sphere_layout("sky.py", nc)
    g = np.random.default_rng(19); u = g.random((len(ids), 3))
    from . import city
    c0 = city.night_continent(); st = c0[None] + STORMS_OFF; st = st / np.linalg.norm(st, axis=1, keepdims=True); cy = CYCLONES / np.linalg.norm(CYCLONES, axis=1, keepdims=True)
    # the solar wind: 48 streams in a cone toward the planet; each stream is a run of consecutive code, so it reads
    q = CO.Q_P / np.linalg.norm(CO.Q_P); NS = 48; axes = q[None] + g.normal(size=(NS, 3)) * 0.16
    axes /= np.linalg.norm(axes, axis=1, keepdims=True)
    sk = np.arange(len(ids)) * NS // len(ids); rank = np.arange(len(ids)) - np.searchsorted(sk, sk)
    wd = axes[sk] + g.normal(size=(len(ids), 3)) * 0.004; wd /= np.linalg.norm(wd, axis=1, keepdims=True)
    wphase = g.random(NS)[sk] * 4200 + rank * Wd.ADV * 3.0
    inwind = (u[:, 0] < 0.42).astype(float)
    # the aurora: the first 40% of the air glyphs hang as curtains around the north magnetic pole
    na = int(0.4 * len(ad)); ap = 2 * np.pi * g.random(na); colat = 0.36 + 0.05 * np.sin(3 * ap) + 0.03 * g.normal(size=na)
    aur = np.stack([np.sin(colat) * np.cos(ap), -np.cos(colat), np.sin(colat) * np.sin(ap)], -1)
    ad = ad.copy(); ad[:na] = aur; ah = g.random(len(ad))
    return dict(wphase=wphase, na=na, aphi=ap, ah=ah, inwind=inwind, wd=wd, ids=ids, nc=nc, cd=cd, ce=ce, cs=cs, csc=csc, ad=ad, asc=asc, u=u, st=st, cy=cy)


def swirl(d, t):
    """twist directions around the cyclone centres: the longer the film runs, the tighter the spiral"""
    P = parts(); out = d.copy()
    for k, c in enumerate(P["cy"]):
        ang = np.arccos(np.clip(out @ c, -1, 1))
        a = (1.6 + 0.6 * (t - 27.0)) * (1 if k % 2 else -1) * np.exp(-(ang / 0.45) ** 2) + (4.5 * np.exp(-(ang / 0.25) ** 2) if k == 0 else 0)
        co, si = np.cos(a)[:, None], np.sin(a)[:, None]
        out = out * co + np.cross(c[None], out) * si + c[None] * (out @ c)[:, None] * (1 - co)
    return out


def cloud(d, t):
    q = swirl(d, t) * 1000.0
    band = 0.25 * np.cos(d[:, 1] * 7.0 + 0.6)                               # latitude bands
    v = F.noise(q, t, 330.0, 0.15, 71, 7) + 0.5 * F.noise(q, t, 120.0, 0.25, 72, 6) + 0.25 * F.noise(q, t, 40.0, 0.5, 74, 5) + band
    P = parts(); c0 = P["cy"][0]; ang = np.arccos(np.clip(d @ c0, -1, 1))
    v = v + 0.9 * np.exp(-(ang / 0.22) ** 2) * (0.5 + 0.5 * np.cos(np.arctan2(*(swirl(d, t) - c0[None])[:, :2].T) * 2 + 9 * ang))
    v = v * (1 - np.exp(-(ang / 0.035) ** 2))                               # the hurricane's eye
    return F.ss(v, -0.02, 0.48) ** 1.3


def dress(t, fr):
    P = parts(); ids = P["ids"]; nc = P["nc"]; u = P["u"]
    win = F.sss((t - T_IN - 0.9 * u[:, 0]) / 1.4)
    wform = F.ss(t, T_CLOUD, T_CLOUD + 1.4)
    rot = 0.03 * (t - 27.0)                                                  # the atmosphere drifts against the ground
    cd = rot_y(P["cd"], rot); ad = P["ad"]
    hc = R + 16 + 6 * u[:nc, 1]; ha = R + 30 + 10 * u[nc:, 1]; ha[:P["na"]] = R + 30 + 75 * P["ah"][:P["na"]]
    # before the clouds form, the glyphs wait far out in the belt with ocean.py's (dim)
    far = lambda n_, k: np.stack([9000 * np.cos(k), 300 * np.sin(3 * k), 9000 * np.sin(k)], -1)
    kk = 2 * np.pi * u[:, 2]
    beltS = far(len(ids), kk + 0.02 * t)
    locP = np.concatenate([cd * hc[:, None], ad * ha[:, None]])
    wv = F.sss((t - 23.0 - 1.2 * u[:, 1]) / 1.0)
    pos = beltS * (1 - wv)[:, None] + CO.P2S(locP) * wv[:, None]
    locPp = np.concatenate([rot_y(P["cd"], 0.03 * (t - SHUT - 27.0)) * hc[:, None], ad * ha[:, None]])
    ppos = far(len(ids), kk + 0.02 * (t - SHUT)) * (1 - wv)[:, None] + CO.P2S(locPp) * wv[:, None]
    # the solar wind (16.3-19.8): before they are air, these glyphs blow out from the sun in a cone toward the young
    # planet, streaming past the camera as it flies out along them
    ww = float(F.ss(t, 16.1, 16.6) * (1 - F.ss(t, 19.6, 20.1)))               # where the wind glyphs are
    wl = float(F.ss(t, 16.1, 16.6) * (1 - F.sss((t - 18.2) / 1.2)))          # how bright: they fade before they go
    if ww > 0:
        wp, wpp = wind(t), wind(t - SHUT); wk = (ww * P["inwind"])[:, None]
        pos = pos * (1 - wk) + wp * wk; ppos = ppos * (1 - wk) + wpp * wk
    scale = (9.0 - 7.0 * ww * P["inwind"]) * (1 - wv) + wv * np.concatenate([np.full(nc, P["csc"] * R * 1.7), np.full(len(ids) - nc, P["asc"] * R * 0.55)]) * CO.SIG_P
    ce = rot_y(P["ce"], rot); cs = rot_y(P["cs"], rot)
    uu = np.full((len(ids), 3), np.nan); vv = np.full((len(ids), 3), np.nan)
    if t > T_CLOUD: uu[:nc] = ce; vv[:nc] = cs
    Wd.put(fr, ids, pos, "S", win, scale, uu if t > T_CLOUD else None, vv if t > T_CLOUD else None, prev_local=ppos)
    # ---- light
    cam = fr.camera; centre = CO.P2G(np.zeros(3))
    c = cloud(cd, t) * wform
    mu_c = Wd.facing(cd, centre, cam, (R + 18) * CO.SIG_S * CO.SIG_P); lam = cd @ LIGHT
    sunlit = F.ss(lam, -0.10, 0.35)
    dusk = np.exp(-((lam - 0.02) / 0.10) ** 2)
    ccol = (np.array([0.92, 0.94, 1.0]) * (0.004 + 3.6 * sunlit)[:, None] + np.array([0.35, 0.45, 0.8]) * (0.12 * (1 - sunlit))[:, None] + np.array([1.0, 0.45, 0.15]) * (0.9 * dusk)[:, None]) * c[:, None]
    # lightning
    for tf, k in FLASHES:
        p = float(F.pulse(t, tf, 0.04, 0.12)) + 0.5 * float(F.pulse(t, tf + 0.12, 0.04, 0.10))   # flickers, not cuts
        if p < 1e-3: continue
        ang = np.arccos(np.clip(cd @ P["st"][k], -1, 1))
        ccol += np.array([0.65, 0.75, 1.0]) * (12.0 * p * np.exp(-(ang / 0.11) ** 2) * (0.15 + c))[:, None]
    ccol[mu_c < -0.02] = 0
    # the air: a glow only where the line of sight grazes it
    mu_a = Wd.facing(ad, centre, cam, (R + 35) * CO.SIG_S * CO.SIG_P); la = ad @ LIGHT
    limb = np.exp(-(np.abs(mu_a) / 0.16) ** 2)
    day = F.ss(la, -0.30, 0.25)
    acol = F.ramp(la, [-0.35, -0.05, 0.1, 0.4], [np.array([0.0, 0.0, 0.0]), np.array([1.0, 0.25, 0.05]),
                  np.array([1.0, 0.70, 0.35]), np.array([0.25, 0.50, 1.0])])
    vd = CO.P2G(ad * ha[:, None]) - np.asarray(cam.pos); vd /= np.linalg.norm(vd, axis=1, keepdims=True)
    fwd = np.clip(vd @ LIGHT, 0, 1) ** 14                                   # air looked through toward the sun blazes
    acol = acol * (limb * (0.5 + 4.0 * day + 30.0 * fwd * F.ss(la, -0.3, 0.05)) * wform)[:, None]
    acol += np.array([0.25, 0.45, 1.0]) * (0.8 * limb * (1 - day) * wform)[:, None]          # starlit blue rim, night side
    na = P["na"]                                                            # the aurora: green curtains, red tops
    curtain = F.ss(np.sin(P["aphi"] * 9 + 2.0 * np.sin(P["aphi"] * 3 + 0.9 * t) + 1.7 * t), -0.3, 1.0)
    curtain *= 0.6 + 0.4 * np.sin(23 * P["aphi"] - 3.1 * t)
    acol[:na] = F.ramp(P["ah"][:na], [0, 0.6, 1.0], [np.array([0.15, 1.0, 0.45]), np.array([0.2, 0.9, 0.5]), np.array([0.9, 0.2, 0.6])]) \
        * (0.9 * curtain * (1 - day[:na]) * F.ss(t, 30.6, 31.8) * (1 - P["ah"][:na]) ** 0.5)[:, None]
    col = np.concatenate([ccol, acol])
    dim = np.array([0.6, 0.7, 0.9]) * 0.05
    col = col * wv[:, None] + dim * (1 - wv)[:, None] * 0.5
    if ww > 0:
        r = np.linalg.norm(wind(t), axis=1); edge = F.ss(r, 480, 900) * (1 - F.ss(r, 3900, 4600))
        gust = 0.5 + 0.5 * F.ss(F.noise(P["wd"] * 1000, t, 200, 0.6, 73, 4), -0.2, 0.6)
        wcol = np.array([1.0, 0.70, 0.38]) * (0.55 * edge * gust)[:, None]
        wk = (ww * P["inwind"])[:, None]; col = col * (1 - wk) + wcol * wk * (wl / max(ww, 1e-6))
    absorb = np.concatenate([0.25 * c, np.zeros(len(ids) - nc)]).astype(np.float32)
    front = np.concatenate([np.ones(nc, bool), np.zeros(len(ids) - nc, bool)])
    Wd.set_light(fr, ids, col.astype(np.float32), win * F.ss(win, 0.5, 1.0), absorb=absorb, weight=0.7, front=front)
    if ww > 0:                                                              # wind lines lie along their rays
        wi = ids[P["inwind"] > 0]; Wd.lay_roll(fr, wi, P["wd"][P["inwind"] > 0] * CO.SIG_S, ww)
    if t > 30.5:                                                            # aurora glyphs stand up as rays
        aid = ids[nc:nc + P["na"]]; fr.scale[aid] *= 0.7
        Wd.lay_roll(fr, aid, ad[:P["na"]] * 1e-3, 1.0)


def wind(t):
    """the solar wind: each glyph flies straight out from the sun along its own ray, round and round a 4200 px loop
    (it is invisible where the loop closes)"""
    P = parts(); r = 450 + (P["wphase"] + 2300 * (t - 16.3)) % 4200
    return P["wd"] * r[:, None]


def rot_y(p, a):
    c, s = np.cos(a), np.sin(a)
    return np.stack([c * p[:, 0] - s * p[:, 2], p[:, 1], s * p[:, 0] + c * p[:, 2]], -1)


def look(t, lk):
    if t < 24.0: return lk
    from .engine.state import Look
    blue = Look(exposure=1.05, haze=0.0, haze_gas=0.04, haze_color=np.array([0.8, 0.9, 1.0]), rays=0.0, ray_decay=0.985,
                ray_threshold=4.0, lights=lk.lights, irradiance=0.0, dust=1.0, glare=0.05, streak=0.16, streak_threshold=6.0,
                halation=0.12, halation_threshold=1.2, ca=1.6, grain=0.03, vignette=0.32, saturation=1.1, warm=0.3, max_em=240, dust_body=0.4)
    w = float(F.ss(t, 24.0, 25.5))
    out = lk.lerp(blue, w) if w < 1 else blue
    rise = float(F.ss(t, 29.6, 30.1) * (1 - F.ss(t, 31.0, 31.8)))           # sunrise: the glass flares
    out.streak += 0.55 * rise; out.streak_threshold = 6.0 - 3.5 * rise; out.glare += 0.06 * rise; out.halation += 0.15 * rise
    pas = float(F.sss((t - 35.0) / 0.7) * (1 - F.sss((t - 36.0) / 0.7)))           # the rocket fills the lens
    out.max_em = 240 + 260 * pas; out.streak += 0.25 * pas
    return out
