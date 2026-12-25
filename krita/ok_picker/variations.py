"""Whole palettes made at once from one: other colours under the same light, or the same colours under other lights; close
relatives of a cell; other bases for a ramp at the same value (the drawing half of Design Tools'
src/shared/palette/variations.ts). Pure and seeded. A light is a (light, shadow) pair; a base is a `Base`."""

import math
from collections import namedtuple

from .generate import STYLES, generate
from .okcolor import fit_chroma, js_round
from .delta_e import delta_e
from .ramp import generate_ramp
from .scene import LIGHTS, SETS, SUBJECT, SUBJECTS
from .space import clamp, hex_of, random, shuffled, wrap
from .value import hold_value, value_of

COUNT = 6
MAX_DEPTH = 6  # More like this narrows this many times at most
_ROUND = 2**31

Base = namedtuple("Base", "name base material locked", defaults=(False,))
# kind: "set", "subjects", "preset" or "picture" for colours, "light" for lights
Cell = namedtuple("Cell", "kind label bases light")
Kind = namedtuple("Kind", "id label tones")  # tones: (subject id, label)


def next_seed(seed):
    return 100000 + math.floor(random(seed)() * 900000)


def bases_key(bases):
    return tuple((hex_of(tuple(b.base)), b.material) for b in bases)


def light_key(pair):
    return hex_of(tuple(pair[0])), hex_of(tuple(pair[1]))


def ramp_for(b, light, like):
    """The ramp a base develops into under a light: everything else as in the ramp `like`."""
    return {
        **like,
        "base": tuple(b.base),
        "material": b.material,
        "light": tuple(light[0]),
        "shadow": tuple(light[1]),
        "edits": {},
    }


# ── colours ─────────────────────────────────────────────────────────────────────────────────────

_MATS = ("paper", "cloth", "wood", "foliage", "stone", "fur")
_GROUPS = (
    ("skin-light", "skin", "skin-deep"),
    ("hair-blonde", "hair", "hair-black", "hair-red"),
    ("foliage",),
    ("sky",),
    ("cloth",),
    ("metal",),
    ("stone",),
    ("wood",),
    ("water",),
)


def _of(sid):
    s = SUBJECT[sid]
    return Base(s.label, s.base, s.material)


def _fill(made, k, seed):
    """Exactly `k` bases: topped up from the subjects when too few, spread evenly when too many."""
    if k <= 0:
        return []
    extra = shuffled(SUBJECTS, random(seed + 1))
    out = list(made) + [_of(s.id) for s in extra[: max(0, k - len(made))]]
    if k >= len(out):
        return out
    return out[:1] if k <= 1 else [out[js_round(i * (len(out) - 1) / (k - 1))] for i in range(k)]


def _pick(items, rnd):
    return items[math.floor(rnd() * len(items))]


def _made(kind, seed, hues, want):
    rnd = random(seed)
    if kind == "subjects":
        rest = shuffled(_GROUPS[2:], rnd)[: max(1, want - 2)]
        return "Subjects mix", [_of(_pick(g, rnd)) for g in (_GROUPS[0], _GROUPS[1], *rest)]
    if kind == "set":
        one = _pick(SETS, rnd)
        hue = rnd() * 360
        offset = math.floor(rnd() * len(_MATS))
        label, colours = one.label, one.make(hue)
        stem = label
    else:
        one = _pick(STYLES, rnd)
        colours = generate(seed, 5, one.id, hues)[::-1]  # lightest first
        offset = math.floor(rnd() * len(_MATS))
        label, stem = f"{one.label} preset", one.label
    return label, [Base(f"{stem} {i + 1}", c, _MATS[(i + offset) % len(_MATS)]) for i, c in enumerate(colours)]


def colour_cells(seed, current, light, subjects=(), count=COUNT):
    """Six palettes of bases under `light`. Locked bases are in every cell, at their place; the rest come from the cell's
    recipe, or with `subjects` from those subjects."""
    master = random(seed)
    if subjects:
        return _picture_cells(current, light, subjects, count, master)
    kinds = shuffled([("set", "subjects", "preset")[i % 3] for i in range(count)], master)
    locked = [(i, b) for i, b in enumerate(current) if b.locked]
    want = max(1, len(current))
    hues = [b.base for _, b in locked]

    def build(kind, s):
        label, made = _made(kind, s, hues, want)
        free = _fill(made, max(0, want - len(locked)), s)
        for i, b in locked:
            free.insert(min(i, len(free)), b)
        # every cell has the scene's slots: the same names and materials
        return label, [
            b if b.locked or k >= len(current) else b._replace(name=current[k].name, material=current[k].material)
            for k, b in enumerate(free)
        ]

    seen, cells = set(), []
    for kind in kinds:
        s = math.floor(master() * _ROUND)
        label, bases = build(kind, s)
        for _ in range(12):
            if bases_key(bases) not in seen:
                break
            s += 7919
            label, bases = build(kind, s)
        seen.add(bases_key(bases))
        cells.append(Cell(kind, label, bases, light))
    return cells


# ── light ───────────────────────────────────────────────────────────────────────────────────────


def jitter_light(pair, seed, scale=1):
    """A light pair nudged: hues turned 15 to 30 degrees (the two the opposite way), lightness and chroma a little."""
    rnd = random(seed)
    sign = -1 if rnd() < 0.5 else 1
    turn = sign * (15 + 15 * rnd()) * scale

    def move(c, k):
        l = clamp(c[0] + (rnd() - 0.5) * 0.08 * scale, 0.15, 0.99)
        return fit_chroma((l, c[1] * (1 + (0.6 * rnd() - 0.3) * scale), wrap(c[2] + turn * k)))

    return move(pair[0], 1), move(pair[1], -1)


def _five():
    """The five presets that differ most, in their own order: the widest pair, then the farthest from those chosen."""

    def apart(a, b):
        return delta_e(LIGHTS[a].light, LIGHTS[b].light) + delta_e(LIGHTS[a].shadow, LIGHTS[b].shadow)

    n = len(LIGHTS)
    gaps = {(a, b): apart(a, b) for a in range(n) for b in range(a + 1, n)}
    chosen = list(max(gaps, key=gaps.get))
    while len(chosen) < 5:
        chosen.append(
            max((i for i in range(n) if i not in chosen), key=lambda i: min(gaps[min(i, j), max(i, j)] for j in chosen))
        )
    return [x for i, x in enumerate(LIGHTS) if i in chosen]


_FIVE = _five()
_LEFT_OUT = [x for x in LIGHTS if x not in _FIVE]


def light_cells(seed, bases):
    """The same bases under five light presets and one in between, which the seed renews."""
    rnd = random(seed)
    frm = _pick(_LEFT_OUT, rnd)
    cells = [Cell("light", x.label, bases, (x.light, x.shadow)) for x in _FIVE]
    return cells + [
        Cell("light", f"{frm.label}, nudged", bases, jitter_light((frm.light, frm.shadow), math.floor(rnd() * _ROUND)))
    ]


# ── what is in the picture ──────────────────────────────────────────────────────────────────────

KINDS = (
    Kind("skin", "Skin", (("skin-light", "Light"), ("skin", "Medium"), ("skin-deep", "Deep"))),
    Kind("hair", "Hair", (("hair-blonde", "Blonde"), ("hair", "Brown"), ("hair-black", "Black"), ("hair-red", "Red"))),
    *(Kind(k, SUBJECT[k].label, ()) for k in ("cloth", "foliage", "sky", "stone", "wood", "water", "metal")),
)
_KIND_OF = {sid: k for k in KINDS for sid in (k.id, *(t for t, _ in k.tones))}
# the hues a subject may take when it varies; skin and hair vary by tone instead
_HUES = {
    "cloth": (0, 360),
    "foliage": (95, 170),
    "sky": (205, 262),
    "stone": (30, 110),
    "wood": (30, 80),
    "water": (185, 245),
    "metal": (235, 290),
}


def tone_of(kind, tones):
    """The subject a ticked kind stands for: its chosen tone, or the middle one."""
    ids = [t for t, _ in kind.tones]
    return kind.id if not ids else tones.get(kind.id) if tones.get(kind.id) in ids else ids[len(ids) // 2]


def picked_ids(on, tones):
    return [tone_of(k, tones) for k in KINDS if k.id in on]


def subject_bases(ids):
    return [_of(i) for i in ids]


def _varied(sid, rnd):
    """A subject made again: skin and hair take another tone and a nudge, the rest a new hue in their range."""
    k = _KIND_OF[sid]
    tone = SUBJECT[_pick(k.tones, rnd)[0]] if k.tones else SUBJECT[sid]
    _, c, h = tone.base
    v = clamp(value_of(tone.base) + (rnd() - 0.5) * (0.05 if k.tones else 0.14), 0.05, 0.95)
    if k.tones:
        hue = wrap(h + (rnd() - 0.5) * 16)
        chroma = c * (0.85 + 0.3 * rnd())
    else:
        lo, hi = _HUES[k.id]
        hue = wrap(lo + rnd() * (hi - lo))
        chroma = 0.01 + 0.03 * rnd() if k.id == "metal" else max(0.03, c * (0.7 + 0.8 * rnd()))
    return Base(tone.label, hold_value(v, chroma, hue), tone.material)


def _picture_cells(current, light, subjects, count, master):
    seen, cells = set(), []
    for _ in range(count):
        for _ in range(12):
            rnd = random(math.floor(master() * _ROUND))
            bases = [
                current[k] if k < len(current) and current[k].locked else _varied(sid, rnd)
                for k, sid in enumerate(subjects)
            ]
            if bases_key(bases) not in seen:
                break
        seen.add(bases_key(bases))
        cells.append(Cell("picture", "This picture", bases, light))
    return cells


# ── more like this ──────────────────────────────────────────────────────────────────────────────


def relatives(cell, depth, seed, count=COUNT):
    """The cell, then five close relatives; each `depth` narrows the spread. A narrow row may come back short."""
    rnd = random(seed)
    depth = max(1, depth)
    out = [cell]
    if cell.kind == "light":
        seen, root = {light_key(cell.light)}, cell.label.removesuffix(", nudged")
        for _ in range(count - 1):
            for tries in range(20):
                light = jitter_light(cell.light, math.floor(rnd() * _ROUND), 0.5**depth * (1 + tries * 0.25))
                if light_key(light) not in seen:
                    seen.add(light_key(light))
                    out.append(Cell("light", f"{root}, nudged", cell.bases, light))
                    break
        return out
    if all(b.locked for b in cell.bases):
        return out
    seen = {bases_key(cell.bases)}
    for _ in range(count - 1):
        for tries in range(24):
            wide = 0.5 ** (depth - 1) * (1 + tries * 0.25)
            most, far, bases = "", -1, []
            for b in cell.bases:
                if b.locked:
                    bases.append(b)
                    continue
                sign = -1 if rnd() < 0.5 else 1
                turn = sign * (0.4 + 0.6 * rnd()) * 30 * wide
                sign = -1 if rnd() < 0.5 else 1
                chroma = b.base[1] * (1 + sign * (0.4 + 0.6 * rnd()) * 0.35 * wide)
                if abs(turn) > far:
                    far, most = abs(turn), b.name
                bases.append(b._replace(base=hold_value(value_of(b.base), chroma, wrap(b.base[2] + turn))))
            if bases_key(bases) not in seen:
                seen.add(bases_key(bases))
                out.append(cell._replace(label=f"{most} changed most", bases=bases))
                break
    return out


# ── what somebody has, and five variations of it (the panel's src/model/yours.ts makes the same) ──────

YOURS = "Yours"
_CANDIDATES = 12
_GREY = 0.03  # below this chroma a colour is a grey: turning its hue changes nothing anyone could see
_TINT = 0.05  # a grey varies as itself with a tint: this much chroma, in each of these hues, off black and white
_TINT_HUES = (0, 60, 120, 180, 240, 300)


def _tinted(b, hue):
    return b if b.locked else b._replace(base=hold_value(clamp(value_of(b.base), 0.05, 0.95), _TINT, hue))


def _apart(one, other):
    return sum(delta_e(a.base, b.base) for a, b in zip(one.bases, other.bases))


def variations_of(cell, depth, seed):
    """The cell, then the five of its relatives that differ most from it and from each other; `depth` narrows them."""
    free = [b for b in cell.bases if not b.locked]
    if not free:
        return [cell]
    parents = [cell]
    if all(b.base[1] < _GREY for b in free):
        parents = [cell._replace(bases=[_tinted(b, hue) for b in cell.bases]) for hue in _TINT_HUES]
    count = _CANDIDATES // len(parents) + 1
    left = [c for i, parent in enumerate(parents) for c in relatives(parent, depth, seed + i, count)[1:]]
    nearest = [_apart(cell, c) for c in left]
    cells = [cell]
    while left and len(cells) < COUNT:
        i = nearest.index(max(nearest))
        chosen = left.pop(i)
        nearest.pop(i)
        cells.append(chosen)
        nearest = [min(gap, _apart(chosen, c)) for gap, c in zip(nearest, left)]
    return cells


def yours(bases, light, seed):
    return variations_of(Cell("set", YOURS, bases, light), 1, seed)


def ramp_alternatives(ramp, seed=1, count=8):
    """About eight other bases for a ramp at the same value, in order round the wheel from its own hue."""
    rnd = random(seed * 17 + 5)
    _, c, h = ramp["base"]
    v = value_of(ramp["base"])
    start = rnd() * 60
    cands = [
        hold_value(v, clamp(max(c, 0.05) * (0.85 + 0.5 * rnd()), 0.04, 0.2), wrap(h + start + k * 60)) for k in range(6)
    ]
    cands += [
        hold_value(v, clamp(max(c, 0.03) * (0.8 + 0.45 * rnd()), 0.02, 0.2), wrap(h + d)) for d in (-24, -10, 12, 26)
    ]
    out = []
    for x in sorted(cands, key=lambda x: math.fmod(x[2] - h + 360, 360)):
        if len(out) < count and delta_e(x, ramp["base"]) >= 3 and all(delta_e(x, y) >= 2 for y in out):
            out.append(x)
    return out


def steps_of_cell(cell, like):
    """Each base's ramp in a cell, as colours lightest first."""
    return [[o for _, o in generate_ramp(ramp_for(b, cell.light, like))] for b in cell.bases]
