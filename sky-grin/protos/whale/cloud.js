// Cloud-mass renderer: cumulus lobes (circles) + optional core polygons, drawn in the
// style-test cumulus language: flat shade, cream lobe offset toward the light, thin
// violet-grey ink on the union silhouette and on light-facing internal lobe tops.
'use strict';

const Cloud = (() => {
  const { S, rnd, srnd, noise1 } = E;
  const TAU = Math.PI * 2;
  const L = [-0.55, -0.83]; // toward the light (up-left)

  const rAt = (c, a) => c.r * (1 + 0.04 * noise1(a * 2.2 + c.s * 50, 77) + 0.015 * Math.sin(a * 5 + c.s * 20) + (c.flat ?? 0.05) * Math.cos(2 * (a - (c.rot || 0))) - 0.025 * Math.max(0, Math.sin(a)));
  function circPoly(c) {
    const n = Math.max(14, Math.min(220, Math.round(c.r * TAU / 6)));
    const out = [];
    for (let i = 0; i < n; i++) {
      const a = i / n * TAU, rr = rAt(c, a);
      out.push([c.x + Math.cos(a) * rr, c.y + Math.sin(a) * rr]);
    }
    return out;
  }
  const inC = (c, x, y, eps = 0) => {
    const dx = x - c.x, dy = y - c.y;
    if (Math.abs(dx) > c.r * 1.2 + eps + 2 || Math.abs(dy) > c.r * 1.2 + eps + 2) return false;
    return Math.hypot(dx, dy) < rAt(c, Math.atan2(dy, dx)) - eps;
  };
  function bbox(P) {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const p of P) { if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; }
    return [x0, y0, x1, y1];
  }
  function inP(P, bb, x, y) {
    if (x < bb[0] || x > bb[2] || y < bb[1] || y > bb[3]) return false;
    let c = false;
    for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      const a = P[i], b = P[j];
      if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) c = !c;
    }
    return c;
  }
  // distance-tolerant point-in-poly: inside if p moved by eps along the 4 axes is still inside
  function inPe(P, bb, x, y, eps) {
    if (!inP(P, bb, x, y)) return false;
    if (eps <= 0) return true;
    return inP(P, bb, x + eps, y) && inP(P, bb, x - eps, y) && inP(P, bb, x, y + eps) && inP(P, bb, x, y - eps);
  }

  function strokeArc(c, a0, a1, o) {
    const pts = [];
    const n = Math.max(3, Math.ceil((a1 - a0) * c.r / 4));
    for (let i = 0; i <= n; i++) {
      const a = a0 + (a1 - a0) * i / n, rr = rAt(c, a);
      pts.push([c.x + Math.cos(a) * rr, c.y + Math.sin(a) * rr]);
    }
    E.brushPoly(pts, Object.assign({ press: 0.25 }, o, { side: o.side ? -1 : 0 }));
  }
  function runs(c, pred, o) {
    const n = Math.max(32, Math.min(400, Math.round(c.r * TAU / 4)));
    const ok = [];
    for (let i = 0; i < n; i++) ok.push(pred(i / n * TAU));
    if (ok.every(Boolean)) { strokeArc(c, 0, TAU + 0.3, o); return; }
    const start = ok.findIndex((v) => !v);
    if (start < 0) return;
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
  // runs along a closed dense polygon where pred(point) holds
  function polyRuns(P, pred, o) {
    const n = P.length, ok = P.map((p) => pred(p[0], p[1]));
    const outward = E.signedArea(P) > 0 ? -1 : 1;
    if (ok.every(Boolean)) { E.outline(P, Object.assign({ side: outward }, o)); return; }
    const start = ok.findIndex((v) => !v);
    if (start < 0) return;
    for (let k = 1; k <= n; k++) {
      const i = (start + k) % n;
      if (ok[i] && !ok[(i - 1 + n) % n]) {
        const seg = [];
        let j = i;
        while (ok[j % n] && seg.length < n) { seg.push(P[j % n]); j++; }
        seg.push(P[j % n]);
        let len = 0;
        for (let q = 1; q < seg.length; q++) len += Math.hypot(seg[q][0] - seg[q - 1][0], seg[q][1] - seg[q - 1][1]);
        if (len >= (o.minLen ?? 8)) {
          // split long runs into a few hand strokes
          const pieces = Math.max(1, Math.round(len / 420));
          const per = Math.ceil(seg.length / pieces);
          for (let q = 0; q < pieces; q++) {
            const sub = seg.slice(Math.max(0, q * per - 2), Math.min(seg.length, (q + 1) * per + 2));
            if (sub.length > 1) E.brushPoly(sub, Object.assign({ side: outward, t0: 14, t1: 14, min: 0.15 }, o));
          }
        }
      }
    }
  }

  // densify a polyline/polygon so inside tests along it are smooth
  function dense(P, step = 5, closed = true) {
    const out = [];
    const n = P.length;
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const a = P[i], b = P[(i + 1) % n];
      const k = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / step));
      for (let j = 0; j < k; j++) out.push([a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k]);
    }
    if (!closed) out.push(P[n - 1]);
    return out;
  }

  /*
   mass(items, o)
   items: lobes {x,y,r,d,ink,s,k(cream offset 0..1),flat,rot, nofill}
   o: cream, shade, ink, lw, core:[dense polys], coreFill(fn inside clip), coreD (depth of cores, default -inf),
      inkCore (bool), inkW, up (vector for "internal arc" side), jit (boil px), mis
  */
  function mass(items, o) {
    const id0 = S.sid;
    const jit = o.jit ?? 1.2;
    const cs = items.map((c, i) => ({
      ...c,
      x: c.x + srnd(S.draw, id0, i, 1) * jit,
      y: c.y + srnd(S.draw, id0, i, 2) * jit,
      r: Math.max(1, c.r + srnd(S.draw, id0, i, 3) * jit * 0.7),
      s: c.s ?? rnd(id0, i, 4),
    }));
    S.sid += cs.length + 7;
    const order = cs.map((c, i) => i).sort((a, b) => cs[a].d - cs[b].d);
    const cores = o.core || [];
    const cbb = cores.map(bbox);

    // fills
    for (const P of cores) E.fill(P, o.shade, o.mis ?? true);
    if (cores.length && o.coreFill) E.clipTo(cores, o.coreFill, o.mis ?? true);
    for (const i of order) {
      const c = cs[i];
      if (c.nofill) continue;
      const P = circPoly(c);
      const k = c.k ?? 0.3;
      E.fill(P, c.shade || o.shade, o.mis ?? true);
      if (k < 1.5) {
        const lx = o.L ? o.L[0] : L[0], ly = o.L ? o.L[1] : L[1];
        const sh = { x: c.x + lx * c.r * k, y: c.y + ly * c.r * k, r: c.r * (1 - 0.08 * k), s: c.s + 0.3, flat: c.flat, rot: c.rot };
        E.clipTo(P, () => E.fill(circPoly(sh), c.cream || o.cream, false), o.mis ?? true);
      }
      if (c.after) c.after(c, P);
    }
    if (o.beforeInk) o.beforeInk(cs, cs.map(circPoly));
    if (o.ink === false) return cs;

    // neighbour lists for speed
    const nb = cs.map((c, i) => {
      const out = [];
      for (let j = 0; j < cs.length; j++) if (j !== i) {
        const q = cs[j];
        if (Math.abs(q.x - c.x) < (q.r + c.r) * 1.25 + 4 && Math.abs(q.y - c.y) < (q.r + c.r) * 1.25 + 4) out.push(j);
      }
      return out;
    });
    const coreNear = cs.map((c) => cbb.map((b, k) => c.x + c.r > b[0] && c.x - c.r < b[2] && c.y + c.r > b[1] && c.y - c.r < b[3] ? k : -1).filter((k) => k >= 0));
    const rank = []; order.forEach((i, r) => (rank[i] = r));
    const lw = o.lw ?? 3;
    const up = o.up || [0, -1];

    // internal arcs (light-facing tops of front lobes over back mass)
    if (o.internal !== false) for (const i of order) {
      const c = cs[i];
      if (!c.ink) continue;
      const fronts = nb[i].filter((j) => rank[j] > rank[i]).map((j) => cs[j]);
      const backs = nb[i].filter((j) => rank[j] < rank[i]).map((j) => cs[j]);
      const cn = coreNear[i];
      runs(c, (a) => {
        const ca = Math.cos(a), sa = Math.sin(a);
        if (ca * up[0] + sa * up[1] < (o.upMin ?? -0.15)) return false;
        const rr = rAt(c, a), x = c.x + ca * rr, y = c.y + sa * rr;
        if (fronts.some((f) => inC(f, x, y, -1))) return false;
        if (backs.some((b) => inC(b, x, y, 3))) return true;
        return cn.some((k) => inPe(cores[k], cbb[k], x, y, 3));
      }, { w: (c.lw ?? lw) * 0.8, color: c.inkC || o.ink, t0: 22, t1: 22, min: 0.05, minLen: 22 });
    }
    // lobe silhouettes
    for (let i = 0; i < cs.length; i++) {
      const c = cs[i];
      if (c.noSil) continue;
      const others = nb[i].map((j) => cs[j]);
      const cn = coreNear[i];
      runs(c, (a) => {
        const rr = rAt(c, a), x = c.x + Math.cos(a) * rr, y = c.y + Math.sin(a) * rr;
        if (o.clipY !== undefined && y > o.clipY) return false;
        if (others.some((f) => inC(f, x, y, -0.5))) return false;
        return !cn.some((k) => inP(cores[k], cbb[k], x, y));
      }, { w: c.lw ?? lw, color: c.inkC || o.ink, t0: 10, t1: 10, min: 0.2, hook: 0.08, side: 1, shade: 0.9, minLen: 6 });
    }
    // core silhouettes
    if (o.inkCore !== false) cores.forEach((P, k) => {
      polyRuns(P, (x, y) => {
        if (o.clipY !== undefined && y > o.clipY) return false;
        for (const c of cs) if (inC(c, x, y, -0.5)) return false;
        for (let q = 0; q < cores.length; q++) if (q !== k && inP(cores[q], cbb[q], x, y)) return false;
        return true;
      }, { w: o.coreLw ?? lw, color: o.ink, shade: 0.9 });
    });
    return cs;
  }

  // paint fn() into an offscreen layer and return it
  const layers = {};
  function layer(name, W, H) {
    if (!layers[name]) { const c = document.createElement('canvas'); c.width = W; c.height = H; layers[name] = c; }
    const c = layers[name], x = c.getContext('2d');
    x.setTransform(1, 0, 0, 1, 0, 0); x.globalCompositeOperation = 'source-over'; x.globalAlpha = 1;
    x.clearRect(0, 0, c.width, c.height);
    return [c, x];
  }
  // light-facing rim band of a union of polygons, painted in colour
  function rim(polys, color, g, W, H, clipPolys) {
    const [m, mx] = layer('rimA', W, H);
    mx.fillStyle = '#fff';
    mx.beginPath(); for (const P of polys) E.pathOf(P, mx); mx.fill();
    const [m2, m2x] = layer('rimB', W, H);
    m2x.drawImage(m, 0, 0);
    m2x.globalCompositeOperation = 'destination-out';
    m2x.drawImage(m, -L[0] * g, -L[1] * g);
    m2x.globalCompositeOperation = 'source-in';
    m2x.fillStyle = color; m2x.fillRect(0, 0, W, H);
    const ctx = S.ctx;
    ctx.save();
    if (clipPolys) { ctx.beginPath(); for (const P of clipPolys) E.pathOf(P); ctx.clip(); }
    ctx.drawImage(m2, 0, 0);
    ctx.restore();
  }

  return { mass, circPoly, rAt, inC, inP, bbox, dense, runs, polyRuns, strokeArc, rim, layer, L };
})();
