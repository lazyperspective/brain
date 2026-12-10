"""Per-frame painting: static station + steam puffs + steam horses + crowd, then glitch brushwork."""
import os
import math
import time
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

import scene as S
from horse import draw_horse

W, H = S.W, S.H
HW, HH = W // 2, H // 2
NF = 150
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "work", "static_cache.npz")


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def sm(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ noise textures (periodic)
def fbm_tex(n, beta, seed):
    rng = np.random.default_rng(seed)
    f = np.fft.fftfreq(n)
    fx, fy = np.meshgrid(f, f)
    k = np.sqrt(fx * fx + fy * fy)
    k[0, 0] = 1
    spec = (rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))) / k ** beta
    spec[0, 0] = 0
    t = np.real(np.fft.ifft2(spec))
    t = (t - t.mean()) / (t.std() * 4) + 0.5
    return np.clip(t, 0, 1).astype(np.float32)


TEX = {}


def tex(name):
    if name not in TEX:
        TEX["fine"] = fbm_tex(512, 1.15, 1)
        TEX["med"] = fbm_tex(512, 1.45, 2)
        TEX["coarse"] = fbm_tex(512, 1.8, 3)
    return TEX[name]


def tex_patch(name, x0, y0, w, h, step=1.0, stepx=None):
    """window of periodic texture starting at (x0,y0), sampled at 'step' texels per px."""
    T = tex(name)
    n = T.shape[0]
    if stepx is not None:
        ys = (np.floor(np.arange(h) * step + y0).astype(np.int64)) % n
        xs = (np.floor(np.arange(w) * stepx + x0).astype(np.int64)) % n
    elif step == 1.0:
        ys = (np.arange(h) + int(y0)) % n
        xs = (np.arange(w) + int(x0)) % n
    else:
        ys = (np.floor(np.arange(h) * step + y0).astype(np.int64)) % n
        xs = (np.floor(np.arange(w) * step + x0).astype(np.int64)) % n
    return T[np.ix_(ys, xs)]


# ------------------------------------------------------------------ static scene (cached)
def build_cache():
    g = S.build_static()
    sh = S.shade_static(g)
    base = sh["lit"]
    head = sh["head"]
    t = g["t"].copy()
    mat = g["mat"]
    P = g["P"]
    D = g["D"]
    # crowd, drawn into the static image with depth
    crowd_rgb, crowd_a, crowd_t, crowd_rim = draw_crowd()
    base = base * (1 - crowd_a[..., None]) + crowd_rgb
    head = head * (1 - crowd_a[..., None]) + crowd_rim[..., None] * np.array([1.0, 0.5, 0.2], np.float32) * 0.5
    t = np.where(crowd_a > 0.5, np.minimum(t, crowd_t), t)
    # reflection lookup for the wet floor
    floor = np.isin(mat, [4, 5]) & (crowd_a < 0.5)
    Dr = D.copy()
    Dr[..., 1] *= -1
    zt = np.maximum(P[..., 2] + 2.0, S.LOCO_Z - 0.5)
    s = (zt - P[..., 2]) / np.maximum(Dr[..., 2], 1e-3)
    Q = P + Dr * s[..., None]
    rx, ry, rd = S.project(Q.reshape(-1, 3))
    rx = rx.reshape(H, W)
    ry = ry.reshape(H, W)
    ok = floor & (rd.reshape(H, W) > 0.5)
    pud = tex("coarse")[(np.abs(P[..., 2]) * 9).astype(np.int64) % 512, (np.abs(P[..., 0]) * 9 + 100).astype(np.int64) % 512]
    wet = sh["wet"] * ok * (0.2 + 0.8 * smooth(0.45, 0.6, pud))
    fres = 0.25 + 0.6 * (1 - np.clip(-D[..., 1] * 3, 0, 1)) ** 2
    np.savez(CACHE, base=base.astype(np.float16), head=head.astype(np.float16), t=t.astype(np.float32),
             mat=mat, rx=rx.astype(np.float32), ry=ry.astype(np.float32), wet=(wet * fres).astype(np.float16),
             crowd_a=crowd_a.astype(np.float16), Pz=P[..., 2].astype(np.float16), Py=P[..., 1].astype(np.float16))


def load_cache():
    if not os.path.exists(CACHE):
        build_cache()
    z = np.load(CACHE)
    return {k: (z[k].astype(np.float32) if z[k].dtype == np.float16 else z[k]) for k in z.files}


# ------------------------------------------------------------------ crowd
def person(d, x, yf, h, kind, rng, val=255):
    """silhouette of a 19th-century traveller. (x, yf)=feet centre in px, h=height px."""
    u = h / 10.0
    head_r = 0.55 * u
    lean = rng.uniform(-0.3, 0.3) * u
    hy = yf - h + head_r * 1.6
    sh_y = hy + 1.25 * u
    if kind == "dress":
        # shawl shoulders, bell skirt to the floor
        d.ellipse([x - 1.15 * u + lean, sh_y - 0.45 * u, x + 1.15 * u + lean, sh_y + 1.6 * u], fill=val)
        d.polygon([(x - 0.75 * u + lean, sh_y + 0.6 * u), (x + 0.75 * u + lean, sh_y + 0.6 * u),
                   (x + 0.95 * u + lean * 0.5, sh_y + 2.6 * u), (x + 2.1 * u, yf), (x - 2.1 * u, yf),
                   (x - 0.95 * u + lean * 0.5, sh_y + 2.6 * u)], fill=val)
        d.ellipse([x - 1.25 * u + lean, hy - 0.95 * u, x + 1.25 * u + lean, hy + 0.15 * u], fill=val)  # bonnet
    else:
        sw = 1.25 if kind != "child" else 1.0
        d.ellipse([x - sw * u + lean, sh_y - 0.4 * u, x + sw * u + lean, sh_y + 1.0 * u], fill=val)
        d.polygon([(x - sw * u + lean, sh_y + 0.3 * u), (x + sw * u + lean, sh_y + 0.3 * u),
                   (x + 1.35 * u + lean * 0.3, yf - 2.9 * u), (x - 1.35 * u + lean * 0.3, yf - 2.9 * u)], fill=val)
        d.polygon([(x - 1.05 * u, yf - 3.0 * u), (x - 0.15 * u, yf - 3.0 * u), (x - 0.3 * u, yf), (x - 0.9 * u, yf)], fill=val)
        d.polygon([(x + 0.15 * u, yf - 3.0 * u), (x + 1.05 * u, yf - 3.0 * u), (x + 0.9 * u, yf), (x + 0.3 * u, yf)], fill=val)
        d.rectangle([x - 0.32 * u + lean, hy, x + 0.32 * u + lean, sh_y], fill=val)
        if kind == "tophat":
            d.polygon([(x - 0.5 * u + lean, hy - 2.0 * u), (x + 0.5 * u + lean, hy - 2.0 * u),
                       (x + 0.45 * u + lean, hy - 0.35 * u), (x - 0.45 * u + lean, hy - 0.35 * u)], fill=val)
            d.ellipse([x - 0.95 * u + lean, hy - 0.62 * u, x + 0.95 * u + lean, hy - 0.22 * u], fill=val)
        elif kind == "bowler":
            d.chord([x - 0.65 * u + lean, hy - 1.45 * u, x + 0.65 * u + lean, hy - 0.1 * u], 180, 360, fill=val)
            d.ellipse([x - 0.9 * u + lean, hy - 0.55 * u, x + 0.9 * u + lean, hy - 0.25 * u], fill=val)
        if rng.random() < 0.3:   # suitcase
            sx = x + rng.choice([-1, 1]) * 1.7 * u
            d.rectangle([sx - 0.75 * u, yf - 2.4 * u, sx + 0.75 * u, yf - 0.8 * u], fill=val)
        if rng.random() < 0.2:   # cane / furled umbrella
            d.line([x + 1.5 * u, yf, x + 1.1 * u, yf - 4.6 * u], fill=val, width=max(1, int(0.22 * u)))
    d.ellipse([x - head_r + lean, hy - head_r, x + head_r + lean, hy + head_r], fill=val)


def draw_crowd():
    rng = np.random.default_rng(7)
    people = []
    # platform C (right of track 0): x 2.8..9.5
    for i in range(40):
        z = rng.uniform(12.0, 36.0)
        x = rng.uniform(4.0, 9.6)
        people.append((x, z))
    # platform B (left): x -9.5..-2.8
    for i in range(30):
        z = rng.uniform(9.0, 16.0)
        x = rng.uniform(-9.5, -3.0)
        people.append((x, z))
    # the lone figure, on the platform edge, facing the light
    lone = (3.0, 10.5)
    people.append(lone)
    people.sort(key=lambda p: -p[1])
    mask = Image.new("L", (W, H), 0)
    tz = np.full((H, W), np.inf, np.float32)
    for k, (x, z) in enumerate(people):
        sx, sy, d = S.project([x, 0.0, z])
        hh = rng.uniform(1.6, 1.85)
        sxh, syh, _ = S.project([x, hh, z])
        h = sy - syh
        kind = rng.choice(["tophat", "bowler", "dress", "dress", "tophat", "bare", "child"])
        if (x, z) == lone:
            kind, h = "tophat", (sy - S.project([x, 1.85, z])[1])
        if kind == "child":
            h *= 0.65
        one = Image.new("L", (W, H), 0)
        person(ImageDraw.Draw(one), float(sx), float(sy), float(h), kind, rng)
        a = np.asarray(one) > 0
        mask.paste(255, mask=one)
        tz[a] = np.minimum(tz[a], d)
    m = np.asarray(mask).astype(np.float32) / 255.0
    m = ndi.gaussian_filter(m, 0.6)
    # rim light from the headlamp side (left) and from above
    hx, hy, _ = S.project(S.HEADLAMP)
    left = np.roll(m, 3, axis=1)
    up = np.roll(m, 3, axis=0)
    left = np.roll(m, 2, axis=1)
    rim = ndi.gaussian_filter(np.clip(m - left, 0, 1) + 0.3 * np.clip(m - up, 0, 1), 0.7)
    rgb = m[..., None] * np.array([0.004, 0.005, 0.012], np.float32)
    return rgb.astype(np.float32), m, tz, (rim * 1.6).astype(np.float32)


# ------------------------------------------------------------------ steam puffs
def make_puffs():
    rng = np.random.default_rng(11)
    puffs = []
    # chimney column: lifetime = whole loop
    n = 64
    for i in range(n):
        puffs.append(dict(g="col", off=i / n, k=1, side=rng.uniform(-1, 1), seed=rng.integers(0, 10 ** 6),
                          rmul=rng.uniform(0.45, 1.15), back=rng.uniform(0.3, 1.0)))
    # big canopy under the roof, slowly churning
    for i in range(9):
        puffs.append(dict(g="canopy", off=rng.uniform(), k=1, seed=rng.integers(0, 10 ** 6),
                          c=(rng.uniform(-12, 10), rng.uniform(15, 24), rng.uniform(26, 50)),
                          r=rng.uniform(5.0, 9.0), amp=rng.uniform(0.6, 1.8)))
    # hissing cylinder-cock jets, both sides, rolling out and towards the camera
    for side in (-1, 1, -1):
        for i in range(5 if side > 0 else 9):
            puffs.append(dict(g="jet", off=i / (5 if side > 0 else 9) + rng.uniform(0, 0.08), k=2, side=side, stretch=rng.uniform(1.5, 2.3),
                              seed=rng.integers(0, 10 ** 6), rmul=rng.uniform(0.7, 1.3), sp=rng.uniform(0.8, 1.2)))
    # low bank of steam around and in front of the loco, lit by the headlamp cone
    for i in range(12):
        puffs.append(dict(g="base", off=i / 12, k=1, side=rng.uniform(-1, 1), seed=rng.integers(0, 10 ** 6),
                          rmul=rng.uniform(0.7, 1.3), stretch=rng.uniform(1.2, 1.8)))
    return puffs


PUFFS = make_puffs()


def puff_state(p, f):
    phi = ((f / NF) * p["k"] + p["off"]) % 1.0
    if p["g"] == "col":
        y = 4.2 + 20.0 * phi ** 0.85
        z = S.LOCO_Z + 1.25 + 13.0 * phi ** 1.2 * p["back"]
        x = 0.0 + p["side"] * 8.0 * phi ** 1.4
        r = (0.5 + 4.6 * phi ** 0.75) * p["rmul"]
        a = sm(0.0, 0.05, phi) * (1 - sm(0.62, 1.0, phi))
        dens = 1.0
    elif p["g"] == "canopy":
        ang = 2 * math.pi * (f / NF + p["off"])
        cx, cy, cz = p["c"]
        x = cx + p["amp"] * math.cos(ang)
        y = cy + p["amp"] * 0.6 * math.sin(ang)
        z = cz
        r = p["r"] * (1 + 0.05 * math.sin(ang * 2))
        a = 0.45
        dens = 0.75
        phi = 0.5
    elif p["g"] == "base":
        s = p["side"]
        x = s * 1.0 + s * 3.0 * phi
        y = -0.7 + 1.2 * phi ** 0.8
        z = S.LOCO_Z - 0.3 - 3.0 * phi
        r = (0.5 + 1.1 * phi ** 0.6) * p["rmul"]
        a = sm(0.0, 0.15, phi) * (1 - sm(0.5, 1.0, phi)) * 0.6
        dens = 1.0
    else:
        s = p["side"]
        x = s * (1.5 + 6.5 * phi ** 0.55 * p["sp"])
        y = 0.1 + 2.8 * phi ** 1.2
        z = S.LOCO_Z + 0.8 - 7.0 * phi ** 1.1
        r = (0.25 + 2.6 * phi ** 0.7) * p["rmul"]
        a = sm(0.0, 0.06, phi) * (1 - sm(0.45, 1.0, phi))
        dens = 1.0
    return np.array([x, y, z], np.float32), r, a * dens, phi


MOONDIR = np.array([-0.35, 0.75, 0.55], np.float32)
MOONDIR /= np.linalg.norm(MOONDIR)


def render_steam(f, t_half, shafts_half):
    """premultiplied rgb + alpha at half res."""
    col = np.zeros((HH, HW, 3), np.float32)
    alp = np.zeros((HH, HW), np.float32)
    items = []
    for p in PUFFS:
        c, r, a, phi = puff_state(p, f)
        if a < 0.01:
            continue
        sx, sy, d = S.project(c)
        if d < 0.8:
            continue
        items.append((d, c, r, a, phi, p, sx / 2, sy / 2))
    items.sort(key=lambda it: -it[0])
    hl = S.HEADLAMP
    for d, c, r, a, phi, p, sx, sy in items:
        R = S.F * r / d / 2
        Rx = R * p.get("stretch", 1.0)
        x0, x1 = int(max(0, sx - 1.5 * Rx)), int(min(HW, sx + 1.5 * Rx + 1))
        y0, y1 = int(max(0, sy - 1.5 * R)), int(min(HH, sy + 1.5 * R + 1))
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        w, h = x1 - x0, y1 - y0
        st_x = p.get("stretch", 1.0)
        xs = (np.arange(x0, x1, dtype=np.float32) - sx) / (R * st_x)
        ys = (np.arange(y0, y1, dtype=np.float32) - sy) / R
        qx, qy = np.meshgrid(xs, ys)
        rr = np.sqrt(qx * qx + qy * qy)
        seed = int(p["seed"])
        # billow texture at a scale tied to the puff size
        step = max(0.35, min(2.5, 60.0 / max(R, 1)))
        n1 = tex_patch("coarse", seed % 512 + 0.0, (seed // 512) % 512, w, h, step * 1.3)
        n2 = tex_patch("med", (seed * 7) % 512, (seed * 3) % 512, w, h, step * 2.0)
        edge = rr + 0.7 * (n1 - 0.5) + 0.22 * (n2 - 0.5)
        al = smooth(1.05, 0.62, edge) * a
        # sphere-ish normal, bumped by the billow texture
        nz = np.sqrt(np.clip(1 - np.minimum(rr, 1) ** 2, 0, 1)) + 0.2
        gy, gx = np.gradient(n1 * 2.0 + n2 * 0.6)
        bump = 6.0
        nx = qx - gx * bump
        ny = -qy + gy * bump
        nn = np.sqrt(nx * nx + ny * ny + nz * nz)
        nx, ny, nz_ = nx / nn, ny / nn, nz / nn
        # world-ish position of the surface point
        px = c[0] + qx * r
        py = c[1] - qy * r
        pz = c[2] - nz_ * r * 0.6
        # headlamp: warm, falls off with distance, wraps around, glows through when behind
        lx, ly, lz = hl[0] - px, hl[1] - py, hl[2] - pz
        ld = np.sqrt(lx * lx + ly * ly + lz * lz) + 1e-3
        ndl = (nx * lx + ny * ly - nz_ * lz) / ld
        warm = (np.clip(ndl, -0.3, 1) + 0.3) / 1.3
        inten = 30.0 / (ld ** 1.6 + 14.0)
        trans = np.exp(-ld / 2.2) * 1.2
        warm = warm * inten + trans
        # moonlight through the roof: cool, top-left lit, gated by shafts
        mdl = nx * MOONDIR[0] + ny * MOONDIR[1] - nz_ * MOONDIR[2]
        sh = shafts_half[y0:y1, x0:x1]
        cool = np.clip(mdl * 0.8 + 0.25, 0, 1.1) * (0.25 + 1.2 * sh)
        # lamps hanging at y~7: soft amber from above for low steam
        dl2 = ((S.LAMPS - c[None]) ** 2).sum(-1)
        irr = float((1.0 / (dl2 + r * r + 4.0)).sum()) * 9.0
        amber = irr * (0.55 + 0.45 * np.clip(-ny * 0.5 + 0.5 + nz_ * 0.3, 0, 1.2))
        shadow = 0.55 + 0.45 * np.clip(1 - qy * 0.6, 0, 1.2)
        rgb = (warm[..., None] * np.array([1.0, 0.50, 0.17], np.float32)
               + cool[..., None] * np.array([0.30, 0.42, 0.75], np.float32) * 0.35
               + amber[..., None] * np.array([1.0, 0.62, 0.30], np.float32) * 0.5
               + np.array([0.022, 0.03, 0.085], np.float32)) * shadow[..., None]
        # depth test against geometry
        vis = smooth(d - 2.0, d + 1.0, t_half[y0:y1, x0:x1])
        al = al * vis
        col[y0:y1, x0:x1] = col[y0:y1, x0:x1] * (1 - al[..., None]) + rgb * al[..., None]
        alp[y0:y1, x0:x1] = alp[y0:y1, x0:x1] * (1 - al) + al
    return col, alp


def shaft_field(f):
    """crisp diagonal moon shafts radiating from the moon's vanishing point (full res, cheap)."""
    mx, my, _ = S.project(S.CAM + MOONDIR * 1000)
    yy, xx = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
    ang = np.arctan2(xx - mx, yy - my)
    a = (ang - 0.05) * 30.0
    # a few broad bands with sharp edges + thinner ones, gated by the iron ribs
    n = np.zeros_like(ang)
    rng = np.random.default_rng(5)
    for k in range(9):
        c = rng.uniform(-6, 18)
        wdt = rng.uniform(0.4, 1.6)
        n += smooth(wdt, wdt * 0.7, np.abs(a - c)) * rng.uniform(0.4, 1.0)
    flick = 0.9 + 0.1 * math.sin(2 * math.pi * f / NF * 3)
    dist = np.hypot(xx - mx, yy - my)
    n = n * smooth(2100, 500, dist) * flick
    return np.clip(n, 0, 1.2)


# ------------------------------------------------------------------ steam horses
NHORSE = 5
HRNG = np.random.default_rng(21)
HORSES = [dict(off=i / NHORSE, lane=HRNG.uniform(-1, 1), ht=[-1.0, 0.8, -0.3, 1.0, -0.6][i], gal=HRNG.uniform(),
               seed=int(HRNG.integers(0, 10 ** 6)), size=HRNG.uniform(0.85, 1.1)) for i in range(NHORSE)]


def horse_state(hs, f):
    phi = ((2 * f / NF) + hs["off"]) % 1.0
    s0 = np.array([-0.6 + 0.8 * hs["lane"], 7.5 + 2.6 * hs["ht"], S.LOCO_Z + 9.0], np.float32)
    s1 = np.array([8.5 + 1.5 * hs["lane"], 4.0 + 2.6 * hs["ht"], 6.0 + 1.5 * hs["lane"]], np.float32)
    e = phi ** 1.15
    pos = s0 + (s1 - s0) * e
    pos[1] += 0.9 * math.sin(math.pi * e)
    gal = (f / 15.0 + hs["gal"]) % 1.0
    return pos, phi, gal


def render_horses(f):
    """returns full-res luminous horse layer (rgb add, alpha), trail mask, and per-horse info."""
    layer = np.zeros((H, W, 3), np.float32)
    alpha = np.zeros((H, W), np.float32)
    trail = np.zeros((H, W), np.float32)
    infos = []
    order = sorted(HORSES, key=lambda hs: -horse_state(hs, f)[0][2])
    hx, hy, _ = S.project(S.HEADLAMP)
    for hs in order:
        pos, phi, gal = horse_state(hs, f)
        sx, sy, d = S.project(pos)
        if d < 1.0:
            continue
        scale = S.F * 2.7 * hs["size"] / d
        # velocity on screen (for trail direction)
        pos2, _, _ = horse_state(hs, f + 1)
        sx2, sy2, _ = S.project(pos2)
        vx, vy = sx2 - sx, sy2 - sy
        life = sm(0.0, 0.2, phi) * (1 - sm(0.80, 1.0, phi))
        if life < 0.01:
            continue
        pad = int(scale * 1.3)
        bx0, by0 = int(sx - pad * 1.2), int(sy - pad * 1.25)
        bx1, by1 = int(sx + pad * 1.0), int(sy + pad * 0.35)
        cx0, cy0, cx1, cy1 = max(bx0, 0), max(by0, 0), min(bx1, W), min(by1, H)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        cw, ch = bx1 - bx0, by1 - by0
        im = Image.new("L", (cw, ch), 0)
        draw_horse(im, sx - bx0, sy - by0, scale, gal, seed=hs["seed"])
        m = np.asarray(im).astype(np.float32) / 255.0
        m = m[cy0 - by0:cy1 - by0, cx0 - bx0:cx1 - bx0]
        hh, ww = m.shape
        sig = max(1.0, scale * 0.012)
        mb = ndi.gaussian_filter(m, sig)
        # steam texture inside the body + dissolving edges
        st = max(0.4, min(3.0, 260.0 / scale))
        n1 = tex_patch("med", hs["seed"] % 512 - f * 3, 0, ww, hh, st)
        n2 = tex_patch("fine", (hs["seed"] * 5) % 512 - f * 5, 100, ww, hh, st * 2)
        dissolve = 0.15 + 0.85 * (1 - life)
        dens = np.clip((mb - 0.25 * (n1 - 0.5) - dissolve * n2 * 0.9) * 1.6, 0, 1) * life * smooth(0.02, 0.2, mb)
        # rim/form light: gradient of a broader blur, lit from the headlamp (lower-left behind)
        mg = ndi.gaussian_filter(m, max(1.5, scale * 0.035))
        gy, gx = np.gradient(mg)
        lx, ly = hx - sx, hy - sy
        ln = math.hypot(lx, ly) + 1e-3
        warm_rim = np.clip(-(gx * lx + gy * ly) / ln * scale * 0.09, 0, 1)
        cool_rim = np.clip((gy * 1.0 + gx * 0.4) * scale * 0.07, 0, 1)   # top edges
        glow = ndi.gaussian_filter(m, max(2.0, scale * 0.10)) * life
        dist_l = math.hypot(sx - hx, sy - hy)
        warmth = 0.45 + 0.9 * math.exp(-dist_l / 500.0)
        yy_ = (np.arange(hh, dtype=np.float32)[:, None] + cy0 - sy) / scale
        core_i = (0.25 + 0.75 * np.clip(n1 * 1.4 - 0.2, 0, 1) ** 1.5) * (0.75 + 0.5 * np.clip(-yy_ - 0.3, 0, 1))
        fib = tex_patch("fine", hs["seed"] % 512 - f * 9, 50, ww, hh, st * 2.5, st * 0.25)
        core_i = core_i * (0.6 + 0.6 * fib)
        core = core_i[..., None] * np.array([1.0, 0.80, 0.58], np.float32) * 0.95
        rgb = (core * dens[..., None]
               + warm_rim[..., None] * dens[..., None] * np.array([1.0, 0.42, 0.10], np.float32) * 3.2 * warmth
               + cool_rim[..., None] * dens[..., None] * np.array([0.45, 0.65, 1.0], np.float32) * 1.6
               + glow[..., None] * np.array([1.0, 0.55, 0.25], np.float32) * 0.35)
        sl = (slice(cy0, cy1), slice(cx0, cx1))
        a_new = np.clip(dens * 0.9, 0, 1)
        layer[sl] = layer[sl] * (1 - a_new[..., None]) + rgb
        alpha[sl] = np.maximum(alpha[sl], a_new)
        # trail: smear the mask backwards along the motion
        tr = np.zeros_like(mb)
        nsteps = 10
        for k in range(1, nsteps + 1):
            dx = -vx / max(1e-3, math.hypot(vx, vy)) * k * scale * 0.06
            dy = -vy / max(1e-3, math.hypot(vx, vy)) * k * scale * 0.06
            tr = np.maximum(tr, ndi.shift(mb, (dy, dx), order=0, prefilter=False) * (1 - k / (nsteps + 1)))
        trail[sl] = np.maximum(trail[sl], tr * (0.35 + 0.65 * life + 0.6 * sm(0.75, 1.0, phi)))
        infos.append(dict(sx=sx, sy=sy, scale=scale, vx=vx, vy=vy, phi=phi))
    return layer, alpha, trail, infos


# ------------------------------------------------------------------ glitch brushwork
def lum(img):
    return img[..., 0] * 0.3 + img[..., 1] * 0.55 + img[..., 2] * 0.15


def sort_rows(img, mask, seglen, descending, rowseed):
    """pixel-sort each row inside runs of `mask`, runs broken every ~seglen px."""
    Hh, Ww = mask.shape
    r = np.arange(Hh)
    L = seglen[0] + (S.hash2(r, rowseed) * (seglen[1] - seglen[0])).astype(np.int64)
    off = (S.hash2(r, rowseed + 1) * 997).astype(np.int64)
    c = np.arange(Ww)
    brk = ((c[None, :] + off[:, None]) % L[:, None]) == 0
    prev = np.zeros_like(mask)
    prev[:, 1:] = mask[:, :-1]
    start = mask & (~prev | brk)
    newseg = start | ~mask
    newseg[:, 0] = True
    sid = np.cumsum(newseg.ravel()).astype(np.float64)
    lm = lum(img).ravel().astype(np.float64)
    lm = lm / (lm.max() + 1e-6)
    key = sid + (1 - lm if descending else lm) * 0.999
    order = np.argsort(key, kind="stable")
    flat = img.reshape(-1, 3)
    return flat[order].reshape(img.shape)


def block_dabs(img, mask, bs, f, strength):
    """JPEG-like dabs: each block keeps only its DC + first horizontal/vertical cosine terms
    (a soft shaded dab with a direction), with its colour pushed toward its own warm/cool pole."""
    Hh, Ww = mask.shape
    hb, wb = Hh // bs, Ww // bs
    im = img[:hb * bs, :wb * bs]
    B = im.reshape(hb, bs, wb, bs, 3)
    k = (np.arange(bs, dtype=np.float32) + 0.5) * np.pi / bs
    cb = np.cos(k)
    nrm = (cb * cb).sum()
    dc = B.mean((1, 3))
    ay = np.einsum("ibjxc,b->ijc", B, cb) / (nrm * bs)
    ax = np.einsum("ibjxc,x->ijc", B, cb) / (nrm * bs)
    bi, bj = np.mgrid[0:hb, 0:wb]
    ph = (S.hash2(bi, bj + 77) * 10).astype(np.int64)
    epoch = ((f + ph) // 10) % 15
    h1 = S.hash2(bi * 31 + epoch, bj * 17 + 5)
    h2 = S.hash2(bi * 13 + epoch, bj * 29 + 9)
    L = (dc * np.array([0.3, 0.55, 0.15], np.float32)).sum(-1, keepdims=True)
    warmness = (dc[..., 0] - dc[..., 2]) / (L[..., 0] + 1e-3)
    pwarm = np.clip(0.5 + warmness * 0.8, 0.12, 0.88)
    iswarm = h1 < pwarm
    warm = np.array([1.16, 0.98, 0.76], np.float32)
    cool = np.array([0.72, 0.90, 1.38], np.float32)
    tint = np.where(iswarm[..., None], warm, cool)
    tint = 1 + (tint - 1) * (0.35 + 0.75 * h2[..., None])
    dc2 = L + (dc - L) * 1.1
    dc2 = dc2 * tint
    rec = (dc2[:, None, :, None, :] + ay[:, None, :, None, :] * cb[None, :, None, None, None]
           + ax[:, None, :, None, :] * cb[None, None, None, :, None])
    rec = np.maximum(rec, 0).reshape(hb * bs, wb * bs, 3)
    mk = mask[:hb * bs, :wb * bs].reshape(hb, bs, wb, bs).mean((1, 3))
    w = np.repeat(np.repeat(mk * strength * (h2 > 0.15), bs, 0), bs, 1)[..., None]
    out = img.copy()
    out[:hb * bs, :wb * bs] = im * (1 - w) + rec * w
    return out


def mosh_warp(prev, mvx, mvy, bs):
    """warp previous frame by per-block integer motion vectors (datamosh prediction)."""
    yy, xx = np.mgrid[0:H, 0:W]
    bx = np.minimum(xx // bs, mvx.shape[1] - 1)
    by = np.minimum(yy // bs, mvx.shape[0] - 1)
    sx = np.clip(xx - mvx[by, bx], 0, W - 1)
    sy = np.clip(yy - mvy[by, bx], 0, H - 1)
    return prev[sy, sx]


def shift_x(a, s):
    if s == 0:
        return a
    out = np.empty_like(a)
    if s > 0:
        out[:, s:] = a[:, :-s]
        out[:, :s] = a[:, :1]
    else:
        out[:, :s] = a[:, -s:]
        out[:, s:] = a[:, -1:]
    return out


# ------------------------------------------------------------------ frame
class Painter:
    def __init__(self):
        self.c = load_cache()
        c = self.c
        self.t_half = c["t"][::2, ::2].copy()
        self.prev = None
        self.hl = S.project(S.HEADLAMP)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.yy, self.xx = yy, xx
        hx, hy, _ = self.hl
        dl = np.hypot(xx - hx, yy - hy)
        self.dl = dl
        # haze glow around the headlamp (in-scattering), anisotropic: wider sideways
        self.halo = (np.exp(-np.hypot((xx - hx) * 0.7, (yy - hy)) / 200.0) * 0.18
                     + np.exp(-dl / 55.0) * 0.8 + np.exp(-dl / 26.0) * 2.0 + np.exp(-dl / 12.0) * 8.0)
        self.col_thr = 0.45 + 0.9 * (tex_patch("coarse", 0, 0, W, H, 0.25, 1.2) - 0.5)
        self.flare = np.exp(-np.abs(yy - hy) / 3.0) * np.exp(-np.abs(xx - hx) / 260.0) * 1.2
        rl = [S.project([-0.95, 0.35, S.LOCO_Z - 0.65]), S.project([0.95, 0.35, S.LOCO_Z - 0.65])]
        self.redl = sum(np.exp(-np.hypot(xx - a, yy - b) / 4.0) * 2.0 + np.exp(-np.hypot(xx - a, yy - b) / 25.0) * 0.12 for a, b, _ in rl)

    def paint(self, f):
        c = self.c
        tm = {}
        t0 = time.time()
        # light flicker: periodic over the loop (multiples of loop frequency)
        ph = 2 * math.pi * f / NF
        flick = 1.0 + 0.05 * math.sin(ph * 7) + 0.035 * math.sin(ph * 13 + 1.0) + 0.06 * max(0, math.sin(ph * 4 + 0.5)) ** 12
        img = c["base"] * (1.0 + 0.04 * math.sin(ph * 5)) + c["head"] * flick
        # atmospheric haze by depth (deep blue), plus the headlamp halo in the haze
        fog = 1 - np.exp(-c["t"] / 75.0)
        img = img * (1 - fog[..., None]) + (S.NAVY * 0.6)[None, None] * fog[..., None]
        shafts = shaft_field(f)
        sh_full = np.repeat(np.repeat(shafts, 4, 0), 4, 1)[:H, :W]
        sh_half = sh_full[::2, ::2]
        tm["base"] = time.time() - t0
        t0 = time.time()
        scol, salp = render_steam(f, self.t_half, sh_half)
        scol = ndi.zoom(scol, (2, 2, 1), order=1)[:H, :W]
        salp = ndi.zoom(salp, 2, order=1)[:H, :W]
        tm["steam"] = time.time() - t0
        t0 = time.time()
        # shafts in the air: visible in haze, much stronger in steam
        air = (0.10 * fog + 0.9 * salp) * sh_full * smooth(1250, 300, self.yy)
        img = img * (1 - salp[..., None]) + scol
        img += air[..., None] * np.array([0.30, 0.42, 0.75], np.float32) * 0.22
        # headlamp: the focal light
        halo = self.halo * flick * (0.6 + 0.6 * salp)
        img += halo[..., None] * np.array([1.0, 0.48, 0.16], np.float32) * 0.55
        img += (self.flare * flick)[..., None] * np.array([1.0, 0.6, 0.3], np.float32) * 0.6
        img += self.redl[..., None] * np.array([1.0, 0.08, 0.04], np.float32) * (0.9 + 0.1 * math.sin(ph * 9))
        # horses
        hl, ha, trail, infos = render_horses(f)
        img = img * (1 - 0.55 * ha[..., None]) + hl
        tm["horses"] = time.time() - t0
        t0 = time.time()
        # wet floor reflection (screen-space), vertically smeared like rippled stone
        rip = (tex_patch("fine", 0, f * 2, W, H, 1.0) - 0.5) * 14
        rx = np.clip(c["rx"] + rip, 0, W - 1)
        ry = np.clip(c["ry"], 0, H - 1)
        refl = np.stack([ndi.map_coordinates(img[..., k], [ry, rx], order=1, mode="nearest") for k in range(3)], -1)
        refl = ndi.uniform_filter1d(refl, 9, axis=0)
        img = img + refl * c["wet"][..., None] * 0.9
        tm["refl"] = time.time() - t0
        t0 = time.time()
        img = self.glitch(img, f, salp, trail, ha, infos, tm)
        tm["glitch"] = time.time() - t0
        self.tm = tm
        return img

    def glitch(self, img, f, salp, trail, ha, infos, tm):
        L = lum(img)
        hx, hy, _ = self.hl
        # ---- datamosh: previous output warped by block motion vectors, bleeding in steam + trails
        bs = 16
        hb, wb = (H + bs - 1) // bs, (W + bs - 1) // bs
        bi, bj = np.mgrid[0:hb, 0:wb]
        bcx, bcy = bj * bs + 8 - hx, bi * bs + 8 - hy
        # steam drifts up and outward from the loco; quantised, with random block jitter
        mvx = np.round(bcx / (np.hypot(bcx, bcy) + 50) * 3 + (S.hash2(bi, bj + 3) - 0.5) * 4).astype(np.int64)
        mvy = np.round(-3 - (S.hash2(bi + 5, bj) * 4)).astype(np.int64)
        # behind horses the vectors follow the gallop
        trb = trail[::bs, ::bs][:hb, :wb]
        if infos:
            vx = np.mean([i["vx"] for i in infos])
            vy = np.mean([i["vy"] for i in infos])
            mvx = np.where(trb > 0.15, np.round(vx * 0.8).astype(np.int64), mvx)
            mvy = np.where(trb > 0.15, np.round(vy * 0.8).astype(np.int64), mvy)
        if self.prev is not None:
            warped = mosh_warp(self.prev, mvx, mvy, bs)
            sb = ndi.zoom(np.maximum(salp, trail * 0.9)[::bs, ::bs], bs, order=0)[:H, :W]
            sel = S.hash2(bi + f * 3, bj * 7 + f) > 0.35
            selm = np.repeat(np.repeat(sel, bs, 0), bs, 1)[:H, :W]
            w = np.clip(sb * 0.62, 0, 0.62) * selm
            # mosh keeps the brighter of the two, like smeared I-frame-less light
            img = img * (1 - w[..., None]) + np.maximum(img, warped * 0.97) * w[..., None]
        # ---- faint mosaic over everything (the medium's canvas texture), stronger on wet reflections
        img = block_dabs(img, np.full((H, W), 0.3, np.float32) + 0.5 * np.clip(self.c["wet"] * 2, 0, 1), 8, f + 11, 1.0)
        # ---- broken-colour block dabs in steam and glow
        dabm = np.clip(salp * 1.2, 0, 1) * smooth(0.03, 0.15, L)
        gy_, gx_ = np.gradient(np.log(L[::4, ::4] + 0.02))
        Ed = np.repeat(np.repeat(ndi.gaussian_filter(np.hypot(gx_, gy_), 2), 4, 0), 4, 1)[:H, :W] * 8
        img = block_dabs(img, dabm * (Ed > 0.5), 8, f, 0.8)
        img = block_dabs(img, dabm * (Ed <= 0.5), 16, f + 3, 0.7)
        dabm2 = smooth(0.4, 0.9, salp) * smooth(0.3, 1.5, L)
        img = block_dabs(img, dabm2, 24, f + 5, 0.35)
        # ---- vertical pixel sort: steam rising as tall bright strokes
        L = lum(img)
        thr = self.col_thr
        Ls = L[::2, ::2]
        gy, gx = np.gradient(np.log(Ls + 0.02))
        E = ndi.gaussian_filter(np.hypot(gx, gy), 5)
        E = np.repeat(np.repeat(E, 2, 0), 2, 1)[:H, :W]
        vm = (salp > 0.2) & (E > thr * 0.12) & (L > 0.05) & (L < 8.0) & (ha < 0.2)
        vm &= (self.yy < hy - 120 + 260 * self.col_thr) & (self.dl > 110)
        k3 = 3
        imt = np.ascontiguousarray(img[:, ::k3].transpose(1, 0, 2))
        srt = sort_rows(imt, np.ascontiguousarray(vm[:, ::k3].T), (50, 300), True, 101)
        srt = np.repeat(np.ascontiguousarray(srt.transpose(1, 0, 2)), k3, 1)[:, :W]
        wv = (smooth(0.15, 0.5, salp) * 0.92 * vm)[..., None]
        wv = ndi.uniform_filter1d(wv, 3, axis=1)
        img = img * (1 - wv) + srt * wv
        # ---- horizontal sort in the horses' wake: speed strokes
        img = img + (trail * (1 - ha))[..., None] * np.array([1.0, 0.7, 0.45], np.float32) * 0.18
        L = lum(img)
        hm = (trail > 0.2) & (L > 0.05) & (ha < 0.15)
        img = sort_rows(img, hm, (60, 300), False, 303)
        # ---- wet-floor reflections: vertical sort, bright downward
        fl = (self.c["wet"] > 0.05) & (L > 0.12)
        imt = np.ascontiguousarray(img.transpose(1, 0, 2))
        srt = sort_rows(imt, np.ascontiguousarray(fl.T), (20, 120), True, 505)
        img = np.ascontiguousarray(srt.transpose(1, 0, 2))
        # ---- channel shift around bright light: orange/cyan vibration
        Lb = ndi.gaussian_filter(lum(img)[::4, ::4], 6)
        cw = np.clip(np.repeat(np.repeat(Lb, 4, 0), 4, 1)[:H, :W] * 0.8, 0, 1)
        s = 4
        r = shift_x(img[..., 0], s)
        b = shift_x(img[..., 2], -s)
        img[..., 0] = img[..., 0] * (1 - cw) + r * cw
        img[..., 2] = img[..., 2] * (1 - cw) + b * cw
        # ---- scanline tearing: a few bands near the light, periodic per frame
        rng = np.random.default_rng(1000 + f % NF)
        ntear = rng.integers(0, 3) if rng.random() < 0.6 else 0
        for _ in range(ntear):
            y0 = int(hy + rng.normal(0, 120))
            hgt = int(rng.integers(2, 16))
            dx = int(rng.normal(0, 30))
            xa = int(max(0, hx + rng.normal(0, 200) - 300))
            xb = int(min(W, xa + rng.integers(200, 700)))
            y0 = max(0, min(H - 1, y0))
            y1 = min(H, y0 + hgt)
            band = img[y0:y1, xa:xb]
            img[y0:y1, xa:xb] = np.roll(band, dx, axis=1) * (1.0 + 0.08 * rng.random())
        self.prev = img.copy()
        return img


def finish(img, f):
    """bloom, tonemap, grade, grain -> uint8"""
    small = img[::4, ::4]
    bl = ndi.gaussian_filter(small, (8, 8, 0)) * 0.5 + ndi.gaussian_filter(small, (30, 30, 0)) * 0.5
    bl = ndi.zoom(bl, (4, 4, 1), order=1)[:H, :W]
    x = img + bl * 0.35
    x = x * 1.25
    x = x / (1 + x * 0.7)
    x = np.clip(x, 0, None)
    # grade: saturate, shadows toward navy, highlights toward warm cream
    L = lum(x)[..., None]
    x = L + (x - L) * 1.3
    x = x * (1 + (np.array([1.06, 1.0, 0.86], np.float32) - 1) * smooth(0.25, 0.9, L))
    x = x + np.array([0.003, 0.008, 0.028], np.float32) * (1 - smooth(0.0, 0.25, L))
    x = np.clip(x, 0, None)
    x = np.clip(x, 0, 1) ** (1 / 2.2)
    yy = np.arange(H, dtype=np.float32)[:, None] / H
    xx = np.arange(W, dtype=np.float32)[None, :] / W
    vig = 1 - 0.35 * ((xx - 0.42) ** 2 * 1.6 + (yy - 0.55) ** 2 * 1.4)
    x = x * vig[..., None]
    rng = np.random.default_rng(f)
    x = x + (rng.random((H, W, 1), dtype=np.float32) - 0.5) / 255 * 3
    return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


if __name__ == "__main__":
    import sys
    f = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    warm = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, "work", "still_%03d.png" % f)
    t0 = time.time()
    p = Painter()
    print("init", time.time() - t0)
    for k in range(warm, 0, -1):
        p.paint((f - k) % NF)
    t0 = time.time()
    img = p.paint(f)
    print("frame", time.time() - t0, p.tm)
    Image.fromarray(finish(img, f)).save(out)
    print(out)
