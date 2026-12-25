// Who has the keyboard. On Windows the canvas keeps it, so Clip Studio's shortcuts work: the panel has it only while a
// field is being typed in or a menu is open. A press gives the panel the focus whatever the host does, and the host
// hands it back when the press is over. Never during one: that would end a drag halfway and close the menu under the
// pointer. On Android the panel's window takes the keyboard for a field and gives it back by itself (PanelWeb.kt): there
// only the ends of a press and of typing matter.
import { menu, menuStore } from 'dt:renderer/ui/menu.ts';
import { bridge } from './bridge.ts';
import { isText } from './window.ts';

let has = false;
let pressing = false;
/** the field the press has put the caret in, until something is typed in it */
let entered: HTMLInputElement | null = null;
/** the field Enter or Escape has ended the typing in, until it is left or pressed again */
let leaving: HTMLInputElement | null = null;
/** what waits for the press under way to be over */
const waiting: (() => void)[] = [];

/**
 * Something that moves what is under the pointer, after the press under way if there is one: between press and release it
 * would lose the click.
 */
export function afterPress(then: () => void) {
  if (pressing) waiting.push(then);
  else then();
}

function report() {
  const needs = menu.isOpen() || isText(document.activeElement);
  if (needs === has) return;
  has = needs;
  bridge.typing(needs);
}

function pressStarts(event: PointerEvent) {
  pressing = true;
  bridge.press(true);
  leaving = null;
  entered = isText(event.target) && document.activeElement !== event.target ? (event.target as HTMLInputElement) : null;
}

/**
 * A press anywhere else is the end of typing; most controls keep the focus where it is, so the field is left by hand. Not
 * for another field: it takes the focus by itself, and between the two Android would put its keyboard away.
 */
function leaveField(event: PointerEvent) {
  if (isText(document.activeElement) && !isText(event.target)) (document.activeElement as HTMLElement).blur();
}

function pressEnds() {
  if (!pressing) return;
  pressing = false;
  // after the click, which may open a menu or a field
  setTimeout(() => {
    if (pressing) return; // the next press is already under way, and its end is what counts
    // the press put the caret in the middle of the value, or with Shift held selected a part of it: typing is to replace all
    if (entered && entered === document.activeElement) entered.select();
    entered = null;
    for (const then of waiting.splice(0)) then();
    report();
    bridge.press(false);
  });
}

/** The release happened where the page could not see it: what is being dragged is told now, or it would stick to the mouse */
function releasedElsewhere(event: PointerEvent) {
  if (!pressing || event.buttons !== 0) return;
  event.stopPropagation();
  const dragged = event.target as Element;
  dragged.dispatchEvent(new PointerEvent('pointerup', event));
  if (dragged.hasPointerCapture(event.pointerId)) dragged.releasePointerCapture(event.pointerId);
}

/**
 * Enter and Escape are the end of typing, unless the field has something to say about what was typed. An empty field has
 * its old value back.
 */
function onKey(event: KeyboardEvent) {
  entered = null;
  if ((event.key !== 'Enter' && event.key !== 'Escape') || menu.isOpen() || !isText(event.target)) return;
  const field = event.target as HTMLInputElement;
  leaving = field;
  const leave = () => {
    if (leaving !== field) return;
    leaving = null;
    if (field.getAttribute('aria-invalid') !== 'true' || !field.value) field.blur();
    report();
  };
  // the field selects its value again in the next frame, which would put the caret back in it
  requestAnimationFrame(() => setTimeout(leave));
}

export function watchKeyboard() {
  addEventListener('pointerdown', pressStarts, true);
  // on the document, so after the window's listeners: a number field being left has to know of the press by then
  document.addEventListener('pointerdown', leaveField, true);
  addEventListener('pointerup', pressEnds, true);
  addEventListener('pointercancel', pressEnds, true);
  addEventListener('lostpointercapture', pressEnds, true);
  addEventListener('pointermove', releasedElsewhere, true);
  addEventListener('keydown', onKey, true);
  // (focusout also fires while the window itself changes hands, with the field still the active element)
  for (const type of ['focusin', 'focusout']) addEventListener(type, () => setTimeout(() => !pressing && report()));
  menuStore.subscribe(report);
}
