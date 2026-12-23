"""How a material takes the light, and the finishes that are a few numbers over it (Design Tools'
renderer/tools/illustration/finish.ts). A ramp's own numbers are a dict of the same names, kept with the object."""

from collections import namedtuple

# every number 0..1. metal: the highlight and the reflection take the body's colour; across: the streak runs across the folds
Finish = namedtuple(
    "Finish", "gloss softness translucency sheen grain ambient metal across", defaults=(0, 0.5, 0, False)
)

FINISHES = {
    "skin": Finish(0.3, 0.8, 0.25, 0),
    "cloth": Finish(0.08, 0.35, 0.25, 0.25),
    "velvet": Finish(0.04, 0.15, 0.12, 1),
    "metal": Finish(0.85, 0, 0, 0, metal=1),
    "plastic": Finish(0.7, 0.05, 0, 0),
    "glass": Finish(1, 0, 0.15, 0),
    "water": Finish(0.9, 0.1, 0.3, 0),
    "foliage": Finish(0.25, 0.55, 0.7, 0.05),
    "stone": Finish(0.05, 0.05, 0, 0),
    "wood": Finish(0.3, 0.15, 0, 0, 0.3),
    "paper": Finish(0.04, 0.3, 0.5, 0),
    "fur": Finish(0.2, 0.35, 0.1, 0.5, 0.3),
}
DEFAULT = Finish(0.4, 0, 0, 0)
SLIDERS = (
    ("gloss", "Gloss"),
    ("softness", "Softness"),
    ("translucency", "Translucency"),
    ("sheen", "Sheen"),
    ("grain", "Grain"),
    ("ambient", "Ambient"),
)
# id, label, the material it needs, its numbers
PRESETS = (
    ("satin", "Satin", None, {"gloss": 0.55, "grain": 0.7, "sheen": 0.1, "softness": 0.35}),
    ("silk", "Silk", None, {"gloss": 0.65, "grain": 0.85, "sheen": 0.15, "softness": 0.45, "translucency": 0.3}),
    ("linen", "Linen", None, {"gloss": 0.03, "grain": 0.35, "sheen": 0.1, "softness": 0.5, "translucency": 0.3}),
    ("gold", "Gold", "metal", {"gloss": 0.75, "grain": 0.2}),
)


def finish_of(material, surface=None):
    return FINISHES.get(material, DEFAULT)._replace(**(surface or {}))


def preset_of(material, surface):
    """The id of the finish in use: "own" is the material's, "custom" some other numbers."""
    for pid, _, needs, numbers in PRESETS:
        if needs in (None, material) and numbers == surface:
            return pid
    return "custom" if surface else "own"
