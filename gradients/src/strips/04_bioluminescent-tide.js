/* 04 — Bioluminescent Tide
   Water. Base: vertical ramp perturbed by three interfering wave trains.
   Texture: perspective breaker crests that ignite, a Worley caustic network on the
   wet sand, plankton sparks and bloom. */
GS.define({
  index: 4,
  slug: 'bioluminescent-tide',
  name: 'Bioluminescent Tide',
  desc: 'Every breaker ignites; plankton write cyan light into the sand.',
  family: 'Water · caustics',
  moment: '18°04′N · 23:40 · NEW MOON',
  theme: { paper: '#04080E', ink: '#DDF7F4' },
  stops: [
    { hex: '#02040B', pos: 0 },
    { hex: '#061428', pos: 12 },
    { hex: '#07263F', pos: 38 },
    { hex: '#0A4A66', pos: 60 },
    { hex: '#0E8C99', pos: 78 },
    { hex: '#39F0E0', pos: 92 },
    { hex: '#C6FFF6', pos: 100 },
  ],
  model: {
    kind: 'interference', angle: 180,
    label: 'INTERFERENCE · 180° AXIS · OKLAB',
    geometry: 't = y/H + 0.045·Σ₃ sin(kᵢ·p + φᵢ) · λ 221/302/476 px',
    css: (st) => `linear-gradient(in oklab 180deg, ${st})`,
  },
  texture: {
    technique: 'Perspective breaker crests + Worley F2−F1 caustic net, domain-warped',
    scale: 'caustic cell 46 px · crests 6.2\u00B7ln z · sparks 1–3 px',
    strength: 'crest ≤1.75 · caustic 0.9 · bloom 0.45/0.28 · ambient 0.28',
    blend: 'multiply (ambient) + screen (crest, caustic, sparks)',
    seed: 0xb10e7a1d,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed ^ 0x55);
    const rnd = GS.rng(this.texture.seed);
    const waves = [
      { kx: 0.0045, ky: 0.028, ph: 0.3 }, { kx: -0.012, ky: 0.017, ph: 2.1 }, { kx: 0.008, ky: 0.0105, ph: 4.0 },
    ];
    const HOR = 300;
    const light = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let s = 0;
        for (const wv of waves) s += Math.sin(wv.kx * x + wv.ky * y + wv.ph);
        const t = (y + 0.5) / h + 0.045 * s;
        const c = R.get(t);
        const i = (y * w + x) * 3;
        let amb, glow = 0, caus = 0;
        if (y < HOR) amb = 0.95;
        else {
          const dz = y - HOR + 18;
          const X = (x - 300) * 260 / dz;              // world lateral (perspective)
          const shore = 1720 + 60 * N.fbm(x * 0.004, 2.2, 3);
          const ph = 6.2 * Math.log(dz) + 0.25 * N.fbm(X * 0.01, dz * 0.002, 3);
          const k0 = Math.floor(ph), f = ph - k0;
          const sharp = 0.0005 + 0.0025 * GS.smooth(0, 1400, dz);
          const crest = Math.exp(-((f - 0.15) ** 2) / sharp) * 1.3 + 0.35 * Math.exp(-((f - 0.2) ** 2) / (sharp * 0.5));
          const spray = f > 0.15 ? Math.exp(-(f - 0.15) / 0.09) * 0.35 : 0;
          const breaking = GS.smooth(-0.3, 0.2, N2.fbm(X * 0.004 + k0 * 3.1, k0 * 1.7, 3)) * (0.6 + 0.4 * N.n2(X * 0.03, k0));
          const foam = 0.5 + 0.5 * N.n2(X * 0.02, ph * 3);
          glow = (crest + spray * foam) * breaking * (0.25 + 1.5 * GS.smooth(HOR, 1700, y));
          if (y > shore - 8) glow = 0;
          const swash = Math.exp(-Math.abs(y - shore) / 5) * (0.6 + 0.4 * N.n2(x * 0.05, 1));
          glow += swash * 1.4;
          amb = 0.28 + 0.05 * N.fbm(X * 0.01, ph * 0.6, 2);
          if (y > shore) {
            // wet sand: domain-warped Worley caustic network
            const qx = x / 46 + 0.6 * N.fbm(x * 0.006, y * 0.006, 3), qy = y / 46 + 0.6 * N.fbm(x * 0.006 + 7, y * 0.006, 3);
            const W = N.worley(qx, qy);
            const e = W.f2 - W.f1;
            const net = Math.pow(1 - GS.smooth(0.0, 0.16, e), 2.2);
            const Wb = N2.worley(qx * 2.1 + 3, qy * 2.1);
            const fine = Math.pow(1 - GS.smooth(0.0, 0.12, Wb.f2 - Wb.f1), 2) * 0.45;
            const wash = GS.smooth(shore, shore + 160, y) * (0.55 + 0.45 * N2.fbm(x * 0.004, y * 0.003, 3));
            caus = (net + fine) * wash * 0.9;
            amb = 0.22 + 0.06 * N.n2(x * 0.3, y * 0.3);
          }
        }
        const hot = R.get(Math.min(1, t + 0.32));
        for (let k = 0; k < 3; k++) {
          const lv = hot[k] * (glow + caus);
          d[i + k] = c[k] * amb + lv;
          light[i + k] = lv;
        }
      }
    }
    // plankton sparks
    for (let n = 0; n < 2600; n++) {
      const y = HOR + Math.pow(rnd(), 0.55) * (h - HOR), x = rnd() * w;
      const b = Math.pow(rnd(), 4) * 1.6 + 0.05;
      const i = ((y | 0) * w + (x | 0)) * 3;
      const c = R.get(0.95);
      for (let k = 0; k < 3; k++) { d[i + k] += c[k] * b; light[i + k] += c[k] * b; }
    }
    // stars
    for (let n = 0; n < 260; n++) {
      const y = rnd() * (HOR - 20), x = rnd() * w, b = Math.pow(rnd(), 5) * 0.9 + 0.03;
      const i = ((y | 0) * w + (x | 0)) * 3;
      d[i] += b * 0.8; d[i + 1] += b * 0.9; d[i + 2] += b;
    }
    const b1 = new Float32Array(light); GS.blur(b1, w, h, 3, 4);
    const b2 = new Float32Array(light); GS.blur(b2, w, h, 3, 20);
    for (let i = 0; i < d.length; i++) {
      let v = d[i] + 0.45 * b1[i] + 0.28 * b2[i];
      v = v < 0.85 ? v : 0.85 + 0.15 * (1 - Math.exp(-(v - 0.85) / 0.15));
      d[i] = v;
    }
  },
});
