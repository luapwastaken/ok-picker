# Code cleanup, December 2026

Goal: another developer can read and work on this, and the program does what it did before. Branch `cleanup`, from
2.0 beta 1. `design-tools/` is a copy of another project and was left out.

| | before | after |
| --- | --- | --- |
| Files | 262 | 312 |
| Lines | 37,853 | 46,400 |
| Longest line | 393 | 316 (in `design-tools/`) |
| Lines over 120 characters | 1,935 | 817, 207 of them outside `design-tools/` |
| Largest file of our own | 1,752 lines, 76 KB | 751 lines, 28 KB (`krita/ok_picker/docker.py`) |
| Linter, TypeScript and JavaScript | 1,402 findings, 27 errors | 541 findings, 0 errors |
| Linter, Python | 543 findings | 0 |
| Checks for style and mistakes | none | `npm run lint`, and a hook before each commit |

The 1,402 came down partly by fixing and partly by allowing one-letter names for colour channels.

## Done

1. **Checks.** oxlint and oxfmt, ruff, ktlint, `dotnet format`; one command for all; `lint-baseline.json` holds the old
   findings, so only new ones stop a commit. The hook also refuses keys (tried with a made-up one).
2. **Format only**, every language.
3. **Files split by subject**: the Krita tools, text reader, lit object and test harness; the panel's `main.tsx`; the
   Android overlay service; the Windows panel; the fixtures script.

## How it was compared

| | |
| --- | --- |
| Panel | Same bundle after formatting. All 52 checks. 48 pictures the same, apart from drawing noise of 1/255. |
| Krita | Every function and class compared as syntax trees. 194 tests. In Krita 5.3.4 itself 225 checks, and 184 of 185 pictures the same; the last one is Krita's own brush outline. |
| Android | Old and new app through the same 36 steps in an emulator (open, drag, dock, resize, minimize, rotate, paste, close). Same windows and settings, up to where the test's finger let go. |
| Windows | Same program byte for byte after wrapping lines. After the split: `--check`, drag, type, eyedropper, docking and files against a stand-in for Clip Studio. |
| Fixtures | All five generated files byte for byte the same. |

## Faults found

- Fixed, Android: a panel dragged past the bottom edge stuck there on the next drag and did not dock when dropped on the
  square. It is in 2.0 beta 1.

## Left

- `docker.py`, `widgets.py`, `toolstate.py` and `toolkit.py` in `krita/ok_picker` are still 630 to 750 lines. Each is
  about one thing, so they stay whole.
- 541 linter findings, most of them short names.
- The fixtures draw from one row of random numbers, so the groups in `make_fixtures.mjs` have to stay in order.
- Android's windows and the Windows docking have no automatic test in the repo.
- The compiled `app.js` comes out in one of two versions of equal length from the same source (esbuild names variables in
  a different order), so comparing two builds byte for byte can fail without a reason.
- Not run in: a real Clip Studio, an Android tablet, Krita 6, Photoshop on a Mac.
