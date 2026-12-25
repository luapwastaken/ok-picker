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

1. Download `OK-Picker-Krita.zip` from the [newest release](https://github.com/luapwastaken/ok-picker/releases) and
   choose it in *Tools > Scripts > Import Python Plugin from File*. Or unpack it into `%APPDATA%\krita\pykrita`.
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
  labelled hex, a list: the first colour wins) and press Enter; Esc puts the hex back. It shows the hex when idle, and
  says when it can't read what you typed. **Copy** copies the colour to the clipboard in the format on the button; the arrow picks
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

**⋯** after the tabs opens **Parts**: each part of the picker on or off, each tool **Off**, a **Tab** or **Pinned** (always
open, among the picker's parts), and their order, dragged by the dots or moved with Up and Down. **Full**, **Compact** and
**Minimal** are starting points; **Undo** gives back the parts you had. **Sliders** adds the model's sliders under the
Square and the Wheel.

- **Ramp:** light to shadow steps of the current colour for a material (**Cloth**, **Skin**, **Metal** and others) under
  a light, with the grey of each step under it. **Base** follows the current colour or is pinned to one. **Curves** drags
  the lightness, chroma or hue of a step. **Same value** shows ramps of other hues with the same grey. **Push**, **Hue
  shift** and **Saturation** bend the whole ramp. Right-click a step to use it as the base, overwrite it or reset it.
- **Mix:** a gradient from the current colour to Krita's background colour. Click an end to set it to another one, a recent
  colour for instance, or to let it follow again. Drag along the gradient to pick, drag the diamond to move the middle.
  **Mode** sets how it mixes, paint included. **Paint recipe** lists the paints that come closest to the current colour, from the paints
  you have switched on.
- **Harmony:** complement, analogous, triad, split and tetrad.
- **Light:** the ramp's colour under a light, the same one Ramp uses. **Zones** is a lit ball with the colour of every light
  zone: set the light, its strengths, its angle, the rim light and the ground colour. **Object** is the whole ramp on a
  sphere, a cube or cloth (**Curtain**, **Drape**, **Crumple**), in the material's own finish or **Satin**, **Silk**,
  **Linen** or **Gold**, smooth or banded; **Surface** has the finish's numbers. Click either picture to take a colour.
- **Layers:** the shadow, light, rim and mood layers that shade all of the palette's flats at once: colour, blending mode
  and opacity, to set up by hand. A still life shows the flats under them, with each flat's own ramp, or plain. Click a
  flat to leave it out, make it a background or make it matter most. **Copy** copies the layers as text.
- **Palette:** ramps and loose colours, in as many palettes as you like. **Open** reads `.kpl`, `.ase`, `.aco`, `.gpl`,
  `.swatches`, `.hex`, colours in a text, CSS or JSON file, and pictures (their main colours; **⋯** sets how many).
  **Save as** writes `.kpl`, `.ase`, `.aco`, `.gpl`, `.swatches` and `.hex`. A `.kpl` is offered Krita's own palettes
  folder: saved there, it is in Krita's Palette docker from the next start. **Suggest** makes colours that go with the
  palette, or with the current colour. **Surround** puts the palette on 18% grey or on its own darkest colour. The menus
  of a row and of a loose colour rename, copy, move and remove.
- **Check:** the palette, or the ramp while the palette is empty. **Vision** shows it in greyscale and as four kinds of
  colour vision see it, with the colours that come too close; **Fix** moves their values apart, **Ignore** leaves a grey
  pair alone, and **Min ΔE** and **Min value** say how close is too close. **Print** gives the current colour as ≈CMYK,
  whether sRGB and P3 have it, and the nearest Riso ink; **Map into sRGB** brings in the palette's colours outside it.
- **Vary:** your colour and five variations of it, or your colour in other lights. With ramps in the open palette it can
  vary the whole palette instead, and **Locks** keeps a ramp as it is. A click on a colour in a card paints with it and
  chooses the card. **More like this** goes on from the chosen one, **Subjects** says what is in the picture,
  **Save as palette** keeps it.

### Keys

Two actions are in *Settings > Configure Krita > Keyboard Shortcuts*, under **OK Picker: Hold value** and
**OK Picker: Hold hue**. They have no key by default: bind your own. They toggle the same holds as the buttons.

With an area, ring or plane focused the arrow keys move it (Shift ×10).

### Saved between sessions

Style, model, plane, both holds, the Copy format, the recent colours, the open tool, every tool's settings, the palettes, and the
parts with their order. Settings from an older version stay as they were, with every tool on a tab.

## Limits

- The colour Krita holds is 16-bit sRGB: within about 2e-5 of what the docker holds.
- On a 150-200% display scale the areas may look soft: they are drawn from a small grid and scaled up smoothly.
- There is no greyscale view (Value is a number and a hold).

## Tests

```
python -m unittest discover -s tests
node tests/make_fixtures.mjs     # only to regenerate the fixtures, ok_picker/namelist.py and inklist.py
python tests/bench.py            # timings of the grids, the hold moves and the tools
```

The maths (`okcolor`, `fast`, `value`, `models`, `hold`, `planes`, `areas`, `parse`, `css_syntax`, `css_colour`, `paste`, `delta_e`, `formats`, `arith`, `tints`) is a
port of Design Tools' colour picker and is checked against Design Tools itself (and culori) on a few thousand cases per
function: numbers to 1e-9, hexes, pixels and text byte for byte. The colour tools' maths (`ramp`, `harmony`, `kelvin`,
`scene`, `zones`, `km`, `mix`, `paintrecipe`, `layers`, `generate`, `variations`, `checks`, `names`, `palread`,
`palwrite`, `extract`, `adjust`, `finish`, `lit`, `still`) is a port too, checked the same way against `tests/fixtures_tools.json`. The docker's logic that
needs no Qt (`session`, `channels`, `layout`, `artcache`) is unit-tested here, and so is what the tools keep
(`toolstate`). `test_tools_ui.py` and `test_hand.py` (clicks, keys and drags) work the docker and its tools with a stand-in
for Krita; they need PyQt6 or PyQt5 and are skipped without one. The Krita calls (`kritaio.py`) only run inside Krita.

Slow work (the layers, the paint recipes, the schemes, the checks, the colours of a picture, the lit object) runs in slices
of a few milliseconds between Krita's own events (`toolkit.Jobs`), so nothing waits for it. While its light turns the
object is drawn small and scaled up, and in full once the slider rests. The still life's shapes are drawn once; a new colour
only changes the few hundred different pixels it has.

Known differences, all float noise: the hue of a colour with next to no chroma, a dark primary's HSB hue that can read 360
for 0, and now and then one more digit in a copied `hsl()`. Of the `color()` profiles only `srgb`, `srgb-linear` and
`display-p3` are read.

`tests/krita/` runs the real Krita 5.3.4 on a private desktop and drives the real docker; see its README.
`TEST.md` lists the few things that still need a person at the screen.
