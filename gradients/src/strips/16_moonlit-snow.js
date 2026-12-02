/* 16 — Moonlit Snow
   Engraving and lens. Base: radial ramp centred on the moon. Texture: snow-globe
   bokeh — defocused flakes as 7-blade aperture discs with soap-bubble rims, onion
   rings and axial chromatic fringing; sharp in-focus flakes; moonlit drifts with
   glints; a glass-globe vignette. */
GS.define({
  index: 16,
  slug: 'moonlit-snow',
  name: 'Moonlit Snow',
  desc: 'Snow falls through the lens; the moon becomes a coin of cream.',
  family: 'Engraving and lens · snow-globe bokeh',
  moment: '61°13′N · 23:58 · FULL MOON',
  theme: { paper: '#0C0E22', ink: '#E9ECF8' },
  stops: [
    { hex: '#FFF8E7', pos: 0 },
    { hex: '#EDEBE3', pos: 3 },
    { hex: '#B9C2DE', pos: 10 },
    { hex: '#6D78B0', pos: 26 },
    { hex: '#2E3570', pos: 50 },
    { hex: '#161A45', pos: 76 },
    { hex: '#0A0C24', pos: 100 },
  ],
  model: {
    kind: 'radial', cx: 64, cy: 14, cssShape: 'circle 2300px',
    label: 'RADIAL · CIRCLE · OKLAB',
    geometry: 'centre 64% 14% (384, 336 px) · r 2300 px',
  },
  texture: {
    technique: 'Bokeh: 7-blade aperture discs, bubble rims, onion rings, CA; moon, drifts',
    scale: 'discs 5–69 px · sharp flakes 0.8–2 px · drift λ 260 px',
    strength: 'disc 0.03–0.43 · rim ×1.8 · CA 2.5% · snow albedo 5–10',
    blend: 'screen (bokeh, flakes) · multiply (globe vignette 0.35)',
    seed: 0x5e0b0016,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed);
    const rnd = GS.rng(this.texture.seed);
    const MX = 384, MY = 336, RAD = 2300;
    const tAt = (x, y) => Math.hypot(x + 0.5 - MX, y + 0.5 - MY) / RAD;
    const drift = (x) => 2080 + 80 * N.fbm(x * 0.0032, 4.4, 3) + 8 * N.n2(x * 0.012, 1);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const t = tAt(x, y), c = R.get(t), i = (y * w + x) * 3;
      let m = 1;
      const dy = drift(x);
      if (y > dy) {
        // moonlit snow: high albedo, lit on the moon side of each drift
        const slope = drift(x + 2) - drift(x - 2);
        const shade = 0.75 + 0.25 * GS.clamp(0.5 - slope * 0.08) - 0.25 * GS.smooth(0, 300, y - dy) * 0;
        m = (5 + 5 * Math.exp(-(y - dy) / 50)) * shade * (0.92 + 0.08 * N.fbm(x * 0.02, y * 0.05, 3)) * (1 - 0.35 * GS.smooth(dy, dy + 340, y));
        if (GS.hash(x, y, 9) < 0.004) m += 6 * GS.hash(x, y, 10);   // ice glints
      }
      // the moon itself: a soft-edged disc with a faint halo
      const md = Math.hypot(x + 0.5 - MX, y + 0.5 - MY);
      if (y <= dy) m *= 1 + 0.9 * GS.smooth(25, 23, md) + 0.25 * Math.exp(-Math.max(0, md - 24) / 40);
      d[i] = c[0] * m; d[i + 1] = c[1] * m; d[i + 2] = c[2] * m;
    }
    // bokeh discs
    const add = new Float32Array(w * h * 3);
    const blades = 7, rot = 0.3;
    const polyR = (a) => { // radius of a regular heptagon (slightly rounded) at angle a, unit circumradius
      const seg = (2 * Math.PI) / blades;
      const k = ((a - rot) % seg + seg) % seg - seg / 2;
      const pr = Math.cos(Math.PI / blades) / Math.cos(k);
      return 0.65 * pr + 0.35;
    };
    const discs = [];
    for (let n = 0; n < 150; n++) {
      const r = 5 + Math.pow(rnd(), 3) * 64;
      discs.push({ x: rnd() * w, y: rnd() * 2250, r, b: 0.03 + 0.4 * Math.pow(rnd(), 2) * (12 / (r + 6)) });
    }
    discs.sort((a, b) => b.r - a.r);
    const CA = [1.025, 1.0, 0.975];
    for (const D of discs) {
      const c = R.get(Math.max(0, tAt(D.x, D.y) - 0.18));
      const x0 = Math.max(0, Math.floor(D.x - D.r * 1.05 - 2)), x1 = Math.min(w - 1, Math.ceil(D.x + D.r * 1.05 + 2));
      const y0 = Math.max(0, Math.floor(D.y - D.r * 1.05 - 2)), y1 = Math.min(h - 1, Math.ceil(D.y + D.r * 1.05 + 2));
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        const dx = x + 0.5 - D.x, dy = y + 0.5 - D.y, rr = Math.hypot(dx, dy), a = Math.atan2(dy, dx);
        const edgeR = D.r * polyR(a);
        const i = (y * w + x) * 3;
        for (let ch = 0; ch < 3; ch++) {
          const q = rr / (edgeR * CA[ch]);
          if (q > 1.06) continue;
          const inside = GS.smooth(1.0 + 0.6 / D.r * 6, 1.0 - 0.6 / D.r * 6, q);
          const rim = Math.exp(-((q - 0.94) ** 2) / 0.0025) * 0.8;
          const onion = 1 + 0.06 * Math.cos(q * 26);
          const v = D.b * (inside * (0.55 + 0.45 * q * q) * onion + rim * inside) * 1.8;
          add[i + ch] += (0.55 * c[ch] + 0.45 * 0.9) * v;
        }
      }
    }
    // sharp flakes
    for (let n = 0; n < 1800; n++) {
      const x = rnd() * w, y = rnd() * h, s = 0.8 + rnd() * 1.2, b = 0.25 + rnd() * 0.75;
      for (let oy = -2; oy <= 2; oy++) for (let ox = -2; ox <= 2; ox++) {
        const px = Math.floor(x) + ox, py = Math.floor(y) + oy;
        if (px < 0 || py < 0 || px >= w || py >= h) continue;
        const v = b * Math.exp(-((px + 0.5 - x) ** 2 + (py + 0.5 - y) ** 2) / (s * s * 0.5)), i = (py * w + px) * 3;
        add[i] += v * 0.92; add[i + 1] += v * 0.95; add[i + 2] += v;
      }
    }
    const glow = new Float32Array(add); GS.blur(glow, w, h, 3, 10);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 3;
      // glass-globe vignette: darker toward the side walls
      const ex = (x + 0.5 - 300) / 300;
      const vig = 1 - 0.35 * Math.pow(Math.abs(ex), 4);
      const spec = 0;
      for (let ch = 0; ch < 3; ch++) {
        let v = (d[i + ch] + add[i + ch] + 0.3 * glow[i + ch]) * vig + spec;
        v = v < 0.86 ? v : 0.86 + 0.14 * (1 - Math.exp(-(v - 0.86) / 0.14));
        d[i + ch] = v;
      }
    }
  },
});
