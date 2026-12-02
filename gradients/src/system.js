/* ==========================================================================
   GRADIENT STUDY — shared design-system module
   Runs in the browser (headless Chromium). Every strip file calls GS.define().
   Contains: grid + type system, seeded RNG / noise, OKLab ramps, gradient
   models, float field buffers, blur, tone-mapping and the spec-block layout.
   ========================================================================== */
(function (root) {
  'use strict';
  const GS = (root.GS = {});

  /* ---------- 1. Format + grid ------------------------------------------ */
  GS.W = 600;            // strip width
  GS.H = 3000;           // strip height (1:5)
  GS.FH = 2100;          // gradient field height = 70 % (spec block 900 px)
  GS.M = 40;             // outer margin
  GS.COLW = 36;          // 12 columns x 36 px
  GS.GUT = 8;            // 11 gutters x 8 px  -> 12*36 + 11*8 = 520 = 600 - 2*40
  GS.BASE = 8;           // baseline unit
  GS.col = (n) => GS.M + (n - 1) * (GS.COLW + GS.GUT);
  GS.colEnd = (n) => GS.col(n) + GS.COLW;
  GS.TOTAL = 20;

  /* ---------- 2. Fonts (loaded from the system font files) ---------------- */
  const FONT_FILES = [
    ['GS Inter', '/fonts/opentype/inter/Inter-Regular.otf', 400],
    ['GS Inter', '/fonts/opentype/inter/Inter-Medium.otf', 500],
    ['GS Inter', '/fonts/opentype/inter/Inter-SemiBold.otf', 600],
    ['GS Inter Display', '/fonts/opentype/inter/InterDisplay-Light.otf', 300],
    ['GS Inter Display', '/fonts/opentype/inter/InterDisplay-Regular.otf', 400],
    ['GS Inter Display', '/fonts/opentype/inter/InterDisplay-Medium.otf', 500],
    ['GS Inter Display', '/fonts/opentype/inter/InterDisplay-SemiBold.otf', 600],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-Thin.ttf', 100],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-ExtraLight.ttf', 200],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-Light.ttf', 300],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf', 400],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf', 500],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-SemiBold.ttf', 600],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf', 700],
    ['GS Mono', '/fonts/truetype/jetbrains-mono/JetBrainsMono-ExtraBold.ttf', 800],
  ];
  GS.loadFonts = async function () {
    await Promise.all(
      FONT_FILES.map(async ([fam, url, w]) => {
        const f = new FontFace(fam, `url(${url})`, { weight: String(w) });
        await f.load();
        document.fonts.add(f);
      })
    );
  };
  GS.FONT = { sans: 'GS Inter', display: 'GS Inter Display', mono: 'GS Mono' };

  /* ---------- 3. Math + deterministic randomness ------------------------- */
  const clamp = (v, a = 0, b = 1) => (v < a ? a : v > b ? b : v);
  const mix = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, x) => {
    const t = clamp((x - a) / (b - a));
    return t * t * (3 - 2 * t);
  };
  GS.clamp = clamp; GS.mix = mix; GS.smooth = smooth;
  GS.fract = (x) => x - Math.floor(x);

  // mulberry32
  GS.rng = function (seed) {
    let a = seed >>> 0;
    const r = () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    r.range = (lo, hi) => lo + (hi - lo) * r();
    r.int = (lo, hi) => Math.floor(lo + (hi - lo + 1) * r());
    r.pick = (arr) => arr[Math.floor(r() * arr.length)];
    r.gauss = () => {
      let u = 0, v = 0;
      while (u === 0) u = r();
      v = r();
      return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    };
    return r;
  };
  // integer hash -> uint32
  function ihash(x, y, s) {
    let h = Math.imul(x | 0, 0x27d4eb2d) ^ Math.imul(y | 0, 0x165667b1) ^ Math.imul(s | 0, 0x9e3779b1);
    h = Math.imul(h ^ (h >>> 15), 0x85ebca6b);
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
    return (h ^ (h >>> 16)) >>> 0;
  }
  GS.ihash = ihash;
  GS.hash = (x, y, s) => ihash(x, y, s) / 4294967296;

  /* ---------- 4. Seeded noise: gradient noise, fbm, ridged, worley ------- */
  GS.noise = function (seed) {
    const r = GS.rng(seed);
    const perm = new Uint16Array(256);
    for (let i = 0; i < 256; i++) perm[i] = i;
    for (let i = 255; i > 0; i--) {
      const j = Math.floor(r() * (i + 1));
      const t = perm[i]; perm[i] = perm[j]; perm[j] = t;
    }
    const p = new Uint16Array(512);
    for (let i = 0; i < 512; i++) p[i] = perm[i & 255];
    const gx = new Float32Array(256), gy = new Float32Array(256);
    for (let i = 0; i < 256; i++) {
      const a = r() * Math.PI * 2;
      gx[i] = Math.cos(a); gy[i] = Math.sin(a);
    }
    function n2(x, y) {
      const X = Math.floor(x), Y = Math.floor(y);
      const xf = x - X, yf = y - Y, xi = X & 255, yi = Y & 255;
      const u = xf * xf * xf * (xf * (xf * 6 - 15) + 10);
      const v = yf * yf * yf * (yf * (yf * 6 - 15) + 10);
      const a = p[p[xi] + yi], b = p[p[xi + 1] + yi], c = p[p[xi] + yi + 1], d = p[p[xi + 1] + yi + 1];
      const n00 = gx[a] * xf + gy[a] * yf;
      const n10 = gx[b] * (xf - 1) + gy[b] * yf;
      const n01 = gx[c] * xf + gy[c] * (yf - 1);
      const n11 = gx[d] * (xf - 1) + gy[d] * (yf - 1);
      const x1 = n00 + u * (n10 - n00), x2 = n01 + u * (n11 - n01);
      return (x1 + v * (x2 - x1)) * 1.41421356;
    }
    function n1(x) { return n2(x, 0.5); }
    function fbm(x, y, oct = 5, lac = 2.0, gain = 0.5) {
      let s = 0, a = 1, f = 1, nrm = 0;
      for (let i = 0; i < oct; i++) {
        s += a * n2(x * f + i * 17.31, y * f - i * 9.17);
        nrm += a; a *= gain; f *= lac;
      }
      return s / nrm;
    }
    function ridge(x, y, oct = 5, lac = 2.0, gain = 0.5) {
      let s = 0, a = 1, f = 1, nrm = 0, w = 1;
      for (let i = 0; i < oct; i++) {
        let n = 1 - Math.abs(n2(x * f + i * 31.7, y * f + i * 11.3));
        n *= n; n *= w; w = clamp(n * 1.6);
        s += a * n; nrm += a; a *= gain; f *= lac;
      }
      return s / nrm;
    }
    const W = { f1: 0, f2: 0, id: 0, px: 0, py: 0 };
    function worley(x, y, jit = 1) {
      const X = Math.floor(x), Y = Math.floor(y);
      let f1 = 1e9, f2 = 1e9, id = 0, fx = 0, fy = 0;
      for (let dy = -1; dy <= 1; dy++)
        for (let dx = -1; dx <= 1; dx++) {
          const cx = X + dx, cy = Y + dy;
          const h = ihash(cx, cy, seed);
          const px = cx + 0.5 + (((h & 0xffff) / 65536) - 0.5) * jit;
          const py = cy + 0.5 + (((h >>> 16) / 65536) - 0.5) * jit;
          const d = (px - x) * (px - x) + (py - y) * (py - y);
          if (d < f1) { f2 = f1; f1 = d; id = h; fx = px; fy = py; } else if (d < f2) f2 = d;
        }
      W.f1 = Math.sqrt(f1); W.f2 = Math.sqrt(f2); W.id = id; W.px = fx; W.py = fy;
      return W;
    }
    return { n1, n2, fbm, ridge, worley, W };
  };

  /* ---------- 5. Colour: sRGB <-> linear <-> OKLab, ramps ---------------- */
  const s2l = (c) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  const l2s = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055);
  GS.s2l = s2l; GS.l2s = l2s;
  GS.hexToRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  GS.rgbToHex = (r, g, b) =>
    '#' + [r, g, b].map((v) => Math.round(clamp(v, 0, 255)).toString(16).padStart(2, '0')).join('').toUpperCase();
  GS.hexToLin = (hex) => GS.hexToRgb(hex).map((v) => s2l(v / 255));
  function lin2oklab(r, g, b) {
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [
      0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ];
  }
  function oklab2lin(L, a, b) {
    const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
    const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
    const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    return [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ];
  }
  GS.lin2oklab = lin2oklab; GS.oklab2lin = oklab2lin;
  GS.luma = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;

  /* Ramp: the BASE gradient. Stops {hex,pos%} interpolated in OKLab, stored as
     a 4096-entry linear-light LUT and sampled with linear interpolation. */
  GS.Ramp = function (stops, n = 4096) {
    const labs = stops.map((s) => lin2oklab(...GS.hexToLin(s.hex)));
    const P = stops.map((s) => s.pos / 100);
    const lut = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const t = i / (n - 1);
      let c;
      if (t <= P[0]) c = labs[0];
      else if (t >= P[P.length - 1]) c = labs[labs.length - 1];
      else {
        let k = 0;
        while (k < P.length - 2 && t > P[k + 1]) k++;
        const u = (t - P[k]) / Math.max(1e-9, P[k + 1] - P[k]);
        c = [0, 1, 2].map((j) => labs[k][j] + (labs[k + 1][j] - labs[k][j]) * u);
      }
      const lin = oklab2lin(c[0], c[1], c[2]);
      lut[i * 3] = clamp(lin[0]); lut[i * 3 + 1] = clamp(lin[1]); lut[i * 3 + 2] = clamp(lin[2]);
    }
    const o = new Float32Array(3);
    const n1 = n - 1;
    return {
      lut, n,
      get(t) {
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        const f = t * n1, i = f | 0, j = i < n1 ? i + 1 : i, u = f - i;
        const a = i * 3, b = j * 3;
        o[0] = lut[a] + (lut[b] - lut[a]) * u;
        o[1] = lut[a + 1] + (lut[b + 1] - lut[a + 1]) * u;
        o[2] = lut[a + 2] + (lut[b + 2] - lut[a + 2]) * u;
        return o;
      },
      css(t) { // sRGB string for canvas drawing
        const c = this.get(t);
        return `rgb(${Math.round(l2s(c[0]) * 255)},${Math.round(l2s(c[1]) * 255)},${Math.round(l2s(c[2]) * 255)})`;
      },
    };
  };
  GS.linToCss = (r, g, b, a = 1) =>
    `rgba(${Math.round(l2s(clamp(r)) * 255)},${Math.round(l2s(clamp(g)) * 255)},${Math.round(l2s(clamp(b)) * 255)},${a})`;

  /* ---------- 6. Gradient models (CSS conventions) ----------------------- */
  GS.models = {
    // CSS linear-gradient: 0deg = to top, clockwise; gradient line length |w sin a| + |h cos a|
    linear(angleDeg, w, h) {
      const a = (angleDeg * Math.PI) / 180, dx = Math.sin(a), dy = -Math.cos(a);
      const L = Math.abs(w * dx) + Math.abs(h * dy);
      return (x, y) => ((x + 0.5 - w / 2) * dx + (y + 0.5 - h / 2) * dy) / L + 0.5;
    },
    radial(cx, cy, rx, ry = rx) {
      return (x, y) => Math.hypot((x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry);
    },
    conic(cx, cy, fromDeg) {
      return (x, y) => {
        let a = (Math.atan2(x + 0.5 - cx, -(y + 0.5 - cy)) * 180) / Math.PI - fromDeg;
        a = ((a % 360) + 360) % 360;
        return a / 360;
      };
    },
  };

  /* ---------- 7. Float field buffers ------------------------------------- */
  GS.Field = (w, h, ch = 3) => ({ w, h, ch, d: new Float32Array(w * h * ch) });
  GS.fillT = function (F, R, tf) {
    const { w, h, d } = F;
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const c = R.get(tf(x, y)), i = (y * w + x) * 3;
        d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2];
      }
  };
  // ACES filmic approximation (Narkowicz 2015)
  GS.aces = (x) => clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14));

  // separable blur: 3 box passes ~= gaussian(sigma). arr interleaved with ch channels.
  function boxesForGauss(sigma, n) {
    const wIdeal = Math.sqrt((12 * sigma * sigma) / n + 1);
    let wl = Math.floor(wIdeal); if (wl % 2 === 0) wl--;
    const wu = wl + 2;
    const mIdeal = (12 * sigma * sigma - n * wl * wl - 4 * n * wl - 3 * n) / (-4 * wl - 4);
    const m = Math.round(mIdeal);
    const sizes = [];
    for (let i = 0; i < n; i++) sizes.push(i < m ? wl : wu);
    return sizes;
  }
  function boxH(src, dst, w, h, ch, r) {
    const iarr = 1 / (r + r + 1);
    for (let y = 0; y < h; y++) {
      for (let c = 0; c < ch; c++) {
        const row = y * w;
        let acc = 0;
        for (let k = -r - 1; k < r; k++) acc += src[(row + clampI(k, w)) * ch + c];
        for (let x = 0; x < w; x++) {
          acc += src[(row + clampI(x + r, w)) * ch + c] - src[(row + clampI(x - r - 1, w)) * ch + c];
          dst[(row + x) * ch + c] = acc * iarr;
        }
      }
    }
  }
  function boxV(src, dst, w, h, ch, r) {
    const iarr = 1 / (r + r + 1);
    for (let x = 0; x < w; x++) {
      for (let c = 0; c < ch; c++) {
        let acc = 0;
        for (let k = -r - 1; k < r; k++) acc += src[(clampI(k, h) * w + x) * ch + c];
        for (let y = 0; y < h; y++) {
          acc += src[(clampI(y + r, h) * w + x) * ch + c] - src[(clampI(y - r - 1, h) * w + x) * ch + c];
          dst[(y * w + x) * ch + c] = acc * iarr;
        }
      }
    }
  }
  const clampI = (i, n) => (i < 0 ? 0 : i >= n ? n - 1 : i);
  GS.blur = function (arr, w, h, ch, sigma, sx = 1, sy = 1) {
    if (sigma <= 0) return arr;
    const tmp = new Float32Array(arr.length);
    const bh = boxesForGauss(sigma * sx, 3), bv = boxesForGauss(sigma * sy, 3);
    for (let i = 0; i < 3; i++) {
      if (sx > 0) { boxH(arr, tmp, w, h, ch, (bh[i] - 1) >> 1); arr.set(tmp); }
      if (sy > 0) { boxV(arr, tmp, w, h, ch, (bv[i] - 1) >> 1); arr.set(tmp); }
    }
    return arr;
  };
  // exact small-kernel gaussian (for sub-pixel softening, e.g. 0.45 px)
  GS.blurSmall = function (arr, w, h, ch, sigma) {
    const r = Math.max(1, Math.ceil(sigma * 3));
    const k = [];
    let s = 0;
    for (let i = -r; i <= r; i++) { const v = Math.exp(-(i * i) / (2 * sigma * sigma)); k.push(v); s += v; }
    for (let i = 0; i < k.length; i++) k[i] /= s;
    const tmp = new Float32Array(arr.length);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < ch; c++) {
      let a = 0;
      for (let i = -r; i <= r; i++) a += k[i + r] * arr[(y * w + clampI(x + i, w)) * ch + c];
      tmp[(y * w + x) * ch + c] = a;
    }
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < ch; c++) {
      let a = 0;
      for (let i = -r; i <= r; i++) a += k[i + r] * tmp[(clampI(y + i, h) * w + x) * ch + c];
      arr[(y * w + x) * ch + c] = a;
    }
    return arr;
  };

  // offscreen canvas helpers (for vector drawing that is then post-processed)
  GS.canvas = function (w, h) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    return { c, ctx: c.getContext('2d', { willReadFrequently: true }) };
  };
  // read canvas -> linear float rgb (+ optional alpha array)
  GS.readLinear = function (ctx, w, h) {
    const p = ctx.getImageData(0, 0, w, h).data;
    const out = new Float32Array(w * h * 3), a = new Float32Array(w * h);
    const L = new Float32Array(256);
    for (let i = 0; i < 256; i++) L[i] = s2l(i / 255);
    for (let i = 0, j = 0; i < w * h; i++, j += 4) {
      out[i * 3] = L[p[j]]; out[i * 3 + 1] = L[p[j + 1]]; out[i * 3 + 2] = L[p[j + 2]]; a[i] = p[j + 3] / 255;
    }
    return { rgb: out, a };
  };

  /* Commit a linear float field to the canvas: linear -> sRGB with TPDF dither
     (+-1 LSB triangular) so smooth gradients never band in 8 bit. */
  GS.commit = function (ctx, F, x0 = 0, y0 = 0, seed = 7) {
    const { w, h, d } = F;
    const img = ctx.createImageData(w, h), p = img.data;
    const N = 65536, T = new Float32Array(N + 1);
    for (let i = 0; i <= N; i++) T[i] = l2s(i / N) * 255;
    for (let i = 0, n = w * h; i < n; i++) {
      for (let c = 0; c < 3; c++) {
        let v = d[i * 3 + c];
        v = v <= 0 ? 0 : v >= 1 ? 1 : v;
        const f = v * N, k = f | 0;
        const s = T[k] + (T[k < N ? k + 1 : k] - T[k]) * (f - k);
        const h1 = ihash(i, c, seed), h2 = ihash(i, c + 3, seed ^ 0x5bd1e995);
        const dith = (h1 / 4294967296 + h2 / 4294967296 - 1);
        p[i * 4 + c] = clamp(Math.round(s + dith), 0, 255);
      }
      p[i * 4 + 3] = 255;
    }
    ctx.putImageData(img, x0, y0);
  };

  /* ---------- 8. Typography helpers ------------------------------------- */
  // Draws text with optical (ink-edge) alignment. track in em. Returns ink width.
  GS.text = function (ctx, s, x, y, o) {
    const fam = o.fam || GS.FONT.sans;
    ctx.font = `${o.w || 400} ${o.size}px "${fam}"`;
    const trackPx = (o.track || 0) * o.size;
    ctx.letterSpacing = trackPx.toFixed(3) + 'px';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'alphabetic';
    const m = ctx.measureText(s);
    let ox;
    if (o.align === 'right') ox = x - m.actualBoundingBoxRight; // ink right edge on x
    else if (o.align === 'center') ox = x - (m.width - trackPx) / 2;
    else ox = x + m.actualBoundingBoxLeft; // ink left edge on x
    ctx.fillStyle = o.color;
    ctx.fillText(s, ox, y);
    ctx.letterSpacing = '0px';
    return { inkW: m.actualBoundingBoxLeft + m.actualBoundingBoxRight, adv: m.width - trackPx };
  };
  GS.measure = function (ctx, s, o) {
    ctx.font = `${o.w || 400} ${o.size}px "${o.fam || GS.FONT.sans}"`;
    ctx.letterSpacing = ((o.track || 0) * o.size).toFixed(3) + 'px';
    const m = ctx.measureText(s);
    ctx.letterSpacing = '0px';
    return m.actualBoundingBoxLeft + m.actualBoundingBoxRight;
  };
  const rgba = (hex, a) => {
    const [r, g, b] = GS.hexToRgb(hex);
    return `rgba(${r},${g},${b},${a})`;
  };
  GS.rgba = rgba;

  /* Type scale (px) — identical on every strip. Scaled ~1.5x from the first
     edition so data reads at 100 %: mono data 16, labels 13, mood 20, name 56. */
  const TS = {
    name: { fam: GS.FONT.display, w: 600, size: 56, track: -0.026 },
    index: { fam: GS.FONT.display, w: 300, size: 56, track: -0.02 },
    desc: { fam: GS.FONT.sans, w: 400, size: 20, track: -0.006 },
    label: { fam: GS.FONT.sans, w: 600, size: 13, track: 0.06 },
    data: { fam: GS.FONT.mono, w: 400, size: 16, track: 0 },
    dataStrong: { fam: GS.FONT.mono, w: 600, size: 16, track: 0 },
    body: { fam: GS.FONT.sans, w: 500, size: 16, track: -0.004 },
  };
  GS.TS = TS;

  /* Wrap text into at most `max` lines of width `maxW`. Breaks preferentially at
     " · " separators (a line never starts with "·"), then at spaces. Throws if the
     text cannot fit — the layout never clips or shrinks type. */
  GS.wrap = function (ctx, text, st, maxW, max, what) {
    const segs = text.split(' · ');
    const lines = [];
    let cur = '';
    const fits = (t) => GS.measure(ctx, t, st) <= maxW;
    for (const seg of segs) {
      const cand = cur ? cur + ' · ' + seg : seg;
      if (fits(cand)) { cur = cand; continue; }
      if (cur) { lines.push(cur); cur = ''; }
      if (fits(seg)) { cur = seg; continue; }
      for (const word of seg.split(' ')) {
        const c2 = cur ? cur + ' ' + word : word;
        if (fits(c2)) cur = c2; else { if (cur) lines.push(cur); cur = word; }
      }
    }
    if (cur) lines.push(cur);
    if (lines.length > max) throw new Error(`${what}: needs ${lines.length} lines (max ${max}): ${text}`);
    return lines;
  };
  // balanced two-line break for the display name
  GS.splitName = function (ctx, name) {
    const words = name.split(' ');
    if (words.length < 2) return [name];
    let best = null;
    for (let i = 1; i < words.length; i++) {
      const a = words.slice(0, i).join(' '), b = words.slice(i).join(' ');
      const m = Math.max(GS.measure(ctx, a, TS.name), GS.measure(ctx, b, TS.name));
      if (!best || m < best.m) best = { m, l: [a, b] };
    }
    return best.l;
  };

  /* ---------- 9. Spec block ---------------------------------------------- */
  /* Block = 600 x 900 px under a 600 x 2100 field. Baseline unit 12 px (the
     original 8 px unit x1.5, matching the type scale); every baseline and rule
     below is a multiple of 12 px from the top of the block. */
  const Y = {
    topRule: 36,
    meta: 72,
    name: [144, 204],
    desc: [240, 264],
    rule1: 288,
    ramp: 324,
    head: 360,
    row0: 384, rowStep: 24, rows: 7,
    rule2: 552,
    spec: {
      TYPE: [576], MODEL: [600, 624], TEXTURE: [648, 672], SCALE: [696, 720],
      STRENGTH: [744], BLEND: [768], SEED: [792],
    },
    rule3: 816,
    foot: 852,
  };
  GS.LAYOUT = Y;
  const pad3 = (n) => String(n).padStart(3, ' ');

  GS.drawSpec = function (ctx, S, R) {
    const y0 = GS.FH, th = S.theme, ink = th.ink;
    const C1 = GS.col(1), C2 = GS.col(2), C3 = GS.col(3), C5 = GS.col(6);
    const RIGHT = GS.W - GS.M;
    const mute = rgba(ink, th.mute || 0.58), full = rgba(ink, 1), soft = rgba(ink, 0.82);
    const hair = rgba(ink, th.hair || 0.26);
    const fail = (m) => { throw new Error(`[${S.name}] ${m}`); };
    ctx.fillStyle = th.paper;
    ctx.fillRect(0, y0, GS.W, GS.H - y0);
    const rule = (yy, wgt, col) => { ctx.fillStyle = col; ctx.fillRect(GS.M, y0 + yy, GS.W - 2 * GS.M, wgt); };
    rule(Y.topRule, 2, full);

    // meta row: family (left) — moment (right); must not meet
    const famW = GS.measure(ctx, S.family.toUpperCase(), TS.label);
    const momW = GS.measure(ctx, S.moment, TS.data);
    if (C1 + famW + 24 > RIGHT - momW) fail(`meta row collides (${famW} + ${momW})`);
    GS.text(ctx, S.family.toUpperCase(), C1, y0 + Y.meta, { ...TS.label, color: mute });
    GS.text(ctx, S.moment, RIGHT, y0 + Y.meta, { ...TS.data, color: mute, align: 'right' });

    // index + name (hanging indent on column 3), name set on two balanced lines
    const idx = String(S.index).padStart(2, '0');
    GS.text(ctx, idx, C1, y0 + Y.name[0], { ...TS.index, color: mute });
    const nl = GS.splitName(ctx, S.name);
    nl.forEach((ln, i) => {
      if (GS.measure(ctx, ln, TS.name) > RIGHT - C3) fail(`name line too wide: ${ln}`);
      GS.text(ctx, ln, C3, y0 + Y.name[i], { ...TS.name, color: full });
    });
    GS.wrap(ctx, S.desc, TS.desc, RIGHT - C3, 2, 'desc').forEach((ln, i) =>
      GS.text(ctx, ln, C3, y0 + Y.desc[i], { ...TS.desc, color: soft }));

    rule(Y.rule1, 1, hair);

    // base ramp: exact, untextured, with stop ticks
    const ry = y0 + Y.ramp;
    GS.text(ctx, 'BASE', C1, ry, { ...TS.label, color: mute });
    const barX = C3, barW = RIGHT - C3, barH = 12, barY = ry - barH;
    const dpr = ctx.getTransform().a;
    const cols = Math.round(barW * dpr), rows2 = Math.round(barH * dpr);
    for (let i = 0; i < cols; i++) {
      const u = i / (cols - 1);
      if (S.rampBar2D) {
        for (let j = 0; j < rows2; j++) {
          ctx.fillStyle = S.rampBar2D(GS, u, j / (rows2 - 1));
          ctx.fillRect(barX + i / dpr, barY + j / dpr, 1 / dpr, 1 / dpr);
        }
      } else {
        ctx.fillStyle = R.css(u);
        ctx.fillRect(barX + i / dpr, barY, 1 / dpr, barH);
      }
    }
    ctx.strokeStyle = hair; ctx.lineWidth = 1;
    ctx.strokeRect(barX + 0.5, barY - 0.5, barW - 1, barH + 1);
    ctx.fillStyle = full;
    for (const st of S.stops) {
      const p = st.tick !== undefined ? st.tick : st.pos / 100;
      const mx = barX + 0.5 + p * (barW - 2);
      ctx.fillRect(Math.round(mx - 0.5), barY + barH + 2, 1, 6);
    }

    // stop table
    const hy = y0 + Y.head;
    GS.text(ctx, 'STOP', C1, hy, { ...TS.label, color: mute });
    GS.text(ctx, 'HEX', C3, hy, { ...TS.label, color: mute });
    GS.text(ctx, 'RGB', C5, hy, { ...TS.label, color: mute });
    GS.text(ctx, 'POS', RIGHT, hy, { ...TS.label, color: mute, align: 'right' });
    if (S.stops.length > Y.rows) fail('too many stops');
    S.stops.forEach((st, k) => {
      const by = y0 + Y.row0 + k * Y.rowStep;
      const [r, g, b] = GS.hexToRgb(st.hex);
      ctx.fillStyle = st.hex;
      ctx.fillRect(C1, by - 13, GS.COLW, 14);
      ctx.strokeStyle = hair; ctx.lineWidth = 1;
      ctx.strokeRect(C1 + 0.5, by - 12.5, GS.COLW - 1, 13);
      GS.text(ctx, String(k + 1).padStart(2, '0'), C2, by, { ...TS.data, color: mute });
      GS.text(ctx, st.hex.toUpperCase(), C3, by, { ...TS.dataStrong, color: full });
      const rgbTxt = `${pad3(r)} ${pad3(g)} ${pad3(b)}`;
      GS.text(ctx, rgbTxt, C5, by, { ...TS.data, color: soft });
      const posTxt = st.posLabel || `${st.pos.toFixed(1)}%`;
      if (C5 + GS.measure(ctx, rgbTxt, TS.data) + 16 > RIGHT - GS.measure(ctx, posTxt, TS.data)) fail('table row collides');
      GS.text(ctx, posTxt, RIGHT, by, { ...TS.data, color: soft, align: 'right' });
    });

    rule(Y.rule2, 1, hair);

    // spec rows: fixed slots, identical on every strip
    const vals = {
      TYPE: [S.model.label, 'mono'], MODEL: [S.model.geometry, 'mono'], TEXTURE: [S.texture.technique, 'body'],
      SCALE: [S.texture.scale, 'mono'], STRENGTH: [S.texture.strength, 'mono'], BLEND: [S.texture.blend, 'mono'],
      SEED: ['0x' + S.texture.seed.toString(16).toUpperCase().padStart(8, '0'), 'mono'],
    };
    for (const lab of Object.keys(Y.spec)) {
      const slots = Y.spec[lab];
      const [val, kind] = vals[lab];
      const labW = GS.measure(ctx, lab, TS.label);
      if (C1 + labW > C3 - 10) fail(`label too wide: ${lab} ${labW}`);
      GS.text(ctx, lab, C1, y0 + slots[0], { ...TS.label, color: mute });
      const st = kind === 'mono' ? { ...TS.data, color: full } : { ...TS.body, color: full };
      GS.wrap(ctx, val, st, RIGHT - C3, slots.length, `${S.name} ${lab}`).forEach((ln, i) =>
        GS.text(ctx, ln, C3, y0 + slots[i], st));
    }

    rule(Y.rule3, 1, hair);
    const fl = `GRADIENT STUDY — ${idx}/${GS.TOTAL}`, fr = 'BASE STOPS EXACT · OKLAB';
    if (C1 + GS.measure(ctx, fl, TS.label) + 24 > RIGHT - GS.measure(ctx, fr, TS.label)) fail('footer collides');
    GS.text(ctx, fl, C1, y0 + Y.foot, { ...TS.label, color: full });
    GS.text(ctx, fr, RIGHT, y0 + Y.foot, { ...TS.label, color: mute, align: 'right' });
  };

  /* ---------- 10. Strip registry + runner -------------------------------- */
  GS.strips = [];
  GS.define = (S) => GS.strips.push(S);

  GS.cssFor = function (S) {
    const st = S.stops.map((s) => `${s.hex.toUpperCase()} ${+s.pos.toFixed(2)}%`).join(', ');
    const m = S.model;
    if (m.css) return m.css(st);
    if (m.kind === 'linear') return `linear-gradient(in oklab ${m.angle}deg, ${st})`;
    if (m.kind === 'radial') return `radial-gradient(in oklab ${m.cssShape} at ${m.cx}% ${m.cy}%, ${st})`;
    if (m.kind === 'conic') return `conic-gradient(in oklab from ${m.from}deg at ${m.cx}% ${m.cy}%, ${st})`;
    return '';
  };
  GS.meta = function (S) {
    return {
      index: S.index, slug: S.slug, name: S.name, description: S.desc, family: S.family, moment: S.moment,
      gradient: {
        type: S.model.kind, label: S.model.label, angle: S.model.angle ?? null, geometry: S.model.geometry,
        interpolation: 'oklab',
        note: 'Base gradient. Stops are exactly those used to draw the field before texture.',
        stops: S.stops.map((s) => {
          const [r, g, b] = GS.hexToRgb(s.hex);
          return { hex: s.hex.toUpperCase(), rgb: [r, g, b], pos: s.posLabel || s.pos, ...(s.xy ? { xy: s.xy } : {}) };
        }),
      },
      texture: { ...S.texture, seed: '0x' + S.texture.seed.toString(16).toUpperCase().padStart(8, '0'),
        technique: Array.isArray(S.texture.technique) ? S.texture.technique.join(' ') : S.texture.technique },
      css: GS.cssFor(S),
    };
  };

  /* Render one strip. The field is computed once on its native 600 x 2100 pixel
     grid (all texture scales are specified on that grid). Output canvases:
       scale 1 -> 600 x 3000;  scale = devicePixelRatio (2) -> 1200 x 6000.
     At 2x the spec block (type, rules, swatches, ramp) is drawn natively as
     vector at 2x; the field raster is enlarged — nearest-neighbour for strips on
     a hard pixel grid (S.crisp), high-quality smoothing otherwise. */
  GS.run = async function (scales = [1]) {
    const S = GS.strips[0];
    const R = GS.Ramp(S.stops);
    const F = GS.Field(GS.W, GS.FH);
    const t0 = performance.now();
    await S.render(F, R, GS);
    const ms = Math.round(performance.now() - t0);
    const field = GS.canvas(GS.W, GS.FH);
    GS.commit(field.ctx, F, 0, 0, S.texture.seed);
    const out = {};
    for (const sc of scales) {
      const { c, ctx } = GS.canvas(GS.W * sc, GS.H * sc);
      ctx.imageSmoothingEnabled = sc !== 1 && !S.crisp;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(field.c, 0, 0, GS.W * sc, GS.FH * sc);
      ctx.setTransform(sc, 0, 0, sc, 0, 0);
      GS.drawSpec(ctx, S, R);
      out[sc] = c.toDataURL('image/png');
    }
    return { png: out, ms, meta: GS.meta(S) };
  };
  // layout check only (no field render): returns null or the error message
  GS.checkSpec = function () {
    const S = GS.strips[0];
    try { const { ctx } = GS.canvas(GS.W, GS.H); GS.drawSpec(ctx, S, GS.Ramp(S.stops)); return null; }
    catch (e) { return e.message; }
  };
})(window);
