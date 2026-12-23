"""What Check finds and its fixes, the nearest Riso ink, and what a palette is judged against, against Design Tools' own
results (fixtures_tools.json)."""

import unittest

import fx  # noqa: F401  (finds the plugin)
from ok_picker import adjust, checks, toolstate
from ok_picker.palwrite import Swatch
from ok_picker.space import finish
from test_tools_math import T, Same, tup


def swatches(rows):
    return [Swatch(name, tup(o), group, step, wid) for wid, name, o, group, step in rows]


def shown(p):
    return p and [[w.id for w in p.swatches], p.words, p.fix, p.pairs]


class Check(Same):
    def test_problems(self):
        def cases():
            for rows, e, v, ignored, grey, vision in T["checksOf"]:
                g, seen = finish(adjust.check_steps(swatches(rows), e, v, ignored))
                yield (len(rows), e, v), [[shown(p) for p in g], {k: shown(p) for k, p in seen.items()}], [grey, vision]

        self.every(cases())

    def test_a_fix_leaves_nothing_to_find(self):
        close = [Swatch("a", (0.6, 0.1, 30), id="a"), Swatch("b", (0.605, 0.1, 250), id="b")]
        (p,), _ = finish(adjust.check_steps(close))
        grey, _ = finish(adjust.check_steps([w._replace(oklch=p.fix[w.id]) for w in close]))
        self.assertEqual(grey, [])

    def test_inks(self):
        self.every((o, checks.nearest_riso(tup(o)), want) for o, want in T["inks"])

    def test_surround(self):
        def cases():
            for kind, rows, want in T["surround"]:
                p = toolstate.new_palette("P", [toolstate.colour_row([tup(r[2]) for r in rows])] if rows else [])
                yield kind, toolstate.surround_of(kind, p), want

        self.every(cases())
        self.assertIsNone(toolstate.surround_of("plain", toolstate.new_palette("P")))
        self.assertIsNone(toolstate.surround_of("ground", toolstate.new_palette("P")))


if __name__ == "__main__":
    unittest.main()
