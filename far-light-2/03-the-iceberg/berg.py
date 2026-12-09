"""Static ray-marched layers for 03-the-iceberg.

Renders (once) the iceberg + fog background as seen by the camera, and the
mirror-reflected view for every water pixel. Output is linear scene radiance.
Units are metres. Camera at (0, CAM_H, 0) looking +z, rising-front lens shift.
"""
import math
import numpy as np
import numba as nb
from numba import njit, prange

W, H = 1080, 1920
F = 2600.0          # focal length in px at full res
HORIZON = 1130.0    # horizon row at full res
CAM_H = 2.6
BERG_Z = 430.0

# light: low morning sun through fog, from the left and slightly behind camera
SUN = np.array([-0.86, 0.34, -0.22])
SUN = SUN / np.linalg.norm(SUN)


# ----------------------------------------------------------------- noise
@njit(cache=True, inline='always')
def hash3(i, j, k):
    h = (i * 374761393 + j * 668265263 + k * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF) / 16777215.0


@njit(cache=True, inline='always')
def fade(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


@njit(cache=True)
def vnoise3(x, y, z):
    xi = math.floor(x); yi = math.floor(y); zi = math.floor(z)
    xf = x - xi; yf = y - yi; zf = z - zi
    i = int(xi); j = int(yi); k = int(zi)
    u = fade(xf); v = fade(yf); w = fade(zf)
    a = hash3(i, j, k); b = hash3(i + 1, j, k)
    c = hash3(i, j + 1, k); d = hash3(i + 1, j + 1, k)
    e = hash3(i, j, k + 1); f = hash3(i + 1, j, k + 1)
    g = hash3(i, j + 1, k + 1); h = hash3(i + 1, j + 1, k + 1)
    x1 = a + (b - a) * u; x2 = c + (d - c) * u
    x3 = e + (f - e) * u; x4 = g + (h - g) * u
    y1 = x1 + (x2 - x1) * v; y2 = x3 + (x4 - x3) * v
    return (y1 + (y2 - y1) * w) * 2.0 - 1.0


@njit(cache=True)
def fbm3(x, y, z, octaves):
    s = 0.0; a = 0.5; fr = 1.0
    for o in range(octaves):
        s += a * vnoise3(x * fr + o * 17.3, y * fr - o * 9.1, z * fr + o * 5.7)
        a *= 0.5; fr *= 2.03
    return s


@njit(cache=True)
def worley_f2f1(x, z):
    """2-D cellular F2-F1 in the xz plane (vertical flutes when extruded)."""
    xi = math.floor(x); zi = math.floor(z)
    f1 = 1e9; f2 = 1e9
    for dx in range(-1, 2):
        for dz in range(-1, 2):
            cx = int(xi) + dx; cz = int(zi) + dz
            px = cx + 0.15 + 0.7 * hash3(cx, cz, 7)
            pz = cz + 0.15 + 0.7 * hash3(cx, cz, 11)
            d = math.sqrt((x - px) ** 2 + (z - pz) ** 2)
            if d < f1:
                f2 = f1; f1 = d
            elif d < f2:
                f2 = d
    return f2 - f1


@njit(cache=True, inline='always')
def smax(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return max(a, b) + h * h * k * 0.25


@njit(cache=True, inline='always')
def smin(a, b, k):
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


# ----------------------------------------------------------------- iceberg
@njit(cache=True)
def profile(x):
    """Silhouette height of the main berg along x (metres)."""
    h = -40.0
    # massive left tower with a broken crown
    h = smax(h, 114.0 - 0.75 * max(abs(x + 36.0) - 12.0, 0.0) ** 1.3, 10.0)
    # lower, leaning right tower
    h = smax(h, 92.0 - 1.3 * max(abs(x - 31.0) - 6.0, 0.0) ** 1.25, 8.0)
    # saddle over the arch
    h = smax(h, 90.0 - 0.02 * (x + 2.0) ** 2, 12.0)
    # long low shelf running out to the left, stepped
    h = smax(h, 52.0 - 0.5 * max(abs(x + 92.0) - 30.0, 0.0), 10.0)
    h = smax(h, 34.0 - 0.35 * max(abs(x + 150.0) - 30.0, 0.0), 8.0)
    # right foot descending into the sea
    h = smax(h, 36.0 - 0.8 * max(abs(x - 60.0) - 6.0, 0.0), 6.0)
    # crown pinnacles
    h = smax(h, 124.0 - 2.1 * abs(x + 41.0), 4.0)
    h = smax(h, 118.0 - 3.2 * abs(x + 28.5), 3.0)
    h = smax(h, 99.0 - 2.6 * abs(x - 34.0), 4.0)
    h = smax(h, 84.0 - 3.5 * abs(x - 11.0), 3.0)
    h += 5.0 * fbm3(x * 0.05, 3.1, 0.0, 4)
    return h


@njit(cache=True)
def arch2d(x, y):
    """Signed distance to a slightly irregular pointed (gothic) arch opening."""
    w = 20.5 + 0.03 * y
    ys = 30.0
    R = 1.55 * w
    # irregular edge
    n = 2.6 * fbm3(x * 0.07, y * 0.07, 1.7, 3)
    if y < ys:
        d = abs(x) - w
    else:
        c1 = math.sqrt((x - (w - R)) ** 2 + (y - ys) ** 2) - R
        c2 = math.sqrt((x + (w - R)) ** 2 + (y - ys) ** 2) - R
        d = max(c1, c2)
    d = max(d, -(y + 6.0))
    return d + n


@njit(cache=True)
def berg_sdf(px, py, pz):
    x = px; y = py; z = pz - BERG_Z
    # gentle irregular plan: thickness and centre offset vary with x
    # faceted plan: left wing turned toward the sun, right wing turned away
    zc = 6.0 * fbm3(x * 0.012, 0.0, 2.0, 2) + 0.28 * max(-x - 20.0, 0.0) - 0.0 * x
    zc += -0.30 * max(x - 15.0, 0.0) + 0.012 * max(x - 15.0, 0.0) ** 2
    zc -= 0.18 * max(-x - 70.0, 0.0)
    th = 34.0 + 8.0 * fbm3(x * 0.02, 1.0, 5.0, 2) + 0.06 * (60.0 - y)
    dz = abs(z - zc) - th
    # rounded shoulders: the top falls away near front/back faces
    shoulder = max(0.0, (abs(z - zc) - (th - 14.0)))
    top = profile(x) - 0.05 * shoulder * shoulder
    dtop = (y - top) * 0.6
    d = smax(dtop, dz, 6.0)
    # large-scale lumpy deformation
    d += 3.0 * fbm3(x * 0.03, y * 0.03, z * 0.03, 3)
    # vertical flutes: cellular ridges in the xz plane, slightly wandering
    wx = x + 3.0 * fbm3(x * 0.02, y * 0.035, z * 0.02, 2)
    wz = z + 3.0 * fbm3(x * 0.02 + 4.0, y * 0.035, z * 0.02, 2)
    fl0 = worley_f2f1(wx / 13.0 + 1.1, wz / 13.0)
    fl1 = worley_f2f1(wx / 4.6, wz / 4.6)
    fl2 = worley_f2f1(wx / 1.5 + 3.3, wz / 1.5)
    ftop = 3.0 + 9.0 * (0.5 + 0.5 * fbm3(x * 0.11, 0.5, z * 0.11, 2))
    fade_top = min(1.0, max(0.0, (top - ftop - y) / 26.0))
    fade_top = fade_top * fade_top * (3.0 - 2.0 * fade_top)
    an = fbm3(x * 0.018 + 7.0, y * 0.028, z * 0.018, 3)
    an = min(1.0, max(0.0, (an + 0.15) / 0.4))
    amp = 0.15 + 1.5 * an * an * (3.0 - 2.0 * an)
    d += fade_top * ((0.5 + 0.9 * an) * (1.0 - math.exp(-fl0 * 2.0)) + amp * 1.1 * (1.0 - math.exp(-fl1 * 2.2)) + 0.25 * (1.0 - math.exp(-fl2 * 2.5)))
    # fractured, faceted surface: ridged noise creases + fine roughness
    rn = 1.0 - abs(fbm3(x * 0.09 + 1.3, y * 0.07, z * 0.09, 3)) * 2.0
    d += 0.9 * rn * rn - 0.45
    d += 0.35 * fbm3(x * 0.35, y * 0.25, z * 0.35, 2)
    # faint horizontal strata
    d += 0.12 * math.sin(y * 0.7 + 3.0 * fbm3(x * 0.04, y * 0.05, z * 0.04, 2))
    # wave-cut notch at the waterline
    d += 2.2 * math.exp(-((y - 0.6) / 1.6) ** 2)
    # the arch: tunnel through the berg, axis slightly skewed
    xa = x + 2.0 - 0.38 * (z - zc)
    da = arch2d(xa, y)
    d = smax(d, -da, 3.0)
    # small grottos along the base
    for i in range(4):
        gx = -78.0 + i * 41.0 + 9.0 * hash3(i, 3, 3)
        if abs(gx + 2.0) < 25.0:
            continue
        gz = zc - th + 1.0
        gr = 3.0 + 2.5 * hash3(i, 5, 5)
        g = math.sqrt(((x - gx) / 2.2) ** 2 + ((y - gr * 0.3) / 0.8) ** 2 + ((z - gz) / 1.0) ** 2) - gr
        g += 1.2 * fbm3(x * 0.2, y * 0.2, z * 0.2, 2)
        d = smax(d, -g, 1.5)
    return d


@njit(cache=True)
def far_sdf(px, py, pz):
    """Distant bergs seen faintly through the arch and on the horizon."""
    # big tabular berg far behind
    x = px - 30.0; y = py; z = pz - 1250.0
    d1 = max(max(abs(x) - 140.0, abs(z) - 60.0), y - 48.0 - 6.0 * fbm3(x * 0.02, 0.0, 9.0, 2))
    d1 += 2.0 * fbm3(px * 0.03, py * 0.03, pz * 0.03, 2)
    # small berg right
    x2 = px - 150.0; z2 = pz - 700.0
    d2 = math.sqrt((x2 / 1.8) ** 2 + (y / 1.0) ** 2 + (z2 / 1.5) ** 2) - 26.0
    d2 += 3.0 * fbm3(px * 0.05, py * 0.05, pz * 0.05, 2)
    return min(d1, d2)


@njit(cache=True)
def scene_sdf(px, py, pz):
    return min(berg_sdf(px, py, pz), far_sdf(px, py, pz))


@njit(cache=True)
def normal(px, py, pz, e):
    nx = scene_sdf(px + e, py, pz) - scene_sdf(px - e, py, pz)
    ny = scene_sdf(px, py + e, pz) - scene_sdf(px, py - e, pz)
    nz = scene_sdf(px, py, pz + e) - scene_sdf(px, py, pz - e)
    l = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-12
    return nx / l, ny / l, nz / l


# ----------------------------------------------------------------- sky / fog
@njit(cache=True)
def sky(dx, dy, dz):
    """Foggy morning sky radiance (linear)."""
    e = abs(dy)
    # azimuth toward the hidden low sun on the left
    sd = dx * -0.80 + dz * 0.60  # sun is ahead-left behind the fog
    glow = max(sd, 0.0) ** 6
    hz = math.exp(-e * 9.0)
    r = 0.72 + 0.10 * hz + 0.22 * glow * (0.4 + hz)
    g = 0.69 + 0.06 * hz + 0.12 * glow * (0.4 + hz)
    b = 0.70 + 0.02 * hz + 0.02 * glow * (0.4 + hz)
    # higher up: pale blue, a touch darker
    up = min(1.0, e * 2.0)
    r = r * (1.0 - 0.36 * up)
    g = g * (1.0 - 0.18 * up)
    b = b * (1.0 + 0.04 * up)
    return r, g, b


@njit(cache=True)
def fog_trans(t, y0, y1):
    ym = 0.5 * (y0 + y1)
    sigma = 0.00135 * (0.45 + 1.1 * math.exp(-max(ym, 0.0) / 30.0))
    return math.exp(-t * sigma)


# ----------------------------------------------------------------- shading
@njit(cache=True)
def shade_ice(px, py, pz, dx, dy, dz, foot):
    e = max(0.03, foot)
    nx, ny, nz = normal(px, py, pz, e)
    # ambient occlusion, multi-scale (also gives the arch interior its gloom)
    occ = 0.0
    wsum = 0.0
    sc = 1.0
    for i in range(7):
        h = 0.4 * (2.0 ** i) * 0.75
        dd = scene_sdf(px + nx * h, py + ny * h, pz + nz * h)
        occ += sc * max(0.0, (h - dd) / h)
        wsum += sc
        sc *= 0.8
    ao = max(0.0, 1.0 - occ / wsum * 1.35)
    # small-scale cavity (flute troughs)
    occ2 = 0.0
    for i in range(3):
        h = 0.25 + 0.45 * i
        dd = scene_sdf(px + nx * h, py + ny * h, pz + nz * h)
        occ2 += max(0.0, h - dd) / h
    cav = max(0.0, 1.0 - occ2 / 3.0 * 1.2)
    # soft shadow toward the sun
    sx = SUN_X; sy = SUN_Y; sz = SUN_Z
    res = 1.0
    t = 0.6
    for i in range(70):
        hh = scene_sdf(px + sx * t, py + sy * t, pz + sz * t)
        res = min(res, 6.0 * hh / t)
        if res < 0.002:
            break
        t += min(max(hh, 0.3), 12.0)
        if t > 260.0:
            break
    sh = max(0.0, min(1.0, res))
    sh = sh * sh * (3.0 - 2.0 * sh)
    ndl = max(0.0, nx * sx + ny * sy + nz * sz)
    # sky light: hemisphere, bluish from the open fog
    skyv = (0.36 + 0.34 * ny) * ao
    # ice: snowy white where open, glacial blue in occluded/fluted parts
    blue = (1.0 - ao * cav) ** 1.1
    blue = min(1.0, blue * 1.4 + 0.15 * (1.0 - ny) * 0.5)
    alr = 0.93 - 0.62 * blue
    alg = 0.95 - 0.26 * blue
    alb = 0.97 - 0.03 * blue
    sun_r, sun_g, sun_b = 1.15, 0.92, 0.76
    sk_r, sk_g, sk_b = 0.40, 0.60, 0.86
    sunk = 1.05 * ndl * sh
    # subsurface: thin edges and flutes glow faintly blue-green
    sss = 0.06 * (1.0 - cav)
    r = alr * (sk_r * skyv * cav + sun_r * sunk) + sss * 0.25
    g = alg * (sk_g * skyv * cav + sun_g * sunk) + sss * 0.75
    b = alb * (sk_b * skyv * cav + sun_b * sunk) + sss * 0.95
    # blue bands of refrozen meltwater crossing the ice diagonally
    bnd = 0.0
    for k in range(2):
        u = px * (0.55 - 0.9 * k) + py - (62.0 + 30.0 * k) + 2.5 * fbm3(px * 0.04, py * 0.04, k * 3.0, 2)
        bnd += math.exp(-(u / (1.3 + 0.8 * k)) ** 2)
    bnd = min(1.0, bnd) * (1.0 if px < 10.0 else 0.0)
    r = r * (1.0 - 0.55 * bnd)
    g = g * (1.0 - 0.22 * bnd)
    b = b * (1.0 - 0.02 * bnd)
    return r, g, b


SUN_X, SUN_Y, SUN_Z = float(SUN[0]), float(SUN[1]), float(SUN[2])


@njit(cache=True)
def march(ox, oy, oz, dx, dy, dz, tmax, pix_angle):
    t = 0.0
    # jump to bounding slab z >= 360
    if dz > 1e-4 and oz < 380.0:
        t = (380.0 - oz) / dz
    for i in range(420):
        px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
        if py > 140.0 and dy > 0:
            return -1.0
        if py < -4.0:
            return -1.0
        d = scene_sdf(px, py, pz)
        if d < max(0.02, t * pix_angle * 0.6):
            return t
        t += d * 0.6
        if t > tmax:
            return -1.0
    return -1.0


@njit(cache=True)
def trace(ox, oy, oz, dx, dy, dz, pix_angle, tpre):
    """Radiance along a ray (with fog). tpre = distance already travelled."""
    t = march(ox, oy, oz, dx, dy, dz, 2200.0, pix_angle)
    sr, sg, sb = sky(dx, dy, dz)
    if t < 0:
        return sr, sg, sb, -1.0
    px = ox + dx * t; py = oy + dy * t; pz = oz + dz * t
    r, g, b = shade_ice(px, py, pz, dx, dy, dz, (t + tpre) * pix_angle)
    T = fog_trans(t + tpre, oy, py)
    return r * T + sr * (1.0 - T), g * T + sg * (1.0 - T), b * T + sb * (1.0 - T), t


@njit(parallel=True, cache=True)
def render_static(w, h, f, hz, camh, out, depth, refl, wdist):
    pix = 1.0 / f
    for j in prange(h):
        for i in range(w):
            dx = (i + 0.5 - w * 0.5) / f
            dy = (hz - (j + 0.5)) / f
            dz = 1.0
            l = math.sqrt(dx * dx + dy * dy + dz * dz)
            dx /= l; dy /= l; dz /= l
            # does the ray hit the water first?
            tw = 1e9
            if dy < 0:
                tw = camh / -dy
            r, g, b, t = trace(0.0, camh, 0.0, dx, dy, dz, pix, 0.0)
            if t > 0 and t < tw:
                out[j, i, 0] = r; out[j, i, 1] = g; out[j, i, 2] = b
                depth[j, i] = t
                wdist[j, i] = -1.0
            elif dy < 0:
                # water: reflected ray from the flat sea
                ox = dx * tw; oz = dz * tw
                rr, rg, rb, rt = trace(ox, 0.0, oz, dx, -dy, dz, pix, tw)
                refl[j, i, 0] = rr; refl[j, i, 1] = rg; refl[j, i, 2] = rb
                sr, sg, sb = sky(dx, dy, dz)
                out[j, i, 0] = sr; out[j, i, 1] = sg; out[j, i, 2] = sb
                depth[j, i] = tw
                wdist[j, i] = tw
            else:
                out[j, i, 0] = r; out[j, i, 1] = g; out[j, i, 2] = b
                depth[j, i] = 1e5
                wdist[j, i] = -1.0


def render(scale=1.0, path=None):
    w = int(W * scale); h = int(H * scale)
    f = F * scale; hz = HORIZON * scale
    out = np.zeros((h, w, 3), np.float32)
    depth = np.zeros((h, w), np.float32)
    refl = np.zeros((h, w, 3), np.float32)
    wdist = np.zeros((h, w), np.float32)
    render_static(w, h, f, hz, CAM_H, out, depth, refl, wdist)
    if path:
        np.savez(path, img=out, depth=depth, refl=refl, wdist=wdist)
    return out, depth, refl, wdist


if __name__ == '__main__':
    import sys, time
    from PIL import Image
    sc = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
    t0 = time.time()
    out, depth, refl, wdist = render(sc, f'work/static_{sc:.2f}.npz')
    print('render', time.time() - t0)
    img = out.copy()
    m = wdist > 0
    img[m] = 0.25 * refl[m] + 0.04
    img = np.clip(img, 0, 1) ** (1 / 2.2)
    Image.fromarray((img * 255).astype(np.uint8)).save(f'work/raw_{sc:.2f}.png')
