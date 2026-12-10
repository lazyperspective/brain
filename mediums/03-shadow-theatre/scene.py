"""The puppets: whale-god with a city in its belly, waves, boat and rower, clouds."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from lib import (Part, cr, resample, normals, ribbon, offset, spiral, arc, rot, fbm)

CARVE = 1.35     # width of a carved (cut-through) line, px


def far_side(curve, side, far=4000):
    """Polygon covering everything on one side ('up','down','right','left') of a curve."""
    c = np.asarray(curve, float)
    if side in ('up', 'down'):
        c = c[np.argsort(c[:, 0])]
        c = np.vstack([[c[0, 0] - far, c[0, 1]], c, [c[-1, 0] + far, c[-1, 1]]])
        y = -far if side == 'up' else far
        return np.vstack([c, [[c[-1, 0], y], [c[0, 0], y]]])
    c = c[np.argsort(c[:, 1])]
    c = np.vstack([[c[0, 0], c[0, 1] - far], c, [c[-1, 0], c[-1, 1] + far]])
    x = far if side == 'right' else -far
    return np.vstack([c, [[x, c[-1, 1]], [x, c[0, 1]]]])


def mand(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = out & m
    return out


def inset_path(P, outline, d, mask):
    """Offset a closed outline inward by d (screen px), sign chosen via the mask."""
    o1 = offset(outline, d)
    o2 = offset(outline, -d)
    def inside(o):
        k = 0
        for x, y in o[::7]:
            i = int((y - P.y0) * P.ss); j = int((x - P.x0) * P.ss)
            if 0 <= i < mask.shape[0] and 0 <= j < mask.shape[1] and mask[i, j]:
                k += 1
        return k
    return o1 if inside(o1) > inside(o2) else o2


def dotted(P, layer, path, step, r, clipmask=None):
    path = resample(path, step)
    if clipmask is None:
        for p in path:
            P.add(layer, 'circle', p, r)
    else:
        with P.clip(layer, clipmask) as d:
            for p in path:
                d('circle', p, r)


def rivet(P, c, r=5.5):
    """A thread-knot pivot: a ring of thicker leather + dark knot."""
    P.add('ink', 'circle', c, r)
    P.add('hole', 'circle', c, r * 0.28, v=0)


# =========================================================================== boat & rower

BOAT_C = (335, 1255)


def build_boat(seed=4):
    rng = np.random.default_rng(seed)
    P = Part('boat', (190, 1140, 480, 1290), ss=4, seed=seed)
    gun = cr([(208, 1214), (226, 1228), (300, 1236), (380, 1233), (436, 1220), (462, 1196)], 10)
    keel = cr([(470, 1194), (452, 1222), (410, 1252), (340, 1266), (270, 1262), (228, 1244), (204, 1212)], 10)
    hull = np.vstack([gun, keel])
    P.add('leather', 'poly', hull)
    # canopy arch of woven matting
    can = cr([(298, 1236), (304, 1208), (330, 1191), (362, 1189), (390, 1204), (398, 1234)], 10)
    P.add('leather', 'poly', can)
    # lantern pole & lantern at the prow
    P.add('leather', 'line', [(450, 1210), (458, 1166), (470, 1160)], 2.2)
    P.add('leather', 'circle', (471, 1176), 7.5, 9.5)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('red', P.from_np(sil))
    band = cr([(206, 1215), (228, 1232), (300, 1241), (380, 1238), (438, 1226), (466, 1198)], 10)
    P.paint('saffron', 'rib', band, 11, 11)
    P.paint('jade', 'poly', can)
    P.merge('ink', P.from_np(sil & (D < 2.2 * P.wob())))
    # diamond lattice in the saffron band
    bp = resample(band[2:-2], 9)
    for p in bp:
        P.add('hole', 'poly', [(p[0], p[1] - 3.2), (p[0] + 2.6, p[1]), (p[0], p[1] + 3.2), (p[0] - 2.6, p[1])])
    # plank lines
    for dd in (16, 23):
        pl = resample(offset(band, dd), 2)
        for s in range(0, len(pl) - 10, 13):
            P.add('hole', 'line', pl[s:s + 10], 1.0)
    # woven canopy lattice
    with P.clip('hole', P.from_np((np.asarray(P.region('poly', can)) > 127) & (D > 3))) as d:
        for x in np.arange(296, 404, 6):
            for y in np.arange(1186, 1240, 6):
                o = 3 if (int((y - 1186) / 6) % 2) else 0
                d('poly', [(x + o, y - 1.6), (x + o + 1.8, y), (x + o, y + 1.6), (x + o - 1.8, y)])
    # lantern glow window
    P.add('hole', 'circle', (471, 1176), 4.2, 6.0)
    P.add('ink', 'line', [(471, 1168), (471, 1185)], 0.9)
    rivet(P, (262, 1230), 3.0)
    P.finalize()
    return P


def build_rower(seed=5):
    P = Part('rower', (225, 1110, 315, 1245), ss=4, seed=seed)
    # robe
    robe = cr([(256, 1166), (250, 1190), (247, 1214), (250, 1232), (280, 1232), (282, 1212), (279, 1188), (275, 1166)], 8, closed=True)
    P.add('leather', 'poly', robe)
    P.add('leather', 'line', [(256, 1230), (254, 1240)], 3)
    P.add('leather', 'line', [(273, 1230), (277, 1240)], 3)
    # head looking up and to the right
    P.add('leather', 'circle', (268, 1156), 8.5, 9.5)
    # hat
    hat = [(240, 1150), (266, 1128), (300, 1141), (298, 1145), (268, 1142), (242, 1154)]
    P.add('leather', 'poly', hat)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask('indigo', P.from_np(sil))
    P.paint('saffron', 'poly', hat)
    P.paint('red', 'poly', [(250, 1206), (282, 1206), (282, 1216), (249, 1216)])
    # face: profile with carved eye and brow
    P.add('hole', 'circle', (273, 1154), 1.1)
    P.add('hole', 'line', [(270, 1150.5), (276, 1150)], 0.7)
    P.merge('ink', P.from_np(sil & (D < 1.6 * P.wob())))
    for y in (1182, 1196):
        P.add('hole', 'line', [(254, y), (278, y + 2)], 0.9)
    for p in [(262, 1222), (270, 1222)]:
        P.add('hole', 'circle', p, 1.4)
    P.add('hole', 'line', [(250, 1149), (288, 1142)], 0.9)
    P.finalize()
    return P


ROWER_SHOULDER = (270, 1172)
OARLOCK = (222, 1232)


def build_arm(seed=6):
    P = Part('arm', (240, 1155, 320, 1210), ss=4, seed=seed)
    arm = cr([ROWER_SHOULDER, (284, 1183), (300, 1188)], 8)
    P.add('leather', 'rib', arm, 7.0, 4.5)
    P.add('leather', 'circle', (301, 1187), 3.6)
    P.add('leather', 'circle', ROWER_SHOULDER, 5)
    P.paint_mask('indigo', P.L('leather'))
    P.paint('saffron', 'circle', (301, 1187), 3.6)
    P.add('hole', 'line', arm[2:-3], 0.9)
    rivet(P, ROWER_SHOULDER, 2.6)
    P.finalize()
    return P


def build_oar(seed=7):
    P = Part('oar', (90, 1160, 320, 1330), ss=4, seed=seed)
    hand = np.array([300, 1188.0]); lock = np.array(OARLOCK, float)
    d = (lock - hand) / np.linalg.norm(lock - hand)
    blade_end = hand + d * 205
    P.add('leather', 'line', [hand - d * 6, hand + d * 150], 3.0)
    blade = ribbon(resample([hand + d * 135, blade_end], 2), 4, 13)
    P.add('leather', 'poly', blade)
    P.paint_mask('saffron', P.L('leather'))
    P.add('ink', 'line', [hand - d * 6, hand + d * 135], 1.4)
    P.add('hole', 'line', resample([hand + d * 150, blade_end - d * 8], 2), 1.1)
    P.finalize()
    return P


# =========================================================================== clouds

def build_cloud(name, c, scale, seed, color='saffron', flip=False):
    rng = np.random.default_rng(seed)
    c = np.array(c, float)
    sgn = -1 if flip else 1
    P = Part(name, (c[0] - 220 * scale, c[1] - 120 * scale, c[0] + 220 * scale, c[1] + 120 * scale), ss=3, seed=seed)
    heads = [((0, 0), 40), ((52, -18), 31), ((-48, 12), 30), ((22, 30), 24)]
    for (dx, dy), r in heads:
        P.add('leather', 'circle', c + np.array([sgn * dx, dy]) * scale, r * scale)
    tail = cr([c + np.array([sgn * -40, 30]) * scale, c + np.array([sgn * -110, 52]) * scale,
               c + np.array([sgn * -170, 40]) * scale, c + np.array([sgn * -200, 14]) * scale], 12)
    P.add('leather', 'rib', tail, 30 * scale, 4 * scale)
    sil = P.np('leather'); D = P.dist_inside()
    P.paint_mask(color, P.from_np(sil))
    P.merge('ink', P.from_np(sil & (D < 3.5 * P.wob())))
    clipm = P.from_np(sil & (D > 5))
    with P.clip('hole', clipm) as d:
        for (dx, dy), r in heads:
            cc = c + np.array([sgn * dx, dy]) * scale
            a0 = rng.uniform(0, 360)
            d('line', spiral(cc, r * scale * 0.78, 2, a0, a0 + sgn * 660, 120), CARVE)
            d('line', spiral(cc, r * scale * 0.62, 2, a0 + sgn * 40, a0 + sgn * 600, 110), CARVE * 0.9)
        tp = resample(tail, 7)
        for p in tp[2:-2]:
            d('circle', p, 1.7)
    for (dx, dy), r in heads[:2]:
        cc = c + np.array([sgn * dx, dy]) * scale
        P.paint('red', 'circle', cc, r * scale * 0.22)
    P.finalize()
    return P
