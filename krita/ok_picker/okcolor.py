"""sRGB, linear sRGB, OKLab and OKLCH maths, in plain Python.

The matrices and the sRGB transfer constants are copied digit for digit from culori 4.0.2
(src/lrgb and src/oklab), the library Design Tools uses, so the two agree to float noise.
Hue is in degrees, 0 <= h < 360. sRGB channels are gamma encoded, 0..1.
"""

import functools
import math

# Float slack of Design Tools' inSrgb: a colour that came from a hex counts as in gamut.
EPS = 1e-6
# Halvings of [0, 0.5] in max_chroma: 0.5 / 2**24 is 3e-8.
_BISECT_STEPS = 24
_MAX_C = 0.5


def srgb_to_linear(c):
    a = abs(c)
    if a <= 0.04045:
        return c / 12.92
    return math.copysign(((a + 0.055) / 1.055) ** 2.4, c)


def linear_to_srgb(c):
    a = abs(c)
    if a > 0.0031308:
        return math.copysign(1.055 * a ** (1 / 2.4) - 0.055, c)
    return c * 12.92


def linear_to_oklab(r, g, b):
    l = math.cbrt(0.412221469470763 * r + 0.5363325372617348 * g + 0.0514459932675022 * b)
    m = math.cbrt(0.2119034958178252 * r + 0.6806995506452344 * g + 0.1073969535369406 * b)
    s = math.cbrt(0.0883024591900564 * r + 0.2817188391361215 * g + 0.6299787016738222 * b)
    return (
        0.210454268309314 * l + 0.7936177747023054 * m - 0.0040720430116193 * s,
        1.9779985324311684 * l - 2.4285922420485799 * m + 0.450593709617411 * s,
        0.0259040424655478 * l + 0.7827717124575296 * m - 0.8086757549230774 * s,
    )


def oklab_to_linear(L, a, b):
    l = (L + 0.3963377773761749 * a + 0.2158037573099136 * b) ** 3
    m = (L - 0.1055613458156586 * a - 0.0638541728258133 * b) ** 3
    s = (L - 0.0894841775298119 * a - 1.2914855480194092 * b) ** 3
    return (
        4.0767416360759574 * l - 3.3077115392580616 * m + 0.2309699031821044 * s,
        -1.2684379732850317 * l + 2.6097573492876887 * m - 0.3413193760026573 * s,
        -0.0041960761386756 * l - 0.7034186179359362 * m + 1.7076146940746117 * s,
    )


def oklab_to_oklch(L, a, b, hue=0.0):
    """An achromatic colour has no hue of its own, so it takes `hue`."""
    c = math.sqrt(a * a + b * b)
    if not c:
        return L, c, hue
    return L, c, (math.atan2(b, a) * 180 / math.pi) % 360


def oklch_to_oklab(L, c, h):
    return L, c * math.cos(h / 180 * math.pi), c * math.sin(h / 180 * math.pi)


def oklch_to_srgb(L, c, h):
    """Gamma-encoded sRGB, not clamped: outside 0..1 when the colour is outside the gamut."""
    r, g, b = oklab_to_linear(*oklch_to_oklab(L, c, h))
    return linear_to_srgb(r), linear_to_srgb(g), linear_to_srgb(b)


def srgb_to_oklch(r, g, b, hue=0.0):
    """L is held to 0..1 like Design Tools' toOklch; a grey takes `hue`."""
    L, a, bb = linear_to_oklab(srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))
    if r == g == b:
        a = bb = 0.0
    L, c, h = oklab_to_oklch(L, a, bb, hue)
    return min(1.0, max(0.0, L)), c, h


def in_srgb(r, g, b):
    return all(-EPS <= v <= 1 + EPS for v in (r, g, b))


def max_chroma(L, h):
    """The largest chroma inside sRGB at this L and hue, by bisection.

    A constant-hue slice of sRGB is one run from the grey axis outwards, so the in-gamut chroma
    values are an interval from 0 and bisection finds its end (the same method as Design Tools).
    """
    lo, hi = 0.0, _MAX_C
    for _ in range(_BISECT_STEPS):
        mid = (lo + hi) / 2
        if in_srgb(*oklch_to_srgb(L, mid, h)):
            lo = mid
        else:
            hi = mid
    return lo


def clip_to_srgb(L, c, h):
    """(L, C, H) with C lowered until the colour is inside sRGB; L and H never move."""
    if in_srgb(*oklch_to_srgb(L, c, h)):
        return L, c, h
    return L, min(c, max_chroma(L, h)), h


# ---------------------------------------------------------------------------------------------
# v2: what Design Tools' src/shared/color/index.ts and picker.ts do with culori, ported.
# An "oklch triple" `o` is (L 0..1, C, H degrees) throughout, as in Design Tools.
# ---------------------------------------------------------------------------------------------

JND = 0.02  # CSS Color 4 gamut mapping: just-noticeable difference, in OKLab distance
GREY = 5e-4  # chroma below which a hue is noise (picker.ts GREY)


def js_round(x):
    """JavaScript's Math.round: halves go up (Python's round() goes to even)."""
    return math.floor(x + 0.5)


def clamp01(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def norm_hue(h):
    """culori's normalizeHue: fmod, then up by 360 when negative."""
    h = math.fmod(h, 360)
    return h + 360 if h < 0 else h


def oklch_to_lrgb(L, c, h):
    """Linear sRGB of an OKLCH colour, not clamped."""
    if c:
        a = c * math.cos(h / 180 * math.pi)
        b = c * math.sin(h / 180 * math.pi)
    else:
        a = b = 0.0
    return oklab_to_linear(L, a, b)


# Display P3 from linear sRGB: culori goes linear sRGB -> XYZ D65 -> linear P3; the product is one matrix.
_XYZ_OF_LRGB = (
    (0.4123907992659593, 0.357584339383878, 0.1804807884018343),
    (0.2126390058715102, 0.715168678767756, 0.0721923153607337),
    (0.0193308187155918, 0.119194779794626, 0.9505321522496607),
)
_P3_OF_XYZ = (
    (2.4934969119414263, -0.9313836179191242, -0.402710784450717),
    (-0.8294889695615749, 1.7626640603183465, 0.0236246858419436),
    (0.0358458302437845, -0.0761723892680418, 0.9568845240076871),
)
_P3_OF_LRGB = tuple(
    tuple(sum(_P3_OF_XYZ[i][k] * _XYZ_OF_LRGB[k][j] for k in range(3)) for j in range(3)) for i in range(3)
)


def _inv3(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return (
        ((e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det),
        ((f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det),
        ((d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det),
    )


_LRGB_OF_P3 = _inv3(_P3_OF_LRGB)


def _mul3(m, r, g, b):
    return (
        m[0][0] * r + m[0][1] * g + m[0][2] * b,
        m[1][0] * r + m[1][1] * g + m[1][2] * b,
        m[2][0] * r + m[2][1] * g + m[2][2] * b,
    )


def lrgb_to_p3_linear(r, g, b):
    return _mul3(_P3_OF_LRGB, r, g, b)


def p3_linear_to_lrgb(r, g, b):
    return _mul3(_LRGB_OF_P3, r, g, b)


@functools.lru_cache(maxsize=None)
def _bounds(tol):
    """The linear-light range whose gamma-encoded value lies in [-tol, 1 + tol] (the encode is monotone)."""
    return -tol / 12.92, srgb_to_linear(1 + tol)


def lin_in_srgb(r, g, b, tol=EPS):
    lo, hi = _bounds(tol)
    return lo <= r <= hi and lo <= g <= hi and lo <= b <= hi


def lin_in_p3(r, g, b, tol=EPS):
    lo, hi = _bounds(tol)
    pr, pg, pb = _mul3(_P3_OF_LRGB, r, g, b)
    return lo <= pr <= hi and lo <= pg <= hi and lo <= pb <= hi


def in_srgb_oklch(o, tol=EPS):
    """Design Tools' inSrgb: the colour's gamma-encoded sRGB channels all lie in [-tol, 1 + tol]."""
    return lin_in_srgb(*oklch_to_lrgb(*o), tol)


def in_p3_oklch(o, tol=EPS):
    return lin_in_p3(*oklch_to_lrgb(*o), tol)


@functools.lru_cache(maxsize=8192)
def max_chroma_dt(l, h, gamut="srgb"):
    """Design Tools' maxChroma: [0, 0.5] halved 15 times (it stops up to 1.5e-5 below the edge)."""
    inside = lin_in_srgb if gamut == "srgb" else lin_in_p3
    ca, sa = math.cos(h / 180 * math.pi), math.sin(h / 180 * math.pi)
    lo, hi = 0.0, 0.5
    for _ in range(15):
        m = (lo + hi) / 2
        if inside(*oklab_to_linear(l, m * ca, m * sa)):
            lo = m
        else:
            hi = m
    return lo


def _encode3(r, g, b):
    return linear_to_srgb(r), linear_to_srgb(g), linear_to_srgb(b)


def oklch_to_rgb(L, c, h):
    """Gamma-encoded sRGB of an OKLCH colour, not clamped (culori's converter('rgb'))."""
    return _encode3(*oklch_to_lrgb(L, c, h))


def _clamp_rgb(rgb):
    return (clamp01(rgb[0]), clamp01(rgb[1]), clamp01(rgb[2]))


def _displayable(rgb):
    return 0 <= rgb[0] <= 1 and 0 <= rgb[1] <= 1 and 0 <= rgb[2] <= 1


def _delta_ok(rgb, L, c, h):
    """OKLab distance between an sRGB colour and an OKLCH one (culori differenceEuclidean('oklab'))."""
    r, g, b = rgb
    l1, a1, b1 = linear_to_oklab(srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))
    if r == g == b:
        a1 = b1 = 0.0
    if c:
        a2, b2 = c * math.cos(h / 180 * math.pi), c * math.sin(h / 180 * math.pi)
    else:
        a2 = b2 = 0.0
    return math.sqrt((l1 - L) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2)


def display_rgb(o):
    """The sRGB colour a screen shows (CSS Color 4 gamut mapping, 0..1 per channel, unrounded).

    A line-for-line port of Design Tools' srgb() in index.ts, so to_hex matches byte for byte.
    """
    l, c, h = o
    if l >= 1:
        return (1.0, 1.0, 1.0)
    if l <= 0:
        return (0.0, 0.0, 0.0)
    cur = oklch_to_rgb(l, c, h)
    clipped = cur if _displayable(cur) else _clamp_rgb(cur)
    if _delta_ok(clipped, l, c, h) < JND:
        return clipped
    lo, hi, min_in_gamut = 0.0, c, True
    while hi - lo > 1e-4:
        mid = (lo + hi) / 2
        cur = oklch_to_rgb(l, mid, h)
        if min_in_gamut and _displayable(cur):
            lo = mid
            continue
        clipped = cur if _displayable(cur) else _clamp_rgb(cur)
        e = _delta_ok(clipped, l, mid, h)
        if e >= JND:
            hi = mid
        elif JND - e < 1e-4:
            return clipped
        else:
            min_in_gamut = False
            lo = mid
    return clipped


def to_hex(o):
    r, g, b = display_rgb(o)
    return "#%02x%02x%02x" % (js_round(clamp01(r) * 255), js_round(clamp01(g) * 255), js_round(clamp01(b) * 255))


def rgb255(o):
    """0-255 per channel: exactly what the hex readout shows."""
    return tuple(js_round(clamp01(v) * 255) for v in display_rgb(o))


def to_oklch(r, g, b, hue=0.0):
    """Design Tools' toOklch of an sRGB colour (0..1 channels, may lie outside): L held to 0..1, a grey takes `hue`."""
    return srgb_to_oklch(r, g, b, hue)


def to_srgb_gamut(o):
    """Design Tools' toSrgbGamut: the colour itself when it is inside sRGB, else the CSS-mapped one."""
    if in_srgb_oklch(o):
        return tuple(o)
    return to_oklch(*display_rgb(o), o[2])


def fit_chroma(o):
    """The same L and H with as much of the chroma as sRGB can show (palette/space.ts fitChroma)."""
    l, c, h = o
    if in_srgb_oklch(o):
        return (l, c, h)
    lo, hi = 0.0, c
    while hi - lo > 1e-5:
        mid = (lo + hi) / 2
        if in_srgb_oklch((l, mid, h)):
            lo = mid
        else:
            hi = mid
    return (l, lo, h)


def p3_encoded(o):
    """Display P3 (gamma-encoded, not clamped) of an OKLCH colour."""
    return _encode3(*lrgb_to_p3_linear(*oklch_to_lrgb(*o)))


def oklab_of(o):
    """(L, a, b) of an OKLCH colour."""
    L, c, h = o
    if c:
        return (L, c * math.cos(h / 180 * math.pi), c * math.sin(h / 180 * math.pi))
    return (L, 0.0, 0.0)


# sRGB-model conversions, ports of culori's hsv, hsl and hwb (hue None for a grey)


def _hue_of(r, g, b, M, m):
    if M - m == 0:
        return None
    if M == r:
        return ((g - b) / (M - m) + (6 if g < b else 0)) * 60
    if M == g:
        return ((b - r) / (M - m) + 2) * 60
    return ((r - g) / (M - m) + 4) * 60


def rgb_to_hsv(r, g, b):
    M, m = max(r, g, b), min(r, g, b)
    return _hue_of(r, g, b, M, m), (0.0 if M == 0 else 1 - m / M), M


def rgb_to_hsl(r, g, b):
    M, m = max(r, g, b), min(r, g, b)
    return _hue_of(r, g, b, M, m), (0.0 if M == m else (M - m) / (1 - abs(M + m - 1))), 0.5 * (M + m)


def hsv_to_rgb(h, s, v):
    h = norm_hue(0 if h is None else h)
    f = abs((h / 60) % 2 - 1)
    return (
        (v, v * (1 - s * f), v * (1 - s)),
        (v * (1 - s * f), v, v * (1 - s)),
        (v * (1 - s), v, v * (1 - s * f)),
        (v * (1 - s), v * (1 - s * f), v),
        (v * (1 - s * f), v * (1 - s), v),
        (v, v * (1 - s), v * (1 - s * f)),
    )[min(5, math.floor(h / 60))]


def hsl_to_rgb(h, s, l):
    h = norm_hue(0 if h is None else h)
    m1 = l + s * (l if l < 0.5 else 1 - l)
    m2 = m1 - (m1 - l) * 2 * abs((h / 60) % 2 - 1)
    n = 2 * l - m1
    return ((m1, m2, n), (m2, m1, n), (n, m1, m2), (n, m2, m1), (m2, n, m1), (m1, n, m2))[min(5, math.floor(h / 60))]


def hwb_to_rgb(h, w, b):
    if w + b > 1:
        s = w + b
        w /= s
        b /= s
    return hsv_to_rgb(h, 1 if b == 1 else 1 - w / (1 - b), 1 - b)
