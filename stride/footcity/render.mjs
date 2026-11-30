// Usage: node render.mjs stills <outdir> t1,t2,...   |   node render.mjs video <out.mp4> [ss]
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { chromium } = require('/opt/node-tools/node_modules/playwright');
import http from 'http';
import fs from 'fs';
import path from 'path';
import { spawn } from 'child_process';
import { fileURLToPath } from 'url';
const root = path.dirname(fileURLToPath(import.meta.url));
const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json' };
const server = http.createServer((req, res) => {
  const p = path.join(root, decodeURIComponent(req.url.split('?')[0]));
  if (!p.startsWith(root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': types[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
});
await new Promise(r => server.listen(0, r));
const port = server.address().port;
const mode = process.argv[2];
const SS = mode === 'video' ? parseFloat(process.argv[4] || '1') : parseFloat(process.argv[5] || '1');
const W = Math.round(1080 * SS), H = Math.round(1350 * SS);
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-sandbox'] });
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
page.on('console', m => console.log('[page]', m.text()));
page.on('pageerror', e => console.log('[pageerror]', e.message));
await page.goto(`http://localhost:${port}/index.html?ss=${SS}${process.env.QS || ''}`);
await page.waitForFunction(() => window.__ready === true, null, { timeout: 120000 });
const shot = async (t) => {
  const t0 = Date.now();
  await page.evaluate((t) => window.renderFrame(t), t);
  const buf = await page.screenshot({ type: 'png', clip: { x: 0, y: 0, width: W, height: H } });
  console.log(`t=${t.toFixed(3)} ${(Date.now() - t0)} ms`);
  return buf;
};
if (mode === 'stills') {
  const out = process.argv[3]; fs.mkdirSync(out, { recursive: true });
  for (const ts of process.argv[4].split(',')) { const t = parseFloat(ts); fs.writeFileSync(path.join(out, `f_${t.toFixed(2)}.png`), await shot(t)); }
} else {
  const out = process.argv[3]; const FPS = 30, N = parseInt(process.env.NFRAMES || '90');
  const ff = spawn('ffmpeg', ['-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-', '-vf', `scale=1080:1350:flags=lanczos,format=yuv420p`,
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  for (let i = 0; i < N; i++) { const buf = await shot(i / FPS); if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r)); }
  ff.stdin.end(); await new Promise(r => ff.on('close', r));
}
await browser.close(); server.close();
