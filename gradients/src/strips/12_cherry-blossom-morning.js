/* 12 — Cherry-Blossom Morning
   Cross-stitch. Base: linear 135° ramp, palette-quantised to 12 floss colours sampled
   from it (intentional bands). Texture: 10 px aida cells, each an X of two twisted
   floss strands (top leg over bottom leg, cylindrical shading, ply twist alternating
   in a checker), weave lines and corner holes in the cloth, blossom sprigs, per-pixel
   grain and a 0.45 px gaussian soften. */
GS.define({
  index: 12,
  slug: 'cherry-blossom-morning',
  crisp: true, // hard pixel grid: enlarge nearest-neighbour at 2x
  name: 'Cherry-Blossom Morning',
  desc: 'Sakura against a rinsed blue sky, counted out stitch by stitch.',
  family: 'Cross-stitch · aida',
  moment: '35°01′N · 06:40 · HANAMI',
  theme: { paper: '#F7F1EA', ink: '#3A2230' },
  stops: [
    { hex: '#FFF7EC', pos: 0 },
    { hex: '#FFE0E6', pos: 22 },
    { hex: '#F8B8CB', pos: 44 },
    { hex: '#EE8FB0', pos: 64 },
    { hex: '#C9B6E4', pos: 82 },
    { hex: '#9FC3EA', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 135,
    label: 'LINEAR · 135° · OKLAB · 12-FLOSS QUANTISE',
    geometry: 'axis through centre · t per 10 px cell · bands = floss',
  },
  texture: {
    technique: 'Cross-stitch on aida: two-ply twisted X per cell, weave lines, stitched sprigs',
    scale: 'cell 10 px · strand 3.4 px · twist 1.7 px · blur σ 0.45 px',
    strength: 'twist ±0.12 · grain ±0.04 · shadow 0.25',
    blend: 'normal (floss on cloth) · multiply (grain)',
    seed: 0x5a6a2a12,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const C = 10, CW = w / C, CH = h / C;
    const T = GS.models.linear(135, w, h);
    const rnd = GS.rng(this.texture.seed);
    const LEV = 12;
    const floss = [];
    for (let q = 0; q < LEV; q++) floss.push(Array.from(R.get(q / (LEV - 1))));
    // cell colours: quantised base, slightly hand-dithered at band edges
    const cell = new Array(CW * CH);
    for (let cy = 0; cy < CH; cy++) for (let cx = 0; cx < CW; cx++) {
      const t = T(cx * C + C / 2, cy * C + C / 2);
      const q = Math.round(GS.clamp(t) * (LEV - 1) + (GS.hash(cx, cy, 3) - 0.5) * 0.7);
      cell[cy * CW + cx] = floss[Math.max(0, Math.min(LEV - 1, q))];
    }
    // blossom sprigs: branch in dark floss, five-petal flowers in the palest floss
    const branchCol = Array.from(R.get(0.64)).map((v) => v * 0.26);
    const petal = floss[0], petal2 = floss[1], heart = floss[6];
    const setCell = (cx, cy, col) => { if (cx >= 0 && cy >= 0 && cx < CW && cy < CH) cell[cy * CW + cx] = col; };
    const flower = (fx, fy) => {
      for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
        const dx = x - 3.5, dy = y - 3.5, r = Math.hypot(dx, dy), a = Math.atan2(dy, dx);
        const pr = 3.2 + 0.9 * Math.cos(5 * a);
        if (r < pr) setCell(fx + x, fy + y, r < 1.2 ? heart : (r > pr - 1 ? petal2 : petal));
      }
    };
    const branch = (x0, y0, ang, len, depth) => {
      let x = x0, y = y0;
      for (let s = 0; s < len; s++) {
        x += Math.cos(ang); y += Math.sin(ang);
        ang += (rnd() - 0.5) * 0.25;
        setCell(Math.round(x), Math.round(y), branchCol); setCell(Math.round(x), Math.round(y) + 1, branchCol);
        if (depth === 0) setCell(Math.round(x) + 1, Math.round(y), branchCol);
        if (depth < 2 && rnd() < 0.06) branch(x, y, ang + (rnd() < 0.5 ? -0.7 : 0.7), len * 0.45, depth + 1);
        if (rnd() < 0.07 + depth * 0.05) flower(Math.round(x + (rnd() - 0.5) * 6) - 4, Math.round(y + (rnd() - 0.5) * 6) - 4);
      }
      flower(Math.round(x) - 4, Math.round(y) - 4);
    };
    branch(-2, 18, 0.35, 70, 0);
    branch(CW + 2, 96, Math.PI - 0.4, 64, 0);
    branch(-2, 170, -0.25, 58, 0);
    // cloth
    const cloth = GS.hexToLin('#F1ECE2');
    const strandW = 1.7; // half width
    const seg = (px, py, ax, ay, bx, by) => {
      const vx = bx - ax, vy = by - ay, L2 = vx * vx + vy * vy;
      const t = GS.clamp(((px - ax) * vx + (py - ay) * vy) / L2);
      const qx = ax + vx * t - px, qy = ay + vy * t - py;
      return [Math.hypot(qx, qy), t * Math.sqrt(L2), (qx * vy - qy * vx) / Math.sqrt(L2)];
    };
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const cx = (x / C) | 0, cy = (y / C) | 0;
      const u = x - cx * C + 0.5, v = y - cy * C + 0.5;
      const i = (y * w + x) * 3;
      // cloth: weave threads + corner holes
      const wx = 0.5 + 0.5 * Math.cos((u / C) * Math.PI * 2 * 2), wy = 0.5 + 0.5 * Math.cos((v / C) * Math.PI * 2 * 2);
      const hole = Math.min(Math.hypot(u, v), Math.hypot(C - u, v), Math.hypot(u, C - v), Math.hypot(C - u, C - v));
      let cl = 0.86 + 0.06 * wx + 0.06 * wy;
      cl *= GS.smooth(0.6, 1.8, hole) * 0.75 + 0.25;
      let col = [cloth[0] * cl, cloth[1] * cl, cloth[2] * cl];
      const fc = cell[cy * CW + cx];
      const chk = ((cx + cy) & 1) ? 1 : -1;
      // bottom leg "\" then top leg "/"
      const A = seg(u, v, 1.2, 1.2, 8.8, 8.8), B = seg(u, v, 8.8, 1.2, 1.2, 8.8);
      const strand = (S, dir) => {
        const [dist, along, across] = S;
        if (dist > strandW + 0.6) return null;
        const cov = GS.clamp(strandW + 0.5 - dist);
        const cyl = Math.sqrt(Math.max(0, 1 - (dist / (strandW + 0.3)) ** 2));
        const twist = Math.sin(along * 3.7 + across * 2.6 * dir) * 0.12;
        const lum = (0.6 + 0.5 * cyl) * (1 + twist);
        return [cov, lum];
      };
      const a = strand(A, chk), b = strand(B, -chk);
      if (a) {
        let lum = a[1];
        if (B[0] < strandW + 1.4) lum *= 1 - 0.25 * GS.smooth(strandW + 1.4, strandW, B[0]); // shadow of the top leg
        for (let k = 0; k < 3; k++) col[k] = col[k] * (1 - a[0]) + fc[k] * lum * a[0];
      }
      if (b) for (let k = 0; k < 3; k++) col[k] = col[k] * (1 - b[0]) + fc[k] * b[1] * 1.04 * b[0];
      const g = 1 + (GS.hash(x, y, 12) - 0.5) * 0.08;
      d[i] = col[0] * g; d[i + 1] = col[1] * g; d[i + 2] = col[2] * g;
    }
    GS.blurSmall(d, w, h, 3, 0.45);
  },
});
