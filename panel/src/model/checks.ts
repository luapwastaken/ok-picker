// What Check looks for in the palette (or, without one, the ramp), and the smallest moves that put it right.
import { simulateCvd, type Cvd, type Oklch } from 'dt:shared/color/index.ts';
import { valueOf } from 'dt:shared/color/value.ts';
import { cvdClosest, valueCollisions, type CvdClosest } from 'dt:shared/palette/checks.ts';
import type { Swatch } from 'dt:shared/types.ts';
import { partPair, spreadCluster, type FixRules } from 'dt:renderer/tools/common/adjust.ts';
import { makeStore } from './store.ts';

export const VISION: [Cvd, string][] = [
  ['protan', 'Protanopia'],
  ['deutan', 'Deuteranopia'],
  ['tritan', 'Tritanopia'],
  ['achromat', 'Achromatopsia'],
];
export type CheckState = {
  view: 'vision' | 'print';
  /** ΔE under which two colours look alike */ flagE: number;
  /** value steps under which two greys are one */ flagV: number;
  /** pairs meant to share a value */ ignored: string[];
};
export const checkStore = makeStore<CheckState>('cspPicker.check', {
  view: 'vision',
  flagE: 10,
  flagV: 6,
  ignored: [],
});

export type Problem = { list: Swatch[]; words: string; fix: Record<string, Oklch> | null; pairs: string[] };
const pairKey = (a: Swatch, b: Swatch) => [a.id, b.id].sort().join('|');
/** the steps of one ramp are close on purpose */
const apart = (a: Swatch, b: Swatch) => a.group === undefined || a.group !== b.group;

/** runs of colours that chain into one grey, darkest first */
function runsOf(pairs: { a: Swatch; b: Swatch }[]): Swatch[][] {
  const runs: Set<Swatch>[] = [];
  for (const { a, b } of pairs) {
    const hit = runs.filter((r) => r.has(a) || r.has(b));
    const all = new Set([a, b, ...hit.flatMap((r) => [...r])]);
    for (const r of hit) runs.splice(runs.indexOf(r), 1);
    runs.push(all);
  }
  return runs.map((r) => [...r].sort((a, b) => valueOf(a.oklch) - valueOf(b.oklch)));
}

export function checksOf(
  list: Swatch[],
  s: CheckState,
): { grey: Problem[]; vision: { kind: Cvd; name: string; problem: Problem | null }[] } {
  // a step kept by hand moves before a base, which takes its ramp with it
  const rules: FixRules = { rank: (w) => (w.step ? 0 : 1), contrast: [] };
  const bases = list.filter((w) => w.group === undefined || w.step === 0);
  const grey = runsOf(valueCollisions(bases, s.flagV / 100).filter((x) => !s.ignored.includes(pairKey(x.a, x.b)))).map(
    (run): Problem => {
      const rest = bases.filter((w) => !run.includes(w)).map((w) => valueOf(w.oklch));
      return {
        list: run,
        words: 'Same grey',
        fix: spreadCluster(run, s.flagV / 100, rest, rules).changes,
        pairs: run.flatMap((a, i) => run.slice(i + 1).map((b) => pairKey(a, b))),
      };
    },
  );
  for (const id of new Set(list.map((w) => w.group))) {
    const steps = id === undefined ? [] : list.filter((w) => w.group === id);
    const at = steps.findIndex(
      (w, i) =>
        i > 0 &&
        Math.abs(valueOf(w.oklch) - valueOf(steps[i - 1].oklch)) < s.flagV / 100 &&
        !s.ignored.includes(pairKey(w, steps[i - 1])),
    );
    if (at > 0)
      grey.push({
        list: [steps[at - 1], steps[at]],
        words: 'Steps too close',
        fix: null,
        pairs: [pairKey(steps[at - 1], steps[at])],
      });
  }
  const found = VISION.map(([kind, name]) => ({
    kind,
    name,
    c: cvdClosest(list, kind, { flagBelow: s.flagE, skip: (a, b) => !apart(a, b) }),
  }));
  const same = (x: CvdClosest | null, y: CvdClosest) => !!x?.flag && pairKey(x.a, x.b) === pairKey(y.a, y.b);
  return {
    grey,
    vision: found.map(({ kind, name, c }) => ({
      kind,
      name,
      // a pair that several kinds of vision merge is parted for all of them at once
      problem: c?.flag
        ? {
            list: [c.a, c.b],
            words: `Look alike, ΔE ${c.deltaE.toFixed(1)}`,
            fix: partPair(
              c.a,
              c.b,
              found.filter((x) => same(x.c, c)).map((x) => x.kind),
              s.flagE,
              list,
              rules,
            ).changes,
            pairs: [],
          }
        : null,
    })),
  };
}
export const asSeen =
  (kind: Cvd) =>
  (o: Oklch): Oklch =>
    simulateCvd(o, kind);
