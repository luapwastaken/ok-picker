// The Photoshop side of the panel: passes the two colours between Photoshop and the web view, and does what a page
// cannot (the clipboard, a Save dialog, the eyedropper tool, keeping the settings). The messages are panel/src/bridge.ts's:
// [name, ...args] in both directions.
const { app, core, action } = require('photoshop');
const { storage } = require('uxp');

const KEY = 'ok-picker';
let view = null;
const tell = (...m) => view && view.postMessage(m);

// ── the settings ──
const kept = (() => {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || {};
  } catch (e) {
    return {};
  }
})();
function keep(k, v) {
  if (v === null) delete kept[k];
  else kept[k] = v;
  localStorage.setItem(KEY, JSON.stringify(kept));
}

// ── colours ──
const rgb = (c) => ({ r: Math.round(c.rgb.red), g: Math.round(c.rgb.green), b: Math.round(c.rgb.blue) });
let last = '';
/** both colours to the panel, when either has changed since the last time */
function report(again) {
  let main, sub;
  try {
    main = rgb(app.foregroundColor);
    sub = rgb(app.backgroundColor);
  } catch (e) {
    return;
  } // no colour to read right now: the next look has it
  // a colour still on its way counts as there already, or the panel would jump back to the old one
  const coming = want.colour || doing.colour;
  const held = !!coming;
  if (held) main = { r: coming[0], g: coming[1], b: coming[2] };
  const now = JSON.stringify([main, sub, blocked, held]);
  if (now === last && !again) return;
  last = now;
  tell('onCspColor', Object.assign({ index: 0, canSet: !blocked, held: blocked && held }, main));
  tell('onSubColor', sub); // last: with it the panel knows both
}

// ── changes to Photoshop: only the newest colour and tool wait, however fast the panel sends them ──
let want = {};
/** what Photoshop is being asked for right now: it may take its time, or say that it is busy */
let doing = {};
let running = false;
/** Photoshop takes nothing right now: a dialog is open, or a stroke is being drawn */
let blocked = false;
async function run() {
  if (running) return;
  running = true;
  let failed = 0;
  while (want.colour || want.tool) {
    const now = want;
    doing = now;
    want = {};
    const commands = [];
    if (now.colour)
      commands.push({
        _obj: 'set',
        _target: [{ _ref: 'color', _property: 'foregroundColor' }],
        to: { _obj: 'RGBColor', red: now.colour[0], grain: now.colour[1], blue: now.colour[2] },
      });
    if (now.tool) commands.push({ _obj: 'select', _target: [{ _ref: now.tool }] });
    try {
      await core.executeAsModal(() => action.batchPlay(commands, {}), { commandName: 'OK Picker' });
      failed = 0;
      blocked = false;
    } catch (e) {
      // 9: Photoshop is busy, which ends by itself. Anything else is given up after a few tries
      if (e.number !== 9 && ++failed > 20) {
        console.error('OK Picker:', e);
        blocked = false;
        continue;
      }
      want = Object.assign({}, now, want);
      doing = {};
      if (!blocked) {
        blocked = true;
        report();
      }
      await new Promise((ok) => setTimeout(ok, 150));
    }
  }
  doing = {};
  running = false;
  report();
}

// ── the eyedropper: Photoshop's own tool, until a colour is picked ──
let before = null;
function eyedropper(on) {
  if (on) {
    const tool = want.tool || doing.tool || app.currentTool.id; // the one still on its way back, if this is a second go
    if (tool === 'eyedropperTool') return;
    before = tool;
    want.tool = 'eyedropperTool';
  } else if (before) {
    want.tool = before;
    before = null;
  } else return;
  run();
}

// ── files ──
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
function bytes(base64) {
  const s = base64.replace(/=+$/, '');
  const out = new Uint8Array(Math.floor((s.length * 3) / 4));
  for (let i = 0, n = 0, bits = 0, held = 0; i < s.length; i++) {
    held = ((held << 6) | B64.indexOf(s[i])) & 0xffffff;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out[n++] = (held >> bits) & 255;
    }
  }
  return out;
}
async function save(name, mime, base64) {
  const file = await storage.localFileSystem.getFileForSaving(name, { types: [name.split('.').pop()] });
  if (file) await file.write(bytes(base64).buffer, { format: storage.formats.binary });
}

// ── Photoshop's four looks: panel, title strip, lines ──
const SKINS = {
  darkest: ['#323232', '#282828', '#1f1f1f'],
  dark: ['#535353', '#424242', '#383838'],
  light: ['#b8b8b8', '#a6a6a6', '#8f8f8f'],
  lightest: ['#f0f0f0', '#dedede', '#c4c4c4'],
};
function skin() {
  const [body, strip, line] = SKINS[document.theme.getCurrent()] || SKINS.dark;
  tell('onSkin', { body, strip, line, title: 24 });
}

const FROM_PANEL = {
  hello: () => tell('kept', kept),
  keep,
  ready() {
    tell('onDock', true);
    skin();
    report(true);
  },
  setColor(r, g, b) {
    want.colour = [r, g, b];
    run();
  },
  eyedropper,
  copy: (text) => navigator.clipboard.writeText(text),
  async paste() {
    const got = await navigator.clipboard.readText();
    tell('onPaste', typeof got === 'string' ? got : (got && got['text/plain']) || '');
  },
  save,
};

window.addEventListener('message', async (e) => {
  if (!Array.isArray(e.data)) return;
  const [name, ...args] = e.data;
  if (!Object.prototype.hasOwnProperty.call(FROM_PANEL, name)) return; // what only the other programs' windows do
  try {
    await FROM_PANEL[name](...args);
  } catch (err) {
    console.error('OK Picker:', name, err);
  }
});
document.addEventListener('DOMContentLoaded', () => {
  view = document.getElementById('panel');
  document.theme.onUpdated.addListener(skin);
  action.addNotificationListener(['foregroundColorChanged', 'set', 'exchange', 'reset'], () => report());
  setInterval(report, 500, false); // for a change that comes without an event
});
