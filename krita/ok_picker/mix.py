"""Two colours mixed on screen (OKLab, or OKLCH round either way) or as paint, with a midpoint bias. Always inside sRGB."""

import math

from .km import colour_of, mix_curves, paint_of
from .okcolor import fit_chroma
from .space import clamp, from_oklab, to_oklab, turn_between, wrap

PATHS = (("lab", "OKLab"), ("short", "OKLCH, short hue"), ("long", "OKLCH, long hue"), ("paint", "Paint"))
MID_MIN, MID_MAX = 0.15, 0.85
_GREY = 1e-3  # below this chroma a hue is invisible, so the other end's hue steers


def bias(t, m):
    """t bent so that t = m lands on the middle of the mix."""
    k = math.log(0.5) / math.log(clamp(m, MID_MIN, MID_MAX))
    return clamp(t, 0, 1) ** k


def hue_turn(a, b, path):
    ha = b[2] if a[1] < _GREY else a[2]
    hb = ha if b[1] < _GREY else b[2]
    short = turn_between(ha, hb)
    return ha, short if path == "short" else short - 360 if short >= 0 else short + 360


def mix_at(a, b, t, path, m=0.5):
    """The colour `t` (0..1) of the way from a to b."""
    u = bias(t, m)
    if path == "lab":
        p, q = to_oklab(a), to_oklab(b)
        return fit_chroma(from_oklab([x + (y - x) * u for x, y in zip(p, q)], a[2] if a[1] >= b[1] else b[2]))
    h0, turn = hue_turn(a, b, path)
    return fit_chroma((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, wrap(h0 + turn * u)))


def mixer(a, b, path, m=0.5):
    """A function of t (0..1) for two ends."""
    if path != "paint":
        return lambda t: mix_at(a, b, t, path, m)
    pa, pb = paint_of(tuple(a)), paint_of(tuple(b))

    def at(t):
        u = bias(t, m)
        if u <= 0:
            return fit_chroma(a)
        if u >= 1:
            return fit_chroma(b)
        return fit_chroma(colour_of(mix_curves([(pa, 1 - u), (pb, u)])))

    return at


def steps_along(at, n):
    """n colours including both ends."""
    return [at(0 if n == 1 else i / (n - 1)) for i in range(n)]
