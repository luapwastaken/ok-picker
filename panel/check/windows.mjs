// What Clip Studio on Windows does to the panel: it gets the focus back while the panel is in use, and it goes on
// reporting its old colour until the new one has landed. Neither may close a menu or move a slider.
import assert from 'node:assert/strict';
import { launch, open, serve, wait } from './lib.mjs';

const { srv, base } = await serve();
const browser = await launch();
const ok = (what) => console.log('ok  ', what);
const page = await open(browser, base, {
  saved: { settings: { pickerStyle: 'sliders', pickerModel: 'rgb' } },
  width: 260,
  height: 520,
  dsf: 1,
});
const calls = (fn) =>
  page.evaluate((name) => window.__bridgeCalls.filter((call) => call.fn === name).map((call) => call.args[0]), fn);
const forget = () => page.evaluate(() => (window.__bridgeCalls.length = 0));
const middle = (find, arg) =>
  page
    .evaluateHandle(find, arg)
    .then((handle) => handle.asElement())
    .then(async (el) => {
      await el.evaluate((node) => node.scrollIntoView({ block: 'center' }));
      const box = await el.boundingBox();
      return [box.x + box.width / 2, box.y + box.height / 2, box];
    });
const byWords = (words) =>
  middle(
    (start) =>
      [...document.querySelectorAll('button, [role^=menuitem], [role=option]')].find((el) =>
        (el.getAttribute('aria-label') ?? el.textContent).trim().startsWith(start),
      ),
    words,
  );
const click = async (words) => {
  const [x, y] = await byWords(words);
  await page.mouse.click(x, y, { delay: 40 });
  await wait(80);
};

// 1. the host is told when a press starts and ends, and leaves the focus alone in between
await click('Material');
assert.deepEqual(await calls('press'), [true, false], 'a press is reported, start and end');
assert.deepEqual(await calls('typing'), [true], 'an open menu asks for the keyboard');
const order = await page.evaluate(() =>
  window.__bridgeCalls.map((call) => `${call.fn} ${call.args[0]}`).filter((line) => /^(press|typing)/.test(line)),
);
assert.equal(order.at(-1), 'press false', 'the end of the press comes after what the click asked for');
ok('a press is reported start and end; an open menu has the keyboard');

// 2. the window going inactive for a moment, in the middle of a click on a row, does not close the menu
const [x, y] = await byWords('Velvet');
await page.mouse.move(x, y);
await page.mouse.down();
await page.evaluate(() => dispatchEvent(new Event('blur')));
await wait(60);
await page.mouse.up();
await wait(80);
assert.ok(
  await page.evaluate(() => !!document.querySelector('[aria-label="Material: Velvet"]')),
  'the row that was clicked is chosen',
);
assert.equal((await calls('typing')).at(-1), false, 'and the keyboard goes back');
ok('a menu row is chosen although the focus moves during the click');

// a row coming in above scrolls the page and may resize the window: the menu stays. The wheel closes it.
await wait(800); // Recent colours has taken its first one in
await click('Material');
const menuBox = () =>
  page.evaluate(() => {
    const box = document.querySelector('[role=menu]')?.getBoundingClientRect();
    return box && [box.left, box.top, innerWidth - box.right, innerHeight - box.bottom].map(Math.round);
  });
await page.evaluate(() => (document.querySelector('.body').scrollTop -= 30));
await wait(100);
assert.ok(await menuBox(), 'the menu stays when the page moves by itself');
await page.setViewport({ width: 220, height: 420, deviceScaleFactor: 1 });
await wait(100);
assert.ok(
  (await menuBox())?.every((room) => room >= 0),
  `and when the window is resized, inside it: ${await menuBox()}`,
);
await page.setViewport({ width: 260, height: 520, deviceScaleFactor: 1 });
await page.mouse.move(2, 2); // beside the menu
await page.mouse.wheel({ deltaY: 100 });
await wait(100);
assert.equal(await menuBox(), undefined, 'the wheel closes it');
ok('a menu stays open while the page moves under it');

// 3. a submenu takes the menu's place, on a click only, and leads back
await click('Palette menu');
const [sx, sy] = await byWords('Style');
await page.mouse.move(sx - 10, sy);
await page.mouse.move(sx, sy, { steps: 4 });
await wait(400);
const menus = () => page.$$eval('[role=menu]', (all) => all.map((box) => box.innerText.replace(/\s+/g, ' ').trim()));
assert.equal((await menus()).length, 1);
assert.ok(!(await menus())[0].includes('Wheel'), 'hovering a row opens nothing under the pointer');
await click('Style');
assert.ok((await menus())[0].includes('Wheel'), 'a click opens the submenu');
await click('Style');
assert.ok((await menus())[0].includes('Panel parts'), 'its top row leads back');
await click('Palette menu');
assert.equal((await menus()).length, 0, 'the button that opened it closes it');
ok('submenus open on a click, in place, and lead back');

// 4. a slider does not go back while Clip Studio still reports the old colour, busy or not
const [, , track] = await middle(() => document.querySelector('[data-track="R"]'));
const red = () => page.$eval('.parea input[aria-label="R"]', (el) => Number(el.value));
const seen = [];
await page.mouse.move(track.x + track.width * 0.9, track.y + 5);
await page.mouse.down();
for (let step = 0; step <= 10; step++) {
  await page.mouse.move(track.x + track.width * (0.9 - step * 0.05), track.y + 5);
  await page.evaluate(
    (canSet) => window.cspPicker.onCspColor({ r: 198, g: 88, b: 52, index: 0, canSet }),
    step % 2 === 1,
  );
  await wait(20);
  seen.push(await red());
}
await page.mouse.up();
assert.ok(
  seen.every((now, at) => at === 0 || now < seen[at - 1]),
  `R only goes down: ${seen.join(' ')}`,
);
ok(`a slider keeps up with the hand while the old colour is reported (${seen[0]} to ${seen.at(-1)})`);

// 5. typing: a click takes the keyboard, Enter gives it back, and so does a press anywhere else
await forget();
const fieldAt = () => middle(() => document.querySelector('.phex input'));
let [fx, fy] = await fieldAt();
await page.mouse.click(fx, fy, { delay: 40 });
await wait(80);
assert.deepEqual(await calls('typing'), [true]);
assert.ok(
  await page.$eval('.phex input', (el) => el.selectionEnd - el.selectionStart === el.value.length),
  'the whole value is selected, so typing replaces it',
);
await page.keyboard.type('#ff8800');
await page.keyboard.press('Enter');
await wait(150);
assert.deepEqual(await calls('typing'), [true, false], 'Enter hands the keyboard back');
[fx, fy] = await fieldAt();
await page.mouse.click(fx, fy, { delay: 40 });
await wait(80);
await page.keyboard.type('#00ff88');
const [tx, ty] = await byWords('Ramp');
await page.mouse.click(tx, ty, { delay: 40 });
await wait(150);
assert.equal((await calls('typing')).at(-1), false, 'a press elsewhere hands it back');
assert.equal(await page.$eval('.phex input', (el) => el.value.toLowerCase()), '#00ff88', 'and what was typed counts');
const caret = await page.$eval('.phex input', async (field) => {
  field.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
  field.focus();
  field.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }));
  field.dispatchEvent(new KeyboardEvent('keydown', { key: '2', bubbles: true }));
  field.setSelectionRange(1, 1);
  await new Promise((resolve) => setTimeout(resolve, 50));
  return [field.selectionStart, field.selectionEnd];
});
assert.deepEqual(caret, [1, 1], 'typing that starts at once is not selected again, or the next digit would replace it');
ok('typing ends with Enter or a press elsewhere, and what was typed counts');

// 6. the page was busy, so the next press came before the first was reported over: the host must not take that for its end
await forget();
await page.evaluate(async () => {
  const press = (type) => document.body.dispatchEvent(new PointerEvent(type, { bubbles: true, buttons: 1 }));
  press('pointerdown');
  press('pointerup');
  press('pointerdown');
  await new Promise((resolve) => setTimeout(resolve, 50));
});
assert.equal((await calls('press')).at(-1), true, 'a press that follows at once is not reported over while it is held');
await page.evaluate(() => document.body.dispatchEvent(new PointerEvent('pointerup', { bubbles: true })));
await wait(50);
assert.equal((await calls('press')).at(-1), false);
ok('two presses in a row: the second one is not ended by the first');

assert.deepEqual(page.errors, []);
await browser.close();
srv.close();
console.log('windows ok');
