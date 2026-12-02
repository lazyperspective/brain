"""world.py -- the tools every chapter of the world shares: set code on a sphere, lay a line of code along a path,
take a chapter's glyphs out of the galaxy, and hand the renderer their places in the galaxy's frame.

A chapter works in its own frame (cosmos.py): a sun 420 px across, a planet 600 px across.  `put` converts local
positions, glyph sizes and surface directions to the galaxy frame in one step, and blends them with wherever the glyphs
were (the galaxy, the cloud) so that nothing ever pops: a chapter's glyphs arrive by flying.
"""
import functools
import numpy as np
from .engine import style as S, fields as F, material
from . import cosmos as CO

TAU = 2 * np.pi
ADV, LH = S.ADVANCE * S.FS, 1.25 * S.FS          # one glyph's advance and one line's height, at scale 1


def mat():
    return material.load()


def runs(ids):
    """split ids (reading order) into lines of code: [(ids of one line)]"""
    m = mat(); ids = np.asarray(ids)
    key = m.file[ids].astype(np.int64) * 10 ** 7 + m.line[ids].astype(np.int64) * 8 + m.passno[ids]
    cut = np.nonzero(np.diff(key))[0] + 1
    return np.split(ids, cut)


@functools.lru_cache(maxsize=None)
def sphere_layout(name, n_skip=0, n_take=None, aspect=1.0):
    """typeset a file's glyphs on the unit sphere, the way a printer would set a globe: rows on lines of latitude, one
    line height apart, each row the next run of the code, so up close the surface reads.  Returns ids, directions d
    (unit vectors), east and south unit vectors (the baseline and the down of each glyph), and the glyph scale for a
    sphere of radius 1 (multiply by the radius)."""
    ids = CO.ids_of(name)[n_skip:]
    if n_take: ids = ids[:n_take]
    n = len(ids)
    s = np.sqrt(4 * np.pi / (n * ADV * LH * aspect)) * 0.97                  # glyph scale that just covers the sphere
    lh = LH * s * aspect; rows = int(np.pi / lh)
    lat = -np.pi / 2 + (np.arange(rows) + 0.5) * np.pi / rows
    cap = np.maximum(np.floor(TAU * np.cos(lat) / (ADV * s)), 1)
    cap = np.floor(cap * n / cap.sum()).astype(int); cap[np.argmax(cap)] += n - cap.sum()
    row = np.repeat(np.arange(rows), cap); k = np.arange(n) - np.repeat(np.cumsum(cap) - cap, cap)
    phi = (k + 0.5) / cap[row] * TAU + row * 0.37
    la = lat[row]
    d = np.stack([np.cos(la) * np.cos(phi), np.sin(la), np.cos(la) * np.sin(phi)], -1)
    east = np.stack([-np.sin(phi), np.zeros(n), np.cos(phi)], -1)
    south = np.cross(d, east); south /= np.linalg.norm(south, axis=1, keepdims=True)
    # y is down: make "south" (the glyph's down) point toward +y on the visible face, so text reads upright
    # (and baseline x down must point into the sphere for the text to read, not mirror: east = d x south)
    south *= np.where(south[:, 1] >= 0, 1, -1)[:, None]; east = np.cross(d, south)
    return ids, d, east, south, s


def facing(d, centre_G, cam, radius_G=0.0):
    """per surface glyph: the cosine between its outward normal and the direction from it to the camera"""
    v = np.asarray(cam.pos, float)[None] - (centre_G[None] + d * radius_G); v /= np.linalg.norm(v, axis=1, keepdims=True)
    return (d * v).sum(1)


def put(fr, ids, local, frame, w=1.0, scale=None, u=None, v=None, prev_local=None):
    """place glyphs `ids` at `local` positions of a frame ('S' or 'P'), blended by weight w (scalar or per glyph)
    with wherever they already are; scale (local units) and surface directions u, v (local) likewise"""
    sig = CO.SIG_S if frame == "S" else CO.SIG_S * CO.SIG_P
    to = CO.S2G if frame == "S" else CO.P2G
    w = np.broadcast_to(np.asarray(w, float), (len(ids),))[:, None]
    g = to(local); fr.pos[ids] = fr.pos[ids] * (1 - w) + g * w
    gp = to(prev_local if prev_local is not None else local); fr.prev[ids] = fr.prev[ids] * (1 - w) + gp * w
    if scale is not None:
        fr.scale[ids] = (fr.scale[ids] * (1 - w[:, 0]) + np.asarray(scale) * sig * w[:, 0]).astype(np.float32)
    if u is not None:
        if fr.u is None:
            fr.u = np.full((len(fr.pos), 3), np.nan); fr.v = np.full((len(fr.pos), 3), np.nan)
        on = w[:, 0] > 0.5
        fr.u[ids[on]] = u[on]; fr.v[ids[on]] = v[on]


def set_light(fr, ids, emit, w=1.0, absorb=None, albedo=0.0, weight=None, front=None):
    """blend the glyphs' light toward a chapter's (emit (n,3) scene-linear)"""
    w = np.broadcast_to(np.asarray(w, float), (len(ids),))
    fr.emit[ids] = (fr.emit[ids] * (1 - w)[:, None] + emit * w[:, None]).astype(np.float32)
    if absorb is not None: fr.absorb[ids] = (fr.absorb[ids] * (1 - w) + absorb * w).astype(np.float32)
    fr.albedo[ids] = (fr.albedo[ids] * (1 - w) + albedo * w).astype(np.float32)
    if weight is not None: fr.weight[ids] = (fr.weight[ids] * (1 - w) + weight * w).astype(np.float32)
    if front is not None:
        if fr.front is None: fr.front = np.zeros(len(fr.pos), bool)
        fr.front[ids] = front


def lay_roll(fr, ids, tan_G, w=1.0):
    """billboards lying along a direction (world, per glyph): their baseline follows the line"""
    cam = fr.camera; x1, y1, _ = cam.project(fr.pos[ids]); x2, y2, _ = cam.project(fr.pos[ids] + tan_G * 1e-3)
    a = np.arctan2(y2 - y1, x2 - x1); a = (a + np.pi / 2) % np.pi - np.pi / 2
    fr.roll[ids] = (fr.roll[ids] * (1 - w) + a * w).astype(np.float32)


def find_line(name, starts, reading=0):
    """the glyph ids of the first line of a file that starts (after its indent) with `starts`, in one reading"""
    m = mat(); ids = CO.ids_of(name); ids = ids[m.passno[ids] == np.unique(m.passno[ids])[reading]]
    fi = m.file[ids[0]]; lines = m.texts[fi].split("\n")
    for i, l in enumerate(lines):
        if l.strip().startswith(starts):
            sel = ids[m.line[ids] == i + 1]
            return sel, m.col[sel]
    raise KeyError(starts)


def cell_noise(p, t, scale, seed):
    """a granulation-like cellular field: bright cells, dark lanes (-1..1)"""
    a = F.noise(p, t, scale, 0.25, seed, 6); b = F.noise(p, t, scale * 0.47, 0.4, seed + 1, 6)
    return np.tanh(2.5 * (a + 0.45 * b))
