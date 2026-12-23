"""What the docker does, with no Qt and no Krita: the picker state, the style and model, the previous and recent colours,
the settings kept between sessions, and what is written to Krita and what is ignored.

The docker owns the widgets and the Krita view. It gives this an `io` with `write(rgb16)` (False if Krita refused it)
and calls `refresh` itself after each edit. A drag is `begin()`, edits, `end()`; a one-shot edit is a `with s.gesture():`.
"""

import contextlib
import functools

from . import areas, artcache, channels, formats, kritaio, okcolor, parse, planes, tints
from .hold import PickerState
from .models import hex_to_oklch, keep_hue
from .value import value_of

GROUP = "ok_picker"
STYLES = (("square", "Square"), ("wheel", "Wheel"), ("sliders", "Sliders"), ("oklch", "OKLCH"))
MODELS = (("hsb", "HSB"), ("hsl", "HSL"), ("rgb", "RGB"), ("cmyk", "≈CMYK"), ("oklch", "OKLCH"))
PLANE_IDS = (("lc", "L×C"), ("ch", "C×H"), ("hl", "H×L"))
RECENT_MAX = 12
CMYK_NOTE = "≈ Estimate from sRGB, no ICC profile"
CMYK_AREA_NOTE = ". Four inks have no flat plane, so the area stays saturation by brightness"
OUTSIDE_SRGB = "Outside sRGB: shown clipped, and kept until you change it"
NOTHING_TO_HOLD = "Nothing to hold at black or white"
UNREADABLE = "Can't read that as a colour"


def _ids(pairs):
    return tuple(i for i, _ in pairs)


def to_rgb16(o):
    """What Krita is given for a colour: the sRGB the screen shows, 16 bits a channel."""
    return tuple(round(min(1.0, max(0.0, v)) * kritaio.STEP) for v in okcolor.display_rgb(o))


def from_rgb16(rgb16, hue):
    """The colour Krita holds, as OKLCH; a grey keeps `hue`."""
    return keep_hue(okcolor.to_oklch(*(v / kritaio.STEP for v in rgb16), hue), hue)


def gap(a, b):
    return max(abs(p - q) for p, q in zip(a, b))


@functools.lru_cache(maxsize=256)
def iso_line(kind, target, ref):
    """The value hold's line over an area, (u, v) points 0..1 from the bottom left: `ref` is the hue (HSB, HSL, OKLCH)
    or the red (RGB). Cached: it depends on those two numbers only."""
    if kind == "oklch":
        h = planes.plane_hue(ref)
        return tuple(areas.area_line("oklch", target, (0, 0, h), (0, 0, h)))
    pts = areas.area_line(kind, target, (ref, 0, 0), None)
    return tuple(pts) if pts else None


@functools.lru_cache(maxsize=256)
def plane_line(pid, target, ref):
    """The same line over the L by C (`ref` the hue) or H by L (`ref` the chroma) plane, in (u, v) 0..1."""
    if pid == "lc":
        h = planes.plane_hue(ref)
        pts = planes.lc_contour(target, h, 100, 100, planes.plane_axis(h))
    else:
        pts = planes.hl_contour(target, ref, 100, 100)
    return tuple((x / 100, 1 - y / 100) for x, y in pts)


class AreaInfo:
    """What an area draws: its kind, art key, where the colour is, the hold's line and the third component's bar."""

    def __init__(self, kind, ref, u, v, line, bar, ring, name, text):
        self.kind, self.ref, self.u, self.v, self.line, self.bar, self.ring = kind, ref, u, v, line, bar, ring
        self.name, self.text = name, text


class PlaneInfo:
    def __init__(self, pid, key, u, v, line, carrier, caption, axis, empty_text):
        self.pid, self.key, self.u, self.v, self.line, self.carrier = pid, key, u, v, line, carrier
        self.caption, self.axis, self.empty_text = caption, axis, empty_text


class Session:
    def __init__(self, io, store=None):
        self.io = io
        self.store = store
        self.state = PickerState()
        self.style, self.model, self.plane = "square", "hsb", "lc"
        self.copy_format = "hex"
        self.recent = []  # hex strings, newest first
        self.previous = None  # the colour before the last edit or outside pick
        self.message = None  # the last thing worth saying (a field that couldn't be read), cleared by the next edit
        self.write_ok = True
        self._before = None
        self._depth = 0
        self._sent = None
        if store is not None:
            self.load()

    # ---- settings ----

    def load(self):
        get = lambda k, d="": self.store.readSetting(GROUP, k, d)
        style, model, plane = get("style", "square"), get("model", "hsb"), get("plane", "lc")
        self.style = style if style in _ids(STYLES) else "square"
        self.model = model if model in _ids(MODELS) else "hsb"
        self.plane = plane if plane in _ids(PLANE_IDS) else "lc"
        self.state.value_lock = get("hold_value") == "true"
        self.state.hue_lock = get("hold_hue") == "true"
        fmt = get("copy_format", "hex")
        self.copy_format = fmt if fmt in _ids(formats.COPY_FORMATS) else "hex"
        found = []
        for t in get("recent").split(","):
            t = t.strip().lower()
            if len(t) == 7 and t[0] == "#" and all(c in "0123456789abcdef" for c in t[1:]) and t not in found:
                found.append(t)
        self.recent = found[:RECENT_MAX]

    def settings(self):
        return {
            "style": self.style,
            "model": self.model,
            "plane": self.plane,
            "hold_value": "true" if self.state.value_lock else "false",
            "hold_hue": "true" if self.state.hue_lock else "false",
            "copy_format": self.copy_format,
            "recent": ",".join(self.recent),
        }

    def save(self, *keys):
        if self.store is not None:
            for k, v in self.settings().items():
                if not keys or k in keys:
                    self.store.writeSetting(GROUP, k, v)

    # ---- choices ----

    def set_style(self, style):
        if style in _ids(STYLES) and style != self.style:
            self.style = style
            self.save("style")

    def set_model(self, model):
        if model in _ids(MODELS) and model != self.model:
            self.model = model
            self.save("model")

    def set_plane(self, pid):
        if pid in _ids(PLANE_IDS) and pid != self.plane:
            self.plane = pid
            self.save("plane")

    def set_copy_format(self, fmt):
        if fmt in _ids(formats.COPY_FORMATS):
            self.copy_format = fmt
            self.save("copy_format")

    def set_hold_value(self, on):
        self.state.value_lock = bool(on)
        self.save("hold_value")

    def set_hold_hue(self, on):
        self.state.hue_lock = bool(on)
        self.save("hold_hue")

    # ---- reading ----

    @property
    def value(self):
        return self.state.value

    def hex(self):
        return okcolor.to_hex(self.state.value).upper()

    def value_pct(self):
        """The colour's value, 0-100, to a tenth (the Value field)."""
        return round(value_of(self.state.value) * 1000) / 10

    def rgb16(self):
        return to_rgb16(self.state.value)

    def copy_text(self, fmt=None):
        return formats.format_colour(self.state.value, fmt or self.copy_format)

    def tints(self, base=None):
        """Nine colours of `base` (else the colour on show) as 0-255 triples, and the index of the one nearest this colour's
        lightness."""
        ts = tints.tints(base or self.state.value)
        near = min(range(len(ts)), key=lambda i: abs(ts[i][0] - self.state.value[0]))
        return [okcolor.rgb255(t) for t in ts], ts, near

    def notes(self):
        """The standing notes for the colour as it is: what to know about what is on show."""
        out = []
        s = self.state
        if self.style != "oklch":
            if self.model == "cmyk":
                out.append(CMYK_NOTE + ("" if self.style == "sliders" else CMYK_AREA_NOTE))
            if not okcolor.in_srgb_oklch(s.value, 1e-4):
                out.append(OUTSIDE_SRGB)
        elif not okcolor.in_srgb_oklch(s.value, 1e-4):
            out.append(
                "Outside sRGB" + (": in P3" if okcolor.in_p3_oklch(s.value, 1e-4) else " and P3") + ", shown clipped"
            )
        if s.value_lock and s.on() is None:
            out.append(NOTHING_TO_HOLD)
        return out

    def outside_srgb(self):
        return not okcolor.in_srgb_oklch(self.state.value, 1e-4)

    def area_info(self, wheel=False):
        s = self.state
        kind = areas.area_kind(self.model, wheel)
        vals = s.values(kind)
        o = s.value
        on = s.on()
        ref = artcache.area_ref(kind, vals, o)
        u, v = areas.area_point(kind, vals, o)
        line = None
        if on:
            lref = vals[0] if kind == "rgb" else round(vals[0], 1) if kind in ("hsb", "hsl") else ref
            line = iso_line(kind, round(on.target, 4), lref)
        if kind == "oklch":
            name, text = "Chroma and lightness", "L %.1f, C %.3f" % (o[0] * 100, o[1])
        elif kind == "rgb":
            name, text = "Blue and green", "Blue %d, green %d" % (vals[2], vals[1])
        else:
            third = "brightness" if kind == "hsb" else "lightness"
            name, text = "Saturation and " + third, "Saturation %d%%, %s %d%%" % (round(vals[1]), third, round(vals[2]))
        ring = vals[0] if kind in ("hsb", "hsl") else None
        bar = None if wheel else channels.hue_bar(s, self.model)
        return AreaInfo(kind, ref, u, v, line, bar, ring, name, text)

    def plane_info(self):
        s = self.state
        o = s.value
        pid = self.plane
        on = s.on()
        target = on.target if on else None
        axis = planes.plane_axis(planes.plane_hue(o[2]))
        u, v = planes.plane_point(pid, o, axis)
        line = None
        if on and pid == "lc":
            line = plane_line("lc", round(on.target, 4), planes.plane_hue(o[2]))
        elif on and pid == "hl":
            line = plane_line("hl", round(on.target, 4), round(on.c, 3))
        carrier = bool(on) and planes.PLANES[pid]["y"] == "l"
        holding = []
        if on:
            holding.append("value %.1f" % (on.target * 100))
        if s.hue_lock and pid != "lc":
            holding.append("hue %.1f" % o[2])
        spec = planes.PLANES[pid]
        what = spec["name"] if on and pid == "ch" else "%s at %s" % (spec["name"], planes.fixed_text(pid, o))
        caption = what + (", holding " + " and ".join(holding) if holding else "")
        key = artcache.plane_key(pid, o, target, 0, 0)
        return PlaneInfo(
            pid,
            key,
            min(1.0, max(0.0, u)),
            min(1.0, max(0.0, v)),
            line,
            carrier,
            caption,
            axis,
            planes.EMPTY_TEXT.get(pid, ""),
        )

    def channels(self, model=None):
        return channels.channels(self.state, model or self.model)

    def fields(self, model=None):
        return channels.fields(self.state, model or self.model)

    def numbers_model(self):
        return self.model

    # ---- gestures: what Previous and Recent remember ----

    def begin(self):
        """A gesture begins (a press, a typed number): the colour now becomes the previous colour once it has changed."""
        self._depth += 1
        if self._depth == 1:
            self.state.begin()
            self._before = self.state.value
            self.message = None

    def end(self):
        self._depth = max(0, self._depth - 1)
        if self._depth:
            return
        before, self._before = self._before, None
        if before is not None and okcolor.to_hex(before) != okcolor.to_hex(self.state.value):
            self.previous = before
            self.remember()

    @contextlib.contextmanager
    def gesture(self):
        self.begin()
        try:
            yield
        finally:
            self.end()

    def remember(self, o=None):
        h = okcolor.to_hex(self.state.value if o is None else o)
        if self.recent[:1] != [h]:
            self.recent = ([h] + [x for x in self.recent if x != h])[:RECENT_MAX]
            self.save("recent")

    # ---- writing to Krita ----

    def push(self):
        """Give Krita the colour, when it isn't what it holds already."""
        rgb16 = self.rgb16()
        if rgb16 != self._sent:
            self._sent = rgb16  # first: Krita's colour-changed signal fires inside the write
            ok = self.io.write(rgb16) is not False
            if not ok:
                self._sent = None
            self.write_ok = ok

    def _done(self, o):
        """After an edit that made `o` (or nothing): push it to Krita. True if the colour changed."""
        if o is None:
            return False
        self.push()
        return True

    # ---- edits (each returns True when the colour changed) ----

    def area_move(self, kind, u, v):
        return self._done(self.state.area_move(kind, u, v))

    def area_key(self, kind, dx, dy):
        with self.gesture():
            return self._done(self.state.area_key(kind, dx, dy))

    def ring_set(self, kind, hue):
        return self._done(self.state.ring_set(kind, hue))

    def plane_move(self, u, v):
        return self._done(self.state.plane_move(self.plane, u, v))

    def plane_key(self, dx, dy, big=False):
        with self.gesture():
            return self._done(self.state.plane_key(self.plane, dx, dy, big))

    def set_channel(self, model, i, x, typed=False):
        before = self.state.value
        o = self.state.set_channel(model, i, x, typed)
        if typed:
            self.message = self.state.note
        return self._done(o) and o != before

    def set_value_pct(self, pct):
        """The Value field: this colour's value set outright (0-100) at its hue and chroma."""
        with self.gesture():
            return self._done(self.state.set_value(pct / 100))

    def match_value(self, t):
        with self.gesture():
            return self._done(self.state.set_value(t))

    def max_chroma(self):
        with self.gesture():
            return self._done(self.state.max_chroma())

    def choose(self, o):
        """A colour chosen outright (a swatch, a tint, a recent colour, the previous one)."""
        with self.gesture():
            return self._done(self.state.retarget(tuple(o)))

    def choose_hex(self, hex6):
        return self.choose(hex_to_oklch_keep(hex6, self.state.value[2]))

    def go_previous(self):
        if self.previous is None:
            return False
        return self.choose(self.previous)

    def use_srgb(self):
        """The colour sRGB shows for one outside it, as the colour."""
        return self.choose(okcolor.to_srgb_gamut(self.state.value))

    def set_text(self, text):
        """The colour field: whatever parse_one reads. False (with `message`) when it reads as no colour; the same colour
        as the one on show changes nothing."""
        o = parse.parse_one(text, self.state.value[2])
        if o is None:
            self.message = UNREADABLE
            return False
        self.message = None
        if okcolor.to_hex(o) != okcolor.to_hex(self.state.value):
            self.choose(o)
        return True

    # ---- Krita's side ----

    def external(self, rgb16):
        """Krita's foreground colour is `rgb16`: a pick made elsewhere (the eyedropper, the palette, X) or our own echo.
        True if it is a new colour, which is then on show and remembered; nothing is written back."""
        if rgb16 is None or gap(rgb16, self.rgb16()) <= 1:
            return False
        before = self.state.value
        self.state.set_external(from_rgb16(rgb16, before[2]))
        self._sent = rgb16
        self.previous = before
        self.remember()
        self.message = None
        return True

    def adopt(self, rgb16):
        """A new view's colour: shown, not remembered (reading it is not picking)."""
        if rgb16 is None:
            return False
        self.state.set_external(from_rgb16(rgb16, self.state.value[2]))
        self._sent = rgb16
        return True

    def match_items(self, background16):
        """The Match menu: (label, 0-255 colour, value 0-100, value 0..1) for Krita's background and each recent colour."""
        items = []
        if background16 is not None:
            o = from_rgb16(background16, self.state.value[2])
            items.append(("Background colour", okcolor.rgb255(o), value_of(o)))
        for h in self.recent:
            o = hex_to_oklch(h)
            items.append((h.upper(), okcolor.rgb255(o), value_of(o)))
        return items


def hex_to_oklch_keep(hex6, hue):
    return keep_hue(hex_to_oklch(hex6), hue)
