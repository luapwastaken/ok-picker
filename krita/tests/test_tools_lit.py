"""The lit object and the still life against Design Tools' own pictures (fixtures_tools.json)."""

import base64
import unittest
import zlib

from ok_picker import finish, layers, lit, lit_shapes, ramp, still
from ok_picker.space import finish as run
from test_tools_math import T, Same, ramp_of


class Lit(Same):
    def test_finish(self):
        self.every(((m, finish.finish_of(m)._asdict(), want) for m, want in T["finish"]), 0)
        self.every(((p[0], tuple(p), want) for p, want in zip(finish.PRESETS, T["finishPresets"])), 0)
        self.assertEqual(
            [finish.preset_of("cloth", s) for s in ({}, finish.PRESETS[0][3], {"gloss": 0.2}, finish.PRESETS[3][3])],
            ["own", "satin", "custom", "custom"],
        )
        self.assertEqual(finish.preset_of("metal", finish.PRESETS[3][3]), "gold")

    def test_pictures(self):
        for shape, fold, size, spec, surface, banded, az, el, packed in T["lit"]:
            r = ramp_of(spec)
            fin = finish.finish_of(r["material"], surface)
            sf = run(lit_shapes.surface_steps(shape, size, fold))
            got = run(
                lit.paint_steps(
                    run(lit.light_steps(sf, fin, az, el)),
                    [s.oklch for s in ramp.steps_of(r)],
                    r["material"],
                    r["light"],
                    fin,
                    banded,
                )
            )
            want = zlib.decompress(base64.b64decode(packed))
            with self.subTest(shape=shape, fold=fold, az=az, el=el, material=r["material"]):
                self.assertEqual(len(got), len(want))
                off = [i for i, (a, b) in enumerate(zip(got, want)) if abs(a - b) > (1 if got[i | 3] else 255)]
                self.assertEqual(
                    len(off), 0, [(i // 4 % size, i // 4 // size, i % 4, got[i], want[i]) for i in off[:6]]
                )


class Still(Same):
    def test_parts(self):
        self.every(((rs, still.default_parts([tuple(r) for r in rs]), want) for rs, want in T["parts"]), 0)
        self.every((s, layers.targets_of(ramp_of(s), [])[2], want) for s, want in T["rims"])

    def test_paint(self):
        def cases():
            for c in T["still"]:
                rows = [layers.Row(k, k, mode, h, pct, on, "", "", None) for k, mode, h, pct, on in c["rows"]]
                yield (
                    "layers",
                    still.paint_layers(c["cells"], c["flats"], rows, c["cast"], c["second"], c["space"]),
                    c["layers"],
                )
                yield "ramps", still.paint_targets(c["cells"], c["flats"], c["targets"]), c["ramps"]

        self.every(cases(), 0)


if __name__ == "__main__":
    unittest.main()
