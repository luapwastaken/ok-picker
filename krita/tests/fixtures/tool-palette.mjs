// Palettes: checks, names, writing and reading files, colours out of a picture, inks, suggestions.
import { b64, loadPanel } from './load.mjs';
import { colour, load, one, range, rnd, seen, spec, swatch, t, times, whole } from './tool-common.mjs';

const RAMP = await load('src/shared/palette/ramp.ts');
const GEN = await load('src/shared/palette/generate.ts');
const CHECK = await load('src/shared/palette/checks.ts');
const NAMES = await load('src/shared/palette/names.ts');
const READ = await load('src/shared/color/palette-readers.ts');
const WRITE = await load('src/shared/palette/writers.ts');
const EXTRACT = await load('src/shared/palette/extract.ts');
const PASTE = await load('src/shared/palette/paste.ts');
const SPACE = await load('src/shared/palette/space.ts');
const PCHECK = await loadPanel('src/model/checks.ts');
const { strFromU8, strToU8, unzipSync, zipSync } = await import(
  new URL('../../../node_modules/fflate/esm/index.mjs', import.meta.url).href
);

export function paletteTools() {
  t.checks = times(24, (i) => {
    const list = times(2 + (i % 7), colour),
      w = list.map((o, k) => swatch(o, k));
    return [
      list,
      CHECK.valueCollisions(w).map((p) => [Number(p.a.id), Number(p.b.id), p.deltaV]),
      Object.fromEntries(
        ['typical', 'protan', 'deutan', 'tritan', 'achromat'].map((k) => {
          const c = CHECK.cvdClosest(w, k);
          return [k, [Number(c.a.id), Number(c.b.id), c.deltaE, c.flag]];
        }),
      ),
    ];
  });
  t.names = times(80, () => {
    const o = colour();
    return [o, NAMES.autoName(o)];
  });

  // palettes out: the zips by what they hold, the rest byte for byte
  const palettes = times(4, (i) => {
    const list =
      i === 0
        ? []
        : [colour(), colour(), [0.72, 0.28, 145]].map((o, k) =>
            swatch(o, k, { name: one(['', 'Ember', 'Ember', 'Ämber & "co" <x>', 'Größe 2', '火']) }),
          );
    for (const g of times([1, 2, 0, 5][i], (k) => k)) {
      const s = spec();
      RAMP.generateRamp(whole(s)).forEach((x) =>
        list.push(
          swatch(x.oklch, `${g}:${x.step}`, {
            name: x.step ? `Coat ${x.step > 0 ? 'shadow' : 'light'} ${Math.abs(x.step)}` : 'Coat',
            group: `g${g}`,
            step: x.step,
          }),
        ),
      );
    }
    return { name: ['Palette 1', ' Night & day ', 'Wide', 'Long'][i], list };
  });
  const entries = (z) => Object.fromEntries(Object.entries(unzipSync(z)).map(([k, v]) => [k, strFromU8(v)]));
  t.writers = palettes.map(({ name, list }) => ({
    name,
    swatches: list.map((w) => [w.name, w.oklch, w.group ?? null, w.step ?? 0]),
    ase: b64(WRITE.writeAse(name, list)),
    aco: b64(WRITE.writeAco(list)),
    gpl: WRITE.writeGpl(name, list),
    kpl: entries(WRITE.writeKpl(name, list)),
    swatches_zip: JSON.parse(entries(WRITE.writeProcreate(name, list))['Swatches.json']),
  }));

  // palettes in: the writers' own files, files as other programs make them, files cut short, and files that are something else
  const u8 = (x) => (typeof x === 'string' ? strToU8(x) : Uint8Array.from(x));
  const be = (v, n) => times(n, (i) => (v >>> (8 * (n - 1 - i))) & 255);
  const u16s = (s) => [...s].flatMap((c) => be(c.charCodeAt(0), 2)).concat(0, 0);
  const f32 = (v) => {
    const d = new DataView(new ArrayBuffer(4));
    d.setFloat32(0, v);
    return [...new Uint8Array(d.buffer)];
  };
  const aseEntry = (name, model, v) => {
    const b = [...be(name.length + 1, 2), ...u16s(name), ...strToU8(model), ...v.flatMap(f32), 0, 0];
    return [0, 1, ...be(b.length, 4), ...b];
  };
  const aseFile = (blocks) => [...strToU8('ASEF'), 0, 1, 0, 0, ...be(blocks.length, 4), ...blocks.flat()];
  const acoEntry = (s, v, name) => [
    ...be(s, 2),
    ...v.flatMap((x) => be(x, 2)),
    ...(name === undefined ? [] : [...be(name.length + 1, 4), ...u16s(name)]),
  ];
  const acoMixed = [
    [0, [65535, 30000, 0, 0]],
    [1, [20000, 40000, 60000, 0]],
    [2, [0, 30000, 65535, 50000]],
    [7, [6000, 63000, 2500, 0]],
    [8, [2500, 0, 0, 0]],
    [3, [1, 2, 3, 4]],
  ];
  const aco2 = [0, 2, 0, 6, ...acoMixed.flatMap(([s, v], i) => acoEntry(s, v, `C${i}`))];
  const kplXml = `<?xml version="1.0"?>\n<ColorSet version="2.0" name="Tom &amp; Jerry &#246;" comment="" columns="4" rows="2">
 <ColorSetEntry spot="false" name="Second" id="" bitdepth="U8"><RGB r="0.5" g="1.2" b="0" space="sRGB"/><Position row="0" column="1"/></ColorSetEntry>
 <ColorSetEntry spot="true" name="First" id="" bitdepth="U8"><RGB g="0.25" b="0.1" r="0.9" space="x.icc"/><Position row="0" column="0"/></ColorSetEntry>
 <Group name="A" rows="1"><ColorSetEntry name="Ink"><CMYK c="0.1" m="0.8" y="0.5" k="0.2"/><Position row="0" column="0"/></ColorSetEntry><ColorSetEntry name="L"><Lab L="0.5" a="0" b="0"/></ColorSetEntry></Group>
 <Group name="B" rows="1"><ColorSetEntry name="Grey"><Gray g="0.4"/></ColorSetEntry></Group>\n</ColorSet>`;
  const pro = [
    {
      name: ' Skin ',
      swatches: [
        { hue: 0.05, saturation: 0.4, brightness: 0.9, alpha: 1, colorSpace: 0 },
        null,
        { hue: 0.4, saturation: 0.9, brightness: 0.8, alpha: 1, colorSpace: 1 },
        { hue: 'x' },
      ],
    },
    { swatches: [{ hue: 1.4, saturation: 0.5, brightness: 0.5 }] },
  ];
  const last = palettes[1];
  const files = [
    ['ase', WRITE.writeAse(last.name, last.list)],
    ['aco', WRITE.writeAco(last.list)],
    ['gpl', u8(WRITE.writeGpl(last.name, last.list))],
    ['kpl', WRITE.writeKpl(last.name, last.list)],
    ['swatches', WRITE.writeProcreate(last.name, last.list)],
    [
      'ase',
      aseFile([
        aseEntry('Grey', 'Gray', [0.25]),
        aseEntry('Lab', 'LAB ', [0.6, 40, -20]),
        aseEntry('Ink', 'CMYK', [0.1, 0.7, 0.2, 0.3]),
        aseEntry('Odd', 'HSB ', [1, 1, 1]),
        aseEntry('Red', 'RGB ', [0.9, 0.1, 0.2]),
      ]),
    ],
    [
      'ase',
      aseFile([aseEntry('Kept', 'RGB ', [0.2, 0.4, 0.6]), aseEntry('Cut', 'RGB ', [0.9, 0.1, 0.2])]).slice(0, -9),
    ],
    ['aco', aco2],
    ['aco', [0, 1, 0, 6, ...acoMixed.flatMap(([s, v]) => acoEntry(s, v)), ...aco2]],
    ['aco', aco2.slice(0, 60)],
    [
      'gpl',
      u8(
        'GIMP Palette\r\nName: Dusk\r\nColumns: 4\r\n#\r\n255 128   0\tOrange  peel\r\n  1 2 3\r\n300 1 1 no\r\njunk\r\n',
      ),
    ],
    ['gpl', u8('GIMP Palette\nChannels: RGBA\n255 0 10 255 Solid\n9 9 9 0 Clear\n0 200 10 90\n')],
    ['kpl', zipSync({ 'colorset.xml': strToU8(kplXml) })],
    ['swatches', zipSync({ 'Swatches.json': strToU8(JSON.stringify(pro)) })],
    ['hex', u8('\ufeffff8800\n#00aaFF\r\n\nnothex\n12345\n')],
    ['ase', u8('nothing like it')],
    ['aco', u8('no')],
    ['gpl', u8('JASC-PAL')],
    ['kpl', u8('PK')],
    ['swatches', u8('{}')],
    ['hex', u8('\n')],
  ];
  t.readers = files.map(([ext, bytes]) => {
    const b = Uint8Array.from(bytes);
    try {
      const f = READ.readPaletteFile(ext, b, 'File');
      return [ext, b64(b), f.name, f.swatches.map((w) => [w.name, w.oklch])];
    } catch (e) {
      return [ext, b64(b), null, e.message];
    }
  });

  // pasting back what Design Tools writes as text, and the shapes other programs' tokens have
  t.paste = [
    ...palettes
      .slice(1)
      .flatMap(({ name, list }) => [
        WRITE.writeCss(list),
        WRITE.writeTailwind4(list),
        WRITE.writeJson(name, list),
        WRITE.writeTokens(list),
      ]),
    ':root {\n  --background: oklch(0.98 0.01 90); /* Paper */\n  --background-hex: #faf8f2;\n  --on-primary: #fff;\n  --primary: #e8643c;\n  --lone-hex: #123456;\n}\n',
    '@theme inline {\n  --color-ember: #e8643c;\n  --color-on-primary-hex: #000;\n}',
    '--ink: #111; --ink-hex: #111111; --sky: #8cf',
    JSON.stringify({
      brand: {
        $type: 'color',
        $description: 'red',
        ember: { $value: { colorSpace: 'oklch', components: [0.7, 'none', 40] } },
        sea: { $value: { colorSpace: 'srgb', components: [0.1, 0.4, 0.6] } },
        p3: { $value: { colorSpace: 'display-p3', components: [0.1, 0.9, 0.2] } },
        hexed: { $value: { hex: '#abcdef' } },
        bad: { $value: { colorSpace: 'hsl', components: [1, 2, 3] } },
      },
    }),
    JSON.stringify({
      a: {
        $value: '#e8643c',
        $extensions: { 'com.designtools': { oklch: [0.68, 0.17, 38], name: 'Ember', role: 'Primary' } },
      },
      b: { value: '#123' },
      c: ['#fff', { name: 'Ink', color: '#111' }],
    }),
  ].map((text) => {
    const p = PASTE.parseColours(text);
    return { text, colours: p.colours, names: p.names, hints: p.hints, rejected: p.rejected, notes: p.notes };
  });

  // a small picture of a few flat areas with noise, one of them a small bright accent; and one with holes in it
  t.extract = [
    [64, 48, 6, 1],
    [40, 40, 8, 1],
    [6, 2, 5, 3],
  ].map(([w, h, k, seed], n) => {
    const px = new Uint8ClampedArray(w * h * 4),
      flats = [
        [30, 50, 40],
        [70, 90, 60],
        [140, 130, 110],
        [20, 24, 40],
      ];
    for (let i = 0; i < w * h; i++) {
      const x = i % w,
        y = Math.floor(i / w),
        c = n < 2 && x > w - 6 && y < 6 ? [250, 90, 20] : flats[(x > w / 2 ? 1 : 0) + (y > h / 2 ? 2 : 0)];
      px.set([...c.map((v) => v + Math.floor(rnd() * 8)), n === 1 && rnd() < 0.2 ? 40 : 255], i * 4);
    }
    return [w, h, k, seed, b64(px), EXTRACT.extractColours(px, w, h, k, seed).map((x) => [x.oklch, x.weight])];
  });

  // ── the rest of the colour tools. New ones go here, after the ones above: they share the generator ──
  // React and localStorage are all the panel's stores need from a browser, and neither is used here
  Object.defineProperty(globalThis, 'localStorage', {
    value: { getItem: () => null, setItem() {} },
    configurable: true,
  });

  const near = (o, d) => SPACE.fitChroma([Math.min(0.98, Math.max(0.05, o[0] + range(-d, d))), o[1], o[2]]);
  t.checksOf = times(26, (i) => {
    const list = i % 2 ? times(7, (k) => swatch(colour(), k)) : [];
    for (const k of times(i % 5, (x) => x)) {
      const o = colour();
      list.push(swatch(o, `a${k}`), swatch(near(o, 0.03), `b${k}`));
    }
    for (const g of times(i % 3, (x) => x)) {
      const s = spec();
      RAMP.generateRamp(whole(s)).forEach((x) =>
        list.push(swatch(x.oklch, `g${g}:${x.step}`, { group: `g${g}`, step: x.step })),
      );
    }
    const ignored = list.length > 2 && rnd() < 0.4 ? [[list[0].id, list[1].id].sort().join('|')] : [],
      s = { view: 'vision', flagE: one([10, 10, 4, 20]), flagV: one([6, 6, 3, 10]), ignored };
    const r = PCHECK.checksOf(list, s),
      p = (x) => x && [x.list.map((w) => w.id), x.words, x.fix, x.pairs];
    return [
      list.map(seen),
      s.flagE,
      s.flagV,
      ignored,
      r.grey.map(p),
      Object.fromEntries(r.vision.map((v) => [v.kind, p(v.problem)])),
    ];
  });
  t.inks = times(24, () => {
    const o = colour(),
      n = CHECK.printInfo(swatch(o, 0)).nearest[0];
    return [o, [n.name, n.hex.toLowerCase(), n.deltaE]];
  });

  // colours that suit ones already there: those come first, and only the new ones are made
  t.suggest = times(48, (i) => {
    const preset = GEN.PRESETS[i % 6].id,
      seed = Math.floor(rnd() * 2 ** 31),
      taken = times(i % 7, colour),
      count = one([1, 3, 5, 8]),
      hues = i % 3 ? [] : [colour()];
    return [
      seed,
      preset,
      taken,
      count,
      hues,
      GEN.generate({
        seed,
        count: taken.length + count,
        preset,
        locked: [...taken, ...times(count, () => null)],
        ...(hues.length ? { hues } : {}),
      }).slice(taken.length),
    ];
  });
}
