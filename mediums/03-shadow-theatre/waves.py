"""Stylised curling sea, cut as long scenery pieces of leather."""
import numpy as np
from lib import Part, cr, resample, normals, ribbon, offset, spiral, arc
from scene import far_side, CARVE

# one crest in normalised units: u across (units of spacing), v down (units of height), hook curls right
CREST = [(-0.50, 1.00), (-0.38, 0.92), (-0.25, 0.70), (-0.15, 0.40), (-0.06, 0.15), (0.05, 0.02), (0.16, 0.00),
         (0.25, 0.08), (0.30, 0.22), (0.30, 0.38), (0.25, 0.50), (0.17, 0.55), (0.115, 0.50), (0.125, 0.43),
         (0.165, 0.40), (0.18, 0.33), (0.15, 0.25), (0.09, 0.23), (0.035, 0.30), (0.02, 0.45), (0.05, 0.62),
         (0.15, 0.80), (0.30, 0.93), (0.42, 0.985)]


def build_wave(name, top, bottom, spacing, h, seed, main, alt, phase=0.0, foam='hide'):
    rng = np.random.default_rng(seed)
    P = Part(name, (-200, top - 30, 1280, bottom + 10), ss=3, seed=seed)
    xs = np.arange(-170 + phase, 1290, spacing)
    edge = []
    crests = []
    for xc in xs:
        hh = h * rng.uniform(0.85, 1.12)
        sp = spacing * rng.uniform(0.95, 1.05)
        for u, v in CREST:
            edge.append((xc + u * sp, top + (1 - hh / h) * h * 0.5 + v * hh))
        crests.append((xc, sp, hh, top + (1 - hh / h) * h * 0.5))
    edge = np.array(edge)
    edge = cr(edge, 6)
    body = np.vstack([edge, [(edge[-1, 0], bottom + 10), (edge[0, 0], bottom + 10)]])
    P.add('leather', 'poly', body)
    # foam: a fringe of small curls flung off the front of each hook
    tongues = []
    for xc, sp, hh, ty in crests:
        hc = np.array([xc + 0.17 * sp, ty + 0.27 * hh])
        for k, (u, v) in enumerate([(0.22, 0.03), (0.285, 0.13), (0.31, 0.27), (0.29, 0.41)]):
            base = np.array([xc + u * sp, ty + v * hh])
            n = base - hc; n /= np.linalg.norm(n)
            r = sp * (0.030 + 0.006 * (k % 2))
            c = base + n * r * 1.15
            a0 = np.degrees(np.arctan2(-n[1], -n[0]))
            sgn = 1
            path = spiral(c, r, r * 0.25, a0, a0 + sgn * 330, 40)
            path = np.vstack([base - n * 3, path])
            tongues.append((path, r))
            P.add('leather', 'rib', path, r * 0.75, r * 0.2)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask(main, P.from_np(sil))
    lowpoly = far_side([(-300, top + h * 1.45), (1400, top + h * 1.45)], 'down')
    P.paint_mask(alt, P.from_np(sil & (np.asarray(P.region('poly', lowpoly)) > 127)))
    # foam: undyed hide (glows amber) or a dye
    for path, r in tongues:
        if foam == 'hide':
            for c in ('red', 'saffron', 'jade', 'indigo'):
                P.add(c, 'rib', path, r * 0.75 + 1.5, r * 0.2 + 1, v=0)
        else:
            P.paint(foam, 'rib', path, r * 0.75 + 1.5, r * 0.2 + 1)
    P.merge('ink', P.from_np(sil & (D < 2.8)))
    # carved detail inside each hook: spiral + eye
    for xc, sp, hh, ty in crests:
        c = np.array([xc + 0.17 * sp, ty + 0.15 * hh])
        P.add('hole', 'line', spiral(c, 0.085 * sp, 0.01 * sp, 140, 520, 60), CARVE)
        for u, v in [(-0.02, 0.10), (-0.07, 0.24)]:
            P.add('hole', 'circle', (xc + u * sp, ty + v * hh), 1.7)
    # flowing water lines: offsets of the smooth swell under the hooks
    swell = []
    for xc, sp, hh, ty in crests:
        swell += [(xc - 0.5 * sp, ty + hh), (xc - 0.2 * sp, ty + 0.55 * hh), (xc + 0.05 * sp, ty + 0.45 * hh), (xc + 0.3 * sp, ty + 0.85 * hh)]
    swell = cr(swell, 8)
    clipm = P.from_np(sil & (D > 6))
    with P.clip('hole', clipm) as d:
        k = 0
        for dd in np.arange(18, (bottom - top) + 40, 13.0):
            ln = resample(offset(swell, dd if normals(swell)[len(swell) // 2][1] > 0 else -dd), 2)
            ph = int(rng.integers(0, 30))
            dash = 26 if k % 2 == 0 else 18
            for s in range(ph, len(ln) - dash, dash + 6):
                d('line', ln[s:s + dash], CARVE)
            if k % 3 == 1:
                for s in range(ph + 10, len(ln), 37):
                    d('circle', ln[s] + (0, 5), 1.5)
            k += 1
    P.finalize()
    return P
