"""The palette checks: values that read as one grey, and the closest pair to a colour-blind eye (Design Tools'
src/shared/palette/checks.ts). `items` are OKLCH colours; pairs come back as their indices."""
import math

from .okcolor import clamp01, display_rgb, srgb_to_linear, linear_to_srgb, to_oklch
from .parse import ciede2000, lab65
from .value import value_of

VISIONS = (("typical", "Typical"), ("protan", "Protanopia"), ("deutan", "Deuteranopia"), ("tritan", "Tritanopia"), ("achromat", "Achromatopsia"))
# Machado, Oliveira and Fernandes (2009) at full severity, on gamma-encoded sRGB
_MACHADO = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.01182, 0.04294, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.3039)),
}


def simulate(o, kind):
    """The colour as someone with this vision sees it."""
    if kind == "typical":
        return tuple(o)
    rgb = display_rgb(o)
    if kind == "achromat":
        r, g, b = (srgb_to_linear(v) for v in rgb)
        y = linear_to_srgb(0.2126 * r + 0.7152 * g + 0.0722 * b)
        seen = (y, y, y)
    else:
        seen = [m[0] * rgb[0] + m[1] * rgb[1] + m[2] * rgb[2] for m in _MACHADO[kind]]
    return to_oklch(*(clamp01(v) for v in seen), o[2])


def _apart(groups, a, b):
    return groups is None or groups[a] is None or groups[a] != groups[b]


def value_collisions(items, least=0.06, groups=None):
    """(a, b, difference) for the pairs whose values are closer than `least`, closest first. `groups` names each colour's
    ramp: the steps of one ramp are close on purpose, so they are no pair (here and below)."""
    vs = [value_of(o) for o in items]
    out = [(a, b, abs(vs[a] - vs[b])) for a in range(len(vs)) for b in range(a + 1, len(vs)) if abs(vs[a] - vs[b]) < least - 1e-9 and _apart(groups, a, b)]
    return sorted(out, key=lambda p: p[2])


def closest_steps(items, kind, flag_below=10, groups=None):
    """(a, b, CIEDE2000, too close?) for the two that look most alike to this vision; None with fewer than two. A generator
    that yields while it works."""
    seen = [lab65(simulate(o, kind)) for o in items]
    best = None
    for a in range(len(seen)):
        for b in range(a + 1, len(seen)):
            e = ciede2000(seen[a], seen[b]) if _apart(groups, a, b) else math.inf
            if best is None or e < best[2]:
                best = (a, b, e)
        yield
    return (*best, best[2] < flag_below) if best and best[2] < math.inf else None
