"""The colour models the picker shows: HSB, HSL, RGB (0-255), an estimated CMYK and OKLCH.

A port of the model half of Design Tools' src/shared/color/picker.ts. Colours are OKLCH triples
(L 0..1, C, H degrees). A model's view is what the screen shows (the gamut-mapped sRGB), and a grey keeps
the hue you were on, since a grey has none of its own.
"""

import functools
import math

from . import okcolor
from .okcolor import GREY, display_rgb, js_round

# One channel of a model as the fields show it: label, max, unit.
MODEL_SPECS = {
    "hsb": (("H", 360, "°"), ("S", 100, "%"), ("B", 100, "%")),
    "hsl": (("H", 360, "°"), ("S", 100, "%"), ("L", 100, "%")),
    "rgb": (("R", 255, ""), ("G", 255, ""), ("B", 255, "")),
    "cmyk": (("C", 100, "%"), ("M", 100, "%"), ("Y", 100, "%"), ("K", 100, "%")),
    "oklch": (("L", 100, ""), ("C", 0.4, ""), ("H", 360, "°")),  # L reads 0-100 in the fields
}

# below this spread of the channels (0-1) the sRGB hue and saturation are float noise
FLAT = 1e-6


def keep_hue(o, hue):
    """A grey takes the hue you were on: its own is noise."""
    return (o[0], o[1], hue) if o[1] < GREY else tuple(o)


def same_colour(a, b):
    """The same colour as far as a picker can tell: the same hex, and for a grey the same stored hue,
    which the hex can't show (so an undone hue drag on a grey reads as a change)."""
    if okcolor.to_hex(a) != okcolor.to_hex(b):
        return False
    return (a[1] >= GREY and b[1] >= GREY) or abs(math.fmod(a[2] - b[2] + 540, 360) - 180) < 0.5


def hex_to_oklch(hex6):
    """'#rrggbb' (or 'rrggbb') to OKLCH; a grey has hue 0."""
    d = hex6.lstrip("#")
    return okcolor.to_oklch(*(int(d[i : i + 2], 16) / 255 for i in (0, 2, 4)))


def from_hex(hex6, hue):
    """A hex to OKLCH; a grey keeps `hue`, so the plane doesn't jump to red."""
    return keep_hue(hex_to_oklch(hex6), hue)


# ── RGB and CMYK ──


def rgb_of(o):
    """0-255 per channel: exactly what the hex readout shows."""
    return okcolor.rgb255(o)


def from_rgb255(rgb, hue):
    r, g, b = rgb
    return keep_hue(okcolor.to_oklch(r / 255, g / 255, b / 255, hue), hue)


def cmyk_of(o):
    """≈CMYK, 0-100 each: the naive formula on the sRGB colour, no ICC profile. Always label it an estimate."""
    r, g, b = display_rgb(o)
    k = 1 - max(r, g, b)
    if k >= 1:
        return (0, 0, 0, 100)

    def ink(v):
        return js_round((1 - v - k) / (1 - k) * 100)

    return (ink(r), ink(g), ink(b), js_round(k * 100))


def from_cmyk(cmyk, hue):
    """The inverse of cmyk_of's naive formula (0-100 each), through sRGB."""
    c, m, y, k = cmyk

    def ink(v):
        return (1 - v / 100) * (1 - k / 100)

    return keep_hue(okcolor.to_oklch(ink(c), ink(m), ink(y), hue), hue)


# ── HSB and HSL: the Square, Wheel and Sliders styles work in sRGB ──


def shown(o):
    """The sRGB colour the hex shows (gamut mapped), unrounded, so typed and dragged values stay put."""
    l, c, h = okcolor.to_srgb_gamut(o)
    return okcolor._clamp_rgb(okcolor.oklch_to_rgb(l, c, h))


@functools.lru_cache(maxsize=4096)
def lean_hue(h):
    """The OKLCH hue a near-grey of this HSB hue leans to."""
    return okcolor.to_oklch(*okcolor.hsv_to_rgb(h, 0.01, 1))[2]


def _from_red(h):
    return math.fmod(math.fmod(h - lean_hue(0), 360) + 360, 360)


@functools.lru_cache(maxsize=4096)
def hsb_hue(ok_hue):
    """The HSB hue a grey shows. A grey has no HSB hue of its own: this is the one its stored OKLCH hue
    stands for, so a grey made on the square opens where it was made."""
    if ok_hue == 0:  # a hue of exactly 0 was never chosen: it opens at red
        return 0.0
    want = _from_red(ok_hue)
    lo, hi = 0.0, 360.0
    for _ in range(32):
        m = (lo + hi) / 2
        if _from_red(lean_hue(m)) < want:
            lo = m
        else:
            hi = m
    return math.fmod((lo + hi) / 2, 360)


def _from_srgb_model(rgb, hue):
    return keep_hue(okcolor.to_oklch(*rgb), lean_hue(hue))


def _srgb_model(o, read):
    rgb = shown(o)
    h, s, third = read(*rgb)
    flat = max(rgb) - min(rgb) < FLAT
    return (hsb_hue(o[2]) if h is None or flat or o[1] < GREY else h, 0 if flat else s * 100, third * 100)


def hsb_of(o):
    """HSB (hue 0-360, S and B 0-100) of what the screen shows; a colour outside sRGB reads as its clipped colour."""
    return _srgb_model(o, okcolor.rgb_to_hsv)


def from_hsb(hsb):
    h, s, b = hsb
    return _from_srgb_model(okcolor.hsv_to_rgb(h, s / 100, b / 100), h)


def hsl_of(o):
    return _srgb_model(o, okcolor.rgb_to_hsl)


def from_hsl(hsl):
    h, s, l = hsl
    return _from_srgb_model(okcolor.hsl_to_rgb(h, s / 100, l / 100), h)


# ── the five models through one door ──


def read(model, o):
    """The model's numbers for a colour: HSB/HSL/RGB 0-255 as above, CMYK 0-100, OKLCH as (L 0-1, C, H)."""
    return {"hsb": hsb_of, "hsl": hsl_of, "rgb": rgb_of, "cmyk": cmyk_of, "oklch": lambda o: tuple(o)}[model](o)


def make(model, v, hue=0.0):
    """The colour a model's numbers make. RGB and CMYK greys keep `hue`; HSB and HSL take theirs from the HSB hue."""
    if model == "hsb":
        return from_hsb(v)
    if model == "hsl":
        return from_hsl(v)
    if model == "rgb":
        return from_rgb255(v, hue)
    if model == "cmyk":
        return from_cmyk(v, hue)
    return tuple(v)
