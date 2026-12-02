/* 19 — Misty Fjord Dawn
   Water + lens. Base: a mirrored linear ramp — t is the distance from the horizon,
   so sky and water share one gradient. Texture: four fjord-wall ridges with aerial
   perspective and low mist, a rowing boat, mirror reflection with rippled wave
   distortion and glints, and tilt-shift blur bands (sharp horizon, soft top/bottom). */
GS.define({
  index: 19,
  slug: 'misty-fjord-dawn',
  name: 'Misty Fjord Dawn',
  desc: 'Still water folds the sky in half; one boat keeps the seam.',
  family: 'Water · mirror + tilt-shift',
  moment: '61°06′N · 04:52 · 0.4 m/s',
  theme: { paper: '#F3EEEE', ink: '#23304D' },
  stops: [
    { hex: '#FFE6D2', pos: 0 },
    { hex: '#F7C9C4', pos: 14 },
    { hex: '#D9B6CF', pos: 32 },
    { hex: '#A3A9CC', pos: 54 },
    { hex: '#6A7EA8', pos: 76 },
    { hex: '#3B4D78', pos: 100 },
  ],
  model: {
    kind: 'mirrored', angle: 180,
    label: 'MIRRORED LINEAR · 180° · OKLAB',
    geometry: 't = |y − 1300| / 1300 · axis = horizon at 54.2%',
    css: (st) => {
      const s = st.split(', ').map((e) => { const [c, p] = e.split(' '); return [c, parseFloat(p)]; });
      const up = s.slice().reverse().map(([c, p]) => `${c} ${(54.1667 - p * 0.541667).toFixed(2)}%`);
      const dn = s.filter(([, p]) => p <= 84.6).map(([c, p]) => `${c} ${(54.1667 + p * 0.541667).toFixed(2)}%`);
      return `linear-gradient(in oklab 180deg, ${up.concat(dn.slice(1)).join(', ')})`;
    },
  },
  texture: {
    technique: 'Ridges + mist, rowing boat, rippled mirror reflection, tilt-shift bands',
    scale: 'ripple λ 6–40 px · sharp band ±150 px · blur σ 0→9 px',
    strength: 'ridge shade 0.42→0.86 · reflection 0.86 · ripple ±15 px',
    blend: 'multiply (ridges, reflection) · screen (mist, glints)',
    seed: 0xf10d0019,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 7);
    const H0 = 1300;
    const tAt = (y) => Math.abs(y + 0.5 - H0) / 1300;
    // sky + ridges (above the horizon)
    const ridges = [
      { amp: 820, base: 120, edge: 1.5, k: 0.0035, shade: 0.86, fog: 0.72 },
      { amp: 640, base: 70, edge: 1.9, k: 0.005, shade: 0.72, fog: 0.5 },
      { amp: 500, base: 40, edge: 2.4, k: 0.007, shade: 0.58, fog: 0.3 },
      { amp: 380, base: 18, edge: 3.0, k: 0.01, shade: 0.42, fog: 0.12 },
    ];
    const ridgeTop = ridges.map((r, ri) => {
      const arr = new Float32Array(w);
      const side = ri % 2 ? -1 : 1;
      for (let x = 0; x < w; x++) {
        const e = Math.abs((x - 300 - side * 40 * ri) / 330);
        const wall = Math.pow(GS.clamp(e), r.edge);
        const crag = N.ridge(x * r.k + ri * 7, ri * 3.3, 5);
        arr[x] = H0 - r.base - r.amp * wall * (0.75 + 0.35 * crag) - 30 * crag;
      }
      return arr;
    });
    const sky = new Float32Array(w * H0 * 3);
    for (let y = 0; y < H0; y++) for (let x = 0; x < w; x++) {
      const t = tAt(y), c = R.get(t), i = (y * w + x) * 3;
      let col = [c[0], c[1], c[2]];
      ridges.forEach((r, ri) => {
        if (y < ridgeTop[ri][x]) return;
        const depth = (y - ridgeTop[ri][x]);
        const tex = 0.9 + 0.1 * N2.fbm(x * 0.03, y * 0.01 + ri, 3);
        const s = r.shade * tex * (1 - 0.08 * GS.smooth(0, 200, depth));
        const mist = r.fog + (1 - r.fog) * 0.75 * GS.smooth(H0 - 160, H0, y) * (0.6 + 0.4 * N.fbm(x * 0.006, y * 0.02 + ri, 3));
        for (let ch = 0; ch < 3; ch++) col[ch] = c[ch] * s * (1 - mist) + c[ch] * 1.04 * mist;
      });
      // low mist band over the water line
      const band = 0.18 * Math.exp(-((y - (H0 - 40)) ** 2) / 4000) * (0.6 + 0.4 * N.fbm(x * 0.008, y * 0.03, 3));
      for (let ch = 0; ch < 3; ch++) sky[i + ch] = col[ch] * (1 - band) + 1.0 * band * R.get(0)[ch];
    }
    // boat (silhouette) on the horizon, slightly right of centre
    const boat = (x, y) => {
      const bx = 352, by = H0 - 2;
      const hull = y > by - 7 && y <= by && Math.abs(x - bx) < 26 - (by - y) * 0.6 * 0 - Math.max(0, (y - by + 7)) * 1.6;
      const rower = Math.hypot(x - (bx - 2), y - (by - 13)) < 3.2 || (Math.abs(x - (bx - 2)) < 2.4 && y > by - 12 && y <= by - 6);
      const oar = Math.abs((y - (by - 8)) - (x - bx + 2) * 0.32) < 0.8 && x > bx - 22 && x < bx + 18;
      return hull || rower || oar;
    };
    const ink = R.get(1);
    const full = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 3;
      if (y < H0) {
        let v = [sky[i], sky[i + 1], sky[i + 2]];
        if (boat(x, y)) v = [ink[0] * 0.5, ink[1] * 0.5, ink[2] * 0.5];
        full[i] = v[0]; full[i + 1] = v[1]; full[i + 2] = v[2];
      } else {
        // reflection with ripple distortion, growing toward the viewer
        const dz = y - H0;
        const A = 1.5 + 14 * GS.smooth(0, 1100, dz);
        const ripX = A * (0.6 * Math.sin(dz * (0.9 - 0.75 * GS.smooth(0, 1100, dz)) + 2 * N.n2(x * 0.01, dz * 0.02)) + 0.4 * N2.n2(x * 0.03, dz * 0.08));
        const ripY = A * 0.6 * N.n2(x * 0.02 + 5, dz * 0.12);
        const sx = Math.max(0, Math.min(w - 1, Math.round(x + ripX)));
        const sy = Math.max(0, Math.min(H0 - 1, Math.round(H0 - 1 - dz + ripY)));
        let v;
        if (boat(sx, sy)) v = [ink[0] * 0.45, ink[1] * 0.45, ink[2] * 0.45];
        else { const j = (sy * w + sx) * 3; v = [sky[j], sky[j + 1], sky[j + 2]]; }
        const t = tAt(y), c = R.get(t), k = 0.86;
        const glint = Math.pow(GS.clamp(N2.n2(x * 0.05, dz * 0.4)), 10) * 2.5 * Math.exp(-dz / 600);
        for (let ch = 0; ch < 3; ch++) full[i + ch] = v[ch] * k * 0.75 + c[ch] * 0.25 * k + glint * R.get(0)[ch];
        // boat wake
        const wake = Math.exp(-Math.abs(Math.abs(x - 352) - dz * 1.6) / 2) * Math.exp(-dz / 60) * 0.25;
        for (let ch = 0; ch < 3; ch++) full[i + ch] += wake;
      }
    }
    // tilt-shift: blend blur pyramid by distance from the horizon band
    const levels = [0, 2.5, 5, 9].map((s) => { const b = new Float32Array(full); if (s) GS.blur(b, w, h, 3, s); return b; });
    for (let y = 0; y < h; y++) {
      const dist = Math.max(0, Math.abs(y - H0) - 150);
      const lv = Math.min(2.999, Math.pow(dist / 900, 1.3) * 3);
      const l0 = Math.floor(lv), f = lv - l0;
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 3;
        for (let ch = 0; ch < 3; ch++) d[i + ch] = levels[l0][i + ch] * (1 - f) + levels[l0 + 1][i + ch] * f;
      }
    }
  },
});
