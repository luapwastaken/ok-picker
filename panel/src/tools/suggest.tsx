import { useMemo } from 'react';
import { ArrowsClockwiseIcon } from '@phosphor-icons/react';
import { toHex } from 'dt:shared/color/index.ts';
import { nextSeed } from 'dt:shared/palette/variations.ts';
import { NumberField } from 'dt:renderer/ui/NumberField.tsx';
import { toast } from 'dt:renderer/ui/toast.ts';
import { addColour, addRow, colourRow, current } from '../model/palettes.ts';
import { hasOwnHues, PRESETS, suggest, suggestStore } from '../model/suggest.ts';
import { ICON } from '../platform.ts';
import { Chips } from '../parts/chips.tsx';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, openMenu, Pick } from './kit.tsx';

/** Suggest, in the Palette tool */
export function Suggest({ p }: { p: PartProps }) {
  const s = suggestStore.use();
  const pal = current();
  const hue = s.from === 'current' || !pal.rows.length ? toHex(p.value) : '';
  const list = useMemo(() => suggest(s, p.value, pal), [s, pal, hue]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = suggestStore.set;
  return (
    <>
      <div className="picks">
        <Pick
          label="Style"
          value={PRESETS.find((x) => x.id === s.style)?.label}
          items={() =>
            PRESETS.map((x) => ({ label: x.label, checked: x.id === s.style, onSelect: () => set({ style: x.id }) }))
          }
        />
        <Pick
          label="Hues from"
          value={hasOwnHues(s.style) ? 'Style' : s.from === 'all' ? 'Palette' : 'Current'}
          disabled={hasOwnHues(s.style)}
          items={() => [
            { label: 'Palette', checked: s.from === 'all', onSelect: () => set({ from: 'all' }) },
            { label: 'Current colour', checked: s.from === 'current', onSelect: () => set({ from: 'current' }) },
          ]}
        />
        <Pick
          label="Colours"
          value={String(s.count)}
          width={90}
          items={() =>
            Array.from({ length: 11 }, (_, i) => i + 2).map((n) => ({
              label: String(n),
              checked: n === s.count,
              onSelect: () => set({ count: n }),
            }))
          }
        />
      </div>
      <Chips
        chips={list.map((oklch) => ({ oklch }))}
        current={p.value}
        onPick={p.set}
        label="Suggested"
        onMenu={(i, el) => openMenu(el, [{ label: 'Add to palette', onSelect: () => addColour(list[i]) }])}
      />
      <Bar>
        <Btn onClick={() => set({ seed: nextSeed(s.seed) })}>
          <ArrowsClockwiseIcon size={ICON} />
          New
        </Btn>
        <NumberField
          label="Seed"
          value={s.seed}
          min={0}
          max={999999}
          step={1}
          precision={0}
          width={104}
          onChange={(seed) => set({ seed })}
        />
        <span className="grow" />
        <Btn
          onClick={() => {
            addRow(colourRow(list, 'Suggested'));
            toast.show({ message: `${list.length} colours added to ${pal.name}` });
          }}
        >
          Add all
        </Btn>
      </Bar>
    </>
  );
}
