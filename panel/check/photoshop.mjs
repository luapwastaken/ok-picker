// The packed Photoshop plugin (photoshop/dist/plugin) against a stand-in Photoshop: its own main.js in the page, the panel
// in a frame where Photoshop has a web view, and what require('photoshop') and require('uxp') give played here.
//   node panel/check/photoshop.mjs [folder for pictures of the four themes]
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { launch, press, root, wait } from './lib.mjs';

const repo = path.join(root, '..');
execFileSync(process.execPath, [path.join(repo, 'photoshop/pack.mjs')], { stdio: 'inherit' });
const plugin = path.join(repo, 'photoshop/dist/plugin');
const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png' };
const VIEW = '<webview id="panel" src="plugin:/panel/index.html"></webview>';
const srv = http.createServer((q, r) => {
  const f = path.join(plugin, q.url.split('?')[0]);
  try {
    let body = readFileSync(f);
    if (q.url === '/index.html') {
      assert.ok(String(body).includes(VIEW));
      body = String(body).replace(
        VIEW,
        '<iframe id="panel" src="/panel/index.html" style="border:0;width:100%;height:100%"></iframe>',
      );
    }
    r.writeHead(200, { 'content-type': TYPE[path.extname(f)] ?? 'text/plain' }).end(body);
  } catch {
    r.writeHead(404).end();
  }
});
await new Promise((ok) => srv.listen(0, '127.0.0.1', ok));
const browser = await launch();
const context = await browser.createBrowserContext();

/** Photoshop, as far as main.js knows it */
function photoshop() {
  if (window !== top) {
    window.uxpHost = { postMessage: (m) => parent.postMessage(JSON.parse(JSON.stringify(m)), '*') };
    // Photoshop's web view gives a local page no localStorage
    Object.defineProperty(window, 'localStorage', {
      configurable: true,
      get() {
        throw new Error('no localStorage here');
      },
    });
    return;
  }
  const colour = (c) => ({ rgb: { red: c[0], green: c[1], blue: c[2] } });
  const heard = [];
  const ps = (window.ps = {
    main: [198.4, 88, 52],
    sub: [255, 232, 170],
    tool: 'paintbrushTool',
    theme: 'dark',
    busy: false,
    /** how long Photoshop thinks before it does what it is asked, or says that it is busy */
    takes: 0,
    sets: 0,
    /** every colour the panel was told */
    told: [],
    clip: '#112233 #445566',
    saved: null,
    onTheme: null,
    pick(c) {
      ps.main = c;
      heard.forEach((f) => f('foregroundColorChanged', {}));
    },
  });
  document.theme = {
    getCurrent: () => ps.theme,
    onUpdated: {
      addListener: (f) => {
        ps.onTheme = f;
      },
    },
  };
  Object.defineProperty(navigator, 'clipboard', {
    value: {
      writeText: async (t) => {
        ps.clip = t;
      },
      readText: async () => ps.clip,
    },
  });
  let modal = false;
  const mods = {
    photoshop: {
      app: {
        get foregroundColor() {
          return colour(ps.main);
        },
        get backgroundColor() {
          return colour(ps.sub);
        },
        get currentTool() {
          return { id: ps.tool };
        },
      },
      core: {
        async executeAsModal(f) {
          await new Promise((ok) => setTimeout(ok, ps.takes));
          if (ps.busy) throw Object.assign(new Error('host is in a modal state'), { number: 9 });
          modal = true;
          try {
            return await f();
          } finally {
            modal = false;
          }
        },
      },
      action: {
        async addNotificationListener(events, f) {
          heard.push(f);
        },
        async batchPlay(list) {
          if (!modal) throw new Error('not modal');
          for (const c of list) {
            if (c._obj === 'set') {
              ps.main = [c.to.red, c.to.grain, c.to.blue];
              ps.sets++;
            }
            if (c._obj === 'select') ps.tool = c._target[0]._ref;
          }
          await new Promise((ok) => setTimeout(ok, 15));
        },
      },
    },
    uxp: {
      storage: {
        formats: { binary: 'binary' },
        localFileSystem: {
          getFileForSaving: async (name, o) => ({
            write: async (data) => {
              ps.saved = { name, types: o.types, bytes: [...new Uint8Array(data)] };
            },
          }),
        },
      },
    },
  };
  window.require = (n) => mods[n];
  document.addEventListener(
    'DOMContentLoaded',
    () => {
      const f = document.getElementById('panel');
      f.postMessage = (m) => {
        if (m[0] === 'onCspColor') ps.told.push([m[1].r, m[1].g, m[1].b].join());
        f.contentWindow.postMessage(JSON.parse(JSON.stringify(m)), '*');
      };
    },
    true,
  );
}

const errors = [];
async function start() {
  const page = await context.newPage();
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('favicon') && errors.push(m.text()));
  await page.setViewport({ width: 280, height: 700, deviceScaleFactor: 2 });
  await page.evaluateOnNewDocument(photoshop);
  await page.goto(`http://127.0.0.1:${srv.address().port}/index.html`);
  await wait(1000);
  return { page, panel: page.frames().find((f) => f.url().includes('/panel/')) };
}
const hexOf = (panel) =>
  panel.evaluate(() =>
    [...document.querySelectorAll('input')].map((i) => i.value.toLowerCase()).find((v) => /^#[0-9a-f]{6}$/.test(v)),
  );
const ps = (page, what) => page.evaluate((k) => window.ps[k], what);
const words = (panel) => panel.evaluate(() => document.body.textContent);

let { page, panel } = await start();
assert.equal(await panel.evaluate(() => document.documentElement.dataset.platform), 'photoshop');
assert.equal(await hexOf(panel), '#c65834', 'opens on the foreground colour');
assert.equal((await panel.$$('[role=tab]')).length, 8);
assert.equal(await panel.$('[aria-label=Close]'), null, 'no window buttons: the frame is Photoshop’s');
console.log('ok   opens on the foreground colour, docked, with the eight tools');

await page.evaluate(() => window.ps.pick([20, 120, 200]));
await wait(200);
assert.equal(await hexOf(panel), '#1478c8');
await page.evaluate(() => {
  window.ps.main = [10, 200, 90];
});
await wait(800);
assert.equal(await hexOf(panel), '#0ac85a', 'a change without an event is seen too');
await press(panel, 'Harmony');
const chip = await panel.$$eval('.tool .chip', (l) => {
  l.at(-1).click();
  return l.at(-1).getAttribute('aria-label').slice(-7);
});
await wait(300);
assert.equal('#' + (await ps(page, 'main')).map((v) => v.toString(16).padStart(2, '0')).join(''), chip);
console.log('ok   colours go both ways');

// a drag sends far more colours than Photoshop takes: the last one always lands
await page.evaluate(() => {
  window.ps.sets = 0;
});
await panel.evaluate(() => {
  for (let i = 0; i < 100; i++) window.uxpHost.postMessage(['setColor', i, 50, 60]);
});
await wait(400);
assert.deepEqual(await ps(page, 'main'), [99, 50, 60]);
assert.ok((await ps(page, 'sets')) < 10);
await page.evaluate(() => {
  window.ps.busy = true;
});
const kept = await panel.$$eval('.tool .chip', (l) => {
  l.at(-1).click();
  return l.at(-1).getAttribute('aria-label').slice(-7);
});
await wait(1800);
assert.equal(await hexOf(panel), kept, 'the picker stays on the colour that waits');
assert.match(await words(panel), /Sent when Photoshop is free/);
await page.evaluate(() => {
  window.ps.busy = false;
});
await wait(500);
assert.notDeepEqual(await ps(page, 'main'), [99, 50, 60], 'the held colour arrives');
assert.doesNotMatch(await words(panel), /Sent when/);
console.log('ok   only the newest colour is sent; one held while Photoshop is busy arrives after');

await panel.evaluate(() => {
  void new EyeDropper().open().then((c) => {
    window.got = c.sRGBHex;
  });
});
await wait(200);
assert.equal(await ps(page, 'tool'), 'eyedropperTool');
await page.evaluate(() => window.ps.pick([1, 2, 3]));
await wait(300);
assert.equal(await panel.evaluate(() => window.got), '#010203');
assert.equal(await ps(page, 'tool'), 'paintbrushTool');
console.log('ok   the eyedropper is Photoshop’s, and the tool before it comes back');

// a slow Photoshop: what it is still being asked for counts, not what it has in the meantime
const slowly = (takes, busy) =>
  page.evaluate(
    (ms, on) => {
      window.ps.takes = ms;
      window.ps.busy = on;
      window.ps.told = [];
    },
    takes,
    busy,
  );
await slowly(400, true);
await panel.evaluate(() => window.uxpHost.postMessage(['setColor', 30, 60, 90]));
await wait(2500);
assert.deepEqual([...new Set(await ps(page, 'told'))], ['30,60,90'], 'busy, and slow to say so: never the old colour');
await slowly(100, false);
await wait(800);
assert.deepEqual(await ps(page, 'main'), [30, 60, 90]);
const eyedropper = (on) => panel.evaluate((x) => window.uxpHost.postMessage(['eyedropper', x]), on);
await eyedropper(true);
await wait(300);
await eyedropper(false);
await wait(30);
await eyedropper(true);
await wait(500);
assert.equal(await ps(page, 'tool'), 'eyedropperTool', 'put away and taken again at once: it is taken');
await eyedropper(false);
await wait(300);
assert.equal(await ps(page, 'tool'), 'paintbrushTool');
await slowly(0, false);
console.log('ok   a slow Photoshop: the panel keeps the colour on its way, and a quick second go gets the eyedropper');

await press(panel, 'Palette');
await press(panel, 'Palette options');
await press(panel, 'Paste colours');
await wait(300);
assert.equal((await panel.$$('.krow .chip')).length, 2);
await press(panel, 'Save as');
await press(panel, 'Clip Studio, Photoshop');
await wait(300);
const saved = await ps(page, 'saved');
assert.match(saved.name, /\.aco$/);
assert.deepEqual(saved.types, ['aco']);
assert.deepEqual(saved.bytes.slice(0, 4), [0, 1, 0, 2], 'an .aco of two colours');
console.log('ok   paste and save');

const refused = await panel.evaluate(() =>
  ['dragover', 'drop'].map((type) => {
    const drag = new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: new DataTransfer() });
    return !document.querySelector('.body').dispatchEvent(drag);
  }),
);
assert.deepEqual(refused, [true, true], 'the web view would open a file dropped on it, in place of the panel');
console.log('ok   a file dropped on the panel does nothing');

const theme = async (t) => {
  await page.evaluate((x) => {
    window.ps.theme = x;
    window.ps.onTheme();
  }, t);
  await wait(200);
};
await press(panel, 'Ramp');
for (const look of ['darkest', 'dark', 'light', 'lightest']) {
  await theme(look);
  const contrast = await panel.evaluate(() => {
    const ink = document.createElement('canvas').getContext('2d');
    const luminance = (colour) => {
      ink.fillStyle = colour;
      ink.fillRect(0, 0, 1, 1);
      const [r, g, b] = [...ink.getImageData(0, 0, 1, 1).data].map((v) => (v / 255) ** 2.2);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const track = document.querySelector('.slide > div > span + div > i');
    const both = [getComputedStyle(track), getComputedStyle(document.querySelector('.body').parentElement)].map(
      (look) => luminance(look.backgroundColor),
    );
    return (Math.max(...both) + 0.05) / (Math.min(...both) + 0.05);
  });
  assert.ok(contrast > 1.35, `${look}: a slider's track shows on the panel (${contrast.toFixed(2)})`);
}
await press(panel, 'Palette');
await theme('lightest');
assert.equal(await panel.evaluate(() => document.documentElement.dataset.theme), 'light');
if (process.argv[2])
  for (const t of ['darkest', 'dark', 'light', 'lightest']) {
    await theme(t);
    await page.screenshot({ path: path.join(process.argv[2], `ps-${t}.png`) });
  }
await wait(400);
await page.close();
({ page, panel } = await start());
assert.equal(await panel.$eval('[role=tab][aria-selected=true]', (t) => t.textContent), 'Palette');
assert.equal((await panel.$$('.krow .chip')).length, 2);
console.log('ok   follows the theme; the settings and palettes are there the next time');
assert.deepEqual(
  errors.filter((e) => !e.includes('404')),
  [],
);
await browser.close();
srv.close();
