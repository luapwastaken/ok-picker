"""Sizes and positions for the docker, with no Qt: how tall an area is at a docker width, how coarse its grid is,
where the Wheel's ring and square are, which ticks fit, and what a drag on a track means. The widgets only draw."""

import math

from .arith import clamp, round_to, wrap_hue
from .okcolor import js_round

AREA_RATIO = 0.75  # an area's height is this much of its width...
AREA_MAX = 320  # ...up to this many pixels
AREA_MIN = 110
WHEEL_MAX = 300
WHEEL_MIN = 140
RING_MIN = 14  # the hue ring is never thinner than this (the marker rides in it)
GRID_MIN, GRID_MAX, GRID_STEP = 48, 96, 8  # the coarse grid an area is painted from, across
SNAP_PX = 4  # a drag this near the sRGB edge of the C track lands on it


def area_height(w):
    """The height of an area (or a plane's drawing) `w` pixels wide."""
    return int(clamp(round(w * AREA_RATIO), AREA_MIN, AREA_MAX))


def wheel_side(w):
    """The side of the Wheel's square box at docker width `w`."""
    return int(clamp(w, WHEEL_MIN, WHEEL_MAX))


def grid_dims(w, h):
    """The (across, down) cells of the grid an area `w` x `h` pixels is painted from, in steps of GRID_STEP so a resize
    by a few pixels keeps the cached art."""
    gw = int(clamp(GRID_STEP * js_round(max(w, 1) / 4 / GRID_STEP), GRID_MIN, GRID_MAX))
    gh = max(24, js_round(gw * h / max(w, 1)))
    return gw, gh


def fit_columns(mins, width, gap=4):
    """How many columns a row of controls with these minimum widths needs to fit `width`: all on one line if they fit, else
    the next number of columns that divides them evenly (each column as wide as its widest control), down to one."""
    n = len(mins)
    for cols in range(n, 1, -1):
        if n % cols == 0 and sum(max(mins[c::cols]) for c in range(cols)) + gap * (cols - 1) <= width:
            return cols
    return 1


def wheel_geometry(side):
    """The Wheel in a `side` x `side` box: centre, outer and inner radius of the hue ring, and the side of the square
    area inside it (it keeps clear of the ring by the marker's size)."""
    outer = side / 2 - 8  # the ring marker is drawn at the ring's middle, so only the ring itself must fit
    thick = max(RING_MIN, side * 0.09)
    inner = outer - thick
    sq = max(40.0, inner * math.sqrt(2) - 12)
    return {"cx": side / 2, "cy": side / 2, "outer": outer, "inner": inner, "thick": thick, "square": sq}


def wheel_hit(geo, x, y):
    """What a press at (x, y) of the Wheel's box lands on: 'ring', 'area' or None (the hole between them)."""
    dx, dy = x - geo["cx"], y - geo["cy"]
    r = math.hypot(dx, dy)
    half = geo["square"] / 2 + 8  # the area's marker reaches 8 past its edge
    if abs(dx) <= half and abs(dy) <= half and r < geo["inner"]:
        return "area"
    if geo["inner"] - 2 <= r <= geo["outer"] + 4:
        return "ring"
    return None


def hue_at(geo, x, y):
    """The hue (0.1 steps, red at the top, clockwise) of the angle from the Wheel's centre to (x, y): unclamped, so a drag
    that leaves the ring still steers it."""
    dx, dy = x - geo["cx"], y - geo["cy"]
    return round_to(wrap_hue(math.degrees(math.atan2(dx, -dy))), 1)


def ring_point(geo, hue):
    """Where the hue marker sits: the middle of the ring at this hue."""
    r = (geo["outer"] + geo["inner"]) / 2
    a = math.radians(hue)
    return (geo["cx"] + r * math.sin(a), geo["cy"] - r * math.cos(a))


def thin_ticks(centres, widths, gap=4):
    """Which labels fit: indices (left to right) whose boxes, centred on `centres` and as wide as `widths`, keep `gap`
    pixels between them. The first and the last are kept when they fit."""
    keep, edge = [], -1e9
    for i, (c, w) in enumerate(zip(centres, widths)):
        if c - w / 2 >= edge + gap:
            keep.append(i)
            edge = c + w / 2
    return keep


def track_value(frac, lo, hi, step, precision, vmin, vmax, snap=None, width=0, alt=False):
    """The number a drag at `frac` (0..1 along a track that spans lo..hi) means, as a NumberField would hold it.
    Near the end of sRGB (`snap`, a value) within SNAP_PX pixels of a `width` px track the needle lands on it, just
    inside; Alt drags free."""
    v = clamp(round_to(lo + js_round(frac * (hi - lo) / step) * step, precision), vmin, vmax)
    if snap is not None and not alt and width and abs(frac - (snap - lo) / (hi - lo)) * width < SNAP_PX:
        v = min(vmax, int(snap * 1e4) / 1e4)
    return v


def track_frac(value, lo, hi):
    """Where a value sits on a track that spans lo..hi, 0..1."""
    return clamp((value - lo) / (hi - lo), 0.0, 1.0) if hi > lo else 0.0
