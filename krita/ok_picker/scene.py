"""What a ramp or a palette is started from: the scene's lights, the subjects and the limited sets (Design Tools'
illustration/scene.ts). All taste: starting points, none of them a rule."""

from collections import namedtuple

from .okcolor import fit_chroma
from .ramp import DAYLIGHT
from .space import wrap

# strengths: what the four lights of the Light tool start at (key, fill, bounce, rim)
Light = namedtuple("Light", "id label light shadow strengths")
Subject = namedtuple("Subject", "id label base material")
LimitedSet = namedtuple("LimitedSet", "id label uses_hue make")

LIGHTS = (
    Light("daylight", "Daylight", DAYLIGHT["light"], DAYLIGHT["shadow"], (1, 0.3, 0.25, 0.5)),
    Light("golden", "Golden hour", (0.87, 0.09, 65), (0.36, 0.105, 333), (1, 0.28, 0.3, 0.7)),
    Light("dusk", "Dusk", (0.675, 0.16, 1.5), (0.306, 0.121, 292), (0.8, 0.35, 0.2, 0.6)),
    Light("twilight", "Twilight", (0.64, 0.07, 300), (0.287, 0.065, 250), (0.6, 0.4, 0.15, 0.5)),
    Light("moon", "Moonlight", (0.777, 0.065, 215), (0.25, 0.067, 261), (0.55, 0.35, 0.15, 0.6)),
    Light("overcast", "Overcast", (0.84, 0.028, 233), (0.48, 0.039, 240), (0.45, 0.75, 0.2, 0.1)),
    Light("interior", "Warm interior", (0.91, 0.09, 95), (0.37, 0.083, 27), (0.9, 0.3, 0.35, 0.3)),
    Light("studio", "Studio neutral", (0.978, 0.008, 90), (0.293, 0.006, 270), (1, 0.35, 0.2, 0.8)),
)

SUBJECTS = (
    Subject("skin-light", "Skin light", (0.86, 0.05, 60), "skin"),
    Subject("skin", "Skin medium", (0.74, 0.075, 55), "skin"),
    Subject("skin-deep", "Skin deep", (0.45, 0.07, 48), "skin"),
    Subject("hair-blonde", "Hair blonde", (0.78, 0.09, 85), "fur"),
    Subject("hair", "Hair brown", (0.36, 0.06, 50), "fur"),
    Subject("hair-black", "Hair black", (0.2, 0.015, 60), "fur"),
    Subject("hair-red", "Hair red", (0.5, 0.14, 40), "fur"),
    Subject("foliage", "Foliage", (0.6, 0.12, 140), "foliage"),
    Subject("sky", "Sky", (0.78, 0.08, 235), "paper"),
    Subject("cloth", "Cloth", (0.55, 0.09, 250), "cloth"),
    Subject("metal", "Metal", (0.62, 0.02, 260), "metal"),
    Subject("stone", "Stone", (0.58, 0.03, 70), "stone"),
    Subject("wood", "Wood", (0.5, 0.08, 60), "wood"),
    Subject("water", "Water", (0.6, 0.09, 220), "water"),
)
SUBJECT = {s.id: s for s in SUBJECTS}


def _nearly(a, b):
    turn = abs((a[2] - b[2] + 540) % 360 - 180)
    return abs(a[0] - b[0]) < 0.006 and abs(a[1] - b[1]) < 0.006 and (min(a[1], b[1]) < 0.012 or turn < 2)


def preset_of(light, shadow):
    """The preset a pair is (its values, or the same colours typed as hex), or None."""
    return next((x for x in LIGHTS if _nearly(x.light, light) and _nearly(x.shadow, shadow)), None)


def _on(*cs):
    return [fit_chroma((l, c, wrap(h))) for l, c, h in cs]


SETS = (
    LimitedSet(
        "triad", "Atmospheric triad", True, lambda h: _on((0.84, 0.07, h), (0.6, 0.06, h + 150), (0.34, 0.06, h + 235))
    ),
    LimitedSet("pair", "Complementary pair", True, lambda h: _on((0.76, 0.12, h), (0.44, 0.1, h + 180))),
    LimitedSet(
        "analogous",
        "Analogous",
        True,
        lambda h: _on((0.82, 0.09, h - 36), (0.67, 0.12, h - 12), (0.52, 0.12, h + 12), (0.38, 0.09, h + 36)),
    ),
    LimitedSet(
        "earth",
        "Earth four",
        False,
        lambda h: _on((0.78, 0.1, 90), (0.6, 0.13, 50), (0.42, 0.07, 60), (0.28, 0.03, 250)),
    ),
)
