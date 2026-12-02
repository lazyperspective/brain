"""flights.py -- choreography: how every glyph gets from one state to another.

All flights take two GlyphStates evaluated at the same t (so both ends may themselves be moving), a time window and
a per-glyph order in 0..1 that staggers the departures, and return the in-between state.  Every path is pinned to its
ends with zero velocity there (sin(pi p) envelopes and smootherstep progress), so a flight can start from a moving
form and land on a moving form without a kink.  Four characters:

  murmuration  glyphs gather into one living flock that wheels across the frame, then peel off into the target
  wind         a dissolve by wind: the form erodes from the upwind side, streams downwind in curling ribbons, and the
               target builds up from the same side
  shatter      the form breaks into angular chunks that tumble outward and reassemble as the target
  pour         glyphs fall through a spout like poured liquid and fill the target from the bottom up
"""
import numpy as np
from . import fields as F
from .state import mix, GlyphState


def order_by(mat, pos, direction=None, point=None, noise=0.08, k=0, shuffle=0.0):
    """a staggering order 0..1 for glyphs at `pos`: along a direction, out from a point, or random; with jitter"""
    pos = np.asarray(pos, float)
    if point is not None: d = np.linalg.norm(pos - np.asarray(point, float), axis=1)
    elif direction is not None: d = pos @ (np.asarray(direction, float) / np.linalg.norm(direction))
    else: d = F.rand(mat, 31 + k)
    d = (d - d.min()) / max(np.ptp(d), 1e-9)
    d = d * (1 - shuffle) + F.rand(mat, 37 + k) * shuffle
    return F.clamp01(d * (1 - noise) + noise * F.rand(mat, 41 + k))


def progress(t, t0, t1, order, overlap=0.5, ease=F.sss):
    """per-glyph progress within [t0, t1]: each glyph flies for `overlap` of the window, departures spread by order"""
    dur = (t1 - t0) * overlap; spread = (t1 - t0) - dur
    return ease(F.stagger(order, t, t0, dur, spread))


def fly(a, b, p, swirl=120.0, lift=(0.0, -60.0, 0.0), t=0.0, seed=1, mat=None, arc_k=0, colour_lag=0.0):
    """the general flight: straight line + an arc + curl-noise swirl, all vanishing at both ends.
    p: (N,) progress.  Attributes (colour, weight...) cross over through the middle of the flight."""
    p = np.asarray(p, np.float64); env = np.sin(np.pi * p)[:, None]
    base = a.pos * (1 - p)[:, None] + b.pos * p[:, None]
    off = np.asarray(lift, float)[None] * env
    if mat is not None and arc_k: off = off * (0.6 + 0.8 * F.rand(mat, arc_k))[:, None]
    if swirl: off = off + swirl * env * F.curl(base, t, scale=260, speed=0.4, seed=seed)
    w = F.sss(np.clip((p - colour_lag) / max(1 - 2 * colour_lag, 1e-3), 0, 1)) if colour_lag else p
    s = mix(a, b, w.astype(np.float32), pos=(base + off).astype(np.float32))
    return s


def flock(mat, t, center, heading=(1.0, 0.0, 0.0), dims=(700.0, 420.0, 500.0), seed=3, local=None, waves=1.0, curl_amt=0.35):
    """positions of every glyph inside one living flock at time t.  Starlings do not fill an ellipsoid: they make a
    thick, folded sheet with a ragged, breathing outline, through which density waves run.  So the unit ball of each
    glyph's place (`local`) is warped by slow curl noise (the ragged outline), rolled into a fold that travels along
    the flock, flattened into a sheet, given a travelling compression wave, and set along `heading` with the given
    semi-axes (dims: along, up, across).  local: (N,3) each glyph's place in the unit ball (default: random)."""
    c = np.asarray(center, float); hd = np.asarray(heading, float); hd = hd / max(np.linalg.norm(hd), 1e-9)
    up = np.array([0.0, -1.0, 0.0]); side = np.cross(hd, up)
    if np.linalg.norm(side) < 1e-6: side = np.array([0.0, 0.0, 1.0])
    side /= np.linalg.norm(side); up = np.cross(side, hd)
    b = F.rand_sphere(mat, 61) if local is None else np.asarray(local, float)
    b = b + 0.42 * F.curl(b * 300.0, t, scale=260.0, speed=0.45, seed=seed + 5)       # ragged, breathing outline
    x, y, z = b[:, 0], b[:, 1], b[:, 2]
    fold = 0.55 * np.sin(2.1 * x + 1.25 * t + seed) + 0.25 * np.sin(3.7 * z - 0.8 * t)  # the sheet rolls over itself
    y = 0.55 * y + fold * (0.6 + 0.4 * np.cos(1.3 * z + 0.5 * t))
    z = 0.8 * z + 0.3 * np.cos(1.7 * x - 0.9 * t)
    w = np.sin(3.0 * x - t * 5.0)                                       # a density wave running nose to tail
    x = x + waves * 0.12 * w
    ph = t * 1.3
    a0 = dims[0] * (1 + 0.12 * np.sin(ph)); a1 = dims[1] * (1 + 0.15 * np.sin(ph * 1.4 + 1)); a2 = dims[2] * (1 + 0.1 * np.cos(ph * 0.9))
    p = (x * a0)[:, None] * hd + (y * a1)[:, None] * up + (z * a2)[:, None] * side
    p = p + curl_amt * dims[1] * F.curl(p + c, t, scale=dims[1] * 0.8, speed=0.8, seed=seed)
    return c[None] + p


def murmuration(a, b, t, t0, t1, mat, center, radius=260.0, gather=0.35, release=0.35, order_in=None, order_out=None,
                wave=0.35, seed=3, look=None, color=None, bright=None, weight=None, scale=None):
    """a: state glyphs leave from; b: state they land in; center(t) -> (3,) the flock's centre over time.
    The flock (see flock()) is a folded sheet that stretches along its heading as it speeds up; radius sets its size.
    color / bright / weight / scale optionally restyle the glyphs while they are in the flock.
    `gather` and `release` are the fractions of the window spent gathering and releasing (staggered by order)."""
    n = a.n; T = t1 - t0
    oi = order_in if order_in is not None else F.rand(mat, 51)
    oo = order_out if order_out is not None else F.rand(mat, 52)
    pin = F.sss(F.stagger(oi, t, t0, T * gather * 0.6, T * gather * 0.4))
    pout = F.sss(F.stagger(oo, t, t1 - T * release, T * release * 0.6, T * release * 0.4))
    c = np.asarray(center(t), float); c2 = np.asarray(center(t + 0.05), float); head = (c2 - c) / 0.05
    sp = np.linalg.norm(head); hd = head / sp if sp > 1e-6 else np.array([1.0, 0, 0])
    pos = flock(mat, t, c, hd, (radius * 1.5 * min(1 + sp / 1500.0, 1.6), radius * 0.75, radius), seed=seed, waves=wave * 3)
    mid = a.copy(); mid.pos = pos.astype(np.float32)
    if color is not None: mid.color = np.broadcast_to(np.asarray(color, np.float32), (n, 3)).copy()
    if bright is not None: mid.bright = np.full(n, bright, np.float32)
    if weight is not None: mid.weight = np.full(n, weight, np.float32)
    if scale is not None: mid.scale = np.full(n, scale, np.float32)
    mid.u = mid.v = None; mid.roll = None
    if look is not None: mid.look = look
    s1 = fly(a, mid, pin, swirl=0.6 * radius, lift=(0, -0.3 * radius, 0), t=t, seed=seed + 1, mat=mat, arc_k=71)
    s1.u = s1.v = None
    out = fly(s1, b, pout, swirl=0.6 * radius, lift=(0, -0.2 * radius, 0), t=t, seed=seed + 2, mat=mat, arc_k=72)
    out.camera = b.camera if a.camera is b.camera else out.camera
    return out


def wind(a, b, t, t0, t1, mat, direction=(1.0, -0.25, 0.0), gust=900.0, turbulence=160.0, overlap=0.45, seed=5):
    """dissolve-by-wind: erosion starts on the upwind edge of a and the target b builds from its upwind edge too.
    Glyphs are blown downwind by `gust` px at mid-flight and curl in the turbulence."""
    d = np.asarray(direction, float); d /= np.linalg.norm(d)
    oa = order_by(mat, a.pos, direction=d, noise=0.15, k=1); ob = order_by(mat, b.pos, direction=d, noise=0.15, k=2)
    o = 0.5 * oa + 0.5 * ob
    p = progress(t, t0, t1, o, overlap)
    env = np.sin(np.pi * p)[:, None]
    base = a.pos * (1 - p)[:, None] + b.pos * p[:, None]
    gustv = d[None] * gust * env * (0.6 + 0.8 * F.rand(mat, 81))[:, None]
    off = gustv + turbulence * env * F.curl(base + gustv, t, scale=180, speed=0.8, seed=seed)
    s = mix(a, b, p.astype(np.float32), pos=(base + off).astype(np.float32))
    s.weight = s.weight * (1 - 0.6 * env[:, 0])                         # glyphs go thin as they blow
    return s


def shatter(a, b, t, t0, t1, mat, chunks=48, center=None, force=700.0, spin=2.4, overlap=0.7, seed=7):
    """break a into `chunks` angular pieces (Voronoi cells of a's layout), throw them out from `center` with a tumble,
    and bring each piece in to b, the pieces landing in turn.  A beat-hit transition."""
    g = np.random.default_rng(seed); pa = np.asarray(a.pos, float)
    sites = pa[g.choice(len(pa), size=min(chunks, len(pa)), replace=False)]
    lab = np.argmin(((pa[:, None, :2] - sites[None, :, :2]) ** 2).sum(-1), axis=1)  # which shard each glyph is in
    ctr = np.asarray(center if center is not None else pa.mean(0), float)
    sc = np.stack([pa[lab == k].mean(0) if np.any(lab == k) else sites[k] for k in range(len(sites))])
    dirv = sc - ctr; dirv /= np.maximum(np.linalg.norm(dirv, axis=1, keepdims=True), 1e-6)
    dirv = dirv + 0.35 * g.normal(size=dirv.shape); dirv[:, 2] -= 0.4           # pieces fly toward the camera a little
    o_chunk = g.random(len(sites)) * 0.6 + 0.4 * np.linalg.norm(sc[:, :2] - ctr[:2], axis=1) / max(np.ptp(sc[:, :2]), 1)
    p = progress(t, t0, t1, F.clamp01(o_chunk)[lab] + 0.02 * F.rand(mat, 91), overlap, ease=F.ease_io)
    env = np.sin(np.pi * p)
    base = pa * (1 - p)[:, None] + np.asarray(b.pos, float) * p[:, None]
    ang = spin * env * (g.random(len(sites)) * 2 - 1)[lab]
    rel = pa - sc[lab]; c, s = np.cos(ang), np.sin(ang)
    rot = np.stack([c * rel[:, 0] - s * rel[:, 1], s * rel[:, 0] + c * rel[:, 1], rel[:, 2]], -1) - rel
    off = force * env[:, None] * dirv[lab] * (0.7 + 0.6 * g.random(len(sites)))[lab][:, None] + rot * (1 - p)[:, None]
    st = mix(a, b, F.ss(p, 0.3, 0.7).astype(np.float32), pos=(base + off).astype(np.float32))
    st.bright = st.bright * (1 + 0.8 * env)                              # fresh fracture faces flare
    if st.roll is None: st.roll = np.zeros(a.n, np.float32)
    st.roll = (st.roll + ang).astype(np.float32)
    return st


def pour(a, b, t, t0, t1, mat, spout=(540.0, 200.0, 0.0), spread=40.0, gravity=1.0, overlap=0.55, seed=9):
    """glyphs gather to a spout and fall into b, which fills from its lowest slots upward (world y is down)"""
    pb = np.asarray(b.pos, float); spout = np.asarray(spout, float)
    o_fill = order_by(mat, pb, direction=(0, -1, 0), noise=0.05, k=3)   # bottom of b first
    p = progress(t, t0, t1, o_fill, overlap, ease=lambda x: x)
    q = F.clamp01(p)
    # quadratic Bezier a -> spout -> b with a gravity-flavoured time warp: slow off the lip, fast at the bottom
    s_ = q ** (1 + 0.6 * gravity) if gravity else q
    jitter = spread * F.rand_sphere(mat, 95)
    c1 = spout[None] + jitter
    P = ((1 - s_) ** 2)[:, None] * a.pos + (2 * (1 - s_) * s_)[:, None] * c1 + (s_ ** 2)[:, None] * pb
    P = P + 40 * np.sin(np.pi * s_)[:, None] * F.curl(P, t, scale=120, speed=1.2, seed=seed)
    land = F.sss(F.clamp01((q - 0.85) / 0.15))
    st = mix(a, b, F.ss(q, 0.2, 0.9).astype(np.float32), pos=P.astype(np.float32))
    st.bright = st.bright * (1 + 0.6 * np.sin(np.pi * q) * (1 - land))
    return st
