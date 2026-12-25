// Mix: two colours mixed on screen or as paint, and which paints make the current colour. Until they are set by hand the
// ends are the current colour and the sub colour. Picking a step does not move them (model/anchor.ts).
import { useEffect, useMemo, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { DiamondIcon, DotsThreeIcon } from '@phosphor-icons/react';
import { cssColor, toHex, type Oklch } from 'dt:shared/color/index.ts';
import { toast } from 'dt:renderer/ui/toast.ts';
import { baseFor, hold, useAnchors } from '../model/anchor.ts';
import { MID_MAX, MID_MIN, mixer, paintsFor, PIGMENTS, stepsAlong, type Path, type Recipe } from '../model/mix.ts';
import { addRow, colourRow, current } from '../model/palettes.ts';
import { makeStore } from '../model/store.ts';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, dragOn, fromRgb, Note, openMenu, Pick, sourceItems, Steps, Switch, useOpen } from './kit.tsx';

/** `from`, `to`: an end set by hand. null: it follows the current colour, or the sub colour */
type Saved = { from: Oklch | null; to: Oklch | null; steps: number; path: Path; mid: number };
const store = makeStore<Saved>('cspPicker.gradient', { from: null, to: null, steps: 5, path: 'lab', mid: 0.5 });
const paints = makeStore<{ owned: string[]; most: 1 | 2 | 3 }>('cspPicker.paints', {
  owned: PIGMENTS.map((x) => x.id),
  most: 2,
});

const WHITE: Oklch = [1, 0, 0];
const PATHS: [Path, string][] = [
  ['lab', 'OKLab'],
  ['short', 'OKLCH, short hue'],
  ['long', 'OKLCH, long hue'],
  ['paint', 'Paint'],
];

/** the pointer's place along an element, 0..1 */
const along = (e: PointerEvent) => {
  const r = e.currentTarget.getBoundingClientRect();
  return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
};

export function MixTool(p: PartProps) {
  const s = store.use();
  const [pos, setPos] = useState<number | null>(null);
  const [open, toggle] = useOpen<'paints'>();
  useAnchors();
  const a = s.from ?? baseFor('mix', p.value);
  const b = s.to ?? (p.sub ? fromRgb(p.sub) : WHITE);
  const key = `${toHex(a)}${toHex(b)}`;
  const mix = useMemo(() => mixer(a, b, s.path, s.mid), [key, s.path, s.mid]); // eslint-disable-line react-hooks/exhaustive-deps
  const colours = useMemo(() => stepsAlong(mix, s.steps), [mix, s.steps]);
  const css = useMemo(
    () =>
      `linear-gradient(to right, ${stepsAlong(mix, 32)
        .map((c) => toHex(c))
        .join(', ')})`,
    [mix],
  );

  const mixTo = (t: number) => {
    const mixed = mix(t);
    setPos(t);
    hold('mix', a, mixed);
    p.onChange(mixed);
  };
  const onKey = (e: KeyboardEvent) => {
    const d = e.key === 'ArrowRight' ? 0.05 : e.key === 'ArrowLeft' ? -0.05 : 0;
    if (!d) return;
    e.preventDefault();
    p.g.onBegin();
    mixTo(Math.min(1, Math.max(0, (pos ?? 0.5) + d)));
  };
  // the marker only shows while the colour is still the one it points at
  const here = pos !== null && toHex(mix(pos)) === toHex(p.value);
  const end = (which: 'from' | 'to', name: string, follows: string, c: Oklch) => (
    <button
      type="button"
      className="gend"
      aria-label={name}
      title={name}
      style={{ background: cssColor(c) }}
      onClick={(e) =>
        openMenu(e.currentTarget, [
          { label: follows, checked: !s[which], onSelect: () => store.set({ [which]: null }) },
          { header: 'Pin' },
          ...sourceItems(p, (x) => store.set({ [which]: x })),
        ])
      }
    />
  );
  const keep = () => {
    addRow(colourRow(colours, 'Gradient'));
    toast.show({ message: `Gradient added to ${current().name}` });
  };
  return (
    <div className="tool">
      <div className="gbarrow">
        {end('from', 'End A', 'Follow current colour', a)}
        <div className="gcol">
          <div
            className="gbar"
            role="slider"
            tabIndex={0}
            aria-label="Mix"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round((pos ?? 0) * 100)}
            style={{ background: css }}
            {...dragOn((e) => mixTo(along(e)), p.g.onBegin)}
            onKeyDown={onKey}
          >
            {here && <i className="gmark" style={{ left: `${pos! * 100}%`, background: toHex(p.value) }} />}
          </div>
          <div
            className="gmid"
            title="Midpoint (double-click: back to the middle)"
            {...dragOn((e) => store.set({ mid: Math.min(MID_MAX, Math.max(MID_MIN, along(e))) }))}
            onDoubleClick={() => store.set({ mid: 0.5 })}
          >
            <span style={{ left: `${s.mid * 100}%` }}>
              <DiamondIcon size={10} weight="fill" />
            </span>
          </div>
        </div>
        {end('to', 'End B', 'Follow sub colour', b)}
      </div>
      <Steps label="Gradient" p={p} chips={colours.map((oklch) => ({ oklch }))} onPick={(c) => p.take('mix', a, c)} />
      <div className="picks" data-n="mix">
        <Pick
          label="Mode"
          value={PATHS.find(([v]) => v === s.path)![1]}
          items={() =>
            PATHS.map(([v, l]) => ({ label: l, checked: v === s.path, onSelect: () => store.set({ path: v }) }))
          }
        />
        <Pick
          label="Steps"
          value={String(s.steps)}
          width={90}
          items={() =>
            [3, 4, 5, 6, 7, 8, 9, 10, 11, 12].map((n) => ({
              label: String(n),
              checked: n === s.steps,
              onSelect: () => store.set({ steps: n }),
            }))
          }
        />
        <button
          type="button"
          className="gbtn gicon"
          aria-label="Gradient options"
          onClick={(e) =>
            openMenu(e.currentTarget, [
              { label: 'Swap ends', onSelect: () => store.set({ from: b, to: a }) },
              { label: 'Reset midpoint', disabled: s.mid === 0.5, onSelect: () => store.set({ mid: 0.5 }) },
            ])
          }
        >
          <DotsThreeIcon size={18} weight="bold" />
        </button>
      </div>
      <Bar>
        <Btn on={open === 'paints'} onClick={() => toggle('paints')}>
          Paint recipe
        </Btn>
        <span className="grow" />
        <Btn onClick={keep}>Add to palette</Btn>
      </Bar>
      {open === 'paints' && <Paints p={p} />}
    </div>
  );
}

/** which paints make the current colour: worked out once the colour rests, since threes take a moment */
function Paints({ p }: { p: PartProps }) {
  const { owned, most } = paints.use();
  const [list, setList] = useState<Recipe[] | null>(null);
  const hex = toHex(p.value);
  useEffect(() => {
    const t = setTimeout(() => setList(owned.length ? paintsFor(p.value, owned, most) : []), 300);
    return () => clearTimeout(t);
  }, [hex, owned, most]); // eslint-disable-line react-hooks/exhaustive-deps
  const flip = (id: string) =>
    paints.set({ owned: owned.includes(id) ? owned.filter((x) => x !== id) : [...owned, id] });
  return (
    <div className="paints">
      <Switch
        label="Paints in a mix"
        value={String(most) as '1' | '2' | '3'}
        options={[
          ['1', '1 paint'],
          ['2', '2 paints'],
          ['3', '3 paints'],
        ]}
        onChange={(v) => paints.set({ most: Number(v) as 1 | 2 | 3 })}
      />
      <div className="recipes">
        {list?.map((r, i) => (
          <div className="recipe" key={i}>
            <button
              type="button"
              className="chip"
              aria-label={`Mix ${i + 1}, ${toHex(r.result)}`}
              title={toHex(r.result)}
              style={{ background: cssColor(r.result) }}
              onClick={() => p.set(r.result)}
            />
            <span>{r.parts.map((x) => `${x.parts} ${x.pigment.name}`).join(' + ')}</span>
            <small>ΔE {r.deltaE.toFixed(1)}</small>
          </div>
        ))}
        {list && !list.length && <Note>No paints chosen</Note>}
      </div>
      <div className="tubes" role="group" aria-label="Your paints">
        {PIGMENTS.map((x) => (
          <button
            key={x.id}
            type="button"
            className="tube"
            aria-pressed={owned.includes(x.id)}
            onClick={() => flip(x.id)}
          >
            <i className="dot" style={{ background: cssColor(x.oklch) }} />
            {x.name}
          </button>
        ))}
      </div>
    </div>
  );
}
