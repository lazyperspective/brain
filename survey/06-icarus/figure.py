"""Render the figure's G-buffer (normal, ao, shadow, material, depth) for time t."""
import numpy as np
import rig
import sdf

STEP = 2            # px per ray
RW, RH = rig.W // STEP, rig.H // STEP
KEY = np.array([0.28, 0.72, 0.64]); KEY = KEY / np.linalg.norm(KEY)


def ribbon_arrays(info):
    RB = np.array(info['ribbons'])
    RBB = []
    for R in RB:
        lo = R[:, :3].min(0) - R[:, 9].max() - 0.05
        hi = R[:, :3].max(0) + R[:, 9].max() + 0.05
        RBB.append(np.r_[(lo + hi) / 2, np.linalg.norm(hi - lo) / 2])
    return np.ascontiguousarray(RB), np.array(RBB)


def gbuffer(t):
    P, G, info = rig.build(t)
    RB, RBB = ribbon_arrays(info)
    # screen mask from bounding spheres
    yy, xx = np.mgrid[0:RH, 0:RW]
    X = (xx + 0.5) * STEP; Y = (yy + 0.5) * STEP
    mask = np.zeros((RH, RW), bool)
    zs = []
    for c, r in [(g[2:5], g[5]) for g in G] + [(b[:3], b[3]) for b in RBB]:
        sx = rig.CX + rig.S * c[0]; sy = rig.CY - rig.S * c[1]
        mask |= (X - sx) ** 2 + (Y - sy) ** 2 < (rig.S * r + 3) ** 2
        zs += [c[2] + r, c[2] - r]
    zmax, zmin = max(zs), min(zs)
    lum = np.zeros((RH, RW)); mats = np.zeros((RH, RW), np.int32)
    depth = np.zeros((RH, RW)); nb = np.zeros((RH, RW, 4))
    sdf.render(np.ascontiguousarray(P), np.ascontiguousarray(G), RB, RBB, RW, RH, float(STEP),
               rig.CX, rig.CY, rig.S, zmax, zmin, KEY, mask, lum, mats, depth, nb)
    return dict(shadow=lum.astype(np.float32), mat=mats.astype(np.int8), depth=depth.astype(np.float32),
                nrm=nb[..., :3].astype(np.float32), ao=nb[..., 3].astype(np.float32)), info


def shade(gb, hot=0.0):
    """luminance in [0,1+] from gbuffer: top-down sunlight, cool dark undersides, rim from behind"""
    n = gb['nrm'].astype(np.float64); ao = gb['ao']; sh = gb['shadow']; mat = gb['mat']
    ao = np.clip(1 - (1 - ao) * 2.4, 0, 1)
    hit = mat >= 0
    L = KEY
    ndl = n @ L
    diff = np.clip((ndl + 0.1) / 1.1, 0, 1)
    ndv = np.clip(n[..., 2], 0, 1)
    L2 = np.array([-0.35, 0.55, -0.75]); L2 /= np.linalg.norm(L2)
    rim = np.clip(n @ L2 + 0.25, 0, 1) * (1 - ndv) ** 2.5
    R = 2 * ndl[..., None] * n - L
    spec = np.clip(R[..., 2], 0, 1) ** 18
    alb = np.ones_like(ao)
    alb[mat == 1] = 0.9
    alb[mat == 2] = 0.88
    alb[mat == 4] = 0.62
    alb[mat == 5] = 1.25
    alb[mat == 6] = 0.7
    smin_ = np.where(mat == 1, 0.55, 0.38)
    key = diff * (smin_ + (1 - smin_) * sh)
    bounce = 0.10 * np.clip(-n[..., 1], 0, 1) + 0.05 * ndv     # faint sea bounce from below
    bounce = bounce + 0.14 * ((mat == 2) | (mat == 6)) * ndv   # translucent feathers
    lum = alb * (1.0 * key + bounce) * (0.3 + 0.7 * ao) + 0.5 * rim * (0.5 + 0.5 * ao) + 0.3 * spec * sh
    lum = np.where(hit, lum, 0.0)
    return lum
