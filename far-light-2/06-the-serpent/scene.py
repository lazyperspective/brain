"""The painted picture for 06-the-serpent, as cobalt pigment density.

static_layer()          -> sky, clouds, dyke, polder, village, windmill bodies, figure, foreground
dynamic_layer(t)        -> serpent, sea waves, windmill sails, gulls (+ occlusion mask for the static layer)
"""
import numpy as np
from brush import *

TAU = 2 * np.pi
HORIZON = 1040.0


def dyke_y(x):
    x = np.asarray(x, np.float64)
    return 1300 - 0.05 * x + 3 * np.sin(x / 90.0)


def foot_y(x):
    x = np.asarray(x, np.float64)
    return dyke_y(x) + 78 - 0.03 * x


FIGURE = (705.0, float(dyke_y(705.0)))

# windmills: (x, base_y, body_h, sail_r, phase)
MILLS = [(860.0, 1600.0, 170.0, 118.0, 0.00),
         (600.0, 1462.0, 84.0, 58.0, 0.31),
         (440.0, 1414.0, 56.0, 38.0, 0.62),
         (330.0, 1390.0, 38.0, 26.0, 0.17)]


# ================================================================ helpers
def hatch_lines(C, y0, y1, x0, x1, spacing, dens, width, seed, wav=2.0, gap=0.25, jitter=0.4, mask=None,
                lenrange=(60, 260), angle=0.0):
    """rows of long horizontal strokes, broken into pieces like a painter's sky."""
    r = rng(seed)
    y = y0
    while y < y1:
        x = x0 - r.uniform(0, 80)
        while x < x1:
            L = r.uniform(*lenrange)
            if r.random() > gap:
                xs = np.linspace(x, x + L, max(int(L / 6), 3))
                ys = y + wav * np.sin(xs / r.uniform(30, 70) + r.uniform(0, 6)) + (xs - x) * angle
                ok = True
                if mask is not None:
                    xi = np.clip(xs.astype(int), 0, W - 1)
                    yi = np.clip(ys.astype(int), 0, H - 1)
                    ok = mask[yi, xi].mean() > 0.5
                if ok:
                    C.stroke(np.stack([xs, ys], -1), width * r.uniform(0.7, 1.2), dens * r.uniform(0.75, 1.15),
                             seed=int(r.integers(1 << 30)), dry=0.5, taper=(0.2, 0.3))
            x += L + r.uniform(8, 40)
        y += spacing * r.uniform(1 - jitter, 1 + jitter)


def cloud(C, cx, cy, w, h, seed, dens=0.5):
    """a Delft cloud: billows drawn with a loose brush on the lit side, washed underside, flat base strokes."""
    r = rng(seed)
    nb = int(w / 55) + 3
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    M = np.zeros((H, W), np.float32)
    base_y = cy + h * 0.3
    bumps = []
    for k in range(nb):
        f = (k + 0.5) / nb
        x = cx - w / 2 + f * w + r.uniform(-12, 12)
        e = np.sin(np.pi * f)
        rad = h * (0.28 + 0.5 * e) * r.uniform(0.8, 1.15)
        by = base_y - rad * 0.9 - h * 0.25 * e
        bumps.append((x, by, rad))
        # second tier of smaller billows on top
        if 0.2 < f < 0.85 and r.random() < 0.7:
            rad2 = rad * r.uniform(0.5, 0.7)
            bumps.append((x + r.uniform(-15, 15), by - rad * 0.75, rad2))
    for (bx, by, br) in bumps:
        M = np.maximum(M, smoothstep(1.0, 0.94, np.hypot((xx - bx) / br, (yy - by) / (br * 0.8))))
    M *= smoothstep(base_y + 2, base_y - 3, yy)
    # lit edges: arcs on the upper-left of each billow, broken
    for k, (bx, by, br) in enumerate(bumps):
        a0 = r.uniform(1.0, 1.15) * np.pi
        a1 = r.uniform(1.55, 1.85) * np.pi
        th = np.linspace(a0, a1, 16)
        seg = np.stack([bx + br * np.cos(th), by + br * 0.8 * np.sin(th)], -1)
        C.stroke(seg, r.uniform(1.5, 2.6), dens * r.uniform(0.6, 0.95), seed=seed * 31 + k, dry=0.6,
                 taper=(0.3, 0.5), wobble=0.5)
    # shadowed lower halves of the billows
    sh = np.zeros((H, W), np.float32)
    for (bx, by, br) in bumps:
        d = np.hypot((xx - bx) / br, (yy - by) / (br * 0.8))
        sh = np.maximum(sh, smoothstep(1.0, 0.92, d) * smoothstep(-0.2, 0.6, (yy - by) / br + (xx - bx) / br * 0.4))
    sh *= M
    C.wash(sh, dens * 0.55, seed=seed + 5, angle=0.0, pool=0.5, streak=0.45)
    C.wash(M, dens * 0.12, seed=seed + 6, angle=0.0, pool=0.3, streak=0.3)
    # flat base strokes
    for k in range(3):
        yb = base_y - k * 7
        xa = cx - w / 2 * r.uniform(0.5, 0.9)
        xb = cx + w / 2 * r.uniform(0.5, 0.9)
        xs = np.linspace(xa, xb, 30)
        C.stroke(np.stack([xs, yb + 1.5 * np.sin(xs / 40 + k)], -1), 3.0 - k * 0.7, dens * (0.9 - 0.2 * k),
                 seed=seed * 7 + k, dry=0.6, taper=(0.3, 0.4), wobble=0.6)
    return M


def scribble_tree(C, x, y, rad, seed, dens=0.7):
    """a little tree: clusters of short curved foliage strokes over a darker wash, and a trunk."""
    r = rng(seed)
    yy, xx = np.ogrid[0:H, 0:W]
    cy = y - rad * 1.1
    m = (((xx - x) / (rad * 1.05)) ** 2 + ((yy - cy) / (rad * 0.95)) ** 2 < 1).astype(np.float32)
    lower = m * (yy > cy - rad * 0.2)
    C.wash(m, dens * 0.22, seed=seed + 1, pool=0.15)
    C.wash(lower, dens * 0.3, seed=seed + 3, pool=0.15)
    for k in range(int(6 + rad * 0.9)):
        a = r.uniform(0, TAU)
        rr = rad * np.sqrt(r.random()) * 0.85
        px, py = x + rr * np.cos(a), cy + rr * np.sin(a) * 0.9
        th = np.linspace(np.pi * 1.1, np.pi * 1.9, 6)
        sz = rad * r.uniform(0.25, 0.4)
        C.stroke(np.stack([px + sz * np.cos(th), py + sz * 0.8 * np.sin(th)], -1), max(1.0, rad * 0.1), dens,
                 seed=seed + 10 + k, dry=0.4, taper=(0.2, 0.3), press=0.0)
    C.stroke([(x, cy + rad * 0.5), (x + 0.5, y)], max(1.2, rad * 0.16), dens, seed=seed + 2, dry=0.2)


# ================================================================ static
def windmill_body(C, x, by, bh, sr, seed):
    r = rng(seed)
    s = bh / 235.0
    top_w, bot_w = 34 * s, 74 * s
    ty = by - bh
    L = [(x - bot_w / 2, by), (x - top_w / 2, ty)]
    R = [(x + bot_w / 2, by), (x + top_w / 2, ty)]
    lw = max(1.3, 3.4 * s)
    C.stroke(L, lw, 0.95, seed=seed, dry=0.2, taper=(0.05, 0.05), wobble=0.5 * s)
    C.stroke(R, lw, 0.95, seed=seed + 1, dry=0.2, taper=(0.05, 0.05), wobble=0.5 * s)
    # shaded right half (light from the left)
    poly = [(x + 2 * s, by), (x + bot_w / 2, by), (x + top_w / 2, ty), (x + 1 * s, ty)]
    C.wash(poly, 0.42, seed=seed + 2, angle=1.4, pool=0.5)
    poly2 = [(x - bot_w / 2, by), (x + bot_w / 2, by), (x + top_w / 2, ty), (x - top_w / 2, ty)]
    C.wash(poly2, 0.13, seed=seed + 3, angle=1.5, pool=0.6)
    # vertical planking strokes on the shaded side
    for k in range(int(5 * s) + 2):
        f = (k + 0.5) / (int(5 * s) + 2)
        xa = x + f * bot_w / 2
        xb = x + f * top_w / 2
        C.stroke([(xa, by - 4 * s), (xb, ty + 6 * s)], max(0.8, 1.6 * s), 0.55, seed=seed + 10 + k, dry=0.6)
    # cap
    cap = [(x - top_w / 2 - 8 * s, ty), (x + top_w / 2 + 8 * s, ty), (x + 10 * s, ty - 30 * s), (x - 14 * s, ty - 28 * s)]
    C.wash(cap, 0.5, seed=seed + 4, pool=0.5, angle=0.3)
    C.stroke([cap[0], cap[3], cap[2], cap[1]], lw * 0.9, 0.95, seed=seed + 5, dry=0.2, taper=(0.05, 0.05))
    # gallery (stage) around the middle
    gy = by - bh * 0.42
    gw = (bot_w + (top_w - bot_w) * 0.42) / 2 + 20 * s
    C.stroke([(x - gw, gy), (x + gw, gy)], lw * 1.1, 0.95, seed=seed + 6, taper=(0.02, 0.02))
    C.stroke([(x - gw, gy + 9 * s), (x + gw, gy + 9 * s)], lw * 0.6, 0.7, seed=seed + 7, taper=(0.02, 0.02))
    for k in range(9):
        xx = x - gw + k * 2 * gw / 8
        C.stroke([(xx, gy), (xx + 1 * s, gy + 9 * s)], max(0.8, 1.3 * s), 0.8, seed=seed + 20 + k, taper=(0, 0))
    # door and a window
    C.wash([(x - 7 * s, by), (x + 7 * s, by), (x + 7 * s, by - 26 * s), (x - 7 * s, by - 26 * s)], 0.8, seed=seed + 8)
    C.wash([(x - 4 * s, ty + 40 * s), (x + 4 * s, ty + 40 * s), (x + 4 * s, ty + 52 * s), (x - 4 * s, ty + 52 * s)],
           0.8, seed=seed + 9)
    # mound / ground at the foot
    xs = np.linspace(x - bot_w * 1.4, x + bot_w * 1.6, 20)
    C.stroke(np.stack([xs, by + 2 + 3 * np.sin(xs / 13)], -1), lw, 0.85, seed=seed + 11, dry=0.5)
    return (x, ty - 12 * s)  # hub position


def figure(C, x, y, seed=700):
    """a lone figure in a wide hat and long coat, seen from behind, on the dyke."""
    s = 1.0
    hat_y = y - 47
    # coat (washed dark) and legs
    coat = [(x - 6, y - 37), (x + 6, y - 37), (x + 9, y - 9), (x - 8, y - 9)]
    C.wash(coat, 0.78, seed=seed, pool=0.4)
    C.stroke([(x - 6, y - 37), (x - 8, y - 9)], 1.4, 0.95, seed=seed + 1, taper=(0, 0))
    C.stroke([(x + 6, y - 37), (x + 9, y - 9)], 1.4, 0.95, seed=seed + 2, taper=(0, 0))
    C.stroke([(x - 3, y - 9), (x - 3.5, y)], 2.0, 0.95, seed=seed + 3, taper=(0, 0.2))
    C.stroke([(x + 3, y - 9), (x + 4, y)], 2.0, 0.95, seed=seed + 4, taper=(0, 0.2))
    # head and wide-brimmed hat
    yy, xx = np.ogrid[0:H, 0:W]
    head = (((xx - x) ** 2 + (yy - (y - 41)) ** 2) < 4.2 ** 2).astype(np.float32)
    C.wash(head, 0.6, seed=seed + 5, pool=0.2)
    brim = np.linspace(x - 15, x + 15, 20)
    C.stroke(np.stack([brim, hat_y + 0.012 * (brim - x) ** 2 * -1 + 1.5], -1), 2.6, 1.0, seed=seed + 6, taper=(0.15, 0.15))
    crown = [(x - 6, hat_y), (x - 5, hat_y - 7), (x + 5, hat_y - 7), (x + 6, hat_y)]
    C.wash(crown, 0.9, seed=seed + 7)
    # staff
    C.stroke([(x + 11, y - 30), (x + 14, y + 1)], 1.2, 0.9, seed=seed + 8, taper=(0, 0))
    C.stroke([(x + 9, y - 30), (x + 11, y - 30)], 1.2, 0.8, seed=seed + 9, taper=(0, 0))


def static_layer():
    C = Canvas()
    r = rng(100)
    yy = np.arange(H, dtype=np.float32)[:, None] * np.ones((1, W), np.float32)
    xx = np.arange(W, dtype=np.float32)[None, :] * np.ones((H, 1), np.float32)

    # ---------------- sky: graded streaky wash, loose horizontal strokes, clouds left white
    cm1 = cloud(C, 820, 300, 440, 170, 11, dens=0.6)
    cm2 = cloud(C, 130, 850, 300, 110, 12, dens=0.5)
    cm3 = cloud(C, 700, 820, 220, 70, 13, dens=0.45)
    cm4 = cloud(C, 260, 190, 240, 90, 14, dens=0.5)
    clouds = np.clip(cm1 + cm2 + cm3 + cm4, 0, 1)
    clouds = ndimage.binary_dilation(clouds > 0.3, iterations=5).astype(np.float32)
    skymask = (yy < HORIZON - 12).astype(np.float32) * (1 - clouds)
    C.wash(skymask * smoothstep(700, 0, yy) ** 1.5, 0.22, seed=204, angle=0.0, pool=0.0, streak=0.7, edge_soft=2.0)
    hatch_lines(C, 4, 180, -20, W + 20, 13, 0.44, 3.2, 201, wav=2.5, gap=0.3, mask=skymask, lenrange=(50, 220))
    hatch_lines(C, 180, 520, -20, W + 20, 19, 0.4, 2.6, 202, wav=3.0, gap=0.5, mask=skymask, lenrange=(40, 180))
    hatch_lines(C, 520, 980, -20, W + 20, 30, 0.3, 2.0, 203, wav=2.5, gap=0.7, mask=skymask, lenrange=(30, 120))
    C.wash(((yy > HORIZON - 40) & (yy < HORIZON)).astype(np.float32) * (1 - clouds) * smoothstep(HORIZON - 40, HORIZON, yy),
           0.14, seed=205, pool=0.0, streak=0.6)

    # ---------------- horizon: distant coast line and ships
    xs = np.linspace(-10, W + 10, 120)
    C.stroke(np.stack([xs, HORIZON + 0.6 * np.sin(xs / 37)], -1), 1.8, 0.75, seed=301, dry=0.3, taper=(0, 0))
    hatch_lines(C, HORIZON + 3, HORIZON + 22, -20, W + 20, 4.0, 0.7, 2.2, 306, wav=0.4, gap=0.2,
                lenrange=(30, 140))
    # a far dune coast on the right edge
    xs = np.linspace(960, 1090, 30)
    C.stroke(np.stack([xs, HORIZON - 6 + 5 * np.sin((xs - 960) / 130 * np.pi)], -1), 1.6, 0.6, seed=302)
    # a tiny ship far out to the left
    sx, sy = 120.0, HORIZON - 2
    C.stroke([(sx - 14, sy), (sx + 14, sy), (sx + 10, sy + 5), (sx - 10, sy + 5), (sx - 14, sy)], 1.4, 0.85, seed=303, taper=(0, 0))
    C.stroke([(sx, sy), (sx, sy - 34)], 1.2, 0.85, seed=304, taper=(0, 0))
    C.wash([(sx + 1, sy - 32), (sx + 13, sy - 10), (sx + 1, sy - 8)], 0.45, seed=305)
    C.wash([(sx - 1, sy - 28), (sx - 11, sy - 8), (sx - 1, sy - 7)], 0.3, seed=306)

    # ---------------- the dyke
    xs = np.linspace(-10, W + 10, 160)
    dy = dyke_y(xs)
    C.stroke(np.stack([xs, dy], -1), 3.4, 0.95, seed=401, dry=0.2, taper=(0, 0), wobble=0.6)
    C.stroke(np.stack([xs, dy + 6], -1), 1.6, 0.6, seed=402, dry=0.6, taper=(0, 0), wobble=0.5)
    fy = foot_y(xs)
    C.stroke(np.stack([xs, fy], -1), 2.4, 0.8, seed=403, dry=0.4, taper=(0, 0), wobble=0.8)
    # land-side slope: wash shading plus diagonal grass hatching
    slope = ((yy > dyke_y(xx) + 4) & (yy < foot_y(xx))).astype(np.float32)
    C.wash(slope, 0.2, seed=404, angle=0.3, pool=0.3, streak=0.5)
    rr = rng(405)
    for k in range(260):
        x = rr.uniform(-10, W + 10)
        y0 = dyke_y(x) + 8
        y1 = foot_y(x) - 2
        y = rr.uniform(y0, y1)
        L = rr.uniform(8, 18)
        C.stroke([(x, y), (x + L * 0.5, y + L * 0.3)], rr.uniform(1.0, 1.8), rr.uniform(0.35, 0.65),
                 seed=int(rr.integers(1 << 30)), dry=0.5, taper=(0.1, 0.5))
    # fence posts and a rail along the crest
    for k, x in enumerate(np.arange(30, W, 62)):
        if abs(x - FIGURE[0]) < 30:
            continue
        y = dyke_y(x)
        C.stroke([(x, y), (x + 0.5, y - 13)], 2.0, 0.9, seed=420 + k, taper=(0, 0.1))
    xs = np.linspace(-10, W + 10, 120)
    C.stroke(np.stack([xs, dyke_y(xs) - 9], -1), 1.0, 0.55, seed=419, dry=0.8, taper=(0, 0))
    # stone revetment where the sea meets the dyke (small dashes)
    for k in range(120):
        x = rr.uniform(-5, W + 5)
        y = dyke_y(x) - rr.uniform(1.5, 4.5)
        C.stroke([(x, y), (x + rr.uniform(4, 8), y)], 1.4, 0.65, seed=500 + k, taper=(0.2, 0.2))

    # ---------------- polder: light streaky washes, short field strokes, a few wobbly ditches
    fields = (yy > foot_y(xx) + 2).astype(np.float32) * (yy < 1780)
    C.wash(fields * smoothstep(1340, 1700, yy), 0.13, seed=610, angle=-0.05, pool=0.0, streak=0.8, edge_soft=3)
    rr2 = rng(611)
    for k in range(9):
        y0 = 1395 + k * 38 + rr2.uniform(-8, 8)
        xa = rr2.uniform(-40, 700)
        xb = xa + rr2.uniform(90, 260)
        xs = np.linspace(xa, xb, 50)
        ys = y0 - 0.06 * (xs - 540) + 1.5 * np.sin(xs / 50 + k)
        ok = ys > foot_y(xs) + 8
        if ok.sum() > 3:
            C.stroke(np.stack([xs[ok], ys[ok]], -1), 1.2 + 0.25 * k, 0.55 + 0.03 * k, seed=612 + k, dry=0.6,
                     taper=(0.2, 0.4), wobble=1.2)
    hatch_lines(C, 1380, 1730, -20, W + 20, 15, 0.42, 1.6, 640, wav=1.0, gap=0.6, mask=fields,
                lenrange=(8, 34), angle=-0.06)
    # organic bands of washed meadow, receding toward the right
    bands = [(1395, 1450, 0.10, 1), (1450, 1525, 0.24, 2), (1525, 1600, 0.08, 3), (1600, 1690, 0.2, 4),
             (1690, 1745, 0.34, 5)]
    for (ya, yb, d, k) in bands:
        top = ya + 3.5 * np.sin(xx / (90 + 13 * k) + k) + 1.5 * np.sin(xx / 31.0 + 2 * k) - 0.07 * (xx - 540)
        bot = yb + 3.5 * np.sin(xx / (80 + 11 * k) + 2 * k) + 1.5 * np.sin(xx / 27.0 + k) - 0.07 * (xx - 540)
        band = ((yy > top) & (yy < bot)).astype(np.float32) * fields
        C.wash(band, d, seed=670 + k, angle=-0.07, pool=0.45, streak=0.6, edge_soft=0.8)
        xs_ = np.linspace(-10, W + 10, 90)
        tb = ya + 3.5 * np.sin(xs_ / (90 + 13 * k) + k) + 1.5 * np.sin(xs_ / 31.0 + 2 * k) - 0.07 * (xs_ - 540)
        ok = tb > foot_y(xs_) + 6
        if ok.sum() > 3 and d > 0.15:
            C.stroke(np.stack([xs_[ok], tb[ok]], -1), 1.4, 0.6, seed=690 + k, dry=0.7, taper=(0.1, 0.3), wobble=0.8)
    # ---------------- a farmstead on the left with its trees and a hay barn
    fx, fy = 175.0, 1560.0
    # farmhouse: gable end facing us, long roof behind
    C.wash([(fx - 40, fy), (fx + 10, fy), (fx + 10, fy - 30), (fx - 40, fy - 30)], 0.16, seed=680)
    C.wash([(fx + 10, fy), (fx + 90, fy), (fx + 90, fy - 26), (fx + 10, fy - 30)], 0.34, seed=681, angle=1.5)
    C.wash([(fx - 46, fy - 30), (fx - 15, fy - 72), (fx + 16, fy - 30)], 0.55, seed=682, angle=0.9)
    C.wash([(fx - 15, fy - 72), (fx + 80, fy - 66), (fx + 96, fy - 26), (fx + 16, fy - 30)], 0.7, seed=683, angle=0.4)
    C.stroke([(fx - 40, fy), (fx - 40, fy - 30), (fx - 15, fy - 72), (fx + 10, fy - 30), (fx + 10, fy)], 2.0, 0.95, seed=684, taper=(0, 0))
    C.stroke([(fx - 15, fy - 72), (fx + 80, fy - 66), (fx + 96, fy - 26)], 2.0, 0.95, seed=685, taper=(0, 0))
    C.stroke([(fx + 10, fy), (fx + 92, fy)], 1.8, 0.9, seed=686, taper=(0, 0))
    for k in range(5):
        C.stroke([(fx - 8 + k * 22, fy - 62 + k * 1.2), (fx + 2 + k * 22, fy - 31)], 1.0, 0.7, seed=687 + k, taper=(0.1, 0.1))
    C.wash([(fx - 30, fy - 8), (fx - 20, fy - 8), (fx - 20, fy - 22), (fx - 30, fy - 22)], 0.85, seed=693)
    C.wash([(fx - 6, fy), (fx + 2, fy), (fx + 2, fy - 18), (fx - 6, fy - 18)], 0.85, seed=694)
    C.stroke([(fx + 60, fy - 66), (fx + 60, fy - 82)], 4.0, 0.95, seed=695, taper=(0, 0))
    # hay barn: roof on four poles over a stack
    hx = fx + 150
    C.wash([(hx - 26, fy - 50), (hx + 26, fy - 50), (hx, fy - 70)], 0.65, seed=696)
    C.stroke([(hx - 28, fy - 50), (hx, fy - 70), (hx + 28, fy - 50), (hx - 28, fy - 50)], 1.6, 0.95, seed=697, taper=(0, 0))
    for px in (hx - 22, hx + 22):
        C.stroke([(px, fy - 50), (px, fy - 2)], 1.4, 0.9, seed=698 + int(px), taper=(0, 0))
    C.wash([(hx - 20, fy - 2), (hx + 20, fy - 2), (hx + 18, fy - 24), (hx, fy - 34), (hx - 18, fy - 24)], 0.3, seed=699)
    for k in range(5):
        C.stroke([(hx - 16 + k * 8, fy - 4), (hx - 12 + k * 6, fy - 26)], 1.0, 0.6, seed=700 + k, taper=(0.1, 0.3))
    for k, (tx, ts) in enumerate([(fx - 75, 26), (fx - 55, 20), (fx + 110, 22), (fx + 205, 17), (fx + 240, 13)]):
        scribble_tree(C, tx, fy + 2, ts, 1100 + k, dens=0.75)
    C.stroke([(fx - 110, fy + 2), (fx + 280, fy + 2)], 2.0, 0.85, seed=1120, taper=(0.1, 0.3), wobble=1.0)
    # the lane from the farm toward the dyke
    lane = catmull(np.array([(fx + 60, fy + 4), (fx + 180, fy - 40), (fx + 330, fy - 90), (fx + 420, fy - 130)]), 40)
    C.stroke(lane, 1.6, 0.6, seed=1121, dry=0.6, taper=(0.1, 0.5), wobble=1.0)
    C.stroke(lane + np.array((14, 6)), 1.6, 0.6, seed=1122, dry=0.6, taper=(0.1, 0.5), wobble=1.0)
    # a row of trees along a ditch running into the distance
    for k in range(6):
        f = k / 5.0
        px = 545 + f * 250
        py = 1690 - f * 222
        sc = 1.0 - 0.72 * f
        scribble_tree(C, px, py, 30 * sc, 1130 + k, dens=0.8)
    dx = catmull(np.array([(470, 1712), (600, 1630), (720, 1530), (800, 1462)]), 40)
    C.stroke(dx, np.linspace(3.0, 1.0, len(dx)), 0.8, seed=1210, taper=(0, 0.4), wobble=1.5)
    C.stroke(dx + np.array((22, 4)), np.linspace(2.0, 0.8, len(dx)), 0.6, seed=1211, taper=(0, 0.4), wobble=1.5)
    # grazing cows (tiny) and a hay rick
    for k, (cx_c, cy_c) in enumerate([(470, 1500), (500, 1508), (700, 1470)]):
        C.wash([(cx_c - 7, cy_c - 5), (cx_c + 7, cy_c - 5), (cx_c + 7, cy_c), (cx_c - 7, cy_c)], 0.75, seed=650 + k)
        C.stroke([(cx_c - 5, cy_c), (cx_c - 5, cy_c + 4)], 1.0, 0.8, seed=655 + k, taper=(0, 0))
        C.stroke([(cx_c + 5, cy_c), (cx_c + 5, cy_c + 4)], 1.0, 0.8, seed=658 + k, taper=(0, 0))
        C.stroke([(cx_c + 7, cy_c - 5), (cx_c + 10, cy_c - 7)], 2.0, 0.8, seed=661 + k, taper=(0, 0))
    # the village by the dyke on the left: houses, church with spire
    vx, vy = 130.0, float(foot_y(130.0)) + 14
    roofs = [(-60, 18, 22), (-30, 14, 16), (45, 20, 18), (75, 13, 14)]
    for k, (dx, hw, hh) in enumerate(roofs):
        x = vx + dx
        C.wash([(x - hw, vy), (x + hw, vy), (x + hw, vy - hh), (x - hw, vy - hh)], 0.22, seed=700 + k)
        C.wash([(x - hw - 3, vy - hh), (x + hw + 3, vy - hh), (x, vy - hh - hw * 0.9)], 0.75, seed=710 + k)
        C.stroke([(x - hw, vy), (x - hw, vy - hh), (x, vy - hh - hw * 0.9), (x + hw, vy - hh), (x + hw, vy)],
                 1.4, 0.9, seed=720 + k, taper=(0, 0))
        C.stroke([(x - 2, vy - hh * 0.5), (x + 2, vy - hh * 0.5)], 2.5, 0.8, seed=730 + k, taper=(0, 0))
    # church: nave + tower + spire
    cx_ = vx + 8
    C.wash([(cx_ - 26, vy), (cx_ + 14, vy), (cx_ + 14, vy - 24), (cx_ - 26, vy - 24)], 0.25, seed=740)
    C.wash([(cx_ - 30, vy - 24), (cx_ + 16, vy - 24), (cx_ + 8, vy - 36), (cx_ - 22, vy - 36)], 0.7, seed=741)
    C.wash([(cx_ + 14, vy), (cx_ + 30, vy), (cx_ + 30, vy - 52), (cx_ + 14, vy - 52)], 0.35, seed=742)
    C.wash([(cx_ + 12, vy - 52), (cx_ + 32, vy - 52), (cx_ + 22, vy - 96)], 0.8, seed=743)
    C.stroke([(cx_ + 14, vy), (cx_ + 14, vy - 52), (cx_ + 22, vy - 96), (cx_ + 30, vy - 52), (cx_ + 30, vy)],
             1.6, 0.95, seed=744, taper=(0, 0))
    C.stroke([(cx_ + 22, vy - 96), (cx_ + 22, vy - 106)], 1.2, 0.9, seed=745, taper=(0, 0))
    C.stroke([(cx_ + 18, vy - 102), (cx_ + 26, vy - 102)], 1.2, 0.9, seed=746, taper=(0, 0))
    C.stroke([(cx_ - 26, vy), (cx_ - 26, vy - 24), (cx_ - 22, vy - 36), (cx_ + 8, vy - 36), (cx_ + 14, vy - 24)],
             1.4, 0.9, seed=747, taper=(0, 0))
    C.stroke([(cx_ + 20, vy - 38), (cx_ + 20, vy - 30), (cx_ + 24, vy - 30), (cx_ + 24, vy - 38)], 1.3, 0.9, seed=748, taper=(0, 0))
    for k, (tx, ts) in enumerate([(vx - 95, 16), (vx - 75, 12), (vx + 110, 14), (vx + 130, 18), (vx + 150, 11),
                                  (505, 13), (690, 12), (995, 13), (1030, 16)]):
        ty = float(foot_y(tx)) + 10 if tx < 300 else float(foot_y(tx)) + 22
        scribble_tree(C, tx, ty, ts, 760 + k, dens=0.7)

    # ---------------- windmill bodies (sails are animated)
    hubs = []
    for k, (x, by, bh, sr, ph) in enumerate(MILLS):
        hubs.append(windmill_body(C, x, by, bh, sr, 800 + 40 * k))

    # ---------------- the lone figure on the dyke
    figure(C, FIGURE[0], FIGURE[1])

    # ---------------- foreground: a ditch with reeds and a grassy bank (bold strokes)
    rr = rng(903)
    bank_y = lambda x: 1790 + 25 * np.sin(np.asarray(x) / 170.0 + 0.8) + 0.05 * np.asarray(x)
    ditch_top = lambda x: 1735 + 8 * np.sin(np.asarray(x) / 120.0) - 0.02 * np.asarray(x)
    xs = np.linspace(-10, W + 10, 120)
    C.stroke(np.stack([xs, ditch_top(xs)], -1), 2.4, 0.9, seed=901, taper=(0, 0), wobble=1.0)
    water = ((yy > ditch_top(xx)) & (yy < bank_y(xx))).astype(np.float32)
    hatch_lines(C, 1740, 1830, -20, W + 20, 7.0, 0.6, 1.8, 900, wav=0.6, gap=0.6, mask=water, lenrange=(10, 45))
    C.wash(water * smoothstep(1735, 1800, yy), 0.12, seed=904, streak=0.8, pool=0.0)
    # reflections of the reeds
    bank = (yy > bank_y(xx)).astype(np.float32)
    C.wash(bank, 0.38, seed=902, angle=1.3, pool=0.5, streak=0.5)
    C.stroke(np.stack([xs, bank_y(xs)], -1), 3.2, 1.0, seed=905, taper=(0, 0), wobble=1.0)
    for k in range(260):
        x = rr.uniform(-10, W + 10)
        y = rr.uniform(bank_y(x) + 6, H + 10)
        L = rr.uniform(18, 55)
        a = rr.normal(0.05, 0.3)
        pts = np.array([(x, y), (x + L * np.sin(a) * 0.5, y - L * 0.5), (x + L * np.sin(a) * 1.2, y - L)])
        C.stroke(catmull(pts, 12), rr.uniform(1.8, 3.6), rr.uniform(0.7, 1.0), seed=int(rr.integers(1 << 30)),
                 dry=0.4, taper=(0.05, 0.75))
    # reeds and bulrushes standing in the ditch, left and right
    for k in range(26):
        x = rr.uniform(-20, 230) if k < 15 else rr.uniform(920, 1100)
        y = bank_y(x) + rr.uniform(-6, 10)
        L = rr.uniform(110, 260)
        a = rr.normal(0.10, 0.28)
        bend = rr.normal(0, 0.2)
        pts = np.array([(x, y), (x + L * a * 0.4, y - L * 0.5), (x + L * (a * 1.2 + bend), y - L)])
        C.stroke(catmull(pts, 16), rr.uniform(3.0, 5.0), 0.95, seed=950 + k, dry=0.3, taper=(0.02, 0.8))
        if k % 3 == 0:
            hx, hy = x + L * a * 1.3, y - L * 0.9
            C.stroke([(hx, hy - 12), (hx + 1, hy + 12)], 6.5, 1.0, seed=990 + k, taper=(0.3, 0.3))
        if k % 2 == 0:
            # long arching leaf
            p = np.array([(x, y), (x + 25 * np.sign(a + 0.01), y - L * 0.4), (x + 60 * np.sign(a + 0.01), y - L * 0.35)])
            C.stroke(catmull(p, 14), 2.6, 0.9, seed=1010 + k, taper=(0.05, 0.8))
        # broken reflection in the ditch
        C.stroke([(x - 4, y + 10), (x + 6, y + 10)], 1.6, 0.6, seed=1030 + k, taper=(0.2, 0.2))
    return C.D, hubs


# ================================================================ dynamic
def sails(C, hub, sr, ang, seed, s):
    hx, hy = hub
    for k in range(4):
        a = ang + k * TAU / 4
        d = np.array([np.cos(a), np.sin(a)])
        nrm = np.array([-d[1], d[0]])
        p0 = np.array(hub) + d * sr * 0.12
        p1 = np.array(hub) + d * sr
        # the stock (spar)
        C.stroke([p0 - d * sr * 0.12, p1], max(1.2, 3.2 * s), 0.95, seed=seed, taper=(0, 0.1))
        # the lattice frame on one side of the spar
        w = sr * 0.2
        a0 = p0 + d * sr * 0.08
        q0 = a0 + nrm * w
        q1 = p1 + nrm * w
        C.stroke([a0, q0, q1, p1], max(0.8, 1.8 * s), 0.85, seed=seed + 10, taper=(0, 0))
        nb = int(7 * max(s, 0.35)) + 2
        for j in range(nb):
            f = (j + 0.5) / nb
            pa = a0 + (p1 - a0) * f
            C.stroke([pa, pa + nrm * w], max(0.6, 1.2 * s), 0.7, seed=seed + 20 + j, taper=(0, 0))
        C.stroke([a0 + nrm * w * 0.5, p1 + nrm * w * 0.5], max(0.5, 1.0 * s), 0.55, seed=seed + 60, taper=(0, 0))
    C.stroke([(hx - 3 * s, hy), (hx + 3 * s, hy)], max(2, 6 * s), 1.0, seed=seed + 99, taper=(0, 0))


def tube(C, c, w, seed, dens=1.0, scales=True, crest=True, under=None, occ=None, light=1.0, ref_len=None):
    """paint a serpent body along centreline c (n,2) with width w (n,)."""
    n = len(c)
    t = np.gradient(c, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    nrm = np.stack([-t[:, 1], t[:, 0]], -1)
    # make the "top" edge the one facing up (smaller y)
    if np.mean(nrm[:, 1] - 0.3 * nrm[:, 0]) > 0:
        nrm = -nrm
    top = c + nrm * (w / 2)[:, None]
    bot = c - nrm * (w / 2)[:, None]
    poly = np.vstack([top, bot[::-1]])
    M = poly_mask(poly)
    if under is not None:
        M = M * under
    if occ is not None:
        occ[:] = np.maximum(occ, M)
    # body washes: light overall, dark on the lower/shadow half
    C.wash(M, 0.16 * dens, seed=seed, angle=0.0, pool=0.4, streak=0.3)
    mid = c - nrm * (w * 0.05)[:, None]
    shade = poly_mask(np.vstack([mid, bot[::-1]]))
    if under is not None:
        shade *= under
    C.wash(shade, 0.40 * dens, seed=seed + 1, angle=0.4, pool=0.6, streak=0.4)

    def clipped_stroke(pts, width, d, sd, **kw):
        if under is None:
            C.stroke(pts, width, d, seed=sd, **kw)
            return
        xi = np.clip(pts[:, 0].astype(int), 0, W - 1)
        yi = np.clip(pts[:, 1].astype(int), 0, H - 1)
        ok = under[yi, xi] > 0.5
        # split into runs
        idx = np.nonzero(ok)[0]
        if len(idx) < 2:
            return
        runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
        for rr_ in runs:
            if len(rr_) >= 2:
                C.stroke(pts[rr_], width if np.ndim(width) == 0 else width[rr_], d, seed=sd + int(rr_[0]), **kw)

    ow = np.clip(w * 0.06, 1.4, 4.0)
    clipped_stroke(top, ow * 0.85, 0.95 * dens, seed + 2, dry=0.3, taper=(0.02, 0.02), wobble=0.5)
    clipped_stroke(bot, ow * 1.1, 1.0 * dens, seed + 3, dry=0.2, taper=(0.02, 0.02), wobble=0.5)
    # belly line
    bl = c - nrm * (w * 0.30)[:, None]
    clipped_stroke(bl, ow * 0.5, 0.6 * dens, seed + 4, dry=0.6, taper=(0.1, 0.1))
    r = rng(seed + 5)
    seg = np.hypot(*np.diff(c, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    RL = ref_len if ref_len is not None else s[-1]

    def stations(step, start):
        # marks are fixed to the body: spaced on the rest length, stretched with the body
        k = np.arange(start * step, RL, step)
        return k / RL * s[-1]
    # belly plates: short transverse strokes across the underside
    pstep = max(np.median(w) * 0.26, 5)
    for sv in stations(pstep, 0.5):
        i = np.searchsorted(s, sv)
        if i >= n:
            break
        a_ = bot[i] + nrm[i] * w[i] * 0.04
        b_ = c[i] - nrm[i] * w[i] * 0.30
        mid_ = (a_ + b_) / 2 + t[i] * w[i] * 0.05
        pts = np.array([a_, mid_, b_])
        sd_p = int(r.integers(1 << 30))
        if under is not None and under[int(np.clip(mid_[1], 0, H - 1)), int(np.clip(mid_[0], 0, W - 1))] < 0.5:
            continue
        C.stroke(pts, max(0.8, w[i] * 0.025), 0.6 * dens, seed=sd_p, dry=0.5, taper=(0.1, 0.3),
                 press=0.0)
    if scales:
        # rows of little crescents across the back
        for row, f in enumerate((0.32, 0.08, -0.16)):
            step = max(np.median(w) * 0.22, 5)
            for sv in stations(step, 0.5 * (row % 2)):
                i = np.searchsorted(s, sv)
                if i >= n:
                    break
                ww = w[i]
                p = c[i] + nrm[i] * ww * f
                sd_s = int(r.integers(1 << 30))
                if under is not None and under[int(np.clip(p[1], 0, H - 1)), int(np.clip(p[0], 0, W - 1))] < 0.5:
                    continue
                rad = ww * 0.085
                th = np.linspace(0.15 * np.pi, 0.85 * np.pi, 7)
                # crescent opening toward the tail
                tt, nn = t[i], -nrm[i]
                arc = p[None, :] + (np.cos(th)[:, None] * nn[None, :] + np.sin(th)[:, None] * (-tt)[None, :]) * rad
                C.stroke(arc, max(0.8, ww * 0.022), (0.55 - 0.1 * row) * dens, seed=sd_s,
                         dry=0.4, taper=(0.2, 0.2))
    if crest:
        # dorsal spines along the top edge
        step = max(np.median(w) * 0.42, 8)
        for sv in stations(step, 0.5)[:-1]:
            i = np.searchsorted(s, sv)
            if i >= n:
                break
            ww = w[i]
            base = top[i]
            sd1, sd2 = int(r.integers(1 << 30)), int(r.integers(1 << 30))
            if under is not None and under[int(np.clip(base[1], 0, H - 1)), int(np.clip(base[0], 0, W - 1))] < 0.5:
                continue
            tip = base + nrm[i] * ww * 0.42 - t[i] * ww * 0.18
            b2 = base + t[i] * ww * 0.35
            C.stroke(np.array([base, tip, b2]), max(1.0, ww * 0.03), 0.9 * dens, seed=sd1,
                     dry=0.2, taper=(0.05, 0.3))
            C.wash(np.array([base, tip, b2]), 0.3 * dens, seed=sd2, pool=0.5)
    return M


ARCHES = [  # cx, waterline, rx, ry, width, phase
    (478.0, 1188.0, 122.0, 205.0, 64.0, 0.0),
    (700.0, 1158.0, 92.0, 150.0, 50.0, 0.23),
    (870.0, 1133.0, 64.0, 100.0, 37.0, 0.46),
    (988.0, 1112.0, 36.0, 54.0, 22.0, 0.69),
]
NECK_BASE = (262.0, 1200.0)


def water_ring(C, x, y, rx, t, seed, dens=0.8):
    """foam and ripples where a coil cuts the water."""
    r = rng(seed)
    for k in range(3):
        f = (t + k / 3.0) % 1.0
        rad = rx * (0.6 + 1.1 * f)
        d = dens * (1 - f) ** 1.2 * smoothstep(0.0, 0.15, f)
        th = np.linspace(np.pi * 0.05, np.pi * 0.95, 20)
        pts = np.stack([x + rad * np.cos(th), y + rad * 0.22 * np.sin(th) + 2], -1)
        C.stroke(pts, 1.6, d * 0.8, seed=seed + k * 7, dry=0.6, taper=(0.3, 0.3))
    # splashing foam strokes on both sides
    for k in range(7):
        a = r.uniform(-0.9, 0.9)
        L = rx * r.uniform(0.25, 0.6) * (0.8 + 0.3 * np.sin(TAU * (t + r.random())))
        side = -1 if k % 2 else 1
        x0 = x + side * rx * r.uniform(0.2, 0.5)
        pts = np.array([(x0, y + 1), (x0 + side * L * 0.6, y - L * 0.35 * (1 + 0.3 * a)), (x0 + side * L, y - L * 0.05)])
        C.stroke(catmull(pts, 10), 1.4, dens * 0.7, seed=seed + 40 + k, dry=0.5, taper=(0.2, 0.5))


def head(C, base, t, seed=5000, occ=None):
    """the serpent's head, raised and calm, in profile looking right and down toward the land."""
    b = np.array(base, np.float64)

    def P(pts):
        return b + np.array(pts, np.float64)

    outline = P([(-30, 10), (-26, -18), (-6, -40), (24, -52), (56, -52), (84, -44), (112, -36), (138, -30),
                 (158, -26), (172, -18), (178, -8), (176, 2), (164, 8), (140, 12), (110, 18), (80, 28),
                 (48, 38), (14, 42), (-14, 34), (-30, 10)])
    M = poly_mask(outline)
    if occ is not None:
        occ[:] = np.maximum(occ, M)
    C.wash(M, 0.16, seed=seed, angle=0.15, pool=0.55, streak=0.4)
    # under-jaw and throat in shadow
    jaw = P([(176, 2), (164, 8), (140, 12), (110, 18), (80, 28), (48, 38), (14, 42), (-14, 34), (-30, 10),
             (-10, 14), (20, 22), (60, 18), (100, 10), (140, 4)])
    C.wash(jaw, 0.5, seed=seed + 1, pool=0.6, angle=0.2)
    top = catmull(outline[1:12], 90)
    low = catmull(outline[11:20], 80)
    C.stroke(top, 3.2, 1.0, seed=seed + 2, dry=0.2, taper=(0.1, 0.05), wobble=0.5)
    C.stroke(low, 3.6, 1.0, seed=seed + 3, dry=0.2, taper=(0.05, 0.2), wobble=0.5)
    # long closed mouth with a slight smile
    mouth = P([(174, -3), (150, -1), (122, 2), (96, 4), (76, 2), (66, -3)])
    C.stroke(catmull(mouth, 30), 2.4, 1.0, seed=seed + 4, taper=(0.05, 0.5))
    # nostril curl near the snout tip
    th = np.linspace(0.2, 1.8 * np.pi, 16)
    C.stroke(np.stack([b[0] + 160 + 5 * np.cos(th), b[1] - 17 + 3.5 * np.sin(th)], -1), 1.8, 0.95, seed=seed + 5,
             taper=(0.1, 0.4))
    # calm, heavy-lidded eye
    ex, ey = b[0] + 78, b[1] - 30
    th = np.linspace(0.05 * np.pi, 0.95 * np.pi, 18)
    C.stroke(np.stack([ex + 15 * np.cos(th), ey - 7 * np.sin(th)], -1), 2.6, 1.0, seed=seed + 6, taper=(0.1, 0.1))
    C.stroke(np.stack([ex + 15 * np.cos(th), ey + 1.5 + 2.5 * np.sin(th)], -1), 1.4, 0.85, seed=seed + 7, taper=(0.2, 0.2))
    ang = np.linspace(0, TAU, 24)
    C.wash(np.stack([ex + 2 + 6 * np.cos(ang), ey + 0.5 + 2.2 * np.sin(ang)], -1), 0.95, seed=seed + 8)
    # brow ridge and a backswept horn
    C.stroke(catmull(np.array([(ex - 22, ey - 12), (ex - 2, ey - 17), (ex + 20, ey - 12)]), 16), 2.8, 0.95,
             seed=seed + 9, taper=(0.3, 0.3))
    horn = P([(60, -50), (36, -70), (6, -80), (-20, -78)])
    hc = catmull(horn, 30)
    C.stroke(hc, np.linspace(6, 1.5, len(hc)), 1.0, seed=seed + 10, taper=(0.02, 0.5))
    C.stroke(catmull(P([(66, -48), (40, -64), (8, -74)]), 20), 1.2, 0.7, seed=seed + 11, taper=(0.1, 0.5))
    # cheek frill: fan of spines behind the jaw, webbed with a wash
    roots, tips = [], []
    for k in range(6):
        a = np.deg2rad(150 + k * 16)
        root = b + np.array((-4 + k * 2.0, -8 + k * 7.0))
        tip = root + np.array((np.cos(a), np.sin(a))) * (62 - 5 * abs(k - 2.5))
        roots.append(root); tips.append(tip)
        C.stroke(np.array([root, (root + tip) / 2 + np.array((0, -3)), tip]), 2.2, 0.95, seed=seed + 20 + k,
                 taper=(0.05, 0.6))
    web = np.array([roots[0]] + tips + [roots[-1]])
    C.wash(web, 0.3, seed=seed + 30, pool=0.7, angle=2.0)
    # scales on the cheek and plates on the jaw
    r = rng(seed + 60)
    for k in range(18):
        p = b + np.array((r.uniform(10, 120), r.uniform(-24, 12)))
        if abs(p[0] - ex) < 22 and abs(p[1] - ey) < 12:
            continue
        th = np.linspace(0.2 * np.pi, 0.8 * np.pi, 6)
        C.stroke(np.stack([p[0] + 5 * np.cos(th), p[1] + 4 * np.sin(th)], -1), 1.1, 0.55, seed=seed + 70 + k,
                 taper=(0.2, 0.2))
    for k in range(7):
        x = b[0] + 10 + k * 22
        y = b[1] + 34 - k * 4.2
        C.stroke([(x, y - 6), (x + 2, y + 2)], 1.4, 0.7, seed=seed + 95 + k, taper=(0.2, 0.2))
    # a long whisker drifting from the snout
    sway = 7 * np.sin(TAU * (t + 0.3))
    p = P([(150, 6), (170 + sway * 0.3, 40), (160 + sway, 85), (176 + sway * 1.4, 130)])
    C.stroke(catmull(p, 40), 2.4, 0.95, seed=seed + 90, dry=0.3, taper=(0.05, 0.85))
    p = P([(132, 10), (140 + sway * 0.2, 36), (128 + sway * 0.7, 66)])
    C.stroke(catmull(p, 30), 1.8, 0.85, seed=seed + 91, dry=0.3, taper=(0.05, 0.85))


def gull(C, x, y, span, flap, seed, dens=0.9):
    for side in (-1, 1):
        pts = np.array([(x, y), (x + side * span * 0.45, y - span * (0.22 + flap)), (x + side * span, y - span * (0.02 + flap * 0.5))])
        C.stroke(catmull(pts, 12), max(1.2, span * 0.08), dens, seed=seed + side, taper=(0.1, 0.7))


def dynamic_layer(t):
    C = Canvas()
    occ = np.zeros((H, W), np.float32)
    yy = np.arange(H, dtype=np.float32)[:, None] * np.ones((1, W), np.float32)
    xx = np.arange(W, dtype=np.float32)[None, :] * np.ones((H, 1), np.float32)

    # ---------------- serpent coils, rising and settling
    above = {}
    for k, (cx, wl, rx, ry, w, ph) in enumerate(ARCHES):
        rise = 7.0 * (ry / 150) * np.sin(TAU * (t + ph))
        th = np.linspace(np.pi * 1.0, 0.0, 90)
        c = np.stack([cx + rx * np.cos(th), wl + 18 - (ry + 18 + rise) * np.sin(th)], -1)
        c0 = np.stack([cx + rx * np.cos(th), wl + 18 - (ry + 18) * np.sin(th)], -1)
        rl = float(np.hypot(*np.diff(c0, axis=0).T).sum())
        wv = np.full(len(c), w)
        if k == len(ARCHES) - 1:
            # last arch: the tail rising out and ending in a fluke
            wv = w * (1 - 0.65 * np.linspace(0, 1, len(c)) ** 1.5)
        under = (yy < wl + 1.5 * np.sin(xx / 9.0)).astype(np.float32)
        tube(C, c, wv, 3000 + 100 * k, dens=1.0 - 0.1 * k, under=under, occ=occ, ref_len=rl)
        if k == len(ARCHES) - 1:
            tip = c[-12]
            C.stroke(np.array([tip, tip + (14, -30), tip + (6, -18), tip + (30, -22)]), 2.0, 0.9, seed=3990, taper=(0.1, 0.4))
            C.wash(np.array([tip, tip + (14, -30), tip + (30, -22)]), 0.35, seed=3991)
        # where it cuts the water
        x_in = cx - rx
        x_out = cx + rx
        water_ring(C, x_in, wl, w * 0.9, t + ph, 3500 + 10 * k, dens=0.8 - 0.1 * k)
        water_ring(C, x_out, wl, w * 0.9, t + ph + 0.5, 3600 + 10 * k, dens=0.8 - 0.1 * k)
        # dark broken reflection under the arch
        for j in range(4):
            yr = wl + 6 + j * 5
            xa = cx - rx * (0.9 - 0.15 * j)
            xb = cx + rx * (0.9 - 0.15 * j)
            xs = np.linspace(xa, xb, 24)
            C.stroke(np.stack([xs, yr + 1.2 * np.sin(xs / 7 + TAU * t + j)], -1), 2.2 - 0.3 * j, 0.5 - 0.08 * j,
                     seed=3700 + 10 * k + j, dry=0.8, taper=(0.2, 0.2))
        above[k] = c
    # ---------------- the neck, rising high to the calm head
    sway = np.sin(TAU * t)
    hb = (372.0 + 4 * sway, 505.0 + 6 * np.sin(TAU * t + 0.6))
    neck_pts = [NECK_BASE, (226, 1060), (232, 900), (268, 760), (318, 650), (346 + 2 * sway, 575), hb]
    c = catmull(neck_pts, 160)
    s = np.linspace(0, 1, len(c))
    wv = 78 - 30 * s
    under = (yy < NECK_BASE[1] + 1.5 * np.sin(xx / 9.0)).astype(np.float32)
    c0 = catmull([NECK_BASE, (226, 1060), (232, 900), (268, 760), (318, 650), (346, 575), (372.0, 505.0)], 160)
    rl = float(np.hypot(*np.diff(c0, axis=0).T).sum())
    tube(C, c, wv, 4000, dens=1.0, under=under, occ=occ, ref_len=rl)
    water_ring(C, NECK_BASE[0], NECK_BASE[1], 70, t, 4500, dens=0.85)
    head(C, (hb[0] + 6, hb[1] - 2), t, occ=occ)

    # ---------------- sea: wave marks that bob in place; the swell travels through their phases
    sea = ((yy > HORIZON + 3) & (yy < np.asarray(dyke_y(xx)) - 5)).astype(np.float32)
    free = sea * (1 - ndimage.binary_dilation(occ > 0.3, iterations=4))
    r = rng(6000)
    y = HORIZON + 6
    row = 0
    while y < 1300:
        dpt = (y - HORIZON) / 260.0  # 0 far .. 1 near
        sp = 16 + 40 * dpt
        L = 8 + 26 * dpt
        amp = 0.8 + 2.5 * dpt
        x = -r.uniform(0, sp)
        while x < W + 20:
            xj = x + r.uniform(-0.3, 0.3) * sp
            yj = y + r.uniform(-0.25, 0.25) * (3 + 6 * dpt)
            sd_w = int(r.integers(1 << 30))
            if 0 <= int(yj) < H and 0 <= int(xj) < W and free[int(yj), int(xj)] > 0.5:
                ph = TAU * (2 * t - xj / 260.0 - row * 0.11)
                dy = amp * np.sin(ph)
                curl = 0.35 + 0.25 * np.cos(ph)
                xs = np.linspace(xj - L / 2, xj + L / 2, 9)
                u = (xs - xj) / (L / 2)
                ys = yj + dy - curl * L * 0.18 * (1 - u * u) + 0.08 * L * u
                d = (0.45 + 0.35 * dpt) * (0.85 + 0.2 * np.sin(ph + 1.0))
                C.stroke(np.stack([xs, ys], -1), 1.2 + 1.6 * dpt, d, seed=sd_w, dry=0.4,
                         taper=(0.25, 0.45))
            x += sp
        y += 4 + 14 * dpt
        row += 1
    # light wash on the sea, darker near the dyke
    C.wash(free * (0.6 + 0.4 * smoothstep(HORIZON, 1280, yy)), 0.17, seed=6100, angle=0.0, pool=0.0, streak=0.7)
    # waves slapping the dyke foot
    for k in range(14):
        x = 40 + k * 76 + 10 * np.sin(k * 3.1)
        y = float(dyke_y(x)) - 6
        f = (t + k * 0.37) % 1.0
        hgt = 10 * np.sin(np.pi * f)
        pts = np.array([(x - 14, y), (x - 4, y - hgt), (x + 8, y - hgt * 0.6), (x + 16, y)])
        if free[int(y), int(np.clip(x, 0, W - 1))] > 0.5:
            C.stroke(catmull(pts, 12), 1.6, 0.7, seed=6200 + k, dry=0.5, taper=(0.2, 0.4))

    # ---------------- windmill sails, turning (a quarter turn per loop = exact repeat)
    for k, (x, by, bh, sr, ph) in enumerate(MILLS):
        s = bh / 235.0
        hub = (x, by - bh - 12 * s)
        ang = -TAU / 4 * t + ph * TAU + 0.35
        sails(C, hub, sr, ang, 7000 + 100 * k, s)

    # ---------------- gulls wheeling around the head
    for k, (gx, gy, rx_, ry_, sp_, ph) in enumerate([(560, 360, 120, 34, 18, 0.0), (520, 440, 90, 26, 14, 0.5),
                                                     (760, 600, 70, 20, 11, 0.25), (180, 520, 60, 18, 12, 0.75)]):
        a = TAU * (t + ph)
        x = gx + rx_ * np.cos(a)
        y = gy + ry_ * np.sin(a)
        flap = 0.12 * np.sin(TAU * (3 * t + ph))
        gull(C, x, y, sp_ * (1 + 0.12 * np.sin(a)), flap, 8000 + 10 * k)
    return C.D, occ
