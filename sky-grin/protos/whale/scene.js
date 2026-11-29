// GUST: the cloud whale breach.
'use strict';

const Scene = (() => {
  const { S, rnd, srnd, noise1 } = E;
  const TAU = Math.PI * 2;
  const W = 1080, H = 1920;
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, k) => a + (b - a) * k;
  const ease = (t) => t * t * (3 - 2 * t);
  const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const mix = (a, b, k) => { const A = hex(a), B = hex(b); return '#' + A.map((v, i) => Math.round(lerp(v, B[i], k)).toString(16).padStart(2, '0')).join(''); };

  // ---------- palette ----------
  const CREAM = '#fdf6e5', SHADE = '#bfc0e8', INK = '#544a6b';
  const GOLD = '#ffc94a', GOLD_D = '#f0a43a';
  const HAZE = '#9fd9f6';
  const P_W = { cream: CREAM, shade: '#b8bce9', ink: '#4c4467' };   // whale

  // ---------- camera ----------
  // depth z: horizon = inf, whale = ZW, nearest sea band ~ 0.9
  const HOR = 1470, HC = 420, ZW = 3.4;
  let CAM = null;
  function camSetup(t) {
    const e = ease(t);
    CAM = { dz: 0.16 * e, tilt: 90 * e, cx: 600, cy: 760 };
  }
  const zoomAt = (z) => 1 / (1 - CAM.dz / z);
  function cam(x, y, z) {
    const k = zoomAt(z);
    return [CAM.cx + (x - CAM.cx) * k, CAM.cy + (y - CAM.cy) * k + CAM.tilt];
  }

  // ---------- sky ----------
  function sky() {
    const ctx = S.ctx;
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, '#0a5fd4');
    g.addColorStop(0.38, '#1489ee');
    g.addColorStop(0.62, '#3cb8f4');
    g.addColorStop(0.75, '#8fd8f6');
    g.addColorStop(1, '#b6e6f6');
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // warm sun bloom, top-left (sun is off-frame up-left)
    const r = ctx.createRadialGradient(-120, -80, 40, -120, -80, 1100);
    r.addColorStop(0, 'rgba(255,244,210,0.75)');
    r.addColorStop(0.35, 'rgba(255,236,190,0.22)');
    r.addColorStop(1, 'rgba(255,236,190,0)');
    if (0) { ctx.fillStyle = r; ctx.fillRect(0, 0, W, H); }
  }

  // ---------- cloud sea bands (static layout in world coords) ----------
  const bands = [];
  (function buildBands() {
    const zs = [40, 26, 17, 11.5, 8, 5.8, 4.4, ZW, 2.5, 1.75, 1.25, 0.92];
    zs.forEach((z, bi) => {
      const yb = HOR + HC / z;
      const r0 = 230 / z;
      const lobes = [];
      let x = -420 - rnd(bi, 1) * r0;
      let i = 0;
      while (x < W + 420) {
        const r = r0 * (0.55 + 0.9 * rnd(bi, i, 2) ** 1.4);
        const ly = yb - r * (0.1 + 0.55 * rnd(bi, i, 3));
        lobes.push({ x, y: ly, r, row: 0, i });
        if (z < 6) {
          // cauliflower children on the lobe's crown
          const nc = (z < 2 ? 4 : 2) + Math.floor(rnd(bi, i, 12) * 4);
          for (let c = 0; c < nc; c++) {
            const a = -Math.PI / 2 - 1.25 + 2.3 * (c + 0.5 + 0.4 * srnd(bi, i, c, 13)) / nc;
            const cr = r * (z < 2 ? 0.12 + 0.16 * rnd(bi, i, c, 14) : 0.16 + 0.2 * rnd(bi, i, c, 14));
            lobes.push({ x: x + Math.cos(a) * (r - cr * 0.55), y: ly + Math.sin(a) * (r - cr * 0.55), r: cr, row: 0.5, i: 3000 + i * 8 + c });
          }
        }
        x += r * (1.0 + 0.6 * rnd(bi, i, 4));
        i++;
      }
      // front row: smaller lobes lower down, in front
      x = -420; let j = 0;
      while (x < W + 420) {
        const r = r0 * (0.4 + 0.5 * rnd(bi, j, 5));
        if (rnd(bi, j, 6) < 0.7) lobes.push({ x, y: yb + r * (0.1 + 0.4 * rnd(bi, j, 7)), r, row: 1, i: 1000 + j });
        x += r * (1.3 + 1.4 * rnd(bi, j, 8));
        j++;
      }
      bands.push({ z, yb, r0, lobes, bi });
    });
  })();

  function bandColors(z) {
    const f = clamp((z - 2.2) / 34) ** 0.55;
    return {
      cream: mix(CREAM, '#e9f4fa', f * 0.85),
      shade: mix('#b3bfe9', '#b4dcf5', f),
      ink: mix('#4a5678', '#8fb7dd', Math.min(1, f * 1.15)),
      lw: lerp(z < 2 ? 3.0 : 3.2, 1.1, f),
      f,
    };
  }

  function drawBand(b, t) {
    const pal = bandColors(b.z);
    const k = zoomAt(b.z);
    const drift = (b.z < 3 ? 1 : 0.4) * 10 * Math.sin(TAU * (t * 0.5 + b.bi * 0.37));
    const items = b.lobes.map((l) => {
      const [x, y] = cam(l.x + drift * (l.row ? 1.3 : 1), l.y + 2 * Math.sin(TAU * t + l.i), b.z);
      const r = l.r * k * (1 + 0.02 * Math.sin(TAU * (t + l.i * 0.13)));
      return { x, y, r, d: l.y + (l.row === 1 ? 1e4 : 0) + (l.row === 0.5 ? 5000 : 0) + rnd(b.bi, l.i) * 10, ink: b.z < 20 && rnd(b.bi, l.i, 9) < 0.75, k: l.row === 1 ? 0.6 : l.row ? 0.42 : (b.z < 6 ? 0.62 : 0.42), s: rnd(b.bi, l.i, 11), flat: 0.1 };
    }).filter((c) => c.x + c.r > -60 && c.x - c.r < W + 60);
    const [, yb] = cam(0, b.yb, b.z);
    const core = [[-200, yb + 2], [W + 200, yb + 2], [W + 200, H + 400], [-200, H + 400]];
    S.sid = 300000 + b.bi * 2000;
    Cloud.mass(items, {
      ...pal, lw: pal.lw, core: [Cloud.dense(core, 12)], inkCore: false, jit: b.z > 10 ? 0.5 : 1.2,
      coreFill: () => {}, internal: b.z < 12,
    });
  }

  // ---------- the whale ----------
  // profile tables: u (tail 0 -> nose 1), half thickness dorsal / ventral (px)
  const TOP = [[0, 24], [0.12, 46], [0.3, 116], [0.5, 182], [0.66, 200], [0.78, 192], [0.88, 160], [0.94, 122], [0.975, 82], [0.993, 44], [1, 0]];
  const BOT = [[0, 24], [0.12, 42], [0.3, 108], [0.5, 196], [0.64, 232], [0.76, 234], [0.86, 210], [0.93, 160], [0.97, 112], [0.99, 66], [1, 0]];
  function tab(T, u, raw) {
    u = clamp(u);
    let i = 0;
    while (i < T.length - 2 && T[i + 1][0] < u) i++;
    const p0 = T[Math.max(0, i - 1)], p1 = T[i], p2 = T[i + 1], p3 = T[Math.min(T.length - 1, i + 2)];
    const s = (u - p1[0]) / (p2[0] - p1[0] || 1);
    // monotone-ish catmull on values
    const m1 = (p2[1] - p0[1]) / ((p2[0] - p0[0]) || 1) * (p2[0] - p1[0]);
    const m2 = (p3[1] - p1[1]) / ((p3[0] - p1[0]) || 1) * (p2[0] - p1[0]);
    const s2 = s * s, s3 = s2 * s;
    let v = (2 * s3 - 3 * s2 + 1) * p1[1] + (s3 - 2 * s2 + s) * m1 + (-2 * s3 + 3 * s2) * p2[1] + (s3 - s2) * m2;
    if (raw) return v;
    if (u > 0.975) v = T[T.length - 3][1] * Math.sqrt(Math.max(0, (1 - u) / 0.025)); // round snout
    return Math.max(0, v);
  }

  let WH = null; // per-frame whale frame
  const WP = { ax: 700, ay: 760, rise: 330, thT: -1.52, thN: -0.6, u0: -0.35, u1: 1.3 };
  function whaleSetup(t) {
    const e = ease(t);
    const Lw = 1200;
    const anchor = [WP.ax + 50 * e, WP.ay - WP.rise * e];
    const thN = WP.thN + 0.08 * e, thT = WP.thT + 0.06 * e;
    const kick = 0.35 * e - 0.1 + 0.08 * Math.sin(TAU * t * 0.9);
    const TH = [[0, 0.5 + kick], [0.1, -0.2 + kick * 0.6], [0.24, -1.2 + kick * 0.15], [0.42, -1.42], [0.7, -0.98], [1.0, -0.62]];
    const th = (u) => tab(TH, u, true) + 0.08 * e;
    const N = 200;
    const P = new Array(N + 1);
    const ia = Math.round(0.8 * N);
    P[ia] = anchor.slice();
    for (let i = ia + 1; i <= N; i++) { const a = th((i - 0.5) / N); P[i] = [P[i - 1][0] + Math.cos(a) * Lw / N, P[i - 1][1] + Math.sin(a) * Lw / N]; }
    for (let i = ia - 1; i >= 0; i--) { const a = th((i + 0.5) / N); P[i] = [P[i + 1][0] - Math.cos(a) * Lw / N, P[i + 1][1] - Math.sin(a) * Lw / N]; }
    WH = { t, e, Lw, th, P, N };
  }
  // body coords -> world(pre-camera) : v in [-1 (ventral edge), 1 (dorsal edge)], extra px outward
  function bodyPt(u, v, out = 0) {
    const { P, N, th } = WH;
    const f = clamp(u) * N, i = Math.min(N - 1, Math.floor(f)), k = f - i;
    const x = lerp(P[i][0], P[i + 1][0], k), y = lerp(P[i][1], P[i + 1][1], k);
    const a = th(u);
    const nx = Math.sin(a), ny = -Math.cos(a); // dorsal normal (up-left for up-right travel)
    const h = v >= 0 ? v * tab(TOP, u) + out : v * tab(BOT, u) - out;
    // past the nose extend along the axis
    return [x + nx * h, y + ny * h];
  }
  const W2S = (p) => cam(p[0], p[1], ZW);
  const B = (u, v, out = 0) => W2S(bodyPt(u, v, out));
  const dirAt = (u) => { const a = WH.th(u); return [Math.cos(a), Math.sin(a)]; };
  const nrmAt = (u) => { const a = WH.th(u); return [Math.sin(a), -Math.cos(a)]; };
  const thick = (u) => tab(TOP, u) + tab(BOT, u);

  function bodyOutline() {
    const pts = [];
    const n = 140;
    const us = [];
    for (let i = 0; i <= n; i++) { const s = i / n; us.push(0.02 + 0.98 * (1 - (1 - s) ** 1.6)); }
    for (const u of us) pts.push(B(u, 1));
    for (let i = us.length - 1; i >= 0; i--) pts.push(B(us[i], -1));
    return pts.filter((p, i) => i === 0 || Math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) > 0.5);
  }

  // lobes riding the body, generated once in body coords
  const RIM = [];
  (function buildRim() {
    // dorsal rim lobes: big overlapping cauliflower on the back, small tubercles on the head
    let u = 0.035, i = 0;
    while (u < 0.95) {
      const head = u > 0.78;
      const rr = head ? 0.07 + 0.06 * rnd(71, i) : (0.22 + 0.26 * rnd(72, i) ** 1.1) * (0.55 + 0.45 * clamp(u / 0.3));
      RIM.push({ u, v: 1, rr, inset: head ? 0.45 : 0.62, side: 1, i, k: head ? 0.3 : 0.28 });
      u += rr * (head ? 0.16 : 0.085) * (0.8 + 0.5 * rnd(73, i));
      i++;
    }
    // ventral rim lobes (belly behind the pleated throat): mostly in shadow
    u = 0.04;
    while (u < 0.6) {
      const rr = (0.16 + 0.2 * rnd(74, i)) * (0.55 + 0.45 * clamp(u / 0.3));
      RIM.push({ u, v: -1, rr, inset: 0.6, side: -1, i, k: 0.95 });
      u += rr * 0.09 * (1 + 0.6 * rnd(75, i));
      i++;
    }
    // flank tiers: overlapping cumulus build-up along the back half of the body
    let j = 0;
    for (const [v, r0, k] of [[0.6, 0.36, 0.22], [0.14, 0.34, 0.22]]) {
      let fu = 0.05 + rnd(84, v) * 0.05;
      const uEnd = v > 0.4 ? 0.7 : v > 0 ? 0.62 : 0.5;
      while (fu < uEnd) {
        const rr = r0 * (0.75 + 0.5 * rnd(85, j));
        RIM.push({ u: fu, v: v + srnd(86, j) * 0.12, rr, inset: 0, side: 0, i: 500 + j, k: k, flank: 1 });
        fu += rr * 0.2 * (0.85 + 0.5 * rnd(87, j));
        j++;
      }
    }
  })();

  function whaleLobes() {
    const out = [];
    for (const R of RIM) {
      const T = thick(R.u);
      const r = R.rr * T * 0.5 * zoomAt(ZW);
      let p;
      if (R.side === 1) p = B(R.u, 1, -r / zoomAt(ZW) * R.inset);
      else if (R.side === -1) p = B(R.u, -1, -r / zoomAt(ZW) * R.inset);
      else p = B(R.u, R.v);
      const a = WH.th(R.u);
      out.push({
        x: p[0], y: p[1], r: r * (1 + 0.025 * Math.sin(TAU * (WH.t + R.i * 0.21))),
        d: R.flank ? -R.v * 10 + 5 + rnd(88, R.i) : (R.side === 1 ? 2 + rnd(77, R.i) : 1 + rnd(78, R.i)),
        ink: R.flank ? rnd(89, R.i) < 0.8 : rnd(76, R.i) < 0.75, k: R.k, s: rnd(79, R.i), flat: R.flank ? 0.2 : 0.1, rot: a,
      });
    }
    return out;
  }

  // terminator: cream region of the body core (dorsal side), scalloped edge on the belly side
  function bodyCream() {
    const term = (u) => -0.18 - 0.22 * Math.sin(Math.PI * clamp((u - 0.55) / 0.45)) + 0.25 * (1 - clamp(u / 0.35));
    const poly = [];
    for (let i = 0; i <= 60; i++) { const u = i / 60; poly.push(B(u, 1, 80)); }
    for (let i = 60; i >= 0; i--) { const u = i / 60; poly.push(B(u, term(u) + 0.16)); }
    E.fill(poly, CREAM, false);
    // scallop lobes along the terminator
    for (let i = 0; i < 22; i++) {
      const u = 0.03 + i / 21 * 0.94 + srnd(81, i) * 0.012;
      const T = thick(u) * zoomAt(ZW);
      const c = B(u, term(u) + 0.12);
      const r = T * (0.09 + 0.06 * rnd(82, i));
      E.fill(Cloud.circPoly({ x: c[0], y: c[1], r, s: rnd(83, i), flat: 0.15, rot: WH.th(u) }), CREAM, false);
    }
  }

  function pleats() {
    const lines = 7;
    for (let k = 0; k < lines; k++) {
      const v = -0.93 + k * 0.085;
      const u0 = 0.6 + k * 0.02, u1 = 0.965 - k * 0.006;
      const pts = [];
      for (let i = 0; i <= 24; i++) {
        const u = lerp(u0, u1, i / 24);
        const vv = v * (1 - 0.35 * clamp((u - 0.9) / 0.08) ** 2);
        pts.push(B(u, vv));
      }
      const P = E.spline(E.prep(pts.filter((_, i) => i % 3 === 0), 1.2), false, 4);
      E.brushPoly(P, { w: k < 2 ? 3.2 : 2.6, color: '#7c75a8', t0: 70, t1: 40, min: 0.05, press: 0.35 });
    }
  }

  function face() {
    const z = zoomAt(ZW);
    // mouth: long gentle smile from the snout to under the eye, upturned at the corner
    const m = [B(0.996, -0.12), B(0.95, -0.36), B(0.88, -0.42), B(0.8, -0.36), B(0.765, -0.2), B(0.77, -0.06)];
    E.line(m.map((p) => [p[0], p[1]]), { w: 4.6, color: P_W.ink, t0: 30, t1: 26, min: 0.08, press: 0.3 });
    // cheek crease at the corner
    const c1 = [B(0.785, -0.42), B(0.762, -0.3), B(0.76, -0.22)];
    E.line(c1, { w: 2.6, color: P_W.ink, t0: 12, t1: 12 });
    // the eye
    const ec = B(0.805, 0.12);
    const a = WH.th(0.8);
    const ax = [Math.cos(a), Math.sin(a)], ay = [Math.sin(a), -Math.cos(a)]; // body axis, dorsal normal
    const R = 54 * z;
    const L2W = (x, y) => [ec[0] + ax[0] * x + ay[0] * y, ec[1] + ax[1] * x + ay[1] * y];
    // socket shading (soft lavender crescent above)
    const sock = [];
    for (let i = 0; i <= 16; i++) { const t = Math.PI * i / 16; sock.push(L2W(-Math.cos(t) * R * 1.55, Math.sin(t) * R * 1.05 + R * 0.05)); }
    for (let i = 16; i >= 0; i--) { const t = Math.PI * i / 16; sock.push(L2W(-Math.cos(t) * R * 1.25, Math.sin(t) * R * 0.55 + R * 0.25)); }
    E.fill(E.shape(sock, 1), '#d8d3f0', false);
    // eye white (almond), iris looking up toward the kid
    const almond = [];
    for (let i = 0; i < 20; i++) {
      const t = i / 20 * TAU;
      const yy = Math.sin(t) * R * (Math.sin(t) > 0 ? 0.62 : 0.5);
      almond.push(L2W(Math.cos(t) * R * 1.12, yy));
    }
    const ap = E.shape(almond, 1);
    E.fill(ap, '#fffdf6');
    E.clipTo(ap, () => {
      const ic = L2W(-R * 0.12, R * 0.12);
      const iris = Cloud.circPoly({ x: ic[0], y: ic[1], r: R * 0.56, s: 0.2, flat: 0 });
      E.fill(iris, '#2c3f86', false);
      const ip = Cloud.circPoly({ x: ic[0] + 2, y: ic[1] + 2, r: R * 0.36, s: 0.3, flat: 0 });
      E.fill(ip, '#151633', false);
      // sky reflected in the lower iris
      const rf = L2W(-R * 0.14, -R * 0.2);
      E.fill(Cloud.circPoly({ x: rf[0], y: rf[1], r: R * 0.22, s: 0.5, flat: 0.3 }), '#58a6ee', false);
      const h1 = L2W(-R * 0.34, R * 0.32), h2 = L2W(R * 0.12, -R * 0.08);
      E.fill(Cloud.circPoly({ x: h1[0], y: h1[1], r: R * 0.17, s: 0.1, flat: 0 }), '#ffffff', false);
      E.fill(Cloud.circPoly({ x: h2[0], y: h2[1], r: R * 0.08, s: 0.1, flat: 0 }), '#ffffff', false);
      // lid shadow
      const lid = [];
      for (let i = 0; i <= 12; i++) { const t = Math.PI * i / 12; lid.push(L2W(-Math.cos(t) * R * 1.2, Math.sin(t) * R * 0.66)); }
      for (let i = 12; i >= 0; i--) { const t = Math.PI * i / 12; lid.push(L2W(-Math.cos(t) * R * 1.2, Math.sin(t) * R * 0.36 + R * 0.12)); }
      E.fill(lid, '#c9c3ea', false);
    });
    // upper lid: heavy ink, thick on top
    const up = [];
    for (let i = 0; i <= 8; i++) { const t = Math.PI * (0.02 + 0.98 * i / 8); up.push(L2W(-Math.cos(t) * R * 1.18, Math.sin(t) * R * 0.64)); }
    E.line(up, { w: 7.5, color: '#2e2645', t0: 18, t1: 30, min: 0.1, press: 0.2 });
    // lower lid: soft smile crescent
    const lo = [];
    for (let i = 0; i <= 6; i++) { const t = Math.PI * (0.12 + 0.76 * i / 6); lo.push(L2W(-Math.cos(t) * R * 1.0, -Math.sin(t) * R * 0.52 - R * 0.06)); }
    E.line(lo, { w: 3, color: P_W.ink, t0: 16, t1: 16, min: 0.05 });
    // lid crease + lashes
    const cr = [];
    for (let i = 0; i <= 6; i++) { const t = Math.PI * (0.15 + 0.7 * i / 6); cr.push(L2W(-Math.cos(t) * R * 1.15, Math.sin(t) * R * 0.95 + R * 0.08)); }
    E.line(cr, { w: 2.8, color: P_W.ink, t0: 14, t1: 14 });
    for (const [x, y, dx, dy] of [[1.16, 0.12, 0.34, 0.16], [1.05, 0.36, 0.3, 0.28]]) {
      E.line([L2W(R * x, R * y), L2W(R * (x + dx), R * (y + dy))], { w: 3.6, color: '#2e2645', t0: 2, t1: 12, min: 0.1 });
    }
  }

  // ---------- pectoral fin (near side) ----------
  function finGeo(far) {
    const u0 = far ? 0.64 : 0.6;
    const base = bodyPt(u0, far ? -0.55 : -0.8);
    const d = dirAt(u0), n = nrmAt(u0);
    const flap = 0.07 * Math.sin(TAU * (WH.t * 0.6) + (far ? 1.4 : 0));
    let ang = Math.atan2(-n[1] - d[1] * 0.25, -n[0] - d[0] * 0.25) + flap + (far ? 0.75 : -0.42);
    const Lf = far ? 380 : 560, Wf = far ? 120 : 150;
    const ca = Math.cos(ang), sa = Math.sin(ang);
    // local: x along fin, y across (+ = leading edge side, toward the head)
    const lead = Math.sign(d[0] * -sa + d[1] * ca) || 1;
    const F = (x, y) => [base[0] + ca * x - sa * y * lead, base[1] + sa * x + ca * y * lead];
    const sweep = (x) => 0.0007 * x * x; // curves back
    const lead_ = [], trail = [];
    const n2 = 22;
    for (let i = 0; i <= n2; i++) {
      const s = i / n2, x = s * Lf;
      const wd = Wf * (0.62 + 0.55 * Math.sin(Math.PI * Math.min(1, s * 1.25 + 0.12))) * (1 - s ** 3.2) * (s < 0.1 ? 0.8 + 2 * s : 1);
      lead_.push(F(x, wd * 0.55 - sweep(x)));
      trail.push(F(x, -wd * 0.45 - sweep(x)));
    }
    const tip = F(Lf + 18, -sweep(Lf) - 8);
    return { lead: lead_, trail, tip, F, Lf, Wf, sweep, base };
  }
  function drawFin(far) {
    const g = finGeo(far);
    const poly = [...g.lead, g.tip, ...g.trail.slice().reverse()].map(W2S);
    const core = Cloud.dense(E.spline(E.prep(poly.filter((_, i) => i % 2 === 0), 1.2), true, 4), 4);
    // tubercle knobs on the leading edge
    const lobes = [];
    for (let i = 2; i < g.lead.length - 2; i += 2) {
      const p = W2S(g.lead[i]);
      const s = i / g.lead.length;
      lobes.push({ x: p[0], y: p[1], r: (far ? 13 : 19) * (1 - 0.5 * s) * (0.8 + 0.4 * rnd(90, i, far)), d: i, ink: true, k: far ? 0.9 : 0.35, s: rnd(91, i) });
    }
    S.sid = far ? 52000 : 53000;
    const pal = far ? { cream: '#dcd8f2', shade: '#a6a9de', ink: P_W.ink } : P_W;
    Cloud.mass(lobes, {
      ...pal, core: [core], lw: 3.2,
      coreFill: () => {
        // shade on the trailing half, scalloped
        E.fill(core.map((p) => [p[0] - 20, p[1] - 26]), pal.cream, false);
      },
    });
    if (!far) {
      // a couple of contour lines along the fin
      const cl = [];
      for (let i = 2; i <= 18; i++) { const x = i / 22 * g.Lf; cl.push(W2S(g.F(x, -g.sweep(x) - 4))); }
      E.line(cl.filter((_, i) => i % 3 === 0), { w: 2.2, color: '#8a83b5', t0: 40, t1: 60, min: 0.05 });
    }
    return g;
  }

  // ---------- fluke ----------
  function flukeGeo() {
    const base = bodyPt(0.0, 0);
    const d = dirAt(0), n = nrmAt(0);
    const b = [-d[0], -d[1]];
    const flex = 0.09 * Math.sin(TAU * (WH.t * 0.55) + 0.8);
    const F = (a, l) => {
      // a: backward, l: lateral (+ toward dorsal normal side). Slight 3/4 foreshorten on the - side.
      const ls = (l > 0 ? 1 : 0.82) * 0.74; a *= 0.8;
      const bend = flex * Math.abs(l) * Math.abs(l) / 300;
      return [base[0] + b[0] * (a + bend) + n[0] * l * ls, base[1] + b[1] * (a + bend) + n[1] * l * ls];
    };
    // outline (a, l): leading edge from stock out to tips, trailing edge scalloped back to the notch
    const half = (sg) => [[0, 40 * sg], [16, 110 * sg], [44, 196 * sg], [88, 262 * sg], [140, 300 * sg, 1], [150, 262 * sg], [140, 210 * sg], [128, 150 * sg], [118, 90 * sg], [124, 40 * sg]];
    const right = half(1), left = half(-1).reverse();
    const pts = [...right, [104, 0, 1], ...left];
    return { F, pts, base, b, n };
  }
  function flukeParts() {
    const g = flukeGeo();
    // root buried in the tail stock so the union is seamless
    const pts = [[-70, 0, 1], [-40, 18], ...g.pts.slice(0, 10), g.pts[10], ...g.pts.slice(11), [-40, -18]];
    const P = pts.map((p) => { const w = W2S(g.F(p[0], p[1])); return [w[0], w[1], p[2]]; });
    const core = Cloud.dense(E.shape(P, 1.4), 4);
    const lobes = [];
    const tr = [[150, 262], [140, 210], [128, 150], [118, 90], [124, 40]];
    for (const sg of [1, -1]) tr.forEach(([a, l], i) => {
      const w = W2S(g.F(a - 6, l * sg));
      lobes.push({ x: w[0], y: w[1], r: (15 + 9 * rnd(95, i, sg)) * (sg < 0 ? 0.85 : 1), d: 3 + i, ink: true, k: 0.6, s: rnd(96, i, sg) });
    });
    return { g, core, lobes };
  }

  // ---------- vapour waterfalls ----------
  const seaY = () => cam(0, HOR + HC / ZW, ZW)[1];
  // vapour pouring off an edge: tapered streams that lag behind the rising whale and break into teardrops
  function sheet(src, seed, o = {}) {
    const tt = WH.t * 36;
    const sp = o.sp ?? 6;                           // px per drawing: slow motion
    const len = o.len ?? 300, kick = o.kick || [0, 0], drift = o.drift ?? -0.22;
    const sea = seaY() + 20;
    const n = src.length;
    const at = (s2) => { const f = clamp(s2) * (n - 1), i = Math.min(n - 2, Math.floor(f)); return [lerp(src[i][0], src[i + 1][0], f - i), lerp(src[i][1], src[i + 1][1], f - i)]; };
    const span = Math.hypot(src[n - 1][0] - src[0][0], src[n - 1][1] - src[0][1]);
    const nt = o.tongues ?? Math.max(1, Math.round(span / 62));
    const cores = [], lobes = [], flows = [];
    for (let k = 0; k < nt; k++) {
      const s0 = Math.max(0, (k - 0.1) / nt), s1 = Math.min(1, (k + 1.1) / nt);
      const A = at(s0), Bp = at(s1);
      const top = []; for (let i = 0; i <= 4; i++) top.push(at(lerp(s0, s1, i / 4)));
      const hw0 = Math.max(12, Math.abs(Bp[0] - A[0]) / 2 + 5);
      const mid = at((s0 + s1) / 2);
      const L = len * (0.3 + 0.95 * rnd(seed, k, 1) ** 1.6) * (0.65 + 0.35 * Math.sin(Math.PI * (k + 0.5) / nt)) * (1 + 0.1 * Math.sin(TAU * (WH.t * 0.6 + k * 0.37)));
      const C = (q) => {
        const wob = 8 * noise1((q * L - sp * tt) / 110, seed * 5 + k) * Math.min(q, 1);
        return [mid[0] + kick[0] * (1 - (1 - Math.min(q, 1)) ** 2) + drift * L * q * q + wob, mid[1] + q * L];
      };
      const HW = (q) => hw0 * Math.pow(Math.max(0, 1 - q), 0.65) * (1 + 0.1 * Math.sin(q * 10 - sp * tt * 0.09 + k)) + 1.5;
      const Ls = [], Rs = [];
      for (let j = 1; j <= 14; j++) {
        const q = j / 14, c = C(q), h = HW(q);
        if (c[1] > sea) break;
        if (j === 14) { Ls.push([c[0], c[1] + 4, 1]); continue; }
        // normal to the curved centreline
        const c2 = C(q + 0.02); let tx = c2[0] - c[0], ty = c2[1] - c[1]; const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
        Ls.push([c[0] + ty * h, c[1] - tx * h]); Rs.push([c[0] - ty * h, c[1] + tx * h]);
      }
      const poly = [...top.map((p) => [p[0], p[1] - 26]), ...Rs, ...Ls.reverse()];
      cores.push(Cloud.dense(E.shape(poly, 1.0), 5));
      // a puff of vapour rolling off the lip
      const lip = C(0.08);
      lobes.push({ x: lip[0] - hw0 * 0.55, y: lip[1], r: hw0 * 0.42, d: 2, ink: true, k: 0.3, s: rnd(seed, k, 9) });
      // teardrops breaking off the tip, falling and shrinking
      const ndrop = hw0 > 24 ? 2 : 1;
      for (let j = 0; j < ndrop; j++) {
        const ph = (j / ndrop + 0.2 * rnd(seed, k, j, 5) + sp * tt / 140) % 1;
        const q = 1.08 + ph * 0.55;
        const c = C(q);
        if (c[1] > sea) continue;
        const dw = hw0 * (0.55 - 0.3 * ph) * (0.7 + 0.5 * rnd(seed, k, j, 6));
        const dl = dw * (1.7 - 0.6 * ph);
        if (dw < 2.5) continue;
        const tear = [];
        for (let i = 0; i <= 8; i++) { const a = Math.PI * i / 8; tear.push([c[0] + Math.cos(a) * dw, c[1] + Math.sin(a) * dw]); }
        tear.push([c[0] + dw * 0.55, c[1] - dl * 0.55]); tear.push([c[0] - drift * 10, c[1] - dl]); tear.push([c[0] - dw * 0.55, c[1] - dl * 0.55]);
        cores.push(Cloud.dense(E.shape(tear, 0.6), 4));
      }
      // mist puffs far below
      if (rnd(seed, k, 20) < 0.6) {
        const ph = (rnd(seed, k, 21) + sp * tt / 260) % 1;
        const c = C(1.6 + ph * 0.5);
        const r = hw0 * (0.5 - 0.3 * ph);
        if (c[1] < sea && r > 3) lobes.push({ x: c[0], y: c[1], r, d: 30, ink: true, k: 0.45, s: rnd(seed, k, 22) });
      }
      flows.push({ C, HW, L, k });
    }
    return { cores, lobes, flows, seed, sp, tt };
  }
  function drawFalls(list) {
    for (const F of list) {
      if (!F || !F.cores.length) continue;
      S.sid = 70000 + F.seed * 97;
      Cloud.mass(F.lobes, {
        ...P_W, core: F.cores, lw: 2.7, coreLw: 2.9, upMin: 0.1, up: Cloud.L,
        coreFill: () => {
          for (const c of F.cores) E.fill(c.map((p) => [p[0] - 12, p[1] - 6]), CREAM, false);
          // flow streaks scrolling down the tongues
          for (const fl of F.flows) for (const lane of [-0.55, 0.05, 0.55]) {
            const per = 0.42;
            for (let r0 = -1; r0 < 3; r0++) {
              const q0 = r0 * per + ((F.sp * F.tt * 1.5 / fl.L + fl.k * 0.17 + lane * 0.37 + 1) % per);
              const dash = [];
              for (let j = 0; j <= 6; j++) {
                const q = clamp(q0 + 0.2 * j / 6, 0.02, 0.9), c = fl.C(q), h = fl.HW(q);
                dash.push([c[0] + lane * h * 0.85, c[1]]);
              }
              if (q0 > -0.1 && q0 < 0.85) E.brushPoly(dash, { w: 2.2, color: lane < -0.1 ? '#c4bfe6' : '#8e88c0', t0: 18, t1: 18, min: 0.05, press: 0.2 });
            }
          }
        },
        beforeInk: (cs, polys) => Cloud.rim([...F.cores, ...polys], GOLD, 6, W, H),
      });
    }
  }
  const edge = (u0, u1, v, n = 7, out = -14) => { const a = []; for (let i = 0; i < n; i++) a.push(B(lerp(u0, u1, i / (n - 1)), v, out)); return a; };

  // ---------- whale assembly ----------
  let FX = null; // landing x's for splash
  function drawWhale() {
    const body = Cloud.dense(E.spline(E.prep(bodyOutline().filter((_, i) => i % 3 === 0), 1.0), true, 4), 4);
    const lobes = whaleLobes();
    const fk = flukeParts();
    const zw = zoomAt(ZW);
    const fg = fk.g;
    const back = [];
    back.push(sheet(edge(0.36, 0.19, -1, 7), 11, { len: 420, kick: [40, 0] }));
    back.push(sheet(edge(0.6, 0.4, -1, 7), 12, { len: 520, kick: [50, 0] }));
    back.push(sheet(edge(0.16, 0.05, -1, 4), 13, { len: 230, kick: [14, 0] }));
    // fluke: trailing edges pour
    const fl = []; for (let i = 0; i < 6; i++) fl.push(W2S(fg.F(lerp(124, 150, i / 5) - 14, lerp(-40, -262, i / 5))));
    back.push(sheet(fl, 21, { len: 260, kick: [-8, 0] }));
    const fu = []; for (let i = 0; i < 4; i++) fu.push(W2S(fg.F(lerp(118, 140, i / 3) - 14, lerp(90, 210, i / 3))));
    back.push(sheet(fu, 22, { len: 200, kick: [-6, 0], tongues: 2 }));
    const ff = finGeo(true);
    back.push(sheet([W2S(ff.trail[14]), W2S(ff.trail[18]), W2S(ff.tip)], 31, { len: 240, tongues: 2 }));
    back.push(sheet(edge(0.935, 0.86, -1, 4, -10), 33, { len: 360, kick: [16, 0], tongues: 2 }));
    S.sid = 50000;
    drawFin(true);
    drawFalls(back);
    S.sid = 51000;
    const allLobes = [...lobes, ...fk.lobes];
    Cloud.mass(allLobes, {
      ...P_W, core: [body, fk.core], lw: 3.4, coreLw: 3.8, up: Cloud.L, upMin: 0.1,
      coreFill: () => { bodyCream(); E.fill(fk.core.map((p) => [p[0] - 22, p[1] - 30]), CREAM, false); },
      beforeInk: (cs, polys) => Cloud.rim([body, fk.core, ...polys], GOLD, 9, W, H),
    });
    pleats();
    face();
    // near fin and its falls
    const g = finGeo(false);
    const front = [];
    const tr = (s0, s1) => { const a = []; for (let i = 0; i < 6; i++) a.push(W2S(g.trail[Math.round(lerp(s0, s1, i / 5) * (g.trail.length - 1))])); return a; };
    front.push(sheet(tr(0.25, 0.6), 41, { len: 340, kick: [12, 0] }));
    front.push(sheet(tr(0.64, 0.96), 42, { len: 280, kick: [12, 0] }));
    drawFalls(front);
    drawFin(false);
  }

  // ---------- the kid (a speck on the whale's head) ----------
  const KC = {
    skin: '#fdd8b6', skinS: '#dc9ea8', tee: '#f8f4eb', teeS: '#c6c2e2', pants: '#f3b330', pantsS: '#cf7f35',
    scarf: '#e8452f', scarfS: '#a8283e', hair: '#5b3328', hairS: '#36191d', mouth: '#6b1828',
  };
  function kpart(pts, col, shade, sh, w = 1.9) {
    const P = E.shape(pts, 0.5);
    E.fill(P, col, false);
    if (shade) E.clipTo(P, () => { E.fill(P, shade, false); E.fill(P.map((p) => [p[0] + sh[0], p[1] + sh[1]]), col, false); }, false);
    E.outline(P, { w, pieces: 1, t0: 3, t1: 3, min: 0.35, press: 0.15, joint: 0.4 });
    return P;
  }
  function klimb(a, b, w) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy), nx = -dy / L * w / 2, ny = dx / L * w / 2;
    return [[a[0] + nx, a[1] + ny], [b[0] + nx * 0.9, b[1] + ny * 0.9], [b[0] + dx / L * w * 0.4, b[1] + dy / L * w * 0.4], [b[0] - nx * 0.9, b[1] - ny * 0.9], [a[0] - nx, a[1] - ny]];
  }
  function ribbon(spine, wmax, o) {
    // spine: world pts. ink, gold edge (toward light), cream body; drawn in chunks so loops overlap cleanly
    const chunks = o.chunks || 1;
    const n = spine.length;
    const s = E.arclen(spine), Ltot = s[n - 1];
    const per = Math.ceil(n / chunks);
    for (let c = 0; c < chunks; c++) {
      const i0 = Math.max(0, c * per - 1), i1 = Math.min(n, (c + 1) * per + 1);
      const sub = spine.slice(i0, i1);
      if (sub.length < 2) continue;
      const a = s[i0] / Ltot, b = s[i1 - 1] / Ltot;
      const wAt = (u) => wmax * (o.prof ? o.prof(u) : 1);
      // brushPoly has no width profile, so build the strip manually
      const strip = (wk, off) => {
        const Lft = [], Rgt = [];
        for (let i = 0; i < sub.length; i++) {
          const p = sub[i], q = sub[Math.min(sub.length - 1, i + 1)], r = sub[Math.max(0, i - 1)];
          let tx = q[0] - r[0], ty = q[1] - r[1]; const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
          const u = lerp(a, b, i / (sub.length - 1));
          const hw = Math.max(0.3, wAt(u) * wk / 2);
          Lft.push([p[0] - ty * hw + off[0], p[1] + tx * hw + off[1]]); Rgt.push([p[0] + ty * hw + off[0], p[1] - tx * hw + off[1]]);
        }
        return [...Lft, ...Rgt.reverse()];
      };
      const ctx = S.ctx;
      const fillP = (P, col) => { ctx.beginPath(); E.pathOf(P); ctx.fillStyle = col; ctx.fill(); };
      fillP(strip(1, [0, 0]), o.ink || E.INK);
      fillP(strip(1 - (o.inkW ?? 4) / wmax, [0, 0]), o.edge || GOLD);
      fillP(strip(1 - (o.inkW ?? 4) / wmax - 0.3, [-Cloud.L[0] * wmax * 0.12, -Cloud.L[1] * wmax * 0.12]), o.body || CREAM);
    }
  }
  function kidScarf(neck, t) {
    // long red scarf tail streaming down-left in the rush of air
    const N = 26, len = 230, spine = [];
    let x = neck[0], y = neck[1];
    for (let i = 0; i <= N; i++) {
      const s = i / N;
      spine.push([x, y]);
      const th = 3.45 + 0.15 * s + 0.4 * (0.3 + s) * Math.sin(TAU * (1.3 * s - 2.2 * t * 1.5) + 0.4);
      x += Math.cos(th) * len / N; y += Math.sin(th) * len / N;
    }
    const P = E.spline(spine.map((p, i) => [p[0] + srnd(S.draw, i, 61) * 0.6, p[1] + srnd(S.draw, i, 62) * 0.6]), false, 3);
    ribbon(P, 11, { ink: E.INK, edge: KC.scarfS, body: KC.scarf, inkW: 3.4, prof: (u) => (0.75 + 0.25 * Math.sin(Math.PI * Math.min(1, u * 3 + 0.3))) * (1 - 0.35 * u), chunks: 1 });
    // fringe
    const e = P[P.length - 1], q = P[P.length - 4];
    const a = Math.atan2(e[1] - q[1], e[0] - q[0]);
    for (let j = -1; j <= 1; j++) {
      const b = a + j * 0.35 + 0.2 * Math.sin(TAU * 3 * t + j);
      E.brushPoly([[e[0], e[1]], [e[0] + Math.cos(b) * 12, e[1] + Math.sin(b) * 12]], { w: 3.4, t0: 1, t1: 8, min: 0.3, color: KC.scarf, press: 0 });
    }
  }
  function laugh(mouth, t, o = {}) {
    // trochoid loop-the-loops, a cream wind ribbon with a gold edge
    const D = o.dir || [-0.62, -0.78], Pp = [-D[1], D[0]];
    const grow = clamp(0.25 + t * 1.2);
    const A = 19, Bb = 40, th1 = TAU * 2.6 * grow;
    const ph = -TAU * t * 1.6;
    const F = (th) => [A * th - Bb * Math.sin(th + ph), Bb * Math.cos(th + ph)];
    const f0 = F(0);
    const sp = [];
    const n = 90;
    for (let i = 0; i <= n; i++) {
      const th = th1 * i / n;
      const f = F(th);
      const lx = f[0] - f0[0], ly = (f[1] - f0[1]) * 0.8;
      sp.push([mouth[0] + D[0] * lx + Pp[0] * ly, mouth[1] + D[1] * lx + Pp[1] * ly]);
    }
    const P = E.spline(sp.filter((_, i) => i % 3 === 0).map((p, i) => [p[0] + srnd(S.draw, i, 71), p[1] + srnd(S.draw, i, 72)]), false, 3);
    ribbon(P, 26, { inkW: 3.6, prof: (u) => Math.min(1, u * 4 + 0.06) * (1 - 0.8 * u ** 1.4), chunks: 5, ink: '#4c4467' });
  }
  function kid(t) {
    const u = 0.855;
    const foot = B(u, 1, 8);
    const n = nrmAt(u);
    const U = [n[0] * 0.45 + 0.12, n[1] * 0.45 - 1];
    const ang = Math.atan2(U[0], -U[1]);
    const sc = 0.68 * zoomAt(ZW);
    const bob = Math.abs(Math.sin(TAU * t * 3)) * 3;
    const M = (x, y) => { const c = Math.cos(ang), s2 = Math.sin(ang); x *= sc; y *= sc; return [foot[0] + x * c - y * s2, foot[1] + x * s2 + y * c]; };
    S.sid = 90000;
    kidScarf(M(-2, -80), t);
    E.push(); E.S.M = [1, 0, 0, 1, 0, 0]; E.translate(foot[0], foot[1]); E.rotate(ang); E.scale(sc);
    const sw = Math.sin(TAU * t * 3);
    // legs (wide stance, braced)
    kpart(klimb([-7, -34 - bob], [-17, -2], 10), KC.skin, KC.skinS, [-1.5, -1]);
    kpart(klimb([7, -34 - bob], [17, -1], 10), KC.skin, KC.skinS, [-1.5, -1]);
    kpart(E.ell(-19, -1, 7, 4, 7), '#f8f4eb', null, null, 1.6);
    kpart(E.ell(19, 0, 7, 4, 7), '#f8f4eb', null, null, 1.6);
    const by = -bob;
    // shorts
    kpart([[-15, -50 + by], [15, -50 + by], [19, -30 + by, 1], [4, -27 + by], [0, -34 + by, 1], [-4, -27 + by], [-19, -30 + by, 1]], KC.pants, KC.pantsS, [-3, -2]);
    // back arm, flung out behind
    kpart(klimb([12, -74 + by], [30 - sw * 2, -60 + by + sw * 3], 8), KC.skin, KC.skinS, [-1, -1]);
    // tee
    kpart([[-15, -82 + by], [15, -82 + by], [20, -64 + by], [17, -46 + by], [-17, -46 + by], [-21, -64 + by]], KC.tee, KC.teeS, [-4, -3]);
    // raised fist
    kpart(klimb([-12, -77 + by], [-22, -100 + by], 8), KC.skin, KC.skinS, [-1, -1]);
    kpart(klimb([-22, -100 + by], [-21 + sw, -121 + by], 7.5), KC.skin, KC.skinS, [-1, -1]);
    kpart(E.ell(-21 + sw, -125 + by, 6, 6, 7), KC.skin, KC.skinS, [-1.5, -1.5]);
    // neck scarf
    kpart([[-12, -86 + by], [13, -86 + by], [14, -79 + by, 1], [-13, -79 + by, 1]], KC.scarf, KC.scarfS, [-2, -2.5]);
    // head, tipped back laughing
    E.push(); E.translate(2, -100 + by); E.rotate(-0.28);
    // hair spikes blown back
    const hs = Math.sin(TAU * t * 4) * 1.5;
    kpart([[-14, -6, 1], [-25 + hs, -2], [-17, -10], [-28 + hs, -12, 1], [-15, -16], [-22, -24 + hs, 1], [-6, -20], [4, -20], [12, -14], [16, -4], [6, -8], [-6, -2]], KC.hair, KC.hairS, [-2, -2.5]);
    kpart([[-14, -8], [-8, -14], [4, -15], [14, -10], [17, 0], [14, 10], [4, 15], [-8, 14], [-14, 6]], KC.skin, KC.skinS, [-2.5, -2]);
    // hair cap over the skull
    kpart([[-15, -4], [-12, -13], [-2, -18], [10, -16], [16, -8], [8, -10, 1], [2, -6], [-6, -9, 1], [-10, -2, 1]], KC.hair, KC.hairS, [-1.5, -2]);
    // big grin
    kpart([[0, 3, 1], [14, 1], [13, 8], [6, 11], [1, 8]], KC.mouth, null, null, 1.6);
    E.fill(E.shape([[1.5, 3], [13, 1.5], [12.5, 4], [2, 5]], 0.2), '#fffbf2', false);
    E.line([[3, -5], [6, -7], [9, -5]], { w: 1.8, t0: 2, t1: 2, boil: 0.3, over: 0 });
    E.line([[10, -5], [13, -7], [15, -5]], { w: 1.6, t0: 2, t1: 2, boil: 0.3, over: 0 });
    E.fill(E.shape(E.ell(13, 3, 3, 2, 6), 0.2), 'rgba(255,120,130,0.5)', false);
    E.pop();
    E.pop();
    const mouth = M(14, -100 + by - 4);
    return { mouth, foot };
  }

  // ---------- fish & wisps ----------
  function fish(x, y, sz, ang, ph, pal, lw = 2) {
    const c = Math.cos(ang), s2 = Math.sin(ang);
    const T = (lx, ly) => [x + lx * c - ly * s2, y + lx * s2 + ly * c];
    const wag = Math.sin(ph) * 0.25;
    const body = [];
    for (let i = 0; i < 12; i++) {
      const a = i / 12 * TAU;
      const top = Math.sin(a) < 0;
      const bump = top ? 1 + 0.12 * Math.abs(Math.sin(a * 3)) : 1;
      body.push(T(Math.cos(a) * sz * (Math.cos(a) > 0 ? 1 : 0.9), Math.sin(a) * sz * 0.52 * bump));
    }
    const tail = [T(-sz * 0.75, 0), T(-sz * 1.55, -sz * (0.55 + wag), 1), T(-sz * 1.3, 0), T(-sz * 1.55, sz * (0.55 - wag), 1)];
    const tp = E.shape(tail.map((p, i) => [p[0], p[1], i % 2]), 0.6);
    E.fill(tp, pal.shade, false);
    E.outline(tp, { w: lw * 0.9, pieces: 1, t0: 3, t1: 3, min: 0.3, color: pal.ink });
    const bp = E.shape(body, 0.6);
    E.fill(bp, pal.shade, false);
    E.clipTo(bp, () => E.fill(bp.map((p) => [p[0] + Cloud.L[0] * sz * 0.35, p[1] + Cloud.L[1] * sz * 0.35]), pal.cream, false), false);
    E.outline(bp, { w: lw, pieces: 1, t0: 4, t1: 4, min: 0.3, color: pal.ink });
    const e = T(sz * 0.5, -sz * 0.08);
    E.fill(Cloud.circPoly({ x: e[0], y: e[1], r: Math.max(1.2, sz * 0.09), s: 0, flat: 0 }), pal.ink, false);
    if (sz > 14) E.line([T(sz * 0.05, sz * 0.1), T(-sz * 0.2, sz * 0.32)], { w: lw * 0.8, color: pal.ink, t0: 3, t1: 5, boil: 0.4 });
  }
  const SCHOOLS = [
    // mid: sweeping across the upper sky past the whale's head, right -> left
    { n: 14, z: 'mid', path: (s) => [520 - 900 * s, 980 - 700 * s + 120 * Math.sin(Math.PI * s)], speed: 0.45, sz: [14, 24], spread: 60, p0: -0.05 },
    // far: tiny, low over the sea
    { n: 22, z: 'far', path: (s) => [1150 - 1400 * s, 1360 + 40 * Math.sin(TAU * s)], speed: 0.2, sz: [5, 8], spread: 40, p0: 0.3 },
    // near: big, fast, foreground right, crossing low
    { n: 6, z: 'near', path: (s) => [1300 - 1800 * s, 1530 - 140 * s], speed: 0.62, sz: [46, 70], spread: 150, p0: -0.08 },
  ];
  function drawSchool(sc, t) {
    const pal = sc.z === 'far' ? { cream: '#eef4fa', shade: '#b4cdea', ink: '#7f9ac4' } : P_W;
    for (let i = 0; i < sc.n; i++) {
      const s = sc.p0 + sc.speed * t + (i / sc.n) * (sc.z === 'near' ? 0.35 : 0.42) + 0.02 * srnd(sc.n, i);
      const [x, y] = sc.path(s);
      const [x2, y2] = sc.path(s + 0.01);
      const off = [srnd(sc.n, i, 3) * sc.spread, srnd(sc.n, i, 4) * sc.spread * 0.6 + Math.sin(TAU * (t * 2 + i * 0.3)) * 6];
      const ang = Math.atan2(y2 - y, x2 - x) + 0.15 * Math.sin(TAU * (t * 3 + i * 0.4));
      const sz = lerp(sc.sz[0], sc.sz[1], rnd(sc.n, i, 5));
      const p = sc.z === 'far' ? cam(x + off[0], y + off[1], 9) : sc.z === 'mid' ? cam(x + off[0], y + off[1], 2.6) : cam(x + off[0], y + off[1], 1.2);
      if (p[0] < -150 || p[0] > W + 150) continue;
      S.sid = 95000 + sc.n * 100 + i * 7;
      if (sc.z === 'near') {
        // smear: speed lines trailing behind
        for (let k = -1; k <= 1; k++) {
          const ox = -Math.cos(ang) * sz * 1.7, oy = -Math.sin(ang) * sz * 1.7;
          const nx = -Math.sin(ang) * k * sz * 0.35, ny = Math.cos(ang) * k * sz * 0.35;
          E.brushPoly([[p[0] + ox + nx, p[1] + oy + ny], [p[0] + ox * 3.2 + nx, p[1] + oy * 3.2 + ny]], { w: 2.4, color: P_W.ink, t0: 4, t1: 40, min: 0.05, press: 0 });
        }
      }
      fish(p[0], p[1], sz, ang, TAU * (t * 4 + i * 0.37), pal, sc.z === 'near' ? 3 : sc.z === 'far' ? 1.1 : 2);
    }
  }
  // near-camera wisps sliding down past the lens (we are rising with the whale)
  const WISPS = [
    { x: 330, y0: -120, len: 300, wd: 22, ph: 0.0, k: 0.9, z: 1.6 },
    { x: 120, y0: 500, len: 220, wd: 16, ph: 0.45, k: 0.75, z: 2.2 },
    { x: 1000, y0: 180, len: 200, wd: 14, ph: 0.7, k: 0.7, z: 2.6 },
  ];
  function drawWisps(t) {
    const D = [-0.36, 0.93]; // travel: down-left past the lens as we rise
    WISPS.forEach((w, i) => {
      const u = (w.ph + t * w.k) % 1;
      const d = -300 + u * 1500;
      const hx = w.x + D[0] * d, hy = w.y0 + D[1] * d;
      const [x, y] = cam(hx, hy, w.z);
      const sp = [];
      for (let j = 0; j <= 12; j++) {
        const s2 = j / 12;
        const bend = 10 * Math.sin(TAU * (s2 * 0.9 + t * 1.5 + i)) * s2;
        sp.push([x - D[0] * s2 * w.len - D[1] * bend, y - D[1] * s2 * w.len + D[0] * bend]);
      }
      S.sid = 97000 + i * 40;
      const P = E.spline(sp, false, 4);
      ribbon(P, w.wd, { inkW: 2.4, ink: P_W.ink, edge: '#c8c6e6', body: CREAM, prof: (s2) => Math.pow(1 - s2, 1.25) * Math.min(1, s2 * 14 + 0.7) });
      const cs = [
        { x: x + D[0] * w.wd * 0.15, y: y + D[1] * w.wd * 0.15, r: w.wd * 0.78, d: 2, ink: true, k: 0.4 },
        { x: x - D[0] * w.wd * 0.7 + w.wd * 0.5, y: y - D[1] * w.wd * 0.7, r: w.wd * 0.58, d: 1, ink: true, k: 0.4 },
        { x: x - D[0] * w.wd * 0.9 - w.wd * 0.45, y: y - D[1] * w.wd * 0.9, r: w.wd * 0.45, d: 0, ink: true, k: 0.4 },
      ];
      Cloud.mass(cs, { ...P_W, lw: 2.4 });
      for (let k = -1; k <= 1; k += 2) {
        const ox = -D[1] * k * w.wd * 1.5, oy = D[0] * k * w.wd * 1.5;
        const a0 = 0.25 + 0.1 * k, a1 = 0.85 + 0.15 * rnd(i, k, S.draw);
        E.brushPoly([[x - D[0] * w.len * a0 + ox, y - D[1] * w.len * a0 + oy], [x - D[0] * w.len * a1 + ox, y - D[1] * w.len * a1 + oy]], { w: 2, color: P_W.ink, t0: 30, t1: 40, min: 0.05, press: 0 });
      }
    });
  }

  // distant towering cumulus on the horizon, hazy
  const TOWERS = [
    { cs: Sky.cumulus(120, HOR + 30, 760, 560, 131, 6, 0.25), z: 22 },
    { cs: Sky.cumulus(1010, HOR + 30, 520, 330, 137, 4, -0.2), z: 26 },
  ];
  function towers(t) {
    TOWERS.forEach((T, i) => {
      const pal = bandColors(T.z);
      const kz = zoomAt(T.z);
      const items = T.cs.map((c) => {
        const [x, y] = cam(c.x + 4 * Math.sin(TAU * (t * 0.5 + i * 0.3)), c.y, T.z);
        return { x, y, r: c.r * kz, d: c.d, ink: c.ink, k: 0.16 + 0.62 * c.v ** 1.3, s: c.s };
      });
      S.sid = 260000 + i * 3000;
      Cloud.mass(items, { cream: mix(pal.cream, '#ffffff', 0.2), shade: mix(pal.shade, '#c4d6f2', 0.3), ink: mix(pal.ink, '#a9c6e6', 0.35), lw: 1.7, up: [0, -1], upMin: -0.15 });
    });
  }

  // the kid's home hill: a tiny floating island on the horizon
  function island(t) {
    const z = 30;
    const [x, y] = cam(905, HOR + HC / z - 16, z);
    const k = zoomAt(z) * 0.5;
    const ctx = S.ctx;
    S.sid = 99000;
    E.push(); E.S.M = [1, 0, 0, 1, x, y]; E.scale(k);
    const under = E.shape([[-34, 0], [34, 0], [20, 14], [6, 30, 1], [-8, 16], [-24, 10]], 0.5);
    E.fill(under, '#9a8fb4', false);
    E.outline(under, { w: 1.3, pieces: 1, color: '#7f9ac4', t0: 3, t1: 3 });
    const hill = E.shape([[-36, 2], [-24, -10], [-6, -17], [12, -15], [28, -7], [37, 2]], 0.5);
    E.fill(hill, '#7cc46a', false);
    E.clipTo(hill, () => E.fill(hill.map((p) => [p[0] + 9, p[1] + 5]), '#5fa86a', false), false);
    E.outline(hill, { w: 1.3, pieces: 1, color: '#5a7fae', t0: 3, t1: 3 });
    E.pop();
  }

  function draw(t) {
    camSetup(t);
    whaleSetup(t);
    sky();
    S.sid = 1;
    towers(t);
    for (const b of bands) if (b.z > ZW) { drawBand(b, t); if (b.z === 40) island(t); }
    drawSchool(SCHOOLS[1], t);
    drawSchool(SCHOOLS[0], t);
    drawWhale();
    const k = kid(t);
    S.sid = 93000;
    laugh([k.mouth[0] + 12, k.mouth[1] - 8], t, { dir: [0.55, -0.83] });
    for (const b of bands) if (b.z <= ZW) drawBand(b, t);
    drawWisps(t);
  }

  return { draw };
})();
