"""Story timeline: every quantity is a periodic function of t in [0, 8)."""
import numpy as np
import maze as MZ
from setup_scene import *

TAU = 2 * np.pi


def sstep(a, b, x):
    x = np.clip((x - a) / (b - a), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- maze graph and paths
ADJ = MAZE["adj"]
GATE = MZ.gate_node(MAZE)
_dg, _pg, _ = MZ.bfs(ADJ, GATE)
ROUTE_IN = MZ.path_to(_pg, S_NODE)               # gate ... S
DS, PS, ORDER_S = MZ.bfs(ADJ, S_NODE)
PATH_A = MZ.path_to(PS, 0)                       # S ... arena
DF, PF, ORDER_F = MZ.bfs(ADJ, F_NODE)
PATH_B = MZ.path_to(PF, B_NODE)                  # F ... B  (goes back through S)
DEPTH_A = DS[0]
DEPTH_B = DF[B_NODE]

# ---------------------------------------------------------------- timeline constants
T_SEARCH0, T_SEARCH1 = 0.35, 3.25      # first BFS wave
T_FOUND = 3.25
T_MOVE0, T_MOVE1 = 3.85, 5.45          # Minotaur steps out
T_RESEARCH0, T_RESEARCH1 = 4.35, 5.25  # re-route wave
T_UPDATED = 5.25
T_BACK0, T_BACK1 = 6.35, 7.85          # Minotaur retreats into the dark
T_LOST = 6.75
T_RESET = 7.3

# Theseus
TH_WALK0, TH_WALK1 = 0.25, 4.35
TH_TURN0, TH_TURN1 = 4.75, 5.45
TH_RET0, TH_RET1 = 5.45, 7.35
TH_TURN2_0, TH_TURN2_1 = 7.35, 8.0


def theseus_state(t):
    t = t % T_LOOP
    th_fwd = TH_S
    th_end = TH_S - 0.78 * (TH_S - TH_F)
    if t < TH_WALK0:
        u = 0.0
    elif t < TH_WALK1:
        u = ease((t - TH_WALK0) / (TH_WALK1 - TH_WALK0))
    elif t < TH_RET0:
        u = 1.0
    elif t < TH_RET1:
        u = 1.0 - ease((t - TH_RET0) / (TH_RET1 - TH_RET0))
    else:
        u = 0.0
    theta = th_fwd + (th_end - th_fwd) * u
    # numerical speed for gait
    dt = 1 / 120
    pos = theseus_at(theta)
    # heading: forward = direction of decreasing theta
    h_fwd = np.pi - theta
    # turning: 0 = facing forward, 1 = facing back
    if t < TH_TURN0:
        turn = 0.0
    elif t < TH_TURN1:
        turn = ease((t - TH_TURN0) / (TH_TURN1 - TH_TURN0))
    elif t < TH_TURN2_0:
        turn = 1.0
    else:
        turn = 1.0 - ease((t - TH_TURN2_0) / (TH_TURN2_1 - TH_TURN2_0))
    heading = h_fwd + np.pi * turn
    # stride amount
    if TH_WALK0 < t < TH_WALK1:
        x = (t - TH_WALK0) / (TH_WALK1 - TH_WALK0)
        walk = np.clip(np.sin(np.pi * x) * 1.6, 0, 1)
    elif TH_RET0 < t < TH_RET1:
        x = (t - TH_RET0) / (TH_RET1 - TH_RET0)
        walk = np.clip(np.sin(np.pi * x) * 1.8, 0, 1)
    elif TH_TURN0 < t < TH_TURN1 or t > TH_TURN2_0:
        walk = 0.35
    else:
        walk = 0.0
    # gait phase: integrate (periodic: uses fixed cadence, legs together when walk=0)
    # cadence speeds up on the hurried return; total 9 cycles per loop keeps the seam continuous
    phase = TAU * (t if t < 5 else 5 + (t - 5) * (4.0 / 3.0))
    flutter = TAU * t / T_LOOP * 3
    head_yaw = 0.0
    if 3.9 < t < 4.9:   # he hears it: glances to the side
        head_yaw = 0.6 * np.sin(np.pi * (t - 3.9) / 1.0)
    return dict(pos=pos, heading=heading, walk=walk, phase=phase, flutter=flutter, head_yaw=head_yaw, theta=theta)


# Minotaur path: A (arena) -> door -> B (ring 1)
def _polar(r, deg):
    a = np.radians(deg)
    return np.array([r * np.cos(a), 0.0, r * np.sin(a)])


_door_deg = (8 + 0.5) / 12 * 360
MINO_PTS = [_polar(0.95, 302.0), _polar(1.2, 272.0), _polar(1.75, _door_deg), _polar(2.25, _door_deg + 4.0)]


def _polyline_at(pts, u):
    seg = np.array([np.linalg.norm(pts[i + 1] - pts[i]) for i in range(len(pts) - 1)])
    s = u * seg.sum()
    for i in range(len(seg)):
        if s <= seg[i] or i == len(seg) - 1:
            f = np.clip(s / seg[i], 0, 1)
            p = pts[i] + (pts[i + 1] - pts[i]) * f
            d = pts[i + 1] - pts[i]
            return p, d / np.linalg.norm(d)
        s -= seg[i]


def mino_state(t):
    t = t % T_LOOP
    if t < T_MOVE0:
        u = 0.0; moving = 0.0; fwd = True
    elif t < T_MOVE1:
        x = (t - T_MOVE0) / (T_MOVE1 - T_MOVE0)
        u = ease(x); moving = np.clip(np.sin(np.pi * x) * 1.7, 0, 1); fwd = True
    elif t < T_BACK0:
        u = 1.0; moving = 0.0; fwd = True
    elif t < T_BACK1:
        x = (t - T_BACK0) / (T_BACK1 - T_BACK0)
        u = 1.0 - ease(x); moving = np.clip(np.sin(np.pi * x) * 1.7, 0, 1); fwd = False
    else:
        u = 0.0; moving = 0.0; fwd = False
    pos, d = _polyline_at(MINO_PTS, u)
    # heading follows direction of travel (sin h, cos h) = (dx, dz)
    pa, _ = _polyline_at(MINO_PTS, max(u - 0.2, 0.0))
    pb, _ = _polyline_at(MINO_PTS, min(u + 0.2, 1.0))
    ds = pb - pa
    h_out = np.arctan2(ds[0], ds[2])
    _, d0 = _polyline_at(MINO_PTS, 0.02)
    A = MINO_PTS[0]
    h_rest = np.arctan2(-A[0], -A[2])          # at rest: faces the arena centre (and optic 2)
    p8, _ = _polyline_at(MINO_PTS, 0.8)
    d1 = MINO_PTS[-1] - p8
    h_b = np.arctan2(d1[0], d1[2]) + 0.9       # at B: turns toward Theseus' side
    def lerpa(x, y, f):
        return x + np.angle(np.exp(1j * (y - x))) * f
    if t < T_MOVE0 - 0.5:
        heading = h_rest
    elif t < T_MOVE1:
        f = sstep(T_MOVE0 - 0.5, T_MOVE0 + 0.25, t)
        hm = h_out + 0.9 * sstep(T_MOVE1 - 0.4, T_MOVE1, t)
        heading = lerpa(h_rest, hm, f)
    elif t < T_BACK0:
        heading = h_b
    elif t < T_BACK1:
        x = (t - T_BACK0) / (T_BACK1 - T_BACK0)
        h1 = lerpa(h_b, h_out + np.pi, sstep(0.0, 0.25, x))
        heading = lerpa(h1, h_rest, sstep(0.72, 1.0, x))
    else:
        heading = h_rest
    phase = TAU * 1.3 * t
    breath = np.sin(TAU * t / T_LOOP * 3)
    head_yaw = 0.35 * np.sin(TAU * t / T_LOOP * 2)
    head_pitch = 0.08 * np.sin(TAU * t / T_LOOP * 3 + 1)
    # red eye glow: the key moment
    eye = sstep(T_MOVE0 - 0.25, T_MOVE0 + 0.2, t) * (1 - sstep(T_LOST - 0.4, T_LOST + 0.2, t))
    return dict(pos=pos, heading=heading, walk=moving, phase=phase, breath=breath, head_yaw=head_yaw,
                head_pitch=head_pitch, eye=eye, u=u)


def torch_flicker(t):
    """periodic flicker in [0.75, 1.1]"""
    w = TAU / T_LOOP
    f = 0.92 + 0.06 * np.sin(w * 13 * t) + 0.04 * np.sin(w * 29 * t + 1.3) + 0.03 * np.sin(w * 47 * t + 0.4) \
        + 0.02 * np.sin(w * 71 * t + 2.2)
    return f


def camera_pos(t):
    w = TAU * t / T_LOOP
    return np.array([0.26 * np.sin(w), 14.0, -3.4 + 0.18 * np.cos(w)])


CAM_TARGET = np.array([0.0, 0.0, -0.35])
