"""The art the areas and planes are painted from: a coarse grid per fixed value, built once and kept (Design Tools'
planeImage cache). No Qt: the widgets turn an `Art` into an image."""

from collections import OrderedDict

from . import areas, planes


class LRU:
    """A small least-recently-used cache: `get(key, make)` builds a missing value once."""

    def __init__(self, keep=32):
        self.keep = keep
        self.items = OrderedDict()
        self.built = 0  # how many values were made (the tests count redraws with it)

    def get(self, key, make):
        if key in self.items:
            self.items.move_to_end(key)
            return self.items[key]
        value = make()
        self.built += 1
        self.items[key] = value
        if len(self.items) > self.keep:
            self.items.popitem(last=False)
        return value


class Art:
    """A w x rows RGBA grid (top row first), the gamut edges as runs of pixel points (grid units), and `empty`."""

    __slots__ = ("w", "rows", "px", "srgb", "p3", "empty", "image")

    def __init__(self, w, rows, px, srgb=(), p3=(), empty=False):
        self.w, self.rows, self.px, self.srgb, self.p3, self.empty = w, rows, px, srgb, p3, empty
        self.image = None  # the widget's image of it, made once


def area_ref(kind, vals, value):
    """What the area's grid depends on: the hue to the degree (HSB, HSL), the red (RGB) or the plane's hue (OKLCH)."""
    if kind in ("hsb", "hsl"):
        return int(vals[0] + 0.5) % 360
    if kind == "rgb":
        return int(vals[0])
    return planes.plane_hue(value[2])


def area_key(kind, ref, gw, gh):
    return ("area", kind, ref, gw, gh)


def _from_grid(px, art, gw, gh):
    if art is None:
        return Art(gw, gh, px)
    return Art(gw, gh, px, art.srgb, art.p3, art.empty)


def build_area(kind, ref, gw, gh):
    """The area's art at `ref` (see area_ref): an opaque grid, with the gamut edges for OKLCH."""
    if kind == "oklch":
        h = ref
        px, art = areas.area_grid("oklch", (0, 0, h), gw, gh, planes.plane_axis(h))
        return _from_grid(px, art, gw, gh)
    px, art = areas.area_grid(kind, ref, gw, gh)
    return _from_grid(px, art, gw, gh)


def held_target(pid, target):
    """The value the C by H plane is drawn at, quantised (it doesn't depend on L, so a drag with the hold on never
    redraws it); None on any other plane or with no hold."""
    return round(target * 500) / 500 if pid == "ch" and target is not None else None


def plane_key(pid, o, target, gw, gh):
    """What the plane's art depends on: the plane, its fixed value (quantised; none when the held value replaces it),
    the chroma axis, and the grid."""
    held = held_target(pid, target)
    fixed = 0 if held is not None else (planes.plane_hue(o[2]) if pid == "lc" else planes.plane_fixed(pid, o))
    axis = planes.plane_axis(planes.plane_hue(o[2])) if pid == "lc" else 0
    return ("plane", pid, fixed, held, axis, gw, gh)


def build_plane(key):
    _, pid, fixed, held, axis, gw, gh = key
    art = planes.plane_art(pid, fixed, gw, gh, axis or None, held)
    return Art(gw, gh, art.px, art.srgb, art.p3, art.empty)
