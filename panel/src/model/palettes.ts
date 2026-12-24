// The palettes: each a name and rows. A row is a ramp (kept as its settings, so it opens again), a gradient, or loose
// colours. Export and import go through Design Tools' own writers and readers.
import { toHex, type Oklch } from 'dt:shared/color/index.ts';
import { readPaletteFile } from 'dt:shared/color/palette-readers.ts';
import { holdValue, valueOf } from 'dt:shared/color/value.ts';
import { extractColours } from 'dt:shared/palette/extract.ts';
import { autoName } from 'dt:shared/palette/names.ts';
import { parseColours } from 'dt:shared/palette/paste.ts';
import { quietFor } from 'dt:shared/palette/ramp.ts';
import { writeAco, writeAse, writeGpl, writeKpl, writeProcreate } from 'dt:shared/palette/writers.ts';
import type { Swatch } from 'dt:shared/types.ts';
import { cleanRamp, isColour, specOf, stepsOf, type RampDef } from './ramp.ts';
import { makeStore } from './store.ts';

/** how the palette is shown, and how many colours an image gives */
export const viewStore = makeStore<{ surround: 'plain' | 'grey' | 'ground'; colours: number }>('cspPicker.palview', {
  surround: 'plain',
  colours: 8,
});

export type Row = { id: string; name: string; colours: Oklch[]; names?: string[]; ramp?: RampDef; hero?: boolean };
export type Palette = { id: string; name: string; rows: Row[] };
type State = { list: Palette[]; at: string };

let made = 0;
export const newId = (): string => `${Date.now().toString(36)}${(made++).toString(36)}`;
export const newPalette = (name: string, rows: Row[] = []): Palette => ({ id: newId(), name, rows });
export const rampRow = (ramp: RampDef, name?: string): Row => ({
  id: newId(),
  name: name ?? autoName(ramp.base),
  colours: [],
  ramp: cleanRamp(ramp),
});
export const colourRow = (colours: Oklch[], name = 'Colours', names?: string[]): Row => ({
  id: newId(),
  name,
  colours,
  ...(names?.some(Boolean) && { names }),
});

function cleanRow(r: Partial<Row>): Row | null {
  const colours = (Array.isArray(r.colours) ? r.colours : []).filter(isColour);
  if (!r.ramp && !colours.length) return null;
  return {
    id: typeof r.id === 'string' ? r.id : newId(),
    name: typeof r.name === 'string' ? r.name : 'Colours',
    colours,
    ...(Array.isArray(r.names) && { names: r.names.map(String) }),
    ...(r.ramp && { ramp: cleanRamp(r.ramp) }),
    ...(r.hero && { hero: true }),
  };
}
const cleanList = (rows: unknown): Row[] => (Array.isArray(rows) ? rows.map(cleanRow).filter((r) => r !== null) : []);
function clean(s: Partial<State>): State {
  const list = (Array.isArray(s.list) ? s.list : []).map((p): Palette => ({
    id: String(p.id ?? newId()),
    name: String(p.name ?? 'Palette'),
    rows: cleanList(p.rows),
  }));
  if (!list.length) list.push(newPalette('Palette 1'));
  return { list, at: list.some((p) => p.id === s.at) ? s.at! : list[0].id };
}
/** 1.x kept its gradients and ramps in one list: they become the first palette */
function first(): State {
  let rows: Row[] = [];
  try {
    rows = cleanList(JSON.parse(localStorage.getItem('cspPicker.kept') ?? '{}').rows);
  } catch {}
  return clean({ list: [newPalette('Palette 1', rows)] });
}
const store = makeStore<State>('cspPicker.palettes', first(), clean);

export const usePalettes = store.use;
export const watchPalettes = store.subscribe;
export const current = (s: State = store.get()): Palette => s.list.find((p) => p.id === s.at) ?? s.list[0];
const put = (p: Palette) => store.set({ list: store.get().list.map((x) => (x.id === p.id ? p : x)) });

export const openPalette = (id: string): void => store.set({ at: id });
export function addPalette(p: Palette): void {
  // an untouched empty palette makes way for the new one
  const keep = store.get().list.filter((x) => x.rows.length || !p.rows.length || !/^Palette \d+$/.test(x.name));
  store.set({ list: [...keep, p], at: p.id });
}
export function freeName(stem = 'Palette'): string {
  for (let n = 1; ; n++) if (!store.get().list.some((p) => p.name === `${stem} ${n}`)) return `${stem} ${n}`;
}
export const renamePalette = (name: string): void => put({ ...current(), name });
export function removePalette(): void {
  const s = store.get(),
    i = s.list.findIndex((p) => p.id === s.at);
  const list = s.list.filter((p) => p.id !== s.at);
  if (!list.length) list.push(newPalette('Palette 1'));
  store.set({ list, at: list[Math.min(i, list.length - 1)].id });
}
/** all palettes as they were, to put back (undo.ts) */
export const restore = (s: State): void => store.set(s);
export const snapshot = (): State => store.get();

export const addRow = (r: Row): void => put({ ...current(), rows: [...current().rows, r] });
export const changeRow = (id: string, patch: Partial<Row>): void =>
  put({ ...current(), rows: current().rows.map((r) => (r.id === id ? { ...r, ...patch } : r)) });
export const removeRow = (id: string): void => put({ ...current(), rows: current().rows.filter((r) => r.id !== id) });
export function moveRow(id: string, by: number): void {
  const rows = [...current().rows],
    i = rows.findIndex((r) => r.id === id),
    to = i + by;
  if (i < 0 || to < 0 || to >= rows.length) return;
  rows.splice(to, 0, ...rows.splice(i, 1));
  put({ ...current(), rows });
}
/** at most one hero: the other ramps lose a little chroma beside it */
export const setHero = (id: string, on: boolean): void =>
  put({
    ...current(),
    rows: current().rows.map(({ hero: _, ...r }) => (on && r.id === id ? { ...r, hero: true } : r)),
  });
/** the same light on every ramp */
export const setLight = (light: Oklch, shadow: Oklch): void =>
  put({ ...current(), rows: current().rows.map((r) => (r.ramp ? { ...r, ramp: { ...r.ramp, light, shadow } } : r)) });
/** the colour goes on the end of the palette's loose colours (once) */
export function addColour(c: Oklch): void {
  const p = current();
  const row = [...p.rows].reverse().find((r) => !r.ramp && r.name === 'Colours');
  if (!row) return addRow(colourRow([c]));
  if (row.colours.some((x) => toHex(x) === toHex(c))) return;
  changeRow(row.id, { colours: [...row.colours, c], ...(row.names && { names: [...row.names, ''] }) });
}
export function removeColour(id: string, i: number): void {
  const r = current().rows.find((x) => x.id === id);
  if (!r) return;
  const colours = r.colours.filter((_, k) => k !== i);
  if (!colours.length) return removeRow(id);
  changeRow(id, { colours, ...(r.names && { names: r.names.filter((_, k) => k !== i) }) });
}
export const duplicateRow = (r: Row): void => {
  const rows = [...current().rows];
  rows.splice(rows.findIndex((x) => x.id === r.id) + 1, 0, { ...r, id: newId(), hero: false });
  put({ ...current(), rows });
};
export const renameColour = (r: Row, i: number, name: string): void =>
  changeRow(r.id, { names: r.colours.map((_, k) => (k === i ? name : (r.names?.[k] ?? ''))) });
/** swatches given new colours, by id (swatchesOf): a loose colour, a step kept by hand, or a ramp's base, which its ramp follows */
export function recolour(changes: Record<string, Oklch>): void {
  const p = current();
  put({
    ...p,
    rows: p.rows.map((r) => {
      const mine = Object.entries(changes)
        .filter(([id]) => id.startsWith(`${r.id}:`))
        .map(([id, c]) => [Number(id.slice(r.id.length + 1)), c] as const);
      if (!mine.length) return r;
      if (!r.ramp) return { ...r, colours: r.colours.map((c, i) => mine.find(([k]) => k === i)?.[1] ?? c) };
      let { base, edits } = r.ramp;
      for (const [step, c] of mine) {
        if (step) edits = { ...edits, [step]: c };
        else base = quietOf(p, r) ? holdValue(valueOf(c), base[1], base[2]) : c; // a ramp beside the hero is shown with less chroma than its base has
      }
      return { ...r, ramp: { ...r.ramp, base, edits } };
    }),
  });
}

const quietOf = (p: Palette, r: Row) =>
  quietFor(
    { ...specOf(r.ramp!), hero: !!r.hero },
    p.rows.some((x) => x.hero && x.ramp),
  );
export const coloursOf = (p: Palette, r: Row): Oklch[] =>
  r.ramp ? stepsOf(r.ramp, quietOf(p, r)).map((s) => s.oklch) : r.colours;

export function swatchesOf(p: Palette): Swatch[] {
  return p.rows.flatMap((r): Swatch[] => {
    if (r.ramp)
      return stepsOf(r.ramp, quietOf(p, r)).map((s) => ({
        id: `${r.id}:${s.step}`,
        name: s.step ? `${r.name} ${s.step > 0 ? 'shadow' : 'light'} ${Math.abs(s.step)}` : r.name,
        role: null,
        oklch: s.oklch,
        type: 'process',
        group: r.id,
        step: s.step,
        ...(s.edited && { edited: true }),
      }));
    return r.colours.map((oklch, i) => ({
      id: `${r.id}:${i}`,
      name: r.names?.[i] || (r.name === 'Colours' ? autoName(oklch) : `${r.name} ${i + 1}`),
      role: null,
      oklch,
      type: 'process',
    }));
  });
}

// ── files ───────────────────────────────────────────────────────────────────────────────────────

export type Format = { ext: string; label: string; make(name: string, w: Swatch[]): Uint8Array | string };
export const FORMATS: Format[] = [
  { ext: 'aco', label: 'Clip Studio, Photoshop (.aco)', make: (_, w) => writeAco(w) },
  { ext: 'ase', label: 'Illustrator, InDesign (.ase)', make: writeAse },
  { ext: 'kpl', label: 'Krita (.kpl)', make: (n, w) => writeKpl(n, w) },
  { ext: 'gpl', label: 'GIMP, Inkscape (.gpl)', make: writeGpl },
  { ext: 'swatches', label: 'Procreate (.swatches)', make: writeProcreate },
  { ext: 'hex', label: 'Hex list (.hex)', make: (_, w) => w.map((x) => toHex(x.oklch).slice(1)).join('\n') + '\n' },
];
export function base64(data: Uint8Array | string): string {
  let s = '';
  for (const x of typeof data === 'string' ? new TextEncoder().encode(data) : data) s += String.fromCharCode(x);
  return btoa(s);
}
export const fileName = (name: string, ext: string): string =>
  `${name.replace(/[\\/:*?"<>|\u0000-\u001f]/g, ' ').trim() || 'Palette'}.${ext}`;

const PALETTE_EXTS = ['ase', 'aco', 'gpl', 'kpl', 'swatches', 'hex'] as const;
const IMAGE = /\.(png|jpe?g|webp|gif|bmp|avif)$/i;
export const ACCEPT = [...PALETTE_EXTS, 'json', 'css', 'txt', 'png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp']
  .map((e) => '.' + e)
  .join(',');

/** colours written out in any of the ways people paste them; throws when there are none */
export function fromText(text: string): Row {
  const got = parseColours(text);
  if (!got.colours.length) throw new Error('No colours in the text');
  return colourRow(
    got.colours,
    'Colours',
    got.names.map((n) => n ?? ''),
  );
}
/** the swatches a file gave: the readers write a file's groups into the names ("Skin / Light"), so each group is a row again */
function rowsFrom(swatches: Swatch[]): Row[] {
  const by = new Map<string, { names: string[]; colours: Oklch[] }>();
  for (const w of swatches) {
    const cut = w.name.indexOf(' / ');
    const group = cut > 0 ? w.name.slice(0, cut) : 'Colours';
    const row = by.get(group) ?? { names: [], colours: [] };
    row.names.push(cut > 0 ? w.name.slice(cut + 3) : w.name);
    row.colours.push(w.oklch);
    by.set(group, row);
  }
  return [...by].map(([name, r]) => colourRow(r.colours, name, r.names));
}
async function fromImage(bytes: Uint8Array): Promise<Row> {
  const img = await createImageBitmap(new Blob([bytes as BlobPart]));
  const k = Math.min(1, 200 / Math.max(img.width, img.height));
  const [w, h] = [Math.max(1, Math.round(img.width * k)), Math.max(1, Math.round(img.height * k))];
  const c = document.createElement('canvas');
  [c.width, c.height] = [w, h];
  const ctx = c.getContext('2d', { willReadFrequently: true })!;
  ctx.drawImage(img, 0, 0, w, h);
  return colourRow(
    extractColours(ctx.getImageData(0, 0, w, h).data, w, h, viewStore.get().colours).map((x) => x.oklch),
  );
}
/** any file the panel takes, as a palette named after it; throws with words for the person */
export async function readFile(file: string, bytes: Uint8Array): Promise<Palette> {
  const name = file.replace(/\.[^.]+$/, '') || 'Palette';
  const ext = file.split('.').pop()!.toLowerCase();
  if (IMAGE.test(file)) return newPalette(name, [await fromImage(bytes)]);
  const kind = PALETTE_EXTS.find((e) => e === ext);
  if (!kind) return newPalette(name, [fromText(new TextDecoder().decode(bytes))]);
  const got = readPaletteFile(kind, bytes, name);
  return newPalette(got.name || name, rowsFrom(got.swatches));
}
