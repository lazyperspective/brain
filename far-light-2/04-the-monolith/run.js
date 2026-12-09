// Runner: renders scene.js SVG frames in headless Chromium.
//   node run.js still <t> <name>   -> work/<name>.png
//   node run.js clip               -> out/clip.mp4 (frames piped to ffmpeg)
'use strict';
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

delete require.cache[require.resolve('./scene.js')];
const { renderSVG, W, H } = require('./scene.js');

async function main() {
  const mode = process.argv[2] || 'still';
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.setContent(`<html><body style="margin:0;background:#fff"><div id="c"></div></body></html>`);
  const shot = async (t) => {
    const svg = renderSVG(t);
    await page.evaluate((s) => { document.getElementById('c').innerHTML = s; }, svg);
    return page.screenshot({ type: 'png', clip: { x: 0, y: 0, width: W, height: H } });
  };
  const work = path.join(__dirname, 'work');
  fs.mkdirSync(work, { recursive: true });
  if (mode === 'still') {
    const t = parseFloat(process.argv[3] || '0');
    const name = process.argv[4] || 'still';
    const t0 = Date.now();
    fs.writeFileSync(path.join(work, name + '.png'), await shot(t));
    console.log('frame ms', Date.now() - t0);
  } else {
    const out = path.join(__dirname, 'out');
    fs.mkdirSync(out, { recursive: true });
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', '30', '-i', '-',
      '-c:v', 'libx264', '-crf', '18', '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an',
      path.join(out, 'clip.mp4')], { stdio: ['pipe', 'inherit', 'inherit'] });
    const t0 = Date.now();
    for (let i = 0; i < 60; i++) {
      const buf = await shot(i / 30);
      if ([0, 15, 30, 45, 59].includes(i)) fs.writeFileSync(path.join(work, `frame_${String(i).padStart(2, '0')}.png`), buf);
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    }
    ff.stdin.end();
    await new Promise((r) => ff.on('close', r));
    console.log('total s', (Date.now() - t0) / 1000);
  }
  await browser.close();
}
main();
