// What the picker's fixtures share: one generator for all of them (so their order matters) and the tables so far.
import { converter } from 'culori';
import { load, rng } from './load.mjs';

export { load };
const C = await load('src/shared/color/index.ts');
const P = await load('src/shared/color/picker.ts');
export const named = (await import(new URL('../../../node_modules/culori/src/colors/named.js', import.meta.url).href))
  .default;
export const toRgb = converter('rgb');

export const rand = rng(20261008);
export const pick = (xs) => xs[Math.floor(rand() * xs.length)];
export const between = (a, b) => a + rand() * (b - a);

export const out = {};
export const table = (columns, rows) => ({ columns, rows });
export const safe = (f) => {
  try {
    return f();
  } catch {
    return undefined;
  }
};

/** a colour of every kind the pickers meet: in gamut, out of it, near its edge, grey, at the ends */
export function sample() {
  const k = rand();
  const l = rand();
  const h = rand() * 360;
  if (k < 0.3) return [l, rand() * 0.2, h];
  if (k < 0.5) return [l, rand() * 0.45, h];
  if (k < 0.6) return [l, pick([0, 0, 1e-5, 3e-4, 6e-4, 1e-3]), h];
  if (k < 0.75) return [l, Math.max(0, P.maxChroma(l, h, 'srgb') * between(0.95, 1.05)), h];
  if (k < 0.8) return [pick([0, 1, 0.001, 0.999, 0.01, 0.99, -0.05, 1.05]), rand() * 0.3, h];
  if (k < 0.9) {
    const o = C.toOklch({ mode: 'hsv', h, s: pick([1, 0.9, rand()]), v: pick([1, 0.5, rand()]) }, h);
    return o;
  }
  return [l, rand() * 0.06, h];
}
export const samples = (n) => Array.from({ length: n }, sample);
