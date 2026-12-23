"""Light zones: the seven zones a painter reads on a form, worked out in linear light from a colour, a material and four
lights (Design Tools' src/shared/palette/zones.ts), and the lit ball that shows them (illustration/light-zones.ts).

The rule: every shadow zone is darker in value than every lit one. Where the physics would break it, the shadow is solved
again at a lower value."""

import functools
import math

from .okcolor import display_rgb, fit_chroma, srgb_to_linear
from .ramp import DAYLIGHT, material  # noqa: F401
from .space import clamp, facing_turn, from_linear, js_round, rgb_of
from .value import hold_value, value_of

ZONES = ("highlight", "light", "halftone", "core", "reflected", "cast", "rim")
ZONE_NAMES = {
    "highlight": "Highlight",
    "light": "Light",
    "halftone": "Halftone",
    "core": "Core shadow",
    "reflected": "Reflected light",
    "cast": "Cast shadow",
    "rim": "Rim",
}
LIT = ("highlight", "light", "halftone", "rim")
SHADOWS = ("core", "reflected", "cast")

# the constants are taste, kept as Design Tools has them
GAP = 0.02  # every shadow stays at least this far below every light, in value
GAP_REFLECTED = 0.05
LIT_FLOOR = 0.08
OCC_CORE = 0.55  # how much of the fill reaches the core shadow, and the cast shadow
OCC_CAST = 0.3
BOUNCE_K = 0.5
COS_LIGHT = 0.85
COS_HALF = 0.35
LAMP_CHROMA = 0.04  # the chroma a believable light may have before the excess counts only EXCESS
EXCESS = 0.4
LAMP_L = 0.85
WARM = 40
HUED = 0.02
GLOW_HALF = 0.7
GLOW_CORE = 1
GLOW_CHROMA = 0.3
GLOW_TURN = 0.35
MIN_EXPOSURE = 0.05
SETTLE = 0.002
GROUND = (0.55, 0.07, 60)
DEFAULT_STRENGTHS = (1, 0.3, 0.25, 0.5)
LAMPS = (
    ("key", "Key", 0.1, 2),
    ("fill", "Fill", 0, 1),
    ("bounce", "Bounce", 0, 1),
    ("rim", "Rim", 0, 1.5),
)  # id, label, range


def _linear(o):
    return tuple(srgb_to_linear(v) for v in display_rgb(o))


def _lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _mul(a, b):
    return a[0] * b[0], a[1] * b[1], a[2] * b[2]


def _add(a, b):
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _scale(a, k):
    return a[0] * k, a[1] * k, a[2] * k


def _unit(c):
    y = _lum(c)
    return _scale(c, 1 / y) if y > 1e-6 else (1.0, 1.0, 1.0)


def _back(c):
    return fit_chroma(from_linear(max(0, c[0]), max(0, c[1]), max(0, c[2])))


def _emitter(o):
    """A light colour as linear RGB at luminance 1; one too saturated to be a lamp is tempered toward white first."""
    c = o[1] if o[1] <= LAMP_CHROMA else LAMP_CHROMA + (o[1] - LAMP_CHROMA) * EXCESS
    return _unit(_linear((LAMP_L, c, o[2])))


def _glow(o, sub, w):
    """Subsurface light at the terminator: richer, and turned toward red-orange."""
    if sub <= 0:
        return o
    l, c, h = o
    return fit_chroma(
        (l, c * (1 + GLOW_CHROMA * sub * w), facing_turn(h, WARM, GLOW_TURN * sub * w) if c > HUED else h)
    )


def zones_of(local, mat_id, light, shadow, strengths=DEFAULT_STRENGTHS, rim=None, ground=GROUND):
    """zone id -> colour. The key is the scene's light colour, the fill its shadow colour, the rim the light again from
    behind unless given, the bounce the key off a ground of this colour."""
    mat = material(mat_id)
    loc = _linear(fit_chroma(local))
    K, F, B, R = (clamp(v, lamp[2], lamp[3]) for v, lamp in zip(strengths, LAMPS))
    key, fill, rim_light = _emitter(light), _emitter(shadow), _emitter(rim or light)
    bounce = _unit(_mul(key, _linear(fit_chroma(ground))))

    E = 1 / max(MIN_EXPOSURE, K * COS_LIGHT + F)
    fill_e = _scale(fill, F * E)
    light_lin = _mul(loc, _add(_scale(key, K * COS_LIGHT * E), fill_e))
    half_lin = _mul(loc, _add(_scale(key, K * COS_HALF * E), fill_e))
    rim_lin = _mul(loc, _add(_scale(rim_light, R * E), fill_e))
    y_half, y_rim = _lum(half_lin), _lum(rim_lin)
    if y_rim <= 1e-9:
        rim_lin = half_lin
    elif y_rim < y_half:
        rim_lin = _scale(rim_lin, y_half / y_rim)

    share = min(1, K * COS_LIGHT * E)  # how much of Light is key
    pull = mat.light.pull * share
    toward = _add(_scale(light_lin, 1 - pull), _scale(key, pull))
    y_light = _lum(light_lin)
    y_target = y_light + max(0, 1 - y_light) * mat.light.value * share
    y_t = _lum(toward)
    high_lin = _scale(toward, y_target / y_t) if y_t > 1e-9 else _scale(key, y_target)

    z = {
        "highlight": _back(high_lin),
        "light": _back(light_lin),
        "halftone": _glow(_back(half_lin), mat.sub, GLOW_HALF),
        "core": _glow(_back(_mul(loc, _scale(fill_e, OCC_CORE))), mat.sub, GLOW_CORE),
        "reflected": _back(_mul(loc, _add(fill_e, _scale(bounce, B * BOUNCE_K * E)))),
        "cast": _back(_mul(loc, _scale(fill_e, OCC_CAST))),
        "rim": _back(rim_lin),
    }
    for i in LIT:
        if value_of(z[i]) < LIT_FLOOR:
            z[i] = hold_value(LIT_FLOOR, z[i][1], z[i][2])
    lit_min = min(value_of(z[i]) for i in LIT)
    for i in SHADOWS:
        ceiling = lit_min - (GAP_REFLECTED if i == "reflected" else GAP)
        if value_of(z[i]) > ceiling:
            z[i] = hold_value(ceiling - SETTLE, z[i][1], z[i][2])
    vc = value_of(z["core"])
    if value_of(z["cast"]) > vc:
        z["cast"] = hold_value(vc - SETTLE, z["cast"][1], z["cast"][2])
    return z


# ── the lit ball ────────────────────────────────────────────────────────────────────────────────

BALL = 140  # the picture's side in pixels, each the mean of 2 x 2 samples
GROUND_ID = 8  # sample values: 0 the backdrop, 1 to 7 the zones in order, 8 the lit ground
_ID = {z: i + 1 for i, z in enumerate(ZONES)}
_R, _Y = 0.64, 0.03  # the ball, in picture units -1..1 (y up)
_HORIZON = -0.3
_FOOT = -0.66


@functools.lru_cache(maxsize=2)
def _sphere(size):
    """The ball's samples row by row: (row, first column, the normals along it). They never change; the light does."""
    n = size * 2
    rows = []
    for j in range(n):
        y = (1 - (j + 0.5) / n * 2 - _Y) / _R
        if abs(y) >= 1:
            continue
        half = math.sqrt(1 - y * y) * _R
        first = max(0, math.ceil((1 - half) / 2 * n - 0.5))
        last = min(n - 1, math.floor((1 + half) / 2 * n - 0.5))
        xs = [((i + 0.5) / n * 2 - 1) / _R for i in range(first, last + 1)]
        rows.append((j, first, y, [(x, math.sqrt(max(0.0, 1 - x * x - y * y))) for x in xs]))
    return rows


def direction(azimuth, elevation):
    """Azimuth clockwise from straight up, elevation from the picture plane toward the viewer, in degrees."""
    a, e = math.radians(azimuth), math.radians(elevation)
    return math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)


def _samples(azimuth, elevation, sharp, size):
    """Which zone each sample shows: rows of bytes, twice `size` a side."""
    n = size * 2
    kx, ky, kz = direction(azimuth, elevation)
    length = math.hypot(kx, ky, kz + 1) or 1
    hx, hy, hz = kx / length, ky / length, (kz + 1) / length
    thr = 1 - 0.04 / sharp**0.8
    length = math.hypot(-kx, ky * 0.3 + 0.2) or 1
    rx2, ry2 = -kx / length, (ky * 0.3 + 0.2) / length
    crx = 0.4 + 0.35 * abs(kx)
    cx, cry = max(crx - 0.96, min(0.96 - crx, -kx * 0.9)), 0.1
    rows = []
    for j in range(n):
        y = 1 - (j + 0.5) / n * 2
        if y >= _HORIZON:
            rows.append(bytearray(n))
            continue
        row = bytearray([GROUND_ID]) * n
        t = 1 - ((y - _FOOT) / cry) ** 2
        if t > 0:
            w = crx * math.sqrt(t)
            a = max(0, math.ceil((cx - w + 1) / 2 * n - 0.5))
            b = min(n - 1, math.floor((cx + w + 1) / 2 * n - 0.5))
            if b >= a:
                row[a : b + 1] = bytes([_ID["cast"]]) * (b - a + 1)
        rows.append(row)
    high, rim, refl, lit, half, core = (_ID[z] for z in ("highlight", "rim", "reflected", "light", "halftone", "core"))
    for j, first, y, normals in _sphere(size):
        c0, h0, r0 = y * ky, y * hy, y * ry2
        under = y < -0.35
        out = bytearray()
        for x, z in normals:
            if x * hx + h0 + z * hz > thr:
                out.append(high)
                continue
            c = x * kx + c0 + z * kz
            if c < 0.22 and z < 0.6 and x * rx2 + r0 > 0.5:
                out.append(rim)
            elif c >= 0.62:
                out.append(lit)
            elif c >= 0.14:
                out.append(half)
            elif c < 0 and under:
                out.append(refl)
            else:
                out.append(core)
        rows[j][first : first + len(out)] = out
    return rows


class ZoneMap:
    """`px`: which zone a press at each pixel means; `index` and `mixes`: the picture as an 8-bit image whose palette is
    the mixes of four samples, so a new colour changes only the palette."""

    def __init__(self, rows, size):
        self.size = size
        self.px = b"".join(bytes(rows[2 * j][::2]) for j in range(size))
        mixes, index = {}, bytearray()
        for j in range(size):
            a, b = rows[2 * j], rows[2 * j + 1]
            for four in zip(a[::2], a[1::2], b[::2], b[1::2]):
                at = mixes.get(four)
                if at is None:
                    # past the 256 an 8-bit image holds (it never gets near), the first sample stands in
                    at = mixes[four] = len(mixes) if len(mixes) < 256 else mixes[(four[0],) * 4]
                index.append(at)
        self.index = bytes(index)
        self.mixes = list(mixes)

    def palette(self, zones):
        """The colour of each mix as 0-255 triples, for these zone colours."""
        cs = [rgb_of(backdrop())] + [rgb_of(zones[z]) for z in ZONES] + [rgb_of(zones["light"])]
        return [tuple(js_round(sum(cs[i][k] for i in four) / 4) for k in range(3)) for four in self.mixes]


@functools.lru_cache(maxsize=16)
def zone_map(azimuth, elevation, sharp, size=BALL):
    return ZoneMap(_samples(azimuth, elevation, sharp, size), size)


@functools.lru_cache(maxsize=1)
def backdrop():
    """The neutral the ball sits on: a warm grey at value 0.35."""
    return hold_value(0.35, 0.012, 70)
