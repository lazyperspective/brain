"""light.py -- light transport from glyphs: the aurora lights the land, the mist and the water.

Every auroral glyph is an emitter.  aurora.py groups them into a few hundred clusters (position, radiant power in
linear rgb); here those clusters do the work light does:

  irradiance()  for every glyph of land: the light arriving from every cluster, by the cosine law and the inverse
                square, and shadowed by the land's own horizon (terrain.py stores, for each glyph, how high the
                skyline stands in sixteen directions).  Snow facing the green curtain turns green; snow facing up
                into the corona turns violet; a slope turned away stays dark.  The cabin's window is one more light.
  inscatter()   single scattering in the air: an exponential layer of mist on the water and a thin valley haze.
                For each pixel, the transmittance to whatever it sees (land, water, or nothing), and the light the
                mist scatters toward the lens from every cluster through a forward-scattering Henyey-Greenstein phase,
                plus the cabin's lamp, integrated in closed form along the ray.  The mist glows where the light is.
"""
import math
import numpy as np
from numba import njit, prange

MIST = (0.00045, 26.0)                           # density at the water (per metre) and scale height of the low mist
HAZE = (0.000022, 900.0)                         # the valley's haze
G_PHASE = 0.55                                   # forward scattering


@njit(cache=True, fastmath=True)
def irradiance(P, Nrm, Hor, LP, LPhi, lamp, lamp_phi, lamp_n):
    n = P.shape[0]; K = LP.shape[0]; naz = Hor.shape[1]
    E = np.zeros((n, 3), np.float32)
    for i in range(n):
        px, py, pz = P[i, 0], P[i, 1], P[i, 2]
        nx, ny, nz = Nrm[i, 0], Nrm[i, 1], Nrm[i, 2]
        er = 0.0; eg = 0.0; eb = 0.0
        for k in range(K):
            dx = LP[k, 0] - px; dy = LP[k, 1] - py; dz = LP[k, 2] - pz
            r2 = dx * dx + dy * dy + dz * dz + 0.04; r = math.sqrt(r2)
            c = (nx * dx + ny * dy + nz * dz) / r
            if c <= 0.0: continue
            hr = math.sqrt(dx * dx + dz * dz)
            az = math.atan2(dx, dz)
            if az < 0: az += 2 * math.pi
            a = az / (2 * math.pi) * naz; i0 = int(a) % naz; f = a - int(a); i1 = (i0 + 1) % naz
            hz = Hor[i, i0] * (1 - f) + Hor[i, i1] * f
            vis = (dy / max(hr, 1e-6) - hz) / 0.06 + 0.5
            if vis <= 0.0: continue
            if vis > 1.0: vis = 1.0
            w = c * vis / r2
            er += LPhi[k, 0] * w; eg += LPhi[k, 1] * w; eb += LPhi[k, 2] * w
        # the cabin's lamp: a point light shining out through a window that faces lamp_n
        dx = lamp[0] - px; dy = lamp[1] - py; dz = lamp[2] - pz
        r2 = dx * dx + dy * dy + dz * dz + 4.0; r = math.sqrt(r2)
        c = (nx * dx + ny * dy + nz * dz) / r
        if c > 0 and r < 400:
            face = max(-(lamp_n[0] * dx + lamp_n[1] * dy + lamp_n[2] * dz) / r, 0.0) * 0.9 + 0.1
            w = c * face / r2
            er += lamp_phi[0] * w; eg += lamp_phi[1] * w; eb += lamp_phi[2] * w
        E[i, 0] = er; E[i, 1] = eg; E[i, 2] = eb
    return E


@njit(cache=True, fastmath=True)
def _tau(rho, Hs, y0, dy, D):
    """optical depth of an exponential layer along a ray from height y0 with vertical direction dy, over length D"""
    if abs(dy) * D < 1e-3 * Hs:
        return rho * math.exp(-y0 / Hs) * D
    return rho * Hs / dy * (math.exp(-y0 / Hs) - math.exp(-(y0 + dy * D) / Hs))


@njit(cache=True, fastmath=True)
def inscatter(o, dirs, depth, LP, LPhi, lamps, lamp_phis, dens):
    """per pixel ray: (transmittance, in-scattered radiance rgb).  depth < 0 means the ray escapes to the sky.
    lamps (K,3) and lamp_phis (K,3) are point lights near the ground whose airlight is integrated in closed form;
    dens = (mist density, mist scale height, haze density, haze scale height)."""
    n = dirs.shape[0]
    T = np.empty(n, np.float32); L = np.zeros((n, 3), np.float32)
    K = LP.shape[0]
    g = G_PHASE; g2 = g * g
    for i in range(n):
        dx, dy, dz = dirs[i, 0], dirs[i, 1], dirs[i, 2]
        D = depth[i]
        if D < 0: D = 60000.0
        t1 = _tau(dens[0], dens[1], o[1], dy, D); t2 = _tau(dens[2], dens[3], o[1], dy, D)
        tr = math.exp(-(t1 + t2))
        T[i] = tr
        # the sky's light scattered toward us (light from far clusters is the same all along the ray)
        sr = 0.0; sg = 0.0; sb = 0.0
        for k in range(K):
            lx = LP[k, 0] - o[0]; ly = LP[k, 1] - o[1]; lz = LP[k, 2] - o[2]
            r2 = lx * lx + ly * ly + lz * lz; r = math.sqrt(r2)
            c = -(dx * lx + dy * ly + dz * lz) / r            # angle between light travel and view
            ph = (1 - g2) / (4 * math.pi * (1 + g2 + 2 * g * c) ** 1.5)
            w = ph / r2
            sr += LPhi[k, 0] * w; sg += LPhi[k, 1] * w; sb += LPhi[k, 2] * w
        # the haze's share of the scattering is molecular and fine aerosol: it favours blue (Rayleigh, 1/lambda^4)
        s = 1.0 - tr; fh = t2 / max(t1 + t2, 1e-12)
        L[i, 0] = sr * s * (1 - 0.35 * fh); L[i, 1] = sg * s * (1 - 0.15 * fh); L[i, 2] = sb * s * (1 + 0.9 * fh)
        # the lamps: closed form of  integral rho / d(s)^2 ds  along the ray (density taken at each lamp's height)
        for m in range(lamps.shape[0]):
            qx = lamps[m, 0] - o[0]; qy = lamps[m, 1] - o[1]; qz = lamps[m, 2] - o[2]
            s0 = qx * dx + qy * dy + qz * dz
            h2 = qx * qx + qy * qy + qz * qz - s0 * s0
            h = math.sqrt(max(h2, 0.04))
            rho = dens[0] * math.exp(-max(lamps[m, 1], 0.0) / dens[1]) + dens[2]
            I = (math.atan((D - s0) / h) - math.atan(-s0 / h)) / h
            damp = math.exp(-rho * max(s0, 0.0))
            k2 = rho * I * damp / (4 * math.pi)
            L[i, 0] += lamp_phis[m, 0] * k2; L[i, 1] += lamp_phis[m, 1] * k2; L[i, 2] += lamp_phis[m, 2] * k2
    return T, L
