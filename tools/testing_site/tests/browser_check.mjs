// Run: PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs node browser_check.mjs [artifact-dir]
// Browser-only development dependency; the deployed site is entirely dependency-free.
import assert from 'node:assert/strict';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import fs from 'node:fs/promises';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const artifacts = path.resolve(process.argv[2] || path.join(root, 'test-results'));
const modulePath = process.env.PLAYWRIGHT_MODULE;
const { chromium } = await import(modulePath ? pathToFileURL(path.resolve(modulePath)).href : 'playwright');
await fs.mkdir(artifacts, { recursive: true });
const config = JSON.parse((await fs.readFile(path.join(root, 'config.json'), 'utf8')).replace(/^\uFEFF/, ''));
const demoPath = 'media/AxisMeld-0.1.9.mp4';
const posterPath = 'media/AxisMeld-0.1.9.jpg';
const assets = new Set([demoPath, posterPath, 'index.html', 'app.mjs', 'styles.css', 'config.json', 'favicon.svg']);
const contentTypes = { '.html': 'text/html; charset=utf-8', '.mjs': 'application/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml', '.jpg': 'image/jpeg', '.mp4': 'video/mp4' };
const server = http.createServer(async (request, response) => {
  const url = new URL(request.url, 'http://127.0.0.1');
  const name = url.pathname === '/AxisMeld/' ? 'index.html' : url.pathname.replace(/^\/AxisMeld\//, '');
  if (!url.pathname.startsWith('/AxisMeld/') || !assets.has(name)) { response.writeHead(404); response.end(); return; }
  try {
    response.writeHead(200, { 'Content-Type': contentTypes[path.extname(name)], 'Cache-Control': 'no-store' });
    response.end(await fs.readFile(path.join(root, name)));
  } catch { response.writeHead(500); response.end(); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
const url = `${origin}/AxisMeld/`;
const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : { channel: 'msedge' }) });

const errors = [];
try {
  for (const [label, width, height] of [['desktop', 1440, 900], ['mobile', 375, 812]]) {
    const page = await browser.newPage({viewport: {width, height}});
    const seen = [];
    page.on('request', req => seen.push(req.url()));
    page.on('pageerror', err => errors.push(String(err)));
    await page.addInitScript(() => localStorage.setItem('axismeld-public-test-ledger:v1', 'previous'));
    await page.goto(url);
    assert.equal(await page.locator('input, textarea, select, #test-list, #feedback-dialog').count(), 0);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    for (const id of ['setup-link', 'zip-link', 'source-link', 'feedback-new-link', 'feedback-list-link']) {
      assert(await page.locator('#' + id).isVisible(), id);
    }
    for (const kind of ['setup','zip']) {
      assert.equal(await page.locator('#'+kind+'-link').getAttribute('href'),
        config.repoUrl+'/releases/download/'+config.buildId+'/'+config.windowsDownloads[kind]);
    }
    assert(!seen.some(r => r.endsWith('.mp4') || r.endsWith('catalog.json')));
    assert(await page.locator('.demo-preview img').evaluate(el => el.naturalWidth > 0));
    await page.screenshot({path:path.join(artifacts, label+'.png'), fullPage:true});
    await page.locator('.demo-preview').click();
    await page.waitForSelector('#demo-dialog[open]');
    await page.waitForFunction(() => document.querySelector('video').readyState >= 2);
    assert((await page.locator('video').evaluate(v => v.duration)) > 20);
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.querySelector('dialog').open && document.querySelector('video').paused);
    assert.equal(await page.evaluate(() => localStorage.getItem('axismeld-public-test-ledger:v1')), 'previous');
    assert(!seen.some(r => !r.startsWith(origin+'/') || r.endsWith('catalog.json')));
    await page.close();
    console.log('PASS', label, config.buildId, 'downloads, feedback, demo, no checklist, old data untouched');
  }
  const noJS = await browser.newPage({javaScriptEnabled:false});
  await noJS.goto(url);
  for (const id of ['setup-link','zip-link','feedback-new-link']) assert(await noJS.locator('#'+id).isVisible());
  assert.deepEqual(errors, []);
  console.log('PASS no-JS links and no script errors');
} finally {
  await browser.close();
  server.close();
}
