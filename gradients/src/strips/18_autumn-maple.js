/* 18 — Autumn Maple
   Experimental. Base: linear 225° ramp. Texture: an Escher-like metamorphosis — a
   square tiling whose edges are deformed by periodic curves whose amplitude grows
   down the strip, so plain squares turn into interlocking leaf-like tiles. Two-tone
   figure/ground, woodblock outline and inset line, washi fibres. */
GS.define({
  index: 18,
  slug: 'autumn-maple',
  name: 'Autumn Maple',
  desc: 'Squares turn slowly into leaves, the way October turns the hills.',
  family: 'Experimental · tessellation morph',
  moment: '35°01′N · 15:10 · KOYO',
  theme: { paper: '#F5ECDD', ink: '#2B1A16' },
  stops: [
    { hex: '#F6E3B4', pos: 0 },
    { hex: '#F2B33D', pos: 22 },
    { hex: '#E0701E', pos: 44 },
    { hex: '#B8321A', pos: 64 },
    { hex: '#6E1A1F', pos: 82 },
    { hex: '#2B1A16', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 225,
    label: 'LINEAR · 225° · OKLAB',
    geometry: 'axis through centre, top-right → bottom-left · sampled per tile',
  },
  texture: {
    technique: 'Escher metamorphosis: square tiling, edge curves grow 0 → 0.34 L',
    scale: 'tile L 64 px · harmonics 1, 2, 3 · outline 1.4 px · inset 6 px',
    strength: 'figure/ground ±0.07 t · outline 0.55 · fibre 0.05',
    blend: 'normal (tiles) · multiply (outline, inset, washi)',
    seed: 0x0a7e1018,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed);
    const T = GS.models.linear(225, w, h);
    const L = 64, TAU = Math.PI * 2;
    const amp = (y) => 0.34 * L * Math.pow(GS.smooth(120, 2200, y), 1.15);
    // edge profiles (periodic in L, odd-symmetric -> tiles interlock by translation)
    const fx = (y) => Math.sin(TAU * y / L) + 0.45 * Math.sin(2 * TAU * y / L + 0.8) + 0.22 * Math.sin(3 * TAU * y / L);
    const fy = (x) => Math.sin(TAU * x / L + 0.5) - 0.4 * Math.sin(2 * TAU * x / L) + 0.25 * Math.sin(3 * TAU * x / L + 1.1);
    const map = (x, y) => { const A = amp(y); return [x + A * fx(y), y + A * fy(x)]; };
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const [X, Y] = map(x + 0.5, y + 0.5);
      const ix = Math.floor(X / L), iy = Math.floor(Y / L);
      // distance to tile boundary in px (finite-difference Jacobian)
      const [Xa] = map(x + 1.5, y + 0.5), [, Yb] = map(x + 0.5, y + 1.5);
      const [Xb] = map(x + 0.5, y + 1.5), [, Ya] = map(x + 1.5, y + 0.5);
      const gX = Math.hypot(Xa - X, Xb - X), gY = Math.hypot(Ya - Y, Yb - Y);
      const fxr = X / L - ix, fyr = Y / L - iy;
      const dX = Math.min(fxr, 1 - fxr) * L / gX, dY = Math.min(fyr, 1 - fyr) * L / gY;
      const dist = Math.min(dX, dY);
      // tile colour: base ramp at the tile's centre, figure/ground alternation
      const cx = (ix + 0.5) * L, cy = (iy + 0.5) * L;
      const parity = (ix + iy) & 1;
      const t = T(cx, cy) + (parity ? 0.07 : -0.07);
      const c = R.get(t), i = (y * w + x) * 3;
      const outline = 1 - 0.55 * GS.smooth(1.6, 0.6, dist);
      const inset = 1 - 0.14 * Math.exp(-((dist - 6) ** 2) / 0.6);
      const grain = 1 + 0.05 * N.n2(x * 0.9 + 0.4 * N.n2(y * 0.05, x * 0.02) * 20, y * 0.08) + 0.03 * N.fbm(x * 0.03, y * 0.03, 3);
      const m = outline * inset * grain;
      d[i] = c[0] * m; d[i + 1] = c[1] * m; d[i + 2] = c[2] * m;
    }
  },
});
