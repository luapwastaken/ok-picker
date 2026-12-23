"""Parsing, Copy as formats, number-field arithmetic and tints against Design Tools."""

import unittest

import fx
from fx import Misses, rows, section
from ok_picker import arith, formats, okcolor, parse, tints

TOL = 1e-9


def flat(o):
    """A colour with a chroma of rounding noise (1e-8 off the grey axis) has a hue that is noise too: compare it as 0.
    (V8's and the C library's cbrt differ by an ulp, which decides where such a hue points.)"""
    if o is None:
        return None
    return (o[0], o[1], 0.0 if o[1] < 1e-6 else o[2])


class ParseTests(unittest.TestCase):
    def test_parse_css(self):
        bad = []
        for text, want in section("parseCss"):
            got = parse.parse_css(text)
            if want is None or got is None:
                if (want is None) != (got is None):
                    bad.append((text, got, want))
            elif fx.differ(flat(got), flat(want), TOL):
                bad.append((text, got, want))
        # profiles Design Tools reads and this port does not (see parse.py)
        unsupported = [
            b
            for b in bad
            if b[0].startswith("color(") and any(p in b[0] for p in ("a98-rgb", "prophoto-rgb", "rec2020", "xyz"))
        ]
        rest = [b for b in bad if b not in unsupported]
        self.assertFalse(rest, rest[:5])
        self.assertTrue(all(b[1] is None for b in unsupported))

    def test_parse_hex(self):
        for text, want in section("parseHex"):
            self.assertEqual(parse.parse_hex(text), want, text)

    def test_parse_colours(self):
        bad = []
        for case in section("parseColours"):
            got = parse.parse_colours(case["text"])
            want = ([flat(c) for c in case["colours"]], case["names"], case["rejected"], case["notes"])
            d = fx.differ(([flat(c) for c in got.colours], got.names, got.rejected, got.notes), want, TOL)
            if d:
                bad.append((case["text"], d))
        self.assertFalse(bad, f"{len(bad)} differ; first: {bad[:3]}")

    def test_parse_one_takes_the_first_colour_of_a_paste(self):
        bad = []
        for text, hue, want in section("parseOne"):
            got = parse.parse_one(text, hue)
            d = fx.differ(flat(got), flat(want), TOL)
            if d:
                bad.append((text, d))
        self.assertFalse(bad, f"{len(bad)} differ; first: {bad[:3]}")

    def test_the_apps_own_copy_formats_read_back(self):
        o = (0.66, 0.17, 37.3)
        hexc = okcolor.to_hex(o)
        for fmt in ("hex", "rgb", "rgb255", "hsl", "oklch", "oklab", "p3", "linear", "ae"):
            text = formats.format_colour(o, fmt)
            back = parse.parse_one(text, 0)
            self.assertIsNotNone(back, (fmt, text))
            self.assertEqual(okcolor.to_hex(back), hexc, (fmt, text))

    def test_first_colour_wins_in_a_field(self):
        a = parse.parse_one("#ff0000, #00ff00", 0)
        self.assertEqual(okcolor.to_hex(a), "#ff0000")
        self.assertEqual(okcolor.to_hex(parse.parse_one("Ember: #e8643c", 0)), "#e8643c")
        self.assertIsNone(parse.parse_one("not a colour", 0))

    def test_specific_syntaxes(self):
        for text, hexv in (
            ("#f00", "#ff0000"),
            ("#ff000080", "#ff0000"),
            ("rgb(0 128 255)", "#0080ff"),
            ("rgba(0, 128, 255, 0.5)", "#0080ff"),
            ("hsl(120 100% 25%)", "#008000"),
            ("hwb(0 0% 0%)", "#ff0000"),
            ("oklch(0.7 0.1 150)", okcolor.to_hex((0.7, 0.1, 150))),
            ("color(srgb 0 0 1)", "#0000ff"),
            ("rebeccapurple", "#663399"),
            ("0xFF8800", "#ff8800"),
            ("255, 136, 0", "#ff8800"),
            ("[1, 0.5333, 0, 1]", "#ff8800"),
        ):
            o = parse.parse_one(text, 0)
            self.assertIsNotNone(o, text)
            self.assertEqual(okcolor.to_hex(o), hexv, text)


class FormatTests(unittest.TestCase):
    def test_every_copy_format(self):
        bad, total = [], 0
        for case in section("formats"):
            o = tuple(case["o"])
            for fmt, _ in formats.COPY_FORMATS:
                total += 1
                got = formats.format_colour(o, fmt)
                if got != case[fmt]:
                    bad.append((o, fmt, got, case[fmt]))
        # The one thing that can differ is a hex byte sitting exactly on a .5 (hsl(202 100% 35%) is blue 178.5):
        # V8's and the C library's pow/cbrt differ by an ulp, which decides the tie, so the text is a rung longer.
        # Both texts must still read back as the colour's hex.
        for o, fmt, got, want in bad:
            self.assertEqual(fmt, "hsl", (o, fmt, got, want))
            self.assertEqual(okcolor.to_hex(parse.parse_css(got)), okcolor.to_hex(o), got)
        self.assertLess(len(bad), total * 0.002, f"{len(bad)} of {total}")


class ArithTests(unittest.TestCase):
    def test_evaluate(self):
        m = Misses()
        for text, want in section("evaluate"):
            m.check(text, arith.evaluate(text), want, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_parse_number(self):
        m = Misses()
        for text, unit, want in section("parseNumber"):
            m.check((text, unit), arith.parse_number(text, unit), want, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_wrap_round_and_decimals(self):
        m = Misses()
        for v, lo, hi, r in rows("wrapTo"):
            m.check((v, lo, hi), arith.wrap_to(v, lo, hi), r, TOL)
        for h, r in rows("wrapHue"):
            m.check(h, arith.wrap_hue(h), r, TOL)
        for v, p, r in rows("roundTo"):
            m.check((v, p), arith.round_to(v, p), r, 0)
        for step, n in rows("decimalsOf"):
            m.check(step, arith.decimals_of(step), n, 0)
        self.assertEqual(m.n, 0, m.report())

    def test_field_commit_and_step(self):
        self.assertEqual(arith.read_field("62+5", 0, 100), (67.0, None))
        self.assertEqual(arith.read_field("120%", 0, 100, unit="%")[1], "Out of range.")
        self.assertEqual(arith.read_field("abc", 0, 100)[1], "Type a number.")
        self.assertEqual(arith.read_field("370", 0, 360, wrap=True), (10.0, None))
        self.assertEqual(arith.read_field("-10", 0, 360, wrap=True), (350.0, None))
        self.assertEqual(arith.read_field("0.2*0.8", 0, 1, step=0.01), (0.16, None))
        self.assertEqual(arith.step_field(359, None, 1, 0, 360, wrap=True), 360.0)
        self.assertEqual(arith.step_field(360, None, 1, 0, 360, wrap=True), 1.0)
        self.assertEqual(arith.step_field(50, "60", 1, 0, 100, big=True), 70.0)
        self.assertEqual(arith.step_field(100, None, 1, 0, 100), 100.0)

    def test_no_eval(self):
        for bad in ("__import__('os')", "1+__import__", "2**3", "1;2", "abs(1)"):
            self.assertIsNone(arith.evaluate(bad), bad)


class TintTests(unittest.TestCase):
    def test_tints(self):
        m = Misses()
        for l, c, h, want in rows("tints"):
            m.check((l, c, h), [list(t) for t in tints.tints((l, c, h))], want, TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_tints_keep_the_lightness_stops_exactly(self):
        got = tints.tints((0.6, 0.3, 30.0))
        self.assertEqual([t[0] for t in got], list(tints.TINT_LS))
        for t in got:
            self.assertTrue(okcolor.in_srgb_oklch(t))
            self.assertEqual(t[2], 30.0)


if __name__ == "__main__":
    unittest.main()
