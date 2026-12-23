"""The docker's UI-free parts: layout maths, the art cache, channels, and the session (previous and recent colours, what
is written to Krita and what is ignored, settings). The widgets themselves are driven inside Krita by tests/krita."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ok_picker import artcache, channels, layout, okcolor, planes, session  # noqa: E402
from ok_picker.value import value_of  # noqa: E402


class Io:
    def __init__(self, ok=True):
        self.writes, self.ok = [], ok

    def write(self, rgb16):
        self.writes.append(rgb16)
        return self.ok


class Store:
    """Krita's readSetting / writeSetting, over a dict."""

    def __init__(self, data=None):
        self.data = dict(data or {})

    def readSetting(self, group, key, default):
        return self.data.get((group, key), default)

    def writeSetting(self, group, key, value):
        self.data[(group, key)] = value


def make(**kw):
    io = Io()
    return session.Session(io, kw.get("store")), io


class LayoutTests(unittest.TestCase):
    def test_area_height_follows_width_and_is_capped(self):
        self.assertEqual(layout.area_height(200), 150)
        self.assertEqual(layout.area_height(100), layout.AREA_MIN)
        self.assertEqual(layout.area_height(900), layout.AREA_MAX)

    def test_wheel_side_is_clamped(self):
        self.assertEqual(layout.wheel_side(100), layout.WHEEL_MIN)
        self.assertEqual(layout.wheel_side(220), 220)
        self.assertEqual(layout.wheel_side(800), layout.WHEEL_MAX)

    def test_grid_dims_are_coarse_stepped_and_keep_the_aspect(self):
        for w in range(120, 700, 7):
            gw, gh = layout.grid_dims(w, layout.area_height(w))
            self.assertIn(gw % layout.GRID_STEP, (0,))
            self.assertTrue(layout.GRID_MIN <= gw <= layout.GRID_MAX)
            self.assertTrue(0.4 <= gh / gw <= 1.0, (w, gw, gh))
        # a resize by a few pixels keeps the same grid, so the cached art survives it
        self.assertEqual(layout.grid_dims(300, 225), layout.grid_dims(303, 227))

    def test_fit_columns(self):
        self.assertEqual(layout.fit_columns([70, 70, 70, 70], 300), 4)
        self.assertEqual(layout.fit_columns([70, 70, 70, 70], 200), 2)
        self.assertEqual(layout.fit_columns([70, 70, 70, 70], 100), 1)
        self.assertEqual(layout.fit_columns([70], 10), 1)

    def test_wheel_geometry_keeps_the_square_inside_the_ring(self):
        for side in range(140, 301, 20):
            g = layout.wheel_geometry(side)
            half = g["square"] / 2
            self.assertLess(half * 2**0.5, g["inner"])
            self.assertGreaterEqual(g["outer"] - g["inner"], layout.RING_MIN)
            self.assertLessEqual(g["outer"] + 8, side / 2 + 1e-9)  # the ring fits its box

    def test_wheel_hit_and_hue(self):
        g = layout.wheel_geometry(300)
        self.assertEqual(layout.wheel_hit(g, g["cx"], g["cy"]), "area")
        self.assertEqual(layout.wheel_hit(g, g["cx"], g["cy"] - (g["outer"] + g["inner"]) / 2), "ring")
        self.assertIsNone(layout.wheel_hit(g, 0, 0))
        # red at the top, clockwise
        self.assertEqual(layout.hue_at(g, g["cx"], g["cy"] - 50), 0)
        self.assertEqual(layout.hue_at(g, g["cx"] + 50, g["cy"]), 90)
        self.assertEqual(layout.hue_at(g, g["cx"], g["cy"] + 50), 180)
        self.assertEqual(layout.hue_at(g, g["cx"] - 50, g["cy"]), 270)
        x, y = layout.ring_point(g, 90)
        self.assertAlmostEqual(y, g["cy"])
        self.assertGreater(x, g["cx"])

    def test_thin_ticks_drops_the_overlapping_labels(self):
        self.assertEqual(layout.thin_ticks([0, 20, 40, 60], [10, 10, 10, 10], 4), [0, 1, 2, 3])
        self.assertEqual(layout.thin_ticks([0, 10, 20, 30], [14, 14, 14, 14], 4), [0, 2])

    def test_track_value_rounds_clamps_and_snaps_to_the_edge(self):
        self.assertEqual(layout.track_value(0.5, 0, 100, 1, 0, 0, 100), 50)
        self.assertEqual(layout.track_value(1.2, 0, 100, 1, 0, 0, 100), 100)
        self.assertEqual(layout.track_value(0.1234, 0, 0.4, 0.001, 3, 0, 0.4), 0.049)
        # the edge at chroma 0.2 of a 0.4 span: within 4 px it lands on it, just inside; Alt drags free
        near = 0.51  # 2 px of 200 from the edge
        self.assertEqual(layout.track_value(near, 0, 0.4, 0.001, 3, 0, 0.4, snap=0.2, width=200), 0.2)
        self.assertEqual(layout.track_value(near, 0, 0.4, 0.001, 3, 0, 0.4, snap=0.2, width=200, alt=True), 0.204)
        self.assertEqual(layout.track_value(0.54, 0, 0.4, 0.001, 3, 0, 0.4, snap=0.2, width=200), 0.216)
        self.assertEqual(layout.track_value(0.5, 0, 0.4, 0.001, 3, 0, 0.4, snap=0.20005, width=200), 0.2)

    def test_track_frac(self):
        self.assertEqual(layout.track_frac(0.1, 0, 0.4), 0.25)
        self.assertEqual(layout.track_frac(5, 0, 1), 1.0)


class ArtCacheTests(unittest.TestCase):
    def test_lru_builds_once_and_evicts_the_oldest(self):
        c = artcache.LRU(2)
        for k in ("a", "b", "a", "c", "a"):
            c.get(k, lambda k=k: k.upper())
        self.assertEqual(c.built, 3)  # a, b, c
        c.get("b", lambda: "B")  # b was evicted when c came in
        self.assertEqual(c.built, 4)

    def test_a_drag_with_a_fixed_value_never_redraws(self):
        o = (0.6, 0.1, 30.0)
        keys = {
            artcache.plane_key("lc", (l / 100, 0.05 + c / 1000, 30.0), None, 64, 48)
            for l in range(20, 80, 3)
            for c in range(0, 200, 7)
        }
        self.assertEqual(len(keys), 1)  # L by C at one hue: only the hue matters
        ch = {
            artcache.plane_key("ch", (l / 100, c / 1000, h), 0.5, 64, 48)
            for l in range(20, 80, 5)
            for c in (10, 80)
            for h in (0, 90, 200)
        }
        self.assertEqual(len(ch), 1)  # C by H at a held value: nothing about the colour matters
        self.assertNotEqual(artcache.plane_key("ch", o, 0.5, 64, 48), artcache.plane_key("ch", o, 0.6, 64, 48))
        self.assertNotEqual(artcache.plane_key("ch", o, None, 64, 48), artcache.plane_key("ch", o, 0.5, 64, 48))

    def test_the_fixed_value_is_quantised_to_the_fields_steps(self):
        a = artcache.plane_key("hl", (0.5, 0.1001, 10.0), None, 64, 48)
        b = artcache.plane_key("hl", (0.9, 0.1004, 200.0), None, 64, 48)
        self.assertEqual(a, b)
        self.assertNotEqual(a, artcache.plane_key("hl", (0.5, 0.12, 10.0), None, 64, 48))

    def test_area_ref_is_the_hue_to_the_degree_the_red_or_the_planes_hue(self):
        self.assertEqual(artcache.area_ref("hsb", (30.4, 50, 50), None), 30)
        self.assertEqual(artcache.area_ref("hsl", (359.6, 50, 50), None), 0)
        self.assertEqual(artcache.area_ref("rgb", (200, 1, 2), None), 200)
        self.assertEqual(artcache.area_ref("oklch", (50, 0, 0), (0.5, 0.1, 30.04)), 30.0)

    def test_built_art_has_the_grid_and_the_edges(self):
        a = artcache.build_area("hsb", 120, 48, 36)
        self.assertEqual((a.w, a.rows, len(a.px)), (48, 36, 48 * 36 * 4))
        self.assertEqual(a.srgb, ())
        o = artcache.build_area("oklch", 30.0, 48, 36)
        self.assertTrue(o.srgb and o.p3)
        k = artcache.plane_key("ch", (0.5, 0.1, 30.0), 0.5, 48, 36)
        p = artcache.build_plane(k)
        self.assertEqual(len(p.px), 48 * 36 * 4)
        self.assertTrue(p.srgb)


class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.s, _ = make()

    def test_each_models_fields(self):
        for model, labels in (("hsb", "HSB"), ("hsl", "HSL"), ("rgb", "RGB"), ("cmyk", "CMYK"), ("oklch", "LCH")):
            chs = self.s.fields(model)
            self.assertEqual("".join(c.label for c in chs), labels)
            self.assertTrue(all(c.track is None for c in chs))
        self.assertEqual([c.hi for c in self.s.fields("oklch")], [100, 0.4, 360])

    def test_tracks_hold_the_colours_each_number_gives(self):
        chs = self.s.channels("hsb")
        self.assertEqual(len(chs[0].track.stops), 7)  # the hue: pure hues 60 degrees apart
        self.assertEqual(len(chs[1].track.stops), 2)
        s_stops = chs[1].track.stops
        self.assertEqual(tuple(round(v) for v in s_stops[1]), okcolor.rgb255(self.s.state.track_colour("hsb", 1, 100)))

    def test_the_hue_bar_is_the_pure_hues_unless_held(self):
        bar = channels.hue_bar(self.s.state, "hsb")
        self.assertEqual(bar.track.stops[0], (255, 0, 0))
        self.s.state.value_lock = True
        held = channels.hue_bar(self.s.state, "hsb")
        self.assertEqual(len(held.track.stops), channels.LOCKED_STOPS)
        self.assertEqual(channels.hue_bar(self.s.state, "rgb").label, "R")
        self.assertEqual(channels.hue_bar(self.s.state, "oklch").label, "H")

    def test_the_carrier_of_the_value_does_not_drag(self):
        self.s.state.value_lock = True
        hsb = self.s.channels("hsb")
        self.assertEqual([c.lock for c in hsb], [None, None, "value"])
        self.assertEqual([c.lock for c in self.s.channels("oklch")], ["value", None, None])
        self.assertIn("Value is held", hsb[2].reason())
        self.s.state.hue_lock = True
        self.assertEqual(self.s.channels("hsl")[0].lock, "hue")
        self.assertEqual(self.s.channels("oklch")[2].lock, "hue")

    def test_oklch_chroma_track_ends_where_srgb_does(self):
        c = self.s.channels("oklch")[1]
        l, ch, h = self.s.state.value
        self.assertAlmostEqual(c.snap, okcolor.max_chroma_dt(l, h, "srgb"))
        self.assertAlmostEqual(c.track.limit, c.snap / c.span[1])
        self.assertLessEqual(c.track.limit, 1.0)

    def test_strips_are_clear_outside_srgb_and_keyed_by_what_they_depend_on(self):
        l_ch, _, h_ch = self.s.channels("oklch")
        art = l_ch.track.paint(100)
        self.assertEqual(len(art.px), 400)
        self.assertEqual(l_ch.track.key, ("L", 0.1, 30.0))
        self.assertIsNone(h_ch.track.note)
        self.s.state.value = (0.5, 0.0, 30.0)
        self.assertIn("too grey", self.s.channels("oklch")[2].track.note)


class SessionTests(unittest.TestCase):
    def test_an_edit_writes_16_bit_srgb_once_per_change(self):
        s, io = make()
        s.begin()
        self.assertTrue(s.area_move("hsb", 0.5, 0.5))
        self.assertEqual(io.writes[-1], session.to_rgb16(s.value))
        self.assertFalse(s.area_move("hsb", 0.5, 0.5))  # the same place: nothing
        self.assertEqual(len(io.writes), 1)
        s.end()

    def test_previous_is_the_colour_before_a_gesture_that_changed_it(self):
        s, _ = make()
        first = s.value
        s.begin()
        s.area_move("hsb", 0.2, 0.3)
        s.area_move("hsb", 0.4, 0.5)
        s.end()
        self.assertEqual(s.previous, first)
        s.begin()
        s.end()  # a press that changed nothing
        self.assertEqual(s.previous, first)
        mid = s.value
        s.go_previous()  # back ...
        self.assertEqual(okcolor.to_hex(s.value), okcolor.to_hex(first))
        s.go_previous()  # ... and swapped
        self.assertEqual(okcolor.to_hex(s.value), okcolor.to_hex(mid))

    def test_recent_colours_are_the_last_twelve_distinct_ones_newest_first(self):
        s, _ = make()
        for i in range(15):
            s.choose((0.3 + i * 0.03, 0.05, 200.0))
        self.assertEqual(len(s.recent), session.RECENT_MAX)
        self.assertEqual(s.recent[0], okcolor.to_hex(s.value))
        again = s.recent[3]
        s.choose_hex(again)
        self.assertEqual(s.recent[0], again)
        self.assertEqual(len(set(s.recent)), len(s.recent))

    def test_echo_is_ignored_and_an_outside_pick_is_not_written_back(self):
        s, io = make()
        s.begin()
        s.area_move("hsb", 0.3, 0.6)
        s.end()
        sent = io.writes[-1]
        before = s.value
        self.assertFalse(s.external(sent))  # Krita says it holds what we wrote
        self.assertFalse(s.external(tuple(v + 1 for v in sent)))  # within a 16-bit step
        self.assertEqual(s.value, before)
        self.assertTrue(s.external((60000, 1000, 2000)))
        self.assertEqual(s.rgb16(), (60000, 1000, 2000))
        self.assertEqual(len(io.writes), 1)  # nothing written back
        self.assertEqual(s.previous, before)
        self.assertEqual(s.recent[0], okcolor.to_hex(s.value))
        self.assertFalse(s.external(None))

    def test_adopting_a_views_colour_is_not_picking(self):
        s, io = make()
        s.adopt((65535, 0, 0))
        self.assertEqual(okcolor.to_hex(s.value), "#ff0000")
        self.assertIsNone(s.previous)
        self.assertEqual(s.recent, [])
        self.assertEqual(io.writes, [])

    def test_a_grey_from_outside_keeps_the_hue_you_were_on(self):
        s, _ = make()
        s.state.value = (0.6, 0.1, 200.0)
        s.external((30000, 30000, 30000))
        self.assertAlmostEqual(s.value[2], 200.0)

    def test_a_refused_write_is_remembered_and_retried(self):
        io = Io(ok=False)
        s = session.Session(io)
        s.begin()
        s.area_move("hsb", 0.3, 0.3)
        self.assertFalse(s.write_ok)
        s.area_move("hsb", 0.3, 0.3)  # nothing changed, but Krita never got it
        s.area_move("hsb", 0.31, 0.3)
        s.end()
        self.assertGreaterEqual(len(io.writes), 2)

    def test_the_colour_field_reads_any_syntax_and_says_when_it_cannot(self):
        s, io = make()
        for text, hex6 in (
            ("#ff8000", "#ff8000"),
            ("f80", "#ff8800"),
            ("rgb(0 128 255)", "#0080ff"),
            ("hsl(120 100% 25%)", "#008000"),
            ("oklch(0.7 0.1 200)", None),
            ("tomato", "#ff6347"),
            ("Ember: #e8643c", "#e8643c"),
        ):
            self.assertTrue(s.set_text(text), text)
            if hex6:
                self.assertEqual(okcolor.to_hex(s.value), hex6, text)
        n = len(io.writes)
        self.assertFalse(s.set_text("not a colour"))
        self.assertEqual(s.message, session.UNREADABLE)
        self.assertEqual(len(io.writes), n)
        self.assertTrue(s.set_text(okcolor.to_hex(s.value)))  # the colour on show: nothing changes
        self.assertEqual(len(io.writes), n)
        self.assertIsNone(s.message)

    def test_the_value_field_sets_the_value_at_the_same_hue_and_chroma(self):
        s, io = make()
        s.state.value = (0.6, 0.08, 150.0)
        self.assertTrue(s.set_value_pct(40))
        self.assertAlmostEqual(value_of(s.value), 0.4, delta=0.002)
        self.assertAlmostEqual(s.value[2], 150.0)
        self.assertAlmostEqual(s.value_pct(), 40.0, delta=0.1)

    def test_match_offers_the_background_and_the_recent_colours_with_their_values(self):
        s, _ = make()
        s.choose_hex("#336699")
        items = s.match_items((65535, 65535, 65535))
        self.assertEqual(items[0][0], "Background colour")
        self.assertAlmostEqual(items[0][2], 1.0, places=3)
        self.assertEqual(items[1][0], "#336699")
        self.assertEqual(items[1][1], (51, 102, 153))
        self.assertAlmostEqual(items[1][2], 0.2126 * 0.2 + 0.7152 * 0.4 + 0.0722 * 0.6, places=3)
        self.assertEqual(len(s.match_items(None)), 1)  # no background to read
        s.match_value(items[0][2])
        self.assertAlmostEqual(value_of(s.value), 1.0, delta=0.003)

    def test_hold_value_keeps_the_value_across_a_hue_sweep(self):
        s, _ = make()
        s.state.value = (0.6, 0.1, 30.0)
        s.set_hold_value(True)
        target = value_of(s.value)
        s.begin()
        worst = 0
        for h in range(0, 360, 7):
            s.set_channel("oklch", 2, float(h))
            worst = max(worst, abs(value_of(s.value) - target))
        s.end()
        self.assertLess(worst, 0.005)

    def test_settings_round_trip(self):
        store = Store()
        s = session.Session(Io(), store)
        s.set_style("oklch")
        s.set_model("rgb")
        s.set_plane("ch")
        s.set_hold_value(True)
        s.set_hold_hue(True)
        s.set_copy_format("oklch")
        s.choose_hex("#123456")
        s.choose_hex("#abcdef")
        t = session.Session(Io(), store)
        self.assertEqual((t.style, t.model, t.plane, t.copy_format), ("oklch", "rgb", "ch", "oklch"))
        self.assertTrue(t.state.value_lock and t.state.hue_lock)
        self.assertEqual(t.recent, ["#abcdef", "#123456"])

    def test_settings_that_make_no_sense_are_ignored(self):
        store = Store(
            {
                ("ok_picker", "style"): "tabs",
                ("ok_picker", "model"): "lab",
                ("ok_picker", "plane"): "xy",
                ("ok_picker", "copy_format"): "pdf",
                ("ok_picker", "recent"): "#12,zzzzzz,#ABCDEF,#abcdef,#00ff00",
                ("ok_picker", "mode"): "hsl",
            }
        )  # v1's key
        s = session.Session(Io(), store)
        self.assertEqual((s.style, s.model, s.plane, s.copy_format), ("square", "hsb", "lc", "hex"))
        self.assertEqual(s.recent, ["#abcdef", "#00ff00"])
        self.assertFalse(s.state.value_lock)

    def test_the_notes_say_what_is_on_show(self):
        s, _ = make()
        self.assertEqual(s.notes(), [])
        s.set_model("cmyk")
        self.assertIn("Estimate", s.notes()[0])
        self.assertIn("flat plane", s.notes()[0])
        s.set_style("sliders")
        self.assertNotIn("flat plane", s.notes()[0])
        s.set_style("square")
        s.set_model("hsb")
        s.state.value = (0.6, 0.38, 30.0)
        self.assertIn("Outside sRGB", s.notes()[0])
        self.assertTrue(s.outside_srgb())
        s.use_srgb()
        self.assertFalse(s.outside_srgb())
        s.state.value = (0.0, 0.0, 30.0)
        s.set_hold_value(True)
        self.assertIn("Nothing to hold", s.notes()[-1])

    def test_area_and_plane_info(self):
        s, _ = make()
        s.set_model("rgb")
        a = s.area_info()
        self.assertEqual((a.kind, a.bar.label), ("rgb", "R"))
        self.assertIsNone(a.line)
        s.set_hold_value(True)
        s.state.value = (0.6, 0.1, 30.0)
        self.assertTrue(s.area_info().line)
        for model in ("hsb", "hsl", "oklch", "cmyk"):
            s.set_model(model)
            info = s.area_info()
            self.assertTrue(info.line, model)
            self.assertTrue(all(0 <= u <= 1 and 0 <= v <= 1 for u, v in info.line), model)
        s.set_model("hsl")
        w = s.area_info(wheel=True)
        self.assertEqual((w.kind, w.ring is not None, w.bar), ("hsl", True, None))
        for pid in ("lc", "ch", "hl"):
            s.set_plane(pid)
            p = s.plane_info()
            self.assertEqual(p.carrier, planes.PLANES[pid]["y"] == "l")
            self.assertIn("holding value", p.caption)
            self.assertEqual(bool(p.line), pid != "ch")

    def test_toggling_a_hold_does_not_touch_the_colour(self):
        s, io = make()
        s.set_hold_value(True)
        s.set_hold_hue(True)
        self.assertEqual(io.writes, [])


if __name__ == "__main__":
    unittest.main()
