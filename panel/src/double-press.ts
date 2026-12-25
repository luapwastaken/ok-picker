// A double click on a tab or on a button with a menu is one press. A tool that opens or closes moves the panel, and in a low
// panel a menu lies on its button: the second press would meet whatever is under the pointer by then.
const DOUBLE = 250; // ms from the end of the first press to the second
const NEAR = 12; // px between them
const NEAR_WITH_A_FINGER = 24; // it meets the same spot less exactly

const NEVER = { x: 0, y: 0, at: -Infinity };
let last = NEVER; // where and when the pointer clicked last
let once = NEVER; // the click a second one must not follow
let swallowing = false;

/** Called for what a click has just done: a second press right after it, on the same spot, does nothing. */
export function pressOnce(): void {
  once = last;
}

function guard(event: MouseEvent): void {
  if (event.type === 'pointerdown') {
    const reach = (event as PointerEvent).pointerType === 'touch' ? NEAR_WITH_A_FINGER : NEAR;
    const near = Math.hypot(event.clientX - once.x, event.clientY - once.y) < reach;
    swallowing = near && event.timeStamp - once.at < DOUBLE;
  }
  const byKeyboard = event.type === 'click' && event.detail === 0;
  if (swallowing && !byKeyboard) {
    event.preventDefault();
    event.stopImmediatePropagation();
  } else if (event.type === 'click') {
    last = byKeyboard ? NEVER : { x: event.clientX, y: event.clientY, at: event.timeStamp };
  }
}

for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click', 'dblclick'] as const) {
  addEventListener(type, guard, { capture: true });
}
