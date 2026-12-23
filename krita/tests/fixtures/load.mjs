// The Design Tools code, where the Krita files are, and the seeded generator: the files come out the same on every run.
import { registerHooks } from 'node:module';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const DT = fileURLToPath(new URL('../../../design-tools', import.meta.url));
export const load = (rel) => import(pathToFileURL(path.join(DT, rel)).href);
export const loadJson = async (rel) =>
  (await import(pathToFileURL(path.join(DT, rel)).href, { with: { type: 'json' } })).default;

// the panel's own files name Design Tools' files as dt:
registerHooks({
  resolve: (id, ctx, next) =>
    next(id.startsWith('dt:') ? pathToFileURL(path.join(DT, 'src', id.slice(3))).href : id, ctx),
});
export const loadPanel = (rel) => import(new URL(`../../../panel/${rel}`, import.meta.url).href);

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const TESTS = path.join(HERE, '..');
export const OK_PICKER = path.join(HERE, '..', '..', 'ok_picker');

/** mulberry32 */
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const b64 = (px) => Buffer.from(px.buffer, px.byteOffset, px.byteLength).toString('base64');
