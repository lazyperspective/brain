"""Corridor centre-line polylines through the theta maze."""
import numpy as np
import maze as MZ


def ring_center_r(i):
    return MZ.ring_r(i) + 0.5 * MZ.W


def node_theta(n):
    i, j = MZ.NODE_RING[n], MZ.NODE_SEC[n]
    return (j + 0.5) / MZ.NS[i - 1] * 2 * np.pi


def _arc(r, a0, a1, y, step):
    d = (a1 - a0 + np.pi) % (2 * np.pi) - np.pi
    n = max(2, int(abs(d) * r / step) + 1)
    a = a0 + d * np.linspace(0, 1, n)
    return np.stack([r * np.cos(a), np.full(n, y), r * np.sin(a)], 1)


def _line(p0, p1, step):
    n = max(2, int(np.linalg.norm(p1 - p0) / step) + 1)
    return p0[None] + (p1 - p0)[None] * np.linspace(0, 1, n)[:, None]


def edge_pts(a, b, y=0.0, step=0.05, arena_pt=None):
    """polyline from the centre of cell a to the centre of cell b (adjacent)"""
    if a == 0 or b == 0:
        n = b if a == 0 else a
        r = ring_center_r(1); th = node_theta(n)
        pc = np.array([r * np.cos(th), y, r * np.sin(th)])
        pa = np.array([0.0, y, 0.0]) if arena_pt is None else np.array([arena_pt[0], y, arena_pt[2]])
        door = np.array([MZ.R0 * np.cos(th), y, MZ.R0 * np.sin(th)])
        pts = np.vstack([_line(pc, door, step), _line(door, pa, step)[1:]])
        return pts if a != 0 else pts[::-1]
    ia, ib = MZ.NODE_RING[a], MZ.NODE_RING[b]
    ta, tb = node_theta(a), node_theta(b)
    if ia == ib:
        return _arc(ring_center_r(ia), ta, tb, y, step)
    if ia > ib:   # a outer -> radial in at ta, then arc on inner ring
        r0, r1 = ring_center_r(ia), ring_center_r(ib)
        p0 = np.array([r0 * np.cos(ta), y, r0 * np.sin(ta)])
        p1 = np.array([r1 * np.cos(ta), y, r1 * np.sin(ta)])
        return np.vstack([_line(p0, p1, step), _arc(r1, ta, tb, y, step)[1:]])
    else:
        return edge_pts(b, a, y, step)[::-1]


def path_pts(nodes, y=0.0, step=0.05, arena_pt=None):
    segs = []
    for k in range(len(nodes) - 1):
        e = edge_pts(nodes[k], nodes[k + 1], y, step, arena_pt)
        segs.append(e if k == 0 else e[1:])
    return np.vstack(segs)


def cumlen(pts):
    d = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    return np.concatenate([[0], np.cumsum(d)])


def gate_point(gate_sector, y=0.0, out=0.6):
    th = (gate_sector + 0.5) / MZ.NS[-1] * 2 * np.pi
    r = MZ.ring_r(MZ.N + 1) + out
    return np.array([r * np.cos(th), y, r * np.sin(th)])
