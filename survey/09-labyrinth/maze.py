"""Theta (circular) labyrinth: generation, graph, story positions.

Rings i=1..N between radii R0+(i-1)W and R0+iW, ring i has NS[i-1] sectors.
Node 0 is the central arena.  Node ids for ring cells via nid(i, j).
"""
import numpy as np
from collections import deque

R0 = 1.75      # arena wall radius
W = 1.0        # ring width (wall centre to wall centre)
NS = [12, 12, 24, 24, 24, 48]
N = len(NS)
TWO_PI = 2 * np.pi

OFFS = np.cumsum([1] + NS[:-1])  # node offset per ring


def nid(i, j):
    return int(OFFS[i - 1] + (j % NS[i - 1]))


NNODES = 1 + sum(NS)
NODE_RING = np.zeros(NNODES, np.int64)
NODE_SEC = np.zeros(NNODES, np.int64)
for _i in range(1, N + 1):
    for _j in range(NS[_i - 1]):
        NODE_RING[nid(_i, _j)] = _i
        NODE_SEC[nid(_i, _j)] = _j


def ring_r(i):
    """radius of the arc wall forming the inner boundary of ring i"""
    return R0 + (i - 1) * W


def node_pos(n):
    """centre of the cell (x, z) on the floor"""
    if n == 0:
        return np.array([0.0, 0.0])
    i, j = NODE_RING[n], NODE_SEC[n]
    r = ring_r(i) + 0.5 * W
    a = (j + 0.5) / NS[i - 1] * TWO_PI
    return np.array([r * np.cos(a), r * np.sin(a)])


def all_edges():
    """every potential edge: (a, b, kind, ring, index)
    kind 0 = radial wall between (i,j)-(i,j+1): wall at boundary j+1 of ring i
    kind 1 = arc wall at ring_r(i) under sector j of ring i (to inner ring / arena)"""
    E = []
    for i in range(1, N + 1):
        n = NS[i - 1]
        for j in range(n):
            E.append((nid(i, j), nid(i, j + 1), 0, i, (j + 1) % n))
            if i == 1:
                E.append((nid(i, j), 0, 1, i, j))
            else:
                ni = NS[i - 2]
                E.append((nid(i, j), nid(i - 1, j * ni // n), 1, i, j))
    return E


EDGES = all_edges()


def generate(seed, arena_doors=(2, 8), braid=5, gate_sector=None):
    rng = np.random.default_rng(seed)
    adj = {k: set() for k in range(NNODES)}
    open_e = set()
    idx = {}
    for k, e in enumerate(EDGES):
        idx[(min(e[0], e[1]), max(e[0], e[1]))] = k
    nb = {k: [] for k in range(1, NNODES)}
    for k, (a, b, kind, i, j) in enumerate(EDGES):
        if a != 0 and b != 0:
            nb[a].append((b, k))
            nb[b].append((a, k))
    # randomised DFS over ring cells, biased toward continuing straight (long corridors)
    start = nid(N, 0)
    seen = {start}
    stack = [(start, None)]
    while stack:
        cur, lastkind = stack[-1]
        cand = [(b, k) for (b, k) in nb[cur] if b not in seen]
        if not cand:
            stack.pop()
            continue
        w = np.array([2.2 if EDGES[k][2] == lastkind else 1.0 for (b, k) in cand])
        pick = cand[rng.choice(len(cand), p=w / w.sum())]
        b, k = pick
        seen.add(b)
        open_e.add(k)
        stack.append((b, EDGES[k][2]))
    # arena doors
    for s in arena_doors:
        open_e.add(idx[(0, nid(1, s))])
    # braid: open a few extra walls to create loops
    closed = [k for k in range(len(EDGES)) if k not in open_e and EDGES[k][1] != 0 and EDGES[k][0] != 0]
    rng.shuffle(closed)
    added = 0
    for k in closed:
        if added >= braid:
            break
        a, b, kind, i, j = EDGES[k]
        if i <= 2:
            continue
        open_e.add(k)
        added += 1
    for k in open_e:
        a, b = EDGES[k][0], EDGES[k][1]
        adj[a].add(b)
        adj[b].add(a)
    # gate in the outer wall
    if gate_sector is None:
        gate_sector = int(rng.integers(NS[-1]))
    return {"adj": adj, "open": open_e, "gate": gate_sector, "seed": seed}


def bfs(adj, src):
    dist = {src: 0}
    par = {src: None}
    order = [src]
    q = deque([src])
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if v not in dist:
                dist[v] = dist[u] + 1
                par[v] = u
                order.append(v)
                q.append(v)
    return dist, par, order


def path_to(par, dst):
    p = []
    while dst is not None:
        p.append(dst)
        dst = par[dst]
    return p[::-1]


def wall_tables(mz):
    """arc[k, j] = 1 if arc wall at ring_r(k) under sector j of ring k (k=1..N+1; k=N+1 outer wall uses ring N sectors)
    rad[i, b] = 1 if radial wall at boundary b of ring i"""
    maxs = max(NS)
    arc = np.zeros((N + 2, maxs), np.int64)
    rad = np.zeros((N + 1, maxs), np.int64)
    for k, (a, b, kind, i, j) in enumerate(EDGES):
        if k in mz["open"]:
            continue
        if kind == 0:
            rad[i, j] = 1
        else:
            arc[i, j] = 1
    for j in range(NS[-1]):
        arc[N + 1, j] = 1
    arc[N + 1, mz["gate"]] = 0
    return arc, rad


def gate_node(mz):
    return nid(N, mz["gate"])


def neighbours_in_order(adj, n):
    return sorted(adj[n])


def find_story(seed_range=range(0, 4000)):
    """search maze seeds for a layout that tells the story:
    Theseus at S (south-west, mid rings), next cell F on the shortest path to the arena (A=0);
    the Minotaur steps out to B (a ring-1 cell through the other door) and then the shortest path
    from F to B goes back through S."""
    best = None
    for seed in seed_range:
        mz = generate(seed)
        adj = mz["adj"]
        g = gate_node(mz)
        dg, pg, _ = bfs(adj, g)
        if len(dg) != NNODES:
            continue
        for S in range(1, NNODES):
            i = NODE_RING[S]
            if i not in (3, 4):
                continue
            x, z = node_pos(S)
            ang = np.degrees(np.arctan2(z, x)) % 360
            if not (200 <= ang <= 250):   # lower-left on screen (z negative = toward camera)
                continue
            dS, pS, _ = bfs(adj, S)
            pA = path_to(pS, 0)
            if len(pA) < 9 or len(pA) > 16:
                continue
            F = pA[1]
            # S should be passed by the gate->S route coming from somewhere other than F
            route_in = path_to(pg, S)
            if len(route_in) < 4 or F in route_in:
                continue
            for B in [nid(1, s) for s in range(NS[0])]:
                if B in pA:
                    continue
                dF, pF, _ = bfs(adj, F)
                pB = path_to(pF, B)
                if len(pB) < 3 or pB[1] != S:
                    continue
                # B must be adjacent to the arena (Minotaur steps out through a door)
                if 0 not in adj[B]:
                    continue
                # the new route should not pass through the arena (it truly re-routes)
                if 0 in pB:
                    continue
                score = abs(len(pA) - 12) + abs(len(pB) - 16) * 0.5 + abs(len(route_in) - 9) * 0.3
                if best is None or score < best[0]:
                    best = (score, seed, S, F, B, len(pA), len(pB), len(route_in))
        if best is not None and best[0] < 2.0:
            break
    return best


if __name__ == "__main__":
    print(find_story())
