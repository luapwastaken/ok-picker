// Small stores kept in the web view's localStorage (useSyncExternalStore). A drag sets one many times a second, so the
// write waits for a pause; leaving the page writes what is left.
import { useSyncExternalStore } from 'react';

const waiting = new Map<string, () => void>();
let timer = 0;
const flush = () => {
  clearTimeout(timer);
  for (const f of waiting.values()) f();
  waiting.clear();
};
globalThis.addEventListener?.('pagehide', flush);
globalThis.document?.addEventListener('visibilitychange', () => document.hidden && flush());

export type Store<T> = {
  get(): T;
  set(patch: Partial<T>): void;
  use(): T;
  subscribe(onChange: () => void): () => void;
};

/** `clean` turns what was saved (any shape, from any older version) into a state */
export function makeStore<T extends object>(key: string, fresh: T, clean?: (saved: Partial<T>) => T): Store<T> {
  let state = fresh;
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? 'null');
    if (saved && typeof saved === 'object') state = clean ? clean(saved) : { ...fresh, ...saved };
  } catch {}
  const subs = new Set<() => void>();
  const subscribe = (f: () => void) => (subs.add(f), () => void subs.delete(f));
  return {
    get: () => state,
    set(patch) {
      state = { ...state, ...patch };
      waiting.set(key, () => {
        try {
          localStorage.setItem(key, JSON.stringify(state));
        } catch {}
      });
      clearTimeout(timer);
      timer = setTimeout(flush, 200) as unknown as number;
      subs.forEach((f) => f());
    },
    use: () => useSyncExternalStore(subscribe, () => state),
    subscribe,
  };
}
