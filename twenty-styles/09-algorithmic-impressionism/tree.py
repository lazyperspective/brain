"""Wind-bent cherry trees: limbs as bundles of bark strands, crowns as blossom puffs."""
import numpy as np
from puffs import Puffs

BLOSSOM = [(0.0, (0.26, 0.16, 0.25)), (0.22, (0.48, 0.27, 0.38)), (0.45, (0.78, 0.46, 0.56)),
           (0.65, (0.95, 0.69, 0.71)), (0.82, (1.0, 0.86, 0.82)), (1.0, (1.0, 0.95, 0.88))]
BARK = [(0.0, (0.06, 0.05, 0.07)), (0.35, (0.14, 0.10, 0.11)), (0.6, (0.30, 0.22, 0.20)),
        (0.8, (0.50, 0.42, 0.36)), (1.0, (0.74, 0.66, 0.54))]


def rng_j(li, o):
    return 0.12 * np.sin(li * 12.9898 + o * 78.233) * 1.0


class Tree:
    def __init__(self, root, height, rng, depth=5, spread=1.0, lean=0.25, puff_r=(0.05, 0.08),
                 limbs0=4, sway=1.0, light=(0.6, -0.8), dim=0.0, front=0.4):
        self.root = np.array(root, np.float64)
        self.height = height
        self.sway = sway
        self.limbs = []   # (pts (K,2), radius (K,), depth)
        self.nodes = []   # (point, depth)
        self.rng = rng
        self.lean = lean
        self.maxd = depth
        s = height / 300.0
        self.s = s
        trunk_len = height * 0.30
        r0 = 0.046 * height
        end = self._grow(self.root + np.array([0, 0.02 * height]), -np.pi / 2 + 0.06, trunk_len, r0, 0, split=False)
        angs = np.linspace(-1.0, 0.95, limbs0) * spread + rng.normal(0, 0.1, limbs0)
        for a in angs:
            self._grow(end, -np.pi / 2 + a + lean * 0.35, height * rng.uniform(0.26, 0.34), r0 * 0.6, 1)
        # blossom clusters on the outer nodes
        cx, cy, r = [], [], []
        for (p, d) in self.nodes:
            if d < 2:
                continue
            k = 1 if d < depth else 2
            for _ in range(k):
                q = p + rng.normal(0, 0.03 * height, 2)
                cx.append(q[0] + lean * 0.04 * height); cy.append(q[1] - 0.015 * height)
                r.append(rng.uniform(*puff_r) * height * (1.15 if d < depth else 1.0))
        cx, cy, r = map(np.array, (cx, cy, r))
        z = rng.random(cx.size)
        order = np.argsort(z)
        cx, cy, r, z = cx[order], cy[order], r[order], z[order]
        top, bot = (cy - r).min(), cy.max()
        vert = np.clip((cy - top) / (bot - top + 1), 0, 1)
        amb = 0.10 - 0.42 * vert + 0.22 * (z - 0.5) - dim
        ccx = cx.mean()
        amb += 0.16 * np.clip((cx - ccx) / (np.ptp(cx) / 2 + 1), -1, 1) * np.sign(light[0])
        self.nback = int((z < 1 - front).sum())
        self.puffs = Puffs(cx, cy, r, np.full(cx.size, 0.9), BLOSSOM, light, rng,
                           density=1.4, wrange=(2.4, 3.8), spin=0.6, ambient=amb, thick=1.2)
        self.puff_z = z
        self._limb_strands(rng, light)

    def _grow(self, p, ang, L, r, d, split=True):
        rng = self.rng
        K = max(3, int(L / (4 * self.s + 1)))
        pts = [p.copy()]
        rad = [r]
        a = ang
        for i in range(K):
            a += rng.normal(0, 0.09) + 0.012 * self.lean * np.cos(a) * min(d, 2)  # gnarl + wind
            q = pts[-1] + (L / K) * np.array([np.cos(a), np.sin(a)])
            pts.append(q)
            rad.append(r * (1 - 0.3 * (i + 1) / K))
        pts = np.array(pts)
        self.limbs.append((pts, np.array(rad), d))
        end = pts[-1]
        if not split:
            return end
        self.nodes.append((end, d))
        if d >= self.maxd:
            return end
        nch = 2 if rng.random() < 0.7 else 3
        for j in range(nch):
            off = (j - (nch - 1) / 2) * rng.uniform(0.5, 0.8) + rng.normal(0, 0.12)
            self._grow(end, a + off, L * rng.uniform(0.66, 0.8), rad[-1] * 0.8, d + 1)
        return end

    def _limb_strands(self, rng, light):
        """Precompute strand descriptions (limb index, offset fraction, start/end fraction)."""
        st = []
        Ld = np.array(light, np.float64)
        Ld /= np.linalg.norm(Ld)
        for li, (pts, rad, d) in enumerate(self.limbs):
            ns = max(1, int(round(2 * rad[0] / 2.4)))
            st.append((li, 0.0, 0.0, 1.0, 1))     # dark core
            for j in range(int(ns * 2.2) + 1):
                o = rng.uniform(-0.85, 0.85)
                a0 = rng.uniform(0, 0.15)
                a1 = rng.uniform(0.8, 1.0)
                st.append((li, o, a0, a1, 0))
        self.strands = st
        self.sseed = rng.integers(0, 2**30, len(st))
        self.stap = np.array([0.25 if c else 0.6 for (_, _, _, _, c) in st])
        self.svj = rng.normal(1, 0.1, len(st))

    # ------------------------------------------------------------------
    def disp(self, x, y, t):
        """Wind sway displacement for rest points."""
        h = np.clip((self.root[1] - y) / self.height, 0, 1.6)
        w = 2 * np.pi
        A = self.sway * self.s * (7 + 5 * np.sin(w * 2 * t - self.root[0] / 260.0)
                                  + 2.0 * np.sin(w * 5 * t + x / 90.0))
        dx = A * h ** 1.7
        dy = 0.25 * A * h ** 2 * np.sin(w * 2 * t - self.root[0] / 260.0 - 0.8) - 0.1 * np.abs(dx) * h
        return dx, dy

    def limb_strokes(self, t, light):
        Ld = np.array(light, np.float64)
        Ld /= np.linalg.norm(Ld)
        out = []
        cols = []
        wids = []
        NP = 24
        cache = []
        for (pts, rad, d) in self.limbs:
            dx, dy = self.disp(pts[:, 0], pts[:, 1], t)
            q = pts + np.stack([dx, dy], -1)
            tg = np.gradient(q, axis=0)
            tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
            nrm = np.stack([-tg[:, 1], tg[:, 0]], -1)
            cache.append((q, nrm, rad))
        for (li, o, a0, a1, core) in self.strands:
            q, nrm, rad = cache[li]
            K = len(q)
            s = np.linspace(a0, a1, NP) * (K - 1)
            i0 = np.clip(np.floor(s).astype(int), 0, K - 2)
            f = (s - i0)[:, None]
            P_ = q[i0] * (1 - f) + q[i0 + 1] * f
            N_ = nrm[i0] * (1 - f) + nrm[i0 + 1] * f
            R_ = rad[i0] * (1 - f[:, 0]) + rad[i0 + 1] * f[:, 0]
            out.append(P_ + N_ * (o * R_)[:, None])
            if core:
                cols.append(0.12)
                wids.append(max(1.5, R_[0] * 1.85))
                continue
            lam = (N_[NP // 2] @ Ld) * o
            cols.append(np.clip(0.40 + 0.75 * lam + rng_j(li, o), 0, 1))
            wids.append(max(1.4, min(3.4, R_[NP // 2] * 1.0)))
        return np.array(out, np.float32), np.array(cols), np.array(wids)
