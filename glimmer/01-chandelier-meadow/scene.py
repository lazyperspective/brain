"""Scene description for 01-chandelier-meadow.

All motion is a function of the loop phase t in [0, 1): sway, spin, the
candle-light wave and the rising drops are periodic, so drawing 60 == drawing 0.
"""
import math
import numpy as np
from raster import (NP, T_CAP, T_DROP, T_OCTA, T_SPEAR, T_BALL, T_RING, T_LEAF,
                    T_GLOW, T_FLAME, T_ELL, S_TINT, S_LIT, S_SEED, S_OPA, S_GLOSS,
                    S_SPIN, S_TILT, S_BRIGHT, S_MAT, S_EMIT)

W, H = 1080, 1350
TAU = 2 * math.pi

CLEAR = (0.80, 0.87, 1.0)
WARMCLEAR = (1.0, 0.9, 0.78)
AMETHYST = (0.66, 0.34, 1.0)
SAPPHIRE = (0.22, 0.42, 1.0)
RUBY = (1.0, 0.16, 0.3)
ROSE = (1.0, 0.48, 0.78)
CITRINE = (1.0, 0.7, 0.22)
EMERALD = (0.2, 0.95, 0.55)
AQUA = (0.35, 0.92, 1.0)
LEAFG = [(0.12, 0.85, 0.5), (0.1, 0.7, 0.62), (0.25, 0.9, 0.42), (0.15, 0.6, 0.75)]


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def wave(x, t):
    """Candle-light ignition wave sweeping left to right once per loop."""
    p = (t - (x + 220.0) / 1520.0) % 1.0
    rise = smoothstep(0.0, 0.04, p)
    k = 0.38
    e = (math.exp(-p / k) - math.exp(-1 / k)) / (1 - math.exp(-1 / k))
    flash = 0.22 * math.exp(-((p - 0.04) / 0.045) ** 2)
    return rise * e + flash


def breeze(x, t, ph=0.0):
    a = TAU * (t - x / 1800.0) + ph
    return math.sin(a) + 0.3 * math.sin(2 * a + 1.3)


def axis_ang(vx, vy):
    """raster angle whose local 'down' axis points along (vx, vy)."""
    return math.atan2(-vx, vy)


def hue_rot(c, a):
    """rotate an rgb tint around the grey axis by angle a (radians)."""
    r, g, b = c
    k = 0.57735
    ca, sa = math.cos(a), math.sin(a)
    dot = (r + g + b) * k
    cx = (k * (b - g), k * (r - b), k * (g - r))
    return tuple(max(0.0, v * ca + cxv * sa + k * dot * (1 - ca)) for v, cxv in zip(c, cx))


class PL:
    """primitive list with depth keys"""

    def __init__(self):
        self.rows = []
        self.keys = []

    def add(self, typ, geo, tint, key=0.0, lit=0.0, seed=0.0, opa=1.0, gloss=1.0, spin=0.0,
            tilt=0.0, bright=1.0, mat=0, emit=0.0):
        r = np.zeros(NP)
        r[0] = typ
        r[1:1 + len(geo)] = geo
        r[S_TINT:S_TINT + 3] = tint
        r[S_LIT] = lit
        r[S_SEED] = seed
        r[S_OPA] = opa
        r[S_GLOSS] = gloss
        r[S_SPIN] = spin
        r[S_TILT] = tilt
        r[S_BRIGHT] = bright
        r[S_MAT] = mat
        r[S_EMIT] = emit
        self.rows.append(r)
        self.keys.append(key)

    def extend_sorted(self, other):
        if not other.rows:
            return
        order = sorted(range(len(other.rows)), key=lambda i: other.keys[i])
        for i in order:
            self.rows.append(other.rows[i])
            self.keys.append(0.0)

    def array(self):
        if not self.rows:
            return np.zeros((0, NP))
        return np.array(self.rows)


# ----------------------------------------------------------------------------
# chains
# ----------------------------------------------------------------------------

def bezier(pts, n):
    p = np.array(pts, dtype=float)
    out = []
    for i in range(n + 1):
        s = i / n
        q = p.copy()
        while len(q) > 1:
            q = q[:-1] * (1 - s) + q[1:] * s
        out.append(q[0])
    return np.array(out)


def resample(poly, step):
    seg = np.diff(poly, axis=0)
    L = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.concatenate([[0], np.cumsum(L)])
    n = max(2, int(cum[-1] / step))
    ss = np.linspace(0, cum[-1], n + 1)
    x = np.interp(ss, cum, poly[:, 0])
    y = np.interp(ss, cum, poly[:, 1])
    return np.stack([x, y], 1)


def chain(pl, poly, link, lit, key=0.0, bright=1.0, seed=0.0, opa=1.0):
    """brass chain along a polyline: alternating face-on and edge-on links."""
    pts = resample(poly, link * 0.78)
    wire = max(0.45, link * 0.11)
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        mx, my = (a + b) / 2
        dx, dy = b - a
        ang = math.atan2(dy, dx)
        if i % 2 == 0:
            pl.add(T_RING, [mx, my, ang, link * 0.22, link * 0.2, wire], (1, 1, 1), key + i * 1e-4,
                   lit=lit, gloss=0.3, bright=bright, mat=0, opa=opa)
        else:
            ex, ey = math.cos(ang) * link * 0.42, math.sin(ang) * link * 0.42
            pl.add(T_CAP, [mx - ex, my - ey, mx + ex, my + ey, wire * 1.15, wire * 1.15], (1, 1, 1),
                   key + i * 1e-4, lit=lit, gloss=0.3, bright=bright, mat=0, opa=opa)


def tube(pl, pts, r, lit, key=0.0, mat=0, bright=1.0, gloss=0.3, keys=None, opa=1.0):
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        k = key if keys is None else keys[i]
        rr0 = r if np.isscalar(r) else r[i]
        rr1 = r if np.isscalar(r) else r[i + 1]
        pl.add(T_CAP, [a[0], a[1], b[0], b[1], rr0, rr1], (1, 1, 1), k, lit=lit, gloss=gloss,
               bright=bright, mat=mat, opa=opa)


# ----------------------------------------------------------------------------
# chandelier
# ----------------------------------------------------------------------------

class Chandelier:
    def __init__(self, kind, pivot, size, tint, seed, ampl=0.06, pivot_amp=8.0, ph=0.0,
                 spin_amp=0.12, tilt=0.32, lit_scale=1.0, base=None, stem_ctrl=None, bright=1.0):
        self.kind = kind
        self.pivot0 = np.array(pivot, float)
        self.size = size
        self.tint = tint
        self.seed = seed
        self.ampl = ampl
        self.pivot_amp = pivot_amp
        self.ph = ph
        self.spin_amp = spin_amp
        self.tilt = tilt
        self.lit_scale = lit_scale
        self.base = base
        self.stem_ctrl = stem_ctrl
        self.bright = bright
        rng = np.random.default_rng(int(seed * 1000) % (2 ** 31))
        self.rng_state = rng
        self._build_model(rng)

    # local model ----------------------------------------------------------
    def _build_model(self, rng):
        k = self.kind
        m = {}
        if k == 'grand':
            m['crown'] = (0.17, 0.27, 16)
            m['arms'] = [(6, 0.52, 0.52, 0.40, 0.16, 0.0), (10, 1.0, 1.0, 0.80, 0.21, 0.5)]
            m['balls'] = [(0.33, 0.06), (0.98, 0.115), (1.42, 0.08), (1.74, 0.065), (2.04, 0.085)]
            m['col'] = (0.06, 2.0, 0.026)
            m['hoops'] = [(1.16, 0.92, 52, (2, 7), 'mix'), (1.46, 0.68, 38, (1, 5), 'mix'),
                          (1.74, 0.45, 26, (1, 3), 'spear'), (1.96, 0.25, 12, (0, 2), 'pear')]
            m['final'] = (2.2, 0.07, 0.13)
            m['bead'] = 0.02
            m['swag_beads'] = (9, 15)
        elif k == 'nod':
            m['crown'] = (0.15, 0.22, 10)
            m['arms'] = [(5, 0.55, 1.0, 0.42, 0.22, 0.0)]
            m['balls'] = [(0.3, 0.08), (0.75, 0.13), (1.25, 0.1)]
            m['col'] = (0.05, 1.3, 0.03)
            m['hoops'] = [(0.92, 0.8, 20, (1, 4), 'mix'), (1.15, 0.46, 12, (0, 2), 'pear')]
            m['final'] = (1.42, 0.08, 0.15)
            m['bead'] = 0.03
            m['swag_beads'] = (0, 9)
        else:  # bud: closed bell of drops
            m['crown'] = None
            m['arms'] = []
            m['balls'] = [(0.2, 0.12)]
            m['col'] = (0.0, 0.25, 0.04)
            m['hoops'] = [(0.22, 0.32, 7, (0, 1), 'pear'), (0.3, 0.16, 4, (0, 1), 'pear')]
            m['final'] = (0.55, 0.12, 0.2)
            m['bead'] = 0.05
            m['swag_beads'] = (0, 0)
        # per-strand randomness
        strands = []
        for hi, (y, r, n, (l0, l1), mode) in enumerate(m['hoops']):
            off = rng.uniform(0, TAU)
            for j in range(n):
                phi = off + TAU * j / n
                nb = int(rng.integers(l0, l1 + 1))
                if mode == 'spear':
                    dk = 'spear'
                elif mode == 'pear':
                    dk = 'pear'
                else:
                    u = rng.random()
                    dk = 'pear' if u < 0.62 else ('spear' if u < 0.84 else 'ball')
                sz = rng.uniform(0.7, 1.35) * (1.25 if nb >= 4 else 1.0)
                strands.append(dict(hoop=hi, phi=phi, y=y, r=r, nb=nb, dk=dk, sz=sz,
                                    ph=rng.uniform(0, TAU), tw=rng.uniform(0, TAU),
                                    sd=rng.uniform(0, 100)))
        m['strands'] = strands
        self.m = m

    # pose -------------------------------------------------------------------
    def pose(self, t):
        b = breeze(self.pivot0[0], t, self.ph)
        b_lag = breeze(self.pivot0[0], t - 0.07, self.ph)
        piv = self.pivot0 + np.array([self.pivot_amp * b, -abs(self.pivot_amp) * 0.12 * b * b])
        theta = self.ampl * b_lag
        spin = self.spin_amp * math.sin(TAU * t + self.ph * 0.7) + self.seed
        return piv, theta, spin, b

    def proj(self, pose, x, y, z):
        piv, theta, spin, _ = pose
        cs, sn = math.cos(spin), math.sin(spin)
        x1 = x * cs + z * sn
        z1 = -x * sn + z * cs
        cb, sb = math.cos(self.tilt), math.sin(self.tilt)
        y2 = y * cb + z1 * sb
        z2 = z1 * cb - y * sb
        ct, st = math.cos(theta), math.sin(theta)
        X = x1 * ct - y2 * st
        Y = x1 * st + y2 * ct
        return piv[0] + self.size * X, piv[1] + self.size * Y, z2

    def strand_anchor(self, t, s):
        """screen position of a strand's end drop at time t (for rising drops)."""
        pose = self.pose(t)
        x, y, z = s['r'] * math.cos(s['phi']), s['y'], s['r'] * math.sin(s['phi'])
        ax, ay, az = self.proj(pose, x, y, z)
        alpha = pose[1] * 0.6
        L = (s['nb'] * 2.5 + 3.0) * self.m['bead'] * self.size
        return np.array([ax - math.sin(alpha) * L, ay + math.cos(alpha) * L]), az

    # drawing -------------------------------------------------------------------
    def draw(self, pl, t, wave_fn, boil_rng, hide=None):
        m = self.m
        S = self.size
        pose = self.pose(t)
        piv, theta, spin, bz = pose
        tint = self.tint
        sd = self.seed
        BR = self.bright
        bead = m['bead']
        local = PL()

        def litat(x):
            return (0.3 + 0.7 * wave_fn(x, t)) * self.lit_scale

        # hanging pendulum angle (lagging) for free drops
        th_l = self.ampl * breeze(self.pivot0[0], t - 0.13, self.ph) * 0.55

        def hang(ax, ay, az, nb, dk, sz, ph, tw, ssd, key):
            alpha = th_l + 0.05 * math.sin(TAU * 2 * t + ph) + 0.02 * math.sin(TAU * 3 * t + ph * 1.7)
            hx, hy = -math.sin(alpha), math.cos(alpha)
            br = bead * S
            lt = litat(ax)
            x, y = ax, ay
            for j in range(nb):
                x += hx * br * 1.25
                y += hy * br * 1.25
                local.add(T_OCTA, [x, y, br, alpha + 0.3 * j], tint, key + 1e-5 * j, lit=lt,
                          seed=ssd + j, spin=0, tilt=tw + TAU * t, bright=BR, gloss=1.0)
                x += hx * br * 1.25
                y += hy * br * 1.25
            key2 = key + 1e-3
            twist = tw + 0.9 * math.sin(TAU * t + ph)
            if dk == 'pear':
                R = 0.028 * sz * S * (1.6 if self.kind != 'grand' else 1.0)
                L = R * 1.55
                cx, cy = x + hx * (L + R * 0.15), y + hy * (L + R * 0.15)
                local.add(T_DROP, [cx, cy, alpha, R, L, R * 0.12, 10], tint, key2, lit=lt, seed=ssd,
                          spin=twist, tilt=alpha * 2.0, bright=BR)
            elif dk == 'spear':
                sw = 0.02 * sz * S * (1.5 if self.kind != 'grand' else 1.0)
                sl = sw * 4.2
                cx, cy = x + hx * sl, y + hy * sl
                local.add(T_SPEAR, [cx, cy, alpha, sw, sl], tint, key2, lit=lt, seed=ssd,
                          spin=twist, tilt=alpha * 2.0, bright=BR)
            else:
                R = 0.026 * sz * S
                cx, cy = x + hx * R, y + hy * R
                local.add(T_BALL, [cx, cy, R], tint, key2, lit=lt, seed=ssd, spin=twist, bright=BR)

        # chain from pivot to canopy (short)
        cx0, cy0, _ = self.proj(pose, 0, 0.0, 0)
        # canopy
        lt0 = litat(cx0)
        ca, cbb = self.proj(pose, 0, 0.05, 0)[:2]
        local.add(T_ELL, [ca, cbb, theta, 0.09 * S, 0.035 * S], (1, 1, 1), -0.2, lit=lt0, mat=0,
                  gloss=0.6, bright=BR)
        # column
        y0c, y1c, rc = m['col']
        ys = np.linspace(y0c, y1c, 24)
        pts = [self.proj(pose, 0, yy, 0)[:2] for yy in ys]
        tube(local, pts, rc * S, lt0, key=-0.01, mat=0, bright=BR, gloss=0.12)
        # crown of upward spears
        if m['crown'] is not None:
            yc, rcw, nc = m['crown']
            hp = []
            for j in range(33):
                a = TAU * j / 32
                hp.append(self.proj(pose, rcw * math.cos(a), yc, rcw * math.sin(a)))
            for j in range(32):
                tube(local, [hp[j][:2], hp[j + 1][:2]], 0.011 * S, lt0, key=(hp[j][2] + hp[j + 1][2]) / 2,
                     bright=BR)
            for j in range(nc):
                a = TAU * j / nc + 0.1
                bx, by, bz_ = self.proj(pose, rcw * math.cos(a), yc, rcw * math.sin(a))
                tx, ty, _ = self.proj(pose, rcw * 1.25 * math.cos(a), yc - 0.2, rcw * 1.25 * math.sin(a))
                vx, vy = bx - tx, by - ty
                ln = math.hypot(vx, vy) + 1e-6
                sl = 0.07 * S * (1.0 + 0.35 * (j % 2))
                sw = 0.019 * S
                cx, cy = bx - vx / ln * sl, by - vy / ln * sl
                local.add(T_SPEAR, [cx, cy, axis_ang(vx, vy), sw, sl], tint, bz_ + 0.001, lit=lt0,
                          seed=sd + 50 + j, spin=spin * 2 + j, bright=BR)
        # crystal balls on the column
        for (yb, rb) in m['balls']:
            bx, by, bz_ = self.proj(pose, 0, yb, 0)
            local.add(T_BALL, [bx, by, rb * S], tint, 0.02 + rb, lit=litat(bx), seed=sd + yb * 10,
                      spin=spin * 3.0, tilt=theta, bright=BR)
        # arms, candles, swags
        cups_all = []
        for (na, ya, R, yc, cl, off) in m['arms']:
            cups = []
            for j in range(na):
                a = TAU * (j + off) / na
                ca_, sa_ = math.cos(a), math.sin(a)
                pts3 = []
                for q in np.linspace(0, 1, 11):
                    rr = R * q
                    yy = ya + 0.16 * R * math.sin(math.pi * q) * (1 - q * 0.3) - (ya - yc) * q ** 1.6
                    pts3.append(self.proj(pose, rr * ca_, yy, rr * sa_))
                p2 = [(p[0], p[1]) for p in pts3]
                keys = [(pts3[i][2] + pts3[i + 1][2]) / 2 for i in range(10)]
                rad = np.linspace(0.017, 0.009, 11) * S
                tube(local, p2, rad, litat(p2[-1][0]), keys=keys, bright=BR)
                cx, cy, cz = pts3[-1]
                lt = litat(cx)
                cups.append((cx, cy, cz, lt, a))
                # bobeche
                local.add(T_ELL, [cx, cy, theta, 0.065 * S, 0.022 * S], (1, 1, 1), cz + 0.001, lit=lt,
                          bright=BR, gloss=0.6)
                # candle
                ux, uy = math.sin(theta), -math.cos(theta)
                tx, ty = cx + ux * cl * S, cy + uy * cl * S
                local.add(T_CAP, [cx, cy - 0.01 * S, tx, ty, 0.014 * S, 0.013 * S], (1, 1, 1), cz + 0.002,
                          lit=lt, mat=1, gloss=0.2, bright=BR)
                # flame (world-up, flickers)
                fl = 0.2 + 0.8 * min(1.2, wave_fn(cx, t))
                fh = 0.065 * S * fl * (1 + 0.15 * boil_rng.standard_normal())
                fw = 0.016 * S * (0.6 + 0.4 * fl)
                fa = 0.12 * bz + 0.08 * boil_rng.standard_normal()
                local.add(T_FLAME, [tx, ty - fw * 0.3, fa, fh, fw], (1.0, 0.8, 0.5), cz + 0.003, lit=fl)
                local.add(T_GLOW, [tx, ty - fh * 0.4, 0.13 * S * (0.4 + 0.6 * fl), 0.06 * fl * fl],
                          (1.0, 0.55, 0.2), cz + 0.003)
                local.add(T_GLOW, [tx, ty - fh * 0.4, 0.03 * S, 0.3 * fl], (1.0, 0.8, 0.5), cz + 0.003)
                # drop under the cup + skirt of tiny pears
                hang(cx, cy + 0.02 * S, cz + 0.004, 2, 'pear', 1.6 if self.kind == 'grand' else 1.0,
                     a * 3, a * 2, sd + a * 17, cz + 0.004)
                if self.kind == 'grand':
                    for q in range(6):
                        aq = TAU * q / 6 + a
                        px, py, pz = self.proj(pose, R * ca_ + 0.06 * math.cos(aq), yc + 0.01,
                                               R * sa_ + 0.06 * math.sin(aq))
                        hang(px, py, pz, 0, 'pear', 0.55, aq * 5, aq, sd + aq * 31, pz + 0.0035)
            cups_all.append(cups)
        # swags between adjacent cups
        for ai, cups in enumerate(cups_all):
            nbs = m['swag_beads'][ai] if ai < len(m['swag_beads']) else 0
            if nbs == 0 or len(cups) < 2:
                continue
            na = len(cups)
            R = m['arms'][ai][2]
            yc = m['arms'][ai][3]
            for j in range(na):
                a0 = cups[j][4]
                a1 = cups[(j + 1) % na][4]
                if a1 < a0:
                    a1 += TAU
                sag = 0.2 + 0.14 * ai
                for q in range(1, nbs):
                    s = q / nbs
                    a = a0 + (a1 - a0) * s
                    rr = R * (1 - 0.18 * math.sin(math.pi * s))
                    yy = yc + 0.05 + sag * 4 * s * (1 - s)
                    bx, by, bz_ = self.proj(pose, rr * math.cos(a), yy, rr * math.sin(a))
                    local.add(T_OCTA, [bx, by, bead * S * 0.95, a], tint, bz_, lit=litat(bx),
                              seed=sd + q + j * 20, tilt=TAU * t + q, bright=BR)
        # hoops and strands
        for hi, (y, r, n, _, _) in enumerate(m['hoops']):
            hp = []
            for j in range(41):
                a = TAU * j / 40
                hp.append(self.proj(pose, r * math.cos(a), y, r * math.sin(a)))
            for j in range(40):
                tube(local, [hp[j][:2], hp[j + 1][:2]], 0.004 * S, lt0,
                     key=(hp[j][2] + hp[j + 1][2]) / 2 - 0.002, bright=BR * 0.7)
            # swags draped between strands of the top hoop
            if hi == 0 and self.kind == 'grand':
                ns = 14
                for j in range(ns):
                    a0 = TAU * j / ns + 0.11
                    a1 = TAU * (j + 1) / ns + 0.11
                    for q in range(1, 9):
                        sq = q / 9
                        a = a0 + (a1 - a0) * sq
                        rr = r * (1.0 + 0.04 * math.sin(math.pi * sq))
                        yy = y + 0.13 * 4 * sq * (1 - sq)
                        bx, by, bz_ = self.proj(pose, rr * math.cos(a), yy, rr * math.sin(a))
                        local.add(T_OCTA, [bx, by, bead * S * 0.8, a], tint, bz_ + 0.0005, lit=litat(bx),
                                  seed=sd + q + j * 20 + 500, tilt=TAU * t + q, bright=BR)
        for si, s in enumerate(m['strands']):
            if hide is not None and (id(self), si) in hide:
                continue
            x, y, z = s['r'] * math.cos(s['phi']), s['y'], s['r'] * math.sin(s['phi'])
            ax, ay, az = self.proj(pose, x, y, z)
            hang(ax, ay, az, s['nb'], s['dk'], s['sz'], s['ph'], s['tw'], sd + s['sd'], az)
        # final drop
        yf, Rf, Lf = m['final']
        fx, fy, fz = self.proj(pose, 0, yf - 0.06, 0)
        hang(fx, fy, fz + 0.03, 1, 'pear', Rf / 0.028, 1.0, 0.3, sd + 7, fz + 0.03)

        pl.extend_sorted(local)
        return pose


# ----------------------------------------------------------------------------
# other plants
# ----------------------------------------------------------------------------

def stem_points(base, top, bend, n=24, crook=None):
    bx, by = base
    tx, ty = top
    if crook is not None:
        return bezier([base, crook[0], crook[1], top], n)
    c1 = (bx + bend * 0.2, by + (ty - by) * 0.45)
    c2 = (tx - bend * 0.3, ty + (by - ty) * 0.2)
    return bezier([base, c1, c2, top], n)


def sway_poly(poly, base_y, amp):
    """bend a stem: horizontal displacement grows with height^2"""
    out = poly.copy()
    h = max(1.0, base_y - poly[:, 1].min())
    f = np.clip((base_y - poly[:, 1]) / h, 0, 1)
    out[:, 0] += amp * f ** 2
    return out


def glass_leaf(pl, x, y, ang, L, Wd, bend, tint, lit, seed, key, bright=1.0, nf=5, gloss=0.75, opa=0.95):
    pl.add(T_LEAF, [x, y, ang, L, Wd, bend, nf], tint, key, lit=lit, seed=seed, gloss=gloss,
           bright=bright, opa=opa)


class Spike:
    """crystal lupine: whorls of small bell drops up a chain stem"""

    def __init__(self, base, height, size, tint, seed, lean=0.0):
        self.base = np.array(base, float)
        self.height = height
        self.size = size
        self.tint = tint
        self.seed = seed
        self.lean = lean
        rng = np.random.default_rng(int(seed * 977) % (2 ** 31))
        self.ph = rng.uniform(0, TAU)
        self.leaves = [(rng.uniform(0.04, 0.3), rng.choice([-1, 1]) * rng.uniform(0.35, 0.9),
                        rng.uniform(0.5, 1.0), rng.uniform(-0.25, 0.25), LEAFG[rng.integers(4)])
                       for _ in range(rng.integers(2, 4))]

    def draw(self, pl, t, wave_fn, boil_rng, bright=1.0):
        b = breeze(self.base[0], t, self.ph)
        top = self.base + np.array([self.lean * self.height, -self.height])
        poly = stem_points(self.base, top, self.lean * self.height * 0.5)
        poly = sway_poly(poly, self.base[1], b * self.height * 0.05)
        lit = 0.25 + 0.75 * wave_fn(self.base[0], t)
        local = PL()
        S = self.size
        chain(local, poly, max(2.2, S * 0.09), lit, key=-1.0, bright=bright)
        for (hf, side, lf, bd, lc) in self.leaves:
            i = int(hf * (len(poly) - 1))
            x, y = poly[i]
            glass_leaf(local, x, y, side + 0.15 * b * 0.3, self.height * 0.32 * lf, self.height * 0.045 * lf,
                       bd, lc, lit, self.seed + hf, -0.5, bright=bright)
        n_wh = 12
        for k in range(n_wh):
            s = 0.42 + 0.58 * k / (n_wh - 1)
            i = int(s * (len(poly) - 1))
            cx, cy = poly[i]
            frac = 1 - k / (n_wh - 1)
            rw = S * (0.08 + 0.26 * frac)
            nd = 6 if frac > 0.3 else 4
            for j in range(nd):
                a = TAU * j / nd + k * 0.7 + 0.25 * math.sin(TAU * t + self.ph)
                ox = rw * math.cos(a)
                oz = math.sin(a)
                oy = rw * 0.35 * oz
                key = oz + k * 0.01
                if frac > 0.18:
                    R = S * (0.04 + 0.065 * frac)
                    L = R * 1.5
                    alpha = 0.25 * math.cos(a) + 0.04 * b + 0.06 * math.sin(TAU * 2 * t + j + k)
                    hx, hy = -math.sin(alpha), math.cos(alpha)
                    local.add(T_CAP, [cx, cy, cx + ox, cy + oy, 0.6, 0.6], (1, 1, 1), key - 0.001, lit=lit,
                              gloss=0.5, bright=bright)
                    px, py = cx + ox + hx * (L + R * 0.2), cy + oy + hy * (L + R * 0.2)
                    local.add(T_DROP, [px, py, alpha, R, L, R * 0.15, 8], self.tint, key, lit=lit,
                              seed=self.seed + k * 10 + j, spin=a + TAU * t * 0.5, tilt=alpha * 2, bright=bright)
                else:
                    R = S * 0.035
                    local.add(T_OCTA, [cx + ox * 0.6, cy + oy - R, R, a], self.tint, key, lit=lit,
                              seed=self.seed + k * 10 + j, tilt=TAU * t + j, bright=bright)
        pl.extend_sorted(local)


class Umbel:
    """crystal allium: a dome of chain rays each tipped with a bead or drop"""

    def __init__(self, base, height, size, tint, seed, lean=0.0):
        self.base = np.array(base, float)
        self.height = height
        self.size = size
        self.tint = tint
        self.seed = seed
        self.lean = lean
        rng = np.random.default_rng(int(seed * 733) % (2 ** 31))
        self.ph = rng.uniform(0, TAU)
        n = int(rng.integers(16, 26))
        self.rays = []
        for j in range(n):
            # direction on upper hemisphere
            u = rng.uniform(0.0, 1.0)
            th = math.acos(1 - u * 1.3) if u * 1.3 < 2 else math.pi
            ph = rng.uniform(0, TAU)
            self.rays.append((th, ph, rng.uniform(0.85, 1.1), rng.random()))
        self.leaves = [(rng.uniform(0.03, 0.25), rng.choice([-1, 1]) * rng.uniform(0.3, 0.8),
                        rng.uniform(0.5, 1.0), rng.uniform(-0.25, 0.25), LEAFG[rng.integers(4)])
                       for _ in range(rng.integers(1, 3))]

    def draw(self, pl, t, wave_fn, boil_rng, bright=1.0):
        b = breeze(self.base[0], t, self.ph)
        top = self.base + np.array([self.lean * self.height, -self.height])
        poly = stem_points(self.base, top, self.lean * self.height * 0.4)
        poly = sway_poly(poly, self.base[1], b * self.height * 0.05)
        lit = 0.25 + 0.75 * wave_fn(self.base[0], t)
        local = PL()
        S = self.size
        chain(local, poly, max(2.2, S * 0.08), lit, key=-1.0, bright=bright)
        for (hf, side, lf, bd, lc) in self.leaves:
            i = int(hf * (len(poly) - 1))
            x, y = poly[i]
            glass_leaf(local, x, y, side, self.height * 0.3 * lf, self.height * 0.05 * lf, bd, lc, lit,
                       self.seed + hf, -0.5, bright=bright)
        cx, cy = poly[-1]
        rot = 0.3 * math.sin(TAU * t + self.ph)
        for (th, ph, lm, kind) in self.rays:
            ph2 = ph + rot
            dx = math.sin(th) * math.cos(ph2)
            dz = math.sin(th) * math.sin(ph2)
            dy = -math.cos(th)
            dy2 = dy * 0.95 + dz * 0.3
            ex, ey = cx + dx * S * 0.5 * lm, cy + dy2 * S * 0.5 * lm
            local.add(T_CAP, [cx, cy, ex, ey, 0.55, 0.45], (1, 1, 1), dz - 0.01, lit=lit, gloss=0.5,
                      bright=bright)
            if kind < 0.45:
                local.add(T_BALL, [ex, ey, S * 0.05], self.tint, dz, lit=lit, seed=self.seed + ph,
                          spin=ph2 * 2, bright=bright)
            elif kind < 0.8:
                local.add(T_OCTA, [ex, ey, S * 0.045, ph2], self.tint, dz, lit=lit, seed=self.seed + ph,
                          tilt=ph2 + TAU * t, bright=bright)
            else:
                R = S * 0.04
                local.add(T_DROP, [ex, ey + R * 1.6, 0.1 * b, R, R * 1.5, R * 0.15, 8], self.tint, dz,
                          lit=lit, seed=self.seed + ph, spin=ph2, bright=bright)
        pl.extend_sorted(local)


class Grass:
    def __init__(self, x, y, size, seed, nb=None, tint=None):
        rng = np.random.default_rng(int(seed * 101) % (2 ** 31))
        self.x, self.y, self.size, self.seed = x, y, size, seed
        n = nb if nb is not None else int(rng.integers(4, 9))
        self.blades = []
        for j in range(n):
            ang = rng.normal(0, 0.32)
            L = size * rng.uniform(0.6, 1.4)
            w = size * rng.uniform(0.025, 0.05)
            bend = rng.normal(0, 0.25) + ang * 0.6
            tc = tint if tint is not None else LEAFG[rng.integers(4)]
            dx = rng.normal(0, size * 0.08)
            self.blades.append((dx, ang, L, w, bend, tc, rng.uniform(0, TAU)))

    def draw(self, pl, t, wave_fn, boil_rng, bright=0.7, opa=0.95):
        lit = 0.25 + 0.75 * wave_fn(self.x, t)
        b = breeze(self.x, t, 0)
        for (dx, ang, L, w, bend, tc, ph) in self.blades:
            a = ang + 0.06 * b + 0.02 * math.sin(TAU * 2 * t + ph)
            pl.add(T_LEAF, [self.x + dx, self.y, a, L, w, bend + 0.1 * b, 3], tc, 0, lit=lit,
                   seed=self.seed + ph, gloss=0.45, bright=bright, opa=opa)
