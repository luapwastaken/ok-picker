// Refreshes design-tools/src: the part of Design Tools (https://github.com/luapwastaken/Design-tools) the picker is made of.
//   node design-tools/sync.mjs <path to a Design Tools checkout>
// It copies what panel/src imports as `dt:...` and what Krita's fixtures load, with everything those files import. The
// copies are never edited here: a fix goes into Design Tools and comes back through this script.
import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { STANDINS } from '../panel/standins.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const from = process.argv[2];
if (!from || !existsSync(path.join(from, 'src/shared/color/index.ts'))) throw new Error('usage: node design-tools/sync.mjs <Design Tools checkout>');

const files = (dir) => readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => path.join(e.parentPath, e.name));
const todo = [];
for (const f of files(path.join(here, '../panel/src'))) for (const m of readFileSync(f, 'utf8').matchAll(/'dt:([^']+)'/g)) todo.push(m[1]);
for (const m of readFileSync(path.join(here, '../krita/tests/make_fixtures.mjs'), 'utf8').matchAll(/'src\/([^']+\.ts)'/g)) todo.push(m[1]);

const IMPORT = /^[ ]*(?:import|export)(?![ ]+type\b)(?:[^'";=]*?from)?[ ]*['"]([.][^'"]+)['"]/gm;
const need = new Set();
const missing = [];
while (todo.length) {
  const rel = todo.pop();
  if (need.has(rel) || STANDINS.includes(rel)) continue;
  const file = path.join(from, 'src', rel);
  if (!existsSync(file)) { missing.push(rel); continue; }
  need.add(rel);
  if (!/\.(ts|tsx|css)$/.test(rel)) continue;
  const text = readFileSync(file, 'utf8');
  const found = rel.endsWith('.css')
    ? [...text.matchAll(/(?:@import\s+|url\()\s*['"]?(\.[^'")]+)/g)]
    : [...text.matchAll(IMPORT)];
  for (const m of found) todo.push(path.posix.normalize(path.posix.join(path.posix.dirname(rel), m[1])));
}
if (missing.length) throw new Error('not in Design Tools: ' + missing.join(', '));

rmSync(path.join(here, 'src'), { recursive: true, force: true });
for (const rel of need) {
  const to = path.join(here, 'src', rel);
  mkdirSync(path.dirname(to), { recursive: true });
  cpSync(path.join(from, 'src', rel), to);
}
const commit = execFileSync('git', ['-C', from, 'rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
writeFileSync(path.join(here, 'COMMIT'), commit + '\n');
console.log(`${need.size} files from Design Tools ${commit.slice(0, 7)}`);
