// Timeline + droplet simulation for SOLE. All motion is authored here; the shader only draws.
'use strict';

const FPS = 30, DUR = 3.0;
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;
const lerp3 = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
const add3 = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub3 = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul3 = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const len3 = a => Math.hypot(a[0], a[1], a[2]);
const easeIn = (u, p) => Math.pow(clamp(u, 0, 1), p);
const easeOut = (u, p) => 1 - Math.pow(1 - clamp(u, 0, 1), p);

// --- ports of shader shape functions (shoe-local) ---
function ybot(x) { const toe = sstep(0.30, 1.48, x); const hl = sstep(-0.85, -1.42, x); return 0.035 + 0.30 * toe * toe + 0.11 * hl * hl; }
function thick(x) { let th = lerp(0.29, 0.45, sstep(0.55, -0.85, x)); th *= lerp(1, 0.62, sstep(0.95, 1.48, x)); return th; }
function sdEll2(px, pz, rx, rz) { const k0 = Math.hypot(px / rx, pz / rz), k1 = Math.hypot(px / (rx * rx), pz / (rz * rz)); return k0 * (k0 - 1) / k1; }
function smin(a, b, k) { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; }
function outline(x, z) { return smin(sdEll2(x + 0.80, z, 0.58, 0.385), sdEll2(x - 0.62, z + 0.035, 0.86, 0.485), 0.30); }

// rotate local->world by pitch a (+ = toe up)
function rotL2W(l, a) { const c = Math.cos(a), s = Math.sin(a); return [c * l[0] - s * l[1], s * l[0] + c * l[1], l[2]]; }
function minYAt(a) { // lowest outsole point when pitched by a
  let m = 1e9;
  for (let x = -1.42; x <= 1.46; x += 0.02) { const w = rotL2W([x, ybot(x) - 0.038, 0], a); m = Math.min(m, w[1]); }
  return m;
}
function lowestX(a) {
  let m = 1e9, bx = 0;
  for (let x = -1.42; x <= 1.46; x += 0.02) { const w = rotL2W([x, ybot(x) - 0.038, 0], a); if (w[1] < m) { m = w[1]; bx = x; } }
  return bx;
}

// ---------------- pose ----------------
const T_CONTACT = 0.30;
const T_RELEASE = 2.36, T_TOEOFF = 2.70;
function pose(t) {
  let ang, air, px;
  if (t < T_CONTACT) {
    const u = t / T_CONTACT;
    ang = lerp(0.24, 0.19, u);
    air = 0.62 * Math.pow(1 - u, 1.25);
    px = lerp(-0.35, -0.05, u);
  } else if (t < T_RELEASE) {
    const u = (t - T_CONTACT) / 0.30;
    ang = 0.19 * (1 - easeIn(u, 1.7));
    air = 0; px = -0.05 + 0.04 * sstep(0, 1, u);
  } else {
    const u = (t - T_RELEASE) / (3.0 - T_RELEASE);
    ang = -0.95 * easeIn(u, 1.6);
    const lift = Math.max(0, t - T_TOEOFF);
    air = 2.2 * lift * lift + 0.9 * lift;
    px = -0.01 + 0.25 * easeIn(u, 2) + 1.6 * lift * lift;
  }
  let comp;
  if (t < T_CONTACT) comp = 0;
  else if (t < T_RELEASE) comp = easeOut((t - T_CONTACT) / 0.38, 2.2);
  else comp = 1 - easeOut((t - T_RELEASE) / 0.22, 2);
  const pos = [px, air - minYAt(ang) - 0.012 * comp, 0];
  let shin;
  if (t < T_CONTACT) shin = 0.06; else if (t < T_RELEASE) shin = lerp(0.06, 0.22, sstep(T_CONTACT, T_RELEASE, t));
  else shin = lerp(0.22, 0.85, easeIn((t - T_RELEASE) / (3 - T_RELEASE), 1.3));
  return { ang, pos, comp, shin };
}
function l2w(l, P) { return add3(P.pos, rotL2W(l, P.ang)); }

// dive point: lateral midsole sidewall at local x=-0.35, mid height
function divePointLocal() {
  const x = -0.35, v = 0.5;
  const yb = ybot(x), th = thick(x) * (1 - 0.13);
  const y = yb + th * v;
  // find z where outline - flare = 0
  const flare = 0.045 * (1 - v) * (1 - v) + 0.055 * Math.sin(Math.PI * v);
  let lo = 0, hi = 0.8;
  for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; if (outline(x, m) - flare > 0) hi = m; else lo = m; }
  return [x, y, lo];
}

// ---------------- droplets ----------------
function rng(seed) { let s = seed >>> 0; return () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const G = 2.6;
function makeDrops() {
  const R = rng(7), D = [];
  const radius = () => 0.007 + 0.036 * Math.pow(R(), 2.4);
  // splash 1: heel/midfoot contact, sheet thrown outward as the sole rolls down
  const P0 = pose(T_CONTACT + 0.25);
  for (let i = 0; i < 190; i++) {
    const side = R() < 0.62 ? 1 : -1;
    const x = lerp(-1.35, 0.4, Math.pow(R(), 0.9));
    let z = 0; { let lo = 0, hi = 0.8; for (let k = 0; k < 30; k++) { const m = (lo + hi) / 2; if (outline(x, side * m) > 0) hi = m; else lo = m; } z = side * lo; }
    const t0 = T_CONTACT + 0.02 + 0.30 * sstep(-1.35, 0.4, x) + 0.06 * R();
    const p = l2w([x, 0.0, z + side * 0.02], P0); p[1] = 0.004;
    const out = 0.45 + 1.7 * Math.pow(R(), 0.8);
    const up = 0.6 + 1.7 * Math.pow(R(), 0.7);
    let v = [(R() - 0.5) * 0.8 - 0.25 * (x < -1.2 ? 1 : 0), up, side * out];
    D.push({ t0, p, v, r: radius() });
  }
  // a few heavy drops flung toward the lens (foreground bokeh)
  for (let i = 0; i < 14; i++) {
    const p = l2w([lerp(-1.1, 0.1, R()), 0.0, 0.45], P0); p[1] = 0.01;
    D.push({ t0: T_CONTACT + 0.05 + 0.25 * R(), p, v: [(R() - 0.5) * 0.6, 0.9 + 0.8 * R(), 1.4 + 1.2 * R()], r: 0.02 + 0.025 * R() });
  }
  // splash 2: toe-off burst (forefoot) + flung back off the sole
  const P1 = pose(T_TOEOFF - 0.12);
  for (let i = 0; i < 190; i++) {
    const side = R() < 0.6 ? 1 : -1;
    const x = lerp(0.1, 1.3, R());
    let lo = 0, hi = 0.8; for (let k = 0; k < 30; k++) { const m = (lo + hi) / 2; if (outline(x, side * m) > 0) hi = m; else lo = m; }
    const p = l2w([x, ybot(x) - 0.03, side * lo], P1); p[1] = Math.max(p[1], 0.005);
    const t0 = T_TOEOFF - 0.18 + 0.22 * R();
    const sp = 1.0 + 2.0 * Math.pow(R(), 0.8);
    const v = [-0.4 + 1.2 * (R() - 0.3), sp * (0.8 + 0.5 * R()), side * (0.3 + 1.1 * R())];
    D.push({ t0, p, v, r: radius() * 1.1 });
  }
  return D;
}
const DROPS = makeDrops();
function dropsAt(t) {
  const out = [];
  for (const d of DROPS) {
    const dt = t - d.t0;
    if (dt < 0) continue;
    const p = [d.p[0] + d.v[0] * dt, d.p[1] + d.v[1] * dt - 0.5 * G * dt * dt, d.p[2] + d.v[2] * dt];
    const v = [d.v[0], d.v[1] - G * dt, d.v[2]];
    if (p[1] < -d.r) continue;
    const grow = sstep(0, 0.07, dt);           // emerges from the film
    const alpha = grow * (1 - sstep(0, -d.r * 0.5, p[1] - d.r));
    out.push([p[0], p[1], p[2], d.r * (0.4 + 0.6 * grow), v[0], v[1], v[2], alpha]);
  }
  return out;
}

// ---------------- interior ----------------
function iPath(s) { return [s, 0.9, -1.2 * Math.sin(0.21 * s)]; }

function frameParams(t) {
  const P = pose(t);
  const D = divePointLocal();
  const Dw = l2w(D, P);
  const nrmW = [0, 0, 1];
  // exterior camera: low ground-level, 3/4 lateral, slow push
  const C0 = [1.05 - 0.10 * t, 0.16, 5.5 - 0.30 * Math.min(t, 0.6)];
  const T0 = [0.12, 0.85, 0.0];
  let cam = C0, tgt = T0, fov = 47, focus = 0, ap = 22;
  const DIVE0 = 0.40, DIVE1 = 0.80, EXIT0 = 2.20, EXIT1 = 2.52;
  const close = add3(Dw, mul3(nrmW, 0.012));
  if (t > DIVE0 && t < EXIT0) {
    const u = easeIn((t - DIVE0) / (DIVE1 - DIVE0), 2.4);
    cam = lerp3(C0, close, u); tgt = lerp3(T0, Dw, Math.pow(easeOut((t - DIVE0) / (DIVE1 - DIVE0), 2), 0.8));
    fov = lerp(47, 26, u);
  }
  const Cend = [1.25, 0.22, 5.7];
  const Tend = [0.35, 1.05, 0.0];
  if (t >= EXIT0) {
    const u = easeOut((t - EXIT0) / (EXIT1 - EXIT0 + 0.28), 3.2);
    cam = lerp3(close, Cend, u); tgt = lerp3(Dw, Tend, easeOut((t - EXIT0) / 0.6, 2.2)); fov = lerp(26, 46, u);
  }
  focus = len3(sub3(Dw, cam)) * 0.98 + 0.0;
  if (t < DIVE0) focus = len3(sub3(Dw, cam)) - 0.1;
  ap = 20 * Math.min(1, focus / 3.5) + 4;
  // iris + mode
  let iris = 0, mode = 0;
  if (t > 0.58 && t < 0.86) { mode = 0.5; iris = 1.9 * easeIn((t - 0.58) / 0.28, 1.8); }
  else if (t >= 0.86 && t < EXIT0) mode = 1;
  else if (t >= EXIT0 && t < 2.47) { mode = 0.5; iris = 1.9 * (1 - easeOut((t - EXIT0) / 0.27, 1.6)); }
  if (mode === 0.5 && iris > 1.75) mode = 1;
  // interior camera
  const sEnter = -9;
  let s;
  if (t < EXIT0) {
    const u = clamp((t - 0.58) / 1.62, 0, 1);
    s = sEnter + 9.5 * easeOut(u, 3.2) + 0.7 * u;
  } else {
    const u = (t - EXIT0) / 0.3;
    s = sEnter + 10.2 - 10 * easeIn(u, 2.2);
  }
  const ic = iPath(s);
  const exitRise = t > EXIT0 ? 6 * easeIn((t - EXIT0) / 0.3, 2.4) : 0;
  ic[1] += exitRise;
  const look = sstep(0.9, 1.5, t) * (1 - sstep(1.75, 2.15, t));
  const ahead = iPath(s + 3);
  const it = [ahead[0], ahead[1] + 0.15 + 1.0 * look - 0.9 * sstep(1.75, 2.15, t) + exitRise * 0.9, ahead[2]];
  const iroll = 0.10 * Math.sin(t * 1.3) - 0.06;
  const waveS = lerp(-14, 12, clamp((t - 0.75) / 1.25, 0, 1));
  const waveA = sstep(0.70, 1.00, t);
  const rebound = t > 1.85 ? lerp(-12, 16, clamp((t - 1.85) / 0.55, 0, 1)) : -100;
  let flash = 0;
  flash += 0.06 * Math.exp(-Math.pow((t - 2.21) / 0.05, 2));
  return {
    uT: t,
    uCamPos: cam, uCamTgt: tgt, uFov: fov,
    uShoePos: P.pos, uShoeAng: P.ang, uComp: P.comp, uShinAng: P.shin,
    uFocusE: focus, uApE: ap,
    uImpactT: t - T_CONTACT, uImpactP: l2w([-1.0, 0, 0.2], pose(T_CONTACT)),
    uToeT: t - (T_TOEOFF - 0.1), uToeP: l2w([0.9, 0, 0.2], pose(T_TOEOFF - 0.1)),
    uICamPos: ic, uICamTgt: it, uIFov: 62, uIRoll: iroll,
    uWaveS: waveS, uWaveA: waveA, uRebound: rebound,
    uFocusI: 3.2, uApI: 9,
    uIris: iris, uMode: mode, uFlash: flash,
    zoomBlur: (t > 0.5 && t < 0.92 ? 0.10 * Math.sin(Math.PI * clamp((t - 0.5) / 0.42, 0, 1)) : 0) +
              (t > 2.15 && t < 2.6 ? 0.12 * Math.sin(Math.PI * clamp((t - 2.15) / 0.45, 0, 1)) : 0),
    drops: dropsAt(t),
  };
}

module.exports = { frameParams, FPS, DUR, pose, divePointLocal };
