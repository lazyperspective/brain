// 04-the-monolith: ligne-claire panel, drawn as SVG for time t in [0, 2).
// Everything is vector: uniform black outlines, flat fills, one sky gradient.
'use strict';

const W = 1080, H = 1920, T = 2.0;
const HZ = 1392;            // horizon row
const FOC = 1400;           // focal length (px)
const EYE = 1.7;            // eye height (m)
const INK = '#1c1a1f';
const LW = 3.0;             // main line weight
const LWT = 2.2;            // distant / detail line weight

const C = {
  skyTop: '#2a7fcb', skyMid: '#5ea8df', skyLow: '#bfe2f2',
  cloud: '#ffffff', cloudSh: '#cfe7f4',
  salt: '#f7f5ef', saltSh: '#cfdde7', saltLine: '#a9c0cf',
  mesa: '#e8b9a6', mesaSh: '#d79f8f', mesaFar: '#cfd9ea',
  stoneLit: '#ecd3a0', stoneMid: '#d9b57f', stoneSh: '#bf9467', stoneDeep: '#9c7552',
  rockLit: '#dfb98a', rockSh: '#b98b62', rockDeep: '#94694a',
  win: '#3b3047', winBlue: '#4d6fa8',
  accent: '#f0855c', accentSh: '#d46a45',
  water: '#ffffff', waterLine: '#86c3e6', waterSh: '#d7ecf8',
  bird: '#fbf7ee', birdSh: '#e7dccb', plume: '#f0855c', plumeSh: '#d8694a',
  wing: '#e9cd96', wingSh: '#d1ac72', leg: '#f2a84a',
  coat: '#2f63a3', coatSh: '#234c80', hood: '#fbf7ee', hoodSh: '#e2d8c6',
  skin: '#f1c59c', saddle: '#a9533a', saddleSh: '#87412e', boot: '#6b4130',
  shadow: '#c3d4e1',
};

// ------------------------------------------------------------ utilities
function rng(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const f2 = (v) => (Math.round(v * 100) / 100).toString();
const pts = (P) => P.map((p) => f2(p[0]) + ',' + f2(p[1])).join(' ');
function poly(P, fill, sw = LW, extra = '') {
  return `<polygon points="${pts(P)}" fill="${fill}" stroke="${sw > 0 ? INK : 'none'}" stroke-width="${sw}" stroke-linejoin="round" ${extra}/>`;
}
function pline(P, col = INK, sw = LW, extra = '') {
  return `<polyline points="${pts(P)}" fill="none" stroke="${col}" stroke-width="${sw}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`;
}
function path(d, fill, sw = LW, extra = '') {
  return `<path d="${d}" fill="${fill}" stroke="${sw > 0 ? INK : 'none'}" stroke-width="${sw}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`;
}
// smooth closed path through points (Catmull-Rom -> cubic Bezier)
function smoothClosed(P, tension = 1) {
  const n = P.length;
  let d = `M${f2(P[0][0])},${f2(P[0][1])}`;
  for (let i = 0; i < n; i++) {
    const p0 = P[(i - 1 + n) % n], p1 = P[i], p2 = P[(i + 1) % n], p3 = P[(i + 2) % n];
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6 * tension, p1[1] + (p2[1] - p0[1]) / 6 * tension];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6 * tension, p2[1] - (p3[1] - p1[1]) / 6 * tension];
    d += ` C${f2(c1[0])},${f2(c1[1])} ${f2(c2[0])},${f2(c2[1])} ${f2(p2[0])},${f2(p2[1])}`;
  }
  return d + 'Z';
}
function smoothOpen(P, tension = 1) {
  const n = P.length;
  let d = `M${f2(P[0][0])},${f2(P[0][1])}`;
  for (let i = 0; i < n - 1; i++) {
    const p0 = P[Math.max(0, i - 1)], p1 = P[i], p2 = P[i + 1], p3 = P[Math.min(n - 1, i + 2)];
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6 * tension, p1[1] + (p2[1] - p0[1]) / 6 * tension];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6 * tension, p2[1] - (p3[1] - p1[1]) / 6 * tension];
    d += ` C${f2(c1[0])},${f2(c1[1])} ${f2(c2[0])},${f2(c2[1])} ${f2(p2[0])},${f2(p2[1])}`;
  }
  return d;
}
// a ribbon (variable-width stroke) along a centre line, as a closed outline
function ribbon(P, widths) {
  const L = [], R = [];
  for (let i = 0; i < P.length; i++) {
    const a = P[Math.max(0, i - 1)], b = P[Math.min(P.length - 1, i + 1)];
    let dx = b[0] - a[0], dy = b[1] - a[1];
    const l = Math.hypot(dx, dy) || 1; dx /= l; dy /= l;
    const w = widths[i] / 2;
    L.push([P[i][0] - dy * w, P[i][1] + dx * w]);
    R.push([P[i][0] + dy * w, P[i][1] - dx * w]);
  }
  return L.concat(R.reverse());
}
// puffy cloud cluster: outline only on the outer contour, flat shadow below
function puffs(circles, opts = {}) {
  const sw = opts.sw ?? LWT, fill = opts.fill ?? C.cloud, sh = opts.sh ?? C.cloudSh;
  const lift = opts.lift ?? 0.22;
  let s = '<g>';
  for (const [x, y, r] of circles) s += `<circle cx="${f2(x)}" cy="${f2(y)}" r="${f2(r + sw / 2)}" fill="${INK}"/>`;
  for (const [x, y, r] of circles) s += `<circle cx="${f2(x)}" cy="${f2(y)}" r="${f2(Math.max(0, r - sw / 2))}" fill="${sh}"/>`;
  for (const [x, y, r] of circles) {
    const rr = Math.max(0, r - sw / 2) * (1 - lift * 0.25);
    s += `<circle cx="${f2(x - r * 0.06)}" cy="${f2(y - r * lift)}" r="${f2(rr)}" fill="${fill}"/>`;
  }
  return s + '</g>';
}

// ------------------------------------------------------------ projection
function proj(X, Y, Z) {
  return [W / 2 + FOC * X / Z, HZ - FOC * (Y - EYE) / Z];
}

// ------------------------------------------------------------ sky & ground
function sky() {
  return `<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="${C.skyTop}"/>
    <stop offset="0.45" stop-color="${C.skyMid}"/>
    <stop offset="1" stop-color="${C.skyLow}"/>
  </linearGradient></defs>
  <rect x="0" y="0" width="${W}" height="${HZ + 2}" fill="url(#sky)"/>`;
}

function clouds(t) {
  const ph = 2 * Math.PI * t / T;
  const list = [
    // x, y, scale, seed, sway
    [140, 250, 1.0, 3, 1], [905, 520, 0.8, 7, -1], [760, 1180, 0.65, 11, 1],
    [170, 1060, 0.85, 19, -1], [980, 1250, 0.5, 23, 1], [420, 1270, 0.45, 29, -1],
  ];
  let s = '';
  for (const [x0, y0, sc, seed, dir] of list) {
    const r = rng(seed);
    const cx = x0 + dir * 3.0 * Math.sin(ph + seed);
    const n = 5 + Math.floor(r() * 3);
    const circ = [];
    for (let i = 0; i < n; i++) {
      const u = (i / (n - 1) - 0.5);
      const rad = sc * (14 + 22 * Math.cos(u * 2.6) + 8 * r());
      circ.push([cx + u * 150 * sc + (r() - 0.5) * 10 * sc,
        y0 - rad * 0.45 + (r() - 0.5) * 6 * sc + 1.2 * Math.sin(ph * 1 + i), rad]);
    }
    // flat base
    circ.push([cx - 40 * sc, y0 + 2, 18 * sc], [cx + 40 * sc, y0 + 2, 18 * sc]);
    s += puffs(circ, { sw: LWT * (0.7 + 0.3 * sc), lift: 0.25 });
  }
  return s;
}

function mesas() {
  // low distant table mountains on the horizon
  let s = '';
  const far = [[-10, 0], [60, -10], [150, -14], [230, -10], [262, -3], [330, 0]];
  s += poly(far.map(([x, y]) => [x, HZ + y]), C.mesaFar, 1.6);
  const near = [[700, 0], [742, -26], [860, -30], [880, -22], [930, -22], [962, 0]];
  s += poly(near.map(([x, y]) => [x, HZ + y]), C.mesa, 1.8);
  // shadow side of the mesa
  s += poly([[930, HZ - 22], [962, HZ], [930, HZ]].map(([x, y]) => [x, y]), C.mesaSh, 0);
  s += pline([[930, HZ - 22], [962, HZ]], INK, 1.8);
  s += pline([[742, HZ - 26], [752, HZ - 12]], INK, 1.2);
  s += pline([[860, HZ - 30], [866, HZ - 16]], INK, 1.2);
  const n2 = [[470, 0], [490, -9], [560, -11], [575, 0]];
  s += poly(n2.map(([x, y]) => [x, HZ + y]), C.mesaFar, 1.4);
  return s;
}

function ground() {
  let s = `<rect x="0" y="${HZ}" width="${W}" height="${H - HZ}" fill="${C.salt}"/>`;
  // hexagonal salt crust, in perspective, fading toward the horizon
  const hexR = 1.15;
  const dx = hexR * Math.sqrt(3), dz = hexR * 1.5;
  const r = rng(101);
  let lines = { near: [], mid: [], far: [] };
  for (let row = 0; row < 120; row++) {
    const z0 = 3.0 + row * dz;
    if (z0 > 80) break;
    const off = (row % 2) * dx / 2;
    const xr = (W / 2 + 40) * z0 / FOC + 4;
    for (let X = -xr + off - ((-xr) % dx); X < xr; X += dx) {
      const jx = (r() - 0.5) * 0.35, jz = (r() - 0.5) * 0.3;
      const Pts = [];
      for (let k = 0; k < 6; k++) {
        const a = Math.PI / 6 + k * Math.PI / 3;
        Pts.push(proj(X + jx + hexR * Math.cos(a) * (0.92 + 0.16 * r()), 0, z0 + jz + hexR * Math.sin(a) * (0.92 + 0.16 * r())));
      }
      const key = z0 < 9 ? 'near' : z0 < 22 ? 'mid' : 'far';
      // draw only three edges per hex (others belong to neighbours)
      lines[key].push([Pts[2], Pts[3], Pts[4], Pts[5]]);
    }
  }
  const sty = { near: [C.saltLine, 1.7], mid: [C.saltLine, 1.2], far: ['#bccdd8', 0.8] };
  for (const k of ['far', 'mid', 'near']) {
    let d = '';
    for (const L of lines[k]) d += 'M' + L.map((p) => f2(p[0]) + ',' + f2(p[1])).join('L');
    s += `<path d="${d}" fill="none" stroke="${sty[k][0]}" stroke-width="${sty[k][1]}" stroke-linejoin="round"/>`;
  }
  s += pline([[0, HZ], [W, HZ]], INK, 1.6);
  return s;
}

// ------------------------------------------------------------ the monolith
const MX = 40, MZ = 1650;     // centre of the monolith (m)
const SUN = norm([-0.55, 0.62, -0.56]);
function norm(v) { const l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; }
function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

function faceTone(n, kind) {
  const l = dot(n, SUN);
  const pal = kind === 'rock' ? [C.rockLit, C.rockSh, C.rockDeep] : [C.stoneLit, C.stoneSh, C.stoneDeep];
  if (kind === 'roof') return l > 0.2 ? C.accent : C.accentSh;
  if (n[1] < -0.5) return pal[2];          // undersides
  if (l > 0.25) return pal[0];
  if (l > -0.1) return kind === 'rock' ? pal[1] : C.stoneMid;
  return pal[1];
}

// box: x0..x1, y0..y1, z0..z1 (relative to MX, 0, MZ)
function boxFaces(b, kind = 'stone', tag = '') {
  const [x0, x1, y0, y1, z0, z1] = b;
  const V = (x, y, z) => [MX + x, y, MZ + z];
  const F = [
    { q: [V(x0, y0, z0), V(x1, y0, z0), V(x1, y1, z0), V(x0, y1, z0)], n: [0, 0, -1], role: 'front' },
    { q: [V(x1, y0, z0), V(x1, y0, z1), V(x1, y1, z1), V(x1, y1, z0)], n: [1, 0, 0], role: 'right' },
    { q: [V(x0, y0, z1), V(x0, y0, z0), V(x0, y1, z0), V(x0, y1, z1)], n: [-1, 0, 0], role: 'left' },
    { q: [V(x0, y0, z1), V(x1, y0, z1), V(x1, y0, z0), V(x0, y0, z0)], n: [0, -1, 0], role: 'bottom' },
    { q: [V(x0, y1, z0), V(x1, y1, z0), V(x1, y1, z1), V(x0, y1, z1)], n: [0, 1, 0], role: 'top' },
  ];
  return F.map((f) => Object.assign(f, { kind, box: b, tag }));
}

function visible(f) {
  const c = f.q.reduce((a, p) => [a[0] + p[0] / 4, a[1] + p[1] / 4, a[2] + p[2] / 4], [0, 0, 0]);
  const toCam = sub([0, EYE, 0], c);
  return dot(f.n, toCam) > 0;
}

function depthOf(f) {
  const c = f.q.reduce((a, p) => [a[0] + p[0] / f.q.length, a[1] + p[1] / f.q.length, a[2] + p[2] / f.q.length], [0, 0, 0]);
  return Math.hypot(c[0], c[1] - EYE, c[2]);
}

// monolith architecture -------------------------------------------------
const BLOCKS = [
  // main body
  { b: [-250, 250, 700, 960, -110, 110], kind: 'stone', tag: 'main' },
  // left lower wing with arcade
  { b: [-318, -250, 760, 880, -70, 60], kind: 'stone', tag: 'wingL' },
  // right buttress tower
  { b: [250, 292, 740, 1010, -60, 20], kind: 'stone', tag: 'towerR' },
  // terraces on top, stepping back
  { b: [-226, 228, 960, 1030, -84, 100], kind: 'stone', tag: 't1' },
  { b: [-178, 170, 1030, 1092, -54, 84], kind: 'stone', tag: 't2' },
  { b: [-112, 96, 1092, 1146, -24, 70], kind: 'stone', tag: 't3' },
  { b: [-46, 30, 1146, 1236, 4, 56], kind: 'stone', tag: 'keep' },
  // corner pavilions on t1
  { b: [-224, -186, 1030, 1078, -82, -48], kind: 'stone', tag: 'pavL' },
  { b: [184, 226, 1030, 1070, -82, -46], kind: 'stone', tag: 'pavR' },
  // terrace balconies (thin slabs projecting from the front face)
  { b: [-258, 258, 893, 900, -122, -110], kind: 'stone', tag: 'slab' },
  { b: [-258, 258, 824, 831, -122, -110], kind: 'stone', tag: 'slab' },
  { b: [-258, 258, 757, 764, -122, -110], kind: 'stone', tag: 'slab' },
];

function windowsOn(face, t) {
  // tiny windows on front faces, laid out per block
  const b = face.box, tag = face.tag;
  const out = [];
  if (face.role !== 'front' && face.role !== 'right') return '';
  const r = rng(tag.length * 131 + Math.round(b[0]) * 7 + (face.role === 'right' ? 5 : 0));
  const [x0, x1, y0, y1, z0, z1] = b;
  let s = '';
  const lit = face.role === 'front';
  const winCol = C.win;
  function quadAt(u0, u1, v0, v1) {
    // face-local: u along width, v up. returns screen polygon
    let A, B, Cc, D;
    if (face.role === 'front') {
      A = proj(MX + u0, v0, MZ + z0); B = proj(MX + u1, v0, MZ + z0);
      Cc = proj(MX + u1, v1, MZ + z0); D = proj(MX + u0, v1, MZ + z0);
    } else {
      A = proj(MX + x1, v0, MZ + u0); B = proj(MX + x1, v0, MZ + u1);
      Cc = proj(MX + x1, v1, MZ + u1); D = proj(MX + x1, v1, MZ + u0);
    }
    return [A, B, Cc, D];
  }
  function archWin(u, v, w, h, col, sw = 0) {
    // arched opening, built in face space then projected
    const P = [];
    const steps = 6;
    P.push([u - w / 2, v]); P.push([u + w / 2, v]);
    for (let k = 0; k <= steps; k++) {
      const a = (k / steps) * Math.PI;
      P.push([u + Math.cos(a) * w / 2, v + h - w / 2 + Math.sin(a) * w / 2]);
    }
    const S = P.map(([uu, vv]) => face.role === 'front' ? proj(MX + uu, vv, MZ + z0) : proj(MX + x1, vv, MZ + uu));
    return poly(S, col, sw);
  }
  if (tag === 'main' && face.role === 'front') {
    // four storeys of windows between the balconies, and a great gate
    const rows = [[710, 748], [770, 815], [838, 884], [906, 950]];
    rows.forEach(([v0, v1], ri) => {
      const n = 22 - ri * 0;
      for (let i = 0; i < n; i++) {
        const u = x0 + 14 + (i + 0.5) * (x1 - x0 - 28) / n;
        if (ri <= 1 && Math.abs(u) < 44) continue;       // the gate
        if (r() < 0.08) continue;
        if (ri === 2) s += archWin(u, v0 + 8, 9, 30, winCol);
        else if (ri === 3) s += archWin(u, v0 + 10, 7, 22, winCol);
        else s += poly(quadAt(u - 4.2, u + 4.2, v0 + 10, v1 - 10), winCol, 0);
      }
    });
    // gate: tall arched portal with an inner shadow, steps below
    s += archWin(-2, 706, 70, 112, C.stoneDeep, LWT);
    s += archWin(-2, 706, 50, 96, C.win, LWT);
    // vertical pilasters
    for (const u of [-160, -80, 76, 156]) {
      const a = proj(MX + u, 700, MZ + z0), b2 = proj(MX + u, 960, MZ + z0);
      s += pline([a, b2], INK, 1.4);
    }
  } else if (tag === 'main' && face.role === 'right') {
    for (let row = 0; row < 3; row++) {
      for (let i = 0; i < 6; i++) {
        const u = z0 + 20 + i * 33;
        s += poly(quadAt(u, u + 9, 780 + row * 62, 808 + row * 62), C.win, 0);
      }
    }
  } else if (tag === 'wingL' && face.role === 'front') {
    for (let i = 0; i < 4; i++) {
      const u = x0 + 10 + i * 16 + 4;
      s += archWin(u, 772, 11, 52, C.win, 1.4);
    }
    for (let i = 0; i < 5; i++) {
      const u = x0 + 8 + i * 13 + 4;
      s += poly(quadAt(u - 3, u + 3, 846, 864), C.win, 0);
    }
  } else if (tag === 'towerR' && (face.role === 'front' || face.role === 'right')) {
    for (let k = 0; k < 7; k++) {
      const v = 760 + k * 34;
      if (face.role === 'front') s += archWin(MX * 0 + 271, v, 10, 22, C.win, 0);
      else s += poly(quadAt(-40, -28, v + 4, v + 20), C.win, 0);
    }
  } else if (['t1', 't2', 't3'].includes(tag) && face.role === 'front') {
    const n = tag === 't1' ? 18 : tag === 't2' ? 13 : 8;
    for (let i = 0; i < n; i++) {
      const u = x0 + 18 + (i + 0.5) * (x1 - x0 - 36) / n;
      // colonnade of arches
      s += archWin(u, y0 + 10, 11, (y1 - y0) - 22, C.win, 0);
    }
  } else if (tag === 'keep' && face.role === 'front') {
    for (let k = 0; k < 3; k++) {
      s += archWin(-26, 1156 + k * 26, 8, 18, C.win, 0);
      s += archWin(10, 1156 + k * 26, 8, 18, C.win, 0);
    }
  } else if ((tag === 'pavL' || tag === 'pavR') && face.role === 'front') {
    s += archWin((x0 + x1) / 2, y0 + 8, 14, 30, C.win, 0);
  }
  return s;
}

function roofs() {
  // pink-orange pyramid roofs on pavilions and a dome on the keep
  let s = '';
  const pyr = (b, h) => {
    const [x0, x1, y0, y1, z0, z1] = b;
    const apex = [MX + (x0 + x1) / 2, y1 + h, MZ + (z0 + z1) / 2];
    const fl = proj(MX + x0, y1, MZ + z0), fr = proj(MX + x1, y1, MZ + z0);
    const br = proj(MX + x1, y1, MZ + z1);
    const A = proj(...apex);
    let o = poly([fl, fr, A], C.accent, LWT);
    o += poly([fr, br, A], C.accentSh, LWT);
    return o;
  };
  s += pyr([-228, -182, 1030, 1078, -86, -44], 40);
  s += pyr([180, 230, 1030, 1070, -86, -42], 34);
  // dome on keep
  const c = proj(MX - 8, 1236, MZ + 4);
  const rx = FOC * 34 / MZ, ry = FOC * 40 / MZ;
  s += path(`M${f2(c[0] - rx)},${f2(c[1])} A${f2(rx)},${f2(ry)} 0 0 1 ${f2(c[0] + rx)},${f2(c[1])} Z`, C.accent, LWT);
  // shadow crescent on the dome's right
  s += path(`M${f2(c[0] + rx * 0.25)},${f2(c[1] - ry * 0.97)} A${f2(rx)},${f2(ry)} 0 0 1 ${f2(c[0] + rx)},${f2(c[1])} L${f2(c[0] + rx * 0.45)},${f2(c[1])} A${f2(rx * 0.6)},${f2(ry)} 0 0 0 ${f2(c[0] + rx * 0.25)},${f2(c[1] - ry * 0.97)}Z`, C.accentSh, 0);
  s += path(`M${f2(c[0] - rx)},${f2(c[1])} A${f2(rx)},${f2(ry)} 0 0 1 ${f2(c[0] + rx)},${f2(c[1])}`, 'none', LWT);
  // lantern + finial
  const top = [c[0], c[1] - ry];
  s += poly([[top[0] - 4, top[1] + 2], [top[0] + 4, top[1] + 2], [top[0] + 3, top[1] - 10], [top[0] - 3, top[1] - 10]], C.stoneLit, 1.6);
  s += pline([[top[0], top[1] - 10], [top[0], top[1] - 24]], INK, 1.6);
  return s;
}

function flags(t) {
  let s = '';
  const ph = 2 * Math.PI * t / T;
  const poles = [[-205, 1078, -66], [205, 1070, -64], [-8, 1236 + 40, 4]];
  poles.forEach(([x, y, z], i) => {
    const base = proj(MX + x, y, MZ + z);
    const top = [base[0], base[1] - 26];
    s += pline([base, top], INK, 1.5);
    const P = [];
    for (let k = 0; k <= 6; k++) {
      const u = k / 6;
      P.push([top[0] - 26 * u, top[1] + 2 + 2.5 * u * Math.sin(ph * 2 - u * 5 + i)]);
    }
    const Q = [];
    for (let k = 6; k >= 0; k--) {
      const u = k / 6;
      Q.push([top[0] - 26 * u, top[1] + 9 - 5 * u + 2.5 * u * Math.sin(ph * 2 - u * 5 + i)]);
    }
    s += poly(P.concat(Q), C.accent, 1.5);
  });
  return s;
}

// rough rocky underside: rings shrinking to a point, faceted
function rockFaces() {
  const r = rng(77);
  const rings = [];
  const NR = 6, NS = 14;
  const levels = [700, 668, 620, 560, 505, 455, 420];
  const scale = [1.0, 0.92, 0.76, 0.56, 0.36, 0.17, 0.0];
  for (let k = 0; k <= NR; k++) {
    const ring = [];
    for (let i = 0; i < NS; i++) {
      const a = (i / NS) * 2 * Math.PI + (k % 2) * 0.12;
      // the base ring follows the block footprint (a rounded rectangle)
      const ca = Math.cos(a), sa = Math.sin(a);
      const m = Math.max(Math.abs(ca) / 262, Math.abs(sa) / 118);
      let rx = ca / m, rz = sa / m;
      const jit = k === 0 ? 0 : (r() - 0.5) * 0.22;
      const sc = scale[k] * (1 + jit);
      const dy = k === 0 ? 0 : (r() - 0.5) * 22;
      ring.push([rx * sc + (k === NR ? 18 : 0), levels[k] + dy, rz * sc]);
    }
    rings.push(ring);
  }
  const faces = [];
  for (let k = 0; k < NR; k++) {
    for (let i = 0; i < NS; i++) {
      const a = rings[k][i], b = rings[k][(i + 1) % NS], c = rings[k + 1][(i + 1) % NS], d = rings[k + 1][i];
      const q = [a, b, c, d].map((p) => [MX + p[0], p[1], MZ + p[2]]);
      // two triangles for a faceted look
      for (const tri of [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]) {
        const n = norm(cross(sub(tri[1], tri[0]), sub(tri[2], tri[0])));
        faces.push({ q: tri, n: [-n[0], -n[1], -n[2]], kind: 'rock', tag: 'rock', role: 'rock' });
      }
    }
  }
  return faces;
}

let ROCK = null;
function monolith(t) {
  if (!ROCK) ROCK = rockFaces();
  let faces = [];
  for (const B of BLOCKS) faces = faces.concat(boxFaces(B.b, B.kind, B.tag));
  faces = faces.concat(ROCK);
  faces = faces.filter(visible);
  // painter's algorithm
  faces.sort((a, b) => depthOf(b) - depthOf(a));
  let s = '';
  for (const f of faces) {
    const S = f.q.map((p) => proj(...p));
    let tone = faceTone(f.n, f.kind);
    const sw = f.kind === 'rock' ? 0 : LWT;
    s += poly(S, tone, sw);
    if (f.kind === 'rock') s += poly(S, 'none', 0);
    else s += windowsOn(f, t);
  }
  return s;
}

function rockLines() {
  // outline of the rocky underside + a few strata cracks, drawn on top
  if (!ROCK) ROCK = rockFaces();
  let s = '';
  // silhouette: project ring points and take a smoothed outline (left/right extremes per level)
  const r = rng(5);
  // facet edges with different tones get a line; approximate by drawing every
  // triangle edge whose two faces differ in tone (cheap: draw strata only)
  const vis = ROCK.filter(visible);
  const edgeMap = new Map();
  for (const f of vis) {
    const tone = faceTone(f.n, 'rock');
    for (let i = 0; i < 3; i++) {
      const a = f.q[i], b = f.q[(i + 1) % 3];
      const k1 = a.map((v) => v.toFixed(2)).join(','), k2 = b.map((v) => v.toFixed(2)).join(',');
      const key = k1 < k2 ? k1 + '|' + k2 : k2 + '|' + k1;
      if (!edgeMap.has(key)) edgeMap.set(key, { a, b, tones: [] });
      edgeMap.get(key).tones.push(tone);
    }
  }
  for (const e of edgeMap.values()) {
    const diff = e.tones.length === 1 || e.tones[0] !== e.tones[1];
    if (!diff) continue;
    s += pline([proj(...e.a), proj(...e.b)], INK, LWT);
  }
  return s;
}

// ------------------------------------------------------------ waterfalls
const FALLS = [
  // lip (m, relative), fall length in px, width0, width1
  { lip: [-318, 830, -40], len: 330, w0: 10, w1: 34, seed: 1 },
  { lip: [-118, 757, -122], len: 380, w0: 9, w1: 30, seed: 2 },
  { lip: [108, 824, -122], len: 340, w0: 8, w1: 28, seed: 3 },
  { lip: [292, 900, -20], len: 300, w0: 9, w1: 30, seed: 4 },
];

function waterfalls(t, bob) {
  let s = '';
  const ph = t / T;
  for (const fl of FALLS) {
    const lip = proj(MX + fl.lip[0], fl.lip[1], MZ + fl.lip[2]);
    lip[1] += bob;
    const n = 24;
    const L = [], R = [];
    const end = fl.len * 0.78;
    for (let i = 0; i <= n; i++) {
      const u = i / n, y = lip[1] + u * end;
      const w = fl.w0 + (fl.w1 - fl.w0) * Math.pow(u, 0.8);
      const wob = 1.2 * Math.sin(u * 9 + fl.seed + 2 * Math.PI * ph) * u;
      L.push([lip[0] - w / 2 + wob, y]);
      R.push([lip[0] + w / 2 + wob * 0.7, y]);
    }
    // spout
    s += poly([[lip[0] - fl.w0 / 2 - 4, lip[1] - 3], [lip[0] + fl.w0 / 2 + 4, lip[1] - 3],
      [lip[0] + fl.w0 / 2 + 2, lip[1] + 4], [lip[0] - fl.w0 / 2 - 2, lip[1] + 4]], C.stoneMid, 1.6);
    // body of the fall: white, outlined along its sides only
    s += poly(L.concat(R.slice().reverse()), C.water, 0);
    // a pale blue shadow strip on the right side
    const Rs = R.map(([x, y], i) => [x - (fl.w0 + (fl.w1 - fl.w0) * Math.pow(i / n, 0.8)) * 0.28, y]);
    s += poly(R.concat(Rs.slice().reverse()), C.waterSh, 0);
    // flowing streaks (dash pattern scrolls exactly 2 patterns per loop)
    const pat = [16, 9, 7, 12];
    const pl = pat.reduce((a, b) => a + b, 0);
    for (let k = 1; k <= 3; k++) {
      const f = k / 4;
      const S = L.map((p, i) => [p[0] + (R[i][0] - p[0]) * f, p[1]]);
      const off = -(ph * 2 * pl) - k * 11;
      s += pline(S, C.waterLine, 1.5, `stroke-dasharray="${pat.join(' ')}" stroke-dashoffset="${f2(off)}"`);
    }
    // edges, breaking up toward the bottom
    const cut = Math.floor(n * 0.72);
    s += pline(L.slice(0, cut + 1), INK, LWT);
    s += pline(R.slice(0, cut + 1), INK, LWT);
    const tailL = L.slice(cut), tailR = R.slice(cut);
    const pat2 = [10, 8, 6, 10, 3, 14];
    const pl2 = pat2.reduce((a, b) => a + b, 0);
    s += pline(tailL, INK, LWT, `stroke-dasharray="${pat2.join(' ')}" stroke-dashoffset="${f2(-ph * 2 * pl2)}"`);
    s += pline(tailR, INK, LWT, `stroke-dasharray="${pat2.join(' ')}" stroke-dashoffset="${f2(-ph * 2 * pl2 - 7)}"`);
    // spray: droplets streaming down from the broken bottom
    const r = rng(fl.seed * 17);
    const bottom = lip[1] + end;
    const wb = fl.w1;
    let drops = '';
    for (let i = 0; i < 14; i++) {
      const x = lip[0] + (r() - 0.5) * wb * 1.3;
      const p = (i / 14 + ph * 2) % 1;
      const y = bottom - 10 + p * fl.len * 0.3;
      const rr = 2.4 * (1 - p) + 0.4;
      drops += `<circle cx="${f2(x + (r() - 0.5) * 6 * p)}" cy="${f2(y)}" r="${f2(rr)}" fill="${C.water}" stroke="${INK}" stroke-width="1.2"/>`;
    }
    s += drops;
    // mist: puffs born at the bottom, drifting right and down, swelling then shrinking
    const circ = [];
    const NP = 7;
    for (let i = 0; i < NP; i++) {
      const p = (i / NP + ph) % 1;
      const rad = (fl.w1 * 0.55 + 26 * p) * Math.pow(Math.sin(Math.PI * Math.min(1, p * 1.05)), 0.55);
      if (rad < 1.5) continue;
      circ.push([lip[0] + 8 + 90 * p + (r() - 0.5) * 8, bottom + 22 + 55 * p - 18 * p * p, rad]);
    }
    // fixed core of the mist
    circ.push([lip[0], bottom + 18, fl.w1 * 0.8], [lip[0] - fl.w1 * 0.6, bottom + 30, fl.w1 * 0.55],
      [lip[0] + fl.w1 * 0.7, bottom + 26, fl.w1 * 0.7 + 3 * Math.sin(2 * Math.PI * ph + fl.seed)]);
    s += puffs(circ, { sw: LWT, lift: 0.28 });
  }
  return s;
}

function underMist(t, bob) {
  // a soft bank of mist hanging beneath the monolith
  const ph = 2 * Math.PI * t / T;
  const r = rng(9);
  const circ = [];
  for (let i = 0; i < 11; i++) {
    const x = 300 + i * 46 + (r() - 0.5) * 20;
    const y = 1150 + (r() - 0.5) * 30 + bob * 0.5;
    const rad = 20 + 18 * r() + 2.5 * Math.sin(ph + i * 1.7);
    circ.push([x + 3 * Math.sin(ph + i), y, rad]);
  }
  return puffs(circ, { sw: LWT, lift: 0.3 });
}

// ------------------------------------------------------------ rider & bird
function riderBird(t) {
  const ph = 2 * Math.PI * t / T;
  // weight shift: body bob and slight sway, legs stay planted
  const bob = 2.6 * Math.sin(ph);
  const tilt = 0.012 * Math.sin(ph - 0.6);
  const ox = 330, oy = 1800;     // between the feet, on the ground
  // body-frame transform around the hip
  const hip = [ox, oy - 222];
  const B = (x, y) => {
    const dx = x - hip[0], dy = y - hip[1];
    return [hip[0] + dx * Math.cos(tilt) - dy * Math.sin(tilt), hip[1] + dx * Math.sin(tilt) + dy * Math.cos(tilt) + bob];
  };
  const BB = (P) => P.map(([x, y]) => B(x, y));
  let s = '';
  // ---------------- ground shadow
  s += path(smoothClosed([[ox - 70, oy + 6], [ox + 10, oy - 2], [ox + 150, oy - 14], [ox + 230, oy - 18],
    [ox + 250, oy - 10], [ox + 150, oy + 2], [ox + 40, oy + 12]]), C.shadow, 0);
  // ---------------- far leg (behind)
  const legFar = (hipP) => {
    const knee = [ox - 22, oy - 118 + bob * 0.4];
    const foot = [ox - 8, oy - 4];
    return [hipP, knee, foot];
  };
  const legNear = (hipP) => {
    const knee = [ox + 18, oy - 112 + bob * 0.4];
    const foot = [ox + 34, oy + 2];
    return [hipP, knee, foot];
  };
  const drawLeg = (L, col, toesDir) => {
    let o = '';
    o += path(smoothClosed(ribbon([L[0], [(L[0][0] + L[1][0]) / 2, (L[0][1] + L[1][1]) / 2], L[1]], [26, 17, 11])), col === C.leg ? C.birdSh : C.birdSh, LW);
    o += poly(ribbon([L[1], [(L[1][0] + L[2][0]) / 2, (L[1][1] + L[2][1]) / 2], L[2]], [10, 8, 8]), col, LW);
    // knee joint
    o += `<circle cx="${f2(L[1][0])}" cy="${f2(L[1][1])}" r="6.5" fill="${col}" stroke="${INK}" stroke-width="${LW}"/>`;
    // toes
    const f = L[2];
    o += poly(ribbon([[f[0] - 4, f[1] - 2], [f[0] + 18 * toesDir, f[1] + 2], [f[0] + 34 * toesDir, f[1] + 4]], [9, 6, 3]), col, LW - 0.4);
    o += poly(ribbon([[f[0], f[1] - 3], [f[0] + 14 * toesDir, f[1] + 6], [f[0] + 24 * toesDir, f[1] + 9]], [8, 5, 3]), col, LW - 0.4);
    o += poly(ribbon([[f[0] + 2, f[1] - 3], [f[0] - 12 * toesDir, f[1] + 2]], [7, 3]), col, LW - 0.4);
    return o;
  };
  s += drawLeg(legFar(B(ox - 18, oy - 205)), '#e29a43', 1);
  // ---------------- tail plumes (behind body)
  const plumes = [
    [[ox - 70, oy - 250], [ox - 140, oy - 300], [ox - 190, oy - 320], [ox - 232, oy - 300]],
    [[ox - 72, oy - 240], [ox - 150, oy - 270], [ox - 205, oy - 262], [ox - 240, oy - 236]],
    [[ox - 70, oy - 230], [ox - 140, oy - 228], [ox - 190, oy - 206], [ox - 214, oy - 176]],
    [[ox - 66, oy - 222], [ox - 120, oy - 196], [ox - 150, oy - 160], [ox - 156, oy - 128]],
  ];
  plumes.forEach((P, i) => {
    const Q = P.map(([x, y], k) => {
      const a = k / (P.length - 1);
      return B(x + 0 * a, y + 6 * a * Math.sin(ph + i * 0.9 - a * 1.6));
    });
    const wd = [10, 22, 20, 2];
    s += path(smoothClosed(ribbon(Q, wd)), i % 2 === 0 ? C.plume : C.bird, LW);
    // quill line
    s += path(smoothOpen(Q.slice(0, 3)), 'none', 1.4);
  });
  // ---------------- body
  const body = BB([[ox - 92, oy - 236], [ox - 60, oy - 270], [ox + 10, oy - 284], [ox + 70, oy - 272],
    [ox + 98, oy - 240], [ox + 86, oy - 204], [ox + 30, oy - 184], [ox - 40, oy - 190], [ox - 84, oy - 208]]);
  s += path(smoothClosed(body), C.bird, LW);
  // belly shadow
  s += path(smoothOpen(BB([[ox - 80, oy - 206], [ox - 30, oy - 194], [ox + 30, oy - 190], [ox + 80, oy - 208]])), 'none', 1.4);
  const bellySh = BB([[ox - 84, oy - 208], [ox - 40, oy - 190], [ox + 30, oy - 184], [ox + 86, oy - 204],
    [ox + 70, oy - 210], [ox + 20, oy - 198], [ox - 40, oy - 200]]);
  s += path(smoothClosed(bellySh), C.birdSh, 0);
  // folded wing
  const wing = BB([[ox - 50, oy - 252], [ox + 10, oy - 262], [ox + 64, oy - 246], [ox + 44, oy - 222],
    [ox - 10, oy - 214], [ox - 72, oy - 222], [ox - 108, oy - 232]]);
  s += path(smoothClosed(wing), C.wing, LW);
  for (const k of [0.25, 0.5, 0.75]) {
    const a = B(ox - 108 + 60 * k, oy - 232 + 6 * k), b = B(ox - 30 + 60 * k, oy - 236 + 10 * k);
    s += pline([a, b], INK, 1.4);
  }
  // ---------------- near leg
  s += drawLeg(legNear(B(ox + 14, oy - 200)), C.leg, 1);
  // ---------------- neck & head, looking up toward the monolith
  const neckP = BB([[ox + 74, oy - 248], [ox + 104, oy - 300], [ox + 104, oy - 360], [ox + 122, oy - 410], [ox + 148, oy - 436]]);
  s += path(smoothClosed(ribbon(neckP, [46, 30, 24, 22, 22])), C.bird, LW);
  // neck ruff of pink feathers
  const ruff = BB([[ox + 62, oy - 262], [ox + 84, oy - 300], [ox + 110, oy - 300], [ox + 124, oy - 262], [ox + 96, oy - 246]]);
  s += path(smoothClosed(ruff), C.plume, LW);
  for (let k = 0; k < 3; k++) {
    const a = B(ox + 74 + k * 14, oy - 296 + k * 2), b = B(ox + 80 + k * 14, oy - 272);
    s += pline([a, b], INK, 1.3);
  }
  // head
  const hc = B(ox + 156, oy - 446);
  s += `<ellipse cx="${f2(hc[0])}" cy="${f2(hc[1])}" rx="20" ry="16" transform="rotate(-28 ${f2(hc[0])} ${f2(hc[1])})" fill="${C.bird}" stroke="${INK}" stroke-width="${LW}"/>`;
  // beak, pointing up-right
  s += poly([[hc[0] + 12, hc[1] - 12], [hc[0] + 46, hc[1] - 34], [hc[0] + 16, hc[1] - 2]], C.leg, LW);
  s += pline([[hc[0] + 14, hc[1] - 7], [hc[0] + 40, hc[1] - 28]], INK, 1.3);
  s += `<circle cx="${f2(hc[0] + 4)}" cy="${f2(hc[1] - 6)}" r="2.6" fill="${INK}"/>`;
  // crest plumes stirring
  for (let k = 0; k < 3; k++) {
    const base = [hc[0] - 8, hc[1] - 10];
    const sw = 5 * Math.sin(ph + k * 1.1);
    const P = [base, [base[0] - 24 - 6 * k, base[1] - 14 - 8 * k + sw * 0.3], [base[0] - 52 - 8 * k, base[1] - 8 - 12 * k + sw]];
    s += path(smoothClosed(ribbon(P, [5, 7, 1.5])), C.plume, 1.8);
  }
  // bridle and reins
  const hand = B(ox + 52, oy - 330);
  s += pline([[hc[0] + 10, hc[1] + 4], [hc[0] - 14, hc[1] + 8]], INK, 1.6);
  s += path(smoothOpen([[hc[0] - 12, hc[1] + 8], [hc[0] - 40, hc[1] + 40], [hand[0] + 4, hand[1] + 6]]), 'none', 1.6);
  // ---------------- saddle and blanket
  const blanket = BB([[ox - 52, oy - 276], [ox + 30, oy - 282], [ox + 40, oy - 226], [ox - 46, oy - 220]]);
  s += poly(blanket, C.accent, LW);
  const st = BB([[ox - 50, oy - 236], [ox + 38, oy - 242], [ox + 39, oy - 233], [ox - 48, oy - 227]]);
  s += poly(st, C.stoneLit, 1.4);
  const saddle = BB([[ox - 40, oy - 284], [ox + 30, oy - 290], [ox + 36, oy - 312], [ox + 24, oy - 302], [ox - 34, oy - 298], [ox - 48, oy - 304]]);
  s += path(smoothClosed(saddle, 0.6), C.saddle, LW);
  // ---------------- rider (seated, leaning back, face turned up to the monolith)
  // leg hanging down the bird's flank
  const thigh = BB([[ox - 14, oy - 296], [ox + 30, oy - 300], [ox + 34, oy - 270], [ox + 26, oy - 236], [ox + 6, oy - 236], [ox + 6, oy - 270]]);
  s += path(smoothClosed(thigh, 0.5), C.coatSh, LW);
  const boot = BB([[ox + 4, oy - 242], [ox + 28, oy - 242], [ox + 30, oy - 214], [ox + 42, oy - 208], [ox + 42, oy - 200], [ox + 4, oy - 200]]);
  s += poly(boot, C.boot, LW);
  // torso
  const torso = BB([[ox - 30, oy - 296], [ox + 22, oy - 300], [ox + 30, oy - 340], [ox + 18, oy - 386], [ox - 10, oy - 396], [ox - 30, oy - 370], [ox - 36, oy - 330]]);
  s += path(smoothClosed(torso, 0.7), C.coat, LW);
  // coat shadow side
  const tsh = BB([[ox - 30, oy - 296], [ox - 8, oy - 298], [ox - 14, oy - 340], [ox - 22, oy - 384], [ox - 30, oy - 370], [ox - 36, oy - 330]]);
  s += path(smoothClosed(tsh, 0.7), C.coatSh, 0);
  s += path(smoothClosed(torso, 0.7), 'none', LW);
  // belt
  s += pline(BB([[ox - 34, oy - 318], [ox + 26, oy - 322]]), INK, 4.5);
  // arm forward to the reins
  const arm = BB([[ox + 6, oy - 378], [ox + 34, oy - 352], [ox + 52, oy - 334]]);
  s += path(smoothClosed(ribbon(arm, [18, 15, 12])), C.coat, LW);
  s += `<circle cx="${f2(hand[0] + 2)}" cy="${f2(hand[1] + 2)}" r="6.5" fill="${C.skin}" stroke="${INK}" stroke-width="${LW - 0.6}"/>`;
  // scarf: tied at the neck, trailing back in the wind (travelling wave)
  const neck = B(ox - 2, oy - 392);
  const sc = [];
  const NS = 14;
  for (let i = 0; i <= NS; i++) {
    const u = i / NS;
    const x = neck[0] - 8 - 150 * u;
    const y = neck[1] + 6 + 30 * u + 10 * u * Math.sin(2 * Math.PI * (u * 1.6 - t / T)) + 4 * u * Math.sin(2 * Math.PI * (u * 3.1 - 2 * t / T));
    sc.push([x, y]);
  }
  const widths = sc.map((_, i) => 16 - 6 * (i / NS) + 2 * Math.sin(2 * Math.PI * (i / NS * 2 - t / T)));
  s += path(smoothClosed(ribbon(sc, widths)), C.accent, LW);
  // scarf fringe stripes
  for (const k of [4, 8, 11]) {
    const a = sc[k], wv = widths[k] / 2;
    s += pline([[a[0], a[1] - wv], [a[0] + 2, a[1] + wv]], INK, 1.3);
  }
  // collar knot
  s += `<ellipse cx="${f2(neck[0] - 2)}" cy="${f2(neck[1] + 4)}" rx="15" ry="9" fill="${C.accent}" stroke="${INK}" stroke-width="${LW}"/>`;
  // head: hooded, face turned up-right
  const hd = B(ox + 2, oy - 414);
  const hood = [[hd[0] - 22, hd[1] + 14], [hd[0] - 24, hd[1] - 6], [hd[0] - 12, hd[1] - 24], [hd[0] + 8, hd[1] - 28], [hd[0] + 18, hd[1] - 16], [hd[0] + 10, hd[1] + 12]];
  s += path(smoothClosed(hood, 0.8), C.hood, LW);
  // face in profile looking up
  const face = [[hd[0] + 8, hd[1] - 18], [hd[0] + 20, hd[1] - 22], [hd[0] + 26, hd[1] - 14], [hd[0] + 22, hd[1] - 9], [hd[0] + 24, hd[1] - 4], [hd[0] + 16, hd[1] + 4], [hd[0] + 8, hd[1] + 6]];
  s += path(smoothClosed(face, 0.5), C.skin, LW - 0.6);
  s += `<circle cx="${f2(hd[0] + 16)}" cy="${f2(hd[1] - 14)}" r="1.8" fill="${INK}"/>`;
  // hood shadow fold
  s += path(smoothOpen([[hd[0] - 16, hd[1] + 10], [hd[0] - 14, hd[1] - 8], [hd[0] - 4, hd[1] - 22]]), 'none', 1.4);
  return s;
}

// footprints leading in from the lower left
function tracks() {
  let s = '';
  const prints = [[60, 1900], [118, 1870], [150, 1846], [196, 1830], [214, 1818], [252, 1810]];
  prints.forEach(([x, y], i) => {
    const sc = 0.55 + 0.45 * (y - 1800) / 100;
    const d = `M${f2(x)},${f2(y)} l${f2(14 * sc)},${f2(-3 * sc)} M${f2(x)},${f2(y)} l${f2(12 * sc)},${f2(3 * sc)} M${f2(x)},${f2(y)} l${f2(-6 * sc)},${f2(0)}`;
    s += `<path d="${d}" stroke="${C.saltLine}" stroke-width="${f2(3.2 * sc)}" stroke-linecap="round" fill="none"/>`;
  });
  return s;
}

function renderSVG(t) {
  const ph = 2 * Math.PI * t / T;
  const bob = 4.0 * Math.sin(ph);           // the monolith floats, very slowly
  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`;
  s += sky();
  s += clouds(t);
  s += mesas();
  s += ground();
  s += `<g transform="translate(0 ${f2(bob)})">`;
  s += underMist(t, 0);
  s += monolith(t);
  s += rockLines();
  s += roofs();
  s += flags(t);
  s += '</g>';
  s += waterfalls(t, bob);
  s += tracks();
  s += riderBird(t);
  s += '</svg>';
  return s;
}

if (typeof module !== 'undefined') module.exports = { renderSVG, W, H };
