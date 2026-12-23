// Style and mistakes, in every language whose tool is installed: node tools/lint.mjs
// `--fix` puts the code in shape first. Tests are separate: npm run check, and see the README.
import { spawn, spawnSync } from 'node:child_process';

const RUFF = 'ruff@0.17.8';
const fix = process.argv.includes('--fix');
const has = (command) => spawnSync(command, ['--version'], { shell: true }).status === 0;
const gradle = process.platform === 'win32' ? String.raw`.\gradlew.bat` : './gradlew';
const jobs = [
  ['panel, format', `npx oxfmt ${fix ? '' : '--check'} panel photoshop tools android/probe "krita/**/*.mjs"`],
  ['panel, mistakes', 'node tools/check-new.mjs'],
];
if (has('uvx')) {
  jobs.push(['Krita, format', `uvx -q ${RUFF} format ${fix ? '' : '--check'} krita`]);
  jobs.push(['Krita, mistakes', `uvx -q ${RUFF} check krita`]);
} else console.log('no uv (docs.astral.sh/uv): the Krita version is left out');
if (has('dotnet')) {
  jobs.push(['Windows, format', `dotnet format windows/OkPicker.csproj ${fix ? '' : '--verify-no-changes'}`]);
} else console.log('no .NET SDK: the Windows version is left out');
if (process.env.ANDROID_HOME) {
  jobs.push(['Android, format', `${gradle} -q ${fix ? 'ktlintFormat' : 'ktlint'}`, 'android']);
} else console.log('ANDROID_HOME not set: the Android version is left out');

const run = ([name, command, cwd]) =>
  new Promise((done) => {
    const child = spawn(command, { shell: true, cwd });
    let said = '';
    child.stdout.on('data', (part) => (said += part));
    child.stderr.on('data', (part) => (said += part));
    child.on('close', (code) => {
      console.log(`${code ? 'FAILED' : 'ok    '} ${name}${code ? `\n${said}` : ''}`);
      done(code === 0);
    });
  });
const fine = await Promise.all(jobs.map(run));
process.exitCode = fine.every(Boolean) ? 0 : 1;
