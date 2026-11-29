// THE STORM: a towering cumulonimbus with a scowling face carved into its billows.
// Cloud lobes follow the style-test cumulus construction (../../src/sky.js), but are
// shaded for night and inked with the dry brush + contour/cross hatching.
'use strict';

const Storm = (() => {
  const { S, rnd, srnd, noise1 } = E;
  const TAU = Math.PI * 2;
  const W = 1080, H = 1920;

  // ---------- colour ----------
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, t) => { const A = hex(a), B = hex(b); return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, '0')).join(''); };
  const INK = '#0b0a12';
  const PAL = {
    litHi: '#a3a0bf', litLo: '#5d5a78',
    shHi: '#3d3a57', shLo: '#1f1d31',
    deep: '#100f1a',
  };

  // ---------- lobe helpers (from sky.js) ----------
  const rAt = (c, a) => c.r * (1 + 0.04 * noise1(a * 2.2 + c.s * 50, 77) + 0.015 * Math.sin(a * 5 + c.s * 20) + 0.06 * Math.cos(2 * a) - 0.03 * Math.max(0, Math.sin(a)));
  function circPoly(c) {
    const n = Math.max(18, Math.round(c.r * TAU / 6)), out = [];
    for (let i = 0; i < n; i++) { const a = i / n * TAU, rr = rAt(c, a); out.push([c.x + Math.cos(a) * rr, c.y + Math.sin(a) * rr]); }
    return out;
  }
  const inside = (c, x, y, eps = 0) => { const dx = x - c.x, dy = y - c.y; return Math.hypot(dx, dy) < rAt(c, Math.atan2(dy, dx)) - eps; };
  function runs(c, pred, o) {
    const n = Math.max(36, Math.round(c.r * TAU / 4));
    const ok = [];
    for (let i = 0; i < n; i++) ok.push(pred(i / n * TAU));
    if (ok.every(Boolean)) { strokeArc(c, 0, TAU + 0.3, o); return; }
    const start = ok.findIndex((v) => !v);
    for (let k = 1; k <= n; k++) {
      const i = (start + k) % n;
      if (ok[i] && !ok[(i - 1 + n) % n]) {
        let j = i, len = 0;
        while (ok[j % n] && len < n) { j++; len++; }
        const a0 = i / n * TAU, a1 = j / n * TAU;
        if ((a1 - a0) * c.r >= (o.minLen ?? 0)) strokeArc(c, a0 - (o.hook ?? 0), a1 + (o.hook ?? 0), o);
      }
    }
  }
  function strokeArc(c, a0, a1, o, rk = 1) {
    const pts = [], n = Math.max(3, Math.ceil((a1 - a0) * c.r / 4));
    for (let i = 0; i <= n; i++) { const a = a0 + (a1 - a0) * i / n, rr = rAt(c, a) * rk; pts.push([c.x + Math.cos(a) * rr, c.y + Math.sin(a) * rr]); }
    E.brushPoly(pts, Object.assign({ press: 0.35 }, o, { side: o.side ? -1 : 0 }));
  }
  function pathPoly(ctx, p) { ctx.moveTo(p[0][0], p[0][1]); for (let i = 1; i < p.length; i++) ctx.lineTo(p[i][0], p[i][1]); ctx.closePath(); }

  // straight scratchy hatch over a box (caller clips)
  function hatchBox(x0, y0, x1, y1, ang, gap, o = {}) {
    const ca = Math.cos(ang), sa = Math.sin(ang);
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, R = Math.hypot(x1 - x0, y1 - y0) / 2 + 10;
    const id = S.sid++;
    for (let k = -R, i = 0; k <= R; k += gap, i++) {
      const j = srnd(S.draw, id, i, 1) * gap * 0.3;
      const a0 = -R * (0.6 + 0.4 * rnd(id, i, 2)), a1 = R * (0.6 + 0.4 * rnd(id, i, 3));
      const px = cx - sa * (k + j), py = cy + ca * (k + j);
      const da = srnd(S.draw, id, i, 4) * 0.03;
      const c2 = Math.cos(ang + da), s2 = Math.sin(ang + da);
      E.brushPoly([[px + c2 * a0, py + s2 * a0], [px + c2 * (a0 + a1) / 2 * 0, py + s2 * 0], [px + c2 * a1, py + s2 * a1]],
        Object.assign({ w: 3, t0: 30, t1: 60, min: 0.1, press: 0.4, color: INK }, o));
    }
  }

  // ---------- layer renderer ----------
  // lobes: {x,y,r,d,s,v, ink, deep}
  function layer(cs0, o) {
    const ctx = S.ctx;
    const id0 = S.sid;
    const lw = o.lw ?? 7;
    const L = S.light;
    const cs = cs0.map((c, i) => ({
      ...c,
      x: c.x + srnd(S.draw, id0, i, 1) * 1.5,
      y: c.y + (o.dy || 0) + srnd(S.draw, id0, i, 2) * 1.5,
      r: c.r * (1 + 0.012 * Math.sin(TAU * (o.t || 0) + c.s * 9)) + srnd(S.draw, id0, i, 3) * 1.1,
    }));
    S.sid += cs.length + 1;
    const order = cs.map((c, i) => i).sort((a, b) => cs[a].d - cs[b].d);
    const polys = cs.map(circPoly);
    const flash = o.flash || 0;
    for (const i of order) {
      const c = cs[i];
      const v = Math.max(0, Math.min(1, c.v));
      let lit = mix(mix(PAL.litHi, PAL.litLo, v), '#e6e4f2', flash);
      let sh = mix(c.deep ? PAL.deep : mix(PAL.shHi, PAL.shLo, v), '#8f8cab', flash * 0.6);
      if (o.dim) { lit = mix(lit, o.dimTo, o.dim); sh = mix(sh, o.dimTo, o.dim * 0.6); }
      const k = 0.42 + 0.38 * v + 0.12 * c.s + (c.deep ? 0.25 : 0);
      const litC = { x: c.x + L[0] * c.r * k * 0.7, y: c.y + L[1] * c.r * k, r: c.r * (1 - 0.12 * v), s: c.s + 0.3 };
      const lp = circPoly(litC);
      ctx.save();
      ctx.beginPath(); pathPoly(ctx, polys[i]); ctx.fillStyle = sh; ctx.fill();
      ctx.clip();
      ctx.beginPath(); pathPoly(ctx, lp); ctx.fillStyle = lit; ctx.fill();
      // shadow crescent only
      ctx.beginPath(); ctx.rect(c.x - c.r * 2, c.y - c.r * 2, c.r * 4, c.r * 4); pathPoly(ctx, lp); ctx.clip('evenodd');
      // contour hatching following the lobe's lower rim
      const sa = Math.atan2(-L[1], -L[0]);           // shadow direction
      const nA = Math.max(2, Math.round(c.r / 22));
      for (let a = 1; a <= (c.ink === false ? 0 : nA); a++) {
        const rk = 1 - a * (15 + 4 * c.s) / c.r;
        if (rk < 0.35) break;
        const span = 1.35 - 0.16 * a + 0.25 * srnd(id0, i, a, 5);
        const off = srnd(S.draw, id0, i, a, 6) * 0.08;
        strokeArc(c, sa - span + off, sa + span + off, { w: 5 - a * 0.5, color: INK, t0: 50, t1: 50, min: 0.05, press: 0.5 }, rk);
      }
      if (c.deep || v > 0.6 || o.cross || c.ink === false) hatchBox(c.x - c.r, c.y - c.r, c.x + c.r, c.y + c.r, -0.75 + 0.1 * c.s, 14 + 4 * c.s, { w: 3.4 });
      if (c.deep || v > 0.85) hatchBox(c.x - c.r, c.y - c.r, c.x + c.r, c.y + c.r, 0.6, 15, { w: 3 });
      ctx.restore();
    }
    // internal edges
    for (let oi = 0; oi < order.length; oi++) {
      const i = order[oi], c = cs[i];
      if (c.ink === false) continue;
      const fronts = order.slice(oi + 1).map((j) => cs[j]);
      const backs = order.slice(0, oi).map((j) => cs[j]);
      runs(c, (a) => {
        const x = c.x + Math.cos(a) * rAt(c, a), y = c.y + Math.sin(a) * rAt(c, a);
        if (Math.sin(a) > 0.25) return false;
        if (fronts.some((f) => inside(f, x, y, -1))) return false;
        return backs.some((b) => inside(b, x, y, 3));
      }, { w: lw * 0.75, color: INK, t0: 26, t1: 26, min: 0.05, minLen: 26 });
    }
    // silhouette
    if (o.sil !== false) for (let i = 0; i < cs.length; i++) {
      const c = cs[i], others = cs.filter((_, j) => j !== i);
      runs(c, (a) => {
        const x = c.x + Math.cos(a) * rAt(c, a), y = c.y + Math.sin(a) * rAt(c, a);
        return !others.some((f) => inside(f, x, y, -0.5));
      }, { w: lw, color: INK, t0: 12, t1: 12, min: 0.2, hook: 0.08, side: 1, shade: 1.1, minLen: 6 });
    }
    return cs;
  }

  // ---------- layout ----------
  const L = {};
  let lid = 0;
  const lobe = (x, y, r, extra = {}) => ({ x, y, r, s: rnd(500, lid++), d: y + r * 0.6, v: 0.5, ...extra });
  const chain = (pts, rs, extra = {}, jit = 0) => {
    // lobes along a polyline, radii interpolated
    const out = [];
    for (let i = 0; i < pts.length; i++) out.push(lobe(pts[i][0] + srnd(600, lid) * jit, pts[i][1] + srnd(601, lid) * jit, rs[i], extra));
    return out;
  };
  // a continuous billow ridge: heavily overlapping lobes (no inner ink) + a few top bumps
  function ridge(pts, rs, extra = {}, bump = 0.5) {
    const out = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, y0] = pts[i], [x1, y1] = pts[i + 1];
      const segL = Math.hypot(x1 - x0, y1 - y0);
      let u = 0;
      while (u < 1) {
        const r = rs[i] + (rs[i + 1] - rs[i]) * u;
        out.push(lobe(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, r, Object.assign({ ink: false }, extra)));
        u += (r * 0.45) / segL;
      }
    }
    const last = pts[pts.length - 1];
    out.push(lobe(last[0], last[1], rs[rs.length - 1], Object.assign({ ink: false }, extra)));
    // bumps riding on the upper edge
    const nb = Math.round(out.length * bump * 0.5);
    for (let k = 0; k < nb; k++) {
      const c = out[Math.floor((k + 0.5) / nb * out.length)];
      const rr = c.r * (0.5 + 0.25 * rnd(800, lid, k));
      out.push(lobe(c.x + srnd(801, lid, k) * c.r * 0.4, c.y - c.r * 0.62, rr, Object.assign({}, extra, { ink: true, v: (extra.v || 0.5) - 0.1 })));
    }
    out.forEach((c, i) => { c.d = (c.ink ? 1000 : 0) + c.y; });
    return out;
  }
  const jawY = (x) => 985 + 70 * Math.cos(((x - 540) / 620) * Math.PI / 2) + 25 * Math.sin(x / 70);

  function build() {
    lid = 0;
    // towering back mass, rising out of frame
    const back = [];
    const rows = [-220, 20, 250, 470, 640];
    rows.forEach((y, ri) => {
      for (let x = -120 - 80 * (ri % 2), k = 0; x < 1220; k++) {
        const r = (ri < 2 ? 230 : 170) + 110 * rnd(700, ri, k);
        back.push(lobe(x, y + srnd(701, ri, k) * 50, r, { v: 0.1 + ri * 0.14 }));
        x += r * (1.05 + 0.3 * rnd(702, ri, k));
      }
    });
    // lumpy jaw line
    for (let x = -60, k = 0; x < 1160; k++) {
      const r = 90 + 60 * rnd(710, k);
      back.push(lobe(x, jawY(x) - r * 0.8, r, { v: 0.85 }));
      x += r * (1.0 + 0.3 * rnd(711, k));
    }
    // fill under the jaw/cheek zone
    for (let x = 0, k = 0; x < 1100; k++) { const r = 170; back.push(lobe(x, 800, r, { v: 0.7, ink: false })); x += 230; }
    back.forEach((c) => { c.d = c.y + c.r * 0.6 + rnd(720, c.x) * 40; });
    L.back = back;

    // forehead billows, with furrows
    L.fore = [
      ...chain([[160, 170], [300, 120], [440, 150], [560, 120], [690, 150], [830, 115], [960, 170]], [110, 120, 100, 115, 105, 120, 110], { v: 0.15 }, 15),
    ];
    // cheeks
    L.cheekL = [lobe(170, 690, 150, { v: 0.55 }), lobe(70, 610, 120, { v: 0.4 }), lobe(260, 760, 95, { v: 0.7 })];
    L.cheekR = [lobe(910, 690, 150, { v: 0.55 }), lobe(1010, 610, 120, { v: 0.4 }), lobe(820, 760, 95, { v: 0.7 })];
    // chin billows under the lower lip
    L.chin = chain([[330, 950], [450, 985], [560, 1000], [680, 980], [790, 945]], [85, 95, 105, 95, 85], { v: 0.9 }, 8);
    // lower lip: one heavy pouting roll
    L.lipLo = ridge([[290, 868], [420, 900], [540, 908], [660, 900], [790, 868]], [44, 66, 74, 66, 44], { v: 0.75 }, 0.3);
    // upper lip (sneer): thinner, frowning arch
    L.lipUp = ridge([[270, 800], [400, 742], [540, 724], [680, 742], [810, 800]], [34, 46, 52, 46, 34], { v: 0.55 }, 0.4);
    // nose: bridge + bulb + flanks
    L.nose = [lobe(540, 450, 66, { v: 0.25 }), lobe(540, 530, 76, { v: 0.4 }), lobe(445, 640, 66, { v: 0.6 }), lobe(635, 640, 66, { v: 0.6 }), lobe(540, 620, 100, { v: 0.5 })];
    L.nose.forEach((c, i) => { c.d = i; });
    L.nose[4].d = 10;
    // brows: heavy ridges slanting down to the nose (angry V)
    const brow = (sx) => ridge(
      [[540 + sx * 470, 290], [540 + sx * 330, 288], [540 + sx * 200, 336], [540 + sx * 70, 420]],
      [70, 98, 100, 74], { v: 0.3 }, 0.25);
    L.browL = brow(-1); L.browR = brow(1);
  }

  // eye sockets: carved hollows under the brows
  const SOCK = [{ x: 330, y: 470, rx: 160, ry: 92, a: 0.2 }, { x: 750, y: 470, rx: 160, ry: 92, a: -0.2 }];
  function sockets(dy, glow, flash) {
    const ctx = S.ctx;
    SOCK.forEach((k, j) => {
      const pts = E.ell(k.x, k.y + dy, k.rx, k.ry, 12, k.a, 0.06, 900 + j);
      const poly = E.shape(pts, 2);
      E.fill(poly, mix(PAL.deep, '#55526e', flash), false);
      E.clipTo(poly, () => {
        hatchBox(k.x - k.rx, k.y + dy - k.ry, k.x + k.rx, k.y + dy + k.ry, 0.75, 12, { w: 4 });
        hatchBox(k.x - k.rx, k.y + dy - k.ry, k.x + k.rx, k.y + dy + k.ry, -0.7, 13, { w: 3.5 });
      }, false);
    });
  }
  // glowing slit eyes (drawn after brows so they peek out from under the ridge)
  function eyes(dy, glow) {
    const ctx = S.ctx;
    SOCK.forEach((k, j) => {
      const sx = j ? 1 : -1;
      const cx = k.x + sx * 10, cy = k.y + dy + 30;
      // halo
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      const g = ctx.createRadialGradient(cx, cy, 5, cx, cy, 190);
      g.addColorStop(0, `rgba(200,198,255,${0.55 * glow})`);
      g.addColorStop(0.35, `rgba(120,116,190,${0.25 * glow})`);
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g; ctx.fillRect(cx - 200, cy - 200, 400, 400);
      ctx.restore();
      // almond slit, inner corner lower (scowl)
      const a = -sx * 0.32;
      const ca = Math.cos(a), sa = Math.sin(a);
      const P = (u, v) => [cx + u * ca - v * sa, cy + u * sa + v * ca];
      const hw = 100, top = 16, bot = 26 * (0.7 + 0.3 * glow);
      const pts = [[...P(-hw, 0), 1], P(-hw * 0.5, -top), P(0, -top * 1.1), P(hw * 0.5, -top * 0.6), [...P(hw, 0), 1], P(hw * 0.45, bot), P(0, bot * 1.1), P(-hw * 0.5, bot * 0.8)];
      const poly = E.shape(pts, 1.5);
      E.fill(poly, '#b9b5e6', false);
      E.clipTo(poly, () => {
        // white-hot core, hard-edged like a cel highlight
        E.fill(E.shape([[...P(-hw * 0.8, 2), 1], P(-hw * 0.3, -top * 0.6), P(hw * 0.4, -top * 0.4), [...P(hw * 0.85, 2), 1], P(hw * 0.3, bot * 0.5), P(-hw * 0.3, bot * 0.55)], 1), '#ffffff', false);
        // upper lid shadow band (the brow presses down on it)
        E.fill(E.shape([P(-hw, -40), P(hw, -40), P(hw, -top * 0.2), P(0, -top * 0.5), P(-hw, -top * 0.1)], 1), '#6d69a0', false);
      }, false);
      E.outline(poly, { w: 7, color: INK, pieces: 2, t0: 20, t1: 20 });
    });
  }
  // scowl furrows and sneer creases (thick dry ink)
  function creases(dy) {
    const ln = (pts, w, o = {}) => E.line(pts.map((p) => [p[0], p[1] + dy]), Object.assign({ w, t0: 30, t1: 40, min: 0.05, color: INK, press: 0.5 }, o));
    // furrows between the brows
    ln([[505, 300], [520, 360], [512, 400]], 9);
    ln([[575, 300], [560, 360], [568, 400]], 9);
    ln([[470, 245], [540, 262], [610, 245]], 7);
    ln([[430, 205], [540, 222], [650, 205]], 6);
    // nasolabial sneer folds down to the frowning corners
    ln([[405, 600], [360, 690], [300, 770], [272, 830]], 10);
    ln([[675, 600], [720, 690], [780, 770], [808, 830]], 10);
    // under-eye bags
    ln([[230, 560], [330, 590], [420, 570]], 6);
    ln([[660, 570], [750, 590], [850, 560]], 6);
  }
  // the grimace: a dark gash with clenched billow-teeth
  function mouth(dy) {
    const up = [[262, 830], [360, 786], [450, 768], [540, 762], [630, 768], [720, 786], [818, 830]];
    const lo = [[818, 830], [720, 862], [630, 874], [540, 878], [450, 874], [360, 862], [262, 830]];
    const poly = E.shape([[...up[0], 1], ...up.slice(1, -1), [...up[6], 1], ...lo.slice(1, -1)].map((p) => [p[0], p[1] + dy, p[2]]), 1.5);
    E.fill(poly, PAL.deep, false);
    E.clipTo(poly, () => {
      // clenched teeth: rounded slabs
      for (let i = 0; i < 9; i++) {
        const x = 300 + i * 60 + srnd(950, i) * 5;
        const yc = 830 + dy - 34 * Math.cos(((x - 540) / 280) * 1.2);
        const tp = E.shape([[x - 25, yc - 50], [x + 25, yc - 50], [x + 27, yc + 8], [x + 10, yc + 22], [x - 12, yc + 22], [x - 27, yc + 8]], 1.2);
        E.fill(tp, '#8e8bab', false);
        E.clipTo(tp, () => E.fill(tp.map((p) => [p[0] + 9, p[1] + 12]), '#4a4764', false), false);
        E.outline(tp, { w: 4, color: INK, pieces: 1, t0: 10, t1: 10 });
      }
      hatchBox(260, 760 + dy, 820, 870 + dy, 0.9, 9, { w: 2.2 });
    }, false);
    E.outline(poly, { w: 9, color: INK, pieces: 3 });
  }

  // rain curtains hanging off the cloud base (dry vertical streaks)
  function curtains(dy, t) {
    const id = 9900;
    for (let i = 0; i < 46; i++) {
      const x = -40 + i * 26 + srnd(id, i) * 10;
      const y0 = jawY(x) - 40 + dy;
      const len = 160 + 260 * rnd(id, i, 2);
      const sl = -0.22;
      E.brushPoly([[x, y0], [x + sl * len * 0.5, y0 + len * 0.5], [x + sl * len, y0 + len]],
        { w: 5 + 6 * rnd(id, i, 3), t0: 10, t1: len * 0.8, min: 0.02, color: 'rgba(11,10,18,0.55)', dry: 1.4, press: 0.5 });
    }
  }

  // a far-below sea of cloud tops: the drop is enormous
  const SEA = [];
  for (let x = -60, k = 0; x < 1160; k++) {
    const r = 30 + 90 * rnd(1200, k) ** 2;
    SEA.push({ x, y: 1850 + 30 * rnd(1201, k) - r * 0.5, r, s: rnd(1202, k), d: 0, v: 0.35 });
    x += r * (0.8 + 0.5 * rnd(1203, k));
  }
  for (let x = -20, k = 0; x < 1160; k++) {
    const r = 70 + 50 * rnd(1210, k);
    SEA.push({ x, y: 1930 + 30 * rnd(1211, k), r, s: rnd(1212, k), d: 10, v: 0.6 });
    x += r * 1.3;
  }
  SEA.forEach((c) => { c.d += c.y; });
  function sea(flash) {
    S.sid = 290000;
    layer(SEA, { lw: 3.5, dim: 0.62, dimTo: '#23213a', flash, t: 0 });
    // haze: the sea is far below
    const ctx = S.ctx;
    const g = ctx.createLinearGradient(0, 1700, 0, 1920);
    g.addColorStop(0, 'rgba(40,38,62,0.75)'); g.addColorStop(1, 'rgba(40,38,62,0.15)');
    ctx.fillStyle = g; ctx.fillRect(-100, 1690, W + 200, 400);
  }

  function draw(o) {
    const dy = o.dy || 0, flash = o.flash || 0, t = o.t || 0;
    const lo = { dy, t, flash, lw: 8 };
    S.sid = 300000; curtains(dy, t);
    S.sid = 310000; layer(L.back, lo);
    S.sid = 320000; layer(L.fore, lo);
    S.sid = 330000; sockets(dy, o.glow, flash);
    S.sid = 335000; mouth(dy);
    S.sid = 340000; layer(L.chin, lo);
    S.sid = 345000; layer(L.cheekL, lo); layer(L.cheekR, lo);
    S.sid = 350000; layer(L.lipLo, Object.assign({}, lo, { lw: 9 }));
    S.sid = 355000; layer(L.lipUp, lo);
    S.sid = 360000; layer(L.nose, Object.assign({}, lo, { lw: 9 }));
    S.sid = 370000; layer(L.browL, Object.assign({}, lo, { lw: 10 })); layer(L.browR, Object.assign({}, lo, { lw: 10 }));
    S.sid = 380000; eyes(dy, o.glow ?? 1);
    S.sid = 390000; creases(dy);
    // the tower climbs out of frame into darkness
    const ctx = S.ctx;
    const g = ctx.createLinearGradient(0, -40, 0, 420);
    g.addColorStop(0, `rgba(10,9,20,${0.7 * (1 - flash)})`);
    g.addColorStop(1, 'rgba(10,9,20,0)');
    ctx.fillStyle = g; ctx.fillRect(-100, -100, W + 200, 520);
  }

  build();
  return { draw, sea, jawY, mix, INK, hatchBox };
})();
