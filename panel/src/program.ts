// The colour shared with the program the panel sits in: what it reports, what is sent back, and which reports are only
// echoes of what was sent.
import { useCallback, useEffect, useRef, useState } from 'react';
import { hexToOklch, rgb255, toHex, type Oklch } from 'dt:shared/color/index.ts';
import { fromRgb255 } from 'dt:shared/color/picker.ts';
import { usePickerColour } from 'dt:renderer/ui/pickerModels.ts';
import { bridge } from './bridge.ts';
import { cancelEyedropper, observeCspColor } from './eyedropper.ts';
import { settle, SETTLE_MS } from './parts/history.ts';
import { android } from './platform.ts';
import { asked } from './stored.ts';

export type Status = { state: 'connected' | 'connecting' | 'disconnected' | 'unpaired'; detail?: string };
export type Csp = { index: number; transparent: boolean; canSet: boolean };
export type CspColor = {
  r: number;
  g: number;
  b: number;
  index?: number;
  transparent?: boolean;
  canSet?: boolean;
  /** the last colour sent waits for the program (Photoshop) */ held?: boolean;
};

/** how long a sent colour still counts as ours when CSP reports it back, once the newest one has come back */
const ECHO_MS = 1500;
/** CSP answers within this, or the connection is given up: the newest colour sent may take this long to come back */
const ANSWER_MS = 5000;
/** a colour that waits this long for CSP to be free says so: CSP is busy for a moment after every colour it gets */
const WAITING_MS = 800;

export const STATUS_TEXT: Record<Status['state'], string> = android
  ? {
      connected: 'Connected to CSP',
      connecting: 'Connecting…',
      disconnected: 'Disconnected from CSP',
      unpaired: 'Not paired with CSP',
    }
  : {
      connected: '',
      connecting: 'Connecting…',
      disconnected: 'Waiting for Clip Studio',
      unpaired: 'Not connected. In Clip Studio: File > Connect to smartphone. No phone needed.',
    };

export type ProgramCalls = Pick<Window['cspPicker'], 'onCspColor' | 'onSubColor' | 'onStatus'>;

export function useProgram() {
  const [value, setValue] = useState<Oklch>(() => hexToOklch('#000000'));
  const [csp, setCsp] = useState<Csp>({ index: 0, transparent: false, canSet: true });
  const [main, setMain] = useState({ r: 0, g: 0, b: 0 });
  const [sub, setSub] = useState<{ r: number; g: number; b: number } | null>(null);
  const [status, setStatus] = useState<Status>({ state: (asked.get('status') as Status['state']) ?? 'connected' });

  const lastSent = useRef<[number, number, number] | null>(null);
  const live = useRef({ value, csp, status });
  live.current = { value, csp, status };
  const canSet = useRef(true);
  /** a colour has come from CSP or from a hand here: before that, the black placeholder is nobody's colour */
  const known = useRef(false);

  // the last colour CSP reported, so a repeat changes nothing on screen: its busy flag flips at every stroke, and at every
  // colour sent, with the old colour still in place. Taking that for a new one would pull a slider back under the hand.
  const lastIn = useRef('');
  // Echo rule, widened: while the panel is dragged, CSP is polled every 30 ms and can report any colour sent in the
  // last moments, not only the newest. Each one counts as ours, or the picker jumps back a step (the jittery line).
  const recent = useRef(new Map<string, number>());
  /** the newest colour sent has come back: until then CSP may be hanging, and tell older ones of ours long after */
  const answered = useRef(true);
  const [waiting, setWaiting] = useState(false);
  const waitTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const waits = useCallback(() => {
    waitTimer.current ??= setTimeout(() => setWaiting(true), WAITING_MS);
  }, []);
  const waitsNoMore = () => {
    clearTimeout(waitTimer.current);
    waitTimer.current = undefined;
    setWaiting(false);
  };
  /** an older colour of ours, reported back: takes over if CSP stays on it */
  const overtaken = useRef<ReturnType<typeof setTimeout>>(undefined);
  const send = useCallback(
    (v: Oklch) => {
      // sent even while CSP is busy: native holds the latest colour until CSP frees up (docs/PROTOCOL.md)
      if (!canSet.current) waits();
      const rgb = rgb255(v);
      const l = lastSent.current;
      if (l && l[0] === rgb[0] && l[1] === rgb[1] && l[2] === rgb[2]) return;
      lastSent.current = rgb;
      recent.current.set(rgb.join(','), performance.now());
      answered.current = false;
      clearTimeout(overtaken.current);
      bridge.setColor(rgb[0], rgb[1], rgb[2]);
    },
    [waits],
  );

  const onChange = useCallback(
    (v: Oklch) => {
      cancelEyedropper(); // a colour chosen here: none is wanted from the canvas any more
      known.current = true;
      setValue(v);
      send(v);
    },
    [send],
  );
  const colour = usePickerColour(value, onChange);

  // Recent and Previous: the colour settles once nothing has changed it for a moment, whoever changed it
  useEffect(() => {
    if (!known.current) return;
    const hex = toHex(value);
    const timer = setTimeout(() => settle(hex), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [value]);

  /** a colour from CSP itself */
  const take = (c: CspColor) => {
    setMain({ r: c.r, g: c.g, b: c.b });
    lastSent.current = null; // the next send is never a repeat of an older one
    recent.current.clear();
    known.current = true;
    setValue((old) => fromRgb255([c.r, c.g, c.b], old[2]));
  };

  const calls: ProgramCalls = {
    onCspColor(c: CspColor) {
      const next: Csp = { index: c.index ?? 0, transparent: !!c.transparent, canSet: c.canSet !== false };
      const prev = live.current.csp;
      // canSet flips at every stroke and nothing on screen shows it, so it stays out of state: a stroke re-renders nothing
      const wasFree = canSet.current;
      canSet.current = next.canSet;
      if (c.held) waits();
      if (next.canSet && !wasFree) waitsNoMore(); // CSP is free: native has sent the held colour
      if (prev.index !== next.index || prev.transparent !== next.transparent) {
        setCsp(next);
        live.current.csp = next;
      }
      if (next.transparent) {
        lastSent.current = null; // the colour before it can be asked for again
        return;
      }
      const key = `${c.r},${c.g},${c.b}`;
      const newest = lastSent.current?.join(',');
      if (key === newest) answered.current = true;
      if (key === lastIn.current) return; // same colour again: nothing to redraw
      lastIn.current = key;
      const now = performance.now();
      if (answered.current || !newest)
        for (const [k, at] of recent.current) if (now - at > ECHO_MS) recent.current.delete(k);
      if (key === newest || recent.current.has(key)) {
        // an echo of something we sent (the newest however late: CSP may have been busy): keep our own OKLCH
        if (key === newest) setMain({ r: c.r, g: c.g, b: c.b }); // the swatch shows only the newest
        observeCspColor(c, true);
        clearTimeout(overtaken.current);
        if (key !== newest)
          overtaken.current = setTimeout(
            () => lastIn.current === key && canSet.current && take(c),
            answered.current ? ECHO_MS : ANSWER_MS,
          );
        return;
      }
      observeCspColor(c, false);
      take(c);
    },
    // sent with every state change (each stroke flips CSP's busy flag): the same sub colour must not re-render
    onSubColor: (c) =>
      setSub((old) => (old && old.r === c.r && old.g === c.g && old.b === c.b ? old : { r: c.r, g: c.g, b: c.b })),
    onStatus(next) {
      if (next.state === 'connected' && live.current.status.state !== 'connected') {
        // what was chosen here in the meantime may never have arrived: CSP's own colour counts, and all can be sent again
        lastIn.current = '';
        lastSent.current = null;
      }
      live.current.status = next;
      setStatus(next);
    },
  };
  return { value, colour, onChange, csp, main, sub, status, waiting, calls };
}
