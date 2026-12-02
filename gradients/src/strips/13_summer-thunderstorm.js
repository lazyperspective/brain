/* 13 — Thunderstorm
   Experimental. A synthetic spectrogram of a storm: frequency runs left to right
   (log scale), time runs down. The base gradient is linear 90° along the frequency
   axis; spectral energy (in dB) modulates its luminance. Rain hiss, thunder rumble,
   broadband lightning cracks and a harmonic wind howl. */
GS.define({
  index: 13,
  slug: 'summer-thunderstorm',
  crisp: true, // hard pixel grid: enlarge nearest-neighbour at 2x
  name: 'Summer Thunderstorm',
  desc: 'Seven strikes heard as frequencies: crack white, then rumble violet.',
  family: 'Spectrogram',
  moment: '51°30′N · 16:05 · 4 MIN 12 S',
  theme: { paper: '#0D0C17', ink: '#E6E8F7' },
  stops: [
    { hex: '#1B1433', pos: 0 },
    { hex: '#3A2F6B', pos: 24 },
    { hex: '#4F5E9E', pos: 46 },
    { hex: '#7E9CCB', pos: 66 },
    { hex: '#C6D8F0', pos: 84 },
    { hex: '#FFF6D8', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 90,
    label: 'LINEAR · 90° · OKLAB · FREQUENCY AXIS',
    geometry: 'x = log₂ frequency 20 Hz–20 kHz · y = time 0–252 s',
  },
  texture: {
    technique: 'Synthetic spectrogram: rain hiss and clicks, rolling rumble, seven strikes, wind harmonics',
    scale: 'bin 3 × 2 px · 200 bins × 1050 frames · 50 dB range',
    strength: 'lum = ((dB + 50) / 50)^1.25 · gutter 0.20',
    blend: 'multiply (energy) · screen (bloom 0.18)',
    seed: 0x7d0e5713,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const rnd = GS.rng(this.texture.seed);
    const N = GS.noise(this.texture.seed);
    const BW = 3, FH = 2, NB = w / BW, NF = h / FH;
    const strikes = [];
    let tf = 61;
    for (let k = 0; k < 7; k++) { strikes.push({ t: tf, a: 0.05 + rnd() * 0.12, D: 50 + rnd() * 110, ret: 1 + (rnd() * 3 | 0) }); tf += 79 + rnd() * 105; }
    const E = new Float32Array(NB * NF);
    for (let f = 0; f < NF; f++) {
      const f0 = 0.16 + 0.05 * Math.sin(f * 0.006) + 0.04 * N.fbm(f * 0.004, 3.3, 3); // wind fundamental
      const gust = GS.smooth(-0.3, 0.4, N.fbm(f * 0.003, 9.1, 3));
      const rain = 0.35 + 1.2 * GS.smooth(-0.4, 0.5, N.fbm(f * 0.006, 1.7, 4));
      // raindrop clicks: short broadband ticks over random bands
      const clicks = [];
      for (let c = 0; c < 4; c++) if (GS.hash(f, c, 5) < 0.55 * rain) {
        const c0 = GS.hash(f, c, 6), span = 0.15 + 0.6 * GS.hash(f, c, 7);
        clicks.push([c0, c0 + span, 0.004 + 0.03 * Math.pow(GS.hash(f, c, 8), 3)]);
      }
      for (let b = 0; b < NB; b++) {
        const fr = (b + 0.5) / NB; // 0..1 log-frequency
        const speckle = -0.5 * Math.log((1e-6 + GS.hash(b, f, 41)) * (1e-6 + GS.hash(b, f, 43))); // gamma(2): averaged STFT speckle
        let e = 0.0011 * rain * (0.2 + 1.2 * fr * (1.2 - 0.6 * fr)) * speckle;
        for (const [c0, c1, amp] of clicks) if (fr > c0 && fr < c1) e += amp * speckle * 0.7;
        for (const s of strikes) {
          const dt = f - s.t;
          if (dt < -2) continue;
          let crack = 0;
          for (let r = 0; r < s.ret; r++) { const dr = dt - r * 7; if (dr >= 0) crack += Math.exp(-dr / (0.8 + 1.6 * (1 - fr))) * (r ? 0.5 : 1); }
          crack *= s.a * 4 * (0.35 + 0.65 * fr);
          const roll = 0.25 + 0.75 * GS.smooth(-0.2, 0.6, N.fbm(f * 0.05, s.t * 0.1, 3));
          const rumble = dt < 0 ? 0 : s.a * 2.6 * Math.exp(-dt / s.D) * Math.exp(-fr / 0.1) * roll * GS.smooth(0, 8, dt);
          e += (crack + rumble) * (0.45 + 0.55 * speckle);
        }
        for (let n = 1; n <= 7; n++) {
          const fn = f0 + Math.log2(n) * 0.11; // harmonics on a log axis
          e += gust * 0.05 / n * Math.exp(-(((fr - fn) / 0.006) ** 2));
        }
        E[f * NB + b] = e;
      }
    }
    const out = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) {
      const f = (y / FH) | 0;
      for (let x = 0; x < w; x++) {
        const b = (x / BW) | 0;
        const db = 10 * Math.log10(E[f * NB + b] + 1e-9);
        let L = GS.clamp((db + 50) / 50);
        L = Math.pow(L, 1.25) * 1.15;
        if (x % BW === BW - 1) L *= 0.8; // bin gutter
        const c = R.get((x + 0.5) / w), i = (y * w + x) * 3;
        out[i] = c[0] * L; out[i + 1] = c[1] * L; out[i + 2] = c[2] * L;
      }
    }
    const bl = new Float32Array(out);
    for (let i = 0; i < bl.length; i++) bl[i] = Math.max(0, bl[i] - 0.5);
    GS.blur(bl, w, h, 3, 6, 1, 0.5);
    for (let i = 0; i < d.length; i++) {
      const v = out[i] + 0.18 * bl[i];
      d[i] = v < 0.9 ? v : 0.9 + 0.1 * (1 - Math.exp(-(v - 0.9) / 0.1));
    }
  },
});
