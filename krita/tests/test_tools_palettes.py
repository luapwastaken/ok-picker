"""Palette files in and out, and pasted text, against Design Tools' own (fixtures_tools.json)."""

import base64
import io
import json
import unittest
import zipfile

import fx
from ok_picker import palread, palwrite, parse
from test_tools_math import T, Same, tup


def unzip(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n).decode() for n in z.namelist()}


class Palettes(Same):
    def test_writers(self):
        for case in T["writers"]:
            swatches = [palwrite.Swatch(n, tup(o), *more) for n, o, *more in case["swatches"]]
            for ext, _, write in palwrite.FORMATS:
                data = write(case["name"], swatches)
                with self.subTest(name=case["name"], ext=ext):
                    if ext in ("ase", "aco"):
                        self.assertEqual(data, base64.b64decode(case[ext]))
                    elif ext == "kpl":
                        self.assertEqual(unzip(data), case["kpl"])
                    elif ext == "swatches":
                        self.assertIsNone(fx.differ(json.loads(unzip(data)["Swatches.json"]), case["swatches_zip"]))
                    elif ext == "hex":
                        self.assertEqual(
                            data.decode().split(), [palwrite.okcolor.to_hex(s.oklch)[1:] for s in swatches]
                        )
                    else:
                        self.assertEqual(data.decode(), case[ext])

    def test_kpl_as_krita_wants_it(self):
        data = palwrite.kpl("P", [palwrite.Swatch("A", (0.5, 0.1, 20))])
        # Krita looks for the type in the raw bytes: first entry, not compressed
        self.assertEqual(data[30:38], b"mimetype")
        self.assertEqual(data[38:65], b"application/x-krita-palette")

    def test_a_kpl_opens_in_the_order_it_was_saved_in(self):
        def ramp(name):
            return [palwrite.Swatch(f"{name} {i}", (0.4 + i / 10, 0.1, 20), name, i) for i in range(3)]

        def loose(name):
            return [palwrite.Swatch(name, (0.3, 0.05, 200))]

        for parts in (
            [ramp("A"), ramp("B"), loose("last")],
            [ramp("A"), loose("middle"), ramp("B")],
            [loose("first"), ramp("A"), ramp("B")],
        ):
            swatches = [s for part in parts for s in part]
            _, found = palread.read("kpl", palwrite.kpl("P", swatches), "File")
            with self.subTest(parts=[part[0].name for part in parts]):
                self.assertEqual([n.split(" / ")[-1] for n, _ in found], [s.name for s in swatches])

    def test_readers(self):
        def cases():
            for ext, data, name, want in T["readers"]:
                try:
                    got_name, got = palread.read(ext, base64.b64decode(data), "File")
                except ValueError as e:
                    got_name, got = None, str(e)
                yield (ext, data[:40]), [got_name, got], [name, want]

        self.every(cases())

    def test_junk_never_raises_anything_else(self):
        good = {
            ext: base64.b64decode(next(d for e, d, n, _ in T["readers"] if e == ext and n))
            for ext in palread.EXTENSIONS
        }
        for ext, data in good.items():
            for cut in range(0, len(data), max(1, len(data) // 60)):
                for bad in (data[:cut], data[:cut] + b"\xff\x00\xff" + data[cut + 3 :]):
                    try:
                        palread.read(ext, bad, "x")
                    except ValueError:
                        pass

    def test_paste(self):
        def cases():
            for c in T["paste"]:
                got = parse.parse_colours(c["text"])
                yield c["text"][:60], got._asdict(), {k: c[k] for k in got._fields}

        self.every(cases())


if __name__ == "__main__":
    unittest.main()
