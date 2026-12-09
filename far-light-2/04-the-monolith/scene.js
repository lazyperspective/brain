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
  const ink = opts.ink ?? INK;
  let s = '<g>';
  for (const [x, y, r] of circles) s += `<circle cx="${f2(x)}" cy="${f2(y)}" r="${f2(r + sw / 2)}" fill="${ink}"/>`;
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

function cumulus(id, x, y, w, h, seed, t) {
  const r = rng(seed);
  const ph = 2 * Math.PI * t / T;
  const sw = LWT;
  x += 2.5 * Math.sin(ph + seed);
  const n = Math.max(4, Math.min(8, Math.round(w / h * 1.6)));
  const circ = [];
  for (let i = 0; i < n; i++) {
    const u = i / (n - 1);
    const hp = Math.pow(Math.sin(Math.PI * (0.08 + 0.84 * u)), 0.9);
    const rad = h * (0.28 + 0.42 * hp) * (0.85 + 0.3 * r());
    circ.push([x - w / 2 + u * w + (r() - 0.5) * w * 0.05, y - rad * 0.35 - h * 0.25 * hp + 0.8 * Math.sin(ph + i * 1.3), rad]);
  }
  // a couple of towering lobes on top
  for (let k = 0; k < 2; k++) {
    const u = 0.35 + 0.3 * r();
    circ.push([x - w / 2 + u * w, y - h * (0.62 + 0.12 * k), h * (0.30 - 0.06 * k) * (0.9 + 0.2 * r())]);
  }
  let xmin = 1e9, xmax = -1e9;
  for (const [cx, cy, rr] of circ) {
    const dy = y - cy;
    if (Math.abs(dy) < rr) { const hc = Math.sqrt(rr * rr - dy * dy); xmin = Math.min(xmin, cx - hc); xmax = Math.max(xmax, cx + hc); }
  }
  let s = `<clipPath id="${id}"><rect x="0" y="0" width="${W}" height="${f2(y)}"/></clipPath><g clip-path="url(#${id})">`;
  for (const [cx, cy, rr] of circ) s += `<circle cx="${f2(cx)}" cy="${f2(cy)}" r="${f2(rr + sw / 2)}" fill="${INK}"/>`;
  for (const [cx, cy, rr] of circ) s += `<circle cx="${f2(cx)}" cy="${f2(cy)}" r="${f2(rr - sw / 2)}" fill="${C.cloudSh}"/>`;
  s += `</g><clipPath id="${id}w"><rect x="0" y="0" width="${W}" height="${f2(y - h * 0.17)}"/></clipPath><g clip-path="url(#${id}w)">`;
  for (const [cx, cy, rr] of circ) s += `<circle cx="${f2(cx - rr * 0.06)}" cy="${f2(cy - rr * 0.12)}" r="${f2((rr - sw / 2) * 0.97)}" fill="${C.cloud}"/>`;
  s += '</g>';
  s += pline([[xmin, y], [xmax, y]], INK, sw);
  return s;
}

function clouds(t) {
  let s = '';
  s += cumulus('c1', 190, 300, 230, 62, 3, t);
  s += cumulus('c2', 935, 1040, 170, 44, 7, t);
  s += cumulus('c3', 120, 1150, 190, 46, 11, t);
  s += cumulus('c4', 660, 1326, 150, 40, 19, t);
  s += cumulus('c5', 1020, 1356, 110, 30, 23, t);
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
    if (z0 > 46) break;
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
  const sty = { near: [C.saltLine, 1.7], mid: [C.saltLine, 1.15], far: ['#c9d7e0', 0.75] };
  for (const k of ['far', 'mid', 'near']) {
    let d = '';
    for (const L of lines[k]) d += 'M' + L.map((p) => f2(p[0]) + ',' + f2(p[1])).join('L');
    s += `<path d="${d}" fill="none" stroke="${sty[k][0]}" stroke-width="${sty[k][1]}" stroke-linejoin="round"/>`;
  }
  s += pline([[0, HZ], [W, HZ]], INK, 1.6);
  return s;
}

// ------------------------------------------------------------ the monolith
const MX = 60, MZ = 1600;      // centre of the monolith (m)
const SUN = norm([-0.62, 0.52, -0.58]);
function norm(v) { const l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; }
function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

function planPoly(seed, A, B, n, jit) {
  const r = rng(seed);
  const P = [];
  for (let i = 0; i < n; i++) {
    const a = ((i + (r() - 0.5) * 0.4) / n) * 2 * Math.PI;
    const ca = Math.cos(a), sa = Math.sin(a);
    const m = Math.pow(Math.pow(Math.abs(ca) / A, 3) + Math.pow(Math.abs(sa) / B, 3), -1 / 3);
    const k = 1 + (r() - 0.5) * jit;
    P.push([ca * m * k, sa * m * k]);
  }
  return P;
}
const scalePlan = (P, k) => P.map(([x, z]) => [x * k, z * k]);

const SLABS = (() => {
  const S1 = planPoly(11, 252, 136, 11, 0.10);
  const S2 = planPoly(12, 246, 132, 11, 0.10);
  const S3 = planPoly(13, 234, 126, 10, 0.11);
  const S4 = planPoly(14, 214, 116, 10, 0.12);
  const C1 = planPoly(15, 178, 98, 9, 0.10);
  return [
    { plan: S1, y0: 600, y1: 700, kind: 'S', seed: 1, onRock: true },
    { plan: scalePlan(S2, 0.92), y0: 700, y1: 730, kind: 'G', seed: 2 },
    { plan: S2, y0: 730, y1: 862, kind: 'S', seed: 3 },
    { plan: scalePlan(S3, 0.92), y0: 862, y1: 888, kind: 'G', seed: 4 },
    { plan: S3, y0: 888, y1: 1002, kind: 'S', seed: 5 },
    { plan: scalePlan(S4, 0.91), y0: 1002, y1: 1026, kind: 'G', seed: 6 },
    { plan: S4, y0: 1026, y1: 1120, kind: 'S', seed: 7 },
    { plan: C1, y0: 1120, y1: 1142, kind: 'S', seed: 8, crown: true },
  ];
})();

const V3 = (x, y, z) => [MX + x, y, MZ + z];

function slabFaces(sl) {
  const P = sl.plan, n = P.length, F = [];
  for (let i = 0; i < n; i++) {
    const a = P[i], b = P[(i + 1) % n];
    let nx = b[1] - a[1], nz = -(b[0] - a[0]);
    const mx = (a[0] + b[0]) / 2, mz = (a[1] + b[1]) / 2;
    if (nx * mx + nz * mz < 0) { nx = -nx; nz = -nz; }
    const l = Math.hypot(nx, nz);
    F.push({
      q: [V3(a[0], sl.y0, a[1]), V3(b[0], sl.y0, b[1]), V3(b[0], sl.y1, b[1]), V3(a[0], sl.y1, a[1])],
      n: [nx / l, 0, nz / l], kind: sl.kind === 'G' ? 'gallery' : 'stone', slab: sl, a, b, role: 'side', idx: i,
    });
  }
  if (!sl.onRock) {
    F.push({ q: P.map(([x, z]) => V3(x, sl.y0, z)), n: [0, -1, 0], kind: sl.kind === 'G' ? 'gallery' : 'stone', slab: sl, role: 'bottom' });
  }
  return F;
}

function faceTone(n, kind) {
  const l = dot(n, SUN);
  if (kind === 'rock') {
    if (n[1] < -0.72) return C.rockDeep;
    return l > 0.28 ? C.rockLit : l > -0.05 ? C.rockSh : C.rockDeep;
  }
  if (kind === 'gallery') return l > 0.2 ? C.stoneSh : C.stoneDeep;
  if (n[1] < -0.5) return C.stoneDeep;
  if (l > 0.3) return C.stoneLit;
  if (l > -0.05) return C.stoneMid;
  return C.stoneSh;
}

function visible(f) {
  const k = f.q.length;
  const c = f.q.reduce((a, p) => [a[0] + p[0] / k, a[1] + p[1] / k, a[2] + p[2] / k], [0, 0, 0]);
  return dot(f.n, sub([0, EYE, 0], c)) > 0;
}
function depthOf(f) {
  const k = f.q.length;
  const c = f.q.reduce((a, p) => [a[0] + p[0] / k, a[1] + p[1] / k, a[2] + p[2] / k], [0, 0, 0]);
  return Math.hypot(c[0], c[1] - EYE, c[2]);
}

// map face-local (u metres along the edge, v = height in metres) to screen
function faceMap(f) {
  const [ax, az] = f.a, [bx, bz] = f.b;
  const L = Math.hypot(bx - ax, bz - az);
  return { L, at: (u, v) => proj(MX + ax + (bx - ax) * u / L, v, MZ + az + (bz - az) * u / L) };
}

function detailFace(f, t) {
  if (f.role !== 'side') return '';
  const sl = f.slab, { L, at } = faceMap(f);
  const r = rng(sl.seed * 1000 + f.idx * 37 + 5);
  const l = dot(f.n, SUN);
  let s = '';
  const quad = (u0, u1, v0, v1) => [at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)];
  const arch = (u, v, w, h) => {
    const P = [at(u - w / 2, v), at(u + w / 2, v)];
    for (let k = 0; k <= 6; k++) {
      const a = k / 6 * Math.PI;
      P.push(at(u + Math.cos(a) * w / 2, v + h - w / 2 + Math.sin(a) * w / 2));
    }
    return P;
  };
  if (sl.kind === 'G') {
    // colonnade: pillars standing in the shadowed gallery
    const step = 16;
    const pc = l > 0.2 ? C.stoneLit : C.stoneMid;
    for (let u = 5; u < L - 4; u += step) {
      s += poly(quad(u, u + 4.6, sl.y0, sl.y1), pc, 1.3);
    }
    // the gallery floor edge catches light
    return s;
  }
  // stone faces: rows of tiny windows carved into the rock
  const H = sl.y1 - sl.y0;
  const nrows = Math.max(1, Math.floor(H / 34));
  const lit = l > -0.05;
  for (let row = 0; row < nrows; row++) {
    const v0 = sl.y0 + 12 + row * (H - 18) / nrows;
    const style = r();
    let u = 6 + r() * 6;
    while (u < L - 8) {
      if (r() < 0.22) { u += 9 + r() * 14; continue; }
      if (style < 0.35) s += poly(arch(u, v0, 4.4, 10), C.win, 0);
      else s += poly(quad(u - 2.1, u + 2.1, v0, v0 + 7.5), C.win, 0);
      u += 8.5 + (r() < 0.2 ? 6 : 0);
    }
  }
  // occasional doorway with a small balcony
  if (L > 60 && lit && r() < 0.7) {
    const u = L * (0.3 + 0.4 * r()), v = sl.y0 + 8;
    s += poly(arch(u, v, 9, 20), C.win, 1.3);
    s += poly(quad(u - 8, u + 8, v - 2, v), C.stoneLit, 1.2);
  }
  // carved stair climbing the face: a sunken ramp with step lines
  if (L > 90 && lit && sl.seed === 3 && f.idx % 2 === 0) {
    const u0 = L * 0.12, u1 = L * 0.46, run = 9;
    const band = [at(u0, sl.y0 + 2), at(u1, sl.y1 - 2), at(u1 + run, sl.y1 - 2), at(u0 + run, sl.y0 + 2)];
    s += poly(band, C.stoneMid, 1.3);
    const nst = 14;
    let d = '';
    for (let k = 1; k < nst; k++) {
      const a = k / nst;
      const A = at(u0 + (u1 - u0) * a, sl.y0 + 2 + (H - 4) * a), Bq = at(u0 + (u1 - u0) * a + run, sl.y0 + 2 + (H - 4) * a);
      d += `M${f2(A[0])},${f2(A[1])}L${f2(Bq[0])},${f2(Bq[1])}`;
    }
    s += `<path d="${d}" stroke="${INK}" stroke-width="1" fill="none"/>`;
  }
  // hanging banners on the broad faces
  if (L > 70 && lit && (sl.seed === 3 || sl.seed === 5) && f.idx % 3 === 1) {
    const u = L * 0.62, w = 6, len = sl.seed === 3 ? 46 : 38;
    const sway = 0.8 * Math.sin(2 * Math.PI * (t || 0) / T + f.idx);
    const P = [at(u, sl.y1 - 2), at(u + w, sl.y1 - 2), at(u + w + sway, sl.y1 - len), at(u + w / 2 + sway, sl.y1 - len + 5), at(u + sway, sl.y1 - len)];
    s += poly(P, C.accent, 1.3);
    s += poly([at(u + 2, sl.y1 - 2), at(u + 3.4, sl.y1 - 2), at(u + 3.4 + sway, sl.y1 - len + 3), at(u + 2 + sway, sl.y1 - len + 3)], '#fbf7ee', 0);
  }
  // rock strata: a long, nearly straight line
  if (L > 40 && r() < 0.8) {
    const v = sl.y0 + H * (0.3 + 0.45 * r());
    const P = [];
    const ua = L * 0.08 * r(), ub = L * (0.75 + 0.25 * r());
    for (let j = 0; j <= 4; j++) {
      const u = ua + (ub - ua) * j / 4;
      P.push(at(u, v + (r() - 0.5) * 1.2));
    }
    s += pline(P, INK, 1.1);
  }
  return s;
}

// rough rocky underside: rings shrinking to a point, faceted
function rockFaces() {
  const r = rng(77);
  const base = SLABS[0].plan;
  const levels = [604, 586, 540, 482, 428, 380, 338];
  const scale = [1.04, 1.0, 0.84, 0.62, 0.40, 0.19, 0.0];
  const rings = [];
  for (let k = 0; k < levels.length; k++) {
    const ring = [];
    const NS = base.length;
    for (let i = 0; i < NS; i++) {
      const p = base[i];
      const jit = k <= 1 ? (r() - 0.5) * 0.04 : (r() - 0.5) * 0.24;
      const sc = scale[k] * (1 + jit);
      const dy = k <= 1 ? (r() - 0.5) * 6 : (r() - 0.5) * 26;
      ring.push([p[0] * sc + (k === levels.length - 1 ? 26 : 0), levels[k] + dy, p[1] * sc]);
    }
    rings.push(ring);
  }
  const faces = [];
  const NS = base.length;
  for (let k = 0; k < rings.length - 1; k++) {
    for (let i = 0; i < NS; i++) {
      const a = rings[k][i], b = rings[k][(i + 1) % NS], c = rings[k + 1][(i + 1) % NS], d = rings[k + 1][i];
      const q = [a, b, c, d].map((p) => V3(p[0], p[1], p[2]));
      const tris = k === rings.length - 2 ? [[q[0], q[1], q[2]]] : [[q[0], q[1], q[2]], [q[0], q[2], q[3]]];
      for (const tri of tris) {
        let n = norm(cross(sub(tri[1], tri[0]), sub(tri[2], tri[0])));
        const cen = [(tri[0][0] + tri[1][0] + tri[2][0]) / 3 - MX, 0, (tri[0][2] + tri[1][2] + tri[2][2]) / 3 - MZ];
        if (n[0] * cen[0] + n[2] * cen[2] < 0) n = [-n[0], -n[1], -n[2]];
        faces.push({ q: tri, n, kind: 'rock', role: 'rock' });
      }
    }
  }
  return faces;
}

let ROCK = null;
function monolithFaces() {
  if (!ROCK) ROCK = rockFaces();
  let faces = [];
  for (const sl of SLABS) faces = faces.concat(slabFaces(sl));
  faces = faces.concat(ROCK);
  return faces.filter(visible).sort((a, b) => depthOf(b) - depthOf(a));
}

function monolith(t) {
  const faces = monolithFaces();
  let s = crown(t);
  for (const f of faces) {
    const S = f.q.map((p) => proj(...p));
    const tone = faceTone(f.n, f.kind);
    if (f.kind === 'rock') s += `<polygon points="${pts(S)}" fill="${tone}" stroke="${tone}" stroke-width="1" stroke-linejoin="round"/>`;
    else s += poly(S, tone, LWT);
    if (f.kind !== 'rock') s += detailFace(f, t);
  }
  s += rockLines(faces);
  return s;
}

function rockLines(faces) {
  // draw facet edges only where the tone changes, plus the silhouette
  const vis = faces.filter((f) => f.kind === 'rock');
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
  let d = '';
  for (const e of edgeMap.values()) {
    if (e.tones.length === 2 && e.tones[0] === e.tones[1]) continue;
    const A = proj(...e.a), B = proj(...e.b);
    // skip the top rim (covered by the stone above)
    if (e.a[1] > 600 && e.b[1] > 600) continue;
    d += `M${f2(A[0])},${f2(A[1])}L${f2(B[0])},${f2(B[1])}`;
  }
  let s = `<path d="${d}" fill="none" stroke="${INK}" stroke-width="${LWT}" stroke-linecap="round"/>`;
  // a few cracks and hanging stones
  const r = rng(404);
  for (let k = 0; k < 7; k++) {
    const x = -150 + 300 * r(), y = 470 + 110 * r();
    const P = [];
    let px = x, py = y;
    for (let j = 0; j < 4; j++) { P.push(proj(MX + px, py, MZ - 140 * (1 - (600 - py) / 300))); px += (r() - 0.5) * 18; py -= 8 + 10 * r(); }
    s += pline(P, INK, 1.3);
  }
  return s;
}

function crown(t) {
  // buildings on the summit, drawn before the slabs (their feet hide behind the parapet)
  let s = '';
  const box = (x0, x1, z0, z1, y0, y1, roofH, roofCol) => {
    const fr = [proj(MX + x0, y0, MZ + z0), proj(MX + x1, y0, MZ + z0), proj(MX + x1, y1, MZ + z0), proj(MX + x0, y1, MZ + z0)];
    const rt = [proj(MX + x1, y0, MZ + z0), proj(MX + x1, y0, MZ + z1), proj(MX + x1, y1, MZ + z1), proj(MX + x1, y1, MZ + z0)];
    let o = poly(rt, C.stoneSh, LWT) + poly(fr, C.stoneLit, LWT);
    if (roofH > 0) {
      const ap = proj(MX + (x0 + x1) / 2, y1 + roofH, MZ + (z0 + z1) / 2);
      o += poly([fr[3], fr[2], ap], roofCol, LWT);
      o += poly([fr[2], proj(MX + x1, y1, MZ + z1), ap], C.accentSh, LWT);
    }
    return { o, fr };
  };
  // tall slender tower, left
  let b = box(-152, -122, -44, -14, 1130, 1262, 52, C.accent);
  s += b.o;
  for (let k = 0; k < 4; k++) {
    const y = 1150 + k * 22;
    s += poly([proj(MX - 140, y, MZ - 44), proj(MX - 134, y, MZ - 44), proj(MX - 134, y + 11, MZ - 44), proj(MX - 140, y + 11, MZ - 44)], C.win, 0);
  }
  // drum and dome, centre
  const c = proj(MX - 6, 1196, MZ + 14);
  const rx = FOC * 54 / (MZ + 14), ry = FOC * 62 / (MZ + 14);
  const drumTop = c[1], drumBot = proj(MX - 6, 1130, MZ - 30)[1];
  s += poly([[c[0] - rx * 0.86, drumBot], [c[0] + rx * 0.86, drumBot], [c[0] + rx * 0.86, drumTop], [c[0] - rx * 0.86, drumTop]], C.stoneLit, LWT);
  s += poly([[c[0] + rx * 0.35, drumBot], [c[0] + rx * 0.86, drumBot], [c[0] + rx * 0.86, drumTop], [c[0] + rx * 0.35, drumTop]], C.stoneMid, 0);
  for (let k = -3; k <= 3; k++) {
    const x = c[0] + k * rx * 0.22;
    s += poly([[x - 2, drumTop + 6], [x + 2, drumTop + 6], [x + 2, drumBot - 6], [x - 2, drumBot - 6]], C.win, 0);
  }
  s += poly([[c[0] - rx * 0.86, drumBot], [c[0] + rx * 0.86, drumBot], [c[0] + rx * 0.86, drumTop], [c[0] - rx * 0.86, drumTop]], 'none', LWT);
  s += path(`M${f2(c[0] - rx)},${f2(c[1])} A${f2(rx)},${f2(ry)} 0 0 1 ${f2(c[0] + rx)},${f2(c[1])} Z`, C.accent, LWT);
  s += path(`M${f2(c[0] + rx * 0.2)},${f2(c[1] - ry)} A${f2(rx)},${f2(ry)} 0 0 1 ${f2(c[0] + rx)},${f2(c[1])} L${f2(c[0] + rx * 0.42)},${f2(c[1])} A${f2(rx * 0.62)},${f2(ry)} 0 0 0 ${f2(c[0] + rx * 0.2)},${f2(c[1] - ry)}Z`, C.accentSh, 0);
  // dome ribs
  for (const k of [-0.55, 0, 0.55]) {
    s += path(`M${f2(c[0] + k * rx)},${f2(c[1])} Q${f2(c[0] + k * rx * 0.75)},${f2(c[1] - ry * 0.8)} ${f2(c[0])},${f2(c[1] - ry)}`, 'none', 1.2);
  }
  s += path(`M${f2(c[0] - rx)},${f2(c[1])} A${f2(rx)},${f2(ry)} 0 0 1 ${f2(c[0] + rx)},${f2(c[1])}`, 'none', LWT);
  const top = [c[0], c[1] - ry];
  s += poly([[top[0] - 5, top[1] + 2], [top[0] + 5, top[1] + 2], [top[0] + 4, top[1] - 12], [top[0] - 4, top[1] - 12]], C.stoneLit, 1.5);
  s += pline([[top[0], top[1] - 12], [top[0], top[1] - 26]], INK, 1.5);
  // low pavilions, right
  s += box(96, 142, -64, -30, 1128, 1160, 22, C.accent).o;
  s += box(58, 84, -50, -24, 1128, 1150, 0, C.accent).o;
  s += box(-96, -70, -60, -34, 1128, 1152, 16, C.accent).o;
  return s;
}

function flags(t) {
  let s = '';
  const ph = 2 * Math.PI * t / T;
  const poles = [[-137, 1314, -29], [119, 1182, -47]];
  poles.forEach(([x, y, z], i) => {
    const base = proj(MX + x, y, MZ + z);
    const top = [base[0], base[1] - 24];
    s += pline([base, top], INK, 1.5);
    const P = [], Q = [];
    for (let k = 0; k <= 6; k++) {
      const u = k / 6;
      const w = 2.4 * u * Math.sin(ph * 2 - u * 5 + i);
      P.push([top[0] - 28 * u, top[1] + 1 + w]);
      Q.unshift([top[0] - 28 * u, top[1] + 9 - 5 * u + w]);
    }
    s += poly(P.concat(Q), C.accent, 1.5);
  });
  return s;
}

// ------------------------------------------------------------ waterfalls
function lipOf(slabIdx, pick, y) {
  const P = SLABS[slabIdx].plan;
  let best = P[0];
  for (const p of P) if (pick(p) > pick(best)) best = p;
  return [best[0], y, best[1]];
}
const FALLS = [
  { lip: () => lipOf(2, (p) => -p[0], 862), end: 1190, w0: 12, w1: 46, seed: 1, dir: -1 },
  { lip: () => { const l = lipOf(4, (p) => -p[1] - 3 * Math.abs(p[0] + 30), 1002); return [l[0] + 4, l[1], l[2]]; }, end: 1236, w0: 14, w1: 56, seed: 2, dir: 0 },
  { lip: () => lipOf(0, (p) => p[0], 700), end: 1170, w0: 11, w1: 40, seed: 4, dir: 1 },
];

function waterfalls(t, bob) {
  let s = '';
  const ph = t / T;
  const tw = 2 * Math.PI * ph;
  for (const fl of FALLS) {
    const lp = fl.lip();
    const lip = proj(MX + lp[0], lp[1], MZ + lp[2]);
    lip[1] += bob;
    const len = fl.end - lip[1];
    const n = 40, brk = 0.86;
    const cx = (u) => lip[0] - 10 * u * u + fl.dir * 16 * (1 - Math.exp(-u * 22)); // arcs off the lip, wind leans it
    const wd = (u) => fl.w0 + (fl.w1 - fl.w0) * Math.pow(u / 0.86, 1.25);
    const L = [], R = [];
    for (let i = 0; i <= n; i++) {
      const u = brk * i / n, y = lip[1] + u * len;
      const wob = 1.6 * u * Math.sin(u * 14 + fl.seed + tw);
      L.push([cx(u) - wd(u) / 2 + wob, y]);
      R.push([cx(u) + wd(u) / 2 + wob * 0.6, y]);
    }
    // sheet
    s += poly(L.concat(R.slice().reverse()), C.water, 0);
    if (fl.dir !== 0) {
      // the water curls over the lip of the terrace
      const e = fl.dir;
      s += path(`M${f2(lip[0] - e * 10)},${f2(lip[1] - 3)} Q${f2(lip[0] + e * 8)},${f2(lip[1] - 7)} ${f2(cx(0.05) + e * wd(0.05) / 2)},${f2(lip[1] + 0.05 * len)} L${f2(cx(0.05) - e * wd(0.05) / 2)},${f2(lip[1] + 0.05 * len)} Q${f2(lip[0])},${f2(lip[1] + 2)} ${f2(lip[0] - e * 10)},${f2(lip[1] + 3)}Z`, C.water, LWT);
    }
    const Rs = R.map(([x, y], i) => [x - wd(brk * i / n) * 0.26, y]);
    s += poly(R.concat(Rs.slice().reverse()), C.waterSh, 0);
    // flowing streaks: the dash pattern scrolls exactly two repeats per loop
    const pat = [22, 9, 8, 13];
    const pl = pat.reduce((x, y) => x + y, 0);
    for (let k = 1; k <= 4; k++) {
      const f = k / 5;
      const S = L.map((p, i) => [p[0] + (R[i][0] - p[0]) * f, p[1]]);
      s += pline(S, C.waterLine, 1.5, `stroke-dasharray="${pat.join(' ')}" stroke-dashoffset="${f2(-(ph * 2 * pl) - k * 13)}"`);
    }
    s += pline(L, INK, LWT);
    s += pline(R, INK, LWT);
    // spray droplets streaming from the strand tips (stream repeats every loop)
    const r = rng(fl.seed * 17);
    const yb = lip[1] + brk * len, wb = wd(brk);
    const tipY = yb + 6;
    for (let i = 0; i < 16; i++) {
      const x = cx(0.95) + (r() - 0.5) * wb * 2.2;
      const p = (i / 16 + ph * 2) % 1;
      const y = tipY - 70 + p * 60;
      const rr = 2.6 * (1 - p) + 0.6;
      s += `<circle cx="${f2(x - 6 * p)}" cy="${f2(y)}" r="${f2(rr)}" fill="${C.water}" stroke="${INK}" stroke-width="1.1"/>`;
    }
    // mist: a billowing core, and puffs that drift off to the left, swell and thin away
    const circ = [];
    const base = tipY - 4;
    const NP = 9;
    for (let i = 0; i < NP; i++) {
      const p = (i / NP + ph) % 1;
      const jx = (r() - 0.5) * 12, jy = (r() - 0.5) * 10;
      const rad = (wb * 0.38 + 34 * p) * Math.pow(Math.sin(Math.PI * Math.min(1, p * 1.03)), 0.6);
      if (rad < 2) continue;
      circ.push([cx(1) - 18 - 150 * p + jx, base + 14 + 30 * p + jy, rad]);
    }
    const breathe = (k) => 1 + 0.06 * Math.sin(tw + k * 1.9 + fl.seed);
    circ.push([cx(1), base - 14, wb * 0.62 * breathe(0)], [cx(1) - wb * 0.75, base + 2, wb * 0.55 * breathe(1)],
      [cx(1) + wb * 0.7, base + 0, wb * 0.5 * breathe(2)], [cx(1) - wb * 0.2, base + 18, wb * 0.62 * breathe(3)],
      [cx(1) + wb * 0.3, base - 34, wb * 0.45 * breathe(4)], [cx(1) - wb * 0.35, base - 30, wb * 0.42 * breathe(5)]);
    s += puffs(circ, { sw: 1.8, lift: 0.26, ink: '#6fa9cf', sh: '#ddeef8' });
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
function scallopEdge(P, n, depth) {
  // replace a polyline by a chain of small outward arcs (feather tips)
  const out = [];
  for (let i = 0; i < P.length - 1; i++) {
    const a = P[i], b = P[i + 1];
    for (let k = 0; k < n; k++) {
      const u0 = k / n, u1 = (k + 1) / n;
      const p0 = [a[0] + (b[0] - a[0]) * u0, a[1] + (b[1] - a[1]) * u0];
      const p1 = [a[0] + (b[0] - a[0]) * u1, a[1] + (b[1] - a[1]) * u1];
      const dx = p1[0] - p0[0], dy = p1[1] - p0[1], l = Math.hypot(dx, dy) || 1;
      out.push(p0, [(p0[0] + p1[0]) / 2 - dy / l * depth, (p0[1] + p1[1]) / 2 + dx / l * depth]);
    }
  }
  out.push(P[P.length - 1]);
  return out;
}

function riderBird(t) {
  const ph = 2 * Math.PI * t / T;
  const bob = 2.4 * Math.sin(ph);                 // weight shift
  const tilt = 0.010 * Math.sin(ph - 0.7);
  const piv = [330, 1610];
  const LIFT = 46;
  const B = (x, y) => {
    const dx = x - piv[0], dy = y - piv[1];
    return [piv[0] + dx * Math.cos(tilt) - dy * Math.sin(tilt), piv[1] + dx * Math.sin(tilt) + dy * Math.cos(tilt) + bob - LIFT];
  };
  const BB = (P) => P.map(([x, y]) => B(x, y));
  let s = '';
  const circ = (c, r, fill, sw = LW) => `<circle cx="${f2(c[0])}" cy="${f2(c[1])}" r="${r}" fill="${fill}" stroke="${INK}" stroke-width="${sw}"/>`;
  // ---------------- ground shadow (sun from the upper left, behind us)
  s += path(smoothClosed([[262, 1806], [330, 1792], [430, 1780], [560, 1768], [600, 1774], [520, 1792], [380, 1810]]), C.shadow, 0);
  // ---------------- legs
  const leg = (kneeTop, foot, heelBack, col, toeCol) => {
    const knee = B(...kneeTop);
    const heel = [foot[0] - heelBack + (knee[0] - kneeTop[0]) * 0.4, foot[1] - 84 + (knee[1] - kneeTop[1] + LIFT) * 0.35];
    let o = '';
    o += poly(ribbon([knee, [(knee[0] + heel[0]) / 2, (knee[1] + heel[1]) / 2], heel], [16, 12, 12]), col, LW);
    o += poly(ribbon([heel, [(heel[0] + foot[0]) / 2, (heel[1] + foot[1]) / 2], foot], [12, 9.5, 9.5]), col, LW);
    o += circ(heel, 7.5, col);
    // toes: two forward, one back
    o += poly(ribbon([[foot[0] - 2, foot[1] - 3], [foot[0] + 20, foot[1] + 1], [foot[0] + 38, foot[1] + 3]], [10, 7, 3]), toeCol, LW - 0.4);
    o += poly(ribbon([[foot[0], foot[1] - 2], [foot[0] + 16, foot[1] + 5], [foot[0] + 28, foot[1] + 9]], [9, 6, 3]), toeCol, LW - 0.4);
    o += poly(ribbon([[foot[0] + 2, foot[1] - 2], [foot[0] - 14, foot[1] + 3]], [8, 3]), toeCol, LW - 0.4);
    return o;
  };
  // far leg (behind the body)
  s += leg([300, 1676], [292, 1797], 20, '#dc9a45', '#dc9a45');
  // ---------------- tail plumes
  const plumes = [
    { P: [[226, 1572], [176, 1520], [126, 1500], [84, 1512]], w: [14, 24, 20, 2], c: C.plume },
    { P: [[222, 1582], [164, 1556], [110, 1556], [70, 1582]], w: [14, 26, 22, 2], c: C.bird },
    { P: [[222, 1592], [170, 1596], [124, 1618], [100, 1656]], w: [14, 24, 20, 2], c: C.plume },
    { P: [[226, 1600], [190, 1624], [166, 1666], [162, 1706]], w: [12, 20, 16, 2], c: C.bird },
    { P: [[232, 1566], [200, 1500], [176, 1462], [150, 1446]], w: [10, 18, 14, 2], c: C.bird },
  ];
  plumes.forEach((pl, i) => {
    const Q = pl.P.map(([x, y], k) => {
      const a = k / (pl.P.length - 1);
      return B(x + 3 * a * Math.sin(ph + i * 1.3 - a * 2.0), y + 7 * a * Math.sin(ph + i * 0.9 - a * 1.7));
    });
    s += path(smoothClosed(ribbon(Q, pl.w)), pl.c, LW);
    s += path(smoothOpen(Q.slice(0, 3)), 'none', 1.3);
  });
  // ---------------- body
  const body = BB([[212, 1584], [248, 1548], [306, 1528], [372, 1530], [420, 1550], [446, 1590], [432, 1634],
    [376, 1660], [296, 1660], [236, 1636]]);
  s += path(smoothClosed(body), C.bird, LW);
  const belly = BB([[236, 1636], [296, 1660], [376, 1660], [432, 1634], [420, 1628], [370, 1644], [296, 1646], [246, 1626]]);
  s += path(smoothClosed(belly), C.birdSh, 0);
  s += path(smoothClosed(body), 'none', LW);
  // ---------------- near thigh + leg
  const thigh = BB([[318, 1600], [356, 1592], [380, 1616], [372, 1660], [354, 1694], [336, 1692], [318, 1650]]);
  s += leg([346, 1690], [338, 1800], 22, C.leg, C.leg);
  s += path(smoothClosed(thigh), C.bird, LW);
  s += path(smoothOpen(BB([[330, 1650], [344, 1672], [352, 1690]])), 'none', 1.3);
  // ---------------- folded wing: a long teardrop pointing back, layered primaries
  const wingTop = BB([[404, 1578], [360, 1562], [300, 1566], [246, 1590], [214, 1616]]);
  const wingLow = scallopEdge(BB([[214, 1616], [262, 1622], [318, 1626], [374, 1618], [404, 1596]]), 2, 6);
  s += poly(wingTop.concat(wingLow), C.wing, LW);
  // covert row
  const cov = scallopEdge(BB([[396, 1586], [352, 1596], [300, 1598], [252, 1604]]), 2, 5);
  s += pline(cov, INK, 1.4);
  s += path(smoothOpen(BB([[300, 1608], [262, 1612], [226, 1614]])), 'none', 1.3);
  // ---------------- neck, ruff and head (head raised toward the monolith)
  const neckP = BB([[414, 1566], [440, 1506], [442, 1446], [452, 1388], [470, 1344], [490, 1320]]);
  s += path(smoothClosed(ribbon(neckP, [58, 40, 31, 27, 25, 22])), C.bird, LW);
  // feather lines down the neck
  s += path(smoothOpen(BB([[430, 1500], [434, 1450], [442, 1400]])), 'none', 1.3);
  // ruff of pink feathers at the base of the neck
  const ruffTop = BB([[404, 1540], [420, 1512], [446, 1508], [462, 1530]]);
  const ruffLow = [];
  const rl = BB([[462, 1530], [452, 1566], [428, 1584], [404, 1572]]);
  for (let i = 0; i < rl.length - 1; i++) {
    const a = rl[i], b = rl[i + 1];
    for (let k = 0; k < 3; k++) {
      const u = (k + 0.5) / 3;
      const m = [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
      ruffLow.push([a[0] + (b[0] - a[0]) * k / 3, a[1] + (b[1] - a[1]) * k / 3], [m[0] + 4, m[1] + 10]);
    }
  }
  s += poly(ruffTop.concat(ruffLow), C.plume, LW);
  const hc = B(500, 1306);
  s += `<ellipse cx="${f2(hc[0])}" cy="${f2(hc[1])}" rx="23" ry="17" transform="rotate(-34 ${f2(hc[0])} ${f2(hc[1])})" fill="${C.bird}" stroke="${INK}" stroke-width="${LW}"/>`;
  // beak
  s += poly([[hc[0] + 13, hc[1] - 14], [hc[0] + 58, hc[1] - 44], [hc[0] + 20, hc[1] - 2]], C.leg, LW);
  s += pline([[hc[0] + 16, hc[1] - 8], [hc[0] + 50, hc[1] - 37]], INK, 1.3);
  s += circ([hc[0] + 4, hc[1] - 6], 3.2, INK, 0);
  s += `<circle cx="${f2(hc[0] + 5)}" cy="${f2(hc[1] - 7)}" r="1" fill="#fff"/>`;
  // crest plumes stirring
  for (let k = 0; k < 3; k++) {
    const base = [hc[0] - 10, hc[1] - 10];
    const sw = 6 * Math.sin(ph + k * 1.1);
    const P = [base, [base[0] - 26 - 6 * k, base[1] - 16 - 9 * k + sw * 0.3], [base[0] - 56 - 9 * k, base[1] - 10 - 13 * k + sw]];
    s += path(smoothClosed(ribbon(P, [5, 8, 1.5])), C.plume, 1.8);
  }
  // ---------------- saddle blanket draped over the back
  const blTop = BB([[312, 1530], [342, 1524], [376, 1526], [394, 1534]]);
  const blLow = BB([[392, 1590], [352, 1598], [314, 1590]]);
  s += poly(blTop.concat(blLow), C.accent, LW);
  s += poly(BB([[392, 1578], [352, 1586], [314, 1578], [314, 1570], [352, 1578], [392, 1570]]), C.stoneLit, 1.3);
  // tassels
  for (let k = 0; k < 5; k++) {
    const p = B(318 + k * 18, 1592 + (k % 2) * 2);
    s += pline([p, [p[0] + 1.5 * Math.sin(ph + k), p[1] + 9]], INK, 1.6);
  }
  // ---------------- rider
  // stirrup strap and boot
  const hip = B(358, 1508);
  const knee = B(400, 1540), ankle = B(392, 1600);
  s += pline([B(372, 1532), [ankle[0] + 4, ankle[1] + 6]], INK, 1.8);
  // coat skirt over the flank, tails stirring
  const sk = BB([[332, 1500], [376, 1502], [392, 1538], [384, 1576 + 3 * Math.sin(ph)], [356, 1580 + 4 * Math.sin(ph - 0.6)], [330, 1570 + 4 * Math.sin(ph - 1.2)], [322, 1528]]);
  s += path(smoothClosed(sk, 0.6), C.coatSh, LW);
  // near leg: thigh forward, shin down
  s += path(smoothClosed(ribbon([hip, knee], [26, 21])), C.coat, LW);
  s += path(smoothClosed(ribbon([knee, ankle], [20, 16])), C.coat, LW);
  const boot = [[ankle[0] - 9, ankle[1] - 14], [ankle[0] + 9, ankle[1] - 14], [ankle[0] + 10, ankle[1] - 2], [ankle[0] + 24, ankle[1] + 4], [ankle[0] + 24, ankle[1] + 11], [ankle[0] - 10, ankle[1] + 11]];
  s += poly(boot, C.boot, LW);
  // torso, leaning back to look up
  const torso = BB([[334, 1512], [380, 1512], [384, 1470], [374, 1436], [346, 1426], [330, 1452]]);
  s += path(smoothClosed(torso, 0.7), C.coat, LW);
  const tsh = BB([[334, 1512], [350, 1512], [346, 1470], [344, 1430], [330, 1452]]);
  s += path(smoothClosed(tsh, 0.7), C.coatSh, 0);
  s += path(smoothClosed(torso, 0.7), 'none', LW);
  s += pline(BB([[331, 1494], [382, 1494]]), INK, 4.5);
  s += circ(B(372, 1494), 3.2, C.leg, 1.3);
  // scarf: knotted at the throat, trailing back in the wind (travelling wave)
  const neck = B(356, 1426);
  const sc = [];
  const NS = 16;
  for (let i = 0; i <= NS; i++) {
    const u = i / NS;
    const x = neck[0] - 10 - 170 * u;
    const y = neck[1] + 8 + 28 * u * u + 11 * u * Math.sin(2 * Math.PI * (u * 1.5 - t / T)) + 3.5 * u * Math.sin(2 * Math.PI * (u * 3.0 - 2 * t / T));
    sc.push([x, y]);
  }
  const widths = sc.map((_, i) => 18 - 5 * (i / NS) + 3 * Math.sin(2 * Math.PI * (i / NS * 2 - t / T)));
  s += path(smoothClosed(ribbon(sc, widths)), C.accent, LW);
  // fold lines and fringe
  for (const k of [5, 9, 13]) {
    const a = sc[k], wv = widths[k] / 2;
    s += pline([[a[0], a[1] - wv + 2], [a[0] + 3, a[1] + wv - 2]], INK, 1.3);
  }
  const tail = sc[NS];
  for (let k = -1; k <= 1; k++) s += pline([[tail[0], tail[1] + k * 5], [tail[0] - 9, tail[1] + k * 6 + 1.5 * Math.sin(ph * 2 + k)]], INK, 1.5);
  s += `<ellipse cx="${f2(neck[0] - 2)}" cy="${f2(neck[1] + 6)}" rx="17" ry="10" fill="${C.accent}" stroke="${INK}" stroke-width="${LW}"/>`;
  // arm to the reins
  const sh = B(366, 1440), el = B(390, 1478), hand = B(420, 1474);
  s += path(smoothClosed(ribbon([sh, el, hand], [20, 16, 13])), C.coat, LW);
  s += circ(hand, 7, C.skin, LW - 0.6);
  // reins, slack, to the bird's beak corner
  s += path(smoothOpen([[hand[0] + 4, hand[1]], [hand[0] + 40, hand[1] - 8], [hc[0] - 6, hc[1] + 30], [hc[0] + 10, hc[1] + 2]]), 'none', 1.6);
  s += pline([[hc[0] + 14, hc[1] + 2], [hc[0] - 10, hc[1] + 8]], INK, 1.6);
  // head: white hood, face turned up toward the monolith
  const hd = B(360, 1398);
  const hood = [[hd[0] - 24, hd[1] + 22], [hd[0] - 28, hd[1] - 2], [hd[0] - 16, hd[1] - 24], [hd[0] + 4, hd[1] - 31], [hd[0] + 18, hd[1] - 20], [hd[0] + 14, hd[1] + 10], [hd[0] + 4, hd[1] + 24]];
  s += path(smoothClosed(hood, 0.85), C.hood, LW);
  const hsh = [[hd[0] - 24, hd[1] + 22], [hd[0] - 28, hd[1] - 2], [hd[0] - 18, hd[1] - 22], [hd[0] - 12, hd[1] - 4], [hd[0] - 10, hd[1] + 20]];
  s += path(smoothClosed(hsh, 0.8), C.hoodSh, 0);
  s += path(smoothClosed(hood, 0.85), 'none', LW);
  const face = [[hd[0] + 6, hd[1] - 22], [hd[0] + 20, hd[1] - 26], [hd[0] + 29, hd[1] - 17], [hd[0] + 25, hd[1] - 11], [hd[0] + 28, hd[1] - 6], [hd[0] + 19, hd[1] + 4], [hd[0] + 8, hd[1] + 6]];
  s += path(smoothClosed(face, 0.5), C.skin, LW - 0.6);
  s += `<circle cx="${f2(hd[0] + 18)}" cy="${f2(hd[1] - 15)}" r="2" fill="${INK}"/>`;
  return s;
}

// footprints leading in from the lower left
function tracks() {
  // three-toed prints pressed into the salt, leading in from the lower left
  let s = '';
  const col = '#a9c1d1';
  const prints = [[-1.95, 4.75, 1], [-1.62, 5.05, -1], [-1.36, 5.42, 1]];
  for (const [X, Z, side] of prints) {
    const c = proj(X + side * 0.07, 0, Z);
    const sc = FOC / Z / 290;
    const ahead = proj(X + 0.35, 0, Z + 0.45);
    const dir = Math.atan2(ahead[1] - c[1], ahead[0] - c[0]);
    let o = '';
    for (const a of [-0.55, 0, 0.55]) {
      const L = (a === 0 ? 34 : 27) * sc;
      const tip = [c[0] + Math.cos(dir + a) * L, c[1] + Math.sin(dir + a) * L * 0.55];
      o += poly(ribbon([c, [(c[0] + tip[0]) / 2, (c[1] + tip[1]) / 2], tip], [8 * sc, 6 * sc, 2 * sc]), col, 0);
    }
    const back = [c[0] - Math.cos(dir) * 12 * sc, c[1] - Math.sin(dir) * 12 * sc * 0.55];
    o += poly(ribbon([c, back], [7 * sc, 3 * sc]), col, 0);
    o += `<ellipse cx="${f2(c[0])}" cy="${f2(c[1])}" rx="${f2(7 * sc)}" ry="${f2(4 * sc)}" fill="${col}"/>`;
    s += o;
  }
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
  s += monolith(t);
  s += flags(t);
  s += '</g>';
  s += waterfalls(t, bob);
  s += tracks();
  const BS = 0.8, fx = 300, fy = 1800;
  s += `<g transform="translate(${fx - 330 * BS} ${fy - 1800 * BS}) scale(${BS})">`;
  s += riderBird(t);
  s += '</g>';
  s += '</svg>';
  return s;
}

if (typeof module !== 'undefined') module.exports = { renderSVG, W, H };
