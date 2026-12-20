// Optional project dependency. Launching a browser never installs packages.
import { createRequire } from 'node:module';
import { writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { createHash } from 'node:crypto';

const [target, dir, selector, channel] = process.argv.slice(2);
function local(url) {
  const u = new URL(url);
  return ['http:', 'https:'].includes(u.protocol) &&
    ['localhost', '127.0.0.1', '[::1]'].includes(u.hostname) && !u.username && !u.password;
}
if (!local(target)) throw Error('Only trusted loopback previews are supported.');
const require = createRequire(resolve('package.json'));
let chromium;
try {
  ({ chromium } = require('playwright'));
} catch {
  throw Error('Capture requires Playwright in the project. Use the project browser manually if unavailable.');
}
const browser = await chromium.launch(channel ? { channel } : {});
const views = [];
try {
  for (const [width, height] of [[390, 844], [1366, 700], [1876, 951]]) {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
    const errors = [];
    page.on('pageerror', () => errors.push('page error'));
    await page.route('**/*', route => {
      const req = route.request();
      if (req.isNavigationRequest() && req.frame() === page.mainFrame() && !local(req.url()))
        return route.abort();
      return route.continue();
    });
    const response = await page.goto(target, { waitUntil: 'domcontentloaded' });
    if (!response?.ok() || !local(page.url())) throw Error('Preview did not load locally.');
    await page.locator(selector).first().waitFor({ state: 'visible', timeout: 15000 });
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].filter(i => i.loading !== 'lazy')
        .map(i => i.decode().catch(() => {})));
    });
    const measures = await page.evaluate(() => {
      const visible = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
      const above = e => visible(e) && e.getBoundingClientRect().top < innerHeight;
      const nodes = [...document.querySelectorAll('h1,h2,h3,p,button,a,img,video,canvas,form,table')];
      // Coarse geometry without text, customer identifiers or selectors.
      const blocks = nodes.filter(above).slice(0, 32).map(e => {
        const r = e.getBoundingClientRect();
        return [e.localName, ...[r.left / innerWidth, r.top / innerHeight,
          r.width / innerWidth, r.height / innerHeight].map(x => Math.round(10 * x))].join('/');
      });
      const broken = [...document.images].filter(i => above(i) && i.complete && !i.naturalWidth).length;
      return { blocks, broken, overflow: Math.max(0, document.documentElement.scrollWidth - innerWidth) };
    });
    const png = await page.screenshot({ animations: 'disabled', fullPage: false });
    await writeFile(join(dir, width + '.png'), png, { flag: 'wx' });
    views.push({ width, height, ...measures, errors: errors.length,
      sha256: createHash('sha256').update(png).digest('hex') });
    await page.close();
  }
  await writeFile(join(dir, 'capture.json'), JSON.stringify({
    engine: browser.version(), views
  }, null, 2), { flag: 'wx' });
} finally {
  await browser.close();
}
