// The room at the end of the page for the message that lies over it. Without it the page shifts, so it stays while a
// button is held or a menu is open: what is under the pointer would move away, and the menu would close with it.
import { menu, menuStore } from 'dt:renderer/ui/menu.ts';
import { toastStore } from 'dt:renderer/ui/toast.ts';
import { afterPress } from './keyboard.ts';

const page = document.documentElement;

function leaveNone() {
  if (!toastStore.get().length && !menu.isOpen()) delete page.dataset.message;
}

function follow() {
  if (toastStore.get().length) page.dataset.message = '';
  else afterPress(leaveNone);
}

export function watchMessages() {
  toastStore.subscribe(follow);
  menuStore.subscribe(follow);
}
