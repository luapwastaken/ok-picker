// The colours that settled: Recent (C1) shows them, Previous (C2) is the one before the current. Recent runs from the
// newest to the oldest; a colour used again keeps its place, or the swatches would trade places under the pointer.
// A colour settles once nothing has changed it for SETTLE_MS, whoever changed it (a drag here, a swatch, CSP's own
// wheel or eyedropper), so a drag across the square adds one colour, not every step. Kept in localStorage.
import { useSyncExternalStore } from 'react';

const KEY = 'cspPicker.history';
const MAX = 13; // the current colour plus the 12 Recent shows
export const SETTLE_MS = 700;

let list: string[] = (() => {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(v) ? v.filter((h) => typeof h === 'string' && /^#[0-9a-f]{6}$/i.test(h)).slice(0, MAX) : [];
  } catch {
    return [];
  }
})();
const subs = new Set<() => void>();
const subscribe = (f: () => void) => (subs.add(f), () => void subs.delete(f));

/** the colour that settled last, and the one before it */
let last: { now?: string; before?: string } = { now: list[0], before: list[1] };

/** `hex` is the colour now */
export function settle(hex: string) {
  const h = hex.toLowerCase();
  if (last.now === h) return;
  last = { now: h, before: last.now };
  if (!list.includes(h)) list = [h, ...list].slice(0, MAX);
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {}
  subs.forEach((f) => f());
}

/** newest first; the current colour is among them once it has settled */
export const useHistory = (): string[] => useSyncExternalStore(subscribe, () => list);
/** the colour before `hex`, which is the one now */
export function usePrevious(hex: string): string | undefined {
  const { now, before } = useSyncExternalStore(subscribe, () => last);
  return now === hex ? before : now;
}
