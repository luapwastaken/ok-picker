// The Square's areas, one per colour model (as Photoshop's picker does): the area shows two
// components of the model, a bar the third. HSB is saturation by brightness and HSL saturation by
// lightness, both with the hue on the bar; RGB is blue across and green up with red on the bar;
// the OKLCH model is the L by C plane (plane.ts). The maths here is the RGB and HSL areas' (the
// rest is hold.ts and plane.ts), pure so it runs in tests; the renderer only draws it.
import { LUMA } from './fast.ts';
import { hslHold } from './value.ts';
import type { Rgb255 } from './picker.ts';

const clamp = (v: number, lo: number, hi: number) => (v < lo ? lo : v > hi ? hi : v);

/** the colour at a point of the RGB area at red `r`: blue across (x, 0..1), green up (y, 0..1) */
export const rgbAt = (r: number, x: number, y: number): Rgb255 => [r, Math.round(y * 255), Math.round(x * 255)];
/** the point of the RGB area a colour stands at: [x, y], 0..1 */
export const rgbPos = ([, g, b]: Rgb255): [number, number] => [b / 255, g / 255];

/** the HSL area's iso-value line at hue `h`: [saturation, lightness] (0-100) from S 0 to S 100 */
export function hslLine(target: number, h: number, n = 24): [number, number][] {
  return Array.from({ length: n + 1 }, (_, i) => {
    const s = (100 * i) / n;
    return [s, hslHold(target, h, s)];
  });
}

/**
 * Where blue is allowed to run along the value line at red `r` (0-255), as 0..1 of the area's width:
 * value = 0.2126 R + 0.7152 G + 0.0722 B is a straight line in (B, G), and the square clips it.
 * Null where no colour at this red has the value.
 */
function reach(target: number, r: number): [number, number] | null {
  const rest = target - LUMA[0] * (r / 255);
  const lo = Math.max(0, (rest - LUMA[1]) / LUMA[2]);
  const hi = Math.min(1, rest / LUMA[2]);
  return lo <= hi + 1e-9 ? [lo, Math.max(lo, hi)] : null;
}

/** the iso-value line's height (green, 0..1) at blue `x`, before green is rounded to a byte */
export const rgbLineAt = (target: number, r: number, x: number): number =>
  clamp((target - LUMA[0] * (r / 255) - LUMA[2] * x) / LUMA[1], 0, 1);

/** the RGB area's iso-value line at red `r`: its two ends as [x, y] (0..1, y up), or null where there is none */
export function rgbLine(target: number, r: number): [[number, number], [number, number]] | null {
  const span = reach(target, r);
  if (!span) return null;
  return [[span[0], rgbLineAt(target, r, span[0])], [span[1], rgbLineAt(target, r, span[1])]];
}

/** the colour on that line at blue `x` (0..1; clamped to where the line is): the drag rides it. Null where there is no line. */
export function rgbOnLine(target: number, r: number, x: number): Rgb255 | null {
  const span = reach(target, r);
  if (!span) return null;
  const bx = clamp(x, span[0], span[1]);
  return rgbAt(r, bx, rgbLineAt(target, r, bx));
}

/** an sRGB colour with channels 0..1 */
export type Rgb01 = [number, number, number];

/** the pure hue `h` (degrees) in sRGB 0..1: one channel 1, one 0, the third between */
function pureRgb(h: number): Rgb01 {
  const f = (n: number) => {
    const k = (n + h / 60) % 6;
    return 1 - Math.max(0, Math.min(k, 4 - k, 1));
  };
  return [f(5), f(3), f(1)];
}

/**
 * Hold hue where the model has no hue to lock (RGB, ≈CMYK): the colours of HSB hue `h` whose channel `k`
 * (0 R, 1 G, 2 B) is `x` (0..1). Adding grey leaves a hue alone, so they lie on one segment, from the grey
 * at `x` out to where another channel reaches 0 or 1; its ends, as RGB 0..1.
 */
export function hueSegment(h: number, k: number, x: number): [Rgb01, Rgb01] {
  const p = pureRgb(h);
  const d = p.map((pj) => pj - p[k]) as Rgb01;
  let t = Infinity;
  for (const dj of d) {
    if (dj > 1e-9) t = Math.min(t, (1 - x) / dj);
    else if (dj < -1e-9) t = Math.min(t, x / -dj);
  }
  return [[x, x, x], [x + t * d[0], x + t * d[1], x + t * d[2]]];
}

/** how far along that segment `c` sits (its nearest point): 0 at the grey, 1 at the far end */
export function hueFraction(h: number, k: number, x: number, c: Rgb01): number {
  const [a, b] = hueSegment(h, k, x);
  const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  const dd = d[0] ** 2 + d[1] ** 2 + d[2] ** 2;
  return dd ? clamp(((c[0] - a[0]) * d[0] + (c[1] - a[1]) * d[1] + (c[2] - a[2]) * d[2]) / dd, 0, 1) : 0;
}

/** the colour a fraction `f` along that segment */
export function hueAt(h: number, k: number, x: number, f: number): Rgb01 {
  const [a, b] = hueSegment(h, k, x);
  return [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2])];
}

/** the colour on that segment nearest `c` (RGB 0..1): a drag on the RGB area rides the held hue */
export const nearestOfHue = (h: number, k: number, x: number, c: Rgb01): Rgb01 => hueAt(h, k, x, hueFraction(h, k, x, c));

/**
 * Both holds on: the one colour on that segment with the value `target` (luma, 0..1). Luma changes along the
 * segment at a steady rate (up or down), so it is a straight solve. Null where the segment doesn't reach that
 * value, or only at its grey (which has no hue): there both holds can't be kept, and the channel stops short.
 */
export function hueAtValue(h: number, k: number, x: number, target: number): Rgb01 | null {
  const [a, b] = hueSegment(h, k, x);
  const la = LUMA[0] * a[0] + LUMA[1] * a[1] + LUMA[2] * a[2];
  const lb = LUMA[0] * b[0] + LUMA[1] * b[1] + LUMA[2] * b[2];
  if (Math.abs(lb - la) < 1e-12) return null;
  const t = (target - la) / (lb - la);
  return t > 1e-6 && t <= 1 + 1e-9 ? hueAt(h, k, x, Math.min(t, 1)) : null;
}
