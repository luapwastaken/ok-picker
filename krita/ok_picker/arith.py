"""The arithmetic a number field takes (+ - * / and parentheses, unary minus; no eval), and the number
helpers around a field: rounding, clamping, hue wrap.

Ports of Design Tools' src/renderer/ui/expr.ts, the helpers in scrub.ts and the commit rules of NumberField.tsx.
"""

import math
import re

from .jsnum import WS as _WS, js_str
from .okcolor import js_round


_NUMBER = re.compile(r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_TWO_NUMBERS = re.compile(rf"[0-9.)][{_WS}]+[0-9.(]")
_SPACE = re.compile(rf"[{_WS}]+")


def js_trim(s):
    return s.strip(_WS)


def _div(a, b):
    """a / b as JavaScript does it: no exception, infinities and NaN instead."""
    if b == 0:
        if a != a or a == 0:
            return math.nan
        return math.copysign(math.inf, a) * math.copysign(1.0, b)
    return a / b


def evaluate(text):
    """The value of the expression, or None when it isn't one (or isn't finite: a divide by zero)."""
    if _TWO_NUMBERS.search(text):  # "1 2" is two numbers, not twelve
        return None
    src = text.replace(",", ".")
    for a, b in (("−", "-"), ("–", "-"), ("×", "*"), ("·", "*"), ("÷", "/")):
        src = src.replace(a, b)
    src = _SPACE.sub("", src)
    at = 0

    def primary():
        nonlocal at
        if src[at : at + 1] == "(":
            at += 1
            v = total()
            if v is None or src[at : at + 1] != ")":
                return None
            at += 1
            return v
        m = _NUMBER.match(src, at)
        if not m:
            return None
        at = m.end()
        return float(m.group(0))

    def unary():
        nonlocal at
        if src[at : at + 1] in ("-", "+"):
            sign = -1 if src[at] == "-" else 1
            at += 1
            v = unary()
            return None if v is None else sign * v
        return primary()

    def product():
        nonlocal at
        v = unary()
        while v is not None and src[at : at + 1] in ("*", "/"):
            op = src[at]
            at += 1
            r = unary()
            v = None if r is None else (v * r if op == "*" else _div(v, r))
        return v

    def total():
        nonlocal at
        v = product()
        while v is not None and src[at : at + 1] in ("+", "-"):
            op = src[at]
            at += 1
            r = product()
            v = None if r is None else (v + r if op == "+" else v - r)
        return v

    v = total() if src else None
    return v if v is not None and at == len(src) and math.isfinite(v) else None


def parse_number(text, unit=None):
    """What a number field reads: the expression, with the field's own unit allowed after it ("62%", "180°").
    None when it isn't a number."""
    t = js_trim(text)
    if unit and t.lower().endswith(unit.lower()):
        t = js_trim(t[: -len(unit)])
    return evaluate(t)


# ── scrub.ts ──


def clamp(v, lo, hi):
    return min(max(v, lo), hi)


def wrap_to(v, lo, hi):
    """A circular value (a hue) past either end comes round the other side: 361 is 1, -10 is 350; 0 to 360 as they are."""
    if lo <= v <= hi:
        return v
    span = hi - lo
    return lo + math.fmod(math.fmod(v - lo, span) + span, span)


def wrap_hue(h):
    """0 <= h < 360 (space.ts wrapHue)."""
    return math.fmod(math.fmod(h, 360) + 360, 360)


def round_to(v, precision):
    f = 10**precision
    return js_round(v * f) / f or 0.0  # no -0


def decimals_of(step):
    s = js_str(step)
    return len(s.split(".")[1]) if "." in s else 0


def read_field(text, lo, hi, step=1, unit=None, precision=None, wrap=False):
    """What a NumberField does when Enter commits `text`: (value, None), or (None, message) when the text stays
    in the field with its message. A wrapped field (hue) folds an out-of-range entry round; others refuse it."""
    p = decimals_of(step) if precision is None else precision
    typed = parse_number(text, unit)
    v = None if typed is None else round_to(wrap_to(typed, lo, hi) if wrap else typed, p)
    if v is None:
        return None, "Type a number."
    if v < lo or v > hi:
        return None, "Out of range."
    return v, None


def step_field(value, text, direction, lo, hi, step=1, unit=None, precision=None, wrap=False, big=False):
    """An arrow key in a NumberField: one step from the typed text (or the value), Shift x10, clamped (a hue wraps)."""
    p = decimals_of(step) if precision is None else precision
    typed = None if text is None else parse_number(text, unit)
    frm = value if typed is None else typed
    nxt = frm + direction * step * (10 if big else 1)
    return round_to(wrap_to(nxt, lo, hi), p) if wrap else clamp(round_to(nxt, p), lo, hi)
