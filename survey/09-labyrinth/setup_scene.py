"""Scene constants, camera helpers, story timeline -> per-frame scene state."""
import numpy as np
import maze as MZ
import figures as FG

SEED, S_NODE, F_NODE, B_NODE = 1363, 39, 38, 9
MAZE = MZ.generate(SEED)
ARC, RAD = MZ.wall_tables(MAZE)
NS_ARR = np.array(MZ.NS, np.int64)
HW = 1.75          # wall height
THICK = 0.25
RPLAT = MZ.R0 + MZ.N * MZ.W + 0.42
FIG_SCALE = 0.36   # metres -> units (1 unit = 4 m)
ALTAR = (0.0, 0.0)
G = np.array([MZ.R0, MZ.W, THICK, HW, RPLAT, ALTAR[0], ALTAR[1], 60.0])

T_LOOP = 8.0
FPS = 30
NF = 240

# ------------------------------------------------------------------ geometry of the story
R3 = MZ.ring_r(3) + 0.5 * MZ.W        # Theseus' corridor radius
TH_S = np.radians((14 + 0.5) / 24 * 360)
TH_F = np.radians((13 + 0.5) / 24 * 360)
TH_P1 = TH_S - 0.72 * (TH_S - TH_F) * 1.0  # how far forward he gets


def theseus_at(theta):
    return np.array([R3 * np.cos(theta), 0.0, R3 * np.sin(theta)])


def lookat(pos, target, fovx_deg, shift=(0.0, 0.0), up=(0, 1, 0)):
    pos = np.asarray(pos, float); target = np.asarray(target, float)
    f = target - pos; f /= np.linalg.norm(f)
    r = np.cross(f, np.asarray(up, float))
    if np.linalg.norm(r) < 1e-6:
        r = np.array([1.0, 0, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    # right vector: we want screen-right = +r;  cross(f, up) for f pointing down-north gives -x... fix sign below
    cam = np.zeros(15)
    cam[0:3] = pos; cam[3:6] = f; cam[6:9] = r; cam[9:12] = u
    cam[12] = np.tan(np.radians(fovx_deg) / 2)
    cam[13:15] = shift
    return cam


def project(cam, pts, Wd, Ht):
    """world points (n,3) -> pixel coords (n,2) in a Wd x Ht image, plus depth along ray"""
    pts = np.atleast_2d(pts)
    d = pts - cam[0:3]
    zf = d @ cam[3:6]
    xr = d @ cam[6:9]
    yu = d @ cam[9:12]
    u = xr / zf
    v = yu / zf
    aspect = Ht / Wd
    sx = ((u - cam[13]) / cam[12] + 1) * 0.5 * Wd
    sy = (1 - (v - cam[14]) / (cam[12] * aspect)) * 0.5 * Ht
    dist = np.linalg.norm(d, axis=1)
    return np.stack([sx, sy], 1), dist, zf


def fig_row(origin, heading, scale, prims_start, prims_end, bc_local, br_local):
    ch, sh = np.cos(heading), np.sin(heading)
    # local -> world: wx = ch*lx + sh*lz ; wz = -sh*lx + ch*lz
    lx, ly, lz = bc_local
    bc = np.array([origin[0] + scale * (ch * lx + sh * lz), origin[1] + scale * ly,
                   origin[2] + scale * (-sh * lx + ch * lz)])
    return np.array([origin[0], origin[1], origin[2], ch, sh, scale, bc[0], bc[1], bc[2], br_local * scale,
                     prims_start, prims_end])


def local_to_world(p, origin, heading, scale):
    ch, sh = np.cos(heading), np.sin(heading)
    lx, ly, lz = p
    return np.array([origin[0] + scale * (ch * lx + sh * lz), origin[1] + scale * ly,
                     origin[2] + scale * (-sh * lx + ch * lz)])
