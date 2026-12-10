"""Shadow theatre: composite leather puppets on a backlit cloth screen, film it."""
import sys, time, os, pickle, subprocess
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from lib import W, H, fbm, loopnoise, warp3, rod_draw
import scene as S
import whale as WH
import waves as WV

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
OUT = os.path.join(HERE, 'out')
PERIOD = 5.0
TAU = 2 * np.pi


def sw(k, t, ph=0.0):
    return np.sin(TAU * k * t / PERIOD + ph)


def cw(k, t, ph=0.0):
    return np.cos(TAU * k * t / PERIOD + ph)

# --------------------------------------------------------------------------- scene graph


def A_rot(c, deg, d=(0, 0)):
    a = np.radians(deg)
    ca, sa = np.cos(a), np.sin(a)
    R = np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]])
    T1 = np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]])
    T2 = np.array([[1, 0, c[0] + d[0]], [0, 1, c[1] + d[1]], [0, 0, 1]])
    return T2 @ R @ T1


class Node:
    def __init__(self, part, pivot, pose, parent=None, z=None, zlift=None):
        self.part, self.pivot, self.pose, self.parent = part, pivot, pose, parent
        self.z = z or (lambda t: 0.0)
        self.zlift = zlift or (lambda t: 0.0)

    def M(self, t):
        dx, dy, ang = self.pose(t)
        m = A_rot(self.pivot, ang, (dx, dy))
        return (self.parent.M(t) @ m) if self.parent else m


def jit(t, seed, amp):
    """puppeteer's hand tremor (periodic)."""
    return amp * loopnoise(t, seed, 6, 16, slope=0.8)


def build_scene():
    cache = os.path.join(WORK, 'parts.pkl')
    if os.path.exists(cache) and os.path.getmtime(cache) > max(os.path.getmtime(os.path.join(HERE, f)) for f in ('scene.py', 'lib.py', 'whale.py', 'waves.py')):
        with open(cache, 'rb') as f:
            parts = pickle.load(f)
    else:
        t0 = time.time()
        parts = {}
        parts['whale'] = WH.build_whale()
        parts['fin'] = WH.build_fin()
        parts['flukes'] = WH.build_flukes()
        parts['spout'] = WH.build_spout()
        parts['waveA'] = WV.build_wave('waveA', 1250, 1930, 215, 100, 21, 'jade', 'jade', phase=10, foam='saffron')
        parts['waveB'] = WV.build_wave('waveB', 1480, 1930, 265, 122, 22, 'indigo', 'indigo', phase=120, foam='jade')
        parts['boat'] = S.build_boat()
        parts['rower'] = S.build_rower()
        parts['arm'] = S.build_arm()
        parts['oar'] = S.build_oar()
        parts['cloudR'] = S.build_cloud('cloudR', (905, 1030), 0.95, 31, 'saffron')
        parts['cloudL'] = S.build_cloud('cloudL', (170, 830), 0.8, 32, 'red', flip=True)
        print('parts built in %.1fs' % (time.time() - t0), file=sys.stderr)
        with open(cache, 'wb') as f:
            pickle.dump(parts, f)
    p = parts
    nodes = {}
    nodes['whale'] = Node(p['whale'], (620, 470),
                          lambda t: (5 * sw(1, t, 2.0) + jit(t, 101, 0.6), 8 * sw(1, t, 1.0) + jit(t, 102, 0.6), 1.1 * sw(1, t) + jit(t, 103, 0.08)))
    nodes['fin'] = Node(p['fin'], WH.FIN_PIVOT,
                        lambda t: (0, 0, 4 + 11 * sw(1, t, 0.6) + 2.0 * sw(2, t, 1.1) + jit(t, 104, 0.3)), nodes['whale'],
                        zlift=lambda t: 16 + 14 * abs(cw(1, t, 0.6)))
    nodes['flukes'] = Node(p['flukes'], WH.FLUKE_PIVOT,
                           lambda t: (0, 0, 10 * sw(1, t, -0.9) + jit(t, 105, 0.3)), nodes['whale'],
                           zlift=lambda t: 8 + 10 * abs(cw(1, t, -0.9)))
    nodes['spout'] = Node(p['spout'], WH.BLOWHOLE, lambda t: (0, 0, 3.5 * sw(1, t, 1.7) + 1.2 * sw(2, t, 0.3) + jit(t, 113, 0.2)), nodes['whale'],
                          zlift=lambda t: 14 + 6 * abs(cw(1, t, 1.7)))
    nodes['cloudL'] = Node(p['cloudL'], (170, 830), lambda t: (6 * sw(1, t, 3.0), 5 * sw(1, t, 0.4), 1.5 * sw(1, t, 1.0) + jit(t, 106, 0.15)),
                           z=lambda t: 9 + 3 * sw(1, t, 0.2))
    nodes['cloudR'] = Node(p['cloudR'], (905, 1030), lambda t: (-8 * sw(1, t, 1.3), 6 * sw(1, t, 2.4), -1.8 * sw(1, t, 2.0) + jit(t, 107, 0.15)),
                           z=lambda t: 5 + 3 * sw(1, t, 1.2))
    nodes['waveA'] = Node(p['waveA'], (540, 1450), lambda t: (12 * sw(1, t), 6 * sw(2, t, 0.8), 1.6 * sw(2, t) + jit(t, 108, 0.1)))
    nodes['waveB'] = Node(p['waveB'], (540, 1700), lambda t: (-14 * sw(1, t, 0.6), 7 * sw(2, t, 2.2), -1.8 * sw(2, t, 1.4) + jit(t, 109, 0.1)), z=lambda t: 4.0)
    nodes['boat'] = Node(p['boat'], S.BOAT_C, lambda t: (3 * sw(1, t, 1), 8 + 6 * sw(2, t, 1.6) + jit(t, 111, 0.4), 3.5 * sw(2, t, 0.4) + jit(t, 112, 0.3)), nodes['waveA'])
    nodes['rower'] = Node(p['rower'], (265, 1234), lambda t: (0, 0, 3.0 * sw(3, t, 0.3)), nodes['boat'])
    nodes['oar'] = Node(p['oar'], S.OARLOCK, lambda t: (0, 0, 9 * sw(3, t)), nodes['boat'])

    def arm_pose(t):
        # make the hand follow the oar handle
        hand = np.array([300, 1188, 1.0])
        Mo = nodes['oar'].M(t)
        Mr = nodes['rower'].M(t)
        target = np.linalg.solve(Mr, Mo @ hand)[:2]
        sh = np.array(S.ROWER_SHOULDER)
        a1 = np.arctan2(*(target - sh)[::-1]); a0 = np.arctan2(*(hand[:2] - sh)[::-1])
        return (0, 0, np.degrees(a1 - a0))
    nodes['arm'] = Node(p['arm'], S.ROWER_SHOULDER, arm_pose, nodes['rower'])

    order = ['waveB', 'waveA', 'cloudL', 'cloudR', 'whale', 'spout', 'flukes', 'fin', 'boat', 'oar', 'rower', 'arm']
    rods = [  # node, attach (rest coords), bottom end function
        ('whale', (585, 520), lambda t: (470 + 30 * sw(1, t, 2.0), 2250)),
        ('whale', (975, 700), lambda t: (1060 + 25 * sw(1, t, 2.3), 2250)),
        ('fin', tuple(WH.T((612, 1022))), lambda t: (520 + 40 * sw(1, t, 0.9), 2250)),
        ('boat', (348, 1258), lambda t: (300 + 15 * sw(2, t, 1.6), 2250)),
        ('arm', (300, 1188), lambda t: (430 + 25 * sw(3, t), 2250)),
        ('waveA', (720, 1330), lambda t: (820, 2250)),
        ('waveB', (160, 1620), lambda t: (110, 2250)),
        ('cloudR', (915, 1060), lambda t: (1030, 2250)),
        ('cloudL', (170, 860), lambda t: (-120, 2250)),
    ]
    return nodes, order, rods

# --------------------------------------------------------------------------- static screen & stage

SILL_Y = 1850
TOP_Y = 34


def build_static():
    cache = os.path.join(WORK, 'static.npz')
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(__file__):
        z = np.load(cache)
        return {k: z[k] for k in z.files}
    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # --- woven cotton: warp (vertical) and weft (horizontal) threads
    def threads(n_px, period, n_len, seed):
        r = np.random.default_rng(seed)
        nth = int(n_px / period) + 3
        centers = np.arange(nth) * period + r.normal(0, 0.18 * period, nth).cumsum() * 0.15
        centers -= centers[0] + period
        thick = 0.62 + 0.10 * r.standard_normal(nth)
        # slubs along the thread
        sl = fbm((nth, n_len), seed + 1, 1.2)
        slub = 1 + 0.18 * sl + 0.25 * np.clip(fbm((nth, n_len), seed + 2, 0.3) - 2.2, 0, None)
        return centers, thick, slub
    def coverage(coord, other, centers, thick, slub, period):
        idx = np.clip(np.searchsorted(centers, coord) - 1, 0, len(centers) - 2)
        best = np.zeros_like(coord)
        for off in (0, 1):
            i = idx + off
            d = np.abs(coord - centers[i]) / period
            w = thick[i] * slub[i, other.astype(int)]
            prof = np.clip(1 - (d / (0.5 * w)) ** 2, 0, 1) ** 0.6
            best = np.maximum(best, prof)
        return best
    pw, pf = 3.3, 3.05
    cw_, tw, sw_ = threads(W, pw, H, 50)
    cf, tf, sf = threads(H, pf, W, 60)
    warp = coverage(xx, yy, cw_, tw, sw_, pw)
    weft = coverage(yy, xx, cf, tf, sf, pf)
    # plain weave over/under: crossings alternate which thread is thicker on top
    ix = np.clip(np.searchsorted(cw_, xx) - 1, 0, None); iy = np.clip(np.searchsorted(cf, yy) - 1, 0, None)
    par = ((ix + iy) % 2).astype(np.float32)
    dens = np.maximum(warp * (0.85 + 0.15 * par), weft * (1 - 0.15 * par))
    dens = ndi.gaussian_filter(dens, 0.45)
    cloth = 1.0 - 0.30 * dens + 0.06 * (1 - dens) ** 2
    # uneven density, faint water stains, a little sagging
    low = fbm((H, W), 70, 3.0)
    cloth *= 1 + 0.035 * low
    st = fbm((H, W), 71, 2.4)
    stain = np.clip((st - 1.6) * 2.5, 0, 1)
    ring = np.clip(1 - np.abs(st - 1.6) * 12, 0, 1)
    cloth *= 1 - 0.05 * stain - 0.06 * ring
    # hem of doubled cloth with stitching, just above the sill
    hem = (yy > SILL_Y - 30) & (yy < SILL_Y)
    cloth = np.where(hem, cloth * 0.72, cloth)
    stitch = (np.abs(yy - (SILL_Y - 26)) < 0.9) & ((xx % 9) < 5.5)
    cloth = np.where(stitch, cloth * 0.55, cloth)
    # top: the cloth is laced to a beam; doubled hem, scalloped by the lacing, tension folds
    LP = 74.0
    xi = np.round((xx - 30) / LP) * LP + 30
    dxl = xx - xi
    hem_bot = TOP_Y + 20 + 5 * np.sin(np.pi * ((xx - 30) % LP) / LP) ** 2
    them = (yy >= TOP_Y) & (yy < hem_bot)
    cloth = np.where(them, cloth * 0.70, cloth)
    tst = (np.abs(yy - (hem_bot - 4)) < 0.9) & ((xx % 9) < 5.5)
    cloth = np.where(tst, cloth * 0.55, cloth)
    ey = TOP_Y + 9
    dy_ = yy - ey
    rr = np.hypot(dxl, dy_)
    ang = np.arctan2(dxl, np.maximum(dy_, 1e-3))
    fold = np.sin(ang * 7.0 + 0.5) * np.exp(-rr / 70.0) * (dy_ > 0) * np.clip(np.abs(ang) < 1.1, 0, 1)
    cloth *= 1 + 0.07 * fold
    ring_ = np.abs(rr - 3.2) < 1.1
    cloth = np.where(ring_, cloth * 0.25, cloth)
    cloth = ndi.gaussian_filter(cloth, 0.35).astype(np.float32)
    # --- the stage sill: dark lacquered wood in front of the screen
    grain = fbm((H, W), 80, 1.0)
    grain = ndi.gaussian_filter1d(grain, 14, axis=1)
    sillc = np.array([0.050, 0.022, 0.009], np.float32)
    sill = sillc[None, None, :] * (1 + 0.25 * grain[..., None])
    # carved meander band, catching the light spilling from the screen
    yb = yy - SILL_Y
    band = (yb > 22) & (yb < 52)
    u = (xx % 30) / 30.0; v = (yb - 22) / 30.0
    meander = ((np.abs(u - 0.5) < 0.12) & (v > 0.2)) | ((np.abs(v - 0.25) < 0.1) & (u > 0.38)) | ((np.abs(u - 0.15) < 0.08) & (v < 0.8)) | ((np.abs(v - 0.85) < 0.08) & (u < 0.6))
    relief = np.where(band & meander, 1.0, 0.0).astype(np.float32)
    relief = ndi.gaussian_filter(relief, 0.8)
    rel = ndi.shift(relief, (-1.2, 0), order=1) - relief
    sill *= (1 + 2.2 * rel[..., None] + 0.4 * relief[..., None])
    lip = np.exp(-((yb - 3) ** 2) / 4.0)
    sill += lip[..., None] * np.array([0.30, 0.17, 0.07])
    sillA = np.clip((yy - SILL_Y) + 0.5, 0, 1).astype(np.float32)
    # top beam (in front of the screen), with the lacing cords wrapped over it
    tb = np.clip(TOP_Y - yy + 0.5, 0, 1)
    beam = sillc[None, None, :] * 0.8 * (1 + 0.3 * grain[..., None])
    beam += np.exp(-((yy - (TOP_Y - 3)) ** 2) / 5.0)[..., None] * np.array([0.16, 0.07, 0.025])
    cord = (np.abs(dxl - 0.25 * (yy - ey)) < 1.3) & (yy < ey - 3)
    cordA = np.where(cord & (yy > TOP_Y - 1), 1.0, 0.0)
    beam = np.where(cord[..., None], np.array([0.09, 0.05, 0.025]) * (0.6 + 0.4 * np.sin(yy / 3.0)[..., None] ** 2), beam)
    sill = np.where((yy < SILL_Y - 200)[..., None], beam, sill)
    sillA = np.maximum(sillA, np.maximum(tb, cordA)).astype(np.float32)
    sillA = ndi.gaussian_filter(sillA, 1.2)
    sill = ndi.gaussian_filter(sill, (1.2, 1.2, 0))
    d = dict(cloth=cloth, sill=sill.astype(np.float32), sillA=sillA)
    np.savez(cache, **d)
    return d


# --------------------------------------------------------------------------- lamp

LAMP0 = (560.0, 650.0)
DLAMP = 820.0


def lamp_state(t):
    I = 1 + 0.05 * loopnoise(t, 11, 8, 45, slope=0.4) + 0.025 * loopnoise(t, 12, 1, 5)
    lx = LAMP0[0] + 3.5 * loopnoise(t, 13, 4, 30)
    ly = LAMP0[1] + 5.0 * loopnoise(t, 14, 4, 30)
    warm = 0.03 * loopnoise(t, 15, 3, 25)
    fr = 48 * (1 + 0.15 * loopnoise(t, 16, 6, 40))
    return I, lx, ly, warm, fr


_grid = None


def lamp_field(t):
    global _grid
    if _grid is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        _grid = (xx + 0.5, yy + 0.5)
    X, Y = _grid
    I, lx, ly, warm, fr = lamp_state(t)
    r2 = (X - lx) ** 2 + (Y - ly) ** 2
    D2 = DLAMP * DLAMP
    E = (D2 / (D2 + r2)) ** 1.5
    fwd = np.exp(-r2 / (2 * (0.30 * DLAMP) ** 2))
    glow = fr * fr / (r2 * 0.8 + fr * fr)
    core = np.exp(-((X - lx) ** 2 / (2 * (fr * 0.35) ** 2) + (Y - ly + fr * 0.3) ** 2 / (2 * (fr * 0.7) ** 2)))
    f = I * (0.30 * E + 0.95 * fwd * E + 0.22 * glow + 0.25 * core)
    col = np.array([1.0, 0.56 - warm, 0.15 - 0.8 * warm], np.float32)
    return f.astype(np.float32), col, (lx, ly)

# --------------------------------------------------------------------------- frame


def render_light(t, nodes, order, rods, static):
    acc = np.ones((H, W, 3), np.float32)
    for name in order:
        nd = nodes[name]
        P = nd.part
        M = nd.M(t)
        z = nd.z(t)
        zl = nd.zlift(t)
        # parallax: a piece lifted off the screen casts its shadow pushed away from the lamp
        corners = np.array([[P.x0, P.y0, 1], [P.x0 + P.w, P.y0, 1], [P.x0, P.y0 + P.h, 1], [P.x0 + P.w, P.y0 + P.h, 1]]).T
        sc = (M @ corners)[:2]
        pad = 4 + 3 * 0.2 * (z + zl)
        xa = int(max(0, np.floor(sc[0].min() - pad))); xb = int(min(W, np.ceil(sc[0].max() + pad)))
        ya = int(max(0, np.floor(sc[1].min() - pad))); yb = int(min(H, np.ceil(sc[1].max() + pad)))
        if xb <= xa or yb <= ya:
            continue
        Mi = np.linalg.inv(M)
        a, b, c = Mi[0]; d, e, f = Mi[1]
        c -= P.x0; f -= P.y0
        out = np.empty((yb - ya, xb - xa, 3), np.float32)
        warp3(P.T, out, float(xa), float(ya), a, b, c, d, e, f, 1.0)
        sig0 = 0.2 * z
        if P.lift is not None and zl > 0:
            lm = np.empty((yb - ya, xb - xa, 1), np.float32)
            warp3(P.lift[..., None], lm, float(xa), float(ya), a, b, c, d, e, f, 0.0)
            lm = lm[..., 0]
            o = 1 - out
            sig1 = 0.2 * (z + zl)
            ob = ndi.gaussian_filter(o, (sig1, sig1, 0))
            om = ndi.gaussian_filter(o, (sig1 * 0.45, sig1 * 0.45, 0))
            lmb = ndi.gaussian_filter(lm, sig1)
            w1 = np.clip(lmb * 2 - 1, 0, 1)[..., None]
            w0 = np.clip(lmb * 2, 0, 1)[..., None]
            o2 = o * (1 - w0) + om * w0
            o2 = o2 * (1 - w1) + ob * w1
            out = 1 - o2
        elif sig0 > 0.3:
            out = 1 - ndi.gaussian_filter(1 - out, (sig0, sig0, 0))
        acc[ya:yb, xa:xb] *= out
    # rods
    for name, att, endf in rods:
        M = nodes[name].M(t)
        p = M @ np.array([att[0], att[1], 1.0])
        ex, ey = endf(t)
        rod_draw(acc, float(p[0]), float(p[1]), float(ex), float(ey), 2.4, 0.5, 0.0075, 0.85)
    # the cloth itself softens everything pressed against it a touch
    acc = ndi.gaussian_filter(acc, (0.7, 0.7, 0))
    f, col, _ = lamp_field(t)
    light = acc * f[..., None] * col[None, None, :] * static['cloth'][..., None]
    return light


def post(light, static, t, frame_seed, exposure=4.6):
    img = light * exposure
    # stage sill in front of the screen (lit only by spill)
    I = lamp_state(t)[0]
    A = static['sillA'][..., None]
    img = img * (1 - A) + static['sill'] * I * A
    # lens vignette
    yy, xx = _grid
    r2 = ((xx - W / 2) / (W / 2)) ** 2 * 0.55 + ((yy - H / 2) / (H / 2)) ** 2 * 0.75
    img *= (1 - 0.22 * r2)[..., None]
    # bloom / halation (on a quarter-size image)
    small = img[::4, ::4]
    hi = np.clip(small - 1.6, 0, None)
    b1 = ndi.gaussian_filter(hi, (3, 3, 0))
    b2 = ndi.gaussian_filter(small, (14, 14, 0))
    bl = 0.16 * b1 * np.array([1.0, 0.8, 0.55]) + 0.06 * b2 * np.array([1.0, 0.75, 0.5])
    bl = np.repeat(np.repeat(bl, 4, 0), 4, 1)[:H, :W]
    bl = ndi.uniform_filter(bl, (4, 4, 1))
    img = img + bl
    # filmic tone curve (per channel; highlights roll off to cream)
    img = np.clip(img, 0, None)
    a = 1.25
    tm = 1 - np.exp(-a * img)
    tm = tm / (1 - np.exp(-a * 2.4))
    tm = np.clip(tm, 0, 1)
    out = tm ** (1 / 2.1)
    # grain
    rng = np.random.default_rng(frame_seed)
    g = rng.standard_normal((H, W)).astype(np.float32)
    g = ndi.gaussian_filter(g, 0.7) * 1.6
    gc = rng.standard_normal((H // 2, W // 2, 3)).astype(np.float32)
    gc = np.repeat(np.repeat(gc, 2, 0), 2, 1)
    lum = out.mean(2, keepdims=True)
    amp = 0.022 * (0.35 + lum * (1 - lum) * 2.2)
    out = out + amp * g[..., None] + 0.006 * gc
    return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)


def render_frame(i, nodes, order, rods, static):
    t = i / 30.0
    # 180-degree shutter: average two sub-frame exposures for a touch of motion blur
    light = 0.5 * (render_light(t - 1 / 120, nodes, order, rods, static) + render_light(t + 1 / 120, nodes, order, rods, static))
    return post(light, static, t, 1000 + i)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'still'
    nodes, order, rods = build_scene()
    static = build_static()
    if mode == 'still':
        fi = int(sys.argv[2]) if len(sys.argv) > 2 else 40
        name = sys.argv[3] if len(sys.argv) > 3 else 'still'
        t0 = time.time()
        img = render_frame(fi, nodes, order, rods, static)
        print('frame %.2fs' % (time.time() - t0), file=sys.stderr)
        Image.fromarray(img).save(os.path.join(WORK, name + '.png'))
    elif mode == 'video':
        out = os.path.join(OUT, 'clip.mp4')
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H), '-r', '30',
               '-i', '-', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
               '-threads', '1', '-an', out]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for i in range(150):
            img = render_frame(i, nodes, order, rods, static)
            pr.stdin.write(img.tobytes())
            if i in (0, 37, 75, 112, 149):
                Image.fromarray(img).save(os.path.join(WORK, 'vf%03d.png' % i))
            if i % 10 == 0:
                print('frame %d  %.1fs' % (i, time.time() - t0), file=sys.stderr, flush=True)
        pr.stdin.close(); pr.wait()
        print('total %.1fs' % (time.time() - t0), file=sys.stderr)
