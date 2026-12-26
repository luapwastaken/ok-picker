# OK Picker for Clip Studio Paint on Windows

A colour picker that lives inside Clip Studio Paint's palette column.

- **It docks.** Drop it on one of Clip Studio's palettes and it takes that palette's place. It follows when you resize the column, and goes away when you collapse it.
- **It isn't another window to switch to.** It never shows in Alt+Tab or the taskbar, minimises and closes with Clip Studio, and leaves the keyboard to the canvas, so your shortcuts keep working.
- **It matches your theme.** Colours and title height are taken from the Clip Studio you're running.

## Install

1. Download `OK-Picker-Clip-Studio-Windows.zip` from the [newest release](https://github.com/luapwastaken/ok-picker/releases) and unpack it somewhere it can stay.
2. Start `OK Picker.exe`. It isn't signed, so Windows may warn you: choose More info, then Run anyway.
3. Open Clip Studio Paint. OK Picker appears over the canvas.
4. Connect it once: in Clip Studio choose **File > Connect to smartphone**, or click the phone icon in the command bar. OK Picker reads the QR code from that window and connects by itself.
5. Drag OK Picker by its title onto a palette, for example Color Wheel, and let go.

To have it open together with Clip Studio every time, turn on **≡ > Open with Clip Studio**.

You need Windows 10 or 11 (64-bit) and a Clip Studio Paint version with Connect to smartphone.

Coming from version 1: replace the folder with the new one. Your layout, recent colours and kept colours carry over.

## Using it

| | |
| --- | --- |
| Dock | Drag the title onto a palette. The palette it will cover lights up. |
| Undock | Drag the title away. The palette underneath is still there. |
| Resize when docked | Resize the palette in Clip Studio, as always. |
| Tools | Click a tab to open it, again to close it. |
| Eyedropper | Uses Clip Studio's own: click the button, then click the canvas. |
| Value | The grey of the colour (Rec. 709). Type one, or take another colour's with **Match**. |
| Locks | The one beside Value holds the value while you change the colour, the one on **Hue** holds the hue. |
| Half circle in the title | Shows the picker in grey, to judge values. |
| ≡ > Panel parts… | Choose what the panel shows and in what order. Docked, full and compact each remember their own. |
| × | Hides it. Click its icon next to the clock to bring it back. |

To get a palette into Clip Studio, save it as `.aco`, then use **Import color set** in the Color Set palette.

## Good to know

- Only one companion can be connected to Clip Studio at a time. The phone app and OK Picker can't be connected together.
- Clicking the phone icon while OK Picker is connected ends the pairing. It pairs again from the QR code that opens.
- Collapsing the column or hiding all palettes hides a docked OK Picker too.
- To remove it: turn off Open with Clip Studio, quit it from its icon next to the clock, then delete its folder and `%LOCALAPPDATA%\OK Picker`.

## How it works

Clip Studio Paint has no plug-in interface for palettes, so nothing is installed into it or changed in it.

- **Colours** go through Companion Mode, the connection Clip Studio offers its phone app, over this computer only ([docs/PROTOCOL.md](../docs/PROTOCOL.md)).
- **The window** is owned by Clip Studio's, which is how Windows keeps it with Clip Studio.
- **Docking** looks at Clip Studio's own window to find where its palettes are: each one starts with a ≡ mark on a title strip. Only Clip Studio's windows are read, never the rest of the screen, and nothing is stored or sent.

A Clip Studio update can change any of this. If something stops working, please open an issue with your Clip Studio version.

`"OK Picker.exe" --check | cat` runs its self-check. With `OKPICKER_DATA` set to an empty folder it also checks how the settings are saved. Add a PNG of Clip Studio's window to list the palettes it finds.
