// More colours for a palette: Design Tools' generator puts them into the gaps its own colours leave.
import type { Oklch } from 'dt:shared/color/index.ts';
import { generate, PRESETS } from 'dt:shared/palette/generate.ts';
import { current, swatchesOf, type Palette } from './palettes.ts';
import { makeStore } from './store.ts';

export { PRESETS };
export type SuggestState = {
  style: string;
  /** whose hues they follow */ from: 'all' | 'current';
  count: number;
  seed: number;
};
/** these styles bring their own hues: the palette's and the current colour's change nothing in them */
const OWN_HUES = ['warm', 'cool', 'editorial', 'tech'];
export const hasOwnHues = (style: string) => OWN_HUES.includes(style);

export const suggestStore = makeStore<SuggestState>('cspPicker.suggest', {
  style: PRESETS[0].id,
  from: 'all',
  count: 5,
  seed: 1,
});

export function suggest(s: SuggestState, value: Oklch, p: Palette = current()): Oklch[] {
  const own = swatchesOf(p)
    .filter((w) => w.group === undefined || w.step === 0)
    .map((w) => w.oklch);
  return generate({
    seed: s.seed,
    count: own.length + s.count,
    preset: s.style,
    locked: [...own, ...Array(s.count).fill(null)],
    ...((s.from === 'current' || !own.length) && { hues: [value] }),
  }).slice(own.length);
}
