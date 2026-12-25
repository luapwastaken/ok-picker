"""Independent colour maths for the verifier: Ottosson's published OKLab matrices (not culori's digits, not the
plugin's code), so a shared mistake cannot hide. Pure Python."""

import math

M1 = (
    (0.4122214708, 0.5363325363, 0.0514459929),
    (0.2119034982, 0.6806995451, 0.1073969566),
    (0.0883024619, 0.2817188376, 0.6299787005),
)
M2 = (
    (0.2104542553, 0.7936177850, -0.0040720468),
    (1.9779984951, -2.4285922050, 0.4505937099),
    (0.0259040371, 0.7827717662, -0.8086757660),
)


def s2l(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def l2s(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def cbrt(x):
    return math.copysign(abs(x) ** (1 / 3), x)


def srgb_to_oklab(rgb):
    lin = [s2l(c) for c in rgb]
    lms = [cbrt(sum(m * c for m, c in zip(row, lin))) for row in M1]
    return tuple(sum(m * c for m, c in zip(row, lms)) for row in M2)


def srgb_to_oklch(rgb):
    L, a, b = srgb_to_oklab(rgb)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def oklch_to_linear(L, c, h):
    a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )


def contrast(a, b):
    """WCAG's contrast of two sRGB colours: 1 to 21."""
    low, high = sorted(sum(m * s2l(v) for m, v in zip((0.2126, 0.7152, 0.0722), rgb)) for rgb in (a, b))
    return (high + 0.05) / (low + 0.05)


def in_gamut(L, c, h, eps=1e-9):
    return all(-eps <= v <= 1 + eps for v in oklch_to_linear(L, c, h))


def max_chroma(L, h):
    """Widest in-sRGB chroma at (L, h): 45 bisection steps on linear light (exact to ~1e-14)."""
    lo, hi = 0.0, 0.5
    for _ in range(45):
        mid = (lo + hi) / 2
        if in_gamut(L, mid, h):
            lo = mid
        else:
            hi = mid
    return lo


def hue_gap(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)
