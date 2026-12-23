// Mixing two colours: on screen (OKLab, or OKLCH round either way) or as paint, and which paints make a colour.
import type { Oklch } from 'dt:shared/color/index.ts';
import { colourOf, mixCurves, paintOf } from 'dt:shared/paint/km.ts';
import { PIGMENTS } from 'dt:shared/paint/pigments.ts';
import { recipes, type Recipe } from 'dt:shared/paint/recipe.ts';
import { fitChroma } from 'dt:shared/palette/space.ts';
import { bias, mixAt as screenMix, type Path as ScreenPath } from './screen-mix.ts';

export { MID_MAX, MID_MIN } from './screen-mix.ts';
export type Path = ScreenPath | 'paint';
export type { Recipe };
export { PIGMENTS };

/** a mixer for two ends: `t` 0 to 1 along them, `m` where the middle sits */
export function mixer(a: Oklch, b: Oklch, path: Path, m = 0.5): (t: number) => Oklch {
  if (path !== 'paint') return (t) => screenMix(a, b, t, path, m);
  const [pa, pb] = [paintOf({ oklch: a }), paintOf({ oklch: b })];
  return (t) => {
    const u = bias(t, m);
    if (u <= 0) return fitChroma(a);
    if (u >= 1) return fitChroma(b);
    return fitChroma(
      colourOf(
        mixCurves([
          { paint: pa, amount: 1 - u },
          { paint: pb, amount: u },
        ]),
      ),
    );
  };
}
export const stepsAlong = (mix: (t: number) => Oklch, n: number): Oklch[] =>
  Array.from({ length: n }, (_, i) => mix(n === 1 ? 0 : i / (n - 1)));

export const paintsFor = (target: Oklch, owned: string[], most: 1 | 2 | 3, count = 4): Recipe[] =>
  recipes(
    target,
    PIGMENTS.filter((p) => owned.includes(p.id)),
    { maxPigments: most, count },
  );
