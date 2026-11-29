// Usage (run with `nice`):
//   node render.js still <frame> <out.png> [page.html]
//   node render.js strip <out.png> <cols> <f0,f1,...> [scale] [page.html]
//   node render.js video <out.mp4> [page.html]
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');

const W = 1080, H = 1920, FRAMES = 72, FPS = 24;

async function open(html) {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  page.on('console', (m) => console.log('[page]', m.text()));
  page.on('pageerror', (e) => { console.error('[pageerror]', e); process.exit(1); });
  await page.goto('file://' + path.join(__dirname, html || 'index.html'));
  await page.waitForFunction(() => window.renderFrame);
  return { browser, page };
}
async function grab(page, f) {
  await page.evaluate((f) => window.renderFrame(f), f);
  return page.screenshot({ type: 'png', clip: { x: 0, y: 0, width: W, height: H } });
}
function ff(args) {
  const p = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-threads', '2', ...args], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((r, j) => p.on('close', (c) => (c ? j(new Error('ffmpeg ' + c)) : r())));
  return { p, done };
}
async function write(stream, buf) { if (!stream.write(buf)) await new Promise((r) => stream.once('drain', r)); }

(async () => {
  const [mode, ...a] = process.argv.slice(2);
  const html = mode === 'still' ? a[2] : mode === 'strip' ? a[4] : a[1];
  const { browser, page } = await open(html);
  const t0 = Date.now();
  if (mode === 'still') {
    require('fs').writeFileSync(a[1], await grab(page, +a[0]));
  } else if (mode === 'strip') {
    const out = a[0], cols = +a[1], frames = a[2].split(',').map(Number), sc = +(a[3] || 0.25);
    const rows = Math.ceil(frames.length / cols);
    const { p, done } = ff(['-f', 'image2pipe', '-c:v', 'png', '-i', '-', '-vf',
      `scale=${Math.round(W * sc)}:-1,tile=${cols}x${rows}:padding=6:color=white`, '-frames:v', '1', out]);
    for (const f of frames) await write(p.stdin, await grab(page, f));
    p.stdin.end(); await done;
  } else if (mode === 'video') {
    const { p, done } = ff(['-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'png', '-i', '-',
      '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', '-r', String(FPS), '-movflags', '+faststart', a[0]]);
    let last = null, lastD = -1;
    for (let f = 0; f < FRAMES; f++) {
      const d = Math.floor(f / 2);              // on twos: one drawing per 2 frames
      if (d !== lastD) { last = await grab(page, f); lastD = d; process.stdout.write('.'); }
      await write(p.stdin, last);
    }
    p.stdin.end(); await done;
  }
  console.log(mode, 'done in', ((Date.now() - t0) / 1000).toFixed(1) + 's');
  await browser.close();
})();
