// A drag goes on when another window takes the mouse in the middle of it, as Clip Studio does when it is made active. The
// browser ends the capture then, which looks like the button coming up. While the button is held the element has the mouse
// back with the next move over the panel; when the button came up elsewhere, the drag is over.
const down = new Set<number>(); // the pointers with a button down
let taken: { from: Element; pointer: number } | null = null;

const at = ({ clientX, clientY, screenX, screenY }: PointerEvent) => ({ clientX, clientY, screenX, screenY });

function over(event: PointerEvent): void {
  if (!taken) return;
  const { from, pointer } = taken;
  taken = null;
  down.delete(pointer);
  from.dispatchEvent(new PointerEvent('lostpointercapture', { ...at(event), pointerId: pointer, bubbles: true }));
}

function onLost(event: PointerEvent): void {
  const from = event.target;
  if (!down.has(event.pointerId) || !(from instanceof Element) || !from.isConnected) return;
  event.stopImmediatePropagation();
  taken = { from, pointer: event.pointerId };
}

function onMove(event: PointerEvent): void {
  if (taken?.pointer !== event.pointerId) return;
  if (event.buttons === 0) return over(event);
  const { from } = taken;
  taken = null;
  from.setPointerCapture(event.pointerId);
  if (from.contains(event.target as Node)) return;
  event.stopImmediatePropagation();
  from.dispatchEvent(new PointerEvent('pointermove', event));
}

export function watchTakenMouse(): void {
  const listen = (type: string, then: (event: PointerEvent) => void) =>
    addEventListener(type, then as EventListener, { capture: true });
  listen('pointerdown', (event) => {
    over(event);
    down.add(event.pointerId);
  });
  for (const type of ['pointerup', 'pointercancel']) {
    listen(type, (event) => {
      down.delete(event.pointerId);
      over(event);
    });
  }
  listen('lostpointercapture', onLost);
  listen('pointermove', onMove);
}
