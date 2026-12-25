// Stand-in for ui/Menu.tsx. The panel is narrower than two menus side by side, and there a submenu that opens on hover
// lands under the pointer: the click meant for its row picks something in it. So a submenu takes the menu's place, on a
// click, with a row on top that leads back.
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { CaretLeftIcon } from '@phosphor-icons/react';
import { Icon } from 'dt:renderer/ui/Icon.tsx';
import { isAction, menu, menuStore, type MenuAction, type MenuItem, type OpenMenu } from 'dt:renderer/ui/menu.ts';
import { SwatchStrip } from 'dt:renderer/ui/SwatchStrip.tsx';
import s from 'dt:renderer/ui/Menu.module.css';
import { pressOnce } from '../double-press.ts';
import './menu.css';

const EDGE = 4; // clearance from the window's edges
const BACK = -1; // the index of the row that leads back

type Level = { title: string; items: MenuItem[]; hot: number };

/** Mount once; draws whatever `menu.open` asked for. */
export function MenuHost() {
  const open = useSyncExternalStore(menuStore.subscribe, menuStore.get);
  return open ? createPortal(<Popup key={open.key} open={open} />, document.body) : null;
}

const usable = (item: MenuItem | undefined): item is MenuAction => !!item && isAction(item) && !item.disabled;

function Popup({ open }: { open: OpenMenu }) {
  const [levels, setLevels] = useState<Level[]>([{ title: '', items: open.items, hot: open.opts.initial ?? NaN }]);
  const box = useRef<HTMLDivElement>(null);
  /** a row reached with the keys comes into view; under the pointer the list stays put, or the click hits the row after it */
  const byKeys = useRef(true);
  const level = levels.at(-1)!;
  const nested = levels.length > 1;

  const setHot = (hot: number) => setLevels((all) => [...all.slice(0, -1), { ...all.at(-1)!, hot }]);
  const point = (index: number) => {
    byKeys.current = false;
    setHot(index);
  };
  const back = () => (nested ? setLevels(levels.slice(0, -1)) : menu.close());
  const choose = (index: number) => {
    if (index === BACK) return back();
    const item = level.items[index];
    if (!usable(item)) return;
    if (item.submenu) return setLevels([...levels, { title: item.label, items: item.submenu, hot: NaN }]);
    menu.close(); // the focus goes back first, so onSelect may move it
    item.onSelect?.();
  };

  const onKey = (event: KeyboardEvent) => {
    const rows = [...(nested ? [BACK] : []), ...level.items.flatMap((item, i) => (usable(item) ? [i] : []))];
    const at = rows.indexOf(level.hot);
    const keys: Record<string, () => void> = {
      ArrowDown: () => setHot(rows[(at + 1) % rows.length]),
      ArrowUp: () => setHot(rows[(Math.max(at, 0) - 1 + rows.length) % rows.length]),
      Home: () => setHot(rows[0]),
      End: () => setHot(rows.at(-1)!),
      ArrowRight: () => (level.items[level.hot] as MenuAction | undefined)?.submenu && choose(level.hot),
      ArrowLeft: () => nested && back(),
      Escape: back,
      Enter: () => choose(level.hot),
      ' ': () => choose(level.hot),
    };
    if (!keys[event.key]) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    byKeys.current = true;
    keys[event.key]();
  };
  useEffect(pressOnce, []);
  const keyHandler = useRef(onKey);
  keyHandler.current = onKey;

  // below what opened it, above where there is no room, and always whole inside the window
  const place = () => {
    const el = box.current!;
    const { anchor } = open;
    const below = anchor.bottom + EDGE;
    const above = anchor.top - EDGE - el.offsetHeight;
    const fits = below + el.offsetHeight <= innerHeight - EDGE;
    const inside = (at: number, size: number, room: number) => Math.max(EDGE, Math.min(at, room - EDGE - size));
    el.style.left = `${inside(anchor.left, el.offsetWidth, innerWidth)}px`;
    el.style.top = `${inside(fits || above < EDGE ? below : above, el.offsetHeight, innerHeight)}px`;
  };

  useEffect(() => {
    const outside = (event: Event) => {
      const target = event.target as Node;
      if (!box.current?.contains(target) && !open.opts.owner?.contains(target)) menu.close();
    };
    // a scroll closes the menu once its button has gone, but not the last of one that was still running when the button was
    // clicked
    const scrolled = (event: Event) => {
      const button = open.opts.owner?.getBoundingClientRect();
      if (!button || Math.abs(button.top - open.anchor.top) > button.height) outside(event);
    };
    const listen = (event: KeyboardEvent) => keyHandler.current(event);
    // the window is active for a moment on every press: only one that stays inactive was left
    const left = () => setTimeout(() => !document.hasFocus() && menuStore.get() === open && menu.close(), 200);
    addEventListener('keydown', listen, true);
    addEventListener('pointerdown', outside, true);
    addEventListener('scroll', scrolled, true);
    addEventListener('blur', left);
    addEventListener('resize', place); // Compact follows its contents: a row that comes in resizes the window
    return () => {
      removeEventListener('keydown', listen, true);
      removeEventListener('pointerdown', outside, true);
      removeEventListener('scroll', scrolled, true);
      removeEventListener('blur', left);
      removeEventListener('resize', place);
    };
  }, []);

  useLayoutEffect(() => {
    place();
    box.current!.focus({ preventScroll: true });
  }, [levels.length]);
  useLayoutEffect(() => {
    if (byKeys.current) box.current!.querySelector(`[data-index="${level.hot}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [level.hot]);

  const width = nested ? undefined : open.opts.width;
  const list = open.opts.role === 'listbox' && !nested;
  return (
    <div
      ref={box}
      className={`${s.pop} ${s.floating} pmenu`}
      role={list ? 'listbox' : 'menu'}
      aria-label={level.title || undefined}
      tabIndex={-1}
      style={width === undefined ? undefined : { width, minWidth: `min(${width}px, 100vw - ${2 * EDGE}px)` }}
      onPointerLeave={() => point(NaN)}
      onContextMenu={(event) => event.preventDefault()}
    >
      {nested && (
        <Row
          item={{ label: level.title }}
          index={BACK}
          hot={level.hot === BACK}
          role="menuitem"
          lead={<CaretLeftIcon size={16} />}
          onHot={point}
          onChoose={choose}
        />
      )}
      {nested && <div role="separator" className={s.sep} />}
      {level.items.map((item, i) => {
        if (item === 'separator') return <div key={i} role="separator" className={s.sep} />;
        if (!isAction(item))
          return (
            <div key={i} className={`lbl ${s.head}`}>
              {item.header}
            </div>
          );
        const role = list ? 'option' : item.checked === undefined ? 'menuitem' : 'menuitemradio';
        return <Row key={i} item={item} index={i} hot={level.hot === i} role={role} onHot={point} onChoose={choose} />;
      })}
    </div>
  );
}

function Row({
  item,
  index,
  hot,
  role,
  lead,
  onHot,
  onChoose,
}: {
  item: MenuAction;
  index: number;
  hot: boolean;
  role: string;
  lead?: ReactNode;
  onHot(i: number): void;
  onChoose(i: number): void;
}) {
  const look = [s.row, hot && !item.disabled && s.hot, item.danger && s.danger, item.disabled && s.disabled];
  return (
    <div
      data-index={index}
      role={role}
      aria-checked={role === 'menuitemradio' ? !!item.checked : undefined}
      aria-selected={role === 'option' ? !!item.checked : undefined}
      aria-disabled={item.disabled || undefined}
      aria-haspopup={item.submenu ? 'menu' : undefined}
      className={look.filter(Boolean).join(' ')}
      onPointerMove={() => !hot && onHot(index)}
      onClick={() => onChoose(index)}
    >
      {lead}
      {item.strip && <SwatchStrip colors={item.strip} height={12} className={s.strip} />}
      {item.swatch !== undefined && <span className={s.chip} data-colour style={{ background: item.swatch }} />}
      <span className={s.text}>{item.label}</span>
      {item.hint && <span className={s.hint}>{item.hint}</span>}
      {item.submenu && <Icon name="chevron_right" size={16} className={s.end} />}
      {item.checked && <Icon name="check" size={16} className={s.end} />}
    </div>
  );
}
