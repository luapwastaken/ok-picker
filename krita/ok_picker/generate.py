"""Seeded palettes from a style: value (the grey a colour becomes) is spread first, then each colour is solved at its value
(Design Tools' src/shared/palette/generate.ts)."""

import math
from collections import namedtuple

from .delta_e import delta_e
from .space import random, wrap
from .value import hold_value, value_of

# l: the greys it runs between, as lightness; c: chroma at the ends and in the middle; hues: where the base hue comes from;
# step: hue step per colour, darkest first; wander: random wander; accent: one strong colour (lightness, chroma, hues)
Style = namedtuple("Style", "id label l c hues step wander accent", defaults=(None,))
STYLES = (
    Style("quiet", "Quiet", (0.3, 0.96), (0.012, 0.05), None, 0, 60),
    Style("bold", "Bold", (0.22, 0.95), (0.05, 0.19), None, 137.5, 20),
    Style("warm", "Warm", (0.22, 0.95), (0.03, 0.14), (20, 80), 0, 40),
    Style("cool", "Cool", (0.2, 0.95), (0.03, 0.12), (190, 270), 0, 50),
    Style("editorial", "Editorial", (0.16, 0.97), (0.008, 0.02), (60, 90), 0, 10, (0.52, 0.17, (20, 40))),
    Style("tech", "Tech", (0.14, 0.93), (0.012, 0.035), (235, 265), 0, 10, (0.78, 0.2, (140, 200))),
)
MIN_GAP = 0.07  # two values closer than this read as one grey


def _grey(l):
    return value_of((l, 0, 0))


def generate(seed, count, style, hues=(), taken=()):
    """`count` colours, dark to light, in the gaps `taken` leaves. A style with no hues of its own follows the colourful ones
    among `hues`, or those of `taken`."""
    shape = next((s for s in STYLES if s.id == style), STYLES[0])
    rnd = random(seed)
    lo, hi = _range_for(_grey(shape.l[0]), _grey(shape.l[1]), count + len(taken))
    vs = _spread_values([value_of(o) for o in taken], count, lo, hi, rnd)
    lead = max((o for o in taken if o[1] > 0.03), key=lambda o: o[1], default=None)
    if shape.hues:
        base = shape.hues[0] + (shape.hues[1] - shape.hues[0]) * rnd()
    else:
        base = lead[2] if lead else rnd() * 360
    follow = [] if shape.hues else _colourful(hues or taken)
    lift = min(2.5, max(1, min(0.1, follow[0][1] * 0.7) / shape.c[1])) if follow else 1
    accent = -1
    if shape.accent:
        at = _grey(shape.accent[0])
        accent = min(range(len(vs)), key=lambda j: abs(vs[j] - at)) if vs else -1
    made = []
    for j, v in enumerate(vs):
        if j == accent:
            c = shape.accent[1] * (0.85 + 0.3 * rnd())
            a, b = shape.accent[2]
            made.append(hold_value(v, c, a + (b - a) * rnd()))
            continue
        t = min(1, max(0, (v - lo) / (hi - lo)))
        c = (shape.c[0] + (shape.c[1] - shape.c[0]) * math.sin(math.pi * t)) * (0.75 + 0.5 * rnd()) * lift
        frm = follow[(j + math.floor(rnd() * len(follow))) % len(follow)][2] if follow else base
        made.append(hold_value(v, c, wrap(frm + j * shape.step + (rnd() - 0.5) * shape.wander)))
    # no two that read as the same colour: a twin turns its hue and gains chroma at its value
    for i, o in enumerate(made):
        now = o
        for _ in range(4):
            if not any(delta_e(x, now) < 6 for x in (*taken, *made[:i])):
                break
            now = made[i] = hold_value(value_of(o), max(now[1], 0.07) * 1.15, wrap(now[2] + 55))
    return made


def _colourful(colours):
    """The colours with colour in them, most colourful first, one per 25 degrees of hue."""
    out = []
    for o in sorted((x for x in colours if x[1] > 0.03), key=lambda x: -x[1]):
        if all(abs(math.fmod(x[2] - o[2] + 540, 360) - 180) > 25 for x in out):
            out.append(o)
    return out


def _range_for(lo, hi, n):
    """A style's value range, widened as far as `n` colours need to stand MIN_GAP apart."""
    short = (n - 1) * MIN_GAP - (hi - lo)
    if short <= 0:
        return lo, hi
    down = min(lo - 0.02, max(short / 2, short - (0.99 - hi)))
    return lo - down, min(0.99, hi + short - down)


def _spread_values(taken, m, lo, hi, rnd):
    """`m` values in the range, each put in the gap between the `taken` ones where it leaves the widest spacing, then
    jittered by what spacing there is to spare. Darkest first."""
    fixed = sorted(taken)
    edges = [min(lo, fixed[0]) if fixed else lo, *fixed, max(hi, fixed[-1]) if fixed else hi]
    last = len(edges) - 2
    # a point keeps its distance from a taken value, but may sit right on an end of the range
    gaps = [
        [a, b, i == 0, (i != 0) + (i != last), 0] for i, (a, b) in enumerate(zip(edges, edges[1:]))
    ]  # from, to, at the start?, taken ends, points

    def spacing(g, n):
        return (g[1] - g[0]) / (n + g[3] - 1) if n + g[3] > 1 else math.inf

    for _ in range(m):
        max(gaps, key=lambda g: spacing(g, g[4] + 1))[4] += 1
    used = [g for g in gaps if g[4]]
    least = min((spacing(g, g[4]) for g in used), default=math.inf)
    jitter = max(0, (least - MIN_GAP) / 2) if least < math.inf else (edges[1] - edges[0]) / 4
    vs = []
    for g in used:
        gap = spacing(g, g[4])
        start = g[0] if g[2] else g[0] + gap
        vs += [(g[0] + g[1]) / 2] if gap == math.inf else [start + i * gap for i in range(g[4])]
    return sorted(min(0.99, max(0.02, v + (rnd() * 2 - 1) * jitter)) for v in vs)
