"""scenes/return_.py -- 36.5 to 40.0 s, the return.

On the downbeat at 36.5 a ripple leaves the heart of the cathedral, the way the first ripple left the caret: every
character it passes flashes, lifts off the stone and turns weightless.  Then the whole building streams home as a
reverse murmuration: each glyph swings out through a shared gathering point above the page, falls in over its own home
from where it once floated, and lands on its exact line and column with a tick of light (and a key click in the
score).  The far corners of the codebase land first; the landing converges on the caret like a tide coming in; the five
characters of run() are the very last, and the caret swallows them, because at frame 0 they have not been typed yet.
From 39.45 s the picture is boundaries.home(t), the editor at rest, identical to frame 0; the caret blinks once and is
lit on the last frame, as it is on the first.
"""
import functools
import numpy as np
from .. import boundaries as B
from ..engine import fields as F, style as S
from ..engine.state import Camera, Look, mix

T0, T1, REST = 36.5, 40.0, 39.45            # scene range; from REST on the picture is the editor, exactly


@functools.lru_cache(maxsize=1)
def _plan():
    """everything about the flight that does not depend on t: where the ripple starts, who leaves and lands when"""
    m = B.mat(); a = B.B5(T0); cam = a.camera
    # the ripple's origin: the point of the form nearest the centre of the picture at 36.5
    x, y, z, _ = cam.project(a.pos); vis = (z > cam.near) & (a.alpha > 0.05) & (x > 0) & (x < S.W) & (y > 0) & (y < S.H)
    if vis.sum() < 10: vis = np.ones(m.n, bool)
    c = np.argmin(np.where(vis, np.hypot(x - S.W / 2, y - S.H * 0.45), np.inf))
    origin = a.pos[c].astype(np.float64)
    d = np.linalg.norm(a.pos - origin, axis=1); d = np.where(vis, d, np.percentile(d[vis], 95) * (1 + 0.3 * F.rand(m, 301)))
    tau_lift = T0 + 0.7 * np.clip(d / np.percentile(d, 98), 0, 1.2) + 0.03 * F.rand(m, 302)
    # landing order: far from the caret first, the caret's own line last
    h = m.home.astype(np.float64); ch = m.caret_home.astype(np.float64)
    dc = np.hypot((h[:, 0] - ch[0]) * 0.85, h[:, 1] - ch[1]); dn = dc / dc.max()
    dv = np.hypot(h[:, 0] - ch[0], h[:, 1] - ch[1]); dv = dv / dv[m.viewport].max()
    tau_land = np.where(m.viewport, 38.45 + 0.66 * (1 - np.clip(dv, 0, 1)) ** 1.15, 37.7 + 0.45 * (1 - dn) ** 1.5)
    tau_land = tau_land + 0.035 * F.rand(m, 303)
    tau_land[m.typed_order] = 39.22 + 0.035 * np.arange(len(m.typed_order))
    tau_go = np.minimum(tau_lift + 0.22 + 0.08 * F.rand(m, 304), tau_land - 1.0)
    H = 120 + 260 * (0.5 + 0.5 * F.noise(h, 0, scale=600, seed=8)) + 60 * F.rand(m, 305)   # falls in from this high
    # a coherent sheet: each glyph's place in the stream is where it stood in the picture at 36.5
    u = np.clip(x / S.W, -0.3, 1.3); v = np.clip(y / S.H, -0.3, 1.3)
    sheet = np.stack([(u - 0.5) * 1100, (v - 0.5) * 900, 220 * F.noise(a.pos, 0, scale=500, seed=9)], -1)
    lift_dir = -np.asarray(cam.basis()[2]) * 0.6 + np.array([0, -0.8, 0])  # toward the camera and up
    return origin, tau_lift, tau_go, tau_land, H, sheet, lift_dir, cam


FLOCK_PATH = np.array([[0, 0, 0], [540.0, 250.0, -1500.0], [560.0, 520.0, -650.0], [540.0, 640.0, -260.0]])


def _flock_center(t):
    """the flock's centre: from the heart of the building, out and over, down onto the page"""
    origin = _plan()[0]; P = FLOCK_PATH.copy(); P[0] = origin + np.array([0, -150.0, -200.0])
    s = float(F.sss((t - 36.8) / 2.3)); return ((1 - s) ** 3) * P[0] + 3 * (1 - s) ** 2 * s * P[1] + 3 * (1 - s) * s * s * P[2] + s ** 3 * P[3]


def _camera(t):
    """from the cathedral's camera home to the editor's, swinging wide on the way so the flock is in the picture"""
    a = B.B5(min(t, T0 + 0.6)).camera; e = Camera.editor()
    s = float(F.sss((t - 36.7) / (38.95 - 36.7)))
    mid_pos = np.array([560.0, 820.0, -3100.0]); fc = _flock_center(t)
    pos = (1 - s) ** 2 * np.asarray(a.pos) + 2 * (1 - s) * s * mid_pos + s * s * e.pos
    tgt = (1 - s) ** 2 * np.asarray(a.target) + 2 * (1 - s) * s * fc + s * s * e.target
    cam = a.lerp(e, s); cam.pos, cam.target = pos, tgt
    cam.focus = float(np.linalg.norm(fc - pos)) * (1 - s) + S.CAM_D * s
    cam.aperture = float((a.aperture * (1 - s) + 4.0 * np.sin(np.pi * s)) * (1 - F.ss(s, 0.75, 1.0)))
    return cam


def state(t):
    if t >= REST: return B.home(t)
    m = B.mat(); origin, tau_lift, tau_go, tau_land, H, sheet, lift_dir, cam0 = _plan()
    a = B.B5(min(t, T0 + 1.0))                                           # the form, still moving for a moment
    home = B.home(t)
    # 1. lift: a flash and a short rise, rippling out from the heart of the building
    al = np.maximum(t - tau_lift, 0); pl = 1 - np.exp(-al / 0.3) * (1 + al / 0.3)
    flash = F.ss(t - tau_lift, 0.0, 0.04) * np.exp(-np.maximum(t - tau_lift - 0.04, 0) / 0.12)   # 0 on the boundary frame
    lifted = a.pos + lift_dir[None] * ((60 + 80 * F.rand(m, 307)) * pl)[:, None]
    # 2. into the flock, which carries everyone over the page
    fc = _flock_center(t); hd = _flock_center(t + 0.05) - fc
    # each glyph's place in the flock drifts from where it stood on the facade to a small map of where it lives
    # on the page, so that late in the flight the flock is the page, folded up, and it unfolds into it
    w = float(F.sss((t - 37.9) / 0.8))                                  # the page's own glyphs unfold late
    wg = np.where(m.viewport, w, F.sss((t - 36.9) / 0.6))[:, None]     # the rest sort themselves by destination early
    loc_a = np.clip(sheet / np.array([550.0, 450.0, 220.0]), -1.3, 1.3) * 0.75 + 0.3 * F.rand_sphere(m, 311)
    hh = m.home.astype(np.float64)
    loc_b = np.stack([np.tanh((hh[:, 0] - 540) / 1400) * 1.35, np.clip(-(hh[:, 1] - 675) / 700, -1.4, 1.3),
                      0.35 * F.rand_sphere(m, 312)[:, 2]], -1)
    loc = loc_a * (1 - wg) + loc_b * wg
    dims = np.array([560.0, 330.0, 360.0]) * np.array([1 + 0.15 * w, 1 + 0.1 * w, 1 - 0.6 * w])
    hdn = hd / max(np.linalg.norm(hd), 1e-6); hdn = hdn * (1 - w) + np.array([1.0, 0, 0]) * w
    from ..engine.flights import flock
    Fp = flock(m, t, fc, hdn, dims, seed=23, local=loc, waves=1.0 - 0.6 * w, curl_amt=0.3 - 0.15 * w)
    e_in = F.sss((t - tau_go) / 0.75)
    arc = np.sin(np.pi * e_in)[:, None] * 120 * F.curl(lifted, t, scale=400, speed=0.6, seed=24)
    Pa = lifted * (1 - e_in)[:, None] + Fp * e_in[:, None] + arc
    # 3. down onto its own home, from above, as the editor's page fills toward the caret
    hp = m.home.astype(np.float64).copy(); hp[m.typed_order] = m.caret_home + np.array([1.0, 0, 0])
    lead = np.where(m.viewport, np.minimum(np.maximum(tau_land - tau_go - 0.8, 0.45), 1.1), 0.5)
    t_leave = tau_land - lead
    e_out = F.clamp01((t - t_leave) / (tau_land - t_leave)); eo = F.sss(e_out)
    c2 = hp + np.stack([0 * H, -0.2 * H, -H], -1)
    D = ((1 - eo) ** 2)[:, None] * Fp + (2 * (1 - eo) * eo)[:, None] * c2 + (eo ** 2)[:, None] * hp
    P = Pa * (1 - eo)[:, None] + D * eo[:, None]
    q = np.maximum(e_in * 0.5, 0.5 + 0.5 * eo) * (e_in > 0)               # 0 lifted .. 0.5 in the flock .. 1 home
    # 4. looks: stone colours -> luminous syntax in the flock -> the editor's colours on landing
    st = mix(a, home, F.ss(q, 0.25, 0.75).astype(np.float32), pos=P.astype(np.float32))
    lum = m.syntax * 0.85 + np.array([0.8, 0.9, 1.0], np.float32) * 0.15
    fly = (np.sqrt(np.clip(np.sin(np.pi * q), 0, 1)))[:, None] * (q < 0.999)[:, None]
    st.color = (st.color * (1 - fly) + lum * fly).astype(np.float32)
    tick = np.exp(-np.maximum(t - tau_land, 0) / 0.07) * (t >= tau_land)
    st.bright = (st.bright * (1 + 0.6 * flash * (1 - e_in)) * (1 - 0.1 * fly[:, 0]) + 1.3 * tick).astype(np.float32)
    st.weight = np.where(eo >= 1, S.REGULAR + 0.4 * tick, st.weight * (1 - fly[:, 0]) + 0.3 * fly[:, 0]).astype(np.float32)
    st.scale = (st.scale * (1 - 0.22 * fly[:, 0])).astype(np.float32)
    st.alpha = np.where(m.typed, (1 - F.ss(eo, 0.8, 1.0)) * np.maximum(a.alpha, 0.0), st.alpha).astype(np.float32)
    st.scale = np.where(m.typed, st.scale * (1 - 0.8 * F.ss(eo, 0.75, 1.0)), st.scale).astype(np.float32)
    cam = _camera(t); st.camera = cam
    st.u = st.v = None
    if a.u is not None:                                                  # surfaces let go of their glyphs gradually
        w = F.ss(e_in, 0.0, 0.5)[:, None]; R = cam.basis()
        st.u = (a.u * (1 - w) + R[0] * w).astype(np.float32); st.v = (a.v * (1 - w) + R[1] * w).astype(np.float32)
    st.roll = None if a.roll is None else (a.roll * (1 - F.ss(e_in, 0, 0.5))).astype(np.float32)
    s = float(F.sss((t - 37.6) / (39.3 - 37.6)))
    lk = a.look.lerp(B.editor_look(), s)
    mid = float(np.sin(np.pi * F.clamp01((t - 37.0) / 2.2)))
    lk.additive = lk.additive * (1 - mid) + 0.3 * mid; lk.bloom = lk.bloom * (1 - mid) + 0.55 * mid
    lk.bloom_threshold = lk.bloom_threshold * (1 - mid) + 0.6 * mid
    st.look = lk
    ui = float(F.ss(t, 38.9, 39.4))
    st.extra, st.rects = B.chrome(t, ui=ui, typed=0, caret=B.caret_on(t))
    return st
