/* 10 — Rainforest Canopy
   Paper and craft. Base: a banded ramp — eight depth planes, plane k filled with
   ramp(k/7). Texture: cut-cardstock pop-up layers (fronds, monstera with cut holes,
   palm leaves), each casting a soft drop shadow on the plane behind, with a cut-edge
   highlight and paper fibre. */
GS.define({
  index: 10,
  slug: 'rainforest-canopy',
  name: 'Rainforest Canopy',
  desc: 'Looking up through eight layers of leaf to a coin of noon light.',
  family: 'Paper and craft · pop-up cardstock',
  moment: '3°08′S · 12:20 · RH 98%',
  theme: { paper: '#EEF1E2', ink: '#10261C' },
  stops: [
    { hex: '#F4F7CC', pos: 0 },
    { hex: '#D7E98F', pos: 14 },
    { hex: '#9BC86A', pos: 30 },
    { hex: '#5A9E4E', pos: 48 },
    { hex: '#2F7445', pos: 66 },
    { hex: '#18503A', pos: 84 },
    { hex: '#0B2C26', pos: 100 },
  ],
  model: {
    kind: 'banded', angle: null,
    label: 'BANDED · 8 DEPTH PLANES · OKLAB',
    geometry: 'plane k ∈ 0…7 filled with ramp(k/7) · back → front',
    css: (st) => `radial-gradient(in oklab ellipse 70% 45% at 50% 42%, ${st})`,
  },
  texture: {
    technique: 'Cut cardstock: fronds, monstera, palm; soft drop shadows; cut-edge light',
    scale: 'leaf 40–360 px · shadow offset (5, 9) px, σ 4→14 px · fibre 2 px',
    strength: 'shadow 0.46 · edge light 0.35 · fibre 0.04',
    blend: 'normal (planes) · multiply (shadow, fibre) · screen (edge)',
    seed: 0x0ca9097a,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const rnd = GS.rng(this.texture.seed);
    const N = GS.noise(this.texture.seed);
    const PL = 8;
    // plane 0 = light: base + a soft sun coin, then papered
    const sun = { x: 300, y: 1010 };
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const c = R.get(0), i = (y * w + x) * 3;
      const r = Math.hypot(x - sun.x, (y - sun.y) * 0.8);
      const m = 1.0 + 0.12 * Math.exp(-r / 120);
      d[i] = c[0] * m; d[i + 1] = c[1] * m; d[i + 2] = c[2] * m;
    }
    const leaf = (ctx, x, y, ang, L, W) => {
      ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
      ctx.beginPath(); ctx.moveTo(0, 0);
      ctx.bezierCurveTo(L * 0.25, -W, L * 0.7, -W * 0.8, L, 0);
      ctx.bezierCurveTo(L * 0.7, W * 0.8, L * 0.25, W, 0, 0);
      ctx.fill();
      // midrib cut
      ctx.globalCompositeOperation = 'destination-out';
      ctx.lineWidth = Math.max(1, W * 0.07); ctx.beginPath(); ctx.moveTo(L * 0.08, 0); ctx.quadraticCurveTo(L * 0.5, -W * 0.06, L * 0.86, 0); ctx.stroke();
      ctx.globalCompositeOperation = 'source-over';
      ctx.restore();
    };
    const frond = (ctx, x, y, ang, L, W, bend) => {
      let px = x, py = y, a = ang;
      const segs = 22;
      ctx.lineWidth = Math.max(2, W * 0.09);
      for (let s = 0; s < segs; s++) {
        const nx = px + Math.cos(a) * L / segs, ny = py + Math.sin(a) * L / segs;
        ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(nx, ny); ctx.stroke();
        const f = s / segs, lw = W * Math.sin(Math.PI * (0.15 + 0.85 * f)) * (1 - f * 0.5);
        if (s > 1) for (const side of [-1, 1]) leaf(ctx, nx, ny, a + side * (0.95 - f * 0.3), lw * 1.5, lw * 0.28);
        px = nx; py = ny; a += bend / segs;
      }
    };
    const monstera = (ctx, x, y, ang, Rr) => {
      ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(0, Rr * 0.1);
      ctx.bezierCurveTo(-Rr * 1.1, Rr * 0.2, -Rr * 1.0, -Rr * 1.1, 0, -Rr * 0.85);
      ctx.bezierCurveTo(Rr * 1.0, -Rr * 1.1, Rr * 1.1, Rr * 0.2, 0, Rr * 0.1);
      ctx.fill();
      ctx.globalCompositeOperation = 'destination-out';
      for (let k = 0; k < 9; k++) { // fenestration slits from the edge inward
        const a = -Math.PI * 0.95 + (k / 8) * Math.PI * 0.9 + Math.PI * 0.02;
        const ca = Math.cos(a), sa = Math.sin(a);
        ctx.beginPath();
        const wd = Rr * 0.09;
        ctx.moveTo(ca * Rr * 1.3 - sa * wd, -Rr * 0.4 + sa * Rr * 1.3 * 0.75 + ca * wd);
        ctx.lineTo(ca * Rr * 1.3 + sa * wd, -Rr * 0.4 + sa * Rr * 1.3 * 0.75 - ca * wd);
        ctx.lineTo(ca * Rr * 0.42, -Rr * 0.4 + sa * Rr * 0.42 * 0.75);
        ctx.closePath(); ctx.fill();
        if (k % 2 === 0) { ctx.beginPath(); ctx.ellipse(ca * Rr * 0.3, -Rr * 0.4 + sa * Rr * 0.3 * 0.75, Rr * 0.05, Rr * 0.09, a, 0, Math.PI * 2); ctx.fill(); }
      }
      ctx.globalCompositeOperation = 'source-over';
      ctx.restore();
    };
    for (let k = 1; k < PL; k++) {
      const { ctx } = GS.canvas(w, h);
      ctx.fillStyle = '#fff'; ctx.strokeStyle = '#fff'; ctx.lineCap = 'round';
      const depth = k / (PL - 1);
      const size = 0.45 + depth * 1.1;
      const gapR = 190 - depth * 110; // opening around the sun shrinks toward the viewer
      const count = 12 + Math.round(depth * 6);
      for (let n = 0; n < count; n++) {
        // anchor on the edges / ends, pointing towards the light gap
        const side = n % 4;
        let ax, ay;
        if (side === 0 || side === 2 && rnd() < 0.5) { ax = -30; ay = rnd() * h; } else if (side === 1 || side === 3 && rnd() < 0.5) { ax = w + 30; ay = rnd() * h; }
        else if (side === 2) { ax = rnd() * w; ay = -40; } else { ax = rnd() * w; ay = h + 40; }
        let ang = Math.atan2(sun.y - ay + (rnd() - 0.5) * 900, sun.x - ax);
        const distToSun = Math.hypot(sun.x - ax, sun.y - ay);
        const reach = Math.max(80, distToSun - gapR - rnd() * 120) * (0.55 + 0.5 * rnd());
        const kind = rnd();
        if (kind < 0.5) frond(ctx, ax, ay, ang, Math.min(reach, 520 * size), 60 * size, (rnd() - 0.5) * 1.4);
        else if (kind < 0.8) monstera(ctx, ax + Math.cos(ang) * reach * 0.6, ay + Math.sin(ang) * reach * 0.6, ang + Math.PI / 2 + (rnd() - 0.5), (60 + rnd() * 50) * size);
        else for (let j = 0; j < 7; j++) leaf(ctx, ax, ay, ang + (j - 3) * 0.16, Math.min(reach, 420 * size) * (0.8 + 0.2 * rnd()), 22 * size);
      }
      const A = GS.readLinear(ctx, w, h).a;
      // drop shadow onto everything behind
      const sh = new Float32Array(w * h), ox = 5, oy = 9;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const sx = x - ox, sy = y - oy;
        sh[y * w + x] = sx >= 0 && sy >= 0 ? A[sy * w + sx] : 0;
      }
      GS.blur(sh, w, h, 1, 4 + depth * 10);
      const col = R.get(k / (PL - 1));
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const p = y * w + x, i = p * 3;
        const s = 1 - 0.46 * sh[p];
        const a = A[p];
        const edge = a > 0 ? Math.max(0, a - (x > 0 && y > 0 ? A[p - w - 1] : 0)) : 0; // lit cut edge (top-left)
        const fib = 1 + 0.04 * N.n2(x * 0.5 + k * 13, y * 0.5);
        for (let ch = 0; ch < 3; ch++) {
          const under = d[i + ch] * s;
          const top = col[ch] * fib + edge * 0.35 * (1 - col[ch]);
          d[i + ch] = under * (1 - a) + top * a;
        }
      }
    }
  },
});
