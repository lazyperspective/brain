/* 01 — Polar Night Aurora
   Base: linear 180° ramp whose axis is fold-warped so the colour bands follow the
   curtain hem. Texture: aurora ray curtains converging on a corona point above the
   frame, pink hems, star field, spruce horizon, bloom. */
GS.define({
  index: 1,
  slug: 'polar-night-aurora',
  name: 'Polar Night Aurora',
  desc: 'Green fire unfurls over a frozen fjord; the hem blushes pink.',
  family: 'Aurora · ray curtain',
  moment: '69°39′N · 02:14 · −28°C',
  theme: { paper: '#0A0B12', ink: '#E8EAF2' },
  stops: [
    { hex: '#3B1659', pos: 0 },
    { hex: '#B3305F', pos: 20 },
    { hex: '#2FCB8E', pos: 36 },
    { hex: '#8BF7B9', pos: 58 },
    { hex: '#F26AA8', pos: 72 },
    { hex: '#182B5E', pos: 84 },
    { hex: '#1F3E63', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 180,
    label: 'LINEAR · 180° · OKLAB · FOLD-WARPED',
    geometry: 't = 0.72 + (y − hem(x)) / 2400 · hem 1450±260 px',
  },
  texture: {
    technique: 'Ray curtains: 3 fbm-folded sheets, 1D ray striation converging on a corona point',
    scale: 'rays 16 px · folds 480 px · corona (300, −900) px',
    strength: 'ambient 0.06 · curtain gain 1.25 · bloom 0.42',
    blend: 'multiply (luminance mask) + screen (bloom, stars)',
    seed: 0x0a17c3e1,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed);
    const rnd = GS.rng(this.texture.seed);
    const VX = 300, VY = -900;
    const curtains = [
      { base: 1450, amp: 260, f: 0.0021, H: 430, k: 1.0, off: 0 },
      { base: 1000, amp: 200, f: 0.0029, H: 330, k: 0.6, off: 7.3 },
      { base: 1880, amp: 120, f: 0.0035, H: 240, k: 0.38, off: 19.1 },
    ];
    const hemOf = (c, u) => c.base + c.amp * N.fbm(u * c.f + c.off, c.off * 0.37, 4) * 1.6 +
      70 * Math.sin(u * 0.011 + 2.2 * N.n2(u * 0.003 + c.off, 3.1)) + 1.1 * u * (c.off === 0 ? -1 : 0.45);
    // spruce treeline
    const trees = [];
    for (let x = -30; x < w + 30; ) {
      const ht = 40 + Math.pow(rnd(), 1.6) * 130;
      trees.push({ x, ht, wd: ht * (0.2 + rnd() * 0.06) });
      x += 6 + rnd() * 22;
    }
    const horizon = new Float32Array(w);
    for (let x = 0; x < w; x++) {
      let top = 2300 + 10 * N.fbm(x * 0.004, 50.5, 3);
      for (const tr of trees) {
        const dx = Math.abs(x + 0.5 - tr.x);
        if (dx > tr.wd) continue;
        // tiered spruce: half-width shrinks with height and re-flares every tier
        let zTop = -1;
        for (let z = Math.floor(tr.ht); z >= 0; z--) {
          const tier = 0.55 + 0.45 * GS.fract(-z / (7 + tr.ht * 0.05));
          if (tr.wd * (1 - z / tr.ht) * tier >= dx) { zTop = z; break; }
        }
        if (zTop >= 0) top = Math.min(top, 2300 - zTop);
      }
      horizon[x] = top;
    }
    const glow = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const th = Math.atan2(x + 0.5 - VX, y + 0.5 - VY);
        const u = th * 1400; // ~px across frame
        let I = 0;
        let hem0 = 0;
        for (let ci = 0; ci < 3; ci++) {
          const c = curtains[ci];
          const uf = u + 90 * N.n2(u * 0.004 + c.off, y * 0.0004); // folding shear
          const hem = hemOf(c, uf);
          if (ci === 0) hem0 = hem;
          const dd = hem - (y + 0.5);
          let P;
          if (dd >= 0) P = GS.smooth(-4, 14, dd) * (0.82 * Math.exp(-dd / c.H) + 0.18 * Math.exp(-dd / (c.H * 3.2)));
          else P = 0.5 * Math.exp(dd / 9);
          if (P < 1e-4) continue;
          const ray = GS.clamp(0.5 + 0.62 * N.n2(uf * 0.06 + c.off * 3, (y + 0.5) * 0.0006 + c.off));
          const fine = 0.55 + 0.45 * GS.clamp(0.5 + 0.7 * N.n2(uf * 0.21 + c.off, (y + 0.5) * 0.0011));
          const r2 = ray * ray;
          const s = 0.1 + 0.9 * r2 * r2 * fine * 1.6;
          const hemLine = 0.6 * Math.exp(-Math.abs(dd - 6) / 7);
          const patch = 0.35 + 0.65 * GS.smooth(-0.35, 0.45, N.fbm(uf * 0.0026 + c.off * 2, 4.4 + c.off, 3));
          I += c.k * (P * s + (dd > -6 ? hemLine * (0.4 + ray) : 0)) * patch;
        }
        const t = 0.72 + (y + 0.5 - hem0) / 2400;
        const col = R.get(t);
        const i = (y * w + x) * 3;
        const sky = y < horizon[x];
        if (!sky && y >= 2300) { /* snow ground lit by the curtain */ }
        const horizonGlow = sky ? 0.55 * Math.exp(-(horizon[x] - y) / 260) : 0;
        const snow = y >= 2300 ? 0.07 + 0.05 * N.fbm(x * 0.01, y * 0.05, 3) + 0.1 * Math.exp(-(y - 2300) / 30) : 0.012;
        const m = sky ? 0.06 + horizonGlow + 1.25 * I : snow;
        d[i] = col[0] * m; d[i + 1] = col[1] * m; d[i + 2] = col[2] * m;
        if (sky) { const g = Math.max(0, I - 0.25) * 1.25; glow[i] = col[0] * g; glow[i + 1] = col[1] * g; glow[i + 2] = col[2] * g; }
      }
    }
    // stars (additive, masked by aurora brightness)
    for (let k = 0; k < 1300; k++) {
      const sx = rnd() * w, sy = rnd() * 2250, b = Math.pow(rnd(), 5) * 1.4 + 0.04;
      const xi = Math.floor(sx), yi = Math.floor(sy);
      if (yi >= horizon[Math.min(w - 1, xi)]) continue;
      const rr = b > 0.6 ? 2 : 1;
      for (let oy = -rr; oy <= rr; oy++) for (let ox = -rr; ox <= rr; ox++) {
        const px = xi + ox, py = yi + oy;
        if (px < 0 || px >= w || py < 0 || py >= h) continue;
        const dd = (px + 0.5 - sx) ** 2 + (py + 0.5 - sy) ** 2;
        const v = b * Math.exp(-dd / 0.55);
        const j = (py * w + px) * 3;
        const mask = 1 / (1 + 6 * (d[j] + d[j + 1] + d[j + 2]));
        d[j] += v * 0.85 * mask; d[j + 1] += v * 0.9 * mask; d[j + 2] += v * mask;
      }
    }
    GS.blur(glow, w, h, 3, 22, 0.8, 1.4);
    for (let i = 0; i < d.length; i++) {
      let v = d[i] + 0.42 * glow[i];
      v = v < 0.82 ? v : 0.82 + 0.18 * (1 - Math.exp(-(v - 0.82) / 0.18));
      d[i] = v;
    }
  },
});
