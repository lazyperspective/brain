// THE KID, falling head-first through the storm. Built from ../../src/kid.js:
// same head, hair, grin, tee, shorts, proportions and part() cel method; re-posed
// into a tumbling dive, drained to storm values, and given (for the first time) open eyes.
'use strict';

const Kid = (() => {
  const { S, rnd, srnd, noise1, push, pop, translate, rotate, scale } = E;
  const TAU = Math.PI * 2;
  const mix = Storm.mix;

  // drained storm palette (one flat tone + one crisp shadow tone per colour).
  // `warm` (0..1) lets a little life back into the skin during the reveal.
  let C = {};
  function palette(warm) {
    C = {
      skin: mix('#dcc2b4', '#f6cfb4', warm), skinS: mix('#9c8696', '#c98f98', warm),
      skinLn: mix('#7d6474', '#b06672', warm),
      tee: '#dddbe8', teeS: '#8f8bab', teeLn: '#6c688c',
      pants: '#a39d88', pantsS: '#6c6759', pantsLn: '#4e4a40',
      hair: '#4a3d41', hairS: '#231b21', hairL: '#7d6d71',
      mouth: '#3a1820', tongue: mix('#a77682', '#e8737a', warm), tongueS: mix('#7a5262', '#bf4f64', warm),
      teeth: '#f4f3f8', teethS: '#aeabc6',
      shoe: '#d2d0dc', shoeS: '#8a879f', sole: '#2e2c40',
      blush: `rgba(255,120,130,${0.42 * warm})`,
    };
  }
  palette(0);
  const LW = 6.4;

  // ---------- helpers (from src/kid.js) ----------
  function part(pts, base, o = {}) {
    const poly = E.shape(pts, o.boil);
    E.fill(poly, base);
    if (o.shift || o.shadow || o.inside) {
      E.clipTo(poly, () => {
        if (o.shift) {
          E.fill(poly, o.shade);
          E.fill(poly.map((p) => [p[0] + o.shift[0], p[1] + o.shift[1]]), base);
        }
        if (o.shadow) for (const s of o.shadow) E.fill(E.shape(s, 1.2), o.shade);
        if (o.hatchShade) o.hatchShade(poly);
        if (o.inside) o.inside(poly);
      });
    }
    if (o.ink !== false) E.outline(poly, Object.assign({ w: o.w ?? LW, joint: 0.6 }, o.inkO));
    return poly;
  }
  const ln = (pts, w = 3.2, o = {}) => E.line(pts, Object.assign({ w, t0: 14, t1: 14, min: 0.06 }, o));

  function hatch(x, y, n, len, ang, gap, color = E.INK, w = 1.9) {
    for (let i = 0; i < n; i++) {
      const ox = x + i * gap * Math.cos(ang + 1.57), oy = y + i * gap * Math.sin(ang + 1.57);
      const L = len * (0.7 + 0.3 * Math.sin(i * 2.1));
      ln([[ox, oy], [ox + Math.cos(ang) * L, oy + Math.sin(ang) * L]], w, { color, t0: L * 0.4, t1: L * 0.4, over: 1 });
    }
  }

  function limb(J, Wd, capR = 1) {
    const L = [], R = [];
    for (let i = 0; i < J.length; i++) {
      const a = J[Math.max(0, i - 1)], b = J[Math.min(J.length - 1, i + 1)];
      let tx = b[0] - a[0], ty = b[1] - a[1]; const l = Math.hypot(tx, ty); tx /= l; ty /= l;
      L.push([J[i][0] - ty * Wd[i] / 2, J[i][1] + tx * Wd[i] / 2]);
      R.push([J[i][0] + ty * Wd[i] / 2, J[i][1] - tx * Wd[i] / 2]);
    }
    const n = J.length - 1;
    const e = J[n], p = J[n - 1];
    let tx = e[0] - p[0], ty = e[1] - p[1]; const l = Math.hypot(tx, ty); tx /= l; ty /= l;
    const cap = [e[0] + tx * Wd[n] * 0.45 * capR, e[1] + ty * Wd[n] * 0.45 * capR];
    return [...L, cap, ...R.reverse()];
  }
  // joint chain from a root and a list of [angle, length]
  function chainJ(root, segs) {
    const J = [root.slice()];
    let [x, y] = root;
    for (const [a, l] of segs) { x += Math.cos(a) * l; y += Math.sin(a) * l; J.push([x, y]); }
    return J;
  }
  // storm hatching laid inside the shadow tone of a part (clip region already set by part)
  function shadeHatch(poly, shift, ang = 0.8, gap = 11, w = 2.2, col = '#3b3550') {
    // only where the shadow shows: clip out the shifted base copy
    const ctx = S.ctx;
    ctx.save();
    ctx.beginPath();
    ctx.rect(-5000, -5000, 10000, 10000);
    const q = poly.map((p) => [p[0] + shift[0], p[1] + shift[1]]);
    E.pathOf(q, ctx);
    ctx.clip('evenodd');
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const p of poly) { x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); }
    const M = S.M; S.M = [1, 0, 0, 1, 0, 0];
    Storm.hatchBox(x0, y0, x1, y1, ang, gap, { w, color: col, t0: 20, t1: 30 });
    S.M = M;
    ctx.restore();
  }

  // ---------- pose state ----------
  let P = {};
  const wind = (k, ph = 0) => Math.sin(TAU * (k * P.t) + ph) * P.flutter;

  // ---------- body parts ----------
  function legs() {
    const L = chainJ([-92, 110], [[P.legL[0], 150], [P.legL[1], 150]]);
    const R = chainJ([96, 110], [[P.legR[0], 150], [P.legR[1], 150]]);
    for (const [J, side] of [[L, -1], [R, 1]]) {
      shoe(J[2], J[2][0] - J[1][0], J[2][1] - J[1][1], side);
      part(limb(J, [74, 64, 56], 0), C.skin, { shift: [12, 6], shade: C.skinS, w: LW * 0.9 });
      // knee crease
      ln([[J[1][0] - 14, J[1][1] - 6], [J[1][0], J[1][1] + 2], [J[1][0] + 12, J[1][1] - 4]], 2.6, { color: C.skinLn });
    }
  }
  function shoe(a, dx, dy, side) {
    const l = Math.hypot(dx, dy); dx /= l; dy /= l;
    // foot points roughly perpendicular to the shin, toes outward/forward
    const fx = -dy * side * -1, fy = dx * side * -1;
    const tf = (u, v) => [a[0] + dx * u + fx * v, a[1] + dy * u + fy * v];
    const pts = [tf(-6, -34), tf(6, -38), tf(40, -30, 0), tf(56, 10), tf(52, 70), [...tf(30, 92), 0], tf(10, 80), tf(-8, 40), tf(-12, 0)];
    part(pts, C.shoe, {
      shift: [8, 6], shade: C.shoeS, w: LW * 0.85,
      inside: () => {
        E.fill(E.shape([tf(44, -40), tf(70, 0), tf(66, 90), tf(42, 100), tf(46, 40)], 1), C.sole, false);
        ln([tf(10, 10), tf(24, 30)], 2.4, { color: C.sole });
        ln([tf(4, 26), tf(18, 46)], 2.4, { color: C.sole });
      },
    });
    // sock cuff
    part([tf(-20, -34), tf(-2, -36), tf(-2, 36), tf(-20, 34)], '#f0eff5', { w: LW * 0.7 });
  }

  function shorts() {
    const f = wind(3, 1) * 8;
    const pts = [
      [-165, -28, 1], [-80, -44], [0, -50], [85, -44], [168, -26, 1],
      [184, 50], [196 + f, 140, 1], [130, 156 + f], [56, 150, 1], [14, 96, 1],
      [-30, 150, 1], [-110, 158 - f], [-186 - f * 0.5, 136, 1], [-178, 50],
    ];
    part(pts, C.pants, {
      shade: C.pantsS,
      shadow: [
        [[60, -40], [170, -30], [190, 150], [150, 156], [110, 60]],
        [[-40, 60], [12, 92], [-28, 150], [-80, 155], [-60, 100]],
      ],
      hatchShade: () => {},
      inside: () => {
        ln([[-150, 20], [-110, 30]], 3, { color: C.pantsS });
        ln([[10, 0], [14, 60], [10, 92]], 3, { color: C.pantsLn });
        hatch(120, 30, 5, 30, -1.1, 11, C.pantsLn, 2.4);
      },
    });
    ln([[-162, -5], [-80, -20], [0, -25], [85, -20], [166, -4]], 3.4);
  }

  function tee() {
    // the hem is pushed toward the legs by the rushing air and flutters
    const fl = wind(3, 0.3) * 16, fl2 = wind(3, 1.2) * 12, rip = wind(4, 2.2) * 10;
    const hem = P.hem;
    const pts = [
      [-80, -304], [-150, -296, 1], [-176, -215], [-166, -130], [-180, -40 + hem * 0.6], [-200 + fl * 0.4, 18 + hem + fl2, 1],
      [-120, -4 + hem * 0.7 + rip], [-40, -14 + hem * 0.6], [40, -10 + hem * 0.8 - rip], [110, 6 + hem * 0.7], [196 + fl, 30 + hem + fl2, 1], [182, -20], [194, -60],
      [190, -100], [182, -128], [194, -214], [166, -278, 1], [80, -304],
    ];
    part(pts, C.tee, {
      shade: C.teeS,
      shadow: [
        [[60, -300], [168, -284], [192, -210], [180, -120], [204, -66], [196 + fl, 30 + hem], [100, 4 + hem], [128, -90, 1], [92, -160], [120, -240]],
        [[-184, 8 + hem], [-120, -30], [-50, -10 + hem * 0.6], [-110, -4 + hem * 0.7]],
        [[-30, -250], [24, -190], [6, -120, 1], [-14, -186]],
      ],
      inside: () => {
        ln([[-122, -216], [-96, -150], [-104, -80]], 3, { color: C.teeLn });
        ln([[50, -120], [96, -62], [152, -20 + hem * 0.5]], 3, { color: C.teeLn });
        ln([[-70, -120], [-40, -60 + hem * 0.3]], 2.6, { color: C.teeLn });
        hatch(130, -150, 5, 26, 0.9, 11, C.teeLn, 2.4);
        hatch(-150, -40, 4, 22, 1.2, 11, C.teeLn, 2.2);
      },
    });
  }

  function arm(side) {
    const sh = side < 0 ? [-150, -270] : [150, -262];
    const a = side < 0 ? P.armL : P.armR;
    const J = chainJ(sh, [[a[0], 150], [a[1], 140]]);
    part(limb(J, [80, 66, 58]), C.skin, { shift: [10, 8], shade: C.skinS, w: LW * 0.95 });
    // elbow crease
    ln([[J[1][0] - 10, J[1][1] - 8], [J[1][0] + 4, J[1][1]], [J[1][0] - 4, J[1][1] + 12]], 2.6, { color: C.skinLn });
    hand(J[2], a[1] + (a[2] || 0), side);
    // short sleeve over the shoulder
    const sl = chainJ(sh, [[a[0], 70]]);
    part(limb([[sh[0] - Math.cos(a[0]) * 30, sh[1] - Math.sin(a[0]) * 30], ...sl], [126, 116], 0), C.tee, { shade: C.teeS, shift: [12, 10], w: LW });
  }

  // open, splayed hand (fingers spread by the fall)
  function hand(p, ang, side) {
    push(); translate(p[0], p[1]); rotate(ang); scale(1.1, side);
    const fing = P.fingers;
    for (let i = 0; i < 4; i++) {
      const fa = (-0.5 + i * 0.33) * fing;
      const L = [44, 52, 50, 40][i];
      const r0 = [-16 + i * 11, 0];
      const J = chainJ([20, r0[0]], [[fa, L * 0.55], [fa + 0.25 * (1 - fing), L * 0.45]]);
      part(limb(J, [19, 17, 15]), C.skin, { shift: [3, 3], shade: C.skinS, w: LW * 0.6, inkO: { pieces: 1 } });
    }
    const T = chainJ([4, -22], [[-1.2 - 0.3 * fing, 26], [-0.9 - 0.2 * fing, 22]]);
    part(limb(T, [22, 19, 16]), C.skin, { shift: [3, 3], shade: C.skinS, w: LW * 0.6, inkO: { pieces: 1 } });
    part(E.ell(6, -2, 32, 30, 9), C.skin, { shift: [6, 5], shade: C.skinS, w: LW * 0.75, inkO: { pieces: 1 } });
    ln([[-4, -14], [10, 0], [6, 16]], 2.2, { color: C.skinLn });
    pop();
  }

  function neck() {
    part([[-48, -290], [-50, -372], [50, -372], [50, -290]], C.skinS, { w: LW * 0.9 });
    // collar
    ln([[-80, -300], [-30, -280], [30, -280], [80, -300]], 4.4);
  }

  // ---------- head ----------
  function head() {
    scale(1.25);
    const headPts = [
      [0, -196], [100, -172], [176, -96], [196, 0], [178, 80], [134, 132], [60, 168], [-30, 190],
      [-92, 196], [-136, 178], [-176, 128], [-204, 64], [-196, -14], [-186, -92], [-140, -162], [-74, -192],
    ];
    const hairFringe = hairPts();
    part(headPts, C.skin, {
      shade: C.skinS,
      shadow: [
        [[196, -10], [178, 80], [134, 132], [60, 168], [-30, 190], [-92, 196], [-60, 184, 1], [10, 164], [80, 128], [112, 70, 1], [140, 40], [150, -40]],
        hairFringe.shadow,
      ],
      inside: () => {
        for (const [bx, by, r] of [[-12, 22, 34], [-170, 14, 22]]) {
          const b = E.shape(E.ell(bx, by, r * 1.15, r * 0.6, 8), 1);
          E.fill(b, C.blush, false);
          if (P.warm > 0.3) for (let i = -1; i <= 1; i++) ln([[bx + i * r * 0.5 - 4, by + 6], [bx + i * r * 0.5 + 6, by - 8]], 2, { color: `rgba(200,90,110,${P.warm})`, t0: 4, t1: 4 });
        }
        // storm hatching in the jaw shadow
        hatch(60, 120, 6, 40, -0.9, 10, '#5a4a5c', 2.2);
      },
      w: LW * 1.05,
    });

    eyes();
    // nose
    ln([[-92, -14], [-112, 22], [-98, 32], [-80, 28]], 3.6, { t0: 6, t1: 10 });
    for (const [fx, fy] of [[-60, 6], [-44, 16], [-62, 22], [-138, 10], [-150, 22]]) {
      const fp = E.shape(E.ell(fx, fy, 3, 2.4, 5), 0.5); E.fill(fp, '#9c7a78', false);
    }
    mouth();

    drawHair(hairFringe);
    brows();
    part([[100, -18], [146, -30], [170, 10], [158, 58], [112, 66]], C.skin, {
      shift: [-8, -8], shade: C.skinS,
      inside: () => ln([[140, 0], [150, 22], [130, 44]], 3, { color: C.skinLn }),
      w: LW * 0.9,
    });
  }

  // eye geometry (head-local). Near eye is big, far eye foreshortened.
  const EYES = [
    { x: -30, y: -30, rx: 52, ry: 64, k: 1 },
    { x: -154, y: -26, rx: 32, ry: 58, k: 0.62 },
  ];
  function eyes() {
    const op = P.eyeOpen;
    if (op <= 0.02) {
      // squeezed shut, braced against the fall
      const sq = P.squeeze;
      ln([[-66, -40 + 4 * sq], [-40, -48], [-10, -50], [20, -40 + 2 * sq]], 7, { t0: 14, t1: 10, min: 0.12 });
      ln([[-60, -24], [-30, -32], [4, -36]], 3.2, { t0: 10, t1: 6, color: C.skinLn });
      ln([[24, -46], [36, -56]], 3, { t0: 4, t1: 8 });
      ln([[24, -36], [38, -34]], 3, { t0: 4, t1: 8 });
      ln([[-176, -34], [-154, -44], [-126, -44], [-112, -34]], 5.8, { t0: 12, t1: 12 });
      ln([[-170, -22], [-148, -28], [-124, -26]], 2.6, { color: C.skinLn });
      return;
    }
    EYES.forEach((e, i) => openEye(e, op, i));
  }

  function openEye(e, op, idx) {
    const { x, y, rx, ry } = e;
    // sclera: rounded, slightly squarish anime eye
    const top = y - ry, bot = y + ry;
    const lid = top + (1 - op) * ry * 1.85;          // upper lid edge (lowers as the eye closes)
    const scl = [[x - rx, y - ry * 0.05], [x - rx * 0.7, top + ry * 0.2], [x, top], [x + rx * 0.72, top + ry * 0.2], [x + rx, y],
      [x + rx * 0.72, y + ry * 0.72], [x, bot], [x - rx * 0.72, y + ry * 0.72]];
    const sp = E.shape(scl, 0.8);
    const ctx = S.ctx;
    E.clipTo(sp, () => {
      // clip to below the lid line
      ctx.beginPath();
      const M = S.M;
      const q = [[x - rx * 1.4, lid + 8], [x, lid - 4], [x + rx * 1.4, lid + 10], [x + rx * 1.4, bot + 40], [x - rx * 1.4, bot + 40]].map((p) => E.xf(p));
      E.pathOf(q, ctx); ctx.clip();
      E.fill(sp, '#fbfbff', false);
      // iris looks toward the storm (head-local +y, i.e. "down" toward the chin)
      const gx = P.look[0] * rx * 0.36, gy = P.look[1] * ry * 0.4;
      const ic = [x + gx, y + gy];
      const ir = rx * 0.74, irY = ry * 0.7;
      const ipoly = E.shape(E.ell(ic[0], ic[1], ir, irY, 14), 0.6);
      // sky-blue iris: deep at the lid edge, bright sky toward the bottom
      const w0 = E.xf([ic[0], ic[1] - irY]), w1 = E.xf([ic[0], ic[1] + irY]);
      const g = ctx.createLinearGradient(w0[0], w0[1], w1[0], w1[1]);
      g.addColorStop(0, '#0b3d9c'); g.addColorStop(0.45, '#1a8cf0'); g.addColorStop(1, '#7fe0ff');
      E.fill(ipoly, g, false);
      E.clipTo(ipoly, () => {
        // sky reflection: a band of cumulus across the lower iris
        const cl = [];
        for (let k = 0; k < 5; k++) cl.push(E.shape(E.ell(ic[0] - ir * 0.7 + k * ir * 0.36, ic[1] + irY * 0.55 - (k % 2) * irY * 0.12, ir * 0.24, irY * 0.2, 8), 0.4));
        for (const c of cl) E.fill(c, 'rgba(240,250,255,0.75)', false);
        // gold ring round the pupil: the one warm note
        E.fill(E.shape(E.ell(ic[0], ic[1], ir * 0.47, irY * 0.47, 12), 0.4), 'rgba(255,205,90,0.85)', false);
        E.fill(E.shape(E.ell(ic[0], ic[1], ir * 0.42, irY * 0.42, 12), 0.4), '#1466cc', false);
        // pupil
        E.fill(E.shape(E.ell(ic[0], ic[1], ir * 0.3 * P.pupil, irY * 0.3 * P.pupil, 10), 0.4), '#06122e', false);
        // lid shadow on the eyeball top
        E.fill(E.shape([[x - rx * 1.2, lid - 20], [x + rx * 1.2, lid - 20], [x + rx * 1.2, lid + ry * 0.28], [x, lid + ry * 0.36], [x - rx * 1.2, lid + ry * 0.24]], 0.8), 'rgba(8,30,90,0.55)', false);
      }, false);
      E.outline(ipoly, { w: 2.6, color: '#06122e', pieces: 1, t0: 6, t1: 6, dry: 0 });
      // highlights: placed toward head-local lower-right = screen upper-left once inverted
      const hk = e.k, [hx, hy] = P.hl;
      E.fill(E.shape(E.ell(ic[0] + hx * ir * 0.42, ic[1] + hy * irY * 0.42, ir * 0.32, irY * 0.27, 10, Math.atan2(hy, hx)), 0.3), '#ffffff', false);
      E.fill(E.shape(E.ell(ic[0] - hx * ir * 0.4, ic[1] - hy * irY * 0.4, ir * 0.13, irY * 0.12, 8), 0.3), '#ffffff', false);
      E.fill(E.shape(E.ell(ic[0] + hy * ir * 0.5, ic[1] - hx * irY * 0.5, ir * 0.08 * hk + 2, irY * 0.07 + 2, 6), 0.3), '#ffffff', false);
    }, false);
    // lids: heavy upper lash line, light lower line
    const lt = [[x - rx * 1.08, y - ry * 0.05 + (lid - top) * 0.4], [x - rx * 0.6, lid + ry * 0.05], [x, lid - 3], [x + rx * 0.7, lid + ry * 0.12], [x + rx * 1.1, y + (lid - top) * 0.3 - ry * 0.02]];
    ln(lt, 9.5 * (0.7 + 0.3 * e.k), { t0: 10, t1: 18, min: 0.15, dry: 0.4 });
    // lashes flicking from the outer corner
    const oc = lt[0];
    ln([oc, [oc[0] - 18, oc[1] - 10]], 5, { t0: 2, t1: 12, dry: 0.3 });
    ln([[oc[0] + 6, oc[1] + 12], [oc[0] - 16, oc[1] + 12]], 4, { t0: 2, t1: 10, dry: 0.3 });
    // lower lid: pushed up by the cheeks as the grin arrives
    const sm = Math.max(0, P.mouth.g) * 14;
    ln([[x - rx * 0.75, y + ry * 0.72 - sm * 0.5], [x, bot + 2 - sm], [x + rx * 0.65, y + ry * 0.78 - sm * 0.5]], 3.4, { t0: 12, t1: 12, color: '#3a2a38' });
  }

  function brows() {
    const b = P.brow; // -1 knotted .. +1 raised
    const lift = -b * 14 - 6;
    const knot = Math.max(0, -b);
    // brows sit over the fringe: a skin-tone halo keeps them readable on dark hair
    const B1 = [[-80, -100 + lift + 10 * knot], [-44, -122 + lift - 6 * b], [2, -112 + lift + 18 * knot]];
    const B2 = [[-190, -94 + lift], [-162, -112 + lift - 4 * b], [-134, -104 + lift + 14 * knot]];
    ln(B1, 15, { t0: 8, t1: 16, color: C.skin, dry: 0, over: 0, boil: 0.5 });
    ln(B2, 13, { t0: 8, t1: 14, color: C.skin, dry: 0, over: 0, boil: 0.5 });
    ln(B1, 7.5, { t0: 8, t1: 16, boil: 0.5 });
    ln(B2, 6.2, { t0: 8, t1: 14, boil: 0.5 });
    if (knot > 0.3) { ln([[-108, -100], [-100, -76]], 2.6, { color: C.skinLn }); ln([[-94, -102], [-88, -82]], 2.4, { color: C.skinLn }); }
  }

  // parametric mouth: g = grin (-1 grimace .. 1 grin), o = open, ws = width
  function mouth() {
    const { g, o, ws } = P.mouth;
    const cx0 = -60;
    const X = (x) => cx0 + (x - cx0) * ws;
    const gp = Math.max(0, g), gn = Math.min(0, g);
    const cy = (y) => y - 64 * gp - 26 * gn;            // corners: up for a grin, down for a grimace
    const up = [[-166, cy(46)], [-120, 56 + 2 * gp], [-50, 62 + 6 * gp], [10, 54 + 2 * gp], [48, cy(40)]].map(([x, y]) => [X(x), y]);
    const lo = [[38, cy(42) + 30 * o + 16 * gp], [0, 58 + 70 * o + 20 * gp], [-60, 64 + 84 * o + 30 * gp], [-118, 60 + 72 * o + 22 * gp], [-160, cy(50) + 26 * o + 14 * gp]].map(([x, y]) => [X(x), y]);
    const pts = [[...up[0], 1], ...up.slice(1, 4), [...up[4], 1], ...lo];
    const interp = (arr, x) => {
      const a = arr.slice().sort((p, q) => p[0] - q[0]);
      if (x <= a[0][0]) return a[0][1];
      for (let i = 0; i < a.length - 1; i++) if (x <= a[i + 1][0]) return a[i][1] + (a[i + 1][1] - a[i][1]) * (x - a[i][0]) / (a[i + 1][0] - a[i][0]);
      return a[a.length - 1][1];
    };
    const mpoly = E.shape(pts);
    E.fill(mpoly, C.mouth);
    E.clipTo(mpoly, () => {
      if (o > 0.3) {
        const tg = E.shape(E.ell(X(-56), 64 + 90 * o, 66 * ws, 30 * o, 10, 0.05), 1.2);
        E.fill(tg, C.tongue);
        E.clipTo(tg, () => E.fill(E.shape(E.ell(X(-20), 80 + 96 * o, 60 * ws, 26, 8)), C.tongueS));
        E.outline(tg, { w: 2.4, pieces: 1 });
      }
      const upper = [[-142, 30], [-104, 40], [-58, 46], [-10, 44], [28, 30]];
      const show = Math.max(0, Math.min(1, (g + 0.6) * 1.2)) * (ws > 0.6 ? 1 : 0.4);
      upper.forEach(([cx, wd]) => {
        const xx = X(cx), wdd = wd * ws;
        const yU = interp(up, xx), yL = interp(lo, xx);
        const gap = yL - yU;
        const h = Math.min(44, gap * (o < 0.35 ? 0.56 : 0.34)) * show + 2;
        const tp = [[xx - wdd / 2, yU - 14, 1], [xx + wdd / 2, yU - 14, 1], [xx + wdd / 2 + 1, yU + h - wdd * 0.25], [xx + wdd * 0.3, yU + h], [xx - wdd * 0.3, yU + h + 1], [xx - wdd / 2 - 1, yU + h - wdd * 0.25]];
        const tpoly = E.shape(tp, 0.8);
        E.fill(tpoly, C.teeth);
        E.clipTo(tpoly, () => E.fill(E.shape([[xx + wdd * 0.18, yU - 14], [xx + wdd, yU - 14], [xx + wdd, yU + h + 4], [xx + wdd * 0.1, yU + h + 4]], 0.6), C.teethS, false));
        E.outline(tpoly, { w: 2.4, pieces: 1, t0: 8, t1: 8, dry: 0.3 });
      });
      const lower = [[-118, 30], [-80, 36], [-40, 38], [0, 32]];
      lower.forEach(([cx, wd]) => {
        const xx = X(cx), wdd = wd * ws;
        const yU = interp(up, xx), yL = interp(lo, xx);
        const gap = yL - yU;
        const h = Math.min(24, gap * (o < 0.35 ? 0.5 : 0.16)) * show + 2;
        const tp = [[xx - wdd / 2, yL + 14, 1], [xx - wdd / 2 - 1, yL - h + wdd * 0.25], [xx - wdd * 0.25, yL - h], [xx + wdd * 0.3, yL - h + 1], [xx + wdd / 2, yL - h + wdd * 0.25], [xx + wdd / 2, yL + 14, 1]];
        const tpoly = E.shape(tp, 0.8);
        E.fill(tpoly, C.teeth);
        E.clipTo(tpoly, () => E.fill(E.shape([[xx + wdd * 0.1, yL - h], [xx + wdd, yL - h], [xx + wdd, yL + 16], [xx + wdd * 0.1, yL + 16]], 0.6), C.teethS, false));
        E.outline(tpoly, { w: 2.2, pieces: 1, t0: 8, t1: 8, dry: 0.3 });
      });
    });
    E.outline(mpoly, { w: LW * 0.95, pieces: 2, joint: 1.2 });
    // corner creases: up when grinning, strained when grimacing
    const cr = up[4], cl = up[0];
    ln([[cr[0] + 6, cr[1] - 18 * g - 6], [cr[0] + 16, cr[1]], [cr[0] + 8, cr[1] + 20]], 3.2);
    ln([[cl[0] - 4, cl[1] - 14 * g - 4], [cl[0] - 14, cl[1] + 4], [cl[0] - 6, cl[1] + 22]], 2.6);
    if (g > 0.2) {
      hatch(96, 118, 4, 22, -0.9, 9, '#8a5e6e');
      // cheeks bunch up under the eyes
      ln([[X(10) + 30, cy(40) - 40], [X(10) + 44, cy(40) - 10]], 3, { color: C.skinLn });
    }
    ln([[X(-90), 80 + 100 * o], [X(-60), 86 + 100 * o], [X(-30), 80 + 100 * o]], 2.4, { color: C.skinLn });
  }

  function hairPts() {
    const pts = [
      [-198, -46, 1], [-180, -130], [-130, -188], [-40, -224], [52, -230], [132, -206], [188, -150], [208, -60], [202, 30], [172, 100], [150, 120, 1],
      [118, 70], [98, -24],
      [66, -112], [40, -98, 1], [12, -136], [-26, -116, 1], [-62, -150], [-102, -126, 1], [-130, -152], [-162, -120, 1], [-190, -90],
    ];
    const shadow = [[98, -24], [66, -96], [40, -82], [12, -120], [-26, -100], [-62, -134], [-102, -110], [-130, -136], [-172, -100], [-204, -76], [-204, -220], [120, -220]];
    return { pts, shadow };
  }

  function clump(rx, ry, dir, L, W, curl, i, sideBias = 0.5) {
    const fl = 0.16 * wind(3, i * 1.3) + 0.06 * wind(5, i * 0.6);
    const n = 5, sp = [];
    let x = rx, y = ry, th = dir + fl * 0.4;
    for (let k = 0; k <= n; k++) {
      const s = k / n;
      sp.push([x, y]);
      th += (curl * (2.6 * s - 0.5) + fl * 1.2) / n;
      x += Math.cos(th) * L / n; y += Math.sin(th) * L / n;
    }
    const Lf = [], Rf = [];
    for (let k = 0; k <= n; k++) {
      const s = k / n;
      const a = sp[Math.max(0, k - 1)], b = sp[Math.min(n, k + 1)];
      let tx = b[0] - a[0], ty = b[1] - a[1]; const l = Math.hypot(tx, ty); tx /= l; ty /= l;
      const w = W * Math.pow(1 - s, 1.1) * (1 + 0.5 * Math.sin(s * Math.PI * 1.1));
      Lf.push([sp[k][0] - ty * w * sideBias, sp[k][1] + tx * w * sideBias]);
      Rf.push([sp[k][0] + ty * w * (1 - sideBias), sp[k][1] - tx * w * (1 - sideBias)]);
    }
    const pts = [[...Lf[0], 1], ...Lf.slice(1, n), [...sp[n], 1], ...Rf.slice(1, n).reverse(), [...Rf[0], 1]];
    part(pts, C.hair, { shade: C.hairS, shift: [5, 11], w: LW * 0.85, inkO: { pieces: 1, t0: 14, t1: 6 } });
  }

  // same locks as the style test; in the dive they are swept back toward the body
  const BACK_LOCKS = [
    [-40, -210, -1.5, 100, 60, 1.5],
    [40, -220, -0.95, 150, 72, 1.3],
    [120, -196, -0.5, 190, 80, -0.9],
    [170, -134, -0.25, 170, 76, 1.1],
    [198, -56, 0.0, 170, 70, -0.9],
    [194, 24, 0.28, 140, 60, 1.0],
    [160, 94, 0.6, 96, 46, -1.0],
  ];
  function drawHair(h) {
    BACK_LOCKS.forEach((c, i) => {
      const [rx, ry, dir, L, W, curl] = c;
      const sweep = P.hairSweep * (0.4 + 0.6 * (1 - i / 6));
      clump(rx, ry, dir + sweep, L * (1 + 0.15 * P.hairSweep), W, curl * (1 - 0.3 * P.hairSweep), i);
    });
    part(h.pts, C.hair, {
      shade: C.hairS,
      shadow: [[[150, -150], [208, -60], [202, 30], [172, 100], [150, 120], [118, 70], [98, -24], [140, -60]]],
      inside: () => {
        ln([[-120, -150], [-30, -186], [70, -186], [170, -140]], 2.4, { color: C.hairS });
      },
      w: LW * 1.1,
      inkO: { pieces: 3 },
    });
    const ff = wind(3, 1.7) * 8;
    ln([[-150, -130], [-120, -170], [-70, -186 + ff]], 3, { t0: 4, t1: 18 });
    ln([[-40, -150], [0, -180], [60, -184 + ff]], 3, { t0: 4, t1: 18 });
    ln([[50, -126], [96, -150], [150, -146 + ff]], 2.6, { t0: 4, t1: 16 });
    for (const [x, y, r, a] of [[-96, -158, 30, -0.5], [-40, -184, 34, -0.25], [20, -194, 26, -0.08], [80, -186, 20, 0.12]]) {
      const c = Math.cos(a), s2 = Math.sin(a);
      E.fill(E.shape([[x - r * c, y - r * s2, 1], [x + 5 * s2, y - 5 * c], [x + r * c, y + r * s2, 1], [x - 3 * s2, y + 3 * c]], 0.8), C.hairL, false);
    }
  }

  // ---------- assemble ----------
  // p: {x,y, rot, sc, stretch, t, flutter, armL[2], armR[2], legL[2], legR[2], hem, fingers,
  //     headTilt, eyeOpen, squeeze, look[2], pupil, brow, mouth{g,o,ws}, warm, hairSweep}
  function draw(p) {
    P = p;
    palette(p.warm || 0);
    S.sid = 100000;
    push();
    translate(p.x, p.y);
    // smear: stretch along the fall (screen vertical)
    scale(1 / Math.sqrt(p.stretch), p.stretch);
    rotate(p.rot);
    scale(p.sc);

    S.sid = 120000;
    legs();
    arm(-1);
    shorts();
    tee();
    arm(1);
    S.sid = 130000;
    neck();
    S.sid = 140000;
    push();
    translate(-10, -336);
    rotate(p.headTilt);
    translate(-60, -262);
    head();
    pop();
    pop();
  }

  // world position of a head-local point for a given pose (for eye glow placement)
  function headPoint(p, hx, hy) {
    push();
    S.M = [1, 0, 0, 1, 0, 0];
    translate(p.x, p.y); scale(1 / Math.sqrt(p.stretch), p.stretch); rotate(p.rot); scale(p.sc);
    translate(-10, -336); rotate(p.headTilt); translate(-60, -262); scale(1.25);
    const w = E.xf([hx, hy]);
    pop();
    return w;
  }

  return { draw, headPoint, EYES };
})();
