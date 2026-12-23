"""A colour as text, in the formats the picker's Copy as menu offers (Design Tools' src/shared/color/format.ts).

The sRGB formats print what the screen shows (the hex); OKLCH, OKLab and Display P3 keep the colour itself.
Each number is the shortest that reads back as the same hex, so a copy pasted anywhere lands where it was copied.
"""

from . import okcolor
from .jsnum import num
from .css_colour import parse_css

COPY_FORMATS = (
    ("hex", "Hex"),
    ("rgb", "RGB"),
    ("rgb255", "RGB 0\u2013255"),
    ("hsl", "HSL"),
    ("oklch", "OKLCH"),
    ("oklab", "OKLab"),
    ("p3", "Display P3"),
    ("linear", "Linear RGB 0\u20131"),
    ("ae", "After Effects"),
)

# fewest decimals first; the last rung is the raw number
_LADDER = (0, 1, 2, 3, 4, 5, 6, 8)


def _shortest(o, make, start=0):
    """The first text from `make` (given a number of decimals) that reads back as the same hex, and as sRGB where `o` is."""
    hex6 = okcolor.to_hex(o)
    was_in = okcolor.in_srgb_oklch(o, 1e-4)
    for dp in _LADDER:
        if dp < start:
            continue
        text = make(dp)
        back = parse_css(text)
        if back and okcolor.to_hex(back) == hex6 and (not was_in or okcolor.in_srgb_oklch(back, 1e-4)):
            return text
    # nothing reads back as this hex (a colour past what the format holds, P3 clips it): 5 places is as exact as the format
    # can be
    return make(5)


def _hsl_of_hex(hex6):
    r, g, b = (int(hex6[i : i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, l = okcolor.rgb_to_hsl(r, g, b)
    return (0 if h is None else h), s, l


def format_colour(o, fmt):
    """The colour as text in this format (one of the ids in COPY_FORMATS); the hex is upper case, as the field shows it."""
    shown = okcolor.to_hex(o)
    if fmt == "hex":
        return shown.upper()
    if fmt == "rgb":
        return "rgb(%s)" % " ".join(str(v) for v in okcolor.rgb255(o))
    if fmt == "rgb255":
        return ", ".join(str(v) for v in okcolor.rgb255(o))
    if fmt == "hsl":
        h, s, l = _hsl_of_hex(shown)
        return _shortest(o, lambda dp: f"hsl({num(h, dp)} {num(s * 100, dp)}% {num(l * 100, dp)}%)")
    if fmt == "oklch":
        # oklch.com's order: L and C to 3 places, H to 1, then more only while the hex would move
        return _shortest(o, lambda dp: f"oklch({num(o[0], dp)} {num(o[1], dp)} {num(o[2], max(0, dp - 2))})", 3)
    if fmt == "oklab":
        l, a, b = okcolor.oklab_of(o)
        return _shortest(o, lambda dp: f"oklab({num(l, dp)} {num(a, dp)} {num(b, dp)})", 3)
    if fmt == "p3":
        r, g, b = (min(1.0, max(0.0, v)) for v in okcolor.p3_encoded(o))
        return _shortest(o, lambda dp: f"color(display-p3 {num(r, dp)} {num(g, dp)} {num(b, dp)})", 3)
    if fmt == "linear":
        return ", ".join(
            num(okcolor.srgb_to_linear(v / 255), 5) for v in (int(shown[i : i + 2], 16) for i in (1, 3, 5))
        )
    if fmt == "ae":
        return "[" + ", ".join([num(v / 255, 4) for v in okcolor.rgb255(o)] + ["1"]) + "]"
    raise ValueError(fmt)
