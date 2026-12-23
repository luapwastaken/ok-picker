// Shadow and light layers for a drawing's flats: the palette's ramps (and the ramp being worked on) are the flats, and
// their own steps are what the layers have to land on. The solving is Design Tools'.
import { toHex, type Oklch } from 'dt:shared/color/index.ts';
import {
  muddyAll,
  recipeText,
  solveRecipe,
  targetsFrom,
  type Eyes,
  type FlatIn,
  type Recipe,
  type Space,
} from 'dt:shared/palette/recipe.ts';
import { rowsOf, type LayerKey, type Row } from 'dt:renderer/tools/illustration/layers.ts';
import type { Palette } from './palettes.ts';
import { specOf, stepsOf, type RampDef } from './ramp.ts';
import { makeStore } from './store.ts';

export type { FlatIn, LayerKey, Recipe, Row };
export type LayerState = {
  mode: 'add' | 'screen';
  space: Space;
  out: string[];
  background: string[];
  star: string[];
  off: LayerKey[];
  rim: number;
  mood: number;
  show: 'layers' | 'ramps' | 'flats';
};
export const layerStore = makeStore<LayerState>('cspPicker.layers', {
  mode: 'screen',
  space: 'srgb',
  out: [],
  background: [],
  star: [],
  off: ['mood'],
  rim: 35,
  mood: 15,
  show: 'layers',
});

const flat = (id: string, name: string, r: RampDef, s: LayerState): FlatIn => ({
  id,
  name,
  hex: toHex(r.base).toUpperCase(),
  material: r.material,
  star: s.star.includes(id),
  background: s.background.includes(id),
  targets: targetsFrom(specOf(r), stepsOf(r)),
});
/** the ramp being worked on, and the palette's ramps (without a copy of the same base) */
export function flatsOf(ramp: RampDef, p: Palette, s: LayerState): FlatIn[] {
  const kept = p.rows.filter((r) => r.ramp).map((r) => flat(r.id, r.name, r.ramp!, s));
  const now = flat('ramp', 'Ramp', ramp, s);
  return kept.some((f) => f.hex === now.hex) ? kept : [now, ...kept];
}
export const eyesOf = (s: LayerState): Eyes => ({
  shadow: !s.off.includes('shadow'),
  shadow2: !s.off.includes('shadow2'),
  cast: !s.off.includes('cast'),
  light: !s.off.includes('light'),
});
export const viewOf = (s: LayerState) => ({
  layerRim: s.rim,
  layerRimOn: !s.off.includes('rim'),
  layerMood: s.mood,
  layerMoodOn: !s.off.includes('mood'),
});

export type Solved = { flats: FlatIn[]; recipe: Recipe; space: Space };
export function solve(all: FlatIn[], s: LayerState): Solved | null {
  const flats = all.filter((f) => !s.out.includes(f.id));
  return flats.length
    ? { flats, recipe: solveRecipe(flats, { space: s.space, lightMode: s.mode }), space: s.space }
    : null;
}
export const layerRows = (x: Solved, light: { light: Oklch; shadow: Oklch }, s: LayerState): Row[] =>
  rowsOf(x.recipe, x.flats, light, viewOf(s), eyesOf(s));
export const muddy = (x: Solved, s: LayerState) => muddyAll(x.flats, x.recipe, eyesOf(s));
export const asText = (rows: Row[], s: LayerState): string =>
  recipeText(rows, s.space === 'linear' ? 'Layers (linear)' : 'Layers');
