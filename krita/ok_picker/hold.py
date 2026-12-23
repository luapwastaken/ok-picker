"""The value lock's moves and the picker state that runs them (Design Tools' hold.ts and usePickerColour).

A hold is the value being kept while one colour is edited, plus what the colour was asked to be (the
saturation or chroma you set), so a hue that can't reach it for a while gives it back when it can. Each
move takes the colour and the change asked of it and returns the colour that keeps the value.

Two layers:
  * the pure moves (`hsb_move`, `hsl_move`, `oklch_move`, `project_move`, `capture`, `resolve`), and
  * `PickerState`, which owns the colour, the two locks, the remembered target and the "what you typed"
    tuples, and turns a drag, an arrow key or a typed number into the next colour. One call per event.
"""

from collections import namedtuple

from . import areas, planes
from .arith import clamp, round_to, wrap_hue
from .models import cmyk_of, from_cmyk, from_hsb, from_hsl, from_rgb255, hsb_of, hsl_of, rgb_of, same_colour
from .okcolor import js_round, max_chroma_dt
from .value import hold_value, hsb_hold, hsl_hold, value_of

# a value within one 8-bit step of black or white has a single colour, so there is nothing to hold
INERT = 0.004

# target: the value held, 0..1, captured from the colour when the lock first sees it
# s, c: the HSB saturation and the OKLCH chroma last set, kept through a hue sweep
# last: the colour the lock last made; the next edit holds the same target only while the colour is still this
Hold = namedtuple("Hold", "target s c last")
# v: the model's tuple; hold: None means the colour was set outright (the next edit captures a new target);
# o: the colour itself, where the tuple only approximates it (CMYK)
Move = namedtuple("Move", "v hold o", defaults=(None,))


def can_hold(target):
    return INERT <= target <= 1 - INERT


def capture(o):
    return Hold(value_of(o), hsb_of(o)[1], o[1], tuple(o))


def resolve(prev, value):
    """The hold for this colour: the one the lock left it with, or a new one when the colour came from elsewhere
    (a new swatch, an undo, a typed value)."""
    return prev if prev is not None and same_colour(prev.last, value) else capture(value)


def hsb_move(hold, cur, nxt):
    """HSB: the hue and saturation hold the value by solving brightness; brightness itself is the carrier,
    so changing it is a new value."""
    if not can_hold(hold.target) or nxt[2] != cur[2]:
        return Move(tuple(nxt), None)
    set_ = nxt[1] != cur[1]
    s, b = hsb_hold(hold.target, nxt[0], nxt[1] if set_ else hold.s)
    v = (nxt[0], s, b)
    return Move(v, hold._replace(s=s if set_ else hold.s, last=from_hsb(v)))


def hsl_move(hold, cur, nxt):
    """HSL: lightness is the carrier."""
    if not can_hold(hold.target) or nxt[2] != cur[2]:
        return Move(tuple(nxt), None)
    v = (nxt[0], nxt[1], hsl_hold(hold.target, nxt[0], nxt[1]))
    return Move(v, hold._replace(last=from_hsl(v)))


def oklch_move(hold, cur, nxt):
    """OKLCH: chroma and hue hold the value by solving L; L is the carrier."""
    if not can_hold(hold.target) or nxt[0] != cur[0]:
        return Move(tuple(nxt), None)
    set_ = nxt[1] != cur[1]
    v = hold_value(hold.target, nxt[1] if set_ else hold.c, nxt[2])
    return Move(v, hold._replace(c=v[1] if set_ else hold.c, last=v))


def project_move(hold, made):
    """RGB and CMYK have no one carrier: the colour the drag made keeps its hue and chroma and gets the held value."""
    if not can_hold(hold.target):
        return Move(tuple(made), None)
    v = hold_value(hold.target, made[1], made[2])
    return Move(v, hold._replace(c=v[1], last=v))


_SAT_MOVES = {"hsb": hsb_move, "hsl": hsl_move}
_MAKE = {"hsb": from_hsb, "hsl": from_hsl}
_READ = {"hsb": hsb_of, "hsl": hsl_of}


# ---- the picker state ----


class PickerState:
    """The colour, the value lock and hue lock, and what the pickers keep between events.

    HSB, HSL and CMYK don't survive a trip through the colour (a grey has no hue, black no saturation, CMYK no
    grey component), so what was last set in one of them is kept while it still is the colour, and the fields show
    what you set. With the value lock on, every move that isn't the value itself (hue, saturation, chroma: a drag,
    an arrow or a typed H, S or C) is solved to the value the colour had when the lock first saw it; `hold`
    remembers that value while the colour is the one the lock last made. Anything else that lands on the colour
    (another swatch, an undo, a typed L, B or hex, the eyedropper) is a new colour and the lock holds its value
    from then on: tell the state with `set_external`.

    Every mutating call returns the new colour (an OKLCH triple), or None when nothing changed; `self.value` is
    always the colour. `self.note` is a short message after a typed chroma was capped, else None.
    """

    def __init__(self, value=(0.6, 0.1, 30.0), value_lock=False, hue_lock=False):
        self.value = tuple(value)
        self.value_lock = value_lock
        self.hue_lock = hue_lock
        self.hold = None
        self.kept = None  # (model, tuple): what was last set in HSB, HSL or CMYK
        self.note = None

    # -- reading --

    def lock(self):
        """The hold the colour has (a new one when it came from elsewhere), or None with the lock off."""
        return resolve(self.hold, self.value) if self.value_lock else None

    def on(self):
        """The hold with something to do: a colour near black or white has one value to give."""
        lock = self.lock()
        return lock if lock is not None and can_hold(lock.target) else None

    @property
    def target(self):
        """The value held, 0..1, when the lock has something to hold; None when it is off, or at black or white."""
        on = self.on()
        return on.target if on else None

    @property
    def chroma(self):
        """The chroma the lock remembers, which the H by L plane draws its line at."""
        on = self.on()
        return on.c if on else None

    def _from_cmyk(self, k):
        return from_cmyk(k, self.value[2])

    def _make(self, model, v):
        return self._from_cmyk(v) if model == "cmyk" else _MAKE[model](v)

    def values(self, model):
        """The model's numbers for the fields: what was set, while it still is the colour, else read from it."""
        if model in ("hsb", "hsl", "cmyk"):
            if self.kept and self.kept[0] == model and same_colour(self._make(model, self.kept[1]), self.value):
                return self.kept[1]
            return cmyk_of(self.value) if model == "cmyk" else _READ[model](self.value)
        return rgb_of(self.value) if model == "rgb" else tuple(self.value)

    # -- writing --

    def _emit(self, o, hold):
        self.hold = hold
        self.value = tuple(o)
        return self.value

    def _free(self, o):
        """The hold for a colour set outright: at black or white the lock holds nothing for the whole gesture,
        even once the drag has left it."""
        lock = self.lock()
        return lock._replace(last=tuple(o)) if lock is not None and self.on() is None else None

    def begin(self):
        """A gesture begins: a colour that had nothing to hold is looked at afresh."""
        if self.hold is not None and not can_hold(self.hold.target):
            self.hold = None

    def set_external(self, o):
        """A colour that came from elsewhere (Krita's foreground, a swatch, an undo): the lock holds its value from now on."""
        self.value = tuple(o)

    def retarget(self, o):
        """A colour typed or chosen outright."""
        return self._emit(o, self._free(o))

    def set_value(self, t):
        """The colour's value set outright (0..1) at its hue and the chroma last asked of it (which gives way where
        sRGB runs out): the Value field and Match. With the lock on, that value is the one held."""
        on = self.on()
        o = hold_value(t, on.c if on else self.value[1], self.value[2])
        hold = (on or capture(o))._replace(target=t, last=o) if self.value_lock else None
        return self._emit(o, hold)

    def slide(self, nxt):
        """A chroma or hue move on the OKLCH plane or its tracks: the colour it made."""
        on = self.on()
        m = oklch_move(on, self.value, nxt) if on else None
        return self._emit(m.v if m else nxt, m.hold if m else self._free(nxt))

    def max_chroma(self):
        """Jump to the most chroma sRGB has here (at the held value, with the lock on)."""
        l, c, h = self.value
        on = self.on()
        edge = hold_value(on.target, 0.5, h)[1] if on else max_chroma_dt(l, h, "srgb")
        return self.slide((l, int(edge * 1e4) / 1e4, h))

    def _set_sat(self, model, nxt):
        """HSB or HSL set to `nxt`, through the hold's move when there is one."""
        on = self.on()
        cur = self.values(model)
        r = _SAT_MOVES[model](on, cur, nxt) if on else None
        self.kept = (model, r.v if r else tuple(nxt))
        o = _MAKE[model](self.kept[1])
        return self._emit(o, r.hold if r else self._free(o))

    def set_channel(self, model, i, x, typed=False):
        """One number of a model set to `x`: a drag, an arrow, or `typed` into its field (OKLCH L as 0-100).

        Under the value lock a hue, saturation or chroma move keeps the value. The carrier (B of HSB, L of HSL,
        L of OKLCH) is the value itself and sets outright, as does a typed RGB or CMYK number (they have no
        carrier). A dragged RGB or CMYK number is projected onto the held value."""
        self.note = None
        cur = self.values(model)
        nxt = tuple(x if j == i else v for j, v in enumerate(cur))
        on = self.on()
        if model == "oklch":
            if i == 0:
                return self.retarget((x / 100, cur[1], cur[2]))
            made = self.slide(nxt)
            if typed and i == 1 and on and made[1] < x - 1e-3:
                self.note = "Capped at %.3f, the most sRGB has at this value" % made[1]
            return made
        if model in ("hsb", "hsl"):
            return self._set_sat(model, nxt)
        made = from_rgb255(nxt, self.value[2]) if model == "rgb" else self._from_cmyk(nxt)
        if on and not typed:
            m = project_move(on, made)
            if model == "cmyk":
                self.kept = ("cmyk", cmyk_of(m.v))
            return self._emit(m.v, m.hold)
        if model == "cmyk":
            self.kept = ("cmyk", nxt)
        return self.retarget(made)

    def channel_lock(self, model, i):
        """Why a track doesn't drag: 'value' (it carries the held value), 'hue' (the hue lock) or None."""
        if self.on() and ((model in ("hsb", "hsl") and i == 2) or (model == "oklch" and i == 0)):
            return "value"
        is_hue = (model in ("hsb", "hsl") and i == 0) or (model == "oklch" and i == 2)
        return "hue" if self.hue_lock and is_hue else None

    def track_colour(self, model, i, x):
        """The colour a track shows at `x` for channel i, the other numbers held (and the value held, with the
        lock on): what the gradient under a slider is made of. For OKLCH C and H tracks with the lock on, call
        value.hold_value(target, c, h) yourself, as the lock's track is that."""
        cur = self.values(model)
        nxt = tuple(x if j == i else v for j, v in enumerate(cur))
        on = self.on()
        if model == "oklch":
            return nxt
        if model in ("hsb", "hsl"):
            return _MAKE[model]((_SAT_MOVES[model](on, cur, nxt).v) if on else nxt)
        made = from_rgb255(nxt, self.value[2]) if model == "rgb" else self._from_cmyk(nxt)
        return project_move(on, made).v if on else made

    # -- the areas (the Square, and the Wheel's inner square) --

    def area_move(self, kind, u, v):
        """The pointer at (u, v) on an area (0..1 from the left and bottom): the new colour, or None if nothing
        changes. Held to a value, HSB and HSL take only the saturation from the pointer, RGB rides the value's
        line, and OKLCH leaves L to the hold."""
        on = self.on()
        if kind in ("hsb", "hsl"):
            vals = self.values(kind)
            _, sat, up = vals
            s = round_to(u * 100, 1)
            t = up if on else round_to(v * 100, 1)
            return self._set_sat(kind, (vals[0], s, t)) if (s != sat or t != up) else None
        if kind == "rgb":
            r, g, b = rgb_of(self.value)
            c = areas.rgb_on_line(on.target, r, u) if on else areas.rgb_at(r, u, v)
            if not c or (c[1] == g and c[2] == b):
                return None
            o = from_rgb255(c, self.value[2])
            return self._emit(o, on._replace(last=o) if on else self._free(o))
        l, c, h = self.value
        at = planes.plane_colour("lc", u, v, self.value, planes.plane_axis(planes.plane_hue(h)))
        return self._oklch_to((l if on else round_to(at[0], 3), round_to(at[1], 3), h), bool(on))

    def _oklch_to(self, nxt, held):
        if nxt[0] == self.value[0] and nxt[1] == self.value[1]:
            return None
        return self.slide(nxt) if held else self.retarget(nxt)

    def area_key(self, kind, dx, dy):
        """An arrow on an area (a step across and up; multiply by 10 for Shift): the new colour or None.
        Held to a value, Up and Down change it (they move the carrier); Left and Right slide along the line."""
        on = self.on()
        if kind in ("hsb", "hsl"):
            vals = self.values(kind)
            _, sat, up = vals
            s = clamp(js_round(sat) + dx, 0, 100)
            t = up if on and not dy else clamp(js_round(up) + dy, 0, 100)
            return self._set_sat(kind, (vals[0], s, t)) if (s != sat or t != up) else None
        if kind == "rgb":
            r, g, b = rgb_of(self.value)
            along = bool(on) and not dy
            nxt = (
                areas.rgb_on_line(on.target, r, (b + dx) / 255)
                if along
                else (r, clamp(g + dy, 0, 255), clamp(b + dx, 0, 255))
            )
            if not nxt or (nxt[1] == g and nxt[2] == b):
                return None
            o = from_rgb255(nxt, self.value[2])
            return self._emit(o, on._replace(last=o)) if along else self.retarget(o)
        l, c, h = self.value
        nxt = (clamp(round_to(l + dy * 0.01, 3), 0, 1), clamp(round_to(c + dx * 0.002, 3), 0, 0.4), h)
        return self._oklch_to(nxt, bool(on) and not dy)

    def ring_set(self, kind, hue):
        """The Wheel's ring: the hue of the HSB or HSL area (the UI disables the ring under the hue lock)."""
        return self.set_channel(kind, 0, wrap_hue(hue))

    # -- the OKLCH planes --

    def plane_move(self, pid, u, v):
        """A pointer at (u, v) on an OKLCH plane (0..1 from the left and bottom): the new colour or None.

        The fixed channel stays exactly as it is; the others take the NumberFields' roundings (H 0.1, L and C
        0.001). The hue lock keeps H; with the value lock on, a plane with L on y leaves L to the hold."""
        o = self.value
        at = planes.plane_colour(pid, u, v, o, planes.plane_axis(planes.plane_hue(o[2])))
        fixed_i = {"h": 2, "l": 0, "c": 1}[planes.PLANES[pid]["fixed"]]
        nxt = [o[i] if i == fixed_i else round_to(at[i], 1 if i == 2 else 3) for i in range(3)]
        if self.hue_lock:
            nxt[2] = o[2]
        on = self.on()
        if on and planes.PLANES[pid]["y"] == "l":
            nxt[0] = o[0]
        if tuple(nxt) == o:
            return None
        return self.slide(tuple(nxt)) if on else self.retarget(tuple(nxt))

    def plane_key(self, pid, dx, dy, big=False):
        """An arrow on an OKLCH plane (Shift = big, x10): the new colour or None. Each channel steps by its own
        amount (L 0.01, C 0.002, H 1); the hue lock keeps H; held to a value, Up and Down (L) change it."""
        l, c, h = self.value
        k = 10 if big else 1
        spec = planes.PLANES[pid]
        nxt = [l, c, h]
        idx = {"l": 0, "c": 1, "h": 2}

        def move(ch, d):
            if not d or (ch == "h" and self.hue_lock):
                return
            i = idx[ch]
            v = nxt[i] + d * planes.STEPS[ch] * k
            nxt[i] = round_to(wrap_hue(v), 1) if ch == "h" else clamp(round_to(v, 3), 0, 1 if ch == "l" else 0.4)

        move(spec["x"], dx)
        move(spec["y"], dy)
        if tuple(nxt) == (l, c, h):
            return None
        on = self.on()
        carrier = bool(on) and spec["y"] == "l"
        return self.slide(tuple(nxt)) if on and not (carrier and dy) else self.retarget(tuple(nxt))
