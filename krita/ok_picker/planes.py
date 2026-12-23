"""The OKLCH style's three planes, as coarse grids of colours with their gamut edges.

A port of Design Tools' src/shared/color/plane.ts (and planePixels, gamutEdges, planeAxis of picker.ts).
One slice of the colour solid with the third value fixed: L by C at H ("lc"), C by H at L ("ch"), H by L at
C ("hl"); L is vertical on every plane. Each `*_art` returns a `PlaneArt`: a w x rows RGBA byte grid (top row
first) where alpha 255 is a colour inside sRGB, 90 a colour only Display P3 holds (clipped to sRGB), 0 clear;
plus the sRGB and P3 gamut edges as polylines in pixel units, and `empty`. Draw the grid small (about
64 x 48) and let the widget scale it up.

Positions are (u, v), each 0..1 from the left and from the BOTTOM of the plane.
"""

import functools
import math

from . import fast, okcolor
from .jsnum import fixed, to_fixed
from .okcolor import js_round
from .value import hold_value

# the chroma axis of the C by H plane: the C field's maximum (sRGB peaks near 0.32, P3 near 0.36)
CMAX = 0.4
BARE = 0.004  # a value this near black or white has a single colour: the held plane has nothing to draw
DIM = 90  # alpha of a colour only Display P3 can show
SLIVER = 0.03  # a plane no wider than this is only a sliver by the grey axis: there is nothing to pick
RAD = math.pi / 180
STEP_C = 0.006  # the chroma step between the L samples of one column of the held plane
GREY_STRIP = 0.02  # below this chroma the H strip would be a grey bar, so it is painted at FLOOR instead
FLOOR = 0.1

# the three planes: which channel is fixed, and what the axes are
PLANES = {
    "lc": {"fixed": "h", "x": "c", "y": "l", "name": "Lightness by chroma"},
    "ch": {"fixed": "l", "x": "h", "y": "c", "name": "Chroma by hue"},
    "hl": {"fixed": "c", "x": "h", "y": "l", "name": "Lightness by hue"},
}
EMPTY_TEXT = {"ch": "Only grey fits at this lightness", "hl": "No colours at this chroma", "lc": ""}
# the fixed channel's step for the cache: the H field's 0.1, L's 0.005, C's 0.002
_STEP = {"lc": 0.1, "ch": 0.005, "hl": 0.002}
_FIXED = {"lc": 2, "ch": 0, "hl": 1}  # index of the fixed channel in an (L, C, H) triple
HUE_TICKS = (0, 90, 180, 270, 360)
Y_LABELS = {"l": ("100", "50", "0"), "c": (".40", ".20", "0")}
STEPS = {"l": 0.01, "c": 0.002, "h": 1}  # one arrow press, in each channel's own steps (Shift x10)


class PlaneArt:
    """RGBA bytes (w x rows, top row first), the edges as lists of runs of (x, y) pixel points, and `empty`."""

    __slots__ = ("w", "rows", "px", "srgb", "p3", "empty")

    def __init__(self, w, rows, px, srgb, p3, empty):
        self.w, self.rows, self.px, self.srgb, self.p3, self.empty = w, rows, px, srgb, p3, empty


# ── geometry ──


def plane_hue(h):
    """The hue the plane is drawn at: the H field's 0.1 steps."""
    return js_round(h * 10) / 10


def plane_fixed(pid, o):
    """The fixed value, quantised: a plane is redrawn only when this changes."""
    step = _STEP[pid]
    return js_round(o[_FIXED[pid]] / step) * step


def _axis_ceil(c, step=0.05):
    return math.ceil(c / step - 1e-9) * step


@functools.lru_cache(maxsize=1024)
def plane_axis(h):
    """The L by C plane's chroma axis at this hue: P3's widest point rounded up to a 0.05 step, so every hue
    fills the plane, capped at the C field's 0.4. It depends on the hue only (use plane_hue(h))."""
    widest = 0.0
    for i in range(1, 64):
        widest = max(widest, okcolor.max_chroma_dt(i / 64, h, "p3"))
    return min(0.4, _axis_ceil(widest))


def plane_scale(pid, axis):
    """The plane's full scale on x and y (in the units of the axes: C, H degrees or L)."""
    if pid == "lc":
        return (axis, 1)
    return (360, CMAX) if pid == "ch" else (360, 1)


def plane_point(pid, o, axis):
    """Where a colour sits on the plane (u, v): 0..1 from the left and from the bottom (past 0..1 off the scale)."""
    l, c, h = o
    kx, ky = plane_scale(pid, axis)
    if pid == "lc":
        return (c / kx, l)
    return (h / kx, c / ky) if pid == "ch" else (h / kx, l)


def plane_colour(pid, u, v, o, axis):
    """The colour at a point of the plane: its two channels from the point, the fixed one from `o`."""
    l, c, h = o
    kx, ky = plane_scale(pid, axis)
    if pid == "lc":
        return (v, u * kx, h)
    return (l, v * ky, u * kx) if pid == "ch" else (v, c, u * kx)


def plane_ticks(pid, axis):
    """(x ticks, y labels): x as [(value, label, fraction 0..1 along the axis)], y labels top to bottom."""
    if pid == "lc":
        step = 0.1 if axis > 0.25 and js_round(axis * 100) % 10 == 0 else 0.05
        vals = [i * step for i in range(js_round(axis / step) + 1)]
        xs = [(t, _tick(t), t / axis) for t in vals]
    else:
        xs = [(t, str(t), t / 360) for t in HUE_TICKS]
    return xs, Y_LABELS[PLANES[pid]["y"]]


def _tick(v):
    if v == 0:
        return "0"
    s = to_fixed(v, 2)
    return s[1:] if s.startswith("0") else s


def fixed_text(pid, o):
    """The caption's fixed channel, as the plane shows it: H 40.0, L 62.5 or C 0.120."""
    l, c, h = o
    return {"lc": f"H {to_fixed(h, 1)}", "ch": f"L {to_fixed(l * 100, 1)}", "hl": f"C {to_fixed(c, 3)}"}[pid]


# ── pixels ──


def _clamped8(x):
    """A Uint8ClampedArray store: clamp to 0..255, round half to even."""
    return 0 if x <= 0 else 255 if x >= 255 else round(x)


def _px1(n):
    return fixed(n, 1)


def _column_runs(ys):
    """An edge given by a y per pixel column, None where the column has none: runs of columns, each its own piece."""
    runs, cur = [], None
    for x, y in enumerate(ys):
        if y is None:
            cur = None
        else:
            if cur is None:
                cur = []
                runs.append(cur)
            cur.append((_px1(x + 0.5), _px1(y)))
    return runs


def _row_run(edge, w, axis):
    return [
        [(0.0, 0.0)] + [(_px1(c / axis * w), _px1(y + 0.5)) for y, c in enumerate(edge)] + [(0.0, float(len(edge)))]
    ]


def gamut_edges(h, rows):
    """Both gamut edges, one chroma per pixel row of the L by C plane at hue h: (srgb, p3)."""
    ls = [1 - (y + 0.5) / rows for y in range(rows)]
    return [okcolor.max_chroma_dt(l, h, "srgb") for l in ls], [okcolor.max_chroma_dt(l, h, "p3") for l in ls]


def lc_art(h, w, rows, axis):
    """L by C at hue `h`, chroma 0..`axis` across."""
    es, ep = gamut_edges(h, rows)
    px = bytearray(w * rows * 4)
    ca, sa = math.cos(h * math.pi / 180), math.sin(h * math.pi / 180)
    for y in range(rows):
        l = 1 - (y + 0.5) / rows
        for x in range(w):
            c = (x + 0.5) / w * axis
            if c > ep[y]:
                break
            r, g, b = okcolor.oklab_to_linear(l, c * ca, c * sa)
            i = (y * w + x) * 4
            px[i] = _clamped8(okcolor.linear_to_srgb(r) * 255)
            px[i + 1] = _clamped8(okcolor.linear_to_srgb(g) * 255)
            px[i + 2] = _clamped8(okcolor.linear_to_srgb(b) * 255)
            px[i + 3] = 255 if c <= es[y] else DIM
    return PlaneArt(w, rows, px, _row_run(es, w, axis), _row_run(ep, w, axis), False)


def _put(px, i, v, alpha):
    px[i] = fast.to8(v[0])
    px[i + 1] = fast.to8(v[1])
    px[i + 2] = fast.to8(v[2])
    px[i + 3] = alpha


def ch_art(l, w, rows):
    """C by H at lightness `l`: hue across, chroma up to CMAX; the edges are one chroma per column."""
    px = bytearray(w * rows * 4)
    s, p = [0.0] * w, [0.0] * w
    empty = True
    for x in range(w):
        h = (x + 0.5) / w * 360 * RAD
        ca, sa = math.cos(h), math.sin(h)
        s[x] = min(CMAX, fast.edge_chroma(l, ca, sa, False))
        p[x] = min(CMAX, fast.edge_chroma(l, ca, sa, True))
        if s[x] > SLIVER:
            empty = False
        for y in range(rows - 1, -1, -1):
            c = (rows - y - 0.5) / rows * CMAX
            if c > p[x]:
                break
            _put(px, (y * w + x) * 4, fast.lrgb(l, c * ca, c * sa), 255 if c <= s[x] else DIM)
    return PlaneArt(
        w,
        rows,
        px,
        _column_runs([(1 - c / CMAX) * rows for c in s]),
        _column_runs([(1 - c / CMAX) * rows for c in p]),
        empty,
    )


def hl_art(c, w, rows):
    """H by L at chroma `c`: hue across, lightness up. At a fixed chroma the L that fits is one run per hue."""
    px = bytearray(w * rows * 4)
    s_top, s_bot, p_top, p_bot = ([None] * w for _ in range(4))
    empty = True
    for x in range(w):
        h = (x + 0.5) / w * 360 * RAD
        a, b = c * math.cos(h), c * math.sin(h)
        for y in range(rows):
            v = fast.lrgb(1 - (y + 0.5) / rows, a, b)
            if not fast.in_p3(v):
                continue
            srgb = fast.in_srgb(v)
            _put(px, (y * w + x) * 4, v, 255 if srgb else DIM)
            if p_top[x] is None:
                p_top[x] = y
            p_bot[x] = y + 1
            if srgb:
                empty = False
                if s_top[x] is None:
                    s_top[x] = y
                s_bot[x] = y + 1
    return PlaneArt(
        w, rows, px, _column_runs(s_top) + _column_runs(s_bot), _column_runs(p_top) + _column_runs(p_bot), empty
    )


def _hold_curve(target, ca, sa):
    """One hue's iso-value curve: L at chroma 0, STEP_C, 2 STEP_C ... while the colour stays in sRGB, then the
    last sample at the edge itself (where the value is no longer reachable). Each solve starts from the L before it."""
    cs = [0.0]
    ls = [fast.solve_l(target, 0, ca, sa, target**0.73)]  # a grey's L is the cube root of its linear value
    k = 1
    while k * STEP_C < CMAX:
        c = k * STEP_C
        l = fast.solve_l(target, c, ca, sa, ls[-1])
        if fast.holds(target, l, c, ca, sa):
            cs.append(c)
            ls.append(l)
            k += 1
            continue
        lo, hi, l_lo = cs[-1], c, ls[-1]
        for _ in range(12):
            m = (lo + hi) / 2
            lm = fast.solve_l(target, m, ca, sa, l_lo)
            if fast.holds(target, lm, m, ca, sa):
                lo, l_lo = m, lm
            else:
                hi = m
        if lo > cs[-1]:
            cs.append(lo)
            ls.append(l_lo)
        break
    return cs, ls


def held_ch_art(target, w, rows):
    """C by H with every point at the value `target` (0..1): each pixel's L is solved, so the plane is the literal
    "hold this value" slice. Only the sRGB edge exists (the chroma past it has no colour at this value)."""
    px = bytearray(w * rows * 4)
    if target < BARE or target > 1 - BARE:
        return PlaneArt(w, rows, px, [], [], True)
    edge = [0.0] * w
    for x in range(w):
        h = (x + 0.5) / w * 360 * RAD
        ca, sa = math.cos(h), math.sin(h)
        cs, ls = _hold_curve(target, ca, sa)
        top = len(cs) - 1
        if not top:  # no chroma at this value and hue
            continue
        edge[x] = cs[top]
        for y in range(rows - 1, -1, -1):
            c = (rows - y - 0.5) / rows * CMAX
            if c > cs[top]:
                break
            i = min(math.floor(c / STEP_C), top - 1)
            t = fast.clamp01((c - cs[i]) / (cs[i + 1] - cs[i]))
            _put(px, (y * w + x) * 4, fast.lrgb(ls[i] + (ls[i + 1] - ls[i]) * t, c * ca, c * sa), 255)
    return PlaneArt(w, rows, px, _column_runs([(1 - c / CMAX) * rows for c in edge]), [], False)


def plane_art(pid, fixed_value, w, rows, axis=None, target=None):
    """The plane's art; `fixed_value` is the fixed channel (H, L or C), `target` the value held (the lock on),
    which changes only the C by H plane. `axis` is only for L by C (plane_axis(plane_hue(h)))."""
    if pid == "lc":
        return lc_art(fixed_value, w, rows, plane_axis(fixed_value) if axis is None else axis)
    if pid == "ch":
        return ch_art(fixed_value, w, rows) if target is None else held_ch_art(target, w, rows)
    return hl_art(fixed_value, w, rows)


# ── the iso-value lines drawn over the L by C and H by L planes ──


def lc_contour(target, hue, w, rows, axis):
    """The value lock's line over the L by C plane: from the grey axis out to the most chroma sRGB has at this
    value, 49 points in pixel units."""
    top = hold_value(target, 0.5, hue)[1]
    pts = []
    for i in range(49):
        c = top * i / 48
        pts.append((_px1(c / axis * w), _px1((1 - hold_value(target, c, hue)[0]) * rows)))
    return pts


def hl_contour(target, c, w, rows):
    """The same line on the H by L plane: the L that holds the value at each hue, at this chroma (chroma gives
    way where sRGB runs out), 91 points."""
    return [(_px1(i / 90 * w), _px1((1 - hold_value(target, c, i * 4)[0]) * rows)) for i in range(91)]


# ── the L and H strips: colours where sRGB has them, clear where it doesn't ──


class StripArt:
    """One row of RGBA (`w` px); `ends` are 0..1 along the strip where a run of sRGB colours begins or ends;
    `floor` says the strip is painted at a floor chroma (the colour is a grey, where hue is invisible)."""

    __slots__ = ("px", "ends", "floor")

    def __init__(self, px, ends, floor):
        self.px, self.ends, self.floor = px, ends, floor


def _strip(w, at):
    px = bytearray(w * 4)
    ends, was = [], False
    for x in range(w):
        v = fast.lrgb(*at((x + 0.5) / w))
        now = fast.in_srgb(v)
        if now:
            _put(px, x * 4, v, 255)
        if x > 0 and now != was:
            ends.append(x / w)
        was = now
    return StripArt(px, ends, False)


def l_strip(c, h, w):
    """The L strip: lightness 0..1 at this chroma and hue."""
    a, b = c * math.cos(h * RAD), c * math.sin(h * RAD)
    return _strip(w, lambda t: (t, a, b))


def h_strip(l, c, w):
    """The H strip: hue 0..360 at this lightness and chroma; at a grey, at the floor chroma (or the most sRGB
    has at that hue)."""
    floor = c < GREY_STRIP

    def at(t):
        ca, sa = math.cos(t * 360 * RAD), math.sin(t * 360 * RAD)
        cc = min(FLOOR, fast.edge_chroma(l, ca, sa, False)) if floor else c
        return (l, cc * ca, cc * sa)

    art = _strip(w, at)
    art.floor = floor
    return art
