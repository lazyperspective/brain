/* 14 — Lavender Field
   Paper and craft. Base: linear 20° ramp. Texture: needle-felt — perspective rows of
   felted lavender converging on a vanishing point, ~260k short wool fibres drawn in
   colours sampled from the modulated base, floret nubs, and felting-needle dimples. */
GS.define({
  index: 14,
  slug: 'lavender-field',
  name: 'Lavender Field',
  desc: 'Rows of felted lavender run to a peach horizon; the air smells of July.',
  family: 'Paper and craft · needle felt',
  moment: '43°50′N · 19:40 · JULY',
  theme: { paper: '#F3EDF2', ink: '#2A2248' },
  stops: [
    { hex: '#2B2552', pos: 0 },
    { hex: '#4B3A8A', pos: 20 },
    { hex: '#7A5DB8', pos: 42 },
    { hex: '#A98BD4', pos: 62 },
    { hex: '#D7B9DF', pos: 80 },
    { hex: '#F6DCCB', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 20,
    label: 'LINEAR · 20° · OKLAB',
    geometry: 'axis through centre, bottom-left → top-right · length 2460 px',
  },
  texture: {
    technique: 'Needle felt: 150k wool fibres, wool tufts, perspective rows, floret nubs, dimples',
    scale: 'fibre 0.8 × 8–30 px · tuft 20 px · rows Δu 0.21 · dimple cell 9 px',
    strength: 'fibre α 0.42, lum 0.5–0.7 / 1.25–1.6 · furrow 0.55 · dimple 0.10',
    blend: 'normal (fibres) · multiply (furrows, dimples)',
    seed: 0x1a7e0de4,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 2);
    const rnd = GS.rng(this.texture.seed);
    const T = GS.models.linear(20, w, h);
    const VX = 360, VY = 760; // vanishing point on the horizon
    // modulated base layer: rows below the horizon, felted clouds above
    const base = new Float32Array(w * h * 3);
    const rowOf = (x, y) => (x - VX) / (y - VY + 1e-3);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const t = T(x, y), c = R.get(t), i = (y * w + x) * 3;
      let m = 1;
      if (y > VY + 4) {
        const u = rowOf(x, y) / 0.21 + 0.15 * N.fbm(x * 0.004, y * 0.004, 2);
        const f = GS.fract(u);
        const mound = Math.sin(Math.PI * f);
        m = 0.55 + 0.55 * Math.pow(mound, 0.7);
      } else {
        const cl = GS.smooth(0.1, 0.6, N2.fbm(x * 0.004, y * 0.008, 4));
        m = 1 + 0.12 * cl;
      }
      const tuft = 0.86 + 0.28 * (0.5 + 0.5 * N2.fbm(x * 0.05, y * 0.05, 3));
      m *= tuft;
      base[i] = c[0] * m; base[i + 1] = c[1] * m; base[i + 2] = c[2] * m;
    }
    // fibres
    const { ctx } = GS.canvas(w, h);
    const img = ctx.createImageData(w, h);
    for (let k = 0; k < w * h; k++) {
      img.data[k * 4] = GS.l2s(GS.clamp(base[k * 3])) * 255; img.data[k * 4 + 1] = GS.l2s(GS.clamp(base[k * 3 + 1])) * 255;
      img.data[k * 4 + 2] = GS.l2s(GS.clamp(base[k * 3 + 2])) * 255; img.data[k * 4 + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    ctx.lineCap = 'round';
    for (let n = 0; n < 150000; n++) {
      const x = rnd() * w, y = rnd() * h;
      const i = ((y | 0) * w + (x | 0)) * 3;
      const lum = rnd() < 0.5 ? 0.5 + 0.2 * rnd() : 1.25 + 0.35 * rnd();
      // fibres follow the rows a little below the horizon, random above
      let a = rnd() * Math.PI * 2;
      if (y > VY && rnd() < 0.6) a = Math.atan2(y - VY, x - VX) + (rnd() - 0.5) * 0.9;
      const L = 8 + rnd() * 22, bend = (rnd() - 0.5) * 0.9 * L;
      ctx.strokeStyle = GS.linToCss(base[i] * lum, base[i + 1] * lum, base[i + 2] * lum, 0.42);
      ctx.lineWidth = 0.5 + rnd() * 0.6;
      const ex = x + Math.cos(a) * L, ey = y + Math.sin(a) * L;
      ctx.beginPath(); ctx.moveTo(x, y);
      ctx.quadraticCurveTo((x + ex) / 2 - Math.sin(a) * bend, (y + ey) / 2 + Math.cos(a) * bend, ex, ey);
      ctx.stroke();
    }
    // floret nubs along the mound crests (bigger toward the viewer)
    for (let n = 0; n < 9000; n++) {
      const y = VY + 10 + Math.pow(rnd(), 0.9) * (h - VY), x = rnd() * w;
      const u = rowOf(x, y) / 0.21 + 0.15 * N.fbm(x * 0.004, y * 0.004, 2);
      if (Math.abs(GS.fract(u) - 0.5) > 0.22) continue;
      const s = 0.8 + 3.2 * (y - VY) / (h - VY);
      const c = R.get(GS.clamp(T(x, y) + 0.08 * (rnd() - 0.3)));
      const l = 0.9 + 0.5 * rnd();
      ctx.fillStyle = GS.linToCss(c[0] * l, c[1] * l, c[2] * l, 0.55);
      ctx.beginPath(); ctx.ellipse(x, y, s, s * 1.5, 0, 0, Math.PI * 2); ctx.fill();
    }
    const lin = GS.readLinear(ctx, w, h).rgb;
    GS.blurSmall(lin, w, h, 3, 0.4);
    // felting-needle dimples: small worley pits
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const W = N.worley(x / 9, y / 9), i = (y * w + x) * 3;
      const pit = 1 - 0.1 * GS.smooth(0.35, 0.0, W.f1);
      const fuzz = 1 + 0.06 * N2.n2(x * 0.7, y * 0.7);
      for (let k = 0; k < 3; k++) d[i + k] = lin[i + k] * pit * fuzz;
    }
  },
});
