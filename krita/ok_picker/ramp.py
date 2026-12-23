"""Ramps: a base colour developed into steps from highlight to deep shadow, under a light colour and a shadow colour
(Design Tools' src/shared/palette/ramp.ts). Lightness only ever falls from highlight to shadow, and so does value.

A ramp is a dict, as it is kept: base, light, shadow (OKLCH), material, push (0..2), hueShift and sat (-1..1), steps
(3..9) and edits (the steps changed by hand: step number as text -> colour)."""

import math
from collections import namedtuple

from .okcolor import fit_chroma, js_round
from .space import clamp, facing_turn, from_oklab, to_oklab
from .value import hold_value, value_of

# hue: the share of the way the hue turns toward the light (or shadow) colour's; chroma: times the base's; value: the
# share of the lightness headroom used; pull: the share of the way the colour moves toward the light (or shadow) in OKLab
Side = namedtuple("Side", "hue chroma value pull")
# sharp: above 1 saves the light for the last steps; sub: subsurface scattering (a warmer, richer terminator)
Material = namedtuple("Material", "id label light sharp shadow sub")
Step = namedtuple("Step", "step oklch edited")


def _m(mid, label, light, sharp, shadow, sub):
    return Material(mid, label, Side(*light), sharp, Side(*shadow), sub)


MATERIALS = (
    _m("skin", "Skin", (0.3, 0.85, 0.55, 0.2), 1.2, (0.2, 1.1, 0.45, 0.15), 0.7),
    _m("cloth", "Cloth", (0.25, 0.85, 0.5, 0.1), 1, (0.25, 0.7, 0.5, 0.25), 0.1),
    _m("velvet", "Velvet", (0.15, 0.7, 0.6, 0.3), 1.8, (0.45, 0.55, 0.7, 0.35), 0.15),
    _m("metal", "Metal", (0.3, 0.45, 0.9, 0.7), 2.2, (0.15, 1.2, 0.75, 0.1), 0),
    _m("plastic", "Plastic", (0.2, 0.5, 0.8, 0.55), 2, (0.2, 0.95, 0.5, 0.15), 0),
    _m("glass", "Glass", (0.2, 0.35, 0.9, 0.75), 2.4, (0.35, 0.9, 0.5, 0.3), 0.2),
    _m("water", "Water", (0.25, 0.4, 0.85, 0.6), 2, (0.35, 0.95, 0.5, 0.35), 0.3),
    _m("foliage", "Foliage", (0.45, 1.05, 0.55, 0.15), 1, (0.3, 0.95, 0.5, 0.25), 0.8),
    _m("stone", "Stone", (0.2, 0.6, 0.45, 0.1), 0.9, (0.25, 0.5, 0.5, 0.3), 0),
    _m("wood", "Wood", (0.3, 0.9, 0.5, 0.15), 1.3, (0.15, 1.1, 0.5, 0.15), 0.2),
    _m("paper", "Paper", (0.15, 0.8, 0.5, 0.1), 0.8, (0.25, 0.75, 0.4, 0.2), 0.3),
    _m("fur", "Fur", (0.25, 0.8, 0.5, 0.2), 1.5, (0.25, 0.8, 0.55, 0.2), 0.3),
)
_BY_ID = {m.id: m for m in MATERIALS}
# how much further Push takes the material's numbers, at 0, 1 and 2: hue, chroma, value, pull
_STOPS = ((1, 1, 1, 1), (1.8, 1.3, 1.1, 1.25), (3, 1.7, 1.2, 1.5))
QUIET = 0.15  # a ramp beside the hero loses this share of its chroma
WARM = 40  # subsurface light turns toward this hue
HUED = 0.04  # a light or shadow colour with less chroma than this has no hue to turn toward
FLOOR = 0.04  # the deepest shadow keeps at least this share of the base's lightness
MIN_STEP = 0.02  # steps on one side sit at least this far apart in L on average
VALUE_STEP = 0.006  # the least value a step must fall below its inner neighbour
DAYLIGHT = {"light": (0.95, 0.05, 85), "shadow": (0.4, 0.08, 275)}


def material(mid):
    return _BY_ID.get(mid, MATERIALS[0])


def make_ramp(base, light=None, shadow=None, mat="cloth", push=0, hue_shift=0, sat=0, steps=5):
    return {
        "base": tuple(base),
        "light": tuple(light or DAYLIGHT["light"]),
        "shadow": tuple(shadow or DAYLIGHT["shadow"]),
        "material": mat,
        "push": push,
        "hueShift": hue_shift,
        "sat": sat,
        "steps": steps,
        "edits": {},
    }


def _pushed(push):
    p = clamp(push, 0, 2)
    i = min(1, math.floor(p))
    f = p - i
    return [a + (b - a) * f for a, b in zip(_STOPS[i], _STOPS[i + 1])]


def generate_ramp(r, quiet=0):
    """The ramp's steps before any edit, lightest first: (step, colour) with step 0 the base as it is, minus lighter.
    `quiet` takes chroma off (the ramps beside a hero)."""
    count = clamp(js_round(r["steps"]), 3, 9)
    mat = material(r["material"])
    k_hue, k_chroma, k_value, k_pull = _pushed(r["push"])
    base = tuple(r["base"])
    L0, C0, h0 = base
    lit_side, dark_side, sub = mat.light, mat.shadow, mat.sub

    top = L0 + (1 - L0) * min(0.95, lit_side.value * k_value)
    bottom = L0 * (1 - (1 - FLOOR) * min(0.95, dark_side.value * k_value * (1 - 0.3 * sub)))

    def room(span):
        return math.floor(span / MIN_STEP + 1e-9)

    lights = clamp(math.floor((count - 1) / 2), count - 1 - room(L0 - bottom), room(top - L0))
    darks = count - 1 - lights
    gamma = 3 ** clamp(r["sat"], -1, 1)
    hue_gain = 1 + clamp(r["hueShift"], -1, 1)

    def make(step):
        lit = step < 0
        t = -step / lights if lit else step / darks
        s = lit_side if lit else dark_side
        towards = r["light"] if lit else r["shadow"]
        # subsurface glows at the terminator and fades out by the deepest shadow
        glow = 0 if lit else sub * (1 - t)
        L = L0 + (top - L0) * t**mat.sharp if lit else L0 - (L0 - bottom) * t
        hued = min(1, towards[1] / HUED)
        h = facing_turn(h0, towards[2], clamp(s.hue * k_hue * hue_gain * hued, 0, 1) * t * (1 - 0.5 * glow))
        h = facing_turn(h, WARM, 0.35 * glow)
        end = C0 * s.chroma * k_chroma
        c = (C0 + (end - C0) * t**gamma) * (1 + 0.3 * glow)
        _, a, b = to_oklab((L, c, h))
        _, ta, tb = to_oklab(towards)
        pull = min(0.95, s.pull * k_pull) * (t**mat.sharp if lit else t)
        _, fit, hue = fit_chroma(from_oklab((L, a + (ta - a) * pull, b + (tb - b) * pull), h))
        return (L, fit * (1 - quiet), hue)

    out = [(i - lights, base if i == lights else make(i - lights)) for i in range(count)]
    # value falls strictly outward from the base: highlight side up, shadow side down
    fixed = list(out)

    def clear(at, frm, way):
        step, o = fixed[at]
        v = value_of(fixed[frm][1])
        if way * (value_of(o) - v) <= -VALUE_STEP:
            return
        fixed[at] = (step, hold_value(clamp(v - way * VALUE_STEP, 0, 1), o[1], o[2]))

    for i in range(lights - 1, -1, -1):
        clear(i, i + 1, -1)
    for i in range(lights + 1, count):
        clear(i, i - 1, 1)
    # at the very ends of the scale there is no room to part two steps: then lightness alone keeps the order
    return fixed if all(fixed[i][1][0] < fixed[i - 1][1][0] for i in range(1, count)) else out


def steps_of(r, quiet=0):
    """The ramp as it is shown: its steps with the hand-edited ones in their place."""
    edits = r.get("edits") or {}
    return [
        Step(n, tuple(edits[str(n)]), True) if str(n) in edits else Step(n, o, False)
        for n, o in generate_ramp(r, quiet)
    ]
