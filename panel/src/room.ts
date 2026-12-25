// Where a message goes: at the bottom, clear of the button it answers to, with room to scroll the rest of the page past it.
import { menu, menuStore } from 'dt:renderer/ui/menu.ts';
import { toastStore } from 'dt:renderer/ui/toast.ts';
import { afterPress } from './keyboard.ts';

const page = document.documentElement;
const GAP = 8;

/** the button pressed last: for a row of a menu, the one that opened it */
let pressed: DOMRect | null = null;
/** the message placed last */
let placed: string | undefined;

function onPress(event: PointerEvent) {
  const target = event.target as Element;
  // Undo again and again: the next offer comes up in the same place. A menu is gone by then, its button is still there
  if (target.closest('.toasts, .pmenu')) return;
  pressed = target.closest('button')?.getBoundingClientRect() ?? null;
}

/** Over the button just pressed a message would take the next press on it: there it comes up above the button. */
function place() {
  const height = parseFloat(getComputedStyle(page).getPropertyValue('--toast-h'));
  const covered = pressed !== null && pressed.bottom > innerHeight - height - 2 * GAP;
  const fits = pressed !== null && pressed.top > height + GAP;
  page.style.setProperty('--lift', covered && fits ? `${innerHeight - pressed!.top - GAP / 2}px` : '0px');
}

/** in a window of another size the button is somewhere else */
function onResize() {
  pressed = null;
  place();
}

// Without the room for the message the page shifts, so it stays while a button is held or a menu is open: what is under
// the pointer would move away, and the menu would close with it.
function leaveNone() {
  if (!toastStore.get().length && !menu.isOpen()) delete page.dataset.message;
}

function follow() {
  const newest = toastStore.get().at(-1);
  if (!newest) return afterPress(leaveNone);
  page.dataset.message = '';
  if (newest.id !== placed) place();
  placed = newest.id;
}

export function watchMessages() {
  addEventListener('pointerdown', onPress, true);
  addEventListener('resize', onResize);
  toastStore.subscribe(follow);
  menuStore.subscribe(follow);
}
