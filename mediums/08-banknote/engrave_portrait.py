"""Turn the ray-marched head maps into engraved-line coverage (static)."""
import math
import numpy as np
from scipy import ndimage as ndi
from fields import *
import portrait as P

# near-eye (image right) eyeball centre / gaze, local coords
EYE_C = np.array([0.27, 0.035, 0.49])


def load_maps():
    d = np.load('work/portrait.npz')
    m = d['m']; box = d['box']
    px0, px1, py0, py1 = [int(v) for v in box]
    if SS != 1:
        m = ndi.zoom(m, (SS, SS, 1), order=1)
    return m, (px0, px1, py0, py1)


def local_to_screen(p):
    """local head coords -> final px (orthographic)"""
    cy, sy = math.cos(P.YAW), math.sin(P.YAW)
    cp, sp = math.cos(P.PITCH), math.sin(P.PITCH)
    cr, sr = math.cos(P.ROLL), math.sin(P.ROLL)
    x, y, z = p
    # pitch
    y1 = cp * y - sp * z; z1 = sp * y + cp * z; x1 = x
    # yaw
    x2 = cy * x1 + sy * z1; z2 = -sy * x1 + cy * z1; y2 = y1
    # roll
    x3 = cr * x2 - sr * y2; y3 = sr * x2 + cr * y2
    return P.HX + x3 * P.SCALE, P.HY - y3 * P.SCALE, z2


def gaze_local():
    # camera direction (0,0,1) in local coords, slightly turned toward image-left
    cy, sy = math.cos(P.YAW), math.sin(P.YAW)
    cp, sp = math.cos(P.PITCH), math.sin(P.PITCH)
    v = np.array([sy * 0.0 - sy, 0.0, cy])  # inverse yaw of (0,0,1)
    v = np.array([-sy, 0.0, cy])
    v = np.array([v[0], cp * v[1] + sp * v[2], -sp * v[1] + cp * v[2]])
    v += np.array([-0.10, 0.02, 0.0])
    return v / np.linalg.norm(v)


def build():
    m, (px0, px1, py0, py1) = load_maps()
    hit = m[..., 0]
    dif = m[..., 1]; ao = m[..., 2]; sh = m[..., 3]
    lx, ly, lz = m[..., 4], m[..., 5], m[..., 6]
    mat = np.rint(m[..., 10])
    hgt, wdt = hit.shape
    X, Y = grid(px0, px1, py0, py1)
    del m

    # ---- hair / skin split (local coords)
    ax = np.abs(lx)
    hl = 0.57 - 1.35 * np.maximum(ax - 0.30, 0) ** 1.3
    hair_front = smooth(-0.015, 0.03, ly - hl)
    hair_back = smooth(-0.02, 0.06, 0.02 - lz) * smooth(-0.45, -0.25, ly)
    hair_side = smooth(0.50, 0.58, ax) * smooth(-0.30, -0.15, ly) * smooth(-0.1, 0.25, 0.42 - lz + 0.3 * ly)
    hairm = np.clip(hair_front + hair_back + hair_side, 0, 1) * hit
    hairm *= (mat == 0)
    skin = hit * (1 - hairm)

    # ---- tone
    lit = np.clip(dif * 0.85 + 0.15, 0, 1) * (0.35 + 0.65 * sh)
    val = lit * (0.45 + 0.55 * np.clip(ao, 0, 1))
    T = np.clip((1 - val - 0.10) / 0.82, 0, 1)
    T = T ** 1.05
    # lips a touch darker, brows
    lipm = np.exp(-((lx / 0.17) ** 2 + ((ly + 0.535) / 0.06) ** 2)) * (lz > 0.55)
    T = np.clip(T + 0.18 * lipm, 0, 1)
    bx = ax - 0.27
    bcurve = 0.19 + 0.05 * (1 - (bx / 0.18) ** 2)
    browm = np.exp(-(bx / 0.15) ** 4) * np.exp(-((ly - bcurve) / 0.022) ** 2) * (lz > 0.35)
    # eyeball: light, with shaded top under lid
    eyeball = (mat == 1).astype(F32)
    lids = (mat == 2).astype(F32)
    T = np.where(mat == 1, np.clip(0.12 + 0.55 * (1 - np.clip(sh, 0, 1)) + 0.4 * (1 - ao), 0, 1), T)
    # fade at bottom (vignette) and at neck
    sy_fade = smooth(1330, 1180, Y)
    T *= sy_fade

    # ---- line families (slicing planes through local head coords)
    k = 78.0
    f1 = k * (0.97 * ly + 0.20 * lz + 0.12 * lx) + 0.03 * np.sin(lx * 40)
    f2 = k * (0.78 * lx - 0.50 * ly + 0.25 * lz)
    f3 = k * (0.70 * lx + 0.66 * ly - 0.1 * lz)
    g1 = gradmag(f1); g2 = gradmag(f2); g3 = gradmag(f3)
    valid = (hit > 0.5) & (ndi.minimum_filter(hit, 3) > 0.5)
    sp1 = 1 / g1
    w1 = sp1 * np.clip(0.04 + 0.62 * T, 0, 0.66)
    c1 = line_cov(f1, w1, g1, minsp=1.6)
    # break light lines into dashes/dots (engraver's flick work)
    dash = 0.5 + 0.5 * np.cos(2 * np.pi * f2 * 1.0)
    duty = np.clip((T - 0.03) / 0.30, 0, 1)
    c1 *= np.clip((dash - (1 - duty) * 0.95) * 4 + duty * 0.2, 0, 1) * 0.85 + 0.15 * (T > 0.32)
    c1 = np.where(T > 0.32, line_cov(f1, w1, g1, minsp=1.6), c1)
    w2 = (1 / g2) * np.clip((T - 0.38) * 0.85, 0, 0.5)
    c2 = line_cov(f2, w2, g2, minsp=1.6)
    w3 = (1 / g3) * np.clip((T - 0.70) * 0.9, 0, 0.38)
    c3 = line_cov(f3, w3, g3, minsp=1.6)
    # interstitial dots in mid tones
    du = f1 - np.rint(f1 - 0.5) - 0.5
    dv = f2 * 1.0 - np.rint(f2 * 1.0 - 0.5) - 0.5
    rr = np.hypot(du * sp1, dv / g2)
    dotr = np.clip((T - 0.18) * 1.6, 0, 0.5) * sp1 * 0.45
    dots = np.clip((dotr - rr) * SS + 0.5, 0, 1) * (T < 0.62)
    face = over(over(over(c1, c2), c3), dots)
    face *= valid * skin
    # brows: fine short strokes
    fb = 120 * (lx * 0.95 - ly * 0.3) + 6 * np.sin(ly * 200)
    gb = gradmag(fb)
    brow = line_cov(fb, 0.9, gb, minsp=1.4) * smooth(0.15, 0.6, browm) * skin
    face = over(face, brow * 0.9)
    # lid crease & lash line: darken where lids meet eyeball
    lash = ndi.maximum_filter(eyeball, 3) * lids
    face = over(face, np.clip(lash * 1.0, 0, 1))
    # nostril and mouth slit accents from ao
    acc = np.clip((0.55 - ao) * 3.0, 0, 1) * skin * (lz > 0.6)
    face = over(face, acc * 0.8)

    # iris parameterisation for the animated rosette eye
    g = gaze_local()
    ec = EYE_C
    vx, vy, vz = lx - ec[0], ly - ec[1], lz - ec[2]
    vn = np.sqrt(vx * vx + vy * vy + vz * vz) + 1e-9
    cosang = (vx * g[0] + vy * g[1] + vz * g[2]) / vn
    rho = np.arccos(np.clip(cosang, -1, 1))
    # azimuth around gaze axis
    up = np.array([0.0, 1.0, 0.0]); e1 = np.cross(up, g); e1 /= np.linalg.norm(e1); e2 = np.cross(g, e1)
    az = np.arctan2(vx * e2[0] + vy * e2[1] + vz * e2[2], vx * e1[0] + vy * e1[1] + vz * e1[2])
    near_eye = (mat == 1) & (lx > 0)
    out = dict(box=(px0, px1, py0, py1), face=face.astype(F32), hairm=hairm.astype(F32),
               skin=skin.astype(F32), hit=hit.astype(F32), dif=dif.astype(F32),
               sh=sh.astype(F32), eyeball=eyeball, rho=rho.astype(F32), az=az.astype(F32),
               near_eye=near_eye.astype(F32), T=T.astype(F32))
    return out


if __name__ == '__main__':
    from PIL import Image
    o = build()
    img = 1 - o['face']
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save('work/face_engr.png')
    pc = local_to_screen(EYE_C + 0.135 * gaze_local())
    print('pupil screen', pc)
