"""The nearest name for a colour, by CIEDE2000 (Design Tools' src/shared/palette/names.ts)."""

import functools

from .models import hex_to_oklch
from .namelist import NAMES
from .delta_e import ciede2000, lab65


@functools.lru_cache(maxsize=1)
def _labs():
    return [(name, lab65(hex_to_oklch(h))) for name, h in NAMES]


@functools.lru_cache(maxsize=1024)
def auto_name(o):
    at = lab65(o)
    return min(_labs(), key=lambda n: ciede2000(at, n[1]))[0]
