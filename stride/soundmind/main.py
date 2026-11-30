"""SOUND MIND: frame compositor, stills and video render.

usage: python main.py still t1 [t2 ...] out.png     (contact sheet of stills)
       python main.py video out.mp4
"""
import sys
import subprocess
import numpy as np
import cv2
from scipy.ndimage import map_coordinates, gaussian_filter

import rig
import scene
import bg
import ink
import runner_sdf as R

W, H = scene.W, scene.H
BLDS, BOXES, AWNS, POLES = bg.build_city()
HAIR = R.hair_sim(3.1)

rng = np.random.default_rng(3)
_n = rng.standard_normal((256, 256))
NOISE = gaussian_filter(_n, 6, mode='wrap')
NOISE /= NOISE.std()
_n2 = rng.standard_normal((256, 256))
NOISE2 = gaussian_filter(_n2, 2, mode='wrap')
NOISE2 /= NOISE2.std()

GOLD = np.array([1.0, 0.70, 0.40])


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def wnoise(u, v, tex=NOISE, s=1.0):
    return map_coordinates(tex, [v.ravel() * s, u.ravel() * s], order=1, mode='wrap').reshape(u.shape)


# ---------------------------------------------------------------- timeline
FOOTFALLS = []
for k in range(5):
    tc = rig.CONTACTS[k]
    side = 'R' if k % 2 == 0 else 'L'
    x = rig.pelvis_pos(tc)[0] + rig.LAND_BALL - 0.05
    FOOTFALLS.append((tc, np.array([x, -0.05 if side == 'R' else 0.05, 0.0])))
RMAX = [6.0, 11.0, 19.0, 32.0, 90.0]
TAU = 0.42


def progress(t):
    """0..1 global calm: steps up at each footfall."""
    g = 0.0
    for k, (tc, _) in enumerate(FOOTFALLS):
        g += 0.2 * sstep(tc - 0.02, tc + 0.45, t)
    return g


def flood(P, K, t):
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    # noise coordinates: ground uses (x,y), walls (x,z)
    wall = (K >= 10)
    nu = x * 1.6
    nv = np.where(wall, z * 1.6 + 40, y * 1.6)
    n = wnoise(nu, nv) * 0.55 + wnoise(nu, nv, NOISE2, 2.5) * 0.18
    m = np.zeros(K.shape)
    edge = np.zeros(K.shape)
    sky = (K == 0)
    cam_el = None
    for k, (tc, F) in enumerate(FOOTFALLS):
        if t < tc:
            continue
        Rk = RMAX[k] * (1 - np.exp(-(t - tc) / TAU))
        d = np.sqrt((x - F[0]) ** 2 + (y - F[1]) ** 2 + (z - F[2]) ** 2)
        d = np.where(sky, 0.0, d)
        d = d + n * (0.25 + 0.06 * Rk)
        mk = sstep(Rk + 0.35, Rk - 0.35 - 0.05 * Rk, d)
        mk = np.where(sky, 0.0, mk)
        m = np.maximum(m, mk)
        e = np.exp(-((d - Rk) / (0.22 + 0.03 * Rk)) ** 2) * np.exp(-(t - tc) / 0.55)
        edge = np.maximum(edge, np.where(sky, 0.0, e))
    return m, edge, n


def sky_flood(D, t):
    """Sky warms from the horizon up, driven by the later strides."""
    el = np.clip(D[..., 2], 0, 1)
    u = D[..., 0] / (D[..., 2] + 0.3)
    v = D[..., 1] / (D[..., 2] + 0.3)
    n = wnoise(u * 40, v * 40) * 0.05
    g = 0.0
    for k, (tc, _) in enumerate(FOOTFALLS[2:]):
        g += [0.25, 0.4, 0.6][k] * sstep(tc, tc + 0.6, t)
    front = g * 0.9 - 0.08
    return sstep(front + 0.06, front - 0.10, el + n)


# ---------------------------------------------------------------- runner
ALB = {
    R.M_SKIN: (0.40, 0.215, 0.135), R.M_SHORTS: (0.030, 0.032, 0.040), R.M_TOP: (0.045, 0.20, 0.215),
    R.M_UPPER: (0.80, 0.78, 0.72), R.M_SOLE: (0.92, 0.46, 0.30), R.M_HAIR: (0.028, 0.020, 0.016),
    R.M_BAND: (0.85, 0.84, 0.80),
}


def runner_layer(t, cam):
    pose = rig.pose(t)
    hc = HAIR[round(t * 240)]
    prims, ranges, bounds = R.build(pose, hc)
    # screen bbox
    sx, sy, sz = scene.project(cam, bounds[:, :3])
    rr = bounds[:, 3] * cam[12] / sz
    x0 = int(max(0, np.min(sx - rr) - 4))
    x1 = int(min(W, np.max(sx + rr) + 4))
    y0 = int(max(0, np.min(sy - rr) - 4))
    y1 = int(min(H, np.max(sy + rr) + 4))
    A = np.zeros((H, W), np.float32)
    N = np.zeros((H, W, 3), np.float32)
    D = np.full((H, W), 1e9, np.float32)
    M = np.zeros((H, W), np.int64)
    P = np.zeros((H, W, 3), np.float32)
    AO = np.ones((H, W), np.float32)
    SH = np.ones((H, W), np.float32)
    R.march(prims, ranges, bounds, cam, x0, y0, x1, y1, W, H, scene.SUN, A, N, D, M, P, AO, SH)
    # resolve materials
    pr = prims[M]
    mat = pr[..., 1].astype(int)
    a = pr[..., 18:21]
    b = pr[..., 21:24]
    ab = b - a
    tpar = np.sum((P - a) * ab, -1) / np.maximum(np.sum(ab * ab, -1), 1e-9)
    Rt = pose['Rt']
    hz = (P - pose['waist']) @ Rt[:, 2]
    out = np.zeros((H, W, 3), np.float32)
    m2 = np.full(mat.shape, R.M_SKIN)
    m2[mat == R.M_SHORTS] = R.M_SHORTS
    m2[(mat == R.M_THIGH) & (tpar < 0.30)] = R.M_SHORTS
    m2[mat == R.M_WAIST] = np.where(hz[mat == R.M_WAIST] < 0.035, R.M_SHORTS, R.M_TOP)
    sel = (mat == R.M_CHEST)
    lat = np.abs((P - pose['waist']) @ Rt[:, 1])
    fwd = (P - pose['waist']) @ Rt[:, 0]
    bare = ((hz > 0.33) & (lat > 0.085)) | ((hz > 0.36) & (fwd > 0.03) & (lat < 0.06)) | (hz > 0.43)
    m2[sel] = np.where(bare[sel], R.M_SKIN, R.M_TOP)
    for mm in (R.M_UPPER, R.M_SOLE, R.M_HAIR, R.M_BAND):
        m2[mat == mm] = mm
    for k, v in ALB.items():
        out[m2 == k] = v
    return dict(A=A, N=N, D=D, P=P, AO=AO, SH=SH, alb=out, mat=m2, prims=prims, ranges=ranges,
                bounds=bounds, pose=pose)


def shade_runner(L, cam, t, warm):
    N, AO, SH, alb = L['N'], L['AO'][..., None], L['SH'][..., None], L['alb']
    V = cam[0:3][None, None, :] - L['P']
    V /= np.maximum(np.linalg.norm(V, axis=-1, keepdims=True), 1e-6)
    sun = scene.SUN
    ndl = N @ sun
    skin = (L['mat'] == R.M_SKIN)[..., None]
    wrap = np.where(skin[..., 0], np.clip((ndl + 0.35) / 1.35, 0, 1), np.clip(ndl, 0, 1))[..., None]
    nz = N[..., 2:3]
    S = 0.35 + 0.65 * progress(t) / 1.0
    sunc = GOLD * 3.4 * S
    sky = np.array([0.20, 0.27, 0.36]) * (0.5 + 0.5 * nz)
    bounce = np.array([0.36, 0.22, 0.13]) * (0.5 - 0.5 * nz) * (0.4 + 0.6 * S)
    ndv = np.clip(np.sum(N * V, -1, keepdims=True), 0, 1)
    rim = (1 - ndv) ** 2.5 * np.clip(ndl[..., None] + 0.55, 0, 1) * 2.2
    Hh = sun[None, None, :] + V
    Hh /= np.linalg.norm(Hh, axis=-1, keepdims=True)
    spec = np.clip(np.sum(N * Hh, -1, keepdims=True), 0, 1) ** 30 * SH
    specw = np.where(skin, 0.35, 0.12)
    sss = np.where(skin, 1.0, 0.0) * np.array([0.10, 0.03, 0.01]) * (1 - ndv) * S
    cw = alb * (sky * AO + bounce * AO + sunc * wrap * SH + sunc * rim * SH * 0.6) \
        + sunc * spec * specw + sunc * rim * SH * 0.08 + sss
    lum = alb @ np.array([0.3, 0.55, 0.15])
    cg = (lum[..., None] * 0.85 + alb * 0.15) * (np.array([0.36, 0.40, 0.48]) * (0.6 + 0.4 * nz) * AO) \
        + 0.06 * (1 - ndv) ** 3
    return cg * (1 - warm) + cw * warm


# ---------------------------------------------------------------- post
def dof(img, depth, focus):
    coc = np.clip(8.0 * np.abs(1 - focus / np.maximum(depth, 0.1)), 0, 6.5)
    levels = [0, 1.5, 3.0, 5.0, 8.0, 11.0]
    blurred = [img] + [cv2.GaussianBlur(img, (0, 0), s * 0.6) for s in levels[1:]]
    out = np.zeros_like(img)
    for i in range(len(levels) - 1):
        a, b = levels[i], levels[i + 1]
        w = np.clip((coc - a) / (b - a), 0, 1)
        inside = (coc >= a) & (coc < b) if i < len(levels) - 2 else (coc >= a)
        mix = blurred[i] * (1 - w[..., None]) + blurred[i + 1] * w[..., None]
        out = np.where(inside[..., None], mix, out)
    return out


def tonemap(x):
    # ACES-ish filmic
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    y = (x * (a * x + b)) / (x * (c * x + d) + e)
    return np.clip(y, 0, 1)


def kuwahara(img, r):
    """Simple Kuwahara on float image (H,W,3) via box filters."""
    lum = img @ np.array([0.3, 0.55, 0.15], dtype=img.dtype)
    k = (r + 1, r + 1)
    mean = cv2.blur(img, k, borderType=cv2.BORDER_REFLECT)
    mean_l = cv2.blur(lum, k, borderType=cv2.BORDER_REFLECT)
    sq = cv2.blur(lum * lum, k, borderType=cv2.BORDER_REFLECT)
    var = sq - mean_l * mean_l
    h = r // 2
    best = None
    bestv = None
    for dy in (-h, h):
        for dx in (-h, h):
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            mv = cv2.warpAffine(var, M, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_REFLECT)
            mm = cv2.warpAffine(mean, M, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_REFLECT)
            if best is None:
                best, bestv = mm, mv
            else:
                s = mv < bestv
                best = np.where(s[..., None], mm, best)
                bestv = np.where(s, mv, bestv)
    return best


def frame(t, fidx=0):
    cam = scene.camera(t)
    # ---------------- background
    xs = rig.V * t
    sel = (BOXES[:, 3] > xs - 80) & (BOXES[:, 0] < xs + 30)
    boxes = np.ascontiguousarray(BOXES[sel])
    Wc = np.zeros((H, W, 3))
    G = np.zeros((H, W, 3))
    P = np.zeros((H, W, 3))
    T = np.zeros((H, W))
    K = np.zeros((H, W), np.int32)
    bg.render(cam, W, H, BLDS, boxes, AWNS, POLES, scene.SUN, Wc, G, P, T, K)
    D = scene.rays(cam)
    m, edge, n = flood(P, K, t)
    ms = sky_flood(D, t)
    m = np.where(K == 0, ms, m)
    g = progress(t)
    m = np.maximum(m, 0.10 * g)
    # runner
    L = runner_layer(t, cam)
    # runner shadow on ground (sun), contact shadows
    ground = (K >= 1) & (K <= 3)
    px_ = rig.pelvis_pos(t)[0]
    valid = ground & (P[..., 0] > px_ - 0.8) & (P[..., 0] < px_ + 9) & (P[..., 1] > -1.5) & (P[..., 1] < 7)
    shad = np.ones((H, W))
    R.ground_shadow(L['prims'], L['ranges'], L['bounds'], P, valid, scene.SUN, shad)
    S = 0.35 + 0.65 * g
    pose = L['pose']
    cont = np.zeros((H, W))
    for side in 'RL':
        a_ = pose['ank' + side]
        hgt = max(a_[2] - 0.10, 0.0)
        dd = (P[..., 0] - a_[0] - 0.06) ** 2 / 0.16 ** 2 + (P[..., 1] - a_[1]) ** 2 / 0.08 ** 2
        cont = np.maximum(cont, np.exp(-dd) * np.exp(-hgt / 0.08))
    dd = (P[..., 0] - pose['pelvis'][0]) ** 2 / 0.35 ** 2 + (P[..., 1] - 0.0) ** 2 / 0.25 ** 2
    cont = np.maximum(cont, 0.35 * np.exp(-dd))
    cont = np.where(ground, cont, 0)
    Wc = Wc * (1 - (1 - shad[..., None]) * 0.62 * S) * (1 - 0.55 * cont[..., None])
    G = G * (1 - 0.45 * cont[..., None]) * (1 - (1 - shad[..., None]) * 0.12)
    col = G * (1 - m[..., None]) + Wc * m[..., None]
    # flood front: luminous pigment edge
    lumw = Wc @ np.array([0.3, 0.55, 0.15])
    col += edge[..., None] * (GOLD * 0.30 * (0.2 + lumw[..., None]) + Wc * 0.35)
    col = col.astype(np.float32)
    # painterly
    focus = np.linalg.norm(rig.pelvis_pos(t) - cam[:3])
    col = dof(col, T, focus)
    col = kuwahara(col, 8)
    # ---------------- runner composite
    warm = float(np.clip(0.15 + 0.85 * sstep(rig.CONTACTS[0], rig.CONTACTS[0] + 0.45, t), 0, 1))
    rc = shade_runner(L, cam, t, warm).astype(np.float32)
    A = L['A'][..., None]
    col = col * (1 - A) + rc * A
    # ---------------- bloom + tone
    lum = col @ np.array([0.3, 0.55, 0.15], dtype=np.float32)
    br = np.clip(lum - 0.9, 0, None)[..., None] * col / np.maximum(lum[..., None], 1e-4)
    bloom = cv2.GaussianBlur(br, (0, 0), 18) * 0.6 + cv2.GaussianBlur(br, (0, 0), 60) * 0.5
    col = col + bloom
    # sun glow from screen-left (out of frame)
    sd = np.clip(D @ scene.SUN, 0, 1)
    col += (GOLD[None, None, :] * (sd ** 8 * 0.35 * S * m.mean() * 1.4)[..., None]).astype(np.float32)
    img = tonemap(col * 1.0)
    # grade: saturation lift that follows the colour flood
    lw = img @ np.array([0.3, 0.55, 0.15], dtype=np.float32)
    sat = (1.0 + 0.22 * m)[..., None].astype(np.float32)
    img = np.clip(lw[..., None] + (img - lw[..., None]) * sat, 0, 1)
    img = kuwahara(img.astype(np.float32), 3)
    # ---------------- ink
    cov, dep, covr, depr = ink.draw(t, cam)
    occ = (L['A'] > 0.5) & (L['D'] < dep)
    occr = (L['A'] > 0.5) & (L['D'] < depr)
    cov = cov * (1 - occ * L['A'])
    covr = covr * (1 - occr * L['A'])
    wash = cv2.GaussianBlur(cov.astype(np.float32), (0, 0), 22)
    wash = np.clip(wash * 3.2, 0, 1) * 0.42
    washc = np.array([0.30, 0.31, 0.35])
    img = img * (1 - wash[..., None]) + washc * wash[..., None] * img.mean() * 0
    img = img * (1 - wash[..., None] * 0.35)
    inkc = np.array([0.04, 0.04, 0.055])
    img = img * (1 - cov[..., None]) + inkc * cov[..., None]
    ribc = np.array([0.05, 0.045, 0.06])
    img = img * (1 - covr[..., None]) + ribc * covr[..., None]
    # ---------------- vignette + grain
    yy, xx = np.mgrid[0:H, 0:W]
    v = ((xx - W * 0.5) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.75)) ** 2
    img = img * (1 - 0.35 * np.clip(v, 0, 1)[..., None])
    gr = np.random.default_rng(fidx).standard_normal((H, W)).astype(np.float32)
    img = img + gr[..., None] * 0.012
    img = np.clip(img, 0, 1) ** (1 / 2.2)
    return (img * 255 + 0.5).astype(np.uint8)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'still':
        ts = [float(x) for x in sys.argv[2:-1]]
        out = sys.argv[-1]
        ims = [frame(t, int(t * 30)) for t in ts]
        if len(ims) == 1:
            cv2.imwrite(out, cv2.cvtColor(ims[0], cv2.COLOR_RGB2BGR))
        else:
            sheet = np.concatenate([cv2.resize(i, (W // 2, H // 2), interpolation=cv2.INTER_AREA) for i in ims], 1)
            cv2.imwrite(out, cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))
    elif mode == 'video':
        out = sys.argv[2]
        f0 = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        f1 = int(sys.argv[4]) if len(sys.argv) > 4 else scene.NFRAMES
        p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                              '-s', f'{W}x{H}', '-r', str(scene.FPS), '-i', '-', '-c:v', 'libx264',
                              '-crf', '16', '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                              out], stdin=subprocess.PIPE)
        import time
        for f in range(f0, f1):
            t0 = time.time()
            im = frame(f / scene.FPS, f)
            p.stdin.write(im.tobytes())
            print('frame', f, round(time.time() - t0, 1), flush=True)
        p.stdin.close()
        p.wait()
