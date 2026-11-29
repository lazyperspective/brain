// GUST · THE CONDUCTOR'S GALAXY (Act 2, steps 6–7). Peak frame.
// The kid floats at the centre of a tilted 3D spiral of cloud birds, cloud fish and wind ribbons.
// Every element lives on a disk in 3D, is projected with perspective, depth-sorted around the kid,
// inked with depth-scaled line weight, hazed with distance, smeared and softened when close.
'use strict';
(() => {
  const cv = document.getElementById('c');
  const ctx = cv.getContext('2d');
  const { S, rnd, srnd, noise1 } = E;
  const W = 1080, H = 1920, TAU = Math.PI * 2, FPS = 24;
  const LAUGHS = [4 / 24, 28 / 24, 52 / 24];          // seconds: frames 4, 28, 52
  const BIRTHS = [LAUGHS[0] - 2, LAUGHS[0] - 1, ...LAUGHS];           // ribbons already out + the three new ones

  // ---------- colour ----------
  const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const css = (c, a) => a === undefined ? `rgb(${c[0] | 0},${c[1] | 0},${c[2] | 0})` : `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;
  const mixc = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const PAL = {
    cream: hex('#fdf6e5'), lav: hex('#c3bbe9'), lavD: hex('#a49cdb'), gold: hex('#ffbf3c'), goldL: hex('#ffe08a'),
    ink: hex('#24171b'), white: hex('#ffffff'),
  };
  const SKY = [[0, hex('#0632a6')], [0.38, hex('#0f55d2')], [0.68, hex('#2580ea')], [0.8, hex('#4aa3f2')], [1, hex('#79c4f7')]];
  function skyAt(y) {
    const u = Math.max(0, Math.min(1, y / H));
    for (let i = 0; i < SKY.length - 1; i++) {
      if (u <= SKY[i + 1][0]) return mixc(SKY[i][1], SKY[i + 1][1], (u - SKY[i][0]) / (SKY[i + 1][0] - SKY[i][0]));
    }
    return SKY[SKY.length - 1][1];
  }
  const hazeAt = (y) => mixc(skyAt(y), PAL.white, 0.22);
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

  // ---------- 3D camera & disk ----------
  const CAM = { f: 1000, D: 1000, cx: 540, cy: 900 };
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  const rotX = (v, a) => [v[0], v[1] * Math.cos(a) - v[2] * Math.sin(a), v[1] * Math.sin(a) + v[2] * Math.cos(a)];
  const rotY = (v, a) => [v[0] * Math.cos(a) + v[2] * Math.sin(a), v[1], -v[0] * Math.sin(a) + v[2] * Math.cos(a)];
  const rotZ = (v, a) => [v[0] * Math.cos(a) - v[1] * Math.sin(a), v[0] * Math.sin(a) + v[1] * Math.cos(a), v[2]];
  let e1, e2, nn;
  const TILT = { yaw: 0.45, pitch: -0.42, roll: 0.3 };
  function setBasis() {
    if (window.TILT_O) Object.assign(TILT, window.TILT_O);
    [e1, e2, nn] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((v) => rotZ(rotX(rotY(v, TILT.yaw), TILT.pitch), TILT.roll));
  }
  function proj(P) {
    const Z = CAM.D + P[2];
    const s = CAM.f / Math.max(60, Z);
    return [CAM.cx + P[0] * s, CAM.cy + P[1] * s, Z, s];
  }
  const diskP = (r, th, h) => add(add(mul(e1, r * Math.cos(th)), mul(e2, r * Math.sin(th))), mul(nn, h));

  // ---------- spiral ----------
  const R0 = 260;
  const SP = (T) => { const u = T / 3; return { grow: 0.9 + 0.18 * u, wind: 3.7 + 1.0 * u, rot: 1.0 * T }; };
  const NA = 3;
  const armTh = (j, r, T, sp) => j * TAU / NA + sp.rot - sp.wind * Math.log(Math.max(r, 1) / R0);

  // ---------- population ----------
  const birds = [];
  // flocks strung along both arms: each a loose wedge of birds
  let bid = 0;
  for (let j = 0; j < NA; j++) for (let k = 0; k < 6; k++) {
    // each flock flies a loose V along its arm
    const rc = 480 + k * 165 + srnd(1, j, k) * 40, nb = 4 + Math.floor(rnd(2, j, k) * 5);
    const L0 = 50 + 14 * rnd(9, j, k), d0 = srnd(10, j, k) * 0.12 + 0.03, h0 = srnd(11, j, k) * 60;
    for (let i = 0; i < nb; i++) {
      const g = (a) => (rnd(a, j, k, i) + rnd(a + 0.5, j, k, i) - 1);
      const row = Math.ceil(i / 2), side = i === 0 ? 0 : (i % 2 ? 1 : -1);
      birds.push({
        j, r0: rc, dr: side * row * 1.05 * L0 + g(3) * 0.3 * L0, back: row * 1.3 * L0 + g(4) * 0.3 * L0, d: d0, h: h0 + side * row * 0.25 * L0 + g(5) * 20,
        L: L0 * (0.9 + 0.2 * rnd(6, j, k, i)), ph: rnd(7, j, k, i) * TAU, fr: 2.8 + 0.8 * rnd(8, j, k, i), id: bid++,
      });
    }
  }
  const schools = [];
  for (let k = 0; k < 7; k++) {
    schools.push({
      j: k % NA, r0: 420 + 600 * rnd(10, k), d: Math.PI / NA + srnd(11, k) * 0.35, h: srnd(12, k) * 70,
      n: 10 + Math.floor(rnd(13, k) * 5), R: 55 + 25 * rnd(14, k), spin: (1.2 + rnd(15, k)) * (k % 2 ? 1 : -1), id: k,
    });
  }
  const far = [];
  for (let i = 0; i < 420; i++) {
    far.push({ j: i % NA, r0: 700 + 1900 * rnd(30, i), d: (rnd(31, i) + rnd(32, i) - 1) * 0.3, h: srnd(33, i) * 150, L: 40 + 20 * rnd(34, i), ph: rnd(35, i) * TAU, fr: 3 + rnd(36, i) });
  }
  // scripted fly-bys: big birds sweeping right past the lens (screen-space keys: x, y, scale)
  const FLY = [
    { t0: -0.15, dur: 0.75, k: [[1300, 1150, 2.2], [1080, 1750, 3.2], [380, 2250, 3.6]], L: 52 },
    { t0: 0.85, dur: 0.8, k: [[700, -260, 2.6], [1080, 260, 3.0], [1400, 900, 2.6]], L: 50 },
    { t0: 1.95, dur: 0.8, k: [[1350, 1560, 2.4], [700, 1880, 3.4], [-300, 1700, 3.0]], L: 54 },
  ];
  const flyPos = (fb, TT, off) => {
    const u = (TT - fb.t0) / fb.dur;
    if (u < -0.15 || u > 1.15) return null;
    const [a, b, c] = fb.k, w0 = (1 - u) ** 2, w1 = 2 * u * (1 - u), w2 = u * u;
    const sx = a[0] * w0 + b[0] * w1 + c[0] * w2 + off[0], sy = a[1] * w0 + b[1] * w1 + c[1] * w2 + off[1], sc = a[2] * w0 + b[2] * w1 + c[2] * w2;
    return [(sx - CAM.cx) / sc, (sy - CAM.cy) / sc, CAM.f / sc - CAM.D];
  };
  const dust = [];
  for (let i = 0; i < 170; i++) {
    dust.push({ j: i % NA, r0: 280 + 1500 * rnd(20, i), d: (rnd(21, i) + rnd(22, i) + rnd(23, i) - 1.5) * 0.45, h: srnd(24, i) * 120, sz: 2 + 4 * rnd(25, i) ** 2 });
  }
  const ribbons = [];
  BIRTHS.forEach((tb, i) => {
    const base = { tb, j: i % 2, off: null, w: 30 + 4 * (i % 3), ph: i * 1.7, id: i,
      want: [[-1, -0.1], [-0.8, 0.6], [-1, -0.45], [-1, 0.3], [-0.9, -0.2]][i], launch: norm(i % 2 ? [-0.75, 0.55, -0.35] : [-0.9, 0.1, -0.4]) };
    ribbons.push(base);
  });
  // pick each ribbon's angular offset so that at birth it hands off to the spiral on the kid's open (left) side
  // inner wind vortex: thin inked swirl strokes whirling round the kid (the galaxy's core)
  for (let k = 0; k < 6; k++) {
    const r0 = 270 + 50 * rnd(60, k);
    ribbons.push({ vortex: true, off: k / 6 * TAU + srnd(61, k) * 0.2, r0, r1: r0 + 170 + 170 * rnd(62, k), w: 8 + 6 * rnd(63, k), h: srnd(64, k) * 40, ph: k * 2.3, id: 30 + k, off0: 1 });
  }
  function aimRibbons() {
    for (const rb of ribbons) {
      if (rb.off !== null || rb.comp || rb.vortex) continue;
      const sp = SP(rb.tb);
      let best = 0, bd = -9;
      for (let a = 0; a < TAU; a += 0.02) {
        const q = proj(diskP(RL * sp.grow, a, 0));
        const dx = q[0] - CAM.cx, dy = q[1] - CAM.cy, l = Math.hypot(dx, dy);
        const d = (dx * rb.want[0] + dy * rb.want[1]) / (l * Math.hypot(...rb.want));
        if (d > bd) { bd = d; best = a; }
      }
      rb.off = best - armTh(0, RL, rb.tb, sp);
    }
    for (const rb of ribbons) if (rb.comp) rb.off = rb.comp.off + rb.dOff;
  }

  // ---------- items ----------
  // each item: {Z, s, draw()}
  function birdPos(b, T, sp) {
    const r = b.r0 * Math.exp(0.05 * T), rr = r + b.dr;
    return diskP(rr * sp.grow, armTh(b.j, r, T, sp) + b.d - b.back / rr, b.h);
  }

  // ribbon centre-line at nominal radius r
  let MOUTH3 = [0, 0, -40];
  function ribbonRange(rb, T) {
    if (rb.vortex) return [rb.r0, rb.r1 * (1 + 0.04 * T), 9];
    const age = T - rb.tb;
    if (age < 0) return null;
    const e = 1 - Math.pow(1 - clamp(age / 1.0, 0, 1), 3);
    const head = 40 + 900 * e + 90 * Math.max(0, age - 1);
    const tail = age < 0.6 ? 0 : 360 * Math.pow(age - 0.6, 1.1);
    if (tail > head - 120) return null;
    return [tail, head, age];
  }
  const RL = 420;
  function ribbonC(rb, r, T, sp) {
    if (rb.vortex) return diskP(r * sp.grow, rb.off + 1.7 * T - 2.0 * Math.log(r / R0), rb.h + 20 * Math.sin(r / 120 + rb.ph));
    // near the kid the ribbon keeps the shape it was laughed out in; further out it is swept into the spinning arm
    const sb = SP(rb.tb);
    const arm = (rr) => {
      const w = sstep(RL, RL * 2.4, rr);
      const th = (armTh(0, rr, rb.tb, sb) * (1 - w) + armTh(0, rr, T, sp) * w) + rb.off;
      return diskP(rr * sp.grow, th, 30 * Math.sin(rr / 190 + rb.ph));
    };
    if (r >= RL) return arm(r);
    // launch: a cubic out of the mouth that hands off smoothly to the spiral arm
    const u = r / RL;
    const A = arm(RL), tA = norm(sub(arm(RL + 12), A));
    const C1 = add(MOUTH3, mul(rb.launch, RL * 0.75 * sp.grow));
    const C2 = sub(A, mul(tA, RL * 0.5 * sp.grow));
    const a = (1 - u) ** 3, b = 3 * u * (1 - u) ** 2, c = 3 * u * u * (1 - u), d = u ** 3;
    return add(add(mul(MOUTH3, a), mul(C1, b)), add(mul(C2, c), mul(A, d)));
  }

  // ---------- drawing helpers ----------
  function setDepthStyle(Z, s, y) {
    S.wk = clamp(s, 0.35, 2.6);
    S.bk = clamp(s, 0.4, 2.2);
    const hz = clamp((Z - CAM.D * 0.9) / (CAM.D * 1.1), 0, 0.72);
    S.inkC = hz > 0.01 ? css(mixc(PAL.ink, hazeAt(y), Math.min(0.85, hz * 1.25))) : null;
    return hz;
  }
  const col = (c, hz, y) => css(hz > 0.01 ? mixc(c, hazeAt(y), hz) : c);

  // ---------- birds ----------
  // A cloud gull designed in 2D (heading frame), placed by the 3D sim: perspective sets scale,
  // heading, and which way the wings lift (the disk normal as seen on screen).
  function birdGeom(o) {
    const { x, y, hx, hy, L, flap, U } = o;
    const px = -hy, py = hx;
    const sf = Math.sin(flap), cf = Math.cos(flap);
    const sfe = Math.sin(flap - 0.6);
    const span = 1.3 * (0.62 + 0.38 * cf * cf);
    const lT = 0.6 * sf, lE = 0.32 * sfe;
    const S2 = (u, v, l) => [x + (hx * u + px * v) * L + U[0] * l * L, y + (hy * u + py * v) * L + U[1] * l * L];
    const wings = [];
    for (const sg of [-1, 1]) {
      const sw = 0.1 * sf;                                  // tips sweep forward on the upstroke
      const rootF = S2(0.2, sg * 0.07, 0), rootM = S2(-0.08, sg * 0.08, 0), rootB = S2(-0.26, sg * 0.07, 0);
      const elbF = S2(0.3, sg * 0.44 * span, lE), elbM = S2(0.04, sg * 0.44 * span, lE), elbB = S2(-0.14, sg * 0.42 * span, lE);
      const tip = S2(-0.1 + sw, sg * 1.02 * span, lT);
      const trail = [];
      // cloud-puff scallops along the trailing edge: tip → elbow → root
      const seg = (a, b, n, bump) => {
        for (let k = 1; k <= n; k++) {
          const u = (k - 0.5) / n;
          const q = [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
          trail.push([q[0] - hx * bump * L, q[1] - hy * bump * L]);
          if (k < n) { const u2 = k / n; trail.push([a[0] + (b[0] - a[0]) * u2, a[1] + (b[1] - a[1]) * u2, 1]); }
        }
      };
      seg(tip, elbB, 2, 0.065);
      trail.push([...elbB]);
      seg(elbB, rootB, 1, 0.07);
      const poly = [rootF, S2(0.3, sg * 0.24 * span, lE * 0.5), elbF, S2(0.14, sg * 0.75 * span, (lE + lT) * 0.5), [...tip, 1], ...trail, rootB];
      const shade = [rootM, elbM, S2(-0.1, sg * 0.74 * span, (lE + lT) * 0.5), [...tip, 1], ...trail, rootB];
      wings.push({ sg, poly, shade, tip, lift: lT });
    }
    const body = [S2(0.46, 0, 0.02), S2(0.38, 0.085, 0.02), S2(0.16, 0.125, 0), S2(-0.1, 0.09, 0), S2(-0.28, 0.05, 0),
      S2(-0.46, 0.15, 0), S2(-0.5, 0.06, 0), S2(-0.53, -0.04, 0), S2(-0.46, -0.15, 0), S2(-0.28, -0.05, 0), S2(-0.1, -0.09, 0), S2(0.16, -0.125, 0), S2(0.38, -0.085, 0.02)];
    body[0].push(1);
    const eye = S2(0.32, 0.045, 0.02);
    return { wings, body, eye };
  }

  function stretch(pts, o) {
    if (!o.smear) return pts;
    const { x, y, vx, vy, sp } = o, ux = -vx / sp, uy = -vy / sp, L = o.L;
    return pts.map((p) => {
      const d = (p[0] - x) * ux + (p[1] - y) * uy;
      const k = sstep(-0.3 * L, 0.7 * L, d) * o.smear;
      return [p[0] + ux * k, p[1] + uy * k, p[2]];
    });
  }

  function drawBird2(o) {
    const hz = setDepthStyle(o.Z, o.s, o.y);
    const cream = col(PAL.cream, hz, o.y), lav = col(PAL.lav, hz, o.y), lavD = col(PAL.lavD, hz, o.y);
    const gold = col(PAL.goldL, hz * 1.2, o.y);
    const g = birdGeom(o);
    const lw = 2.7;
    // the wing lifted toward us / away: draw the one whose tip is lower on screen-normal first
    const ws = g.wings.slice().sort((a, b) => a.lift * a.sg - b.lift * b.sg);
    const wing = (w, far) => {
      const poly = E.shape(stretch(w.poly, o), 1.1);
      E.fill(poly, cream);
      E.clipTo(poly, () => E.fill(E.shape(stretch(w.shade, o), 1.1), far ? lavD : lav, false));
      E.rim(poly, (far ? 1 : 1.8) * S.wk + 0.8, gold);
      E.outline(poly, { w: lw, pieces: 1, t0: 10, t1: 4, min: 0.25, joint: 0.3, side: 1, shade: 0.9 });
    };
    wing(ws[0], true);
    wing(ws[1], false);
    const bd = E.shape(stretch(g.body, o), 1);
    E.fill(bd, cream);
    E.clipTo(bd, () => E.fill(bd.map((p) => [p[0] - S.light[0] * 0.09 * o.L, p[1] - S.light[1] * 0.09 * o.L]), lav, false));
    E.clipTo(bd, () => E.fill(bd.map((p) => [p[0] - S.light[0] * 0.03 * o.L, p[1] - S.light[1] * 0.03 * o.L]), cream, false));
    E.rim(bd, 1.4 * S.wk + 0.6, gold);
    E.outline(bd, { w: lw, pieces: 1, t0: 8, t1: 8, side: 1, shade: 0.8, joint: 0.6 });
    if (o.L > 34 && !o.smear) {
      const c = S.ctx; c.fillStyle = S.inkC || E.INK;
      c.beginPath(); c.arc(g.eye[0], g.eye[1], Math.max(1.3, o.L * 0.028), 0, TAU); c.fill();
    }
  }

  // posFn(T) -> 3D position or null
  function birdItem(posFn, Lw, flap, T, uK = 0.45) {
    const P = posFn(T), Pn = posFn(T + 1 / 24), Pp = posFn(T - 1 / 12);
    if (!P || !Pn || !Pp) return null;
    const q = proj(P);
    if (q[2] < 170) return null;
    const qn = proj(Pn), qp = proj(Pp);
    let hx = qn[0] - proj(posFn(T - 1 / 24) || Pp)[0], hy = qn[1] - proj(posFn(T - 1 / 24) || Pp)[1];
    const hl = Math.hypot(hx, hy) || 1; hx /= hl; hy /= hl;
    const L = Lw * q[3];
    const un = proj(add(P, mul(nn, Lw)));
    let U = [(un[0] - q[0]) / L * uK, (un[1] - q[1]) / L * uK];
    { const along = U[0] * hx + U[1] * hy; U = [U[0] - 0.75 * along * hx, U[1] - 0.75 * along * hy]; }
    const ul = Math.hypot(U[0], U[1]); if (ul > 0.32) U = [U[0] * 0.32 / ul, U[1] * 0.32 / ul];
    const vx = q[0] - qp[0], vy = q[1] - qp[1], sp = Math.hypot(vx, vy);
    const smear = sp > 36 && q[3] > 1.2 ? Math.min(sp * 0.5, L * 0.8) : 0;
    const o = { x: q[0], y: q[1], hx, hy, L, flap, U, Z: q[2], s: q[3], vx, vy, sp, smear };
    return {
      Z: q[2], s: q[3], x: q[0], y: q[1],
      draw: () => {
        if (smear) {
          setDepthStyle(q[2], q[3], q[1]);
          // curved drybrush speed lines that follow the actual path
          const hist = [0, 0.025, 0.05, 0.075, 0.1].map((dt) => posFn(T - dt)).filter(Boolean).map((p) => proj(p));
          const g = birdGeom(o);
          const anchors = sp > 55 && q[3] > 1.3 ? [g.wings[0].tip, g.wings[1].tip] : [];
          anchors.forEach((a, i) => {
            const ox = a[0] - q[0], oy = a[1] - q[1];
            const pts = hist.map((h, k) => [h[0] + ox * (1 - 0.1 * k), h[1] + oy * (1 - 0.1 * k)]);
            if (pts.length > 2) E.brushPoly(E.spline(pts, false, 4), { w: 1.8, t0: 3, t1: 60, min: 0.02, press: 0.5 });
          });
        }
        drawBird2(o);
      },
    };
  }

  // ---------- fish ----------
  function drawFish(p, ax, ay, len, swish, Z, s, sy, small) {
    const hz = setDepthStyle(Z, s, sy);
    const cream = col(PAL.cream, hz, sy), lav = col(PAL.lav, hz, sy), gold = col(PAL.goldL, hz * 1.2, sy);
    const nx = -ay, ny = ax;
    const Lp = len, Wd = len * 0.42;
    const at = (u, v) => [p[0] + ax * u * Lp + nx * v * Wd, p[1] + ay * u * Lp + ny * v * Wd];
    // body points: nose at u=0.5, tail root at u=-0.32
    const body = [at(0.52, 0), at(0.4, 0.42), at(0.12, 0.56), at(-0.18, 0.34), [...at(-0.32, 0.05), 1], [...at(-0.32, -0.05), 1], at(-0.18, -0.3), at(0.12, -0.5), at(0.4, -0.4)];
    body[0].push(1);
    const ta = 0.5 * swish;
    const tc = Math.cos(ta), ts = Math.sin(ta);
    const tailL = (u, v) => { const uu = -0.3 + (u * tc - v * ts), vv = u * ts + v * tc; return at(uu, vv); };
    const tail = [tailL(0, 0.06), [...tailL(-0.28, 0.46), 1], tailL(-0.2, 0.0), [...tailL(-0.28, -0.46), 1], tailL(0, -0.06)];
    const fin = [at(0.18, 0.5), [...at(-0.02, 0.86), 1], at(-0.12, 0.4)];
    const tp = E.shape(tail, 1);
    E.fill(tp, cream);
    if (!small) E.outline(tp, { w: 2.2, pieces: 1, t0: 5, t1: 5 });
    const fp = E.shape(fin, 1);
    E.fill(fp, lav);
    if (!small) E.outline(fp, { w: 2, pieces: 1, t0: 5, t1: 5 });
    const bp = E.shape(body, 1);
    E.fill(bp, cream);
    // belly shadow: the side away from the sun
    const away = (nx * -S.light[0] + ny * -S.light[1]) > 0 ? -1 : 1;
    E.clipTo(bp, () => E.fill(bp.map((q) => [q[0] - nx * away * Wd * 0.36, q[1] - ny * away * Wd * 0.36]), lav, false));
    E.rim(bp, 1.4 * S.wk + 0.6, gold);
    E.outline(bp, { w: small ? 1.6 : 2.4, pieces: 1, t0: 6, t1: 6, side: 1, shade: 0.7 });
    if (!small && len > 26) {
      const ey = at(0.3, 0.12 * -away);
      S.ctx.fillStyle = S.inkC || E.INK; S.ctx.beginPath(); S.ctx.arc(ey[0], ey[1], Math.max(1.4, len * 0.045), 0, TAU); S.ctx.fill();
    }
  }

  // ---------- ribbons ----------
  // past the launch, a ribbon that crosses the kid wraps BEHIND them (never over the face)
  let MO2 = [0, 0];
  function behindKid(Cs, c0, c1, tail, head, N) {
    const hx = MO2[0] + 50, hy = MO2[1] - 80;
    for (let i = c0; i <= c1; i++) {
      const r = tail + (head - tail) * i / N;
      if (r < RL * 0.45) return false;
      const p = Cs[i];
      if (Math.hypot(p[0] - hx, p[1] - hy) < 200) return true;
      const bx = (p[0] - CAM.cx - 10) / 190, by = (p[1] - CAM.cy - 150) / 300;
      if (bx * bx + by * by < 1) return true;
    }
    return false;
  }
  function ribbonItems(rb, T, sp, items) {
    const rr = ribbonRange(rb, T);
    if (!rr) return;
    let [tail, head, age] = rr;
    // stop the ribbon where it would pass through the lens
    for (let k = 0; k <= 40; k++) {
      const r = tail + (head - tail) * k / 40;
      if (proj(ribbonC(rb, r, T, sp))[2] < 380) { head = Math.max(tail + 60, r); break; }
    }
    const N = 90;
    const C = [], Cs = [];
    for (let i = 0; i <= N; i++) {
      const r = tail + (head - tail) * i / N;
      C.push(ribbonC(rb, r, T, sp));
    }
    const E1 = [], E2 = [], Zs = [], Ss = [], face = [], TWc = [];
    for (let i = 0; i <= N; i++) {
      const u = i / N;
      const r = tail + (head - tail) * u;
      const t3 = norm(sub(C[Math.min(N, i + 1)], C[Math.max(0, i - 1)]));
      const m = norm(cross(nn, t3));
      // hand-drawn ribbons mostly show their face: start from the camera-facing broad side, twist about the path
      const ac = norm(add(mul(norm(cross(t3, add(C[i], [0, 0, CAM.D]))), 0.75), mul(m, 0.25)));
      const tw = 1.75 * Math.sin(r / 420 + rb.ph + 1.5 * T);
      TWc[i] = Math.cos(tw);
      const a = norm(add(mul(ac, Math.cos(tw)), mul(cross(t3, ac), Math.sin(tw))));
      const thin = tail < 1 ? 0.55 + 0.45 * sstep(0, 0.25, u) : sstep(0, 0.3, u);
      const hw = rb.w * (thin) * Math.pow(1 - sstep(0.78, 1.0, u), 0.8) * (rb.vortex ? 0.55 + 0.45 * sstep(0, 1, r / 900) : 1);
      const c = proj(C[i]);
      const hwc = Math.min(hw, (rb.vortex ? 14 : 30) / Math.max(0.2, c[3]));
      const j1 = noise1(i * 0.21, S.draw * 13 + rb.id) * 1.4, j2 = noise1(i * 0.21 + 50, S.draw * 13 + rb.id) * 1.4;
      const p1 = proj(add(C[i], mul(a, hwc))), p2 = proj(sub(C[i], mul(a, hwc)));
      E1.push([p1[0] + j1, p1[1] + j2]); E2.push([p2[0] - j2, p2[1] + j1]);
      Cs.push(c); Zs.push(c[2]); Ss.push(c[3]);
    }
    // facing with hysteresis so near edge-on stretches don't flicker into stripes
    const cr = [];
    for (let i = 0; i < N; i++) {
      const tx = Cs[i + 1][0] - Cs[i][0], ty = Cs[i + 1][1] - Cs[i][1];
      const ax = E1[i][0] - E2[i][0], ay = E1[i][1] - E2[i][1];
      cr.push((tx * ay - ty * ax) / ((Math.hypot(tx, ty) * Math.hypot(ax, ay)) || 1));
    }
    for (let i = 0; i < N; i++) face.push(TWc[i] >= 0 ? 1 : -1);
    face.push(face[N - 1]);
    // chunk it so it can weave in front of and behind the kid
    const CH = 10;
    for (let c0 = 0; c0 < N; c0 += CH) {
      const c1 = Math.min(N, c0 + CH);
      let zs = 0, ss = 0;
      for (let i = c0; i <= c1; i++) { zs += Zs[i]; ss += Ss[i]; }
      const Zc = zs / (c1 - c0 + 1), sc = ss / (c1 - c0 + 1);
      if (Zc < 150) continue;
      const yc = Cs[(c0 + c1) >> 1][1];
      items.push({
        Z: behindKid(Cs, c0, c1, tail, head, N) ? Math.max(Zc, CAM.D + 5) : Zc, s: sc, x: Cs[(c0 + c1) >> 1][0], y: yc, rib: true,
        draw: () => {
          const hz = setDepthStyle(Zc, sc, yc);
          const cream = col(PAL.cream, hz, yc), lav = col(PAL.lav, hz, yc), gold = col(PAL.gold, hz, yc), goldL = col(PAL.goldL, hz, yc);
          const b1 = Math.min(N, c1 + 1);
          // fills by facing runs
          let i = c0;
          while (i < b1) {
            let j = i; const fc = face[i];
            while (j < b1 && face[j] === fc) j++;
            const A = E1.slice(i, j + 1), B = E2.slice(i, j + 1);
            const poly = [...A, ...B.reverse()];
            S.ctx.fillStyle = fc > 0 ? cream : lav;
            S.ctx.beginPath(); E.pathOf(poly); S.ctx.fill();
            // gold edge band along E1
            const G = E1.slice(i, j + 1).map((p, k) => { const q = E2[i + k]; return [p[0] + (q[0] - p[0]) * 0.24, p[1] + (q[1] - p[1]) * 0.24]; });
            S.ctx.fillStyle = fc > 0 ? gold : goldL;
            S.ctx.beginPath(); E.pathOf([...E1.slice(i, j + 1), ...G.reverse()]); S.ctx.fill();
            i = j;
          }
          // ink both edges; taper only at the true ends
          const wInk = rb.vortex ? 2.2 : 3.4;
          const t0 = c0 === 0 ? 30 : 0.01, t1 = c1 === N ? 40 : 0.01;
          E.brushPoly(E1.slice(c0, b1 + (b1 < N ? 1 : 0)), { w: wInk * 1.15, t0, t1, min: c0 === 0 ? 0.05 : 1, press: 0.25, side: 0 });
          E.brushPoly(E2.slice(c0, b1 + (b1 < N ? 1 : 0)), { w: wInk * 0.8, t0, t1, min: c0 === 0 ? 0.05 : 1, press: 0.25, side: 0 });
          // twist creases
          for (let k = c0 + 1; k < b1; k++) if (face[k] !== face[k - 1]) E.brushPoly([E1[k], E2[k]], { w: 2.2, t0: 3, t1: 3, min: 0.3 });
        },
      });
    }
    // fresh-laugh speed lines streaming beside the newborn ribbon
    if (age < 0.9 && !rb.comp && !rb.vortex) {
      const k = 1 - age / 0.9;
      for (let L = 0; L < 3; L++) {
        const i0 = Math.floor(N * (0.25 + 0.18 * L)), i1 = Math.min(N, i0 + 22);
        const zc = Zs[i0], sc = Ss[i0];
        items.push({
          Z: behindKid(Cs, i0, i1, tail, head, N) ? CAM.D + 4 : zc - 1, s: sc, x: Cs[i0][0], y: Cs[i0][1],
          draw: () => {
            setDepthStyle(zc, sc, Cs[i0][1]);
            const off = (L % 2 ? 1 : -1) * (18 + 10 * L) * sc;
            const pts = [];
            for (let i = i0; i <= i1; i++) {
              const a = Cs[Math.max(0, i - 1)], b = Cs[Math.min(N, i + 1)];
              const tx = b[0] - a[0], ty = b[1] - a[1], l = Math.hypot(tx, ty) || 1;
              pts.push([Cs[i][0] - ty / l * off, Cs[i][1] + tx / l * off]);
            }
            E.brushPoly(pts, { w: 2.6 * k + 0.6, t0: 40, t1: 40, min: 0.02, press: 0.4 });
          },
        });
      }
    }
    return { head: C[N], headR: head, C, tail, rb };
  }

  // ---------- background ----------
  const cloudSea = [];
  const lowP = (tone) => tone === 0
    ? { cream: '#e8f0fb', shade: '#9fbbe9', ink: '#6c86b8', lw: 2.2 }
    : { cream: '#f9f4e8', shade: '#a6bbe8', ink: '#52689a', lw: 2.6 };
  [[60, 1900, 640, 380, 51, 0], [620, 1880, 700, 420, 52, 0], [1100, 1910, 600, 380, 53, 0],
    [120, 2350, 900, 640, 54, 1], [980, 2380, 900, 640, 56, 1]].forEach(([x, y, w, h, sd, tone]) => {
    cloudSea.push({ cs: Sky.cumulus(x, y, w, h, sd, 4, srnd(57, sd) * 0.2), o: lowP(tone), tone, sd });
  });

  // static paper grain
  const paper = document.createElement('canvas');
  paper.width = W; paper.height = H;
  (() => {
    const p = paper.getContext('2d');
    const img = p.createImageData(W, H);
    let s = 12345;
    const r = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    for (let i = 0; i < W * H; i++) {
      const v = 200 + r() * 55;
      img.data[i * 4] = v; img.data[i * 4 + 1] = v * 0.985; img.data[i * 4 + 2] = v * 0.95; img.data[i * 4 + 3] = 255;
    }
    p.putImageData(img, 0, 0);
    p.globalAlpha = 0.05;
    for (let i = 0; i < 260; i++) {
      p.fillStyle = r() < 0.5 ? '#8a7a60' : '#ffffff';
      p.beginPath(); p.ellipse(r() * W, r() * H, 20 + r() * 120, 10 + r() * 60, r() * 3, 0, 7); p.fill();
    }
  })();
  const kidLayer = document.createElement('canvas'); kidLayer.width = W; kidLayer.height = H;
  const nearLayer = document.createElement('canvas'); nearLayer.width = W; nearLayer.height = H;
  const SUN = [70, 120];

  function background(T) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    SKY.forEach(([u, c]) => g.addColorStop(u, css(c)));
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // sun bloom
    const rg = ctx.createRadialGradient(SUN[0], SUN[1], 0, SUN[0], SUN[1], 900);
    rg.addColorStop(0, 'rgba(255,250,225,1)'); rg.addColorStop(0.08, 'rgba(255,236,170,0.9)');
    rg.addColorStop(0.25, 'rgba(255,214,120,0.35)'); rg.addColorStop(0.6, 'rgba(120,190,255,0.12)'); rg.addColorStop(1, 'rgba(120,190,255,0)');
    ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);
    // god rays
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 7; i++) {
      const a = 0.35 + i * 0.17 + 0.02 * Math.sin(T * 0.8 + i);
      const wd = 0.03 + 0.03 * rnd(70, i);
      ctx.fillStyle = `rgba(255,230,170,${0.035 + 0.03 * rnd(71, i)})`;
      ctx.beginPath(); ctx.moveTo(SUN[0], SUN[1]);
      ctx.lineTo(SUN[0] + Math.cos(a - wd) * 2600, SUN[1] + Math.sin(a - wd) * 2600);
      ctx.lineTo(SUN[0] + Math.cos(a + wd) * 2600, SUN[1] + Math.sin(a + wd) * 2600);
      ctx.fill();
    }
    ctx.restore();
    // cloud sea far below
    S.wk = 0.75; S.bk = 0.7; S.inkC = null;
    cloudSea.forEach((c, i) => {
      S.sid = 3000 + i * 500;
      const dx = (c.tone ? -14 : -7) * T;
      Sky.drawGroup(c.cs, { ...c.o, t: T / 3, dx, dy: 0 });
    });
    // aerial haze over the far bank
    const hg = ctx.createLinearGradient(0, 1450, 0, 1900);
    hg.addColorStop(0, 'rgba(150,205,250,0)'); hg.addColorStop(0.45, 'rgba(165,212,250,0.45)'); hg.addColorStop(1, 'rgba(165,212,250,0.15)');
    ctx.fillStyle = hg; ctx.fillRect(0, 1450, W, 470);
  }

  // flat cirrus streaks lying in the disk: the galaxy's arms read at a glance
  const streaks = [];
  for (let j = 0; j < NA; j++) for (let k = 0; k < 4; k++) {
    streaks.push({ j, d: srnd(80, j, k) * 0.12 + 0.02, r0: 340 + 160 * rnd(81, j, k), r1: 1000 + 500 * rnd(82, j, k), w: 0.05 + 0.05 * rnd(83, j, k), tone: k % 2 });
  }
  let skyLite1, skyLite2;
  function drawStreaks(T, sp) {
    if (!skyLite1) {
      skyLite1 = ctx.createLinearGradient(0, 0, 0, H); skyLite2 = ctx.createLinearGradient(0, 0, 0, H);
      SKY.forEach(([u, c]) => { skyLite1.addColorStop(u, css(mixc(c, PAL.white, 0.1))); skyLite2.addColorStop(u, css(mixc(c, PAL.white, 0.18))); });
    }
    for (const st of streaks) {
      const top = [], bot = [];
      const N = 60;
      for (let i = 0; i <= N; i++) {
        const u = i / N, r = st.r0 + (st.r1 - st.r0) * u;
        const th = armTh(st.j, r, T, sp) + st.d;
        const hw = st.w * Math.sin(Math.PI * Math.pow(u, 0.7)) ** 0.8;
        const a = proj(diskP(r * sp.grow, th + hw, 0)), b = proj(diskP(r * sp.grow, th - hw, 0));
        if (a[2] < 120 || b[2] < 120) break;
        top.push([a[0], a[1]]); bot.push([b[0], b[1]]);
      }
      if (top.length < 3) continue;
      const poly = [...top, ...bot.reverse()];
      ctx.fillStyle = st.tone ? skyLite1 : skyLite2;
      ctx.beginPath(); E.pathOf(poly); ctx.fill();
    }
  }

  function flare() {
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    const dx = CAM.cx - SUN[0], dy = CAM.cy - SUN[1];
    [[0.55, 46, 'rgba(255,200,120,0.10)'], [0.8, 22, 'rgba(160,255,220,0.12)'], [1.25, 80, 'rgba(255,170,120,0.07)'], [1.6, 30, 'rgba(180,200,255,0.10)']].forEach(([u, r, c]) => {
      ctx.fillStyle = c;
      ctx.beginPath();
      for (let k = 0; k < 6; k++) { const a = k / 6 * TAU + 0.3; ctx.lineTo(SUN[0] + dx * u + Math.cos(a) * r, SUN[1] + dy * u + Math.sin(a) * r); }
      ctx.fill();
    });
    const rg = ctx.createRadialGradient(SUN[0], SUN[1], 0, SUN[0], SUN[1], 260);
    rg.addColorStop(0, 'rgba(255,255,240,0.9)'); rg.addColorStop(0.3, 'rgba(255,240,200,0.25)'); rg.addColorStop(1, 'rgba(255,240,200,0)');
    ctx.fillStyle = rg; ctx.fillRect(0, 0, 600, 600);
    ctx.restore();
  }

  // comic "HA!" burst around the head for the first drawings of each laugh
  function laughBurst(T) {
    let a = 9;
    for (const L of LAUGHS) if (T - L >= 0 && T - L < a) a = T - L;
    if (a > 0.34) return;
    const k = 1 - a / 0.34;
    const [mx, my] = Kid.mouth();
    S.wk = 0.9; S.bk = 1; S.inkC = null;
    for (let i = 0; i < 13; i++) {
      const ang = -3.3 + i * 0.3 + srnd(S.draw, i, 90) * 0.06;
      const r0 = 175 + 70 * (1 - k) + 25 * rnd(91, i), r1 = r0 + (50 + 50 * rnd(92, i)) * (0.4 + k);
      const cx = mx + 30, cy = my - 110;
      const seg = [[cx + Math.cos(ang) * r0, cy + Math.sin(ang) * r0], [cx + Math.cos(ang) * r1, cy + Math.sin(ang) * r1]];
      if (i % 3 === 1) E.brushPoly(seg, { w: 12 * k + 3, t0: 6, t1: 30, min: 0.1, color: '#ffc94a' });
      else E.brushPoly(seg, { w: 8 * k + 2, t0: 4, t1: 26, min: 0.1 });
    }
  }

  // ---------- frame ----------
  function birdTest() {
    ctx.fillStyle = '#1a6ae0'; ctx.fillRect(0, 0, W, H);
    S.inkC = null; S.M = [1, 0, 0, 1, 0, 0];
    for (let r = 0; r < 6; r++) for (let c = 0; c < 4; c++) {
      const hd = r * 1.05 + 0.3, fl = c * TAU / 4;
      const x = 150 + c * 260, y = 180 + r * 300, L = 90;
      S.sid = 500 + r * 10 + c;
      drawBird2({ x, y, hx: Math.cos(hd), hy: Math.sin(hd), L, flap: fl, U: [0.1, -0.4], Z: CAM.D, s: 1.4, smear: 0 });
    }
  }
  window.renderFrame = (f) => {
    if (window.BIRDTEST) { S.ctx = ctx; S.draw = f >> 1; return birdTest(); }
    const d = Math.floor(f / 2);
    const T = (2 * d) / FPS;
    S.draw = d;
    S.ctx = ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    S.M = [1, 0, 0, 1, 0, 0];
    setBasis();
    aimRibbons();
    const sp = SP(T), spP = SP(T - 1 / 12);
    // slow push-in on the camera
    CAM.f = 1000 * (1 + 0.05 * T / 3);

    // kid layer first (gives the mouth position for the ribbons)
    const kc = kidLayer.getContext('2d');
    kc.setTransform(1, 0, 0, 1, 0, 0); kc.clearRect(0, 0, W, H);
    S.ctx = kc; S.wk = 0.62; S.bk = 0.62; S.inkC = null; S.sid = 0;
    const ks = 0.45 * CAM.f / 1000;
    Kid.draw(T, { x: CAM.cx + 10, y: CAM.cy + 150 * ks / 0.45, s: ks, rot: 0.06, laughs: LAUGHS, rim: 5, scarf: { a0: -0.15, bend: 1.2, len: 1150 } });
    const mo = Kid.mouth();
    MO2 = mo;
    MOUTH3 = [(mo[0] - CAM.cx) * (CAM.D - 40) / CAM.f, (mo[1] - CAM.cy) * (CAM.D - 40) / CAM.f, -40];
    S.ctx = ctx;

    S.wk = 1; S.bk = 1; S.inkC = null;
    background(T);

    drawStreaks(T, sp);
    // the galaxy's core light behind the kid
    const cg = ctx.createRadialGradient(CAM.cx, CAM.cy - 40, 0, CAM.cx, CAM.cy - 40, 560);
    cg.addColorStop(0, 'rgba(255,246,214,0.7)'); cg.addColorStop(0.35, 'rgba(255,232,170,0.3)'); cg.addColorStop(1, 'rgba(255,232,170,0)');
    ctx.fillStyle = cg; ctx.fillRect(0, 0, W, H);
    // collect depth items
    const items = [];
    const heads = [];
    ribbons.forEach((rb) => { S.sid = 20000 + rb.id * 100; const h = ribbonItems(rb, T, sp, items); if (h) heads.push(h); });
    birds.forEach((b) => {
      const it = birdItem((TT) => birdPos(b, TT, SP(TT)), b.L, b.ph + TAU * b.fr * T, T);
      if (it) { it.sid = 30000 + b.id * 400; items.push(it); }
    });
    // V formations chasing each ribbon head
    heads.forEach((h) => {
      const rb = h.rb;
      if (rb.comp || rb.vortex) return;
      for (let k = 0; k < 7; k++) {
        const row = Math.ceil(k / 2), side = k === 0 ? 0 : (k % 2 ? 1 : -1);
        const at = (TT, spx) => {
          const rr = ribbonRange(rb, TT); if (!rr) return null;
          const r = Math.max(rr[0] + 40, rr[1] - 110 - row * 95);
          const C0 = ribbonC(rb, r, TT, spx), C1 = ribbonC(rb, r + 20, TT, spx);
          const m = norm(cross(nn, sub(C1, C0)));
          return add(add(C0, mul(m, side * row * 70)), mul(nn, 40 + 14 * row));
        };
        const it = birdItem((TT) => at(TT, SP(TT)), 46 - row * 3, rb.id * 1.3 + k * 0.7 + TAU * 3.1 * T, T);
        if (it) { it.sid = 60000 + rb.id * 4000 + k * 400; items.push(it); }
      }
    });
    // fly-bys
    FLY.forEach((fb, i) => [[0, 0, 0]].forEach(([ox, oy, k]) => {
      const it = birdItem((TT) => flyPos(fb, TT - k * 0.04, [ox, oy]), fb.L * (1 - 0.1 * k), 1.3 * k + TAU * 3.4 * T, T, 0.2);
      if (it) { it.sid = 120000 + i * 3000 + k * 500; items.push(it); }
    }));
    // fish schools
    schools.forEach((sc) => {
      const pos = (TT, spx, i) => {
        const r = sc.r0 * Math.exp(0.05 * TT);
        const Cn = diskP(r * spx.grow, armTh(sc.j, r, TT, spx) + sc.d, sc.h);
        const a = i / sc.n * TAU + sc.spin * TT + rnd(40, sc.id, i) * 0.5;
        const rr = sc.R * (0.45 + 0.55 * rnd(41, sc.id, i));
        return add(Cn, add(add(mul(e1, Math.cos(a) * rr), mul(e2, Math.sin(a) * rr)), mul(nn, 0.5 * sc.R * Math.sin(2 * a + i))));
      };
      for (let i = 0; i < sc.n; i++) {
        const P = pos(T, sp, i), Pn = pos(T + 1 / 24, SP(T + 1 / 24), i), Pp = pos(T - 1 / 24, SP(T - 1 / 24), i);
        const q = proj(P), qn = proj(Pn), qp = proj(Pp);
        if (q[2] < 160) continue;
        let ax = qn[0] - qp[0], ay = qn[1] - qp[1]; const l = Math.hypot(ax, ay) || 1; ax /= l; ay /= l;
        const len = (34 + 10 * rnd(42, sc.id, i)) * q[3];
        const sw = Math.sin(TAU * 3.5 * T + i * 1.1);
        items.push({ Z: q[2], s: q[3], x: q[0], y: q[1], sid: 90000 + sc.id * 1000 + i * 40, draw: () => drawFish([q[0], q[1]], ax, ay, len, sw, q[2], q[3], q[1], len < 14) });
      }
    });
    // distant flock: simple flapping ink ticks, only where small
    far.forEach((b, i) => {
      const pos = (TT, spx) => { const r = b.r0 * Math.exp(0.05 * TT); return diskP(r * spx.grow, armTh(b.j, r, TT, spx) + b.d, b.h); };
      const q = proj(pos(T, sp));
      if (q[2] < 200 || q[3] > 0.75 || q[0] < -40 || q[0] > W + 40 || q[1] < -40 || q[1] > H + 40) return;
      const qn = proj(pos(T + 1 / 24, SP(T + 1 / 24)));
      let ax = qn[0] - q[0], ay = qn[1] - q[1]; const l = Math.hypot(ax, ay) || 1; ax /= l; ay /= l;
      items.push({ Z: q[2], s: q[3], x: q[0], y: q[1], draw: () => {
        const hz = setDepthStyle(q[2], q[3], q[1]);
        const z = b.L * q[3], fl = Math.sin(b.ph + TAU * b.fr * T);
        const nx = -ay, ny = ax;
        const P = (u, v) => [q[0] + ax * u * z + nx * v * z, q[1] + ay * u * z + ny * v * z];
        const up = 0.55 * fl;
        const pts = [P(-0.25, -1), P(0.12, -0.45), P(0, 0), P(0.12, 0.45), P(-0.25, 1)].map((p, k) => k === 0 || k === 4 ? [p[0] - S.light[0] * up * z * 0.6, p[1] - S.light[1] * up * z * 0.6] : p);
        S.wk = 1;
        E.brushPoly(pts, { w: Math.max(2.2, z * 0.22), t0: z * 0.5, t1: z * 0.5, min: 0.2, press: 0, color: S.inkC || E.INK });
        E.brushPoly(pts, { w: Math.max(1, z * 0.12), t0: z * 0.5, t1: z * 0.5, min: 0.1, press: 0, color: col(PAL.cream, hz, q[1]) });
      } });
    });
    // galaxy dust
    dust.forEach((p, i) => {
      const r = p.r0 * Math.exp(0.05 * T);
      const q = proj(diskP(r * sp.grow, armTh(p.j, r, T, sp) + p.d, p.h));
      if (q[2] < 200) return;
      items.push({ Z: q[2], s: q[3], x: q[0], y: q[1], draw: () => {
        const hz = clamp((q[2] - CAM.D * 0.9) / (CAM.D * 1.1), 0, 0.72);
        const c = S.ctx;
        c.fillStyle = css(mixc(PAL.cream, hazeAt(q[1]), hz), 0.9);
        const z = p.sz * q[3];
        c.beginPath(); c.ellipse(q[0], q[1], z * 1.3, z * 0.8, -0.6, 0, TAU); c.fill();
      } });
    });

    if (window.DEBUG) for (let j = 0; j < 2; j++) {
      ctx.strokeStyle = j ? '#f0f' : '#0f0'; ctx.lineWidth = 3; ctx.beginPath();
      for (let r = 200; r < 2000; r += 10) { const q = proj(diskP(r * sp.grow, armTh(j, r, T, sp), 0)); if (q[2] > 100) ctx.lineTo(q[0], q[1]); }
      ctx.stroke();
    }
    items.sort((a, b) => b.Z - a.Z);
    const NEAR = 2.0;
    const nc = nearLayer.getContext('2d');
    nc.setTransform(1, 0, 0, 1, 0, 0); nc.clearRect(0, 0, W, H);
    let kidDrawn = false;
    for (const it of items) {
      if (!kidDrawn && it.Z < CAM.D) {
        S.wk = 1; S.inkC = null;
        ctx.drawImage(kidLayer, 0, 0);
        laughBurst(T);
        kidDrawn = true;
      }
      if (it.sid !== undefined) S.sid = it.sid;
      if (it.s > NEAR) { S.ctx = nc; it.draw(); S.ctx = ctx; }
      else it.draw();
    }
    if (!kidDrawn) { ctx.drawImage(kidLayer, 0, 0); laughBurst(T); }
    ctx.save(); ctx.filter = 'blur(4px)'; ctx.drawImage(nearLayer, 0, 0); ctx.restore();
    S.wk = 1; S.bk = 1; S.inkC = null;

    flare();
    ctx.globalCompositeOperation = 'multiply';
    ctx.globalAlpha = 0.16;
    ctx.drawImage(paper, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    ctx.globalAlpha = 1;
  };
})();
