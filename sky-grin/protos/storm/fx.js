// Effects for THE STORM: paper, rain, speed lines, the ink bolt, the paper cracks, glows.
'use strict';

const FX = (() => {
  const { S, rnd, srnd, noise1 } = E;
  const TAU = Math.PI * 2;
  const W = 1080, H = 1920;
  const INK = Storm.INK;
  const PAPER = '#f2ede2';

  // ---------- paper (static grain + fibres, made once) ----------
  const paper = document.createElement('canvas');
  paper.width = W; paper.height = H;
  (() => {
    const p = paper.getContext('2d');
    const img = p.createImageData(W, H);
    let s = 4242;
    const r = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    for (let i = 0; i < W * H; i++) {
      const v = 196 + r() * 59;
      img.data[i * 4] = v; img.data[i * 4 + 1] = v * 0.985; img.data[i * 4 + 2] = v * 0.95; img.data[i * 4 + 3] = 255;
    }
    p.putImageData(img, 0, 0);
    p.globalAlpha = 0.06;
    for (let i = 0; i < 300; i++) {
      p.fillStyle = r() < 0.5 ? '#7a6a50' : '#ffffff';
      p.beginPath(); p.ellipse(r() * W, r() * H, 20 + r() * 120, 10 + r() * 60, r() * 3, 0, 7); p.fill();
    }
    // fibres
    p.globalAlpha = 0.12; p.strokeStyle = '#8a7a64'; p.lineWidth = 0.8;
    for (let i = 0; i < 1400; i++) {
      const x = r() * W, y = r() * H, a = r() * TAU, l = 6 + r() * 18;
      p.beginPath(); p.moveTo(x, y); p.quadraticCurveTo(x + Math.cos(a + 0.5) * l * 0.5, y + Math.sin(a + 0.5) * l * 0.5, x + Math.cos(a) * l, y + Math.sin(a) * l); p.stroke();
    }
  })();
  // light tooth: specks of paper showing through heavy ink
  const tooth = document.createElement('canvas');
  tooth.width = W; tooth.height = H;
  (() => {
    const p = tooth.getContext('2d');
    let s = 977;
    const r = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    p.fillStyle = '#ffffff';
    for (let i = 0; i < 26000; i++) { const x = r() * W, y = r() * H; p.globalAlpha = 0.2 + 0.5 * r(); p.fillRect(x, y, 1 + r() * 1.6, 1 + r() * 1.2); }
  })();

  function paperPass(ctx, k = 1) {
    ctx.save();
    ctx.globalCompositeOperation = 'multiply'; ctx.globalAlpha = 0.22 * k; ctx.drawImage(paper, 0, 0);
    ctx.globalCompositeOperation = 'screen'; ctx.globalAlpha = 0.1 * k; ctx.drawImage(tooth, 0, 0);
    ctx.restore();
  }

  function sky(ctx, flash) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, Storm.mix('#24223a', '#d8d6e6', flash));
    g.addColorStop(0.5, Storm.mix('#3a3854', '#cfcde0', flash));
    g.addColorStop(0.78, Storm.mix('#2f2d46', '#b9b6cf', flash));
    g.addColorStop(1, Storm.mix('#17162a', '#9895b2', flash));
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  }

  function vignette(ctx, k = 1) {
    ctx.save();
    const g = ctx.createRadialGradient(W / 2, H * 0.55, H * 0.28, W / 2, H * 0.55, H * 0.75);
    g.addColorStop(0, 'rgba(0,0,0,0)');
    g.addColorStop(1, `rgba(6,5,14,${0.55 * k})`);
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  // ---------- rain ----------
  // each drop has a fixed home; while falling it's re-scattered every drawing (motion),
  // when frozen it holds its last position and becomes a short hanging dash.
  const DROPS = [];
  for (let i = 0; i < 170; i++) DROPS.push({ i, z: rnd(61, i) });
  const RA = 0.36;                       // slant: leaning right toward the bottom
  function rain(ctx, d, frozen, front, k = 1) {
    const dd = frozen ? frozen : d;      // frozen => positions from the freeze drawing
    S.sid = front ? 500000 : 510000;
    for (const dr of DROPS) {
      const near = dr.z > 0.7;
      if (near !== front) continue;
      const x = rnd(62, dr.i, dd) * (W + 300) - 150;
      const y = rnd(63, dr.i, dd) * (H + 200) - 100;
      if (!near && y < Storm.jawY(x) - 140) continue;        // far rain hangs below the cloud base
      const len = frozen ? (16 + 30 * dr.z) : (90 + 230 * dr.z) * k;
      const w = (near ? 4.5 + 4 * dr.z : 1.8 + 2.2 * dr.z);
      const dx = Math.sin(RA) * len, dy = Math.cos(RA) * len;
      const pale = rnd(64, dr.i) < 0.45;
      const col = pale ? (near ? '#d9d7e8' : 'rgba(200,198,224,0.55)') : (near ? INK : 'rgba(11,10,18,0.7)');
      E.brushPoly([[x - dx / 2, y - dy / 2], [x, y], [x + dx / 2, y + dy / 2]],
        { w, t0: len * 0.3, t1: len * 0.6, min: 0.1, color: col, press: 0.3, dry: frozen ? 0.4 : 1.2 });
      if (frozen && near && !pale) {
        // a hanging bead at the head of the dash
        ctx.fillStyle = '#d9d7e8';
        ctx.beginPath(); ctx.ellipse(x + dx / 2 + 1, y + dy / 2 + 1, w * 0.45, w * 0.6, -RA, 0, TAU); ctx.fill();
      }
    }
  }

  // ---------- speed lines ----------
  // long vertical dry strokes streaming past the falling kid (camera tracks the fall)
  function speedLines(ctx, d, kx, ky, k) {
    if (k <= 0) return;
    S.sid = 520000;
    for (let i = 0; i < 46; i++) {
      const near = i < 18;
      const x = near ? kx + srnd(71, i, d) * 300 : rnd(72, i, d) * W;
      const y0 = near ? ky - 260 - rnd(73, i, d) * 900 : rnd(74, i, d) * H - 300;
      const len = (near ? 380 + 600 * rnd(75, i, d) : 240 + 420 * rnd(75, i, d)) * k;
      const pale = rnd(76, i, d) < 0.5;
      const w = near ? 5 + 7 * rnd(77, i, d) : 2.5 + 4 * rnd(77, i, d);
      E.brushPoly([[x, y0 + len], [x + srnd(78, i, d) * 6, y0 + len / 2], [x, y0]],
        { w, t0: 30, t1: len * 0.7, min: 0.02, color: pale ? 'rgba(225,223,240,0.8)' : INK, dry: 1.3, press: 0.4 });
    }
  }

  // ---------- the bolt / the paper fracture ----------
  // one jagged line top to bottom; the bolt is the part below the cloud.
  const MAIN = (() => {
    const pts = [];
    const key = [[600, -20], [560, 330], [470, 700], [410, 960], [300, 1300], [250, 1560], [140, 1940]];
    let id = 0;
    for (let k = 0; k < key.length - 1; k++) {
      const [x0, y0] = key[k], [x1, y1] = key[k + 1];
      const n = 4 + Math.floor(rnd(80, k) * 3);
      for (let j = 0; j < n; j++) {
        const u = j / n;
        const jx = j === 0 ? 0 : srnd(81, k, j) * 46;
        pts.push([x0 + (x1 - x0) * u + jx, y0 + (y1 - y0) * u + srnd(82, k, j) * 14, 1]);
        id++;
      }
    }
    pts.push([...key[key.length - 1], 1]);
    return pts;
  })();
  const BOLT_START = MAIN.findIndex((p) => p[1] > 930);

  function jag(x, y, ang, len, seed, step = 46) {
    const pts = [[x, y]];
    let a = ang, l = 0, i = 0;
    while (l < len) {
      const s = step * (0.6 + 0.8 * rnd(seed, i, 1));
      a += srnd(seed, i, 2) * 0.55;
      a = ang + Math.max(-0.6, Math.min(0.6, a - ang));
      x += Math.cos(a) * s; y += Math.sin(a) * s; l += s; i++;
      pts.push([x, y, 1]);
    }
    return pts;
  }
  // branching fracture network across the whole sheet
  const CRACKS = (() => {
    const out = [];
    const grow = (pts, w, depth, seed) => {
      out.push({ pts, w, depth });
      if (depth >= 3) return;
      const nb = depth === 0 ? 0 : 1 + Math.floor(rnd(seed, 3) * 2);
      for (let b = 0; b < nb; b++) {
        const k = 1 + Math.floor(rnd(seed, b, 4) * (pts.length - 2));
        const p = pts[k], q = pts[Math.min(pts.length - 1, k + 1)];
        const base = Math.atan2(q[1] - p[1], q[0] - p[0]);
        const ang = base + (rnd(seed, b, 5) < 0.5 ? -1 : 1) * (0.5 + 0.5 * rnd(seed, b, 6));
        const len = (260 - depth * 60) * (0.6 + 0.8 * rnd(seed, b, 7));
        grow(jag(p[0], p[1], ang, len, seed * 7 + b, 30 - depth * 6), w * 0.55, depth + 1, seed * 13 + b + 1);
      }
    };
    // primary fractures shooting from the main split out to the frame edges
    const NP = 13;
    for (let i = 0; i < NP; i++) {
      const k = 2 + Math.floor((i + 0.5) / NP * (MAIN.length - 4));
      const p = MAIN[k];
      const side = i % 2 ? 1 : -1;
      const ang = (side > 0 ? 0 : Math.PI) + side * (0.15 + 0.7 * rnd(90, i)) * (rnd(91, i) < 0.5 ? -1 : 1);
      const len = 380 + 760 * rnd(92, i);
      grow(jag(p[0], p[1], ang, len, 100 + i), 7 + 4 * rnd(93, i), 1, 200 + i);
    }
    return out;
  })();

  function strokeCrack(pts, w, color, dx = 0, dy = 0, fade = 1) {
    const P = pts.map((p) => [p[0] + dx + srnd(S.draw, p[0], p[1]) * 0.8, p[1] + dy + srnd(S.draw, p[1], p[0]) * 0.8]);
    E.brushPoly(P, { w, t0: 4, t1: Math.min(300, w * 40), min: 0.05, color, press: 0.5, dry: 0 });
  }

  // the ink bolt itself (flash drawing)
  function bolt(ctx, k = 1, white = false) {
    S.sid = 530000;
    const P = MAIN.slice(Math.max(0, BOLT_START - 1));
    const body = white ? '#ffffff' : INK;
    E.brushPoly(P.map((p) => [p[0], p[1]]), { w: 46 * k, t0: 40, t1: 500, min: 0.06, color: body, press: 0.6, dry: white ? 0 : 0.9 });
    // forks
    for (let f = 0; f < 5; f++) {
      const i = BOLT_START + 2 + f * 4;
      if (i >= MAIN.length - 1) break;
      const p = MAIN[i];
      const side = f % 2 ? 1 : -1;
      const fp = jag(p[0], p[1], Math.PI / 2 + side * (0.6 + 0.3 * rnd(95, f)), 160 + 160 * rnd(96, f), 300 + f, 40);
      E.brushPoly(fp.map((q) => [q[0], q[1]]), { w: 20 * k, t0: 10, t1: 200, min: 0.05, color: body, press: 0.6, dry: white ? 0 : 1 });
    }
  }

  // white fractures: the paper splitting. a = opacity (fades), spread = 0..1 growth
  function cracks(ctx, a, spread, split) {
    if (a <= 0) return;
    ctx.save();
    ctx.globalAlpha = a;
    S.sid = 540000;
    // primaries and branches: dark lip on one side, raw paper inside
    for (const c of CRACKS) {
      const n = Math.max(2, Math.ceil(c.pts.length * Math.min(1, spread * (1.6 - c.depth * 0.25))));
      const pts = c.pts.slice(0, n);
      if (pts.length < 2) continue;
      strokeCrack(pts, c.w * 1.25, 'rgba(5,4,10,0.85)', 2.5, 3);
      strokeCrack(pts, c.w, PAPER);
    }
    // the main split: a torn gap with fibres
    const P = MAIN.map((p) => [p[0], p[1]]);
    const gw = 10 + 26 * split;
    E.brushPoly(P.map((p) => [p[0] + 4, p[1] + 4]), { w: gw + 8, t0: 60, t1: 60, min: 0.3, color: 'rgba(5,4,10,0.9)', dry: 0 });
    E.brushPoly(P, { w: gw, t0: 60, t1: 60, min: 0.3, color: PAPER, dry: 0, press: 0.6 });
    // fibres poking out of the torn edges
    ctx.strokeStyle = PAPER; ctx.lineWidth = 1.3;
    for (let i = 0; i < P.length - 1; i++) {
      const [x0, y0] = P[i], [x1, y1] = P[i + 1];
      const L = Math.hypot(x1 - x0, y1 - y0), nx = -(y1 - y0) / L, ny = (x1 - x0) / L;
      for (let j = 0; j < 7; j++) {
        const u = rnd(97, i, j), side = rnd(98, i, j) < 0.5 ? -1 : 1;
        const x = x0 + (x1 - x0) * u + nx * side * gw * 0.45, y = y0 + (y1 - y0) * u + ny * side * gw * 0.45;
        const l = 5 + 12 * rnd(99, i, j);
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + nx * side * l + srnd(S.draw, i, j) * 4, y + ny * side * l + srnd(S.draw, j, i) * 4); ctx.stroke();
      }
    }
    ctx.restore();
  }
  // polygon of the sheet to the right of the main split (for displacement)
  const RIGHT = [...MAIN.map((p) => [p[0], p[1]]), [W + 50, H + 50], [W + 50, -50]];

  // eye glow and the "pop" when the eyes open
  function eyeGlow(ctx, pts, k, pop) {
    if (k <= 0) return;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    for (const [x, y, r] of pts) {
      const g = ctx.createRadialGradient(x, y, r * 0.2, x, y, r * 3.2);
      g.addColorStop(0, `rgba(90,190,255,${0.45 * k})`);
      g.addColorStop(0.4, `rgba(40,120,230,${0.18 * k})`);
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g; ctx.fillRect(x - r * 3.3, y - r * 3.3, r * 6.6, r * 6.6);
    }
    ctx.restore();
    if (pop > 0) {
      S.sid = 550000;
      const [cx, cy] = [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2];
      for (let i = 0; i < 14; i++) {
        const a = i / 14 * TAU + srnd(i, 4) * 0.15;
        const r0 = 150 + 30 * rnd(i, 5) + 50 * (1 - pop), r1 = r0 + (40 + 50 * rnd(i, 6)) * pop;
        E.brushPoly([[cx + Math.cos(a) * r0, cy + Math.sin(a) * r0], [cx + Math.cos(a) * r1, cy + Math.sin(a) * r1]],
          { w: 7, t0: 6, t1: 30, min: 0.1, color: i % 2 ? '#bfe9ff' : '#ffffff', dry: 0.6 });
      }
    }
  }

  return { paperPass, sky, vignette, rain, speedLines, bolt, cracks, RIGHT, eyeGlow, PAPER };
})();
