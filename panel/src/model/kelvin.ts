// The temperature a light colour reads as.
import type { Oklch } from 'dt:shared/color/index.ts';
import { colourToKelvin, kelvinToColour } from 'dt:shared/color/kelvin.ts';

/** how far beside a typed temperature the search for it can land */
const NEAR = 50;

/** the way back is a search that ends a few kelvin beside: around it is the very number that was typed */
export function kelvinOf(light: Oklch): number {
  const { k } = colourToKelvin(light);
  const makesIt = (x: number) => String(kelvinToColour(x, light[0])) === String(light);
  for (let off = 0; off <= NEAR; off++) {
    if (makesIt(k + off)) return k + off;
    if (makesIt(k - off)) return k - off;
  }
  return k;
}
