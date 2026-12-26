// What a newcomer needs to see and find without help (the usability review of 2026-12-25).
//   node panel/check/use.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { launch, open, press, serve, wait } from './lib.mjs';

const { srv, base } = await serve();
const browser = await launch();
const SETTLED = 1100; // a colour is in Recent once it has stayed a moment
const TABS_REST = 320; // a press this long after the last is no double click
const SLOW = 700; // ms: longer than the browser's long press
const FINGERTIP = 12; // half of what it covers of the screen, in CSS px
const ORANGE = [198, 88, 52];
const BLUE = [40, 90, 200];

/** the panel as its host opens it; `state` is the page's query (docked=1, platform=android) */
async function panel({ state = '', ...options }) {
  const context = await browser.createBrowserContext();
  const page = await open(context, base, { q: state, dsf: 1, ...options }); // eslint-disable-line id-length -- the name open() has for it
  await wait(SETTLED);
  return page;
}
const reported = async (page, [r, g, b]) => {
  await page.evaluate((c) => window.cspPicker.onCspColor({ ...c, index: 0, canSet: true }), { r, g, b });
  await wait(SETTLED);
};
/** the colour an element is filled with, as sRGB bytes: the page writes its colours as oklch() */
const background = (page, selector) =>
  page.$eval(selector, (element) => {
    const ink = document.createElement('canvas').getContext('2d');
    ink.fillStyle = getComputedStyle(element).backgroundColor;
    ink.fillRect(0, 0, 1, 1);
    return [...ink.getImageData(0, 0, 1, 1).data].slice(0, 3);
  });
async function filledWith(page, selector, wanted, why) {
  const got = await background(page, selector);
  assert.ok(
    got.every((part, i) => Math.abs(part - wanted[i]) <= 1),
    `${why}: ${got} for ${wanted}`,
  );
}
const sent = (page) =>
  page.evaluate(() => window.__bridgeCalls.filter((call) => call.fn === 'setColor').map((call) => call.args.join()));
const clickAt = async (page, selector) => {
  const box = await (await page.$(selector)).boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await wait(200);
};
const middleOfCard = (card) => `.cell:nth-child(${card}) .strip i:nth-child(3)`;
const coloursOfCard = (page, card) =>
  Promise.all([1, 2, 3, 4, 5].map((step) => background(page, `.cell:nth-child(${card}) .strip i:nth-child(${step})`)));
const furthest = (one, other) => Math.max(...one.map((part, i) => Math.abs(part - other[i])));
const menuRows = (page) => page.$$eval('.pmenu [role^=menuitem]', (rows) => rows.map((row) => row.textContent.trim()));

/** a double click on a tab is one press, and does not press what has come under the pointer by then */
async function twiceOnEveryTab(size) {
  const page = await panel(size);
  for (const tab of await page.$$('.tabs [role=tab]')) {
    const now = () => tab.evaluate((element) => `${element.textContent} ${element.getAttribute('aria-selected')}`);
    for (const first of ['opens', 'closes']) {
      await tab.evaluate((element) => element.scrollIntoView({ block: 'center' }));
      const box = await tab.boundingBox();
      const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
      const [was, colours] = [await now(), (await sent(page)).length];
      await page.mouse.click(x, y);
      await wait(70);
      await page.mouse.click(x, y);
      await wait(TABS_REST);
      assert.notEqual(await now(), was, `the first press ${first} it`);
      assert.equal(
        (await sent(page)).length,
        colours,
        `${was}, the first press ${first} it: the second picked a colour`,
      );
    }
  }
}

/** a menu lies on its button in a low panel: a double click there must not choose a line of it */
async function twiceOnMenuButtons() {
  const page = await panel({ state: 'docked=1', width: 240, height: 320 });
  await press(page, 'Ramp');
  const buttons = () => page.$$eval('.tool [aria-haspopup]', (all) => all.map((button) => button.textContent));
  const before = await buttons();
  assert.ok(before.length > 3, String(before));
  for (const button of await page.$$('.tool [aria-haspopup]')) {
    await button.evaluate((element) => element.scrollIntoView({ block: 'center' }));
    const box = await button.boundingBox();
    const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
    await page.mouse.click(x, y);
    await wait(70);
    await page.mouse.click(x, y);
    await wait(TABS_REST);
    assert.ok(await page.$('.pmenu'), 'the menu stays open');
    await page.keyboard.press('Escape');
    await wait(100);
  }
  assert.deepEqual(await buttons(), before);
}

/** the oldest web view the panel runs in (build.mjs) has none of these: whatever they colour would be missing */
async function nothingTooNew() {
  const css = readFileSync(new URL('../dist/assets/app.css', import.meta.url), 'utf8');
  const found = css.match(/color-mix\([^;]*|light-dark\([^;]*|\bfrom var\([^;]*/g) ?? [];
  assert.deepEqual(found, []);
}

/** a finger meets the same spot less exactly than a mouse */
async function twiceWithAFinger() {
  const page = await panel({ state: 'platform=android', width: 300, height: 1300 });
  const tab = await page.$('.tabs [role=tab]:nth-child(2)');
  const box = await tab.boundingBox();
  const [x, y] = [box.x + box.width / 2 - 9, box.y + box.height / 2];
  await page.touchscreen.tap(x, y);
  await wait(70);
  await page.touchscreen.tap(x + 18, y + 4);
  await wait(TABS_REST);
  assert.equal(await tab.evaluate((element) => element.getAttribute('aria-selected')), 'true', 'it stays open');
}

/** Another window takes the mouse in the middle of a drag: Clip Studio does when it is made active */
const takeTheMouse = (page, selector) =>
  page.$eval(selector, (element) => {
    for (const id of [1, 2, 3]) if (element.hasPointerCapture(id)) element.releasePointerCapture(id);
  });

async function dragWithTheMouseTaken() {
  const page = await panel({ width: 260, height: 640 });
  await press(page, 'Sliders');
  const red = '.parea [data-track]';
  const box = await page.$eval(red, (element) => {
    const { x, y, width, height } = element.getBoundingClientRect();
    return { x, y: y + height / 2, width };
  });
  const value = () => page.$eval('.parea .pnums input, .parea input', (field) => Number(field.value));
  const to = (share) => page.mouse.move(box.x + box.width * share, box.y, { steps: 3 });
  await to(0.2);
  await page.mouse.down();
  await to(0.3);
  await takeTheMouse(page, red);
  await to(0.8);
  const far = await value();
  await page.mouse.up();
  await to(0.4);
  assert.ok(far > 270, `the drag goes on while the button is held: ${far} of 360`);
  assert.equal(await value(), far, 'and is over when it is let go');

  // let go where the panel cannot see it
  await to(0.8);
  await page.mouse.down();
  await to(0.7);
  await takeTheMouse(page, red);
  await page.evaluate(() => {
    const deaf = (event) => event.stopImmediatePropagation();
    addEventListener('pointerup', deaf, { capture: true, once: true });
  });
  const before = await value();
  await page.mouse.up();
  await to(0.3);
  assert.equal(await value(), before, 'let go elsewhere, nothing sticks to the mouse');
  await page.mouse.down();
  await to(0.5);
  await page.mouse.up();
  assert.ok(Math.abs((await value()) - 180) < 6, `and the next drag works: ${await value()}`);
}

/** the browser gives a finger's touch to what can be tapped near it: a small handle beside a button has to keep its own */
async function fingersOnHandles() {
  const page = await panel({ state: 'platform=android' });
  await page.setViewport({ width: 320, height: 1500, isMobile: true, hasTouch: true });
  await page.waitForSelector('.tabs [role=tab]');
  const session = await page.createCDPSession();
  const touch = (type, touchPoints) => session.send('Input.dispatchTouchEvent', { type, touchPoints });
  /** the places on the handle, across and down, from which the finger got something else */
  const lostBy = async (handle) => {
    const box = await (await page.waitForSelector(handle, { timeout: 5000 })).boundingBox();
    const lost = [];
    for (const across of [0.1, 0.3, 0.5, 0.7, 0.9]) {
      for (const down of [0.2, 0.5, 0.8]) {
        const [x, y] = [box.x + box.width * across, box.y + box.height * down];
        await touch('touchStart', [{ x, y, radiusX: FINGERTIP, radiusY: FINGERTIP }]);
        await touch('touchCancel', []);
        const kept = await page.evaluate((selector) => !!window.touched.closest(selector), handle);
        if (!kept) lost.push(`${across} across, ${down} down`);
      }
    }
    return lost;
  };
  await page.evaluate(() => addEventListener('pointerdown', (event) => (window.touched = event.target), true));
  await press(page, 'Mix');
  assert.deepEqual(await lostBy('.gmid'), [], 'the midpoint of Mix loses the finger to what is beside it');
  await press(page, 'Palette menu');
  await press(page, 'Panel parts…');
  assert.deepEqual(await lostBy('.pgrip'), [], 'the handle of a row loses the finger to what is beside it');
}

/** the host moves the window with the first finger: a second one on the title or an edge must not start that */
async function secondFingerOnTheTitle() {
  const page = await panel({ width: 260, height: 640 });
  const session = await page.createCDPSession();
  const touch = (type, ...touchPoints) => session.send('Input.dispatchTouchEvent', { type, touchPoints });
  const drags = () => page.evaluate(() => window.__bridgeCalls.filter((call) => call.fn === 'drag').length);
  const middle = async (selector, id) => {
    const box = await (await page.$(selector)).boundingBox();
    return { x: box.x + box.width / 2, y: box.y + box.height / 2, id };
  };
  const first = await middle('[data-plane]', 0);
  for (const place of ['.title .tab', '.grip[data-edge="left"]']) {
    await touch('touchStart', first);
    await touch('touchStart', first, await middle(place, 1));
    await touch('touchEnd', first);
    await touch('touchEnd');
    assert.equal(await drags(), 0, `a second finger on ${place} moves the window`);
  }
  await touch('touchStart', await middle('.title .tab', 0));
  await touch('touchEnd');
  assert.ok((await drags()) > 0, 'the first does');
}

/** Android's web view makes no click of a finger that has rested about half a second. This browser does: it is taken away. */
function loseSlowClicks() {
  let pressedAt = 0;
  addEventListener('pointerdown', (event) => (pressedAt = event.timeStamp), true);
  for (const type of ['mousedown', 'mouseup', 'click']) {
    const drop = (event) => event.isTrusted && event.timeStamp - pressedAt > 500 && event.stopImmediatePropagation();
    addEventListener(type, drop, true);
  }
}

/** a slow press counts when the finger lifts, and once, whether the browser makes a click of it or not */
async function slowPresses({ losesClicks }) {
  const page = await panel({ state: 'platform=android' });
  await page.setViewport({ width: 320, height: 1050, isMobile: true, hasTouch: true });
  if (losesClicks) await page.evaluateOnNewDocument(loseSlowClicks);
  await page.reload();
  await wait(SETTLED);
  const session = await page.createCDPSession();
  const touch = (type, ...touchPoints) => session.send('Input.dispatchTouchEvent', { type, touchPoints });
  const held = async (selector, { rest = SLOW, drift = 0 } = {}) => {
    const box = await (await page.waitForSelector(selector, { timeout: 5000 })).boundingBox();
    const at = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    await touch('touchStart', at);
    if (drift) await touch('touchMove', { x: at.x, y: at.y + drift });
    await wait(rest);
    await touch('touchEnd');
    await wait(TABS_REST);
  };
  const tab = '.tabs [role=tab]::-p-text(Mix)';
  const isOpen = () => page.$eval(tab, (element) => element.getAttribute('aria-selected') === 'true');
  for (const rest of [100, 350, SLOW]) {
    const was = await isOpen();
    await held(tab, { rest });
    assert.notEqual(await isOpen(), was, `${rest} ms on a tab: one press`);
  }
  const was = await isOpen();
  await held(tab, { drift: 30 });
  assert.equal(await isOpen(), was, 'a finger that went elsewhere presses nothing');

  await held('[aria-label="Palette menu"]');
  await held('.pmenu [role=menuitem]::-p-text(Model)');
  await held('.pmenu ::-p-text(HSL)');
  assert.equal(await page.$('.pmenu'), null, 'a row of a menu is chosen');
  assert.ok(await page.$('button::-p-text(HSL)'), 'and it is the one that was held');

  await held('.phex input');
  assert.ok(await page.$eval('.phex input', (field) => field === document.activeElement), 'a field opens');
  if (!losesClicks) return;
  await held('[aria-label="Hold hue"]');
  assert.ok(await page.$('.tip'), 'a button with a name to show shows it');
  assert.equal(
    await page.$eval('[aria-label="Hold hue"]', (button) => button.ariaPressed),
    'false',
    'and is not pressed',
  );
}

const checks = {
  'a finger on a small handle gets it': fingersOnHandles,
  'a slow press of a finger counts': () => slowPresses({ losesClicks: true }),
  'and counts once where the browser makes a click of it': () => slowPresses({ losesClicks: false }),
  'a second finger on the title moves no window': secondFingerOnTheTitle,
  'a drag goes on when another window takes the mouse': dragWithTheMouseTaken,
  'no colour the oldest web view does not know': nothingTooNew,
  'a double tap with a finger on a tab is one press': twiceWithAFinger,
  'a double click on a button with a menu opens it': twiceOnMenuButtons,
  'a double click on a tab, docked and low': () => twiceOnEveryTab({ state: 'docked=1', width: 240, height: 300 }),
  'a double click on a tab, docked': () => twiceOnEveryTab({ state: 'docked=1', width: 240, height: 420 }),
  'a double click on a tab, floating and low': () => twiceOnEveryTab({ width: 260, height: 420 }),
  'a double click on a tab, floating': () => twiceOnEveryTab({ width: 260, height: 1050 }),
  'a double click on a tab, on the tablet': () =>
    twiceOnEveryTab({ state: 'platform=android', width: 300, height: 520 }),

  async 'docked: the patch beside the code is the current colour, and Recent is there'() {
    const page = await panel({ state: 'docked=1', width: 240, height: 300 });
    await reported(page, BLUE);
    await page.evaluate(() => {
      const field = document.querySelector('.chex input').parentElement;
      const seen = [...field.children].filter((child) => child.tagName !== 'INPUT' && child.offsetWidth > 8);
      seen[0]?.setAttribute('data-patch', '');
    });
    assert.ok(await page.$('[data-patch]'), 'no patch beside the code');
    await filledWith(page, '[data-patch]', BLUE, 'the patch');
    assert.equal((await page.$$('.recent .chip')).length, 2);
  },

  async 'Square is the usual square at the first try'() {
    const page = await panel({ width: 260, height: 640 });
    await press(page, 'Square');
    assert.deepEqual(await page.$$eval('.pnums input', (all) => all.map((field) => field.value)), ['15', '74', '78']);
  },

  async 'Vary: a press on a colour paints with it, and the cards stay'() {
    for (const [i, mode] of ['Colours', 'Light'].entries()) {
      const page = await panel({ width: 260, height: 1050 });
      await press(page, 'Vary');
      await clickAt(page, `.gswitch [role=radio]:nth-child(${i + 1})`);
      const cards = () => page.$$eval('.cell .strip', (all) => all.map((strip) => strip.innerHTML).join());
      const before = await cards();
      const colour = '.cell:nth-child(4) .strip i:nth-child(2)';
      await clickAt(page, colour);
      const got = (await sent(page)).at(-1);
      assert.ok(got, `${mode}: nothing sent`);
      await filledWith(page, colour, got.split(',').map(Number), `${mode}: the colour pressed`);
      assert.equal(await page.$eval('.cell:nth-child(4)', (card) => card.getAttribute('aria-checked')), 'true');
      assert.equal(await cards(), before, `${mode}: the cards stay`);
    }
  },

  async 'Vary starts from the current colour, whatever it is'() {
    const page = await panel({ width: 260, height: 1050 });
    await press(page, 'Vary');
    for (const [name, colour] of Object.entries({ ORANGE, BLUE, GREY: [128, 128, 128], BLACK: [0, 0, 0] })) {
      await reported(page, colour);
      const cards = await Promise.all([1, 2, 3, 4, 5, 6].map((card) => coloursOfCard(page, card)));
      assert.ok(
        cards[0].some((step) => furthest(step, colour) <= 1),
        `${name}: not in the first card, ${cards[0].join(' ')}`,
      );
      assert.equal(await page.$eval('.cell small', (caption) => caption.textContent), 'Yours');
      for (const [i, one] of cards.entries())
        for (const other of cards.slice(i + 1))
          assert.ok(
            one.some((step, k) => furthest(step, other[k]) > 8),
            `${name}: two cards alike, ${one.join(' ')} and ${other.join(' ')}`,
          );
    }
  },

  async 'Vary: a new colour starts again after More like this, also with a palette saved from it'() {
    const page = await panel({ width: 260, height: 1050 });
    await press(page, 'Vary');
    await reported(page, BLUE);
    await clickAt(page, '.cell:nth-child(3)');
    await press(page, 'More like this');
    await press(page, 'Save as palette');
    await reported(page, ORANGE);
    await filledWith(page, middleOfCard(1), ORANGE, 'the first card');
    assert.equal(await page.$eval('.cell small', (caption) => caption.textContent), 'Yours');
    await clickAt(page, '[aria-label="Vary what"] [role=radio]:nth-child(2)');
    assert.notDeepEqual(await background(page, middleOfCard(1)), ORANGE, 'the palette, when asked for');
    assert.equal(await page.$eval('.cell small', (caption) => caption.textContent), 'Yours');
    await clickAt(page, middleOfCard(2));
    const picked = (await sent(page)).at(-1).split(',').map(Number);
    await clickAt(page, '[aria-label="Vary what"] [role=radio]:nth-child(1)');
    await filledWith(page, middleOfCard(1), picked, "the colour picked from the palette's card");
  },

  async 'Mix: the left end follows the colour until it is set, and offers the recent ones'() {
    const page = await panel({ width: 260, height: 1050 });
    await press(page, 'Mix');
    await reported(page, BLUE);
    await filledWith(page, '.gend', BLUE, 'it follows');
    await clickAt(page, '.grows .chip:nth-child(3)');
    assert.notEqual((await sent(page)).at(-1), BLUE.join());
    await filledWith(page, '.gend', BLUE, 'a step picked does not move it');
    await reported(page, BLUE);
    await press(page, 'End A');
    const rows = await menuRows(page);
    assert.ok(rows.includes('Recent #c65834'), String(rows));
    await page.evaluate(() =>
      [...document.querySelectorAll('.pmenu [role^=menuitem]')]
        .find((row) => row.textContent.includes('#c65834'))
        .click(),
    );
    await reported(page, [90, 200, 90]);
    await filledWith(page, '.gend', ORANGE, 'set by hand, it stays');
  },

  async 'Panel parts: a preset can be undone, also after a second one'() {
    const page = await panel({ width: 260, height: 760 });
    await press(page, 'Palette menu');
    await press(page, 'Panel parts…');
    const on = () => page.$$eval('.prow[data-on]', (rows) => rows.map((row) => row.dataset.part).join());
    await clickAt(page, '[data-part="tints"] .pmain > *');
    const mine = await on();
    assert.match(mine, /tints/);
    await press(page, 'Minimal');
    await press(page, 'Compact');
    assert.notEqual(await on(), mine);
    await wait(200);
    await press(page, 'Undo');
    assert.equal(await on(), mine);
  },

  async 'the open tab and the chosen half of a switch are read easily'() {
    for (const state of ['', 'theme=light']) {
      const page = await panel({ state, width: 260, height: 760 });
      const contrasts = await page.evaluate(() => {
        const ink = document.createElement('canvas').getContext('2d');
        const luminance = (colour) => {
          ink.fillStyle = colour;
          ink.fillRect(0, 0, 1, 1);
          const [r, g, b] = [...ink.getImageData(0, 0, 1, 1).data].map((v) => {
            const part = v / 255;
            return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
          });
          return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        };
        return ['[role=tab][aria-selected=true]', '.gswitch [aria-checked=true]'].map((selector) => {
          const look = getComputedStyle(document.querySelector(selector));
          const [low, high] = [luminance(look.color), luminance(look.backgroundColor)].sort((a, b) => a - b);
          return (high + 0.05) / (low + 0.05);
        });
      });
      assert.ok(Math.min(...contrasts) >= 4.45, `${state || 'dark'}: ${contrasts.map((c) => c.toFixed(2))}`);
    }
  },

  async 'the tablet’s panel cuts nothing off, however narrow'() {
    for (const state of ['platform=android', 'platform=android&compact=1']) {
      const page = await panel({ state, width: 320, height: 700 });
      await reported(page, [221, 173, 218]); // a code of wide letters
      for (let width = 200; width <= 330; width += 10) {
        await page.setViewport({ width, height: 700, deviceScaleFactor: 1 });
        await wait(80);
        const cut = await page.evaluate(() => {
          const outside = [...document.querySelectorAll('.title button, .body button')].filter(
            (button) => button.getBoundingClientRect().right > innerWidth + 0.5,
          );
          const short = [...document.querySelectorAll('.body input')].filter(
            (field) => field.scrollWidth > field.clientWidth + 1,
          );
          return [...outside, ...short].map((element) => element.getAttribute('aria-label') ?? element.textContent);
        });
        assert.deepEqual(cut, [], `${state}, ${width} wide`);
      }
    }
  },
};

const failed = [];
await Promise.all(
  Object.entries(checks).map(([name, check]) =>
    check().then(
      () => console.log('ok  ', name),
      (error) => {
        failed.push(name);
        console.log('FAIL', name, '-', error.message.split('\n').slice(0, 6).join(' '));
      },
    ),
  ),
);
await browser.close();
srv.close();
process.exit(failed.length ? 1 : 0);
