"""Compose one frame: main dithered view, particles, torch glow, stars. Returns RGB array + metadata for the HUD."""
import numpy as np
from frame import *
import story as ST

_prng = np.random.default_rng(21)
# embers rising from the torch: integer cycle counts keep them periodic
N_EMB = 16
EMB_K = _prng.integers(3, 7, N_EMB)
EMB_PH = _prng.random(N_EMB)
EMB_DIR = _prng.normal(0, 1, (N_EMB, 2)) * 0.06
# dust motes drifting in the moonlit air above the maze (finer dither plane)
N_DUST = 260
_da = _prng.uniform(0, 2 * np.pi, N_DUST); _dr = 7.6 * np.sqrt(_prng.random(N_DUST))
DUST_P = np.stack([_dr * np.cos(_da), _prng.uniform(0.2, 3.0, N_DUST), _dr * np.sin(_da)], 1)
DUST_PH = _prng.uniform(0, 2 * np.pi, N_DUST)
DUST_B = _prng.uniform(0.2, 1.0, N_DUST)
# defocused foreground ash (large soft dither blobs, nearest plane)
N_ASH = 9
ASH_X = _prng.uniform(0, 1080, N_ASH); ASH_Y = _prng.uniform(0, 1350, N_ASH)
ASH_R = _prng.uniform(9, 20, N_ASH); ASH_PH = _prng.uniform(0, 2 * np.pi, N_ASH)
ASH_K = _prng.integers(1, 3, N_ASH)


def blob_mask(r, density, seed):
    """sparse dither disc used for out-of-focus particles"""
    rng = np.random.default_rng(seed)
    n = int(2 * r + 1)
    yy, xx = np.mgrid[0:n, 0:n] - r
    d = np.sqrt(xx ** 2 + yy ** 2) / r
    return (d < 1.0), (1 - d ** 2).clip(0, 1)


def compose_main(t, sc=None):
    if sc is None:
        sc = build_scene(t)
    cam = main_camera(t)
    lum, mat, dep, red = render_view(sc, cam, RW, RH)
    # ---------------- torch glow (volumetric, occlusion tested at the flame)
    fpix, fdist, _ = project(cam, sc["flame"][None], RW, RH)
    fx, fy = fpix[0]
    yy, xx = np.mgrid[0:RH, 0:RW]
    r2 = (xx - fx) ** 2 + (yy - fy) ** 2
    I = sc["L"][7]
    glow = I * (0.45 * np.exp(-r2 / (2 * 2.0 ** 2)) + 0.10 * np.exp(-r2 / (2 * 9.0 ** 2)))
    lum = lum + glow
    # flame core marked as figure ink (white-hot)
    core = r2 < 1.3 ** 2
    mat = np.where(core, 12, mat)
    # ---------------- downsample to cells
    lc = downsample(lum, SS)
    rc = downsample(red, SS, "max")
    figm = downsample((mat >= 10).astype(float), SS)
    rockm = downsample((mat == 3).astype(float), SS)
    hit = downsample((dep < 1e8).astype(float), SS)
    v = tone(lc, 1.18, 1.05)
    # rocks (far plane): defocus = coarser 2x2-cell dither, dimmer
    lv = dither_levels(v, t)
    rock_cells = rockm > 0.5
    if False:
        vb = v.copy()
        vb = vb.reshape(CH // 2, 2, CW // 2, 2).mean(axis=(1, 3))
        lvb = dither_levels(np.clip(vb * 0.8, 0, 1), t * 0, shimmer=0.0)
        lvb = np.repeat(np.repeat(lvb, 2, 0), 2, 1)
        lv = np.where(rock_cells, np.minimum(lvb, 3), lv)
    pal = np.where(figm > 0.24, 1, 0)
    # red accent
    redc = rc > 0.02
    pal = np.where(redc, 2, pal)
    lv = np.where(redc, np.clip((rc * 4.5).astype(int) + 1, 1, 4), lv)
    img = np.zeros((OH, OW, 3), np.uint8)
    # stars first (behind everything)
    occ_cells = hit > 0.0
    occ = np.repeat(np.repeat(occ_cells, CELL, 0), CELL, 1)
    draw_stars(img, occ, t)
    # where the scene is, clear stars
    img[occ] = 0
    paint_cells(img, lv, pal, CELL)
    meta = dict(cam=cam, dep=dep, sc=sc, lum=lum, mat=mat, flame_px=(fx * OW / RW, fy * OH / RH))
    # ---------------- particles
    draw_particles(img, t, cam, dep, sc)
    return img, meta


def put_dot(img, x, y, s, col):
    x0 = int(round(x - s / 2)); y0 = int(round(y - s / 2))
    if x0 < 0 or y0 < 0 or x0 + s > OW or y0 + s > OH:
        return
    img[y0:y0 + s, x0:x0 + s] = np.maximum(img[y0:y0 + s, x0:x0 + s], np.array(col, np.uint8))


def visible(cam, p, dep):
    pix, dist, _ = project(cam, p[None], RW, RH)
    x, y = pix[0]
    xi, yi = int(x), int(y)
    if not (0 <= xi < RW and 0 <= yi < RH):
        return None
    if dist[0] > dep[yi, xi] + 0.02:
        return None
    return x * OW / RW, y * OH / RH


def draw_particles(img, t, cam, dep, sc):
    w = 2 * np.pi * t / T_LOOP
    # embers
    for i in range(N_EMB):
        age = (t / T_LOOP * EMB_K[i] + EMB_PH[i]) % 1.0
        p = sc["flame"] + np.array([EMB_DIR[i, 0] * age * 3 + 0.03 * np.sin(age * 9 + i),
                                     age * 0.9, EMB_DIR[i, 1] * age * 3])
        q = visible(cam, p, dep)
        if q is None:
            continue
        b = (1 - age) ** 1.5
        if b < 0.08:
            continue
        col = PAL_FIG[4] if b > 0.6 else (PAL_STONE[4] if b > 0.3 else PAL_STONE[3])
        put_dot(img, q[0], q[1], 3, col)
    # dust motes: drift in small periodic loops
    P = DUST_P.copy()
    P[:, 0] += 0.12 * np.sin(w + DUST_PH)
    P[:, 2] += 0.12 * np.cos(w + DUST_PH * 1.3)
    P[:, 1] += 0.08 * np.sin(2 * w + DUST_PH)
    pix, dist, _ = project(cam, P, RW, RH)
    for i in range(N_DUST):
        x, y = pix[i]
        xi, yi = int(x), int(y)
        if not (0 <= xi < RW and 0 <= yi < RH):
            continue
        if dist[i] > dep[yi, xi]:
            continue
        b = DUST_B[i] * (0.6 + 0.4 * np.sin(w * 2 + DUST_PH[i] * 3))
        # torch proximity brightens
        dd = np.linalg.norm(P[i] - sc["flame"])
        b = b * 0.35 + 1.2 / (1 + (dd / 0.6) ** 2)
        if b < 0.25:
            continue
        col = PAL_STONE[3] if b < 0.7 else PAL_STONE[4]
        put_dot(img, x * OW / RW, y * OH / RH, 2, col)
    # defocused foreground ash: big sparse dither discs, slow periodic drift
    for i in range(0):
        x = (ASH_X[i] + 60 * np.sin(w * ASH_K[i] + ASH_PH[i])) % OW
        y = (ASH_Y[i] - 1350 * (t / T_LOOP) * (1 if i % 2 else 0)) % OH if False else \
            (ASH_Y[i] + 50 * np.cos(w * ASH_K[i] + ASH_PH[i] * 1.7))
        r = ASH_R[i]
        a = 0.35 + 0.15 * np.sin(w + i)
        n = int(r)
        for dy in range(-n, n + 1, 3):
            for dx in range(-n, n + 1, 3):
                d = (dx * dx + dy * dy) / (r * r)
                if d > 1:
                    continue
                if ((dx // 3 + dy // 3) % 2) == 0 and d > 0.25:
                    continue
                xx, yy = int(x + dx), int(y + dy)
                if 0 <= xx < OW - 2 and 0 <= yy < OH - 2:
                    c = (PAL_STONE[2] * a * (1 - d * 0.6)).astype(np.uint8)
                    img[yy:yy + 2, xx:xx + 2] = np.maximum(img[yy:yy + 2, xx:xx + 2], c)


if __name__ == "__main__":
    import sys, time
    from PIL import Image
    t = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    t0 = time.time()
    img, meta = compose_main(t)
    print("time", time.time() - t0)
    Image.fromarray(img).save(f"work/main_{t:.2f}.png")
