import struct
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ok_picker import kritaio  # noqa: E402

LINEAR = "sRGB-elle-V2-g10.icc"


def f32(v):
    return struct.unpack("f", struct.pack("f", v))[0]


class FakeManagedColor:
    """The parts of Krita's ManagedColor that matter here, as libkis implements them: an unknown
    profile name falls back to the model's default (linear for 16 bit), integer RGBA is stored
    BGRA, setters truncate, getters hand back float32."""

    PROFILES = {kritaio.PROFILE, LINEAR}

    def __init__(self, model, depth, profile):
        self._model, self._depth = model, depth
        self._profile = profile if profile in self.PROFILES else LINEAR
        self._native = [0, 0, 0, 65535]  # B G R A, 16 bit

    def colorModel(self):
        return self._model

    def colorDepth(self):
        return self._depth

    def colorProfile(self):
        return self._profile

    def setComponents(self, values):
        self._native = [int(min(1.0, max(0.0, f32(v))) * 65535) for v in values]

    def components(self):
        return [f32(v / 65535) for v in self._native]

    def componentsOrdered(self):
        b, g, r, a = self.components()
        return [r, g, b, a]

    def setColorSpace(self, model, depth, profile):
        if (model, depth) != ("RGBA", "U16") or profile not in self.PROFILES:
            return False
        self._profile = profile
        return True


class FakeView:
    def __init__(self, color=None):
        self.color = color

    def setForeGroundColor(self, color):
        self.color = color

    def foregroundColor(self):
        return self.color


class KritaIoTests(unittest.TestCase):
    def setUp(self):
        self._saved = sys.modules.get("krita")
        sys.modules["krita"] = types.SimpleNamespace(ManagedColor=FakeManagedColor)

    def tearDown(self):
        if self._saved is None:
            del sys.modules["krita"]
        else:
            sys.modules["krita"] = self._saved

    def test_write_uses_the_srgb_profile_in_bgra_order_at_mid_bin(self):
        view = FakeView()
        self.assertTrue(kritaio.write_foreground(view, (65535, 0, 100)))
        color = view.color
        self.assertEqual(
            (color.colorModel(), color.colorDepth(), color.colorProfile()), ("RGBA", "U16", kritaio.PROFILE)
        )
        # native order is B G R A; the truncating setter lands on the written values
        self.assertEqual(color._native, [100, 0, 65535, 65535])

    def test_every_16_bit_value_survives_write_then_read(self):
        view = FakeView()
        for n in range(65536):
            kritaio.write_foreground(view, (n, 65535 - n, (n * 7) % 65536))
            self.assertEqual(kritaio.read_foreground(view), (n, 65535 - n, (n * 7) % 65536), n)

    def test_a_profile_that_falls_back_to_linear_is_refused(self):
        FakeManagedColor.PROFILES = {LINEAR}
        try:
            view = FakeView()
            self.assertFalse(kritaio.write_foreground(view, (1, 2, 3)))
            self.assertIsNone(view.color)
        finally:
            FakeManagedColor.PROFILES = {kritaio.PROFILE, LINEAR}

    def test_no_view_or_no_colour(self):
        self.assertFalse(kritaio.write_foreground(None, (1, 2, 3)))
        self.assertIsNone(kritaio.read_foreground(None))
        self.assertIsNone(kritaio.read_foreground(FakeView(None)))

    def test_read_turns_bgra_storage_into_rgb_order(self):
        # the fake stores B G R A, so these native values are blue 0, green 0.5, red 1 (the colour
        # conversion itself is Krita's, and is checked inside Krita by tests/krita)
        other = FakeManagedColor("RGBA", "U16", LINEAR)
        other.setComponents([0.0, 0.5, 1.0, 1.0])
        view = FakeView(other)
        self.assertEqual(kritaio.read_foreground(view), (65535, 32767, 0))

    def test_unconvertible_colour_reads_as_none(self):
        class Gray(FakeManagedColor):
            def setColorSpace(self, *args):
                return False

        self.assertIsNone(kritaio.read_foreground(FakeView(Gray("GRAYA", "U8", "x"))))


if __name__ == "__main__":
    unittest.main()
