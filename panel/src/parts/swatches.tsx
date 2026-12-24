// Recent and Tints: rows of swatches under the picker.
import { hexToOklch } from 'dt:shared/color/index.ts';
import { fitChroma } from 'dt:shared/palette/space.ts';
import { baseFor, useAnchors } from '../model/anchor.ts';
import { Chips, PartHead } from './chips.tsx';
import { useHistory } from './history.ts';
import type { PartProps } from './types.ts';
import './swatches.css';

const GREY = 0.004; // below this chroma a colour is a grey: tints keep it grey

export function RecentPart(p: PartProps) {
  const hist = useHistory().slice(0, 12); // already distinct, newest first
  // the first colour ever counts at once: a row that came in with it would push the tools away under the pointer
  const colours = hist.length ? hist.map(hexToOklch) : [p.value];
  return (
    <div className="pswatch">
      {p.layout === 'full' && <PartHead>Recent</PartHead>}
      <Chips label="Recent colours" chips={colours.map((oklch) => ({ oklch }))} current={p.value} onPick={p.set} />
    </div>
  );
}

const LEVELS = [0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95];

export function TintsPart(p: PartProps) {
  useAnchors();
  const base = baseFor('tints', p.value);
  const chroma = base[1] < GREY ? 0 : base[1];
  return (
    <div className="pswatch">
      {p.layout === 'full' && <PartHead>Tints</PartHead>}
      <Chips
        label="Tints"
        chips={LEVELS.map((l) => ({ oklch: fitChroma([l, chroma, base[2]]) }))}
        current={p.value}
        onPick={(c) => p.take('tints', base, c)}
      />
    </div>
  );
}
