/* 15 — Coral Reef
   Print and toy. Base: conic ramp (wrapping coral to coral). The field, with a few
   printed toy-fish shapes, is separated into CMYK and printed as a lithographed tin
   toy: rotated AM halftone screens, plate mis-registration, riso-like ink grain,
   brushed tin-plate sheen and worn chips. */
GS.define({
  index: 15,
  slug: 'coral-reef',
  name: 'Coral Reef',
  desc: 'A wind-up reef in lithographed tin: four plates, never quite aligned.',
  family: 'Print and toy · tin-litho halftone',
  moment: '16°45′S · 10:30 · DEPTH 4 m',
  theme: { paper: '#F4EFE4', ink: '#2A1E22' },
  stops: [
    { hex: '#FF6F61', pos: 0 },
    { hex: '#FFB38A', pos: 16 },
    { hex: '#FFE3A3', pos: 32 },
    { hex: '#3FD0C9', pos: 48 },
    { hex: '#1C8FB0', pos: 64 },
    { hex: '#F25C8A', pos: 82 },
    { hex: '#FF6F61', pos: 100 },
  ],
  model: {
    kind: 'conic', from: 158, cx: 50, cy: 55,
    label: 'CONIC · FROM 158° · OKLAB',
    geometry: 'centre 50% 55% (300, 1320 px) · clockwise, wraps 0 = 100%',
  },
  texture: {
    technique: 'CMYK AM halftone, 4 screen angles, plate mis-registration, tin sheen',
    scale: 'cell 8 px · C15° M75° Y0° K45° · offsets ≤ 2.6 px',
    strength: 'GCR 0.6 · ink grain 0.22 · sheen 0.10 · wear 0.6%',
    blend: 'multiply (subtractive inks over tin enamel)',
    seed: 0x0c0a1215,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const N = GS.noise(this.texture.seed);
    const rnd = GS.rng(this.texture.seed);
    const T = GS.models.conic(300, 1320, 158);
    // 1. contone art (sRGB 0..1): conic ramp + printed toy fish
    const art = new Float32Array(w * h * 3);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const c = R.get(T(x, y)), i = (y * w + x) * 3;
      art[i] = GS.l2s(c[0]); art[i + 1] = GS.l2s(c[1]); art[i + 2] = GS.l2s(c[2]);
    }
    const { ctx } = GS.canvas(w, h);
    const fish = (x, y, s, dir, col, stripe) => {
      ctx.save(); ctx.translate(x, y); ctx.scale(dir * s, s);
      ctx.fillStyle = col;
      ctx.beginPath(); ctx.ellipse(0, 0, 40, 22, 0, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.moveTo(32, 0); ctx.lineTo(62, -20); ctx.lineTo(56, 0); ctx.lineTo(62, 20); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(-6, -20); ctx.quadraticCurveTo(10, -38, 22, -16); ctx.fill();
      ctx.fillStyle = stripe;
      for (const sx of [-8, 12]) { ctx.beginPath(); ctx.ellipse(sx, 0, 5, 20, 0, 0, Math.PI * 2); ctx.fill(); }
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(-24, -5, 5.5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#111'; ctx.beginPath(); ctx.arc(-25, -5, 2.6, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    };
    const spots = [[150, 330, 1.3, 1], [430, 620, 0.9, -1], [210, 960, 1.6, -1], [470, 1820, 1.2, 1], [120, 2080, 0.8, 1], [380, 2250, 1.0, -1]];
    for (const [fx, fy, s, dir] of spots) {
      const t = T(fx, fy);
      fish(fx, fy, s, dir, R.css((t + 0.5) % 1), R.css((t + 0.33) % 1));
    }
    // bubbles
    for (let k = 0; k < 40; k++) {
      const bx = rnd() * w, by = rnd() * h, br = 3 + rnd() * 9;
      ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.lineWidth = 2.2; ctx.beginPath(); ctx.arc(bx, by, br, 0, Math.PI * 2); ctx.stroke();
    }
    const ov = ctx.getImageData(0, 0, w, h).data;
    for (let k = 0; k < w * h; k++) {
      const a = ov[k * 4 + 3] / 255;
      if (a > 0) for (let c = 0; c < 3; c++) art[k * 3 + c] = art[k * 3 + c] * (1 - a) + (ov[k * 4 + c] / 255) * a;
    }
    // 2. separation with grey-component replacement
    const sep = (x, y) => {
      const xi = Math.max(0, Math.min(w - 1, Math.round(x))), yi = Math.max(0, Math.min(h - 1, Math.round(y)));
      const i = (yi * w + xi) * 3, r = art[i], g = art[i + 1], b = art[i + 2];
      const k = (1 - Math.max(r, g, b)) * 0.6;
      const den = 1 - k || 1;
      return [GS.clamp((1 - r - k) / den), GS.clamp((1 - g - k) / den), GS.clamp((1 - b - k) / den), k];
    };
    const plates = [
      { ang: 15, off: [2.2, -1.1], ink: GS.hexToLin('#00A0DC') },
      { ang: 75, off: [-1.6, 1.9], ink: GS.hexToLin('#E5007E') },
      { ang: 0, off: [0.8, 2.6], ink: GS.hexToLin('#FFE500') },
      { ang: 45, off: [0, 0], ink: GS.hexToLin('#231F20') },
    ].map((p) => ({ ...p, c: Math.cos((p.ang * Math.PI) / 180), s: Math.sin((p.ang * Math.PI) / 180) }));
    const CELL = 8;
    const enamel = GS.hexToLin('#F4EFE4'), tin = GS.hexToLin('#C9CED3');
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 3;
      const sheen = 1 + 0.1 * Math.sin(x * 0.011 + 0.6 * N.n2(x * 0.004, 2)) + 0.03 * N.n2(x * 1.3, y * 0.01);
      let col = [enamel[0] * sheen, enamel[1] * sheen, enamel[2] * sheen];
      const grain = 1 - 0.22 * Math.max(0, N.n2(x * 0.55, y * 0.55));
      for (let p = 0; p < 4; p++) {
        const P = plates[p];
        const px = x + 0.5 - P.off[0], py = y + 0.5 - P.off[1];
        const cov = sep(px, py)[p] * grain;
        if (cov <= 0.002) continue;
        // rotated screen; round dot spot function
        const u = (px * P.c + py * P.s) / CELL, v = (-px * P.s + py * P.c) / CELL;
        const fu = u - Math.floor(u) - 0.5, fv = v - Math.floor(v) - 0.5;
        const spot = (2 - Math.cos(2 * Math.PI * fu) - Math.cos(2 * Math.PI * fv)) / 4; // 0 centre .. 1 corner
        const ink = GS.smooth(spot - 0.045, spot + 0.045, cov);
        for (let c = 0; c < 3; c++) col[c] *= 1 - ink * (1 - P.ink[c]) * 0.96;
      }
      d[i] = col[0]; d[i + 1] = col[1]; d[i + 2] = col[2];
    }
    // 3. wear: chips and scratches revealing the tin plate
    for (let k = 0; k < 160; k++) {
      let x = rnd() * w, y = rnd() * h;
      const len = 4 + rnd() * 60, a = rnd() * Math.PI, chip = rnd() < 0.3;
      for (let s = 0; s < (chip ? 1 : len); s++) {
        const r0 = chip ? 1.5 + rnd() * 3 : 0.6;
        for (let oy = -3; oy <= 3; oy++) for (let ox = -3; ox <= 3; ox++) {
          const px = Math.round(x) + ox, py = Math.round(y) + oy;
          if (px < 0 || py < 0 || px >= w || py >= h || ox * ox + oy * oy > r0 * r0) continue;
          const i = (py * w + px) * 3;
          for (let c = 0; c < 3; c++) d[i + c] = d[i + c] * 0.3 + tin[c] * 0.7;
        }
        x += Math.cos(a); y += Math.sin(a);
      }
    }
  },
});
