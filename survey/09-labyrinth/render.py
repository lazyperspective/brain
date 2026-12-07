"""Full frame: main view + thread + optical insets + data panel + HUD.
usage: python3 render.py FRAME [FRAME ...]   or   python3 render.py --t 2.0 out.png"""
import os, sys, time
import numpy as np
from PIL import Image
from frame import *
from compose import compose_main, visible, put_dot
import story as ST
import paths as PT
import hud as HUD

INS = 252          # inset size in px
ICELL = 4
IC = INS // ICELL  # 63 cells
ISS = 2
INSET_Y = 1060
INSET_RECTS = [(36, INSET_Y, IC * ICELL, IC * ICELL), (OW - 36 - IC * ICELL, INSET_Y, IC * ICELL, IC * ICELL)]

# ------------------------------------------------------------------ the thread (gate -> ... -> S -> Theseus)
_route = ST.ROUTE_IN
_gate_out = PT.gate_point(MAZE["gate"], 0.02, 0.9)
_pin = PT.path_pts(_route, 0.02, 0.03)
THREAD_BASE = np.vstack([PT._line(_gate_out, _pin[0], 0.03), _pin[1:]])


def thread_pts(ts, ball):
    # arc from S centre to Theseus' current angle
    arc = PT._arc(R3, TH_S, ts["theta"], 0.02, 0.03)
    pts = np.vstack([THREAD_BASE, arc[1:]])
    # lateral meander so it reads as a laid thread, hugging the corridor's inner side
    d = np.gradient(pts[:, [0, 2]], axis=0)
    n = np.stack([-d[:, 1], d[:, 0]], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    s = PT.cumlen(pts)
    off = 0.13 * np.sin(s * 1.7) + 0.05 * np.sin(s * 5.3 + 1.0)
    taper = np.clip((s[-1] - s) / 0.5, 0, 1)      # converge to the centre line near him
    pts[:, 0] += n[:, 0] * off * taper
    pts[:, 2] += n[:, 1] * off * taper
    # last stretch rises to the ball in his hand
    k = s > s[-1] - 0.35
    if k.any():
        u = (s[k] - (s[-1] - 0.35)) / 0.35
        tgt = ball
        pts[k] = pts[k] * (1 - u[:, None] ** 2) + tgt[None] * (u[:, None] ** 2)
    return pts, s[-1]


def draw_thread_main(img, cam, dep, pts, t):
    pix, dist, _ = project(cam, pts, RW, RH)
    n = len(pts)
    for i in range(0, n, 1):
        x, y = pix[i]
        xi, yi = int(x), int(y)
        if not (0 <= xi < RW and 0 <= yi < RH):
            continue
        # depth test with a little tolerance (thread lies on the floor)
        if dist[i] > dep[yi, xi] + 0.04:
            continue
        # brightness: brighter toward Theseus, with a travelling shimmer
        f = i / n
        b = 0.45 + 0.55 * f ** 2 + 0.15 * np.sin(f * 60 - t * 2 * np.pi / T_LOOP * 4)
        col = PAL_FIG[4] if b > 0.85 else PAL_STONE[4] if b > 0.55 else PAL_STONE[3]
        put_dot(img, x * OW / RW, y * OH / RH, 2, col)


# ------------------------------------------------------------------ insets
def inset_cams(sc, t):
    ts, ms = sc["ts"], sc["ms"]
    th = ts["theta"]
    w = 2 * np.pi * t / T_LOOP
    # optic 1: low camera inside the corridor ahead of Theseus (never past the radial wall at 195 deg);
    # when the wall forces it close, it rises to keep a constant framing distance
    thc = max(th - 0.2, np.radians(197.4))
    rc = R3 - 0.03
    tgt1 = ts["pos"] + np.array([0, 0.42, 0])
    ph = np.array([rc * np.cos(thc), 0.0, rc * np.sin(thc)])
    dh = np.linalg.norm(ph - ts["pos"])
    D = 1.02
    hgt = 0.34 + np.sqrt(max(D * D - dh * dh, 0.42 ** 2))
    pos1 = ph + np.array([0, hgt + 0.015 * np.sin(w), 0])
    cam1 = lookat(pos1, tgt1, 50.0)
    # optic 2: fixed optic in the arena, tracking the Minotaur
    a = np.radians(302.0 - 180.0)
    pos2 = np.array([0.62 * np.cos(a), 1.25, 0.62 * np.sin(a)])
    cam2 = lookat(pos2, ms["pos"] + np.array([0, 0.66, 0]), 44.0)
    return cam1, cam2


def render_inset(sc, cam, t, lumscale=1.0, black=0.02):
    lum, mat, dep, red = render_view(sc, cam, IC * ISS, IC * ISS)
    return lum, mat, dep, red


def dither_inset(lum, mat, red, t, expo=1.0, gamma=0.85, red_glow=None, static=0.0, seed=0, stone=0.55, figk=1.0):
    fig_ss = (mat >= 10).astype(float)
    lum = lum * (stone + (figk - stone) * fig_ss)
    lc = downsample(lum, ISS)
    rc = downsample(red, ISS, "max")
    figm = downsample(fig_ss, ISS)
    v = tone(lc, expo, gamma, black=0.02)
    if red_glow is not None:
        rc = np.maximum(rc, red_glow)
    if static > 0:
        rng = np.random.default_rng(seed)
        nz = rng.random(v.shape)
        rows = rng.random((v.shape[0], 1)) < 0.25
        v = v * (1 - static) + static * (nz * 0.6 + rows * 0.4) * 0.8
    lv = dither_levels(v, t, shimmer=0.04)
    pal = np.where(figm > 0.3, 1, 0)
    redc = rc > 0.03
    pal = np.where(redc, 2, pal)
    lv = np.where(redc, np.clip((rc * 4.5).astype(int) + 1, 1, 4), lv)
    img = np.zeros((IC * ICELL, IC * ICELL, 3), np.uint8)
    img[:] = (3, 14, 18)
    paint_cells(img, lv, pal, ICELL)
    return img


def eye_glow(cam, eyes, amount, n, ss, sigma=0.9):
    g = np.zeros((n, n))
    if amount <= 0:
        return g
    yy, xx = np.mgrid[0:n, 0:n]
    for e in eyes:
        pix, dist, zf = project(cam, e[None], n, n)
        if zf[0] <= 0:
            continue
        x, y = pix[0]
        g += amount * np.exp(-((xx + 0.5 - x) ** 2 + (yy + 0.5 - y) ** 2) / (2 * sigma ** 2))
    return np.clip(g, 0, 1)


# ------------------------------------------------------------------ bottom data panel: distance trace
_T = np.arange(NF) / FPS
_DIST = np.array([np.linalg.norm(ST.mino_state(x)["pos"] - ST.theseus_state(x)["pos"]) * 4.0 for x in _T])


def draw_panel(ov, t, thread_len):
    x0, y0, w, h = 330, INSET_Y + 6, 420, 150
    ov.line([(x0, y0 + h), (x0 + w, y0 + h)], HUD.GREY, 160)
    ov.line([(x0, y0), (x0, y0 + h)], HUD.GREY, 160)
    for k in range(9):
        xx = x0 + w * k / 8
        ov.line([(xx, y0 + h), (xx, y0 + h + 4)], HUD.GREY, 160)
    lo, hi = 8.0, 24.0
    xs = x0 + w * _T / T_LOOP
    ys = y0 + h - (np.clip(_DIST, lo, hi) - lo) / (hi - lo) * h
    k = int((t % T_LOOP) * FPS)
    ov.line(np.stack([xs[:k + 1], ys[:k + 1]], 1), HUD.WHITE, 230, 1.4)
    ov.dashed(np.stack([xs[k:], ys[k:]], 1), HUD.GREY, 110, 1.0, 3, 4)
    ov.dot((xs[k], ys[k]), 4, HUD.BLUE)
    ov.line([(xs[k], y0), (xs[k], y0 + h)], HUD.BLUE, 120)
    # event ticks
    for (te, name) in ((ST.T_FOUND, "FOUND"), (ST.T_MOVE0, "MOVE"), (ST.T_UPDATED, "REROUTE"), (ST.T_LOST, "LOST")):
        xx = x0 + w * te / T_LOOP
        ov.dashed([(xx, y0 + 18), (xx, y0 + h)], HUD.DGREY, 160, 1.0, 2, 3)
        ov.text((xx + 3, y0 + 4 + (12 if name in ("MOVE", "LOST") else 0)), name, HUD.F_S, HUD.DGREY)
    ov.text((x0, y0 + h + 12), f"Δ THESEUS→TARGET {_DIST[k]:5.1f} m", HUD.F_M, HUD.WHITE)
    ov.text((x0 + w, y0 + h + 12), f"THREAD {thread_len * 4:5.1f} m", HUD.F_M, HUD.GREY, anchor="ra")


# ------------------------------------------------------------------ frame
def render_frame(t):
    sc = build_scene(t)
    img, meta = compose_main(t, sc)
    cam = meta["cam"]
    tp, tlen = thread_pts(sc["ts"], sc["ball"])
    draw_thread_main(img, cam, meta["dep"], tp, t)
    # red eye glints in the main view
    if sc["ms"]["eye"] > 0.05:
        for e in sc["eyes"]:
            q = visible(cam, e, meta["dep"] + 0.15)
            if q is not None:
                c = PAL_RED[3] if sc["ms"]["eye"] > 0.5 else PAL_RED[2]
                put_dot(img, q[0], q[1], 4, c)
    # insets
    cam1, cam2 = inset_cams(sc, t)
    tt = t % T_LOOP
    l1, m1, d1, r1 = render_inset(sc, cam1, t)
    i1 = dither_inset(l1, m1, r1, t, expo=1.0, stone=0.6, figk=0.42, gamma=0.95)
    # thread inside inset 1
    pix, dist, _ = project(cam1, tp, IC * ISS, IC * ISS)
    for i in range(len(tp)):
        x, y = pix[i]
        xi, yi = int(x), int(y)
        if 0 <= xi < IC * ISS and 0 <= yi < IC * ISS and dist[i] < d1[yi, xi] + 0.02:
            X, Y = int(x / ISS) * ICELL, int(y / ISS) * ICELL
            if mtest := (m1[yi, xi] < 10):
                i1[Y + 1:Y + ICELL - 1, X + 1:X + ICELL - 1] = PAL_STONE[4] if i > len(tp) - 25 else PAL_STONE[3]
    l2, m2, d2, r2 = render_inset(sc, cam2, t)
    eg = eye_glow(cam2, sc["eyes"], sc["ms"]["eye"], IC, ISS, 1.0)
    lost = ST.sstep(ST.T_LOST - 0.1, ST.T_LOST + 0.3, tt) * (1 - ST.sstep(T_LOOP - 0.5, T_LOOP, tt))
    i2 = dither_inset(l2 * 1.3, m2, r2, t, expo=1.0, stone=0.45, figk=0.9, gamma=0.95, red_glow=eg, static=0.85 * lost, seed=int(round(tt * FPS)))
    for (x0, y0, w, h), ii in zip(INSET_RECTS, (i1, i2)):
        img[y0:y0 + h, x0:x0 + w] = ii
    # captions
    ts, ms = sc["ts"], sc["ms"]
    tpx = HUD.proj(cam, ts["pos"] + np.array([0, 0.45, 0]))[0]
    mpx = HUD.proj(cam, ms["pos"] + np.array([0, 0.5, 0]))[0]
    cap1 = "OPTIC 1  TRACK THESEUS"
    sub1 = "FWD" if ts["heading"] % (2 * np.pi) == (np.pi - ts["theta"]) % (2 * np.pi) else ""
    sub1 = f"HDG {np.degrees(ts['heading']) % 360:05.1f}°"
    if tt < ST.T_SEARCH0:
        cap2 = "OPTIC 2  SEEK TARGET"
    elif tt < ST.T_MOVE0:
        cap2 = "OPTIC 2  LOCK TARGET"
    elif tt < ST.T_LOST:
        cap2 = "OPTIC 2  TARGET MOVING"
    elif tt < ST.T_RESET:
        cap2 = "OPTIC 2  SIGNAL LOST"
    else:
        cap2 = "OPTIC 2  RESCAN"
    sub2 = f"EYE {ms['eye'] * 100:3.0f}%" if ms["eye"] > 0.01 else "IR  --"
    insets = [dict(rect=INSET_RECTS[0], caption=cap1, sub=sub1, target=None),
              dict(rect=INSET_RECTS[1], caption=cap2, sub=sub2, target=None)]
    # HUD (with panel injected)
    out = HUD.draw_hud(img, t, meta, insets, panel=lambda ov: draw_panel(ov, t, tlen))
    return out


if __name__ == "__main__":
    if sys.argv[1] == "--t":
        t = float(sys.argv[2])
        t0 = time.time()
        out = render_frame(t)
        print("frame", time.time() - t0)
        Image.fromarray(out).save(sys.argv[3])
    else:
        outdir = sys.argv[1]
        frames = [int(x) for x in sys.argv[2:]]
        for fi in frames:
            t0 = time.time()
            out = render_frame(fi / FPS)
            Image.fromarray(out).save(os.path.join(outdir, f"f{fi:04d}.png"))
            print(fi, round(time.time() - t0, 2), flush=True)
