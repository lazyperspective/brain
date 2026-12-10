"""Procedural galloping horse silhouette (profile, facing +x), drawn with PIL.

Local units: body length ~1, ground y=0, y up. draw_horse() rasterises into an 'L' image.
"""
import math
import numpy as np
from PIL import Image, ImageDraw


def _leg_angles(u, front):
    """u: local leg phase [0,1). returns (upper angle, flex) in radians.
    angle from vertical, + = forward."""
    a_fwd, a_back = (0.55, -0.55) if front else (0.55, -0.75)
    st = 0.32
    if u < st:
        s = u / st
        ang = a_fwd + (a_back - a_fwd) * s
        flex = 0.12
    else:
        s = (u - st) / (1 - st)
        ang = a_back + (a_fwd - a_back) * (0.5 - 0.5 * math.cos(math.pi * s))
        flex = (1.75 if front else 1.25) * math.sin(math.pi * min(1.0, s * 1.15)) ** 1.3
        # front legs reach forward straight just before landing
        if front and s > 0.75:
            flex *= max(0.0, 1 - (s - 0.75) * 3)
    return ang, flex


def horse_parts(phase, seed=0):
    """returns lists of capsules (x0,y0,x1,y1,r0,r1,weight) and ellipses."""
    caps = []
    ells = []
    bob = 0.05 * math.sin(2 * math.pi * (phase - 0.55))
    pitch = 0.06 * math.sin(2 * math.pi * (phase - 0.3))
    cp, sp = math.cos(pitch), math.sin(pitch)

    def R(x, y):  # body rotation about torso centre, plus bob
        x0, y0 = x, y - 0.74
        return (x0 * cp - y0 * sp, 0.74 + x0 * sp + y0 * cp + bob)

    # torso ellipses (as many overlapping circles to allow rotation)
    for t in np.linspace(-0.42, 0.40, 9):
        r = 0.19 + 0.03 * math.cos(t * 3.0)
        y = 0.75 + 0.02 * math.sin(t * 5)
        x, y = R(t, y)
        ells.append((x, y, r * 1.0, r * 0.98, 1.0))
    x, y = R(0.34, 0.72)
    ells.append((x, y, 0.20, 0.22, 1.0))       # chest
    x, y = R(-0.36, 0.80)
    ells.append((x, y, 0.21, 0.21, 1.0))       # croup
    # neck + head (neck stretched forward in the gallop, nodding with the stride)
    nod = 0.05 * math.sin(2 * math.pi * (phase - 0.1))
    wx, wy = R(0.24, 0.90)
    px, py = R(0.68, 1.10 + nod)
    caps.append((wx, wy, px, py, 0.19, 0.085, 1.0))
    cx, cy = R(0.42, 0.72)
    caps.append((cx, cy, px + 0.02, py - 0.10, 0.17, 0.075, 1.0))
    mx, my = R(0.92, 0.88 + nod * 0.6)
    caps.append((px, py, mx, my, 0.085, 0.052, 1.0))   # head
    caps.append((px + 0.05, py - 0.05, mx - 0.05, my - 0.01, 0.07, 0.05, 1.0))
    # ears
    caps.append((px - 0.01, py + 0.05, px - 0.06, py + 0.17, 0.025, 0.008, 1.0))
    caps.append((px + 0.03, py + 0.05, px + 0.0, py + 0.16, 0.022, 0.007, 0.8))
    # legs
    legs = [  # name, front, phase offset, near
        (True, 0.30, False), (True, 0.38, True),
        (False, 0.00, False), (False, 0.08, True)]
    for front, off, near in legs:
        u = (phase - off) % 1.0
        ang, flex = _leg_angles(u, front)
        w = 1.0 if near else 0.55
        if front:
            sx, sy = R(0.36 + (0.02 if near else -0.03), 0.62)
            l1, l2 = 0.34, 0.36
            kx, ky = sx + l1 * math.sin(ang), sy - l1 * math.cos(ang)
            a2 = ang - flex
            hx, hy = kx + l2 * math.sin(a2), ky - l2 * math.cos(a2)
            caps.append((sx, sy + 0.08, kx, ky, 0.11, 0.055, w))
            caps.append((kx, ky, hx, hy, 0.048, 0.04, w))
            caps.append((hx, hy, hx + 0.05 * math.sin(a2 + 1.2), hy - 0.02, 0.04, 0.03, w))
        else:
            sx, sy = R(-0.30 + (0.02 if near else -0.03), 0.62)
            l1, l2, l3 = 0.26, 0.28, 0.30
            kx, ky = sx + l1 * math.sin(ang + 0.35), sy - l1 * math.cos(ang + 0.35)   # stifle
            a2 = ang - 0.55 - 0.3 * flex
            hx, hy = kx + l2 * math.sin(a2), ky - l2 * math.cos(a2)                   # hock
            a3 = ang + 0.1 + flex
            fx, fy = hx + l3 * math.sin(a3), hy - l3 * math.cos(a3)
            caps.append((sx, sy + 0.10, kx, ky, 0.18, 0.10, w))
            caps.append((kx, ky, hx, hy, 0.095, 0.05, w))
            caps.append((hx, hy, fx, fy, 0.045, 0.038, w))
    return caps, ells, (R, phase, px, py, wx, wy)


def draw_horse(img, ox, oy, scale, phase, seed=0, flip=False, mane=True):
    """draw onto PIL 'L' image at origin (ox,oy) = ground point under body centre."""
    d = ImageDraw.Draw(img)
    caps, ells, (R, ph, px, py, wx, wy) = horse_parts(phase, seed)
    sgn = -1 if flip else 1

    def S(x, y):
        return ox + sgn * x * scale, oy - y * scale

    def capsule(x0, y0, x1, y1, r0, r1, wgt):
        v = int(255 * wgt)
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) * scale / 3) + 2)
        for i in range(n):
            t = i / (n - 1)
            x, y = S(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            r = (r0 + (r1 - r0) * t) * scale
            d.ellipse([x - r, y - r, x + r, y + r], fill=v)

    # far legs first (dimmer), then body, then near legs
    farc = [c for c in caps if c[6] < 0.9]
    nearc = [c for c in caps if c[6] >= 0.9]
    for c in farc:
        capsule(*c)
    for (x, y, rx, ry, w) in ells:
        X, Y = S(x, y)
        d.ellipse([X - rx * scale, Y - ry * scale, X + rx * scale, Y + ry * scale], fill=255)
    for c in nearc:
        capsule(*c)
    rng = np.random.default_rng(seed)
    if mane:
        # mane: strands streaming back from the crest
        for k in range(12):
            t = k / 11
            bx = wx + (px - wx) * t
            by = wy + (py - wy) * t + 0.10 - 0.03 * t
            L = 0.10 + 0.10 * rng.random() + 0.08 * (1 - t)
            wav = 0.05 * math.sin(2 * math.pi * (ph * 2 + k * 0.23))
            mx0, my0 = bx - L * 0.5, by + 0.03 + wav * 0.5
            capsule(bx, by, mx0, my0, 0.05, 0.035, 1.0)
            capsule(mx0, my0, bx - L, by - 0.02 + wav, 0.035, 0.008, 1.0)
        # tail: a few flowing strands
        tx, ty = R(-0.55, 0.88)
        for k in range(6):
            pts = []
            x, y = tx, ty
            for s in range(8):
                ang = 2.6 + 0.5 * k / 6 + 0.11 * s + 0.2 * math.sin(2 * math.pi * (ph * 2 - s * 0.12) + k)
                x += 0.07 * math.cos(ang)
                y += 0.07 * math.sin(ang)
                pts.append((x, y))
            px0, py0 = tx, ty
            for s, (x, y) in enumerate(pts):
                r0 = 0.055 * (1 - s / 9) + 0.006
                capsule(px0, py0, x, y, r0, r0 * 0.85, 1.0)
                px0, py0 = x, y


if __name__ == "__main__":
    im = Image.new("L", (1600, 800), 0)
    for i in range(8):
        draw_horse(im, 200 + (i % 4) * 400, 350 + (i // 4) * 400, 170, i / 8, seed=i)
    im.save("work/horse_sheet.png")
