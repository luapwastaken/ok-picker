# Manual test list: OK Picker in Krita

`tests/krita/` already checks the colour round trip (8-bit, 16-bit, float, CMYK, grey and wide-gamut documents), every
style and model, drags on the areas, the ring, the tracks and the planes, Hold value across hue sweeps, Hold hue, Match,
the colour field, the number fields, outside colour changes, document switching, the two actions, saved settings across a
restart, the layout at several widths and screenshots in the dark and the light theme, all in the real Krita 5.3.4. It also
works every control, menu and tool with a hand of its own (posted window messages: clicks, drags, the wheel, the keyboard).
These are the things only a person at the screen can check. Krita 5.3.4 unless a step says otherwise.

Run `python pack.py` first for the zip.

1. **Install from the zip.** *Tools > Scripts > Import Python Plugin from File*, pick `dist/ok_picker.zip`, restart Krita.
   Tick **OK Picker** in *Settings > Configure Krita > Python Plugin Manager*, restart again, then turn it on in
   *Settings > Dockers > OK Picker*.
   Expect: the docker opens with Square, Wheel, Sliders and OKLCH buttons, a Model menu, an area with a hue bar, three number
   fields, the hold row, a colour field, the swatches and the Tints and Recent rows.
2. **Pen.** Drag in the area, on the Wheel's ring and in an OKLCH plane with a pen.
   Expect: the marker follows the pen tip and the swatch changes as you drag; no lag between the pen and the marker.
3. **Eyedropper and brush.** Paint two colours. Pick each with the colour sampler (or Ctrl + click), and hold Alt and drag
   with the sampler across both.
   Expect: the fields, the marker and the colour field follow every pick, the picks land in Recent, and the previous
   swatch is the colour before. Then turn **Hold value** on, drag around the area and paint a stroke.
   Expect: the stroke is the swatch colour, and its grey (value) looks the same wherever you dragged.
4. **Shortcuts.** *Settings > Configure Krita > Keyboard Shortcuts*, search "OK Picker", bind keys to **Hold value** and
   **Hold hue**, then press them with the canvas focused.
   Expect: the buttons in the docker check and uncheck with the key, and the iso-value line appears and goes.
5. **Light theme.** *Settings > Configure Krita > General > Color Theme*: pick a light theme and restart.
   Expect: the marker rings, the gamut edges and the iso-value line stay visible on every area and plane, the checked
   style, model, plane and hold buttons are clearly different from the unchecked ones, and no text is cut off. (The harness
   takes screenshots in Krita bright; this is the look by eye on your own theme and font size.)
6. **Previous colour.** Drag the area, then click the small swatch.
   Expect: the colour from before the drag comes back; click again and you are back where you were.
7. **Copy as.** Choose each format from the arrow beside **Copy**, then paste somewhere (a text box, Design Tools).
   Expect: the text matches the format, pastes back into the colour field as the same colour, and the button now names the
   last format. (The harness has a stand-in for the clipboard.)
8. **Display scale.** Set Windows display scaling to 150% or 200% and restart Krita.
   Expect: everything is readable and the areas work. A slightly soft area is known and fine.
9. **Resizing.** Float the docker and drag it from as narrow as it goes to 600 px, then dock it on the left and the right.
   Expect: the areas grow and shrink with it, nothing is cut off, and no horizontal scrollbar appears.
10. **Krita 6.** On a Krita 6 build (Qt6), install the plugin and repeat step 1. This has never been tried.
    Expect: the docker loads and steps 2 and 3 work.
11. **Palette files.** In the **Palette** tool add a ramp, then *Save as > Krita (.kpl)* in the folder it offers. Restart Krita.
    Expect: Krita's own Palette docker lists it. Then **Open** the same file, a picture and an `.ase` file.
    Expect: each opens as a palette of its own. (The harness saves and opens every format through Qt's file dialog, not
    Windows' own.)
12. **Parts.** Press **⋯** after the tabs and drag a tool by its dots above the picker's parts, set it to **Pinned**, press
    **Done**, and restart Krita.
    Expect: the row follows the pointer, and the tool is open in its new place, also after the restart.
13. **Menus.** Open the menus of the colour tools and right-click a ramp step and a loose colour, on each of your screens.
    Expect: each opens at its button, whole on that screen, and closes on a click elsewhere. (The harness has one screen.)
