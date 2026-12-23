// Every check of the panel, on a fresh build: node panel/check/all.mjs
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const run = (file) => {
  console.log(`\n── ${file}`);
  return (
    spawnSync(process.execPath, [fileURLToPath(new URL(file, import.meta.url))], { stdio: 'inherit' }).status === 0
  );
};
const failed = [
  '../build.mjs',
  'types.mjs',
  'verify.mjs',
  'framework.mjs',
  'penmenu.mjs',
  'tools.mjs',
  'photoshop.mjs',
].filter((f) => !run(f));
console.log(failed.length ? `\nFAILED: ${failed.join(', ')}` : '\nall checks passed');
process.exit(failed.length ? 1 : 0);
