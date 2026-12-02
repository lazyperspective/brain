"""above.py -- ABOVE IT ALL (35 to 40 s): through the clouds to the edge of space, and the fall home.

We rise out of the city's cloud deck, which glows amber and magenta from the streets beneath it, and keep rising
for forty kilometres until the Earth curves away below us: its lit cities, its clouds, a thin blue shell of air on
the limb, and on the northern horizon the aurora, very small now, the same lights we began under.  The camera tips
forward and falls toward them, the lens closing in on the curtains until their rays fill the frame; inside that
light we are back in the fjord, on the film's first frame.

  the Earth      a sphere 6371 km round; its surface written in rings of glyphs around the point beneath us,
                 finer near and coarser far (level of detail by construction), each glyph dark land, black sea or a
                 city light, cities growing in clusters along their roads
  the clouds     a broken deck a few hundred metres up, lit from below by the cities and from above by the stars
  the limb       the atmosphere seen edge-on: glyphs along the horizon circle, blue near the ground, violet above
  the aurora     curtains on the northern limb, rays of code standing on the curve of the planet
"""
import functools
import numpy as np
import cv2
from ..engine import style as S, material, atlas, raster as R, noise as N, compose as C
from ..engine.camera import Camera
from . import sky, aurora

RE = 6.371e6
CENTRE = np.array([0.0, -RE, 0.0])
CITY = S.lin("#ffb35c"); CITY2 = S.lin("#ff5ad0")
AIR = S.lin("#3d8bff"); AIR2 = S.lin("#7a4dff")
LOOK = dict(exposure=1.8, halation=0.10, streaks=0.05)


@functools.lru_cache(maxsize=1)
def atl():
    return atlas.get(material.corpus().charset)


def altitude(u):
    return float(300.0 * np.exp(np.log(38000.0 / 300.0) * N.sss(u, 0.2, 3.4)))


def camera(u):
    h = altitude(u)
    dive = N.sss(u, 3.4, 4.7)
    pitch = 38.0 * (1 - N.sss(u, 0.2, 2.2)) - 9.0 * N.sss(u, 0.2, 2.2) - 4.0 * dive
    f = float(np.exp(np.log(820.0) * (1 - dive) + np.log(9000.0) * dive))           # falling into the aurora
    z = 4000.0 * dive
    return Camera(np.array([0.0, h, z]), -4.0 + 4.0 * dive, float(pitch), 0.0, f)


def cams(u):
    dt = 0.5 * S.SHUTTER / S.FPS
    return camera(u), camera(u - dt), camera(u + dt)


def on_sphere(r, a, height=0.0):
    """points at ground distance r (m) and azimuth a (rad, 0 = north = +z) from the point beneath us"""
    th = np.asarray(r, np.float64) / RE
    return CENTRE[None] + np.asarray(RE + height)[..., None] * np.stack([np.sin(th) * np.sin(a), np.cos(th), np.sin(th) * np.cos(a)], -1)


@functools.lru_cache(maxsize=1)
def surface_slots():
    """rings of glyph slots round the point beneath us: em grows with distance"""
    rs, r = [], 120.0
    while r < 1.3e6:
        rs.append(r); r *= 1.018
    R_, A_, E_ = [], [], []
    for k, r in enumerate(rs):
        n = int(2 * np.pi * r / (0.016 * r))
        a = 2 * np.pi * (np.arange(n) + 0.5 * (k % 2)) / n
        R_.append(np.full(n, r)); A_.append(a); E_.append(np.full(n, 0.016 * r / 0.6))
    return np.concatenate(R_), np.concatenate(A_), np.concatenate(E_)


def city_mask(x, z):
    """where people live: clusters, and the roads between them"""
    big = N.ss(N.vfbm2(x / 90000.0, z / 90000.0, 4, 1801), 0.12, 0.35)
    towns = N.ss(N.vfbm2(x / 9000.0, z / 9000.0, 3, 1802), 0.18, 0.40)
    roads = N.ss(1 - np.abs(N.vnoise2(x / 30000.0, z / 30000.0, 1803)) * 18, 0.4, 1.0)
    near = N.ss(np.hypot(x, z - 3000.0), 9000.0, 1500.0)                  # the city we just left, under the clouds
    return np.clip(big * (0.4 + towns) + 0.3 * roads * big + near * (0.6 + 0.4 * towns), 0, 1.5)


def earth_glyphs(u, A):
    r, a, em = surface_slots()
    P = on_sphere(r, a)
    x, z = r * np.sin(a), r * np.cos(a)
    cm = city_mask(x, z)
    spark = N.rand(len(r), 1804)
    lit = (spark < 0.7 * cm)
    col = np.where(lit[:, None], CITY[None] * (1.6 + 2.4 * spark[:, None]), S.lin("#05070c")[None] * 0.3)
    col = np.where((spark > 0.985)[:, None] & lit[:, None], CITY2[None] * 3.0, col)
    ch, _ = material.stream("world/above.py", A)
    return R.Glyphs(P, em, col.astype(np.float32), np.ones(len(P), np.float32), np.where(lit, 0.8, 0.3), ch[np.arange(len(P)) % len(ch)])


def cloud_glyphs(u, A):
    """the deck: four thin layers of broken cloud, a few hundred metres up, near us and out to the horizon"""
    r, a, em = surface_slots()
    out_P, out_c, out_e, out_a = [], [], [], []
    for j, hgt in enumerate((262.0, 284.0, 306.0, 328.0)):
        keep = r < 2.5e5
        rr, aa, ee = r[keep], a[keep] + j * 0.013, em[keep] * 1.3
        P = on_sphere(rr, aa, hgt)
        x, z = rr * np.sin(aa), rr * np.cos(aa)
        d = N.vfbm2(x / 1800.0 + j * 0.3, z / 1800.0, 4, 1811)
        dens = N.ss(d, -0.05, 0.35) * (0.6 + 0.4 * N.ss(N.vfbm2(x / 15000.0, z / 15000.0, 2, 1812), -0.2, 0.3))
        cm = city_mask(x, z)
        under = (0.25 + 1.6 * cm)[:, None] * (CITY * 0.8 + CITY2 * 0.2)[None] * (1 - j / 4)          # lit from beneath
        top = S.lin("#9fb2ff")[None] * 0.12 * (j / 3)                                               # starlight on the tops
        col = (under * 0.5 + top) * dens[:, None]
        k = dens > 0.03
        out_P.append(P[k]); out_c.append(col[k]); out_e.append(ee[k]); out_a.append(dens[k])
    P = np.concatenate(out_P)
    ch, _ = material.stream("world/above.py", A)
    return R.Glyphs(P, np.concatenate(out_e), np.concatenate(out_c).astype(np.float32), np.concatenate(out_a).astype(np.float32),
                    np.full(len(P), 0.3), ch[(np.arange(len(P)) * 3) % len(ch)])


def limb_glyphs(u, cam, A):
    """the air on the edge of the world: rows of glyphs standing on the horizon circle"""
    h = max(cam.pos[1], 50.0)
    th = np.arccos(RE / (RE + h))
    rh = th * RE
    na = 2400
    a = np.linspace(-np.pi, np.pi, na, endpoint=False)
    rows = np.linspace(0, 70000.0, 26)
    A_, H_ = np.meshgrid(a, rows); A_, H_ = A_.ravel(), H_.ravel()
    P = on_sphere(np.full(len(A_), rh * 1.02), A_, H_)
    k = H_ / 70000.0
    col = (AIR[None] * np.exp(-k * 3.5)[:, None] * 0.9 + AIR2[None] * (np.exp(-((k - 0.45) / 0.25) ** 2) * 0.25)[:, None])
    dist = np.linalg.norm(P - np.asarray(cam.pos), axis=1)
    ch, _ = material.stream("world/above.py", A)
    return R.Glyphs(P, dist * 6.0 / cam.focal, (col * 0.8).astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 0.4),
                    ch[(np.arange(len(P)) * 7) % len(ch)])


def aurora_glyphs(u, A):
    """curtains on the northern limb: rays of code on the curve of the planet"""
    nr, ns = 1600, 70
    s = (np.arange(nr) + 0.5) / nr
    az = (s - 0.5) * np.radians(110.0)
    r = 1.05e6 + 1.4e5 * np.sin(s * 9.0 + 0.3 * u) + 6e4 * N.vnoise2(s * 30.0 - 0.2 * u, np.full(nr, 0.5), 1821)
    base = on_sphere(r, az, 100e3)
    up = (base - CENTRE) / np.linalg.norm(base - CENTRE, axis=1, keepdims=True)
    k = np.arange(ns)
    em = 3200.0
    a = np.broadcast_to(np.mod(k[None, :] * 0.6 * em + aurora.STREAM * u, ns * 0.6 * em), (nr, ns))
    P = base[:, None, :] + up[:, None, :] * a[:, :, None]
    bright = (0.4 + 0.9 * np.clip(N.vnoise2(s * 40.0 - u * 1.2, np.full(nr, 2.0), 1822), -0.3, 0.8)) ** 2
    col = aurora.colour(a.ravel(), 0.4) * (np.repeat(bright, ns) * aurora.GAIN * 0.9)[:, None]
    tp, _ = material.tape("world/above.py", A)
    cid = tp[(np.repeat(np.arange(nr) * 97, ns) + np.tile(k, nr)) % len(tp)]
    keep = cid >= 0
    P = P.reshape(-1, 3)[keep]; col = col[keep]
    U = np.repeat(up, ns, 0)[keep]
    return R.Glyphs(P, np.full(len(P), em), col.astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 0.6), cid[keep],
                    mode=1, u=U, vel=U * aurora.STREAM)


def hdr(u):
    A = atl()
    cam, cam0, cam1 = cams(u)
    space = N.sss(u, 0.5, 3.0)
    top = S.lin("#050a24") * (1 - space) + S.lin("#000104") * space
    bot = S.lin("#1a1640") * (1 - space) + S.lin("#020414") * space
    img = C.background(top, bot)
    buf = R.new_buffer()
    for g in sky.glyphs(u + 70.0, A, cam):
        g.color = g.color * (1.0 + 1.2 * space)
        R.draw(buf, R.project(g, cam, cam0, cam1, A), A)
    img = img + buf[..., :3]
    buf[:] = 0
    R.draw(buf, R.project(aurora_glyphs(u, A), cam, cam0, cam1, A), A)
    au = buf[..., :3].copy()
    img = img + 0.8 * au + C.glow(au, 1.0, 0.12)
    buf[:] = 0
    R.draw(buf, R.project(limb_glyphs(u, cam, A), cam, cam0, cam1, A), A)
    limb = buf[..., :3].copy()
    img = img + limb + 0.8 * cv2.GaussianBlur(limb, (0, 0), 4.0)
    buf[:] = 0
    R.draw(buf, R.project(earth_glyphs(u, A), cam, cam0, cam1, A), A)
    img = C.solid(img, buf, 1.0, 3.0)
    earth = buf[..., :3]
    img = img + 0.6 * C.glow(earth, 1.0, 0.05)
    buf = R.new_buffer()
    R.draw(buf, R.project(cloud_glyphs(u, A), cam, cam0, cam1, A, near=2.0), A)
    cl = buf[..., :3]
    img = img * (1 - np.clip(cv2.GaussianBlur(buf[..., 4], (0, 0), 3.0) * 0.6, 0, 0.85))[..., None] + 0.3 * cl + 0.9 * cv2.GaussianBlur(cl, (0, 0), 5.0)
    return img
