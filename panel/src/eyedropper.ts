// Design Tools' Picker reads globalThis.EyeDropper at module load, so this is imported first.
// open() asks native to hold Alt in CSP (its brush becomes the eyedropper), then resolves with the next CSP colour that differs
// from the one at open. It only observes onCspColor (main.tsx calls observe()); the echo rule is untouched.
import { bridge } from './bridge.ts';

type Rgb = { r: number; g: number; b: number };
const TIMEOUT = 15000;
const REPORTED_MS = 400;
let last: Rgb | null = null;
let cur: {
  base: Rgb | null;
  resolve(v: { sRGBHex: string }): void;
  reject(e: unknown): void;
  timer: ReturnType<typeof setTimeout>;
} | null = null;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((f) => f());
const hex = (c: Rgb) => '#' + [c.r, c.g, c.b].map((n) => n.toString(16).padStart(2, '0')).join('');

function settle() {
  if (!cur) return null;
  const c = cur;
  clearTimeout(c.timer);
  cur = null;
  bridge.eyedropper(false);
  notify();
  return c;
}
const abort = () => new DOMException('The eyedropper was cancelled', 'AbortError');
export const cancelEyedropper = () => settle()?.reject(abort());

export const eyedropperArmed = () => !!cur;
export const subscribeEyedropper = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));

/** every new, non-transparent colour CSP reports; `ours`: one this panel sent, on its way back, is not a pick */
export function observeCspColor(c: Rgb, ours: boolean) {
  last = { r: c.r, g: c.g, b: c.b };
  if (cur && ours) cur.base = last;
  const base = cur?.base;
  if (cur && (!base || base.r !== c.r || base.g !== c.g || base.b !== c.b)) settle()!.resolve({ sRGBHex: hex(c) });
}

/**
 * The canvas was pressed and let go. A new colour is reported within a moment; when none is, the one picked is the colour
 * there already was.
 */
export function canvasPicked() {
  const picked = cur;
  setTimeout(() => cur === picked && cancelEyedropper(), REPORTED_MS);
}

class PolyEyeDropper {
  open(): Promise<{ sRGBHex: string }> {
    if (cur) {
      // its button again: no eyedropper after all
      cancelEyedropper();
      return Promise.reject(abort());
    }
    return new Promise((resolve, reject) => {
      const timer = setTimeout(cancelEyedropper, TIMEOUT);
      cur = { base: last, resolve, reject, timer };
      bridge.eyedropper(true);
      notify();
    });
  }
}
// Replaces the browser's own eyedropper, which reads the screen (after colour management and zoom) and not the canvas.
(globalThis as { EyeDropper?: unknown }).EyeDropper = PolyEyeDropper;
