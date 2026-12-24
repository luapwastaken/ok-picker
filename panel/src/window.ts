// The window round the panel: its look, size and place, on the host's word and on the user's.
import { useEffect, useState } from 'react';
import { bridge, type Display, type Edge } from './bridge.ts';
import type { LayoutId } from './parts/store.ts';
import { android } from './platform.ts';
import { menu } from 'dt:renderer/ui/menu.ts';
import { asked, keep, pick, stored } from './stored.ts';

export type Theme = 'dark' | 'light';
export type Density = 'small' | 'regular' | 'large';
export type Dock = 'left' | 'right' | 'float';
export type Skin = { strip: string; body: string; line: string; title: number };

export const isText = (target: EventTarget | null) =>
  target instanceof HTMLElement && target.matches('input, textarea, [contenteditable="true"]');

export type WindowCalls = Pick<Window['cspPicker'], 'onAuto' | 'onTheme' | 'onLayout' | 'onDock' | 'onSkin' | 'onLeft'>;

export function useWindow() {
  const [theme, setTheme] = useState<Theme>(
    pick(asked.get('theme') ?? (android ? stored('theme') : null), ['dark', 'light'], 'dark'),
  );
  const [docked, setDocked] = useState(asked.get('docked') === '1');
  const [density, setDensity] = useState<Density>(
    pick(asked.get('density') ?? stored('density'), ['small', 'regular', 'large'], 'regular'),
  );
  const [compact, setCompact] = useState(() => (asked.get('compact') ?? stored('compact')) === '1');
  const [auto, setAuto] = useState(false);
  const [display, setDisplay] = useState<Display>(
    pick(asked.get('display') ?? stored('display'), ['popup', 'tab'], 'popup'),
  );
  const [dock, setDock] = useState<Dock>(
    pick(asked.get('dock'), ['left', 'right', 'float'], android ? 'left' : 'float'),
  );
  const [minimized, setMinimized] = useState(asked.get('minimized') === '1');
  const [sheet, setSheet] = useState(asked.get('sheet') === '1');
  const layout: LayoutId = docked ? 'docked' : compact ? 'compact' : 'full';

  // theme, density and display go on the root: the token files key off them
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    document.documentElement.dataset.density = density;
  }, [density]);

  const chooseDensity = (size: Density) => {
    setDensity(size);
    keep('density', size);
    if (android) bridge.frame(`density:${size}`);
  };
  const chooseLook = (look: Theme) => {
    setTheme(look);
    keep('theme', look);
    bridge.frame(`look:${look}`);
  };
  const chooseDisplay = (mode: Display) => {
    setDisplay(mode);
    keep('display', mode);
    bridge.setDisplay(mode);
  };
  const chooseCompact = (c: boolean) => {
    setCompact(c);
    keep('compact', c ? '1' : '0');
  };
  const setMin = (on: boolean) => {
    setMinimized(on);
    bridge.frame(
      !on
        ? 'restore'
        : android
          ? 'minimize'
          : `minimize:${document.querySelector<HTMLElement>('.title')!.offsetHeight}`,
    );
  };
  const openSheet = () => {
    if (minimized) setMin(false);
    setSheet(true);
  };

  // a floating panel resizes from every side; one at the side of Android's CSP from the canvas side and the bottom.
  // Compact's height follows its contents, so it only gets the width.
  const all: Edge[] =
    dock === 'left'
      ? ['right', 'bottom', 'bottomright']
      : dock === 'right'
        ? ['left', 'bottom', 'bottomleft']
        : ['top', 'left', 'right', 'bottom', 'bottomleft', 'bottomright'];
  const sides = android
    ? all.filter((edge) => edge !== 'top' && edge !== 'bottom')
    : all.filter((edge) => edge === 'left' || edge === 'right');
  const edges = docked || (minimized && !android) ? [] : compact ? sides : all;

  const calls: WindowCalls = {
    onAuto: setAuto,
    onTheme: (look) => setTheme(look === 'light' ? 'light' : 'dark'),
    // where the panel sits and whether it is rolled up (Android)
    onLayout: (l) => {
      if (l.dock) setDock(l.dock);
      if (l.display) setDisplay(l.display);
      if (typeof l.minimized === 'boolean') setMinimized(l.minimized);
    },
    onDock: (on) => {
      setDocked(on);
      if (on) setMinimized(false);
    },
    // Clip Studio's own colours and title height: the token files hold the rest, dark or light
    onSkin: (k) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(k.body.slice(i, i + 2), 16));
      setTheme(r + g + b > 382 ? 'light' : 'dark');
      const root = document.documentElement.style;
      for (const [name, v] of Object.entries({
        '--module': k.body,
        '--module-head': k.strip,
        '--rule': k.line,
        '--titlebar-h': `${k.title}px`,
      }))
        root.setProperty(name, v);
    },
    // the canvas was clicked while a field or a menu had the keyboard: the field takes what was typed
    onLeft: () => {
      menu.close();
      if (isText(document.activeElement)) (document.activeElement as HTMLElement).blur();
    },
  };
  return {
    theme,
    docked,
    density,
    compact,
    auto,
    display,
    dock,
    minimized,
    sheet,
    layout,
    edges,
    calls,
    setAuto,
    setSheet,
    chooseDensity,
    chooseLook,
    chooseDisplay,
    chooseCompact,
    setMin,
    openSheet,
  };
}
export type PanelWindow = ReturnType<typeof useWindow>;

/** Tells the host how big the panel is. After bridge.ready(): before that nobody listens. */
export function useSize({ compact, layout, minimized, sheet }: PanelWindow, parts: unknown): void {
  // the window switches size on this: once at startup (after ready) and on every change
  useEffect(() => {
    bridge.frame(compact ? 'compact:on' : 'compact:off');
  }, [compact]);
  // Compact: the window's height follows its contents (or the Panel parts sheet while it is open)
  useEffect(() => {
    if (layout !== 'compact' || minimized) return;
    let sent = 0;
    const fit = () => {
      const find = (sel: string) => document.querySelector(sel) as HTMLElement | null;
      const title = find('.title'),
        body = find('.body'),
        list = find('.parts'),
        sh = find('.sheet'),
        foot = android ? find('.status') : null;
      if (!title || !body || !list) return;
      const cs = getComputedStyle(body);
      // measured without the scroll bar of a window that is still too low: it takes width, and with it the height that
      // follows from the width, so the bar would stay
      body.style.overflowY = 'hidden';
      const content =
        list.offsetHeight + parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom) + (foot?.offsetHeight ?? 0);
      body.style.overflowY = '';
      const h = Math.ceil(title.offsetHeight + Math.max(content, sh ? sh.scrollHeight : 0));
      if (h !== sent) {
        sent = h;
        bridge.frame(`fit:${h}`);
      }
    };
    const ro = new ResizeObserver(fit);
    for (const sel of ['.parts', '.status', '.sheet']) {
      const part = document.querySelector(sel);
      if (part) ro.observe(part);
    }
    fit();
    return () => ro.disconnect();
  }, [layout, minimized, sheet, parts]);
}
