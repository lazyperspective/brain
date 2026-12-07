"""Analysis overlay: the machine solving the labyrinth.  White / grey / saturated blue only."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import maze as MZ
import paths as PT
import story as ST
from setup_scene import *

OW, OH = 1080, 1350
SSH = 2  # overlay supersample
FONT = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf"
FONTM = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf"
FONTB = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf"
F_S = ImageFont.truetype(FONT, 12)
F_M = ImageFont.truetype(FONTM, 13)
F_L = ImageFont.truetype(FONTM, 15)
F_B = ImageFont.truetype(FONTB, 15)
F_T = ImageFont.truetype(FONTB, 20)

WHITE = (236, 242, 248)
GREY = (150, 160, 172)
DGREY = (92, 100, 112)
BLUE = (34, 72, 255)
BLUE2 = (70, 110, 255)
NAVY = (22, 34, 120)

HUD_Y = 0.85  # height at which corridor lines are drawn (between floor and wall tops)


def proj(cam, pts):
    pix, dist, zf = project(cam, np.atleast_2d(pts), OW, OH)
    return pix


class Overlay:
    def __init__(self):
        self.im = Image.new("RGBA", (OW * SSH, OH * SSH), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.texts = []
        self.boxes = []

    def line(self, pts, col, a=255, w=1.0):
        pts = np.asarray(pts) * SSH
        if len(pts) < 2:
            return
        self.d.line([tuple(p) for p in pts], fill=col + (int(a),), width=max(1, int(round(w * SSH))))

    def dashed(self, pts, col, a=255, w=1.0, dash=7, gap=6, phase=0.0):
        pts = np.asarray(pts, float)
        if len(pts) < 2:
            return
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        cl = np.concatenate([[0], np.cumsum(seg)])
        total = cl[-1]
        period = dash + gap
        s = -((phase * period) % period)
        while s < total:
            a0, a1 = max(s, 0), min(s + dash, total)
            if a1 > a0:
                p0 = np.array([np.interp(a0, cl, pts[:, 0]), np.interp(a0, cl, pts[:, 1])])
                p1 = np.array([np.interp(a1, cl, pts[:, 0]), np.interp(a1, cl, pts[:, 1])])
                # include interior vertices for curved dashes
                inner = pts[(cl > a0) & (cl < a1)]
                self.line(np.vstack([p0, inner, p1]), col, a, w)
            s += period

    def dot(self, p, r, col, a=255):
        x, y = p[0] * SSH, p[1] * SSH
        r = r * SSH
        self.d.ellipse([x - r, y - r, x + r, y + r], fill=col + (int(a),))

    def ring(self, p, r, col, a=255, w=1.0):
        x, y = p[0] * SSH, p[1] * SSH
        r = r * SSH
        self.d.ellipse([x - r, y - r, x + r, y + r], outline=col + (int(a),), width=max(1, int(w * SSH)))

    def bracket(self, p, s, col, a=255, w=1.0, L=None):
        x, y = p
        L = L or s * 0.45
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = x + sx * s, y + sy * s
                self.line([(cx - sx * L, cy), (cx, cy), (cx, cy - sy * L)], col, a, w)

    def text(self, xy, s, font=F_S, col=GREY, a=255, box=False, anchor="la"):
        self.texts.append((xy, s, font, col, a, box, anchor))

    def composite(self, img):
        ov = self.im.resize((OW, OH), Image.LANCZOS)
        base = Image.fromarray(img).convert("RGBA")
        out = Image.alpha_composite(base, ov)
        d = ImageDraw.Draw(out)
        for (xy, s, font, col, a, box, anchor) in self.texts:
            if box:
                bb = d.textbbox(xy, s, font=font, anchor=anchor)
                pad = 4
                d.rectangle([bb[0] - pad, bb[1] - pad + 1, bb[2] + pad, bb[3] + pad], fill=(6, 12, 18, 200),
                            outline=box if isinstance(box, tuple) else None)
        txt = Image.new("RGBA", out.size, (0, 0, 0, 0))
        dt = ImageDraw.Draw(txt)
        for (xy, s, font, col, a, box, anchor) in self.texts:
            if box:
                bb = dt.textbbox(xy, s, font=font, anchor=anchor)
                pad = 4
                dt.rectangle([bb[0] - pad, bb[1] - pad + 1, bb[2] + pad, bb[3] + pad], fill=(4, 9, 14, 215),
                             outline=(box if isinstance(box, tuple) else (60, 70, 80)) + (255,))
            dt.text(xy, s, font=font, fill=col + (int(a),), anchor=anchor)
        out = Image.alpha_composite(out, txt)
        return np.array(out.convert("RGB"))


# ---------------------------------------------------------------- precomputed search data
def _tree(order, par, dist, dmax, src, arena_pt=None):
    """edges (parent, child, depth, pts) of the BFS tree up to depth dmax"""
    E = []
    for n in order:
        if n == src or dist[n] > dmax:
            continue
        p = par[n]
        E.append((p, n, dist[n], PT.edge_pts(p, n, HUD_Y, 0.06, arena_pt)))
    return E


ADJ = ST.ADJ
DEG = {n: len(ADJ[n]) for n in ADJ}
TREE1 = _tree(ST.ORDER_S, ST.PS, ST.DS, ST.DEPTH_A, ST.S_NODE)
TREE2 = _tree(ST.ORDER_F, ST.PF, ST.DF, ST.DEPTH_B, ST.F_NODE)


def _dead_ends(tree, src):
    """leaf nodes of the maze reached by the search, with the chain back to the last junction"""
    out = []
    kids = {}
    for (p, n, d, pts) in tree:
        kids.setdefault(p, []).append(n)
    parent = {n: p for (p, n, d, pts) in tree}
    depth = {n: d for (p, n, d, pts) in tree}
    for (p, n, d, pts) in tree:
        if DEG[n] == 1 and n != 0:
            chain = [n]
            c = n
            while c in parent and DEG[parent[c]] <= 2 and parent[c] != src:
                c = parent[c]
                chain.append(c)
            out.append((n, d, chain))
    return out


DEAD1 = _dead_ends(TREE1, ST.S_NODE)
DEAD2 = _dead_ends(TREE2, ST.F_NODE)
EDGE1 = {n: (p, d, pts) for (p, n, d, pts) in TREE1}
EDGE2 = {n: (p, d, pts) for (p, n, d, pts) in TREE2}


def search_depth(t, t0, t1, dmax):
    return np.clip((t - t0) / (t1 - t0), 0, 1) * dmax


def sub_poly(pts, f):
    """first fraction f of a polyline"""
    if f <= 0:
        return pts[:1]
    if f >= 1:
        return pts
    cl = PT.cumlen(pts)
    s = f * cl[-1]
    k = np.searchsorted(cl, s)
    k = max(1, min(k, len(pts) - 1))
    a = (s - cl[k - 1]) / max(cl[k] - cl[k - 1], 1e-9)
    tip = pts[k - 1] + (pts[k] - pts[k - 1]) * a
    return np.vstack([pts[:k], tip[None]])


def poly_at(pts, f):
    cl = PT.cumlen(pts)
    s = np.clip(f, 0, 1) * cl[-1]
    return np.array([np.interp(s, cl, pts[:, i]) for i in range(3)])


def fmt_xy(p):
    return f"x: {int(p[0]) % 1000:3d}  y: {int(p[1]) % 1000:3d}"


def blink(t, f=4.0, duty=0.6):
    return ((t * f) % 1.0) < duty


# ---------------------------------------------------------------- the overlay
def draw_hud(img, t, meta, insets, panel=None):
    cam = meta["cam"]
    sc = meta["sc"]
    ts, ms = sc["ts"], sc["ms"]
    ov = Overlay()
    tt = t % T_LOOP
    fade_in = ST.sstep(0.0, 0.5, tt)
    fade_out = 1 - ST.sstep(ST.T_RESET + 0.25, T_LOOP - 0.05, tt)
    life = fade_in * fade_out          # tree / path visibility envelope

    # ---- construction geometry: ring walls as projected ellipses, radial guide, centre cross
    ctr = proj(cam, [0, HW, 0])[0]
    a = np.linspace(0, 2 * np.pi, 160)
    for k in range(1, MZ.N + 2):
        r = MZ.ring_r(k)
        circ = np.stack([r * np.cos(a), np.full_like(a, HW), r * np.sin(a)], 1)
        pc = proj(cam, circ)
        alpha = 70 if k not in (1, MZ.N + 1) else 110
        ov.dashed(pc, GREY, alpha, 1.0, dash=4, gap=6, phase=tt / T_LOOP * (2 if k % 2 else -2))
    # outermost analysis circle with ticks every 15 deg
    rO = MZ.ring_r(MZ.N + 1) + 0.75
    circ = np.stack([rO * np.cos(a), np.full_like(a, HW), rO * np.sin(a)], 1)
    pO = proj(cam, circ)
    ov.line(np.vstack([pO, pO[:1]]), GREY, 120, 1.0)
    for k in range(24):
        th = k / 24 * 2 * np.pi
        p0 = proj(cam, [rO * np.cos(th), HW, rO * np.sin(th)])[0]
        p1 = proj(cam, [(rO + (0.25 if k % 2 == 0 else 0.13)) * np.cos(th), HW, (rO + (0.25 if k % 2 == 0 else 0.13)) * np.sin(th)])[0]
        ov.line([p0, p1], GREY, 150, 1.0)
    for k in (0, 6, 12):
        th = k / 24 * 2 * np.pi
        p = proj(cam, [(rO + 0.55) * np.cos(th), HW, (rO + 0.55) * np.sin(th)])[0]
        ov.text((p[0], p[1]), f"{k * 15:03d}", F_S, DGREY, 255, anchor="mm")
    # centre cross
    ov.line([ctr - (14, 0), ctr + (14, 0)], WHITE, 160)
    ov.line([ctr - (0, 14), ctr + (0, 14)], WHITE, 160)

    # ---- Theseus: radial guide + heading + lock bracket
    tpos = ts["pos"]
    tp = proj(cam, tpos + np.array([0, 0.45, 0]))[0]
    radial_end = proj(cam, [tpos[0] / R3 * rO, HW, tpos[2] / R3 * rO])[0]
    ov.line([ctr, radial_end], GREY, 90, 1.0)
    th_deg = np.degrees(ts["theta"]) % 360
    # arc showing theta from 0 deg
    arc_r = 2.9
    aa = np.linspace(0, ts["theta"], 60)
    parc = proj(cam, np.stack([arc_r * np.cos(aa), np.full_like(aa, HW), arc_r * np.sin(aa)], 1))
    ov.line(parc, WHITE, 70, 1.0)
    lock = ST.sstep(0.05, 0.45, tt)
    s_br = 26 - 10 * lock
    ov.bracket(tp, s_br, WHITE, 230 * max(lock, 0.3), 1.2)
    lbl_th = ("LOCK THESEUS" if tt < ST.T_FOUND else "ADVANCE" if tt < ST.TH_WALK1 else "HOLD" if tt < ST.TH_TURN0
              else "TURN BACK" if tt < ST.TH_RET1 else "LOCK THESEUS")
    if ST.TH_TURN0 <= tt < ST.TH_RET0 + 0.6 and not blink(tt, 3.0):
        lbl_th = ""
    if lbl_th:
        ov.text((tp[0] + s_br + 10, tp[1] - 26), lbl_th, F_M, WHITE, 255, box=True)
    ov.text((tp[0] + s_br + 12, tp[1] + 2), fmt_xy(tp) + f"  θ {th_deg:05.1f}°", F_S, WHITE, 255, box=True)

    # ---- thread: length readout along its trail
    # (thread itself is drawn into the scene)

    # ---- search 1 (from S, toward the arena)
    D1 = search_depth(tt, ST.T_SEARCH0, ST.T_SEARCH1, ST.DEPTH_A)
    after1 = tt >= ST.T_FOUND
    dim1 = 1.0 if tt < ST.T_FOUND else (0.45 if tt < ST.T_MOVE0 else 0.25)
    frontier = []
    if tt >= ST.T_SEARCH0:
        for (p, n, d, pts) in TREE1:
            f = np.clip(D1 - (d - 1), 0, 1)
            if f <= 0:
                continue
            pp = proj(cam, sub_poly(pts, f))
            ov.line(pp, WHITE, 235 * dim1 * life, 1.6)
            if f < 1:
                frontier.append((pp[-1], n))
        # dead ends struck out
        n_dead = 0
        for (n, d, chain) in DEAD1:
            if D1 >= d:
                n_dead += 1
                age = (D1 - d) / ST.DEPTH_A * (ST.T_SEARCH1 - ST.T_SEARCH0)
                pe = proj(cam, PT.edge_pts(ST.PS[n], n, HUD_Y, 0.06)[-1])[0]
                s = 5
                al = 220 * life * (0.5 if after1 else 1.0)
                ov.line([pe - (s, s), pe + (s, s)], WHITE, al, 1.2)
                ov.line([pe - (s, -s), pe + (s, -s)], WHITE, al, 1.2)
                # strike: chain greyed with dash
                for c in chain:
                    if c in EDGE1:
                        ov.dashed(proj(cam, EDGE1[c][2]), BLUE, 140 * life * dim1, 1.4, 3, 4)
                if age < 0.55 and tt < ST.T_FOUND:
                    ov.text((pe[0] + 9, pe[1] + 4), f"DEAD END {n_dead:02d}", F_S, WHITE, 230 * (1 - age / 0.55) + 25, box=True)
        for (pp, n) in frontier:
            ov.dot(pp, 5.5, BLUE, 255 * life)
            ov.ring(pp, 10, BLUE, 150 * life, 1.2)
        # live coordinate labels on up to three frontier tips
        for k, (pp, n) in enumerate(sorted(frontier, key=lambda x: x[1])[:3]):
            ov.text((pp[0] + 12, pp[1] - 16), fmt_xy(pp), F_S, WHITE, 230, box=True)
    # ---- path found
    tgtA = ms["pos"]
    if tt >= ST.T_FOUND and tt < T_LOOP:
        pathA = PT.path_pts(ST.PATH_A, HUD_Y, 0.05, arena_pt=ST.MINO_PTS[0])
        ppA = proj(cam, pathA)
        if tt < ST.T_MOVE0 + 0.35:
            grow = ST.sstep(ST.T_FOUND, ST.T_FOUND + 0.35, tt)
            ov.line(proj(cam, sub_poly(pathA, grow)), WHITE, 255 * life, 2.2)
            # packets travelling to the target
            for k in range(5):
                f = ((tt - ST.T_FOUND) * 0.35 + k / 5) % 1.0
                if f < grow:
                    ov.dot(proj(cam, poly_at(pathA, f))[0], 3.5, BLUE2, 255)
        else:
            ov.dashed(ppA, GREY, 150 * life * (1 - ST.sstep(ST.T_MOVE0 + 0.4, ST.T_UPDATED, tt) * 0.6), 1.2, 5, 6)
        if tt < ST.T_MOVE0:
            mid = ppA[len(ppA) // 2]
            ov.text((mid[0] + 12, mid[1] - 8), f"PATH FOUND  {len(ST.PATH_A) - 1} CELLS  {len(ST.PATH_A) * 4.4:.0f} m", F_L, WHITE, 255, box=True)
    # ---- search 2 (re-route from Theseus' new cell to the moved target)
    if tt >= ST.T_RESEARCH0:
        D2 = search_depth(tt, ST.T_RESEARCH0, ST.T_RESEARCH1, ST.DEPTH_B)
        dim2 = 1.0 if tt < ST.T_UPDATED else 0.35
        fr2 = []
        for (p, n, d, pts) in TREE2:
            f = np.clip(D2 - (d - 1), 0, 1)
            if f <= 0:
                continue
            pp = proj(cam, sub_poly(pts, f))
            ov.line(pp, BLUE2, 255 * dim2 * life, 1.8)
            if f < 1:
                fr2.append(pp[-1])
        for pp in fr2:
            ov.dot(pp, 3.5, BLUE, 255 * life)
        for (n, d, chain) in DEAD2:
            if D2 >= d:
                pe = proj(cam, PT.edge_pts(ST.PF[n], n, HUD_Y, 0.06)[-1])[0]
                ov.line([pe - (4, 4), pe + (4, 4)], GREY, 200 * life, 1.0)
                ov.line([pe - (4, -4), pe + (4, -4)], GREY, 200 * life, 1.0)
        if tt < ST.T_UPDATED:
            ov.text((40, 1012), "REROUTE  " + "." * (1 + int(tt * 6) % 3), F_L, WHITE, 255, box=True)
    if tt >= ST.T_UPDATED:
        pathB = PT.path_pts(ST.PATH_B, HUD_Y, 0.05, arena_pt=None)
        grow = ST.sstep(ST.T_UPDATED, ST.T_UPDATED + 0.4, tt)
        ov.line(proj(cam, sub_poly(pathB, grow)), WHITE, 255 * life, 2.2)
        for k in range(5):
            f = ((tt - ST.T_UPDATED) * 0.4 + k / 5) % 1.0
            if f < grow:
                ov.dot(proj(cam, poly_at(pathB, f))[0], 3.5, BLUE2, 255 * life)
        if tt < ST.T_RESET:
            pm = proj(cam, pathB[int(len(pathB) * 0.55)])[0]
            ov.text((pm[0] + 12, pm[1] + 10), f"PATH UPDATED  {len(ST.PATH_B) - 1} CELLS  VIA BACK CORRIDOR", F_L, WHITE, 255, box=True)

    # ---- target (Minotaur)
    mp = proj(cam, tgtA + np.array([0, 0.5, 0]))[0]
    seen = ST.sstep(1.6, 2.6, tt) * (1 - ST.sstep(ST.T_LOST - 0.2, ST.T_LOST + 0.2, tt))
    if tt < 1.6:
        # seeking: a slowly closing search ring around the arena
        rr = 70 - 30 * ST.sstep(0.3, 1.6, tt)
        ov.ring(ctr, rr, BLUE, 140)
        ov.text((ctr[0] + rr + 8, ctr[1] - 6), "SEEK TARGET", F_M, WHITE, 255, box=True)
    if seen > 0.01:
        sz = 22 + 4 * np.sin(tt * 6)
        ov.bracket(mp, sz, WHITE, 255 * seen, 1.4)
        lab = "LOCK TARGET"
        if ST.T_MOVE0 <= tt < ST.T_UPDATED:
            lab = "TARGET MOVING" if blink(tt, 3.5) else ""
            # velocity vector
            ms2 = ST.mino_state(tt + 0.25)
            v = (ms2["pos"] - ms["pos"]) / 0.25 * 4.0   # m/s
            pv = proj(cam, ms["pos"] + (ms2["pos"] - ms["pos"]) * 3 + np.array([0, 0.5, 0]))[0]
            ov.line([mp, pv], BLUE2, 255, 1.6)
            ov.dot(pv, 3, BLUE2)
            ov.text((mp[0] - sz - 12, mp[1] + sz + 10), f"v {np.linalg.norm(v):.1f} m/s", F_S, WHITE, 255, box=True, anchor="ra")
        elif tt >= ST.T_UPDATED:
            lab = "LOCK TARGET"
        if lab:
            ov.text((mp[0] - sz - 10, mp[1] - sz - 8), lab, F_L if "MOVING" in lab else F_M, WHITE, 255, box=True, anchor="rb")
        ov.text((mp[0] - sz - 12, mp[1] - 2), fmt_xy(mp), F_S, WHITE, 255 * seen, box=True, anchor="ra")
        # line of sight Theseus -> target, with straight-line distance
        dist_m = np.linalg.norm(tgtA - tpos) * 4.0
        ov.dashed([tp, mp], BLUE, 170 * seen, 1.0, 3, 5, phase=-tt * 2)
        midp = (tp + mp) / 2
        ov.text((midp[0], midp[1] - 8), f"Δ {dist_m:4.1f} m", F_S, WHITE, 255 * seen, box=True, anchor="mb")
    if tt >= ST.T_LOST and tt < T_LOOP:
        lp = proj(cam, ST.MINO_PTS[-1] + np.array([0, 0.5, 0]))[0]
        e = ST.sstep(ST.T_LOST, T_LOOP, tt)
        ov.ring(lp, 18 + 50 * e, GREY, 200 * (1 - e))
        if blink(tt, 2.5):
            ov.text((lp[0] - 30, lp[1] + 30), "TARGET LOST", F_L, WHITE, 255, box=True, anchor="ra")
    if tt >= ST.T_RESET:
        e = ST.sstep(ST.T_RESET, T_LOOP, tt)
        ov.ring(ctr, 30 + 420 * e, BLUE, 200 * (1 - e), 1.5)
        ov.text((ctr[0], ctr[1] + 40), "RESCAN", F_B, WHITE, 255 * (1 - 0.6 * e), box=True, anchor="mm")

    # ---- header readouts (live)
    state = ("ACQUIRE" if tt < ST.T_SEARCH0 else "SEARCH" if tt < ST.T_FOUND else "PATH FOUND" if tt < ST.T_MOVE0
             else "TARGET MOVING" if tt < ST.T_RESEARCH0 else "REROUTE" if tt < ST.T_UPDATED
             else "FOLLOW" if tt < ST.T_LOST else "SIGNAL LOST" if tt < ST.T_RESET else "RESCAN")
    if tt < ST.T_UPDATED + 0.5:
        nodes = sum(1 for (p, n, d, pts) in TREE1 if d <= search_depth(tt, ST.T_SEARCH0, ST.T_SEARCH1, ST.DEPTH_A)) + 1
    else:
        nodes = len(TREE1) + 1
    if tt >= ST.T_RESEARCH0:
        nodes += sum(1 for (p, n, d, pts) in TREE2 if d <= search_depth(tt, ST.T_RESEARCH0, ST.T_RESEARCH1, ST.DEPTH_B))
    if tt >= ST.T_RESET:
        nodes = int(nodes * (1 - ST.sstep(ST.T_RESET, T_LOOP, tt)))
    ov.text((36, 30), "LABYRINTH OF KNOSSOS", F_T, WHITE)
    ov.text((36, 60), f"THETA GRID  {MZ.N} RINGS  {MZ.NNODES} CELLS  WALL 7.0 m", F_S, GREY)
    ov.text((36, 78), f"SOLVER BFS   NODES {nodes:03d}/{MZ.NNODES}   ", F_S, GREY)
    ov.text((1044, 30), f"T+{tt:05.2f}", F_T, WHITE, anchor="ra")
    ov.text((1044, 60), f"STATE  {state}", F_M, WHITE if blink(tt, 2, 0.8) or state not in ("TARGET MOVING", "SIGNAL LOST") else GREY, anchor="ra")
    ov.text((1044, 80), f"TORCH {sc['fl']:.2f}   MOON EL 48°", F_S, GREY, anchor="ra")

    # ---- insets (images already rendered) with captions and leader lines
    for ins in insets:
        x0, y0, w, h = ins["rect"]
        ov.line([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h), (x0, y0)], GREY, 200, 1.0)
        # corner ticks
        for (cx, cy, sx, sy) in ((x0, y0, 1, 1), (x0 + w, y0, -1, 1), (x0, y0 + h, 1, -1), (x0 + w, y0 + h, -1, -1)):
            ov.line([(cx, cy + sy * 10), (cx, cy), (cx + sx * 10, cy)], WHITE, 255, 1.6)
        ov.text((x0, y0 + h + 10), ins["caption"], F_M, WHITE, 255, box=True)
        if ins.get("sub"):
            ov.text((x0 + w, y0 + h + 12), ins["sub"], F_S, GREY, 255, anchor="ra")
        if ins.get("target") is not None:
            tx, ty = ins["target"]
            ax = x0 + w / 2
            ov.line([(ax, y0), (ax, y0 - 14), (tx, ty + 30)], DGREY, 160, 1.0)
            ov.dot((tx, ty + 30), 2.2, GREY, 200)
    if panel is not None:
        panel(ov)
    return ov.composite(img)
