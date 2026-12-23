"""The palette checks: values that read as one grey, the closest pair to a colour-blind eye, and the nearest Riso ink (Design
Tools' src/shared/palette/checks.ts and inks.ts). `items` are OKLCH colours and pairs come back as their indices."""

import functools

from .inklist import RISO
from .models import hex_to_oklch
from .okcolor import clamp01, display_rgb, linear_to_srgb, srgb_to_linear, to_oklch
from .delta_e import ciede2000, lab65
from .value import value_of

VISIONS = (
    ("typical", "Typical"),
    ("protan", "Protanopia"),
    ("deutan", "Deuteranopia"),
    ("tritan", "Tritanopia"),
    ("achromat", "Achromatopsia"),
)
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


def value_collisions(items, least=0.06, skip=None):
    """(a, b, difference) for the pairs whose values are closer than `least`, closest first. `skip(a, b)` says which pairs
    are close on purpose: the steps of one ramp (here and below)."""
    vs = [value_of(o) for o in items]
    out = [
        (a, b, abs(vs[a] - vs[b]))
        for a in range(len(vs))
        for b in range(a + 1, len(vs))
        if abs(vs[a] - vs[b]) < least - 1e-9 and not (skip and skip(a, b))
    ]
    return sorted(out, key=lambda p: p[2])


def closest_steps(items, kind, flag_below=10, skip=None):
    """(a, b, CIEDE2000, too close?) for the two that look most alike to this vision; None with no pair to compare. A
    generator that yields while it works."""
    seen = [lab65(simulate(o, kind)) for o in items]
    best = None
    for a in range(len(seen)):
        for b in range(a + 1, len(seen)):
            if skip and skip(a, b):
                continue
            e = ciede2000(seen[a], seen[b])
            if best is None or e < best[2]:
                best = (a, b, e)
        yield
    return (*best, best[2] < flag_below) if best else None


# ── print ───────────────────────────────────────────────────────────────────────────────────────


@functools.lru_cache(maxsize=1)
def _inks():
    return [(name, h.lower(), lab65(hex_to_oklch(h))) for name, h in RISO]


@functools.lru_cache(maxsize=64)
def nearest_riso(o):
    """(name, hex, CIEDE2000) of the closest Riso ink. The hexes are what a screen shows for them: a guide, not a proof."""
    at = lab65(o)
    return min(((name, h, ciede2000(at, lab)) for name, h, lab in _inks()), key=lambda x: x[2])
