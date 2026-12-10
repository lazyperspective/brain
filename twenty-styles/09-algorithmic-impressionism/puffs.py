"""Billow puffs (cumulus, blossom crowns) painted as concentric spiral strands."""
import numpy as np
from scene import ramp

NPT = 24


class Puffs:
    def __init__(self, cx, cy, r, squash, palette, light, rng, density=1.0, wrange=(3.0, 5.0),
                 spin=0.5, ambient=0.0, thick=1.3):
        """cx,cy,r arrays in draw order (back to front). palette: ramp stops over lighting in [0,1].
        light: 2D direction (x,y down) toward the light."""
        self.cx, self.cy, self.r, self.sq = (np.asarray(a, np.float64) for a in (cx, cy, r, squash))
        self.palette = palette
        self.L = np.array([light[0], light[1], 0.75])
        self.L /= np.linalg.norm(self.L)
        self.ambient = np.asarray(ambient, np.float64) * np.ones(len(self.cx))
        pid, rho, th0, span, wid, vj, sp, dn = [], [], [], [], [], [], [], []
        for i, rr in enumerate(self.r):
            area = np.pi * rr * rr
            n = int(density * area / 130.0) + 6
            pid.append(np.full(n, i))
            u = rng.random(n)
            # bundled fiddlehead: parallel arcs hugging the rim, curling inward together
            rho.append(rr * (0.12 + 0.88 * u ** 0.6) * rng.uniform(0.97, 1.02, n))
            thc = rng.uniform(0, 2 * np.pi)
            th0.append(thc + rng.normal(0, 0.45, n) - 0.6 * (1 - u))
            span.append(rng.uniform(1.6, 3.4, n) * (0.55 + 0.45 * u))
            dn.append(np.full(n, rng.choice([-1.0, 1.0])))
            wid.append(rng.uniform(*wrange, n) * (0.6 + 0.4 * np.clip(rr / 60, 0.5, 1.5)))
            vj.append(rng.normal(1.0, 0.07, n) * np.where(rng.random(n) < 0.2, 1.15, 1.0)
                      * np.where(rng.random(n) < 0.15, 0.82, 1.0))
            sp.append(rng.uniform(0.25, 0.7, n) * spin)
        self.pid = np.concatenate(pid)
        self.rho = np.concatenate(rho)
        self.th0 = np.concatenate(th0)
        self.span = np.concatenate(span)
        self.wid = np.concatenate(wid)
        self.vj = np.concatenate(vj)
        self.speed = np.concatenate(sp)
        m = self.pid.size
        self.phase = rng.random(m)
        self.seed = rng.integers(0, 2**30, m)
        self.thick = rng.uniform(0.8, 1.2, m) * thick
        self.dirn = np.concatenate(dn)
        # sort by puff then by radius descending (outer rings first, inner curls on top)
        order = np.lexsort((-self.rho, self.pid))
        for k in ('pid', 'rho', 'th0', 'span', 'wid', 'vj', 'speed', 'phase', 'seed', 'thick', 'dirn'):
            setattr(self, k, getattr(self, k)[order])

    def strokes(self, t, dx=None, dy=None, flow=True):
        """dx,dy: per-puff displacement at time t."""
        p = self.pid
        cx = self.cx[p] + (0 if dx is None else dx[p])
        cy = self.cy[p] + (0 if dy is None else dy[p])
        r = self.r[p]
        sq = self.sq[p]
        if flow:
            age = (t + self.phase) % 1.0
            env = np.sin(np.pi * age) ** 0.5
        else:
            age = np.zeros_like(self.phase)
            env = np.ones_like(self.phase)
        s = np.linspace(0, 1, NPT)[None, :]
        th = self.th0[:, None] + self.dirn[:, None] * (self.speed[:, None] * age[:, None] + self.span[:, None] * s)
        rho = self.rho[:, None] * (1 - 0.13 * self.span[:, None] * s ** 1.6)
        x = cx[:, None] + rho * np.cos(th)
        y = cy[:, None] + rho * np.sin(th) * sq[:, None]
        pts = np.stack([x, y], -1).astype(np.float32)
        # lighting at stroke midpoint on the puff sphere
        thm = th[:, NPT // 2]
        rm = rho[:, NPT // 2] / r
        nx = rm * np.cos(thm)
        ny = rm * np.sin(thm)
        nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
        lam = nx * self.L[0] + ny * self.L[1] + nz * self.L[2]
        lit = np.clip(0.5 + 0.5 * lam + self.ambient[p], 0, 1.2)
        c = ramp(lit, self.palette) * self.vj[:, None]
        c2 = c * 0.93
        npts = np.full(p.size, NPT, np.int64)
        return pts, npts, self.wid * (0.4 + 0.6 * env), c, c2, env
