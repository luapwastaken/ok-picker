# tests/krita: OK Picker inside the real Krita

Starts the real Krita 5.3.4 on the plugin in this repo, with a second plugin (`okpicker_harness`) that
works the real docker and reads Krita's foreground colour back through an independent path (`oracle.py` has
its own OKLab maths, not the plugin's). It runs Krita three times:

- **Phase 1** (Krita's dark theme) checks the colours: it sends Qt events straight to the docker's widgets, leaves
  the docker's settings in the profile and quits Krita through *File > Quit*.
- **Phase 2** starts Krita again in the *Krita bright* theme: it checks that the settings (style, model, plane,
  both holds, Copy as format, recent colours, the parts, the open tool, a palette) and the two Hold actions came back, and
  takes the light screenshots.
- **Phase 3** works the docker as a hand does (below).

Each phase writes `results-N.json`, `harness-N.log` and its screenshots to the output folder.

## Phases 1 and 2: the colours

They check, in 8-bit, 16-bit, linear float, CMYK, grey and wide-gamut documents: every style and model (drags on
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

## Phase 3: the hand

An event sent straight to a widget skips what a real press goes through: which window is under it, who gets the
keyboard, menus that close, shortcuts of Krita that take a key first. `hand.py` posts window messages to Krita's own
windows instead (`WM_MOUSEMOVE`, the buttons, the wheel, the keys), from a thread inside Krita, so that all of Qt and
Krita between Windows and the widget takes part. It asks a window whether a press activates it, keeps to the menu or
drag that has the mouse, slips a pixel during a click, and holds keys down for the thread that reads them. Windows itself
knows nothing of it: the real pointer and keyboard are never moved, read or taken.

`walks.py` lists the walks, each a function that takes the hand:

- `walk_fields.py`: every number and the colour field: clicked, typed into, sums, Enter, Esc, arrows, the wheel, Shift, their
  own menu, left by a press on something else; the arrows while Krita's Move tool is on.
- `walk_drags.py`: every surface dragged to its edges and past them, with another button, with Alt, cut short in the middle,
  pressed twice in a hurry, and with colours from Krita meanwhile.
- `walk_menus.py`: menus opened and closed every way, held and slid along, in the corners of the screen, by keyboard.
- `walk_messages.py`: the message at the docker's lower edge, its Undo, and what came after it.
- `walk_tools.py`: Parts, the mix bar, the curves.
- `walk_usable.py`: what somebody new needs without help: the current colour in sight, a colour in Vary that paints, the ends
  of Mix that follow, a preset undone; the contrast of the words in each of Krita's themes, measured in the picture; and
  every view at every width the docker can have, with the widest codes and numbers, looked over for text that is cut off.
- `walk_place.py`: documents coming and going, every type of document, a second window of Krita's, Krita's own keys while the
  docker is used, a file over the docker, small sizes, the room the
  docker takes when it is new, a tool opened in a low docker, and the docker at rest and during a drag (it must not lay itself out
  over and over).
- `walk_files.py`: every format saved and opened again, broken files, pictures, text, pasted colours.
- `walk_crawl.py` and `crawl.py`: the crawler. It presses every button, swatch and slider of every view, and every line of
  every menu and of the menus inside it. Each press has to change something, must keep its target until the release, and must
  leave no menu open. The `floating-` and `docked-` walks do the same at other widths, with one line of each menu.
- `walk_random.py`: 160 steps in an order drawn by lot, without a known state in between: after each the docker and Krita have
  one colour, the buttons show the settings, and no gesture, menu or box is left open. The same lot on every run.

**Stand-ins.** The job forbids the clipboard, so in phase 3 the plugin gets one of the run's own (phases 1 and 2 only check
the text each format makes). Windows' file dialog keeps lists in the user's registry, so Qt's own one opens in its place.
**The pen.** With `-Pen` every move also brings the tablet event a pen makes, ahead of the mouse message (`pen.py`).
**Not run:** a real pen and its driver, the real clipboard, Windows' file dialog.

## Run

```
powershell -File tests\krita\run.ps1 -Samples C:\path\to\samples
```

| Parameter | Meaning |
| --- | --- |
| `-Samples` | Folder of `<name>.kpl` palettes, each with a `<name>-expected.json`. Without it the palette checks are skipped, with a note. |
| `-Work` | Scratch profile and outputs, outside the repo. Default `%TEMP%\okpicker-harness`. |
| `-KritaDir` | Krita's install folder. Default `C:\Program Files\Krita (x64)`. |
| `-TimeoutSec` | Kills a phase after this long. Default 900. Every walk of phase 3 together needs 7200. |
| `-Phases` | Which phases to run, e.g. `-Phases 1,2`. Default all. |
| `-Walks` | Phase 3: only these walks, e.g. `-Walks numbers,menus`. |
| `-HandTheme` | Phase 3 in Krita's `dark` (default) or `light` theme. |
| `-Pen` | Phase 3 with the pen of a tablet instead of the mouse. |
| `-Scale` | Phase 3 as on a scaled display, e.g. `-Scale 1.5`. |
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
  sends events to its widgets and messages to its own windows; there is no real input.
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
  changes during a run, and `oracle.py` is its independent colour maths. Phase 3 is `hand.py`, `pen.py`, `walks.py` and the
  `walk_*.py` above; `bench.py` has what they share.
- `make-samples.mjs`: writes the sample `.kpl` palettes and their expected contents.
