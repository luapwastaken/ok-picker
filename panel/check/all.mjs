// Every check of the panel, on a fresh build: node panel/check/all.mjs
// After the build they run side by side, a few at a time: each has a browser, a port and a profile of its own. verify.mjs goes first and alone:
// it checks that a colour Clip Studio reports within 1.5 s counts as an echo, which a busy computer misses.
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const run = (what) =>
  new Promise((done) => {
    const [file, ...part] = what.split(' ');
    const child = spawn(process.execPath, [fileURLToPath(new URL(file, import.meta.url)), ...part]);
    let said = '';
    child.stdout.on('data', (part) => (said += part));
    child.stderr.on('data', (part) => (said += part));
    child.on('close', (code) => {
      console.log(`\n── ${what}\n${said.trimEnd()}`);
      done(code === 0 ? null : what);
    });
  });
const TOOLS = [
  'tabs',
  'ramp',
  'mix',
  'harmony',
  'light',
  'palette',
  'toasts',
  'messages',
  'check',
  'pictures',
  'parts',
  'small',
  'widths',
];
const CHECKS = [
  'types.mjs',
  'framework.mjs',
  'penmenu.mjs',
  'windows.mjs',
  'use.mjs',
  'photoshop.mjs',
  ...TOOLS.map((part) => `tools.mjs ${part}`),
];
const AT_ONCE = 6; // eighteen browsers starting together run out of resources beside other programs

const results = [await run('../build.mjs')];
if (!results[0]) {
  results.push(await run('verify.mjs'));
  const left = [...CHECKS];
  const next = async () => {
    while (left.length) results.push(await run(left.shift()));
  };
  await Promise.all(Array.from({ length: AT_ONCE }, next));
}
const failed = results.filter(Boolean);
console.log(failed.length ? `\nFAILED: ${failed.join(', ')}` : '\nall checks passed');
process.exit(failed.length ? 1 : 0);
