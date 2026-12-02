"""scenes/return_.py -- 36.5 to 40.0 s, the return.

The finale has left the cathedral glowing.  On the downbeat at 36.5 a ripple leaves the rose, the way the first ripple
left the caret: every line of code it passes peels off the stone as a ribbon of luminous text, flashes, and spirals out
toward us.  The camera pulls back out of the square, fast, and the ribbons chase it: they gather into one great sheet,
the whole codebase set in its own lines, folded and rippling in depth like a murmuration seen from inside, while the
church shrinks into the night behind it.  Every line in the sheet is already where it will be on the screen; only its
depth is wrong.  When the camera comes to rest in front of the editor the sheet flattens: the codebase around the
page lands first, out of frame, then the page's own lines fly forward one after another from the top, each snapping
into its row and column with a tick of light (a key click in the score) while its line number appears in the gutter.
The five characters of run() fly into the caret and vanish, because in frame 0 they have not been typed yet.  From
39.45 s the picture is boundaries.home(t), identical to frame 0, and the caret blinks.

Every glyph is always in a line of text: nothing is ever loose, so nothing reads as snow.
"""
import functools
import numpy as np
from .. import boundaries as B
from ..engine import fields as F, style as S
from ..engine.state import Camera, Look, mix

T0, T1, REST = 36.5, 40.0, 39.45
CAM_T0, CAM_T1 = 36.6, 38.3                  # the pull-back out of the square, to the editor's camera
ROW_T0, ROW_T1 = 38.36, 39.12                # the page's rows land, top to bottom
APPROACH = 0.30                              # each line's flight out of the flock into its row
T_OUT, T_IN = 0.34, 0.36                     # leaving the stone toward us; arriving in the sheet from the depth
CX, CY = S.W / 2, S.H / 2


def _line_ids(m):
    key = m.file.astype(np.int64) * 100000 + m.line
    _, inv = np.unique(key, return_inverse=True)
    return inv


@functools.lru_cache(maxsize=1)
def _plan():
    """everything that does not depend on t"""
    m = B.mat(); a = B.B5(T0); cam = a.camera
    x, y, z, _ = cam.project(a.pos)
    vis = (z > cam.near) & (a.alpha > 0.05) & (x > -50) & (x < S.W + 50) & (y > -50) & (y < S.H + 50)
    # the ripple's heart: the rose, if the cathedral says where it is; else the brightest dense part of the picture
    ox, oy = S.W * 0.4, S.H * 0.6
    try:
        from . import cathedral_build as CB
        r = (CB.layout().kind == CB.ROSE) & vis
        if r.sum() > 20: ox, oy = float(np.median(x[r])), float(np.median(y[r]))
    except Exception:
        pass
    ln = _line_ids(m); nl = ln.max() + 1
    # per line: where its glyphs are on screen at 36.5 (hidden glyphs borrow their line's visible ones)
    sx = np.where(vis, x, np.nan); sy = np.where(vis, y, np.nan)
    cnt = np.bincount(ln, vis.astype(float), nl)
    lx = np.bincount(ln, np.nan_to_num(sx), nl) / np.maximum(cnt, 1)
    ly = np.bincount(ln, np.nan_to_num(sy), nl) / np.maximum(cnt, 1)
    lx = np.where(cnt > 0, lx, ox + 700 * (np.random.default_rng(3).random(nl) - 0.5))
    ly = np.where(cnt > 0, ly, oy - 500 * np.random.default_rng(4).random(nl))
    dist = np.hypot(lx - ox, ly - oy); dn = np.clip(dist / np.percentile(dist, 97), 0, 1.15)
    g = np.random.default_rng(11); rl = g.random(nl)
    t_dep = T0 + 0.08 + 0.34 * dn + 0.04 * rl                       # a ripple out from the rose
    # landing: off-screen lines first (they land out of frame), then the page's rows from the top
    row = m.row
    in_view = m.viewport
    rowl = np.full(nl, -1); np.maximum.at(rowl, ln, np.where(in_view, row, -1))
    hx = m.home[:, 0].astype(np.float64); hy = m.home[:, 1].astype(np.float64)
    lhx = np.bincount(ln, hx, nl) / np.bincount(ln, minlength=nl); lhy = np.bincount(ln, hy, nl) / np.bincount(ln, minlength=nl)
    far = np.hypot((lhx - 540) / 1.3, lhy - 675); farn = far / far.max()
    t_land = np.where(rowl >= 0, ROW_T0 + (ROW_T1 - ROW_T0) * np.clip(rowl, 0, S.CARET_ROW) / S.CARET_ROW + 0.012 * rl,
                      38.25 + 0.5 * (1 - farn) ** 0.7 + 0.04 * rl)
    last = ln[m.typed_order[0]] if len(m.typed_order) else -1
    if last >= 0: t_land[last] = ROW_T1 + 0.05                       # run() goes home into the caret, last of all
    D0 = 900 + 1300 * rl                                             # each line's depth behind its row in the sheet
    lum = m.syntax * 0.78 + np.array([0.85, 0.92, 1.0], np.float32) * 0.22
    # the sheet unrolls like a scroll: lines take their places in it in reading order from the top of the page
    rank = np.argsort(np.argsort(lhy + 1e-3 * lhx)) / max(nl - 1, 1)
    t_scroll = 36.86 + 0.42 * rank
    t_in = np.maximum(t_dep + 0.06 + 0.75 * T_OUT, t_scroll)
    return dict(ln=ln, t_dep=t_dep, t_land=t_land, D0=D0, rl=rl, lum=lum, last=last, ox=ox, oy=oy, rowl=rowl, t_in=t_in)


def _camera(t):
    """the pull-back: B5's camera (still drifting) to the editor's, along a gentle arc, the lens closing as it lands"""
    a = B.B5(min(t, CAM_T0)).camera; e = Camera.editor()
    s = float(F.sss((t - CAM_T0) / (CAM_T1 - CAM_T0)))
    lift = np.array([0.0, -900.0, 0.0]) * np.sin(np.pi * s)         # rise a little on the way, so the sheet is seen from above
    pos = np.asarray(a.pos) * (1 - s) + e.pos * s + lift
    fa = np.asarray(a.target) - np.asarray(a.pos); fa /= np.linalg.norm(fa)
    fe = e.target - e.pos; fe /= np.linalg.norm(fe)
    om = np.arccos(np.clip(fa @ fe, -1, 1)); fwd = (np.sin((1 - s) * om) * fa + np.sin(s * om) * fe) / max(np.sin(om), 1e-9) if om > 1e-6 else fe
    cam = Camera(pos, pos + fwd * 1000.0, np.array([0.0, 1.0, 0.0]), focal=float(a.focal * (1 - s) + e.focal * s), near=40.0)
    cam.focus = float(2400 * (1 - s) + S.CAM_D * s)
    cam.aperture = float((a.aperture * (1 - s) + 1.5 * np.sin(np.pi * s)) * (1 - F.ss(s, 0.7, 1.0)))
    return cam


FLOCK_C = np.array([560.0, 800.0])         # where the folded codebase hovers on screen while the page is written
SHEET_K = 0.6                              # the sheet is the page at this size on screen


def sheet_depth(t):
    return 3700.0 - 1100.0 * float(F.ss(t, 37.3, 38.6))           # the sheet keeps coming toward us


def sheet_k(t):
    return 0.36 + (SHEET_K - 0.36) * float(F.sss((t - 37.2) / 1.1))   # the whole S in view, then the page's own size


def sheet(t, cam, P):
    """the sheet: the whole codebase, every line still a line, set as one great S-curved page that banks round to face
    us and flattens as it comes.  Lines keep their rows and columns (the page shrunk to SHEET_K), so nothing crosses
    and everything reads; the S is a single smooth curve in depth across the sheet's width, and a slow swell runs
    along it.  Returns world positions, camera depth, and each glyph's baseline / down vectors."""
    m = B.mat(); ln = P["ln"]
    hx = m.home[:, 0].astype(np.float64); hy = m.home[:, 1].astype(np.float64)
    k = sheet_k(t)
    U = (hx - 540.0) * k; V = (hy - 600.0) * k * 0.9
    ripple = 8 * np.sin(hx / 140.0 - 2.6 * t + P["rl"][ln] * 6.0)    # each line ripples along its length, as in B1
    flat = float(F.ss(t, 37.5, 38.3))
    span_s = 3300.0 * k                                               # the sheet's half-width on screen
    sxp = FLOCK_C[0] + U
    syp = FLOCK_C[1] + V + ripple + 150 * (1 - flat) * np.sin(np.pi * np.clip(U / span_s, -1, 1))   # an S, seen flat
    G0 = sheet_depth(t)
    Xs = (sxp - CX) * G0 / cam.focal; Ys = (syp - CY) * G0 / cam.focal
    span = span_s * G0 / cam.focal                                    # one S across the sheet's width, in depth too
    A = 1500.0 * (1 - flat)
    Zs = A * np.sin(np.pi * np.clip(Xs / span, -1, 1)) + 90 * np.sin(Xs / 700.0 - 1.4 * t) * np.cos(Ys / 900.0)
    dZ = A * np.pi / span * np.cos(np.pi * np.clip(Xs / span, -1, 1))
    bank = float(F.sss((t - 36.85) / 1.05))                           # turned away, then square to us by ~37.9
    psi = -0.85 * (1 - bank); chi = 0.30 * (1 - bank)
    x1 = Xs * np.cos(psi) + Zs * np.sin(psi); z1 = -Xs * np.sin(psi) + Zs * np.cos(psi)
    y2 = Ys * np.cos(chi) - z1 * np.sin(chi); z2 = Ys * np.sin(chi) + z1 * np.cos(chi)
    G = G0 + z2
    R = cam.basis()
    ux, uz = 1.0 / np.sqrt(1 + dZ * dZ), dZ / np.sqrt(1 + dZ * dZ)    # the baseline follows the S
    u1x, u1z = ux * np.cos(psi) + uz * np.sin(psi), -ux * np.sin(psi) + uz * np.cos(psi)
    u2y, u2z = -u1z * np.sin(chi), u1z * np.cos(chi)
    us = u1x[:, None] * R[0] + u2y[:, None] * R[1] + u2z[:, None] * R[2]
    vs = np.broadcast_to(np.cos(chi) * R[1] + np.sin(chi) * R[2], us.shape)
    W = np.asarray(cam.pos)[None] + x1[:, None] * R[0] + y2[:, None] * R[1] + G[:, None] * R[2]
    return W, G, us, vs


def state(t):
    if t >= REST: return B.home(t)
    m = B.mat(); P = _plan(); ln = P["ln"]
    a = B.B5(min(t, 37.3))                                            # the church, still breathing for a moment
    home = B.home(t)
    cam = _camera(t)
    Wf, G, us, vs = sheet(t, cam, P)
    tl = P["t_land"][ln]
    w_app = F.clamp01((t - (tl - APPROACH)) / APPROACH)               # 0 in the flock .. 1 in its row
    # 1. peel: a line leaves the stone with a flash and lifts toward us, growing and fading as it comes (the way the
    #    first lines rose off the page): it moves along its own line of sight, so nothing crosses anything
    td = P["t_dep"][ln] + 0.0008 * np.minimum(m.col, 80)
    e = F.clamp01((t - td) / 0.06)                                     # 0 untouched .. 1 on its way
    flash = F.ss(t - td, 0.0, 0.05) * np.exp(-np.maximum(t - td - 0.05, 0) / 0.14)
    w_out = F.clamp01((t - td - 0.04) / T_OUT)
    R = cam.basis(); cp = np.asarray(cam.pos); f = cam.focal
    def to_cam(W): Q = (W - cp) @ R.T; z = np.maximum(Q[:, 2], 60.0); return Q[:, 0] / z, Q[:, 1] / z, z
    ua, va, za = to_cam(a.pos.astype(np.float64)); uf, vf, zf = to_cam(Wf)
    # nothing flies through the lens: a glyph near the camera (the crowd's phones are within 15 m at 36.5) is pushed
    # back to at least 1400 px as soon as it starts to move; on the boundary frame itself it is exactly where B5 put it
    za = za + (np.maximum(za, 1400.0) - za) * F.ss(w_out, 0.0, 0.25)
    wo2 = w_out * w_out
    uo = ua * (1 + 0.18 * wo2); vo = va * (1 + 0.18 * wo2) - 0.10 * wo2; zo = za * (1 - 0.5 * wo2)
    # 2. into the sheet: it appears far down its own line of sight and comes forward into place, so the sheet unrolls
    #    from the top like a scroll and grows out of the dark without a single path crossing another
    w_in = F.clamp01((t - P["t_in"][ln]) / T_IN); wi = F.ease_out(w_in, 2.4)
    zi = zf * (1 + 0.9 * (1 - wi))
    inside = t >= P["t_in"][ln]
    u1 = np.where(inside, uf, uo); v1 = np.where(inside, vf, vo); z1 = np.where(inside, zi, zo)
    # out of the flock into its row: up and over, a quick flight, the snap of a small overshoot, a tick of light
    hp = m.home.astype(np.float64).copy()
    if P["last"] >= 0: hp[m.typed_order] = m.caret_home.astype(np.float64) + np.array([1.0, 0, 0])
    uh, vh, zh = to_cam(hp); zh = np.maximum(zh, 600.0)
    q = F.ease_io(w_app, 2.4); qd = F.ease_out_back(w_app, 1.6)
    u2 = u1 * (1 - q) + uh * q; v2 = v1 * (1 - q) + vh * q - 0.015 * np.sin(np.pi * q)
    z2 = np.exp(np.log(z1) * (1 - qd) + np.log(zh) * qd) if True else z1
    z2 = np.where(qd > 1, zh * (1 - 0.06 * (qd - 1)), z2)
    pos = cp[None] + np.stack([u2 * z2, v2 * z2, z2], -1) @ R
    pos = np.where((e <= 0)[:, None], a.pos.astype(np.float64), pos)     # untouched until its line peels
    landed = w_app >= 1
    pos = np.where(landed[:, None], hp, pos)
    if P["last"] >= 0:                                                 # run() flies into the caret
        ty = m.typed_order; wt = F.ss(w_app[ty], 0.35, 1.0)
        pos[ty] = pos[ty] * (1 - wt)[:, None] + (m.caret_home + np.array([1.0, 0, 0]))[None] * wt[:, None]
    G = np.where(w_app > 0, z2, z1)
    # 2. looks: stone -> luminous syntax in the sheet -> the editor's own colours on landing
    st = mix(a, home, (0.35 * F.ss(w_out, 0.0, 1.0) + 0.65 * w_in).astype(np.float32), pos=pos.astype(np.float32))
    fly = (np.maximum(0.6 * F.ss(w_out, 0.0, 0.6), wi) * (1 - F.ss(w_app, 0.7, 1.0)))[:, None]
    st.color = (st.color * (1 - fly) + P["lum"] * fly).astype(np.float32)
    tick = np.exp(-np.maximum(t - P["t_land"][ln], 0) / 0.06) * (t >= P["t_land"][ln])
    depthdim = np.clip(2600.0 / G, 0.6, 1.0) ** 0.5
    st.bright = (st.bright * (1 - fly[:, 0]) + fly[:, 0] * 1.65 * depthdim + 1.0 * flash * (1 - w_out)
                 + 0.9 * np.sin(np.pi * w_out) * ~inside
                 + 1.1 * tick).astype(np.float32)
    transit = (e > 0) & ~landed
    lim = np.where(w_app > 0, 1.35, 1.9)                               # rows in flight never flare
    st.bright = np.where(transit, np.minimum(st.bright, lim + 0.6 * tick), st.bright).astype(np.float32)
    st.weight = np.where(landed, S.REGULAR + 0.45 * tick,
                         st.weight * (1 - fly[:, 0]) + (0.5 + 0.3 * flash) * fly[:, 0]).astype(np.float32)
    sc_sheet = sheet_k(t) * sheet_depth(t) / cam.focal                            # type at the sheet's own scale: never condensed
    sc_fly = sc_sheet * (1 - q) + q                                     # growing to the editor's size as it lands
    st.scale = np.where(landed, 1.0, np.where(inside, sc_fly, a.scale)).astype(np.float32)
    a_out = np.where(t < td, a.alpha, a.alpha * (1 - F.ss(w_out, 0.4, 1.0)))
    st.alpha = np.where(inside, F.ss(w_in, 0.0, 0.55), a_out).astype(np.float32)
    if P["last"] >= 0:
        ty = m.typed_order; st.alpha[ty] = (1 - F.ss(w_app[ty], 0.7, 1.0)) * st.alpha[ty]
        st.scale[ty] = st.scale[ty] * (1 - 0.85 * F.ss(w_app[ty], 0.5, 1.0))
    # orientation: off the stone's surfaces, facing the camera in the sheet (= lying on the page at the end)
    st.u = st.v = None
    if a.u is not None:
        wo = inside[:, None].astype(float)                               # off the stone while invisible, between
        qq = q[:, None]; tu = us * (1 - qq) + R[0][None] * qq; tv = vs * (1 - qq) + R[1][None] * qq
        U = a.u * (1 - wo) + tu * wo; V = a.v * (1 - wo) + tv * wo
        U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9); V /= np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)
        landed3 = landed[:, None]
        st.u = np.where(landed3, np.array([1.0, 0, 0]), U).astype(np.float32)
        st.v = np.where(landed3, np.array([0, 1.0, 0]), V).astype(np.float32)
    st.roll = None
    st.camera = cam
    # 3. the light: the square's night -> the sheet's glow -> the editor
    s = float(F.sss((t - 37.3) / 1.5))
    lk = a.look.lerp(B.editor_look(), s)
    mid = float(np.sin(np.pi * F.clamp01((t - 36.6) / 2.3)))
    lk.bloom = lk.bloom * (1 - mid) + 0.6 * mid; lk.bloom_threshold = lk.bloom_threshold * (1 - mid) + 0.5 * mid
    lk.additive = lk.additive * (1 - mid) + 0.08 * mid; lk.occlusion = lk.occlusion * (1 - mid) + 3.0 * mid
    lk.bg_glow = None if s > 0.5 else lk.bg_glow
    lk.vignette = lk.vignette * (1 - s)
    st.look = lk
    # 4. the editor's furniture: each line number appears as its line lands; the bar and the caret at the very end
    st.extra, st.rects = B.chrome(t, ui=float(F.ss(t, 39.1, 39.4)), typed=0, caret=B.caret_on(t))
    ex = st.extra
    if len(ex["pos"]):
        r = np.round((ex["pos"][:, 1] - S.TOP - 11 + S.MIDLINE * S.FS) / S.LH).astype(int)
        trow = ROW_T0 + (ROW_T1 - ROW_T0) * np.clip(r, 0, S.CARET_ROW) / S.CARET_ROW
        ex["alpha"] = F.ss(t, trow, trow + 0.12).astype(np.float32)
    return st
