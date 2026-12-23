// The things Light and Layers are shown on: surroundings, finishes, lit objects, the still life.
import { deflateSync } from 'node:zlib';
import { colour, load, mats, one, range, rnd, seen, slim, spec, swatch, t, times, whole } from './tool-common.mjs';

const RAMP = await load('src/shared/palette/ramp.ts');
const LAYER = await load('src/shared/palette/recipe.ts');
const ROWS = await load('src/renderer/tools/illustration/layers.ts');
const AROUND = await load('src/renderer/tools/common/surround.ts');
const FINISH = await load('src/renderer/tools/illustration/finish.ts');
const SHADE = await load('src/renderer/tools/illustration/shade.ts');
const C = await load('src/shared/color/index.ts');

export function sceneTools() {
  t.surround = [['grey', []], ...times(6, (i) => ['ground', times(4 + i, (k) => swatch(colour(), k))])].map(
    ([k, list]) => [k, list.map(seen), AROUND.surroundColour(k, list)],
  );

  t.finish = mats.map((m) => [m, FINISH.finishOf(m)]);
  t.finishPresets = FINISH.FINISH_PRESETS.map((f) => [f.id, f.label, f.material ?? null, f.surface]);
  const smallPic = 40;
  const objects = [['sphere'], ['cube'], ['cloth', 'curtain'], ['cloth', 'drape'], ['cloth', 'crumple']].flatMap(
    ([shape, fold]) => [0, 1, 2, 3].map((k) => [shape, fold ?? 'curtain', k]),
  );
  // the ramp and the finish vary with the light: the picture, one line per object, packed
  t.lit = objects.map(([shape, fold], i) => {
    const s = { ...spec(), material: mats[i % 12] },
      steps = RAMP.generateRamp(whole(s)).map((x) => x.oklch),
      banded = i % 5 === 4;
    const surface =
      i % 3 === 2
        ? { ...one(FINISH.FINISH_PRESETS).surface, ...(i % 2 ? { across: true } : {}) }
        : i % 4 === 1
          ? { ambient: rnd(), softness: rnd() }
          : {};
    const light = { azimuth: Math.round(range(-180, 180)), elevation: one([-70, -20, 0, 20, 45, 45, 80]) };
    const out = new Uint8ClampedArray(smallPic * smallPic * 4);
    SHADE.shade(
      SHADE.surface(shape, smallPic, fold),
      SHADE.lookOf({ steps, material: s.material, light: s.light, surface, banded, surround: null }),
      light,
      out,
    );
    return [
      shape,
      fold,
      smallPic,
      slim(s),
      surface,
      banded,
      light.azimuth,
      light.elevation,
      deflateSync(out).toString('base64'),
    ];
  });

  // the still life: which ramp each part shows, and the layers over a handful of pixels (the shapes themselves are drawn by the browser there)
  t.parts = times(24, (i) => {
    const list = times(i % 8, (k) => ({ id: `r${k}`, material: one(mats) }));
    return [list.map((r) => [r.id, r.material]), ROWS.defaultParts(list)];
  });
  t.still = times(8, (i) => {
    const n = 60,
      on = () => rnd() > 0.15,
      space = i % 4 === 3 ? 'linear' : 'srgb',
      part = times(5, (k) => k);
    const cell = () => {
      const a = Math.floor(rnd() * 5),
        b = (a + 1 + Math.floor(rnd() * 4)) % 5,
        w = one([1, 1, range(0.5, 1)]),
        c = part.map((k) => (k === a ? w : k === b ? 1 - w : 0)),
        m = () => one([0, 0, 1, rnd()]);
      return [c, c.indexOf(Math.max(...c)), m(), m(), m()];
    };
    const cells = times(n, cell),
      flats = part.map(() => C.rgb255(colour()));
    const still = {
      part: Uint8Array.from(cells, (c) => c[1]),
      shadow: Float32Array.from(cells, (c) => c[2]),
      light: Float32Array.from(cells, (c) => c[3]),
      rim: Float32Array.from(cells, (c) => c[4]),
    };
    const px = () =>
      Uint8ClampedArray.from(
        cells.flatMap((c) => [
          ...[0, 1, 2].map((ch) => Math.round(part.reduce((s, k) => s + c[0][k] * flats[k][ch], 0))),
          255,
        ]),
      );
    const cover = (ids) => Float32Array.from(cells, (c) => ids.reduce((s, k) => s + c[0][k], 0));
    const cast = part.filter(() => rnd() < 0.3),
      second = i % 2 ? part.filter((k) => !cast.includes(k) && rnd() < 0.5) : null;
    const rows = [
      ['rim', 'add'],
      ['mood', 'overlay'],
      ['light', one(['add', 'screen'])],
      ...(second ? [['shadow2', 'multiply']] : []),
      ['shadow', 'multiply'],
      ...(cast.length ? [['cast', 'multiply']] : []),
    ].map(([key, mode]) => ({
      key,
      mode,
      hex: C.toHex(colour()).toUpperCase(),
      pct: Math.round(range(5, 100)),
      on: on(),
    }));
    const targets = part.map((k) => (k === i % 7 ? null : [0, 1, 2].map(() => C.rgb255(colour())))),
      ids = ['box', 'ball', 'can', 'table', 'wall'];
    const [a, b] = [px(), px()],
      rgb = (d) => times(n, (p) => [...d.slice(p * 4, p * 4 + 3)]);
    ROWS.paintRecipe(
      still,
      a,
      rows,
      {
        character: cover(part.filter((k) => !cast.includes(k))),
        background: cover(cast),
        second: second && cover(second),
      },
      space,
    );
    ROWS.paintTargets(still, b, Object.fromEntries(ids.map((id, k) => [id, targets[k]])));
    return {
      cells: cells.map((c, p) => [c[0], c[1], still.shadow[p], still.light[p], still.rim[p]]),
      flats,
      cast,
      second,
      rows: rows.map((r) => [r.key, r.mode, r.hex, r.pct, r.on]),
      space,
      layers: rgb(a),
      targets,
      ramps: rgb(b),
    };
  });
  t.rims = times(12, () => {
    const s = spec(),
      quiet = whole(s);
    return [slim(s), LAYER.targetsFrom(quiet, RAMP.generateRamp(quiet)).rim];
  });
}
