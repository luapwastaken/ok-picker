// Builds the panel both Clip Studio versions show: panel/dist (index.html, assets/app.js, assets/app.css).
// `dt:` imports are Design Tools' own files, from design-tools/src; the few that need its Electron shell are swapped for
// the ones in src/standins/.
import { build } from 'esbuild';
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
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
    // Web views before 111 have neither oklch() nor `in srgb` in a gradient: there, hex and the plain gradient
    const older = (filter, swaps) =>
      b.onLoad({ filter }, (a) => {
        let code = readFileSync(a.path, 'utf8');
        for (const [was, now] of swaps) {
          if (!code.match(was)) throw new Error(`${path.basename(a.path)} has changed in Design Tools: ${was}`);
          code = code.replace(was, now);
        }
        return {
          contents: `${code}\nfunction NEW_CSS() { return CSS.supports('color', 'oklch(0 0 0)'); }\n`,
          loader: path.extname(a.path).slice(1),
          resolveDir: path.dirname(a.path),
        };
      });
    older(/shared[\\/]color[\\/]index\.ts$/, [[/^  return `oklch\(/m, '  if (!NEW_CSS()) return toHex(o);\n$&']]);
    older(/PickerWheel\.tsx$/, [[/conic-gradient\(in srgb, /g, "conic-gradient(${NEW_CSS() ? 'in srgb, ' : ''}"]]);
    older(/pickerModels\.ts$/, [
      [/deg in srgb,/g, "deg${NEW_CSS() ? ' in srgb' : ''},"],
      [/deg in \$\{space\},/g, "deg${NEW_CSS() ? ` in ${space}` : ''},"],
    ]);
    older(/Ticks\.tsx$/, [
      [/`round\((calc\(.*?\)), 1px\)`/, "(CSS.supports('left', 'round(1px, 1px)') ? `round($1, 1px)` : `$1`)"],
    ]);
    // CopyAs keeps its format in a module variable: its setter is exported here so the panel's menu can set it too
    b.onLoad({ filter: /CopyAs\.tsx$/ }, (a) => ({
      contents: readFileSync(a.path, 'utf8') + '\nexport { remember as setCopyFormat };\n',
      loader: 'tsx',
      resolveDir: path.dirname(a.path),
    }));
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
  plugins: [plugin],
  logLevel: 'info',
});
cpSync(path.join(here, 'index.html'), path.join(out, 'index.html'));

// A touch screen keeps :hover on whatever was tapped last, so every button would stay highlighted after a tap. Hover styles
// apply only where there is a real pointer: each :hover rule moves under (hover: hover). The bundle is flat after esbuild
// (nesting lowered), so a brace walk is enough.
function hoverOnly(css) {
  const close = (s, open) => {
    for (let d = 0, j = open; j < s.length; j++) {
      if (s[j] === '{') d++;
      else if (s[j] === '}' && --d === 0) return j;
    }
    return s.length - 1;
  };
  const split = (sel) => {
    const r = [];
    let d = 0,
      from = 0;
    for (let j = 0; j < sel.length; j++) {
      const c = sel[j];
      if (c === '(' || c === '[') d++;
      else if (c === ')' || c === ']') d--;
      else if (c === ',' && !d) {
        r.push(sel.slice(from, j));
        from = j + 1;
      }
    }
    return [...r, sel.slice(from)];
  };
  let res = '';
  for (let i = 0; i < css.length;) {
    const brace = css.indexOf('{', i);
    const semi = css.indexOf(';', i);
    if (css[i] === '@' && semi !== -1 && (brace === -1 || semi < brace)) {
      res += css.slice(i, semi + 1);
      i = semi + 1;
      continue;
    }
    if (brace === -1) {
      res += css.slice(i);
      break;
    }
    const end = close(css, brace);
    const head = css.slice(i, brace),
      body = css.slice(brace + 1, end);
    if (head.startsWith('@'))
      res += head + '{' + (/^@(media|supports|layer|container)/.test(head) ? hoverOnly(body) : body) + '}';
    else {
      const sels = split(head),
        hover = sels.filter((s) => s.includes(':hover')),
        rest = sels.filter((s) => !s.includes(':hover'));
      if (rest.length) res += rest.join(',') + '{' + body + '}';
      if (hover.length) res += '@media (hover:hover){' + hover.join(',') + '{' + body + '}}';
    }
    i = end + 1;
  }
  return res;
}
const cssFile = path.join(out, 'assets', 'app.css');
writeFileSync(cssFile, hoverOnly(readFileSync(cssFile, 'utf8')));
