import json
import math
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from ok_picker import okcolor  # noqa: E402

FIXTURES = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))

TOL = 1e-9
# Design Tools' maxChroma halves [0, 0.5] 15 times, so it stops up to 0.5 / 2**15 = 1.53e-5 below
# the true edge. ours halves 24 times (3e-8). Both stop below the edge, so ours is never smaller
# (a hair of float noise aside) and never more than DT's step above it.
DT_MAX_CHROMA_STEPS = 15
DT_MAX_CHROMA_STEP = 0.5 / 2**DT_MAX_CHROMA_STEPS


def rows(name):
    return FIXTURES[name]["rows"]


def hue_gap(a, b):
    return abs((a - b + 540) % 360 - 180)


class FixtureTests(unittest.TestCase):
    def test_fixture_counts(self):
        for name in ("oklchToSrgb", "srgbToOklch", "maxChroma"):
            self.assertEqual(len(rows(name)), 1000, name)

    def test_oklch_to_srgb_matches_design_tools(self):
        for l, c, h, r, g, b in rows("oklchToSrgb"):
            got = okcolor.oklch_to_srgb(l, c, h)
            for want, have in zip((r, g, b), got):
                self.assertAlmostEqual(want, have, delta=TOL, msg=f"oklch {l} {c} {h}")

    def test_srgb_to_oklch_matches_design_tools(self):
        for r, g, b, l, c, h in rows("srgbToOklch"):
            gl, gc, gh = okcolor.srgb_to_oklch(r, g, b)
            self.assertAlmostEqual(l, gl, delta=TOL, msg=f"rgb {r} {g} {b}")
            self.assertAlmostEqual(c, gc, delta=TOL, msg=f"rgb {r} {g} {b}")
            # a grey has no hue: Design Tools gives 0, as ours does
            self.assertLessEqual(hue_gap(h, gh), TOL, msg=f"rgb {r} {g} {b}")

    def test_max_chroma_matches_design_tools_within_its_bisection_step(self):
        for l, h, c in rows("maxChroma"):
            diff = okcolor.max_chroma(l, h) - c
            self.assertGreaterEqual(diff, -TOL, msg=f"L {l} H {h}")
            self.assertLessEqual(diff, DT_MAX_CHROMA_STEP + TOL, msg=f"L {l} H {h}")

    def test_max_chroma_matches_design_tools_exactly_at_its_step_count(self):
        with mock.patch.object(okcolor, "_BISECT_STEPS", DT_MAX_CHROMA_STEPS):
            for l, h, c in rows("maxChroma"):
                self.assertAlmostEqual(okcolor.max_chroma(l, h), c, delta=TOL, msg=f"L {l} H {h}")


class MathTests(unittest.TestCase):
    def test_transfer_curve_round_trip(self):
        for i in range(0, 1001):
            v = i / 1000
            self.assertAlmostEqual(okcolor.linear_to_srgb(okcolor.srgb_to_linear(v)), v, delta=1e-12)

    def test_transfer_curve_keeps_sign(self):
        self.assertLess(okcolor.srgb_to_linear(-0.5), 0)
        self.assertLess(okcolor.linear_to_srgb(-0.5), 0)

    def test_oklab_round_trip(self):
        rnd = random.Random(1)
        for _ in range(200):
            rgb = [rnd.random() for _ in range(3)]
            back = okcolor.oklab_to_linear(*okcolor.linear_to_oklab(*rgb))
            for a, b in zip(rgb, back):
                self.assertAlmostEqual(a, b, delta=1e-12)

    def test_oklch_oklab_round_trip(self):
        rnd = random.Random(2)
        for _ in range(200):
            lab = (rnd.random(), rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3))
            back = okcolor.oklch_to_oklab(*okcolor.oklab_to_oklch(*lab))
            for a, b in zip(lab, back):
                self.assertAlmostEqual(a, b, delta=1e-12)

    def test_white_and_black(self):
        self.assertEqual(okcolor.srgb_to_oklch(1, 1, 1)[:2], (1.0, 0.0))
        self.assertEqual(okcolor.srgb_to_oklch(0, 0, 0)[:2], (0.0, 0.0))

    def test_grey_takes_the_hue_it_is_given(self):
        self.assertEqual(okcolor.srgb_to_oklch(0.4, 0.4, 0.4, hue=123.0)[2], 123.0)
        self.assertNotEqual(okcolor.srgb_to_oklch(0.4, 0.4, 0.41, hue=123.0)[2], 123.0)

    def test_hue_is_in_range(self):
        rnd = random.Random(3)
        for _ in range(500):
            h = okcolor.srgb_to_oklch(rnd.random(), rnd.random(), rnd.random())[2]
            self.assertGreaterEqual(h, 0)
            self.assertLess(h, 360)


class GamutTests(unittest.TestCase):
    def test_max_chroma_is_the_edge(self):
        rnd = random.Random(4)
        for _ in range(300):
            l, h = rnd.uniform(0.02, 0.98), rnd.uniform(0, 360)
            edge = okcolor.max_chroma(l, h)
            self.assertTrue(okcolor.in_srgb(*okcolor.oklch_to_srgb(l, edge, h)))
            # 1e-5 is past the 1e-6 slack and the 3e-8 bisection step, and still a hair of chroma
            self.assertFalse(okcolor.in_srgb(*okcolor.oklch_to_srgb(l, edge + 1e-5, h)))

    def test_max_chroma_is_next_to_nothing_at_black_and_white(self):
        # not exactly 0: the 1e-6 slack in encoded sRGB lets a hair of chroma through
        self.assertLess(okcolor.max_chroma(0.0, 200), 0.01)
        self.assertLess(okcolor.max_chroma(1.0, 200), 1e-5)

    def test_clip_leaves_in_gamut_colours_alone(self):
        self.assertEqual(okcolor.clip_to_srgb(0.6, 0.05, 40.0), (0.6, 0.05, 40.0))

    def test_clip_lowers_chroma_only(self):
        rnd = random.Random(5)
        for _ in range(300):
            l, c, h = rnd.random(), rnd.uniform(0.2, 0.5), rnd.uniform(0, 360)
            cl, cc, ch = okcolor.clip_to_srgb(l, c, h)
            self.assertEqual((cl, ch), (l, h))
            self.assertLessEqual(cc, c)
            self.assertTrue(okcolor.in_srgb(*okcolor.oklch_to_srgb(cl, cc, ch)))

    def test_clip_lands_on_the_edge(self):
        l, h = 0.7, 150.0
        _, c, _ = okcolor.clip_to_srgb(l, 0.4, h)
        self.assertEqual(c, okcolor.max_chroma(l, h))

    def test_clipped_colour_keeps_its_lightness_through_srgb(self):
        # the point of clipping at fixed L: the colour that comes out has the L that went in
        rnd = random.Random(6)
        for _ in range(300):
            l, c, h = rnd.uniform(0.05, 0.95), rnd.uniform(0.2, 0.5), rnd.uniform(0, 360)
            rgb = [min(1.0, max(0.0, v)) for v in okcolor.oklch_to_srgb(*okcolor.clip_to_srgb(l, c, h))]
            self.assertAlmostEqual(okcolor.srgb_to_oklch(*rgb)[0], l, delta=1e-5)

    def test_in_srgb_slack(self):
        self.assertTrue(okcolor.in_srgb(1.0000005, -0.0000005, 0.5))
        self.assertFalse(okcolor.in_srgb(1.00001, 0.5, 0.5))
        self.assertFalse(math.isnan(okcolor.max_chroma(0.5, 0)))


if __name__ == "__main__":
    unittest.main()
