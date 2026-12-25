// Palette: the palettes the person keeps, with files in and out.
import { useEffect, useRef, useState, type ClipboardEvent } from 'react';
import { DotsThreeIcon, ExportIcon, FolderOpenIcon, PlusIcon } from '@phosphor-icons/react';
import { cssColor } from 'dt:shared/color/index.ts';
import { surroundOf } from 'dt:renderer/tools/common/surround.ts';
import { LIGHTS, SETS } from 'dt:renderer/tools/illustration/scene.ts';
import type { MenuItem } from 'dt:renderer/ui/menu.ts';
import { toast } from 'dt:renderer/ui/toast.ts';
import { android, ICON } from '../platform.ts';
import { bridge, host } from '../bridge.ts';
import {
  ACCEPT,
  addColour,
  addPalette,
  addRow,
  base64,
  changeRow,
  coloursOf,
  duplicateRow,
  current,
  fileName,
  FORMATS,
  freeName,
  fromText,
  moveRow,
  newPalette,
  openPalette,
  rampRow,
  readFile,
  removeColour,
  removePalette,
  removeRow,
  renameColour,
  renamePalette,
  setHero,
  setLight,
  swatchesOf,
  usePalettes,
  viewStore,
  type Format,
  type Palette,
  type Row,
} from '../model/palettes.ts';
import { rampAt, rampStore } from '../model/ramp.ts';
import { undoable } from '../model/undo.ts';
import { openTool } from '../parts/store.ts';
import { Chips } from '../parts/chips.tsx';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, Note, openMenu, useOpen } from './kit.tsx';
import { Suggest } from './suggest.tsx';

const fail = (e: unknown) => toast.show({ kind: 'error', message: e instanceof Error ? e.message : String(e) });
const removing = (what: string, remove: () => void) => undoable(`${what} removed`, remove);

/** a file the person opened, from the panel's own file field or (Android) its file picker */
export async function takeFile(name: string, bytes: Uint8Array) {
  try {
    const p = await readFile(name, bytes);
    addPalette(p);
    toast.show({ message: `${p.name} opened` });
  } catch (e) {
    fail(e);
  }
}
export function takeText(text: string) {
  try {
    addRow(fromText(text));
  } catch (e) {
    fail(e);
  }
}
function save(how: 'save' | 'share', p: Palette, f: Format) {
  bridge[how](fileName(p.name, f.ext), 'application/octet-stream', base64(f.make(p.name, swatchesOf(p))));
}

type Entry =
  | { what: 'name'; value: string }
  | { what: 'row'; id: string; value: string }
  | { what: 'colour'; row: Row; i: number; value: string }
  | { what: 'paste'; value: string };

export function PaletteTool(p: PartProps) {
  const st = usePalettes();
  const pal = current(st);
  const file = useRef<HTMLInputElement>(null);
  const [entry, setEntry] = useState<Entry | null>(null);
  const [extra, toggle] = useOpen<'suggest'>();
  const view = viewStore.use();
  const has = pal.rows.length > 0;
  const open = () => (android && host ? bridge.open() : file.current!.click());
  const paste = () => {
    if (host) bridge.paste();
    else setEntry({ what: 'paste', value: '' });
  };
  const start = (rows: Row[], name = freeName()) => addPalette(newPalette(name, rows));

  const choose = (el: HTMLElement) =>
    openMenu(
      el,
      [
        ...st.list.map((x): MenuItem => ({
          label: x.name,
          checked: x.id === pal.id,
          strip: x.rows
            .flatMap((r) => coloursOf(x, r))
            .slice(0, 8)
            .map((c) => cssColor(c)),
          onSelect: () => openPalette(x.id),
        })),
        'separator',
        { label: 'New palette', onSelect: () => start([]) },
        {
          label: 'New from current colour',
          submenu: SETS.map((s) => ({
            label: s.label,
            strip: s.make(p.value[2]).map((c) => cssColor(c)),
            onSelect: () =>
              start(
                s.make(p.value[2]).map((base) => rampRow({ ...rampStore.get(), base, material: 'cloth', edits: {} })),
                s.label,
              ),
          })),
        },
      ],
      240,
    );
  const more = (el: HTMLElement) =>
    openMenu(el, [
      { label: 'Rename', onSelect: () => setEntry({ what: 'name', value: pal.name }) },
      { label: 'Paste colours', onSelect: paste },
      {
        label: 'Surround',
        submenu: (
          [
            ['plain', 'Panel'],
            ['grey', '18% grey'],
            ['ground', 'Palette background'],
          ] as const
        ).map(([v, label]) => ({
          label,
          checked: view.surround === v,
          onSelect: () => viewStore.set({ surround: v }),
        })),
      },
      {
        label: 'Colours from an image',
        submenu: [3, 4, 5, 6, 8, 10, 12, 16].map((n) => ({
          label: String(n),
          checked: view.colours === n,
          onSelect: () => viewStore.set({ colours: n }),
        })),
      },
      {
        label: 'Light on every ramp',
        disabled: !pal.rows.some((r) => r.ramp),
        submenu: LIGHTS.map((l) => ({
          label: l.label,
          strip: [cssColor(l.light), cssColor(l.shadow)],
          onSelect: () => undoable(`${l.label} on every ramp`, () => setLight(l.light, l.shadow)),
        })),
      },
      ...(android
        ? [
            {
              label: 'Share',
              disabled: !has,
              submenu: FORMATS.map((f) => ({ label: f.label, onSelect: () => save('share', pal, f) })),
            },
          ]
        : []),
      'separator',
      { label: 'Remove palette', danger: true, onSelect: () => removing(pal.name, removePalette) },
    ]);
  const done = () => {
    const v = entry?.value.trim();
    if (v && entry!.what === 'name') renamePalette(v);
    if (v && entry!.what === 'row') changeRow(entry!.id, { name: v });
    if (v && entry!.what === 'colour') renameColour(entry!.row, entry!.i, v);
    if (v && entry!.what === 'paste') takeText(v);
    setEntry(null);
  };
  const rowMenu = (r: Row, i: number, el: HTMLElement) =>
    openMenu(el, [
      ...(r.ramp
        ? [
            {
              label: 'Edit in Ramp',
              onSelect: () => {
                rampStore.set({ ...r.ramp!, follow: false });
                openTool(p.layout, 'ramp');
              },
            },
            {
              label: 'Replace with current ramp',
              onSelect: () => {
                const { follow: _, ...ramp } = { follow: false, ...rampAt(rampStore.get(), p.value) };
                undoable(`${r.name} replaced`, () => changeRow(r.id, { ramp }));
              },
            },
            { label: 'Hero ramp', checked: !!r.hero, onSelect: () => setHero(r.id, !r.hero) },
            'separator' as const,
          ]
        : []),
      { label: 'Rename', onSelect: () => setEntry({ what: 'row', id: r.id, value: r.name }) },
      { label: 'Duplicate', onSelect: () => duplicateRow(r) },
      { label: 'Move up', disabled: i === 0, onSelect: () => moveRow(r.id, -1) },
      { label: 'Move down', disabled: i === pal.rows.length - 1, onSelect: () => moveRow(r.id, 1) },
      'separator',
      { label: 'Remove', danger: true, onSelect: () => removing(r.name, () => removeRow(r.id)) },
    ]);
  const chipMenu = (r: Row) => (i: number, el: HTMLElement) =>
    openMenu(el, [
      {
        label: 'Set to current colour',
        onSelect: () =>
          undoable('Colour changed', () =>
            changeRow(r.id, { colours: r.colours.map((c, k) => (k === i ? p.value : c)) }),
          ),
      },
      { label: 'Rename', onSelect: () => setEntry({ what: 'colour', row: r, i, value: r.names?.[i] ?? '' }) },
      { label: 'Remove', danger: true, onSelect: () => removing('Colour', () => removeColour(r.id, i)) },
    ]);

  /** the row being named, or one of its colours: the field comes up there */
  const entryRow = entry?.what === 'row' ? entry.id : entry?.what === 'colour' ? entry.row.id : null;
  const field = entry && (
    <Field
      entry={entry}
      onChange={(value) => setEntry({ ...entry, value })}
      onDone={done}
      onCancel={() => setEntry(null)}
    />
  );

  return (
    <div className="tool">
      <div className="picks" data-n="palette">
        <button
          type="button"
          className="pickbtn"
          aria-label={`Palette: ${pal.name}`}
          aria-haspopup="menu"
          onClick={(e) => choose(e.currentTarget)}
        >
          <small>Palette</small>
          <span className="pickval">
            <b>{pal.name}</b>
          </span>
        </button>
        <button type="button" className="gbtn gicon" aria-label="Open file" title="Open file" onClick={open}>
          <FolderOpenIcon size={ICON} />
        </button>
        <button
          type="button"
          className="gbtn gicon"
          aria-label="Save as"
          title="Save as"
          disabled={!has}
          onClick={(e) =>
            openMenu(
              e.currentTarget,
              FORMATS.map((f) => ({ label: f.label, onSelect: () => save('save', pal, f) })),
              250,
            )
          }
        >
          <ExportIcon size={ICON} />
        </button>
        <button
          type="button"
          className="gbtn gicon"
          aria-label="Palette options"
          onClick={(e) => more(e.currentTarget)}
        >
          <DotsThreeIcon size={18} weight="bold" />
        </button>
      </div>
      {!entryRow && field}
      {!has && <Note>No colours yet</Note>}
      {has && (
        <div
          className="krows"
          data-surround={view.surround === 'plain' ? undefined : view.surround}
          style={view.surround === 'plain' ? undefined : { background: surroundOf(view.surround, swatchesOf(pal)) }}
        >
          {pal.rows.map((r, i) => (
            <div className="krow" key={r.id} data-loose={!r.ramp || undefined}>
              <div className="khead">
                <span className="kname">
                  {r.hero ? '★ ' : ''}
                  {r.name}
                </span>
                <button
                  type="button"
                  className="gbtn gicon kx"
                  aria-label={`${r.name} options`}
                  onClick={(e) => rowMenu(r, i, e.currentTarget)}
                >
                  <DotsThreeIcon size={16} weight="bold" />
                </button>
              </div>
              {entryRow === r.id && field}
              <Chips
                chips={coloursOf(pal, r).map((oklch, k) => ({ oklch, label: r.names?.[k] }))}
                current={p.value}
                onPick={p.set}
                onMenu={r.ramp ? undefined : chipMenu(r)}
                label={r.name}
              />
            </div>
          ))}
        </div>
      )}
      <Bar>
        <Btn onClick={() => addColour(p.value)}>
          <PlusIcon size={ICON} />
          Add colour
        </Btn>
        <Btn on={extra === 'suggest'} onClick={() => toggle('suggest')}>
          Suggest
        </Btn>
      </Bar>
      {extra === 'suggest' && <Suggest p={p} />}
      <input
        ref={file}
        type="file"
        accept={ACCEPT}
        hidden
        onChange={async (e) => {
          const f = e.target.files?.[0];
          e.target.value = '';
          if (f) await takeFile(f.name, new Uint8Array(await f.arrayBuffer()));
        }}
      />
    </div>
  );
}

const LABEL = { name: 'Palette name', row: 'Row name', colour: 'Colour name', paste: 'Colours' };
function Field({
  entry,
  onChange,
  onDone,
  onCancel,
}: {
  entry: Entry;
  onChange(v: string): void;
  onDone(): void;
  onCancel(): void;
}) {
  const el = useRef<HTMLInputElement>(null);
  useEffect(() => {
    el.current?.focus();
    el.current?.select();
  }, []);
  /** a pasted list comes in whole: an input field would join its lines */
  const onPaste = (e: ClipboardEvent) => {
    if (entry.what !== 'paste') return;
    e.preventDefault();
    onChange(e.clipboardData.getData('text').replace(/\r?\n/g, ', '));
  };
  return (
    <div className="field">
      <input
        ref={el}
        aria-label={LABEL[entry.what]}
        value={entry.value}
        spellCheck={false}
        enterKeyHint="done"
        onPaste={onPaste}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') onDone();
          if (e.key === 'Escape') onCancel();
        }}
      />
      <Btn onClick={onDone}>OK</Btn>
    </div>
  );
}
