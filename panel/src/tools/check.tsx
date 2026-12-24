// Check: do the palette's colours stay apart in grey, and for people who see colour differently; and what the
// current colour is in print.
import { useMemo } from 'react';
import { CheckIcon } from '@phosphor-icons/react';
import { cssColor, hexToOklch, inSrgb, toHex, toSrgbGamut, type Oklch } from 'dt:shared/color/index.ts';
import { greyOf, valueOf } from 'dt:shared/color/value.ts';
import { printInfo } from 'dt:shared/palette/checks.ts';
import type { Swatch } from 'dt:shared/types.ts';
import { toast } from 'dt:renderer/ui/toast.ts';
import { asSeen, checksOf, checkStore, type Problem } from '../model/checks.ts';
import { current, recolour, restore, snapshot, swatchesOf, usePalettes } from '../model/palettes.ts';
import { stepsOf, useRamp } from '../model/ramp.ts';
import { Chips } from '../parts/chips.tsx';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, Slide, Switch } from './kit.tsx';

/** palette colours moved, with Undo */
function move(message: string, changes: Record<string, Oklch>) {
  const was = snapshot();
  recolour(changes);
  toast.show({ message, undo: () => restore(was) });
}

export function CheckTool(p: PartProps) {
  const r = useRamp(p.value);
  const s = checkStore.use();
  const pal = current(usePalettes());
  const all = swatchesOf(pal);
  const list: Swatch[] = all.length
    ? all
    : stepsOf(r).map((x) => ({
        id: String(x.step),
        name: x.step ? `Step ${x.step}` : 'Base',
        role: null,
        oklch: x.oklch,
        type: 'process',
        group: 'ramp',
        step: x.step,
      }));
  return (
    <div className="tool checks">
      <Switch
        label="Check"
        value={s.view}
        options={[
          ['vision', 'Vision'],
          ['print', 'Print'],
        ]}
        onChange={(view) => checkStore.set({ view })}
      />
      <span className="hlbl">{all.length ? pal.name : 'Ramp'}</span>
      {s.view === 'vision' && <Vision p={p} list={list} />}
      {s.view === 'print' && <Print p={p} list={list} palette={all.length > 0} />}
    </div>
  );
}

function Vision({ p, list }: { p: PartProps; list: Swatch[] }) {
  const s = checkStore.use();
  const key = JSON.stringify([list, s]);
  const { grey, vision } = useMemo(() => checksOf(list, s), [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const strip = (show: (o: Oklch) => Oklch) => (
    <span className="strip">
      {list.map((w) => (
        <i key={w.id} style={{ background: cssColor(show(w.oklch)) }} />
      ))}
    </span>
  );
  const row = (name: string, show: (o: Oklch) => Oklch, x: Problem | null | undefined, more = 0) => (
    <div className="checkrow" key={name}>
      <span className="checkhead">
        <span className="hlbl">{name}</span>
        {!x && <CheckIcon size={12} weight="bold" role="img" aria-label="Colours stay apart" />}
      </span>
      {strip(show)}
      {x && (
        <span className="pair2">
          {x.list.slice(0, 6).map((w) => (
            <button
              key={w.id}
              type="button"
              className="chip"
              aria-label={w.name}
              title={w.name}
              style={{ background: cssColor(w.oklch) }}
              onClick={() => p.set(w.oklch)}
            />
          ))}
          <small>
            {x.words}
            {more ? `, ${more} more` : ''}
          </small>
          <span className="grow" />
          {x.pairs.length > 0 && (
            <Btn
              aria-label={`Ignore ${name}`}
              onClick={() => checkStore.set({ ignored: [...new Set([...s.ignored, ...x.pairs])] })}
            >
              Ignore
            </Btn>
          )}
          {x.fix && (
            <Btn aria-label={`Fix ${name}`} onClick={() => move('Colours moved', x.fix!)}>
              Fix
            </Btn>
          )}
        </span>
      )}
    </div>
  );
  return (
    <>
      {strip((o) => o)}
      {row('Greyscale', (o) => greyOf(valueOf(o)), grey[0], grey.length - 1)}
      {vision.map((v) => row(v.name, asSeen(v.kind), v.problem))}
      <Slide
        label="Min ΔE"
        value={s.flagE}
        min={1}
        max={40}
        step={0.5}
        onChange={(flagE) => checkStore.set({ flagE })}
      />
      <Slide
        label="Min value"
        value={s.flagV}
        min={1}
        max={20}
        step={0.5}
        onChange={(flagV) => checkStore.set({ flagV })}
      />
      {s.ignored.length > 0 && (
        <Bar>
          <Btn onClick={() => checkStore.set({ ignored: [] })}>Show ignored pairs</Btn>
        </Bar>
      )}
    </>
  );
}

function Print({ p, list, palette }: { p: PartProps; list: Swatch[]; palette: boolean }) {
  const hex = toHex(p.value);
  const info = useMemo(() => printInfo({ id: '', name: '', role: null, oklch: p.value, type: 'process' }), [hex]); // eslint-disable-line react-hooks/exhaustive-deps
  const riso = info.nearest.find((m) => m.library === 'riso');
  const out = palette ? list.filter((w) => !inSrgb(w.oklch)) : [];
  return (
    <>
      <Chips
        chips={list.map((w) => ({ oklch: w.oklch, label: w.name }))}
        current={p.value}
        onPick={p.set}
        label="Colours"
      />
      <div className="facts">
        <span>≈CMYK</span>
        <b>{info.cmyk.join(' ')}</b>
        <span>sRGB</span>
        <b>{info.inSrgb ? 'In' : 'Out'}</b>
        <span>P3</span>
        <b>{info.inP3 ? 'In' : 'Out'}</b>
      </div>
      {riso && (
        <div className="recipe">
          <button
            type="button"
            className="chip"
            aria-label={`Riso ${riso.name}, ${riso.hex}`}
            title={riso.hex}
            style={{ background: riso.hex }}
            onClick={() => p.set(hexToOklch(riso.hex))}
          />
          <span>Riso {riso.name}</span>
          <small>ΔE {riso.deltaE.toFixed(1)}</small>
        </div>
      )}
      {out.length > 0 && (
        <Bar>
          <span className="ok">{out.length} outside sRGB</span>
          <span className="grow" />
          <Btn
            onClick={() =>
              move('Colours moved into sRGB', Object.fromEntries(out.map((w) => [w.id, toSrgbGamut(w.oklch)])))
            }
          >
            Map into sRGB
          </Btn>
        </Bar>
      )}
    </>
  );
}
