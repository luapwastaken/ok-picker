// What is typed and pasted: colours as text, copy formats, sums in number fields.
import { load, named, out, pick, rand, safe, samples, table } from './picker-common.mjs';

const C = await load('src/shared/color/index.ts');
const P = await load('src/shared/color/picker.ts');
const FM = await load('src/shared/color/format.ts');
const PASTE = await load('src/shared/palette/paste.ts');
const SPACE = await load('src/shared/palette/space.ts');
const EXPR = await load('src/renderer/ui/expr.ts');
const SCRUB = await load('src/renderer/ui/scrub.ts');

/** typed and pasted colours */
export function parsing() {
  const strs = [];
  const hexd = (n) => Array.from({ length: n }, () => '0123456789abcdefABCDEF'[Math.floor(rand() * 22)]).join('');
  for (let i = 0; i < 200; i++) strs.push('#' + hexd(pick([3, 4, 6, 8])));
  for (let i = 0; i < 40; i++) strs.push(pick(['', '#']) + hexd(pick([3, 6])));
  strs.push('#12', '#12345', '#1234567', '#ggg', '0xff8800', 'beef', 'fff');
  const pct = () => pick(['0%', '100%', '50%', `${Math.round(rand() * 100)}%`, `${(rand() * 100).toFixed(1)}%`]);
  const n255 = () => pick(['0', '255', String(Math.round(rand() * 255)), (rand() * 255).toFixed(2), '300', '-20']);
  const hueu = () =>
    pick([
      '0',
      '120',
      `${Math.round(rand() * 360)}`,
      `${Math.round(rand() * 360)}deg`,
      `${(rand() * 6.28).toFixed(3)}rad`,
      `${rand().toFixed(3)}turn`,
      `${Math.round(rand() * 400)}grad`,
      '-30',
      '400',
      'none',
    ]);
  const alpha = () => pick(['', '', ' / 0.5', ' / 50%', ' / 1', ' / 0', ' / none', ' / 0%']);
  for (let i = 0; i < 220; i++) {
    const k = i % 11;
    if (k === 0) strs.push(`rgb(${n255()} ${n255()} ${n255()}${alpha()})`);
    else if (k === 1) strs.push(`rgb(${n255()}, ${n255()}, ${n255()})`);
    else if (k === 2) strs.push(`rgba(${n255()}, ${n255()}, ${n255()}, ${pick(['0.5', '1', '0', '50%'])})`);
    else if (k === 3) strs.push(`rgb(${pct()} ${pct()} ${pct()}${alpha()})`);
    else if (k === 4) strs.push(`rgb(${pct()}, ${pct()}, ${pct()})`);
    else if (k === 5) strs.push(`hsl(${hueu()} ${pct()} ${pct()}${alpha()})`);
    else if (k === 6) strs.push(`hsl(${pick(['0', '200', '90.5', '12deg', '0.5turn', '1rad'])}, ${pct()}, ${pct()})`);
    else if (k === 7) strs.push(`hsla(${pick(['0', '200'])}, ${pct()}, ${pct()}, ${pick(['0.4', '1', '0'])})`);
    else if (k === 8) strs.push(`hwb(${hueu()} ${pct()} ${pct()}${alpha()})`);
    else if (k === 9) strs.push(`rgb(${pick(['none', '10', '20%'])} ${n255()} ${n255()})`);
    else strs.push(`RGB(${n255()} ${n255()} ${n255()})`);
  }
  const L = () => pick(['0', '1', '0.5', `${rand().toFixed(3)}`, pct(), '1.2', '-0.1']);
  const Ch = () => pick(['0', '0.1', '0.4', `${(rand() * 0.45).toFixed(4)}`, pct(), '-0.05']);
  const ab = () => pick(['0', '0.1', '-0.2', `${(rand() * 0.8 - 0.4).toFixed(4)}`, pct(), '-50%']);
  for (let i = 0; i < 240; i++) {
    const k = i % 8;
    if (k < 2) strs.push(`oklch(${L()} ${Ch()} ${hueu()}${alpha()})`);
    else if (k < 4) strs.push(`oklab(${L()} ${ab()} ${ab()}${alpha()})`);
    else if (k === 4)
      strs.push(
        `lab(${pick(['50', '0', '100', '75.5', '120', pct()])} ${pick(['20', '-40', '0', '80', pct()])} ${pick(['30', '-60', '0', pct()])})`,
      );
    else if (k === 5)
      strs.push(`lch(${pick(['50', '0', '100', '29.5', pct()])} ${pick(['20', '50', '0', '130', pct()])} ${hueu()})`);
    else if (k === 6)
      strs.push(
        `color(${pick(['display-p3', 'srgb', 'srgb-linear'])} ${pick(['1', '0', '0.5', rand().toFixed(3), pct()])} ${pick(['1', '0', '0.25', rand().toFixed(3), pct()])} ${pick(['1', '0', '0.75', rand().toFixed(3), pct()])}${alpha()})`,
      );
    else
      strs.push(
        `color(${pick(['a98-rgb', 'prophoto-rgb', 'rec2020', 'xyz', 'display-p3'])} ${rand().toFixed(3)} ${rand().toFixed(3)} ${rand().toFixed(3)})`,
      );
  }
  const names = Object.keys(named);
  for (const nm of names) strs.push(nm);
  for (let i = 0; i < 60; i++)
    strs.push(
      pick([(s) => s.toUpperCase(), (s) => ` ${s} `, (s) => s[0].toUpperCase() + s.slice(1), (s) => s])(pick(names)),
    );
  strs.push('transparent', 'currentcolor', 'inherit', 'rebeccapurple', 'grey', 'gray');
  strs.push(
    'rgb(1 2',
    'rgb(1 2 3',
    'rgb 1 2 3',
    'rgb()',
    'rgb(1,2)',
    'hsl(',
    'color(',
    'color(srgb',
    'color(srgb 1 0)',
    'oklch(0.5 0.1)',
    'oklch(0.5, 0.1, 20)',
    'rgb(1, 2 3)',
    'rgb(1 2 3 4)',
    'rgb(1 2 3 / 0.5 0.5)',
    ' ',
    '',
    'hello',
    'red green',
    '#f00 #0f0',
    '1',
    '12px',
  );
  const cases = [];
  for (const s of strs) {
    const r = safe(() => C.parseCss(s));
    if (r === undefined) continue; // culori itself throws on text its tokenizer cannot read
    cases.push([s, r]);
  }
  out.parseCss = cases;
  out.parseHex = strs.slice(0, 260).map((s) => [s, C.parseHex(s)]);

  // pasted lists
  const colourText = () =>
    pick([
      () => '#' + hexd(pick([3, 6])),
      () => `rgb(${n255()} ${n255()} ${n255()})`,
      () => `rgb(${n255()}, ${n255()}, ${n255()})`,
      () => `hsl(${Math.round(rand() * 360)} ${Math.round(rand() * 100)}% ${Math.round(rand() * 100)}%)`,
      () => `oklch(${rand().toFixed(2)} ${(rand() * 0.3).toFixed(3)} ${Math.round(rand() * 360)})`,
      () => pick(names),
      () => `hwb(${Math.round(rand() * 360)} ${pct()} ${pct()})`,
      () => `color(display-p3 ${rand().toFixed(2)} ${rand().toFixed(2)} ${rand().toFixed(2)})`,
      () => `lab(${Math.round(rand() * 100)} ${Math.round(rand() * 80 - 40)} ${Math.round(rand() * 80 - 40)})`,
      () => `oklab(${rand().toFixed(2)} ${(rand() * 0.4 - 0.2).toFixed(3)} ${(rand() * 0.4 - 0.2).toFixed(3)})`,
      () => `#${hexd(4)}`,
      () => `#${hexd(8)}`,
      () => `rgba(${n255()}, ${n255()}, ${n255()}, 0.5)`,
      () => `0x${hexd(6)}`,
    ])();
  const words = [
    'Ember',
    'Sky blue',
    'color-primary',
    '--brand-accent',
    'Coffee bad',
    'Link',
    'background',
    'colour_text',
    'N1',
    'a b c',
  ];
  const texts = [];
  for (let i = 0; i < 700; i++) {
    const k = i % 14;
    if (k === 0) texts.push(colourText());
    else if (k === 1) texts.push(`${pick(words)}: ${colourText()}`);
    else if (k === 2)
      texts.push(
        Array.from({ length: 1 + Math.floor(rand() * 4) }, colourText).join(pick([', ', '\n', ' , ', '\r\n'])),
      );
    else if (k === 3) texts.push(`${pick(words)} = ${colourText()};`);
    else if (k === 4)
      texts.push(
        [Math.round(rand() * 255), Math.round(rand() * 255), Math.round(rand() * 255)].join(pick([', ', ' ', ','])),
      );
    else if (k === 5)
      texts.push(
        pick(['[', '']) +
          [rand().toFixed(4), rand().toFixed(4), rand().toFixed(4)].join(', ') +
          pick([', 1', '', ', 0.5']) +
          pick([']', '']),
      );
    else if (k === 6)
      texts.push(
        JSON.stringify(
          Array.from({ length: 1 + Math.floor(rand() * 4) }, () =>
            pick([colourText(), { name: pick(words), hex: colourText() }, { hex: '#' + hexd(6), name: pick(words) }]),
          ),
        ),
      );
    else if (k === 7)
      texts.push(
        JSON.stringify({ [pick(words)]: { $value: colourText() }, other: { $value: colourText(), $type: 'color' } }),
      );
    else if (k === 8)
      texts.push(
        JSON.stringify({
          swatches: [
            {
              name: pick(words),
              oklch: [+rand().toFixed(3), +(rand() * 0.2).toFixed(3), +(rand() * 360).toFixed(1)],
              hex: '#abcdef',
            },
          ],
        }),
      );
    else if (k === 9) texts.push(`${colourText()} // ${pick(words)}\n/* note */ ${colourText()}`);
    else if (k === 10)
      texts.push(
        pick([
          'hello',
          'no colour here',
          '1, 2',
          '300, 2, 3',
          '1 2 3 4 5',
          '{ not json',
          '[1, 2]',
          JSON.stringify([1, 2, 3]),
          JSON.stringify([255, 128, 0, 1]),
          'rgb(',
          '12, 34',
          '#12',
          'Coffee bad, Tea ok',
          '  ',
          '1.',
          '[1, 0, 0]',
          '1, 0, 0',
          '0.5, 0.5, 0.5',
        ]),
      );
    else if (k === 11) texts.push(`${pick(words)}\t${colourText()}\n${pick(words)}\t${colourText()}`);
    else if (k === 12) texts.push(`${colourText()}, ${colourText()}`);
    else texts.push(`"${pick(words)}": "${colourText()}",`);
  }
  out.parseColours = [];
  for (const t of texts) {
    const r = safe(() => PASTE.parseColours(t));
    if (r === undefined) continue;
    out.parseColours.push({ text: t, colours: r.colours, names: r.names, rejected: r.rejected, notes: r.notes });
  }
  // what a colour field does with typed text (HexField's read)
  out.parseOne = [];
  for (const t of [...texts.slice(0, 400), ...strs.slice(0, 200)]) {
    const hue = rand() * 360;
    const r = safe(() => {
      const hex = C.parseHex(t);
      if (hex) return P.fromHex(hex, hue);
      const first = PASTE.parseColours(t).colours[0];
      return first ? P.keepHue(first, hue) : null;
    });
    if (r === undefined) continue;
    out.parseOne.push([t, hue, r]);
  }
}

/** the formats a colour is copied in */
export function copyFormats() {
  out.formats = [];
  for (const o of samples(1000))
    out.formats.push({ o, ...Object.fromEntries(FM.COPY_FORMATS.map((f) => [f.id, FM.formatColour(o, f.id)])) });
  // colours that came from hexes and from typed values: the round-trip cases
  for (let i = 0; i < 600; i++) {
    const o = C.toOklch(
      {
        mode: 'rgb',
        r: Math.round(rand() * 255) / 255,
        g: Math.round(rand() * 255) / 255,
        b: Math.round(rand() * 255) / 255,
      },
      rand() * 360,
    );
    out.formats.push({ o, ...Object.fromEntries(FM.COPY_FORMATS.map((f) => [f.id, FM.formatColour(o, f.id)])) });
  }
}

/** sums and units in number fields */
export function numberFields() {
  const ex = [];
  const atom = () =>
    pick([
      '0',
      '1',
      '2',
      '0.5',
      '.5',
      '10',
      '62',
      '100',
      '255',
      '3.14159',
      '1e2',
      '2e-1',
      '5.',
      '007',
      '1,5',
      '1e',
      '.',
    ]);
  const op = () => pick(['+', '-', '*', '/', '+', '-', '\u2212', '\u00d7', '\u00f7', '\u00b7', '\u2013']);
  const gen = (d) => {
    if (d <= 0 || rand() < 0.3) return atom();
    const k = rand();
    if (k < 0.15) return `(${gen(d - 1)})`;
    if (k < 0.25) return `-${gen(d - 1)}`;
    if (k < 0.3) return `+${gen(d - 1)}`;
    return `${gen(d - 1)}${pick(['', ' ', '  '])}${op()}${pick(['', ' '])}${gen(d - 1)}`;
  };
  for (let i = 0; i < 1800; i++) ex.push(gen(1 + (i % 4)));
  ex.push(
    '62+5',
    '0.2*0.8',
    '-(3+1)/2',
    '1 2',
    '1/0',
    '0/0',
    '',
    ' ',
    '()',
    '(1',
    '1)',
    '--1',
    '+-1',
    '2*-3',
    '2^3',
    'abc',
    '1+',
    '*2',
    '1e400',
    '12 + 5 ',
    '1 (2)',
    '(1) 2',
    '(1)(2)',
    '2(3)',
    '1.5.5',
    '\u00a01',
    '1\u20282',
  );
  out.evaluate = ex.map((t) => [t, EXPR.evaluate(t)]);
  const units = [undefined, '%', '\u00b0', 'px'];
  out.parseNumber = ex
    .slice(0, 700)
    .flatMap((t) =>
      units.map((u) => {
        const text = t + pick(['', '%', '°', ' %', 'PX', 'px']);
        return [text, u ?? null, EXPR.parseNumber(text, u)];
      }),
    )
    .slice(0, 2400);
  out.wrapTo = table(
    ['v', 'min', 'max', 'r'],
    Array.from({ length: 1500 }, () => {
      const mn = pick([0, 0, -180, 1]);
      const mx = pick([360, 100, 180, 10]);
      const v = pick([rand() * 800 - 400, rand() * mx, mn, mx]);
      return [v, mn, mx, SCRUB.wrapTo(v, mn, mx)];
    }),
  );
  out.wrapHue = table(
    ['h', 'r'],
    Array.from({ length: 1500 }, () => {
      const h = pick([rand() * 1000 - 500, rand() * 360, 0, 360, -360, 720]);
      return [h, SPACE.wrapHue(h)];
    }),
  );
  out.roundTo = table(
    ['v', 'p', 'r'],
    Array.from({ length: 2000 }, () => {
      const v = pick([rand() * 400 - 100, rand(), 0.5, 2.5, -2.5, 1.005, -0.0001]);
      const p = pick([0, 1, 2, 3, 4]);
      return [v, p, SCRUB.roundTo(v, p)];
    }),
  );
  out.decimalsOf = table(
    ['step', 'n'],
    [1, 0.5, 0.1, 0.01, 0.001, 0.002, 0.005, 10, 0.25, 1e-7, 0.0005].map((s) => [s, SCRUB.decimalsOf(s)]),
  );
}

/** JavaScript's number text (toFixed, String), which the formats depend on */
export function numberText() {
  const rows = [];
  for (let i = 0; i < 3500; i++) {
    const v = pick([
      rand(),
      rand() * 1000,
      rand() * 1e-4,
      -rand(),
      rand() * 360,
      0.5,
      1.5,
      2.5,
      0.125,
      0.0005,
      0.00005,
      1e-7,
      1e-6,
      1e21,
      123456789.123,
      5e-324,
      Math.round(rand() * 20) / 8,
      Math.round(rand() * 2000) / 1000,
      -0.0004,
      -0,
    ]);
    const dp = pick([0, 1, 2, 3, 4, 5, 6, 8]);
    rows.push([v, dp, v.toFixed(dp), String(v), String(+v.toFixed(dp) || 0)]);
  }
  out.jsNumbers = table(['v', 'dp', 'toFixed', 'string', 'num'], rows);
}
