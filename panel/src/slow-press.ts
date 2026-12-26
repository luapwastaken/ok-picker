// Android's web view makes no click of a finger or pen that rests about half a second: a slow press on a tab, a swatch, a
// field or a row of a menu did nothing. Here it counts when it is lifted, as on Android's own buttons.
import { isText } from './window.ts';

const SLOW = 300; // ms: a press shorter than this is always the web view's to click
const DRIFT = 10; // px a resting finger may move
const CLICK_COMES = 80; // ms after the lift: the web view's click, if it makes one, is there by then
const SCROLLING = 100; // ms: a finger that stops a page in motion presses nothing

type Press = { target: Element; x: number; y: number; at: number };
let press: Press | null = null;
let due: ReturnType<typeof setTimeout> | undefined;
/** the click of the last press has been made here: one that still comes would be a second */
let made = false;
let scrolledAt = -Infinity;

/** What a button does while it is held (it shows its name, or opens a menu) is all that press does. */
export function pressSpent(): void {
  press = null;
}

function starts(event: PointerEvent): void {
  clearTimeout(due);
  made = false;
  const counts = event.isPrimary && event.pointerType !== 'mouse' && event.timeStamp - scrolledAt > SCROLLING;
  press = counts ? { target: event.target as Element, x: event.clientX, y: event.clientY, at: event.timeStamp } : null;
}

function moves(event: PointerEvent): void {
  if (press && Math.hypot(event.clientX - press.x, event.clientY - press.y) > DRIFT) press = null;
}

function lifts(event: PointerEvent): void {
  if (press && event.timeStamp - press.at > SLOW) due = setTimeout(click, CLICK_COMES, press);
  press = null;
}

function click({ target, x, y }: Press): void {
  made = true;
  if (isText(target)) (target as HTMLElement).focus();
  target.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: x, clientY: y, detail: 1 }));
}

function clicked(event: MouseEvent): void {
  if (!event.isTrusted) return;
  clearTimeout(due);
  if (!made) return;
  made = false;
  event.preventDefault();
  event.stopImmediatePropagation();
}

export function watchSlowPresses(): void {
  const listen = (type: string, then: (event: never) => void) =>
    addEventListener(type, then as EventListener, { capture: true });
  listen('pointerdown', starts);
  listen('pointermove', moves);
  listen('pointerup', lifts);
  listen('pointercancel', pressSpent);
  listen('click', clicked);
  listen('scroll', (event: Event) => (scrolledAt = event.timeStamp));
}
