"""What the colour tools keep: anchors, the ramp, palettes, what is saved, and files as palettes."""

import json
import unittest

import fx  # noqa: F401
from ok_picker import adjust, layers, palwrite, ramp, toolstate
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
        for junk in (
            "",
            "nope",
            "[]",
            "3",
            "null",
            '{"list": 4, "at": [], "steps": "x", "base": [1, null, 2], "owned": 3, "strengths": [1], "ramp": 7, '
            '"path": [9, "a"], "off": 1, "tones": []}',
        ):
            s = ToolState(Store({("ok_picker", "tool_" + p): junk for p in toolstate._PARTS}))
            for part in (
                "ramp",
                "mix",
                "paints",
                "light",
                "layers",
                "vary",
                "anchors",
                "tabs",
                "parts",
                "object",
                "check",
                "suggest",
                "palview",
            ):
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
        self.assertLess(
            toolstate.colours_of(s.palette, s.palette["rows"][2])[0][1], plain[0][1]
        )  # quieter beside the hero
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
        p = toolstate.new_palette(
            "Night & day",
            [
                toolstate.ramp_row(ramp.make_ramp(RED), "Coat"),
                toolstate.colour_row([RED, BLUE], "Colours", ["Ember", ""]),
            ],
        )
        want = [hex_of(s.oklch) for s in toolstate.swatches_of(p)]
        for ext, _, write in palwrite.FORMATS:
            got = toolstate.read_file(f"C:\\x\\{p['name']}.{ext}", write(p["name"], toolstate.swatches_of(p)))
            hexes = [hex_of(c) for r in got["rows"] for c in r["colours"]]
            # pasted text takes a colour once; the ramp's base is one of the loose colours; Krita lists loose colours first
            self.assertEqual(set(hexes), set(want), ext)
        self.assertEqual(toolstate.file_name("a/b:c*?", "kpl"), "a b c.kpl")
        with self.assertRaises(ValueError):
            toolstate.read_file("x.txt", b"nothing here")

    def test_vary(self):
        s = ToolState()
        r = s.ramp_at(RED)
        s.add_row(toolstate.ramp_row(r, "Coat"))
        s.add_row(toolstate.ramp_row({**r, "base": BLUE}, "Hat"))
        s.set("vary", **{"from": "palette"}, locked=[s.palette["rows"][0]["id"]])
        found, like = s.varied(RED)
        bases = [b for _, b in found]
        cells = finish(toolstate.vary_steps(bases, like, s.vary))
        self.assertEqual(len(cells), 6)
        for cell, ramps in cells:
            self.assertEqual((cell.bases[0], len(ramps)), (bases[0], 2))
        made = toolstate.palette_of("V", cells[1][0], like, bases)
        self.assertEqual([hex_of(x["ramp"]["base"]) for x in made["rows"]], [hex_of(b.base) for b in cells[1][0].bases])
        self.assertEqual(made["rows"][0]["name"], "Coat")
        s.set("vary", path=[2, 1], root=toolstate.root_of(bases))
        near = finish(toolstate.vary_steps(bases, like, s.vary))
        self.assertGreater(len(near), 1)
        s.set("vary", mode="light", path=[])
        self.assertEqual(len(finish(toolstate.vary_steps(bases, like, s.vary))), 6)

    def test_flats(self):
        s = ToolState()
        r = s.ramp_at(RED)
        s.add_row(toolstate.ramp_row(r, "Coat"))
        self.assertEqual([f.name for f in s.flats(r)], ["Coat"])  # the ramp in hand is the same one
        self.assertEqual([f.name for f in s.flats(s.ramp_at(BLUE))], ["Ramp", "Coat"])
        rows = layers.rows_of(
            layers.solve_recipe(s.flats(r)), s.flats(r), r["light"], r["shadow"], 35, 15, {"shadow", "light"}
        )
        self.assertEqual(layers.recipe_text(rows).count("\n"), 2)

    def test_limited_sets(self):
        for x in toolstate.scene.SETS:
            self.assertGreater(len(toolstate.limited_set(x.id, 40, ramp.make_ramp(RED))["rows"]), 1)

    def test_one_ramp_is_no_pair_with_itself(self):
        s = ToolState()
        s.add_row(toolstate.ramp_row(ramp.make_ramp(RED), "Coat"))
        title, found = s.checked(s.ramp)
        self.assertEqual((title, len(found)), ("Palette 1", 5))
        grey, seen = finish(adjust.check_steps(found, 40, 1))
        self.assertEqual((grey, set(seen.values())), ([], {None}))
        self.assertEqual(json.loads(json.dumps(s.palettes))["at"], s.palettes["at"])

    def test_fixes_move_the_palette(self):
        s = ToolState()
        r = s.ramp_at(RED)
        self.assertEqual([w.id for w in s.checked(r)[1]], [str(x.step) for x in ramp.steps_of(r)])
        self.assertEqual(
            set(finish(adjust.check_steps(s.checked(r)[1], 40, 1))[1].values()), {None}
        )  # steps are close on purpose
        s.add_row(toolstate.colour_row([RED, BLUE]))
        s.add_row(toolstate.ramp_row(ramp.make_ramp(RED), "Coat"))
        loose, coat = (x["id"] for x in s.palette["rows"])
        s.recolour({f"{loose}:1": RED, f"{coat}:0": BLUE, f"{coat}:-1": RED})
        a, b = s.palette["rows"]
        self.assertEqual((a["colours"], b["ramp"]["base"], b["ramp"]["edits"]), ([RED, RED], BLUE, {"-1": RED}))

    def test_named_and_copied(self):
        s = ToolState()
        s.add_row(toolstate.colour_row([RED, BLUE]))
        rid = s.palette["rows"][0]["id"]
        s.name_colour(rid, 1, "Sea")
        s.duplicate_row(rid)
        a, b = s.palette["rows"]
        self.assertEqual((a["names"], b["names"], b["colours"]), (["", "Sea"], ["", "Sea"], [RED, BLUE]))
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual([w.name for w in toolstate.swatches_of(s.palette)][1], "Sea")

    def test_suggested(self):
        s = ToolState()
        self.assertEqual(len(s.suggested(RED)), 5)
        first = s.suggested(RED)
        s.set("suggest", seed=2, count=3)
        self.assertEqual(len(s.suggested(RED)), 3)
        self.assertNotEqual(s.suggested(RED)[0], first[0])

    def test_parts_of_an_older_version(self):
        s = ToolState(Store({("ok_picker", "tool_tabs"): '{"open":"mix"}'}))
        self.assertEqual((s.preset(), s.tabs["open"], s.parts["order"]), ("full", "mix", list(toolstate.PART_IDS)))
        # a tool added since comes as a tab, unless there are no tabs at all
        saved = {"order": [i for i in toolstate.PART_IDS if i != "vary"], "on": ["area"], "tabs": ["ramp"]}
        s = ToolState(Store({("ok_picker", "tool_parts"): json.dumps(saved)}))
        self.assertEqual((s.parts["tabs"], s.parts["order"][-1]), (["ramp", "vary"], "vary"))
        s = ToolState(Store({("ok_picker", "tool_parts"): json.dumps({**saved, "tabs": []})}))
        self.assertEqual((s.parts["tabs"], s.preset()), ([], "minimal"))

    def test_parts(self):
        s = ToolState()
        s.set("tabs", open="mix")
        s.place("mix", "pinned")
        self.assertEqual((s.place_of("mix"), s.tabs["open"], s.preset()), ("pinned", None, None))
        s.open_tool("mix")
        self.assertIsNone(s.tabs["open"])  # pinned is open already
        s.place("ramp", "off")
        s.open_tool("ramp")
        self.assertEqual((s.place_of("ramp"), s.tabs["open"]), ("tab", "ramp"))
        s.move_part("recent", 0)
        self.assertEqual(s.parts["order"][:2], ["recent", "styles"])
        s.use_preset("minimal")
        self.assertEqual((s.preset(), s.tabs["open"], s.parts["order"][0]), ("minimal", None, "recent"))


if __name__ == "__main__":
    unittest.main()
