// Vary: the current colour or the open palette and five variations of it, to compare, paint with and keep.
import { useMemo, useState, type MouseEvent } from 'react';
import { ArrowsClockwiseIcon, LockIcon, LockOpenIcon } from '@phosphor-icons/react';
import { cssColor } from 'dt:shared/color/index.ts';
import { toast } from 'dt:renderer/ui/toast.ts';
import {
  cellRamps,
  cellsOf,
  fromCurrent,
  fromPalette,
  fromSubjects,
  KINDS,
  MAX_DEPTH,
  nextSeed,
  paletteOf,
  pathOf,
  rootOf,
  varyStore,
  YOURS,
  type Ramp,
} from '../model/vary.ts';
import { addPalette, current, freeName, usePalettes } from '../model/palettes.ts';
import { useRamp } from '../model/ramp.ts';
import { ICON } from '../platform.ts';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, Strip, Switch, useOpen } from './kit.tsx';

const set = varyStore.set;
const flip = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

export function VaryTool(p: PartProps) {
  const r = useRamp(p.value);
  const pal = current(usePalettes());
  const s = varyStore.use();
  const [at, setAt] = useState(0);
  const [open, toggle] = useOpen<'subjects' | 'locks'>();
  const rows = pal.rows.filter((row) => row.ramp);
  const whole = s.from === 'palette' && rows.length > 0;
  const { bases, like } = whole ? fromPalette(rows, s.locked) : fromCurrent(p.value, r);
  const path = pathOf(s, bases);
  const key = JSON.stringify([bases, like, s]);
  const cells = useMemo(() => cellsOf(bases, like, s), [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const cell = cells[at];
  const cards = cells.map((c) => cellRamps(c, like));
  /** what a card says under its colours: the light it is in, or that it is what the others are made from */
  const captions = cells.map((c) => (s.mode === 'light' || c.label === YOURS ? c.label : ''));
  const again = (patch: Parameters<typeof set>[0]) => {
    set({ path: [], ...patch });
    setAt(0);
  };
  /** a press on one of a card's colours paints with it, too; the colour the cards are made from stays as it is */
  const press = (event: MouseEvent, i: number, ramps: Ramp[]) => {
    setAt(i);
    const colour = (event.target as Element).closest('.strip i');
    if (!colour) return;
    const strip = colour.parentElement!;
    const strips = [...event.currentTarget.querySelectorAll('.strip')];
    const picked = ramps[strips.indexOf(strip)].steps[[...strip.children].indexOf(colour)].oklch;
    if (whole) p.set(picked);
    else p.take('vary', bases[0].base, picked);
  };
  const use = () => {
    const made = paletteOf(freeName(s.mode === 'light' ? cell.label : 'Variation'), cell, like, bases);
    addPalette(made);
    toast.show({ message: `${made.name} added to palettes` });
  };
  return (
    <div className="tool">
      <Switch
        label="Vary"
        value={s.mode}
        options={[
          ['colours', 'Colours'],
          ['light', 'Light'],
        ]}
        onChange={(mode) => again({ mode })}
      />
      {rows.length > 0 && (
        <Switch
          label="Vary what"
          value={s.from}
          options={[
            ['current', 'Current colour'],
            ['palette', 'Palette'],
          ]}
          onChange={(from) => again({ from })}
        />
      )}
      <div className="cells" role="radiogroup" aria-label="Variations">
        {cards.map((ramps, i) => (
          <button
            key={i}
            type="button"
            className="cell"
            role="radio"
            aria-checked={i === at}
            aria-label={captions[i] || `Variation ${i + 1}`}
            onClick={(event) => press(event, i, ramps)}
          >
            {ramps.map((x, k) => (
              <Strip key={k} colours={x.steps.map((y) => y.oklch)} />
            ))}
            {captions[i] && <small>{captions[i]}</small>}
          </button>
        ))}
      </div>
      <Bar>
        <Btn onClick={() => again({ seed: nextSeed(s.seed) })}>
          <ArrowsClockwiseIcon size={ICON} />
          New
        </Btn>
        <Btn
          disabled={!cell || path.length >= MAX_DEPTH}
          onClick={() => {
            set({ path: [...path, at + 1], root: rootOf(bases) });
            setAt(0);
          }}
        >
          More like this
        </Btn>
        {path.length > 0 && (
          <Btn
            onClick={() => {
              set({ path: path.slice(0, -1) });
              setAt(path.at(-1)! - 1); // the one these came from
            }}
          >
            Back
          </Btn>
        )}
        <span className="grow" />
        <Btn disabled={!cell} onClick={use}>
          Save as palette
        </Btn>
      </Bar>
      {s.mode === 'colours' && (
        <Bar>
          <Btn on={open === 'subjects'} onClick={() => toggle('subjects')}>
            Subjects{s.on.length ? ` ${s.on.length}` : ''}
          </Btn>
          {whole && (
            <Btn on={open === 'locks'} onClick={() => toggle('locks')}>
              Locks{bases.some((b) => b.locked) ? ` ${bases.filter((b) => b.locked).length}` : ''}
            </Btn>
          )}
        </Bar>
      )}
      {s.mode === 'colours' && open === 'subjects' && (
        <>
          <div className="tubes" role="group" aria-label="Subjects">
            {KINDS.map((k) => {
              const on = s.on.includes(k.kind);
              return (
                <button
                  key={k.kind}
                  type="button"
                  className="tube"
                  aria-pressed={on}
                  onClick={() => again({ on: flip(s.on, k.kind) })}
                >
                  {k.label}
                </button>
              );
            })}
          </div>
          {KINDS.filter((k) => k.tones && s.on.includes(k.kind)).map((k) => {
            const tone = s.tones[k.kind] ?? k.tones![Math.floor(k.tones!.length / 2)].id;
            return (
              <Switch
                key={k.kind}
                label={`${k.label} tone`}
                value={tone}
                options={k.tones!.map((t) => [t.id, t.label] as const)}
                onChange={(v) => again({ tones: { ...s.tones, [k.kind]: v } })}
              />
            );
          })}
          <Bar>
            <span className="grow" />
            <Btn
              disabled={!s.on.length}
              onClick={() => {
                const made = fromSubjects(freeName('Subjects'), s, like);
                addPalette(made);
                toast.show({ message: `${made.name} added to palettes` });
              }}
            >
              Make ramps
            </Btn>
          </Bar>
        </>
      )}
      {s.mode === 'colours' && whole && open === 'locks' && (
        <div className="tubes" role="group" aria-label="Locked ramps">
          {bases.map((b) => (
            <button
              key={b.id}
              type="button"
              className="tube"
              aria-pressed={!!b.locked}
              onClick={() => again({ locked: flip(s.locked, b.id) })}
            >
              <i className="dot" style={{ background: cssColor(b.base) }} />
              {b.name}
              {b.locked ? <LockIcon size={12} /> : <LockOpenIcon size={12} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
