// Did this change bring new warnings? Counts the linter's findings per file and rule and compares with lint-baseline.json.
// node tools/check-new.mjs          fails when a file has more of a rule than the baseline, or any error
// node tools/check-new.mjs --save   lowers the baseline to today's counts; never raises one
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';

const FILE = 'lint-baseline.json';
const run = spawnSync(process.execPath, ['node_modules/oxlint/bin/oxlint', '--type-aware', '--format', 'json'], {
  encoding: 'utf8',
  maxBuffer: 1 << 28,
});
if (!run.stdout.trimStart().startsWith('{')) {
  throw new Error(`The linter did not run: ${run.stderr}${run.stdout.slice(0, 500)}`);
}
const found = JSON.parse(run.stdout).diagnostics.map((item) => ({
  file: item.filename.replaceAll('\\', '/'),
  rule: item.code,
  line: item.labels[0]?.span.line ?? 0,
  message: item.message,
  error: item.severity === 'error',
}));

const now = {};
for (const { file, rule } of found) {
  now[file] ??= {};
  now[file][rule] = (now[file][rule] ?? 0) + 1;
}
const before = existsSync(FILE) ? JSON.parse(readFileSync(FILE, 'utf8')) : now;
const allowed = (file, rule) => before[file]?.[rule] ?? 0;

let worse = 0;
for (const [file, rules] of Object.entries(now)) {
  for (const [rule, count] of Object.entries(rules)) {
    if (count <= allowed(file, rule)) continue;
    worse += count - allowed(file, rule);
    const lines = found.filter((item) => item.rule === rule && item.file === file).map((item) => item.line);
    console.log(`${file}  ${rule}  ${allowed(file, rule)} -> ${count}, lines ${lines.slice(0, 12).join(' ')}`);
  }
}
const errors = found.filter((item) => item.error);
for (const item of errors) console.log(`ERROR ${item.file}:${item.line}  ${item.rule}  ${item.message}`);

if (process.argv.includes('--save')) {
  const next = {};
  for (const file of Object.keys(now).sort()) {
    const kept = Object.entries(now[file])
      .map(([rule, count]) => [rule, Math.min(count, allowed(file, rule))])
      .filter(([, count]) => count > 0)
      .sort(([one], [other]) => one.localeCompare(other));
    if (kept.length) next[file] = Object.fromEntries(kept);
  }
  writeFileSync(FILE, `${JSON.stringify(next, null, 1)}\n`);
}
console.log(`${found.length} findings in all, ${worse} new, ${errors.length} errors`);
process.exitCode = worse || errors.length ? 1 : 0;
