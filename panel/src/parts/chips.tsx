// A row of colour swatches to pick from, shared by every part and tool. The one equal to the current colour is ringed
// (a ring all round: never a bar on one edge). A row too narrow for MIN-wide swatches splits into even rows (12 become
// 6 + 6), so every swatch stays big enough for a finger. A right click or a long press opens a swatch's menu, if it has one.
import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { cssColor, toHex, type Oklch } from 'dt:shared/color/index.ts';
import { menu } from 'dt:renderer/ui/menu.ts';
import './chips.css';

export type Chip = { oklch: Oklch; label?: string; mark?: boolean };
const MIN = 28;
const GAP = 3;

/** how many swatches fit a row of `n`, so the rows come out even */
export function useCols(n: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [cols, setCols] = useState(n);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const fit = () => {
      const rows = Math.max(1, Math.ceil((n * (MIN + GAP) - GAP) / Math.max(1, el.clientWidth)));
      setCols(Math.max(1, Math.ceil(n / rows)));
    };
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    fit();
    return () => ro.disconnect();
  }, [n]);
  return { ref, cols };
}

type Props = {
  chips: Chip[];
  current?: Oklch;
  onPick(c: Oklch, i: number): void;
  onMenu?: (i: number, el: HTMLElement) => void;
  label: string;
  /** already split into rows */ plain?: boolean;
  /** keeps the place of this many free from the start: what is under the row stays put while it fills up */ room?: number;
};

export function Chips({ chips, current, onPick, onMenu, label, plain, room = chips.length }: Props) {
  const now = current ? toHex(current) : '';
  const { ref, cols } = useCols(room);
  const held = useRef(0);
  const long = useRef(false);
  /** always a menu that opens: after a long press the browser asks for it a second time, which would close it again */
  const openMenu = (i: number, el: HTMLElement) => {
    clearTimeout(held.current);
    menu.close();
    onMenu!(i, el);
  };
  return (
    <div
      className="chips"
      ref={ref}
      role="group"
      aria-label={label}
      style={plain ? undefined : { ['--n' as string]: cols }}
    >
      {chips.map((c, i) => {
        const hex = toHex(c.oklch);
        const name = c.label ? `${c.label}, ${hex}` : hex;
        return (
          <button
            key={i}
            type="button"
            className="chip"
            data-on={hex === now || undefined}
            data-mark={c.mark || undefined}
            aria-label={name}
            title={name}
            style={{ background: cssColor(c.oklch) }}
            onClick={() => {
              if (!long.current) onPick(c.oklch, i);
            }}
            {...(onMenu && {
              onContextMenu: (e) => {
                e.preventDefault();
                // Windows makes a right click of a pen's long press as well: the menu is open by then, and asking again closes it
                if (!long.current) openMenu(i, e.currentTarget);
              },
              onPointerDown: (e) => {
                menu.close();
                long.current = false;
                if (e.pointerType === 'mouse') return;
                const el = e.currentTarget;
                held.current = window.setTimeout(() => {
                  long.current = true;
                  openMenu(i, el);
                }, 500);
              },
              onPointerUp: () => clearTimeout(held.current),
              onPointerCancel: () => clearTimeout(held.current),
              onPointerLeave: () => clearTimeout(held.current),
            })}
          />
        );
      })}
      {Array.from({ length: room - chips.length }, (_, i) => (
        <i key={i} className="free" />
      ))}
    </div>
  );
}

/** a part's small heading, with room for a control on the right */
export function PartHead({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="phead">
      <span className="plabel">{children}</span>
      {right}
    </div>
  );
}
