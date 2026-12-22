// Check: do the palette's colours stay apart in grey, and for people who see colour differently?
import { cssColor, simulateCvd, type Cvd, type Oklch } from 'dt:shared/color/index.ts';
import { greyOf, valueOf } from 'dt:shared/color/value.ts';
import { cvdClosest, valueCollisions } from 'dt:shared/palette/checks.ts';
import type { Swatch } from 'dt:shared/types.ts';
import { current, swatchesOf, usePalettes } from '../model/palettes.ts';
import { stepsOf, useRamp } from '../model/ramp.ts';
import type { PartProps } from '../parts/types.ts';

const VISION: [Cvd, string][] = [['protan', 'Protanopia'], ['deutan', 'Deuteranopia'], ['tritan', 'Tritanopia'], ['achromat', 'Achromatopsia']];

export function CheckTool(p: PartProps) {
  const r = useRamp(p.value);
  const pal = current(usePalettes());
  const all = swatchesOf(pal);
  const list: Swatch[] = all.length ? all : stepsOf(r).map((s) => ({ id: String(s.step), name: s.step ? `Step ${s.step}` : 'Base', role: null, oklch: s.oklch, type: 'process' }));
  // the steps of one ramp are close on purpose: pairs are looked for between rows, or in a ramp that is alone
  const apart = (a: Swatch, b: Swatch) => a.group === undefined || a.group !== b.group;
  const collisions = valueCollisions(list).filter((x) => apart(x.a, x.b));
  const row = (name: string, show: (o: Oklch) => Oklch, pair: { a: Swatch; b: Swatch; words: string } | null) => (
    <div className="checkrow" key={name}>
      <span className="hlbl">{name}</span>
      <span className="strip">{list.map((w) => <i key={w.id} style={{ background: cssColor(show(w.oklch)) }} />)}</span>
      {pair ? <Pair {...pair} p={p} /> : <span className="ok">Colours stay apart</span>}
    </div>
  );
  return (
    <div className="tool checks">
      <span className="hlbl">{all.length ? pal.name : 'Ramp'}</span>
      <span className="strip">{list.map((w) => <i key={w.id} style={{ background: cssColor(w.oklch) }} />)}</span>
      {row('Greyscale', (o) => greyOf(valueOf(o)), collisions[0] ? { a: collisions[0].a, b: collisions[0].b, words: collisions.length > 1 ? `${collisions.length} pairs the same grey` : 'Same grey' } : null)}
      {VISION.map(([kind, name]) => {
        const c = cvdClosest(list, kind, { skip: (a, b) => !apart(a, b) });
        return row(name, (o) => simulateCvd(o, kind), c?.flag ? { a: c.a, b: c.b, words: `Look alike, ΔE ${c.deltaE.toFixed(1)}` } : null);
      })}
    </div>
  );
}

function Pair({ a, b, words, p }: { a: Swatch; b: Swatch; words: string; p: PartProps }) {
  return (
    <span className="pair2">
      {[a, b].map((w) => <button key={w.id} type="button" className="chip" aria-label={w.name} title={w.name} style={{ background: cssColor(w.oklch) }} onClick={() => p.set(w.oklch)} />)}
      <small>{words}</small>
    </span>
  );
}
