// What Clip Studio on Windows does to the panel: it gets the focus back while the panel is in use, and it goes on
// reporting its old colour until the new one has landed. Neither may close a menu or move a slider.
import assert from 'node:assert/strict';
import { launch, open, serve, wait } from './lib.mjs';

const { srv, base } = await serve();
const browser = await launch({ ignoreDefaultArgs: ['--hide-scrollbars'] });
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
      // the event of that scroll comes with the next frame, and would close the menu the click opens
      await el.evaluate(() => new Promise((done) => requestAnimationFrame(() => setTimeout(done))));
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

// 0. on the very first start nothing moves away from under the pointer once a colour has settled
const toolsTop = () => page.$eval('.toolbox', (box) => box.offsetTop);
const early = await toolsTop();
await wait(1000);
assert.equal(await toolsTop(), early, 'the first recent colour pushes the tools down');
ok('the tools stay where they are when the first colour settles');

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

// a row coming in above scrolls the page and may resize the window: the menu stays.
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
await page.evaluate(() => window.cspPicker.onSubColor({ r: 0, g: 128, b: 255 }));
await click('Match');
assert.ok((await menus())[0].includes('Sub colour'));
await wait(300); // sooner it is a double click, and that is one press
await click('Match');
assert.equal((await menus()).length, 0, 'also that of Match');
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
// nothing in the field is nothing typed: a keyboard app on Android 16 clears the selected value before it hands on Enter
for (const field of ['.phex input', '[aria-label="Value"]']) {
  const [x, y] = await middle((find) => document.querySelector(find), field);
  const before = await page.$eval(field, (el) => el.value);
  await page.mouse.click(x, y, { delay: 40 });
  await wait(80);
  await page.keyboard.press('Backspace');
  await page.keyboard.press('Enter');
  await wait(150);
  assert.ok(!(await page.evaluate(() => document.activeElement.matches('input'))), `Enter leaves the empty ${field}`);
  assert.equal(await page.$eval(field, (el) => el.value), before, `${field} has its value back`);
  assert.equal(await page.$('[role=alert]'), null, 'and nothing is said to be wrong');
}
// frames come late while the page draws something big: the field must not take the keyboard again after Enter
await page.evaluate(() => {
  const frame = window.requestAnimationFrame;
  window.requestAnimationFrame = (draw) => frame(() => setTimeout(draw, 300));
  window.framesInTime = () => (window.requestAnimationFrame = frame);
});
await page.mouse.click(...(await fieldAt()).slice(0, 2), { delay: 40 });
await wait(80);
await page.keyboard.type('#00ff88');
await page.keyboard.press('Enter');
await wait(600);
assert.ok(!(await page.evaluate(() => document.activeElement.matches('input'))), 'Enter leaves the field for good');
// ...but a click back into the field after Enter counts, even before the page has caught up
const field = (await fieldAt()).slice(0, 2);
await page.mouse.click(...field, { delay: 40 });
await wait(80);
await page.keyboard.type('#00ff88');
await page.keyboard.press('Enter');
await page.mouse.click(...field, { delay: 40 });
await wait(600);
assert.ok(
  await page.evaluate(() => document.activeElement.matches('input')),
  'a click after Enter puts the caret back',
);
await page.keyboard.press('Escape');
await wait(600);
await page.evaluate(() => window.framesInTime());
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

// 6. an entry that is refused: the message goes after the click that leaves the field, not from under it
const hexText = () => page.$eval('.phex input', (el) => el.value.toLowerCase());
const typeInto = async (field, text) => {
  const [left, top] = await middle((find) => document.querySelector(find), field);
  await page.mouse.click(left, top, { delay: 40 });
  await wait(80);
  await page.keyboard.type(text);
  await page.keyboard.press('Enter');
  await wait(120);
};
const isOpen = (tab) => page.$eval(`#tab-${tab}`, (el) => el.getAttribute('aria-selected') === 'true');
await typeInto('.phex input', 'zzz');
assert.ok(await page.$('.phex [role=alert]'), 'it says what is wrong');
await click('Mix');
assert.ok(await isOpen('mix'), 'the tab that was clicked opens');
assert.equal(await page.$('.phex [role=alert]'), null, 'and the message is gone');
assert.equal(await hexText(), '#00ff88', 'the colour is as it was');
await typeInto('[aria-label="Value"]', '400');
await page.mouse.move(...(await byWords('Harmony')).slice(0, 2));
await page.mouse.down();
await wait(80);
assert.ok(await page.$('[role=alert]'), 'what is wrong with a number stays until the button is let go');
await page.mouse.up();
await wait(80);
assert.ok(await isOpen('harmony'), 'and that click counts, too');
assert.equal(await page.$('[role=alert]'), null);
ok('a click while a field shows an error does what it was meant to do');

// the first click into a field takes the whole value, whatever keys are held for Clip Studio
const fresh = await open(browser, base, {
  saved: { compact: 1 },
  width: 220,
  height: 700,
  dsf: 1,
  main: [220, 60, 40],
});
const [freshX, freshY] = await fresh.$eval('[aria-label="Value"]', (el) => {
  const box = el.getBoundingClientRect();
  return [box.x + box.width / 2, box.y + box.height / 2];
});
await fresh.keyboard.down('Shift');
await fresh.mouse.click(freshX, freshY, { delay: 40 });
await fresh.keyboard.up('Shift');
await wait(80);
await fresh.keyboard.type('40');
assert.equal(await fresh.$eval('[aria-label="Value"]', (el) => el.value), '40');
await fresh.close();
ok('a click with Shift held selects the whole value, too');

// 7. Clip Studio is busy for a moment after every colour: nothing is said about that, only about a long wait
const report = (more) =>
  page.evaluate((colour) => window.cspPicker.onCspColor(colour), { index: 0, canSet: true, ...more });
const strip = () => page.evaluate(() => document.querySelector('.status')?.innerText ?? '');
await report({ r: 0, g: 255, b: 136 });
const said = [];
/** a place on G's track, 0..1 */
const onTrack = async (part) => {
  const [, y, box] = await middle(() => document.querySelector('[data-track="G"]'));
  return [box.x + box.width * part, y];
};
const clickTrack = async (part) => page.mouse.click(...(await onTrack(part)), { delay: 30 });
await page.mouse.move(...(await onTrack(0.2)));
await page.mouse.down();
for (let step = 0; step < 12; step++) {
  await report({ r: 0, g: 255, b: 136, canSet: step % 2 === 1 });
  await page.mouse.move(...(await onTrack(0.2 + step * 0.05)));
  await wait(30);
  said.push(await strip());
}
await page.mouse.up();
assert.deepEqual([...new Set(said)], [''], 'no strip over the panel while a slider is dragged');
await report({ r: 0, g: 255, b: 136, canSet: false });
await clickTrack(0.3);
await wait(1000);
assert.match(await strip(), /Sent when CSP is free/);
await report({ r: 0, g: 255, b: 136 });
await wait(60);
assert.equal(await strip(), '');
ok('the strip about waiting comes only when a colour really waits');

// 8. the eyedropper: a second click, a colour chosen in the panel and a pick of the same colour all let go of Alt
const alt = () => calls('eyedropper');
await report({ r: 10, g: 20, b: 30 });
await forget();
await click('Eyedropper');
await click('Eyedropper');
assert.deepEqual(await alt(), [true, false], 'the button again cancels');
assert.equal(await strip(), '');
await forget();
await click('Eyedropper');
await clickTrack(0.5);
const chosen = await hexText();
assert.deepEqual(await alt(), [true, false], 'a colour chosen here ends it');
const rgbOf = (hex) => {
  const [red8, green8, blue8] = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));
  return { r: red8, g: green8, b: blue8 };
};
await click('Eyedropper');
await report(rgbOf(chosen));
await wait(50);
assert.equal((await alt()).at(-1), true, 'a colour of ours on its way back is not a pick');
await page.evaluate(() => window.cspPicker.onPicked());
await wait(600);
assert.equal((await alt()).at(-1), false, 'the canvas was pressed and no new colour came: done');
await report({ r: 10, g: 20, b: 30 });
await click('Eyedropper');
await page.evaluate(() => window.cspPicker.onPicked());
await report({ r: 1, g: 2, b: 3 });
await wait(60);
assert.equal(await hexText(), '#010203', 'a new colour is taken');
assert.equal((await alt()).at(-1), false);
ok('Alt is held only while a pick is awaited');

// 9. while Clip Studio has the transparent colour, the colour the panel still shows can be picked again
await clickTrack(0.6);
await wait(900); // it settles: Recent shows it
await report({ r: 255, g: 255, b: 255, transparent: true });
await forget();
await page.$eval('.chips .chip[data-on]', (chip) => chip.click());
await wait(60);
assert.equal((await calls('setColor')).length, 1);
ok('a colour picked while Clip Studio has the transparent one is sent, also the one shown');

// 10. a colour Clip Studio goes back to by itself is shown, also when the panel had just sent it
await clickTrack(0.1);
const older = await hexText();
await clickTrack(0.4);
await report(rgbOf(await hexText()));
await report(rgbOf(older));
await wait(100);
assert.notEqual(await hexText(), older, 'at first it counts as an echo');
await wait(1600);
assert.equal(await hexText(), older);
ok('an old colour that stays in Clip Studio is taken over');

// and after a hang: it tells the colours it got before in turn, long after they were sent. None of them is a new choice
await clickTrack(0.2);
const beforeHang = await hexText();
await wait(1700);
await clickTrack(0.5);
const newest = await hexText();
await report(rgbOf(beforeHang));
await wait(2000);
assert.equal(await hexText(), newest, 'an old one of ours does not take the panel back, however long the newest takes');
await report(rgbOf(newest));
await wait(1700);
assert.equal(await hexText(), newest);
await report(rgbOf(beforeHang));
await wait(60);
assert.equal(await hexText(), beforeHang, 'once the newest has arrived, the same colour is a choice made there');
ok('colours reported late after a hang do not pull the panel back');

// 11. the mouse taken away in the middle of moving the window, and let go elsewhere: the drag is over when it comes back
const [titleX, titleY] = await middle(() => document.querySelector('.title .tab'));
await page.mouse.move(titleX, titleY);
await page.mouse.down();
await page.mouse.move(titleX + 20, titleY + 10);
await page.$eval('.title', (el) =>
  el.dispatchEvent(new PointerEvent('pointermove', { pointerId: 1, bubbles: true, buttons: 0 })),
);
await wait(40);
const phases = await page.evaluate(() =>
  window.__bridgeCalls.filter((call) => call.fn === 'drag').map((call) => call.args[1]),
);
assert.equal(phases.at(-1), 'end');
assert.equal((await calls('press')).at(-1), false, 'and so is the press');
await page.mouse.up();
ok('losing the mouse ends the drag of the window');

// 12. a tooltip comes whole, and not once its control has been used: it would cover what the click opened
const tip = () =>
  page.evaluate(() => {
    const box = document.querySelector('.tip')?.getBoundingClientRect();
    return box && [box.left, box.top, innerWidth - box.right, innerHeight - box.bottom].map(Math.round);
  });
const hover = async (field) => {
  const [left, top] = await middle((find) => document.querySelector(find), field);
  await page.mouse.move(2, 2);
  await page.mouse.move(left, top);
  return [left, top];
};
for (const field of ['[aria-label="Value"]', '.copynarrow button']) {
  await hover(field);
  await wait(800);
  assert.ok(
    (await tip())?.every((room) => room >= 0),
    `the tooltip of ${field} is inside the window: ${await tip()}`,
  );
}
await page.mouse.click(...(await hover('[aria-label="Value"]')), { delay: 40 });
await wait(900);
assert.equal(await tip(), undefined, 'none over a field being typed in');
await page.keyboard.press('Escape');
await wait(100);
ok('tooltips are whole, and stay away from what was clicked');
// 13. the page was busy, so the next press came before the first was reported over: the host must not take that for its end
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
await page.close();

// 13. nothing is cut off: the four number fields in a narrow panel, and Compact needs no scroll bar
const narrow = await open(browser, base, {
  saved: { settings: { pickerStyle: 'square', pickerModel: 'cmyk' } },
  main: [0, 0, 0],
  width: 260,
  height: 520,
  dsf: 1,
});
const cut = await narrow.$$eval('.parts > div[data-n] input', (all) =>
  all.filter((el) => el.scrollWidth > el.clientWidth).map((el) => el.ariaLabel),
);
assert.deepEqual(cut, [], 'a "100" fits in every field');
await narrow.close();
const asked = (page) =>
  page.evaluate(() => {
    const frames = window.__bridgeCalls.filter((call) => call.fn === 'frame' && call.args[0].startsWith('fit:'));
    return Number(frames.at(-1).args[0].slice(4));
  });
for (const pickerStyle of ['square', 'wheel', 'sliders', 'oklch']) {
  const compact = await open(browser, base, {
    saved: { compact: 1, settings: { pickerStyle, pickerModel: 'hsb' } },
    width: 220,
    height: 300,
    dsf: 1,
  });
  for (let round = 0; round < 3; round++) {
    const height = await asked(compact);
    await compact.setViewport({ width: 220, height, deviceScaleFactor: 1 });
    await wait(60);
  }
  const over = await compact.$eval('.body', (el) => el.scrollHeight - el.clientHeight);
  assert.equal(over, 0, `Compact with ${pickerStyle} fits its window`);
  assert.deepEqual(compact.errors, []);
  await compact.close();
}
// Clip Studio's own title height may come after the panel has said how high it is
const late = await open(browser, base, { saved: { compact: 1 }, width: 220, height: 300, dsf: 1 });
const before = [await asked(late), await late.$eval('.title', (el) => el.offsetHeight)];
await late.evaluate(() => window.cspPicker.onSkin({ body: '#535353', strip: '#474747', line: '#3a3a3a', title: 18 }));
await wait(100);
assert.equal(await late.$eval('.title', (el) => el.offsetHeight), 18);
assert.equal(await asked(late), before[0] - before[1] + 18, 'another title height is another height of the window');
await late.close();
ok('CMYK fields and Compact fit');

await browser.close();
srv.close();
console.log('windows ok');
