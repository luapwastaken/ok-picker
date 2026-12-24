// The ≡ menu under a pen (the S Pen reports hover) and a mouse: hovering a row must not open its submenu, which would land
// under the pointer; a tap or a click must.
import { launch, serve } from './lib.mjs';

const { base, srv } = await serve();
const browser = await launch();
const page = await browser.newPage();
await page.setViewport({ width: 320, height: 700 });
await page.goto(`${base}/dist/index.html?platform=android&display=popup&dock=float&theme=dark`, { waitUntil: 'load' });
const cdp = await page.createCDPSession();
const at = (sel, text) =>
  page.evaluate(
    (s, t) => {
      const e = [...document.querySelectorAll(s)].find((x) => !t || x.textContent.trim().startsWith(t));
      e.scrollIntoView({ block: 'nearest' });
      const b = e.getBoundingClientRect();
      return [b.x + b.width / 2, b.y + b.height / 2];
    },
    sel,
    text,
  );
const send = (type, [x, y], pointerType, extra = {}) =>
  cdp.send('Input.dispatchMouseEvent', { type, x, y, pointerType, button: 'none', ...extra });
const tap = async (pt, pointerType) => {
  await send('mouseMoved', pt, pointerType);
  await send('mousePressed', pt, pointerType, { button: 'left', clickCount: 1 });
  await send('mouseReleased', pt, pointerType, { button: 'left', clickCount: 1 });
};
const submenuOpen = () =>
  page.evaluate(() =>
    [...document.querySelectorAll('[role^=menuitem]')].some((x) => x.textContent.trim().startsWith('Wheel')),
  );
const settle = () => new Promise((r) => setTimeout(r, 400));

const results = {};
for (const pointerType of ['pen', 'mouse']) {
  await tap(await at('[aria-label="Palette menu"]'), pointerType);
  await settle();
  const style = await at('[role^=menuitem]', 'Style');
  for (let i = 0; i < 4; i++) await send('mouseMoved', [style[0] - 20 + i * 10, style[1]], pointerType); // hover across the row
  await settle();
  results[`${pointerType}: hover opens Style`] = await submenuOpen();
  await tap(style, pointerType);
  await settle();
  results[`${pointerType}: tap opens Style`] = await submenuOpen();
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await settle();
}

// a pen held on a palette's swatch: its menu opens, and stays when Windows sends the right click that goes with it
await tap(await at('[role=tab]', 'Palette'), 'mouse');
await settle();
await tap(await at('.tool button', 'Add colour'), 'mouse');
await settle();
const swatch = await at('.krow .chip');
await send('mouseMoved', swatch, 'pen');
await send('mousePressed', swatch, 'pen', { button: 'left', clickCount: 1 });
await new Promise((done) => setTimeout(done, 700));
await page.$eval('.krow .chip', (chip) =>
  chip.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true })),
);
await send('mouseReleased', swatch, 'pen', { button: 'left', clickCount: 1 });
await settle();
results['pen: a held swatch keeps its menu'] = await page.evaluate(() => !!document.querySelector('.pmenu'));

console.log(results);
const ok =
  results['pen: a held swatch keeps its menu'] &&
  ['pen', 'mouse'].every(
    (pointer) => results[`${pointer}: hover opens Style`] === false && results[`${pointer}: tap opens Style`] === true,
  );
console.log(ok ? 'PASS' : 'FAIL');
await browser.close();
srv.close();
process.exit(ok ? 0 : 1);
