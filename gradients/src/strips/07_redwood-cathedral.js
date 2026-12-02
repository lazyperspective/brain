/* 07 — Redwood Cathedral
   Cinematic light. Base: radial ramp from a sun above the top-right edge.
   Texture: god rays (angular canopy-gap noise through volumetric haze), five depth
   planes of redwood trunks with aerial perspective, dust motes, fern silhouettes,
   ACES rolloff and film grain. */
GS.define({
  index: 7,
  slug: 'redwood-cathedral',
  name: 'Redwood Cathedral',
  desc: 'Sun pours through the fog in shafts; the trunks hold up the morning.',
  family: 'Cinematic light · god rays',
  moment: '41°12′N · 07:48 · FOG 92%',
  theme: { paper: '#F1EFE6', ink: '#1A2016' },
  stops: [
    { hex: '#FFF3D1', pos: 0 },
    { hex: '#F3E2B0', pos: 10 },
    { hex: '#C9CFAE', pos: 26 },
    { hex: '#87977A', pos: 48 },
    { hex: '#4E5E48', pos: 70 },
    { hex: '#26301F', pos: 88 },
    { hex: '#10140D', pos: 100 },
  ],
  model: {
    kind: 'radial', cx: 102, cy: -5, cssShape: 'circle 2600px',
    label: 'RADIAL · CIRCLE · OKLAB',
    geometry: 'centre 102% −5% (612, −120 px) · r 2600 px',
  },
  texture: {
    technique: 'God rays: angular canopy-gap noise × haze; 5 trunk planes; grain',
    scale: 'shaft 1–5° · trunks 10–140 px · haze 700 px · grain 1.2 px',
    strength: 'shafts 0.50 × 5 planes · fog 0.84→0.04 · grain 0.045',
    blend: 'normal (planes) + screen (shafts, motes) → ACES filmic',
    seed: 0x7ed00d07,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 9);
    const rnd = GS.rng(this.texture.seed);
    const SX = 612, SY = -120, RAD = 2600;
    const tAt = (x, y) => Math.hypot(x + 0.5 - SX, y + 0.5 - SY) / RAD;
    const shaftAt = (x, y) => {
      const a = Math.atan2(x + 0.5 - SX, y + 0.5 - SY); // radians from straight down
      const g = N.fbm(a * 13, 0.5, 4);
      const gap = Math.pow(GS.smooth(0.0, 0.45, g), 1.6);
      const fine = 0.85 + 0.15 * N2.n2(a * 70, 1.1);
      const dist = Math.hypot(x - SX, y - SY);
      return gap * fine * Math.exp(-dist / 3200);
    };
    const haze = (x, y) => 0.55 + 0.45 * GS.smooth(-0.4, 0.5, N.fbm(x * 0.0014, y * 0.0011, 4));
    // background: sky + fog
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const t = tAt(x, y), c = R.get(t), i = (y * w + x) * 3;
      const m = 0.92 + 0.16 * haze(x, y);
      d[i] = c[0] * m; d[i + 1] = c[1] * m; d[i + 2] = c[2] * m;
    }
    const BARK = [1.18, 0.86, 0.7];
    const layers = [
      { n: 4, w0: 8, w1: 14, fog: 0.84 }, { n: 3, w0: 16, w1: 26, fog: 0.66 }, { n: 2, w0: 28, w1: 42, fog: 0.44 },
      { n: 2, w0: 54, w1: 76, fog: 0.22 }, { n: 2, w0: 100, w1: 150, fog: 0.04 },
    ];
    layers.forEach((L, li) => {
      // shafts lie in the air in front of this plane
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 3, s = shaftAt(x, y) * haze(x, y) * 0.5;
        const c = R.get(Math.max(0, tAt(x, y) - 0.1));
        d[i] += c[0] * s; d[i + 1] += c[1] * s; d[i + 2] += c[2] * s;
      }
      for (let k = 0; k < L.n; k++) {
        const cx = li === 4 ? (k === 0 ? 20 + rnd() * 30 : 540 + rnd() * 40) : li === 3 ? (k === 0 ? 120 + rnd() * 60 : 400 + rnd() * 70) : rnd() * w;
        const tw = L.w0 + rnd() * (L.w1 - L.w0);
        const lean = (rnd() - 0.5) * 0.02;
        for (let y = 0; y < h; y++) {
          const flare = 1 + 0.55 * Math.pow(GS.smooth(1700, 2400, y), 2);
          const half = (tw / 2) * flare * (0.96 + 0.08 * N.n2(y * 0.01, k + li * 10));
          const xc = cx + lean * (y - 1200) + 3 * N.n2(y * 0.004, k * 3 + li);
          const x0 = Math.max(0, Math.floor(xc - half - 1)), x1 = Math.min(w - 1, Math.ceil(xc + half + 1));
          for (let x = x0; x <= x1; x++) {
            const u = (x + 0.5 - xc) / half;            // -1..1 across trunk
            const cov = GS.clamp(half - Math.abs(x + 0.5 - xc) + 0.5);
            if (cov <= 0) continue;
            const t = tAt(x, y), c = R.get(Math.min(1, t + 0.45 * (1 - L.fog)));
            const bark = 0.78 + 0.22 * N2.n2((u * half) * 0.35 / (1 + li * 0.2), y * 0.012);
            const round = 0.55 + 0.45 * Math.sqrt(Math.max(0, 1 - u * u));
            const rim = Math.pow(GS.smooth(0.55, 1, u), 3) * 0.9 * shaftAt(x, y) * 3;
            const i = (y * w + x) * 3;
            const fogC = R.get(t);
            for (let ch = 0; ch < 3; ch++) {
              let v = c[ch] * BARK[ch] * bark * round * (0.5 + 0.2 * li / 4) + rim * fogC[ch];
              v = v * (1 - L.fog) + fogC[ch] * 0.8 * L.fog;
              d[i + ch] = d[i + ch] * (1 - cov) + v * cov;
            }
          }
        }
      }
    });
    // fern silhouettes along the floor
    const { c: fc, ctx: f } = GS.canvas(w, h);
    f.strokeStyle = '#fff'; f.lineCap = 'round';
    for (let k = 0; k < 26; k++) {
      const bx = rnd() * w, by = 2400 + 10, len = 120 + rnd() * 220, ang = -Math.PI / 2 + (rnd() - 0.5) * 1.6;
      const bend = (rnd() - 0.5) * 0.9;
      let px = bx, py = by, a = ang;
      for (let s = 0; s < 40; s++) {
        const nx = px + Math.cos(a) * len / 40, ny = py + Math.sin(a) * len / 40;
        f.lineWidth = 2.2 * (1 - s / 40) + 0.6;
        f.beginPath(); f.moveTo(px, py); f.lineTo(nx, ny); f.stroke();
        const ll = 26 * Math.sin((s / 40) * Math.PI) * (0.7 + 0.3 * (1 - s / 40));
        f.lineWidth = 2.4 * (1 - s / 40) + 0.8;
        for (const side of [-1, 1]) {
          const la = a + side * 1.25;
          f.beginPath(); f.moveTo(nx, ny); f.quadraticCurveTo(nx + Math.cos(la) * ll * 0.6, ny + Math.sin(la) * ll * 0.6 - 4, nx + Math.cos(la + side * 0.3) * ll, ny + Math.sin(la + side * 0.3) * ll + 3); f.stroke();
        }
        px = nx; py = ny; a += bend / 40;
      }
    }
    const fa = GS.readLinear(f, w, h).a;
    GS.blur(fa, w, h, 1, 0.7);
    for (let i = 0; i < w * h; i++) {
      const m = fa[i]; if (m <= 0) continue;
      const k = i * 3, c = R.get(0.96);
      for (let ch = 0; ch < 3; ch++) d[k + ch] = d[k + ch] * (1 - m) + c[ch] * 0.55 * m;
    }
    // dust motes inside the shafts
    for (let n = 0; n < 1600; n++) {
      const x = rnd() * w, y = rnd() * 2200, s = shaftAt(x, y);
      if (s < 0.08) continue;
      const b = s * (0.3 + Math.pow(rnd(), 3) * 1.6), i = ((y | 0) * w + (x | 0)) * 3;
      d[i] += b; d[i + 1] += b * 0.95; d[i + 2] += b * 0.8;
    }
    // film grain (luma, slightly soft) + filmic rolloff
    const g = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) g[i] = GS.hash(i, 1, 77) + GS.hash(i, 2, 77) - 1;
    GS.blurSmall(g, w, h, 1, 0.6);
    for (let i = 0; i < w * h; i++) for (let ch = 0; ch < 3; ch++) {
      const v = d[i * 3 + ch] * 1.08;
      d[i * 3 + ch] = GS.clamp(GS.aces(v) * 1.12 * (1 + 0.045 * 2.2 * g[i]));
    }
  },
});
