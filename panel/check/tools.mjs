// The tools, headless: what each one makes, sends and keeps, on both hosts' panels.
// node panel/check/tools.mjs [part]: one part (the names are at the `if`s), or all of them one after the other. all.mjs runs
// the parts side by side; none depends on another.
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { chips, launch, open, pickChip, press, sent, serve, wait } from './lib.mjs';

const { srv, base } = await serve();
const browser = await launch();
const ok = (what) => console.log('ok  ', what);
const calls = (page, fn) => page.evaluate((f) => window.__bridgeCalls.filter((c) => c.fn === f).map((c) => c.args), fn);
const kept = (page, key) =>
  wait(300).then(() => page.evaluate((k) => JSON.parse(localStorage.getItem('cspPicker.' + k)), key));
const csp = (page, r, g, b) =>
  page
    .evaluate((r, g, b) => window.cspPicker.onCspColor({ r, g, b, index: 0, canSet: true }), r, g, b)
    .then(() => wait(100));
const text = (page, sel) => page.$eval(sel, (e) => e.textContent);
/** types in the number field with this name */
async function type(page, label, v) {
  await page.evaluate((l) => {
    const e = [...document.querySelectorAll('.tool input')].find(
      (x) => x.getAttribute('aria-label') === l || x.labels?.[0]?.textContent === l,
    );
    e.focus();
    e.select();
  }, label);
  await page.keyboard.type(String(v));
  await page.keyboard.press('Enter');
  await wait(100);
}
/** where a place in an element is on the page, 0 to 1 each way */
const placeIn = (page, sel) =>
  page
    .$eval(sel, (el) => {
      el.scrollIntoView({ block: 'center', behavior: 'instant' });
      const box = el.getBoundingClientRect();
      return [box.x, box.y, box.width, box.height];
    })
    .then(([left, top, width, height]) => (x, y) => [left + width * x, top + height * y]);
const drag = async (page, from, to, button = 'left') => {
  await page.mouse.move(...from);
  await page.mouse.down({ button });
  await page.mouse.move(...to, { steps: 5 });
  await page.mouse.up({ button });
  await wait(100);
};
const topOf = (page, sel) => page.$eval(sel, (el) => Math.round(el.getBoundingClientRect().top));
const menuRows = (page) => page.$$eval('.pmenu [data-index]', (rows) => rows.length);
const wanted = (part) => !process.argv[2] || process.argv[2] === part;
const done = async (page, what) => {
  assert.deepEqual(page.errors, [], what + ': no page errors');
  await page.close();
};

// ── every tool is a tab in every layout, and a layout saved by 1.x gets them too ──
if (wanted('tabs')) {
  for (const q of ['', 'docked=1', 'compact=1', 'platform=android', 'platform=android&compact=1']) {
    const page = await open(browser, base, { q });
    assert.deepEqual(
      await page.$$eval('[role=tab]', (tabs) => tabs.map((tab) => tab.textContent)),
      ['Ramp', 'Mix', 'Harmony', 'Light', 'Layers', 'Palette', 'Check', 'Vary'],
      q,
    );
    await done(page, q);
  }
  {
    const old = { order: ['area', 'hex', 'gradient', 'kept'], on: ['area', 'hex', 'gradient'] };
    const page = await open(browser, base, {
      q: 'docked=1',
      saved: {
        parts: { docked: old },
        kept: {
          rows: [
            {
              id: 'Ramp1',
              name: 'Ramp 1',
              kind: 'Ramp',
              colours: [
                [0.8, 0.1, 40],
                [0.5, 0.1, 40],
              ],
            },
          ],
        },
        gradient: { mode: 'ramp', material: 'skin', push: 1, rsteps: 7 },
      },
    });
    const tabs = await page.$$eval('[role=tab]', (tabs) => tabs.map((tab) => tab.textContent));
    assert.ok(!tabs.includes('Ramp') && tabs.length === 7, 'the pinned ramp has no tab: ' + tabs);
    assert.equal((await chips(page, 'Ramp')).length, 7, 'the ramp keeps its steps');
    await press(page, 'Palette');
    assert.equal((await chips(page, 'Ramp 1')).length, 2, 'the kept row is in the first palette');
    await done(page, 'migration');
  }
  ok('eight tabs in every layout; a 1.x layout, its ramp and its kept rows carry over');
  for (const layout of ['', 'compact=1']) {
    const page = await open(browser, base, { q: layout });
    const start = await topOf(page, '.tabs');
    for (const colour of [
      [40, 90, 160],
      [90, 140, 60],
    ]) {
      await csp(page, ...colour);
      await wait(900); // Recent takes a colour in once it has rested
      assert.equal(await topOf(page, '.tabs'), start, `the tools stay put while Recent fills up: ${layout}`);
    }
    await done(page, `Recent ${layout}`);
  }
  ok('the tools stay where they are while Recent fills up');
  const sizes = [
    { width: 260, height: 900 },
    { width: 400, height: 700 },
    { q: 'docked=1', width: 300, height: 800 },
  ];
  const tabsStay = async (size, pickerStyle) => {
    const context = await browser.createBrowserContext();
    const page = await open(context, base, { ...size, saved: { settings: { pickerStyle } } });
    const places = [];
    for (const name of ['Mix', 'Light', 'Ramp', 'Curves', 'Check']) {
      await press(page, name);
      await wait(60);
      const tabs = await page.evaluate(
        () => document.querySelector('.tabs').getBoundingClientRect().top + document.querySelector('.body').scrollTop,
      );
      places.push(tabs);
    }
    const where = `the tabs stay in place whatever tool is open: ${pickerStyle} ${size.width}x${size.height} (${places.join(', ')})`;
    assert.ok(Math.max(...places) - Math.min(...places) < 1, where);
    await done(page, where);
    await context.close();
  };
  for (const size of sizes)
    await Promise.all(['wheel', 'square', 'oklch', 'sliders'].map((pickerStyle) => tabsStay(size, pickerStyle)));
  ok('the tabs and the picker stay in place from tool to tool');
  {
    const page = await open(browser, base, { height: 480 });
    for (const colour of [
      [40, 90, 160],
      [90, 140, 60],
      [200, 40, 120],
    ]) {
      await csp(page, ...colour);
      await wait(800);
    }
    const recent = () => chips(page, 'Recent colours');
    const order = JSON.stringify(await recent());
    const back = () => page.$eval('.prev', (el) => el.ariaLabel);
    await page.click('[aria-label="Recent colours"] .chip:nth-child(3)');
    await wait(900);
    assert.equal(JSON.stringify(await recent()), order, 'a recent colour used again keeps its place');
    assert.match(await back(), /#c82878/, 'the previous colour is the one before the click');
    await page.click('.prev');
    await wait(900);
    assert.match(await back(), /#285aa0/, 'and going back swaps the two');
    await press(page, 'Light');
    await wait(150);
    const [box, body] = await page.evaluate(() =>
      ['.toolbox', '.body'].map((find) => document.querySelector(find).getBoundingClientRect().toJSON()),
    );
    const seen = Math.min(box.bottom, body.bottom) - Math.max(box.top, body.top);
    assert.ok(seen > body.height * 0.9, `a tool opened in a low panel comes into view: ${Math.round(seen)}px of it`);
    await done(page, 'recent and view');
  }
  ok('recent colours keep their places, going back swaps, an opened tool is in view');
}

// ── Ramp ──
if (wanted('ramp')) {
  {
    const page = await open(browser, base, {});
    const first = await chips(page, 'Ramp');
    assert.equal(first.length, 5);
    assert.equal(first[2], '#c65834', 'the base is the current colour');
    await pickChip(page, 'Ramp', 4);
    assert.equal(await sent(page), first[4], 'a step is sent as it is shown');
    assert.deepEqual(await chips(page, 'Ramp'), first, 'picking a step leaves the ramp');
    await csp(page, 40, 90, 160);
    assert.equal((await chips(page, 'Ramp'))[2], '#285aa0', 'another colour starts the ramp again');
    await csp(page, 198, 88, 52);
    await type(page, 'Push', 200);
    const pushed = await chips(page, 'Ramp');
    assert.notDeepEqual(pushed, first, 'push changes the ramp');
    await type(page, 'Push', 0);
    assert.deepEqual(await chips(page, 'Ramp'), first);
    for (const [label, v] of [
      ['Hue shift', 80],
      ['Saturation', -60],
    ]) {
      await type(page, label, v);
      assert.notDeepEqual(await chips(page, 'Ramp'), first, label);
      await type(page, label, 0);
    }
    for (const [menu, item, n] of [
      ['Steps: 5', '9', 9],
      ['Steps: 9', '4', 4],
      ['Steps: 4', '5', 5],
    ]) {
      await press(page, menu);
      await press(page, item);
      assert.equal((await chips(page, 'Ramp')).length, n);
    }
    await press(page, 'Material: Cloth');
    await press(page, 'Metal');
    const metal = await chips(page, 'Ramp');
    assert.notDeepEqual(metal, first);
    await press(page, 'Light: Daylight');
    await press(page, 'Moonlight');
    assert.notDeepEqual(await chips(page, 'Ramp'), metal, 'light changes the ramp');
    await type(page, 'Temperature', 2000);
    assert.ok(await page.$('[aria-label="Light: Custom"]'), 'a typed temperature is a light of its own');
    // a curve point dragged: that step alone changes, and the base is pinned
    await press(page, 'Curves');
    const was = await chips(page, 'Ramp');
    await page.$eval('.curves', (c) => c.scrollIntoView({ block: 'center', behavior: 'instant' }));
    await wait(300);
    const at = await page.$eval('.curves circle[data-step="1"]', (c) => {
      const b = c.getBoundingClientRect();
      return [b.x + b.width / 2, b.y + b.height / 2];
    });
    await page.mouse.move(...at);
    await page.mouse.down();
    await page.mouse.move(at[0], at[1] - 25, { steps: 5 });
    await page.mouse.up();
    await wait(100);
    const now = await chips(page, 'Ramp');
    assert.deepEqual(
      now.map((c, i) => c !== was[i]),
      [false, false, false, true, false],
      'only the dragged step moved',
    );
    assert.ok(await page.$('[aria-label="Base: Pinned"]'));
    await press(page, 'Reset edited steps');
    assert.deepEqual(await chips(page, 'Ramp'), was);
    await csp(page, 10, 200, 90);
    assert.deepEqual(await chips(page, 'Ramp'), was, 'a pinned base stays');
    await press(page, 'Base: Pinned');
    await press(page, 'Follow current colour');
    assert.equal((await chips(page, 'Ramp'))[2], '#0ac85a');
    await press(page, 'Curves');
    await press(page, 'Same value');
    assert.ok((await page.$$('.alt')).length >= 5);
    await page.click('.alt');
    await wait(100);
    assert.notEqual(await sent(page), null);
    assert.equal((await chips(page, 'Ramp'))[2], await sent(page), 'a colour of the same value is the new base');
    await done(page, 'ramp');
  }
  {
    // the ramp follows the colour: its own steps as a new base, and the ramp a palette row takes
    const page = await open(browser, base, { height: 900 });
    const menu = (sel, i) =>
      page
        .evaluate(
          (s, i) =>
            document
              .querySelectorAll(s)
              [i].dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true })),
          sel,
          i,
        )
        .then(() => wait(150));
    const shade = (await chips(page, 'Ramp'))[3];
    await pickChip(page, 'Ramp', 3);
    await menu('[role=group][aria-label="Ramp"] .chip', 3);
    await press(page, 'Use as base');
    assert.equal((await chips(page, 'Ramp'))[2], shade, 'a picked step becomes the base');
    await press(page, 'Add to palette');
    await csp(page, 40, 90, 160);
    const ramp = await chips(page, 'Ramp');
    await press(page, 'Palette');
    await page.click('.krow .kx');
    await wait(150);
    await press(page, 'Replace with current ramp');
    assert.deepEqual(
      await page.$$eval('.krow .chip', (l) => l.map((c) => c.getAttribute('aria-label').slice(-7))),
      ramp,
      'the row takes the ramp as shown',
    );
    await done(page, 'ramp base');
  }
  {
    // what a hand does to it on Windows, where the window of the panel is hardly ever the active one
    const page = await open(browser, base, { width: 260, height: 900 });
    await page.evaluate(() => {
      document.hasFocus = () => false;
      dispatchEvent(new Event('blur'));
    });
    await press(page, 'Add to palette');
    const said = () => text(page, '[aria-live=polite]');
    assert.match(await said(), /^Ramp added to /);
    await wait(2800);
    assert.equal(await said(), '', 'the message goes away again, though the window is not active');

    // a swatch's menu: the right button always opens it, a click on the swatch closes it
    const swatch = await placeIn(page, '[role=group][aria-label="Ramp"] .chip:nth-child(2)');
    const at = swatch(0.5, 0.5);
    for (const time of ['first', 'second']) {
      await page.mouse.click(...at, { button: 'right' });
      await wait(100);
      assert.equal(await menuRows(page), 3, `the ${time} right click shows the menu`);
    }
    await page.mouse.click(...at);
    await wait(100);
    assert.equal(await menuRows(page), 0, 'a click on the swatch closes its menu');

    // a temperature stays as it was typed, and a wrong one is told in the panel's width
    for (const kelvin of [9000, 12000, 1000, 5432]) {
      await type(page, 'Temperature', kelvin);
      assert.equal(await page.$eval('.kelvin input', (field) => Number(field.value)), kelvin);
    }
    for (const [label, wrong] of [
      ['Temperature', 50],
      ['Push', 999],
    ]) {
      await type(page, label, wrong);
      const [width, body] = await page.$eval('.tool [role=alert]', (message) => [
        message.offsetWidth,
        [document.querySelector('.body').scrollWidth, document.querySelector('.body').clientWidth],
      ]);
      assert.ok(width > 200, `${label}: the message has the panel's width (${width}px)`);
      assert.equal(...body, `${label}: nothing runs off the side`);
      await page.keyboard.press('Escape');
      await wait(100);
    }

    // the word about a wrong number goes after the click elsewhere: under it, it would take the button away
    await type(page, 'Push', 'abc');
    assert.ok(await page.$('.slide [role=alert]'), 'Push says what is wrong');
    await page.evaluate(() => {
      window.curves = [...document.querySelectorAll('.tool button')].find((button) => button.textContent === 'Curves');
      window.curves.scrollIntoView({ block: 'center' });
    });
    const curvesAt = await page.evaluate(() => {
      const { x, y, width } = window.curves.getBoundingClientRect();
      return [x + width / 2, y + 3];
    });
    await page.mouse.click(...curvesAt, { delay: 40 });
    await wait(100);
    assert.ok(await page.$('.curves'), 'the button that was clicked does its work');
    assert.equal(await page.$('.slide [role=alert]'), null, 'and the word is gone');
    await press(page, 'Curves');
    // the curves: only the left button drags, and the base's hue point goes along with the hand
    await press(page, 'Curves');
    const curve = await placeIn(page, '.curves svg');
    const was = await chips(page, 'Ramp');
    await drag(page, curve(0.3, 0.5), curve(0.3, 0.1), 'right');
    assert.deepEqual(await chips(page, 'Ramp'), was, 'the right button drags no point');
    await page.mouse.move(...curve(0.3, 0.5));
    await page.mouse.down();
    await page.evaluate(() => {
      const svg = document.querySelector('.curves svg');
      svg.onpointermove = (event) => svg.releasePointerCapture(event.pointerId);
    });
    await page.mouse.move(...curve(0.3, 0.55));
    const lost = await chips(page, 'Ramp');
    await page.mouse.move(...curve(0.3, 0.1), { steps: 5 });
    assert.deepEqual(await chips(page, 'Ramp'), lost, 'a drag whose pointer was taken away is over');
    await page.mouse.up();
    await page.evaluate(() => (document.querySelector('.curves svg').onpointermove = null));
    await press(page, 'Hue');
    await drag(page, curve(0.5, 0.5), curve(0.5, 0.8));
    const point = await page.$eval('.curves circle[data-step="0"]', (dot) => Number(dot.getAttribute('cy')) / 130);
    assert.ok(Math.abs(point - 0.8) < 0.02, `the base's hue point is under the hand (${point})`);
    await done(page, 'ramp by hand');
  }
  ok('Ramp by hand: messages go, a swatch’s menu, typed temperatures, the curves');
  ok('Ramp: follow, pin, push, hue shift, saturation, steps, material, light, temperature, curves, same value');
}

// ── Mix ──
if (wanted('mix')) {
  {
    const page = await open(browser, base, {});
    await press(page, 'Mix');
    const lab = await chips(page, 'Gradient');
    assert.equal(lab[0], '#c65834');
    assert.equal(lab.at(-1), '#ffe8aa');
    await press(page, 'Mode: OKLab');
    await press(page, 'Paint');
    const paint = await chips(page, 'Gradient');
    assert.equal(paint[0], lab[0]);
    assert.equal(paint.at(-1), lab.at(-1));
    assert.notEqual(paint[2], lab[2], 'paint mixes its own way');
    const bar = await placeIn(page, '.gbar');
    await page.mouse.move(...bar(0.2, 0.5));
    await page.mouse.down();
    for (let step = 1; step <= 6; step++) {
      await page.mouse.move(...bar(0.2 + step / 12, 0.5));
      await wait(20); // moves that reach the page within one frame count as one
    }
    await page.mouse.up();
    await wait(80);
    assert.ok((await calls(page, 'setColor')).length >= 4, 'dragging the bar mixes live');
    assert.deepEqual(await chips(page, 'Gradient'), paint, 'and the ends stay');
    const mixed = await sent(page);
    for (const [sel, what] of [
      ['.gbar', 'bar'],
      ['.gmid', 'midpoint'],
    ]) {
      const place = await placeIn(page, sel);
      await drag(page, place(0.8, 0.5), place(0.3, 0.5), 'right');
      assert.equal(await sent(page), mixed, `the right button mixes nothing on the ${what}`);
      assert.deepEqual(await chips(page, 'Gradient'), paint, `and leaves the ${what} where it is`);
    }
    await press(page, 'Paint recipe');
    await press(page, '3 paints');
    await wait(3500);
    assert.ok((await page.$$('.recipe')).length >= 1, 'paint recipes for the colour');
    assert.match(await text(page, '.recipe'), /\d+ [A-Z].*ΔE/);
    const tubes = await topOf(page, '.tubes');
    while (await page.$('.tubes [aria-pressed=true]'))
      await page.$eval('.tubes [aria-pressed=true]', (el) => el.click());
    await wait(500);
    assert.equal((await page.$$('.recipe')).length, 0, 'no paints, no recipes');
    assert.equal(await topOf(page, '.tubes'), tubes, 'the paints stay under the pointer when the recipes change');
    await done(page, 'mix');
  }
  {
    const page = await open(browser, base, {});
    await page.click('.phex input');
    await page.keyboard.type('2040ff');
    await page.keyboard.press('Enter');
    await press(page, 'Mix');
    assert.equal((await chips(page, 'Gradient'))[0], '#2040ff', 'it starts at the colour on the wheel');
    await done(page, 'mix from a colour the program has not reported yet');
  }
  ok('Mix: screen and paint gradients, live bar, paint recipes');
}

// ── Harmony ──
if (wanted('harmony')) {
  {
    const page = await open(browser, base, {});
    await press(page, 'Harmony');
    const triad = await chips(page, 'Triad');
    await pickChip(page, 'Triad', 1);
    assert.equal(await sent(page), triad[1]);
    assert.deepEqual(await chips(page, 'Triad'), triad, 'the harmony stays on its base');
    await done(page, 'harmony');
  }
  {
    const page = await open(browser, base, { width: 180 });
    await press(page, 'Harmony');
    const widths = await page.$$eval('.hrow .chip', (all) => all.map((chip) => chip.getBoundingClientRect().width));
    assert.ok(Math.min(...widths) >= 24, `a swatch is wide enough to hit in a narrow panel: ${Math.min(...widths)}`);
    await done(page, 'harmony, narrow');
  }
  ok('Harmony: picks, stays on its base, wide enough to hit');
}

// ── Light ──
if (wanted('light')) {
  {
    const page = await open(browser, base, {});
    await press(page, 'Light');
    const zone = (i) => page.$$eval('.zone', (z, i) => z[i].querySelector('i').style.background, i);
    assert.equal((await page.$$('.zone')).length, 7);
    const core = await zone(3);
    const px = () => page.$eval('.ball', (c) => c.getContext('2d').getImageData(140, 140, 1, 1).data.join());
    for (let i = 0; i < 40 && (await px()) === '0,0,0,0'; i++) await wait(50); // on a busy machine it comes a moment later
    assert.notEqual(await px(), '0,0,0,0', 'the ball is painted');
    await page.evaluate(() => document.querySelectorAll('.zone')[3].click());
    await wait(80);
    assert.equal(await zone(3), core, 'picking a zone leaves the light where it is');
    const marked = () =>
      page.$$eval('.zone', (all) => all.flatMap((zone, at) => (zone.ariaPressed === 'true' ? [at] : [])));
    assert.deepEqual(await marked(), [3], 'and marks it');
    const zoneSent = await sent(page);
    const ball = await placeIn(page, '.ball');
    await page.mouse.click(...ball(0.4, 0.35), { button: 'right' });
    await wait(80);
    assert.equal(await sent(page), zoneSent, 'the right button takes nothing from the ball');
    await type(page, 'Fill', 90);
    assert.notEqual(await zone(3), core, 'more fill lifts the core shadow');
    await press(page, 'Reset strengths');
    assert.equal(await zone(3), core);
    // Cloth takes a while to light: the button must not wait for it
    await press(page, 'Object');
    const shown = await page.evaluate(async () => {
      let drawn = false;
      const put = CanvasRenderingContext2D.prototype.putImageData;
      CanvasRenderingContext2D.prototype.putImageData = function (...image) {
        drawn = true;
        put.apply(this, image);
      };
      const cloth = [...document.querySelectorAll('.tool button')].find((button) => button.textContent === 'Cloth');
      cloth.click();
      await new Promise(requestAnimationFrame);
      const first = { chosen: cloth.ariaChecked, drawn };
      await new Promise((resolve) => setTimeout(resolve, 1500));
      return { first, drawn };
    });
    assert.deepEqual(shown.first, { chosen: 'true', drawn: false }, 'the button shows the press before the picture');
    assert.ok(shown.drawn, 'and the picture follows');
    await done(page, 'light');
  }
  ok('Light: seven zones, the ball, strengths');
}

// ── Palette: keep, export, import ──
if (wanted('palette')) {
  {
    const page = await open(browser, base, {});
    const ramp = await chips(page, 'Ramp');
    await press(page, 'Add to palette');
    await press(page, 'Palette');
    await press(page, 'Add colour');
    const p = await kept(page, 'palettes');
    assert.equal(p.list[0].rows.length, 2);
    const name = p.list[0].rows[0].name;
    assert.deepEqual(await chips(page, name), ramp);
    const FORMATS = [
      ['Clip Studio', 'aco'],
      ['Illustrator', 'ase'],
      ['Krita', 'kpl'],
      ['GIMP', 'gpl'],
      ['Procreate', 'swatches'],
      ['Hex list', 'hex'],
    ];
    const files = {};
    for (const [label, ext] of FORMATS) {
      await press(page, 'Save as');
      await press(page, label);
      const [n, , data] = (await calls(page, 'save')).at(-1);
      assert.equal(n, `Palette 1.${ext}`);
      files[ext] = data;
    }
    // each format the panel reads comes back with the same colours
    const dir = mkdtempSync(path.join(tmpdir(), 'okpicker-'));
    for (const ext of ['aco', 'ase', 'kpl', 'gpl', 'swatches', 'hex']) {
      const f = path.join(dir, `Back ${ext}.${ext}`);
      writeFileSync(f, Buffer.from(files[ext], 'base64'));
      await (await page.$('input[type=file]')).uploadFile(f);
      await wait(400);
      const s = await kept(page, 'palettes');
      const now = s.list.find((x) => x.id === s.at);
      const got = await page.$$eval('.krow .chip', (c) => c.map((x) => x.getAttribute('aria-label').slice(-7)));
      for (const hex of ramp) assert.ok(got.includes(hex), `${ext}: ${hex} came back (${now.name}: ${got})`);
    }
    await page.evaluate(() => window.cspPicker.onPaste('Ember: #e8643c, rgb(20, 40, 60)\n#abc'));
    await wait(150);
    assert.ok(
      (await page.$$eval('.krow .chip', (c) => c.map((x) => x.title))).some((t) => t.startsWith('Ember')),
      'pasted colours keep their names',
    );
    // an image, through the host's file message as Android sends it
    const png = await page.evaluate(() => {
      const c = document.createElement('canvas');
      c.width = c.height = 40;
      const x = c.getContext('2d');
      x.fillStyle = '#d02020';
      x.fillRect(0, 0, 20, 40);
      x.fillStyle = '#2040d0';
      x.fillRect(20, 0, 20, 40);
      return c.toDataURL('image/png').split(',')[1];
    });
    await page.evaluate((b) => window.cspPicker.onFile('picture.png', b), png);
    await wait(500);
    const from = await page.$$eval('.krow .chip', (c) => c.map((x) => x.getAttribute('aria-label').slice(-7)));
    assert.ok(from.length >= 2 && from.some((h) => /^#[cd]/.test(h)), 'colours from an image: ' + from);
    const count = (await kept(page, 'palettes')).list.length;
    await page.evaluate(() => {
      window.cspPicker.onFile('broken.ase', btoa('nothing'));
      window.cspPicker.onPaste('no colours here at all');
    });
    await wait(200);
    assert.equal((await kept(page, 'palettes')).list.length, count, 'a bad file makes no palette');
    assert.ok(
      await page.evaluate(() => document.body.textContent.includes('No colours in the text')),
      'and text without colours says so',
    );
    // a ramp opens again as a ramp; removal has an undo
    await press(page, 'Palette: picture');
    await press(page, 'Palette 1');
    await press(page, `${name} options`);
    await press(page, 'Edit in Ramp');
    assert.equal(await text(page, '[role=tab][aria-selected=true]'), 'Ramp');
    assert.deepEqual(await chips(page, 'Ramp'), ramp);
    await press(page, 'Palette');
    await press(page, `${name} options`);
    await press(page, 'Remove');
    assert.equal((await page.$$('.krow')).length, 1);
    await press(page, 'Undo');
    assert.equal((await page.$$('.krow')).length, 2);
    await press(page, 'Palette options');
    await press(page, 'Rename');
    await page.keyboard.type('Forest');
    await page.keyboard.press('Enter');
    await wait(100);
    assert.ok(await page.$('[aria-label="Palette: Forest"]'));
    assert.deepEqual(page.errors, []);
    // Check and Vary on it
    await press(page, 'Check');
    assert.equal((await page.$$('.checkrow')).length, 5);
    await press(page, 'Vary');
    assert.equal((await page.$$('.cell')).length, 6);
    const seed = (await page.$$eval('.cell', (c) => c.map((x) => x.innerHTML))).join();
    await press(page, 'New');
    assert.notEqual((await page.$$eval('.cell', (c) => c.map((x) => x.innerHTML))).join(), seed);
    await press(page, 'More like this');
    assert.ok(
      await page.evaluate(() => [...document.querySelectorAll('button')].some((b) => b.textContent === 'Back')),
    );
    await press(page, 'Save as palette');
    const v = await kept(page, 'palettes');
    assert.equal(v.at, v.list.at(-1).id, 'the variation is the open palette');
    await press(page, 'Subjects');
    await press(page, 'Skin');
    await press(page, 'Foliage');
    await press(page, 'Make ramps');
    const m = await kept(page, 'palettes');
    assert.deepEqual(
      m.list.at(-1).rows.map((r) => r.ramp.material),
      ['skin', 'foliage'],
    );
    // Layers over those two
    await press(page, 'Layers');
    await wait(900);
    const rows = await page.$$eval('.layer .lname b', (e) => e.map((x) => x.textContent));
    assert.ok(
      ['Rim', 'Mood', 'Light', 'Shadow'].every((r) => rows.includes(r)),
      String(rows),
    );
    await press(page, 'Copy');
    assert.match((await calls(page, 'copy')).at(-1)[0], /Shadow: Multiply #[0-9A-F]{6} at \d+%/);
    await done(page, 'palette');
  }
  ok('Palette: keep, six formats out and in, paste, image, edit, undo, rename');
  ok('Check, Vary and Layers over a palette');
}

// ── toasts in a palette: the canvas has the focus, so nothing about them may wait for it ──
if (wanted('toasts')) {
  const page = await open(browser, base, { width: 260, height: 520, dsf: 1 });
  await page.evaluate(() => {
    Document.prototype.hasFocus = () => false;
    dispatchEvent(new Event('blur'));
  });
  const toasts = () =>
    page.$$eval('.toasts > :not([data-leaving])', (all) =>
      all.filter((el) => getComputedStyle(el).visibility === 'visible').map((el) => el.textContent),
    );
  const undo = async () => {
    await page.evaluate(() => {
      const shown = [...document.querySelectorAll('.toasts button')].filter(
        (button) => button.textContent === 'Undo' && getComputedStyle(button).visibility === 'visible',
      );
      shown[0].click();
    });
    await wait(150);
  };
  const rowCount = () => page.$$eval('.krow', (all) => all.length);
  const remove = async () => {
    await page.$eval('.krow .kx', (button) => button.click());
    await wait(80);
    await press(page, 'Remove');
  };
  await press(page, 'Add to palette');
  await press(page, 'Palette');
  for (const colour of [
    [10, 90, 200],
    [200, 90, 10],
  ]) {
    await csp(page, ...colour);
    await press(page, 'Add colour');
  }
  await remove();
  await remove();
  assert.deepEqual(await toasts(), ['Colours removedUndo'], 'one toast at a time, and no Ctrl+Z: that is the canvas');
  await page.$$eval('.toasts > *', (all) =>
    all.forEach((el) => el.setAttribute('style', el.getAttribute('style').replace(': ', ':'))),
  );
  assert.deepEqual(await toasts(), ['Colours removedUndo'], 'also where the web view writes its style without a space');
  const seen = page.evaluate(async () => {
    let most = 0;
    for (const end = performance.now() + 400; performance.now() < end;) {
      await new Promise(requestAnimationFrame);
      const shown = [...document.querySelectorAll('.toasts > *')].filter(
        (toast) => getComputedStyle(toast).visibility === 'visible',
      );
      most = Math.max(most, shown.length);
    }
    return most;
  });
  await undo();
  assert.equal(await seen, 1, 'nor does one on its way out lie over the one that shows');
  assert.equal(await rowCount(), 1);
  await undo();
  assert.equal(await rowCount(), 2, 'the one before is still to be had');
  await remove();
  await remove();
  await undo();
  await page.evaluate(() => document.querySelector('.body').scrollTo(0, 1e5));
  await wait(100);
  await page.click('[aria-label="Palette options"]', { delay: 60 });
  await wait(300);
  assert.deepEqual(await toasts(), [], 'going on with something else after an Undo, the offer before it is gone');
  assert.ok(await page.$('[role=menu]'), 'and the menu that was opened stays, although the room for the offer goes');
  await page.keyboard.press('Escape');
  await wait(200);
  await remove();
  await csp(page, 90, 200, 10);
  await press(page, 'Add colour');
  await wait(150);
  assert.ok(
    !(await toasts()).some((words) => words.includes('Undo')),
    'Undo would take the colour added since along: it is no longer offered',
  );

  await remove();
  const covered = () =>
    page.evaluate(() => {
      document.querySelector('.body').scrollTo(0, 1e5);
      const button = [...document.querySelectorAll('.tool .gbtn')].at(-1).getBoundingClientRect();
      return button.bottom > document.querySelector('.toasts > :last-child').getBoundingClientRect().top;
    });
  await wait(200);
  assert.equal((await toasts()).length, 1);
  assert.equal(await covered(), false, 'the last button can be scrolled clear of a toast');
  await wait(8400);
  assert.deepEqual(await toasts(), [], 'it goes by itself although the window is not active');
  await done(page, 'toasts');

  // two rows are gone, and Dismiss says that is fine: the offer before it would bring back both
  const other = await open(browser, base, { width: 260, height: 520, dsf: 1 });
  await press(other, 'Add to palette');
  await press(other, 'Palette');
  await csp(other, 10, 90, 200);
  await press(other, 'Add colour');
  for (let row = 0; row < 2; row++) {
    await other.$eval('.krow .kx', (button) => button.click());
    await wait(80);
    await press(other, 'Remove');
  }
  await other.click('.toasts > :last-child [aria-label=Dismiss]', { delay: 40 });
  await wait(300);
  const left = await other.$$eval('.toasts > :not([data-leaving])', (all) => all.map((el) => el.textContent));
  assert.ok(!left.some((words) => words.includes('Undo')), `Dismiss leaves no older offer behind: ${left}`);
  await done(other, 'dismissed');
  ok('toasts: one at a time, gone after 8 s without the focus, Undo only while nothing else has changed');
}
// ── a message never takes the place of what is being pressed: Compact ends right below Add to palette ──
if (wanted('messages')) {
  const page = await open(browser, base, { q: 'compact=1', width: 220, height: 640, dsf: 1 });
  const messages = () => page.$$eval('.toasts > :not([data-leaving])', (all) => all.length);
  const rowsKept = async () => (await kept(page, 'palettes')).list[0].rows.length;
  /** the window as low as it can be with this button whole */
  const upTo = async (words) => {
    const bottom = await page.evaluate((start) => {
      const button = [...document.querySelectorAll('.tool .gbtn')].find((el) => el.textContent.startsWith(start));
      return button.getBoundingClientRect().bottom + document.querySelector('.body').scrollTop;
    }, words);
    await page.setViewport({ width: 220, height: Math.ceil(bottom) + 8, deviceScaleFactor: 1 });
    await wait(100);
    return page.evaluate((start) => {
      const button = [...document.querySelectorAll('.tool .gbtn')].find((el) => el.textContent.startsWith(start));
      const box = button.getBoundingClientRect();
      return [box.x + box.width / 2, box.y + box.height / 2];
    }, words);
  };
  await press(page, 'Ramp');
  const add = await upTo('Add to palette');
  const under = (x, y) => page.evaluate((left, top) => document.elementFromPoint(left, top).textContent, x, y);
  await page.mouse.click(...add, { delay: 40 });
  await wait(400);
  assert.equal(await messages(), 1);
  assert.equal(await under(...add), 'Add to palette', 'the message leaves the button in sight');
  await page.mouse.click(...add, { delay: 40 });
  assert.equal(await rowsKept(), 2, 'and a second press counts');
  await wait(3000);
  assert.equal(await messages(), 0, 'it goes although the mouse rests where it was pressed');

  // one with Undo stays longer: only its buttons take the mouse
  await press(page, 'Palette');
  await upTo('Add colour');
  await page.click('.krow .kx', { delay: 40 });
  await wait(80);
  await press(page, 'Remove');
  await wait(300);
  const parts = await page.$eval('.toasts > :last-child', (el) =>
    [el.querySelector('span'), ...el.querySelectorAll('button')].map((part) => {
      const box = part.getBoundingClientRect();
      return !!document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2).closest('.toasts');
    }),
  );
  assert.deepEqual(parts, [false, true, true], 'its words let a press through, Undo and Dismiss do not');
  await page.click('.toasts > :last-child button', { delay: 40 });
  assert.equal(await rowsKept(), 2, 'Undo');

  // after a row of a menu it is the button of the menu that stays clear
  await page.setViewport({ width: 220, height: 640, deviceScaleFactor: 1 });
  const menuButton = () =>
    page.$eval('.tool [aria-label="Palette options"]', (el) => {
      const box = el.getBoundingClientRect();
      const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
      return { x, y, bottom: box.bottom, clear: el.contains(document.elementFromPoint(x, y)) };
    });
  await page.setViewport({ width: 220, height: Math.ceil((await menuButton()).bottom) + 8, deviceScaleFactor: 1 });
  await wait(100);
  const opener = await menuButton();
  await page.mouse.click(opener.x, opener.y, { delay: 40 });
  await wait(150);
  const row = await page.evaluate(() => {
    const remove = [...document.querySelectorAll('.pmenu [data-index]')].find(
      (el) => el.textContent === 'Remove palette',
    );
    const box = remove.getBoundingClientRect();
    return [box.x + box.width / 2, box.y + box.height / 2];
  });
  await page.mouse.click(...row, { delay: 40 });
  await wait(400);
  assert.equal(await messages(), 1, 'removing a palette can be undone');
  assert.ok((await menuButton()).clear, 'the message leaves the button of the menu in sight');
  await page.setViewport({ width: 220, height: 46, deviceScaleFactor: 1 });
  await wait(300);
  const resized = await page.$eval('.toasts > :last-child', (el) => el.getBoundingClientRect().toJSON());
  assert.ok(resized.top >= 0 && resized.bottom <= 46, `it stays in a window made smaller: ${resized.top}`);
  await page.click('.toasts > :last-child button', { delay: 40 });
  await wait(400);

  // a window too low for a message above the button keeps it at the bottom, whole
  await page.setViewport({ width: 220, height: 460, deviceScaleFactor: 1 });
  await press(page, 'Ramp');
  await page.setViewport({ width: 220, height: 46, deviceScaleFactor: 1 });
  await wait(100);
  const low = await page.evaluate(() => {
    const button = [...document.querySelectorAll('.tool .gbtn')].find((el) =>
      el.textContent.startsWith('Add to palette'),
    );
    button.scrollIntoView({ block: 'end' });
    const box = button.getBoundingClientRect();
    return [box.x + box.width / 2, box.y + box.height / 2];
  });
  await wait(100);
  await page.mouse.click(...low, { delay: 40 });
  await wait(400);
  const message = await page.$eval('.toasts > :last-child', (el) => el.getBoundingClientRect().toJSON());
  assert.ok(
    message.top >= 0 && message.bottom <= 46,
    `the message is in the window: ${message.top} to ${message.bottom}`,
  );
  await done(page, 'messages');
  ok('messages: clear of the button that was pressed, no press lost, gone under a resting mouse');

  // the hint at the bottom of a low panel lies over the eyedropper that was just pressed
  const small = await open(browser, base, { q: 'docked=1', width: 230, height: 640, dsf: 1 });
  const dropper = () =>
    small.$eval('[aria-label="Eyedropper"]', (el) => {
      const box = el.getBoundingClientRect();
      return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    });
  await small.setViewport({ width: 230, height: 160, deviceScaleFactor: 1 });
  await wait(200);
  await small.$eval('[aria-label="Eyedropper"]', (el) => el.scrollIntoView({ block: 'end' }));
  const { x, y } = await dropper();
  await small.mouse.click(x, y, { delay: 40 });
  await wait(200);
  const hint = await small.$eval('.status', (el) => el.getBoundingClientRect().top);
  assert.ok(hint < y, 'the hint covers the button');
  await small.mouse.click(x, y, { delay: 40 });
  await wait(100);
  assert.deepEqual(await calls(small, 'eyedropper'), [[true], [false]], 'a second press on it ends the pick');
  await done(small, 'hint');
  ok('the hint at the bottom lets a press through to the button under it');
}
// ── Check on a palette, Suggest, and what a colour can be told ──
if (wanted('check')) {
  {
    const page = await open(browser, base, { height: 1000 });
    await press(page, 'Check');
    assert.equal((await page.$$('.pair2')).length, 0, 'the steps of a ramp are close on purpose');
    await press(page, 'Palette');
    await page.evaluate(() => window.cspPicker.onPaste('#c65834 #4a7a3a #3a6ea5 #8a5a9a'));
    await wait(150);
    const got = () => page.$$eval('.krow .chip', (c) => c.map((x) => x.getAttribute('aria-label').slice(-7)));
    const was = await got();
    await press(page, 'Check');
    const bad = () =>
      page.$$eval('.checkrow', (l) =>
        l.filter((r) => r.querySelector('.pair2')).map((r) => r.querySelector('.hlbl').textContent),
      );
    assert.ok((await bad()).includes('Greyscale'), 'colours of one value are found');
    await press(page, 'Fix Greyscale');
    assert.ok(!(await bad()).includes('Greyscale'), 'and moved apart');
    for (let i = 0; i < 6 && (await page.$('[aria-label^="Fix "]')); i++) {
      await page.click('[aria-label^="Fix "]');
      await wait(80);
    }
    assert.deepEqual(await bad(), [], 'every fix holds');
    await press(page, 'Palette');
    assert.notDeepEqual(await got(), was);
    await page.evaluate(() => window.cspPicker.onPaste('#808080 #7a8180'));
    await wait(150);
    await press(page, 'Check');
    await press(page, 'Ignore Greyscale');
    assert.ok(
      await page.evaluate(() =>
        [...document.querySelectorAll('button')].some((b) => b.textContent === 'Show ignored pairs'),
      ),
    );
    await press(page, 'Print');
    assert.equal((await page.$$('.recipe')).length, 1, 'the nearest Riso ink');
    await page.click('.recipe .chip');
    await wait(80);
    assert.equal(await text(page, '.recipe small'), 'ΔE 0.0', 'the ink taken is the current colour');
    // Suggest
    await press(page, 'Palette');
    const n = (await got()).length;
    await press(page, 'Suggest');
    const some = await chips(page, 'Suggested');
    assert.equal(some.length, 5);
    await press(page, 'New');
    assert.notDeepEqual(await chips(page, 'Suggested'), some);
    // whose hues it follows: offered only with the styles where the choice changes something
    const pick = (label) =>
      page.evaluate(
        (start) => [...document.querySelectorAll('.pickbtn')].find((b) => b.ariaLabel.startsWith(start)).click(),
        label,
      );
    for (let style = 0; style < 6; style++) {
      await csp(page, 20, 200, 60);
      await pick('Style: ');
      await wait(80);
      await page.click(`.pmenu [data-index="${style}"]`);
      await wait(80);
      const offered = await page.$eval('.pickbtn[aria-label^="Hues from"]', (button) => !button.disabled);
      const follows = [];
      for (const from of offered ? [1, 0] : []) {
        await pick('Hues from: ');
        await wait(80);
        await page.click(`.pmenu [data-index="${from}"]`);
        await wait(80);
        follows.push((await chips(page, 'Suggested')).join());
      }
      assert.ok(!offered || follows[0] !== follows[1], `Hues from changes nothing in style ${style}`);
    }
    await pick('Style: ');
    await page.click('.pmenu [data-index="0"]');
    await wait(80);
    await press(page, 'Add all');
    assert.equal((await got()).length, n + 5);
    // a swatch's menu
    const swatch = async (i, ...items) => {
      await page.evaluate(
        (i) =>
          document
            .querySelectorAll('.krow .chip')
            [i].dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true })),
        i,
      );
      await wait(150);
      for (const x of items) await press(page, x);
    };
    await swatch(0, 'Rename');
    await page.keyboard.type('Moss');
    await page.keyboard.press('Enter');
    assert.equal((await kept(page, 'palettes')).list[0].rows[0].names[0], 'Moss');
    await press(page, 'Palette options');
    await press(page, 'Surround');
    await press(page, '18% grey');
    assert.ok(await page.$('.krows[data-surround=grey]'));
    await done(page, 'check');
  }
  ok('Check fixes and print; Suggest, a colour’s name, surround');
}

// ── the lit object and the still life ──
if (wanted('pictures')) {
  {
    const page = await open(browser, base, { height: 1000 });
    await press(page, 'Light');
    await press(page, 'Object');
    const px = () =>
      page.$eval('canvas.object', (c) =>
        c
          .getContext('2d')
          .getImageData(0, 0, c.width, c.height)
          .data.reduce((a, v, i) => (a * 31 + v * (i % 7)) % 1e9, 7),
      );
    const seenPx = new Set([await px()]);
    for (const b of ['Cube', 'Cloth', 'Drape', 'Crumple']) {
      await press(page, b);
      await wait(300);
      seenPx.add(await px());
    }
    await press(page, 'Finish: Material’s own');
    await press(page, 'Satin');
    await wait(300);
    seenPx.add(await px());
    await press(page, 'Shading: Smooth');
    await press(page, 'Banded');
    await wait(300);
    seenPx.add(await px());
    await type(page, 'Height', -60);
    await wait(300);
    seenPx.add(await px());
    assert.equal(seenPx.size, 8, 'every shape, fold, finish and light draws its own picture');
    await press(page, 'Sphere');
    await type(page, 'Height', 45);
    await wait(200);
    await page.click('canvas.object');
    await wait(80);
    assert.ok(await sent(page), 'a click takes the colour');
    await press(page, 'Layers');
    await wait(900);
    const still = () => page.$eval('canvas.still', (c) => c.toDataURL());
    const a = await still();
    await press(page, 'Flats');
    await wait(100);
    const b = await still();
    await press(page, 'Ramps');
    await wait(100);
    assert.ok(a !== b && b !== (await still()), 'layers, flats and ramps differ');
    await done(page, 'pictures');
  }
  ok('Light on an object, and the still life under the layers');
}

// ── Panel parts: a tool off, as a tab, pinned ──
if (wanted('parts')) {
  {
    const page = await open(browser, base, { q: 'docked=1&sheet=1' });
    const place = (tool, to) =>
      page
        .evaluate(
          (t, to) =>
            [...document.querySelector(`.sheet [role=radiogroup][aria-label="${t}"]`).children]
              .find((b) => b.textContent === to)
              .click(),
          tool,
          to,
        )
        .then(() => wait(60));
    await place('Mix', 'Off');
    await place('Ramp', 'Pinned');
    await press(page, 'Done');
    assert.deepEqual(await page.$$eval('[role=tab]', (tabs) => tabs.map((tab) => tab.textContent)), [
      'Harmony',
      'Light',
      'Layers',
      'Palette',
      'Check',
      'Vary',
    ]);
    assert.equal((await chips(page, 'Ramp')).length, 5);
    assert.ok(await page.$('[aria-label="Match value"]'));
    await done(page, 'sheet');
  }
  ok('Panel parts: a tool off, a tab, or pinned');
}

// ── a docked palette can be as small as this: menus stay whole, names and buttons stay readable ──
if (wanted('small')) {
  const openFrom = async (page, start) => {
    await page.$eval(`button[aria-label^="${start}"]`, (button) => button.click());
    await wait(80);
  };
  for (const width of [180, 200, 240]) {
    const page = await open(browser, base, { q: 'docked=1', width, height: 180, dsf: 1 });
    const sideways = () => page.$eval('.pmenu', (el) => [el.getBoundingClientRect().right, innerWidth]);
    const escape = async () => {
      await page.keyboard.press('Escape');
      await wait(50);
    };
    await press(page, 'Palette');
    await press(page, 'Add colour');
    for (const button of ['Palette: ', 'Save as', 'Palette options', 'Match value', 'Colours options']) {
      await openFrom(page, button);
      const [right, room] = await sideways();
      assert.ok(right <= room, `${button} at ${width}px: the menu ends at ${right}`);
      await escape();
    }

    // the tail of a scroll that was still running at the click does not close the menu; scrolling its button away does
    await openFrom(page, 'Palette options');
    await page.$eval('.body', (body) => body.dispatchEvent(new Event('scroll')));
    await wait(50);
    assert.ok(await page.$('.pmenu'), 'the menu stays although a scroll is just ending');
    await page.$eval('.body', (body) => body.scrollBy(0, body.scrollTop > 100 ? -100 : 100));
    await wait(150);
    assert.ok(!(await page.$('.pmenu')), 'the menu goes with its button');

    // the last row in sight is half cut off: the list must not move away under a pointer on its way to it
    await openFrom(page, 'Palette menu');
    await press(page, 'Copy as');
    const edge = await page.$eval('.pmenu', (el) => {
      const bottom = el.getBoundingClientRect().bottom - 6;
      const cutOff = [...el.querySelectorAll('[data-index]')].find(
        (row) => row.getBoundingClientRect().bottom > bottom,
      );
      el.scrollTop += cutOff.getBoundingClientRect().top - bottom + 6;
      return bottom - 2;
    });
    const under = () =>
      page.evaluate((top) => document.elementFromPoint(90, top).closest('[data-index]').textContent, edge);
    const aimedAt = await under();
    await page.mouse.move(90, edge - 3);
    await page.mouse.move(90, edge);
    await wait(80);
    assert.equal(await under(), aimedAt, 'the row under the pointer stays there');
    await escape();
    await escape();

    // Panel parts: a tool's name beside its switch, and whole words on the buttons
    await openFrom(page, 'Palette menu');
    await press(page, 'Panel parts');
    await press(page, 'Sliders');
    const hidden = await page.$$eval('.sheet .ptool > span, .sheet .cbtn', (all) =>
      all.filter((el) => el.scrollWidth > el.clientWidth).map((el) => el.textContent),
    );
    assert.deepEqual(hidden, [], `Panel parts at ${width}px`);
    const clear = await page.evaluate(() => {
      document.querySelector('.sheet').scrollTo(0, 400);
      const row = document.querySelector('[data-part="numbers"]');
      row.scrollIntoView({ block: 'nearest' });
      return row.getBoundingClientRect().top - document.querySelector('.sheethead').getBoundingClientRect().bottom;
    });
    assert.ok(clear >= 0, `a row that comes into view is not under the head of Panel parts (${clear})`);
    await done(page, `small ${width}`);
  }
  ok('menus and Panel parts in a small docked palette');

  // floating, the scroll bar and the grip on the window's edge are both to be had
  const page = await open(browser, base, { width: 260, height: 400, dsf: 1 });
  const SCROLL_BAR = 8;
  const inBar = await page.evaluate((bar) => {
    const box = document.querySelector('.body').getBoundingClientRect();
    return document.elementFromPoint(box.right - bar / 2, box.top + 60).className;
  }, SCROLL_BAR);
  assert.equal(inBar, 'body', 'the middle of the scroll bar is not under the grip');
  assert.equal(await page.evaluate(() => document.elementFromPoint(innerWidth - 2, 200).className), 'grip');
  await done(page, 'scroll bar');
  ok('the scroll bar is clear of the grip');
}

// ── nothing runs off the side at the narrowest widths ──
const lowForAFinger = (page) =>
  page.$$eval('.tool button', (all) => {
    const FINGER = 26;
    return all
      .map((el) => ({ name: el.ariaLabel || el.textContent, height: Math.round(el.getBoundingClientRect().height) }))
      .filter(({ height }) => height > 0 && height < FINGER)
      .map(({ name, height }) => `"${name}" ${height}px`);
  });

if (wanted('widths')) {
  for (const [q, width] of [
    ['docked=1', 180],
    ['compact=1', 200],
    ['', 220],
    ['platform=android', 260],
    ['platform=android&compact=1', 200],
    ['platform=android&density=large', 280],
  ]) {
    const page = await open(browser, base, { q, width, height: 900 });
    const cut = await page.$$eval('[role=tab]', (l) =>
      l.filter((e) => e.scrollWidth > e.clientWidth).map((e) => e.textContent),
    );
    if (cut.length) {
      console.log(`tabs too narrow: ${q} ${width}px: ${cut}`);
      process.exitCode = 1;
    }
    for (const [t, sub] of [
      ['Ramp'],
      ['Mix'],
      ['Harmony'],
      ['Light'],
      ['Light', 'Object'],
      ['Layers'],
      ['Palette'],
      ['Palette', 'Suggest'],
      ['Check'],
      ['Check', 'Print'],
      ['Vary'],
    ]) {
      if ((await page.evaluate(() => document.querySelector('[role=tab][aria-selected=true]')?.textContent)) !== t)
        await press(page, t);
      if (sub) {
        await press(page, sub);
        await wait(150);
      }
      const over = await page.evaluate(() => {
        const b = document.querySelector('.body'),
          r = b.getBoundingClientRect();
        const wider = (half) => half.matches('.gswitch button') && half.scrollWidth > half.clientWidth + 1;
        return [...b.querySelectorAll('.tool *')]
          .filter((e) => e.getBoundingClientRect().right > r.right + 1 || wider(e))
          .map((e) => `${e.className || e.tagName} "${e.textContent.slice(0, 20)}"`)
          .slice(0, 3);
      });
      if (over.length) {
        console.log(`over the side: ${q} ${width}px ${t} ${sub ?? ''}: ${over}`);
        process.exitCode = 1;
      }
      if (q.includes('android')) {
        const low = await lowForAFinger(page);
        if (low.length) {
          console.log(`too low for a finger: ${q} ${width}px ${t} ${sub ?? ''}: ${low}`);
          process.exitCode = 1;
        }
      }
    }
    await done(page, q);
  }
  if (!process.exitCode) ok('no tool runs off the side at the narrowest widths');
}

await browser.close();
srv.close();
