"""Pasted colour lists (Design Tools' src/shared/palette/paste.ts): one colour per line or comma outside parentheses, names,
JSON, plain number triples."""

import json
import math
import re
from collections import namedtuple
from .jsnum import WS as _WS, js_str
from .models import hex_to_oklch, keep_hue
from .okcolor import clamp01, norm_hue
from .delta_e import delta_e
from .css_colour import parse_css, parse_hex, to_oklch


# ---- pasted colour lists (paste.ts) ----

# names: what the text called each colour (None: nothing); hints: the property or token key it sat under
Pasted = namedtuple("Pasted", "colours names hints rejected notes")


_PUNCT_CLASS = "[" + _WS + r"\"'`:=;,\-*\[\]{}()" + "]+"


_PUNCT = re.compile(rf"^{_PUNCT_CLASS}|{_PUNCT_CLASS}$")


_FN = re.compile(r"\b(rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\(([^()]*)\)", re.I | re.A)


_HASH_HEX = re.compile(r"#([0-9a-f]{3,8})\b", re.I | re.A)


_BARE_HEX = re.compile(r"^(?:(.*?)\s*[:=]\s*)?((?:0x)?(?:[0-9a-f]{3}|[0-9a-f]{6}))$", re.I | re.A)


_KEYWORD = re.compile(r"^(?:(.*?)\s*[:=]\s*)?([a-z]+)$", re.I | re.A)


_COMMENT = re.compile(rf"/\*.*?\*/|(?:^|[{_WS}])//.*$")


_N = r"[+-]?(?:\d+\.?\d*|\.\d+)"


_NUMBERS = re.compile(
    rf"^(\[)?\s*({_N})(?:\s*,\s*|\s+)({_N})(?:\s*,\s*|\s+)({_N})(?:(?:\s*,\s*|\s+)({_N}))?\s*\]?$", re.A
)


_ALPHA_NOTE = "Alpha is ignored"


_ALPHA = re.compile(r"#(?:[0-9a-f]{4}|[0-9a-f]{8})\b|\b(?:rgba|hsla)\(|/\s*[\d.]+%?\s*\)", re.I | re.A)


_ARG = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(%|deg|rad|grad|turn)?$", re.I | re.A)


_PERCENT_OF = {
    "rgb": (255, 255, 255),
    "hsl": ("hue", 100, 100),
    "oklch": (1, 0.4, "hue"),
    "oklab": (1, 0.4, 0.4),
    "lab": (100, 125, 125),
}


_TO_DEG = {"": 1, "deg": 1, "rad": 180 / math.pi, "grad": 0.9, "turn": 360}


def _from_numbers(item):
    """Colours as plain numbers. Any above 1, or whole numbers: RGB 0-255 (Photoshop, Krita, Cinema 4D).
    Fractions up to 1 (or only 0s and 1s): in brackets sRGB 0-1 (an After Effects array, 4th is alpha), else this
    tool's own "Linear RGB 0-1" copy. None when it isn't numbers, or they fit neither."""
    m = _NUMBERS.match(item.strip(_WS))
    if not m:
        return None
    v = [float(m.group(2)), float(m.group(3)), float(m.group(4))]
    alpha = m.group(5) is not None
    unit = all(0 <= x <= 1 for x in v) and (any(not x.is_integer() for x in v) or 1 in v)
    if unit:
        return to_oklch({"mode": "rgb" if m.group(1) else "lrgb", "r": v[0], "g": v[1], "b": v[2]}), alpha
    if any(not x.is_integer() or x < 0 or x > 255 for x in v):
        return None
    return to_oklch({"mode": "rgb", "r": v[0] / 255, "g": v[1] / 255, "b": v[2] / 255}), alpha


def _clean_name(n):
    return re.sub(r"^colou?r[-_.]+(?=\S)", "", n, flags=re.I)


def _split_outside_parens(line):
    items, depth, cur = [], 0, ""
    for ch in line:
        depth += 1 if ch == "(" else -1 if ch == ")" else 0
        if ch != "," or depth > 0:
            cur += ch
        else:
            items.append(cur)
            cur = ""
    items.append(cur)
    return [s for s in (x.strip(_WS) for x in items) if s]


def _arg(s):
    if s.lower() == "none":
        return (0.0, "")
    m = _ARG.match(s)
    return (float(m.group(1)), (m.group(2) or "").lower()) if m else None


def _value(a, percent):
    n, unit = a
    if percent == "hue":
        d = _TO_DEG.get(unit)
        return math.nan if d is None else n * d
    return n / 100 * percent if unit == "%" else n if unit == "" else math.nan


def _from_function(name, body, whole):
    """CSS colour functions, legacy (commas) and modern (spaces, "/ alpha") syntax; alpha is ignored. hwb(),
    lch() and color() go through the CSS parser."""
    fn = "rgb" if name == "rgba" else "hsl" if name == "hsla" else name
    if fn not in _PERCENT_OF:
        return parse_css(whole)
    args = [_arg(s) for s in re.split(r"[\s,]+", re.split(rf"[{_WS}]*/[{_WS}]*", body.strip(_WS))[0]) if s]
    if len(args) < 3 or len(args) > 4 or any(a is None for a in args):
        return None
    x, y, z = (_value(a, _PERCENT_OF[fn][i]) for i, a in enumerate(args[:3]))
    if not all(math.isfinite(v) for v in (x, y, z)):
        return None
    if fn == "rgb":
        return to_oklch({"mode": "rgb", "r": clamp01(x / 255), "g": clamp01(y / 255), "b": clamp01(z / 255)})
    if fn == "hsl":
        return to_oklch({"mode": "hsl", "h": x, "s": clamp01(y / 100), "l": clamp01(z / 100)})
    if fn == "oklch":
        return (clamp01(x), max(0.0, y), norm_hue(z))
    if fn == "oklab":
        return to_oklch({"mode": "oklab", "l": clamp01(x), "a": y, "b": z})
    return to_oklch({"mode": "lab", "l": min(100.0, max(0.0, x)), "a": y, "b": z})  # lab, D50 as in CSS


def _from_hex_digits(digits):
    """3, 4, 6 or 8 digits; the alpha digits of 4 and 8 are dropped (palettes are opaque)."""
    n = len(digits)
    hex6 = parse_hex(digits[: n - n // 4] if n in (4, 8) else digits)
    return hex_to_oklch(hex6) if hex6 else None


def _find_colours(item):
    """The colours written in one item, each with its source text; None when there is none."""
    found = [
        (m.start(), m.group(0), _from_function(m.group(1).lower(), m.group(2), m.group(0))) for m in _FN.finditer(item)
    ]
    found += [(m.start(), m.group(0), _from_hex_digits(m.group(1))) for m in _HASH_HEX.finditer(item)]
    found.sort(key=lambda f: f[0])
    if found:
        return [(t, o) for _, t, o in found]
    bare = _BARE_HEX.match(item)
    if bare:
        return [(bare.group(2), _from_hex_digits(re.sub(r"^0x", "", bare.group(2), flags=re.I)))]
    word = _KEYWORD.match(item)
    named = parse_css(word.group(2)) if word else None
    return [(word.group(2), named)] if named else None


_DERIVED_NOTE = "Skipped the hex twins and the on-primary colour, which are worked out from the colours"


_DECL = re.compile(r"--([\w-]+)\s*:[^;\n}]*;?", re.A)  # a custom property


_BLOCK_LINE = re.compile(
    r"^\s*(?:[:@.#\w-]+(?:\s+\w+)?\s*)?\{\s*$|^\s*\}\s*$", re.M
)  # a rule's opening or closing line


_NAMED_DECL = re.compile(r"^\s*--([\w-]+)\s*:\s*([^;]*?)\s*;\s*/\*\s*(.*?)\s*\*/\s*$")


_ON_PRIMARY = re.compile(r"(?:color-)?on-primary(?:-hex)?")


def _without_derived(text, notes):
    """The text without the helpers Design Tools' own CSS adds (a colour's `-hex` twin, `--on-primary`), and without a
    stylesheet's braces, so pasting an export back brings in the palette and not its twins."""
    if not re.search(r"--[\w-]+\s*:", text, re.A):
        return text
    declared = {m.group(1) for m in _DECL.finditer(text)}

    def keep(m):
        prop = m.group(1)
        twin = prop.endswith("-hex") and prop[:-4] in declared
        return "" if twin or _ON_PRIMARY.fullmatch(prop) else m.group(0)

    kept = _DECL.sub(keep, text)
    if kept != text:
        notes.append(_DERIVED_NOTE)
    return _BLOCK_LINE.sub("", kept)


def _css_line(line):
    """(text, hint) without its comment; `--ember: oklch(...); /* Ember */` keeps the comment as the name."""
    m = _NAMED_DECL.match(line)
    if m and m.group(3):
        return f"{m.group(3)}: {m.group(2)}", m.group(1)
    m = re.match(r"\s*--([\w-]+)\s*:", line, re.A)
    return _COMMENT.sub("", line), m.group(1) if m else None


def _token_value(v):
    """A design token's colour value ({colorSpace, components, hex}) as text."""
    if isinstance(v.get("hex"), str):
        return v["hex"]
    c = [0 if x == "none" else x for x in v["components"]] if isinstance(v.get("components"), list) else []
    if len(c) != 3 or not all(_is_number(x) for x in c):
        return None
    numbers, space = " ".join(js_str(x) for x in c), v.get("colorSpace")
    return (
        f"{space}({numbers})"
        if space in ("oklch", "oklab")
        else f"color({space} {numbers})"
        if space in ("srgb", "display-p3")
        else None
    )


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _reject_constant(name):
    raise ValueError(name)


def _json_lines(text):
    """A JSON paste as ("name: colour", hint) lines, keeping only strings that are colours; None when it isn't JSON."""
    t = text.strip(_WS)
    if not t or t[0] not in "[{":
        return None
    try:
        data = json.loads(t, parse_constant=_reject_constant)
    except ValueError:
        return None
    lines = []

    def add(colour, name, hint=None):
        if isinstance(colour, str) and _find_colours(colour):
            lines.append((f"{name}: {colour}" if isinstance(name, str) and name else colour, hint or None))

    def first(*found):
        return next((x for x in found if x is not None), None)

    def full(o):
        ok = o.get("oklch")
        return (
            f"oklch({' '.join(js_str(x) for x in ok)})"
            if isinstance(ok, list) and len(ok) == 3 and all(_is_number(x) for x in ok)
            else None
        )

    def walk(v, key):
        if isinstance(v, list):
            for x in v:
                walk(x, "")
            return
        if not isinstance(v, dict):
            return add(v, key)
        # Design Tools' JSON keeps full-precision OKLCH beside the hex; its tokens file keeps it under $extensions
        ext = v.get("$extensions")
        mine = ext.get("com.designtools") if isinstance(ext, dict) else None
        mine = mine if isinstance(mine, dict) else {}
        value = v.get("$value")
        colour = (
            full(v)
            or full(mine)
            or first(
                _token_value(value) if isinstance(value, dict) else None,
                v.get("hex"),
                value,
                v.get("value"),
                v.get("color"),
                v.get("colour"),
            )
        )
        if isinstance(colour, str):
            role = mine.get("role")
            add(colour, first(mine.get("name"), v.get("name"), key), role if isinstance(role, str) else key)
        else:
            for k, x in v.items():
                if not k.startswith("$"):  # $type, $description and $extensions describe a token
                    walk(x, k)

    # a bare array of three or four numbers (an After Effects colour) is one colour, read as it is
    if isinstance(data, list) and 3 <= len(data) <= 4 and all(_is_number(x) for x in data):
        return [("[" + ", ".join(js_str(x) for x in data) + "]", None)]
    walk(data, "")
    return lines


def parse_colours(text):
    """Pasted colours: one per line, or separated by commas outside parentheses. Text around a colour is its name
    ("Ember: #e8643c"). A JSON paste (a list, a tokens object) is read for its name and colour pairs.
    Returns Pasted(colours, names, hints, rejected, notes); the first colour is what a colour field takes."""
    colours, names, hints, rejected, notes = [], [], [], [], []
    lines = _json_lines(text)
    if lines is None:
        lines = [_css_line(line) for line in re.split(r"\r?\n", _without_derived(text, notes))]
    items = []

    def add(oklch, name, hint):
        # the same colour written two ways (0-1 floats are not exact bytes) is one colour: closer than one 8-bit step
        for i, c in enumerate(colours):
            if delta_e(c, oklch) < 0.5:
                if names[i] is None:
                    names[i] = name  # "#abc, Ember: #aabbcc": one colour, and it keeps the name
                if hints[i] is None:
                    hints[i] = hint
                return
        colours.append(oklch)
        names.append(name)
        hints.append(hint)

    for line, hint in lines:
        parts = _split_outside_parens(line)
        # numbers alone are one colour (0-255, or 0-1): "250, 250, 250" is a grey, not three 3-digit hexes
        numbers = _from_numbers(line)
        if numbers:
            if numbers[1] and _ALPHA_NOTE not in notes:
                notes.append(_ALPHA_NOTE)
            add(numbers[0], None, hint)
        elif len(parts) > 1 and all(re.fullmatch(r"[0-9]{1,3}", p) for p in parts):
            rejected.append(line.strip(_WS))
        else:
            items.extend((p, hint if len(parts) == 1 else None) for p in parts)
    for item, hint in items:
        found = _find_colours(item)
        if not found or any(o is None for _, o in found):
            rejected.append(item)
            continue
        rest = item
        for text_, _ in found:
            rest = rest.replace(text_, " ", 1)
        rest = _PUNCT.sub("", rest).strip(_WS)
        # a token written out ("accent": { "$value": "#e8643c" }) is called by its key
        if "$value" in rest:
            rest = _PUNCT.sub("", re.split(rf"[\"']?[{_WS}]*:", rest)[0])
        if _ALPHA.search(item) and _ALPHA_NOTE not in notes:
            notes.append(_ALPHA_NOTE)
        # a list number ("1.") or a lone bracket isn't a name
        name = _clean_name(rest) if len(found) == 1 and any(ch.isalpha() for ch in rest) else None
        for _, o in found:
            add(o, name, hint if len(found) == 1 else None)
    return Pasted(colours, names, hints, rejected, notes)


def parse_one(text, hue=0.0):
    """What a colour field makes of typed text: a hex as ever, otherwise the first colour a paste holds (an RGB, HSL
    or OKLCH code, a name, "Ember: #e8643c", the app's copy formats ...). A grey keeps `hue`. None when the text
    is no colour."""
    hex6 = parse_hex(text)
    if hex6:
        return keep_hue(hex_to_oklch(hex6), hue)
    first = parse_colours(text).colours
    return keep_hue(first[0], hue) if first else None
