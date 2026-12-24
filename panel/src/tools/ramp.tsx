// Ramp: the current colour from highlight to deep shadow under a light, as Design Tools' Illustration makes it.
import { useMemo, useRef, useState, type PointerEvent } from 'react';
import { cssColor, type Oklch } from 'dt:shared/color/index.ts';
import { KELVIN, kelvinToColour } from 'dt:shared/color/kelvin.ts';
import { MATERIALS } from 'dt:shared/palette/ramp.ts';
import { wrapHue } from 'dt:shared/palette/space.ts';
import { LIGHTS, presetOf, SUBJECTS } from 'dt:renderer/tools/illustration/scene.ts';
import { NumberField } from 'dt:renderer/ui/NumberField.tsx';
import type { MenuItem } from 'dt:renderer/ui/menu.ts';
import { toast } from 'dt:renderer/ui/toast.ts';
import { addRow, current, rampRow } from '../model/palettes.ts';
import { hold } from '../model/anchor.ts';
import { kelvinOf } from '../model/kelvin.ts';
import { rampStore, stepsOf, useRamp, type RampDef, type Step } from '../model/ramp.ts';
import { sameValue } from '../model/vary.ts';
import { useSize } from './size.ts';
import { Bar, Btn, dragOn, openMenu, Pick, Slide, sourceItems, Steps, Strip, Switch, useProblem } from './kit.tsx';
import type { PartProps } from '../parts/types.ts';

const set = rampStore.set;
/** another colour for the ramp: the current colour changes too while the ramp follows it */
export function rebase(p: PartProps, r: { follow: boolean }, c: Oklch, more: Partial<RampDef> = {}) {
  set({ ...more, ...(r.follow ? {} : { base: c }) });
  if (!r.follow) return;
  hold('ramp', c, c); // c may be a step of the ramp shown, which would keep its old base
  p.set(c);
}

/** the scene's light, shared by Ramp and Light: a preset, its two colours, and the light's temperature */
export function LightRow({ p, r }: { p: PartProps; r: RampDef }) {
  const k = useMemo(() => kelvinOf(r.light), [r.light]);
  const [problem, tell] = useProblem();
  return (
    <>
      <div className="picks" data-n="light">
        <Pick
          label="Light"
          value={presetOf(r)?.label ?? 'Custom'}
          items={() =>
            LIGHTS.map((l) => ({
              label: l.label,
              strip: [cssColor(l.light), cssColor(l.shadow)],
              checked: presetOf(r)?.id === l.id,
              onSelect: () => set({ light: l.light, shadow: l.shadow }),
            }))
          }
        />
        <Pick
          label="Lit"
          colour={r.light}
          items={() => [{ header: 'Light colour' }, ...sourceItems(p, (light) => set({ light }))]}
        />
        <Pick
          label="Shade"
          colour={r.shadow}
          items={() => [{ header: 'Shadow colour' }, ...sourceItems(p, (shadow) => set({ shadow }))]}
        />
        <div className="kelvin">
          <small>Temp</small>
          <NumberField
            label="Temperature"
            hideLabel
            value={k}
            min={KELVIN.min}
            max={KELVIN.max}
            step={50}
            precision={0}
            unit="K"
            onChange={(v) => set({ light: kelvinToColour(v, r.light[0]) })}
            onError={tell}
          />
        </div>
      </div>
      {problem}
    </>
  );
}

type View = 'adjust' | 'curves' | 'same';
const VIEWS: [View, string][] = [
  ['adjust', 'Adjust'],
  ['curves', 'Curves'],
  ['same', 'Same value'],
];

export function RampTool(p: PartProps) {
  const r = useRamp(p.value);
  const steps = stepsOf(r);
  const [view, setView] = useState<View>('adjust');
  const edited = steps.some((s) => s.edited);
  const pick = (c: Oklch) => p.take('ramp', r.base, c);
  const stepMenu = (i: number, el: HTMLElement) => {
    const s = steps[i];
    openMenu(el, [
      {
        label: 'Use as base',
        disabled: s.step === 0,
        onSelect: () => {
          set({ edits: {} });
          rebase(p, r, s.oklch);
        },
      },
      { label: 'Set to current colour', onSelect: () => edit(r, s.step, p.value) },
      {
        label: 'Reset step',
        disabled: !s.edited,
        onSelect: () => {
          const { [s.step]: _, ...edits } = r.edits;
          set({ edits });
        },
      },
    ]);
  };
  const keep = () => {
    addRow(rampRow(r));
    toast.show({ message: `Ramp added to ${current().name}` });
  };
  return (
    <div className="tool">
      <Steps
        label="Ramp"
        p={p}
        chips={steps.map((s) => ({
          oklch: s.oklch,
          label: s.step === 0 ? 'Base' : s.step < 0 ? `Light ${-s.step}` : `Shadow ${s.step}`,
        }))}
        onPick={pick}
        onMenu={stepMenu}
        marks={(i) => steps[i].step === 0}
      />
      <div className="picks">
        <Pick
          label="Base"
          value={r.follow ? 'Follows' : 'Pinned'}
          colour={r.base}
          width={220}
          items={(): MenuItem[] => [
            {
              label: 'Follow current colour',
              checked: r.follow,
              onSelect: () => set(r.follow ? { follow: false, base: r.base } : { follow: true, edits: {} }),
            },
            { header: 'Pin' },
            ...sourceItems(p, (base) => set({ follow: false, base })),
            'separator',
            {
              label: 'Subject',
              submenu: SUBJECTS.map((s) => ({
                label: s.label,
                swatch: cssColor(s.base),
                onSelect: () => rebase(p, r, s.base, { material: s.material, edits: {} }),
              })),
            },
          ]}
        />
        <Pick
          label="Material"
          value={MATERIALS.find((m) => m.id === r.material)!.label}
          items={() =>
            MATERIALS.map((m) => ({
              label: m.label,
              checked: m.id === r.material,
              onSelect: () => set({ material: m.id }),
            }))
          }
        />
        <Pick
          label="Steps"
          value={String(r.steps)}
          width={90}
          items={() =>
            [3, 4, 5, 6, 7, 8, 9].map((n) => ({
              label: String(n),
              checked: n === r.steps,
              onSelect: () => set({ steps: n }),
            }))
          }
        />
      </div>
      <Switch label="Ramp settings" options={VIEWS} value={view} onChange={setView} />
      {view === 'adjust' && (
        <>
          <LightRow p={p} r={r} />
          <Slide
            label="Push"
            value={Math.round(r.push * 100)}
            min={0}
            max={200}
            unit="%"
            onChange={(v) => set({ push: v / 100 })}
          />
          <Slide
            label="Hue shift"
            value={Math.round(r.hueShift * 100)}
            min={-100}
            max={100}
            origin={0}
            unit="%"
            onChange={(v) => set({ hueShift: v / 100 })}
          />
          <Slide
            label="Saturation"
            value={Math.round(r.sat * 100)}
            min={-100}
            max={100}
            origin={0}
            unit="%"
            onChange={(v) => set({ sat: v / 100 })}
          />
        </>
      )}
      {view === 'curves' && <Curves r={r} steps={steps} />}
      {view === 'same' && (
        <div className="alts">
          {sameValue(r).map((a) => (
            <button
              key={a.hex}
              type="button"
              className="alt"
              aria-label={`Use ${a.hex}`}
              title={a.hex}
              onClick={() => rebase(p, r, a.base)}
            >
              <Strip colours={a.steps.map((s) => s.oklch)} />
            </button>
          ))}
        </div>
      )}
      <Bar>
        {edited && <Btn onClick={() => set({ edits: {} })}>Reset edited steps</Btn>}
        <span className="grow" />
        <Btn onClick={keep}>Add to palette</Btn>
      </Bar>
    </div>
  );
}

/** a step edited by hand keeps its colour; the base's own colour moves the ramp */
function edit(r: RampDef, step: number, c: Oklch) {
  if (step === 0) set({ follow: false, base: c });
  else set({ follow: false, base: r.base, edits: { ...r.edits, [step]: c } });
}

// ── curves: lightness, chroma and hue through the steps; a point is dragged up or down ──────────

type Channel = 0 | 1 | 2;
const LINES: { ch: Channel; name: string; cls: string }[] = [
  { ch: 0, name: 'Lightness', cls: 'cl' },
  { ch: 1, name: 'Chroma', cls: 'cc' },
  { ch: 2, name: 'Hue', cls: 'ch' },
];
const C_MAX = 0.4,
  H_SPAN = 60,
  PAD = 10;
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));
const unitOf = (ch: Channel, o: Oklch, base: Oklch) =>
  ch === 0 ? o[0] : ch === 1 ? o[1] / C_MAX : 0.5 + (((((o[2] - base[2]) % 360) + 540) % 360) - 180) / (2 * H_SPAN);
const withUnit = (ch: Channel, o: Oklch, base: Oklch, u: number): Oklch =>
  ch === 0
    ? [u, o[1], o[2]]
    : ch === 1
      ? [o[0], u * C_MAX, o[2]]
      : [o[0], o[1], wrapHue(base[2] + (u - 0.5) * 2 * H_SPAN)];

function Curves({ r, steps }: { r: RampDef; steps: Step[] }) {
  const { ref, width } = useSize();
  const [ch, setCh] = useState<Channel>(0);
  const H = 130;
  const x = (i: number) => ((i + 0.5) / steps.length) * width;
  const y = (u: number) => PAD + (1 - clamp(u, 0, 1)) * (H - 2 * PAD);
  // the hue line is drawn around the base's hue. While the base's own point is dragged that hue stays put, or the line
  // would move under a point that never does
  const centre = useRef(r.base);
  const dragged = useRef(r.base);
  if (String(r.base) !== String(dragged.current)) {
    centre.current = r.base;
    dragged.current = r.base;
  }
  const drag = useRef({ step: 0, start: r.base });
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const top = e.currentTarget.getBoundingClientRect().top;
    const { step, start } = drag.current;
    const to = withUnit(ch, start, centre.current, clamp(1 - (e.clientY - top - PAD) / (H - 2 * PAD), 0, 1));
    if (step === 0) dragged.current = to;
    edit(rampStore.get().follow ? r : rampStore.get(), step, to);
  };
  /** the whole column over a step takes the drag, so a finger needs no aim */
  const begin = (e: PointerEvent<SVGSVGElement>) => {
    const i = clamp(
      Math.floor(((e.clientX - e.currentTarget.getBoundingClientRect().left) / width) * steps.length),
      0,
      steps.length - 1,
    );
    drag.current = { step: steps[i].step, start: steps[i].oklch };
  };
  return (
    <div className="curves">
      <div className="gswitch" role="radiogroup" aria-label="Curve">
        {LINES.map((l) => (
          <button key={l.ch} type="button" role="radio" aria-checked={ch === l.ch} onClick={() => setCh(l.ch)}>
            <i className={l.cls} />
            {l.name}
          </button>
        ))}
      </div>
      <div ref={ref}>
        <svg width={width} height={H} role="group" aria-label="Ramp curves" {...dragOn(move, begin)}>
          {[0, 0.5, 1].map((u) => (
            <line key={u} className="grid" x1={0} x2={width} y1={y(u)} y2={y(u)} />
          ))}
          {LINES.map((l) => (
            <polyline
              key={l.ch}
              className={l.cls}
              data-on={l.ch === ch || undefined}
              points={steps.map((s, i) => `${x(i)},${y(unitOf(l.ch, s.oklch, centre.current))}`).join(' ')}
            />
          ))}
          {steps.map((s, i) => (
            <circle
              key={s.step}
              data-step={s.step}
              data-edited={s.edited || undefined}
              cx={x(i)}
              cy={y(unitOf(ch, s.oklch, centre.current))}
              r={5}
              style={{ fill: cssColor(s.oklch) }}
            />
          ))}
        </svg>
      </div>
    </div>
  );
}
