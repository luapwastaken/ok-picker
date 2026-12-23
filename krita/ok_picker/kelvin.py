"""Colour temperature as a light colour and back (Design Tools' src/shared/color/kelvin.ts): a blackbody's spectrum through
an analytic fit of the CIE observer, over 6500 K's, so 6500 K is neutral as renderers have it."""

import functools
import math

from .okcolor import fit_chroma, js_round
from .space import clamp, from_linear, to_oklab

KELVIN_MIN, KELVIN_MAX, NEUTRAL = 1000, 12000, 6500
_C2 = 1.4388e-2  # Planck's second radiation constant, m K


def lobe(x, mu, below, above):
    """A gaussian that is wider on one side of its peak."""
    t = (x - mu) / (below if x < mu else above)
    return math.exp(-0.5 * t * t)


def observer(w):
    """CIE 1931 x, y, z at a wavelength in nm: Wyman, Sloan and Shirley's fit (2013)."""
    return (
        1.056 * lobe(w, 599.8, 37.9, 31.0) + 0.362 * lobe(w, 442.0, 16.0, 26.7) - 0.065 * lobe(w, 501.1, 20.4, 26.2),
        0.821 * lobe(w, 568.8, 46.9, 40.5) + 0.286 * lobe(w, 530.9, 16.3, 31.1),
        1.217 * lobe(w, 437.0, 11.8, 36.0) + 0.681 * lobe(w, 459.0, 26.0, 13.8),
    )


_WAVES = [(w * 1e-9, (w * 1e-9) ** -5, observer(w)) for w in range(380, 781, 5)]


@functools.lru_cache(maxsize=None)
def _blackbody(k):
    X = Y = Z = 0.0
    for m, m5, (x, y, z) in _WAVES:
        b = m5 / math.expm1(_C2 / (m * k))
        X += b * x
        Y += b * y
        Z += b * z
    return (
        (3.2406 * X - 1.5372 * Y - 0.4986 * Z) / Y,
        (-0.9689 * X + 1.8758 * Y + 0.0415 * Z) / Y,
        (0.0557 * X - 0.204 * Y + 1.057 * Z) / Y,
    )


def kelvin_to_colour(k, l=0.9):
    """The light colour of `k` kelvin at lightness `l`; chroma gives way where sRGB cannot show it."""
    t = clamp(k, KELVIN_MIN, KELVIN_MAX)
    r, g, b = (max(0, v / w) for v, w in zip(_blackbody(t), _blackbody(NEUTRAL)))
    want = l**3  # the luminance of a grey of lightness l, so the chroma read off is the chroma at that lightness
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    _, c, h = from_linear(r * want / y, g * want / y, b * want / y)
    return fit_chroma((l, c, 0 if c < 1e-4 else h))


@functools.lru_cache(maxsize=256)
def colour_to_kelvin(o):
    """The kelvin whose blackbody colour, at the colour's own lightness, is nearest."""
    _, pa, pb = to_oklab(o)

    def away(k):
        _, qa, qb = to_oklab(kelvin_to_colour(k, o[0]))
        return math.hypot(pa - qa, pb - qb)

    best = min(range(KELVIN_MIN, KELVIN_MAX + 1, 50), key=away)
    lo, hi = max(KELVIN_MIN, best - 50), min(KELVIN_MAX, best + 50)
    for _ in range(20):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if away(m1) < away(m2):
            hi = m2
        else:
            lo = m1
    return js_round((lo + hi) / 2)
