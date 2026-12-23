"""Builds dist/: ok_picker.zip for Tools > Scripts > Import Python Plugin from File, and a short README.

Krita's importer needs the folder itself as an entry in the zip, which Compress-Archive does not
write, and the zip must not carry __pycache__.
"""

import zipfile
from pathlib import Path

README = """OK Picker - a colour picker docker for Krita (5.3.3 or later)

Install
1. Krita: Tools > Scripts > Import Python Plugin from File, pick ok_picker.zip.
2. Restart Krita, then tick OK Picker in Settings > Configure Krita > Python Plugin Manager.
3. Restart Krita again and open Settings > Dockers > OK Picker.

Use
- Square, Wheel, Sliders or OKLCH at the top; the model (HSB, HSL, RGB, OKLCH) changes the square.
- Hold value keeps the colour's grey value while you change its hue. Hold hue keeps the hue.
- Type any colour (hex, rgb(), oklch() ...) in the colour field. Copy gives other formats.
- The tabs under the swatches open the colour tools: Ramp, Mix, Harmony, Light, Layers, Palette, Check, Vary.
- Shortcuts: bind "OK Picker: Hold value" and "OK Picker: Hold hue" in
  Settings > Configure Krita > Keyboard Shortcuts.
"""

root = Path(__file__).resolve().parent
dist = root / "dist"
dist.mkdir(exist_ok=True)
out = dist / "ok_picker.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(root / "ok_picker.desktop", "ok_picker.desktop")
    z.write(root / "ok_picker", "ok_picker/")
    for f in sorted((root / "ok_picker").glob("*.py")):
        z.write(f, f"ok_picker/{f.name}")
(dist / "README.txt").write_text(README, encoding="utf-8", newline="\r\n")
print(out)
