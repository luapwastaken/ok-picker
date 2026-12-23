// Puts the plugin together from this folder and panel/dist: photoshop/dist/plugin (for Adobe's UXP Developer Tool) and
// photoshop/dist/ok_picker.ccx (to install).
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { strToU8, zipSync } from 'fflate';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(here, '..');
const read = (f) => new Uint8Array(readFileSync(path.join(root, f)));
const text = (f) => readFileSync(path.join(root, f), 'utf8');

const files = {
  'manifest.json': strToU8(
    JSON.stringify(
      { ...JSON.parse(text('photoshop/manifest.json')), version: JSON.parse(text('package.json')).version },
      null,
      2,
    ),
  ),
  'index.html': read('photoshop/index.html'),
  'main.js': read('photoshop/main.js'),
  'LICENSE.txt': read('LICENSE'),
  'THIRD-PARTY.txt': read('THIRD-PARTY.md'),
};
for (const f of readdirSync(path.join(here, 'icons'))) files[`icons/${f}`] = read(`photoshop/icons/${f}`);
for (const f of readdirSync(path.join(root, 'panel/dist/assets')))
  files[`panel/assets/${f}`] = read(`panel/dist/assets/${f}`);
// boot.js loads the panel itself, once it has the settings
const page = text('panel/dist/index.html');
if (!page.includes('src="assets/app.js"')) throw new Error('panel/index.html no longer loads assets/app.js');
files['panel/index.html'] = strToU8(page.replace('src="assets/app.js"', 'src="boot.js"'));
files['panel/boot.js'] = read('photoshop/boot.js');

for (const [name, data] of Object.entries(files)) {
  const to = path.join(here, 'dist/plugin', name);
  mkdirSync(path.dirname(to), { recursive: true });
  writeFileSync(to, data);
}
writeFileSync(path.join(here, 'dist/ok_picker.ccx'), zipSync(files));
console.log(`photoshop/dist/ok_picker.ccx: ${Object.keys(files).length} files`);
