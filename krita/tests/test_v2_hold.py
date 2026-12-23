"""The value lock's moves against Design Tools' hold.ts, and the picker state's behaviour."""

import unittest

from fx import Misses, rows, section
from ok_picker import hold, models, okcolor, value
from ok_picker.hold import Hold, PickerState

TOL = 1e-9


def H(d):
    return None if d is None else Hold(d["target"], d["s"], d["c"], tuple(d["last"]))


def hold_dict(h):
    return None if h is None else {"target": h.target, "s": h.s, "c": h.c, "last": h.last}


class MoveTests(unittest.TestCase):
    def run_moves(self, name, fn):
        m = Misses()
        for i, r in enumerate(section(name)):
            res = fn(r)
            m.check((name, i), (res.v, hold_dict(res.hold)), (r["v"], r["hold2"]), TOL)
        self.assertEqual(m.n, 0, m.report())

    def test_hsb_move(self):
        self.run_moves("hsbMove", lambda r: hold.hsb_move(H(r["hold"]), r["cur"], r["next"]))

    def test_hsl_move(self):
        self.run_moves("hslMove", lambda r: hold.hsl_move(H(r["hold"]), r["cur"], r["next"]))

    def test_oklch_move(self):
        self.run_moves("oklchMove", lambda r: hold.oklch_move(H(r["hold"]), tuple(r["cur"]), tuple(r["next"])))

    def test_project_move(self):
        self.run_moves("projectMove", lambda r: hold.project_move(H(r["hold"]), tuple(r["made"])))

    def test_capture_resolve_can_hold(self):
        m = Misses()
        for l, c, h, want in rows("capture"):
            m.check((l, c, h), hold_dict(hold.capture((l, c, h))), want, TOL)
        for r in section("resolve"):
            m.check(r["value"], hold_dict(hold.resolve(H(r["prev"]), tuple(r["value"]))), r["hold"], TOL)
        for t, ok in rows("canHold"):
            m.check(t, hold.can_hold(t), ok)
        self.assertEqual(m.n, 0, m.report())


class StateTests(unittest.TestCase):
    """PickerState has no counterpart to run in node (it is a React hook), so these hold it to what the lock promises."""

    def locked(self, o, **kw):
        return PickerState(o, value_lock=True, **kw)

    def test_value_is_held_through_a_hue_sweep_in_every_model(self):
        o = (0.6, 0.12, 40.0)
        want = value.value_of(o)
        for model, i, xs in (
            ("hsb", 0, range(0, 360, 15)),
            ("hsl", 0, range(0, 360, 15)),
            ("oklch", 2, range(0, 360, 15)),
            ("rgb", 0, range(0, 255, 20)),
            ("cmyk", 0, range(0, 100, 10)),
        ):
            st = self.locked(o)
            for x in xs:
                new = st.set_channel(model, i, x)
                self.assertAlmostEqual(value.value_of(new), want, delta=4e-3, msg=(model, x))
            self.assertAlmostEqual(st.target, want, delta=1e-12)

    def test_saturation_and_chroma_drags_hold_the_value(self):
        o = (0.55, 0.1, 250.0)
        want = value.value_of(o)
        for model, i, xs in (
            ("hsb", 1, range(0, 101, 10)),
            ("hsl", 1, range(0, 101, 10)),
            ("oklch", 1, [x / 100 for x in range(0, 40, 4)]),
        ):
            st = self.locked(o)
            for x in xs:
                self.assertAlmostEqual(value.value_of(st.set_channel(model, i, x)), want, delta=4e-3, msg=(model, x))

    def test_the_carrier_is_the_value_itself(self):
        st = self.locked((0.55, 0.1, 250.0))
        st.set_channel("hsb", 0, 100)
        o = st.set_channel("hsb", 2, 20)  # brightness: the value changes, outright
        self.assertAlmostEqual(models.hsb_of(o)[2], 20, delta=1e-6)
        self.assertAlmostEqual(st.target, value.value_of(o), delta=1e-9)  # and the new value is held from now on

    def test_an_outside_colour_is_a_new_target(self):
        st = self.locked((0.55, 0.1, 250.0))
        st.set_channel("hsb", 0, 100)
        st.set_external((0.8, 0.05, 90.0))
        self.assertAlmostEqual(st.target, value.value_of((0.8, 0.05, 90.0)), delta=1e-12)

    def test_unreachable_chroma_comes_back_when_the_hue_allows(self):
        st = self.locked(okcolor.fit_chroma((0.3, 0.3, 265.0)))
        base_c = st.value[1]
        st.set_channel("oklch", 1, 0.3)
        low = st.set_channel("oklch", 2, 100.0)  # yellow at a dark value: chroma gives way
        self.assertLess(low[1], base_c)
        back = st.set_channel("oklch", 2, 265.0)  # and returns on the way back
        self.assertGreater(back[1], low[1])

    def test_no_hold_at_black_and_white_and_with_the_lock_off(self):
        for o in ((0.0, 0.0, 10.0), (1.0, 0.0, 10.0)):
            st = self.locked(o)
            self.assertIsNone(st.target)
            new = st.set_channel("oklch", 2, 200.0)
            self.assertEqual(new[2], 200.0)
        st = PickerState((0.6, 0.12, 40.0))
        self.assertEqual(st.set_channel("oklch", 2, 90.0), (0.6, 0.12, 90.0))
        self.assertIsNone(st.target)

    def test_set_value_and_max_chroma(self):
        st = self.locked((0.6, 0.12, 40.0))
        o = st.set_value(0.3)
        self.assertAlmostEqual(value.value_of(o), 0.3, delta=2e-3)
        self.assertAlmostEqual(st.target, 0.3, delta=1e-12)
        m = st.max_chroma()
        self.assertTrue(okcolor.in_srgb_oklch(m))
        self.assertAlmostEqual(value.value_of(m), 0.3, delta=3e-3)
        self.assertGreaterEqual(m[1], o[1] - 1e-9)

    def test_fields_show_what_was_set_while_it_is_the_colour(self):
        st = PickerState((0.6, 0.0, 120.0))
        st.set_channel("hsb", 0, 200)  # a grey has no hue: the field keeps the one set
        self.assertEqual(st.values("hsb")[0], 200)
        st.set_external((0.9, 0.1, 10.0))
        self.assertNotEqual(st.values("hsb")[0], 200)

    def test_typed_chroma_is_capped_with_a_note(self):
        st = self.locked((0.3, 0.05, 265.0))
        st.set_channel("oklch", 1, 0.4, typed=True)
        self.assertTrue(st.note is None or st.note.startswith("Capped at"))
        st.set_channel("oklch", 2, 100.0)
        st.set_channel("oklch", 1, 0.4, typed=True)
        self.assertTrue(st.note and st.note.startswith("Capped at"), st.note)

    def test_areas_ride_the_value_line(self):
        for kind in ("hsb", "hsl", "rgb", "oklch"):
            st = self.locked((0.62, 0.08, 150.0))
            want = st.target
            for u, v in ((0.2, 0.3), (0.5, 0.8), (0.9, 0.1), (0.1, 0.9)):
                o = st.area_move(kind, u, v)
                if o is not None:
                    self.assertAlmostEqual(value.value_of(o), want, delta=4e-3, msg=(kind, u, v))

    def test_areas_without_the_lock_follow_the_pointer(self):
        st = PickerState((0.6, 0.1, 150.0))
        o = st.area_move("hsb", 0.5, 0.8)
        for got, want in zip(models.hsb_of(o)[1:], (50.0, 80.0)):
            self.assertAlmostEqual(got, want, delta=1e-9)
        r, g, b = models.rgb_of(st.area_move("rgb", 0.5, 0.25))
        self.assertEqual((g, b), (64, 128))
        o = st.area_move("oklch", 0.5, 0.4)
        self.assertAlmostEqual(o[0], 0.4, places=3)

    def test_planes_keep_the_fixed_channel_and_the_hue_lock(self):
        for pid in ("lc", "ch", "hl"):
            st = PickerState((0.6, 0.1, 150.0), hue_lock=True)
            o = st.plane_move(pid, 0.3, 0.7)
            self.assertEqual(o[2], 150.0)
        self.assertEqual(PickerState((0.6, 0.1, 150.0)).plane_move("ch", 0.5, 0.5)[0], 0.6)  # L stays
        self.assertEqual(PickerState((0.6, 0.1, 150.0)).plane_move("hl", 0.25, 0.5)[1], 0.1)  # C stays
        self.assertIsNone(PickerState((0.6, 0.1, 150.0), hue_lock=True).plane_key("ch", 1, 0))

    def test_channel_lock_reasons(self):
        st = self.locked((0.6, 0.1, 150.0), hue_lock=True)
        self.assertEqual(st.channel_lock("hsb", 2), "value")
        self.assertEqual(st.channel_lock("hsb", 0), "hue")
        self.assertEqual(st.channel_lock("oklch", 0), "value")
        self.assertIsNone(st.channel_lock("rgb", 0))


if __name__ == "__main__":
    unittest.main()
