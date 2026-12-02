/* 20 — First Frost
   Engraving. Base: a cellular gradient — t is the Worley F1 distance to the nearest of
   15 seeded crystal nuclei. Texture: guilloché engraving — two families of rosette
   lines around each nucleus (wavy rings + epicycloid spokes) whose engraved line
   width swells with the darkness of the base, plus white frost feathers at cell seams. */
GS.define({
  index: 20,
  slug: 'first-frost',
  name: 'First Frost',
  desc: 'Overnight the window learned engraving; heather glows through.',
  family: 'Engraving · guilloché',
  moment: '57°08′N · 06:55 · −2°C',
  theme: { paper: '#F6F4F7', ink: '#2E1D33' },
  stops: [
    { hex: '#FFFFFF', pos: 0 },
    { hex: '#EEF1F6', pos: 18 },
    { hex: '#C9C3DD', pos: 40 },
    { hex: '#8C6E9B', pos: 64 },
    { hex: '#5B3A5E', pos: 84 },
    { hex: '#2E1D33', pos: 100 },
  ],
  model: {
    kind: 'cellular', angle: null,
    label: 'CELLULAR · WORLEY F1 · OKLAB',
    geometry: 't = F1 / 250 px · 15 nuclei, Poisson-disc, min gap 170 px',
    css: (st) => `radial-gradient(in oklab circle 250px at 50% 50%, ${st})`,
  },
  texture: {
    technique: 'Guilloché: rosette rings + epicycloid spokes per nucleus; frost seams',
    scale: 'line pitch 5.5 px · 7–11 lobes · width 0.35→2.4 px · feathers 12 px',
    strength: 'engraved ink 0.62 · white line 0.7 · seam 0.75, feather 0.55',
    blend: 'multiply (engraved lines) · screen (white lines, frost)',
    seed: 0xf2057020,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed);
    const rnd = GS.rng(this.texture.seed);
    // Poisson-disc nuclei (dart throwing, deterministic)
    const P = [];
    for (let tries = 0; P.length < 15 && tries < 20000; tries++) {
      const x = 40 + rnd() * (w - 80), y = 60 + rnd() * (h - 120);
      if (P.every((p) => Math.hypot(p[0] - x, p[1] - y) > 170)) P.push([x, y, rnd() * Math.PI * 2, 7 + (rnd() * 5 | 0)]);
    }
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      let f1 = 1e9, f2 = 1e9, k1 = 0;
      for (let k = 0; k < P.length; k++) {
        const dd = Math.hypot(x + 0.5 - P[k][0], y + 0.5 - P[k][1]);
        if (dd < f1) { f2 = f1; f1 = dd; k1 = k; } else if (dd < f2) f2 = dd;
      }
      const t = f1 / 250, c = R.get(t), i = (y * w + x) * 3;
      const [px, py, rot, lobes] = P[k1];
      const r = f1, th = Math.atan2(y + 0.5 - py, x + 0.5 - px) + rot;
      const lum = GS.luma(c[0], c[1], c[2]);
      const width = 0.35 + 2.05 * Math.pow(1 - GS.l2s(lum), 1.2); // engraved line swells in the darks
      const pitch = 5.5;
      // family A: wavy rings  r + a sin(n th + b r)
      const phA = (r + 3.2 * Math.sin(lobes * th + r * 0.035)) / pitch;
      const dA = Math.abs(phA - Math.round(phA)) * pitch;
      const lineA = GS.smooth(width * 0.5 + 0.6, width * 0.5 - 0.4, dA);
      // family B: epicycloid spokes, crossing A into a moiré
      const phB = (th * 34 / (2 * Math.PI) + 1.6 * Math.sin(r * 0.05 + th * 3)) ;
      const dB = Math.abs(phB - Math.round(phB)) * (2 * Math.PI * Math.max(r, 8) / 34);
      const lineB = GS.smooth(0.9, 0.2, dB) * GS.smooth(10, 40, r) * (0.5 + 0.5 * GS.smooth(0.6, 0.2, t));
      // frost feathers along cell seams
      const seam = f2 - f1;
      const feather = 0.75 * GS.smooth(1.6, 0.3, seam) + 0.55 * GS.smooth(12, 1, seam) * Math.pow(GS.clamp(N.ridge(x * 0.11, y * 0.11, 3) * 1.25 - 0.2), 5);
      const inkMul = 1 - 0.62 * lineA;
      for (let ch = 0; ch < 3; ch++) {
        let v = c[ch] * inkMul;
        v = v + (1 - v) * (0.7 * lineB * (1 - lineA) + feather);
        d[i + ch] = v;
      }
    }
  },
});
