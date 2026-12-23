"""The lit object: a ramp on a ball, a block or a hanging cloth, in its material's finish (Design Tools'
renderer/tools/illustration/shade.ts and cloth.ts, without a surround). Camera space: x right, y up, z toward the viewer;
azimuth runs clockwise from straight up, elevation from the picture plane to the viewer, negative behind the object.

It works in three passes, each a generator that yields while it works: `surface_steps` the shape (kept), `light_steps` how
lit each pixel is, `paint_steps` the ramp's colours on it. A new colour needs only the last."""

import functools
import math
from array import array
from collections import OrderedDict, namedtuple

from .okcolor import fit_chroma, js_round
from .ramp import HUED, WARM, material
from .space import RAD, clamp, from_oklab, rgb_of, smooth, to_oklab, turn_between, wrap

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

        def mix(r, k):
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
    """`spans`: per row, the first covered pixel and [(cover, nx, ny, nz, openness, thickness)] from there on (None in a gap)."""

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


# ── the folds shade each other ────────────────────────────────────────────────────────────────────

_SLICES = 8
_SOFT = 4  # degrees either side of a fold's horizon over which its shadow fades


def _horizon(sf, k):
    """For each pixel, how high the cloth stands around it (degrees) toward one of 8 directions: a light lower than that is
    hidden. (toward the viewer, toward the wall)."""
    if k in sf.horizons:
        return sf.horizons[k]
    size, cover, height = sf.size, sf.cover, sf.height
    dx, dy, unit = math.sin(k * 360 * RAD / _SLICES), -math.cos(k * 360 * RAD / _SLICES), size / 560
    reach = []
    for e in range(16):
        r = 1.5 * 1.3**e
        ox, oy = js_round(dx * r * unit), js_round(dy * r * unit)
        reach.append((ox, oy, oy * size + ox, r * unit * (2 / size)))
    front, back = [0.0] * (size * size), [0.0] * (size * size)
    for j, (first, span) in enumerate(sf.spans):
        for i, cell in enumerate(span, first):
            if cell is None:
                continue
            p = j * size + i
            z0, up, down = height[p], 0.0, 0.0
            for ox, oy, step, run in reach:
                if not (0 <= i + ox < size and 0 <= j + oy < size):
                    break
                q = p + step
                if cover[q] < 0.5:
                    continue
                slope = (height[q] - z0) / run
                if slope > up:
                    up = slope
                elif -slope > down:
                    down = -slope
            front[p], back[p] = int(math.atan(up) / RAD), int(math.atan(down) / RAD)
        yield
    front = yield from _soften(front, sf)
    back = yield from _soften(back, sf)
    sf.horizons[k] = front, back
    return front, back


def _soften(a, sf):
    """A small blur over what the cloth covers, so a shadow's edge does not saw."""
    size, cover = sf.size, sf.cover
    for step in (1, size, 1, size):
        to = [0.0] * len(a)
        for j, (first, span) in enumerate(sf.spans):
            for i, cell in enumerate(span, first):
                if cell is None:
                    continue
                p = j * size + i
                c, at = a[p], i if step == 1 else j
                before = a[p - step] if at and cover[p - step] else c
                after = a[p + step] if at < size - 1 and cover[p + step] else c
                to[p] = (2 * c + before + after) / 4
        a = to
        yield
    return [js_round(v) for v in a]


# ── light on a point ──────────────────────────────────────────────────────────────────────────────

_LOBE = 1023  # entries of a highlight table, by sqrt(1 - n.h) so a tight one still has many


@functools.lru_cache(maxsize=32)
def _lobe(e4):
    return [(1 - (i / _LOBE) ** 2) ** (e4 / 4) for i in range(_LOBE + 1)]


def _direction(azimuth, elevation):
    a, e = azimuth * RAD, elevation * RAD
    return math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)


def _lighter(l, fin):
    """What one light and finish do to a point, as a function of its normal: (tone from 0, the ramp's deepest shadow, to 1,
    how much light comes through, how lit that is, how much of the highlight shows)."""
    lx, ly, lz = l
    hx, hy, hz = (0, 0, 1) if lz < -0.98 else _norm(lx, ly, lz + 1)
    gloss, soft, through, sheen, grain, ambient, metal, across = fin
    e = 3 + 520 * gloss**3 * (1 - 0.6 * metal)
    lh = math.hypot(lx, ly) or 1
    lo, hi, soften = -0.06 - 0.55 * soft, 0.22 + 0.2 * soft, 0.5 * soft
    core = 1 - (0.7 - 0.7 * 0.7 * sheen) * (1 - 0.85 * smooth(0.1, -0.5, lz))
    core_w = 0.25 + 0.25 * sheen
    amb = 2 * ambient
    amp = min(1, 2.2 * gloss) * (1 - 0.2 * metal)
    lobe, streak = _lobe(js_round(e * 4)), _lobe(js_round(max(2, e * 0.14) * 4))
    fres, blur, ground = gloss * (1 - metal), 0.12 + 0.5 * (1 - gloss), 0.28
    # a metal's room: how soft its horizon is, which way its sky leans, and the soft box where the light is
    flat = 1 - smooth(0, 0.5, gloss)
    mblur, (sx, sy, _), box, box_pow = (
        0.7 + 0.6 * (1 - gloss),
        _norm(0.45 * lx / lh, 1 + 0.45 * ly / lh, 0),
        0.5 * (0.5 + 0.5 * gloss),
        2 + 14 * gloss**2,
    )
    seen = min(1, 1.8 * through)
    behind = 0.12 + 0.88 * smooth(0.1, -0.35, lz)
    scatter = soft * min(1, 2 * through)
    span, turn_in, shine_to = hi - lo, 1 + soften, 0.12 + 0.6 * flat
    sqrt, last = math.sqrt, _LOBE

    def room(rx, ry, rz):
        t = (rx * sx + ry * sy + mblur) / (2 * mblur)
        t = 0 if t < 0 else 1 if t > 1 else t
        sky = t * t * (3 - 2 * t)
        sky += (0.5 - sky) * flat
        band = 1 - (2 * sky - 1) ** 2
        low = ground * 0.5
        v = low + (0.66 - low) * sky + 0.14 * band * band
        d = rx * lx + ry * ly + rz * lz
        return v + box * d**box_pow if d > 0 else v - 0.1 * d * d

    def light(nx, ny, nz, opened, thick, reached, px, py):
        ndl = nx * lx + ny * ly + nz * lz
        t = (ndl - lo) / span
        t = 0 if t < 0 else 1 if t > 1 else t
        lit = t * t * (3 - 2 * t) * reached
        d = (ndl + soften) / turn_in
        if d < 0:
            d = 0
        lit_side = (0.34 + 0.52 * d * (0.7 + 0.3 * d)) * (0.75 + 0.25 * opened)
        sky = 0.5 + 0.5 * ny
        # the core shadow is where the lit side ends; the room lifts the shadow again from there
        dark = core
        if ndl < lo:
            t = (lo - ndl) / core_w
            dark = core + (1 - core) * (1 if t > 1 else t * t * (3 - 2 * t))
        shade = amb * (0.27 - 0.14 * sky) * opened * dark
        v = shade + (lit_side - shade) * lit

        # what a shiny surface reflects
        ry, env = 2 * nz * ny, 0
        if metal:
            env = room(2 * nz * nx + 0.3 * px, ry + 0.45 * py, 2 * nz * nz - 1)
            v += (env - v) * (0.94 + 0.06 * flat) * metal
        elif fres > 0.02:
            env = ground + (0.8 - ground) * smooth(-blur, blur, ry) + 0.12 * ry
        if fres > 0.02:
            x = 1 - nz if nz > 0 else 1
            v += (env - v) * (0.04 + 0.96 * x**5) * fres
        if sheen:
            x = 1 - nz
            v = v * (1 - 0.4 * sheen * nz * nz) + (1 - v) * sheen * x * x * sqrt(x if x > 0 else 0) * 1.15 * (
                0.55 + 0.45 * smooth(-0.4, 0.3, ndl)
            )

        # the highlight: round, or stretched into a streak by the grain
        shine, nh = 0, nx * hx + ny * hy + nz * hz
        if nh > 0 and ndl > 0:
            sp = lobe[int(sqrt(1 - nh if nh < 1 else 0) * last)]
            if grain > 0.01:
                an, ah = (ny, hy) if across else (nx, hx)
                den = 1 - an * an
                if den > 1e-4:
                    th = (ah - an * nh) / sqrt(den)
                    sn = 1 - th * th
                    sp += (
                        streak[int(sqrt(1 - (sqrt(sn) if sn > 0 else 0)) * last)] * smooth(0.25, 0.8, nh) - sp
                    ) * grain
            t = ndl / shine_to
            shine = sp * amp * (1 if t > 1 else t * t * (3 - 2 * t)) * reached
            v += (1 - v) * shine

        # light through: a thin sheet glows with the light behind it, and skin, leaves and paper along the terminator
        glow = tone = 0
        if seen:
            if ndl < 0:
                glow = 0.4 - 0.6 * ndl
                tone = 0.38 + 0.55 * -ndl * (0.35 + 0.65 * behind)
            else:
                glow = 0.5 * (1 - smooth(0, 0.35 + 0.3 * soft, ndl))
                tone = 0.38 + 0.55 * 0.22 * (1 - smooth(0, 0.5, ndl))
            glow *= seen * (1 - thick) * behind * reached
            v *= 1 - 0.4 * glow
        if scatter:
            ws = (
                0.55
                * scatter
                * smooth(lo - 0.1, lo + 0.2, ndl)
                * (1 - smooth(hi - 0.1, hi + 0.3, ndl))
                * (1 - 0.7 * thick)
                * reached
            )
            if ws > glow:
                glow, tone = ws, max(tone, v + 0.1)
        if metal:
            v = min(v, 1) - 0.16 * metal * smooth(0.55, 1, v)
        return 0 if v < 0 else 1 if v > 1 else v, glow, 1 if tone > 1 else tone, shine * (1 - 0.3 * metal)

    return light


# cells: per covered pixel (index, cover, alpha, tone 0..255, glow, its tone 0..255, shine); clear: the alpha of the pixels
# with only a shadow on them; through: how much light the cast shadow lets by
Lit = namedtuple("Lit", "size cells clear through")


def light_steps(sf, fin, azimuth, elevation):
    size = sf.size
    l = lx, ly, lz = _direction(azimuth, elevation)
    light = _lighter(l, fin)
    if sf.hang:
        at = math.fmod(math.fmod(azimuth, 360) + 360, 360) / (360 / _SLICES)
        k = math.floor(at) % _SLICES
        f0, b0 = yield from _horizon(sf, k)
        f1, b1 = yield from _horizon(sf, (k + 1) % _SLICES)
        w, facing = at - math.floor(at), smooth(-_SOFT, _SOFT, elevation)
    # a backdrop point is in shadow when the shape covers it on the way to the light; raking light is capped
    deep = max(lz, 0.25)
    dx, dy = js_round(0.2 * lx / deep * (size / 2)), js_round(-0.2 * ly / deep * (size / 2))
    fade = [smooth(0, 1, min(i + 0.5, size - i - 0.5) / (size * 0.12)) for i in range(size)]
    seen = min(1, 1.8 * fin.translucency) * sf.thin
    on_wall = smooth(-0.05, 0.12, lz)
    thrown = 0.34 * (1 - 0.7 * seen) * on_wall
    foot = sf.foot
    if foot:
        gx = foot[2] * (1 + 0.5 * (1 - deep))
        g_off, g_most = foot[0] - lx * 0.25 * gx, 0.4 * (0.5 + 0.5 * on_wall)
    cells, clear = [], bytearray()
    for j in range(size):
        y = 1 - (j + 0.5) / size * 2
        sj, strength = j + dy, thrown * fade[j]
        shadow = [0.0] * size
        if strength and 0 <= sj < size:
            row = sf.blur[sj]
            for i in range(max(0, -dx), min(size, size - dx)):
                shadow[i] = strength * row[i + dx] * fade[i]
        if foot and (up := ((y - foot[1]) / foot[3]) ** 2) < 1:  # the ground's own, under a ball or a block
            for i in range(size):
                q = (((i + 0.5) / size * 2 - 1 - g_off) / gx) ** 2 + up
                if q < 1:
                    shadow[i] = min(1, shadow[i] + g_most * (1 - q) * (1 - q))
        clear += bytes(js_round(255 * s) for s in shadow)
        first, span = sf.spans[j]
        for i, cell in enumerate(span, first):
            if cell is None:
                continue
            a, nx, ny, nz, opened, thick = cell
            p, reached = j * size + i, 1
            if sf.hang:
                front = smooth(-_SOFT, _SOFT, elevation - (f0[p] + (f1[p] - f0[p]) * w)) if facing > 0 else 0
                back = smooth(-_SOFT, _SOFT, -elevation - (b0[p] + (b1[p] - b0[p]) * w)) if facing < 1 else 0
                reached = back + (front - back) * facing
            tone, glow, glow_tone, shine = light(nx, ny, nz, opened, thick, reached, (i + 0.5) / size * 2 - 1, y)
            cells.append((p, a, a + shadow[i] * (1 - a), tone * 255, glow, glow_tone * 255, shine))
        yield
    return Lit(size, cells, clear, seen)


# ── the ramp on it ────────────────────────────────────────────────────────────────────────────────


@functools.lru_cache(maxsize=32)
def _ramp_lut(steps, banded):
    """256 (r, g, b) along the ramp, the last its lightest step, mixed in OKLab. Banded holds each step flat."""
    lab, flat, n = [to_oklab(o) for o in steps], [rgb_of(o) for o in steps], len(steps)
    edge, out = 255 / max(1, n - 1) / 2, []
    for i in range(256):
        p = (1 - i / 255) * (n - 1)
        k = max(0, min(n - 2, math.floor(p)))
        f = p - k if n > 1 else 0
        if banded:
            f = clamp((f - 0.5) * edge + 0.5, 0, 1)
        if f in (0, 1):
            out.append(flat[k + int(f)])
        else:
            out.append(rgb_of(from_oklab([x + (y - x) * f for x, y in zip(lab[k], lab[k + 1])], steps[k][2])))
    return out


@functools.lru_cache(maxsize=32)
def _colours(steps, mat, light, metal, banded):
    """(the ramp, the ramp as light coming through it, the highlight's colour)."""
    sub = material(mat).sub
    warm = (
        sub >= 0.25
    )  # inside skin, a leaf or paper light turns warm; elsewhere it leans a little toward the light's colour
    toward = WARM if warm else light[2] if light[1] >= HUED else None
    amount, most = (0.35 + 0.3 * sub, 180) if warm else (0.3, 12)

    def through(o):
        l, c, h = o
        if toward is not None:
            h = wrap(h + clamp(turn_between(h, toward) * amount, -most, most))
        return fit_chroma((l + (1 - l) * 0.16, c * 1.4 + 0.015, h))

    white = fit_chroma((0.97, min(light[1], 0.03), light[2]))
    if metal:  # a metal's highlight is its own colour brightened
        glint = fit_chroma((0.95, max(steps[0][1], 0.09), steps[0][2]))
        white = from_oklab([x + (y - x) * metal for x, y in zip(to_oklab(white), to_oklab(glint))], glint[2])
    return _ramp_lut(steps, banded), _ramp_lut(tuple(through(o) for o in steps), banded), rgb_of(white)


def paint_steps(lit, steps, mat, light, fin, banded=False):
    """RGBA bytes, `lit.size` square: the ramp's colours, and the shape's shadow on nothing."""
    lut, glows, spec = _colours(tuple(steps), mat, tuple(light), fin.metal, bool(banded))
    size, t = lit.size, lit.through
    dark = [c * (1 - t) * 0.5 + g * t for c, g in zip(lut[0], glows[128])]
    out = bytearray(bytes([*(js_round(v) for v in dark), 0]) * (size * size))
    out[3::4] = lit.clear
    whiten, (sr, sg, sb), (dr, dg, db) = 0.6 + 0.4 * fin.metal, spec, dark
    for n, (p, a, alpha, tone, glow, glow_tone, shine) in enumerate(lit.cells):
        k = 254 if tone >= 254 else int(tone)
        f = tone - k
        (r, g, b), (r1, g1, b1) = lut[k], lut[k + 1]
        r, g, b = r + (r1 - r) * f, g + (g1 - g) * f, b + (b1 - b) * f
        shine *= whiten
        if banded:
            shine, glow = shine > 0.5, glow > 0.5
        if shine > 0.02:
            r, g, b = r + (sr - r) * shine, g + (sg - g) * shine, b + (sb - b) * shine
        if glow > 0.003:
            k = 254 if glow_tone >= 254 else int(glow_tone)
            f = glow_tone - k
            (r0, g0, b0), (r1, g1, b1) = glows[k], glows[k + 1]
            r, g, b = (
                r + (r0 + (r1 - r0) * f - r) * glow,
                g + (g0 + (g1 - g0) * f - g) * glow,
                b + (b0 + (b1 - b0) * f - b) * glow,
            )
        if a < 1:
            m = a / alpha
            r, g, b = r * m + dr * (1 - m), g * m + dg * (1 - m), b * m + db * (1 - m)
        out[p * 4 : p * 4 + 4] = bytes((int(r + 0.5), int(g + 0.5), int(b + 0.5), int(alpha * 255 + 0.5)))
        if not n % 1024:
            yield
    return out


__all__ = ["SHAPES", "FOLDS", "surface_steps", "light_steps", "paint_steps", "Lit"]
