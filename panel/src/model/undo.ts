// A change to the palettes that a toast offers to take back. Undo puts all palettes back as they were, so the offer goes
// as soon as anything else changes them: it would take that newer change along.
import { toast } from 'dt:renderer/ui/toast.ts';
import { restore, snapshot, watchPalettes } from './palettes.ts';

const offers = new Set<string>();
let list = snapshot().list;
/** a change made here, or its undo: the offers before it still fit */
let ours = false;

function quietly(change: () => void) {
  ours = true;
  change();
  ours = false;
}

watchPalettes(() => {
  if (snapshot().list === list) return;
  list = snapshot().list;
  if (!ours) offers.forEach((id) => toast.dismiss(id));
});

export function undoable(message: string, change: () => void) {
  const was = snapshot();
  quietly(change);
  const id = toast.show({
    message,
    undo: () => quietly(() => restore(was)),
    onClose: () => offers.delete(id),
  });
  offers.add(id);
}
