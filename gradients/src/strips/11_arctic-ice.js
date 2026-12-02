/* 11 — Arctic Ice
   Retro digital. Base: a 2x3 bilinear mesh gradient (OKLab) — six corner/edge nodes.
   Texture: crisp low-poly facets — a jittered triangulation of a ridged ice heightfield,
   flat-shaded per face (Lambert + rare specular glints), 4x supersampled edges. */
GS.define({
  index: 11,
  slug: 'arctic-ice',
  name: 'Arctic Ice',
  desc: 'Pressure ridges on the pack ice, cut into facets of cold light.',
  family: 'Retro digital · low-poly',
  moment: '82°30′N · 11:00 · −34°C',
  theme: { paper: '#EEF5F8', ink: '#0B2B44' },
  stops: [
    { hex: '#F2FBFF', pos: 0, posLabel: 'x0 y0', xy: [0, 0] },
    { hex: '#BFE9F7', pos: 0, posLabel: 'x100 y0', xy: [100, 0] },
    { hex: '#7CCBE6', pos: 50, posLabel: 'x0 y50', xy: [0, 50] },
    { hex: '#3FA4CF', pos: 50, posLabel: 'x100 y50', xy: [100, 50] },
    { hex: '#0B3C6B', pos: 100, posLabel: 'x0 y100', xy: [0, 100] },
    { hex: '#1E7FA6', pos: 100, posLabel: 'x100 y100', xy: [100, 100] },
  ],
  model: {
    kind: 'mesh', angle: null,
    label: 'BILINEAR MESH · 2×3 NODES · OKLAB',
    geometry: 'nodes at x 0/100%, y 0/50/100% · bar shows y →, x ↓',
    css: () => 'linear-gradient(in oklab 180deg, color-mix(in oklab, #F2FBFF, #BFE9F7) 0%, color-mix(in oklab, #7CCBE6, #3FA4CF) 50%, color-mix(in oklab, #0B3C6B, #1E7FA6) 100%)', // centre column of the mesh
  },
  texture: {
    technique: 'Low-poly: jittered triangulation of ridged-noise ice, flat Lambert shading',
    scale: 'facet 34–68 px (grows downward) · jitter 38% · AA 4 samples',
    strength: 'shade 0.72–1.18 · glint +0.30 on 1.5% of faces',
    blend: 'multiply (face light) · add (glints)',
    seed: 0x1ce0b10c,
  },
  meshColor(R, GS, u, v) {
    // bilinear in OKLab between the six nodes (u = x/w, v = y/h)
    if (!this._labs) this._labs = this.stops.map((s) => GS.lin2oklab(...GS.hexToLin(s.hex)));
    const L = this._labs;
    const top = v < 0.5, vv = top ? v / 0.5 : (v - 0.5) / 0.5;
    const a = top ? L[0] : L[2], b = top ? L[1] : L[3], c = top ? L[2] : L[4], dd = top ? L[3] : L[5];
    const o = [0, 1, 2].map((k) => {
      const t0 = a[k] + (b[k] - a[k]) * u, t1 = c[k] + (dd[k] - c[k]) * u;
      return t0 + (t1 - t0) * vv;
    });
    return GS.oklab2lin(o[0], o[1], o[2]).map((x) => GS.clamp(x));
  },
  rampBar2D(GS, u, v) { // u along y, v along x
    const c = this.meshColor(null, GS, v, u);
    return GS.linToCss(c[0], c[1], c[2]);
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed);
    const rnd = GS.rng(this.texture.seed);
    // vertex rows: spacing grows with y (perspective-ish)
    const rows = [];
    let y = -40;
    while (y < h + 80) { rows.push(y); y += 34 + 34 * (Math.max(0, y) / h); }
    const V = rows.map((ry, ri) => {
      const sp = 34 + 34 * (Math.max(0, ry) / h) * 1.0;
      const out = [];
      const off = ri % 2 ? sp * 0.5 : 0;
      for (let x = -sp + off; x < w + sp * 1.5; x += sp) {
        const jx = (rnd() - 0.5) * sp * 0.76, jy = ri === 0 ? 0 : (rnd() - 0.5) * sp * 0.6;
        const px = x + jx, py = ry + jy;
        const z = 90 * N.ridge(px * 0.006, py * 0.004, 4) + 30 * N.fbm(px * 0.01, py * 0.01, 3);
        out.push([px, py, z]);
      }
      return out;
    });
    const tris = [];
    for (let r = 0; r < V.length - 1; r++) {
      const A = V[r], B = V[r + 1];
      let i = 0, j = 0;
      // zipper triangulation between two rows
      while (i < A.length - 1 || j < B.length - 1) {
        const advA = j >= B.length - 1 || (i < A.length - 1 && A[i + 1][0] < B[j + 1][0]);
        if (advA) { tris.push([A[i], A[i + 1], B[j]]); i++; } else { tris.push([A[i], B[j + 1], B[j]]); j++; }
      }
    }
    const L = [-0.45, -0.62, 0.64];
    const ln = Math.hypot(...L); L[0] /= ln; L[1] /= ln; L[2] /= ln;
    const SUB = [[0.25, 0.25], [0.75, 0.25], [0.25, 0.75], [0.75, 0.75]];
    for (const [p0, p1, p2] of tris) {
      // face normal
      const ux = p1[0] - p0[0], uy = p1[1] - p0[1], uz = p1[2] - p0[2];
      const vx = p2[0] - p0[0], vy = p2[1] - p0[1], vz = p2[2] - p0[2];
      let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      if (nz < 0) { nx = -nx; ny = -ny; nz = -nz; }
      const nl = Math.hypot(nx, ny, nz); nx /= nl; ny /= nl; nz /= nl;
      const lam = nx * L[0] + ny * L[1] + nz * L[2];
      const cxm = (p0[0] + p1[0] + p2[0]) / 3, cym = (p0[1] + p1[1] + p2[1]) / 3;
      const glint = GS.hash(Math.round(cxm), Math.round(cym), 5) < 0.015 ? 0.3 : 0;
      const shade = 0.72 + 0.46 * GS.smooth(0.55, 1.0, lam);
      const base = this.meshColor(R, GS, GS.clamp(cxm / w), GS.clamp(cym / h));
      const col = base.map((c) => c * shade + glint);
      // signed area orientation
      const area = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p2[0] - p0[0]) * (p1[1] - p0[1]);
      const sgn = area > 0 ? 1 : -1;
      const ef = (a, b, x, yy) => ((b[0] - a[0]) * (yy - a[1]) - (b[1] - a[1]) * (x - a[0])) * sgn;
      const tl = (a, b) => { const dy = (b[1] - a[1]) * sgn, dx = (b[0] - a[0]) * sgn; return dy < 0 || (dy === 0 && dx > 0); };
      const e0tl = tl(p1, p2), e1tl = tl(p2, p0), e2tl = tl(p0, p1);
      const x0 = Math.max(0, Math.floor(Math.min(p0[0], p1[0], p2[0]))), x1 = Math.min(w - 1, Math.ceil(Math.max(p0[0], p1[0], p2[0])));
      const y0 = Math.max(0, Math.floor(Math.min(p0[1], p1[1], p2[1]))), y1 = Math.min(h - 1, Math.ceil(Math.max(p0[1], p1[1], p2[1])));
      for (let py = y0; py <= y1; py++) for (let px = x0; px <= x1; px++) {
        let cov = 0;
        for (const [sx, sy] of SUB) {
          const X = px + sx, Y = py + sy;
          const w0 = ef(p1, p2, X, Y), w1 = ef(p2, p0, X, Y), w2 = ef(p0, p1, X, Y);
          if ((w0 > 0 || (w0 === 0 && e0tl)) && (w1 > 0 || (w1 === 0 && e1tl)) && (w2 > 0 || (w2 === 0 && e2tl))) cov++;
        }
        if (!cov) continue;
        const i = (py * w + px) * 3, f = cov / 4;
        d[i] += col[0] * f; d[i + 1] += col[1] * f; d[i + 2] += col[2] * f;
      }
    }
  },
});
