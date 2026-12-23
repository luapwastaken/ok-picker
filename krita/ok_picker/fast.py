"""Colour, fast: OKLab to sRGB with plain matrices, for what runs per pixel or per solve.

A port of Design Tools' src/shared/color/fast.ts, matrices and all (they are rounded to 10 digits there,
so these answers sit about 1e-8 from okcolor's culori-exact ones; the planes and the value lock use these
because Design Tools does, and the results then agree to the digit).
"""

import functools
import math

LUMA = (0.2126, 0.7152, 0.0722)
EPS = 1e-6
REACHED = 1e-4  # how close to the target a solve must land to count as having reached it


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def lrgb(l, a, b):
    """Linear-light sRGB of the Oklab colour (l, a, b), unclamped."""
    p = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    q = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    r = (l - 0.0894841775 * a - 1.291485548 * b) ** 3
    return (
        4.0767416621 * p - 3.3077115913 * q + 0.2309699292 * r,
        -1.2684380046 * p + 2.6097574011 * q - 0.3413193965 * r,
        -0.0041960863 * p - 0.7034186147 * q + 1.707614701 * r,
    )


def in_srgb(v):
    return -EPS <= v[0] <= 1 + EPS and -EPS <= v[1] <= 1 + EPS and -EPS <= v[2] <= 1 + EPS


def in_p3(v):
    """The same colour in Display P3 (linear sRGB through the matrix), and whether P3 holds it."""
    r = 0.8224621 * v[0] + 0.177538 * v[1]
    g = 0.0331941 * v[0] + 0.9668058 * v[1]
    b = 0.0170827 * v[0] + 0.0723974 * v[1] + 0.9105199 * v[2]
    return -EPS <= r <= 1 + EPS and -EPS <= g <= 1 + EPS and -EPS <= b <= 1 + EPS


def encode(x):
    return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055


def _js_round(x):
    return math.floor(x + 0.5)


# 8-bit sRGB for a linear value, by table: the pixels' gamma
_LUT = tuple(_js_round(encode(i / 8192) * 255) for i in range(8193))


def to8(x):
    return _LUT[_js_round(clamp01(x) * 8192)]


def luma_of(v):
    """Rec. 709 luma of the gamma-encoded, clipped colour (the value of what is in gamut)."""
    return LUMA[0] * encode(clamp01(v[0])) + LUMA[1] * encode(clamp01(v[1])) + LUMA[2] * encode(clamp01(v[2]))


def edge_chroma(l, ca, sa, p3):
    """The chroma where the sRGB or P3 edge crosses this L and hue (its cos and sin), by 14 halvings."""
    inside = in_p3 if p3 else in_srgb
    lo, hi = 0.0, 0.5
    for _ in range(14):
        m = (lo + hi) / 2
        if inside(lrgb(l, m * ca, m * sa)):
            lo = m
        else:
            hi = m
    return lo


def solve_l(target, c, ca, sa, guess):
    """The L at chroma `c` whose value is `target`, by secant steps from `guess`: value rises with L."""

    def at(l):
        return luma_of(lrgb(l, c * ca, c * sa)) - target

    x0, f0 = guess, at(guess)
    x1 = clamp01(guess + (-0.02 if f0 > 0 else 0.02))
    for _ in range(12):
        if abs(f0) <= 1e-5:
            break
        f1 = at(x1)
        if abs(f1) <= 1e-5:
            return x1
        df, dx = f1 - f0, x1 - x0
        slope = df / dx if dx else (math.copysign(math.inf, df) if df else math.nan)  # as JavaScript divides
        x0, f0 = x1, f1
        x1 = clamp01(x1 - (f1 / slope if slope > 0.05 else f1 * 2))  # a flat step is a bad guess
    return x0 if abs(f0) <= 1e-5 else x1


def holds(target, l, c, ca, sa):
    """A solved colour is usable if it is inside sRGB and the solve reached the value."""
    v = lrgb(l, c * ca, c * sa)
    return in_srgb(v) and abs(luma_of(v) - target) < REACHED


def bisect_root(f, steps, lo=0.0, hi=1.0):
    """The result of `steps` halvings of [lo, hi] that move up while f(m) < 0, found in about 8 calls to f.

    f must be non-decreasing (value rises with L). Illinois regula falsi finds the sign change to 1e-13,
    then the answer is the middle of the dyadic cell of width (hi - lo) / 2**steps that holds it, so it is
    bit-identical to the plain halving loop.
    """
    width = hi - lo
    n = 2.0**steps
    flo, fhi = f(lo), f(hi)
    if not flo < 0:  # the loop never moves up
        return lo + width * 0.5 / n
    if fhi < 0:  # ... or never down
        return hi - width * 0.5 / n
    a, b, fa, fb = lo, hi, flo, fhi
    side = 0
    for _ in range(60):
        if b - a < 1e-13 * max(1.0, width):
            break
        x = b - fb * (b - a) / (fb - fa) if fb != fa else (a + b) / 2
        if not a < x < b:
            x = (a + b) / 2
        fx = f(x)
        if fx < 0:
            a, fa = x, fx
            if side == -1:
                fb /= 2
            side = -1
        else:
            b, fb = x, fx
            if side == 1:
                fa /= 2
            side = 1
    else:
        # no convergence in 60 steps (a kinked function): finish by plain halving
        while b - a > 1e-13 * max(1.0, width):
            m = (a + b) / 2
            if f(m) < 0:
                a = m
            else:
                b = m
    # the bracket [a, b] holds the root: pick the dyadic cell
    edge = math.floor((b - lo) / width * n)
    boundary = lo + edge * width / n
    if a < boundary <= b:  # the root is within 1e-13 of a cell edge: ask the function
        cell = edge if f(boundary) < 0 else edge - 1
    else:
        cell = math.floor((a - lo) / width * n)
    cell = min(n - 1, max(0, cell))
    return lo + (cell + 0.5) * width / n


def bisect_l(target, c, ca, sa):
    """The L at chroma `c` whose value is `target`, by 30 halvings: value rises with L, so it cannot fail to
    converge where a clipped channel flattens it."""
    return bisect_root(lambda l: luma_of(lrgb(l, c * ca, c * sa)) - target, 30)


@functools.lru_cache(maxsize=4096)
def held_edge(target, h):
    """The most chroma any colour at this value and hue has inside sRGB, and the L it has there: (c, l).

    The colours at one value form one run of chroma out from the grey, so bisection finds its end. L is
    bisected too (not secant-solved): near a dark blue's corner a secant solve can miss, and that miss
    would read as "chroma out of reach" and cut the edge short.
    """
    ca, sa = math.cos(h * math.pi / 180), math.sin(h * math.pi / 180)
    lo, hi = 0.0, 0.5
    l_lo = bisect_l(target, 0, ca, sa)
    for _ in range(16):
        m = (lo + hi) / 2
        l = bisect_l(target, m, ca, sa)
        if holds(target, l, m, ca, sa):
            lo, l_lo = m, l
        else:
            hi = m
    return lo, l_lo
