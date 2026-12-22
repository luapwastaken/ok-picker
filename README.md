# OK Picker

A colour picker for people who paint, inside **Clip Studio Paint** (Windows and Android) and **Krita**. The colours, ramps and maths are the ones in [Design Tools](https://github.com/luapwastaken/Design-tools).

![OK Picker: the picker with its ramp, harmony, light and mix tools](docs/ok-picker.png)

| | Lives in | Install and use |
| --- | --- | --- |
| Clip Studio Paint, Windows | a palette, docked or floating | [windows/README.md](windows/README.md) |
| Clip Studio Paint, Android | a floating panel | [android/README.md](android/README.md) |
| Krita | a docker | [krita/README.md](krita/README.md) |

## The picker

- **Square, Wheel, Sliders or OKLCH**, with HSB, HSL, RGB, CMYK (approximate) and OKLCH numbers you can type into.
- Live both ways: the brush changes while you drag, and a colour picked in the program shows up in the picker.
- **Hold value** keeps a colour's grey while its hue and saturation move. **Hold hue** keeps the hue.
- **Match** gives this colour the value of another one: the sub colour, a recent colour, a palette colour.
- Type or paste any colour: hex, `rgb()`, `hsl()`, `oklch()`, a name. Copy in nine formats.
- Recent colours, tints, and a grey check.

## The tools

Eight tabs under the picker. In Clip Studio each can also be pinned open, or off.

| | |
| --- | --- |
| **Ramp** | Highlight to shadow from one colour, 3 to 9 steps: material, light, temperature, push, hue shift, saturation. Drag single steps on the lightness, chroma and hue curves. *Same value* shows the ramp in other hues at the same values. |
| **Mix** | Two colours blended on screen or as paint, with a bar to mix along. *Paint recipe* finds the tubes for the current colour. |
| **Harmony** | Complement, analogous, triad, split, tetrad. |
| **Light** | The colour as a lit ball: highlight, light, halftone, core shadow, reflected light, cast shadow, rim. |
| **Layers** | A palette set up as flats with light and shadow layers: the colour, mode and opacity of each. |
| **Palette** | Ramps and colours kept by name. Opens palette files and images, pastes lists. |
| **Check** | A palette in greyscale and as the colour-blind see it, with the colours that turn alike. |
| **Vary** | Variations of a palette, with ramps you can lock. |

Palettes save as `.aco` (Clip Studio, Photoshop), `.ase`, `.kpl`, `.gpl`, `.swatches`, `.hex`, CSS, Tailwind, JSON, design tokens and SVG.

Right-click a swatch (long-press on Android) for what else it can do.

What stays in Design Tools: painting on a canvas, the 3D light preview, and brand roles.

## Build

You need [Node](https://nodejs.org), and for each program:

| | needs | command | result |
| --- | --- | --- | --- |
| Panel | | `npm install`, then `npm run build` | `panel/dist` |
| Windows | .NET SDK | `dotnet build -c Release windows` | `windows/bin/Release/net48` |
| Android | JDK 21, Android SDK | `cd android`, `./gradlew assembleRelease` | `android/app/build/outputs/apk` |
| Krita | Python | `python krita/pack.py` | `krita/dist/ok_picker.zip` |

Build the panel before the Windows or the Android version: both show the same one. `sh build.sh` does all four and puts the downloads in `out/`.

Tests: `npm run check` (the panel, in a headless browser), `./gradlew :cspremote:test` in `android` (the connection), `python -m unittest discover -s tests` in `krita`.

## What is where

- `design-tools/`: the files used from Design Tools, unchanged. `npm run sync -- <checkout>` updates them.
- `panel/`: the panel both Clip Studio versions show (React).
- `windows/`: the window, docking and connection (C#, WebView2).
- `android/`: the overlay and connection (Kotlin).
- `krita/`: the docker (Python, Qt). Its maths is a port, checked against the panel's.
- `docs/PROTOCOL.md`: how Clip Studio's Companion Mode works.

## Credits

The Clip Studio connection builds on [clipremote](https://github.com/chocolatkey/clipremote) by chocolatkey. Libraries are listed in [THIRD-PARTY.md](THIRD-PARTY.md).

Not affiliated with or endorsed by CELSYS or the Krita Foundation. Clip Studio Paint is a trademark of CELSYS, Inc. MIT licence.
