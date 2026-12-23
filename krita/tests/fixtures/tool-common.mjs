// What the tools' fixtures share: one generator for all of them (so their order matters) and the tables so far.
import { load, rng } from './load.mjs';

export { load };
const SPACE = await load('src/shared/palette/space.ts');
const RAMP = await load('src/shared/palette/ramp.ts');
const SCENE = await load('src/renderer/tools/illustration/scene.ts');

export const rnd = rng(20261222);
export const one = (xs) => xs[Math.floor(rnd() * xs.length)];
export const range = (a, b) => a + rnd() * (b - a);
export const times = (n, f) => Array.from({ length: n }, (_, i) => f(i));
/** any colour, most of them inside sRGB, some greys and some ends of the scale */
export const colour = () => {
  const k = rnd();
  if (k < 0.08) return [rnd(), 0, one([0, rnd() * 360])];
  if (k < 0.12)
    return one([
      [0, 0, 0],
      [1, 0, 0],
      [0.02, 0.01, 250],
      [0.985, 0.01, 90],
    ]);
  const o = [range(0.12, 0.96), range(0.01, 0.27), rnd() * 360];
  return k < 0.9 ? SPACE.fitChroma(o) : o;
};
export const t = {};

export const mats = RAMP.MATERIALS.map((m) => m.id);
export const spec = () => ({
  id: 'r',
  base: colour(),
  ...(rnd() < 0.7
    ? (({ light, shadow }) => ({ light, shadow }))(one(SCENE.LIGHTS))
    : { light: colour(), shadow: colour() }),
  material: one(mats),
  push: one([0, 0, 1, 2, range(0, 2)]),
  steps: 3 + Math.floor(rnd() * 7),
  hueShift: one([0, 0, range(-1, 1)]),
  chromaCurve: one([0, 0, range(-1, 1)]),
});
export const slim = ({ base, light, shadow, material, push, hueShift, chromaCurve, steps }) => ({
  base,
  light,
  shadow,
  material,
  push,
  hueShift,
  sat: chromaCurve,
  steps,
});
export const whole = (s) => ({ ...s, intensity: RAMP.intensityAt(s.push), hero: false });

export const swatch = (oklch, i, extra = {}) => ({
  id: String(i),
  name: '',
  role: null,
  oklch,
  type: 'process',
  ...extra,
});
export const seen = (w) => [w.id, w.name, w.oklch, w.group ?? null, w.step ?? 0];
