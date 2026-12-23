"""Value: the grey a colour becomes when the picture is greyed, which is what a painter judges form by.

A port of Design Tools' src/shared/color/value.ts. One measure for the value lock and every value check:
Rec. 709 luma of the gamma-encoded sRGB the screen shows, 0..1 (not OKLCH L: at one L a saturated magenta
and yellow sit up to a quarter of the scale apart in grey).
"""

import math

from . import fast, okcolor
from .fast import LUMA

clamp01 = okcolor.clamp01


def _luma(r, g, b):
    return LUMA[0] * r + LUMA[1] * g + LUMA[2] * b


def value_of(o):
    """The value of what the screen shows, 0 (black) to 1 (white)."""
    return _luma(*okcolor.display_rgb(o))


def grey_of(v, hue=0.0):
    """The grey whose value is `v`: an sRGB grey has R = G = B = v. `hue` is kept for the picker."""
    x = clamp01(v)
    return (okcolor.to_oklch(x, x, x)[0], 0, hue)


def _solve_l(t, c, h):
    """L at chroma c and hue h whose value is t: 32 halvings of [0, 1] where value_of(L) < t (value rises with L)."""
    return fast.bisect_root(lambda l: value_of((l, c, h)) - t, 32)


def hold_value(target, c, h):
    """The colour at chroma `c` and hue `h` whose value is `target`: (L, C, H).

    At a fixed chroma and hue, value rises with L, so L is found by bisection. Where no L inside sRGB reaches
    the target at that chroma, chroma gives way and L is solved again: the value is what is held.
    """
    t = clamp01(target)
    if t <= 0:
        return (0.0, 0.0, h)
    if t >= 1:
        return (1.0, 0.0, h)
    cc = max(0.0, c)
    l = _solve_l(t, cc, h)
    if okcolor.in_srgb_oklch((l, cc, h)):
        return (l, cc, h)
    # past the most chroma sRGB has at this value, chroma gives way: to that edge, which bisection finds exactly
    edge = fast.held_edge(t, h)[0]
    le = _solve_l(t, edge, h)
    # The last solve may leave a hair outside: then step chroma in and solve L again, so the value holds. Both
    # checks ask sRGB directly, not max_chroma: at the blue corner (h about 264) the in-gamut chroma at one L is
    # not one run out from grey, so its bisection can cut a colour that is inside.
    for _ in range(40):
        if okcolor.in_srgb_oklch((le, edge, h)):
            break
        edge *= 0.995
        le = _solve_l(t, edge, h)
    return (le, edge, h)


def pure_luma(h):
    """Rec. 709 luma of the pure HSB hue `h` (S and B 100%), 0..1."""

    def k(n):
        return math.fmod(n + h / 60, 6)

    def f(n):
        kn = k(n)
        return 1 - max(0, min(kn, 4 - kn, 1))

    return _luma(f(5), f(3), f(1))


def hsb_hold(target, h, s):
    """HSB saturation and brightness (0-100) at HSB hue `h` with this value, keeping saturation `s` where it can.

    In HSB, value = B * (1 - S * (1 - pure_luma(h))) exactly; where B would pass 100, saturation gives way.
    """
    t = clamp01(target)
    p = pure_luma(h)
    sat = clamp01(s / 100)
    b = t / (1 - sat * (1 - p))
    if b <= 1:
        return (sat * 100, b * 100)
    return (0.0 if p >= 1 else clamp01((1 - t) / (1 - p)) * 100, 100.0)


def _hsl_luma(h, s, l):
    a = s * min(l, 1 - l)

    def f(n):
        k = math.fmod(n + h / 30, 12)
        return l - a * max(-1, min(k - 3, 9 - k, 1))

    return _luma(f(0), f(8), f(4))


def hsl_hold(target, h, s):
    """HSL lightness (0-100) at HSL hue `h` and saturation `s` (0-100) with this value.

    Value runs from 0 at L 0 to 1 at L 100 and never falls between, so every value is reachable and
    saturation never gives way (unlike HSB).
    """
    t = clamp01(target)
    lo, hi = 0.0, 1.0
    s = s / 100
    for _ in range(32):
        m = (lo + hi) / 2
        if _hsl_luma(h, s, m) < t:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2 * 100
