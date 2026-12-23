"""The colours that sit with one round the wheel (Design Tools' src/shared/palette/harmony.ts)."""

from .okcolor import fit_chroma
from .space import wrap

KINDS = (
    ("complementary", "Complement", (180,)),
    ("analogous", "Analogous", (-30, 30)),
    ("triad", "Triad", (120, 240)),
    ("split", "Split", (150, 210)),
    ("tetrad", "Tetrad", (90, 180, 270)),
)
_TURNS = {k: turns for k, _, turns in KINDS}


def harmony(o, kind):
    """The harmony's other colours (not the base): hue turns at the base's L, chroma fitted to sRGB."""
    l, c, h = o
    return [fit_chroma((l, c, wrap(h + t))) for t in _TURNS[kind]]
