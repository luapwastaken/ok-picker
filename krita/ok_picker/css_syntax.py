"""Reading one colour in CSS syntax: a port of culori 4.0.2's parser. Hex 3/4/6/8, rgb(), hsl(), hwb(), lab(), lch(), oklab(),
oklch(), color(srgb | srgb-linear | display-p3 ...) and the 148 keywords.

Known gaps against culori: color() profiles other than srgb, srgb-linear and display-p3 (a98-rgb, prophoto-rgb,
rec2020, xyz*) read as invalid; `none` channels read as 0; a unit culori cannot tokenise ("10px") reads as invalid
where culori itself throws."""

import math
import re
from .colornames import NAMED
from .jsnum import WS as _WS


# ---- culori's tokenizer ----

_FUNCTION, _IDENT, _NUMBER, _PERCENT, _CLOSE, _NONE, _HUE, _ALPHA = (
    "function",
    "ident",
    "number",
    "percentage",
    ")",
    "none",
    "hue",
    "alpha",
)


_HUE_UNITS = {"deg": 1, "rad": 180 / math.pi, "grad": 9 / 10, "turn": 360}


_IDENT_START = re.compile(r"[^\x00-\x7F]|[a-zA-Z_]")


_IDENT_CP = re.compile(r"[^\x00-\x7F]|[-A-Za-z0-9_]")


class _Bad(Exception):
    """Text culori's tokenizer would crash on: read as not a colour."""


def _digit(c):
    return c != "" and c in "0123456789"


class _Lexer:
    def __init__(self, s):
        self.s = s
        self.i = 0

    def ch(self, k=0):
        j = self.i + k
        return self.s[j] if 0 <= j < len(self.s) else ""

    def is_num(self):
        c, c1 = self.ch(), self.ch(1)
        if c in ("-", "+"):
            return _digit(c1) or (c1 == "." and _digit(self.ch(2)))
        if c == ".":
            return _digit(c1)
        return _digit(c)

    def is_ident(self):
        if self.i >= len(self.s):
            return False
        c = self.ch()
        if _IDENT_START.match(c):
            return True
        if c == "-":
            if len(self.s) - self.i < 2:
                return False
            c1 = self.ch(1)
            return c1 == "-" or bool(_IDENT_START.match(c1))
        return False

    def digits(self):
        v = ""
        while _digit(self.ch()):
            v += self.ch()
            self.i += 1
        return v

    def ident(self):
        v = ""
        while self.i < len(self.s) and _IDENT_CP.match(self.ch()):
            v += self.ch()
            self.i += 1
        return v

    def num(self):
        value = ""
        if self.ch() in ("-", "+"):
            value += self.ch()
            self.i += 1
        value += self.digits()
        if self.ch() == "." and _digit(self.ch(1)):
            value += self.ch()
            self.i += 1
            value += self.digits()
        if self.ch() in ("e", "E"):
            if self.ch(1) in ("-", "+") and _digit(self.ch(2)):
                value += self.ch() + self.ch(1)
                self.i += 2
                value += self.digits()
            elif _digit(self.ch(1)):
                value += self.ch()
                self.i += 1
                value += self.digits()
        if self.is_ident():
            unit = self.ident()
            if unit in _HUE_UNITS:
                return (_HUE, float(value) * _HUE_UNITS[unit])
            raise _Bad
        if self.ch() == "%":
            self.i += 1
            return (_PERCENT, float(value))
        return (_NUMBER, float(value))

    def identlike(self):
        v = self.ident()
        if self.ch() == "(":
            self.i += 1
            return (_FUNCTION, v)
        if v == "none":
            return (_NONE, None)
        return (_IDENT, v)

    def skip_space(self):
        while self.i < len(self.s) and self.ch() in "\n\t ":
            self.i += 1


def _tokenize(text):
    lx = _Lexer(text.strip(_WS))
    tokens = []
    while lx.i < len(lx.s):
        ch = lx.ch()
        lx.i += 1
        if ch in "\n\t ":
            lx.skip_space()
            continue
        if ch == ",":
            return None
        if ch == ")":
            tokens.append((_CLOSE, None))
        elif ch in "+-.":
            lx.i -= 1
            if lx.is_num():
                tokens.append(lx.num())
            elif ch == "-" and lx.is_ident():
                tokens.append((_IDENT, lx.ident()))
            else:
                return None
        elif ch == "/":
            lx.skip_space()
            if lx.is_num():
                alpha = lx.num()
                if alpha[0] != _HUE:
                    tokens.append((_ALPHA, alpha))
                    continue
            if lx.is_ident() and lx.ident() == "none":
                tokens.append((_ALPHA, (_NONE, None)))
                continue
            return None
        elif ch in "0123456789":
            lx.i -= 1
            tokens.append(lx.num())
        elif _IDENT_START.match(ch):
            lx.i -= 1
            tokens.append(lx.identlike())
        else:
            return None
    return tokens


def _consume_coords(tokens, at, include_hue):
    coords = []
    while at < len(tokens):
        tok = tokens[at]
        at += 1
        t = tok[0]
        if t in (_NONE, _NUMBER, _ALPHA, _PERCENT) or (include_hue and t == _HUE):
            coords.append(tok)
            continue
        if t == _CLOSE:
            if at < len(tokens):
                return None
            continue
        return None
    if len(coords) < 3 or len(coords) > 4:
        return None
    if len(coords) == 4:
        if coords[3][0] != _ALPHA:
            return None
        coords[3] = coords[3][1]
    else:
        coords.append((_NONE, None))
    return coords if all(c[0] != _ALPHA for c in coords) else None


def _modern(tokens, include_hue):
    if not tokens or tokens[0][0] != _FUNCTION:
        return None
    coords = _consume_coords(tokens, 1, include_hue)
    return None if coords is None else (tokens[0][1], coords)


def _alpha_of(tok):
    return min(1.0, max(0.0, tok[1] if tok[0] == _NUMBER else tok[1] / 100))


def _opt(tok, f):
    """A channel from a token, or None for `none`."""
    return None if tok[0] == _NONE else f(tok)


# ---- the parsers: each returns a colour {mode, channels..., alpha} or None ----

_NUM = r"([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)"


_PER = _NUM + "%"


_NUM_PER = rf"(?:{_NUM}%|{_NUM})"


_C = r"\s*,\s*"


_HUE_RX = rf"(?:{_NUM}(deg|grad|rad|turn)|{_NUM})"


_RGB_NUM_OLD = re.compile(rf"^rgba?\(\s*{_NUM}{_C}{_NUM}{_C}{_NUM}\s*(?:,\s*{_NUM_PER}\s*)?\)$", re.ASCII)


_RGB_PER_OLD = re.compile(rf"^rgba?\(\s*{_PER}{_C}{_PER}{_C}{_PER}\s*(?:,\s*{_NUM_PER}\s*)?\)$", re.ASCII)


_HSL_OLD = re.compile(rf"^hsla?\(\s*{_HUE_RX}{_C}{_PER}{_C}{_PER}\s*(?:,\s*{_NUM_PER}\s*)?\)$", re.ASCII)


_HEX = re.compile(r"^#?([0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{4}|[0-9a-f]{3})$", re.I)


def _parse_rgb(parsed):
    if not parsed or parsed[0] not in ("rgb", "rgba"):
        return None
    r, g, b, a = parsed[1]
    if _HUE in (r[0], g[0], b[0]):
        return None
    res = {"mode": "rgb"}
    for k, t in (("r", r), ("g", g), ("b", b)):
        if t[0] != _NONE:
            res[k] = t[1] / 255 if t[0] == _NUMBER else t[1] / 100
    if a[0] != _NONE:
        res["alpha"] = _alpha_of(a)
    return res


def _parse_hex(color):
    m = _HEX.match(color)
    if not m:
        return None
    d = m.group(1)
    n = int(d, 16)
    k = len(d)
    if k == 3:
        return {
            "mode": "rgb",
            "r": (((n >> 8) & 0xF) | ((n >> 4) & 0xF0)) / 255,
            "g": (((n >> 4) & 0xF) | (n & 0xF0)) / 255,
            "b": ((n & 0xF) | ((n << 4) & 0xF0)) / 255,
        }
    if k == 4:
        return {
            "mode": "rgb",
            "r": (((n >> 12) & 0xF) | ((n >> 8) & 0xF0)) / 255,
            "g": (((n >> 8) & 0xF) | ((n >> 4) & 0xF0)) / 255,
            "b": (((n >> 4) & 0xF) | (n & 0xF0)) / 255,
            "alpha": ((n & 0xF) | ((n << 4) & 0xF0)) / 255,
        }
    if k == 6:
        return {"mode": "rgb", "r": ((n >> 16) & 0xFF) / 255, "g": ((n >> 8) & 0xFF) / 255, "b": (n & 0xFF) / 255}
    return {
        "mode": "rgb",
        "r": ((n >> 24) & 0xFF) / 255,
        "g": ((n >> 16) & 0xFF) / 255,
        "b": ((n >> 8) & 0xFF) / 255,
        "alpha": (n & 0xFF) / 255,
    }


def _alpha_legacy(m, i):
    if m.group(i) is not None:
        return max(0.0, min(1.0, float(m.group(i)) / 100))
    if m.group(i + 1) is not None:
        return max(0.0, min(1.0, float(m.group(i + 1))))
    return None


def _parse_rgb_legacy(color):
    res = {"mode": "rgb"}
    m = _RGB_NUM_OLD.match(color)
    div = 255
    if not m:
        m = _RGB_PER_OLD.match(color)
        div = 100
    if not m:
        return None
    for k, i in (("r", 1), ("g", 2), ("b", 3)):
        res[k] = float(m.group(i)) / div
    a = _alpha_legacy(m, 4)
    if a is not None:
        res["alpha"] = a
    return res


def _parse_named(color):
    n = NAMED.get(color.lower())
    return (
        None
        if n is None
        else {"mode": "rgb", "r": ((n >> 16) & 0xFF) / 255, "g": ((n >> 8) & 0xFF) / 255, "b": (n & 0xFF) / 255}
    )


def _parse_hsl(parsed):
    if not parsed or parsed[0] not in ("hsl", "hsla"):
        return None
    h, s, l, a = parsed[1]
    res = {"mode": "hsl"}
    if h[0] != _NONE:
        if h[0] == _PERCENT:
            return None
        res["h"] = h[1]
    if s[0] != _NONE:
        if s[0] == _HUE:
            return None
        res["s"] = s[1] / 100
    if l[0] != _NONE:
        if l[0] == _HUE:
            return None
        res["l"] = l[1] / 100
    if a[0] != _NONE:
        res["alpha"] = _alpha_of(a)
    return res


def _parse_hsl_legacy(color):
    m = _HSL_OLD.match(color)
    if not m:
        return None
    res = {"mode": "hsl"}
    if m.group(3) is not None:
        res["h"] = float(m.group(3))
    elif m.group(1) is not None and m.group(2) is not None:
        v, unit = float(m.group(1)), m.group(2)
        res["h"] = {"deg": v, "rad": v / math.pi * 180, "grad": v / 10 * 9, "turn": v * 360}[unit]
    if m.group(4) is not None:
        res["s"] = min(max(0.0, float(m.group(4)) / 100), 1.0)
    if m.group(5) is not None:
        res["l"] = min(max(0.0, float(m.group(5)) / 100), 1.0)
    a = _alpha_legacy(m, 6)
    if a is not None:
        res["alpha"] = a
    return res


def _parse_hwb(parsed):
    if not parsed or parsed[0] != "hwb":
        return None
    h, w, b, a = parsed[1]
    res = {"mode": "hwb"}
    if h[0] != _NONE:
        if h[0] == _PERCENT:
            return None
        res["h"] = h[1]
    for k, t in (("w", w), ("b", b)):
        if t[0] != _NONE:
            if t[0] == _HUE:
                return None
            res[k] = t[1] / 100
    if a[0] != _NONE:
        res["alpha"] = _alpha_of(a)
    return res


def _parse_lab_like(parsed, name, scale_ab, lch):
    """lab(), oklab(), lch(), oklch(): scale_ab is what 100% means for a and b (or for chroma)."""
    if not parsed or parsed[0] != name:
        return None
    l, a, b, alpha = parsed[1]
    ok = name.startswith("ok")
    res = {"mode": name}
    if lch:
        if l[0] != _NONE:
            if l[0] == _HUE:
                return None
            lv = l[1] if l[0] == _NUMBER else (l[1] / 100 if ok else l[1])
            res["l"] = min(max(0, lv), 1) if ok else min(max(0, l[1]), 100)
        if a[0] != _NONE:
            res["c"] = max(0, a[1] if a[0] == _NUMBER else a[1] * scale_ab / 100)
        if b[0] != _NONE:
            if b[0] == _PERCENT:
                return None
            res["h"] = b[1]
    else:
        if _HUE in (l[0], a[0], b[0]):
            return None
        if l[0] != _NONE:
            lv = l[1] if l[0] == _NUMBER else l[1] / 100
            res["l"] = min(max(0, lv), 1) if ok else min(max(0, l[1]), 100)
        if a[0] != _NONE:
            res["a"] = a[1] if a[0] == _NUMBER else a[1] * scale_ab / 100
        if b[0] != _NONE:
            res["b"] = b[1] if b[0] == _NUMBER else b[1] * scale_ab / 100
    if alpha[0] != _NONE:
        res["alpha"] = _alpha_of(alpha)
    return res


_PROFILES = {"srgb": "rgb", "srgb-linear": "lrgb", "display-p3": "p3"}


def _parse_color_syntax(tokens):
    if not tokens or tokens[0] != (_FUNCTION, "color"):
        return None
    if len(tokens) < 2:
        raise _Bad
    if tokens[1][0] != _IDENT:
        return None
    mode = _PROFILES.get(tokens[1][1])
    if not mode:
        return None
    coords = _consume_coords(tokens, 2, False)
    if not coords:
        return None
    res = {"mode": mode}
    for ch, c in zip(("r", "g", "b", "alpha"), coords):
        if c[0] != _NONE:
            res[ch] = c[1] if c[0] == _NUMBER else c[1] / 100
            if ch == "alpha":
                res[ch] = max(0.0, min(1.0, res[ch]))
    return res


def parse(text):
    """culori's parse(): a colour dict {mode, channels, alpha?} or None."""
    try:
        tokens = _tokenize(text)
        parsed = _modern(tokens, True) if tokens else None
        for f in (
            lambda: _parse_hsl(parsed),
            lambda: _parse_hsl_legacy(text),
            lambda: _parse_hwb(parsed),
            lambda: _parse_lab_like(parsed, "lab", 125, False),
            lambda: _parse_lab_like(parsed, "lch", 150, True),
            lambda: _parse_lab_like(parsed, "oklab", 0.4, False),
            lambda: _parse_lab_like(parsed, "oklch", 0.4, True),
            lambda: _parse_rgb(parsed),
            lambda: _parse_hex(text),
            lambda: _parse_rgb_legacy(text),
            lambda: _parse_named(text),
            lambda: {"mode": "rgb", "r": 0, "g": 0, "b": 0, "alpha": 0} if text == "transparent" else None,
        ):
            res = f()
            if res is not None:
                return res
        return _parse_color_syntax(tokens) if tokens else None
    except _Bad:
        return None
