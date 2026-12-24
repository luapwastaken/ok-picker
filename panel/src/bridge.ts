// The panel's side of the bridge to its host.
//   Windows (windows/Panel.cs): page -> host is chrome.webview.postMessage([name, ...args]); host -> page is a message
//     [name, ...args], which calls window.cspPicker[name](...args).
//   Android (android/.../PanelBridge.kt): page -> host calls window.AndroidBridge[name](...args), strings and numbers only;
//     host -> page calls window.cspPicker directly.
//   Photoshop (photoshop/main.js): the same messages as Windows, through window.uxpHost and the page's own message event.
// window.cspPicker is installed by main.tsx. In a plain browser there is no host: every call goes to
// window.__bridgeCalls, so a test can read what the panel sent.

export type Phase = 'start' | 'move' | 'end';
export type Edge = 'left' | 'right' | 'top' | 'bottom' | 'bottomleft' | 'bottomright';
export type Display = 'popup' | 'tab';
export type BridgeCall = { fn: string; args: unknown[] };

type WebView = { postMessage(m: unknown): void; addEventListener(t: 'message', f: (e: MessageEvent) => void): void };
type AndroidBridge = Record<string, ((...args: unknown[]) => void) | undefined>;
declare global {
  interface Window {
    AndroidBridge?: AndroidBridge;
    uxpHost?: { postMessage(m: unknown): void };
    __bridgeCalls?: BridgeCall[];
  }
}

const webview = (window as { chrome?: { webview?: WebView } }).chrome?.webview;
const droid = window.AndroidBridge;
const uxp = window.uxpHost; // looked for before webview: Photoshop's web view on Windows may have both
export const host: 'windows' | 'android' | 'photoshop' | null = droid
  ? 'android'
  : uxp
    ? 'photoshop'
    : webview
      ? 'windows'
      : null;

/** calls as Android's host takes them: also in a browser opened with ?platform=android, for the checks */
const asAndroid = host === 'android' || (!host && new URLSearchParams(location.search).get('platform') === 'android');

const calls: BridgeCall[] = (window.__bridgeCalls = []);
const call = (fn: string, ...args: unknown[]): void => {
  if (droid) {
    // the methods are native: called on the object itself, and one an older app lacks is passed over
    try {
      if (typeof droid[fn] === 'function') droid[fn]!(...args);
    } catch (e) {
      console.warn('bridge', fn, e);
    }
  } else if (uxp) uxp.postMessage([fn, ...args]);
  else if (webview) webview.postMessage([fn, ...args]);
  else calls.push({ fn, args });
};
const hear = (e: MessageEvent) => {
  if (!Array.isArray(e.data)) return;
  const [fn, ...args] = e.data as [keyof Window['cspPicker'], ...never[]];
  (window.cspPicker?.[fn] as ((...x: never[]) => void) | undefined)?.(...args);
};
if (uxp) window.addEventListener('message', hear);
else webview?.addEventListener('message', hear);

export const bridge = {
  /** sRGB bytes, 0..255. Called continuously while dragging; the host keeps the latest only. */
  setColor: (r: number, g: number, b: number) => call('setColor', r, g, b),
  copy: (text: string) => call('copy', text),
  /** 'minimize:<title bar px>' | 'restore' | 'close' | 'compact:on' | 'compact:off' | 'fit:<px>' | 'look:<theme>' | 'density:<size>' */
  frame: (action: string) => call('frame', action),
  /** moves ('title') or resizes (an edge) the window: Windows takes the pointer's screen position, Android its place in the panel */
  drag: (
    what: Edge | 'title',
    phase: Phase,
    e: { screenX: number; screenY: number; clientX: number; clientY: number },
  ) => {
    if (!asAndroid) return call('drag', what, phase, e.screenX, e.screenY, e.clientX, e.clientY);
    if (what === 'title') call('dragTitle', phase, e.clientX, e.clientY);
    else call('resize', what, phase, e.clientX, e.clientY);
  },
  /** true: hold Alt in Clip Studio so its brush becomes the eyedropper; false: release it */
  eyedropper: (on: boolean) => call('eyedropper', on),
  /** a file through the system's Save dialog: its bytes as base64 */
  save: (name: string, mime: string, base64: string) => call('save', name, mime, base64),
  /** asks for the clipboard's text: it comes back through onPaste */
  paste: () => call('paste'),
  ready: () => call('ready'),

  // Windows
  /** a button or pen is down on the panel: the host leaves the focus alone until it is let go */
  press: (on: boolean) => call('press', on),
  /** a field or a menu needs the keyboard, or is done with it: the canvas has it the rest of the time */
  typing: (on: boolean) => call('typing', on),
  /** wait in the background from the Windows sign-in on, so the panel opens together with Clip Studio */
  auto: (on: boolean) => call('auto', on),

  // Android
  pair: () => call('pair'),
  sendReport: () => call('sendReport'),
  setDisplay: (mode: Display) => call('setDisplay', mode),
  /** a file through Android's share sheet */
  share: (name: string, mime: string, base64: string) => call('share', name, mime, base64),
  /** Android's file picker, since a web view in an overlay has none: the file comes back through onFile */
  open: () => call('open'),
};
