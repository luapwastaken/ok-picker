// Ramp, harmony, light, mixing, paint, layers and variations.
import { deflateSync } from 'node:zlib';
import { loadPanel } from './load.mjs';
import { colour, load, mats, one, range, rnd, slim, spec, t, times, whole } from './tool-common.mjs';

const RAMP = await load('src/shared/palette/ramp.ts');
const HARMONY = await load('src/shared/palette/harmony.ts');
const KELVIN = await load('src/shared/color/kelvin.ts');
const ZONES = await load('src/shared/palette/zones.ts');
const BALL = await load('src/renderer/tools/illustration/light-zones.ts');
const SCENE = await load('src/renderer/tools/illustration/scene.ts');
const KM = await load('src/shared/paint/km.ts');
const PAINTS = await load('src/shared/paint/pigments.ts');
const PAINT = await load('src/shared/paint/recipe.ts');
const LAYER = await load('src/shared/palette/recipe.ts');
const ROWS = await load('src/renderer/tools/illustration/layers.ts');
const VARY = await load('src/shared/palette/variations.ts');
const GEN = await load('src/shared/palette/generate.ts');
const C = await load('src/shared/color/index.ts');
const SPACE = await load('src/shared/palette/space.ts');
const { random } = await load('src/shared/palette/random.ts');
const MIX = await loadPanel('src/model/screen-mix.ts');
const YOURS = await loadPanel('src/model/yours.ts');

/** what Vary starts from: colours, greys and both ends of the scale; palettes with greys and with locked ramps */
const ORANGE = [0.59, 0.14, 40];
const BLUE = [0.5, 0.17, 262];
const GREY = [0.6, 0, 0];
const STARTS = [
  ...[ORANGE, BLUE, GREY, [0, 0, 0], [1, 0, 0], [0.4, 0.028, 200], [0.4, 0.032, 200], [0.7, 0.3, 140]].map((base) => [
    [base],
  ]),
  [[ORANGE], [BLUE]],
  [[ORANGE], [GREY]],
  [[GREY], [[0.2, 0.01, 90]]],
  [[ORANGE, true], [BLUE]],
  [[ORANGE, true], [GREY]],
  [[ORANGE, true]],
];

export function colourTools() {
  t.random = [0, 1, 7, 240817, 4294967295, 4294967296 + 5, 2 ** 31 - 1].map((seed) => {
    const f = random(seed);
    return [seed, times(8, f)];
  });

  t.ramp = times(260, () => {
    const s = spec(),
      quiet = one([0, 0, 0.15]);
    return [slim(s), quiet, RAMP.generateRamp(whole(s), quiet).map((x) => [x.step, x.oklch])];
  });

  t.harmony = times(40, () => {
    const o = colour();
    return [
      o,
      Object.fromEntries(
        ['complementary', 'analogous', 'triad', 'split', 'tetrad'].map((k) => [k, HARMONY.harmony(o, k)]),
      ),
    ];
  });
  t.kelvin = times(60, (i) => {
    const k = i < 12 ? 1000 * (i + 1) : Math.round(range(800, 13000)),
      l = one([0.9, range(0.2, 0.98)]);
    return [k, l, KELVIN.kelvinToColour(k, l)];
  });
  t.toKelvin = [...SCENE.LIGHTS.map((l) => l.light), ...times(16, colour)].map((o) => [o, KELVIN.colourToKelvin(o).k]);

  t.lights = SCENE.LIGHTS.map((l) => [l.id, l.label, l.light, l.shadow, l.strengths]);
  t.subjects = SCENE.SUBJECTS.map((s) => [s.id, s.label, s.base, s.material]);
  t.sets = SCENE.SETS.flatMap((s) => [0, 137.5, 301].map((h) => [s.id, s.label, h, s.make(h)]));

  t.zones = times(220, () => {
    const s = spec(),
      strengths = [one([1, range(0.1, 2)]), one([0.3, rnd()]), one([0.25, rnd()]), one([0.5, range(0, 1.5)])];
    const rim = one([null, colour()]),
      ground = one([ZONES.GROUND, colour()]);
    return [
      s.base,
      s.material,
      s.light,
      s.shadow,
      strengths,
      rim,
      ground,
      ZONES.zonesOf(s.base, s.material, ZONES.rigOf(s, strengths, { rim, ground })).zones,
    ];
  });
  t.ball = [
    [-40, 35, 1],
    [120, 10, 2.5],
    [0, 80, 0.4],
    [-150, -20, 1],
    [60, 55, 6],
  ].map(([a, e, sharp]) => {
    // one byte per pixel, packed: the picture is mostly flat areas
    return [a, e, sharp, deflateSync(BALL.zoneMap({ azimuth: a, elevation: e }, sharp).px).toString('base64')];
  });

  const PATHS = ['lab', 'short', 'long', 'paint'];
  t.mix = times(160, () => {
    const a = colour(),
      b = colour(),
      m = one([0.5, 0.5, range(0.1, 0.9)]),
      path = one(PATHS),
      ts = [0, 0.13, 0.5, 0.8, 1];
    if (path !== 'paint') return [a, b, path, m, ts.map((x) => MIX.mixAt(a, b, x, path, m))];
    const [pa, pb] = [KM.paintOf({ oklch: a }), KM.paintOf({ oklch: b })];
    return [
      a,
      b,
      path,
      m,
      ts.map((x) => {
        const u = MIX.bias(x, m);
        return SPACE.fitChroma(
          u <= 0
            ? a
            : u >= 1
              ? b
              : KM.colourOf(
                  KM.mixCurves([
                    { paint: pa, amount: 1 - u },
                    { paint: pb, amount: u },
                  ]),
                ),
        );
      }),
    ];
  });
  t.pigments = PAINTS.PIGMENTS.map((p) => [p.id, p.name, p.oklch, p.tint, p.opacity]);
  const box = PAINTS.PIGMENTS.map((p) => p.id);
  t.paint = times(9, (i) => {
    const owned = i < 3 ? box : box.filter(() => rnd() < 0.5),
      most = (i % 3) + 1,
      target = colour();
    return [
      target,
      owned,
      most,
      PAINT.recipes(
        target,
        PAINTS.PIGMENTS.filter((p) => owned.includes(p.id)),
        { maxPigments: most, count: 4 },
      ).map((r) => [r.parts.map((p) => [p.pigment.id, p.parts]), r.result, r.deltaE]),
    ];
  });

  t.layers = times(16, (i) => {
    const pair = one(SCENE.LIGHTS),
      space = i % 4 === 3 ? 'linear' : 'srgb',
      lightMode = one(['add', 'screen']);
    const specs = times(1 + (i % 5), () => ({ ...spec(), light: pair.light, shadow: pair.shadow }));
    const flats = specs.map((s, k) => ({
      id: `f${k}`,
      name: `Flat ${k}`,
      hex: C.toHex(s.base).toUpperCase(),
      material: s.material,
      star: rnd() < 0.25,
      background: rnd() < 0.25,
      targets: LAYER.targetsFrom(whole(s), RAMP.generateRamp(whole(s))),
    }));
    const r = LAYER.solveRecipe(flats, { space, lightMode });
    const on = ['shadow', 'shadow2', 'cast', 'light', 'rim', ...(rnd() < 0.5 ? ['mood'] : [])].filter(
      (k) => rnd() > 0.12,
    );
    const eyes = Object.fromEntries(['shadow', 'shadow2', 'cast', 'light'].map((k) => [k, on.includes(k)]));
    const rows = ROWS.rowsOf(
      r,
      flats,
      pair,
      { layerRim: 35, layerRimOn: on.includes('rim'), layerMood: 15, layerMoodOn: on.includes('mood') },
      eyes,
    );
    return {
      specs: specs.map(slim),
      flats: flats.map((f) => [
        f.id,
        f.name,
        f.hex,
        f.material,
        f.targets.shadow,
        f.targets.light,
        f.star,
        !!f.background,
      ]),
      space,
      lightMode,
      on,
      clip: r.shadow2?.clip ?? [],
      light: pair.light,
      shadow: pair.shadow,
      rows: rows.map((x) => [x.key, x.name, x.mode, x.hex, x.pct, x.on, x.note, x.fit, x.tone]),
      muddy: LAYER.muddyAll(flats, r, eyes).map((w) => [w.id, w.zone, w.kind]),
      text: LAYER.recipeText(rows, space === 'linear' ? 'Layers (linear)' : 'Layers'),
    };
  });

  t.generate = times(48, (i) => {
    const preset = GEN.PRESETS[i % 6].id,
      seed = Math.floor(rnd() * 2 ** 31),
      count = one([1, 2, 5, 5, 8, 12]),
      hues = times(i % 3, colour);
    return [seed, count, preset, hues, GEN.generate({ seed, count, preset, locked: [], hues })];
  });
  const cell = (c) => [c.label, c.bases.map((b) => [b.name, b.base, b.material]), c.light.light, c.light.shadow];
  const bases = (n) =>
    times(n, (i) => ({ name: `Base ${i}`, base: colour(), material: one(mats), locked: rnd() < 0.3 }));
  t.vary = times(14, (i) => {
    const current = bases(1 + (i % 6)),
      light = (({ light, shadow }) => ({ light, shadow }))(one(SCENE.LIGHTS)),
      seed = Math.floor(rnd() * 900000);
    const subjects =
      i % 3 === 2
        ? VARY.pickedIds(
            ['skin', 'hair', 'cloth', 'water', 'metal'].filter(() => rnd() < 0.7),
            { skin: 'skin-deep' },
          )
        : [];
    const colours = VARY.colourCells({ seed, current, light, subjects }),
      lights = VARY.lightCells({ seed, bases: current, current: light });
    const [p, q] = [Math.floor(rnd() * 6), Math.floor(rnd() * 6)],
      depth = 1 + (i % 3);
    return {
      seed,
      next: VARY.nextSeed(seed),
      current: current.map((b) => [b.name, b.base, b.material, b.locked]),
      light: [light.light, light.shadow],
      subjects,
      pick: [p, q],
      depth,
      colours: colours.map(cell),
      lights: lights.map(cell),
      nearColours: VARY.relatives(colours[p], depth, seed + 1).map(cell),
      nearLights: VARY.relatives(lights[q], depth, seed + 1).map(cell),
    };
  });
  t.yours = STARTS.map((start, i) => {
    const bases = start.map(([base, locked = false], k) => ({ name: `Base ${k}`, base, material: 'cloth', locked }));
    const light = { light: SCENE.LIGHTS[0].light, shadow: SCENE.LIGHTS[0].shadow };
    const seed = 240817 + i;
    const cells = YOURS.yours(bases, light, seed);
    return {
      seed,
      bases: bases.map((b) => [b.name, b.base, b.material, b.locked]),
      light: [light.light, light.shadow],
      cells: cells.map(cell),
      closer: YOURS.variationsOf(cells.at(-1), 2, seed + 1).map(cell),
    };
  });
  t.alternatives = times(20, () => {
    const s = spec();
    return [
      s.base,
      VARY.rampAlternatives({ seed: 1, base: { name: 'r', base: s.base, material: s.material }, light: s }).map(
        (a) => a.base,
      ),
    ];
  });
}
