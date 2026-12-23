"""The OKLCH planes and the Square's areas against Design Tools' plane.ts, area.ts and picker.ts."""

import unittest

import fx
from fx import Misses, rows, section, unb64
from ok_picker import areas, models, okcolor, planes, value

TOL = 1e-9


def py_runs(runs):
    return [[list(p) for p in run] for run in runs]


class PlaneGeometryTests(unittest.TestCase):
    def test_fixed_point_and_colour_mappings(self):
        m = Misses()
        for pid, l, c, h, v in rows("planeFixed"):
            m.check((pid, l, c, h), planes.plane_fixed(pid, (l, c, h)), v, TOL)
        for pid, l, c, h, axis, u, v in rows("planePoint"):
            m.check((pid, l, c, h, axis), planes.plane_point(pid, (l, c, h), axis), (u, v), TOL)
        for pid, u, v, l, c, h, axis, l2, c2, h2 in rows("planeColour"):
            m.check((pid, u, v), planes.plane_colour(pid, u, v, (l, c, h), axis), (l2, c2, h2), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_position_and_colour_are_inverses(self):
        o = (0.6, 0.12, 200.0)
        for pid in ("lc", "ch", "hl"):
            u, v = planes.plane_point(pid, o, 0.3)
            back = planes.plane_colour(pid, u, v, o, 0.3)
            for a, b in zip(back, o):
                self.assertAlmostEqual(a, b, delta=1e-12)

    def test_ticks(self):
        xs, ys = planes.plane_ticks("lc", 0.25)
        self.assertEqual([t[1] for t in xs], ["0", ".05", ".10", ".15", ".20", ".25"])
        self.assertEqual([t[1] for t in planes.plane_ticks("lc", 0.3)[0]], ["0", ".10", ".20", ".30"])
        xs, _ = planes.plane_ticks("lc", 0.4)
        self.assertEqual([t[1] for t in xs], ["0", ".10", ".20", ".30", ".40"])
        self.assertEqual(planes.plane_ticks("ch", 0)[1], (".40", ".20", "0"))
        self.assertEqual([t[1] for t in planes.plane_ticks("hl", 0)[0]], ["0", "90", "180", "270", "360"])
        self.assertEqual(planes.plane_ticks("lc", 0.3)[1], ("100", "50", "0"))


class PlaneArtTests(unittest.TestCase):
    def test_every_plane_grid_matches(self):
        bad = []
        for i, p in enumerate(section("planes")):
            art = planes.plane_art(p["id"], p["fixed"], p["w"], p["rows"], p["axis"] or None, p["target"])
            want = unb64(p["px"])
            if bytes(art.px) != want:
                diff = sum(a != b for a, b in zip(art.px, want))
                bad.append((i, p["id"], p["fixed"], p["target"], f"{diff} bytes of {len(want)}"))
            elif art.empty != p["empty"]:
                bad.append((i, "empty", art.empty))
            else:
                d = fx.differ(py_runs(art.srgb), p["srgb"], TOL) or fx.differ(py_runs(art.p3), p["p3"], TOL)
                if d:
                    bad.append((i, p["id"], p["fixed"], d))
        self.assertFalse(bad, bad[:4])

    def test_gamut_edges(self):
        m = Misses()
        for e in section("gamutEdges"):
            m.check(e["h"], planes.gamut_edges(e["h"], e["rows"]), (e["srgb"], e["p3"]), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_strips(self):
        bad = []
        for s in section("strips"):
            ls = planes.l_strip(s["c"], s["h"], s["w"])
            hs = planes.h_strip(s["l"], s["c"], s["w"])
            got = (
                bytes(ls.px) == unb64(s["lpx"]),
                fx.differ(ls.ends, s["lends"], TOL),
                ls.floor == s["lfloor"],
                bytes(hs.px) == unb64(s["hpx"]),
                fx.differ(hs.ends, s["hends"], TOL),
                hs.floor == s["hfloor"],
            )
            if got != (True, None, True, True, None, True):
                bad.append((s["l"], s["c"], s["h"], got))
        self.assertFalse(bad, bad[:3])

    def test_contours(self):
        m = Misses()
        for c in section("contours"):
            m.check(
                ("lc", c["t"], c["h"]),
                [list(p) for p in planes.lc_contour(c["t"], c["h"], 100, 100, c["axis"])],
                c["lc"],
                TOL,
            )
            m.check(("hl", c["t"], c["c"]), [list(p) for p in planes.hl_contour(c["t"], c["c"], 64, 48)], c["hl"], TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_alpha_marks_srgb_p3_and_nothing(self):
        art = planes.ch_art(0.7, 40, 30)
        alphas = set(art.px[3::4])
        self.assertTrue(alphas <= {0, 90, 255})
        self.assertIn(255, alphas)
        # no pixel claims sRGB where the colour is outside it
        for y in range(art.rows):
            for x in range(art.w):
                if art.px[(y * art.w + x) * 4 + 3] == 255:
                    c = (art.rows - y - 0.5) / art.rows * planes.CMAX
                    self.assertTrue(okcolor.in_srgb_oklch((0.7, c, (x + 0.5) / art.w * 360), 1e-4))

    def test_the_held_plane_holds_its_value(self):
        art = planes.held_ch_art(0.5, 24, 18)
        for y in range(0, art.rows, 3):
            for x in range(0, art.w, 3):
                i = (y * art.w + x) * 4
                if art.px[i + 3] == 255:
                    r, g, b = art.px[i : i + 3]
                    v = 0.2126 * r / 255 + 0.7152 * g / 255 + 0.0722 * b / 255
                    self.assertAlmostEqual(v, 0.5, delta=0.03)
        self.assertTrue(planes.held_ch_art(0.001, 8, 8).empty)
        self.assertTrue(planes.held_ch_art(1.0, 8, 8).empty)


class AreaTests(unittest.TestCase):
    def test_rgb_area_mappings_and_lines(self):
        m = Misses()
        for r, x, y, r2, g, b in rows("rgbAt"):
            m.check((r, x, y), areas.rgb_at(r, x, y), (r2, g, b), 0)
        for r, g, b, x, y in rows("rgbPos"):
            m.check((r, g, b), areas.rgb_pos((r, g, b)), (x, y), TOL)
        for case in section("rgbLine"):
            m.check(case, areas.rgb_line(case["t"], case["r"]), case["line"], TOL)
        for case in section("rgbOnLine"):
            m.check(case, areas.rgb_on_line(case["t"], case["r"], case["x"]), case["c"], 0)
        self.assertEqual(m.n, 0, m.report())

    def test_hsl_and_hsb_lines(self):
        m = Misses()
        for case in section("hslLine"):
            m.check(case, areas.hsl_line(case["t"], case["h"]), case["line"], TOL)
        for case in section("hsbLine"):
            m.check(case, areas.hsb_line(case["t"], case["h"]), case["line"], TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_area_grids(self):
        for g in section("areaGrids"):
            px, _ = areas.area_grid(g["kind"], g["ref"], g["w"], g["rows"])
            want = unb64(g["px"])
            diff = sum(a != b for a, b in zip(px, want))
            self.assertEqual(diff, 0, (g["kind"], g["ref"], diff))

    def test_the_value_line_is_the_value(self):
        for kind, model, vals in (
            ("hsb", "hsb", (200.0, 50.0, 50.0)),
            ("hsl", "hsl", (30.0, 50.0, 50.0)),
            ("rgb", "rgb", (120, 130, 10)),
        ):
            o = models.make(model, vals)
            t = value.value_of(o)
            for u, v in areas.area_line(kind, t, vals, o) or []:
                if kind == "hsb":
                    rgb = okcolor.hsv_to_rgb(vals[0], u, v)
                elif kind == "hsl":
                    rgb = okcolor.hsl_to_rgb(vals[0], u, v)
                else:
                    rgb = (vals[0] / 255, v, u)
                self.assertAlmostEqual(
                    0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2], t, delta=2e-3, msg=(kind, u, v)
                )

    def test_position_and_colour(self):
        self.assertEqual(areas.area_kind("cmyk"), "hsb")
        self.assertEqual(areas.area_kind("hsl", wheel=True), "hsl")
        self.assertEqual(areas.area_kind("rgb", wheel=True), "hsb")
        self.assertEqual(areas.area_point("hsb", (10.0, 30.0, 80.0), (0.5, 0.1, 10.0)), (0.3, 0.8))
        self.assertEqual(areas.area_colour("hsb", 0.304, 0.8, (10.0, 30.0, 80.0), (0.5, 0.1, 10.0)), (10.0, 30.4, 80.0))
        self.assertEqual(
            areas.area_colour("hsl", 0.3, 0.8, (10.0, 30.0, 80.0), (0.5, 0.1, 10.0), held=True), (10.0, 30.0, 80.0)
        )
        u, v = areas.area_point("oklch", None, (0.6, 0.12, 200.0))
        o = areas.area_colour("oklch", u, v, None, (0.6, 0.12, 200.0))
        self.assertAlmostEqual(o[0], 0.6, delta=1e-3)
        self.assertAlmostEqual(o[1], 0.12, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
