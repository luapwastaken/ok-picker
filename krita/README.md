# OK Picker

A Krita docker for picking colours, a port of the colour picker in Design Tools: Square, Wheel, Sliders and OKLCH
styles, five colour models, a value hold that keeps a colour's grey while hue and chroma move, typable numbers and
colours, Copy as, tints and recent colours. Under the picker are eight colour tools: Ramp, Mix, Harmony, Light, Layers,
Palette, Check and Vary. A colour means the same thing in all versions of OK Picker.

Needs Krita 5.3.3 or later (the first version with a foreground-colour signal). Tested on 5.3.4 (Qt5). It is written
for Krita 6 (Qt6, PyQt6) too: the docker runs under PyQt6 in the tests, but not yet
inside Krita 6. No dependencies beyond what Krita ships. It uses Krita's own widgets, so it follows the theme and font you
have chosen.

## Install

1. Copy the `ok_picker` folder and `ok_picker.desktop` into `%APPDATA%\krita\pykrita`
   (make the `pykrita` folder if it is not there). Or run `python pack.py` and import
   `dist/ok_picker.zip` with *Tools > Scripts > Import Python Plugin from File*.
2. *Settings > Configure Krita > Python Plugin Manager*: tick **OK Picker**.
3. Restart Krita, then open it from *Settings > Dockers > OK Picker*.

It works docked or floating, from about 240 px wide up. Open a document first: with none open the controls are
off and the docker says so.

## Using it

- **Style** (the top row): **Square**, **Wheel**, **Sliders** or **OKLCH**. For the first three a **Model** menu
  chooses HSB, HSL, RGB, ≈CMYK or OKLCH.
  - **Square:** the model's own area (HSB: saturation by brightness; HSL: saturation by lightness; RGB: blue by
    green; OKLCH: lightness by chroma; ≈CMYK keeps HSB's and says it is an estimate) with the third number on the
    bar under it, then the model's numbers.
  - **Wheel:** the hue ring with an HSB or HSL area inside it (the other models keep HSB's), then the numbers.
  - **Sliders:** one gradient track per number of the model, each with a field.
  - **OKLCH:** a plane (**L×C**, **C×H** or **H×L**) with the sRGB edge (solid) and the Display P3 edge (dashed),
    then L, C and H strips. Where sRGB has no colour a strip is clear. A drag on C within 4 px of the sRGB edge lands
    on it (hold **Alt** to go past). **Max** jumps to the most chroma sRGB has here.
- **Numbers:** type a number or a sum (`50+10`) and press Enter; Up and Down step it (Shift ×10); Esc puts it back.
  A hue wraps round.
- **Hold value** keeps the colour's value (the Rec. 709 luma of the sRGB it shows, the grey a greyscale view would
  show) while you move hue, saturation or chroma. The area or plane shows the iso-value line, and the C×H plane is
  drawn at the held value. The **Value** field (0-100) is always there: type a number and the colour takes that
  value at the same hue and chroma. **Hold hue** keeps the hue while you drag. **Match** sets this colour's value to
  Krita's background colour's or a recent colour's.
- **Colour field:** type any colour (hex, `rgb()`, `hsl()`, `oklch()`, `color(display-p3 ...)`, a name, a
  labelled hex, a list: the first colour wins) and press Enter. It shows the hex when idle, and says when it can't
  read what you typed. **Copy** copies the colour to the clipboard in the format on the button; the arrow picks
  another (Hex, RGB, HSL, OKLCH, OKLab, Display P3, Linear RGB, After Effects) and remembers it.
- **Swatches:** the wide one is the colour Krita has; the small one is the colour before your last edit or outside
  pick (click to go back, click again to swap). **Tints** are the same hue at nine lightnesses (click one to set the
  colour). **Recent** are the last twelve colours set here or picked in Krita.
- Colours picked in Krita (the sampler, the palette, the X key) show up everywhere and are never written back.
- Outside sRGB (OKLCH only): the colour is shown clipped, and kept until you change it. **Use sRGB colour** makes the
  clipped colour the colour.

## Colour tools

The tabs under the swatches open one tool at a time; click the open tab to close it. A click on any swatch makes it
Krita's colour. A row stays where it is while you pick from it, and starts again from the next colour that comes from
somewhere else. No tool touches the document.

- **Ramp:** light to shadow steps of the current colour for a material (**Cloth**, **Skin**, **Metal** and others) under
  a light, with the grey of each step under it. **Base** follows the current colour or is pinned to one. **Curves** drags
  the lightness, chroma or hue of a step. **Same value** shows ramps of other hues with the same grey. **Push**, **Hue
  shift** and **Saturation** bend the whole ramp. Right-click a step to use it as the base, overwrite it or reset it.
- **Mix:** a gradient between two colours. Drag along it to pick, drag the diamond to move the middle. **Mode** sets how
  it mixes, paint included. **Paint recipe** lists the paints that come closest to the current colour, from the paints
  you have switched on.
- **Harmony:** complement, analogous, triad, split and tetrad.
- **Light:** the ramp's colour as a lit ball, with the colour of every light zone. Set the light, its strengths, its
  angle, the rim light and the ground colour. The light is the same one Ramp uses.
- **Layers:** the shadow, light, rim and mood layers that shade all of the palette's flats at once: colour, blending mode
  and opacity, to set up by hand. Click a flat to leave it out, make it a background or make it matter most. **Copy**
  copies the layers as text.
- **Palette:** ramps and loose colours, in as many palettes as you like. **Open** reads `.kpl`, `.ase`, `.aco`, `.gpl`,
  `.swatches`, `.hex`, `.json`, `.css`, `.txt`, and pictures (their main colours). **Save as** writes `.kpl`, `.ase`,
  `.aco`, `.gpl`, `.swatches`, hex, CSS, Tailwind, JSON, design tokens and an SVG sheet. A `.kpl` is offered Krita's own
  palettes folder: saved there, it is in Krita's Palette docker from the next start.
- **Check:** the palette, or the ramp while the palette is empty, in greyscale and as four kinds of colour vision see it,
  with the two colours that come closest.
- **Vary:** other colour schemes, or other lights, for what you have. **More like this** goes on from the chosen one,
  **Subjects** says what is in the picture, **Locks** keeps a ramp as it is, **Use** makes a palette of it.

### Keys

Two actions are in *Settings > Configure Krita > Keyboard Shortcuts*, under **OK Picker: Hold value** and
**OK Picker: Hold hue**. They have no key by default: bind your own. They toggle the same holds as the buttons.

With an area, ring or plane focused the arrow keys move it (Shift ×10).

### Saved between sessions

Style, model, plane, both holds, the Copy format, the recent colours, the open tool, every tool's settings and the palettes.

## Limits

- The colour Krita holds is 16-bit sRGB: within about 2e-5 of what the docker holds.
- On a 150-200% display scale the areas may look soft: they are drawn from a small grid and scaled up smoothly.
- There is no greyscale view (Value is a number and a hold).

## Tests

```
python -m unittest discover -s tests
node tests/make_fixtures.mjs     # only to regenerate the fixtures and ok_picker/namelist.py from Design Tools
python tests/bench.py            # timings of the grids and the hold moves
```

The maths (`okcolor`, `fast`, `value`, `models`, `hold`, `planes`, `areas`, `parse`, `formats`, `arith`, `tints`) is a
port of Design Tools' colour picker and is checked against Design Tools itself (and culori) on a few thousand cases per
function: numbers to 1e-9, hexes, pixels and text byte for byte. The colour tools' maths (`ramp`, `harmony`, `kelvin`,
`scene`, `zones`, `km`, `mix`, `paintrecipe`, `layers`, `generate`, `variations`, `checks`, `names`, `palread`,
`palwrite`, `extract`) is a port too, checked the same way against `tests/fixtures_tools.json`. The docker's logic that
needs no Qt (`session`, `channels`, `layout`, `artcache`) is unit-tested here, and so is what the tools keep
(`toolstate`). `test_tools_ui.py` drives the docker and its tools with a stand-in for Krita; it needs PyQt6 or PyQt5
and is skipped without one. The Krita calls (`kritaio.py`) only run inside Krita.

Slow work (the layers, the paint recipes, the schemes, the colours of a picture) runs in slices of a few milliseconds
between Krita's own events (`toolkit.Jobs`), so nothing waits for it.

Known differences, all float noise: the hue of a colour with next to no chroma, a dark primary's HSB hue that can read 360
for 0, and now and then one more digit in a copied `hsl()`. Of the `color()` profiles only `srgb`, `srgb-linear` and
`display-p3` are read.

`tests/krita/` runs the real Krita 5.3.4 on a private desktop and drives the real docker; see its README.
`TEST.md` lists the few things that still need a person at the screen.
