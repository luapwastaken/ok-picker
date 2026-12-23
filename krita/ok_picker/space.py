"""What the colour tools share: OKLab geometry, linear light, the seeded generator and a few of JavaScript's number
rules (Design Tools' palette/space.ts and palette/random.ts). Colours are OKLCH triples (L, C, H)."""

import functools
import math

from . import okcolor
from .okcolor import js_round

RAD = math.pi / 180


def clamp(v, lo, hi):
    return min(hi, max(lo, v))


def wrap(h):
    """A hue in 0..360."""
    h = math.fmod(math.fmod(h, 360) + 360, 360)
    return h


def turn_between(a, b):
    """The short way round from hue `a` to hue `b`, -180..180."""
    return math.fmod(math.fmod(b - a, 360) + 540, 360) - 180


def smooth(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def facing_turn(a, b, f):
    """The hue `f` of the short way from `a` to `b`, fading out as `b` nears the opposite of `a`: there it would flip."""
    d = turn_between(a, b)
    return wrap(a + d * f * (1 - smooth(90, 180, abs(d))))


def to_oklab(o):
    return o[0], o[1] * math.cos(o[2] * RAD), o[1] * math.sin(o[2] * RAD)


def from_oklab(lab, hue=0.0):
    """`hue` is kept for a colour with no chroma to carry one."""
    l, c, h = okcolor.oklab_to_oklch(lab[0], lab[1], lab[2], hue)
    return min(1.0, max(0.0, l)), c, h


def from_linear(r, g, b, hue=0.0):
    """Linear-light sRGB to OKLCH, L held to 0..1."""
    l, a, bb = okcolor.linear_to_oklab(r, g, b)
    if r == g == b:
        a = bb = 0.0
    return from_oklab((l, a, bb), hue)


def linear_hex(o):
    """Linear light of the 8-bit colour a screen shows."""
    return tuple(okcolor.srgb_to_linear(v / 255) for v in okcolor.rgb255(o))


@functools.lru_cache(maxsize=4096)
def hex_of(o):
    """'#rrggbb', kept: rows of swatches ask for the same few colours again and again."""
    return okcolor.to_hex(o)


@functools.lru_cache(maxsize=4096)
def rgb_of(o):
    return okcolor.rgb255(o)


def random(seed):
    """A seeded 0..1 generator (mulberry32): the same seed gives the same colours here and in Design Tools."""
    a = int(seed) & 0xFFFFFFFF

    def step():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return (t ^ (t >> 14)) / 4294967296

    return step


def shuffled(items, rnd):
    a = list(items)
    for i in range(len(a) - 1, 0, -1):
        j = math.floor(rnd() * (i + 1))
        a[i], a[j] = a[j], a[i]
    return a


def finish(steps):
    """The result of a generator that yields while it works: for when there is no window to keep alive."""
    while True:
        try:
            next(steps)
        except StopIteration as e:
            return e.value


__all__ = [
    "RAD",
    "clamp",
    "wrap",
    "turn_between",
    "smooth",
    "facing_turn",
    "to_oklab",
    "from_oklab",
    "from_linear",
    "linear_hex",
    "hex_of",
    "rgb_of",
    "random",
    "shuffled",
    "finish",
    "js_round",
]
