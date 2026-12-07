"""shot.py -- one exposure of one world: glyph sets in, linear light and a depth buffer out.

A world adds its glyph sets to a Frame, each SOLID (a surface: it hides what is behind it) or LIGHT (rain, spray,
dust, beams, emitters: it adds, but is hidden by the surfaces in front of it).  render() then:

  1. splats every solid glyph into a quarter-size depth buffer as a small disc in its own tangent plane;
  2. drops every glyph that the buffer says is behind a nearer surface (a fraction, five tests per glyph, so letters
     at a silhouette fade instead of popping) -- after which everything left simply adds as light;
  3. draws through the lens: each glyph's circle of confusion (camera.coc) sends it either to the sharp layer (with
     mild defocus drawn from a coarser atlas level) or, split between the two nearest, into one of six defocus layers
     drawn at half or quarter size and convolved with an oval disc that has a slightly bright rim -- the anamorphic
     bokeh.  Focus pulls are just the camera's focus moving.
Fog is applied per glyph by its own distance (volume.transmittance), so far glyphs sink into the air exactly.
"""
import functools
import numpy as np
import cv2
from . import style as S, raster as R, volume as V

BINS = [1.6, 3.2, 6.4, 12.8, 25.6, 51.2]          # bokeh radii in render pixels
BIN_SCALE = [0.5, 0.5, 0.5, 0.25, 0.25, 0.125]


@functools.lru_cache(maxsize=64)
def kernel(r):
    """an oval disc (taller than wide, as an anamorphic lens draws it) with a slightly bright rim, unit sum"""
    rx, ry = max(r, 0.8), max(r * 1.33, 0.8)
    h, w = int(np.ceil(ry)) + 2, int(np.ceil(rx)) + 2
    y, x = np.mgrid[-h:h + 1, -w:w + 1].astype(np.float32)
    q = np.sqrt((x / rx) ** 2 + (y / ry) ** 2)
    k = np.clip((1.0 - q) * max(rx, 2) * 0.9 + 0.5, 0, 1) * (0.8 + 0.35 * np.clip(q, 0, 1) ** 3)
    return (k / k.sum()).astype(np.float32)


class Frame:
    def __init__(self, cam, cam0, cam1, atl, scale=1.0, fog=None):
        self.cam, self.cam0, self.cam1, self.atl, self.scale, self.fog = cam, cam0, cam1, atl, scale, fog
        self.items = []
        self.count = 0

    def add(self, g, solid=True, max_sub=24, dof=True, fogged=True, lod=True, soft=None, gas=0.0):
        """gas > 0: the set is drawn on its own and mostly softened into vapour (sigma in full-frame px): mist,
        steam, cloud -- the code stays faintly legible where it is dense and near"""
        if g is None or g.n == 0: return None
        if fogged and self.fog is not None:
            T = V.transmittance(g.pos, self.cam.pos, self.fog)
            g.color = g.color * T[:, None].astype(np.float32)
        s = R.project(g, self.cam, self.cam0, self.cam1, self.atl, self.scale, lod=lod)
        if s is None or s.n == 0: return None
        if soft is not None: s.soft = np.asarray(soft, np.float32)[s.idx] if np.ndim(soft) else np.full(s.n, soft, np.float32)
        self.count += g.n
        s.gas = gas
        self.items.append((s, solid, max_sub, dof))
        return s

    def depth(self, rad=0.8):
        """the quarter-size depth buffer of every solid glyph (inf where nothing solid is)"""
        zb = np.full(R.zbuffer_shape(self.scale), np.inf, np.float32)
        cam = self.cam; R_ = cam.basis(); W, H = S.W * self.scale, S.H * self.scale
        f = cam.focal * S.SCALE * self.scale
        for s, solid, _, _ in self.items:
            if solid:
                R.zsplat(zb, s.x, s.y, s.z, s.em_px, s.pos, s.nrm, np.asarray(cam.pos, np.float64), R_, f, W, H, rad)
        return zb

    def render(self, tol=0.035, body=0.0, body_sigma=2.5):
        zb = self.depth()
        for s, solid, _, _ in self.items:
            v = R.visible(zb, s.x, s.y, s.z, s.em_px, tol)
            s.alpha = s.alpha * v
        h, w = int(round(S.H * self.scale)), int(round(S.W * self.scale))
        sharp = R.new_buffer(self.scale)
        solid_buf = R.new_buffer(self.scale) if body > 0 else None
        bins = [None] * len(BINS)
        pxs = S.SCALE * self.scale
        radii = np.array(BINS)
        gas_img = None
        for s, solid, max_sub, dof in self.items:
            keep = s.alpha > 2e-3
            if not keep.all(): s = s.take(keep)
            if s.n == 0: continue
            if getattr(s, "gas", 0.0) > 0:
                gb = R.new_buffer(self.scale)
                R.draw(gb, s, self.atl, max_sub)
                m = gb[..., :3]; sg = S.px(s.gas) * self.scale
                v = 0.22 * m + 0.38 * cv2.GaussianBlur(m, (0, 0), max(sg * 0.3, 0.5)) + 0.40 * cv2.GaussianBlur(m, (0, 0), max(sg, 0.8))
                gas_img = v if gas_img is None else gas_img + v
                continue
            coc = self.cam.coc(s.z) * pxs if (dof and self.cam.aperture > 0) else np.zeros(s.n, np.float32)
            # glyphs hand over from the sharp pass to the first bokeh bin across a band of blur, not at one
            # threshold (a whole sky switching passes in one frame was a flash)
            wb = np.clip((coc - 0.6 * radii[0]) / (0.4 * radii[0]), 0.0, 1.0)
            sh = wb < 1.0
            if sh.any():
                a = s.take(sh)
                a.alpha = (a.alpha * (1.0 - wb[sh])).astype(np.float32)
                a.soft = (a.soft * (1.0 + 0.55 * coc[sh])).astype(np.float32)
                R.draw(solid_buf if (solid and body > 0) else sharp, a, self.atl, max_sub)
            if not (wb > 0).any(): continue
            lf = np.interp(coc, radii, np.arange(len(BINS)))
            for bi in range(len(BINS)):
                wgt = np.clip(1 - np.abs(lf - bi), 0, 1) * wb
                if bi == len(BINS) - 1: wgt = np.where(coc > radii[-1], 1.0, wgt)
                sel = wgt > 0.01
                if not sel.any(): continue
                b = s.take(sel); b.alpha = (b.alpha * wgt[sel]).astype(np.float32)
                sc = BIN_SCALE[bi]
                for k in ("x", "y", "m00", "m01", "m10", "m11", "mvx", "mvy"): setattr(b, k, getattr(b, k) * sc)
                b.soft = np.full(b.n, 2.0, np.float32)
                if bins[bi] is None: bins[bi] = R.new_buffer(self.scale * sc)
                R.draw(bins[bi], b, self.atl, max(4, int(max_sub * sc)))
        img = sharp[..., :3].copy()
        if gas_img is not None: img += gas_img
        if solid_buf is not None:
            sb = solid_buf[..., :3]
            img += sb + body * (0.6 * cv2.GaussianBlur(sb, (0, 0), S.px(body_sigma) * self.scale)
                                + 0.4 * cv2.GaussianBlur(sb, (0, 0), S.px(body_sigma * 3) * self.scale))
        for bi, b in enumerate(bins):
            if b is None: continue
            sc = BIN_SCALE[bi]
            lay = cv2.filter2D(b[..., :3], -1, kernel(round(BINS[bi] * sc, 1)), borderType=cv2.BORDER_CONSTANT)
            img += cv2.resize(lay, (w, h), interpolation=cv2.INTER_LINEAR)
        self.zb = zb
        return img, zb
