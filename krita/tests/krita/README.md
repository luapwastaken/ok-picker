# tests/krita: OK Picker inside the real Krita

Starts the real Krita 5.3.4 on the plugin in this repo, with a second plugin (`okpicker_harness`) that
drives the real docker through its widgets (synthetic Qt events sent straight to them) and reads Krita's
foreground colour back through an independent path (`oracle.py` has its own OKLab maths, not the plugin's).
It runs Krita twice:

- **Phase 1** (Krita's dark theme) runs every check, leaves the docker's settings in the profile and quits
  Krita through *File > Quit*.
- **Phase 2** starts Krita again in the *Krita bright* theme: it checks that the settings (style, model, plane,
  both holds, Copy as format, recent colours) and the two Hold actions came back, and takes the light screenshots.

Each phase writes `results-N.json`, `harness-N.log` and its screenshots to the output folder.

It checks, in 8-bit, 16-bit, linear float, CMYK, grey and wide-gamut documents: every style and model (drags on
the areas, the Wheel's ring and area, the bars, the tracks and the planes, with Krita's colour compared to the
docker's after every move; arrow keys; the C track's snap to the sRGB edge, Alt bypassing it; Max chroma);
Hold value across full hue sweeps in every style, read back through the harness's own maths (within 0.5/100);
the Value field, Hold hue and Match (Krita's background colour and recent colours); the colour field in a dozen
syntaxes and what it says when it can't read one; the number fields; previous, tints and recent; colours changed
outside the docker; the eight colour tools at 240 and 400 px (opening, closing, nothing cut off, the ramp staying put after
a pick, drags with a tool open), the lit object while its light turns, the still life, Check's Print view, Suggest, and the
parts sheet with a tool pinned; document and tab switching; the two actions; one write per drag move; layout at 240, 480
and 620 px (nothing clipped, no horizontal bar, areas scale); the marker ring at every edge; timing and memory
over thousands of events; the Python Plugin Manager entry; and, when given sample palettes, Krita loading the
`.kpl` files Design Tools writes. Screenshots: every style and model at 240 and 480 px, Hold value off and on,
in both themes, plus contact sheets of them (`sheet-<theme>-<width>px[-hold].png`).

**Not run:** Copy as to the clipboard. The job forbids clipboard access, so the harness checks the menu and the
text each format makes, and says so in the run's SKIPPED list.

## Run

```
powershell -File tests\krita\run.ps1 -Samples C:\path\to\samples
```

| Parameter | Meaning |
| --- | --- |
| `-Samples` | Folder of `<name>.kpl` palettes, each with a `<name>-expected.json`. Without it the palette checks are skipped, with a note. |
| `-Work` | Scratch profile and outputs, outside the repo. Default `%TEMP%\okpicker-harness`. |
| `-KritaDir` | Krita's install folder. Default `C:\Program Files\Krita (x64)`. |
| `-TimeoutSec` | Kills a phase after this long. Default 900. |
| `-Fresh` | Wipes the scratch profile first (Krita's first-run behaviour). |

It prints a summary (checks, passed, failed, skipped) and exits 0 only if every check passed. Results and
screenshots are in `<Work>\out`; `results-N.json` has the numbers behind every check.

To make sample palettes, point `make-samples.mjs` at a Design Tools checkout that has `writeKpl`:

```
node tests\krita\make-samples.mjs C:\path\to\designtools C:\path\to\samples
```

Needs Windows, Krita 5.3.4 (Qt5, PyQt5) and PowerShell 5.1. It uses nothing that Krita does not ship.

## What it never touches

- **Your screen, mouse, keyboard, focus and clipboard.** Krita runs on a private desktop of the same
  window station: its windows are invisible, take no focus and get no input from you. The test plugin
  sends events straight to widgets; there is no real input.
- **Your other windows.** The process runs inside a Job Object (`hidden.ps1`) whose UI limits the OS
  enforces: no clipboard read or write, no handles to windows of processes outside the job, no desktop
  switching, no log-off, no display or system-parameter changes. Closing the job kills everything in it,
  and on a timeout only that job is terminated, so only processes the run started can die.
- **Your Krita.** `run.ps1` refuses to start while any `krita.exe` is running: Krita's single-instance
  check has no off switch and a second Krita would hand its arguments to yours. It also takes a snapshot
  of every place Krita could write in your real profile (`realprofile.ps1`) before and after, and says if
  anything changed.
- **Your profile.** `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA`, `TEMP` and `TMP` all point into the
  scratch folder for the run (and are put back afterwards), so settings, caches, temp files and the
  plugin copies all stay there. The plugin under test is copied from `ok_picker/`, never edited.
- **Your files.** It only deletes inside the scratch folder, and only if a marker file shows that folder
  was made by this script; it refuses a `-Work` that is inside the repo or that holds anything else.

Qt's offscreen platform would be the obvious way to hide Krita, but it crashes Krita 5.3.4 on Windows
(no OpenGL context: `KisOpenGL::initialize` dereferences an empty result), hence the private desktop.

## Files

- `run.ps1`: the entry point: guards, scratch profile, launch, summary.
- `hidden.ps1`: starts a command on the private desktop inside the Job Object.
- `realprofile.ps1`: the before/after snapshot of your real Krita profile.
- `okpicker_harness/`, `okpicker_harness.desktop`: the test plugin. `__init__.py` runs the checks in order, `check_*.py` are the
  checks by subject, `drive.py` sends the events, `krita_side.py` reads Krita, `report.py` keeps the results, `live.py` what
  changes during a run, and `oracle.py` is its independent colour maths.
- `make-samples.mjs`: writes the sample `.kpl` palettes and their expected contents.
