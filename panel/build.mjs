// Builds the panel both Clip Studio versions show: panel/dist (index.html, assets/app.js, assets/app.css).
// `dt:` imports are Design Tools' own files, from design-tools/src; the few that need its Electron shell are swapped for
// the ones in src/standins/.
import { build } from 'esbuild';
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { hoverOnly } from './hover-only.mjs';
import { STANDINS } from './standins.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const DT = path.join(here, '../design-tools');
const SRC = path.join(DT, 'src');
const norm = (p) => p.replace(/\\/g, '/');
const standin = (rel) => (STANDINS.includes(rel) ? path.join(here, 'src/standins', path.basename(rel)) : null);

const plugin = {
  name: 'design-tools',
  setup(b) {
    b.onResolve({ filter: /^dt:/ }, (a) => ({ path: standin(a.path.slice(3)) ?? path.join(SRC, a.path.slice(3)) }));
    b.onResolve({ filter: /^\./ }, (a) => {
      if (!norm(a.resolveDir).startsWith(norm(SRC))) return;
      const to = standin(norm(path.relative(SRC, path.join(a.resolveDir, a.path))));
      return to ? { path: to } : undefined;
    });
    /** a Design Tools file with a few words changed, and `more` at its end */
    const swap = (filter, swaps, more = '') =>
      b.onLoad({ filter }, (a) => {
        let code = readFileSync(a.path, 'utf8');
        for (const [was, now] of swaps) {
          if (!code.match(was)) throw new Error(`${path.basename(a.path)} has changed in Design Tools: ${was}`);
          code = code.replace(was, now);
        }
        return { contents: code + more, loader: path.extname(a.path).slice(1), resolveDir: path.dirname(a.path) };
      });
    // Web views before 111 have neither oklch() nor `in srgb` in a gradient: there, hex and the plain gradient
    const older = (filter, swaps) =>
      swap(filter, swaps, "\nfunction NEW_CSS() { return CSS.supports('color', 'oklch(0 0 0)'); }\n");
    older(/shared[\\/]color[\\/]index\.ts$/, [[/^  return `oklch\(/m, '  if (!NEW_CSS()) return toHex(o);\n$&']]);
    older(/PickerWheel\.tsx$/, [[/conic-gradient\(in srgb, /g, "conic-gradient(${NEW_CSS() ? 'in srgb, ' : ''}"]]);
    older(/pickerModels\.ts$/, [
      [/deg in srgb,/g, "deg${NEW_CSS() ? ' in srgb' : ''},"],
      [/deg in \$\{space\},/g, "deg${NEW_CSS() ? ` in ${space}` : ''},"],
    ]);
    older(/Ticks\.tsx$/, [
      [/`round\((calc\(.*?\)), 1px\)`/, "(CSS.supports('left', 'round(1px, 1px)') ? `round($1, 1px)` : `$1`)"],
    ]);
    // Design Tools keeps a message up while its window is not the active one. The panel hardly ever is (the canvas has the
    // focus), so there a message stayed for good, over the controls at the bottom. A panel this small also shows a plain
    // one for less time, and only the newest.
    swap(/ui[\\/]toast\.ts$/, [
      [/new Set\(document\.hasFocus\(\) \? \[\] : \['blur'\]\)/, 'new Set()'],
      [/(hold\(id: string \| null, reason: string\) \{)/, "$1\n    if (reason === 'blur') return;"],
      [/8000 : 5000\)/, '8000 : 2500)'],
      [/show\(o: ToastOptions\): string \{/, "$&\n    if (o.kind !== 'error' && !o.undo) o = { key: 'notice', ...o };"],
    ]);
    // a message without an answer to give is marked: it lets every press through (panel.css)
    swap(/ui[\\/]Toast\.tsx$/, [
      [/data-leaving=\{t\.leaving \|\| undefined\}/, "$& data-plain={(!t.undo && t.kind !== 'error') || undefined}"],
    ]);
    // a held track is marked, for the panel to draw it paler than one that moves
    swap(/PickerChannel\.tsx$/, [[/data-track=\{label\}/, "$& data-held={locked ? '' : undefined}"]]);
    // CopyAs keeps its format in a module variable: its setter is exported here so the panel's menu can set it too
    swap(/CopyAs\.tsx$/, [], 'export { remember as setCopyFormat };');
    // pressing the button of the open menu again closes it (Match, Copy as)
    swap(/ui[\\/]menu\.ts$/, [
      [/^  open\(anchor.*\{$/m, '$&\n    if (opts.owner && opts.owner === current?.opts.owner) return menu.close();'],
    ]);
    // the message about a text that is no colour goes after the click that ends the typing, not under it; and Android's
    // keyboard has Done for the field, not a step on to the next one, which may be far down in a tool
    swap(
      /HexField\.tsx$/,
      [
        [/tryCommit\(\) \|\| revert\(\)/, 'tryCommit() || afterPress(revert)'],
        [/autoComplete="off"/, '$& enterKeyHint="done"'],
      ],
      `import { afterPress } from '${norm(path.join(here, 'src/keyboard.ts'))}';`,
    );
  },
};

// The icon package's own index reads all 1,500 icons, which made up nearly the whole build. Each file gets an index of
// only the icons it names.
const icons = {
  name: 'icons',
  setup(bundler) {
    const PACKAGE = '@phosphor-icons/react';
    bundler.onResolve({ filter: /^@phosphor-icons\/react$/ }, (found) => ({
      path: found.importer,
      namespace: 'icons',
    }));
    bundler.onLoad({ filter: /.*/, namespace: 'icons' }, (found) => {
      const code = readFileSync(found.path, 'utf8');
      const list = code.match(/import\s*\{([^}]*)\}\s*from '@phosphor-icons\/react'/)[1];
      const names = list.split(',').map((entry) => entry.trim().split(/\s+as\s+/)[0]);
      const line = (name) => `export { ${name} } from '${PACKAGE}/dist/csr/${name.replace(/Icon$/, '')}';`;
      const icon = (name) => name && !name.startsWith('type ');
      return { contents: names.filter(icon).map(line).join('\n'), resolveDir: here };
    });
  },
};

const out = path.join(here, 'dist');
rmSync(out, { recursive: true, force: true });
mkdirSync(path.join(out, 'assets'), { recursive: true });

await build({
  entryPoints: { app: path.join(here, 'src/main.tsx') },
  outdir: path.join(out, 'assets'),
  bundle: true,
  minify: true,
  format: 'iife',
  target: 'chrome100', // an Android System WebView from the last few years; WebView2 is always newer
  jsx: 'automatic',
  loader: { '.css': 'css', '.woff2': 'dataurl', '.svg': 'dataurl' },
  define: { 'import.meta.env.DEV': 'false', 'process.env.NODE_ENV': '"production"' },
  banner: { js: `/* OK Picker. Design Tools ${readFileSync(path.join(DT, 'COMMIT'), 'utf8').trim()} */` },
  plugins: [plugin, icons],
  logLevel: 'info',
});
cpSync(path.join(here, 'index.html'), path.join(out, 'index.html'));

const cssFile = path.join(out, 'assets', 'app.css');
writeFileSync(cssFile, hoverOnly(readFileSync(cssFile, 'utf8')));
