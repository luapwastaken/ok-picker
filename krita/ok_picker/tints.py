"""The Tints row: the same hue down the lightness scale at exactly these lightnesses, chroma held where sRGB
allows (Design Tools' tools/design/adjust.ts TINT_LS and tints)."""

from .okcolor import fit_chroma

TINT_LS = (0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85, 0.95)


def tints(o):
    """Nine colours at TINT_LS lightnesses with the colour's chroma and hue (chroma lowered where sRGB runs out)."""
    return [fit_chroma((l, o[1], o[2])) for l in TINT_LS]
