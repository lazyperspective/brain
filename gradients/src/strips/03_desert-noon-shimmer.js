/* 03 — Desert Noon Shimmer
   Retro digital. Isometric pixel-art dune field (painter's algorithm voxel columns)
   at 4 px per pixel, coloured by a linear 180° base ramp, quantised with an 8x8
   Bayer ordered dither on ramp index and light level. Heat shimmer and an
   inferior mirage near the horizon. */
GS.define({
  index: 3,
  slug: 'desert-noon-shimmer',
  crisp: true, // hard pixel grid: enlarge nearest-neighbour at 2x
  name: 'Desert Noon Shimmer',
  desc: 'Zenith sun over the erg; the horizon wobbles and pools into sky.',
  family: 'Isometric pixel art',
  moment: '23°24′N · 12:03 · +46°C',
  theme: { paper: '#F3ECE0', ink: '#2B1C14' },
  stops: [
    { hex: '#2457C5', pos: 0 },
    { hex: '#7FB6EC', pos: 24 },
    { hex: '#EFE6D3', pos: 40 },
    { hex: '#F3C98C', pos: 52 },
    { hex: '#E39A55', pos: 72 },
    { hex: '#B4572C', pos: 88 },
    { hex: '#6E2E1C', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 180,
    label: 'LINEAR · 180° · OKLAB · SCREEN-SPACE',
    geometry: 'axis top → bottom · sampled per 3 px pixel · 200 × 700 grid',
  },
  texture: {
    technique: 'Isometric 2:1 voxel dunes, terraced in 1 px steps; 8×8 Bayer ordered dither',
    scale: 'pixel 3 px · tile 4 × 2 px · dune λ 30 tiles · shimmer 2 px',
    strength: '24 levels · light step 0.08 · shadow +0.30 t',
    blend: 'quantise × face light · mirage replace',
    seed: 0x0de5e127,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const P = 3, LW = w / P, LH = h / P;   // 200 x 700 logical pixels
    const N = GS.noise(this.texture.seed);
    const rnd = GS.rng(this.texture.seed);
    const HOR = 262;
    const BAYER = [0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26, 12, 44, 4, 36, 14, 46, 6, 38,
      60, 28, 52, 20, 62, 30, 54, 22, 3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25,
      15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21].map((v) => (v + 0.5) / 64);
    const bay = (x, y) => BAYER[(y & 7) * 8 + (x & 7)];
    // dune heightfield (logical px): asymmetric saw ridges, quantised to 1 px terraces
    const height = (u, v) => {
      const warp = 9 * N.fbm(u * 0.03, v * 0.03, 3);
      const ph = (u * 0.85 + v * 0.3 + warp) / 30 + 0.3 * N.n2(u * 0.03, v * 0.03);
      const f = GS.fract(ph);
      const saw = f < 0.7 ? f / 0.7 : (1 - f) / 0.3;
      const amp = 20 + 8 * N.n2(u * 0.02 + 4, v * 0.02);
      return Math.round(amp * Math.pow(GS.smooth(0, 1, saw), 1.2) + 1.5 * N.fbm(u * 0.08, v * 0.08, 2) + 2);
    };
    // painter's algorithm, back to front; each cell = 4x2 top + two 2-px side faces
    const T = new Float32Array(LW * LH).fill(-1);   // ramp t per logical pixel (-1 = sky)
    const Lt = new Float32Array(LW * LH);           // light level per logical pixel
    const Hh = new Float32Array(LW * LH);
    const put = (x, y, t, l, hh) => { if (x >= 0 && x < LW && y >= 0 && y < LH) { const k = y * LW + x; T[k] = t; Lt[k] = l; Hh[k] = hh; } };
    for (let s = 0; s <= LH - HOR + 60; s++) {
      for (let dd = -60; dd <= 60; dd++) {
        if (((s + dd) & 1) !== 0) continue;
        const u = (s + dd) / 2, v = (s - dd) / 2;
        const hh = height(u, v);
        const cx = dd * 2 + LW / 2, cy = HOR + s - hh;
        const hf = Math.min(height(u + 1, v), height(u, v + 1));
        const drop = Math.max(2, (hh - hf) + 3);
        const lam = GS.clamp(1.0 + (height(u - 1, v) - height(u + 1, v)) * 0.07 + (height(u, v - 1) - height(u, v + 1)) * 0.035, 0.62, 1.16);
        for (let x = cx - 2; x < cx + 2; x++) for (let y = cy; y < cy + 2; y++) put(x, y, (y + 0.5) / LH, lam, hh);
        for (let y = cy + 2; y < cy + 2 + drop; y++) {
          put(cx - 2, y, (y + 0.5) / LH, 0.8, hh); put(cx - 1, y, (y + 0.5) / LH, 0.8, hh);
          put(cx, y, (y + 0.5) / LH, 0.6, hh); put(cx + 1, y, (y + 0.5) / LH, 0.6, hh);
        }
        // crest highlight: brighten the top of cells that sit higher than the cell behind
      }
    }
    // a small caravan on a crest
    const camel = ['..##......', '.####...#.', '#######.##', '..######..', '..#.#..#.#', '..#.#..#.#'];
    for (let c = 0; c < 4; c++) {
      const x0 = 46 + c * 13, base = (() => { for (let y = HOR; y < LH; y++) if (T[y * LW + x0 + 5] >= 0) return y; return LH; })();
      camel.forEach((row, ry) => [...row].forEach((ch, rx) => { if (ch === '#') put(x0 + rx, base - 6 + ry, 1, 0.16, 0); }));
    }
    const out = new Float32Array(LW * LH * 3);
    const sunX = 142, sunY = 52;
    for (let y = 0; y < LH; y++) {
      const sh = Math.exp(-Math.abs(y - HOR - 4) / 10);
      const off = Math.round(2.4 * sh * Math.sin(y * 2.1 + 3 * N.n2(y * 0.2, 3.3)));
      for (let x = 0; x < LW; x++) {
        const xs = Math.min(LW - 1, Math.max(0, x + off));
        const k = y * LW + xs;
        let t, light;
        if (T[k] >= 0) {
          t = T[k];
          // light quantised to 0.08 steps with Bayer dither: crisp pixel-art shading
          light = Lt[k] < 0.3 ? Lt[k] : 0.6 + Math.floor((Lt[k] - 0.6) / 0.08 + bay(x + 4, y + 2)) * 0.08;
          const m = Math.exp(-(y - HOR) / 7) * GS.smooth(5, 2, Hh[k]);
          if (m > 0.25 + 0.5 * bay(x, y)) { t = (2 * HOR - y + 0.5) / LH; light = 1.02; }
        } else {
          t = (y + 0.5) / LH;
          const dsun = Math.hypot(x + 0.5 - sunX, y + 0.5 - sunY);
          light = 1 + (dsun < 9 ? 1.5 : 0.5 * Math.exp(-(dsun - 9) / 18));
          if (dsun < 9) t = 0.4;
        }
        const tq = Math.min(23, Math.floor(GS.clamp(t) * 23 + bay(x, y))) / 23;
        let lq = light;
        if (T[k] < 0 && light > 1 && light < 2) lq = 1 + Math.floor((light - 1) * 4 + bay(x + 2, y + 1)) / 4; // dithered halo
        // hue-shifted shading: shadows step deeper along the ramp, highlights step back
        let ts = tq, gain = lq;
        if (T[k] >= 0 && lq > 0.3) {
          if (lq < 1) { ts = tq + (1 - lq) * 0.3; gain = 0.8 + 0.2 * lq; }
          else { ts = tq - (lq - 1) * 0.45; gain = 1; }
        }
        const c = R.get(ts), o = (y * LW + x) * 3;
        out[o] = c[0] * gain; out[o + 1] = c[1] * gain; out[o + 2] = c[2] * gain;
      }
    }
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const o = ((y / P | 0) * LW + (x / P | 0)) * 3, i = (y * w + x) * 3;
      for (let k = 0; k < 3; k++) { const v = out[o + k]; d[i + k] = v > 1 ? 1 : v; }
    }
  },
});
