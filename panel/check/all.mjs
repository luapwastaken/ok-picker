// Every check of the panel, on a fresh build: node panel/check/all.mjs
// After the build they run side by side: each has a browser, a port and a profile of its own. verify.mjs goes first and alone:
// it checks that a colour Clip Studio reports within 1.5 s counts as an echo, which a busy computer misses.
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const run = (file) =>
  new Promise((done) => {
    const child = spawn(process.execPath, [fileURLToPath(new URL(file, import.meta.url))]);
    let said = '';
    child.stdout.on('data', (part) => (said += part));
    child.stderr.on('data', (part) => (said += part));
    child.on('close', (code) => {
      console.log(`\n── ${file}\n${said.trimEnd()}`);
      done(code === 0 ? null : file);
    });
  });
const CHECKS = ['types.mjs', 'framework.mjs', 'penmenu.mjs', 'tools.mjs', 'photoshop.mjs'];
const results = [await run('../build.mjs')];
if (!results[0]) results.push(await run('verify.mjs'), ...(await Promise.all(CHECKS.map(run))));
const failed = results.filter(Boolean);
console.log(failed.length ? `\nFAILED: ${failed.join(', ')}` : '\nall checks passed');
process.exit(failed.length ? 1 : 0);
