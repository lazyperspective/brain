"""Moving life: fishing fleet, docked ships, windmill sails, carts, chimney smoke, gulls, wakes.
Everything is a function of phase t/T so the 5 s clip loops seamlessly."""
import numpy as np
from common import *

rng = np.random.default_rng(11)


def hx(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.uint8)


def vox(size, heading, fn):
    """voxelize fn(bx,by,bz)->(occ, rgb) in a rotated object frame; model centre at grid centre (z0 = 2 below origin)"""
    nx, ny, nz, zoff = size
    g = np.mgrid[0:nx, 0:ny, 0:nz].reshape(3, -1).astype(float) + 0.5
    x = g[0] - nx / 2; y = g[1] - ny / 2; z = g[2] - zoff
    c, s = np.cos(-heading), np.sin(-heading)
    bx = c * x - s * y; by = s * x + c * y
    occ, rgb = fn(bx, by, z)
    mocc = occ.reshape(nx, ny, nz).astype(np.uint8)
    mcol = np.zeros((nx, ny, nz, 3), np.uint8)
    mcol.reshape(-1, 3)[occ] = rgb[occ]
    # tiny per-voxel jitter
    j = rng.normal(0, 6, mcol.shape)
    mcol = np.clip(mcol + j * mocc[..., None], 0, 255).astype(np.uint8)
    return mocc, mcol


def in_quad(px, pz, pts):
    ok = np.ones_like(px, bool)
    n = len(pts)
    for i in range(n):
        ax, az = pts[i]; bx, bz = pts[(i + 1) % n]
        ok &= ((bx - ax) * (pz - az) - (bz - az) * (px - ax)) >= 0
    return ok


def fishing_boat(bx, by, bz):
    n = len(bx)
    rgb = np.zeros((n, 3), np.uint8)
    hb = np.where(bx > 0, 2.1 * np.clip(1 - (bx / 5.8) ** 2, 0, 1) ** 0.6, 2.1 * np.clip(1 - (bx / 6.2) ** 4, 0, 1) ** 0.5)
    ztop = 0.9 + 0.035 * bx ** 2
    hull = (np.abs(by) < hb) & (bz > -1.2) & (bz < ztop) & (np.abs(bx) < 6.2)
    inner = (np.abs(by) < hb - 0.9) & (bz > 0.35)
    hull &= ~inner
    rgb[hull] = hx('#24505e')
    rgb[hull & (bz > 0.1)] = hx('#efe3c6')
    rgb[hull & (bz > ztop - 0.6)] = hx('#9b3b22')
    deck = (np.abs(by) < hb - 0.4) & (bz > -0.2) & (bz < 0.35) & (np.abs(bx) < 5.8)
    rgb[deck] = hx('#a77a4c')
    mast = (np.abs(bx - 0.8) < 0.5) & (np.abs(by) < 0.5) & (bz > 0) & (bz < 7.6)
    rgb[mast] = hx('#5e3e26')
    sa = np.radians(58.0)
    sx_ = (bx - 0.8) * np.cos(sa) + by * np.sin(sa)          # along the sail
    sy_ = -(bx - 0.8) * np.sin(sa) + by * np.cos(sa)         # across the sail
    sail_pts = [(-3.3, 1.6), (2.9, 1.6), (3.2, 7.4), (-2.2, 8.0)]
    belly = 0.6 * np.sin(np.clip((sx_ + 3.3) / 6.5, 0, 1) * np.pi)
    sail = in_quad(sx_, bz, sail_pts) & (np.abs(sy_ - 0.6 - belly) < 0.6)
    sc = np.tile(hx('#d4542a'), (n, 1))
    sun = (sx_ - 0.1) ** 2 + (bz - 4.7) ** 2 < 1.75 ** 2
    sc[sun] = hx('#f3c24a')
    stripe = (np.abs(bz - 2.3) < 0.5)
    sc[stripe & ~sun] = hx('#e9a23a')
    rgb[sail] = sc[sail]
    occ = hull | deck | mast | sail
    return occ, rgb


def ship(bx, by, bz):
    n = len(bx)
    rgb = np.zeros((n, 3), np.uint8)
    L2 = 10.5
    hb = np.where(bx > 0, 3.2 * np.clip(1 - (bx / (L2 + 0.5)) ** 2, 0, 1) ** 0.55, 3.2 * np.clip(1 - (bx / (L2 + 1.5)) ** 6, 0, 1) ** 0.5)
    ztop = 2.2 + 0.02 * bx ** 2 + np.where(bx < -6, 2.2, 0.0)
    hull = (np.abs(by) < hb) & (bz > -1.6) & (bz < ztop) & (np.abs(bx) < L2 + 1.5)
    inner = (np.abs(by) < hb - 0.9) & (bz > 1.4) & (bx > -6)
    hull &= ~inner
    rgb[hull] = hx('#5b3a26')
    band = hull & (np.abs(bz - 1.0) < 0.5)
    rgb[band] = hx('#d39a3c')
    win = band & ((np.floor(bx) % 2) == 0) & (np.abs(by) > hb - 1.0)
    rgb[win] = hx('#2c2418')
    rgb[hull & (bz < 0.0)] = hx('#3e5a52')
    deck = (np.abs(by) < hb - 0.4) & (bz > 0.6) & (bz < 1.4) & (np.abs(bx) < L2 + 0.5)
    rgb[deck] = hx('#b08a58')
    occ = hull | deck
    for mx_, h in ((3.5, 13.0), (-3.0, 11.0)):
        mast = (np.abs(bx - mx_) < 0.5) & (np.abs(by) < 0.5) & (bz > 1) & (bz < h)
        rgb[mast] = hx('#4e3420'); occ |= mast
        for yz, w in ((h - 2.5, 4.2), (h - 6.0, 5.2)):
            yard = (np.abs(bx - mx_) < 0.5) & (np.abs(by) < w) & (np.abs(bz - yz) < 0.5)
            rgb[yard] = hx('#e9dcc0'); occ |= yard
            sailv = (np.abs(bx - mx_ - 0.6) < 0.5) & (np.abs(by) < w - 0.4) & (bz < yz) & (bz > yz - 2.6 - 0.3 * (w - np.abs(by)))
            rgb[sailv] = hx('#f1e6cc'); occ |= sailv
        flag = (np.abs(by) < 0.5) & (bz > h) & (bz < h + 1.0) & (bx > mx_ - 0.5) & (bx < mx_ + 2.5)
        rgb[flag] = hx('#c8322a'); occ |= flag
    bows = (bx > L2) & (bx < L2 + 5) & (np.abs(by) < 0.5) & (np.abs(bz - (2.6 + (bx - L2) * 0.35)) < 0.5)
    rgb[bows] = hx('#4e3420'); occ |= bows
    return occ, rgb


def cart(bx, by, bz):
    n = len(bx)
    rgb = np.zeros((n, 3), np.uint8)
    body = (np.abs(bx) < 1.5) & (np.abs(by) < 1.0) & (bz > 0) & (bz < 1.0)
    rgb[body] = hx('#8a5a36')
    canopy = (np.abs(bx + 0.0) < 1.0) & (np.abs(by) < 1.0) & (bz >= 1.0) & (bz < 2.0)
    rgb[canopy] = hx('#efe0bc') if rng.random() < 0.5 else hx('#d9693a')
    ox_ = (bx > 1.5) & (bx < 2.5) & (np.abs(by) < 0.5) & (bz > 0) & (bz < 1.0)
    rgb[ox_] = hx('#6a4a3a')
    return body | canopy | ox_, rgb


class Life:
    def __init__(self, anchors, T):
        self.T = T
        self.an = anchors
        # --- fleet lane (local u,v -> world) through the harbour mouth into the sea-gate
        g = anchors['gate']
        p0 = np.array(g['p0']); gd = np.array(g['dir'])
        pts = [p0 + gd * 34.0, p0, np.array(tw(121, 45)), np.array(tw(142, 64)), np.array(tw(160, 112)), np.array(tw(168, 175))]
        self.lane = pts[::-1]            # from open sea to the gate
        seg = [np.linalg.norm(self.lane[i + 1] - self.lane[i]) for i in range(len(self.lane) - 1)]
        self.seglen = np.array(seg); self.cum = np.concatenate([[0], np.cumsum(seg)])
        self.spacing = 29.0
        self.nboats = int(self.cum[-1] / self.spacing) + 1
        self.boat_models = [vox((17, 17, 14, 2.0), h, fishing_boat) for h in np.linspace(0, 2 * np.pi, 32, endpoint=False)]
        # --- docked ships / boats at piers
        self.docked = []
        piers = anchors['piers']
        for idx, (pi, side, kind) in enumerate([(0, 1, 'ship'), (1, -1, 'boat'), (2, 1, 'boat'), (3, -1, 'ship'), (3, 1, 'boat')]):
            p = piers[pi]
            pin, pout, d = np.array(p['in']), np.array(p['out']), np.array(p['dir'])
            perp = np.array([-d[1], d[0]])
            head = np.arctan2(d[1], d[0])
            if kind == 'ship':
                pos = (pin + pout) / 2 + perp * side * 5.2 + d * 1.5
                m = vox((30, 30, 18, 2.0), head, ship)
            else:
                pos = pin * 0.35 + pout * 0.65 + perp * side * 3.6
                m = vox((17, 17, 14, 2.0), head + np.pi, fishing_boat)
            self.docked.append((pos, m, rng.random(), kind))
        # --- windmills
        self.mills = anchors['windmills']
        # --- carts on terrace ring roads
        self.rings = [c for c in anchors['carts'] if c['ring'] in (1, 2, 3)]
        self.cart_models = {ax: vox((7, 7, 5, 0.0), ax * np.pi / 2, cart) for ax in range(4)}
        # --- chimneys
        self.chim = np.array(anchors['chimneys'])
        self.chim_phase = rng.random(len(self.chim))
        # --- gulls
        self.gulls = [(rng.uniform(16, 34), rng.random(), rng.choice([-1, 1]), rng.uniform(64, 88), rng.random()) for _ in range(11)]
        # nostril (for breathing ripples)
        self.nostril = anchors.get('nostril')

    # ------------------------------------------------------------------
    def lane_pos(self, s):
        i = min(np.searchsorted(self.cum, s, side='right') - 1, len(self.seglen) - 1)
        f = (s - self.cum[i]) / self.seglen[i]
        p = self.lane[i] * (1 - f) + self.lane[i + 1] * f
        d = self.lane[i + 1] - self.lane[i]
        h = np.arctan2(d[1], d[0])
        # ease heading across corners
        if f < 0.25 and i > 0:
            d0 = self.lane[i] - self.lane[i - 1]
            h0 = np.arctan2(d0[1], d0[0])
            dh = (h - h0 + np.pi) % (2 * np.pi) - np.pi
            h = h0 + dh * (0.5 + 2 * f)
        elif f > 0.75 and i < len(self.seglen) - 1:
            d1 = self.lane[i + 2] - self.lane[i + 1]
            h1 = np.arctan2(d1[1], d1[0])
            dh = (h1 - h + np.pi) % (2 * np.pi) - np.pi
            h = h + dh * (f - 0.75) * 2
        return p, h

    def objects(self, t):
        """list of (mocc, mcol, origin(x,y,z), seed, reflect, wake_heading or None)"""
        ph = t / self.T
        objs = []
        for b in range(self.nboats):
            s = (b + ph) * self.spacing
            if s > self.cum[-1]:
                continue
            p, h = self.lane_pos(s)
            hi = int(round(h / (2 * np.pi) * 32)) % 32
            mocc, mcol = self.boat_models[hi]
            bob = 0.25 * np.sin(2 * np.pi * (2 * ph) + s * 0.21)
            o = (p[0] - mocc.shape[0] / 2, p[1] - mocc.shape[1] / 2, W - 2.0 + bob)
            objs.append((mocc, mcol, o, 101, True, (p, h, 1.0)))
        for k, (pos, m, phs, kind) in enumerate(self.docked):
            mocc, mcol = m
            bob = (0.18 if kind == 'ship' else 0.28) * np.sin(2 * np.pi * (ph + phs))
            o = (pos[0] - mocc.shape[0] / 2, pos[1] - mocc.shape[1] / 2, W - 2.0 + bob)
            objs.append((mocc, mcol, o, 200 + k, True, None))
        for k, mill in enumerate(self.mills):
            objs.append(self.mill_model(mill, ph, k) + (300 + k, False, None))
        for ring in self.rings:
            objs.extend(self.carts(ring, ph))
        return objs

    def mill_model(self, mill, ph, k):
        hub = np.array(mill['hub']); fac = np.array(mill['facing'] + [0.0])
        e1 = np.array([-fac[1], fac[0], 0.0]); e2 = np.array([0, 0, 1.0])
        ang = 2 * np.pi * (ph * 0.25) * (1 if k % 2 else -1) + k * 0.7
        N = 23
        mocc = np.zeros((N, N, N), np.uint8); mcol = np.zeros((N, N, N, 3), np.uint8)
        org = hub - N / 2
        for blade in range(4):
            a = ang + blade * np.pi / 2
            dirb = np.cos(a) * e1 + np.sin(a) * e2
            perp = -np.sin(a) * e1 + np.cos(a) * e2
            for r in np.arange(0.0, 7.6, 0.3):
                for w in np.arange(-0.3, 2.3, 0.3):
                    if r < 1.4 and w > 0.1:
                        continue
                    p = hub + dirb * r + perp * w + fac * 0.9
                    q = np.floor(p - org).astype(int)
                    if (q < 0).any() or (q >= N).any():
                        continue
                    spar = w < 0.0
                    lattice = False
                    mocc[q[0], q[1], q[2]] = 1
                    if spar or lattice:
                        mcol[q[0], q[1], q[2]] = (120, 84, 56)
                    else:
                        mcol[q[0], q[1], q[2]] = (246, 234, 210)
        q = np.floor(hub + fac * 0.9 - org).astype(int)
        mocc[q[0], q[1], q[2]] = 1; mcol[q[0], q[1], q[2]] = (80, 54, 36)
        return (mocc, mcol, tuple(org))

    def carts(self, ring, ph):
        a, b = self.an['A_SH'] * ring['rho'], self.an['B_SH'] * ring['rho']
        perim = np.pi * (3 * (a + b) - np.sqrt((3 * a + b) * (a + 3 * b)))
        n = max(4, int(perim / 22))
        out = []
        dirn = 1 if ring['ring'] % 2 else -1
        for c in range(n):
            th = 2 * np.pi * (c + ph * dirn) / n + ring['ring'] * 0.9
            u, v = a * np.cos(th), b * np.sin(th)
            x, y = tw(u, v)
            du, dv = -a * np.sin(th) * dirn, b * np.cos(th) * dirn
            tx = du * HD[0] + dv * LV[0]; ty = du * HD[1] + dv * LV[1]
            ang = np.arctan2(ty, tx)
            axq = int(round(ang / (np.pi / 2))) % 4
            mocc, mcol = self.cart_models[axq]
            o = (x - 3.5, y - 3.5, ring['z'])
            out.append((mocc, mcol, o, 400 + c, False, None))
        return out

    def smoke(self, t):
        ph = t / self.T
        wind = 0.75 * RV + 0.35 * F
        cubes = []
        npuff = 7
        for k, c in enumerate(self.chim):
            for i in range(npuff):
                a = (i / npuff + ph + self.chim_phase[k]) % 1.0
                rise = 10.0 * a ** 0.8
                drift = 9.0 * a ** 1.4
                wob = 0.6 * np.sin(2 * np.pi * (a * 2 + k * 0.37))
                pos = c + np.array([wind[0] * drift + wob * F[0], wind[1] * drift + wob * F[1], rise])
                hs = 0.35 + 1.35 * a
                al = 0.9 * min(1.0, a * 8) * (1 - a) ** 1.1
                tint = 0.92 + 0.08 * np.sin(k * 3.1 + i)
                cubes.append([pos[0], pos[1], pos[2], hs, al, 0.78 * tint, 0.70 * tint, 0.74 * tint])
        return np.array(cubes, np.float64)

    def birds(self, t, S):
        ph = t / self.T
        out = []
        cx, cy = tw(0, 0)
        for (rad, p0, dr, z, fp) in self.gulls:
            a = 2 * np.pi * (p0 + dr * ph)
            x = cx + rad * np.cos(a); y = cy + rad * np.sin(a)
            zz = W + z + 2.0 * np.sin(2 * np.pi * (ph + fp))
            sx, sy = project([x, y, zz])
            # heading on screen
            dx, dy = -np.sin(a) * dr, np.cos(a) * dr
            hsx, hsy = project([x + dx, y + dy, zz])
            hv = np.array([hsx - sx, hsy - sy]); hv /= np.linalg.norm(hv) + 1e-9
            flap = np.sin(2 * np.pi * (9 * ph + fp))
            out.append([sx * S / SCALE, sy * S / SCALE, 2.5 * S, flap, hv[0], hv[1], 2.0, 1.75, 1.45])
        # a skein of distant birds crossing the glow (dark against the light)
        for i in range(7):
            s = (ph + i * 0.013) % 1.0
            x = -0.15 + 1.3 * s + 0.02 * (i % 2)
            y = 0.085 + 0.012 * abs(i - 3) + 0.03 * s
            flap = np.sin(2 * np.pi * (10 * ph + i * 0.3))
            out.append([x * WIDTH * S / SCALE, y * HEIGHT * S / SCALE, 1.3 * S, flap, 1.0, 0.0, 0.45, 0.30, 0.22])
        return np.array(out, np.float64)

    def wake(self, t, shape):
        wk = np.zeros(shape)
        ph = t / self.T
        X, Y = np.meshgrid(np.arange(shape[0]) + 0.5, np.arange(shape[1]) + 0.5, indexing='ij')
        for b in range(self.nboats):
            s = (b + ph) * self.spacing
            if s > self.cum[-1]:
                continue
            p, h = self.lane_pos(s)
            x0, x1 = int(max(p[0] - 26, 0)), int(min(p[0] + 26, shape[0]))
            y0, y1 = int(max(p[1] - 26, 0)), int(min(p[1] + 26, shape[1]))
            if x1 <= x0 or y1 <= y0:
                continue
            dx = X[x0:x1, y0:y1] - p[0]; dy = Y[x0:x1, y0:y1] - p[1]
            al = -(dx * np.cos(h) + dy * np.sin(h)) - 4.0
            lat = -dx * np.sin(h) + dy * np.cos(h)
            v = np.clip(1 - np.abs(np.abs(lat) - al * 0.36 - 1.2) / 0.9, 0, 1) * (al > 0) * np.clip(1 - al / 22, 0, 1)
            v += np.clip(1 - np.abs(lat) / 1.6, 0, 1) * (al > -2) * np.clip(1 - al / 9, 0, 1) * 0.8
            wk[x0:x1, y0:y1] += 0.55 * v
        if self.nostril is not None:
            nx_, ny_ = self.nostril
            x0, x1 = int(nx_ - 20), int(nx_ + 20); y0, y1 = int(ny_ - 20), int(ny_ + 20)
            dx = X[x0:x1, y0:y1] - nx_; dy = Y[x0:x1, y0:y1] - ny_
            r = np.hypot(dx, dy)
            for k in range(2):
                q = (2 * ph + k * 0.5) % 1.0
                rr = 2.0 + 16.0 * q
                wk[x0:x1, y0:y1] += 0.35 * (1 - q) * np.clip(1 - np.abs(r - rr) / 0.8, 0, 1)
        return np.clip(wk, 0, 0.9)
