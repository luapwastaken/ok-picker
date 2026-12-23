// Whole palettes made at once from the ones there: other colours under the same light, or the same colours under other
// lights. Seeded, so a seed always gives the same six.
import { toHex, type Oklch } from 'dt:shared/color/index.ts';
import { autoName } from 'dt:shared/palette/names.ts';

import {
  colourCells,
  KINDS,
  lightCells,
  MAX_DEPTH,
  nextSeed,
  pickedIds,
  rampAlternatives,
  rampsFor,
  relatives,
  subjectBases,
  type Base,
  type ColourCell,
  type LightCell,
  type Ramp,
} from 'dt:shared/palette/variations.ts';
import type { RampSpec } from 'dt:shared/types.ts';
import { newPalette, rampRow, type Palette } from './palettes.ts';
import { specOf, type RampDef } from './ramp.ts';
import { makeStore } from './store.ts';

export { KINDS, MAX_DEPTH, nextSeed };
export type { Base, Ramp };
export type Cell = ColourCell | LightCell;
export type VaryState = {
  mode: 'colours' | 'light';
  seed: number;
  path: number[];
  on: string[];
  tones: Record<string, string>;
  locked: string[];
};
export const varyStore = makeStore<VaryState>('cspPicker.vary', {
  mode: 'colours',
  seed: 240817,
  path: [],
  on: [],
  tones: {},
  locked: [],
});

/** what is varied: the palette's ramps, or the ramp being worked on */
export function basesOf(ramp: RampDef, p: Palette, locked: string[]): (Base & { id: string })[] {
  const rows = p.rows.filter((r) => r.ramp);
  if (!rows.length)
    return [{ id: 'ramp', name: 'Ramp', base: ramp.base, material: ramp.material, locked: locked.includes('ramp') }];
  return rows.map((r) => ({
    id: r.id,
    name: r.name,
    base: r.ramp!.base,
    material: r.ramp!.material,
    locked: locked.includes(r.id),
  }));
}
/** the ramp whose light, steps and push the cells take */
export const likeOf = (ramp: RampDef, p: Palette): RampSpec =>
  specOf(p.rows.filter((r) => r.ramp).at(-1)?.ramp ?? ramp);

export function cellsOf(bases: Base[], like: RampSpec, s: VaryState): Cell[] {
  const light = { light: like.light, shadow: like.shadow };
  const subjects = s.mode === 'colours' ? pickedIds(s.on, s.tones) : [];
  let cells: Cell[] =
    s.mode === 'light'
      ? lightCells({ seed: s.seed, bases, current: light })
      : colourCells({ seed: s.seed, current: bases, light, subjects });
  s.path.forEach((pick, i) => {
    const parent = cells[pick - 1];
    if (parent)
      cells =
        s.mode === 'light'
          ? relatives(parent as LightCell, i + 1, s.seed + i + 1)
          : relatives(parent as ColourCell, i + 1, s.seed + i + 1);
  });
  return cells;
}
export const cellRamps = (c: Cell, like: RampSpec): Ramp[] => rampsFor(c.bases, c.light, like);

const defOf = (
  base: Oklch,
  material: Base['material'],
  light: { light: Oklch; shadow: Oklch },
  like: RampSpec,
): RampDef => ({
  base,
  material,
  light: light.light,
  shadow: light.shadow,
  push: like.push ?? 0,
  hueShift: like.hueShift,
  sat: like.chromaCurve,
  steps: like.steps,
  edits: {},
});
/** a cell as a palette of ramps; a colour that changed is named for what it is now */
export function paletteOf(name: string, c: Cell, like: RampSpec, was: Base[]): Palette {
  const keep = !('kind' in c) || c.kind === 'picture';
  return newPalette(
    name,
    c.bases.map((b, i) =>
      rampRow(
        defOf(b.base, b.material, c.light, like),
        keep || (was[i] && toHex(was[i].base) === toHex(b.base)) ? b.name : autoName(b.base),
      ),
    ),
  );
}
/** one ramp for each subject, under the light there is */
export const fromSubjects = (name: string, s: VaryState, like: RampSpec): Palette =>
  newPalette(
    name,
    subjectBases(pickedIds(s.on, s.tones)).map((b) => rampRow(defOf(b.base, b.material, like, like), b.name)),
  );

/** other bases with the same grey value, each with its ramp */
export const sameValue = (r: RampDef) =>
  rampAlternatives({ seed: 1, base: { name: 'ramp', base: r.base, material: r.material }, light: r, like: specOf(r) });
