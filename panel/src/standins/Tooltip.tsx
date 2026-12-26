// Stand-in for ui/Tooltip.tsx: touch has no hover, so a tooltip is a long press (450 ms, finger still);
// a mouse (desktop test) still gets hover. Same props as the original, same trigger wrapping.
import {
  cloneElement,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type PointerEvent,
  type ReactElement,
} from 'react';
import { createPortal } from 'react-dom';
import { pressSpent } from '../slow-press.ts';

const HOLD = 450;
const MOVE = 10; // px of drift that cancels the hold
const EDGE = 4; // clearance from the window's edges
const GAP = 6;

export function Tooltip({
  content,
  shortcut,
  children,
  disabled,
}: {
  content?: string;
  shortcut?: string;
  children: ReactElement<any>;
  disabled?: boolean;
  overflowOnly?: boolean;
  clamped?: boolean;
  side?: string;
}) {
  const [tip, setTip] = useState<{ anchor: DOMRect; text: string } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const start = useRef({ x: 0, y: 0 });
  const box = useRef<HTMLDivElement>(null);
  const p = children.props;
  const hide = () => {
    clearTimeout(timer.current);
    setTip(null);
  };
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => {
    if (!tip) return;
    const t = setTimeout(hide, 2500); // a touch tip goes by itself
    addEventListener('pointerdown', hide, true);
    return () => {
      clearTimeout(t);
      removeEventListener('pointerdown', hide, true);
    };
  }, [tip]);

  // below its control, above where there is no room, and whole inside the window
  useLayoutEffect(() => {
    const el = box.current;
    if (!tip || !el) return;
    const { anchor } = tip;
    const middle = anchor.left + anchor.width / 2 - el.offsetWidth / 2;
    const below = anchor.bottom + GAP;
    const fits = below + el.offsetHeight <= innerHeight - EDGE;
    el.style.left = `${Math.max(EDGE, Math.min(middle, innerWidth - EDGE - el.offsetWidth))}px`;
    el.style.top = `${fits ? below : Math.max(EDGE, anchor.top - GAP - el.offsetHeight)}px`;
  }, [tip]);

  const arm = (e: PointerEvent<Element>, delay: number) => {
    const el = e.currentTarget;
    start.current = { x: e.clientX, y: e.clientY };
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      const text = content ?? el.textContent ?? '';
      if (disabled || !text || !el.isConnected) return;
      pressSpent();
      setTip({ anchor: el.getBoundingClientRect(), text: shortcut ? `${text} (${shortcut})` : text });
    }, delay);
  };
  const trigger = cloneElement(children, {
    onPointerDown(e: PointerEvent<Element>) {
      p.onPointerDown?.(e);
      if (e.pointerType !== 'mouse') arm(e, HOLD);
      else clearTimeout(timer.current); // it would come up over what the click opens
    },
    onPointerEnter(e: PointerEvent<Element>) {
      p.onPointerEnter?.(e);
      if (e.pointerType === 'mouse') arm(e, 600);
    },
    onPointerMove(e: PointerEvent<Element>) {
      p.onPointerMove?.(e);
      if (Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) > MOVE && !tip)
        clearTimeout(timer.current);
    },
    onPointerUp(e: PointerEvent<Element>) {
      p.onPointerUp?.(e);
      if (e.pointerType !== 'mouse') clearTimeout(timer.current);
    },
    onPointerCancel(e: PointerEvent<Element>) {
      p.onPointerCancel?.(e);
      hide();
    },
    onPointerLeave(e: PointerEvent<Element>) {
      p.onPointerLeave?.(e);
      if (e.pointerType === 'mouse') hide();
    },
  });
  return (
    <>
      {trigger}
      {tip &&
        createPortal(
          <div ref={box} className="tip">
            {tip.text}
          </div>,
          document.body,
        )}
    </>
  );
}
