"""What the colour tools keep: anchors, the ramp, palettes, what is saved, and files as palettes."""
import json
import unittest

import fx  # noqa: F401
from ok_picker import layers, palwrite, ramp, space, toolstate, variations
from ok_picker.space import finish, hex_of
from ok_picker.toolstate import ToolState
from test_v2_docker import Store

RED, BLUE = (0.6, 0.15, 30), (0.5, 0.12, 260)


class StateTests(unittest.TestCase):
    def test_a_picked_swatch_does_not_move_its_row(self):
        s = ToolState()
        dark = ramp.steps_of(s.ramp_at(RED))[-1].oklch
        s.hold("ramp", RED, dark)
        self.assertEqual(s.ramp_at(dark)["base"], RED)
        self.assertEqual(s.base_for("harmony", dark), dark)  # another row follows the pick
        self.assertEqual(s.ramp_at(BLUE)["base"], BLUE)  # any other colour starts the row again
        # "Use as base" on the swatch picked last: the ramp moves to it
        self.assertTrue(s.rebase(dark))
        self.assertEqual(s.ramp_at(dark)["base"], dark)

    def test_pinned_base_and_edits(self):
        s = ToolState()
        s.edit_step(s.ramp_at(RED), 1, BLUE)
        self.assertEqual((s.ramp["follow"], s.ramp_at(BLUE)["base"], s.ramp["edits"]), (False, RED, {"1": BLUE}))
        self.assertFalse(s.rebase(BLUE))
        self.assertEqual(s.ramp["base"], BLUE)

    def test_saved_and_read_again(self):
        store = Store()
        s = ToolState(store)
        s.add_row(toolstate.ramp_row(s.ramp_at(RED)))
        s.add_colour(BLUE)
        s.add_colour(BLUE)  # once
        s.set("tabs", open="layers")
        self.assertEqual(store.data, {})  # nothing is written before flush
        s.flush()
        again = ToolState(store)
        self.assertEqual((again.palettes, again.tabs), (s.palettes, s.tabs))
        self.assertEqual([len(toolstate.colours_of(again.palette, r)) for r in again.palette["rows"]], [5, 1])

    def test_junk_settings_give_fresh_ones(self):
        fresh = ToolState()
        for junk in ("", "nope", "[]", "3", "null", '{"list": 4, "at": [], "steps": "x", "base": [1, null, 2], "owned": 3, "strengths": [1], "ramp": 7, "path": [9, "a"], "off": 1, "tones": []}'):
            s = ToolState(Store({("ok_picker", "tool_" + p): junk for p in toolstate._PARTS}))
            for part in ("ramp", "mix", "paints", "light", "layers", "vary", "anchors", "tabs"):
                self.assertEqual(getattr(s, part), getattr(fresh, part), (part, junk))
            self.assertEqual(s.palette["rows"], [])

    def test_palettes(self):
        s = ToolState()
        first = s.palette["id"]
        s.add_palette(toolstate.new_palette("Mine", [toolstate.colour_row([RED, BLUE])]))
        self.assertNotIn(first, [p["id"] for p in s.palettes["list"]])  # the untouched one made way
        rid = s.palette["rows"][0]["id"]
        s.add_row(toolstate.ramp_row(ramp.make_ramp(RED), "Coat"))
        s.add_row(toolstate.ramp_row(ramp.make_ramp(BLUE), "Hat"))
        s.move_row(rid, 1)
        self.assertEqual([r["name"] for r in s.palette["rows"]], ["Coat", "Colours", "Hat"])
        s.move_row(rid, 5)
        self.assertEqual([r["name"] for r in s.palette["rows"]], ["Coat", "Colours", "Hat"])
        coat, hat = s.palette["rows"][0], s.palette["rows"][2]
        plain = toolstate.colours_of(s.palette, hat)
        s.set_hero(coat["id"], True)
        self.assertLess(toolstate.colours_of(s.palette, s.palette["rows"][2])[0][1], plain[0][1])  # quieter beside the hero
        s.set_hero(hat["id"], True)
        self.assertEqual([bool(r.get("hero")) for r in s.palette["rows"]], [False, False, True])
        s.set_light(RED, BLUE)
        self.assertTrue(all(r["ramp"]["light"] == RED for r in s.ramps()))
        s.remove_colour(rid, 0)
        s.remove_colour(rid, 0)  # its last colour takes the row with it
        self.assertEqual(len(s.palette["rows"]), 2)
        s.remove_palette()
        self.assertEqual((s.palette["name"], s.palette["rows"]), ("Palette 1", []))
        self.assertEqual(s.free_name(), "Palette 2")

    def test_every_format_opens_again(self):
        p = toolstate.new_palette("Night & day", [toolstate.ramp_row(ramp.make_ramp(RED), "Coat"), toolstate.colour_row([RED, BLUE], "Colours", ["Ember", ""])])
        want = [hex_of(s.oklch) for s in toolstate.swatches_of(p)]
        for ext, _, write in palwrite.FORMATS:
            if ext == "svg":
                continue
            got = toolstate.read_file(f"C:\\x\\{p['name']}.{ext}", write(p["name"], toolstate.swatches_of(p)))
            hexes = [hex_of(c) for r in got["rows"] for c in r["colours"]]
            # pasted text takes a colour once; the ramp's base is one of the loose colours; Krita lists loose colours first
            self.assertEqual(set(hexes), set(want), ext)
        self.assertEqual(toolstate.file_name('a/b:c*?', "kpl"), "a b c.kpl")
        with self.assertRaises(ValueError):
            toolstate.read_file("x.txt", b"nothing here")

    def test_vary(self):
        s = ToolState()
        r = s.ramp_at(RED)
        s.add_row(toolstate.ramp_row(r, "Coat"))
        s.add_row(toolstate.ramp_row({**r, "base": BLUE}, "Hat"))
        s.set("vary", locked=[s.palette["rows"][0]["id"]])
        bases = [b for _, b in s.bases(r)]
        cells = finish(toolstate.vary_steps(bases, s.like(r), s.vary))
        self.assertEqual(len(cells), 6)
        for cell, ramps in cells:
            self.assertEqual((cell.bases[0], len(ramps)), (bases[0], 2))
        made = toolstate.palette_of("V", cells[1][0], s.like(r), bases)
        self.assertEqual([hex_of(x["ramp"]["base"]) for x in made["rows"]], [hex_of(b.base) for b in cells[1][0].bases])
        self.assertEqual(made["rows"][0]["name"], "Coat")
        s.set("vary", path=[2, 1])
        near = finish(toolstate.vary_steps(bases, s.like(r), s.vary))
        self.assertGreater(len(near), 1)
        s.set("vary", mode="light", path=[])
        self.assertEqual(len(finish(toolstate.vary_steps(bases, s.like(r), s.vary))), 6)

    def test_flats(self):
        s = ToolState()
        r = s.ramp_at(RED)
        s.add_row(toolstate.ramp_row(r, "Coat"))
        self.assertEqual([f.name for f in s.flats(r)], ["Coat"])  # the ramp in hand is the same one
        self.assertEqual([f.name for f in s.flats(s.ramp_at(BLUE))], ["Ramp", "Coat"])
        rows = layers.rows_of(layers.solve_recipe(s.flats(r)), s.flats(r), r["light"], r["shadow"], 35, 15, {"shadow", "light"})
        self.assertEqual(layers.recipe_text(rows).count("\n"), 2)

    def test_limited_sets(self):
        for x in toolstate.scene.SETS:
            self.assertGreater(len(toolstate.limited_set(x.id, 40, ramp.make_ramp(RED))["rows"]), 1)

    def test_one_ramp_is_no_pair_with_itself(self):
        s = ToolState()
        s.add_row(toolstate.ramp_row(ramp.make_ramp(RED), "Coat"))
        _, found = s.checked(s.ramp)
        groups = [w.group for w in found]
        from ok_picker import checks

        self.assertEqual(checks.value_collisions([w.oklch for w in found], 1, groups), [])
        self.assertIsNone(space.finish(checks.closest_steps([w.oklch for w in found], "protan", 10, groups)))
        self.assertEqual(json.loads(json.dumps(s.palettes))["at"], s.palettes["at"])
        self.assertEqual(len(variations.KINDS), 9)


if __name__ == "__main__":
    unittest.main()
