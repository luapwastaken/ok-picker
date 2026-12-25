// ≡ → Panel parts: the current layout's parts, each switched on or off (a tool: off, a tab, or pinned open) and dragged
// into order by its grip, with presets that reset which are on. It covers the panel below the title bar until Done.
import { useEffect, useRef, type PointerEvent } from 'react';
import { DotsSixVerticalIcon } from '@phosphor-icons/react';
import { toast } from 'dt:renderer/ui/toast.ts';
import { Toggle } from 'dt:renderer/ui/Toggle.tsx';
import type { PickerModel } from 'dt:shared/types.ts';
import { PARTS } from './index.tsx';
import { photoshop } from '../platform.ts';
import { Switch } from '../tools/kit.tsx';
import {
  applyPreset,
  isTool,
  layoutNow,
  movePart,
  placeOf,
  placeTool,
  PRESETS,
  restoreLayout,
  toggleSliderSet,
  togglePart,
  useParts,
  type Layout,
  type LayoutId,
  type PartId,
  type Place,
  type Preset,
} from './store.ts';

const PLACES: [Place, string][] = [
  ['off', 'Off'],
  ['tab', 'Tab'],
  ['pinned', 'Pinned'],
];

const SETS: { m: PickerModel; label: string }[] = [
  { m: 'hsb', label: 'HSB' },
  { m: 'rgb', label: 'RGB' },
  { m: 'hsl', label: 'HSL' },
  { m: 'oklch', label: 'OKLCH' },
  { m: 'cmyk', label: '≈CMYK' },
];
/** each size of the panel has parts of its own; Photoshop has only the one */
const OF: Record<LayoutId, string> = { full: 'Large panel', compact: 'Compact panel', docked: 'Docked panel' };
const PRESET_NAME: Record<Preset, string> = { full: 'Full', compact: 'Compact', minimal: 'Minimal' };

export function PartsSheet({ layout, onDone }: { layout: LayoutId; onDone(): void }) {
  const st = useParts();
  const lay = st[layout];
  const list = useRef<HTMLDivElement>(null);
  const dragging = useRef<PartId | null>(null);
  const equal = (a: string[], b: string[]) => a.length === b.length && a.every((id) => b.includes(id));
  const same = (p: Preset) => equal(PRESETS[p].on, lay.on) && equal(PRESETS[p].tabs, lay.tabs);

  /** the parts the presets replaced can be put back, until one is changed by hand */
  const offer = useRef<{ id: string; made: Layout; was: Layout } | null>(null);
  const startFrom = (preset: Preset) => {
    if (same(preset)) return;
    const was = offer.current?.made === lay ? offer.current.was : lay;
    applyPreset(layout, preset);
    const id = toast.show({ message: `${PRESET_NAME[preset]} parts`, undo: () => restoreLayout(layout, was) });
    if (offer.current) toast.dismiss(offer.current.id);
    offer.current = { id, made: layoutNow(layout), was };
  };
  useEffect(() => {
    if (!offer.current || offer.current.made === lay) return;
    toast.dismiss(offer.current.id);
    offer.current = null;
  }, [lay]);

  // a grip drag: the row moves to wherever the finger is over
  const down = (id: PartId) => (e: PointerEvent<HTMLElement>) => {
    dragging.current = id;
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const move = (e: PointerEvent<HTMLElement>) => {
    const id = dragging.current;
    if (!id || !list.current) return;
    const rows = [...list.current.querySelectorAll<HTMLElement>('[data-part]')];
    const at = rows.findIndex((r) => e.clientY < r.getBoundingClientRect().bottom);
    const to = at < 0 ? rows.length - 1 : at;
    if (lay.order[to] !== id) movePart(layout, id, to);
  };
  const up = () => {
    dragging.current = null;
  };

  return (
    <div className="sheet" role="dialog" aria-label="Panel parts">
      <div className="sheethead">
        <span>Panel parts{!photoshop && ` · ${OF[layout]}`}</span>
        <button type="button" className="pair" onClick={onDone}>
          Done
        </button>
      </div>
      <div className="presets" role="group" aria-label="Start from">
        {(Object.keys(PRESETS) as Preset[]).map((p) => (
          <button key={p} type="button" className="cbtn" aria-pressed={same(p)} onClick={() => startFrom(p)}>
            {PRESET_NAME[p]}
          </button>
        ))}
      </div>
      <div className="plist" ref={list}>
        {lay.order.map((id) => {
          const on = lay.on.includes(id);
          return (
            <div key={id} className="prow" data-part={id} data-on={on || undefined}>
              <span
                className="pgrip"
                aria-label={`Move ${PARTS[id].label}`}
                onPointerDown={down(id)}
                onPointerMove={move}
                onPointerUp={up}
                onPointerCancel={up}
              >
                <DotsSixVerticalIcon size={18} weight="bold" />
              </span>
              <div className="pmain">
                {isTool(id) ? (
                  <div className="ptool">
                    <span>{PARTS[id].label}</span>
                    <Switch
                      label={PARTS[id].label}
                      options={PLACES}
                      value={placeOf(lay, id)}
                      onChange={(to) => placeTool(layout, id, to)}
                    />
                  </div>
                ) : (
                  <Toggle checked={on} label={PARTS[id].label} onChange={() => togglePart(layout, id)} quiet />
                )}
                {id === 'sliders' && on && (
                  <div className="psets" role="group" aria-label="Slider sets">
                    {SETS.map(({ m, label }) => (
                      <button
                        key={m}
                        type="button"
                        className="cbtn"
                        aria-pressed={st.sliderSets.includes(m)}
                        onClick={() => toggleSliderSet(m)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
