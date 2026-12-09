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

function cumulus(id, x, y, w, h, seed, t) {
  const r = rng(seed);
  const ph = 2 * Math.PI * t / T;
  const sw = LWT;
  x += 2.5 * Math.sin(ph + seed);
  const n = 6 + Math.floor(r() * 3);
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
  for (const [cx, cy, rr] of circ) s += `<circle cx="${f2(cx - rr * 0.08)}" cy="${f2(cy - rr * 0.22)}" r="${f2((rr - sw / 2) * 0.96)}" fill="${C.cloud}"/>`;
  s += '</g>';
  s += pline([[xmin, y], [xmax, y]], INK, sw);
  return s;
}

function clouds(t) {
  let s = '';
  s += cumulus('c1', 190, 300, 230, 62, 3, t);
  s += cumulus('c2', 935, 1040, 170, 44, 7, t);
  s += cumulus('c3', 120, 1150, 190, 46, 11, t);
  s += cumulus('c4', 640, 1318, 120, 26, 19, t);
  s += cumulus('c5', 1000, 1342, 110, 22, 23, t);
  s += cumulus('c6', 330, 1352, 90, 18, 29, t);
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

function detailFace(f) {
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
    const step = 11.5;
    const pc = l > 0.2 ? C.stoneLit : C.stoneMid;
    for (let u = 4; u < L - 3; u += step) {
      s += poly(quad(u, u + 3.6, sl.y0, sl.y1), pc, 1.3);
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
  // carved stair climbing the face
  if (L > 90 && lit && sl.seed === 3) {
    const u0 = L * 0.18, u1 = L * 0.55;
    const P = [];
    const nst = 16;
    for (let k = 0; k <= nst; k++) {
      const u = u0 + (u1 - u0) * k / nst, v = sl.y0 + 4 + (H - 8) * k / nst;
      P.push(at(u, v), at(u + (u1 - u0) / nst, v));
    }
    s += pline(P, INK, 1.2);
    const lo = [at(u0, sl.y0 + 4), at(u1, sl.y1 - 4), at(u1, sl.y1 - 12), at(u0, sl.y0 - 4)];
    s += pline([lo[0], lo[1]], INK, 1.3);
  }
  // rock strata: a few long, slightly wandering lines
  const ns = H > 60 ? 2 : 1;
  for (let k = 0; k < ns; k++) {
    const v = sl.y0 + H * (0.25 + 0.5 * r());
    const P = [];
    const ua = L * 0.05 * r(), ub = L * (0.7 + 0.3 * r());
    for (let j = 0; j <= 6; j++) {
      const u = ua + (ub - ua) * j / 6;
      P.push(at(u, v + (r() - 0.5) * 3));
    }
    s += pline(P, INK, 1.2);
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
    s += poly(S, tone, f.kind === 'rock' ? 0 : LWT);
    if (f.kind !== 'rock') s += detailFace(f);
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
  let b = box(-150, -124, -44, -18, 1130, 1236, 46, C.accent);
  s += b.o;
  for (let k = 0; k < 4; k++) {
    const y = 1150 + k * 22;
    s += poly([proj(MX - 140, y, MZ - 44), proj(MX - 134, y, MZ - 44), proj(MX - 134, y + 11, MZ - 44), proj(MX - 140, y + 11, MZ - 44)], C.win, 0);
  }
  // drum and dome, centre
  const c = proj(MX - 6, 1172, MZ + 14);
  const rx = FOC * 46 / (MZ + 14), ry = FOC * 52 / (MZ + 14);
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
  const poles = [[-137, 1282, -31], [119, 1182, -47]];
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
  { lip: () => lipOf(2, (p) => -p[0], 862), end: 1236, w0: 9, w1: 34, seed: 1 },
  { lip: () => { const l = lipOf(4, (p) => -p[1] - 3 * Math.abs(p[0] + 30), 1002); return [l[0] + 4, l[1], l[2]]; }, end: 1290, w0: 11, w1: 40, seed: 2 },
  { lip: () => lipOf(2, (p) => -p[1] - 2.0 * Math.abs(p[0] - 150), 862), end: 1262, w0: 8, w1: 30, seed: 3 },
  { lip: () => lipOf(0, (p) => p[0], 700), end: 1218, w0: 9, w1: 30, seed: 4 },
];

function waterfalls(t, bob) {
  let s = '';
  const ph = t / T;
  for (const fl of FALLS) {
    const lp = fl.lip();
    const lip = proj(MX + lp[0], lp[1], MZ + lp[2]);
    lip[1] += bob;
    fl.len = fl.end - lip[1];
    const n = 30;
    const L = [], R = [];
    const end = fl.len * 0.80;
    for (let i = 0; i <= n; i++) {
      const u = i / n, y = lip[1] + u * end;
      const w = fl.w0 + (fl.w1 - fl.w0) * Math.pow(u, 0.8);
      const wob = 1.2 * Math.sin(u * 9 + fl.seed + 2 * Math.PI * ph) * u;
      L.push([lip[0] - w / 2 + wob, y]);
      R.push([lip[0] + w / 2 + wob * 0.7, y]);
    }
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
      const jx = (r() - 0.5) * 8;
      const rad = (fl.w1 * 0.55 + 26 * p) * Math.pow(Math.sin(Math.PI * Math.min(1, p * 1.05)), 0.55);
      if (rad < 1.5) continue;
      circ.push([lip[0] + 8 + 90 * p + jx, bottom + 22 + 55 * p - 18 * p * p, rad]);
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
  // three-toed prints leading in from the lower left (ground plane, perspective)
  let s = '';
  const col = '#a3bccd';
  const N = 9;
  for (let i = 0; i < N; i++) {
    const u = i / (N - 1);
    // trail on the ground: from near-left to the bird's feet
    const X = -3.9 + 2.75 * u + (i % 2 ? 0.16 : -0.16), Z = 2.65 + 2.25 * u;
    const c = proj(X, 0, Z);
    const sc = FOC / Z / 330;
    const dir = Math.atan2(-(proj(X + 0.2, 0, Z + 0.3)[1] - c[1]), proj(X + 0.2, 0, Z + 0.3)[0] - c[0]);
    let d = '';
    for (const a of [-0.45, 0, 0.45]) {
      const L = 26 * sc;
      d += `M${f2(c[0])},${f2(c[1])}l${f2(Math.cos(dir + a) * L)},${f2(-Math.sin(dir + a) * L * 0.45)}`;
    }
    d += `M${f2(c[0])},${f2(c[1])}l${f2(-Math.cos(dir) * 10 * sc)},${f2(Math.sin(dir) * 10 * sc * 0.45)}`;
    s += `<path d="${d}" stroke="${col}" stroke-width="${f2(4.2 * sc)}" stroke-linecap="round" fill="none"/>`;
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
