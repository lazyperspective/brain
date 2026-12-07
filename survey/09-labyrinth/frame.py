"""Per-frame scene build, ray-march, dither and composite (HUD is drawn by hud.py)."""
import numpy as np
import engine as E
import figures as FG
from setup_scene import *
import story as ST

OW, OH = 1080, 1350
CELL = 5
CW, CH = OW // CELL, OH // CELL          # 216 x 270 dither cells
SS = 2                                    # supersample per cell axis
RW, RH = CW * SS, CH * SS

MOON = np.array([-0.6, 0.74, 0.36]); MOON /= np.linalg.norm(MOON)

# ----------------------------------------------------------------- palettes (level 1..4)
PAL_STONE = np.array([[0, 0, 0], [0, 44, 58], [0, 140, 170], [30, 214, 240], [190, 252, 255]], np.uint8)
PAL_FIG = np.array([[0, 0, 0], [52, 84, 92], [126, 172, 182], [206, 236, 242], [255, 255, 255]], np.uint8)
PAL_RED = np.array([[0, 0, 0], [96, 6, 14], [170, 14, 26], [235, 34, 40], [255, 120, 104]], np.uint8)

BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], float) / 16.0 + 1 / 32.0

_rng = np.random.default_rng(7)
# per-cell shimmer phase and integer frequency (periodic over the loop)
SHIM_PH = _rng.uniform(0, 2 * np.pi, (CH, CW))
SHIM_K = _rng.integers(1, 4, (CH, CW)).astype(float)
SHIM_A = np.where(_rng.random((CH, CW)) < 0.35, 1.0, 0.0)


def make_rocks():
    rng = np.random.default_rng(11)
    R = []
    for i in range(30):
        a = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(RPLAT + 0.4, RPLAT + 3.6)
        y = rng.uniform(-5.0, -0.6)
        s = rng.uniform(0.15, 0.7) * (1.0 if r < RPLAT + 2 else 0.8)
        if np.sin(a) < -0.35:      # keep the near (screen-bottom) side clear for the data panel
            continue
        R.append([r * np.cos(a), y, r * np.sin(a), s, rng.uniform(0, 50), rng.uniform(0, 2 * np.pi)])
    return np.array(R)


ROCKS0 = make_rocks()


def rocks_at(t):
    R = ROCKS0.copy()
    w = 2 * np.pi * t / T_LOOP
    R[:, 1] += 0.07 * np.sin(w + R[:, 5])
    a = np.arctan2(R[:, 2], R[:, 0]) + 0.015 * np.sin(w + R[:, 5] * 2)
    r = np.hypot(R[:, 0], R[:, 2])
    R[:, 0] = r * np.cos(a); R[:, 2] = r * np.sin(a)
    return R[:, :5].copy()


def build_scene(t):
    ts = ST.theseus_state(t)
    ms = ST.mino_state(t)
    tp, flame_l, ball_l = FG.theseus(phase=ts["phase"], walk=ts["walk"], flutter=ts["flutter"], head_yaw=ts["head_yaw"])
    mp, eyes_l = FG.minotaur(phase=ms["phase"], walk=ms["walk"], breath=ms["breath"], head_yaw=ms["head_yaw"],
                     head_pitch=ms["head_pitch"])
    P = np.vstack([tp, mp])
    msc = FIG_SCALE * 1.12
    figs = np.array([fig_row(ts["pos"], ts["heading"], FIG_SCALE, 0, len(tp), (0, 1.1, 0), 1.25),
                     fig_row(ms["pos"], ms["heading"], msc, len(tp), len(P), (0, 1.55, 0.25), 1.75)])
    flame = local_to_world(flame_l, ts["pos"], ts["heading"], FIG_SCALE)
    ball = local_to_world(ball_l, ts["pos"], ts["heading"], FIG_SCALE)
    fl = ST.torch_flicker(t)
    # flame wobble (periodic)
    w = 2 * np.pi * t / T_LOOP
    flame_light = flame + np.array([0.012 * np.sin(w * 17), 0.03, 0.012 * np.cos(w * 23)])
    cw = 2 * np.pi * t / T_LOOP
    L = np.array([*MOON, 0.9, *flame_light, 2.4 * fl, 0.16, ms["eye"], 0.22, 3.4,
                  1.3 * np.cos(cw), 1.3 * np.sin(cw)])
    eyes = [local_to_world(e, ms["pos"], ms["heading"], msc) for e in eyes_l]
    return dict(ts=ts, ms=ms, P=P, figs=figs, flame=flame, ball=ball, L=L, rocks=rocks_at(t), msc=msc, fl=fl, eyes=eyes)


def render_view(sc, cam, W, H):
    out = [np.zeros((H, W)), np.zeros((H, W), np.int64), np.zeros((H, W)), np.zeros((H, W))]
    E.render(W, H, cam, ARC, RAD, NS_ARR, G, sc["figs"], sc["P"], sc["rocks"], sc["L"], *out)
    return out


def main_camera(t):
    return lookat(ST.camera_pos(t), ST.CAM_TARGET, 74.0, (0.0, -0.16))


def downsample(buf, ss, how="mean"):
    H, W = buf.shape
    b = buf.reshape(H // ss, ss, W // ss, ss)
    if how == "mean":
        return b.mean(axis=(1, 3))
    if how == "max":
        return b.max(axis=(1, 3))
    if how == "min":
        return b.min(axis=(1, 3))


def tone(lum, expo=1.0, gamma=0.8, black=0.035):
    v = 1.0 - np.exp(-np.maximum(lum - black, 0.0) * expo * 1.8)
    return np.clip(v / (1.0 - np.exp(-expo * 1.8)), 0, 1) ** gamma


def dither_levels(v, t, x0=0, y0=0, shimmer=0.05):
    """v in [0,1] per cell -> integer level 0..4 with ordered dither and a periodic shimmer"""
    h, w = v.shape
    yy, xx = np.mgrid[0:h, 0:w]
    thr = BAYER4[(yy + y0) % 4, (xx + x0) % 4]
    if shimmer > 0:
        sp = SHIM_PH[:h, :w]; sk = SHIM_K[:h, :w]; sa = SHIM_A[:h, :w]
        thr = thr + shimmer * sa * np.sin(2 * np.pi * sk * t / T_LOOP + sp)
    thr = np.clip(thr, 0.03, 0.97)
    x = v * 4.0
    base = np.floor(x)
    lv = base + (x - base > thr)
    return np.clip(lv, 0, 4).astype(np.int64)


def paint_cells(img, levels, pal_idx, cell, ox=0, oy=0, dot=None):
    """levels: (h,w) int 0..4; pal_idx: (h,w) palette id 0 stone 1 fig 2 red"""
    if dot is None:
        dot = cell - 1
    pals = np.stack([PAL_STONE, PAL_FIG, PAL_RED])
    cols = pals[pal_idx, levels]            # (h,w,3)
    h, w = levels.shape
    block = np.zeros((h, cell, w, cell, 3), np.uint8)
    block[:, :dot, :, :dot, :] = cols[:, None, :, None, :]
    block = block.reshape(h * cell, w * cell, 3)
    mask = np.repeat(np.repeat(levels > 0, cell, 0), cell, 1)
    sub = img[oy:oy + h * cell, ox:ox + w * cell]
    sub[mask] = block[mask]


# ----------------------------------------------------------------- starfield (static field, twinkling)
_srng = np.random.default_rng(3)
NSTAR = 1500
STAR_X = _srng.uniform(0, OW, NSTAR); STAR_Y = _srng.uniform(0, OH, NSTAR)
STAR_B = _srng.uniform(0.15, 1.0, NSTAR) ** 2.2
STAR_PH = _srng.uniform(0, 2 * np.pi, NSTAR); STAR_K = _srng.integers(1, 5, NSTAR)
TWINKLE = [(70, 120), (1015, 210), (980, 1080), (95, 990), (860, 60), (190, 1250), (900, 1290), (40, 640)]


def draw_stars(img, occ, t):
    """occ: boolean (OH,OW) mask of occupied (scene) pixels"""
    w = 2 * np.pi * t / T_LOOP
    b = STAR_B * (0.75 + 0.25 * np.sin(w * STAR_K + STAR_PH))
    xi = STAR_X.astype(int); yi = STAR_Y.astype(int)
    for i in range(NSTAR):
        x, y = xi[i], yi[i]
        if occ[y, x]:
            continue
        v = int(255 * b[i])
        c = (v, v, min(255, int(v * 1.0) + 8))
        img[y, x] = np.maximum(img[y, x], c)
        if STAR_B[i] > 0.75 and x + 1 < OW and y + 1 < OH:
            img[y, x + 1] = np.maximum(img[y, x + 1], c)
            img[y + 1, x] = np.maximum(img[y + 1, x], c)
            img[y + 1, x + 1] = np.maximum(img[y + 1, x + 1], c)
    for k, (x, y) in enumerate(TWINKLE):
        if occ[min(y, OH - 1), min(x, OW - 1)]:
            continue
        s = 0.55 + 0.45 * np.sin(w * (k % 3 + 1) + k * 1.7)
        L = int(6 + 10 * s)
        for d in range(-L, L + 1):
            a = (1 - abs(d) / (L + 1)) ** 2 * s
            v = np.array([235, 245, 255]) * a
            for (xx, yy) in ((x + d, y), (x, y + d)):
                if 0 <= xx < OW and 0 <= yy < OH:
                    img[yy, xx] = np.maximum(img[yy, xx], v.astype(np.uint8))
        img[y - 1:y + 2, x - 1:x + 2] = 255
