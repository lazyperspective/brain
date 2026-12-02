/* 06 — Volcanic Glow
   Cinematic light. Base: multi-light field of four emitters. Texture: domain-warped
   Worley crust with incandescent cracks, a lit ash plume, rising embers, red-orange
   halation around highlights, ACES filmic rolloff and film grain. */
GS.define({
  index: 6,
  slug: 'volcanic-glow',
  name: 'Volcanic Glow',
  desc: 'A crust of basalt cracks open; the night above is lit from below.',
  family: 'Cinematic light · halation',
  moment: '19°24′N · 03:30 · 1150°C',
  theme: { paper: '#0C0706', ink: '#F6E4D6' },
  stops: [
    { hex: '#0A0605', pos: 0 },
    { hex: '#3B0D0A', pos: 30 },
    { hex: '#8E1C0C', pos: 52 },
    { hex: '#E0480F', pos: 70 },
    { hex: '#FF9A2E', pos: 86 },
    { hex: '#FFE7A3', pos: 100 },
  ],
  model: {
    kind: 'multi-light', angle: null,
    label: 'MULTI-LIGHT · 4 EMITTERS · OKLAB',
    geometry: 't = 1 − exp(−Σ w·r²/(r²+d²)) · r 140–260 px',
    css: (st) => `radial-gradient(in oklab circle 1400px at 40% 82%, ${st.split(', ').reverse().map((s) => { const [c, p] = s.split(' '); return `${c} ${100 - parseFloat(p)}%`; }).join(', ')})`,
  },
  texture: {
    technique: 'Warped Worley crust (F2−F1 cracks), ash plume fbm, embers; halation',
    scale: 'plate 58×48 px · crack 3 px · halation σ 14 px · grain 1 px',
    strength: 'crack ×2.4 · crust 0.035 · halation 0.55 · grain 0.035',
    blend: 'multiply (crust) + add (cracks, embers) → ACES filmic',
    seed: 0x1a7a0b5a,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed ^ 0x77);
    const rnd = GS.rng(this.texture.seed);
    const E = [
      { x: 190, y: 1900, r: 260, w: 1.25 }, { x: 440, y: 2180, r: 220, w: 1.1 },
      { x: 330, y: 1560, r: 140, w: 0.7 }, { x: 70, y: 2330, r: 180, w: 0.8 },
    ];
    const tAt = (x, y) => {
      let s = 0;
      for (const e of E) { const dd = (x - e.x) ** 2 + (y - e.y) ** 2; s += (e.w * e.r * e.r) / (e.r * e.r + dd); }
      return 1 - Math.exp(-s);
    };
    const lin = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) {
      const flowTop = 1380;
      for (let x = 0; x < w; x++) {
        const t = tAt(x + 0.5, y + 0.5), c = R.get(t), i = (y * w + x) * 3;
        const edge = flowTop + 120 * N.fbm(x * 0.006, 1.3, 4) + 40 * N.n2(x * 0.03, 8);
        let m, add = 0;
        if (y > edge) {
          const sc = 58;
          const persp = 1.22;
          const qx = x / sc + 0.45 * N.fbm(x * 0.005, y * 0.005, 4);
          const qy = (y / sc) * persp + 0.45 * N.fbm(x * 0.005 + 9, y * 0.005, 4);
          const Wc = N.worley(qx, qy);
          const e = Wc.f2 - Wc.f1;
          const crackW = 0.018 + 0.05 * t * t;
          const crack = Math.pow(1 - GS.smooth(0, crackW, e), 1.6);
          const inner = Math.pow(1 - GS.smooth(0, crackW * 4.5, e), 3) * 0.35;
          const plate = 0.035 + 0.06 * (0.5 + 0.5 * N2.fbm(x * 0.05, y * 0.05, 3)) * ((Wc.id >>> 3) % 7) / 6;
          const rim = GS.smooth(edge + 30, edge, y);
          m = plate + rim * 0.6 * t;
          add = (crack + inner) * 2.4 * Math.pow(t, 1.3) * (0.55 + 0.45 * GS.smooth(-0.3, 0.3, N.n2(x * 0.01, y * 0.01)));
        } else {
          // ash plume billows, lit from below
          const p = N.fbm(x * 0.004 + 0.3 * N2.fbm(x * 0.003, y * 0.002, 3), y * 0.0028, 6);
          const dens = GS.smooth(-0.25, 0.55, p) * (0.4 + 0.6 * GS.smooth(0, 1300, y));
          m = 0.08 + 1.6 * dens * Math.pow(t, 0.6);
          add = 0;
        }
        const hot = R.get(Math.min(1, t + 0.18));
        for (let k = 0; k < 3; k++) lin[i + k] = c[k] * m + hot[k] * add;
      }
    }
    // embers: short streaks rising with slight drift
    for (let n = 0; n < 700; n++) {
      let x = rnd() * w, y = 300 + rnd() * 1300;
      const len = 6 + rnd() * 26, b = 0.4 + Math.pow(rnd(), 3) * 3.5, dx = (rnd() - 0.5) * 0.4;
      const c = R.get(0.86 + rnd() * 0.14);
      for (let s = 0; s < len; s++) {
        x += dx; y -= 1;
        const xi = x | 0, yi = y | 0;
        if (xi < 0 || xi >= w || yi < 0) break;
        const f = b * (1 - s / len) * 0.6, i = (yi * w + xi) * 3;
        for (let k = 0; k < 3; k++) lin[i + k] += c[k] * f;
      }
    }
    // halation: highlights bleed a red-orange glow through the "film base"
    const hal = new Float32Array(w * h * 3);
    for (let i = 0; i < w * h; i++) {
      const l = GS.luma(lin[i * 3], lin[i * 3 + 1], lin[i * 3 + 2]);
      const k = Math.max(0, l - 0.35);
      hal[i * 3] = k * 1.0; hal[i * 3 + 1] = k * 0.28; hal[i * 3 + 2] = k * 0.07;
    }
    GS.blur(hal, w, h, 3, 14);
    const bloom = new Float32Array(hal); GS.blur(bloom, w, h, 3, 40);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 3;
      const g = (GS.hash(x, y, 31) + GS.hash(x, y, 32) + GS.hash(x, y, 33) - 1.5) * 0.035 * 2;
      for (let k = 0; k < 3; k++) {
        const v = (lin[i + k] + 0.55 * hal[i + k] + 0.35 * bloom[i + k]) * 1.25;
        d[i + k] = GS.clamp(GS.aces(v) * (1 + g));
      }
    }
  },
});
