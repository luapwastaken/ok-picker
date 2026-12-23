// Writes the .kpl palettes the in-Krita harness loads, through Design Tools' own writeKpl, each with a
// <name>-expected.json beside it:
//   { palette, columns, groups: [{ name, root, rows, swatches: [{ name, row, column, rgb: [r, g, b] }] }] }
// The expected file is derived here from the input swatches, never by reading the .kpl back.
//
//   node tests/krita/make-samples.mjs <designtools-checkout> <out-folder>
//
// The checkout needs src/shared/palette/writers.ts with writeKpl (Node 22.18+ strips the TypeScript
// types of the imported files itself). Then run the harness with  run.ps1 -Samples <out-folder>.
import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [dtDir, outDir] = process.argv.slice(2);
if (!dtDir || !outDir) {
  console.error('usage: node tests/krita/make-samples.mjs <designtools-checkout> <out-folder>');
  process.exit(2);
}
const load = (rel) => import(pathToFileURL(path.resolve(dtDir, rel)).href);
const { hexToOklch, rgb255, toHex } = await load('src/shared/color/index.ts');
const { writeKpl } = await load('src/shared/palette/writers.ts');

mkdirSync(outDir, { recursive: true });
let n = 0;
const swatch = (name, oklch, extra = {}) => ({ id: `s${n++}`, name, role: null, oklch, type: 'process', ...extra });
const clean = (s) => s.replace(/\t/g, ' ').trim();
const cell = (s, row, column) => ({ name: clean(s.name) || toHex(s.oklch), row, column, rgb: rgb255(s.oklch) });

function write(file, title, input, columns, groups) {
  writeFileSync(path.join(outDir, `${file}.kpl`), writeKpl(title, input));
  writeFileSync(
    path.join(outDir, `${file}-expected.json`),
    JSON.stringify({ palette: title, columns, groups }, null, 2) + '\n',
  );
  console.log('wrote', file);
}

/** an Illustration-style ramp, lighter (negative step) to darker (positive), step 0 named after the ramp */
function ramp(id, base, hue, steps = 5, point = (_i, t) => [0.9 - 0.6 * t, 0.04 + 0.1 * Math.sin(Math.PI * t)]) {
  return Array.from({ length: steps }, (_, i) => {
    const step = i - Math.floor((steps - 1) / 2);
    const name = step === 0 ? base : `${base} ${step > 0 ? '+' : ''}${step}`;
    const [l, c] = point(i, steps === 1 ? 0.5 : i / (steps - 1));
    return swatch(name, [l, c, hue], { group: id, step });
  });
}

// 1. the main sample: loose colours between ramps, ramps handed over dark to light, a blank name,
//    awkward characters, and two ramps that share a name
{
  const L = [0.88, 0.74, 0.6, 0.46, 0.32];
  const C = [0.05, 0.09, 0.12, 0.1, 0.07];
  const shaped = (id, base, hue) => ramp(id, base, hue, 5, (i) => [L[i], C[i]]);
  const ramps = [
    { name: 'Fur & <Shadow>', list: shaped('a', 'Fur & <Shadow>', 30) },
    { name: 'Cloth', list: shaped('b', 'Cloth', 250) },
    { name: 'Cloth 2', list: shaped('c', 'Cloth', 140) },
  ];
  const loose = [
    swatch('Ink', hexToOklch('#14161a')),
    swatch('Paper', hexToOklch('#efe9dd')),
    swatch('Brand "Red"', hexToOklch('#e72a50')),
    swatch('', hexToOklch('#3f6b4f')), // a blank name: the file uses the hex
  ];
  // the writer must keep the ramps in order of first appearance and lay each one out light to dark
  const input = [
    loose[0],
    ...ramps[0].list,
    loose[1],
    ...ramps[1].list.toReversed(),
    ...ramps[2].list.toReversed(),
    loose[2],
    loose[3],
  ];
  write('sample', 'Krita Sample', input, 5, [
    { name: '', root: true, rows: 1, swatches: loose.map((s, i) => cell(s, 0, i)) },
    ...ramps.map((r) => ({
      name: r.name,
      root: false,
      rows: 1,
      swatches: r.list.toSorted((a, b) => a.step - b.step).map((s, i) => cell(s, 0, i)),
    })),
  ]);
}

// 2. ramps only: no loose colours, so the palette's own group is empty (root rows written as 0)
{
  const a = ramp('a', 'Skin', 40, 7);
  const b = ramp('b', 'Sky', 240, 7);
  write('ramps-only', 'Verify Ramps Only', [...a, ...b], 7, [
    { name: '', root: true, rows: 0, swatches: [] },
    { name: 'Skin', root: false, rows: 1, swatches: a.map((s, i) => cell(s, 0, i)) },
    { name: 'Sky', root: false, rows: 1, swatches: b.map((s, i) => cell(s, 0, i)) },
  ]);
}

// 3. forty loose colours: 16 per row, three rows
{
  const loose = Array.from({ length: 40 }, (_, i) =>
    swatch(`c${String(i + 1).padStart(2, '0')}`, [0.25 + (i % 10) * 0.07, 0.03 + (i % 5) * 0.03, (i * 9) % 360]),
  );
  write('loose-forty', 'Verify Loose Forty', loose, 16, [
    { name: '', root: true, rows: 3, swatches: loose.map((s, i) => cell(s, Math.floor(i / 16), i % 16)) },
  ]);
}

// 4. three ramps sharing one name, one of them long (12 steps) so it is the widest row
{
  const a = ramp('a', 'Fur', 20, 5);
  const b = ramp('b', 'Fur', 140, 12);
  const c = ramp('c', 'Fur', 280, 5);
  write('same-names', 'Verify Same Names', [...a, ...b, ...c], 12, [
    { name: '', root: true, rows: 0, swatches: [] },
    { name: 'Fur', root: false, rows: 1, swatches: a.map((s, i) => cell(s, 0, i)) },
    { name: 'Fur 2', root: false, rows: 1, swatches: b.map((s, i) => cell(s, 0, i)) },
    { name: 'Fur 3', root: false, rows: 1, swatches: c.map((s, i) => cell(s, 0, i)) },
  ]);
}

// 5. awkward names: & < > " quotes, accents, CJK, a tab, a trailing space
{
  const names = ['Café "Rouge" & <b>', 'Tab\there', '赤 (red) ', "it's", 'Plain'];
  const loose = names.map((nm, i) => swatch(nm, [0.4 + i * 0.1, 0.1, 20 + i * 60]));
  write('odd-names', 'Verify Odd Names — é赤', loose, 5, [
    { name: '', root: true, rows: 1, swatches: loose.map((s, i) => cell(s, 0, i)) },
  ]);
}
