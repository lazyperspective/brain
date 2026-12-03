const { chromium } = require('playwright');
(async () => {
  const dsf = +(process.argv[2] || 1);
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: dsf });
  p.on('console', m => console.log('console:', m.text().slice(0, 300)));
  p.on('pageerror', e => console.log('pageerror:', e.message));
  await p.goto('http://127.0.0.1:8765/index.html'+(process.argv[4]||''));
  await p.waitForFunction(() => window.__done === true, null, { timeout: 600000 });
  await p.screenshot({ path: process.argv[3] || 'keyart.png' });
  await b.close();
})();
