/* 09 — Nebula Birth
   Cinematic light. Base: domain-warped fbm (q/r double warp) blended with a radial
   core term. Texture: volumetric dust absorption with reddening, emission bloom,
   a young cluster, anamorphic horizontal streak flares, ACES and grain. */
GS.define({
  index: 9,
  slug: 'nebula-birth',
  name: 'Nebula Birth',
  desc: 'Pillars of cold dust split open; a cluster of new suns looks out.',
  family: 'Cinematic light · volumetric dust',
  moment: 'RA 10h45m · −59°52′ · 7,500 ly',
  theme: { paper: '#05070D', ink: '#E7EEF6' },
  stops: [
    { hex: '#04070F', pos: 0 },
    { hex: '#0D2447', pos: 22 },
    { hex: '#1F5A86', pos: 42 },
    { hex: '#4FA3B8', pos: 60 },
    { hex: '#E8B572', pos: 76 },
    { hex: '#FFE2B0', pos: 90 },
    { hex: '#FFFFFF', pos: 100 },
  ],
  model: {
    kind: 'domain-warp', angle: null,
    label: 'DOMAIN-WARPED FBM · OKLAB',
    geometry: 't = 0.62·fbm(p + 1.2q) + 0.38·(1 − d/1100) · core (330, 900)',
    css: (st) => `radial-gradient(in oklab circle 1100px at 55% 37.5%, ${st.split(', ').reverse().map((s) => { const [c, p] = s.split(' '); return `${c} ${100 - parseFloat(p)}%`; }).join(', ')})`,
  },
  texture: {
    technique: 'Dust pillars + ridged lanes (τ reddening), emission bloom, anamorphic flares',
    scale: 'warp 700 px · dust 140 px · streak 9 flares, L 70–200 px · 2,420 stars',
    strength: 'τ lanes 1.6, pillars 2.3 · bloom 0.5 · flare 0.6 · grain 0.03',
    blend: 'multiply (absorption) + screen (stars, flares) → ACES filmic',
    seed: 0x0eb01a09,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 5), N3 = GS.noise(this.texture.seed + 11);
    const rnd = GS.rng(this.texture.seed);
    const CX = 330, CY = 900;
    const PILLARS = [{ x: 150, w: 70, tip: 1380, lean: 0.04 }, { x: 330, w: 95, tip: 1220, lean: 0.0 }, { x: 500, w: 55, tip: 1560, lean: -0.05 }];
    const tAt = (x, y) => {
      const px = x / 700, py = y / 700;
      const rx = N3.fbm(px + 5.2, py + 1.3, 3), ry = N3.fbm(px + 8.3, py + 2.8, 3);
      const qx = N2.fbm(px + 1.0 * rx, py + 1.0 * ry, 4), qy = N2.fbm(px + 1.0 * rx + 1.7, py + 1.0 * ry + 9.2, 4);
      const f = 0.5 + 0.6 * N.fbm(px + 1.2 * qx, py + 1.2 * qy, 5, 2.0, 0.42);
      const core = 1 - Math.hypot(x - CX, y - CY) / 1100;
      return 0.62 * f + 0.38 * core;
    };
    const lin = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const t = tAt(x, y), c = R.get(t), i = (y * w + x) * 3;
      // dust: ridged lanes, denser away from the core, carved by the radiation front
      const r = Math.hypot(x - CX, y - CY);
      const lane = N2.ridge(x / 140 + 3, y / 180, 5);
      const front = GS.smooth(180, 520, r);
      let tau = 1.6 * Math.pow(lane, 1.8) * front * (0.6 + 0.4 * N3.fbm(x * 0.003, y * 0.003, 3));
      // three dust pillars rising from the bottom toward the cluster
      let pil = 0;
      for (const P of PILLARS) {
        if (y < P.tip) continue;
        const k = (y - P.tip) / (h - P.tip);
        const half = P.w * (0.25 + 0.75 * Math.sqrt(k)) * (1 + 0.35 * N.fbm(y * 0.01, P.x, 3));
        const cx = P.x + P.lean * (h - y) + 30 * N3.fbm(y * 0.004, P.x * 0.1, 3);
        const dd = Math.abs(x - cx) / half;
        const tipSoft = GS.smooth(P.tip, P.tip + 60, y + 25 * N.n2(x * 0.05, P.x));
        pil = Math.max(pil, GS.smooth(1.05, 0.75, dd + 0.25 * N2.fbm(x * 0.03, y * 0.03, 3)) * tipSoft);
      }
      tau += 2.3 * pil;
      const em = 0.7 + 0.9 * Math.pow(GS.clamp(t), 2.2);
      lin[i] = c[0] * em * Math.exp(-tau * 0.55);
      lin[i + 1] = c[1] * em * Math.exp(-tau * 0.8);
      lin[i + 2] = c[2] * em * Math.exp(-tau * 1.05);
      // pillar bodies: dim, warm, self-shadowed volume lit from the cluster above
      if (pil > 0) {
        const vol = 0.5 + 0.5 * N.fbm(x * 0.02, y * 0.02, 4);
        const lit = pil * vol * 0.16 * GS.smooth(2300, 1200, y);
        lin[i] += lit * 1.0; lin[i + 1] += lit * 0.62; lin[i + 2] += lit * 0.4;
      }
      // rim light on dust edges facing the core
      const rim = Math.max(0, lane - 0.55) * GS.smooth(520, 200, r) * 1.2 + pil * (1 - pil) * 4 * 0.22 * GS.smooth(1700, 900, r);
      lin[i] += rim * 1.0; lin[i + 1] += rim * 0.8; lin[i + 2] += rim * 0.6;
    }
    // stars: field + young cluster around the core
    const stars = [];
    for (let n = 0; n < 2000; n++) stars.push([rnd() * w, rnd() * h, Math.pow(rnd(), 7) * 2.2 + 0.03]);
    for (let n = 0; n < 420; n++) {
      const a = rnd() * Math.PI * 2, rr = Math.abs(rnd.gauss()) * 120;
      stars.push([CX + Math.cos(a) * rr, CY + Math.sin(a) * rr * 0.8, Math.pow(rnd(), 4) * 3.2 + 0.08]);
    }
    const fl = new Float32Array(w * h * 3);
    const flareMin = stars.map((s) => s[2]).sort((a, b) => b - a)[8];
    for (const [sx, sy, b] of stars) {
      const xi = Math.floor(sx), yi = Math.floor(sy);
      const warm = rnd();
      const col = warm < 0.25 ? [1, 0.82, 0.62] : warm < 0.75 ? [0.92, 0.95, 1] : [0.72, 0.84, 1];
      const R0 = b > 1 ? 3 : 1;
      for (let oy = -R0; oy <= R0; oy++) for (let ox = -R0; ox <= R0; ox++) {
        const px = xi + ox, py = yi + oy;
        if (px < 0 || py < 0 || px >= w || py >= h) continue;
        const dd = (px + 0.5 - sx) ** 2 + (py + 0.5 - sy) ** 2, v = b * Math.exp(-dd / 0.6);
        const i = (py * w + px) * 3;
        lin[i] += v * col[0]; lin[i + 1] += v * col[1]; lin[i + 2] += v * col[2];
      }
      if (b > flareMin) { // anamorphic streak: long horizontal blue-cyan flare
        const L = 70 + b * 40;
        for (let px = Math.max(0, Math.floor(sx - L * 3)); px < Math.min(w, sx + L * 3); px++) {
          for (let oy = -2; oy <= 2; oy++) {
            const py = yi + oy; if (py < 0 || py >= h) continue;
            const v = 0.6 * b * 0.12 * Math.exp(-Math.abs(px + 0.5 - sx) / L) * Math.exp(-(oy * oy) / 1.1);
            const i = (py * w + px) * 3;
            fl[i] += v * 0.45; fl[i + 1] += v * 0.75; fl[i + 2] += v * 1.15;
          }
        }
      }
    }
    const bl = new Float32Array(w * h * 3);
    for (let i = 0; i < bl.length; i++) bl[i] = Math.max(0, lin[i] - 0.55);
    GS.blur(bl, w, h, 3, 16);
    const bl2 = new Float32Array(bl); GS.blur(bl2, w, h, 3, 50);
    for (let i = 0; i < w * h; i++) {
      const g = (GS.hash(i, 5, 9) + GS.hash(i, 6, 9) - 1) * 0.03 * 2;
      for (let ch = 0; ch < 3; ch++) {
        const v = (lin[i * 3 + ch] + 0.5 * bl[i * 3 + ch] + 0.35 * bl2[i * 3 + ch] + fl[i * 3 + ch]) * 1.1;
        d[i * 3 + ch] = GS.clamp(GS.aces(v) * (1 + g));
      }
    }
  },
});
