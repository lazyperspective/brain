/* 17 — Solar Flare
   Experimental. Base: a spiral gradient — a radial term plus a triangle-wave
   logarithmic spiral. Texture: slit-scan time smear. Each output row is a later
   frame of a rotating, boiling plasma scene; every pixel integrates 10 frames
   while the slit drifts, so the spiral tears into vertical filaments. */
GS.define({
  index: 17,
  slug: 'solar-flare',
  name: 'Solar Flare',
  desc: 'A spiral of plasma, scanned through a slit while it erupts.',
  family: 'Experimental · slit-scan',
  moment: 'AR 13664 · X8.7 · 171 Å',
  theme: { paper: '#140700', ink: '#FCEFD6' },
  stops: [
    { hex: '#FFFDF0', pos: 0 },
    { hex: '#FFF1A8', pos: 12 },
    { hex: '#FFD23F', pos: 30 },
    { hex: '#F59E0B', pos: 52 },
    { hex: '#B45309', pos: 74 },
    { hex: '#4A1D05', pos: 90 },
    { hex: '#120600', pos: 100 },
  ],
  model: {
    kind: 'spiral', angle: null,
    label: 'SPIRAL · LOG + RADIAL · OKLAB',
    geometry: 't = 0.65·r/1900 + 0.35·tri(θ/2π + 2.2 ln r) · c (300, 520)',
    css: (st) => `radial-gradient(in oklab circle 1900px at 50% 21.67%, ${st})`,
  },
  texture: {
    technique: 'Slit-scan: row = frame; 10-frame integration of rotating fbm plasma',
    scale: 'frame 1 px row · spin 0.0009 rad/frame · drift ±60 px · plasma 160 px',
    strength: 'plasma lum 0.55–1.45 · filament gain 0.6 · bloom 0.4',
    blend: 'multiply (plasma) + screen (filaments, bloom)',
    seed: 0x5f1a7e17,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed), N2 = GS.noise(this.texture.seed + 4);
    const CX = 300, CY = 520, RR = 1900;
    const tri = (s) => Math.abs(2 * (s - Math.floor(s)) - 1);
    const tAt = (x, y) => {
      const dx = x - CX, dy = y - CY, r = Math.max(1, Math.hypot(dx, dy));
      const th = Math.atan2(dy, dx);
      return 0.65 * (r / RR) + 0.35 * tri(th / (2 * Math.PI) + 2.2 * Math.log(r / 100));
    };
    const K = 10;
    const out = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let a0 = 0, a1 = 0, a2 = 0;
        for (let k = 0; k < K; k++) {
          const tau = y + k * 7;                                    // frame index (time)
          const spin = tau * 0.0009;
          const drift = 60 * Math.sin(tau * 0.004 + 1.5 * N2.n1(tau * 0.002));
          const sx = x + drift * (1 - k / K * 0.3), sy = y - k * 3;  // slit wanders, smear upward
          const dx = sx - CX, dy = sy - CY;
          const cs = Math.cos(spin), sn = Math.sin(spin);
          const rx = CX + dx * cs - dy * sn, ry = CY + dx * sn + dy * cs;
          const t = tAt(rx, ry);
          const pl = 0.55 + 0.9 * GS.clamp(0.5 + 0.7 * N.fbm(rx / 160, ry / 160 + tau * 0.004, 4));
          const c = R.get(t);
          a0 += c[0] * pl; a1 += c[1] * pl; a2 += c[2] * pl;
        }
        const i = (y * w + x) * 3;
        // vertical filaments: thin bright threads where the plasma persists across frames
        const fil = Math.pow(GS.clamp(0.5 + 0.8 * N2.n2(x * 0.09 + 30 * N.n1(y * 0.0007), y * 0.0016)), 6) * 0.6;
        const c = R.get(Math.max(0, tAt(x, y) - 0.25));
        out[i] = a0 / K + fil * c[0]; out[i + 1] = a1 / K + fil * c[1]; out[i + 2] = a2 / K + fil * c[2];
      }
    }
    const bl = new Float32Array(out);
    for (let i = 0; i < bl.length; i++) bl[i] = Math.max(0, bl[i] - 0.6);
    GS.blur(bl, w, h, 3, 18, 0.6, 1.6);
    for (let i = 0; i < d.length; i++) {
      const v = out[i] + 0.4 * bl[i];
      d[i] = v < 0.88 ? v : 0.88 + 0.12 * (1 - Math.exp(-(v - 0.88) / 0.12));
    }
  },
});
