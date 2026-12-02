/* 08 — Golden Hour Wheat
   Paper and craft. Base: linear 160° ramp. Texture: chalky gouache — ~11k dry-brush
   strokes (each a bundle of bristle lines) steered by a flow field (sky: horizontal,
   field: wind-bent stalks), impasto sun, then cold-press paper grain with pigment
   granulation in the paper valleys. */
GS.define({
  index: 8,
  slug: 'golden-hour-wheat',
  name: 'Golden Hour Wheat',
  desc: 'Late sun combs the wheat; every stalk is a dry stroke of gold.',
  family: 'Paper and craft · gouache',
  moment: '48°51′N · 20:17 · WIND SW 3',
  theme: { paper: '#F4EADB', ink: '#2E2014' },
  stops: [
    { hex: '#F7DDB0', pos: 0 },
    { hex: '#F4BE77', pos: 22 },
    { hex: '#EC9A4B', pos: 40 },
    { hex: '#D08A35', pos: 58 },
    { hex: '#94612A', pos: 76 },
    { hex: '#4D3418', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 160,
    label: 'LINEAR · 160° · OKLAB',
    geometry: 'axis through centre · length 2460 px (CSS convention)',
  },
  texture: {
    technique: 'Gouache: 17k dry-brush strokes on a flow field; cold-press paper grain',
    scale: 'stroke 4–18 × 14–120 px · bristles 0.7 px · paper tooth 3 px',
    strength: 'stroke alpha 0.55–0.9 · ramp jitter ±0.12 t · grain 0.10',
    blend: 'normal (opaque pigment) · multiply (paper grain, granulation)',
    seed: 0x60e1d0a8,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 3);
    const rnd = GS.rng(this.texture.seed);
    const T = GS.models.linear(160, w, h);
    const HZ = 860; // horizon
    const { c, ctx } = GS.canvas(w, h);
    // underpainting: the exact base ramp
    const img = ctx.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const col = R.get(T(x, y)), j = (y * w + x) * 4;
      img.data[j] = GS.l2s(col[0]) * 255; img.data[j + 1] = GS.l2s(col[1]) * 255; img.data[j + 2] = GS.l2s(col[2]) * 255; img.data[j + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    ctx.lineCap = 'round';
    const stroke = (x, y, ang, len, wid, t, alpha, curve) => {
      const col = R.get(GS.clamp(t));
      const bristles = Math.max(4, Math.round(wid / 1.6));
      const nx = -Math.sin(ang), ny = Math.cos(ang);
      for (let b = 0; b < bristles; b++) {
        const off = (b / (bristles - 1) - 0.5) * wid;
        const load = rnd();                 // paint load -> dry-brush gaps
        if (load < 0.12) continue;
        const l = len * (0.55 + 0.45 * rnd());
        const jitter = (rnd() - 0.5) * 0.06;
        const lum = 0.78 + 0.4 * rnd();
        ctx.strokeStyle = GS.linToCss(col[0] * lum, col[1] * lum, col[2] * lum, alpha * (0.5 + 0.5 * load));
        ctx.lineWidth = 0.7 + rnd() * 1.3;
        const sx = x + nx * off, sy = y + ny * off;
        const ex = sx + Math.cos(ang + jitter) * l, ey = sy + Math.sin(ang + jitter) * l;
        const mx = (sx + ex) / 2 + nx * curve * l, my = (sy + ey) / 2 + ny * curve * l;
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.quadraticCurveTo(mx, my, ex, ey); ctx.stroke();
      }
    };
    // sky strokes: long, horizontal, soft
    for (let n = 0; n < 2600; n++) {
      const x = rnd() * (w + 120) - 60, y = rnd() * (HZ + 20);
      const ang = (rnd() - 0.5) * 0.14 + 0.06 * N.n2(x * 0.004, y * 0.004);
      stroke(x - 40, y, ang, 60 + rnd() * 70, 8 + rnd() * 10, T(x, y) + (rnd() - 0.5) * 0.12, 0.55 + rnd() * 0.3, (rnd() - 0.5) * 0.12);
    }
    // glow behind the sun: pale horizontal strokes
    for (let n = 0; n < 500; n++) {
      const a = rnd() * Math.PI * 2, r = Math.sqrt(rnd()) * 190;
      const x = 410 + Math.cos(a) * r * 1.4, y = 760 + Math.sin(a) * r * 0.6;
      stroke(x - 30, y, (rnd() - 0.5) * 0.1, 40 + rnd() * 40, 6 + rnd() * 6, T(x, y) - 0.2 * (1 - r / 190), 0.35, 0);
    }
    // distant hedgerow on the horizon
    for (let n = 0; n < 700; n++) {
      const x = rnd() * w, y = HZ - 10 + rnd() * 26 + 8 * N.n2(x * 0.02, 1);
      stroke(x, y, -Math.PI / 2 + (rnd() - 0.5) * 0.8, 6 + rnd() * 16, 5, T(x, y) + 0.32 + rnd() * 0.1, 0.8, 0.2);
    }
    // sun: thick impasto dabs
    const SXp = 410, SYp = 760;
    for (let n = 0; n < 340; n++) {
      const a = rnd() * Math.PI * 2, r = Math.sqrt(rnd()) * 44;
      stroke(SXp + Math.cos(a) * r - 6, SYp + Math.sin(a) * r, rnd() * Math.PI, 8 + rnd() * 10, 6, -0.04 + rnd() * 0.03, 0.85, 0.2);
    }
    // distant tree line + field: vertical stalk strokes bent by wind, longer toward the viewer
    for (let n = 0; n < 11000; n++) {
      const y = HZ - 6 + Math.pow(rnd(), 0.8) * (h - HZ + 40);
      const x = rnd() * (w + 40) - 20;
      const depth = GS.clamp((y - HZ) / (h - HZ));
      const len = 14 + depth * depth * 110 + rnd() * 10;
      const wind = 0.32 + 0.22 * N.fbm(x * 0.004, y * 0.003, 3);
      const ang = -Math.PI / 2 + wind + (rnd() - 0.5) * 0.25;
      const wid = 3 + depth * 9;
      const r0 = rnd();
      const tt = T(x, y) + (r0 < 0.3 ? 0.14 + rnd() * 0.1 : r0 > 0.85 ? -0.22 - rnd() * 0.1 : (rnd() - 0.5) * 0.1);
      stroke(x, y, ang, len, wid, tt, 0.65 + rnd() * 0.3, (rnd() - 0.2) * 0.12);
    }
    // wheat ears catching the light (pale, small dabs)
    for (let n = 0; n < 2600; n++) {
      const y = HZ + 40 + Math.pow(rnd(), 0.7) * (h - HZ - 60), x = rnd() * w;
      const depth = (y - HZ) / (h - HZ);
      const len = 5 + depth * 18, ang = -Math.PI / 2 + 0.45 + (rnd() - 0.5) * 0.3;
      stroke(x, y, ang, len, 2 + depth * 4, T(x, y) - 0.25 - rnd() * 0.12, 0.75, 0.1);
    }
    const lin = GS.readLinear(ctx, w, h).rgb;
    // cold-press paper: tooth (worley bumps + fbm) lit from top-left, granulation in valleys
    const hgt = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const W1 = N2.worley(x / 3.2, y / 3.2);
      hgt[y * w + x] = 0.55 * (1 - W1.f1) + 0.45 * (0.5 + 0.5 * N.fbm(x * 0.09, y * 0.09, 3));
    }
    GS.blurSmall(hgt, w, h, 1, 0.7);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const k = y * w + x, i = k * 3;
      const hx = hgt[k] - hgt[y * w + Math.max(0, x - 1)], hy = hgt[k] - hgt[Math.max(0, y - 1) * w + x];
      const shade = 1 + (hx + hy) * 0.55;
      const valley = 1 - 0.1 * GS.smooth(0.55, 0.2, hgt[k]);
      for (let ch = 0; ch < 3; ch++) {
        let v = lin[i + ch] * shade * valley;
        v = 0.025 + v * 0.965; // chalky lift
        d[i + ch] = v;
      }
    }
  },
});
