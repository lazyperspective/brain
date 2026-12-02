/* 05 — Kyoto Monsoon Dusk
   Experimental. A hidden autostereogram (magic eye): a rain-streak noise pattern is
   linked across an 88 px period by a depth map (torii gate, five-storey pagoda,
   puddle ripples) using Thimbleby–Inglis–Witten symmetric constraints. The pattern
   modulates the luminance of a linear 200° dusk ramp. */
GS.define({
  index: 5,
  slug: 'kyoto-monsoon-dusk',
  name: 'Kyoto Monsoon Dusk',
  desc: 'Rain slants across the lanterns. Diverge your eyes: a torii, a pagoda.',
  family: 'Autostereogram',
  moment: '35°00′N · 18:52 · TSUYU',
  theme: { paper: '#17132A', ink: '#F4E6DA' },
  stops: [
    { hex: '#1E1838', pos: 0 },
    { hex: '#46295F', pos: 24 },
    { hex: '#93406C', pos: 46 },
    { hex: '#D8644E', pos: 64 },
    { hex: '#F2A05A', pos: 80 },
    { hex: '#F8CF8A', pos: 92 },
    { hex: '#FCE9C2', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 200,
    label: 'LINEAR · 200° · OKLAB',
    geometry: 'axis through centre · length 2179 px (CSS convention)',
  },
  texture: {
    technique: 'Magic-eye autostereogram: a rain-dash and bokeh pattern hiding a torii, a pagoda and ripples',
    scale: 'period 88 px · parallax 0–18 px · dash 10–25 px · bokeh 4–11 px',
    strength: 'luminance 0.55–1.45 · roll-off 0.88',
    blend: 'multiply (pattern) · view wall-eyed',
    seed: 0x4b0700de,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 1);
    const T = GS.models.linear(200, w, h);
    const PERIOD = 88, DEPTH = 18;
    // ---- depth map (0 = far plane, 1 = near)
    const Z = new Float32Array(w * h);
    const box = (x, y, x0, y0, x1, y1) => x >= x0 && x <= x1 && y >= y0 && y <= y1;
    for (let yp = 0; yp < h; yp++) for (let x = 0; x < w; x++) {
      const y = yp * 2400 / h; // depth map authored on a 2400-unit design height
      let z = 0;
      // torii gate
      const cx = x - 300;
      const lift = 0.0016 * cx * cx;           // upturned kasagi
      if (box(x, y, 128, 330 - lift * 0.5, 472, 372 - lift * 0.35)) z = 1;
      if (box(x, y, 160, 392, 440, 420)) z = 1;          // shimaki
      if (box(x, y, 168, 488, 432, 512)) z = 1;          // nuki
      if (box(x, y, 288, 420, 312, 488)) z = 1;          // gakuzuka
      const pl = 196 + (y - 372) * 0.035, pr = 404 - (y - 372) * 0.035;
      if (y > 372 && y < 1040 && ((x > pl - 15 && x < pl + 15) || (x > pr - 15 && x < pr + 15))) z = 1;
      // five-storey pagoda (gojū-no-tō)
      if (y > 1170 && y < 2060) {
        const tier = Math.floor((y - 1250) / 150);
        if (y < 1250) { if (Math.abs(cx) < 5 + (y - 1170) * 0.02) z = 0.85; } // sorin spire
        else if (tier >= 0 && tier < 5) {
          const ty = (y - 1250) - tier * 150;
          const roofW = 150 + tier * 26;
          if (ty < 34) { const half = roofW * (0.55 + 0.45 * (ty / 34)) + (ty > 26 ? 10 : 0); if (Math.abs(cx) < half) z = 0.85; }
          else if (Math.abs(cx) < 78 + tier * 12) z = 0.62;
        }
      }
      // puddle ripples
      const rr = Math.hypot(cx, (y - 2260) * 2.4);
      if (rr < 250) z = Math.max(z, 0.3 + 0.25 * Math.cos(rr * 0.075) * (1 - rr / 250));
      Z[yp * w + x] = z;
    }
    GS.blur(Z, w, h, 1, 1.4);
    // ---- pattern + stereogram linking per row
    const same = new Int32Array(w);
    const lum = new Float32Array(w);
    // pattern: short slanted rain dashes on a jittered grid + lantern bokeh + soft fbm
    const pat = (x, y) => {
      let v = 0.62 + 0.16 * N.fbm(x * 0.02, y * 0.004, 3);
      const gx = Math.floor(x / 7), gy = Math.floor(y / 26);
      for (let oy = -1; oy <= 0; oy++) for (let ox = -1; ox <= 1; ox++) {
        const cx = gx + ox, cy = gy + oy, hsh = GS.ihash(cx, cy, 77);
        if ((hsh & 3) === 0) continue;
        const px = cx * 7 + (hsh & 255) / 255 * 7, py = cy * 26 + ((hsh >>> 8) & 255) / 255 * 26;
        const len = 10 + ((hsh >>> 16) & 15);
        // segment from (px,py) along slant (0.22, 1)
        const dx = x - px, dy = y - py, tt = GS.clamp((dx * 0.215 + dy * 0.976) / len, 0, 1);
        const ex = dx - 0.215 * len * tt, ey = dy - 0.976 * len * tt;
        const dist = Math.hypot(ex, ey);
        v += (0.55 * ((hsh >>> 20) & 7) / 7 + 0.2) * Math.max(0, 1 - dist / 1.1);
      }
      const bx = Math.floor(x / 34), by = Math.floor(y / 34), hb = GS.ihash(bx, by, 91);
      if ((hb & 31) === 0) {
        const r = 4 + (hb >>> 8 & 7);
        const dd = Math.hypot(x - (bx * 34 + 17), y - (by * 34 + 17));
        v += 0.32 * GS.smooth(r + 1.5, r - 1.5, dd) * (0.6 + 0.4 * GS.smooth(r - 3, r, dd));
      }
      return v;
    };
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) same[x] = x;
      for (let x = 0; x < w; x++) {
        const s = Math.round(PERIOD - DEPTH * Z[y * w + x]);
        let left = x - (s >> 1), right = left + s;
        if (left >= 0 && right < w) {
          for (let k = same[left]; k !== left && k !== right; k = same[left]) {
            if (k < right) left = k;
            else { same[left] = right; left = right; right = k; }
          }
          same[left] = right;
        }
      }
      for (let x = w - 1; x >= 0; x--) lum[x] = same[x] === x ? pat(x, y) : lum[same[x]];
      for (let x = 0; x < w; x++) {
        const c = R.get(T(x, y)), i = (y * w + x) * 3, L = lum[x];
        const hi = Math.max(0, L - 1.0) * 0.8;
        d[i] = c[0] * L + hi * 0.9; d[i + 1] = c[1] * L + hi * 0.55; d[i + 2] = c[2] * L + hi * 0.25;
      }
    }
    for (let i = 0; i < d.length; i++) {
      const v = d[i];
      d[i] = v < 0.88 ? v : 0.88 + 0.12 * (1 - Math.exp(-(v - 0.88) / 0.12));
    }
  },
});
