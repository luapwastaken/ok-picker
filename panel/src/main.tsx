import './eyedropper.ts'; // first: Picker.tsx reads globalThis.EyeDropper when it loads
import { StrictMode, useEffect, useSyncExternalStore, type KeyboardEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { hexToOklch } from 'dt:shared/color/index.ts';
import { greyMatrix } from 'dt:shared/color/value.ts';
import { toggleValueLock, usePickerStyle } from 'dt:renderer/ui/PickerStyles.tsx';
import { Grip, TitleBar } from './title.tsx';
import { MenuHost } from 'dt:renderer/ui/Menu.tsx';
import { ToastHost } from 'dt:renderer/ui/Toast.tsx';
import s from 'dt:renderer/ui/Picker.module.css';
import { Boxes, css } from './boxes.tsx';
import { PARTS } from './parts/index.tsx';
import { PartsSheet } from './parts/sheet.tsx';
import { shown, useParts } from './parts/store.ts';
import { Tabs } from './parts/tabs.tsx';
import { hold } from './model/anchor.ts';
import { coloursOf, current, usePalettes } from './model/palettes.ts';
import { takeFile, takeText } from './tools/palette.tsx';
import { useHistory } from './parts/history.ts';
import { android, photoshop, platform, Tap } from './platform.ts';
import type { PartProps } from './parts/types.ts';
import { eyedropperArmed, subscribeEyedropper } from './eyedropper.ts';
import { bridge, type Display } from './bridge.ts';
import { STATUS_TEXT, useProgram, type CspColor, type Status } from './program.ts';
import { isText, useSize, useWindow, type Dock, type Skin } from './window.ts';
import 'dt:renderer/styles/base.css';
import './styles/csp-base.css';
import './styles/csp-dark.css';
import './styles/csp-light.css';
import './panel.css';
import './styles/csp-android.css';

document.documentElement.dataset.platform = platform;

function App() {
  const program = useProgram();
  const { value, colour, onChange, csp, main, sub, status, waiting } = program;
  const win = useWindow();
  const { docked, dock, minimized, sheet, setSheet, layout, edges } = win;
  const parts = useParts();
  const palette = current(usePalettes());
  const recentColours = useHistory();
  const style = usePickerStyle();

  // host -> page
  useEffect(() => {
    window.cspPicker = {
      ...program.calls,
      ...win.calls,
      onFile: (name, base64) =>
        void takeFile(
          name,
          Uint8Array.from(atob(base64), (c) => c.charCodeAt(0)),
        ),
      onPaste: takeText,
    };
    bridge.ready();
  }, []);
  useSize(win, parts);

  const armed = useSyncExternalStore(subscribeEyedropper, eyedropperArmed);
  // CSP is busy for every stroke (however long) and under dialogs, and the two look the same. Busy shows only when it
  // matters: a colour picked here is waiting for CSP. It never dims or resizes anything.
  const busy = waiting && status.state === 'connected';
  const statusText = armed
    ? `${Tap} the canvas to pick`
    : busy
      ? `Sent when ${photoshop ? 'Photoshop' : 'CSP'} is free`
      : status.detail && status.state !== 'connected'
        ? `${STATUS_TEXT[status.state]}: ${status.detail}`
        : STATUS_TEXT[status.state];
  const message = csp.transparent ? 'Transparent colour' : statusText;
  const boxState = busy
    ? 'busy'
    : status.state === 'connecting'
      ? 'connecting'
      : status.state === 'connected'
        ? 'ok'
        : 'bad';
  // what Match can take a value from: the sub colour, the last few used, and the palette
  const matchList = [
    ...(sub ? [{ name: 'Sub colour', oklch: hexToOklch(css(sub)) }] : []),
    ...recentColours.slice(1, 5).map((h) => ({ name: `Recent ${h}`, oklch: hexToOklch(h) })),
    ...palette.rows.slice(0, 8).map((r) => ({ name: r.name, oklch: r.ramp ? r.ramp.base : coloursOf(palette, r)[0] })),
  ];

  const props: PartProps = {
    value,
    colour,
    onChange,
    main,
    sub,
    layout,
    match: matchList,
    set: (v) => {
      colour.begin();
      onChange(v);
    },
    take: (row, base, v) => {
      hold(row, base, v);
      colour.begin();
      onChange(v);
    },
    g: { onBegin: () => colour.begin() },
  };
  // V toggles Hold value from a hardware keyboard, as in Design Tools' picker
  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.code !== 'KeyV' || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.defaultPrevented || isText(e.target))
      return;
    e.preventDefault();
    toggleValueLock();
  };

  return (
    <div
      className="frame"
      data-min={minimized || undefined}
      data-docked={docked || undefined}
      data-dock={android ? dock : undefined}
      data-compact={layout !== 'full' || undefined}
    >
      <TitleBar win={win} grey={parts.grey} />
      {!minimized && (
        <>
          <main className="body" data-grey={parts.grey || undefined}>
            <div className={`${s.picker} parts`} data-picker={style} onKeyDown={onKeyDown}>
              {shown(parts[layout]).map((id) => {
                const { Part } = PARTS[id];
                return <Part key={id} {...props} />;
              })}
              <Tabs layout={parts[layout]} p={props} />
            </div>
          </main>
          {android ? (
            <footer className="status">
              <Boxes main={main} sub={sub} index={csp.index} transparent={csp.transparent} state={boxState} />
              <span className="st" role="status" data-state={status.state} data-busy={busy || undefined}>
                {message}
              </span>
              {status.state === 'unpaired' && (
                <button type="button" className="pair" onClick={() => bridge.pair()}>
                  Pair…
                </button>
              )}
            </footer>
          ) : (
            message && (
              <footer className="status" role="status">
                {message}
              </footer>
            )
          )}
          {sheet && <PartsSheet layout={layout} onDone={() => setSheet(false)} />}
        </>
      )}
      {edges.map((e) => (
        <Grip key={e} edge={e} />
      ))}
      <svg width="0" height="0" aria-hidden="true" focusable="false" style={{ position: 'absolute' }}>
        <filter id="okp-grey" colorInterpolationFilters="sRGB">
          <feColorMatrix type="matrix" values={greyMatrix()} />
        </filter>
      </svg>
      <MenuHost />
      <ToastHost />
    </div>
  );
}

declare global {
  interface Window {
    cspPicker: {
      onCspColor(c: CspColor): void;
      onSubColor(c: { r: number; g: number; b: number }): void;
      onStatus(s: Status): void;
      onDock(docked: boolean): void;
      onAuto(on: boolean): void;
      onSkin(k: Skin): void;
      onLeft(x?: null): void;
      onTheme(t: 'dark' | 'light'): void;
      onLayout(l: { dock?: Dock; display?: Display; minimized?: boolean }): void;
      onFile(name: string, base64: string): void;
      onPaste(text: string): void;
    };
  }
}

addEventListener('contextmenu', (e) => e.preventDefault());
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

// Windows: the canvas keeps the keyboard: only a field that is clicked takes it, until it is done. (An inactive page gets no
// focus events, so the click asks for it.)
if (!android)
  addEventListener('pointerup', (e) => {
    if (isText(e.target)) bridge.typing(true);
  });
// (focusout also fires while the window itself is changing hands: only a field that was really left is done)
if (!android)
  addEventListener('focusout', () =>
    setTimeout(() => {
      if (!isText(document.activeElement)) bridge.typing(false);
    }),
  );
