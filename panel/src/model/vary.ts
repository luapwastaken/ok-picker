// Whole palettes made at once from the current colour, or from the open palette: other colours under the same light, or
// the same colours under other lights. Seeded, so a seed always gives the same six.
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
import { baseFor } from './anchor.ts';
import { newPalette, rampRow, type Palette, type Row } from './palettes.ts';
import { specOf, type RampDef } from './ramp.ts';
import { makeStore } from './store.ts';
import { variationsOf, yours, YOURS } from './yours.ts';

export { KINDS, MAX_DEPTH, nextSeed, YOURS };
export type { Base, Ramp };
export type Cell = ColourCell | LightCell;
export type VaryState = {
  /** what is varied: the current colour's ramp, or the open palette's ramps */
  from: 'current' | 'palette';
  mode: 'colours' | 'light';
  seed: number;
  /** More like this: the card picked at each step, and the bases (rootOf) the first cards were made from */
  path: number[];
  root: string;
  on: string[];
  tones: Record<string, string>;
  locked: string[];
};
export const varyStore = makeStore<VaryState>('cspPicker.vary', {
  from: 'current',
  mode: 'colours',
  seed: 240817,
  path: [],
  root: '',
  on: [],
  tones: {},
  locked: [],
});

export type Source = { bases: (Base & { id: string })[]; like: RampSpec };
/** the palette's ramps, and the one whose light, steps and push the cells take */
export const fromPalette = (rows: Row[], locked: string[]): Source => ({
  bases: rows.map((r) => ({
    id: r.id,
    name: r.name,
    base: r.ramp!.base,
    material: r.ramp!.material,
    locked: locked.includes(r.id),
  })),
  like: specOf(rows.at(-1)!.ramp!),
});
/** the current colour, developed as the Ramp tool's ramp is */
export function fromCurrent(value: Oklch, ramp: RampDef): Source {
  const base = baseFor('vary', value);
  return { bases: [{ id: 'current', name: autoName(base), base, material: ramp.material }], like: specOf(ramp) };
}

export const rootOf = (bases: Base[]): string => bases.map((b) => toHex(b.base)).join(' ');
/** another colour, or a palette changed since, starts again at the first cards */
export const pathOf = (s: VaryState, bases: Base[]): number[] => (s.root === rootOf(bases) ? s.path : []);

function colourCellsOf(bases: Base[], light: { light: Oklch; shadow: Oklch }, s: VaryState): ColourCell[] {
  const subjects = pickedIds(s.on, s.tones);
  let cells = subjects.length
    ? colourCells({ seed: s.seed, current: bases, light, subjects })
    : yours(bases, light, s.seed);
  const depth = subjects.length ? 1 : 2; // variations of yours are one step in already
  pathOf(s, bases).forEach((pick, i) => {
    const parent = cells[pick - 1];
    if (parent) cells = variationsOf(parent, depth + i, s.seed + i + 1);
  });
  return cells;
}
function lightCellsOf(bases: Base[], light: { light: Oklch; shadow: Oklch }, s: VaryState): LightCell[] {
  let cells = lightCells({ seed: s.seed, bases, current: light });
  pathOf(s, bases).forEach((pick, i) => {
    const parent = cells[pick - 1];
    if (parent) cells = relatives(parent, i + 1, s.seed + i + 1);
  });
  return cells;
}
export function cellsOf(bases: Base[], like: RampSpec, s: VaryState): Cell[] {
  const light = { light: like.light, shadow: like.shadow };
  return s.mode === 'light' ? lightCellsOf(bases, light, s) : colourCellsOf(bases, light, s);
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
