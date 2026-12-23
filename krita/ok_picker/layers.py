"""Layer recipe: the blend layers that shade a set of flat colours the way an illustrator does it, each as an exact hex and
whole percent (Design Tools' src/shared/palette/recipe.ts and illustration/layers.ts). The flats are ramp bases; the
targets are each ramp's own steps.

Blending is per channel on 0..1 values, then mixed by opacity: out = B + (f(B, L) - B) * a. The channels are gamma-encoded
sRGB, or linear light with space "linear". Every layer's result is rounded to 8 bits, as an 8-bit document does. The solver
is a generator that yields while it works: `solve_recipe` runs it to the end."""

import math
from collections import namedtuple

from .models import hex_to_oklch
from .okcolor import js_round
from .ramp import generate_ramp
from .space import clamp, finish, to_oklab

MODE_NAME = {"multiply": "Multiply", "screen": "Screen", "add": "Add (Linear Dodge)", "overlay": "Overlay"}
KRITA_MODE = {"multiply": "Multiply", "screen": "Screen", "add": "Addition", "overlay": "Overlay"}
OFF, CLOSE = 0.05, 0.03  # OKLab distance: past OFF a flat is visibly off its target, under CLOSE it reads as close
STAR_WEIGHT = 3  # a flat that matters most counts this many times over

# id, name, hex, material; shadow, light, rim: what it should land on, as OKLCH; star: matters most;
# background: gets the Cast shadow
Flat = namedtuple("Flat", "id name hex material shadow light star background rim", defaults=(None,))
Solved = namedtuple("Solved", "mode hex pct dist worst")  # dist: flat id -> distance, worst: (id, distance)
Recipe = namedtuple("Recipe", "space shadow shadow2 clip cast light")
Row = namedtuple("Row", "key name mode hex pct on note fit tone")


def _to_linear(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _from_linear(v):
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


_LIN = [_to_linear(i / 255) for i in range(256)]
_cbrt, _hypot = math.cbrt, math.hypot


def hex_rgb(h):
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def rgb_hex(c):
    return "#%02X%02X%02X" % tuple(js_round(v) for v in c)


def _oklab_linear(lr, lg, lb):
    l = _cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb)
    m = _cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb)
    s = _cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb)
    return (
        0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    )


def _srgb_to_oklab(r, g, b):
    return _oklab_linear(_to_linear(r), _to_linear(g), _to_linear(b))


def _oklch_to_srgb(L, C, h):
    a, b = C * math.cos(h * math.pi / 180), C * math.sin(h * math.pi / 180)
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
    return (
        _from_linear(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
        _from_linear(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
        _from_linear(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
    )


def _in_gamut(c):
    return all(-0.0005 <= v <= 1.0005 for v in c)


def _clamp3(c):
    return tuple(clamp(v, 0, 1) for v in c)


def typed_hex(o):
    """The hex you would type for a colour."""
    return rgb_hex([clamp(js_round(v * 255), 0, 255) for v in _oklch_to_srgb(*o)])


_BLEND = {
    "multiply": lambda b, l: b * l,
    "screen": lambda b, l: 1 - (1 - b) * (1 - l),
    "add": lambda b, l: min(1, b + l),
    "overlay": lambda b, l: 2 * b * l if b < 0.5 else 1 - 2 * (1 - b) * (1 - l),
}


def composite8(base, top, mode, pct, space="srgb", cover=1):
    """One 8-bit colour under one layer that covers this share of it."""
    f, a, out = _BLEND[mode], pct / 100 * cover, []
    for bv, lv in zip(base, top):
        b, l = (bv / 255, lv / 255) if space == "srgb" else (_LIN[bv], _LIN[lv])
        v = b + (f(b, l) - b) * a
        out.append(clamp(js_round((v if space == "srgb" else _from_linear(v)) * 255), 0, 255))
    return tuple(out)


# ── solving one layer ───────────────────────────────────────────────────────────────────────────

_TYPICAL, _LEAN = (
    {"multiply": 0.8},
    0.02,
)  # many pairs fit about equally: lean toward 80 % for a shadow, 30 % for a light
_SEARCH = {"multiply": (0.25, 0.3)}  # the least lightness and opacity tried
_OPACITIES = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1)
_GRID_L = 10


def _fitted(L, C, h):
    for _ in range(14):
        rgb = _oklch_to_srgb(L, C, h)
        if _in_gamut(rgb):
            return rgb
        C *= 0.88
    return None


_grids = {}


def _grid(l_min):
    """The colours the coarse search tries, by lightness: (rgb, (L, C, h)). They depend on nothing but `l_min`."""
    if l_min in _grids:
        return _grids[l_min]
    levels = []
    for i in range(_GRID_L):
        L = l_min + (1 - l_min) * i / (_GRID_L - 1)
        cands = []
        grey = _oklch_to_srgb(L, 0, 0)
        if _in_gamut(grey):
            cands.append((_clamp3(grey), (L, 0, 0)))
        for C in (0.03, 0.06, 0.1, 0.15, 0.2):
            for h in range(0, 360, 15):
                rgb = _fitted(L, C, h)
                if rgb:
                    c = _clamp3(rgb)
                    f = _srgb_to_oklab(*c)
                    cands.append((c, (L, _hypot(f[1], f[2]), h)))
        levels.append(cands)
        yield
    _grids[l_min] = levels
    return levels


def _solve_layer(mode, items, space):
    """The colour and opacity of one layer that bring `items` (id, base rgb, target OKLab, weight) closest: a coarse grid, a
    pattern search, then 8-bit polish. No randomness."""
    l_min, a_min = _SEARCH.get(mode, (0.45, 0.2))
    typical = _TYPICAL.get(mode, 0.3)
    f, linear = _BLEND[mode], space != "srgb"
    wsum = sum(w for _, _, _, w in items)
    flat = [
        (tuple(_to_linear(v / 255) if linear else v / 255 for v in base), target, w) for _, base, target, w in items
    ]

    def cost_of(m, a, most=math.inf):
        """The mean distance plus the lean; gives up once it is sure to pass `most`."""
        extra = _LEAN * abs(a - typical)
        limit = (most - extra) * wsum + 1e-9
        l0, l1, l2 = (_to_linear(v) for v in m) if linear else m
        total = 0
        for (b0, b1, b2), (t0, t1, t2), w in flat:
            v0, v1, v2 = b0 + (f(b0, l0) - b0) * a, b1 + (f(b1, l1) - b1) * a, b2 + (f(b2, l2) - b2) * a
            if linear:
                lab = _oklab_linear(*(clamp(v, 0, 1) for v in (v0, v1, v2)))
            else:
                lab = _srgb_to_oklab(clamp(v0, 0, 1), clamp(v1, 0, 1), clamp(v2, 0, 1))
            total += w * _hypot(lab[0] - t0, lab[1] - t1, lab[2] - t2)
            if total > limit:
                return math.inf
        return total / wsum + extra

    p, cost = (1, 0, 0, 1), math.inf
    for cands in (yield from _grid(l_min)):
        for a in _OPACITIES:
            for rgb, at in cands:
                c = cost_of(rgb, a, cost)
                if c < cost:
                    p, cost = (*at, a), c
            yield

    step = [0.06, 0.03, 12, 0.08]
    for _ in range(40):
        if step[0] <= 0.0005:
            break
        moved = False
        for d in range(4):
            for s in (1, -1):
                q = list(p)
                q[d] += s * step[d]
                q[0], q[1], q[3] = clamp(q[0], 0, 1), max(0, q[1]), clamp(q[3], a_min, 1)
                rgb = _oklch_to_srgb(q[0], q[1], q[2])
                if not _in_gamut(rgb):
                    continue
                c = cost_of(_clamp3(rgb), q[3])
                if c < cost - 1e-9:
                    p, cost, moved = q, c, True
        if not moved:
            step = [v / 2 for v in step]
        yield

    # what you can type: a hex and a whole percent, polished one 8-bit step at a time
    lowest = js_round(a_min * 100)
    rgb8 = [clamp(js_round(v * 255), 0, 255) for v in _oklch_to_srgb(p[0], p[1], p[2])]
    pct = clamp(js_round(p[3] * 100), lowest, 100)
    cur = cost_of([v / 255 for v in rgb8], pct / 100)
    for _ in range(60):
        moved = False
        for d in range(4):
            for s in (1, -1):
                c, q = list(rgb8), pct
                if d < 3:
                    c[d] = clamp(c[d] + s, 0, 255)
                else:
                    q = clamp(q + s, lowest, 100)
                v = cost_of([x / 255 for x in c], q / 100)
                if v < cur - 1e-12:
                    rgb8, pct, cur, moved = c, q, v, True
        yield
        if not moved:
            break

    per, worst = {}, ("", -1)
    for i, base, target, _ in items:
        d = _away(composite8(base, rgb8, mode, pct, space), target)
        per[i] = d
        if d > worst[1]:
            worst = (i, d)
    return Solved(mode, rgb_hex(rgb8), pct, per, worst)


def _away(rgb8, target):
    return _hypot(*(a - b for a, b in zip(_srgb_to_oklab(*(v / 255 for v in rgb8)), target)))


# ── the recipe ──────────────────────────────────────────────────────────────────────────────────


def targets_of(ramp, steps):
    """What a ramp's flat should land on, read off its own steps: (shadow, light, rim), the first darker, the first
    lighter and the lightest. A side with no step takes it from the ramp as generated; where that has none either,
    the base stands in."""

    def side(dark, last=False):
        for listed in (((s.step, s.oklch) for s in steps), generate_ramp(ramp)):
            on = [x for x in listed if (x[0] > 0 if dark else x[0] < 0)]
            if on:
                return (max if last else min)(on, key=lambda x: abs(x[0]))[1]
        return ramp["base"]

    return tuple(side(True)), tuple(side(False)), tuple(side(False, True))


def solve_steps(flats, space="srgb", light_mode="add"):
    """The layers for these flats (at least one). The Shadow belongs to the character and the Cast shadow to the backdrop,
    as in a real file; with nothing but background flats they stand in as the character."""
    backs = [f for f in flats if f.background]
    chars = flats if len(backs) == len(flats) else [f for f in flats if not f.background]

    def item(f, target, base=None):
        return f.id, base or hex_rgb(f.hex), to_oklab(target), STAR_WEIGHT if f.star else 1

    shadow = yield from _solve_layer("multiply", [item(f, f.shadow) for f in chars], space)
    cast = None
    if backs and chars is not flats:
        cast = yield from _solve_layer("multiply", [item(f, f.shadow) for f in backs], space)

    # One layer cannot always fit every flat. A second goes to those the first leaves muddy (the starred ones first), then
    # to the ones furthest off, at most two; it is kept if it helps the worst by 15 % or clears a muddy flag.
    shadow2, clip = None, []
    first = hex_rgb(shadow.hex)
    dirty = [f for f in chars if is_muddy(f, shade_flat(f.hex, [shadow], space), f.shadow)]
    dirty_ids = {f.id for f in dirty}
    picked = sorted(dirty, key=lambda f: -f.star)
    picked += sorted(
        (f for f in chars if shadow.dist[f.id] > OFF and f.id not in dirty_ids), key=lambda f: -shadow.dist[f.id]
    )
    picked = picked[:2]
    if picked and len(picked) < len(chars):
        ids = [f.id for f in picked]
        second = [
            item(f, f.shadow, composite8(hex_rgb(f.hex), first, "multiply", shadow.pct, space))
            for f in chars
            if f.id in ids
        ]
        s = yield from _solve_layer("multiply", second, space)
        before = max(shadow.dist[i] for i in ids)
        if s.worst[1] < before * 0.85 or any(
            f.id in ids and not is_muddy(f, shade_flat(f.hex, [shadow, s], space), f.shadow) for f in dirty
        ):
            shadow2, clip = s, ids
    light = yield from _solve_layer(light_mode, [item(f, f.light) for f in chars], space)
    return Recipe(space, shadow, shadow2, clip, cast, light)


def solve_recipe(flats, space="srgb", light_mode="add"):
    return finish(solve_steps(flats, space, light_mode))


def shade_flat(hex6, layers, space="srgb"):
    """A flat's colour under layers applied in order, bottom first."""
    px = hex_rgb(hex6)
    for l in layers:
        px = composite8(px, hex_rgb(l.hex), l.mode, l.pct, space)
    return rgb_hex(px)


def fit_word(worst, name):
    return "close" if worst < CLOSE else f"near, a little off on {name}" if worst < OFF else f"off on {name}"


def _tone(d):
    return "good" if d < CLOSE else "bad" if d >= OFF else None


# ── muddy ───────────────────────────────────────────────────────────────────────────────────────

_MUD_RATIO, _MUD_HUE, _SKIN_FLOOR, _HUED, _HUE_MIN = 0.6, 25, 0.035, 0.03, 0.05


def is_muddy(flat, shaded, target):
    """Does the shaded flat go muddy against its target: it loses most of its colour, it is skin with almost none left, or
    its hue turns far without gaining colour. False, or which: "colour", "skin" or "hue"."""
    _, c, h = hex_to_oklch(shaded)
    _, tc, th = target
    if tc >= _HUED and c / tc < _MUD_RATIO:
        return "colour"
    if flat.material == "skin" and c < _SKIN_FLOOR and c < tc * 0.9:
        return "skin"
    if tc >= _HUE_MIN and c >= _HUED / 2 and abs(math.fmod(h - th + 540, 360) - 180) > _MUD_HUE and c <= tc:
        return "hue"
    return False


def shadow_stack(flat, r, on):
    """The layers that land on a flat in shadow, bottom first; `on` holds the keys of the layers shown."""
    if flat.background and r.cast:
        return [r.cast] if "cast" in on else []
    out = [r.shadow] if "shadow" in on else []
    if r.shadow2 and flat.id in r.clip and "shadow2" in on and "shadow" in on:
        out.append(r.shadow2)
    return out


def shaded(flat, r, on):
    """(the flat in shadow, the flat in the light) as hexes under the layers shown."""
    lit = [r.light] if "light" in on and not (flat.background and r.cast) else []
    return shade_flat(flat.hex, shadow_stack(flat, r, on), r.space), shade_flat(flat.hex, lit, r.space)


def muddy(flats, r, on):
    """(flat, "shadow" or "light", kind) for the flats that go muddy under the layers shown."""
    out = []
    for f in flats:
        lit = [r.light] if "light" in on and not (f.background and r.cast) else []
        for zone, stack, target in (("shadow", shadow_stack(f, r, on), f.shadow), ("light", lit, f.light)):
            kind = stack and is_muddy(f, shade_flat(f.hex, stack, r.space), target)
            if kind:
                out.append((f, zone, kind))
    return out


# ── the list, and the list as text ──────────────────────────────────────────────────────────────


def rows_of(r, flats, light, shadow, rim, mood, on):
    """The layers, top of the stack first. `rim` and `mood` are the percents of the two you set by hand."""
    names = {f.id: f.name for f in flats}

    def solved(key, label, s, shown, note, fit=None, tone=""):
        return Row(
            key,
            label,
            s.mode,
            s.hex,
            s.pct,
            shown,
            note,
            fit or fit_word(s.worst[1], names[s.worst[0]]),
            _tone(s.worst[1]) if tone == "" else tone,
        )

    out = [
        Row("rim", "Rim", "add", typed_hex(light), rim, "rim" in on, "over the character", "set by you", None),
        Row(
            "mood",
            "Mood",
            "overlay",
            typed_hex(shadow),
            mood,
            "mood" in on,
            "over the whole picture",
            "set by you",
            None,
        ),
        solved("light", "Light", r.light, "light" in on, "over the character"),
    ]
    above = ""
    if r.shadow2:
        clip = [names[i] for i in r.clip]
        above = f"; the layer above adjusts {' and '.join(clip)}"
        fit = (
            f"{fit_word(r.shadow2.worst[1], names[r.shadow2.worst[0]])}, Shadow under it"
            if "shadow" in on
            else "needs the Shadow under it"
        )
        out.append(
            solved(
                "shadow2",
                "Shadow 2",
                r.shadow2,
                "shadow2" in on and "shadow" in on,
                f"clipped to: {', '.join(clip)}",
                fit,
            )
        )
    word = fit_word(r.shadow.worst[1], names[r.shadow.worst[0]])
    out.append(
        solved(
            "shadow",
            "Shadow",
            r.shadow,
            "shadow" in on,
            "clipped to the character",
            word + above,
            None if r.shadow2 else _tone(r.shadow.worst[1]),
        )
    )
    if r.cast:
        out.append(solved("cast", "Cast shadow", r.cast, "cast" in on, "on the background"))
    return out


def recipe_text(rows, space="srgb"):
    """The layers shown as plain text, top of the stack first."""
    return "\n".join(
        ["Layers (linear)" if space == "linear" else "Layers"]
        + [f"{r.name}: {MODE_NAME[r.mode]} {r.hex} at {r.pct}%, {r.note}" for r in rows if r.on]
    )
