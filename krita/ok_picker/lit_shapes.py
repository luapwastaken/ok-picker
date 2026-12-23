"""The shapes the lit object can have, a ball, a block and three cloths, and `surface_steps`, which draws one as a surface:
which pixels it covers and which way each faces."""

import functools
import math
from array import array
from collections import OrderedDict
from .okcolor import js_round
from .space import RAD, clamp, smooth


SHAPES = (("sphere", "Sphere"), ("cube", "Cube"), ("cloth", "Cloth"))


FOLDS = (("curtain", "Curtain"), ("drape", "Drape"), ("crumple", "Crumple"))


def _norm(x, y, z):
    l = math.sqrt(x * x + y * y + z * z) or 1
    return x / l, y / l, z / l


# ── the cloths: a height z(x, y) over the picture (-1..1), the outline they hang in, and how closed in each fold is ──

_TOP, _HEM = 0.76, -0.74


def _curtain_fold(x):
    u = (x / 0.64 + 1) / 2
    return -math.cos(4 * math.pi * (u + 0.05 * math.sin(2 * math.pi * u)))


def _drop(y):
    return 0.3 + 0.7 * clamp((_TOP - y) / (_TOP - _HEM), 0, 1)


class _Curtain:
    xmax = 0.64

    def half(self, y):
        return self.xmax

    def top(self, x):
        return _TOP

    def hem(self, x):
        return _HEM

    def z(self, x, y):
        return 0.15 * _drop(y) * _curtain_fold(x)

    def open(self, x, y, z):
        return 1 - 0.4 * ((1 - _curtain_fold(x)) / 2) * _drop(y)


def _fan(x, y, side):
    """The folds that fan out from one of the swag's pins: -1 in a valley, 1 on a ridge."""
    dx, dy = (x - side * 0.58) * -side, 0.74 - y
    return math.cos(13 * math.atan2(dx, dy) + 0.7) * smooth(0.02, 1, math.hypot(dx, dy))


def _swag(x, y):
    right = smooth(-0.35, 0.35, x)
    return (1 - right) * _fan(x, y, -1) + right * _fan(x, y, 1)


class _Drape(_Curtain):
    def top(self, x):
        return 0.74 - 0.3 * (1 - clamp(abs(x) / 0.58, 0, 1) ** 2)

    def hem(self, x):
        return _HEM + 0.03 * math.sin(5 * x)

    def z(self, x, y):
        return 0.11 * _swag(x, y) + 0.05 * (1 - (x / 0.64) ** 2) * clamp((0.9 - y) / 1.6, 0, 1)

    def open(self, x, y, z):
        return 1 - 0.38 * ((1 - _swag(x, y)) / 2) * smooth(0, 0.6, 0.74 - y)


def _hash(i, salt):
    h = (i * 374761393 + salt * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)) / 4294967296


def _creases(n, salt, half, width, amp):
    out = []
    for i in range(n):
        a = math.pi * _hash(i, salt + 1)

        def mix(r, k, i=i):
            return r[0] + (r[1] - r[0]) * _hash(i, salt + k)

        out.append(
            (
                1.3 * (_hash(i, salt + 2) - 0.5),
                1.5 * (_hash(i, salt + 3) - 0.5),
                math.cos(a),
                math.sin(a),
                mix(half, 4),
                mix(width, 5),
                mix(amp, 6),
            )
        )
    return out


class _Crumple(_Curtain):
    xmax = 0.66
    creases = _creases(9, 10, (0.45, 0.85), (0.06, 0.1), (0.06, 0.1)) + _creases(
        14, 40, (0.18, 0.4), (0.025, 0.045), (0.012, 0.022)
    )

    def half(self, y):
        return 0.62 + 0.03 * math.sin(5 * y + 1) + 0.015 * math.sin(13 * y)

    def top(self, x):
        return _TOP - 0.02 + 0.03 * math.sin(7 * x + 1)

    def hem(self, x):
        return _HEM + 0.03 * math.sin(9 * x)

    def z(self, x, y):
        z = 0.0
        for gx, gy, c, s, half, width, amp in self.creases:
            dx, dy = x - gx, y - gy
            a = abs(dx * c + dy * s) / half
            if a >= 1:
                continue
            across = abs(dy * c - dx * s) / width
            if across > 8:
                continue
            a = 1 - a * a
            z += amp * (1 / (1 + across * across) - 0.4 / (1 + across * across / 6.25)) * (1 - across / 8) * a * a
        return z + 0.04 * math.sin(2.3 * x + 0.6) * math.sin(1.9 * y + 1.1)

    def open(self, x, y, z):
        return 1 - 0.38 * clamp(0.3 - z / 0.05, 0, 1)


_CLOTHS = {"curtain": _Curtain(), "drape": _Drape(), "crumple": _Crumple()}


# ── the shapes: each gives (normal x, y, z, openness, thickness, height) at a point, or None for a miss ──


def _sphere(x, y):
    x, y = x / 0.64, (y - 0.03) / 0.64
    d = x * x + y * y
    if d >= 1:
        return None
    z = math.sqrt(1 - d)
    return x, y, z, 1, z, 0


def _cube_matrix():
    """Turned 42 degrees about the vertical, then tipped 27 to show the top."""
    cy, sy, cx, sx = math.cos(42 * RAD), math.sin(42 * RAD), math.cos(27 * RAD), math.sin(27 * RAD)
    return (cy, 0, sy), (sx * sy, cx, -sx * cy), (-cx * sy, sx, cx * cy)


_M = _cube_matrix()


def _cube(x, y, half=0.45, inner=0.405):
    y -= 0.02
    origin = [_M[0][a] * x + _M[1][a] * y + _M[2][a] * 4 for a in range(3)]
    near, far = -math.inf, math.inf
    for a in range(3):
        t1, t2 = (-half - origin[a]) / -_M[2][a], (half - origin[a]) / -_M[2][a]
        near, far = max(near, min(t1, t2)), min(far, max(t1, t2))
    if near > far:
        return None
    q = []
    for a in range(3):  # its edges are rounded: they catch a line of light
        p = origin[a] - near * _M[2][a]
        q.append(p - clamp(p, -inner, inner))
    n = _norm(*q)
    return (*(sum(m[a] * n[a] for a in range(3)) for m in _M), 1, 0.85, 0)


def _cloth(fold):
    c = _CLOTHS[fold]

    @functools.lru_cache(maxsize=None)
    def edges(x):
        """The top and the hem of a column: the view looks down a touch, so they swing with the folds."""
        top, hem = c.top(x), c.hem(x)
        return top - 0.55 * c.z(x, top), hem - 0.55 * c.z(x, hem)

    def hit(x, y, e=1e-3):
        if abs(x) > c.xmax or abs(x) > c.half(y):
            return None
        top, hem = edges(x)
        if y > top or y < hem:
            return None
        n = _norm(-(c.z(x + e, y) - c.z(x - e, y)) / (2 * e), -(c.z(x, y + e) - c.z(x, y - e)) / (2 * e), 1)
        z = c.z(x, y)
        opened = c.open(x, y, z)
        return (*n, opened, 0.9 * (1 - opened), z)

    return hit


class Surface:
    """`spans`: per row, the first covered pixel and [(cover, nx, ny, nz, openness, thickness)] from there on (None in a
    gap)."""

    def __init__(self, size, hang):
        self.size, self.hang = size, hang
        self.cover, self.spans = array("d", bytes(8 * size * size)), []
        self.height = array("d", bytes(8 * size * size)) if hang else None
        self.thin, self.foot, self.blur, self.horizons = 0, None, None, {}


_KEPT = OrderedDict()


def surface_steps(shape, size, fold="curtain"):
    """The shape at this size, kept: only the light and the ramp change."""
    key = (shape, size, fold if shape == "cloth" else "")
    if key in _KEPT:
        _KEPT.move_to_end(key)
        return _KEPT[key]
    hit = _cloth(fold) if shape == "cloth" else _cube if shape == "cube" else _sphere
    sf = Surface(size, shape == "cloth")
    at = [None] * (size * size)
    for j in range(size):
        y = 1 - (j + 0.5) / size * 2
        for i in range(size):
            at[j * size + i] = hit((i + 0.5) / size * 2 - 1, y)
        yield
    on, n = [h is not None for h in at], size * size
    cover = sf.cover
    for p in range(n):
        cover[p] = on[p]
    # the insides are smooth, so only the outline is looked at more finely
    edge = [
        p
        for p in range(n)
        if (p % size and on[p - 1] != on[p])
        or (p % size < size - 1 and on[p + 1] != on[p])
        or (p >= size and on[p - size] != on[p])
        or (p < n - size and on[p + size] != on[p])
    ]
    for k, p in enumerate(edge):
        j, i = divmod(p, size)
        hits = [
            h
            for b in range(4)
            for a in range(4)
            if (h := hit((i + (a + 0.5) / 4) / size * 2 - 1, 1 - (j + (b + 0.5) / 4) / size * 2))
        ]
        cover[p] = len(hits) / 16
        if hits:
            s = [sum(v) for v in zip(*hits)]
            at[p] = (*_norm(*s[:3]), *(v / len(hits) for v in s[3:]))
        if not k % 16:
            yield
    area = mass = 0
    lo, left, right = -1, size, -1
    for j in range(size):
        first = last = None
        for i in range(size):
            p = j * size + i
            a = cover[p]
            if a:
                first, last = i if first is None else first, i
                area += a
                mass += a * at[p][4]
                if sf.hang:
                    sf.height[p] = at[p][5]
                if a >= 0.5:
                    lo, left, right = j, min(left, i), max(right, i)
        sf.spans.append(
            (0, [])
            if first is None
            else (
                first,
                [(cover[p], *at[p][:5]) if cover[p] else None for p in range(j * size + first, j * size + last + 1)],
            )
        )
    yield
    sf.thin = 1 - mass / area if area else 0
    if not sf.hang and lo >= 0:  # where it stands: the ground's soft shadow sits under it
        unit = 2 / size
        sf.foot = ((left + right + 1) / 2 * unit - 1, 1 - (lo + 1) * unit + 0.03, 0.4 * (right - left + 1) * unit, 0.1)
    sf.blur = yield from _blurred(cover, size, max(1, js_round(size * 0.035)))
    _KEPT[key] = sf
    if len(_KEPT) > 10:
        _KEPT.popitem(last=False)
    return sf


def _blurred(src, size, r):
    """Three box blurs each way: the soft shadow the shape throws on the backdrop. As rows."""
    rows = [list(src[j * size : (j + 1) * size]) for j in range(size)]
    wide = 2 * r + 1
    for _ in range(6):  # across, then turned on its side for the next
        out = []
        for row in rows:
            row = [0] * r + row + [0] * (r + 1)
            total, line = sum(row[:wide]), []
            for k in range(size):
                line.append(total / wide)
                total += row[k + wide] - row[k]
            out.append(line)
        rows = [list(c) for c in zip(*out)]
        yield
    return rows
