/* 02 — Neon City Rain
   Code-as-image. A field of JetBrains Mono glyphs in syntax colours; glyph size,
   weight and brightness carry a linear 172° base gradient (the light the glyphs are
   lit by). Bloom, glyph light and rain drips smeared down the glass. */
GS.define({
  index: 2,
  slug: 'neon-city-rain',
  name: 'Neon City Rain',
  desc: 'Signage melts down wet glass; the code of the street, still running.',
  family: 'Code-as-image · glyph field',
  moment: '35°41′N · 01:12 · RAIN 9 mm/h',
  theme: { paper: '#08080C', ink: '#ECE9F4' },
  stops: [
    { hex: '#241B4D', pos: 0 },
    { hex: '#6D3BD8', pos: 26 },
    { hex: '#E0409A', pos: 50 },
    { hex: '#FF7A45', pos: 72 },
    { hex: '#FFC46B', pos: 88 },
    { hex: '#FFF0C9', pos: 100 },
  ],
  model: {
    kind: 'linear', angle: 172,
    label: 'LINEAR · 172° · OKLAB · GLYPH-CARRIED',
    geometry: 'glyph size 7→30 px · weight 100→800 · lum 0.42→1.0',
  },
  texture: {
    technique: 'JetBrains Mono token field, syntax-tinted; 2-scale bloom; drips + 900 lens drops',
    scale: 'glyph 7–30 px · bloom σ 5 / 26 px · drops 1.5\u201310 px',
    strength: 'syntax tint 55% · bloom 0.60 / 0.34 · drips 0.50',
    blend: 'additive light over ink #07070B · screen (bloom)',
    seed: 0x2c0de0f1,
  },
  render(F, R, GS) {
    const { w, h, d } = F;
    const rnd = GS.rng(this.texture.seed);
    const N = GS.noise(this.texture.seed);
    const T = GS.models.linear(172, w, h);
    const SYN = {
      kw: GS.hexToLin('#B48CFF'), str: GS.hexToLin('#8EE07A'), num: GS.hexToLin('#FF9E57'),
      com: GS.hexToLin('#6B7894'), id: GS.hexToLin('#D3D8E8'), pun: GS.hexToLin('#9AA3BC'),
    };
    const ids = ['rain', 'neon', 'puddle', 'glow', 'signal', 'umbrella', 'reflect', 'taxi', 'drift', 'hue', 'wet',
      'crossing', 'alley', 'flicker', 'lumen', 'drops', 'mist', 'street', 'sodium', 'vapor', 'wiper', 'gutter', 'sign', 'hum'];
    const strs = ["'wet'", "'#ff2a6d'", "'shinjuku'", "'00:47'", "'drip'", "'open 24h'", "'雨'", "'kanda'", "'last train'"];
    const nums = ['0.82', '255', '1e-3', '96', '4096', '3.14', '0x1F', '12', '0.5', '7', '640', '60'];
    const coms = ['// rain on neon, 01:12', '// puddles mirror the signs', '// wipers at 0.8 Hz', '// humidity 96%',
      '// last train left 00:41', '// steam from the grate', '// TODO: dry off', '// every sign hums in B flat'];
    const I = () => rnd.pick(ids), S = () => rnd.pick(strs), Nn = () => rnd.pick(nums);
    const templates = [
      () => [['kw', 'const '], ['id', I()], ['pun', ' = '], ['num', Nn()], ['pun', ';']],
      () => [['kw', 'let '], ['id', I()], ['pun', ' = '], ['kw', 'await '], ['id', I()], ['pun', '.'], ['id', I()], ['pun', '('], ['str', S()], ['pun', ');']],
      () => [['kw', 'if '], ['pun', '('], ['id', I()], ['pun', ' > '], ['num', Nn()], ['pun', ') { '], ['kw', 'return '], ['id', I()], ['pun', '; }']],
      () => [['com', rnd.pick(coms)]],
      () => [['kw', 'for '], ['pun', '('], ['kw', 'const '], ['id', I()], ['kw', ' of '], ['id', I()], ['pun', ') '], ['id', I()], ['pun', '.'], ['id', I()], ['pun', '('], ['num', Nn()], ['pun', ', '], ['str', S()], ['pun', ');']],
      () => [['kw', 'export function '], ['id', I()], ['pun', '('], ['id', I()], ['pun', ', '], ['id', I()], ['pun', ') {']],
      () => [['kw', 'yield '], ['id', I()], ['pun', '['], ['num', Nn()], ['pun', '] * '], ['num', Nn()], ['pun', ';']],
      () => [['id', I()], ['pun', '.'], ['id', I()], ['pun', ' = '], ['str', S()], ['pun', ' ?? '], ['num', Nn()], ['pun', ';']],
      () => [['pun', '}']],
      () => [['kw', 'while '], ['pun', '('], ['id', I()], ['pun', '--) '], ['id', I()], ['pun', ' += '], ['num', Nn()], ['pun', ';']],
    ];
    const { c, ctx } = GS.canvas(w, h);
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, w, h);
    let y = 4, indent = 0;
    const tint = 0.45;
    while (y < h + 40) {
      const tl = GS.clamp(T(w / 2, y));
      const size = 7 + 23 * Math.pow(tl, 1.35);
      const weight = Math.round((1 + 7 * Math.pow(tl, 1.1)) ) * 100;
      const lum = 0.42 + 0.58 * Math.pow(tl, 0.9);
      const lh = size * 1.42;
      y += lh;
      let toks = rnd.pick(templates)();
      if (toks[0][1] === '}') indent = Math.max(0, indent - 1);
      let x = 6 + indent * size * 0.6 * 2 + (rnd() < 0.1 ? size * 0.6 * 2 : 0);
      ctx.font = `${weight} ${size.toFixed(2)}px "${GS.FONT.mono}"`;
      // a line can run past the edge: we wrap once to keep the field dense
      for (let pass = 0; pass < 2 && x < w; pass++) {
        for (const [cls, s] of toks) {
          const tt = GS.clamp(T(Math.min(w - 1, x), y));
          const base = R.get(tt), sc = SYN[cls];
          const fl = 0.82 + 0.18 * N.n2(x * 0.01, y * 0.01); // flicker
          const L = lum * fl * (cls === 'com' ? 0.75 : 1);
          ctx.fillStyle = GS.linToCss((sc[0] * (1 - tint) + base[0] * tint) * L,
            (sc[1] * (1 - tint) + base[1] * tint) * L, (sc[2] * (1 - tint) + base[2] * tint) * L);
          ctx.fillText(s, x, y);
          x += ctx.measureText(s).width;
        }
        x += size * 1.2;
        toks = rnd.pick(templates)();
      }
      if (toks[toks.length - 1][1].endsWith('{')) indent = Math.min(4, indent + 1);
    }
    const g = GS.readLinear(ctx, w, h).rgb;
    // two-scale bloom
    const b1 = new Float32Array(g), b2 = new Float32Array(g);
    GS.blur(b1, w, h, 3, 5);
    GS.blur(b2, w, h, 3, 26);
    // rain drips: per-column exponential smear downwards with random column gain
    const drip = new Float32Array(w * h * 3);
    const colGain = new Float32Array(w);
    for (let x = 0; x < w; x++) colGain[x] = Math.pow(GS.clamp(0.5 + 0.9 * N.n2(x * 0.21, 7.7)), 3);
    for (let x = 0; x < w; x++) {
      let a0 = 0, a1 = 0, a2 = 0;
      const decay = 0.982 + 0.012 * GS.hash(x, 3, 99);
      for (let yy = 0; yy < h; yy++) {
        const i = (yy * w + x) * 3;
        a0 = a0 * decay + g[i] * 0.06; a1 = a1 * decay + g[i + 1] * 0.06; a2 = a2 * decay + g[i + 2] * 0.06;
        drip[i] = a0 * colGain[x]; drip[i + 1] = a1 * colGain[x]; drip[i + 2] = a2 * colGain[x];
      }
    }
    GS.blur(drip, w, h, 3, 1.2, 1, 0.3);
    // composite the light layers first
    const L = new Float32Array(w * h * 3);
    for (let yy = 0; yy < h; yy++) for (let x = 0; x < w; x++) {
      const i = (yy * w + x) * 3, bg = R.get(T(x, yy));
      for (let k = 0; k < 3; k++) L[i + k] = 0.006 + bg[k] * 0.05 + g[i + k] + 0.6 * b1[i + k] + 0.34 * b2[i + k] + 0.5 * drip[i + k];
    }
    // raindrops on the glass: each drop is a tiny inverted lens of the scene behind it
    const out = new Float32Array(L);
    for (let n = 0; n < 900; n++) {
      const cy = rnd() * h, cx = rnd() * w;
      const r = 1.5 + Math.pow(rnd(), 2.2) * (3 + 7 * (cy / h));
      const ry = r * (1.05 + rnd() * 0.25);
      for (let py = Math.floor(cy - ry - 1); py <= cy + ry + 1; py++) for (let px = Math.floor(cx - r - 1); px <= cx + r + 1; px++) {
        if (px < 0 || py < 0 || px >= w || py >= h) continue;
        const nx = (px + 0.5 - cx) / r, ny = (py + 0.5 - cy) / ry, q = nx * nx + ny * ny;
        if (q > 1) continue;
        const sx = Math.round(cx - nx * r * 2.6), sy = Math.round(cy - ny * ry * 2.6);
        const j = (Math.min(h - 1, Math.max(0, sy)) * w + Math.min(w - 1, Math.max(0, sx))) * 3, i = (py * w + px) * 3;
        const edge = GS.smooth(0.55, 1, q), aa = 1 - GS.smooth(0.82, 1, q);
        const spec = Math.exp(-((nx + 0.35) ** 2 + (ny + 0.45) ** 2) / 0.03) * 0.5;
        for (let k = 0; k < 3; k++) {
          const lens = L[j + k] * 1.25 * (1 - 0.65 * edge) + spec;
          out[i + k] = out[i + k] * (1 - aa) + lens * aa;
        }
      }
    }
    for (let yy = 0; yy < h; yy++) for (let x = 0; x < w; x++) {
      const i = (yy * w + x) * 3;
      for (let k = 0; k < 3; k++) {
        let v = out[i + k];
        v = v < 0.85 ? v : 0.85 + 0.15 * (1 - Math.exp(-(v - 0.85) / 0.15));
        d[i + k] = v;
      }
    }
  },
});
