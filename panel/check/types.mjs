// Type checks panel/src. Design Tools' files are checked in their own project: here some of their imports are stand-ins,
// so what the compiler says about them is left out.
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { root } from './lib.mjs';

const top = path.resolve(root, '..');
const { stdout } = spawnSync(
  process.execPath,
  [path.join(top, 'node_modules/typescript/bin/tsc'), '-p', top, '--pretty', 'false'],
  { cwd: top, encoding: 'utf8' },
);
const mine = stdout.split('\n').filter((l) => l.startsWith('panel/'));
console.log(mine.length ? mine.join('\n') : 'types ok');
process.exitCode = mine.length ? 1 : 0;
