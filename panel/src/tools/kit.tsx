// The pieces every tool is built from.
import { useState, type PointerEvent, type ReactNode } from 'react';
import { cssColor, hexToOklch, toHex, type Oklch } from 'dt:shared/color/index.ts';
import { greyOf, valueOf } from 'dt:shared/color/value.ts';
import { menu, menuStore, type MenuItem } from 'dt:renderer/ui/menu.ts';
import { FieldError } from 'dt:renderer/ui/FieldError.tsx';
import { Slider } from 'dt:renderer/ui/Slider.tsx';
import type { ComponentProps } from 'react';
import { css } from '../boxes.tsx';
import { afterPress } from '../keyboard.ts';
import { android } from '../platform.ts';
import { Chips, useCols, type Chip } from '../parts/chips.tsx';
import type { PartProps, Rgb } from '../parts/types.ts';
import './tools.css';

export const fromRgb = (c: Rgb): Oklch => hexToOklch(css(c));
/** opens a menu at the button that was pressed; pressing it again closes the menu */
export const openMenu = (el: HTMLElement, items: MenuItem[], width = 200): void =>
  menuStore.get()?.opts.owner === el
    ? menu.close()
    : menu.open(el.getBoundingClientRect(), items, { owner: el, width });

/**
 * Pointer handlers for a drag on an element: `begin` at the press, `move` from then on until it is let go, past the
 * element's edges too. The browser ends the capture whichever way the button comes up, also where nobody saw it.
 */
export const dragOn = <T extends Element>(
  move: (event: PointerEvent<T>) => void,
  begin?: (event: PointerEvent<T>) => void,
) => ({
  onPointerDown: (event: PointerEvent<T>) => {
    if (event.button !== 0 || !event.isPrimary) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    begin?.(event);
    move(event);
  },
  onPointerMove: (event: PointerEvent<T>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) move(event);
  },
});

/** a colour taken from the current, main or sub colour */
export const sourceItems = (p: PartProps, take: (c: Oklch) => void): MenuItem[] => [
  { label: 'Current colour', swatch: cssColor(p.value), onSelect: () => take(p.value) },
  { label: 'Main colour', swatch: css(p.main), onSelect: () => take(fromRgb(p.main)) },
  ...(p.sub ? [{ label: 'Sub colour', swatch: css(p.sub), onSelect: () => take(fromRgb(p.sub!)) }] : []),
];

/** a labelled button that opens a menu: its value in words, or a colour */
export function Pick({
  label,
  value,
  colour,
  items,
  width,
  disabled,
}: {
  label: string;
  value?: string;
  colour?: Oklch;
  items(): MenuItem[];
  width?: number;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className="pickbtn"
      aria-label={value ? `${label}: ${value}` : label}
      aria-haspopup="menu"
      disabled={disabled}
      onClick={(e) => openMenu(e.currentTarget, items(), width)}
    >
      <small>{label}</small>
      <span className="pickval">
        {colour && <i className="dot" style={{ background: cssColor(colour) }} />}
        {value && <b>{value}</b>}
      </span>
    </button>
  );
}

export const Btn = ({ on, className = '', ...rest }: ComponentProps<'button'> & { on?: boolean }) => (
  <button type="button" className={`gbtn ${className}`} aria-pressed={on} {...rest} />
);

/**
 * What is wrong with a typed number, to be shown under the row (the fields here are too narrow for a sentence), and the
 * number field's onError. The words go after the click that ends the typing: under it, they would take its button away.
 */
export function useProblem() {
  const [problem, setProblem] = useState<string | null>(null);
  const tell = (text: string | null) => (text ? setProblem(text) : afterPress(() => setProblem(null)));
  return [problem && <FieldError>{problem}</FieldError>, tell] as const;
}

/** Design Tools' slider in the panel's width */
export function Slide(p: ComponentProps<typeof Slider>) {
  const [problem, tell] = useProblem();
  const forField = { onError: tell }; // the slider hands its props on to its number field
  return (
    <div className="slide">
      <Slider fieldWidth={android ? 62 : 52} {...p} {...forField} />
      {problem}
    </div>
  );
}

/** two or more choices, one of them on */
export function Switch<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: readonly (readonly [T, string])[];
  value: T;
  onChange(v: NoInfer<T>): void;
  label: string;
}) {
  return (
    <div className="gswitch" role="radiogroup" aria-label={label}>
      {options.map(([v, name]) => (
        <button key={v} type="button" role="radio" aria-checked={v === value} onClick={() => onChange(v)}>
          {name}
        </button>
      ))}
    </div>
  );
}

/** swatches in even rows, with the grey each one is under it */
export function Steps({
  chips,
  p,
  label,
  onPick,
  onMenu,
  marks,
}: {
  chips: Chip[];
  p: PartProps;
  label: string;
  onPick(c: Oklch, i: number): void;
  onMenu?: (i: number, el: HTMLElement) => void;
  marks?: (i: number) => boolean;
}) {
  const { ref, cols } = useCols(chips.length);
  const rows: number[][] = [];
  for (let i = 0; i < chips.length; i += cols) rows.push(chips.slice(i, i + cols).map((_, k) => i + k));
  return (
    <div className="grows" ref={ref} style={{ ['--cols' as string]: cols }}>
      {rows.map((r, n) => (
        <div key={n}>
          <Chips
            plain
            chips={r.map((i) => ({ ...chips[i], mark: marks?.(i) }))}
            current={p.value}
            onPick={(c, k) => onPick(c, r[k])}
            onMenu={onMenu && ((k, el) => onMenu(r[k], el))}
            label={rows.length > 1 ? `${label} ${n + 1}` : label}
          />
          <div className="gstrip" aria-hidden="true">
            {r.map((i) => (
              <i key={i} style={{ background: toHex(greyOf(valueOf(chips[i].oklch))) }} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

/** a ramp or a palette at a glance: its colours side by side */
export const Strip = ({ colours }: { colours: Oklch[] }) => (
  <span className="strip" aria-hidden="true">
    {colours.map((c, i) => (
      <i key={i} style={{ background: cssColor(c) }} />
    ))}
  </span>
);

/** a section that opens under its button */
export function useOpen<T extends string>(first: T | null = null): [T | null, (v: T) => void] {
  const [open, setOpen] = useState<T | null>(first);
  return [open, (v) => setOpen(open === v ? null : v)];
}
export const Bar = ({ children }: { children: ReactNode }) => <div className="tbar">{children}</div>;
export const Note = ({ children }: { children: ReactNode }) => <p className="cnote">{children}</p>;
