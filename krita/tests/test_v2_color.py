"""Colour core, value and models against Design Tools' own numbers (tests/fixtures.json)."""

import unittest

from fx import Misses, rows
from ok_picker import fast, models, okcolor, value
from ok_picker.jsnum import js_str, num, to_fixed

TOL = 1e-9


class CoreTests(unittest.TestCase):
    def test_display_rgb_and_hex_match_byte_for_byte(self):
        m, hexes = Misses(), 0
        for l, c, h, r, g, b, hx in rows("display"):
            m.check((l, c, h), okcolor.display_rgb((l, c, h)), (r, g, b), TOL)
            hexes += okcolor.to_hex((l, c, h)) != hx
        self.assertEqual((m.n, hexes), (0, 0), m.report())

    def test_rgb255(self):
        m = Misses()
        for l, c, h, *want in rows("rgb255"):
            m.check((l, c, h), okcolor.rgb255((l, c, h)), want, 0)
        self.assertEqual(m.n, 0, m.report())

    def test_gamut_flags(self):
        bad = []
        for l, c, h, srgb, p3, s4, s3, p33 in rows("gamut"):
            o = (l, c, h)
            got = (
                okcolor.in_srgb_oklch(o),
                okcolor.in_p3_oklch(o),
                okcolor.in_srgb_oklch(o, 1e-4),
                okcolor.in_srgb_oklch(o, 1e-3),
                okcolor.in_p3_oklch(o, 1e-3),
            )
            if got != (srgb, p3, s4, s3, p33):
                bad.append((o, got))
        self.assertFalse(bad, bad[:3])

    def test_max_chroma_srgb_and_p3_match(self):
        m = Misses()
        for l, h, c in rows("maxChroma"):
            m.check((l, h), okcolor.max_chroma_dt(l, h), c, TOL)
        for l, h, c in rows("maxChromaP3"):
            m.check((l, h), okcolor.max_chroma_dt(l, h, "p3"), c, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_plane_axis(self):
        from ok_picker import planes

        m = Misses()
        for h, axis in rows("axis"):
            m.check(h, planes.plane_axis(h), axis, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_srgb_gamut_and_fit_chroma(self):
        m = Misses()
        for l, c, h, l2, c2, h2, fl, fc, fh in rows("srgbGamut"):
            m.check((l, c, h), okcolor.to_srgb_gamut((l, c, h)), (l2, c2, h2), TOL)
            m.check((l, c, h), okcolor.fit_chroma((l, c, h)), (fl, fc, fh), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_to_oklch_from_srgb(self):
        m = Misses()
        for r, g, b, l, c, h in rows("srgbToOklch"):
            m.check((r, g, b), okcolor.to_oklch(r, g, b), (l, c, h), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_hex_ends_and_the_js_round(self):
        self.assertEqual(okcolor.to_hex((1.0, 0.3, 40)), "#ffffff")
        self.assertEqual(okcolor.to_hex((0.0, 0.3, 40)), "#000000")
        self.assertEqual(okcolor.js_round(2.5), 3)
        self.assertEqual(okcolor.js_round(-2.5), -2)
        self.assertEqual(okcolor.js_round(0.5), 1)


class JsNumberTests(unittest.TestCase):
    def test_to_fixed_string_and_num_match_javascript(self):
        m = Misses()
        for v, dp, fixed, string, n in rows("jsNumbers"):
            m.check(("toFixed", v, dp), to_fixed(v, dp), fixed)
            m.check(("String", v), js_str(float(v)), string)
            m.check(("num", v, dp), num(v, dp), n)
        self.assertEqual(m.n, 0, m.report())


class ValueTests(unittest.TestCase):
    def test_value_of(self):
        m = Misses()
        for l, c, h, v in rows("valueOf"):
            m.check((l, c, h), value.value_of((l, c, h)), v, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_grey_of(self):
        m = Misses()
        for v, hue, l, c, h in rows("greyOf"):
            m.check((v, hue), value.grey_of(v, hue), (l, c, h), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_pure_luma_hsb_hold_hsl_hold(self):
        m = Misses()
        for h, v in rows("pureLuma"):
            m.check(h, value.pure_luma(h), v, TOL)
        for t, h, s, s2, b2 in rows("hsbHold"):
            m.check((t, h, s), value.hsb_hold(t, h, s), (s2, b2), TOL)
        for t, h, s, l2 in rows("hslHold"):
            m.check((t, h, s), value.hsl_hold(t, h, s), l2, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_hold_value_over_hue_sweeps_and_unreachable_targets(self):
        m = Misses()
        for t, c, h, l2, c2, h2 in rows("holdValue"):
            m.check((t, c, h), value.hold_value(t, c, h), (l2, c2, h2), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_held_edge(self):
        m = Misses()
        for t, h, c, l in rows("heldEdge"):
            m.check((t, h), fast.held_edge(t, h), (c, l), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_bisect_root_is_the_halving_loop(self):
        # a rising function with a flat run and a jump: the result must be what the loop gives
        def loop(f, steps):
            lo, hi = 0.0, 1.0
            for _ in range(steps):
                m = (lo + hi) / 2
                if f(m) < 0:
                    lo = m
                else:
                    hi = m
            return (lo + hi) / 2

        for k in (0.0, 0.123456789, 0.5, 0.75, 1 / 3, 0.999999, 1.0):
            for f in (
                lambda x, k=k: x - k,
                lambda x, k=k: (x - k) ** 3,
                lambda x, k=k: -1 if x < k else 1,
                lambda x, k=k: max(0, x - k) - 0.001 * (x < k),
            ):
                for steps in (30, 32):
                    self.assertEqual(fast.bisect_root(f, steps), loop(f, steps), (k, steps))

    def test_value_properties(self):
        self.assertEqual(value.hold_value(0, 0.2, 100), (0.0, 0.0, 100))
        self.assertEqual(value.hold_value(1, 0.2, 100), (1.0, 0.0, 100))
        # the held colour has the value asked for, inside sRGB
        for t, c, h in ((0.5, 0.1, 30), (0.3, 0.3, 260), (0.9, 0.05, 100)):
            l, cc, hh = value.hold_value(t, c, h)
            self.assertAlmostEqual(value.value_of((l, cc, hh)), t, delta=2e-3)
            self.assertTrue(okcolor.in_srgb_oklch((l, cc, hh)))


class ModelTests(unittest.TestCase):
    def test_views_of_a_colour(self):
        m = Misses()

        def wrapped(got):
            # a dark colour clipped to a pure primary has a hue that float noise (1e-20 of a channel, and cbrt
            # differs by an ulp between V8 and the C library) can put either side of 0/360: the same hue
            return (0.0 if got[0] >= 360 - 1e-9 else got[0], *got[1:])

        for l, c, h, *want in rows("hsbOf"):
            m.check(("hsb", l, c, h), wrapped(models.hsb_of((l, c, h))), wrapped(want), TOL)
        for l, c, h, *want in rows("hslOf"):
            m.check(("hsl", l, c, h), wrapped(models.hsl_of((l, c, h))), wrapped(want), TOL)
        for l, c, h, *want in rows("rgbOf"):
            m.check(("rgb", l, c, h), models.rgb_of((l, c, h)), want, 0)
        for l, c, h, *want in rows("cmykOf"):
            m.check(("cmyk", l, c, h), models.cmyk_of((l, c, h)), want, 0)
        self.assertEqual(m.n, 0, m.report())

    def test_colours_from_a_model(self):
        m = Misses()
        for *v, l, c, h in rows("fromHsb"):
            m.check(("hsb", v), models.from_hsb(v), (l, c, h), TOL)
        for *v, l, c, h in rows("fromHsl"):
            m.check(("hsl", v), models.from_hsl(v), (l, c, h), TOL)
        for r, g, b, hue, l, c, h in rows("fromRgb255"):
            m.check(("rgb", r, g, b, hue), models.from_rgb255((r, g, b), hue), (l, c, h), TOL)
        for c1, m1, y, k, hue, l, c, h in rows("fromCmyk"):
            m.check(("cmyk", c1, m1, y, k, hue), models.from_cmyk((c1, m1, y, k), hue), (l, c, h), TOL)
        for hex6, hue, l, c, h in rows("fromHex"):
            m.check(("hex", hex6), models.from_hex(hex6, hue), (l, c, h), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_hsb_hue_keep_hue_same_colour(self):
        m = Misses()
        for ok, hsb in rows("hsbHue"):
            m.check(ok, models.hsb_hue(ok), hsb, TOL)
        for l, c, h, hue, l2, c2, h2 in rows("keepHue"):
            m.check((l, c, h, hue), models.keep_hue((l, c, h), hue), (l2, c2, h2), TOL)
        bad = [r for r in rows("sameColour") if models.same_colour(tuple(r[:3]), tuple(r[3:6])) != r[6]]
        self.assertEqual((m.n, len(bad)), (0, 0), m.report())

    def test_greys_keep_the_hue_they_were_given(self):
        for hue in (0.0, 45.0, 200.0, 359.0):
            o = (0.5, 0.0, hue)
            self.assertEqual(models.from_rgb255(models.rgb_of(o), hue)[2], hue)
            self.assertEqual(models.hsb_of(o)[1], 0)
            self.assertEqual(models.hsl_of(o)[1], 0)

    def test_round_trips_inside_srgb(self):
        for h in range(0, 360, 20):
            for s in (10, 50, 100):
                for b in (30, 70, 100):
                    got = models.hsb_of(models.from_hsb((h, s, b)))
                    for a, w in zip(got, (h, s, b)):
                        self.assertAlmostEqual(a, w, delta=1e-6, msg=(h, s, b))
        self.assertEqual(models.cmyk_of((0.0, 0.0, 0.0)), (0, 0, 0, 100))


if __name__ == "__main__":
    unittest.main()
