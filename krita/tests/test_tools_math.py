"""The colour tools' maths against Design Tools' own results (fixtures_tools.json, written by make_fixtures.mjs)."""

import base64
import json
import subprocess
import sys
import unittest
import zlib

import fx
from ok_picker import (
    checks,
    extract,
    generate,
    harmony,
    kelvin,
    km,
    layers,
    mix,
    names,
    paintrecipe,
    ramp,
    scene,
    space,
    variations,
    zones,
)

T = json.loads((fx.HERE / "fixtures_tools.json").read_text(encoding="utf-8"))
TOL = 1e-6


def tup(o):
    return None if o is None else tuple(o)


class Same(unittest.TestCase):
    def every(self, cases, tol=TOL):
        """`cases` yields (label, got, want)."""
        misses = fx.Misses()
        for case, got, want in cases:
            misses.check(case, got, want, tol)
        self.assertGreater(misses.total, 0)
        self.assertEqual(misses.n, 0, misses.report())


def ramp_of(s):
    return {**s, "base": tup(s["base"]), "light": tup(s["light"]), "shadow": tup(s["shadow"]), "edits": {}}


class Maths(Same):
    def test_no_qt(self):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from ok_picker import "
            + ", ".join(
                m.__name__.split(".")[-1]
                for m in (
                    checks,
                    extract,
                    generate,
                    harmony,
                    kelvin,
                    km,
                    layers,
                    mix,
                    names,
                    paintrecipe,
                    ramp,
                    scene,
                    variations,
                    zones,
                )
            )
            + ", adjust, finish, lit, palread, palwrite, parse, still, toolstate; "
            "assert not [m for m in sys.modules if m.startswith(('PyQt', 'krita'))]"
        )
        subprocess.run([sys.executable, "-c", code, str(fx.HERE.parent)], check=True)

    def test_random(self):
        def cases():
            for seed, want in T["random"]:
                f = space.random(seed)
                yield seed, [f() for _ in want], want

        self.every(cases(), 0)

    def test_ramp(self):
        self.every((s, ramp.generate_ramp(ramp_of(s), quiet), want) for s, quiet, want in T["ramp"])

    def test_ramp_edits(self):
        r = ramp.make_ramp((0.6, 0.12, 40))
        r["edits"] = {"1": (0.3, 0.05, 200)}
        steps = ramp.steps_of(r)
        self.assertEqual([s.step for s in steps if s.edited], [1])
        self.assertEqual(steps[3].oklch, (0.3, 0.05, 200))

    def test_harmony(self):
        self.every((o, {k: harmony.harmony(tup(o), k) for k in want}, want) for o, want in T["harmony"])
        self.assertEqual({k for k, _, _ in harmony.KINDS}, set(T["harmony"][0][1]))

    def test_kelvin(self):
        self.every((k, kelvin.kelvin_to_colour(k, l), want) for k, l, want in T["kelvin"])
        self.every((o, kelvin.colour_to_kelvin(tup(o)), want) for o, want in T["toKelvin"])

    def test_scene(self):
        self.every(
            [
                ("lights", [tuple(x) for x in scene.LIGHTS], T["lights"]),
                ("subjects", [tuple(x) for x in scene.SUBJECTS], T["subjects"]),
            ],
            0,
        )
        makers = {s.id: s for s in scene.SETS}
        self.every((sid, [makers[sid].label, makers[sid].make(h)], [label, want]) for sid, label, h, want in T["sets"])
        for x in scene.LIGHTS:
            self.assertIs(scene.preset_of(x.light, x.shadow), x)
        self.assertIsNone(scene.preset_of((0.5, 0.2, 10), (0.2, 0.1, 10)))

    def test_zones(self):
        self.every(
            (c[:7], zones.zones_of(tup(c[0]), c[1], tup(c[2]), tup(c[3]), c[4], tup(c[5]), tup(c[6])), c[7])
            for c in T["zones"]
        )

    def test_ball(self):
        for a, e, sharp, packed in T["ball"]:
            want = zlib.decompress(base64.b64decode(packed))
            got = zones.zone_map(a, e, sharp, 280)
            self.assertEqual(len(got.px), len(want))
            # Design Tools samples a drawn ball, here it is worked out: only pixels on an edge may differ
            off = [i for i, (x, y) in enumerate(zip(got.px, want)) if x != y]
            self.assertLess(len(off), 60, (a, e, sharp))
            for i in off:
                near = {
                    want[j]
                    for dy in (-2, -1, 0, 1, 2)
                    for dx in (-2, -1, 0, 1, 2)
                    for j in [i + dy * 280 + dx]
                    if 0 <= j < len(want)
                }
                self.assertGreater(len(near), 1)

    def test_ball_picture(self):
        m = zones.zone_map(-45, 45, 1)
        self.assertEqual((len(m.index), max(m.index) < len(m.mixes) <= 256), (zones.BALL**2, True))
        z = zones.zones_of((0.6, 0.12, 40), "cloth", *ramp.DAYLIGHT.values())
        colours = m.palette(z)
        self.assertEqual(colours[m.index[0]], space.rgb_of(zones.backdrop()))

    def test_mix(self):
        # in OKLab: two greys mixed as paint have no hue but rounding noise
        def lab(colours):
            return [space.to_oklab(o) for o in colours]

        self.every(
            ((a, b, path, m), lab(mix.mixer(tup(a), tup(b), path, m)(t) for t in (0, 0.13, 0.5, 0.8, 1)), lab(want))
            for a, b, path, m, want in T["mix"]
        )

    def test_paint_recipes(self):
        self.every([("pigments", [tuple(p) for p in km.PIGMENTS], T["pigments"])])

        def cases():
            for target, owned, most, want in T["paint"]:
                got = paintrecipe.recipes(tup(target), [p for p in km.PIGMENTS if p.id in owned], most)
                yield (target, owned, most), [[[[p.id, n] for p, n in r.parts], r.result, r.delta_e] for r in got], want

        self.every(cases())

    def test_layers(self):
        def cases():
            for c in T["layers"]:
                flats = [
                    layers.Flat(i, n, h, m, tup(s), tup(l), star, back) for i, n, h, m, s, l, star, back in c["flats"]
                ]
                for f, s in zip(flats, c["specs"]):
                    r = ramp_of(s)
                    yield f, layers.targets_of(r, ramp.steps_of(r))[:2], (f.shadow, f.light)
                r = layers.solve_recipe(flats, c["space"], c["lightMode"])
                on = set(c["on"])
                rows = layers.rows_of(r, flats, c["light"], c["shadow"], 35, 15, on)
                yield flats, [tuple(x) for x in rows], c["rows"]
                yield flats, r.clip, c["clip"]
                yield flats, [(f.id, zone, kind) for f, zone, kind in layers.muddy(flats, r, on)], c["muddy"]
                yield flats, layers.recipe_text(rows, c["space"]), c["text"]

        self.every(cases())

    def test_generate(self):
        self.every(
            ((seed, n, style), generate.generate(seed, n, style, hues), want)
            for seed, n, style, hues, want in T["generate"]
        )
        self.every(
            ((seed, n, style), generate.generate(seed, n, style, hues, [tup(o) for o in taken]), want)
            for seed, style, taken, n, hues, want in T["suggest"]
        )

    def test_variations(self):
        def shape(cells):
            return [[c.label, [[b.name, b.base, b.material] for b in c.bases], *c.light] for c in cells]

        def cases():
            for c in T["vary"]:
                now = [variations.Base(n, tup(o), m, locked) for n, o, m, locked in c["current"]]
                light, seed, (p, q) = tuple(map(tup, c["light"])), c["seed"], c["pick"]
                colours, lights = (
                    variations.colour_cells(seed, now, light, c["subjects"]),
                    variations.light_cells(seed, now),
                )
                yield seed, variations.next_seed(seed), c["next"]
                yield seed, shape(colours), c["colours"]
                yield seed, shape(lights), c["lights"]
                yield seed, shape(variations.relatives(colours[p], c["depth"], seed + 1)), c["nearColours"]
                yield seed, shape(variations.relatives(lights[q], c["depth"], seed + 1)), c["nearLights"]

        def from_yours():
            for c in T["yours"]:
                bases = [variations.Base(n, tup(o), m, locked) for n, o, m, locked in c["bases"]]
                cells = variations.yours(bases, tuple(map(tup, c["light"])), c["seed"])
                yield c["bases"], shape(cells), c["cells"]
                yield c["bases"], shape(variations.variations_of(cells[-1], 2, c["seed"] + 1)), c["closer"]

        self.every(cases())
        self.every(from_yours())
        self.every((o, variations.ramp_alternatives({"base": tup(o)}), want) for o, want in T["alternatives"])

    def test_checks(self):
        self.every(
            (
                c,
                [checks.value_collisions(c), {k: space.finish(checks.closest_steps(c, k)) for k in close}],
                [same, close],
            )
            for c, same, close in T["checks"]
        )
        self.assertIsNone(space.finish(checks.closest_steps([(0.5, 0.1, 20)], "protan")))

    def test_names(self):
        self.every(((o, names.auto_name(tup(o)), want) for o, want in T["names"]), 0)

    def test_extract(self):
        for w, h, k, seed, px, want in T["extract"]:
            got = extract.extract(base64.b64decode(px), w, h, k, seed)
            self.every([((w, h, k), got, want)])
        self.assertEqual(extract.extract(bytes(16), 2, 2, 5), [])


if __name__ == "__main__":
    unittest.main()
