// The ramp the panel is working on: what it is made from, the steps edited by hand, and the spec Design Tools' ramp
// code takes. Light, Layers and Vary read the same ramp.
import type { Oklch } from 'dt:shared/color/index.ts';
import { DAYLIGHT, generateRamp, intensityAt, MATERIALS } from 'dt:shared/palette/ramp.ts';
import type { MaterialId, RampSpec } from 'dt:shared/types.ts';
import { baseFor, useAnchors } from './anchor.ts';
import { makeStore } from './store.ts';

export type RampLook = {
  light: Oklch;
  shadow: Oklch;
  material: MaterialId;
  /** 0 to 2: 0 % to 200 % */
  push: number;
  /** -1 to 1 */
  hueShift: number;
  sat: number;
  /** 3 to 9 */
  steps: number;
};
/** a ramp as it is kept: its base, its look, and the steps edited by hand, by step number (0 the base, minus lighter) */
export type RampDef = RampLook & { base: Oklch; edits: Record<number, Oklch> };
export type Step = { step: number; oklch: Oklch; edited: boolean };
/** `follow`: the base is the current colour */
export type RampState = RampDef & { follow: boolean };

const num = (v: unknown, lo: number, hi: number, d: number) =>
  typeof v === 'number' && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d;
export const isColour = (v: unknown): v is Oklch =>
  Array.isArray(v) && v.length === 3 && v.every((x) => typeof x === 'number' && Number.isFinite(x));

export const FRESH: RampState = {
  base: [0.6, 0.12, 40],
  follow: true,
  light: [...DAYLIGHT.light],
  shadow: [...DAYLIGHT.shadow],
  material: 'cloth',
  push: 0,
  hueShift: 0,
  sat: 0,
  steps: 5,
  edits: {},
};

/** any saved ramp made safe, field by field */
export function cleanRamp(s: Partial<RampDef> | null | undefined): RampDef {
  const edits = Object.entries(s?.edits ?? {}).filter(([k, v]) => Number.isInteger(Number(k)) && isColour(v));
  return {
    base: isColour(s?.base) ? s.base : FRESH.base,
    light: isColour(s?.light) ? s.light : FRESH.light,
    shadow: isColour(s?.shadow) ? s.shadow : FRESH.shadow,
    material: MATERIALS.some((m) => m.id === s?.material) ? s!.material! : 'cloth',
    push: num(s?.push, 0, 2, 0),
    hueShift: num(s?.hueShift, -1, 1, 0),
    sat: num(s?.sat, -1, 1, 0),
    steps: Math.round(num(s?.steps, 3, 9, 5)),
    edits: Object.fromEntries(edits),
  };
}

export const specOf = (r: RampDef, id = 'ramp', name?: string): RampSpec => ({
  id,
  base: r.base,
  light: r.light,
  shadow: r.shadow,
  material: r.material,
  push: r.push,
  intensity: intensityAt(r.push),
  steps: r.steps,
  hueShift: r.hueShift,
  chromaCurve: r.sat,
  hero: false,
  ...(name && { name }),
});

/** the ramp's steps, lightest first; `quiet` takes chroma off (the ramps beside a hero ramp) */
export const stepsOf = (r: RampDef, quiet = 0): Step[] =>
  generateRamp(specOf(r), quiet).map(({ step, oklch }) =>
    r.edits[step] ? { step, oklch: r.edits[step], edited: true } : { step, oklch, edited: false },
  );

/** 1.x kept one ramp with the gradient: its settings carry over */
function old(): Partial<RampState> {
  try {
    const g = JSON.parse(localStorage.getItem('cspPicker.gradient') ?? '{}');
    return { material: g.material, push: g.push, steps: g.rsteps };
  } catch {
    return {};
  }
}
const clean = (s: Partial<RampState>): RampState => ({ ...cleanRamp(s), follow: s.follow !== false });
export const rampStore = makeStore<RampState>('cspPicker.ramp', clean(old()), clean);

/** the ramp as it is shown while the current colour is `value` */
export const rampAt = (s: RampState, value: Oklch): RampDef => (s.follow ? { ...s, base: baseFor('ramp', value) } : s);
export function useRamp(value: Oklch): RampDef & { follow: boolean } {
  const s = rampStore.use();
  useAnchors();
  return { ...rampAt(s, value), follow: s.follow };
}
