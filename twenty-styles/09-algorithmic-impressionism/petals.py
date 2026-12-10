"""Petal stream (looping trajectories through the gale) and the petal deer."""
import numpy as np
from numba import njit
import paint as P
import scene as S
from scene import ramp

NFR = 150
DEER_PAL = [(0.0, (0.46, 0.24, 0.38)), (0.3, (0.74, 0.42, 0.54)), (0.55, (0.95, 0.66, 0.71)),
            (0.8, (1.0, 0.84, 0.82)), (1.0, (1.0, 0.95, 0.88))]
PETAL_PAL = [(0.0, (0.62, 0.38, 0.50)), (0.4, (0.90, 0.62, 0.70)), (0.75, (1.0, 0.84, 0.84)),
             (1.0, (1.0, 0.96, 0.90))]


@njit(cache=True)
def integrate(vx, vy, sc, x0, y0, flutter, lift, out):
    M = x0.shape[0]
    for k in range(M):
        x = x0[k]; y = y0[k]
        f = flutter[k]
        for i in range(NFR):
            out[k, i, 0] = x; out[k, i, 1] = y
            gx = x / sc; gy = y / sc
            ux = P.bil(vx, gx, gy); uy = P.bil(vy, gx, gy)
            ramp_in = min(1.0, (i + 3) / 25.0)       # tearing loose: accelerate away from the crown
            x += ramp_in * (ux + 1.3 * np.sin(i * 0.21 + f * 6.28) * f)
            y += ramp_in * (uy + 1.3 * np.cos(i * 0.17 + f * 9.1) * f + lift[k])


def smoother(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (x * 6 - 15) + 10)


# ---------------------------------------------------------------- deer
# joints in deer-local units (x forward, y up), two key poses
SPINE = {
    'rump': (-80, 14), 'back': (-8, 10), 'chest': (60, 2), 'neck0': (56, 20), 'head0': (114, 74),
    'nose': (162, 54), 'ear0': (106, 86), 'ear1': (84, 104), 'ear2': (114, 88), 'ear3': (106, 112),
    'tail0': (-108, 24), 'tail1': (-122, 40), 'belly': (-6, -6),
    'aL0': (110, 90), 'aL1': (98, 126), 'aL2': (82, 160), 'aL3': (58, 186), 'aLt1': (124, 148),
    'aLt2': (106, 184), 'aLt3': (46, 168),
    'aR0': (120, 90), 'aR1': (126, 128), 'aR2': (122, 164), 'aR3': (106, 200), 'aRt1': (150, 140),
    'aRt2': (148, 180), 'aRt3': (88, 198),
}
LEGS_EXT = {  # airborne: forelegs tucked, hind legs streaming back
    'F': [(58, -12), (86, -48), (112, -66), (96, -100)],
    'Hd': [(-78, 2), (-104, -36), (-150, -54), (-205, -70)],
}
LEGS_GATH = {  # reaching / gathering
    'F': [(58, -12), (78, -58), (96, -100), (110, -142)],
    'Hd': [(-78, 2), (-56, -44), (-88, -82), (-52, -128)],
}
BONES = [  # (a, b, ra, rb, density mult)
    ('rump', 'back', 38, 32, 1.0), ('back', 'chest', 32, 42, 1.0), ('belly', 'chest', 26, 34, 0.6),
    ('neck0', 'head0', 30, 15, 1.0), ('head0', 'nose', 15, 7, 1.3),
    ('ear0', 'ear1', 7, 2, 1.4), ('ear2', 'ear3', 7, 2, 1.4), ('tail0', 'tail1', 8, 4, 1.2),
    ('aL0', 'aL1', 4.5, 3.8, 1.6), ('aL1', 'aL2', 3.8, 3.2, 1.6), ('aL2', 'aL3', 3.2, 2.2, 1.6),
    ('aL1', 'aLt1', 3, 1.8, 1.6), ('aL2', 'aLt2', 3, 1.8, 1.6), ('aL2', 'aLt3', 2.6, 1.6, 1.6),
    ('aR0', 'aR1', 4.5, 3.8, 1.6), ('aR1', 'aR2', 3.8, 3.2, 1.6), ('aR2', 'aR3', 3.2, 2.2, 1.6),
    ('aR1', 'aRt1', 3, 1.8, 1.6), ('aR2', 'aRt2', 3, 1.8, 1.6), ('aR2', 'aRt3', 2.6, 1.6, 1.6),
]
LEG_R = [(13, 9), (9, 6), (6, 4.5)]


class Deer:
    """Point set on a posable deer: each point = (bone, u along, v across)."""

    def __init__(self, rng, density=0.075):
        bones = []
        for (a, b, ra, rb, dm) in BONES:
            bones.append(('S', a, b, ra, rb, dm, 0))
        for leg, ph, far in (('F', 0.0, 0), ('F', 0.07, 1), ('Hd', 0.0, 0), ('Hd', 0.07, 1)):
            for j in range(3):
                bones.append(('L', leg, j, LEG_R[j][0], LEG_R[j][1], 1.2, far * 1 + 0))
        self.bones = bones
        bi, uu, vv = [], [], []
        for i, bo in enumerate(bones):
            if bo[0] == 'S':
                pa, pb = np.array(SPINE[bo[1]]), np.array(SPINE[bo[2]])
            else:
                pa, pb = np.array(LEGS_EXT[bo[1]][bo[2]]), np.array(LEGS_EXT[bo[1]][bo[2] + 1])
            L = np.linalg.norm(pb - pa)
            area = L * (bo[3] + bo[4]) + np.pi * bo[3] ** 2 * 0.5
            n = int(area * density * bo[5]) + 4
            bi.append(np.full(n, i))
            uu.append(rng.uniform(-0.12, 1.05, n))
            vv.append(np.clip(rng.uniform(-1, 1, n) * 1.0, -1, 1))
        self.bi = np.concatenate(bi)
        self.u = np.concatenate(uu)
        self.v = np.concatenate(vv)
        self.n = self.bi.size
        self.far = np.array([bones[b][6] if bones[b][0] == 'L' else 0 for b in self.bi])
        # leg index for far legs: mark via bone list order
        self.isfar = np.zeros(self.n, bool)
        for i, bo in enumerate(bones):
            if bo[0] == 'L' and bo[6] == 1:
                self.isfar[self.bi == i] = True

    def pose(self, phase, scale, cx, cy, pitch):
        """Return points (n,2) in image coords, bone direction (n,2), shading normal side (n,2)."""
        c = 0.5 - 0.5 * np.cos(2 * np.pi * phase)   # 0 gathered at contact, 1 extended mid-air
        A = np.zeros((len(self.bones), 2)); B = np.zeros((len(self.bones), 2))
        RA = np.zeros(len(self.bones)); RB = np.zeros(len(self.bones))
        for i, bo in enumerate(self.bones):
            if bo[0] == 'S':
                A[i] = SPINE[bo[1]]; B[i] = SPINE[bo[2]]
            else:
                leg, j = bo[1], bo[2]
                cc = np.clip(c + (0.15 if bo[6] else 0.0) * np.sin(2 * np.pi * phase), 0, 1)
                e, g = np.array(LEGS_EXT[leg]), np.array(LEGS_GATH[leg])
                pts = g * (1 - cc) + e * cc
                off = np.array([10.0, 3.0]) if bo[6] else np.zeros(2)
                A[i] = pts[j] + off; B[i] = pts[j + 1] + off
            RA[i] = bo[3]; RB[i] = bo[4]
        a = A[self.bi]; b = B[self.bi]
        d = b - a
        ln = np.linalg.norm(d, axis=1, keepdims=True) + 1e-9
        dn = d / ln
        perp = np.stack([-dn[:, 1], dn[:, 0]], 1)
        r = RA[self.bi] * (1 - np.clip(self.u, 0, 1)) + RB[self.bi] * np.clip(self.u, 0, 1)
        p = a + d * self.u[:, None] + perp * (self.v * r)[:, None]
        # local -> image: flip y, rotate by pitch, scale, translate
        cp, sp = np.cos(pitch), np.sin(pitch)
        def tf(q, trans=True):
            x, y = q[:, 0], -q[:, 1]
            xr = x * cp - y * sp
            yr = x * sp + y * cp
            if trans:
                return np.stack([cx + xr * scale, cy + yr * scale], 1)
            return np.stack([xr, yr], 1)
        return tf(p), tf(dn, False), tf(perp, False)


class PetalSystem:
    def __init__(self, sc, trees, rng, n_free=17000, n_deer=5200):
        self.rng = rng
        # velocity of the gale from the stream function (px / frame)
        gy, gx = np.gradient(sc.psi)
        k = 8.0 / S.SC
        self.vx = (gy * k).astype(np.float32)
        self.vy = (-gx * k).astype(np.float32)
        # emitters: a few blossom clusters, so the petals leave in distinct ribbons
        em = []
        big = trees[-1].puffs
        sc_ = (big.cx - big.cx.min()) * 0.6 + (big.cy.max() - big.cy)
        cand = np.argsort(-sc_)
        chosen = []
        for i in cand:
            if all(np.hypot(big.cx[i] - big.cx[j], big.cy[i] - big.cy[j]) > 110 for j in chosen):
                chosen.append(i)
            if len(chosen) == 4:
                break
        for i, w in zip(chosen, (1.0, 0.8, 0.7, 0.5)):
            em.append((big.cx[i], big.cy[i], 30.0, w))
        for tr in trees[:-1]:
            pf = tr.puffs
            i = np.argmin(pf.cy - 0.3 * pf.cx)
            em.append((pf.cx[i], pf.cy[i], 18.0, 0.15 * tr.height / 150))
        em = np.array(em)
        w = em[:, 3] / em[:, 3].sum()
        idx = rng.choice(len(em), n_free, p=w)
        ang = rng.uniform(0, 2 * np.pi, n_free)
        rr = em[idx, 2] * np.sqrt(rng.random(n_free))
        x0 = em[idx, 0] + rr * np.cos(ang)
        y0 = em[idx, 1] + rr * np.sin(ang)
        self.traj = np.zeros((n_free, NFR, 2), np.float32)
        flut = rng.uniform(0.2, 1.0, n_free)
        integrate(self.vx, self.vy, float(S.SC), x0, y0, flut, -np.where(idx < 4, rng.uniform(1.2, 3.0, n_free), rng.uniform(0.3, 1.2, n_free)), self.traj)
        self.phase = rng.random(n_free)
        self.size = rng.uniform(0.7, 1.3, n_free)
        self.tumble = rng.integers(4, 12, n_free)
        self.tph = rng.random(n_free)
        self.seed = rng.integers(0, 2**30, n_free)
        self.n = n_free
        # ---------------- deer ----------------
        self.deer = Deer(rng)
        nd = self.deer.n
        # choose deer petals among the stream: those visible in the sky near gather and scatter
        tg = 0.2; ts = 0.78
        pg = self.free_pos(tg)
        ps = self.free_pos(ts)
        dg = self.deer_center(tg)
        ds = self.deer_center(ts)
        score = (np.linalg.norm(pg - dg, axis=1) + np.linalg.norm(ps - ds, axis=1)) / 1100
        ok = (pg[:, 0] > -50) & (pg[:, 0] < 1130) & (pg[:, 1] < 1250) & (pg[:, 1] > -50)
        score = score + (~ok) * 2 + rng.random(self.n) * 0.6
        order = np.argsort(score)
        self.dsel = order[:nd]
        rest = np.ones(self.n, bool); rest[self.dsel] = False
        self.fsel = np.nonzero(rest)[0]
        # assign deer points to selected petals: match by x order to reduce crossings
        pts0, _, _ = self.deer_points(0.45)
        a = np.argsort(pts0[:, 0] + 0.3 * pts0[:, 1])
        b = np.argsort(pg[self.dsel, 0] + 0.3 * pg[self.dsel, 1])
        self.dmap = np.empty(nd, np.int64)
        self.dmap[b] = a     # selected petal b -> deer point a
        dp = pts0[self.dmap]
        q = (dp[:, 0] - dp[:, 0].min()) / (np.ptp(dp[:, 0]) + 1)
        self.g0 = 0.07 + 0.16 * (1 - q) * 0.5 + 0.16 * rng.random(nd) * 0.5 + 0.08 * (1 - q)
        self.s0 = 0.64 + 0.16 * (1 - q) + 0.06 * rng.random(nd)
        self.bulge = rng.normal(0, 70, (nd, 2))
        self.jit = rng.random(nd)
        self.dlen = rng.uniform(12, 22, nd)
        self.dwid = rng.uniform(3.4, 5.2, nd)
        # trail petals shed while running
        nt = 1600
        self.tb = rng.uniform(0.30, 0.74, nt)
        self.tlife = rng.uniform(0.08, 0.2, nt)
        self.tpt = rng.integers(0, nd, nt)
        self.tvel = np.stack([rng.uniform(-7, -2, nt), rng.uniform(-1, 3, nt)], 1)
        self.tseed = rng.integers(0, 2**30, nt)

    # ------------------------------------------------------------------
    def free_pos(self, t, sel=None):
        ph = (t + self.phase) % 1.0
        f = ph * (NFR - 1)
        i0 = np.floor(f).astype(np.int64)
        fr = (f - i0)[:, None]
        rows = np.arange(self.n)
        p = self.traj[rows, i0] * (1 - fr) + self.traj[rows, np.minimum(i0 + 1, NFR - 1)] * fr
        return p if sel is None else p[sel]

    def free_vel(self, t):
        return (self.free_pos(t + 0.5 / NFR) - self.free_pos(t - 0.5 / NFR))

    def deer_center(self, t):
        u = (t - 0.06) / 0.86
        x = 120 + 820 * u
        y = 590 - 170 * u - 70 * np.abs(np.cos(np.pi * 2 * u))
        return np.array([x, y])

    def deer_points(self, t):
        u = (t - 0.06) / 0.86
        c = self.deer_center(t)
        c2 = self.deer_center(t + 0.004)
        pitch = np.clip(np.arctan2(c2[1] - c[1], c2[0] - c[0]) * 0.3, -0.16, 0.12)
        phase = (2 * u + 0.5) % 1.0
        pts, dn, perp = self.deer.pose(phase, 1.8, c[0], c[1], pitch)
        return pts, dn, perp

    def amount(self, t):
        a = smoother((t - self.g0) / 0.12) - smoother((t - self.s0) / 0.13)
        return np.clip(a, 0, 1)

    # ------------------------------------------------------------------
    def strokes(self, t, light):
        """All petal strokes at time t: (pts, npts, wid, c1, c2, opac, seeds)."""
        L = np.array([light[0], light[1], 0.7], np.float64); L /= np.linalg.norm(L)
        pos = self.free_pos(t)
        vel = self.free_vel(t)
        # free petals: tumbling flecks streaked along their motion
        age = (t + self.phase) % 1.0
        env = np.clip(age * 8, 0, 1) * np.clip((1 - age) * 8, 0, 1)
        sp = np.linalg.norm(vel, axis=1, keepdims=True) + 1e-6
        dirv = vel / sp
        tum = 0.5 + 0.5 * np.sin(2 * np.pi * (self.tumble * t + self.tph))
        ln = (5 + 0.9 * sp[:, 0]) * self.size
        wd = (2.4 + 1.4 * tum) * self.size * env
        lit = 0.25 + 0.75 * tum
        # deer
        dpts, ddn, dperp = self.deer_points(t)
        s = self.amount(t)
        di = self.dsel
        dp = dpts[self.dmap]
        flut = np.stack([np.sin(2 * np.pi * (3 * t + self.jit)), np.cos(2 * np.pi * (4 * t + self.jit))], 1) * 1.6
        bul = self.bulge * (np.sin(np.pi * s) ** 1.5)[:, None]
        P_ = pos.copy()
        P_[di] = pos[di] * (1 - s[:, None]) + (dp + flut) * s[:, None] + bul
        D_ = dirv.copy()
        dd = ddn[self.dmap]
        mix = dirv[di] * (1 - s[:, None]) + dd * s[:, None]
        D_[di] = mix / (np.linalg.norm(mix, axis=1, keepdims=True) + 1e-6)
        ln_ = ln.copy(); ln_[di] = ln[di] * (1 - s) + self.dlen * s
        wd_ = wd.copy(); wd_[di] = wd[di] * (1 - s) + self.dwid * s
        # deer shading: across-bone normal, far legs darker
        v = self.deer.v[self.dmap]
        nper = dperp[self.dmap]
        nz = np.sqrt(np.clip(1 - v * v, 0, 1))
        lam = (nper[:, 0] * v) * L[0] + (nper[:, 1] * v) * L[1] + nz * L[2]
        dl = np.clip(0.45 + 0.55 * lam, 0, 1) - 0.28 * self.deer.isfar[self.dmap]
        lit_ = lit.copy(); lit_[di] = lit[di] * (1 - s) + dl * s
        env_ = env.copy(); env_[di] = np.maximum(env[di], s)
        # order: free petals first, then deer petals sorted near->far legs first? far first
        order = np.concatenate([self.fsel, di[np.argsort(~self.deer.isfar[self.dmap], kind="stable")]])
        P_, D_, ln_, wd_, lit_, env_ = P_[order], D_[order], ln_[order], wd_[order], lit_[order], env_[order]
        isd = np.zeros(self.n, bool); isd[di] = True; isd = isd[order]
        sd = np.zeros(self.n); sd[di] = s; sd = sd[order]
        # trail petals
        tt = (t - self.tb) / self.tlife
        alive = (tt > 0) & (tt < 1)
        tp = np.zeros((0, 2))
        if alive.any():
            src_t = self.tb[alive]
            # vectorised: evaluate deer at birth times in a few buckets
            buckets = np.round(src_t * 300) / 300
            tpos = np.zeros((alive.sum(), 2))
            for bt in np.unique(buckets):
                m = buckets == bt
                pp, _, _ = self.deer_points(bt)
                tpos[m] = pp[self.tpt[alive][m]]
            dt = (t - src_t) * NFR
            tpos = tpos + self.tvel[alive] * dt[:, None] + np.stack([np.zeros_like(dt), 0.02 * dt ** 2], 1)
            tenv = np.sin(np.pi * tt[alive])
            tdir = self.tvel[alive] / np.linalg.norm(self.tvel[alive], axis=1, keepdims=True)
            P_ = np.concatenate([tpos, P_]); D_ = np.concatenate([tdir, D_])
            ln_ = np.concatenate([np.full(len(tpos), 9.0), ln_]); wd_ = np.concatenate([3.2 * tenv, wd_])
            lit_ = np.concatenate([np.full(len(tpos), 0.8), lit_]); env_ = np.concatenate([tenv, env_])
            isd = np.concatenate([np.zeros(len(tpos), bool), isd]); sd = np.concatenate([np.zeros(len(tpos)), sd])
            seeds = np.concatenate([self.tseed[alive], self.seed[order]])
        else:
            seeds = self.seed[order]
        # cull off-screen
        vis = (P_[:, 0] > -30) & (P_[:, 0] < S.W + 30) & (P_[:, 1] > -30) & (P_[:, 1] < S.H + 30) & (wd_ > 0.4)
        P_, D_, ln_, wd_, lit_, env_, isd, sd, seeds = (a[vis] for a in (P_, D_, ln_, wd_, lit_, env_, isd, sd, seeds))
        m = len(P_)
        perp = np.stack([-D_[:, 1], D_[:, 0]], 1)
        bend = (np.sin(seeds * 0.001) * 0.18)[:, None] * ln_[:, None]
        k = np.array([-0.5, -0.25, 0.0, 0.25, 0.5])
        pts = P_[:, None, :] + D_[:, None, :] * (ln_[:, None] * k[None, :])[..., None] \
            + perp[:, None, :] * (bend * (1 - 4 * k[None, :] ** 2))[..., None]
        col = ramp(lit_, PETAL_PAL)
        dcol = ramp(np.clip(lit_, 0, 1), DEER_PAL)
        col = col * (1 - sd[:, None]) + dcol * sd[:, None]
        return (pts.astype(np.float32), np.full(m, 5, np.int64), wd_, col, col * 0.92,
                np.clip(env_ * 3, 0, 1) * 0.97, seeds, P_, sd)
