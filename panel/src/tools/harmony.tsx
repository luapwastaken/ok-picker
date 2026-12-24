// Harmony: the colours that sit with the current one round the wheel.
import { PlusIcon } from '@phosphor-icons/react';
import type { Oklch } from 'dt:shared/color/index.ts';
import { harmony, type HarmonyKind } from 'dt:shared/palette/harmony.ts';
import { toast } from 'dt:renderer/ui/toast.ts';
import { baseFor, useAnchors } from '../model/anchor.ts';
import { addRow, colourRow, current } from '../model/palettes.ts';
import { Chips } from '../parts/chips.tsx';
import type { PartProps } from '../parts/types.ts';
import { ICON } from '../platform.ts';

const KINDS: [HarmonyKind, string][] = [
  ['complementary', 'Complement'],
  ['analogous', 'Analogous'],
  ['triad', 'Triad'],
  ['split', 'Split'],
  ['tetrad', 'Tetrad'],
];

export function HarmonyTool(p: PartProps) {
  useAnchors();
  const base = baseFor('harmony', p.value);
  return (
    <div className="tool hrows">
      {KINDS.map(([kind, name]) => {
        const chips: Oklch[] = [base, ...harmony(base, kind)]; // harmony() leaves the base out: lead with it
        return (
          <div className="hrow" key={kind}>
            <span className="hlbl">{name}</span>
            <Chips
              plain
              label={name}
              chips={chips.map((oklch) => ({ oklch }))}
              current={p.value}
              onPick={(c) => p.take('harmony', base, c)}
            />
            <button
              type="button"
              className="gbtn gicon"
              aria-label={`Add ${name} to the palette`}
              title="Add to palette"
              onClick={() => {
                addRow(colourRow(chips, name));
                toast.show({ message: `${name} added to ${current().name}` });
              }}
            >
              <PlusIcon size={ICON} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
