# OK Picker

A colour picker for people who paint, inside **Clip Studio Paint** (Windows and Android), **Photoshop** and **Krita**. The colours, ramps and maths are the ones in [Design Tools](https://github.com/luapwastaken/Design-tools).

![OK Picker: the picker with its ramp, light, mix and layers tools](docs/ok-picker.png)

| | Lives in | Install and use |
| --- | --- | --- |
| Clip Studio Paint, Windows | a palette, docked or floating | [windows/README.md](windows/README.md) |
| Clip Studio Paint, Android | a floating panel | [android/README.md](android/README.md) |
| Photoshop, Windows and Mac | a panel | [photoshop/README.md](photoshop/README.md) |
| Krita | a docker | [krita/README.md](krita/README.md) |

**2.0 is in beta.** Get it from [Releases](https://github.com/luapwastaken/ok-picker/releases). If something is wrong, please [report it](https://github.com/luapwastaken/ok-picker/issues/new/choose).

## The picker

- **Square, Wheel, Sliders or OKLCH**, with HSB, HSL, RGB, CMYK (approximate) and OKLCH numbers you can type into.
- Live both ways: the brush changes while you drag, and a colour picked in the program shows up in the picker.
- **Hold value** keeps a colour's grey while its hue and saturation move. **Hold hue** keeps the hue.
- **Match** gives this colour the value of another one: the sub colour, a recent colour, a palette colour.
- Type or paste any colour: hex, `rgb()`, `hsl()`, `oklch()`, a name. Copy in nine formats.
- Recent colours, tints, and a grey check.

## The tools

Eight tabs under the picker. Each can also be pinned open, or switched off.

| | |
| --- | --- |
| **Ramp** | Highlight to shadow from one colour, 3 to 9 steps: material, light, temperature, push, hue shift, saturation. Drag single steps on the lightness, chroma and hue curves. *Same value* shows the ramp in other hues at the same values. |
| **Mix** | Two colours blended on screen or as paint, with a bar to mix along. *Paint recipe* finds the tubes for the current colour. |
| **Harmony** | Complement, analogous, triad, split, tetrad. |
| **Light** | The colour as a lit ball: highlight, light, halftone, core shadow, reflected light, cast shadow, rim. Or the ramp on a sphere, a cube or cloth, with finishes such as satin and gold. |
| **Layers** | A palette set up as flats with light and shadow layers: the colour, mode and opacity of each, shown on a small still life. |
| **Palette** | Ramps and colours kept by name. Opens palette files and images, pastes lists. *Suggest* finds more colours that fit. |
| **Check** | A palette in greyscale and as the colour-blind see it, with the colours that turn alike and a fix for them. For print, the current colour's approximate CMYK and nearest Riso ink. |
| **Vary** | Variations of a palette, with ramps you can lock. |

Palettes save as `.aco` (Clip Studio, Photoshop), `.ase`, `.kpl`, `.gpl`, `.swatches` (Procreate) and `.hex`.

Right-click a swatch (long-press on Android) for what else it can do.

OK Picker is made for illustrators. Design Tools has more for designers: brand colours, text contrast, spot inks, logos, patterns, halftones and dithering.

## Build

You need [Node](https://nodejs.org), and for each program:

| | needs | command | result |
| --- | --- | --- | --- |
| Panel | | `npm install`, then `npm run build` | `panel/dist` |
| Windows | .NET SDK | `dotnet build -c Release windows` | `windows/bin/Release/net48` |
| Android | JDK 21, Android SDK | `cd android`, `./gradlew assembleRelease` | `android/app/build/outputs/apk` |
| Photoshop | | `node photoshop/pack.mjs` | `photoshop/dist/ok_picker.ccx` |
| Krita | Python | `python krita/pack.py` | `krita/dist/ok_picker.zip` |

Build the panel first: the Windows, Android and Photoshop versions all show it. `sh build.sh` does everything and puts the downloads in `out/`.

Tests: `npm run check` (the panel, in a headless browser), `./gradlew :cspremote:test` in `android` (the connection), `python -m unittest discover -s tests` in `krita`.

## What is where

- `design-tools/`: the files used from Design Tools, unchanged. `npm run sync -- <checkout>` updates them.
- `panel/`: the panel the Clip Studio and Photoshop versions show (React).
- `windows/`: the window, docking and connection (C#, WebView2).
- `android/`: the overlay and connection (Kotlin).
- `photoshop/`: the plugin round the panel (UXP).
- `krita/`: the docker (Python, Qt). Its maths is a port, checked against the panel's.
- `docs/PROTOCOL.md`: how Clip Studio's Companion Mode works.

## Credits

The Clip Studio connection builds on [clipremote](https://github.com/chocolatkey/clipremote) by chocolatkey. Libraries are listed in [THIRD-PARTY.md](THIRD-PARTY.md).

Not affiliated with or endorsed by CELSYS, Adobe or the Krita Foundation. Clip Studio Paint is a trademark of CELSYS, Inc., Photoshop of Adobe Inc. MIT licence.
