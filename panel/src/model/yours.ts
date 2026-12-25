// Vary's cards from what somebody has: it comes first, then five variations of it with the same grey values.
// The Krita version makes the same cards (krita/ok_picker/variations.py).
import { deltaE } from 'dt:shared/color/index.ts';
import { holdValue, valueOf } from 'dt:shared/color/value.ts';
import { relatives, type Base, type ColourCell } from 'dt:shared/palette/variations.ts';

export const YOURS = 'Yours';
const VARIATIONS = 5;
const CANDIDATES = 12;
/** below this chroma a colour is a grey: turning its hue changes nothing anyone could see */
const GREY = 0.03;
/** a grey varies as itself with a tint: this much chroma, in each of these hues, and no closer to black or white */
const TINT = 0.05;
const HUES = [0, 60, 120, 180, 240, 300];
const DARKEST = 0.05;
const LIGHTEST = 0.95;

const tinted = (base: Base, hue: number): Base => {
  if (base.locked) return base;
  const value = Math.min(LIGHTEST, Math.max(DARKEST, valueOf(base.base)));
  return { ...base, base: holdValue(value, TINT, hue) };
};

const apart = (one: ColourCell, other: ColourCell) =>
  one.bases.reduce((sum, base, i) => sum + deltaE(base.base, other.bases[i].base), 0);

/** the cell, then the five of its relatives that differ most from it and from each other; `depth` narrows them */
export function variationsOf(cell: ColourCell, depth: number, seed: number): ColourCell[] {
  const free = cell.bases.filter((base) => !base.locked);
  if (!free.length) return [cell];
  const grey = free.every((base) => base.base[1] < GREY);
  const parents = grey ? HUES.map((hue) => ({ ...cell, bases: cell.bases.map((base) => tinted(base, hue)) })) : [cell];
  const count = CANDIDATES / parents.length + 1;
  let left = parents.flatMap((parent, i) => relatives(parent, depth, seed + i, { count }).slice(1));
  const cells = [cell];
  while (left.length && cells.length <= VARIATIONS) {
    const gaps = left.map((candidate) => Math.min(...cells.map((chosen) => apart(chosen, candidate))));
    const next = left[gaps.indexOf(Math.max(...gaps))];
    cells.push(next);
    left = left.filter((candidate) => candidate !== next);
  }
  return cells;
}

export const yours = (bases: Base[], light: ColourCell['light'], seed: number): ColourCell[] =>
  variationsOf({ n: 1, kind: 'set', label: YOURS, detail: '', bases, light }, 1, seed); // eslint-disable-line id-length -- the name relatives() has for it
