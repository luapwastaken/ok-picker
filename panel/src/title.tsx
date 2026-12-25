// The title bar, which also drags the window, and the grips on the window's edges. The native side does the moving.
import { useRef, type PointerEvent } from 'react';
import {
  ArrowsInSimpleIcon,
  ArrowsOutSimpleIcon,
  CircleHalfIcon,
  ListIcon,
  MinusIcon,
  PaletteIcon,
  SquareIcon,
  XIcon,
} from '@phosphor-icons/react';
import { usePanelMenu } from './panel-menu.ts';
import { Tooltip } from 'dt:renderer/ui/Tooltip.tsx';
import { bridge, type Edge, type Phase } from './bridge.ts';
import { toggleGrey } from './parts/store.ts';
import { android, photoshop } from './platform.ts';
import type { PanelWindow } from './window.ts';

const TITLE_ICON = android ? 18 : 12;

export function TitleBar({ win, grey }: { win: PanelWindow; grey: boolean }) {
  const { docked, compact, minimized } = win;
  const openMenu = usePanelMenu(win);
  // drag the window by the title bar; the native side moves it, and measures with the first finger: a second one that
  // touches the title while the first drags something else has no hold of the window
  const drag = useRef(false);
  const titleDown = (event: PointerEvent<HTMLElement>) => {
    if (!event.isPrimary || (event.target as HTMLElement).closest('button')) return;
    drag.current = true;
    event.currentTarget.setPointerCapture(event.pointerId);
    bridge.drag('title', 'start', event);
  };
  const titleMove = (event: PointerEvent<HTMLElement>) => drag.current && bridge.drag('title', 'move', event);
  const titleUp = (event: PointerEvent<HTMLElement>) => {
    if (drag.current) {
      drag.current = false;
      bridge.drag('title', 'end', event);
    }
  };

  return (
    <header
      className="title"
      onPointerDown={titleDown}
      onPointerMove={titleMove}
      onPointerUp={titleUp}
      onPointerCancel={titleUp}
      onLostPointerCapture={titleUp}
    >
      <button
        type="button"
        className="tb"
        aria-label="Palette menu"
        onClick={(event) => (event.preventDefault(), openMenu(event as never))}
      >
        {android ? <ListIcon size={18} /> : <i className="mark" />}
      </button>
      {!photoshop && (
        <div className="tab">
          <PaletteIcon size={android ? 18 : 14} weight={android ? 'fill' : 'regular'} />
          <span>OK Picker</span>
        </div>
      )}
      <span className="grow" />
      <Tooltip content="Grey check: the panel in grey, to judge values">
        <button type="button" className="tb tg" aria-label="Grey check" aria-pressed={grey} onClick={toggleGrey}>
          <CircleHalfIcon size={TITLE_ICON} weight={grey ? 'fill' : 'regular'} />
        </button>
      </Tooltip>
      {!docked && (
        <Tooltip content={compact ? 'Full panel' : 'Compact panel'}>
          <button
            type="button"
            className="tb"
            aria-label={compact ? 'Full panel' : 'Compact panel'}
            onClick={() => win.chooseCompact(!compact)}
          >
            {compact ? <ArrowsOutSimpleIcon size={TITLE_ICON} /> : <ArrowsInSimpleIcon size={TITLE_ICON} />}
          </button>
        </Tooltip>
      )}
      {!docked && (
        <button
          type="button"
          className="tb"
          aria-label={minimized ? 'Restore' : 'Minimize'}
          onClick={() => win.setMin(!minimized)}
        >
          {minimized ? <SquareIcon size={TITLE_ICON} /> : <MinusIcon size={TITLE_ICON} />}
        </button>
      )}
      {!docked && (
        <button type="button" className="tb" aria-label="Close" onClick={() => bridge.frame('close')}>
          <XIcon size={TITLE_ICON} />
        </button>
      )}
    </header>
  );
}

/** a resize edge: pointer capture, phases to the native side */
export function Grip({ edge }: { edge: Edge }) {
  const on = useRef(false);
  const go = (phase: Phase) => (event: PointerEvent<HTMLElement>) => {
    if (phase === 'start') {
      if (!event.isPrimary) return;
      on.current = true;
      event.currentTarget.setPointerCapture(event.pointerId);
    } else if (!on.current) return;
    if (phase === 'end') on.current = false;
    bridge.drag(edge, phase, event);
  };
  return (
    <div
      className="grip"
      data-edge={edge}
      onPointerDown={go('start')}
      onPointerMove={go('move')}
      onPointerUp={go('end')}
      onPointerCancel={go('end')}
      onLostPointerCapture={go('end')}
    />
  );
}
