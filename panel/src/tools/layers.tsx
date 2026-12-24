// Layers: one shadow and one light layer that bring every flat of a drawing close to its own ramp, as blend mode,
// colour and opacity to type into Clip Studio.
import { useEffect, useRef, useState } from 'react';
import { CopyIcon, EyeIcon, EyeSlashIcon } from '@phosphor-icons/react';
import { cssColor, hexToOklch, toHex } from 'dt:shared/color/index.ts';
import { composite8, hexRgb, MODE_NAME, rgbHex, shadeFlat, shadowStack } from 'dt:shared/palette/recipe.ts';
import { NumberField } from 'dt:renderer/ui/NumberField.tsx';
import { toast } from 'dt:renderer/ui/toast.ts';
import { bridge } from '../bridge.ts';
import {
  asText,
  eyesOf,
  flatsOf,
  layerRows,
  layerStore,
  muddy,
  solve,
  type FlatIn,
  type LayerKey,
  type Row,
  type Solved,
} from '../model/layers.ts';
import { paintStill, SIZE, type Show } from '../model/still.ts';
import { current, usePalettes } from '../model/palettes.ts';
import { useRamp } from '../model/ramp.ts';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, Note, openMenu, Problem, Switch } from './kit.tsx';

const set = layerStore.set;
const flip = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
/** Clip Studio's own names for the modes */
const CSP_MODE: Record<string, string> = { ...MODE_NAME, add: 'Add' };

export function LayersTool(p: PartProps) {
  const r = useRamp(p.value);
  const s = layerStore.use();
  const pal = current(usePalettes());
  const flats = flatsOf(r, pal, s);
  const [got, setGot] = useState<Solved | null>(null);
  // solving takes a moment: it waits until the colours rest, and the last answer stays up until then
  const key = JSON.stringify([flats, s.out, s.mode, s.space]);
  useEffect(() => {
    const t = setTimeout(() => setGot(solve(flats, s)), 200);
    return () => clearTimeout(t);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const rows = got ? layerRows(got, r, s) : [];
  const bad = got ? muddy(got, s) : [];
  const pick = (hex: string) => p.take('ramp', r.base, hexToOklch(hex));
  const flatMenu = (f: FlatIn, el: HTMLElement) =>
    openMenu(el, [
      { header: f.name },
      { label: 'In the drawing', checked: !s.out.includes(f.id), onSelect: () => set({ out: flip(s.out, f.id) }) },
      {
        label: 'Background',
        checked: s.background.includes(f.id),
        onSelect: () => set({ background: flip(s.background, f.id) }),
      },
      { label: 'Matters most', checked: s.star.includes(f.id), onSelect: () => set({ star: flip(s.star, f.id) }) },
    ]);
  return (
    <div className="tool">
      <Still show={s.show} flats={flats} got={got} rows={rows} />
      <Switch
        label="Picture"
        value={s.show}
        options={[
          ['layers', 'Layers'],
          ['ramps', 'Ramps'],
          ['flats', 'Flats'],
        ]}
        onChange={(show) => set({ show })}
      />
      <div className="flats" role="group" aria-label="Flats">
        {flats.map((f) => {
          const out = s.out.includes(f.id);
          const shade =
            !out && got?.flats.some((x) => x.id === f.id)
              ? shadeFlat(f.hex, shadowStack(f, got.recipe, eyesOf(s)), s.space)
              : f.hex;
          const l = got?.recipe.light;
          const lit =
            !out && l && !f.background && !s.off.includes('light')
              ? rgbHex(composite8(hexRgb(f.hex), hexRgb(l.hex), l.mode, l.pct, s.space))
              : f.hex;
          return (
            <button
              key={f.id}
              type="button"
              className="flat"
              data-out={out || undefined}
              aria-label={`${f.name}: options`}
              title={f.name}
              onClick={(e) => flatMenu(f, e.currentTarget)}
            >
              <span className="strip">
                <i style={{ background: lit }} />
                <i style={{ background: f.hex }} />
                <i style={{ background: shade }} />
              </span>
              <span className="fname">
                {f.star ? '★ ' : ''}
                {f.name}
              </span>
            </button>
          );
        })}
      </div>
      <Switch
        label="Light mode"
        value={s.mode}
        options={[
          ['screen', 'Screen'],
          ['add', 'Add'],
        ]}
        onChange={(mode) => set({ mode })}
      />
      <div className="layers">
        {rows.map((x) => {
          const mine = x.key === 'rim' || x.key === 'mood';
          return (
            <div className="layer" key={x.key} data-off={!x.on || undefined}>
              <button
                type="button"
                className="gbtn gicon"
                aria-label={`${x.on ? 'Hide' : 'Show'} ${x.name}`}
                aria-pressed={x.on}
                onClick={() => set({ off: flip(s.off, x.key) as LayerKey[] })}
              >
                {x.on ? <EyeIcon size={14} /> : <EyeSlashIcon size={14} />}
              </button>
              <button
                type="button"
                className="chip"
                aria-label={`${x.name}, ${x.hex}`}
                title={x.hex}
                data-on={toHex(p.value).toUpperCase() === x.hex || undefined}
                style={{ background: cssColor(hexToOklch(x.hex)) }}
                onClick={() => pick(x.hex)}
              />
              <span className="lname">
                <b>{x.name}</b>
                <small>
                  {CSP_MODE[x.mode]}
                  {x.tone === 'bad' ? `, ${x.fit}` : ''}
                </small>
              </span>
              {mine ? (
                <Opacity
                  name={x.name}
                  value={x.pct}
                  onChange={(v) => set(x.key === 'rim' ? { rim: v } : { mood: v })}
                />
              ) : (
                <span className="lpct">{x.pct}%</span>
              )}
            </div>
          );
        })}
      </div>
      {got === null && s.out.length >= flats.length && <Note>Every flat is left out</Note>}
      {bad.map((w) => (
        <p className="warn" key={w.id + w.zone}>
          {w.text}
        </p>
      ))}
      <Bar>
        <Btn
          on={s.space === 'linear'}
          title="Blend in linear RGB"
          onClick={() => set({ space: s.space === 'linear' ? 'srgb' : 'linear' })}
        >
          Linear
        </Btn>
        <span className="grow" />
        <Btn
          disabled={!rows.length}
          onClick={() => {
            bridge.copy(asText(rows, s));
            toast.show({ message: 'Layers copied' });
          }}
        >
          <CopyIcon size={14} />
          Copy
        </Btn>
      </Bar>
    </div>
  );
}

function Opacity({ name, value, onChange }: { name: string; value: number; onChange(v: number): void }) {
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <>
      <NumberField
        label={`${name} opacity`}
        hideLabel
        value={value}
        min={0}
        max={100}
        unit="%"
        width={58}
        onChange={onChange}
        onError={setProblem}
      />
      <Problem text={problem} />
    </>
  );
}

/** a box, a ball and a can on a table in the flats' colours */
function Still({ show, flats, got, rows }: { show: Show; flats: FlatIn[]; got: Solved | null; rows: Row[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const key = JSON.stringify([show, flats, got?.recipe, got?.space, rows]);
  useEffect(() => {
    paintStill(ref.current!.getContext('2d', { willReadFrequently: true })!, show, flats, got, rows);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <canvas
      ref={ref}
      className="ball still"
      width={SIZE}
      height={(SIZE * 3) / 4}
      role="img"
      aria-label="Still life in the flats"
    />
  );
}
