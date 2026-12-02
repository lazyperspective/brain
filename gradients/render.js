#!/usr/bin/env node
/* Gradient Study renderer.
   node render.js            render all strips, then assemble overview/json/css
   node render.js 3 7 12     render only these indices (then assemble)
   node render.js --assemble only rebuild overview.png, palettes.json, palettes.css
   node render.js --check    only lay out every spec block and report collisions/overflow
   Each strip is rendered in headless Chromium (Playwright): out/NN_slug.png is a
   600x3000 canvas in a deviceScaleFactor-1 page, out/2x/NN_slug.png a 1200x6000
   canvas in a deviceScaleFactor-2 page; both written from canvas.toDataURL. */
const path = require('path');
const fs = require('fs');
let chromium;
try { ({ chromium } = require('playwright')); }
catch { ({ chromium } = require(path.join(require('child_process').execSync('npm root -g').toString().trim(), 'playwright'))); }

const ROOT = __dirname;
const SRC = path.join(ROOT, 'src');
const OUT = path.join(ROOT, 'out');
const ORIGIN = 'http://gradient-study.local';
fs.mkdirSync(OUT, { recursive: true });

const stripFiles = fs.readdirSync(path.join(SRC, 'strips')).filter((f) => /^\d\d_.*\.js$/.test(f)).sort();
const args = process.argv.slice(2);
const assembleOnly = args.includes('--assemble');
const checkOnly = args.includes('--check');
const wanted = args.filter((a) => /^\d+$/.test(a)).map(Number);
const todo = assembleOnly || checkOnly ? [] : stripFiles.filter((f) => !wanted.length || wanted.includes(parseInt(f, 10)));

async function route(page) {
  await page.route(ORIGIN + '/**', (r) => {
    const u = new URL(r.request().url());
    const p = decodeURIComponent(u.pathname);
    if (p === '/' || p === '/index.html') {
      const strip = u.searchParams.get('strip');
      const scripts = ['/src/system.js'].concat(strip ? [`/src/strips/${strip}`] : []);
      const html = `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#888">` +
        scripts.map((s) => `<script src="${s}"></script>`).join('') + `</body>`;
      return r.fulfill({ body: html, contentType: 'text/html' });
    }
    let file, type = 'application/octet-stream';
    if (p.startsWith('/fonts/')) { file = path.join('/usr/share/fonts', p.slice(7)); type = p.endsWith('.ttf') ? 'font/ttf' : 'font/otf'; }
    else if (p.startsWith('/src/')) { file = path.join(SRC, p.slice(5)); type = 'text/javascript'; }
    else if (p.startsWith('/out/')) { file = path.join(OUT, p.slice(5)); type = 'image/png'; }
    if (!file || !fs.existsSync(file)) return r.fulfill({ status: 404, body: 'nf' });
    return r.fulfill({ body: fs.readFileSync(file), contentType: type });
  });
}

async function renderStrip(browser, f) {
  // 1x in a deviceScaleFactor-1 page, 2x in a deviceScaleFactor-2 page (canvas sized by devicePixelRatio)
  for (const dpr of [1, 2]) {
    const page = await browser.newPage({ viewport: { width: 600, height: 800 }, deviceScaleFactor: dpr });
    page.on('console', (m) => console.log(`  [${f}]`, m.text()));
    page.on('pageerror', (e) => console.error(`  [${f}] pageerror`, e.message));
    await route(page);
    await page.goto(`${ORIGIN}/?strip=${encodeURIComponent(f)}`);
    const res = await page.evaluate(async () => { await GS.loadFonts(); return GS.run([window.devicePixelRatio]); });
    const key = Object.keys(res.png)[0];
    if (Number(key) !== dpr) throw new Error(`devicePixelRatio ${key} != ${dpr}`);
    const buf = Buffer.from(res.png[key].split(',')[1], 'base64');
    const name = `${String(res.meta.index).padStart(2, '0')}_${res.meta.slug}.png`;
    const dir = dpr === 1 ? OUT : path.join(OUT, '2x');
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, name), buf);
    console.log(`rendered ${dpr}x ${name}  ${res.ms} ms`);
    await page.close();
  }
}

async function checkAll(browser) {
  let bad = 0;
  for (const f of stripFiles) {
    const page = await browser.newPage();
    await route(page);
    await page.goto(`${ORIGIN}/?strip=${encodeURIComponent(f)}`);
    const err = await page.evaluate(async () => { await GS.loadFonts(); return GS.checkSpec(); });
    if (err) { bad++; console.log('FAIL', f, err); }
    await page.close();
  }
  console.log(bad ? `${bad} layout failures` : 'all spec blocks fit');
}

async function collectMeta(browser) {
  const metas = [];
  for (const f of stripFiles) {
    const page = await browser.newPage();
    await route(page);
    await page.goto(`${ORIGIN}/?strip=${encodeURIComponent(f)}`);
    metas.push(await page.evaluate(() => GS.meta(GS.strips[0])));
    await page.close();
  }
  return metas;
}

async function assemble(browser) {
  const metas = await collectMeta(browser);
  // palettes.json
  fs.writeFileSync(path.join(OUT, 'palettes.json'), JSON.stringify({
    collection: 'Gradient Study', count: metas.length,
    notes: [
      'Stops describe the BASE gradient exactly as drawn before texture; textures modulate it.',
      'Interpolation is OKLab. Linear/conic angles use CSS conventions (0deg = to top, clockwise).',
      'Field = top 600x2100 px of each 600x3000 strip; spec block = bottom 900 px. 2x exports in out/2x (1200x6000).',
    ],
    strips: metas.map(({ css, ...m }) => ({ ...m, file: `${String(m.index).padStart(2, '0')}_${m.slug}.png` })),
  }, null, 2));
  // palettes.css
  let css = `/* Gradient Study — CSS approximations of each strip's BASE gradient.\n` +
    ` * APPROXIMATION ONLY: the strips are rendered per pixel with procedural textures;\n` +
    ` * these declarations reproduce the untextured base ramp (OKLab interpolation) where\n` +
    ` * CSS can express the model, and the nearest CSS gradient where it cannot.\n` +
    ` * Use on an element with a 2:7 aspect ratio (the field is 600 x 2100). */\n\n:root {\n`;
  metas.forEach((m) => { css += `  --gs-${String(m.index).padStart(2, '0')}-${m.slug}: ${m.css};\n`; });
  css += `}\n\n`;
  metas.forEach((m) => {
    const exact = m.gradient.type === 'linear' || m.gradient.type === 'radial' || m.gradient.type === 'conic';
    css += `/* ${String(m.index).padStart(2, '0')} ${m.name} — ${m.gradient.label}${exact ? '' : ' (nearest CSS approximation)'} */\n` +
      `.gs-${String(m.index).padStart(2, '0')}-${m.slug} { background-image: var(--gs-${String(m.index).padStart(2, '0')}-${m.slug}); }\n`;
  });
  fs.writeFileSync(path.join(OUT, 'palettes.css'), css);

  // overview.png
  const files = metas.map((m) => `${String(m.index).padStart(2, '0')}_${m.slug}.png`).filter((f) => fs.existsSync(path.join(OUT, f)));
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  await route(page);
  await page.goto(`${ORIGIN}/`);
  const png = await page.evaluate(async ({ files, metas }) => {
    await GS.loadFonts();
    const imgs = await Promise.all(files.map((f) => new Promise((res, rej) => {
      const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = '/out/' + f;
    })));
    const SW = 120, SH = 600, G = 16, MX = 80, TOP = 168, N = imgs.length;
    const W = MX * 2 + N * SW + (N - 1) * G, H = TOP + SH + 112;
    const { c, ctx } = GS.canvas(W, H);
    ctx.fillStyle = '#F2F0EA'; ctx.fillRect(0, 0, W, H);
    const ink = '#15161A';
    // title block
    ctx.fillStyle = ink; ctx.fillRect(MX, 56, W - 2 * MX, 2);
    GS.text(ctx, 'Gradient Study', MX, 120, { fam: GS.FONT.display, w: 600, size: 44, track: -0.028, color: ink });
    GS.text(ctx, 'TWENTY TEXTURED GRADIENT STRIPS — MOODS, ENVIRONMENTS AND MOMENTS IN NATURE', MX + 360, 92, { ...GS.TS.label, size: 10, color: ink });
    GS.text(ctx, 'Canvas + JavaScript · 600×3000 px each · OKLab base ramps · seeded procedural textures', MX + 360, 118, { fam: GS.FONT.mono, w: 400, size: 12, color: 'rgba(21,22,26,0.62)' });
    GS.text(ctx, '01–20', W - MX, 120, { fam: GS.FONT.display, w: 300, size: 44, track: -0.02, color: 'rgba(21,22,26,0.5)', align: 'right' });
    // strips, downscaled in halving steps for clean filtering
    imgs.forEach((im, i) => {
      let src = im, w = im.width, h = im.height;
      while (w / 2 >= SW) {
        const t = GS.canvas(Math.round(w / 2), Math.round(h / 2));
        t.ctx.imageSmoothingQuality = 'high';
        t.ctx.drawImage(src, 0, 0, t.c.width, t.c.height);
        src = t.c; w = t.c.width; h = t.c.height;
      }
      const x = MX + i * (SW + G);
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(src, x, TOP, SW, SH);
      ctx.fillStyle = 'rgba(21,22,26,0.18)'; ctx.fillRect(x, TOP + SH + 16, SW, 1);
      GS.text(ctx, String(metas[i].index).padStart(2, '0'), x, TOP + SH + 36, { fam: GS.FONT.mono, w: 500, size: 10, color: ink });
      const nm = metas[i].name;
      GS.text(ctx, nm, x, TOP + SH + 54, { fam: GS.FONT.sans, w: 500, size: 9.5, track: -0.01, color: ink });
      GS.text(ctx, metas[i].gradient.type.toUpperCase(), x, TOP + SH + 70, { ...GS.TS.label, size: 7, color: 'rgba(21,22,26,0.55)' });
    });
    return c.toDataURL('image/png');
  }, { files, metas });
  fs.writeFileSync(path.join(OUT, 'overview.png'), Buffer.from(png.split(',')[1], 'base64'));
  await page.close();
  console.log('assembled overview.png, palettes.json, palettes.css');
}

(async () => {
  const browser = await chromium.launch({ args: ['--js-flags=--max-old-space-size=4096'] });
  try {
    if (checkOnly) { await checkAll(browser); return; }
    for (const f of todo) await renderStrip(browser, f);
    await assemble(browser);
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
