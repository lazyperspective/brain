"""origin.py -- SOURCE II: ORIGIN, the look test.  Five seconds: the universe compiles itself.

Every pixel is a character of this program, read at runtime: a quarter of a million of them (the listing read from the
top as many times as it takes, see engine/material.py).  The shot, one continuous move:

  0.0  THE VOID      absolute black and a caret blinking in it.  The caret is a real character: the bar in the
                     comment below.  It is the whole universe, waiting.
  0.5  THE KEY       a key-click; the caret draws in and heats white.
  0.6  THE BANG      it detonates.  Every glyph leaves the caret at once: a white-hot flash, then a shell of code
                     racing outward, toward and past the lens, smeared by the shutter and flared by the glass.
  1.0  COOLING       the shell slows and cools along the black-body ramp: white, gold, orange, deep red, and the violet
                     of ionised gas.  Gravity draws it into sheets and filaments, dust condenses into dark lanes, and the
                     hot heart (the bulge to be) shines through them in shafts.
  3.0  COLLAPSE      the camera rises out of the cloud as the gas falls, inside first, into a plane, swirling as it
                     goes: each glyph spirals down to its place in the galaxy.
  3.4  IGNITION      star formation runs out along the arms: blue stars, pink HII knots, dark dust lanes on the arms'
                     inner edges, and the gas of the arms laid out as lines of code that wind with the spiral.
  4.4  THE GALAXY    the hero: a quarter-million-glyph spiral, turning slowly under the lens.  A few foreground stars
                     cross the frame with anamorphic flares.  Up close, every star is a character and every wisp of
                     gas is a line of this file.

The caret:  |
"""
import functools
import numpy as np
from .engine import style as S, fields as F, material, atlas
from .engine.state import Camera, Look, Frame
from . import lens, cosmos as CO

TAU = 2 * np.pi
T_KEY, T_BANG = 0.50, 0.60                     # the key-click and the detonation (frames 15 and 18)
SHUTTER = 0.5 / S.FPS                          # 180-degree shutter: glyphs smear over the last half frame
R_SHELL = 3900.0                               # nebula shell radius
RG = 5200.0                                    # galaxy radius, world px; the disc lies in the x-z plane (y is down)
PITCH = np.radians(21.0)                       # spiral arm pitch
DT = 1.6                                       # in the film, everything after the pillars comes this much later
T_REF = 4.4 + DT                               # the galaxy's angles are given at this time
C = S.COSMOS
RAYCAP = 4.0

# the pillars of the nebula, set out in the camera's frame at 2.2 s around the hot heart (x across, y down, z away):
#  base x, base y, z, height, base radius
PILLARS = [(-700, 3900, -300, 3000, 690), (620, 4200, 350, 3500, 830), (1750, 3700, 1500, 2300, 520),
           (-2200, 4500, -2300, 3400, 900), (-80, 3500, 2100, 2000, 450)]

# what each glyph becomes, as fractions of the material, assigned in contiguous blocks so runs of code stay together
PARTS = [("bulge", 0.13), ("disk", 0.15), ("arm", 0.21), ("gas", 0.21), ("hii", 0.03), ("dust", 0.15),
         ("halo", 0.02), ("cosmos", 0.10)]
NAMES = [p for p, _ in PARTS]
BLOCK = 480


def mat():
    return material.load()


@functools.lru_cache(maxsize=None)
def atlas_ids():
    """the material's characters as the atlas numbers them"""
    m = mat(); return atlas.get(m.charset).ids(m.charset)[m.cid]


def R(k):
    """a fixed random number per glyph for stream k"""
    return F.rand(mat(), k)


def omega(r):
    """the rotation curve: flat at large radius, so the inside turns faster (rad/s)"""
    return 0.16 * (1800.0 / (np.asarray(r) + 500.0)) ** 0.85


def arm_angle(r, k):
    """trailing logarithmic spiral: arm k (0, 1 the main pair; 2, 3 the weaker spurs)"""
    return np.array([0.0, np.pi, 0.5 * np.pi + 0.4, 1.5 * np.pi + 0.4])[k] - np.log(np.maximum(r, 50) / 600.0) / np.tan(PITCH)


@functools.lru_cache(maxsize=None)
def layout():
    """everything about each glyph that does not depend on t: its part, its place in the galaxy, its place in the
    nebula, its light.  A pure function of the material, cached per process."""
    m = mat(); n = m.n; g = np.random.default_rng(2025)
    # ---- parts, in blocks of consecutive code
    nb = -(-n // BLOCK); order = g.permutation(nb); cum = np.cumsum([f for _, f in PARTS]); cum /= cum[-1]
    part_of_block = np.searchsorted(cum, (np.argsort(order) + 0.5) / nb)
    part = part_of_block[np.arange(n) // BLOCK].astype(np.int8)
    caret = m.find("src/origin.py", "Thecaret:|")[-1]                    # the bar in this file's docstring
    part[caret] = NAMES.index("bulge")
    P = {k: part == i for i, k in enumerate(NAMES)}
    u1, u2, u3, u4, u5 = (R(10 + k) for k in range(5)); gn1, gn2 = F.rand_normal(m, 20), F.rand_normal(m, 21)
    rG = np.zeros(n); th = np.zeros(n); yG = np.zeros(n); strand = np.zeros(n, bool)
    # bulge: a flattened spheroid, exponential in radius
    b = P["bulge"]; rb = -270.0 * np.log(1 - 0.985 * u1[b]); d3 = F.rand_dir(m, 30)[b]
    rG[b] = rb * np.hypot(d3[:, 0], d3[:, 2]); th[b] = np.arctan2(d3[:, 2], d3[:, 0]); yG[b] = rb * d3[:, 1] * 0.55
    # old disc: smooth exponential, a hint of the arms
    d = P["disk"]; rd = 150 + (-950.0 * np.log(1 - 0.97 * u1[d])); rG[d] = rd
    k = (u2[d] * 2).astype(int); th[d] = np.where(u3[d] < 0.45, arm_angle(rd, k) + gn1[d] * 0.45, u4[d] * TAU); yG[d] = gn2[d] * 70
    # young stars on the arms (a little ahead of the dust), clumped along the arm
    a = P["arm"]; ra = 700 + (RG - 700) * u1[a] ** 0.85; k = np.where(u2[a] < 0.8, (u3[a] * 2).astype(int), 2 + (u3[a] * 2).astype(int))
    w = 230 + 0.10 * ra; clump = np.sin(ra / 210.0 + k * 1.7) * 0.5 + 0.5
    rG[a] = ra; th[a] = arm_angle(ra, k) + (gn1[a] * w * (0.6 + 0.6 * clump) + 0.35 * w) / ra; yG[a] = gn2[a] * 40
    # strands: gas and dust are lines of code laid along the spiral, consecutive glyphs one advance apart
    def strands(mask, k_seed, r0, r1, off, width, sc):
        ids = np.nonzero(mask)[0]; gg = np.random.default_rng(k_seed)
        brk = np.r_[0, np.nonzero(np.diff(ids) > 1)[0] + 1, len(ids)]
        out_r, out_t = np.zeros(len(ids)), np.zeros(len(ids)); pos = 0
        for s0, s1 in zip(brk[:-1], brk[1:]):                                       # each contiguous block ...
            j = s0
            while j < s1:                                                           # ... is cut into strands
                L = min(int(gg.integers(40, 160)), s1 - j)
                rs = r0 + (r1 - r0) * gg.random() ** 0.8; kk = int(gg.integers(0, 2)) if gg.random() < 0.85 else int(gg.integers(2, 4))
                lat = gg.normal(off, width) * (200 + 0.12 * rs)
                adv = S.ADVANCE * S.FS * sc * (1 + 0.15 * gg.random())
                jj = np.arange(L); rr = rs + jj * adv * np.sin(PITCH) * 1.0
                wob = 0.35 * (200 + 0.12 * rs) * np.sin(jj / 23.0 + gg.random() * TAU)
                out_r[j:j + L] = rr; out_t[j:j + L] = arm_angle(rr, kk) + (lat + wob) / rr
                j += L
        return ids, out_r, out_t
    ids, rr, tt = strands(P["gas"], 7, 500, RG * 1.02, 0.15, 1.1, 1.25)
    rG[ids], th[ids], yG[ids] = rr, tt, F.rand_normal(m, 22)[ids] * 28; strand[ids] = True
    ids, rr, tt = strands(P["dust"], 8, 260, RG * 0.95, -0.30, 0.10, 1.6)
    rG[ids], th[ids], yG[ids] = rr, tt, F.rand_normal(m, 23)[ids] * 16; strand[ids] = True
    # HII knots: small clusters strung along the arms
    h = P["hii"]; kn = (u1[h] * 90).astype(int); kg = np.random.default_rng(9)
    kr = 1100 + (RG * 0.92 - 1100) * kg.random(90) ** 0.8; kk = kg.integers(0, 2, 90)
    kth = arm_angle(kr, kk) + kg.normal(0.2, 0.7, 90) * (230 + 0.10 * kr) / kr
    rad = 25 + 45 * kg.random(90); hd = F.rand_sphere(m, 40)[h] * (rad[kn] * R(41)[h] ** 0.8)[:, None]
    hx = kr[kn] * np.cos(kth[kn]) + hd[:, 0]; hz = kr[kn] * np.sin(kth[kn]) + hd[:, 2]
    rG[h] = np.hypot(hx, hz); th[h] = np.arctan2(hz, hx); yG[h] = hd[:, 1] * 0.5
    # halo: a sparse, round haze of old stars
    hl = P["halo"]; rh = 600 + 5500 * u1[hl] ** 1.6; d3 = F.rand_dir(m, 31)[hl]
    rG[hl] = rh * np.hypot(d3[:, 0], d3[:, 2]); th[hl] = np.arctan2(d3[:, 2], d3[:, 0]); yG[hl] = rh * d3[:, 1] * 0.8
    # the caret is the centre of everything
    rG[caret], th[caret], yG[caret] = 0.0, 0.0, 0.0
    # ---- the cosmos: the fastest part of the shell, which ends as the far starfield
    cz = P["cosmos"]; cdir = F.rand_dir(m, 32)
    cdist = 30000 + 40000 * u5
    from . import heavens                                                  # a third of it: forty distant galaxies
    members = cz & (R(90) < 0.35)
    cdir, cdist, gidx, ghue, gcore = heavens.far_galaxies(cdir, cdist, members, np.random.default_rng(91))
    # ---- nebula: a thick shell of filaments.  Each glyph's direction from the centre is its galaxy angle unwound
    # (so the collapse swirls it home) at a random latitude, then drawn along the sphere onto the zero set of a noise:
    # on a sphere that zero set is a web of curves, the filaments of a supernova remnant.  Dust gets its own web.
    lat = np.arcsin(np.clip((2 * u4 - 1) * 0.94, -1, 1))
    twist = 1.3 + 0.8 * (1 - np.clip(rG / RG, 0, 1))
    thN = th - twist + np.where(P["hii"] | P["arm"], (u5 - 0.5) * 1.6, (u5 - 0.5) * 0.3)
    d0 = np.stack([np.cos(lat) * np.cos(thN), np.sin(lat), np.cos(lat) * np.sin(thN)], -1)
    # gas gathers into clouds: of three candidate directions near its own, each glyph takes the one deepest in a cloud
    cl = lambda d: F.noise(d * 1000.0, 0.0, 900.0, 0.0, 67, 5)
    best = cl(d0)
    for k in range(3):
        la = np.arcsin(np.clip((2 * R(70 + k) - 1) * 0.94, -1, 1)); az = thN + (R(80 + k) - 0.5) * 0.7
        dk = np.stack([np.cos(la) * np.cos(az), np.sin(la), np.cos(la) * np.sin(az)], -1); vk = cl(dk)
        better = vk > best; d0[better] = dk[better]; best = np.maximum(best, vk)
    d0[P["bulge"]] = np.stack([np.cos(lat) * np.cos(thN), np.sin(lat), np.cos(lat) * np.sin(thN)], -1)[P["bulge"]]
    du_, bu_ = P["dust"], P["bulge"]
    seed = np.where(du_, 61, np.where(u5 < 0.5, 62, 63))
    dF = d0.copy()
    for sd in (61, 62, 63):
        sel = seed == sd
        q = d0[sel]
        for _ in range(4):                                                    # Newton steps along the sphere
            val, grad = F.noise_grad(q * 1000.0, 0.0, 520.0 if sd != 61 else 430.0, 0.0, sd, 6)
            gt = grad - (grad * q).sum(1, keepdims=True) * q
            step = val[:, None] * gt / np.maximum((gt * gt).sum(1, keepdims=True), 1e-9)
            st_len = np.linalg.norm(step, axis=1, keepdims=True); step *= np.minimum(1, 0.12 / np.maximum(st_len, 1e-9))
            q = q - step; q /= np.linalg.norm(q, axis=1, keepdims=True)
        dF[sel] = q
    loose = u3 < 0.22                                                         # a fifth of the gas stays diffuse
    dF = np.where(((loose & ~du_) | bu_)[:, None], d0, dF)
    jitter = F.rand_sphere(m, 50) * np.where(du_, 0.012, 0.022)[:, None]       # filament thickness
    dF = dF + jitter; dF /= np.linalg.norm(dF, axis=1, keepdims=True)
    fN = np.where(bu_, 0.02 + 0.11 * u1 ** 1.5, np.where(du_, 0.22 + 0.30 * u2, 0.78 + 0.22 * np.sqrt(u2)))
    finger = 1 + 0.20 * F.noise(dF * 1000.0, 0.0, 700.0, 0.0, 64, 6)
    cloud = F.ss(F.noise(dF * 1000.0, 0.0, 900.0, 0.0, 67, 5), -0.15, 0.75) ** 1.5    # bright clouds and dark voids
    rN = R_SHELL * fN * np.where(bu_, 1.0, finger)
    jets = 0.04 + 0.96 * F.ss(F.noise(dF * 1000.0, 0.0, 240.0, 0.0, 97, 6), 0.20, 0.60)   # the blast's bright jets
    # dust: a dozen ribbons wrapped around the hot heart, each a page of code (rows of consecutive glyphs) bent onto a
    # sphere.  Seen against the glow they are dark lanes; at their edges the dark letters can be read.
    pD = np.zeros((n, 3)); tanD = np.zeros((n, 3)); dg = np.random.default_rng(12)
    dids = np.nonzero(du_)[0]; NR = 2; cuts = np.linspace(0, int(len(dids) * 0.10), NR + 1).astype(int)
    for k in range(NR):
        ids_k = dids[cuts[k]:cuts[k + 1]]; nk = len(ids_k)
        rk = R_SHELL * (dg.uniform(0.10, 0.14) if k < 2 else dg.uniform(0.24, 0.55)); ax = dg.normal(size=3); ax /= np.linalg.norm(ax)
        e1 = np.cross(ax, dg.normal(size=3)); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
        rows = 3 if k < 2 else int(dg.integers(7, 15)); per = -(-nk // rows); j = np.arange(nk)
        row, col = j // per, j % per
        adv = S.ADVANCE * S.FS * 2.4; rowh = S.FS * 2.4 * 1.25
        phi = dg.uniform(0, TAU) + (col - per / 2) * adv / rk + 0.25 * np.sin(row * 0.7 + dg.uniform(0, TAU))
        wv = (row - rows / 2) * rowh + 140 * np.sin(phi * 2.3 + dg.uniform(0, TAU)) + 60 * np.sin(phi * 5.1)
        rad = rk * (1 + 0.08 * np.sin(phi * 3.0 + k))
        pD[ids_k] = rad[:, None] * (np.cos(phi)[:, None] * e1 + np.sin(phi)[:, None] * e2) + wv[:, None] * ax
        tanD[ids_k] = -np.sin(phi)[:, None] * e1 + np.cos(phi)[:, None] * e2
    # pillars: the rest of the dust, and a third of the gas as their lit skins (see pillar_state)
    pil_body = du_.copy(); pil_body[dids[:cuts[-1]]] = False
    pil_skin = P["gas"] & (u5 > 0.68)
    vol = np.array([h * r * r for _, _, _, h, r in PILLARS]); area = np.array([h * r for _, _, _, h, r in PILLARS])
    pk = np.full(n, -1, np.int16)
    for mask, wts in ((pil_body, vol), (pil_skin, area)):
        ids = np.nonzero(mask)[0]; c = np.r_[0, np.cumsum(wts / wts.sum())] * len(ids)
        for k in range(len(PILLARS)): pk[ids[int(c[k]):int(c[k + 1])]] = k
    # (independent randoms: pairs of hash streams are correlated and would draw lattice lines through a volume)
    q = np.random.default_rng(77).random((n, 5))
    ph = np.where(pil_skin, q[:, 0] ** 0.9, q[:, 0] ** 0.7)                    # height along the pillar, 0 base .. 1 tip
    pphi = TAU * q[:, 1]; prho = np.where(pil_skin, 0.93 + 0.10 * q[:, 2], np.sqrt(q[:, 2]) * 0.95)
    tcool = np.where(bu_, 2.2, 0.17 + 0.8 * F.ss(F.noise(dF * 1000.0, 0.0, 800.0, 0.0, 66, 5), -0.4, 0.6) + 0.2 * u2)
    # ---- light in the galaxy (scene-linear colour, brightness, ink absorption, albedo, scale, weight)
    col = np.zeros((n, 3), np.float32); br = np.zeros(n, np.float32); ab = np.zeros(n, np.float32)
    alb = np.zeros(n, np.float32); sc = np.ones(n, np.float32); wt = np.full(n, 0.5, np.float32)
    syn = S.lin(m.syntax)
    rr3 = np.sqrt(rG ** 2 + yG ** 2)
    x = np.clip(rr3 / 900.0, 0, 1)[:, None]
    col[b] = (C["white_hot"] * (1 - x) + C["core"] * x)[b]; br[b] = (0.35 + 1.6 * np.exp(-rr3 / 180.0))[b] * (0.6 + 0.8 * u3[b])
    sc[b] = 1.0 + 0.3 * u5[b]; wt[b] = 0.75
    col[d] = C["old_star"] * 0.9 + syn[d] * 0.1; br[d] = (0.5 + 0.7 * u3[d] ** 3) * (0.4 + 0.9 * np.exp(-rd / 1400.0)); sc[d] = 1.45; wt[d] = 0.55
    col[a] = np.where(u4[a, None] < 0.75, C["arm_blue"], C["ice"]) * 0.88 + syn[a] * 0.12
    br[a] = 0.55 + 2.3 * u3[a] ** 4; sc[a] = 1.15 + 0.5 * u5[a]; wt[a] = 0.75 + 0.25 * u5[a]
    gas = P["gas"]; col[gas] = (np.array([0.22, 0.42, 1.0]) * 0.80 + syn[gas] * 0.20); br[gas] = 0.75; alb[gas] = 0.9
    sc[gas] = 1.6; wt[gas] = 0.45
    col[h] = C["hii"]; br[h] = 0.9 + 2.0 * u3[h] ** 2; sc[h] = 1.2; wt[h] = 0.8; alb[h] = 0.4
    du = P["dust"]; col[du] = C["dust"]; br[du] = 0.006; ab[du] = 1.1 + 0.4 * u3[du]; alb[du] = 0.20; sc[du] = 1.6; wt[du] = 1.0
    col[hl] = C["old_star"]; br[hl] = 0.25 + 0.4 * u3[hl] ** 4; sc[hl] = 1.1
    cc = np.where(u3[cz, None] < 0.6, C["ice"], np.where(u3[cz, None] < 0.85, C["white_hot"], C["old_star"]))
    col[cz] = cc; br[cz] = (0.0015 + 0.6 * u4[cz] ** 30) * (cdist[cz] / 2400.0) ** 2; sc[cz] = 1.0; wt[cz] = 0.9
    col[gidx] = heavens.GAL_COL[ghue] * (0.6 + 0.4 * gcore)[:, None]; br[gidx] = (0.25 + 2.5 * gcore) * (cdist[gidx] / 2400.0) ** 2 * 0.06
    col[caret] = C["white_hot"]; br[caret] = 9.0; sc[caret] = 2.0
    return dict(n=n, part=part, P=P, caret=caret, rG=rG, th=th, yG=yG, strand=strand, lat=lat, rN=rN, thN=thN,
                q=q, pk=pk, ph=ph, pphi=pphi, prho=prho, pil_skin=pil_skin, pil_body=pil_body,
                jets=jets, cdir=cdir, cdist=cdist, d0=d0, dF=dF, fN=fN, cloud=cloud, pD=pD, tanD=tanD, tcool=tcool, col=col, br=br, ab=ab, alb=alb, sc=sc, wt=wt,
                u=(u1, u2, u3, u4, u5), syn=syn)


# ------------------------------------------------------------------------------------------------- the pillars
@functools.lru_cache(maxsize=None)
def pillar_frame():
    """the frame the pillars are composed in: the camera's basis at 2.2 s, centred on the hot heart"""
    return camera_path(2.2).basis()


@functools.lru_cache(maxsize=4)
def pillar_state(t):
    """pillar glyph positions at t, and how squarely each skin glyph faces the heart (its light).
    Each pillar is a tapering, leaning column with a bulbous head, its radius lumpy with a slowly evolving noise:
    the gas billows.  Dust fills the body (opaque, dark letters); a third of the gas is its skin, lit on the side
    that faces the heart and brightest at the head, the way the famous pillars are lit by the stars above them."""
    L = layout(); Rr, Dd, Ff = pillar_frame(); sel = L["pk"] >= 0; k = L["pk"][sel].astype(int)
    pil = np.array(PILLARS, float); h = L["ph"][sel]; phi = L["pphi"][sel]; rho = L["prho"][sel]
    bx, by, bz, hh, rb = (pil[k, j] for j in range(5))
    lean = -np.sign(bx) * 0.07 * hh * h ** 2                                 # heads lean in toward the heart
    sway = 0.45 * rb * np.sin(h * 3.2 + k * 1.7)
    ax_x, ax_y, ax_z = bx + lean + sway, by - hh * h, bz
    rad = rb * (1 - 0.55 * h) + 0.30 * rb * np.exp(-((h - 0.90) / 0.07) ** 2)
    rad *= np.where(h > 0.97, np.sqrt(np.clip((1 - h) / 0.03, 0, 1)), 1)       # a rounded crown
    axis = Rr[None] * ax_x[:, None] + Dd[None] * ax_y[:, None] + Ff[None] * ax_z[:, None]
    dirv = Rr[None] * np.cos(phi)[:, None] + Ff[None] * np.sin(phi)[:, None]
    surf = axis + dirv * rad[:, None]
    lump = 1 + 0.30 * F.noise(surf, t, 380.0, 1.6, 91, 6) + 0.14 * F.noise(surf, t, 140.0, 2.4, 92, 5)   # billowing
    p = axis + dirv * (rad * rho * lump)[:, None]
    p = p + F.curl(p, t, 600.0, 1.2, 93, 4) * 60.0
    to_heart = -p / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-6)
    th_ = to_heart - Dd[None] * (to_heart @ Dd)[:, None]; th_ /= np.maximum(np.linalg.norm(th_, axis=1, keepdims=True), 1e-6)
    side = np.clip((dirv * th_).sum(1), 0, 1)                               # the flank that faces the heart
    crown = F.ss(h, 0.78, 0.97)
    lit = np.clip(side ** 1.3 * (0.25 + 0.75 * h) + 0.9 * crown * (0.4 + 0.6 * side), 0, 1) * np.where(L["pil_skin"][sel], 1.0, 0.6)
    out = np.zeros((L["n"], 3)); out[sel] = p; lit_all = np.zeros(L["n"]); lit_all[sel] = lit
    head = np.zeros(L["n"]); head[sel] = F.ss(h, 0.72, 0.98)
    # the wall: the far side of the cloud, a billowing sheet of lit gas behind the pillars (the old disc's glyphs)
    wl = L["P"]["disk"] | L["P"]["arm"]; wx = (L["q"][wl, 3] - 0.5) * 7600; wy = -3200 + 9000 * L["q"][wl, 4] ** 0.9
    q = np.stack([wx, wy, np.zeros_like(wx)], -1)
    wz = 2600 + 700 * F.noise(q, t, 1500.0, 0.6, 94, 5) + 250 * F.noise(q, t, 500.0, 1.0, 95, 5) + 300 * (L["q"][wl, 2] - 0.5)
    out[wl] = Rr[None] * wx[:, None] + Dd[None] * wy[:, None] + Ff[None] * wz[:, None]
    glow = F.ss(F.noise(q, t, 1100.0, 0.9, 96, 5), -0.35, 0.55)            # its cloudy light
    ragged = 900 * F.noise(q, 0, 900.0, 0, 97, 5)
    edge = F.ss(wy + ragged, -3200, -900) * F.ss(-np.abs(wx) + ragged, -3900, -2300) * (1 - 0.8 * F.ss(wy, 4200, 5800))   # torn edges
    lit_all[wl] = glow * edge * (0.35 + 0.65 * np.exp(-np.hypot(wx, wy + 300) / 3200.0))
    return out, lit_all, head


# ---------------------------------------------------------------------------------- code you can read
def source_lines(pass_no, pick):
    """whole lines of this very file, as glyph ids in reading order with their columns: [(ids, cols, text)].
    pick(text) chooses which lines (text with its indentation)"""
    m = mat(); fi = [i for i, f in enumerate(m.files) if f.endswith("src/origin.py")][0]
    lines = m.texts[fi].split("\n"); ids = np.nonzero((m.file == fi) & (m.passno == pass_no))[0]; ln = m.line[ids]
    out = []
    for l in np.unique(ln):
        if pick(lines[l - 1]):
            g = ids[ln == l]; out.append((g, m.col[g], lines[l - 1]))
    return out


@functools.lru_cache(maxsize=None)
def readable():
    """the glyphs that are meant to be read, and where they go:
      BANG    lines of origin.py thrown straight past the lens by the detonation, each along its own ray, letters
              lying along the line so the smear runs with the text and it stays legible
      MACRO   one line, `def ignite(t, r):`, that sweeps across the frame as the arms light: the "that's code" beat
      STREAM  a tidal stream of stars in front of the lens at the end: lines of the galaxy's own maths, large and
              sharp in the foreground while the galaxy racks out of focus behind them
      STARS   three foreground stars (asterisks from the code) at three depths, the nearest crossing the lens"""
    m = mat(); L = layout(); g = np.random.default_rng(31)
    adv = lambda sc: S.ADVANCE * S.FS * sc
    # ---- BANG
    def ok(txt):
        st = txt.strip(); return (26 <= len(st) <= 58 and not st.startswith(("#", '"')) and ("(" in st or "=" in st)
                                  and sum(c.isalpha() for c in st) > 12)
    lines = source_lines(0, ok)
    lines = [lines[i] for i in np.linspace(0, len(lines) - 1, min(14, len(lines))).astype(int)]
    b_ids, b_off, b_line = [], [], []
    for j, (ids, cols, txt) in enumerate(lines):
        b_ids.append(ids); b_off.append(cols - cols.min()); b_line.append(np.full(len(ids), j))
    b_ids, b_off, b_line = np.concatenate(b_ids), np.concatenate(b_off).astype(float), np.concatenate(b_line)
    nl = len(lines); ang = g.uniform(-0.75, 0.75, nl) + np.where(np.arange(nl) % 2 == 0, -np.pi / 2, np.pi / 2)   # up and down
    rad = g.uniform(420, 760, nl); dur = 0.70 + 0.50 * g.permutation(nl) / nl  # each line's time to reach the lens
    ox, oy = rad * np.cos(ang), rad * np.sin(ang) * 1.3
    colmax = np.array([b_off[b_line == j].max() for j in range(nl)])
    b_off = b_off - colmax[b_line] / 2                                   # each line centred on its own path
    bang = dict(ids=b_ids, off=b_off * adv(5.0), line=b_line, ox=ox, oy=oy, dur=dur, scale=5.0)
    # ---- MACRO
    ids, cols, txt = source_lines(1, lambda x: x.startswith("def ignite("))[0]
    macro = dict(ids=ids, off=(cols - cols.min() - (cols.max() - cols.min()) / 2) * adv(4.4), scale=4.4)
    # ---- STREAM: the galaxy's own maths
    want = ("def omega(r):", '    """the rotation curve', "    return 0.16 *", "def galaxy_pos(t):",
            '    """every glyph at its place', "    L = layout(); thg", "    return np.stack([L[\"rG\"]")
    rows = []
    for w in want:
        got = source_lines(1, lambda x, w=w: x.startswith(w))
        if got: rows.append(got[0])
    s_ids, s_x, s_row = [], [], []
    for r, (ids, cols, txt) in enumerate(rows):
        s_ids.append(ids); s_x.append(cols * adv(1.7)); s_row.append(np.full(len(ids), r))
    stream = dict(ids=np.concatenate(s_ids), x=np.concatenate(s_x), row=np.concatenate(s_row).astype(float), scale=1.7)
    # ---- STARS: asterisks, placed by where they should be on screen at the end, and how near
    cam = camera_path(7.4); Rb = cam.basis(); f = cam.focal
    own = np.isin(np.arange(m.n), CO.ids_of("origin.py")) & (m.passno == m.passno.max() - 1)
    st_ids = np.nonzero((m.ch == "*") & own & ~L["P"]["bulge"])[0][-3:]    # three asterisks of this file
    spots = [(1180, 760, 230), (110, 470, 1150), (860, 300, 2700)]      # screen x, y at 5.0 s, depth
    st_pos = np.array([cam.pos + Rb[2] * d + Rb[0] * (x - S.DW / 2) * d / f + Rb[1] * (y - S.DH / 2) * d / f for x, y, d in spots])
    stars = dict(ids=st_ids, pos=st_pos, power=np.array([700.0, 160.0, 90.0]))
    # the stream's place: rows across the lower frame, the left end nearest, so it runs from sharp into soft
    X = -380 + stream["x"]; Y = 105 + stream["row"] * 1.32 * S.FS * 1.7 + 0.00012 * (X - 200) ** 2
    Z = 720 + 0.32 * X
    stream_pos = cam.pos + Rb[0] * X[:, None] + Rb[1] * Y[:, None] + Rb[2] * Z[:, None]
    special = np.zeros(L["n"], bool)
    for ids in (b_ids, macro["ids"], stream["ids"], st_ids): special[ids] = True
    return dict(bang=bang, macro=macro, stream=stream, stars=stars, special=special,
                stream_pos=stream_pos, stream_drift=Rb[0] * 30.0, stream_up=-Rb[1], stream_tan=Rb[0])


# ------------------------------------------------------------------------------------------------------- motion
def galaxy_pos(t):
    """every glyph at its place in the turning galaxy"""
    L = layout(); thg = L["th"] + omega(L["rG"]) * (CO.spin_time(t) - T_REF)
    return np.stack([L["rG"] * np.cos(thg), L["yG"], L["rG"] * np.sin(thg)], -1), thg


def expansion(t):
    """how far out of the caret each glyph has come, 0 .. 1 (overshooting a touch, then settling)"""
    L = layout(); tau = max(t - T_BANG, 0.0)
    k = 1.0 / (0.20 + 0.25 * L["u"][4])                               # every glyph its own speed
    return 1 - np.exp(-k * tau) * (1 + 0.0 * tau)


def nebula_pos(t):
    """the cloud: the shell flying out of the caret and slowing, its glyphs drawn onto filaments as it goes"""
    L = layout(); e = expansion(t)
    tau = max(t - T_BANG, 0.0)
    grow = F.ss(tau, -0.04, 0.14)                                           # the filaments are there from the start
    d = L["d0"] + (L["dF"] - L["d0"]) * grow; d /= np.linalg.norm(d, axis=1, keepdims=True)
    c, s_ = np.cos(0.08 * tau), np.sin(0.08 * tau)                           # the whole cloud turns, slowly
    d = np.stack([c * d[:, 0] - s_ * d[:, 2], d[:, 1], s_ * d[:, 0] + c * d[:, 2]], -1)
    r = L["rN"] * e * (1 + 0.04 * tau)
    p = d * r[:, None]
    du = L["P"]["dust"]; pd = L["pD"][du] * e[du, None]
    p[du] = np.stack([c * pd[:, 0] - s_ * pd[:, 2], pd[:, 1], s_ * pd[:, 0] + c * pd[:, 2]], -1)
    if grow > 0:                                                             # and churns
        p = p + F.curl(p, t, 1100, 0.4, 44, 4) * (120 * grow)
    # the half of the shell that flew toward us keeps going, past and behind the lens: what is left is a backdrop
    Ff = pillar_frame()[2]; front = F.ss(-(d * Ff).sum(1), 0.05, 0.45) * (~L["P"]["bulge"] & ~du)
    p = p * (1 + 1.5 * front * F.ss(tau, 0.25, 1.3))[:, None]
    # the pillars condense out of the cloud
    sel = (L["pk"] >= 0) | L["P"]["disk"] | L["P"]["arm"]; wp = F.ss(tau, 0.35, 1.25)
    if wp > 0:
        pp = pillar_state(t)[0]; p[sel] = p[sel] * (1 - wp) + pp[sel] * wp
    cz = L["P"]["cosmos"]
    p[cz] = L["cdir"][cz] * (L["cdist"][cz] * (1 - np.exp(-tau / 0.30)))[:, None]
    return p


def collapse_weight(t):
    """0 in the cloud, 1 in the galaxy: the inside falls first"""
    L = layout(); x = np.clip(L["rG"] / RG, 0, 1.2)
    t0 = 2.75 + DT + 0.75 * x + 0.12 * L["u"][1]
    return F.sss((t - t0) / 1.05)


def positions(t):
    L = layout(); n = L["n"]
    if t < T_BANG:
        return np.zeros((n, 3))
    if t > 6.5:                                                          # formed: the galaxy alone
        out = galaxy_pos(t)[0]; cz = L["P"]["cosmos"]
        out[cz] = L["cdir"][cz] * L["cdist"][cz, None]
        return out
    pn = nebula_pos(t)
    w = collapse_weight(t)
    if not np.any(w > 0): return pn
    pg, thg = galaxy_pos(t)
    # spiral in: interpolate in cylindrical coordinates, so each glyph swirls forward as it falls
    rn = np.hypot(pn[:, 0], pn[:, 2]); tn = np.arctan2(pn[:, 2], pn[:, 0])
    dth = (thg - tn - 1.4 + np.pi) % TAU - np.pi + 1.4
    rr = rn + (L["rG"] - rn) * w; tt = tn + dth * w; yy = pn[:, 1] + (L["yG"] - pn[:, 1]) * w ** 1.3
    out = np.stack([rr * np.cos(tt), yy, rr * np.sin(tt)], -1)
    cz = L["P"]["cosmos"]; out[cz] = pn[cz]
    return out


# ------------------------------------------------------------------------------------------------------ camera
def camera_path(t):
    """the film's camera (lens.py), without the opener's focus pulls"""
    return lens.camera(t)


def camera(t):
    """the path, plus the last move: focus racks from the galaxy to the stream of code just in front of the lens"""
    cam = camera_path(t)
    wb = float(F.sss((t - 0.62) / 0.25) * (1 - F.sss((t - 1.4) / 0.6)))             # hold the thrown lines in focus
    if wb > 0:
        cam.focus = cam.focus * (1 - wb) + 0.55 * float((-cam.pos) @ cam.basis()[2]) * wb
    wm = float(F.sss((t - 2.8 - DT) / 0.4) * (1 - F.sss((t - 3.75 - DT) / 0.4)))   # pull focus onto `def ignite`
    if wm > 0:
        z = 860 - 260 * np.clip((t - 3.0 - DT) / 0.95, 0, 1)
        cam.focus = cam.focus * (1 - wm) + z * wm
    w = float(F.sss((t - 6.5) / 0.6) * (1 - F.ss(t, 7.6, 8.2)))       # rack to the stream, then let it go
    if w > 0:
        RD = readable(); c = RD["stream_pos"].mean(0) + RD["stream_drift"] * (t - 6.0)
        d = float((c - cam.pos) @ cam.basis()[2])
        cam.focus = cam.focus * (1 - w) + d * w; cam.aperture = cam.aperture * (1 - w) + 7.0 * w
    return cam


# -------------------------------------------------------------------------------------------------------- light
def blackbody(T):
    """white-hot through gold, orange and deep red to the violet glow of the cooled gas, for T 1 .. 0"""
    return F.ramp(T, [0.0, 0.12, 0.28, 0.46, 0.68, 0.86, 1.0],
                  [C["violet"], C["ember"], C["orange"] * 0.9, C["gold"], np.array([1.0, 0.86, 0.62]), C["white_hot"],
                   np.array([0.50, 0.68, 1.0])])                               # hotter than white: blue-white


def ignite(t, r):
    """star formation, a beat behind the collapse: the arms light from the inside out"""
    return F.sss((t - 3.25 - DT - 0.9 * np.clip(r / RG, 0, 1) - 0.15 * layout()["u"][1]) / 0.6)


def light(t):
    """per glyph: emit (N,3), absorb, albedo, scale, weight"""
    L = layout(); n = L["n"]; caret = L["caret"]; u1, u2, u3, u4, u5 = L["u"]
    emit = np.zeros((n, 3), np.float32); absorb = np.zeros(n, np.float32); albedo = np.zeros(n, np.float32)
    scale = L["sc"].copy(); weight = L["wt"].copy()
    if t < T_BANG:                                                       # the void: one caret, blinking
        blink = 1.0 if (t % 0.6) < 0.32 or t >= 0.45 else 0.0
        blink *= F.ss(t, 0.0, 0.06)
        heat = F.ss(t, T_KEY, T_BANG)                                     # the key: it draws in and goes white
        c = S.lin(S.CARET) * (1 - heat) + C["white_hot"] * heat
        emit[caret] = c * (3.5 + 30 * heat ** 3) * blink
        scale[caret] = 4.6 * (1 - 0.35 * heat); weight[caret] = 0.5 + 0.5 * heat
        return emit, absorb, albedo, scale, weight
    tau = t - T_BANG
    if t > 6.6:                                                          # formed: the galaxy's own light only
        P = L["P"]; cz = P["cosmos"]
        col = L["col"].copy(); br = L["br"] * (0.35 + 0.65 * ignite(t, L["rG"])); br[cz] = L["br"][cz]
        absorb, albedo = L["ab"].copy(), L["alb"].copy(); scale, weight = L["sc"].copy(), L["wt"].copy()
        return _readable_light(t, tau, L, col, br, absorb, albedo, scale, weight)
    # ---- the cloud's light: black-body cooling, the flash on top
    T = np.exp(-tau / L["tcool"]) * (0.85 + 0.3 * u3)
    T = np.clip(np.where(L["P"]["bulge"], T * 1.25, T * 0.50), 0, 1)       # the core blue-white, the shell gold-orange
    flash = 12.0 * np.exp(-tau / 0.035) + 0.6 * np.exp(-tau / 0.08)
    neb_col = blackbody(T) * 0.9 + L["syn"] * 0.10 * (1 - T[:, None])
    neb_br = (0.04 + 2.2 * L["cloud"]) * (0.5 + 0.7 * u4 ** 2) * (0.35 + 0.65 * F.ss(tau, 0.05, 0.9)) + 1.0 * T ** 2 + flash
    early = 1 - F.ss(tau, 0.25, 0.6)                                            # in the blast, light only the filaments
    neb_br = neb_br * (1 - early * (1 - L["jets"]))
    back = F.ss((L["d0"] @ pillar_frame()[2]), -0.1, 0.5) * ~L["P"]["bulge"]   # the far wall of the cloud, behind the pillars
    neb_br = neb_br + (0.5 + 1.2 * L["cloud"]) * back * F.ss(tau, 0.4, 1.2)
    heart = np.exp(-L["rN"] / 160.0)                                           # the proto-core: compact, white-hot
    neb_br = np.where(L["P"]["bulge"], 0.5 + 1.1 * T ** 2 + 14.0 * heart * F.ss(tau, 0.2, 0.8) + flash, neb_br)
    neb_col = np.where((L["P"]["bulge"] & (heart > 0.3))[:, None], C["white_hot"] * 0.7 + C["gold"] * 0.3, neb_col)
    P = L["P"]; cz = P["cosmos"]; du = P["dust"]
    # dust condenses out of the cooling shell as it passes deep red
    dust_on = F.ss(tau, 0.45, 1.1)
    neb_ab = np.where(du, (1.3 + 0.8 * u3) * dust_on, 0.0)
    neb_br = np.where(du, neb_br * (1 - 0.97 * dust_on), neb_br)
    neb_alb = np.where(du, 0.25, np.where(P["gas"] | P["arm"], 0.5, 0.2)) * F.ss(tau, 0.3, 1.0)
    neb_sc = np.where(du, 2.4, np.where(P["bulge"], 1.3, 2.3)) * (1 + 0.4 * np.exp(-tau / 0.3))
    neb_wt = np.where(du, 1.0, np.clip(0.3 + 0.7 * T, 0, 1))
    # the cosmos: hot streaks that end as far stars
    neb_col[cz] = (blackbody(T[cz]) * np.exp(-tau / 0.4) + L["col"][cz] * (1 - np.exp(-tau / 0.4)))
    neb_br[cz] = L["br"][cz] * (0.2 + 0.8 * F.ss(tau, 0.2, 1.2)) + flash * 0.5 * (u4[cz] > 0.7)
    # ---- the pillars: dark dust bodies, skins lit gold on the side that faces the heart, brightest at the head
    pil = L["pk"] >= 0
    if tau > 0.3:
        _, lit, head = pillar_state(t); wp = F.ss(tau, 0.35, 1.25)
        skin = L["pil_skin"]; body = L["pil_body"]
        scol = F.ramp(lit, [0.0, 0.35, 0.7, 1.0], [C["violet"] * 0.5, C["ember"], C["orange"], np.array([1.0, 0.78, 0.45])])
        sbr = 0.04 + 7.0 * lit ** 1.6 * (0.5 + 0.5 * head)
        neb_col[skin] = neb_col[skin] * (1 - wp) + scol[skin] * wp; neb_br[skin] = neb_br[skin] * (1 - wp) + sbr[skin] * wp
        neb_ab = np.where(body, (2.0 + 0.6 * u3) * F.ss(tau, 0.45, 1.2), neb_ab)
        neb_br = np.where(body, neb_br * (1 - wp) + (0.02 + 0.35 * lit * head) * wp, neb_br)
        neb_col[body] = C["dust"] * 0.8 + np.array([1.0, 0.5, 0.2]) * 0.2
        neb_sc = np.where(body, 2.6, np.where(skin, 2.2, neb_sc))
        neb_wt = np.where(skin, 0.55 + 0.45 * lit, neb_wt)
        wl = L["P"]["disk"] | L["P"]["arm"]                               # the wall behind them
        wcol = F.ramp(lit, [0.0, 0.3, 0.6, 1.0], [C["violet"] * 0.8, np.array([0.85, 0.18, 0.42]), C["orange"], np.array([1.0, 0.80, 0.50])])
        neb_col[wl] = neb_col[wl] * (1 - wp) + wcol[wl] * wp
        neb_br[wl] = neb_br[wl] * (1 - wp) + (0.10 + 2.0 * lit[wl] ** 1.2) * wp
        neb_sc = np.where(wl, 2.5, neb_sc); neb_wt = np.where(wl, 0.75, neb_wt)
        neb_alb = np.where(body, 0.05, np.where(skin, 0.12, neb_alb))
    # ---- into the galaxy: the collapse weight, star formation a beat behind it
    w = collapse_weight(t)
    ign = ignite(t, L["rG"])
    gcol = L["col"]; gbr = L["br"] * (0.35 + 0.65 * ign)
    ww = w[:, None]
    col = neb_col * (1 - ww) + gcol * ww
    br = neb_br * (1 - w) + gbr * w
    absorb = (neb_ab * (1 - w) + L["ab"] * w).astype(np.float32)
    albedo = (neb_alb * (1 - w) + L["alb"] * w).astype(np.float32)
    scale = (neb_sc * (1 - w) + L["sc"] * w).astype(np.float32)
    weight = (neb_wt * (1 - w) + L["wt"] * w).astype(np.float32)
    col[cz] = neb_col[cz]; br[cz] = neb_br[cz]
    return _readable_light(t, tau, L, col, br, absorb, albedo, scale, weight)


def _readable_light(t, tau, L, col, br, absorb, albedo, scale, weight):
    """the caret, and the glyphs meant to be read, on top of the cloud's or the galaxy's light"""
    caret = L["caret"]; u1, u2, u3, u4, u5 = L["u"]
    # the caret: the brightest thing in the universe, and then its centre
    br[caret] = 30 * np.exp(-tau / 0.2) + 9.0
    emit = (col * br[:, None]).astype(np.float32)
    # ---- the glyphs meant to be read
    RD = readable()
    b = RD["bang"]["ids"]                                               # the lines thrown past the lens
    wb = F.ss(tau, 0.0, 0.04) * (1 - F.ss(t, 1.7, 1.85))
    back = F.ss(t, 2.3, 2.7)                                            # ... later, quietly, part of the cloud again
    emit[b] = emit[b] * back + (np.array([1.0, 0.86, 0.62]) * 1.3 * wb)[None]
    scale[b] = np.where(wb > 0, RD["bang"]["scale"], scale[b]); weight[b] = np.where(wb > 0, 0.5, weight[b])
    absorb[b] *= back; albedo[b] *= back
    mc = RD["macro"]["ids"]                                             # def ignite(t, r):
    on = F.ss(t, 3.0 + DT, 3.08 + DT) * (1 - F.ss(t, 3.87 + DT, 3.95 + DT)); off = (1 - F.ss(t, 2.85 + DT, 3.0 + DT)) + F.ss(t, 4.3 + DT, 4.6 + DT)
    emit[mc] = emit[mc] * min(off, 1) + (np.array([1.0, 0.88, 0.66]) * 2.8 * on)[None]
    if on > 0: scale[mc] = RD["macro"]["scale"]; weight[mc] = 0.8; absorb[mc] = 0; albedo[mc] = 0
    sm = RD["stream"]["ids"]; ws = float(F.sss((t - 3.55 - DT) / 0.85))      # the stream of the galaxy's own maths
    if ws > 0:
        scol = (C["ice"] * 0.55 + L["syn"][sm] * 0.45) * 2.6
        emit[sm] = emit[sm] * (1 - ws) + scol * ws; scale[sm] = scale[sm] * (1 - ws) + RD["stream"]["scale"] * ws
        weight[sm] = 0.6; absorb[sm] = 0; albedo[sm] = 0
        emit[sm] *= 1 - F.ss(t, 7.35, 7.8)                              # ... and let it go before the dive
    st = RD["stars"]                                                    # three foreground stars, three depths
    emit[st["ids"]] = np.array([1.0, 0.90, 0.80])[None] * (st["power"] * F.ss(t, 3.5 + DT, 4.1 + DT) * (1 - F.sss((t - 7.6) / 0.7)))[:, None]
    absorb[st["ids"]] = 0; albedo[st["ids"]] = 0; scale[st["ids"]] = 1.4; weight[st["ids"]] = 1.0
    return emit, absorb, albedo, scale, weight


def bang_pose(t):
    """the thrown lines (positions, and the world direction each lies along).  They ride the shock front out with
    the retreating lens: each starts at the caret on the lens axis and runs, easing in, to a point beside the lens,
    so it grows slowly enough to be read and only whips past at the end."""
    b = readable()["bang"]; j = b["line"]; cam = camera(t); Rb = cam.basis()
    c0 = -cam.pos                                                        # the caret, seen from the lens
    x = np.clip((t - T_BANG) / b["dur"][j], 0, None); s_ = x ** 1.5
    aim = Rb[0][None] * b["ox"][j][:, None] + Rb[1][None] * b["oy"][j][:, None]
    rel = c0[None] * (1 - s_)[:, None] + aim * s_[:, None]
    # each line lies broadside to the lens, across its own direction of flight, reading left to right
    sgn = np.where(b["oy"][j] < 0, 1.0, -1.0)[:, None]
    d = (Rb[0][None] * (-b["oy"][j])[:, None] + Rb[1][None] * b["ox"][j][:, None]) * sgn
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    grow = np.clip(s_ / 0.12, 0, 1)[:, None]                              # born as a point in the caret
    return cam.pos[None] + rel + d * (b["off"][:, None] * grow), d


def all_positions(t):
    """positions, with the glyphs meant to be read put where they can be read"""
    p = positions(t); RD = readable()
    st = RD["stars"]; p[st["ids"]] = st["pos"]
    b = RD["bang"]
    if T_BANG <= t < 2.25:                                              # BANG: lines riding the shock front
        w = 1 - F.ss(t, 1.9, 2.2)
        p[b["ids"]] = p[b["ids"]] * (1 - w) + bang_pose(t)[0] * w
    mc = RD["macro"]
    if 3.0 + DT <= t < 3.95 + DT:                                       # MACRO: alongside the rising camera
        cam = camera(t); Rb = cam.basis(); u = (t - 3.0 - DT) / 0.95
        xs, ys, z = 1750 - 2550 * u, 650 - 90 * u, 860 - 260 * u
        c = cam.pos + Rb[2] * z + Rb[0] * (xs - S.DW / 2) * z / cam.focal + Rb[1] * (ys - S.DH / 2) * z / cam.focal
        p[mc["ids"]] = c[None] + Rb[0][None] * mc["off"][:, None]
    sm = RD["stream"]; ws = float(F.sss((t - 3.55 - DT) / 0.85))
    if ws > 0:                                                          # STREAM: in front of the lens at the end
        tgt = RD["stream_pos"] + RD["stream_drift"][None] * (t - 6.0)
        arc = np.sin(np.pi * ws) * 400.0
        p[sm["ids"]] = p[sm["ids"]] * (1 - ws) + tgt * ws + RD["stream_up"][None] * arc
    return p


def look(t):
    tau = t - T_BANG
    lk = Look(exposure=1.0, haze=0.06, haze_gas=1.1, ray_occlusion=0.004, haze_color=np.array([1.0, 0.93, 0.88]), rays=0.0,
              ray_decay=0.992, ray_threshold=RAYCAP, lights=[(np.zeros(3), 1.0)], irradiance=1.2, dust=1.0,
              glare=0.06, streak=0.10, streak_threshold=3.0, halation=0.10, halation_threshold=0.8, ca=1.6,
              grain=0.030, vignette=0.30, saturation=1.05, warm=0.6)
    if t < T_BANG:
        lk.haze = 0.0; lk.haze_gas = 0.0; lk.exposure = 1.0; lk.streak = 0.06; lk.streak_threshold = 1.5
        return lk
    lk.rays = 0.25 + 2.0 * F.ss(tau, 0.9, 1.7); lk.streak = 0.06                          # the shafts arrive with the dust
    lk.exposure = (0.75 + 1.25 * F.ss(tau, 0.6, 2.0)) * (1 - 0.94 * np.exp(-tau / 0.30)) * (1 - 0.6 * np.exp(-tau / 0.07))   # the iris clamps on the flash
    lk.haze *= F.ss(tau, 0.1, 0.7); lk.haze_gas *= F.ss(tau, 0.1, 0.7)
    # the galaxy's own light: clear space, a thin haze about the core, long anamorphic streaks on the near stars
    gal = Look(exposure=1.0, haze=0.0, haze_gas=0.9, haze_color=np.array([1.0, 0.92, 0.85]), rays=0.25,
               ray_decay=0.982, ray_threshold=RAYCAP, lights=lk.lights, irradiance=1.2, dust=1.0,
               glare=0.025, streak=0.16, streak_threshold=6.0, halation=0.12, halation_threshold=1.0, ca=1.6,
               grain=0.030, vignette=0.30, saturation=1.08, warm=0.6)
    w = float(F.sss((t - 3.0 - DT) / 1.2))
    return lk.lerp(gal, w) if w > 0 else lk
    return lk


def frame(t):
    """the Frame the renderer draws at time t"""
    m = mat(); L = layout()
    pos = all_positions(t); prev = all_positions(t - SHUTTER)
    emit, absorb, albedo, scale, weight = light(t)
    cam, pcam = camera(t), camera(t - SHUTTER)
    # once the shell has passed the lens, the gas right in front of it is kept dim: the eye goes through it
    wn = float(F.ss(t - T_BANG, 0.08, 0.35))
    if wn > 0:
        dist = np.linalg.norm(pos - cam.pos, axis=1); near = 1 - wn * (1 - F.ss(dist, 500, 2200))
        near[readable()["special"]] = 1; emit = emit * near[:, None].astype(np.float32)
    # roll: in flight a glyph lies along its own streak; in the galaxy a strand's glyphs lie along the spiral
    x, y, _ = cam.project(pos); px, py, _ = pcam.project(prev)
    ang = np.arctan2(y - py, x - px); ang = (ang + np.pi / 2) % np.pi - np.pi / 2
    spd = np.clip(np.hypot(x - px, y - py) / 25.0, 0, 1)
    roll = ang * spd
    du = L["P"]["dust"]                                                  # ribbon text follows its ribbon
    tau = max(t - T_BANG, 0.0); c, s_ = np.cos(0.08 * tau), np.sin(0.08 * tau); td = L["tanD"][du]
    td = np.stack([c * td[:, 0] - s_ * td[:, 2], td[:, 1], s_ * td[:, 0] + c * td[:, 2]], -1)
    xd, yd, _ = cam.project(pos[du] + td * 20)
    ra = np.arctan2(yd - y[du], xd - x[du]); ra = (ra + np.pi / 2) % np.pi - np.pi / 2
    wd = F.ss(tau, 0.3, 1.0); roll[du] = roll[du] * (1 - wd) + ra * wd
    if t > 2.9 + DT:
        thg = L["th"] + omega(L["rG"]) * (CO.spin_time(t) - T_REF); r = L["rG"]
        dth = -1 / (np.maximum(r, 50) * np.tan(PITCH))
        tan = np.stack([np.cos(thg) - r * np.sin(thg) * dth, np.zeros_like(r), np.sin(thg) + r * np.cos(thg) * dth], -1)
        tan /= np.linalg.norm(tan, axis=1, keepdims=True)
        x2, y2, _ = cam.project(pos + tan * 20)
        sa = np.arctan2(y2 - y, x2 - x); sa = (sa + np.pi / 2) % np.pi - np.pi / 2
        ws = np.where(L["strand"], collapse_weight(t), 0.0)
        roll = roll * (1 - ws) + sa * ws
    # the glyphs meant to be read lie along their own lines
    RD = readable()
    def lay(ids, tan, w):
        x1, y1, _ = cam.project(pos[ids]); x2, y2, _ = cam.project(pos[ids] + tan * 20)
        a = np.arctan2(y2 - y1, x2 - x1); a = (a + np.pi / 2) % np.pi - np.pi / 2
        roll[ids] = roll[ids] * (1 - w) + a * w
    if T_BANG <= t < 2.25: lay(RD["bang"]["ids"], bang_pose(t)[1], 1 - F.ss(t, 1.9, 2.2))
    if 3.0 + DT <= t < 3.95 + DT: lay(RD["macro"]["ids"], cam.basis()[0][None], 1.0)
    ws = float(F.sss((t - 3.55 - DT) / 0.85))
    if ws > 0: lay(RD["stream"]["ids"], RD["stream_tan"][None], ws)
    # the light sources of the god rays: the hot heart
    ray = (40.0 * np.where(L["P"]["bulge"], np.exp(-np.sqrt(L["rG"] ** 2 + L["yG"] ** 2) / 300.0), 0.0)).astype(np.float32)
    return Frame(ray=ray, pos=pos, prev=prev, emit=emit, absorb=absorb, albedo=albedo, weight=weight, scale=scale,
                 roll=roll.astype(np.float32), cid=atlas_ids(), italic=m.italic, hash=m.hash, camera=cam, prev_camera=pcam,
                 look=look(t), t=t)
