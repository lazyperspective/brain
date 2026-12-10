"""08 digital mosaic impressionism: sunflower field under a turning sky.
Everything is built from tiles: fixed vermiculatum layouts for sky and far
field (whose tiles flip as the day moves), and tiles attached to moving forms
(sun, clouds, sunflowers) for the near world."""
import math
import numpy as np
from scipy import ndimage
from mlib import raster, vermiculatum, rect_quads

W, H = 1080, 1920
F, CX, YH, HC = 1100.0, 540.0, 860.0, 2.6
NFR = 150
SUN_C = np.array([540.0, 975.0]); SUN_R = 540.0; SUN_RAD = 78.0
TH0, TH1 = math.radians(152), math.radians(28)
KFLIP = 9


def sm(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def prog(fi):
    """time of day 0..1, eased, holding for the last frames."""
    u = np.clip(fi / 138.0, 0, 1)
    return (u * u * (3 - 2 * u)) * 0.55 + u * 0.45


def sun_pos(s):
    th = TH0 + (TH1 - TH0) * s
    return SUN_C[0] + SUN_R * np.cos(th), SUN_C[1] - SUN_R * np.sin(th)


def pal(keys, s):
    """keys: list of (s, rgb). s scalar or array -> (...,3)."""
    s = np.asarray(s, np.float32)
    ks = np.array([k[0] for k in keys], np.float32)
    cs = np.array([k[1] for k in keys], np.float32)
    i = np.clip(np.searchsorted(ks, s, side='right') - 1, 0, len(ks) - 2)
    t = sm((s - ks[i]) / (ks[i + 1] - ks[i]))
    return cs[i] + (cs[i + 1] - cs[i]) * t[..., None]


# ---------------------------------------------------------------- palettes
SKY_ZEN = [(0, (0.02, 0.17, 0.33)), (0.5, (0.01, 0.16, 0.38)), (1, (0.13, 0.10, 0.33))]
SKY_MID = [(0, (0.03, 0.40, 0.48)), (0.5, (0.03, 0.42, 0.58)), (1, (0.58, 0.27, 0.48))]
SKY_HOR = [(0, (1.0, 0.66, 0.24)), (0.5, (0.90, 0.80, 0.52)), (1, (1.0, 0.44, 0.34))]
GLOW = [(0, (1.0, 0.62, 0.16)), (0.5, (1.0, 0.86, 0.50)), (1, (1.0, 0.36, 0.22))]
LIGHT = [(0, (1.0, 0.88, 0.66)), (0.5, (1.0, 0.97, 0.88)), (1, (1.0, 0.80, 0.76))]
SUN_HOT = [(0, (1.0, 0.86, 0.42)), (0.5, (1.0, 0.97, 0.78)), (1, (1.0, 0.66, 0.36))]
SUN_RIM = [(0, (0.98, 0.44, 0.08)), (0.5, (1.0, 0.70, 0.18)), (1, (0.86, 0.18, 0.14))]
CLOUD_LIT = [(0, (1.0, 0.80, 0.46)), (0.5, (1.0, 0.90, 0.70)), (1, (1.0, 0.60, 0.48))]
CLOUD_SH = [(0, (0.30, 0.44, 0.56)), (0.5, (0.32, 0.50, 0.64)), (1, (0.40, 0.24, 0.46))]
PET_LIT = [(0, (1.0, 0.74, 0.10)), (0.5, (1.0, 0.82, 0.16)), (1, (1.0, 0.66, 0.26))]
PET_SH = [(0, (0.80, 0.38, 0.04)), (0.5, (0.78, 0.44, 0.05)), (1, (0.78, 0.28, 0.22))]
LEAF_LIT = [(0, (0.52, 0.66, 0.16)), (0.5, (0.44, 0.66, 0.22)), (1, (0.50, 0.62, 0.28))]
LEAF_SH = [(0, (0.03, 0.17, 0.18)), (0.5, (0.03, 0.18, 0.20)), (1, (0.04, 0.14, 0.22))]
HILL = [(0, (0.50, 0.36, 0.52)), (0.5, (0.36, 0.40, 0.60)), (1, (0.46, 0.24, 0.42))]
GROUT = [(0, (0.17, 0.14, 0.11)), (0.5, (0.16, 0.15, 0.14)), (1, (0.16, 0.12, 0.13))]

YIQ = np.array([[0.299, 0.587, 0.114], [0.596, -0.274, -0.322], [0.211, -0.523, 0.312]], np.float32)
IYIQ = np.linalg.inv(YIQ).astype(np.float32)


def broken(c, rnd, hue=0.22, sat=0.25, val=0.10, acc=0.07, acc_rot=0.9):
    """Impressionist broken colour per tile. rnd: (n,4) uniforms."""
    y = c @ YIQ.T
    a = (rnd[:, 0] - 0.5) * hue
    accm = rnd[:, 3] < acc
    a = a + np.where(accm, np.where(rnd[:, 0] > 0.5, acc_rot, -acc_rot), 0.0)
    ca, sa = np.cos(a), np.sin(a)
    i2 = y[:, 1] * ca - y[:, 2] * sa
    q2 = y[:, 1] * sa + y[:, 2] * ca
    k = 1 + (rnd[:, 1] - 0.5) * 2 * sat + accm * 0.25
    y2 = y[:, 0] * (1 + (rnd[:, 2] - 0.5) * 2 * val)
    out = np.stack([y2, i2 * k, q2 * k], 1) @ IYIQ.T
    return np.clip(out, 0, 1.2)


def hill_line(x):
    return (YH - 8 - 26 * (0.5 + 0.5 * np.sin(x / 150.0 + 0.6)) * (0.6 + 0.4 * np.sin(x / 57.0 + 2.0))
            - 34 * np.exp(-((x - 900) / 150.0) ** 2) - 22 * np.exp(-((x - 120) / 110.0) ** 2))


PATH_X = -0.42   # metres, path centre line
PATH_HW = 0.42


def ground_z(y):
    return F * HC / np.maximum(y - YH, 1e-3)


# =============================================================== build layout
class Scene:
    def __init__(self, seed=7):
        self.rng = np.random.default_rng(seed)
        self.build_sky()
        self.build_field()
        self.build_sun()
        self.build_clouds()
        self.build_flowers()
        self.build_figure()

    # ------------------------------------------------------------- sky
    def build_sky(self):
        rng = self.rng
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        hl = hill_line(np.arange(W, dtype=np.float32))
        mask = (yy < hl[None, :] + 6).astype(np.uint8)
        feat = np.zeros((H, W), bool)
        # horizon (hills) line
        hy = np.clip(hl.astype(int) + 6, 0, H - 1)
        feat[hy, np.arange(W)] = True
        # flowing wind lines and curls (the sky's andamento)
        self.swirls = [(250, 330, 62, 1), (880, 560, 50, -1)]
        for (sx, sy, sr, _) in self.swirls:
            feat |= np.hypot(xx - sx, yy - sy) < sr
        for (a0, a1, ph, yc) in [(70, 300, 0.3, 300), (60, 210, 2.2, 470)]:
            xs = np.arange(W, dtype=np.float32)
            ys = (yc + a0 * np.sin(xs / a1 + ph) + 0.0).astype(int)
            ok = (ys > 0) & (ys < hl - 60)
            feat[ys[ok], xs[ok].astype(int)] = True
        d = ndimage.distance_transform_edt(~feat).astype(np.float32)
        mask[feat] = 0
        for (sx, sy, sr, _) in self.swirls:
            mask[np.hypot(xx - sx, yy - sy) < sr] = 0
        cx, cy, tx, ty, hlen, hw, row = vermiculatum(mask, d, 13.0, 14.0, 11)
        # swirl discs: archimedean spirals
        for (sx, sy, sr, sg) in self.swirls:
            th = 0.0; pts = []
            r = 4.0
            while r < sr - 2:
                pts.append((sx + r * math.cos(sg * th), sy + r * math.sin(sg * th), -math.sin(sg * th) * sg,
                            math.cos(sg * th) * sg, r))
                dth = 13.5 / max(r, 5.0)
                th += dth
                r = 4.0 + 13.0 * th / (2 * math.pi)
            pts = np.array(pts, np.float32)
            cx = np.concatenate([cx, pts[:, 0]]); cy = np.concatenate([cy, pts[:, 1]])
            tx = np.concatenate([tx, pts[:, 2]]); ty = np.concatenate([ty, pts[:, 3]])
            hlen = np.concatenate([hlen, np.full(len(pts), 6.9, np.float32)])
            hw = np.concatenate([hw, np.full(len(pts), 6.5, np.float32)])
            row = np.concatenate([row, np.full(len(pts), -2, np.float32)])
        n = len(cx)
        jit = rng.normal(0, 0.55, (n, 4, 2)).astype(np.float32)
        self.sky = dict(cx=cx, cy=cy, tx=tx, ty=ty, hl=hlen, hw=hw, jit=jit,
                        rnd=rng.random((n, 4)).astype(np.float32),
                        tilt=self.tilts(n), row=row, rd=rng.random((n, 3)).astype(np.float32),
                        phase=(rng.random(n) * 0.55 + 0.45 * cx / W).astype(np.float32))
        sw = np.zeros(n, np.float32)
        for (sx, sy, sr, _) in self.swirls:
            sw = np.maximum(sw, 1 - sm((np.hypot(cx - sx, cy - sy) - sr) / 26.0))
        self.sky['swirl'] = sw

    def tilts(self, n, s=0.07):
        t = self.rng.normal(0, s, (n, 2))
        big = self.rng.random(n) < 0.08
        t[big] *= 3.0
        return t.astype(np.float32)

    # ------------------------------------------------------------- field
    def build_field(self):
        rng = self.rng
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        hl = hill_line(np.arange(W, dtype=np.float32))
        mask = (yy >= hl[None, :] - 2).astype(np.uint8)
        feat = np.zeros((H, W), bool)
        feat[np.clip(hl.astype(int) - 3, 0, H - 1), np.arange(W)] = True
        feat[int(YH) - 1, :] = True
        # path edges
        for e in (-1, 1):
            Xe = PATH_X + e * PATH_HW
            ys = np.arange(int(YH) + 4, H)
            xs = (CX + F * Xe / ground_z(ys)).astype(int)
            ok = (xs >= 0) & (xs < W)
            feat[ys[ok], xs[ok]] = True
        d = ndimage.distance_transform_edt(~feat).astype(np.float32)
        mask[feat] = 0
        cx, cy, tx, ty, hlen, hw, row = vermiculatum(mask, d, 9.0, 10.0, 12)
        n = len(cx)
        self.field = dict(cx=cx, cy=cy, tx=tx, ty=ty, hl=hlen, hw=hw,
                          jit=rng.normal(0, 0.45, (n, 4, 2)).astype(np.float32),
                          rnd=rng.random((n, 4)).astype(np.float32), tilt=self.tilts(n),
                          phase=(rng.random(n) * 0.55 + 0.45 * cx / W).astype(np.float32))
        # virtual far heads on crop rows
        self.far_off = rng.random((4096, 4)).astype(np.float32)

    # ------------------------------------------------------------- sun
    def build_sun(self):
        rng = self.rng
        R = SUN_RAD
        cx, cy, tx, ty, hl, hw, kind, rr, arm = [], [], [], [], [], [], [], [], []
        # phyllotaxis core
        N = 150
        rc = 0.52 * R
        ga = math.pi * (3 - math.sqrt(5))
        for i in range(N):
            r = rc * math.sqrt((i + 0.6) / N)
            a = i * ga
            cx.append(r * math.cos(a)); cy.append(r * math.sin(a))
            tx.append(-math.sin(a)); ty.append(math.cos(a))
            s = rc * math.sqrt(math.pi / N) * 0.5
            hl.append(s); hw.append(s); kind.append(0); rr.append(r / R)
            arm.append(float((((i * 21) % 34) < 17) ^ (((i * 13) % 21) < 10)))
        # concentric rings to the rim, then halo rings with petal rays
        w = 9.0
        r = rc + w * 0.5 + 0.5
        k = 0
        while r < 2.25 * R:
            ww = w if r < R else 11.0
            n = max(6, int(round(2 * math.pi * r / (ww * 1.05))))
            off = rng.random() * 6.28
            for j in range(n):
                a = off + 2 * math.pi * j / n
                cx.append(r * math.cos(a)); cy.append(r * math.sin(a))
                tx.append(-math.sin(a)); ty.append(math.cos(a))
                hl.append(math.pi * r / n * 1.02); hw.append(ww * 0.5)
                kind.append(1 if r < R else 2); rr.append(r / R)
            r += ww
            k += 1
        n = len(cx)
        self.sun = dict(cx=np.array(cx, np.float32), cy=np.array(cy, np.float32),
                        tx=np.array(tx, np.float32), ty=np.array(ty, np.float32),
                        hl=np.array(hl, np.float32), hw=np.array(hw, np.float32),
                        kind=np.array(kind), rr=np.array(rr, np.float32),
                        arm=np.array(arm + [0.0] * (len(cx) - len(arm)), np.float32),
                        ang=np.arctan2(np.array(cy), np.array(cx)).astype(np.float32),
                        jit=rng.normal(0, 0.35, (n, 4, 2)).astype(np.float32),
                        rnd=rng.random((n, 4)).astype(np.float32), tilt=self.tilts(n, 0.09),
                        rd=(rng.random((n, 3)) * np.array([1, 1, 3.0])).astype(np.float32))

    # ------------------------------------------------------------- clouds
    def build_clouds(self):
        rng = self.rng
        specs = [  # centre x,y, width, height, drift px, seed
            (850, 235, 390, 120, 70, 1),
            (470, 105, 300, 80, 55, 2),
            (560, 760, 300, 60, 40, 3),
            (110, 190, 250, 75, 60, 4),
        ]
        self.clouds = []
        for (ccx, ccy, cw, ch, drift, sd) in specs:
            r2 = np.random.default_rng(sd + 40)
            pw, ph = int(cw + 60), int(ch * 2.2 + 60)
            yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
            ox, oy = pw / 2, ph - 30 - ch * 0.35
            m = np.zeros((ph, pw), bool)
            # flat base + bumps
            m |= (((xx - ox) / (cw * 0.5)) ** 2 + ((yy - oy) / (ch * 0.35)) ** 2) < 1
            nb = 9
            for b in range(nb):
                fx = (b + 0.5) / nb
                bx = ox + (fx - 0.5) * cw * 0.9 + r2.normal(0, 10)
                br = ch * (0.28 + 0.62 * math.sin(math.pi * fx) ** 1.5) * r2.uniform(0.65, 1.15)
                by = oy - br * 0.45
                m |= np.hypot(xx - bx, yy - by) < br
            m &= yy < oy + ch * 0.22
            m = ndimage.binary_opening(m, iterations=2)
            d = ndimage.distance_transform_edt(m).astype(np.float32)
            cxs, cys, tx, ty, hl, hw, row = vermiculatum(m.astype(np.uint8), d, 11.0, 12.0, sd + 5,
                                                         gap_fill=True)
            dd = d[np.clip(cys.astype(int), 0, ph - 1), np.clip(cxs.astype(int), 0, pw - 1)]
            n = len(cxs)
            self.clouds.append(dict(cx=cxs - ox + ccx, cy=cys - oy + ccy, tx=tx, ty=ty, hl=hl, hw=hw,
                                    edge=dd, hy=(oy - cys) / (ch * 1.2), lx=(cxs - ox) / (cw * 0.5),
                                    drift=drift, ccx=ccx, ccy=ccy, ch=ch,
                                    jit=rng.normal(0, 0.45, (n, 4, 2)).astype(np.float32),
                                    rnd=rng.random((n, 4)).astype(np.float32), tilt=self.tilts(n),
                                    rd=rng.random(n).astype(np.float32)))

    # ------------------------------------------------------------- flowers
    def build_flowers(self):
        rng = self.rng
        fl = []
        # hero and foreground heads placed by hand (screen-designed)
        hero = dict(X=0.0, z=1.65, Y=0.0, rho=0.25, yo=0.0, hero=True)
        hx, hy = 735.0, 815.0
        hero['X'] = (hx - CX) * hero['z'] / F
        hero['Y'] = HC + (YH - hy) * hero['z'] / F
        fl.append(hero)
        for (sx, sy, z, rho, yo) in [(70, 1560, 1.35, 0.2, -6), (1010, 1700, 1.25, 0.21, 8),
                                     (330, 1330, 1.9, 0.18, 4)]:
            f = dict(z=z, rho=rho, yo=yo, hero=False)
            f['X'] = (sx - CX) * z / F
            f['Y'] = HC + (YH - sy) * z / F
            fl.append(f)
        # crop rows receding to the horizon
        for zr in np.arange(2.0, 11.5, 0.42):
            for xr in np.arange(-6.0, 6.0, 0.78):
                X = xr + rng.normal(0, 0.08) + 0.39 * ((int(zr / 0.42)) % 2)
                z = zr + rng.normal(0, 0.1)
                if abs(X - PATH_X) < PATH_HW + 0.18:
                    continue
                sxp = CX + F * X / z
                if sxp < -90 or sxp > W + 90:
                    continue
                Y = rng.normal(1.72, 0.12)
                rho = rng.uniform(0.13, 0.18)
                # keep hero & foreground uncluttered
                sy = YH - F * (Y - HC) / z
                if abs(sxp - hx) < 230 and sy > hy - 100 and z < 4:
                    continue
                fl.append(dict(X=X, z=z, Y=Y, rho=rho, yo=rng.normal(0, 5), hero=False))
        fl.sort(key=lambda f: -f['z'])
        self.flowers = fl
        # build per-flower tile templates
        loc, attr, fidx, part, groups = [], [], [], [], []
        frames = []   # static info for frames
        T = 0
        self.leaf_ns = (5, 8, 12, 18, 26, 36)
        self.leaf_templates = [self.leaf_template(k) for k in self.leaf_ns]
        for fi, f in enumerate(fl):
            r_px = F * f['rho'] / f['z']
            f['rpx'] = r_px
            f['phase'] = rng.random() * 6.28
            f['lag'] = 0.06 * (f['z'] / 11.0) + rng.normal(0, 0.012)
            pieces = []
            # stem (static world frame)
            pieces.append(('stem', self.stem_tiles(f)))
            # leaves (own frames)
            if True:
                nl = 4 if f['z'] < 4 else 3
                for li in range(nl):
                    pieces.append(('leaf', self.leaf_tiles(f, li, nl)))
            pieces += self.head_tiles(f)
            f['groups'] = []
            for (pname, (L, A, frm)) in pieces:
                if L is None or len(L) == 0:
                    continue
                n = len(L)
                frame_id = len(frames)
                frames.append((fi, pname, frm))
                loc.append(L); attr.append(A)
                fidx.append(np.full(n, frame_id)); part.append(np.full(n, PARTS[pname]))
                f['groups'].append((T, T + n, PARTS[pname]))
                T += n
        self.F_loc = np.concatenate(loc).astype(np.float32)
        self.F_attr = np.concatenate(attr).astype(np.float32)
        self.F_frame = np.concatenate(fidx)
        self.F_part = np.concatenate(part)
        self.F_frames = frames
        n = T
        self.F_rnd = rng.random((n, 4)).astype(np.float32)
        self.F_tilt = self.tilts(n, 0.08)
        self.F_jit = rng.normal(0, 1.0, (n, 4, 2)).astype(np.float32)

    def head_tiles(self, f):
        """Returns pieces in draw order. local coords in metres, frame='head'."""
        rng = self.rng
        rho = f['rho']; r_px = f['rpx']
        ts_px = np.clip(r_px * 0.075, 3.2, 9.0)   # screen tile size
        ts = ts_px / r_px * rho                     # in metres
        Rd = 0.5 * rho
        pieces = []
        # receptacle (green back) behind
        A = []; L = []
        nb = max(6, int(math.pi * (0.62 * rho) ** 2 / (ts * 1.6) ** 2))
        ga = math.pi * (3 - math.sqrt(5))
        for i in range(nb):
            r = 0.62 * rho * math.sqrt((i + 0.5) / nb); a = i * ga
            L.append(self.sq(r * math.cos(a), r * math.sin(a), -0.16 * rho, a, ts * 0.8, ts * 0.8))
            A.append((r / rho, 0, 0, 0))
        pieces.append(('back', (np.array(L), np.array(A), 'head')))
        # sepals (green bracts)
        L, A = [], []
        ns = 21 if r_px > 40 else 13
        for j in range(ns):
            a = 2 * math.pi * (j + 0.5) / ns + rng.normal(0, 0.05)
            self.petal(L, A, a, 0.9 * Rd, 0.30 * rho, 0.09 * rho, ts, -0.07 * rho, 0.6, kind=2)
        pieces.append(('sepal', (np.array(L), np.array(A), 'head')))
        # back + front petals
        for layer, (npet, ln, wd, off, dz) in enumerate([(21, 0.56, 0.12, 0.5, -0.035), (21, 0.52, 0.115, 0.0, 0.0)]):
            if r_px < 40:
                npet = 13
            L, A = [], []
            for j in range(npet):
                a = 2 * math.pi * (j + off) / npet + rng.normal(0, 0.06)
                lp = ln * rho * rng.uniform(0.85, 1.1)
                self.petal(L, A, a, 0.92 * Rd, lp, wd * rho * rng.uniform(0.85, 1.1), ts, dz * rho,
                           rng.uniform(0.3, 1.0), kind=layer)
            pieces.append(('petal%d' % layer, (np.array(L), np.array(A), 'head')))
        # disk: phyllotaxis florets
        L, A = [], []
        N = max(8, int(math.pi * Rd ** 2 / (ts * 0.92) ** 2))
        for i in range(N):
            fr = math.sqrt((i + 0.5) / N)
            r = Rd * fr; a = i * ga
            w = 0.07 * rho * (1 - fr * fr)
            s = Rd * math.sqrt(math.pi / N) * 0.52
            L.append(self.sq(r * math.cos(a), r * math.sin(a), w, a, s, s))
            # spiral arms from parastichies
            A.append((fr, ((i * 21) % 34) / 34.0, ((i * 13) % 21) / 21.0, 0))
        pieces.append(('disk', (np.array(L), np.array(A), 'head')))
        return pieces

    @staticmethod
    def sq(u, v, w, a, hl, hw):
        ca, sa = math.cos(a), math.sin(a)
        out = []
        for (p, q) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            out.append((u + p * hl * ca - q * hw * sa, v + p * hl * sa + q * hw * ca, w))
        return out

    def petal(self, L, A, a, r0, lp, wd, ts, dz, curl, kind):
        ca, sa = math.cos(a), math.sin(a)
        ncol = max(1, int(round(2 * wd / ts)))
        cw = 2 * wd / ncol
        tl = ts * 1.15
        for c in range(ncol):
            off = (c - (ncol - 1) / 2) * cw
            l = tl * 0.5 * (c % 2) * 0.6
            while l < lp:
                l0, l1 = l, min(lp, l + tl)
                lm = (l0 + l1) / 2
                prof = math.sin(math.pi * min(1.0, (lm / lp) * 0.92 + 0.08)) ** 0.75
                hwid = wd * prof
                if abs(off) + cw * 0.25 > hwid and not (ncol == 1):
                    l += tl
                    continue
                pts = []
                for (lq, cq) in ((l0, off - cw / 2), (l1, off - cw / 2), (l1, off + cw / 2), (l0, off + cw / 2)):
                    # taper column with profile
                    pr = math.sin(math.pi * min(1.0, (lq / lp) * 0.92 + 0.08)) ** 0.75
                    cqq = cq * min(1.0, pr * wd / max(abs(off) + cw / 2, 1e-6)) if ncol > 1 else cq * pr
                    rr = r0 + lq
                    u = rr * ca - cqq * sa
                    v = rr * sa + cqq * ca
                    w = dz - curl * 0.35 * (lq / lp) ** 2 * lp
                    pts.append((u, v, w))
                L.append(pts)
                A.append((lm / lp, kind, off / max(wd, 1e-6), curl))
                l += tl

    def stem_tiles(self, f):
        rng = self.rng
        z = f['z']; X = f['X']; Y = f['Y']; rho = f['rho']
        sw = 0.022 if not f.get('hero') else 0.03
        wpx = F * sw * 2 / z
        ncol = max(1, int(round(wpx / 7.0)))
        tl = 7.5 * z / F * 1.2
        L, A = [], []
        bend = rng.normal(0, 0.06)
        top = Y - 0.25 * rho
        s = 0.0
        while s < top:
            s1 = min(top, s + tl)
            for c in range(ncol):
                c0 = -sw + 2 * sw * c / ncol; c1 = c0 + 2 * sw / ncol
                pts = []
                for (ss, cc) in ((s, c0), (s1, c0), (s1, c1), (s, c1)):
                    xx = X + cc + bend * (ss / top) ** 2
                    pts.append((xx, ss, z + 0.18 * rho * (ss / top) ** 3))
                L.append(pts); A.append((s / top, c / max(ncol - 1, 1), 0, 0))
            s = s1
        return (np.array(L), np.array(A), 'world')

    def leaf_template(self, ntile):
        """Heart-shaped leaf filled with vermiculatum rows. returns local (a,b) quads in leaf units."""
        Lr = int(ntile * 10 + 20)
        Wr = int(Lr * 0.85)
        yy, xx = np.mgrid[0:Wr, 0:Lr].astype(np.float32)
        a = (xx - 10) / (Lr - 20)          # 0..1 along leaf
        b = (yy - Wr / 2) / (Lr - 20)      # across
        half = 0.42 * np.clip(np.sin(np.pi * np.clip(a, 0, 1) ** 0.7), 0, 1) ** 0.9 * (1 - 0.15 * a)
        m = (np.abs(b) < half) & (a > 0) & (a < 1)
        d = ndimage.distance_transform_edt(m).astype(np.float32)
        cx, cy, tx, ty, hl, hw, row = vermiculatum(m.astype(np.uint8), d, 10.0, 11.0, ntile)
        q = rect_quads(cx, cy, tx, ty, hl, hw)
        q[..., 0] = (q[..., 0] - 10) / (Lr - 20)
        q[..., 1] = (q[..., 1] - Wr / 2) / (Lr - 20)
        mid = np.abs((cy - Wr / 2) / (Lr - 20))
        edge = d[cy.astype(int), cx.astype(int)] / (Lr - 20)
        return q, np.stack([(cx - 10) / (Lr - 20), mid, edge, np.zeros_like(cx)], 1)

    def leaf_tiles(self, f, li, nl):
        rng = self.rng
        z = f['z']; rho = f['rho']
        ll = rng.uniform(0.27, 0.4) * (1.3 if f.get('hero') else 1.0)
        lpx = F * ll / z
        k = int(np.argmin([abs(lpx / n - 10.5) for n in self.leaf_ns]))
        q, A = self.leaf_templates[k]
        h = f['Y'] * (0.5 + 0.38 * (li + rng.random() * 0.7) / nl)
        yaw = rng.uniform(-math.pi, math.pi) if li else rng.choice([-1, 1]) * rng.uniform(0.6, 1.4)
        droop = rng.uniform(0.3, 0.9)
        f.setdefault('leaves', []).append(dict(h=h, yaw=yaw, droop=droop, ll=ll, ph=rng.random() * 6.28))
        n = len(q)
        L = np.zeros((n, 4, 3), np.float32)
        L[..., 0] = q[..., 0] * ll           # along
        L[..., 1] = q[..., 1] * ll * (1 if rng.random() < 0.5 else -1)  # across
        L[..., 2] = -0.5 * (q[..., 0] ** 2) * ll * droop   # droop downwards in leaf frame
        A = A.copy(); A[:, 3] = len(f['leaves']) - 1
        return (L, A, 'leaf')

    # ------------------------------------------------------------- figure
    def build_figure(self):
        """Tiny woman in a red dress and straw hat on the path, facing the sun."""
        zf = 8.6
        fx = CX + F * (PATH_X + 0.02) / zf
        foot = YH + F * HC / zf
        s = F / zf          # px per metre
        Hh = 1.0 * 3
        ph, pw = int(1.9 * s) + 20, int(0.9 * s) + 20
        yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
        ox = pw / 2
        Y = (ph - 10 - yy) / s       # metres above ground
        Xm = (xx - ox) / s
        dress = (Y > 0.18) & (Y < 1.28) & (np.abs(Xm) < 0.11 + 0.17 * np.clip((1.05 - Y) / 0.9, 0, 1))
        legs = (Y <= 0.2) & (Y > 0.0) & ((np.abs(Xm - 0.06) < 0.035) | (np.abs(Xm + 0.06) < 0.035))
        torso = (Y >= 1.05) & (Y < 1.42) & (np.abs(Xm) < 0.13)
        neck = (Y >= 1.4) & (Y < 1.48) & (np.abs(Xm) < 0.045)
        head = ((Xm / 0.1) ** 2 + ((Y - 1.56) / 0.12) ** 2) < 1
        hat = (((Xm / 0.3) ** 2 + ((Y - 1.62) / 0.045) ** 2) < 1) | (((Xm / 0.13) ** 2 + ((Y - 1.68) / 0.08) ** 2) < 1)
        arm = (np.abs(Xm + 0.18 - 0.05 * (Y - 1.0)) < 0.032) & (Y > 0.85) & (Y < 1.36)
        arm2 = (np.abs(Xm - 0.18 + 0.05 * (Y - 1.0)) < 0.032) & (Y > 0.85) & (Y < 1.36)
        region = np.zeros((ph, pw), np.int8)
        for i, m in enumerate([legs, dress | torso, arm | arm2 | neck, head, hat]):
            region[m] = i + 1
        allm = region > 0
        d = ndimage.distance_transform_edt(allm).astype(np.float32)
        cx, cy, tx, ty, hl, hw, row = vermiculatum(allm.astype(np.uint8), d, 4.0, 4.4, 77)
        reg = region[cy.astype(int), cx.astype(int)]
        n = len(cx)
        self.figure = dict(cx=cx - ox + fx, cy=cy - (ph - 10) + foot, tx=tx, ty=ty, hl=hl, hw=hw, reg=reg,
                           Y=Y[cy.astype(int), cx.astype(int)], Xm=Xm[cy.astype(int), cx.astype(int)],
                           z=zf, jit=self.rng.normal(0, 0.25, (n, 4, 2)).astype(np.float32),
                           rnd=self.rng.random((n, 4)).astype(np.float32), tilt=self.tilts(n))


PARTS = dict(stem=0, leaf=1, back=2, sepal=3, petal0=4, petal1=5, disk=6)


# =============================================================== per frame
def flip_state(phase, s, K=KFLIP, dur=0.2):
    v = s * K + phase
    j = np.floor(v)
    u = v - j
    s_new = np.clip((j - phase + 0.5) / K, 0, 1)
    s_old = np.clip((j - 1 - phase + 0.5) / K, 0, 1)
    fl = np.clip(u / dur, 0, 1)            # flip progress 0..1
    active = (fl < 1) & (s_new != s_old)
    show_old = active & (fl < 0.5)
    sq = np.where(show_old, s_old, s_new)
    scale = np.where(active, 0.3 + 0.7 * np.abs(np.cos(np.pi * fl)), 1.0)
    glint = np.where(active, 1 + 0.45 * np.sin(2 * np.pi * fl) ** 2, 1.0)
    return sq.astype(np.float32), (scale * 0 + scale).astype(np.float32), active * glint


def flipped(colfn, phase, s, K=KFLIP, dur=0.3, thresh=0.07):
    """Tiles hold a colour for a step of the day and flip to the next one.
    Only tiles whose colour really changes play the flip (narrowing to
    edge-on, catching the light at the quarter turns)."""
    v = s * K + phase
    j = np.floor(v)
    fl = np.clip((v - j) / dur, 0, 1)
    s_new = np.clip((j - phase + 0.5) / K, 0, 1).astype(np.float32)
    s_old = np.clip((j - 1 - phase + 0.5) / K, 0, 1).astype(np.float32)
    cn = colfn(s_new); co = colfn(s_old)
    sig = (fl < 1) & (np.abs(cn - co).max(1) > thresh)
    c = np.where((sig & (fl < 0.5))[:, None], co, cn)
    scale = np.where(sig, 0.3 + 0.7 * np.abs(np.cos(np.pi * fl)), 1.0).astype(np.float32)
    shade = np.where(sig, (0.78 + 0.22 * scale) * (1 + 0.4 * np.sin(2 * np.pi * fl) ** 2), 1.0)
    return c, scale, shade


def sky_color(x, y, s, rd=None):
    """Painted sky colour (vectorised, s per point). With rd (per-tile uniforms)
    gradients and the sun glow are optically mixed: tiles are set as pure
    teal or pure gold rather than averaged."""
    e = np.clip((YH - y) / YH, 0, 1)
    zen = pal(SKY_ZEN, s); mid = pal(SKY_MID, s); hor = pal(SKY_HOR, s)
    t1 = sm(e / 0.30)
    t2 = sm((e - 0.22) / 0.78)
    if rd is not None:
        t1 = 0.4 * t1 + 0.6 * (rd[:, 0] < t1)
        t2 = 0.5 * t2 + 0.5 * (rd[:, 1] < t2)
    c = hor * (1 - t1[:, None]) + mid * t1[:, None]
    c = c * (1 - t2[:, None]) + zen * t2[:, None]
    sx, sy = sun_pos(s)
    dist = np.hypot(x - sx, y - sy)
    g = pal(GLOW, s)
    hot = 0.95 * np.exp(-np.maximum(dist - SUN_RAD, 0) / 115.0)
    wide = 0.32 * np.exp(-dist / 480.0) * (0.6 + 0.4 * (1 - e))
    hot = np.clip(hot * (0.8 + 0.2 * e), 0, 0.97)
    if rd is not None:
        c = c + (g - c) * wide[:, None]
        pick = rd[:, 2] < hot ** 1.25
        c = np.where(pick[:, None], g * (0.85 + 0.15 * hot[:, None]) + c * 0.12, c + (g - c) * 0.22 * hot[:, None])
    else:
        c = c + (g - c) * np.clip(hot + wide, 0, 0.97)[:, None]
    return c


def build_frame(S, fi):
    s = float(prog(fi))
    tsec = fi / 30.0
    sx, sy = sun_pos(s)
    quads, cols, tilts, kspec, groups = [], [], [], [], []
    cnt = [0]

    def add(q, c, t, k, bed):
        n = len(q)
        if n == 0:
            return
        quads.append(q); cols.append(c.astype(np.float32)); tilts.append(t); kspec.append(k.astype(np.float32))
        groups.append((cnt[0], cnt[0] + n, int(bed * 10)))
        cnt[0] += n

    # ---------------- sky (fixed layout, flipping tiles)
    sk = S.sky
    sw = sk['swirl'][:, None]

    def skyc(sv):
        c = sky_color(sk['cx'], sk['cy'], sv, sk['rd'])
        # swirl motifs: lighter, warmer arms of wind
        c = c * (1 - 0.3 * sw) + (c * 1.25 + 0.06) * 0.3 * sw
        return broken(c, sk['rnd'], hue=0.16, sat=0.2, val=0.08, acc=0.035, acc_rot=0.55)
    c, scale, shade = flipped(skyc, sk['phase'], s)
    hl = sk['hl'] * scale
    q = rect_quads(sk['cx'], sk['cy'], sk['tx'], sk['ty'], hl, sk['hw'], sk['jit'])
    c = c * shade[:, None]
    add(q, c, sk['tilt'], np.full(len(c), 0.55), 0.0)

    # ---------------- sun
    su = S.sun
    rot = tsec * 0.25
    ca, sa = math.cos(rot), math.sin(rot)
    ux = su['cx'] * ca - su['cy'] * sa; uy = su['cx'] * sa + su['cy'] * ca
    tx = su['tx'] * ca - su['ty'] * sa; ty = su['tx'] * sa + su['ty'] * ca
    q = rect_quads(ux + sx, uy + sy, tx, ty, su['hl'], su['hw'], su['jit'])
    hot = pal(SUN_HOT, s)[None]; rim = pal(SUN_RIM, s)[None]
    rr = su['rr'][:, None]
    k = su['kind']
    csun = hot + (rim - hot) * sm((rr - 0.15) / 0.85) ** 1.4
    csun = csun * (1 - 0.13 * su['arm'][:, None]) + rim * 0.13 * su['arm'][:, None]
    # concentric bands like an iris
    band = (np.sin(rr[:, 0] * 31.0) > 0.55)[:, None]
    csun = np.where(band & (k[:, None] == 1), csun * 0.92 + rim * 0.08 + 0.03, csun)
    # corona: petal rays of gold tiles among glowing sky tiles
    a = su['ang'] + rot
    npet = 13
    pa = np.abs(((a * npet / (2 * np.pi)) % 1.0) - 0.5) * 2   # 0 at petal centre .. 1
    pw = 0.55 * (1 - sm((rr[:, 0] - 1.0) / 1.15))
    ispet = (k == 2) & (pa < pw)
    gx = sx + ux; gy = sy + uy
    halo = sky_color(gx, gy, np.full(len(gx), s, np.float32), su['rd'])
    halo = halo * 0.8 + pal(SKY_MID, s)[None] * 0.2
    pet = pal(GLOW, s)[None] * 0.45 + rim * 0.55
    csun = np.where(((rr > 0.93) & (rr < 1.08) & (k[:, None] == 1)), rim * 0.8, csun)
    cc = np.where((k == 2)[:, None], np.where(ispet[:, None], pet, halo), csun)
    cc = broken(cc, su['rnd'], hue=0.12, sat=0.15, val=0.06, acc=0.03, acc_rot=0.3)
    ks = np.where(k == 2, np.where(ispet, 1.2, 0.5), 1.4)
    order = np.argsort(-su['rr'])   # outer first so inner rings sit on top
    add(q[order], cc[order], su['tilt'][order], ks[order], 0.0)

    # ---------------- clouds
    lc = pal(CLOUD_LIT, s); shc = pal(CLOUD_SH, s)
    for cl in S.clouds:
        dx = cl['drift'] * (fi / NFR - 0.5)
        x = cl['cx'] + dx; y = cl['cy']
        q = rect_quads(x, y, cl['tx'], cl['ty'], cl['hl'], cl['hw'], cl['jit'])
        ccx = cl['ccx'] + dx
        tdir = np.array([sx - ccx, sy - cl['ccy']]); tdir /= (np.linalg.norm(tdir) + 1e-6)
        side = (cl['lx'] * tdir[0] * 0.8 + np.clip(cl['hy'], -1, 1.2) * (-tdir[1] * 0.5 + 0.7))
        lit = sm(0.5 + 0.6 * side)
        pick = (cl['rd'] < sm((lit - 0.38) / 0.22))[:, None]
        base = np.where(pick, lc * (0.92 + 0.08 * lit[:, None]), shc * 0.8 + lc * 0.2 * lit[:, None])
        toprim = sm(1 - cl['edge'] / 22.0) * sm(cl['hy'] * 2.0)
        base = base + (lc * 1.08 - base) * toprim[:, None] * 0.7
        dsun = np.hypot(x - sx, y - sy)
        rimlight = np.exp(-np.maximum(dsun - 60, 0) / 160.0) * sm(1 - cl['edge'] / 25.0)
        base = base + (pal(GLOW, s) * 1.15 - base) * np.clip(rimlight, 0, 1)[:, None] * 0.8
        skyc = sky_color(x, y, np.full(len(x), s, np.float32))
        fade = sm(cl['edge'] / 12.0)[:, None] * 0.25 + 0.75
        cc = skyc + (base - skyc) * fade
        cc = broken(cc, cl['rnd'], hue=0.14, sat=0.16, val=0.07, acc=0.04, acc_rot=0.35)
        add(q, cc, cl['tilt'], np.full(len(cc), 0.6), 0.7)

    # ---------------- far field (fixed layout, flipping)
    fd = S.field
    cfield, scale, shade = flipped(
        lambda sv: broken(field_color(S, fd['cx'], fd['cy'], sv, fd['rnd']), fd['rnd'],
                          hue=0.14, sat=0.16, val=0.1, acc=0.04, acc_rot=0.3), fd['phase'], s)
    cfield = cfield * shade[:, None]
    q = rect_quads(fd['cx'], fd['cy'], fd['tx'], fd['ty'], fd['hl'] * scale, fd['hw'], fd['jit'])
    add(q, cfield, fd['tilt'], np.full(len(cfield), 0.5), 0.0)

    # ---------------- flowers and figure (depth sorted)
    fq, fc = flower_tiles(S, fi, s, sx, sy)
    fig_done = False
    for f in S.flowers:
        if not fig_done and f['z'] < S.figure['z']:
            add_figure(S, s, add)
            fig_done = True
        for (a0, a1, p) in f['groups']:
            bed = 0.9 if p in (4, 5, 6, 1) else 0.4
            kk = np.full(a1 - a0, 0.6 if p in (4, 5) else 0.35)
            add(fq[a0:a1], fc[a0:a1], S.F_tilt[a0:a1], kk, bed)
    if not fig_done:
        add_figure(S, s, add)

    quads = np.concatenate(quads).astype(np.float32)
    cols = np.concatenate(cols).astype(np.float32)
    tilts = np.concatenate(tilts).astype(np.float32)
    kspec = np.concatenate(kspec).astype(np.float32)
    groups = np.array(groups, np.int64)
    return s, (sx, sy), quads, cols, tilts, kspec, groups


def add_figure(S, s, add):
    fg = S.figure
    reg = fg['reg']
    lt = pal(LIGHT, s)
    cols = np.zeros((len(reg), 3), np.float32)
    cols[reg == 1] = (0.55, 0.36, 0.28)
    cols[reg == 2] = (0.80, 0.08, 0.06)
    cols[reg == 3] = (0.86, 0.60, 0.46)
    cols[reg == 4] = (0.22, 0.12, 0.07)
    cols[reg == 5] = (0.98, 0.80, 0.42)
    # rim light from sun side
    sx, sy = sun_pos(s)
    side = np.sign(sx - fg['cx'].mean()) * fg['Xm'] / 0.2
    cols = cols * (0.62 + 0.45 * sm(0.5 + 0.8 * side))[:, None] * lt[None]
    cols = broken(cols, fg['rnd'], hue=0.1, sat=0.1, val=0.08, acc=0.0)
    q = rect_quads(fg['cx'], fg['cy'], fg['tx'], fg['ty'], fg['hl'], fg['hw'], fg['jit'])
    add(q, cols, fg['tilt'], np.full(len(cols), 0.5), 0.8)


def field_color(S, x, y, s, rnd):
    n = len(x)
    dy = y - YH
    out = np.zeros((n, 3), np.float32)
    hor = pal(SKY_HOR, s); mid = pal(SKY_MID, s)
    haze = hor * 0.6 + mid * 0.4
    hill = pal(HILL, s)
    lt = pal(LIGHT, s)
    # hills above the horizon
    above = dy < 0
    hh = np.clip(-dy / 40.0, 0, 1)[:, None]
    hc = hill * (0.9 + 0.2 * hh) * (1 - 0.3 * hh) + haze * 0.3 * (1 - hh)
    # sun-side rim on hills
    sx, sy = sun_pos(s)
    rim = np.exp(-np.abs(x - sx) / 260.0)[:, None] * (1 - hh) * 0.5
    hc = hc + (pal(GLOW, s) - hc) * rim
    # carpet of far heads
    zh = F * (HC - 1.74) / np.maximum(dy, 0.5)
    yaw = head_yaw(s, 1.0)
    Xh = (x - CX) * zh / F
    cell_x = np.floor(Xh / 0.78); cell_z = np.floor(zh / 0.42)
    best = np.full(n, 1e9, np.float32)
    hcol = np.zeros((n, 3), np.float32)
    lit_p = pal(PET_LIT, s); sh_p = pal(PET_SH, s)
    for oz in range(-3, 4):
        for ox in range(-1, 2):
            iz = cell_z + oz; ix = cell_x + ox
            hsh = ((ix * 73856093 + iz * 19349663) % 4096).astype(np.int64)
            r = S.far_off[hsh]
            zc = (iz + 0.5 + (r[:, 0] - 0.5) * 0.5) * 0.42
            Xc = (ix + 0.5 + (r[:, 1] - 0.5) * 0.3) * 0.78
            if True:
                Xc = Xc + 0.39 * (np.mod(iz, 2))
            Yc = 1.72 + (r[:, 2] - 0.5) * 0.3
            zc = np.maximum(zc, 0.5)
            hx = CX + F * Xc / zc
            hy = YH - F * (Yc - HC) / zc
            rr = F * 0.16 / zc
            yaw_i = yaw + (r[:, 3] - 0.5) * 0.3
            ex = (x - hx) / (rr * np.maximum(np.cos(yaw_i), 0.35))
            ey = (y - hy) / (rr * 0.8)
            rad = np.hypot(ex, ey)
            inside = (rad < 1.0) & (zc < best) & (zc > 10.5)
            if not inside.any():
                continue
            dcx = ex - np.sin(yaw_i) * 0.25
            dr = np.hypot(dcx, ey)
            pcol = sh_p + (lit_p - sh_p) * sm(0.5 + 0.5 * np.sign(sx - hx)[:, None] * (ex[:, None]))
            dcol = np.array([0.30, 0.15, 0.05], np.float32)[None] * (0.8 + 0.4 * r[:, 2:3])
            col = np.where((dr < 0.45)[:, None], dcol, pcol)
            hcol = np.where(inside[:, None], col, hcol)
            best = np.where(inside, zc, best)
    has = best < 1e8
    zz = np.where(has, best, zh)
    # foliage
    leaf_l = pal(LEAF_LIT, s); leaf_s = pal(LEAF_SH, s)
    near = sm((dy - 40) / 500.0)[:, None]
    fol = leaf_s * (1.25 - 0.45 * near) + (leaf_l - leaf_s) * (rnd[:, 1:2] ** 2.2) * (0.6 - 0.3 * near)
    fol = np.where((rnd[:, 2:3] < 0.06), fol * 0.6 + np.array([0.10, 0.08, 0.22]) * 0.6, fol)
    # path
    zg = ground_z(np.maximum(y, YH + 1))
    Xg = (x - CX) * zg / F
    onpath = (np.abs(Xg - PATH_X) < PATH_HW) & (dy > 0)
    pathc = np.array([0.80, 0.56, 0.38], np.float32)[None] * lt * (0.78 + 0.22 * rnd[:, 1:2])
    pathc = pathc * (0.7 + 0.3 * sm(1 - np.abs(Xg - PATH_X)[:, None] / PATH_HW))
    pathc = pathc + (haze - pathc) * np.exp(-dy / 90.0)[:, None] * 0.5
    base = np.where(has[:, None], hcol * lt, fol)
    base = np.where(onpath[:, None] & ~has[:, None], pathc, base)
    # aerial perspective
    hz = (1 - np.exp(-zz / 55.0))[:, None]
    base = base + (haze - base) * hz * 0.85
    out = np.where(above[:, None], hc, base)
    return out


def head_yaw(s, lagged=0.0):
    return math.radians(-52) + math.radians(104) * np.clip(s, 0, 1)


def flower_tiles(S, fi, s, sx, sy):
    tsec = fi / 30.0
    nfr = len(S.F_frames)
    org = np.zeros((nfr, 3), np.float32)
    B = np.zeros((nfr, 3, 3), np.float32)
    sun2 = np.array([sx - CX, sy - YH]); sun2 /= np.linalg.norm(sun2)
    hdir = {}
    for k, (fi_, pname, frm) in enumerate(S.F_frames):
        f = S.flowers[fi_]
        if frm == 'world':
            B[k] = np.eye(3)
            continue
        if frm == 'head':
            if fi_ not in hdir:
                sl = float(np.clip((s - f['lag']) / (1 - 0.0), 0, 1))
                sl = float(np.clip(s - f['lag'] + f['lag'] * s, 0, 1))
                psi = head_yaw(sl) + math.radians(f['yo']) - math.atan(f['X'] / f['z'])
                psi += 0.03 * math.sin(tsec * 2.1 + f['phase'])
                th = math.radians(14 + 16 * math.sin(math.pi * sl)) + 0.02 * math.sin(tsec * 1.7 + f['phase'])
                n = np.array([math.sin(psi) * math.cos(th), math.sin(th), -math.cos(psi) * math.cos(th)])
                u = np.array([math.cos(psi), 0, math.sin(psi)])
                v = np.cross(u, n)
                sway = 0.012 * math.sin(tsec * 1.9 + f['phase']) * f['rho'] / 0.16
                o = np.array([f['X'] + sway, f['Y'], f['z']])
                hdir[fi_] = (o, np.stack([u, v, n]))
            org[k], B[k] = hdir[fi_]
        elif frm == 'leaf':
            pass
    # leaves need their index: frames list order matches; assign leaf frames
    li_count = {}
    for k, (fi_, pname, frm) in enumerate(S.F_frames):
        if frm != 'leaf':
            continue
        f = S.flowers[fi_]
        j = li_count.get(fi_, 0); li_count[fi_] = j + 1
        lf = f['leaves'][j]
        yaw = lf['yaw'] + 0.06 * math.sin(tsec * 2.3 + lf['ph'])
        pitch = -0.25 * lf['droop'] + 0.05 * math.sin(tsec * 1.6 + lf['ph'])
        d = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch) * 0.6])
        d /= np.linalg.norm(d)
        side = np.cross(d, [0, 1, 0]); side /= np.linalg.norm(side) + 1e-9
        up = np.cross(side, d)
        org[k] = (f['X'], lf['h'], f['z'])
        B[k] = np.stack([d, side, up])
    fr = S.F_frame
    loc = S.F_loc
    world = org[fr][:, None, :] + np.einsum('nkc,ncd->nkd', loc, B[fr])
    z = np.maximum(world[..., 2], 0.05)
    scr = np.empty(world.shape[:2] + (2,), np.float32)
    scr[..., 0] = CX + F * world[..., 0] / z
    scr[..., 1] = YH - F * (world[..., 1] - HC) / z
    # jitter scaled by tile size
    d1 = scr[:, 2] - scr[:, 0]; d2 = scr[:, 3] - scr[:, 1]
    sz = np.sqrt(np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) * 0.5 + 1e-6)
    scr = scr + S.F_jit * (0.045 * sz)[:, None, None]
    # ---------------- colours
    part = S.F_part
    A = S.F_attr
    rnd = S.F_rnd
    n = len(part)
    nrm = B[fr][:, 2, :]          # frame normal (w axis)
    sund = np.array([(sx - CX) / F, (YH - sy) / F, 1.0]); sund /= np.linalg.norm(sund)
    ctr = scr.mean(1)
    org_s = np.stack([CX + F * org[fr][:, 0] / np.maximum(org[fr][:, 2], .05),
                      YH - F * (org[fr][:, 1] - HC) / np.maximum(org[fr][:, 2], .05)], 1)
    rel = ctr - org_s
    reln = rel / (np.linalg.norm(rel, axis=1, keepdims=True) + 1e-6)
    sun2t = np.stack([sx - org_s[:, 0], sy - org_s[:, 1]], 1)
    sun2t /= np.linalg.norm(sun2t, axis=1, keepdims=True) + 1e-6
    sidel = (reln * sun2t).sum(1)       # -1 .. 1, +1 = tile on the sun side of its flower
    facing = -(nrm @ np.array([0, 0, 1.0]))   # >0 faces camera
    lt = pal(LIGHT, s)
    col = np.zeros((n, 3), np.float32)
    # petals
    pl = pal(PET_LIT, s); ps = pal(PET_SH, s)
    m = (part == 4) | (part == 5)
    al = A[:, 0]
    lv = 0.25 + 0.5 * sm(0.5 + 0.6 * sidel) + 0.25 * al - 0.22 * (part == 4) + 0.15 * (rnd[:, 0] - 0.5)
    lv = lv - 0.25 * (facing < 0)
    pc = ps + (pl - ps) * np.clip(lv, 0, 1.15)[:, None]
    pc = pc + np.array([0.0, 0.05, 0.02]) * (al[:, None] > 0.8)   # paler lemon tips
    col[m] = pc[m]
    # disk
    m = part == 6
    fr_ = A[:, 0]; arm = (A[:, 1] < 0.5) ^ (A[:, 2] < 0.45)
    dc = np.where((fr_ < 0.28)[:, None], np.array([0.42, 0.40, 0.10]),
                  np.where((fr_ > 0.82)[:, None], np.array([0.62, 0.30, 0.04]),
                           np.array([0.26, 0.12, 0.04])))
    dc = dc * np.where(arm, 0.72, 1.06)[:, None]
    dc = dc + (np.array([0.95, 0.55, 0.08]) - dc) * ((fr_ > 0.62) & (fr_ < 0.8) & (rnd[:, 1] < 0.45))[:, None] * 0.7
    dc = dc * (0.75 + 0.45 * sm(0.5 + 0.6 * sidel * fr_))[:, None]
    col[m] = dc[m]
    # greens: sepals, receptacle, stems, leaves
    gl = pal(LEAF_LIT, s); gs = pal(LEAF_SH, s)
    m = (part == 3) | (part == 2) | (part == 0)
    lvg = 0.25 + 0.45 * sm(0.5 + 0.6 * sidel) + 0.15 * (rnd[:, 0] - 0.5)
    lvg = np.where(part == 0, 0.05 + 0.32 * A[:, 0] ** 2 + 0.25 * (A[:, 1] > 0.5) * (sx > CX) + 0.25 * (A[:, 1] < 0.5) * (sx <= CX), lvg)
    gc = gs + (gl - gs) * np.clip(lvg, 0, 1)[:, None]
    col[m] = gc[m]
    m = part == 1
    trans = np.abs(nrm @ sund)
    lvl = 0.12 + 0.55 * sm(0.5 + 0.7 * sidel) * (0.4 + 0.6 * trans) + 0.3 * A[:, 2] * 4 + 0.12 * (rnd[:, 0] - 0.5)
    lvl = lvl + 0.25 * (A[:, 1] < 0.03)    # midrib
    lc = gs + (gl - gs) * np.clip(lvl, 0, 1.1)[:, None]
    col[m] = lc[m]
    col = col * lt[None]
    # aerial perspective for distant flowers
    zt = org[fr][:, 2]
    haze = pal(SKY_HOR, s) * 0.6 + pal(SKY_MID, s) * 0.4
    col = col + (haze[None] - col) * (1 - np.exp(-zt / 55.0))[:, None] * 0.85
    col = broken(col, rnd, hue=0.14, sat=0.16, val=0.09, acc=0.07, acc_rot=0.32)
    return scr.astype(np.float32), col


def post(img, sx, sy, s):
    from scipy.ndimage import zoom, gaussian_filter
    lum = img.max(2)
    br = np.clip(img - 0.78, 0, None)
    small = br[::4, ::4]
    b1 = gaussian_filter(small, (6, 6, 0))
    b2 = gaussian_filter(small, (22, 22, 0))
    b = 0.55 * b1 + 0.9 * b2
    b = np.repeat(np.repeat(b, 4, 0), 4, 1)[:H, :W]
    img = img + b * pal(GLOW, s)[None, None] * 1.1
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.28 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.7)) ** 2)
    img = img * vig[..., None]
    # gentle filmic shoulder
    img = img / (1 + 0.18 * np.maximum(img - 0.8, 0))
    return np.clip(img, 0, 1)


def render(S, fi):
    s, (sx, sy), quads, cols, tilts, kspec, groups = build_frame(S, fi)
    grout = pal(GROUT, s).astype(np.float64)
    img = np.empty((H, W, 3), np.float32); img[:] = grout
    lt = pal(LIGHT, s)
    dx, dy = sx - CX, sy - YH * 0.9
    dn = math.hypot(dx, dy)
    el = math.radians(38)
    ld = (dx / dn * math.cos(el), dy / dn * math.cos(el), math.sin(el))
    light = np.array([sx, sy, 650.0, ld[0], ld[1], ld[2], 0.55, 0.22, 0.55, lt[0], lt[1], lt[2]], np.float64)
    raster(img, quads, cols, tilts, kspec, groups, light, grout)
    return post(img, sx, sy, s)
