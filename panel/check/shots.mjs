// Pictures of the panel as both hosts show it, into panel/shots: every tool, in every layout.
//   node panel/check/shots.mjs [part of a name]
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { launch, open, press, root, serve, TABLET, wait } from './lib.mjs';

const out = path.join(root, 'shots');
mkdirSync(out, { recursive: true });
const only = process.argv[2] ?? '';
const TOOLS = ['Ramp', 'Mix', 'Harmony', 'Light', 'Layers', 'Palette', 'Check', 'Vary'];
/** what is behind a button inside a tool, each a picture of its own */
const INSIDE = { Light: ['Object'], Palette: ['Suggest'], Check: ['Print'] };
const LAYOUTS = [
  { name: 'win-docked', q: 'docked=1', width: 236, height: 760 },
  { name: 'win-compact', q: 'compact=1', width: 230, height: 900 },
  { name: 'win-full', q: 'theme=light', width: 320, height: 960 },
  { name: 'android-full', q: 'platform=android', width: 300, height: 900, dsf: TABLET },
];
const { srv, base } = await serve();
const browser = await launch();
for (const l of LAYOUTS)
  for (const [t, sub] of ['none', ...TOOLS].flatMap((x) => [[x], ...(INSIDE[x] ?? []).map((y) => [x, y])])) {
    const name = [l.name, t, sub].filter(Boolean).join('-').toLowerCase();
    if (!name.includes(only)) continue;
    const page = await open(browser, base, l);
    const now = await page.evaluate(
      () => document.querySelector('[role=tab][aria-selected=true]')?.textContent ?? 'none',
    );
    if (t !== now) await press(page, t === 'none' ? now : t);
    if (t === 'Palette') {
      await press(page, 'Ramp');
      await press(page, 'Add to palette');
      await press(page, 'Palette');
      await press(page, 'Add colour');
    }
    if (sub) await press(page, sub);
    await wait(600);
    // grown to its contents, so the whole tool is in the picture
    const h = await page.evaluate(() => {
      const b = document.querySelector('.body');
      return innerHeight + Math.max(0, b.scrollHeight - b.clientHeight);
    });
    await page.setViewport({ width: l.width, height: h, deviceScaleFactor: l.dsf ?? 2 });
    await wait(200);
    await page.screenshot({ path: path.join(out, name + '.png') });
    if (page.errors.length) console.log(name, page.errors);
    await page.close();
  }
await browser.close();
srv.close();
