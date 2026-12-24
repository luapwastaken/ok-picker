// Shared by the checks: a static server for the panel, a HEADLESS browser (never a visible window), and a panel opened
// as either host shows it.
import http from 'node:http';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

export const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const MIME = {
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.png': 'image/png',
  '.json': 'application/json',
};

export function serve() {
  const srv = http.createServer((req, res) => {
    const f = path.join(root, decodeURIComponent(req.url.split('?')[0]));
    if (!f.startsWith(root) || !existsSync(f)) return res.writeHead(404).end();
    res.writeHead(200, { 'content-type': MIME[path.extname(f)] ?? 'application/octet-stream' }).end(readFileSync(f));
  });
  return new Promise((ok) =>
    srv.listen(0, '127.0.0.1', () => ok({ srv, base: `http://127.0.0.1:${srv.address().port}` })),
  );
}

const EXES = [
  process.env.CHROME,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
].filter(Boolean);
export const launch = (options) =>
  puppeteer.launch({
    executablePath: EXES.find(existsSync),
    headless: true,
    args: ['--no-first-run', '--disable-gpu-vsync'],
    ...options,
  });

export const wait = (ms) => new Promise((r) => setTimeout(r, ms));
/** a 340 dpi tablet's web view */
export const TABLET = 340 / 160;

/** the panel at a size, as `q` says (platform=, docked=1, compact=1, theme=), with `saved` in localStorage and CSP's two colours sent */
export async function open(
  browser,
  base,
  { q = '', width = 300, height = 700, saved = {}, main = [198, 88, 52], sub = [255, 232, 170], dsf = 2 } = {},
) {
  const page = await browser.newPage();
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(String(e)));
  page.on('console', (m) => m.type() === 'error' && page.errors.push(m.text()));
  await page.setViewport({ width, height, deviceScaleFactor: dsf });
  await page.goto(`${base}/check/stage.html`);
  await page.evaluate((s) => {
    localStorage.clear();
    for (const [k, v] of Object.entries(s)) localStorage.setItem('cspPicker.' + k, JSON.stringify(v));
  }, saved);
  await page.goto(`${base}/dist/index.html?${q}`, { waitUntil: 'load' });
  if (main)
    await page.evaluate(
      (m, s) => {
        const o = (c) => ({ r: c[0], g: c[1], b: c[2], index: 0, canSet: true });
        window.cspPicker.onCspColor(o(m));
        window.cspPicker.onSubColor(o(s));
      },
      main,
      sub,
    );
  await wait(150);
  return page;
}
/** presses the button with this name (a tab, a control) */
export const press = (page, name) =>
  page
    .evaluate((n) => {
      const b =
        [...document.querySelectorAll('button, [role=menuitem], [role=option], [role=menuitemradio]')].find(
          (x) => (x.getAttribute('aria-label') ?? x.textContent).trim() === n,
        ) ??
        [...document.querySelectorAll('button, [role^=menuitem], [role=option]')].find((x) =>
          x.textContent.trim().startsWith(n),
        );
      if (!b) throw new Error(`no button "${n}"`);
      b.click();
    }, name)
    .then(() => wait(120));
/** the colour the panel sent last, as '#rrggbb' */
export const sent = (page) =>
  page.evaluate(() => {
    const c = window.__bridgeCalls.filter((x) => x.fn === 'setColor').at(-1);
    return c ? '#' + c.args.map((v) => v.toString(16).padStart(2, '0')).join('') : null;
  });
export const chips = (page, label) =>
  page.evaluate(
    (l) =>
      [...document.querySelector(`[role=group][aria-label="${l}"]`).querySelectorAll('.chip')].map((c) =>
        c.getAttribute('aria-label').slice(-7),
      ),
    label,
  );
export const pickChip = (page, label, i) =>
  page
    .evaluate(
      (l, i) => document.querySelector(`[role=group][aria-label="${l}"]`).querySelectorAll('.chip')[i].click(),
      label,
      i,
    )
    .then(() => wait(80));
