"""One number of a colour model as the docker shows it: its field, its track (the colours dragging it gives, the other
numbers held) and what moves it. A port of the `Channel`s of Design Tools' pickerModels.ts, over `PickerState`.
No Qt: tracks are lists of colours or strips of pixels, which the widgets paint."""

from . import areas, planes
from .models import MODEL_SPECS
from .okcolor import display_rgb, max_chroma_dt
from .value import hold_value

VALUE_HELD = "Value is held: type it in the Value field, or turn off Hold value"
HUE_HELD = "Hue is held: turn off Hold hue to move it"
LOCKED_STOPS = 25  # a track bent by the hold is no longer piecewise linear: sample it
STOPS = {"hsb": (7, 2, 2), "hsl": (7, 2, 3), "rgb": (2, 2, 2), "cmyk": (2, 2, 2, 2)}


class Track:
    """What a track paints: `stops` (evenly spaced sRGB colours, 0-255 floats) or `paint(w)` (a StripArt that is clear
    where sRGB has no colour; `key` names what it depends on), the `limit` fraction where the colours end, and a hint."""

    __slots__ = ("stops", "paint", "key", "limit", "note")

    def __init__(self, stops=None, paint=None, key=None, limit=None, note=None):
        self.stops, self.paint, self.key, self.limit, self.note = stops, paint, key, limit, note


class Channel:
    """label, the number shown, the field's range, step, decimals and unit, whether it wraps (hue), the track's span when
    it differs from the field's (chroma runs to the plane's axis), where sRGB ends (`snap`, a number), the reason a
    track doesn't drag (`lock`: 'value' or 'hue' or None) and the `track`."""

    __slots__ = ("label", "value", "lo", "hi", "step", "precision", "unit", "wrap", "span", "snap", "lock", "track")

    def __init__(
        self, label, value, lo, hi, step, precision, unit="", wrap=False, span=None, snap=None, lock=None, track=None
    ):
        self.label, self.value, self.lo, self.hi, self.step, self.precision = label, value, lo, hi, step, precision
        self.unit, self.wrap, self.span, self.snap, self.lock, self.track = (
            unit,
            wrap,
            span or (lo, hi),
            snap,
            lock,
            track,
        )

    def reason(self):
        return {"value": VALUE_HELD, "hue": HUE_HELD}.get(self.lock)


def _rgb(o):
    return tuple(v * 255 for v in display_rgb(o))


def _stops(n, at):
    return [_rgb(at(i / (n - 1))) for i in range(n)]


def build(state, model, i, track=True):
    """Channel `i` of `model` for the state's colour; `track=False` leaves out the colours of its track (a field needs only
    the number)."""
    if model == "oklch":
        return _oklch(state, i, track)
    label, mx, unit = MODEL_SPECS[model][i]
    vals = state.values(model)
    lock = state.channel_lock(model, i)
    held = state.on() is not None and lock != "value"
    n = LOCKED_STOPS if held else STOPS[model][i]
    made = Track(_stops(n, lambda t: state.track_colour(model, i, t * mx))) if track else None
    return Channel(label, vals[i], 0, mx, 1, 0, unit, wrap=label == "H", lock=lock, track=made)


def channels(state, model, track=True):
    return [build(state, model, i, track) for i in range(len(MODEL_SPECS[model]))]


def fields(state, model):
    """The model's numbers for its fields, with no tracks."""
    return channels(state, model, False)


def hue_bar(state, model):
    """The Square's third-component bar: the hue (every hue at full saturation unless held), red for RGB."""
    kind = areas.area_kind(model)
    i = 2 if kind == "oklch" else 0
    ch = build(state, kind, i)
    if kind in ("hsb", "hsl") and state.on() is None:
        ch.track = Track([rgb for _, rgb in areas.hue_bar()])
    return ch


def _oklch(state, i, track=True):
    l, c, h = state.value
    on = state.on()
    lock = state.channel_lock("oklch", i)
    if i == 0:
        return Channel(
            "L",
            l * 100,
            0,
            100,
            0.5,
            1,
            lock=lock,
            track=Track(paint=lambda w: planes.l_strip(c, h, w), key=("L", round(c, 4), round(h, 3)))
            if track
            else None,
        )
    if i == 1:
        edge = hold_value(on.target, 0.5, h)[1] if on else max_chroma_dt(l, h, "srgb")
        axis = planes.plane_axis(planes.plane_hue(h))
        if not track:
            return Channel("C", c, 0, 0.4, 0.001, 3, span=(0, axis), snap=edge, lock=lock)
        if on:
            stops = _stops(LOCKED_STOPS, lambda t: hold_value(on.target, t * edge, h))
        else:
            stops = _stops(8, lambda t: (l, t * edge, h))
        return Channel(
            "C", c, 0, 0.4, 0.001, 3, span=(0, axis), snap=edge, lock=lock, track=Track(stops, limit=edge / axis)
        )
    if not track:
        return Channel("H", h, 0, 360, 1, 1, "°", wrap=True, lock=lock)
    if on:
        track = Track(_stops(LOCKED_STOPS, lambda t: hold_value(on.target, on.c, t * 360)))
    else:
        grey = c < planes.GREY_STRIP
        note = "Shown at chroma %.2f: this colour is too grey for its hue to show" % planes.FLOOR if grey else None
        track = Track(paint=lambda w: planes.h_strip(l, c, w), key=("H", round(l, 4), round(c, 4)), note=note)
    return Channel("H", h, 0, 360, 1, 1, "°", wrap=True, lock=lock, track=track)
