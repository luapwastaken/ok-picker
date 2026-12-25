# OK Picker for Photoshop

The OK Picker panel, docked with Photoshop's own panels, on Windows and Mac. It follows Photoshop's four colour themes.

## Install

1. Download `OK-Picker-Photoshop.ccx` from the [newest release](https://github.com/luapwastaken/ok-picker/releases).
2. Double-click it. Creative Cloud says that the plugin isn't verified by Adobe: choose **Install locally**.
3. In Photoshop, open it from **Plugins > OK Picker**, then drag it to where you want it.

You need Photoshop 2025 (26.0) or later. Tested in Photoshop 2027 (28.0) on Windows, not yet on a Mac.

## Using it

| | |
| --- | --- |
| Colour | Sets the foreground colour. A colour picked anywhere in Photoshop shows up in the panel. |
| Eyedropper | Uses Photoshop's own: click the button, then click the canvas. The tool you had comes back. |
| Tools | Click a tab to open it, again to close it. |
| Value | The grey of the colour (Rec. 709). Type one, or take another colour's with **Match**. |
| Locks | The one beside Value holds the value while you change the colour, the one on **Hue** holds the hue. |
| Half circle in the title | Shows the picker in grey, to judge values. |
| ≡ > Panel parts… | Choose what the panel shows and in what order. |

To get a palette into the Swatches panel, save it as `.aco` or `.ase`, then choose **Import Swatches…** in that panel's menu.

## Good to know

- Colours are sRGB numbers. In a document with another RGB profile, such as Adobe RGB, the same numbers look different.
- While a dialog is open Photoshop takes no colours. The last one you picked is sent when it closes.
- Settings and palettes are kept by the plugin. Removing it removes them too, so save the palettes you want to keep.

## Build

From the top folder: `npm install`, `npm run build`, `node photoshop/pack.mjs`. That makes `photoshop/dist/ok_picker.ccx`, and the same files unpacked in `photoshop/dist/plugin`, which Adobe's UXP Developer Tool can load.

`node panel/check/photoshop.mjs` runs the packed plugin against a stand-in for Photoshop.
