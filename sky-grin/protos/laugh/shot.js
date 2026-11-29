// GUST · Act 4 · THE BIGGEST LAUGH (3 s, 1080x1920, 24 fps on twos)
'use strict';
(() => {
  const cv = document.getElementById('c');
  const ctx = cv.getContext('2d');
  E.S.ctx = ctx;
  const { S, rnd, srnd, noise1 } = E;
  const W = 1080, H = 1920, TAU = Math.PI * 2;
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lerp = (a, b, t) => a + (b - a) * t;
  const ss = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
  const eOut = (t) => 1 - Math.pow(1 - clamp(t), 3);
  const eIn = (t) => Math.pow(clamp(t), 2);
  const backOut = (t, c = 1.9) => { t = clamp(t); return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
  const keys = (K, x) => {
    if (x <= K[0][0]) return K[0][1];
    for (let i = 0; i < K.length - 1; i++) if (x <= K[i + 1][0]) { const u = (x - K[i][0]) / (K[i + 1][0] - K[i][0]); return lerp(K[i][1], K[i + 1][1], u * u * (3 - 2 * u)); }
    return K[K.length - 1][1];
  };
  const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const mix = (a, b, t) => { const A = hex(a), B = hex(b); return `rgb(${A.map((v, i) => Math.round(lerp(v, B[i], t))).join(',')})`; };

  // ---------- palettes ----------
  const INK_D = '#0d0920', INK_S = '#2a1c2a';
  const STORM = { lit: '#3d3784', shade: '#211b52', hatch: '#120d33', ink: INK_D, rim: '#ffc847' };
  const SUNCLOUD = { lit: '#fdf6e5', shade: '#b9c1e6', ink: '#4f5878', rim: '#ffd96a' };
  const RIB = { cream: '#fff4d8', creamS: '#f6d9a0', gold: '#ffc23a', back: '#f0a92c', backS: '#c97a22', ink: '#2b1818' };

  // ---------- paper + warm grain (static) ----------
  const mk = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
  let seed = 12345;
  const r01 = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
  const paper = mk(W, H), warm = mk(W, H);
  (() => {
    const p = paper.getContext('2d'), q = warm.getContext('2d');
    const img = p.createImageData(W, H), wi = q.createImageData(W, H);
    for (let i = 0; i < W * H; i++) {
      const v = 200 + r01() * 55;
      img.data[i * 4] = v; img.data[i * 4 + 1] = v * 0.985; img.data[i * 4 + 2] = v * 0.95; img.data[i * 4 + 3] = 255;
      const g = r01();
      wi.data[i * 4] = 255; wi.data[i * 4 + 1] = 190 + 50 * g; wi.data[i * 4 + 2] = 90 + 60 * g; wi.data[i * 4 + 3] = Math.round(255 * (0.25 + 0.75 * g * g));
    }
    p.putImageData(img, 0, 0); q.putImageData(wi, 0, 0);
    p.globalAlpha = 0.05;
    for (let i = 0; i < 260; i++) {
      p.fillStyle = r01() < 0.5 ? '#8a7a60' : '#ffffff';
      p.beginPath(); p.ellipse(r01() * W, r01() * H, 20 + r01() * 120, 10 + r01() * 60, r01() * 3, 0, 7); p.fill();
    }
    // fibres
    q.globalCompositeOperation = 'destination-out';
    q.globalAlpha = 0.5;
    for (let i = 0; i < 900; i++) { q.fillStyle = '#000'; q.beginPath(); q.ellipse(r01() * W, r01() * H, 4 + r01() * 30, 1 + r01() * 2, r01() * 3, 0, 7); q.fill(); }
  })();
  const GS = 0.25;
  const glowA = mk(W * GS, H * GS), glowB = mk(W * GS, H * GS), tmp = mk(W, H);
  const gA = glowA.getContext('2d'), gB = glowB.getContext('2d'), tc = tmp.getContext('2d');

  // ---------- dry brush: a stroke made of separate bristles that skip on the paper ----------
  function dryBrush(poly, o) {
    if (poly.length < 2) return;
    const s = E.arclen(poly), L = s[s.length - 1];
    if (L < 2) return;
    const n = o.n ?? 7, w = o.w ?? 12, sd = o.seed ?? 1;
    const nrm = poly.map((p, i) => {
      const a = poly[Math.max(0, i - 1)], b = poly[Math.min(poly.length - 1, i + 1)];
      const tx = b[0] - a[0], ty = b[1] - a[1], l = Math.hypot(tx, ty) || 1;
      return [-ty / l, tx / l];
    });
    const t0 = o.t0 ?? 0.12, t1 = o.t1 ?? 0.25, dry = o.dry ?? 0.2, dryEnd = o.dryEnd ?? 0.6, endLen = o.endLen ?? 0.35;
    const grain = o.grain ?? 16, prog = o.prog ?? 1;
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (let j = 0; j < n; j++) {
      const off = (n === 1 ? 0 : (j / (n - 1) - 0.5)) + srnd(sd, j, 3) * 0.6 / n;
      const bw = (o.bw ?? (w / n) * 1.6) * (0.65 + 0.7 * rnd(sd, j, 4));
      ctx.strokeStyle = o.colorFn ? o.colorFn(j, off) : o.color;
      ctx.lineWidth = bw;
      const edge = Math.abs(off) * 2;
      const lenJ = 1 - (o.ragged ?? 0.12) * rnd(sd, j, 9) * (0.4 + edge); // ragged bristle ends
      ctx.beginPath();
      let on = false, cnt = 0;
      for (let i = 0; i < poly.length; i++) {
        const u = s[i] / L;
        if (u > lenJ || u > prog) break;
        let prof = 1;
        if (u < t0) prof = Math.pow(u / t0, 0.5) * 0.8 + 0.2;
        if (u > 1 - t1) prof *= 0.3 + 0.7 * Math.pow(Math.max(0, (1 - u) / t1), 0.6);
        const thr = -1 + 2 * (dry + (o.edgeDry ?? 0.25) * edge * edge + dryEnd * ss(1 - endLen, 1, u));
        const vis = noise1(s[i] / grain + j * 17.3, sd * 31 + j + (o.boilGap ? S.draw * 7 : 0)) > thr;
        const ow = off * w * (o.converge === false ? 1 : prof);
        const x = poly[i][0] + nrm[i][0] * ow, y = poly[i][1] + nrm[i][1] * ow;
        if (vis) { if (!on) { ctx.moveTo(x, y); on = true; cnt = 0; } else { ctx.lineTo(x, y); cnt++; } }
        else if (on) { if (cnt === 0) ctx.lineTo(x + 0.5, y); on = false; }
      }
      ctx.stroke();
    }
  }

  // ---------- clouds (circle unions, after ../src/sky.js) ----------
  const rAt = (c, a) => c.r * (1 + 0.04 * noise1(a * 2.2 + c.s * 50, 77) + 0.015 * Math.sin(a * 5 + c.s * 20) + 0.06 * Math.cos(2 * a) - 0.03 * Math.max(0, Math.sin(a)));
  const inside = (c, x, y, eps = 0) => { const dx = x - c.x, dy = y - c.y; return Math.hypot(dx, dy) < rAt(c, Math.atan2(dy, dx)) - eps; };
  function circPoly(c) {
    const n = Math.max(18, Math.round(c.r * TAU / 7)), out = [];
    for (let i = 0; i < n; i++) { const a = i / n * TAU, rr = rAt(c, a); out.push([c.x + Math.cos(a) * rr * (c.sx || 1), c.y + Math.sin(a) * rr]); }
    return out;
  }
  function runs(c, pred, stroke, minLen = 6, hook = 0) {
    const n = Math.max(36, Math.round(c.r * TAU / 5)), ok = [];
    for (let i = 0; i < n; i++) ok.push(pred(i / n * TAU));
    const arc = (a0, a1) => {
      const pts = [], m = Math.max(3, Math.ceil((a1 - a0) * c.r / 5));
      for (let i = 0; i <= m; i++) { const a = a0 + (a1 - a0) * i / m, rr = rAt(c, a); pts.push([c.x + Math.cos(a) * rr * (c.sx || 1), c.y + Math.sin(a) * rr]); }
      stroke(pts, c);
    };
    if (ok.every(Boolean)) { arc(0, TAU + 0.3); return; }
    const start = ok.findIndex((v) => !v);
    for (let k = 1; k <= n; k++) {
      const i = (start + k) % n;
      if (ok[i] && !ok[(i - 1 + n) % n]) {
        let j = i, len = 0;
        while (ok[j % n] && len < n) { j++; len++; }
        const a0 = i / n * TAU, a1 = j / n * TAU;
        if ((a1 - a0) * c.r >= minLen) arc(a0 - hook, a1 + hook);
      }
    }
  }
  // o: {pal, scratch, lw, rim:[dx,dy], light:[dx,dy], seed}
  function drawCloud(cs0, o) {
    const sd = o.seed;
    const cs = cs0.map((c, i) => ({ ...c, x: c.x + srnd(S.draw, sd, i, 1) * 1.6, y: c.y + srnd(S.draw, sd, i, 2) * 1.6, r: c.r + srnd(S.draw, sd, i, 3) * 1.2 }));
    const order = cs.map((c, i) => i).sort((a, b) => cs[a].d - cs[b].d);
    const polys = cs.map(circPoly);
    const P = o.pal, rim = o.rim || [0, 0], li = o.light || [-0.45, -1];
    for (const i of order) {
      const c = cs[i];
      const hasRim = rim[0] || rim[1];
      E.fill(polys[i], hasRim ? P.rim : P.shade);
      E.clipTo(polys[i], () => {
        const sh = (dx, dy, k = 1) => circPoly({ ...c, x: c.x + dx, y: c.y + dy, r: c.r * k });
        if (hasRim) E.fill(sh(rim[0] * c.r * 0.16, rim[1] * c.r * 0.16), P.shade, false);
        if (o.scratch) {
          // scratchy hatching in the shadow side
          const a = -0.95, ca = Math.cos(a), sa = Math.sin(a);
          const nH = Math.round(c.r / 13);
          for (let k = 0; k < nH; k++) {
            const u = k / nH;
            const bx = c.x + c.r * (0.05 + 0.9 * u) * 0.75, by = c.y + c.r * (0.2 + 0.7 * (1 - u)) * 0.75;
            const L = c.r * (0.25 + 0.35 * rnd(sd, i, k));
            E.brushPoly([[bx - ca * L * 0.5, by - sa * L * 0.5], [bx + ca * L * 0.5, by + sa * L * 0.5]], { w: 3.2, color: P.hatch, t0: L * 0.3, t1: L * 0.4, min: 0.05 });
          }
        }
        const k = 0.16 + 0.62 * (c.v ?? 0.5) ** 1.3 + 0.1 * c.s;
        E.fill(sh(li[0] * c.r * k + (rim[0] * c.r * 0.16), li[1] * c.r * k + rim[1] * c.r * 0.16, 1 - 0.15 * (c.v ?? 0.5)), P.lit, false);
        if (o.scratch) {
          // dry-brush texture streaks in the lit side
          const pts = []; const a0 = 3.6 + srnd(sd, i, 5) * 0.3;
          for (let m = 0; m <= 8; m++) { const a = a0 + m * 0.16; pts.push([c.x + Math.cos(a) * c.r * 0.72, c.y + Math.sin(a) * c.r * 0.72]); }
          dryBrush(pts, { w: c.r * 0.28, n: 12, color: P.shade, dry: 0.4, dryEnd: 0.6, seed: sd * 100 + i, grain: 34, edgeDry: 0.6 });
        }
      });
    }
    const lw = o.lw ?? 4;
    const stroke = o.scratch
      ? (pts, c) => { E.brushPoly(pts, { w: lw * 0.8, color: P.ink, t0: 16, t1: 16, min: 0.1, press: 0.4 }); dryBrush(pts, { w: lw * 2.6, n: 5, color: P.ink, dry: 0.3, dryEnd: 0.5, seed: sd * 50 + Math.round(c.x + c.y), grain: 9, edgeDry: 0.5 }); }
      : (pts) => E.brushPoly(pts, { w: lw, color: P.ink, t0: 14, t1: 14, min: 0.15, press: 0.25 });
    // internal edges
    for (let oi = 0; oi < order.length; oi++) {
      const i = order[oi], c = cs[i];
      if (!c.ink) continue;
      const fronts = order.slice(oi + 1).map((j) => cs[j]), backs = order.slice(0, oi).map((j) => cs[j]);
      runs(c, (a) => {
        const x = c.x + Math.cos(a) * rAt(c, a), y = c.y + Math.sin(a) * rAt(c, a);
        if (Math.sin(a) > 0.15) return false;
        if (fronts.some((f) => inside(f, x, y, -1))) return false;
        return backs.some((b) => inside(b, x, y, 3));
      }, (pts, cc) => o.scratch ? dryBrush(pts, { w: lw * 1.6, n: 4, color: P.ink, dry: 0.25, dryEnd: 0.5, seed: sd * 70 + i, grain: 10 }) : E.brushPoly(pts, { w: lw * 0.75, color: P.ink, t0: 22, t1: 22, min: 0.05 }), 24, 0);
    }
    // silhouette
    for (let i = 0; i < cs.length; i++) {
      const c = cs[i], others = cs.filter((_, j) => j !== i);
      runs(c, (a) => {
        const x = c.x + Math.cos(a) * rAt(c, a), y = c.y + Math.sin(a) * rAt(c, a);
        return !others.some((f) => inside(f, x, y, -0.5));
      }, stroke, 6, 0.06);
    }
    return cs;
  }

  // ---------- the storm (built once) ----------
  const STORM_CS = Sky.cumulus(540, 760, 1520, 860, 7, 10, 0);
  STORM_CS.forEach((c) => { c.side = c.x < 540 ? -1 : 1; });
  const FC = [540, 450]; // storm face centre
  // the big face lobe, front-most
  const FACE_LOBE = { x: FC[0], y: FC[1] + 40, r: 360, d: 9999, ink: true, s: 0.1, v: 0.0, face: 1 };

  // ---------- timeline ----------
  const T_BURST = 2.0;
  function state(T) {
    const st = { T };
    // kid
    st.tilt = T < 0.4 ? keys([[0, -0.06], [0.083, 0.3], [0.167, 0.6], [0.25, 0.46], [0.4, 0.5]], T) : 0.5 + 0.04 * Math.sin(TAU * 3 * (T - 0.4));
    st.open = T < 0.4 ? keys([[0, 0.7], [0.083, 1.05], [0.167, 1.3], [0.4, 1.2]], T) : 1.2 + 0.1 * Math.sin(TAU * 3 * (T - 0.4) + 1.2);
    st.laughB = T < 0.3 ? 0 : 0.5 - 0.5 * Math.cos(TAU * 3 * (T - 0.3));
    // spiral
    st.g = eOut((T - 0.04) / 1.1);           // growth 0..1
    st.tickle = ss(1.05, 1.25, T) * (1 - ss(1.95, 2.05, T));
    st.bloom = eIn((T - T_BURST - 0.04) / 0.36);    // spiral flies outward
    // storm face
    st.crack = ss(1.15, 1.42, T);
    st.squeeze = ss(1.12, 1.24, T) * (1 - ss(1.56, 1.62, T));
    st.puff = ss(1.3, 1.4, T) * (1 - ss(1.42, 1.5, T));
    st.snort = ss(1.41, 1.46, T) * (1 - ss(1.52, 1.58, T));
    st.happy = T < 1.58 ? 0 : backOut((T - 1.58) / 0.16, 2.2);
    st.shake = ss(1.58, 1.65, T) * (1 - ss(2.1, 2.3, T));
    // burst
    st.wipe = T < 1.99 ? 0 : 120 + 1700 * Math.pow(clamp((T - 2.0) / 0.34), 1.15);
    st.flash = T < 1.99 ? 0 : Math.max(0, 1 - (T - 1.995) / 0.2);
    st.curtain = T < 1.99 ? 0 : backOut((T - 1.99) / 0.5, 1.2);
    st.sun = T < 1.99 ? 0 : backOut((T - 1.99) / 0.25, 2.5);
    st.rainbow = ss(2.2, 2.6, T);
    st.party = T < 1.99 ? -1 : T - 1.99;
    // camera
    const shake = st.shake * 9;
    st.zoom = 1 + 0.035 * ss(0, 1.6, T) + 0.06 * (T >= 1.99 ? Math.max(0, 1 - (T - 1.99) / 0.6) : 0) * (T >= 1.99 ? 1 : 0);
    st.cam = [srnd(S.draw, 901) * shake, srnd(S.draw, 902) * shake];
    return st;
  }

  function kidParams(st) {
    const T = st.T;
    return {
      T, bounce: st.laughB, kick: st.laughB, sq: Math.sin(TAU * 3 * T) * (T > 0.3 ? 1 : 0.3),
      tilt: st.tilt, open: st.open, lean: 0.06 + 0.02 * Math.sin(TAU * 0.6 * T),
      x: 660, y: 1800 + 10 * Math.sin(TAU * 0.5 * T), sc: 0.62, look: [-6, -15], hairBlow: clamp(0.3 + T * 4),
    };
  }

  // ---------- the colossal laugh spiral ----------
  // ribbons: [phase, width scale, radius scale, lag, turns]
  const RIBS = [[0, 1, 1, 0, 2.0], [TAU / 3, 1, 1, 0.03, 2.0], [2 * TAU / 3, 1, 1, 0.06, 2.0], [TAU / 6 + 0.3, 0.22, 1.42, 0.04, 1.5], [TAU / 2 + 0.3, 0.2, 1.6, 0.09, 1.4]];
  const NRIB = RIBS.length;
  // a vortex: rings growing from the mouth toward the storm, seen nearly down its axis
  function spiralGeom(st, M, fwd, o = {}) {
    const T = st.T;
    const F = o.F || [FC[0], FC[1] + 360];
    const fl = Math.hypot(...fwd) || 1;
    const C = [M[0] + fwd[0] / fl * 320, M[1] + fwd[1] / fl * 320];
    const bez = (s) => [(1 - s) ** 2 * M[0] + 2 * (1 - s) * s * C[0] + s * s * F[0], (1 - s) ** 2 * M[1] + 2 * (1 - s) * s * C[1] + s * s * F[1]];
    const Lx = Math.hypot(F[0] - M[0], F[1] - M[1]);
    const ribs = [];
    for (let r = 0; r < NRIB; r++) {
      if (o.only && !o.only.includes(r)) { ribs.push(null); continue; }
      let [ph, wk, rk, lag, turns] = RIBS[r];
      if (o.turns) turns = o.turns;
      rk *= o.rk || 1; wk *= o.wk || 1;
      const sH = Math.max(0.0, Math.min(1.03, st.g * 1.06 - lag)) + 0.03 * st.tickle * Math.sin(TAU * 5 * T + r * 2);
      const sT = 0.9 * st.bloom;
      if (sH - sT < 0.03) { ribs.push(null); continue; }
      const N = Math.max(16, Math.round((sH - sT) * 420));
      const pts = [];
      for (let i = 0; i <= N; i++) {
        const s = sT + (sH - sT) * i / N;
        const bloomR = 1 + 2.6 * st.bloom * Math.pow(s, 1.1);
        const R = (6 + 540 * rk * Math.pow(s, 1.5)) * bloomR;
        const th = ph + TAU * turns * s - TAU * 0.85 * T + (o.ph || 0);
        const tk = st.tickle * ss(0.8, 1, s) * 0.16 * Math.sin(TAU * 6 * T + s * 30 + r);
        const c = bez(s);
        const kz = 0.72;
        const x = c[0] + Math.cos(th + tk) * R, y = c[1] + Math.sin(th + tk) * R * kz;
        const tw = Math.cos(th * 0.5 + r * 1.9 + 0.6);
        let w = (6 + 150 * Math.pow(s, 1.1)) * wk * (0.22 + 0.78 * Math.abs(tw)) * (1 + st.bloom * 1.2 * s);
        const u = (s - sT) / (sH - sT);
        w *= Math.min(1, Math.pow(u / 0.05, 0.7)) * Math.min(1, Math.pow((1 - u) / 0.07, 0.8));
        pts.push({ x, y, w, face: o.allFace ? true : tw >= -0.35, s });
      }
      ribs.push(pts);
    }
    const ax = [(F[0] - M[0]) / Lx, (F[1] - M[1]) / Lx];
    return { ribs, M, F, ax, px: [-ax[1], ax[0]], Lx };
  }

  // split ribbons into short pieces (face/back runs), sorted far-to-near
  function spiralPieces(G) {
    const pieces = [];
    G.ribs.forEach((pts, r) => {
      if (!pts) return;
      const n = pts.length;
      const top = [], bot = [];
      for (let i = 0; i < n; i++) {
        const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
        let tx = b.x - a.x, ty = b.y - a.y; const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
        const j1 = noise1(i / 9 + S.draw * 3.7, r * 11 + 1) * 1.6, j2 = noise1(i / 9 + S.draw * 3.7, r * 11 + 2) * 1.6;
        top.push([pts[i].x - ty * pts[i].w / 2 + j1, pts[i].y + tx * pts[i].w / 2 + j2]);
        bot.push([pts[i].x + ty * pts[i].w / 2 - j2, pts[i].y - tx * pts[i].w / 2 + j1]);
      }
      let i0 = 0;
      for (let i = 1; i <= n; i++) {
        if (i === n || pts[i].face !== pts[i0].face || i - i0 >= 36) {
          const a = Math.max(0, i0 - 1), b = Math.min(n - 1, i);
          if (b - a >= 2) pieces.push({ r, front: pts[i0].face, a, b, top: top.slice(a, b + 1), bot: bot.slice(a, b + 1), sp: pts.slice(a, b + 1), s: pts[Math.floor((a + b) / 2)].s, first: a === 0, last: b === n - 1 });
          i0 = i;
        }
      }
    });
    pieces.sort((p, q) => q.s - p.s);
    return pieces;
  }

  function drawPiece(pc, k, mode) {
    S.sid = 300000 + pc.r * 5000 + Math.round(pc.s * 1000) + (pc.front ? 0 : 2500);
    const poly = [...pc.top, ...pc.bot.slice().reverse()];
    const lw = 2.4 + 6 * Math.pow(pc.s, 0.8);
    const wk = RIBS[pc.r][1];
    if (pc.front) {
      E.fill(poly, RIB.cream, false);
      E.clipTo(poly, () => {
        // gold edge strip along the lower edge, a pale shade strip along the top
        const inner = pc.bot.map((p, i) => [p[0] * 0.72 + pc.sp[i].x * 0.28, p[1] * 0.72 + pc.sp[i].y * 0.28]);
        E.fill([...pc.bot, ...inner.reverse()], RIB.gold, false);
        const inner2 = pc.top.map((p, i) => [p[0] * 0.8 + pc.sp[i].x * 0.2, p[1] * 0.8 + pc.sp[i].y * 0.2]);
        E.fill([...pc.top, ...inner2.reverse()], RIB.creamS, false);
        // wind streak lines inside the ribbon
        if (pc.sp.length > 10 && wk > 0.5) {
          for (const [f, sd] of [[0.35, 7], [0.6, 8]]) {
            const mid = pc.sp.map((p, i) => [p.x * (1 - f) + pc.top[i][0] * f, p.y * (1 - f) + pc.top[i][1] * f]);
            const a = Math.floor(mid.length * (0.1 + 0.25 * rnd(pc.r, sd, pc.a))), b = Math.floor(mid.length * (0.55 + 0.4 * rnd(pc.r, sd + 1, pc.a)));
            if (b - a > 3) E.brushPoly(mid.slice(a, b), { w: 1.5 + 2.5 * pc.s, color: '#e9b85a', t0: 40, t1: 40, min: 0.03, press: 0.2 });
          }
        }
      }, false);
    } else {
      E.fill(poly, RIB.back, false);
      E.clipTo(poly, () => {
        const inner = pc.top.map((p, i) => [p[0] * 0.6 + pc.sp[i].x * 0.4, p[1] * 0.6 + pc.sp[i].y * 0.4]);
        E.fill([...pc.top, ...inner.reverse()], RIB.backS, false);
        // comic hatch on the shadowed back of the ribbon
        for (let i = 4; i < pc.sp.length - 4; i += 9) {
          const p = pc.top[i], q = pc.sp[i];
          E.brushPoly([[p[0] * 0.9 + q.x * 0.1, p[1] * 0.9 + q.y * 0.1], [p[0] * 0.45 + q.x * 0.55, p[1] * 0.45 + q.y * 0.55]], { w: 1.4 + 2 * pc.s, color: '#9c5a1c', t0: 6, t1: 6, min: 0.1 });
        }
      }, false);
    }
    // ink only the long edges, so the ribbon reads as one continuous band
    const end0 = pc.first ? 34 : 0, end1 = pc.last ? 34 : 0;
    const lwE = pc.front ? lw : lw * 0.75;
    E.brushPoly(pc.top, { w: lwE * 0.8, color: RIB.ink, t0: end0, t1: end1, min: 0.05, press: 0.12 });
    E.brushPoly(pc.bot, { w: lwE * 1.15, color: RIB.ink, t0: end0, t1: end1, min: 0.05, press: 0.12 });
  }

  // thin gust lines flying along the coil
  function gustLines(G, st, mode) {
    const T = st.T;
    for (let r = 0; r < NRIB; r++) {
      const pts = G.ribs[r]; if (!pts) continue;
      for (let k = 0; k < 2; k++) {
        const n = pts.length;
        const c = ((rnd(77, r, k) + T * 0.9) % 1);
        const a = Math.floor(n * c), b = Math.min(n - 1, a + Math.floor(n * 0.16));
        if (b - a < 4) continue;
        const off = (k ? 1 : -1) * 0.9;
        const line = [];
        for (let i = a; i <= b; i++) {
          const p = pts[i], q = pts[Math.min(n - 1, i + 1)], o = pts[Math.max(0, i - 1)];
          let tx = q.x - o.x, ty = q.y - o.y; const l = Math.hypot(tx, ty) || 1;
          line.push([p.x - ty / l * p.w * off - tx / l * 0, p.y + tx / l * p.w * off]);
        }
        E.brushPoly(line, { w: 2 + 3 * pts[a].s, color: mode === 'dark' ? '#ffe7a6' : '#ffffff', t0: 40, t1: 40, min: 0.02 });
      }
    }
  }

  function glowSpiral(pieces, st) {
    for (const pc of pieces) {
      gA.beginPath();
      gA.moveTo(pc.top[0][0], pc.top[0][1]);
      for (const p of pc.top) gA.lineTo(p[0], p[1]);
      for (let i = pc.bot.length - 1; i >= 0; i--) gA.lineTo(pc.bot[i][0], pc.bot[i][1]);
      gA.closePath();
      gA.fill();
    }
  }

  // ---------- background ----------
  function sky(mode, st) {
    if (mode === 'dark') {
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#120e2e'); g.addColorStop(0.45, '#241e5c'); g.addColorStop(1, '#3a3382');
      ctx.fillStyle = g; ctx.fillRect(-100, -100, W + 200, H + 200);
      // dry-brush scumble across the dark sky
      S.sid = 5000;
      for (let i = 0; i < 9; i++) {
        const y = 760 + i * 135 + srnd(61, i) * 40, pts = [];
        for (let x = -60; x <= W + 60; x += 120) pts.push([x, y + 40 * Math.sin(x / 300 + i) - (x - 540) * 0.12]);
        dryBrush(E.spline(pts, false, 6), { w: 60 + 40 * rnd(62, i), n: 16, color: i % 2 ? '#2a2467' : '#211b52', dry: 0.5, dryEnd: 0.5, seed: 600 + i, grain: 44, edgeDry: 0.7 });
      }
    } else {
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#0a5fd8'); g.addColorStop(0.4, '#1489ee'); g.addColorStop(0.8, '#3cb8f4'); g.addColorStop(1, '#6ad6f6');
      ctx.fillStyle = g; ctx.fillRect(-100, -100, W + 200, H + 200);
    }
  }

  // sun + sunburst rays (sun mode)
  function sunburst(st) {
    const k = st.sun;
    if (k <= 0) return;
    const [cx, cy] = [FC[0], FC[1] - 20];
    S.sid = 7000;
    // rays: alternating wedges of lighter blue
    const nR = 18, rot = st.T * 0.25;
    ctx.fillStyle = 'rgba(140,215,255,0.38)';
    for (let i = 0; i < nR; i++) {
      const a0 = rot + i / nR * TAU, a1 = a0 + TAU / nR * 0.5;
      ctx.beginPath(); ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(a0) * 2600, cy + Math.sin(a0) * 2600);
      ctx.lineTo(cx + Math.cos(a1) * 2600, cy + Math.sin(a1) * 2600);
      ctx.closePath(); ctx.fill();
    }
    // flat halo rings
    E.fill(E.shape(E.ell(cx, cy, 420 * k, 420 * k, 16), 2), '#8fd6ff', false);
    E.fill(E.shape(E.ell(cx, cy, 300 * k, 300 * k, 16), 2), '#d9f3ff', false);
    E.fill(E.shape(E.ell(cx, cy, 225 * k, 225 * k, 16), 2), '#fff3b8', false);
    const sp = E.blob(E.ell(cx, cy, 160 * k, 160 * k, 14), '#ffcf2e', { w: 6, color: '#5a3a1a', pieces: 3 });
    E.clipTo(sp, () => E.fill(E.shape(E.ell(cx - 22 * k, cy - 26 * k, 128 * k, 128 * k, 12), 1.5), '#fff6d6', false));
    // ink sun rays (comic)
    for (let i = 0; i < 14; i++) {
      const a = rot * -1.4 + i / 14 * TAU + srnd(71, i) * 0.08;
      const r0 = 190 * k + 20 * rnd(S.draw, i), r1 = r0 + (70 + 90 * rnd(72, i)) * k;
      E.brushPoly([[cx + Math.cos(a) * r0, cy + Math.sin(a) * r0], [cx + Math.cos(a) * r1, cy + Math.sin(a) * r1]], { w: 9, color: '#ffffff', t0: 6, t1: 30, min: 0.05 });
    }
  }

  // suspended rain (dark), blown outward by the spiral
  const RAIN = [];
  for (let i = 0; i < 170; i++) RAIN.push({ x: rnd(81, i) * (W + 200) - 100, y: rnd(82, i) * (H + 100) - 50, L: 26 + 50 * rnd(83, i), w: 2 + 2.5 * rnd(84, i) });
  function rain(st, G) {
    S.sid = 9000;
    RAIN.forEach((d, i) => {
      // push away from the spiral axis
      const rx = d.x - G.M[0], ry = d.y - G.M[1];
      const along = rx * G.ax[0] + ry * G.ax[1], perp = rx * G.px[0] + ry * G.px[1];
      const s = along / G.Lx;
      const reached = clamp((st.g * 1.05 - s) / 0.15);
      const R = 6 + 500 * Math.pow(clamp(s), 1.6);
      const push = reached * 360 * Math.exp(-Math.max(0, Math.abs(perp) - R * 0.6) / 420) * (along > -100 ? 1 : 0);
      const dir = Math.sign(perp) || 1;
      const ux = G.px[0] * dir, uy = G.px[1] * dir;
      const x = d.x + ux * push, y = d.y + uy * push;
      let ang = Math.atan2(1, 0.28);
      let L = d.L;
      if (push > 30) { ang = Math.atan2(uy, ux); L = d.L + push * 0.5; }
      E.brushPoly([[x, y], [x + Math.cos(ang) * L, y + Math.sin(ang) * L]], { w: d.w, color: push > 30 ? '#c8c0ff' : '#7d76c9', t0: L * 0.4, t1: L * 0.5, min: 0.05 });
    });
  }

  // ---------- storm face ----------
  function stormFace(st) {
    const T = st.T;
    const q = st.squeeze, p = st.puff, h = clamp(st.happy, 0, 1.2), sn = st.snort;
    const quiv = q * 6 * Math.sin(TAU * 9 * T);
    const sx = 1 + 0.06 * q + 0.14 * p - 0.04 * h, sy = 1 - 0.07 * q - 0.12 * p + 0.1 * h;
    E.push();
    E.translate(FC[0] + quiv, FC[1] + 30 * p);
    E.scale(sx, sy);
    S.sid = 20000;
    const ink = INK_D;
    const dline = (pts, w, o = {}) => { const P = E.spline(E.prep(pts, 2.5), false, 5); E.brushPoly(P, { w: w * 1.25, color: '#5a52b4', t0: 30, t1: 40, min: 0.1, press: 0.2 }); E.brushPoly(P, { w: w * 0.55, color: o.color || ink, t0: o.t0 ?? 20, t1: o.t1 ?? 30, min: 0.1, press: 0.35 }); dryBrush(P, { w, n: o.n ?? 7, color: o.color || ink, dry: o.dry ?? 0.18, dryEnd: o.dryEnd ?? 0.7, seed: o.seed ?? 1, grain: 12, t0: 0.08, t1: 0.3 }); };
    // cheek puffs
    if (p > 0.01 || h > 0.01) {
      const cp = Math.max(p, h * 0.6);
      for (const sg of [-1, 1]) {
        const cheek = E.shape(E.ell(sg * 250, 150, 120 * (0.6 + 0.5 * cp), 100 * (0.6 + 0.5 * cp), 10), 2);
        E.fill(cheek, STORM.lit);
        E.clipTo(cheek, () => E.fill(E.shape(E.ell(sg * 250 + 20, 210, 120, 70, 10), 1), STORM.shade, false));
        const s0 = E.arclen(cheek);
        E.brushPoly(E.subpoly(cheek, s0, s0[s0.length - 1] * 0.0, s0[s0.length - 1] * 0.5, true), { w: 7, color: ink, t0: 30, t1: 30, min: 0.05 });
        // blush hatch (laughing)
        if (h > 0.3) for (let i = 0; i < 4; i++) E.line([[sg * 250 - 40 + i * 24, 140], [sg * 250 - 24 + i * 24, 110]], { w: 4, color: '#ff8fb0', t0: 6, t1: 6 });
      }
    }
    // brows
    for (const sg of [-1, 1]) {
      const wob = q * 14 * Math.sin(TAU * 8 * T + sg);
      const inner = [sg * 60, lerp(-40, -200, h) + q * 20 + wob];
      const mid = [sg * 170, lerp(-115, -250, h) + wob];
      const outer = [sg * 300, lerp(-150, -200, h) - q * 10];
      const pts = sg < 0 ? [[outer[0], outer[1]], mid, inner] : [inner, mid, [outer[0], outer[1]]];
      dline(pts.map((p_, i) => [p_[0], p_[1]]), 54 - 14 * h, { seed: 40 + sg, n: 8 });
    }
    // furrows (angry only)
    if (h < 0.1 && q < 0.5) {
      for (let i = -1; i <= 1; i++) dline([[i * 22, -130], [i * 18, -60]], 12, { seed: 60 + i, n: 3 });
    }
    // eyes
    for (const sg of [-1, 1]) {
      if (h > 0.05) {
        // ^ ^ laughing
        dline([[sg * 270, 10], [sg * 170, -90], [sg * 70, 0]].map((v) => [v[0], v[1] - 10]), 40, { seed: 80 + sg, n: 7, dryEnd: 0.4 });
        // tears of joy
        const tp = E.shape([[sg * 290, 0, 1], [sg * 330, 40], [sg * 310, 70], [sg * 280, 50]], 1.2);
        E.fill(tp, '#bfe9ff'); E.outline(tp, { w: 3, color: ink, pieces: 1 });
      } else if (q > 0.3) {
        // >  < squeezed tight, holding it in
        dline([[sg * 270, -80], [sg * 110, -20], [sg * 270, 30]], 36, { seed: 90 + sg, n: 6 });
      } else {
        // slanted glaring slit
        const e = E.blob([[sg * 70, -20, 1], [sg * 170, -52], [sg * 265, -70, 1], [sg * 240, -12], [sg * 160, 12], [sg * 95, 6]], '#090616', { w: 6, color: ink, pieces: 2 });
        E.clipTo(e, () => {
          E.fill(E.shape(E.ell(sg * 165, -18, 26, 16, 8), 1), '#f0e9ff', false);
          E.fill(E.shape(E.ell(sg * 165, -18, 9, 9, 6), 0.5), '#090616', false);
        });
      }
    }
    // crack of light through the scowl
    if (st.crack > 0) {
      const C0 = [[-330, -170], [-250, -120], [-205, -160], [-140, -95], [-90, -140], [-30, -70], [10, -120], [60, -60], [120, -115], [170, -80], [230, -140], [300, -100], [350, -150]];
      const n = Math.max(2, Math.ceil(C0.length * st.crack));
      // grow out from the middle
      const mid = 6, half = Math.ceil(n / 2);
      const seg = C0.slice(Math.max(0, mid - half), Math.min(C0.length, mid + half + 1)).map((v) => [v[0], v[1] + lerp(0, -20, h)]);
      if (seg.length >= 2) {
        const w0 = 16 + 6 * h;
        const P = E.spline(E.prep(seg.map((v) => [v[0], v[1], 1]), 2), false, 4);
        E.brushPoly(P, { w: w0 + 8, color: ink, t0: 30, t1: 30, min: 0.1, press: 0.1 });
        E.brushPoly(P, { w: w0, color: '#ffd45a', t0: 30, t1: 30, min: 0.05, press: 0.3 });
        E.brushPoly(P, { w: w0 * 0.4, color: '#fffbe6', t0: 30, t1: 30, min: 0.05, press: 0.3 });
        // little branch cracks
        for (let i = 1; i < seg.length - 1; i += 2) {
          const [x, y] = seg[i];
          E.line([[x, y], [x + 20, y + (i % 4 ? 40 : -40)], [x + 10, y + (i % 4 ? 70 : -70)]], { w: 6, color: '#ffd45a', t0: 3, t1: 10 });
        }
      }
    }
    // nose (bulbous cloud nose)
    const nose = E.blob(E.ell(0, 70 + 10 * p, 66 + 10 * sn, 48, 10), STORM.lit, { w: 7, color: ink, pieces: 2 });
    E.clipTo(nose, () => E.fill(E.shape(E.ell(14, 98, 70, 30, 8), 1), STORM.shade, false));
    if (sn > 0.05 || p > 0.2) for (const sg of [-1, 1]) {
      const nr = 4 + 14 * Math.max(sn, p * 0.5);
      E.fill(E.shape(E.ell(sg * 26, 98, nr, nr * 0.7, 7), 1), '#090616');
    }
    // mouth
    if (h > 0.02) {
      const m = h * (0.85 + 0.15 * Math.sin(TAU * 4 * T));
      const top = [[-340, 130, 1], [-180, 168], [0, 178], [180, 168], [340, 130, 1]];
      const bot = [[300, 200], [190, 200 + 160 * m], [0, 215 + 210 * m], [-190, 200 + 160 * m], [-300, 200]];
      const mp = E.shape([...top, ...bot], 2);
      E.fill(mp, '#130a2c');
      E.clipTo(mp, () => {
        E.fill(E.shape(E.ell(0, 215 + 190 * m, 190, 80 * m + 10, 10), 1.5), '#c9578a', false);
        E.fill(E.shape(E.ell(40, 235 + 195 * m, 140, 45 * m + 6, 10), 1.5), '#9c3c6e', false);
        // top teeth band
        E.fill(E.shape([[-340, 120], [0, 168], [340, 120], [320, 200], [0, 236], [-320, 200]], 1.5), '#e4ddff', false);
        for (let i = -4; i <= 4; i++) E.line([[i * 66, 176 + Math.abs(i) * -4], [i * 66 + 4, 228 - Math.abs(i) * 6]], { w: 4, color: '#2a2050', t0: 4, t1: 4 });
      });
      dline([...top.map((v) => [v[0], v[1]])], 26, { seed: 120, n: 6, dryEnd: 0.3 });
      E.outline(mp, { w: 12, color: ink, pieces: 2, t0: 30, t1: 30 });
      // corner creases
      for (const sg of [-1, 1]) dline([[sg * 330, 90], [sg * 372, 140], [sg * 350, 200]], 18, { seed: 130 + sg, n: 4 });
    } else if (q > 0.3 || p > 0.1) {
      // lips pressed, wobbling — trying not to laugh
      const pts = []; for (let i = 0; i <= 10; i++) { const x = -170 + i * 34; pts.push([x, 200 + 12 * Math.sin(i * 2.1 + T * 40) * (q + p)]); }
      dline(pts, 26, { seed: 140, n: 6 });
      for (const sg of [-1, 1]) dline([[sg * 175, 180], [sg * 200, 205], [sg * 178, 228]], 14, { seed: 150 + sg, n: 3 });
    } else {
      // the scowl: a thick downturned frown with gritted teeth
      const mp = E.shape([[-230, 250, 1], [-120, 186], [0, 172], [120, 186], [230, 250, 1], [120, 222], [0, 214], [-120, 222]], 2);
      E.fill(mp, '#090616');
      E.clipTo(mp, () => {
        E.fill(E.shape([[-220, 240], [-120, 180], [0, 168], [120, 180], [220, 240], [120, 208], [0, 200], [-120, 208]], 1), '#bdb4ea', false);
        for (let i = -3; i <= 3; i++) E.line([[i * 52, 170], [i * 52, 215]], { w: 4, color: '#090616', t0: 3, t1: 3 });
      });
      dline([[-250, 270], [-120, 180], [0, 166], [120, 180], [250, 270]], 40, { seed: 160, n: 8, dryEnd: 0.5 });
      dline([[-90, 270], [0, 258], [90, 270]], 14, { seed: 161, n: 4 });
      // cheek folds
      for (const sg of [-1, 1]) dline([[sg * 200, 80], [sg * 270, 160], [sg * 280, 260]], 18, { seed: 170 + sg, n: 4 });
    }
    E.pop();
    // snort puffs blasting from the nostrils
    const age = T - 1.42;
    if (age >= 0 && age < 0.15) {
      const sn2 = age / 0.15;
      for (const sg of [-1, 1]) {
        const d = 40 + 300 * sn2;
        const cx = FC[0] + sg * (30 + d * 0.75), cy = FC[1] + 110 + d * 0.55;
        for (let k = 0; k < 3; k++) {
          const r = (30 + 16 * k) * (0.7 + sn2 * 0.8) * (1 - 0.4 * sn2);
          E.blob(E.ell(cx + sg * k * 30, cy + k * 18, r, r * 0.8, 9), '#8a82d6', { w: 4, color: ink, pieces: 1 });
        }
        for (let k = 0; k < 3; k++) E.line([[FC[0] + sg * 40, FC[1] + 120 + k * 16], [cx - sg * 30, cy - 20 + k * 22]], { w: 4, color: '#d9d4ff', t0: 6, t1: 20 });
      }
    }
  }

  // light cracking out across the storm body just before it explodes
  const CRK = [];
  for (let i = 0; i < 11; i++) {
    const a = -Math.PI - 0.35 + (i + 0.5) / 11 * (Math.PI + 0.7) + srnd(131, i) * 0.12;
    const pts = [[0, 0]];
    let x = 0, y = 0;
    x = Math.cos(a) * 330; y = Math.sin(a) * 300; pts[0] = [x, y];
    for (let k = 1; k <= 6; k++) { const aa = a + srnd(132, i, k) * 0.55; x += Math.cos(aa) * 70; y += Math.sin(aa) * 60; pts.push([x, y]); }
    CRK.push(pts);
  }
  function lightCracks(st) {
    const u = ss(1.72, 1.98, st.T);
    if (u <= 0) return;
    S.sid = 24000;
    CRK.forEach((pts, i) => {
      const n = Math.max(2, Math.ceil(pts.length * u));
      const P = pts.slice(0, n).map((p) => [FC[0] + p[0], FC[1] + 40 + p[1], 1]);
      const sp = E.spline(E.prep(P, 1.5), false, 4);
      E.brushPoly(sp, { w: 16, color: INK_D, t0: 4, t1: 30, min: 0.1 });
      E.brushPoly(sp, { w: 9, color: '#ffd45a', t0: 4, t1: 30, min: 0.1 });
      E.brushPoly(sp, { w: 3.5, color: '#fffbe6', t0: 4, t1: 30, min: 0.1 });
    });
  }

  // the storm's own ink gust: burst lines out of the grin
  function stormGust(st) {
    const h = clamp(st.happy, 0, 1);
    if (h < 0.2 || st.T >= 1.99) return;
    S.sid = 26000;
    const cx = FC[0], cy = FC[1] + 360;
    for (let i = 0; i < 30; i++) {
      const a = (i / 30) * TAU + srnd(S.draw, i, 3) * 0.1;
      const r0 = 420 + 60 * rnd(S.draw, i, 4), r1 = r0 + 260 + 400 * rnd(S.draw, i, 5);
      E.brushPoly([[cx + Math.cos(a) * r0, cy + Math.sin(a) * r0 * 0.8], [cx + Math.cos(a) * r1, cy + Math.sin(a) * r1 * 0.8]], { w: 10 + 10 * rnd(S.draw, i, 6), color: i % 3 ? INK_D : '#ffe7a6', t0: 8, t1: 120, min: 0.02 });
    }
  }

  // ---------- storm body (dark) / sunny curtains ----------
  function storm(mode, st) {
    const T = st.T;
    const cur = st.curtain;
    const shake = st.shake * 7;
    const face = { ...FACE_LOBE, r: FACE_LOBE.r * (1 + 0.1 * st.puff + 0.06 * clamp(st.happy, 0, 1.2)), y: FACE_LOBE.y + 20 * st.puff };
    const base = T < 1.99 ? [...STORM_CS, face] : STORM_CS;
    const sh = [srnd(S.draw, 51) * shake, srnd(S.draw, 52) * shake];
    const pal = mode === 'dark' ? STORM : SUNCLOUD;
    const rimK = mode === 'dark' ? st.g : 1;
    if (cur <= 0) {
      S.sid = 10000;
      const cs = base.map((c) => ({ ...c, x: c.x + sh[0], y: c.y + sh[1] }));
      drawCloud(cs, { pal, scratch: mode === 'dark', lw: 6, rim: rimK > 0.4 ? [0, -1] : [0, 0], seed: 3 });
      if (T < 1.99) { stormFace(st); lightCracks(st); }
    } else {
      if (mode === 'sun') { sunCurtains(st); return; }
      // fling apart like curtains
      for (const side of [-1, 1]) {
        S.sid = 10000 + (side + 1) * 2000;
        const dx = side * 330 * cur, dy = -30 * cur;
        const stretch = 1 + 0.25 * Math.max(0, 1 - Math.abs(cur - 0.5) * 2) * (st.T < 2.3 ? 1 : 0);
        const cs = base.filter((c) => c.side === side).map((c) => ({ ...c, x: 540 + (c.x - 540) * stretch + dx, y: c.y + dy + (c.y - 400) * 0.08 * cur, r: c.r * (1 - 0.1 * cur) }));
        drawCloud(cs, { pal, scratch: mode === 'dark', lw: mode === 'dark' ? 6 : 4.2, rim: [side, 0], light: [-side * 0.5, -0.9], seed: 4 + side });
        // speed lines trailing the inner edge
        if (st.T < 2.4) {
          const inner = side < 0 ? Math.max(...cs.map((c) => c.x + c.r)) : Math.min(...cs.map((c) => c.x - c.r));
          for (let k = 0; k < 9; k++) {
            const y = 60 + k * 85 + srnd(S.draw, k, side) * 20, L = 120 + 200 * rnd(S.draw, k, 8);
            E.brushPoly([[inner - side * 20, y], [inner + side * L, y + 6]], { w: 6, color: mode === 'dark' ? '#ffe7a6' : '#4f5878', t0: 5, t1: L * 0.7, min: 0.02 });
          }
        }
      }
    }
  }

  // sunny cloud banks, flung open from the centre to frame the sky like curtains
  const CURT = [
    { cs: Sky.cumulus(-20, 660, 420, 380, 25, 5, 0.4), side: -1, ph: 0.3 },
    { cs: Sky.cumulus(-60, 1000, 480, 420, 21, 6, 0.5), side: -1, ph: 0.1 },
    { cs: Sky.cumulus(-30, 1330, 560, 440, 26, 6, 0.4), side: -1, ph: 0.5 },
    { cs: Sky.cumulus(40, 300, 380, 240, 22, 4, 0.3), side: -1, ph: 0.6 },
    { cs: Sky.cumulus(1110, 600, 420, 360, 27, 5, -0.4), side: 1, ph: 0.9 },
    { cs: Sky.cumulus(1140, 940, 480, 420, 23, 6, -0.5), side: 1, ph: 0.4 },
    { cs: Sky.cumulus(1110, 1280, 540, 440, 28, 6, -0.4), side: 1, ph: 0.2 },
    { cs: Sky.cumulus(1040, 240, 380, 220, 24, 4, -0.3), side: 1, ph: 0.8 },
  ];
  const P_HI = { cream: '#fdf6e5', shade: '#c4c6ea', ink: '#55587a' };
  function sunCurtains(st) {
    const cur = st.curtain;
    CURT.forEach((cb, i) => {
      S.sid = 12000 + i * 600;
      const dx = -cb.side * 480 * (1 - cur), dy = -80 * (1 - cur);
      const stretch = st.T < 2.35 ? 1 + 0.3 * (1 - cur) : 1;
      const cs = cb.cs.map((c) => ({ ...c, x: (c.x - 540) * stretch + 540, r: c.r }));
      Sky.drawGroup(cs, { ...P_HI, t: st.T / 3, dx: dx + 6 * Math.sin(st.T * 2 + cb.ph * 6), dy, lw: 3.4 });
      if (st.T < 2.45) {
        const inner = cb.side < 0 ? Math.max(...cs.map((c) => c.x + c.r)) + dx : Math.min(...cs.map((c) => c.x - c.r)) + dx;
        for (let k = 0; k < 7; k++) {
          const y = 200 + k * 140 + srnd(S.draw, k, i) * 30 + (i % 2) * 70, L = 120 + 220 * rnd(S.draw, k, 8);
          E.brushPoly([[inner + cb.side * 30, y], [inner - cb.side * L, y + 4]], { w: 6, color: '#ffffff', t0: L * 0.7, t1: 5, min: 0.02 });
        }
      }
    });
  }

  // cloud sea under the kid
  const SEA = Sky.cumulus(540, 2140, 1700, 520, 31, 9, 0);
  function cloudSea(mode, st) {
    S.sid = 15000;
    if (mode === 'dark') drawCloud(SEA.map((c) => ({ ...c, y: c.y + 6 * Math.sin(st.T * 2 + c.x) })), { pal: { lit: '#2c2768', shade: '#1a1546', ink: INK_D, hatch: '#0e0a2a' }, scratch: true, lw: 5, seed: 9 });
    else Sky.drawGroup(SEA, { cream: '#fff3d0', shade: '#a9bde8', ink: '#3f5779', t: st.T / 3, dx: 0, dy: 0, lw: 3.4 });
  }

  // ---------- rainbow: one brushstroke ----------
  const RB = { cx: 540, cy: 1330, R: 700, a0: 3.8751, a1: 5.4485 };
  const RB_COL = ['#ef3b3b', '#ff8a1f', '#ffd52a', '#4cc94a', '#2f8fe8', '#7a4fd0'];
  const RB_DK = ['#b8233c', '#d9601c', '#e6a51c', '#2f9a48', '#1e64b8', '#54329e'];
  const RB_LT = ['#ff8a8a', '#ffc078', '#fff08a', '#9ef08a', '#8fd0ff', '#b49aff'];
  function rainbow(st) {
    const p = st.rainbow;
    if (p <= 0) return;
    S.sid = 40000;
    const n = 160, poly = [];
    for (let i = 0; i <= n; i++) {
      const u = i / n, a = RB.a0 + (RB.a1 - RB.a0) * u;
      const R = RB.R + 16 * Math.sin(u * 5) + srnd(S.draw, i >> 4, 7) * 1.5;
      poly.push([RB.cx + Math.cos(a) * R, RB.cy + Math.sin(a) * R]);
    }
    const bandW = 34, NB = 6, total = bandW * NB;
    // pressure: heavy, wet start; lifts off at the end
    const pw = (u) => (0.82 + 0.18 * Math.sin(Math.min(1, u / 0.15) * Math.PI / 2)) * (1 - 0.3 * ss(0.7, 1, u));
    const s = E.arclen(poly), L = s[s.length - 1];
    const nrm = poly.map((q, i) => { const a = poly[Math.max(0, i - 1)], b = poly[Math.min(n, i + 1)]; const tx = b[0] - a[0], ty = b[1] - a[1], l = Math.hypot(tx, ty); return [-ty / l, tx / l]; });
    const offPt = (i, o) => { const k = pw(s[i] / L); return [poly[i][0] + nrm[i][0] * o * k, poly[i][1] + nrm[i][1] * o * k]; };
    const iEnd = Math.floor(n * p);
    // solid band fills: each band ends ragged, at its own point, before the dry end
    for (let b = 0; b < NB; b++) {
      const o0 = -total / 2 + b * bandW - 1, o1 = o0 + bandW + 2;
      const stop = Math.min(iEnd, Math.floor(n * (0.8 + 0.08 * rnd(44, b))));
      if (stop < 2) continue;
      const A = [], B = [];
      for (let i = 0; i <= stop; i++) { A.push(offPt(i, o0)); B.push(offPt(i, o1)); }
      ctx.beginPath(); ctx.moveTo(A[0][0], A[0][1]);
      for (const q of A) ctx.lineTo(q[0], q[1]);
      for (let i = B.length - 1; i >= 0; i--) ctx.lineTo(B[i][0], B[i][1]);
      ctx.closePath(); ctx.fillStyle = RB_COL[b]; ctx.fill();
    }
    // wet blob at the start (brush loaded)
    const st0 = poly[0];
    // bristle streaks over the full stroke, drying out to a scratchy end
    const sub = poly.slice(0, iEnd + 1);
    if (sub.length > 2) {
      const NBR = 48;
      dryBrush(sub.map((q, i) => q), {
        w: total * 1.02, n: NBR, seed: 900, grain: 110, dry: 0.0, dryEnd: 0.9, endLen: 0.3, t0: 0.02, t1: 0.02, edgeDry: 0.4, converge: false, ragged: 0.06,
        bw: total / NBR * 1.7,
        colorFn: (j) => { const b = Math.min(NB - 1, Math.floor(j / NBR * NB)); const k = rnd(901, j); return k < 0.33 ? RB_DK[b] : k < 0.66 ? RB_LT[b] : RB_COL[b]; },
      });
      // pressure width variation is baked into the fill; re-apply to streaks by scaling
    }
    // leading brush head while painting
    if (p < 1) {
      const q = poly[iEnd], nn = nrm[iEnd];
      for (let b = 0; b < NB; b++) {
        const o = -total / 2 + (b + 0.5) * bandW;
        E.fill(E.shape(E.ell(q[0] + nn[0] * o, q[1] + nn[1] * o, bandW * 0.8, bandW * 0.6, 7), 1.5), RB_COL[b], false);
      }
      // a few flicked droplets
      for (let k = 0; k < 6; k++) {
        const o = srnd(S.draw, k, 1) * total * 0.6;
        const dd = 30 + 60 * rnd(S.draw, k, 2);
        E.fill(E.shape(E.ell(q[0] + nn[0] * o + 0.7 * dd, q[1] + nn[1] * o - 0.3 * dd, 5, 4, 6), 1), RB_COL[Math.floor(rnd(S.draw, k, 3) * 6)], false);
      }
    }
  }

  // ---------- petals + confetti ----------
  const PARTS = [];
  for (let i = 0; i < 170; i++) {
    const burst = rnd(101, i) < 0.6;
    const a = rnd(102, i) * TAU;
    const sp = 700 + 1900 * rnd(103, i);
    const kind = rnd(104, i) < 0.45 ? 'petal' : 'conf';
    const big = rnd(110, i) < 0.06;
    PARTS.push({
      burst, kind, big,
      x0: burst ? FC[0] + srnd(105, i) * 80 : rnd(105, i) * W, y0: burst ? FC[1] + srnd(106, i) * 60 : -60 - rnd(106, i) * 900,
      vx: burst ? Math.cos(a) * sp : srnd(107, i) * 80, vy: burst ? Math.sin(a) * sp * 0.8 - 200 : 0,
      fall: 260 + 260 * rnd(108, i), t0: rnd(109, i) * (burst ? 0.06 : 0.3),
      sz: (kind === 'petal' ? 15 + 16 * rnd(111, i) : 9 + 8 * rnd(111, i)) * (big ? 2.8 : 1),
      col: Math.floor(rnd(112, i) * 6), spin: srnd(113, i) * 8, flip: 6 + 8 * rnd(114, i), ph: rnd(115, i) * TAU,
    });
  }
  const PET = [['#ff9fbf', '#e0668f'], ['#fffaf0', '#cbc7e6'], ['#ffd23a', '#e09a2a'], ['#ffb3cf', '#e57aa0'], ['#ffffff', '#c8c4ea'], ['#ffc4dc', '#e98ab0']];
  const CONF = [['#ff4f5e', '#b8233c'], ['#ffcf2e', '#d08a1c'], ['#2fa8ff', '#1e64b8'], ['#5fd06a', '#2f9a48'], ['#ff8fd0', '#c4569a'], ['#ffffff', '#b9c1e6']];
  function particles(st, front) {
    if (st.party < 0) return;
    PARTS.forEach((P, i) => {
      if (P.big !== front) return;
      const a = st.party - P.t0;
      if (a < 0) return;
      S.sid = 50000 + i * 10;
      const k = 3.2;
      const e = (1 - Math.exp(-k * a)) / k;
      const x = P.x0 + P.vx * e + 40 * Math.sin(P.ph + a * 4);
      const y = P.y0 + P.vy * e + P.fall * a + (P.burst ? 0 : 1100 * a * 0.0);
      if (y > H + 80 || x < -80 || x > W + 80) return;
      const rot = P.ph + P.spin * a, fl = Math.cos(P.ph + P.flip * a);
      E.push(); E.translate(x, y); E.rotate(rot); E.scale(1, Math.max(0.15, Math.abs(fl)));
      const [c, cS] = (P.kind === 'petal' ? PET : CONF)[P.col];
      const col = fl < 0 ? cS : c;
      if (P.kind === 'petal') {
        const z = P.sz;
        E.blob([[0, -z, 1], [z * 0.55, -z * 0.3], [z * 0.45, z * 0.5], [0, z], [-z * 0.45, z * 0.5], [-z * 0.55, -z * 0.3]], col, { w: P.big ? 4 : 2.2, color: INK_S, pieces: 1, boil: 0.8 });
      } else {
        const z = P.sz;
        const poly = E.shape([[-z * 0.5, -z, 1], [z * 0.5, -z, 1], [z * 0.5, z, 1], [-z * 0.5, z, 1]], 0.6);
        E.fill(poly, col, false);
        if (P.big) E.outline(poly, { w: 3, color: INK_S, pieces: 1 });
      }
      E.pop();
    });
  }

  // ---------- the cloud birds bringing back the scarf (tiny, far away; sets up step 4) ----------
  function scarfBirds(st) {
    const a = st.T - 2.3;
    if (a < 0) return;
    S.sid = 60000;
    const k = 0.8 + a * 0.9;
    const cx = FC[0] + 230 + a * 400, cy = FC[1] - 110 - a * 110;
    // the red scarf, carried in the beaks
    const spine = [];
    for (let i = 0; i <= 12; i++) spine.push([cx - i * 13 * k, cy + 26 * k + i * 4 * k + 9 * k * Math.sin(i * 0.8 - st.T * 16)]);
    const P = E.spline(spine, false, 3);
    E.brushPoly(P, { w: 20 * k, color: INK_S, t0: 4, t1: 10, min: 0.4, press: 0 });
    E.brushPoly(P, { w: 13 * k, color: '#e8452f', t0: 3, t1: 8, min: 0.4, press: 0 });
    for (let j = 0; j < 4; j++) {
      const e = spine[12];
      E.brushPoly([[e[0], e[1] + (j - 1.5) * 4 * k], [e[0] - 14 * k, e[1] + (j - 1.5) * 6 * k + 6 * k]], { w: 3.5 * k, color: '#e8452f', t0: 2, t1: 4, min: 0.4 });
    }
    // cloud birds: white puffs with flapping wings
    for (let q = 0; q < 4; q++) {
      const bx = cx + (q === 0 ? 6 : -50 - q * 46) * k, by = cy + (q === 0 ? 8 : -30 + (q % 2) * 26) * k;
      const fl = Math.sin(st.T * 22 + q * 1.9);
      E.blob(E.ell(bx, by, 17 * k, 11 * k, 8, -0.15), '#fffaf0', { w: 3, color: INK_S, pieces: 1, boil: 0.6 });
      for (const sg of [-1, 1]) {
        const wing = [[bx - 4 * k, by - 4 * k], [bx + sg * 4 * k, by - (14 + 12 * fl) * k], [bx + sg * 18 * k, by - (20 + 16 * fl) * k, 1], [bx + sg * 10 * k, by - 6 * k]];
        E.blob(wing, '#fffaf0', { w: 2.6, color: INK_S, pieces: 1, boil: 0.5 });
      }
      E.fill(E.shape(E.ell(bx + 9 * k, by - 2 * k, 2.2 * k, 2.2 * k, 5), 0.3), INK_S, false);
    }
  }

  // ---------- laugh burst lines (from the kid's mouth) ----------
  function mouthBurst(st, M, mode) {
    const T = st.T;
    if (T > 0.75) return;
    S.sid = 70000;
    const u = eOut(T / 0.75);
    for (let i = 0; i < 26; i++) {
      const a = (i / 26) * TAU + srnd(S.draw, i, 1) * 0.12;
      const r0 = 70 + 1000 * u * (0.7 + 0.3 * rnd(i, 2)), L = (160 + 260 * rnd(S.draw, i, 3)) * (1 - 0.6 * u);
      E.brushPoly([[M[0] + Math.cos(a) * r0, M[1] + Math.sin(a) * r0], [M[0] + Math.cos(a) * (r0 + L), M[1] + Math.sin(a) * (r0 + L)]],
        { w: 8 + 10 * rnd(i, 4), color: i % 3 === 0 ? '#ffc23a' : '#fff0c4', t0: 10, t1: L * 0.8, min: 0.02 });
    }
  }
  // a burst of breath right at the lips: the laugh leaving the mouth
  function lipPuff(st, K) {
    if (st.T < 0.06) return;
    S.sid = 72000;
    const fl = Math.hypot(...K.fwd);
    const fx = K.fwd[0] / fl, fy = K.fwd[1] / fl;
    const cx = K.mouth[0] + fx * 34, cy = K.mouth[1] + fy * 34;
    const pul = 0.85 + 0.25 * st.laughB;
    const pts = [];
    const n = 12;
    for (let i = 0; i < n; i++) {
      const a = i / n * TAU;
      const r = (i % 2 ? 26 : 46) * pul * (0.85 + 0.3 * rnd(S.draw, i));
      // elongated along the facing direction
      const lx = Math.cos(a) * r * 1.35, ly = Math.sin(a) * r * 0.85;
      pts.push([cx + lx * fx - ly * fy, cy + lx * fy + ly * fx, i % 2 ? 0 : 1]);
    }
    E.blob(pts, '#fff6dc', { w: 3.4, color: RIB.ink, pieces: 2 });
    E.blob(E.ell(cx + fx * 6, cy + fy * 6, 16 * pul, 11 * pul, 7, Math.atan2(fy, fx)), '#ffd45a', { ink: false });
  }

  // smear arcs on the head throw
  function headSmear(st, K) {
    if (st.T < 0.05 || st.T > 0.2) return;
    S.sid = 71000;
    const hx = K.head[0], hy = K.head[1];
    for (let i = 0; i < 4; i++) {
      const r = 150 + i * 30, a0 = -2.4 + i * 0.05, a1 = a0 + 0.9;
      const pts = []; for (let k = 0; k <= 8; k++) { const a = a0 + (a1 - a0) * k / 8; pts.push([hx + Math.cos(a) * r, hy + Math.sin(a) * r]); }
      E.brushPoly(E.spline(pts, false, 4), { w: 7, color: '#fff0c4', t0: 60, t1: 10, min: 0.02 });
    }
  }

  // ---------- one complete scene in one palette ----------
  function scene(mode, st, G, pieces, K) {
    Kid.setMode(mode);
    sky(mode, st);
    if (mode === 'sun') sunburst(st);
    if (mode === 'dark') rain(st, G);
    cloudSea(mode, st);
    // the far end of the vortex wraps around behind the storm
    const SB = 0.56;
    pieces.filter((p) => p.s > SB && RIBS[p.r][1] > 0.5).forEach((p) => drawPiece(p, 0, mode));
    storm(mode, st);
    if (mode === 'dark') stormGust(st);
    if (mode === 'sun') { rainbow(st); scarfBirds(st); }
    particles(st, false);
    pieces.filter((p) => p.s > 0.12 && (p.s <= SB || RIBS[p.r][1] < 0.5)).forEach((p) => drawPiece(p, 0, mode));
    mouthBurst(st, K.mouth, mode);
    headSmear(st, K);
    Kid.draw(kidParams(st));
    pieces.filter((p) => p.s <= 0.12).forEach((p) => drawPiece(p, 0, mode));
    gustLines(G, st, mode);
    particles(st, true);
  }

  // ---------- frame ----------
  window.FRAMES = 72;
  window.renderFrame = (f) => {
    const d = Math.floor(f / 2);
    const T = (2 * d) / 24;
    S.draw = d;
    window.__T = T;
    S.M = [1, 0, 0, 1, 0, 0];
    const st = state(T);
    const K = Kid.pose(kidParams(st));
    const M = [K.mouth[0] + K.fwd[0] * 0.05, K.mouth[1] + K.fwd[1] * 0.05];
    const G = spiralGeom(st, M, K.fwd);
    if (window.DEBUG) console.log(JSON.stringify({M, fwd: K.fwd, r0: G.ribs[0] && G.ribs[0].filter((_, i) => i % 20 === 0).map((p) => [Math.round(p.x), Math.round(p.y), +p.s.toFixed(2)])}));
    const pieces = spiralPieces(G);
    // after the burst the kid keeps laughing: fresh curling ribbons (the film's laugh motif)
    if (T > 2.2) {
      const fl = Math.hypot(...K.fwd), f0 = Math.atan2(K.fwd[1], K.fwd[0]);
      const curls = [[2.2, -0.25, 620, 1, 0], [2.45, 0.35, 480, -1, 1.7]];
      const ribs = [];
      curls.forEach(([t0, da, L, dir, ph], ci) => {
        const g = eOut((T - t0) / 0.6), tail = ss(0.45, 1.0, (T - t0) / 1.1) * 0.55;
        if (g <= 0.02) { ribs.push(null); return; }
        const N = 140, pts = [];
        let x = M[0], y = M[1], phi = f0 + da;
        for (let i = 0; i <= N; i++) {
          const u = i / N;
          if (u > g) break;
          const w = 70 * Math.sin(Math.PI * Math.min(1, u / 0.98)) ** 0.7 * (0.35 + 0.65 * u) + 6;
          if (u >= tail) pts.push({ x, y, w: w * Math.min(1, (u - tail) / 0.06 + 0.05) * Math.min(1, (g - u) / 0.05 + 0.05), face: Math.cos(u * 9 + ph + T * 6) > -0.5, s: 0.13 + 0.3 * u });
          phi += dir * (0.2 * Math.sin(u * 5 + ph) + 9.5 * u ** 4) / N * 2.2;
          x += Math.cos(phi) * L / N; y += Math.sin(phi) * L / N;
        }
        ribs.push(pts.length > 4 ? pts : null);
      });
      spiralPieces({ ribs }).forEach((p) => pieces.push(p));
      pieces.sort((p, q) => q.s - p.s);
    }

    const z = st.zoom, cam = [W / 2 * (1 - z) + st.cam[0], H / 2 * (1 - z) + st.cam[1]];
    const setCam = () => ctx.setTransform(z, 0, 0, z, cam[0], cam[1]);
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    setCam();
    if (st.wipe <= 0) scene('dark', st, G, pieces, K);
    else if (st.wipe < 1700) {
      scene('dark', st, G, pieces, K);
      ctx.save();
      ctx.beginPath(); ctx.arc(FC[0], FC[1], st.wipe, 0, TAU); ctx.clip();
      scene('sun', st, G, pieces, K);
      ctx.restore();
      // shockwave ring: gold paint edged with ink
      S.sid = 80000;
      const ring = []; for (let i = 0; i <= 90; i++) { const a = i / 90 * TAU; ring.push([FC[0] + Math.cos(a) * st.wipe, FC[1] + Math.sin(a) * st.wipe]); }
      E.brushPoly(ring, { w: 64, color: INK_D, t0: 1, t1: 1, min: 1, press: 0.35 });
      E.brushPoly(ring, { w: 48, color: '#ffc23a', t0: 1, t1: 1, min: 1, press: 0.3 });
      dryBrush(ring, { w: 56, n: 9, color: '#ffe48a', dry: 0.35, dryEnd: 0, seed: 5, grain: 60, converge: false, edgeDry: 0.6 });
      E.brushPoly(ring, { w: 14, color: '#fffbea', t0: 1, t1: 1, min: 1, press: 0.5 });
    } else scene('sun', st, G, pieces, K);

    // ---- warm glow where the spiral passes ----
    gA.setTransform(1, 0, 0, 1, 0, 0);
    gA.clearRect(0, 0, glowA.width, glowA.height);
    gA.setTransform(z * GS, 0, 0, z * GS, cam[0] * GS, cam[1] * GS);
    gA.fillStyle = '#fff';
    glowSpiral(pieces, st);
    // the mouth itself is a light source
    gA.beginPath(); gA.arc(M[0], M[1], 110 + 40 * st.laughB, 0, TAU); gA.fill();
    if (st.sun > 0 && st.wipe > 0) { gA.beginPath(); gA.arc(FC[0], FC[1] - 20, 260 * st.sun, 0, TAU); gA.fill(); }
    gB.setTransform(1, 0, 0, 1, 0, 0);
    gB.globalCompositeOperation = 'source-over';
    gB.clearRect(0, 0, glowB.width, glowB.height);
    gB.filter = 'blur(14px)';
    gB.drawImage(glowA, 0, 0);
    gB.filter = 'none';
    const dark = st.wipe < 1600;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    // soft warm bloom
    tc.setTransform(1, 0, 0, 1, 0, 0);
    tc.globalCompositeOperation = 'source-over';
    tc.clearRect(0, 0, W, H);
    tc.drawImage(glowB, 0, 0, W, H);
    tc.globalCompositeOperation = 'source-in';
    tc.fillStyle = '#ffb53a'; tc.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'screen';
    ctx.globalAlpha = dark ? 0.42 : 0.22;
    ctx.drawImage(tmp, 0, 0);
    // glowing paper grain inside the glow
    tc.globalCompositeOperation = 'source-over';
    tc.clearRect(0, 0, W, H);
    tc.drawImage(glowB, 0, 0, W, H);
    tc.globalCompositeOperation = 'source-in';
    tc.drawImage(warm, 0, 0);
    ctx.globalCompositeOperation = 'screen';
    ctx.globalAlpha = dark ? 0.75 : 0.35;
    ctx.drawImage(tmp, 0, 0);

    // ---- the burst: one impact drawing (light rays + ink silhouettes), then a fading flash ----
    const impact = T >= 1.99 && T < 2.04;
    if (impact) {
      ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
      setCam();
      ctx.fillStyle = '#fff8e0'; ctx.fillRect(-100, -100, W + 200, H + 200);
      ctx.fillStyle = '#ffd04a';
      for (let i = 0; i < 28; i++) {
        const a0 = i / 28 * TAU + 0.05, a1 = a0 + TAU / 28 * 0.55;
        ctx.beginPath(); ctx.moveTo(FC[0], FC[1]);
        ctx.lineTo(FC[0] + Math.cos(a0) * 3000, FC[1] + Math.sin(a0) * 3000);
        ctx.lineTo(FC[0] + Math.cos(a1) * 3000, FC[1] + Math.sin(a1) * 3000);
        ctx.closePath(); ctx.fill();
      }
      E.fill(E.shape(E.ell(FC[0], FC[1], 330, 330, 14), 4), '#ffffff', false);
      // ink silhouettes: the storm bursting apart + the kid
      tc.setTransform(1, 0, 0, 1, 0, 0); tc.globalCompositeOperation = 'source-over'; tc.clearRect(0, 0, W, H);
      tc.setTransform(z, 0, 0, z, cam[0], cam[1]);
      E.S.ctx = tc;
      for (const side of [-1, 1]) {
        STORM_CS.filter((c) => c.side === side).forEach((c) => {
          const cc = { ...c, x: c.x + side * 120, y: c.y - 30 };
          E.fill(circPoly(cc), '#000', false);
        });
      }
      Kid.draw(kidParams(st));
      E.S.ctx = ctx;
      tc.setTransform(1, 0, 0, 1, 0, 0);
      tc.globalCompositeOperation = 'source-in';
      tc.fillStyle = '#1a0d24'; tc.fillRect(0, 0, W, H);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(tmp, 0, 0);
      // the split between the storm halves: a blazing crack
      setCam();
      S.sid = 85000;
      for (let i = 0; i < 44; i++) {
        const a = i / 44 * TAU + srnd(S.draw, i) * 0.05, r0 = 360 + 160 * rnd(i, 3), r1 = r0 + 400 + 1100 * rnd(i, 4);
        E.brushPoly([[FC[0] + Math.cos(a) * r0, FC[1] + Math.sin(a) * r0], [FC[0] + Math.cos(a) * r1, FC[1] + Math.sin(a) * r1]], { w: 10 + 18 * rnd(i, 5), color: i % 3 ? '#ffffff' : '#ffb020', t0: 10, t1: 300, min: 0.02 });
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
    } else if (st.flash > 0) {
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 0.45 * st.flash;
      const g = ctx.createRadialGradient(FC[0], FC[1], 50, FC[0], FC[1], 1500);
      g.addColorStop(0, '#fffdf2'); g.addColorStop(0.5, '#fff1b8'); g.addColorStop(1, 'rgba(255,211,106,0)');
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      ctx.globalAlpha = 1;
    }
    if (window.DEBUG) { ctx.setTransform(z, 0, 0, z, cam[0], cam[1]); ctx.fillStyle = "#f0f"; ctx.beginPath(); ctx.arc(M[0], M[1], 12, 0, TAU); ctx.fill(); ctx.fillStyle = "#0f0"; ctx.beginPath(); ctx.arc(K.head[0], K.head[1], 12, 0, TAU); ctx.fill(); ctx.setTransform(1, 0, 0, 1, 0, 0); }
    // ---- paper ----
    ctx.globalCompositeOperation = 'multiply';
    ctx.globalAlpha = 0.16;
    ctx.drawImage(paper, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = 1;
  };
})();
