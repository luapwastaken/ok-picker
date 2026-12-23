"""The Square's areas, one per colour model (as Photoshop's picker does): two components of the model across
and up, the third on a bar. HSB is saturation by brightness and HSL saturation by lightness (hue on the bar),
RGB is blue across and green up with red on the bar, OKLCH is the L by C plane (planes.py) at the hue, and
CMYK has no honest flat plane so it keeps HSB's.

Ports of Design Tools' src/shared/color/area.ts and the area parts of src/renderer/ui/pickerModels.ts.
Positions are (u, v), each 0..1 from the left and from the BOTTOM of the area. A colour's `vals` are its
model's numbers as models.py reads them (HSB and HSL: H 0-360, S and B or L 0-100; RGB: 0-255).
"""

from . import okcolor, planes
from .fast import LUMA
from .value import hsb_hold, hsl_hold

AREA_KINDS = ("hsb", "hsl", "rgb", "oklch")
# what the bar below each area holds
BAR = {"hsb": "H", "hsl": "H", "rgb": "R", "oklch": "H"}


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def area_kind(model, wheel=False):
    """The area a model's Square shows; the Wheel's inner square is HSB's or HSL's (the rest keep HSB's)."""
    if wheel:
        return "hsl" if model == "hsl" else "hsb"
    return {"hsb": "hsb", "hsl": "hsl", "rgb": "rgb", "cmyk": "hsb", "oklch": "oklch"}[model]


# ── RGB ──


def rgb_at(r, x, y):
    """The colour at a point of the RGB area at red `r`: blue across (x, 0..1), green up (y, 0..1)."""
    return (r, okcolor.js_round(y * 255), okcolor.js_round(x * 255))


def rgb_pos(rgb):
    """The point of the RGB area a colour stands at: (x, y), 0..1."""
    return (rgb[2] / 255, rgb[1] / 255)


def _reach(target, r):
    """Where blue is allowed to run along the value line at red `r` (0-255), as 0..1 of the area's width:
    value = 0.2126 R + 0.7152 G + 0.0722 B is a straight line in (B, G), and the square clips it.
    None where no colour at this red has the value."""
    rest = target - LUMA[0] * (r / 255)
    lo = max(0, (rest - LUMA[1]) / LUMA[2])
    hi = min(1, rest / LUMA[2])
    return (lo, max(lo, hi)) if lo <= hi + 1e-9 else None


def rgb_line(target, r):
    """The RGB area's iso-value line at red `r` (0-255): its two ends as (x, y) (0..1, y up), or None."""
    span = _reach(target, r)
    if not span:
        return None

    def at(x):
        return (x, clamp((target - LUMA[0] * (r / 255) - LUMA[2] * x) / LUMA[1], 0, 1))

    return (at(span[0]), at(span[1]))


def rgb_on_line(target, r, x):
    """The colour on that line at blue `x` (0..1; clamped to where the line is): the drag rides it."""
    span = _reach(target, r)
    if not span:
        return None
    bx = clamp(x, span[0], span[1])
    return rgb_at(r, bx, clamp((target - LUMA[0] * (r / 255) - LUMA[2] * bx) / LUMA[1], 0, 1))


# ── HSB and HSL ──


def hsl_line(target, h, n=24):
    """The HSL area's iso-value line at hue `h`: (saturation, lightness) in 0-100, from S 0 to S 100."""
    return [((100 * i) / n, hsl_hold(target, h, (100 * i) / n)) for i in range(n + 1)]


def hsb_line(target, h, n=24):
    """The HSB area's iso-value line at hue `h`: (saturation, brightness) in 0-100, from S 0 out to the most
    saturation that keeps the value (brightness runs out at 100)."""
    top = hsb_hold(target, h, 100)[0]
    return [(top * i / n, hsb_hold(target, h, top * i / n)[1]) for i in range(n + 1)]


def line_unit_box(pts):
    """A 0-100 box line as (u, v) 0..1 from the left and bottom."""
    return [(x / 100, y / 100) for x, y in pts]


def area_line(kind, target, vals, value, axis=None):
    """The value lock's iso-value line over an area, as (u, v) points 0..1 (v up). `vals` is the colour in the
    area's model and `value` the colour itself (the hue of the OKLCH area comes from it). None where the line
    has nothing (RGB at a red no colour has the value at)."""
    if kind == "hsb":
        return line_unit_box(hsb_line(target, vals[0]))
    if kind == "hsl":
        return line_unit_box(hsl_line(target, vals[0]))
    if kind == "rgb":
        ends = rgb_line(target, vals[0])
        return list(ends) if ends else None
    h = planes.plane_hue(value[2])
    axis = planes.plane_axis(h) if axis is None else axis
    return [(x / 100, 1 - y / 100) for x, y in planes.lc_contour(target, h, 100, 100, axis)]


# ── position <-> colour ──


def area_point(kind, vals, value, axis=None):
    """Where the colour sits on its area: (u, v), clamped to 0..1."""
    if kind in ("hsb", "hsl"):
        return (vals[1] / 100, vals[2] / 100)
    if kind == "rgb":
        return rgb_pos(vals)
    h = planes.plane_hue(value[2])
    u, v = planes.plane_point("lc", value, planes.plane_axis(h) if axis is None else axis)
    return (clamp(u, 0, 1), clamp(v, 0, 1))


def round_to(v, precision):
    f = 10**precision
    return okcolor.js_round(v * f) / f or 0.0  # no -0


def area_colour(kind, u, v, vals, value, held=False, axis=None):
    """The colour a pointer at (u, v) asks for, as the area's own numbers, before any value hold.

    HSB and HSL: (H kept, S, B or L) rounded to 0.1 (held to a value, only S comes from the pointer and the
    third stays for the hold to solve). RGB: (R kept, G, B) in 0-255. OKLCH: (L, C, H kept), L and C rounded to
    0.001 (held, L stays: L carries the value)."""
    if kind in ("hsb", "hsl"):
        return (vals[0], round_to(u * 100, 1), vals[2] if held else round_to(v * 100, 1))
    if kind == "rgb":
        return rgb_at(vals[0], u, v)
    h = planes.plane_hue(value[2])
    at = planes.plane_colour("lc", u, v, value, planes.plane_axis(h) if axis is None else axis)
    return (value[0] if held else round_to(at[0], 3), round_to(at[1], 3), value[2])


# ── the area as a grid of colours ──


def _hsb_rgb(h, s, v):
    return okcolor.hsv_to_rgb(h, s, v)


def _hsl_rgb(h, s, l):
    return okcolor.hsl_to_rgb(h, s, l)


def area_grid(kind, ref, w, rows, axis=None):
    """The area as a w x rows grid of opaque RGBA bytes (top row first), at the area's third component.

    `ref` is the hue (HSB, HSL; degrees), the red (RGB; 0-255) or the colour (OKLCH, drawn by
    planes.lc_art, which also carries the gamut edges). Returns (bytearray, edges) where edges is None
    except for OKLCH."""
    if kind == "oklch":
        art = planes.lc_art(
            planes.plane_hue(ref[2]), w, rows, axis if axis is not None else planes.plane_axis(planes.plane_hue(ref[2]))
        )
        return art.px, art
    px = bytearray(b"\xff") * (w * rows * 4)
    for y in range(rows):
        up = 1 - (y + 0.5) / rows
        for x in range(w):
            across = (x + 0.5) / w
            if kind == "hsb":
                rgb = _hsb_rgb(ref, across, up)
            elif kind == "hsl":
                rgb = _hsl_rgb(ref, across, up)
            else:
                rgb = (ref / 255, up, across)
            i = (y * w + x) * 4
            px[i], px[i + 1], px[i + 2] = (okcolor.js_round(okcolor.clamp01(c) * 255) for c in rgb)
    return px, None


def hue_bar(n=7):
    """The hue bar's stops: the pure HSB hues 60 degrees apart, between which the hue runs linearly in sRGB.
    A list of (position 0..1, (r, g, b) 0-255)."""
    out = []
    for i in range(n):
        h = i * 360 / (n - 1)
        out.append(
            (i / (n - 1), tuple(okcolor.js_round(okcolor.clamp01(c) * 255) for c in okcolor.hsv_to_rgb(h, 1, 1)))
        )
    return out
