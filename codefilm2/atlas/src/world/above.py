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
    """from inside the cloud deck to the height of an orbiting station, then a long fall toward the curtains"""
    up = 245.0 * np.exp(np.log(240000.0 / 245.0) * N.sss(u, 0.0, 3.2))
    return float(up - 110000.0 * N.sss(u, 3.4, 4.8) ** 2)


def camera(u):
    """up through the deck to forty kilometres, levelling off toward the northern horizon, then the fall forward
    into the aurora: a rush of three hundred kilometres in a second and a half, the planet's lights streaking"""
    h = altitude(u)
    dive = N.sss(u, 3.3, 4.8) ** 2.2
    pitch = 40.0 * (1 - N.sss(u, 0.2, 2.6)) - 11.0 * N.sss(u, 0.2, 2.6) - 6.0 * N.sss(u, 3.4, 4.7)
    z = 620000.0 * dive
    return Camera(np.array([0.0, h, z]), -3.0 + 3.0 * N.sss(u, 3.4, 4.7), float(pitch), 0.0, 820.0)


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
    while r < 2.7e6:
        rs.append(r); r *= 1.018
    R_, A_, E_ = [], [], []
    for k, r in enumerate(rs):
        n = int(2 * np.pi * r / (0.016 * r))
        a = 2 * np.pi * (np.arange(n) + 0.5 * (k % 2)) / n
        R_.append(np.full(n, r)); A_.append(a); E_.append(np.full(n, 0.020 * r))
    return np.concatenate(R_), np.concatenate(A_), np.concatenate(E_)


def city_mask(x, z):
    """where people live: clusters, and the roads between them"""
    big = N.ss(N.vfbm2(x / 150000.0, z / 150000.0, 4, 1801), -0.10, 0.22)
    towns = N.ss(N.vfbm2(x / 12000.0, z / 12000.0, 3, 1802), -0.05, 0.25)
    roads = N.ss(1 - np.abs(N.vnoise2(x / 30000.0, z / 30000.0, 1803)) * 18, 0.4, 1.0)
    near = N.ss(np.hypot(x, z - 3000.0), 7000.0, 1500.0)                  # the city we just left, under the clouds
    m = big * towns + 0.5 * roads * big + near * (0.5 + 0.5 * towns)
    return np.clip(N.ss(m, 0.06, 0.6), 0, 1)


def earth_glyphs(u, A):
    r, a, em = surface_slots()
    a = a + 0.004 * u                                                   # the Earth turns beneath us
    P = on_sphere(r, a)
    x, z = r * np.sin(a), r * np.cos(a)
    cm = city_mask(x, z)
    spark = N.rand(len(r), 1804)
    lit = (spark < 0.55 * cm)
    tw = 1 + 0.35 * N.vnoise2(np.arange(len(r)) * 0.013, np.full(len(r), u * 4.0), 1805)          # city lights twinkle
    col = np.where(lit[:, None], CITY[None] * ((8.0 + 14.0 * spark) * tw)[:, None], S.lin("#05070c")[None] * 0.3)
    col = np.where((spark > 0.985)[:, None] & lit[:, None], CITY2[None] * 3.0, col)
    ch, _ = material.stream("world/above.py", A)
    em = np.where(lit, em * 0.35, em)                                    # a city is a point of light; land is dark ink
    return R.Glyphs(P, em, col.astype(np.float32), np.ones(len(P), np.float32), np.where(lit, 0.8, 0.3), ch[np.arange(len(P)) % len(ch)])


@functools.lru_cache(maxsize=1)
def cloud_slots():
    rs, r = [], 6.0
    while r < 2.5e5:
        rs.append(r); r *= 1.05
    R_, A_ = [], []
    for k, r in enumerate(rs):
        n = 126; a = 2 * np.pi * (np.arange(n) + 0.5 * (k % 2)) / n
        R_.append(np.full(n, r)); A_.append(a)
    R_ = np.concatenate(R_); return R_, np.concatenate(A_), np.maximum(0.05 * R_ * 1.25 / 0.6, 2.0)


def cloud_glyphs(u, A):
    """the deck: four thin layers of broken cloud, a few hundred metres up, near us and out to the horizon"""
    r, a, em = cloud_slots()
    out_P, out_c, out_e, out_a = [], [], [], []
    for j, hgt in enumerate((262.0, 284.0, 306.0, 328.0)):
        rr, aa, ee = r, a + j * 0.013, em
        P = on_sphere(rr, aa, hgt)
        x, z = rr * np.sin(aa), rr * np.cos(aa)
        d = N.vfbm2(x / 1800.0 + j * 0.3, z / 1800.0, 4, 1811)
        dens = N.ss(d, -0.05, 0.35) * (0.6 + 0.4 * N.ss(N.vfbm2(x / 15000.0, z / 15000.0, 2, 1812), -0.2, 0.3))
        cm = city_mask(x, z)
        under = (0.15 + 1.0 * cm)[:, None] * (CITY * 0.7 + CITY2 * 0.3)[None] * (1 - j / 4)          # lit from beneath
        top = S.lin("#9fb2ff")[None] * 0.08 * (j / 3)                                               # starlight on the tops
        col = (under * 0.35 + top) * dens[:, None]
        k = dens > 0.03
        out_P.append(P[k]); out_c.append(col[k]); out_e.append(ee[k]); out_a.append(dens[k])
    P = np.concatenate(out_P)
    ch, _ = material.stream("world/above.py", A)
    return R.Glyphs(P, np.concatenate(out_e), np.concatenate(out_c).astype(np.float32), np.concatenate(out_a).astype(np.float32),
                    np.full(len(P), 0.3), ch[(np.arange(len(P)) * 3) % len(ch)])


def limb_glyphs(u, cam, A):
    """the air on the edge of the world: rows of glyphs standing on the horizon circle"""
    h = max(cam.pos[1], 50.0)
    vis = float(N.ss(h, 4000.0, 16000.0))                               # the shell of air only shows from high up
    th = np.arccos(RE / (RE + h))
    rh = th * RE
    na = 2400
    a = np.linspace(-np.pi, np.pi, na, endpoint=False)
    rows = np.linspace(0, 110000.0, 40)
    A_, H_ = np.meshgrid(a, rows); A_, H_ = A_.ravel(), H_.ravel()
    P = on_sphere(np.full(len(A_), rh * 1.02), A_, H_)
    k = H_ / 110000.0
    col = (AIR[None] * np.exp(-k * 5.0)[:, None] * 1.1 + AIR2[None] * (np.exp(-((k - 0.35) / 0.2) ** 2) * 0.25)[:, None]
           + S.lin("#62ff9c")[None] * (np.exp(-((H_ - 95000.0) / 4000.0) ** 2) * 0.55)[:, None])   # the thin green airglow
    # dawn is coming round the planet: a rim of warm light swelling on the limb to the east
    dawn = np.exp(-((A_ - 0.42) / 0.30) ** 2) * np.exp(-k * 6.0) * float(N.ss(u, 1.5, 4.0))
    col = col + S.lin("#ff9a4a")[None] * (2.2 * dawn)[:, None] + S.lin("#ffe0b0")[None] * (1.2 * dawn * np.exp(-k * 20.0))[:, None]
    dist = np.linalg.norm(P - np.asarray(cam.pos), axis=1)
    ch, _ = material.stream("world/above.py", A)
    return R.Glyphs(P, dist * 6.0 / cam.focal, (col * 0.8 * vis).astype(np.float32), np.ones(len(P), np.float32), np.full(len(P), 0.4),
                    ch[(np.arange(len(P)) * 7) % len(ch)])


def aurora_glyphs(u, A):
    """three curtains standing on the planet, at different distances, folded and rippling: depth on the limb"""
    tp, _ = material.tape("world/above.py", A)
    out_P, out_c, out_U, out_id, out_e = [], [], [], [], []
    for c, (r0, span, nr, em, fold) in enumerate(((7.0e5, 70.0, 1500, 2400.0, 9e4), (1.0e6, 90.0, 1300, 3200.0, 1.2e5),
                                                   (1.45e6, 110.0, 1100, 4200.0, 1.5e5))):
        s = (np.arange(nr) + 0.5) / nr
        az = (s - 0.5) * np.radians(span) + 0.15 * c
        r = r0 + fold * (0.6 * np.sin(s * 7.0 + 0.4 * u + c) + 0.4 * N.vnoise2(s * 22.0 - 0.5 * u, np.full(nr, 0.5 + c), 1821 + c))
        base = on_sphere(r, az, 100e3)
        up = (base - CENTRE) / np.linalg.norm(base - CENTRE, axis=1, keepdims=True)
        ns = int(150e3 / (0.6 * em)); k = np.arange(ns)
        a = np.broadcast_to(np.mod(k[None, :] * 0.6 * em + aurora.STREAM * u, ns * 0.6 * em), (nr, ns))
        P = base[:, None, :] + up[:, None, :] * a[:, :, None]
        race = 0.6 + 0.4 * np.sin(2 * np.pi * (s * 8.0 - 0.7 * u) + c)
        bright = ((0.35 + 0.9 * np.clip(N.vnoise2(s * 40.0 - u * 1.2, np.full(nr, 2.0 + c), 1822), -0.3, 0.8)) ** 2) * race
        bright = bright * N.ss(s, 0, 0.1) * N.ss(1 - s, 0, 0.1) * (1.0 - 0.25 * c)
        col = aurora.colour(a.ravel(), 0.5) * (np.repeat(bright, ns) * aurora.GAIN * 0.30)[:, None]
        cid = tp[(np.repeat(np.arange(nr) * 97 + c * 5003, ns) + np.tile(k, nr)) % len(tp)]
        keep = (cid >= 0) & (col.max(1) > 0.02)
        out_P.append(P.reshape(-1, 3)[keep]); out_c.append(col[keep]); out_U.append(np.repeat(up, ns, 0)[keep])
        out_id.append(cid[keep]); out_e.append(np.full(keep.sum(), em))
    P = np.concatenate(out_P); U = np.concatenate(out_U)
    return R.Glyphs(P, np.concatenate(out_e), np.concatenate(out_c).astype(np.float32), np.ones(len(P), np.float32),
                    np.full(len(P), 0.6), np.concatenate(out_id), mode=1, u=U, vel=U * aurora.STREAM)


def station(u, cam, A):
    """a space station crossing below us, catching the dawn: a bright moving point with its panels"""
    t0 = 1.7
    if not (t0 < u < 3.6): return None
    s = (u - t0) / 1.9
    base = np.array([-3.0e5 + 6.0e5 * s, cam.pos[1] - 4.0e4, 6.0e5])
    P = base[None] + np.array([[0, 0, 0], [3e3, 0, 0], [-3e3, 0, 0], [0, 600, 0]])
    col = np.array([[160.0, 150.0, 130.0], [25.0, 28.0, 36.0], [25.0, 28.0, 36.0], [80.0, 80.0, 80.0]]) * np.sin(np.pi * s) ** 0.3
    ch, _ = material.stream("world/above.py", A)
    return R.Glyphs(P, np.full(4, 2.5e3), col.astype(np.float32), np.ones(4, np.float32), np.full(4, 1.0), ch[:4],
                    vel=np.broadcast_to([6.0e5 / 1.9, 0, 0], (4, 3)))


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
    eg = earth_glyphs(u, A); lit = eg.color.mean(1) > 0.5
    buf[:] = 0
    R.draw(buf, R.project(eg.take(~lit), cam, cam0, cam1, A), A)          # the dark land and sea
    img = C.solid(img, buf, 1.0, 3.0)
    buf[:] = 0
    R.draw(buf, R.project(eg.take(lit), cam, cam0, cam1, A), A)           # its cities, as light
    earth = buf[..., :3]
    img = img + earth + 0.8 * C.glow(earth, 1.0, 0.05)
    st = station(u, cam, A)
    if st is not None:
        buf[:] = 0; R.draw(buf, R.project(st, cam, cam0, cam1, A), A, max_sub=48)
        img = img + buf[..., :3] + C.glow(buf[..., :3], 1.0, 0.0)
    buf = R.new_buffer()
    cg = cloud_glyphs(u, A); cg.alpha = cg.alpha * float(1 - N.ss(cam.pos[1], 1500.0, 6000.0))
    R.draw(buf, R.project(cg, cam, cam0, cam1, A, near=2.0), A)
    cl = buf[..., :3]
    img = img * (1 - np.clip(cv2.GaussianBlur(buf[..., 4], (0, 0), 3.0) * 0.6, 0, 0.85))[..., None] + 0.3 * cl + 0.9 * cv2.GaussianBlur(cl, (0, 0), 5.0)
    return img
