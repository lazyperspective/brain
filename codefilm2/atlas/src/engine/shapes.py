"""shapes.py -- give glyphs a form: fill a silhouette solidly with readable code, or set code on a surface.

The trick that kills holes: glyphs are free particles, so instead of waiting for ragged code to happen to cover a
shape, the shape is typeset.  A silhouette is cut into rows one line-height apart; each row into the spans that lie
inside; and a contiguous run of the codebase is set into those spans like text flowed into a shaped paragraph,
justified to both edges, with each run of whitespace kept as a narrow gap so the code inside a whale can still be read.
Edges are crisp because every span starts and ends exactly on the silhouette, not on the editor's grid.
"""
from dataclasses import dataclass
import numpy as np
from . import style as S


@dataclass
class Slots:
    ids: np.ndarray        # glyph ids placed, in the order they read
    pos: np.ndarray        # (n, 3) world positions
    u: np.ndarray = None   # (n, 3) baseline directions (None = billboards)
    v: np.ndarray = None   # (n, 3) down directions
    sd: np.ndarray = None  # signed distance at the slot (negative inside), for edge shading
    row: np.ndarray = None # text row index
    x: np.ndarray = None   # local 2D coordinates of the slot (plane / silhouette space)
    y: np.ndarray = None


class Allocator:
    """hands out glyph ids as contiguous runs of the codebase, never the same glyph twice"""
    def __init__(self, mat, start=0.0):
        self.mat, self.used = mat, np.zeros(mat.n, bool); self.cursor = int(start * mat.n) % mat.n

    def peek(self, count=None, start=None):
        """unused ids in reading order from `start` (fraction of the codebase) or the cursor, wrapping"""
        s = self.cursor if start is None else int(start * self.mat.n) % self.mat.n
        order = np.r_[np.arange(s, self.mat.n), np.arange(0, s)]
        free = order[~self.used[order]]
        return free if count is None else free[:count]

    def take(self, ids):
        ids = np.asarray(ids); self.used[ids] = True
        if len(ids): self.cursor = (int(ids[-1]) + 1) % self.mat.n
        return ids

    def rest(self):
        return np.nonzero(~self.used)[0]


def advances(mat, ids, gap=0.5, line_gap=1.0):
    """per-glyph advance in cells: 1, plus `gap` where the source had whitespace after it, `line_gap` at line ends"""
    ids = np.asarray(ids); nxt = np.r_[ids[1:], ids[-1]]
    same_line = (mat.file[nxt] == mat.file[ids]) & (mat.line[nxt] == mat.line[ids])
    space = same_line & (mat.col[nxt] > mat.col[ids] + 1)
    return 1.0 + np.where(same_line, np.where(space, gap, 0.0), line_gap)


def fill(mat, ids, sdf, bbox, scale=1.0, gap=0.5, line_gap=1.0, min_span=0.7, justify=True, row_offset=0.0,
         tol=0.0, aspect=1.0):
    """typeset the glyph sequence `ids` into the region sdf(x, y) < tol inside bbox (x0, y0, x1, y1), in a 2D plane.
    Returns Slots with x, y (2D) and sd, using only as many ids as fit (slots.ids is that prefix).
    scale: glyph size relative to the editor; aspect: line height multiplier (1 = editor 14 px per 11 px em)."""
    ids = np.asarray(ids); cw, lh = S.CW * scale, S.LH * scale * aspect
    x0, y0, x1, y1 = bbox; adv = advances(mat, ids, gap, line_gap)
    cum = np.cumsum(adv); start_of = cum - adv                          # cell offset of each glyph along the ribbon
    xs = np.arange(x0, x1, max(cw / 4, 0.5))
    out_x, out_y, out_row, k = [], [], [], 0
    rows = np.arange(y0 + lh * (0.5 + row_offset % 1.0), y1, lh)
    for r, y in enumerate(rows):
        inside = np.asarray(sdf(xs, np.full_like(xs, y))) < tol
        if not inside.any(): continue
        d = np.diff(np.r_[0, inside.astype(np.int8), 0]); a_, b_ = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        for ia, ib in zip(a_, b_):
            xa, xb = xs[ia], xs[ib - 1] + (xs[1] - xs[0])
            cap = (xb - xa) / cw
            if cap < min_span or k >= len(ids): continue
            base = start_of[k]
            m = int(np.searchsorted(start_of[k:] - base + 1.0, max(cap, 1.0) + 1e-9, side="right"))
            m = max(m, 1); m = min(m, len(ids) - k)
            used = start_of[k + m - 1] - base + 1.0
            st = (start_of[k:k + m] - base + 0.5)
            fac = cap / used if (justify and used > 0.75 * cap) else 1.0
            off = 0.0 if fac != 1.0 else (cap - used) / 2
            out_x.append(xa + (st * fac + off) * cw); out_y.append(np.full(m, y)); out_row.append(np.full(m, r)); k += m
    if not out_x: return Slots(ids[:0], np.zeros((0, 3)), sd=np.zeros(0), row=np.zeros(0, int), x=np.zeros(0), y=np.zeros(0))
    x = np.concatenate(out_x); y = np.concatenate(out_y)
    return Slots(ids[:k], np.stack([x, y, np.zeros_like(x)], -1), sd=np.asarray(sdf(x, y)), row=np.concatenate(out_row), x=x, y=y)


def on_plane(slots, origin, U, V):
    """map 2D slots onto a plane in 3D: world = origin + x U + y V (U, V unit vectors); glyphs lie in the plane"""
    o, U, V = np.asarray(origin, float), np.asarray(U, float), np.asarray(V, float)
    slots.pos = o + slots.x[:, None] * U + slots.y[:, None] * V
    slots.u = np.broadcast_to(U, slots.pos.shape).copy(); slots.v = np.broadcast_to(V, slots.pos.shape).copy()
    return slots


def sphere(mat, ids, center, radius, scale=1.0, gap=0.5, up=(0, -1, 0), front=(0, 0, -1), lat_range=(-1.45, 1.45), phase=0.0):
    """set the run `ids` on a sphere along lines of latitude, upright when seen from outside, reading eastward.
    Rows are one line-height apart in arc length, so glyph density is even from equator to pole."""
    ids = np.asarray(ids); cw, lh = S.CW * scale, S.LH * scale
    up, front = np.asarray(up, float), np.asarray(front, float); up /= np.linalg.norm(up)
    east = np.cross(up, front); east /= np.linalg.norm(east); front = np.cross(east, up)
    adv = advances(mat, ids, gap, 1.0); cum = np.cumsum(adv); start_of = cum - adv
    lats = np.arange(lat_range[0], lat_range[1], lh / radius)
    P, Uu, Vv, k = [], [], [], 0
    for la in lats[::-1]:                                              # north to south, like reading a page
        circ = 2 * np.pi * radius * np.cos(la); cap = circ / cw
        if cap < 1 or k >= len(ids): continue
        base = start_of[k]; m = int(np.searchsorted(start_of[k:] - base + 1.0, cap + 1e-9, side="right")); m = max(1, min(m, len(ids) - k))
        used = start_of[k + m - 1] - base + adv[k + m - 1]
        th = phase + (start_of[k:k + m] - base + 0.5) / max(used, 1e-9) * 2 * np.pi
        c, s = np.cos(th)[:, None], np.sin(th)[:, None]                 # theta = 0 faces away; pi faces `front`
        radial = np.cos(la) * (-front[None] * c - east[None] * s) + np.sin(la) * up[None]
        e = front[None] * s - east[None] * c                           # d radial / d theta: eastward on the front
        e = e / np.linalg.norm(e, axis=1, keepdims=True)
        dn = np.cross(e, radial)                                       # u x v = -radial: upright from outside
        dn = dn / np.linalg.norm(dn, axis=1, keepdims=True)
        P.append(np.asarray(center, float) + radius * radial); Uu.append(e); Vv.append(dn); k += m
    return Slots(ids[:k], np.concatenate(P), np.concatenate(Uu), np.concatenate(Vv))


def ring(mat, ids, center, axis, radius, scale=1.0, gap=0.5, inward=True, phase=0.0, start_angle=None):
    """one ring of text around `axis`; letters stand on the ring with their feet toward the centre (inward=True),
    which is how the text reads from inside a tunnel.  Uses as many ids as fit the circumference once."""
    ids = np.asarray(ids); cw = S.CW * scale; ax = np.asarray(axis, float); ax /= np.linalg.norm(ax)
    ref = np.array([0.0, 1.0, 0.0]) if abs(ax[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(ax, ref); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
    adv = advances(mat, ids, gap, 1.0); cum = np.cumsum(adv); start_of = cum - adv
    cap = 2 * np.pi * radius / cw; m = int(np.searchsorted(start_of + 1.0, cap + 1e-9, side="right")); m = max(1, min(m, len(ids)))
    used = start_of[m - 1] + adv[m - 1]
    th = phase + (start_of[:m] + 0.5) / used * 2 * np.pi
    radial = np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2
    tang = -np.sin(th)[:, None] * e1 + np.cos(th)[:, None] * e2
    v = radial if not inward else -radial
    u = tang if inward else -tang
    return Slots(ids[:m], np.asarray(center, float) + radius * radial, u, v)
