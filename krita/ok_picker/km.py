"""Kubelka-Munk paint mixing (Design Tools' src/shared/paint/km.ts and pigments.ts). Paint doesn't mix like light: each
pigment absorbs (K) and scatters (S) differently at every wavelength, and only mixing those spectra makes yellow and blue
a green. 380-730 nm every 10 nm; no data tables."""

import functools
import math
from collections import namedtuple

from .kelvin import observer
from .models import hex_to_oklch
from .space import from_linear, linear_hex, smooth

BANDS = 36
_WAVES = [380 + 10 * i for i in range(BANDS)]
_LO, _HI = 0.015, 0.985
_EPS = 1e-4  # keeps K/S finite at both ends
_FIT = 4  # correction rounds: the bases don't integrate to exactly their RGB

Paint = namedtuple("Paint", "K S")
# tint: how hard it pushes a mix; opacity: 0 a glaze .. 1 full cover
Pigment = namedtuple("Pigment", "id name oklch tint opacity")


def _to_linear():
    rows = ((3.2406, -1.5372, -0.4986), (-0.9689, 1.8758, 0.0415), (0.0557, -0.204, 1.057))
    cmf = [observer(w) for w in _WAVES]
    out = []
    for row in rows:
        w = [row[0] * x + row[1] * y + row[2] * z for x, y, z in cmf]
        white = sum(w)
        out.append([v / white for v in w])
    return out


_WR, _WG, _WB = _to_linear()


def _linear_of(R):
    r = g = b = 0.0
    for wr, wg, wb, v in zip(_WR, _WG, _WB, R):
        r += wr * v
        g += wg * v
        b += wb * v
    return r, g, b


def _curve(fn):
    return [_LO + (_HI - _LO) * fn(w) for w in _WAVES]


_WHITE = _curve(lambda l: 1)
_RED = _curve(lambda l: smooth(560, 610, l))
_GREEN = _curve(lambda l: smooth(475, 515, l) * (1 - smooth(580, 620, l)))
_BLUE = _curve(lambda l: 1 - smooth(455, 500, l))
_YELLOW = _curve(lambda l: smooth(460, 505, l))
_CYAN = _curve(lambda l: 1 - smooth(565, 610, l))
_MAGENTA = _curve(lambda l: max(1 - smooth(470, 515, l), smooth(585, 625, l)))


def _smits(r, g, b):
    """White, one secondary (over the two channels above the least) and one primary (the one on top)."""
    low = min(r, g, b)
    if r == low:
        second, w2, first, w1 = _CYAN, min(g, b) - r, _BLUE if g <= b else _GREEN, abs(b - g)
    elif g == low:
        second, w2, first, w1 = _MAGENTA, min(r, b) - g, _BLUE if r <= b else _RED, abs(b - r)
    else:
        second, w2, first, w1 = _YELLOW, min(r, g) - b, _GREEN if r <= g else _RED, abs(g - r)
    return [min(1 - _EPS, max(_EPS, low * w + w2 * s + w1 * p)) for w, s, p in zip(_WHITE, second, first)]


def reflectance(o):
    """The reflectance curve of a colour as the screen shows it, so a paint alone mixes back to its own colour."""
    want = linear_hex(o)
    R = _smits(*want)
    aim = want
    for _ in range(_FIT):
        got = _linear_of(R)
        aim = tuple(v + w - g for v, w, g in zip(aim, want, got))
        R = _smits(*aim)
    return R


@functools.lru_cache(maxsize=64)
def paint_of(o, tint=1, opacity=0.6):
    """One unit of a paint of this colour. Tint and opacity scale K and S together, so a paint alone keeps its colour."""
    s = tint * (0.12 + 0.88 * opacity)
    return Paint(tuple((1 - r) * (1 - r) / (2 * r) * s for r in reflectance(o)), (s,) * BANDS)


def mix_curves(parts):
    """(paint, amount) pairs mixed by amount (any scale): one unit of the mix."""
    total = sum(max(0, a) for _, a in parts)
    if total <= 0:
        return Paint((0.0,) * BANDS, (1.0,) * BANDS)  # nothing: bare white paper
    shares = [(p, max(0, a) / total) for p, a in parts]
    return Paint(
        [sum(a * p.K[i] for p, a in shares) for i in range(BANDS)],
        [sum(a * p.S[i] for p, a in shares) for i in range(BANDS)],
    )


def colour_of_ks(K, S):
    """The colour of a mix at full cover: K and S on any one scale."""
    R = []
    for k, s in zip(K, S):
        q = (k if k > 0 else 0) / (s if s > 1e-9 else 1e-9)
        R.append(1 + q - math.sqrt(q * q + 2 * q))
    return from_linear(*_linear_of(R))


def colour_of(paint):
    return colour_of_ks(paint.K, paint.S)


PIGMENTS = tuple(
    Pigment(i, n, hex_to_oklch(h), t, op)
    for i, n, h, t, op in (
        ("tiwhite", "Titanium White", "#f4f4ef", 8.4, 1.0),
        ("cadyellow", "Cadmium Yellow", "#ffb000", 1.7, 0.92),
        ("hansa", "Hansa Yellow", "#f7d000", 1.9, 0.4),
        ("yochre", "Yellow Ochre", "#c08a25", 1.3, 0.82),
        ("cadred", "Cadmium Red", "#e02e1f", 1.8, 0.9),
        ("alizarin", "Alizarin Crimson", "#8a1c2b", 3.4, 0.2),
        ("bsienna", "Burnt Sienna", "#7c3a1d", 1.7, 0.55),
        ("rumber", "Raw Umber", "#4d3d2b", 1.4, 0.58),
        ("ultra", "Ultramarine Blue", "#26358c", 2.2, 0.3),
        ("phthaloB", "Phthalo Blue", "#0e3f63", 5.5, 0.25),
        ("phthaloG", "Phthalo Green", "#0c5a48", 5.0, 0.25),
        ("viridian", "Viridian", "#2f8163", 1.7, 0.35),
        ("dioxazine", "Dioxazine Purple", "#34215c", 3.4, 0.28),
        ("lampblack", "Lamp Black", "#1b1c20", 3.6, 0.66),
    )
)
