// A row made from the current colour (a ramp, a harmony, tints) must not move when one of its own swatches is picked:
// picking a shadow would otherwise make a new ramp from that shadow. So a pick remembers the colour the row was made
// from, and the row keeps it for as long as the current colour is the one picked. Any other colour starts it again.
import { toHex, type Oklch } from 'dt:shared/color/index.ts';
import { makeStore } from './store.ts';

export type Row = 'ramp' | 'harmony' | 'tints' | 'mix' | 'vary';
type Held = { base: Oklch; hex: string } | null;

const store = makeStore<Record<Row, Held>>('cspPicker.anchors', {
  ramp: null,
  harmony: null,
  tints: null,
  mix: null,
  vary: null,
});

export const useAnchors = store.use;
export const anchors = store.get;
/** `picked` was taken from the row made from `base` */
export const hold = (row: Row, base: Oklch, picked: Oklch): void => store.set({ [row]: { base, hex: toHex(picked) } });
/** the colour `row` is made from while the current colour is `value` */
export const baseFor = (row: Row, value: Oklch): Oklch => {
  const h = store.get()[row];
  return h && h.hex === toHex(value) ? h.base : value;
};
