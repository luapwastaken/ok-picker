"""The Layers tool's picture without the drawing: which flat each part of the still life shows, and the layers or the ramps'
own steps laid over its pixels (Design Tools' renderer/tools/illustration/layers.ts). stillview.py draws the shapes.

A cell is what some pixels have in common: (how much of it each part covers, the part with the most, and how much the
shadow, light and rim shapes cover)."""

from .layers import composite8, hex_rgb
from .okcolor import js_round

PARTS = ("box", "ball", "can", "table", "wall")
_LIKES = {"table": ("wood", "stone", "paper"), "wall": ("paper", "stone", "wood")}  # the materials a part usually has


def default_parts(flats):
    """part -> flat id, for flats given as (id, material): a material the part likes, then the unused ones in order, then
    round again. None without flats."""
    out = {}

    def liked(part, some):
        return next((f for m in _LIKES.get(part, ()) for f in some if f[1] == m), None)

    def free():
        return [f for f in flats if f[0] not in out.values()]

    for part in PARTS:
        f = liked(part, free())
        out[part] = f and f[0]
    for part in PARTS:
        if not out[part]:
            f = next(iter(free()), None)
            out[part] = f and f[0]
    for n, part in enumerate(PARTS):
        if not out[part] and flats:
            out[part] = (liked(part, flats) or flats[n % len(flats)])[0]
    return out


def paint_flats(cells, flats):
    """An 8-bit colour for each cell. `flats` is the colour of each part, in the order of PARTS."""
    return [
        flats[c[1]]
        if c[0][c[1]] == 1
        else tuple(js_round(sum(k * f[ch] for k, f in zip(c[0], flats))) for ch in range(3))
        for c in cells
    ]


def paint_layers(cells, flats, rows, cast=(), second=None, space="srgb"):
    """The flats under the layers of `rows` (layers.rows_of), bottom first. `cast`: the parts the Cast shadow lands on, by
    their place in PARTS; `second`: those the second Shadow is clipped to."""
    by = {r.key: r for r in rows}
    chars = [i for i in range(len(PARTS)) if i not in cast]
    steps = [
        ("cast", 2, cast),
        ("shadow", 2, chars),
        ("shadow2", 2, second or ()),
        ("light", 3, chars),
        ("mood", None, None),
        ("rim", 4, None),
    ]
    steps = [(hex_rgb(by[k].hex), by[k].mode, by[k].pct, mask, clip) for k, mask, clip in steps if k in by and by[k].on]
    out = []
    for cell, px in zip(cells, paint_flats(cells, flats)):
        covers = cell[0]
        for rgb, mode, pct, mask, clip in steps:
            c = cell[mask] if mask else 1
            if c and clip is not None:
                c *= sum(covers[i] for i in clip)
            if c > 0:
                px = composite8(px, rgb, mode, pct, space, c)
        out.append(px)
    return out


def paint_targets(cells, flats, targets):
    """The flats with each part's own (shadow, light, rim) colours in the same shapes; None leaves a part flat."""
    out = []
    for cell, px in zip(cells, paint_flats(cells, flats)):
        for c, to in zip(cell[2:], targets[cell[1]] or ()):
            if c > 0:
                px = tuple(js_round(a + (b - a) * c) for a, b in zip(px, to))
        out.append(px)
    return out
